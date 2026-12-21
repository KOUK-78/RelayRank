"""One routing episode. All decisions use only information visible before the action."""
import json
import logging
import time
from uuid import uuid4

from models import ROOT, MODELS, generate, replay_index, fingerprint
from rank import rank
from store import PROFILES
from tasks import FIXTURES, check, prompt, revision_prompt


def choose(profile, base, seconds, cap):
    failed = any(c.verdict != "pass" for c in base)
    features = [2, int(failed), round(seconds, 1)]
    if cap == 1:
        return "verify_more", {}, features, "One-call limit"
    action = PROFILES[profile][1]
    if action != "rank":
        return action, {}, features, "Configured baseline"
    sample = json.loads((ROOT / "example.json").read_text(encoding="utf8"))
    arms = [arm for arm in sample["arms"] if arm != "verify_more" or not failed]
    observations = [dict(r, order=[a for a in r["order"] if a in arms]) for r in sample["rows"]]
    prediction = rank(arms, observations, features)
    return prediction["order"][0], prediction["votes"], features, "RPC demonstration using synthetic preferences"


class Engine:
    def __init__(self, store, port=None, first=MODELS[0]):
        self.store = store
        self.port = port
        self.first = first
        self.records = replay_index() if port is None else {}
        self.mode = "recorded" if port is None else "live"

    def decision(self, rid, action, reason, features=None, scores=None):
        did = uuid4().hex
        with self.store.transaction() as db:
            step = db.execute("SELECT COUNT(*) FROM decisions WHERE run_id=?", (rid,)).fetchone()[0]
            db.execute("""INSERT INTO decisions(decision_id,run_id,step,features_json,action,
                          scores_json,remaining_ms,reason) VALUES (?,?,?,?,?,?,?,?)""",
                       (did,rid,step,json.dumps(features or []),action,json.dumps(scores or {}),
                        self.store.remaining(rid)*1000,reason))
        return did

    def guard(self, rid):
        if self.store.get(rid)["cancel_requested"] or self.store.remaining(rid)<=0:
            raise TimeoutError("Budget exhausted or cancelled")

    def attempt(self, run, decision, ordinal, model, text):
        rid = run["run_id"]
        self.guard(rid)
        if ordinal > run["max_calls"]:
            raise RuntimeError("Call cap exceeded")
        aid = uuid4().hex
        with self.store.transaction() as db:
            enabled = db.execute("SELECT enabled FROM models WHERE model_id=?", (model,)).fetchone()
            if not enabled or not enabled[0]:
                raise PermissionError("Model disabled")
            db.execute("""INSERT INTO attempts(attempt_id,run_id,policy_id,decision_id,model_id,
                          ordinal,status) VALUES(?,?,?,?,?,?,'pending')""",
                       (aid,rid,run["policy_id"],decision,model,ordinal))
        start = time.monotonic()
        try:
            if self.port is None:
                record = self.records[model, fingerprint(text)]
            else:
                record = generate(self.port, model, text, self.store.remaining(rid))
            self.guard(rid)
            sql = record["sql"]
            with self.store.transaction() as db:
                db.execute("""UPDATE attempts SET status='complete',output_sha256=?,wall_ms=?,
                              load_ms=?,decode_ms=?,output_tokens=? WHERE attempt_id=?""",
                           (fingerprint(sql),record["wall_ms"],record["load_ms"],
                            record["decode_ms"],record["output_tokens"],aid))
            return aid, sql
        except Exception as error:
            with self.store.transaction() as db:
                db.execute("UPDATE attempts SET status=?,wall_ms=? WHERE attempt_id=?",
                           ("timeout" if isinstance(error,TimeoutError) else "error",
                            (time.monotonic()-start)*1000,aid))
            raise

    def inspect(self, task, aid, sql, extra=False):
        checks = check(task, sql, extra=extra)
        with self.store.transaction() as db:
            db.executemany("INSERT INTO checks VALUES(?,?,?,?,?)", [
                (aid,c.check_id,c.verdict,c.diagnostic_code,c.elapsed_ms) for c in checks])
        return checks

    def execute(self, rid):
        run = self.store.claim(rid)
        if run is None:
            return self.store.get(rid)
        try:
            self.guard(rid)
            task = run["task_id"]
            did = self.decision(rid,"generate",f"{self.mode} | initial model {self.first}")
            aid, sql = self.attempt(run,did,1,self.first,prompt(task))
            checks = self.inspect(task,aid,sql)
            self.guard(rid)
            base = list(checks)
            extended = run["policy_id"] == "local.adaptive.v1"
            if extended:
                self.decision(rid, "verify_more", "Check the draft before spending another call")
                checks.extend(self.inspect(task, aid, sql, extra=True))
                failed = any(c.verdict != "pass" for c in checks)
                action = "switch" if failed and run["max_calls"] > 1 else None
                votes, features, reason = {}, [], "Draft failed public checks"
            else:
                action, votes, features, reason = choose(run["policy_id"],checks,
                                                         self.store.remaining(rid),run["max_calls"])
            if action:
                did = self.decision(rid,action,reason,features,votes)
            if action in ("repair","switch"):
                other = next(m for m in MODELS if m != self.first)
                model = other if action == "switch" else self.first
                # Hold the revision prompt fixed across experimental branches.
                text = revision_prompt(task,sql,base)
                aid, sql = self.attempt(run,did,2,model,text)
                checks = self.inspect(task,aid,sql)
                extended = False
            if not extended:
                checks.extend(self.inspect(task,aid,sql,extra=True))
            self.guard(rid)
            complete = len(checks)==4 and [c.check_id for c in checks]==[f[0] for f in FIXTURES]
            if complete and all(c.verdict=="pass" for c in checks):
                self.decision(rid,"accept","All four public fixtures passed")
                return self.store.finish(rid,"accepted","All four public fixtures passed",sql)
            failed = ", ".join(c.check_id for c in checks if c.verdict!="pass")
            self.decision(rid,"abstain","Public checks failed: "+failed)
            return self.store.finish(rid,"abstained","Check failed: "+failed)
        except PermissionError:
            self.decision(rid,"block","Model disabled")
            return self.store.finish(rid,"blocked","Model disabled")
        except TimeoutError:
            return self.store.finish(rid,"abstained","Timeout or cancellation")
        except Exception as error:
            logging.error("Run %s failed (%s)", rid, type(error).__name__)
            return self.store.finish(rid,"failed","Model unavailable or record missing. Check runtime and versions.")
