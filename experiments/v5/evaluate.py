"""Replay the first wave, seal both sets of choices and grade the independent extension."""
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

import numpy as np
import release_eval as base
import router4_eval as v4
from release_metrics import group, metrics
from router2_eval import paired
from . import panel, policy, stats

RUN, OUT = panel.RUN, panel.OUT
LOCK = "c5dae8a63ae0f11e7056fbea3035cb002ef3206b9092cc0cf26012c223d6edbb"


def material():
    rows,public=panel.check()
    if base.digest(base.read(OUT/"panel.json"))!=LOCK:
        raise ValueError("Unknown study")
    with closing(sqlite3.connect(panel.DB.resolve().as_uri()+"?mode=ro",uri=True)) as con:
        records=panel.collector.saved(con,panel.jobs(rows,public))
        if (len(records)!=400 or con.execute("SELECT COUNT(*) FROM pending").fetchone()[0]
                or con.execute("PRAGMA quick_check").fetchone()!=("ok",)):
            raise ValueError("Incomplete run")
    return rows,public,{r["task"]:(records[i],records[i+200]) for i,r in enumerate(rows)}


def choices(rows,features,diag,folder):
    scores=base.read(folder/"scores.json")
    if (scores["features"]!=base.digest(features) or scores["sha256"]!=panel.prior.CHECKPOINT
            or scores["version"]!="2.0.9" or set(scores["scores"])!={r["task"] for r in features if r["features"][0]}):
        raise ValueError("Wrong classifier input")
    train=base.read(RUN/"train.json")
    model=panel.study.ar.Logistic().fit([r["features"] for r in train],np.array([r["match"] for r in train]))
    inputs=[]
    for r,f in zip(rows,features,strict=True):
        k=r["task"]
        if f["task"]!=k:
            raise ValueError("Observation order")
        inputs.append(dict(f,db=r["db"],logistic=model.predict(f["features"]),
                           tabpfn=scores["scores"].get(k),**diag[k]))
    return policy.decide(inputs),base.digest(inputs)


def seal(rows,pairs,f,diag):
    old,public,first=v4.material()
    af,ad=v4.observe(old,public,first)
    baseline,old_seal,_=v4.choice(old,first,af,ad)
    if old_seal!=base.read(v4.OUT/"seal.json"):
        raise ValueError("Wave one changed")
    d1,h1=choices(old,af,ad,v4.RUN)
    if any(d1[k][m]!=value for k,b in baseline.items() for m,value in b.items()):
        raise ValueError("First wave comparator drift")
    d2,h2=choices(rows,f,diag,RUN)
    if set(d1)&set(d2):
        raise ValueError("Duplicate task")
    decisions={**d1,**d2}
    code={name:panel.study.sha(Path(__file__).with_name(name).read_bytes().replace(b"\r\n",b"\n"))
          for name in ("evaluate.py","stats.py")}
    return decisions,dict(panel=LOCK,inputs=[h1,h2],decisions=base.digest(decisions),
                          generation=base.digest(pairs),code=code)


def table(data):
    return {m:metrics(data,m) for m in policy.METHODS}


def results(first,second,record,pairs):
    all_rows=first+second
    waves={"development":first,"extension":second,"all":all_rows}
    by_db={name:table(b) for name,b in group(all_rows,"db").items()}
    if len(by_db)!=100 or len(all_rows)!=400:
        raise ValueError("Schema or task count drift")
    blocks=[{db:by_db[db] for db in sorted({r["db"] for r in wave})} for wave in (first,second)]
    summary={name:table(b) for name,b in waves.items()}
    v=summary["extension"]["v5"]
    other=summary["extension"]["tabpfn"]
    cost={m:dict(calls=len(pairs),empty=sum(not p[j]["sql"] for p in pairs.values()),
                 output_tokens=sum(p[j]["output_tokens"] for p in pairs.values()),
                 seconds=round(sum(p[j]["wall_ms"] for p in pairs.values())/1000,2))
          for j,m in enumerate(panel.study.models.MODELS)}
    return dict(summary=summary,by_database=by_db,generation=cost,seal=base.digest(record),
        original={name:table([dict(r,match=r["checks"][0]) for r in b]) for name,b in waves.items()},
        novel_extension=table([r for r in second if r["novel"]]),
        reference_changed={name:sum(r["varied"] for r in b) for name,b in waves.items()},
        schemas_served={name:{m:len({r["db"] for r in b if r[m]}) for m in policy.METHODS} for name,b in waves.items()},
        paired={name:{a+"_minus_"+c:paired(b,c,a) for a,c in stats.CONTRASTS} for name,b in waves.items()},
        tests={k:stats.compare(part) for k,part in zip(waves,([blocks[0]],[blocks[1]],blocks),strict=True)},
        target=(v["released"]==other["released"]==30 and v["mismatched"]<=2 and v["mismatched"]<other["mismatched"]),
        grades=base.digest(all_rows),tabpfn=dict(status="measured",sha256=panel.prior.CHECKPOINT,fit=110,version="2.0.9"))


def run(mode):
    rows,public,pairs=material()
    f,diag=v4.observe(rows,public,pairs)
    if mode=="observe":
        base.save(RUN/"features.json",f)
        base.save(RUN/"diagnostics.json",diag)
        return
    if f!=base.read(RUN/"features.json") or diag!=base.read(RUN/"diagnostics.json"):
        raise ValueError("Observation drift")
    d,record=seal(rows,pairs,f,diag)
    if mode=="decide":
        base.save(RUN/"decisions.json",d)
        base.save(OUT/"seal.json",record)
        print("Sealed",len(d),record["decisions"])
        return
    if d!=base.read(RUN/"decisions.json") or record!=base.read(OUT/"seal.json"):
        raise ValueError("Unsealed decisions")
    archive=base.read(v4.RUN/"grades.json")
    if base.digest(archive)!=base.read(v4.OUT/"report.json")["grades"]:
        raise ValueError("First-wave grades changed")
    first=[dict(r,**d[r["task"]]) for r in archive]
    fresh=v4.audit(rows,pairs,d)
    novel={r["task"]:r["novel"] for r in rows}
    second=[dict(r,novel=novel[r["task"]]) for r in fresh]
    report=results(first,second,record,pairs)
    if mode=="grade":
        base.save(RUN/"grades.json",first+second)
        base.save(OUT/"report.json",report)
    elif mode!="check" or first+second!=base.read(RUN/"grades.json") or report!=base.read(OUT/"report.json"):
        raise ValueError("Result drift")
    print(mode,report["summary"]["extension"]["v5"],"met criterion",report["target"])


if __name__=="__main__":
    run(sys.argv[1])
