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
        self.assertFalse(data["batch_table"])
        self.assertEqual(data["advisory_preferences"][0]["severity"], "P3")
        with self.assertRaises(ValueError):
            review_delta.triage_findings([dict(severity="P3", category="rights", issue="missing license")])
        partial = review_delta.triage_findings({"independent_passes": [
            dict(reviewer="independent", status="in_progress",
                 findings=[dict(severity="P0", issue="hold"), dict(severity="P2", issue="private")])]})
        self.assertTrue(partial["aggregation_deferred"])
        self.assertEqual(len(partial["root_causes"]), 1)
        self.assertTrue(partial["has_severe_blockers"])

    def test_g5_mixed_and_unlocated_escalation(self):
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
        self.assertEqual(triage(payload)["continuation"]["safe_continue_segments"], [])
        payload["findings"].pop()
        self.assertEqual(triage(payload)["continuation"]["safe_continue_segments"], ["A","B"])

    def test_delta(self):
        state = dict(verified=True, reviewer="listener", evidence="full review",
                     segments=[dict(id=str(i), sha256=str(i)*64) for i in range(7)])
        for key in ("lighting_sha256", "camera_sha256", "model_sha256", "caption_sha256", "voice_sha256"):
            after = deepcopy(state)
            after["segments"][3][key] = "a"*64
            self.assertEqual(review_delta.plan_recheck(state, after)["required_recheck_segments"], ["2","3","4"])
        for changed in [dict(mechanism_sha256="a"*64), dict(scope="another film"),
                        dict(segments=state["segments"][::-1])]:
            self.assertEqual(review_delta.plan_recheck(state, dict(state, **changed))["mode"], "full_review_required")
        issue = dict(root_cause="broken shaft", segment_id="1")
        state["open_issues"] = [issue]
        after = dict(state, open_issues=[dict(issue, method_changed=True)])
        self.assertTrue(review_delta.plan_recheck(state, after)["halt_blind_retry"])
        issue["new_evidence"] = "Photo A"
        for label in (" Photo A ", "PhotoA", "----", "PHOTO \t A", "P\u200bhoto \uff21", "pending", "\u200b"):
            after["open_issues"][0].update(root_cause="Broken  SHAFT",analysis="unparented joint",
                                           new_evidence=label,evidence_verified=True)
            self.assertTrue(review_delta.plan_recheck(state, after)["halt_blind_retry"])
        after["open_issues"][0].update(analysis="unparented joint", new_evidence="measured contact trace")
        self.assertFalse(review_delta.plan_recheck(state, after)["halt_blind_retry"])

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
        host.update(scope=scope,subject="fixture original")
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
        primary.update(equivalence_basis="reference construction only",differences="simplified contour")
        primary["rights"].update(proof=proof,research_only=True)
        second = dict(primary,**self.image(7),source="second reference")
        ids = ["primary","other"]
        plan["original"]=dict(label=scope,inventory=ref,fit=self.ref("fit.json",fit),same_unit_claim=False,
                              differences="different assembly",photos=dict(primary=primary,other=second),
                              comparisons={k:dict(photos=ids,difference="different "+k) for k in targets})
        review.update(same_unit_claim=False,target_checks={k: dict(photos=ids,decision="pass",defects=[],
                      full="native full "+k,phone="phone sample "+k) for k in targets})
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
        for extra in (dict(kind="surface_study_only_v1"),dict(kind="prototype_display_only"),
                      dict(schema_version=3),dict(warnings=[{"code":"unresolved"}])):
            plan["audit"] = self.ref("audit.json",dict(audit,**extra))
            self.ref("plan.json",plan)
            with self.assertRaises(gate.INVALID):
                gate.plan(self.root/"plan.json")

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
                   producer="fixture producer", blend=blend, unreviewed=["full film"],
                   authorization=self.ref("authority.json",auth),
                   science=self.ref("science.json", dict(check, kind="prototype_science_v1",
                        mechanism="shaft coupling", limits="static alignment")),
                   engineering=self.ref("fit.json", dict(check, kind="prototype_engineering_v1",
                        native_geometry="fixture mesh", assembly="key engagement", clearance="fixture gap",
                        visibility="visible shaft", motion_range="still only")),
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
        for bad in (dict(scope=dict(scope,node="cloud")),dict(unreviewed=[]),dict(approval={}),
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
