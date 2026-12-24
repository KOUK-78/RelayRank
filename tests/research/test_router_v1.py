"""Budget, separation, and offline evidence tests for the new routing experiment."""
import json
import unittest
from copy import deepcopy
from unittest.mock import Mock
import adaptive_router as ar
import external_eval as ev
import route_study as rs
from route_collect import ROOT,revision


class RouterV1(unittest.TestCase):
    def test_separation(self):
        records=rs.panel()
        train=[r for r in records if r["split"]=="train"]
        test=[r for r in records if r["split"]=="test"]
        self.assertEqual((len(train),len(test)),(192,96))
        self.assertEqual(len(set(r["task"] for r in records)),288)
        for db in rs.CARDS:
            self.assertEqual(sum(r["db"]!=db for r in train),168)
            self.assertEqual(sum(r["db"]==db for r in test),12)
            with self.assertRaises(ValueError):
                ar.fit_policy(train,db)
            with self.assertRaises(ValueError):
                ar.fit_policy([r for r in train+test if r["db"]!=db],db)

    def test_ledger(self):
        b=ar.Budget(lambda name:name)
        self.assertEqual(b.buy("revise"),"revise")
        with self.assertRaises(ValueError):
            b.buy("switch")
        self.assertEqual(b.calls,2)
        with self.assertRaises(ValueError):
            ar.Budget(lambda name:name).buy("draft")

    def test_calibration_ties_and_undefined(self):
        self.assertEqual(ar.cutoff([]),2)
        self.assertEqual(ar.cutoff([(.95,True)]*5),2)
        self.assertEqual(ar.cutoff([(.9,True)]*7+[(.9,False)]),2)
        self.assertEqual(ar.cutoff([(.9,True)]*9+[(.9,False)]),.9)
        self.assertIsNone(rs.metrics([{"policy":{"x":{"outcome":"withheld","decision":"stop","calls":1}}}],"x")["risk"])

    def test_revision_is_blind(self):
        row=dict(task="x",db="pets_1",question="Count pets",evidence="")
        self.assertIn("SELECT 1",revision(row,"SELECT 1"))
        with self.assertRaises(ValueError):
            revision(dict(row,gold="spoiler"),"SELECT 1")

    def test_four_paths_no_lookahead(self):
        with ev.fixtures("pets_1",ev.PUBLIC) as pool:
            first=ar.observe("How many pets?", "SELECT count(*) FROM Pets",pool)
            invalid=ar.observe("How many pets?", "DELETE FROM Pets",pool)
            p=object.__new__(ar.Policy)
            p.pre=Mock()
            p.post=Mock()
            p.post.predict.return_value=.96
            for probs,action,charge in [((.96,.1,.2),"draft",1),((.03,.04,.02),"stop",1),
                                         ((.35,.82,.3),"revise",2),((.4,.32,.78),"switch",2)]:
                p.pre.values.return_value=dict(zip(ar.ARMS,probs))
                buy=Mock(return_value=first)
                record=ar.dispatch("adaptive",first,buy,p,{False:.80})
                self.assertEqual((record["decision"],record["calls"]),(action,charge))
                if charge==1:
                    buy.assert_not_called()
                else:
                    buy.assert_called_once_with(action)
            self.assertIsNone(ar.dispatch("adaptive",first,lambda _:invalid,p,{False:.8})["release"])
            self.assertIsNone(ar.dispatch("adaptive",first,lambda _:first,p,{False:.99})["release"])

    def test_locked_policies(self):
        rs.validate()
        obj=json.loads((ROOT/"report.json").read_text())
        rs.check(obj)
        bad=deepcopy(obj)
        bad["rows"][0]["policy"]["adaptive"]["calls"]=3
        with self.assertRaises(ValueError):
            rs.check(bad)
        self.assertTrue(all(obj["summary"]["all"][m]["calls"]==192
                            for m in ("filtered","logistic","agreement","revise","switch")))
        if obj["tabpfn"]["status"]=="unavailable":
            self.assertNotIn("tabpfn",obj["summary"]["all"])

    def test_same_budget_original_study(self):
        doc=json.loads((ROOT/"strict.json").read_text())
        for key in ("repair","switch","qwen3","diagnostic","lr"):
            run=doc[key]["runs"]
            self.assertEqual([(r["task"],r["source"],r["calls"]) for r in run],
                             [(r["task"],r["source"],r["calls"]) for r in doc["lr"]["runs"]])
            self.assertEqual(sum(r["calls"] for r in run),45)
            self.assertEqual(sum(r["result"]=="verified" for r in run),doc[key]["metrics"]["verified"])


class ProjectionTests(unittest.TestCase):
    def test_simple_measure_first(self):
        from projection_study import align
        q = "List the average score for each team."
        sql = "SELECT team, AVG(score) AS mean FROM games GROUP BY team"
        result = align(q, sql)
        self.assertEqual(result, "SELECT AVG(score) AS mean, team FROM games GROUP BY team")
        self.assertEqual(align(q, result), result)

    def test_leave_ambiguous_or_complex_forms_unchanged(self):
        from projection_study import align
        q = "Find the maximum score for each team."
        sql = "SELECT team, MAX(score) FROM games GROUP BY team"
        for text, query in [(q, sql + " ORDER BY 1"), (q, sql + " HAVING COUNT(*)>1"),
                            (q, sql.replace("team,", "team, year,")),
                            ("List each team and its maximum score.", sql),
                            ("Find the maximum score per team, show team first.", sql),
                            ("Find the minimum score for each team.", sql)]:
            self.assertEqual(align(text, query), query)


if __name__=="__main__":
    unittest.main()
