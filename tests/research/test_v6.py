"""Synthetic checks only. No fitted model results are inferred from these fixtures."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.v5.stats import sign_flip
from experiments.v6 import protocol as p, power, readers


def examples():
    examples = []
    for k in range(2):
        for i in range(40):
            x = [0]*62
            x[0]=x[30]=x[60]=1
            x[2]=int(i<6)
            name = f"{k}-{i}"
            examples.append(dict(task=name, db=str(k), family=str(k), source=str(k),
                question_hash=name, draft_hash=name, features=x, witness=True,
                tabpfn=i/40, logistic=i/40, stable=True, changes=0, conflicts=0,
                calls=2, generation_ms=20, probe_ms=1))
    return examples


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.rows = examples()
        self.old = {k:["old"] for k in p.KEYS}

    def freeze(self):
        return p.freeze(self.rows, self.old, per_source=1)

    def test_leakage_and_budget(self):
        for change in (dict(db="old"),dict(family="old"),dict(task="old"),
                       dict(question_hash="old"),dict(calls=1),dict(grade=True),
                       dict(tabpfn=float("nan")),dict(question_hash="0-1")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.rows = examples()
                self.rows[0].update(change)
                self.freeze()

    def test_reject_short_test(self):
        with self.assertRaises(ValueError):
            p.freeze(self.rows, self.old)

    def test_seal_precedes_grades(self):
        lock = self.freeze()
        sealed = p.digest(lock)
        labels = {r["task"]:dict(draft_hash=r["draft_hash"],checks=[True]*3) for r in self.rows}
        result = p.evaluate(lock,sealed,labels)
        self.assertEqual(result["overall"]["rule"]["released"],12)
        self.assertEqual(result["overall"]["tabpfn"]["calls"],160)
        self.assertEqual(result["raw_p"],1)
        self.assertEqual(result["shared"],0)
        self.assertFalse(result["primary_success"])
        labels["0-0"]["draft_hash"]="wrong"
        with self.assertRaises(ValueError):
            p.evaluate(lock,sealed,labels)
        lock["choices"][0]["methods"]=[]
        with self.assertRaises(ValueError):
            p.evaluate(lock,sealed,{})

    def test_missing_counts_against_release(self):
        data = self.freeze()
        result = p.evaluate(data, p.digest(data), {})
        self.assertEqual(result["overall"]["tabpfn"]["risk"],1)
        self.assertEqual(result["overall"]["tabpfn"]["unknown"],12)
        self.assertFalse(result["criteria"]["complete_grading"])

    def test_no_backfill(self):
        for r in self.rows:
            r["witness"]=False
        data = self.freeze()
        report = p.evaluate(data,p.digest(data),{})
        self.assertIsNone(report["overall"]["tabpfn"]["risk"])
        self.assertFalse(report["criteria"]["full_quota"])

    def test_known_failure_still_requires_complete_grading(self):
        data = self.freeze()
        labels = {r["task"]:dict(draft_hash=r["draft_hash"],checks=[True]*3) for r in self.rows}
        labels["0-0"]["checks"] = [False, None, True]
        result = p.evaluate(data, p.digest(data), labels)
        self.assertEqual(result["overall"]["rule"]["mismatched"],1)
        self.assertEqual(result["incomplete_primary_questions"],1)
        self.assertFalse(result["criteria"]["complete_grading"])

    def test_full_size_synthetic_design(self):
        panel = []
        grades = {}
        for j in range(p.PER_SOURCE):
            for row in examples():
                key = f"{j}/{row['task']}"
                group = f"{j}/{row['source']}"
                row.update(task=key, question_hash=key, draft_hash=key, db=group, family=group)
                panel.append(row)
                grades[key] = dict(draft_hash=key, checks=[row["tabpfn"] > .1, True, True])
        data = p.freeze(panel,self.old)
        report = p.evaluate(data,p.digest(data),grades)
        self.assertEqual(report["physical_calls"],16000)
        self.assertEqual(report["overall"]["tabpfn"]["released"],1200)
        self.assertTrue(report["primary_success"])
        grades["0/0-0"]["checks"] = [False, None, True]
        self.assertFalse(p.evaluate(data,p.digest(data),grades)["primary_success"])

    def test_exact_tail(self):
        for d in ([1]*6, [1]*5, [0]*8, [6,1,1,2,2,4,1,-1], [3]*8+[-1]):
            self.assertEqual(power.favorable(d), sum(d)>0 and sign_flip(d)<=.05)

    def test_reader_key_stays_closed_until_ready(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i in (1,2):
                path = root/f"reader{i}"
                path.mkdir()
                with (path/"judgments.csv").open("w",newline="") as f:
                    w=csv.writer(f)
                    w.writerow(["case","A_valid","B_valid","uncertain_intent","rationale"])
                    w.writerows([[j,"yes","no","no","reason"] for j in range(208)])
            key = {str(j):dict(reader1="A",reader2="B") for j in range(208)}
            (root/"coordinator_only.json").write_text(json.dumps(key))
            self.assertEqual(readers.check(root)["needs_adjudication"],208)
            (root/"coordinator_only.json").unlink()
            path = root/"reader1"/"judgments.csv"
            path.write_text(path.read_text().replace("reason","",1))
            self.assertFalse(readers.check(root)["ready"])
