#!/usr/bin/env python3
"""Run a project renderer only after phase-appropriate checks. No quality approval."""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import picture_guard
import evidence_scope
from video_storage import LOCAL_CONFIG
from episode_reference_guard import permission_refs, validate_project_references
from scene_context_guard import (downgrade_refs, frame_refs, guarded_visual_sample, sample_required, hybrid_choice, marker_asset_ids,
                                 MODEL_KINDS, sources, three_d, validate_scene_context)

LIMITS = "Records and execution checks do not prove actual viewing, taste, hearing, science or authorization. A rendered candidate remains unreviewed."
SKILL_ROOT = Path(__file__).resolve().parents[1]
IGNORED = {"__pycache__", ".git", ".pytest_cache", "tests", "references"}
IGNORED_FILES = {"README.md", "AGENTS.md"}


def obj(x):
    return x if isinstance(x, dict) else {}


def seq(x):
    return x if isinstance(x, list) else []


def digest(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def file_hash(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def meaningful(x):
    return isinstance(x, str) and x.strip().casefold() not in {"", "pass", "ok", "todo", "pending", "tbd", "none", "unknown", "n/a", "通过", "待审", "待验", "未验", "待补", "无"}


def stamp(x):
    try:
        d = datetime.fromisoformat(str(x).replace("Z", "+00:00"))
        return d if d.utcoffset() is not None and d <= datetime.now(timezone.utc) else None
    except ValueError:
        return None


def skill_snapshot(root=SKILL_ROOT):
    root = Path(root).resolve()
    files = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if rel == LOCAL_CONFIG or any(part in IGNORED for part in rel.parts) or rel.as_posix() in IGNORED_FILES or p.suffix == ".pyc":
            continue
        if p.is_symlink():
            raise ValueError("Skill lock does not accept symlinks: " + str(rel))
        if p.is_file():
            files[rel.as_posix()] = file_hash(p)
    return {"version": json.loads((root / "config/series-profile.json").read_text(encoding="utf-8"))["version"],
            "files": files, "tree_sha256": digest(files)}


def make_lock(path, root=SKILL_ROOT):
    if Path(path).resolve().is_relative_to(Path(root).resolve()):
        raise ValueError("Skill lock belongs in the private episode directory, outside the installed Skill")
    record = {"schema_version": 1, "kind": "production_skill_lock", "created_at": now(), **skill_snapshot(root)}
    with Path(path).open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2); f.write("\n")
    return record


def read_record(checks, ref, label):
    p = checks.evidence(ref, label)
    if p is not None:
        try:
            return evidence_scope.read_formal(p, ref)
        except (OSError, ValueError) as exc:
            checks.need(False, label + " unreadable or ineligible: " + str(exc))
    return {}


def _parse_semver(version):
    if not isinstance(version, str):
        return None
    parts = version.strip().split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)


def _is_valid_legacy_lock(record, actual):
    """True only for a self-consistent frozen lock from a strictly older Skill version."""
    if (record.get("kind") != "production_skill_lock"
            or type(record.get("schema_version")) is not int
            or record["schema_version"] != 1
            or stamp(record.get("created_at")) is None):
        return False
    files = record.get("files")
    if not isinstance(files, dict) or not files or record.get("tree_sha256") != digest(files):
        return False
    rec_ver = _parse_semver(record.get("version"))
    cur_ver = _parse_semver(actual.get("version"))
    return rec_ver is not None and cur_ver is not None and rec_ver < cur_ver


def check_lock(checks):
    record = read_record(checks, obj(checks.data.get("execution")).get("skill_lock"), "execution Skill lock")
    actual = skill_snapshot()
    checks.need(record.get("kind") == "production_skill_lock" and type(record.get("schema_version")) is int
                and record["schema_version"] == 1
                and stamp(record.get("created_at")) is not None, "execution valid generated Skill lock required")
    if all(record.get(k) == v for k, v in actual.items()):
        return record
    if _is_valid_legacy_lock(record, actual):
        if hasattr(checks, "warn"):
            checks.warn(
                f"legacy Skill lock {record.get('version')} ({str(record.get('tree_sha256'))[:12]}) preserved "
                f"as provenance only. Current checks use Skill {actual.get('version')} ({actual['tree_sha256'][:12]})"
            )
        return record
    checks.need(False, "execution installed Skill differs from locked version/hash; explicitly migrate before rendering")
    return record


