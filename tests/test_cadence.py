"""Synthetic timed shotbooks for the standalone cadence check."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from retention_timeline import check_cadence


class CadenceTests(unittest.TestCase):
    def setUp(self):
        self.fast = dict(tier="TRANSITION_FAST", start=0, end=0.5, speed_x=1.5, shutter_deg=180)
        self.slow = dict(tier="HERO_SLOW", start=0.5, end=2.5, speed_x=0.30,
                         dwell_s=0.6, foley_s=[1.9, 2.5])
        self.brake = dict(tier="SECONDARY_BRAKE", start=3.1, end=4.6)
        self.rows = [self.fast, self.slow, self.brake]
        self.plan = {"shots": [{"shotbook": dict(start=0, end=4.6, cadence=self.rows)}]}

    def test_bounds_and_handoff_across_shots(self):
        check_cadence(self.plan)
        self.slow.update(end=4, dwell_s=1.5, foley_s=[3, 4], speed_x=0.35)
        self.plan["shots"] = [
            {"shotbook": dict(start=0, end=0.5, cadence=[self.fast])},
            {"shotbook": dict(start=0.5, end=5.5, cadence=[self.slow])},
        ]
        check_cadence(self.plan)

    def test_bad_tiers_rates_and_intervals(self):
        for index, edit in [
            (0, dict(tier="FAST")), (0, dict(shutter_deg=90)), (0, dict(speed_x=float("nan"))),
            (0, dict(end=0.49)), (1, dict(speed_x=0.29)), (1, dict(dwell_s=0.59)),
            (1, dict(end=2.49)), (1, dict(foley_s=[1.99, 2.5])), (1, dict(foley_s=[2, 2.6])),
            (2, dict(start=3.09)), (2, dict(end=4.09)), (2, dict(foley_s=[3.2, 4])),
        ]:
            with self.subTest(index=index, edit=edit), self.assertRaises(ValueError):
                rows = self.rows.copy()
                rows[index] = dict(rows[index], **edit)
                check_cadence({"shots": [{"shotbook": dict(start=0, end=4.6, cadence=rows)}]})

    def test_missing_and_excess_beats(self):
        gap = self.slow.pop("foley_s")
        with self.assertRaisesRegex(ValueError, "Silent/Foley"):
            check_cadence(self.plan)
        self.slow["foley_s"] = gap
        for start in (5, 8):
            self.rows.append(dict(self.slow, start=start, end=start + 2, foley_s=[start, start + 1]))
        self.plan["shots"][0]["shotbook"]["end"] = 11
        with self.assertRaisesRegex(ValueError, "Silent/Foley"):
            check_cadence(self.plan)

    def test_untagged_shot(self):
        self.plan["shots"].append({"shotbook": dict(start=4.6, end=6)})
        with self.assertRaisesRegex(ValueError, "missing"):
            check_cadence(self.plan)
