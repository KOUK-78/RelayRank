"""A matched pair is (repair result, switch result). This module has no test-set access."""
from itertools import product
import math

RESULTS = ("verified", "abstain", "wrong")
PAIRS = tuple(product(RESULTS, repeat=2))
ACTIONS = ("repair", "switch", "abstain")


def fit(pairs, prior=1.0):
    """Exchangeable Dirichlet prior of total mass prior across the nine cells."""
    if not math.isfinite(prior) or prior <= 0:
        raise ValueError("A positive finite prior mass is required")
    mass = [prior / len(PAIRS)] * len(PAIRS)
    for pair in pairs:
        if pair is None or None in pair:
            continue
        mass[PAIRS.index(tuple(pair))] += 1
    return mass


def decision(mass, harm=2.0, price=0., seconds=(0.,0.), left=None, consider_stop=True):
    """Expected utilities for the current context, plus exact one-pair information value."""
    if len(mass)!=9 or len(seconds)!=2 or any(
        not math.isfinite(v) or v < 0 for v in [*mass,*seconds,harm,price]):
        raise ValueError("Invalid mass, charge or penalty")
    if sum(mass)<=0 or (left is not None and (not math.isfinite(left) or left<0)):
        raise ValueError("Invalid mass or time budget")
    reward={"verified":1.0, "wrong":-harm, "abstain":0.0}
    feasible=[a for i,a in enumerate(ACTIONS[:2]) if left is None or seconds[i]<=left]
    if consider_stop or not feasible:
        feasible.append("abstain")

    def best(weights):
        total=sum(weights)
        scores={"abstain":0.}
        for i,a in enumerate(ACTIONS[:2]):
            scores[a]=sum(w*reward[pair[i]] for w,pair in zip(weights,PAIRS))/total - price*seconds[i]
        # Prefer stopping on an exact zero. A positive tie goes to the incumbent.
        action=max(feasible,key=lambda a:(round(scores[a],12),a=="abstain",a=="repair"))
        return action,scores

    act,values=best(mass)
    total=sum(mass)
    future=0.
    for i,w in enumerate(mass):
        m=list(mass)
        m[i]+=1
        nxt,v=best(m)
        future+=w*v[nxt]/total
    return {"action":act,"scores":{k:round(v,8) for k,v in values.items()},
            "feasible":feasible,"value_of_pair":round(max(0.,future-values[act]),8)}


def priority(value_of_pair, future_uses, audit_seconds):
    """Offline information value per expected audit second, never an accuracy claim."""
    if min(value_of_pair,future_uses)<0 or audit_seconds<=0 or not all(
        math.isfinite(x) for x in (value_of_pair,future_uses,audit_seconds)):
        raise ValueError("Invalid audit inputs")
    return value_of_pair * future_uses / audit_seconds


def context(source, tests):
    bad=[t["verdict"] for t in tests if t["verdict"]!="pass"]
    return source, ("invalid" if "invalid" in bad else "mismatch" if bad else "passed")
