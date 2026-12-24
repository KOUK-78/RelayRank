"""Freeze a new local panel and collect two pinned candidates per prompt."""
import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path
import json
import sqlite3
import zipfile

import benchmark_intake as intake
import release_collect as collector
import release_eval as base
import release_study as s
from router2_data import RUN as PREV
from router2_pfn import CHECKPOINT, FEATURES

RUN=s.ROOT/"runtime/router_v3"
OUT=s.ROOT/"results/router_v3"
DATA=s.ROOT/"data/router_v3"
DB=RUN/"collection.sqlite"
BIRD=("formula_1","student_club","superhero")
SPIDER=("browser_web","coffee_shop","storm_record","architecture","railway","ship_1",
        "machine_repair","wine_1","gas_company","assets_maintenance","farm","mountain_photos")
FILES=("ROUTER_V3.md","router3_rule.py","router3_panel.py","router3_pfn.py",
       "release_collect.py","release_eval.py","release_limits.py","router2_data.py","router2_pfn.py",
       "results/router_v2/seal.json","results/study_release1/commitment.json")


def lock():
    s.check()
    if s.sha(s.LOCK.read_bytes())!=collector.LOCK_HASH:
        raise ValueError("Wrong base method")
    return {p:s.sha((s.ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in FILES}


def path(src,name):
    return s.DATA/src/(name+".sqlite") if src=="bird" else DATA/(name+".sqlite")


def import_spider(archive):
    if intake.digest(archive)!=base.read(s.RECORD/"spider.json")["archive_sha256"]:
        raise ValueError("Wrong Spider edition")
    with zipfile.ZipFile(archive) as z:
        intake.copy_member(z,intake.one(z,"train_spider.json"),DATA/"questions.json",100_000_000)
        for name in SPIDER:
            intake.copy_member(z,intake.one(z,name+".sqlite"),path("spider",name),500_000_000)
            intake.db_check(path("spider",name))


def sources(public_only=True):
    for src,names in [("bird",BIRD),("spider",SPIDER)]:
        file=s.DATA/"bird/dev.json" if src=="bird" else DATA/"questions.json"
        for i,r in enumerate(json.loads(file.read_text(encoding="utf-8-sig"))):
            if r["db_id"] not in names:
                continue
            task=("bird:"+str(r["question_id"])) if src=="bird" else "train:"+str(i)
            yield src,r["db_id"],task,r["question"],r.get("evidence") or "",(
                None if public_only else r["SQL" if src=="bird" else "query"])


def build():
    code=lock()
    intake.validate("bird",True)
    prior=base.read(s.RECORD/"split.json")["rows"]
    used={r["task"] for r in prior if r["role"] in ("evaluate","calibrate","fit")}
    used.update(r["task"] for r in base.read(s.ROOT/"results/router_v1/panel.json")["panel"])
    prior_db={r["db"] for r in prior if r["task"] in used}
    prior_q={r["question"] for r in prior if r["task"] in used}
    if prior_db.intersection(BIRD+SPIDER):
        raise ValueError("Database reuse")
    schemas,hashes,rows,public={},{},[],{}
    for src,name,k,q,e,_ in sorted(sources(),key=lambda t:t[:2]):
        if name not in schemas:
            file=path(src,name)
            hashes[name]=intake.digest(file)
            with closing(sqlite3.connect(file.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as con:
                con.execute("PRAGMA trusted_schema=OFF")
                schemas[name]=s.card(con)
        h=s.sha(" ".join(q.casefold().split()).encode())
        if h in prior_q or k in used or k in public:
            raise ValueError("Duplicate or previously used question "+k)
        prompt=s.prompt(schemas[name],q,e)
        public[k]=dict(question=q,prompt=prompt)
        rows.append(dict(task=k,source=src,db=name,question=h,prompt=s.sha(prompt.encode())))
    if set(hashes)!=set(BIRD+SPIDER) or len({r["prompt"] for r in rows})!=len(rows):
        raise ValueError("Incomplete or duplicate prompts")
    # Classifier support is fixed before generation. No evaluation grades are needed.
    f=base.read(PREV/"features.json")
    if base.digest(f)!=FEATURES:
        raise ValueError("Development inputs changed")
    allowed={r["task"] for r in prior if r["role"]=="fit" and r["db"]!="california_schools"}
    train=[r for r in f if r["task"] in allowed and r["valid"] and r["match"] is not None]
    if len(train)!=110:
        raise ValueError("Training roster drift")
    doc=dict(code=code,models=s.models.DIGESTS,options=s.models.OPTIONS,base=collector.LOCK_HASH,
             databases=hashes,counts=dict(Counter(r["source"] for r in rows)),rows=rows,
             train=base.digest(train),checkpoint=CHECKPOINT,spider_questions=intake.digest(DATA/"questions.json"))
    return doc,public,train


def check():
    doc,public,train=build()
    if base.read(OUT/"panel.json")!=doc or base.read(RUN/"public.json")!=public or base.read(RUN/"train.json")!=train:
        raise ValueError("Frozen panel changed")
    print("Panel",doc["counts"],"digest",base.digest(doc),flush=True)
    return doc,public


def jobs(doc,public):
    return [(r["task"],m,public[r["task"]]["prompt"]) for m in s.models.MODELS for r in doc["rows"]]


def collect():
    roster=jobs(*check())
    with closing(sqlite3.connect(DB)) as con:
        con.execute("CREATE TABLE IF NOT EXISTS calls(seq INTEGER PRIMARY KEY,task TEXT,body TEXT,checksum TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS pending(seq INTEGER PRIMARY KEY)")
        records=collector.saved(con,roster)
        if con.execute("SELECT count(*) FROM pending").fetchone()[0]:
            raise RuntimeError("Review uncertain call. Automatic retry disabled")
        if len(records)==len(roster):
            return
        old=collector.STATUS
        collector.STATUS=RUN/"progress.json"
        try:
            with s.models.private_server(21863):
                collector.update(records,len(roster),"running")
                collector.collect(con,roster,records,21863)
        except BaseException:
            collector.update(records,len(roster),"interrupted")
            raise
        finally:
            collector.STATUS=old
        print("Completed",len(records),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("mode",choices=["freeze","check","collect"])
    cli.add_argument("--archive",type=Path,default=Path.home()/"Downloads/spider_data.zip")
    args=cli.parse_args()
    if args.mode=="freeze":
        import_spider(args.archive)
        doc,public,train=build()
        base.save(RUN/"public.json",public)
        base.save(RUN/"train.json",train)
        base.save(OUT/"panel.json",doc)
    if args.mode=="collect":
        collect()
    else:
        check()
