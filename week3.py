"""Run the Week 3 checks from recorded inputs. Does not start model services."""
import argparse
from hashlib import sha256
import json
from math import exp, log, sqrt

import ablation
import holdout
import policy
import relay
import tabular
from models import ROOT, MODELS
from verify_sql import expected, public, run_sql
from week2 import rounded

REPORT=ROOT/"results"/"week3.json"


def attend(query, keys, values):
    """Single query scaled dot-product attention with scalar values."""
    if not query or not keys or len(values)!=len(keys) or any(len(k)!=len(query) for k in keys):
        raise ValueError("Mismatched attention shapes")
    logits=[sum(q*x for q,x in zip(query,key))/sqrt(len(query)) for key in keys]
    weights=[exp(s-max(logits)) for s in logits]
    weights=[w/sum(weights) for w in weights]
    return {"logits":logits,"weights":weights,"context":sum(v*w for v,w in zip(values,weights))}


def feedback():
    result=relay.run("support.latest",MODELS[1],"diagnostic",strict=True)
    draft,revised=result["trace"]
    example=next(c for c in draft["checks"] if c["verdict"]!="pass")
    return dict(first_failure=example,draft=draft["candidate"],revised=revised["candidate"],
                public_passes=[sum(t["verdict"]=="pass" for t in r["checks"]) for r in result["trace"]],
                gate=result["gate"],comparison={k:r["metrics"] for k,r in ablation.compare().items()})


def counterexamples():
    cases=[
        ("inventory.second", MODELS[1],"draft",
         {"items":[(1,1,10),(2,1,8),(3,2,6),(4,2,4),(5,2,4),(6,2,None)]}),
        ("graph.oneway",MODELS[0],"switch",
         {"cities":[(1,),(2,),(3,)],"routes":[(1,2),(2,1),(3,99),(88,1),(1,None)]}),
    ]
    output={}
    for task,model,arm,rows in cases:
        sql=relay.run(task,model,arm)["answer"]
        checks=public(task,sql)
        got=run_sql(task.split(".")[0],rows,sql)
        want=expected(task,rows)
        if len(checks)!=4 or any(c["verdict"]!="pass" for c in checks) or got==want:
            raise ValueError("Expected a public pass followed by an adversarial mismatch")
        output[task]=dict(candidate=sql,rows=rows,observed=got,expected=want)
    return output


def information():
    same=[int(r==s) for r,s in policy.PAIRS]
    diff=[int(p in (("verified","abstain"),("abstain","verified"),("wrong","wrong")))
          for p in policy.PAIRS]
    rows=[]
    for table in (same,diff):
        result=policy.decision(table,harm=1)
        rows.append(dict(mass=table,**result,
                         priority=policy.priority(result["value_of_pair"],12,2)))
    return rows


def output_diagnostics(records):
    """Post-hoc diagnosis only. A capped array may be incomplete, so never normalize it."""
    diagnostics=[]
    for row in records:
        outcomes=dict(raw=0,ascending=0,unique_ascending=0)
        first=None
        for key in holdout.PUBLIC+holdout.GATE+holdout.AUDIT:
            data=holdout.fixture(key)
            want=holdout.expected(row["task"],data)
            got=holdout.execute_fixture(holdout.SCHEMA,data,row["sql"])
            full=got is not None and len(got)<16
            outcomes["raw"]+=int(got==want)
            outcomes["ascending"]+=int(full and sorted(got)==want)
            outcomes["unique_ascending"]+=int(full and sorted(set(got))==want)
            if first is None and got!=want:
                first=dict(key=key,expected=want,observed=got)
        diagnostics.append(dict(task=row["task"],source=row["source"],arm=row["arm"],
                                matching_fixtures=outcomes,first_mismatch=first))
    return diagnostics


def report():
    holdout.verify_lock()
    records=holdout.LOG.read_bytes().replace(b"\r\n",b"\n")
    rows=[json.loads(line) for line in records.splitlines()]
    pilot=holdout.replay(rows)
    pilot.update(sha256_lf=sha256(records).hexdigest(),reference_checks=holdout.validate_gold())
    keys=[[0],[log(2)],[log(4)]]
    return rounded(dict(attention=[attend([1],keys,v) for v in ([0,1,1],[0,1,0])],
                        binary_logistic=tabular.experiment(),feedback=feedback(),
                        stress=counterexamples(),information=information(),library=pilot,
                        post_hoc_only=output_diagnostics(rows)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--write",action="store_true")
    mode.add_argument("--check",action="store_true")
    args=parser.parse_args()
    result=report()
    output=json.dumps(result,allow_nan=False,sort_keys=True,indent=2)+"\n"
    if args.write:
        REPORT.write_text(output,encoding="utf8",newline="\n")
    elif args.check:
        if REPORT.read_text(encoding="utf8")!=output:
            raise SystemExit("Week 3 evidence mismatch")
        print("Week 3 evidence matches.")
    print("Attention contexts", [r["context"] for r in result["attention"]])
    print("One-pair values",[r["value_of_pair"] for r in result["information"]])
    print("Adversarial failures",list(result["stress"]))
    print("Binary logistic fits",result["binary_logistic"]["fitted_pairs"])
    print("Local TabPFN status",tabular.availability())
    print("Library holdout",result["library"]["summary"])
