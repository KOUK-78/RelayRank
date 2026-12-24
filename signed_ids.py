"""Post-hoc sensitivity analysis and guarded replay for the 10 prospective domains.

The primary experiment stays frozen. This analysis was motivated by inspecting SQL.
It uses only new synthetic fixtures. There are no extra generations or gate retries.
"""
import argparse
from functools import lru_cache
import json

from contract_report import totals, contrast
from contract_study import (BASE, DOMAINS, MODELS, RULES, TASKS, expected, fixture, load,
                            read, reference, replay, write_new)
from verify_sql import execute_fixture

EXTRA_GATE = tuple(range(2200, 2208))
CHALLENGE = tuple(range(5300, 5348))
OUTPUT = BASE / "signed.json"


def signed_fixture(family, seed):
    """Rename every parent and matching child together. Keep dangling/NULL keys intact."""
    d = DOMAINS[family]
    data = fixture(family, seed)
    ids = [-seed, -1, 0, 1, seed, seed + 1]
    shift = seed % len(ids)
    mapping = {row[0]: ids[(i + shift) % len(ids)] for i, row in enumerate(data[d.parent])}
    return {d.parent: [(new,) for new in mapping.values()],
            d.child: [(mapping.get(owner, owner), *values) for owner, *values in data[d.child]]}


def evaluate(task, sql, seed):
    schema = TASKS[task][0].schema
    data = signed_fixture(task.split(".")[0], seed)
    return execute_fixture(schema, data, sql) == expected(task, data)


@lru_cache(maxsize=512)
def extra_pass(task, sql):
    return all(evaluate(task, sql, seed) for seed in EXTRA_GATE)


def guarded(index, task, source, rule="registered", budget=2):
    decision = replay(index, task, source, rule, budget)
    if decision["answer"] is not None and not extra_pass(task, decision["answer"]):
        return dict(decision, answer=None, state="signed_gate_withheld")
    return decision


def build():
    index = load()
    for task in TASKS:
        for k in EXTRA_GATE + CHALLENGE:
            if not evaluate(task, reference(task), k):
                raise ValueError(f"Signed oracle disagreement on {task} at {k}")
    # Complete both release decisions for every case before this separate audit.
    cases = {(task, source, rule): (replay(index, task, source, rule),
                                     guarded(index, task, source, rule))
             for task in TASKS for source in MODELS for rule in RULES}
    rows = []
    for (task, source, rule), decisions in cases.items():
        for stage, decision in zip(("original", "guarded"), decisions):
            sql = decision["answer"]
            misses = None
            if sql is not None:
                misses = sum(not evaluate(task, sql, seed) for seed in CHALLENGE)
            outcome = "withheld" if misses is None else ("wrong" if misses else "verified")
            rows.append(dict(task=task, source=source, rule=rule, budget=2, stage=stage,
                             calls=decision["calls"], state=decision["state"],
                             outcome=outcome, signed_mismatches=misses))
    summary = {}
    for stage in ("original", "guarded"):
        selected = [row for row in rows if row["stage"] == stage]
        summary[stage] = {}
        for rule in RULES:
            part = [r for r in selected if r["rule"] == rule]
            n = sum(r["state"] == "signed_gate_withheld" for r in part)
            summary[stage][rule] = dict(totals(part), extra_withheld=n)
    return dict(analysis="Post-hoc, signed IDs only", seal=read(BASE / "seal.json"),
                gate=list(EXTRA_GATE), audit=list(CHALLENGE), summary=summary,
                paired=contrast([r for r in rows if r["stage"] == "guarded"]), starts=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--task", choices=TASKS)
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    parser.add_argument("--source", choices=MODELS, default=MODELS[0])
    parser.add_argument("--budget", choices=(1, 2), type=int, default=2)
    parser.add_argument("--rule", choices=RULES, default="registered")
    args = parser.parse_args()
    if args.task:
        result = guarded(load(), args.task, args.source, args.rule, args.budget)
        print(json.dumps(dict(mode="guarded replay", task=args.task, source=args.source,
                              rule=args.rule, **result), indent=2))
        return
    report = build()
    if args.write:
        write_new(OUTPUT, report)
    if args.check and report != read(OUTPUT):
        raise SystemExit("Signed results changed")
    for stage, rules in report["summary"].items():
        print(f"{stage.upper()} | signed-ID audit | V W H Coverage Risk Calls")
        for rule, m in rules.items():
            risk = "n/a" if m["risk"] is None else f"{m['risk']:.1%}"
            print(rule, m["verified"], m["wrong"], m["withheld"],
                  f"{m['coverage']:.1%}", risk, m["calls"])
    if args.check:
        print("Signed-ID sensitivity results match")


if __name__ == "__main__":
    main()
