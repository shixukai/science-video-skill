"""Offline unit tests for scripts/mechanical_checks.py."""
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mechanical_checks import (
    _aggregate_intervals,
    check_audio_events,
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


def _build_synthetic_glb(
    path: Path,
    *,
    positions=None,
    normals=None,
    indices=None,
    times=None,
    rotations=None,
    node_name="Wheel",
    mutate_doc=None,
    mutate_json_text=None,
):
    positions = positions if positions is not None else [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)]
    normals = normals if normals is not None else [(0.0, 0.0, 1.0)] * len(positions)
    indices = indices if indices is not None else [0, 1, 2]
    times = times if times is not None else [0.0, 0.5, 1.0]
    rotations = rotations if rotations is not None else [
        (0.0, 0.0, 0.0, 1.0),
        (0.0, 0.0, math.sin(math.pi / 2), math.cos(math.pi / 2)),
        (0.0, 0.0, 0.0, -1.0),  # Double-cover equivalent to (0, 0, 0, 1)
    ]

    blob = bytearray()
    views = []
    accessors = []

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

    pos_raw = b"".join(struct.pack("<3f", *p) for p in positions)
    nrm_raw = b"".join(struct.pack("<3f", *n) for n in normals)
    idx_raw = struct.pack(f"<{len(indices)}I", *indices)
    t_raw = struct.pack(f"<{len(times)}f", *times)
    r_raw = b"".join(struct.pack("<4f", *q) for q in rotations)

    pos_acc = add_acc(add_view(pos_raw), len(positions), 5126, "VEC3")
    nrm_acc = add_acc(add_view(nrm_raw), len(normals), 5126, "VEC3")
    idx_acc = add_acc(add_view(idx_raw), len(indices), 5125, "SCALAR")
    t_acc = add_acc(add_view(t_raw), len(times), 5126, "SCALAR")
    r_acc = add_acc(add_view(r_raw), len(rotations), 5126, "VEC4")

    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": node_name, "mesh": 0}],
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
    if mutate_doc is not None:
        mutate_doc(doc)
    json_str = json.dumps(doc, separators=(",", ":"), allow_nan=False)
    if mutate_json_text is not None:
        json_str = mutate_json_text(json_str)
    json_bytes = json_str.encode("utf-8")
    json_bytes += b" " * ((-len(json_bytes)) % 4)
    bin_bytes = bytes(blob) + b"\x00" * ((-len(blob)) % 4)
    total = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
    header = struct.pack("<4sIII4s", b"glTF", 2, total, len(json_bytes), b"JSON")
    bin_hdr = struct.pack("<I4s", len(bin_bytes), b"BIN\x00")
    path.write_bytes(header + json_bytes + bin_hdr + bin_bytes)


