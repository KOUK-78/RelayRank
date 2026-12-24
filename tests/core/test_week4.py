"""Regression checks for the combined release. No learner data, downloads or GPU."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event, Barrier
from unittest.mock import patch

from fastapi.testclient import TestClient

import api
import deploy
from engine import Engine
import learned
from models import MODELS, ROOT, OPTIONS, DIGESTS, fingerprint
from catalog import message
from stress import fresh_count, stress
from verify_sql import public
from rank import logistic, ridge
import relay
from store import Store
import studio
import week4
from tabular import experiment


class ReleaseChecks(unittest.TestCase):
    def test_offline_trace_coverage_and_budget(self):
        from export_dashboard import offline_replays
        book = offline_replays()
        self.assertEqual(len(book["runs"]),1056)
        for key, record in book["runs"].items():
            _, first, _, cap, strict = key.split("|")
            self.assertTrue(1 <= len(record["trace"]) <= int(cap))
            self.assertEqual(book["attempts"][record["trace"][0]]["model"],first)
            if record["state"]=="public_pass":
                final = book["attempts"][record["trace"][-1]]
                self.assertEqual([c["verdict"] for c in final["checks"]],["pass"]*4)
                if strict=="1":
                    self.assertTrue(record["gate"]["passed"])
            if strict=="0":
                self.assertIsNone(record["gate"])

    def test_separate_live_samples_against_registered_fixtures(self):
        data = (week4.RELEASE/"live_smoke.jsonl").read_text(encoding="utf8").splitlines()
        self.assertEqual(len(data),2)
        for line, model, cap, state in zip(data, reversed(MODELS), [2,1], ["public_pass","abstain"]):
            sample = json.loads(line)
            spec, result = sample["spec"], sample["episode"]
            task = spec["task"]
            self.assertEqual((spec["first"], spec["calls"], spec["strict"]), (model, cap, True))
            self.assertEqual(sample["prompt_hash"],fingerprint(message(task)))
            self.assertEqual((sample["digests"],sample["options"]),(DIGESTS,OPTIONS))
            self.assertEqual((result["mode"],result["source"],result["state"]),("live",model,state))
            self.assertEqual(len(result["trace"]),1)
            row = result["trace"][0]
            self.assertEqual(row["checks"],public(task,row["candidate"]))
            if state=="public_pass":
                self.assertEqual(result["answer"],row["candidate"])
                self.assertTrue(stress(task,result["answer"])["passed"])
                self.assertEqual(fresh_count(task,result["answer"]),48)
            else:
                self.assertIsNone(result["answer"])

    def test_public_evidence_must_cover_all_four_fixtures_on_each_attempt(self):
        repeated = [{"name": "example", "verdict": "pass"}] * 4
        actual = relay.run(**week4.BASE)["trace"][0]["checks"]
        for checks in [[repeated], [actual, repeated], [[]], [actual, []]]:
            with self.subTest(attempt=len(checks)), patch("relay.public", side_effect=checks), \
                    patch("relay.stress") as gate:
                result = relay.run(**week4.BASE)
                self.assertEqual(result["state"], "abstain")
                self.assertIsNone(result["answer"])
                self.assertEqual(len(result["trace"]), len(checks))
                self.assertIn("verification", result["reason"])
                gate.assert_not_called()

    def test_cached_fits_match_uncached_and_are_scoped_to_training_inputs(self):
        learned._fitted.cache_clear()
        self.addCleanup(learned._fitted.cache_clear)
        rows = [dict(id="a", x=[1,7], labels=dict(repair="abstain", switch="verified")),
                dict(id="b", x=[3,7], labels=dict(repair="verified", switch="abstain"))]
        for query in [[1,7], [3,100]]:
            scores, _ = learned.scores_for(rows,query,"rpc",held_out="support")
            self.assertEqual(scores["repair"], .5 + logistic([[1,7],[3,7]],[0,1],query))
        stats = learned._fitted.cache_info()
        self.assertEqual((stats.hits,stats.misses), (1,1))
        learned.scores_for(rows,[1,7],"rpc",held_out="shop")
        self.assertEqual(learned._fitted.cache_info().misses, 2)
        for harm in (2,5):
            for outcome, target in [("wrong", -harm), ("verified", 1)]:
                rows[0]["labels"]["repair"] = outcome
                scores, _ = learned.scores_for(rows,[1,7],"ridge",harm,held_out="support")
                self.assertEqual(scores["repair"],ridge([[1,7],[3,7]],[target,1],[1,7]))
        self.assertEqual(learned._fitted.cache_info().maxsize, 128)


class ServiceChecks(unittest.TestCase):
    def setUp(self):
        store = Store()
        self.addCleanup(store.db.close)
        self.app = api.build(Engine(store),"unit-test")
        self.client = self.enterContext(TestClient(self.app))
        self.client.headers["Authorization"] = "Bearer unit-test"

    def test_gate_by_default_and_explicit_research_opt_out(self):
        spec = dict(task="inventory.second",first=MODELS[1],policy="diagnostic")
        blocked = self.client.post("/v2/replay",json=spec).json()
        self.assertIsNone(blocked["answer"])
        self.assertFalse(blocked["gate"]["passed"])
        public = self.client.post("/v2/replay",json=spec | dict(strict=False)).json()
        self.assertEqual(public["state"],"public_pass")
        self.assertNotIn("gate",public)

    def test_replay_capacity_failure_and_recovery(self):
        ready = Barrier(api.REPLAY_LIMIT + 1, timeout=10)
        release = Event()
        def wait(**body):
            ready.wait()
            release.wait(10)
            return {"trace":[],"state":"abstain","answer":None}
        with patch("relay.run",side_effect=wait), ThreadPoolExecutor(api.REPLAY_LIMIT) as pool:
            jobs = [pool.submit(self.client.post,"/v2/replay",json=week4.BASE)
                    for _ in range(api.REPLAY_LIMIT)]
            try:
                ready.wait()
                full = self.client.post("/v2/replay",json=week4.BASE)
                self.assertEqual(full.status_code,429)
                self.assertTrue(full.json()["retryable"])
                self.assertEqual(self.client.get("/health").status_code,200)
            finally:
                release.set()
            self.assertTrue(all(job.result().status_code==200 for job in jobs))
        for _ in range(api.REPLAY_LIMIT+1):
            with patch("relay.run", side_effect=KeyError("internal path")):
                failure = self.client.post("/v2/replay",json=week4.BASE)
                self.assertEqual(failure.status_code,503)
                self.assertNotIn("internal path",failure.text)
        self.assertEqual(self.client.post("/v2/replay",json=week4.BASE).json()["state"],"public_pass")

    def test_metrics_authentication_and_bounded_labels(self):
        self.assertEqual(self.client.get("/metrics",headers={"Authorization":"wrong"}).status_code,401)
        self.client.get("/v1/runs/not-a-public-label")
        self.client.post("/v2/replay",json=week4.BASE)
        self.client.post("/v2/replay",json=week4.BASE | {"calls":1})
        metrics = self.client.get("/metrics").text
        self.assertIn('relayrank_runs_total{mode="replay",state="abstain"} 1.0',metrics)
        self.assertIn('relayrank_calls_total{mode="replay"} 3.0',metrics)
        self.assertIn('route="/v1/runs/{run_id}"',metrics)
        self.assertIn('status="401"',metrics)
        for value in ("not-a-public-label", "unit-test", "SELECT", "support.latest"):
            self.assertNotIn(value,metrics)

    def test_all_api_operations_in_offline_contract(self):
        doc = json.loads((ROOT/"openapi.json").read_text(encoding="utf8"))
        actual = {(r.path,method.lower()) for r in self.app.routes for method in r.methods}
        published = {(path,method) for path,verbs in doc["paths"].items() for method in verbs}
        self.assertEqual(actual,published)
        self.assertEqual(doc["security"],[{"localToken":[]}])
        self.assertEqual(doc["components"]["schemas"]["Replay"], api.Replay.model_json_schema())


class Operations(unittest.TestCase):
    def test_archived_comparisons_and_unchanged_decisions(self):
        data = week4.verify(week4.RELEASE)
        self.assertEqual(data["comparison"]["matched"],528)
        rows = week4.read_rows(week4.RELEASE/"week4_http.csv")
        rows[0]["action"] = "changed"
        with self.assertRaisesRegex(ValueError,"Week 2 decision"):
            week4.aggregate(rows)
        classifiers = json.loads((ROOT/"results"/"week4_classifier.json").read_text(encoding="utf8"))
        self.assertEqual(classifiers["logistic"],experiment())
        if classifiers["preflight"]["status"]!="ready":
            self.assertIsNone(classifiers["tabpfn"])

    def test_container_payload_in_clean_directory(self):
        # This exercises the payload only. Linux CI additionally builds the image.
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for line in (ROOT/"Dockerfile").read_text(encoding="utf8").splitlines():
                if not line.startswith("COPY "):
                    continue
                *files, dest = line.split()[1:]
                (folder/dest).mkdir(parents=True,exist_ok=True)
                for filename in files:
                    self.assertTrue((ROOT/filename).is_file(),filename)
                    self.assertNotIn("runtime",Path(filename).parts)
                    shutil.copyfile(ROOT/filename,folder/dest/Path(filename).name)
            result = subprocess.run([sys.executable,"deploy.py","--smoke"],cwd=folder,
                                    capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn("401/200",result.stdout)
            self.assertFalse((folder/"runtime").exists())

    def test_release_probe_stop_and_token_rotation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            command = [sys.executable,"deploy.py","--runtime-dir",tmp]
            env = dict(os.environ)
            env.pop("RELAY_TOKEN",None)
            env.pop("RELAY_IN_CONTAINER",None)
            previous = None
            for _ in range(2):
                with subprocess.Popen(command+["--ui-port","0","--api-port","0"],cwd=ROOT,env=env,
                                      stdout=subprocess.PIPE,text=True) as server:
                    try:
                        ready = server.stdout.readline()
                        status = json.loads(ready)
                        token = (path/"api.token").read_text(encoding="ascii")
                        self.assertNotIn(token,ready)
                        self.assertNotEqual(token,previous)
                        self.assertEqual(status["health"],"ok")
                        previous = token
                        args = command+["--ui-port",status["studio"].rsplit(":",1)[1],
                                        "--api-port",status["api"].rsplit(":",1)[1]]
                        for action in ["--probe","--stop"]:
                            p = subprocess.run(args+[action],cwd=ROOT,env=env,capture_output=True,
                                               text=True,timeout=30)
                            self.assertEqual(p.returncode,0,p.stderr)
                        self.assertEqual(server.wait(timeout=15),0)
                        self.assertFalse((path/"api.token").exists())
                        self.assertFalse((path/"shutdown.request").exists())
                    finally:
                        if server.poll() is None:
                            server.terminate()

    def test_single_owner_and_clean_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            with deploy.ownership(Path(tmp)):
                with self.assertRaisesRegex(RuntimeError,"already owns"):
                    with deploy.ownership(Path(tmp)):
                        self.fail("Second owner admitted")
            with deploy.ownership(Path(tmp)):
                pass

    def test_studio_bad_input_does_not_start_an_episode(self):
        origin = "http://127.0.0.1"
        with TestClient(studio.create_app(":memory:"),base_url=origin) as c:
            key = c.get("/api/setup").json()["key"]
            for value in ("NaN","Infinity","-Infinity"):
                r = c.post("/api/runs",headers={"X-Relay-Key":key,"Content-Type":"application/json"},
                           content='{"task":"support.latest","harm":'+value+'}')
                self.assertEqual(r.status_code,422)
            self.assertFalse(c.get("/api/runs").json())
            self.assertEqual(c.get("/api/operations").json()["server_errors"],0)


if __name__=="__main__":
    unittest.main()
