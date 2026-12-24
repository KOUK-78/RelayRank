"""Separate observation, decision sealing and post-seal grading for the transfer panel."""
import argparse
from collections import Counter
from contextlib import closing
import sqlite3
import numpy as np

import external_eval as ev
import release_eval as base
import release_study as s
from release_limits import expanded
from release_metrics import metrics, group, intervals
from reference_check import instance
from router2_data import witnessed
from router2_eval import paired
from router3_panel import check, jobs, DB, RUN, OUT, path, sources, collector, CHECKPOINT
from router3_rule import choose, METHODS

PANEL="0831d1be33a3d7fc5dec53b99f9a925b365710a37dcb358a09a9850ef5406266"


def material():
    doc,public=check()
    if base.digest(doc)!=PANEL:
        raise ValueError("Unrecognized study lock")
    with closing(sqlite3.connect(DB.resolve().as_uri()+"?mode=ro",uri=True)) as con:
        calls=collector.saved(con,jobs(doc,public))
        if len(calls)!=1746 or con.execute("SELECT count(*) FROM pending").fetchone()[0]:
            raise ValueError("Incomplete or uncertain collection")
        if con.execute("PRAGMA quick_check").fetchone()!=("ok",):
            raise ValueError("Damaged collection")
    pairs={r["task"]:(calls[i],calls[i+873]) for i,r in enumerate(doc["rows"])}
    return doc["rows"],public,pairs


def observe(rows,public,pairs):
    result={}
    for name,block in group(rows,"db").items():
        with instance(path(block[0]["source"],name)) as db:
            for r in block:
                k=r["task"]
                a,b,x=base.observe(db,public[k]["question"],pairs[k])
                result[k]=dict(task=k,features=x,witness=witnessed(a.signature))
    base.save(RUN/"features.json",[result[r["task"]] for r in rows])
    print("Observed",len(result),flush=True)


def decisions(rows,pairs):
    features=base.read(RUN/"features.json")
    scores=base.read(RUN/"scores.json")
    if scores["features"]!=base.digest(features) or scores["sha256"]!=CHECKPOINT or scores["version"]!="2.0.9":
        raise ValueError("TabPFN provenance drift")
    if ([r["task"] for r in features]!=[r["task"] for r in rows] or
            set(scores["scores"])!={r["task"] for r in features if r["features"][0]}):
        raise ValueError("Prediction roster drift")
    train=base.read(RUN/"train.json")
    model=s.ar.Logistic().fit([r["features"] for r in train],np.array([r["match"] for r in train]))
    public=[]
    for r,f in zip(rows,features,strict=True):
        public.append(dict(f,db=r["db"],source=r["source"],logistic=model.predict(f["features"]),
                           tabpfn=scores["scores"].get(f["task"])))
    d={}
    for src,block in group(public,"source").items():
        d.update(choose(block))
    seal=dict(panel=PANEL,generations=base.digest(pairs),decisions=base.digest(d),
              features=base.digest(features),scores=base.digest(scores),
              evaluator=s.sha((s.ROOT/"router3_eval.py").read_bytes().replace(b"\r\n",b"\n")))
    return d,seal


def verify(rows,pairs):
    d,seal=decisions(rows,pairs)
    if d!=base.read(RUN/"decisions.json") or seal!=base.read(OUT/"seal.json"):
        raise ValueError("Policy seal failed")
    return d


def grade(rows,pairs):
    d=verify(rows,pairs)
    refs={k:sql for _,_,k,_,_,sql in sources(False)}
    prior=base.read(s.RECORD/"split.json")["rows"]
    shapes={r["shape"] for r in prior if r["role"] in ("fit","calibrate","evaluate")}
    data=[]
    for name,block in group(rows,"db").items():
        with instance(path(block[0]["source"],name)) as db:
            for r in block:
                k=r["task"]
                ref=refs[k]
                order=ev.ordered(ref)
                gold=ev.execute(db,ref,order)
                pred=None
                if d[k]["executable"]:
                    pred=ev.execute(db,pairs[k][0]["sql"],order)
                    if pred is None:
                        raise ValueError("Draft execution changed")
                shape=s.sha(s.template(ref).encode())
                data.append(dict(task=k,db=name,source=r["source"],shape_seen=shape in shapes,
                    limited=gold is None,match=int(gold==pred) if gold is not None and pred is not None else None,**d[k]))
    base.save(RUN/"grades.json",data)
    return data


def audit(data,pairs):
    refs={k:sql for _,_,k,_,_,sql in sources(False)}
    rows=[dict(r) for r in data]
    for name,block in group([r for r in rows if r["limited"] and r["executable"]],"db").items():
        with instance(path(block[0]["source"],name)) as db:
            for r in block:
                k=r["task"]
                order=ev.ordered(refs[k])
                state,_,gold=expanded(db,refs[k],order)
                if state in ("ok","longer_than_any_release"):
                    pred=ev.execute(db,pairs[k][0]["sql"],order)
                    if pred is None:
                        raise ValueError("Executable draft drift")
                    r["match"]=int(gold==pred)
    base.save(RUN/"sensitivity.json",rows)
    return rows


