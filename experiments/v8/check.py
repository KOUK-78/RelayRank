"""Verify public counts, budgets and historical controls using the standard library."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]/"results"
VOTERS = ("rule","logistic","tabpfn")
METHODS = {*VOTERS,"v7","v8","unanimous",*("matched_"+m for m in VOTERS)}
SIZES = {"development":200,"extension":200,"bird":461,"geography":40,"restaurants":20}


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def require(ok):
    if not ok:
        raise ValueError("Inconsistent V8 counts")


def check_methods(methods, n, follow=False):
    require(set(methods)==({*VOTERS,"v7","v8","unanimous","single_v8","single_unanimous"} if follow else METHODS))
    for m,d in methods.items():
        require(all(type(x) is int and x>=0 for x in d.values()))
        require(d["matched"]+d["wrong"]+d["unknown"]==d["released"]<=(15*n+99)//100)
        require(d["released"]+d["withheld"]==n)
        if not follow:
            require(d["shared_v8"]<=min(methods["v8"]["released"],d["released"]))
            if m.startswith("matched_"):
                require(d["released"]==min(methods["v8"]["released"],methods[m[8:]]["released"]))
    for k in ("released","matched","wrong","unknown"):
        require(methods["unanimous"][k]<=methods["v8"][k])
        if follow:
            for m in ("v8","unanimous"):
                require(methods["single_"+m][k]<=methods[m][k])


def check(report, follow, prior=None):
    require(report["fresh_calls"]==120 and report["archived_calls"]==1722)
    require(set(report["panels"])==set(SIZES) and set(follow["panels"])=={"geography","restaurants"})
    require(len(report["decision_seal"])==len(follow["seal"])==64 and report["decision_seal"]!=follow["seal"])
    for name,p in report["panels"].items():
        require(p["n"]==SIZES[name] and p["calls"]==2*p["n"])
        check_methods(p["methods"],p["n"])
        if name in follow["panels"]:
            check_methods(p["original"],p["n"])
            for m,d in p["methods"].items():
                require(p["original"][m]["released"]==d["released"])
                require(p["original"][m]["matched"]>=d["matched"])
            f = follow["panels"][name]
            require(f["calls"]==p["calls"] and f["n"]==p["n"])
            check_methods(f["methods"],p["n"],True)
        elif prior:
            baseline = prior["panels"]["bird_full" if name=="bird" else name]
            for m in (*VOTERS,"v7"):
                require(all(baseline["methods"][m][k]==p["methods"][m][k]
                            for k in ("released","matched","wrong","unknown")))
    print("Verified 861 archived questions and two 60-question pilots with 240 new attempts.")


if __name__=="__main__":
    check(read(ROOT/"router_v8/report.json"),read(ROOT/"router_v8/followup.json"),
          read(ROOT/"router_v7/report.json"))
