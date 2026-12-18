"""Offline examples for the controlled mechanical route."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mechanical_checks import gear_residuals, sweep


class CouplingTests(unittest.TestCase):
    def test_engaged_external_and_independent_initial_phase(self):
        errors = gear_residuals([0, .3, .6], [1, .9, .8], 12, 36)
        for e in errors:
            self.assertAlmostEqual(e, 0)
        self.assertAlmostEqual(gear_residuals([0, .3], [0, .1], 12, 36)[1], .2)

    def test_internal_and_orbiting(self):
        self.assertAlmostEqual(gear_residuals([0, 3], [0, 1], 10, 30, internal=True)[1], 0)
        errors = gear_residuals([0, 4, 8], [0, 0, 0], 10, 30, carrier=[0, 1, 2])
        self.assertEqual(errors, [0, 0, 0])

    def test_catches_mid_cycle_slip_even_if_endpoint_matches(self):
        residuals = gear_residuals([0, math.tau, math.tau * 2], [0, 0, -math.tau], 15, 30)
        self.assertAlmostEqual(residuals[1], math.pi)
        self.assertAlmostEqual(residuals[2], 0)

    def test_bad_tracks(self):
        for args in (([0], [0], 2, 2), ([0, 1], [0], 2, 2), ([0, 1], [0, 0], True, 2),
                     ([0, 1], [0, 0], 3, 0), ([0, math.nan], [0, 0], 1, 2),
                     ([0, 1], [0, math.inf], 2, 2)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                gear_residuals(*args)
        with self.assertRaises(ValueError):
            gear_residuals([1, 2], [3, 4], 5, 6, carrier=[0])

    def test_invalid_sweep_before_blender(self):
        for names, pairs, start, end, n in (([], [], 0, 1, 1), (["A"], [("A", "B")], 0, 1, 1),
                                           (["A"], [], 4, 2, 1), (["A"], [], 1, 2, 0)):
            with self.assertRaises(ValueError):
                sweep(names, pairs, start=start, end=end, substeps=n)
