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
        assert "fake_backdrop_plane_detected" in {w["code"] for w in res["warnings"]}, (label, res)
        assert res["passed"] and not res["strict_passed"], (label, res)
        res_strict = colab_cli.evaluate_industrial_audit(stats, min_scene_triangles=0, strict_heuristics=True)
        assert "fake_backdrop_plane_detected" in {b["code"] for b in res_strict["blocking_issues"]}, (label, res_strict)
        assert not res_strict["passed"] and not res_strict["strict_passed"], (label, res_strict)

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


def _add_two_box_mesh(name, boxes, location=(0.0, 0.0, 0.0)):
    mesh = bpy.data.meshes.new(name)
    verts, faces = [], []
    for (x0, x1), (y0, y1), (z0, z1) in boxes:
        base = len(verts)
        for x in (x0, x1):
            for y in (y0, y1):
                for z in (z0, z1):
                    verts.append((x, y, z))
        faces.extend([
            (base + 0, base + 1, base + 3, base + 2), (base + 4, base + 6, base + 7, base + 5),
            (base + 0, base + 4, base + 5, base + 1), (base + 2, base + 3, base + 7, base + 6),
            (base + 0, base + 2, base + 6, base + 4), (base + 1, base + 5, base + 7, base + 3),
        ])
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.data.materials.append(make_clean_material(name + "_Mat"))
    bpy.context.scene.collection.objects.link(obj)
    return obj