class CouplingTests(unittest.TestCase):
    def test_engaged_external_and_independent_initial_phase(self):
        errors = gear_residuals([0, .3, .6], [1, .9, .8], 12, 36)
        for e in errors:
            self.assertAlmostEqual(e, 0)
        self.assertAlmostEqual(gear_residuals([0, .3], [0, .1], 12, 36)[1], .2)

    def test_internal_and_orbiting(self):
        self.assertAlmostEqual(gear_residuals([0, 3], [0, 1], 10, 30, internal=True)[1], 0)
        errors = gear_residuals([0, 4, 8], [0, 0, 0], 10, 30, carrier=[0, 1, 2])
        self.assertEqual(errors, [0, 0, 0])

    def test_catches_mid_cycle_slip_even_if_endpoint_matches(self):
        residuals = gear_residuals([0, math.tau, math.tau * 2], [0, 0, -math.tau], 15, 30)
        self.assertAlmostEqual(residuals[1], math.pi)
        self.assertAlmostEqual(residuals[2], 0)

    def test_bad_tracks(self):
        for args in (([0], [0], 2, 2), ([0, 1], [0], 2, 2), ([0, 1], [0, 0], True, 2),
                     ([0, 1], [0, 0], 3, 0), ([0, math.nan], [0, 0], 1, 2),
                     ([0, 1], [0, math.inf], 2, 2)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                gear_residuals(*args)
        with self.assertRaises(ValueError):
            gear_residuals([1, 2], [3, 4], 5, 6, carrier=[0])

    def test_loop_symmetry_error(self):
        self.assertAlmostEqual(loop_symmetry_error(0.0, 0.8 * math.tau, symmetry_order=5), 0.0)
        self.assertAlmostEqual(loop_symmetry_error(0.2, 0.2 + math.tau / 3.0, symmetry_order=3), 0.0)
        self.assertAlmostEqual(loop_symmetry_error(0.0, 0.8 * math.tau, symmetry_order=1), -0.2 * math.tau)
        for args in ((0.0, 1.0, 0), (0.0, 1.0, True), (math.nan, 1.0, 1), (0.0, math.inf, 2), (True, 1.0, 1)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                loop_symmetry_error(*args)

    def test_monotonic_check(self):
        ok = monotonic_check([0.0, 0.0, 0.4, 0.4 - 1e-11, 1.2], direction=1, tolerance=1e-9)
        self.assertTrue(ok["monotonic"])
        self.assertEqual(ok["violation_count"], 0)
        self.assertAlmostEqual(ok["net_change"], 1.2)

        rev = monotonic_check([5.0, 3.0, 3.0, 1.0], direction=-1)
        self.assertTrue(rev["monotonic"])
        self.assertAlmostEqual(rev["net_change"], -4.0)

        bad = monotonic_check([0.0, 1.0, 0.95, 2.0], direction=1, tolerance=1e-9)
        self.assertFalse(bad["monotonic"])
        self.assertEqual(bad["violation_count"], 1)
        self.assertEqual(bad["violations"][0]["index"], 2)
        self.assertAlmostEqual(bad["worst_reversal"], 0.05)

        for samples, kwargs in (
            ([1.0], {}),
            ([0.0, math.nan], {}),
            ([0.0, 1.0], {"direction": 0}),
            ([0.0, 1.0], {"direction": True}),
            ([0.0, 1.0], {"tolerance": -0.1}),
        ):
            with self.subTest(samples=samples, kwargs=kwargs), self.assertRaises(ValueError):
                monotonic_check(samples, **kwargs)

    def test_invalid_sweep_and_expected_contacts_before_blender(self):
        for names, pairs, start, end, n in (([], [], 0, 1, 1), (["A"], [("A", "B")], 0, 1, 1),
                                           (["A"], [], 4, 2, 1), (["A"], [], 1, 2, 0)):
            with self.assertRaises(ValueError):
                sweep(names, pairs, start=start, end=end, substeps=n)
        valid_bounds = {"space": "world", "min": [-1, -1, -1], "max": [1, 1, 1]}
        for bad_contacts in (
            "not-a-list",
            # Label-only entry without verifiable bounds or face_indices must be rejected
            [{"pair": ("A", "B"), "part": "flank", "start": 1, "end": 2}],
            [{"pair": ("A", "C"), "part": "flank", "start": 1, "end": 2, "bounds": valid_bounds}],
            [{"pair": ("A", "A"), "part": "flank", "start": 1, "end": 2, "bounds": valid_bounds}],
            [{"pair": ("A", "B"), "part": "   ", "start": 1, "end": 2, "bounds": valid_bounds}],
            [{"pair": ("A", "B"), "part": "flank", "start": 5, "end": 2, "bounds": valid_bounds}],
            [{"pair": ("A", "B"), "part": "flank", "start": 1, "end": math.nan, "bounds": valid_bounds}],
            [{"pair": ("A", "B"), "part": "flank", "start": 1, "end": 2, "bounds": valid_bounds, "note": 123}],
            [{"pair": ("A", "B"), "part": "flank", "start": 1, "end": 2, "bounds": {"space": "Other", "min": [0, 0, 0], "max": [1, 1, 1]}}],
            [{"pair": ("A", "B"), "part": "flank", "start": 1, "end": 2, "bounds": {"space": "world", "min": [2, 0, 0], "max": [1, 1, 1]}}],
            [{"pair": ("A", "B"), "part": "flank", "start": 1, "end": 2, "face_indices": {"C": [0]}}],
            [{"pair": ("A", "B"), "part": "flank", "start": 1, "end": 2, "face_indices": {"A": []}}],
            [{"pair": ("A", "B"), "part": "flank", "start": 1, "end": 2, "face_indices": {"A": [-1]}}],
            [{"pair": ("A", "B"), "part": "flank", "start": 1, "end": 2, "face_indices": {"A": [True]}}],
        ):
            with self.subTest(bad_contacts=bad_contacts), self.assertRaises(ValueError):
                sweep(["A", "B"], [("A", "B")], start=1, end=5, expected_contacts=bad_contacts)

    def test_aggregate_intervals_groups_consecutive_indices(self):
        hits = [
            (0, {"frame": 1.0, "pair": ["A", "B"], "face_pair_count": 2, "approx_world_point": [0, 0, 0], "expected": True}),
            (1, {"frame": 1.5, "pair": ["A", "B"], "face_pair_count": 5, "approx_world_point": [0, 0, 1], "expected": True}),
            (3, {"frame": 2.5, "pair": ["A", "B"], "face_pair_count": 3, "approx_world_point": [1, 0, 0], "expected": False}),
            (4, {"frame": 3.0, "pair": ["A", "B"], "face_pair_count": 1, "approx_world_point": [1, 1, 0], "expected": True}),
        ]
        intervals = _aggregate_intervals(hits)
        self.assertEqual(len(intervals), 2)
        self.assertEqual((intervals[0]["start_frame"], intervals[0]["end_frame"], intervals[0]["sample_count"]), (1.0, 1.5, 2))
        self.assertEqual(intervals[0]["max_face_pair_count"], 5)
        self.assertTrue(intervals[0]["all_expected"])
        self.assertEqual((intervals[1]["start_frame"], intervals[1]["end_frame"], intervals[1]["sample_count"]), (2.5, 3.0, 2))
        self.assertEqual(intervals[1]["first_approx_world_point"], [1, 0, 0])
        self.assertFalse(intervals[1]["all_expected"])
        self.assertTrue(intervals[1]["any_expected"])


class GlbAndMediaCheckTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_check_glb_export_valid_and_defects(self):
        good = self.tmp / "good.glb"
        _build_synthetic_glb(good)
        res = check_glb_export(good, expected_loop_nodes=["Wheel"])
        self.assertTrue(res["passed"], res)
        self.assertEqual(res["triangle_count"], 1)
        self.assertEqual(res["channel_count"], 1)

        # Valid KHR_animation_pointer channel targeting an existing camera property passes cleanly.
        ptr_glb = self.tmp / "pointer.glb"

        def add_valid_pointer(doc):
            doc["cameras"] = [{"type": "perspective", "perspective": {"yfov": 0.7, "znear": 0.01}}]
            doc["animations"][0]["samplers"].append({"input": 3, "output": 3, "interpolation": "LINEAR"})
            doc["animations"][0]["channels"].append({
                "sampler": 1,
                "target": {"path": "pointer", "extensions": {"KHR_animation_pointer": {"pointer": "/cameras/0/perspective/yfov"}}},
            })

        _build_synthetic_glb(ptr_glb, mutate_doc=add_valid_pointer)
        res_ptr = check_glb_export(ptr_glb)
        self.assertTrue(res_ptr["passed"], res_ptr)

        bad_hdr = self.tmp / "bad_hdr.glb"
        bad_hdr.write_bytes(b"NOT_GLB")
        self.assertEqual(check_glb_export(bad_hdr)["issues"][0]["code"], "invalid_glb_header")

        nan_glb = self.tmp / "nan.glb"
        _build_synthetic_glb(nan_glb, positions=[(math.nan, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)])
        self.assertIn("non_finite_accessor_values", {i["code"] for i in check_glb_export(nan_glb)["issues"]})

        idx_glb = self.tmp / "bad_idx.glb"
        _build_synthetic_glb(idx_glb, indices=[0, 1, 9])
        self.assertIn("vertex_index_out_of_range", {i["code"] for i in check_glb_export(idx_glb)["issues"]})

        nrm_glb = self.tmp / "bad_nrm.glb"
        _build_synthetic_glb(nrm_glb, normals=[(0.0, 0.0, 2.0), (0.0, 0.0, 1.0), (0.0, 0.0, 1.0)])
        self.assertIn("non_unit_normals", {i["code"] for i in check_glb_export(nrm_glb)["issues"]})

        # Non-strictly-increasing, duplicate and negative timestamps must all fail.
        for label, bad_times in (
            ("decreasing", [0.0, 1.0, 0.5]),
            ("duplicate", [0.0, 0.0, 1.0]),
            ("negative", [-1.0, 0.0, 1.0]),
        ):
            with self.subTest(timestamps=label):
                ts_glb = self.tmp / f"ts_{label}.glb"
                _build_synthetic_glb(ts_glb, times=bad_times)
                res_ts = check_glb_export(ts_glb)
                self.assertFalse(res_ts["passed"], res_ts)
                self.assertIn("non_monotonic_animation_timestamps", {i["code"] for i in res_ts["issues"]})

        # Out-of-range references, wrong accessor types, invalid TRS, zero counts,
        # unsupported sparse/unbacked accessors and missing pointer targets must all fail.
        ref_cases = (
            ("pos_999", lambda d: d["meshes"][0]["primitives"][0]["attributes"].__setitem__("POSITION", 999), "invalid_position_accessor"),
            ("nrm_999", lambda d: d["meshes"][0]["primitives"][0]["attributes"].__setitem__("NORMAL", 999), "invalid_normal_accessor"),
            ("uv_999", lambda d: d["meshes"][0]["primitives"][0]["attributes"].__setitem__("TEXCOORD_0", 999), "invalid_attribute_accessor"),
            ("idx_999", lambda d: d["meshes"][0]["primitives"][0].__setitem__("indices", 999), "invalid_indices_accessor"),
            ("node_999", lambda d: d["animations"][0]["channels"][0]["target"].__setitem__("node", 999), "invalid_animation_target_node"),
            ("buf_99", lambda d: d["bufferViews"][0].__setitem__("buffer", 99), "invalid_buffer_reference"),
            ("pos_wrong_type", lambda d: d["meshes"][0]["primitives"][0]["attributes"].__setitem__("POSITION", 2), "invalid_accessor_type"),
            ("bad_asset_ver", lambda d: d["asset"].__setitem__("version", "1.0"), "invalid_gltf_asset_version"),
            ("zero_node_rot", lambda d: d["nodes"][0].__setitem__("rotation", [0.0, 0.0, 0.0, 0.0]), "invalid_node_rotation"),
            ("zero_idx_count", lambda d: d["accessors"][2].__setitem__("count", 0), "invalid_accessor"),
            ("sparse_bv_999", lambda d: d["accessors"][0].__setitem__("sparse", {"count": 1, "indices": {"bufferView": 999, "componentType": 5123}, "values": {"bufferView": 999}}), "unsupported_sparse_accessor"),
            ("unbacked_acc", lambda d: d["accessors"][0].pop("bufferView"), "unbacked_accessor_without_buffer_view"),
            ("bad_ptr_node_999", lambda d: d["animations"][0]["channels"].append({"sampler": 0, "target": {"path": "pointer", "extensions": {"KHR_animation_pointer": {"pointer": "/nodes/999/rotation"}}}}), "invalid_animation_pointer_target"),
            ("req_draco", lambda d: d.__setitem__("extensionsRequired", ["KHR_draco_mesh_compression"]), "unsupported_required_extension"),
        )
        for label, mut, expected_code in ref_cases:
            with self.subTest(ref_case=label):
                p = self.tmp / f"{label}.glb"
                _build_synthetic_glb(p, mutate_doc=mut)
                res_mut = check_glb_export(p)
                self.assertFalse(res_mut["passed"], res_mut)
                self.assertIn(expected_code, {i["code"] for i in res_mut["issues"]}, res_mut)

        # Overflow literal 1e999 in nodes[0].translation parses as Inf in Python and must fail.
        inf_trs = self.tmp / "inf_trs.glb"
        _build_synthetic_glb(
            inf_trs,
            mutate_doc=lambda d: d["nodes"][0].__setitem__("translation", [0.0, 0.0, 12345.0]),
            mutate_json_text=lambda s: s.replace("12345.0", "1e999"),
        )
        res_inf = check_glb_export(inf_trs)
        self.assertFalse(res_inf["passed"], res_inf)
        self.assertIn("invalid_node_transform", {i["code"] for i in res_inf["issues"]}, res_inf)

        quat_glb = self.tmp / "bad_quat.glb"
        _build_synthetic_glb(quat_glb, rotations=[(0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0, 2.0), (0.0, 0.0, 0.0, 1.0)])
        self.assertIn("non_unit_rotation_quaternion", {i["code"] for i in check_glb_export(quat_glb)["issues"]})

        open_loop = self.tmp / "open_loop.glb"
        _build_synthetic_glb(open_loop, rotations=[(0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.5, math.sqrt(0.75)), (0.0, 0.0, 1.0, 0.0)])
        self.assertIn("loop_track_not_closed", {i["code"] for i in check_glb_export(open_loop, expected_loop_nodes=[0])["issues"]})
        self.assertIn("missing_loop_node", {i["code"] for i in check_glb_export(good, expected_loop_nodes=["Missing"])["issues"]})

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe required for media tests")
    def test_check_loop_seam_good_and_failure_modes(self):
        width, height, n_frames = 64, 64, 16

        def make_frame_png(path: Path, phase_idx: int, dark: bool = False, w=width, h=height):
            angle = math.tau * (phase_idx % n_frames) / n_frames
            cx = w * 0.5 + 16.0 * math.cos(angle)
            cy = h * 0.5 + 16.0 * math.sin(angle)

            def row_fn(y):
                if dark:
                    return bytes([2, 2, 2] * w)
                out = bytearray()
                for x in range(w):
                    dist = math.hypot(x - cx, y - cy)
                    val = 220 if dist < 10.0 else 60
                    out.extend((val, val, val))
                return bytes(out)

            _write_rgb_png(path, w, h, row_fn)

        def encode_frames(seq_dir: Path, out_mp4: Path, count: int):
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error", "-framerate", "16",
                    "-i", str(seq_dir / "f_%03d.png"), "-frames:v", str(count),
                    "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", str(out_mp4),
                ],
                check=True,
            )

        # 1. Clean loop (0..N-1) with matching virtual endpoint frame N
        good_dir = self.tmp / "good_seq"
        good_dir.mkdir()
        for i in range(n_frames):
            make_frame_png(good_dir / f"f_{i:03d}.png", i)
        virt_n = self.tmp / "virt_n.png"
        make_frame_png(virt_n, n_frames)
        bad_virt_n = self.tmp / "bad_virt_n.png"
        make_frame_png(bad_virt_n, n_frames // 2)
        same_area_wrong_aspect = self.tmp / "wrong_aspect.png"
        make_frame_png(same_area_wrong_aspect, n_frames, w=128, h=32)  # 128*32 == 64*64
        good_mp4 = self.tmp / "good_loop.mp4"
        encode_frames(good_dir, good_mp4, n_frames)

        res_good = check_loop_seam(good_mp4, reference_endpoint_frame=virt_n, sample_width=32, max_endpoint_mad=5.0)
        self.assertTrue(res_good["passed"], res_good)
        self.assertEqual(res_good["decoded_frames"], n_frames)
        self.assertLess(res_good["endpoint_rgb_mad_255"], 5.0)

        res_bad_end = check_loop_seam(good_mp4, reference_endpoint_frame=bad_virt_n, sample_width=32, max_endpoint_mad=5.0)
        self.assertFalse(res_bad_end["passed"])
        self.assertIn("virtual_endpoint_mismatch", {i["code"] for i in res_bad_end["issues"]})

        # Same-area different-aspect endpoint PNG and orphan max_endpoint_mad must both raise ValueError.
        with self.assertRaises(ValueError):
            check_loop_seam(good_mp4, reference_endpoint_frame=same_area_wrong_aspect, sample_width=32, max_endpoint_mad=5.0)
        with self.assertRaises(ValueError):
            check_loop_seam(good_mp4, sample_width=32, max_endpoint_mad=5.0)

        # 2. Duplicated endpoint frame (renders 0..N instead of 0..N-1) -> duplicated_loop_seam_frame
        dup_dir = self.tmp / "dup_seq"
        dup_dir.mkdir()
        for i in range(n_frames + 1):
            make_frame_png(dup_dir / f"f_{i:03d}.png", i)
        dup_mp4 = self.tmp / "dup_loop.mp4"
        encode_frames(dup_dir, dup_mp4, n_frames + 1)
        res_dup = check_loop_seam(dup_mp4, sample_width=32, min_step_mad=0.2)
        self.assertIn("duplicated_loop_seam_frame", {i["code"] for i in res_dup["issues"]})

        # 3. Dark frame + frozen interior frame
        bad_dir = self.tmp / "bad_seq"
        bad_dir.mkdir()
        for i in range(10):
            phase = 4 if i == 5 else i  # frame 5 duplicates frame 4
            make_frame_png(bad_dir / f"f_{i:03d}.png", phase, dark=(i == 2))
        bad_mp4 = self.tmp / "bad_loop.mp4"
        encode_frames(bad_dir, bad_mp4, 10)
        res_bad = check_loop_seam(bad_mp4, sample_width=32, min_luma=10.0, min_step_mad=0.2)
        codes = {i["code"] for i in res_bad["issues"]}
        self.assertIn("dark_or_black_frames", codes)
        self.assertIn("frozen_or_duplicate_frames", codes)

        # 4. Smooth half-cycle motion (abrupt jump from end back to start) -> loop_seam_discontinuity
        jump_dir = self.tmp / "jump_seq"
        jump_dir.mkdir()
        for i in range(8):
            make_frame_png(jump_dir / f"f_{i:03d}.png", i)
        jump_mp4 = self.tmp / "jump_loop.mp4"
        encode_frames(jump_dir, jump_mp4, 8)
        res_jump = check_loop_seam(jump_mp4, sample_width=32, min_luma=10.0, min_step_mad=0.2, max_seam_ratio=1.1)
        self.assertIn("loop_seam_discontinuity", {i["code"] for i in res_jump["issues"]})

        # 5. Multi-video-track MKV where stream v:1 is default dark/bad must still decode v:0 consistently.
        multi_mkv = self.tmp / "multi_v.mkv"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(good_mp4), "-i", str(bad_mp4),
                "-map", "0:v:0", "-map", "1:v:0", "-c", "copy",
                "-disposition:v:0", "0", "-disposition:v:1", "default", str(multi_mkv),
            ],
            check=True,
        )
        res_mv = check_loop_seam(multi_mkv, reference_endpoint_frame=virt_n, sample_width=32, max_endpoint_mad=5.0)
        self.assertTrue(res_mv["passed"], res_mv)
        self.assertEqual(res_mv["decoded_frames"], n_frames)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe required for audio tests")
    def test_check_audio_events_channels_onset_and_clipping(self):
        sr = 48000

        def write_mono_wav(path: Path, samples):
            with wave.open(str(path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))

        def write_stereo_wav(path: Path, pairs):
            flat = [v for pair in pairs for v in pair]
            with wave.open(str(path), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(struct.pack(f"<{len(flat)}h", *flat))

        # 1. Discrete pulses pass both level and onset contrast.
        buf = [0] * sr
        for t in (0.1, 0.5, 0.8):
            idx = int(round(t * sr))
            for k in range(240):
                buf[idx + k] = int(round(0.45 * 32767 * math.sin(math.tau * 1000.0 * k / sr)))
        good_wav = self.tmp / "ticks.wav"
        write_mono_wav(good_wav, buf)
        events = [{"id": "t1", "time_s": 0.1}, {"id": "t2", "time_s": 0.5}, {"id": "t3", "time_s": 0.8}]
        res_ok = check_audio_events(good_wav, events, sample_rate=sr, min_event_peak=0.1, max_clip_peak=0.95)
        self.assertTrue(res_ok["passed"], res_ok)
        self.assertEqual(res_ok["channels"], 1)
        self.assertEqual(res_ok["missed_event_count"], 0)
        self.assertEqual(res_ok["no_onset_event_count"], 0)
        self.assertIsNotNone(res_ok["peak_dbfs"])

        # 2. Missing transient & past-end timestamp are caught.
        res_miss = check_audio_events(
            good_wav,
            [{"id": "t1", "time_s": 0.1}, {"id": "missing", "time_s": 0.3}, {"id": "past_end", "time_s": 1.5}],
            sample_rate=sr,
            min_event_peak=0.1,
        )
        self.assertFalse(res_miss["passed"])
        self.assertEqual(res_miss["missed_event_count"], 2)
        self.assertIn("missed_audio_events", {i["code"] for i in res_miss["issues"]})
        self.assertTrue(res_miss["events"][2]["out_of_range"])

        # 3. Stereo left-only full-scale clipping (32767, 0) must NOT be hidden by mono downmix.
        left_clip_pairs = [(0, 0)] * sr
        for k in range(240):
            left_clip_pairs[sr // 2 + k] = (32767 if k % 2 == 0 else -32767, 0)
        left_clip_wav = self.tmp / "left_clip.wav"
        write_stereo_wav(left_clip_wav, left_clip_pairs)
        res_lclip = check_audio_events(left_clip_wav, [0.5], sample_rate=sr, max_clip_peak=0.99)
        self.assertFalse(res_lclip["passed"], res_lclip)
        self.assertEqual(res_lclip["channels"], 2)
        self.assertGreater(res_lclip["channel_peaks"][0], 0.99)
        self.assertEqual(res_lclip["channel_peaks"][1], 0.0)
        self.assertIn("audio_peak_exceeds_ceiling", {i["code"] for i in res_lclip["issues"]})

        # 4. Stereo out-of-phase pulse (+15000, -15000) must NOT cancel out to silence.
        opp_pairs = [(0, 0)] * sr
        for k in range(240):
            s = int(round(15000 * math.sin(math.tau * 1000.0 * k / sr)))
            opp_pairs[sr // 2 + k] = (s, -s)
        opp_wav = self.tmp / "opp_phase.wav"
        write_stereo_wav(opp_wav, opp_pairs)
        res_opp = check_audio_events(opp_wav, [0.5], sample_rate=sr, min_event_peak=0.2, max_clip_peak=0.99)
        self.assertTrue(res_opp["passed"], res_opp)
        self.assertGreater(res_opp["events"][0]["peak"], 0.4)

        # 5. Steady continuous sine wave fails transient onset verification unless min_onset_ratio=None.
        steady = [int(round(0.4 * 32767 * math.sin(math.tau * 440.0 * k / sr))) for k in range(sr)]
        steady_wav = self.tmp / "steady.wav"
        write_mono_wav(steady_wav, steady)
        res_steady = check_audio_events(steady_wav, [0.2, 0.5, 0.8], sample_rate=sr, min_event_peak=0.1)
        self.assertFalse(res_steady["passed"], res_steady)
        self.assertEqual(res_steady["missed_event_count"], 0)
        self.assertEqual(res_steady["no_onset_event_count"], 3)
        self.assertIn("no_onset_transient", {i["code"] for i in res_steady["issues"]})
        self.assertTrue(all(ev["level_passed"] and ev["onset_passed"] is False for ev in res_steady["events"]))
        res_steady_level_only = check_audio_events(steady_wav, [0.2, 0.5], sample_rate=sr, min_event_peak=0.1, min_onset_ratio=None)
        self.assertTrue(res_steady_level_only["passed"], res_steady_level_only)

        # 6. Multi-track MKA: track a:0 is 1s mono with 0.5s pulse, track a:1 is default 1s stereo silence.
        # Must probe and decode the same a:0 stream (1.0s, 1ch, pulse detected).
        mono_pulse = [0] * sr
        for k in range(240):
            mono_pulse[sr // 2 + k] = int(round(0.45 * 32767 * math.sin(math.tau * 1000.0 * k / sr)))
        mono_pulse_wav = self.tmp / "mono_pulse.wav"
        write_mono_wav(mono_pulse_wav, mono_pulse)
        stereo_silent_wav = self.tmp / "stereo_silent.wav"
        write_stereo_wav(stereo_silent_wav, [(0, 0)] * sr)
        multi_mka = self.tmp / "multi_a.mka"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", str(mono_pulse_wav), "-i", str(stereo_silent_wav),
                "-map", "0:a:0", "-map", "1:a:0", "-c", "copy",
                "-disposition:a:0", "0", "-disposition:a:1", "default", str(multi_mka),
            ],
            check=True,
        )
        res_mka = check_audio_events(multi_mka, [{"id": "p05", "time_s": 0.5}], sample_rate=sr, min_event_peak=0.2)
        self.assertTrue(res_mka["passed"], res_mka)
        self.assertEqual(res_mka["channels"], 1)
        self.assertAlmostEqual(res_mka["duration_s"], 1.0, delta=0.02)
        self.assertEqual(res_mka["missed_event_count"], 0)
        self.assertGreater(res_mka["events"][0]["peak"], 0.3)

        with self.assertRaises(ValueError):
            check_audio_events(good_wav, [])
        with self.assertRaises(ValueError):
            check_audio_events(self.tmp / "missing.wav", [0.1])


if __name__ == "__main__":
    unittest.main()
