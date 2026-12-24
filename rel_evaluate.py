"""Replay model and example-search arms. Only grade after every decision has finished."""
from collections import Counter
from functools import lru_cache
from itertools import product
from pathlib import Path
import argparse
import json

import contract_study as old
import relation_tasks as new
import rel_collect as collection
import robust_replay
import signed_ids
from contract_study import checksum, read, write_new
from example_search import Layout, Relation, constants, search
from id_contract import transform
from models import MODELS, ROOT, fingerprint
from verify_sql import execute_fixture

BASE = collection.BASE
METHOD = BASE / "method.json"
POLICIES = ("raw", "registered", "search4", "search8", "search12", "random24", "search24", "hybrid")
DEV_PUBLIC = old.PUBLIC + tuple(range(4400, 4420))
DEV_AUDIT = tuple(range(12000, 12096))


def version():
    return {name: checksum(ROOT / name) for name in (
        "example_search.py", "rel_evaluate.py", "results/relations/inputs.json")}


def layout(task):
    if task in old.TASKS:
        d, text, _ = old.TASKS[task]
        return Layout(d.parent, (Relation(d.child, tuple(d.fields.split()), d.key),)), constants(text)
    d = new.TASKS[task][0]
    return Layout(d.root, (Relation(d.a, (d.x,), "owner_id"),
                           Relation(d.b, (d.y,), d.key, d.a if d.chain else ""))), constants(new.question(task))


@lru_cache(maxsize=4096)
def database(family, seed):
    if family in new.SCHEMAS:
        return new.fixture(family, seed)
    if seed in DEV_AUDIT or seed in robust_replay.AUDIT:
        return robust_replay.challenge(family, seed)
    if seed in DEV_PUBLIC[4:]:
        return signed_ids.signed_fixture(family, seed)
    return old.fixture(family, seed)


@lru_cache(maxsize=24000)
def labeled(task, seed):
    db = database(task.split(".")[0], seed)
    owner = old if task in old.TASKS else new
    return db, owner.expected(task, db)


def public_keys(task):
    return DEV_PUBLIC if task in old.TASKS else new.PUBLIC


@lru_cache(maxsize=1024)
def synth(task, samples=24, random=False):
    if samples not in (4, 8, 12, 24):
        raise ValueError("Unknown demonstration budget")
    schema, literals = layout(task)
    examples = [labeled(task, n) for n in public_keys(task)[:samples]]
    return search(schema, literals, examples, random_seed=42 if random else None)


def schema(task):
    return old.TASKS[task][0].schema if task in old.TASKS else new.TASKS[task][0].ddl


@lru_cache(maxsize=160000)
def passed(task, sql, n):
    db, wanted = labeled(task, n)
    return execute_fixture(schema(task), db, sql) == wanted


def public_ok(task, sql):
    return bool(sql) and all(passed(task, sql, n) for n in public_keys(task))


@lru_cache(maxsize=4000)
def gate(task, sql):
    if task in old.TASKS:
        return (all(passed(task, sql, n) for n in old.GATE)
                and signed_ids.extra_pass(task, sql) and robust_replay.invariant(task, sql))
    return all(passed(task, sql, n) for n in new.GATE)


def decide(index, task, source, policy="hybrid", budget=2):
    if policy not in POLICIES or type(budget) is not int or budget not in (1, 2):
        raise ValueError("Bad policy or budget")
    calls = 0
    trace = []

    def attempt(sql, stage):
        ok = public_ok(task, sql)
        trace.append(dict(stage=stage, public=ok))
        if not ok:
            return None
        allowed = gate(task, sql)
        return dict(answer=sql if allowed else None, calls=calls, stage=stage, trace=trace,
                    state="released" if allowed else "gate_withheld")

    def model(branch):
        nonlocal calls
        raw = index[task, source, branch]
        calls += 1
        if policy != "raw":
            candidate = transform(raw, layout(task)[0].parent, "registered")
            result = attempt(candidate, branch + "_registered")
            if result is not None:
                return result
        return attempt(raw, branch + "_raw")

    uses_model = policy in ("raw", "registered", "hybrid")
    if uses_model:
        result = model("draft")
        if result is not None:
            return result
    if policy == "hybrid" or not uses_model:
        n = 24 if policy in ("hybrid", "random24") else int(policy[6:])
        candidate = synth(task, n, policy == "random24")
        result = attempt(candidate.sql, "search")
        if result is not None:
            return result
    if uses_model and budget == 2:
        if (task, source, "revision") not in index:
            # The old corpus collected revisions only on failure of its original four cases.
            if task not in old.TASKS:
                raise ValueError("Required revision absent from collection")
            return dict(answer=None, state="revision_unavailable", calls=calls, stage="missing", trace=trace)
        result = model("revision")
        if result is not None:
            return result
    return dict(answer=None, state="public_withheld", calls=calls, stage="none", trace=trace)


