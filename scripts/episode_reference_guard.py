"""Validate declared prior-episode use. Intent and undeclared copying require human review."""
import json

SCOPES = ("visuals", "cover", "script", "editing", "sound", "assets")


def obj(value):
    return value if isinstance(value, dict) else {}


def named(value):
    return isinstance(value, str) and value.strip().casefold() not in (
        "", "*", "any", "all", "unknown", "tbd", "none", "null", "任意", "全部"
    ) and not value.strip().startswith("<")


def permission_refs(data):
    return obj(data.get("design")).get("prior_episode_permissions", [])


def read_permissions(checks):
    grants = set()
    entries = permission_refs(checks.data)
    if not isinstance(entries, list):
        checks.need(False, "design.prior_episode_permissions must be a list")
        return grants
    target = checks.data.get("episode_id")
    for index, ref in enumerate(entries):
        label = "prior episode permission " + str(index)
        path = checks.evidence(ref, label)
        if path is None:
            continue
        try:
            from evidence_scope import read_formal
            record = read_formal(path, ref)
        except (OSError, ValueError):
            checks.need(False, label + " requires a private JSON instruction record")
            continue
        source, scope = record.get("source_episode_id"), record.get("scope")
        valid = (record.get("kind") == "explicit_user_episode_reference"
                 and named(target) and record.get("target_episode_id") == target
                 and named(source) and source != target and scope in SCOPES
                 and named(record.get("allowed_aspects")) and named(record.get("user_instruction")))
        checks.need(valid, label + " must identify the user's instruction, specific source, this episode and scope")
        if valid:
            grants.add((source, scope))
    return grants


def validate_source(checks, ref, scope, grants, label):
    ref = obj(ref)
    source = ref.get("source_episode_id")
    origin = ref.get("reference_source")
    prior = ref.get("kind") in ("approved_finished_film", "approved_cover")
    if prior or origin == "prior_episode" or source is not None:
        checks.need(origin == "prior_episode" and named(source) and (source, scope) in grants,
                    label + " needs explicit user permission for this prior episode and " + scope)
    else:
        checks.need(origin in ("current_episode", "independent_asset"),
                    label + " requires reference_source, use this episode's own study by default")


def validate_project_references(checks):
    design = obj(checks.data.get("design"))
    grants = read_permissions(checks)
    base = obj(design.get("approved_film_reference"))
    style = obj(obj(design.get("visual_intent")).get("style_reference"))
    if base:
        validate_source(checks, base, "visuals", grants, "film baseline")
    if style:
        validate_source(checks, style, "visuals", grants, "visual intent")
    # An authorized film or frame must not reappear as an unmarked local source.
    if base.get("reference_source") == "prior_episode" and style.get("sha256"):
        view = obj(base.get("viewing"))
        hashes = [view.get("sha256"), obj(base.get("reference")).get("sha256")]
        frames = view.get("frames")
        if isinstance(frames, list):
            hashes.extend(obj(obj(frame).get("image")).get("sha256") for frame in frames)
        if style["sha256"] in hashes:
            checks.need(style.get("source_episode_id") == base.get("source_episode_id"),
                        "visual intent must retain the prior episode identity of the same media")
