"""Read-only, bounded projection of numeric research history for local Studio."""
from contextlib import closing
from datetime import datetime
import hashlib
import json
import math
import re
import sqlite3
import time

from research_log import CHECKS, LOG, EXTRA, evidence


def experiment(root, now=None):
    """Only allow aggregate telemetry across the private collection boundary."""
    folder = root / "runtime/release1"
    path = folder / "progress.json"
    now = time.time() if now is None else now
    try:
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()) or path.stat().st_size > 4096:
            return {"state":"unavailable"}
        data = json.loads(path.read_text(encoding="utf8"))
        fields = ("completed", "total", "input_tokens", "output_tokens", "empty")
        counts = {k:data[k] for k in fields}
        if any(type(v) is not int or not 0 <= v < 10**9 for v in counts.values()):
            raise ValueError
        n = counts["completed"]
        state, model = data["state"], data["model"]
        if not counts["empty"] <= n <= counts["total"] == 3130 or model not in ("qwen2:7b", "qwen3:8b"):
            raise ValueError
        if state not in ("running", "interrupted", "generated") or (state=="generated") != (n==3130):
            raise ValueError
        seconds = data["seconds_per_call"]
        for v in (data["updated"], data["wall_seconds"], seconds if seconds is not None else 0):
            if type(v) not in (float,int) or not math.isfinite(v) or not 0 <= v < 10**11:
                raise ValueError
        age = max(0,round(now-data["updated"]))
        if state == "running" and age > 330:
            state = "stale"
        if state == "generated":
            if (folder/"seal.json").is_file():
                state = "sealed"
            if (folder/"graded.json").is_file():
                state = "graded"
            if (folder/"audited.json").is_file():
                state = "audited"
        estimate = round((3130-n)*seconds) if state=="running" and seconds else None
        return dict(counts, state=state, age=age, model=model, wall_seconds=data["wall_seconds"],
                    seconds_per_call=seconds, eta_seconds=estimate)
    except FileNotFoundError:
        return {"state":"idle"}
    except (OSError, KeyError, TypeError, ValueError, OverflowError):
        return {"state":"unavailable"}


def intake(root):
    """Return counts only. This annotation describes the current checkout, not earlier snapshots."""
    folder=root/"results/release_study"
    if not (folder/"method.json").is_file():
        portable=root/"results/journal_summary.json"
        if portable.is_file() and not folder.exists():
            return json.loads(portable.read_text(encoding="utf8"))["intake"]
        return None
    try:
        lock=json.loads((folder/"method.json").read_text())
        for name,digest in lock["files"].items():
            path=(root/name).resolve()
            if not path.is_relative_to(root.resolve()) or path.suffix not in (".json",".md",".py"):
                raise ValueError("Unsafe lock path")
            if hashlib.sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()!=digest:
                raise ValueError("Changed inputs")
        parts=json.loads((folder/"split.json").read_text())["counts"]
        smoke=json.loads((folder/"references.json").read_text())["sources"]
        limits=json.loads((folder/"scoring.json").read_text())["sources"]
        return {key:dict(total=sum(parts[key].values()),heldout=int(parts[key]["evaluate"]),
                         ok=int(smoke[key]["counts"]["ok"]),
                         limited=int(limits[key]["by_role"].get("evaluate",0)))
                for key in ("spider","bird")}
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        return {"changed":True}


def reports_view(reports):
    out = {}
    for name, r in reports.items():
        if name not in EXTRA and not re.fullmatch(
            r"(?:router_v\d+|external|study_[A-Za-z0-9_-]+)/(?:pfn_)?report\.json", name):
            continue
        groups = {}
        for key, counts in r["metrics"].items():
            if not re.fullmatch(r"[\w.-]{1,50}/[\w.-]{1,50}",key):
                continue
            if not (isinstance(counts,list) and len(counts)==4 and
                    all(type(n) is int and 0<=n<10**9 for n in counts) and sum(counts[:3])):
                raise ValueError("Invalid observation")
            group,method = key.split("/")
            groups.setdefault(group,{})[method] = counts
        status = r.get("status")
        if status not in ("TabPFN unavailable","TabPFN reported with checkpoint digest",
                          "Post-hoc column ordering","Invalid report. Review required."):
            status = ""
        out[name] = dict(groups=groups,status=status)
    return out


def journal(root):
    path = root/LOG/"journal.sqlite"
    events = []
    if path.is_file() and not path.is_symlink():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                for idx, payload in db.execute("SELECT id,payload FROM events ORDER BY id DESC LIMIT 30"):
                    r = json.loads(payload)
                    at = datetime.fromisoformat(r["at"]).isoformat(timespec="seconds")
                    checks = {k:v for k,v in r["checks"].items() if k in CHECKS and v in ("pass","FAIL")}
                    trigger = r.get("trigger")
                    events.append(dict(id=int(idx),at=at,checks=checks,
                        trigger=trigger if trigger in ("session","commit","idle","watch exit") else "session",
                        reports=reports_view(r["state"]["reports"])))
        except (sqlite3.Error, OSError, ValueError, TypeError, KeyError, AttributeError):
            return {"mode":"unavailable","events":[]}
    if events:
        return {"mode":"journal","events":events}
    # A clean checkout has no private history. Show published summaries as a single undated view.
    reports=reports_view(evidence(root))
    portable=root/"results/journal_summary.json"
    if not reports and portable.is_file():
        saved=json.loads(portable.read_text(encoding="utf8"))
        reports=reports_view(saved["reports"])
    return {"mode":"files","events":[dict(id=0,at=None,trigger="files",checks={},reports=reports)]}
