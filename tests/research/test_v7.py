import unittest
from experiments.v7 import check, policy, replay


def sample(i):
    x = [0]*62
    x[0] = x[30] = x[60] = 1
    return dict(task=str(i), db=str(i%5), features=x, witness=True, stable=True, changes=1,
                conflicts=0, tabpfn=.5, logistic=.5)


class Routing(unittest.TestCase):
    def test_ties_and_depth(self):
        self.assertEqual(policy.ranks([2,2,1]), {2:1,1:4})
        batch = [sample(i) for i in range(40)]
        d = policy.decide(batch)
        self.assertEqual(d, policy.decide(batch[::-1]))
        picks = [r for r in batch if d[r["task"]]["v7"]]
        self.assertEqual(len(picks), 6)
        self.assertEqual(len({r["db"] for r in picks}), 5)

    def test_gate(self):
        batch = [sample(i) for i in range(40)]
        for row in batch[1:]:
            row["stable"] = False
        self.assertEqual(sum(x["v7"] for x in policy.decide(batch).values()), 1)
        batch[0]["features"][60] = 0
        self.assertFalse(any(x["v7"] for x in policy.decide(batch).values()))

    def test_reject(self):
        for extra in [dict(match=1), dict(tabpfn=float("nan")), dict(witness=1), dict(changes=-1),
                      dict(logistic=None), dict(features=[0]*61), dict(checks=[])]:
            with self.assertRaises(ValueError):
                policy.decide([dict(sample(1), **extra)])
        with self.assertRaises(ValueError):
            policy.decide([sample(1), sample(1)])

    def test_batches(self):
        rows = [sample(i) for i in range(220)]
        blocks = list(replay.blocks(rows))
        self.assertEqual(blocks, list(replay.blocks(rows[::-1])))
        self.assertTrue(all(len({x["db"] for x in b}) == 1 and len(b)==40 for b in blocks))
        self.assertEqual(len({x["task"] for b in blocks for x in b}), 200)

    def test_unknowns(self):
        picks = policy.decide([sample(0)])
        r = replay.table([{"0":dict(db="0",picks=picks["0"])}], {"0":dict(db="0",match=None)})
        self.assertEqual(r["methods"]["v7"]["unknown"], 1)
        self.assertEqual(r["methods"]["v7"]["matched"], 0)

    def test_report(self):
        r = check.read("router_v7/report.json")
        check.check(r)
        r["panels"]["extension"]["methods"]["v7"]["matched"] += 1
        with self.assertRaises(ValueError):
            check.check(r)
