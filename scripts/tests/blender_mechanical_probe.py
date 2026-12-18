"""Headless Blender smoke and regression tests. Use --factory-startup in a disposable process."""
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


def evaluate(stats):
    return colab_cli.evaluate_industrial_audit(stats, min_scene_triangles=0)


def reset_scene(frame_start=1, frame_end=61, fps=30):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.frame_start = frame_start
    scene.frame_end = frame_end
    scene.render.fps = fps
    cam_data = bpy.data.cameras.new("Camera")
    cam_data.lens = 50.0
    cam_data.clip_start = 0.01
    cam_data.clip_end = 500.0
    cam_data.dof.use_dof = False
    cam = bpy.data.objects.new("Camera", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    return scene, cam


def make_clean_material(name="CleanMat"):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    return mat


def add_clean_cube(name, location, size=1.0, collection=None):
    mesh = bpy.data.meshes.new(name)
    half = size * 0.5
    verts = [
        (x, y, z)
        for x in (-half, half)
        for y in (-half, half)
        for z in (-half, half)
    ]
    faces = [
        (0, 1, 3, 2), (4, 6, 7, 5),
        (0, 4, 5, 1), (2, 3, 7, 6),
        (0, 2, 6, 4), (1, 5, 7, 3),
    ]
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.data.materials.append(make_clean_material(name + "_Mat"))
    bev = obj.modifiers.new("Bevel", "BEVEL")
    bev.width = min(0.02, size * 0.05)
    bev.segments = 2
    obj.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    for poly in obj.data.polygons:
        poly.use_smooth = True
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def set_cam_interp(cam, interpolation):
    if not cam.animation_data or not cam.animation_data.action:
        return
    for fc in cam.animation_data.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = interpolation


def backdrop(name, y):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x, 1 + dy, z) for x in (-1, 1) for dy, z in ((0, -1), (0, 0), (y, 1))],
                     [], [(0, 1, 4, 3), (1, 2, 5, 4)])
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(make_clean_material(name + "_Mat"))
    bpy.context.scene.collection.objects.link(obj)
    return obj


def check_existing_smoke():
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
    cvs = []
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
        cvs.append(staging["median_moving_cam_speed_cv"])
        print("Scale", scale, "camera travel speed CV", staging["median_moving_cam_speed_cv"])
        assert staging["max_lens_mm"] == 95 and staging["max_lens_frame"] == 1
        assert staging["static_shot_count"] == staging["unresolved_scale_count"] == staging["hard_cut_count"] == 0
        assert staging["shot_count"] == 1
    assert math.isclose(cvs[0], cvs[1], rel_tol=1e-3), cvs
    cam.rotation_euler.y = math.pi
    scene.frame_set(1)
    unknown = audit()["camera_staging"]
    assert unknown["unresolved_scale_count"] == 1 and unknown["static_shot_ratio"] is None
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 4.0
    ortho = audit()["camera_staging"]
    assert ortho["max_lens_mm"] is None and ortho["unresolved_scale_count"] == 0
    assert ortho["static_shot_count"] == 0


