"""Learned release and continuation decisions. This module cannot read audit data."""
from dataclasses import dataclass
from functools import lru_cache
import re
import numpy as np
from external_eval import probe, ordered

ARMS=("draft","revise","switch")
CAP=.10
MIN_RELEASE=6

@dataclass(frozen=True)
class Candidate:
    x: tuple
    signature: object

def observe(question, sql, pool):
    q=question.lower()
    s=sql.lower()
    bag=probe(pool,sql)
    varying=bool(bag and len(set(bag))>1)
    width=bag[0][0] if bag else 0
    sizes=[sum(n for _,n in rows) for _,rows in bag] if bag else [0]
    single=bool(re.search(r"^(how many|what is the (number|count|average|total))",q)
                and not re.search(r"\b(each|every|per|group|along|also)\b",q))
    count=bool(re.search(r"\bhow many\b|\bnumber of\b",q))
    requests_order=bool(re.search(r"descending|ascending|ordered by|in order|sorted by",q))
    x=(int(bool(bag)),int(varying),int(width==1),int(max(sizes)==1),int(min(sizes)==0),
       min(3,width),int(max(sizes)>10),len(s.split())/30,len(q.split())/20,
       min(s.count(" join "),4),int("distinct" in s),int("group by" in s),int("having" in s),
       int(ordered(sql)),int("limit" in s),int("count(" in s.replace(" ","")),int(" where " in s),
       int(s.count("select")>1),int(count),int(requests_order),int(single),
       int(single and (width!=1 or max(sizes)!=1)),int(requests_order and not ordered(sql)),
       int(count and "count" not in s),int(bool(re.search(r"\b(each|per|every)\b",q))),
       int(bool(re.search(r"\b(ratio|percentage|percent|difference|rate)\b",q))),
       int(bool(re.search(r"\b(without|except|never|both|not)\b",q))),
       int(bool(re.search(r"\b(average|maximum|minimum|mean)\b",q))),
       int(bool(re.search(r"\b[A-Z]{2,}\b",question))),
       int(bool(re.search(r"\b[1-9][0-9]{2,}\b",q))))
    return Candidate(x,bag)


def evidence(first,other,act):
    # Only available after the charged call, or the draft alone for trust.
    independent=act=="switch"
    same=act!="draft" and first.signature is not None and first.signature==other.signature
    return other.x+(int(act=="revise"),int(independent),int(same),int(same and independent),
                    int(same and other.x[1]),first.x[0],int(first.x[2]!=other.x[2]))


class Logistic:
    """Full batch ridge logistic regression with training-only standardization."""
    def fit(self,x,y):
        a=np.asarray(x,dtype=float)
        self.mu=a.mean(0)
        self.sd=np.maximum(a.std(0),.25)
        z=(a-self.mu)/self.sd
        w=np.zeros(z.shape[1])
        b=0.
        for _ in range(150):
            delta=1/(1+np.exp(-np.clip(z@w+b,-32,32)))-y
            b-=.25*delta.mean()
            w-=.25*(z.T@delta/len(z)+.065*w)
        self.w,self.b=w,b
        return self

    def predict(self,x):
        v=(np.asarray(x)-self.mu)/self.sd@self.w+self.b
        return float(1/(1+np.exp(-np.clip(v,-32,32))))


class Choice:
    """Estimate the three probabilities before the second call."""
    def __init__(self,train,backend=None):
        self.models={}
        x=[r["obs"]["draft"].x for r in train]
        for arm in ARMS:
            y=np.array([int(r["label"][arm]) for r in train])
            model=Logistic() if backend is None else backend()
            if len(set(y))<2:
                raise ValueError("Need observations in both classes")
            model.fit(np.asarray(x,dtype=float),y)
            self.models[arm]=model

    def values(self,first):
        def positive(m):
            if isinstance(m,Logistic):
                return m.predict(first.x)
            p=m.predict_proba(np.asarray([first.x],dtype=float))
            return float(p[0,list(m.classes_).index(1)])
        return {arm:positive(model) for arm,model in self.models.items()}


class Policy:
    def __init__(self,train):
        self.pre=Choice(train)
        xs,ys=[],[]
        for r in train:
            first=r["obs"]["draft"]
            for act in ARMS:
                chosen=r["obs"][act]
                if chosen.signature is not None:
                    xs.append(evidence(first,chosen,act))
                    ys.append(int(r["label"][act]))
        self.post=Logistic().fit(xs,np.array(ys))

    def decide(self,first,buy,*,fixed=False):
        v=self.pre.values(first)
        # Independent confirmation has value when the alternatives are close.
        cont="switch" if v["switch"]+.08>=v["revise"] else "revise"
        if not fixed:
            if first.signature and v["draft"]>=.80 and v["draft"]>=max(v[a] for a in ARMS[1:]):
                return "draft",self.post.predict(evidence(first,first,"draft"))
            if max(v.values())<.10:
                return "stop",None
        follow=buy(cont)
        if not follow.signature:
            return cont,None
        return cont,self.post.predict(evidence(first,follow,cont))


def cutoff(records):
    # Pool tied scores. Do not split a tie to satisfy the empirical target.
    valid=[(s,y) for s,y in records if s is not None]
    best=(-1,0,2.)
    for t in sorted(set(s for s,_ in valid)):
        selected=[y for s,y in valid if s>=t]
        n=len(selected)
        m=sum(selected)
        if n>=MIN_RELEASE and (n-m)/n<=CAP:
            best=max(best,(m,m-n,t))
    return float(best[2])


def fit_policy(train,excluded):
    groups={r["db"] for r in train}
    if excluded in groups or len(groups)<2 or any(r["split"]!="train" for r in train):
        raise ValueError("Excluded or test data in training")
    scores={False:[],True:[]}
    for group in sorted(groups):
        inner=Policy([r for r in train if r["db"]!=group])
        for r in train:
            if r["db"]!=group:
                continue
            for fixed in scores:
                a,p=inner.decide(r["obs"]["draft"],r["obs"].__getitem__,fixed=fixed)
                scores[fixed].append((p,r["label"].get(a,False)))
    return Policy(train),{k:cutoff(v) for k,v in scores.items()}


class Budget:
    def __init__(self,fetch):
        self.calls=1
        self.fetch=fetch
        self.observed={}
    def buy(self,act):
        if act not in ARMS[1:] or self.calls!=1:
            raise ValueError("One follow-up allowed")
        self.calls+=1
        self.observed[act]=self.fetch(act)
        return self.observed[act]


def dispatch(name,first,fetch,policy,thresholds,tab=None):
    ledger=Budget(fetch)
    p=None
    if name in ("adaptive","filtered"):
        fixed=name=="filtered"
        act,p=policy.decide(first,ledger.buy,fixed=fixed)
        ok=p is not None and p>=thresholds[fixed]
    elif name=="agreement":
        other=ledger.buy("switch")
        act="switch"
        ok=first.signature is not None and first.signature==other.signature and first.x[1]==1
    elif name=="draft" or (name=="fallback" and first.signature is not None):
        act="draft"
        ok=first.signature is not None
    else:
        if name in ("logistic","tabpfn"):
            model=policy.pre if name=="logistic" else tab
            v=model.values(first)
            act="revise" if v["revise"]>v["switch"] else "switch"
        elif name in ("switch","revise","fallback"):
            act="revise" if name=="revise" else "switch"
        else:
            raise ValueError(name)
        ok=ledger.buy(act).signature is not None
    release=("draft" if name=="agreement" else act) if ok else None
    return dict(decision=act,release=release,calls=ledger.calls,score=p)

