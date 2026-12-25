"""Post hoc resolution of the fixed V5 vs TabPFN comparison, without model calls."""
import json
from collections import Counter
from itertools import product
from pathlib import Path

from experiments.v5.stats import sign_flip

ROOT = Path(__file__).resolve().parents[1] / "results"


def enumerate_grades(exchanges):
    """Each exclusive question occupies a different database in this contrast."""
    if type(exchanges) is not int or not 1 <= exchanges <= 6:
        raise ValueError("Expected one to six replacements for exhaustive enumeration")
    counts = Counter()
    for bits in product((0, 1), repeat=2*exchanges):
        differences = list(bits[:exchanges]) + [-b for b in bits[exchanges:]]
        counts[sign_flip(differences)] += 1
    return counts


def check():
    cutoffs = json.loads((ROOT/"cutoff_audit/cutoffs.json").read_text(encoding="utf8"))
    study = json.loads((ROOT/"router_v5/report.json").read_text(encoding="utf8"))
    panel = json.loads((ROOT/"router_v5/panel.json").read_text(encoding="utf8"))
    deltas = []
    for db in panel["databases"]:
        group = study["by_database"][db]
        deltas.append(group["v5"]["released"] - group["tabpfn"]["released"])
    # Eight distinct databases with different counts account for all eight
    # exclusive IDs. This rules out cancellations within a database.
    shared = cutoffs["v5"]["common_with_pfn"]
    totals = study["summary"]["extension"]
    if (shared != 26 or any(totals[k]["released"] != 30 for k in ("tabpfn", "v5"))
            or Counter(deltas) != {0: 42, 1: 4, -1: 4}):
        raise ValueError("Not the recorded eight-database exchange")
    return enumerate_grades(30-shared)


if __name__ == "__main__":
    counts = check()
    print(f"{sum(counts.values())} possible binary assignments, minimum raw p = {min(counts)}")
    print("Assignments with raw p < 0.05:", sum(n for p,n in counts.items() if p < .05))
