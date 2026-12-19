"""Transactional run ledger. A single worker owns generation for this local service."""
import json
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from threading import RLock
from uuid import uuid4

from models import DIGESTS, OPTIONS, ROOT, MODELS, fingerprint
from tasks import QUESTIONS, prompt, FIXTURES

PROFILES = {
    "local.fixed.v1": ("fixed", "verify_more"),
    "local.repair.v1": ("cascade", "repair"),
    "local.cascade.v1": ("cascade", "switch"),
    "local.adaptive.v1": ("adaptive", "switch_on_failure"),
    "local.rpc_demo.v1": ("rpc", "rank"),
}
RUN_FIELDS = "run_id,task_id,policy_id,state,wall_ms,answer,reason,cancel_requested"
ACTIVE = ("queued", "running")


class Fault(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code = status, code


def run_row(db, rid):
    row = db.execute(f"SELECT {RUN_FIELDS} FROM runs WHERE run_id=?", (rid,)).fetchone()
    if not row:
        raise Fault(404, "unknown_run", "No such run")
    return dict(row, cancel_requested=bool(row["cancel_requested"]))


class Store:
    def __init__(self, path=":memory:"):
        self.lock = RLock()
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            self.db.executescript((ROOT/"schema.sql").read_text(encoding="utf8"))
        elif version != 1:
            raise RuntimeError("Unexpected database version")
        self.deadlines = {}
        with self.transaction() as db:
            db.execute("UPDATE attempts SET status='interrupted' WHERE status='pending'")
            db.execute("""UPDATE runs SET state='interrupted',ended_at=CURRENT_TIMESTAMP,
                          reason='worker restarted' WHERE state IN ('queued','running')""")
            for tag, digest in DIGESTS.items():
                db.execute("INSERT OR IGNORE INTO models VALUES(?,?,?,?,1)",
                           (tag, tag, digest, json.dumps(OPTIONS)))
                saved = db.execute("SELECT digest FROM models WHERE model_id=?", (tag,)).fetchone()
                if not saved or saved[0] != digest:
                    raise RuntimeError("Model changed. Use a new experiment database.")
            for policy, (kind, action) in PROFILES.items():
                db.execute("INSERT OR IGNORE INTO policies(policy_id,backend,config_json) VALUES(?,?,?)",
                           (policy, kind, json.dumps({"next":action})))
                for position, model in enumerate(MODELS):
                    db.execute("INSERT OR IGNORE INTO policy_models VALUES(?,?,?)", (policy, model, position))
            for task in QUESTIONS:
                digest = fingerprint(prompt(task) + json.dumps(FIXTURES))
                db.execute("INSERT OR IGNORE INTO tasks VALUES(?,'sql','college','demo',?,'college.v1')",
                           (task,digest))
                if db.execute("SELECT bundle_sha256 FROM tasks WHERE task_id=?", (task,)).fetchone()[0] != digest:
                    raise RuntimeError("Fixture changed. Use a new task version or experiment database.")

    @contextmanager
    def transaction(self):
        with self.lock, self.db:
            yield self.db

    def queue_depth(self):
        with self.transaction() as db:
            return db.execute("SELECT COUNT(*) FROM runs WHERE state='queued'").fetchone()[0]

    def submit(self, spec, key):
        body_hash = fingerprint(json.dumps(spec, sort_keys=True))
        with self.transaction() as db:
            existing = db.execute("SELECT run_id,request_hash FROM runs WHERE idempotency_key=?", (key,)).fetchone()
            if existing:
                if existing["request_hash"] != body_hash:
                    raise Fault(409, "conflict", "Key already used for another body")
                return run_row(db, existing["run_id"]), False
            if spec["task_id"] not in QUESTIONS or spec["policy_id"] not in PROFILES:
                raise Fault(404, "unknown_profile", "Unknown task or policy")
            if db.execute("SELECT count(*) FROM runs WHERE state='queued'").fetchone()[0] >= 8:
                raise Fault(429, "busy", "Local queue full")
            rid = uuid4().hex
            start = time.monotonic()
            deadline = datetime.now(timezone.utc) + timedelta(milliseconds=spec["budget_ms"])
            db.execute("""INSERT INTO runs(run_id,idempotency_key,request_hash,task_id,policy_id,
                        budget_ms,max_calls,state,deadline_utc) VALUES(?,?,?,?,?,?,?,'queued',?)""",
                       (rid,key,body_hash,spec["task_id"],spec["policy_id"],spec["budget_ms"],
                        spec["max_calls"],deadline.isoformat()))
            self.deadlines[rid] = (start, start + spec["budget_ms"]/1000)
            return run_row(db,rid), True

    def remaining(self, rid):
        return max(0.0, self.deadlines[rid][1] - time.monotonic())

    def claim(self, rid):
        with self.transaction() as db:
            changed = db.execute("UPDATE runs SET state='running' WHERE run_id=? AND state='queued'", (rid,))
            if changed.rowcount:
                return dict(db.execute("SELECT * FROM runs WHERE run_id=?", (rid,)).fetchone())
            return None

    def get(self, rid):
        with self.transaction() as db:
            return run_row(db,rid)

    def finish(self, rid, state, reason, answer=None):
        with self.transaction() as db:
            current = run_row(db,rid)
            if current["state"] not in ACTIVE:
                return current
            if current["cancel_requested"]:
                state, reason = "cancelled", "cancelled by user"
            elif not self.remaining(rid):
                state, reason = "abstained", "deadline exceeded"
            wall = round((time.monotonic() - self.deadlines[rid][0])*1000, 3)
            db.execute("""UPDATE runs SET state=?,reason=?,answer=?,wall_ms=?,ended_at=CURRENT_TIMESTAMP
                          WHERE run_id=?""", (state,reason,answer if state=="accepted" else None,wall,rid))
            self.deadlines.pop(rid)
            return run_row(db,rid)

    def cancel(self, rid):
        with self.transaction() as db:
            row = run_row(db,rid)
            if row["state"] == "cancelled":
                return row
            if row["state"] not in ACTIVE:
                raise Fault(409, "complete", "Run already finished")
            db.execute("UPDATE runs SET cancel_requested=1 WHERE run_id=?", (rid,))
            if row["state"] == "queued":
                return self.finish(rid,"cancelled","cancelled in queue")
            return run_row(db,rid)

    def feedback(self, rid, fid, verdict):
        with self.transaction() as db:
            if run_row(db,rid)["state"] in ACTIVE:
                raise Fault(409,"active","Wait until the run has finished")
            db.execute("INSERT OR IGNORE INTO feedback(run_id,feedback_id,verdict) VALUES(?,?,?)",
                       (rid,fid,verdict))
            saved = db.execute("SELECT verdict FROM feedback WHERE run_id=? AND feedback_id=?", (rid,fid))
            if saved.fetchone()[0] != verdict:
                raise Fault(409,"conflict","Feedback ID already recorded with a different verdict")
            return {"verdict":verdict}

    def trace(self, rid):
        with self.transaction() as db:
            run_row(db, rid)
            decisions = []
            for row in db.execute("""SELECT step,action,remaining_ms,reason,scores_json
                                  FROM decisions WHERE run_id=? ORDER BY step""",(rid,)):
                item = dict(row)
                item["scores"] = json.loads(item.pop("scores_json"))
                decisions.append(item)
            attempts = []
            for row in db.execute("""SELECT attempt_id,ordinal,model_id,status,load_ms,decode_ms,
                                    wall_ms,output_tokens FROM attempts WHERE run_id=? ORDER BY ordinal""",(rid,)):
                item = dict(row)
                checks = db.execute("""SELECT check_id,verdict,diagnostic_code,elapsed_ms FROM checks
                                       WHERE attempt_id=? ORDER BY rowid""",(item.pop("attempt_id"),))
                item["checks"] = [dict(c) for c in checks]
                attempts.append(item)
            return {"run_id":rid,"decisions":decisions,"attempts":attempts}
