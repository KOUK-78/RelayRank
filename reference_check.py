"""Preflight public reference SELECTs on isolated copies. Persist no row values."""
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
import json
import sqlite3

from benchmark_intake import DATA, RECORD, SOURCES, validate, write_new
from release_study import inputs

MAX_ROWS=100000
MAX_TICKS=20000


@contextmanager
def instance(file):
    with closing(sqlite3.connect(":memory:",cached_statements=0)) as db:
        with closing(sqlite3.connect(file.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as src:
            src.execute("PRAGMA trusted_schema=OFF")
            src.backup(db)
        db.text_factory=lambda b:b.decode("utf-8","replace")
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1024**2)
        db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 16384)
        db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 256)
        def allow(op, a, b, *_):
            allowed = op in (sqlite3.SQLITE_READ,sqlite3.SQLITE_SELECT) or (
                op==sqlite3.SQLITE_FUNCTION and str(b).lower() not in
                {"load_extension","readfile","writefile","random","randomblob"})
            return sqlite3.SQLITE_OK if allowed else sqlite3.SQLITE_DENY
        db.set_authorizer(allow)
        yield db


def smoke(db,sql):
    ticks=0
    def stop():
        nonlocal ticks
        ticks+=1
        return ticks>=MAX_TICKS
    db.set_progress_handler(stop,10000)
    try:
        with closing(db.execute(sql)) as cursor:
            n=0
            while batch:=cursor.fetchmany(128):
                n+=len(batch)
                if n>MAX_ROWS:
                    return "row_limit"
        return "ok"
    except (sqlite3.Error, OverflowError, ValueError):
        return "instruction_limit" if ticks>=MAX_TICKS else "execution_error"
    finally:
        db.set_progress_handler(None,0)


def run():
    obj={"sqlite":sqlite3.sqlite_version,"sources":{}}
    for source in SOURCES:
        validate(source,True)
        groups=defaultdict(list)
        for k,db,_,_,sql in inputs(source):
            groups[db].append((k,sql))
        states={}
        for db,batch in sorted(groups.items()):
            with instance(DATA/source/(db+".sqlite")) as con:
                for task,sql in batch:
                    states[task]=smoke(con,sql)
            print(source,db,len(batch),flush=True)
        obj["sources"][source]=dict(counts=dict(Counter(states.values())),
            failures={k:v for k,v in states.items() if v!="ok"})
    print(obj)
    write_new(RECORD/"references.json",json.dumps(obj,sort_keys=True,indent=2)+"\n")


if __name__=="__main__":
    run()
