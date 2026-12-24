"""Offline paired analysis. Public and gate decisions are fixed before any audit."""
import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path

import catalog
import contract_study as study
import diagnostics
from id_contract import RULES, decide
from models import MODELS, ROOT, fingerprint
from stress import fresh_count, stress
from verify_sql import public

REPORT = study.BASE / "report.json"


def development_index():
    original = catalog.load_rows()
    revised = catalog.load_rows(diagnostics.EXAMPLES)
    index = {}
    for task, source in product(catalog.QUESTIONS, MODELS):
        draft = original[source, fingerprint(catalog.message(task))]["sql"]
        index[task, source, "draft"] = draft
        text = diagnostics.build(task, draft)
        if text:
            index[task, source, "revision"] = revised[diagnostics.TARGET, fingerprint(text)]["sql"]
    return index


def development(index, task, source, rule, budget):
    parent = catalog.SCHEMAS[task.split(".")[0]].split()[2].split("(")[0]
    return decide(index[task, source, "draft"], lambda: index[task, source, "revision"],
                  parent=parent, rule=rule, budget=budget,
                  public_ok=lambda q: all(c["verdict"] == "pass" for c in public(task, q)),
                  gate_ok=lambda q: stress(task, q)["passed"])


def outcomes(index, prospective):
    tasks = study.TASKS if prospective else catalog.QUESTIONS
    replay = study.replay if prospective else development
    # Complete all arms before grading. The audit is never a feature or a retry trigger.
    rows = [dict(task=t, source=s, rule=r, budget=b, **replay(index, t, s, r, b))
            for b, r, t, s in product((1, 2), RULES, tasks, MODELS)]
    for row in rows:
        answer = row.pop("answer")
        if answer is None:
            row.update(outcome="withheld", sql_hash=None)
            continue
        task = row["task"]
        if prospective:
            passed = study.failure(task, answer, study.AUDIT) is None
        else:
            passed = fresh_count(task, answer) == 48
        row.update(outcome="verified" if passed else "wrong", sql_hash=fingerprint(answer))
    return rows


def totals(rows):
    n = len(rows)
    counts = Counter(r["outcome"] for r in rows)
    verified, wrong, held = (counts[k] for k in ("verified", "wrong", "withheld"))
    released = verified + wrong
    if not n or released + held != n:
        raise ValueError("Incomplete cohort")
    calls = sum(r["calls"] for r in rows)
    return dict(starts=n, verified=verified, wrong=wrong, withheld=held, calls=calls,
                gate_withheld=sum(r["state"] == "gate_withheld" for r in rows),
                verified_fraction=verified / n, coverage=released / n,
                risk=wrong / released if released else None,
                utility=(20 * verified - 40 * wrong - (calls - n)) / (20 * n))


def sign_flip(deltas):
    values = list(deltas)
    observed = abs(sum(values))
    extreme = sum(abs(sum(d * sign for d, sign in zip(values, signs))) >= observed
                  for signs in product((-1, 1), repeat=len(values)))
    return extreme / (2 ** len(values))


def contrast(rows):
    def arm(name):
        selected = [r for r in rows if r["rule"] == name and r["budget"] == 2]
        result = {(r["task"], r["source"]): r for r in selected}
        if len(result) != len(selected):
            raise ValueError("Repeated start")
        return result

    left, right = arm("raw"), arm("registered")
    if not left or left.keys() != right.keys():
        raise ValueError("Unmatched starts")
    pairs, changes = Counter(), []
    by_family = {}
    for key, raw in left.items():
        reg = right[key]
        family = key[0].split(".")[0]
        before, after = raw["outcome"], reg["outcome"]
        pairs[before + "_to_" + after] += 1
        by_family.setdefault(family, {"raw": [], "registered": []})
        by_family[family]["raw"].append(raw)
        by_family[family]["registered"].append(reg)
        if before != after or raw["calls"] != reg["calls"]:
            changes.append(dict(task=key[0], source=key[1], before=before, after=after,
                                call_delta=reg["calls"] - raw["calls"]))
    families = {f: {name: totals(part) for name, part in record.items()}
                for f, record in by_family.items()}
    deltas = [a["registered"]["verified"] - a["raw"]["verified"] for a in families.values()]
    delta_calls = sum(c["call_delta"] for c in changes)
    new_wrong = pairs["verified_to_wrong"] + pairs["withheld_to_wrong"]
    return dict(transitions=dict(pairs), changes=changes, families=families,
                verified_delta=sum(deltas), call_delta=delta_calls, new_wrong=new_wrong,
                lost_verified=pairs["verified_to_wrong"] + pairs["verified_to_withheld"],
                family_sign_flip=sign_flip(deltas),
                criterion_met=sum(deltas) > 0 and new_wrong == 0 and delta_calls <= 0)


def analyse(index, prospective):
    rows = outcomes(index, prospective)
    summary = {f"{r}_{b}": totals([x for x in rows if (x["rule"], x["budget"]) == (r, b)])
               for r, b in product(RULES, (1, 2))}
    return dict(summary=summary, primary=contrast(rows), starts=rows)


def build(folder=study.BASE):
    index = study.load(folder)
    calls = study.read_log(folder)
    return dict(development=analyse(development_index(), False),
                prospective=analyse(index, True), collected=len(calls),
                empty=sum(not r["sql"] for r in calls),
                transport_errors=sum("error" in r for r in calls),
                seal=study.read(folder / "seal.json"))


def display(result):
    print("Rule / cap         V  W  H   Coverage   Risk  Calls   Utility")
    for name, m in result["summary"].items():
        risk = "n/a" if m["risk"] is None else f"{m['risk']:.1%}"
        print(f"{name:16} {m['verified']:3} {m['wrong']:2} {m['withheld']:2} "
              f"{m['coverage']:9.1%} {risk:>6} {m['calls']:6} {m['utility']:9.4f}")
    print("Family sign-flip fraction", result["primary"]["family_sign_flip"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group()
    action.add_argument("--development", action="store_true", help="Historical replay only")
    action.add_argument("--task", choices=catalog.QUESTIONS, help="Serve a historical start, no audit")
    action.add_argument("--check", action="store_true", help="Compare with immutable published report")
    action.add_argument("--write", action="store_true", help="Create report exclusively")
    p.add_argument("--source", choices=MODELS, default=MODELS[0])
    p.add_argument("--rule", choices=RULES, default="registered")
    p.add_argument("--budget", choices=(1, 2), type=int, default=2)
    p.add_argument("--replicate", type=int)
    args = p.parse_args()
    if args.task:
        decision = development(development_index(), args.task, args.source, args.rule, args.budget)
        print(json.dumps(dict(mode="replay", task=args.task, source=args.source, rule=args.rule,
                              **decision), indent=2))
        return
    if args.development:
        display(analyse(development_index(), False))
        return
    folder = study.BASE if args.replicate is None else ROOT / "runtime" / f"replica-{args.replicate}"
    path = folder / REPORT.name
    report = build(folder)
    for name in ("development", "prospective"):
        print(name.upper())
        display(report[name])
    print("Physical generations in new study", report["collected"])
    if args.write:
        study.write_new(path, report)
    if args.check:
        if study.read(path) != report:
            raise SystemExit("Study report mismatch")
        print("Both cohorts and every paired outcome match")


if __name__ == "__main__":
    main()
