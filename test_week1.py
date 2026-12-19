import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from day1 import run
from mastery import next_action
from relay import run as route
from practice import replay
from week1 import evidence
from models import ROOT
from tasks import QUESTIONS, check


class FailClosed(unittest.TestCase):
    def test_three_college_answers(self):
        statements = (ROOT/"college_answers.sql").read_text(encoding="utf8")
        sql = "\n".join(line for line in statements.splitlines() if not line.startswith("--"))
        queries = [q.strip() for q in sql.split(";") if q.strip()]
        self.assertEqual(len(queries), 3)
        for task, query in zip(QUESTIONS, queries, strict=True):
            with self.subTest(task=task):
                result = check(task, query) + check(task, query, extra=True)
                self.assertEqual([item.verdict for item in result], ["pass"] * 4)

    def test_practice_matches_day1(self):
        for calls in (1,2):
            with redirect_stdout(StringIO()) as captured:
                decision=run(calls)
            previous=[line for line in captured.getvalue().splitlines() if line=="SWITCH"]+[decision]
            self.assertEqual([a["action"] for a in replay(calls)],previous)

    def test_sql_and_counts(self):
        data=evidence()
        self.assertEqual(data["total"],18+72+21)
        for variants in data["sql"].values():
            self.assertEqual(variants["NOT EXISTS"]["verdict"],"pass")
            self.assertEqual(variants["invalid"]["verdict"],"invalid")
        combined=data["sql"]["combined"]
        self.assertEqual(combined["NOT IN"]["got"],[])
        self.assertEqual(combined["row filter"]["got"],[1,2,3])
        self.assertEqual(combined["NOT EXISTS"]["got"],[2,3])
    def test_no_zero_call_attempt(self):
        with self.assertRaises(ValueError), redirect_stdout(StringIO()):
            run(0)

    def test_incomplete_evidence(self):
        self.assertEqual(next_action([],1,1),"ABSTAIN")
        self.assertEqual(next_action(["pass"]*3,1,2),"SWITCH")

    def test_timed_out_live_draft(self):
        with patch("relay.generate", side_effect=TimeoutError):
            result=route("shop.net",port=21580)
        self.assertEqual(result["state"],"abstain")
        self.assertIsNone(result["answer"])

    def test_budget(self):
        result=route("support.latest","qwen3:8b","diagnostic",calls=1)
        self.assertEqual(len(result["trace"]),1)
        self.assertIsNone(result["answer"])


if __name__=="__main__":
    unittest.main()
