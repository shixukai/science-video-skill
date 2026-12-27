"""Synthetic, offline gate tests. Never use fixture records for production."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import colab_cli
import visual_gate as gate
from stage_checks import Checks


class VisualGateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.scene = self.root / "test.blend"
        self.scene.write_bytes(b"synthetic")
        self.file = self.root / "review.json"

    def ref(self, name, value=None):
        p = self.root / name
        if value is not None:
            p.write_text(json.dumps(value), encoding="utf-8")
        return dict(file=name, sha256=gate.digest(p))

    def picture(self, i):
        im = Image.new("RGB", (1920, 1080), (10+i, 20+i, 32+i))
        ImageDraw.Draw(im).rectangle((100, 100, 300+i, 400), fill="orange")
        im.save(self.root / f"{i}.png")
        return self.ref(f"{i}.png")

    def g1_refs(self):
        import check_episode
        src = self.ref("episode-g1.json", self.g1)
        receipt = dict(kind="local_check_receipt", schema_version=1, stage="G1", exit_code=0,
                       result="local_checks_pass", errors=[], episode=src,
                       validation_resources=check_episode.validation_resources())
        return dict(g1_episode=src, g1_receipt=self.ref("g1.json", receipt))

    def stills(self, frames, plan, host_hash=None):
        items = [[Path(frame["file"]).stem, index] for index, frame in frames]
        exports = [dict(file=frame["file"], sha256=frame["sha256"]) for _, frame in frames]
        return dict(source_id="google-colab-cli", status="completed", dry_run=False, exec_returncode=0,
                    compute_node=dict(selected="colab_cli", access_mode="google_colab_cli"),
                    uploads=[self.ref("test.blend")], extracted_stills=exports,
                    downloads=[dict(local=row["file"], sha256=row["sha256"]) for row in exports],
                    blender_stills=dict(width=1920, height=1080, proxy_mode=False, frames=items,
                                        visual_plan_sha256=plan["sha256"], host_review_sha256=host_hash))

    def packet(self, *, through="episode", layered=False, mixed=False, reviewed=None, lens_frame=None):
        blend = self.ref("test.blend")
        audit = self.ref("audit.json", dict(strict=True, strict_passed=True, schema_version=1,
                        passed=True, warnings=[], blocking_issues=[],
                        review_status="technical_screening_only_not_visual_acceptance",
                        thresholds=dict(require_packed=True, min_scene_triangles=50000),
                        profile="high_poly_industrial_v1", blend=blend,
                        summary=dict(mesh_object_count=2, evaluated_triangle_count=60000, frame=1,
                                     missing_library_count=0, unpacked_external_image_count=0,
                                     camera_staging=dict(frame_start=1, max_lens_frame=lens_frame,
                                                         max_lens_mm=100 if lens_frame is not None else 45))))
        import check_episode
        recheck = mock.patch.object(check_episode, "check", return_value=([], []))
        self.recheck = recheck.start()
        self.addCleanup(recheck.stop)
        self.g1 = dict(brief=dict(roles=dict(producer="fixture A")),
                       shots=[dict(id="s", modality="controlled_3d")],
                       topic_alignment=dict(opening=dict(hook=dict(host_relation="part_of_host",
                           host_system="fixture vehicle", whole_to_part_bridge="track arm to mount"))),
                       design=dict(production_route="controlled_3d",
                         host_reference=dict(scope="specific_variant", subject="fixture roadster G", named_variant=True),
                         scene_context=dict(setting="driveway", activity="wiping", why_here="rain shower",
                            support_and_drive="shaft and bracket", local_reveal="remove cowl", return_to_host="restore cowl"),
                         cinematic_2d_background=dict(use=False, reason="orbit requires parallax", shot_scope="all",
                            treatment="native set", visible_environment="wet pavement beside vehicle")))
        from environment_fixture import grant
        self.g1["episode_id"] = "synthetic-g1"
        if layered:
            (self.root / "arm.obj").write_text("v 0 0 0\nv 0 1 0\nv 1 0 0\nf 1 2 3\n")
            self.g1["assets"] = [dict(id="arm", kind="model_3d", **self.ref("arm.obj")),
                                 dict(id="near", kind="graphic", **self.picture(8)),
                                 dict(id="far", kind="graphic", **self.picture(9))]
            self.g1["shots"][0]["asset_ids"] = ["arm", "near", "far"]
            layer = dict(mode="layered", model_objects=["arm"], plate_layers=["near", "far"],
                         shared_landmarks="mounting point", editorial_function="anchor the arm",
                         depth_plan=dict(camera="locked", check="arm crosses window",
                                         layers={"near":"wheel stop", "far":"garage door"}))
            self.g1["design"]["cinematic_2d_background"].update(
                use=True, source="software fixture", treatment="separate passes",
                depth_and_occlusion="arm in front of door", composite_shots={"s":layer})
        if mixed:
            self.g1["shots"].append(dict(id="n", modality="controlled_3d", asset_ids=["arm"]))
            self.g1["design"]["cinematic_2d_background"]["composite_shots"]["n"] = dict(
                mode="native", model_objects=["arm"], plate_layers=[])
        grant(self.g1, self.root, through)
        plan = dict(blend=blend, audit=audit, cutaway=True, **self.g1_refs())
        for i, key in enumerate(("engineering", "look")):
            plan[key] = dict(self.picture(i), source="synthetic " + key, match="fixture " + key)
        for key in ("mounting", "motion_chain", "material_targets", "audit_changes"):
            plan[key] = "fixture " + key
        reviewed = reviewed or ["s"]
        plan["host"] = dict(frame=1, shot_id=reviewed[0], scope="specific_variant", subject="fixture roadster G")
        plan["look"].update(kind="real_photo", photo_subject=plan["host"]["subject"],
                            rights=dict(status="cleared", evidence="fixture license", scope="test fixture only"),
                            targets={k:"expected fixture " + k for k in gate.HOST_CHECKS})
        design = self.ref("plan.json", plan)
        frames = [dict(self.picture(i+2), role=r, decision="pass", defects=[], visible=r+" visible",
                       scene_observation=r+" driveway", phone_read=r+" reduced", reference_comparison=r+" reference")
                  for i, r in enumerate(("host", "mechanism", "result"))]
        frames[1]["landmarks"] = dict(drive=[80, 50], joint=[140, 80], output=[330, 80], host=[120, 70])
        frames[0]["shot_id"] = reviewed[0]
        self.host_file = self.root / "host-review.json"
        host = self.ref("host-review.json", dict(
            plan=design, stills=self.ref("first.json", self.stills([(1, frames[0])], design)),
            frame=dict(self.ref("2.png"), shot_id=reviewed[0]), look_sha256=plan["look"]["sha256"],
            unannotated=True, phone_width=390, producer="fixture A", reviewer="fixture C",
            decision="pass", blockers=[], checks={key:dict(full="full fixture " + key,
                phone="phone fixture " + key, decision="pass", defects=[]) for key in gate.HOST_CHECKS}))
        stills = self.ref("stills.json", self.stills([(7, frames[1]), (42, frames[2])], design, host["sha256"]))
        cover = self.picture(6)
        report = self.ref("compose.json", dict(files=dict(export=cover), typography=dict(palette="dark_terracotta")))
        checks = {k:dict(decision="pass", observation="inspected fixture " + k) for k in
                  "mounting motion_chain occlusion materials lighting muted_phone cover_read visible_environment host_continuity silent_causality wall_thickness section_continuity".split()}
        if layered and "s" in reviewed:
            frames[0]["shot_id"] = "s"
            checks["layered_environment"] = dict(decision="pass", observation="fixture wheel stop ahead of door",
                shot_id="s", frame_sha256=frames[0]["sha256"], layers={"near":"wheel stop visible", "far":"garage behind"})
        packet = dict(plan=design, host_review=host, stills=stills, cover_report=report, cover=cover, frames=frames,
                      producer="fixture A", reviewer="fixture B", decision="pass", blockers=[], checks=checks, shot_ids=reviewed)
        (self.root / "reply.txt").write_text("synthetic approval", encoding="utf-8")
        packet["approval"] = self.ref("creator.json", dict(role="user", decision="approve_visuals",
                   review_sha256=gate.review_id(packet), message_reference="synthetic only", message_file=self.ref("reply.txt"), verbatim="synthetic approval"))
        self.ref("review.json", packet)
        return packet

    def test_frozen_identity_and_mixed_receipt(self):
        self.packet()
        path = self.root/"plan.json"
        plan = gate.read(path)
        gate.plan(path)
        receipt = gate.read(self.root/"g1.json")
        for additions in (dict(formal_evidence=False, purpose="G1-A"),dict(exit_code=False),dict(schema_version=True)):
            plan["g1_receipt"] = self.ref("g1.json", dict(receipt, **additions))
            self.ref("plan.json", plan)
            with self.assertRaises(ValueError):
                gate.plan(path)
        plan["host"]["scope"] = "representative_class"
        plan["look"]["equivalence_basis"] = "Shared steering system"
        for contract in (None, dict(scope="representative_class",subject="fixture roadster G",named_variant=True)):
            self.g1["design"]["host_reference"] = contract
            plan.update(self.g1_refs())
            self.ref("plan.json", plan)
            with self.assertRaisesRegex(ValueError,"commissioned identity"):
                gate.plan(path)
        self.g1["design"]["host_reference"]["named_variant"] = False
        plan.update(self.g1_refs())
        self.ref("plan.json", plan)
        gate.plan(path)

    def test_long_lens_uses_existing_mechanism_proof(self):
        self.packet(lens_frame=7)
        gate.review(self.file)

    def test_long_lens_first_frame_already_reviewed(self):
        self.packet(lens_frame=1)
        gate.review(self.file)

    def test_missing_macro_sample_cannot_pass_review(self):
        self.packet(lens_frame=19)
        with self.assertRaisesRegex(ValueError, "sampled longest-lens frame"):
            gate.review(self.file)

    def test_targets_before_first_frame(self):
        self.packet()
        path = self.root / "plan.json"
        original = path.read_text()
        for mutate in (lambda p: p.pop("host"), lambda p: p["host"].update(frame=7),
                       lambda p: p["host"].update(scope="unspecified"),
                       lambda p: p["host"].update(shot_id="not planned"),
                       lambda p: p["host"].update(scope="representative_class"),
                       lambda p: p["look"].update(photo_subject="other variant"),
                       lambda p: p["look"].update(kind="render"),
                       lambda p: p["look"]["rights"].update(status="pending"),
                       lambda p: p["look"]["rights"].update(evidence=""),
                       lambda p: p["look"]["targets"].pop("construction"),
                       lambda p: p["look"]["targets"].update(scale="expected fixture materials")):
            plan = json.loads(original)
            mutate(plan)
            self.ref(path.name, plan)
            with self.assertRaises(gate.INVALID):
                gate.plan(path)
        plan = json.loads(original)
        self.g1["design"]["host_reference"] = dict(scope="representative_class", subject="test vehicles", named_variant=False)
        plan.update(self.g1_refs())
        plan["host"].update(scope="representative_class", subject="test vehicles")
        plan["look"]["equivalence_basis"] = "fixture catalog: shared profile, construction and scale only"
        self.ref(path.name, plan)
        self.assertEqual(gate.plan(path), plan)

    def test_one_opening_only_until_reviewed(self):
        from tests_story_fixture import fixture
        self.packet()
        story = str(fixture(self.root / "story.txt"))
        args = ["blender-stills", "-s", "fixture", "--blend", str(self.scene), "--story-script", story,
                "--visual-plan", str(self.root / "plan.json"), "--out-dir", str(self.root)]
        for spec, reviewed, allowed in (("first:1", False, True), ("7", False, False),
                                        ("1,7", False, False), ("1,7", True, False),
                                        ("other:7", True, True), ("7,42", True, True)):
            with (self.subTest(spec=spec, reviewed=reviewed),
                  mock.patch.object(colab_cli, "resolve_transport", return_value={"available": False}) as transport,
                  contextlib.redirect_stderr(io.StringIO())):
                flag = ["--host-review", str(self.host_file)] if reviewed else []
                self.assertEqual(colab_cli.main(args + ["--frames", spec] + flag), 1 if allowed else 2)
                self.assertEqual(transport.called, allowed)
        host = gate.read(self.host_file)
        host["checks"]["silhouette"]["decision"] = "fail"
        self.ref(self.host_file.name, host)
        with mock.patch.object(colab_cli, "resolve_transport") as tx, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(colab_cli.main(args + ["--frames", "7,42", "--host-review", str(self.host_file)]), 2)
            tx.assert_not_called()

    def test_cannot_relabel_opening_as_another_real_shot(self):
        self.packet(layered=True, mixed=True)
        host = gate.read(self.host_file)
        host["frame"]["shot_id"] = "n"
        self.ref(self.host_file.name, host)
        with self.assertRaisesRegex(ValueError, "unannotated opening"):
            gate.host_review(self.host_file)
        self.packet(layered=True, mixed=True, reviewed=["n", "s"])
        with self.assertRaisesRegex(ValueError, "open this reviewed"):
            gate.review(self.file, approved=False)

    def test_two_real_cli_receipt_shapes_without_gpu(self):
        from tests_story_fixture import fixture
        packet = self.packet()
        story = str(fixture(self.root / "story.txt"))
        outputs = {"first_f0001.png":"2.png", "frame_0007.png":"3.png", "frame_0042.png":"4.png"}

        def offline(cmd, **kwargs):
            if cmd[1] == "download":
                target = Path(cmd[-1])
                target.write_bytes((self.root / outputs[target.name]).read_bytes()
                                   if target.suffix == ".png" else b"{}")
            return dict(returncode=0, elapsed_s=0, stdout="", stderr="")

        def run(spec, name, *extra):
            info = dict(available=True, transport="native", prefix=["colab"])
            with (mock.patch.object(colab_cli, "resolve_transport", return_value=info),
                  mock.patch.object(colab_cli, "_run_cli", side_effect=offline),
                  contextlib.redirect_stdout(io.StringIO())):
                rc = colab_cli.main(["blender-stills", "-s", "fixture", "--blend", str(self.scene),
                     "--story-script", story, "--visual-plan", str(self.root / "plan.json"), "--frames", spec,
                     "--out-dir", str(self.root / "fake-downloads"), "--receipt", str(self.root / name), *extra])
                self.assertEqual(rc, 0)
            return self.ref(name)

        host = gate.read(self.host_file)
        host["stills"] = run("first:1", "first-live-shape.json")
        packet["host_review"] = self.ref(self.host_file.name, host)
        packet["stills"] = run("7,42", "remaining-live-shape.json", "--host-review", str(self.host_file))
        self.ref(self.file.name, packet)
        self.assertEqual(gate.review(self.file, approved=False), packet)
        with self.assertRaisesRegex(ValueError, "sign-off"):
            gate.review(self.file)

    def test_independent_appearance_is_a_veto(self):
        self.packet()
        original = self.host_file.read_text()
        for mutate in (lambda h: h.update(reviewer="Fixture A"), lambda h: h.update(producer="another producer"),
                       lambda h: h.update(look_sha256="f"*64), lambda h: h.update(phone_width=1920),
                       lambda h: h.update(unannotated=False), lambda h: h.update(decision="pending"),
                       lambda h: h.update(blockers=["toy finish"]), lambda h: h["frame"].update(shot_id="other"),
                       lambda h: h["frame"].update(self.ref("4.png")), lambda h: h["checks"].pop("scale"),
                       lambda h: h["checks"]["silhouette"].update(decision="fail"),
                       lambda h: h["checks"]["construction"].update(defects=["flat graphics instead of joints"]),
                       lambda h: h["checks"]["materials"].update(phone="pending"),
                       lambda h: h["checks"]["scale"].update(full="EXPECTED FIXTURE SCALE"),
                       lambda h: h["checks"]["scale"].update(phone="full fixture materials")):
            host = json.loads(original)
            mutate(host)
            self.ref(self.host_file.name, host)
            with self.assertRaises(gate.INVALID):
                gate.host_review(self.host_file)
        self.host_file.write_text('{"decision":"fail",' + original[1:])
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            gate.host_review(self.host_file)

    def test_real_source_and_single_first_receipt_required(self):
        packet = self.packet()
        host = gate.read(self.host_file)
        original = (self.root / "first.json").read_text()
        for mutate in (lambda r: r.update(source_id="local"), lambda r: r["compute_node"].update(selected="rtx"),
                       lambda r: r.update(dry_run=True), lambda r: r["uploads"][0].update(sha256="f"*64),
                       lambda r: r["blender_stills"].update(visual_plan_sha256="f"*64),
                       lambda r: r["blender_stills"].update(proxy_mode=True),
                       lambda r: r["blender_stills"].update(frames=[["2", 9]]),
                       lambda r: r["blender_stills"].pop("host_review_sha256"),
                       lambda r: r["downloads"][0].update(sha256="f"*64),
                       lambda r: r.update(self.stills([(1, packet["frames"][0]), (7, packet["frames"][1])],
                                                       packet["plan"]))):
            receipt = json.loads(original)
            mutate(receipt)
            host["stills"] = self.ref("first.json", receipt)
            self.ref(self.host_file.name, host)
            with self.assertRaises(gate.INVALID):
                gate.host_review(self.host_file)
        host["frame"].update(self.ref("1.png"))
        host["stills"] = self.ref("first.json", self.stills([(1, host["frame"])], packet["plan"]))
        self.ref(self.host_file.name, host)
        with self.assertRaisesRegex(ValueError, "reference cannot"):
            gate.host_review(self.host_file)

    def test_no_legacy_or_cross_batch_review_even_before_creator_signoff(self):
        original = json.dumps(self.packet())
        second = (self.root / "stills.json").read_text()
        for mutate in (lambda p, r: p.pop("host_review"), lambda p, r: p["frames"][0].update(self.picture(7)),
                       lambda p, r: p["frames"][0].update(shot_id="unreviewed"),
                       lambda p, r: p["frames"][1].update(self.picture(7)),
                       lambda p, r: r.update(source_id="local"),
                       lambda p, r: r["blender_stills"].update(host_review_sha256="f"*64),
                       lambda p, r: r["blender_stills"].update(visual_plan_sha256="f"*64),
                       lambda p, r: r["blender_stills"].pop("host_review_sha256")):
            packet, receipt = json.loads(original), json.loads(second)
            mutate(packet, receipt)
            packet["stills"] = self.ref("stills.json", receipt)
            self.ref(self.file.name, packet)
            with self.assertRaises(gate.INVALID):
                gate.review(self.file, approved=False)

    def test_reject_before_gpu(self):
        self.packet()
        src = self.root / "plan.json"
        plan = gate.read(src)
        args = ["blender-stills", "-s", "test", "--blend", str(self.scene), "--frames", "1",
                "--visual-plan", str(src), "--out-dir", str(self.root)]
        original = json.dumps(self.g1)
        for field in ("missing_g1", "background", "visible_environment", "local_reveal",
                      "bad_stage", "bad_hash", "failed_recheck"):
            self.g1 = json.loads(original)
            design = self.g1["design"]
            if field == "background":
                design.pop("cinematic_2d_background")
            elif field == "visible_environment":
                design["cinematic_2d_background"].pop(field)
            elif field == "local_reveal":
                design["scene_context"].pop(field)
            plan.update(self.g1_refs())
            if field == "missing_g1":
                plan.pop("g1_episode")
            if field in ("bad_stage", "bad_hash"):
                receipt = gate.read(self.root / "g1.json")
                if field == "bad_stage":
                    receipt["stage"] = "G2"
                else:
                    receipt["episode"]["sha256"] = "0" * 64
                plan["g1_receipt"] = self.ref("g1.json", receipt)
            if field == "failed_recheck":
                self.recheck.return_value = (["failed G1"], [])
            self.ref("plan.json", plan)
            with self.subTest(field=field), mock.patch.object(colab_cli, "resolve_transport") as tx, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(colab_cli.main(args), 2)
                tx.assert_not_called()

    def test_scene_findings_required(self):
        packet = self.packet()
        for key in ("visible_environment", "host_continuity", "silent_causality"):
            item = packet["checks"].pop(key)
            self.ref("review.json", packet)
            with self.assertRaises(gate.INVALID):
                gate.review(self.file, approved=False)
            packet["checks"][key] = item
        packet["frames"][0]["scene_observation"] = ""
        self.ref("review.json", packet)
        with self.assertRaisesRegex(ValueError, "scene_observation"):
            gate.review(self.file, approved=False)

    def test_cli_fails_before_transport(self):
        for cmd, options in [("blender-stills", ["--out-dir", str(self.root), "--frames", "1"]),
                             ("blender-render", ["--frame-start", "1", "--frame-end", "20",
                                                 "--output", str(self.root/"out.mp4")])]:
            with self.subTest(cmd=cmd), mock.patch.object(colab_cli, "resolve_transport") as transport, contextlib.redirect_stderr(io.StringIO()):
                argv = [cmd, "-s", "fixture", "--blend", str(self.scene), "--allow-proxy"] + options
                self.assertEqual(colab_cli.main(argv), 2)
                transport.assert_not_called()

    def test_direct_sequence_cannot_spend_a_sample_only_approval(self):
        packet = self.packet(through="sample")
        self.assertEqual(gate.review(self.file), packet)
        with self.assertRaisesRegex(ValueError, "not authorized through episode"):
            gate.review(self.file, self.scene)

    def test_layered_shot_needs_actual_layer_finding(self):
        packet = self.packet(layered=True)
        self.assertEqual(gate.review(self.file, self.scene), packet)
        packet["checks"].pop("layered_environment")
        self.ref("review.json", packet)
        with self.assertRaisesRegex(KeyError, "layered_environment"):
            gate.review(self.file, approved=False)

    def test_direct_cli_cannot_use_partial_review_for_a_mixed_sequence(self):
        from tests_story_fixture import fixture
        story = str(fixture(self.root / "story.txt"))
        args = ["blender-render", "-s", "fixture", "--blend", str(self.scene), "--frame-start", "1",
                "--frame-end", "80", "--visual-review", str(self.file), "--story-script", story,
                "--output", str(self.root / "film.mp4")]
        for ids in (["n"], ["s"], ["s", "n"]):
            packet = self.packet(layered=True, mixed=True, reviewed=ids)
            self.assertEqual(gate.review(self.file), packet)  # Individual review of that family is still valid.
            with self.subTest(ids=ids), mock.patch.object(colab_cli, "resolve_transport",
                    return_value={"available": False}) as tx, contextlib.redirect_stderr(io.StringIO()):
                if len(ids) < 2:
                    self.assertEqual(colab_cli.main(args), 2)
                    tx.assert_not_called()
                else:
                    self.assertEqual(colab_cli.main(args), 1)
                    tx.assert_called_once()

    def test_layered_finding_must_identify_real_reviewed_frame_and_layers(self):
        packet = self.packet(layered=True)
        proof = packet["checks"]["layered_environment"]
        for field, value in (("frame_sha256", "f"*64), ("shot_id", "other"), ("layers", {"far":"wall"})):
            original = proof[field]
            proof[field] = value
            self.ref("review.json", packet)
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "layered environment"):
                gate.review(self.file, approved=False)
            proof[field] = original

    def test_present_then_approve(self):
        packet = self.packet()
        self.assertEqual(gate.review(self.file, self.scene), packet)
        approval = gate.read(self.root/"creator.json")
        packet["approval"] = self.ref("creator.json",dict(approval, formal_evidence=False))
        self.ref("review.json",packet)
        with self.assertRaisesRegex(ValueError,"experimental"):
            gate.review(self.file, self.scene)
        packet.pop("approval")
        self.ref("review.json", packet)
        gate.review(self.file, approved=False)
        with self.assertRaises(KeyError):
            gate.review(self.file)

    def test_no_self_review_no_hidden_joints_no_reused_frames(self):
        packet = self.packet()
        for mutate in (lambda p:p.update(reviewer="Fixture A"), lambda p:p.update(blockers=["occluded"]),
                       lambda p:p["frames"][1]["landmarks"].update(joint=[1920, 200]),
                       lambda p:p["frames"][2].update(p["frames"][0]),
                       lambda p:p["checks"].pop("wall_thickness"),
                       lambda p:p["checks"]["materials"].update(decision="fail"),
                       lambda p:p["frames"][0].update(defects=["toy-like"])):
            candidate = json.loads(json.dumps(packet))
            mutate(candidate)
            self.ref("review.json", candidate)
            with self.assertRaises(gate.INVALID):
                gate.review(self.file, approved=False)

    def test_changes_invalidate(self):
        packet = self.packet()
        packet["checks"]["lighting"]["observation"] = "changed observations"
        self.ref("review.json", packet)
        with self.assertRaisesRegex(ValueError, "sign-off"):
            gate.review(self.file)
        for file in ("episode-g1.json", "g1.json", "test.blend", "1.png", "2.png", "6.png",
                     "plan.json", "host-review.json", "first.json", "stills.json", "audit.json"):
            target = self.root / file
            original = target.read_bytes()
            target.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "stale evidence"):
                gate.review(self.file, approved=False)
            target.write_bytes(original)

    def test_end_to_end_offline_cli_before_transport(self):
        from tests_story_fixture import fixture
        story = str(fixture(self.root / "story.txt"))
        packet = self.packet()
        for name, opts in [
            ("blender-stills", ["--visual-plan", str(self.root / "plan.json"), "--story-script", story,
                                "--out-dir", str(self.root), "--host-review", str(self.host_file), "--frames", "7,42"]),
            ("blender-render", ["--visual-review", str(self.file), "--story-script", story, "--frame-start", "1",
                                "--frame-end", "40", "--output", str(self.root / "test.mp4")])
        ]:
            with self.subTest(cmd=name), mock.patch.object(colab_cli, "resolve_transport",
                    return_value={"available": False}) as transport, contextlib.redirect_stderr(io.StringIO()):
                args = [name, "-s", "fixture", "--blend", str(self.scene)] + opts
                self.assertEqual(colab_cli.main(args), 1)
                transport.assert_called_once()
                transport.reset_mock()
                if name == "blender-stills":
                    args[-1] = "1,2,3,4,5,6,7,8,9"
                else:
                    packet["frames"][1]["defects"] = ["connection hidden by shell"]
                    self.ref("review.json", packet)
                self.assertEqual(colab_cli.main(args), 2)
                transport.assert_not_called()

    def test_checkpoints_and_stage_fail_closed(self):
        from stage_checks import check_stage
        import deliver_episode
        data = {"shots": [{"id": "A", "modality": "controlled_3d"}]}
        for stage in ("G3", "G4", "G5", "G6", "G7"):
            errors = check_stage(data, self.root, stage)
            self.assertTrue(any("visual_reviews" in e for e in errors), (stage, errors[:2]))
        packet = self.ref("episode.json", data)
        video = self.root / "synthetic.mp4"
        video.write_bytes(b"synthetic")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = deliver_episode.main(["stage", "--slug", "test-visual", "--target", "review-pending",
                "--local-only", "--local-out-dir", str(self.root / "stage"), "--master", str(video),
                "--episode-json", str(self.root / packet["file"])])
        self.assertEqual(rc, 2)
        self.assertIn("visual_reviews", out.getvalue())
        self.assertFalse((self.root / "stage" / "test-visual").exists())

    def test_episode_scope(self):
        data = {"shots":[dict(id="s", modality="ai_generated")]}
        c = Checks(data, self.root)
        gate.episode(c)
        self.assertEqual(c.errors, [])
        data["shots"][0]["modality"] = "controlled_3d"
        gate.episode(c)
        self.assertTrue(c.errors)
        self.packet()
        data.update(self.g1)
        data.update(execution=dict(visual_reviews=[self.ref("review.json")]))
        c = Checks(data, self.root)
        gate.episode(c)
        self.assertEqual(c.errors, [])
        data["episode_id"] = "different"
        c = Checks(data, self.root)
        gate.episode(c)
        self.assertTrue(c.errors)
        data["episode_id"] = self.g1["episode_id"]
        data["shots"][0]["id"] = "different"
        gate.episode(c)
        self.assertTrue(c.errors)
