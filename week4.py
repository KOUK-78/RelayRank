"""Benchmark real loopback HTTP requests against frozen SQL replays. No external service."""
import argparse
from collections import Counter
from contextlib import contextmanager
import csv
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import platform
import random
import secrets
import socket
import sqlite3
from tempfile import TemporaryDirectory
from threading import Thread
import time

import httpx
import uvicorn
from api import build
from catalog import QUESTIONS, message
from engine import Engine
from models import ROOT, MODELS, DIGESTS, OPTIONS, fingerprint
from profile_models import TASK
from relay import OPTIONS as POLICIES, run
from store import Store, ACTIVE
from stress import fresh_count
from tasks import QUESTIONS as COLLEGE
from telemetry import percentile

RESULTS=ROOT/"results"
RELEASE=RESULTS/"release"
SEED=42
LIVE=RESULTS/"week4_live.jsonl"
TRIALS=("support.latest",MODELS[1],"diagnostic")
BASE=dict(task=TRIALS[0],first=TRIALS[1],policy=TRIALS[2],strict=True,calls=2)
EXPECTED_HEALTH=dict(unauthorized=401, metrics_unauthorized=401, health=200, invalid_limit=422,
                     replay_1=200, replay_2=200, created=202, duplicate=200, conflict=409,
                     metrics=200, restart_lookup=200, old_key_after_restart=401)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


@contextmanager
def local_api(db):
    """Use a fresh token, an OS-assigned port and a real Uvicorn server for each start."""
    token=secrets.token_urlsafe(32)
    store=Store(db)
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
            config=uvicorn.Config(build(Engine(store),token),log_level="error",access_log=False,
                                  ws="none",http="h11",loop="asyncio")
            server=uvicorn.Server(config)
            thread=Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
            thread.start()
            try:
                deadline=time.monotonic()+15
                while not server.started:
                    if not thread.is_alive() or time.monotonic()>deadline:
                        raise RuntimeError("Uvicorn failed to start")
                    time.sleep(.02)
                with httpx.Client(base_url=f"http://127.0.0.1:{port}",timeout=30,trust_env=False) as client:
                    yield client,{"Authorization":"Bearer "+token}
            finally:
                server.should_exit=True
                thread.join(20)
                if thread.is_alive():
                    raise RuntimeError("API did not shut down")
    finally:
        store.db.close()


def checks(client,auth):
    codes={}
    def check(label,response,expected):
        codes[label]=response.status_code
        require(response.status_code==expected,label)
        return response

    data=dict(task_id=next(iter(COLLEGE)),policy_id="local.adaptive.v1",budget_ms=60000,max_calls=2)
    key={**auth,"Idempotency-Key":"benchmark-only"}
    check("unauthorized",client.post("/v2/replay",json=BASE),401)
    check("metrics_unauthorized",client.get("/metrics"),401)
    check("health",client.get("/health",headers=auth),200)
    check("invalid_limit",client.post("/v2/replay",json={**BASE,"calls":3},headers=auth),422)
    for n,state in ((1,"abstain"),(2,"public_pass")):
        response=check(f"replay_{n}",client.post("/v2/replay",json={**BASE,"calls":n},headers=auth),200).json()
        require(response["state"]==state and len(response["trace"])==n,"Call cap mismatch")
    first=check("created",client.post("/v1/runs",json=data,headers=key),202).json()["run_id"]
    duplicate=check("duplicate",client.post("/v1/runs",json=data,headers=key),200)
    require(duplicate.json()["run_id"]==first,"Duplicate work")
    check("conflict",client.post("/v1/runs",json={**data,"max_calls":1},headers=key),409)
    endpoint=f"/v1/runs/{first}"
    for _ in range(150):
        terminal=client.get(endpoint,headers=auth).raise_for_status().json()["state"]
        if terminal not in ACTIVE:
            break
        time.sleep(.01)
    require(terminal in ("accepted","abstained"),"Submission not finished")
    check("metrics",client.get("/metrics",headers=auth),200)
    return codes, endpoint, terminal


def schedule():
    jobs=[(t,m,p,g) for p in POLICIES for t in QUESTIONS for m in MODELS for g in (False,True)]
    random.Random(SEED).shuffle(jobs)
    return jobs


