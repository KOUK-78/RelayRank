import unittest
from unittest.mock import patch

from experiments.v8 import check, collect, evaluate, followup, policy
from tests.research.test_v7 import sample


class VotingTests(unittest.TestCase):
    def test_ties_quota_and_order(self):
        batch = [sample(i) for i in range(40)]
        d = evaluate.freeze_batch(batch)
        self.assertEqual(d,evaluate.freeze_batch(batch[::-1]))
        self.assertEqual(sum(x["v8"] for x in d.values()),6)
        self.assertTrue(all(not x["unanimous"] or x["v8"] for x in d.values()))

    def test_majority_cap(self):
        # Three shortlists of two can produce three majority decisions.
        batch = [sample(i) for i in range(10)]
        votes = {str(i):dict(rule=i in (0,1),logistic=i in (1,2),tabpfn=i in (0,2),v7=False)
                 for i in range(10)}
        batch[2]["changes"] = 2
        with patch.object(policy,"prior",return_value=votes):
            picks = policy.decide(batch)
        self.assertEqual(sum(x["v8"] for x in picks.values()),2)
        self.assertTrue(picks["2"]["v8"])
        self.assertFalse(any(x["unanimous"] for x in picks.values()))

    def test_abstain_and_narrow(self):
        r = sample(0)
        self.assertTrue(followup.narrow([r])["0"]["v8"])
        self.assertFalse(followup.narrow([r])["0"]["single_v8"])
        r["features"][2] = 1
        self.assertTrue(followup.narrow([r])["0"]["single_v8"])
        for change in (dict(stable=False),dict(witness=False),dict(conflicts=1)):
            d = evaluate.freeze_batch([dict(r,**change)])["0"]
            self.assertFalse(d["v8"] or d["matched_rule"])

    def test_reject_labels(self):
        for bad in (dict(match=1),dict(checks=[True]),dict(sql="SELECT 1")):
            with self.assertRaises(ValueError):
                policy.decide([dict(sample(0),**bad)])

    def test_reference_mapping(self):
        self.assertEqual(collect.fill("name0 name01",{"name0":"York"}),"York name01")
        g = {"restaurants":[dict(sentences=[dict(text="name0",variables={"name0":"York"})],
            sql=["SELECT RESTAURANTalias0.ID, LOCATIONalias0.RESTAURANT_ID"])]}
        q = evaluate.reference(dict(task="restaurants/0/0",question="York"),g)
        self.assertEqual(q,"SELECT RESTAURANTalias0.RESTAURANT_ID, LOCATIONalias0.RESTAURANT_ID")

    def test_counts(self):
        a = check.read(check.ROOT/"router_v8/report.json")
        f = check.read(check.ROOT/"router_v8/followup.json")
        check.check(a,f,check.read(check.ROOT/"router_v7/report.json"))
        a["panels"]["geography"]["methods"]["v8"]["wrong"] = 42
        with self.assertRaises(ValueError):
            check.check(a,f)
