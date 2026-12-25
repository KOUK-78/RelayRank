import json
from itertools import combinations
from pathlib import Path
import unittest

from experiments.cutoff_audit import distribution, check_order


class Cutoff(unittest.TestCase):
    def test_exhaustive(self):
        result = distribution(28, 26, 4, 2, 2, 27, 18)
        possible = [26+sum(pair) for pair in combinations([1,1,0,0],2)]
        self.assertEqual(result["mean"], sum(possible)/len(possible))
        self.assertAlmostEqual(result["above_27"], 1/6, places=6)

    def test_report(self):
        data = json.loads((Path(__file__).resolve().parents[2]/"results/cutoff_audit/cutoffs.json").read_text())
        rule = distribution(**data["rule"])
        self.assertEqual((rule["minimum"],rule["maximum"],rule["mean"]), (26,29,27.75))
        self.assertEqual(distribution(**data["tabpfn"])["equal_27"],1)
        self.assertEqual(distribution(**data["compact_quota"])["minimum"],24)

    def test_bad_data(self):
        with self.assertRaises(ValueError):
            distribution(29,26,1,1,1,28,30)
        with self.assertRaises(ValueError):
            check_order([{"task":"x"}], {"tabpfn":[[0]*30]},
                        {"tabpfn":dict(fixed=0,tied=30,common_with_pfn=30)})
