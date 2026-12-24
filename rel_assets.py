"""Export public-only JSONL data, descriptive paired uncertainty and audit summaries."""
from collections import Counter
from pathlib import Path
from fractions import Fraction
import argparse
import csv
import io
from statistics import median

import relation_tasks as tasks
from rel_collect import BASE, encode, read
from rel_evaluate import POLICIES, totals


def export(chain):
    for task, (domain, _, _) in tasks.TASKS.items():
        if domain.chain != chain:
            continue
        examples = []
        for key in tasks.PUBLIC:
            data = tasks.fixture(domain.root, key)
            examples.append({"data": data, "ids": tasks.expected(task, data)})
        yield dict(task=task, schema=domain.ddl, instruction=tasks.prompt(task), examples=examples)


def quantile(values, fraction):
    acc = 0
    total = sum(values.values())
    for v, weight in sorted(values.items()):
        acc += weight
        if acc >= total * fraction:
            return v
    raise ValueError("Empty distribution")


def bootstrap(deltas, n):
    """Exact distribution of resampled sums, under equal-size exchangeable clusters."""
    histogram = Counter(deltas)
    dist = Counter({0: 1})
    for _ in deltas:
        result = Counter()
        for x, p in dist.items():
            for y, q in histogram.items():
                result[x+y] += p*q
        dist = result
    return dict(delta=sum(deltas)/n,
                low=quantile(dist, Fraction(25, 1000))/n,
                high=quantile(dist, Fraction(975, 1000))/n,
                upper_one_sided=quantile(dist, Fraction(95, 100))/n)


def comparison(rows, control, group):
    def view(label):
        return {(r["task"], r["source"]): int(r["outcome"] == "verified")
                for r in rows if r["policy"] == label}
    left, right = view(control), view("hybrid")
    if not left or left.keys() != right.keys():
        raise ValueError("Missing pair")
    counts, diffs = Counter(), Counter()
    for key, value in left.items():
        cluster = key[0].split(".")[group]
        counts[cluster] += 1
        diffs[cluster] += right[key] - value
    if len(set(counts.values())) != 1:
        raise ValueError("Unequal cluster weights")
    return dict(bootstrap(list(diffs.values()), len(left)), differences=dict(diffs))


def diagnostics(report):
    rows = report["rows"]
    output = {control: {"schema": comparison(rows, control, 0),
                        "type": comparison(rows, control, 1)}
              for control in ("registered", "search24")}
    output["by_type"] = {}
    for k in tasks.KINDS:
        output["by_type"][k] = {
            arm: totals([r for r in rows if r["task"].endswith("." + k) and r["policy"] == arm])
            for arm in ("registered", "search24", "hybrid")}
    output["search"] = {}
    for field in ("compatible", "primitives", "signatures"):
        values = [d[field] for d in report["searches"].values()]
        output["search"][field] = [min(values), median(values), max(values)]
    return output


def outputs():
    import json
    for chain in (False, True):
        name = "chain" if chain else "parallel"
        yield name + "_public.jsonl", "".join(encode(row)+"\n" for row in export(chain))
    fresh = read(BASE / "comparison.json")
    dev = read(BASE / "development.json")
    yield "clusters.json", json.dumps(diagnostics(fresh), sort_keys=True, indent=2) + "\n"
    content = io.StringIO()
    writer = csv.writer(content, lineterminator="\n")
    writer.writerow(["cohort", "policy", "starts", "verified", "wrong", "withheld",
                     "coverage", "verified_yield", "selective_risk", "model_calls"])
    for cohort, part in (("development", dev["arms"]), ("parallel", fresh["parallel"]),
                         ("chain", fresh["chain"]), ("combined", fresh["arms"])):
        for policy in POLICIES:
            result = part["summary"][policy]
            writer.writerow([cohort, policy, *(result[k] for k in (
                "n", "verified", "wrong", "withheld", "coverage", "yield_rate", "risk", "calls"))])
    yield "metrics.csv", content.getvalue()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    for filename, content in outputs():
        path = BASE / filename
        if args.write:
            with path.open("x", encoding="utf8", newline="\n") as output:
                output.write(content)
        if path.read_text(encoding="utf8") != content:
            raise SystemExit("Mismatch in " + filename)
        print("Verified", filename)
