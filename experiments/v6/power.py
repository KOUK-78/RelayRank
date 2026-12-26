"""Scenario analysis for a single paired family-level endpoint. No measured grades."""
from functools import lru_cache
from math import comb
import json
import numpy as np

SIZES = (50, 100, 150, 200, 300, 500)
DRAWS = 2000
SEED = 260126


@lru_cache(maxsize=4096)
def mass(n, step):
    # Number of positive signs among n family differences of this magnitude.
    pmf = np.zeros(n*step+1)
    pmf[::step] = [comb(n, j) / (2**n) for j in range(n+1)]
    return pmf


def favorable(deltas):
    net = int(sum(deltas))
    if net <= 0:
        return False
    counts = np.bincount(np.abs(deltas))
    pmf = np.ones(1)
    for step, n in enumerate(counts[1:], 1):
        if n:
            pmf = np.convolve(pmf, mass(int(n), step))
    # Positions correspond to sums -total, -total+2, ..., total.
    tail = pmf[:(len(pmf)-1-net)//2+1].sum()
    return 2*tail <= .05


def scenario(overlap, other, rng, draws=DRAWS):
    shape = (draws, max(SIZES))
    unique = rng.binomial(6, 1-overlap, size=shape)
    def matches(rate):
        # Beta-binomial correlation of .10 within an arm and family.
        p = rng.beta(rate*9, (1-rate)*9, size=shape)
        return rng.binomial(unique, p)
    a, b = matches(.95), matches(other)
    shared = rng.binomial(6-unique, .94)
    out = []
    for n in SIZES:
        d = (a-b)[:, :n]
        reject = np.array([favorable(row.tolist()) for row in d])
        risk_ok = (a[:, :n]+shared[:, :n]).sum(axis=1) >= .90*6*n
        out.append(dict(families=n, expected_yield_gap_pp=round(15*(1-overlap)*(.95-other), 4),
                        positive_rejection=float(reject.mean()),
                        rejection_and_risk=float((reject & risk_ok).mean())))
    return dict(overlap=overlap, exclusive_rule_match=other, outcomes=out)


def simulate():
    rng = np.random.default_rng(SEED)
    runs = [scenario(x, y, rng) for x, y in ((.5,.85), (.8,.85), (.5,.90), (.5,.95))]
    return dict(kind="planning simulation", draws=DRAWS, seed=SEED, scenarios=runs)


if __name__ == "__main__":
    print(json.dumps(simulate(), indent=2))
