"""Compare two classifiers on the same held-out pairs. Never substitute a test double."""
import argparse
from hashlib import file_digest
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
from urllib.request import urlopen
from urllib.error import URLError

from models import ROOT
from tabular import availability, experiment, local_model

NAME="tabpfn-v3.5-20260909.safetensors"
URL="https://huggingface.co/Prior-Labs/tabpfn_3_5/resolve/main/"+NAME
CACHE=ROOT/"runtime"/"weights"/NAME


def download(path=CACHE):
    if path.exists():
        return path
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(".part")
    with urlopen(URL,timeout=60) as src:
        if not src.url.startswith("https://") or src.headers.get_content_type()=="text/html":
            raise ValueError("Checkpoint requires account access. Supply a local checkpoint.")
        with temp.open("xb") as dest:
            try:
                while chunk:=src.read(1024*1024):
                    dest.write(chunk)
                size=dest.tell()
                if size<1000000 or size!=int(src.headers.get("Content-Length",size)):
                    raise ValueError("Incomplete checkpoint")
            except BaseException:
                dest.close()
                temp.unlink(missing_ok=True)
                raise
    temp.replace(path)
    return path


def aligned(result):
    return [(f["family"],[(p["pair"],p["training"],p["labels"],p["query"],p["ties"],p["missing"])
                            for p in f["pairs"]],[(r["task"],r["source"]) for r in f["ranks"]])
            for f in result["folds"]]


def compare(path,fetch=False):
    baseline=experiment()
    data=dict(logistic=baseline,tabpfn=None,checkpoint_access="local",python=platform.python_version())
    if fetch and not path.is_file():
        data["checkpoint_access"]="requested"
        try:
            path=download()
        except (URLError,OSError,ValueError) as error:
            data["checkpoint_access"]="unavailable"
            data["download_error"]=type(error).__name__
    data["preflight"]=availability(path)
    if data["preflight"]["status"]!="ready":
        return data
    if path.suffix.lower()!=".safetensors":
        raise ValueError("This comparison expects an original classifier .safetensors file")
    with path.open("rb") as stream:
        data["sha256"]=file_digest(stream,"sha256").hexdigest()
    data["packages"]={name:version(name) for name in ("tabpfn","torch","numpy")}
    measured=experiment(lambda:local_model(path))
    if aligned(baseline)!=aligned(measured):
        raise ValueError("Mismatched evaluation rows")
    data.update(tabpfn=measured,checkpoint=path.name)
    return data


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group()
    source.add_argument("--checkpoint",type=Path)
    source.add_argument("--fetch",action="store_true",help="Try the public Prior Labs checkpoint URL")
    parser.add_argument("--output",type=Path,default=ROOT/"runtime"/"tabpfn-comparison.json")
    args=parser.parse_args()
    path=CACHE if args.fetch else args.checkpoint or Path(os.getenv("RELAY_TABPFN_CHECKPOINT") or CACHE)
    data=compare(path,args.fetch)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("x",encoding="utf8") as stream:
        json.dump(data,stream,allow_nan=False,indent=2)
        stream.write("\n")
    for key in ("logistic","tabpfn"):
        print(key,data[key]["strict_replay"]["metrics"] if data[key] else "unavailable")
    print(data["preflight"],"Checkpoint:",data["checkpoint_access"])
    if not data["tabpfn"]:
        raise SystemExit(2)
