"""Evidence for an installed mechanism and hybrid shots, not visual-quality inference."""
import hashlib
import json
import posixpath
import re

HYBRID = ("flat", "layered", "panorama")
MODEL_KINDS = ("model_3d", "simulation")
PLATE_KINDS = ("graphic", "ai_generated", "simulation", "real_capture", "real_observation", "screen_recording")
IMAGE_SUFFIXES = {".svg", ".svgz", ".png", ".apng", ".jpg", ".jpeg", ".webp", ".bmp", ".tif",
                  ".tiff", ".gif", ".avif", ".heic", ".heif", ".exr", ".hdr", ".tga", ".psd"}

SCENE_SUFFIXES = (".py", ".slang", ".json")
VIDEO_SUFFIXES = (".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".mxf", ".mpg", ".mpeg",
                  ".mts", ".m2ts", ".ogv", ".wmv", ".flv")

COMPOSITE_OBSERVATIONS = ("camera_and_scale", "light_and_material", "contact_and_occlusion",
                          "focus_and_edges", "motion_and_cut", "editorial_function")


def obj(value):
    return value if isinstance(value, dict) else {}


def seq(value):
    return value if isinstance(value, list) else []


def installed_subject(data):
    opening = obj(obj(data.get("topic_alignment")).get("opening"))
    return obj(opening.get("hook")).get("host_relation") == "part_of_host"


def background_required(data):
    design = obj(data.get("design"))
    return bool(design.get("production_route") or installed_subject(data)
                or "cinematic_2d_background" in design or has_3d_inputs(data))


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


def dependency_id_errors(data):
    """Reject placeholders before filtering or resolving IDs, even without a hybrid plan."""
    for key, label in (("assets", "asset"), ("shots", "shot")):
        for i, raw in enumerate(seq(data.get(key))):
            ident = obj(raw).get("id")
            if not concrete(ident):
                yield f"{key}[{i}] invalid {label} ID: {ident!r}"
    for raw in seq(data.get("shots")):
        shot = obj(raw)
        for aid in seq(shot.get("asset_ids")):
            if not concrete(aid):
                yield f"shot {shot.get('id')} invalid asset ID: {aid!r}"
    for aid in seq(obj(data.get("design")).get("render_asset_ids")):
        if not concrete(aid):
            yield f"design.render_asset_ids invalid asset ID: {aid!r}"


def three_d(shot):
    realism = obj(obj(shot.get("shotbook")).get("realism"))
    return (shot.get("modality") == "controlled_3d" or realism.get("medium") == "three_d"
            or realism.get("renderer") == "three_d_engine")


def has_3d_inputs(data):
    shots = seq(data.get("shots"))
    if any(three_d(obj(s)) for s in shots):
        return True
    models = {obj(a).get("id") for a in seq(data.get("assets"))
              if obj(a).get("kind") == "model_3d" and concrete(a.get("id"))}
    shared = seq(obj(data.get("design")).get("render_asset_ids"))
    return (any(concrete(i) and i in models for i in shared)
            or any(concrete(i) and i in models for s in shots for i in seq(obj(s).get("asset_ids"))))


def hybrid_choice(data):
    design = obj(data.get("design"))
    choice = obj(design.get("cinematic_2d_background"))
    declared = bool(obj(choice.get("composite_shots")))
    controlled = design.get("production_route") == "controlled_3d" or has_3d_inputs(data) or declared
    return choice if controlled and choice.get("use") is True else None


def sources(row):
    """Direct visual asset ID, or packed object ID resolved through a scene path."""
    aliases = obj(row.get("asset_bindings"))
    for name in ("model_objects", "plate_layers"):
        for ident in seq(row.get(name)):
            if isinstance(ident, str):
                link = obj(aliases.get(ident))
                yield ident, link.get("asset_id", ident), link.get("path", "")


def source_keys(checks, asset):
    """Any one identity is sufficient; plans may not yet have a file or digest."""
    yield "id", asset["id"]
    name, digest = asset.get("file"), asset.get("sha256")
    if concrete(name):
        name = name.replace("\\", "/")
        try:
            resolved = checks.file_path(name)
        except (OSError, RuntimeError, ValueError):
            resolved = None
        yield "file", resolved or posixpath.normpath(name)
    if isinstance(digest, str) and re.fullmatch("[0-9a-fA-F]{64}", digest):
        yield "sha256", digest.lower()


