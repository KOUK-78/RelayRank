"""Post-generation pipeline. Seal all held-out decisions before any held-out grading."""
import argparse
from collections import Counter
from contextlib import closing
import json
import sqlite3
import sys
import time

import numpy as np
import external_eval as ev
import release_collect as collector
from release_collect import RUN, DB, LOCK_HASH
from release_limits import REPORT, inspect_limited, summary
import release_metrics as stats
import release_study as s
from reference_check import instance


def dump(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,indent=2)+"\n"


def save(path,obj):
    s.write_new(path,dump(obj))


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def digest(obj):
    return s.sha(dump(obj).encode())


def profile(start, cpu):
    if sys.platform=="win32":
        import ctypes as c
        # PROCESS_MEMORY_COUNTERS has two DWORDs followed by eight SIZE_T values.
        mem = (c.c_size_t * 10)()
        if not c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(-1),c.byref(mem),c.sizeof(mem)):
            raise OSError("Cannot measure memory")
        peak = mem[8//c.sizeof(c.c_size_t)]
    else:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=='darwin' else 1024)
    return dict(wall_seconds=round(time.monotonic()-start,3),cpu_seconds=round(time.process_time()-cpu,3),
                peak_rss_mib=round(peak/2**20,2))


def material():
    jobs = collector.roster()
    with closing(sqlite3.connect(DB.resolve().as_uri()+"?mode=ro",uri=True)) as con:
        records = collector.saved(con,jobs)
        if len(records)!=3130 or con.execute("SELECT COUNT(*) FROM pending").fetchone()[0]:
            raise ValueError("Generation incomplete. Grading forbidden.")
    for src in s.SOURCES:
        s.validate(src,True)
    rows = read(s.RECORD/"split.json")["rows"]
    pairs = {k:(records[i],records[i+1565]) for i,(k,_,_) in enumerate(jobs[:1565])}
    return rows, pairs


def batches(rows, roles):
    included = [r for r in rows if r["role"] in roles]
    from itertools import groupby
    for (src,name), batch in groupby(included,lambda r:(r["task"].split(":")[0],r["db"])):
        with instance(s.DATA/src/(name+".sqlite")) as con:
            yield con, list(batch)


def inputs(rows, roles, label=False):
    ids = {r["task"] for r in rows if r["role"] in roles}
    return {task:ref if label else q for src in s.SOURCES
            for task,_,q,_,ref in s.inputs(src) if task in ids}


def observe(con,q,pair):
    a,b = (s.ar.observe(q,p["sql"],[con]) for p in pair)
    return a,b,s.features(q,a,b)


def label(con,sql,reference,limited):
    ordered = ev.ordered(reference)
    truth = ev.execute(con,reference,ordered)
    if (truth is None)!=limited:
        raise ValueError("Unexpected reference status")
    if truth is None:
        return None
    candidate = ev.execute(con,sql,ordered)
    if candidate is None:
        raise ValueError("Draft validity changed")
    return int(truth==candidate)


def limits():
    return {k for src in read(s.RECORD/"scoring.json")["sources"].values() for k in src["limited"]}


def fit(rows,pairs):
    roles = {"fit","calibrate"}
    questions = inputs(rows,roles)
    refs = inputs(rows,roles,True)
    missing = limits().intersection(refs)
    records = []
    for con,block in batches(rows,roles):
        for r in block:
            k = r["task"]
            a,_,x = observe(con,questions[k],pairs[k])
            valid = a.signature is not None
            y = label(con,pairs[k][0]["sql"],refs[k],k in missing) if valid else None
            records.append(dict(task=k,role=r["role"],valid=valid,features=x,match=y))
    model,cut = s.fit_selector(records)
    kept = [r for r in records if r["match"] is not None]
    selected = [r for r in kept if r["role"]=="calibrate" and model.predict(r["features"])>=cut]
    if len(records)!=396 or len(missing)!=23:
        raise ValueError("Development split changed")
    artifact = dict(lock=LOCK_HASH,versions=read(s.LOCK)["versions"],roster_hash=digest(pairs),
        development_hash=digest(records),used=dict(Counter(r["role"] for r in kept)),
        cutoff=cut,calibration_released=len(selected),calibration_matched=sum(r["match"] for r in selected),
        mu=model.mu.tolist(),sd=model.sd.tolist(),w=model.w.tolist(),b=float(model.b))
    save(RUN/"selector.json",artifact)
    return model,cut,artifact


