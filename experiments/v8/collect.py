"""Stage public prompts and collect pinned generations once, outside the release tree."""
from contextlib import closing
from pathlib import Path
import hashlib
import json
import re
import sqlite3
import sys

import models
import release_study as study
from router4_panel import digest

COMMIT = "5050bad2309a93636ea4788d3660c9202bf11e0e"
BLOBS = {
    "geography-db.added-in-2020.sqlite": "9ec04968a1151f49ee0d49bd3cf9453a20e0525f",
    "geography.json": "39bf45466efa21bec9e3df8a7da7a7e7fcc7a190",
    "restaurants-db.added-in-2020.sqlite": "d44594e777ed4eba53446dc96a6c81c6cb5d491a",
    "restaurants.json": "62b3355b968f99df3da6d47bf190e3805e1f94b7"
}
SIZES = {"geography":40, "restaurants":20}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(data, f, sort_keys=True, allow_nan=False, indent=2)
        f.write("\n")


def normalized(q):
    return " ".join(re.findall(r"\w+", q.casefold()))


def schema(file):
    with closing(sqlite3.connect(file.resolve().as_uri()+"?immutable=1&mode=ro",uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        return study.card(db)


def source(folder, name):
    return folder/(name+"-db.added-in-2020.sqlite")


def fill(text, values):
    return re.sub(r"\b\w+\b", lambda m:values.get(m[0],m[0]),text)


def sample(folder, name, blocked):
    groups = read(folder/(name+".json"))
    indices = [i for i,g in enumerate(groups) if name!="geography" or g["query-split"]=="test"]
    output = []
    for i in sorted(indices,key=lambda i:digest(f"{name}/{i}")):
        sentences = groups[i]["sentences"]
        for j in sorted(range(len(sentences)),key=lambda j:digest(f"{name}/{i}/{j}")):
            s = sentences[j]
            q = fill(s["text"],s["variables"])
            key = normalized(q)
            if key and key not in blocked:
                blocked.add(key)
                output.append(dict(db=name, task=f"{name}/{i}/{j}", question=q))
                break
        if len(output)==SIZES[name]:
            break
    require(len(output)==SIZES[name],"Insufficient groups")
    return output


def prepare(folder, archive):
    for file, sha in BLOBS.items():
        raw = (folder/file).read_bytes()
        require(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==sha,
                "Public source differs from pinned Git blob")
    data = archive/"data"
    old = [data/"router_v3/questions.json", data/"development/spider/dev.json",data/"development/bird/dev.json"]
    blocked = {normalized(r["question"]) for f in old for r in read(f)}
    files = [*data.glob("router_v4/*/original.sqlite"), *data.glob("router_v3/*.sqlite"),
             *data.glob("development/*/*.sqlite")]
    require(len(files)>=150, "Missing prior schema inventory")
    signatures = {normalized(schema(f)) for f in files}
    batch = []
    for name in SIZES:
        card = schema(source(folder,name))
        require(normalized(card) not in signatures,"Exact schema collision")
        signatures.add(normalized(card))
        for row in sample(folder,name,blocked):
            batch.append(dict(row,prompt=study.prompt(card,row["question"],"")))
    print(len(files),"prior database files,",len(batch),"selected",flush=True)
    write(folder/"public.json",batch)


def collect(folder, port=21992):
    rows = read(folder/"public.json")
    require([sum(r["db"]==n for r in rows) for n in SIZES]==list(SIZES.values()),"Panel drift")
    with models.private_server(port), (folder/"calls.jsonl").open("x",encoding="utf8") as f:
        for model in models.MODELS:
            for i,r in enumerate(rows,1):
                try:
                    result = models.generate(port,model,r["prompt"])
                except (OSError,ValueError,RuntimeError) as exc:
                    result = dict(sql="",model=model,error=type(exc).__name__)
                f.write(json.dumps(dict(result,task=r["task"]))+"\n")
                f.flush()
                print(model,i,result.get("wall_ms",result.get("error")),flush=True)


if __name__ == "__main__":
    mode,folder,*rest = sys.argv[1:]
    if mode=="prepare":
        prepare(Path(folder),Path(rest[0]))
    elif mode=="collect":
        collect(Path(folder))
    else:
        raise SystemExit("Use prepare or collect")