def input_asset_ids(data, shot_ids):
    required = set()
    for row in seq(data.get("shots")):
        if obj(row).get("id") in shot_ids:
            required.update(x for x in seq(obj(row).get("asset_ids")) if isinstance(x, str))
    narration = obj(data.get("narration")); design = obj(data.get("design"))
    required.update(x for x in (narration.get("asset_id"), design.get("font_asset_id")) if isinstance(x, str) and x)
    required.update(x for x in seq(design.get("render_asset_ids")) if isinstance(x, str))
    return required


def input_snapshot(checks, shot_ids, phase=None):
    """Declared actual dependencies only, not every unused candidate in the library."""
    data = checks.data; refs = []
    if phase in ("sample", "full"):
        for ref in seq(obj(data.get("execution")).get("visual_reviews")):
            refs.append((obj(ref), "3D visual review"))
    refs += [(ref, "environment downgrade") for ref in seq(downgrade_refs(data))]
    required = input_asset_ids(data, shot_ids)
    assets = [obj(a) for a in seq(data.get("assets")) if obj(a).get("id") in required]
    ids = [a.get("id") for a in assets]
    checks.need(set(ids) == required and len(ids) == len(set(ids)), "execution selected input asset IDs missing/ambiguous")
    for asset in assets:
        refs.append((asset, "asset " + str(asset.get("id"))))
    narration = obj(data.get("narration")); design = obj(data.get("design"))
    def blank_plan_slot(*keys):
        # Empty pending template fields aren't media. A partial reference is.
        return (phase in ("sample", "roughcut") and narration.get("status") == "pending"
                and all(narration.get(key) in (None, "") for key in keys))

    if "script_file" in narration and not blank_plan_slot("script_file", "script_sha256"):
        refs.append(({"file": narration.get("script_file"), "sha256": narration.get("script_sha256")}, "narration script"))
    if "audio_sha256" in narration and not blank_plan_slot("asset_id", "audio_sha256"):
        audio = next((a for a in assets if a.get("id") == narration.get("asset_id")), {})
        refs.append(({"file": audio.get("file"), "sha256": narration.get("audio_sha256")}, "narration audio"))
    if design.get("board_reference"):
        refs.append(({"file": design.get("board_reference"), "sha256": design.get("board_sha256")}, "design board"))
    execution = obj(data.get("execution")); baseline = obj(design.get("approved_film_reference"))
    refs += [(execution.get(k), k) for k in ("entrypoint", "skill_lock")]
    refs += [(ref, "prior episode permission") for ref in seq(permission_refs(data))]
    if phase in ("sample", "full"):
        refs.extend(frame_refs(data))
    if phase == "roughcut":
        pass
    elif baseline.get("kind") == "initial_style_reference":
        refs.append((baseline.get("reference"), "initial style reference"))
    else:
        refs += [(baseline.get(k), "baseline " + k) for k in ("approval_evidence", "viewing")]
    refs += [(obj(frame).get("image"), "baseline visual frame") for frame in seq(obj(baseline.get("viewing")).get("frames"))]
    from realism_guard import references as realism_references
    if phase != "roughcut":
        refs += list(realism_references(data, shot_ids))
    from origin_guard import references as origin_references
    refs += list(origin_references(data, shot_ids))
    snapshot = {}
    for reference, label in refs:
        path = checks.evidence(reference, "execution input " + label)
        if path is not None:
            snapshot[path.relative_to(checks.root).as_posix()] = file_hash(path)
    return snapshot


def design_context(data, shot_ids):
    """Freeze render inputs, excluding later review declarations and output hashes."""
    shots = []
    for row in seq(data.get("shots")):
        if obj(row).get("id") not in shot_ids:
            continue
        row = dict(row)
        row["shotbook"] = {k: v for k, v in obj(row.get("shotbook")).items()
                           if k not in {"status", "keyframe_review", "render_file", "render_sha256"}}
        shots.append(row)
    result = {k: data.get(k) for k in ("episode_id", "topic", "scope", "origin_contract", "assets", "narration", "design", "presentation_text")}
    from origin_guard import context_assets as origin_assets
    result["origin_assets"] = origin_assets(data, shot_ids)
    result["assets"] = [{k: v for k, v in obj(a).items() if k not in {"catalog", "rights", "observation"}} for a in seq(data.get("assets")) if obj(a).get("id") in input_asset_ids(data, shot_ids)]
    design = {k: v for k, v in obj(data.get("design")).items() if k not in {"approval", "actual_deviations"}}
    design["keyframe_scales"] = {name: {k: v for k, v in obj(frame).items() if k not in {"status", "note", "evidence", "reviewer", "reviewed_at"}} for name, frame in obj(design.get("keyframe_scales")).items()}
    baseline = dict(obj(design.get("approved_film_reference")))
    baseline["viewing"] = {k: obj(baseline.get("viewing")).get(k) for k in ("file", "sha256")}
    design["approved_film_reference"] = baseline
    result["design"] = design
    result["scope"] = {k: v for k, v in obj(result["scope"]).items() if k != "publication_ready"}
    result["topic_selection_sha256"] = selection_context_sha256(data)
    result.update(shots=shots, entrypoint=obj(data.get("execution")).get("entrypoint"),
                  skill_lock=obj(data.get("execution")).get("skill_lock"))
    return digest(result)


