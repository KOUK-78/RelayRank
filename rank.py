"""Ranking by pairwise comparison (RPC). Offline example, no LLM calls."""
import argparse
from itertools import combinations
import json
import math
from pathlib import Path


def logistic(xs, ys, query):
    """Small L2-regularized logistic baseline, standardized on observed rows only."""
    means = [sum(col) / len(xs) for col in zip(*xs)]
    scales = [math.sqrt(sum((v - mean)**2 for v in col) / len(xs)) or 1
              for col, mean in zip(zip(*xs), means)]

    def features(x):
        return [1.0] + [(v - mu) / s for v, mu, s in zip(x, means, scales)]

    data = [features(row) for row in xs]
    weights = [0.0] * (1 + len(query))

    def predict(row):
        value = sum(w * x for w, x in zip(weights, row))
        return 1 / (1 + math.exp(-max(-50, min(50, value))))

    for _ in range(300):
        errors = [predict(row) - y for row, y in zip(data, ys)]
        for j, column in enumerate(zip(*data)):
            grad = sum(e * x for e, x in zip(errors, column)) / len(data)
            penalty = 0.02 * weights[j] if j else 0.0
            weights[j] -= (grad + penalty) / len(weights)
    return predict(features(query))


def tabpfn(xs, ys, query):
    """Optional non-commercial experiment. Requires separate package and model access."""
    import numpy as np
    from tabpfn import TabPFNClassifier
    from tabpfn.constants import ModelVersion
    model = TabPFNClassifier.create_default_for_version(ModelVersion.V3_5)
    model.fit(np.asarray(xs, dtype=float), np.asarray(ys, dtype=int))
    prob = model.predict_proba(np.asarray([query], dtype=float))
    return float(prob[0, list(model.classes_).index(1)])


def rank(arms, rows, query, predict=logistic):
    """Each row has predecision x and a strict best-first order of observed arms."""
    if len(arms) < 2 or len(set(arms)) != len(arms) or not query:
        raise ValueError("Provide distinct arms and a nonempty query")
    if len(rows) != len({r["id"] for r in rows}):
        raise ValueError("Duplicate training context id")
    for row in rows:
        order = row["order"]
        if len(set(order)) != len(order) or not set(order) <= set(arms):
            raise ValueError("Unknown or duplicate arm")
    for x in [query] + [r["x"] for r in rows]:
        if len(x) != len(query) or not all(math.isfinite(v) for v in x):
            raise ValueError("Expected matching finite numeric features")
    votes = dict.fromkeys(arms, 0.0)
    diagnostics = []
    for a, b in combinations(arms, 2):
        xs, ys = [], []
        for row in rows:
            order = row["order"]
            if a in order and b in order:
                xs.append(row["x"])
                ys.append(int(order.index(a) < order.index(b)))
        if not ys:
            p = 0.5
            source = "no pair"
        elif len(set(ys)) == 1:
            p = float(ys[0])
            source = "constant"
        else:
            p = predict(xs, ys, query)
            source = predict.__name__
        if not 0 <= p <= 1:
            raise ValueError("Invalid pair probability")
        diagnostics.append({"a": a, "b": b, "rows": len(xs), "p_a_beats_b": p, "source": source})
        votes[a] += p
        votes[b] += 1 - p
    return {"order": sorted(arms, key=lambda arm: -votes[arm]), "votes": votes,
            "comparisons": diagnostics}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, default=Path(__file__).with_name("example.json"))
    parser.add_argument("--backend", choices=["logistic", "tabpfn"], default="logistic")
    args = parser.parse_args()
    data = json.loads(args.file.read_text(encoding="utf-8"))
    backend = tabpfn if args.backend == "tabpfn" else logistic
    print(json.dumps(rank(data["arms"], data["rows"], data["query"], backend), indent=2))
