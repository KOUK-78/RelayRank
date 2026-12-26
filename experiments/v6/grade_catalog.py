"""Audit the sealed operation choices, including fresh signed-ID fixtures."""
from collections import Counter
from hashlib import sha256
from itertools import product
import argparse
import json
from pathlib import Path

from catalog import QUESTIONS
from models import DIGESTS, fingerprint
from stress import fresh_count, augmented
from verify_sql import audit, AUDITS, expected, run_sql
from .catalog_route import eligible
from .operations import compile_sql, instruction
from load_live import summarize


def signed(family, key):
    data = augmented(family, key)
    parent = next(iter(data))
    ids = [r[0] for r in data[parent]]
    mapping = dict(zip(ids, (1, 0, -1, -21, 19, 1024), strict=True))
    for table in data:
        columns = ((0,1) if table == "routes" else (1,) if table == "updates"
                   else () if table == "required" else (0,))
        data[table] = [tuple(mapping.get(v,v) if i in columns else v for i,v in enumerate(row))
                       for row in data[table]]
    return data


def extra_pass(task, sql):
    family = task.split(".")[0]
    for key in range(51000, 51096):
        data = signed(family, key)
        if run_sql(family, data, sql) != expected(task, data):
            return False
    return True


def grade(path):
    raw = path.read_bytes()
    header, *rows = map(json.loads, raw.splitlines())
    if DIGESTS[header["model"]] != header["digest"]:
        raise ValueError("Digest mismatch")
    schedule = product(range(2), QUESTIONS, ("model","search"))
    total = {arm:[] for arm in ("model","search")}
    reasons = {arm:Counter() for arm in total}
    for (i, task, arm), row in zip(schedule, rows, strict=True):
        if ((i, task, arm) != (row["repeat"],row["task"],row["arm"]) or "error" in row
                or row["calls"] != int(arm=="model") or row["checked"] != (1 if arm=="model" else 6)):
            raise ValueError("Incomplete or unpaired collection")
        if arm=="model" and (row["prompt_hash"] != fingerprint(instruction(task))
                             or row["model"] != header["model"]):
            raise ValueError("Model or prompt drift")
        release = row["operation"] is not None
        if release != (row["passed"]==1 and row["ms"]<=2000):
            raise ValueError("Invalid decision")
        verified = False
        if release:
            sql = compile_sql(task, row["operation"])
            if not eligible(task, sql):
                raise ValueError("Ineligible operation")
            verified = audit(task, sql)==AUDITS and fresh_count(task, sql)==48 and extra_pass(task, sql)
        reason = ("verified" if verified else "wrong" if release else
                  "late" if row["ms"]>2000 else "ambiguous" if row["passed"]>1 else "no_pass")
        reasons[arm][reason]+=1
        total[arm].append(dict(release=release, verified=verified, ms=round(row["ms"],3)))
    return dict(header=header, private_sha256=sha256(raw).hexdigest(), reasons=reasons,
                arms={k:dict(summarize(v),calls=sum(r["calls"] for r in rows if r["arm"]==k),
                             candidates=sum(r["checked"] for r in rows if r["arm"]==k))
                      for k,v in total.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = grade(args.path)
    with args.output.open("x",encoding="utf8") as f:
        json.dump(result,f,indent=2)
        f.write("\n")
    print(result["arms"])
