"""Core synthetic provenance tests for scripts/native_render_sources.py."""
import contextlib
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import blender_batch as batch
import colab_cli
from native_render_sources import load_source
from stage_checks import Checks
import test_visual_gate


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def fixture_movie(path, size=1080, pattern="testsrc2"):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi",
                    "-i", f"{pattern}=size={size}x{size}:rate=25", "-frames:v", "3",
                    "-c:v", "libx264", "-preset", "ultrafast", "-threads", "2",
                    "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709",
                    "-color_primaries", "bt709", "-color_trc", "bt709", str(path)], check=True)


def ref(path, root):
    return {"file": path.relative_to(root).as_posix(), "sha256": batch.file_hash(path)}


def model(root, name="test.blend"):
    scene = root / name
    scene.write_bytes(b"BLENDER-v450" + b"synthetic fixture")
    report = root / "import.json"
    batch.write(report, dict(kind="geometry_import", schema_version=1, status="pass",
                             source=ref(scene, root), importer="synthetic", importer_version="1",
                             mesh_count=1, vertex_count=3, face_count=1))
    return dict(id="part", kind="model_3d", **ref(scene, root),
                origin={"geometry_import": ref(report, root)})


def reviewed_episode(root):
    fixture = test_visual_gate.VisualGateTests()
    fixture.root = root
    fixture.scene = root / "test.blend"
    fixture.file = root / "review.json"
    g1_refs = fixture.g1_refs
    asset = model(root)

    def with_model():
        fixture.g1["assets"] = [asset]
        fixture.g1["shots"][0]["asset_ids"] = [asset["id"]]
        return g1_refs()

    fixture.g1_refs = with_model
    try:
        fixture.packet()
    finally:
        fixture.doCleanups()
    fixture.g1["execution"] = {"visual_reviews": [ref(fixture.file, root)]}
    return fixture.g1


class SourceCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "episode"
        self.root.mkdir()
        self.source = dict(id="take", asset_id="part")

    def load(self, frames=frozenset({150, 151, 152}), fps=25, phase="sample"):
        return load_source(self.checks, self.source, phase=phase, fps=fps, used_frames=frames)

    def enable_reuse(self):
        data = self.checks.data
        schedule = self.root / "reuse.json"
        batch.write(schedule, {"kind": "native_scene_reuse"})
        data["design"]["native_scene_reuse"] = ref(schedule, self.root)
        self.source["visual_review_sha256"] = data["execution"]["visual_reviews"][0]["sha256"]
        gate = SimpleNamespace(require_packet=Mock(return_value=None))
        self.enterContext(patch.dict(sys.modules, {"native_scene_reuse": gate}))
        return gate.require_packet

    def assert_inputs(self, result, required):
        hashes = result["input_files"]
        self.assertTrue(set(required) <= hashes.keys(), set(required) - hashes.keys())


class SyntheticFrames:
    def build(self, spec):
        pass

    def set_frame(self, frame, spec):
        self.frame = frame
        self.size = spec["render"]["width"], spec["render"]["height"]
        settings = dict(engine="CYCLES", device="CPU", samples=2, width=self.size[0], height=self.size[1],
                        fps=25, fps_base=1.0, format="PNG", color_mode="RGBA", persistent_data=True,
                        cycles=dict(use_denoising=True, denoising_use_gpu=False, denoiser="OPENIMAGEDENOISE"),
                        blender_version="4.5 fixture", blender_build_hash="synthetic",
                        appearance_binding_check=dict(status="bindings_checked", quality="unreviewed",
                                                      surface_objects=1, materials=1, bindings=1,
                                                      binding_sha256=sha(b"fixture material")))
        return {}, settings

    def render(self, path):
        Image.new("RGBA", self.size, (self.frame, 80, 90, 255)).save(path, compress_level=1)