def check_sweep_intervals_and_expected_contacts():
    # Verify per-face-pair verifiable region/face constraints, same-frame multi-region
    # penetration detection, consecutive intervals, approx_world_point, and raw hit retention.
    scene, cam = reset_scene(1, 9, 30)
    cam.location = (0.0, 2.0, 8.0)
    cam.rotation_euler = (0.0, 0.0, 0.0)
    # FixedStop has two distinct regions in one mesh: expected lower stop (y=0) and upper flange (y=4).
    target = _add_two_box_mesh(
        "FixedStop",
        [((-0.5, 0.5), (-0.5, 0.5), (-0.5, 0.5)), ((-0.1, 0.5), (3.5, 4.5), (-0.5, 0.5))],
    )
    arm = _add_two_box_mesh(
        "MovingArm",
        [((-0.5, 0.5), (-0.4, 0.4), (-0.4, 0.4)), ((-0.5, 0.5), (3.6, 4.4), (-0.4, 0.4))],
        location=(-2.0, 0.0, 0.0),
    )
    # Frame 1: clear. Frame 2: touches ONLY expected lower stop (y=0).
    # Frame 3: touches BOTH expected lower stop (y=0) AND unexpected upper flange (y=4) on the SAME frame!
    # Frame 4..5: clear. Frame 6..7: touches lower stop OUTSIDE expected frame window [2, 3]. Frame 8..9: clear.
    for frame, x in ((1, -2.0), (2, -0.8), (3, -0.3), (4, -2.0), (6, -0.8), (7, -0.8), (8, -2.0)):
        arm.location = (x, 0.0, 0.0)
        arm.keyframe_insert(data_path="location", frame=frame)
    set_cam_interp(arm, "CONSTANT")
    scene.frame_set(1)
    report = sweep(
        [target.name, arm.name],
        [(target.name, arm.name)],
        start=1,
        end=9,
        substeps=1,
        expected_contacts=[{
            "pair": (arm.name, target.name),
            "part": "lower_stop_face",
            "start": 2,
            "end": 3,
            "bounds": {"space": target.name, "min": [-1.0, -1.0, -1.0], "max": [1.0, 1.0, 1.0]},
        }],
    )
    # Raw surface_overlaps preserves ALL four hit frames (2, 3, 6, 7).
    assert [hit["frame"] for hit in report["surface_overlaps"]] == [2.0, 3.0, 6.0, 7.0], report
    hit2, hit3, hit6, hit7 = report["surface_overlaps"]
    assert hit2["expected"] is True and hit2["unexpected_face_pair_count"] == 0 and hit2["expected_face_pair_count"] > 0, hit2
    assert hit2["matched_expected_contacts"][0]["part"] == "lower_stop_face", hit2
    # Frame 3 has expected lower contact AND unexpected upper-flange contact at y≈4 on the SAME frame.
    assert hit3["expected"] is False and hit3["expected_face_pair_count"] > 0 and hit3["unexpected_face_pair_count"] > 0, hit3
    assert 3.0 <= hit3["unexpected_approx_world_point"][1] <= 5.0, hit3
    assert hit6["expected"] is False and hit7["expected"] is False, (hit6, hit7)
    # Unexpected lists catch frame 3 (localized at y≈4) and interval 6..7 (outside time window, y≈0).
    assert [hit["frame"] for hit in report["unexpected_surface_overlaps"]] == [3.0, 6.0, 7.0], report
    assert 3.0 <= report["unexpected_surface_overlaps"][0]["approx_world_point"][1] <= 5.0, report["unexpected_surface_overlaps"]
    assert len(report["collision_intervals"]) == 2, report["collision_intervals"]
    assert (report["collision_intervals"][0]["start_frame"], report["collision_intervals"][0]["end_frame"],
            report["collision_intervals"][0]["all_expected"], report["collision_intervals"][0]["any_expected"]) == (2.0, 3.0, False, True), report["collision_intervals"]
    assert len(report["unexpected_collision_intervals"]) == 2, report["unexpected_collision_intervals"]
    assert (report["unexpected_collision_intervals"][0]["start_frame"],
            report["unexpected_collision_intervals"][0]["end_frame"]) == (3.0, 3.0), report["unexpected_collision_intervals"]
    assert (report["unexpected_collision_intervals"][1]["start_frame"],
            report["unexpected_collision_intervals"][1]["end_frame"]) == (6.0, 7.0), report["unexpected_collision_intervals"]

    # Verify evaluated face_indices constraint separates lower box faces (0..5) from upper box faces (6..11).
    report_faces = sweep(
        [target.name, arm.name],
        [(target.name, arm.name)],
        start=2,
        end=3,
        substeps=1,
        expected_contacts=[{
            "pair": (target.name, arm.name),
            "part": "lower_stop_faces",
            "start": 2,
            "end": 3,
            "face_indices": {target.name: [0, 1, 2, 3, 4, 5]},
        }],
    )
    assert [hit["expected"] for hit in report_faces["surface_overlaps"]] == [True, False], report_faces
    assert [hit["frame"] for hit in report_faces["unexpected_surface_overlaps"]] == [3.0], report_faces
    assert 3.0 <= report_faces["unexpected_surface_overlaps"][0]["approx_world_point"][1] <= 5.0, report_faces

    # Singular transform on the reference space mesh cannot localize -> must fail closed (remain unexpected).
    target.scale = (1.0, 1.0, 0.0)
    scene.frame_set(1)
    report_sing = sweep(
        [target.name, arm.name],
        [(target.name, arm.name)],
        start=2,
        end=2,
        substeps=1,
        expected_contacts=[{
            "pair": (arm.name, target.name),
            "part": "lower_stop_face",
            "start": 2,
            "end": 2,
            "bounds": {"space": target.name, "min": [-1.0, -1.0, -1.0], "max": [1.0, 1.0, 1.0]},
        }],
    )
    assert len(report_sing["unexpected_surface_overlaps"]) == 1 and report_sing["surface_overlaps"][0]["expected"] is False, report_sing

    # Exact triangle-triangle intersection bounds test (AABB overlap center (8,5,0) lies
    # outside real intersection segment x=8, z=0, y in [1,2]).
    scene, cam = reset_scene(1, 1, 30)
    cam.location = (5.0, 5.0, 10.0)
    cam.rotation_euler = (0.0, 0.0, 0.0)

    def _add_single_tri(name, verts):
        m = bpy.data.meshes.new(name)
        m.from_pydata(verts, [], [(0, 1, 2)])
        m.update()
        o = bpy.data.objects.new(name, m)
        o.data.materials.append(make_clean_material(name + "_Mat"))
        scene.collection.objects.link(o)
        return o

    _add_single_tri("TriA", [(0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (0.0, 10.0, 0.0)])
    _add_single_tri("TriB", [(8.0, 1.0, -1.0), (8.0, 1.0, 1.0), (8.0, 9.0, 0.0)])
    scene.frame_set(1)
    # 1) Bounds around AABB center y in [4,6] must REJECT (real segment is y in [1,2]).
    r_false_aabb = sweep(
        ["TriA", "TriB"], [("TriA", "TriB")], start=1, end=1,
        expected_contacts=[{
            "pair": ("TriA", "TriB"), "part": "wrong_y_band", "start": 1, "end": 1,
            "bounds": {"space": "world", "min": [7.99, 4.0, -0.01], "max": [8.01, 6.0, 0.01]},
        }],
    )
    assert r_false_aabb["surface_overlaps"][0]["expected"] is False, r_false_aabb
    assert len(r_false_aabb["unexpected_surface_overlaps"]) == 1, r_false_aabb
    assert r_false_aabb["surface_overlaps"][0]["approx_world_point"] == [8.0, 1.5, 0.0], r_false_aabb

    # 2) Bounds covering exact intersection segment y in [0.99, 2.01] must ACCEPT.
    r_exact = sweep(
        ["TriA", "TriB"], [("TriA", "TriB")], start=1, end=1,
        expected_contacts=[{
            "pair": ("TriA", "TriB"), "part": "real_segment", "start": 1, "end": 1,
            "bounds": {"space": "world", "min": [7.99, 0.99, -0.01], "max": [8.01, 2.01, 0.01]},
        }],
    )
    assert r_exact["surface_overlaps"][0]["expected"] is True, r_exact
    assert r_exact["unexpected_surface_overlaps"] == [], r_exact

    # 3) Bounds covering only part of segment y in [0.99, 1.5] must REJECT (partial overflow).
    r_partial = sweep(
        ["TriA", "TriB"], [("TriA", "TriB")], start=1, end=1,
        expected_contacts=[{
            "pair": ("TriA", "TriB"), "part": "partial_segment", "start": 1, "end": 1,
            "bounds": {"space": "world", "min": [7.99, 0.99, -0.01], "max": [8.01, 1.5, 0.01]},
        }],
    )
    assert r_partial["surface_overlaps"][0]["expected"] is False, r_partial
    assert len(r_partial["unexpected_surface_overlaps"]) == 1, r_partial

    # 4) Coplanar exact intersection helper + fail-closed unproven intersection check.
    from mathutils import Vector
    from mechanical_checks import _tri_pair_matches_spec, _tri_tri_intersection_points

    cop_pts = _tri_tri_intersection_points(
        (Vector((0.0, 0.0, 0.0)), Vector((4.0, 0.0, 0.0)), Vector((0.0, 4.0, 0.0))),
        (Vector((1.0, 0.0, 0.0)), Vector((3.0, 0.0, 0.0)), Vector((1.0, 2.0, 0.0))),
    )
    assert cop_pts and len(cop_pts) == 3, cop_pts
    full_spec = {"bounds": {"space": "world", "min": [0.99, -0.01, -0.01], "max": [3.01, 2.01, 0.01]}}
    part_spec = {"bounds": {"space": "world", "min": [0.99, -0.01, -0.01], "max": [2.0, 2.01, 0.01]}}
    assert _tri_pair_matches_spec(full_spec, "A", "B", 0, 0, cop_pts, {}) is True
    assert _tri_pair_matches_spec(part_spec, "A", "B", 0, 0, cop_pts, {}) is False
    # Unproven intersection (None) must fail closed for bounds rules.
    assert _tri_pair_matches_spec(full_spec, "A", "B", 0, 0, None, {}) is False


def check_liquid_chamfer_screen():
    reset_scene()
    obj = add_clean_cube("Unmarked", (0, 0, -5))
    obj.modifiers.clear()
    mat = obj.data.materials[0]

    def warned():
        # In-memory ID property edits need explicit dependency graph updates.
        for data in (obj, obj.data, mat):
            data.update_tag()
        bpy.context.view_layer.update()
        return any(w["code"] == "unbeveled_low_detail_meshes" for w in evaluate(audit())["warnings"])

    assert warned()
    obj["svp_phase"] = obj.data["svp_phase"] = "liquid"
    assert warned()
    mat["svp_phase"] = "liquid"
    assert not warned()
    obj.data["svp_phase"] = "solid"
    assert warned()
    obj.data["svp_phase"] = "liquid"
    obj.data.materials.append(mat)
    assert not warned()
    obj.data.materials.append(None)
    assert warned()
    steel = make_clean_material("Liquid")
    steel["svp_phase"] = "solid"
    obj.data.materials[2] = steel
    assert warned()
    obj.material_slots[2].link = "OBJECT"
    obj.material_slots[2].material = mat
    assert warned()
    print("Liquid and conflicting material checks passed")


def check_camera_fcurve_bezier_and_jitter_guard():
    # Positive case: AUTO_CLAMPED eased dolly + monotonic focus pull + CONSTANT hard cut with zeroed shutter.
    scene, cam = reset_scene(1, 180, 30)
    add_clean_cube("Hero", (0.0, 0.0, 0.0), size=2.0)
    cam.data.dof.use_dof = True
    cam.rotation_euler = (0.0, 0.0, 0.0)
    scene.render.use_motion_blur = True
    scene.render.motion_blur_position = "CENTER"
    scene.render.motion_blur_shutter = 0.25

    shot_keys = [
        (1, (0.0, 0.0, 6.0), 50.0, 6.0, 8.0, "BEZIER"),
        (45, (0.0, 0.0, 4.2), 55.0, 4.2, 8.0, "BEZIER"),
        (90, (0.0, 0.0, 3.0), 60.0, 3.0, 8.0, "CONSTANT"),
        (91, (1.5, 0.0, 5.5), 40.0, 5.5, 16.0, "BEZIER"),
        (180, (0.2, 0.0, 3.5), 40.0, 3.5, 16.0, "BEZIER"),
    ]
    for fr, loc, lens, fdist, fstop, _ in shot_keys:
        cam.location = loc
        cam.keyframe_insert(data_path="location", frame=fr)
        cam.data.lens = lens
        cam.data.keyframe_insert(data_path="lens", frame=fr)
        cam.data.dof.focus_distance = fdist
        cam.data.keyframe_insert(data_path="dof.focus_distance", frame=fr)
        cam.data.dof.aperture_fstop = fstop
        cam.data.keyframe_insert(data_path="dof.aperture_fstop", frame=fr)
    for owner in (cam, cam.data):
        ad = owner.animation_data
        act = ad.action
        fcs = (
            list(act.layers[0].strips[0].channelbag(ad.action_slot).fcurves)
            if getattr(ad, "action_slot", None) and getattr(act, "layers", None)
            else list(act.fcurves)
        )
        for fc in fcs:
            for kp, row in zip(fc.keyframe_points, shot_keys):
                kp.interpolation = row[5]
                kp.handle_left_type = "AUTO_CLAMPED"
                kp.handle_right_type = "AUTO_CLAMPED"
            fc.update()

    # Zero shutter on both sides of cut 90 -> 91
    for fr, sh in ((1, 0.25), (89, 0.25), (90, 0.0), (91, 0.0), (92, 0.25), (180, 0.25)):
        scene.render.motion_blur_shutter = sh
        scene.keyframe_insert(data_path="render.motion_blur_shutter", frame=fr)
    s_ad = scene.animation_data
    s_fcs = (
        list(s_ad.action.layers[0].strips[0].channelbag(s_ad.action_slot).fcurves)
        if getattr(s_ad, "action_slot", None) and getattr(s_ad.action, "layers", None)
        else list(s_ad.action.fcurves)
    )
    for fc in s_fcs:
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"
        fc.update()

    scene.frame_set(1)
    stats_pos = audit()
    res_pos = evaluate(stats_pos)
    fg_pos = stats_pos["camera_fcurve_guard"]
    assert fg_pos["bezier_overshoots"] == [], fg_pos
    assert fg_pos["hf_jitter_bursts"] == [], fg_pos
    assert fg_pos["hard_cut_nonzero_shutter"] == [], fg_pos
    assert fg_pos["hard_cut_frames"] == [91], fg_pos
    assert res_pos["passed"] and res_pos["strict_passed"], res_pos

    # Non-zero shutter at hard cut with use_motion_blur=True must flag hard_cut_nonzero_motion_blur_shutter.
    for fc in s_fcs:
        for kp in fc.keyframe_points:
            kp.co.y = 0.25
        fc.update()
    stats_mb = audit()
    res_mb = evaluate(stats_mb)
    assert len(stats_mb["camera_fcurve_guard"]["hard_cut_nonzero_shutter"]) == 1, stats_mb["camera_fcurve_guard"]
    assert "hard_cut_nonzero_motion_blur_shutter" in {w["code"] for w in res_mb["warnings"]}, res_mb
    assert not res_mb["strict_passed"], res_mb
    # Disabling motion blur clears the alert cleanly (zero false positives on static non-MB scenes).
    scene.render.use_motion_blur = False
    stats_nomb = audit()
    assert stats_nomb["camera_fcurve_guard"]["hard_cut_nonzero_shutter"] == [], stats_nomb["camera_fcurve_guard"]

    # Negative case 1: V5-style dense 3-frame BEZIER keyframes with stale shifted handles -> 10 Hz camera overshoot/jitter.
    scene, cam = reset_scene(1, 61, 30)
    add_clean_cube("Hero", (0.0, 0.0, 0.0), size=2.0)
    cam.rotation_euler = (0.0, 0.0, 0.0)
    for fr in range(1, 62, 3):
        t = (fr - 1) / 60.0
        cam.location = (0.0, 0.0, 5.0 - 0.1 * t)
        cam.rotation_euler = (math.radians(1.0) * t, 0.0, 0.0)
        cam.keyframe_insert(data_path="location", frame=fr)
        cam.keyframe_insert(data_path="rotation_euler", frame=fr)
    ad = cam.animation_data
    fcs = (
        list(ad.action.layers[0].strips[0].channelbag(ad.action_slot).fcurves)
        if getattr(ad, "action_slot", None) and getattr(ad.action, "layers", None)
        else list(ad.action.fcurves)
    )
    for fc in fcs:
        if fc.data_path == "location" and fc.array_index == 2:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = "FREE"
                kp.handle_right_type = "FREE"
                kp.handle_left.x = kp.co.x - 1.0
                kp.handle_right.x = kp.co.x + 1.0
                # Simulate V5 stale translated handles opposing the linear dolly (10 Hz sawtooth)
                kp.handle_left.y = kp.co.y - 0.025
                kp.handle_right.y = kp.co.y + 0.025
            fc.update()
        elif fc.data_path == "rotation_euler" and fc.array_index == 0:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = "FREE"
                kp.handle_right_type = "FREE"
                kp.handle_left.x = kp.co.x - 1.0
                kp.handle_right.x = kp.co.x + 1.0
                kp.handle_left.y = kp.co.y - math.radians(0.8)
                kp.handle_right.y = kp.co.y + math.radians(0.8)
            fc.update()
    scene.frame_set(1)
    stats_v5_cam = audit()
    res_v5_cam = evaluate(stats_v5_cam)
    block_codes = {b["code"] for b in res_v5_cam["blocking_issues"]}
    assert not res_v5_cam["passed"] and not res_v5_cam["strict_passed"], res_v5_cam
    assert {"fcurve_bezier_overshoot", "camera_or_aperture_hf_jitter"} <= block_codes, res_v5_cam
    ov_channels = {row["channel"] for row in stats_v5_cam["camera_fcurve_guard"]["bezier_overshoots"]}
    assert "Camera/location[2]" in ov_channels and "Camera/rotation_euler[0]" in ov_channels, ov_channels

    # Negative case 2: V5-style dof.aperture_fstop f/68 <-> f/38 10 Hz aperture breathing.
    scene, cam = reset_scene(1, 61, 30)
    add_clean_cube("Hero", (0.0, 0.0, 0.0), size=2.0)
    cam.location = (0.0, 0.0, 5.0)
    cam.rotation_euler = (0.0, 0.0, 0.0)
    cam.data.dof.use_dof = True
    for fr in range(1, 62, 3):
        cam.data.dof.aperture_fstop = 68.0
        cam.data.keyframe_insert(data_path="dof.aperture_fstop", frame=fr)
    dad = cam.data.animation_data
    dfcs = (
        list(dad.action.layers[0].strips[0].channelbag(dad.action_slot).fcurves)
        if getattr(dad, "action_slot", None) and getattr(dad.action, "layers", None)
        else list(dad.action.fcurves)
    )
    for fc in dfcs:
        if fc.data_path == "dof.aperture_fstop":
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = "FREE"
                kp.handle_right_type = "FREE"
                kp.handle_left.x = kp.co.x - 1.0
                kp.handle_right.x = kp.co.x + 1.0
                # Residual f/28 handles pull mid-interval down toward f/38!
                kp.handle_left.y = 28.0
                kp.handle_right.y = 28.0
            fc.update()
    scene.frame_set(1)
    stats_v5_dof = audit()
    res_v5_dof = evaluate(stats_v5_dof)
    dof_blocks = {b["code"] for b in res_v5_dof["blocking_issues"]}
    assert not res_v5_dof["passed"], res_v5_dof
    assert {"fcurve_bezier_overshoot", "camera_or_aperture_hf_jitter"} <= dof_blocks, res_v5_dof
    ap_ov = [r for r in stats_v5_dof["camera_fcurve_guard"]["bezier_overshoots"] if r["data_path"] == "dof.aperture_fstop"]
    ap_hf = [r for r in stats_v5_dof["camera_fcurve_guard"]["hf_jitter_bursts"] if r["data_path"] == "dof.aperture_fstop"]
    assert ap_ov and ap_ov[0]["max_overshoot"] >= 20.0, ap_ov
    assert ap_hf and ap_hf[0]["max_amplitude"] >= 20.0, ap_hf
    print("Camera & aperture Bezier overshoot / HF jitter / cut shutter guards passed")


def check():
    check_existing_smoke()
    check_sweep_intervals_and_expected_contacts()
    check_linear_dolly_and_uneven_depth_pan()
    check_raycast_visibility_guards()
    check_unknown_scale_linear_motion()
    check_cut_symmetry_and_continuity()
    check_flat_backdrop_matrix()
    check_liquid_chamfer_screen()
    check_camera_fcurve_bezier_and_jitter_guard()
    print("BLENDER MECHANICAL PROBE PASS", flush=True)


if __name__ == "__main__":
    if "--factory-startup" not in sys.argv or bpy.data.filepath or not bpy.app.background:
        raise RuntimeError("Use a disposable background process with --factory-startup")
    check()
