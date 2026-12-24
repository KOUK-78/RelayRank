"""Offline official TabPFN v2 arm. Only the feature file is required for inference."""
import argparse
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import time

ROOT = Path(__file__).resolve().parent
RUN = ROOT/"runtime/router_v2"
CHECKPOINT = "f65a35685aeef42e31b796d9bfa34e68d6fc780bc98e7bff7763802964cf435f"
FEATURES = "c01db950f0c0af22ee013064738d5c6c20d9dba44873da255501d5444846df0d"


def predict(path):
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", TABPFN_DISABLE_TELEMETRY="1")
    raw = (RUN/"features.json").read_bytes()
    if hashlib.sha256(raw).hexdigest()!=FEATURES or hashlib.sha256(path.read_bytes()).hexdigest()!=CHECKPOINT:
        raise ValueError("Unexpected feature or checkpoint digest")
    rows = json.loads(raw)
    train = [r for r in rows if r["role"]=="fit" and r["valid"] and r["match"] is not None]
    test = [r for r in rows if r["role"] in ("calibrate","evaluate") and r["valid"]]
    if len(train)!=136 or any("match" in r for r in rows if r["role"]=="evaluate"):
        raise ValueError("Input boundary violated")
    print("Loading local classifier",len(train),len(test),flush=True)
    import numpy as np
    import torch
    from tabpfn import TabPFNClassifier
    packages = {k:version(k) for k in ("tabpfn","torch","numpy","scikit-learn","pandas","scipy","einops")}
    if packages["tabpfn"]!="2.0.9":
        raise ValueError("Use the dedicated v2 environment")
    print(packages,flush=True)
    torch.set_num_threads(4)
    torch.manual_seed(42)
    model = TabPFNClassifier(model_path=path,device="cpu",n_estimators=4,random_state=42,n_jobs=1)
    def matrix(block):
        return np.array([r["features"] for r in block],dtype=np.float64)
    start = time.perf_counter()
    model.fit(matrix(train), np.array([r["match"] for r in train],dtype=int))
    if list(model.classes_)!=[0,1]:
        raise ValueError("Unexpected class order")
    scores = {}
    for i in range(0,len(test),128):
        batch = test[i:i+128]
        p = model.predict_proba(matrix(batch))[:,1]
        if len(p)!=len(batch) or not np.all((p>=0)&(p<=1)):
            raise ValueError("Invalid probabilities")
        scores.update({r["task"]:float(v) for r,v in zip(batch,p)})
        print("Scored",len(scores),flush=True)
    meta = dict(status="measured",sha256=CHECKPOINT,features=FEATURES,checkpoint=path.name,
                python=platform.python_version(),packages=packages,device="cpu",estimators=4,
                seed=42,batch=128,fit=len(train),scored=len(scores))
    result = dict(meta=meta,scores=scores)
    output = RUN/"pfn.json"
    if output.exists():
        if json.loads(output.read_text())!=result:
            raise ValueError("Existing probabilities differ. Preserve the original run.")
    else:
        with output.open("x",encoding="utf8",newline="\n") as f:
            json.dump(result,f,indent=2,sort_keys=True,allow_nan=False)
    print("Fit and score seconds",round(time.perf_counter()-start,2))


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--checkpoint",type=Path,default=Path.home()/"Downloads/tabpfn-v2-classifier.ckpt")
    predict(cli.parse_args().checkpoint.resolve())
