"""Local session journal. Only allowlisted project evidence enters the log."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import time

IST = timezone(timedelta(hours=5, minutes=30))
LOG = Path("runtime/research")
CHECKS = {
    "suite": ["-m", "unittest", "discover"],
    "mastery": ["mastery.py"],
    "external": ["external_eval.py", "check"],
    "routing": ["route_study.py", "check"],
}
EXTRA = ("contract/robust.json", "contract/signed.json", "relations/comparison.json",
         "relations/paired.json", "router_v1/strict.json", "router_v1/projection.json")
HOOK = (b"#!/usr/bin/python\n" if os.name == "nt" else b"#!/usr/bin/env python3\n") + b"""\
# RelayRank local journal v1. Only the main checkout owns this recorder.
from pathlib import Path
import subprocess, sys
recorder = Path(".git/hooks/relayrank_journal.py")
if recorder.is_file():
    if subprocess.call([sys.executable, "-I", str(recorder), "close", "--commit"]):
        print("RelayRank journal failed. Run python research_log.py close", file=sys.stderr)
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)


def install(root):
    """Do not shadow another hook or execute branch code on commit."""
    if not (root/".git").is_dir() or git(root, "config", "--get", "core.hooksPath").returncode != 1:
        raise ValueError("Need a normal checkout with the default Git hooks directory")
    hooks = root/".git/hooks"
    hooks.mkdir(exist_ok=True)
    hook, recorder = hooks/"post-commit", hooks/"relayrank_journal.py"
    if hook.is_symlink() or recorder.is_symlink() or (hook.exists() and hook.read_bytes() != HOOK):
        raise ValueError("Existing post-commit hook preserved")
    if recorder.exists() and not hook.exists():
        raise ValueError("Existing recorder preserved")
    replace(recorder, Path(__file__).read_bytes())
    if not hook.exists():
        with hook.open("xb") as f:
            f.write(HOOK)
    hook.chmod(0o755)
    print("Installed local post-commit recorder")


def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        name = Path(f.name)
        f.write(data)
    try:
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def counts(d):
    n = d.get("n", d.get("starts"))
    m = d.get("matched", d.get("verified"))
    w = d.get("mismatched", d.get("wrong"))
    h = d.get("withheld", d.get("abstain"))
    c = d["calls"]
    if (any(type(x) is not int or x < 0 for x in (n, m, w, h, c))
            or not n or n != m + w + h):
        raise ValueError("Invalid count")
    return [m, w, h, c]


def extract(name, data):
    """Read numeric summaries only. Never ingest free-form text, SQL or examples."""
    groups = {}
    status = ""
    if name.endswith("/strict.json"):
        groups["starts"] = {k:v["metrics"] for k,v in data.items()}
    elif name.endswith("/projection.json"):
        for cohort in ("train", "test"):
            r = data[cohort]
            groups[cohort] = {}
            for phase in ("before", "after"):
                m = r["matches_"+phase]
                groups[cohort][phase] = dict(n=r["n"], matched=m, wrong=r["released"]-m,
                    withheld=r["n"]-r["released"], calls=r["calls"])
        status = "Post-hoc column ordering"
    elif name.startswith("relations/"):
        groups["starts"] = data["arms"]["summary"]
    elif name == "contract/signed.json":
        groups = {k:data["summary"][k] for k in ("original", "guarded")}
    elif name == "contract/robust.json":
        groups["starts"] = data["summary"]
    elif name == "external/report.json":
        groups = {key:data["summary"][key]["all"] for key in ("spider", "bird")}
        if groups["spider"].keys() != groups["bird"].keys():
            raise ValueError("Inconsistent methods")
        groups["all"] = {k:{metric:sum(groups[src][k][metric] for src in ("spider","bird"))
                          for metric in ("n","matched","wrong","withheld","calls")}
                         for k in groups["spider"]}
    else:
        groups["all"] = data["summary"]["all"]
        for source in ("spider","bird","development","extension"):
            if source in data["summary"]:
                groups[source] = data["summary"][source]
        meta = data.get("tabpfn", {})
        if meta:
            if meta.get("status") == "measured":
                if "tabpfn" not in groups["all"] or not re.fullmatch("[a-f0-9]{64}",meta.get("sha256","")):
                    raise ValueError("Missing classifier provenance")
                status = "TabPFN reported with checkpoint digest"
            elif meta.get("status") == "unavailable" and "tabpfn" not in groups["all"]:
                status = "TabPFN unavailable"
            else:
                raise ValueError("Inconsistent classifier status")
    metrics = {}
    for group, methods in groups.items():
        if not methods:
            raise ValueError("Empty methods")
        for key, values in methods.items():
            if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,50}",key):
                raise ValueError("Unexpected method name")
            metrics[group+"/"+key] = counts(values)
    if name=="router_v5/report.json":
        if set(groups)!={"all","development","extension"} or any(set(g)!=set(groups["all"]) for g in groups.values()):
            raise ValueError("Inconsistent study waves")
        for k in groups["all"]:
            if [a+b for a,b in zip(metrics["development/"+k],metrics["extension/"+k])]!=metrics["all/"+k]:
                raise ValueError("Wave totals disagree")
    if {"all","spider","bird"} <= groups.keys():
        for k in groups["all"]:
            total = [a+b for a,b in zip(metrics["spider/"+k], metrics["bird/"+k])]
            if total != metrics["all/"+k]:
                raise ValueError("Source totals disagree")
    return dict(status=status, metrics=metrics)


