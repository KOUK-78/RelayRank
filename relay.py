"""Route a registered SQL task with public checks and a frozen, out-of-domain policy."""
import argparse
from contextlib import nullcontext
from functools import lru_cache
import json
import time
from catalog import QUESTIONS, load_rows, message
from models import MODELS, fingerprint, generate, private_server
from verify_sql import PUBLIC, public
from policy import context
from study import choose, grade, RULES
from diagnostics import EXAMPLES, build, TARGET
from stress import stress
import learned

OPTIONS=RULES+("diagnostic",)+learned.METHODS


class IncompleteChecks(Exception):
    """A verifier failed to return the registered set of public results."""


@lru_cache(maxsize=1)
def records():
    return load_rows()


@lru_cache(maxsize=1)
def diagnostic_records():
    return load_rows(EXAMPLES)


@lru_cache(maxsize=6)
def training_for(held_out):
    """Never run the private auditor on the target domain while serving."""
    examples=[]
    data=records()
    for task in QUESTIONS:
        if task.split(".")[0]==held_out:
            continue
        for first in MODELS:
            draft=data[first,fingerprint(message(task))]["sql"]
            key=context(first,public(task,draft))
            if key[1]=="passed":
                continue
            rev=fingerprint(message(task,draft))
            second=next(m for m in MODELS if m!=first)
            pair=tuple(grade(task,data[m,rev])["result"] for m in (first,second))
            examples.append((key,pair))
    return tuple(examples)


def run(task, first=MODELS[0], policy="cautious", calls=2, price=0., harm=2.,
        repair_s=0., switch_s=0., port=None, deadline_s=300., strict=False,
        observe=None, cancelled=None):
    if (task not in QUESTIONS or first not in MODELS or policy not in OPTIONS or type(calls) is not int or calls not in (1,2)
        or not 0<deadline_s<=600 or not all(0<=n<=1e6 for n in (price,harm,repair_s,switch_s))):
        raise ValueError("Invalid request")
    deadline=time.monotonic()+deadline_s
    trace=[]
    out={"task":task,"question":QUESTIONS[task],"source":first,"policy":policy,
         "mode":"replay" if port is None else "live","trace":trace,"answer":None,"state":"abstain"}
    def emit(kind,**payload):
        if cancelled and cancelled():
            raise InterruptedError("Cancelled")
        if observe:
            observe(kind,payload)
    def ask(model,text,example=False):
        if len(trace)>=calls or time.monotonic()>=deadline:
            raise TimeoutError
        emit("generate",model=model,attempt=len(trace)+1)
        if port is None:
            raw=(diagnostic_records() if example else records())[model,fingerprint(text)]
        else:
            raw=generate(port,model,text,deadline-time.monotonic())
        sql=raw["sql"]
        emit("candidate",model=model,sql=sql,attempt=len(trace)+1,
             tokens=raw.get("output_tokens"),generation_ms=raw.get("wall_ms"),load_ms=raw.get("load_ms"))
        tests=public(task,sql)
        trace.append({"model":model,"checks":tests,"candidate":sql})
        emit("checks",model=model,checks=tests,attempt=len(trace))
        if (tuple(t.get("name") for t in tests) != PUBLIC
                or any(t.get("verdict") not in ("pass","fail","invalid") for t in tests)):
            raise IncompleteChecks
        if time.monotonic()>=deadline:
            raise TimeoutError
        return sql,tests
    try:
        sql,tests=ask(first,message(task))
        key=context(first,tests)
        train=training_for(task.split(".")[0]) if (key[1]!="passed" and calls>1 and policy in ("joint","cautious","votes")) else ()
        left=deadline-time.monotonic()
        if left<=0:
            raise TimeoutError
        use_example=policy=="diagnostic"
        if policy in learned.METHODS:
            if calls==1 or key[1]=="passed":
                info=choose("draft",key,(),calls)
            else:
                info=learned.select(task,first,tests,policy,harm,price,(repair_s,switch_s),left)
                use_example=info["selected"]=="diagnostic"
        else:
            info=choose("qwen3" if use_example else policy,key,train,calls,harm,price,(repair_s,switch_s),left)
        out["decision"]=info
        if info["action"] in ("repair","switch"):
            target=first if info["action"]=="repair" else next(m for m in MODELS if m!=first)
            if use_example and policy=="diagnostic":
                info["reason"]="Qwen3 with one public counterexample"
            emit("decision",**info)
            sql,tests=ask(target,build(task,sql) if use_example else message(task,sql),use_example)
        else:
            emit("decision",**info)
        if info["action"]!="abstain" and all(r["verdict"]=="pass" for r in tests):
            if strict:
                out["gate"]=stress(task,sql)
                emit("gate",**out["gate"])
                if out["gate"].get("passed") is not True:
                    out["reason"]="Extra verification failed"
                    return out
            if time.monotonic()>=deadline:
                raise TimeoutError
            out.update(state="public_pass",answer=sql)
    except IncompleteChecks:
        out["reason"]="Incomplete public verification"
        if "decision" not in out:
            out["decision"]=dict(action="abstain",reason=out["reason"])
            emit("decision",**out["decision"])
    except TimeoutError:
        out["reason"]="Time budget exhausted"
    return out


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--task",choices=QUESTIONS,default="shop.balanced")
    p.add_argument("--first",choices=MODELS,default=MODELS[0])
    p.add_argument("--policy",choices=OPTIONS,default="cautious")
    p.add_argument("--strict",action="store_true",help="Reject a candidate that fails extra checks")
    p.add_argument("--calls",type=int,choices=(1,2),default=2)
    p.add_argument("--price",type=float,default=0)
    p.add_argument("--harm",type=float,default=2)
    p.add_argument("--repair-s",type=float,default=0)
    p.add_argument("--switch-s",type=float,default=0)
    p.add_argument("--deadline-s",type=float,default=300)
    p.add_argument("--live",action="store_true")
    args=vars(p.parse_args())
    port=21580 if args.pop("live") else None
    with (private_server(port) if port else nullcontext()):
        print(json.dumps(run(port=port,**args),indent=2))
