"""Paired release diagnostics. Only numeric outcomes and grouping keys are needed."""
from collections import Counter, defaultdict

import numpy as np
import release_study as s

METHODS = ("agreement", "learned", "executable")
REPS = 10000


def group(rows, key):
    out = defaultdict(list)
    for r in rows:
        out[r[key]].append(r)
    return dict(sorted(out.items()))


def metrics(rows, method, optimistic=False):
    released = [r for r in rows if r[method]]
    missing = sum(r["match"] is None for r in released)
    outcomes = [int(optimistic) if r["match"] is None else r["match"] for r in released]
    d = s.summarize(outcomes+[None]*(len(rows)-len(released)))
    d.update(released=len(released), ungradable=missing,
             observed_wrong=outcomes.count(0)-(0 if optimistic else missing),
             upper_yield=(outcomes.count(1)+(0 if optimistic else missing))/len(rows))
    return d


def feasible(block):
    return all(v["coverage"] >= .15 and v["risk"] is not None and v["risk"] <= .10
               for v in block.values())


def decision(rows):
    """Uncertain labels must be shared across policies on the same question."""
    groups = group(rows, "source")
    base = {k:metrics(v,"agreement") for k,v in groups.items()}
    learned = {k:metrics(v,"learned") for k,v in groups.items()}
    def qualifies(sign):
        # Best/worst cases assign shared unknown matches consistently, including for risk.
        candidate = []
        for r in rows:
            if r["match"] is None:
                good = r["learned"] if sign==1 else not r["learned"]
                r = dict(r, match=int(good))
            candidate.append(r)
        by = group(candidate,"source")
        return s.qualifies({k:metrics(v,"agreement") for k,v in by.items()},
                           {k:metrics(v,"learned") for k,v in by.items()})
    gain = sum((int(r["learned"])-int(r["agreement"]))*(r["match"] or 0) for r in rows)
    lo = gain-sum(r["match"] is None and r["agreement"] and not r["learned"] for r in rows)
    hi = gain+sum(r["match"] is None and r["learned"] and not r["agreement"] for r in rows)
    return dict(agreement_feasible=feasible(base), learned_feasible=feasible(learned),
                net_matches=gain, gain=gain/len(rows), net_range=[lo,hi],
                passes_conservative=s.qualifies(base,learned), inconclusive=qualifies(-1)!=qualifies(1))


def transitions(rows):
    def code(r,k):
        if not r[k]:
            return "withheld"
        return {1:"matched",0:"wrong",None:"ungradable"}[r["match"]]
    return dict(Counter(code(r,"agreement")+"->"+code(r,"learned") for r in rows))


def secondary(rows, rng):
    valid = [r for r in rows if r["executable"]]
    hits = np.asarray([r["match"] or 0 for r in valid], dtype=int)
    counts = [sum(r[k] for r in rows) for k in METHODS]
    ranked = sorted(valid,key=lambda r:(-r["score"],r["task"]))[:counts[0]]
    shuffled = np.empty((REPS,len(METHODS)), dtype=int)
    for i in range(REPS):
        shuffled[i] = np.r_[0,rng.permutation(hits).cumsum()][counts]
    observed = [metrics(rows,k)["matched"] for k in METHODS]
    return dict(learned_at_agreement_count=dict(released=counts[0],
                    matched=sum(r["match"] or 0 for r in ranked),calls=2*len(rows)),
                random_withholding={k:dict(released=int(counts[j]), mean_matches=float(shuffled[:,j].mean()),
                    interval=np.percentile(shuffled[:,j],[2.5,97.5]).tolist(),
                    fraction_ge=float(np.mean(shuffled[:,j]>=observed[j]))) for j,k in enumerate(METHODS)})


def vectors(rows, key):
    groups = group(rows,key)
    values = []
    for block in groups.values():
        # Per cluster, total and then paired release and error counts.
        v = [len(block)]
        for method in METHODS:
            d = metrics(block,method)
            v.extend([d["released"],d["mismatched"]])
        values.append(v)
    return list(groups), np.array(values,dtype=float)


