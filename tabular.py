"""Optional local TabPFN adapter and matched three-way preference experiment."""
import argparse
from hashlib import sha256
from importlib.metadata import version
from importlib.util import find_spec
from itertools import combinations
import json
import math
import os
from pathlib import Path

from catalog import SCHEMAS
from learned import ARMS, features, training_rows
from rank import logistic
from study import cases, summary

REWARD={"verified":1,"abstain":0,"wrong":-2}


def availability(path=None):
    path=path or os.getenv("RELAY_TABPFN_CHECKPOINT")
    missing=[name for name in ("tabpfn","torch","numpy") if find_spec(name) is None]
    local=bool(path and Path(path).is_file() and Path(path).stat().st_size)
    return {"status":"ready" if not missing and local else "unavailable",
            "missing":missing,"checkpoint_found":local}


def local_model(path=None):
    path=path or os.getenv("RELAY_TABPFN_CHECKPOINT")
    check=availability(path)
    if check["status"]!="ready":
        raise RuntimeError("Local TabPFN unavailable. Check dependencies and RELAY_TABPFN_CHECKPOINT. No score computed.")
    from tabpfn import TabPFNClassifier
    return TabPFNClassifier(model_path=str(Path(path).resolve()),device="cpu",random_state=42)


def predict(model,x,y,queries):
    """Trace X[n,d], y[n], Q[m,d] -> probabilities[m,2] for strictly observed preferences."""
    import numpy as np
    xs=np.asarray(x,dtype=float)
    labels=np.asarray(y,dtype=float)
    qs=np.asarray(queries,dtype=float)
    if (xs.ndim!=2 or qs.ndim!=2 or not xs.shape[1] or not len(qs)
        or xs.shape[1]!=qs.shape[1] or labels.shape!=(len(xs),)
        or set(labels)!={0.,1.} or not np.isfinite(xs).all() or not np.isfinite(qs).all()):
        raise ValueError("Expected finite feature matrices and both binary classes")
    model.fit(xs,labels.astype(int))
    probs=np.asarray(model.predict_proba(qs),dtype=float)
    if (probs.shape!=(len(qs),2) or sorted(model.classes_)!=[0,1]
        or not np.isfinite(probs).all() or (probs<0).any() or (probs>1).any()
        or not np.allclose(probs.sum(axis=1),1.)):
        raise ValueError("Invalid classifier probabilities")
    return probs[:,list(model.classes_).index(1)].tolist()


def pair_data(rows,a,b):
    xs,ys=[],[]
    missing=ties=0
    for row in rows:
        labels=row["labels"]
        if labels.get(a) is None or labels.get(b) is None:
            missing+=1
        elif labels[a]==labels[b]:
            ties+=1
        else:
            xs.append(row["x"])
            ys.append(int(REWARD[labels[a]]>REWARD[labels[b]]))
    return xs,ys,ties,missing


def experiment(factory=None):
    """Identical inputs for the two backends. This comparison excludes measured ties."""
    output=[]
    fits=0
    for family in sorted(SCHEMAS):
        train=training_rows(family)
        tests=[r for r in cases() if r["family"]==family and r["bucket"][1]!="passed"]
        q=[features(r["task"],r["source"],r["arms"]["draft"]["checks"]) for r in tests]
        votes=[dict.fromkeys(ARMS,0.) for _ in q]
        pairs=[]
        for a,b in combinations(ARMS,2):
            x,y,ties,missing=pair_data(train,a,b)
            if not y or len(set(y))==1:
                ps=[y[0] if y else .5]*len(q)
                source="constant" if y else "unobserved"
            else:
                source="tabpfn" if factory else "logistic"
                ps=predict(factory(),x,y,q) if factory else [logistic(x,y,row) for row in q]
                fits+=1
            pairs.append(dict(pair=[a,b],model=source,training=[len(x),len(q[0])],labels=[len(y)],
                              query=[len(q),len(q[0])],ties=ties,missing=missing,p_first=ps))
            for score,p in zip(votes,ps,strict=True):
                score[a]+=p
                score[b]+=1-p
        output.append(dict(family=family,pairs=pairs,
                           ranks=[dict(task=r["task"],source=r["source"],votes=v,
                                       order=sorted(ARMS,key=lambda a:-v[a]))
                                  for r,v in zip(tests,votes,strict=True)]))
    return {"fitted_pairs":fits,"failed_starts":sum(len(f["ranks"]) for f in output),
            "folds":output,"strict_replay":evaluate_choices(output)}


def evaluate_choices(folds):
    """Score only after all choices have been fixed. Leave passing drafts alone."""
    from ablation import score
    chosen={(r["task"],r["source"]):r["order"][0] for f in folds for r in f["ranks"]}
    rows=[]
    for row in cases():
        task,source=row["task"],row["source"]
        arm="draft" if row["bucket"][1]=="passed" else chosen.pop((task,source))
        rows.append({**score(task,source,arm,True),"preference":arm})
    if chosen:
        raise ValueError("Unexpected routing decisions")
    return dict(metrics=summary(rows),runs=rows)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checkpoint",type=Path)
    p.add_argument("--logistic",action="store_true")
    args=p.parse_args()
    if args.logistic:
        print(json.dumps(experiment(),indent=2))
    else:
        path=args.checkpoint or os.getenv("RELAY_TABPFN_CHECKPOINT")
        info=availability(path)
        if info["status"]!="ready":
            print(json.dumps({**info,"predictions":None}))
            raise SystemExit(2)
        res=experiment(lambda:local_model(path))
        with Path(path).open("rb") as file:
            digest=sha256()
            for chunk in iter(lambda:file.read(1024*1024),b""):
                digest.update(chunk)
        print(json.dumps(dict(version=version("tabpfn"),checkpoint_sha256=digest.hexdigest(),
                              backend="tabpfn",results=res),indent=2))
