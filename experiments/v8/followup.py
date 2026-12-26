"""Exploratory scalar-output restriction, designed after the first pilot."""
from pathlib import Path
import json
import sys

from router4_panel import digest, study
from .collect import SIZES, fill, normalized, read, require, write, schema, source
from .evaluate import freeze_batch, fresh, load_calls, replay, score

RULES = ("v8","unanimous","single_v8","single_unanimous")


def sample(first, folder, archive):
    old = read(first/"public.json")
    blocked = {normalized(r["question"]) for r in old}
    for path in ("router_v3/questions.json","development/spider/dev.json","development/bird/dev.json"):
        blocked.update(normalized(r["question"]) for r in read(archive/"data"/path))
    previous = {r["task"].rsplit("/",1)[0] for r in old}
    rows = []
    for n,size in SIZES.items():
        card = schema(source(folder,n))
        groups = read(folder/(n+".json"))
        ids = sorted(range(len(groups)), key=lambda i:(f"{n}/{i}" in previous,digest(f"new/{n}/{i}")))
        chosen = []
        # Cover each group with unused wording once before allowing a second item.
        for i in ids+ids:
            sentences = groups[i]["sentences"]
            for j in sorted(range(len(sentences)),key=lambda j:digest(f"new/{n}/{i}/{j}")):
                s = sentences[j]
                q = fill(s["text"],s["variables"])
                key = normalized(q)
                if key and key not in blocked:
                    blocked.add(key)
                    chosen.append(dict(db=n,task=f"{n}/{i}/{j}",question=q,prompt=study.prompt(card,q,"")))
                    break
            if len(chosen)==size:
                break
        print(n,len(chosen),"distinct questions,",sum(r["task"].rsplit("/",1)[0] in previous
              for r in chosen),"reused groups")
        rows.extend(chosen)
    if len(rows)==sum(SIZES.values()):
        write(folder/"public.json",rows)


def narrow(batch):
    choices = freeze_batch(batch)
    for row in batch:
        c = choices[row["task"]]
        for m in ("v8","unanimous"):
            c["single_"+m] = c[m] and bool(row["features"][2])
    return choices


def lock(folder):
    batches = fresh(folder)
    return dict(choices={n:narrow(b) for n,b in batches.items()},
                inputs=replay.base.digest(batches),calls=replay.base.digest(load_calls(folder)[1]))


if __name__=="__main__":
    mode,root,*args = sys.argv[1:]
    folder = Path(root)
    if mode=="sample":
        sample(Path(args[0]),folder,Path(args[1]))
    elif mode=="lock":
        record = lock(folder)
        write(folder/"narrow.json",record)
        print(replay.base.digest(record))
    elif mode=="score":
        record = read(folder/"narrow.json")
        require(args==[replay.base.digest(record)],"Invalid follow-up seal")
        # Retain frozen comparator decisions. Remap only the added restrictions.
        results = {}
        for narrow_view in (False,True):
            choices = record["choices"]
            if narrow_view:
                choices = {n:{k:dict(c,v8=c["single_v8"],unanimous=c["single_unanimous"])
                              for k,c in b.items()} for n,b in choices.items()}
            for n,p in score(folder,None,dict(record,choices=choices))["panels"].items():
                entry = results.setdefault(n,dict(n=p["n"],calls=p["calls"],unknown_refs=p["missing_references"],
                                                  errors=p["errors"],empty_outputs=p["empty_outputs"],methods={}))
                for m in (("v8","unanimous") if narrow_view else ("rule","logistic","tabpfn","v7","v8","unanimous")):
                    key = "single_"+m if narrow_view else m
                    entry["methods"][key] = {k:v for k,v in p["methods"][m].items() if k!="shared_v8"}
        print(json.dumps(dict(seal=args[0],panels=results),indent=2))
    else:
        raise SystemExit("Use sample, lock or score")
