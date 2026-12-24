"""Blinded public routing and a separately invoked differential SQLite audit."""
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import sqlite3
import sys

from external_inputs import ROOT, CARDS, columns, digest, models, read_lines, write_new
from external_fixtures import rows
from study import choose

PUBLIC = range(4)
AUDIT = range(1001, 1025)
RULES = ("draft", "second", "fallback", "agreement")
SOURCES = ("EXTERNAL_PROTOCOL.md", "external_inputs.py", "external_fixtures.py", "external_eval.py",
           "study.py", "policy.py", "models.py", "results/external/panel.json")
FUNCTIONS = set(("abs avg cast char coalesce count current_date current_timestamp date datetime dense_rank "
                 "first_value floor group_concat ifnull iif instr julianday lag last_value lead length like "
                 "lower ltrim max min nullif rank replace round row_number rtrim strftime substr substring "
                 "sum time total trim unixepoch upper ceil ceiling printf format pow power sqrt").split())


def freeze():
    return {name: sha256((ROOT.parents[1] / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for name in SOURCES}


def check_freeze():
    if json.loads((ROOT/"freeze.json").read_text(encoding="utf8")) != freeze():
        raise ValueError("Protocol or code changed. Use a new study directory.")


def setup(db, seed):
    con = sqlite3.connect(":memory:", cached_statements=0)
    data = rows(db, seed)
    for t, cols in columns(db).items():
        ddl = ", ".join(f'"{k}" {v}' for k, v in cols.items())
        con.execute(f'CREATE TABLE "{t}" ({ddl})')
        con.executemany(f'INSERT INTO "{t}" VALUES(' + ",".join("?" * len(cols)) + ")", data[t])
    con.commit()
    con.execute("PRAGMA trusted_schema=OFF")
    con.execute("PRAGMA temp_store=MEMORY")
    con.execute("PRAGMA query_only=ON")
    if hasattr(con, "setconfig") and hasattr(sqlite3, "SQLITE_DBCONFIG_DQS_DML"):
        # Retain the SQLite dialect of the Spider reference queries.
        con.setconfig(sqlite3.SQLITE_DBCONFIG_DQS_DML, True)
    con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 16384)
    con.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 48)
    con.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 128)
    con.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 8192)

    tables = {name.casefold() for name in data}

    def allowed(code, a, b, *_):
        # For COUNT(*) SQLite may report the spelling used in the query.
        ok = (code == sqlite3.SQLITE_SELECT or code == sqlite3.SQLITE_READ and (a or "").casefold() in tables
              or code == sqlite3.SQLITE_FUNCTION and (b or "").lower() in FUNCTIONS)
        return sqlite3.SQLITE_OK if ok else sqlite3.SQLITE_DENY

    con.set_authorizer(allowed)
    return con


@contextmanager
def fixtures(db, seeds):
    pool = []
    try:
        for seed in seeds:
            pool.append(setup(db, seed))
        yield pool
    finally:
        for con in pool:
            con.close()


def ordered(sql):
    # Ignore ORDER BY inside a window or subquery.
    tokens = re.findall(r"""'(?:''|[^'])*'|"(?:""|[^"])*"|`[^`]*`|\[[^\]]*\]|[()]|\w+""", sql)
    depth = 0
    last = ""
    for word in tokens:
        if word == "(":
            depth += 1
        elif word == ")":
            depth -= 1
        elif depth == 0:
            if last == "ORDER" and word.upper() == "BY":
                return True
            last = word.upper()
    return False


