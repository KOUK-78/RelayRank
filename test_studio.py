"""Exercise Studio's HTTP boundary with a separate database and no live model calls."""
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import studio

ORIGIN = "http://127.0.0.1:8790"
EXAMPLE = {"task":"support.latest", "first":"qwen3:8b", "policy":"diagnostic"}


def wait_for_completion(client, uid):
    end = time.monotonic() + 10
    while time.monotonic() < end:
        item = client.get(f"/api/runs/{uid}").json()
        if item["status"] not in ("running", "cancelling"):
            return item
        time.sleep(0.01)
    raise AssertionError("Worker failed to finish")


class Studio(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(studio.create_app(":memory:"), base_url=ORIGIN))
        self.config = self.client.get("/api/setup").json()
        self.headers = {"X-Relay-Key":self.config["key"], "Origin":ORIGIN}

    def submit(self, **changes):
        response = self.client.post("/api/runs", json=EXAMPLE | changes, headers=self.headers)
        self.assertEqual(response.status_code, 202, response.text)
        return response.json()["id"]

    def test_workshop_and_video(self):
        self.assertEqual(len(self.config["tasks"]), 12)
        self.assertEqual(set(self.config["policies"]), set(studio.relay.OPTIONS))
        self.assertTrue({"rpc","ridge"}.issubset(self.config["policies"]))
        self.assertIn("SQL playground", self.client.get("/").text)
        for file in ("app.js", "workshop.js", "ranking.js", "studio.css", "mark.svg"):
            self.assertEqual(self.client.get("/assets/"+file).status_code, 200)
        video = self.client.get("/assets/walkthrough.mp4", headers={"Range":"bytes=0-11"})
        self.assertEqual(video.status_code, 206)
        self.assertEqual(video.content[4:8], b"ftyp")
        self.assertEqual(self.client.get("/assets/studio.py").status_code, 404)
        lesson = self.client.get("/api/workshop").json()
        self.assertEqual(lesson["week"]["total"], 111)
        self.assertEqual(len(lesson["chapters"]), 7)
        self.assertEqual((len(lesson["script"]), len(lesson["quiz"])), (8, 10))
        self.assertEqual(self.client.get("/api/benchmark").json()["diagnostic_strict"]["verified"], 4)

    def test_ranked_episode_and_lesson(self):
        data = self.client.get("/api/week2").json()
        self.assertEqual(len(data["folds"]),6)
        self.assertEqual(len(data["comparison"]),22)
        for method in ("rpc","ridge"):
            row = wait_for_completion(self.client, self.submit(policy=method))
            self.assertEqual(row["status"], "public_pass")
            d = row["result"]["decision"]
            self.assertEqual(d["support"],17)
            self.assertEqual(d["ranking"][0],"diagnostic")
            self.assertEqual(len(d["comparisons"]),3)

    def test_request_boundaries(self):
        for headers in ({}, self.headers | {"Origin":"https://example.org"}):
            self.assertEqual(self.client.post("/api/runs",json=EXAMPLE,headers=headers).status_code,403)
        self.assertEqual(self.client.get("/api/setup", headers={"Host":"example.org"}).status_code,400)
        self.assertEqual(self.client.get("/api/runs", headers={"sec-fetch-site":"cross-site"}).status_code,403)
        for invalid in ({"calls":0},{"calls":True},{"live":"false"},{"policy":"other"},{"sql":"SELECT 1"},
                        {"task":"missing"},{"first":"missing"},{"deadline_s":0}):
            response = self.client.post("/api/runs",json=EXAMPLE | invalid,headers=self.headers)
            self.assertEqual(response.status_code,422)
        self.assertEqual(self.client.get("/api/runs").json(), [])

    def test_two_attempt_trace(self):
        row = wait_for_completion(self.client, self.submit())
        self.assertEqual(row["status"], "public_pass")
        self.assertTrue(row["result"]["gate"]["passed"])
        self.assertTrue(row["result"]["answer"])
        checks = [e for e in row["events"] if e["kind"]=="checks"]
        self.assertEqual([sum(c["verdict"]=="pass" for c in e["checks"]) for e in checks],[2,4])
        self.assertEqual(row["result"]["decision"]["action"], "repair")
        self.assertEqual(self.client.get("/api/runs").json()[0]["id"],row["id"])

    def test_one_attempt_and_strict_gate(self):
        for changes in ({"calls":1},{"task":"inventory.second"}):
            row = wait_for_completion(self.client,self.submit(**changes))
            self.assertEqual(row["status"], "abstain")
            self.assertIsNone(row["result"]["answer"])
            self.assertEqual(len(row["result"]["trace"]),1)
        self.assertFalse(row["result"]["gate"]["passed"])

    def test_cancel_is_exclusive_and_discards_output(self):
        started, release = threading.Event(), threading.Event()
        def slow_run(**kwargs):
            started.set()
            release.wait(5)
            return {"state":"public_pass", "answer":"SELECT 1"}
        with patch("studio.relay.run", side_effect=slow_run):
            uid = self.submit()
            try:
                self.assertTrue(started.wait(3))
                self.assertEqual(self.client.post("/api/runs",json=EXAMPLE,headers=self.headers).status_code,409)
                self.assertEqual(self.client.post(f"/api/runs/{uid}/cancel",headers=self.headers).status_code,200)
            finally:
                release.set()
            item = wait_for_completion(self.client, uid)
            self.assertEqual(item["status"], "cancelled")
            self.assertIsNone(item["result"])
            self.assertEqual(self.client.post(f"/api/runs/{uid}/cancel",headers=self.headers).status_code,409)

    def test_saved_episode_survives_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            db = Path(folder)/"local.db"
            with TestClient(studio.create_app(db), base_url=ORIGIN) as first:
                headers = {"X-Relay-Key":first.get("/api/setup").json()["key"]}
                uid = first.post("/api/runs",json=EXAMPLE,headers=headers).json()["id"]
                row = wait_for_completion(first, uid)
            with TestClient(studio.create_app(db), base_url=ORIGIN) as second:
                self.assertEqual(second.get("/api/runs/"+uid).json(), row)
                self.assertEqual(second.post("/api/runs",json=EXAMPLE,headers=headers).status_code,403)

    def test_gpu_optional_and_float_temperature(self):
        monitor = studio.Gpu()
        monitor.program = None
        self.assertIsNone(monitor.snapshot()["card"])
        monitor.program = "nvidia-smi"
        monitor.last = -100
        with patch("studio.subprocess.check_output",return_value="Example, 29, 1200, 8192, 46.0\n") as query:
            self.assertEqual(monitor.snapshot()["card"]["temp"],46)
            self.assertEqual(len(monitor.snapshot()["samples"]),1)
            query.assert_called_once()


if __name__=="__main__":
    unittest.main()
