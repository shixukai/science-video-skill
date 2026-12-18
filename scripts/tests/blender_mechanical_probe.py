"""Headless Blender smoke test. Use --factory-startup in a disposable process."""
import contextlib
import io
import json
import math
from pathlib import Path
import sys
import tempfile

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import colab_cli
from mechanical_checks import sweep


def audit():
    original = sys.argv
    try:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "screen.json"
            sys.argv = ["blender", "--", "--out-json", str(path)]
            with contextlib.redirect_stdout(io.StringIO()):
                exec(colab_cli._INDUSTRIAL_AUDIT_BLENDER_CODE, {})
            return json.loads(path.read_text(encoding="utf-8"))
    finally:
        sys.argv = original


def backdrop(name, y):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, 1 + dy, z) for x in (-1, 1) for dy, z in ((0, -1), (0, 0), (y, 1))],
                     [], [(0, 1, 4, 3), (1, 2, 5, 4)])
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)


def check():
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end, scene.render.fps = 1, 61, 30
    cam = scene.camera
    cam.location = cam.rotation_euler = (0, 0, 0)
    cam.data.clip_start = 0.0001
    cam.data.lens = 95
    cam.data.dof.use_dof = False
    block = scene.objects["Cube"]
    block.scale = (0.002,) * 3
    block.location = (0, 0, -0.01)
    bpy.ops.mesh.primitive_cube_add(size=0.003)
    slider = bpy.context.object
    for frame, x in ((1, -0.006), (2, 0.007)):
        slider.location = (x, 0.0009, -0.01)
        slider.keyframe_insert(data_path="location", frame=frame)
    scene.frame_set(5, subframe=0.25)
    names = [block.name, slider.name]
    assert not sweep(names, [names], start=1, end=2)["surface_overlaps"]
    report = sweep(names, [names], start=1, end=2, substeps=2)
    assert (scene.frame_current, scene.frame_subframe) == (5, 0.25)
    assert [hit["frame"] for hit in report["surface_overlaps"]] == [1.5], report
    assert math.isclose(report["nearest_camera_surface"]["distance_bu"], 0.008, abs_tol=1e-6)
    print("Subframe collision at 1.5, camera clearance 0.008 BU")
    scene.frame_set(1)
    backdrop("Studio_Sweep", 0.4)
    backdrop("Flat_Backdrop", 0)
    assert audit()["camera_staging"]["static_shot_count"] == 1
    for scale in (1, 1000):
        block.scale = (0.002 * scale,) * 3
        block.location.z = -0.01 * scale
        slider.hide_render = True
        for frame, x in ((1, 0), (61, 0.0018 * scale)):
            cam.location.x = x
            cam.keyframe_insert(data_path="location", frame=frame)
        scene.frame_set(1)
        result = audit()
        assert [row["name"] for row in result["fake_backdrop_objects"]] == ["Flat_Backdrop"]
        staging = result["camera_staging"]
        print("Scale", scale, "camera travel speed CV", staging["median_moving_cam_speed_cv"])
        assert staging["max_lens_mm"] == 95 and staging["max_lens_frame"] == 1
        assert staging["static_shot_count"] == staging["unresolved_scale_count"] == staging["hard_cut_count"] == 0
        assert staging["shot_count"] == 1
    cam.rotation_euler.y = math.pi
    scene.frame_set(1)
    unknown = audit()["camera_staging"]
    assert unknown["unresolved_scale_count"] == 1 and unknown["static_shot_ratio"] is None
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 4.0
    ortho = audit()["camera_staging"]
    assert ortho["max_lens_mm"] is None and ortho["unresolved_scale_count"] == 0
    assert ortho["static_shot_count"] == 0
    print("BLENDER MECHANICAL PROBE PASS", flush=True)


if __name__ == "__main__":
    if "--factory-startup" not in sys.argv or bpy.data.filepath or not bpy.app.background:
        raise RuntimeError("Use a disposable background process with --factory-startup")
    check()
