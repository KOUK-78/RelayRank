"""Offline checks. Model-boundary tests never import TabPFN or contact an external service."""
from contextlib import redirect_stdout
from hashlib import sha256
from importlib.util import find_spec
from io import StringIO
import json
from math import log
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import coach
import holdout
import sessions
import studio
import study
import tabular
import week3


class Adapter(unittest.TestCase):
    def test_missing_weights_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"missing.ckpt"
            self.assertFalse(tabular.availability(path)["checkpoint_found"])
            with self.assertRaisesRegex(RuntimeError,"No score"):
                tabular.local_model(path)
            path.touch()
            self.assertFalse(tabular.availability(path)["checkpoint_found"])

    def test_reversed_pair_excludes_missing_and_ties(self):
        rows=[dict(x=[i],labels=dict(a=a,b=b)) for i,(a,b) in enumerate([
            ("wrong","verified"),("abstain","wrong"),("wrong","wrong"),(None,"verified")])]
        self.assertEqual(tabular.pair_data(rows,"a","b"),([[0],[1]],[0,1],1,1))
        self.assertEqual(tabular.pair_data(rows,"b","a"),([[0],[1]],[1,0],1,1))

    @unittest.skipUnless(find_spec("numpy"),"optional adapter needs numpy")
    def test_reversed_column_and_shape_contract(self):
        class Classifier:
            classes_=[1,0]
            def fit(self,x,y):
                self.shapes=x.shape,y.shape
            def predict_proba(self,q):
                self.query=q.shape
                return [[.8,.2],[.7,.3]]
        model=Classifier()
        x=[[1,0,0,2],[0,1,1,2]]
        self.assertEqual(tabular.predict(model,x,[0,1],x),[.8,.7])
        self.assertEqual((model.shapes,model.query),(((2,4),(2,)),(2,4)))
        for y,q in (([1,1],x),([0,1],[[1]]),([0,1],[[0,0,0,float("inf")]])):
            with self.assertRaises(ValueError):
                tabular.predict(model,x,y,q)
        for bad in ([[1,1]]*2,[[.8,.2]],[[1.01,-.01]]*2,[[0,float("nan")]]*2):
            model.predict_proba=lambda q:bad
            with self.assertRaises(ValueError):
                tabular.predict(model,x,[0,1],x)

    def test_matched_folds(self):
        report=tabular.experiment()
        self.assertEqual((report["fitted_pairs"],report["failed_starts"]),(16,21))
        self.assertEqual(len(report["folds"]),6)
        for fold in report["folds"]:
            self.assertNotEqual(fold["family"],"library")
            for r in fold["ranks"]:
                self.assertTrue(r["task"].startswith(fold["family"]+"."))
                self.assertAlmostEqual(sum(r["votes"].values()),3.)
            for pair in fold["pairs"]:
                self.assertEqual(pair["training"][1],4)
                self.assertEqual(pair["query"],[len(fold["ranks"]),4])
                self.assertEqual(pair["labels"],pair["training"][:1])
        m=report["strict_replay"]["metrics"]
        self.assertEqual((m["verified"],m["wrong"],m["abstain"],m["calls"]),(3,0,21,45))


