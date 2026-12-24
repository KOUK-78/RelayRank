"""Method integrity, search semantics, two-call budget and paired evaluation."""
import unittest
from unittest.mock import patch
from collections import Counter

import rel_collect as collect
import rel_evaluate as ev
import relation_tasks as data
import rel_assets
import pair_gate
from solve_examples import solve
from example_search import Relation, Layout, constants, mask, observations, search
from models import MODELS
from verify_sql import execute_fixture


class SearchTests(unittest.TestCase):
    def test_mask_and_literals(self):
        self.assertEqual(mask([False, True, True, False, True]), 22)
        self.assertEqual(constants("x2 at least 2, less than 5 and -1 or 2"), (-1, 2, 5))
        with self.assertRaises(ValueError):
            Layout("clients;drop", ())

    def test_no_constant_answer(self):
        schema = Layout("accounts", (Relation("facts", ("n",), "fk"),))
        for expected in ([0, 1], []):
            self.assertIsNone(search(schema, (), [({"accounts": [(0,), (1,)], "facts": []}, expected)]).sql)

    def test_opaque_ids_and_missing_references(self):
        schema = Layout("owners", (Relation("events", ("v",), "owner_id"),
                                   Relation("tags", ("t",), "link_id", "events")))
        data = {"owners": [(-1,), (0,), (5,)], "events": [(3, -1, 7), (4, 0, None), (1, 42, 5)],
                "tags": [(3, 1), (3, 1), (1, 0), (None, 99), (4, 2)]}
        labels, observed = observations(schema, [(data, [-1, 0])])
        self.assertEqual(labels, [True, True, False])
        self.assertEqual(observed, [[[(7,)], [(None,)], []], [[(1,), (1,)], [(2,)], []]])
        with self.assertRaises(ValueError):
            observations(schema, [(data, [5, 5])])

    def test_renamed_nonbenchmark_tables(self):
        layout = Layout("accounts", (Relation("receipts", ("value",), "fk"),))
        samples = []
        for i in range(7):
            db = dict(accounts=[(-1,), (0,), (1,)],
                      receipts=[(-1, i), (0, 8 - i), (0, None), (99, 4)])
            samples.append((db, [j for j, v in [(-1, i), (0, 8-i)] if v >= 4]))
        ddl = "CREATE TABLE accounts(id INTEGER PRIMARY KEY); CREATE TABLE receipts(fk INTEGER, value INTEGER);"
        for seed in (None, 42):
            candidate = search(layout, (4,), samples, random_seed=seed)
            self.assertGreater(candidate.compatible, 0)
            for db, want in samples:
                self.assertEqual(execute_fixture(ddl, db, candidate.sql), want)
        self.assertEqual(search(layout, (4,), samples), search(layout, (4,), samples))

    def test_search_reads_public_only(self):
        ev.synth.cache_clear()
        original = ev.labeled
        def monitor(task, n):
            self.assertIn(n, ev.public_keys(task))
            return original(task, n)
        with patch.object(ev, "labeled", side_effect=monitor), patch.object(
                data, "reference", side_effect=AssertionError("reference used")):
            for task in ("transit.transfer", "shops.max", "studios.max"):
                ev.synth(task)
        with self.assertRaises(ValueError):
            ev.synth("shops.max", 3)

    def test_no_model_dependency_in_search_only(self):
        with patch.object(ev, "gate", return_value=True):
            decision = ev.decide({}, "transit.transfer", MODELS[1], "search24")
        self.assertEqual((decision["calls"], decision["state"]), (0, "released"))

    def test_gate_rejection_ends_run(self):
        task, source = "transit.transfer", MODELS[0]
        with patch.object(ev, "public_ok", return_value=True), patch.object(ev, "gate", return_value=False), \
                patch.object(ev, "synth", side_effect=AssertionError("Unexpected repair")):
            outcome = ev.decide({(task, source, "draft"): "SELECT 1"}, task, source)
        self.assertEqual((outcome["calls"], outcome["state"], outcome["answer"]), (1, "gate_withheld", None))

    def test_no_revision_past_budget_or_imputation(self):
        t, src = "shops.max", MODELS[0]
        with patch.object(ev, "public_ok", return_value=False):
            index = {(t, src, "draft"): "SELECT 1"}
            self.assertEqual(ev.decide(index, t, src, "raw", 1)["calls"], 1)
            with self.assertRaises(ValueError):
                ev.decide(index, t, src, "raw", 2)
            with self.assertRaises(ValueError):
                ev.decide(index, t, src, "raw", 3)
            past = "transit.transfer"
            d = ev.decide({(past, src, "draft"): ""}, past, src, "raw")
            self.assertEqual((d["state"], d["calls"]), ("revision_unavailable", 1))

    def test_inference_never_touches_audit(self):
        original = ev.passed
        def checked(task, sql, n):
            self.assertIn(n, data.PUBLIC + data.GATE)
            return original(task, sql, n)
        with patch.object(ev, "passed", side_effect=checked):
            for key in ("shops.max", "studios.max", "leagues.max"):
                ev.decide({}, key, MODELS[0], "search24")

    def test_paired_denominators(self):
        single = dict(task="f.a", source="m", outcome="withheld", calls=1, state="public_withheld")
        self.assertIsNone(ev.totals([single])["risk"])
        for a in ([], [dict(single, policy="raw")], [dict(single, policy="raw")] * 2):
            with self.assertRaises(ValueError):
                ev.paired(a, "raw", "hybrid")
        rows = [dict(single, policy="raw"), dict(single, policy="hybrid", outcome="wrong")]
        self.assertEqual(ev.paired(rows, "raw", "hybrid")["transitions"], {"withheld_to_wrong": 1})


