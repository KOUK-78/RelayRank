"""Rank by worst surviving support after one signal is removed."""
from collections import Counter
from math import isfinite

from router3_rule import assess
from router4_panel import digest
from experiments.v5.policy import decide as baseline

FIELDS = {"task", "db", "features", "witness", "stable", "changes", "conflicts", "logistic", "tabpfn"}
METHODS = ("rule", "logistic", "tabpfn", "v5", "stable_pfn", "mean_rank", "robust", "v7")


def validate(row):
    def finite(x):
        return isinstance(x, (float, int)) and isfinite(x)

    if set(row) != FIELDS or not all(isinstance(row[k], str) and row[k].strip() for k in ("task", "db")):
        raise ValueError("Invalid public observation")
    x = row["features"]
    if not isinstance(x, list) or len(x) != 62 or not all(map(finite, x)):
        raise ValueError("Invalid features")
    if (any(type(row[k]) is not bool for k in ("stable", "witness"))
            or type(row["changes"]) is not int or row["changes"] not in range(3)
            or type(row["conflicts"]) is not int or row["conflicts"] < 0):
        raise ValueError("Invalid probe observations")
    for key in ("logistic", "tabpfn"):
        val = row[key]
        if val is None and not x[0]:
            continue
        if isinstance(val, bool) or not finite(val) or not 0 <= val <= 1:
            raise ValueError("Missing or invalid model score")


def ranks(values):
    """Twice the zero-based midrank, descending. A tie never privileges an ID."""
    out, before = {}, 0
    for value, count in sorted(Counter(values).items(), reverse=True):
        out[value] = 2 * before + count - 1
        before += count
    return out


def decide(batch):
    for row in batch:
        validate(row)
    prior = baseline(batch)
    quota = (15 * len(batch) + 99) // 100
    pool = {}
    for r in batch:
        k = r["task"]
        if prior[k]["stable"]:
            priority = assess(r["features"], r["witness"])[1]
            pool[k] = (priority, r["logistic"], r["tabpfn"], (-r["conflicts"], r["changes"]))
    tables = [ranks(column) for column in zip(*pool.values())]
    order = {}
    for k, signals in pool.items():
        positions = [table[s] for table, s in zip(tables, signals, strict=True)]
        # Worst deletion takes away the strongest endorsement (smallest rank).
        order[k] = (sum(positions) - min(positions), sum(positions), digest(k))
    robust = sorted(pool, key=order.get)
    database = {r["task"]:r["db"] for r in batch}
    depths, seen = {}, Counter()
    for k in robust:
        depths[k] = seen[database[k]]
        seen[database[k]] += 1
    # Spend one slot per represented schema before considering its second draft.
    picks = dict(mean_rank=sorted(pool, key=lambda k: order[k][1:]),
                 robust=robust, v7=sorted(robust, key=depths.get))
    for method, ranking in picks.items():
        keep = set(ranking[:quota])
        for k in prior:
            prior[k][method] = k in keep
    return {k:{m:d[m] for m in METHODS} for k,d in prior.items()}