def execute(con, sql, keep_order=False):
    if not isinstance(sql, str) or not re.match(r"^\s*(?:SELECT|WITH)\b", sql, re.I) or len(sql) > 4096:
        return None
    # Fix the clock on time-dependent benchmark expressions. Both arms use this clock.
    sql = re.sub(r"\bCURRENT_TIMESTAMP\b", "'2026-12-23 00:00:00'", sql, flags=re.I)
    sql = re.sub(r"\bCURRENT_DATE\b", "'2026-12-23'", sql, flags=re.I)
    sql = re.sub(r"(?i)([(,]\s*)'now'(?=\s*[,)])", r"\1'2026-12-23 00:00:00'", sql)
    if re.search(r"\b(?:date|time|datetime|julianday|unixepoch)\s*\(\s*\)|\bcurrent_time\b", sql, re.I):
        return None
    ticks = 0

    def stop():
        nonlocal ticks
        ticks += 1
        return ticks >= 4000

    con.set_progress_handler(stop, 1000)
    try:
        with closing(con.execute(sql)) as cur:
            width = len(cur.description)
            if width > 40:
                return None
            raw = cur.fetchmany(4097)
            if len(raw) > 4096:
                return None
            def normalize(row):
                return tuple(round(v, 8) if isinstance(v, float) else v for v in row)
            answers = tuple(map(normalize, raw))
            return width, answers if keep_order else frozenset(Counter(answers).items())
    except (sqlite3.Error, OverflowError, UnicodeError, ValueError):
        return None
    finally:
        con.set_progress_handler(None, 0)


def probe(pool, sql, keep_order=False):
    answers = []
    for con in pool:
        result = execute(con, sql, keep_order)
        if result is None:
            return None
        answers.append(result)
    return tuple(answers)


def group(rows_):
    by_db = defaultdict(list)
    for item in rows_:
        by_db[item["db"]].append(item)
    return by_db.items()


def route(pool, first, second):
    left, right = probe(pool, first), probe(pool, second)
    key = (models.MODELS[0], "passed" if left is not None else "invalid")
    action = choose("qwen3", key, (), calls=2)["action"]
    if action not in {"switch", "draft"}:
        raise ValueError("Unexpected routing action")
    a = 0 if left is not None else None
    b = 1 if right is not None else None
    agree = left is not None and left == right and len(set(left)) > 1
    return {"draft": [a, 1], "second": [b, 1], "fallback": [a, 1] if action == "draft" else [b, 2],
            "agreement": [0 if agree else None, 2]}


def plan():
    return json.loads((ROOT / "panel.json").read_text(encoding="utf8"))


