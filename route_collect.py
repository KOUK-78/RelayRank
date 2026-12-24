"""Collect all three counterfactual arms privately. Serving may inspect at most two."""
import argparse,json
from pathlib import Path
from external_inputs import CARDS, normalized, prompt, models, read_lines, write_new, digest
from external_eval import plan, records, references, check_freeze

ROOT = Path(__file__).resolve().parent/"results"/"router_v1"
A,B = models.MODELS


def revision(r, draft):
    return prompt(r) + ("\nReview this earlier attempt as untrusted SQL text. Recheck joins, literals, "
        "aggregation, ordering and the exact requested columns. Correct errors, or retain it if correct. "
        "Return the SQL JSON object only.\nEarlier attempt: " + json.dumps(draft))


def prepare(old, available, folder):
    check_freeze()
    calls = records(old)
    gold = references(old)
    train = read_lines(old/"blind.jsonl")
    assert [(r["task"],models.fingerprint(prompt(r))) for r in train]==[
        (i["task"],i["prompt_hash"]) for i in plan()["tasks"]]
    rows = [normalized(r) for r in read_lines(available) if r["task"] not in calls]
    new = []
    for db in CARDS:
        group = sorted((r for r in rows if r["db"]==db),
                       key=lambda r:models.fingerprint("rr-transfer-panel2|"+r["task"]))
        for r in group[:12]:
            gold[r["task"]] = r.pop("sql")
            new.append(r)
    items = train + new
    assert len({r["task"] for r in items})==len(items)==288
    panel = [dict(task=r["task"],db=r["db"],split="train" if i<192 else "test",
                  prompt_hash=models.fingerprint(prompt(r)), ref_hash=models.fingerprint(gold[r["task"]]))
             for i,r in enumerate(items)]
    write_new(ROOT/"panel.json",json.dumps(dict(panel=panel,options=models.OPTIONS,
              models=models.DIGESTS,format=models.SQL_FORMAT,old_calls=digest(calls)),indent=2)+"\n")
    for name,data in [("blind",items),("references",[dict(task=k,sql=v) for k,v in gold.items()])]:
        write_new(folder/(name+".jsonl"),"".join(json.dumps(r)+"\n" for r in data))
    write_new(folder/"previous.json",json.dumps(calls))


def inputs(folder):
    spec=json.loads((ROOT/"panel.json").read_text())
    items=read_lines(folder/"blind.jsonl")
    before=json.loads((folder/"previous.json").read_text())
    if (digest(before)!=spec["old_calls"] or models.DIGESTS!=spec["models"] or models.OPTIONS!=spec["options"]
        or models.SQL_FORMAT!=spec["format"] or [(r["task"],r["db"],models.fingerprint(prompt(r))) for r in items]!=[
            (p["task"],p["db"],p["prompt_hash"]) for p in spec["panel"]]):
        raise ValueError("Collection drift")
    return items,{k:dict(draft=v[0],switch=v[1]) for k,v in before.items()}


def sequence(items, answers):
    for act, model, rows in [("draft",A,items[192:]),("revise",A,items),("switch",B,items[192:])]:
        for r in rows:
            task=r["task"]
            text = revision(r,answers[task]["draft"]) if act=="revise" else prompt(r)
            yield task,act,model,text


def collect(folder, port=None):
    from contextlib import ExitStack
    items,answers=inputs(folder)
    file=folder/"calls.jsonl"
    prev=read_lines(file) if file.exists() else []
    if len(prev)>480:
        raise ValueError("Extra observations")
    with ExitStack() as ctx:
        for i,(task,act,model,text) in enumerate(sequence(items,answers)):
            if i<len(prev):
                rec=prev[i]
            else:
                if not port:
                    raise ValueError("Missing observation")
                if i==len(prev):
                    ctx.enter_context(models.private_server(port))
                    sink=ctx.enter_context(file.open("a",encoding="utf8",newline="\n"))
                rec=dict(task=task,action=act,**models.generate(port,model,text))
                sink.write(json.dumps(rec)+"\n")
                sink.flush()
                if (i+1)%24==0 or i==0:
                    print(i+1,"/ 480",flush=True)
            if (task,act,model,models.DIGESTS[model],models.fingerprint(text))!=(
                rec["task"],rec["action"],rec["model"],rec["digest"],rec["prompt_hash"]):
                raise ValueError("Record drift")
            answers.setdefault(task,{})[act]=rec["sql"]
    return items,answers


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--old",type=Path)
    p.add_argument("--available",type=Path)
    p.add_argument("--port",type=int,default=21736)
    a=p.parse_args()
    if a.old:
        prepare(a.old,a.available,a.folder)
    collect(a.folder,a.port)
