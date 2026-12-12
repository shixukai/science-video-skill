"""Evidence for an installed mechanism. A reviewer must inspect the actual pictures."""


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
        "", "n/a", "tbd", "unknown", "none", "待定", "待补", "无", "pass", "ok"
    ) and not value.strip().startswith("<")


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
