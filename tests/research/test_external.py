"""Offline tests for the transfer pilot. No public split or model installation needed."""
from copy import deepcopy
import csv
import json
import unittest

import external_eval as ev
from external_sensitivity import equivalent
from external_inputs import CARDS, ROOT, prompt


class TransferTests(unittest.TestCase):
    def test_manifest_and_summary(self):
        panel = ev.plan()["tasks"]
        self.assertEqual(len({r["task"] for r in panel}), 192)
        self.assertEqual({k:len(v) for k,v in ev.group(panel)}, dict.fromkeys(CARDS, 24))
        data = json.loads((ROOT/"report.json").read_text(encoding="utf8"))
        ev.verify(data)
        bad = deepcopy(data)
        bad["rows"][0]["fallback"]["calls"] = 3
        with self.assertRaises(ValueError):
            ev.verify(bad)

    def test_blinding(self):
        r = dict(task="spider:0", db="concert_singer", question="How many singers?", evidence="")
        self.assertIn(r["question"], prompt(r))
        with self.assertRaises(ValueError):
            prompt(dict(r, sql="SELECT count(*) FROM singer"))
        self.assertFalse(set(ev.PUBLIC) & set(ev.AUDIT))

    def test_no_unbounded_or_mutating_queries(self):
        with ev.fixtures("flight_2", [0]) as pool:
            db = pool[0]
            for sql in ("DROP TABLE airlines", "SELECT 1;DELETE FROM airlines", "PRAGMA database_list",
                        "SELECT * FROM sqlite_schema", "SELECT random()", "WITH q AS (SELECT 1) DELETE FROM flights",
                        "SELECT COUNT(*) FROM flights a, flights b, flights c, flights d, flights e"):
                self.assertIsNone(ev.execute(db, sql), sql)
            self.assertIsNotNone(ev.execute(db, "SELECT COUNT(*) FROM AIRLINES"))

    def test_bag_multiplicity_width_and_order(self):
        with ev.fixtures("pets_1", [0]) as pool:
            db = pool[0]
            a, b = "SELECT 1 UNION ALL SELECT 2", "SELECT 2 UNION ALL SELECT 1"
            self.assertEqual(ev.execute(db, a), ev.execute(db, b))
            self.assertNotEqual(ev.execute(db, a, True), ev.execute(db, b, True))
            self.assertNotEqual(ev.execute(db, "SELECT 1 UNION ALL SELECT 1"), ev.execute(db, "SELECT 1"))
            self.assertNotEqual(ev.execute(db, "SELECT 1,2 WHERE 0"), ev.execute(db, "SELECT 1 WHERE 0"))
            self.assertNotEqual(ev.execute(db, "SELECT NULL"), ev.execute(db, "SELECT 0"))
        self.assertFalse(ev.ordered("SELECT * FROM (SELECT 1 ORDER BY 1)"))
        self.assertFalse(ev.ordered("SELECT 'ORDER BY', rank() OVER (ORDER BY 1)"))
        self.assertTrue(ev.ordered("SELECT (SELECT 1) ORDER BY 1"))

    def test_agreement_and_budgets(self):
        with ev.fixtures("concert_singer", ev.PUBLIC) as pool:
            sql = "SELECT Name FROM singer"
            both = ev.route(pool, sql, sql)
            self.assertEqual(both["fallback"], [0, 1])
            self.assertEqual(both["agreement"], [0, 2])
            self.assertEqual(ev.route(pool, "", sql)["fallback"], [1, 2])
            self.assertEqual(ev.route(pool, "", "")["fallback"], [None, 2])
            for constant in ("SELECT 42", "SELECT Name FROM singer WHERE 0"):
                self.assertEqual(ev.route(pool, constant, constant)["agreement"], [None, 2])
            self.assertEqual(ev.route(pool, sql, "SELECT Country FROM singer")["agreement"], [None, 2])

    def test_risk_undefined(self):
        row = {"draft": {"outcome":"withheld", "calls":1}}
        self.assertIsNone(ev.summarize([row], "draft")["risk"])
        self.assertEqual(ev.summarize([row], "draft")["coverage"], 0)

    def test_fixed_column_permutation_across_databases(self):
        left = [(2, ((1, 2),)), (2, ((3, 4),))]
        swapped = [(2, ((2, 1),)), (2, ((4, 3),))]
        self.assertTrue(equivalent(left, swapped, True))
        self.assertFalse(equivalent(left, [left[0], swapped[1]], True))
        self.assertFalse(equivalent(left, None, True))

    def test_published_csv_and_sensitivity(self):
        primary = json.loads((ROOT/"report.json").read_text(encoding="utf8"))
        sensitive = json.loads((ROOT/"sensitivity.json").read_text(encoding="utf8"))
        self.assertEqual(sensitive["primary"], ev.digest(primary))
        expected = {(r["task"], rule):r[rule] for r in primary["rows"] for rule in ev.RULES}
        recovered = {key:set() for key in ev.RULES}
        with (ROOT/"outcomes.csv").open(encoding="utf8", newline="") as f:
            for line in csv.DictReader(f):
                task = line["benchmark"]+":"+line["row"]
                rule = line["policy"]
                cell = expected.pop((task, rule))
                self.assertEqual((line["outcome"], int(line["calls"])), (cell["outcome"], cell["calls"]))
                if line["match_if_columns_permuted"] == "True" and cell["outcome"] != "match":
                    self.assertEqual(cell["outcome"], "mismatch")
                    recovered[rule].add(task)
        self.assertFalse(expected)
        self.assertEqual(recovered, {r:set(ts) for r,ts in sensitive["additional_matches"].items()})


if __name__ == "__main__":
    unittest.main()