def check_linear_dolly_and_uneven_depth_pan():
    # 30s 2-shot LINEAR dolly push/pull must trigger mechanical_linear_camera_motion.
    scene, cam = reset_scene(1, 901, 30)
    add_clean_cube("Hero", (0.0, 0.0, 0.0), size=2.0)
    cam.rotation_euler = (0.0, 0.0, 0.0)
    keyframes = [
        (1, (0.0, 0.0, 6.0), "LINEAR"),
        (450, (0.0, 0.0, 2.5), "CONSTANT"),
        (451, (0.0, 0.0, 6.5), "LINEAR"),
        (901, (0.0, 0.0, 2.5), "LINEAR"),
    ]
    for frame, loc, _ in keyframes:
        cam.location = loc
        cam.keyframe_insert(data_path="location", frame=frame)
    for fc in cam.animation_data.action.fcurves:
        for kp, (_, _, interp) in zip(fc.keyframe_points, keyframes):
            kp.interpolation = interp
    scene.frame_set(1)
    stats = audit()
    res = evaluate(stats)
    staging = stats["camera_staging"]
    assert staging["hard_cut_count"] == 1, staging
    assert staging["moving_shot_count"] == 2, staging
    assert staging["median_moving_cam_speed_cv"] < 0.02, staging
    assert {w["code"] for w in res["warnings"]} == {"mechanical_linear_camera_motion"}, res
    assert res["passed"] and not res["strict_passed"], res

    # Eased BEZIER control on the same 2-shot dolly must pass strictly.
    for fc in cam.animation_data.action.fcurves:
        for kp, (_, _, interp) in zip(fc.keyframe_points, keyframes):
            kp.interpolation = "CONSTANT" if interp == "CONSTANT" else "BEZIER"
    scene.frame_set(1)
    stats_bez = audit()
    res_bez = evaluate(stats_bez)
    assert stats_bez["camera_staging"]["moving_shot_count"] == 2, stats_bez["camera_staging"]
    assert stats_bez["camera_staging"]["median_moving_cam_speed_cv"] > 0.20, stats_bez["camera_staging"]
    assert res_bez["warnings"] == [] and res_bez["strict_passed"], res_bez

    # 30s 2-shot LINEAR lateral pan across uneven foreground/background depth.
    scene, cam = reset_scene(1, 901, 30)
    add_clean_cube("BackWall", (0.0, 0.0, -12.0), size=24.0)
    add_clean_cube("ForePillar", (0.0, 0.0, -2.0), size=1.0)
    cam.rotation_euler = (0.0, 0.0, 0.0)
    pan_keys = [
        (1, (-3.0, 0.0, 0.0), "LINEAR"),
        (450, (3.0, 0.0, 0.0), "CONSTANT"),
        (451, (-3.0, 0.0, 4.0), "LINEAR"),
        (901, (3.0, 0.0, 4.0), "LINEAR"),
    ]
    for frame, loc, _ in pan_keys:
        cam.location = loc
        cam.keyframe_insert(data_path="location", frame=frame)
    for fc in cam.animation_data.action.fcurves:
        for kp, (_, _, interp) in zip(fc.keyframe_points, pan_keys):
            kp.interpolation = interp
    scene.frame_set(1)
    stats_pan = audit()
    res_pan = evaluate(stats_pan)
    assert stats_pan["camera_staging"]["hard_cut_count"] == 1, stats_pan["camera_staging"]
    assert stats_pan["camera_staging"]["moving_shot_count"] == 2, stats_pan["camera_staging"]
    assert stats_pan["camera_staging"]["median_moving_cam_speed_cv"] < 0.02, stats_pan["camera_staging"]
    assert {w["code"] for w in res_pan["warnings"]} == {"mechanical_linear_camera_motion"}, res_pan
    assert not res_pan["strict_passed"], res_pan


