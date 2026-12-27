"""Synthetic creator-handoff regressions. No production media, approval or cloud job."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import deliver_episode
import picture_guard as pictures
import render_gate
import stage_checks
import test_render_gate as fixture


def shot(name, start, end):
    return dict(id=name, modality="controlled_3d", asset_ids=["model"],
                shotbook=dict(start=start, end=end, realism=dict(medium="three_d", renderer="three_d_engine")))


def fake_source(checks, source, *, phase, fps, used_frames):
    return dict(input_files={"scene.blend": "a" * 64}, asset_id=source["asset_id"],
                first=min(used_frames), last=max(used_frames), images={}, video=None, fps=fps)


def timeline():
    return dict(schema_version=1, kind="native_picture_timeline", episode_id="demo", phase="roughcut",
                shots=[dict(shot_id="A", start_frame=0, end_frame=2),
                       dict(shot_id="B", start_frame=2, end_frame=4)],
                fps=10, frame_count=4, sources=[dict(id="take", asset_id="model", kind="colab_blender")],
                frames=[["take", v] for v in [12, 13, 25.25, 26]])


def save(root, name, content):
    path = root / name
    path.write_text(json.dumps(content), encoding="utf-8")
    return {"file": name, "sha256": render_gate.file_hash(path)}


class PictureTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.doc = timeline()
        self.data = dict(episode_id="demo", design=dict(production_route="controlled_3d"),
                         shots=[shot("A", 0, .2), shot("B", .2, .4)],
                         assets=[dict(id="model", kind="model_3d")], execution={})
        self.load = self.enterContext(patch("native_render_sources.load_source", side_effect=fake_source))

    def plan(self, phase="roughcut", *, ok=False):
        self.data["execution"]["picture_sources"] = {phase: dict(
            purpose="review", manifest=save(self.root, "m.json", self.doc))}
        c = stage_checks.Checks(self.data, self.root)
        plan = pictures.prepare(c, phase, ["A", "B"], allow_internal=True)
        self.assertEqual(bool(c.errors), not ok, c.errors)
        self.assertEqual(plan is not None, ok)
        return plan

    def test_phase_specific_positive_and_fractional_dependencies(self):
        for phase in ("roughcut", "sample", "full"):
            self.doc["phase"] = phase
            p = self.plan(phase, ok=True)
            self.assertEqual(p.trace["native_frames"], 4)
            self.assertEqual(self.load.call_args.kwargs["used_frames"], {12, 13, 25, 26})

    def test_native_zero_and_shared_model(self):
        self.data["design"]["render_asset_ids"] = ["model"]
        self.data["shots"][0]["asset_ids"] = []
        self.doc["frames"][0] = ["take", 0]
        self.plan(ok=True)
        self.assertIn(0, self.load.call_args.kwargs["used_frames"])

    def test_mixed_route_cannot_hide_a_frozen_3d_shot_as_ai(self):
        frozen = save(self.root, "g1.json", self.data)
        plan = save(self.root, "plan.json", dict(g1_episode=frozen))
        self.data["execution"]["visual_reviews"] = [save(self.root, "review.json", dict(plan=plan))]
        self.data["design"]["production_route"] = "local_realistic"
        s = self.data["shots"][0]
        s.update(asset_ids=[], modality="ai_generated")
        s["shotbook"]["realism"] = dict(medium="ai_realistic", renderer="video_model")
        self.doc["frames"][:2] = [None, None]
        with patch.object(pictures, "current_g1", return_value=None):
            self.plan()
        self.load.assert_not_called()

    def test_reject_bad_or_missing_picture_positions(self):
        for bad in (None, ["unlisted", 1], ["take", -1], ["take", True], ["take", float("nan")],
                    ["take", float("inf")], ["take", 12]):
            with self.subTest(position=bad):
                self.doc["frames"][1] = bad
                self.plan()
        self.load.assert_not_called()

    def test_incomplete_reordered_or_wrong_shot(self):
        for change in (lambda d: d["shots"].pop(), lambda d: d["shots"].reverse(),
                       lambda d: d["shots"][0].update(end_frame=3),
                       lambda d: d["shots"][1].update(start_frame=1),
                       lambda d: d["sources"][0].update(asset_id="another"),
                       lambda d: d["sources"].append(d["sources"][0]),
                       lambda d: d["frames"].pop(), lambda d: d.update(phase="full"),
                       lambda d: d.update(episode_id="another"), lambda d: d.update(fps=20),
                       lambda d: d.update(mode="internal_diagnostic")):
            self.doc = timeline()
            change(self.doc)
            self.plan()
        self.load.assert_not_called()

    def test_internal_diagnostic_and_legacy_never_clear_review(self):
        for field in (dict(mode="internal_diagnostic"), dict(for_delivery=False), dict(internal_only=True)):
            self.data["rough_example"] = field
            self.plan()
        self.data.pop("rough_example")
        self.data["execution"] = {"contract_version": 1}
        c = stage_checks.Checks(self.data, self.root)
        render_gate.validate_roughcut_execution(c)
        self.assertIn("picture provenance", str(c.errors))
        self.assertIn("roughcut receipt", str(c.errors))

    def test_legacy_unrecorded_non_native_roughcut_retains_only_its_original_scope(self):
        data = dict(execution=dict(contract_version=1))
        c = stage_checks.Checks(data, self.root)
        render_gate.validate_roughcut_execution(c)
        self.assertEqual(c.errors, [])
        data["execution"]["internal_only"] = True
        render_gate.validate_roughcut_execution(c)
        self.assertTrue(c.errors)

    def test_3d_subject_cannot_be_relabelled(self):
        for medium in ("pure_2d", "infographic", "static_pan", "graphic", "ai_realistic"):
            s = self.data["shots"][0]
            s["modality"] = "pure_2d"
            s["shotbook"]["realism"].update(medium=medium, renderer="raster_animation")
            self.plan()
        self.data["design"].clear()
        self.assertTrue(pictures.required(self.data))
        self.plan()

    def test_authorized_separate_insert_is_bound_to_exact_content(self):
        s = self.data["shots"][0]
        s.update(modality="pure_2d", asset_ids=[])
        self.doc["frames"][:2] = [None, None]
        permission = dict(scope="nonrealistic_full_frame_shot", reason="synthetic fixture only", shot_id="A")
        s["shotbook"]["realism"] = dict(medium="infographic", renderer="raster_animation", exception=permission)
        self.plan()
        proof = dict(scope="creator_review_and_output", approved=True, episode_id="demo", shot_id="A",
                     medium="infographic", shot_sha256=pictures.exception_scope(self.data, s),
                     authorization=save(self.root, "synthetic.json", {"fixture_only": True}))
        for bad in (dict(scope="internal_only"), dict(shot_id="B"), dict(episode_id="other"),
                    dict(approved=False), dict(shot_sha256="0"*64), dict(authorization={})):
            permission["user_evidence"] = save(self.root, "proof.json", dict(proof, **bad))
            self.plan()
        permission["user_evidence"] = save(self.root, "proof.json", proof)
        self.assertEqual(self.plan(ok=True).trace["native_frames"], 2)
        s["shotbook"]["action"] = "different action"
        self.plan()
        del s["shotbook"]["action"]
        save(self.root, "synthetic.json", {})
        self.plan()

    def test_whole_film_cannot_be_waived_by_a_single_3d_asset_or_unverified_receipt(self):
        self.plan(ok=True)
        self.load.side_effect = ValueError("not completed")
        self.plan()
        ref = self.data["execution"]["picture_sources"]["roughcut"]["manifest"]
        ref["sha256"] = "0"*64
        checks = stage_checks.Checks(self.data, self.root)
        self.assertIsNone(pictures.prepare(checks, "roughcut", ["A", "B"]))
        self.assertIn("hash stale", str(checks.errors))

    def test_review_pending_packaging_cannot_bypass_picture_checks(self):
        save(self.root, "episode.json", self.data)
        with self.assertRaisesRegex(ValueError, "picture provenance"):
            deliver_episode._check_picture_masters([self.root/"episode.json"], [self.root/"episode.json"], "controlled_3d")
        for route in ("", "controlled_3d"):
            for local in (False, True):
                with self.assertRaisesRegex(ValueError, "episode-json"):
                    deliver_episode._check_picture_masters([], [], route, local=local)
        with self.assertRaisesRegex(ValueError, "changed while staging"):
            deliver_episode._verify_picture_copy({self.root: "old"}, self.root, {"sha256": "new"})

    def test_unbound_feed_or_textless_cannot_be_staged_with_a_valid_master(self):
        packet = self.root / "packet.json"
        save(self.root, packet.name, self.data)
        video = self.root / "film.mp4"
        ref = save(self.root, video.name, "fixture")
        receipt = dict(shot_ids=["A","B"], output=ref)
        with patch("render_gate.validate_receipt", return_value=receipt):
            with self.assertRaisesRegex(ValueError, "matching feed_package"):
                deliver_episode._check_picture_masters([packet], [video], "controlled_3d", [video])
            with self.assertRaisesRegex(ValueError, "unverified textless"):
                deliver_episode._check_picture_masters([packet], [video], "controlled_3d", [], [video])
            save(self.root, "r.json", dict(tool="scripts/feed_package.py", schema_version=2,
                                           source_master=ref, output=ref))
            pins = deliver_episode._check_picture_masters([packet], [video], "controlled_3d", [video],
                                                         qa=[self.root / "r.json"])
            self.assertEqual(pins[video], ref["sha256"])
            save(self.root, "r.json", dict(tool="scripts/feed_package.py", schema_version=2,
                                          source_master=ref, output=ref, revoked=True))
            with self.assertRaisesRegex(ValueError, "revoked"):
                deliver_episode._check_picture_masters([packet], [video], "controlled_3d", [video],
                                                       qa=[self.root / "r.json"])


class HandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.RenderGateTests.setUpClass()

    @classmethod
    def tearDownClass(cls):
        fixture.RenderGateTests.tearDownClass()

    def setUp(self):
        self.f = fixture.RenderGateTests()
        self.f.setUp()
        self.addCleanup(self.f.tearDown)
        self.root, self.data = self.f.root, self.f.data
        self.data["design"]["production_route"] = "controlled_3d"
        self.ep = self.root / "episode.json"
        self.enterContext(patch.object(stage_checks, "check_stage", return_value=[]))
        # The synthetic copy adapter has no approved scene, scientific brief or real narration.
        self.enterContext(patch.object(render_gate, "validate_scene_context"))
        self.enterContext(patch("visual_gate.episode"))
        self.enterContext(patch.object(stage_checks, "validate_ready_voice_source"))

    def run_rough(self):
        self.f.save()
        code, row = render_gate.run_render(self.ep, "roughcut", ["SH1"], "out.mp4", "render.json")
        self.data["execution"]["roughcut_receipt"] = self.f.ref("render.json")
        self.f.save()
        return code, row

    def test_untraced_controlled_roughcut_never_calls_adapter(self):
        code, row = self.run_rough()
        self.assertEqual(code, 1)
        self.assertIn("picture provenance", str(row["preflight_errors"]))
        self.assertFalse((self.root / "invoked.json").exists())

    def test_private_render_cannot_be_presented_or_promoted(self):
        self.data["execution"]["picture_sources"] = {"roughcut": {"purpose": "internal_diagnostic"}}
        code, row = self.run_rough()
        self.assertEqual(code, 0, row)
        self.assertEqual(row["result"], "rendered_internal_only")
        with self.assertRaisesRegex(ValueError, "internal diagnostic"):
            render_gate.present_candidate(self.ep, "roughcut")
        self.data["execution"]["picture_sources"]["roughcut"]["purpose"] = "review"
        self.f.save()
        with self.assertRaises(ValueError):
            render_gate.present_candidate(self.ep, "roughcut")
        c = stage_checks.Checks(self.data, self.root)
        render_gate.validate_roughcut_execution(c)
        self.assertIn("picture provenance", str(c.errors))

    def candidate(self):
        s = self.data["shots"][0]
        s["modality"] = "controlled_3d"
        s["shotbook"].update(start=0, end=.5)
        s["shotbook"]["realism"].update(medium="three_d", renderer="three_d_engine",
                                         motion_kind="subject_motion", disclosure="synthetic")
        s["asset_ids"] = list(s.get("asset_ids", [])) + ["model"]
        self.data.setdefault("assets", []).append(dict(self.f.ref("baseline.mp4"), id="model", kind="model_3d"))
        doc = timeline()
        doc.update(episode_id="SYNTHETIC", frame_count=5, shots=[dict(shot_id="SH1",start_frame=0,end_frame=5)])
        doc["frames"].append(["take", 27])
        self.data["execution"]["picture_sources"] = {"roughcut": dict(
            purpose="review",manifest=save(self.root, "trace.json", doc))}
        self.enterContext(patch("native_render_sources.load_source", side_effect=fake_source))
        self.enterContext(patch("origin_guard.validate_origin"))
        self.enterContext(patch("origin_guard.references", return_value=[]))
        self.enterContext(patch("render_gate.composite_input_refs", return_value=[]))
        return self.enterContext(patch("picture_compare.verify_pictures", return_value={"fixture": True}))

    def test_same_external_receipt_contract_at_handoff_and_g2(self):
        self.candidate()
        code, receipt = self.run_rough()
        self.assertEqual(code, 0, receipt)
        self.data["qa"]["shotbook"] = dict(viewing=dict(receipt["output"], reviewed_at=render_gate.now()))

        def bind(body, **ref_markers):
            self.data["execution"]["roughcut_receipt"] = dict(save(self.root, "render.json", body), **ref_markers)
            self.f.save()
            checks = stage_checks.Checks(self.data, self.root)
            render_gate.validate_roughcut_execution(checks)
            return checks.errors

        historical = dict(receipt, history=[dict(revoked=True, purpose="G1-A")])
        self.assertEqual(bind(historical), [])
        self.assertEqual(render_gate.present_candidate(self.ep, "roughcut")["output"], receipt["output"])
        for change in (dict(formal_evidence=False, purpose="G1-A"), dict(revoked=True), dict(internal_only=True),
                       dict(for_delivery=False), dict(mode="internal_diagnostic"), dict(schema_version=True),
                       dict(returncode=False), dict(output_checks=["failed decode"]), dict(dry_run=True), dict(kind="prototype_display_only"),
                       dict(output=dict(receipt["output"], revoked=True))):
            with self.subTest(change=change):
                self.assertTrue(bind(dict(receipt, **change)))
                with self.assertRaises(ValueError):
                    render_gate.present_candidate(self.ep, "roughcut")
        self.assertTrue(bind(receipt, internal_only=True))
        with self.assertRaises(ValueError):
            render_gate.present_candidate(self.ep, "roughcut")
        self.data["execution"]["revoked"] = True
        self.assertTrue(bind(receipt))
        with self.assertRaises(ValueError):
            render_gate.present_candidate(self.ep, "roughcut")

    def test_review_rechecks_actual_output_and_dependencies(self):
        compare = self.candidate()
        code, row = self.run_rough()
        self.assertEqual(code, 0, row)
        self.assertEqual(render_gate.present_candidate(self.ep, "roughcut")["output"], row["output"])
        self.assertEqual(compare.call_count, 2)
        compare.side_effect = ValueError("2D substitution")
        with self.assertRaisesRegex(ValueError, "2D substitution"):
            render_gate.present_candidate(self.ep, "roughcut")
        compare.side_effect = None
        (self.root/"out.mp4").write_bytes(b"changed after review")
        with self.assertRaisesRegex(ValueError, "hash stale"):
            render_gate.present_candidate(self.ep, "roughcut")

    def test_substitution_after_preflight_gets_no_success_receipt(self):
        self.candidate().side_effect = ValueError("wrong decoded picture")
        code, row = self.run_rough()
        self.assertEqual(code, 2, row)
        self.assertEqual(row["result"], "render_failed")
        self.assertNotIn("output", row)
        self.assertIn("wrong decoded picture", row["error"])


if __name__ == "__main__":
    unittest.main()
