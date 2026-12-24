"""One disputed foreign-key join. Check separately without overwriting primary grades."""
import sqlite3
from contextlib import closing

import external_eval as ev
import release_eval as base
import router4_panel as panel
from reference_check import instance


def check():
    key="train:5865"
    grades=base.read(panel.RUN/"grades.json")
    summary=base.read(panel.OUT/"report.json")
    if base.digest(grades)!=summary["grades"]:
        raise ValueError("Grades changed")
    r=next(row for row in grades if row["task"]==key)
    source=panel.inputs()[5865]
    name=source["db_id"]
    if not r["v4"] or r["db"]!=name or r["match"]!=0:
        raise ValueError("Case changed")
    with closing(sqlite3.connect(panel.data_path(name).resolve().as_uri()+"?mode=ro",uri=True)) as db:
        links={tuple(x.lower() for x in row[2:5]) for row in db.execute("PRAGMA foreign_key_list(TRANSACTIONS_LOTS)")}
        if ("lots","lot_id","lot_id") not in links:
            raise ValueError("Schema changed")
    with closing(sqlite3.connect(panel.DB.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        jobs=panel.jobs(*panel.check())
        saved=panel.collector.saved(db,jobs)
        draft=next(x["sql"] for job,x in zip(jobs,saved,strict=True) if job[0]==key)
    ref=source["query"]
    revised=ref.replace("T1.lot_id  =  T2.transaction_id","T1.lot_id  =  T2.lot_id")
    if ref==revised:
        raise ValueError("Unexpected SQL form")
    changes=[]
    for version in ("original","audit_a","audit_b"):
        with instance(panel.data_path(name,version)) as db:
            a,b,c=(ev.execute(db,sql,ev.ordered(ref)) for sql in (draft,ref,revised))
            if None in (a,b,c):
                raise ValueError("No usable result")
            changes.append([int(a==b),int(a==c)])
    if [x[0] for x in changes]!=r["checks"] or not all(x[1] for x in changes):
        raise ValueError("Sensitivity result changed")
    return dict(kind="post-hoc sensitivity only",task=key,original_and_alternative=changes,
                primary=summary["grades"],adjudicated=False)


if __name__=="__main__":
    case=check()
    base.save(panel.OUT/"join_sensitivity.json",case)
    print(case)
