"""Extra terminal check and fresh fixture audit. See PAIR_GATE.md before interpreting results."""
import argparse
from functools import lru_cache
from itertools import product
import json
from random import Random

from models import MODELS, ROOT, fingerprint
from rel_collect import BASE, load, checksum, read, write_new, encode
import rel_evaluate as ev
import relation_tasks as data
from verify_sql import execute_fixture

LOCK = BASE / "pair_plan.json"
REPORT = BASE / "paired.json"
POLICIES = ("raw", "registered", "search12", "search24", "hybrid")
LEVELS = (None, *range(11))
MULTIPLICITIES = ((1, 1), (2, 1), (1, 2), (2, 2), (0, 1))


@lru_cache(maxsize=16)
def grid(family):
    d = data.SCHEMAS[family]
    cases = list(product(MULTIPLICITIES, LEVELS, LEVELS))
    output = []
    for start in range(0, len(cases), 6):
        owners, left, right = [], [], []
        for j, ((na, nb), x, y) in enumerate(cases[start:start+6]):
            i = (-1, 0, 1, 8, -15, 9000 + start)[j]
            k = 201 + 3*j
            owners.append((i,))
            left.extend((k+t, i, x) for t in range(na))
            right.extend((k if d.chain else i, y) for _ in range(nb))
        output.append({d.root: owners, d.a: left, d.b: right})
    return output


@lru_cache(maxsize=16)
def audit(family):
    d = data.SCHEMAS[family]
    output = []
    for n in range(128):
        rng = Random(int(fingerprint(f"pair-shift-v1/{family}/{n}")[:16], 16))
        ids = [n + 70000, -1 if n % 2 else 0] + rng.sample(range(-80, -5), n % 10)
        rng.shuffle(ids)
        domain = [None, None, 0, 0, 1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15, 31]
        left, right = [], []
        for i in [*ids, None, 99999]:
            for _ in range(rng.randrange((2, 4, 7)[n % 3])):
                left.append((1200 + len(left), i, rng.choice(domain)))
        refs = [j for j, _, _ in left] if d.chain else ids
        for i in [*refs, None, -99999]:
            right.extend((i, rng.choice(domain)) for _ in range(rng.randrange(5)))
        if right:
            right.extend(rng.choices(right, k=1 + n % 3))
        rng.shuffle(left)
        rng.shuffle(right)
        output.append({d.root: [(i,) for i in ids], d.a: left, d.b: right})
    return output


def plan():
    return {n: checksum(ROOT / n) for n in ("PAIR_GATE.md", "pair_gate.py", "rel_evaluate.py",
            "example_search.py", "results/relations/comparison.json", "results/relations/seal.json")}


@lru_cache(maxsize=256)
def cases(task, stage):
    d = data.TASKS[task][0]
    dbs = grid(d.root) if stage == "grid" else audit(d.root)
    return [(db, data.expected(task, db)) for db in dbs]


@lru_cache(maxsize=2000)
def failures(task, sql, stage):
    ddl = data.TASKS[task][0].ddl
    return sum(execute_fixture(ddl, db, sql) != want for db, want in cases(task, stage))


def serve(index, task, source, policy="hybrid", budget=2):
    if task not in data.TASKS or policy not in POLICIES:
        raise ValueError("Unsupported task or policy")
    result = ev.decide(index, task, source, policy, budget)
    if result["answer"] is not None and failures(task, result["answer"], "grid"):
        return dict(result, answer=None, state="pair_withheld")
    return result


def evaluate():
    if plan() != read(LOCK) or ev.version() != read(ev.METHOD):
        raise ValueError("Method or follow-up inputs changed")
    index = load()
    primary = {(r["task"], r["source"], r["policy"]): r
               for r in read(BASE / "comparison.json")["rows"]}
    rows = []
    for t, source, p in product(data.TASKS, MODELS, POLICIES):
        item = serve(index, t, source, p)
        before = primary[t, source, p]
        candidate = item["answer"]
        if candidate is not None and fingerprint(candidate) != before["sql_hash"]:
            raise ValueError("Candidate changed after release")
        if item["calls"] != before["calls"] or (candidate is None and
                before["sql_hash"] and item["state"] != "pair_withheld"):
            raise ValueError("Different original decision")
        rows.append(dict(task=t, source=source, policy=p, split=before["split"], **item))
    print(len(rows), "decisions fixed", flush=True)
    for f in data.SCHEMAS:
        combined = grid(f) + audit(f)
        hashes = {fingerprint(encode(db)) for db in combined}
        if len(hashes) != 248:
            raise ValueError("Repeated follow-up database")
        if any(fingerprint(encode(data.fixture(f, n))) in hashes for n in data.PUBLIC+data.GATE+data.AUDIT):
            raise ValueError("Database overlaps an earlier split")
    for task in data.TASKS:
        if any(failures(task, data.reference(task), stage) for stage in ("grid", "audit")):
            raise ValueError("Reference disagreement")
    for r in rows:
        sql = r.pop("answer")
        n = failures(r["task"], sql, "audit") if sql is not None else None
        r.update(outcome="withheld" if n is None else ("wrong" if n else "verified"),
                 sql_hash=fingerprint(sql) if sql else None, misses=n)
    def summarize(part):
        return dict(summary={p: ev.totals([r for r in part if r["policy"] == p]) for p in POLICIES},
                    vs_search=ev.paired(part, "search24", "hybrid"),
                    vs_registered=ev.paired(part, "registered", "hybrid"))
    return dict(arms=summarize(rows), rows=rows, plan=checksum(LOCK),
                parallel=summarize([r for r in rows if r["split"] == "parallel"]),
                chain=summarize([r for r in rows if r["split"] == "chain"]))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--freeze", action="store_true")
    g.add_argument("--write", action="store_true")
    g.add_argument("--check", action="store_true")
    g.add_argument("--task", choices=data.TASKS)
    p.add_argument("--policy", choices=POLICIES, default="hybrid")
    p.add_argument("--source", choices=MODELS, default=MODELS[0])
    p.add_argument("--budget", type=int, choices=(1, 2), default=2)
    args = p.parse_args()
    if args.freeze:
        write_new(LOCK, plan())
    elif args.task:
        if plan() != read(LOCK) or ev.version() != read(ev.METHOD):
            raise ValueError("Method changed")
        result = serve(load(), args.task, args.source, args.policy, args.budget)
        print(json.dumps(dict(mode="guarded replay", policy=args.policy, task=args.task, **result), indent=2))
    else:
        report = evaluate()
        if args.write:
            write_new(REPORT, report)
        if args.check and read(REPORT) != report:
            raise SystemExit("Paired follow-up mismatch")
        for k in ("arms", "parallel", "chain"):
            print(k)
            for policy, r in report[k]["summary"].items():
                print(policy, r["verified"], r["wrong"], r["withheld"], r["coverage"], r["risk"], r["calls"])
        if args.check:
            print("Every guarded outcome matches")
