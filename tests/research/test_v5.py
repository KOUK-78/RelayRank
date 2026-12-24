from itertools import product
import unittest
import release_eval as base
from experiments.v5 import panel, policy, stats
from experiments.v5.evaluate import LOCK
from tests.research.test_router4 import example
from research_log import extract


class HybridTests(unittest.TestCase):
    def test_seal(self):
        a=base.read(panel.prev.OUT/"panel.json")
        b=base.read(panel.OUT/"panel.json")
        self.assertEqual(base.digest(b),LOCK)
        self.assertEqual(len(set(a["databases"])|set(b["databases"])),100)
        self.assertEqual(len({v["question"] for v in a["rows"]+b["rows"]}),400)
        self.assertEqual(sum(r["novel"] for r in b["rows"]),105)
        self.assertEqual(panel.lock()["code"],b["code"])

    def test_stability_and_conflicts(self):
        batch=[example(i) for i in range(6)]
        batch[0].update(tabpfn=.99,stable=False)
        batch[1].update(tabpfn=.97,conflicts=2)
        batch[2].update(tabpfn=.90,changes=2)
        batch[3].update(tabpfn=.98,witness=False)
        d=policy.decide(batch)
        self.assertTrue(d["2"]["v5"])
        self.assertTrue(d["1"]["stable_pfn"])
        self.assertFalse(d["0"]["v5"])
        self.assertFalse(d["3"]["v5"])
        self.assertEqual(policy.decide(batch[::-1]),d)
        self.assertEqual(sum(r["v5"] for r in d.values()),1)
        with self.assertRaises(ValueError):
            policy.decide([dict(batch[0],novel=True)])

    def test_sign_flip(self):
        for vals in [[1,-1,2,0,3],[0]*4,[1]*6,[-3,2,2]]:
            null=[sum(i*j for i,j in zip(signs,vals)) for signs in product((-1,1),repeat=len(vals))]
            self.assertEqual(stats.sign_flip(vals),sum(abs(x)>=abs(sum(vals)) for x in null)/len(null))
        self.assertEqual(stats.sign_flip([1]*6),.03125)
        self.assertEqual(stats.holm(dict(a=.005,b=.03,c=.04,d=.07)),dict(a=.02,b=.09,c=.09,d=.09))

    def test_aggregate_checks(self):
        report=base.read(panel.OUT/"report.json")
        s=report["summary"]
        self.assertEqual(report["seal"],base.digest(base.read(panel.OUT/"seal.json")))
        self.assertEqual(len(report["by_database"]),100)
        for m in policy.METHODS:
            self.assertEqual(s["all"][m]["calls"],800)
            for key in ("n","released","matched","observed_wrong","ungradable","calls","withheld"):
                self.assertEqual(s["all"][m][key],s["development"][m][key]+s["extension"][m][key])
                self.assertEqual(s["all"][m][key],sum(t[m][key] for t in report["by_database"].values()))
        for wave in s:
            for a,b in stats.CONTRASTS:
                test=report["tests"][wave][a+"_minus_"+b]
                self.assertEqual(test["net"],s[wave][a]["matched"]-s[wave][b]["matched"])
                self.assertTrue(0<=test["p"]<=test["holm"]<=1)
        extract("router_v5/report.json",report)
        s["all"]["rule"]["calls"]+=1
        with self.assertRaises(ValueError):
            extract("router_v5/report.json",report)
