"""One-time reconciliation of an interrupted attempt. Never retry or infer a response."""
from contextlib import closing
import json
import sqlite3
import socket
import time
import router4_panel as p
from router4_eval import LOCK


def reconcile():
    jobs=p.jobs(*p.check())
    if p.base.digest(p.base.read(p.OUT/"panel.json"))!=LOCK:
        raise ValueError("Unexpected run")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",21871))
        with closing(sqlite3.connect(p.DB)) as db:
            saved=p.collector.saved(db,jobs)
            if (len(saved)!=298 or db.execute("SELECT seq FROM pending").fetchall()!=[(298,)]
                or time.time()-saved[-1]["finished"]<3600):
                raise ValueError("Only applicable to the stopped collector with one pending attempt")
            snapshot=p.RUN/"interrupted-298.sqlite"
            if snapshot.exists():
                raise FileExistsError(snapshot)
            with closing(sqlite3.connect(snapshot)) as archive:
                db.backup(archive)
            task,model,prompt=jobs[298]
            item=dict(model=model,digest=p.study.models.DIGESTS[model],prompt_hash=p.study.models.fingerprint(prompt),
                      sql="",reason="interrupted_no_recorded_response",response_hash=None,
                      input_tokens=None,output_tokens=0,wall_ms=0,load_ms=0,decode_ms=0,
                      context_limit=False,finished=None,telemetry_missing=True)
            event=dict(panel=LOCK,seq=298,model=model,task=task,snapshot_hash=p.intake.digest(snapshot),
                       disposition="Charge one unusable opinion. No retry. Telemetry unknown. Numeric zeros are accounting placeholders.",
                       saved=298,remaining=101,reconciled=time.time())
            p.base.save(p.OUT/"interruption.json",event)
            body=json.dumps(item,sort_keys=True)
            with db:
                db.execute("INSERT INTO calls VALUES (?,?,?,?)",(298,task,body,p.study.models.fingerprint(body)))
                if db.execute("DELETE FROM pending WHERE seq=298").rowcount!=1:
                    raise ValueError("Pending entry changed")
            print("Preserved isolated snapshot and charged interrupted opinion",task)


if __name__=="__main__":
    reconcile()
