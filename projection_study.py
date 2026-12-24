"""Post-hoc output-order repair. The original agreement gate and grader stay fixed."""
import argparse
import json
import re
from pathlib import Path

import external_eval as ev
from route_study import ROOT, collect, digest, reference, validate, write_new


# Only a simple, bare two-column query. Do not reinterpret positional clauses.
QUERY = re.compile(
    r"\s*select\s+(?P<key>[a-z_]\w*)\s*,\s*"
    r"(?P<expr>(?P<op>max|min|avg)\s*\(\s*(?P<field>[a-z_]\w*)\s*\)"
    r"(?:\s+as\s+[a-z_]\w*)?)"
    r"(?P<body>\s+from\s+[a-z_]\w*\s+group\s+by\s+(?P=key)\s*;?\s*)",
    re.I | re.ASCII,
)
WORDS = {"max": "maximum", "min": "minimum", "avg": "average"}


def align(question, sql):
    """Try putting a named measure first. This convention can be ambiguous."""
    m = QUERY.fullmatch(sql)
    if not m:
        return sql
    word = WORDS[m["op"].lower()]
    field = re.escape(m["field"].replace("_", " "))
    first = rf"(?:find|list|show|give|what is) (?:the )?{word} {field}\b"
    q = " ".join(question.lower().split())
    if not re.match(first, q, re.I) or not re.search(r"\b(for each|per|for every)\b", q):
        return sql
    if re.search(r"\b(first|second|respectively|before|after|only|instead)\b", q):
        return sql
    return f'SELECT {m["expr"]}, {m["key"]}{m["body"]}'


def study(folder):
    validate()
    items, answers = collect(folder)
    sealed = json.loads((ROOT / "report.json").read_text())
    if digest(answers) != sealed["panel"]:
        raise ValueError("Generation panel changed")
    result = {"status": "post hoc, same references and original gate", "panel": sealed["panel"]}
    for split, block, expected in [("train", items[:192], (48, 8, 136)),
                                    ("test", items[192:], (19, 6, 71))]:
        pending = {}
        for db, rows in ev.group(block):
            with ev.fixtures(db, ev.PUBLIC) as pool:
                for row in rows:
                    key = row["task"]
                    left, right = (answers[key][k] for k in ("draft", "switch"))
                    if ev.route(pool, left, right)["agreement"][0] is None:
                        continue
                    edited = align(row["question"], left)
                    if edited != left and ev.probe(pool, edited) is None:
                        raise ValueError("Invalid rewrite")
                    pending.setdefault(db, {})[key] = (left, edited)
        before = after = 0
        changes = []
        for db, chosen in pending.items():
            refs = reference(folder, db, split)
            with ev.fixtures(db, ev.AUDIT) as audit:
                for key, (old, new) in chosen.items():
                    order = ev.ordered(refs[key])
                    target = ev.probe(audit, refs[key], order)
                    if target is None:
                        raise ValueError("Invalid reference")
                    b, a = (ev.probe(audit, s, order) == target for s in (old, new))
                    before += b
                    after += a
                    if old != new:
                        changes.append(dict(task=key, db=db, before=b, after=a))
        n = sum(map(len, pending.values()))
        if (before, n - before, len(block) - n) != expected:
            raise ValueError("Agreement baseline drift")
        result[split] = dict(n=len(block), calls=2*len(block), released=n, matches_before=before,
                             matches_after=after, edits=changes)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    text = json.dumps(study(args.folder), indent=2) + "\n"
    if args.output:
        write_new(args.output, text)
    print(text)
