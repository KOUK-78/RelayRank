"""Freeze a paired acceptance experiment. No model inference or test outcome is run here."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
import re
import sqlite3
import sys

import numpy as np
import adaptive_router as ar
import models
from benchmark_intake import ROOT, DATA, RECORD, SOURCES, validate, write_new

LOCK = RECORD/"method.json"
FILES = ("RELEASE_PROTOCOL.md","benchmark_intake.py","release_study.py","models.py",
         "scoring_preflight.py","results/release_study/scoring.json",
         "reference_check.py","results/release_study/references.json",
         "adaptive_router.py","external_eval.py","results/router_v1/panel.json",
         "results/release_study/spider.json","results/release_study/bird.json",
         "results/release_study/split.json")
WORDS = set("""select from where group by order limit having count avg sum min max case when then else end
            cast as join left inner right outer cross on distinct union all except intersect asc desc
            and or like between in is null not exists over partition round offset""".split())


def sha(b):
    return hashlib.sha256(b).hexdigest()


def template(sql):
    # Conservative overlap screen for repeated abstract SQL shapes. No values enter the report.
    sql = re.sub(r"""'(?:''|[^'])*'|"(?:""|[^"])*"|`[^`]*`|\[[^\]]*\]"""," v ",sql.lower())
    return " ".join(t if t in WORDS or not t[0].isalnum() else "_"
                    for t in re.findall(r"[a-z0-9_]+|[()+*/=,<>-]",sql))


def card(db):
    tables = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    lines=[]
    for (name,) in tables:
        cols = db.execute("SELECT name FROM pragma_table_info(?) ORDER BY cid",(name,))
        lines.append(name+"("+", ".join(row[0] for row in cols)+")")
    return "\n".join(lines)


def prompt(schema, question, evidence):
    return ("SQLite schema:\n"+schema+"\nQuestion: "+question+"\nEvidence: "+evidence+
            '\nReturn a JSON object with only "sql", one read-only SELECT, requested columns only. No explanation.')


def inputs(source):
    path=DATA/source/"dev.json"
    for i,r in enumerate(json.loads(path.read_text(encoding="utf-8-sig"))):
        idx=i if source=="spider" else r["question_id"]
        yield f"{source}:{idx}",r["db_id"],r["question"],r.get("evidence") or "",r["query" if source=="spider" else "SQL"]


def compile_check(db, sql):
    if not re.match(r"^\s*(SELECT|WITH)\b",sql,re.I):
        return False
    try:
        db.execute("EXPLAIN QUERY PLAN "+sql).fetchall()
        return True
    except sqlite3.Error:
        return False


def split():
    queues=defaultdict(list)
    for src in SOURCES:
        meta=validate(src,True)
        if meta["prior"]!=144 or meta["prior_reference_matches"]!=144:
            raise ValueError("Unexpected edition or prior-reference drift")
        for key,name,q,e,ref in inputs(src):
            assert meta["records"][key]["db"]==name
            queues[src,name].append((key,q,e,ref,meta["records"][key]["split"]))
    rows=[]
    seen=set()
    qseen=set()
    for (source,name),tasks in sorted(queues.items()):
        path=DATA/source/(name+".sqlite")
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            schema=card(db)
            for key,q,e,ref,role in tasks:
                text=prompt(schema,q,e)
                rows.append(dict(task=key,db=name,role=role,prompt=sha(text.encode()),
                                 question=sha(" ".join(q.casefold().split()).encode()),
                                 shape=sha(template(ref).encode()),compiles=compile_check(db,ref)))
    # Keep the evaluation denominator intact. Drop development examples overlapping
    # with held-out shapes, then drop fitting examples overlapping with calibration.
    for split_name in ("evaluate","calibrate","fit"):
        current=[r for r in rows if r["role"]==split_name]
        for r in current:
            if r["shape"] in seen or r["question"] in qseen:
                r["role"]="overlap"
        seen.update(r["shape"] for r in current if r["role"]==split_name)
        qseen.update(r["question"] for r in current if r["role"]==split_name)
    return {"rows":rows,"counts":{s:dict(Counter(r["role"] for r in rows if r["task"].startswith(s+":"))) for s in SOURCES},
            "compile_failures":[r["task"] for r in rows if not r["compiles"]]}