def measure():
    records=[]
    jobs=schedule()
    with TemporaryDirectory() as temp:
        db=Path(temp)/"operations.db"
        with local_api(db) as (client,auth):
            codes,endpoint,terminal=checks(client,auth)
            for i,(task,model,policy,strict) in enumerate(jobs):
                spec=dict(task=task,first=model,policy=policy,calls=2,strict=strict)
                start=time.perf_counter_ns()
                response=client.post("/v2/replay",json=spec,headers=auth)
                elapsed=round((time.perf_counter_ns()-start)/1e6,4)
                episode=response.raise_for_status().json()
                sql=episode["answer"]
                # Private audit happens after timing and cannot affect the policy.
                result="abstain" if sql is None else "verified" if fresh_count(task,sql)==48 else "wrong"
                records.append(dict(sequence=i+1,mode="http_replay",task=task,source=model,
                                    policy=policy,strict=strict,action=episode["decision"]["action"],
                                    result=result,calls=len(episode["trace"]),elapsed_ms=elapsed))
        with local_api(db) as (client,new):
            restored=client.get(endpoint,headers=new)
            codes["restart_lookup"]=restored.status_code
            require(restored.status_code==200 and restored.json()["state"]==terminal,"Lost persisted result")
            codes["old_key_after_restart"]=client.get("/health",headers=auth).status_code
            require(codes["old_key_after_restart"]==401,"Old token still accepted")
    return records,codes


def timing(values):
    return dict(n=len(values),p50_ms=percentile(values,.50),p95_ms=percentile(values,.95))


def aggregate(rows):
    reference=json.loads((RESULTS/"week2.json").read_text(encoding="utf8"))["comparison"]
    expected={(task,model) for task in QUESTIONS for model in MODELS}
    require(len(rows)==len(expected)*len(POLICIES)*2,"Wrong number of measurements")
    output=[]
    # Check each decision. Two changed decisions could cancel in an aggregate.
    with (RESULTS/"week2_runs.csv").open(encoding="utf8",newline="") as f:
        decisions={(r["task"],r["source"],r["policy"],r["strict"]=="True"):
                   (r["action"],r["result"],int(r["calls"])) for r in csv.DictReader(f)}
    for i,(row,job) in enumerate(zip(rows,schedule(),strict=True)):
        require((row["task"],row["source"],row["policy"],row["strict"])==job
                and (row["action"],row["result"],row["calls"])==decisions[job],
                f"Replay differs from expected order or Week 2 decision at row {i+1}")
        require(row["mode"]=="http_replay" and row["sequence"]==i+1 and type(row["strict"]) is bool
                and row["calls"] in (1,2) and row["result"] in ("abstain","wrong","verified")
                and isfinite(row["elapsed_ms"]) and row["elapsed_ms"]>=0,"Invalid measurement")
    for strict in (True,False):
        for p in POLICIES:
            matched=[r for r in rows if r["strict"]==strict and r["policy"]==p]
            require({(r["task"],r["source"]) for r in matched}==expected and len(matched)==len(expected),
                    "Missing or duplicate trial")
            freq=Counter(r["result"] for r in matched)
            calls=sum(r["calls"] for r in matched)
            released=freq["verified"]+freq["wrong"]
            entry=dict(policy=p,strict=strict,verified=freq["verified"],wrong=freq["wrong"],
                       withheld=freq["abstain"],calls=calls,coverage=released/len(matched),
                       risk=freq["wrong"]/released if released else None,
                       **timing([r["elapsed_ms"] for r in matched]))
            ref=reference[p+("_strict" if strict else "")]["metrics"]
            require(all(entry[k]==ref[k] for k in ("n","verified","wrong","calls"))
                    and entry["withheld"]==ref["abstain"],"Aggregates differ from Week 2")
            output.append(entry)
    return output


