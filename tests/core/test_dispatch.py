"""Exercise admission and cancellation while a single inference worker is occupied."""
from threading import Event
from unittest import TestCase
from unittest.mock import patch
from fastapi.testclient import TestClient

from api import build
from engine import Engine
from store import Store
from tasks import QUESTIONS


class DispatchTests(TestCase):
    def setUp(self):
        self.store = Store()
        self.addCleanup(self.store.db.close)
        self.engine = Engine(self.store)
        self.app = build(self.engine, "local-test")
        self.client = self.enterContext(TestClient(self.app))
        self.client.headers["Authorization"] = "Bearer local-test"
        self.spec = dict(task_id=next(iter(QUESTIONS)), policy_id="local.fixed.v1",
                         budget_ms=300000, max_calls=1)

    def send(self, key, code=202):
        response = self.client.post("/v1/runs", json=self.spec, headers={"Idempotency-Key": key})
        self.assertEqual(response.status_code, code, response.text)
        return response.json()

    def test_expired_queue_reclaims_capacity_and_skips_cancelled_jobs(self):
        started, resume, last = Event(), Event(), Event()
        run = self.engine.attempt
        seen = []

        def slow(row, *args):
            seen.append(row["run_id"])
            if len(seen) == 1:
                started.set()
                resume.wait(10)
            result = run(row, *args)
            if len(seen) == 2:
                last.set()
            return result

        with patch.object(self.engine, "attempt", side_effect=slow):
            try:
                first = self.send("initial")["run_id"]
                self.assertTrue(started.wait(3))
                queued = [self.send(str(i))["run_id"] for i in range(8)]
                self.send("new", 429)
                with self.store.lock:
                    for rid in queued:
                        start, _ = self.store.deadlines[rid]
                        self.store.deadlines[rid] = (start, start)
                replacement = self.send("new")["run_id"]
                self.assertEqual(self.send("0", 200)["state"], "abstained")
                self.assertEqual(self.store.queue_depth(), 1)
                for rid in queued:
                    self.assertIsNone(self.store.get(rid)["answer"])
                    self.assertEqual(self.store.trace(rid)["attempts"], [])
                for i in range(10):
                    rid = self.send(f"cancel-{i}")["run_id"]
                    url = f"/v1/runs/{rid}/cancel"
                    self.assertEqual(self.client.post(url).json()["state"], "cancelled")
                    self.assertEqual(self.client.post(url).status_code, 200)
                self.assertEqual(self.client.get("/health").json()["queue_depth"], 1)
                self.assertEqual(self.app.state.monitor.outcomes["replay", "cancelled"], 10)
                self.assertEqual(self.app.state.monitor.outcomes["replay", "abstained"], 8)
            finally:
                resume.set()
            self.assertTrue(last.wait(4))
            self.assertEqual(seen, [first, replacement])

    def test_worker_exception_does_not_strand_next_request(self):
        done = Event()
        run = self.engine.execute

        def recover(rid):
            if self.store.get(rid)["state"] == "queued" and not failed.is_set():
                failed.set()
                raise RuntimeError("simulated")
            result = run(rid)
            done.set()
            return result

        failed = Event()
        with patch.object(self.engine, "execute", side_effect=recover):
            one = self.send("first")["run_id"]
            two = self.send("next")["run_id"]
            self.assertTrue(done.wait(4))
            self.assertEqual(self.store.get(one)["state"], "failed")
            self.assertEqual(len(self.store.trace(two)["attempts"]), 1)
