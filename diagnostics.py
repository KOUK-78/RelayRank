"""Exploratory ablation. Qwen3 receives one public counterexample for a failed draft."""
import argparse
import json
from pathlib import Path
from catalog import QUESTIONS, message, load_rows
from models import MODELS, ROOT, fingerprint, generate, private_server
from verify_sql import public, inside

EXAMPLES=ROOT/"diagnostic_records.jsonl"
TARGET="qwen3:8b"


def build(task,draft):
    for idx,check in enumerate(public(task,draft)):
        if check["verdict"]=="pass":
            continue
        rows=inside(task.split(".")[0],idx)
        failed={"input_rows":rows, "expected_ids":check["expected"],
                "observed_ids":check["observed"],"verdict":check["verdict"]}
        return (message(task,draft)+"\nHere is a failing public test. Tuples follow the column order in the schema. "
                "An invalid verdict means the candidate failed to return a single integer ID column. "
                "Fix the general query, not just this example. Use explicit table aliases, correlate subqueries, "
                "and order IDs ascending.\n"+json.dumps(failed,separators=(",",":")))
    return None


def needed():
    data=load_rows()
    for task in QUESTIONS:
        for source in MODELS:
            raw=data[source,fingerprint(message(task))]
            text=build(task,raw["sql"])
            if text:
                yield task,source,text


def collect(path,port):
    index=load_rows(path) if path.exists() else {}
    with private_server(port):
        for task,source,text in needed():
            key=TARGET,fingerprint(text)
            if key in index:
                continue
            row=generate(port,TARGET,text)
            row.update(task=task,source_model=source,branch="diagnostic")
            with path.open("a",encoding="utf8") as out:
                out.write(json.dumps(row)+"\n")
            index[key]=row
            print(len(index),task,source,round(row["wall_ms"]),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=Path("new_diagnostics.jsonl"))
    parser.add_argument("--port",type=int,default=21583)
    a=parser.parse_args()
    collect(a.out,a.port)