def evidence(root):
    base = root/"results"
    reports = {}
    if base.is_symlink():
        return reports
    paths = {base/p for p in EXTRA}
    for pattern in ("*/report.json", "*/pfn_report.json"):
        paths.update(p for p in base.glob(pattern)
                     if re.fullmatch(r"(?:router_v[0-9]+|external|study_[a-zA-Z0-9_-]+)", p.parent.name))
    for p in sorted(paths):
        if p.is_symlink() or p.parent.is_symlink() or not p.is_file():
            continue
        name = p.relative_to(base).as_posix()
        raw = p.read_bytes()
        try:
            summary = extract(name, json.loads(raw))
        except (ValueError, TypeError, AttributeError, KeyError, IndexError):
            summary = dict(status="Invalid report. Review required.", metrics={})
        reports[name] = dict(digest=sha(raw), **summary)
    return reports


def snapshot(root):
    head = "uncommitted"
    if (root/".git").exists():
        rev = git(root, "rev-parse", "--verify", "HEAD")
        if rev.returncode == 0:
            head = rev.stdout.decode().strip()
    # Hash the project working files, never the contents of runtime or raw datasets.
    files = {}
    for pattern in ("*.py","*.md","*.cjs","requirements*.txt","docs/**/*.tex","docs/**/*.md",
                    "experiments/**/*.py","experiments/**/*.md","tests/**/*.py","tests/**/*.cjs",
                    ".github/workflows/*.yml","web/*.js","web/*.html","web/*.css"):
        for p in root.glob(pattern):
            if p.is_file() and not p.is_symlink() and not p.parent.is_symlink():
                files[p.relative_to(root).as_posix()] = sha(p.read_bytes())
    return dict(head=head, files=files, reports=evidence(root))


def changes(before, after):
    return sorted(k for k in set(before)|set(after) if before.get(k) != after.get(k))


def findings(report):
    metrics = report["metrics"]
    lines = []
    if report["status"]:
        lines.append(report["status"])
    for key, (m,w,h,c) in metrics.items():
        if not m+w:
            lines.append(f"**{key}** withheld all {h}. Risk undefined.")
    if "all/adaptive" in metrics and "all/agreement" in metrics:
        a,b = metrics["all/adaptive"], metrics["all/agreement"]
        if sum(a[:3]) == sum(b[:3]):
            lines.append(f"Adaptive vs agreement, {a[0]-b[0]:+d} matches, "
                         f"{a[1]-b[1]:+d} mismatches, {a[3]-b[3]:+d} calls.")
    return lines


