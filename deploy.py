"""Run Studio and the authenticated API as one local release with one SQLite owner."""
import argparse
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import tempfile
from threading import Event, Thread
import time
import webbrowser

import httpx
import uvicorn

from api import build
from engine import Engine
from models import ROOT
from store import Store
from studio import create_app


@contextmanager
def listener(app,host,port):
    with socket.socket() as sock:
        if os.name=="nt":
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        sock.bind((host,port))
        endpoint=f"http://127.0.0.1:{sock.getsockname()[1]}"
        # A reset video connection on Windows can leave a proactor transport
        # attached at shutdown. These HTTP listeners only require socket I/O.
        loop="asyncio:SelectorEventLoop" if os.name=="nt" else "asyncio"
        server=uvicorn.Server(uvicorn.Config(app,access_log=False,log_level="warning",ws="none",
                                             proxy_headers=False,http="h11",loop=loop,
                                             timeout_graceful_shutdown=10))
        thread=Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            until=time.monotonic()+20
            while not server.started:
                if not thread.is_alive() or time.monotonic()>until:
                    raise RuntimeError("Service startup failed")
                time.sleep(.02)
            yield endpoint,thread
        finally:
            server.should_exit=True
            thread.join(30)
            if thread.is_alive():
                raise RuntimeError("Service shutdown timed out")


@contextmanager
def ownership(directory):
    # A second worker must never mark the first worker's active requests interrupted.
    with (directory/"server.lock").open("a+b") as f:
        if f.tell()==0:
            f.write(b"0")
            f.flush()
        f.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError("RelayRank already owns this runtime. Stop the other instance first.") from error
        yield


@contextmanager
def release(folder,ui_port=8794,api_port=8765,host="127.0.0.1",token=None):
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    with ownership(folder),ExitStack() as stack:
        token=token or secrets.token_urlsafe(32)
        db=Store(folder/"service.db")
        stack.callback(db.db.close)
        service=build(Engine(db),token)
        api,backend=stack.enter_context(listener(service,host,api_port))
        studio=create_app(folder/"history.db")
        ui,frontend=stack.enter_context(listener(studio,host,ui_port))
        yield ui,api,token,[backend,frontend]


