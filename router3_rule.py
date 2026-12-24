"""Decision-only module for study 3. No reference inputs or calibration labels."""
from collections import defaultdict
from hashlib import sha256
from math import isfinite

FIXED = ("executable","agreement","guided","witness","compact")
RANKERS = ("rule","logistic","tabpfn")
METHODS = FIXED+RANKERS+tuple("within_"+m for m in RANKERS)+("equal_logistic","equal_tabpfn")


def assess(x,witness):
    if len(x)!=62:
        raise ValueError("Unexpected layout")
    valid=bool(x[0])
    same=valid and bool(x[30]) and bool(x[60])
    guided=same and not any(x[21:24]+x[51:54])
    supported=same and bool(witness)
    compact=supported and bool(x[2]) and not x[6]
    # Prefer narrow, short results without explicit joins or shape contradictions.
    priority=(4*int(bool(x[2])) + 2*int(not x[6]) + int(bool(x[3]))
              + int(not(x[9] or x[39])) + int(bool(x[29]))
              - int(not guided) - int(bool(x[11] or x[41])))
    return dict(executable=valid,agreement=same,guided=guided,witness=supported,
                compact=compact),priority


def choose(batch):
    """A batch is one source. Determine every quota from public inputs alone."""
    result={}
    rank={}
    strata=defaultdict(list)
    for r in batch:
        k=r["task"]
        if k in result:
            raise ValueError("Duplicate")
        out,priority=assess(r["features"],r["witness"])
        result[k]=dict(out,calls=2)
        strata[r["db"]].append(k)
        if out["executable"]:
            scores=dict(rule=priority,logistic=r["logistic"],tabpfn=r["tabpfn"])
            if not all(isfinite(scores[m]) and 0<=scores[m]<=1 for m in RANKERS[1:]):
                raise ValueError("Invalid probability")
            rank[k]=scores
    def select(keys,name,prefix,eligible,quota):
        ids=[k for k in keys if result[k][eligible]]
        ordered=sorted(ids,key=lambda k:(-rank[k][name],sha256(("42/"+k).encode()).digest()))
        selected=set(ordered[:quota])
        for k in keys:
            result[k][prefix+name]=k in selected
    for m in RANKERS:
        quota=(15*len(result)+99)//100
        select(result,m,"","witness",quota)
        for keys in strata.values():
            select(keys,m,"within_","witness",(15*len(keys)+99)//100)
        if m!="rule":
            select(result,m,"equal_","executable",sum(d["agreement"] for d in result.values()))
    return result