def selected_design(checks, shot_ids):
    rows = seq(checks.data.get("shots")); ids = [obj(r).get("id") for r in rows]
    checks.need(bool(ids) and all(meaningful(i) for i in ids) and len(set(i for i in ids if isinstance(i, str))) == len(ids), "execution unique shot IDs required")
    checks.need(bool(shot_ids) and all(isinstance(i, str) for i in shot_ids) and len(set(i for i in shot_ids if isinstance(i, str))) == len(shot_ids) and shot_ids == [i for i in ids if i in shot_ids], "execution explicit valid shot selection required")
    for row in rows:
        row = obj(row)
        if row.get("id") not in shot_ids:
            continue
        book = obj(row.get("shotbook"))
        for field in ("claim_support", "subject", "action", "attention_target", "viewer_takeaway"):
            checks.need(meaningful(book.get(field)), "execution shot " + str(row.get("id")) + " design missing " + field)


def roughcut_plan_context(data):
    """G2 inputs without its eventual output, and without later art refinements."""
    from stage_checks import context_sha256
    snapshot = copy.deepcopy(data)
    snapshot.setdefault('qa', {}).setdefault('shotbook', {}).pop('viewing', None)
    return context_sha256(snapshot, 'G2')


def render_receipt(checks, reference, phase):
    """The same production contract applies at handoff, G2, expansion and delivery."""
    label = "execution roughcut receipt" if phase == "roughcut" else "execution " + phase + " render receipt"
    try:
        picture_guard.assert_reviewable(checks.data, phase)
    except ValueError as exc:
        checks.need(False, label + ": " + str(exc))
    r = read_record(checks, reference, label)
    checks.need(r.get("kind") == "guarded_render_receipt"
                and type(r.get("schema_version")) is int and r["schema_version"] == 1
                and r.get("phase") == phase and r.get("result") == "rendered_unreviewed"
                and type(r.get("returncode")) is int and r["returncode"] == 0
                and r.get("preflight_errors") == [] and r.get("dry_run", False) is False
                and r.get("output_checks", []) == [] and not r.get("error"),
                "execution successful actual " + phase + " invocation receipt required")
    return r


def validate_roughcut_execution(checks):
    """New execution contract binds actual G2 output, not G3's refined design."""
    execution = obj(checks.data.get('execution'))
    version = execution.get('contract_version', 1)
    checks.need(type(version) is int and version in (1, 2), 'execution unsupported contract version')
    checks.need(not evidence_scope.blocked(checks.record('shotbook')), 'execution ineligible G2 review')
    if (version == 1 and 'roughcut_receipt' not in execution and not picture_guard.required(checks.data)
            and not picture_guard.declaration(checks.data, 'roughcut')):
        try:
            picture_guard.assert_reviewable(checks.data, 'roughcut')
        except ValueError as exc:
            checks.need(False, str(exc))
        return  # Preserve unmodified historical records; do not fabricate old calls.
    r = render_receipt(checks, execution.get('roughcut_receipt'), 'roughcut')
    checks.need(r.get('shot_ids') == [obj(s).get('id') for s in seq(checks.data.get('shots'))], 'execution roughcut must cover all planned shots')
    checks.need(r.get('roughcut_plan_sha256') == roughcut_plan_context(checks.data), 'execution roughcut G2 plan changed; review a new matching roughcut')
    lock = read_record(checks, execution.get('skill_lock'), 'execution roughcut Skill lock')
    actual_snap = skill_snapshot()
    if r.get('skill_tree_sha256') != actual_snap['tree_sha256']:
        if _is_valid_legacy_lock(lock, actual_snap) and r.get('skill_tree_sha256') == lock.get('tree_sha256'):
            if hasattr(checks, 'warn'):
                checks.warn(f"execution roughcut bound to legacy Skill lock {lock.get('version')} ({str(lock.get('tree_sha256'))[:12]}); preserved without re-rendering")
        else:
            checks.need(False, 'execution roughcut uses a different frozen Skill; migrate explicitly')
    view = obj(checks.record('shotbook').get('viewing'))
    checks.need(obj(r.get('output')) == {k:view.get(k) for k in ('file','sha256')}, 'execution G2 viewing must bind actual roughcut output')
    output = checks.evidence(r.get('output'), 'execution roughcut output')
    picture_guard.validate(checks, r, 'roughcut', output)
    locked, start, end, reviewed = [stamp(v) for v in (lock.get('created_at'), r.get('started_at'), r.get('completed_at'), view.get('reviewed_at'))]
    checks.need(bool(locked and start and end and reviewed and locked <= start <= end <= reviewed), 'execution roughcut must be reviewed after actual execution with prior lock')