class BatchTests(SourceCase):
    def setUp(self):
        super().setUp()
        self.asset = model(self.root)
        self.checks = Checks({"assets": [self.asset]}, self.root)
        (self.root / "blender.exe").write_bytes(b"non-executable fixture")
        (self.root / "material.txt").write_text("synthetic material", encoding="utf-8")
        self.spec = dict(schema_version=1, job_id="native", purpose="appearance",
                         blend="test.blend", blender_executable="blender.exe", inputs=["material.txt"],
                         output_dir="native", frames="150:152",
                         render=dict(engine="CYCLES", device="CPU", samples=2, width=1080, height=1080, fps=25))
        self.output = self.root / "native"

    def prepare(self, job_name="prepared.json"):
        spec, job = self.root / "spec.json", self.root / job_name
        batch.write(spec, self.spec)
        self.job = batch.prepare(spec, job)
        self.source.update(kind="blender_batch", job=ref(job, self.root))
        with contextlib.redirect_stdout(io.StringIO()):
            batch.execute(self.job, SyntheticFrames())

    def replace_job(self):
        self.job["signature"] = batch.digest(self.job["spec"])
        path = self.root / "prepared.json"
        batch.write(path, self.job)
        self.source["job"] = ref(path, self.root)

    def test_no_proxy_or_workbench_job_and_no_false_frame_readback(self):
        self.prepare()
        path = self.output / "frame_000151.json"
        original = batch.read(path)
        for change in ({"engine": "BLENDER_WORKBENCH"}, {"height": 720}, {"appearance_binding_check": {}}):
            record = deepcopy(original)
            record["actual_render"].update(change)
            batch.write(path, record)
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.load()

    def test_changed_owner_job_asset_and_completion_state(self):
        self.prepare()
        for name in ("native/job.json", "test.blend", "native/frame_000151.png"):
            p = self.root / name
            original = p.read_bytes()
            p.write_bytes(b"{}")
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.load()
            p.write_bytes(original)
        state = batch.read(self.output / "state.json")
        state["status"] = "inputs_changed"
        batch.write(self.output / "state.json", state)
        with self.assertRaisesRegex(ValueError, "completed state"):
            self.load()

    def test_current_hashes_cannot_turn_corrupt_or_repeated_png_into_a_sequence(self):
        self.prepare()
        for n in (151, 152):
            image, receipt = batch.frame_paths(self.output, n, self.job["spec"])
            image.write_bytes((self.output / "frame_000150.png").read_bytes())
            record = batch.read(receipt)
            record["sha256"] = record["validation"]["sha256"] = batch.file_hash(image)
            batch.write(receipt, record)
        with self.assertRaisesRegex(ValueError, "repeated still"):
            self.load()
        image.write_bytes(b"not a PNG")
        record["sha256"] = record["validation"]["sha256"] = batch.file_hash(image)
        batch.write(receipt, record)
        with self.assertRaisesRegex(ValueError, "PNG"):
            self.load()

    def test_rejects_outside_inputs_and_sparse_single_frame(self):
        self.prepare()
        outside = self.root.parent / "external.txt"
        outside.write_text("external", encoding="utf-8")
        self.job["spec"]["inputs"][str(outside)] = batch.file_hash(outside)
        self.replace_job()
        with self.assertRaisesRegex(ValueError, "outside episode"):
            self.load()
        self.spec.update(frames=[150, 152], output_dir="native_sparse")
        self.output = self.root / "native_sparse"
        self.prepare("prepared_sparse.json")
        with self.assertRaisesRegex(ValueError, "sparse"):
            self.load({150, 152})


