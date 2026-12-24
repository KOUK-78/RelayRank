"""V5 release policy. No reference labels, audit results or task template inputs."""
from router4_rule import METHODS as BASE, decide as baseline
from router4_panel import digest

METHODS = BASE + ("stable_pfn", "v5")


def decide(batch):
    decisions = baseline(batch)
    quota = (15 * len(batch) + 99) // 100
    pool = [r for r in batch if decisions[r["task"]]["stable"]]
    # Each change on a visible instance is evidence the pair depends on those rows.
    # Never override the mandatory agreement checks with a high learned probability.
    for key in ("stable_pfn", "v5"):
        def order(row):
            adjustment = 0
            if key == "v5":
                adjustment = .025 * row["changes"] - .10 * row["conflicts"]
            return -(row["tabpfn"] + adjustment), digest(row["task"])
        keep = {r["task"] for r in sorted(pool, key=order)[:quota]}
        for k, item in decisions.items():
            item[key] = k in keep
    return decisions
