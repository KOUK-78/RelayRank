"""Checks on the public rule and aggregate artifacts. No data downloads or models."""
import hashlib
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

import release_eval as base
from router2_data import witnessed
from router3_eval import PANEL, bootstrap, success
from router3_panel import OUT, CHECKPOINT, BIRD, SPIDER, FILES
from router3_rule import METHODS, RANKERS, assess, choose


def sample(i):
    x=[0]*62
    for j in (0,2,3,30,32,33,60):
        x[j]=1
    return dict(task=str(i),db=str(i%2),features=x,witness=True,logistic=.5,tabpfn=.5)


class TransferRuleTests(unittest.TestCase):
    def test_shape_and_priority(self):
        x=sample(0)["features"]
        flags,p=assess(x,True)
        self.assertTrue(all(flags.values()))
        self.assertEqual(p,8)
        x[29]=x[39]=x[41]=x[52]=1
        flags,p=assess(x,True)
        self.assertEqual(p,6)
        self.assertFalse(flags["guided"])
        for ix in (0,30,60):
            a=x.copy()
            a[ix]=0
            self.assertFalse(assess(a,True)[0]["witness"])
        with self.assertRaises(ValueError):
            assess(x[:-1],True)

    def test_real_sqlite_agreements(self):
        with closing(sqlite3.connect(":memory:")) as db:
            for sql,expected in [
                ("SELECT 0",False), ("SELECT NULL",False), ("SELECT ''",False),
                ("SELECT 1 WHERE 0",False), ("SELECT -1",True), ("SELECT '0'",True)]:
                a,_,x=base.observe(db,"Return the value",[{"sql":sql}]*2)
                flags,_=assess(x,witnessed(a.signature))
                self.assertTrue(flags["agreement"])
                self.assertEqual(flags["compact"],expected)
            a,_,x=base.observe(db,"Return values",[{"sql":"SELECT 1 UNION ALL SELECT 1"},{"sql":"SELECT 1"}])
            self.assertFalse(assess(x,witnessed(a.signature))[0]["agreement"])
            for n in (10,11):
                sql=" UNION ALL ".join(["SELECT 2"]*n)
                a,_,x=base.observe(db,"Return values",[{"sql":sql}]*2)
                self.assertEqual(assess(x,True)[0]["compact"],n==10)

    def test_tie_stability_and_rounding(self):
        batch=[sample(i) for i in range(461)]
        rows=choose(batch)
        self.assertEqual(rows,choose(reversed(batch)))
        ids=sorted(rows,key=lambda k:hashlib.sha256(("42/"+k).encode()).digest())
        for m in RANKERS:
            self.assertEqual({k for k,v in rows.items() if v[m]},set(ids[:70]))
        for v in rows.values():
            self.assertEqual(v["calls"],2)
        self.assertEqual(sum(v["rule"] for v in choose(batch[:20]).values()),3)
        self.assertEqual(sum(v["within_rule"] for v in choose(batch[:20]).values()),4)

    def test_empty_and_sparse(self):
        self.assertEqual(choose([]),{})
        batch=[sample(i) for i in range(20)]
        for item in batch[1:]:
            item.update(witness=False,logistic=1.,tabpfn=1.)
        batch[-1]["features"][60]=0
        rows=list(choose(batch).values())
        for m in RANKERS:
            self.assertEqual(sum(r[m] for r in rows),1)
        self.assertEqual(sum(r["equal_tabpfn"] for r in rows),19)
        for v in rows:
            v.update(match=None,db="x")
            for m in METHODS:
                v[m]=False
        self.assertTrue(all(r["undefined"]==10000 for r in bootstrap(rows).values()))

    def test_invalid_input(self):
        for value in (-.01,1.01,float("nan"),float("inf")):
            with self.assertRaises(ValueError):
                choose([dict(sample(1),tabpfn=value)])
        with self.assertRaises(ValueError):
            choose([sample(0),sample(0)])

    def test_joint_target(self):
        reference=dict(risk=.2)
        self.assertTrue(success(dict(coverage=.15,risk=.10),reference))
        for c,r in [(0,None),(.149,.08),(.2,.101)]:
            self.assertFalse(success(dict(coverage=c,risk=r),reference))
        self.assertFalse(success(dict(coverage=.15,risk=.1),dict(risk=.1)))


class TransferArtifacts(unittest.TestCase):
    def test_lock(self):
        doc=base.read(OUT/"panel.json")
        self.assertEqual(base.digest(doc),PANEL)
        self.assertEqual(set(doc["databases"]),set(BIRD+SPIDER))
        self.assertEqual(doc["counts"],dict(bird=461,spider=412))
        self.assertEqual(doc["checkpoint"],CHECKPOINT)
        self.assertEqual(len({r["prompt"] for r in doc["rows"]}),873)
        for p in FILES:
            raw=(Path(__file__).resolve().parents[2]/p).read_bytes().replace(b"\r\n",b"\n")
            self.assertEqual(hashlib.sha256(raw).hexdigest(),doc["code"][p],p)

    def test_paired_results(self):
        seal=base.read(OUT/"seal.json")
        self.assertEqual(seal["panel"],PANEL)
        a,b=[base.read(OUT/name) for name in ("report.json","sensitivity.json")]
        self.assertEqual(a["seal"],base.digest(seal))
        self.assertEqual(b["seal"],a["seal"])
        self.assertEqual(a["generation"],b["generation"])
        self.assertEqual(set(a["schemas"]),set(BIRD+SPIDER))
        for src,n in (("bird",461),("spider",412),("all",873)):
            table=a["summary"][src]
            self.assertEqual(set(table),set(METHODS))
            self.assertEqual(table["agreement"]["released"],table["equal_tabpfn"]["released"])
            self.assertEqual(table["agreement"]["released"],table["equal_logistic"]["released"])
            if src!="all":
                for m in RANKERS:
                    cap=min((15*n+99)//100,table["witness"]["released"])
                    self.assertEqual(table[m]["released"],cap)
                    self.assertEqual(a["target"][src][m],success(table[m],table["agreement"]))
            for m,r in table.items():
                alt=b["summary"][src][m]
                self.assertEqual(r["n"],n)
                self.assertEqual(r["calls"],2*n)
                self.assertEqual(r["matched"]+r["observed_wrong"]+r["ungradable"]+r["withheld"],n)
                self.assertEqual(alt["released"],r["released"])
                self.assertLessEqual(alt["ungradable"],r["ungradable"])
                self.assertGreaterEqual(alt["matched"],r["matched"])
                self.assertGreaterEqual(alt["observed_wrong"],r["observed_wrong"])
