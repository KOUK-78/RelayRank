"""Rebuild the Week 2 lessons and compare all policies on identical recorded starts."""
import argparse
import csv
from collections import Counter
from hashlib import sha256
from io import StringIO
import json

import learned
import policy
import rank
import relay
import study
from catalog import SCHEMAS
from models import ROOT, MODELS
from stress import fresh_count


def totals(rows):
    m = study.summary(rows)
    m["verified_fraction"] = m["verified"]/m["n"] if m["n"] else None
    m["revisions"] = m["calls"]-m["n"]
    return m


def pair_lesson():
    example = json.loads((ROOT/"example.json").read_text(encoding="utf8"))
    result = rank.rank(example["arms"],example["rows"],example["query"])
    for pair in result["comparisons"]:
        pair["missing_ids"] = [r["id"] for r in example["rows"]
                               if not {pair["a"],pair["b"]} <= set(r["order"])]
    trace = {}
    probability = rank.logistic([[1,7],[3,7]],[0,1],[3,7],trace)
    return dict(example=result, trace=trace, probability=probability)


def costs(rows):
    """Simulated prices. Replay timing and real model load times are intentionally excluded."""
    task, source = "inventory.high", MODELS[0]
    target = next(r for r in rows if (r["task"],r["source"]) == (task,source))
    key = target["bucket"]
    relevant = [p for k,p in relay.training_for("inventory") if k==key]
    mass = policy.fit(relevant)
    scenarios=[]
    for price in (0,.02):
        results={}
        for name in ("draft","repair","switch","joint","cautious"):
            runs = study.evaluate(rows,name,seconds=(4,8),price=price)["runs"]
            point = next(r for r in runs if (r["task"],r["source"])==(task,source))
            results[name] = dict(point=point,metrics=totals(runs))
        scenarios.append(dict(price=price,results=results))
    return dict(task=task, source=source, bucket=key[1], assumptions_s=[4,8], harm=2,
                counts=[relevant.count(pair) for pair in policy.PAIRS], mass=mass,
                posterior=[w/sum(mass) for w in mass], scenarios=scenarios)


def collect(rows):
    """Choose on the public input, then grade only the released query on the follow-up data."""
    output=[]
    for case in rows:
        task, source = case["task"], case["source"]
        for name in relay.OPTIONS:
            for strict in (False,True):
                result=relay.run(task,source,name,strict=strict)
                chosen=result["decision"]
                answer=result["answer"]
                passed=fresh_count(task,answer) if answer is not None else None
                outcome="abstain" if passed is None else "verified" if passed==48 else "wrong"
                output.append(dict(task=task, family=case["family"], source=source, policy=name,
                                   strict=strict, action=chosen["action"], selected=chosen.get("selected",chosen["action"]),
                                   result=outcome, calls=len(result["trace"]), passed=passed,
                                   blocked=result.get("gate",{}).get("passed") is False))
    return output


def compare(runs):
    output={}
    for strict in (False,True):
        subset=[r for r in runs if r["strict"]==strict]
        baseline={(r["task"],r["source"]):r for r in subset if r["policy"]=="diagnostic"}
        for name in relay.OPTIONS:
            matched=[r for r in subset if r["policy"]==name]
            if len(matched)!=len(baseline) or len(baseline)!=24:
                raise ValueError("Incomplete paired replay")
            diff=Counter()
            changed=[]
            for r in matched:
                ref=baseline[r["task"],r["source"]]
                delta=int(r["result"]=="verified")-int(ref["result"]=="verified")
                diff[delta]+=1
                if delta:
                    changed.append(dict(task=r["task"],source=r["source"],delta=delta))
            output[name+("_strict" if strict else "")]=dict(
                metrics=totals(matched),
                families={f:totals([r for r in matched if r["family"]==f]) for f in sorted(SCHEMAS)},
                versus_guided=dict(more=diff[1],same=diff[0],fewer=diff[-1],changes=changed))
    return output


def report():
    rows=study.cases()
    original={rule:totals(study.evaluate(rows,rule)["runs"]) for rule in study.RULES}
    folds={}
    for family in sorted(SCHEMAS):
        train=learned.training_rows(family)
        held=[r["task"]+"|"+r["source"] for r in rows if r["family"]==family]
        excluded=[r["task"]+"|"+r["source"] for r in rows
                  if r["family"]!=family and r["bucket"][1]=="passed"]
        ids=[row["id"] for row in train]+held+excluded
        if len(ids)!=len(set(ids)) or len(ids)!=len(rows):
            raise ValueError("Split does not partition the starts")
        folds[family]=dict(training=train,held=held,already_passed=excluded)
    runs=collect(rows)
    inputs=["routing_records.jsonl","diagnostic_records.jsonl","example.json"]
    digests={p:sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for p in inputs}
    return dict(version=1, inputs_lf_sha256=digests, original=original,
                protocol=dict(training_audit=[1000,1047],strict_gate=[2000,2007],evaluation=[3000,3047],
                              starts=len(rows),features=learned.FEATURES,methods=relay.OPTIONS),
                folds=folds, lesson=pair_lesson(),costs=costs(rows), comparison=compare(runs),
                example=relay.run("support.latest",MODELS[1],"rpc",strict=True)["decision"]),runs


def rounded(x):
    if isinstance(x,float):
        return round(x,9)
    if isinstance(x,(list,tuple)):
        return [rounded(v) for v in x]
    if isinstance(x,dict):
        return {k:rounded(v) for k,v in x.items()}
    return x


def exports(data,runs):
    buf=StringIO()
    writer=csv.DictWriter(buf,fieldnames=list(runs[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(runs)
    return {"week2.json":json.dumps(rounded(data),sort_keys=True,allow_nan=False,indent=2)+"\n",
            "week2_runs.csv":buf.getvalue()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--write",action="store_true",help="Regenerate results/week2*")
    mode.add_argument("--check",action="store_true",help="Fail on drift from tracked evidence")
    args=parser.parse_args()
    data,runs=report()
    print("Follow-up | strict gate enabled | replay of 24 starts")
    print("policy        verified wrong withheld calls    coverage   risk")
    for name in relay.OPTIONS:
        m=data["comparison"][name+"_strict"]["metrics"]
        risk="undefined" if m["risk"] is None else f'{m["risk"]:.1%}'
        print(f"{name:13} {m['verified']:8} {m['wrong']:5} {m['abstain']:8} {m['calls']:5} {m['coverage']:11.1%} {risk:>6}")
    if args.write or args.check:
        for name, contents in exports(data,runs).items():
            file=ROOT/"results"/name
            if args.write:
                file.parent.mkdir(exist_ok=True)
                file.write_text(contents,encoding="utf8",newline="\n")
            elif not file.exists() or file.read_text(encoding="utf8")!=contents:
                raise SystemExit("Evidence mismatch in "+name)
        print("Evidence written." if args.write else "Evidence matches.")


if __name__=="__main__":
    main()
