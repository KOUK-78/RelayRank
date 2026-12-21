"""Ranking by pairwise comparison (RPC). Offline example, no LLM calls."""
import argparse
from itertools import combinations
import json
import math
from pathlib import Path
from typing import NamedTuple


def _scale(row, means, scales):
    if len(row) != len(means) or not all(math.isfinite(v) for v in row):
        raise ValueError("Expected a matching finite feature vector")
    return [1.0] + [(v - mu) / s for v, mu, s in zip(row, means, scales)]


def _training_data(xs, ys):
    """Fit scaling only on observed training rows. Leave the bias column unscaled."""
    if not xs or not xs[0] or len(xs)!=len(ys) or any(
        len(row)!=len(xs[0]) or any(not math.isfinite(v) for v in row)
        for row in xs
    ) or any(not math.isfinite(y) for y in ys):
        raise ValueError("Require equally sized, finite training rows and targets")
    means = [sum(col) / len(xs) for col in zip(*xs)]
    scales = [math.sqrt(sum((v - mean)**2 for v in col) / len(xs)) or 1
              for col, mean in zip(zip(*xs), means)]

    return [_scale(row, means, scales) for row in xs], means, scales


def standardize(xs, ys, query):
    data, means, scales = _training_data(xs, ys)
    return data, _scale(query, means, scales), means, scales


def _predict(weights, row, binary):
    value = sum(w * x for w, x in zip(weights, row))
    if not binary:
        return value
    return 1 / (1 + math.exp(-max(-50, min(50, value))))


class LinearModel(NamedTuple):
    means: tuple
    scales: tuple
    weights: tuple
    binary: bool

    def predict(self, query):
        return _predict(self.weights, _scale(query, self.means, self.scales), self.binary)


def train_linear(xs, ys, *, binary, trace=None, trace_query=None):
    """Full-batch gradient descent on cross-entropy or half squared error plus L2."""
    if binary and any(not 0<=y<=1 for y in ys):
        raise ValueError("Expected probabilities or binary labels")
    data, means, scales = _training_data(xs, ys)
    weights = [0.0] * (1 + len(means))

    for step in range(300):
        errors = [_predict(weights, row, binary) - y for row, y in zip(data, ys)]
        gradients = []
        for j, column in enumerate(zip(*data)):
            grad = sum(e * x for e, x in zip(errors, column)) / len(data)
            penalty = 0.02 * weights[j] if j else 0.0
            gradients.append(grad + penalty)
        weights = [w-g/len(weights) for w,g in zip(weights, gradients)]
        if trace is not None and step==0:
            query_row = _scale(trace_query, means, scales)
            trace.update(means=means, scales=scales, standardized=data, query=query_row,
                         errors=errors, gradients=gradients, weights=weights,
                         after_first_step=_predict(weights, query_row, binary))
    return LinearModel(tuple(means), tuple(scales), tuple(weights), binary)


def fit_linear(xs, ys, query, *, binary, trace=None):
    return train_linear(xs, ys, binary=binary, trace=trace, trace_query=query).predict(query)


def logistic(xs, ys, query, trace=None):
    """Binary logistic regression. Observed ties may contribute a half target."""
    return fit_linear(xs, ys, query, binary=True, trace=trace)


def ridge(xs, ys, query):
    """Regularized least squares for a label's observed utility."""
    return fit_linear(xs, ys, query, binary=False)


def tabpfn(xs, ys, query):
    """Optional model with an explicitly configured local checkpoint."""
    from tabular import local_model, predict
    return predict(local_model(),xs,ys,[query])[0]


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
    if backend is tabpfn:
        from tabular import availability
        if availability()["status"]!="ready":
            parser.error("TabPFN unavailable. Run python tabular.py for dependency and checkpoint status.")
    print(json.dumps(rank(data["arms"], data["rows"], data["query"], backend), indent=2))
