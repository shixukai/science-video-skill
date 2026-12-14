"""Isolated production-route and environment regressions; no actual user approval or media QA."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from cover_fixture import png, ref
from environment_fixture import grant
from scene_context_guard import (CAMERAS, COMPOSITE_OBSERVATIONS, composite_plan_sha256,
                                 validate_composite_review, validate_scene_context)
from stage_checks import Checks, context_sha256


class LayeredEnvironmentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.reset()

    def reset(self, route="google_flow", camera="perspective_move"):
        model, real = route == "controlled_3d", route == "local_realistic"
        assets = []
        for i, name in enumerate(("near", "far", "subject", "preview")):
            png(self.root / (name + ".png"), 64, 36, (40+i, 100, 200))
            if name != "preview":
                assets.append(dict(id=name, kind="graphic", **ref(self.root, name + ".png")))
        if model:
            (self.root / "fixture.obj").write_text("v 0 0 0\nv 0 1 0\nv 1 0 0\nf 1 2 3\n")
            assets[-1].update(kind="model_3d", **ref(self.root, "fixture.obj"))
        else:
            assets[-1].update(kind="real_capture" if real else "ai_generated")
        realism = dict(medium="three_d" if model else "authentic_recording" if real else "ai_realistic",
                       role="main", source_asset_id="subject")
        self.shot = dict(id="A", asset_ids=["subject", "near", "far"],
                         shotbook=dict(start=0, end=2, subject="fixture wheel", action="rolls", realism=realism))
        self.row = dict(mode="layered", model_objects=["subject"] if model else [],
                        subject_assets=[] if model else ["subject"], plate_layers=["near", "far"],
                        depth_plan=dict(camera=camera, check="Verify rail crossing the painted joint",
                                        layers={"near": "contact rail at axle", "far": "distant station wall"}),
                        shared_landmarks="painted joint and rail", editorial_function="Track rolling direction")
        self.bg = dict(use=True, reason="The rail fixes travel direction", shot_scope="A",
                       source="synthetic layers", treatment="separate set passes",
                       depth_and_occlusion="wheel between rail and station",
                       visible_environment="station floor", composite_shots={"A": self.row})
        self.d = dict(episode_id="fixture", assets=assets, shots=[self.shot],
                      topic_alignment=dict(opening=dict(hook=dict(host_relation="standalone"))),
                      design=dict(production_route=route, cinematic_2d_background=self.bg,
                                  scene_context=dict(setting="station", activity="boarding", why_here="train stop")))
        self.bg["review"] = dict(status="pass", shot_id="A", frame=ref(self.root, "preview.png"),
                                 layers={"near": "rail below axle", "far": "wall beyond wheel"},
                                 observation="synthetic station", plan_sha256=composite_plan_sha256(self.d, ["A"]))

    def errors(self, phase="stills"):
        c = Checks(self.d, self.root)
        validate_scene_context(c, phase=phase, inspect_frames=phase != "stills")
        return " | ".join(c.errors)

    def native(self):
        self.bg.update(use=False, composite_shots={})
        self.shot["asset_ids"] = ["subject"]

    def test_real_recording_flow_and_real_geometry_each_accept_distinct_environment_layers(self):
        for route in ("controlled_3d", "local_realistic", "google_flow"):
            for camera in CAMERAS:
                with self.subTest(route=route, camera=camera):
                    self.reset(route, camera)
                    self.assertFalse(self.errors("episode"))

    def test_no_route_or_2d_relabel_cannot_hide_absent_background(self):
        for modality in ("pure_2d", "real_footage", "ai_generated", "controlled_3d"):
            self.d["design"] = {}
            self.shot["modality"] = modality
            self.assertIn("cinematic_2d_background", self.errors())

    def test_no_decoration_subject_or_aliases_can_replace_a_depth_plane(self):
        self.row["plate_layers"] = ["near"]
        self.assertIn("at least two", self.errors())
        self.reset()
        self.row["subject_assets"] = ["far"]
        self.assertIn("subject_assets", self.errors())
        self.reset()
        self.row["depth_plan"]["layers"]["far"] = self.row["depth_plan"]["layers"]["near"]
        self.assertIn("near-to-far", self.errors())
        self.reset()
        self.d["assets"][1].update(ref(self.root, "near.png"))
        self.assertIn("duplicate object/layer source", self.errors())
        self.reset()
        self.row["asset_bindings"] = {key: dict(asset_id="near", path="/" + key) for key in ("near", "far")}
        self.shot["asset_ids"].remove("far")
        self.assertIn("invented scene paths", self.errors())

    def test_default_binds_model_and_subject_separately(self):
        self.reset("controlled_3d")
        self.row["model_objects"] = []
        self.assertIn("model and plate identities", self.errors())
        self.reset("google_flow")
        self.d["assets"][-1]["kind"] = "graphic"
        self.assertIn("generated subject", self.errors())
        self.reset("local_realistic")
        self.shot["shotbook"]["realism"]["source_asset_id"] = "near"
        self.assertIn("keep the recording as subject", self.errors())

    def test_still_review_is_not_the_plan_and_cannot_survive_swapped_source(self):
        self.bg["review"]["layers"].pop("far")
        self.assertFalse(self.errors())
        self.assertIn("representative layer observations", self.errors("sample"))
        self.reset()
        self.d["assets"][0]["sha256"] = "e"*64
        self.assertIn("current plan binding", self.errors("sample"))

    def test_nonlayered_modes_require_explicit_selective_approval(self):
        for mode in ("flat", "panorama", "native", "plate_only"):
            with self.subTest(mode=mode):
                self.reset()
                self.row.update(mode=mode)
                if mode == "native":
                    self.row.update(plate_layers=[], subject_assets=[])
                if mode == "plate_only":
                    self.shot["shotbook"]["realism"]["role"] = "explanation"
                    self.shot["asset_ids"].remove("subject")
                    self.row["subject_assets"] = []
                if mode == "native":
                    self.native()
                self.assertIn("explicit user authorization", self.errors())
                grant(self.d, self.root)
                self.assertFalse(self.errors("episode"))

    def test_trial_does_not_approve_an_episode_and_stills_do_not_approve_motion(self):
        self.native()
        for limit in ("stills", "sample", "episode"):
            grant(self.d, self.root, through=limit)
            self.assertFalse(self.errors())
            self.assertEqual(bool(self.errors("sample")), limit == "stills")
            self.assertEqual(bool(self.errors("episode")), limit != "episode")
        self.bg["downgrades"] *= 2
        self.assertIn("non-overlapping", self.errors())

    def test_private_record_is_exact_and_independent_of_other_approvals(self):
        self.native()
        self.shot["shotbook"]["realism"]["exception"] = dict(scope="nonrealistic_full_frame_shot")
        self.assertIn("explicit user authorization", self.errors())
        grant(self.d, self.root)
        initial = self.bg["downgrades"][0]
        original = json.loads((self.root / initial["file"]).read_bytes())
        for key, bad in (("role", "producer"), ("verbatim", "pending"), ("decision", "approve_visuals"),
                         ("through", "any"), ("message_reference", ""), ("impact", ""), ("scope", {}), ("revoked", True)):
            with self.subTest(key=key):
                (self.root / "bad.json").write_text(json.dumps({**original, key: bad}))
                self.bg["downgrades"] = [ref(self.root, "bad.json")]
                self.assertIn("environment downgrade", self.errors())
        self.bg["downgrades"] = [initial]
        path = self.root / initial["file"]
        path.write_text('{"role":"producer",' + json.dumps(original)[1:])
        self.assertIn("hash stale", self.errors())
        self.bg["downgrades"] = [ref(self.root, path.name)]
        self.assertIn("unambiguous private JSON", self.errors())

    def test_approval_does_not_transfer_to_other_treatment_shot_route_or_episode(self):
        for edit in (lambda: self.d.update(episode_id="another"),
                     lambda: self.shot.update(id="B"),
                     lambda: self.d["design"].update(production_route="local_realistic"),
                     lambda: self.shot["shotbook"].update(start=0.25),
                     lambda: self.shot["shotbook"].update(framing="close"),
                     lambda: self.d["assets"][-1].update(sha256="b"*64),
                     lambda: self.bg.update(treatment="unrelated treatment"),
                     lambda: self.bg.update(reason="budget shortage")):
            self.reset()
            self.native()
            grant(self.d, self.root)
            self.assertFalse(self.errors())
            edit()
            self.assertIn("environment downgrade", self.errors())

    def test_sample_still_cannot_cross_scopes_or_require_an_unrendered_future_view(self):
        self.d["shots"].append(dict(self.shot, id="B", asset_ids=["subject"]))
        self.bg["composite_shots"]["B"] = dict(mode="native", model_objects=[], plate_layers=[])
        grant(self.d, self.root, through="sample")

        def sample(scope):
            c = Checks(self.d, self.root)
            validate_scene_context(c, inspect_frames=True, phase="sample", shot_ids=scope)
            return str(c.errors)

        self.assertEqual(sample(["A"]), "[]")
        self.assertIn("in scope", sample(["B"]))
        self.bg["review"] = dict(status="pass", shot_id="B", frame=ref(self.root, "subject.png"),
                                 observation="synthetic native shot with visible station")
        self.assertEqual(sample(["B"]), "[]")
        self.assertIn("layered shot in scope", sample(["A", "B"]))
        self.assertIn("layered shot in scope", self.errors("episode"))

    def test_shared_and_transitive_visual_sources_invalidate_only_matching_approval(self):
        self.native()
        self.d["assets"][-1]["origin"] = dict(inputs=[{"asset_id":"near"}])
        grant(self.d, self.root)
        self.d["assets"][1]["sha256"] = "a"*64  # Unused.
        self.assertFalse(self.errors())
        self.d["assets"][0]["sha256"] = "c"*64
        self.assertIn("stale or different", self.errors())
        grant(self.d, self.root)
        self.d["design"]["render_asset_ids"] = ["far"]
        self.assertIn("stale or different", self.errors())
        self.assertIn("unlisted visual input", self.errors())

    def test_mixed_timeline_cannot_skip_layered_shot_in_sample(self):
        self.shot["id"] = "A"
        self.d["shots"].append(dict(self.shot, id="B", asset_ids=["subject"]))
        self.bg["composite_shots"]["B"] = dict(mode="native", model_objects=[], plate_layers=[])
        self.assertIn("authorization for B", self.errors())
        grant(self.d, self.root)
        self.assertFalse(self.errors("sample"))
        c = Checks(self.d, self.root)
        validate_composite_review(c, "G3", ["B"], expanding=True)
        self.assertIn("reviewed layered environment", str(c.errors))

    def test_g1_and_roughcut_are_bound_to_the_design_but_not_future_findings(self):
        for stage in ("G1", "G2"):
            before = context_sha256(self.d, stage)
            self.bg["review"]["observation"] += " updated"
            self.assertEqual(before, context_sha256(self.d, stage))
            self.bg["treatment"] += " changed"
            self.assertNotEqual(before, context_sha256(self.d, stage))

    def test_motion_evidence_covers_actual_depth_order_camera_and_disocclusion(self):
        for stage in ("G3", "G5"):
            self.reset()
            notes = dict(camera="perspective_move", layers={"near":"rail crosses wheel", "far":"station remains behind"},
                         first="contact below axle", worst="no hole at rail reveal", last="consistent exit edge")
            row = dict(shot_id="A", status="pass", issues=[], model_objects=[], subject_assets=["subject"],
                       plate_layers=["near", "far"], depth_review=notes,
                       observations={k: "synthetic " + k for k in COMPOSITE_OBSERVATIONS})
            record = dict(status="pass", actually_inspected=True, media_sha256="a"*64, reviewer="test reviewer",
                          plan_sha256=composite_plan_sha256(self.d, ["A"]), shots=[row], cuts=[])
            parent = dict(viewing=dict(sha256="a"*64, reviewer="test reviewer"), composite_review=record,
                          shot_intervals=[dict(shot_id="A", start=0)])
            self.d["qa"] = {"visual_frames": dict(parent, animation=parent)}
            def check():
                c = Checks(self.d, self.root)
                validate_composite_review(c, stage, ["A"], expanding=True)
                return c.errors
            self.assertFalse(check())
            for key in ("layers", "first", "worst", "last", "camera"):
                prior = notes.pop(key)
                self.assertTrue(check(), (stage, key))
                notes[key] = prior
            row["plate_layers"].reverse()
            self.assertIn("planned depth order", str(check()))
            row["plate_layers"].reverse()
            row.pop("subject_assets")
            self.assertIn("missing observed subject_assets", str(check()))
