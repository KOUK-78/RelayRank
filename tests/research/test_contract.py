"""Regression tests for the separate contract experiment and its fail-closed release path."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import contract_report as report
import contract_study as study
import robust_replay as robust
import signed_ids as signed
from id_contract import decide, transform
from verify_sql import execute_fixture


class ContractTests(unittest.TestCase):
    def test_projection_is_sql_and_does_not_repair_wrong_membership(self):
        schema = "CREATE TABLE tags(id INTEGER PRIMARY KEY); CREATE TABLE hits(id INTEGER);"
        data = {"tags": [(1,), (2,), (5,)], "hits": [(5,), (8,), (1,), (5,), (None,)]}
        sql = transform("SELECT id FROM hits;", "tags", "registered")
        self.assertEqual(execute_fixture(schema, data, sql), [1, 5])
        self.assertNotEqual(execute_fixture(schema, data, sql), [2, 5])
        for bad in ["SELECT id, id FROM hits", "SELECT random() FROM hits",
                    "SELECT id FROM sqlite_master"]:
            self.assertIsNone(execute_fixture(schema, data, transform(bad, "tags", "registered")))

    def test_rewrite_boundaries(self):
        for bad in ("", None, "DELETE FROM hits", "SELECT 1; SELECT 2", "SELECT 1)--",
                    "SELECT 1 /* hidden */", "SELECT 2) UNION SELECT (1", "SELECT (2", "SELECT '1'",
                    "SELECT 1" + " " * 2100, "SELECT 1" + " + 0" * 501):
            self.assertIsNone(transform(bad, "tags", "registered"), bad)
        for parent, rule in (("tags", "unknown"), ("tags;DROP", "raw")):
            with self.assertRaises(ValueError):
                transform("SELECT 1", parent, rule)

    def test_gate_is_terminal(self):
        revise = Mock(side_effect=AssertionError("gate feedback used"))
        gate = Mock(return_value=False)
        result = decide("SELECT 1", revise, parent="tags", rule="registered",
                        public_ok=lambda sql: True, gate_ok=gate)
        self.assertIsNone(result["answer"])
        self.assertEqual((result["state"], result["calls"]), ("gate_withheld", 1))
        gate.assert_called_once()
        revise.assert_not_called()

    def test_public_fallback_is_rechecked(self):
        raw = "SELECT 1"
        gate = Mock(return_value=True)
        result = decide(raw, None, parent="tags", rule="registered",
                        public_ok=lambda q: q == raw, gate_ok=gate)
        self.assertEqual(result["answer"], raw)
        gate.assert_called_once_with(raw)

    def test_budget_and_empty_candidates(self):
        revise = Mock(return_value="")
        checks = dict(parent="tags", rule="registered", public_ok=lambda q: False,
                      gate_ok=Mock(side_effect=AssertionError("invalid gated")))
        self.assertEqual(decide("", revise, budget=1, **checks)["calls"], 1)
        revise.assert_not_called()
        self.assertEqual(decide("", revise, **checks)["state"], "public_withheld")
        revise.assert_called_once_with()
        for bad in [True, 0, 3]:
            with self.assertRaises(ValueError):
                decide("", revise, budget=bad, **checks)

    def test_undefined_risk_and_penalty(self):
        row = {"state": "public_withheld", "outcome": "withheld", "calls": 2}
        self.assertIsNone(report.totals([row])["risk"])
        score = report.totals([row, dict(state="released", outcome="wrong", calls=1)])
        self.assertEqual((score["coverage"], score["risk"], score["utility"]), (.5, 1, -1.025))
        self.assertEqual(report.sign_flip([0] * 10), 1)
        self.assertEqual(report.sign_flip([1, 1, 0]), .5)
        self.assertEqual(report.sign_flip([1, -1, 0]), 1)

    def test_historical_replay_reproduced(self):
        result = report.analyse(report.development_index(), False)
        for name, v, calls in (("raw_2", 4, 45), ("distinct_2", 5, 43), ("registered_2", 6, 43)):
            stats = result["summary"][name]
            self.assertEqual((stats["verified"], stats["wrong"], stats["calls"]), (v, 0, calls))
        self.assertEqual(result["primary"]["lost_verified"], 0)
        self.assertEqual(result["primary"]["family_sign_flip"], 1)

    def test_oracles_and_split(self):
        self.assertEqual(study.preflight(), 1200)
        self.assertTrue(set(study.PUBLIC).isdisjoint(study.GATE + study.AUDIT))
        self.assertTrue(set(study.GATE).isdisjoint(study.AUDIT))

    def test_collection_order_completeness_and_provenance(self):
        log = study.read_log(study.BASE)
        self.assertIsNone(study.walk(log)[1])
        self.assertIsNotNone(study.walk(log[:-1])[1])
        with self.assertRaises(ValueError):
            study.walk(log + [log[0]])
        for field in ("model", "digest", "prompt_hash", "prompt", "source_model", "task",
                      "options", "branch", "split"):
            with self.assertRaises(ValueError):
                study.walk([{**log[0], field: "changed"}])
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            study.write_new(folder / "seal.json", study.read(study.BASE / "seal.json"))
            (folder / "calls.jsonl").write_text("{}\n", encoding="utf8")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                study.load(folder)

    def test_sealed_cannot_be_recollected(self):
        with patch.object(study, "private_server") as server:
            with self.assertRaisesRegex(ValueError, "sealed"):
                study.collect(study.BASE, 21640)
            server.assert_not_called()

    def test_audit_and_gate_boundaries(self):
        original = study.failure
        def monitored(task, sql, seeds):
            self.assertIn(seeds, [study.PUBLIC, study.GATE])
            return original(task, sql, seeds)
        with patch.object(study, "failure", side_effect=monitored):
            index = study.load()
            for task in study.TASKS:
                for source in study.MODELS:
                    decision = study.replay(index, task, source, "registered")
                    self.assertLessEqual(decision["calls"], 2)
                    self.assertEqual(decision["state"] == "released", decision["answer"] is not None)

    def test_report_uses_every_start(self):
        frozen = study.read(report.REPORT)
        self.assertEqual(frozen["seal"], study.read(study.BASE / "seal.json"))
        for cohort, n in (("development", 24), ("prospective", 40)):
            rows = frozen[cohort]["starts"]
            self.assertEqual(len(rows), 6 * n)
            self.assertTrue(all(1 <= r["calls"] <= r["budget"] for r in rows))
            self.assertEqual(sum(report.contrast(rows)["transitions"].values()), n)
            with self.assertRaises(ValueError):
                report.contrast(rows[:-1])
            duplicate = copy.deepcopy(rows[-1])
            with self.assertRaises(ValueError):
                report.contrast(rows + [duplicate])

    def test_renaming_checks_each_position_and_keeps_dangling_keys(self):
        for family, d in study.DOMAINS.items():
            variations = list(robust.variants(family))
            self.assertEqual(len(variations), 24)
            for column in range(6):
                ids = {v[d.parent][column][0] for v in variations[:6]}
                self.assertEqual(ids, set(robust.KEYS))
            for v in variations[-6:]:
                self.assertTrue({None, 110, 121} <= {r[0] for r in v[d.child]})

    def test_additional_checks_catch_three_failures_without_audit_access(self):
        index = study.load()
        with patch.object(robust, "challenge", side_effect=AssertionError("Audit used in serving")):
            for task, state in [("league.total", "signed_gate_withheld"),
                                ("transit.window", "signed_gate_withheld"),
                                ("transit.transfer", "rename_withheld")]:
                result = robust.serve(index, task, study.MODELS[0])
                self.assertEqual((result["answer"], result["state"], result["calls"]), (None, state, 1))
            fixed = robust.serve(index, "parcel.late", study.MODELS[0])
            self.assertIn("INTERSECT SELECT id", fixed["answer"])
            self.assertEqual(fixed["calls"], 2)
            self.assertIsNone(robust.serve(index, "parcel.late", study.MODELS[0], budget=1)["answer"])

    def test_follow_up_uses_new_databases(self):
        groups = [study.PUBLIC, study.GATE, study.AUDIT, signed.EXTRA_GATE, signed.CHALLENGE, robust.AUDIT]
        self.assertEqual(len(set().union(*groups)), sum(map(len, groups)))
        # Retain the frozen seeds. Transit has one repeated empty-child fixture.
        seen = {}
        collisions = []
        for family in study.DOMAINS:
            for seed in robust.AUDIT:
                key = (family, study.encode(robust.challenge(family, seed)))
                if key in seen:
                    collisions.append((family, seen[key], seed))
                seen[key] = seed
        self.assertEqual(collisions, [("transit", 8040, 8080)])
        self.assertEqual(len(seen), 959)
        result = study.read(robust.OUTPUT)
        self.assertEqual(result["paired"]["lost_verified"], 0)
        self.assertEqual(result["paired"]["new_wrong"], 0)
        self.assertEqual(result["paired"]["verified_delta"], 8)

    def test_deduplicated_transit_grades_are_identical(self):
        index = study.load()
        for row in study.read(robust.OUTPUT)["starts"]:
            task = row["task"]
            if not task.startswith("transit."):
                continue
            answer = robust.serve(index, task, row["source"], row["rule"])["answer"]
            if answer is None:
                self.assertEqual(row["outcome"], "withheld")
                continue
            results = set()
            for seed in robust.AUDIT:
                if seed == 8080:
                    continue
                data = robust.challenge("transit", seed)
                observed = execute_fixture(study.TASKS[task][0].schema, data, answer)
                results.add(observed == study.expected(task, data))
            self.assertEqual(row["outcome"], "verified" if results == {True} else "wrong")


if __name__ == "__main__":
    unittest.main()
