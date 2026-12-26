"""Offline consistency checks. No network, individual predictions or model required."""
import json
from pathlib import Path

from experiments.v6.power import simulate

ROOT = Path(__file__).resolve().parents[2]/"results/router_v6"


def require(cond):
    if not cond:
        raise ValueError("Inconsistent V6 aggregate evidence")


def metrics(row, n):
    require(row["attempts"] == row["completed"] == n)
    require(row["released"] + row["withheld"] == n)
    require(row["verified"]+row["audit_failures"] == row["released"])
    require(row["coverage"] == row["released"]/n)
    require(row["risk"] == (row["audit_failures"]/row["released"] if row["released"] else None))
    require(0 < row["p50_ms"] <= row["p95_ms"] <= row["p99_ms"])
    require(0 <= row["under_2s"] <= n)


def check(folder=ROOT):
    def read(name):
        return json.loads((folder/name).read_text(encoding="utf-8-sig"))
    live = read("live.json")
    require(live["calls"] == 2*live["pairs"] == 96)
    for block, size in [(live["pooled"],48),(live["excluding_first_pairs"],46),
                        *((m,24) for m in live["models"].values())]:
        for gate in ("public","strict","deadline"):
            flips = block[gate]["transitions"]
            require(sum(flips.values()) == size)
            for i, style in enumerate(("original","predicate")):
                row = block[gate][style]
                metrics(row, size)
                for state, field in (("verified","verified"),("wrong","audit_failures"),("withheld","withheld")):
                    require(sum(v for k,v in flips.items() if k.split("_to_")[i]==state)==row[field])
                if gate=="deadline":
                    require(row["released"] <= row["under_2s"])
                    require(row["released"] <= block["strict"][style]["released"])
    catalog = read("catalog.json")
    require(set(catalog["arms"]) == set(catalog["reasons"]) == {"model","search"})
    require(catalog["header"]["warmup_calls"] == 1 and catalog["header"]["startup_ms"] > 0)
    for name, data in catalog["arms"].items():
        metrics(data,24)
        require(data["calls"] == (24 if name=="model" else 0))
        require(data["candidates"] == (24 if name=="model" else 144))
        counts = catalog["reasons"][name]
        require(set(counts) <= {"verified","wrong","late","ambiguous","no_pass"})
        require(sum(counts.values()) == 24 and counts.get("verified",0) == data["verified"])
        require(counts.get("wrong",0) == data["audit_failures"])
        require(data["released"] <= data["under_2s"])
    paired = read("paired.json")
    require(paired["calls"] == 48 and paired["header"]["warmup_calls"] == 1)
    require(paired["header"]["digest"] == catalog["header"]["digest"])
    transitions = paired["transitions"]
    require(sum(transitions.values()) == 24)
    for i, arm in enumerate(("sql","operation")):
        row = paired["arms"][arm]
        metrics(row,24)
        require(row["released"] <= row["under_2s"])
        for name, key in (("verified","verified"),("wrong","audit_failures"),("withheld","withheld")):
            require(sum(n for k,n in transitions.items() if k.split("_to_")[i]==name)==row[key])
    require(read("power.json") == simulate())
    print("V6 aggregates, transitions, budgets and planning simulation verified.")


if __name__ == "__main__":
    check()
