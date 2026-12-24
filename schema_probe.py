"""Unpublished-schema stress test, separate from public transfer and frozen before collection."""
from contextlib import contextmanager,closing
from pathlib import Path
import argparse
import sqlite3
import tempfile

import external_eval as ev
import release_collect as collector
import release_eval as base
import release_study as s
from probe_cases import CASES,card,populate
from reference_check import instance
from release_metrics import metrics,group
from router2_data import witnessed
from router3_rule import METHODS,choose
from router3_panel import RUN as TRANSFER,OUT as PANEL,CHECKPOINT

RUN=s.ROOT/"runtime/schema_probe"
OUT=s.ROOT/"results/schema_probe"
DB=RUN/"collection.sqlite"
FILES=("probe_cases.py","schema_probe.py","SCHEMA_PROBE.md","router3_pfn.py","router3_rule.py",
       "release_collect.py","release_eval.py","router2_data.py","release_metrics.py")


def plan():
    panel=base.read(PANEL/"panel.json")
    train=base.read(TRANSFER/"train.json")
    if len(train)!=110 or base.digest(train)!=panel["train"]:
        raise ValueError("Training set changed")
    old=s.check()["rows"]+panel["rows"]
    descriptions=[(name,card(name)) for name in sorted(CASES)]
    if {r["db"] for r in old}&set(CASES):
        raise ValueError("Schema name reused")
    seen={r["question"] for r in old}
    rows=[]
    for name,description in descriptions:
        for i,(q,_) in enumerate(CASES[name][1]):
            h=s.sha(" ".join(q.casefold().split()).encode())
            if h in seen:
                raise ValueError("Question reused")
            seen.add(h)
            rows.append(dict(db=name,task=f"{name}:{i}",question=q,prompt=s.prompt(description,q,"")))
    if len(rows)!=32:
        raise ValueError("Expected 32 prompts")
    entries={name:s.sha((s.ROOT/name).read_bytes().replace(b"\r\n",b"\n")) for name in FILES}
    manifest=dict(code=entries,train=base.digest(train),base=base.digest(panel),models=s.models.DIGESTS,
                  checkpoint=CHECKPOINT,options=s.models.OPTIONS,prompts=base.digest(rows))
    return rows,train,manifest


def check():
    rows,train,manifest=plan()
    if base.read(OUT/"panel.json")!=manifest or base.read(RUN/"train.json")!=train:
        raise ValueError("Plan drift")
    return rows


def roster(rows):
    return [(r["task"],m,r["prompt"]) for m in s.models.MODELS for r in rows]


def collect():
    jobs=roster(check())
    with closing(sqlite3.connect(DB)) as con:
        con.execute("CREATE TABLE IF NOT EXISTS calls(seq INTEGER PRIMARY KEY, task TEXT, body TEXT, checksum TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS pending(seq INTEGER PRIMARY KEY)")
        records=collector.saved(con,jobs)
        if con.execute("SELECT COUNT(*) FROM pending").fetchone()[0]:
            raise RuntimeError("Uncertain call. Stop for inspection")
        if len(records)==len(jobs):
            return
        old=collector.STATUS
        collector.STATUS=RUN/"progress.json"
        try:
            with s.models.private_server(21865):
                collector.collect(con,jobs,records,21865)
        finally:
            collector.STATUS=old


@contextmanager
def fixture(name,variant):
    with tempfile.TemporaryDirectory(dir=RUN) as tmp:
        file=Path(tmp)/"instance.sqlite"
        with closing(sqlite3.connect(file)) as db:
            populate(db,name,variant)
        with instance(file) as db:
            yield db


def material():
    rows=check()
    with closing(sqlite3.connect(DB.resolve().as_uri()+"?mode=ro",uri=True)) as con:
        saved=collector.saved(con,roster(rows))
        if len(saved)!=64 or con.execute("SELECT COUNT(*) FROM pending").fetchone()[0]:
            raise ValueError("Incomplete")
    return rows,{r["task"]:(saved[i],saved[i+32]) for i,r in enumerate(rows)}


