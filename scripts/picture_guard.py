"""Bind reviewable 3D shots to decoded Blender pictures across the output timeline."""
from dataclasses import dataclass
import hashlib
import json
import math

from scene_context_guard import has_3d_inputs, three_d, obj, seq
from visual_gate import current_g1, digest as file_hash, evidence, read_formal as read


def required(data):
    """Detect the route even when a shot or the route alone was relabelled."""
    return ("controlled_3d" in (obj(data.get("design")).get("production_route"), data.get("route"),
                                 data.get("production_route")) or has_3d_inputs(data)
            or bool(seq(obj(data.get("execution")).get("visual_reviews"))))


def declaration(data, phase):
    return obj(obj(obj(data.get("execution")).get("picture_sources")).get(phase))


def internal(record):
    from evidence_scope import experimental, veto
    return veto(record) or experimental(record)


def assert_reviewable(data, phase):
    """An old diagnostic flag is a veto, never a grant of permission."""
    execution = obj(data.get("execution"))
    records = [data, execution, obj(execution.get("picture_sources")), declaration(data, phase),
               obj(execution.get(phase + "_receipt")), obj(data.get("qa"))]
    records += [obj(value) for key, value in data.items() if key.startswith(("rough_", "roughcut_"))]
    if any(internal(record) for record in records):
        raise ValueError("internal diagnostic cannot enter creator review, G2, expansion or delivery")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def read_input(checks, ref, label, inputs):
    before = len(checks.errors)
    path = checks.evidence(ref, label)
    require(path and path.is_relative_to(checks.root) and len(checks.errors) == before,
            label + " needs a current episode-relative file and SHA-256")
    inputs[path.relative_to(checks.root).as_posix()] = ref["sha256"]
    return path


def exception_scope(data, shot):
    """Freeze the episode, the exact insert design and its media, excluding its permission."""
    book = dict(obj(shot.get("shotbook")))
    realism = dict(obj(book.get("realism")))
    realism.pop("exception", None)
    book["realism"] = realism
    for key in ("status", "render_file", "render_sha256", "keyframe_review"):
        book.pop(key, None)
    assets = [[a.get("id"), a.get("sha256")] for a in seq(data.get("assets"))
              if obj(a).get("id") in seq(shot.get("asset_ids"))]
    value = [data.get("episode_id"), dict(shot, shotbook=book), assets]
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def check_insert(checks, shot, inputs, original_subjects):
    """A separate, explicitly commissioned insert cannot override a 3D shot declaration."""
    data = checks.data
    realism = obj(obj(shot.get("shotbook")).get("realism"))
    if (shot["id"] not in original_subjects and obj(data.get("design")).get("production_route") != "controlled_3d"
            and realism.get("medium") in ("authentic_recording", "ai_realistic")):
        return
    permission = obj(realism.get("exception"))
    require(permission.get("shot_id") == shot.get("id") and permission.get("scope") == "nonrealistic_full_frame_shot"
            and shot.get("modality") == "pure_2d" and realism.get("medium") in ("pure_2d", "infographic", "static_pan"),
            "a controlled 3D subject cannot be replaced by an unapproved insert")
    path = read_input(checks, permission.get("user_evidence"), "creator insert permission", inputs)
    proof = read(path)
    require(proof.get("scope") == "creator_review_and_output" and proof.get("episode_id") == data.get("episode_id")
            and proof.get("shot_id") == shot["id"] and proof.get("shot_sha256") == exception_scope(data, shot)
            and proof.get("medium") == realism["medium"] and proof.get("approved") is True,
            "creator permission must name this episode, insert, medium and current shot SHA-256")
    read_input(checks, proof.get("authorization"), "original creator instruction for this insert", inputs)


@dataclass
class Plan:
    trace: dict
    inputs: dict
    frames: list
    sources: dict

    def compare(self, output):
        from picture_compare import verify_pictures
        return verify_pictures(output, self.trace["fps"], self.frames, self.sources)


