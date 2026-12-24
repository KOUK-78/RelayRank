"""Check locked scoring limits against reference SQL alone. Never cache results or model labels."""
from collections import Counter, defaultdict
import json
import sqlite3
from benchmark_intake import DATA, RECORD, SOURCES, validate, write_new
from external_eval import execute, ordered
from reference_check import instance
from release_study import inputs


def run():
    rows=json.loads((RECORD/"split.json").read_text())["rows"]
    roles={r["task"]:r["role"] for r in rows}
    summary={}
    for s in SOURCES:
        validate(s,True)
        by_db=defaultdict(list)
        for k,name,_,_,sql in inputs(s):
            if roles[k] in ("fit","calibrate","evaluate"):
                by_db[name].append((k,sql))
        missed=[]
        for name,records in sorted(by_db.items()):
            with instance(DATA/s/(name+".sqlite")) as db:
                for k,sql in records:
                    if execute(db,sql,ordered(sql)) is None:
                        missed.append(k)
        summary[s]=dict(limited=missed,by_role=dict(Counter(roles[k] for k in missed)))
        print(s, summary[s]["by_role"])
    write_new(RECORD/"scoring.json",json.dumps(dict(sqlite=sqlite3.sqlite_version,sources=summary),
                                                indent=2,sort_keys=True)+"\n")


if __name__=="__main__":
    run()