def check_baseline(checks):
    baseline = obj(obj(checks.data.get("design")).get("approved_film_reference"))
    if baseline.get("kind") == "initial_style_reference":
        from cover_guard import image_size
        image_size(checks, baseline.get("reference"), "execution initial style reference")
        checks.need(baseline.get("actually_opened") is True, "execution initial reference must actually be viewed")
        for key in ("selection_reason", "applicable_style", "observation", "reviewer"):
            checks.need(meaningful(baseline.get(key)), "execution initial reference " + key + " required")
        checks.need(stamp(baseline.get("reviewed_at")) is not None, "execution initial reference actual review timestamp required")
        return obj(baseline.get("reference")).get("sha256")
    checks.need(baseline.get("kind") == "approved_finished_film", "execution approved actual finished-film baseline required, not generic stills")
    checks.need(meaningful(baseline.get("approval_reference")) and meaningful(baseline.get("applicable_style")), "execution traceable baseline approval and applicable style required")
    checks.evidence(baseline.get("approval_evidence"), "execution baseline approval evidence")
    view = obj(baseline.get("viewing"))
    if view.get("method") == "frame_samples":
        # A finite visual reference may guide a candidate. It is never evidence
        # of motion/hearing or a replacement for G3/full-episode playback.
        from cover_guard import image_size
        path = checks.evidence(view, "execution approved baseline")
        duration = checks.duration(path, require_audio=False) if path else None
        checks.need(view.get("scope") == "approved_film_visual_reference" and view.get("purpose") == "appearance_only",
                    "execution finite baseline reference must be appearance-only scoped")
        checks.need(view.get("watched") is True and view.get("heard") is False
                    and view.get("playback_speed") is None and view.get("ranges") == [],
                    "execution frame samples require honest visual-only, not listening/continuous playback declarations")
        for field in ("reviewer", "capability", "reviewed_at", "note"):
            checks.need(meaningful(view.get(field)), "execution baseline visual " + field + " required")
        number = lambda value: isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        checks.need(number(duration) and number(view.get("duration")) and abs(view["duration"] - duration) < .05,
                    "execution baseline duration must match actual finished film")
        frames = seq(view.get("frames"))
        checks.need(bool(frames), "execution baseline actual visual frame observations required")
        for frame in frames:
            frame = obj(frame); at = frame.get("time")
            checks.need(number(at) and number(duration) and 0 <= at < duration,
                        "execution baseline frame time outside actual film")
            checks.need(frame.get("source_sha256") == view.get("sha256") and frame.get("actually_opened") is True
                        and meaningful(frame.get("observation")), "execution baseline frame must bind source and actual visual observation")
            image_size(checks, frame.get("image"), "execution baseline visual frame")
    else:
        view = checks.viewing(view, "execution approved baseline", "approved_film")
    checks.need(baseline.get("approved_media_sha256") == view.get("sha256"), "execution baseline approval must bind actual film")
    checks.need(stamp(view.get("reviewed_at")) is not None, "execution baseline viewing timestamp invalid/future")
    return view.get("sha256")


def composite_input_refs(data, ids):
    plan = obj(obj(hybrid_choice(data)).get("composite_shots"))
    used = marker_asset_ids(data, ids)
    used.update(aid for sid, row in plan.items() if sid in ids
                for _, aid, _ in sources(obj(row)) if isinstance(aid, str))
    # A pre-rendered pass does not replace its native inputs or their import evidence.
    from origin_guard import model_evidence
    assets = {a["id"]: a for a in seq(data.get("assets")) if isinstance(obj(a).get("id"), str)}
    used.update(aid for shot in seq(data.get("shots")) if obj(shot).get("id") in ids and three_d(shot)
                for aid in seq(shot.get("asset_ids")) if isinstance(aid, str) and obj(assets.get(aid)).get("kind") in MODEL_KINDS)
    pending = list(used)
    while pending:
        asset = obj(assets.get(pending.pop()))
        if asset.get("kind") not in MODEL_KINDS:
            continue
        for raw in seq(obj(asset.get("origin")).get("inputs")):
            aid = obj(raw).get("asset_id")
            if isinstance(aid, str) and aid not in used and obj(assets.get(aid)).get("kind") in MODEL_KINDS:
                pending.append(aid)
                used.add(aid)
    for aid in sorted(used):
        asset = obj(assets.get(aid))
        origin = obj(asset.get("origin"))
        refs = [asset]
        refs.extend(ref for ref, _ in model_evidence(asset))
        if origin.get("method") == "procedural_3d":
            refs.extend((origin.get("entrypoint"), origin.get("design")))
        for ref in refs:
            yield aid, ref


