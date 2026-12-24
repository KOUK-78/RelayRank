"""Post-hoc column-order sensitivity. No changes to selection, generation or release."""
from collections import Counter
from itertools import permutations
import json
from pathlib import Path
import argparse

import external_eval as ev


def permute(value, indices, ordered):
    width, rows = value
    def reorder(row):
        return tuple(row[i] for i in indices)
    if ordered:
        return width, tuple(reorder(row) for row in rows)
    return width, frozenset((reorder(row), count) for row, count in rows)


def equivalent(expected, observed, ordered):
    if not observed or any(a[0] != b[0] for a,b in zip(expected, observed, strict=True)):
        return False
    if expected == observed:
        return True
    n = expected[0][0]
    if n > 7:
        raise ValueError("Projection too wide for exhaustive comparison")
    return any(all(permute(b, p, ordered) == a for a,b in zip(expected, observed, strict=True))
               for p in permutations(range(n)))


def analyze(folder):
    primary = json.loads((ev.ROOT / "report.json").read_text(encoding="utf8"))
    ev.verify(primary)
    if ev.digest(ev.seal(folder)) != primary["decisions"]:
        raise ValueError("Different primary decisions")
    refs, pred = ev.references(folder), ev.records(folder)
    flips = {rule:[] for rule in ev.RULES}
    for db, items in ev.group(primary["rows"]):
        with ev.fixtures(db, ev.AUDIT) as pool:
            for item in items:
                task = item["task"]
                order = ev.ordered(refs[task])
                expected = ev.probe(pool, refs[task], order)
                if not expected:
                    raise ValueError(task)
                for rule in ev.RULES:
                    if item[rule]["outcome"] != "mismatch":
                        continue
                    sql = pred[task][item[rule]["model"]]
                    observed = ev.probe(pool, sql, order)
                    if equivalent(expected, observed, order):
                        flips[rule].append(task)
    data = dict(primary=ev.digest(primary), alignment="one permutation per task across all draws",
                additional_matches=flips)
    ev.write_new(folder/"sensitivity.json",json.dumps(data,indent=2)+"\n")
    for key, tasks in flips.items():
        print(key, dict(Counter(t.split(":")[0] for t in tasks)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    analyze(p.parse_args().folder)