def intervals(x):
    valid = x[np.isfinite(x)]
    if not len(valid):
        return dict(undefined=len(x),interval=None,p05=None,p95=None)
    a,b,c,d = np.percentile(valid,[2.5,5,95,97.5])
    return dict(undefined=len(x)-len(valid),interval=[float(a),float(d)],p05=float(b),p95=float(c))


def contrasts(draws):
    out = {"gain":(draws[:,3]-draws[:,4]-draws[:,1]+draws[:,2])/draws[:,0]}
    for j,k in enumerate(METHODS):
        release = draws[:,2*j+1]
        out[k+"_risk"] = np.divide(draws[:,2*j+2],release,
                  out=np.full(len(draws),np.nan),where=release>0)
        out[k+"_coverage"] = release/draws[:,0]
    return out


def uncertainty(rows, key):
    rng = np.random.default_rng(42)
    totals, omitted, groups, within = [], [], {}, {}
    for source,block in group(rows,"source").items():
        names, array = vectors(block,key)
        n = len(array)
        groups[source] = n
        draws = np.empty((REPS,array.shape[1]))
        for i in range(0,REPS,100):
            idx = rng.integers(n,size=(min(100,REPS-i),n))
            draws[i:i+100] = array[idx].sum(axis=1)
        within[source] = {k:intervals(v) for k,v in contrasts(draws).items()}
        totals.append(draws*(len(block)/draws[:,[0]]))
        if key=="db":
            for name,unit in zip(names,array):
                omitted.append((name,unit))
    pooled = {k:intervals(v) for k,v in contrasts(sum(totals)).items()}
    result = dict(clusters=groups, pooled=pooled, within=within)
    if omitted:
        full = vectors(rows,key)[1].sum(axis=0)
        leave = contrasts(np.array([full-unit for _,unit in omitted]))
        result["leave_one_out"] = {k:dict(min=float(np.nanmin(v)),max=float(np.nanmax(v)),
                min_db=omitted[np.nanargmin(v)][0],max_db=omitted[np.nanargmax(v)][0])
                if np.isfinite(v).any() else None for k,v in leave.items()}
    return result


def shared_patterns(rows):
    """One weight per global shape, including shapes present in both sources."""
    shapes = group(rows,"shape")
    rng = np.random.default_rng(42)
    sources = group(rows,"source")
    blocks = []
    for src,part in sources.items():
        keys,arr = vectors(part,"shape")
        by_key = dict(zip(keys,arr))
        blocks.append((len(part),np.array([by_key.get(k,np.zeros(7)) for k in shapes])))
    pooled = np.zeros((REPS,7))
    for i in range(0,REPS,100):
        idx = rng.integers(len(shapes),size=(min(100,REPS-i),len(shapes)))
        for n,arr in blocks:
            draws = arr[idx].sum(axis=1)
            if np.any(draws[:,0]==0):
                raise ValueError("No support for a source in a shared-pattern draw")
            pooled[i:i+100] += draws*(n/draws[:,[0]])
    _,units = vectors(rows,"shape")
    macro = contrasts((units/units[:,[0]]).mean(axis=0,keepdims=True))
    return dict(unique=len(shapes),shared=sum(len(group(v,"source"))>1 for v in shapes.values()),
                macro={k:float(v[0]) if np.isfinite(v[0]) else None for k,v in macro.items()},
                pooled={k:intervals(v) for k,v in contrasts(pooled).items()})


def report(rows):
    groups = {"all":rows, **group(rows,"source")}
    rng = np.random.default_rng(42)
    def table(block):
        return {m:metrics(block,m) for m in METHODS}
    return dict(summary={k:table(v) for k,v in groups.items()},
                schemas={k:table(v) for k,v in group(rows,"db").items()},
                paired={k:transitions(v) for k,v in groups.items()},decision=decision(rows),
                secondary={k:secondary(v,rng) for k,v in group(rows,"source").items()},
                seed=42, repetitions=REPS, database=uncertainty(rows,"db"),
                pattern=uncertainty(rows,"shape"),shared_patterns=shared_patterns(rows))
