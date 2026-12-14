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

    def packet(self, *, through="episode", layered=False, mixed=False, reviewed=None):
        blend = self.ref("test.blend")
        audit = self.ref("audit.json", dict(strict=True, strict_passed=True,
                        profile="high_poly_industrial_v1", blend=blend))
        import check_episode
        recheck = mock.patch.object(check_episode, "check", return_value=([], []))
        self.recheck = recheck.start()
        self.addCleanup(recheck.stop)
        self.g1 = dict(brief=dict(roles=dict(producer="fixture A")),
                       shots=[dict(id="s", modality="controlled_3d")],
                       topic_alignment=dict(opening=dict(hook=dict(host_relation="part_of_host",
                           host_system="fixture vehicle", whole_to_part_bridge="track arm to mount"))),
                       design=dict(production_route="controlled_3d",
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
        design = self.ref("plan.json", plan)
        frames = [dict(self.picture(i+2), role=r, decision="pass", defects=[], visible=r+" visible",
                       scene_observation=r+" driveway", phone_read=r+" reduced", reference_comparison=r+" reference")
                  for i, r in enumerate(("host", "mechanism", "result"))]
        frames[1]["landmarks"] = dict(drive=[80, 50], joint=[140, 80], output=[330, 80], host=[120, 70])
        job = dict(width=1920, height=1080, proxy_mode=False, visual_plan_sha256=design["sha256"])
        stills = self.ref("stills.json", dict(status="completed", dry_run=False, uploads=[blend],
                          blender_stills=job, extracted_stills=frames))
        cover = self.picture(6)
        report = self.ref("compose.json", dict(files=dict(export=cover), typography=dict(palette="dark_terracotta")))
        checks = {k:dict(decision="pass", observation="inspected fixture " + k) for k in
                  "mounting motion_chain occlusion materials lighting muted_phone cover_read visible_environment host_continuity silent_causality wall_thickness section_continuity".split()}
        reviewed = reviewed or ["s"]
        if layered and "s" in reviewed:
            frames[0]["shot_id"] = "s"
            checks["layered_environment"] = dict(decision="pass", observation="fixture wheel stop ahead of door",
                shot_id="s", frame_sha256=frames[0]["sha256"], layers={"near":"wheel stop visible", "far":"garage behind"})
        packet = dict(plan=design, stills=stills, cover_report=report, cover=cover, frames=frames,
                      producer="fixture A", reviewer="fixture B", decision="pass", blockers=[], checks=checks, shot_ids=reviewed)
        (self.root / "reply.txt").write_text("synthetic approval", encoding="utf-8")
        packet["approval"] = self.ref("creator.json", dict(role="user", decision="approve_visuals",
                   review_sha256=gate.review_id(packet), message_reference="synthetic only", message_file=self.ref("reply.txt"), verbatim="synthetic approval"))
        self.ref("review.json", packet)
        return packet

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
        for file in ("episode-g1.json", "g1.json", "test.blend", "2.png", "6.png", "stills.json", "audit.json"):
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
                                "--out-dir", str(self.root), "--frames", "1,7,42"]),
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
        data["shots"][0]["id"] = "different"
        gate.episode(c)
        self.assertTrue(c.errors)
