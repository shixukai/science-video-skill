"""Isolated sectional geometry study. No formal industrial verdict or warning override."""
import argparse
import json
import math
from pathlib import Path

from visual_gate import evidence, read, require, picture, note, INVALID


def scalar(value):
    require(type(value) in (int, float) and math.isfinite(value), "finite measurement required")
    return value


def pair(values):
    x, y = values
    return scalar(x), scalar(y)


def unit(v):
    length = math.hypot(*v)
    require(math.isfinite(length) and length > 0, "undefined direction or singular section")
    return v[0] / length, v[1] / length


def angle(u, v):
    x, y = unit(u)
    a, b = unit(v)
    return math.degrees(math.atan2(abs(x * b - y * a), x * a + y * b))


def measure(spec, data):
    """Coordinates are in a frozen drawing section, mm. Positive traversal, outward normals."""
    points = [pair(p) for p in data["points_mm"]]
    corners = data["corner_normals"]
    require(len(points) >= 2 and len(corners) == len(points) - 1, "incomplete section")
    form = spec["form"]
    require(form in ("plane", "circular_arc"), "unsupported design geometry")
    start, end = pair(spec["span"])
    require(start < end, "invalid design extent")
    if form == "plane":
        # Drawing datum y=0. Endpoints bound linear residual on each segment.
        axis = [x for x, y in points]
        deviations = [abs(y) for x, y in points]
        normals = [(0, 1)] * len(points)
    else:
        radius = scalar(spec["radius_mm"])
        require(radius > 0 and 0 < end - start <= 360 and -180 <= start <= 180,
                "invalid arc radius or angles")
        normals = [unit(p) for p in points]
        axis = [math.degrees(math.atan2(y, x)) for x, y in points]
        for i in range(1, len(axis)):
            if axis[i] < axis[i-1]:
                axis[i] += 360
            require(0 < axis[i] - axis[i-1] < 180, "folded or ambiguous arc")
        deviations = [abs(math.hypot(*p) - radius) for p in points]
    errors = []
    for i, (a, b) in enumerate(zip(points, points[1:])):
        require(axis[i] < axis[i+1], "missing extent or reversed winding")
        left, right = corners[i]
        errors += [angle(pair(left), normals[i]), angle(pair(right), normals[i+1])]
        if form == "circular_arc":
            # Farthest inward error may lie between vertices, even with radial shading.
            dx, dy = b[0] - a[0], b[1] - a[1]
            t = max(0, min(1, -(a[0] * dx + a[1] * dy) / (dx * dx + dy * dy)))
            deviations.append(abs(math.hypot(a[0] + t * dx, a[1] + t * dy) - radius))
    endpoint = max(abs(axis[0] - start), abs(axis[-1] - end))
    if form == "circular_arc":
        endpoint = radius * math.radians(endpoint)
    geom = max(endpoint, max(deviations))
    require(math.isfinite(geom), "nonfinite section error")
    limits = [scalar(spec[k]) for k in ("tolerance_mm", "normal_tolerance_deg")]
    uncertainty = [scalar(data[k]) for k in ("uncertainty_mm", "normal_uncertainty_deg")]
    require(min(limits + uncertainty) >= 0 and limits[1] < 90, "invalid measurement bounds")

    def classify(value, i):
        if value - uncertainty[i] > limits[i]:
            return "defect"
        return "within_bound" if value + uncertainty[i] <= limits[i] else "missing_evidence"

    geometry = classify(geom, 0)
    segment_min = spec["minimum_segments"]
    require(type(segment_min) is int and segment_min >= 1, "drawing subdivision basis required")
    if len(corners) < segment_min:
        geometry = "defect"
    return dict(design=form, segments=len(corners), max_deviation_mm=geom, endpoint_error_mm=endpoint,
                geometry=geometry, max_normal_error_deg=max(errors), shading=classify(max(errors), 1))


def study(path):
    packet, root = read(path), path.parent
    require(packet["kind"] == "surface_study_request_v1" and set(packet) == {
        "kind", "inventory", "observations", "visual_review", "audit", "blend"},
        "isolated study inputs required")
    for ref in packet.values():
        if isinstance(ref, dict):
            evidence(root, ref)
    inv, obs, review, raw = [read(evidence(root, packet[k])) for k in
                             ("inventory", "observations", "visual_review", "audit")]
    from visual_gate import audit_contract
    audit_contract(raw, study=True)
    require(inv["kind"] == "design_sections_v1" and inv["independent_of_model"] is True
            and obs["kind"] == "measured_sections_v1" and review["kind"] == "section_impact_v1"
            and inv["author"].strip().casefold() != obs["producer"].strip().casefold()
            and review["reviewer"].strip().casefold() != obs["producer"].strip().casefold()
            and all(x.strip().casefold() not in ("", "pending", "unknown") for x in
                    (inv["author"], obs["producer"], review["reviewer"])), "independent scope and viewing required")
    require(obs["inventory"] == packet["inventory"] and review["observations"] == packet["observations"]
            and raw["blend"]["sha256"] == packet["blend"]["sha256"] == obs["blend_sha256"]
            and obs["audit"] == packet["audit"] and obs["frame"] == raw["summary"]["frame"]
            and review["frame"] == obs["frame"] and obs["units"] == "mm"
            and obs["evaluated"] is True and obs["full_inventory"] is True,
            "batch, frame or geometry binding mismatch")
    picture(evidence(root, review["image"]))
    note(review["camera_and_output"], "actual view and output")
    keys = set(inv["sections"])
    require(keys and keys == set(obs["sections"]) == set(review["sections"]),
            "design, measurements and visible impact must cover identical sections")
    rows = {}
    objects = set()
    for key in sorted(keys):
        spec, measured, view = (d["sections"][key] for d in (inv, obs, review))
        require(spec["instance"] == measured["instance"] and measured["visible"] is True
                and measured["complete_section"] is True, "hidden, incomplete or replaced section")
        objects.add(spec["instance"])
        note(spec["drawing_location"], "design locator")
        for ref in (spec["drawing"], measured["geometry"], measured["edge_evidence"],
                    measured["thickness_support"], measured["assembly_travel"]):
            require(evidence(root, ref).stat().st_size, "missing engineering evidence")
        row = measure(spec, measured)
        require(view["impact"] in ("visible_defect", "no_visible_defect", "unreviewed"),
                "unknown visible impact")
        note(view["observation"], "actual outline and highlight")
        rows[key] = dict(row, impact=view["impact"], observation=view["observation"])
    candidates = raw["candidates"]
    require(set(candidates) == {"flat_shaded_curved_meshes", "unbeveled_low_detail_meshes"}
            and all(isinstance(items, list) and len(items) == len(set(items)) and set(items) <= objects
                    for items in candidates.values()), "incomplete or ambiguous candidate inventory")
    return dict(kind="surface_study_only_v1", formal_evidence=False, observations=rows,
                unresolved_warnings=raw["warnings"], unresolved_faults=raw["blocking_issues"],
                requires_independent_engineering_review=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    args = parser.parse_args()
    try:
        result = study(args.packet.resolve())
        print(json.dumps(result, indent=2, allow_nan=False))
        if any(row["impact"] != "no_visible_defect" or
               row["geometry"] != "within_bound" or row["shading"] != "within_bound"
               for row in result["observations"].values()) or result["unresolved_faults"] or result["unresolved_warnings"]:
            raise SystemExit(1)
    except INVALID + (ArithmeticError,) as exc:
        parser.error(str(exc))
