"""Offline consistency check for the aggregate evidence. No models or private data."""
import json
from pathlib import Path
from .stats import compare


def check(folder):
    def read(path):
        return json.loads(path.read_text(encoding="utf8"))

    report = read(folder / "router_v5/report.json")
    panels = [read(folder / f"router_v{i}/panel.json") for i in (4, 5)]
    def require(ok, message):
        if not ok:
            raise ValueError(message)

    for field in ("task", "question"):
        require(len({r[field] for p in panels for r in p["rows"]}) == 400, field)
    blocks = []
    for p in panels:
        dbs = sorted(p["databases"])
        require(len(dbs) == 50 and len(p["rows"]) == 200, "Panel size")
        for name in dbs:
            rows = [r for r in p["rows"] if r["db"] == name]
            require(len(rows) == len({r["shape"] for r in rows}) == 4, name)
        blocks.append({db: report["by_database"][db] for db in dbs})
    require(not set(blocks[0]).intersection(blocks[1]), "Repeated database")
    require(set(report["by_database"]) == set(blocks[0]) | set(blocks[1]), "Database mismatch")
    for group, waves in zip(("development", "extension", "all"), (blocks[:1], blocks[1:], blocks), strict=True):
        for method, expected in report["summary"][group].items():
            cells = [db[method] for wave in waves for db in wave.values()]
            for key in ("n", "released", "matched", "mismatched", "ungradable", "withheld", "calls"):
                require(sum(c[key] for c in cells) == expected[key], (group, method, key))
            n, r, m = (expected[k] for k in ("n", "released", "matched"))
            require(n == 200*len(waves) and expected["calls"] == 2*n, "Budget")
            require(expected["coverage"] == r/n and expected["match_yield"] == m/n, "Rates")
            require(expected["risk"] == ((r-m)/r if r else None), "Risk")
            require(sum(c["released"] > 0 for c in cells) == report["schemas_served"][group][method], "Breadth")
        require(compare(waves) == report["tests"][group], group)
    print("400 questions, 100 databases, paired tests and aggregate counts verified.")


if __name__ == "__main__":
    check(Path(__file__).resolve().parents[2] / "results")
