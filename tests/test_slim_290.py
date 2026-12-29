#!/usr/bin/env python3
"""2.9.0 rule-slimming regression tests: slimmed positive paths + 4 hard baseline negative tests."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import check_episode
import label_permission_guard
import opening_hook
import presentation_checks
import render_gate
import stage_checks
import test_stage_checks


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, data: dict) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"file": path.name, "sha256": _sha256(path)}


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg and ffprobe")
class Slim290RegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_stage_checks.CanonicalStageTests.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.d = copy.deepcopy(self.base)

    # ------------------------------------------------------------------
    # Positive 1: Legacy cross-version exemption (skill_lock, host_reference)
    # + Negative: same-version tampering still hard-blocks
    # ------------------------------------------------------------------
    def test_legacy_skill_lock_exempt_while_same_version_tampering_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            ep_dir = Path(td)
            # Construct a self-consistent older (2.6.2) frozen lock
            old_files = {"SKILL.md": "a" * 64, "config/series-profile.json": "b" * 64}
            old_tree = render_gate.digest(old_files)
            lock_path = ep_dir / "legacy-lock.json"
            lock_doc = {
                "kind": "production_skill_lock",
                "schema_version": 1,
                "version": "2.6.2",
                "created_at": "2026-06-01T00:00:00Z",
                "skill_root": str(ROOT),
                "tree_sha256": old_tree,
                "files": old_files,
            }
            ref = _write_json(lock_path, lock_doc)
            data = {"execution": {"skill_lock": ref}}
            checks = stage_checks.Checks(data, ep_dir)
            got = render_gate.check_lock(checks)
            self.assertEqual(checks.errors, [])
            self.assertEqual(got["version"], "2.6.2")
            self.assertTrue(any("legacy" in w.lower() for w in checks.warnings), checks.warnings)

            # Negative: tampered tree_sha256 inside legacy lock STILL hard-blocks!
            tampered_legacy = copy.deepcopy(lock_doc)
            tampered_legacy["tree_sha256"] = "0" * 64
            ref_bad = _write_json(ep_dir / "bad-legacy-lock.json", tampered_legacy)
            checks_bad = stage_checks.Checks({"execution": {"skill_lock": ref_bad}}, ep_dir)
            render_gate.check_lock(checks_bad)
            self.assertTrue(checks_bad.errors)

            # Negative: same-version (current) lock with drifted file bytes STILL hard-blocks!
            cur = render_gate.skill_snapshot()
            same_ver_tampered = {
                "kind": "production_skill_lock",
                "schema_version": 1,
                "version": cur["version"],
                "created_at": "2026-06-01T00:00:00Z",
                "skill_root": str(ROOT),
                "tree_sha256": old_tree,
                "files": old_files,
            }
            ref_same = _write_json(ep_dir / "same-ver-tampered.json", same_ver_tampered)
            checks_same = stage_checks.Checks({"execution": {"skill_lock": ref_same}}, ep_dir)
            render_gate.check_lock(checks_same)
            self.assertTrue(any("differs from locked" in e for e in checks_same.errors), checks_same.errors)

    # ------------------------------------------------------------------
    # Positive 2: Pre-recording narration.delivery_plan.target is optional
    # + Negative: missing actual listening still blocks
    # ------------------------------------------------------------------
    def test_delivery_plan_target_optional_while_actual_listening_required(self):
        self.d["narration"]["delivery_plan"] = {"mode": "continuous_first"}
        test_stage_checks.refresh(self.d)
        for gate in ("G2", "G3", "G5"):
            with self.subTest(gate=gate):
                errs, warns = stage_checks.check_stage_with_warnings(self.d, self.root, gate)
                self.assertEqual(errs, [])
                self.assertTrue(any("delivery_plan.target omitted" in w for w in warns), warns)

        # Negative: removing actual listening still blocks G2 voice continuity!
        self.d["qa"]["audio"]["continuity"]["G2"]["actually_heard"] = False
        errs_neg = stage_checks.check_stage(self.d, self.root, "G2")
        self.assertTrue(any("actual complete audio inspection required" in e for e in errs_neg), errs_neg)

    # ------------------------------------------------------------------
    # Positive 3: Intentional silent visual tail (<= 5.0 s) allowed
    # + Negative: voice truncation (>0.05s) or >5s shortage or listening gap blocks
    # ------------------------------------------------------------------
    def test_silent_visual_tail_allowed_while_truncation_and_gaps_block(self):
        with tempfile.TemporaryDirectory() as td:
            ep = Path(td)
            # Generate 4.0s video with 2.0s audio + 2.0s silent visual tail (valid!)
            tail_mp4 = ep / "tail.mp4"
            short_wav = ep / "voice.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=2.0",
                 "-ar", "48000", "-ac", "1", str(short_wav)],
                check=True, capture_output=True,
            )
            subprocess.run(
                ["ffmpeg", "-y",
                 "-f", "lavfi", "-i", "color=c=0x223344:s=1920x1080:r=25:d=4.0",
                 "-i", str(short_wav),
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000",
                 str(tail_mp4)],
                check=True, capture_output=True,
            )
            # Helper _ranges_cover_audio: [0, 2.0] covers 2.0s audio inside 4.0s video
            self.assertTrue(presentation_checks._ranges_cover_audio([[0.0, 2.0]], 2.0, 4.0))
            # Negative: gap in listening range [0, 0.8] + [1.2, 2.0] is rejected!
            self.assertFalse(presentation_checks._ranges_cover_audio([[0.0, 0.8], [1.2, 2.0]], 2.0, 4.0))
            # Negative: truncated listening [0, 1.5] < 2.0s is rejected!
            self.assertFalse(presentation_checks._ranges_cover_audio([[0.0, 1.5]], 2.0, 4.0))

            # whole_shot_coverage: 4.0s shotbook vs 2.0s voice (2.0s silent visual tail) -> PASS + warning
            ep_data = {
                "shots": [{"id": "SH1", "shotbook": {"start": 0.0, "end": 4.0}}],
                "narration": {"status": "ready", "asset_id": "A_VOICE"},
                "assets": [{"id": "A_VOICE", "file": "voice.wav", "sha256": _sha256(short_wav)}],
            }
            checks_ok = stage_checks.Checks(ep_data, ep)
            checks_ok.whole_shot_coverage(2.0)
            self.assertEqual(checks_ok.errors, [])
            self.assertTrue(any("silent visual tail" in w for w in checks_ok.warnings), checks_ok.warnings)

            # Negative: shotbook ends BEFORE voice finishes (1.5s < 2.0s) -> BLOCKED (speech truncated!)
            ep_trunc = copy.deepcopy(ep_data)
            ep_trunc["shots"][0]["shotbook"]["end"] = 1.5
            checks_trunc = stage_checks.Checks(ep_trunc, ep)
            checks_trunc.whole_shot_coverage(2.0)
            self.assertTrue(checks_trunc.errors)

            # Negative: abnormal > 5.05s silent tail (8.0s vs 2.0s) -> BLOCKED!
            ep_excess = copy.deepcopy(ep_data)
            ep_excess["shots"][0]["shotbook"]["end"] = 8.0
            checks_excess = stage_checks.Checks(ep_excess, ep)
            checks_excess.whole_shot_coverage(2.0)
            self.assertTrue(checks_excess.errors)

    # ------------------------------------------------------------------
    # Positive 4: Null-value opening_hook fields never emit false "would not stop"
    # + Negative: explicit would_stop=False still blocks
    # ------------------------------------------------------------------
    def test_null_opening_hook_no_false_negative_while_explicit_false_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            ep = Path(td)
            vid = ep / "sample.mp4"
            vid.write_bytes(b"fake-sample-bytes")
            rep_path = ep / "hook-pending.json"
            pending_rep = {
                "schema_version": 1,
                "status": "pending",
                "media_sha256": _sha256(vid),
                "flags": [],
                "cold_test": {
                    "reviewer": None,
                    "would_stop": None,
                    "part_in_whole_clear": None,
                    "matches_selected_visual": None,
                    "distinct_candidate_events": None,
                },
            }
            rep_ref = _write_json(rep_path, pending_rep)
            entry = {"status": "pending", "evidence": rep_ref}
            data = {
                "topic_alignment": {"opening": {"hook": {"host_relation": "part_of_host"}}},
                "qa": {"opening_hook": {"sample": entry}},
            }
            policy = json.loads((ROOT / "config/production-policy.json").read_text(encoding="utf-8"))
            checks = stage_checks.Checks(data, ep)
            opening_hook.validate_opening_hook(checks, policy, "G3")
            self.assertFalse(any("would not stop" in e for e in checks.errors), checks.errors)
            self.assertTrue(any("actual measured and cold-tested pass required" in e for e in checks.errors), checks.errors)

            # Even if entry.status="pass", null would_stop reports pending/unreviewed — NEVER "would not stop"
            data_null = copy.deepcopy(data)
            data_null["qa"]["opening_hook"]["sample"]["status"] = "pass"
            checks_null = stage_checks.Checks(data_null, ep)
            opening_hook.validate_opening_hook(checks_null, policy, "G3")
            self.assertFalse(any("would not stop" in e for e in checks_null.errors), checks_null.errors)
            self.assertTrue(any("pending/unreviewed" in e for e in checks_null.errors), checks_null.errors)

            # Negative: explicit would_stop=False on a completed report STILL reports "would not stop"
            neg_rep = copy.deepcopy(pending_rep)
            neg_rep["status"] = "pass"
            neg_rep["cold_test"].update({
                "status": "pass",
                "context": "cold_view",
                "method": "continuous_playback",
                "actually_watched": True,
                "actually_heard": True,
                "reviewer": "independent-r1",
                "watched_without_script_or_title": True,
                "sound_heard": True,
                "first_two_seconds_normal_speed": True,
                "actual_media_viewed": True,
                "muted_at_1s": "door panel moves",
                "muted_at_2s": "latch clicks mid-swing",
                "sound_at_2s": "question asked clearly",
                "object_named": "door latch",
                "tension_or_question": "why does it stop mid-swing",
                "host_system_seen": "car door hinge bay",
                "would_stop": False,
                "part_in_whole_clear": True,
                "matches_selected_visual": True,
                "distinct_candidate_events": True,
                "note": "Opening shot felt too slow to hook.",
            })
            neg_ref = _write_json(ep / "hook-fail.json", neg_rep)
            data_neg = copy.deepcopy(data)
            data_neg["qa"]["opening_hook"]["sample"] = {"status": "pass", "evidence": neg_ref}
            checks_neg = stage_checks.Checks(data_neg, ep)
            opening_hook.validate_opening_hook(checks_neg, policy, "G3")
            self.assertTrue(any("would not stop" in e for e in checks_neg.errors), checks_neg.errors)

    # ------------------------------------------------------------------
    # Positive 5: Optional paper tables (expression_plan, subject_motion,
    # presentation_text, finesse) + ASS tag strip + float tolerance + pass/passed
    # + Negative: forbidden excuses & unauthorized overlays still block!
    # ------------------------------------------------------------------
    def test_optional_paper_tables_ass_strip_float_tol_and_container_pass(self):
        # ASS override tags stripped cleanly in .srt
        raw_srt = "1\n00:00:00,000 --> 00:00:02,000\n{\\an3}{\\pos(100,200)}为什么梯级到顶端会自动变平？\n"
        self.assertEqual(presentation_checks.caption_body(raw_srt, ".srt"), "为什么梯级到顶端会自动变平？")

        # Optional expression_plan (G2), subject_motion (G2/G3/G5), presentation_text, finesse
        self.d["qa"].pop("expression_plan", None)
        self.d["qa"]["shotbook"].pop("subject_motion", None)
        self.d["qa"]["visual_frames"]["animation"].pop("subject_motion", None)
        self.d["qa"]["visual_frames"].pop("subject_motion", None)
        self.d["qa"]["visual_frames"].pop("finesse", None)
        self.d["qa"].pop("presentation_text", None)
        self.d.pop("presentation_text", None)
        # Accept "pass" alongside "passed" on qa.gates.* and stale outer container "pending" when viewing passes
        self.d["qa"]["gates"]["G2"]["status"] = "pass"
        self.d["qa"]["shotbook"]["status"] = "pending"
        test_stage_checks.refresh(self.d)
        for gate in ("G2", "G3", "G5"):
            with self.subTest(gate=gate):
                errs = stage_checks.check_stage(self.d, self.root, gate)
                self.assertEqual(errs, [])

        # Float tolerance in label_permission_guard (<= 0.01s): 14-digit vs 6-digit float matches
        ov_data = copy.deepcopy(self.base)
        ov_ref = ov_data["qa"]["presentation_text"]["G2"]["overlay_evidence"]
        ov_path = self.root / ov_ref["file"]
        ov_orig = ov_path.read_bytes()
        try:
            ov_obj = json.loads(ov_orig.decode("utf-8"))
            ov_obj["time_range"] = [0.0, round(float(ov_obj["time_range"][1]), 6) + 0.004]
            ov_bytes = json.dumps(ov_obj, ensure_ascii=False, indent=2).encode("utf-8")
            ov_path.write_bytes(ov_bytes)
            ov_ref["sha256"] = hashlib.sha256(ov_bytes).hexdigest()
            self.assertEqual(stage_checks.check_stage(ov_data, self.root, "G2"), [])
        finally:
            ov_path.write_bytes(ov_orig)

        # Negative: production disclaimer in public title still strictly blocked!
        bad_copy = copy.deepcopy(self.d)
        bad_copy["title"] = "这是原理示意，并非实际构造"
        checks_excuse = stage_checks.Checks(bad_copy, self.root)
        presentation_checks.validate_text_plan(checks_excuse)
        self.assertTrue(any("planned copy" in e for e in checks_excuse.errors), checks_excuse.errors)

    # ------------------------------------------------------------------
    # Negative: Four Hard Baselines remain strictly enforced!
    # ------------------------------------------------------------------
    def test_four_hard_baselines_strictly_enforced(self):
        # Baseline 1 & 2: Identical reviewer across G5 explanation & expression blocked
        bad_same = copy.deepcopy(self.base)
        bad_same["qa"]["expression_review"]["reviewer"] = bad_same["qa"]["explanation_review"]["reviewer"]
        errs1 = stage_checks.check_stage(bad_same, self.root, "G5")
        self.assertTrue(any("must not reuse the same reviewer" in e for e in errs1), errs1)

        # Baseline 1: Tampered media SHA-256 blocked
        bad_hash = copy.deepcopy(self.base)
        bad_hash["qa"]["reviewed_sha256"]["video"] = "f" * 64
        errs2 = stage_checks.check_stage(bad_hash, self.root, "G5")
        self.assertTrue(errs2)

        # Baseline 3: Missing all listening environments blocked
        bad_audio = copy.deepcopy(self.base)
        bad_audio["qa"]["audio"]["environments"] = []
        bad_audio["qa"]["audio"]["listening"] = {}
        errs3 = stage_checks.check_stage(bad_audio, self.root, "G5")
        self.assertTrue(any("at least one actual listening environment required" in e for e in errs3), errs3)

        # Baseline 4: Uncleared asset rights blocked at G3
        bad_rights = copy.deepcopy(self.base)
        bad_rights["assets"][0]["rights"]["status"] = "pending"
        errs4 = stage_checks.check_stage(bad_rights, self.root, "G3")
        self.assertTrue(any("rights not cleared" in e for e in errs4), errs4)

        # Baseline 1/2/4: Unreviewed G2 gate ("not_reviewed") blocked
        bad_gate = copy.deepcopy(self.base)
        bad_gate["qa"]["gates"]["G2"]["status"] = "not_reviewed"
        errs5 = stage_checks.check_stage(bad_gate, self.root, "G2")
        self.assertTrue(any("G2 not passed" in e for e in errs5), errs5)


if __name__ == "__main__":
    unittest.main()
