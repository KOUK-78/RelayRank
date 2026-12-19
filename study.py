"""Reproducible replay with one complete schema family held out on each fold."""
from functools import lru_cache
from collections import Counter
from hashlib import sha256
import json
import random
import argparse

from models import MODELS, fingerprint
from catalog import LOG, QUESTIONS, load_rows, message
from verify_sql import PUBLIC, AUDITS, public, audit
from policy import context, fit, decision, priority

RULES = ("draft","repair","switch","qwen2","qwen3","votes","joint","cautious")
REVISIONS = ("repair","switch")


def grade(task, record):
    sql=record["sql"]
    tests=public(task,sql)
    passed=(len(tests)==4 and tuple(t["name"] for t in tests)==PUBLIC
            and all(t["verdict"]=="pass" for t in tests))
    count=audit(task,sql) if passed else None
    label=("verified" if count==AUDITS else "wrong") if passed else "abstain"
    return dict(sql=sql,model=record["model"],checks=tests,audits_passed=count,result=label)


@lru_cache(maxsize=1)
def cases():
    data=load_rows()
    items=[]
    for task,question in QUESTIONS.items():
        for source in MODELS:
            draft=data[source,fingerprint(message(task))]
            other=next(m for m in MODELS if m!=source)
            key=fingerprint(message(task,draft["sql"]))
            arms={a:grade(task,row) for a,row in (("draft",draft),("repair",data[source,key]),("switch",data[other,key]))}
            bucket=context(source,arms["draft"]["checks"])
            items.append(dict(task=task,question=question,family=task.split(".")[0],source=source,
                              bucket=bucket,arms=arms))
    return items


def observed(items):
    """This is the only training view. No SQL strings, future timing or test-fold labels."""
    for r in items:
        if r["bucket"][1]!="passed":
            pair=tuple(r["arms"][a]["result"] for a in REVISIONS)
            yield r["bucket"],pair


def choose(rule, key, training, calls=2, harm=2., price=0., seconds=(0.,0.), left=None):
    if rule not in RULES or calls not in (1,2):
        raise ValueError("Unknown policy or budget")
    if key[1]=="passed":
        return {"action":"draft","reason":"All public checks passed"}
    if rule=="draft" or calls==1:
        return {"action":"abstain","reason":"No revision allowed"}
    pairs=[p for group,p in training if group==key and p is not None and None not in p]
    info=decision(fit(pairs),harm,price,seconds,left,consider_stop=(rule=="cautious"))
    info.update(support=len(pairs),bucket=key[1])
    if rule in ("joint","cautious"):
        info["reason"]="Posterior expected utility" if pairs else "Prior only, no matched observations"
        return info
    if rule=="votes":
        votes=sum((s=="verified")-(r=="verified") for r,s in pairs)
        act="switch" if votes>0 else "repair"
    elif rule in ("qwen2","qwen3"):
        act="repair" if key[0].split(":")[0]==rule else "switch"
    else:
        act=rule
    if act not in info["feasible"]:
        return {"action":"abstain","reason":"Chosen action exceeds time limit"}
    return {"action":act,"reason":"Fixed rule" if rule!="votes" else "Pairwise success votes"}


def route(row, training, rule, **kwargs):
    """Decide from public features before reading the chosen arm's audit result."""
    info=choose(rule,row["bucket"],training,**kwargs)
    act=info["action"]
    label=row["arms"][act]["result"] if act!="abstain" else "abstain"
    return dict(task=row["task"],source=row["source"],**info,result=label,calls=1+int(act in REVISIONS))


def summary(runs):
    c=Counter(r["result"] for r in runs)
    n=len(runs)
    accepted=n-c["abstain"]
    return dict(n=n,verified=c["verified"],wrong=c["wrong"],abstain=c["abstain"],
                calls=sum(r["calls"] for r in runs),switches=sum(r["action"]=="switch" for r in runs),
                coverage=accepted/n if n else None, risk=c["wrong"]/accepted if accepted else None)


def fold_data(rows):
    for family in sorted({r["family"] for r in rows}):
        train=[r for r in rows if r["family"]!=family]
        test=[r for r in rows if r["family"]==family]
        yield family,list(observed(train)),test


def evaluate(rows, rule, **kwargs):
    runs=[]
    for family,train,test in fold_data(rows):
        runs.extend(route(row,train,rule,**kwargs) for row in test)
    return {"metrics":summary(runs),"runs":runs}


def acquire(keys, reveal, budget, method, seed):
    """The selection function can access a training outcome only after purchase."""
    rng=random.Random(seed)
    available=list(range(len(keys)))
    rng.shuffle(available)
    seen=[]
    while available and len(seen)<budget:
        def value(i):
            group=keys[i]
            pairs=[p for k,p in seen if k==group]
            if method=="uniform":
                return 0.
            if method=="fewest":
                return -len(pairs)
            if method!="information":
                raise ValueError("Unknown acquisition method")
            v=decision(fit(pairs))["value_of_pair"]
            return priority(v,keys.count(group),1.)
        best=max(available,key=value)
        available.remove(best)
        seen.append((keys[best],reveal(best)))
    return seen


def purchase_study(rows,budget=4,seeds=20):
    result={}
    for method in ("uniform","fewest","information"):
        metrics=[]
        for seed in range(seeds):
            runs=[]
            purchased=0
            for family,train,test in fold_data(rows):
                selected=acquire([k for k,p in train],lambda i:train[i][1],budget,method,seed)
                purchased+=len(selected)
                runs.extend(route(row,selected,"cautious") for row in test)
            metrics.append(dict(summary(runs),purchased=purchased))
        result[method]={k:round(sum(m[k] for m in metrics)/seeds,3)
                        for k in ("verified","wrong","abstain","calls","purchased")}
    return dict(budget_per_fold=budget,seeds=seeds,means=result)


def report():
    rows=cases()
    return dict(log_sha256=sha256(LOG.read_bytes()).hexdigest(),unique_records=len(load_rows()),
                public_checks=len(PUBLIC),independent_per_public_pass=AUDITS,
                eligible=sum(1 for _ in observed(rows)),
                policies={rule:evaluate(rows,rule) for rule in RULES},
                purchases=purchase_study(rows),cases=rows)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--json",action="store_true")
    args=p.parse_args()
    out=report()
    if args.json:
        print(json.dumps(out,indent=2))
    else:
        print(out["unique_records"],"unique model outputs |",out["eligible"],"failed drafts")
        print("policy      verified  wrong  abstain  calls  switches")
        for policy,entry in out["policies"].items():
            m=entry["metrics"]
            print(f"{policy:11} {m['verified']:8} {m['wrong']:6} {m['abstain']:8} {m['calls']:6} {m['switches']:9}")
        print("Simulated label purchases | equal unit costs | means across seeds")
        print(json.dumps(out["purchases"],indent=2))