def live_data(path):
    rows=[json.loads(s) for s in path.read_text(encoding="utf8").splitlines()]
    trials=set()
    for r in rows:
        key=(r["round"],r["model"],r["residency"])
        require(key not in trials and r["residency"] in ("cold","warm") and r["mode"]=="live"
                and r["digest"]==DIGESTS[r["model"]] and r["options"]==OPTIONS and r["task"]==TASK
                and r["prompt_hash"]==fingerprint(message(TASK)) and isfinite(r["wall_ms"])
                and r["wall_ms"]>0 and r["public_passes"] in range(5),"Unexpected live measurement")
        trials.add(key)
    require(rows and trials=={(i,m,s) for i in range(1,len(rows)//4+1) for m in MODELS for s in ("cold","warm")},
            "Incomplete live profile")
    return [{k:r[k] for k in ("model","residency","round","wall_ms","load_ms","decode_ms","output_tokens","public_passes")}
            for r in rows]


def examples():
    out=[]
    for key,params in [("guided",BASE),("limited",{**BASE,"calls":1}),("blocked",{**BASE,"task":"inventory.second"})]:
        result=run(**params)
        out.append(dict(id=key,spec=params,**{k:result.get(k) for k in ("state","trace","decision","gate","reason")}))
    return out


def digest(path):
    return sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def read_rows(path):
    with path.open(encoding="utf8",newline="") as f:
        rows=list(csv.DictReader(f))
    for r in rows:
        r.update(sequence=int(r["sequence"]),strict={"True":True,"False":False}[r["strict"]],
                 elapsed_ms=float(r["elapsed_ms"]),calls=int(r["calls"]))
    return rows


def compare(before_path, after):
    before=read_rows(before_path)
    aggregate(before)
    require([{k:v for k,v in r.items() if k!="elapsed_ms"} for r in before] ==
            [{k:v for k,v in r.items() if k!="elapsed_ms"} for r in after],
            "Replays differ outside measured time")
    def summary(rows):
        return dict(http=timing([r["elapsed_ms"] for r in rows]),
                    learned=timing([r["elapsed_ms"] for r in rows if r["policy"] in ("rpc","ridge")]))
    return dict(before_sha256=digest(before_path),matched=len(after),before=summary(before),after=summary(after))


def record(folder,live=LIVE,baseline=None):
    folder.mkdir(parents=True,exist_ok=True)
    csv_file=folder/"week4_http.csv"
    report=folder/"week4.json"
    previous=folder/"before_http.csv"
    if report.exists() or csv_file.exists() or previous.exists():
        raise FileExistsError("Choose a fresh output directory")
    if baseline:
        verify(baseline,live)
    samples=live_data(live)
    rows,codes=measure()
    policies=aggregate(rows)
    with csv_file.open("x",encoding="utf8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    files=["routing_records.jsonl","diagnostic_records.jsonl"]
    result=dict(policies=policies,http=timing([r["elapsed_ms"] for r in rows]),health=codes,live=samples,
                examples=examples(),seed=SEED,platform=platform.system(),python=platform.python_version(),
                sqlite=sqlite3.sqlite_version,models=DIGESTS,options=OPTIONS,
                csv_sha256=digest(csv_file),live_sha256=digest(live),
                collection={f:len((ROOT/f).read_text(encoding="utf8").splitlines()) for f in files},
                inputs={f:digest(ROOT/f) for f in files})
    if baseline:
        with previous.open("xb") as dest:
            dest.write((baseline/"week4_http.csv").read_bytes())
        result["comparison"]=compare(previous,rows)
    with report.open("x",encoding="utf8") as out:
        json.dump(result,out,indent=2,allow_nan=False)
        out.write("\n")
    return result


def verify(folder=RESULTS,live=LIVE):
    data=json.loads((folder/"week4.json").read_text(encoding="utf8"))
    path=folder/"week4_http.csv"
    require(data["csv_sha256"]==digest(path) and data["live_sha256"]==digest(live),"Data digest mismatch")
    rows=read_rows(path)
    require(data["health"]==EXPECTED_HEALTH and data["seed"]==SEED
            and data["models"]==DIGESTS and data["options"]==OPTIONS,"Protocol or service checks changed")
    files=["routing_records.jsonl","diagnostic_records.jsonl"]
    require(data["collection"]=={f:len((ROOT/f).read_text(encoding="utf8").splitlines()) for f in files},
            "Unexpected collection size")
    if "inputs" in data or folder==RELEASE:
        require(data.get("inputs")=={f:digest(ROOT/f) for f in files},"Archived inputs changed")
    if "comparison" in data or (folder/"before_http.csv").exists():
        require(data.get("comparison")==compare(folder/"before_http.csv",rows),"Timing comparison mismatch")
    require(data["policies"]==aggregate(rows) and data["live"]==live_data(live)
            and data["http"]==timing([r["elapsed_ms"] for r in rows]) and data["examples"]==examples(),
            "Evidence mismatch")
    return data


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect",action="store_true")
    parser.add_argument("--baseline",type=Path,help="Earlier Week 4 folder to compare by request")
    parser.add_argument("--folder",type=Path,default=RESULTS)
    parser.add_argument("--live-log",type=Path,default=LIVE)
    args=parser.parse_args()
    if args.baseline and not args.collect:
        parser.error("--baseline requires --collect")
    if args.collect:
        record(args.folder,args.live_log,args.baseline)
    data=verify(args.folder,args.live_log)
    print("Week 4 evidence matches.",data["http"],data["health"])
    print("Live model requests",len(data["live"]))
    if "comparison" in data:
        print("Matched replay timing",data["comparison"])
