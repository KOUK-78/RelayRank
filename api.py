"""Authenticated, loopback-only demo service. Use one process per database."""
import hmac
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from threading import BoundedSemaphore, Lock
from typing import Literal

from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from models import MODELS, installed
from store import Fault, PROFILES
from tasks import QUESTIONS
from telemetry import Monitor

ID_PATTERN = r"[A-Za-z0-9_.:-]{1,96}"
REPLAY_LIMIT = 4


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Submit(Body):
    task_id: str = Field(pattern=f"^{ID_PATTERN}$")
    policy_id: str = Field(pattern=f"^{ID_PATTERN}$")
    budget_ms: int = Field(ge=100, le=300000)
    max_calls: int = Field(ge=1, le=2)


class Feedback(Body):
    verdict: Literal["useful", "incorrect", "uncertain"]


class Replay(Body):
    strict: bool = True
    task: str = Field(max_length=80)
    first: str = Field(default=MODELS[0],max_length=40)
    policy: str = Field(default="cautious",max_length=30)
    calls: int = Field(default=2,ge=1,le=2)
    harm: float = Field(default=2.0,ge=0,le=100)
    price: float = Field(default=0.0,ge=0,le=100)
    repair_s: float = Field(default=0.0,ge=0,le=600)
    switch_s: float = Field(default=0.0,ge=0,le=600)


def error_response(status, code, message):
    return JSONResponse({"code":code, "message":message, "retryable":status in (429,503)},
                        status_code=status)


def build(engine, token):
    if not token or not token.isascii() or not token.isprintable() or any(c.isspace() for c in token):
        raise ValueError("Require a nonempty visible ASCII access token without whitespace")
    store = engine.store
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="relay")
    replay_slots = BoundedSemaphore(REPLAY_LIMIT)

    @asynccontextmanager
    async def lifespan(app):
        yield
        pool.shutdown(wait=True)

    app = FastAPI(title="RelayRank", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    monitor=Monitor()

    # Keep a single executor job. Cancelling or expiring queued requests can
    # otherwise leave an unbounded backlog of no-op futures behind a slow model.
    dispatch = Lock()
    pending = {}
    draining = False
    mode = "live" if engine.port else "replay"

    def expire_waiters():
        # Caller holds dispatch. The worker removes its current ID before claim.
        for rid in list(pending):
            if not store.remaining(rid):
                row = store.finish(rid, "abstained", "deadline exceeded")
                del pending[rid]
                monitor.record(mode, row["state"], 0)

    def queue_depth():
        with dispatch:
            expire_waiters()
            return store.queue_depth()

    def drain():
        nonlocal draining
        while True:
            with dispatch:
                expire_waiters()
                if not pending:
                    draining = False
                    return
                rid = next(iter(pending))
                del pending[rid]
            try:
                row = engine.execute(rid)
            except Exception:
                row = store.finish(rid, "failed", "Unexpected worker failure")
            monitor.record(mode, row["state"], len(store.trace(rid)["attempts"]))

    @app.middleware("http")
    async def authorize(request:Request, call_next):
        incoming = request.headers.get("Authorization", "")
        if not hmac.compare_digest(incoming.encode(), ("Bearer "+token).encode()):
            return error_response(401, "unauthorized", "Invalid bearer token")
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    # Count failed authentication too. Only resolved route templates become labels.
    monitor.attach(app,"/metrics",queue_depth)

    @app.exception_handler(Fault)
    async def fault_handler(request, exc):
        return error_response(exc.status, exc.code, str(exc))

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request, exc):
        return error_response(422, "invalid", "Request does not match the API schema")

    @app.get("/health")
    def health():
        ready = False
        if engine.port:
            try:
                tags = installed(engine.port)
                ready = all(tags.get(m["tag"]) == m["digest"] for m in models())
            except (OSError, RuntimeError, KeyError, ValueError):
                pass
        return {"service":"ok" if ready or not engine.port else "degraded", "ollama_ready":ready,
                "python_isolated":False, "queue_depth":queue_depth()}

    @app.get("/v1/models")
    def models():
        with store.transaction() as db:
            return [dict(row, enabled=bool(row["enabled"])) for row in
                    db.execute("SELECT model_id,tag,digest,enabled FROM models ORDER BY model_id")]

    @app.get("/v1/tasks")
    def tasks():
        return [{"task_id":k,"kind":"sql","description":v,"public_check_id":"college.v1"}
                for k,v in QUESTIONS.items()]

    @app.get("/v1/policies")
    def policies():
        return [{"policy_id":k,"backend":v[0],"model_ids":[engine.first]+[m for m in MODELS if m!=engine.first]}
                for k,v in PROFILES.items()]

    @app.post("/v1/runs")
    def submit(body:Submit, idempotency_key:str=Header(default="")):
        nonlocal draining
        if not re.fullmatch(ID_PATTERN,idempotency_key):
            raise Fault(400,"invalid_key","Supply a valid Idempotency-Key")
        with dispatch:
            expire_waiters()
            row, created = store.submit(body.model_dump(), idempotency_key)
            if created:
                pending[row["run_id"]] = None
                if not draining:
                    pool.submit(drain)
                    draining = True
        return JSONResponse(row, status_code=202 if created else 200)

    @app.get("/v1/runs/{run_id}")
    def status(run_id:str):
        with dispatch:
            expire_waiters()
            return store.get(run_id)

    @app.get("/v1/runs/{run_id}/trace")
    def trace(run_id:str):
        return store.trace(run_id)

    @app.post("/v1/runs/{run_id}/cancel")
    def cancel(run_id:str):
        with dispatch:
            expire_waiters()
            row = store.cancel(run_id)
            if run_id in pending:
                del pending[run_id]
                monitor.record(mode, row["state"], 0)
        return JSONResponse(row, status_code=202 if row["state"]=="running" else 200)

    @app.put("/v1/runs/{run_id}/feedback/{feedback_id}")
    def feedback(run_id:str, feedback_id:str, body:Feedback):
        if not re.fullmatch(ID_PATTERN, feedback_id):
            raise Fault(422,"invalid","Invalid feedback ID")
        return store.feedback(run_id,feedback_id,body.verdict)

    @app.get("/v2/catalog")
    def catalog():
        from catalog import QUESTIONS as catalog_tasks
        from relay import OPTIONS
        return dict(tasks=catalog_tasks,policies=OPTIONS,sources=MODELS,mode="replay")

    @app.post("/v2/replay")
    def replay(body:Replay):
        from relay import run
        if not replay_slots.acquire(blocking=False):
            return error_response(429,"busy","Replay capacity reached. Retry later.")
        try:
            result=run(**body.model_dump())
            monitor.record("replay",result["state"],len(result["trace"]))
            return result
        except ValueError:
            return error_response(422,"invalid","Unknown catalog identifier or invalid parameter")
        except (KeyError, OSError):
            return error_response(503,"unavailable","Recorded data unavailable")
        finally:
            replay_slots.release()

    return app