def check_raycast_visibility_guards():
    # hide_render=True object cutter and hide_render=True collection cutter must be skipped.
    scene, cam = reset_scene(1, 61, 30)
    add_clean_cube("Hero", (0.0, 0.0, -5.0), size=2.0)
    obj_cutter = add_clean_cube("BoolCutter_Obj", (0.0, 0.0, -2.0), size=2.0)
    obj_cutter.hide_render = True
    hidden_col = bpy.data.collections.new("CuttersHiddenRender")
    hidden_col.hide_render = True
    scene.collection.children.link(hidden_col)
    add_clean_cube("BoolCutter_Col", (0.0, 0.0, -3.5), size=2.0, collection=hidden_col)
    cam.rotation_euler = (0.0, 0.0, 0.0)
    for frame, x in ((1, -0.5), (61, 0.5)):
        cam.location = (x, 0.0, 0.0)
        cam.keyframe_insert(data_path="location", frame=frame)
    scene.frame_set(1)
    stats = audit()
    staging = stats["camera_staging"]
    assert staging["unresolved_scale_count"] == 0, staging
    assert staging["shot_count"] == 1 and staging["static_shot_count"] == 0, staging

    # Viewport-hidden render-visible hero in front of BackWall must NOT resolve to BackWall.
    scene, cam = reset_scene(1, 61, 30)
    hero = add_clean_cube("HeroHiddenVP", (0.0, 0.0, -4.0), size=2.0)
    hero.hide_viewport = True
    hero.hide_render = False
    add_clean_cube("BackWall", (0.0, 0.0, -14.0), size=20.0)
    cam.rotation_euler = (0.0, 0.0, 0.0)
    for frame, x in ((1, -0.3), (61, 0.3)):
        cam.location = (x, 0.0, 0.0)
        cam.keyframe_insert(data_path="location", frame=frame)
    scene.frame_set(1)
    stats_vp = audit()
    res_vp = evaluate(stats_vp)
    assert stats_vp["camera_staging"]["unresolved_scale_count"] == 1, stats_vp["camera_staging"]
    assert stats_vp["camera_staging"]["static_shot_ratio"] is None, stats_vp["camera_staging"]
    assert "unresolved_camera_scale" in {c["code"] for c in res_vp["review_cues"]}, res_vp
    assert res_vp["strict_passed"], res_vp

    # Viewport-hidden outer room enclosure surrounding both camera and visible hero must NOT block depth.
    scene, cam = reset_scene(1, 61, 30)
    add_clean_cube("VisibleHero", (0.0, 0.0, -4.0), size=2.0)
    enclosure = add_clean_cube("RoomShell_VP", (0.0, 0.0, -2.0), size=30.0)
    enclosure.hide_viewport = True
    enclosure.hide_render = False
    cam.rotation_euler = (0.0, 0.0, 0.0)
    for frame, x in ((1, -0.5), (61, 0.5)):
        cam.location = (x, 0.0, 0.0)
        cam.keyframe_insert(data_path="location", frame=frame)
    scene.frame_set(1)
    stats_shell = audit()
    assert stats_shell["camera_staging"]["unresolved_scale_count"] == 0, stats_shell["camera_staging"]
    assert stats_shell["camera_staging"]["shot_count"] == 1, stats_shell["camera_staging"]


def check_unknown_scale_linear_motion():
    # Unknown-scale pure LINEAR translation (even with sub-degree heading jitter) still flags linear motion,
    # while remaining excluded from resolved_shots.
    scene, cam = reset_scene(1, 901, 30)
    # Place visible mesh behind camera so mesh_object_count > 0 while center ray misses everything.
    add_clean_cube("BehindCamera", (0.0, 0.0, 20.0), size=2.0)
    cam.rotation_euler = (0.0, 0.0, 0.0)
    keys = [
        (1, (-4.0, 0.0, 0.0), 0.0, "LINEAR"),
        (450, (4.0, 0.0, 0.0), math.radians(0.05), "CONSTANT"),
        (451, (-4.0, 0.0, 0.0), math.radians(40.0), "LINEAR"),
        (901, (4.0, 0.0, 0.0), math.radians(40.05), "LINEAR"),
    ]
    for frame, loc, yaw, _ in keys:
        cam.location = loc
        cam.rotation_euler = (0.0, yaw, 0.0)
        cam.keyframe_insert(data_path="location", frame=frame)
        cam.keyframe_insert(data_path="rotation_euler", frame=frame)
    for fc in cam.animation_data.action.fcurves:
        for kp, (_, _, _, interp) in zip(fc.keyframe_points, keys):
            kp.interpolation = interp
    scene.frame_set(1)
    stats = audit()
    res = evaluate(stats)
    staging = stats["camera_staging"]
    assert staging["hard_cut_count"] == 1, staging
    assert staging["unresolved_scale_count"] == 2, staging
    assert staging["shot_count"] == 0 and staging["static_shot_ratio"] is None, staging
    assert staging["moving_shot_count"] == 2 and staging["median_moving_cam_speed_cv"] < 0.02, staging
    assert {w["code"] for w in res["warnings"]} == {"mechanical_linear_camera_motion"}, res
    assert "unresolved_camera_scale" in {c["code"] for c in res["review_cues"]}, res
    assert not res["strict_passed"], res

    # Eased unknown-scale translation must NOT fail --strict.
    for fc in cam.animation_data.action.fcurves:
        for kp, (_, _, _, interp) in zip(fc.keyframe_points, keys):
            kp.interpolation = "CONSTANT" if interp == "CONSTANT" else "BEZIER"
    scene.frame_set(1)
    res_bez = evaluate(audit())
    assert res_bez["warnings"] == [] and res_bez["strict_passed"], res_bez
    assert "unresolved_camera_scale" in {c["code"] for c in res_bez["review_cues"]}, res_bez


