"""Explicit frame-level reuse of one reviewed native scene in a newly reviewed cut.

The original approval stays local to its packed file. A second G1 records all
of the unchanged bindings, the additive bindings and the permitted spans. No
inference from similar model names, shared story text or matching pixels.
"""
from dataclasses import dataclass
import math
import posixpath
from pathlib import Path

import visual_gate as vg
from scene_context_guard import layer_notes, obj, three_d


def require(ok, why):
    if not ok:
        raise ValueError("native scene reuse: " + why)


def _record(root, ref):
    return vg.read_formal(vg.evidence(root, ref))


def _snapshot(root, ref):
    path = vg.evidence(root, ref)
    packet = vg.read_formal(path)
    plan_path = vg.evidence(path.parent, packet["plan"])
    plan = vg.read_formal(plan_path)
    source = vg.evidence(plan_path.parent, plan["g1_episode"])
    return path, packet, vg.read_formal(source), vg.evidence(plan_path.parent, plan["blend"]), source.parent


def _model(root, data, key, *, old_blend=None):
    rows = [a for a in data["assets"] if a["id"] == key]
    require(len(rows) == 1 and rows[0]["kind"] == "model_3d",
            "one packed 3D asset required for " + key)
    # Only a historical pre-pack snapshot may lack the file digest. Its actual
    # plan and approval still pin the same file and hash as the current G1.
    if old_blend and not rows[0].get("sha256"):
        name = rows[0].get("file")
        if name:
            require(not Path(name).is_absolute() and (root / name).resolve() == old_blend,
                    "provisional path does not match the approved pack")
        return old_blend
    path = vg.evidence(root, rows[0])
    require(path.suffix.lower() == ".blend", "expected a native Blender scene")
    return path


def _bindings(row, allowed):
    """Check the packed model and both environment roles, including full paths."""
    require(row["mode"] == "layered" and row.get("subject_assets", []) == [],
            "only layered 3D shots qualify for packed-scene reuse")
    links = row["asset_bindings"]
    by_asset = {key: {} for key in allowed}
    names = []
    for role in ("model_objects", "plate_layers"):
        require(isinstance(row[role], list) and row[role], "missing model or layer")
        for name in row[role]:
            link = links[name]
            asset, path = link["asset_id"], link["path"]
            require(asset in allowed and isinstance(path, str) and path.strip(),
                    "unknown packed asset or empty scene path")
            path = posixpath.normpath("/" + path.strip().replace("\\", "/").lstrip("/"))
            require((role, path) not in by_asset[asset], "duplicate packed path")
            by_asset[asset][role, path] = name
            names.append(name)
    require(len(names) == len(set(names)) and set(names) == set(links),
            "ambiguous model or environment binding")
    return by_asset


def _layers(previous, current, old, usage):
    """Preserve all existing objects and paths. Only add matching packed aliases."""
    before, after = vg.scene_identity(previous), vg.scene_identity(current)
    require(before[:3] == after[:3] and before[4] == after[4] and before[6:] == after[6:],
            "different episode, route, installation or host")
    a, b = dict(before[3]), dict(after[3])
    prior, active = a.pop("composite_shots"), b.pop("composite_shots")
    # A second pack changes the source description. Evidence is the exact
    # approved pack, collection path and layer role, never that prose alone.
    for meta in (a, b):
        require(isinstance(meta.pop("source"), str), "missing environment origin")
    require(a == b and set(prior) == set(active) == set(usage),
            "background or shot family changed")
    original = {s["id"]: s for s in previous["shots"]}
    require(list(original) == list(usage) and len(original) == len(previous["shots"]),
            "changed shot order or duplicate original shot")
    for sid, assets in usage.items():
        require(three_d(original[sid]) and old in original[sid]["asset_ids"],
                "original shot did not use this model")
        old_row, row = prior[sid], active[sid]
        base = _bindings(old_row, {old})[old]
        mapping = _bindings(row, assets)
        require(old in assets and mapping[old] == base and
                all(set(paths) == set(base) for paths in mapping.values()),
                sid + " changed an original model or environment path")
        require(row["shared_landmarks"] == old_row["shared_landmarks"], sid + " changed landmarks")
        old_depth, depth = dict(old_row["depth_plan"]), dict(row["depth_plan"])
        old_notes, notes = old_depth.pop("layers"), depth.pop("layers")
        require(old_depth == depth and layer_notes(notes, row["plate_layers"])
                and all(notes.get(k) == v for k, v in old_notes.items()),
                sid + " changed the depth plan or failed to describe each additional layer")


