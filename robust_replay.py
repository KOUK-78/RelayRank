"""Exploratory follow-up. ID renaming is legal only on these opaque-key tasks."""
import argparse
from functools import lru_cache
import json
from random import Random

import signed_ids as signed
from contract_report import contrast, totals
from contract_study import (BASE, MODELS, PUBLIC, RULES, TASKS, checksum, expected, fixture,
                            load, read, reference, write_new)
from models import ROOT, fingerprint
from verify_sql import execute_fixture

AUDIT = tuple(range(8000, 8096))
OUTPUT = BASE / "robust.json"
PLAN = BASE / "robust_plan.json"
KEYS = (-1001, -1, 0, 1, 2, 1001)


def variants(family):
    d = signed.DOMAINS[family]
    for seed in PUBLIC:
        original = fixture(family, seed)
        for shift in range(len(KEYS)):
            names = {old: KEYS[(i + shift) % len(KEYS)]
                     for i, (old,) in enumerate(original[d.parent])}
            yield {d.parent: [(i,) for i in names.values()],
                   d.child: [(names.get(i, i), *row) for i, *row in original[d.child]]}


@lru_cache(maxsize=512)
def invariant(task, sql):
    d = TASKS[task][0]
    for data in variants(task.split(".")[0]):
        if execute_fixture(d.schema, data, sql) != expected(task, data):
            return False
    return True


def serve(index, task, source, rule="registered", budget=2):
    """Run the primary policy and two extra gates, returning only passing SQL."""
    result = signed.guarded(index, task, source, rule, budget)
    if result["answer"] is not None and not invariant(task, result["answer"]):
        return dict(result, state="rename_withheld", answer=None)
    return result


def challenge(family, seed):
    """Vary cardinality, key range, sparsity, repetition and child insertion order."""
    d = signed.DOMAINS[family]
    rng = Random(int(fingerprint(f"opaque-v1/{family}/{seed}")[:16], 16))
    n = 1 + seed % 10
    ids = [-1, 0, 1] + rng.sample(range(-40000, -2000), 4) + rng.sample(range(10, 9000), 3)
    rng.shuffle(ids)
    ids = ids[:n]
    children = []
    for i in ids + [None, 90000, -90000]:
        for _ in range(rng.randrange((2, 5, 7, 9)[seed % 4])):
            values = tuple(rng.choice(domain) for domain in d.values)
            if family == "trail" and values[1] is not None:
                values = (values[0], sum(values))
            children.append((i, *values))
    if children:
        children.extend(rng.choices(children, k=seed % 5))
    rng.shuffle(children)
    return {d.parent: [(i,) for i in ids], d.child: children}


def plan():
    return {"label": "Post-hoc. Both earlier cohorts and the signed audit informed design.",
            "method": "Compare raw, distinct and registered with identical extra gates. Two calls maximum.",
            "decision": "Keep the original gates. Add eight signed checks and six rotations of each of four public fixtures.",
            "endpoint": "Verified if all 96 fresh challenge cases pass. Report wrong releases, withheld and cost for every arm.",
            "audit": list(AUDIT), "inputs": {name: checksum(ROOT / name)
             for name in ("robust_replay.py", "signed_ids.py", "contract_report.py",
                          "results/contract/seal.json", "results/contract/signed.json")}}


def build():
    if read(PLAN) != plan():
        raise ValueError("Post-hoc plan or analysis changed")
    index = load()
    decisions = {(task, source, rule): serve(index, task, source, rule)
                 for task in TASKS for source in MODELS for rule in RULES}
    cases = {}
    for task, (d, _, _) in TASKS.items():
        cases[task] = []
        for seed in AUDIT:
            data = challenge(task.split(".")[0], seed)
            want = expected(task, data)
            if execute_fixture(d.schema, data, reference(task)) != want:
                raise ValueError(f"New reference mismatch on {task} at {seed}")
            cases[task].append((data, want))
    rows = []
    for (task, source, rule), decision in decisions.items():
        sql = decision["answer"]
        misses = None
        if sql is not None:
            misses = sum(execute_fixture(TASKS[task][0].schema, data, sql) != want
                         for data, want in cases[task])
        rows.append(dict(task=task, source=source, rule=rule, budget=2, state=decision["state"],
                         calls=decision["calls"], mismatches=misses,
                         outcome="withheld" if misses is None else ("wrong" if misses else "verified")))
    return dict(summary={r: totals([v for v in rows if v["rule"] == r]) for r in RULES},
                paired=contrast(rows), starts=rows, plan_sha256=checksum(PLAN))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--task", choices=TASKS)
    group.add_argument("--plan", action="store_true")
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    p.add_argument("--rule", choices=RULES, default="registered")
    p.add_argument("--source", choices=MODELS, default=MODELS[0])
    p.add_argument("--budget", choices=(1, 2), type=int, default=2)
    args = p.parse_args()
    if args.plan:
        write_new(PLAN, plan())
        return
    if args.task:
        result = serve(load(), args.task, args.source, args.rule, args.budget)
        print(json.dumps(dict(mode="replay with ID checks", task=args.task, source=args.source,
                              rule=args.rule, **result), indent=2))
        return
    report = build()
    if args.write:
        write_new(OUTPUT, report)
    if args.check and report != read(OUTPUT):
        raise SystemExit("Post-hoc report mismatch")
    print(json.dumps(report["summary"], indent=2))
    if args.check:
        print("ID rotation and 96-case audit results match")


if __name__ == "__main__":
    main()