def blind(model,cut,question,pair,con):
    a,b,x = observe(con,question,pair)
    score = model.predict(x) if a.signature is not None else None
    return dict(score=score,**s.decide(a,b,score,cut))


def decide(rows,pairs):
    model,cut,trained = fit(rows,pairs)
    public = inputs(rows,{"evaluate"})
    decisions = {}
    for con,block in batches(rows,{"evaluate"}):
        for row in block:
            k = row["task"]
            decisions[k] = dict(blind(model,cut,public[k],pairs[k],con),
                hashes=[p["response_hash"] for p in pairs[k]], calls=2)
    if len(decisions)!=1169:
        raise ValueError("Missing decisions")
    save(RUN/"decisions.json",decisions)
    code = {name:s.sha((s.ROOT/name).read_bytes()) for name in
            ["release_collect.py","release_eval.py","release_metrics.py","release_limits.py"]}
    seal = dict(selector=digest(trained),decisions=digest(decisions),code=code,lock=LOCK_HASH)
    save(RUN/"seal.json",seal)
    save(REPORT/"commitment.json",seal)
    print("Sealed",len(decisions),digest(seal),flush=True)


def sealed(rows,pairs):
    seal = read(REPORT/"commitment.json")
    decisions = read(RUN/"decisions.json")
    trained = read(RUN/"selector.json")
    if (seal!=read(RUN/"seal.json") or seal["lock"]!=LOCK_HASH or
        seal["decisions"]!=digest(decisions) or seal["selector"]!=digest(trained) or
        trained["roster_hash"]!=digest(pairs) or
        set(decisions)!={r["task"] for r in rows if r["role"]=="evaluate"}):
        raise ValueError("Decision seal failed")
    for k,d in decisions.items():
        if d["hashes"]!=[p["response_hash"] for p in pairs[k]] or d["calls"]!=2:
            raise ValueError("Candidate mismatch")
        if (d["agreement"] or d["learned"]) and not d["executable"]:
            raise ValueError("Invalid release")
    return decisions


def spend(rows,pairs):
    ids = {r["task"] for r in rows if r["role"]=="evaluate"}
    def block(records):
        return dict(calls=len(records),empty=sum(not p["sql"] for p in records),
                    reasons=dict(Counter(str(p["reason"]) for p in records)),
                    at_context_limit=sum(p["context_limit"] for p in records),
                    input_tokens=sum(p["input_tokens"] or 0 for p in records),
                    missing_input_counts=sum(p["input_tokens"] is None for p in records),
                    output_tokens=sum(p["output_tokens"] for p in records),
                    wall_seconds=round(sum(p["wall_ms"] for p in records)/1000,3),
                    p95_seconds=float(np.percentile([p["wall_ms"] for p in records],95))/1000)
    out = {m:block([p[j] for p in pairs.values()]) for j,m in enumerate(s.models.MODELS)}
    out["evaluation"] = block([p for k,pair in pairs.items() if k in ids for p in pair])
    if (RUN/"device.csv").is_file():
        samples = np.atleast_2d(np.loadtxt(RUN/"device.csv",delimiter=","))
        out["device_samples"] = dict(n=len(samples),first=int(samples[0,0]),last=int(samples[-1,0]),
            peak_used_mib=float(samples[:,2].max()),mean_load_pct=round(float(samples[:,1].mean()),2),
            peak_celsius=float(samples[:,4].max()))
    return out


