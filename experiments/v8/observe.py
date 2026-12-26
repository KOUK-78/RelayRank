"""Compute visible signals only. Generate disjoint-purpose probe and grading files."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

import models
import router4_eval as ev
from router4_panel import digest, quoted, SEEDS
from .collect import SIZES, source, read, write, require


def path(folder, name, version="original"):
    require(name in SIZES and version in ("original", *SEEDS), "Unknown panel or version")
    return source(folder,name) if version=="original" else folder/f"{name}-{version}.sqlite"


def orphans(db):
    return {(child,parent,x[0]) for child,parent,key in (
        ("LOCATION","RESTAURANT","RESTAURANT_ID"),
        ("LOCATION","GEOGRAPHIC","CITY_NAME"),
        ("RESTAURANT","GEOGRAPHIC","CITY_NAME"))
        for x in db.execute(f"SELECT a.restaurant_id FROM {child} a LEFT JOIN {parent} b "
                            f"ON a.{key}=b.{key} WHERE b.{key} IS NULL")}


def variants(folder):
    for name in SIZES:
        db = path(folder,name)
        with closing(sqlite3.connect(db.resolve().as_uri()+"?immutable=1&mode=ro",uri=True)) as con:
            require(con.execute("PRAGMA quick_check").fetchone()==("ok",),"Damaged source")
            tables = [x[0] for x in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            require(not con.execute("SELECT 1 FROM sqlite_master WHERE type='trigger'").fetchone(),"Unexpected trigger")
            for seed, pct in zip(SEEDS,(31,63,47,76),strict=True):
                with closing(sqlite3.connect(":memory:")) as tmp:
                    con.backup(tmp)
                    tmp.execute("PRAGMA trusted_schema=OFF")
                    if name=="restaurants":
                        # Pinned SQLite conversion references a nonexistent GEOGRAPHIC key.
                        prior = orphans(tmp)
                        tmp.execute("PRAGMA foreign_keys=OFF")
                    else:
                        tmp.execute("PRAGMA foreign_keys=ON")
                    for table in tables:
                        # Keep related restaurant and location records together.
                        related = name=="restaurants" and table in ("LOCATION","RESTAURANT")
                        if name=="restaurants" and not related:
                            continue
                        column = "RESTAURANT_ID" if related else "rowid"
                        key = "entity" if related else table
                        if related and table=="LOCATION":
                            continue
                        ids = [v[0] for v in tmp.execute(f"SELECT {column} FROM {quoted(table)}")]
                        ids.sort(key=lambda i:digest(f"{seed}/{name}/{key}/{i}"))
                        drop = [(i,) for i in ids[:len(ids)*pct//100]]
                        for target in (["LOCATION","RESTAURANT"] if related else [table]):
                            tmp.executemany(f"DELETE FROM {quoted(target)} WHERE {column}=?",drop)
                    tmp.commit()
                    if name=="restaurants":
                        require(orphans(tmp) <= prior,"New unmatched restaurant or location")
                    else:
                        require(not tmp.execute("PRAGMA foreign_key_check").fetchone(),"FK violation")
                    dest = path(folder,name,seed)
                    blob = tmp.serialize()
                    if dest.exists():
                        require(dest.read_bytes()==blob,"Variant drift")
                    else:
                        with dest.open("xb") as f:
                            f.write(blob)


def load_calls(folder):
    rows = read(folder/"public.json")
    saved = [json.loads(line) for line in (folder/"calls.jsonl").read_text().splitlines()]
    require(len(saved)==2*len(rows)==120,"Incomplete calls")
    pairs = {}
    for i,r in enumerate(rows):
        k = r["task"]
        require(k not in pairs,"Repeated task")
        pairs[k] = (saved[i], saved[i+len(rows)])
        for model, item in zip(models.MODELS,pairs[k],strict=True):
            require(item["task"]==k and model==item["model"],"Generation roster mismatch")
            if "error" in item:
                require(item["sql"]=="","Unexpected result on failure")
            else:
                require(item["digest"]==models.DIGESTS[model] and
                        item["prompt_hash"]==models.fingerprint(r["prompt"]), "Generation drift")
    return rows,pairs


def observe(folder):
    rows,pairs = load_calls(folder)
    features,diag = ev.observe(rows,{r["task"]:r for r in rows},pairs,
                               lambda name,v="original":path(folder,name,v))
    write(folder/"features.json",features)
    write(folder/"diagnostics.json",diag)


if __name__=="__main__":
    {"variants":variants,"observe":observe}[sys.argv[1]](Path(sys.argv[2]))
