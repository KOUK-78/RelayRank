"""Week 3 prospective pilot. No imports into model training or the six-family registry."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random
import time

from models import ROOT, MODELS, DIGESTS, OPTIONS, fingerprint, generate, private_server
from verify_sql import execute_fixture

SCHEMA = ("CREATE TABLE members(id INTEGER PRIMARY KEY); "
          "CREATE TABLE loans(member_id INTEGER, due_day INTEGER NOT NULL, returned_day INTEGER);")
TASKS = {
    "overdue": "Return member IDs with at least one unreturned loan due strictly before day 10.",
    "finished": "Return member IDs who returned at least one loan and have no unreturned loans.",
}
GOLD = {
    "overdue": """SELECT m.id FROM members m WHERE EXISTS
        (SELECT 1 FROM loans l WHERE l.member_id=m.id AND l.returned_day IS NULL AND l.due_day<10)
        ORDER BY m.id""",
    "finished": """SELECT m.id FROM members m WHERE EXISTS
        (SELECT 1 FROM loans l WHERE l.member_id=m.id AND l.returned_day IS NOT NULL)
        AND NOT EXISTS (SELECT 1 FROM loans l WHERE l.member_id=m.id AND l.returned_day IS NULL)
        ORDER BY m.id""",
}
PUBLIC = tuple(range(4))
GATE = tuple(range(100,108))
AUDIT = tuple(range(900,948))
LIMIT_S = 300
LOG = ROOT/"results"/"library_pilot.jsonl"
LOCK = ROOT/"results"/"protocol_lock.json"
ORDER = tuple((name,m) for m in MODELS for name in TASKS)


def fixture(key):
    hand = [
        [(1,8,None),(2,7,9),(3,10,None)],
        [],
        [(1,6,7),(1,12,None),(2,7,8),(2,7,8),(None,5,None),(98,4,None),(4,9,None)],
        [(1,10,None),(2,9,10),(3,9,None),(3,9,None),(4,8,9),(4,5,None),(5,8,0)],
    ]
    if key in PUBLIC:
        members=list(range(1,6))
        loans=hand[key]
    else:
        rng=random.Random(f"relay-library-v1/{key}")
        members=sorted(rng.sample(range(1,80),7))
        loans=[(rng.choice(members+[None,98]),rng.randint(4,13),rng.choice([None,None,0,6,8,10]))
               for _ in range(rng.randint(3,22))]
        loans.extend([loans[0], (members[-1],10,None), (98,5,None)])
        rng.shuffle(loans)
    return {"members":[(i,) for i in members],"loans":loans}


def expected(task, data):
    ids={m for m, in data["members"]}
    active={m for m,_,returned in data["loans"] if returned is None}
    if task=="overdue":
        wanted={m for m,due,r in data["loans"] if r is None and due<10}
    elif task=="finished":
        wanted={m for m,_,r in data["loans"] if r is not None}-active
    else:
        raise KeyError(task)
    return sorted(ids & wanted)


def check(task, sql, keys):
    for key in keys:
        rows=fixture(key)
        want=expected(task,rows)
        got=execute_fixture(SCHEMA,rows,sql)
        if want!=got:
            return dict(key=key,expected=want,observed=got)
    return None


def validate_gold():
    n=0
    for task in TASKS:
        for key in PUBLIC+GATE+AUDIT:
            if check(task,GOLD[task],[key]) is not None:
                raise ValueError(f"Oracle disagreement for {task} on {key}")
            n+=1
    return n


def prompt(task, previous=None):
    text=(f"SQLite database: {SCHEMA}\n{TASKS[task]} A NULL returned_day means unreturned. "
          "Only registered members count. Return one column of unique integer IDs ascending. "
          "Return only JSON with a single sql field containing one read-only SELECT. No WITH or window functions.")
    if previous is None:
        return text
    problem=check(task,previous,PUBLIC)
    if problem is None:
        raise ValueError("No public failure")
    feedback=dict(rows=fixture(problem["key"]),expected=problem["expected"],observed=problem["observed"])
    return text+"\nCorrect this draft using the public example. Generalize beyond it.\n"+previous+"\n"+json.dumps(feedback)


def lock_data():
    paths=["PROTOCOL.md","holdout.py","verify_sql.py","models.py","relay_smoke.py",
           "routing_records.jsonl","diagnostic_records.jsonl","smoke_results.jsonl"]
    return dict(sha256_lf={p:sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
                           for p in paths},models=DIGESTS,options=OPTIONS,
                draft_fingerprints={task:fingerprint(prompt(task)) for task in TASKS},
                reference_checks=validate_gold())


def verify_lock():
    if json.loads(LOCK.read_text(encoding="utf8"))!=lock_data():
        raise ValueError("Protocol or inputs changed")


def valid(row,task,source,arm,model,text):
    return all(row.get(k)==v for k,v in dict(task=task,source=source,arm=arm,
                model=model,digest=DIGESTS[model],prompt_hash=fingerprint(text)).items())


def replay(records):
    index={(row["task"],row["source"],row["arm"]):row for row in records}
    if len(index)!=len(records):
        raise ValueError("Duplicate record")
    def read(task,source,arm,model,text):
        row=index.pop((task,source,arm),None)
        if not row or not valid(row,task,source,arm,model,text):
            raise ValueError("Missing or mismatched record")
        return row
    output=[]
    for task,source in ORDER:
        draft=read(task,source,"draft",source,prompt(task))
        failed=check(task,draft["sql"],PUBLIC)
        revision=None
        if not draft["failure"] and failed:
            revision=read(task,source,"guided",MODELS[1],prompt(task,draft["sql"]))
        for policy in ("draft","guided"):
            row=revision if policy=="guided" and revision is not None else draft
            reason=row["failure"]
            if not reason and check(task,row["sql"],PUBLIC):
                reason="public"
            if not reason and check(task,row["sql"],GATE):
                reason="gate"
            audit=None if reason else check(task,row["sql"],AUDIT)
            output.append(dict(task=task,source=source,policy=policy,calls=1+int(row is not draft),
                               result="abstain" if reason else "wrong" if audit else "verified",
                               reason=reason,first_audit_failure=audit))
    if index:
        raise ValueError("Unexpected branch")
    summary={}
    for name in ("draft","guided"):
        runs=[r for r in output if r["policy"]==name]
        c=Counter(r["result"] for r in runs)
        accepted=c["verified"]+c["wrong"]
        calls=sum(r["calls"] for r in runs)
        summary[name]=dict(verified=c["verified"],wrong=c["wrong"],withheld=c["abstain"],calls=calls,
                           coverage=accepted/len(runs),risk=c["wrong"]/accepted if accepted else None,
                           utility=(c["verified"]-2*c["wrong"]-.05*(calls-len(runs)))/len(runs))
    return dict(runs=output,summary=summary)


def collect(path=LOG):
    verify_lock()
    if path.exists():
        raise FileExistsError("Frozen log exists. Use replay.")
    with private_server(21632):
        with path.open("x",encoding="utf8",newline="\n") as f:
            def ask(task,source,arm,model,text):
                print(task,source,arm,model,flush=True)
                start=time.monotonic()
                try:
                    record=generate(21632,model,text,LIMIT_S)
                    reason=None if record["sql"] else "empty"
                    if time.monotonic()-start>LIMIT_S:
                        reason="timeout"
                except (OSError,RuntimeError,ValueError,KeyError) as e:
                    reason="timeout" if isinstance(e,TimeoutError) else "service"
                    record=dict(sql="",model=model,digest=DIGESTS[model],prompt_hash=fingerprint(text))
                record.update(task=task,source=source,arm=arm,failure=reason)
                f.write(json.dumps(record,sort_keys=True)+"\n")
                f.flush()
                return record
            drafts={(task,source):ask(task,source,"draft",source,prompt(task)) for task,source in ORDER}
            for (task,source),r in drafts.items():
                if not r["failure"] and check(task,r["sql"],PUBLIC):
                    ask(task,source,"guided",MODELS[1],prompt(task,r["sql"]))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect",action="store_true")
    args=parser.parse_args()
    verify_lock()
    if args.collect:
        collect()
    result=replay([json.loads(line) for line in LOG.read_text(encoding="utf8").splitlines()])
    print(json.dumps(result["summary"],indent=2))
