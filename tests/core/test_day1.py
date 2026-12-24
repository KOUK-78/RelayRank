import io
import unittest
from contextlib import redirect_stdout

from day1 import run
from experiment import decide, estimate, evaluate, label, net_gain
from grade import report
from relay_smoke import GOOD
from tasks import check


def sample(result, source="qwen2:7b"):
    ok = {"checks_passed": 4, "variants_passed": 2, "variants": 2}
    fail = {"checks_passed": 3, "variants_passed": 0, "variants": 2}
    return {"task": "toy", "source": source, "draft": fail,
            "repair": ok if result == "repair" else fail,
            "switch": ok if result == "switch" else fail}


class Lesson(unittest.TestCase):
    def test_two_calls(self):
        with redirect_stdout(io.StringIO()) as log:
            self.assertEqual(run(2), "ACCEPT")
        self.assertEqual(log.getvalue().count("SWITCH"), 1)
        self.assertIn("mixed: fail", log.getvalue())

    def test_one_call(self):
        with redirect_stdout(io.StringIO()) as log:
            self.assertEqual(run(1), "ABSTAIN")
        self.assertNotIn("SWITCH", log.getvalue())

    def test_public_sql(self):
        task = "college.never_submitted.v1"
        checks = check(task, GOOD) + check(task, GOOD, extra=True)
        self.assertEqual([c.verdict for c in checks], ["pass"] * 4)

    def test_worked_example(self):
        self.assertAlmostEqual(net_gain(.1, .8, 10, .01), -.04)
        self.assertAlmostEqual(net_gain(.8, .8, 10, .01), .38)
        for invalid in (-.01, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                net_gain(invalid, .8)

    def test_missing_is_not_a_tie(self):
        one = sample("tie")
        self.assertEqual(label(one), "tie")
        del one["switch"]
        self.assertIsNone(label(one))
        paired = [sample("repair"), sample("switch")]
        self.assertEqual(estimate(paired, "qwen2:7b"), estimate(paired + [one], "qwen2:7b"))

    def test_action_changes_with_cost(self):
        train = [sample(name) for name in ("switch", "switch", "switch", "repair", "tie")]
        self.assertEqual(decide(train, "qwen2:7b"), ("switch", False))
        self.assertEqual(decide(train, "qwen2:7b", 40, .01), ("repair", False))
        self.assertEqual(decide(train, "qwen3:8b"), ("repair", True))

    def test_never_fit_on_same_task(self):
        rows = [sample("repair"), sample("switch"), sample("switch")]
        self.assertEqual(evaluate(rows, "paired")["fallback"], 3)

    def test_wrong_accepted_tracked_separately(self):
        row = sample("tie")
        row["draft"] = {"checks_passed": 4, "variants_passed": 1, "variants": 2}
        self.assertEqual(evaluate([row], "draft")["wrong"], 1)

    def test_pilot(self):
        rows = report()
        self.assertEqual(len(rows), 6)
        self.assertEqual(evaluate(rows, "qwen3"),
                         dict(correct=5, wrong=0, abstain=1, calls=9, fallback=0))
        self.assertEqual(evaluate(rows, "paired")["fallback"], 3)


if __name__ == "__main__":
    unittest.main()
