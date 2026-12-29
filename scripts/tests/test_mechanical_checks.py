"""Core offline smoke tests for scripts/mechanical_checks.py."""
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mechanical_checks import (
    _aggregate_intervals,
    check_glb_export,
    check_loop_seam,
    gear_residuals,
    loop_symmetry_error,
    monotonic_check,
    sweep,
)


def _write_rgb_png(path: Path, width: int, height: int, row_fn) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(row_fn(y))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 1)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def _build_synthetic_glb(path: Path, *, positions=None, indices=None, rotations=None):
    positions = positions if positions is not None else [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)]
    normals = [(0.0, 0.0, 1.0)] * len(positions)
    indices = indices if indices is not None else [0, 1, 2]
    times = [0.0, 0.5, 1.0]
    rotations = rotations if rotations is not None else [
        (0.0, 0.0, 0.0, 1.0),
        (0.0, 0.0, math.sin(math.pi / 2), math.cos(math.pi / 2)),
        (0.0, 0.0, 0.0, -1.0),
    ]
    blob = bytearray()
    views, accessors = [], []

    def add_view(raw_bytes: bytes) -> int:
        pad = (-len(blob)) % 4
        if pad:
            blob.extend(b"\x00" * pad)
        offset = len(blob)
        blob.extend(raw_bytes)
        views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(raw_bytes)})
        return len(views) - 1

    def add_acc(bv_idx: int, count: int, comp: int, kind: str) -> int:
        accessors.append({"bufferView": bv_idx, "componentType": comp, "count": count, "type": kind})
        return len(accessors) - 1

    pos_acc = add_acc(add_view(b"".join(struct.pack("<3f", *p) for p in positions)), len(positions), 5126, "VEC3")
    nrm_acc = add_acc(add_view(b"".join(struct.pack("<3f", *n) for n in normals)), len(normals), 5126, "VEC3")
    idx_acc = add_acc(add_view(struct.pack(f"<{len(indices)}I", *indices)), len(indices), 5125, "SCALAR")
    t_acc = add_acc(add_view(struct.pack(f"<{len(times)}f", *times)), len(times), 5126, "SCALAR")
    r_acc = add_acc(add_view(b"".join(struct.pack("<4f", *q) for q in rotations)), len(rotations), 5126, "VEC4")

    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "Wheel", "mesh": 0}],
        "meshes": [{"name": "Tri", "primitives": [{"attributes": {"POSITION": pos_acc, "NORMAL": nrm_acc}, "indices": idx_acc}]}],
        "animations": [{
            "name": "Cycle",
            "samplers": [{"input": t_acc, "output": r_acc, "interpolation": "LINEAR"}],
            "channels": [{"sampler": 0, "target": {"node": 0, "path": "rotation"}}],
        }],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(blob)}],
    }
    json_bytes = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode("utf-8")
    json_bytes += b" " * ((-len(json_bytes)) % 4)
    bin_bytes = bytes(blob) + b"\x00" * ((-len(blob)) % 4)
    total = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
    path.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, total, len(json_bytes), b"JSON") + json_bytes + struct.pack("<I4s", len(bin_bytes), b"BIN\x00") + bin_bytes)


class MechanicalSmokeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_gear_coupling_external_internal_and_mid_cycle_slip(self):
        for e in gear_residuals([0, .3, .6], [1, .9, .8], 12, 36):
            self.assertAlmostEqual(e, 0)
        self.assertAlmostEqual(gear_residuals([0, 3], [0, 1], 10, 30, internal=True)[1], 0)
        self.assertEqual(gear_residuals([0, 4, 8], [0, 0, 0], 10, 30, carrier=[0, 1, 2]), [0, 0, 0])
        residuals = gear_residuals([0, math.tau, math.tau * 2], [0, 0, -math.tau], 15, 30)
        self.assertAlmostEqual(residuals[1], math.pi)
        self.assertAlmostEqual(residuals[2], 0)

    def test_loop_symmetry_and_monotonic_checks(self):
        self.assertAlmostEqual(loop_symmetry_error(0.0, 0.8 * math.tau, symmetry_order=5), 0.0)
        self.assertAlmostEqual(loop_symmetry_error(0.0, 0.8 * math.tau, symmetry_order=1), -0.2 * math.tau)
        self.assertTrue(monotonic_check([0.0, 0.4, 1.2], direction=1)["monotonic"])
        bad = monotonic_check([0.0, 1.0, 0.95, 2.0], direction=1, tolerance=1e-9)
        self.assertFalse(bad["monotonic"])
        self.assertAlmostEqual(bad["worst_reversal"], 0.05)

    def test_sweep_validation_and_interval_aggregation(self):
        with self.assertRaises(ValueError):
            sweep(["A", "B"], [("A", "B")], start=1, end=5, expected_contacts=[{"pair": ("A", "B"), "part": "flank", "start": 1, "end": 2}])
        hits = [
            (0, {"frame": 1.0, "pair": ["A", "B"], "face_pair_count": 2, "approx_world_point": [0, 0, 0], "expected": True}),
            (1, {"frame": 1.5, "pair": ["A", "B"], "face_pair_count": 5, "approx_world_point": [0, 0, 1], "expected": True}),
            (3, {"frame": 2.5, "pair": ["A", "B"], "face_pair_count": 3, "approx_world_point": [1, 0, 0], "expected": False}),
        ]
        intervals = _aggregate_intervals(hits)
        self.assertEqual(len(intervals), 2)
        self.assertTrue(intervals[0]["all_expected"])
        self.assertFalse(intervals[1]["all_expected"])

    def test_check_glb_export_valid_and_core_defects(self):
        good = self.tmp / "good.glb"
        _build_synthetic_glb(good)
        self.assertTrue(check_glb_export(good, expected_loop_nodes=["Wheel"])["passed"])

        nan_glb = self.tmp / "nan.glb"
        _build_synthetic_glb(nan_glb, positions=[(math.nan, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)])
        self.assertIn("non_finite_accessor_values", {i["code"] for i in check_glb_export(nan_glb)["issues"]})

        open_loop = self.tmp / "open_loop.glb"
        _build_synthetic_glb(open_loop, rotations=[(0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.5, math.sqrt(0.75)), (0.0, 0.0, 1.0, 0.0)])
        self.assertIn("loop_track_not_closed", {i["code"] for i in check_glb_export(open_loop, expected_loop_nodes=[0])["issues"]})

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe required")
    def test_check_loop_seam_good_and_discontinuity(self):
        w, h, n = 64, 64, 12

        def make_frame(path: Path, idx: int):
            angle = math.tau * (idx % n) / n
            cx, cy = w * 0.5 + 14.0 * math.cos(angle), h * 0.5 + 14.0 * math.sin(angle)
            _write_rgb_png(path, w, h, lambda y: bytes(
                c for x in range(w) for c in ((220, 220, 220) if math.hypot(x - cx, y - cy) < 10.0 else (60, 60, 60))
            ))

        def encode(seq_dir: Path, out: Path, count: int):
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-framerate", "12", "-i", str(seq_dir / "f_%03d.png"),
                 "-frames:v", str(count), "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(out)],
                check=True,
            )

        good_dir = self.tmp / "good"; good_dir.mkdir()
        for i in range(n):
            make_frame(good_dir / f"f_{i:03d}.png", i)
        virt_n = self.tmp / "virt_n.png"; make_frame(virt_n, n)
        good_mp4 = self.tmp / "good.mp4"; encode(good_dir, good_mp4, n)
        self.assertTrue(check_loop_seam(good_mp4, reference_endpoint_frame=virt_n, sample_width=32, max_endpoint_mad=5.0)["passed"])

        jump_dir = self.tmp / "jump"; jump_dir.mkdir()
        for i in range(n // 2):
            make_frame(jump_dir / f"f_{i:03d}.png", i)
        jump_mp4 = self.tmp / "jump.mp4"; encode(jump_dir, jump_mp4, n // 2)
        self.assertIn("loop_seam_discontinuity", {i["code"] for i in check_loop_seam(jump_mp4, sample_width=32, min_luma=10.0, min_step_mad=0.2, max_seam_ratio=1.1)["issues"]})


if __name__ == "__main__":
    unittest.main()
