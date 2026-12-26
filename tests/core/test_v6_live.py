from unittest import TestCase
from unittest.mock import patch
from catalog import QUESTIONS
from experiments.v6 import live, catalog_route as route
from experiments.v6.operations import compile_sql
from experiments.v6.grade_catalog import extra_pass
from experiments.v6.collect_live import schedule
from experiments.v6 import paired
from models import MODELS


class LiveTests(TestCase):
    def test_warm_order_is_counterbalanced_per_task(self):
        rows = list(paired.schedule())
        self.assertEqual(len(rows), 48)
        for task in QUESTIONS:
            order = [arm for _,name,arm in rows if name == task]
            self.assertEqual(set(order[:2]), {"sql","operation"})
            self.assertEqual(order[2:], order[:2][::-1])

    def test_balanced(self):
        pairs = list(schedule())
        self.assertEqual(len(pairs),96)
        self.assertEqual(len(set(pairs)),96)
        self.assertEqual(pairs[0][-1],pairs[25][-1])

    def test_reject_breakout(self):
        for value in ("", "p.id) OR 1=1 --", "x; SELECT 1", "(x", "WHERE true","1 /*"):
            self.assertEqual(live.assemble("course.one",value),"")
        self.assertFalse(compile_sql("course.one",True))
        self.assertFalse(compile_sql("course.one",0))
        with self.assertRaises(ValueError):
            route.route("unregistered")

    def test_withhold_late_or_ambiguous(self):
        with patch.object(route,"eligible",return_value=True):
            self.assertIsNone(route.route("support.latest")["answer"])
        with patch.object(route,"infer",return_value=(5,1)), \
             patch.object(route.time,"perf_counter",side_effect=[0,2.01]):
            row=route.route("support.latest",1,benchmark=True)
            self.assertEqual(row["passed"],1)
            self.assertIsNone(row["answer"])

    def test_no_fallback_or_retry(self):
        with patch.object(route,"infer",side_effect=TimeoutError) as model:
            row=route.route("course.one",1)
            self.assertEqual(model.call_count,1)
            self.assertEqual(row["checked"],0)
            self.assertIsNone(row["answer"])

    def test_intent_requires_gate_even_with_valid_choice(self):
        with patch.object(route,"infer",return_value=(1,2)):
            result = route.route("support.latest",1)
            self.assertIsNone(result["answer"])
            self.assertEqual(result["calls"],1)
            self.assertEqual(result["checked"],1)

    def test_wrong_order_or_partial_pass_fails_closed(self):
        partial = [dict(name=x,verdict="pass") for x in live.PUBLIC]
        for checks in (partial[:-1],partial[::-1],[]):
            with patch.object(route, "public",return_value=checks), patch.object(route,"stress") as stress:
                self.assertFalse(route.eligible("shop.net","SELECT 1"))
                stress.assert_not_called()

    def test_false_positive_fails_stress(self):
        record = dict(sql="p.id>0",output_tokens=3,wall_ms=0,load_ms=0,prompt_hash="example")
        with patch.object(live,"generate",return_value=record), \
             patch.object(live,"public",return_value=[dict(name=x,verdict="pass") for x in live.PUBLIC]), \
             patch.object(live,"stress",return_value={"passed":False}):
            row,_=live.decide(1,MODELS[0],"support.latest")
            self.assertEqual(row["reason"],"stress")
            self.assertIsNone(row["answer"])

    def test_catalog_checks_and_signed_ids(self):
        for task in QUESTIONS:
            row=route.route(task,deadline_ms=30000)
            self.assertEqual(row["calls"],0)
            self.assertEqual(row["checked"],6)
            self.assertIsNotNone(row["answer"],task)
            self.assertTrue(extra_pass(task,row["answer"]),task)
