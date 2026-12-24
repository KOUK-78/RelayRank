"""Import only official development files, keep raw data private, publish checksums and IDs."""
from collections import Counter
from contextlib import closing
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import tempfile
import zipfile

from external_inputs import write_new

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "development"
RECORD = ROOT / "results" / "release_study"
SOURCES = {"spider":"https://drive.google.com/file/d/1403EGqzIDoHMdQF4c9Bkyl7dZLZ5Wt6J/view",
           "bird":"https://bird-bench.oss-cn-beijing.aliyuncs.com/dev.zip"}
EXPECTED = {"spider":(1034,20), "bird":(1534,11)}
# Exclude domain neighbours along with the eight previously inspected databases.
NEIGHBOURS = {"singer","orchestra","dog_kennels","student_transcripts_tracking",
              "course_teach","voter_1","formula_1","student_club","superhero"}
CALIBRATE = {"car_1","toxicology"}


def digest(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def one(z, leaf):
    matches = [p for p in z.infolist() if PurePosixPath(p.filename).name==leaf
               and "__MACOSX" not in p.filename and "test_database/" not in p.filename]
    if len(matches)!=1:
        raise ValueError(f"Expected one {leaf}, found {len(matches)}")
    return matches[0]


def copy_member(z, item, target, limit):
    if item.file_size > limit:
        raise ValueError("Unexpected input size")
    # Never use archive paths as output paths.
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as temp:
        scratch = Path(temp.name)
    try:
        with z.open(item) as src, scratch.open("wb") as dest:
            shutil.copyfileobj(src,dest,1024*1024)
        if target.exists():
            if digest(target)!=digest(scratch):
                raise ValueError(f"Preserving earlier {target.name}")
        else:
            scratch.rename(target)
    finally:
        scratch.unlink(missing_ok=True)


def db_check(path):
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        if db.execute("PRAGMA quick_check(1)").fetchone()!=("ok",):
            raise ValueError("SQLite integrity failed for "+path.name)
        n = db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
        if not n:
            raise ValueError("No tables")
    return dict(sha256=digest(path),tables=n,bytes=path.stat().st_size)


def plan(source, items, old):
    prior = {x["task"]: x for x in old if x["task"].startswith(source+":")}
    known = {v["db"] for v in prior.values()}
    counts = Counter()
    matched = 0
    records = {}
    for i,r in enumerate(items):
        db = r["db_id"]
        if not re.fullmatch(r"[a-zA-Z0-9_]+",db):
            raise ValueError("Invalid database identifier")
        idx = i if source=="spider" else r["question_id"]
        task = f"{source}:{idx}"
        ref = r["query" if source=="spider" else "SQL"]
        h = hashlib.sha256(" ".join(ref.split()).encode()).hexdigest()
        if task in records or type(idx) is not int:
            raise ValueError("Invalid or repeated task")
        if task in prior and (prior[task]["db"],prior[task]["ref_hash"])==(db,h):
            matched+=1
        split = ("calibrate" if db in CALIBRATE else "fit") if db in known else (
            "exclude" if db in NEIGHBOURS else "evaluate")
        records[task] = dict(db=db,split=split)
        counts[split]+=1
    return dict(prior=len(prior),prior_reference_matches=matched,counts=dict(counts),records=records)


def ingest(source, archive):
    folder = DATA/source
    with zipfile.ZipFile(archive) as z:
        copy_member(z,one(z,"dev.json"),folder/"dev.json",128*1024**2)
        items=json.loads((folder/"dev.json").read_text(encoding="utf-8-sig"))
        names=sorted(set(x["db_id"] for x in items))
        if (len(items),len(names))!=EXPECTED[source]:
            raise ValueError("Unexpected benchmark edition. Use a new protocol.")
        old=json.loads((ROOT/"results/router_v1/panel.json").read_text())["panel"]
        groups=plan(source,items,old)
        inner = [p for p in z.infolist() if p.filename.endswith("/dev_databases.zip")
                 or p.filename=="dev_databases.zip"]
        if inner:
            copy_member(z,one(z,"dev_databases.zip"),folder/"dev_databases.zip",10*1024**3)
        with zipfile.ZipFile(folder/"dev_databases.zip" if inner else archive) as dbs:
            for name in names:
                copy_member(dbs,one(dbs,name+".sqlite"),folder/(name+".sqlite"),8*1024**3)
    databases = {name:db_check(folder/(name+".sqlite")) for name in names}
    obj=dict(source=source,url=SOURCES[source],archive_sha256=digest(archive),
             questions_sha256=digest(folder/"dev.json"),databases=databases,**groups)
    write_new(RECORD/(source+".json"),json.dumps(obj,sort_keys=True,indent=2)+"\n")
    print(source,len(items),len(names),groups["counts"],"prior references",groups["prior_reference_matches"])


def validate(source, private=False):
    doc=json.loads((RECORD/(source+".json")).read_text())
    records=doc["records"]
    if (len(records),len(doc["databases"]))!=EXPECTED[source]:
        raise ValueError("Unexpected size")
    if Counter(r["split"] for r in records.values())!=doc["counts"]:
        raise ValueError("Invalid split totals")
    for name,info in doc["databases"].items():
        if not re.fullmatch(r"[a-zA-Z0-9_]+",name) or len({r["split"] for r in records.values() if r["db"]==name})!=1:
            raise ValueError("Invalid schema split")
        if private and digest(DATA/source/(name+".sqlite"))!=info["sha256"]:
            raise ValueError("SQLite file changed")
    if private and digest(DATA/source/"dev.json")!=doc["questions_sha256"]:
        raise ValueError("Question file changed")
    return doc


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",choices=SOURCES)
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--private",action="store_true")
    args=parser.parse_args()
    if args.archive:
        ingest(args.source,args.archive)
    print(validate(args.source,args.private)["counts"])
