"""Evidence for an installed mechanism and hybrid shots, not visual-quality inference."""
import hashlib
import json

COMPOSITE_OBSERVATIONS = ("camera_and_scale", "light_and_material", "contact_and_occlusion",
                          "focus_and_edges", "motion_and_cut", "editorial_function")


def obj(value):
    return value if isinstance(value, dict) else {}


def installed_subject(data):
    opening = obj(obj(data.get("topic_alignment")).get("opening"))
    return obj(opening.get("hook")).get("host_relation") == "part_of_host"


def background_required(data):
    design = obj(data.get("design"))
    return bool(design.get("production_route") or installed_subject(data)
                or "cinematic_2d_background" in design)


def background_review(data):
    return obj(obj(obj(data.get("design")).get("cinematic_2d_background")).get("review"))


def frame_refs(data):
    if background_required(data):
        yield obj(background_review(data).get("frame")), "cinematic 2D background review"
    if installed_subject(data):
        frames = obj(obj(data.get("design")).get("keyframe_scales"))
        for key in ("whole_scene", "object_midshot", "mechanism_closeup"):
            yield obj(frames.get(key)), "scene context " + key


def concrete(value):
    return isinstance(value, str) and value.strip().lower() not in (
        "", "n/a", "tbd", "todo", "pending", "unknown", "none", "待定", "待补", "未审", "待审",
        "待验", "未验", "待核", "无", "通过", "pass", "ok"
    ) and not value.strip().startswith("<")


def ids(value):
    return isinstance(value, list) and all(concrete(v) for v in value) and len(set(value)) == len(value)


def hybrid_choice(data):
    design = obj(data.get("design"))
    choice = obj(design.get("cinematic_2d_background"))
    shot_rows = data.get("shots")
    shot_3d = isinstance(shot_rows, list) and any(
        obj(s).get("modality") == "controlled_3d"
        or obj(obj(obj(s).get("shotbook")).get("realism")).get("medium") == "three_d"
        for s in shot_rows
    )
    declared = bool(obj(choice.get("composite_shots")))
    controlled = design.get("production_route") == "controlled_3d" or shot_3d or declared
    return choice if controlled and choice.get("use") is True else None


