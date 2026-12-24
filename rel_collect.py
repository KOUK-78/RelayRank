"""Immutable model collection for the two three-table benchmark suites."""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import platform
import sqlite3
from contract_study import checksum, encode, read, write_new
from models import ROOT, MODELS, OPTIONS, DIGESTS, fingerprint, generate, private_server
import relation_tasks as data
from verify_sql import execute_fixture

BASE = ROOT / "results" / "relations"
FILES = ("RELATION_PROTOCOL.md", "relation_tasks.py", "rel_collect.py",
         "contract_study.py", "contract_tasks.py", "contract_report.py", "signed_ids.py",
         "robust_replay.py", "id_contract.py", "models.py", "verify_sql.py", "relay_smoke.py",
         "smoke_results.jsonl", "results/contract/seal.json", "results/contract/lock.json")


def inputs():
    seeds = data.PUBLIC + data.GATE + data.AUDIT
    return dict(files={f: checksum(ROOT / f) for f in FILES},
                model_digests=DIGESTS, options=OPTIONS,
                prompts={t: fingerprint(data.prompt(t)) for t in data.TASKS},
                databases={f: fingerprint(encode([data.fixture(f, n) for n in seeds]))
                           for f in data.SCHEMAS})


def freeze():
    BASE.mkdir(exist_ok=True)
    if any(BASE.iterdir()):
        raise ValueError("Use a new study directory")
    counts = data.preflight()
    if any(min(pair) < 1 for pair in counts.values()):
        raise ValueError("Task has no positive examples")
    write_new(BASE / "inputs.json", dict(inputs=inputs(), utc=datetime.now(timezone.utc).isoformat(),
              python=platform.python_version(), sqlite=sqlite3.sqlite_version))
    print("64 tasks x 152 cases checked. Inputs locked.", flush=True)


def verify():
    if inputs() != read(BASE / "inputs.json")["inputs"]:
        raise ValueError("Study input mismatch")


def revision(task, draft):
    d = data.TASKS[task][0]
    for n in data.PUBLIC:
        db = data.fixture(d.root, n)
        got = execute_fixture(d.ddl, db, draft)
        want = data.expected(task, db)
        if got != want:
            details = encode(dict(rows=db, observed=got, expected=want))
            return (data.prompt(task) + "\nRepair the full query. Use explicit aliases. "
                    "Avoid row multiplication and check NULLs. Generalize beyond this first "
                    "failing public case. Null observed means invalid output. SQL:\n"
                    + draft + "\nData in table column order:\n" + details)
    return None


def requests():
    drafts = {}
    for source in MODELS:
        for t in data.TASKS:
            drafts[t, source] = yield (t, source, "draft", source, data.prompt(t))
    for (t, source), sql in drafts.items():
        text = revision(t, sql)
        if text:
            yield (t, source, "revision", MODELS[1], text)


def metadata(spec):
    task, src, branch, model, prompt = spec
    return dict(task=task, source=src, branch=branch, model=model, prompt=prompt,
                prompt_hash=fingerprint(prompt), digest=DIGESTS[model], options=OPTIONS,
                split="chain" if data.TASKS[task][0].chain else "parallel")


def prefix(records):
    flow = requests()
    spec = next(flow)
    for r in records:
        if not spec or any(r.get(k) != v for k, v in metadata(spec).items()):
            raise ValueError("Unmatched call")
        if not isinstance(r.get("sql"), str) or ("error" in r and r["sql"]):
            raise ValueError("Invalid output")
        try:
            spec = flow.send(r["sql"])
        except StopIteration:
            spec = None
    return flow, spec


def rows(folder):
    import json
    return [json.loads(s) for s in (folder / "calls.jsonl").read_text(encoding="utf8").splitlines()]


def seal(folder, n):
    return dict(calls=n, input_hash=checksum(BASE / "inputs.json"),
                log_hash=checksum(folder / "calls.jsonl"))


def collect(folder, port):
    verify()
    if (folder / "seal.json").exists():
        raise ValueError("Collection already sealed")
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / "calls.jsonl"
    records = rows(folder) if file.exists() else []
    flow, spec = prefix(records)
    if spec is not None:
        with private_server(port):
            while spec is not None:
                meta = metadata(spec)
                try:
                    rec = generate(port, meta["model"], meta["prompt"])
                except (OSError, KeyError, ValueError) as exc:
                    rec = dict(sql="", error=type(exc).__name__)
                if any(k in rec and rec[k] != v for k, v in meta.items()):
                    raise ValueError("Model provenance changed")
                rec.update(meta)
                with file.open("a", encoding="utf8", newline="\n") as out:
                    out.write(encode(rec) + "\n")
                records.append(rec)
                if len(records) % 8 == 0 or "error" in rec:
                    print(len(records), meta["branch"], meta["model"], rec.get("error",""), flush=True)
                try:
                    spec = flow.send(rec["sql"])
                except StopIteration:
                    spec = None
    if rows(folder) != records or prefix(records)[1] is not None:
        raise ValueError("Missing calls")
    write_new(folder / "seal.json", seal(folder, len(records)))
    print(len(records), "live generations sealed", flush=True)


def load(folder=BASE):
    verify()
    records = rows(folder)
    if read(folder / "seal.json") != seal(folder, len(records)) or prefix(records)[1] is not None:
        raise ValueError("Invalid seal or incomplete collection")
    return {(r["task"], r["source"], r["branch"]): r["sql"] for r in records}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--freeze", action="store_true")
    g.add_argument("--collect", action="store_true")
    g.add_argument("--check", action="store_true")
    p.add_argument("--port", type=int, default=21649)
    p.add_argument("--replicate", type=int)
    args = p.parse_args()
    directory = BASE if args.replicate is None else ROOT / "runtime" / f"relation-replica-{args.replicate}"
    if args.freeze:
        freeze()
    elif args.collect:
        collect(directory, args.port)
    else:
        print(len(load(directory)), "validated calls")
