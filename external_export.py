"""Write private, matched evaluator inputs for the released queries only.

The original benchmark databases are never opened here. No scorer is run.
"""
import argparse
from pathlib import Path
import json

import external_eval as ev


def export(folder, out, rule):
    if rule not in ev.RULES:
        raise ValueError("Unknown policy")
    if not (folder/"decisions.json").is_file():
        raise ValueError("Seal decisions first")
    decisions = ev.seal(folder)["choices"]
    drafts = ev.records(folder)
    refs = ev.references(folder)
    panel = ev.plan()["tasks"]
    for name in ("spider", "bird"):
        records = sorted((r for r in panel if r["task"].startswith(name+":")),
                         key=lambda r:int(r["task"].split(":")[1]))
        mapping, predicted, gold = [], [], []
        for r in records:
            task, db = r["task"], r["db"]
            index, cost = decisions[task][rule]
            pos = None
            if index is not None:
                sql = drafts[task][index].strip()
                if any(c in sql for c in "\r\n\t"):
                    raise ValueError("Multiline output requires review before TSV export")
                pos = len(predicted)
                predicted.append(sql if name=="spider" else sql + "\t----- bird -----\t" + db)
                gold.append(refs[task] + "\t" + db)
            mapping.append(dict(task=task, db=db, released_row=pos, calls=cost))
        dest = out/rule/name
        ev.write_new(dest/"index.json", json.dumps(mapping, indent=2)+"\n")
        ev.write_new(dest/("gold.txt" if name=="spider" else "dev_gold.sql"),
                     "".join(line+"\n" for line in gold))
        if name == "spider":
            ev.write_new(dest/"predict.txt", "".join(line+"\n" for line in predicted))
        else:
            ev.write_new(dest/"predict_dev.json", json.dumps(dict(enumerate(predicted)), indent=2)+"\n")
        print(f"{name} {rule}: {len(predicted)} released, {len(mapping)} in panel")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("run", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--policy", choices=ev.RULES + ("all",), default="all")
    a = p.parse_args()
    for rule in (ev.RULES if a.policy == "all" else (a.policy,)):
        export(a.run, a.output, rule)
