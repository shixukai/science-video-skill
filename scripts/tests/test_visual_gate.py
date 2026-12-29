"""Core offline gate tests for scripts/visual_gate.py. Never use fixture records for production."""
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
        im = Image.new("RGB", (1920, 1080), (10 + i, 20 + i, 32 + i))
        ImageDraw.Draw(im).rectangle((100, 100, 300 + i, 400), fill="orange")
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
                                         layers={"near": "wheel stop", "far": "garage door"}))
            self.g1["design"]["cinematic_2d_background"].update(
                use=True, source="software fixture", treatment="separate passes",
                depth_and_occlusion="arm in front of door", composite_shots={"s": layer})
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
                            targets={k: "expected fixture " + k for k in gate.HOST_CHECKS})
        design = self.ref("plan.json", plan)
        frames = [dict(self.picture(i + 2), role=r, decision="pass", defects=[], visible=r + " visible",
                       scene_observation=r + " driveway", phone_read=r + " reduced", reference_comparison=r + " reference")
                  for i, r in enumerate(("host", "mechanism", "result"))]
        frames[1]["landmarks"] = dict(drive=[80, 50], joint=[140, 80], output=[330, 80], host=[120, 70])
        frames[0]["shot_id"] = reviewed[0]
        self.host_file = self.root / "host-review.json"
        host = self.ref("host-review.json", dict(
            plan=design, stills=self.ref("first.json", self.stills([(1, frames[0])], design)),
            frame=dict(self.ref("2.png"), shot_id=reviewed[0]), look_sha256=plan["look"]["sha256"],
            unannotated=True, phone_width=390, producer="fixture A", reviewer="fixture C",
            decision="pass", blockers=[], checks={key: dict(full="full fixture " + key,
                phone="phone fixture " + key, decision="pass", defects=[]) for key in gate.HOST_CHECKS}))
        stills = self.ref("stills.json", self.stills([(7, frames[1]), (42, frames[2])], design, host["sha256"]))
        cover = self.picture(6)
        report = self.ref("compose.json", dict(files=dict(export=cover), typography=dict(palette="dark_terracotta")))
        checks = {k: dict(decision="pass", observation="inspected fixture " + k) for k in
                  "mounting motion_chain occlusion materials lighting muted_phone cover_read visible_environment host_continuity silent_causality wall_thickness section_continuity".split()}
        if layered and "s" in reviewed:
            frames[0]["shot_id"] = "s"
            checks["layered_environment"] = dict(decision="pass", observation="fixture wheel stop ahead of door",
                shot_id="s", frame_sha256=frames[0]["sha256"], layers={"near": "wheel stop visible", "far": "garage behind"})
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
        for mutate in (lambda p: p.update(reviewer="Fixture A"), lambda p: p.update(blockers=["occluded"]),
                       lambda p: p["frames"][1]["landmarks"].update(joint=[1920, 200]),
                       lambda p: p["frames"][2].update(p["frames"][0]),
                       lambda p: p["checks"]["materials"].update(decision="fail")):
            candidate = json.loads(json.dumps(packet))
            mutate(candidate)
            self.ref("review.json", candidate)
            with self.assertRaises(gate.INVALID):
                gate.review(self.file, approved=False)

    def test_changes_invalidate_signoff_and_evidence(self):
        packet = self.packet()
        packet["checks"]["lighting"]["observation"] = "changed observations"
        self.ref("review.json", packet)
        with self.assertRaisesRegex(ValueError, "sign-off"):
            gate.review(self.file)
        for file in ("test.blend", "2.png", "plan.json", "host-review.json"):
            target = self.root / file
            original = target.read_bytes()
            target.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "stale evidence"):
                gate.review(self.file, approved=False)
            target.write_bytes(original)

    def test_one_opening_only_until_host_reviewed(self):
        from tests_story_fixture import fixture
        self.packet()
        story = str(fixture(self.root / "story.txt"))
        args = ["blender-stills", "-s", "fixture", "--blend", str(self.scene), "--story-script", story,
                "--visual-plan", str(self.root / "plan.json"), "--out-dir", str(self.root)]
        for spec, reviewed, allowed in (("first:1", False, True), ("7", False, False), ("7,42", True, True)):
            with (self.subTest(spec=spec, reviewed=reviewed),
                  mock.patch.object(colab_cli, "resolve_transport", return_value={"available": False}) as transport,
                  contextlib.redirect_stderr(io.StringIO())):
                flag = ["--host-review", str(self.host_file)] if reviewed else []
                self.assertEqual(colab_cli.main(args + ["--frames", spec] + flag), 1 if allowed else 2)
                self.assertEqual(transport.called, allowed)

    def test_end_to_end_offline_cli_before_transport(self):
        from tests_story_fixture import fixture
        story = str(fixture(self.root / "story.txt"))
        packet = self.packet()
        with mock.patch.object(colab_cli, "resolve_transport", return_value={"available": False}) as transport, contextlib.redirect_stderr(io.StringIO()):
            args = ["blender-render", "-s", "fixture", "--blend", str(self.scene), "--visual-review", str(self.file),
                    "--story-script", story, "--frame-start", "1", "--frame-end", "40", "--output", str(self.root / "test.mp4")]
            self.assertEqual(colab_cli.main(args), 1)
            transport.assert_called_once()
            transport.reset_mock()
            packet["frames"][1]["defects"] = ["connection hidden by shell"]
            self.ref("review.json", packet)
            self.assertEqual(colab_cli.main(args), 2)
            transport.assert_not_called()

    def test_checkpoints_and_stage_fail_closed(self):
        from stage_checks import check_stage
        import deliver_episode
        data = {"shots": [{"id": "A", "modality": "controlled_3d"}]}
        for stage in ("G3", "G5", "G7"):
            errors = check_stage(data, self.root, stage)
            self.assertTrue(any("visual_reviews" in e for e in errors), (stage, errors[:2]))
        packet = self.ref("episode.json", data)
        video = self.root / "synthetic.mp4"; video.write_bytes(b"synthetic")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = deliver_episode.main(["stage", "--slug", "test-visual", "--target", "review-pending",
                "--local-only", "--local-out-dir", str(self.root / "stage"), "--master", str(video),
                "--episode-json", str(self.root / packet["file"])])
        self.assertEqual(rc, 2)
        self.assertIn("visual_reviews", out.getvalue())

    def test_episode_scope_enforced(self):
        data = {"shots": [dict(id="s", modality="controlled_3d")]}
        c = Checks(data, self.root); gate.episode(c); self.assertTrue(c.errors)
        self.packet()
        data.update(self.g1, execution=dict(visual_reviews=[self.ref("review.json")]))
        c = Checks(data, self.root); gate.episode(c); self.assertEqual(c.errors, [])
        data["episode_id"] = "different"
        c = Checks(data, self.root); gate.episode(c); self.assertTrue(c.errors)

    def _delegated_approval(self, packet, *, approval_overrides=None, delegation_overrides=None):
        delegation_text = "2026-12-26 创作者常驻委托：全部视觉门禁审核交高级视觉审美总监拍板，不扩大成片交付、费用算力、外传或发布权限。"
        director_text = "高级视觉审美总监逐版实名审定：核对本包全部静帧与暗色封面后同意 visual_gate 放行。"
        (self.root / "delegation.txt").write_text(delegation_text, encoding="utf-8")
        (self.root / "director_reply.txt").write_text(director_text, encoding="utf-8")
        delegation = dict(
            granted_by="user",
            delegate="高级视觉审美总监",
            scope="visual_gate_review",
            active=True,
            revoked=False,
            expands_final_delivery=False,
            expands_spend_or_compute=False,
            expands_offsite_or_publish=False,
            source_reference="SOUL.md#L25 / MEMORY.md#L8",
            source_file=self.ref("delegation.txt"),
            verbatim=delegation_text,
        )
        if delegation_overrides:
            delegation.update(delegation_overrides)
        approval = dict(
            role="delegated_director",
            approver="高级视觉审美总监（审美总监）",
            decision="approve_visuals",
            review_sha256=gate.review_id(packet),
            message_reference="director-review-msg-001",
            message_file=self.ref("director_reply.txt"),
            verbatim=director_text,
            delegation=delegation,
        )
        if approval_overrides:
            approval.update(approval_overrides)
        return approval

    def test_user_and_delegated_director_positive_verify_and_episode(self):
        import runpy
        # Positive 1: original role="user" passes review(), visual_gate.py verify CLI and episode() unchanged.
        packet_user = self.packet()
        self.assertEqual(gate.review(self.file, self.scene), packet_user)
        out_user = io.StringIO()
        with (mock.patch.object(sys, "argv", ["visual_gate.py", "verify", str(self.file)]),
              contextlib.redirect_stdout(out_user)):
            runpy.run_path(str(Path(gate.__file__)), run_name="__main__")
        self.assertIn("verify " + gate.review_id(packet_user), out_user.getvalue())
        data_user = dict(self.g1, execution=dict(visual_reviews=[self.ref("review.json")]))
        checks_user = Checks(data_user, self.root)
        gate.episode(checks_user)
        self.assertEqual(checks_user.errors, [])

        # Positive 2: valid role="delegated_director" passes review(), visual_gate.py verify CLI and episode().
        packet_dir = self.packet()
        approval = self._delegated_approval(packet_dir)
        packet_dir["approval"] = self.ref("director_approval.json", approval)
        self.ref("review.json", packet_dir)
        self.assertEqual(gate.review(self.file, self.scene), packet_dir)
        out_dir = io.StringIO()
        with (mock.patch.object(sys, "argv", ["visual_gate.py", "verify", str(self.file)]),
              contextlib.redirect_stdout(out_dir)):
            runpy.run_path(str(Path(gate.__file__)), run_name="__main__")
        self.assertIn("verify " + gate.review_id(packet_dir), out_dir.getvalue())
        data_dir = dict(self.g1, execution=dict(visual_reviews=[self.ref("review.json")]))
        checks_dir = Checks(data_dir, self.root)
        gate.episode(checks_dir)
        self.assertEqual(checks_dir.errors, [])

    def test_delegated_director_negative_cases_rejected(self):
        # Negative 1: approver == producer (self-approval, case-insensitive / whitespace)
        # Negative 2: delegation.revoked = True
        # Negative 3: delegation.active = False
        # Negative 4: any expands_* = True
        # Negative 5: wrong scope or wrong granted_by
        # Negative 6: source_file tampered or verbatim mismatch
        # Negative 7: director message_file tampered or verbatim mismatch
        # Negative 8: stale review_sha256
        # Negative 9: unknown role
        # Negative 10: non-formal delegation marker or missing delegation
        cases = [
            ("self_approve_exact", dict(approver="fixture A"), None),
            ("self_approve_case_ws", dict(approver="  FIXTURE a  "), None),
            ("revoked_true", None, dict(revoked=True)),
            ("active_false", None, dict(active=False)),
            ("expands_final_delivery", None, dict(expands_final_delivery=True)),
            ("expands_spend_or_compute", None, dict(expands_spend_or_compute=True)),
            ("expands_offsite_or_publish", None, dict(expands_offsite_or_publish=True)),
            ("wrong_scope", None, dict(scope="all_reviews")),
            ("wrong_granted_by", None, dict(granted_by="producer")),
            ("delegation_verbatim_mismatch", None, dict(verbatim="篡改后的委托文本")),
            ("director_verbatim_mismatch", dict(verbatim="篡改后的总监回复"), None),
            ("stale_review_sha256", dict(review_sha256="0" * 64), None),
            ("unknown_role", dict(role="director"), None),
            ("non_formal_delegation", None, dict(formal_evidence=False)),
            ("missing_delegation", dict(delegation=None), None),
        ]
        for label, app_over, del_over in cases:
            with self.subTest(case=label):
                packet = self.packet()
                approval = self._delegated_approval(
                    packet, approval_overrides=app_over, delegation_overrides=del_over
                )
                packet["approval"] = self.ref("director_approval.json", approval)
                self.ref("review.json", packet)
                with self.assertRaises(gate.INVALID):
                    gate.review(self.file, self.scene)
                data = dict(self.g1, execution=dict(visual_reviews=[self.ref("review.json")]))
                checks = Checks(data, self.root)
                gate.episode(checks)
                self.assertTrue(checks.errors, f"expected episode() rejection for {label}")

        # Tampered source_file and tampered message_file on disk after binding SHA-256
        for fname in ("delegation.txt", "director_reply.txt"):
            with self.subTest(tampered=fname):
                packet = self.packet()
                approval = self._delegated_approval(packet)
                packet["approval"] = self.ref("director_approval.json", approval)
                self.ref("review.json", packet)
                (self.root / fname).write_text("tampered disk bytes", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "stale evidence"):
                    gate.review(self.file, self.scene)

    def test_blend_sha256_path_flexibility_and_current_g1_check(self):
        # Positive 1: identical .blend bytes copied to a different path pass plan() and review().
        packet = self.packet()
        copied_blend = self.root / "relocated_copy.blend"
        copied_blend.write_bytes(self.scene.read_bytes())
        self.assertEqual(gate.plan(self.root / "plan.json", copied_blend)["host"]["frame"], 1)
        self.assertEqual(gate.review(self.file, copied_blend, approved=False)["producer"], "fixture A")

        # Negative 1: mutated .blend bytes at another path still fail strictly!
        mutated_blend = self.root / "mutated.blend"
        mutated_blend.write_bytes(b"different-blend-bytes")
        with self.assertRaisesRegex(ValueError, "packed Blender"):
            gate.plan(self.root / "plan.json", mutated_blend)

        # Preserve older receipt bytes. Require a current check even with matching G1 bytes.
        plan_data = gate.read(self.root / "plan.json")
        g1_rec_file = plan_data["g1_receipt"]["file"]
        g1_ep_file = plan_data["g1_episode"]["file"]
        g1_rec = gate.read(self.root / g1_rec_file)
        g1_rec["validation_resources"] = {k: ("a" * 64) for k in g1_rec["validation_resources"]}
        plan_data["g1_receipt"] = self.ref(g1_rec_file, g1_rec)
        plan_ref = self.ref("plan.json", plan_data)
        self.assertEqual(gate.plan(self.root / "plan.json", self.scene)["host"]["frame"], 1)
        self.recheck.return_value = (['current evidence incomplete'], [])
        with self.assertRaisesRegex(ValueError, 'current evidence incomplete'):
            gate.plan(self.root / "plan.json", self.scene)
        self.recheck.return_value = ([], [])
        # Rebind the stills receipts to the historical plan.
        host_data = gate.read(self.root / "host-review.json")
        host_stills_file = host_data["stills"]["file"]
        host_stills = gate.read(self.root / host_stills_file)
        host_stills["blender_stills"]["visual_plan_sha256"] = plan_ref["sha256"]
        host_data["stills"] = self.ref(host_stills_file, host_stills)
        host_data["plan"] = plan_ref
        host_ref = self.ref("host-review.json", host_data)
        body_stills_file = packet["stills"]["file"]
        body_stills = gate.read(self.root / body_stills_file)
        body_stills["blender_stills"]["visual_plan_sha256"] = plan_ref["sha256"]
        body_stills["blender_stills"]["host_review_sha256"] = host_ref["sha256"]
        packet["plan"] = plan_ref
        packet["host_review"] = host_ref
        packet["stills"] = self.ref(body_stills_file, body_stills)
        self.ref("review.json", packet)
        self.assertEqual(gate.review(self.file, self.scene, approved=False)["producer"], "fixture A")

        # Negative 2: modifying g1_episode bytes still fails even on legacy G1 receipt!
        (self.root / g1_ep_file).write_text('{"tampered": true}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "stale evidence"):
            gate.review(self.file, self.scene, approved=False)

        # Positive 3: concise non-placeholder notes pass, while placeholder notes still fail!
        packet2 = self.packet()
        packet2["checks"]["silent_causality"]["observation"] = "杆件推动锁舌退回"
        self.ref("review.json", packet2)
        gate.review(self.file, self.scene, approved=False)
        packet2["checks"]["silent_causality"]["observation"] = "pass"
        self.ref("review.json", packet2)
        with self.assertRaisesRegex(ValueError, "specific observation required"):
            gate.review(self.file, self.scene, approved=False)


if __name__ == "__main__":
    unittest.main()
