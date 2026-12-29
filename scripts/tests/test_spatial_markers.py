"""Exercise the 3D frame inventory without media or approval records."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from label_permission_guard import validate_spatial_text_plan


class SpatialMarkers(unittest.TestCase):
    def test_compact_geometry_comparisons(self):
        errors = []
        checks = SimpleNamespace(data={"shots": [{"id": "S", "modality": "controlled_3d"}]},
                                 need=lambda ok, message: ok or errors.append(message))
        item = dict(surface="frame", shot_ids=["S"], representation="spatial_3d")
        for allowed, labels in (
            (True, ["A", "α", "Ø₁", "R₂", "D₁→D₂", "d1 -> d2", "Ø₁ → Ø₂", "Ø₁ -> Ø₂"]),
            (False, ["larger diameter", "22 mm", "15 MPa", "22", "D12", "D₁ → 22", "A→B→C", "D=2"]),
        ):
            for label in labels:
                with self.subTest(label=label):
                    errors.clear()
                    validate_spatial_text_plan(checks, dict(item, text=label))
                    self.assertEqual(not errors, allowed, errors)