def composite_plan_sha256(plan):
    return hashlib.sha256(json.dumps(plan, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def validate_composite_plan(checks, choice):
    plan = obj(choice.get("composite_shots"))
    shots = checks.data.get("shots")
    known = {obj(shot).get("id") for shot in shots if isinstance(obj(shot).get("id"), str)} if isinstance(shots, list) else set()
    label = "cinematic 2D composite"
    checks.need(bool(plan) and set(plan) == known, label + " plan needs every actual shot ID exactly once")
    visible_plate = False
    for sid, raw in plan.items():
        row = obj(raw); mode = row.get("mode")
        models, plates = row.get("model_objects"), row.get("plate_layers")
        prefix = f"{label} {sid}"
        checks.need(mode in ("native", "plate_only", "flat", "layered", "panorama"), prefix + " mode invalid")
        checks.need(ids(models) and ids(plates), prefix + " model_objects and plate_layers need unique stable IDs")
        if mode == "native":
            checks.need(plates == [], prefix + " native shot must not list visible image layers")
        else:
            visible_plate = True
            if mode == "plate_only":
                checks.need(models == [] and bool(plates), prefix + " plate-only insert requires a visible plate and no models")
            else:
                checks.need(bool(models) and bool(plates), prefix + " visible hybrid shot needs model and plate identities")
                checks.need(concrete(row.get("shared_landmarks")), prefix + " needs concrete scale/camera landmarks")
            checks.need(concrete(row.get("editorial_function")),
                        prefix + " needs a concrete visible contribution to the question, action or result")
    checks.need(visible_plate, label + " visible background decision needs a shot with a visible plate")


def validate_composite_review(checks, stage, shot_ids, *, expanding=False):
    choice = hybrid_choice(checks.data)
    if choice is None:
        return
    plan = obj(choice.get("composite_shots"))
    expected = {sid: obj(plan[sid]) for sid in shot_ids if isinstance(sid, str) and sid in plan
                and obj(plan[sid]).get("mode") in ("flat", "layered", "panorama")}
    if not expected:
        if stage == "G3" and expanding and any(obj(row).get("mode") in ("flat", "layered", "panorama") for row in plan.values()):
            checks.need(False, "cinematic 2D composite G3 expansion requires a reviewed hybrid shot")
        return
    parent = checks.record("visual_frames.animation" if stage == "G3" else "visual_frames")
    view = obj(parent.get("viewing"))
    record = obj(parent.get("composite_review"))
    label = "cinematic 2D composite " + stage
    checks.need(record.get("status") == "pass" and record.get("actually_inspected") is True,
                label + " actual continuous inspection required")
    checks.need(concrete(view.get("sha256")) and record.get("media_sha256") == view.get("sha256"),
                label + " stale actual clip binding")
    checks.need(concrete(view.get("reviewer")) and record.get("reviewer") == view.get("reviewer"),
                label + " reviewer must match actual continuous viewing")
    checks.need(record.get("plan_sha256") == composite_plan_sha256(expected),
                label + " stale composite plan binding")
    seen = set()
    rows = record.get("shots")
    for raw in rows if isinstance(rows, list) else []:
        row = obj(raw); sid = row.get("shot_id")
        if not checks.need(isinstance(sid, str) and sid in expected and sid not in seen,
                           label + " unknown or duplicate reviewed shot"):
            continue
        seen.add(sid)
        for field in ("model_objects", "plate_layers"):
            got, planned = row.get(field), expected[sid].get(field)
            checks.need(ids(got) and ids(planned) and set(got) == set(planned),
                        f"{label} {sid} incomplete reviewed {field}")
        checks.need(row.get("status") == "pass" and row.get("issues") == [],
                    f"{label} {sid} has unresolved mismatch")
        for field in COMPOSITE_OBSERVATIONS:
            checks.need(concrete(obj(row.get("observations")).get(field)),
                        f"{label} {sid} missing observed {field}")
    checks.need(seen == set(expected), label + " every scoped hybrid shot must be reviewed")


def validate_background(checks, *, inspect_frames=False):
    """Location checks and cover art never stand in for the body background decision."""
    if not background_required(checks.data):
        return
    choice = obj(obj(checks.data.get("design")).get("cinematic_2d_background"))
    label = "cinematic_2d_background"
    enabled = choice.get("use")
    checks.need(type(enabled) is bool, label + ".use needs a separate true/false decision")
    fields = ["reason", "shot_scope", "treatment"]
    if enabled is True:
        fields.extend(("source", "depth_and_occlusion"))
    for field in fields:
        checks.need(concrete(choice.get(field)), label + " requires " + field)
    if enabled is False:
        checks.need(not obj(choice.get("composite_shots")), label + " disabled background conflicts with a composite shot plan")
    if hybrid_choice(checks.data) is not None:
        validate_composite_plan(checks, choice)
    if inspect_frames:
        from cover_guard import image_size
        review = background_review(checks.data)
        image_size(checks, review.get("frame"), label + " reviewed frame")
        checks.need(review.get("status") == "pass" and concrete(review.get("observation")),
                    label + " needs its own visual review and observation")


def validate_scene_context(checks, *, inspect_frames=False):
    data = checks.data
    validate_background(checks, inspect_frames=inspect_frames)
    design = obj(data.get("design"))
    hook = obj(obj(obj(data.get("topic_alignment")).get("opening")).get("hook"))
    context = obj(design.get("scene_context"))
    if design.get("production_route") == "controlled_3d":
        checks.need(hook.get("host_relation") in ("standalone", "part_of_host"),
                    "controlled 3D must identify standalone or installed subject")
        for field in ("setting", "activity", "why_here"):
            checks.need(concrete(context.get(field)), "scene context requires " + field)
    if not installed_subject(data):
        return
    for field in ("host_system", "whole_to_part_bridge"):
        checks.need(concrete(hook.get(field)), "installed mechanism requires " + field)
    for field in ("support_and_drive", "local_reveal", "return_to_host"):
        checks.need(concrete(context.get(field)), "scene context requires " + field)
    if not inspect_frames:
        return
    from cover_guard import image_size
    seen = set()
    frames = obj(design.get("keyframe_scales"))
    for scale, flags in zip(("whole_scene", "object_midshot", "mechanism_closeup"), (
        ("complete_host_visible", "setting_fits_action"),
        ("mounting_visible", "same_host"),
        ("local_reveal_only", "same_host"),
    )):
        frame, label = obj(frames.get(scale)), "scene context " + scale
        image_size(checks, frame, label)
        digest = frame.get("sha256")
        if isinstance(digest, str):
            checks.need(digest not in seen, label + " needs a distinct view")
            seen.add(digest)
        checks.need(concrete(frame.get("note")), label + " requires an observed visual relationship")
        for flag in flags:
            checks.need(frame.get(flag) is True, label + " missing visual check " + flag)
