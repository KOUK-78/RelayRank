import unittest
from load_replay import classify, summary


class LoadReplay(unittest.TestCase):
    def setUp(self):
        self.expected = dict(spec={"calls":1},decision={"action":"trust"},state="public_pass",
                             gate={"passed":True}, trace=[{"candidate":"SELECT 1"}])

    def test_release_identity(self):
        self.assertEqual(classify(200,dict(self.expected,answer="SELECT 1"),self.expected),"released")
        self.assertEqual(classify(200,dict(self.expected,answer="SELECT 2"),self.expected),"invalid")
        self.expected["spec"]["calls"] = 0
        self.assertEqual(classify(200,dict(self.expected,answer="SELECT 1"),self.expected),"invalid")

    def test_refusal(self):
        self.expected.update(state="abstain",gate=None)
        self.assertEqual(classify(200,self.expected,self.expected),"withheld")
        for status in [200,429]:
            self.assertEqual(classify(status,dict(self.expected,answer="SELECT 1"),self.expected),"invalid")

    def test_denominators(self):
        result = summary([("busy",.1),("released",4),("withheld",2)],2)
        self.assertEqual(result["completed_per_s"],1)
        self.assertEqual(result["completed_ms"]["p95"],4)
        self.assertTrue(result["passed"])
        self.assertFalse(summary([("busy",.1)],1)["passed"])
        self.assertFalse(summary([("released",2),("timeout",3)],1)["passed"])
