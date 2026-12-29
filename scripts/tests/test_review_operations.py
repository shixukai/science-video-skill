"""Offline synthetic evidence. No Blender, service, episode or real approval."""
from copy import deepcopy
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_episode
import colab_cli
import gain_review
import picture_guard
import prepare_voice_master
import review_delta
from review_impact import IMPACT_KEYS
import surface_study
import visual_gate as gate
import visual_prototype as prototype
import test_visual_gate


class ReviewOperations(unittest.TestCase):
    def test_pending_and_advisory(self):
        payload = {"segments": [{"id": "A"}, {"id": "B", "depends_on": ["A"]}, {"id": "C"}],
                   "findings": [{"state": state, "root_cause": "missing view", "segment_id": "A",
                                 "issue": state} for state in ("pending_sample", "pending_evidence")]}
        payload["findings"].append(dict(severity="P3", issue="optional warmth"))
        data = review_delta.triage_findings(payload)
        self.assertEqual(data["continuation"]["safe_continue_segments"], ["C"])
        self.assertEqual(len(data["root_causes"][0]["details"]), 2)
        self.assertEqual(len(data["pending_sample"]), 1)
        self.assertEqual(len(data["pending_evidence"]), 1)
        self.assertEqual(data["sample_actions"][0]["withheld_segments"], ["A"])
        self.assertFalse(data["continuation"]["awaiting_sample_segments"])
        self.assertFalse(data["batch_table"])
        self.assertEqual(data["advisory_preferences"][0]["severity"], "P3")
        with self.assertRaises(ValueError):
            review_delta.triage_findings([dict(severity="P3", category="rights", issue="missing license")])
        partial = review_delta.triage_findings({"independent_passes": [
            dict(reviewer="independent", status="in_progress",
                 findings=[dict(severity="P0", category="false_causality", issue="cause reversed"), dict(severity="P2", issue="private")])]})
        self.assertTrue(partial["aggregation_deferred"])
        self.assertEqual(len(partial["root_causes"]), 1)
        self.assertTrue(partial["has_severe_blockers"])

    def test_g5_mixed_and_unlocated_blocker(self):
        triage = review_delta.triage_findings
        passes = [dict(reviewer=lane, lane=lane, independent=True, status="completed",
                       findings=[dict(issue="edge", severity="P2")]) for lane in ("expression", "explanation")]
        self.assertFalse(triage(dict(stage="G5", producer="author", independent_passes=passes))["aggregation_deferred"])
        for rows in (passes[:1], [passes[0], dict(passes[1], lane="expression")]):
            with self.assertRaisesRegex(ValueError, "complete in isolation"):
                triage(dict(stage="G5", producer="author", independent_passes=rows))
        with self.assertRaisesRegex(ValueError, "Mixed"):
            triage(dict(independent_passes=passes, findings=[dict(severity="P0", issue="wrong edition")]))
        payload = dict(segments=[dict(id="A"),dict(id="B")], findings=[
            dict(issue="edge", location=str(i), severity="P2") for i in range(3)])
        self.assertEqual(triage(payload)["continuation"]["safe_continue_segments"], ["A","B"])
        self.assertTrue(triage(payload)["batch_table"][0]["repeated"])
        payload["findings"].append(dict(issue="repeated losses hide the entire stroke", accumulates_to_blocker=True))
        self.assertEqual(triage(payload)["continuation"]["safe_continue_segments"], [])

    def test_mechanical_impact_is_not_a_size_threshold(self):
        clear = dict(science_misleading=False, delivery_visible=False,
                     core_broken=False, rights_or_release_risk=False)
        segments = [dict(id="drive"), dict(id="result", depends_on=["drive"]),
                    dict(id="answer", depends_on=["result"]), dict(id="other")]
        cases = [
            ("Escalator wheel briefly behind a post", dict(delivery_visible=None, core_broken=None), "P1"),
            ("Escalator cover overlaps a hidden static flange", {}, "P2"),
            ("Escalator roller trajectory passes through a solid plate", dict(core_broken=True), "P0"),
            ("Metro door has a hidden incidental mesh overlap", {}, "P2"),
            ("Metro over-centre torque has the wrong sign", dict(science_misleading=True), "P0"),
            ("Blade grazes the caption plate by 0.118 px, imperceptible in playback", {}, "P2"),
            ("Blade grazes the caption plate by 0.118 px, playback unknown", dict(delivery_visible=None), "P1"),
            ("The oil film being explained is unreadable during the proof", dict(core_broken=True), "P0"),
            ("The inserted texture lacks rights for this use", dict(rights_or_release_risk=True), "P0"),
        ]
        for issue, changes, expected in cases:
            with self.subTest(issue=issue):
                item = dict(segment_id="drive", issue=issue, evidence="Synthetic inspection: " + issue,
                            impact_checks=dict(clear, **changes))
                result = review_delta.triage_findings(dict(impact_version=1, segments=segments, findings=[item]))
                self.assertFalse(result["grants_authorization"] or result["formal_evidence"])
                rows = result["immediate_actions"] + result["sample_actions"] + result["batch_table"]
                self.assertEqual([r["severity"] for r in rows], [expected])
                self.assertEqual(result["has_acceptance_holds"], expected != "P2")
                self.assertEqual(result["has_severe_blockers"], expected == "P0")
                scope = result["continuation"]
                if expected == "P1":
                    self.assertFalse(rows[0]["interrupt_dependent_work"])
                    self.assertEqual(scope["blocked_segments"], [])
                    self.assertEqual(scope["awaiting_sample_segments"], ["drive", "result", "answer"])
                    self.assertEqual(scope["safe_continue_segments"], ["other"])
                elif expected == "P0":
                    self.assertEqual(scope["blocked_segments"], ["drive"])
                    self.assertEqual(scope["unreviewed_dependent_segments"], ["result", "answer"])
                    self.assertEqual(scope["safe_continue_segments"], ["other"])

    def test_scope_follows_real_impact(self):
        parts = [dict(id="drive"), dict(id="step", depends_on=["drive"]), dict(id="other")]
        report = dict(impact_version=1, segments=parts, findings=[])
        # No service sequence or maintenance claim, so no maintenance finding is due.
        self.assertFalse(review_delta.triage_findings(report)["root_causes"])
        item = dict(segment_id="drive", issue="扶梯立柱短暂遮住滚轮",
                    evidence="原速回放仍可跟踪轮缘，梯级动作清楚",
                    impact_checks=dict.fromkeys(IMPACT_KEYS, False) | {"delivery_visible": True})
        result = review_delta.triage_findings(dict(report, findings=[item]))
        self.assertFalse(result["has_acceptance_holds"] or result["batch_table"][0]["repair_required"])
        for invalid in (dict(item, severity="P0"), dict(item, segment_id=None, category="impossible_motion")):
            with self.assertRaises(ValueError):
                review_delta.triage_findings(dict(report, findings=[invalid]))
        item.update(issue="工作路径被截断", evidence="滚轮的运动轨迹穿过固定钢板")
        item["impact_checks"]["core_broken"] = True
        stop = review_delta.triage_findings(dict(report, findings=[item]))
        self.assertEqual(stop["immediate_actions"][0]["severity"], "P0")
        self.assertEqual(stop["continuation"]["safe_continue_segments"], ["other"])

    def test_missing_facts_and_hard_defects_cannot_be_sampled_away(self):
        triage = review_delta.triage_findings
        checks = dict(science_misleading=False, delivery_visible=None, core_broken=None,
                      rights_or_release_risk=False)
        risk = dict(severity="P1", state="pending_sample", issue="possible occlusion",
                    evidence="projection covers the rim", impact_checks=checks)
        for missing in ("science_misleading", "rights_or_release_risk"):
            result = triage([dict(risk, impact_checks=dict(checks, **{missing: None}))])
            self.assertFalse(result["sample_actions"])
            self.assertEqual(result["immediate_actions"][0]["next_action"], "obtain_prerequisite")
        for category in ("false_causality", "obvious_intersection", "disconnection", "key_action_obscured",
                         "impossible_motion", "severe_av_desync", "obvious_distortion", "rights", "release_risk"):
            hard = dict(risk, category=category, impact_checks=dict(checks, core_broken=True))
            self.assertEqual(triage([hard])["immediate_actions"][0]["severity"], "P0")
            with self.assertRaisesRegex(ValueError, "cannot be downgraded"):
                triage([dict(hard, severity="P2")])
        for edit in (dict(impact_checks={}), dict(impact_checks=dict(checks, core_broken=0)),
                     dict(evidence="pending"), dict(severity="P2")):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                triage([dict(risk, **edit)])
        with self.assertRaisesRegex(ValueError, "Locate"):
            triage(dict(segments=[dict(id="other")], findings=[risk]))

    def test_pending_scope_and_polish_on_an_unchanged_review(self):
        base = dict(verified=True, reviewer="critic", evidence="previous full review",
                    segments=[dict(id=str(i), sha256=str(i)*64) for i in range(4)])
        base["segments"][2]["depends_on"] = ["0"]
        polish = dict(severity="P2", issue="hidden static trim")
        risk = dict(severity="P1", issue="brief wheel occlusion", segment_id="0")
        self.assertEqual(review_delta.plan_recheck(base, dict(base, new_notes=[polish]))["mode"], "no_reopen")
        plan = review_delta.plan_recheck(base, dict(base, new_notes=[risk, polish]))
        self.assertFalse(plan["reopen_review"])
        self.assertEqual(plan["pending_sample_segments"], ["0", "2"])
        self.assertEqual(plan["required_recheck_segments"], ["0", "2"])
        self.assertEqual(plan["reused_segments"], ["1", "3"])
        self.assertFalse(plan["claims_full_final_acceptance"])
        legacy = dict(risk, category="comprehension_failure")
        self.assertEqual(review_delta.triage_findings([legacy])["immediate_actions"][0]["state"], "pending_requirement")

    def test_current_template_distinguishes_unknown_from_negative_and_keeps_legacy_notes(self):
        root = Path(__file__).resolve().parents[2]
        form = json.loads((root/"assets/review-scope-template.json").read_bytes())
        report = form["findings"]
        row = report["independent_passes"][0]["findings"][0]
        row.update(issue="Static flange", evidence="Opaque fixed cover throughout the shot")
        self.assertTrue(review_delta.triage_findings([row])["pending_evidence"])
        row["impact_checks"] = dict.fromkeys(row["impact_checks"], False)
        self.assertTrue(review_delta.triage_findings(dict(impact_version=report["impact_version"],
                                                        findings=[row]))["batch_table"])
        legacy = dict(severity="P2", issue="Minor trim")
        self.assertTrue(review_delta.triage_findings([legacy])["batch_table"])
        with self.assertRaisesRegex(ValueError, "four impact_checks"):
            review_delta.plan_recheck({}, dict(form["snapshot"], segments=[], new_notes=[legacy]))
        with self.assertRaisesRegex(ValueError, "impact_version"):
            review_delta.triage_findings(dict(impact_version=True, findings=[row]))

    def test_impact_requirements_and_preferences_are_distinct(self):
        clear = dict.fromkeys(IMPACT_KEYS, False)
        row = dict(issue="shorter dwell", evidence="The complete latch action is legible.", impact_checks=clear)
        def triage(**changes):
            return review_delta.triage_findings(dict(impact_version=1, findings=[dict(row, **changes)]))
        for key in ("hard_requirement", "wrong_version"):
            report = triage(**{key: True})
            self.assertTrue(report["pending_requirement"])
            self.assertFalse(report["has_severe_blockers"])
            self.assertIsNone(report["immediate_actions"][0]["severity"])
        self.assertEqual(triage(severity="P1")["sample_actions"][0]["severity"], "P1")
        self.assertEqual(triage(severity="P2")["batch_table"][0]["severity"], "P2")
        self.assertFalse(triage(preference_only=True)["has_acceptance_holds"])
        report = triage(category="masked_core_speech", evidence="Impact masks the only explanation of force.",
                        impact_checks=dict(clear, core_broken=True))
        self.assertEqual(report["immediate_actions"][0]["severity"], "P0")

    def test_retry_history_counts_actual_rounds_across_versions_and_lanes(self):
        first = dict(id="C", round_id="r1", root_cause="missing link", new_evidence="original clip")
        second = dict(first, id="D", round_id="r2", owner="new owner", media_version="v2")
        third = dict(second, round_id="r3", root_cause="renamed problem", method_changed=True,
                     analysis="missing drive constraint", new_evidence="verified contact trace", evidence_verified=True)
        base = dict(open_issues=[first])
        def plan(items, current):
            return review_delta.plan_recheck(base, dict(review_history=items, open_issues=[current]))
        self.assertFalse(plan([first, dict(first, reviewer="B", segment_id="S2")], first)["stalled_issues"])
        self.assertTrue(plan([], dict(first, progress=False))["halt_blind_retry"])
        self.assertTrue(plan([first], second)["halt_blind_retry"])
        self.assertFalse(plan([first], dict(third, root_cause="missing link", round_id="r2"))["halt_blind_retry"])
        result = plan([first, second, dict(second, reviewer="B")], third)
        self.assertEqual(result["stalled_issues"][0]["unresolved_rounds"], 3)
        self.assertTrue(result["halt_blind_retry"])
        self.assertEqual(result["stalled_issues"][0]["next_action"], "stop_original_method_and_report_to_creator")

    def test_delta(self):
        state = dict(verified=True, reviewer="listener", evidence="full review",
                     segments=[dict(id=str(i), sha256=str(i)*64) for i in range(7)])
        for key in ("lighting_sha256", "camera_sha256", "model_sha256", "caption_sha256", "voice_sha256"):
            after = deepcopy(state)
            after["segments"][3][key] = "a"*64
            self.assertEqual(review_delta.plan_recheck(state, after)["required_recheck_segments"], ["2","3","4"])
        after = deepcopy(state)
        after["segments"][3]["skill_version"] = "2.8.4"
        self.assertEqual(review_delta.plan_recheck(state, after)["mode"], "no_reopen")
        after["segments"][3]["mechanism_sha256"] = "a"*64
        self.assertEqual(review_delta.plan_recheck(state, after)["required_recheck_segments"], ["2", "3", "4"])
        for changed in [dict(mechanism_sha256="a"*64), dict(scope="another film"),
                        dict(segments=state["segments"][::-1])]:
            self.assertEqual(review_delta.plan_recheck(state, dict(state, **changed))["mode"], "full_review_required")
        issue = dict(root_cause="broken shaft", segment_id="1")
        state["open_issues"] = [issue]
        after = dict(state, open_issues=[dict(issue, method_changed=True)])
        self.assertTrue(review_delta.plan_recheck(state, after)["halt_blind_retry"])
        issue["new_evidence"] = "Photo A"
        for label in (" Photo A ", "PhotoA", "----", "PHOTO \t A", "P\u200bhoto \uff21", "pending", "\u200b",
                      "未审", "unreviewed", "Not yet seen", "未能看到样片", "Review unavailable", "Looks fine"):
            after["open_issues"][0].update(root_cause="Broken  SHAFT",analysis="unparented joint",
                                           new_evidence=label,evidence_verified=True)
            self.assertTrue(review_delta.plan_recheck(state, after)["halt_blind_retry"])
        after["open_issues"][0].update(analysis="未审", new_evidence="measured contact trace")
        self.assertTrue(review_delta.plan_recheck(state, after)["halt_blind_retry"])
        after["open_issues"][0]["analysis"] = "unparented joint"
        plan = review_delta.plan_recheck(state, after)
        self.assertFalse(plan["halt_blind_retry"])
        self.assertEqual(plan["required_recheck_segments"], ["1"])
        for basis in ("Photo B", "图纸 A-17 标明轴间距 48 mm", "Measured joint clearance 0.4 mm"):
            after["open_issues"][0]["new_evidence"] = basis
            self.assertFalse(review_delta.plan_recheck(state, after)["halt_blind_retry"])

    def test_placeholder_observations_do_not_establish_four_negatives(self):
        item = dict(issue="Hidden static trim", severity="P2", impact_checks=dict.fromkeys(IMPACT_KEYS, False))
        for label in ("未审", "未查看", "待核验", "未实看实听", "尚未审查。", "无法确认，未听",
                      "待实看", "缺乏证据", "No review", "No evidence of review", "NOT EVALUATED",
                      "手机上未能核实", "Not yet seen", "Not seen", "I have not seen the sample",
                      "未能看到样片", "Review unavailable", "The video could not be reviewed.",
                      "未能看到当前版本的验证样片", "I have not seen the actual exported sample",
                      "看不到样片", "I couldn't see the sample.",
                      "Photos verified, but review unavailable", "未能看到样片，应该没有擦边", "Looks fine",
                      "Not reviewed", "NOT_YET_VERIFIED", "Unreviewed.", "phone: pending", "N/A", "未\u200b审"):
            with self.subTest(label=label), self.assertRaises(ValueError):
                review_delta.triage_findings([dict(item, evidence=label)])
        for label in ("全程由固定盖板遮住，不影响运动。", "原速与手机回看均未看到擦边。",
                      "原速回看，未能看到样片中的擦边。", "I did not see the graze in the sample.",
                      "原速回放时字幕没有挡住轮缘。", "The graze could not be seen during playback.",
                      "手机回放看不到擦边", "I couldn't see the graze in the sample.",
                      "图纸 A-17 标明轴间距 48 mm", "CAD projection places the flange behind the fixed cover.",
                      "原速回放全程未观察到遮挡。", "Phone replay shows no evidence of crossing.",
                      "On full-width and phone replays at 1x the graze was not seen", "not visible",
                      "The fixed cover hides the trim across the sweep."):
            self.assertTrue(review_delta.triage_findings([dict(item, evidence=label)])["batch_table"])
        for missing in (dict(status="unreviewed"), dict(evidence_verified=False)):
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                review_delta.triage_findings([dict(item, evidence="The rim remains visible.", **missing)])
        legacy = dict(severity="P2", issue="Trim behind the cover", evidence="Photo A")
        self.assertTrue(review_delta.triage_findings([legacy])["batch_table"])

    def test_independent_geometry_and_shading(self):
        section = dict(points_mm=[[0,0],[10,0]], corner_normals=[[[0,1],[0,1]]],
                       uncertainty_mm=0, normal_uncertainty_deg=0)
        spec = dict(form="plane", tolerance_mm=.01, normal_tolerance_deg=1, span=[0,10], minimum_segments=1)
        self.assertEqual(surface_study.measure(spec, section)["geometry"], "within_bound")
        section["corner_normals"][0][0] = [1,0]
        self.assertEqual(surface_study.measure(spec, section)["shading"], "defect")
        section["uncertainty_mm"] = .02
        self.assertEqual(surface_study.measure(spec, section)["geometry"], "missing_evidence")
        section["uncertainty_mm"] = 0
        spec.update(form="circular_arc", radius_mm=10, span=[0,90])
        section.update(points_mm=[[10,0],[0,10]], use_smooth=True)
        result = surface_study.measure(spec, section)
        self.assertEqual((result["geometry"], result["shading"]), ("defect","within_bound"))
        self.assertAlmostEqual(result["max_deviation_mm"], 10 - math.sqrt(50))
        with self.assertRaises(ValueError):
            surface_study.measure(spec, dict(section, points_mm=[[0,0],[0,10]]))
        with self.assertRaises(ValueError):
            surface_study.measure(spec, dict(section, uncertainty_mm=float("nan")))

    def test_raw_names_never_truncated_for_study(self):
        meshes = [dict(name=str(i), polygon_count=25, triangle_count=27, smooth_face_ratio=0)
                  for i in range(23)]
        report = colab_cli.evaluate_industrial_audit({"meshes": meshes})
        for key in ("flat_shaded_curved_meshes", "unbeveled_low_detail_meshes"):
            self.assertEqual(len(report["candidates"][key]), 23)
            self.assertEqual(len(next(w["items"] for w in report["warnings"] if w["code"] == key)), 20)
        self.assertFalse(report["strict_passed"])
        for extra in (dict(schema_version=2), dict(kind="surface_study_only_v1"),
                      dict(schema_version=True), dict(thresholds=dict(require_packed=True, min_scene_triangles=1))):
            with self.assertRaises(ValueError):
                gate.audit_contract(dict(report, **extra), local=False)


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def ref(self, name, data=None):
        path = self.root / name
        if data is not None:
            path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        return {"file": name, "sha256": gate.digest(path)}

    def image(self, n):
        pic = Image.new("RGB", (64, 64), "white")
        pic.putpixel((n, 0), (0, 0, 0))
        pic.save(self.root / f"{n}.png")
        return self.ref(f"{n}.png")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires media tools")
    def test_gain_equivalence(self):
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                        "sine=frequency=310:sample_rate=48000:duration=2", str(self.root/"take.wav")], check=True)
        prepare_voice_master.prepare(self.root, "take.wav", "out.wav", "master.json")
        srt = self.ref("a.srt", b"1\n00:00:00,000 --> 00:00:02,000\nTest")
        script = self.ref("a.txt", b"Test")
        accepted = dict(kind="accepted_narration_v1", status="previously_accepted", script=script,
                        audio=self.ref("take.wav"), captions=srt, caption_sync_checked=True,
                        evidence=self.ref("listening.txt", b"synthetic"), heard=True, playback_speed=1,
                        method="continuous_playback", blockers=[], revoked=False, reviewer="test listener",
                        reference="synthetic acceptance", reviewed_at="2026-01-01", pronunciation="synthetic vowels",
                        phrasing="fixture delivery", sample_rate_hz=48000, sample_frames=96000, ranges_samples=[[0,96000]])
        packet = dict(kind="gain_comparison_v1", acceptance=self.ref("heard.json", accepted),
                      postprocess_record=self.ref("master.json"), script=script, captions=srt,
                      caption_recheck=dict(output_sha256=self.ref("out.wav")["sha256"],
                                           captions_sha256=srt["sha256"], sync_checked=True,
                                           observation="fixture timeline matches"))
        self.assertEqual(gain_review.verify(self.root, packet)["sample_frames"], 96000)
        for change in ({"revoked": True}, {"ranges_samples": [[0,95000]]}, {"captions": script},
                       {"script": srt}, {"heard": False}, {"audio": self.ref("out.wav")}):
            with self.assertRaises(ValueError):
                gain_review.verify(self.root, dict(packet, acceptance=self.ref("bad.json", dict(accepted, **change))))
        late = self.ref("late.srt", b"1\n00:02:00,000 --> 00:03:00,000\nTest")
        rebound = dict(packet, captions=late, acceptance=self.ref("late.json", dict(accepted, captions=late)),
                       caption_recheck=dict(packet["caption_recheck"], captions_sha256=late["sha256"]))
        with self.assertRaisesRegex(ValueError, "outside narration"):
            gain_review.verify(self.root, rebound)
        # A single altered float, even with rebound hashes and unchanged duration, fails.
        out = self.root / "out.wav"
        raw = bytearray(out.read_bytes())
        raw[-16] ^= 1
        post = gate.read(self.root/"master.json")
        post["output"] = self.ref("out.wav", bytes(raw))
        packet["caption_recheck"]["output_sha256"] = post["output"]["sha256"]
        packet["postprocess_record"] = self.ref("rebound.json", post)
        with self.assertRaisesRegex(ValueError, "sample mismatch"):
            gain_review.verify(self.root, packet)

    def test_bound_scope(self):
        inputs = {key: self.ref(key + ".txt", key.encode()) for key in review_delta.COMPONENTS}
        doc = dict(kind="review_scope_v1", lane="expression", episode_id="synthetic", producer="writer",
                   scope="sample", segments=[])
        for i in range(7):
            record = dict(kind="segment_review_v1", decision="pass", independent=True, revoked=False, blockers=[],
                          lane=doc["lane"],episode_id=doc["episode_id"],scope=doc["scope"],segment_id=str(i),
                          inputs=inputs,depends_on=[],reviewer="reader",observation="Synthetic readability")
            doc["segments"].append(dict(id=str(i),inputs=dict(inputs),depends_on=[],
                                        review=self.ref(f"r{i}.json",record)))
        self.ref("old.json",doc)
        self.ref("new.json",dict(doc,new_notes=[dict(severity="P0",issue="wrong version")]))
        self.assertEqual(review_delta.evidence_plan(self.root/"old.json",self.root/"new.json")["mode"],
                         "full_review_required")
        changed = deepcopy(doc)
        changed["segments"][0]["review"] = self.ref("revoked.json",dict(gate.read(self.root/"r0.json"),revoked=True))
        self.ref("new.json",changed)
        with self.assertRaisesRegex(ValueError,"Current review"):
            review_delta.evidence_plan(self.root/"old.json", self.root/"new.json")
        doc["segments"][2]["inputs"]["camera"] = self.ref("other.txt",b"new camera")
        doc["segments"][5]["depends_on"] = ["2"]
        self.ref("new.json",doc)
        result = review_delta.evidence_plan(self.root/"old.json", self.root/"new.json")
        self.assertIn("framing",result["component_impacts"]["2"]["checks"])
        self.assertIn("5",result["required_recheck_segments"])
        self.ref("camera.txt",b"stale")
        with self.assertRaisesRegex(ValueError,"stale evidence"):
            review_delta.evidence_plan(self.root/"old.json",self.root/"new.json")

    def _scope_graph(self, media):
        doc = dict(kind="review_scope_v1", lane="expression", episode_id="fixture", producer="writer",
                   scope="sample", segments=[], impact_version=1)
        for sid in "HRXFDYZ":
            inputs = {key: self.ref(key + ".txt", key.encode()) for key in review_delta.COMPONENTS}
            inputs["media"] = media
            deps = {"F": ["R"], "D": ["F"]}.get(sid, [])
            record = dict(kind="segment_review_v1", decision="pass", independent=True, revoked=False, blockers=[],
                          lane=doc["lane"], episode_id=doc["episode_id"], scope=doc["scope"], segment_id=sid,
                          inputs=inputs, depends_on=deps, reviewer="reader", observation="Synthetic motion review")
            doc["segments"].append(dict(id=sid, inputs=inputs, depends_on=deps,
                                        review=self.ref(sid+".json", record)))
        risk = dict(segment_id="R", severity="P1", state="pending_sample", issue="wheel may be masked",
                    evidence="post crosses rim projection", impact_checks=dict.fromkeys(IMPACT_KEYS, False))
        risk["impact_checks"]["delivery_visible"] = None
        return doc, risk

    def test_evidence_plan_carries_both_graphs_and_explicit_holds(self):
        doc, risk = self._scope_graph(self.ref("media.bin", b"synthetic"))
        hard = dict(segment_id="R", severity="P0", issue="impossible path", invalidates_all_following=True)
        for prior, current, reused in [([risk], [], "HXYZ"), ([], [hard], "H"),
                                       ([], [dict(risk, paused_dependencies=["Z"])], "HXY"),
                                       ([hard], [risk], "H"), ([], [], "HRXFDYZ")]:
            old, new = dict(doc, new_notes=prior), dict(doc, new_notes=current)
            self.ref("old.json", old)
            self.ref("new.json", new)
            plan = review_delta.evidence_plan(self.root/"old.json", self.root/"new.json")
            triage = review_delta.triage_findings(dict(segments=doc["segments"], findings=prior+current))
            self.assertEqual(plan["reused_segments"], list(reused))
            self.assertEqual(plan["reused_segments"], triage["continuation"]["safe_continue_segments"])
            self.assertEqual(plan["required_recheck_segments"], [s for s in "HRXFDYZ" if s not in reused])
        with self.assertRaisesRegex(ValueError, "paused"):
            review_delta.plan_recheck(doc, dict(doc, new_notes=[dict(risk, paused_dependencies=["missing"])]))

    def test_open_issues_use_the_same_scope_as_notes_without_creating_edits(self):
        doc, risk = self._scope_graph(self.ref("media.bin", b"synthetic"))
        plain = dict(impact_version=1, verified=True, reviewer="reader", evidence="Prior motion review",
                     segments=[dict(id=r["id"], depends_on=r["depends_on"], sha256="d"*64)
                               for r in doc["segments"]])
        hard = dict(segment_id="R", severity="P0", issue="path through deck", invalidates_all_following=True)
        for issue, reused in [(hard, "H"), (dict(risk, paused_dependencies=["Z"]), "HXY"),
                              (dict(root_cause="rim path", segment_id="R"), "HXYZ")]:
            for prior, current in [([issue], []), ([], [issue])]:
                with self.subTest(issue=issue, prior=bool(prior)):
                    self.ref("old.json", dict(doc, open_issues=prior))
                    self.ref("new.json", dict(doc, open_issues=current))
                    plans = [review_delta.evidence_plan(self.root/"old.json", self.root/"new.json"),
                             review_delta.plan_recheck(dict(plain, open_issues=prior),
                                                       dict(plain, open_issues=current))]
                    for plan in plans:
                        self.assertEqual(plan["reused_segments"], list(reused))
                        self.assertEqual(plan["required_recheck_segments"], [s for s in "HRXFDYZ" if s not in reused])
                        self.assertEqual(plan["adjacent_join_segments"], [])
                        self.assertEqual(plan["changed_segments"], [])

    def test_prior_review_needs_an_observation_only_in_the_affected_scope(self):
        doc, _ = self._scope_graph(self.ref("media.bin", b"synthetic"))
        record = gate.read(self.root/"R.json")
        plain = dict(verified=True, reviewer="reader", evidence="Prior motion review",
                     segments=[dict(id=r["id"], depends_on=r["depends_on"], sha256="d"*64)
                               for r in doc["segments"]])
        for label, reused in [("Not reviewed", "HXYZ"), ("未实看也未实听", "HXYZ"),
                              ("未能看到样片", "HXYZ"), ("Review unavailable", "HXYZ"), ("Looks fine", "HXYZ"),
                              ("原速回看未看到擦边。", "HRXFDYZ"),
                              ("The graze was not seen during playback.", "HRXFDYZ")]:
            with self.subTest(observation=label):
                doc["segments"][1]["review"] = self.ref("updated.json", dict(record, observation=label))
                self.ref("old.json", doc)
                self.ref("new.json", doc)
                prior = deepcopy(plain)
                prior["segments"][1]["observation"] = label
                for plan in (review_delta.evidence_plan(self.root/"old.json", self.root/"new.json"),
                             review_delta.plan_recheck(prior, plain)):
                    self.assertEqual(plan["reused_segments"], list(reused))
                    self.assertEqual(plan["missing_evidence_segments"], [] if "R" in reused else ["R"])
                    self.assertEqual(plan["required_recheck_segments"], [] if "R" in reused else list("RFD"))
        doc["segments"][1]["review"] = self.ref("pending.json", dict(record, status="unreviewed"))
        self.ref("old.json", doc)
        self.ref("new.json", doc)
        self.assertEqual(review_delta.evidence_plan(self.root/"old.json", self.root/"new.json")["reused_segments"],
                         list("HXYZ"))
        whole = dict(verified=True, reviewer="reader", evidence="Not reviewed", media_sha256="a"*64)
        self.assertTrue(review_delta.plan_recheck(whole, whole)["reopen_review"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires media tools")
    def test_only_a_bound_independent_playback_can_close_a_prior_sample(self):
        movie = self.root / "sample.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=64x64:r=8",
                        "-f", "lavfi", "-i", "sine=frequency=400", "-t", "0.5", "-c:v", "libx264",
                        "-c:a", "aac", str(movie)], check=True)
        media = self.ref(movie.name)
        doc, risk = self._scope_graph(media)
        prior = self.ref("old.json", dict(doc, new_notes=[risk]))
        rows = [dict(segment_id=s, media_sha256=media["sha256"], watched=True, heard=True,
                     full_width="Fixture wheel remains traceable", phone="Fixture edge visible at phone size",
                     sound="Fixture tone audible in sync") for s in "RFD"]
        receipt = dict(kind="sample_resolution_v1", prior_snapshot_sha256=prior["sha256"], note_index=0,
                       lane=doc["lane"], scope=doc["scope"], episode_id=doc["episode_id"], reviewer="reader",
                       decision="pass", blockers=[], revoked=False, independent=True, method="continuous_playback", playback_speed=1,
                       observations=rows)
        def plan(change, **link):
            ref = self.ref("review.json", dict(receipt, **change))
            self.ref("new.json", dict(doc, sample_resolutions=[dict(ref, **link)]))
            return review_delta.evidence_plan(self.root/"old.json", self.root/"new.json")
        result = plan({})
        self.assertEqual(result["mode"], "no_reopen")
        self.assertEqual(result["resolved_sample_indices"], [0])
        self.assertFalse(result["formal_evidence"])
        with self.assertRaisesRegex(ValueError, "independent sample resolution"):
            plan({"method": "separated_av_inspection", "playback_speed": None})
        with self.assertRaises(ValueError):
            plan({"method": "unsupported_method", "playback_speed": None})
        for phone in ("手机上未能核实", "Not yet seen", "未能看到样片", "Review unavailable"):
            with self.subTest(phone=phone), self.assertRaisesRegex(ValueError, "Missing playback evidence"):
                plan(dict(observations=[dict(rows[0], phone=phone), *rows[1:]]))
        for phone in ("原速和手机逐段回看，均未看到擦边。", "On full-width and phone replays at 1x the graze was not seen",
                      "not visible"):
            self.assertEqual(plan(dict(observations=[dict(rows[0], phone=phone), *rows[1:]]))["mode"], "no_reopen")
        for phone in ("Looks fine", "暂时不清楚", media["sha256"]):
            pending = plan(dict(observations=[dict(rows[0], phone=phone), *rows[1:]]))
            self.assertEqual(pending["resolved_sample_indices"], [])
            self.assertEqual(pending["pending_sample_segments"], list("RFD"))
            self.assertEqual(pending["reused_segments"], list("HXYZ"))
        # A receipt is bound to exactly one new_notes entry, even if another sample question exists.
        other = dict(risk, segment_id="Z")
        with_other = self.ref("old-with-issue.json", dict(doc, new_notes=[risk], open_issues=[other]))
        single = self.ref("single.json", dict(receipt, prior_snapshot_sha256=with_other["sha256"]))
        self.ref("current.json", dict(doc, sample_resolutions=[single]))
        result = review_delta.evidence_plan(self.root/"old-with-issue.json", self.root/"current.json")
        self.assertEqual(result["required_recheck_segments"], ["Z"])
        for change in (dict(prior_snapshot_sha256="0"*64), dict(note_index=False), dict(lane="explanation"),
                       dict(reviewer="writer"), dict(revoked=True), dict(method=None), dict(playback_speed=True),
                       dict(observations=rows[:-1]), dict(observations=[dict(rows[0], phone="未审"), *rows[1:]]),
                       dict(observations=[dict(rows[0], heard=False), *rows[1:]])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                plan(change)
        with self.assertRaises(ValueError):
            plan({}, revoked=True)
        doc["segments"][1]["inputs"]["camera"] = self.ref("newcam.txt", b"revised")
        with self.assertRaisesRegex(ValueError, "changed sample inputs"):
            plan({})

    def test_g1_host_contract(self):
        for contract, fails in ((None,True), (dict(scope="unknown", subject="vehicle", named_variant=False),True),
                                (dict(scope="representative_class",subject="vehicle",named_variant=True),True),
                                (dict(scope="representative_class",subject="vehicle",named_variant=False),False)):
            data = dict(design=dict(production_route="controlled_3d",host_reference=contract))
            errors, _ = check_episode.check(data,self.root,"G1")
            self.assertEqual(any("host_reference" in error for error in errors),fails)

    def test_original_references(self):
        f = test_visual_gate.VisualGateTests()
        f.root, f.file, f.scene = self.root, self.root/"review.json", self.root/"test.blend"
        self.addCleanup(f.doCleanups)
        f.scene.write_bytes(b"synthetic")
        f.packet()
        plan = gate.read(self.root/"plan.json")
        review = gate.read(f.host_file)
        proof = self.ref("proof.txt",b"synthetic evidence")
        scope = "original_engineering"
        host = plan["host"]
        host.update(scope=scope,subject="无键螺旋桨与艉轴")
        author = "fixture engineer"
        targets = {k:dict(aspect=k,feature="visible "+k) for k in gate.HOST_CHECKS}
        sides = ["part A","part B"]
        interfaces = {k:dict(type=k,parts=sides,drawing=proof,rights_proof=proof,basis="synthetic dimension",min=1,max=2)
                      for k in ("dimension","clearance")}
        inv = dict(kind="original_host_inventory_v1",episode=f.g1["episode_id"],subject=host["subject"],
                   shot="s",scope=scope,named_variant=False,same_unit_claim=False,independent_of_model=True,
                   author=author,commission=proof,construction_basis="synthetic drawing",interfaces=interfaces,
                   visible_targets=targets)
        ref = self.ref("inventory.json",inv)
        f.g1["design"]["host_reference"]=dict(scope=scope,subject=host["subject"],named_variant=False,inventory=ref)
        plan.update(f.g1_refs())
        fit = dict(kind="assembly_measurements_v1",inventory=ref,blend=plan["blend"],units="mm",
                   reviewer=author,blockers=[],decision="pass",
                   interfaces={k:dict(parts=sides, complete_range=True,extrema="test extrema",measurement=proof,
                                     min=1.1,max=1.6) for k in interfaces})
        plan["engineering"]["rights"]=dict(status="cleared",proof=proof,scope="synthetic test")
        primary = plan["look"]
        primary.update(equivalence_basis="reference construction only",differences="整体参照中可见船艉和整组桨叶，首镜仅取轴系和桨毂附近")
        primary["rights"].update(proof=proof,research_only=True)
        second = dict(primary,**self.image(7),source="second reference")
        ids = ["primary","other"]
        plan["original"]=dict(label=scope,inventory=ref,fit=self.ref("fit.json",fit),same_unit_claim=False,
                              differences="different assembly",photos=dict(primary=primary,other=second),
                              comparisons={k:dict(photos=ids,difference="different "+k) for k in targets})
        review.update(same_unit_claim=False,target_checks={k: dict(photos=ids,decision="pass",defects=[],
                      full="native full "+k,phone="phone sample "+k) for k in targets})
        review["checks"]["silhouette"].update(full="船艉局部可见桨毂套在轴端，近处桨叶自然遮住一部分后叶",
                                               phone="缩小后仍能从船艉和桨轴认出整组螺旋桨")
        def rebind():
            review["plan"]=self.ref("plan.json",plan)
            receipt = f.stills([(1,review["frame"])],review["plan"])
            review["stills"]=self.ref("first.json",receipt)
            self.ref("host-review.json",review)

        rebind()
        gate.host_review(f.host_file)
        for change in ({"same_unit_claim":True}, {"comparisons":{}}, {"photos":{"primary":primary}}):
            original = plan["original"]
            plan["original"]=dict(original,**change)
            rebind()
            with self.assertRaises(gate.INVALID):
                gate.host_review(f.host_file)
            plan["original"]=original
        f.g1["design"]["host_reference"]["named_variant"]=True
        plan.update(f.g1_refs())
        rebind()
        with self.assertRaisesRegex(ValueError,"commissioned identity"):
            gate.host_review(f.host_file)
        f.g1["design"]["host_reference"]["named_variant"]=False
        plan.update(f.g1_refs())
        plan["original"]["fit"]=self.ref("fit.json", dict(fit, formal_evidence=False, stage="G1-A"))
        rebind()
        with self.assertRaisesRegex(ValueError, "experimental"):
            gate.host_review(f.host_file)
        fit["interfaces"]["clearance"]["min"]=-1
        plan["original"]["fit"]=self.ref("fit.json",fit)
        rebind()
        with self.assertRaisesRegex(ValueError,"outside documented"):
            gate.host_review(f.host_file)

    def test_surface_study_is_isolated(self):
        proof = self.ref("proof.txt", b"fixture")
        blend = self.ref("fixture.blend", b"synthetic study")
        raw = colab_cli.evaluate_industrial_audit(dict(frame=6, mesh_object_count=1,
            evaluated_triangle_count=60000, meshes=[dict(name="face", polygon_count=25, triangle_count=40,
                                                         smooth_face_ratio=0)]))
        audit = self.ref("audit.json",dict(raw,blend=blend,strict=True))
        spec = dict(instance="face", form="plane", span=[0,10], minimum_segments=1, tolerance_mm=.01,
                    normal_tolerance_deg=1, drawing_location="drawing sheet A", drawing=proof)
        inv = self.ref("inv.json", dict(kind="design_sections_v1", author="engineer", independent_of_model=True,
                                      sections=dict(front=spec)))
        measured = dict(instance="face", visible=True, complete_section=True, points_mm=[[0,0],[10,0]],
                        corner_normals=[[[0,1],[0,1]]], uncertainty_mm=0, normal_uncertainty_deg=0,
                        geometry=proof, edge_evidence=proof, thickness_support=proof, assembly_travel=proof)
        obs = dict(kind="measured_sections_v1", producer="artist", frame=6, blend_sha256=blend["sha256"],
                   units="mm", inventory=inv, audit=audit, evaluated=True, full_inventory=True,
                   sections=dict(front=measured))
        def write():
            observations = self.ref("obs.json",obs)
            review = self.ref("review.json",dict(kind="section_impact_v1",reviewer="critic",observations=observations,
                frame=6,image=self.image(2),camera_and_output="fixture phone crop",
                sections=dict(front=dict(impact="visible_defect",observation="specular seam"))))
            self.ref("study.json",dict(kind="surface_study_request_v1", inventory=inv, observations=observations,
                                       visual_review=review, audit=audit, blend=blend))
            return surface_study.study(self.root/"study.json")
        result = write()
        self.assertTrue(result["unresolved_warnings"])
        self.assertEqual(result["observations"]["front"]["impact"], "visible_defect")
        self.assertNotIn("strict_passed",result)
        with self.assertRaises(gate.INVALID):
            gate.audit_contract(result)
        measured["visible"] = False
        with self.assertRaisesRegex(ValueError, "hidden"):
            write()

    def test_trial_and_mixed_audit_block_actual_plan(self):
        f = test_visual_gate.VisualGateTests()
        f.root, f.file, f.scene = self.root, self.root/"review.json", self.root/"test.blend"
        self.addCleanup(f.doCleanups)
        f.scene.write_bytes(b"synthetic")
        f.packet()
        plan = gate.read(self.root/"plan.json")
        audit = gate.read(self.root/"audit.json")
        for extra in (dict(kind="surface_study_only_v1"), dict(kind="prototype_display_only"),
                      dict(schema_version=3), dict(passed=False),
                      dict(blocking_issues=[{"code": "unpacked_external_images"}])):
            plan["audit"] = self.ref("audit.json", dict(audit, **extra))
            self.ref("plan.json", plan)
            with self.assertRaises(gate.INVALID):
                gate.plan(self.root / "plan.json")
        # 2.9.0: heuristic warnings alone (with passed=True and blocking_issues=[]) stay advisory.
        plan["audit"] = self.ref("audit.json", dict(audit, warnings=[{"code": "low_poly_scene"}], strict_passed=False))
        self.ref("plan.json", plan)
        gate.plan(self.root / "plan.json")

    def test_revision_cannot_drop_coherence(self):
        import story_gate
        with self.assertRaisesRegex(ValueError,"full_text_bare_read"):
            story_gate._check_discourse(dict(review_mode="scoped_revision"),{})
        result = story_gate.deduplicate_suggestions([dict(severity="P3",issue="optional warmth")])
        self.assertFalse(result["batched_by_owner"])

    def test_prototype(self):
        def block(name, data=b""):
            return name.ljust(4, b"\0") + len(data).to_bytes(4, "little") + bytes(16) + data
        with self.assertRaisesRegex(ValueError, "uncompressed"):
            prototype.native_scene(gate.evidence(self.root, self.ref("fake.blend", b"BLENDER")))
        blend = self.ref("scene.blend", b"BLENDER-v450" + b"".join(block(k, bytes(8)) for k in
            (b"SC", b"CA", b"ME")) + block(b"DNA1", b"SDNANAME" + bytes(8)) + block(b"ENDB"))
        scope = dict(episode="test", revision="v1", shot="s", blend_sha256=blend["sha256"],
                     start=1, end=1, fps=24, width=64, height=64, samples=2, mode="still",
                     route="controlled_3d", node="local")
        proof = self.ref("proof.txt", b"fixture")
        rights = dict(proof=proof, rights_scope="synthetic only")
        auth = dict(kind="prototype_authority_v1", scope=scope, basis="authorized_owned",
                    active=True, revoked=False, local_test=True, private_creator_display=True,
                    assets=[dict(**rights, **blend, cleared=True)], **rights)
        check = dict(scope=scope, reviewer="fixture independent", decision="pass", blockers=[], proof=proof)
        audit = colab_cli.evaluate_industrial_audit(dict(frame=1, mesh_object_count=1,
                evaluated_triangle_count=70000, camera_staging=dict(frame_start=1,frame_end=10,fps=24,
                hard_cut_count=0, hard_cut_times_s=[])))
        req = dict(kind="prototype_request_v1", scope=scope, question="Is contact visible?",
                   producer="fixture producer", blend=blend, unreviewed=["wheel readability in playback", "full film"],
                   authorization=self.ref("authority.json",auth),
                   science=self.ref("science.json", dict(check, kind="prototype_science_v1",
                        mechanism="shaft coupling", limits="static alignment")),
                   engineering=self.ref("fit.json", dict(check, kind="prototype_engineering_v1",
                        native_geometry="fixture mesh", assembly="key engagement", clearance="fixture gap",
                        visibility="line of sight checked, wheel readability pending capture", motion_range="still only")),
                   audit=self.ref("screen.json",dict(audit, strict=True, blend=blend)))
        def motion(cut):
            clip = dict(scope, mode="clip", end=3)
            trial = dict(req, scope=clip)
            for key in ("authorization", "science", "engineering"):
                trial[key] = self.ref(key+"-clip.json", dict(gate.read(self.root/req[key]["file"]),scope=clip))
            screen = gate.read(self.root/"screen.json")
            screen["summary"]["camera_staging"].update(hard_cut_count=1,hard_cut_times_s=[cut],shot_count=2)
            trial["audit"] = self.ref("motion.json",screen)
            self.ref("trial.json",trial)
            return prototype.permit(self.root/"trial.json")
        motion(3/24)
        for cut in (1/24, .08):
            with self.assertRaisesRegex(ValueError,"crossed hard cut"):
                motion(cut)
        request = self.ref("request.json",req)
        def display(frame, raw=b"Blender 4.5\nSaved: '1.png'\n"):
            frames = [dict(frame, frame=1)]
            common = dict(scope=scope, request_sha256=request["sha256"], engine="CYCLES",
                          camera="Camera", blender_build="fixture 4.5", frames=frames)
            log = self.ref("local.json", dict(common, kind="prototype_local_log_v1", device="CPU",
                           hard_cut_frames=[], single_shot_checked=True, stdout=self.ref("native.log", raw)))
            capture = self.ref("capture.json", dict(common, kind="prototype_blender_capture_v1",
                     native_camera=True, sequencer=False, compositor=False, returncode=0, log=log, media=frame))
            inspect = self.ref("inspect.json",dict(kind="prototype_inspection_v1", scope=scope, reviewer="fixture reviewer",
                    capture_sha256=capture["sha256"], native_scene_inspected=True, media_inspected=True,
                    native_log_inspected=True, blockers=[],display_safe=True,observation="synthetic sample only"))
            self.ref("display.json", dict(kind="prototype_display_v1", request=request, capture=capture, inspection=inspect))
            return prototype.present(self.root/"display.json")

        with self.assertRaisesRegex(ValueError, "console"):
            display(self.image(1), b"generic text")
        a = Image.new("RGB", (64, 64), "white")
        a.putpixel((1, 0), (0, 0, 0))
        a.save(self.root/"1.png", save_all=True, append_images=[Image.new("RGB", a.size, "red")])
        with self.assertRaisesRegex(ValueError, "single decoded"):
            display(self.ref("1.png"))
        result = display(self.image(1))
        self.assertFalse(result["formal_evidence"])
        self.assertTrue(check_episode.check(result, self.root, "G1")[0])
        with self.assertRaises(ValueError):
            picture_guard.assert_reviewable(result, "roughcut")
        packet = gate.read(self.root/"display.json")
        for key in ("request", "inspection", "capture"):
            with self.subTest(link=key), self.assertRaisesRegex(ValueError, "revoked"):
                self.ref("bad-show.json", dict(packet, **{key: dict(packet[key], revoked=True)}))
                prototype.present(self.root/"bad-show.json")
        self.ref("bad-show.json", dict(packet, inspection=dict(packet["inspection"], media_inspected=False)))
        with self.assertRaisesRegex(ValueError, "conflicting"):
            prototype.present(self.root/"bad-show.json")
        inspect = gate.read(self.root/"inspect.json")
        self.ref("bad-show.json", dict(packet, inspection=self.ref("revoked-check.json", dict(inspect, revoked=True))))
        with self.assertRaisesRegex(ValueError, "revoked"):
            prototype.present(self.root/"bad-show.json")
        original = request
        for key in ("authorization", "science", "engineering"):
            request = self.ref("rebound.json", dict(req, **{key: dict(req[key], revoked=True)}))
            with self.subTest(link=key), self.assertRaisesRegex(ValueError, "revoked"):
                prototype.permit(self.root/"rebound.json")
            with self.subTest(link=key), self.assertRaisesRegex(ValueError, "revoked"):
                display(self.image(1))
        request = original
        self.assertFalse(display(self.image(1))["formal_evidence"])
        failed = dict(gate.read(self.root/"fit.json"), blockers=["trajectory intersects the working plate"])
        for bad in (dict(scope=dict(scope,node="cloud")),dict(unreviewed=[]),dict(approval={}),
                    dict(engineering=self.ref("blocked-fit.json", failed)),
                    dict(authorization=self.ref("proof-veto.json", dict(auth, proof=dict(proof, revoked=True)))),
                    dict(authorization=dict(req["authorization"], status="revoked")),
                    dict(authorization=self.ref("revoked.json",dict(auth, revoked=True))),
                    dict(authorization=self.ref("missing.json", dict(auth, active=False)))):
            self.ref("bad.json",dict(req,**bad))
            with self.assertRaises(gate.INVALID):
                prototype.permit(self.root/"bad.json")
        self.ref("1.png", b"changed")
        with self.assertRaisesRegex(ValueError,"stale evidence"):
            prototype.present(self.root/"display.json")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires media tools")
    def test_trial_motion_order(self):
        frames = [gate.picture(gate.evidence(self.root, self.image(i))) for i in range(3)]
        clip = self.root/"test.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-framerate", "24", "-i", str(self.root/"%d.png"),
                        "-c:v","libx264rgb","-crf","0","-pix_fmt","rgb24", str(clip)], check=True)
        s = dict(width=64,height=64,fps=24)
        prototype.verify_clip(clip, frames, s)
        with self.assertRaisesRegex(ValueError,"differs"):
            prototype.verify_clip(clip, frames[::-1], s)