def validate_receipt(checks, reference, phase):
    r = render_receipt(checks, reference, phase)
    ids = seq(r.get("shot_ids")); selected_design(checks, ids)
    checks.need(r.get("design_sha256") == design_context(checks.data, ids), "execution stale " + phase + " design/renderer/baseline binding")
    lock = read_record(checks, obj(checks.data.get("execution")).get("skill_lock"), "execution Skill lock")
    actual_snap = skill_snapshot()
    if r.get("skill_tree_sha256") != actual_snap["tree_sha256"]:
        if _is_valid_legacy_lock(lock, actual_snap) and r.get("skill_tree_sha256") == lock.get("tree_sha256"):
            if hasattr(checks, "warn"):
                checks.warn(f"execution {phase} receipt bound to legacy Skill lock {lock.get('version')} ({str(lock.get('tree_sha256'))[:12]}); preserved")
        else:
            checks.need(False, "execution stale " + phase + " Skill binding")
    start, end = stamp(r.get("started_at")), stamp(r.get("completed_at"))
    locked = stamp(lock.get("created_at"))
    checks.need(bool(start and end and locked and locked <= start <= end), "execution lock and design receipt must precede actual rendering; do not backfill history")
    output = checks.evidence(r.get("output"), "execution " + phase + " actual output")
    picture_guard.validate(checks, r, phase, output, reference)
    inputs = obj(r.get("input_files"))
    if phase in ("sample", "full"):
        for ref in seq(obj(checks.data.get("execution")).get("visual_reviews")):
            path = checks.evidence(ref, "3D visual review")
            if path is not None:
                name = path.relative_to(checks.root).as_posix()
                checks.need(inputs.get(name) == obj(ref).get("sha256"), "execution stale visual review " + name)
    for ref in seq(downgrade_refs(checks.data)):
        path = checks.evidence(ref, "environment downgrade")
        if path is not None and path.is_relative_to(checks.root):
            checks.need(inputs.get(path.relative_to(checks.root).as_posix()) == obj(ref).get("sha256"),
                        "execution " + phase + " missing current environment downgrade")
    for aid, ref in composite_input_refs(checks.data, ids):
        path = checks.evidence(ref, "execution composite asset " + aid)
        if path is not None and checks.need(path.is_relative_to(checks.root),
                                            "execution composite input must remain inside episode"):
            name = path.relative_to(checks.root).as_posix()
            checks.need(name in inputs and inputs[name] == ref.get("sha256"),
                        f"execution {phase} receipt missing current composite input {name}")
    return r


def validate_sample_execution(c, baseline_hash):
    """Use the same ordered, current sample receipt at expansion and final review."""
    data = c.data
    r = validate_receipt(c, obj(data.get("execution")).get("sample_receipt"), "sample")
    review = c.record("visual_frames.animation")
    c.need(not evidence_scope.blocked(review), "execution ineligible sample review")
    if guarded_visual_sample(data):
        c.need(review.get("next_action") == "expand", "execution visual sample needs explicit expansion")
        reviewed_shot_ids = [obj(row).get("shot_id") for row in seq(review.get("shot_intervals"))]
        c.need(reviewed_shot_ids == r.get("shot_ids"),
               "execution visual sample timeline must match the guarded render receipt shot order")
    viewed, rendered = stamp(obj(review.get("viewing")).get("reviewed_at")), stamp(r.get("completed_at"))
    c.need(bool(viewed and rendered and rendered <= viewed), "execution sample must actually be viewed after its render completed")
    c.need(obj(r.get("output")) == {k: obj(review.get("viewing")).get(k) for k in ("file", "sha256")}, "execution reviewed sample must be the guarded render output")
    compare = obj(review.get("style_comparison"))
    c.need(compare.get("status") == "pass" and compare.get("baseline_sha256") == baseline_hash
           and compare.get("sample_sha256") == obj(r.get("output")).get("sha256")
           and compare.get("actually_compared") is True and meaningful(compare.get("observation")), "execution actual same-style sample comparison missing/failed")


from topic_selection_guard import validate_topic_selection, selection_context_sha256


