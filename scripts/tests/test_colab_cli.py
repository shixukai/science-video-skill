#!/usr/bin/env python3
"""Offline core behavioral unit tests for scripts/colab_cli.py (no live Colab allocation)."""
from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS_DIR))

import colab_cli  # noqa: E402


class _FakeProc:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = ""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _clean_stats() -> dict:
    return {
        "frame": 1,
        "mesh_object_count": 2,
        "evaluated_polygon_count": 48000,
        "evaluated_triangle_count": 96000,
        "meshes": [
            {
                "name": "CNC_Housing_Main",
                "polygon_count": 32000,
                "triangle_count": 64000,
                "smooth_face_ratio": 0.92,
                "modifiers": ["BEVEL", "WEIGHTED_NORMAL"],
                "has_bevel": True,
                "has_subsurf": False,
                "has_weighted_normal": True,
                "has_solidify": False,
                "has_node_material": True,
            },
            {
                "name": "Graphite_Workbench_Floor",
                "polygon_count": 16000,
                "triangle_count": 32000,
                "smooth_face_ratio": 0.85,
                "modifiers": ["BEVEL", "EDGE_SPLIT"],
                "has_bevel": True,
                "has_subsurf": False,
                "has_weighted_normal": True,
                "has_solidify": False,
                "has_node_material": True,
            },
        ],
        "non_uniform_scale_objects": [],
        "unapplied_uniform_scale_objects": [],
        "viewport_only_material_objects": [],
        "has_active_rigidbody_world": False,
        "unpacked_external_images": [],
        "missing_libraries": [],
    }