class ColabTests(SourceCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.fixture = Path(tmp.name).resolve()
        cls.data = reviewed_episode(cls.fixture)
        movie = cls.fixture / "test.mp4"
        if shutil.which("ffmpeg"):
            fixture_movie(movie)
        else:
            movie.write_bytes(b"non-media for receipt-only tests")

    def setUp(self):
        super().setUp()
        shutil.copytree(self.fixture, self.root, dirs_exist_ok=True)
        self.checks = Checks(deepcopy(self.data), self.root)
        self.movie = self.root / "test.mp4"
        self.blend = self.root / "test.blend"
        self.source.update(kind="colab_blender", media=ref(self.movie, self.root))
        self.receipt = self.make_receipt()

    def make_receipt(self, *, first=150, end=152, strict=True, warning=False, size=1080, heuristic=None):
        def transfer(name, raw):
            return dict(remote="/content/" + name, bytes=len(raw), sha256=sha(raw))

        args = dict(frame_start=first, frame_end=end, fps=25, width=size, height=size, samples=8, shards=2,
                    modeling_profile=colab_cli.MODELING_PROFILE_HIGH_POLY, adaptive_threshold=0.015)
        job = dict(args, selected_backend="CUDA", min_scene_triangles=50000, strict_modeling_audit=strict)
        script = colab_cli._build_remote_blender_driver(
            **args, backend="CUDA", min_scene_triangles=50000, strict_modeling_audit=strict,
            crf=15, strict_heuristics=bool(heuristic), blender_url=colab_cli.DEFAULT_BLENDER_LINUX_URL, remote_blend="/content/test.blend",
            remote_mp4="/content/test_render.mp4", remote_meta="/content/test_meta.json")
        script_bytes = script.replace("\n", "\r\n").encode("utf-8")
        denoise = colab_cli.DEFAULT_DENOISING_INPUT_PASSES
        job.update(blend=str(self.blend), visual_review_sha256=batch.file_hash(self.root / "review.json"),
                   proxy_mode=size < 1080, denoising_input_passes=denoise)
        warnings = [dict(code="low_poly_scene", severity="warning")] if warning else []
        audit = dict(schema_version=1, review_status="technical_screening_only_not_visual_acceptance",
                     profile=args["modeling_profile"], passed=True, strict_passed=not warning, warnings=warnings,
                     blocking_issues=[], thresholds=dict(require_packed=True, shards=2, min_scene_triangles=50000),
                     summary=dict(mesh_object_count=2, evaluated_triangle_count=30000 if warning else 60000, frame=first,
                                  unpacked_external_image_count=0, missing_library_count=0,
                                  camera_staging=dict(fps=25, frame_start=0, frame_end=200)))
        if heuristic is not None:
            audit["thresholds"]["strict_heuristics"] = heuristic
        meta = dict(args, total_frames=end - first + 1, denoising_input_passes=denoise,
                    requested_backend="CUDA", gpu="synthetic T4", blender_version="Blender 4.5 fixture",
                    industrial_modeling_audit=audit, mp4_bytes=self.movie.stat().st_size, remote_elapsed_s=1.2)
        upload = dict(transfer("test.blend", self.blend.read_bytes()), local=str(self.blend))
        movie = dict(transfer("test_render.mp4", self.movie.read_bytes()), local=str(self.movie))
        sidecar = dict(transfer("test_meta.json", json.dumps(meta, indent=2).encode("utf-8")),
                       local=str(self.root.parent / "test_meta.json"))
        driver = str(self.root.parent / "test_driver.py")
        commands = [["colab", "upload", "-s", "test", upload["local"], upload["remote"]],
                    ["colab", "exec", "-s", "test", "--timeout", "0", "-f", driver],
                    ["colab", "download", "-s", "test", movie["remote"], movie["local"]],
                    ["colab", "download", "-s", "test", sidecar["remote"], sidecar["local"]]]
        return dict(schema_version=1, source_id="google-colab-cli", usage_mode="runtime", dry_run=False,
                    compute_node=dict(selected="colab_cli", access_mode="google_colab_cli",
                                      transport="native", requested_gpu="T4", session="test", reuse_session=True),
                    script=dict(sha256=sha(script_bytes), bytes=len(script_bytes), local=driver),
                    planned_commands=commands, timings_s=dict(upload=0.5, execute=1.5, download=0.5, total=2.5),
                    exec_stdout_tail="COLAB_BLENDER_META=" + json.dumps(meta),
                    uploads=[upload], downloads=[movie, sidecar], error=None, exec_returncode=0,
                    total_upload_bytes=upload["bytes"] + len(script_bytes),
                    total_download_bytes=movie["bytes"] + sidecar["bytes"],
                    status="completed", review_status="complete_unreviewed",
                    blender_render=job, remote_blender_meta=meta)

    def save(self, receipt=None):
        path = self.root / "receipt.json"
        batch.write(path, receipt if receipt is not None else self.receipt)
        self.source["receipt"] = ref(path, self.root)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg and ffprobe")
    def test_real_decode_nonzero_native_offset_and_bound_dependencies(self):
        self.save()
        result = self.load()
        self.assertEqual(result["video"], self.movie)
        self.assertEqual((result["first"], result["last"], result["fps"]), (150, 152, 25.0))
        self.assert_inputs(result, {"receipt.json", "test.mp4", "test.blend", "review.json", "plan.json"})
        self.assertEqual(self.checks.errors, [])

    def test_mixed_colab_records(self):
        for extra in (dict(kind="prototype_display_only", formal_evidence=False), dict(kind="surface_study_only_v1"),
                      dict(purpose="G1-A"), dict(formal_evidence=0)):
            self.save(dict(self.receipt, **extra))
            with self.assertRaisesRegex(ValueError, "experimental"):
                self.load()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg and ffprobe")
    def test_driver_generations_and_parameter_binding(self):
        # Independent CRLF fingerprints from the two archived source revisions.
        for size, digest in ((53724, "65cf91a0f4420da9b7e1f795b6338d0cda81b28fbafe22abc43f7c0a3ccc1372"),
                             (59022, "551ddbff8d8ee844230a847f95922bc7e35da1aa573aada7c2148483b4d03695")):
            old = deepcopy(self.receipt)
            old["script"].update(bytes=size, sha256=digest)
            old["total_upload_bytes"] = old["uploads"][0]["bytes"] + size
            self.save(old)
            self.assertEqual(self.load()["video"], self.movie)
            old["script"]["sha256"] = "0"*64
            self.save(old)
            with self.assertRaisesRegex(ValueError, "script hash"):
                self.load()
        # Removing the four candidate lines alone does not reproduce a supported driver.
        partial = deepcopy(self.receipt)
        partial["script"].update(bytes=59287, sha256="bbc98bdde6f63203f53b3e362c3f088be9e8d06d7cdb17d02af3e8949448f90c")
        partial["total_upload_bytes"] = partial["uploads"][0]["bytes"] + 59287
        self.save(partial)
        with self.assertRaisesRegex(ValueError, "script hash"):
            self.load()
        # strict_modeling_audit=False still blocks; physical hard faults still block;
        # advisory heuristic warnings (passed=True, blocking_issues=[]) pass in 2.9.0.
        self.save(self.make_receipt(strict=False))
        with self.assertRaises(ValueError):
            self.load()
        hard_fault = self.make_receipt(warning=False)
        meta_data = hard_fault["remote_blender_meta"]
        meta_data["industrial_modeling_audit"]["passed"] = False
        meta_data["industrial_modeling_audit"]["blocking_issues"] = [{"code": "missing_linked_libraries"}]
        raw_meta = json.dumps(meta_data, indent=2).encode("utf-8")
        hard_fault["downloads"][1].update(bytes=len(raw_meta), sha256=sha(raw_meta))
        hard_fault["total_download_bytes"] = hard_fault["downloads"][0]["bytes"] + len(raw_meta)
        hard_fault["exec_stdout_tail"] = "COLAB_BLENDER_META=" + json.dumps(meta_data)
        self.save(hard_fault)
        with self.assertRaises(ValueError):
            self.load()
        self.save(self.make_receipt(warning=True))
        self.assertEqual(self.load()["video"], self.movie)
        for strict in (False, True):
            receipt = self.make_receipt(heuristic=strict)
            self.save(receipt)
            self.assertEqual(self.load()["video"], self.movie)
            job = receipt["blender_render"]
            job.update(driver_version="cycles-sequence-2.7", crf=15, strict_heuristics=strict)
            self.save(receipt)
            self.assertEqual(self.load()["video"], self.movie)
            for change in (dict(crf=14), dict(driver_version="unknown"), dict(strict_heuristics=not strict)):
                self.save(dict(receipt, blender_render=dict(job, **change)))
                with self.assertRaises(ValueError):
                    self.load()

    def test_rejects_dry_run_proxy_or_unsuccessful_receipts(self):
        for change in ({"dry_run": True}, {"status": "download_failed"}, {"exec_returncode": 1},
                       {"blender_render": dict(self.receipt["blender_render"], proxy_mode=True)}):
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                self.save(dict(self.receipt, **change))
                self.load()

    def test_relabelled_or_changed_download_is_not_original_media(self):
        self.save()
        renamed = self.root / "renamed.mp4"
        shutil.copyfile(self.movie, renamed)
        self.source["media"] = ref(renamed, self.root)
        with self.assertRaisesRegex(ValueError, "download"):
            self.load()
        self.movie.write_bytes(b"other video")
        self.source["media"] = ref(self.movie, self.root)
        with self.assertRaisesRegex(ValueError, "download"):
            self.load()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg and ffprobe")
    def test_still_reencoded_as_movie_or_renamed_still_fails(self):
        self.movie = self.root / "static.mp4"
        fixture_movie(self.movie, pattern="color")
        self.source["media"] = ref(self.movie, self.root)
        self.save(self.make_receipt())
        with self.assertRaisesRegex(ValueError, "repeated still"):
            self.load()
        shutil.copyfile(self.root / "2.png", self.movie)
        self.source["media"] = ref(self.movie, self.root)
        self.save(self.make_receipt())
        with self.assertRaisesRegex(ValueError, "decoded"):
            self.load()

    def test_reuse_colab_requires_matching_source_and_receipt_review(self):
        self.save()
        gate = self.enable_reuse()
        digest = self.source.pop("visual_review_sha256")
        with self.assertRaisesRegex(ValueError, "visual_review_sha256"):
            self.load()
        self.source["visual_review_sha256"] = digest
        frozen = json.loads((self.root / "episode-g1.json").read_text(encoding="utf-8"))
        with patch("native_render_sources._probe"):
            result = self.load()
        gate.assert_called_once_with(self.checks.data, self.root, frozen, digest, "part")
        self.assertEqual(result["visual_review_sha256"], digest)

    def test_delegated_director_approval_accepted_and_self_approval_rejected(self):
        import visual_gate
        delegation_text = "创作者委托视觉审美总监逐版审定 visual_gate，不扩大其他权限。"
        director_text = "高级视觉审美总监逐版实名审定通过本视觉门禁包。"
        del_file = self.root / "delegation.txt"
        dir_file = self.root / "director_reply.txt"
        del_file.write_text(delegation_text, encoding="utf-8")
        dir_file.write_text(director_text, encoding="utf-8")
        review_path = self.root / "review.json"
        packet = json.loads(review_path.read_text(encoding="utf-8"))
        approval = dict(
            role="delegated_director",
            approver="高级视觉审美总监",
            decision="approve_visuals",
            review_sha256=visual_gate.review_id(packet),
            message_reference="director-msg-native-1",
            message_file=ref(dir_file, self.root),
            verbatim=director_text,
            delegation=dict(
                granted_by="user",
                delegate="高级视觉审美总监",
                scope="visual_gate_review",
                active=True,
                revoked=False,
                expands_final_delivery=False,
                expands_spend_or_compute=False,
                expands_offsite_or_publish=False,
                source_reference="SOUL.md#L25 / MEMORY.md#L8",
                source_file=ref(del_file, self.root),
                verbatim=delegation_text,
            ),
        )
        app_path = self.root / "director_approval.json"
        batch.write(app_path, approval)
        packet["approval"] = ref(app_path, self.root)
        batch.write(review_path, packet)
        self.checks.data["execution"]["visual_reviews"] = [ref(review_path, self.root)]
        self.receipt["blender_render"]["visual_review_sha256"] = batch.file_hash(review_path)
        self.save()
        with patch("native_render_sources._probe"):
            result = self.load()
        self.assert_inputs(result, {"director_approval.json", "director_reply.txt", "delegation.txt"})
        # Self-approval (approver == producer) must be rejected in native_render_sources too
        approval["approver"] = packet["producer"]
        batch.write(app_path, approval)
        packet["approval"] = ref(app_path, self.root)
        batch.write(review_path, packet)
        self.checks.data["execution"]["visual_reviews"] = [ref(review_path, self.root)]
        self.receipt["blender_render"]["visual_review_sha256"] = batch.file_hash(review_path)
        self.save()
        with self.assertRaisesRegex(ValueError, "self-approval"):
            with patch("native_render_sources._probe"):
                self.load()


if __name__ == "__main__":
    unittest.main()