@dataclass
class Scope:
    ref: dict
    rules: dict
    usage: dict
    models: dict
    original: tuple
    spans: dict
    digests: dict


def planning(data, root):
    """Validate a proposed schedule without granting permission to render or send."""
    root = Path(root).resolve()
    design = data["design"]
    ref = design["native_scene_reuse"]
    rules = _record(root, ref)
    fps = rules.get("fps")
    require(design["production_route"] == "controlled_3d"
            and rules["kind"] == "native_scene_reuse" and type(rules["schema_version"]) is int
            and rules["schema_version"] == 1 and rules["episode_id"] == data["episode_id"]
            and bool(data["episode_id"]) and type(fps) in (float, int) and math.isfinite(fps)
            and fps > 0 and fps == obj(design.get("output")).get("fps", design.get("fps", fps)), "wrong plan, episode or frame rate")
    old, new = rules["previous_asset_id"], rules["current_asset_id"]
    require(old != new and all(isinstance(k, str) and k.strip() for k in (old, new)),
            "keep two distinct asset IDs")
    models = {k: _model(root, data, k) for k in (old, new)}
    require(vg.digest(models[old]) != vg.digest(models[new]), "packs must be distinct")
    original = _snapshot(root, rules["previous_review"])
    path, packet, previous, blend, prior_root = original
    require("native_scene_reuse" not in previous["design"]
            and blend == models[old] == _model(prior_root, previous, old, old_blend=blend)
            and packet["producer"] == data["brief"]["roles"]["producer"],
            "previous review does not identify this original scene and producer")
    shots = data["shots"]
    usage, by_shot = {}, {}
    cursor = 0
    require(isinstance(rules["spans"], list) and rules["spans"], "missing source spans")
    for span in rules["spans"]:
        sid, key = span["shot_id"], span["asset_id"]
        start, end = span["start_frame"], span["end_frame"]
        lo, hi = span["first_native"], span["last_native"]
        require(all(type(i) is int for i in (start, end, lo, hi)) and
                start == cursor < end and 0 <= lo <= hi and key in models
                and (end - start == 1 or lo < hi),
                "gap, overlap, invalid frame or unknown asset in source spans")
        if sid not in usage:
            usage[sid] = set()
            by_shot[sid] = []
        require(sid == next(reversed(usage)), "interleaved shot spans")
        usage[sid].add(key)
        by_shot[sid].append(span)
        cursor = end
    require(list(usage) == [s["id"] for s in shots] and any(new in v for v in usage.values()),
            "all shots and the new pack must be represented in order")
    for shot in shots:
        sid = shot["id"]
        require(three_d(shot) and shot["modality"] == "controlled_3d" and
                set(shot["asset_ids"]).intersection(models) == usage[sid],
                sid + " shot assets disagree with scheduled native sources")
        book = shot["shotbook"]
        for key, mark in (("start", by_shot[sid][0]["start_frame"]), ("end", by_shot[sid][-1]["end_frame"])):
            require(type(book[key]) in (int, float) and abs(book[key] * fps - mark) <= .500001,
                    sid + " schedule does not match shot time")
    _layers(previous, data, old, usage)
    require(len(packet["shot_ids"]) == len(usage) and set(packet["shot_ids"]) == set(usage)
            and vg.review(path) == packet and vg.digest(path) == rules["previous_review"]["sha256"],
            "the original approval must cover every original shot")
    require(sum(new in used for used in usage.values()) <= 4, "split revisions that exceed the still set")
    return Scope(ref, rules, usage, models, original, by_shot, {})

