import unittest
from catalog import QUESTIONS, MODELS
from verify_sql import public, audit, AUDITS, inside, run_sql
from policy import decision, fit, priority, PAIRS
from study import choose, acquire, cases, evaluate, fold_data, RULES, summary

# Independent reference SQL for validation. These strings never enter a model prompt.
GOLD={
"rental.available":"""SELECT id FROM bikes b WHERE NOT EXISTS (SELECT 1 FROM rentals r WHERE
r.bike_id=b.id AND started<=5 AND (ended IS NULL OR ended>5)) ORDER BY 1""",
"rental.overlap":"""SELECT DISTINCT a.bike_id FROM rentals a JOIN rentals b
ON a.bike_id=b.bike_id AND a.rowid<b.rowid
WHERE (a.ended IS NULL OR b.started<a.ended) AND (b.ended IS NULL OR a.started<b.ended) ORDER BY 1""",
"shop.net":"""SELECT id FROM orders o WHERE COALESCE((SELECT SUM(amount) FROM payments WHERE order_id=o.id),0)>
COALESCE((SELECT SUM(amount) FROM refunds WHERE order_id=o.id),0) ORDER BY 1""",
"shop.balanced":"""SELECT id FROM orders o WHERE (SELECT SUM(amount) FROM payments WHERE order_id=o.id)=
COALESCE((SELECT SUM(amount) FROM refunds WHERE order_id=o.id),0) ORDER BY 1""",
"support.latest":"""SELECT id FROM tickets t WHERE
(SELECT closed FROM updates WHERE ticket_id=t.id ORDER BY seq DESC LIMIT 1)=1 ORDER BY 1""",
"support.reopened":"""SELECT DISTINCT a.ticket_id FROM updates a JOIN updates b ON a.ticket_id=b.ticket_id
WHERE a.closed=1 AND b.closed=0 AND b.seq=(SELECT MIN(seq) FROM updates
WHERE ticket_id=a.ticket_id AND seq>a.seq) ORDER BY 1""",
"graph.two":"""SELECT c.id FROM cities c JOIN routes a ON a.dst=c.id JOIN cities b ON a.src=b.id
WHERE c.id<>1 AND EXISTS (SELECT 1 FROM routes WHERE src=1 AND dst=b.id)
AND NOT EXISTS (SELECT 1 FROM routes WHERE src=1 AND dst=c.id) GROUP BY c.id ORDER BY 1""",
"graph.oneway":"""SELECT DISTINCT r.src FROM routes r JOIN cities a ON r.src=a.id JOIN cities b ON r.dst=b.id
WHERE NOT EXISTS(SELECT 1 FROM routes s WHERE s.src=r.dst AND s.dst=r.src) ORDER BY 1""",
"course.all":"""SELECT id FROM learners l WHERE NOT EXISTS (SELECT 1 FROM required r
WHERE NOT EXISTS (SELECT 1 FROM earned e WHERE e.learner_id=l.id AND e.skill=r.skill)) ORDER BY 1""",
"course.one":"""SELECT id FROM learners l WHERE (SELECT COUNT(*) FROM required r
WHERE NOT EXISTS (SELECT 1 FROM earned e WHERE e.learner_id=l.id AND e.skill=r.skill))=1 ORDER BY 1""",
"inventory.second":"""SELECT id FROM items i WHERE stock IS NOT NULL AND
(SELECT COUNT(DISTINCT stock) FROM items j WHERE j.category=i.category AND j.stock>i.stock)=1 ORDER BY 1""",
"inventory.high":"""SELECT id FROM items i WHERE stock>(SELECT AVG(stock) FROM items j
WHERE j.category=i.category AND j.id<>i.id) ORDER BY 1"""
}


