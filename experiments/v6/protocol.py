"""Lock paired, public-only choices before opening a separate file of audit outcomes."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

from experiments.v5.policy import decide
from experiments.v5.stats import sign_flip

METHODS = ("tabpfn", "rule", "logistic", "compact_quota", "v5", "stable_pfn", "agreement")
QUOTA = 6
SIZE = 40
SOURCES = 2
PER_SOURCE = 100
FIELDS = {"task","db","family","source","question_hash","draft_hash","features","witness",
          "tabpfn","logistic","stable","changes","conflicts","calls","generation_ms","probe_ms"}
KEYS = ("family","db","question_hash","task")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, allow_nan=False).encode()).hexdigest()


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def freeze(rows, excluded, *, per_source=PER_SOURCE):
    require(set(excluded) == set(KEYS) and all(isinstance(v, list) and v for v in excluded.values()),
            "Provide prior families, database lineage IDs, question hashes and task IDs")
    blocked = {k:set(v) for k,v in excluded.items()}
    seen = {k:set() for k in ("task", "question_hash")}
    families = defaultdict(list)
    dbs, sources = {}, {}
    for row in rows:
        require(set(row) == FIELDS, "Unexpected field or missing observation")
        require(all(isinstance(row[k], str) and row[k].strip() == row[k] and row[k]
                    for k in (*KEYS, "source", "draft_hash")), "Missing identifier")
        require(not any(row[k] in blocked[k] for k in KEYS), "Historical overlap")
        for k, values in seen.items():
            require(row[k] not in values, "Duplicate "+k)
            values.add(row[k])
        fam = row["family"]
        require(dbs.setdefault(row["db"], fam) == fam, "Database split across families")
        require(sources.setdefault(fam,row["source"]) == row["source"], "Family split across sources")
        require(type(row["calls"]) is int and row["calls"] == 2, "Two calls required")
        require(len(row["features"]) == 62 and all(number(x) for x in row["features"]), "Bad features")
        require(all(number(row[k]) and 0 <= row[k] <= 1 for k in ("tabpfn","logistic")), "Bad score")
        require(all(type(row[k]) is bool for k in ("stable","witness")), "Bad flag")
        require(all(number(row[k]) and row[k]>=0 for k in ("generation_ms","probe_ms")), "Timing")
        require(type(row["changes"]) is int and row["changes"] in range(3)
                and type(row["conflicts"]) is int and row["conflicts"] >= 0, "Bad probe count")
        families[fam].append(row)
    counts = Counter(sources.values())
    require(len(counts) == SOURCES and set(counts.values()) == {per_source}, "Wrong family counts")
    choices = []
    for family, batch in sorted(families.items()):
        require(len(batch) == SIZE, "Need 40 questions per family")
        inputs = [{k:r[k] for k in ("task","db","features","witness","tabpfn","logistic",
                                   "stable","changes","conflicts")} for r in batch]
        selected = decide(inputs)
        for row in batch:
            methods = [m for m in METHODS if selected[row["task"]][m]]
            choices.append(dict(task=row["task"], draft_hash=row["draft_hash"], family=family,
                                source=row["source"], methods=methods))
    return dict(input_hash=digest(rows), excluded_hash=digest(excluded), choices=choices,
                calls=2*len(rows), generation_ms=sum(r["generation_ms"] for r in rows),
                probe_ms=sum(r["probe_ms"] for r in rows))


def rates(n, released, matched, missing):
    return dict(questions=n, calls=n*2, released=released, matched=matched, unknown=missing,
                mismatched=released-matched-missing, withheld=n-released, coverage=released/n,
                match_yield=matched/n, risk=(released-matched)/released if released else None)


def evaluate(lock, expected_digest, grades):
    require(digest(lock) == expected_digest, "Decisions changed")
    choices = lock["choices"]
    eligible = {r["task"]:r["draft_hash"] for r in choices if r["methods"]}
    require(not set(grades)-set(eligible), "Unexpected grade")
    for task, row in grades.items():
        require(set(row)=={"draft_hash","checks"} and row["draft_hash"] == eligible[task], "Wrong draft")
        require(isinstance(row["checks"],list) and len(row["checks"]) == 3
                and all(x is None or type(x) is bool for x in row["checks"]), "Expected three grades")
    def grade(r):
        checks = grades.get(r["task"], {}).get("checks", [None]*3)
        return "no" if False in checks else "unknown" if None in checks else "yes"
    def summary(rows):
        result = {}
        for m in METHODS:
            counts = Counter(grade(r) for r in rows if m in r["methods"])
            result[m] = rates(len(rows), sum(counts.values()), counts["yes"], counts["unknown"])
        return result
    overall = summary(choices)
    grouped, by_source = defaultdict(list), defaultdict(list)
    for r in choices:
        grouped[r["family"]].append(r)
        by_source[r["source"]].append(r)
    families = {f:summary(rows) for f,rows in grouped.items()}
    deltas = [x["tabpfn"]["matched"]-x["rule"]["matched"] for x in families.values()]
    p = sign_flip(deltas)
    rng = np.random.default_rng(42)
    # All families contain 40 questions. Resample whole families within source.
    samples = np.zeros(10000)
    for rows in by_source.values():
        ids = sorted({r["family"] for r in rows})
        values = [families[f]["tabpfn"]["matched"]-families[f]["rule"]["matched"] for f in ids]
        samples += rng.choice(values, (10000, len(ids))).sum(axis=1)
    a, b = overall["tabpfn"], overall["rule"]
    overlap = sum({"tabpfn","rule"} <= set(r["methods"]) for r in choices)
    missing_primary = sum(None in grades.get(r["task"], {}).get("checks", [None])
                          for r in choices if {"tabpfn","rule"}.intersection(r["methods"]))
    criteria = dict(full_panel=len(families) == SOURCES*PER_SOURCE,
                    full_quota=a["released"] == b["released"] == QUOTA*len(families),
                    significant_positive=sum(deltas) > 0 and p <= .05,
                    complete_grading=missing_primary == 0,
                    risk_ok=a["risk"] is not None and a["risk"] <= .10)
    return dict(overall=overall, families=families, sources={k:summary(v) for k,v in by_source.items()},
                incomplete_primary_questions=missing_primary,
                physical_calls=lock["calls"], generation_ms=lock["generation_ms"], probe_ms=lock["probe_ms"],
                shared=overlap, nonzero_families=sum(d!=0 for d in deltas), raw_p=p,
                yield_gap=sum(deltas)/len(choices), interval=np.percentile(samples/len(choices),[2.5,97.5]).tolist(),
                criteria=criteria, primary_success=all(criteria.values()))


def read(path):
    return json.loads(Path(path).read_text(encoding="utf8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    lock = sub.add_parser("freeze")
    for field in ("observations", "excluded", "output"):
        lock.add_argument(field, type=Path)
    score = sub.add_parser("score")
    score.add_argument("lock", type=Path)
    score.add_argument("digest")
    score.add_argument("grades", type=Path)
    args = parser.parse_args()
    if args.command == "freeze":
        data = freeze(read(args.observations), read(args.excluded))
        with args.output.open("x", encoding="utf8") as f:
            json.dump(data, f, sort_keys=True)
        print(digest(data))
    else:
        print(json.dumps(evaluate(read(args.lock), args.digest, read(args.grades)), indent=2))