def check_stills(scope, frames, exports, host_frame=None):
    """A changed shot needs its own still from the fresh pack, not a similar view."""
    new = scope.rules["current_asset_id"]
    changed = {sid for sid, assets in scope.usage.items() if new in assets}
    seen = set()
    for frame in frames:
        sid = frame["shot_id"]
        if frame["role"] == "host":
            if host_frame is None:
                continue
            at = host_frame
        else:
            at = frame["frame"]
            require(type(at) is int and exports.get(at) == frame["sha256"],
                    "bind the actual source number of the inspected still")
        if sid in changed and any(s["asset_id"] == new and s["first_native"] <= at <= s["last_native"]
                                  for s in scope.spans[sid]):
            seen.add(sid)
    require(seen == changed, "review an in-range still of each changed shot from the new pack")


def approved(data, root):
    """No replacement review, partial approval, transitive chain or cross-episode reuse."""
    root = Path(root).resolve()
    scoped = planning(data, root)
    refs = data["execution"]["visual_reviews"]
    prior = scoped.rules["previous_review"]
    require(isinstance(refs, list) and len(refs) == 2
            and sum(vg.evidence(root, r) == scoped.original[0] for r in refs) == 1
            and len({ref["sha256"] for ref in refs}) == 2, "both exact reviews are required")
    for ref in refs:
        historical = ref["sha256"] == prior["sha256"]
        key = scoped.rules["previous_asset_id" if historical else "current_asset_id"]
        path, packet, frozen, blend, model_root = scoped.original if historical else _snapshot(root, ref)
        require(blend == scoped.models[key] == _model(model_root, frozen, key, old_blend=blend if historical else None),
                "packed model, reviewed blend and G1 must agree")
        require(packet["producer"] == data["brief"]["roles"]["producer"]
                and set(packet["shot_ids"]) == set(scoped.usage)
                and len(packet["shot_ids"]) == len(scoped.usage), "review all shots in each family")
        if not historical:
            require(vg.evidence(model_root, frozen["design"]["native_scene_reuse"]) == vg.evidence(root, scoped.ref)
                    and vg.scene_identity(frozen) == vg.scene_identity(data)
                    and _model(model_root, frozen, scoped.rules["previous_asset_id"]) == scoped.models[scoped.rules["previous_asset_id"]],
                    "the current review must approve this exact combined G1 and both packed assets")
            require(vg.review(path) == packet and vg.digest(path) == ref["sha256"],
                    "approval changed while checking the packet")
        scoped.digests[key] = ref["sha256"]
    return scoped


def require_packet(data, root, frozen, digest, asset_id):
    """Re-resolve even a standalone source load against the two current approvals."""
    scoped = approved(data, root)
    require(scoped.digests.get(asset_id) == digest, "native asset uses the wrong review")
    refs = data["execution"]["visual_reviews"]
    ref, = [item for item in refs if item["sha256"] == digest]
    require(_snapshot(Path(root).resolve(), ref)[2] == frozen, "source G1 mismatch")


def check_cut(scope, phase, fps, ranges, frames, sources):
    """Check every output position and both neighbors at a fractional source position."""
    require(fps == scope.rules["fps"], "scheduled and rendered frame rates differ")
    for row in ranges:
        sid, start, end = row["shot_id"], row["start_frame"], row["end_frame"]
        spans = scope.spans[sid]
        a, b = spans[0]["start_frame"], spans[-1]["end_frame"]
        base = row.get("timeline_start_frame") if phase == "sample" else start
        require(type(base) is int and a <= base and base + end - start <= b
                and (phase == "sample" or (start, end) == (a, b)),
                sid + " supply the exact approved output interval, including the sample offset")
        idx = 0
        positions = {}
        for i in range(start, end):
            at = base + i - start
            while spans[idx]["end_frame"] <= at:
                idx += 1
            span = spans[idx]
            key, n = frames[i]
            positions.setdefault(idx, []).append(n)
            src = sources[key]
            asset = span["asset_id"]
            require(src["asset_id"] == asset and src.get("visual_review_sha256") == scope.digests[asset]
                    and span["first_native"] <= math.floor(n) <= math.ceil(n) <= span["last_native"],
                    f"{sid} frame {i} is outside the approved native pack, range or review")
        for values in positions.values():
            require(len(values) == 1 or len(set(values)) > 1,
                    sid + " contains a repeated still inside a native span")