def inspect(ui,api,token,exercise=False):
    headers={"Authorization":"Bearer "+token}
    with httpx.Client(trust_env=False,timeout=15) as c:
        def fetch(method,url,expected=200,**kwargs):
            response=c.request(method,url,**kwargs)
            if response.status_code!=expected:
                raise RuntimeError(f"Health check failed at {url} with HTTP {response.status_code}")
            return response
        if fetch("GET",ui+"/healthz").json().get("status")!="ok":
            raise RuntimeError("Studio history unavailable")
        fetch("GET",ui+"/")
        for asset in ("app.js","dashboard.js","dashboard.css","studio.css","ranking.js","workshop.js"):
            fetch("GET",ui+"/assets/"+asset)
        report=fetch("GET",ui+"/api/week4").json()
        fetch("GET",api+"/health",401)
        if fetch("GET",api+"/health",headers=headers).json().get("service")!="ok":
            raise RuntimeError("API reports a degraded state")
        fetch("GET",api+"/metrics",401)
        fetch("GET",api+"/metrics",headers=headers)
        if len(report["policies"])!=22 or report["comparison"]["matched"]!=528:
            raise RuntimeError("Benchmark report incomplete")
        states=[]
        if exercise:
            setup=fetch("GET",ui+"/api/setup").json()
            for spec in [e["spec"] for e in report["examples"]]+[dict(task="support.latest",policy="rpc")]:
                uid=fetch("POST",ui+"/api/runs",202,json=spec,
                          headers={"Origin":ui,"X-Relay-Key":setup["key"]}).json()["id"]
                deadline=time.monotonic()+30
                while True:
                    run=fetch("GET",ui+"/api/runs/"+uid).json()
                    if run["status"] not in ("running","cancelling"):
                        break
                    if time.monotonic()>deadline:
                        raise TimeoutError("Studio job timed out")
                    time.sleep(.02)
                states.append(run["status"])
                result=run["result"]
                if (not result or len(result["trace"])>spec.get("calls",2)
                        or bool(result["answer"])!=(run["status"]=="public_pass")):
                    raise RuntimeError("Unexpected call count or answer")
            if states!=["public_pass","abstain","abstain","public_pass"] or not run["result"]["decision"].get("ranking"):
                raise RuntimeError("Studio replay regression")
            fetch("GET",ui+"/api/workshop")
            fetch("GET",ui+"/api/week2")
            fetch("GET",ui+"/api/metrics")
            for example in report["examples"]:
                spec=example["spec"].copy()
                spec.pop("strict")  # Verify the default release gate as an API consumer.
                replay=fetch("POST",api+"/v2/replay",headers=headers,json=spec).json()
                if (replay["state"]!=example["state"] or replay.get("gate")!=example["gate"]
                        or replay["trace"]!=example["trace"]
                        or bool(replay["answer"])!=(example["state"]=="public_pass")):
                    raise RuntimeError("API replay regression")
        return dict(studio=ui,api=api,health="ok",authentication="401/200",scenarios=states)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    action=parser.add_mutually_exclusive_group()
    action.add_argument("--smoke",action="store_true",help="Check an isolated install and exit")
    action.add_argument("--open",action="store_true")
    action.add_argument("--probe",action="store_true",help="Check a running deployment")
    action.add_argument("--stop",action="store_true",help="Ask this local deployment to stop")
    parser.add_argument("--runtime-dir",type=Path,default=ROOT/"runtime")
    parser.add_argument("--ui-port",type=int,default=8794)
    parser.add_argument("--api-port",type=int,default=8765)
    args=parser.parse_args()
    directory=args.runtime_dir
    secret=directory/"api.token"
    stop_file=directory/"shutdown.request"
    configured=os.getenv("RELAY_TOKEN")
    if args.probe or args.stop:
        if not configured and not secret.is_file():
            parser.error("No running deployment found in this runtime directory.")
        try:
            inspect(f"http://127.0.0.1:{args.ui_port}",f"http://127.0.0.1:{args.api_port}",
                    configured or secret.read_text(encoding="ascii"))
        except (OSError, httpx.HTTPError, RuntimeError, ValueError, KeyError):
            parser.error("Could not verify the deployment. Check both ports, the runtime directory and the token.")
        if args.stop:
            stop_file.touch(mode=0o600)
            print("Shutdown requested. A live model call may take time to finish.")
            return
        print("Ready")
        return
    if args.smoke:
        with tempfile.TemporaryDirectory() as tmp, release(Path(tmp),0,0) as (ui,api,token,_):
            result=inspect(ui,api,token,True)
            print("Clean deployment smoke passed.",result["authentication"],result["scenarios"])
        return
    stopped=Event()
    for sig in [signal.SIGTERM,signal.SIGINT]:
        signal.signal(sig,lambda *_:stopped.set())
    host="0.0.0.0" if os.getenv("RELAY_IN_CONTAINER")=="1" else "127.0.0.1"
    with release(directory,args.ui_port,args.api_port,host,configured) as (ui,api,token,threads):
        try:
            stop_file.unlink(missing_ok=True)
            if not configured:
                temp=secret.with_suffix(".new")
                with os.fdopen(os.open(temp,os.O_CREAT|os.O_WRONLY|os.O_TRUNC,0o600),"w",encoding="ascii") as f:
                    f.write(token)
                temp.replace(secret)
            print(json.dumps(inspect(ui,api,token)),flush=True)
            if args.open:
                webbrowser.open(ui)
            while not stopped.wait(1):
                if stop_file.is_file():
                    break
                if not all(t.is_alive() for t in threads):
                    raise RuntimeError("Service stopped unexpectedly")
        finally:
            stop_file.unlink(missing_ok=True)
            if not configured:
                secret.unlink(missing_ok=True)


if __name__=="__main__":
    main()
