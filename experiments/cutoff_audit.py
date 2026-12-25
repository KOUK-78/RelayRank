"""Exact conditional sensitivity of a 30-answer quota to the boundary tie."""
import json
from math import comb
from pathlib import Path


def distribution(fixed, fixed_matches, tied, tied_matches, slots, observed, common_with_pfn):
    """Enumerate all equally likely choices of slots from a single boundary group."""
    if not (0 <= fixed_matches <= fixed and 0 <= tied_matches <= tied
            and 1 <= slots <= tied and fixed + slots == 30 and 0 <= common_with_pfn <= 30):
        raise ValueError("Inconsistent counts or quota")
    weights = {fixed_matches + j: comb(tied_matches, j) * comb(tied-tied_matches, slots-j)
               for j in range(max(0, slots-(tied-tied_matches)), min(slots, tied_matches)+1)}
    total = comb(tied, slots)
    if observed not in weights or sum(weights.values()) != total:
        raise ValueError("Impossible recorded selection")
    return dict(minimum=min(weights), maximum=max(weights),
                mean=round(sum(m*w for m,w in weights.items())/total, 5),
                above_27=round(sum(w for m,w in weights.items() if m>27)/total, 6),
                equal_27=round(weights.get(27,0)/total, 6),
                below_27=round(sum(w for m,w in weights.items() if m<27)/total, 6))


def check_order(rows, ranks, cutoffs):
    """When anonymous ranks are present, verify boundary sizes and membership overlap."""
    from hashlib import sha256
    def key(i):
        return sha256(("42/"+rows[i]["task"]).encode()).digest()
    chosen = {}
    for name, counts in cutoffs.items():
        order = []
        for group in ranks[name]:
            if not group or any(i < 0 or i >= len(rows) for i in group):
                raise ValueError("Invalid rank group")
            if len(order)+len(group)>=30:
                if (len(order),len(group)) != (counts["fixed"],counts["tied"]):
                    raise ValueError("Boundary size differs")
                order.extend(sorted(group,key=key)[:30-len(order)])
                break
            order.extend(group)
        chosen[name] = set(order)
        if len(chosen[name]) != 30:
            raise ValueError("Invalid selection")
    for name, ids in chosen.items():
        if len(ids & chosen["tabpfn"]) != cutoffs[name]["common_with_pfn"]:
            raise ValueError("Incorrect shared release count")


if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    if (base/"ordinal.json").exists():
        read = lambda filename: json.loads((base/filename).read_text(encoding="utf8"))
        counts = read("cutoffs.json")
        check_order(read("manifest.json")["waves"][1]["rows"], read("ordinal.json")[1], counts)
    else:
        counts = json.loads((base.parent/"results/cutoff_audit/cutoffs.json").read_text(encoding="utf8"))
    for name, values in counts.items():
        print(name, distribution(**values))
