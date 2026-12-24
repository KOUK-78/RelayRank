"""Select unused Spider train schemas, prepare row subsets, and collect pinned SQL pairs."""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import json
import re
import sqlite3
import sys
import zipfile

import benchmark_intake as intake
import probe_cases
import release_collect as collector
import release_eval as base
import release_study as study
import router3_panel as prior

RUN=study.ROOT/"runtime/router_v4"
OUT=study.ROOT/"results/router_v4"
DATA=study.ROOT/"data/router_v4"
DB=RUN/"collection.sqlite"
FILES=("router4_panel.py","router4_rule.py","ROUTER_V4.md","router3_rule.py","router3_pfn.py",
       "router2_data.py","reference_check.py","release_eval.py","release_collect.py","release_metrics.py",
       "results/router_v3/panel.json","results/schema_probe/panel.json","probe_cases.py")
SEEDS=("public_a","public_b","audit_a","audit_b")
N=200


def digest(key):
    return study.sha(("42/"+str(key)).encode())


def quoted(table):
    return '"'+table.replace('"','""')+'"'


def data_path(db,version="original"):
    if not re.fullmatch(r"[A-Za-z0-9_]+",db) or version not in ("original",*SEEDS):
        raise ValueError("Invalid identifier")
    return DATA/db/(version+".sqlite")


def inputs():
    file=prior.DATA/"questions.json"
    if intake.digest(file)!=base.read(prior.OUT/"panel.json")["spider_questions"]:
        raise ValueError("Source drift")
    return json.loads(file.read_text(encoding="utf-8-sig"))


def candidates():
    prior.check()
    old=base.read(study.RECORD/"split.json")["rows"]
    prev=base.read(prior.OUT/"panel.json")["rows"]
    used={r["db"] for r in old+prev}|set(probe_cases.CASES)
    questions={r["question"] for r in old+prev}
    shapes={r["shape"] for r in old}
    shapes.update(study.sha(study.template(q).encode()) for *_,q in prior.sources(False))
    for _,cases in probe_cases.CASES.values():
        for text,sql in cases:
            questions.add(study.sha(" ".join(text.casefold().split()).encode()))
            shapes.add(study.sha(study.template(sql).encode()))
    groups=defaultdict(list)
    for i,r in enumerate(inputs()):
        name=r["db_id"]
        q=study.sha(" ".join(r["question"].casefold().split()).encode())
        shape=study.sha(study.template(r["query"]).encode())
        if name not in used and shape not in shapes and q not in questions:
            groups[name].append(dict(db=name,task=f"train:{i}",question=q,shape=shape))
    return groups


