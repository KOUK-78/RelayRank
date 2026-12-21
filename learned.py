"""Ranking policies trained exclusively on out-of-family draft failures."""
from functools import lru_cache
from itertools import combinations

from catalog import QUESTIONS, SCHEMAS, load_rows, message
from diagnostics import EXAMPLES, TARGET, build
from models import MODELS, fingerprint
from rank import train_linear
from study import grade
from verify_sql import public

METHODS = ("rpc", "ridge")
ARMS = ("repair", "switch", "diagnostic")
FEATURES = ("starts_with_qwen3", "invalid_result", "failed_checks", "table_count")


def features(task, source, checks):
    """No revision, audit, later time or target labels can enter this vector."""
    if len(checks) != 4 or source not in MODELS:
        raise ValueError("Expected a registered model and four public checks")
    return [
        int(source == TARGET),
        int(any(c["verdict"] == "invalid" for c in checks)),
        sum(c["verdict"] != "pass" for c in checks),
        SCHEMAS[task.split(".")[0]].count("CREATE TABLE"),
    ]


@lru_cache(maxsize=6)
def training_rows(held_out):
    """Create matched labels only after excluding the requested family."""
    if held_out not in SCHEMAS:
        raise ValueError("Unknown family")
    records = load_rows()
    guided = load_rows(EXAMPLES)
    rows = []
    for task in QUESTIONS:
        if task.split(".")[0] == held_out:
            continue
        for source in MODELS:
            draft = records[source, fingerprint(message(task))]["sql"]
            checks = public(task, draft)
            x = features(task, source, checks)
            if x[2] == 0:
                continue
            key = fingerprint(message(task, draft))
            other = next(model for model in MODELS if model != source)
            candidates = {
                "repair": records.get((source, key)),
                "switch": records.get((other, key)),
                "diagnostic": guided.get((TARGET, fingerprint(build(task, draft)))),
            }
            labels = {}
            for arm, row in candidates.items():
                if row is None:
                    continue
                if row["task"] != task or row["source_model"] != source or row["branch"] != arm:
                    raise ValueError("Archived action does not match its source")
                labels[arm] = grade(task, row)["result"]
            rows.append(dict(id=task+"|"+source, x=x, labels=labels))
    return tuple(rows)


@lru_cache(maxsize=128)
def _fitted(scope, xs, ys, binary):
    """Cache immutable training fits only. A query never enters the cache key or fit."""
    return train_linear(xs, ys, binary=binary)


def scores_for(rows, query, method, harm=2.0, *, held_out=None):
    """RPC uses fractional wins. Ridge fits utility independently for each action."""
    if method not in METHODS or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Unknown method or repeated context")
    rewards = {"verified": 1.0, "abstain": 0.0, "wrong": -harm}
    scores = dict.fromkeys(ARMS, 0.0)
    evidence = []
    def predict(arms, xs, ys):
        # Exact training values invalidate the fit on a changed feature or target.
        scope = (held_out, FEATURES, arms, harm)
        model = _fitted(scope, tuple(map(tuple, xs)), tuple(ys), method == "rpc")
        return model.predict(query)
    if method == "rpc":
        for a, b in combinations(ARMS, 2):
            xs, ys = [], []
            for row in rows:
                labels = row["labels"]
                if labels.get(a) is None or labels.get(b) is None:
                    continue
                xs.append(row["x"])
                diff = rewards[labels[a]] - rewards[labels[b]]
                ys.append(1.0 if diff > 0 else 0.0 if diff < 0 else 0.5)
            if not ys:
                p, source = 0.5, "unobserved"
            elif len(set(ys)) == 1:
                p, source = ys[0], "constant"
            else:
                p, source = predict((a,b), xs, ys), "logistic"
            scores[a] += p
            scores[b] += 1-p
            evidence.append(dict(a=a, b=b, n=len(ys), missing=len(rows)-len(ys),
                                 wins=ys.count(1), ties=ys.count(.5), losses=ys.count(0),
                                 estimate=p, source=source))
    else:
        for arm in ARMS:
            usable = [r for r in rows if r["labels"].get(arm) is not None]
            xs = [r["x"] for r in usable]
            ys = [rewards[r["labels"][arm]] for r in usable]
            # An unsupported label is excluded from the candidate set below.
            scores[arm] = predict((arm,), xs, ys) if xs else None
            evidence.append(dict(arm=arm, n=len(ys), missing=len(rows)-len(ys),
                                 estimate=scores[arm], source="ridge" if xs else "unobserved"))
    return scores, evidence


def select(task, source, checks, method, harm, price, seconds, left):
    """Choose a feasible revision. RPC estimates relative, not absolute, preferences."""
    x = features(task, source, checks)
    family = task.split(".")[0]
    rows = training_rows(family)
    scores, evidence = scores_for(rows, x, method, harm, held_out=family)
    feasible = []
    for arm in ARMS:
        supported = any(r["labels"].get(arm) is not None for r in rows)
        if method == "rpc":
            supported = any(arm in (p["a"],p["b"]) and p["n"] for p in evidence)
        switch = arm == "switch" or (arm == "diagnostic" and source != TARGET)
        elapsed = seconds[int(switch)]
        if supported and elapsed <= left:
            feasible.append(arm)
            if method == "ridge":
                scores[arm] -= price * elapsed
    order = sorted(feasible, key=lambda arm: -round(scores[arm],12))
    chosen = order[0] if order else "abstain"
    if method == "ridge" and order and scores[chosen] <= 0:
        chosen = "abstain"
    action = ("repair" if source == TARGET else "switch") if chosen=="diagnostic" else chosen
    return dict(action=action, selected=chosen, ranking=order, features=dict(zip(FEATURES,x)),
                support=len(rows), scores=scores, comparisons=evidence,
                reason=("Pairwise votes" if method=="rpc" else "Predicted utility") + " / " + chosen)
