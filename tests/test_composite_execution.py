"""Core E2E stage & composite execution blocking regressions; synthetic fixtures only."""
import copy
import json
import unittest
from unittest.mock import patch

import test_stage_checks as base
from stage_fixture import gates, refresh
import render_gate
import picture_guard
import visual_gate
from tests_story_fixture import fixture as story_fixture
from label_permission_guard import scope
from scene_context_guard import COMPOSITE_OBSERVATIONS, composite_plan_sha256

ENTRY_POINTS = ("G1", "sample", "G3", "full", "G5")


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

    def fixture_asset(self, asset, kind, name, content):
        if isinstance(content, bytes):
            (self.root / name).write_bytes(content)
        else:
            (self.root / name).write_text(content, encoding="utf-8")
        ref = self.ref(name)
        asset.update(kind=kind, **ref)
        asset["origin"].update(category="self_designed", output=ref)
        asset["catalog"].update(id="fixture-" + asset["id"].lower(), source_file=name, rendered_file=name,
                                sha256=ref["sha256"], rendered_sha256=ref["sha256"])
        asset["catalog"]["approval"]["asset_sha256"] = ref["sha256"]
        return ref

    def setUp(self):
        self.d = d = copy.deepcopy(self.base)
        story_fixture(self.root / d["narration"]["script_file"])
        self.enterContext(patch.object(picture_guard, "check_timeline", side_effect=self.synthetic_plan))
        self.enterContext(patch.object(picture_guard.Plan, "compare", return_value={"test_only": True}))
        parser = patch.object(visual_gate, "review", side_effect=visual_gate.read)
        parser.start()
        self.addCleanup(parser.stop)
        self.ids = [s["id"] for s in d["shots"]]
        self.model = next(a for a in d["assets"] if a["id"] == "A2")
        self.fixture_asset(self.model, "model_3d", "pivot.obj", "v 0 0 0\nv 0 1 0\nv 1 0 0\nf 1 2 3\n")
        plan = {sid: dict(mode="native", model_objects=[], plate_layers=[]) for sid in self.ids}
        shot = d["shots"][1]
        shot.update(modality="controlled_3d", asset_ids=["A2", "A1"])
        shot["shotbook"]["realism"].update(medium="three_d", renderer="three_d_engine",
                                           motion_kind="subject_motion", disclosure="synthetic")
        self.row = plan["SH2"] = dict(mode="flat", model_objects=["A2"], plate_layers=["A1"],
                                      shared_landmarks="bench seam", editorial_function="marks the pivot")
        frame = self.ref("synthetic-approved-cover.png")
        d["design"].update(
            host_reference=dict(scope="representative_class", subject="synthetic bench pivot", named_variant=False),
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
                shots=[dict(shot_id="SH2", model_objects=["A2"], plate_layers=["A1"], status="pass", issues=[],
                            observations={k: "Synthetic " + k for k in COMPOSITE_OBSERVATIONS})],
                cuts=[dict(from_shot=a["shot_id"], to_shot=b["shot_id"], at=b["start"], status="pass", issues=[],
                           before="synthetic bench seam", after="seam stays level")
                      for a, b in zip(timeline, timeline[1:])])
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
        self.rebind()

    def synthetic_plan(self, checks, phase, ids, spec):
        rows = [dict(shot_id=s["id"], start_frame=round(s["shotbook"]["start"] * 100),
                     end_frame=round(s["shotbook"]["end"] * 100)) for s in self.d["shots"] if s["id"] in ids]
        return picture_guard.Plan(dict(purpose="review", test_only=phase, fps=100, shots=rows), {}, [1], {})

    def rebind(self):
        d = self.d
        from environment_fixture import grant
        if "cinematic_2d_background" in d["design"]:
            d["design"]["cinematic_2d_background"]["visible_environment"] = "synthetic workbench"
            grant(d, self.root)
        final = d["qa"]["visual_frames"]
        for parent in (final["animation"], final):
            if "composite_review" in parent:
                parent["composite_review"]["plan_sha256"] = composite_plan_sha256(d, self.ids)

        def evidence(name, data):
            (self.root / name).write_text(json.dumps(data), encoding="utf-8")
            return self.ref(name)

        scene = evidence("synthetic-scene.json", {k: d.get(k) for k in ("episode_id", "design", "topic_alignment")})
        plan = evidence("synthetic-plan.json", {"g1_episode": scene})
        packet = dict(plan=plan, producer=d["brief"]["roles"]["producer"], shot_ids=self.ids)
        d["execution"]["visual_reviews"] = [evidence("synthetic-review.json", packet)]
        refresh(d)
        full = json.loads((self.root / d["execution"]["full_receipt"]["file"]).read_text())
        full["input_files"] = render_gate.input_snapshot(gates.Checks(d, self.root), self.ids, "full")
        self.sample = dict(full, phase="sample")
        rough = dict(full, phase="roughcut", roughcut_plan_sha256=render_gate.roughcut_plan_context(d))
        if picture_guard.required(d):
            for row in (rough, self.sample, full):
                row.update(picture_trace=self.synthetic_plan(None, row["phase"], self.ids, {}).trace,
                           picture_comparison={"test_only": True})
        self.receipt("roughcut", rough)
        self.receipt("sample", self.sample)
        full.update(sample_receipt=d["execution"]["sample_receipt"],
                    started_at="2026-01-01T00:00:00Z", completed_at="2026-01-01T00:00:00Z")
        self.receipt("full", full)

    def stage_errors(self, stage):
        if stage in ("sample", "full"):
            return render_gate.preflight(self.d, self.root, stage, self.ids)
        return self.errors(stage)

    def rejection(self, expected, stages=("G3", "G5", "full")):
        for stage in stages:
            with self.subTest(stage=stage):
                self.assertIn(expected, str(self.stage_errors(stage)))

    def setup_marker_scenario(self):
        first, second, _ = self.d["shots"]
        first.update(modality="controlled_3d", asset_ids=["A2", "A3", "A4"])
        first["shotbook"]["realism"] = copy.deepcopy(second["shotbook"]["realism"])
        second["asset_ids"] = ["A2", "P2"]
        self.plate = dict(copy.deepcopy(self.model), id="P2")
        src = self.fixture_asset(self.plate, "graphic", "marker.svg",
                                 '<svg xmlns="http://www.w3.org/2000/svg"><text x="2" y="25">A</text></svg>')
        self.d["assets"].append(self.plate)
        self.choice = self.d["design"]["cinematic_2d_background"]
        self.choice["use"] = False
        self.choice.pop("composite_shots", None)
        for view in (self.d["qa"]["visual_frames"]["animation"], self.d["qa"]["visual_frames"]):
            view.pop("composite_review", None)
        inv = self.d["presentation_text"]
        book = second["shotbook"]
        item = dict(id="mark", text="A", surface="frame", kind="auxiliary_text", representation="spatial_3d",
                    shot_ids=["SH2"], purposes=["mechanism"], necessity="Identify pivot", removal_loss="Lose center",
                    position="above pivot", time_range=[book["start"], book["end"]],
                    graphic_source=src, graphic_sha256=src["sha256"])
        quote = "Synthetic fixture only: marker A above pivot in SH2."
        (self.root / "fixture-consent.txt").write_text(quote, encoding="utf-8")
        item["user_approval"] = dict(scope=scope(item), user_message_ref="synthetic:1", user_quote=quote,
                                     evidence=self.ref("fixture-consent.txt"))
        inv["items"].append(item)
        inv["channels"]["frame"]["status"] = "present"
        for stage, review in self.d["qa"]["presentation_text"].items():
            evidence = json.loads((self.root / review["overlay_evidence"]["file"]).read_text())
            review["inventory_sha256"] = evidence["inventory_sha256"] = gates.digest(inv)
            review["channel_reviews"]["frame"]["item_ids"] = ["mark"]
            evidence["sources"].append(dict(id="glyph", kind="image", **src))
            evidence["observed"].append(dict(
                item_id="mark", source_ids=["glyph"], kind=item["kind"], shot_ids=["SH2"],
                representation="spatial_3d", spatial_review=dict(status="pass", observation="Synthetic pivot"),
                **scope(item)))
            name = f"fixture-{stage}-marker.json"
            (self.root / name).write_text(json.dumps(evidence))
            review["overlay_evidence"] = self.ref(name)

    def test_current_evidence_passes_each_entry_point(self):
        for stage in ENTRY_POINTS:
            with self.subTest(stage=stage):
                self.assertEqual(self.stage_errors(stage), [])

    def test_external_receipt_veto_propagates_through_stages(self):
        self.assertEqual(self.stage_errors("G2"), [])
        for phase, stages in (("roughcut", ("G2", "G3", "G5")), ("sample", ("G3", "full", "G5")),
                              ("full", ("G5",))):
            ref = self.d["execution"][phase + "_receipt"]
            prior = json.loads((self.root / ref["file"]).read_bytes())
            self.receipt(phase, dict(prior, formal_evidence=False, purpose="G1-A"))
            self.rejection("ineligible", stages)
            self.receipt(phase, prior)
        self.assertEqual(self.stage_errors("G5"), [])

    def test_missing_visual_review_blocks_sample_and_full(self):
        self.d["execution"].pop("visual_reviews")
        self.rejection("execution.visual_reviews required", ("sample", "G3", "full", "G5"))

    def test_removed_sample_receipt_blocks_expansion_and_final(self):
        self.d["execution"].pop("sample_receipt")
        self.rejection("sample render receipt")

    def test_reordered_guarded_sample_rejected(self):
        self.sample["shot_ids"].reverse()
        self.receipt("sample", self.sample)
        self.rejection("guarded render receipt shot order")

    def test_unbound_composite_input_rejected(self):
        self.sample["input_files"] = {}
        self.receipt("sample", self.sample)
        self.rejection("missing current composite input")

    def test_replaced_sample_receipt_after_full_render_rejected(self):
        self.receipt("sample", dict(self.sample, generation=2))
        self.rejection("different guarded sample receipt", ("G5",))

    def test_missing_final_cut_rejected(self):
        self.d["qa"]["visual_frames"]["composite_review"]["cuts"].pop()
        self.rejection("every cut", ("G5",))

    def test_native_mesh_and_marker_require_sample_receipt(self):
        self.setup_marker_scenario()
        self.rebind()
        self.assertEqual(self.errors("G3"), [])
        self.sample["input_files"].pop("marker.svg")
        self.receipt("sample", self.sample)
        self.rejection("sample receipt missing current composite input marker.svg")

    def test_guarded_render_writes_and_checks_only_in_scope_marker(self):
        self.setup_marker_scenario()
        name = "copy-adapter.py"
        (self.root / name).write_text('import shutil, sys\nshutil.copyfile("v.mp4", sys.argv[sys.argv.index("--output")+1])\n')
        self.d["execution"]["entrypoint"] = self.ref(name)
        episode = self.root / "fixture-episode.json"
        for phase, tag, ids in (("sample", "first", ["SH1"]), ("sample", "second", ["SH2"]), ("full", "all", self.ids)):
            with self.subTest(tag=tag):
                self.choice["review"]["shot_id"] = ids[0]
                self.rebind()
                episode.write_text(json.dumps(self.d), encoding="utf-8")
                code, row = render_gate.run_render(episode, phase, ids, tag + ".mp4", tag + ".json")
                self.assertEqual(code, 0, row.get("preflight_errors"))
                self.assertEqual(row["input_files"].get("marker.svg"), self.plate["sha256"] if "SH2" in ids else None)
                checks = gates.Checks(self.d, self.root)
                render_gate.validate_receipt(checks, self.ref(tag + ".json"), phase)
                self.assertEqual(checks.errors, [])


if __name__ == "__main__":
    unittest.main()
