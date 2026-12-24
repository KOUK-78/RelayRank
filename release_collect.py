"""Collect exactly two independent, pinned generations per included question."""
from contextlib import closing
import json
import sqlite3
import sys
import time

import models
import release_study as s

RUN = s.ROOT / "runtime/release1"
DB = RUN / "collection.sqlite"
STATUS = RUN / "progress.json"
LOCK_HASH = "51701db4ba5c2737f205e6d902ffd5d9115bc562bd80e81ce2c1dba34db49611"


def roster():
    if s.sha(s.LOCK.read_bytes()) != LOCK_HASH:
        raise ValueError("Unexpected study lock")
    versions = [sys.version.split()[0], sqlite3.sqlite_version, s.np.__version__]
    if versions != json.loads(s.LOCK.read_text())["versions"]:
        raise ValueError("Use the locked environment")
    rows = s.check()["rows"]
    public = {}
    for source in s.SOURCES:
        schemas = {}
        for task, name, q, evidence, _ in s.inputs(source):
            if name not in schemas:
                path = s.DATA / source / (name + ".sqlite")
                with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
                    db.execute("PRAGMA trusted_schema=OFF")
                    schemas[name] = s.card(db)
            public[task] = s.prompt(schemas[name], q, evidence)
    prompts = []
    for row in rows:
        if row["role"] in ("fit", "calibrate", "evaluate"):
            task = row["task"]
            if models.fingerprint(public[task]) != row["prompt"]:
                raise ValueError("Prompt drift")
            prompts.append((task, public[task]))
    if len(prompts) != 1565:
        raise ValueError("Roster drift")
    return [(task, model, text) for model in models.MODELS for task, text in prompts]


def saved(con, jobs):
    records = []
    for seq, key, body, checksum in con.execute("SELECT * FROM calls ORDER BY seq"):
        if seq != len(records) or seq >= len(jobs) or models.fingerprint(body) != checksum:
            raise ValueError("Damaged collection")
        task, model, prompt = jobs[seq]
        item = json.loads(body)
        if (key, item["model"], item["prompt_hash"], item["digest"]) != (
                task, model, models.fingerprint(prompt), models.DIGESTS[model]):
            raise ValueError("Wrong call identity")
        records.append(item)
    return records


def update(records, total, state):
    count = len(records)
    recent = [r["wall_ms"] for r in records[-60:] if r["load_ms"] < 1000]
    seconds = sum(recent)/len(recent)/1000 if len(recent) >= 3 else None
    info = dict(state=state, updated=time.time(), completed=count, total=total,
                model=models.MODELS[min(1, count//(total//2))], seconds_per_call=seconds,
                wall_seconds=round(sum(r["wall_ms"] for r in records)/1000, 2),
                empty=sum(not r["sql"] for r in records),
                input_tokens=sum(r["input_tokens"] or 0 for r in records),
                output_tokens=sum(r["output_tokens"] for r in records))
    tmp = STATUS.with_suffix(".new")
    try:
        tmp.write_text(json.dumps(info), encoding="utf8")
        tmp.replace(STATUS)
    except OSError:
        print("Progress snapshot unavailable", flush=True)


def collect(con, jobs, records, port):
    original = models.request
    for seq in range(len(records), len(jobs)):
        task, model, prompt = jobs[seq]
        meta = {}
        def logged(port, path, body=None, timeout=300):
            result = original(port, path, body, timeout=timeout)
            if path == "/api/generate":
                meta.update(response_hash=models.fingerprint(result["response"]),
                            input_tokens=result.get("prompt_eval_count"),
                            reason=result.get("done_reason"),
                            context_limit=result.get("prompt_eval_count", 0) >= models.OPTIONS["num_ctx"])
            return result
        with con:
            con.execute("INSERT INTO pending VALUES (?)", (seq,))
        models.request = logged
        try:
            result = models.generate(port, model, prompt)
        finally:
            models.request = original
        result.update(meta, finished=time.time())
        body = json.dumps(result, sort_keys=True)
        with con:
            con.execute("INSERT INTO calls VALUES (?,?,?,?)", (seq, task, body, models.fingerprint(body)))
            con.execute("DELETE FROM pending WHERE seq=?", (seq,))
        records.append(result)
        update(records, len(jobs), "running" if len(records)<len(jobs) else "generated")
        if len(records) % 50 == 0 or len(records) in (1, 1565, 3130):
            print(len(records), model, time.strftime("%H:%M:%S"), flush=True)


def main():
    jobs = roster()
    RUN.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(DB)) as con:
        con.execute("CREATE TABLE IF NOT EXISTS calls(seq INTEGER PRIMARY KEY, task TEXT, body TEXT, checksum TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS pending(seq INTEGER PRIMARY KEY CHECK(seq>=0))")
        records = saved(con, jobs)
        if con.execute("SELECT count(*) FROM pending").fetchone()[0]:
            raise RuntimeError("Active or uncertain attempt. Review before resuming.")
        if len(records) == len(jobs):
            return
        with models.private_server(21749):
            update(records, len(jobs), "running")
            try:
                collect(con, jobs, records, 21749)
            except BaseException:
                update(records, len(jobs), "interrupted")
                raise


if __name__ == "__main__":
    main()
