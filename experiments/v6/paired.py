"""Compare two warm Qwen2 strategies on the same server. Grade only after collection."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from catalog import QUESTIONS, message
from load_live import summarize
from models import DIGESTS, MODELS, OPTIONS, fingerprint, private_server
from relay_smoke import request
from stress import fresh_count
from verify_sql import audit, AUDITS
from .catalog_route import eligible, prime, route
from .grade_catalog import extra_pass
from .live import decide
from .operations import compile_sql, instruction

MODEL = MODELS[0]


def schedule():
    for rep in range(2):
        for i, task in enumerate(QUESTIONS):
            arms = ("sql","operation")
            for arm in arms if (rep+i)%2 == 0 else arms[::-1]:
                yield rep, task, arm


def collect(path, port):
    with path.open("x",encoding="utf8") as out, private_server(port):
        def save(row):
            print(json.dumps(row),file=out,flush=True)
        save(dict(model=MODEL, digest=DIGESTS[MODEL], options=OPTIONS, operation_limit=5,
                  ollama=request(port,"/api/version",timeout=5)["version"], **prime(port,MODEL)))
        for rep, task, arm in schedule():
            if arm=="sql":
                row,_ = decide(port, MODEL, task, "original")
                elapsed = row["elapsed_ms"]
            else:
                row = route(task, port, MODEL, benchmark=True)
                elapsed = row["ms"]
            save(dict(repeat=rep, arm=arm, data=row))
            print(rep,task,arm,round(elapsed),flush=True)
            if "error" in row:
                raise RuntimeError("Incomplete paired run. Preserve failure and stop.")


def grade(path):
    raw = path.read_bytes()
    header,*records = map(json.loads, raw.splitlines())
    if (header["model"] != MODEL or header["digest"] != DIGESTS[MODEL] or header["options"] != OPTIONS
            or header["operation_limit"] != 5 or header["warmup_calls"] != 1):
        raise ValueError("Model settings changed")
    results = {"sql":[], "operation":[]}
    states = {"sql":[], "operation":[]}
    for (rep,task,arm), record in zip(schedule(),records,strict=True):
        row = record["data"]
        expected = message(task) if arm=="sql" else instruction(task)
        if ((record["repeat"],row["task"],record["arm"]) != (rep,task,arm) or
                row["model"] != MODEL or row["calls"] != 1 or "error" in row or
                row["prompt_hash"] != fingerprint(expected)):
            raise ValueError("Unpaired or incomplete run")
        sql = row["answer"]
        sent = sql is not None
        if arm == "sql":
            elapsed, passed = row["elapsed_ms"], row["strict_pass"]
        else:
            elapsed, passed = row["ms"], row["passed"] == 1
            if row["checked"] != 1 or (sent and compile_sql(task,row["operation"]) != sql):
                raise ValueError("Mismatched operation")
        if sent != (elapsed <= 2000 and passed) or (sent and not eligible(task,sql)):
            raise ValueError("Invalid release")
        ok = sent and audit(task,sql)==AUDITS and fresh_count(task,sql)==48 and extra_pass(task,sql)
        results[arm].append(dict(release=sent,verified=ok,ms=round(elapsed,3)))
        states[arm].append("verified" if ok else "wrong" if sent else "withheld")
    moves = Counter(a+"_to_"+b for a,b in zip(*states.values(),strict=True))
    return dict(header=header, private_sha256=sha256(raw).hexdigest(), calls=len(records),
                arms={k:summarize(v) for k,v in results.items()}, transitions=dict(moves))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",type=Path)
    parser.add_argument("--port",type=int,default=21993)
    parser.add_argument("--grade",type=Path)
    args = parser.parse_args()
    if args.grade:
        report = grade(args.path)
        with args.grade.open("x",encoding="utf8") as out:
            json.dump(report,out,indent=2)
            out.write("\n")
        print(report["arms"])
    else:
        collect(args.path,args.port)
