"""Two-of-three approval on a fixed shortlist. No labels or reference SQL."""
from experiments.v7.policy import decide as prior

VOTERS = ("rule","logistic","tabpfn")
METHODS = (*VOTERS, "v7", "v8", "unanimous")


def decide(batch):
    picked = prior(batch)
    output = {}
    for row in batch:
        task = row["task"]
        votes = sum(picked[task][m] for m in VOTERS)
        clean = row["stable"] and row["conflicts"] == 0
        # Each voter already enforces informative agreement and its own quota.
        output[task] = {m:picked[task][m] for m in METHODS[:4]}
        output[task].update(v8=clean and votes >= 2, unanimous=clean and votes == 3)
    # Majority shortlists can exceed one voter's quota. Prefer unanimous votes,
    # then observable changes, then the original seeded tie order.
    from router4_panel import digest
    quota = (15*len(batch)+99)//100
    pool = [r for r in batch if output[r["task"]]["v8"]]
    pool.sort(key=lambda r:(not output[r["task"]]["unanimous"],-r["changes"],digest(r["task"])))
    for row in pool[quota:]:
        output[row["task"]]["v8"] = False
    return output
