"""Demonstrate the model-free arm on reviewed tasks. Never learn from gate or audit output."""
import argparse
import json
import pair_gate
import rel_evaluate as ev
import relation_tasks as fresh
from models import MODELS


def solve(task):
    development = task in ev.old.TASKS
    if not development and task not in fresh.TASKS:
        raise ValueError("Unknown task")
    # The aligned source argument is ignored by the model-free policy.
    runner = ev.decide if development else pair_gate.serve
    output = runner({}, task, MODELS[0], policy="search24")
    return dict(task=task, mode="public-example synthesis", demonstrations=24,
                checks="development" if development else "three-table + pair gate", **output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?", choices=(*ev.old.TASKS, *fresh.TASKS), default="shops.balance")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    if args.list:
        for key in fresh.TASKS:
            print(key, " | ", fresh.question(key))
        for key, (_, text, _) in ev.old.TASKS.items():
            print(key, " | ", text)
        return
    print(json.dumps(solve(args.task), indent=2))


if __name__ == "__main__":
    main()