def observe(rows,pairs):
    records=[]
    for name,block in group(rows,"db").items():
        with fixture(name,0) as db:
            for r in block:
                k=r["task"]
                a,b,x=base.observe(db,r["question"],pairs[k])
                records.append(dict(task=k,features=list(x),witness=witnessed(a.signature)))
    return records


def decide(rows,pairs):
    f=observe(rows,pairs)
    scores=base.read(RUN/"scores.json")
    if (scores["features"]!=base.digest(f) or scores["sha256"]!=CHECKPOINT or scores["version"]!="2.0.9"
        or set(scores["scores"])!={v["task"] for v in f if v["features"][0]}):
        raise ValueError("Classifier drift")
    train=base.read(RUN/"train.json")
    model=s.ar.Logistic().fit([r["features"] for r in train],s.np.array([r["match"] for r in train]))
    inputs=[]
    for r,x in zip(rows,f,strict=True):
        if r["task"]!=x["task"]:
            raise ValueError("Out of order")
        inputs.append(dict(x,db=r["db"],logistic=model.predict(x["features"]),tabpfn=scores["scores"].get(r["task"])))
    choices=choose(inputs)
    seal=dict(panel=base.digest(base.read(OUT/"panel.json")),generations=base.digest(pairs),
              inputs=base.digest(inputs),decisions=base.digest(choices))
    return choices,seal


def grade(rows,pairs):
    d,seal=decide(rows,pairs)
    if base.read(OUT/"seal.json")!=seal or d!=base.read(RUN/"decisions.json"):
        raise ValueError("Seal failure")
    data=[]
    for name,block in group(rows,"db").items():
        flags={r["task"]:[] for r in block}
        for i in (0,1,2):
            with fixture(name,i) as db:
                for r in block:
                    k=r["task"]
                    ref=CASES[name][1][int(k.split(":")[1])][1]
                    ordered=ev.ordered(ref)
                    gold=ev.execute(db,ref,ordered)
                    if gold is None:
                        raise ValueError("Invalid reference")
                    pred=ev.execute(db,pairs[k][0]["sql"],ordered)
                    flags[k].append(int(gold==pred))
        data.extend(dict(task=k,db=name,match=int(all(v)),checks=v,**d[k]) for k,v in flags.items())
    def table(records):
        return {m:metrics(records,m) for m in METHODS}
    single=[dict(r,match=r["checks"][0]) for r in data]
    return data,dict(seal=base.digest(seal),outcomes=base.digest(data),single=table(single),all_three=table(data),
                     by_schema={name:table(b) for name,b in group(data,"db").items()},
                     calls=64,empty=sum(not p["sql"] for pair in pairs.values() for p in pair))


def main(stage):
    if stage=="score":
        raise ValueError("Run router3_pfn.score in the isolated environment")
    if stage=="freeze":
        rows,train,manifest=plan()
        base.save(RUN/"train.json",train)
        base.save(OUT/"panel.json",manifest)
        print("Frozen",len(rows),base.digest(manifest))
    elif stage=="collect":
        collect()
    elif stage=="observe":
        base.save(RUN/"features.json",observe(*material()))
    elif stage=="decide":
        d,seal=decide(*material())
        base.save(RUN/"decisions.json",d)
        base.save(OUT/"seal.json",seal)
        print("Sealed",seal["decisions"])
    elif stage=="grade":
        data,report=grade(*material())
        base.save(RUN/"grades.json",data)
        base.save(OUT/"report.json",report)
    elif stage=="check":
        data,report=grade(*material())
        if data!=base.read(RUN/"grades.json") or report!=base.read(OUT/"report.json"):
            raise ValueError("Report mismatch")
        print("Recomputed all decisions and 96 reference comparisons")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=("freeze","collect","observe","decide","grade","check"))
    main(parser.parse_args().stage)
