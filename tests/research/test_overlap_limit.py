from unittest import TestCase
from experiments.overlap_limit import check, enumerate_grades


class ResolutionTests(TestCase):
    def test_real_panel(self):
        counts = check()
        self.assertEqual(sum(counts.values()), 256)
        self.assertEqual(min(counts), .125)
        self.assertEqual(counts[.125], 2)

    def test_six_disjoint_gains_needed(self):
        self.assertEqual(min(enumerate_grades(5)), .0625)
        self.assertEqual(min(enumerate_grades(6)), .03125)
        with self.assertRaises(ValueError):
            enumerate_grades(-1)