def flat_image(asset):
    return posixpath.splitext(str(asset.get("file", "")).strip())[1].lower() in IMAGE_SUFFIXES


def procedural_scene(checks, origin):
    """A named scene driver and separate design, not a generic script or JSON attachment."""
    entry, design = obj(origin.get("entrypoint")), obj(origin.get("design"))
    return (origin.get("category") in ("self_rendered", "self_designed")
            and origin.get("method") == "procedural_3d" and concrete(origin.get("entry_version"))
            and all(concrete(ref.get("file")) and isinstance(ref.get("sha256"), str)
                    and re.fullmatch("[0-9a-f]{64}", ref["sha256"]) for ref in (entry, design))
            and posixpath.splitext(entry["file"])[1].lower() in SCENE_SUFFIXES
            and entry["file"] != design["file"] and entry["sha256"] != design["sha256"]
            and plausible_scene_file(checks, entry["file"]))


def plausible_scene_file(checks, name):
    """Reject recognizable renamed media; not a geometry parser. G1 may precede creation."""
    try:
        path = checks.file_path(name)
        if path is None or not path.is_relative_to(checks.root):
            return False
        if not path.exists():
            return True  # Actual rendering still requires origin evidence for the exact bytes.
        if not path.is_file():
            return False
        with path.open("rb") as stream:
            header = stream.read(64)
    except (OSError, RuntimeError, ValueError):
        return False
    return bool(header) and not (
        header[4:8] == b"ftyp" or header.startswith((b"\x1aE\xdf\xa3", b"\x89PNG\r\n", b"\xff\xd8\xff"))
        or header.startswith(b"RIFF") and header[8:12] in (b"AVI ", b"WEBP")
        or header.lstrip().lower().startswith(b"<svg")
    )


def has_model_origin(checks, asset, assets):
    """Both model kinds must reach a supported scene; origin_guard checks edges and hashes."""
    from origin_guard import model_file
    pending, seen = [asset], set()
    while pending:
        node = pending.pop()
        ident, kind, origin = node.get("id"), node.get("kind"), obj(node.get("origin"))
        if ident in seen or kind not in MODEL_KINDS or flat_image(node):
            continue
        seen.add(ident)
        if kind == "simulation" and origin.get("category") != "self_rendered":
            continue
        name = node.get("file")
        if not concrete(name):
            continue
        suffix = posixpath.splitext(name)[1].lower()
        if model_file(node) or (suffix in SCENE_SUFFIXES and procedural_scene(checks, origin)):
            if plausible_scene_file(checks, name):
                return True
            continue
        if suffix not in VIDEO_SUFFIXES or origin.get("category") != "self_rendered":
            continue
        for ref in seq(origin.get("inputs")):
            aid = obj(ref).get("asset_id")
            if concrete(aid) and aid in assets:
                pending.append(assets[aid])
    return False


