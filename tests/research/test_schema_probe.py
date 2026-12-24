import hashlib
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path

import release_eval as base
from probe_cases import CASES, populate
from router3_rule import METHODS
from schema_probe import OUT, FILES


class NewSchemaTests(unittest.TestCase):
    def test_original_schema_manifest(self):
        p=base.read(OUT/"panel.json")
        self.assertEqual(base.digest(p),"99e96cd9d071cffe58d9346c5b2f1ccbc5b234b4b938c0c3cfe3886cf3380d29")
        for name in FILES:
            data=(Path(__file__).resolve().parents[2]/name).read_bytes().replace(b"\r\n",b"\n")
            self.assertEqual(hashlib.sha256(data).hexdigest(),p["code"][name],name)

    def test_perturbations_and_compilation(self):
        self.assertEqual(len(CASES),4)
        for name,(tables,queries) in CASES.items():
            self.assertEqual(len(queries),8)
            all_rows=set()
            for variant in (0,1,2):
                with closing(sqlite3.connect(":memory:")) as db:
                    populate(db,name,variant)
                    all_rows.add(tuple(db.iterdump()))
                    for _,sql in queries:
                        db.execute("EXPLAIN QUERY PLAN "+sql).fetchall()
            self.assertEqual(len(all_rows),3)

    def test_grade_conservation(self):
        report=base.read(OUT/"report.json")
        self.assertEqual(report["seal"],base.digest(base.read(OUT/"seal.json")))
        self.assertEqual(set(report["by_schema"]),set(CASES))
        for m in METHODS:
            one,three=report["single"][m],report["all_three"][m]
            self.assertEqual(one["released"],three["released"])
            self.assertLessEqual(three["matched"],one["matched"])
            self.assertEqual(three["calls"],64)
            for key in ["n","matched","mismatched","withheld","calls"]:
                self.assertEqual(three[key],sum(b[m][key] for b in report["by_schema"].values()))