def variants(name):
    """Only alter copied tables without incoming declared FK edges. No query labels."""
    src=data_path(name)
    fingerprints={"original":intake.db_check(src)["sha256"]}
    with closing(sqlite3.connect(src.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as con:
        con.execute("PRAGMA trusted_schema=OFF")
        if con.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' OR sql LIKE 'CREATE VIRTUAL TABLE%'").fetchone():
            raise ValueError("trigger or virtual table")
        if con.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("foreign keys")
        tables=[a for a, in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        referenced={row[2].casefold() for t in tables for row in con.execute("PRAGMA foreign_key_list("+quoted(t)+")")}
        choices={}
        for table in tables:
            if table.casefold() in referenced:
                continue
            if any(r[1].casefold() in ("rowid","_rowid_","oid") for r in con.execute("PRAGMA table_info("+quoted(table)+")")):
                continue
            ids=[r[0] for r in con.execute("SELECT rowid FROM "+quoted(table)+" ORDER BY rowid")]
            if len(ids)>1:
                choices[table]=ids
        schema=study.card(con)
        changes={}
        for version,pct in zip(SEEDS,(31,63,47,76),strict=True):
            with closing(sqlite3.connect(":memory:")) as alt:
                con.backup(alt)
                alt.execute("PRAGMA trusted_schema=OFF")
                alt.execute("PRAGMA foreign_keys=ON")
                removed={}
                with alt:
                    for table,ids in choices.items():
                        order=sorted(ids,key=lambda i:digest(f"{version}/{name}/{table}/{i}"))
                        cut=max(1,min(len(ids)-1,len(ids)*pct//100))
                        rows=order[:cut]
                        alt.executemany("DELETE FROM "+quoted(table)+" WHERE rowid=?",[(v,) for v in rows])
                        removed[table]=sorted(rows)
                if not removed or base.digest(removed) in changes.values():
                    raise ValueError("indistinct row sets")
                changes[version]=base.digest(removed)
                if study.card(alt)!=schema or alt.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("constraint drift")
                blob=alt.serialize()
                target=data_path(name,version)
                if target.exists():
                    if target.read_bytes()!=blob:
                        raise FileExistsError(target)
                else:
                    with target.open("xb") as f:
                        f.write(blob)
                fingerprints[version]=intake.db_check(target)["sha256"]
    return schema,fingerprints


def select():
    groups=candidates()
    train=inputs()
    archive=Path.home()/"Downloads/spider_data.zip"
    if intake.digest(archive)!=base.read(study.RECORD/"spider.json")["archive_sha256"]:
        raise ValueError("Unexpected archive")
    seen=set()
    texts=set()
    rows=[]
    dbs={}
    skipped={}
    public={}
    with zipfile.ZipFile(archive) as z:
        for name in sorted(groups,key=digest):
            block=[]
            for item in sorted(groups[name],key=lambda r:digest(r["task"])):
                if item["shape"] in seen or item["question"] in texts or any(
                        item["shape"]==v["shape"] or item["question"]==v["question"] for v in block):
                    continue
                block.append(item)
                if len(block)==4:
                    break
            if len(block)!=4:
                skipped[name]="insufficient unique patterns"
                continue
            member=intake.one(z,name+".sqlite")
            if member.file_size>5_000_000:
                skipped[name]="size"
                continue
            intake.copy_member(z,member,data_path(name),5_000_000)
            try:
                schema,hashes=variants(name)
            except (sqlite3.Error,ValueError) as exc:
                skipped[name]=type(exc).__name__ if isinstance(exc,sqlite3.Error) else str(exc)
                continue
            dbs[name]=hashes
            for r in block:
                text=train[int(r["task"].split(":")[1])]["question"]
                prompt=study.prompt(schema,text,"")
                public[r["task"]]=dict(question=text,prompt=prompt)
                rows.append(dict(r,prompt=study.sha(prompt.encode())))
                seen.add(r["shape"])
                texts.add(r["question"])
            if len(dbs)==50:
                break
    print("Selected",len(dbs),len(rows),"Skipped",len(skipped),flush=True)
    if len(dbs)!=50 or len(seen)!=N or len(texts)!=N:
        raise ValueError("Incomplete")
    return dict(rows=rows,databases=dbs,skipped=skipped,public=base.digest(public)),public


def lock():
    return dict(code={p:study.sha((study.ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in FILES},
                models=study.models.DIGESTS,options=study.models.OPTIONS,base=collector.LOCK_HASH,
                train=base.read(prior.OUT/"panel.json")["train"],checkpoint=prior.CHECKPOINT,
                versions=[sys.version.split()[0],sqlite3.sqlite_version,study.np.__version__])


def freeze():
    doc,public=select()
    base.save(RUN/"public.json",public)
    base.save(RUN/"train.json",base.read(prior.RUN/"train.json"))
    base.save(OUT/"panel.json",dict(doc,**lock()))
    check()


def check():
    study.check()
    doc=base.read(OUT/"panel.json")
    public=base.read(RUN/"public.json")
    if (any(doc[k]!=v for k,v in lock().items()) or base.digest(public)!=doc["public"]
        or base.digest(base.read(RUN/"train.json"))!=doc["train"] or intake.digest(study.LOCK)!=doc["base"]):
        raise ValueError("Method drift")
    for name,h in doc["databases"].items():
        if len(set(h.values()))!=5 or any(intake.digest(data_path(name,v))!=value for v,value in h.items()):
            raise ValueError("Instance drift")
    rows=doc["rows"]
    if len(rows)!=N or len(public)!=N or len(doc["databases"])!=50:
        raise ValueError("Roster drift")
    for r in rows:
        p=public[r["task"]]
        if set(p)!={"question","prompt"} or study.sha(p["prompt"].encode())!=r["prompt"]:
            raise ValueError("Prompt drift")
    print("Panel",base.digest(doc),flush=True)
    return rows,public


def jobs(rows,public):
    return [(r["task"],m,public[r["task"]]["prompt"]) for m in study.models.MODELS for r in rows]


def collect():
    roster=jobs(*check())
    with closing(sqlite3.connect(DB)) as con:
        con.execute("CREATE TABLE IF NOT EXISTS calls(seq INTEGER PRIMARY KEY,task TEXT,body TEXT,checksum TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS pending(seq INTEGER PRIMARY KEY)")
        records=collector.saved(con,roster)
        if con.execute("SELECT count(*) FROM pending").fetchone()[0]:
            raise ValueError("Uncertain call")
        if len(records)==len(roster):
            return
        old=collector.STATUS
        collector.STATUS=RUN/"progress.json"
        try:
            with study.models.private_server(21871):
                collector.collect(con,roster,records,21871)
        finally:
            collector.STATUS=old


if __name__=="__main__":
    {"freeze":freeze,"check":check,"collect":collect,"preview":select}[sys.argv[1]]()