def composite_plan_sha256(data, shot_ids):
    """Bind scoped hybrid plans to actual source files and versions, not just names."""
    plan = obj(obj(hybrid_choice(data)).get("composite_shots"))
    rows = {sid: obj(row) for sid, row in plan.items()
            if sid in shot_ids and obj(row).get("mode") in HYBRID}
    used = {aid for row in rows.values() for _, aid, _ in sources(row) if isinstance(aid, str)}
    versions = {a["id"]: [a.get("file"), a.get("sha256")] for a in seq(data.get("assets"))
                if isinstance(a, dict) and isinstance(a.get("id"), str) and a["id"] in used}
    return hashlib.sha256(json.dumps([rows, versions], ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def graphic_overlays(data, shot, asset):
    """A matching file alone is not a scoped, permitted graphic marker."""
    from label_permission_guard import single_letter_marker, valid_range
    from presentation_checks import ALLOWED
    sha = asset.get("sha256")
    if (asset.get("kind") != "graphic" or not concrete(asset.get("file"))
            or not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha)):
        return {}
    book = obj(shot.get("shotbook"))
    span = [book.get("start"), book.get("end")]
    matches = {}
    for raw in seq(obj(data.get("presentation_text")).get("items")):
        item = obj(raw)
        ref = obj(item.get("graphic_source"))
        scope, purposes, interval = item.get("shot_ids"), item.get("purposes"), item.get("time_range")
        if (concrete(item.get("id")) and item.get("surface") == "frame"
                and item.get("kind") in (None, "auxiliary_text", "marking")
                and ids(scope) and shot.get("id") in scope
                and purposes and ids(purposes) and set(purposes) <= ALLOWED
                and concrete(item.get("position")) and valid_range(interval)
                and (not valid_range(span) or interval[0] < span[1] and interval[1] > span[0])
                and (not three_d(shot) or item.get("representation") == "spatial_3d"
                     and single_letter_marker(item.get("text")))
                and item.get("source_asset_id", asset["id"]) == asset["id"]
                and ref.get("file") == asset["file"] and item.get("graphic_sha256") == ref.get("sha256") == sha):
            matches[item["id"]] = item
    return matches


def marker_asset_ids(data, shot_ids):
    """Only direct graphics bound to a marker in one of these shots, never global candidates."""
    graphics = {a["id"]: a for a in seq(data.get("assets"))
                if obj(a).get("kind") == "graphic" and concrete(a.get("id"))}
    if not graphics:
        return set()
    return {aid for shot in seq(data.get("shots")) if obj(shot).get("id") in shot_ids
            for aid in seq(obj(shot).get("asset_ids"))
            if concrete(aid) and aid in graphics and graphic_overlays(data, shot, graphics[aid])}


def guarded_visual_sample(data):
    """Direct markers need a scoped receipt even on a native shot without a backdrop."""
    if hybrid_choice(data) is not None:
        return True
    sample = obj(obj(obj(data.get("qa")).get("visual_frames")).get("animation"))
    return bool(marker_asset_ids(data, [obj(row).get("shot_id") for row in seq(sample.get("shot_intervals"))]))


def validate_input_roles(checks, plan, stage=None, shot_ids=None):
    """Check direct shot inputs in both directions, including a negative background decision."""
    from label_permission_guard import validate_label_plan
    data = checks.data
    design = obj(data.get("design"))
    shots = [obj(s) for s in seq(data.get("shots"))]
    if not plan and not has_3d_inputs(data):
        return
    assets = {a["id"]: a for a in seq(data.get("assets")) if isinstance(a, dict) and concrete(a.get("id"))}
    if not stage:
        used = {i for shot in shots for i in seq(shot.get("asset_ids")) if concrete(i)}
        # A texture or lighting input belongs to its scene's dependency inventory,
        # not to the visible plates. Global visual inputs still need a named use.
        parents = {obj(p).get("asset_id") for i in used if obj(assets.get(i)).get("kind") in MODEL_KINDS
                   for p in seq(obj(assets[i].get("origin")).get("inputs")) if concrete(obj(p).get("asset_id"))}
        for aid in seq(design.get("render_asset_ids")):
            if concrete(aid) and obj(assets.get(aid)).get("kind") in (*MODEL_KINDS, *PLATE_KINDS):
                checks.need(aid in used or aid in parents,
                            f"cinematic 2D composite unlisted visual input {aid} in design.render_asset_ids")
        if "font_asset_id" in design:
            font = design["font_asset_id"]
            checks.need(concrete(font) and obj(assets.get(font)).get("kind") == "font",
                        "design.font_asset_id must resolve to a font")
        voice = obj(data.get("narration")).get("asset_id")
        if concrete(voice):
            checks.need(obj(assets.get(voice)).get("kind") == "audio", "narration.asset_id must resolve to audio")
    else:
        review = obj(checks.record("presentation_text").get(stage))
        reviewed = seq(obj(obj(review.get("channel_reviews")).get("frame")).get("item_ids"))
        if stage == "G3":
            timeline = seq(checks.record("visual_frames.animation").get("shot_intervals"))
            shot_ids = [*shot_ids, *(obj(row).get("shot_id") for row in timeline)]
    for shot in shots:
        sid = shot.get("id")
        if not concrete(sid) or shot_ids is not None and sid not in shot_ids:
            continue
        row = obj(plan.get(sid))
        mode = row.get("mode")
        model_ids = {aid for ident, aid, _ in sources(row) if ident in seq(row.get("model_objects")) and concrete(aid)}
        plate_ids = {aid for ident, aid, _ in sources(row) if ident in seq(row.get("plate_layers")) and concrete(aid)}
        for aid in seq(shot.get("asset_ids")):
            if not concrete(aid):
                continue  # Already reported by dependency_id_errors.
            asset = obj(assets.get(aid))
            kind = asset.get("kind")
            prefix = f"cinematic 2D composite {sid}"
            if kind == "model_3d":
                checks.need(three_d(shot), prefix + " model input needs a declared 3D shot")
            model = kind == "model_3d" or (kind == "simulation" and
                    (aid in model_ids or not plan and three_d(shot)))
            if model:
                if not checks.need(not flat_image(asset), f"{prefix} {aid} image cannot be a 3D model"):
                    continue
                checks.need(has_model_origin(checks, asset, assets),
                            f"{prefix} {aid} needs a traceable native 3D source or a documented procedural scene")
            if kind in ("audio", "font") or not three_d(shot) and mode != "plate_only":
                continue
            if plan:
                if ((aid in model_ids and kind in MODEL_KINDS)
                        or (mode in (*HYBRID, "plate_only") and aid in plate_ids and kind in PLATE_KINDS)):
                    continue
            elif model:
                continue
            markers = graphic_overlays(data, shot, asset)
            if not checks.need(bool(markers), f"{prefix} unlisted visual input {aid}: bind its model, plate or graphic overlay"):
                continue
            if stage:
                checks.need(all(i in reviewed for i in markers), f"{prefix} {stage} unreviewed graphic overlay {aid}")
            else:
                validate_label_plan(checks, markers)


def validate_composite_plan(checks, choice):
    plan = obj(choice.get("composite_shots"))
    shots = seq(checks.data.get("shots"))
    known = {s["id"]: s for s in shots if isinstance(s, dict) and concrete(s.get("id"))}
    assets = [obj(a) for a in seq(checks.data.get("assets"))]
    label = "cinematic 2D composite"
    checks.need(bool(plan) and set(plan) == set(known) and len(known) == len(shots),
                label + " plan needs every actual shot ID exactly once")
    visible_plate = False
    for sid, raw in plan.items():
        row = obj(raw); mode = row.get("mode")
        shot = known.get(sid, {})
        realism = obj(obj(shot.get("shotbook")).get("realism"))
        models, plates = row.get("model_objects"), row.get("plate_layers")
        prefix = f"{label} {sid}"
        checks.need(mode in ("native", "plate_only", *HYBRID), prefix + " mode invalid")
        if not checks.need(ids(models) and ids(plates) and not set(models).intersection(plates),
                           prefix + " model_objects and plate_layers need unique stable IDs"):
            continue
        if mode == "native":
            checks.need(not plates and bool(models) == three_d(shot),
                        prefix + " native shot must not list visible image layers or omit its 3D model")
        else:
            visible_plate = True
            if mode == "plate_only":
                checks.need(not models and plates and not three_d(shot) and realism.get("role") == "explanation",
                            prefix + " plate-only insert must be non-3D explanation with a visible plate and no models")
            else:
                checks.need(three_d(shot) and models and plates,
                            prefix + " visible hybrid shot needs a 3D shot with model and plate identities")
                checks.need(concrete(row.get("shared_landmarks")), prefix + " needs concrete scale/camera landmarks")
            checks.need(concrete(row.get("editorial_function")),
                        prefix + " needs a concrete visible contribution to the question, action or result")
        aliases = row.get("asset_bindings", {})
        checks.need(isinstance(aliases, dict) and set(aliases) <= set(models + plates),
                    prefix + " asset_bindings must refer to listed objects or layers")
        shot_assets = seq(shot.get("asset_ids"))
        mapped = {}
        packed_models = set()
        for ident, aid, path in sources(row):
            matches = [a for a in assets if a.get("id") == aid]
            kinds = MODEL_KINDS if ident in models else PLATE_KINDS
            if ident in plates and concrete(aid) and aid in packed_models and concrete(path):
                kinds = (*kinds, "model_3d")
            if not checks.need(concrete(aid) and aid in shot_assets and len(matches) == 1
                               and matches[0].get("kind") in kinds,
                               f"{prefix} {ident} must resolve to a compatible visual asset used by this shot"):
                continue
            if ident in obj(aliases):
                binding = obj(aliases[ident])
                if not checks.need(binding.get("asset_id") == aid and concrete(path),
                                   f"{prefix} {ident} requires an asset ID and scene path"):
                    continue
                if ident in models:
                    packed_models.add(aid)
            location = posixpath.normpath("/" + path.strip().replace("\\", "/").lstrip("/")) if path else ""
            if location and not checks.need(all(concrete(p) for p in location[1:].split("/")),
                                            f"{prefix} {ident} requires a concrete scene path"):
                continue
            keys = list(source_keys(checks, matches[0]))
            prior = set().union(*(mapped.get(k, ()) for k in keys))
            checks.need(location not in prior, prefix + " duplicate object/layer source")
            checks.need(not prior or (location and "" not in prior),
                        prefix + " packed objects and layers each require a distinct scene path")
            for key in keys:
                mapped.setdefault(key, set()).add(location)
    validate_input_roles(checks, plan)
    checks.need(visible_plate, label + " visible background decision needs a shot with a visible plate")


def observed(value):
    return concrete(value) and len({c for c in value.casefold() if c.isalnum()}) > 1


def validate_cuts(checks, stage, parent, record, expected):
    if stage == "G3":
        timeline = [(obj(s).get("shot_id"), obj(s).get("start")) for s in seq(parent.get("shot_intervals"))]
    else:
        timeline = [(obj(s).get("id"), obj(obj(s).get("shotbook")).get("start"))
                    for s in seq(checks.data.get("shots"))]
    if not checks.need(all(isinstance(sid, str) for sid, _ in timeline)
                       and set(expected) <= {sid for sid, _ in timeline},
                       "composite needs the reviewed shot timeline"):
        return
    boundaries = [(a, b, at) for (a, _), (b, at) in zip(timeline, timeline[1:])
                  if a in expected or b in expected]
    cuts = record.get("cuts", [])
    checks.need(isinstance(cuts, list) and len(cuts) == len(boundaries),
                "composite needs every cut to or from a hybrid shot")
    for raw, (a, b, at) in zip(seq(cuts), boundaries):
        cut = obj(raw)
        checks.need((cut.get("from_shot"), cut.get("to_shot")) == (a, b)
                    and type(cut.get("at")) in (int, float) and cut.get("at") == at
                    and cut.get("status") == "pass" and cut.get("issues") == []
                    and observed(cut.get("before")) and observed(cut.get("after")),
                    f"composite {stage} cut {a} to {b} needs timed before/after evidence and no mismatch")


def validate_composite_review(checks, stage, shot_ids, *, expanding=False):
    choice = hybrid_choice(checks.data)
    plan = obj(obj(choice).get("composite_shots"))
    validate_input_roles(checks, plan, stage, shot_ids)
    if choice is None:
        return
    expected = {sid: obj(plan[sid]) for sid in shot_ids if isinstance(sid, str) and sid in plan
                and obj(plan[sid]).get("mode") in HYBRID}
    if not expected:
        if stage == "G3" and expanding and any(obj(row).get("mode") in HYBRID for row in plan.values()):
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
    checks.need(record.get("plan_sha256") == composite_plan_sha256(checks.data, shot_ids),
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
        notes = obj(row.get("observations"))
        for field in COMPOSITE_OBSERVATIONS:
            checks.need(observed(notes.get(field)),
                        f"{label} {sid} missing observed {field}")
        checks.need(len({notes[k].strip().casefold() for k in COMPOSITE_OBSERVATIONS if observed(notes.get(k))}) > 1,
                    f"{label} {sid} needs specific observations, not one repeated note")
    checks.need(seen == set(expected), label + " every scoped hybrid shot must be reviewed")
    validate_cuts(checks, stage, parent, record, expected)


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
    else:
        validate_input_roles(checks, {})
    if inspect_frames:
        from cover_guard import image_size
        review = background_review(checks.data)
        image_size(checks, review.get("frame"), label + " reviewed frame")
        checks.need(review.get("status") == "pass" and concrete(review.get("observation")),
                    label + " needs its own visual review and observation")


def validate_scene_context(checks, *, inspect_frames=False):
    data = checks.data
    for error in dependency_id_errors(data):
        checks.need(False, error)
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