class CollectionTests(unittest.TestCase):
    def test_terminal_gate_and_no_audit_at_inference(self):
        with patch.object(pair_gate, "audit", side_effect=AssertionError("Accessed audit")), \
                patch.object(collect, "load", side_effect=AssertionError("Model index requested")):
            self.assertEqual(solve("farms.combined")["state"], "pair_withheld")
            self.assertIsNone(solve("farms.combined")["answer"])
            for task in ("shops.balance", "campuses.exclusive", "transit.transfer"):
                result = solve(task)
                self.assertEqual((result["calls"], result["state"]), (0, "released"))
                self.assertTrue(result["answer"].startswith("SELECT"))

    def test_unique_model_free_denominator(self):
        report = ev.read(pair_gate.REPORT)
        self.assertEqual(pair_gate.plan(), ev.read(pair_gate.LOCK))
        for split in ("chain", "parallel"):
            by_task = {}
            for row in report["rows"]:
                if row["split"] != split or row["policy"] != "search24":
                    continue
                result = row["outcome"], row["sql_hash"]
                self.assertEqual(result, by_task.setdefault(row["task"], result))
            self.assertEqual(len(by_task), 32)
            self.assertEqual(sum(outcome == "wrong" for outcome, _ in by_task.values()), 0)
            self.assertGreater(sum(outcome == "verified" for outcome, _ in by_task.values()) / 32, .7)

    def test_public_export_and_bootstrap(self):
        for chain in (False, True):
            samples = list(rel_assets.export(chain))
            self.assertEqual(len(samples), 32)
            for r in samples:
                self.assertEqual(set(r), {"task", "schema", "instruction", "examples"})
                self.assertEqual(len(r["examples"]), 24)
        self.assertEqual(rel_assets.bootstrap([0, 1], 2)["delta"], .5)
        self.assertEqual(rel_assets.bootstrap([-1, -1], 2)["upper_one_sided"], -1)

    def test_partitions_and_oracles(self):
        self.assertEqual(len(set(data.PUBLIC + data.GATE + data.AUDIT)), 152)
        counts = data.preflight()
        self.assertEqual(len(counts), 64)
        self.assertTrue(all(min(pair) > 0 for pair in counts.values()))
        for chain in (True, False):
            counts = Counter(kind for d, kind, _ in data.TASKS.values() if d.chain == chain)
            self.assertEqual(counts, Counter({name: 2 for name in data.KINDS}))

    def test_lock_and_seal(self):
        self.assertEqual(ev.read(ev.METHOD), ev.version())
        rows = collect.rows(collect.BASE)
        index = collect.load()
        self.assertEqual(len(index), len(rows))
        self.assertEqual(sum(key[2] == "draft" for key in index), 128)
        self.assertIsNotNone(collect.prefix(rows[:-1])[1])
        with self.assertRaises(ValueError):
            collect.prefix(rows + [rows[0]])
        for col in ("branch", "source", "model", "prompt", "digest", "options", "split"):
            with self.assertRaises(ValueError):
                collect.prefix([{**rows[0], col: "wrong"}])
        with patch.object(collect, "private_server") as server, self.assertRaises(ValueError):
            collect.collect(collect.BASE, 21649)
        server.assert_not_called()

    def test_complete_report(self):
        for name, n in (("comparison", 128), ("development", 40)):
            report = ev.read(ev.BASE / (name + ".json"))
            rows = report["rows"]
            self.assertEqual(len(rows), n * len(ev.POLICIES))
            self.assertEqual(ev.summarize(rows), report["arms"])
            for row in rows:
                self.assertLessEqual(row["calls"], 2)
                self.assertEqual(row["outcome"] == "withheld", row["sql_hash"] is None)
                if row["policy"].startswith(("random", "search")):
                    self.assertEqual(row["calls"], 0)
            self.assertEqual(len({r["task"] for r in rows}), n//2)
            self.assertEqual(sum(report["arms"]["vs_registered"]["transitions"].values()), n)


if __name__ == "__main__":
    unittest.main()
