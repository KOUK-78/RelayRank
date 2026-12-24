"""Two-call SQL release on changing rows. No access to reference SQL or audit instances."""
from hashlib import sha256
import re

from router3_rule import assess,choose

METHODS=("executable","agreement","witness","compact","rule","logistic","tabpfn",
         "equal_logistic","equal_tabpfn","compact_quota","stable","v4_no_probes","v4")


def flags(question,sql):
    q=question.casefold()
    t=" ".join(sql.casefold().split())
    has=lambda pattern: bool(re.search(pattern,t))
    wants=lambda pattern: bool(re.search(pattern,q))
    issues=[
        has(r"\bnot in\s*\(\s*select\b"),
        wants(r"\b(?:zero|0|if none|including those without)\b") and has(r"\b(?:sum|avg)\s*\(")
            and not has(r"\b(?:coalesce|ifnull|case)\b"),
        wants(r"\b(?:distinct|different|unique)\b") and not has(r"\b(?:distinct|group by|union)\b"),
        wants(r"\b(?:every|each|per)\b") and has(r"\b(?:sum|count|avg|min|max)\s*\(")
            and not has(r"\bgroup by\b") and t.count("select")==1,
        wants(r"\b(?:both|except|without|never|not)\b")
            and not has(r"\b(?:having|intersect|except|not|left join|and)\b|!=|<>"),
        wants(r"\b(?:descending|decreasing)\b") and not has(r"\bdesc\b"),
        wants(r"\b(?:ascending|increasing)\b") and has(r"\bdesc\b"),
        wants(r"\b(?:ties|tied)\b") and has(r"\blimit 1\b")]
    return sum(issues)


def score(row,probes=True):
    x=row["features"]
    f,old=assess(x,row["witness"])
    if not f["witness"]:
        return None
    if probes and not row["stable"]:
        return None
    # Prefer surviving perturbations with observable effects. Syntax conflicts dominate
    # width and size preferences, which serve only as a secondary ordering.
    return (12*row["changes"] if probes else 0)-16*row["conflicts"]-12*int(not f["guided"])+old


def decide(batch):
    d=choose(batch)
    required={"features","witness","task","db","logistic","tabpfn","changes","stable","conflicts"}
    for row in batch:
        if set(row)!=required or row["changes"] not in (0,1,2) or type(row["stable"])!=bool:
            raise ValueError("Unexpected observation")
        k=row["task"]
        d[k]["stable"]=d[k]["witness"] and row["stable"]
    quota=(15*len(batch)+99)//100
    for name,pick in (("v4",lambda r:score(r)),("v4_no_probes",lambda r:score(r,False)),
                      ("compact_quota",lambda r:0 if d[r["task"]]["compact"] else None)):
        ranking=[]
        for row in batch:
            priority=pick(row)
            if priority is not None:
                k=row["task"]
                ranking.append((-priority,sha256(("42/"+k).encode()).digest(),k))
        keep={k for _,_,k in sorted(ranking)[:quota]}
        for k in d:
            d[k][name]=k in keep
    return {k:{name:r[name] for name in (*METHODS,"calls")} for k,r in d.items()}