def preflight(data, root, phase, shot_ids):
    from stage_checks import Checks, check_stage, output_target, validate_ready_voice_source
    c = Checks(data, root)
    c.need(not evidence_scope.experimental(data), "experimental material cannot enter production preflight")
    from story_gate import require
    narration = obj(data.get("narration"))
    try:
        script = (Path(root) / str(narration.get("script_file") or "")).resolve()
        if not script.is_relative_to(Path(root).resolve()):
            raise ValueError("STORY BLOCKED: script outside episode")
        digest = require(script)
        c.need(digest == narration.get("script_sha256"), "STORY BLOCKED: episode script hash mismatch")
    except ValueError as exc:
        c.errors.append(str(exc))
    c.need(phase in ("roughcut", "sample", "full"), "execution phase must be roughcut, sample or full")
    picture = picture_guard.prepare(c, phase, shot_ids, allow_internal=True)
    native_roughcut = phase == "roughcut" and picture is not None and bool(picture.frames)
    if phase == "sample":
        from feedback_guard import validate_sample_retry
        try:
            validate_sample_retry(c)
        except (ValueError, TypeError, OSError, KeyError) as exc:
            c.need(False, "sample review history or feedback invalid: " + str(exc))
    if phase == "sample" or native_roughcut:
        from visual_gate import episode as visual_evidence
        visual_evidence(c)
        validate_ready_voice_source(c)
    if phase in ("sample", "full"):
        output_target(data, c.need, "execution " + phase + " output")
    validate_topic_selection(c)
    validate_project_references(c)
    validate_scene_context(c, inspect_frames=phase in ("sample", "full"),
                           phase="episode" if phase == "full" else "sample", shot_ids=shot_ids)
    from label_permission_guard import validate_three_d_frame_text
    for item in seq(obj(data.get('presentation_text')).get('items')):
        validate_three_d_frame_text(c, obj(item), shot_ids)
    from realism_guard import validate_realism
    check_lock(c); selected_design(c, shot_ids)
    if phase == "roughcut":
        c.need(shot_ids == [obj(s).get("id") for s in seq(data.get("shots"))], "roughcut must cover the whole planned episode in order")
        c.errors.extend(check_stage(data, root, "G1"))
        if native_roughcut:
            validate_realism(c, shot_ids, phase)
        baseline_hash = None  # Technical placeholders are not a style approval.
    else:
        validate_realism(c, shot_ids, phase)
        baseline_hash = check_baseline(c)
    input_snapshot(c, shot_ids, phase)
    from origin_guard import validate_origin
    validate_origin(c, shot_ids, final=phase == "full")
    from connection_guard import plans as connection_plans
    connection_plans(c, shot_ids)
    entry = c.evidence(obj(data.get("execution")).get("entrypoint"), "execution renderer entrypoint")
    c.need(entry is not None and entry.suffix == ".py", "execution project Python adapter required")
    if phase == "full":
        c.need(shot_ids == [obj(s).get("id") for s in seq(data.get("shots"))], "execution full render must include every designed shot in order")
        required = sample_required(data)
        if required:
            c.need(c.record("visual_frames.animation").get("next_action") == "expand", "execution full render requires explicit expansion after sample review")
        c.expansion_failures(True)
        c.errors.extend(check_stage(data, root, "G3"))
        for key in ("technical", "audio", "narration"):
            c.need(c.record(key).get("status") not in ("fail", "failed", "blocked", "needs_changes"), "execution known " + key + " failure blocks expansion")
        if required and not guarded_visual_sample(data):  # Guarded receipts are checked in G3.
            validate_sample_execution(c, baseline_hash)
    return c.errors


