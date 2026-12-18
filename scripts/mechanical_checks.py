"""Numerical and media diagnostics for selected mechanical shots. No rendering or approval."""
import array
import json
import math
from pathlib import Path
import statistics
import struct
import subprocess
import sys


REVIEW_STATUS = "technical_screening_only_not_visual_acceptance"


def _is_finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def gear_residuals(driver, driven, teeth_in, teeth_out, *, internal=False, carrier=None):
    """Return measured minus expected output displacement in radians per sample.

    Use unwrapped angles about consistently oriented parallel axes during a
    single engagement. Supply carrier angles for an orbiting mesh. This tests
    relative travel only, not starting alignment, geometry, torque or contact.
    """
    if any(type(n) is not int or n <= 0 for n in (teeth_in, teeth_out)):
        raise ValueError("positive integer tooth counts required")
    if type(internal) is not bool:
        raise ValueError("internal must be a boolean")
    a, b = list(driver), list(driven)
    c = [0.] * len(a) if carrier is None else list(carrier)
    if len(a) < 2 or len(a) != len(b) or len(a) != len(c):
        raise ValueError("synchronized tracks with at least two samples required")
    ratio = (1 if internal else -1) * teeth_in / teeth_out
    result = []
    for x, y, z in zip(a, b, c):
        if not all(_is_finite_number(v) for v in (x, y, z)):
            raise ValueError("finite radian samples required")
        orbit = z - c[0]
        residual = y - b[0] - orbit - ratio * (x - a[0] - orbit)
        if not math.isfinite(residual):
            raise ValueError("non-finite displacement")
        result.append(residual)
    return result


def loop_symmetry_error(start_angle, end_angle, symmetry_order=1):
    """Return signed radians residual to the nearest 2*pi/symmetry_order multiple.

    Tests cyclic phase closure only. Symmetry closure is valid only when teeth,
    markings, wear, attachments and downstream parts also repeat at that order.
    """
    if not (_is_finite_number(start_angle) and _is_finite_number(end_angle)):
        raise ValueError("finite radian start and end angles required")
    if type(symmetry_order) is not int or symmetry_order < 1:
        raise ValueError("positive integer symmetry_order required")
    step = math.tau / symmetry_order
    delta = end_angle - start_angle
    residual = delta - round(delta / step) * step
    if not math.isfinite(residual):
        raise ValueError("non-finite symmetry residual")
    return float(residual)


def monotonic_check(samples, *, direction=1, tolerance=1e-9):
    """Check that a numeric track advances monotonically in the requested direction."""
    if type(direction) is not int or direction not in (-1, 1):
        raise ValueError("direction must be integer +1 or -1")
    if not _is_finite_number(tolerance) or tolerance < 0:
        raise ValueError("finite non-negative tolerance required")
    vals = list(samples)
    if len(vals) < 2 or not all(_is_finite_number(v) for v in vals):
        raise ValueError("at least two finite numeric samples required")
    violations = []
    worst_reversal = 0.0
    for idx in range(1, len(vals)):
        step = (vals[idx] - vals[idx - 1]) * direction
        if not math.isfinite(step):
            raise ValueError("non-finite sample difference")
        if step < -tolerance:
            reversal = float(-step)
            if reversal > worst_reversal:
                worst_reversal = reversal
            violations.append({
                "index": idx,
                "previous": vals[idx - 1],
                "current": vals[idx],
                "reversal": reversal,
            })
    net_change = vals[-1] - vals[0]
    if not math.isfinite(net_change):
        raise ValueError("non-finite net change")
    return {
        "monotonic": len(violations) == 0,
        "direction": direction,
        "tolerance": float(tolerance),
        "samples": len(vals),
        "net_change": net_change,
        "violation_count": len(violations),
        "worst_reversal": worst_reversal,
        "violations": violations,
    }


def _normalize_expected_contacts(expected_contacts, names):
    """Validate pair, part label, frame window and verifiable region/face locator."""
    if expected_contacts is None:
        return []
    if not isinstance(expected_contacts, (list, tuple)):
        raise ValueError("expected_contacts must be a sequence of contact dicts")
    name_set = set(names)
    normalized = []
    for entry in expected_contacts:
        if not isinstance(entry, dict):
            raise ValueError("each expected_contacts entry must be a dict")
        pair = entry.get("pair")
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or not all(isinstance(p, str) and p in name_set for p in pair)
                or pair[0] == pair[1]):
            raise ValueError("expected_contacts pair must name two distinct selected meshes")
        pair_set = {pair[0], pair[1]}
        part = entry.get("part")
        if not isinstance(part, str) or not part.strip():
            raise ValueError("expected_contacts requires a non-empty part/feature label")
        c_start = entry.get("start")
        c_end = entry.get("end")
        if not (_is_finite_number(c_start) and _is_finite_number(c_end)) or c_end < c_start:
            raise ValueError("expected_contacts requires finite start <= end frame bounds")
        note = entry.get("note")
        if note is not None and not isinstance(note, str):
            raise ValueError("expected_contacts note must be a string when provided")

        bounds = entry.get("bounds")
        face_indices = entry.get("face_indices")
        if bounds is None and face_indices is None:
            raise ValueError(
                "expected_contacts requires a verifiable locator: 'bounds' (with 'space', 'min', 'max') "
                "and/or 'face_indices' (mapping pair mesh names to evaluated polygon indices)"
            )

        norm_bounds = None
        if bounds is not None:
            if not isinstance(bounds, dict):
                raise ValueError("expected_contacts bounds must be a dict")
            space = bounds.get("space")
            if space != "world" and space not in pair_set:
                raise ValueError("expected_contacts bounds.space must be 'world' or one of the pair mesh names")
            bmin = bounds.get("min")
            bmax = bounds.get("max")
            if (not isinstance(bmin, (list, tuple)) or not isinstance(bmax, (list, tuple))
                    or len(bmin) != 3 or len(bmax) != 3
                    or not all(_is_finite_number(v) for v in (*bmin, *bmax))
                    or any(lo > hi for lo, hi in zip(bmin, bmax))):
                raise ValueError("expected_contacts bounds requires finite 3-vectors min <= max")
            norm_bounds = {
                "space": space,
                "min": [float(v) for v in bmin],
                "max": [float(v) for v in bmax],
            }

        norm_faces = None
        if face_indices is not None:
            if not isinstance(face_indices, dict) or not face_indices:
                raise ValueError("expected_contacts face_indices must be a non-empty dict")
            norm_faces = {}
            for mesh_name, idxs in face_indices.items():
                if mesh_name not in pair_set:
                    raise ValueError("expected_contacts face_indices keys must name meshes in pair")
                if (not isinstance(idxs, (list, tuple, set, frozenset)) or not idxs
                        or not all(type(i) is int and i >= 0 for i in idxs)):
                    raise ValueError("expected_contacts face_indices values must be non-empty non-negative int collections")
                norm_faces[mesh_name] = sorted(set(idxs))

        row = {
            "pair": [pair[0], pair[1]],
            "part": part.strip(),
            "start": float(c_start),
            "end": float(c_end),
        }
        if norm_bounds is not None:
            row["bounds"] = norm_bounds
        if norm_faces is not None:
            row["face_indices"] = norm_faces
        if note:
            row["note"] = note
        normalized.append(row)
    return normalized


def _aggregate_intervals(indexed_hits):
    """Group consecutive sample-index hits per ordered pair into frame intervals."""
    by_pair = {}
    for sample_idx, hit in indexed_hits:
        key = tuple(hit["pair"])
        by_pair.setdefault(key, []).append((sample_idx, hit))
    intervals = []
    for pair_key, rows in by_pair.items():
        rows.sort(key=lambda item: item[0])
        cur = None
        last_idx = None
        for sample_idx, hit in rows:
            if cur is None or sample_idx != last_idx + 1:
                if cur is not None:
                    intervals.append(cur)
                cur = {
                    "pair": list(pair_key),
                    "start_frame": hit["frame"],
                    "end_frame": hit["frame"],
                    "sample_count": 1,
                    "max_face_pair_count": hit["face_pair_count"],
                    "first_approx_world_point": hit.get("approx_world_point"),
                    "all_expected": bool(hit.get("expected", False)),
                    "any_expected": bool(hit.get("expected", False)),
                }
            else:
                cur["end_frame"] = hit["frame"]
                cur["sample_count"] += 1
                if hit["face_pair_count"] > cur["max_face_pair_count"]:
                    cur["max_face_pair_count"] = hit["face_pair_count"]
                cur["all_expected"] = cur["all_expected"] and bool(hit.get("expected", False))
                cur["any_expected"] = cur["any_expected"] or bool(hit.get("expected", False))
            last_idx = sample_idx
        if cur is not None:
            intervals.append(cur)
    intervals.sort(key=lambda r: (r["start_frame"], r["pair"]))
    return intervals


def _clip_poly_2d(subject, clip_edges):
    """Clip a 2D polygon against CCW half-planes using Sutherland-Hodgman."""
    output = list(subject)
    for (ax, ay), (bx, by) in clip_edges:
        if not output:
            return []
        ex, ey = bx - ax, by - ay
        edge_eps = max(1e-15, 1e-9 * math.hypot(ex, ey))
        inp = output
        output = []
        s = inp[-1]
        ds = ex * (s[1] - ay) - ey * (s[0] - ax)
        s_in = ds >= -edge_eps
        for e in inp:
            de = ex * (e[1] - ay) - ey * (e[0] - ax)
            e_in = de >= -edge_eps
            if e_in:
                if not s_in:
                    denom = ds - de
                    if abs(denom) > 1e-18:
                        t = max(0.0, min(1.0, ds / denom))
                        output.append((s[0] + t * (e[0] - s[0]), s[1] + t * (e[1] - s[1])))
                output.append(e)
            elif s_in:
                denom = ds - de
                if abs(denom) > 1e-18:
                    t = max(0.0, min(1.0, ds / denom))
                    output.append((s[0] + t * (e[0] - s[0]), s[1] + t * (e[1] - s[1])))
            s, ds, s_in = e, de, e_in
    return output


