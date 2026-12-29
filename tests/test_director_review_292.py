#!/usr/bin/env python3
"""2.9.2 Director Review System (导演看片制) regression tests covering all 4 reforms."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import colab_cli
import review_delta
import review_impact
import sync_video_agents


class DirectorReview292Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = json.loads((ROOT / "config/series-profile.json").read_text(encoding="utf-8"))
        cls.policy = json.loads((ROOT / "config/production-policy.json").read_text(encoding="utf-8"))
        cls.skill_md = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        cls.qa_md = (ROOT / "references/quality-acceptance.md").read_text(encoding="utf-8")
        cls.ro_md = (ROOT / "references/review-operations.md").read_text(encoding="utf-8")
        cls.sub_md = (ROOT / "references/subagent-orchestration.md").read_text(encoding="utf-8")
        cls.reviewer_toml = (ROOT / "agents/video_reviewer.toml").read_text(encoding="utf-8")
        cls.animator_toml = (ROOT / "agents/video_animator.toml").read_text(encoding="utf-8")

    def test_skill_293_retains_director_review_292_and_policy_172(self):
        self.assertEqual(self.profile["version"], "2.9.3")
        self.assertEqual(self.policy["version"], "1.7.2")
        ops = self.policy["review_operations"]
        self.assertEqual(ops["slimmed_gate_policy"], "2.9.2_director_review")
        self.assertEqual(ops["review_cadence"], "two_gate_director_review")
        dr = self.policy["director_review"]
        self.assertEqual(dr["policy_version"], "2.9.2")
        self.assertEqual(dr["cadence"], "two_gate_director_review")

    def test_reform_1_macro_three_questions_first_and_no_microscope_hunting(self):
        macro = self.policy["director_review"]["macro_three_questions_first"]
        self.assertEqual(macro["playback_speed"], 1)
        self.assertTrue(macro["stop_immediately_on_any_fail"])
        self.assertTrue(macro["forbid_microscope_or_curve_blockers_after_pass"])
        self.assertEqual(
            [q["id"] for q in macro["questions"]],
            ["texture_and_finish", "real_3d_motion", "layperson_comprehension"],
        )
        self.assertEqual([q["label"] for q in macro["questions"]], ["质感关", "真动关", "看懂关"])
        for doc_name, text in (
            ("SKILL.md", self.skill_md),
            ("quality-acceptance.md", self.qa_md),
            ("subagent-orchestration.md", self.sub_md),
            ("video_reviewer.toml", self.reviewer_toml),
        ):
            with self.subTest(doc=doc_name):
                for token in ("质感关", "真动关", "看懂关"):
                    self.assertIn(token, text)
                self.assertIn("magnifying", text.lower())

    def test_reform_2_two_complete_gates_and_ban_routine_forensic_theater(self):
        gates = self.policy["director_review"]["two_complete_gates"]
        self.assertEqual([g["id"] for g in gates], ["gate_1_voiced_animatic", "gate_2_final_master"])
        forensic = self.policy["director_review"]["forbid_routine_forensic_audit_theater"]
        self.assertTrue(forensic["enabled"])
        expected_banned = {
            "full_directory_64char_sha256_recomputation_by_reviewers",
            "html_link_inventory_audits",
            "blind_review_isolation_timestamp_locks",
            "codec_level_canonical_yuv420p_md5_checks",
            "mandatory_dual_lane_isolated_blind_review_for_localized_minor_edits",
        }
        self.assertTrue(expected_banned <= set(forensic["banned_routine_demands"]))
        for doc_name, text in (
            ("SKILL.md", self.skill_md),
            ("quality-acceptance.md", self.qa_md),
            ("review-operations.md", self.ro_md),
            ("subagent-orchestration.md", self.sub_md),
            ("video_reviewer.toml", self.reviewer_toml),
        ):
            with self.subTest(doc=doc_name):
                self.assertIn("canonical_yuv420p_md5", text)
                self.assertIn("HTML", text)
                self.assertIn("SHA-256", text)

        # Functional check: localized P2 micro-defects do not reopen review or force dual-lane blind review
        base = {
            "verified": True,
            "reviewer": "director-r1",
            "evidence": "Gate 1 voiced animatic passed all three macro questions at 1x.",
            "segments": [{"id": "S1", "sha256": "a" * 64}, {"id": "S2", "sha256": "b" * 64}],
        }
        after = {
            **base,
            "new_notes": [
                {"severity": "P2", "disposition": "batch_fix", "issue": "0.3 s 1-2 px seam gap in peripheral housing"}
            ],
        }
        plan = review_delta.plan_recheck(base, after)
        self.assertEqual(plan["mode"], "no_reopen")
        self.assertFalse(plan["reopen_review"])

    def test_reform_3_narrowed_four_p0_categories_and_micro_defect_batching(self):
        dr = self.policy["director_review"]
        self.assertEqual(
            dr["p0_narrowed_categories"],
            [
                "visual_degradation_or_fake_motion",
                "scientific_causality_error",
                "core_action_unreadable_or_severe_av_desync",
                "rights_privacy_spend_or_release_violation",
            ],
        )
        minor_cfg = dr["non_p0_minor_defects_batch_only"]
        self.assertTrue(minor_cfg["forbid_p0_escalation"])
        self.assertTrue(minor_cfg["forbid_standalone_local_recheck_window"])
        self.assertEqual(minor_cfg["disposition"], "batch_fix_into_next_complete_gate")

        clear = dict.fromkeys(review_impact.IMPACT_KEYS, False)
        segments = [{"id": "SH1"}, {"id": "SH2", "depends_on": ["SH1"]}]

        # All 5 representative micro-defects stay P2 batch_fix with zero blockers/holds/repairs
        micro_defects = [
            ("0.3 s 1-2 px seam gap on rear housing", True, "Observed 1-2 px rear seam gap for 0.3 s; main subject and action remain clear at 1x."),
            ("Non-focal peripheral edge nick at frame corner", True, "Peripheral corner edge nick is outside focal area; core mechanism remains readable at 1x."),
            ("Local speed curve slightly fast for 0.4 s", True, "Brief 0.4 s transition runs slightly fast; causal motion remains fully traceable at 1x."),
            ("Temporary roughcut caption offset by 12 px", True, "Draft subtitle sits 12 px high on the animatic; all words remain legible and synced at 1x."),
            ("Non-critical internal fastener simplified behind cover", False, "Rear fastener stays hidden behind fixed cover across the shot; mechanism is unaffected."),
        ]
        for desc, visible, obs in micro_defects:
            with self.subTest(micro_defect=desc):
                item = {
                    "segment_id": "SH1",
                    "severity": "P2",
                    "disposition": "batch_fix",
                    "issue": desc,
                    "evidence": obs,
                    "impact_checks": {**clear, "delivery_visible": visible},
                }
                res = review_delta.triage_findings({"impact_version": 1, "segments": segments, "findings": [item]})
                self.assertFalse(res["has_severe_blockers"])
                self.assertFalse(res["has_acceptance_holds"])
                self.assertEqual(len(res["batch_table"]), 1)
                self.assertEqual(res["batch_table"][0]["severity"], "P2")
                self.assertFalse(res["batch_table"][0]["repair_required"])

        # Each of the 4 narrowed P0 hard failures MUST still block as P0
        hard_p0_cases = [
            ("Obvious visual downgrade / static-PPT stretch", "obvious_distortion", {"core_broken": True, "delivery_visible": True}),
            ("Reversed force direction causing false causality", "false_causality", {"science_misleading": True, "delivery_visible": True}),
            ("Core valve action unreadable with 1.2 s AV desync", "severe_av_desync", {"core_broken": True, "delivery_visible": True}),
            ("Unauthorized third-party clip without rights", "rights", {"rights_or_release_risk": True}),
        ]
        for desc, cat, overrides in hard_p0_cases:
            with self.subTest(p0_case=desc):
                item = {
                    "segment_id": "SH1",
                    "severity": "P0",
                    "category": cat,
                    "issue": desc,
                    "evidence": f"Observed at 1x playback: {desc}",
                    "impact": f"Hard baseline failure: {desc}",
                    "impact_checks": {**clear, **overrides},
                }
                res = review_delta.triage_findings({"impact_version": 1, "segments": segments, "findings": [item]})
                self.assertTrue(res["has_severe_blockers"])
                self.assertEqual(res["immediate_actions"][0]["severity"], "P0")

    def test_reform_4_positive_aesthetic_rubric(self):
        rubric = self.policy["director_review"]["positive_aesthetic_rubric"]
        self.assertEqual(
            rubric,
            [
                "opening_3s_suspense_hook",
                "aha_slow_fast_cadence_contrast",
                "composition_and_camera_impact",
                "premium_material_and_lighting_craft",
            ],
        )
        for doc_name, text in (
            ("SKILL.md", self.skill_md),
            ("quality-acceptance.md", self.qa_md),
            ("video_reviewer.toml", self.reviewer_toml),
        ):
            with self.subTest(doc=doc_name):
                for phrase in ("前 3 秒悬念钩子", "核心 Aha 慢镜快转反差", "构图机位冲击力", "材质光影高级感"):
                    self.assertIn(phrase, text)

    def test_preserves_291_blender_45_guards_and_agent_toml_validity(self):
        # 2.9.1 Blender 4.5 camera/lens/aperture Bezier overshoot, jitter, and hard-cut shutter guards remain intact
        colab_src = (ROOT / "scripts/colab_cli.py").read_text(encoding="utf-8")
        for guard_token in (
            "bezier_overshoots",
            "hf_jitter_bursts",
            "hard_cut_nonzero_shutter",
        ):
            self.assertIn(guard_token, colab_src)
        self.assertIn("AUTO_CLAMPED", self.animator_toml)
        self.assertIn("motion_blur_shutter", self.animator_toml)
        # Validate all 6 agent TOML definitions
        for role in sync_video_agents.ROLE_NAMES:
            data = (ROOT / "agents" / f"{role}.toml").read_bytes()
            sync_video_agents.validate_definition(data, role)


if __name__ == "__main__":
    unittest.main()
