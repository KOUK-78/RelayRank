"""Checks for ranking, reproducibility, train/test boundaries and the Week 2 lessons."""
from collections import Counter
import json
import math
import unittest
from unittest.mock import patch

import learned
from models import MODELS, ROOT
from policy import fit, decision
from rank import logistic, rank, ridge
import relay
from study import cases, evaluate
import week2


class Ranking(unittest.TestCase):
    def test_constant_column_and_first_gradient(self):
        info={}
        p=logistic([[1,7],[3,7]],[0,1],[3,7],info)
        self.assertTrue(math.isfinite(p))
        self.assertAlmostEqual(p,logistic([[1,7],[3,7]],[0,1],[3,99]))
        self.assertEqual(info["scales"],[1,1])
        self.assertEqual(info["gradients"],[0,-.5,0])
        self.assertAlmostEqual(info["weights"][1],1/6)
        self.assertAlmostEqual(info["after_first_step"],1/(1+math.exp(-1/6)))
        self.assertAlmostEqual(logistic([[9],[9]],[0,1],[9]),.5)
        self.assertAlmostEqual(ridge([[9],[9]],[-2,1],[9]),-.5)
        with self.assertRaises(ValueError):
            logistic([[1,2]], [1], [3])
        with self.assertRaises(ValueError):
            logistic([[1]], [1], [float("nan")])

    def test_synthetic_partial_rankings(self):
        d=json.loads((ROOT/"example.json").read_text())
        r=rank(d["arms"],d["rows"],d["query"])
        self.assertEqual([p["rows"] for p in r["comparisons"]],[4,3,4])
        self.assertAlmostEqual(sum(r["votes"].values()),3)
        self.assertEqual(r["order"],["verify_more","repair","switch"])

    def test_tie_missing_decisive_and_inverted(self):
        row=dict(id="a",x=[1],labels={"repair":"verified","switch":"abstain"})
        scores,comparison=learned.scores_for([row],[1],"rpc")
        self.assertEqual((comparison[0]["wins"],comparison[0]["estimate"]),(1,1))
        self.assertEqual(comparison[1]["source"],"unobserved")
        self.assertEqual((comparison[1]["n"],comparison[1]["ties"]),(0,0))
        row["labels"]["switch"]="verified"
        tie=learned.scores_for([row],[1],"rpc")[1][0]
        self.assertEqual((tie["n"],tie["ties"],tie["estimate"]),(1,1,.5))
        row["labels"]["repair"]="wrong"
        self.assertEqual(learned.scores_for([row],[1],"rpc")[1][0]["estimate"],0)
        self.assertIsNone(learned.scores_for([row],[1],"ridge")[0]["diagnostic"])
        with self.assertRaises(ValueError):
            learned.scores_for([row,row],[1],"rpc")

    def test_missing_evidence_forces_abstention(self):
        checks=[{"verdict":"fail"}]*4
        with patch("learned.training_rows",return_value=()):
            for method in learned.METHODS:
                result=learned.select("support.latest",MODELS[1],checks,method,2,0,(0,0),100)
                self.assertEqual(result["action"],"abstain")

    def test_no_future_fields(self):
        checks=[dict(verdict=v,future_time=999,answer="unavailable") for v in ("invalid","fail","pass","pass")]
        self.assertEqual(learned.features("support.latest",MODELS[1],checks),[1,1,2,2])

    def test_model_actions_and_budget(self):
        for method in learned.METHODS:
            r=relay.run("support.latest",MODELS[1],method,strict=True)
            self.assertEqual(r["decision"]["selected"],"diagnostic")
            self.assertTrue(r["gate"]["passed"])
            self.assertEqual(len(r["trace"]),2)
            with patch("learned.training_rows",side_effect=AssertionError):
                limited=relay.run("support.latest",MODELS[1],method,calls=1)
                passed=relay.run("shop.net",MODELS[0],method)
            self.assertIsNone(limited["answer"])
            self.assertEqual(passed["decision"]["action"],"draft")
            exhausted=relay.run("support.latest",MODELS[1],method,repair_s=10,switch_s=20,deadline_s=1)
            self.assertEqual(exhausted["decision"]["action"],"abstain")
        priced=relay.run("support.latest",MODELS[1],"ridge",price=10,repair_s=2,switch_s=2)
        self.assertEqual(priced["decision"]["action"],"abstain")

    def test_all_six_holdouts_excluded_before_any_grading(self):
        for family in learned.SCHEMAS:
            with self.subTest(family=family):
                learned.training_rows.cache_clear()
                relay.training_for.cache_clear()
                with patch("learned.grade",wraps=learned.grade) as labels, \
                     patch("relay.grade",wraps=relay.grade) as pairs, \
                     patch("learned.public",wraps=learned.public) as drafts:
                    train=learned.training_rows(family)
                    relay.training_for(family)
                    self.assertEqual(drafts.call_count,20)
                    self.assertEqual(labels.call_count,3*len(train))
                    self.assertEqual(pairs.call_count,2*len(train))
                    for func in (labels,pairs,drafts):
                        self.assertFalse(any(c.args[0].startswith(family+".") for c in func.call_args_list))
                    expected={r["task"]+"|"+r["source"] for r in cases()
                              if r["family"]!=family and r["bucket"][1]!="passed"}
                    self.assertEqual(expected,{r["id"] for r in train})
                    self.assertTrue(all(set(r)=={"id","x","labels"} for r in train))

    def test_live_and_replay_rankings_use_same_features(self):
        draft=relay.run("support.latest",MODELS[1],"rpc",strict=True)
        with patch("relay.generate",side_effect=[{"sql":t["candidate"]} for t in draft["trace"]]):
            live=relay.run("support.latest",MODELS[1],"rpc",port=12345,strict=True)
        self.assertEqual(live["decision"],draft["decision"])
        self.assertEqual(live["answer"],draft["answer"])