def _plane_tri_segment(tri, plane_pt, plane_n, line_dir):
    """Intersect a 3D triangle with a plane and return extreme points along line_dir."""
    tri_scale = max(1e-12, max((tri[i] - tri[(i + 1) % 3]).length for i in range(3)))
    eps = 1e-9 * tri_scale
    dists = [plane_n.dot(v - plane_pt) for v in tri]
    pts = []
    for i in range(3):
        vi, di = tri[i], dists[i]
        vj, dj = tri[(i + 1) % 3], dists[(i + 1) % 3]
        if abs(di) <= eps:
            pts.append(vi)
        if (di > eps and dj < -eps) or (di < -eps and dj > eps):
            t = di / (di - dj)
            pts.append(vi + (vj - vi) * t)
    if not pts:
        return None
    scored = [(line_dir.dot(p), p) for p in pts]
    s_min, p_min = min(scored, key=lambda item: item[0])
    s_max, p_max = max(scored, key=lambda item: item[0])
    return s_min, p_min, s_max, p_max


def _tri_tri_intersection_points(tri_a, tri_b):
    """Return exact extreme vertices of convex tri_a ∩ tri_b, or None if unproven."""
    a0, a1, a2 = tri_a
    b0, b1, b2 = tri_b
    na = (a1 - a0).cross(a2 - a0)
    nb = (b1 - b0).cross(b2 - b0)
    if na.length <= 1e-18 or nb.length <= 1e-18:
        return None
    na = na.normalized()
    nb = nb.normalized()
    scale = max(1e-12, max((v - a0).length for v in (a1, a2, b0, b1, b2)))
    cross_n = na.cross(nb)
    if cross_n.length <= 1e-7:
        if any(abs(na.dot(v - a0)) > 1e-6 * scale for v in tri_b):
            return None
        vec_cls = a0.__class__
        ref = vec_cls((1.0, 0.0, 0.0)) if abs(na.x) < 0.9 else vec_cls((0.0, 1.0, 0.0))
        u_axis = na.cross(ref).normalized()
        v_axis = na.cross(u_axis).normalized()
        pa = [(u_axis.dot(v - a0), v_axis.dot(v - a0)) for v in tri_a]
        pb = [(u_axis.dot(v - a0), v_axis.dot(v - a0)) for v in tri_b]
        area_b = (pb[1][0] - pb[0][0]) * (pb[2][1] - pb[0][1]) - (pb[1][1] - pb[0][1]) * (pb[2][0] - pb[0][0])
        if abs(area_b) <= 1e-18:
            return None
        if area_b < 0.0:
            pb = [pb[0], pb[2], pb[1]]
        clip_edges = [(pb[i], pb[(i + 1) % 3]) for i in range(3)]
        clipped = _clip_poly_2d(pa, clip_edges)
        if not clipped:
            return None
        return [a0 + u_axis * u + v_axis * w for u, w in clipped]

    line_dir = cross_n.normalized()
    seg_a = _plane_tri_segment(tri_a, b0, nb, line_dir)
    seg_b = _plane_tri_segment(tri_b, a0, na, line_dir)
    if seg_a is None or seg_b is None:
        return None
    sa0, pa0, sa1, pa1 = seg_a
    sb0, pb0, sb1, pb1 = seg_b
    lo_s, lo_p = (sa0, pa0) if sa0 >= sb0 else (sb0, pb0)
    hi_s, hi_p = (sa1, pa1) if sa1 <= sb1 else (sb1, pb1)
    if lo_s > hi_s + 1e-7 * scale:
        return None
    if (hi_p - lo_p).length <= 1e-9 * scale:
        return [lo_p]
    return [lo_p, hi_p]


def _face_pair_aabb_midpoint(verts_a, poly_a, verts_b, poly_b):
    """Fallback diagnostic coordinate when exact intersection points are unavailable."""
    ax = [verts_a[v].x for v in poly_a]
    ay = [verts_a[v].y for v in poly_a]
    az = [verts_a[v].z for v in poly_a]
    bx = [verts_b[v].x for v in poly_b]
    by = [verts_b[v].y for v in poly_b]
    bz = [verts_b[v].z for v in poly_b]
    cx = 0.5 * (max(min(ax), min(bx)) + min(max(ax), max(bx)))
    cy = 0.5 * (max(min(ay), min(by)) + min(max(ay), max(by)))
    cz = 0.5 * (max(min(az), min(bz)) + min(max(az), max(bz)))
    return verts_a[0].__class__((cx, cy, cz))


def _points_centroid(pts):
    n = len(pts)
    return pts[0].__class__((
        sum(p.x for p in pts) / n,
        sum(p.y for p in pts) / n,
        sum(p.z for p in pts) / n,
    ))


def _round_vec(pt):
    return [round(float(pt.x), 6), round(float(pt.y), 6), round(float(pt.z), 6)]


def _tri_pair_matches_spec(spec, a, b, fa, fb, inter_pts, inv_worlds):
    face_indices = spec.get("face_indices")
    if face_indices is not None:
        for mesh_name, allowed in face_indices.items():
            idx = fa if mesh_name == a else fb
            if idx not in allowed:
                return False
    bounds = spec.get("bounds")
    if bounds is not None:
        if not inter_pts:
            return False  # Cannot prove exact intersection extent -> fail closed
        space = bounds["space"]
        inv = None
        if space != "world":
            inv = inv_worlds.get(space)
            if inv is None:
                return False  # Singular transform cannot localize -> fail closed
        bmin, bmax = bounds["min"], bounds["max"]
        for pt_w in inter_pts:
            pt = pt_w if inv is None else (inv @ pt_w)
            if not (bmin[0] <= pt.x <= bmax[0] and bmin[1] <= pt.y <= bmax[1] and bmin[2] <= pt.z <= bmax[2]):
                return False
    return True


def _surface(obj, graph):
    from mathutils.bvhtree import BVHTree

    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        if mesh is None or not mesh.polygons:
            raise ValueError(f"No evaluated faces for {obj.name}")
        mesh.calc_loop_triangles()
        if not mesh.loop_triangles:
            raise ValueError(f"No evaluated triangles for {obj.name}")
        world = evaluated.matrix_world.copy()
        inv_world = world.inverted() if abs(world.determinant()) > 1e-18 else None
        vertices = [world @ vertex.co for vertex in mesh.vertices]
        triangles = [tuple(lt.vertices) for lt in mesh.loop_triangles]
        tri_polys = [int(lt.polygon_index) for lt in mesh.loop_triangles]
        return BVHTree.FromPolygons(vertices, triangles), vertices, triangles, tri_polys, inv_world
    finally:
        evaluated.to_mesh_clear()


