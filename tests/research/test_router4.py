import itertools
import sqlite3
from contextlib import closing
from pathlib import Path
import unittest

import release_eval as base
from router4_eval import LOCK,aggregate,compare,tied
from router4_panel import OUT,SEEDS,lock
from router4_rule import METHODS,decide,flags,score


def example(i):
    x=[0]*62
    for j in (0,2,3,30,32,33,60):
        x[j]=1
    return dict(task=str(i),db=str(i//4),features=x,witness=True,stable=True,changes=1,conflicts=0,
                logistic=.3,tabpfn=.4)


class PublicRule(unittest.TestCase):
    def test_refuses_extra_inputs(self):
        for name in ["match","shape","reference","audit_a"]:
            with self.assertRaises(ValueError):
                decide([dict(example(0),**{name:True})])
        with self.assertRaises(ValueError):
            decide([example(0),example(0)])

    def test_sparse_or_invalid(self):
        batch=[dict(example(i),stable=False) for i in range(20)]
        batch[0]["stable"]=True
        batch[1]["witness"]=False
        d=decide(batch)
        self.assertEqual(sum(r["v4"] for r in d.values()),1)
        self.assertEqual(sum(r["v4_no_probes"] for r in d.values()),3)
        self.assertIsNone(score(dict(example(0),witness=False)))
        self.assertIsNone(score(dict(example(0),stable=False)))
        for j in (0,30,60):
            r=example(1)
            r["features"][j]=0
            self.assertFalse(decide([r])["1"]["v4"])

    def test_conflicts_and_changes(self):
        self.assertGreater(score(example(1)),score(dict(example(2),changes=0)))
        self.assertGreater(score(example(1)),score(dict(example(2),conflicts=1)))
        self.assertEqual(flags("Total or zero if absent","SELECT SUM(m) FROM tug"),1)
        self.assertEqual(flags("Total or zero if absent","SELECT coalesce(SUM(m),0) FROM tug"),0)
        self.assertEqual(flags("Missing codes","SELECT c FROM a WHERE c NOT IN (SELECT c FROM b)"),1)
        self.assertEqual(flags("List different sites","SELECT site FROM b"),1)
        self.assertEqual(flags("All tied winners","SELECT s FROM b ORDER BY x LIMIT 1"),1)

    def test_stability_and_count(self):
        batch=[example(i) for i in range(200)]
        d=decide(batch)
        self.assertEqual(d,decide(batch[::-1]))
        for m in ("v4","rule","compact_quota","logistic","tabpfn"):
            self.assertEqual(sum(r[m] for r in d.values()),30)
        self.assertEqual(sum(r["calls"] for r in d.values()),400)

    def test_sqlite_order_and_null(self):
        with closing(sqlite3.connect(":memory:")) as db:
            pair=[{"sql":"SELECT 1 UNION ALL SELECT 2"},{"sql":"SELECT 2 UNION ALL SELECT 1"}]
            self.assertTrue(compare(db,pair,False)[0])
            self.assertFalse(compare(db,pair,True)[0])
            pair=[{"sql":"SELECT NULL"},{"sql":"SELECT 0"}]
            self.assertFalse(compare(db,pair,False)[0])
            self.assertFalse(compare(db,[{"sql":"bad"}]*2,False)[0])

    def test_unknown_and_failure(self):
        self.assertIsNone(aggregate([1,None,1]))
        self.assertEqual(aggregate([1,0,None]),0)
        self.assertEqual(aggregate([1,1,1]),1)

    def test_exact_tie_probability(self):
        scores={str(i):i//5 for i in range(10)}
        losses={k:int(k in ["1","2","4"]) for k in scores}
        tie=tied(scores,losses,7)
        self.assertEqual((tie["min_errors"],tie["max_errors"]),(0,2))
        self.assertAlmostEqual(tie["expected_errors"],1.2)
        self.assertAlmostEqual(tie["probability_below_10"],.1)
        self.assertEqual(tied({},{},30),dict(shortfall=30))


class PublicStudy(unittest.TestCase):
    def test_panel(self):
        doc=base.read(OUT/"panel.json")
        self.assertEqual(base.digest(doc),LOCK)
        self.assertEqual(doc["code"],lock()["code"])
        self.assertEqual(len(doc["databases"]),50)
        for versions in doc["databases"].values():
            self.assertEqual(set(versions),{"original",*SEEDS})
            self.assertEqual(len(set(versions.values())),5)
        for key in ("task","shape","question","prompt"):
            self.assertEqual(len({r[key] for r in doc["rows"]}),200)
        for db in doc["databases"]:
            self.assertEqual(sum(r["db"]==db for r in doc["rows"]),4)

    def test_prior_sensitivity(self):
        report=base.read(OUT/"cutoff_summary.json")
        self.assertAlmostEqual(report["bird"]["compact_random"]["expected_errors"],70*9/88)
        self.assertEqual(report["spider"]["priority_tie"]["tied"],29)
        self.assertEqual(report["bird"]["unseen_bound"]["floor"],31)
        replay=base.read(OUT/"bird_replay.json")
        self.assertEqual(replay["new_calls"],0)
        self.assertEqual(replay["reranked"]["v4"]["released"],31)

    def test_report(self):
        result=base.read(OUT/"report.json")
        seal=base.read(OUT/"seal.json")
        self.assertEqual(result["seal"],base.digest(seal))
        self.assertEqual(seal["panel"],LOCK)
        self.assertEqual(len(result["by_schema"]),50)
        self.assertEqual(set(result["summary"]["all"]),set(METHODS))
        for m,r in result["summary"]["all"].items():
            one=result["single"][m]
            self.assertEqual(one["released"],r["released"])
            self.assertLessEqual(r["matched"],one["matched"])
            self.assertEqual(r["matched"]+r["observed_wrong"]+r["ungradable"]+r["withheld"],200)
            self.assertEqual(r["calls"],400)
            for key in ("n","released","matched","mismatched","calls"):
                self.assertEqual(sum(b[m][key] for b in result["by_schema"].values()),r[key])
        v=result["summary"]["all"]["v4"]
        self.assertEqual(result["success"],v["released"]==30 and v["matched"]>=28)
