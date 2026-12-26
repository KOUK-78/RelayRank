"""Freeze all choices, then grade separately. Public output contains only counts."""
from pathlib import Path
import json
import re
import sys
import numpy as np

import external_eval as ev
from reference_check import instance
from router3_rule import assess
from router4_panel import digest, study
from router4_eval import aggregate
from experiments.v7 import replay
from .collect import SIZES, require, write, read, fill
from .observe import path, load_calls
from .policy import decide, METHODS, VOTERS

ALL = METHODS+tuple("matched_"+m for m in VOTERS)


def freeze_batch(batch):
    choices = decide(batch)
    target = sum(c["v8"] for c in choices.values())
    for voter in VOTERS:
        def key(r):
            val = assess(r["features"], r["witness"])[1] if voter=="rule" else r[voter]
            return (-val,digest(r["task"]))
        pool = [r for r in batch if choices[r["task"]][voter]]
        kept = {r["task"] for r in sorted(pool,key=key)[:target]}
        for task,c in choices.items():
            c["matched_"+voter] = task in kept
    return choices


def fresh(folder):
    train = read(folder/"train.json")
    scores = read(folder/"scores.json")
    import router3_pfn as pfn
    require(scores["features"]==pfn.sha(folder/"features.json") and scores["version"]=="2.0.9"
            and scores["sha256"]==pfn.CHECKPOINT and pfn.sha(folder/"train.json")==
            read(pfn.OUT/"panel.json")["train"], "Classifier drift")
    model = study.ar.Logistic().fit([r["features"] for r in train],np.array([r["match"] for r in train]))
    rows,pairs = load_calls(folder)
    diag = read(folder/"diagnostics.json")
    inputs = {n:[] for n in SIZES}
    for r,f in zip(rows,read(folder/"features.json"),strict=True):
        k = r["task"]
        require(k==f["task"],"Classifier input order")
        inputs[r["db"]].append(dict(f,db=r["db"],logistic=model.predict(f["features"]),
                                    tabpfn=scores["scores"].get(k),**diag[k]))
    return inputs


def freeze(folder,archive):
    batches = fresh(folder)
    for name,n in (("development",4),("extension",5),("bird",3)):
        batch = replay.inputs(archive,"router_v"+str(n))
        if n!=3:
            require(replay.base.digest(batch)==read(replay.RESULTS/"router_v5/seal.json")["inputs"][n-4],
                    "Spider inputs drifted")
        batches[name] = batch
    return dict(choices={n:freeze_batch(b) for n,b in batches.items()},
                inputs=replay.base.digest(batches), calls=replay.base.digest(load_calls(folder)[1]))


def reference(row,groups):
    name,i,j = row["task"].split("/")
    g = groups[name][int(i)]
    s = g["sentences"][int(j)]
    require(row["question"]==fill(s["text"],s["variables"]), "Question alignment")
    sql = g["sql"][0]
    if name=="restaurants":
        sql = re.sub(r"\b(RESTAURANTalias\d+)\.ID\b",r"\1.RESTAURANT_ID",sql)
    return fill(sql,s["variables"])


def measure(choices,grades):
    require(set(choices)<=grades.keys(),"Missing task")
    methods = {}
    for m in ALL:
        keys = {k for k,c in choices.items() if c[m]}
        matched = sum(grades[k]==1 for k in keys)
        unknown = sum(grades[k] is None for k in keys)
        methods[m] = dict(released=len(keys), matched=matched, wrong=len(keys)-matched-unknown,
                          unknown=unknown, withheld=len(choices)-len(keys),
                          shared_v8=sum(choices[k]["v8"] for k in keys))
    return dict(n=len(choices), calls=2*len(choices), methods=methods)


def score(folder,archive,record):
    rows,pairs = load_calls(folder)
    require(replay.base.digest(pairs)==record["calls"],"Draft changes")
    groups = {n:read(folder/(n+".json")) for n in SIZES}
    panels = {}
    for n,choices in record["choices"].items():
        if n in SIZES:
            checks = {k:[] for k in choices}
            for v in ("original","audit_a","audit_b"):
                with instance(path(folder,n,v)) as db:
                    for row in rows:
                        if row["db"]!=n:
                            continue
                        k = row["task"]
                        sql = reference(row,groups)
                        ordered = ev.ordered(sql)
                        truth = ev.execute(db,sql,ordered)
                        actual = ev.execute(db,pairs[k][0]["sql"],ordered)
                        checks[k].append(None if truth is None else int(actual==truth))
            panels[n] = measure(choices,{k:aggregate(x) for k,x in checks.items()})
            panels[n]["original"] = measure(choices,{k:x[0] for k,x in checks.items()})["methods"]
            panels[n]["missing_references"] = sum(None in c for c in checks.values())
            panels[n]["empty_outputs"] = sum(not p["sql"] for k in choices for p in pairs[k])
            panels[n]["errors"] = sum("error" in p for k in choices for p in pairs[k])
        else:
            version,field = ("router_v3","outcomes") if n=="bird" else ("router_v5","grades")
            data = read(archive/"runtime"/version/"grades.json")
            require(replay.base.digest(data)==read(replay.RESULTS/version/"report.json")[field],
                    "Archived grades changed")
            panels[n] = measure(choices,{g["task"]:g["match"] for g in data})
    return dict(pilot=list(SIZES), historical=["development","extension","bird"], panels=panels,
                fresh_calls=120, archived_calls=1722, decision_seal=replay.base.digest(record))


if __name__=="__main__":
    mode,root,old,*seal = sys.argv[1:]
    folder,archive = Path(root),Path(old)
    dest = folder/"locked.json"
    if mode=="freeze":
        frozen = freeze(folder,archive)
        write(dest,frozen)
        print(replay.base.digest(frozen))
    elif mode=="score":
        record = read(dest)
        require(seal==[replay.base.digest(record)],"Wrong decision seal")
        print(json.dumps(score(folder,archive,record),indent=2))
    else:
        raise SystemExit("Use freeze or score")