def verify_split(obj):
    rows=obj["rows"]
    ids={r["task"] for r in rows}
    if len(ids)!=len(rows) or len(rows)!=2568:
        raise ValueError("Incomplete or repeated IDs")
    prior={r["task"] for r in json.loads((ROOT/"results/router_v1/panel.json").read_text())["panel"]}
    if prior & {r["task"] for r in rows if r["role"]=="evaluate"}:
        raise ValueError("Reused question in evaluation")
    for field in ("db","shape","question"):
        groups=defaultdict(set)
        for r in rows:
            if r["role"] in ("evaluate","calibrate","fit"):
                groups[r[field]].add(r["role"])
        if any(len(v)>1 for v in groups.values()):
            raise ValueError("Cross-split "+field)
    for s in SOURCES:
        counts=Counter(r["role"] for r in rows if r["task"].startswith(s+":"))
        if counts!=obj["counts"][s] or any(not counts[k] for k in ("fit","calibrate","evaluate")):
            raise ValueError("Invalid partition")


def features(question,draft,second):
    """Only public signals. Arguments are Candidate observations on one execution each."""
    same=draft.signature is not None and draft.signature==second.signature
    return draft.x+second.x+(int(same),int('order' in question.lower()))


def decide(draft,second,score,threshold):
    valid=draft.signature is not None
    return {"agreement":valid and draft.signature==second.signature,
            "learned":valid and score is not None and score>=threshold,
            "executable":valid}


def fit_selector(records):
    """Each record must come from a locked development task. Never fit on audit labels."""
    expected={r["task"]:r["role"] for r in check()["rows"] if r["role"] in ("fit","calibrate")}
    if len(records)!=len(expected) or {r["task"] for r in records}!=set(expected):
        raise ValueError("Unexpected training roster")
    limits=json.loads((RECORD/"scoring.json").read_text())["sources"]
    skip={k for block in limits.values() for k in block["limited"]}
    usable=[r for r in records if r["task"] not in skip and r["valid"]]
    train=[r for r in usable if expected[r["task"]]=="fit"]
    cal=[r for r in usable if expected[r["task"]]=="calibrate"]
    y=np.array([int(r["match"]) for r in train])
    if set(y)!={0,1}:
        raise ValueError("Need two classes")
    model=ar.Logistic().fit([r["features"] for r in train],y)
    cutoff=ar.cutoff([(model.predict(r["features"]),bool(r["match"])) for r in cal])
    return model,cutoff


def summarize(records):
    """1 for match, 0 for mismatch, None for withheld. Missing observations are errors."""
    if not records or any(x not in (0,1,None) for x in records):
        raise ValueError("Bad outcomes")
    n=len(records)
    m=records.count(1)
    w=records.count(0)
    return dict(n=n,matched=m,mismatched=w,withheld=n-m-w,calls=2*n,
                risk=w/(m+w) if m+w else None,coverage=(m+w)/n,match_yield=m/n)


def qualifies(control, learned):
    if set(control)!=set(SOURCES) or set(learned)!=set(SOURCES):
        raise ValueError("Both datasets required")
    gain=0
    n=0
    for s in SOURCES:
        a,b=control[s],learned[s]
        if a["n"]!=b["n"] or a["calls"]!=b["calls"] or b["calls"]!=2*b["n"]:
            raise ValueError("Unequal cost or denominator")
        gain+=b["matched"]-a["matched"]
        n+=b["n"]
    return 50*gain>=n and all(r["coverage"]>=.15 and r["risk"] is not None and r["risk"]<=.10
                             for r in learned.values())


def fingerprints():
    return {p:sha((ROOT/p).read_bytes().replace(b"\r\n",b"\n")) for p in FILES}


def check():
    lock=json.loads(LOCK.read_text())
    if lock["files"]!=fingerprints() or lock["models"]!=models.DIGESTS or lock["decoding"]!=models.OPTIONS:
        raise ValueError("Locked inputs changed")
    doc=json.loads((RECORD/"split.json").read_text())
    verify_split(doc)
    print(doc["counts"],len(doc["compile_failures"]),"reference compilation failures")
    return doc


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["prepare","freeze","check","verify-data"])
    args=p.parse_args()
    if args.mode=="prepare":
        obj=split()
        verify_split(obj)
        print(obj["counts"],obj["compile_failures"][:15],len(obj["compile_failures"]))
        write_new(RECORD/"split.json",json.dumps(obj,sort_keys=True,indent=2)+"\n")
    else:
        if args.mode=="freeze":
            obj=json.loads((RECORD/"split.json").read_text())
            verify_split(obj)
            if split()!=obj:
                raise ValueError("Input drift")
            meta=dict(files=fingerprints(),models=models.DIGESTS,decoding=models.OPTIONS,
                      versions=[sys.version.split()[0],sqlite3.sqlite_version,np.__version__],
                      date_ist="2026-12-24",kind="local pre-outcome protocol")
            write_new(LOCK,json.dumps(meta,sort_keys=True,indent=2)+"\n")
        doc=check()
        if args.mode=="verify-data" and split()!=doc:
            raise ValueError("Data replay failed")

