"""One-call live SQL for registered synthetic ID queries. Private server, no replay."""
import argparse
import json
import re
import time

from catalog import QUESTIONS, SCHEMAS, message
from models import MODELS, generate, private_server
from relay_smoke import request
from stress import stress
from verify_sql import PUBLIC, public


def prefix(task):
    schema = SCHEMAS[task.split(".")[0]]
    table = schema.split()[2].split("(")[0]
    return f"SELECT p.id FROM {table} AS p WHERE ("


def prompt(task):
    return (f"{SCHEMAS[task.split('.')[0]]}\n{QUESTIONS[task]}\n"
            f"Complete this SQLite query: {prefix(task)}<condition>) ORDER BY p.id\n"
            'Return JSON {"sql":"<condition>"} with only the boolean expression for one parent row p. '
            'Example for a parent with children: {"sql":"EXISTS (SELECT 1 FROM child c WHERE c.parent_id=p.id)"}\n'
            'Use actual table names. Correlate subqueries to p.id. Prefer NOT EXISTS to NOT IN with NULLs. '
            'Use independent scalar subqueries for different totals. No comments or semicolon.')


def assemble(task, condition):
    # Closed synthetic vocabulary. The actual security boundary is the restricted SQLite verifier.
    if not isinstance(condition, str) or not condition.strip() or len(condition) > 1800:
        return ""
    if (not re.fullmatch(r"[\w\s().,=<>!+*/%-]+", condition, re.ASCII)
            or any(s in condition for s in ("--", "/*", "*/"))
            or re.match(r"\s*(?:select|where)\b", condition, re.I)):
        return ""
    depth = 0
    for ch in condition:
        depth += (ch == "(") - (ch == ")")
        if not 0 <= depth <= 32:
            return ""
    return "" if depth else prefix(task) + condition + ") ORDER BY p.id"


def preload(port, model, timeout=360):
    start = time.perf_counter()
    request(port, "/api/generate", {"model": model, "stream": False, "keep_alive": "15m"},
            timeout=timeout)
    if not any(m["name"] == model for m in request(port, "/api/ps", timeout=5)["models"]):
        raise RuntimeError("Model did not become resident")
    return round((time.perf_counter()-start)*1000, 3)


def decide(port, model, task, style="predicate", timeout=360, deadline_ms=2000):
    if task not in QUESTIONS or model not in MODELS or style not in ("original", "predicate"):
        raise ValueError("Unknown task, model or prompt style")
    if not (0 < timeout <= 600 and 0 < deadline_ms <= 600000):
        raise ValueError("Invalid budget")
    public.cache_clear()
    stress.cache_clear()
    start = time.perf_counter()
    elapsed = lambda: (time.perf_counter() - start)*1000
    text = prompt(task) if style == "predicate" else message(task)
    result = dict(task=task, model=model, style=style, calls=1, answer=None, reason="error",
                  public_pass=False, strict_pass=False, deadline_ms=deadline_ms)
    try:
        record = generate(port, model, text, timeout)
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        result.update(error=type(exc).__name__, elapsed_ms=elapsed())
        return result, ""
    sql = record["sql"] if style == "original" else assemble(task, record["sql"])
    checks = public(task, sql)
    valid = (tuple(c.get("name") for c in checks) == PUBLIC
             and all(c.get("verdict") == "pass" for c in checks))
    result.update(public_pass=valid, public_ms=elapsed(), tokens=record["output_tokens"],
                  generation_ms=record["wall_ms"], load_ms=record["load_ms"],
                  prompt_hash=record["prompt_hash"])
    strict = valid and stress(task, sql).get("passed") is True
    duration = elapsed()
    reason = ("late" if duration > deadline_ms else "public" if not valid
              else "stress" if not strict else "released")
    result.update(strict_pass=strict, elapsed_ms=duration, reason=reason,
                  answer=sql if reason == "released" else None)
    return result, sql


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tasks", nargs="+", choices=list(QUESTIONS))
    parser.add_argument("--model", choices=MODELS, default=MODELS[-1])
    parser.add_argument("--style", choices=("original","predicate"), default="original")
    parser.add_argument("--port", type=int, default=21987)
    parser.add_argument("--deadline-ms", type=int, default=2000)
    args = parser.parse_args()
    with private_server(args.port):
        # Use an actual decode with the same context and format as the serving call.
        start = time.perf_counter()
        generate(args.port, args.model, 'Return JSON {"sql":"1=1"}.', timeout=360)
        print(json.dumps({"startup_ms": (time.perf_counter()-start)*1000, "warmup_calls": 1}), flush=True)
        for task in args.tasks:
            result, _ = decide(args.port, args.model, task, style=args.style, timeout=args.deadline_ms/1000,
                               deadline_ms=args.deadline_ms)
            print(json.dumps(result), flush=True)
            if "error" in result:
                break
