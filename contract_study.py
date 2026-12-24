"""Freeze, collect and replay the prospective registered-ID pilot. Standard library only."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import sqlite3

from contract_tasks import DOMAINS, TASKS, PUBLIC, GATE, AUDIT, fixture, expected, reference
from id_contract import RULES, decide
from models import ROOT, MODELS, OPTIONS, DIGESTS, fingerprint, generate, private_server
from verify_sql import execute_fixture

BASE = ROOT / "results" / "contract"
INPUTS = ("CONTRACT_PROTOCOL.md", "contract_tasks.py", "contract_study.py", "id_contract.py",
          "verify_sql.py", "models.py", "relay_smoke.py", "smoke_results.jsonl")


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def write_new(path, value):
    with path.open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def checksum(path):
    return fingerprint(path.read_text(encoding="utf8"))


def inputs():
    return {"files": {name: checksum(ROOT / name) for name in INPUTS},
            "models": DIGESTS, "options": OPTIONS, "roles": list(MODELS),
            "tasks": list(TASKS), "rules": list(RULES),
            "split": {"public": list(PUBLIC), "gate": list(GATE), "audit": list(AUDIT)},
            "fixtures": {family: fingerprint(encode([fixture(family, n) for n in PUBLIC + GATE + AUDIT]))
                         for family in DOMAINS}}


def verify_inputs():
    if read(BASE / "lock.json")["inputs"] != inputs():
        raise ValueError("Frozen study inputs changed")


def preflight():
    seeds = PUBLIC + GATE + AUDIT
    if len(set(seeds)) != len(seeds):
        raise ValueError("Overlapping seeds")
    for family in DOMAINS:
        if len({encode(fixture(family, n)) for n in seeds}) != len(seeds):
            raise ValueError(f"Repeated database in {family}")
    for task, (domain, _, _) in TASKS.items():
        counts = []
        for seed in seeds:
            data = fixture(task.split(".")[0], seed)
            want = expected(task, data)
            if execute_fixture(domain.schema, data, reference(task)) != want:
                raise ValueError(f"Oracle disagreement on {task} {seed}")
            counts.append(len(want))
        if not any(counts[:len(PUBLIC)]) or not any(counts[-len(AUDIT):]):
            raise ValueError(f"No positives in public or audit on {task}")
    return len(seeds) * len(TASKS)


def freeze():
    BASE.mkdir(exist_ok=True)
    if any(BASE.iterdir()):
        raise ValueError("Freeze requires an empty study directory")
    print("Validated reference cases", preflight())
    write_new(BASE / "lock.json", {"inputs": inputs(), "utc": datetime.now(timezone.utc).isoformat(),
              "python": platform.python_version(), "sqlite": sqlite3.sqlite_version})


def prompt(task):
    domain, question, _ = TASKS[task]
    return (f"SQLite schema:\n{domain.schema}\nReturn the IDs of registered {domain.parent} "
            f"for which {question} Ignore rows with an unregistered or NULL {domain.key}. "
            "Return unique integer IDs in one column, ascending order. Use one read-only SELECT, "
            "no WITH, no window functions. Allowed functions: COUNT, MIN, MAX, SUM, AVG, COALESCE, "
            "IFNULL. Return JSON with the single key sql.")


def failure(task, sql, seeds):
    domain = TASKS[task][0]
    for seed in seeds:
        data = fixture(task.split(".")[0], seed)
        got = execute_fixture(domain.schema, data, sql)
        want = expected(task, data)
        if got != want:
            return {"input_rows": data, "observed_ids": got, "expected_ids": want}
    return None


def feedback(task, draft):
    example = failure(task, draft, PUBLIC)
    if example is None:
        return None
    return (prompt(task) + "\nCorrect this full query using the first failing public example. "
            "Generalize beyond this input. A null observed result means invalid output. "
            "Use explicit table aliases and check duplicates and NULLs.\nCandidate:\n" + draft
            + "\nExample in schema column order:\n" + encode(example))


def plan():
    drafts = {}
    for source in MODELS:
        for task in TASKS:
            drafts[task, source] = yield (task, source, "draft", source, prompt(task))
    for (task, source), draft in drafts.items():
        text = feedback(task, draft)
        if text is not None:
            yield (task, source, "revision", MODELS[1], text)


def validate(row, spec):
    task, source, branch, model, text = spec
    required = dict(task=task, source_model=source, branch=branch, model=model,
                    digest=DIGESTS[model], prompt=text, prompt_hash=fingerprint(text),
                    options=OPTIONS, split="prospective")
    if any(row.get(k) != v for k, v in required.items()) or not isinstance(row.get("sql"), str):
        raise ValueError(f"Record mismatch for {task}, {source}, {branch}")
    if "error" in row and row["sql"]:
        raise ValueError("Errored call supplied a candidate")


def walk(rows):
    stream = plan()
    spec = next(stream)
    for row in rows:
        if spec is None:
            raise ValueError("Unexpected trailing records")
        validate(row, spec)
        try:
            spec = stream.send(row["sql"])
        except StopIteration:
            spec = None
    return stream, spec


def read_log(folder):
    return [json.loads(line) for line in (folder / "calls.jsonl").read_text(encoding="utf8").splitlines()]


def seal(folder, count):
    return {"calls": count, "log_sha256": checksum(folder / "calls.jsonl"),
            "lock_sha256": checksum(BASE / "lock.json")}


def collect(folder, port):
    verify_inputs()
    folder.mkdir(exist_ok=True, parents=True)
    if (folder / "seal.json").exists():
        raise ValueError("Collection is sealed. Use a fresh replication directory.")
    path = folder / "calls.jsonl"
    rows = read_log(folder) if path.exists() else []
    stream, spec = walk(rows)
    if spec is not None:
        with private_server(port), path.open("a", encoding="utf8", newline="\n") as out:
            while spec is not None:
                task, source, branch, model, text = spec
                try:
                    row = generate(port, model, text)
                except (OSError, TimeoutError, ValueError, KeyError) as exc:
                    row = dict(sql="", error=type(exc).__name__, model=model,
                               digest=DIGESTS[model], prompt_hash=fingerprint(text))
                row.update(task=task, source_model=source, branch=branch, prompt=text,
                           options=OPTIONS, split="prospective")
                validate(row, spec)
                out.write(encode(row) + "\n")
                out.flush()
                rows.append(row)
                print(len(rows), source, task, branch, row.get("wall_ms"), row.get("error", ""), flush=True)
                try:
                    spec = stream.send(row["sql"])
                except StopIteration:
                    spec = None
    if read_log(folder) != rows or walk(rows)[1] is not None:
        raise ValueError("Incomplete collection")
    write_new(folder / "seal.json", seal(folder, len(rows)))


def load(folder=BASE):
    verify_inputs()
    rows = read_log(folder)
    if read(folder / "seal.json") != seal(folder, len(rows)):
        raise ValueError("Collection hash mismatch")
    if walk(rows)[1] is not None:
        raise ValueError("Missing records")
    return {(r["task"], r["source_model"], r["branch"]): r["sql"] for r in rows}


def replay(index, task, source, rule, budget=2):
    return decide(index[task, source, "draft"], lambda: index[task, source, "revision"],
                  parent=TASKS[task][0].parent, rule=rule, budget=budget,
                  public_ok=lambda q: failure(task, q, PUBLIC) is None,
                  gate_ok=lambda q: failure(task, q, GATE) is None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    action = p.add_mutually_exclusive_group()
    action.add_argument("--freeze", action="store_true")
    action.add_argument("--collect", action="store_true")
    action.add_argument("--preflight", action="store_true")
    action.add_argument("--task", choices=TASKS, default=next(iter(TASKS)))
    p.add_argument("--source", choices=MODELS, default=MODELS[0])
    p.add_argument("--rule", choices=RULES, default="registered")
    p.add_argument("--budget", type=int, choices=(1, 2), default=2)
    p.add_argument("--port", type=int, default=21640)
    p.add_argument("--replicate", type=int, help="Independent log number under runtime")
    args = p.parse_args()
    folder = BASE if args.replicate is None else ROOT / "runtime" / f"replica-{args.replicate}"
    if args.freeze:
        freeze()
    elif args.collect:
        collect(folder, args.port)
    elif args.preflight:
        print("Validated reference cases", preflight())
    else:
        result = replay(load(folder), args.task, args.source, args.rule, args.budget)
        print(json.dumps({"mode": "replay", "task": args.task, "source": args.source,
                          "rule": args.rule, **result}, indent=2))


if __name__ == "__main__":
    main()
