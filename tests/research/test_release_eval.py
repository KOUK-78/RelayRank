from contextlib import closing
from pathlib import Path
import json
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import external_eval as ev
import journal_view
import models
import release_collect as collect
import release_eval as run
import release_limits as audit
import release_metrics as stats
import studio


def row(source,i,match,agreement,learned):
    return dict(source=source,db=source+str(i%2),shape=str(i%3),task=f"{source}:{i}",
                agreement=agreement,learned=learned,executable=True,match=match,score=.5)


class PairedTests(unittest.TestCase):
    def test_public_summary_when_present(self):
        path = run.REPORT/"report.json"
        if not path.is_file():
            self.skipTest("No aggregate report in this checkout")
        report=run.read(path)
        self.assertEqual(run.digest(run.read(run.REPORT/"commitment.json")),report["seal"])
        for source,n in (("all",1169),("bird",669),("spider",500)):
            for m in stats.METHODS:
                r=report["summary"][source][m]
                self.assertEqual((r["n"],r["calls"]),(n,2*n))
                self.assertEqual(r["released"]+r["withheld"],n)
                self.assertEqual(r["matched"]+r["observed_wrong"]+r["ungradable"],r["released"])
                self.assertEqual(r["mismatched"],r["observed_wrong"]+r["ungradable"])
                self.assertEqual(r["risk"],r["mismatched"]/r["released"] if r["released"] else None)
                self.assertEqual(r["upper_yield"],(r["matched"]+r["ungradable"])/n)
        if (run.REPORT/"sensitivity.json").is_file():
            other = run.read(run.REPORT/"sensitivity.json")
            self.assertEqual(other["primary"],report["outcomes"])
            for m,old in report["summary"]["all"].items():
                new=other["summary"]["all"][m]
                self.assertEqual(old["released"],new["released"])
                self.assertLessEqual(old["match_yield"],new["match_yield"])
                self.assertLessEqual(new["match_yield"],old["upper_yield"])

    def test_uncertain_answers_are_shared(self):
        data = [row(k,i,1,True,True) for k in ("bird","spider") for i in range(10)]
        data[0]["match"] = None
        self.assertEqual(stats.decision(data)["net_range"],[0,0])
        data[0]["agreement"] = False
        d = stats.decision(data)
        self.assertTrue(d["inconclusive"])
        self.assertEqual(d["net_range"],[0,1])
        self.assertTrue(d["learned_feasible"])
        self.assertEqual(stats.metrics(data,"learned")["observed_wrong"],0)
        self.assertEqual(stats.metrics(data,"learned")["mismatched"],1)
        data[0].update(agreement=True,learned=False)
        self.assertEqual(stats.decision(data)["net_range"],[-1,0])

    def test_zero_coverage_and_seed(self):
        data=[row(k,i,i%2,True,False) for k in ("bird","spider") for i in range(8)]
        with patch.object(stats,"REPS",100):
            obj=stats.report(data)
            self.assertEqual(obj,stats.report(data))
            self.assertEqual(obj["database"]["pooled"]["learned_risk"]["undefined"],100)
            self.assertIsNone(obj["summary"]["all"]["learned"]["risk"])
            self.assertEqual(obj["secondary"]["bird"]["random_withholding"]["agreement"]["mean_matches"],4)
            lo,hi=obj["database"]["pooled"]["gain"]["interval"]
            self.assertTrue(-1<=lo<-.5<hi<=0)
            json.dumps(obj,allow_nan=False)

    def test_guarded_scoring(self):
        with closing(sqlite3.connect(":memory:")) as db:
            for sql in ("SELECT 1.123456789, NULL UNION ALL SELECT 1.123456789, NULL",
                        "SELECT CURRENT_DATE", "SELECT 2 UNION ALL SELECT 1","SELECT NULL WHERE 0"):
                for ordered in (False,True):
                    self.assertEqual(ev.execute(db,sql,ordered),audit.expanded(db,sql,ordered)[2])
            sql="WITH RECURSIVE a(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM a WHERE x<4097) SELECT x FROM a"
            self.assertIsNone(ev.execute(db,sql))
            self.assertEqual(audit.expanded(db,sql,False),("longer_than_any_release",4097,None))
            self.assertEqual(audit.expanded(db,"DROP TABLE a",False)[0],"invalid")
            self.assertIsNone(ev.execute(db,"SELECT DATETIME()"))
            self.assertEqual(audit.expanded(db,"SELECT DATETIME()",False)[2],ev.execute(db,"SELECT DATETIME('now')"))
            self.assertEqual(run.label(db,"SELECT 2 UNION ALL SELECT 1","SELECT 1 UNION ALL SELECT 2 ORDER BY 1",False),0)
            self.assertEqual(run.label(db,"SELECT 2 UNION ALL SELECT 1","SELECT 1 UNION ALL SELECT 2",False),1)
            with self.assertRaises(ValueError):
                run.label(db,"SELECT 1","SELECT 1",True)

    def test_no_label_on_blind_path(self):
        with closing(sqlite3.connect(":memory:")) as db, patch.object(run,"inputs",side_effect=AssertionError):
            model=unittest.mock.Mock()
            model.predict.return_value=.7
            a=run.blind(model,.7,"Count",({"sql":"SELECT 2"},{"sql":"SELECT 1"}),db)
            self.assertTrue(a["learned"])
            self.assertFalse(a["agreement"])
            b=run.blind(model,.7,"Count",({"sql":""},{"sql":""}),db)
            self.assertFalse(b["executable"])
            self.assertFalse(b["agreement"])

    def test_reject_tampering_and_reordering(self):
        m=models.MODELS[0]
        body=json.dumps(dict(model=m,digest=models.DIGESTS[m],prompt_hash=models.fingerprint("prompt")))
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE calls(seq,task,body,checksum)")
            db.execute("INSERT INTO calls VALUES(0,'key',?,?)",(body,models.fingerprint(body)))
            jobs=[("key",m,"prompt")]
            self.assertEqual(collect.saved(db,jobs),[json.loads(body)])
            with self.assertRaises(ValueError):
                collect.saved(db,[("other",m,"prompt")])
            db.execute("UPDATE calls SET body='{}'")
            with self.assertRaises(ValueError):
                collect.saved(db,jobs)

    def test_progress_projection(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            folder=root/"runtime/release1"
            folder.mkdir(parents=True)
            path=folder/"progress.json"
            self.assertEqual(journal_view.experiment(root)["state"],"idle")
            data=dict(completed=30,total=3130,updated=100,state="running",model="qwen2:7b",
                      input_tokens=80,output_tokens=50,wall_seconds=100,empty=2,seconds_per_call=1.5,
                      sql="PRIVATE")
            path.write_text(json.dumps(data))
            result=journal_view.experiment(root,102)
            self.assertEqual(result["eta_seconds"],4650)
            self.assertNotIn("PRIVATE",str(result))
            self.assertEqual(journal_view.experiment(root,440)["state"],"stale")
            self.assertIsNone(journal_view.experiment(root,440)["eta_seconds"])
            path.write_text(json.dumps(dict(data,seconds_per_call=float("nan"))))
            self.assertEqual(journal_view.experiment(root)["state"],"unavailable")
            path.write_text(json.dumps(dict(data,state="generated",completed=3130)))
            (folder/"seal.json").touch()
            self.assertEqual(journal_view.experiment(root)["state"],"sealed")

    def test_read_only_monitor(self):
        with TestClient(studio.create_app(":memory:"),base_url="http://localhost") as client:
            self.assertIn("gpu",client.get("/api/experiment").json())
            self.assertEqual(client.get("/api/experiment",headers={"Sec-Fetch-Site":"cross-site"}).status_code,403)
            self.assertNotEqual(client.post("/api/experiment").status_code,200)
