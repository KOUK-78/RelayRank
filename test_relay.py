"""Regression tests use archived model outputs. No GPU or network calls."""
from pathlib import Path
import tempfile
import time
import unittest

from engine import Engine
from grade import grade
from models import MODELS
from rank import rank
from relay_smoke import GOOD, test_query
from store import Store, Fault, PROFILES, ACTIVE
from tasks import QUESTIONS

TASK = next(iter(QUESTIONS))
SPEC = dict(task_id=TASK, policy_id="local.adaptive.v1", budget_ms=300000, max_calls=2)


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.addCleanup(self.store.db.close)

    def test_control_and_boundaries(self):
        self.assertEqual(grade(TASK,GOOD), (253,253))
        for query in ("DELETE FROM students", "SELECT 1; SELECT 2", "SELECT * FROM sqlite_master",
                      "SELECT randomblob(40000)"):
            self.assertIn("error",test_query(query))

    def test_pair_fallback(self):
        self.assertEqual(rank(["A","B"],[],[1])["votes"],{"A":0.5,"B":0.5})
        rows = [{"id":1, "x":[1], "order":["B","A"]}]
        self.assertEqual(rank(["A","B"],rows,[1])["order"],["B","A"])

    def test_all_profiles(self):
        for model in MODELS:
            engine = Engine(self.store,first=model)
            for policy in PROFILES:
                for task in QUESTIONS:
                    for limit in [1,2]:
                        with self.subTest(task=task,model=model,policy=policy,limit=limit):
                            body = dict(SPEC,policy_id=policy,task_id=task,max_calls=limit)
                            key = f"{policy}_{model}_{task}_{limit}"
                            row,_ = self.store.submit(body,key)
                            result = engine.execute(row["run_id"])
                            self.assertIn(result["state"], ["accepted","abstained"])
                            trace = self.store.trace(row["run_id"])
                            self.assertLessEqual(len(trace["attempts"]),limit)
                            if result["state"] == "accepted":
                                checks = trace["attempts"][-1]["checks"]
                                self.assertEqual(len(checks),4)
                                self.assertTrue(all(c["verdict"]=="pass" for c in checks))
                            else:
                                self.assertIsNone(result["answer"])
        self.assertEqual(self.store.db.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_deadline_and_queue_cancel(self):
        row,_ = self.store.submit(SPEC,"expire")
        rid = row["run_id"]
        self.store.deadlines[rid]=(time.monotonic()-2,time.monotonic()-1)
        self.assertEqual(Engine(self.store).execute(rid)["state"],"abstained")
        self.assertFalse(self.store.trace(rid)["attempts"])
        row,_ = self.store.submit(SPEC,"queued")
        self.assertEqual(self.store.cancel(row["run_id"])["state"],"cancelled")
        self.assertEqual(Engine(self.store).execute(row["run_id"])["state"],"cancelled")

    def test_recovery(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"test.db"
            one = Store(path)
            row,_ = one.submit(SPEC,"r1")
            one.claim(row["run_id"])
            one.db.close()
            two = Store(path)
            try:
                self.assertEqual(two.get(row["run_id"])["state"],"interrupted")
                self.assertFalse(two.submit(SPEC,"r1")[1])
            finally:
                two.db.close()

    def test_queue_and_disabled_model(self):
        for k in range(8):
            self.store.submit(SPEC,str(k))
        with self.assertRaises(Fault) as err:
            self.store.submit(SPEC,"overflow")
        self.assertEqual(err.exception.status,429)
        row,_ = self.store.submit(SPEC,"1")
        self.store.db.execute("UPDATE models SET enabled=0")
        self.assertEqual(Engine(self.store).execute(row["run_id"])["state"],"blocked")

    def test_http(self):
        from api import build
        from fastapi.testclient import TestClient
        with TestClient(build(Engine(self.store), "test-only")) as client:
            self.assertEqual(client.get("/health").status_code,401)
            client.headers.update({"Authorization":"Bearer test-only"})
            for path in ["/health","/v1/tasks","/v1/models","/v1/policies"]:
                self.assertEqual(client.get(path).status_code,200)
            self.assertEqual(client.post("/v1/runs",json=SPEC).status_code,400)
            client.headers.update({"Idempotency-Key":"demo-one"})
            response = client.post("/v1/runs",json=SPEC)
            self.assertEqual(response.status_code,202)
            run = "/v1/runs/" + response.json()["run_id"]
            for _ in range(100):
                result = client.get(run).json()
                if result["state"] not in ACTIVE:
                    break
                time.sleep(.01)
            self.assertEqual(result["state"],"accepted")
            self.assertEqual(client.post("/v1/runs",json=SPEC).status_code,200)
            self.assertEqual(client.post("/v1/runs",json=dict(SPEC,max_calls=1)).status_code,409)
            self.assertEqual(client.post("/v1/runs",json=dict(SPEC,max_calls=3)).status_code,422)
            self.assertEqual(len(client.get(run+"/trace").json()["attempts"]),2)
            self.assertEqual(client.post(run+"/cancel").status_code,409)
            url = run+"/feedback/review"
            for verdict, code in [("useful",200),("useful",200),("incorrect",409)]:
                self.assertEqual(client.put(url,json={"verdict":verdict}).status_code,code)


if __name__ == "__main__":
    unittest.main()
