import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from day1 import run
from mastery import next_action
from relay import run as route


class FailClosed(unittest.TestCase):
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
