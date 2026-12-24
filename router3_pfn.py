"""Offline transfer scoring from sealed training examples and unlabeled features."""
from pathlib import Path
import hashlib
import json
import os

from router2_pfn import CHECKPOINT,ROOT

RUN=ROOT/"runtime/router_v3"
OUT=ROOT/"results/router_v3"


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def score():
    os.environ.update(HF_HUB_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",TABPFN_DISABLE_TELEMETRY="1")
    model_path=Path.home()/"Downloads/tabpfn-v2-classifier.ckpt"
    doc=json.loads((OUT/"panel.json").read_text())
    if sha(model_path)!=CHECKPOINT or sha(RUN/"train.json")!=doc["train"]:
        raise ValueError("Checkpoint or training drift")
    train=json.loads((RUN/"train.json").read_text())
    query=json.loads((RUN/"features.json").read_text())
    if any(set(r)!={"task","features","witness"} for r in query):
        raise ValueError("Unexpected classifier data")
    valid=[r for r in query if r["features"][0]]
    import numpy as np
    import torch
    import tabpfn
    if tabpfn.__version__!="2.0.9":
        raise ValueError("Use the isolated v2 environment")
    torch.set_num_threads(4)
    torch.manual_seed(42)
    clf=tabpfn.TabPFNClassifier(model_path=model_path,device="cpu",n_estimators=4,n_jobs=1,random_state=42)
    clf.fit(np.array([r["features"] for r in train],float),np.array([r["match"] for r in train],int))
    if list(clf.classes_)!=[0,1]:
        raise ValueError("Class encoding drift")
    scores={}
    for i in range(0,len(valid),128):
        batch=valid[i:i+128]
        probabilities=clf.predict_proba(np.array([r["features"] for r in batch],float))[:,1]
        scores.update({r["task"]:float(v) for r,v in zip(batch,probabilities,strict=True)})
        print(len(scores),"scored",flush=True)
    result=dict(version=tabpfn.__version__,sha256=CHECKPOINT,scores=scores,features=sha(RUN/"features.json"))
    target=RUN/"scores.json"
    if target.exists():
        if json.loads(target.read_text())!=result:
            raise ValueError("Scores differ")
    else:
        with target.open("x",encoding="utf8",newline="\n") as f:
            json.dump(result,f,sort_keys=True,allow_nan=False,indent=2)
            f.write("\n")


if __name__=="__main__":
    score()