def check_cut_symmetry_and_continuity():
    # Single-camera CONSTANT cut wide->close (5->3.8) and close->wide (3.8->5)
    # against a 2m hero centered at origin (front face z=+1.0) must both be detected symmetrically.
    for start_z, end_z in ((5.0, 3.8), (3.8, 5.0)):
        scene, cam = reset_scene(1, 181, 30)
        add_clean_cube("Hero", (0.0, 0.0, 0.0), size=2.0)
        cam.rotation_euler = (0.0, 0.0, 0.0)
        for frame, z in ((1, start_z), (90, start_z), (91, end_z), (181, end_z)):
            cam.location = (0.0, 0.0, z)
            cam.keyframe_insert(data_path="location", frame=frame)
        set_cam_interp(cam, "CONSTANT")
        scene.frame_set(1)
        staging = audit()["camera_staging"]
        assert staging["hard_cut_count"] == 1, (start_z, end_z, staging)
        assert staging["shot_count"] == 2 and staging["static_shot_count"] == 2, (start_z, end_z, staging)

    # Continuous fast dolly push-in ending in a static hold must NOT trigger a false hard cut.
    scene, cam = reset_scene(1, 121, 30)
    add_clean_cube("Hero", (0.0, 0.0, -0.5), size=1.0)
    cam.rotation_euler = (0.0, 0.0, 0.0)
    for frame, z in ((1, 8.0), (61, 1.2), (121, 1.2)):
        cam.location = (0.0, 0.0, z)
        cam.keyframe_insert(data_path="location", frame=frame)
    set_cam_interp(cam, "LINEAR")
    scene.frame_set(1)
    staging = audit()["camera_staging"]
    assert staging["hard_cut_count"] == 0, staging


def _make_grid_plane(name, nx=1, ny=1, size=2.0):
    mesh = bpy.data.meshes.new(name)
    verts = []
    for iy in range(ny + 1):
        y = -size * 0.5 + size * (iy / ny)
        for ix in range(nx + 1):
            x = -size * 0.5 + size * (ix / nx)
            verts.append((x, y, 0.0))
    faces = []
    stride = nx + 1
    for iy in range(ny):
        for ix in range(nx):
            i0 = iy * stride + ix
            faces.append((i0, i0 + 1, i0 + stride + 1, i0 + stride))
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(make_clean_material(name + "_Mat"))
    bpy.context.scene.collection.objects.link(obj)
    return obj


def _make_curved_cyclorama(name, width=4.0, floor_d=2.0, wall_h=2.0, radius=0.8, segs=12):
    profile = [(0.0, 0.0)]
    for i in range(segs + 1):
        ang = -math.pi * 0.5 + (math.pi * 0.5) * (i / segs)
        profile.append((floor_d + radius * math.cos(ang), radius + radius * math.sin(ang)))
    profile.append((floor_d + radius, radius + wall_h))
    verts = []
    for y, z in profile:
        verts.append((-width * 0.5, y, z))
        verts.append((width * 0.5, y, z))
    faces = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(profile) - 1)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(make_clean_material(name + "_Mat"))
    bpy.context.scene.collection.objects.link(obj)
    return obj


