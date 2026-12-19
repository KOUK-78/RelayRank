"""Optional HTML and machine-readable export. Requires markdown-it-py for the study note."""
from pathlib import Path
from hashlib import sha256
import argparse
import csv
import json
from markdown_it import MarkdownIt
from catalog import LOG, QUESTIONS, load_rows, fingerprint
from diagnostics import needed, TARGET, EXAMPLES
from study import report, grade
from ablation import compare

ROOT=Path(__file__).resolve().parent


def encode(data):
    return json.dumps(data,ensure_ascii=False,separators=(",",":")).replace("<","\\u003c").replace(">","\\u003e")


def build(path):
    path.mkdir(exist_ok=True,parents=True)
    results=path/"results"
    results.mkdir(exist_ok=True)
    original=report()
    updated=compare()
    for name,content in (("original",original),("followup",updated)):
        (results/(name+".json")).write_text(json.dumps(content,indent=2),encoding="utf8")
    with (results/"summary.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f)
        keys=["n","verified","wrong","abstain","calls","switches","coverage","risk"]
        w.writerow(["protocol","policy",*keys])
        for tag,entries in (("original",original["policies"]),("followup",updated)):
            for policy,entry in entries.items():
                w.writerow([tag,policy]+[entry["metrics"][k] for k in keys])
    (results/"records.sha256").write_text("".join(
        sha256(p.read_bytes()).hexdigest()+"  "+p.name+"\n" for p in [LOG,EXAMPLES]),encoding="utf8")
    states={r["task"]+"|"+r["source"]:r["arms"] for r in original["cases"]}
    records=load_rows(EXAMPLES)
    for task,source,text in needed():
        raw=records[TARGET,fingerprint(text)]
        states[task+"|"+source]["diagnostic"]={"sql":raw["sql"],"model":TARGET,
                                             "checks":grade(task,raw)["checks"]}
    raw={"tasks":QUESTIONS,"scores":updated,"states":states}
    for k in ("quiz","plan"):
        raw[k]=json.loads((ROOT/(k+".json")).read_text(encoding="utf8"))
    assert (len(raw["plan"]),len(raw["quiz"]),len(states))==(30,10,24)
    template=(ROOT/"lab.template.html").read_text(encoding="utf8")
    article=MarkdownIt("commonmark",{"html":False}).enable("table").render(
        (ROOT/"RESEARCH.md").read_text(encoding="utf8"))
    page=template.replace("@@RESEARCH@@",article).replace("@@DATA@@",encode(raw))
    assert "@@" not in page
    (path/"RelayRank_Lab.html").write_text(page,encoding="utf8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=ROOT/"export")
    build(parser.parse_args().out)
