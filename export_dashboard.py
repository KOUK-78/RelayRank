"""Make one offline report without user history, service keys or server dependencies."""
import argparse
import json
from pathlib import Path
from models import ROOT

WEB=ROOT/"web"


def dashboard_data():
    """Expose only the measured comparison and a separate, frozen transfer result."""
    dataset=json.loads((ROOT/"results"/"release"/"week4.json").read_text(encoding="utf8"))
    study=json.loads((ROOT/"results"/"week3.json").read_text(encoding="utf8"))
    mismatch=next(r for r in study["post_hoc_only"] if r["task"]=="overdue" and r["arm"]=="draft")
    dataset["holdout"]=dict(summary=study["library"]["summary"],example=mismatch["first_mismatch"])
    def read(version, name):
        return json.loads((ROOT/"results"/version/(name+".json")).read_text(encoding="utf8"))

    research = {}
    for name in ("paired", "catalog"):
        record = read("router_v6", name)
        research[name] = dict(arms=record["arms"], startup_ms=record["header"]["startup_ms"])
    research["prompts"] = read("router_v6", "live")["pooled"]
    research["power"] = read("router_v6", "power")
    research["replay"] = read("router_v7", "report")
    research["transfer"] = read("router_v8", "report")["panels"]
    research["followup"] = read("router_v8", "followup")["panels"]
    dataset["research"] = research
    return dataset


def offline_replays():
    """Compute every fixed-cost combination with the Python router, once at export."""
    from itertools import product
    from catalog import QUESTIONS
    from models import MODELS
    from relay import OPTIONS, run

    attempts, index, runs = [], {}, {}
    for task, first, policy, calls, strict in product(QUESTIONS, MODELS, OPTIONS, (1,2), (True,False)):
        result = run(task, first, policy, calls, strict=strict)
        trace = []
        for attempt in result["trace"]:
            key = (task, attempt["model"], attempt["candidate"])
            if key not in index:
                index[key] = len(attempts)
                attempts.append(attempt)
            trace.append(index[key])
        decision = result["decision"]
        key = "|".join((task, first, policy, str(calls), str(int(strict))))
        runs[key] = dict(trace=trace, state=result["state"], gate=result.get("gate"),
                         reason=result.get("reason") or decision["reason"],
                         ranking=[[arm, decision["scores"][arm]] for arm in decision.get("ranking",[])])
    return dict(tasks=QUESTIONS, models=MODELS, policies=OPTIONS, attempts=attempts, runs=runs)


def html():
    dataset=dashboard_data()
    dataset["offline"]=offline_replays()
    data=json.dumps(dataset,ensure_ascii=True,separators=(",",":")).replace("<",r"\u003c")
    style="\n".join((WEB/name).read_text(encoding="utf8") for name in ("studio.css","dashboard.css"))
    brand=(WEB/"mark.svg").read_text(encoding="utf8")
    logic=(WEB/"dashboard.js").read_text(encoding="utf8").replace("export function mountDashboard","function mountDashboard")
    explorer=(WEB/"offline.js").read_text(encoding="utf8")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>RelayRank · Routing overview</title><style>{style}</style></head>
<body class="report"><div class="report-brand">{brand} RelayRank <span>OFFLINE REPLAY</span></div>
<div class="rr" id="overview" role="main"><noscript>Enable JavaScript to explore this report.</noscript></div>
<dialog id="explorer" aria-labelledby="explorerTitle"></dialog>
<script type="application/json" id="report-data">{data}</script>
<script>"use strict";
{logic}
{explorer}
const report=JSON.parse(document.getElementById("report-data").textContent);
mountDashboard(document.getElementById("overview"),report,{{replay:offlineExplorer(report.offline)}});
</script></body></html>"""


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path",type=Path)
    args=parser.parse_args()
    if args.path.suffix.lower()!=".html":
        parser.error("Choose an HTML destination")
    args.path.write_text(html(),encoding="utf8")