def check_flat_backdrop_matrix():
    # Positive cases: every flat backdrop variant must be flagged as fake_backdrop_plane_detected.
    def _run_positive(label, builder):
        scene, _ = reset_scene(1, 5, 30)
        obj = builder()
        scene.frame_set(1)
        stats = audit()
        res = evaluate(stats)
        flagged = [row["name"] for row in stats["fake_backdrop_objects"]]
        assert flagged == [obj.name], (label, flagged)
        assert "fake_backdrop_plane_detected" in {b["code"] for b in res["blocking_issues"]}, (label, res)
        assert not res["passed"] and not res["strict_passed"], (label, res)

    _run_positive("plain_plane", lambda: _make_grid_plane("Flat_Backdrop_Plain", 1, 1, 2.0))
    _run_positive("subdiv_128", lambda: _make_grid_plane("Flat_Backdrop_Subdiv", 128, 128, 1.0))

    def _solidified_128():
        obj = _make_grid_plane("Studio_Sweep_Solid128", 128, 128, 1.0)
        mod = obj.modifiers.new("Solidify", "SOLIDIFY")
        mod.thickness = 0.01
        return obj

    _run_positive("solidify_128_slab", _solidified_128)

    def _beveled_card():
        obj = _make_grid_plane("Stage_Backdrop_Bevel", 2, 2, 2.0)
        sol = obj.modifiers.new("Solidify", "SOLIDIFY")
        sol.thickness = 0.04
        bev = obj.modifiers.new("Bevel", "BEVEL")
        bev.width = 0.01
        bev.segments = 2
        return obj

    _run_positive("beveled_card", _beveled_card)

    def _rotated_card():
        obj = _make_grid_plane("Grey_Backdrop_Rot", 4, 4, 2.0)
        obj.rotation_euler = (math.radians(35.0), math.radians(-22.0), math.radians(60.0))
        return obj

    _run_positive("rotated_card", _rotated_card)

    def _degenerate_face_plane():
        mesh = bpy.data.meshes.new("Macro_Backdrop_Degen")
        mesh.from_pydata(
            [(-1.0, -1.0, 0.0), (1.0, -1.0, 0.0), (1.0, 1.0, 0.0), (-1.0, 1.0, 0.0), (0.0, 0.0, 5.0)],
            [],
            [(0, 1, 2, 3), (0, 0, 4)],
        )
        mesh.update()
        obj = bpy.data.objects.new("Macro_Backdrop_Degen", mesh)
        obj.data.materials.append(make_clean_material("Macro_Backdrop_Degen_Mat"))
        bpy.context.scene.collection.objects.link(obj)
        return obj

    _run_positive("degenerate_face_plane", _degenerate_face_plane)

    # Negative cases: genuinely curved sweeps and non-backdrop objects must NOT be flagged.
    scene, _ = reset_scene(1, 5, 30)
    backdrop("Studio_Sweep_Bent", 0.4)
    _make_curved_cyclorama("Studio_Sweep_Cyc")
    _make_grid_plane("Workbench_Table", 4, 4, 2.0)
    scene.frame_set(1)
    stats_neg = audit()
    res_neg = evaluate(stats_neg)
    assert stats_neg["fake_backdrop_objects"] == [], stats_neg["fake_backdrop_objects"]
    assert res_neg["passed"], res_neg


def check():
    check_existing_smoke()
    check_linear_dolly_and_uneven_depth_pan()
    check_raycast_visibility_guards()
    check_unknown_scale_linear_motion()
    check_cut_symmetry_and_continuity()
    check_flat_backdrop_matrix()
    print("BLENDER MECHANICAL PROBE PASS", flush=True)


if __name__ == "__main__":
    if "--factory-startup" not in sys.argv or bpy.data.filepath or not bpy.app.background:
        raise RuntimeError("Use a disposable background process with --factory-startup")
    check()
