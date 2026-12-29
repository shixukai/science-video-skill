"""Core offline smoke tests for scripts/blender_batch.py."""
import copy
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import blender_batch as batch


def png(path, width=8, height=6):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) +
                     chunk(b"IDAT", zlib.compress((b"\0" + b"\x44\x88\xcc" * width) * height)) + chunk(b"IEND", b""))


class FakeRenderer:
    def __init__(self, fail=None, change=None):
        self.fail = fail; self.change = change; self.builds = 0; self.frames = []

    def build(self, spec):
        self.builds += 1

    def set_frame(self, frame, spec):
        self.frame = frame
        return {"anchor": [0.25, 0.5]}, {"engine": "synthetic_fixture"}

    def render(self, path):
        self.frames.append(self.frame); png(path)
        if self.change:
            self.change.write_text("changed", encoding="utf-8")
        if self.frame == self.fail:
            raise RuntimeError("synthetic interrupted frame")


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "scene.py").write_text("# synthetic declared source\n", encoding="utf-8")
        (self.root / "material.txt").write_text("original", encoding="utf-8")
        (self.root / "blender-fixture.exe").write_bytes(b"synthetic non-executable fixture")
        self.spec = {"schema_version": 1, "job_id": "fixture-v1", "purpose": "motion_preview",
                     "driver": "scene.py", "blender_executable": "blender-fixture.exe",
                     "inputs": ["material.txt"], "output_dir": "frames",
                     "frames": "1:4", "render": {"engine": "CYCLES", "device": "CPU", "samples": 2,
                                                  "width": 8, "height": 6, "fps": 25}}
        self.job = self.prepare()

    def prepare(self, name="job.json"):
        (self.root / "spec.json").write_text(json.dumps(self.spec), encoding="utf-8")
        return batch.prepare(self.root / "spec.json", self.root / name)

    def prepare_repair(self, budget=1):
        self.scope = {"schema_version": 1, "task_id": "fixture-repair",
                      "issue": "Cutaway closes too early; keep the opening visible throughout the sweep",
                      "output_root": "repair-outputs", "frames": "1:4", "fps": 25,
                      "max_diagnostic_batches": budget}
        (self.root / "repair-scope.json").write_text(json.dumps(self.scope), encoding="utf-8")
        self.spec.update(repair_scope="repair-scope.json", output_dir="repair-outputs/v1")
        return self.prepare("repair-job.json")

    def test_build_once_and_every_native_frame(self):
        renderer = FakeRenderer(); result = batch.execute(self.job, renderer)
        self.assertEqual(renderer.builds, 1); self.assertEqual(renderer.frames, [1, 2, 3, 4])
        self.assertEqual(result["status"], "complete_unreviewed")
        self.assertEqual(result["valid_frames"], 4)

    def test_interruption_resumes_missing_frames_and_preserves_partial_output(self):
        with self.assertRaises(RuntimeError):
            batch.execute(self.job, FakeRenderer(fail=3))
        first = self.root / "frames/frame_000001.png"; before = first.stat().st_mtime_ns
        renderer = FakeRenderer(); result = batch.execute(self.job, renderer, resume=True)
        self.assertEqual(renderer.frames, [3, 4]); self.assertEqual(result["reused_frames"], 2)
        self.assertEqual(first.stat().st_mtime_ns, before)
        self.assertTrue(list((self.root / "frames/invalid").rglob("frame_000003.png")))

    def test_completed_resume_does_not_build_or_render(self):
        batch.execute(self.job, FakeRenderer()); renderer = FakeRenderer()
        result = batch.execute(self.job, renderer, resume=True)
        self.assertEqual(renderer.builds, 0); self.assertEqual(renderer.frames, [])
        self.assertEqual(result["reused_frames"], 4)

    def test_corrupt_frame_is_preserved_and_only_it_is_replaced(self):
        batch.execute(self.job, FakeRenderer())
        (self.root / "frames/frame_000002.png").write_bytes(b"corrupt")
        renderer = FakeRenderer(); batch.execute(self.job, renderer, resume=True)
        self.assertEqual(renderer.frames, [2])
        self.assertTrue(list((self.root / "frames/invalid").rglob("frame_000002.png")))

    def test_changed_input_binary_or_signature_blocks_resume(self):
        batch.execute(self.job, FakeRenderer())
        changed = copy.deepcopy(self.job); changed["spec"]["render"]["samples"] = 10
        with self.assertRaises(ValueError):
            batch.execute(changed, FakeRenderer())
        self.spec["render"]["samples"] = 9; job2 = self.prepare("job2.json")
        with self.assertRaises(ValueError):
            batch.execute(job2, FakeRenderer(), resume=True)
        (self.root / "blender-fixture.exe").write_bytes(b"another executable")
        with self.assertRaises(ValueError):
            batch.execute(self.job, FakeRenderer(), resume=True)

    def test_lock_and_unowned_output_protection(self):
        with batch.job_lock(self.root / "frames"):
            with self.assertRaises(RuntimeError):
                batch.execute(self.job, FakeRenderer())
        output = self.root / "frames"; output.mkdir(exist_ok=True); note = output / "my-file.txt"; note.write_text("keep")
        with self.assertRaises(ValueError):
            batch.execute(self.job, FakeRenderer())
        self.assertEqual(note.read_text(), "keep")

    def test_repair_budget_and_frozen_scope_cannot_be_reset(self):
        job = self.prepare_repair()
        batch.execute(job, FakeRenderer(), selected="1,4")
        (self.root / "scene.py").write_text("# changed scene version\n", encoding="utf-8")
        self.spec.update(job_id="fixture-v2", output_dir="repair-outputs/v2")
        changed = self.prepare("repair-job-v2.json"); renderer = FakeRenderer()
        with self.assertRaisesRegex(ValueError, "budget exhausted"):
            batch.execute(changed, renderer, selected="2,3")
        self.assertEqual(renderer.builds, 0)


if __name__ == "__main__":
    unittest.main()
