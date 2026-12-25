"""Test live-mode accounting without an Ollama dependency."""
from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import patch

import load_live as live


class LiveTests(TestCase):
    def test_denominators_and_deadlines(self):
        sample = [{"ms": t, "release": t != 2001, "verified": t == 2000}
                  for t in (100, 2000, 2001)] + [{"error": "TimeoutError"}]
        stats = live.summarize(sample)
        self.assertEqual(stats["under_2s"], 2)
        self.assertEqual(stats["p95_ms"], 2001)
        self.assertEqual(stats["coverage"], .5)
        self.assertEqual(stats["risk"], .5)
        self.assertEqual(stats["withheld"], 2)
        self.assertIsNone(live.summarize(sample[-1:])["risk"])
        self.assertIsNone(live.summarize([])["p95_ms"])

    def test_audit_failure_does_not_rewrite_release(self):
        with patch.object(live, "generate", return_value={"sql": "SELECT 1"}), \
                patch.object(live, "public", return_value=[{"verdict": "pass"}]), \
                patch.object(live, "audit", return_value=live.AUDITS-1):
            row = live.attempt(1, live.MODELS[0], "shop.net", 5)
            self.assertTrue(row["release"])
            self.assertFalse(row["verified"])

    def test_invalid_sql_stays_withheld(self):
        with patch.object(live, "generate", return_value={"sql": ""}), \
                patch.object(live, "audit") as grader:
            self.assertFalse(live.attempt(1, live.MODELS[0], "shop.net", 5)["release"])
            grader.assert_not_called()

    def test_timeout_is_charged_and_stops_run(self):
        with patch.object(live, "private_server", return_value=nullcontext()), \
                patch.object(live, "request", return_value={"version": "test"}), \
                patch.object(live, "generate", side_effect=TimeoutError) as generate:
            result = live.collect(1, 2, 60)
            self.assertFalse(result["complete"])
            self.assertEqual(result["all"]["failures"], {"TimeoutError": 1})
            self.assertEqual(generate.call_count, 1)