class Exercises(unittest.TestCase):
    def test_metrics_and_calls(self):
        all_stop=week2.totals([dict(result="abstain",action="abstain",calls=1)]*24)
        self.assertEqual(all_stop["coverage"],0)
        self.assertIsNone(all_stop["risk"])
        for name,verified,wrong,withheld,calls_used in [
            ("draft",2,1,21,24),("repair",2,1,21,45),("switch",3,2,19,45),
            ("qwen2",2,1,21,45),("qwen3",3,2,19,45)]:
            m=week2.totals(evaluate(cases(),name)["runs"])
            self.assertEqual((m["verified"],m["wrong"],m["abstain"],m["calls"]),
                             (verified,wrong,withheld,calls_used))
            self.assertAlmostEqual(m["risk"],wrong/(verified+wrong))
            self.assertAlmostEqual(m["verified_fraction"],verified/24)

    def test_posterior_hand_calculation(self):
        evidence=week2.costs(cases())
        expected=[1,1,1,10,37,1,1,1,1]
        for p,n in zip(evidence["posterior"],expected,strict=True):
            self.assertAlmostEqual(p,n/54)
        decision0=decision(fit([("abstain","abstain")]*4+[("abstain","verified")]))
        self.assertAlmostEqual(decision0["scores"]["repair"],-1/18)
        self.assertAlmostEqual(decision0["scores"]["switch"],1/9)
        a,b=[s["results"] for s in evidence["scenarios"]]
        self.assertEqual(a["cautious"]["point"]["action"],"switch")
        self.assertEqual(b["cautious"]["point"]["action"],"abstain")
        self.assertAlmostEqual(b["cautious"]["point"]["scores"]["switch"],1/9-.16)
        self.assertEqual(a["switch"]["metrics"],b["switch"]["metrics"])
        self.assertEqual((a["cautious"]["metrics"]["abstain"],b["cautious"]["metrics"]["abstain"]),(20,21))

    def test_evidence_and_comparison(self):
        data,runs=week2.report()
        self.assertEqual(len(runs),24*len(relay.OPTIONS)*2)
        self.assertEqual(len({(r["task"],r["source"],r["strict"],r["policy"]) for r in runs}),len(runs))
        self.assertEqual(set(Counter(r["family"] for r in runs).values()),{4*len(relay.OPTIONS)*2})
        expected={"rpc_strict":(3,0,21,45),"ridge_strict":(3,0,21,39),"diagnostic_strict":(4,0,20,45)}
        for name,values in expected.items():
            m=data["comparison"][name]["metrics"]
            self.assertEqual(tuple(m[k] for k in ("verified","wrong","abstain","calls")),values)
        self.assertEqual(data["comparison"]["rpc_strict"]["versus_guided"]["fewer"],1)
        for path,content in week2.exports(data,runs).items():
            self.assertEqual(content,(ROOT/"results"/path).read_text(encoding="utf8"),path)
