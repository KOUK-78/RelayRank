"""Second exploratory protocol. Original four checks, optional extra gate, fresh final audit."""
from functools import lru_cache
from verify_sql import inside,expected,run_sql


def augmented(family,key):
    data=inside(family,key)
    if family=="graph":
        # A dangling endpoint is absent from cities. The original generator used NULLs only.
        source=data["cities"][key%len(data["cities"])][0]
        data["routes"].extend([(source,99),(98,source)])
    return data


@lru_cache(maxsize=512)
def stress(task,sql):
    family=task.split(".")[0]
    for key in range(2000,2008):
        data=augmented(family,key)
        got=run_sql(family,data,sql)
        want=expected(task,data)
        if got!=want:
            return {"passed":False,"key":key,"expected":want,"observed":got}
    return {"passed":True}


@lru_cache(maxsize=512)
def fresh_count(task,sql):
    family=task.split(".")[0]
    n=0
    for key in range(3000,3048):
        data=augmented(family,key)
        n+=run_sql(family,data,sql)==expected(task,data)
    return n
