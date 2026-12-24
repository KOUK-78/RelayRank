"""Prespecified database-level comparisons of matched yields."""
from collections import Counter
import numpy as np

CONTRASTS = (("tabpfn","logistic"), ("tabpfn","rule"), ("tabpfn","compact_quota"), ("v5","tabpfn"))


def sign_flip(deltas):
    """Exact two-sided distribution of summed database differences, conditional on magnitudes."""
    if not deltas:
        raise ValueError("No database pairs")
    distribution = Counter({0: 1})
    for delta in deltas:
        if type(delta) is not int:
            raise ValueError("Expected integer match deltas")
        if delta:
            updated = Counter()
            for value, count in distribution.items():
                updated[value+delta] += count
                updated[value-delta] += count
            distribution = updated
    extreme = sum(c for v,c in distribution.items() if abs(v)>=abs(sum(deltas)))
    return extreme / sum(distribution.values())


def holm(values):
    out = {}
    high = 0.
    for i, name in enumerate(sorted(values, key=values.get)):
        p = values[name]
        if not 0 <= p <= 1:
            raise ValueError("Invalid p")
        high = max(high, min(1., (len(values)-i)*p))
        out[name] = high
    return out


def compare(waves):
    rng = np.random.default_rng(42)
    groups = [list(block.values()) for block in waves]
    draws = [rng.integers(len(b), size=(10000,len(b))) for b in groups]
    output = {}
    for a,b in CONTRASTS:
        boot = np.zeros(10000)
        deltas = []
        counts = [0,0]
        n = 0
        for blocks,draw in zip(groups,draws,strict=True):
            change = []
            for r in blocks:
                if r[a]["n"]!=4 or r[b]["n"]!=4:
                    raise ValueError("Expected four tasks per database")
                change.append(r[a]["matched"]-r[b]["matched"])
                counts[0]+=r[a]["released"]
                counts[1]+=r[b]["released"]
                n+=4
            boot += np.asarray(change)[draw].sum(1)
            deltas.extend(change)
        output[a+"_minus_"+b] = dict(net=sum(deltas), n=n, released=counts,
             nonzero=sum(x!=0 for x in deltas), yield_delta=sum(deltas)/n,
             interval=np.percentile(boot/n,[2.5,97.5]).tolist(),p=sign_flip(deltas))
    for key,p in holm({k:v["p"] for k,v in output.items()}).items():
        x=output[key]
        x.update(holm=p,improvement=p<.05 and x["net"]>0 and x["released"][0]==x["released"][1])
    return output
