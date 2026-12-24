"""Calibrate and seal candidate decisions without opening evaluation labels."""
import math
from collections import Counter
from hashlib import sha256

import release_eval as base
import release_study as study
from router2_data import RUN, OUT
from router2_pfn import CHECKPOINT, FEATURES

WITNESS = "3566e8574bc1647efd571cc3386d0cbd0e0cb75481061417d3ebf85a002d5203"
MODELS = ("logistic","tabpfn")
METHODS = ("executable","agreement","guided","logistic","tabpfn","witness",
           "gated_logistic","gated_tabpfn","intersection","scalar","simple_scalar","count_only")
SOURCES = ("bird","spider")


def admissible(block):
    return all(d["n"]>=6 and 10*d["errors"]<=d["n"] for d in block.values()) and set(block)==set(SOURCES)


def counts(rows):
    return {s:dict(n=sum(src==s for src,y in rows),
                   errors=sum(1-y for src,y in rows if src==s)) for s in SOURCES}


def conditional_cutoff(items):
    """Fit a global cutoff on witnessed agreements with separate source constraints."""
    best=(-1,0,2.)
    for t in sorted({score for _,score,_ in items}):
        block=counts([(src,y) for src,score,y in items if score>=t])
        if admissible(block):
            errors=sum(c["errors"] for c in block.values())
            total=sum(c["n"] for c in block.values())
            best=max(best,(total-errors,-errors,t))
    return best[2]


def route(x,witness,scores,cuts,enabled=True):
    """Only observations and calibrated parameters cross this boundary."""
    if len(x)!=62:
        raise ValueError("Unexpected feature layout")
    valid=bool(x[0])
    agree=valid and bool(x[30]) and bool(x[60])
    support=agree and witness
    out=dict(executable=valid,agreement=agree,witness=support,
             guided=agree and not any(x[21:24]+x[51:54]))
    for m in MODELS:
        p=scores[m]
        if valid and (p is None or not math.isfinite(p) or not 0<=p<=1):
            raise ValueError("Missing classifier score")
        out[m]=valid and p>=cuts[m]
        out["gated_"+m]=support and p>=cuts["gated_"+m]
    out["intersection"]=enabled and all(out["gated_"+m] for m in MODELS)
    out["scalar"]=out["intersection"] and bool(x[2] and x[3])
    out["simple_scalar"]=out["scalar"] and not (x[9] or x[39])
    out["count_only"]=out["scalar"] and bool(x[18] and x[15] and x[45])
    return out


def code_hashes():
    return {name:sha256((study.ROOT/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
            for name in ("router2.py","router2_data.py","router2_pfn.py","ROUTER_V2.md")}


def prepare():
    study.check()
    records=base.read(RUN/"features.json")
    witnesses=base.read(RUN/"witness.json")
    pfn=base.read(RUN/"pfn.json")
    if (base.digest(records)!=FEATURES or base.digest(witnesses)!=WITNESS or
        pfn["meta"]["sha256"]!=CHECKPOINT or pfn["meta"]["features"]!=FEATURES):
        raise ValueError("Input provenance mismatch")
    dev=[r for r in records if r["role"] in ("fit","calibrate")]
    cal=[r for r in dev if r["role"]=="calibrate" and r["match"] is not None]
    test=[r for r in records if r["role"]=="evaluate"]
    expected={r["task"] for r in records if r["role"]!="fit" and r["valid"]}
    if (set(pfn["scores"])!=expected or len(cal)!=99 or len(test)!=1169
            or any("match" in r for r in test)):
        raise ValueError("Incomplete or labeled evaluation roster")
    model,cut=study.fit_selector(dev)
    def scores(r):
        if not r["valid"]:
            return dict.fromkeys(MODELS)
        return dict(logistic=model.predict(r["features"]),tabpfn=pfn["scores"][r["task"]])
    def eligible(r):
        return r["agreement"] and witnesses[r["task"]]
    def source(r):
        return r["task"].split(":")[0]
    cuts={}
    for m in MODELS:
        cuts[m]=study.ar.cutoff([(scores(r)[m],r["match"]) for r in cal])
        cuts["gated_"+m]=conditional_cutoff([(source(r),scores(r)[m],r["match"]) for r in cal if eligible(r)])
    if cuts["logistic"]!=cut:
        raise ValueError("Baseline calibration drift")
    def release(r,enabled):
        return route(r["features"],witnesses[r["task"]],scores(r),cuts,enabled)
    check=counts([(source(r),r["match"]) for r in cal if release(r,True)["intersection"]])
    enabled=admissible(check)
    calibration={m:counts([(source(r),r["match"]) for r in cal if release(r,enabled)[m]]) for m in METHODS}
    decisions={r["task"]:dict(**release(r,enabled),scores=scores(r),calls=2) for r in test}
    prior=base.read(base.RUN/"decisions.json")
    if base.digest(prior)!=base.read(base.REPORT/"commitment.json")["decisions"]:
        raise ValueError("Original decisions changed")
    for k,d in decisions.items():
        a=prior[k]
        if (d["logistic"],d["agreement"],d["executable"])!=(a["learned"],a["agreement"],a["executable"]):
            raise ValueError("Baseline decision drift")
        if d["executable"] and abs(d["scores"]["logistic"]-a["score"])>1e-10:
            raise ValueError("Logistic prediction drift")
    seal=dict(cuts=cuts,enabled=enabled,calibration=calibration,tabpfn=pfn["meta"],
              input_hash=FEATURES,witness_hash=WITNESS,pfn_hash=base.digest(pfn),
              decision_hash=base.digest(decisions),code=code_hashes(),
              released=dict(Counter(m for d in decisions.values() for m in METHODS if d[m])))
    return decisions,seal


if __name__=="__main__":
    decisions,seal=prepare()
    base.save(RUN/"decisions.json",decisions)
    base.save(OUT/"seal.json",seal)
    print("Sealed",len(decisions),seal["cuts"],seal["released"])

