"""Local RelayRank application. Run python studio.py and open http://127.0.0.1:8787."""
import argparse
import copy
import csv
import hmac
import json
import logging
import secrets
import shutil
import sqlite3
import subprocess
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, nullcontext
from datetime import datetime, timezone

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

import relay
from models import ROOT, MODELS, private_server
from catalog import QUESTIONS, SCHEMAS
from week1 import evidence
from telemetry import Monitor
from export_dashboard import dashboard_data
from journal_view import journal, intake, experiment

WEB=ROOT/"web"
RUNTIME=ROOT/"runtime"
LOG=logging.getLogger("uvicorn.error")


class RunSpec(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True,allow_inf_nan=False)
    task:str=Field(max_length=64)
    first:str=Field(default=MODELS[1],max_length=40)
    policy:str=Field(default="diagnostic",max_length=30)
    live:bool=False
    calls:int=Field(default=2,ge=1,le=2)
    strict:bool=True
    deadline_s:int=Field(default=420,ge=1,le=600)
    harm:float=Field(default=2,ge=0,le=100)
    price:float=Field(default=0,ge=0,le=100)
    repair_s:float=Field(default=0,ge=0,le=600)
    switch_s:float=Field(default=0,ge=0,le=600)


class History:
    """One active episode. Keep a bounded local history and persist only terminal states."""
    def __init__(self,path):
        self.db=sqlite3.connect(path,check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS episodes(id TEXT PRIMARY KEY, body TEXT NOT NULL)")
        self.lock=threading.RLock()
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix="routing")
        self.current=None
        self.unsaved={}
        self.monitor=Monitor()
        self.stop=threading.Event()

    def submit(self,spec):
        if spec.task not in QUESTIONS or spec.first not in MODELS or spec.policy not in relay.OPTIONS:
            raise HTTPException(422,"Choose a registered task, model and policy.")
        with self.lock:
            if self.current:
                raise HTTPException(409,"An episode is already running.")
            uid=uuid.uuid4().hex
            self.stop.clear()
            self.current=dict(id=uid,settings=spec.model_dump(),status="running",events=[],
                              started=datetime.now(timezone.utc).isoformat(),duration_ms=0)
            self.pool.submit(self._run,self.current)
            return uid

    def _run(self,item):
        start=time.monotonic()
        def stamp():
            return round((time.monotonic()-start)*1000,2)
        def event(kind,values):
            with self.lock:
                item["events"].append(dict(kind=kind,ms=stamp(),**values))
        config=dict(item["settings"])
        live=config.pop("live")
        port=21618 if live else None
        result=None
        status="failed"
        message=""
        try:
            event("start",{"mode":"live" if live else "replay"})
            with (private_server(port) if live else nullcontext()):
                config["deadline_s"]-=time.monotonic()-start
                if config["deadline_s"]<=0:
                    raise TimeoutError
                result=relay.run(**config,port=port,observe=event,cancelled=self.stop.is_set)
                event("finish",{"state":result["state"]})
            status=result["state"]
            message=result.get("reason","")
        except InterruptedError:
            status="cancelled"
        except TimeoutError:
            status="abstain"
            message="Deadline reached."
        except (RuntimeError,OSError,KeyError,ValueError) as exc:
            LOG.warning("Episode %s failed (%s)",item["id"],type(exc).__name__)
            message=("Check Ollama, both pinned model versions and private port 21618. Replay is available."
                     if live else "Replay data incomplete. Check the project files.")
        except Exception:
            LOG.exception("Routing error")
            message="An unexpected error stopped this episode."
        finally:
            with self.lock:
                if self.stop.is_set() or status=="cancelled":
                    status,message,result="cancelled","Cancelled. No answer released.",None
                item.update(status=status,result=result,message=message,duration_ms=stamp())
                attempts=sum(e["kind"]=="generate" for e in item["events"])
                try:
                    with self.db:
                        self.db.execute("INSERT INTO episodes VALUES (?,?)",(item["id"],json.dumps(item)))
                        self.db.execute("DELETE FROM episodes WHERE rowid NOT IN (SELECT rowid FROM episodes ORDER BY rowid DESC LIMIT 100)")
                except sqlite3.Error as exc:
                    LOG.warning("Could not save episode %s (%s)",item["id"],type(exc).__name__)
                    # A failed write must leave a pollable terminal state without releasing a query.
                    item.update(status="failed",result=None,events=[],
                                message="History write failed. No answer released. Check storage and retry.")
                    self.unsaved[item["id"]]=item
                    if len(self.unsaved)>100:
                        del self.unsaved[next(iter(self.unsaved))]
                finally:
                    self.monitor.record("live" if live else "replay",item["status"],attempts)
                    self.current=None

    def lookup(self,uid):
        with self.lock:
            if self.current and self.current["id"]==uid:
                return copy.deepcopy(self.current)
            if uid in self.unsaved:
                return copy.deepcopy(self.unsaved[uid])
            row=self.db.execute("SELECT body FROM episodes WHERE id=?",(uid,)).fetchone()
            if row:
                return json.loads(row[0])
            raise HTTPException(404,"Run unavailable.")

    def history(self):
        with self.lock:
            items=[json.loads(x[0]) for x in self.db.execute("SELECT body FROM episodes ORDER BY rowid DESC LIMIT 100")]
            items.extend(self.unsaved.values())
            items=sorted(items,key=lambda row:row["started"],reverse=True)[:100]
            if self.current:
                items.insert(0,self.current)
            return [{k:v[k] for k in ["id","started","settings","status","duration_ms"]} for v in items]

    def cancel(self,uid):
        with self.lock:
            if self.current and self.current["id"]==uid:
                self.stop.set()
                self.current["status"]="cancelling"
                return {"ok":True}
            raise HTTPException(409,"Run is already complete.")

    def close(self):
        self.stop.set()
        self.pool.shutdown(wait=True)
        self.db.close()


