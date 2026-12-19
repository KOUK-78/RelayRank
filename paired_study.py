"""Show exactly how much preference evidence the small paired pilot provides."""
from collections import Counter
from itertools import combinations
from grade import report

ARMS = ("draft", "repair", "switch")


def outcome(arm):
    if arm["checks_passed"] < 4:
        return 1  # abstain
    if arm["variants_passed"] == arm["variants"]:
        return 2  # accepted, correctly answered across this finite family
    return 0      # accepted, but fails the independent checks


def support(rows, a, b):
    counts = Counter()
    for row in rows:
        left, right = outcome(row[a]), outcome(row[b])
        if left > right:
            counts[a] += 1
        elif right > left:
            counts[b] += 1
        else:
            counts["tie"] += 1
    return counts


if __name__ == "__main__":
    rows = report()
    print("Candidate answers passing all public and independent checks")
    for arm in ARMS:
        print(arm, sum(outcome(row[arm]) == 2 for row in rows), "/", len(rows))
    print("Paired comparisons, with quality ties retained")
    for a, b in combinations(ARMS, 2):
        counts = support(rows, a, b)
        print(a, counts[a], b, counts[b], "ties", counts["tie"])
    print("Does each training fold have both winners for repair vs switch?")
    for task in sorted({row["task"] for row in rows}):
        train = [r for r in rows if r["task"] != task]
        counts = support(train, "repair", "switch")
        enough = counts["repair"] > 0 and counts["switch"] > 0
        print("Held out", task, "both classes present:", enough)