class SQLQuality(unittest.TestCase):
    def test_reference_agreement(self):
        self.assertEqual(set(GOLD),set(QUESTIONS))
        for task, query in GOLD.items():
            with self.subTest(task=task):
                self.assertEqual([r["verdict"] for r in public(task,query)],["pass"]*4)
                self.assertEqual(audit(task,query),AUDITS)

    def test_unsafe_and_malformed_rejected(self):
        for sql in ("DELETE FROM items","SELECT * FROM sqlite_master","SELECT randomblob(100000)",
                    "SELECT 1; SELECT 1", "SELECT 1,2","SELECT NULL","SELECT 1.0"):
            self.assertIsNone(run_sql("inventory",inside("inventory",0),sql))

    def test_audit_reveals_bad_acceptance(self):
        query=GOLD["inventory.high"].replace("i WHERE","i WHERE id<=5 AND")
        self.assertTrue(all(t["verdict"]=="pass" for t in public("inventory.high",query)))
        self.assertLess(audit("inventory.high",query),AUDITS)


class DecisionTests(unittest.TestCase):
    def test_symmetric_no_data(self):
        self.assertEqual(decision(fit([]))["action"],"abstain")
        self.assertEqual(fit([("wrong",None),None]),fit([]))

    def test_information_value(self):
        # Symmetric prior, penalty 2. A positive posterior action occurs after a success.
        self.assertAlmostEqual(decision(fit([]))["value_of_pair"],5/27)
        self.assertEqual(priority(.2,10,2),1.)
        self.assertEqual(decision(fit([("verified","wrong")]*20))["value_of_pair"],0.)

    def test_time_budget(self):
        m=fit([("abstain","verified")]*2)
        self.assertEqual(decision(m)["action"],"switch")
        self.assertEqual(decision(m,seconds=(1,30),price=.1)["action"],"abstain")
        self.assertEqual(decision(m,seconds=(1,30),left=.5,consider_stop=False)["action"],"abstain")
        self.assertEqual(decision(m,seconds=(1,30),left=2,consider_stop=False)["action"],"repair")
        with self.assertRaises(ValueError):
            decision(m,harm=-1)

    def test_marginal_identity(self):
        m=fit([("abstain","verified"),("wrong","verified"),("verified","wrong")])
        values=decision(m)["scores"]
        for i,act in enumerate(("repair","switch")):
            marg=sum(v for v,k in zip(m,PAIRS) if k[i]=="verified")-2*sum(v for v,k in zip(m,PAIRS) if k[i]=="wrong")
            self.assertAlmostEqual(values[act],marg/sum(m))

    def test_correlation_can_change_information_value(self):
        same=[int(r==s) for r,s in PAIRS]
        other=[int((r,s) in (("verified","abstain"),("wrong","wrong"),("abstain","verified"))) for r,s in PAIRS]
        a,b=decision(same),decision(other)
        self.assertEqual(a["scores"],b["scores"])
        self.assertAlmostEqual(decision(same,harm=1)["value_of_pair"],1/12)
        self.assertAlmostEqual(decision(other,harm=1)["value_of_pair"],1/6)

    def test_budgeted_reveals(self):
        called=[]
        def reveal(i):
            called.append(i)
            return "verified","abstain"
        for method in ("uniform","fewest","information"):
            called.clear()
            acquire(["a","b"]*6,reveal,4,method,123)
            self.assertEqual(len(called),4)
            self.assertEqual(len(set(called)),4)

    def test_empty_risk(self):
        self.assertIsNone(summary([])["risk"])

    def test_single_call(self):
        for name in RULES:
            self.assertEqual(choose(name,(MODELS[0],"invalid"),[],calls=1)["action"],"abstain")
            self.assertEqual(choose(name,(MODELS[0],"passed"),[],calls=1)["action"],"draft")


class MatchedReplay(unittest.TestCase):
    def test_replay_and_cost(self):
        rows=cases()
        self.assertEqual(len(rows),24)
        for name in RULES:
            m=evaluate(rows,name)["metrics"]
            self.assertEqual(m["verified"]+m["wrong"]+m["abstain"],24)
            self.assertLessEqual(m["calls"],48)
            self.assertEqual(evaluate(rows,name,calls=1)["metrics"]["calls"],24)

    def test_holdouts(self):
        rows=cases()
        self.assertEqual(len(list(fold_data(rows))),6)
        for fam,train,test in fold_data(rows):
            self.assertEqual(len(test),4)
            self.assertEqual(len(train),sum(r["family"]!=fam and r["bucket"][1]!="passed" for r in rows))


if __name__=="__main__":
    unittest.main()
