"""Exercise the recorder using only temporary working trees."""
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import research_log as log


class ResearchJournal(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root/"results/study_trial/report.json"
        self.path.parent.mkdir(parents=True)
        self.view = self.root/log.LOG/"HISTORY.md"
        self.write(3)
        (self.root/"AGENTS.md").write_text("Test workspace", encoding="utf8")

    def write(self, matches):
        metric = dict(n=10, matched=matches, mismatched=0, withheld=10-matches, calls=20)
        self.path.write_text(json.dumps({"summary":{"all":{"example":metric}},
                                         "prompt":"DO_NOT_LOG_TEST_SECRET"}), encoding="utf8")

    def events(self):
        with closing(sqlite3.connect(self.view.parent/"journal.sqlite")) as db:
            return [json.loads(row[0]) for row in db.execute("SELECT payload FROM events ORDER BY id")]

    def test_repeated_run_and_changes_without_commit(self):
        self.assertEqual(log.record(self.root),(True,1))
        self.assertEqual(log.record(self.root),(False,1))
        (self.root/"model.py").write_text("print(42)", encoding="utf8")
        self.assertEqual(log.record(self.root),(True,2))
        self.assertIn("model.py",self.view.read_text(encoding="utf8"))
        self.assertEqual(log.record(self.root,checks={"suite":"FAIL"}),(True,3))
        self.assertEqual(log.record(self.root,checks={"suite":"pass"}),(True,4))
        self.assertEqual(log.record(self.root),(False,4))
        self.assertIn("suite FAIL",self.view.read_text(encoding="utf8"))

    def test_corrected_removed_and_rebuilt(self):
        log.record(self.root)
        self.write(0)
        log.record(self.root)
        self.assertIn("Risk undefined",self.view.read_text(encoding="utf8"))
        self.path.unlink()
        log.record(self.root)
        self.view.unlink()
        self.assertEqual(log.record(self.root,refresh=True),(False,3))
        text = self.view.read_text(encoding="utf8")
        self.assertIn("Missing",text)
        self.assertIn("[3, 0, 7, 20]",text)
        self.assertEqual(len(self.events()[0]["state"]["reports"]),1)

    def test_private_inputs_and_bad_metrics(self):
        (self.root/".env").write_text("DO_NOT_LOG_TEST_SECRET",encoding="utf8")
        (self.root/"calls.jsonl").write_text("DO_NOT_LOG_TEST_SECRET",encoding="utf8")
        log.record(self.root)
        self.write(11)
        log.record(self.root)
        self.assertNotIn("DO_NOT_LOG",json.dumps(self.events()))
        self.assertNotIn("calls.jsonl",json.dumps(self.events()))
        self.assertIn("Invalid report",self.view.read_text(encoding="utf8"))

    def test_classifier_provenance_and_sources(self):
        d = json.loads(self.path.read_text(encoding="utf8"))
        d["tabpfn"] = {"status":"measured"}
        with self.assertRaises(ValueError):
            log.extract("router_v2/report.json",d)
        del d["tabpfn"]
        d["summary"]["spider"] = d["summary"]["bird"] = d["summary"]["all"]
        with self.assertRaises(ValueError):
            log.extract("router_v2/report.json",d)

    def test_simultaneous_recorders(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _:log.record(self.root),range(6)))
        self.assertEqual(sum(a for a,n in results),1)
        self.assertEqual(len(self.events()),1)

    @unittest.skipUnless(shutil.which("git"),"Git required for hook")
    def test_real_commit_captures_once_without_staging(self):
        root = self.root
        shutil.copyfile(log.__file__,root/"research_log.py")
        def git(*args):
            return subprocess.run(["git",*args],cwd=root,check=True,
                                  capture_output=True,text=True).stdout
        git("init","-q")
        if log.git(root,"config","--get","core.hooksPath").returncode == 0:
            self.skipTest("Custom hooks path")
        post = root/".git/hooks/post-commit"
        post.parent.mkdir(exist_ok=True)
        post.write_bytes(b"unrelated hook")
        with self.assertRaises(ValueError):
            log.install(root)
        self.assertEqual(post.read_bytes(),b"unrelated hook")
        post.unlink()
        log.install(root)
        log.install(root)
        git("add","AGENTS.md")
        git("-c","user.name=Journal Test","-c","user.email=test@example.invalid",
            "-c","commit.gpgsign=false","commit","-qm","test")
        self.assertTrue(self.view.is_file())
        self.assertEqual(self.events()[0]["trigger"],"commit")
        self.assertEqual(self.events()[0]["state"]["head"],git("rev-parse","HEAD").strip())
        self.assertEqual(git("ls-files").strip(),"AGENTS.md")
        self.assertEqual(log.record(root),(False,1))


if __name__ == "__main__":
    unittest.main()