def sweep(names, pairs, *, start, end, substeps=1, expected_contacts=None):
    """In Blender, sample selected surfaces and the active camera over [start, end].

    Returns raw surface intersections (preserved even when matched by
    expected_contacts), aggregated consecutive collision intervals, approximate
    world-space overlap coordinates, and eye-to-surface distance. Every
    overlapping face pair is checked individually against pair, frame-window and
    verifiable region/face locators so same-frame penetrations at a different
    location stay flagged as unexpected. No claim about solid containment or
    unsampled time.
    """
    if any(type(v) is not int for v in (start, end, substeps)) or end < start or substeps < 1:
        raise ValueError("inclusive integer frames and positive substeps required")
    names, pairs = tuple(names), tuple(pairs)
    if not names or len(set(names)) != len(names) or not all(isinstance(n, str) and n for n in names):
        raise ValueError("supply distinct mesh names")
    if any(a == b or a not in names or b not in names for a, b in pairs):
        raise ValueError("each pair must name two different selected meshes")
    norm_expected = _normalize_expected_contacts(expected_contacts, names)
    compiled_expected = []
    for spec in norm_expected:
        comp = dict(spec)
        comp["_pair_set"] = frozenset(spec["pair"])
        if "face_indices" in spec:
            comp["_face_sets"] = {m: frozenset(idxs) for m, idxs in spec["face_indices"].items()}
        compiled_expected.append(comp)

    import bpy

    scene = bpy.context.scene
    objects = {name: scene.objects.get(name) for name in names}
    for name, obj in objects.items():
        if obj is None or obj.type != "MESH":
            raise ValueError(f"Missing scene mesh: {name}")
    original = scene.frame_current, scene.frame_subframe
    closest, indexed_hits, unexpected_indexed = None, [], []
    count = (end - start) * substeps + 1
    try:
        for i in range(count):
            offset, remainder = divmod(i, substeps)
            scene.frame_set(start + offset, subframe=remainder / substeps)
            graph = bpy.context.evaluated_depsgraph_get()
            if scene.camera is None:
                raise ValueError("active camera required")
            eye = scene.camera.evaluated_get(graph).matrix_world.translation.copy()
            frame = start + i / substeps
            surfaces = {n: _surface(obj, graph) for n, obj in objects.items()}
            inv_worlds = {n: surfaces[n][4] for n in names}
            for name, (tree, _, _, _, _) in surfaces.items():
                distance = tree.find_nearest(eye)[3]
                if distance is None or not math.isfinite(distance):
                    raise ValueError(f"No valid nearest surface on {name} at {frame}")
                if closest is None or distance < closest["distance_bu"]:
                    closest = dict(frame=frame, mesh=name, camera=scene.camera.name, distance_bu=distance)
            for a, b in pairs:
                tree_a, verts_a, tris_a, tri_polys_a, _ = surfaces[a]
                tree_b, verts_b, tris_b, tri_polys_b, _ = surfaces[b]
                overlap = tree_a.overlap(tree_b)
                if not overlap:
                    continue
                pair_set = frozenset((a, b))
                active_specs = [
                    spec for spec in compiled_expected
                    if spec["_pair_set"] == pair_set and spec["start"] <= frame <= spec["end"]
                ]
                by_poly_pair = {}
                for ta, tb in overlap:
                    poly_key = (tri_polys_a[ta], tri_polys_b[tb])
                    by_poly_pair.setdefault(poly_key, []).append((ta, tb))
                expected_count = 0
                unexpected_pts = []
                matched_spec_indices = set()
                first_pt_w = None
                for (fa, fb), tri_pairs in by_poly_pair.items():
                    poly_all_expected = True
                    poly_unexpected_pt = None
                    for ta, tb in tri_pairs:
                        tri_a = tuple(verts_a[v] for v in tris_a[ta])
                        tri_b = tuple(verts_b[v] for v in tris_b[tb])
                        inter_pts = _tri_tri_intersection_points(tri_a, tri_b)
                        diag_pt = (
                            _points_centroid(inter_pts)
                            if inter_pts
                            else _face_pair_aabb_midpoint(verts_a, tris_a[ta], verts_b, tris_b[tb])
                        )
                        if first_pt_w is None:
                            first_pt_w = diag_pt
                        tri_matched = False
                        for s_idx, spec in enumerate(active_specs):
                            check_spec = spec
                            if "_face_sets" in spec:
                                check_spec = dict(spec, face_indices=spec["_face_sets"])
                            if _tri_pair_matches_spec(check_spec, a, b, fa, fb, inter_pts, inv_worlds):
                                tri_matched = True
                                matched_spec_indices.add(s_idx)
                        if not tri_matched:
                            poly_all_expected = False
                            if poly_unexpected_pt is None:
                                poly_unexpected_pt = diag_pt
                    if poly_all_expected:
                        expected_count += 1
                    else:
                        unexpected_pts.append(poly_unexpected_pt)
                total_poly_pairs = len(by_poly_pair)
                unexpected_count = len(unexpected_pts)
                matched_summary = [
                    {k: v for k, v in active_specs[s_idx].items() if not k.startswith("_") and k != "pair"}
                    for s_idx in sorted(matched_spec_indices)
                ]
                hit = {
                    "frame": frame,
                    "pair": [a, b],
                    "face_pair_count": total_poly_pairs,
                    "expected_face_pair_count": expected_count,
                    "unexpected_face_pair_count": unexpected_count,
                    "approx_world_point": _round_vec(first_pt_w),
                    "expected": unexpected_count == 0,
                    "matched_expected_contacts": matched_summary,
                }
                if unexpected_pts:
                    hit["unexpected_approx_world_point"] = _round_vec(unexpected_pts[0])
                indexed_hits.append((i, hit))
                if unexpected_pts:
                    unexpected_indexed.append((i, {
                        "frame": frame,
                        "pair": [a, b],
                        "face_pair_count": unexpected_count,
                        "total_face_pair_count": total_poly_pairs,
                        "expected_face_pair_count": expected_count,
                        "approx_world_point": _round_vec(unexpected_pts[0]),
                        "expected": False,
                        "matched_expected_contacts": matched_summary,
                    }))
    finally:
        scene.frame_set(original[0], subframe=original[1])
    hits = [hit for _, hit in indexed_hits]
    return dict(
        start=start,
        end=end,
        substeps=substeps,
        samples=count,
        meshes=names,
        pairs=pairs,
        units="Blender units",
        unit_system=scene.unit_settings.system,
        scale_length=scene.unit_settings.scale_length,
        nearest_camera_surface=closest,
        expected_contacts=norm_expected,
        surface_overlaps=hits,
        collision_intervals=_aggregate_intervals(indexed_hits),
        unexpected_surface_overlaps=[hit for _, hit in unexpected_indexed],
        unexpected_collision_intervals=_aggregate_intervals(unexpected_indexed),
    )


def _mean_abs_diff(buf_a, buf_b):
    if len(buf_a) != len(buf_b) or not buf_a:
        raise ValueError("matching non-empty frame buffers required")
    return sum(abs(x - y) for x, y in zip(buf_a, buf_b)) / len(buf_a)