def bootstrap(rows):
    rng=np.random.default_rng(42)
    blocks=list(group(rows,"db").values())
    draw=rng.integers(len(blocks),size=(10000,len(blocks)))
    risks={}
    for m in METHODS:
        obs=[metrics(b,m) for b in blocks]
        released=np.array([a["released"] for a in obs])[draw].sum(1)
        wrong=np.array([a["mismatched"] for a in obs])[draw].sum(1)
        risks[m]=np.divide(wrong,released,out=np.full(len(draw),np.nan),where=released>0)
    return {b+"_minus_"+a:intervals(risks[b]-risks[a]) for a,b in [
        ("agreement","rule"),("agreement","witness"),("agreement","compact"),
        ("logistic","tabpfn"),("rule","logistic"),("rule","tabpfn"),("equal_logistic","equal_tabpfn")]}


def success(d,baseline):
    return (d["coverage"]>=.15 and d["risk"] is not None and d["risk"]<=.1 and
            baseline["risk"] is not None and d["risk"]<baseline["risk"])


def report(data,pairs):
    def table(rows):
        return {m:metrics(rows,m) for m in METHODS} if rows else {}
    sources_=group(data,"source")
    comparisons=[("agreement","witness"),("agreement","rule"),("rule","logistic"),("rule","tabpfn"),
                 ("logistic","tabpfn"),("equal_logistic","equal_tabpfn"),("agreement","equal_tabpfn")]
    summary={src:table(batch) for src,batch in dict(sources_,all=data).items()}
    cost={}
    for j,m in enumerate(s.models.MODELS):
        calls=[p[j] for p in pairs.values()]
        cost[m]=dict(calls=len(calls),seconds=round(sum(r["wall_ms"] for r in calls)/1000,2),
                     empty=sum(not r["sql"] for r in calls),at_context_limit=sum(r["context_limit"] for r in calls),
                     input_tokens=sum(r["input_tokens"] or 0 for r in calls),output_tokens=sum(r["output_tokens"] for r in calls))
    return dict(summary=summary,schemas={k:table(v) for k,v in group(data,"db").items()},
            target={src:{m:success(d,t["agreement"]) for m,d in t.items()} for src,t in summary.items() if src!="all"},
            tabpfn=dict(status="measured",sha256=CHECKPOINT,fit=110,version="2.0.9"),
            matched_shapes_excluded={k:table([r for r in b if not r["shape_seen"]]) for k,b in sources_.items()},
            ungradable_references={k:sum(r["limited"] for r in b) for k,b in sources_.items()},
            paired={k:{b+"_vs_"+a:paired(block,a,b) for a,b in comparisons} for k,block in sources_.items()},
            paired_risk_delta={k:bootstrap(b) for k,b in sources_.items()},
            generation=cost,seal=base.digest(base.read(OUT/"seal.json")),outcomes=base.digest(data))


def main(mode):
    rows,public,pairs=material()
    if mode=="observe":
        observe(rows,public,pairs)
    elif mode=="decide":
        d,seal=decisions(rows,pairs)
        base.save(RUN/"decisions.json",d)
        base.save(OUT/"seal.json",seal)
        print("Sealed",len(d),seal["decisions"])
    elif mode=="grade":
        data=grade(rows,pairs)
        base.save(OUT/"report.json",report(data,pairs))
        updated=audit(data,pairs)
        base.save(OUT/"sensitivity.json",report(updated,pairs))
        print("Graded",len(data),"resolved",sum(a!=b for a,b in zip(data,updated,strict=True)))
    elif mode=="check":
        d=verify(rows,pairs)
        primary=base.read(RUN/"grades.json")
        secondary=base.read(RUN/"sensitivity.json")
        for data,key in [(primary,"report"),(secondary,"sensitivity")]:
            if len(data)!=len(d) or {r["task"] for r in data}!=set(d):
                raise ValueError("Missing outcome")
            for r in data:
                if any(r[k]!=v for k,v in d[r["task"]].items()):
                    raise ValueError("Policy drift")
            if report(data,pairs)!=base.read(OUT/(key+".json")):
                raise ValueError("Report drift")
        for a,b in zip(primary,secondary,strict=True):
            if a!=b and not (a["limited"] and a["executable"] and a["match"] is None and
                              b["match"] in (0,1) and dict(a,match=b["match"])==b):
                raise ValueError("Invalid secondary change")
        print("Verified all decisions, costs, primary and expanded outcomes")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("mode",choices=("observe","decide","grade","check"))
    main(p.parse_args().mode)
