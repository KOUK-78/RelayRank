"""Run one local routing episode, or start the authenticated HTTP interface."""
import argparse
from contextlib import nullcontext
import os
import secrets
from uuid import uuid4

from engine import Engine
from models import MODELS, ROOT, private_server
from tasks import QUESTIONS
from store import PROFILES, Store


def run_demo(engine, args):
    store = engine.store
    body = {"task_id":args.task, "policy_id":args.policy,
            "budget_ms":args.budget_ms, "max_calls":args.calls}
    row, _ = store.submit(body, uuid4().hex)
    rid = row["run_id"]
    print("RelayRank |",engine.mode,"|",args.policy)
    print(QUESTIONS[args.task])
    result = engine.execute(rid)
    trace = store.trace(rid)
    for step in trace["decisions"]:
        print(f"  {step['step']+1}. {step['action']} - {step['reason']}")
        if step["scores"]:
            print("     Synthetic votes:",{k:round(v,3) for k,v in step["scores"].items()})
    for attempt in trace["attempts"]:
        print(f"  {attempt['model_id']} | {engine.mode} generation: {attempt['wall_ms']} ms")
        for test in attempt["checks"]:
            print(f"    {test['check_id']}: {test['verdict']}")
    print(result["state"].upper(), "|", result["reason"])
    if result["answer"]:
        print(result["answer"])
    print("Run ID:",rid)
    if result["state"] == "failed":
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Start isolated Ollama on localhost for real calls")
    parser.add_argument("--serve", action="store_true", help="Serve the API on 127.0.0.1:8765")
    parser.add_argument("--model", choices=MODELS, default=MODELS[0])
    parser.add_argument("--task", choices=QUESTIONS, default=next(iter(QUESTIONS)))
    parser.add_argument("--policy", choices=PROFILES, default="local.adaptive.v1")
    parser.add_argument("--calls", type=int, choices=[1,2], default=2)
    parser.add_argument("--budget-ms", type=int, default=300000)
    parser.add_argument("--port", type=int, default=21571, help="Private Ollama port")
    args = parser.parse_args()
    if not 100 <= args.budget_ms <= 300000:
        parser.error("budget-ms must be between 100 and 300000")
    server = private_server(args.port) if args.live else nullcontext()
    with server:
        if args.serve:
            import uvicorn
            from api import build
            suffix = "live" if args.live else "replay"
            db_path = ROOT / f"runs_{suffix}_{args.model.split(':')[0]}.db"
            store = Store(db_path)
            token = os.getenv("RELAY_TOKEN") or secrets.token_urlsafe(24)
            if not os.getenv("RELAY_TOKEN"):
                print("Temporary local bearer token:", token, flush=True)
            engine = Engine(store, args.port if args.live else None, args.model)
            print("Local service mode:", engine.mode, flush=True)
            try:
                uvicorn.run(build(engine,token),host="127.0.0.1",port=8765,access_log=False)
            finally:
                store.db.close()
        else:
            store = Store()
            try:
                run_demo(Engine(store, args.port if args.live else None, args.model),args)
            finally:
                store.db.close()


if __name__ == "__main__":
    main()
