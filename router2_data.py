"""Private replay inputs for the exploratory release comparison. No held-out labels."""
import release_eval as base
import release_study as study

RUN = study.ROOT/"runtime/router_v2"
OUT = study.ROOT/"results/router_v2"


def witnessed(signature):
    """A result must contain at least one informative cell. Retain no cell values."""
    if signature is None:
        return False
    _,bag = signature[0]
    return any(v not in (None,0,"",b"") for row,_ in bag for v in row)


def prepare():
    rows, pairs = base.material()
    original = base.sealed(rows, pairs)
    development = {"fit","calibrate"}
    public = base.inputs(rows,development|{"evaluate"})
    train = base.inputs(rows,development,True)
    limited = base.limits().intersection(train)
    records, witnesses = [], {}
    for con,block in base.batches(rows,development|{"evaluate"}):
        for r in block:
            k = r["task"]
            a,b,x = base.observe(con,public[k],pairs[k])
            valid = a.signature is not None
            agreement = valid and a.signature==b.signature
            witnesses[k] = witnessed(a.signature)
            entry = dict(task=k,role=r["role"],valid=valid,agreement=agreement,features=x)
            if k in train:
                entry["match"] = base.label(con,pairs[k][0]["sql"],train[k],k in limited) if valid else None
            elif (valid,agreement)!=(original[k]["executable"],original[k]["agreement"]):
                raise ValueError("Candidate observations drifted")
            records.append(entry)
    if len(records)!=1565 or len(original)!=1169:
        raise ValueError("Incomplete roster")
    base.save(RUN/"features.json",records)
    base.save(RUN/"witness.json",witnesses)
    print("Witness flags",base.digest(witnesses))
    print("Paired replay ready",len(records),base.digest(records))


if __name__=="__main__":
    prepare()
