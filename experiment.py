"""An offline experiment. No generation, network calls or TabPFN weights."""
from collections import Counter
from math import isfinite

from grade import report
from paired_study import outcome


def net_gain(q, p, extra_seconds=0.0, price=0.0):
    """Expected change in verified-answer probability minus a relative time cost."""
    if not all(isfinite(x) for x in (q, p, extra_seconds, price)):
        raise ValueError("Use finite inputs")
    if not (0 <= q <= 1 and 0 <= p <= 1 and price >= 0):
        raise ValueError("Invalid probability or negative price")
    return q * (2 * p - 1) - price * extra_seconds


def passed(arm):
    return outcome(arm) == 2


def needs_revision(row):
    # At decision time only public checks on the draft are visible.
    return row["draft"]["checks_passed"] < 4


def label(row):
    # Offline label only. A missing alternative gives no comparison.
    if row.get("repair") is None or row.get("switch") is None:
        return None
    r, s = passed(row["repair"]), passed(row["switch"])
    if r == s:
        return "tie"
    return "switch" if s else "repair"


def estimate(training, source):
    # A deliberately simple conditional frequency estimator with Laplace smoothing.
    counts = Counter(label(r) for r in training
                     if r["source"] == source and needs_revision(r))
    decisive = counts["switch"] + counts["repair"]
    observed = decisive + counts["tie"]
    if min(counts["switch"], counts["repair"]) == 0:
        return None
    q = (decisive + 1) / (observed + 2)
    p = (counts["switch"] + 1) / (decisive + 2)
    return q, p


def decide(training, source, extra_seconds=0.0, price=0.0):
    qp = estimate(training, source)
    if qp is None:
        return "repair", True
    gain = net_gain(*qp, extra_seconds, price)
    return ("switch" if gain > 0 else "repair"), False


def evaluate(rows, policy):
    counts = Counter(correct=0, wrong=0, abstain=0, calls=0, fallback=0)
    for row in rows:
        arm = "draft"
        counts["calls"] += 1
        if needs_revision(row) and policy != "draft":
            counts["calls"] += 1
            if policy == "qwen3":
                arm = "repair" if row["source"] == "qwen3:8b" else "switch"
            elif policy == "paired":
                train = [r for r in rows if r["task"] != row["task"]]
                arm, fallback = decide(train, row["source"])
                counts["fallback"] += int(fallback)
            elif policy in ("repair", "switch"):
                arm = policy
            else:
                raise ValueError("Unknown policy")
        # Index the independent result only after picking an action.
        result = outcome(row[arm])
        counts[("wrong", "abstain", "correct")[result]] += 1
    return dict(counts)


if __name__ == "__main__":
    rows = report()
    eligible = [row for row in rows if needs_revision(row)]
    for tag, group in [("All drafts", rows), ("Failed drafts only", eligible)]:
        pairs = Counter(label(row) for row in group)
        print(tag, "| repair", pairs["repair"], "| switch", pairs["switch"],
              "| ties", pairs["tie"], "| missing", pairs[None])
    print("policy       verified  wrong  abstain  calls  fallback")
    for name in ("draft", "repair", "switch", "qwen3", "paired"):
        m = evaluate(rows, name)
        print(f"{name:12} {m['correct']:8} {m['wrong']:6} {m['abstain']:8}"
              f" {m['calls']:6} {m['fallback']:9}")
    print("Recorded pilot. Calls are simulated. Time weight is zero.")
    print("Illustration only | p=0.80 | time difference=10 s | price=0.01/s")
    for q in (0.1, 0.8):
        delta = net_gain(q, 0.8, 10, 0.01)
        print(f"q={q:.2f} | gain={delta:+.2f} |", "switch" if delta > 0 else "repair")
