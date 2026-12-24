"""Replay or validate the four-action study. Only released candidates reach test grading."""
from collections import Counter
from pathlib import Path
import argparse,json,sys,sqlite3,hashlib
import adaptive_router as ar
import external_eval as ev
from external_inputs import write_new,read_lines,digest,models,CARDS
from route_collect import collect,ROOT
from tabular import local_model

RULES=("draft","revise","switch","fallback","agreement","logistic","filtered","adaptive")


def protocol():
    return {s:hashlib.sha256((ROOT.parents[1]/s).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
            for s in ("adaptive_router.py","route_collect.py","route_study.py","ROUTER_PROTOCOL.md",
                      "results/router_v1/panel.json","results/external/freeze.json")}


def validate():
    ev.check_freeze()
    if protocol()!=json.loads((ROOT/"method.json").read_text()):
        raise ValueError("Method changed")


def panel():
    return json.loads((ROOT/"panel.json").read_text())["panel"]


def split_refs(folder):
    # Bind references to the manifest once. No outcomes are computed here.
    path=folder/"references.jsonl"
    refs={r["task"]:r["sql"] for r in read_lines(path)}
    for d in CARDS:
        for split in ("train","test"):
            items=[p for p in panel() if p["db"]==d and p["split"]==split]
            data={p["task"]:refs[p["task"]] for p in items}
            if any(models.fingerprint(data[p["task"]])!=p["ref_hash"] for p in items):
                raise ValueError("Reference changed")
            write_new(folder/split/(d+".json"),json.dumps(data))


def reference(folder,d,split):
    refs=json.loads((folder/split/(d+".json")).read_text(encoding="utf8"))
    if {k:models.fingerprint(v) for k,v in refs.items()}!={
        p["task"]:p["ref_hash"] for p in panel() if p["db"]==d and p["split"]==split}:
        raise ValueError("Reference drift")
    return refs


def matches(pool,sql,alts):
    order=ev.ordered(sql)
    gold=ev.probe(pool,sql,order)
    if gold is None:
        raise ValueError("Incomplete reference")
    return {k:ev.probe(pool,v,order)==gold for k,v in alts.items()}


def decide(folder,checkpoint=None):
    from functools import lru_cache
    validate()
    items,ans=collect(folder)
    questions={r["task"]:r["question"] for r in items}
    @lru_cache(None)
    def training(db):
        refs=reference(folder,db,"train")
        ret=[]
        with ev.fixtures(db,ev.PUBLIC) as public,ev.fixtures(db,ev.AUDIT) as audit:
            for key,ref in refs.items():
                obs={a:ar.observe(questions[key],s,public) for a,s in ans[key].items()}
                lab=matches(audit,ref,ans[key])
                ret.append(dict(task=key,db=db,split="train",obs=obs,label=lab))
        return ret
    choices={}
    cuts={}
    methods=list(RULES)
    meta={"status":"unavailable","reason":"No checkpoint supplied"}
    if checkpoint is not None:
        if checkpoint.suffix!=".safetensors" or not checkpoint.is_file():
            raise ValueError("Need a local classifier checkpoint")
        from importlib.metadata import version
        with checkpoint.open("rb") as f:
            meta=dict(status="measured",package=version("tabpfn"),sha256=hashlib.file_digest(f,"sha256").hexdigest())
        methods.append("tabpfn")
    for db in CARDS:
        train=[r for other in CARDS if other!=db for r in training(other)]
        tests=[p for p in panel() if p["split"]=="test" and p["db"]==db]
        if len(train)!=168 or len(tests)!=12 or {r["task"] for r in train}&{p["task"] for p in tests}:
            raise ValueError("Invalid fold")
        policy,limits=ar.fit_policy(train,db)
        tab=ar.Choice(train,lambda:local_model(checkpoint)) if checkpoint else None
        cuts[db]=dict(training=sorted({r["db"] for r in train}),adaptive=limits[False],filtered=limits[True])
        with ev.fixtures(db,ev.PUBLIC) as public:
            for p in tests:
                key=p["task"]
                def get(arm):
                    return ar.observe(questions[key],ans[key][arm],public)
                first=get("draft")
                choices[key]={m:ar.dispatch(m,first,get,policy,limits,tab) for m in methods}
        print("Fold",db,"sealed",flush=True)
    obj=dict(method=digest(protocol()),panel=digest(ans),decisions=choices,limits=cuts,tabpfn=meta)
    write_new(folder/("pfn_seal.json" if checkpoint else "seal.json"),json.dumps(obj,allow_nan=False,indent=2)+"\n")


def metrics(log,method):
    cells=[r["policy"][method] for r in log]
    c=Counter(x["outcome"] for x in cells)
    n=len(cells)
    m,w,h=(c[k] for k in ["match","mismatch","withheld"])
    if m+w+h!=n:
        raise ValueError("Invalid outcome")
    return dict(n=n,matched=m,mismatched=w,withheld=h,calls=sum(x["calls"] for x in cells),
                coverage=(m+w)/n,risk=w/(m+w) if m+w else None,match_yield=m/n,
                actions=dict(Counter(x["decision"] for x in cells)))


def summarize(log):
    sets={"all":log,"spider":[r for r in log if r["task"].startswith("spider:")],
          "bird":[r for r in log if r["task"].startswith("bird:")]}
    sets.update({db:[r for r in log if r["db"]==db] for db in CARDS})
    return {k:{m:metrics(s,m) for m in log[0]["policy"]} for k,s in sets.items()}


def grade(folder,pfn=False):
    validate()
    seal=json.loads((folder/("pfn_seal.json" if pfn else "seal.json")).read_text())
    _,ans=collect(folder)
    if seal["panel"]!=digest(ans) or seal["method"]!=digest(protocol()):
        raise ValueError("Different candidates or policy")
    out=[]
    for db in CARDS:
        refs=reference(folder,db,"test")
        with ev.fixtures(db,ev.AUDIT) as pool:
            for task,ref in refs.items():
                chosen=seal["decisions"][task]
                used={v["release"] for v in chosen.values()}-{None}
                lab=matches(pool,ref,{k:ans[task][k] for k in used})
                policy={}
                for m,rec in chosen.items():
                    act=rec["release"]
                    result="withheld" if act is None else ("match" if lab[act] else "mismatch")
                    policy[m]=dict(**rec,outcome=result)
                out.append(dict(task=task,db=db,policy=policy))
    obj=dict(method=seal["method"],panel=seal["panel"],limits=seal["limits"],tabpfn=seal["tabpfn"],
             choices=digest(seal),rows=out,summary=summarize(out),
             environment=[sys.version.split()[0],sqlite3.sqlite_version,ar.np.__version__])
    check(obj)
    write_new(folder/("pfn_report.json" if pfn else "report.json"),json.dumps(obj,indent=2,allow_nan=False)+"\n")
    for m,r in obj["summary"]["all"].items():
        print(m,r)


def check(obj):
    validate()
    actual=obj["rows"]
    if obj["method"]!=digest(protocol()) or [(r["db"],r["task"]) for r in actual]!=[
            (p["db"],p["task"]) for p in panel() if p["split"]=="test"]:
        raise ValueError("Manifest mismatch")
    for d,v in obj["limits"].items():
        if sorted(set(CARDS)-{d})!=v["training"]:
            raise ValueError("Leakage")
    choices={}
    for r in actual:
        methods=set(RULES)|({"tabpfn"} if obj["tabpfn"]["status"]=="measured" else set())
        if set(r["policy"])!=methods:
            raise ValueError("Missing method")
        cells={}
        for m,c in r["policy"].items():
            if c["calls"]!=1+int(c["decision"] in ("switch","revise")) or (
                m in ("revise","switch","agreement","logistic","filtered","tabpfn") and c["calls"]!=2):
                raise ValueError("Budget mismatch")
            if (c["release"] is None)!=(c["outcome"]=="withheld"):
                raise ValueError("Release mismatch")
            if c["release"] is not None and c["release"]!=("draft" if m=="agreement" else c["decision"]):
                raise ValueError("Unpurchased result")
            if c["release"] is not None and c["outcome"]!=r["policy"][c["release"]]["outcome"]:
                raise ValueError("Contradictory outcome")
            cells[m]={k:v for k,v in c.items() if k!="outcome"}
        choices[r["task"]]=cells
    saved=dict(method=obj["method"],panel=obj["panel"],limits=obj["limits"],tabpfn=obj["tabpfn"],decisions=choices)
    if digest(saved)!=obj["choices"] or summarize(actual)!=obj["summary"]:
        raise ValueError("Decision seal or summary mismatch")
    print("Verified",len(actual),"held-out choices per policy")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=("split","decide","grade","check"))
    p.add_argument("folder",type=Path,nargs="?",default=ROOT)
    p.add_argument("--checkpoint",type=Path)
    a=p.parse_args()
    if a.command=="split":
        split_refs(a.folder)
    elif a.command=="decide":
        decide(a.folder,a.checkpoint)
    elif a.command=="grade":
        grade(a.folder,a.checkpoint is not None)
    else:
        check(json.loads((a.folder/"report.json").read_text()))