def render(rows):
    lines = ["# RelayRank local journal", "",
             "Automatic working-tree snapshots in India time. The revision identifies HEAD only. "
             "Reports are numeric summaries, not independent evaluations. "
             "External and router v1 results use generated rows. Preserve failures and missing measurements.",
             "", "## Current evidence", ""]
    current = rows[-1]["state"]["reports"] if rows else {}
    for name, doc in current.items():
        lines += [f"### {name}", "", *findings(doc), ""]
        if not doc["metrics"]:
            continue
        lines += ["| Group / method | Match | Wrong | Held | Calls | Coverage | Risk | Yield |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for key, (m,w,h,c) in doc["metrics"].items():
            n = m+w+h
            risk = f"{w/(m+w):.2%}" if m+w else "Undefined"
            lines.append(f"| {key} | {m} | {w} | {h} | {c} | {(m+w)/n:.2%} | {risk} | {m/n:.2%} |")
        lines.append("")
    lines += ["## Session history", ""]
    for i in reversed(range(len(rows))):
        event = rows[i]
        state = event["state"]
        prev = rows[i-1]["state"] if i else {}
        diff = changes(prev.get("files", {}), state["files"])
        checks = ", ".join(f"{k} {v}" for k,v in event["checks"].items()) or "not run by recorder"
        lines += [f"### {event['at']} · {event['trigger']} · {state['head'][:12]}", "",
                  f"{len(diff)} monitored files changed since the preceding snapshot. Checks {checks}.",""]
        if diff and i:
            lines += [", ".join("`"+p+"`" for p in diff if re.fullmatch(r"[\w./-]+",p)), ""]
        old = prev.get("reports", {})
        for name in changes(old,state["reports"]):
            new = state["reports"].get(name)
            if not new:
                lines.append(f"- **Missing** {name}. Earlier evidence retained.")
                continue
            label = "Changed in place, review provenance" if name in old else "First recorded"
            lines.append(f"- {label} · {name} · {new['digest'][:12]}")
            lines.extend("  - "+s for s in findings(new))
            if name in old:
                for key in changes(old[name]["metrics"],new["metrics"]):
                    a,b = (r["metrics"].get(key) for r in (old[name],new))
                    lines.append(f"  - {key} [match, wrong, held, calls] {a} → {b}")
        lines.append("")
    return "\n".join(lines)+"\n"


def record(root, trigger="session", checks=None, refresh=False):
    directory = root/LOG
    directory.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(directory/"journal.sqlite",timeout=20)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)")
        db.execute("BEGIN IMMEDIATE")
        rows = [json.loads(r[0]) for r in db.execute("SELECT payload FROM events ORDER BY id")]
        added = False
        if not refresh:
            state = snapshot(root)
            if (not rows or state != rows[-1]["state"] or
                    (checks and checks != rows[-1]["checks"])):
                item = dict(at=datetime.now(IST).isoformat(timespec="seconds"), trigger=trigger,
                            state=state, checks=checks or {})
                db.execute("INSERT INTO events(payload) VALUES (?)", (json.dumps(item),))
                rows.append(item)
                added = True
        # Keep the durable event even if the Markdown view is temporarily locked.
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        rows = [json.loads(r[0]) for r in db.execute("SELECT payload FROM events ORDER BY id")]
        replace(directory/"HISTORY.md",render(rows).encode("utf-8"))
        db.commit()
        return added, len(rows)


def verify(root):
    checks = {}
    for name,args in CHECKS.items():
        ret = subprocess.run([sys.executable,*args],cwd=root)
        checks[name] = "pass" if ret.returncode == 0 else "FAIL"
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install","close","show","watch"))
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--commit", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--idle", type=int, default=300, help="seconds of quiet before recording")
    a = parser.parse_args()
    root = Path.cwd()
    if not (root/"research_log.py").is_file() or not (root/"AGENTS.md").is_file():
        if a.commit:
            return 0
        parser.error("Run from RelayRank root")
    if a.action == "install":
        install(root)
        return 0
    if a.action == "watch":
        if a.idle < 1:
            parser.error("Idle time must be positive")
        print("Watching project files in this terminal. Ctrl+C saves and stops.",flush=True)
        last, pending = None, None
        try:
            while True:
                state = snapshot(root)
                if state != last:
                    last, pending = state, time.monotonic()
                elif pending is not None and time.monotonic()-pending >= a.idle:
                    print("Idle snapshot",record(root,"idle"),flush=True)
                    pending = None
                time.sleep(min(15,a.idle))
        except KeyboardInterrupt:
            record(root,"watch exit")
            return 0
    checks = verify(root) if a.verify and a.action == "close" else {}
    added,n = record(root, "commit" if a.commit else "session", checks, refresh=a.action=="show")
    print("Recorded" if added else "No new event", n, "total.", LOG/"HISTORY.md")
    if a.action == "show":
        print((root/LOG/"HISTORY.md").read_text(encoding="utf-8").encode(
            sys.stdout.encoding or "utf-8", errors="replace").decode(sys.stdout.encoding or "utf-8"))
    return int("FAIL" in checks.values())


if __name__ == "__main__":
    raise SystemExit(main())