class Protocol(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=[json.loads(line) for line in holdout.LOG.read_text().splitlines()]

    def test_gold_and_lock(self):
        holdout.verify_lock()
        self.assertEqual(holdout.validate_gold(),120)
        self.assertEqual(len(set(holdout.PUBLIC+holdout.GATE+holdout.AUDIT)),60)
        data={"members":[(1,),(2,),(3,)],"loans":[(1,9,None),(1,9,0),(2,10,None),(3,8,0),(98,2,None)]}
        self.assertEqual(holdout.expected("overdue",data),[1])
        self.assertEqual(holdout.expected("finished",data),[3])

    def test_log_integrity_and_original_comparison(self):
        digest=sha256(holdout.LOG.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
        self.assertEqual(digest,"0327994ee39876360b31b7deabf89f040566de49b316ae0a398d0f6032af7098")
        run=holdout.replay(self.rows)
        for name,cost,n in [("draft",0.,4),("guided",-.025,6)]:
            self.assertEqual(run["summary"][name],dict(verified=0,wrong=0,withheld=4,calls=n,
                                                      coverage=0.,risk=None,utility=cost))
        self.assertEqual(len(run["runs"]),8)
        self.assertTrue(all(r["calls"]<=2 for r in run["runs"]))

    def test_reject_corrupt_or_incomplete_collection(self):
        for bad in (self.rows[1:],self.rows+self.rows[:1],
                    [dict(self.rows[0],digest="bad")]+self.rows[1:],
                    [dict(self.rows[0],prompt_hash="bad")]+self.rows[1:]):
            with self.assertRaises(ValueError):
                holdout.replay(bad)
        with self.assertRaises(FileExistsError):
            holdout.collect()

    def test_no_private_fixture_in_feedback(self):
        with patch.object(holdout,"fixture",wraps=holdout.fixture) as called:
            text=holdout.prompt("finished","SELECT 0")
        self.assertTrue(called.called)
        self.assertTrue(all(a.args[0] in holdout.PUBLIC for a in called.call_args_list))
        self.assertIn("expected",text)
        self.assertNotIn("audit",text)

    def test_post_hoc_ordering_is_separate(self):
        seen=week3.output_diagnostics(self.rows)
        self.assertEqual(len(seen),6)
        for r in seen:
            if r["task"]=="overdue":
                self.assertEqual(r["matching_fixtures"],dict(raw=42,ascending=60,unique_ascending=60))
                self.assertEqual(r["first_mismatch"]["observed"],[79,13])
            else:
                self.assertLess(r["matching_fixtures"]["unique_ascending"],60)
        self.assertEqual(holdout.replay(self.rows)["summary"]["draft"]["verified"],0)

    def test_adversarial_failures_and_correction(self):
        examples=week3.counterexamples()
        self.assertEqual(examples["inventory.second"]["expected"],[2,4,5])
        self.assertEqual(examples["graph.oneway"]["observed"],[3,88])
        trace=week3.feedback()
        self.assertEqual(trace["public_passes"],[2,4])
        self.assertTrue(trace["gate"]["passed"])
        self.assertEqual(trace["comparison"]["diagnostic_strict"]["wrong"],0)
        self.assertEqual(trace["comparison"]["diagnostic"]["wrong"],3)

    def test_attention_and_expected_information(self):
        keys=[[0],[log(2)],[log(4)]]
        self.assertAlmostEqual(week3.attend([1],keys,[0,1,1])["context"],6/7)
        self.assertAlmostEqual(week3.attend([1],keys,[0,1,0])["context"],2/7)
        self.assertAlmostEqual(week3.attend([1],[[1000],[1000]],[2,4])["context"],3)
        with self.assertRaises(ValueError):
            week3.attend([1,2],keys,[1,1,1])
        a,b=week3.information()
        self.assertEqual(a["scores"],b["scores"])
        for r,gain in [(a,1/12),(b,1/6)]:
            self.assertAlmostEqual(r["value_of_pair"],gain)
            self.assertAlmostEqual(r["priority"],gain*6)

    def test_incomplete_checks_fail_closed(self):
        case={"name":"example","verdict":"pass"}
        for checks in [[],[case],[case]*4]:
            with patch("study.public",return_value=checks),patch("study.audit") as audit:
                result=study.grade("support.latest",dict(sql="SELECT 1",model="fake"))
                self.assertEqual(result["result"],"abstain")
                audit.assert_not_called()

    def test_history_write_failure_and_recovery(self):
        history=studio.History(":memory:")
        self.addCleanup(history.close)
        spec=studio.RunSpec(task="support.latest")
        history.db.execute("PRAGMA query_only=ON")
        with self.assertLogs(studio.LOG,level="WARNING"):
            uid=history.submit(spec)
            history.pool.submit(lambda:None).result(timeout=15)
        failed=history.lookup(uid)
        self.assertEqual(failed["status"],"failed")
        self.assertIsNone(failed["result"])
        self.assertFalse(failed["events"])
        self.assertEqual(history.history()[0]["id"],uid)
        history.db.execute("PRAGMA query_only=OFF")
        other=history.submit(spec)
        history.pool.submit(lambda:None).result(timeout=15)
        self.assertEqual(history.lookup(other)["status"],"public_pass")
        self.assertEqual(history.lookup(uid)["status"],"failed")


class Lessons(unittest.TestCase):
    def test_exercises_run_independently(self):
        self.assertEqual(len(sessions.DAYS),21)
        self.assertEqual(sum(len(d["tests"]) for d in sessions.DAYS),70)
        with tempfile.TemporaryDirectory() as tmp:
            for d in sessions.DAYS:
                self.assertEqual(len(d["options"]),3)
                self.assertIn(d["key"],range(3))
                self.assertEqual(len(set(d["lines"])),len(d["lines"]))
                path=coach.starter(d["day"],Path(tmp))
                self.assertIn("NotImplementedError",path.read_text(encoding="utf8"))
                answer=sessions.script(d["day"],True)
                path.write_text(answer,encoding="utf8")
                coach.starter(d["day"],Path(tmp))
                self.assertEqual(path.read_text(encoding="utf8"),answer)
                proc=subprocess.run([sys.executable,"-I",str(path)],timeout=10,capture_output=True)
                self.assertEqual(proc.returncode,0,proc.stderr)
                self.assertIn(f"Passed {len(d['tests'])}/".encode(),proc.stdout)

    def test_browser_lessons_have_independent_starters(self):
        html=coach.render()
        data=json.loads(html.split('id="payload">')[1].split('</script>')[0])
        self.assertEqual(len(data),21)
        self.assertNotIn("@@DATA@@",html)
        for item in data:
            self.assertEqual(item["starter"],sessions.script(item["day"]))
            self.assertEqual(len(item["examples"]),len(item["tests"]))

    def test_quiz_only_follows_passing_code(self):
        with patch("coach.subprocess.run") as run,redirect_stdout(StringIO()):
            run.return_value.returncode=1
            self.assertFalse(coach.check("ignored",1,lambda _:self.fail()))
            run.return_value.returncode=0
            self.assertTrue(coach.check("ignored",1,lambda _:"1"))
            self.assertFalse(coach.check("ignored",1,lambda _:"2"))


if __name__=="__main__":
    unittest.main()
