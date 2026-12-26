"""Read-only check of the existing two reviewer packets. Never prints identifiers."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path


def check(folder):
    ballots = []
    for name in ("reader1", "reader2"):
        with (folder/name/"judgments.csv").open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        by_id = {r["case"]: r for r in rows}
        if len(rows) != len(by_id) or len(rows)!=208:
            raise ValueError("Expect 208 unique cases per reader")
        ballots.append(by_id)
    if set(ballots[0]) != set(ballots[1]):
        raise ValueError("Case IDs differ")
    def complete(row):
        return (all(row.get(k) in ("yes", "no", "uncertain") for k in
                    ("A_valid","B_valid","uncertain_intent")) and bool((row.get("rationale") or "").strip()))
    filled = [sum(map(complete,b.values())) for b in ballots]
    result = dict(required_per_reader=208, completed=filled, ready=min(filled)==208)
    if not result["ready"]:
        return result
    # Coordinator use only after both independent forms have been completed.
    key = json.loads((folder/"coordinator_only.json").read_text(encoding="utf8"))
    if key.keys() != ballots[0].keys():
        raise ValueError("Key does not match cases")
    matrix = Counter()
    unresolved = 0
    for case, info in key.items():
        pair = []
        for i, form in enumerate(ballots,1):
            ref = info["reader"+str(i)]
            if ref not in ("A","B"):
                raise ValueError("Invalid assignment")
            draft = "B" if ref=="A" else "A"
            r = form[case]
            pair.append((r[draft+"_valid"],r[ref+"_valid"],r["uncertain_intent"]))
        a,b = pair
        matrix[a[0]+"/"+b[0]] += 1
        unresolved += a!=b or a[2]!="no" or "uncertain" in a
    return dict(result, draft_votes=dict(matrix), needs_adjudication=unresolved)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    print(json.dumps(check(p.parse_args().folder),indent=2))
