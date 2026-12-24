"""Explain a frozen cutoff using calibration data only, without selecting another policy."""
from collections import Counter
import numpy as np

import release_eval as run


def diagnose():
    rows,pairs = run.material()
    run.sealed(rows,pairs)
    trained = run.read(run.RUN/"selector.json")
    model = run.s.ar.Logistic()
    model.mu,model.sd,model.w = [np.asarray(trained[k]) for k in ("mu","sd","w")]
    model.b = trained["b"]
    roles = {"calibrate"}
    questions = run.inputs(rows,roles)
    refs = run.inputs(rows,roles,True)
    limited = run.limits().intersection(questions)
    observations = []
    used = Counter()
    for db,block in run.batches(rows,roles):
        for row in block:
            k = row["task"]
            if k in limited:
                continue
            a,_,x = run.observe(db,questions[k],pairs[k])
            if a.signature is not None:
                y = run.label(db,pairs[k][0]["sql"],refs[k],False)
                observations.append((model.predict(x),bool(y)))
                used[k.split(":")[0]] += 1
    if (run.s.ar.cutoff(observations)!=trained["cutoff"] or
            len(observations)!=trained["used"]["calibrate"]):
        raise ValueError("Calibration does not reproduce the sealed threshold")
    candidates = []
    for threshold in sorted({v for v,_ in observations},reverse=True):
        selected = [y for v,y in observations if v>=threshold]
        n = len(selected)
        if n>=run.s.ar.MIN_RELEASE:
            wrong = n-sum(selected)
            candidates.append(dict(n=n,errors=wrong,risk=wrong/n))
    result = dict(kind="Post-run diagnosis of original calibration rule",usable=dict(used),
                  thresholds_with_minimum_count=len(candidates),
                  satisfying_risk=sum(r["risk"]<=run.s.ar.CAP for r in candidates),
                  minimum_risk=min(candidates,key=lambda r:r["risk"]) if candidates else None,
                  frozen_cutoff=trained["cutoff"])
    run.save(run.REPORT/"calibration.json",result)
    print(result)


if __name__=="__main__":
    diagnose()
