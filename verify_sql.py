"""Independent Python oracles on small synthetic databases, never a production connection."""
from contextlib import closing
from functools import lru_cache
from itertools import combinations
import random
import re
import sqlite3

from catalog import SCHEMAS, QUESTIONS

AUDITS = 48
PUBLIC = ("example", "empty", "edge", "mixed")
ALLOW = {"min", "max", "count", "sum", "avg", "coalesce", "ifnull"}


def inside(family, key):
    """Return insertion records. No held-out state is available to the SQL generator."""
    r = random.Random(f"rr2|{family}|{key}")
    ids = [1, 2, 3, 4, 5] if key < 4 else [1]+sorted(r.sample(range(2, 55), 5))
    ref = ids + [None]
    basic, empty, edge = key == 0, key == 1, key == 2
    def rows(sample, corner, make):
        if empty:
            return []
        if basic:
            return sample
        if edge:
            return corner
        items = [make() for _ in range(r.randrange(3, 17))]
        return items + r.choices(items, k=2)
    parents = [(i,) for i in ids]
    if family == "rental":
        def booking():
            a = r.randrange(0,9)
            return r.choice(ref), a, r.choice([None, a+r.randrange(1,5)])
        bookings = rows([(1,3,7),(2,2,4),(1,5,8)],
                        [(1,0,5),(1,5,6),(2,1,None),(None,1,7),(3,7,9),(3,7,9),(4,3,4)], booking)
        return {"bikes":parents, "rentals":bookings}
    if family == "shop":
        def payment():
            return r.choice(ref), r.choice([0,1,2,3,4,5,10])
        return {"orders":parents,
                "payments":rows([(1,5),(2,4)],[(1,2),(1,2),(2,10),(3,0),(4,4),(4,3),(None,3)],payment),
                "refunds":rows([(2,4),(1,1)],[(1,4),(2,4),(2,4),(4,2),(4,2),(4,3),(None,1)],payment)}
    if family == "support":
        history=rows([(1,1),(1,0),(2,1)],[(1,1),(2,0),(1,0),(3,1),(1,1),(None,0),(3,1)],
                     lambda:(r.choice(ref),r.randrange(2)))
        history=[(idx * 3 + 1,t,c) for idx,(t,c) in enumerate(history)]
        r.shuffle(history)
        return {"tickets":parents,"updates":history}
    if family == "graph":
        routes=rows([(1,2),(2,3),(2,1)],[(1,2),(1,3),(2,3),(3,1),(3,4),(1,None),(2,2),(5,5),(1,2)],
                    lambda:(r.choice(ref),r.choice(ref)))
        return {"cities":parents, "routes":routes}
    if family == "course":
        skills = [] if empty else [1,2] if basic or edge else sorted(r.sample(range(1,6),r.randrange(5)))
        return {"learners":parents, "required":[(s,) for s in skills],
                "earned":rows([(1,1),(1,2),(2,1)],[(1,1),(1,1),(2,2),(2,3),(3,2),(3,1),(4,None),(None,2)],
                              lambda:(r.choice(ref),r.choice([1,2,3,4,5,None])))}
    if family == "inventory":
        items = [] if empty else [(1,1,4),(2,1,3),(3,1,2)] if basic else (
            [(1,1,6),(2,1,6),(3,1,5),(4,1,5),(5,2,None)] if edge else
            [(i,r.choice([1,1,1,2]),r.choice([None,0,1,2,3,3,4,8])) for i in ids])
        return {"items":items}
    raise KeyError(family)


def expected(task, data):
    family, kind = task.split(".")
    def select(i):
        if family == "rental":
            terms=[(a,b if b is not None else float("inf")) for j,a,b in data["rentals"] if j==i]
            if kind=="available":
                return not any(a<=5<b for a,b in terms)
            return any(max(a,c)<min(b,d) for (a,b),(c,d) in combinations(terms,2))
        if family == "shop":
            ps=[v for j,v in data["payments"] if j==i]
            rs=[v for j,v in data["refunds"] if j==i]
            return sum(ps)>sum(rs) if kind=="net" else bool(ps) and sum(ps)==sum(rs)
        if family == "support":
            seq=[c for _,j,c in sorted(data["updates"]) if j==i]
            if kind=="latest":
                return bool(seq) and seq[-1]==1
            return (1,0) in zip(seq,seq[1:])
        if family == "graph":
            city={j for j, in data["cities"]}
            paths={(s,d) for s,d in data["routes"] if s in city and d in city}
            if kind=="two":
                return i!=1 and (1,i) not in paths and any((1,j) in paths and (j,i) in paths for j in city)
            return any((i,j) in paths and (j,i) not in paths for j in city)
        if family == "course":
            left={s for s, in data["required"]}-{s for j,s in data["earned"] if j==i}
            return len(left)==(0 if kind=="all" else 1)
        _,cat,v=next(row for row in data["items"] if row[0]==i)
        peers=[x for j,c,x in data["items"] if j!=i and c==cat and x is not None]
        if v is None or not peers:
            return False
        return len({x for x in peers if x>v})==1 if kind=="second" else v*len(peers)>sum(peers)
    return sorted(row[0] for row in next(iter(data.values())) if select(row[0]))


def run_sql(family, data, sql):
    return execute_fixture(SCHEMAS[family], data, sql)


def execute_fixture(schema, data, sql):
    """The schema and rows come only from locally defined synthetic fixtures."""
    if not isinstance(sql,str) or len(sql)>2048 or not re.match(r"^\s*SELECT\b",sql,re.I):
        return None
    def authorize(code,a,b,*unused):
        ok = (code==sqlite3.SQLITE_SELECT or
              code==sqlite3.SQLITE_READ and a in data or
              code==sqlite3.SQLITE_FUNCTION and (b or "").lower() in ALLOW)
        return sqlite3.SQLITE_OK if ok else sqlite3.SQLITE_DENY
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(schema)
        for name, entries in data.items():
            if entries:
                placeholders=",".join("?" for _ in entries[0])
                db.executemany(f"INSERT INTO {name} VALUES({placeholders})", entries)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,8192)
        db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH,40)
        db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN,16)
        db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER,0)
        db.setlimit(sqlite3.SQLITE_LIMIT_COMPOUND_SELECT,5)
        db.set_authorizer(authorize)
        db.set_progress_handler(lambda:1,200000)
        try:
            cursor=db.execute(sql)
            if len(cursor.description)!=1:
                return None
            rows=cursor.fetchmany(16)
        except (sqlite3.Error,ValueError,OverflowError):
            return None
    if any(type(row[0]) is not int for row in rows):
        return None
    return [row[0] for row in rows]


@lru_cache(maxsize=256)
def public(task,sql):
    family=task.split(".")[0]
    tests=[]
    for k,label in enumerate(PUBLIC):
        data=inside(family,k)
        actual=run_sql(family,data,sql)
        want=expected(task,data)
        tests.append(dict(name=label,expected=want,observed=actual,
                          verdict="invalid" if actual is None else "pass" if actual==want else "fail"))
    return tests


@lru_cache(maxsize=256)
def audit(task,sql):
    family=task.split(".")[0]
    passes=0
    for key in range(1000,1000+AUDITS):
        data=inside(family,key)
        passes+=run_sql(family,data,sql)==expected(task,data)
    return passes


if __name__=="__main__":
    for task in QUESTIONS:
        print(task,[expected(task,inside(task.split(".")[0],k)) for k in range(4)])
