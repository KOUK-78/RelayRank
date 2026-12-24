"""Study 4. Observe public executions, seal choices, then score original and audit copies."""
from contextlib import closing
from math import comb
from pathlib import Path
import sqlite3
import sys
import numpy as np

import external_eval as ev
import release_eval as base
import release_study as study
import router4_panel as panel
from reference_check import instance
from release_metrics import group,intervals,metrics
from router2_data import witnessed
from router2_eval import paired
from router4_rule import METHODS,decide,flags,score

RUN,OUT=panel.RUN,panel.OUT
LOCK="601a3708387baac44ba156d8de63c7c31fd123b816c51f703d976cbc1e45a7d5"


def material():
    rows,public=panel.check()
    if base.digest(base.read(OUT/"panel.json"))!=LOCK:
        raise ValueError("Unknown lock")
    with closing(sqlite3.connect(panel.DB.resolve().as_uri()+"?mode=ro",uri=True)) as con:
        records=panel.collector.saved(con,panel.jobs(rows,public))
        if (len(records)!=2*panel.N or con.execute("SELECT count(*) FROM pending").fetchone()[0]
                or con.execute("PRAGMA quick_check").fetchone()!=("ok",)):
            raise ValueError("Generation incomplete")
    return rows,public,{r["task"]:(records[i],records[i+panel.N]) for i,r in enumerate(rows)}


def compare(connection,pair,ordered):
    a,b=(ev.execute(connection,p["sql"],ordered) for p in pair)
    return a is not None and a==b,a


def observe(rows,public,pairs,data_path=panel.data_path):
    features={}
    diagnostics={}
    for name,block in group(rows,"db").items():
        originals={}
        with instance(data_path(name)) as db:
            for r in block:
                k=r["task"]
                q=public[k]["question"]
                a,b,x=base.observe(db,q,pairs[k])
                ordered=bool(x[19] or x[13] or x[43])
                stable,val=compare(db,pairs[k],ordered)
                features[k]=dict(task=k,features=list(x),witness=witnessed(a.signature))
                diagnostics[k]=dict(stable=stable,changes=0,conflicts=sum(flags(q,p["sql"]) for p in pairs[k]))
                originals[k]=(ordered,val)
        for version in panel.SEEDS[:2]:
            with instance(data_path(name,version)) as db:
                for k,(ordered,val) in originals.items():
                    same,result=compare(db,pairs[k],ordered)
                    diagnostics[k]["stable"] &= same
                    diagnostics[k]["changes"]+=int(same and result!=val)
    return [features[r["task"]] for r in rows],diagnostics


def choice(rows,pairs,features,diagnostics):
    scores=base.read(RUN/"scores.json")
    if (scores["features"]!=base.digest(features) or scores["sha256"]!=panel.prior.CHECKPOINT
            or scores["version"]!="2.0.9" or set(scores["scores"])!={r["task"] for r in features if r["features"][0]}):
        raise ValueError("Score drift")
    train=base.read(RUN/"train.json")
    model=study.ar.Logistic().fit([r["features"] for r in train],np.array([r["match"] for r in train]))
    inputs=[]
    for r,f in zip(rows,features,strict=True):
        k=r["task"]
        if k!=f["task"]:
            raise ValueError("Feature drift")
        inputs.append(dict(f,db=r["db"],logistic=model.predict(f["features"]),
                           tabpfn=scores["scores"].get(k),**diagnostics[k]))
    d=decide(inputs)
    seal=dict(panel=LOCK,inputs=base.digest(inputs),generations=base.digest(pairs),scores=base.digest(scores),
              decisions=base.digest(d),evaluator=study.sha(Path(__file__).read_bytes().replace(b"\r\n",b"\n")))
    return d,seal,inputs


def aggregate(checks):
    """Any known mismatch dominates unavailable grades, then unknown, then match."""
    return 0 if 0 in checks else None if None in checks else 1


def audit(rows,pairs,d):
    refs=panel.inputs()
    data=[]
    for name,block in group(rows,"db").items():
        results={r["task"]:[] for r in block}
        answers={r["task"]:[] for r in block}
        for version in ("original",*panel.SEEDS[2:]):
            with instance(panel.data_path(name,version)) as db:
                for r in block:
                    k=r["task"]
                    row=refs[int(k.split(":")[1])]
                    sql=row["query"]
                    if row["db_id"]!=name or study.sha(study.template(sql).encode())!=r["shape"]:
                        raise ValueError("Reference identity drift")
                    order=ev.ordered(sql)
                    gold=ev.execute(db,sql,order)
                    actual=ev.execute(db,pairs[k][0]["sql"],order)
                    if version=="original" and (actual is not None)!=d[k]["executable"]:
                        raise ValueError("Execution drift")
                    results[k].append(None if gold is None else int(gold==actual))
                    answers[k].append(gold)
        for k,checks in results.items():
            data.append(dict(task=k,db=name,match=aggregate(checks),checks=checks,
                             varied=len(set(v for v in answers[k] if v is not None))>1,**d[k]))
    return data