def records(folder):
    data = read_lines(folder / "calls.jsonl")
    panel = plan()
    index = {}
    items = panel["tasks"]
    if len(data) != 2 * len(items):
        raise ValueError("Incomplete local generation")
    for i, row in enumerate(data):
        item = items[i % len(items)]
        model = models.MODELS[i // len(items)]
        if (row["task"], row["prompt_hash"], row["model"], row["digest"]) != (
                item["task"], item["prompt_hash"], model, panel["models"][model]):
            raise ValueError("Unmatched record")
        index.setdefault(row["task"], []).append(row["sql"])
    return index


def seal(folder):
    # No reference SQL is read by this phase.
    check_freeze()
    actual = records(folder)
    decisions = {}
    for name, tasks in group(plan()["tasks"]):
        with fixtures(name, PUBLIC) as pool:
            for item in tasks:
                task = item["task"]
                decisions[task] = route(pool, *actual[task])
    result = dict(choices=decisions, predictions_digest=digest(actual), study=digest(freeze()))
    write_new(folder / "decisions.json", json.dumps(result, indent=2)+"\n")
    return result


def references(folder):
    raw = read_lines(folder / "references.jsonl")
    expected = plan()["tasks"]
    if [(r["task"], models.fingerprint(r["sql"])) for r in raw] != [
            (r["task"], r["ref_hash"]) for r in expected]:
        raise ValueError("Missing or changed reference")
    return {r["task"]: r["sql"] for r in raw}


def ref_check(folder):
    refs = references(folder)
    for db, tasks in group(plan()["tasks"]):
        with fixtures(db, AUDIT) as pool:
            for item in tasks:
                sql = refs[item["task"]]
                if probe(pool, sql, ordered(sql)) is None:
                    raise ValueError("Reference audit failed on " + item["task"])
    print(len(refs), "reference programs completed on", len(AUDIT), "audit draws each")


def summarize(log, key):
    n = len(log)
    counts = Counter(row[key]["outcome"] for row in log)
    m, w, h = (counts[s] for s in ["match", "mismatch", "withheld"])
    if n != m + w + h:
        raise ValueError("Invalid outcome")
    return dict(n=n, matched=m, wrong=w, withheld=h, coverage=(m+w)/n if n else None,
                risk=w/(m+w) if m+w else None, match_yield=m/n if n else None,
                calls=sum(row[key]["calls"] for row in log))


def stats(log):
    return {rule: summarize(log, rule) for rule in RULES}


def report(log):
    summary = {}
    for bench in ("spider", "bird"):
        batch = [r for r in log if r["task"].startswith(bench+":")]
        varied = [r for r in batch if r["varying_reference"]]
        summary[bench] = dict(all=stats(batch), varying=stats(varied),
                              constant=len(batch)-len(varied),
                              domains={db:stats(rows_) for db,rows_ in group(batch)},
                              paired=dict(sorted(Counter(r["draft"]["outcome"]+"->"+r["fallback"]["outcome"]
                                                         for r in batch).items())))
    return summary


def grade(folder):
    check_freeze()
    if not (folder / "decisions.json").is_file():
        raise ValueError("Run the separate seal command before opening references")
    decisions = seal(folder)
    actual, refs = records(folder), references(folder)
    log = []
    for db, tasks in group(plan()["tasks"]):
        with fixtures(db, AUDIT) as pool:
            for item in tasks:
                task = item["task"]
                gold = refs[task]
                sort = ordered(gold)
                expected = probe(pool, gold, sort)
                if expected is None:
                    raise ValueError("Invalid reference " + task)
                row = dict(task=task, db=db, varying_reference=len(set(expected))>1, ordered=sort,
                           drafts=[models.fingerprint(sql) for sql in actual[task]])
                outcomes = {}
                for rule, (idx, cost) in decisions["choices"][task].items():
                    if idx is not None and idx not in outcomes:
                        pred = probe(pool, actual[task][idx], sort)
                        outcomes[idx] = "match" if pred == expected else "mismatch"
                    row[rule] = dict(outcome=outcomes.get(idx, "withheld"), model=idx, calls=cost)
                log.append(row)
    obj = dict(environment={"python":sys.version.split()[0], "sqlite":sqlite3.sqlite_version},
               study=digest(freeze()), decisions=digest(decisions), rows=log, summary=report(log))
    write_new(folder / "report.json", json.dumps(obj, indent=2)+"\n")
    print(json.dumps({k:v["all"] for k,v in obj["summary"].items()}, indent=2))


def verify(obj):
    check_freeze()
    rows_ = obj["rows"]
    if obj["study"] != digest(freeze()) or [(r["task"], r["db"]) for r in rows_] != [
            (r["task"], r["db"]) for r in plan()["tasks"]]:
        raise ValueError("Input drift")
    for r in rows_:
        for rule in RULES:
            cell = r[rule]
            if (cell["model"] is None) != (cell["outcome"] == "withheld"):
                raise ValueError("Invalid release")
        switch = r["draft"]["model"] is None
        expected = {**r["second"], "calls": 2} if switch else r["draft"]
        if (r["draft"]["model"] not in (None, 0) or r["second"]["model"] not in (None, 1)
            or r["draft"]["calls"] != 1 or r["second"]["calls"] != 1 or r["fallback"] != expected
            or r["agreement"]["calls"] != 2 or (r["agreement"]["model"] is not None and (
                r["agreement"] != {**r["draft"], "calls": 2} or r["second"]["model"] is None))):
            raise ValueError("Invalid route evidence")
    if obj["summary"] != report(rows_):
        raise ValueError("Summary drift")
    print("Checked protocol, panel membership, outcomes and charges for", len(rows_), "tasks")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("operation", choices=("validate-refs", "seal", "grade", "check"))
    p.add_argument("folder", type=Path, nargs="?")
    args = p.parse_args()
    if args.operation == "check":
        verify(json.loads((ROOT / "report.json").read_text(encoding="utf-8")))
    elif not args.folder:
        p.error("Supply the private run directory")
    else:
        {"validate-refs": ref_check, "seal": seal, "grade": grade}[args.operation](args.folder)
