"""Check public arithmetic and agreement with the frozen V4 and V5 controls."""
import json
from pathlib import Path
from .policy import METHODS

ROOT = Path(__file__).resolve().parents[2]/"results"


def read(path):
    return json.loads((ROOT/path).read_text(encoding="utf8"))


def check(report):
    def require(ok):
        if not ok:
            raise ValueError("Inconsistent exploratory replay")

    require(report["kind"] == "exploratory_replay" and report["new_calls"] == 0)
    intake = report["intake"]
    require(intake["approved_families"] == intake["new_attempts"] == 0
            and intake["required_questions"] == 8000 and intake["required_families"] == 200)
    expected = dict(development=(200,50,1,30), extension=(200,50,1,30),
                    bird_full=(461,3,1,70), bird_40=(400,3,10,60))
    require(set(report["panels"]) == set(expected))
    controls = read("router_v5/report.json")["summary"]
    controls["bird_full"] = read("router_v4/bird_replay.json")["full"]
    for name, panel in report["panels"].items():
        require(tuple(panel[k] for k in ("n","databases","batches","quota")) == expected[name])
        require(panel["calls"] == 2*panel["n"])
        methods = panel["methods"]
        require(set(methods) == set(METHODS))
        for m, d in methods.items():
            require(all(type(x) is int and x >= 0 for x in d.values()))
            require(d["matched"]+d["unknown"]+d["wrong"] == d["released"] <= panel["quota"])
            require(d["databases"] <= min(d["released"], panel["databases"]))
            for key, base in (("shared_priority","rule"), ("shared_tabpfn","tabpfn")):
                require(d[key] <= min(d["released"], methods[base]["released"]))
            if name in controls and m in controls[name]:
                require(all(d[k] == controls[name][m][k] for k in ("matched","released")))
        require(set(panel["contrasts"]) == {"tabpfn_minus_rule","tabpfn_minus_logistic",
                                             "v7_minus_rule","v7_minus_tabpfn"})
        for key, pair in panel["contrasts"].items():
            a, b = key.split("_minus_")
            left, right = methods[a], methods[b]
            require(all(type(x) is int and x >= 0 for x in pair.values()))
            shared_matches = left["matched"]-pair["left_only_matches"]
            require(0 <= shared_matches == right["matched"]-pair["right_only_matches"] <= pair["shared"])
            require(sum(pair[k] for k in ("improved","declined","unchanged")) == panel["databases"])
            require(pair["shared"]+pair["left_only_matches"] <= left["released"])
            require(pair["shared"]+pair["right_only_matches"] <= right["released"])
            if b != "logistic":
                require(pair["shared"] == left["shared_priority" if b == "rule" else "shared_tabpfn"])


if __name__ == "__main__":
    check(read("router_v7/report.json"))
    print("Four archived panels checked. No new calls or prospective outcomes.")
