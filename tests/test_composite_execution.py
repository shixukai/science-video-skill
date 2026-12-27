"""Synthetic stage integration tests; no real production or review claims."""
import base64
import copy
import inspect
import json
from pathlib import Path
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch

import test_stage_checks as base
from stage_fixture import gates, refresh
import picture_guard
import render_gate
import visual_gate
from tests_story_fixture import fixture as story_fixture
import opening_hook
from model_source_guard import native_source
from label_permission_guard import scope
from scene_context_guard import COMPOSITE_OBSERVATIONS, composite_plan_sha256


ENTRY_POINTS = ("G1", "sample", "G3", "full", "G5")


def triangle_obj():
    """Known test fixture, not a project script loaded from disk."""
    vertices = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
    return "".join("v %s %s %s\n" % point for point in vertices) + "f 1 2 3\n"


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
        story_fixture(self.root / d["narration"]["script_file"])
        self.enterContext(patch.object(picture_guard, "check_timeline", side_effect=self.synthetic_plan))
        self.enterContext(patch.object(picture_guard.Plan, "compare", return_value={"test_only": True}))
        # Isolate the external review packet parser tested by test_visual_gate.
        # The episode must still validate scene identity, coverage and receipt hashes.
        parser = patch.object(visual_gate, "review", side_effect=visual_gate.read)
        parser.start()
        self.addCleanup(parser.stop)
        self.ids = [s["id"] for s in d["shots"]]
        # Do not let the generic fixture's single dummy video stand for both model and plate.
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
        self.rebind()

    def synthetic_plan(self, checks, phase, ids, spec):
        rows = [dict(shot_id=s["id"], start_frame=round(s["shotbook"]["start"] * 100),
                     end_frame=round(s["shotbook"]["end"] * 100)) for s in self.d["shots"] if s["id"] in ids]
        return picture_guard.Plan(dict(purpose="review", test_only=phase, fps=100, shots=rows), {}, [1], {})

    def rebind(self):
        # Recreate all bindings, so a failure cannot be blamed on stale fixture hashes.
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

        scene = evidence("synthetic-scene.json", {k: d.get(k) for k in
                         ("episode_id", "design", "topic_alignment")})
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

    def accepted(self):
        for stage in ENTRY_POINTS:
            with self.subTest(stage=stage):
                self.assertEqual(self.stage_errors(stage), [])

    def test_current_evidence_passes_each_entry_point(self):
        self.accepted()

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

    def test_missing_visual_review_blocks_sample(self):
        self.d["execution"].pop("visual_reviews")
        self.rejection("execution.visual_reviews required", ("sample", "G3", "full", "G5"))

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

    def two_hybrids(self):
        first, second, _ = self.d["shots"]
        first.update(modality="controlled_3d", asset_ids=["A2", "A1", "A3", "A4"])
        first["shotbook"]["realism"] = copy.deepcopy(second["shotbook"]["realism"])
        second["asset_ids"] = ["A2", "P2"]
        self.plate = dict(copy.deepcopy(self.model), id="P2")
        self.fixture_asset(self.plate, "graphic", "bench.svg",
                           '<svg xmlns="http://www.w3.org/2000/svg"><rect width="48" height="64"/></svg>')
        self.d["assets"].append(self.plate)
        self.choice = self.d["design"]["cinematic_2d_background"]
        self.choice["shot_scope"] = "SH1, SH2"
        self.choice["composite_shots"]["SH1"] = copy.deepcopy(self.row)
        self.row["plate_layers"] = ["P2"]
        final = self.d["qa"]["visual_frames"]
        self.views = (final["animation"], final)
        for view in self.views:
            shots = view["composite_review"]["shots"]
            shots.insert(0, dict(shots[0], shot_id="SH1"))
            shots[1]["plate_layers"] = ["P2"]

    def mark_second_native(self, *, disable=False):
        self.two_hybrids()
        # Keep P2 as an actual SH2 render input but omit it from the plan and both reviews.
        self.choice["shot_scope"] = "SH1"
        self.row.update(mode="native", plate_layers=[])
        for view in self.views:
            view["composite_review"]["shots"].pop()
            view["composite_review"]["cuts"].pop()  # SH2 -> SH3 is no longer claimed hybrid.
        if disable:
            self.d["shots"][0]["asset_ids"].remove("A1")
            self.choice["use"] = False
            del self.choice["composite_shots"]
            for view in self.views:
                del view["composite_review"]

    def marker(self, *, skip=None):
        # Replace the plate bytes with a separately scoped, visible one-letter graphic.
        src = self.fixture_asset(self.plate, "graphic", "marker.svg",
                                 '<svg xmlns="http://www.w3.org/2000/svg"><text x="2" y="25">A</text></svg>')
        inv = self.d["presentation_text"]
        book = self.d["shots"][1]["shotbook"]
        item = dict(id="mark", text="A", surface="frame", kind="auxiliary_text", representation="spatial_3d",
                    shot_ids=["SH2"], purposes=["mechanism"], necessity="Identify pivot", removal_loss="Lose center",
                    position="above pivot", time_range=[book["start"], book["end"]],
                    graphic_source=src, graphic_sha256=src["sha256"])
        quote = "Synthetic fixture only: marker A above pivot in SH2. Not actual user authorization."
        (self.root / "fixture-consent.txt").write_text(quote, encoding="utf-8")
        item["user_approval"] = dict(scope=scope(item), user_message_ref="synthetic:1", user_quote=quote,
                                     evidence=self.ref("fixture-consent.txt"))
        inv["items"].append(item)
        inv["channels"]["frame"]["status"] = "present"
        for stage, review in self.d["qa"]["presentation_text"].items():
            evidence = json.loads((self.root / review["overlay_evidence"]["file"]).read_text())
            review["inventory_sha256"] = evidence["inventory_sha256"] = gates.digest(inv)
            if stage != skip:
                review["channel_reviews"]["frame"]["item_ids"] = ["mark"]
                evidence["sources"].append(dict(id="glyph", kind="image", **src))
                evidence["observed"].append(dict(
                    item_id="mark", source_ids=["glyph"], kind=item["kind"], shot_ids=["SH2"],
                    representation="spatial_3d", spatial_review=dict(status="pass", observation="Synthetic pivot"),
                    **scope(item)))
            name = f"fixture-{stage}-marker.json"
            (self.root / name).write_text(json.dumps(evidence), encoding="utf-8")
            review["overlay_evidence"] = self.ref(name)

    def test_second_plate_cannot_disappear_behind_native_label(self):
        self.mark_second_native()
        self.rebind()
        self.rejection("unlisted visual input", ENTRY_POINTS)

    def test_flat_simulation_cannot_be_the_model_even_with_a_model_parent(self):
        self.fixture_asset(self.model, "simulation", "not-a-model.SVG",
                           '<svg xmlns="http://www.w3.org/2000/svg"><rect width="48" height="64"/></svg>')
        self.model["origin"]["category"] = "self_rendered"
        self.rebind()
        self.rejection("image cannot be a 3D model", ENTRY_POINTS)

    def test_no_model_role_accepts_untraced_video_or_renamed_mp4(self):
        # Remux without audio so this file is distinct from the fixture's plate.
        clip = self.root / "video-only.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.root / "v.mp4"),
                        "-map", "0:v:0", "-c:v", "copy", str(clip)], check=True)
        for kind, category, name in (("model_3d", "self_designed", "part.MP4"),
                                     ("model_3d", "self_rendered", "part.MP4"),
                                     ("simulation", "self_rendered", "part.MP4"),
                                     ("model_3d", "self_designed", "disguised.obj")):
            with self.subTest(kind=kind, category=category, name=name):
                self.fixture_asset(self.model, kind, name, clip.read_bytes())
                self.model["origin"].update(category=category, inputs=[])
                self.rebind()
                self.rejection("traceable native 3D source", ENTRY_POINTS)

    def test_only_a_current_mesh_can_pass_as_an_obj(self):
        for name, content in (
            ("empty", "# synthetic object without geometry\n"),
            ("flat", '<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"><rect width="10"/></svg>'),
            ("vertices", "v 0 0 0\nv 1 0 0\nv 0 1 0\n"),
            ("bad_indices", "v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 4\n"),
            ("degenerate", "v 0 0 0\nv 1 0 0\nv 2 0 0\nf 1 2 3\n"),
        ):
            with self.subTest(name=name):
                self.fixture_asset(self.model, "model_3d", name + ".obj", content)
                self.rebind()
                self.rejection("traceable native 3D source", ENTRY_POINTS)
        self.fixture_asset(self.model, "model_3d", "textured.OBJ",
                           "o Triangle\nv 0 0 0\nv 1 0 0\nv 0 1 0\nvn 0 0 1\nf -3//1 -2//1 -1//1\n")
        self.rebind()
        self.accepted()

    def test_future_mesh_at_plan_only(self):
        (self.root / self.model["file"]).unlink()
        self.assertEqual(self.errors("G1"), [])
        self.rejection("native 3D source", ("sample", "G3", "full", "G5"))

    def test_obj_material_library_must_bind_actual_model_relative_bytes_at_every_gate(self):
        folder = self.root / "paint"
        folder.mkdir(exist_ok=True)
        self.fixture_asset(self.model, "model_3d", "paint/panel.obj",
                           "mtllib finish.mtl\nusemtl Paint\n" + triangle_obj())
        library = folder / "finish.mtl"
        library.write_text("newmtl Paint\nKd 1 0 0\n")
        (self.root / "finish.mtl").write_bytes(library.read_bytes())
        origin = self.model["origin"]
        for deps in ([], [self.ref("finish.mtl")]):
            origin["dependencies"] = deps
            self.rebind()
            self.rejection("native 3D source", ENTRY_POINTS)
        name = "paint/finish.mtl"
        origin["dependencies"] = [self.ref(name)]
        self.rebind()
        self.accepted()
        original = opening_hook.hook_plan_sha256(self.d, self.root)
        origin["dependencies"][0]["file"] = "paint/./finish.mtl"
        self.assertEqual(original, opening_hook.hook_plan_sha256(self.d, self.root))
        self.require_in_receipts(name)
        library.write_text("newmtl Paint\nKd 0 0 1\n")
        self.rebind()
        self.rejection("native 3D source", ENTRY_POINTS)
        with self.assertRaises(ValueError):
            opening_hook.hook_plan_sha256(self.d, self.root)
        origin["dependencies"] = [self.ref(name)]
        self.rebind()
        self.accepted()
        self.assertNotEqual(original, opening_hook.hook_plan_sha256(self.d, self.root))
        library.unlink()
        self.rebind()
        self.rejection("native 3D source", ENTRY_POINTS)

    def test_obj_libraries_and_mtl_textures_are_checked_even_on_a_mesh_cache_hit(self):
        folder = self.root / "materials"
        folder.mkdir(exist_ok=True)
        (folder / "a.mtl").write_text("newmtl Paint\n# local\nmap_Kd -s 1 1 1 -t 1 2 3 -clamp on paint.png\n")
        (folder / "b.mtl").write_text("newmtl Metal\nKd .5 .5 .5\n")
        (folder / "red paint.MTL").write_text("newmtl Red\nKd 1 0 0\n")
        (folder / "paint.png").write_bytes((self.root / "synthetic-approved-cover.png").read_bytes())
        names = ["materials/a.mtl", "materials/b.mtl", "materials/red paint.MTL", "materials/paint.png"]
        content = ('# mtllib ignored.mtl\n\tmtllib materials/a.mtl\nmtllib materials/b.mtl\n'
                   'mtllib "materials/red paint.MTL"\nusemtl Paint\n' + triangle_obj())
        self.fixture_asset(self.model, "model_3d", "libraries.obj", content)
        origin = self.model["origin"]
        origin["dependencies"] = deps = [self.ref(name) for name in names]
        self.rebind()
        self.accepted()
        self.require_in_receipts(names[-1])
        checks = gates.Checks(self.d, self.root)
        self.assertTrue(native_source(checks, self.model, planning=False))
        for i, name in enumerate(names):
            with self.subTest(omitted=name):
                origin["dependencies"] = deps[:i] + deps[i + 1:]
                self.assertFalse(native_source(checks, self.model, planning=False))
        origin["dependencies"] = deps
        (folder / "paint.png").write_bytes(b"changed texture")
        self.assertFalse(native_source(checks, self.model, planning=False))

    def test_obj_ambiguous_unsafe_or_unparseable_references_fail_closed(self):
        (self.root / "good.mtl").write_text("newmtl Paint\nKd 0 1 0\n")
        (self.root / "bad.mtl").write_text("<svg/>")
        (self.root / "alias.png").write_text("newmtl Paint\nKd 1 0 0\n")
        origin = self.model["origin"]
        origin["dependencies"] = [self.ref(name) for name in ("good.mtl", "bad.mtl", "alias.png")]
        for declaration in ("mtllib", "mtllib good.mtl missing.mtl", 'mtllib "good.mtl', "mtllib bad.mtl",
                            "mtllib alias.png", "mtllib ../good.mtl", "mtllib //host/good.mtl",
                            "mtllib C:\\good.mtl", "mtllib https://example.invalid/good.mtl",
                            "mtllib good.mtl#other", "g name\rmtllib missing.mtl", "maplib good.mtl"):
            with self.subTest(declaration=declaration):
                self.fixture_asset(self.model, "model_3d", "unsafe.obj", declaration + "\n" + triangle_obj())
                self.assertFalse(native_source(gates.Checks(self.d, self.root), self.model, planning=False))

    def test_obj_and_texture_names_with_spaces_require_exact_unambiguous_files(self):
        folder = self.root / "spacing"
        folder.mkdir(exist_ok=True)
        (folder / "red paint.png").write_bytes((self.root / "synthetic-approved-cover.png").read_bytes())
        for style in ('"red paint.{}"', "red paint.{}"):
            with self.subTest(style=style):
                self.fixture_asset(self.model, "model_3d", "spacing/wall.obj",
                                   "mtllib " + style.format("mtl") + "\n" + triangle_obj())
                (folder / "red paint.mtl").write_text("newmtl Paint\nmap_Kd -o 1 " + style.format("png") + "\n")
                self.model["origin"]["dependencies"] = [self.ref("spacing/red paint." + ext) for ext in ("mtl", "png")]
                self.rebind()
                self.assertEqual(self.stage_errors("sample"), [])
        (folder / "paint.mtl").write_text("newmtl Other\nKd 1 1 0\n")
        self.rejection("native 3D source", ("G1", "sample"))

    def test_obj_importer_ambiguous_material_paths_block_every_gate_and_opening(self):
        folder = self.root / "portable"
        folder.mkdir(exist_ok=True)
        (folder / "red").mkdir(exist_ok=True)
        texture = (self.root / "synthetic-approved-cover.png").read_bytes()
        for path in ("paint.png", "red paint.png"):
            (folder / path).write_bytes(texture)
        # Alternate names actually consumed by Blender 4.3.2 instead of the declared files.
        for path in ("paint.png # note", "red/ paint.png"):
            (folder / path).write_bytes(b"untracked texture")
        (folder / "material.mtl    other.mtl").write_text("newmtl Paint\nKd 0 0 1\n")
        (folder / "other.mtl").write_text("newmtl Metal\nKd .5 .5 .5\n")
        for library, texture_path, declared in (
                ("material.mtl", '"paint.png" # note', "paint.png"),
                ("material.mtl", r"red\ paint.png", "red paint.png"),
                ("material.mtl \\\n other.mtl", "paint.png", "paint.png"),
                ("material.mtl other.mtl", "paint.png", "paint.png"),
                ("material.mtl", '"red\\\npaint.png"', "red paint.png"),
                ("material.mtl", '-t 1 2 "red paint.png"', "red paint.png")):
            with self.subTest(library=library, texture=texture_path):
                self.fixture_asset(self.model, "model_3d", "portable/panel.obj",
                                   "mtllib " + library + "\nusemtl Paint\n" + triangle_obj())
                (folder / "material.mtl").write_text("newmtl Paint\nmap_Kd " + texture_path + "\n")
                self.model["origin"]["dependencies"] = [self.ref("portable/" + name)
                                                        for name in ("material.mtl", "other.mtl", declared)]
                self.rebind()
                self.rejection("native 3D source", ENTRY_POINTS)
                with self.assertRaisesRegex(ValueError, "opening model"):
                    opening_hook.hook_plan_sha256(self.d, self.root)

    def test_obj_importer_cannot_resolve_a_different_material_than_the_declared_one(self):
        from fs_support import symlink_or_skip
        folder = self.root / "source"
        folder.mkdir(exist_ok=True)
        (folder / "paint.mtl").write_text("newmtl Paint\nKd 1 0 0\n")
        blue = "newmtl Paint\nKd 0 0 1\n"
        self.model["origin"]["dependencies"] = [self.ref("source/paint.mtl")]
        self.fixture_asset(self.model, "model_3d", "source/part.obj",
                           "mtllib paint.mtl # other.mtl\nusemtl Paint\n" + triangle_obj())
        self.rebind()
        self.rejection("native 3D source", ("G1", "sample"))
        (folder / "paint.mtl # other.mtl").write_text(blue)
        self.rejection("native 3D source", ("G1", "sample"))
        self.fixture_asset(self.model, "model_3d", "source/part.obj",
                           "mtllib paint.mtl\nusemtl Paint\n" + triangle_obj())
        (self.root / "paint.mtl").write_text(blue)
        symlink_or_skip(self, self.root / "linked.obj", folder / "part.obj")
        self.model.update(self.ref("linked.obj"))
        self.rebind()
        self.rejection("native 3D source", ("G1", "sample"))

    def test_import_record_does_not_hide_late_obj_library_or_implicit_sidecar(self):
        source = self.fixture_asset(self.model, "model_3d", "large.obj",
            triangle_obj() + "#\n" * 33000 + "mtllib late.mtl\n")
        (self.root / "late.mtl").write_text("newmtl Late\nKd 0 0 1\n")
        origin = self.model["origin"]
        record = dict(kind="geometry_import", schema_version=1, status="pass", source=source,
                      importer="synthetic only", importer_version="1", mesh_count=1, vertex_count=3, face_count=1)
        with patch("model_source_guard.OBJ_LIMIT", 65536):
            self.import_record(record)
            self.rejection("native 3D source", ("G1",))
            origin["dependencies"] = record["dependencies"] = [self.ref("late.mtl")]
            self.import_record(record)
            self.assertEqual(self.errors("G1"), [])
            (self.root / "large.mtl").write_text("newmtl Default\nKd 1 1 1\n")
            self.rejection("native 3D source", ("G1",))
            origin["dependencies"].append(self.ref("large.mtl"))
            self.import_record(record)
            self.assertEqual(self.errors("G1"), [])

    def test_obj_face_continuations_are_bounded_logical_lines(self):
        prefix = triangle_obj().replace("f 1 2 3\n", "f 1 2 \\\n")
        for tail in ("", " " * 65530 + "3\n", "3\nf 1 2 3 \\\n"):
            self.fixture_asset(self.model, "model_3d", "continued.obj", prefix + tail)
            self.rebind()
            self.rejection("native 3D source", ("G1",))
        self.fixture_asset(self.model, "model_3d", "continued.obj", prefix + "3\n")
        self.rebind()
        self.accepted()

    def imported_mesh(self):
        source = self.fixture_asset(self.model, "model_3d", "pivot.ply",
            "ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\n"
            "element face 1\nproperty list uchar int vertex_indices\nend_header\n0 0 0\n0 1 0\n1 0 0\n3 0 1 2\n")
        return dict(kind="geometry_import", schema_version=1, status="pass", source=source,
                    importer="synthetic test only", importer_version="fixture-1",
                    mesh_count=1, vertex_count=3, face_count=1)

    def import_record(self, row):
        name = "fixture-import.json"
        (self.root / name).write_text(json.dumps(row), encoding="utf-8")
        self.model["origin"]["geometry_import"] = self.ref(name)
        self.rebind()

    def test_opaque_model_requires_current_hash_bound_import(self):
        record = self.imported_mesh()
        self.rebind()
        self.rejection("native 3D source", ENTRY_POINTS)
        self.import_record(record)
        self.assertEqual(self.sample["input_files"].get("fixture-import.json"),
                         self.model["origin"]["geometry_import"]["sha256"])
        self.accepted()
        for bad in (dict(face_count=True), dict(vertex_count=2), dict(importer_version="TBD"),
                    dict(source=dict(record["source"], sha256="1"*64)), dict(status="failed")):
            with self.subTest(bad=bad):
                self.import_record(dict(record, **bad))
                self.rejection("native 3D source", ("G1",))
        self.import_record(record)
        (self.root / "fixture-import.json").write_text("{}", encoding="utf-8")
        self.rejection("native 3D source", ENTRY_POINTS)

    def require_in_receipts(self, name):
        self.rebind()
        full = json.loads((self.root / self.d["execution"]["full_receipt"]["file"]).read_text())
        for receipt in (full, self.sample):
            self.assertEqual(receipt["input_files"].pop(name), self.ref(name)["sha256"])
        self.receipt("full", full)
        self.rejection("full receipt missing current composite input " + name, ("G5",))
        full["input_files"][name] = self.ref(name)["sha256"]
        self.receipt("sample", self.sample)
        full["sample_receipt"] = self.d["execution"]["sample_receipt"]
        self.receipt("full", full)
        self.rejection("sample receipt missing current composite input " + name)

    def test_import_record_cannot_disappear_from_sample_or_full_receipts(self):
        self.import_record(self.imported_mesh())
        self.require_in_receipts("fixture-import.json")

    def gltf(self, *, binary=False, uri="triangle.bin"):
        # Core glTF triangle: one VEC3 position accessor. Only the bindings are under test.
        vertices = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
        buffer = dict(byteLength=len(vertices))
        if uri is not None:
            buffer["uri"] = ("data:application/octet-stream;base64," + base64.b64encode(vertices).decode()
                             if uri == "embedded" else uri)
        doc = dict(asset=dict(version="2.0"), buffers=[buffer],
                   bufferViews=[dict(buffer=0, byteLength=len(vertices))],
                   accessors=[dict(bufferView=0, componentType=5126, type="VEC3", count=3,
                                   min=[0, 0, 0], max=[1, 1, 0])],
                   meshes=[dict(primitives=[dict(attributes=dict(POSITION=0))])],
                   nodes=[dict(mesh=0)], scenes=[dict(nodes=[0])], scene=0)
        folder = self.root / "models"
        folder.mkdir(exist_ok=True)
        (folder / "triangle.bin").write_bytes(vertices)
        content = json.dumps(doc).encode()
        if binary:
            content += b" " * (-len(content) % 4)
            chunks = struct.pack("<I4s", len(content), b"JSON") + content
            if uri is None:
                chunks += struct.pack("<I4s", len(vertices), b"BIN\0") + vertices
            content = struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks
        name = "models/triangle." + ("glb" if binary else "gltf")
        source = self.fixture_asset(self.model, "model_3d", name, content)
        return dict(kind="geometry_import", schema_version=1, status="pass", source=source,
                    importer="synthetic test only", importer_version="fixture-1",
                    mesh_count=1, vertex_count=3, face_count=1)

    def test_embedded_gltf_and_glb_need_no_external_file(self):
        for binary, uri in ((False, "embedded"), (True, None)):
            with self.subTest(binary=binary):
                record = self.gltf(binary=binary, uri=uri)
                (self.root / "models/triangle.bin").unlink()
                self.import_record(record)
                self.accepted()

    def opening_sample(self, report_name="hook.json"):
        # Independent five-second technical fixture; the representative stage clip is shorter.
        from test_opening_hook import good_opening
        self.d["workflow_version"] = 3
        opening = self.d["topic_alignment"]["opening"]
        opening.update(good_opening())
        self.d["shots"][0]["shotbook"]["action"] = opening["hook"]["visual_event"]
        self.rebind()
        episode, video, path = (self.root / name for name in ("opening.json", "opening.mp4", report_name))
        episode.write_text(json.dumps(self.d), encoding="utf-8")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=size=1920x1080:rate=30:duration=5", "-f", "lavfi", "-i",
                        "sine=frequency=400:duration=5", "-c:v", "libx264", "-threads", "2",
                        "-preset", "ultrafast", "-crf", "35", "-c:a", "aac", str(video)], check=True)
        run = subprocess.run([sys.executable, str(Path(opening_hook.__file__)), "measure", str(video),
                              "--episode", str(episode), "--report", str(path)], capture_output=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        report = json.loads(path.read_text(encoding="utf-8"))
        report["cold_test"].update(status="pass", context="cold_view", method="normal_speed_continuous_av",
            actually_watched=True, actually_heard=True, would_stop=True, matches_selected_visual=True,
            distinct_candidate_events=True, **{k: "Synthetic software fixture, no actual perception"
              for k in ("reviewer", "review_task_id", "muted_at_1s", "muted_at_2s", "sound_at_2s",
                        "object_named", "tension_or_question", "candidate_comparison")})
        path.write_text(json.dumps(report), encoding="utf-8")
        self.d["qa"]["opening_hook"] = dict(sample=dict(status="pass", evidence=self.ref(path.name)))
        self.assertEqual(self.stage_errors("G3"), [])
        self.assertEqual(self.stage_errors("full"), [])
        return report["opening_plan_sha256"]

    def test_external_vertex_change_invalidates_cold_view_despite_fresh_render_receipts(self):
        record, name = self.gltf(), "models/triangle.bin"
        origin = self.model["origin"]
        origin["dependencies"] = record["dependencies"] = [self.ref(name)]
        self.import_record(record)
        old = self.opening_sample()
        # The same GLTF with the same [0,0,0]..[1,1,0] bounds, different third vertex.
        (self.root / name).write_bytes(struct.pack("<9f", 0, 0, 0, 1, 0, 0, 1, 1, 0))
        origin["dependencies"] = record["dependencies"] = [self.ref(name)]
        self.import_record(record)
        self.assertEqual(record["source"], self.ref("models/triangle.gltf"))
        self.assertEqual(self.sample["input_files"][name], self.ref(name)["sha256"])
        self.assertEqual(self.stage_errors("sample"), [])
        for stage in ("G3", "full"):
            with self.subTest(stage=stage):
                self.assertEqual(self.stage_errors(stage),
                    ["stage: opening hook sample: missing or stale opening plan; measure with --episode"])
        self.assertNotEqual(old, opening_hook.hook_plan_sha256(self.d, self.root))

    def test_opening_generation_inputs_invalidate_cold_view_despite_fresh_render_receipts(self):
        # The second shot is inside the five-second opening but not named in opening.shot_ids.
        origins = {"shot": self.d["shots"][1]["shotbook"]["origin"], "model": self.model["origin"],
                   "plate": next(a["origin"] for a in self.d["assets"] if a["id"] == "A1")}
        for owner, origin in origins.items():
            for key in ("entrypoint", "design"):
                name = f"{owner}-{key}.txt"
                (self.root / name).write_text("Synthetic opening input " + name)
                origin[key] = self.ref(name)
        old = self.opening_sample("origin-hook.json")
        for owner, origin in origins.items():
            for key in ("entrypoint", "design"):
                with self.subTest(owner=owner, key=key):
                    original = origin[key]
                    name = original["file"]
                    content = (self.root / name).read_bytes()
                    origin[key] = dict(original, file="./" + name)
                    self.assertEqual(opening_hook.hook_plan_sha256(self.d, self.root), old)
                    (self.root / name).write_bytes(content + b" changed")
                    with self.assertRaises(ValueError):
                        opening_hook.hook_plan_sha256(self.d, self.root)
                    origin[key] = self.ref(name)
                    self.rebind()
                    self.assertEqual(self.sample["input_files"][name], origin[key]["sha256"])
                    self.assertEqual(self.stage_errors("sample"), [])
                    for stage in ("G3", "full"):
                        self.assertEqual(self.stage_errors(stage),
                            ["stage: opening hook sample: missing or stale opening plan; measure with --episode"])
                    (self.root / name).write_bytes(content)
                    origin[key] = original
            version, origin["entry_version"] = origin["entry_version"], "synthetic-v2"
            self.assertNotEqual(old, opening_hook.hook_plan_sha256(self.d, self.root))
            origin["entry_version"] = version
        self.rebind()
        self.assertEqual(self.stage_errors("G3"), [])
        self.assertEqual(self.stage_errors("full"), [])

    def test_opening_ignores_tail_origins_and_unscoped_renderer_or_review(self):
        tail = dict(design=self.ref("synthetic-origin.txt"), entrypoint=self.ref("synthetic-origin.txt"))
        scene = dict(shots=[dict(id="first", asset_ids=["A2"], shotbook=dict(start=0, end=5)),
                            dict(id="later", asset_ids=["tail"], shotbook=dict(start=5, end=7, origin=tail))],
                     assets=[self.model, dict(id="tail", kind="graphic", origin=copy.deepcopy(tail))],
                     execution=dict(entrypoint=self.ref("synthetic-render-adapter.py")))
        old = opening_hook.hook_plan_sha256(scene, self.root)
        for origin in (tail, scene["assets"][-1]["origin"], scene["execution"]):
            origin.update(design=self.ref("script.txt"), entrypoint=self.ref("script.txt"), entry_version="changed")
        self.model["origin"]["review"] = self.ref("script.txt")
        self.assertEqual(old, opening_hook.hook_plan_sha256(scene, self.root))

    def test_opening_tracks_evaluated_mesh_and_driver_through_parents_but_not_tail(self):
        record = self.procedural()
        self.evaluation_record(record)
        origin = self.model["origin"]
        # Only a pre-rendered pass is directly visible. Its upstream driver supplies the model.
        render_pass = dict(id="PASS_1", kind="simulation", **self.ref("v.mp4"),
                           origin=dict(inputs=[dict(asset_id="A2")]))
        scene = dict(shots=[dict(id="first", asset_ids=["PASS_1"], shotbook=dict(start=0, end=5)),
                            dict(id="later", asset_ids=["tail"], shotbook=dict(start=5, end=7))],
                     assets=[render_pass, self.model, dict(id="tail", kind="model_3d", **self.ref("pivot.obj"),
                         origin=dict(dependencies=[self.ref("synthetic-approved-cover.png")]))])
        def fingerprint():
            return opening_hook.hook_plan_sha256(scene, self.root)
        old = fingerprint()
        scene["assets"][-1]["origin"]["dependencies"] = [self.ref("cover_3_4.png")]
        self.assertEqual(fingerprint(), old)
        (self.root / "evaluated.obj").write_text(triangle_obj().replace("v 0 1 0", "v 1 1 0"))
        with self.assertRaises(ValueError):
            fingerprint()  # Stale manifest, before the replacement evaluation.
        record["evaluated_geometry"] = origin["evaluated_geometry"] = self.ref("evaluated.obj")
        self.evaluation_record(record)
        self.assertEqual(self.stage_errors("sample"), [])
        self.assertNotEqual(fingerprint(), old)
        for key, name, content in (("entrypoint", "driver.py", "mesh = triangle()\n"),
                                   ("design", "geometry-plan.txt", "Changed synthetic design")):
            old = fingerprint()
            (self.root / name).write_text(content)
            record[key] = origin[key] = self.ref(name)
            self.evaluation_record(record)
            self.assertEqual(self.stage_errors("sample"), [])
            self.assertNotEqual(fingerprint(), old)
            (self.root / name).write_text("Changed without a matching record")
            with self.assertRaises(ValueError):
                fingerprint()
            (self.root / name).write_text(content)

    def test_external_geometry_must_be_current_and_bound_at_import(self):
        record = self.gltf(uri="tri%61ngle.bin")
        origin = self.model["origin"]
        name = "models/triangle.bin"
        self.import_record(record)
        self.rejection("native 3D source", ENTRY_POINTS)  # Omitted even though a matching file exists.
        origin["dependencies"] = [self.ref(name)]
        self.import_record(record)
        self.rejection("native 3D source", ("G1",))  # Importer attested only to the JSON.
        record["dependencies"] = list(origin["dependencies"])
        self.import_record(record)
        self.accepted()
        self.require_in_receipts(name)
        self.rebind()
        (self.root / name).write_bytes(b"x" * 36)
        self.rejection("native 3D source", ENTRY_POINTS)
        origin["dependencies"] = [self.ref(name)]
        self.rebind()
        self.rejection("native 3D source", ENTRY_POINTS)  # Updating the inventory cannot rebind an old import.
        (self.root / name).unlink()
        self.rejection("native 3D source", ENTRY_POINTS)

    def test_licensed_external_glb_resources_cannot_disappear_from_receipts(self):
        record = self.gltf(binary=True)
        name = "models/triangle.bin"
        record["dependencies"] = [self.ref(name)]
        self.model.update(usage="licensed_model_reuse", scientific_review=dict(status="pass"))
        self.model["rights"]["license_name"] = "Synthetic fixture only"
        self.model["origin"].update(category="licensed_3d_model", license_evidence=self.ref("synthetic-origin.txt"),
                                    dependencies=record["dependencies"])
        self.import_record(record)
        self.accepted()
        self.require_in_receipts(name)

    def test_declaring_an_unrelated_buffer_cannot_cover_a_missing_or_unsafe_uri(self):
        for uri in ("missing.bin", "https://example.invalid/triangle.bin", "file:triangle.bin",
                    "%2Fmodels/triangle.bin", "triangle.bin?old", "data:application/octet-stream;base64,AA=="):
            with self.subTest(uri=uri):
                record = self.gltf(uri=uri)
                record["dependencies"] = self.model["origin"]["dependencies"] = [self.ref("models/triangle.bin")]
                self.import_record(record)
                self.rejection("native 3D source", ("G1",))

    def procedural(self):
        driver = self.fixture_asset(self.model, "model_3d", "scene.py", inspect.getsource(triangle_obj))
        origin = self.model["origin"]
        origin.update(method="procedural_3d", entrypoint=driver)
        (self.root / "evaluated.obj").write_text(triangle_obj(), encoding="utf-8")
        origin["evaluated_geometry"] = self.ref("evaluated.obj")
        return dict(schema_version=1, kind="geometry_evaluation", status="pass", asset_id=self.model["id"],
                    source=driver, entrypoint=driver, entry_version=origin["entry_version"],
                    design=origin["design"], inputs=[], evaluator="synthetic fixture", evaluator_version="1",
                    evaluated_geometry=origin["evaluated_geometry"])

    def evaluation_record(self, row):
        name = "fixture-evaluation.json"
        (self.root / name).write_text(json.dumps(row), encoding="utf-8")
        self.model["origin"]["geometry_evaluation"] = self.ref(name)
        self.rebind()

    def test_inert_drivers_are_not_models_even_at_plan(self):
        for name, content in (("notes.py", '"""Just notes."""\n'), ("notes.json", '{"status":"pending"}'),
                              ("empty.py", "# empty driver\n"), ("empty.slang", "// void main() { return; }\n")):
            with self.subTest(name=name):
                driver = self.fixture_asset(self.model, "model_3d", name, content)
                self.model["origin"].update(method="procedural_3d", entrypoint=driver)
                self.rebind()
                self.rejection("traceable native 3D source", ENTRY_POINTS)

    def test_procedural_scene_requires_declared_source_and_current_design(self):
        driver = self.fixture_asset(self.model, "model_3d", "scene.py", inspect.getsource(triangle_obj))
        origin = self.model["origin"]
        self.rebind()
        self.rejection("traceable native 3D source", ("G1",))
        origin.update(method="procedural_3d", entrypoint=driver)
        self.rebind()
        self.assertEqual(self.errors("G1"), [])
        self.rejection("geometry_evaluation", ("sample", "G3", "full", "G5"))
        origin["design"] = dict(driver)
        self.rebind()
        self.rejection("traceable native 3D source", ("G1",))

    def test_procedural_evaluation_and_actual_output_are_both_receipt_inputs(self):
        self.evaluation_record(self.procedural())
        self.accepted()
        for name in ("scene.py", "evaluated.obj", "fixture-evaluation.json"):
            self.require_in_receipts(name)

    def test_evaluation_cannot_substitute_another_driver_version_design_or_mesh(self):
        record = self.procedural()
        for bad in (dict(entry_version="other"), dict(asset_id="OTHER"), dict(evaluator_version="TBD"),
                    dict(source=self.ref("pivot.obj")), dict(entrypoint=self.ref("pivot.obj")),
                    dict(design=self.ref("pivot.obj")), dict(inputs=[self.ref("pivot.obj")]),
                    dict(evaluated_geometry=self.ref("pivot.obj")), dict(status="pending")):
            with self.subTest(bad=bad):
                self.evaluation_record(dict(record, **bad))
                self.rejection("geometry_evaluation", ("G1",))
        self.evaluation_record(record)
        (self.root / "evaluated.obj").write_text("# no geometry\n", encoding="utf-8")
        self.rejection("geometry_evaluation", ENTRY_POINTS)
        record["evaluated_geometry"] = self.model["origin"]["evaluated_geometry"] = self.ref("evaluated.obj")
        self.evaluation_record(record)
        self.rejection("geometry_evaluation", ENTRY_POINTS)  # Current hashes, no actual mesh.

    def test_prerendered_model_needs_a_traceable_native_input(self):
        self.two_hybrids()
        sim = dict(copy.deepcopy(next(a for a in self.base["assets"] if a["id"] == "A2")), id="SIM")
        self.d["assets"].append(sim)
        self.d["shots"][1]["asset_ids"] = ["SIM", "P2"]
        self.row["model_objects"] = ["SIM"]
        for view in self.views:
            view["composite_review"]["shots"][1]["model_objects"] = ["SIM"]
        self.rebind()
        self.rejection("traceable native 3D source", ENTRY_POINTS)
        sim["origin"]["inputs"] = [dict(asset_id="A2", origin_category="self_designed", **self.ref("pivot.obj"))]
        for kind in ("simulation", "model_3d"):
            with self.subTest(kind=kind):
                sim["kind"] = kind
                self.rebind()
                self.accepted()

    def test_prerendered_simulation_receipt_needs_upstream_model_and_import(self):
        self.import_record(self.imported_mesh())
        sim = dict(copy.deepcopy(next(a for a in self.base["assets"] if a["id"] == "A2")), id="SIM")
        sim["origin"]["inputs"] = [dict(asset_id="A2", origin_category="self_designed", **self.ref("pivot.ply"))]
        self.d["assets"].append(sim)
        # Use a different plate to avoid aliasing the fixture's video.
        self.plate = dict(copy.deepcopy(next(a for a in self.base["assets"] if a["id"] == "A2")), id="P2")
        self.fixture_asset(self.plate, "graphic", "wall.svg", '<svg xmlns="http://www.w3.org/2000/svg"/>')
        self.d["assets"].append(self.plate)
        self.d["shots"][1]["asset_ids"] = ["SIM", "P2"]
        self.row.update(model_objects=["SIM"], plate_layers=["P2"])
        final = self.d["qa"]["visual_frames"]
        for view in (final["animation"], final):
            view["composite_review"]["shots"][0].update(model_objects=["SIM"], plate_layers=["P2"])
        self.rebind()
        self.accepted()
        for name in ("pivot.ply", "fixture-import.json"):
            with self.subTest(name=name):
                self.rebind()
                self.sample["input_files"].pop(name, None)
                self.receipt("sample", self.sample)
                self.rejection("sample receipt missing current composite input " + name, ("G3",))
        self.fixture_asset(self.model, "model_3d", "fake.obj", "# fake mesh\n")
        self.model["origin"].pop("geometry_import")
        sim["origin"]["inputs"] = [dict(asset_id="A2", origin_category="self_designed", **self.ref("fake.obj"))]
        self.rebind()
        self.rejection("traceable native 3D source", ENTRY_POINTS)

    def test_placeholder_cannot_hide_a_shot_input(self):
        self.mark_second_native()
        self.plate["id"] = "<Background>"
        self.d["shots"][1]["asset_ids"] = ["A2", "<Background>"]
        self.rebind()
        self.rejection("invalid asset ID", ENTRY_POINTS)
        self.assertIn("invalid asset ID", str(gates.dependencies(self.d)[2]))

    def test_same_file_under_two_ids_is_not_two_layers(self):
        self.two_hybrids()
        alias = dict(copy.deepcopy(self.plate), id="P3")
        alias["catalog"]["id"] = "fixture-p3"
        self.d["assets"].append(alias)
        self.d["shots"][1]["asset_ids"].append("P3")
        self.row["plate_layers"].append("P3")
        for view in self.views:
            view["composite_review"]["shots"][1]["plate_layers"].append("P3")
        self.rebind()
        self.rejection("duplicate object/layer source", ENTRY_POINTS)
        self.fixture_asset(alias, "graphic", "copy.svg", (self.root / "bench.svg").read_text())
        self.rebind()
        self.rejection("duplicate object/layer source", ENTRY_POINTS)

    def test_two_hybrids_share_a_model_across_distinct_plates(self):
        self.two_hybrids()
        self.rebind()
        self.accepted()

    def test_no_plate_input_allows_native_second_shot(self):
        self.mark_second_native()
        self.d["shots"][1]["asset_ids"].remove("P2")
        self.rebind()
        self.accepted()

    def test_global_render_input_still_needs_a_shot(self):
        self.mark_second_native()
        self.d["shots"][1]["asset_ids"].remove("P2")
        self.d["design"]["render_asset_ids"] = ["P2"]
        self.rebind()
        self.rejection("unlisted visual input", ENTRY_POINTS)

    def test_visual_input_cannot_be_parked_in_font_or_narration_slot(self):
        self.mark_second_native()
        self.d["shots"][1]["asset_ids"].remove("P2")
        self.d["design"]["font_asset_id"] = "P2"
        self.rebind()
        self.rejection("font_asset_id must resolve to a font", ENTRY_POINTS)
        del self.d["design"]["font_asset_id"]
        self.d["narration"].update(asset_id="P2", audio_sha256=self.plate["sha256"])
        self.rebind()
        self.rejection("narration.asset_id must resolve to audio", ENTRY_POINTS)

    def test_disabled_background_cannot_hide_render_input(self):
        self.mark_second_native(disable=True)
        self.rebind()
        self.rejection("unlisted visual input", ENTRY_POINTS)

    def test_missing_decision_does_not_hide_3d_shots_without_route(self):
        self.mark_second_native(disable=True)
        del self.d["design"]["cinematic_2d_background"]
        self.rebind()
        self.rejection("cinematic_2d_background.use", ENTRY_POINTS)

    def test_reviewed_native_graphic_is_not_a_plate(self):
        self.mark_second_native()
        self.marker()
        self.rebind()
        self.accepted()

    def test_reviewed_native_graphic_with_disabled_background(self):
        self.mark_second_native(disable=True)
        self.marker()
        self.rebind()
        self.accepted()

    def missing_sample_marker(self, disable):
        self.mark_second_native(disable=disable)
        self.marker()
        self.rebind()
        full = json.loads((self.root / self.d["execution"]["full_receipt"]["file"]).read_text())
        self.sample["input_files"].pop("marker.svg")
        self.receipt("sample", self.sample)
        full["sample_receipt"] = self.d["execution"]["sample_receipt"]
        self.receipt("full", full)
        self.rejection("sample receipt missing current composite input marker.svg")

    def test_marker_missing_only_from_sample_receipt_blocks_expansion(self):
        self.missing_sample_marker(disable=False)

    def test_native_mesh_still_needs_sample_receipt_without_markers_or_backdrop(self):
        self.mark_second_native(disable=True)
        self.d["shots"][1]["asset_ids"].remove("P2")
        self.rebind()
        self.assertEqual(self.errors("G3"), [])
        self.sample["input_files"].pop("pivot.obj")
        self.receipt("sample", self.sample)
        self.rejection("sample receipt missing current composite input pivot.obj")

    def test_native_marker_needs_sample_receipt_even_when_background_disabled(self):
        self.missing_sample_marker(disable=True)

    def test_marker_missing_only_from_full_receipt_fails_only_at_final(self):
        self.mark_second_native()
        self.marker()
        self.rebind()
        full = json.loads((self.root / self.d["execution"]["full_receipt"]["file"]).read_text())
        self.assertEqual(self.errors("G3"), [])
        self.assertEqual(self.stage_errors("full"), [])
        for replacement in ({}, {"marker.svg": "0"*64}, {"unrelated.svg": self.plate["sha256"]}):
            with self.subTest(replacement=replacement):
                full["input_files"] = dict(self.sample["input_files"])
                del full["input_files"]["marker.svg"]
                full["input_files"].update(replacement)
                self.receipt("full", full)
                self.rejection("full receipt missing current composite input marker.svg", ("G5",))

    def test_guarded_render_writes_and_checks_only_in_scope_marker(self):
        self.mark_second_native(disable=True)
        self.marker()
        # Run the real wrapper on a synthetic copy adapter, never a production renderer.
        name = "copy-adapter.py"
        (self.root / name).write_text('import shutil, sys\nshutil.copyfile("v.mp4", sys.argv[sys.argv.index("--output")+1])\n')
        self.d["execution"]["entrypoint"] = self.ref(name)
        episode = self.root / "fixture-episode.json"
        for phase, tag, ids in (("sample", "first", ["SH1"]), ("sample", "second", ["SH2"]),
                                ("full", "all", self.ids)):
            with self.subTest(tag=tag):
                self.choice["review"]["shot_id"] = ids[0]
                self.rebind()
                episode.write_text(json.dumps(self.d), encoding="utf-8")
                code, row = render_gate.run_render(episode, phase, ids, tag + ".mp4", tag + ".json")
                self.assertEqual(code, 0, row.get("preflight_errors"))
                self.assertEqual(row["input_files"].get("marker.svg"),
                                 self.plate["sha256"] if "SH2" in ids else None)
                if phase == "full":
                    self.assertEqual(row["sample_receipt"], self.d["execution"]["sample_receipt"])
                checks = gates.Checks(self.d, self.root)
                render_gate.validate_receipt(checks, self.ref(tag + ".json"), phase)
                self.assertEqual(checks.errors, [])

    def test_native_graphic_still_needs_final_inspection(self):
        self.mark_second_native()
        self.marker(skip="G5")
        self.rebind()
        self.assertEqual(self.errors("G3"), [])
        self.rejection("unreviewed graphic overlay", ("G5",))

    def test_native_graphic_still_needs_sample_inspection_when_background_disabled(self):
        self.mark_second_native(disable=True)
        self.marker(skip="G3")
        self.rebind()
        self.assertEqual(self.errors("G1"), [])
        self.rejection("unreviewed graphic overlay")

    def test_empty_inventory_does_not_turn_a_3d_main_into_an_insert(self):
        self.row.update(mode="plate_only", model_objects=[])
        self.rejection("non-3D explanation", ENTRY_POINTS)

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