def bootstrap(data):
    rng=np.random.default_rng(42)
    blocks=list(group(data,"db").values())
    ids=rng.integers(len(blocks),size=(10000,len(blocks)))
    risks={}
    for m in METHODS:
        results=[metrics(b,m) for b in blocks]
        n=np.array([r["released"] for r in results])[ids].sum(1)
        w=np.array([r["mismatched"] for r in results])[ids].sum(1)
        risks[m]=np.divide(w,n,out=np.full(len(ids),np.nan),where=n>0)
    return {"v4":intervals(risks["v4"]),**{"v4_minus_"+m:intervals(risks["v4"]-risks[m])
            for m in METHODS if m!="v4"}}


def tied(scores,losses,quota):
    if len(scores)<quota or quota<1:
        return dict(shortfall=max(0,quota-len(scores)))
    cutoff=sorted(scores.values(),reverse=True)[quota-1]
    fixed=[k for k in scores if scores[k]>cutoff]
    ties=[k for k in scores if scores[k]==cutoff]
    take=quota-len(fixed)
    bad=sum(losses[k] for k in ties)
    err=sum(losses[k] for k in fixed)
    dist={i+err:comb(bad,i)*comb(len(ties)-bad,take-i)/comb(len(ties),take)
          for i in range(max(0,take-(len(ties)-bad)),min(bad,take)+1)}
    return dict(cutoff=cutoff,tied=len(ties),slots=take,bad=bad,fixed_errors=err,
                min_errors=min(dist),max_errors=max(dist),expected_errors=err+take*bad/len(ties),
                probability_below_10=sum(p for n,p in dist.items() if 10*n<quota),
                probability_at_most_10=sum(p for n,p in dist.items() if 10*n<=quota),
                probability_at_most_observed=sum(p for n,p in dist.items() if n<=sum(
                    losses[k] for k in sorted(scores,key=lambda k:(-scores[k],panel.digest(k)))[:quota])))


def report(data,inputs,pairs,seal):
    def table(rows):
        return {m:metrics(rows,m) for m in METHODS} if rows else {}
    single=[dict(r,match=r["checks"][0]) for r in data]
    multiple=table(data)
    v=multiple["v4"]
    costs={}
    for i,m in enumerate(study.models.MODELS):
        calls=[p[i] for p in pairs.values()]
        costs[m]=dict(calls=len(calls),empty=sum(not p["sql"] for p in calls),
                      seconds=round(sum(p["wall_ms"] for p in calls)/1000,2),
                      context_limit=sum(p["context_limit"] for p in calls),
                      tokens=sum(p["output_tokens"] for p in calls))
    priorities={r["task"]:score(r) for r in inputs if score(r) is not None}
    return dict(summary={"all":multiple},single=table(single),
                by_schema={name:table(block) for name,block in group(data,"db").items()},
                changed_reference=table([r for r in data if r["varied"]]),
                unavailable_by_instance=[sum(r["checks"][i] is None for r in data) for i in range(3)],
                paired={"v4_vs_"+m:paired(data,m,"v4") for m in METHODS if m!="v4"},
                covered_schemas={m:len({r["db"] for r in data if r[m]}) for m in METHODS},
                ties=tied(priorities,{r["task"]:int(r["match"]!=1) for r in data},30),
                intervals=bootstrap(data),success=bool(v["released"]>=30 and 10*v["mismatched"]<v["released"]),
                generation=costs,seal=base.digest(seal),grades=base.digest(data),
                tabpfn=dict(status="measured",sha256=panel.prior.CHECKPOINT,fit=110,version="2.0.9"))


def run(mode):
    rows,public,pairs=material()
    f,diag=observe(rows,public,pairs)
    if mode=="observe":
        base.save(RUN/"features.json",f)
        base.save(RUN/"diagnostics.json",diag)
        print("Observed",len(f))
        return
    if f!=base.read(RUN/"features.json") or diag!=base.read(RUN/"diagnostics.json"):
        raise ValueError("Observation drift")
    d,seal,inputs=choice(rows,pairs,f,diag)
    if mode=="decide":
        base.save(RUN/"decisions.json",d)
        base.save(OUT/"seal.json",seal)
        print("Sealed",len(d),seal["decisions"])
        return
    if d!=base.read(RUN/"decisions.json") or seal!=base.read(OUT/"seal.json"):
        raise ValueError("Decision seal failed")
    grades=audit(rows,pairs,d)
    stats=report(grades,inputs,pairs,seal)
    if mode=="grade":
        base.save(RUN/"grades.json",grades)
        base.save(OUT/"report.json",stats)
    elif mode!="check" or grades!=base.read(RUN/"grades.json") or stats!=base.read(OUT/"report.json"):
        raise ValueError("Grade or report drift")
    print(mode,len(grades),stats["summary"]["all"]["v4"])


if __name__=="__main__":
    run(sys.argv[1])
