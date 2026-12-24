from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import benchmark_intake as intake
import journal_view
import reference_check
import release_study as study
import research_log
import studio


class ReleasePlanTests(unittest.TestCase):
    def test_lock_and_manifest(self):
        doc=study.check()
        self.assertEqual(len(doc["rows"]),2568)
        self.assertEqual(doc["compile_failures"],[])
        for source in study.SOURCES:
            self.assertEqual(intake.validate(source)["prior_reference_matches"],144)
        test=[r for r in doc["rows"] if r["role"]=="evaluate"]
        self.assertEqual((len(test),len(set(r["db"] for r in test))),(1169,14))
        self.assertEqual(len(set(r["shape"] for r in test)),575)
        with patch.object(study,"fingerprints",return_value={}):
            with self.assertRaises(ValueError):
                study.check()

    def test_masked_query_leakage(self):
        doc=study.check()
        target=next(r for r in doc["rows"] if r["role"]=="fit")
        target["shape"]=next(r["shape"] for r in doc["rows"] if r["role"]=="evaluate")
        with self.assertRaisesRegex(ValueError,"Cross-split"):
            study.verify_split(doc)
        with self.assertRaises(ValueError):
            study.fit_selector([dict(task="bird:384")])

    def test_equal_calls_and_coverage(self):
        a=study.summarize([1]*15+[None]*85)
        b=study.summarize([1]*17+[None]*83)
        first=dict.fromkeys(study.SOURCES,a)
        second=dict.fromkeys(study.SOURCES,b)
        self.assertTrue(study.qualifies(first,second))
        second["bird"]=study.summarize([None]*100)
        self.assertIsNone(second["bird"]["risk"])
        self.assertFalse(study.qualifies(first,second))
        second["bird"]["calls"]-=1
        with self.assertRaises(ValueError):
            study.qualifies(first,second)

    def test_release_requires_valid_draft(self):
        a=SimpleNamespace(signature=None)
        b=SimpleNamespace(signature=(1,))
        self.assertEqual(study.decide(a,a,.95,.3),dict.fromkeys(["agreement","learned","executable"],False))
        self.assertEqual(study.decide(b,a,.95,.3),dict(agreement=False,learned=True,executable=True))
        self.assertTrue(study.decide(b,b,None,2)["agreement"])

    def test_isolated_reference(self):
        with TemporaryDirectory() as folder:
            file=Path(folder)/"small.sqlite"
            with closing(sqlite3.connect(file)) as db:
                db.execute("CREATE TABLE sample(id INTEGER)")
            with reference_check.instance(file) as copy:
                self.assertEqual(reference_check.smoke(copy,"SELECT count(*) FROM sample"),"ok")
                self.assertEqual(reference_check.smoke(copy,"DROP TABLE sample"),"execution_error")


class JournalViewTests(unittest.TestCase):
    def test_endpoint(self):
        with TestClient(studio.create_app(":memory:"),base_url="http://localhost") as client:
            result=client.get("/api/research")
            self.assertEqual(result.status_code,200)
            self.assertEqual(result.json()["intake"]["spider"]["heldout"],500)
            self.assertEqual(result.json()["intake"]["bird"]["limited"],33)
            self.assertEqual(client.get("/api/research",headers={"Sec-Fetch-Site":"cross-site"}).status_code,403)
            self.assertNotIn("prompt_hash",result.text)
            self.assertNotIn("journal.sqlite",result.text)

    def test_private_log_fallback_and_changes(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            self.assertEqual(journal_view.journal(root)["mode"],"files")
            (root/"private_module.py").write_text("PRIVATE_EXAMPLE")
            research_log.record(root)
            (root/"private_module.py").write_text("OTHER_EXAMPLE")
            research_log.record(root,checks={"routing":"FAIL"})
            data=journal_view.journal(root)
            self.assertEqual(len(data["events"]),2)
            self.assertEqual(data["events"][0]["checks"],{"routing":"FAIL"})
            self.assertNotIn("private_module",json.dumps(data))
            self.assertNotIn("EXAMPLE",json.dumps(data))
            (root/research_log.LOG/"journal.sqlite").write_bytes(b"damaged"*20)
            self.assertEqual(journal_view.journal(root)["mode"],"unavailable")
