"""Extend the 50-schema archive with a prospectively selected second wave."""
from collections import defaultdict, Counter
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
import zipfile

import release_eval as base
import router4_panel as prev
from router4_panel import study, intake, prior, collector, jobs, digest, data_path

ROOT = study.ROOT
OUT = ROOT / "results/router_v5"
RUN = ROOT / "runtime/router_v5"
DB = RUN / "collection.sqlite"
FILES = ("experiments/v5/panel.py", "experiments/v5/policy.py", "experiments/v5/PLAN.md",
         "router4_panel.py", "router4_rule.py", "router4_eval.py", "router3_rule.py", "router3_pfn.py",
         "results/router_v4/panel.json", "results/router_v4/seal.json", "results/router_v4/report.json")


def lock():
    return dict(parent=prev.lock(), code={f: study.sha((ROOT/f).read_bytes().replace(b"\r\n", b"\n")) for f in FILES},
                checkpoint=prior.CHECKPOINT, train=base.read(prev.OUT/"panel.json")["train"])


def select():
    prev.check()
    wave1 = base.read(prev.OUT/"panel.json")["rows"]
    dev = base.read(study.RECORD/"split.json")["rows"]
    transfer = base.read(prior.OUT/"panel.json")["rows"]
    seen = {r["db"] for r in wave1 + dev + transfer} | set(prev.probe_cases.CASES)
    texts = {r["question"] for r in wave1 + dev + transfer}
    shapes = {r["shape"] for r in wave1 + dev}
    shapes.update(study.sha(study.template(sql).encode()) for *_,sql in prior.sources(False))
    for _, cases in prev.probe_cases.CASES.values():
        for q, sql in cases:
            texts.add(study.sha(" ".join(q.casefold().split()).encode()))
            shapes.add(study.sha(study.template(sql).encode()))
    groups = defaultdict(list)
    for i, r in enumerate(prev.inputs()):
        name = r["db_id"]
        h = study.sha(" ".join(r["question"].casefold().split()).encode())
        if name in seen or h in texts:
            continue
        shape = study.sha(study.template(r["query"]).encode())
        groups[name].append(dict(task=f"train:{i}", db=name, shape=shape, question=h,
                                 novel=shape not in shapes, text=r["question"]))
    archive = Path.home() / "Downloads/spider_data.zip"
    if intake.digest(archive) != base.read(study.RECORD/"spider.json")["archive_sha256"]:
        raise ValueError("Spider archive changed")
    rows, schemas, public, skips = [], {}, {}, {}
    with zipfile.ZipFile(archive) as z:
        for name in sorted(groups, key=digest):
            chosen = []
            for r in sorted(groups[name], key=lambda a:(not a["novel"], digest(a["task"]))):
                if r["question"] in texts or any(x["shape"] == r["shape"] or x["question"] == r["question"] for x in chosen):
                    continue
                chosen.append(r)
                if len(chosen) == 4:
                    break
            if len(chosen) < 4:
                skips[name] = "fewer than four patterns"
                continue
            item = intake.one(z, name+".sqlite")
            if item.file_size > 5_000_000:
                skips[name] = "size"
                continue
            # Share the read-only source cache. Copy helper rejects any differing bytes.
            intake.copy_member(z, item, data_path(name), 5_000_000)
            try:
                schema, hashes = prev.variants(name)
            except (sqlite3.Error, ValueError) as e:
                skips[name] = type(e).__name__ if isinstance(e, sqlite3.Error) else str(e)
                continue
            schemas[name] = hashes
            for r in chosen:
                q = r.pop("text")
                prompt = study.prompt(schema, q, "")
                public[r["task"]] = dict(question=q, prompt=prompt)
                rows.append(dict(r, prompt=study.sha(prompt.encode())))
                texts.add(r["question"])
            if len(schemas) == 50:
                break
    print("Selected",len(schemas),len(rows),"novel",sum(r["novel"] for r in rows),Counter(skips.values()),flush=True)
    if len(schemas)!=50 or len(rows)!=200:
        raise ValueError("Insufficient schemas")
    return dict(rows=rows, databases=schemas, skipped=skips, public=base.digest(public)), public


def check():
    prev.check()
    doc = base.read(OUT/"panel.json")
    public = base.read(RUN/"public.json")
    if any(doc[k]!=v for k,v in lock().items()) or base.digest(public)!=doc["public"]:
        raise ValueError("Panel drift")
    if base.digest(base.read(RUN/"train.json"))!=doc["train"]:
        raise ValueError("Training drift")
    old = base.read(prev.OUT/"panel.json")
    if set(doc["databases"]) & set(old["databases"]) or len(doc["databases"])!=50:
        raise ValueError("Schema overlap")
    if Counter(x["db"] for x in doc["rows"])!={k:4 for k in doc["databases"]}:
        raise ValueError("Sampling drift")
    for db, versions in doc["databases"].items():
        if len(set(versions.values()))!=5 or any(intake.digest(data_path(db,v))!=h for v,h in versions.items()):
            raise ValueError("Instance drift")
    for r in doc["rows"]:
        v = public[r["task"]]
        if set(v)!={"question","prompt"} or study.sha(v["prompt"].encode())!=r["prompt"]:
            raise ValueError("Unexpected generator fields")
    print("Wave 2",base.digest(doc),flush=True)
    return doc["rows"],public


def freeze():
    doc, public = select()
    base.save(RUN/"public.json",public)
    base.save(RUN/"train.json",base.read(prev.RUN/"train.json"))
    base.save(OUT/"panel.json",dict(doc,**lock()))
    check()


def collect():
    roster = jobs(*check())
    with closing(sqlite3.connect(DB)) as con:
        con.execute("CREATE TABLE IF NOT EXISTS calls(seq INTEGER PRIMARY KEY,task TEXT,body TEXT,checksum TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS pending(seq INTEGER PRIMARY KEY)")
        records = collector.saved(con,roster)
        if con.execute("SELECT count(*) FROM pending").fetchone()[0]:
            raise ValueError("Uncertain call, review before proceeding")
        if len(records)==len(roster):
            return
        old = collector.STATUS
        collector.STATUS = RUN/"progress.json"
        try:
            with study.models.private_server(21875):
                collector.collect(con,roster,records,21875)
        finally:
            collector.STATUS = old


if __name__=="__main__":
    {"freeze":freeze, "check":check, "collect":collect, "preview":select}[sys.argv[1]]()
