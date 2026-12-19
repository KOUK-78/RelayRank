"""Measure counterexample feedback and a separate verification gate against a fresh test set."""
import json
from collections import Counter
from models import MODELS
from catalog import QUESTIONS
from relay import run
from stress import fresh_count
from study import summary

COMPARE=("draft","repair","switch","qwen3","joint","cautious","diagnostic")


def score(task,source,policy,strict):
    response=run(task,source,policy,strict=strict)
    sql=response["answer"]
    n=fresh_count(task,sql) if sql is not None else None
    label="abstain" if sql is None else "verified" if n==48 else "wrong"
    return dict(task=task,source=source,action=response["decision"]["action"],
                calls=len(response["trace"]),result=label,passed=n,
                blocked=response.get("gate",{}).get("passed") is False)


def compare():
    output={}
    for policy in COMPARE:
        for strict in [False,True]:
            rows=[score(t,s,policy,strict) for t in QUESTIONS for s in MODELS]
            key=policy+("_strict" if strict else "")
            output[key]=dict(metrics=summary(rows),runs=rows)
    return output


if __name__=="__main__":
    print("Exploratory follow-up | 48 fresh audit databases per accepted query")
    print("policy               verified  wrong  abstain  calls  gate blocks")
    for policy,result in compare().items():
        m=result["metrics"]
        blocks=sum(row["blocked"] for row in result["runs"])
        print(f"{policy:21} {m['verified']:8} {m['wrong']:6} {m['abstain']:8} {m['calls']:6} {blocks:12}")
