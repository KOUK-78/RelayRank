"""Separate diagnostic for 43 references. Never change a primary release or score."""
from collections import Counter, defaultdict
from contextlib import closing
import json
import re
import sqlite3
import time

import external_eval as ev
from reference_check import instance
import release_study as s

REPORT = s.ROOT/"results/study_release1"
MAX_ROWS = 2_000_000
MAX_TICKS = 2_000_000
MAX_SECONDS = 600


def expanded(con, sql, keep_order):
    """Same clock, comparison and caps on columns/SQL. Stream beyond draft row ceiling."""
    if not isinstance(sql, str) or not re.match(r"^\s*(?:SELECT|WITH)\b", sql, re.I) or len(sql)>4096:
        return "invalid", 0, None
    sql = re.sub(r"\bCURRENT_TIMESTAMP\b", "'2026-12-23 00:00:00'", sql, flags=re.I)
    sql = re.sub(r"\bCURRENT_DATE\b", "'2026-12-23'", sql, flags=re.I)
    sql = re.sub(r"(?i)([(,]\s*)'now'(?=\s*[,)])", r"\1'2026-12-23 00:00:00'", sql)
    # The only zero-argument clock call in this fixed roster is DATETIME() in bird:1031.
    # Apply the same UTC literal as the locked scorer's DATETIME('now') substitution.
    sql = re.sub(r"(?i)\bDATETIME\s*\(\s*\)", "DATETIME('2026-12-23 00:00:00')", sql)
    if re.search(r"\b(?:date|time|datetime|julianday|unixepoch)\s*\(\s*\)|\bcurrent_time\b",sql,re.I):
        return "clock", 0, None
    ticks = count = 0
    deadline = time.monotonic()+MAX_SECONDS
    def stop():
        nonlocal ticks
        ticks += 1
        return ticks >= MAX_TICKS or time.monotonic() >= deadline
    con.set_progress_handler(stop, 10000)
    try:
        with closing(con.execute(sql)) as cur:
            width = len(cur.description)
            if width > 40:
                return "columns", 0, None
            rows = []
            while batch := cur.fetchmany(256):
                count += len(batch)
                if count > MAX_ROWS or time.monotonic() >= deadline:
                    return "budget", count, None
                if count <= 4096:
                    rows.extend(tuple(round(v,8) if isinstance(v,float) else v for v in row) for row in batch)
            # Every released draft has at most 4096 rows. A longer answer differs by cardinality.
            if count > 4096:
                return "longer_than_any_release", count, None
            signature = width, tuple(rows) if keep_order else frozenset(Counter(rows).items())
            return "ok", count, signature
    except (sqlite3.Error, OverflowError, UnicodeError, ValueError):
        return "execution_error", count, None
    finally:
        con.set_progress_handler(None, 0)


def inspect_limited(split, drafts=None):
    """With no drafts, report reference feasibility alone. Never persist reference values."""
    limited = json.loads((s.RECORD/"scoring.json").read_text())["sources"]
    eligible = {r["task"] for r in split if r["role"]=="evaluate"}
    states, matches = {}, {}
    for src in s.SOURCES:
        s.validate(src, True)
        todo = eligible.intersection(limited[src]["limited"])
        groups = defaultdict(list)
        for task, name, _, _, sql in s.inputs(src):
            if task in todo:
                groups[name].append((task, sql))
        for name, queries in sorted(groups.items()):
            with instance(s.DATA/src/(name+".sqlite")) as db:
                for task, sql in queries:
                    ordered = ev.ordered(sql)
                    if ev.execute(db, sql, ordered) is not None:
                        raise ValueError("Primary preflight drift")
                    status, n, ref = expanded(db, sql, ordered)
                    states[task] = dict(status=status, rows=n)
                    if drafts is not None and task in drafts and status in ("longer_than_any_release","ok"):
                        result = ev.execute(db, drafts[task], ordered)
                        if result is None:
                            raise ValueError("Released draft no longer executable")
                        matches[task] = int(result == ref)
            print(src, name, len(queries), flush=True)
    if len(states)!=43:
        raise ValueError("Incomplete diagnostic")
    return states, matches


def summary(states):
    return dict(kind="Secondary reference-only feasibility check",
                instruction_cap=10000*MAX_TICKS, seconds_per_query=MAX_SECONDS, row_cap=MAX_ROWS,
                datetime_no_args="2026-12-23 00:00:00",
                by_source={src:dict(Counter(v["status"] for k,v in states.items() if k.startswith(src+":")))
                           for src in s.SOURCES},
                largest_rows=max(v["rows"] for v in states.values()))


if __name__=="__main__":
    result = summary(inspect_limited(s.check()["rows"])[0])
    print(result)
    s.write_new(REPORT/"reference_audit_v2.json", json.dumps(result,sort_keys=True,indent=2)+"\n")
