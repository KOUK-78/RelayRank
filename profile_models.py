"""Measure local model residency on one synthetic task. Write exclusively to a new file."""
import argparse
import json
from pathlib import Path
import time

from catalog import message
from models import MODELS, OPTIONS, private_server, generate
from relay_smoke import request
from verify_sql import public

TASK = "support.latest"


def loaded(port, model):
    return any(x["name"] == model for x in request(port, "/api/ps", timeout=5)["models"])


def collect(path, rounds=2, port=21634):
    if rounds < 1:
        raise ValueError("Need at least one round")
    path.parent.mkdir(parents=True, exist_ok=True)
    with private_server(port), path.open("x",encoding="utf8",newline="\n") as out:
        for i in range(rounds):
            for model in (MODELS if i % 2 == 0 else MODELS[::-1]):
                if loaded(port,model):
                    request(port, "/api/generate", {"model":model,"stream":False,"keep_alive":0},timeout=30)
                    for _ in range(60):
                        if not loaded(port,model):
                            break
                        time.sleep(.5)
                for state in ("cold","warm"):
                    if loaded(port,model) != (state=="warm"):
                        raise RuntimeError("Cannot verify requested model residency")
                    print("Starting",i+1,model,state,flush=True)
                    record=generate(port,model,message(TASK),360)
                    checks=public(TASK,record["sql"])
                    record.update(task=TASK,mode="live",residency=state,round=i+1,options=OPTIONS,
                                  public_passes=sum(c["verdict"]=="pass" for c in checks))
                    out.write(json.dumps(record,sort_keys=True)+"\n")
                    out.flush()
                    print("Observed wall ms",record["wall_ms"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("path",type=Path)
    p.add_argument("--rounds",type=int,default=2)
    args=p.parse_args()
    collect(args.path,args.rounds)
