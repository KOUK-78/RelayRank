"""Replay two recorded SELECT statements on a bounded family of synthetic databases."""
from collections import Counter
from contextlib import closing
from itertools import product
from pathlib import Path
import json
import sqlite3

from relay_smoke import GOOD, SCHEMA, allow_select


def read_queries():
    path = Path(__file__).with_name("smoke_results.jsonl")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    answers = {}
    for row in rows[1:]:
        if row["call"] == 1:
            answers[row["model"]] = row["sql"]
    return answers["qwen2:7b"], answers["qwen3:8b"]


def evaluate(rows, queries):
    ids = [1, 2, 3]
    submitted = {s for s, assignment in rows if assignment == 3}
    expected = [(s,) for s in ids if s not in submitted]
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO students VALUES (?, ?)", [(s, f"student{s}") for s in ids])
        db.executemany("INSERT INTO submissions VALUES (?, ?)", rows)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 8192)
        db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 2048)
        db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 32)
        db.set_authorizer(allow_select)
        db.set_progress_handler(lambda: 1, 50000)
        return tuple(db.execute(q).fetchmany(10) == expected for q in queries)


def replay():
    queries = (*read_queries(), GOOD)
    counts = Counter()
    outcomes = Counter()
    possible = list(product((1, 2, 3, None), (3, 4)))
    for flags in product((False, True), repeat=len(possible)):
        rows = [row for row, flag in zip(possible, flags) if flag]
        second, third, reference = evaluate(rows, queries)
        counts["databases"] += 1
        counts["qwen2_pass"] += second
        counts["qwen3_pass"] += third
        counts["reference_pass"] += reference
        if second and third:
            outcomes["both_pass"] += 1
        elif second:
            outcomes["only_qwen2_passes"] += 1
        elif third:
            outcomes["only_qwen3_passes"] += 1
        else:
            outcomes["neither_passes"] += 1
    return dict(counts | outcomes)


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