def check_loop_seam(
    video_path,
    *,
    reference_endpoint_frame=None,
    sample_width=144,
    neighbor_window=5,
    min_luma=10.0,
    min_step_mad=0.035,
    max_seam_ratio=1.1,
    max_endpoint_mad=None,
    ffmpeg="ffmpeg",
    ffprobe="ffprobe",
):
    """Decode an exported video to screen dark frames, frozen frames and loop closure.

    Opt-in technical check for commissioned loops; never replaces visual review.
    """
    vpath = Path(video_path)
    if not vpath.is_file():
        raise ValueError(f"Video file not found: {vpath}")
    ref_path = Path(reference_endpoint_frame) if reference_endpoint_frame is not None else None
    if max_endpoint_mad is not None and ref_path is None:
        raise ValueError("max_endpoint_mad requires reference_endpoint_frame")
    if ref_path is not None and not ref_path.is_file():
        raise ValueError(f"Reference endpoint frame not found: {ref_path}")
    if type(sample_width) is not int or sample_width < 16:
        raise ValueError("sample_width must be an integer >= 16")
    if type(neighbor_window) is not int or neighbor_window < 1:
        raise ValueError("neighbor_window must be a positive integer")
    if not (_is_finite_number(min_luma) and min_luma >= 0):
        raise ValueError("finite non-negative min_luma required")
    if not (_is_finite_number(min_step_mad) and min_step_mad >= 0):
        raise ValueError("finite non-negative min_step_mad required")
    if not (_is_finite_number(max_seam_ratio) and max_seam_ratio > 0):
        raise ValueError("finite positive max_seam_ratio required")
    if max_endpoint_mad is not None and (not _is_finite_number(max_endpoint_mad) or max_endpoint_mad < 0):
        raise ValueError("finite non-negative max_endpoint_mad required")

    probe_raw = subprocess.check_output(
        [
            ffprobe, "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=codec_name,width,height,pix_fmt,avg_frame_rate,nb_frames,duration",
            "-of", "json", str(vpath),
        ],
        text=True,
    )
    streams = json.loads(probe_raw).get("streams") or []
    if not streams:
        raise ValueError(f"No video stream found in {vpath}")
    stream = streams[0]
    width = int(stream["width"])
    height = int(stream["height"])
    sample_height = max(16, int(round(sample_width * height / width)))
    stride = sample_width * sample_height

    raw_gray = subprocess.check_output(
        [
            ffmpeg, "-v", "error", "-xerror", "-i", str(vpath),
            "-map", "0:v:0", "-an", "-vf", f"scale={sample_width}:{sample_height}:flags=area",
            "-pix_fmt", "gray", "-f", "rawvideo", "-",
        ]
    )
    if len(raw_gray) < 2 * stride or len(raw_gray) % stride != 0:
        raise ValueError("Decoded video must contain at least two full frames")
    n_frames = len(raw_gray) // stride
    view = memoryview(raw_gray)
    frames = [view[i * stride:(i + 1) * stride] for i in range(n_frames)]

    luma = [sum(frame) / stride for frame in frames]
    step_mads = [_mean_abs_diff(frames[i], frames[i - 1]) for i in range(1, n_frames)]
    seam_mad = _mean_abs_diff(frames[0], frames[-1])

    w = min(neighbor_window, len(step_mads))
    neighbor_indices = sorted(set(range(w)) | set(range(len(step_mads) - w, len(step_mads))))
    neighbors = [step_mads[i] for i in neighbor_indices]
    neighbor_max = max(neighbors)
    neighbor_median = statistics.median(neighbors)
    seam_ratio = (seam_mad / neighbor_max) if neighbor_max > 1e-12 else (0.0 if seam_mad <= 1e-12 else float("inf"))

    issues = []
    dark_frames = [i for i, val in enumerate(luma) if val < min_luma]
    if dark_frames:
        issues.append({
            "code": "dark_or_black_frames",
            "message": f"{len(dark_frames)} frame(s) have mean luma below {min_luma}.",
            "frames": dark_frames[:20],
        })
    frozen_transitions = [i for i, val in enumerate(step_mads, start=1) if val < min_step_mad]
    if frozen_transitions:
        issues.append({
            "code": "frozen_or_duplicate_frames",
            "message": f"{len(frozen_transitions)} adjacent transition(s) have MAD below {min_step_mad}.",
            "frames": frozen_transitions[:20],
        })
    if seam_mad < min_step_mad:
        issues.append({
            "code": "duplicated_loop_seam_frame",
            "message": (
                f"Wrapped seam MAD ({seam_mad:.4f}) is below {min_step_mad}; "
                "verify the export renders 0..N-1 without duplicating frame 0 at the end."
            ),
        })
    if seam_mad > neighbor_max * max_seam_ratio:
        issues.append({
            "code": "loop_seam_discontinuity",
            "message": (
                f"Wrapped seam MAD ({seam_mad:.4f}) exceeds {max_seam_ratio}x the "
                f"max nearby step MAD ({neighbor_max:.4f})."
            ),
        })

    endpoint_rgb_mad = None
    if ref_path is not None:
        ref_probe = json.loads(
            subprocess.check_output(
                [
                    ffprobe, "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=width,height", "-of", "json", str(ref_path),
                ],
                text=True,
            )
        ).get("streams") or []
        if not ref_probe:
            raise ValueError(f"No image/video stream found in reference_endpoint_frame: {ref_path}")
        ref_w = int(ref_probe[0]["width"])
        ref_h = int(ref_probe[0]["height"])
        if (ref_w, ref_h) != (width, height):
            raise ValueError(
                f"reference_endpoint_frame dimensions ({ref_w}x{ref_h}) do not match video ({width}x{height})"
            )
        frame0_rgb = subprocess.check_output(
            [ffmpeg, "-v", "error", "-xerror", "-i", str(vpath), "-map", "0:v:0", "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
        )
        ref_rgb = subprocess.check_output(
            [ffmpeg, "-v", "error", "-xerror", "-i", str(ref_path), "-map", "0:v:0", "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
        )
        expected_bytes = width * height * 3
        if len(frame0_rgb) != expected_bytes or len(ref_rgb) != expected_bytes:
            raise ValueError("Decoded RGB24 endpoint frame size does not match probed dimensions")
        endpoint_rgb_mad = _mean_abs_diff(frame0_rgb, ref_rgb)
        if max_endpoint_mad is not None and endpoint_rgb_mad > max_endpoint_mad:
            issues.append({
                "code": "virtual_endpoint_mismatch",
                "message": f"Frame 0 vs virtual endpoint RGB MAD ({endpoint_rgb_mad:.5f}/255) exceeds {max_endpoint_mad}.",
            })

    return {
        "review_status": REVIEW_STATUS,
        "passed": len(issues) == 0,
        "issues": issues,
        "video_path": str(vpath),
        "width": width,
        "height": height,
        "decoded_frames": n_frames,
        "sample_size": [sample_width, sample_height],
        "min_luma": round(min(luma), 4),
        "max_luma": round(max(luma), 4),
        "min_step_mad": round(min(step_mads), 4),
        "max_step_mad": round(max(step_mads), 4),
        "seam_mad": round(seam_mad, 4),
        "seam_neighbor_median_mad": round(neighbor_median, 4),
        "seam_neighbor_max_mad": round(neighbor_max, 4),
        "seam_to_neighbor_max_ratio": round(seam_ratio, 4) if math.isfinite(seam_ratio) else None,
        "dark_frames": dark_frames[:20],
        "frozen_transitions": frozen_transitions[:20],
        "endpoint_rgb_mad_255": round(endpoint_rgb_mad, 5) if endpoint_rgb_mad is not None else None,
    }


def check_audio_events(
    media_path,
    events,
    *,
    sample_rate=48000,
    window_s=0.045,
    pre_window_s=0.02,
    min_event_peak=0.05,
    min_onset_ratio=1.5,
    max_clip_peak=0.99,
    ffmpeg="ffmpeg",
    ffprobe="ffprobe",
):
    """Decode native-channel PCM via FFmpeg and verify event levels, onset contrast and headroom.

    Preserves per-channel peaks (no mono downmix cancellation or attenuation) and
    checks both absolute window level and onset contrast against the pre-event
    baseline so steady tones cannot masquerade as discrete mechanical transients.
    Opt-in technical check only; never replaces listening.
    """
    mpath = Path(media_path)
    if not mpath.is_file():
        raise ValueError(f"Media file not found: {mpath}")
    if type(sample_rate) is not int or sample_rate <= 0:
        raise ValueError("positive integer sample_rate required")
    if not (_is_finite_number(window_s) and window_s > 0):
        raise ValueError("finite positive window_s required")
    if not (_is_finite_number(pre_window_s) and pre_window_s > 0):
        raise ValueError("finite positive pre_window_s required")
    if not (_is_finite_number(min_event_peak) and min_event_peak >= 0):
        raise ValueError("finite non-negative min_event_peak required")
    if min_onset_ratio is not None and (not _is_finite_number(min_onset_ratio) or min_onset_ratio <= 0):
        raise ValueError("min_onset_ratio must be None or a finite positive number")
    if not (_is_finite_number(max_clip_peak) and 0 < max_clip_peak <= 1.0):
        raise ValueError("max_clip_peak must be in (0, 1.0]")
    if not isinstance(events, (list, tuple)) or not events:
        raise ValueError("non-empty events sequence required")

    norm_events = []
    for idx, ev in enumerate(events):
        if _is_finite_number(ev) and ev >= 0:
            norm_events.append({
                "id": f"event_{idx}",
                "time_s": float(ev),
                "window_s": float(window_s),
                "pre_window_s": float(pre_window_s),
                "min_peak": float(min_event_peak),
                "min_onset_ratio": float(min_onset_ratio) if min_onset_ratio is not None else None,
            })
        elif isinstance(ev, dict):
            ev_time = ev.get("time_s")
            ev_win = ev.get("window_s", window_s)
            ev_pre = ev.get("pre_window_s", pre_window_s)
            ev_min = ev.get("min_peak", min_event_peak)
            ev_ratio = ev.get("min_onset_ratio", min_onset_ratio)
            ev_id = ev.get("id", f"event_{idx}")
            if not (_is_finite_number(ev_time) and ev_time >= 0):
                raise ValueError("each event requires finite non-negative time_s")
            if not (_is_finite_number(ev_win) and ev_win > 0):
                raise ValueError("event window_s must be finite and positive")
            if not (_is_finite_number(ev_pre) and ev_pre > 0):
                raise ValueError("event pre_window_s must be finite and positive")
            if not (_is_finite_number(ev_min) and ev_min >= 0):
                raise ValueError("event min_peak must be finite and non-negative")
            if ev_ratio is not None and (not _is_finite_number(ev_ratio) or ev_ratio <= 0):
                raise ValueError("event min_onset_ratio must be None or finite positive")
            if not isinstance(ev_id, str) or not ev_id.strip():
                raise ValueError("event id must be a non-empty string")
            norm_events.append({
                "id": ev_id.strip(),
                "time_s": float(ev_time),
                "window_s": float(ev_win),
                "pre_window_s": float(ev_pre),
                "min_peak": float(ev_min),
                "min_onset_ratio": float(ev_ratio) if ev_ratio is not None else None,
            })
        else:
            raise ValueError("each event must be a non-negative timestamp or event dict")

    probe_streams = json.loads(
        subprocess.check_output(
            [
                ffprobe, "-v", "error", "-select_streams", "a:0",
                "-show_entries", "stream=channels,sample_rate", "-of", "json", str(mpath),
            ],
            text=True,
        )
    ).get("streams") or []
    if not probe_streams:
        raise ValueError(f"No audio stream found in {mpath}")
    channels = int(probe_streams[0].get("channels") or 0)
    if channels < 1:
        raise ValueError(f"Invalid audio channel count ({channels}) in {mpath}")

    raw_pcm = subprocess.check_output(
        [
            ffmpeg, "-v", "error", "-xerror", "-i", str(mpath),
            "-map", "0:a:0", "-vn", "-ar", str(sample_rate), "-f", "f32le", "-",
        ]
    )
    if not raw_pcm or len(raw_pcm) % (4 * channels) != 0:
        raise ValueError(f"Could not decode {channels}-channel float32 PCM audio from {mpath}")
    pcm = array.array("f")
    pcm.frombytes(raw_pcm)
    if sys.byteorder != "little":
        pcm.byteswap()
    if not pcm or not all(math.isfinite(x) for x in pcm):
        raise ValueError("Decoded PCM contains empty or non-finite samples")

    frame_count = len(pcm) // channels
    channel_peaks = [max((abs(x) for x in pcm[c::channels]), default=0.0) for c in range(channels)]
    overall_peak = max(channel_peaks)
    peak_dbfs = round(20.0 * math.log10(overall_peak), 3) if overall_peak > 0 else None

    issues = []
    if overall_peak > max_clip_peak:
        issues.append({
            "code": "audio_peak_exceeds_ceiling",
            "message": f"Decoded per-channel peak {overall_peak:.4f} ({peak_dbfs} dBFS) exceeds ceiling {max_clip_peak}.",
        })

    event_rows = []
    missed_level = []
    no_onset = []
    for ev in norm_events:
        start_idx = round(ev["time_s"] * sample_rate)
        end_idx = max(start_idx + 1, round((ev["time_s"] + ev["window_s"]) * sample_rate))
        out_of_range = start_idx >= frame_count
        if out_of_range:
            ev_peak = 0.0
            pre_peak = None
            onset_ratio = None
            level_passed = False
            onset_passed = False
        else:
            seg = pcm[start_idx * channels:min(frame_count, end_idx) * channels]
            ev_peak = max((abs(x) for x in seg), default=0.0)
            level_passed = ev_peak >= ev["min_peak"]

            pre_start = max(0, round((ev["time_s"] - ev["pre_window_s"]) * sample_rate))
            pre_end = min(frame_count, start_idx)
            if pre_end > pre_start:
                pre_seg = pcm[pre_start * channels:pre_end * channels]
                pre_peak = max((abs(x) for x in pre_seg), default=0.0)
                if pre_peak > 1e-12:
                    onset_ratio = ev_peak / pre_peak
                else:
                    onset_ratio = float("inf") if ev_peak > 1e-12 else 0.0
                if ev["min_onset_ratio"] is None:
                    onset_passed = True
                else:
                    onset_passed = (ev_peak > 0.0) and (ev_peak >= pre_peak * ev["min_onset_ratio"])
            else:
                pre_peak = None
                onset_ratio = None
                onset_passed = True if ev["min_onset_ratio"] is None else None

        ev_passed = (not out_of_range) and level_passed and (onset_passed is not False)
        if out_of_range or not level_passed:
            missed_level.append(ev["id"])
        elif onset_passed is False:
            no_onset.append(ev["id"])

        event_rows.append({
            "id": ev["id"],
            "time_s": ev["time_s"],
            "window_s": ev["window_s"],
            "pre_window_s": ev["pre_window_s"],
            "peak": round(float(ev_peak), 6),
            "pre_peak": round(float(pre_peak), 6) if pre_peak is not None else None,
            "onset_ratio": round(float(onset_ratio), 4) if (onset_ratio is not None and math.isfinite(onset_ratio)) else None,
            "min_peak": ev["min_peak"],
            "min_onset_ratio": ev["min_onset_ratio"],
            "out_of_range": out_of_range,
            "level_passed": level_passed,
            "onset_passed": onset_passed,
            "passed": ev_passed,
        })

    if missed_level:
        issues.append({
            "code": "missed_audio_events",
            "message": f"{len(missed_level)} scheduled audio event(s) fell below level threshold or past audio end.",
            "events": missed_level[:20],
        })
    if no_onset:
        issues.append({
            "code": "no_onset_transient",
            "message": f"{len(no_onset)} event window(s) met peak level without a transient rise over the pre-onset baseline.",
            "events": no_onset[:20],
        })

    return {
        "review_status": REVIEW_STATUS,
        "passed": len(issues) == 0,
        "issues": issues,
        "media_path": str(mpath),
        "channels": channels,
        "sample_rate": sample_rate,
        "sample_count": frame_count,
        "duration_s": round(frame_count / sample_rate, 4),
        "channel_peaks": [round(float(p), 6) for p in channel_peaks],
        "overall_peak": round(float(overall_peak), 6),
        "peak_dbfs": peak_dbfs,
        "first_frame_samples": [round(float(x), 6) for x in pcm[:channels]],
        "last_frame_samples": [round(float(x), 6) for x in pcm[-channels:]],
        "event_count": len(event_rows),
        "missed_event_count": len(missed_level),
        "no_onset_event_count": len(no_onset),
        "min_event_peak": round(min(r["peak"] for r in event_rows), 6),
        "events": event_rows,
    }


_GLTF_COMP = {
    5120: ("b", 1),
    5121: ("B", 1),
    5122: ("h", 2),
    5123: ("H", 2),
    5125: ("I", 4),
    5126: ("f", 4),
}
_GLTF_ELEM = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT2": 4,
    "MAT3": 9,
    "MAT4": 16,
}
_GLTF_ANIM_PATHS = {
    "translation": ({"VEC3"}, {5126}),
    "scale": ({"VEC3"}, {5126}),
    "rotation": ({"VEC4"}, {5120, 5121, 5122, 5123, 5126}),
    "weights": ({"SCALAR"}, {5120, 5121, 5122, 5123, 5126}),
}
_GLTF_INTERP = {"LINEAR", "STEP", "CUBICSPLINE"}


_GLTF_NORM_DIV = {
    5120: 127.0,
    5121: 255.0,
    5122: 32767.0,
    5123: 65535.0,
}


def _normalize_gltf_rows(rows, comp):
    if comp == 5126 or comp not in _GLTF_NORM_DIV:
        return rows
    div = _GLTF_NORM_DIV[comp]
    signed = comp in (5120, 5122)
    if signed:
        return [tuple(max(v / div, -1.0) for v in row) for row in rows]
    return [tuple(v / div for v in row) for row in rows]


_GLTF_SUPPORTED_REQUIRED_EXTS = {"KHR_animation_pointer"}
_GLTF_CAMERA_SCALARS = {"yfov", "znear", "zfar", "aspectRatio", "xmag", "ymag"}
_GLTF_PBR_PROPS = {
    "baseColorFactor": ({"VEC4"}, {5126}),
    "metallicFactor": ({"SCALAR"}, {5126}),
    "roughnessFactor": ({"SCALAR"}, {5126}),
}
_GLTF_MAT_PROPS = {
    "emissiveFactor": ({"VEC3"}, {5126}),
    "alphaCutoff": ({"SCALAR"}, {5126}),
}


def _gltf_attr_spec(attr_name):
    if attr_name in ("POSITION", "NORMAL"):
        return {"VEC3"}, {5126}
    if attr_name == "TANGENT":
        return {"VEC4"}, {5126}
    if attr_name.startswith("TEXCOORD_"):
        return {"VEC2"}, {5121, 5123, 5126}
    if attr_name.startswith("COLOR_"):
        return {"VEC3", "VEC4"}, {5121, 5123, 5126}
    if attr_name.startswith("JOINTS_"):
        return {"VEC4"}, {5121, 5123}
    if attr_name.startswith("WEIGHTS_"):
        return {"VEC4"}, {5121, 5123, 5126}
    return None, None


def _resolve_gltf_pointer(doc, pointer):
    """Resolve an RFC 6901 JSON Pointer inside a glTF document; fail closed on missing targets."""
    if not isinstance(pointer, str) or not pointer.startswith("/") or len(pointer) < 2:
        return None, f"Invalid JSON pointer syntax: {pointer!r}"
    raw_tokens = pointer[1:].split("/")
    tokens = [tok.replace("~1", "/").replace("~0", "~") for tok in raw_tokens]
    cur = doc
    for tok in tokens[:-1]:
        if isinstance(cur, list):
            if not (tok == "0" or (tok.isdigit() and not tok.startswith("0"))):
                return None, f"Invalid list index '{tok}' in pointer '{pointer}'."
            idx = int(tok)
            if idx < 0 or idx >= len(cur):
                return None, f"List index {idx} out of range in pointer '{pointer}'."
            cur = cur[idx]
        elif isinstance(cur, dict):
            if tok not in cur:
                return None, f"Missing object key '{tok}' in pointer '{pointer}'."
            cur = cur[tok]
        else:
            return None, f"Non-container reached while traversing pointer '{pointer}'."
    if not isinstance(cur, dict):
        return None, f"Pointer parent is not an object in '{pointer}'."
    leaf = tokens[-1]
    if len(tokens) == 3 and tokens[0] == "nodes" and leaf in _GLTF_ANIM_PATHS:
        kinds, comps = _GLTF_ANIM_PATHS[leaf]
        return {"path": leaf, "node": int(tokens[1]), "allowed_kinds": kinds, "allowed_comps": comps}, None
    if leaf in cur:
        val = cur[leaf]
        if _is_finite_number(val):
            return {"path": "pointer", "node": None, "allowed_kinds": {"SCALAR"}, "allowed_comps": {5126}}, None
        if isinstance(val, list) and len(val) in (2, 3, 4) and all(_is_finite_number(v) for v in val):
            kind = {2: "VEC2", 3: "VEC3", 4: "VEC4"}[len(val)]
            return {"path": "pointer", "node": None, "allowed_kinds": {kind}, "allowed_comps": {5126}}, None
        return {"path": "pointer", "node": None, "allowed_kinds": None, "allowed_comps": None}, None
    if len(tokens) == 4 and tokens[0] == "cameras" and tokens[2] in ("perspective", "orthographic") and leaf in _GLTF_CAMERA_SCALARS:
        return {"path": "pointer", "node": None, "allowed_kinds": {"SCALAR"}, "allowed_comps": {5126}}, None
    if len(tokens) == 4 and tokens[0] == "materials" and tokens[2] == "pbrMetallicRoughness" and leaf in _GLTF_PBR_PROPS:
        kinds, comps = _GLTF_PBR_PROPS[leaf]
        return {"path": "pointer", "node": None, "allowed_kinds": kinds, "allowed_comps": comps}, None
    if len(tokens) == 3 and tokens[0] == "materials" and leaf in _GLTF_MAT_PROPS:
        kinds, comps = _GLTF_MAT_PROPS[leaf]
        return {"path": "pointer", "node": None, "allowed_kinds": kinds, "allowed_comps": comps}, None
    return None, f"Pointer target '{pointer}' does not exist in glTF document."


def _read_gltf_accessor(doc, binary, index):
    accessors = doc.get("accessors")
    buffer_views = doc.get("bufferViews")
    buffers = doc.get("buffers")
    if not isinstance(accessors, list) or type(index) is not int or index < 0 or index >= len(accessors):
        raise ValueError(f"accessor index out of range: {index}")
    acc = accessors[index]
    if not isinstance(acc, dict):
        raise ValueError(f"accessor {index} must be an object")
    if "sparse" in acc:
        raise LookupError(f"accessor {index} uses unsupported sparse storage and cannot be verified")
    comp = acc.get("componentType")
    kind = acc.get("type")
    count = acc.get("count")
    if comp not in _GLTF_COMP or kind not in _GLTF_ELEM or type(count) is not int or count <= 0:
        raise ValueError(f"invalid accessor metadata or non-positive count at index {index}")
    fmt_char, comp_bytes = _GLTF_COMP[comp]
    elem_comps = _GLTF_ELEM[kind]
    elem_bytes = elem_comps * comp_bytes
    if "bufferView" not in acc:
        raise LookupError(f"accessor {index} has no bufferView and cannot be verified")
    if not isinstance(buffer_views, list):
        raise ValueError(f"bufferViews missing for accessor {index}")
    bv_idx = acc["bufferView"]
    if type(bv_idx) is not int or bv_idx < 0 or bv_idx >= len(buffer_views):
        raise ValueError(f"bufferView index out of range for accessor {index}")
    bv = buffer_views[bv_idx]
    if not isinstance(bv, dict):
        raise ValueError(f"bufferView {bv_idx} must be an object")
    buf_idx = bv.get("buffer")
    if not isinstance(buffers, list) or type(buf_idx) is not int or buf_idx != 0 or buf_idx >= len(buffers):
        raise ValueError(f"bufferView {bv_idx} references invalid GLB buffer index: {buf_idx}")
    bv_offset = bv.get("byteOffset", 0)
    bv_len = bv.get("byteLength")
    acc_offset = acc.get("byteOffset", 0)
    stride = bv.get("byteStride") if bv.get("byteStride") is not None else elem_bytes
    if (any(type(v) is not int or v < 0 for v in (bv_offset, bv_len, acc_offset, stride))
            or stride < elem_bytes or bv_offset + bv_len > len(binary)):
        raise ValueError(f"bufferView bounds invalid for accessor {index}")
    if acc_offset + stride * (count - 1) + elem_bytes > bv_len:
        raise ValueError(f"accessor {index} exceeds bufferView byteLength")
    unpack_fmt = f"<{elem_comps}{fmt_char}"
    start = bv_offset + acc_offset
    rows = [struct.unpack_from(unpack_fmt, binary, start + i * stride) for i in range(count)]
    return rows, comp, kind


def check_glb_export(
    glb_path,
    *,
    expected_loop_nodes=None,
    normal_tol=1e-3,
    quat_tol=1e-3,
    loop_tol=1e-5,
):
    """Validate a glTF 2.0 binary (.glb) deliverable for structure, references, finite data and tracks.

    Fails closed on unsupported required extensions, sparse/unbacked accessors,
    out-of-range references, invalid node transforms and non-existent pointer targets.
    Use only when a GLB deliverable or interchange file is commissioned or inspected.
    """
    path = Path(glb_path)
    if not path.is_file():
        raise ValueError(f"GLB file not found: {path}")
    if not (_is_finite_number(normal_tol) and normal_tol > 0):
        raise ValueError("finite positive normal_tol required")
    if not (_is_finite_number(quat_tol) and quat_tol > 0):
        raise ValueError("finite positive quat_tol required")
    if not (_is_finite_number(loop_tol) and loop_tol >= 0):
        raise ValueError("finite non-negative loop_tol required")
    if expected_loop_nodes is not None:
        if not isinstance(expected_loop_nodes, (list, tuple)):
            raise ValueError("expected_loop_nodes must be a sequence of node indices or names")
        for item in expected_loop_nodes:
            if not ((type(item) is int and item >= 0) or (isinstance(item, str) and item.strip())):
                raise ValueError("each expected_loop_nodes entry must be a non-negative int or non-empty str")

    data = path.read_bytes()
    issues = []
    if len(data) < 20:
        issues.append({"code": "invalid_glb_header", "message": "File is shorter than 20-byte GLB header."})
        return {"review_status": REVIEW_STATUS, "passed": False, "issues": issues, "glb_path": str(path)}

    magic, version, total_len, json_len, json_tag = struct.unpack_from("<4sIII4s", data, 0)
    if magic != b"glTF" or version != 2 or total_len != len(data) or json_tag != b"JSON" or 20 + json_len > len(data):
        issues.append({"code": "invalid_glb_header", "message": "Invalid GLB 2.0 header, length, or JSON chunk."})
        return {"review_status": REVIEW_STATUS, "passed": False, "issues": issues, "glb_path": str(path)}

    def _reject_json_const(tok):
        raise ValueError(f"Non-standard JSON constant not allowed in glTF: {tok}")

    try:
        doc = json.loads(data[20:20 + json_len].decode("utf-8"), parse_constant=_reject_json_const)
    except Exception as exc:
        issues.append({"code": "invalid_glb_json", "message": f"Malformed GLB JSON chunk: {exc}"})
        return {"review_status": REVIEW_STATUS, "passed": False, "issues": issues, "glb_path": str(path)}

    if not isinstance(doc, dict):
        issues.append({"code": "invalid_glb_json", "message": "GLB JSON root must be an object."})
        return {"review_status": REVIEW_STATUS, "passed": False, "issues": issues, "glb_path": str(path)}

    asset = doc.get("asset")
    if not isinstance(asset, dict) or not isinstance(asset.get("version"), str) or not asset["version"].startswith("2."):
        issues.append({"code": "invalid_gltf_asset_version", "message": "glTF JSON requires asset.version starting with '2.'."})

    ext_req = doc.get("extensionsRequired")
    if ext_req is not None:
        if not isinstance(ext_req, list) or not all(isinstance(e, str) for e in ext_req):
            issues.append({"code": "invalid_extensions_required", "message": "extensionsRequired must be a list of strings."})
        else:
            unsupported_exts = [e for e in ext_req if e not in _GLTF_SUPPORTED_REQUIRED_EXTS]
            if unsupported_exts:
                issues.append({
                    "code": "unsupported_required_extension",
                    "extensions": unsupported_exts,
                    "message": f"Required glTF extension(s) are not verified by this validator: {unsupported_exts}.",
                })

    binary = memoryview(b"")
    bin_offset = 20 + json_len
    if bin_offset < len(data):
        if bin_offset + 8 > len(data):
            issues.append({"code": "invalid_glb_bin_chunk", "message": "Truncated GLB BIN chunk header."})
            return {"review_status": REVIEW_STATUS, "passed": False, "issues": issues, "glb_path": str(path)}
        bin_len, bin_tag = struct.unpack_from("<I4s", data, bin_offset)
        if bin_tag != b"BIN\x00" or bin_offset + 8 + bin_len > len(data):
            issues.append({"code": "invalid_glb_bin_chunk", "message": "Invalid GLB BIN chunk tag or length."})
            return {"review_status": REVIEW_STATUS, "passed": False, "issues": issues, "glb_path": str(path)}
        binary = memoryview(data)[bin_offset + 8:bin_offset + 8 + bin_len]

    buffers = doc.get("buffers") or []
    if not isinstance(buffers, list):
        issues.append({"code": "invalid_buffers", "message": "glTF buffers must be a list."})
        buffers = []
    elif buffers:
        if not isinstance(buffers[0], dict):
            issues.append({"code": "invalid_buffers", "message": "buffers[0] must be an object."})
        else:
            declared = buffers[0].get("byteLength")
            if type(declared) is not int or declared < 0 or declared > len(binary) or (len(binary) - declared) > 3:
                issues.append({
                    "code": "buffer_length_mismatch",
                    "message": f"Declared buffer byteLength ({declared}) does not match BIN chunk ({len(binary)}).",
                })

    buffer_views = doc.get("bufferViews") or []
    if not isinstance(buffer_views, list):
        issues.append({"code": "invalid_buffer_views", "message": "glTF bufferViews must be a list."})
        buffer_views = []
    else:
        for bv_idx, bv in enumerate(buffer_views):
            if not isinstance(bv, dict):
                issues.append({"code": "invalid_buffer_view", "bufferView": bv_idx, "message": f"bufferView {bv_idx} must be an object."})
                continue
            buf_idx = bv.get("buffer")
            if type(buf_idx) is not int or buf_idx != 0 or buf_idx >= len(buffers):
                issues.append({
                    "code": "invalid_buffer_reference",
                    "bufferView": bv_idx,
                    "buffer": buf_idx,
                    "message": f"bufferView {bv_idx} references invalid GLB buffer index {buf_idx}.",
                })
                continue
            bv_off = bv.get("byteOffset", 0)
            bv_len = bv.get("byteLength")
            if type(bv_off) is not int or type(bv_len) is not int or bv_off < 0 or bv_len < 0 or bv_off + bv_len > len(binary):
                issues.append({
                    "code": "invalid_buffer_view",
                    "bufferView": bv_idx,
                    "message": f"bufferView {bv_idx} byteOffset/byteLength exceeds BIN chunk.",
                })

    accessors = doc.get("accessors") or []
    if not isinstance(accessors, list):
        issues.append({"code": "invalid_accessors", "message": "glTF accessors must be a list."})
        accessors = []
    cache = {}
    bad_accessors = set()

    def get_accessor(idx):
        if idx not in cache:
            cache[idx] = _read_gltf_accessor(doc, binary, idx)
        return cache[idx]

    for idx in range(len(accessors)):
        try:
            rows, comp, _ = get_accessor(idx)
        except LookupError as exc:
            bad_accessors.add(idx)
            code = "unsupported_sparse_accessor" if "sparse" in str(exc) else "unbacked_accessor_without_buffer_view"
            issues.append({"code": code, "accessor": idx, "message": str(exc)})
            continue
        except ValueError as exc:
            bad_accessors.add(idx)
            issues.append({"code": "invalid_accessor", "accessor": idx, "message": str(exc)})
            continue
        if comp == 5126:
            if any(not all(math.isfinite(v) for v in row) for row in rows):
                issues.append({"code": "non_finite_accessor_values", "accessor": idx,
                               "message": f"Accessor {idx} contains NaN or Inf values."})

    def resolve_accessor(idx, ref_code, ctx, *, allowed_kinds=None, allowed_comps=None):
        if type(idx) is not int or idx < 0 or idx >= len(accessors):
            issues.append({"code": ref_code, **ctx, "accessor": idx,
                           "message": f"Out-of-range or invalid accessor reference: {idx}."})
            return None
        if idx in bad_accessors:
            return None
        try:
            rows, comp, kind = get_accessor(idx)
        except (LookupError, ValueError) as exc:
            bad_accessors.add(idx)
            issues.append({"code": ref_code, **ctx, "accessor": idx, "message": str(exc)})
            return None
        if allowed_kinds is not None and kind not in allowed_kinds:
            issues.append({"code": "invalid_accessor_type", **ctx, "accessor": idx,
                           "message": f"Accessor {idx} type '{kind}' not in {sorted(allowed_kinds)}."})
            return None
        if allowed_comps is not None and comp not in allowed_comps:
            issues.append({"code": "invalid_accessor_type", **ctx, "accessor": idx,
                           "message": f"Accessor {idx} componentType {comp} not in {sorted(allowed_comps)}."})
            return None
        return rows, comp, kind

    materials = doc.get("materials") or []
    cameras = doc.get("cameras") or []
    if not isinstance(cameras, list):
        issues.append({"code": "invalid_cameras", "message": "glTF cameras must be a list."})
        cameras = []
    else:
        for cam_idx, cam in enumerate(cameras):
            if not isinstance(cam, dict):
                issues.append({"code": "invalid_camera", "camera": cam_idx, "message": f"Camera {cam_idx} must be an object."})
                continue
            ctype = cam.get("type")
            if ctype == "perspective" and isinstance(cam.get("perspective"), dict):
                p = cam["perspective"]
                for k in ("yfov", "znear", "zfar", "aspectRatio"):
                    if k in p and (not _is_finite_number(p[k]) or p[k] <= 0):
                        issues.append({"code": "invalid_camera", "camera": cam_idx, "field": k,
                                       "message": f"Camera {cam_idx} perspective.{k} must be finite and > 0."})
            elif ctype == "orthographic" and isinstance(cam.get("orthographic"), dict):
                o = cam["orthographic"]
                for k in ("xmag", "ymag", "znear", "zfar"):
                    if k in o and not _is_finite_number(o[k]):
                        issues.append({"code": "invalid_camera", "camera": cam_idx, "field": k,
                                       "message": f"Camera {cam_idx} orthographic.{k} must be finite."})

    meshes = doc.get("meshes") or []
    if not isinstance(meshes, list):
        issues.append({"code": "invalid_meshes", "message": "glTF meshes must be a list."})
        meshes = []
    total_triangles = 0
    for m_idx, mesh in enumerate(meshes):
        if not isinstance(mesh, dict):
            issues.append({"code": "invalid_mesh", "mesh": m_idx, "message": f"Mesh {m_idx} must be an object."})
            continue
        for p_idx, prim in enumerate(mesh.get("primitives") or []):
            ctx = {"mesh": m_idx, "primitive": p_idx}
            if not isinstance(prim, dict):
                issues.append({"code": "invalid_primitive", **ctx, "message": "Primitive must be an object."})
                continue
            if "material" in prim:
                mat_idx = prim["material"]
                if type(mat_idx) is not int or mat_idx < 0 or mat_idx >= len(materials):
                    issues.append({"code": "invalid_material_reference", **ctx, "material": mat_idx,
                                   "message": f"Invalid material reference {mat_idx}."})
            attrs = prim.get("attributes")
            if not isinstance(attrs, dict) or "POSITION" not in attrs:
                issues.append({"code": "missing_position_attribute", **ctx,
                               "message": f"Mesh {m_idx} primitive {p_idx} lacks POSITION attribute."})
                continue
            pos_res = resolve_accessor(attrs["POSITION"], "invalid_position_accessor", ctx,
                                       allowed_kinds={"VEC3"}, allowed_comps={5126})
            pos_count = len(pos_res[0]) if pos_res is not None else None
            mode = prim.get("mode", 4)
            if "indices" in prim:
                idx_res = resolve_accessor(prim["indices"], "invalid_indices_accessor", ctx,
                                           allowed_kinds={"SCALAR"}, allowed_comps={5121, 5123, 5125})
                if idx_res is not None:
                    idx_rows = idx_res[0]
                    if pos_count is not None and any(row[0] < 0 or row[0] >= pos_count for row in idx_rows):
                        issues.append({
                            "code": "vertex_index_out_of_range",
                            **ctx,
                            "message": f"Mesh {m_idx} primitive {p_idx} has vertex index >= {pos_count}.",
                        })
                    if mode == 4:
                        total_triangles += len(idx_rows) // 3
            elif mode == 4 and pos_count is not None:
                total_triangles += pos_count // 3

            for attr_name, acc_ref in attrs.items():
                if attr_name == "POSITION":
                    continue
                akinds, acomps = _gltf_attr_spec(attr_name)
                ref_code = "invalid_normal_accessor" if attr_name == "NORMAL" else "invalid_attribute_accessor"
                a_res = resolve_accessor(acc_ref, ref_code, {**ctx, "attribute": attr_name},
                                         allowed_kinds=akinds, allowed_comps=acomps)
                if a_res is None:
                    continue
                a_rows = a_res[0]
                if pos_count is not None and len(a_rows) != pos_count:
                    count_code = "normal_count_mismatch" if attr_name == "NORMAL" else "attribute_count_mismatch"
                    issues.append({
                        "code": count_code,
                        **ctx,
                        "attribute": attr_name,
                        "message": f"Mesh {m_idx} primitive {p_idx} {attr_name} count ({len(a_rows)}) != POSITION ({pos_count}).",
                    })
                elif attr_name == "NORMAL":
                    if any(not all(math.isfinite(v) for v in row) or abs(math.hypot(*row) - 1.0) > normal_tol for row in a_rows):
                        issues.append({
                            "code": "non_unit_normals",
                            **ctx,
                            "message": f"Mesh {m_idx} primitive {p_idx} has normals outside unit tolerance {normal_tol}.",
                        })

            for t_idx, target_attrs in enumerate(prim.get("targets") or []):
                if not isinstance(target_attrs, dict):
                    issues.append({"code": "invalid_morph_target", **ctx, "target": t_idx,
                                   "message": "Morph target must be an object."})
                    continue
                for attr_name, t_acc_ref in target_attrs.items():
                    akinds, acomps = ({"VEC3"}, {5126}) if attr_name in ("POSITION", "NORMAL", "TANGENT") else _gltf_attr_spec(attr_name)
                    t_res = resolve_accessor(
                        t_acc_ref, "invalid_morph_target_accessor",
                        {**ctx, "target": t_idx, "attribute": attr_name},
                        allowed_kinds=akinds, allowed_comps=acomps,
                    )
                    if t_res is not None and pos_count is not None and len(t_res[0]) != pos_count:
                        issues.append({
                            "code": "morph_target_count_mismatch",
                            **ctx,
                            "target": t_idx,
                            "attribute": attr_name,
                            "message": f"Morph target {t_idx} {attr_name} count ({len(t_res[0])}) != POSITION ({pos_count}).",
                        })

    skins = doc.get("skins") or []
    if not isinstance(skins, list):
        issues.append({"code": "invalid_skins", "message": "glTF skins must be a list."})
        skins = []

    nodes = doc.get("nodes") or []
    if not isinstance(nodes, list):
        issues.append({"code": "invalid_nodes", "message": "glTF nodes must be a list."})
        nodes = []
    else:
        for n_idx, node in enumerate(nodes):
            if not isinstance(node, dict):
                issues.append({"code": "invalid_node", "node": n_idx, "message": f"Node {n_idx} must be an object."})
                continue
            if "mesh" in node:
                m_ref = node["mesh"]
                if type(m_ref) is not int or m_ref < 0 or m_ref >= len(meshes):
                    issues.append({"code": "invalid_mesh_reference", "node": n_idx, "mesh": m_ref,
                                   "message": f"Node {n_idx} references invalid mesh {m_ref}."})
            if "camera" in node:
                c_ref = node["camera"]
                if type(c_ref) is not int or c_ref < 0 or c_ref >= len(cameras):
                    issues.append({"code": "invalid_camera_reference", "node": n_idx, "camera": c_ref,
                                   "message": f"Node {n_idx} references invalid camera {c_ref}."})
            if "skin" in node:
                sk_ref = node["skin"]
                if type(sk_ref) is not int or sk_ref < 0 or sk_ref >= len(skins):
                    issues.append({"code": "invalid_skin_reference", "node": n_idx, "skin": sk_ref,
                                   "message": f"Node {n_idx} references invalid skin {sk_ref}."})
            for child in node.get("children") or []:
                if type(child) is not int or child < 0 or child >= len(nodes):
                    issues.append({"code": "invalid_node_reference", "node": n_idx, "child": child,
                                   "message": f"Node {n_idx} references invalid child node {child}."})
            has_trs = any(k in node for k in ("translation", "rotation", "scale"))
            if "matrix" in node:
                mat_vals = node["matrix"]
                if has_trs or not isinstance(mat_vals, list) or len(mat_vals) != 16 or not all(_is_finite_number(v) for v in mat_vals):
                    issues.append({"code": "invalid_node_transform", "node": n_idx, "field": "matrix",
                                   "message": f"Node {n_idx} matrix must be 16 finite numbers and not combined with TRS."})
            for vec_field in ("translation", "scale"):
                if vec_field in node:
                    vals = node[vec_field]
                    if not isinstance(vals, list) or len(vals) != 3 or not all(_is_finite_number(v) for v in vals):
                        issues.append({"code": "invalid_node_transform", "node": n_idx, "field": vec_field,
                                       "message": f"Node {n_idx} {vec_field} must be 3 finite numbers."})
            if "rotation" in node:
                rot = node["rotation"]
                if (not isinstance(rot, list) or len(rot) != 4
                        or not all(_is_finite_number(v) for v in rot)
                        or abs(math.hypot(*rot) - 1.0) > quat_tol):
                    issues.append({"code": "invalid_node_rotation", "node": n_idx,
                                   "message": f"Node {n_idx} rotation must be a finite unit quaternion within {quat_tol}."})
            if "weights" in node:
                wts = node["weights"]
                if not isinstance(wts, list) or not all(_is_finite_number(v) for v in wts):
                    issues.append({"code": "invalid_node_weights", "node": n_idx,
                                   "message": f"Node {n_idx} weights must be finite numbers."})

    for sk_idx, sk in enumerate(skins):
        if not isinstance(sk, dict):
            issues.append({"code": "invalid_skin", "skin": sk_idx, "message": f"Skin {sk_idx} must be an object."})
            continue
        joints = sk.get("joints")
        if not isinstance(joints, list) or not joints or any(type(j) is not int or j < 0 or j >= len(nodes) for j in joints):
            issues.append({"code": "invalid_skin", "skin": sk_idx, "message": f"Skin {sk_idx} has invalid joints."})
        if "skeleton" in sk:
            skel = sk["skeleton"]
            if type(skel) is not int or skel < 0 or skel >= len(nodes):
                issues.append({"code": "invalid_skin", "skin": sk_idx, "message": f"Skin {sk_idx} has invalid skeleton node {skel}."})
        if "inverseBindMatrices" in sk:
            resolve_accessor(sk["inverseBindMatrices"], "invalid_skin_accessor", {"skin": sk_idx},
                             allowed_kinds={"MAT4"}, allowed_comps={5126})

    scenes = doc.get("scenes") or []
    if not isinstance(scenes, list):
        issues.append({"code": "invalid_scenes", "message": "glTF scenes must be a list."})
        scenes = []
    else:
        if "scene" in doc:
            sc_def = doc["scene"]
            if type(sc_def) is not int or sc_def < 0 or sc_def >= len(scenes):
                issues.append({"code": "invalid_scene_reference", "scene": sc_def,
                               "message": f"Default scene index {sc_def} out of range."})
        for sc_idx, sc in enumerate(scenes):
            if not isinstance(sc, dict):
                issues.append({"code": "invalid_scene", "scene": sc_idx, "message": f"Scene {sc_idx} must be an object."})
                continue
            for n_ref in sc.get("nodes") or []:
                if type(n_ref) is not int or n_ref < 0 or n_ref >= len(nodes):
                    issues.append({"code": "invalid_scene_node_reference", "scene": sc_idx, "node": n_ref,
                                   "message": f"Scene {sc_idx} references invalid node {n_ref}."})

    loop_target_indices = set()
    if expected_loop_nodes:
        node_names = {node.get("name"): idx for idx, node in enumerate(nodes) if isinstance(node, dict) and node.get("name")}
        for item in expected_loop_nodes:
            if type(item) is int:
                if item < len(nodes):
                    loop_target_indices.add(item)
                else:
                    issues.append({"code": "missing_loop_node", "node": item, "message": f"Loop node index {item} not found."})
            elif item in node_names:
                loop_target_indices.add(node_names[item])
            else:
                issues.append({"code": "missing_loop_node", "node": item, "message": f"Loop node '{item}' not found."})

    animations = doc.get("animations") or []
    if not isinstance(animations, list):
        issues.append({"code": "invalid_animations", "message": "glTF animations must be a list."})
        animations = []
    total_channels = 0
    checked_loop_nodes = set()
    for a_idx, anim in enumerate(animations):
        if not isinstance(anim, dict):
            issues.append({"code": "invalid_animation", "animation": a_idx, "message": f"Animation {a_idx} must be an object."})
            continue
        samplers = anim.get("samplers") or []
        for c_idx, ch in enumerate(anim.get("channels") or []):
            total_channels += 1
            ctx = {"animation": a_idx, "channel": c_idx}
            if not isinstance(ch, dict):
                issues.append({"code": "invalid_animation_channel", **ctx, "message": "Channel must be an object."})
                continue
            target = ch.get("target")
            if not isinstance(target, dict):
                issues.append({"code": "invalid_animation_target", **ctx, "message": "Channel target must be an object."})
                continue
            t_path = target.get("path")
            is_pointer = (
                t_path == "pointer"
                and isinstance(target.get("extensions"), dict)
                and isinstance(target["extensions"].get("KHR_animation_pointer"), dict)
                and isinstance(target["extensions"]["KHR_animation_pointer"].get("pointer"), str)
            )
            effective_path = t_path
            effective_node = target.get("node")
            out_kinds = None
            out_comps = None
            if is_pointer:
                ptr_str = target["extensions"]["KHR_animation_pointer"]["pointer"]
                ptr_info, ptr_err = _resolve_gltf_pointer(doc, ptr_str)
                if ptr_err is not None:
                    issues.append({"code": "invalid_animation_pointer_target", **ctx, "pointer": ptr_str, "message": ptr_err})
                    continue
                if effective_node is not None and (type(effective_node) is not int or effective_node < 0 or effective_node >= len(nodes)):
                    issues.append({"code": "invalid_animation_target_node", **ctx, "node": effective_node,
                                   "message": f"Animation {a_idx} channel {c_idx} references invalid node {effective_node}."})
                    continue
                effective_path = ptr_info["path"]
                if ptr_info["node"] is not None:
                    effective_node = ptr_info["node"]
                out_kinds = ptr_info["allowed_kinds"]
                out_comps = ptr_info["allowed_comps"]
            else:
                if t_path not in _GLTF_ANIM_PATHS:
                    issues.append({"code": "invalid_animation_target_path", **ctx, "path": t_path,
                                   "message": f"Animation {a_idx} channel {c_idx} has unsupported path '{t_path}'."})
                    continue
                if type(effective_node) is not int or effective_node < 0 or effective_node >= len(nodes):
                    issues.append({"code": "invalid_animation_target_node", **ctx, "node": effective_node,
                                   "message": f"Animation {a_idx} channel {c_idx} references invalid node {effective_node}."})
                    continue
                out_kinds, out_comps = _GLTF_ANIM_PATHS[t_path]

            s_idx = ch.get("sampler")
            if not isinstance(samplers, list) or type(s_idx) is not int or s_idx < 0 or s_idx >= len(samplers):
                issues.append({"code": "invalid_animation_sampler", **ctx,
                               "message": f"Animation {a_idx} channel {c_idx} references invalid sampler {s_idx}."})
                continue
            sampler = samplers[s_idx]
            if not isinstance(sampler, dict):
                issues.append({"code": "invalid_animation_sampler", **ctx, "message": "Sampler must be an object."})
                continue
            interp = sampler.get("interpolation", "LINEAR")
            if interp not in _GLTF_INTERP:
                issues.append({"code": "invalid_animation_interpolation", **ctx, "interpolation": interp,
                               "message": f"Unsupported sampler interpolation '{interp}'."})
                continue
            if "input" not in sampler or "output" not in sampler:
                issues.append({"code": "invalid_animation_accessor", **ctx,
                               "message": "Animation sampler requires input and output accessors."})
                continue
            in_res = resolve_accessor(sampler["input"], "invalid_animation_accessor", ctx,
                                      allowed_kinds={"SCALAR"}, allowed_comps={5126})
            out_res = resolve_accessor(sampler["output"], "invalid_animation_accessor", ctx,
                                       allowed_kinds=out_kinds, allowed_comps=out_comps)
            if in_res is None or out_res is None:
                continue
            t_rows = in_res[0]
            out_rows = _normalize_gltf_rows(out_res[0], out_res[1])
            times = [row[0] for row in t_rows]
            if (any(not math.isfinite(t) or t < 0.0 for t in times)
                    or any(times[i] <= times[i - 1] for i in range(1, len(times)))):
                issues.append({"code": "non_monotonic_animation_timestamps", **ctx,
                               "message": f"Animation {a_idx} channel {c_idx} timestamps must be finite, non-negative and strictly increasing."})

            n_keys = len(times)
            if interp == "CUBICSPLINE":
                valid_len = (len(out_rows) == 3 * n_keys) if effective_path != "weights" else (len(out_rows) >= 3 * n_keys and len(out_rows) % (3 * n_keys) == 0)
                val_rows = out_rows[1::3] if effective_path != "weights" else out_rows
            else:
                valid_len = (len(out_rows) == n_keys) if effective_path != "weights" else (len(out_rows) >= n_keys and len(out_rows) % n_keys == 0)
                val_rows = out_rows
            if not valid_len:
                issues.append({"code": "animation_output_length_mismatch", **ctx,
                               "message": f"Animation {a_idx} channel {c_idx} output count ({len(out_rows)}) mismatches {n_keys} timestamps."})
                continue
            if effective_path == "rotation":
                if any(len(row) != 4 or not all(math.isfinite(v) for v in row) or abs(math.hypot(*row) - 1.0) > quat_tol for row in val_rows):
                    issues.append({"code": "non_unit_rotation_quaternion", **ctx,
                                   "message": f"Animation {a_idx} channel {c_idx} has quaternion outside unit tolerance {quat_tol}."})
            if effective_node in loop_target_indices and n_keys >= 2:
                checked_loop_nodes.add(effective_node)
                if effective_path == "weights":
                    if interp == "CUBICSPLINE":
                        k_morph = len(out_rows) // (3 * n_keys)
                        first_vals = [r[0] for r in out_rows[k_morph:2 * k_morph]]
                        last_vals = [r[0] for r in out_rows[-2 * k_morph:-k_morph]]
                    else:
                        k_morph = len(out_rows) // n_keys
                        first_vals = [r[0] for r in out_rows[:k_morph]]
                        last_vals = [r[0] for r in out_rows[-k_morph:]]
                    dist = math.dist(first_vals, last_vals)
                elif effective_path == "rotation":
                    q0, q1 = val_rows[0], val_rows[-1]
                    dist = min(math.dist(q0, q1), math.dist(q0, tuple(-v for v in q1)))
                else:
                    dist = math.dist(val_rows[0], val_rows[-1])
                if dist > loop_tol:
                    issues.append({
                        "code": "loop_track_not_closed",
                        **ctx,
                        "node": effective_node,
                        "path": effective_path,
                        "message": f"Loop node {effective_node} {effective_path} start-to-end distance ({dist:.6g}) exceeds {loop_tol}.",
                    })

    if loop_target_indices:
        missing_anim = sorted(loop_target_indices - checked_loop_nodes)
        if missing_anim:
            issues.append({
                "code": "loop_node_missing_animation",
                "nodes": missing_anim,
                "message": f"Expected loop node(s) have no multi-keyframe animation channel: {missing_anim}.",
            })

    return {
        "review_status": REVIEW_STATUS,
        "passed": len(issues) == 0,
        "issues": issues,
        "glb_path": str(path),
        "mesh_count": len(meshes),
        "node_count": len(nodes),
        "animation_count": len(animations),
        "channel_count": total_channels,
        "triangle_count": total_triangles,
        "accessor_count": len(accessors),
    }