def totals(rows):
    n = len(rows)
    outcomes = Counter(row["outcome"] for row in rows)
    v, w, h = [outcomes[label] for label in ("verified", "wrong", "withheld")]
    if not n or v + w + h != n:
        raise ValueError("Incomplete results")
    return dict(n=n, verified=v, wrong=w, withheld=h, coverage=(v+w)/n,
                yield_rate=v/n, risk=w/(v+w) if v+w else None,
                calls=sum(r["calls"] for r in rows), target_met=(10*v > 7*n and not w),
                states=dict(Counter(r["state"] for r in rows)),
                verified_by=dict(Counter(r["stage"] for r in rows if r["outcome"] == "verified")))


def paired(rows, baseline, candidate):
    def arm(which):
        part = [r for r in rows if r["policy"] == which]
        m = {(r["task"], r["source"]): r["outcome"] for r in part}
        if len(m) != len(part):
            raise ValueError("Repeated pair")
        return m
    a, b = arm(baseline), arm(candidate)
    if not a or a.keys() != b.keys():
        raise ValueError("Missing pair")
    by_kind = Counter()
    for (task, src), outcome in a.items():
        kind = task.split(".")[1]
        by_kind[kind] += int(b[task, src] == "verified") - int(outcome == "verified")
    return dict(transitions=dict(Counter(a[k]+"_to_"+b[k] for k in a)), by_type=dict(by_kind))


def summarize(rows):
    return dict(summary={policy: totals([r for r in rows if r["policy"] == policy]) for policy in POLICIES},
                vs_registered=paired(rows, "registered", "hybrid"),
                vs_search=paired(rows, "search24", "hybrid"))


def run_cohort(folder, dev=False):
    index = old.load() if dev else collection.load(folder)
    tasks = old.TASKS if dev else new.TASKS
    fixed = []
    for task, src, policy in product(tasks, MODELS, POLICIES):
        d = decide(index, task, src, policy)
        fixed.append(dict(task=task, source=src, policy=policy,
                          split="development" if dev else ("chain" if new.TASKS[task][0].chain else "parallel"),
                          **d))
    # This boundary is intentionally after decisions for every arm and start.
    print("Fixed decisions", len(fixed), flush=True)
    for row in fixed:
        answer = row.pop("answer")
        row["sql_hash"] = fingerprint(answer) if answer else None
        row["outcome"] = "withheld"
        if answer:
            task = row["task"]
            keys = DEV_AUDIT if dev else new.AUDIT
            misses = sum(not passed(task, answer, n) for n in keys)
            row["misses"] = misses
            row["outcome"] = "wrong" if misses else "verified"
            if dev:
                row["previous_misses"] = sum(not passed(task, answer, n) for n in robust_replay.AUDIT)
    result = dict(arms=summarize(fixed), rows=fixed, searches={},
                  generations=len(index), errors=0 if dev else sum(
                      "error" in r for r in collection.rows(folder)))
    for task in tasks:
        res = synth(task)
        result["searches"][task] = dict(primitives=res.primitives, signatures=res.signatures,
                                        compatible=res.compatible)
    if dev:
        result["previous"] = summarize([
            dict(r, outcome=("wrong" if r["previous_misses"] else "verified")) if "previous_misses" in r else r
            for r in fixed])
    else:
        result["seal"] = read(folder / "seal.json")
        for split in ("chain", "parallel"):
            result[split] = summarize([r for r in fixed if r["split"] == split])
    return result


def display(title, record):
    print(title, "   verified wrong held coverage risk calls")
    for key, row in record["summary"].items():
        risk = "n/a" if row["risk"] is None else f"{row['risk']:.2%}"
        print(f"{key:12} {row['verified']:4} {row['wrong']:4} {row['withheld']:4} "
              f"{row['coverage']:7.2%} {risk:>7} {row['calls']:4}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--lock-method", action="store_true")
    actions.add_argument("--task", choices=(*old.TASKS, *new.TASKS))
    actions.add_argument("--write", action="store_true")
    actions.add_argument("--check", action="store_true")
    parser.add_argument("--development", action="store_true")
    parser.add_argument("--policy", choices=POLICIES, default="hybrid")
    parser.add_argument("--source", choices=MODELS, default=MODELS[0])
    parser.add_argument("--budget", type=int, choices=(1, 2), default=2)
    parser.add_argument("--replicate", type=int)
    args = parser.parse_args()
    folder = BASE if args.replicate is None else ROOT / "runtime" / f"relation-replica-{args.replicate}"
    if args.lock_method:
        write_new(METHOD, version())
        return
    if not args.development and read(METHOD) != version():
        raise ValueError("Analysis changed")
    if args.task:
        idx = old.load() if args.task in old.TASKS else collection.load(folder)
        answer = decide(idx, args.task, args.source, args.policy, args.budget)
        print(json.dumps(dict(mode="replay", task=args.task, policy=args.policy, **answer), indent=2))
        return
    path = folder / ("development.json" if args.development else "comparison.json")
    report = run_cohort(folder, args.development)
    display("Combined", report["arms"])
    for k in ("previous", "parallel", "chain"):
        if k in report:
            display(k, report[k])
    if args.write:
        write_new(path, report)
    if args.check and read(path) != report:
        raise SystemExit("Stored outcomes differ")
    if args.check:
        print("Every recorded result matches")


if __name__ == "__main__":
    main()
