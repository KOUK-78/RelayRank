"""Public college tasks. The independent grader is a separate program."""
from dataclasses import dataclass
from time import perf_counter
from relay_smoke import SCHEMA, PROMPT, test_query

QUESTIONS = {
    "college.never_submitted.v1": "List the IDs of students who never submitted assignment 3, including those with no submissions.",
    "college.both.v1": "List the IDs of students who submitted both assignment 3 and assignment 4.",
    "college.only_three.v1": "List the IDs of students who submitted assignment 3 and never submitted assignment 4.",
}

# Use two students for the base case and a third student for the edge cases.
# Expectations are manually specified in the order of QUESTIONS.
FIXTURES = [
    ("basic", [(1, 3), (2, 4)], 2, ([2], [], [1])),
    ("mixed", [(1, 3), (1, 4), (2, 4)], 3, ([2, 3], [1], [])),
    ("nullable", [(None, 3), (1, 3), (1, 3), (2, 4)], 3, ([2, 3], [], [1])),
    ("duplicates", [(1, 3), (1, 3), (1, 4), (2, 3), (None, 4)], 3, ([3], [1], [2])),
]


@dataclass(frozen=True)
class Check:
    check_id: str
    verdict: str
    diagnostic_code: str
    elapsed_ms: float


def prompt(task_id):
    if task_id == "college.never_submitted.v1":
        return PROMPT
    return (f"SQLite schema:\n{SCHEMA}\n{QUESTIONS[task_id]}\n"
            "Return one student id column, unique rows, ascending order. "
            "Return JSON with a single field 'sql' containing one SELECT. "
            "Use only students and submissions, no functions, no markdown.")


def check(task_id, sql, *, extra=False):
    index = list(QUESTIONS).index(task_id)
    fixtures = FIXTURES[1:] if extra else FIXTURES[:1]
    checks = []
    for name, rows, count, expected in fixtures:
        start = perf_counter()
        result = test_query(sql, [(name, rows, count, expected[index])])
        if "error" in result:
            verdict, code = "error", "invalid_or_unsupported"
        elif result[name]:
            verdict, code = "pass", "match"
        else:
            verdict, code = "fail", "row_mismatch"
        checks.append(Check(name, verdict, code, round((perf_counter() - start) * 1000, 3)))
        if verdict == "error":
            break
    return checks


def revision_prompt(task_id, draft, checks):
    # Both interventions receive exactly the same evidence.
    feedback = ", ".join(f"{c.check_id}={c.diagnostic_code}" for c in checks)
    return (prompt(task_id) + "\nReconsider this draft SQL:\n" + draft +
            "\nPublic diagnostics: " + feedback +
            "\nCheck students with multiple assignments, no rows, repeated submissions "
            "and nullable student IDs. Use correlated EXISTS or NOT EXISTS if appropriate. "
            "Return only the JSON object with the revised SELECT.")
