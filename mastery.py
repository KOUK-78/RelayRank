"""Week 1 worked practical and seven executable checks."""
import unittest


def next_action(verdicts, used, limit):
    """Return ACCEPT for exactly four passes. Otherwise return SWITCH if another
    call is possible and ABSTAIN if not. Reject invalid budgets with ValueError.
    used and limit are integers and must satisfy 1 <= used <= limit <= 2.
    """
    if type(used) is not int or type(limit) is not int or not 1 <= used <= limit <= 2:
        raise ValueError("Require one or two attempts within the call budget")
    if list(verdicts) == ["pass"] * 4:
        return "ACCEPT"
    return "ABSTAIN" if used == limit else "SWITCH"


class Practical(unittest.TestCase):
    def test_pass(self):
        self.assertEqual(next_action(["pass"]*4,1,2),"ACCEPT")

    def test_last_chance(self):
        self.assertEqual(next_action(["pass"]*4,2,2),"ACCEPT")

    def test_incomplete(self):
        self.assertEqual(next_action(["pass"]*3,1,2),"SWITCH")

    def test_empty(self):
        self.assertEqual(next_action([],1,1),"ABSTAIN")

    def test_fail(self):
        self.assertEqual(next_action(["pass","fail","pass","pass"],1,2),"SWITCH")

    def test_error(self):
        self.assertEqual(next_action(["pass","error"],2,2),"ABSTAIN")

    def test_limit(self):
        for used,limit in [(0,2),(1,0),(3,3),(2,1),(-1,1),(True,2),(1,1.5)]:
            with self.assertRaises(ValueError):
                next_action([],used,limit)


if __name__=="__main__":
    unittest.main(verbosity=2)
