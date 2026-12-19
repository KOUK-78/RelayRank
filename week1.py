"""Days 3–7. Produce executable evidence for the Week 1 exercises."""
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from practice import replay
from relay_smoke import SCHEMA, allow_select, GOOD
from models import ROOT, DIGESTS

INPUTS = ("pilot.jsonl", "routing_records.jsonl", "diagnostic_records.jsonl")
QUERIES = {
    "row filter": "SELECT DISTINCT id FROM students s LEFT JOIN submissions x ON s.id=x.student_id "
                  "WHERE x.assignment_id<>3 OR x.student_id IS NULL ORDER BY id",
    "NOT IN": "SELECT id FROM students WHERE id NOT IN "
              "(SELECT student_id FROM submissions WHERE assignment_id=3) ORDER BY id",
    "NOT EXISTS": GOOD,
    "invalid": "SELECT missing FROM students"
}
FIXTURES = {
    "basic": [(1,3),(2,4)],
    "empty": [],
    "mixed": [(1,3),(1,4),(2,4)],
    "duplicate": [(1,3),(1,3),(2,4),(2,4)],
    "nullable": [(1,3),(None,3),(2,4)],
    "missing parent": [(9,3),(2,4)],
    "combined": [(1,3),(1,4),(2,4),(2,4),(None,3),(9,3)]
}


def counts():
    report = []
    for filename in INPUTS:
        groups = Counter()
        seen = set()
        for line in (ROOT / filename).read_text(encoding="utf8").splitlines():
            item = json.loads(line)
            key = item["model"], item["prompt_hash"]
            if key in seen or item["digest"] != DIGESTS[item["model"]]:
                raise ValueError(f"Duplicate or mismatched record in {filename}")
            seen.add(key)
            groups[item["model"], item["branch"]] += 1
        report.extend({"file":filename,"model":model,"branch":branch,"count":n}
                      for (model,branch),n in sorted(groups.items()))
    return report


def inspect(rows, sql):
    """Return the candidate and a separate set-based answer for three registered students."""
    students = {1, 2, 3}
    expected = sorted(students - {s for s, assignment in rows if assignment == 3})
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO students VALUES (?,?)", [(s, str(s)) for s in students])
        db.executemany("INSERT INTO submissions VALUES (?,?)", rows)
        db.execute("PRAGMA query_only=ON")
        db.set_authorizer(allow_select)
        db.set_progress_handler(lambda: 1, 30000)
        try:
            cur = db.execute(sql)
            found = cur.fetchmany(10)
            if len(cur.description) != 1 or any(type(t[0]) is not int for t in found):
                raise ValueError
            got = [t[0] for t in found]
        except (sqlite3.Error, ValueError):
            return dict(expected=expected,got=None,verdict="invalid")
    return dict(expected=expected,got=got,verdict="pass" if got==expected else "fail")


def evidence():
    grouped = counts()
    return {"replays": {str(n): list(replay(n)) for n in (1,2)},
            "records":grouped,"total":sum(g["count"] for g in grouped),
            "sql":{case:{name:inspect(rows,sql) for name,sql in QUERIES.items()}
                   for case,rows in FIXTURES.items()}}


if __name__=="__main__":
    print(json.dumps(evidence(),indent=2))
