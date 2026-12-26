"""Rebuild public inputs, freeze choices and score separately on archived data."""
import argparse
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import numpy as np

import release_eval as base
import router3_panel as old
import router4_eval as ev
from router4_panel import digest, study
from experiments.v6.intake import inventory
from .policy import decide, METHODS

RESULTS = study.ROOT / "results"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def bird(root, doc, folder, rows):
    public = base.read(folder/"public.json")
    db = (folder/"collection.sqlite").resolve().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(db, uri=True)) as con:
        saved = old.collector.saved(con, old.jobs(doc, public))
        require(len(saved) == 2*len(doc["rows"]), "Partial archive")
    pairs = {r["task"]:(saved[i], saved[i+len(doc["rows"])])
             for i,r in enumerate(doc["rows"]) if r["source"] == "bird"}

    def location(name, version="original"):
        if version == "original":
            return root/"data/development/bird"/(name+".sqlite")
        return root/"data/router_v4_bird"/(name+"_"+version+".sqlite")

    return ev.observe(rows, public, pairs, location)


def inputs(root, version):
    folder = root/"runtime"/version
    doc = base.read(RESULTS/version/"panel.json")
    train = base.read(folder/"train.json")
    features = base.read(folder/"features.json")
    scores = base.read(folder/"scores.json")
    require(base.digest(train) == doc["train"] and scores["features"] == base.digest(features)
            and scores["sha256"] == old.CHECKPOINT and scores["version"] == "2.0.9",
            "Classifier provenance mismatch")
    require(set(scores["scores"]) == {f["task"] for f in features if f["features"][0]},
            "Missing or extra prediction")
    rows = doc["rows"]
    if version == "router_v3":
        rows = [r for r in rows if r["source"] == "bird"]
        observed, diag = bird(root, doc, folder, rows)
        features = [f for f in features if f["task"].startswith("bird:")]
        require(observed == features, "BIRD observation drift")
    else:
        diag = base.read(folder/"diagnostics.json")
    model = study.ar.Logistic().fit([r["features"] for r in train], np.array([r["match"] for r in train]))
    batch = []
    for r, f in zip(rows, features, strict=True):
        k = r["task"]
        require(k == f["task"], "Observation order")
        batch.append(dict(f, db=r["db"], logistic=model.predict(f["features"]),
                          tabpfn=scores["scores"].get(k), **diag[k]))
    return batch


def blocks(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["db"]].append(r)
    for db in sorted(groups):
        ranked = sorted(groups[db], key=lambda r:digest("batch/"+r["task"]))
        for start in range(0, len(ranked)-39, 40):
            yield ranked[start:start+40]


def freeze(root):
    seal = base.read(RESULTS/"router_v5/seal.json")
    plan = {}
    for i, name in enumerate(("development", "extension")):
        batch = inputs(root, "router_v"+str(4+i))
        require(base.digest(batch) == seal["inputs"][i], "Spider input drift")
        plan[name] = [batch]
    archive = inputs(root, "router_v3")
    plan["bird_full"] = [archive]
    plan["bird_40"] = list(blocks(archive))
    choices = {}
    for name, batches in plan.items():
        choices[name] = []
        for batch in batches:
            picks = decide(batch)
            choices[name].append({r["task"]:dict(db=r["db"], picks=picks[r["task"]]) for r in batch})
    return choices


def table(batches, grades):
    rows = {k:v for b in batches for k,v in b.items()}
    require(len(rows) == sum(map(len,batches)), "Duplicate task")
    require(all(grades[k]["db"] == v["db"] for k,v in rows.items()), "Group mismatch")
    selected = {m:{k for k,v in rows.items() if v["picks"][m]} for m in METHODS}
    methods = {}
    for method, keys in selected.items():
        matched = sum(grades[k]["match"] == 1 for k in keys)
        unknown = sum(grades[k]["match"] is None for k in keys)
        methods[method] = dict(released=len(keys), matched=matched, unknown=unknown,
                               wrong=len(keys)-matched-unknown, databases=len({rows[k]["db"] for k in keys}),
                               shared_priority=len(keys & selected["rule"]),
                               shared_tabpfn=len(keys & selected["tabpfn"]))
    contrasts = {}
    for a, b in (("tabpfn","rule"), ("tabpfn","logistic"), ("v7","rule"), ("v7","tabpfn")):
        left, right = selected[a], selected[b]
        changes = {v["db"]:0 for v in rows.values()}
        for k in left ^ right:
            if grades[k]["match"] == 1:
                changes[rows[k]["db"]] += 1 if k in left else -1
        contrasts[a+"_minus_"+b] = dict(
            shared=len(left & right), left_only_matches=sum(grades[k]["match"] == 1 for k in left-right),
            right_only_matches=sum(grades[k]["match"] == 1 for k in right-left),
            improved=sum(x > 0 for x in changes.values()), declined=sum(x < 0 for x in changes.values()),
            unchanged=sum(x == 0 for x in changes.values()))
    return dict(n=len(rows), calls=2*len(rows), databases=len({v["db"] for v in rows.values()}),
                contrasts=contrasts,
                batches=len(batches), quota=sum((15*len(b)+99)//100 for b in batches), methods=methods)


def score(root, choices):
    panels = {}
    for version, waves, field in (("router_v5", ("development","extension"), "grades"),
                                  ("router_v3", ("bird_full","bird_40"), "outcomes")):
        data = base.read(root/"runtime"/version/"grades.json")
        require(base.digest(data) == base.read(RESULTS/version/"report.json")[field], "Grade drift")
        grades = {r["task"]:r for r in data}
        for name in waves:
            if name != "bird_40":
                archive = (base.read(root/"runtime/router_v4_bird/decisions.json")["whole"]
                           if name == "bird_full" else grades)
                for k, row in choices[name][0].items():
                    require(all(row["picks"][m] == archive[k][m] for m in ("rule","tabpfn","logistic")),
                            "Comparator drift")
            panels[name] = table(choices[name], grades)
    return dict(kind="exploratory_replay", new_calls=0, intake=inventory(root), panels=panels)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["freeze","score"])
    parser.add_argument("root", type=Path)
    parser.add_argument("decisions", type=Path)
    parser.add_argument("--seal")
    args = parser.parse_args()
    if args.mode == "freeze":
        choices = freeze(args.root)
        with args.decisions.open("x", encoding="utf8") as f:
            json.dump(choices, f, sort_keys=True)
        print(base.digest(choices))
    else:
        choices = base.read(args.decisions)
        require(base.digest(choices) == args.seal, "Changed decision file")
        print(json.dumps(score(args.root, choices), indent=2))