class ColabCliTests(unittest.TestCase):
    def test_industrial_host_screen(self):
        stats = _clean_stats()
        mesh = stats["meshes"][0]
        code = "procedural_toy_vehicle_or_host"
        for name in ("Pearl.evsedan.tub", "CarConcept.glb"):
            mesh["name"] = name
            result = colab_cli.evaluate_industrial_audit(stats)
            self.assertIn(code, [v["code"] for v in result["warnings"]])
            self.assertFalse(result["strict_passed"])
        mesh.update(name="Blue.car.body", base_triangles=1999, triangle_count=500000)
        stats["host_curves"] = [dict(name="Blue.car.window.frame." + s, curve=True)
                                for s in ("left", "right")]
        result = colab_cli.evaluate_industrial_audit(stats, strict_heuristics=True)
        self.assertIn(code, [v["code"] for v in result["blocking_issues"]])
        for count, suffix in ((2000, ""), (100, ".seal")):
            mesh["base_triangles"] = count
            for curve in stats["host_curves"]:
                curve["name"] += suffix
            self.assertTrue(colab_cli.evaluate_industrial_audit(stats)["strict_passed"])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_gpu_validation_and_cycles_backend_auto_selection(self):
        self.assertEqual(colab_cli.normalize_gpu("a100"), "A100")
        self.assertEqual(colab_cli.normalize_gpu("G4"), "G4")
        with self.assertRaises(ValueError):
            colab_cli.normalize_gpu("RTX4090")

        self.assertEqual(colab_cli.choose_cycles_backend("A100", "auto"), "CUDA")
        self.assertEqual(colab_cli.choose_cycles_backend("H100", "auto"), "CUDA")
        self.assertEqual(colab_cli.choose_cycles_backend("T4", "auto"), "CUDA")
        self.assertEqual(colab_cli.choose_cycles_backend("G4", "auto"), "OPTIX")
        self.assertEqual(colab_cli.choose_cycles_backend("L4", "auto"), "OPTIX")
        self.assertEqual(colab_cli.choose_cycles_backend("A100", "OPTIX"), "OPTIX")

    def test_transfer_spec_parsing_and_wsl_path_conversion(self):
        loc, rem = colab_cli.parse_transfer_spec(r"D:\work\shot.blend:/content/shot.blend", direction="upload")
        self.assertEqual((loc, rem), (r"D:\work\shot.blend", "/content/shot.blend"))

        rem2, loc2 = colab_cli.parse_transfer_spec(r"/content/out.mp4:D:\renders\out.mp4", direction="download")
        self.assertEqual((rem2, loc2), ("/content/out.mp4", r"D:\renders\out.mp4"))

        with mock.patch.object(colab_cli, "os") as host:
            host.name = "posix"
            with mock.patch.object(colab_cli.Path, "resolve", side_effect=AssertionError("foreign drive hit local filesystem")):
                self.assertEqual(colab_cli.windows_to_wsl_path(r"C:\SvColabUnitTest\clip.mp4"), "/mnt/c/SvColabUnitTest/clip.mp4")
                self.assertEqual(colab_cli.windows_to_wsl_path("d:/assets/sub/../test scene.blend"), "/mnt/d/assets/test scene.blend")

    def test_secret_redaction_strips_bearer_and_oauth_tokens(self):
        raw = "Authorization: Bearer super_secret_tok123 ya29.a0AfB_secret_token_99999999 ?access_token=abc123&x=1"
        cleaned = colab_cli.redact_secrets(raw)
        self.assertNotIn("super_secret_tok123", cleaned)
        self.assertNotIn("ya29.a0AfB_secret_token_99999999", cleaned)
        self.assertNotIn("abc123", cleaned)
        self.assertIn("[REDACTED]", cleaned)

    def test_ephemeral_run_guarantees_stop_on_exec_failure_and_redacts_env(self):
        script = self.tmp / "job.py"
        script.write_text("print('hi')\n", encoding="utf-8")
        asset = self.tmp / "frame.png"
        asset.write_bytes(b"png-bytes-1234")
        receipt_path = self.tmp / "receipt-fail.json"
        calls = []

        def fake_run(cmd, **_kwargs):
            calls.append(cmd)
            if "exec" in cmd:
                return _FakeProc(1, stderr="RuntimeError: Bearer secret_token_xyz failed\n")
            return _FakeProc(0, stdout="ok\n")

        with (
            mock.patch.object(colab_cli, "resolve_transport", return_value={
                "available": True, "transport": "native", "prefix": ["colab"], "host_os": "Linux", "wsl_distro": None,
            }),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            args = colab_cli.build_parser().parse_args([
                "--auth", "adc", "run-ephemeral", "-s", "ep-fail-01", "--gpu", "A100",
                "--script", str(script), "--upload", f"{asset}:/content/frame.png",
                "--env", "API_SECRET=never_write_this_value", "--receipt", str(receipt_path),
            ])
            from tests_story_fixture import fixture
            args.story_script = fixture(script.parent / "story.txt")
            rc = colab_cli.cmd_run_ephemeral(args, runner=fake_run)

        self.assertEqual(rc, 1)
        self.assertEqual(calls[-1], ["colab", "--auth=adc", "stop", "-s", "ep-fail-01"])
        rec = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(rec["status"], "exec_failed")
        self.assertTrue(rec["teardown_ok"])
        text = receipt_path.read_text(encoding="utf-8")
        self.assertNotIn("never_write_this_value", text)
        self.assertNotIn("secret_token_xyz", text)

    def test_blender_render_rejects_non_hd_and_supports_dry_run(self):
        blend = self.tmp / "scene.blend"
        blend.write_bytes(b"BLENDER_FAKE_PACKED")
        out_mp4 = self.tmp / "render.mp4"
        receipt = self.tmp / "blender-dry.json"

        err_buf = io.StringIO()
        with mock.patch("sys.stderr", err_buf):
            rc_low = colab_cli.main([
                "blender-render", "-s", "bl-test", "--blend", str(blend),
                "--frame-start", "1", "--frame-end", "30", "--width", "960", "--height", "540",
                "--output", str(out_mp4), "--dry-run",
            ])
        self.assertEqual(rc_low, 2)
        self.assertIn("short edge < 1080", err_buf.getvalue())

        with (
            mock.patch.object(colab_cli, "resolve_transport", return_value={
                "available": False, "transport": "unavailable", "prefix": [], "host_os": "Windows", "reason": "not installed",
            }),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            rc_ok = colab_cli.main([
                "--auth", "adc", "blender-render", "-s", "bl-a100-01", "--gpu", "A100",
                "--blend", str(blend), "--frame-start", "1", "--frame-end", "60",
                "--output", str(out_mp4), "--dry-run", "--receipt", str(receipt),
            ])
        self.assertEqual(rc_ok, 0)
        rec = json.loads(receipt.read_text(encoding="utf-8"))
        self.assertTrue(rec["dry_run"])
        self.assertEqual(rec["blender_render"]["selected_backend"], "CUDA")
        self.assertEqual(rec["blender_render"]["driver_version"], "cycles-sequence-2.7")
        self.assertEqual(rec["blender_render"]["crf"], 14)
        self.assertIs(rec["blender_render"]["strict_heuristics"], False)

    def test_blender_render_happy_path_downloads_mp4_and_stops_vm(self):
        blend = self.tmp / "scene.blend"
        blend.write_bytes(b"BLENDER_PACKED_BYTES")
        out_mp4 = self.tmp / "out" / "shot.mp4"
        receipt = self.tmp / "blender-ok.json"
        calls = []

        def fake_run(cmd, **_kwargs):
            calls.append(cmd)
            if "download" in cmd:
                remote, local = cmd[-2], Path(cmd[-1])
                local.parent.mkdir(parents=True, exist_ok=True)
                if remote.endswith(".mp4"):
                    local.write_bytes(b"FAKE_MP4_DATA")
                elif remote.endswith("_meta.json"):
                    local.write_text(json.dumps({"gpu": "NVIDIA A100-SXM4-80GB", "total_frames": 30}), encoding="utf-8")
            return _FakeProc(0, stdout="ok\n")

        with (
            mock.patch.object(colab_cli, "resolve_transport", return_value={
                "available": True, "transport": "native", "prefix": ["colab"], "host_os": "Linux", "wsl_distro": None,
            }),
            mock.patch("sys.stdout", io.StringIO()),
        ):
            args = colab_cli.build_parser().parse_args([
                "blender-render", "-s", "ep02-sh3", "--gpu", "G4", "--blend", str(blend),
                "--frame-start", "1", "--frame-end", "30", "--output", str(out_mp4), "--receipt", str(receipt),
            ])
            args.visual_review = str(blend)
            from tests_story_fixture import fixture
            args.story_script = fixture(blend.parent / "story.txt")
            with mock.patch.object(colab_cli.visual_gate, "review") as gate:
                rc = colab_cli.cmd_blender_render(args, runner=fake_run)
                gate.assert_called_once_with(blend.resolve(), blend.resolve())

        self.assertEqual(rc, 0)
        self.assertTrue(out_mp4.is_file())
        self.assertEqual(calls[-1], ["colab", "stop", "-s", "ep02-sh3"])

    def test_evaluate_industrial_audit_hard_faults_block_while_heuristics_warn_by_default(self):
        # Clean scene passes both default and strict
        clean = colab_cli.evaluate_industrial_audit(_clean_stats(), shards=2)
        self.assertTrue(clean["passed"])
        self.assertTrue(clean["strict_passed"])
        self.assertEqual(clean["blocking_issues"], [])
        self.assertEqual(clean["warnings"], [])

        # All 5 physical hard faults ALWAYS block
        hard_fault_stats = {
            "frame": 1,
            "mesh_object_count": 0,
            "evaluated_polygon_count": 0,
            "evaluated_triangle_count": 0,
            "meshes": [],
            "viewport_only_material_objects": ["MeshA"],
            "has_active_rigidbody_world": True,
            "unpacked_external_images": ["tex.png"],
            "missing_libraries": ["//missing.blend"],
        }
        hard = colab_cli.evaluate_industrial_audit(hard_fault_stats, shards=2)
        self.assertFalse(hard["passed"])
        self.assertEqual(
            {item["code"] for item in hard["blocking_issues"]},
            {
                "no_visible_meshes",
                "unbaked_rigidbody_world",
                "unpacked_external_images",
                "missing_linked_libraries",
                "viewport_only_materials",
            },
        )

        # All 16 modeling/scene/camera heuristics warn/advise without blocking by default
        heuristic_stats = {
            "frame": 0,
            "mesh_object_count": 2,
            "evaluated_polygon_count": 48,
            "evaluated_triangle_count": 96,
            "meshes": [
                {
                    "name": "LowPoly_Flat",
                    "polygon_count": 32,
                    "triangle_count": 64,
                    "smooth_face_ratio": 0.0,
                    "modifiers": [],
                    "has_bevel": False,
                    "has_subsurf": False,
                    "has_weighted_normal": False,
                    "has_solidify": False,
                    "has_node_material": True,
                },
                {
                    "name": "Beveled_NoWN",
                    "polygon_count": 16,
                    "triangle_count": 32,
                    "smooth_face_ratio": 1.0,
                    "modifiers": ["BEVEL"],
                    "has_bevel": True,
                    "has_subsurf": False,
                    "has_weighted_normal": False,
                    "has_solidify": False,
                    "has_node_material": True,
                },
            ],
            "non_uniform_scale_objects": [{"name": "LowPoly_Flat", "scale": [1, 1, 2]}],
            "unapplied_uniform_scale_objects": [{"name": "Beveled_NoWN", "scale": [2, 2, 2]}],
            "viewport_only_material_objects": [],
            "has_active_rigidbody_world": False,
            "unpacked_external_images": [],
            "missing_libraries": [],
            "fake_backdrop_objects": [{"name": "Stage_MacroBackdrop"}],
            "body_scene_persistence": {"environment_vanished": True, "sampled_frames": []},
            "primitive_box_hero_objects": [{"name": "BoxHero"}],
            "solid_field_noodle_objects": [{"name": "SoundWave_Noodle"}],
            "toy_mannequin_objects": [{"name": "Mannequin_EggHead"}],
            "camera_staging": {
                "fps": 30.0, "frame_start": 0, "frame_end": 1200, "duration_s": 40.0,
                "hard_cut_count": 1, "longest_unbroken_shot_s": 30.0,
                "unresolved_scale_count": 1, "max_lens_mm": 105.0, "max_lens_frame": 300,
                "shot_count": 8, "static_shot_count": 6, "static_shot_ratio": 0.75,
                "moving_shot_count": 2, "median_moving_cam_speed_cv": 0.02, "cam_eased_kf_count": 0,
            },
        }
        advisory = colab_cli.evaluate_industrial_audit(heuristic_stats, shards=2)
        self.assertTrue(advisory["passed"])
        self.assertFalse(advisory["strict_passed"])
        self.assertEqual(advisory["blocking_issues"], [])
        expected_heuristics = {
            "non_uniform_scale",
            "unapplied_uniform_scale",
            "fake_backdrop_plane_detected",
            "environment_vanished_mid_episode",
            "primitive_box_hero_detected",
            "solid_field_noodle_detected",
            "toy_mannequin_standin_detected",
            "low_poly_scene",
            "flat_shaded_curved_meshes",
            "unbeveled_low_detail_meshes",
            "beveled_without_weighted_normal",
            "mostly_static_camera_staging",
            "mechanical_linear_camera_motion",
        }
        self.assertEqual({w["code"] for w in advisory["warnings"]}, expected_heuristics)
        self.assertEqual(
            {c["code"] for c in advisory["review_cues"]},
            {"hollow_single_stage_glide", "unresolved_camera_scale", "macro_framing"},
        )

        # Explicit strict_heuristics=True promotes heuristics back into blocking_issues
        strict = colab_cli.evaluate_industrial_audit(heuristic_stats, shards=2, strict_heuristics=True)
        self.assertFalse(strict["passed"])
        self.assertFalse(strict["strict_passed"])
        self.assertEqual({b["code"] for b in strict["blocking_issues"]}, expected_heuristics)
        self.assertEqual(strict["warnings"], [])

    def test_audit_blend_cli_default_vs_strict_heuristics_flag(self):
        blend = self.tmp / "hero.blend"
        blend.write_bytes(b"BLENDER_FAKE")
        fake_blender = self.tmp / "blender.exe"
        fake_blender.write_bytes(b"FAKE_BIN")
        report_default = self.tmp / "audit-default.json"
        report_strict_h = self.tmp / "audit-strict-h.json"

        heur_stats = {
            **_clean_stats(),
            "non_uniform_scale_objects": [{"name": "CNC_Housing_Main", "scale": [1, 1, 2]}],
            "fake_backdrop_objects": [{"name": "Stage_MacroBackdrop"}],
        }

        def fake_blender_run(cmd, **_kwargs):
            out_idx = cmd.index("--out-json") + 1
            Path(cmd[out_idx]).write_text(json.dumps(heur_stats), encoding="utf-8")
            return _FakeProc(0, stdout="INDUSTRIAL_AUDIT_STATS=" + json.dumps(heur_stats) + "\n")

        # Default mode passes (exit 0) with heuristics reported as warnings
        with mock.patch("sys.stdout", io.StringIO()):
            args1 = colab_cli.build_parser().parse_args([
                "audit-blend", "--blend", str(blend), "--blender", str(fake_blender),
                "--report", str(report_default),
            ])
            rc1 = colab_cli.cmd_audit_blend(args1, runner=fake_blender_run)
        self.assertEqual(rc1, 0)
        rec1 = json.loads(report_default.read_text(encoding="utf-8"))
        self.assertTrue(rec1["passed"])
        self.assertEqual(rec1["blocking_issues"], [])
        self.assertEqual({w["code"] for w in rec1["warnings"]}, {"non_uniform_scale", "fake_backdrop_plane_detected"})

        # Explicit --strict-heuristics re-enables blocking (exit 1)
        with mock.patch("sys.stdout", io.StringIO()):
            args2 = colab_cli.build_parser().parse_args([
                "audit-blend", "--blend", str(blend), "--blender", str(fake_blender),
                "--strict-heuristics", "--report", str(report_strict_h),
            ])
            rc2 = colab_cli.cmd_audit_blend(args2, runner=fake_blender_run)
        self.assertEqual(rc2, 1)
        rec2 = json.loads(report_strict_h.read_text(encoding="utf-8"))
        self.assertFalse(rec2["passed"])
        self.assertTrue(rec2["strict_heuristics"])
        self.assertEqual({b["code"] for b in rec2["blocking_issues"]}, {"non_uniform_scale", "fake_backdrop_plane_detected"})

    def test_remote_blender_driver_compiles_with_oidn_and_audit_bundle(self):
        driver_src = colab_cli._build_remote_blender_driver(
            remote_blend="/content/hero.blend", remote_mp4="/content/out.mp4", remote_meta="/content/meta.json",
            frame_start=1, frame_end=120, samples=96, width=1920, height=1080, fps=30, crf=14, shards=2,
            backend="CUDA", blender_url=colab_cli.DEFAULT_BLENDER_LINUX_URL,
            adaptive_threshold=0.012, modeling_profile="high_poly_industrial",
            min_scene_triangles=40000, strict_modeling_audit=True,
        )
        compile(driver_src, "<remote_blender_driver>", "exec")
        compile(colab_cli._INDUSTRIAL_AUDIT_BLENDER_CODE, "<industrial_audit_blender>", "exec")
        self.assertIn("RGB_ALBEDO_NORMAL", driver_src)
        bundle = driver_src.split("# Bundle the same pure screening functions", 1)[1]
        scope = {}
        exec(bundle[bundle.index("from typing import Any"):bundle.index("t0 = time.monotonic()")], scope)
        stats = dict(_clean_stats(), fake_backdrop_objects=[{"name": "card"}])
        self.assertEqual(
            scope["_eval_remote_audit"](stats, "high_poly_industrial", 40000, 2),
            colab_cli.evaluate_industrial_audit(stats, modeling_profile="high_poly_industrial", min_scene_triangles=40000, shards=2),
        )
        self.assertFalse(scope["_eval_remote_audit"](stats, "high_poly_industrial", 40000, 2, True)["passed"])

    def test_adaptive_min_samples_explicit_lock_and_validation(self):
        # 1. Explicit adaptive_min_samples compiles into driver and locks scene.cycles.adaptive_min_samples
        driver_src = colab_cli._build_remote_blender_driver(
            remote_blend="/content/hero.blend", remote_mp4="/content/out.mp4", remote_meta="/content/meta.json",
            frame_start=1, frame_end=10, samples=64, width=1920, height=1080, fps=30, crf=15, shards=2,
            backend="CUDA", blender_url=colab_cli.DEFAULT_BLENDER_LINUX_URL,
            adaptive_threshold=0.015, adaptive_min_samples=32,
            modeling_profile="high_poly_industrial", min_scene_triangles=50000, strict_modeling_audit=True,
        )
        compile(driver_src, "<remote_blender_driver_min_samples>", "exec")
        self.assertIn('adaptive_min_samples\\": 32', driver_src)
        self.assertIn("adaptive_min_samples", driver_src)
        self.assertIn("scene.cycles.adaptive_min_samples =", driver_src)

        # 2. Both blender-stills and blender-render parsers accept --adaptive-min-samples
        parser = colab_cli.build_parser()
        a_render = parser.parse_args([
            "blender-render", "-s", "s1", "--blend", "x.blend", "--frame-start", "1", "--frame-end", "10",
            "--samples", "64", "--adaptive-min-samples", "24", "--output", "out.mp4",
        ])
        self.assertEqual(a_render.adaptive_min_samples, 24)
        a_stills = parser.parse_args([
            "blender-stills", "-s", "s1", "--blend", "x.blend", "--frames", "0", "--samples", "64",
            "--adaptive-min-samples", "32", "--out-dir", "stills",
        ])
        self.assertEqual(a_stills.adaptive_min_samples, 32)

        # 3. Stills driver also compiles and locks adaptive_min_samples
        stills_src = colab_cli._build_remote_blender_stills_driver(
            remote_blend="/content/hero.blend", remote_tar="/content/stills.tar", remote_meta="/content/meta.json",
            frame_items=[("host_f0000", 0)], samples=64, width=1920, height=1080, shards=1, backend="CUDA",
            blender_url=colab_cli.DEFAULT_BLENDER_LINUX_URL, adaptive_threshold=0.015,
            adaptive_min_samples=32,
        )
        compile(stills_src, "<remote_stills_driver_min_samples>", "exec")
        self.assertIn('adaptive_min_samples\\": 32', stills_src)
        self.assertIn("scene.cycles.adaptive_min_samples =", stills_src)

        # 4. Out-of-range adaptive_min_samples (<0 or >samples) rejected on dry-run before execution
        blend = self.tmp / "hero_ms.blend"
        blend.write_bytes(b"BLENDER_FAKE")
        for bad in ("-1", "128"):
            with self.subTest(bad=bad):
                args_bad = parser.parse_args([
                    "blender-render", "-s", "s1", "--blend", str(blend), "--frame-start", "1", "--frame-end", "5",
                    "--samples", "64", "--adaptive-min-samples", bad, "--output", str(self.tmp / "o.mp4"), "--dry-run",
                ])
                with mock.patch("sys.stderr", io.StringIO()):
                    rc = colab_cli.cmd_blender_render(args_bad)
                self.assertNotEqual(rc, 0)

    def test_camera_fcurve_guard_blocks_overshoot_and_hf_jitter_and_flags_cut_shutter(self):
        # Positive: clean camera_fcurve_guard passes both default and strict with 0 warnings/errors.
        clean = dict(
            _clean_stats(),
            camera_fcurve_guard={
                "checked_channel_count": 9,
                "hard_cut_frames": [249, 537],
                "use_motion_blur": True,
                "motion_blur_position": "CENTER",
                "shutter_animated": True,
                "bezier_overshoots": [],
                "hf_jitter_bursts": [],
                "hard_cut_nonzero_shutter": [],
            },
        )
        res_clean = colab_cli.evaluate_industrial_audit(clean, shards=2)
        self.assertTrue(res_clean["passed"])
        self.assertTrue(res_clean["strict_passed"])
        self.assertEqual(res_clean["blocking_issues"], [])
        self.assertEqual(res_clean["warnings"], [])
        self.assertEqual(res_clean["summary"]["camera_fcurve_guard"]["bezier_overshoot_count"], 0)

        # Negative 1: sub-interval Bezier overshoot ALWAYS blocks (even in default non-strict mode).
        ov_stats = dict(
            _clean_stats(),
            camera_fcurve_guard={
                "checked_channel_count": 9,
                "hard_cut_frames": [249],
                "use_motion_blur": False,
                "motion_blur_position": "CENTER",
                "shutter_animated": False,
                "bezier_overshoots": [{
                    "channel": "Camera/location[2]",
                    "owner": "Camera",
                    "data_path": "location",
                    "array_index": 2,
                    "interval_count": 24,
                    "worst_interval": [219, 222],
                    "worst_frame": 220,
                    "max_overshoot": 8.9079,
                    "tolerance": 0.5,
                    "unit": "mm",
                }],
                "hf_jitter_bursts": [],
                "hard_cut_nonzero_shutter": [],
            },
        )
        res_ov = colab_cli.evaluate_industrial_audit(ov_stats, shards=2)
        self.assertFalse(res_ov["passed"])
        self.assertFalse(res_ov["strict_passed"])
        self.assertEqual({b["code"] for b in res_ov["blocking_issues"]}, {"fcurve_bezier_overshoot"})
        self.assertIn("Camera/location[2]", res_ov["blocking_issues"][0]["message"])
        self.assertIn("220", res_ov["blocking_issues"][0]["message"])

        # Negative 2: sustained HF jitter / aperture breathing ALWAYS blocks (even in default mode).
        hf_stats = dict(
            _clean_stats(),
            camera_fcurve_guard={
                "checked_channel_count": 9,
                "hard_cut_frames": [249],
                "use_motion_blur": False,
                "motion_blur_position": "CENTER",
                "shutter_animated": False,
                "bezier_overshoots": [],
                "hf_jitter_bursts": [{
                    "channel": "Parking bay/dof.aperture_fstop[0]",
                    "owner": "Parking bay",
                    "data_path": "dof.aperture_fstop",
                    "array_index": 0,
                    "start_frame": 302,
                    "end_frame": 407,
                    "round_trips": 35,
                    "legs": 70,
                    "max_amplitude": 26.6667,
                    "threshold": 2.0,
                    "unit": "f-stop",
                }],
                "hard_cut_nonzero_shutter": [],
            },
        )
        res_hf = colab_cli.evaluate_industrial_audit(hf_stats, shards=2)
        self.assertFalse(res_hf["passed"])
        self.assertFalse(res_hf["strict_passed"])
        self.assertEqual({b["code"] for b in res_hf["blocking_issues"]}, {"camera_or_aperture_hf_jitter"})
        self.assertIn("dof.aperture_fstop", res_hf["blocking_issues"][0]["message"])

        # Negative 3: non-zero shutter at hard cut warns by default and blocks under strict_heuristics=True.
        sh_stats = dict(
            _clean_stats(),
            camera_fcurve_guard={
                "checked_channel_count": 9,
                "hard_cut_frames": [249, 537],
                "use_motion_blur": True,
                "motion_blur_position": "CENTER",
                "shutter_animated": True,
                "bezier_overshoots": [],
                "hf_jitter_bursts": [],
                "hard_cut_nonzero_shutter": [
                    {"cut_frame": 249, "prev_frame": 248, "shutter_prev": 0.065, "shutter_cut": 0.065, "motion_blur_position": "CENTER"},
                ],
            },
        )
        res_sh_warn = colab_cli.evaluate_industrial_audit(sh_stats, shards=2)
        self.assertTrue(res_sh_warn["passed"])
        self.assertFalse(res_sh_warn["strict_passed"])
        self.assertEqual({w["code"] for w in res_sh_warn["warnings"]}, {"hard_cut_nonzero_motion_blur_shutter"})
        res_sh_strict = colab_cli.evaluate_industrial_audit(sh_stats, shards=2, strict_heuristics=True)
        self.assertFalse(res_sh_strict["passed"])
        self.assertEqual({b["code"] for b in res_sh_strict["blocking_issues"]}, {"hard_cut_nonzero_motion_blur_shutter"})


if __name__ == "__main__":
    unittest.main()
