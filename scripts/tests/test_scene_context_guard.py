"""Synthetic assembly evidence. These tests cannot confirm geometry or user intent."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from stage_checks import Checks, dependencies
from scene_context_guard import (COMPOSITE_OBSERVATIONS, composite_plan_sha256,
                                 validate_composite_review, validate_scene_context)
from cover_fixture import png, ref
from environment_fixture import grant


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.frames={}
        for i,name in enumerate(("whole_scene","object_midshot","mechanism_closeup")):
            filename=name+".png"
            png(self.root/filename,48,27,(i*50,60,80))
            self.frames[name]=dict(ref(self.root,filename),note="Synthetic observation "+name)
        self.frames["whole_scene"].update(complete_host_visible=True,setting_fits_action=True)
        self.frames["object_midshot"].update(mounting_visible=True,same_host=True)
        self.frames["mechanism_closeup"].update(local_reveal_only=True,same_host=True)
        self.hook=dict(host_relation="part_of_host",host_system="synthetic machine",
                       whole_to_part_bridge="Follow the belt to the pulley")
        self.plan=dict(setting="bench",activity="test",why_here="securing assembly",
                       support_and_drive="motor and bolted mount",local_reveal="hide only cap",
                       return_to_host="restore cap and pull back")
        self.data={"topic_alignment":{"opening":{"hook":self.hook}},
                   "design":{"production_route":"controlled_3d","scene_context":self.plan,
                             "keyframe_scales":self.frames}}
        self.choice=dict(use=False,reason="Unrestricted camera orbit",shot_scope="All shots",
                         treatment="Native workshop",
                         review=dict(status="pass",frame=ref(self.root,"whole_scene.png"),
                                     observation="Synthetic native room with attached supports"))
        self.data.update(episode_id="synthetic-assembly", shots=[dict(id="SH1", modality="controlled_3d")])
        self.choice["visible_environment"] = "Synthetic workshop floor"
        self.data["design"]["cinematic_2d_background"]=self.choice

    def errors(self,full=True):
        # These legacy cases exercise the explicitly approved alternative, not the default.
        if self.data["design"].get("cinematic_2d_background") is self.choice:
            grant(self.data, self.root)
        c=Checks(self.data,self.root)
        validate_scene_context(c,inspect_frames=full)
        return c.errors

    def test_plan_does_not_need_renders_but_sample_does(self):
        self.assertEqual(self.errors(),[])
        self.frames.clear()
        self.assertEqual(self.errors(False),[])
        self.assertTrue(self.errors())

    def test_incomplete_or_unexplained_scene_fails(self):
        for field in tuple(self.plan):
            value=self.plan.pop(field)
            self.assertIn(field,str(self.errors(False)))
            self.plan[field]=value
        self.hook.pop("host_relation")
        self.assertTrue(self.errors(False))

    def test_disconnected_part_or_unsuitable_setting_blocks_sample(self):
        for frame in self.frames.values():
            for key in [k for k,v in frame.items() if v is True]:
                frame[key]=False
                self.assertIn(key,str(self.errors()))
                frame[key]=True

    def test_renaming_one_closeup_does_not_show_an_assembly(self):
        a=self.frames["mechanism_closeup"]
        self.frames["whole_scene"].update(file=a["file"],sha256=a["sha256"])
        self.assertIn("distinct view",str(self.errors()))

    def test_standalone_does_not_invent_parent(self):
        self.hook["host_relation"]="standalone"
        self.frames.clear()
        self.assertEqual(self.errors(),[])
        self.plan.pop("why_here")
        self.assertTrue(self.errors())

    def test_location_plan_and_full_host_cannot_replace_the_decision(self):
        for bad in [None,0,1,"no","yes",[]]:
            self.choice["use"]=bad
            self.assertIn("separate true/false",str(self.errors(False)))
        self.data["design"].pop("cinematic_2d_background")
        self.assertIn("cinematic_2d_background",str(self.errors(False)))

    def test_visible_panorama_requires_source_and_occlusion(self):
        self.data["assets"] = [dict(id=i, kind="model_3d" if i.startswith("M") else "graphic",
                                    file=i + (".obj" if i.startswith("M") else ".svg"), sha256=digest*64)
                               for i, digest in zip(("M1", "M2", "P1", "P2"), "abcd")]
        for i, model in enumerate(self.data["assets"][:2], 1):
            (self.root / model["file"]).write_text(f"v 0 0 0\nv {i} 0 0\nv 0 1 0\nf 1 2 3\n")
            model.update(ref(self.root, model["file"]))
        self.data["shots"] = [dict(id=sid, modality="controlled_3d", asset_ids=assets,
                                   shotbook=dict(realism=dict(medium="three_d", role="main")))
                              for sid, assets in (("SH1", ["M1", "M2", "P1"]),
                                                  ("SH2", ["M2", "P2"]), ("SH3", ["M2"]))]
        self.choice.update(use=True,treatment="Visible spherical panorama", composite_shots={
            "SH1": dict(mode="panorama", model_objects=["M1", "M2"], plate_layers=["P1"], shared_landmarks="ground plane and wall", editorial_function="Doorway makes the object's direction of travel readable"),
            "SH2": dict(mode="flat", model_objects=["M2"], plate_layers=["P2"], shared_landmarks="bench ledge", editorial_function="Bench edge shows the fixed mounting point"),
            "SH3": dict(mode="native", model_objects=["M2"], plate_layers=[]),
        })
        self.assertIn("requires source",str(self.errors(False)))
        self.choice["source"]="Synthetic panoramic environment"
        self.assertIn("depth_and_occlusion",str(self.errors(False)))
        self.choice["depth_and_occlusion"]="Foreground stays in front of the panorama"
        self.choice["review"]["observation"]="Synthetic visible room with clear mount"
        self.assertEqual(self.errors(),[])

    def test_hybrid_shots_require_scope_and_current_motion_receipts(self):
        self.test_visible_panorama_requires_source_and_occlusion()
        plan = self.choice["composite_shots"]
        stage = "G3"
        revised = plan.pop("SH2")
        self.assertIn("every actual shot ID", str(self.errors(False)))
        plan["SH2"] = revised
        self.assertEqual(self.errors(False), [])
        prior = plan["SH2"].pop("editorial_function")
        self.assertIn("concrete visible contribution", str(self.errors(False)))
        plan["SH2"]["editorial_function"] = prior
        record = dict(status="pass", actually_inspected=True, reviewer="Synthetic reviewer",
                      media_sha256="a"*64, plan_sha256=composite_plan_sha256(self.data, ["SH1"]),
                      shots=[dict(shot_id="SH1",status="pass",issues=[],
                                  model_objects=["M1", "M2"],plate_layers=["P1"],
                                  observations={k:"Synthetic observation " + k for k in COMPOSITE_OBSERVATIONS})])
        parent = dict(viewing=dict(sha256="a"*64, reviewer="Synthetic reviewer"), composite_review=record)
        parent["shot_intervals"] = [dict(shot_id="SH1", start=0), dict(shot_id="SH3", start=.5)]
        record["cuts"] = [dict(from_shot="SH1", to_shot="SH3", at=.5, status="pass", issues=[],
                               before="Visible bench seam", after="Seam stays level across the cut")]
        self.data["qa"] = {"visual_frames": dict(parent, animation=parent)}
        def check(stage, shot_ids):
            c = Checks(self.data,self.root)
            validate_composite_review(c,stage,shot_ids)
            return c.errors
        self.assertEqual(check(stage, ["SH1", "SH3"]), [])
        record["cuts"][0]["at"] = .7
        self.assertIn("timed before/after", str(check(stage, ["SH1", "SH3"])))
        del record["cuts"]
        self.assertIn("every cut", str(check(stage, ["SH1", "SH3"])))
        parent["shot_intervals"].pop()
        self.data["assets"][0]["sha256"] = "f"*64
        self.assertIn("stale composite plan", str(check(stage, ["SH1"])))
        self.data["assets"][0].update(ref(self.root, "M1.obj"))
        row = record["shots"][0]
        notes = row["observations"]
        for note in ("X", "same boilerplate"):
            row["observations"] = dict.fromkeys(notes, note)
            self.assertIn("specific observations", str(check(stage, ["SH1"])))
        row["observations"] = notes
        c = Checks(self.data,self.root)
        validate_composite_review(c,stage,["SH3"],expanding=True)
        self.assertIn("expansion requires a reviewed hybrid shot", str(c.errors))
        self.choice["use"] = False
        self.assertIn("disabled background conflicts", str(self.errors(False)))
        self.choice["use"] = True
        self.data["design"].pop("production_route")
        self.data["shots"][0]["modality"] = "controlled_3d"
        self.assertEqual(check(stage, ["SH1"]), [])
        self.assertIn("every scoped hybrid shot", str(check("G5", ["SH1", "SH2", "SH3"])))
        record["shots"][0]["model_objects"] = ["M1"]
        self.assertIn("incomplete reviewed model_objects", str(check(stage, ["SH1"])))
        parent["viewing"]["sha256"] = "b"*64
        self.assertIn("stale actual clip binding", str(check(stage, ["SH1"])))
        parent["composite_review"] = {}
        self.assertIn("actual continuous inspection", str(check(stage, ["SH1"])))

    def test_plate_only_is_for_non_3d_inserts_not_main_shots(self):
        self.test_visible_panorama_requires_source_and_occlusion()
        shot = self.data["shots"][0]
        self.choice["composite_shots"]["SH1"].update(mode="plate_only", model_objects=[])
        shot["asset_ids"] = ["P1"]
        self.assertIn("non-3D explanation", str(self.errors(False)))
        shot["modality"] = "pure_2d"
        shot["shotbook"]["realism"].update(medium="two_d")
        self.assertIn("non-3D explanation", str(self.errors(False)))
        shot["shotbook"]["realism"]["role"] = "explanation"
        self.assertEqual(self.errors(False), [])
        shot["shotbook"]["realism"]["renderer"] = "three_d_engine"
        self.assertIn("non-3D explanation", str(self.errors(False)))

    def test_packed_objects_are_resolved_against_shot_inputs(self):
        self.test_visible_panorama_requires_source_and_occlusion()
        shot = self.data["shots"][0]
        row = self.choice["composite_shots"]["SH1"]
        shot["asset_ids"].remove("M2")
        self.assertIn("must resolve", str(self.errors(False)))
        row.update(model_objects=["arm", "head"], asset_bindings={
            "arm": dict(asset_id="M1", path="/Arm"),
            "head": dict(asset_id="M1", path="/Head"),
        })
        self.assertEqual(self.errors(False), [])
        binding = row["asset_bindings"]["head"]
        binding["path"] = "/Arm"
        self.assertIn("duplicate object/layer source", str(self.errors(False)))
        binding.pop("path")
        self.assertIn("scene path", str(self.errors(False)))
        binding.update(asset_id="P1", path="/Head")
        self.assertIn("must resolve", str(self.errors(False)))

    def test_native_label_and_partial_plate_inventory_cannot_hide_a_visual_source(self):
        self.test_visible_panorama_requires_source_and_occlusion()
        shot = self.data["shots"][1]
        row = self.choice["composite_shots"]["SH2"]
        row.update(mode="native", plate_layers=[])
        for kind in ("graphic", "ai_generated", "simulation", "real_capture", "real_observation", "screen_recording"):
            with self.subTest(kind=kind):
                self.data["assets"][-1]["kind"] = kind
                self.assertIn("SH2 unlisted visual input P2", str(self.errors(False)))
        for stage in ("G3", "G5"):
            checks = Checks(self.data, self.root)
            validate_composite_review(checks, stage, ["SH2"])
            self.assertIn("SH2 unlisted visual input P2", str(checks.errors))
        row.update(mode="flat", plate_layers=["P1"])
        shot["asset_ids"].append("P1")
        self.assertIn("SH2 unlisted visual input P2", str(self.errors(False)))
        row["plate_layers"].append("P2")
        self.assertEqual(self.errors(False), [])

    def test_no_background_still_requires_explained_inputs_and_an_actual_decision(self):
        self.test_visible_panorama_requires_source_and_occlusion()
        self.data["shots"] = self.data["shots"][1:]
        self.choice.pop("composite_shots")
        self.choice["use"] = False
        self.assertIn("SH2 unlisted visual input P2", str(self.errors(False)))
        shot = self.data["shots"][0]
        shot["asset_ids"].remove("P2")
        self.assertEqual(self.errors(False), [])
        simulation = dict(id="SIM", kind="simulation", file="motion.mp4")
        self.data["assets"].append(simulation)
        shot["asset_ids"].append("SIM")
        self.assertIn("traceable native 3D source", str(self.errors(False)))
        simulation["origin"] = dict(category="self_rendered")
        self.assertIn("traceable native 3D source", str(self.errors(False)))
        simulation["origin"]["inputs"] = [dict(asset_id="M2")]
        self.assertEqual(self.errors(False), [])
        simulation["file"] = "fake.png"
        self.assertIn("image cannot be a 3D model", str(self.errors(False)))
        simulation["file"] = "motion.mp4"
        self.data["design"] = {}
        self.hook["host_relation"] = "standalone"
        self.assertIn("separate true/false", str(self.errors(False)))
        for s in self.data["shots"]:
            s["modality"] = "pure_2d"
            s["shotbook"]["realism"]["medium"] = "pure_2d"
        self.assertIn("model input needs a declared 3D shot", str(self.errors(False)))
        shot["asset_ids"] = ["P2"]
        self.data["shots"] = [shot]
        self.assertIn("cinematic_2d_background", str(self.errors(False)))  # No route or 2D label can opt out.

    def test_a_frame_image_cannot_become_a_model_and_a_shared_model_needs_a_user(self):
        self.test_visible_panorama_requires_source_and_occlusion()
        self.data["assets"][1]["file"] = "bench.SVG"
        self.assertIn("image cannot be a 3D model", str(self.errors(False)))
        self.data["shots"] = [dict(id="SH1", modality="pure_2d", asset_ids=["P1"])]
        self.data["design"] = dict(render_asset_ids=["M2"], cinematic_2d_background=dict(
            self.choice, use=False, composite_shots={}))
        self.hook["host_relation"] = "standalone"
        self.assertIn("unlisted visual input M2", str(self.errors(False)))

    def test_simulation_role_and_trace_do_not_confuse_plates_with_models(self):
        self.test_visible_panorama_requires_source_and_occlusion()
        model, _, plate, _ = self.data["assets"]
        plate.update(kind="simulation", origin=dict(category="self_rendered", inputs=[]))
        self.assertEqual(self.errors(False), [])
        model.update(kind="simulation", origin=dict(category="self_rendered", inputs=[dict(asset_id="M2")]))
        model["file"] = "pretend.svg"
        self.assertIn("image cannot be a 3D model", str(self.errors(False)))
        model["file"] = "render.mp4"
        self.assertEqual(self.errors(False), [])
        model["origin"]["inputs"] = [dict(asset_id="P1")]
        self.assertIn("traceable native 3D source", str(self.errors(False)))
        model["origin"]["inputs"] = [dict(asset_id="PASS1")]
        source = dict(id="PASS1", kind="simulation", file="pass.mov",
                      origin=dict(category="self_rendered", inputs=[dict(asset_id="M1")]))
        self.data["assets"].append(source)
        self.assertIn("traceable native 3D source", str(self.errors(False)))
        source["origin"]["inputs"] = [dict(asset_id="M2")]
        self.assertEqual(self.errors(False), [])

    def test_placeholders_fail_before_dependency_filtering_even_without_a_plan(self):
        self.test_visible_panorama_requires_source_and_occlusion()
        self.choice.update(use=False, composite_shots={})
        self.data["shots"] = [dict(id="<Shot>", modality="controlled_3d", asset_ids=["M1", "TBD"])]
        self.data["design"]["render_asset_ids"] = ["<Wall>"]
        for errors in (self.errors(False), dependencies(self.data)[2], dependencies(self.data, True)[2]):
            self.assertIn("invalid shot ID", str(errors))
            self.assertIn("invalid asset ID", str(errors))
            self.assertIn("<Wall>", str(errors))

    def test_packed_aliases_require_distinct_normalized_paths_for_each_source(self):
        self.test_visible_panorama_requires_source_and_occlusion()
        first, second = self.data["assets"][:2]
        first.update(file="scene.blend")
        second.update(file="assets/../scene.blend")
        second.pop("sha256")  # Planning may precede hash evidence.
        self.assertIn("duplicate object/layer source", str(self.errors(False)))
        row = self.choice["composite_shots"]["SH1"]
        row.update(model_objects=["arm", "M2"], asset_bindings={"arm": dict(asset_id="M1", path="/Set/Arm")})
        self.assertIn("each require a distinct scene path", str(self.errors(False)))
        row["model_objects"][1] = "head"
        binding = row["asset_bindings"]["head"] = dict(asset_id="M2", path="Set/Head")
        self.assertEqual(self.errors(False), [])
        for alias in ("Set/Arm", "//Set/Arm/", r"\Set\Arm", "/Set/./Other/../Arm"):
            binding["path"] = alias
            self.assertIn("duplicate object/layer source", str(self.errors(False)))
        for path in (".", "/", "/Set/..", "/Set/<Head>"):
            binding["path"] = path
            self.assertIn("concrete scene path", str(self.errors(False)))

    def test_shared_inputs_need_scope_but_not_lighting_or_sound_as_visible_plates(self):
        self.test_visible_panorama_requires_source_and_occlusion()
        self.data["assets"].extend([dict(id="SND", kind="audio"), dict(id="FONT", kind="font"),
                                    dict(id="LIGHT", kind="graphic", file="light.exr")])
        design = self.data["design"]
        design.update(render_asset_ids=["SND", "FONT", "LIGHT"], font_asset_id="FONT")
        self.data["narration"] = dict(asset_id="SND")
        self.data["shots"][0]["asset_ids"].extend(["SND", "FONT"])
        self.data["assets"][-3]["origin"] = dict(inputs=[dict(asset_id="LIGHT")])
        self.assertIn("unlisted visual input LIGHT", str(self.errors(False)))  # audio cannot own scenery
        self.data["assets"][0]["origin"] = dict(inputs=[dict(asset_id="LIGHT")])
        self.assertEqual(self.errors(False), [])
        design["font_asset_id"] = "P2"
        self.data["narration"]["asset_id"] = "P2"
        self.assertIn("font_asset_id must resolve to a font", str(self.errors(False)))
        self.assertIn("narration.asset_id must resolve to audio", str(self.errors(False)))

    def test_graphic_overlay_is_scoped_to_an_authorized_marker_and_reviewed_sample(self):
        from label_permission_guard import scope
        self.test_visible_panorama_requires_source_and_occlusion()
        self.choice["composite_shots"]["SH2"].update(mode="native", plate_layers=[])
        self.data["shots"][1]["shotbook"].update(start=1, end=2)
        png(self.root / "marker.png", 8, 8)
        source = ref(self.root, "marker.png")
        self.data["assets"][-1].update(source)
        marker = dict(id="MARK", surface="frame", shot_ids=["SH2"], text="A", kind="marking",
                      representation="spatial_3d", purposes=["mechanism"], position="left pivot",
                      time_range=[1, 1.5], graphic_source=source, graphic_sha256=source["sha256"])
        self.data["presentation_text"] = dict(items=[marker])
        self.assertIn("user consent", str(self.errors(False)))
        quote = "Synthetic test only, not user authorization."
        (self.root / "fixture.txt").write_text(quote)
        marker["user_approval"] = dict(scope=scope(marker), user_message_ref="fixture", user_quote=quote,
                                       evidence=ref(self.root, "fixture.txt"))
        self.assertEqual(self.errors(False), [])
        for key, wrong in (("shot_ids", ["SH1"]), ("time_range", [0, 1]), ("surface", "cover"),
                           ("graphic_sha256", "b"*64), ("graphic_source", dict(source, file="unrelated.png")),
                           ("representation", "screen_2d"), ("purposes", ["internal_qa"]), ("purposes", [])):
            with self.subTest(key=key):
                original, marker[key] = marker[key], wrong
                self.assertIn("unlisted visual input P2", str(self.errors(False)))
                marker[key] = original
        self.choice.update(use=False, composite_shots={})
        self.data["shots"].pop(0)
        self.assertEqual(self.errors(False), [])
        self.data["qa"] = dict(visual_frames=dict(animation=dict(shot_intervals=[dict(shot_id="SH2")])))
        checks = Checks(self.data, self.root)
        validate_composite_review(checks, "G3", ["SH3"])
        self.assertIn("G3 unreviewed graphic overlay P2", str(checks.errors))

    def test_packed_model_and_plate_need_distinct_scene_paths_in_the_same_source(self):
        self.test_visible_panorama_requires_source_and_occlusion()
        self.data["assets"][1]["file"] = "scene.blend"
        self.data["shots"][1]["asset_ids"] = ["M2"]
        row = self.choice["composite_shots"]["SH2"]
        row.update(model_objects=["arm"], plate_layers=["wall"], asset_bindings={
            "arm": dict(asset_id="M2", path="/Set/Arm"), "wall": dict(asset_id="M2", path="/Set/Wall")})
        self.assertEqual(self.errors(False), [])
        row["asset_bindings"]["wall"]["path"] = "/Set/Arm/"
        self.assertIn("duplicate object/layer source", str(self.errors(False)))
        row["asset_bindings"]["wall"]["path"] = "/Set/Wall"
        row["model_objects"] = ["M2"]
        row["asset_bindings"].pop("arm")
        self.assertIn("must resolve", str(self.errors(False)))

    def test_negative_decision_needs_a_reason_and_an_alternative(self):
        self.choice.pop("reason")
        self.choice.pop("treatment")
        issues=str(self.errors(False))
        self.assertIn("requires reason",issues)
        self.assertIn("requires treatment",issues)

    def test_review_is_distinct_and_binds_actual_bytes(self):
        self.hook["host_relation"]="standalone"
        self.choice["review"]["status"]="pending"
        self.assertEqual(self.errors(False),[])
        self.assertIn("own visual review",str(self.errors()))
        self.choice["review"]["status"]="pass"
        self.choice["review"]["frame"]["sha256"]="0"*64
        self.assertIn("hash stale",str(self.errors()))

    def test_non_blender_route_also_requires_a_decision(self):
        self.hook["host_relation"]="standalone"
        self.data["design"]={"production_route":"google_flow"}
        self.assertIn("cinematic_2d_background",str(self.errors(False)))
