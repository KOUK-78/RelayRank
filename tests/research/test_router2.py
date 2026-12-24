import unittest
from types import SimpleNamespace

from adaptive_router import Candidate
import release_eval as base
from router2_data import witnessed,OUT
from router2_pfn import CHECKPOINT
from router2 import admissible,conditional_cutoff,counts,route,code_hashes,METHODS
from router2_policy import WitnessGate
from router2_eval import auc,rank,ALL


def answer(value):
    return Candidate((1,)+(0,)*29,((1,frozenset([((value,),1)])),))


class Router2Tests(unittest.TestCase):
    def test_witness(self):
        for v in (None,0,0.0,b"",""):
            self.assertFalse(witnessed(answer(v).signature))
        self.assertFalse(witnessed(None))
        self.assertFalse(witnessed(((1,frozenset()),)))
        for v in (-1,1,"0","A"):
            self.assertTrue(witnessed(answer(v).signature))

    def test_conditional_tie_and_source_abstention(self):
        rows=[(s,.8,1) for s in ("bird","spider") for _ in range(6)]
        self.assertEqual(conditional_cutoff(rows),.8)
        self.assertEqual(conditional_cutoff(rows[:6]),2.)
        self.assertEqual(conditional_cutoff(rows+[("bird",.8,0)]),2.)
        self.assertFalse(admissible(counts([("bird",1)]*100+[("spider",0)]*6)))
        self.assertEqual(conditional_cutoff(rows+[("bird",.7,0)]),.8)

    def test_gates_fail_closed(self):
        cuts=dict(logistic=2.,tabpfn=2.,gated_logistic=.4,gated_tabpfn=.6)
        scores=dict(logistic=.4,tabpfn=.6)
        x=[0]*62
        self.assertFalse(any(route(x,False,dict.fromkeys(scores),cuts).values()))
        x[0]=x[30]=x[60]=1
        self.assertTrue(route(x,True,scores,cuts)["intersection"])
        self.assertFalse(route(x,True,scores,cuts,False)["intersection"])
        self.assertFalse(route(x,False,scores,cuts)["gated_logistic"])
        x[60]=0
        self.assertFalse(route(x,True,scores,cuts)["gated_tabpfn"])
        with self.assertRaises(ValueError):
            route(x,True,dict(scores,tabpfn=float("nan")),cuts)

    def test_live_gate_and_optional_veto(self):
        model=SimpleNamespace(predict=lambda _: .80)
        both=WitnessGate(model,.7,.6)
        single=WitnessGate(model,.7)
        a=answer(3)
        self.assertTrue(single.decide("q",a,a).release)
        self.assertFalse(both.decide("q",a,a).release)
        self.assertFalse(both.decide("q",a,a,float("nan")).release)
        self.assertFalse(both.decide("q",a,answer(2),.9).release)
        self.assertFalse(both.decide("q",answer(0),answer(0),.9).release)
        self.assertFalse(both.decide("q",a,Candidate((),None),.9).release)
        self.assertTrue(both.decide("q",a,a,.6).release)

    def test_ranking_quota_and_ties(self):
        self.assertEqual(auc([.1,.1,.2],[0,1,1]),.75)
        self.assertIsNone(auc([.1],[1]))
        rows=[dict(task=k,source=k[0],executable=True,agreement=k=="b2",
                   scores=dict(logistic=.8,tabpfn=.8)) for k in ("b2","b1","s1")]
        rank(rows)
        self.assertEqual([r["task"] for r in rows if r["rank_tabpfn"]],["b1"])

    def test_public_evidence(self):
        if not (OUT/"report.json").is_file():
            self.skipTest("No local study")
        seal=base.read(OUT/"seal.json")
        self.assertEqual(seal["code"],code_hashes())
        self.assertEqual(seal["tabpfn"]["sha256"],CHECKPOINT)
        for name in ("report","sensitivity"):
            report=base.read(OUT/(name+".json"))
            self.assertEqual(report["decision_hash"],seal["decision_hash"])
            self.assertEqual(report["outcomes"],base.read(base.REPORT/(name+".json"))["outcomes"])
            for src,n in [("spider",500),("bird",669),("all",1169)]:
                table=report["summary"][src]
                self.assertEqual(set(ALL),set(table))
                for m,v in table.items():
                    self.assertEqual(v["calls"],2*n)
                    self.assertEqual(v["matched"]+v["observed_wrong"]+v["ungradable"]+v["withheld"],n)
                    if m.startswith("rank_"):
                        self.assertEqual(v["released"],table["agreement"]["released"])
                    if m in METHODS:
                        self.assertEqual(report["summary"]["all"][m]["released"],seal["released"].get(m,0))