def validate_final_execution(checks):
    """G5-G7 reuse their full playback records; keep three results separate."""
    validate_scene_context(checks, inspect_frames=True, phase="episode")
    from realism_guard import validate_realism
    validate_realism(checks, [obj(s).get('id') for s in seq(checks.data.get('shots'))], 'full')
    from origin_guard import validate_origin
    validate_origin(checks, [obj(s).get("id") for s in seq(checks.data.get("shots"))], final=True)
    check_lock(checks)
    r = validate_receipt(checks, obj(checks.data.get("execution")).get("full_receipt"), "full")
    if guarded_visual_sample(checks.data):
        checks.need(r.get("sample_receipt") == obj(checks.data.get("execution")).get("sample_receipt"),
                    "execution full render used a different guarded sample receipt")
        start = stamp(r.get("started_at"))
        viewed = stamp(obj(checks.record("visual_frames.animation").get("viewing")).get("reviewed_at"))
        checks.need(bool(start and viewed and viewed <= start), "execution sample review must precede full rendering")
    checks.need(r.get("shot_ids") == [obj(s).get("id") for s in seq(checks.data.get("shots"))], "execution final receipt must cover the complete episode")
    checks.need(obj(r.get("output")) == {"file": obj(checks.data.get("deliverables")).get("video"), "sha256": obj(checks.qa.get("reviewed_sha256")).get("video")}, "execution final review must bind guarded full render output")
    producer = obj(obj(checks.data.get("brief")).get("roles")).get("producer")
    checks.need(meaningful(producer), "execution producer identity required")
    for key in ("technical", "visual_frames", "audio"):
        rec = checks.record(key)
        status_ok = rec.get("status") in ("pass", "passed")
        if not status_ok and rec.get("status") in (None, "", "pending"):
            if key == "visual_frames" and obj(rec.get("viewing")).get("status") in ("pass", "passed"):
                status_ok = True
            elif key == "audio" and any(obj(v).get("status") in ("pass", "passed") for v in obj(rec.get("listening")).values()):
                status_ok = True
        checks.need(not evidence_scope.blocked(rec) and status_ok, "execution separate " + key + " result must pass; technical checks cannot certify aesthetics/hearing")
    records = [checks.record("visual_frames").get("viewing")]
    records += list(obj(checks.record("audio").get("listening")).values())
    for raw in records:
        record = obj(raw); reviewer = record.get("reviewer")
        checks.need(meaningful(reviewer) and isinstance(producer, str) and reviewer.strip().casefold() != producer.strip().casefold(), "execution independent full-film visual/listening reviewer must differ from producer")
        reviewed, rendered = stamp(record.get("reviewed_at")), stamp(r.get("completed_at"))
        checks.need(bool(reviewed and rendered and rendered <= reviewed), "execution complete viewing/listening must occur after rendering")


def safe_new(root, name):
    p = (root / name).resolve()
    if Path(name).is_absolute() or not p.is_relative_to(root) or p.exists() or (root / name).is_symlink():
        raise ValueError("new output/receipt must be unused and inside episode directory: " + name)
    return p


