import unittest
from unittest.mock import patch

from models import MODELS
from relay import run, training_for
from store import Store
from engine import Engine
from study import RULES, cases, evaluate


class Serving(unittest.TestCase):
    def test_new_reference_checks(self):
        from stress import stress, fresh_count
        from tests.core.test_bench import GOLD
        for task,q in GOLD.items():
            self.assertTrue(stress(task,q)["passed"])
            self.assertEqual(fresh_count(task,q),48)

    def test_diagnostic_cases(self):
        from diagnostics import needed
        from relay import diagnostic_records
        from ablation import compare
        self.assertEqual(len(list(needed())),21)
        self.assertEqual(len(diagnostic_records()),21)
        result=compare()
        self.assertEqual(result["diagnostic"]["metrics"]["wrong"],3)
        self.assertEqual(result["diagnostic_strict"]["metrics"]["wrong"],0)
        self.assertEqual(result["diagnostic_strict"]["metrics"]["verified"],4)
        self.assertEqual(result["qwen3_strict"]["metrics"]["verified"],2)
        for rule in ("qwen3","diagnostic"):
            self.assertEqual(result[rule]["metrics"]["calls"],result[rule+"_strict"]["metrics"]["calls"])

    def test_stress_withholds_sql(self):
        out=run("inventory.second",MODELS[1],"diagnostic",strict=True)
        self.assertFalse(out["gate"]["passed"])
        self.assertIsNone(out["answer"])
        self.assertEqual(len(out["trace"]),1)

    def test_cli_matches_research(self):
        for rule in RULES:
            for row in evaluate(cases(),rule)["runs"]:
                res=run(row["task"],row["source"],rule)
                self.assertEqual(res["decision"]["action"],row["action"])
                self.assertEqual(len(res["trace"]),row["calls"])
                self.assertEqual(res["answer"] is None,row["result"]=="abstain")

    def test_heldout_not_graded(self):
        training_for.cache_clear()
        import relay
        with patch("relay.grade",wraps=relay.grade) as grade:
            run("shop.balanced",MODELS[0])
            self.assertTrue(grade.call_count>0)
            self.assertTrue(all(not c.args[0].startswith("shop.") for c in grade.call_args_list))

    def test_mock_generation(self):
        from tests.core.test_bench import GOLD
        with patch("relay.generate",side_effect=[{"sql":"SELECT 1"},{"sql":GOLD["graph.two"]}]) as send:
            out=run("graph.two",MODELS[0],"switch",port=21579)
            self.assertEqual(out["state"],"public_pass")
            self.assertEqual(send.call_args_list[-1].args[1],MODELS[1])
        with patch("relay.generate",side_effect=TimeoutError):
            self.assertIsNone(run("graph.two",port=21579)["answer"])

    def test_api(self):
        from fastapi.testclient import TestClient
        from api import build
        store=Store()
        self.addCleanup(store.db.close)
        with TestClient(build(Engine(store),"test-only")) as c:
            self.assertEqual(c.get("/v2/catalog").status_code,401)
            c.headers.update({"Authorization":"Bearer test-only"})
            self.assertEqual(len(c.get("/v2/catalog").json()["tasks"]),12)
            body={"task":"shop.balanced","calls":1}
            self.assertEqual(c.post("/v2/replay",json=body).json()["state"],"abstain")
            run_case={"task":"support.latest","first":MODELS[1],"policy":"diagnostic","strict":True}
            self.assertEqual(c.post("/v2/replay",json=run_case).json()["state"],"public_pass")
            for changes in ({"task":"unknown"},{"calls":3},{"price":-1},{"sql":"SELECT 1"}):
                self.assertEqual(c.post("/v2/replay",json=body|changes).status_code,422)

if __name__=="__main__":
    unittest.main()
