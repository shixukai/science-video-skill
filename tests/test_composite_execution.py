"""Synthetic stage integration tests; no real production or review claims."""
import copy
import json
import unittest

import test_stage_checks as base
from stage_fixture import gates, refresh
import render_gate
from scene_context_guard import COMPOSITE_OBSERVATIONS, composite_plan_sha256


class CompositeExecutionTests(unittest.TestCase):
    setUpClass = classmethod(base.CanonicalStageTests.setUpClass.__func__)
    tearDownClass = classmethod(base.CanonicalStageTests.tearDownClass.__func__)
    errors = base.CanonicalStageTests.errors

    def ref(self, name):
        return dict(file=name, sha256=render_gate.file_hash(self.root / name))

    def receipt(self, phase, row):
        name = f"synthetic-{phase}.json"
        (self.root / name).write_text(json.dumps(row), encoding="utf-8")
        self.d["execution"][phase + "_receipt"] = self.ref(name)

    def setUp(self):
        self.d = d = copy.deepcopy(self.base)
        self.ids = [s["id"] for s in d["shots"]]
        plan = {sid: dict(mode="native", model_objects=[], plate_layers=[]) for sid in self.ids}
        shot = d["shots"][1]
        shot.update(modality="controlled_3d", asset_ids=["A2", "A1"])
        shot["shotbook"]["realism"].update(medium="three_d", renderer="three_d_engine",
                                           motion_kind="subject_motion", disclosure="synthetic")
        self.row = plan["SH2"] = dict(mode="flat", model_objects=["A2"], plate_layers=["A1"],
                                      shared_landmarks="bench seam", editorial_function="marks the pivot")
        frame = self.ref("synthetic-approved-cover.png")
        d["design"].update(
            cinematic_2d_background=dict(use=True, reason="synthetic bench", shot_scope="SH2",
                source="fixture only", treatment="flat plate", depth_and_occlusion="behind the arm",
                review=dict(status="pass", observation="Synthetic room", frame=frame), composite_shots=plan),
            approved_film_reference=dict(kind="initial_style_reference", reference_source="current_episode",
                reference=frame, actually_opened=True, selection_reason="fixture only", applicable_style="fixture only",
                observation="fixture only", reviewer="fixture", reviewed_at="2025-12-31T00:00:00Z"))
        final = d["qa"]["visual_frames"]
        animation = final["animation"]
        timeline = animation["shot_intervals"]
        animation["style_comparison"] = dict(status="pass", actually_compared=True, observation="synthetic only",
            sample_sha256=animation["viewing"]["sha256"], baseline_sha256=frame["sha256"])
        for parent in (animation, final):
            view = parent["viewing"]
            parent["composite_review"] = dict(
                status="pass", actually_inspected=True, reviewer=view["reviewer"], media_sha256=view["sha256"],
                plan_sha256=composite_plan_sha256(d, self.ids),
                shots=[dict(shot_id="SH2", model_objects=["A2"], plate_layers=["A1"], status="pass", issues=[],
                            observations={k: "Synthetic " + k for k in COMPOSITE_OBSERVATIONS})],
                cuts=[dict(from_shot=a["shot_id"], to_shot=b["shot_id"], at=b["start"], status="pass", issues=[],
                           before="synthetic bench seam", after="seam stays level")
                      for a, b in zip(timeline, timeline[1:])])
        # A declared 3D shot requires synchronized-caption evidence at every stage.
        caption = next(item for item in d["presentation_text"]["items"] if item["surface"] == "caption")
        caption["caption_role"] = "spoken_sync"
        for stage in ("G2", "G3", "G5"):
            review = d["qa"]["presentation_text"][stage]
            review["inventory_sha256"] = gates.digest(d["presentation_text"])
            review["channel_reviews"]["caption"]["caption_correspondence"] = dict(
                status="pass", item_ids=[caption["id"]], observation="synthetic caption only")
            overlay = json.loads((self.root / review["overlay_evidence"]["file"]).read_text())
            overlay["inventory_sha256"] = review["inventory_sha256"]
            overlay["observed"][0]["caption_role"] = caption["caption_role"]
            name = f"synthetic-{stage}-overlay.json"
            (self.root / name).write_text(json.dumps(overlay))
            review["overlay_evidence"] = self.ref(name)
        refresh(d)
        full = json.loads((self.root / d["execution"]["full_receipt"]["file"]).read_text())
        full["input_files"] = {"v.mp4": self.ref("v.mp4")["sha256"]}
        self.sample = dict(full, phase="sample")
        self.receipt("sample", self.sample)
        full.update(sample_receipt=d["execution"]["sample_receipt"],
                    started_at="2026-01-01T00:00:00Z", completed_at="2026-01-01T00:00:00Z")
        self.receipt("full", full)

    def rejection(self, expected, stages=("G3", "G5", "full")):
        for stage in stages:
            with self.subTest(stage=stage):
                errors = (render_gate.preflight(self.d, self.root, stage, self.ids)
                          if stage == "full" else self.errors(stage))
                self.assertIn(expected, str(errors))

    def test_current_evidence_passes_each_entry_point(self):
        for stage in ("G1", "G3", "G5"):
            with self.subTest(stage=stage):
                self.assertEqual(self.errors(stage), [])
        self.assertEqual(render_gate.preflight(self.d, self.root, "full", self.ids), [])

    def test_empty_inventory_does_not_turn_a_3d_main_into_an_insert(self):
        self.row.update(mode="plate_only", model_objects=[])
        self.rejection("non-3D explanation", ("G1", "G3", "G5", "full"))

    def test_removed_sample_receipt(self):
        self.d["execution"].pop("sample_receipt")
        self.rejection("sample render receipt")

    def test_reordered_guarded_sample(self):
        self.sample["shot_ids"].reverse()
        self.receipt("sample", self.sample)
        self.rejection("guarded render receipt shot order")

    def test_unbound_composite_input(self):
        self.sample["input_files"] = {}
        self.receipt("sample", self.sample)
        self.rejection("missing current composite input")

    def test_replaced_receipt_after_full_render(self):
        self.receipt("sample", dict(self.sample, generation=2))
        self.rejection("different guarded sample receipt", ("G5",))

    def test_missing_final_cut(self):
        self.d["qa"]["visual_frames"]["composite_review"]["cuts"].pop()
        self.rejection("every cut", ("G5",))
