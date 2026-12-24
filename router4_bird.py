"""Secondary replay on previously seen BIRD records only. Never mix with the fresh 50 databases."""
from contextlib import closing
import argparse
import sqlite3
import numpy as np

import release_eval as base
import release_study as s
import router3_eval as old
import router4_panel as panel
import router4_eval as ev
from router4_rule import METHODS,decide
from release_metrics import metrics

DATA=s.ROOT/"data/router_v4_bird"
RUN=s.ROOT/"runtime/router_v4_bird"


def copy_path(name,version="original"):
    if name not in ("student_club","superhero","formula_1") or version not in (*panel.SEEDS,"original"):
        raise ValueError("Unexpected data path")
    return old.path("bird",name) if version=="original" else DATA/(name+"_"+version+".sqlite")


def subsets(name):
    """Formula 1 contains pre-existing violations. Do not introduce any new ones."""
    out={}
    with closing(sqlite3.connect(copy_path(name).resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as src:
        src.execute("PRAGMA trusted_schema=OFF")
        if src.execute("SELECT 1 FROM sqlite_master WHERE type='trigger'").fetchone():
            raise ValueError("Unexpected trigger")
        tables=[t for t, in src.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        prior=set(src.execute("PRAGMA foreign_key_check"))
        parents={x[2].casefold() for t in tables for x in src.execute("PRAGMA foreign_key_list("+panel.quoted(t)+")")}
        for seed,pct in zip(panel.SEEDS[:2],(31,63),strict=True):
            target=copy_path(name,seed)
            if not target.exists():
                with closing(sqlite3.connect(":memory:")) as db:
                    src.backup(db)
                    db.execute("PRAGMA trusted_schema=OFF")
                    db.execute("PRAGMA foreign_keys=ON")
                    with db:
                        for t in tables:
                            if t.casefold() in parents:
                                continue
                            table=panel.quoted(t)
                            ids=[x for x, in db.execute("SELECT rowid FROM "+table)]
                            if len(ids)<2:
                                continue
                            ids.sort(key=lambda i:panel.digest(f"{seed}/{name}/{t}/{i}"))
                            selected=ids[:max(1,len(ids)*pct//100)]
                            db.executemany("DELETE FROM "+table+" WHERE rowid=?",((i,) for i in selected))
                    if not set(db.execute("PRAGMA foreign_key_check"))<=prior:
                        raise ValueError("New FK violation")
                    target.parent.mkdir(exist_ok=True,parents=True)
                    with target.open("xb") as f:
                        f.write(db.serialize())
            out[seed]=panel.intake.db_check(target)["sha256"]
    return dict(variants=out,preexisting_fk_violations=len(prior))


def replay():
    rows,public,pairs=old.material()
    old.verify(rows,pairs)
    rows=[r for r in rows if r["source"]=="bird"]
    names=sorted({r["db"] for r in rows})
    hashes={name:subsets(name) for name in names}
    f,diag=ev.observe(rows,public,pairs,copy_path)
    oldfeatures=base.read(old.RUN/"features.json")
    if f!=[r for r in oldfeatures if r["task"].startswith("bird:")]:
        raise ValueError("Changed observations")
    scores=base.read(old.RUN/"scores.json")["scores"]
    train=base.read(old.RUN/"train.json")
    model=s.ar.Logistic().fit([r["features"] for r in train],np.array([r["match"] for r in train]))
    batch=[]
    for r,obs in zip(rows,f,strict=True):
        k=r["task"]
        batch.append(dict(obs,db=r["db"],logistic=model.predict(obs["features"]),tabpfn=scores.get(k),**diag[k]))
    choices=decide(batch)
    previous=base.read(old.RUN/"grades.json")
    if base.digest(previous)!=base.read(old.OUT/"report.json")["outcomes"]:
        raise ValueError("Unexpected grades")
    grades={r["task"]:r for r in previous if r["source"]=="bird"}
    subset=[r for r in batch if not grades[r["task"]]["shape_seen"]]
    reranked=decide(subset)
    base.save(RUN/"decisions.json",dict(whole=choices,subset=reranked))
    def table(items,d):
        data=[dict(d[r["task"]],match=grades[r["task"]]["match"]) for r in items]
        return {m:metrics(data,m) for m in METHODS}
    return dict(full=table(batch,choices),fixed=table(subset,choices),reranked=table(subset,reranked),
                instances=hashes,prior_grade_hash=base.digest(previous),
                decision_hash=base.digest(base.read(RUN/"decisions.json")),new_calls=0)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    r=replay()
    target=panel.OUT/"bird_replay.json"
    if args.check:
        if r!=base.read(target):
            raise ValueError("Changed replay")
    else:
        base.save(target,r)
    for k in ("full","fixed","reranked"):
        print(k,[(m,x["released"],x["matched"]) for m,x in r[k].items() if m in ("rule","stable","v4","v4_no_probes")])
