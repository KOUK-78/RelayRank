"""Time sequential one-call SQL drafts on synthetic tasks using local pinned models."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import platform
import time

from catalog import QUESTIONS, message
from models import DIGESTS, MODELS, OPTIONS, generate, private_server
from relay_smoke import request
from verify_sql import AUDITS, audit, public


def summarize(rows):
    completed = [r for r in rows if "error" not in r]
    times = sorted(r["ms"] for r in completed)
    released = [r for r in completed if r["release"]]
    failed = sum(not r["verified"] for r in released)
    return {
        "attempts": len(rows), "completed": len(times),
        "failures": dict(Counter(r["error"] for r in rows if "error" in r)),
        "under_2s": sum(t <= 2000 for t in times),
        "released": len(released), "audit_failures": failed,
        "withheld": len(rows) - len(released),
        "verified": len(released) - failed,
        "risk": failed / len(released) if released else None,
        "coverage": len(released) / len(rows) if rows else None,
        **{f"p{q}_ms": times[math.ceil(len(times)*q/100)-1] if times else None
           for q in (50, 95, 99)},
    }


def attempt(port, model, task, timeout):
    # Clear fixture caches so repeated inputs pay for the public checks every time.
    public.cache_clear()
    audit.cache_clear()
    start = time.perf_counter()
    try:
        sql = generate(port, model, message(task), timeout)["sql"]
    except (OSError, RuntimeError, KeyError, ValueError) as exc:
        return {"error": type(exc).__name__}
    checks = public(task, sql)
    release = bool(checks) and all(c["verdict"] == "pass" for c in checks)
    elapsed = (time.perf_counter() - start) * 1000
    # Offline grading can only observe the frozen decision.
    verified = release and audit(task, sql) == AUDITS
    return {"release": release, "verified": verified, "ms": round(elapsed, 3)}


def collect(port, rounds, timeout):
    if rounds < 1 or timeout < 1:
        raise ValueError("Rounds and timeout must be positive")
    result = {"rounds": rounds, "tasks": len(QUESTIONS), "timeout_s": timeout,
              "options": OPTIONS, "platform": platform.system(),
              "python": platform.python_version(), "models": {}}
    rows = []
    with private_server(port):
        result["ollama"] = request(port, "/api/version", timeout=5)["version"]
        for model in MODELS:
            block = []
            for i in range(rounds):
                for task in QUESTIONS:
                    row = attempt(port, model, task, timeout)
                    block.append(row)
                    print(model, len(block), row.get("error", row.get("ms")), flush=True)
                    if "error" in row:
                        # A timed-out generation might still be draining. Never retry it.
                        break
                if "error" in block[-1]:
                    break
            rows.extend(block)
            result["models"][model] = {"digest": DIGESTS[model], "all": summarize(block),
                                       "first_ms": block[0].get("ms"),
                                       "after_first": summarize(block[1:])}
            if "error" in block[-1]:
                break
    result["all"] = summarize(rows)
    result["complete"] = result["all"]["completed"] == rounds * len(QUESTIONS) * len(MODELS)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--port", type=int, default=21984)
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf8", newline="\n") as out:
        report = collect(args.port, args.rounds, args.timeout)
        json.dump(report, out, indent=2)
        out.write("\n")
    print(report["all"])
    raise SystemExit(0 if report["complete"] else 1)
