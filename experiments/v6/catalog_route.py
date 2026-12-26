"""Experimental six-schema route. Only return a verified, timely operation."""
import argparse
import json
import time
from pathlib import Path

from catalog import QUESTIONS
from models import DIGESTS, MODELS, OPTIONS, fingerprint, installed, private_server
from relay_smoke import request
from stress import stress
from verify_sql import PUBLIC, public
from .operations import compile_sql, instruction, options


def eligible(task, sql):
    checks = public(task, sql)
    return (bool(sql) and tuple(c.get("name") for c in checks) == PUBLIC
            and all(c.get("verdict") == "pass" for c in checks)
            and stress(task, sql).get("passed") is True)


def infer(port, model, text, timeout):
    if model not in MODELS or installed(port, min(timeout, 3)).get(model) != DIGESTS[model]:
        raise RuntimeError("Missing pinned model")
    body = dict(model=model, prompt=text, stream=False, keep_alive="10m",
                options={**OPTIONS, "num_predict": 5},
                format={"type":"integer", "enum":list(range(7))})
    if model == MODELS[-1]:
        body["think"] = False
    data = request(port, "/api/generate", body, timeout=timeout)
    try:
        op = json.loads(data["response"])
    except (ValueError, TypeError):
        op = 0
    return (op if data.get("done_reason") != "length" else 0), data["eval_count"]


def route(task, port=None, model=MODELS[0], deadline_ms=2000, benchmark=False):
    if task not in QUESTIONS or not 0 < deadline_ms <= 600000:
        raise ValueError("Invalid task or budget")
    public.cache_clear()
    stress.cache_clear()
    start = time.perf_counter()
    row = dict(task=task, calls=int(port is not None), answer=None, checked=0, tokens=0)
    if port is None:
        candidates = range(1, len(options(task))+1)
    else:
        text = instruction(task)
        row.update(prompt_hash=fingerprint(text), model=model)
        try:
            op, row["tokens"] = infer(port, model, text, 360 if benchmark else deadline_ms/1000)
            candidates = [op]
        except (OSError, RuntimeError, KeyError, ValueError) as exc:
            row["error"] = type(exc).__name__
            candidates = []
    accepted = []
    for op in candidates:
        if not benchmark and (time.perf_counter()-start)*1000 > deadline_ms:
            break
        sql = compile_sql(task, op)
        row["checked"] += 1
        if eligible(task, sql):
            accepted.append(op)
    elapsed = (time.perf_counter()-start)*1000
    row.update(ms=elapsed, passed=len(accepted), operation=None)
    if elapsed <= deadline_ms and len(accepted)==1:
        row.update(operation=accepted[0], answer=compile_sql(task, accepted[0]))
    return row


def prime(port, model):
    start = time.perf_counter()
    _, tokens = infer(port, model, "Warmup. Return digit 0.", 360)
    return dict(startup_ms=(time.perf_counter()-start)*1000, warmup_calls=1, tokens=tokens)


def bench(output, port, model):
    with output.open("x", encoding="utf8") as f, private_server(port):
        def log(row):
            print(json.dumps(row), file=f, flush=True)
        log(dict(model=model, digest=DIGESTS[model], options={**OPTIONS,"num_predict":5},
                 ollama=request(port, "/api/version")["version"], **prime(port, model)))
        for repeat in range(2):
            for task in QUESTIONS:
                for arm in ("model","search"):
                    row = route(task, port if arm=="model" else None, model, benchmark=True)
                    row.pop("answer")
                    log(dict(row, arm=arm, repeat=repeat))
                    print(repeat, task, arm, row["passed"], round(row["ms"]), flush=True)
                    if "error" in row:
                        raise RuntimeError("Incomplete benchmark")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tasks", choices=list(QUESTIONS), nargs="*")
    p.add_argument("--model", choices=MODELS, default=MODELS[0])
    p.add_argument("--port", type=int, default=21989)
    p.add_argument("--benchmark", type=Path)
    p.add_argument("--live", action="store_true")
    p.add_argument("--deadline-ms", type=int, default=2000)
    args = p.parse_args()
    if args.benchmark:
        bench(args.benchmark, args.port, args.model)
    elif not args.tasks:
        p.error("Provide one or more registered tasks")
    elif args.live:
        with private_server(args.port):
            print(json.dumps(prime(args.port, args.model)), flush=True)
            for task in args.tasks:
                result = route(task, args.port, args.model, args.deadline_ms)
                print(json.dumps(result), flush=True)
                if "error" in result:
                    break
    else:
        for task in args.tasks:
            print(json.dumps(route(task, deadline_ms=args.deadline_ms)))