def check_timeline(checks, phase, ids, spec):
    data, inputs = checks.data, {}
    assert_reviewable(data, phase)
    require(spec.get("purpose") == "review", "execution.picture_sources." + phase +
            " requires purpose=review and a native timeline (only roughcut may be internal_diagnostic)")
    path = read_input(checks, spec.get("manifest"), "native picture manifest", inputs)
    doc = read(path)
    require(doc.get("kind") == "native_picture_timeline" and type(doc.get("schema_version")) is int
            and doc.get("schema_version") == 1 and doc.get("phase") == phase
            and doc.get("episode_id") == data.get("episode_id") and bool(data.get("episode_id"))
            and not internal(doc), "wrong native timeline episode, phase, schema or purpose")
    fps, count, frames = doc.get("fps"), doc.get("frame_count"), seq(doc.get("frames"))
    require(number(fps) and fps > 0 and type(count) is int and count == len(frames) and count > 0,
            "native timeline requires positive fps and one mapping per output frame")
    design = obj(data.get("design"))
    reuse_ref = design.get("native_scene_reuse")
    if "native_scene_reuse" in design:
        read_input(checks, reuse_ref, "native scene reuse schedule", inputs)
    target = obj(design.get("output")).get("fps", design.get("fps", data.get("fps", fps)))
    require(number(target) and abs(target - fps) < 1e-6, "native timeline fps conflicts with the project")
    shots = [obj(s) for s in seq(data.get("shots")) if phase != "sample" or obj(s).get("id") in ids]
    ranges = seq(doc.get("shots"))
    require(bool(ids) and all(isinstance(s, str) and s.strip() for s in ids)
            and len(set(ids)) == len(ids) and ids == [s.get("id") for s in shots]
            and ids == [obj(row).get("shot_id") for row in ranges], "incomplete or reordered native shot list")
    models = {a["id"] for a in seq(data.get("assets"))
              if obj(a).get("kind") == "model_3d" and isinstance(a.get("id"), str)}
    original_subjects, reviewed_scenes, reviewed_scene_hashes = set(), set(), set()
    for ref in seq(obj(data.get("execution")).get("visual_reviews")):
        review = read_input(checks, ref, "3D visual review", inputs)
        packet = read(review)
        plan_path = evidence(review.parent, packet["plan"])
        plan = read(plan_path)
        if plan.get("blend"):
            reviewed_scenes.add(evidence(plan_path.parent, plan["blend"]))
            if isinstance(plan["blend"].get("sha256"), str):
                reviewed_scene_hashes.add(plan["blend"]["sha256"])
        g1_path = evidence(plan_path.parent, plan["g1_episode"])
        frozen = read(g1_path)
        if "native_scene_reuse" in obj(frozen.get("design")):
            require(reuse_ref and evidence(g1_path.parent, frozen["design"]["native_scene_reuse"])
                    == evidence(checks.root, reuse_ref), "frozen scene reuse schedule is missing or changed")
        original_subjects.update(s["id"] for s in seq(frozen.get("shots")) if three_d(obj(s)))
        refreshed = current_g1(plan_path.parent, plan)
        if refreshed:
            inputs[refreshed.relative_to(checks.root).as_posix()] = file_hash(refreshed)
    declared, used = {}, {}
    for source in seq(doc.get("sources")):
        key = obj(source).get("id")
        require(isinstance(key, str) and key.strip() and key not in declared and not internal(source),
                "missing, duplicate or internal native source")
        declared[key] = source
        used[key] = set()
    shared = {a for a in seq(design.get("render_asset_ids")) if isinstance(a, str)}
    pos = 0
    for shot, row in zip(shots, ranges):
        name = shot["id"]
        book = obj(shot.get("shotbook"))
        begin, end = row.get("start_frame"), row.get("end_frame")
        require(type(begin) is int and type(end) is int and begin == pos and begin < end <= count,
                name + " native range has a gap, overlap or invalid bound")
        if phase != "sample":
            for key, index in (("start", begin), ("end", end)):
                require(number(book.get(key)) and abs(book[key] * fps - index) <= 0.500001,
                        name + " native boundaries disagree with shotbook")
        pos = end
        assets = {a for a in seq(shot.get("asset_ids")) if isinstance(a, str)}
        realism = obj(book.get("realism"))
        if not three_d(shot) and not assets.intersection(models):
            check_insert(checks, shot, inputs, original_subjects)
            require(all(p is None for p in frames[begin:end]), name + " insert range must be explicit nulls")
            continue
        require(shot.get("modality") == "controlled_3d" and realism.get("medium") == "three_d"
                and realism.get("renderer") == "three_d_engine" and not internal(book) and not internal(shot),
                name + " needs a controlled 3D subject and actual three_d_engine pictures")
        positions = set()
        for index in range(begin, end):
            pair = frames[index]
            require(isinstance(pair, list) and len(pair) == 2 and isinstance(pair[0], str)
                    and pair[0] in declared and number(pair[1]) and pair[1] >= 0,
                    f"{name} output frame {index} lacks a native Blender position")
            key, at = pair
            require(declared[key].get("asset_id") in (assets | shared),
                    name + " native source is not a model used in this shot")
            used[key].update((math.floor(at), math.ceil(at)))
            positions.add((key, at))
        require(end - begin == 1 or len(positions) > 1, name + " uses a single repeated still")
    require(pos == count and used and all(used.values()), "native timeline has missing or unused sources or frames")
    if "native_scene_reuse" in design:
        import native_scene_reuse as reuse
        reuse.check_cut(reuse.approved(data, checks.root), phase, fps, ranges, frames, declared)
    elif required(data):
        for row in ranges:
            packed = {declared[pair[0]]["asset_id"] for pair in frames[row["start_frame"]:row["end_frame"]]
                      if pair is not None}
            require(len(packed) <= 1, "combined native packs within one shot require a frozen reuse schedule")
    from native_render_sources import load_source
    sources = {}
    for key, source in declared.items():
        if reviewed_scenes:
            model, = [a for a in data["assets"] if a["id"] == source["asset_id"]]
            if str(model.get("file", "")).casefold().endswith(".blend"):
                resolved_model = evidence(checks.root, model)
                require(resolved_model in reviewed_scenes
                        or file_hash(resolved_model) in reviewed_scene_hashes,
                        "native Blender source is not bound to a reviewed packed scene")
        loaded = load_source(checks, source, phase=phase, fps=fps, used_frames=used[key])
        require(loaded["asset_id"] == source["asset_id"] and loaded["input_files"],
                "unbound native model or empty evidence")
        for name, digest in loaded["input_files"].items():
            require(inputs.setdefault(name, digest) == digest, "inconsistent native source evidence")
        sources[key] = loaded
    trace = dict(purpose="review", manifest=spec["manifest"], fps=fps, frame_count=count,
                 shots=ranges, native_frames=sum(p is not None for p in frames))
    return Plan(trace, inputs, frames, sources)