def run_render(episode, phase, shot_ids, output, receipt):
    from stage_checks import Checks
    episode = Path(episode).resolve(); root = episode.parent
    raw = episode.read_bytes(); data = evidence_scope.parse(raw)
    if not isinstance(data, dict):
        raise ValueError("episode must be an object")
    out = safe_new(root, output); rec = safe_new(root, receipt)
    if out == rec:
        raise ValueError("output and receipt must differ")
    errors = preflight(data, root, phase, shot_ids)
    input_checks = Checks(data, root)
    inputs = input_snapshot(input_checks, shot_ids, phase)
    picture = picture_guard.prepare(input_checks, phase, shot_ids, allow_internal=True)
    if picture:
        inputs.update(picture.inputs)
    errors.extend(e for e in input_checks.errors if e not in errors)
    entry = (root / obj(obj(data.get("execution")).get("entrypoint")).get("file", "")).resolve()
    command = [sys.executable, str(entry), "--episode", str(episode), "--phase", phase,
               "--shot-ids", ",".join(shot_ids), "--output", str(out)]
    record = {"schema_version": 1, "kind": "guarded_render_receipt", "phase": phase,
              "shot_ids": shot_ids, "started_at": now(), "completed_at": None,
              "episode_sha256": hashlib.sha256(raw).hexdigest(), "design_sha256": design_context(data, shot_ids),
              "skill_tree_sha256": skill_snapshot()["tree_sha256"], "command": command,
              "input_files": inputs, "preflight_errors": errors, "returncode": None, "result": "blocked" if errors else "started",
              "limits": LIMITS}
    if picture:
        record["picture_trace"] = picture.trace
    if phase == 'full' and guarded_visual_sample(data):
        record['sample_receipt'] = obj(data.get('execution')).get('sample_receipt')
    if phase == 'roughcut':
        record['roughcut_plan_sha256'] = roughcut_plan_context(data)
    # Persist the real pre-render design/version snapshot BEFORE invoking the
    # renderer. A crash leaves started, never a successful or reviewed receipt.
    with rec.open("x", encoding="utf-8") as f:
        def save():
            f.seek(0); json.dump(record, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n"); f.truncate(); f.flush(); os.fsync(f.fileno())
        save()
        if errors:
            return 1, record
        if file_hash(episode) != record["episode_sha256"]:
            record.update(result="input_changed", completed_at=now()); save(); return 2, record
        # Recheck all evidence just before the command, not merely an old report.
        errors = preflight(data, root, phase, shot_ids)
        if errors:
            record.update(result="blocked", preflight_errors=errors, completed_at=now()); save(); return 1, record
        try:
            result = subprocess.run(command, cwd=root, check=False)
            record.update(returncode=result.returncode, completed_at=now(), result="render_failed")
            if result.returncode == 0 and out.is_file() and not out.is_symlink():
                probe = Checks(data, root); probe.duration(out, formal_output=phase in ("sample", "full"), label="execution " + phase + " output")
                current = input_snapshot(probe, shot_ids, phase)
                current_picture = picture_guard.prepare(probe, phase, shot_ids, allow_internal=True)
                output_hash = file_hash(out)
                if current_picture:
                    current.update(current_picture.inputs)
                    if current_picture.frames and not probe.errors:
                        record["picture_comparison"] = current_picture.compare(out)
                        probe.need(bool(record["picture_comparison"]), "empty native picture comparison")
                        probe.need(file_hash(out) == output_hash, "output changed during picture verification")
                if current != inputs:
                    probe.errors.append("actual render input bytes changed during invocation")
                if file_hash(episode) != record["episode_sha256"] or skill_snapshot()["tree_sha256"] != record["skill_tree_sha256"]:
                    probe.errors.append("render inputs changed during invocation")
                if file_hash(entry) != obj(obj(data.get("execution")).get("entrypoint")).get("sha256"):
                    probe.errors.append("renderer changed during invocation")
                record["output_checks"] = probe.errors
                if not probe.errors:
                    state = "rendered_internal_only" if picture and not picture.frames else "rendered_unreviewed"
                    record.update(result=state, output={"file": output, "sha256": output_hash})
            save()
        except (OSError, ValueError) as exc:
            record.update(result="render_failed", error=str(exc), completed_at=now()); save()
        return (0 if record["result"] in ("rendered_unreviewed", "rendered_internal_only") else 2), record


def present_candidate(episode, phase):
    """Print the only shareable bytes. No rendering, distribution or quality approval."""
    from stage_checks import Checks
    episode = Path(episode).resolve()
    data = evidence_scope.parse(episode.read_bytes())
    if not isinstance(data, dict) or phase not in ("roughcut", "sample", "full"):
        raise ValueError("invalid episode or review phase")
    c = Checks(data, episode.parent)
    picture_guard.assert_reviewable(data, phase)
    check_lock(c)
    reference = obj(data.get("execution")).get(phase + "_receipt")
    r = validate_receipt(c, reference, phase)
    ids = seq(r.get("shot_ids"))
    if phase != "sample":
        c.need(ids == [obj(s).get("id") for s in seq(data.get("shots"))], "all designed shots required")
    if phase == "roughcut":
        c.need(r.get("roughcut_plan_sha256") == roughcut_plan_context(data), "stale roughcut plan")
    if not c.errors:
        c.errors.extend(preflight(data, c.root, phase, ids))
        actual_inputs = input_snapshot(c, ids, phase)
        c.need(all(obj(r.get("input_files")).get(k) == v for k, v in actual_inputs.items()),
               "creator review requires all current render inputs")
    if c.errors:
        raise ValueError(" / ".join(dict.fromkeys(c.errors)))
    return dict(result="eligible_for_review_only", phase=phase, output=r["output"],
                receipt=reference, limits=LIMITS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    lock = sub.add_parser("lock"); lock.add_argument("output", type=Path)
    run = sub.add_parser("run"); run.add_argument("episode", type=Path)
    run.add_argument("--phase", choices=("roughcut", "sample", "full"), required=True)
    run.add_argument("--shot-ids", required=True, help="ordered comma-separated shot IDs; adapter must honor this scope")
    run.add_argument("--output", required=True, help="new episode-relative audiovisual output")
    run.add_argument("--receipt", required=True, help="new episode-relative execution receipt")
    present = sub.add_parser("present", help="Check the exact candidate before sharing it with the creator")
    present.add_argument("episode", type=Path)
    present.add_argument("--phase", choices=("roughcut", "sample", "full"), required=True)
    args = parser.parse_args()
    try:
        from global_skill import require_global_runtime
        require_global_runtime(SKILL_ROOT)
        if args.action == "lock":
            record = make_lock(args.output); print(record["version"], record["tree_sha256"]); return 0
        if args.action == "present":
            print(json.dumps(present_candidate(args.episode, args.phase), ensure_ascii=False))
            return 0
        code, record = run_render(args.episode, args.phase, args.shot_ids.split(","), args.output, args.receipt)
        print(record["result"]); print(LIMITS)
        if record.get("error"):
            print(record["error"])
        for error in record.get("preflight_errors", []) + record.get("output_checks", []):
            print(error)
        return code
    except (OSError, ValueError, TypeError) as exc:
        print(str(exc), file=sys.stderr); return 2


if __name__ == "__main__":
    raise SystemExit(main())
