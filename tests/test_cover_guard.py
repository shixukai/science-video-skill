"""Regression tests for route-aware cover style validation and zero-relaxation cover_guard gates."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "tests"))

import cover_guard  # noqa: E402
from cover_fixture import attach_cover_fixture, save_cover_fixture  # noqa: E402
from stage_checks import Checks  # noqa: E402


def _make_episode(route: str | None = None) -> dict:
    data = {
        "schema_version": 1,
        "episode_id": "SYNTH-COVER-STYLE",
        "delivery_scope": "release_package",
        "design": {},
        "deliverables": {},
        "qa": {},
    }
    if route is not None:
        data["design"]["production_route"] = route
    return data


class CoverGuardStyleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="science-cover-guard-")
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _run_guard(self, data: dict) -> list[str]:
        checks = Checks(data, self.root)
        cover_guard.validate_cover_review(checks)
        return checks.errors

    def _build_fixture(self, route: str | None = None, style: str | None = None) -> tuple[dict, dict]:
        data = _make_episode(route)
        record = attach_cover_fixture(data, self.root, style=style)
        return data, record

    def test_controlled_3d_accepts_truthful_3d_styles_and_rejects_2d_mislabel(self):
        for style in ("controlled_3d", "controlled_3d_realistic"):
            with self.subTest(style=style):
                data, _ = self._build_fixture(route="controlled_3d", style=style)
                self.assertEqual(self._run_guard(data), [])

        for bad_style in ("detailed_2d_nature", "", "3d", "cartoon", None):
            with self.subTest(bad_style=bad_style):
                data, record = self._build_fixture(route="controlled_3d", style="controlled_3d")
                record["variants"]["cover_3_4"]["style"] = bad_style
                save_cover_fixture(data, self.root, record)
                errs = self._run_guard(data)
                self.assertTrue(any("truthful 3D cover style" in e for e in errs), errs)

    def test_2d_and_legacy_episodes_keep_strict_detailed_2d_nature_backward_compatibility(self):
        for route in (None, "", "pure_2d", "google_flow", "local_realistic"):
            with self.subTest(route=route):
                data, _ = self._build_fixture(route=route)
                self.assertEqual(self._run_guard(data), [])

                data2, record2 = self._build_fixture(route=route, style="controlled_3d")
                errs = self._run_guard(data2)
                self.assertTrue(any("detailed_2d_nature" in e for e in errs), errs)

    def test_controlled_3d_zero_relaxation_on_all_existing_cover_gates(self):
        base_data, base_record = self._build_fixture(route="controlled_3d", style="controlled_3d")
        self.assertEqual(self._run_guard(base_data), [])

        # 1. Title position still enforced
        data, record = copy.deepcopy(base_data), copy.deepcopy(base_record)
        record["variants"]["cover_4_3"]["title_position"] = "bottom_left"
        save_cover_fixture(data, self.root, record)
        self.assertTrue(any("upper-left title" in e for e in self._run_guard(data)))

        # 2. Independent composition still enforced
        data, record = copy.deepcopy(base_data), copy.deepcopy(base_record)
        record["variants"]["cover_3_4"]["layout_kind"] = "video_frame_crop"
        save_cover_fixture(data, self.root, record)
        self.assertTrue(any("prohibited" in e for e in self._run_guard(data)))

        # 3. depicted_state still blocks answer_state
        data, record = copy.deepcopy(base_data), copy.deepcopy(base_record)
        record["variants"]["cover_3_4"]["depicted_state"] = "answer_state"
        save_cover_fixture(data, self.root, record)
        self.assertTrue(any("depicted_state" in e for e in self._run_guard(data)))

        # 4. Locked typography & flat fill & light override still enforced
        data, record = copy.deepcopy(base_data), copy.deepcopy(base_record)
        record["variants"]["cover_3_4"]["typography"]["stroke_shadow_or_backing"] = True
        save_cover_fixture(data, self.root, record)
        self.assertTrue(any("stroke_shadow_or_backing" in e for e in self._run_guard(data)))

        data, record = copy.deepcopy(base_data), copy.deepcopy(base_record)
        record["variants"]["cover_3_4"]["typography"].update(
            palette="daylight_terracotta", main_color_hex="#994B37", subtitle_color_hex="#193E4B"
        )
        save_cover_fixture(data, self.root, record)
        self.assertTrue(any("unified dark series cover baseline" in e for e in self._run_guard(data)))

        # 5. Mobile preview source_sha256 binding still enforced
        data, record = copy.deepcopy(base_data), copy.deepcopy(base_record)
        record["variants"]["cover_4_3"]["mobile_preview"]["source_sha256"] = "0" * 64
        save_cover_fixture(data, self.root, record)
        self.assertTrue(any("stale mobile preview source" in e for e in self._run_guard(data)))

        # 6. Comparison baseline/export/preview hash bindings still enforced
        for key in ("baseline_sha256", "export_sha256", "preview_sha256"):
            with self.subTest(stale_comparison_key=key):
                data, record = copy.deepcopy(base_data), copy.deepcopy(base_record)
                record["variants"]["cover_4_3"]["comparison"][key] = "0" * 64
                save_cover_fixture(data, self.root, record)
                self.assertTrue(any("stale comparison bindings" in e for e in self._run_guard(data)))

        # 7. Independent reviewer still enforced
        data, record = copy.deepcopy(base_data), copy.deepcopy(base_record)
        record["reviewer"] = record["producer"]
        data["qa"]["covers"]["reviewer"] = record["reviewer"]
        save_cover_fixture(data, self.root, record)
        self.assertTrue(any("independent reviewer must differ" in e for e in self._run_guard(data)))

    def test_initial_style_reference_supports_per_variant_baseline_images_strictly(self):
        from cover_fixture import png, ref
        data, record = self._build_fixture(route="controlled_3d", style="controlled_3d")
        png(self.root / "portrait-base.png", 12, 16, (10, 20, 30))
        png(self.root / "landscape-base.png", 16, 12, (20, 30, 40))
        pbase = ref(self.root, "portrait-base.png")
        lbase = ref(self.root, "landscape-base.png")
        record["baseline"]["image"] = pbase
        record["baseline"]["variant_images"] = {"cover_3_4": pbase, "cover_4_3": lbase}
        record["variants"]["cover_3_4"]["comparison"]["baseline_sha256"] = pbase["sha256"]
        record["variants"]["cover_4_3"]["comparison"]["baseline_sha256"] = lbase["sha256"]
        save_cover_fixture(data, self.root, record)
        self.assertEqual(self._run_guard(data), [])

        # Mismatched landscape comparison baseline hash still fails
        bad = copy.deepcopy(record)
        bad["variants"]["cover_4_3"]["comparison"]["baseline_sha256"] = pbase["sha256"]
        save_cover_fixture(data, self.root, bad)
        self.assertTrue(any("stale comparison bindings" in e for e in self._run_guard(data)))

    def test_cover_review_template_does_not_hardcode_2d_style(self):
        tpl = json.loads((ROOT / "assets" / "cover-review-template.json").read_text(encoding="utf-8"))
        self.assertEqual(tpl["status"], "pending")
        for key in ("cover_3_4", "cover_4_3"):
            variant = tpl["variants"][key]
            self.assertEqual(variant["style"], "")
            self.assertIn("controlled_3d", variant["style_note"])
            self.assertIn("detailed_2d_nature", variant["style_note"])


if __name__ == "__main__":
    unittest.main()