class Gpu:
    def __init__(self):
        self.samples=[]
        self.lock=threading.Lock()
        self.last=0
        self.card=None
        self.program=shutil.which("nvidia-smi")

    def snapshot(self):
        with self.lock:
            if self.program and time.monotonic()-self.last>=1.9:
                try:
                    cmd=[self.program,"--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu","--format=csv,noheader,nounits"]
                    raw=subprocess.check_output(cmd,timeout=3,text=True,stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                    name,load,used,total,temp=next(csv.reader(raw.splitlines(),skipinitialspace=True))
                    self.card=dict(name=name,load=int(load),used=int(used),total=int(total),temp=round(float(temp)))
                    self.samples=(self.samples+[dict(t=time.time(),load=int(load),used=int(used))])[-35:]
                except (OSError,ValueError,subprocess.SubprocessError,StopIteration):
                    self.card=None
                self.last=time.monotonic()
            return {"card":self.card,"samples":self.samples}


def create_app(path=None):
    if path is None:
        RUNTIME.mkdir(exist_ok=True)
        path=RUNTIME/"history.db"
    ledger=History(path)
    gpu=Gpu()
    key=secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifespan(app):
        yield
        ledger.close()

    app=FastAPI(lifespan=lifespan,openapi_url=None,docs_url=None,redoc_url=None)
    app.state.ledger=ledger
    ledger.monitor.attach(app,"/api/metrics",lambda: 0)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1"])

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        # Avoid echoing untrusted or non-JSON input such as NaN into an error body.
        return JSONResponse({"detail":"Review the run settings and numeric limits."},status_code=422)

    @app.middleware("http")
    async def local_only(request:Request,call_next):
        if request.headers.get("sec-fetch-site")=="cross-site" and request.url.path.startswith("/api/"):
            return JSONResponse({"detail":"Open this app directly."},status_code=403)
        if request.method=="POST":
            if not hmac.compare_digest(key.encode(),request.headers.get("X-Relay-Key","").encode()):
                return JSONResponse({"detail":"Refresh the app and try again."},status_code=403)
            origin=request.headers.get("origin")
            if origin and origin!=str(request.base_url).rstrip("/"):
                return JSONResponse({"detail":"Unexpected origin."},status_code=403)
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers["Referrer-Policy"]="no-referrer"
        response.headers["Content-Security-Policy"]="default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        return response

    @app.get("/")
    def index():
        return FileResponse(WEB/"index.html")

    @app.get("/assets/{name}")
    def asset(name:str):
        if name not in ("app.js","studio.css","workshop.js","ranking.js","mark.svg","walkthrough.mp4","dashboard.js","dashboard.css","journal.js","journal.css"):
            raise HTTPException(404)
        return FileResponse(WEB/name)

    @app.get("/healthz")
    def health():
        with ledger.lock:
            ledger.db.execute("SELECT 1 FROM episodes LIMIT 1").fetchone()
        return {"status":"ok","version":4}

    @app.get("/api/research")
    def research():
        return dict(journal(ROOT),intake=intake(ROOT))

    @app.get("/api/experiment")
    def experiment_status():
        return dict(experiment(ROOT), gpu=gpu.snapshot()["card"])

    @app.get("/api/operations")
    def operations():
        return dict(ledger.monitor.summary(),active=ledger.current is not None)

    @app.get("/api/week4")
    def week4_data():
        return dashboard_data()

    @app.get("/api/setup")
    def setup():
        return dict(key=key,tasks=QUESTIONS,schemas=SCHEMAS,models=MODELS,policies=relay.OPTIONS,
                    ollama=bool(shutil.which("ollama")))

    @app.get("/api/workshop")
    def workshop():
        chapters=(ROOT/"LESSONS.md").read_text(encoding="utf8").split("\n## ")[1:]
        return dict(week=evidence(),quiz=json.loads((ROOT/"quiz.json").read_text(encoding="utf8")),
                    chapters=[c.partition("\n")[2].strip().split("\n\n") for c in chapters],
                    plan=json.loads((ROOT/"plan.json").read_text(encoding="utf8")),
                    script=json.loads((WEB/"script.json").read_text(encoding="utf8")))

    @app.get("/api/week2")
    def ranking_lab():
        return json.loads((ROOT/"results"/"week2.json").read_text(encoding="utf8"))

    @app.get("/api/benchmark")
    def metrics():
        return {k:v["metrics"] for k,v in ranking_lab()["comparison"].items()}

    @app.get("/api/gpu")
    def hardware():
        return gpu.snapshot()

    @app.get("/api/runs")
    def recent():
        return ledger.history()

    @app.post("/api/runs",status_code=202)
    def submit(body:RunSpec):
        return dict(id=ledger.submit(body))

    @app.get("/api/runs/{uid}")
    def show(uid:str):
        return ledger.lookup(uid)

    @app.post("/api/runs/{uid}/cancel")
    def stop(uid:str):
        return ledger.cancel(uid)

    return app


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=8787)
    parser.add_argument("--open",action="store_true")
    args=parser.parse_args()
    if args.open:
        import webbrowser
        threading.Timer(1.8,webbrowser.open,args=[f"http://127.0.0.1:{args.port}/"]).start()
    uvicorn.run(create_app(),host="127.0.0.1",port=args.port,access_log=False)