def grade(rows,pairs):
    decisions = sealed(rows,pairs)
    refs = inputs(rows,{"evaluate"},True)
    missing = limits().intersection(refs)
    if len(missing)!=43:
        raise ValueError("Unexpected missingness")
    data = []
    for con,block in batches(rows,{"evaluate"}):
        for r in block:
            k = r["task"]
            d = decisions[k]
            y = label(con,pairs[k][0]["sql"],refs[k],k in missing) if d["executable"] else None
            data.append(dict(task=k,source=k.split(":")[0],db=r["db"],shape=r["shape"],
                limited=k in missing,match=y,**{a:d[a] for a in (*stats.METHODS,"score")}))
    primary = stats.report(data)
    primary.update(kind="Locked original dev comparison. Limited releases counted as errors in risk.",
                   seal=digest(read(RUN/"seal.json")),outcomes=digest(data),cost=spend(rows,pairs),
                   selector={k:v for k,v in read(RUN/"selector.json").items() if k not in ("mu","sd","w","b")})
    save(REPORT/"report.json",primary)
    save(RUN/"graded.json",data)
    print(primary["decision"],flush=True)


def audit(rows,pairs):
    sealed(rows,pairs)
    data = read(RUN/"graded.json")
    if digest(data)!=read(REPORT/"report.json")["outcomes"]:
        raise ValueError("Outcome mismatch")
    drafts = {r["task"]:pairs[r["task"]][0]["sql"] for r in data if r["limited"] and r["executable"]}
    states,changes = inspect_limited(rows,drafts)
    if summary(states)!=read(REPORT/"reference_audit_v2.json"):
        raise ValueError("Diagnostic drift")
    updated = [dict(r,match=changes.get(r["task"],r["match"])) for r in data]
    result = stats.report(updated)
    result.update(kind="Secondary sensitivity only. Same releases, expanded references.",
                  primary=digest(data),outcomes=digest(updated),
                  resolved=sum(v["status"] in ("ok","longer_than_any_release") for v in states.values()),
                  newly_scored=len(changes),additional_matches=sum(changes.values()))
    save(REPORT/"sensitivity.json",result)
    save(RUN/"audited.json",updated)
    print("Secondary",result["resolved"],"references,",len(changes),"executable drafts",flush=True)


def check(rows,pairs):
    decisions = sealed(rows,pairs)
    primary,secondary = read(RUN/"graded.json"),read(RUN/"audited.json")
    for data,name in [(primary,"report"),(secondary,"sensitivity")]:
        if len(data)!=1169 or {r["task"] for r in data}!=set(decisions):
            raise ValueError("Panel drift")
        for r in data:
            d = decisions[r["task"]]
            if any(d[k]!=r[k] for k in (*stats.METHODS,"score")):
                raise ValueError("Policy drift")
        doc = read(REPORT/(name+".json"))
        if digest(data)!=doc["outcomes"] or any(doc[k]!=v for k,v in stats.report(data).items()):
            raise ValueError("Summary drift")
    for a,b in zip(primary,secondary):
        if a!=b and not (a["limited"] and a["executable"] and a["match"] is None and
                         b["match"] in (0,1) and dict(a,match=b["match"])==b):
            raise ValueError("Secondary audit altered a decision")
    print("Checked all 1,169 paired decisions, both summaries and sensitivity changes.")


def main(mode):
    start,cpu = time.monotonic(),time.process_time()
    rows,pairs = material()
    {"decide":decide,"grade":grade,"audit":audit,"check":check}[mode](rows,pairs)
    info = profile(start,cpu)
    if mode!="check" and not (REPORT/(mode+"_cost.json")).exists():
        save(REPORT/(mode+"_cost.json"),info)
    print(mode,info)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=["decide","grade","audit","check"])
    main(parser.parse_args().mode)
