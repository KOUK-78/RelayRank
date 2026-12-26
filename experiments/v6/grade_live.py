"""Verify and score the complete paired collection after decisions have been recorded."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from catalog import message
from load_live import summarize
from models import DIGESTS, MODELS, OPTIONS, fingerprint
from stress import fresh_count, stress
from verify_sql import PUBLIC, audit, public, AUDITS
from .collect_live import schedule
from .live import prompt


def verify_row(row):
    task, sql = row["task"], row["candidate"]
    checks = public(task, sql)
    passed = tuple(c["name"] for c in checks) == PUBLIC and all(c["verdict"] == "pass" for c in checks)
    strict = passed and stress(task, sql)["passed"]
    sent = strict and row["elapsed_ms"] <= 2000
    text = prompt(task) if row["style"] == "predicate" else message(task)
    if (row["calls"] != 1 or row["deadline_ms"] != 2000 or row["prompt_hash"] != fingerprint(text)
            or row["public_pass"] != passed or row["strict_pass"] != strict
            or row["answer"] != (sql if sent else None)
            or not 0 <= row["public_ms"] <= row["elapsed_ms"] < float("inf")):
        raise ValueError("Inconsistent decision")
    return passed and audit(task, sql) == AUDITS and fresh_count(task, sql) == 48


def classify(row, gate):
    released = dict(public=row["public_pass"], strict=row["strict_pass"],
                    deadline=row["answer"] is not None)[gate]
    return dict(ms=round(row["public_ms" if gate == "public" else "elapsed_ms"], 3),
                release=released, verified=released and row["verified"])


def comparison(records):
    result = {}
    for gate in ("public", "strict", "deadline"):
        sides = {}
        for style in ("original", "predicate"):
            sides[style] = [classify(r, gate) for r in records if r["style"] == style]
        def state(r):
            return "verified" if r["verified"] else "wrong" if r["release"] else "withheld"
        moves = Counter(state(x)+"_to_"+state(y) for x,y in zip(*sides.values(), strict=True))
        result[gate] = {k: summarize(v) for k,v in sides.items()}
        result[gate]["transitions"] = dict(sorted(moves.items()))
    return result


def grade(path):
    data = path.read_bytes()
    header, *lines = map(json.loads, data.splitlines())
    if header["digests"] != DIGESTS or header["options"] != OPTIONS:
        raise ValueError("Model or settings drift")
    startup = [r for r in lines if "startup_ms" in r]
    rows = [r for r in lines if "startup_ms" not in r]
    if ([r["model"] for r in startup] != list(MODELS) or
            [(r["model"],r["repeat"],r["task"],r["style"]) for r in rows] != list(schedule())
            or any("error" in r for r in rows)):
        raise ValueError("Only a complete paired run can be scored")
    for row in rows:
        row["verified"] = verify_row(row)
    # An empty preload did not eliminate first-generation startup in either block.
    # Remove both members of each first pair only for a descriptive sensitivity.
    first = list(schedule())[0][2]
    later = [r for r in rows if r["repeat"] != 0 or r["task"] != first]
    return dict(header=header, private_sha256=sha256(data).hexdigest(), startup=startup,
                prompts=sorted(set(r["prompt_hash"] for r in rows)),
                calls=len(rows), pairs=len(rows)//2, pooled=comparison(rows),
                first_decision_ms=[round(r["elapsed_ms"],3) for r in rows
                                   if r["repeat"] == 0 and r["task"] == first and r["style"] == "original"],
                excluding_first_pairs=comparison(later),
                models={m:comparison([r for r in rows if r["model"] == m]) for m in MODELS})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = grade(args.path)
    with args.output.open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    print(json.dumps(report["pooled"], indent=2))