def prepare(checks, phase, ids, *, allow_internal=False):
    spec = declaration(checks.data, phase)
    try:
        if allow_internal and phase == "roughcut" and spec == {"purpose": "internal_diagnostic"}:
            return Plan(spec, {}, [], {})
        if not required(checks.data) and not spec:
            assert_reviewable(checks.data, phase)
            return None
        return check_timeline(checks, phase, ids, spec)
    except (ValueError, OSError, KeyError, AttributeError, TypeError, OverflowError) as exc:
        checks.need(False, f"{phase} picture provenance: {exc}")
        return None


def validate(checks, receipt, phase, output, reference=None):
    """Reconstruct current file bindings and redo the comparison on the exact candidate."""
    before = len(checks.errors)
    plan = prepare(checks, phase, seq(receipt.get("shot_ids")))
    trace = obj(receipt.get("picture_trace"))
    if plan is None:
        checks.need(not trace, phase + " unexpected or stale picture trace")
        return
    checks.need(trace == plan.trace, phase + " receipt needs this exact native timeline and review purpose")
    inputs = obj(receipt.get("input_files"))
    checks.need(all(inputs.get(k) == v for k, v in plan.inputs.items()), phase + " native dependency drift")
    if phase == "sample" and obj(obj(checks.data.get("execution")).get("sample_receipt")) == reference:
        intervals = seq(checks.record("visual_frames.animation").get("shot_intervals"))
        if intervals and obj(checks.record("visual_frames.animation").get("viewing")).get("sha256") == obj(receipt.get("output")).get("sha256"):
            checks.need(len(intervals) == len(plan.trace["shots"]) and all(
                obj(span).get("shot_id") == row["shot_id"] and all(
                    number(span.get(k)) and abs(span[k] * plan.trace["fps"] - row[k + "_frame"]) <= 0.500001
                    for k in ("start", "end")) for span, row in zip(intervals, plan.trace["shots"])),
                "sample review interval does not match native shot boundaries")
    if output is not None and len(checks.errors) == before and obj(receipt.get("output")).get("sha256") == checks.evidence_digest(output):
        try:
            measured = plan.compare(output)
            checks.need(measured == receipt.get("picture_comparison") and bool(measured),
                        phase + " native comparison is missing or differs from decoded output")
        except (OSError, ValueError, TypeError) as exc:
            checks.need(False, phase + " decoded picture mismatch: " + str(exc))
