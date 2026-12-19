"""Independent finite-domain audit. Keep these outcomes out of routing features."""
from contextlib import closing
from functools import lru_cache
from itertools import product
import json
import sqlite3
import sys
from pathlib import Path

from models import RECORDS, MODELS, fingerprint
from relay_smoke import SCHEMA, allow_select
from tasks import QUESTIONS, FIXTURES, check, revision_prompt, prompt


def databases():
    possible = list(product((1, 2, 3, None), (3, 4)))
    visible = {frozenset(rows) for _, rows, count, _ in FIXTURES if count == 3}
    for mask in product((False, True), repeat=len(possible)):
        rows = [pair for pair, keep in zip(possible, mask) if keep]
        if frozenset(rows) not in visible:
            yield rows


def oracle(task, rows):
    third = {s for s, a in rows if a == 3}
    fourth = {s for s, a in rows if a == 4}
    answers = {
        "college.never_submitted.v1": {1, 2, 3} - third,
        "college.both.v1": third & fourth,
        "college.only_three.v1": third - fourth,
    }
    return [(s,) for s in sorted(answers[task] & {1, 2, 3})]


@lru_cache(maxsize=256)
def grade(task, sql):
    passed = 0
    total = 0
    if not sql or len(sql)>2048 or not sql.lstrip().lower().startswith("select"):
        return 0, sum(1 for _ in databases())
    for rows in databases():
        total += 1
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO students VALUES (?,?)",
                           [(1, "student1"), (2, "student2"), (3, "student3")])
            db.executemany("INSERT INTO submissions VALUES (?,?)", rows)
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 8192)
            db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 12)
            db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 32)
            db.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 0)
            db.set_authorizer(allow_select)
            db.set_progress_handler(lambda: 1, 50000)
            try:
                actual = db.execute(sql).fetchmany(10)
            except (sqlite3.Error, ValueError):
                continue
            passed += actual == oracle(task, rows)
    return passed, total


def report(path=RECORDS):
    records = [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()]
    index = {(r["model"], r["prompt_hash"]): r for r in records}
    output = []
    for task in QUESTIONS:
        for source in MODELS:
            text = prompt(task)
            draft = index[source, fingerprint(text)]["sql"]
            revise = revision_prompt(task, draft, check(task, draft))
            row = {"task": task, "source": source}
            for name, model, content in [
                ("draft", source, text), ("repair", source, revise),
                ("switch", next(m for m in MODELS if m != source), revise)
            ]:
                record = index[model, fingerprint(content)]
                sql = record["sql"]
                checks = check(task, sql) + check(task, sql, extra=True)
                count, total = grade(task, sql)
                row[name] = {"checks_passed": sum(c.verdict == "pass" for c in checks),
                             "variants_passed": count, "variants": total}
            output.append(row)
    return output


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1]) if len(sys.argv) > 1 else RECORDS), indent=2))
