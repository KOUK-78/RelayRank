"""Offline SQL regression and an optional local, sequential Ollama timing probe."""
import argparse
import http.client
import json
import re
import sqlite3
import time
from contextlib import closing

SCHEMA = """
CREATE TABLE students(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE submissions(student_id INTEGER, assignment_id INTEGER NOT NULL);
"""
PROMPT = f"""SQLite schema:
{SCHEMA}
List the ids of students who have never submitted assignment 3, including those
with no submissions. Return only one column, the student id, sorted ascending.
Return a JSON object with a single field 'sql' containing just one SQLite SELECT.
Use no markdown or explanations."""
CASES = [
    ("basic", [(1, 3), (2, 4)], 2, [2]),
    ("mixed assignments", [(1, 3), (2, 4), (1, 4)], 2, [2]),
    ("no submissions", [(1, 3), (2, 4), (1, 4)], 3, [2, 3]),
    ("null and duplicate", [(None, 3), (2, 4), (1, 3), (1, 3)], 3, [2, 3]),
]
BAD = """SELECT DISTINCT s.id FROM students s
JOIN submissions x ON x.student_id=s.id
WHERE x.assignment_id <> 3 ORDER BY s.id"""
GOOD = """SELECT s.id FROM students s WHERE NOT EXISTS
(SELECT 1 FROM submissions x WHERE x.student_id=s.id AND x.assignment_id=3)
ORDER BY s.id"""
MODELS = ("qwen2:7b", "qwen3:8b")


def allow_select(action, table, column, database, source):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ and table in {"students", "submissions"}:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def test_query(sql, cases=CASES):
    """Deliberately narrow SQL subset, tiny synthetic fixtures, no external DB."""
    sql = re.sub(r"^```(?:sql|sqlite)?\s*|\s*```$", "", sql.strip(), flags=re.I).strip()
    if len(sql) > 2048 or not re.match(r"^select\b", sql, re.I):
        return {"error": "Requires a single short SELECT"}
    results = {}
    for name, rows, count, expected in cases:
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO students VALUES(?,?)",
                           [(i, f"student{i}") for i in range(1, count + 1)])
            db.executemany("INSERT INTO submissions VALUES(?,?)", rows)
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 8192)
            db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 12)
            db.setlimit(sqlite3.SQLITE_LIMIT_COMPOUND_SELECT, 4)
            db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 32)
            db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 0)
            db.set_authorizer(allow_select)
            db.set_progress_handler(lambda: 1, 50000)
            try:
                actual = db.execute(sql).fetchmany(10)
            except (sqlite3.Error, ValueError) as err:
                return {"error": str(err)}
            results[name] = actual == [(student,) for student in expected]
    return results


def request(port, path, body=None, timeout=300):
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)) as conn:
        conn.request("GET" if body is None else "POST", path,
                     None if body is None else json.dumps(body),
                     {"Content-Type": "application/json"})
        response = conn.getresponse()
        result = json.loads(response.read())
        if response.status != 200 or result.get("error"):
            raise RuntimeError(result.get("error", f"HTTP {response.status}"))
        return result


def measure(port):
    installed = {m["name"]: m["digest"] for m in request(port, "/api/tags")["models"]}
    missing = set(MODELS) - installed.keys()
    if missing:
        raise RuntimeError(f"Missing local models: {sorted(missing)}")
    print(json.dumps({"runtime": request(port, "/api/version"),
                      "models": {m: installed[m] for m in MODELS}}), flush=True)
    for model in MODELS:
        body = {"model": model, "prompt": PROMPT, "stream": False, "keep_alive": "2m",
                "format": {"type": "object", "properties": {"sql": {"type": "string"}},
                           "required": ["sql"], "additionalProperties": False},
                "options": {"temperature": 0, "seed": 42, "num_ctx": 2048, "num_predict": 160}}
        if model == "qwen3:8b":
            body["think"] = False
        try:
            for iteration in (1, 2):
                start = time.perf_counter()
                result = request(port, "/api/generate", body)
                elapsed = round((time.perf_counter() - start) * 1000, 1)
                try:
                    sql = json.loads(result["response"])["sql"]
                    checks = test_query(sql) if isinstance(sql, str) else {"error": "Bad SQL type"}
                except (ValueError, TypeError, KeyError):
                    sql, checks = None, {"error": "Invalid response envelope"}
                report = {"model": model, "call": iteration, "wall_ms": elapsed,
                          "load_ms": round(result["load_duration"] / 1e6, 1),
                          "decode_ms": round(result["eval_duration"] / 1e6, 1),
                          "output_tokens": result["eval_count"], "sql": sql,
                          "checks": checks}
                print(json.dumps(report), flush=True)
        finally:
            request(port, "/api/generate", {"model": model, "keep_alive": 0, "stream": False})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Run the two local models on a fixed prompt")
    parser.add_argument("--port", type=int, default=11434)
    args = parser.parse_args()
    if args.live:
        try:
            measure(args.port)
        except (OSError, RuntimeError, http.client.HTTPException, KeyError, ValueError) as err:
            raise SystemExit(f"Local test stopped: {err}. Check Ollama, its port and the model tags.")
    else:
        bad, good = test_query(BAD), test_query(GOOD)
        print("Naive query:", bad)
        print("Corrected query:", good)
        if list(bad.values()) != [True, False, False, False] or not all(good.get(k) for k, *_ in CASES):
            raise SystemExit("Regression failed")
        print("PASS: the basic example hid a bug that three edge cases exposed.")


if __name__ == "__main__":
    main()
