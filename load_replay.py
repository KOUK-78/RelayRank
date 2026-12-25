"""Exercise the authenticated, strict replay endpoint on an isolated loopback server."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import math
from pathlib import Path
import platform
from tempfile import TemporaryDirectory
from threading import Barrier
from time import perf_counter

import httpx

from api import REPLAY_LIMIT
from deploy import release
from models import ROOT


def classify(status, data, expected):
    if status == 429:
        return "busy" if data.get("answer") is None and not data.get("trace") else "invalid"
    if status != 200:
        return "http_error"
    trace = data.get("trace")
    if (not trace or trace != expected["trace"] or len(trace) > expected["spec"]["calls"]
            or data.get("state") != expected["state"] or data.get("gate") != expected["gate"]
            or data.get("decision", {}).get("action") != expected["decision"]["action"]):
        return "invalid"
    if expected["state"] == "public_pass":
        if (data.get("gate", {}).get("passed") is not True
                or data.get("answer") != trace[-1]["candidate"]):
            return "invalid"
        return "released"
    return "withheld" if data.get("answer") is None else "invalid"


def summary(rows, seconds):
    counts = Counter(state for state, _ in rows)
    ok = counts["released"] + counts["withheld"]
    def quantiles(values):
        ordered = sorted(values)
        return {f"p{p}": round(ordered[math.ceil(p*len(ordered)/100)-1], 3)
                for p in (50, 95, 99)} if ordered else None
    return dict(requests=len(rows), counts=dict(sorted(counts.items())),
                completed=ok, completed_per_s=round(ok/seconds, 2), seconds=round(seconds, 5),
                completed_ms=quantiles(t for state,t in rows if state in ("released","withheld")),
                all_ms=quantiles(t for _,t in rows),
                passed=ok > 0 and ok + counts["busy"] == len(rows))


def request(client, case):
    start = perf_counter()
    try:
        reply = client.post("/v2/replay", json=case["spec"])
        state = classify(reply.status_code, reply.json(), case)
    except httpx.TimeoutException:
        state = "timeout"
    except httpx.HTTPError:
        state = "transport_error"
    except (ValueError, TypeError, KeyError, AttributeError):
        state = "invalid"
    return state, (perf_counter()-start)*1000


def measure(api, token, cases, workers, n):
    if not 1 <= workers <= min(32, n) or n % len(cases):
        raise ValueError("Use 1–32 clients, at least one request each and complete case cycles")
    gate = Barrier(workers+1, timeout=30)
    def client_loop(i, client):
        gate.wait()
        return [request(client, cases[k % len(cases)]) for k in range(i, n, workers)]

    with ExitStack() as ctx:
        clients = [ctx.enter_context(httpx.Client(base_url=api, trust_env=False, timeout=10,
                    headers={"Authorization":"Bearer "+token})) for _ in range(workers)]
        for i in range(max(workers, len(cases))):
            if request(clients[i % workers], cases[i % len(cases)])[0] not in ("released","withheld"):
                raise RuntimeError("Sequential warm-up failed")
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(client_loop, i, c) for i,c in enumerate(clients)]
            start = perf_counter()
            gate.wait()
            rows = [row for job in futures for row in job.result()]
            seconds = perf_counter()-start
    return dict(clients=workers, **summary(rows, seconds))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clients", type=int, nargs="+", default=[1,4,8])
    parser.add_argument("--cycles", type=int, default=80)
    args = parser.parse_args()
    cases = json.loads((ROOT/"results/release/week4.json").read_text(encoding="utf-8"))["examples"]
    with TemporaryDirectory() as temp, release(Path(temp), 0, 0) as (_,api,token,_):
        runs = [measure(api,token,cases,c,len(cases)*args.cycles) for c in args.clients]
    print(json.dumps(dict(mode="recorded replay", limit=REPLAY_LIMIT, python=platform.python_version(),
                         os=platform.system(), cases=[r["id"] for r in cases], runs=runs), indent=2))
    return 0 if all(row["passed"] for row in runs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
