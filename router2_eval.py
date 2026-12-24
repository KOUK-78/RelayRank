"""Grade sealed explorer policies using only the prior study's signed outcome records."""
from collections import Counter
import argparse

import numpy as np

import release_eval as base
from release_metrics import group, metrics, intervals
from router2 import RUN, OUT, METHODS, MODELS, SOURCES, prepare

RANK = ("rank_logistic","rank_tabpfn")
ALL = METHODS+RANK


def auc(values,labels):
    pos=[v for v,y in zip(values,labels,strict=True) if y]
    neg=[v for v,y in zip(values,labels,strict=True) if not y]
    if not pos or not neg:
        return None
    return sum((p>n)+.5*(p==n) for p in pos for n in neg)/(len(pos)*len(neg))


def rank(rows):
    for block in group(rows,"source").values():
        k=sum(r["agreement"] for r in block)
        valid=[r for r in block if r["executable"]]
        for m in MODELS:
            order=sorted(valid,key=lambda r:(-r["scores"][m],r["task"]))
            ids={r["task"] for r in order[:k]}
            for r in block:
                r["rank_"+m]=r["task"] in ids


def paired(rows,a,b):
    bins=Counter()
    for r in rows:
        if r[a]!=r[b]:
            delta="gained" if r[b] else "lost"
            bins[delta+"_"+{1:"match",0:"error",None:"ungraded"}[r["match"]]]+=1
    return dict(bins)


def bootstrap(rows):
    """Pair by database and preserve full-sample source weights."""
    rng=np.random.default_rng(42)
    total=np.zeros((10000,1+2*len(ALL)))
    for block in group(rows,"source").values():
        values=[]
        for batch in group(block,"db").values():
            row=[len(batch)]
            for method in ALL:
                d=metrics(batch,method)
                row.extend([d["released"],d["matched"]])
            values.append(row)
        a=np.array(values,dtype=float)
        counts=rng.integers(len(a),size=(len(total),len(a)))
        draws=a[counts].sum(1)
        total+=draws*(len(block)/draws[:,[0]])
    matches={m:total[:,2+2*i] for i,m in enumerate(ALL)}
    release={m:total[:,1+2*i] for i,m in enumerate(ALL)}
    def risk(m):
        return np.divide(release[m]-matches[m],release[m],out=np.full(len(total),np.nan),where=release[m]>0)
    comparisons=[("agreement","intersection"),("gated_logistic","gated_tabpfn"),RANK,("agreement","rank_tabpfn")]
    return {b+"_minus_"+a:dict(yield_difference=intervals((matches[b]-matches[a])/len(rows)),
             risk_difference=intervals(risk(b)-risk(a))) for a,b in comparisons}


def evaluate(data,decisions):
    if len(data)!=1169 or {r["task"] for r in data}!=set(decisions):
        raise ValueError("Incomplete outcome data")
    rows=[]
    for r in data:
        d=decisions[r["task"]]
        if (d["calls"]!=2 or d["executable"]!=r["executable"] or d["agreement"]!=r["agreement"]
                or d["logistic"]!=r["learned"] or (not d["executable"] and any(d[k] for k in METHODS))):
            raise ValueError("Unmatched decision")
        rows.append(dict(task=r["task"],source=r["source"],db=r["db"],match=r["match"],**d))
    rank(rows)
    blocks={"all":rows,**group(rows,"source")}
    table={k:{m:metrics(v,m) for m in ALL} for k,v in blocks.items()}
    scores={}
    for k,b in blocks.items():
        valid=[r for r in b if r["executable"]]
        labels=[r["match"] or 0 for r in valid]
        scores[k]={}
        for m in MODELS:
            p=[r["scores"][m] for r in valid]
            scores[k][m]=dict(n=len(p),auc=auc(p,labels),
                brier=sum((v-y)**2 for v,y in zip(p,labels,strict=True))/len(p))
    passes={m:all(table[src][m]["coverage"]>=.15 and table[src][m]["risk"] is not None
                  and table[src][m]["risk"]<=.10 for src in SOURCES) for m in ALL}
    transitions={b+"_vs_"+a:paired(rows,a,b) for a,b in
                 [("agreement","intersection"),RANK,("gated_logistic","gated_tabpfn"),("agreement","witness")]}
    return dict(summary=table,passes_both_sources=passes,scores=scores,transitions=transitions,
                per_database={k:{m:metrics(v,m) for m in ALL} for k,v in group(rows,"db").items()},
                paired_intervals=bootstrap(rows),seed=42,replicates=10000)


def run(check=False):
    decisions,seal=prepare()
    if seal!=base.read(OUT/"seal.json") or decisions!=base.read(RUN/"decisions.json"):
        raise ValueError("Seal mismatch")
    for filename,report in [("graded","report"),("audited","sensitivity")]:
        data=base.read(base.RUN/(filename+".json"))
        parent=base.read(base.REPORT/(report+".json"))
        if base.digest(data)!=parent["outcomes"]:
            raise ValueError("Grades changed")
        result=evaluate(data,decisions)
        result.update(tabpfn=seal["tabpfn"],decision_hash=seal["decision_hash"],outcomes=parent["outcomes"],
                      kind="Exploratory replay with "+filename+" outcomes",fresh_generation_calls=0,
                      fit_and_calibration_calls=792,authority="local dev reference comparison")
        for k,block in result["summary"].items():
            for a,b in (("agreement","agreement"),("logistic","learned"),("executable","executable")):
                if block[a]!=parent["summary"][k][b]:
                    raise ValueError("Original metrics differ")
        path=OUT/(report+".json")
        if check:
            if base.read(path)!=result:
                raise ValueError("Derived report differs")
        else:
            base.save(path,result)
        print(filename,"passed", [m for m,ok in result["passes_both_sources"].items() if ok])
        for m,r in result["summary"]["all"].items():
            print(m,r["matched"],r["released"],r["risk"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    run(parser.parse_args().check)
