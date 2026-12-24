"""Export allowlisted aggregate study counts. Never open the local journal."""
import argparse
import json
from pathlib import Path
from journal_view import intake, reports_view
from research_log import EXTRA, evidence

ROOT=Path(__file__).resolve().parent
WEB=ROOT/"web"
SUMMARY=ROOT/"results/journal_summary.json"


def public_summary():
    all_reports=evidence(ROOT)
    names=(*EXTRA, "external/report.json", "router_v1/report.json",
           "study_release1/report.json", "router_v2/report.json", "router_v3/report.json",
           "router_v4/report.json", "router_v5/report.json")
    reports={name:{k:all_reports[name][k] for k in ("metrics","status")} for name in names}
    return dict(reports=reports,intake=intake(ROOT))


def html(summary):
    report=dict(mode="portable",intake=summary["intake"],events=[
        dict(id=0,trigger="files",checks={},at=None,reports=reports_view(summary["reports"]))])
    data=json.dumps(report,ensure_ascii=True).replace("<",r"\u003c")
    styles="\n".join((WEB/name).read_text(encoding="utf8") for name in ("studio.css","journal.css"))
    js=(WEB/"journal.js").read_text(encoding="utf8").replace("export async function","async function")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'">
<title>RelayRank | Research journal</title><style>{styles}
#research{{width:min(1220px,94%);margin:24px auto 48px}}
#research .j-controls label{{grid-column:auto;grid-row:auto}}
.wordmark{{padding:16px 3%;font-size:18px;color:#fff;font-weight:650;background:#10232e}}
.wordmark span{{color:#78dec2;font-size:13px;margin-left:14px}}
</style></head><body><div class="wordmark">RelayRank<span>24 December 2026</span></div>
<section id="research" role="main">Enable JavaScript to explore the results.</section>
<script>{js}
const escapeText=s=>{{const e=document.createElement('span');e.textContent=String(s);return e.innerHTML.replaceAll('"','&quot;')}};
mountJournal(document.getElementById('research'),async()=>({data}),escapeText);
</script></body></html>"""


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path)
    p.add_argument("--write",action="store_true")
    args=p.parse_args()
    data=public_summary()
    if args.write:
        SUMMARY.write_text(json.dumps(data,sort_keys=True,indent=2)+"\n",encoding="utf8")
    if data!=json.loads(SUMMARY.read_text(encoding="utf8")):
        raise ValueError("Review public summary changes before refreshing")
    if args.output:
        with args.output.open("x",encoding="utf8") as f:
            f.write(html(data))
