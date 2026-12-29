#!/usr/bin/env python3
"""Check a local packet without changing it; optional receipts never grant approval."""
import argparse
from datetime import date, datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_scope
from task_scope import cover_keys, validate_scope
from video_storage import bind_stored_video
from opening_alignment_guard import check_opening_plan
from cover_guard import validate_cover_review, LIMITS as COVER_LIMITS
from stage_checks import Checks, narration_language, validate_output_dimensions, validate_ready_voice_source, voice_source
# Compatibility imports for the delivery checker and callers of the voice API.
from voice_provenance import (
    _has_explicit_mandarin_voice_override, _is_creator_clone_record, _is_indextts2_record,
    _is_qwen3_clone_record, _is_google_flow_url, _is_google_flow_tool, check_voice_segments,
    check_cloud_voice_generation, check_indextts2_voice_generation, check_qwen3_clone_voice_generation,
    cloud_voice_execution, local_indextts2_execution, verified_voice_sources,
)
from stage_checks import voice_reuse_flags as voice_reuse_flags  # Compatibility with earlier callers.
from stage_checks import GATES, check_stage, check_stage_with_warnings, context_sha256 as stage_context_sha256, is_pass_status, semantic_warnings, content_scope, used_asset_ids, local_repair_scope


REVIEW_KEYS = ("science", "rights", "visual_frames", "mobile_preview", "audio", "narration", "covers")
KINDS = {"real_capture", "real_observation", "screen_recording", "simulation", "ai_generated", "graphic", "audio", "font", "model_3d"}
OUTPUTS = ("video", "cover_3_4", "cover_4_3")


def check_finesse(data):
    """Check evidence declarations when supplied; never infer aesthetics from a score."""
    errors = []
    qa = data.get("qa", {})
    qa = qa if isinstance(qa, dict) else {}
    hashes = qa.get("reviewed_sha256", {})
    hashes = hashes if isinstance(hashes, dict) else {}
    visual = qa.get("visual_frames", {}) if isinstance(qa, dict) else {}
    raw_record = visual.get("finesse") if isinstance(visual, dict) else None
    if raw_record is None or raw_record == {}:
        return []
    record = raw_record if isinstance(raw_record, dict) else {}
    def need(ok, message):
        if not ok:
            errors.append("finesse: " + message)
    def text(value):
        return isinstance(value, str) and bool(value.strip())
    need(is_pass_status(record.get("status")) and record.get("target_level") == "L3", "L3 target and actual pass required")
    need(text(record.get("reference")) and text(record.get("reference_note")), "viewed reference and applicable scope required")
    need(record.get("media_sha256") == hashes.get("video")
         and text(record.get("media_sha256")), "stale/missing final media binding")
    need(record.get("context_sha256") == stage_context_sha256(data, "G5"), "stale final review context")
    conditional = {"A07", "D06", "I05"}
    for dimension, prefix, count in (("static", "A", 10), ("motion", "D", 8), ("integration", "I", 5)):
        item = record.get(dimension, {})
        item = item if isinstance(item, dict) else {}
        need(item.get("level") == "L3" and text(item.get("note")) and text(item.get("evidence")), dimension + " must independently reach L3 with actual evidence")
        criteria = item.get("criteria", [])
        criteria = criteria if isinstance(criteria, list) else []
        expected = {f"{prefix}{i:02}" for i in range(1, count + 1)}
        ids = [c.get("id") for c in criteria if isinstance(c, dict)]
        need(len(ids) == count and all(isinstance(i, str) for i in ids)
             and set(ids) == expected, dimension + " criteria missing/duplicate")
        for c in criteria:
            if not isinstance(c, dict):
                need(False, dimension + " criterion must be an object")
                continue
            exempt = c.get("status") == "not_applicable" and c.get("id") in conditional
            if exempt:
                need(text(c.get("reason")), str(c.get("id")) + " non-applicability reason required")
            else:
                need(c.get("status") == "pass" and text(c.get("note")) and text(c.get("evidence")), str(c.get("id")) + " actual pass and evidence required")
    return errors


def platform_metadata_sha256(data, preview):
    """Bind a declared preview to its text/destination; this does not perform a review."""
    context = {key: data.get(key) for key in ("title", "description", "tags")}
    context.update({key: preview.get(key) for key in ("platform", "account", "surface")})
    payload = json.dumps(context, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def file_sha256(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def shotbook_sha256(data):
    """Versioned review binding; untouched v1 hashes retain their raw meaning."""
    qa = data.get("qa") if isinstance(data.get("qa"), dict) else {}
    book = qa.get("shotbook") if isinstance(qa.get("shotbook"), dict) else {}
    execution = data.get("execution") if isinstance(data.get("execution"), dict) else {}
    if book.get("review_binding_version") == 2 and execution.get("contract_version") == 2:
        return stage_context_sha256(data, "G2")
    narration = data.get("narration")
    narration = narration if isinstance(narration, dict) else {}
    payload = {"audio_sha256": narration.get("audio_sha256"),
               "shots": data.get("shots"), "assets": data.get("assets")}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def canonical_sha256(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def topic_review_sha256(data):
    """Version binding only; neither semantic review nor user authorization."""
    qa = data.get("qa") if isinstance(data.get("qa"), dict) else {}
    return canonical_sha256({"topic": data.get("topic"), "scope": content_scope(data),
        "alignment": data.get("topic_alignment"), "shots": data.get("shots"),
        "narration": data.get("narration"), "assets": [a for a in data.get("assets", []) if isinstance(a, dict) and a.get("id") in used_asset_ids(data)],
        "deliverables": data.get("deliverables"), "media_hashes": qa.get("reviewed_sha256")})


def check_topic(data, root, stage, shots):
    errors = check_opening_plan(data)
    def need(ok, message):
        if not ok:
            errors.append("topic: " + message)
        return bool(ok)
    def text(value):
        return isinstance(value, str) and bool(value.strip())
    def obj(value):
        return value if isinstance(value, dict) else {}
    def anchor_fields(value, label):
        value = obj(value)
        for key in ("version", "title", "question", "intent"):
            need(text(value.get(key)), f"{label}.{key} required")
        scope = value.get("required_scope")
        result = {}
        if need(isinstance(scope, list) and bool(scope), f"{label}.required_scope required"):
            for item in scope:
                item = obj(item)
                ident = item.get("id")
                if need(text(ident) and ident not in result and text(item.get("answer_requirement")), f"{label}: scope id/answer requirement missing or duplicate"):
                    result[ident] = item
        return result
    topic = obj(data.get("topic"))
    need(text(topic.get("origin_reference")), "original request reference required")
    anchor_errors = len(errors)
    path = topic.get("anchor_file")
    anchor = {}
    if need(text(path), "frozen anchor_file required"):
        target = (root / path).resolve()
        if need(not Path(path).is_absolute() and target.is_relative_to(root), "anchor path must stay inside episode directory"):
            if need(target.is_file(), "frozen anchor file missing"):
                try:
                    anchor = json.loads(target.read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    need(False, f"unreadable anchor: {exc}")
    anchor_fields(anchor, "original")
    valid_anchor = len(errors) == anchor_errors
    original_hash = canonical_sha256(anchor)
    need(topic.get("anchor_sha256") == original_hash, "original anchor hash mismatch")
    current = obj(topic.get("current"))
    current_errors = len(errors)
    required = anchor_fields(current, "current")
    valid_current = len(errors) == current_errors
    current_hash = canonical_sha256(current)
    need(topic.get("current_sha256") == current_hash, "current topic hash mismatch")
    # An absent/broken anchor is an input problem, not evidence of a scope change.
    if valid_anchor and valid_current and current_hash != original_hash:
        change = obj(topic.get("change_approval"))
        need(change.get("status") == "explicit_user_request" and text(change.get("request_reference"))
             and change.get("from_sha256") == original_hash and change.get("to_sha256") == current_hash,
             "topic/scope change requires a referenced explicit user request bound to both versions")
    scope = obj(data.get("scope"))
    kind = scope.get("kind")
    need(kind in ("episode", "local_sample", "chapter"), "scope.kind must distinguish episode/local_sample/chapter")
    if kind in ("local_sample", "chapter"):
        for key in ("parent_episode_id", "chapter_id", "purpose", "delivery_context"):
            need(text(scope.get(key)), f"local scope.{key} required")
        need(scope.get("placement") == "chapter_only", "local work cannot substitute for episode opening")
        need(scope.get("publication_ready") is False, "local work cannot be marked publication ready")
        need(stage != "delivery", "local sample/chapter cannot pass complete-episode delivery")
    local_repair = local_repair_scope(data)
    if kind == "local_sample":
        need(local_repair, "local sample requires explicit chapter-only repair_sample scope")
    alignment = obj(data.get("topic_alignment"))
    need(alignment.get("topic_sha256") == current_hash, "alignment bound to wrong topic version")
    for section, fields in (("opening", ("title", "voiceover", "spoken_question", "answer_route")), ("ending", ("answer",))):
        record = obj(alignment.get(section))
        for field in (() if local_repair else fields):
            need(text(record.get(field)), f"{section}.{field} required")
        need(record.get("intent") == current.get("intent"), f"{section} question type differs from anchored intent")
        refs = record.get("scope_ids")
        valid = isinstance(refs, list) and bool(refs) and all(isinstance(x, str) and x in required for x in refs)
        need(valid, f"{section}: valid required-scope mapping required")
        if kind == "episode" and valid:
            need(set(refs) == set(required), f"{section}: incomplete episode answer scope")
        ids = record.get("shot_ids")
        need(isinstance(ids, list) and bool(ids) and all(isinstance(x, str) and x in shots for x in ids), f"{section}: existing shot_ids required")
        if shots and isinstance(ids, list):
            boundary = next(iter(shots)) if section == "opening" else next(reversed(shots))
            need(boundary in ids, f"{section}: mapping must include actual boundary shot")
    coverage = alignment.get("coverage")
    covered = set()
    if need(isinstance(coverage, list) and bool(coverage), "coverage mapping required"):
        for record in coverage:
            record = obj(record)
            ident = record.get("scope_id")
            valid = isinstance(ident, str) and ident in required and ident not in covered
            if need(valid, "unknown/duplicate coverage scope_id"):
                covered.add(ident)
            ids = record.get("shot_ids")
            need(isinstance(ids, list) and bool(ids) and all(isinstance(x, str) and x in shots for x in ids), "coverage must reference existing shots")
            need(text(record.get("answer_evidence")), "coverage answer evidence required")
    if kind == "episode":
        need(alignment.get("omitted_scope_ids") == [], "complete episode must declare no omitted scope")
        need(covered == set(required), "necessary answer scope missing from episode coverage")
    else:
        omitted = alignment.get("omitted_scope_ids")
        valid_omitted = isinstance(omitted, list) and all(isinstance(x, str) for x in omitted)
        need(valid_omitted and len(set(omitted)) == len(omitted) and set(omitted) == set(required) - covered,
             "local work must identify exact unique omitted episode scope")
    if local_repair:
        mains = alignment.get("main_scope_ids")
        valid_mains = isinstance(mains, list) and bool(mains) and all(isinstance(x, str) for x in mains)
        need(bool(covered) and covered <= set(required), "local repair must cover nonempty original scope")
        need(valid_mains and len(set(mains)) == len(mains) and set(mains) <= covered,
             "local repair main_scope_ids must belong to actual covered scope")
        for section in ("opening", "ending"):
            refs = obj(alignment.get(section)).get("scope_ids")
            need(isinstance(refs, list) and bool(refs) and all(isinstance(x, str) and x in covered for x in refs),
                 f"{section}: local boundary mapping must use actual covered scope")
    if stage == "delivery":
        review = obj(obj(data.get("qa")).get("topic_alignment"))
        need(review.get("status") == "pass" and review.get("reviewer_role") in ("editor", "independent", "user"), "actual editorial/independent topic review required (or scoped actual user review)")
        need(review.get("reviewed_sha256") == topic_review_sha256(data), "stale topic/media review context")
        for key in ("opening_title", "opening_voiceover", "coverage", "ending"):
            check = obj(review.get(key))
            need(check.get("status") == "pass" and text(check.get("note")) and text(check.get("evidence")), f"{key} recheck failed/missing evidence")
        heard = obj(review.get("opening_voiceover"))
        need(heard.get("review_scope") == "final_export", "opening voiceover requires actual final_export listening")
        for key in ("heard_question", "heard_answer_route"):
            need(text(heard.get(key)), f"opening voiceover {key} required")
    return errors


def check_visual_logic(shots, assets):
    """Validate declared review records only; never inspect or approve image pixels."""
    errors = []
    def need(ok, message):
        if not ok:
            errors.append("visual_logic: " + message)
        return bool(ok)
    def text(value):
        return isinstance(value, str) and bool(value.strip())
    def obj(value):
        return value if isinstance(value, dict) else {}
    for ident, shot in shots.items():
        record = obj(obj(shot.get("shotbook")).get("visual_logic"))
        need(record.get("review_scope") == "final_export", f"{ident}: current final_export review required")
        orientation = obj(record.get("orientation"))
        applicable = orientation.get("applicable")
        need(type(applicable) is bool, f"{ident}: orientation applicability must be boolean")
        need(orientation.get("status") != "fail", f"{ident}: known orientation failure cannot be marked inapplicable")
        if applicable is True:
            need(orientation.get("status") == "pass", f"{ident}: orientation failed or unreviewed")
            for key in ("reference", "frame_mapping", "structures", "transforms", "evidence"):
                need(text(orientation.get(key)), f"{ident}: orientation.{key} required")
        elif applicable is False:
            need(text(orientation.get("reason")), f"{ident}: orientation non-applicability needs reason")
        graphics = record.get("graphics")
        if not need(isinstance(graphics, list), f"{ident}: graphics inventory required"):
            continue
        if not graphics:
            need(text(record.get("no_graphics_reason")), f"{ident}: empty graphics inventory needs reason")
        seen = set()
        for graphic in graphics:
            graphic = obj(graphic)
            gid = graphic.get("id")
            if need(text(gid) and gid not in seen, f"{ident}: graphic id missing/duplicate"):
                seen.add(gid)
            kind = graphic.get("kind")
            need(kind in ("arrow", "leader"), f"{ident}: graphic kind must distinguish arrow/leader")
            aid = graphic.get("asset_id")
            shot_assets = shot.get("asset_ids")
            need(isinstance(aid, str) and aid in assets and isinstance(shot_assets, list) and aid in shot_assets,
                 f"{ident}: graphic asset must belong to this shot")
            for key in ("component_reference", "license_evidence"):
                need(text(graphic.get(key)), f"{ident}: graphic.{key} required")
            checks = obj(graphic.get("checks"))
            need(not any(obj(item).get("status") == "fail" for item in checks.values()),
                 f"{ident}: known graphic failure cannot be hidden by changing kind")
            required = ("visibility", "endpoints", "motion_extrema")
            if kind == "arrow":
                required += ("tip", "shaft_join", "direction")
            for key in required:
                item = obj(checks.get(key))
                need(item.get("status") == "pass" and text(item.get("note")) and text(item.get("evidence")),
                     f"{ident}: graphic {key} failed/missing evidence")
    return errors


from topic_selection_guard import validate_topic_selection


def check(data, root, stage, *, stored_video=None):
    # macOS /var and /private/var may name the same temporary directory.
    # Normalize once before all containment checks, including the public API.
    root = Path(root).resolve()
    from visual_gate import experimental
    if experimental(data) or experimental(data.get("execution")):
        return ["Experimental records cannot enter production gates"], []
    if stage == "covers":
        checks = Checks(data, root)
        validate_cover_review(checks)
        return checks.errors, [COVER_LIMITS]
    if stage in GATES:
        # Quality reuses actual episode checks; release also reuses the platform path.
        base = "publish_ready" if stage in ("G6", "G7") else "quality" if stage == "G5" else "plan"
        errors, notes = check(data, root, base, stored_video=stored_video)
        if stage != "G1":
            for shot in data.get("shots", []):
                if not isinstance(shot, dict):
                    continue
                book = shot.get("shotbook", {})
                timing = book.get("timing_basis", {}) if isinstance(book, dict) else {}
                if isinstance(timing, dict) and timing.get("mode") == "relative_plan":
                    errors.append(f"{stage}: actual audio timing required; relative_plan is only a G1/plan artifact")
        if stage not in ("G5", "G6"):
            # The plan and direct stage paths share voice-source diagnostics.
            already_reported = set(errors)
            stage_errors, stage_warnings = check_stage_with_warnings(data, root, stage, stored_video=stored_video)
            errors.extend(e for e in stage_errors if e not in already_reported)
            notes.extend(w for w in stage_warnings if w not in notes)
        notes.append("Stage evidence checks only; no actual viewing, quality or authorization is supplied by the checker")
        return errors, notes
    complete = stage in ("delivery", "quality", "publish_ready")
    selection = Checks(data, root, stored_video=stored_video); validate_scope(selection); validate_topic_selection(selection)
    if isinstance(data.get("design"), dict) and "native_scene_reuse" in data["design"]:
        import native_scene_reuse
        import visual_gate
        try:
            native_scene_reuse.planning(data, root)
        except visual_gate.INVALID as exc:
            selection.need(False, "invalid native scene schedule: " + str(exc))
    errors, notes = list(selection.errors), semantic_warnings(data)

    def require(ok, message):
        if not ok:
            errors.append(message)
        return bool(ok)

    def nonempty(value):
        return isinstance(value, str) and bool(value.strip())

    def records(key):
        values = data.get(key)
        if not require(isinstance(values, list) and bool(values), f"{key}: expected a nonempty list"):
            return {}
        result = {}
        for index, item in enumerate(values):
            if not require(isinstance(item, dict), f"{key}[{index}]: expected an object"):
                continue
            ident = item.get("id")
            if require(nonempty(ident) and ident not in result, f"{key}[{index}]: missing or duplicate id"):
                result[ident] = item
        return result

    def local_file(value, label):
        if not require(nonempty(value), f"{label}: file path is missing"):
            return None
        target = selection.file_path(value)
        if not require(target is not None, f"{label}: path must stay inside the episode directory"):
            return None
        return target if require(target.is_file(), f"{label}: file not found: {value}") else None

    require(data.get("schema_version") == 1, "schema_version must be 1")
    require(nonempty(data.get("episode_id")), "episode_id is missing")
    title = data.get("title", "")
    description = data.get("description", "")
    tags = data.get("tags", [])
    require(nonempty(title) and len(title) <= 30, "title: expected 1–30 Unicode code points")
    require(isinstance(description, str), "description must be a string")
    valid_tags = isinstance(tags, list) and all(nonempty(t) for t in tags)
    require(valid_tags, "tags must be a list of nonempty strings (or [])")
    if isinstance(description, str) and valid_tags:
        caption = description + ("\n" if tags else "") + " ".join(tags)
        require(len(caption) <= 1000, "description + tags exceeds 1000 Unicode code points")
        if isinstance(title, str):
            require(not any(mark in title + caption for mark in ("@", "＠")), "title/caption: @ mentions are not allowed")
    sources, claims, assets, shots = (records(k) for k in ("sources", "claims", "assets", "shots"))
    for ident, source in sources.items():
        url = source.get("url", "")
        parsed = urlparse(url) if isinstance(url, str) else None
        require(parsed is not None and parsed.scheme in ("https", "http") and bool(parsed.netloc), f"{ident}: valid source URL required")
        checked_on = source.get("accessed_on", "")
        try:
            valid_date = isinstance(checked_on, str) and date.fromisoformat(checked_on).isoformat() == checked_on
        except ValueError:
            valid_date = False
        require(valid_date and nonempty(source.get("note")), f"{ident}: source check date (YYYY-MM-DD) and note required")
    for ident, claim in claims.items():
        require(nonempty(claim.get("text")), f"{ident}: claim text required")
        refs = claim.get("source_ids")
        require(isinstance(refs, list) and bool(refs) and all(isinstance(r, str) and r in sources for r in refs), f"{ident}: unknown or missing source_ids")
    for ident, asset in assets.items():
        require(asset.get("kind") in KINDS, f"{ident}: unknown asset kind")
        require(nonempty(asset.get("source")) and nonempty(asset.get("creator")), f"{ident}: source and creator required")
        rights = asset.get("rights", {})
        if not isinstance(rights, dict):
            require(False, f"{ident}: rights must be an object")
            rights = {}
        require(rights.get("status") in ("pending", "cleared", "denied"), f"{ident}: rights status must be pending/cleared/denied")
        if asset.get("kind") in ("simulation", "ai_generated"):
            require(nonempty(asset.get("disclosure")), f"{ident}: simulation/AI disclosure required")
        if complete and ident in used_asset_ids(data):
            require(rights.get("status") == "cleared", f"{ident}: rights not cleared")
            require(all(nonempty(rights.get(k)) for k in ("evidence", "scope")), f"{ident}: actual rights evidence and allowed scope required")
            asset_file = local_file(asset.get("file"), ident)
            if asset_file:
                require(asset.get("sha256") == file_sha256(asset_file), f"{ident}: stale/missing asset sha256; review selected material again")
        else:
            if rights.get("status") != "cleared":
                notes.append(f"{ident}: {rights.get('status')} rights; not usable as a finished asset")
            value = asset.get("file")
            acquired = False
            if nonempty(value):
                path = Path(value)
                target = (root / path).resolve()
                if require(not path.is_absolute() and target.is_relative_to(root), f"{ident}: path must stay inside the episode directory"):
                    acquired = target.is_file()
            if not acquired:
                notes.append(f"{ident}: media not acquired locally; rights status does not establish asset availability")
    for ident, shot in shots.items():
        for key, lookup in (("asset_ids", assets), ("claim_ids", claims)):
            refs = shot.get(key)
            require(isinstance(refs, list) and all(isinstance(r, str) and r in lookup for r in refs), f"{ident}: invalid {key}")
        require(bool(shot.get("asset_ids")), f"{ident}: asset_ids required")
        require(nonempty(shot.get("visual_note")), f"{ident}: visual_note required")
    narration = data.get("narration", {})
    if not isinstance(narration, dict):
        require(False, "narration must be an object")
        narration = {}
    design = data.get("design")
    cloud_narration = isinstance(design, dict) and design.get("production_route") == "google_flow"
    if cloud_narration:
        require(not design.get("flow_postproduction_gaps"),
                "design: Google Flow route forbids local postproduction gap workarounds; generate and process all video and audio in Google Flow")
    ready = narration.get("status") == "ready"
    language = narration_language(data)
    language_requirement = "Chinese (zh or zh-*) or English (en or en-*) required for Google Flow" if cloud_narration else "Chinese language (zh or zh-*) required"
    require(language is not None, "narration: " + language_requirement)
    require(narration.get("status") in ("pending", "ready"), "narration: status must be pending/ready")
    voice_type = narration.get("voice_type")
    require(voice_type in ("pending", "human", "synthetic"), "narration: voice_type must be pending/human/synthetic")
    narration_id = narration.get("asset_id")
    if nonempty(narration_id):
        require(narration_id in assets and assets[narration_id].get("kind") == "audio", "narration: asset_id must reference an audio asset")
    if voice_type == "synthetic" and not (ready or complete):
        require(nonempty(narration.get("disclosure")), "narration: synthetic voice disclosure required")
    voice_checks = Checks(data, root, stored_video=stored_video)
    validate_ready_voice_source(voice_checks, complete=complete)
    errors.extend(voice_checks.errors)
    if complete:
        require(ready and voice_type in ("human", "synthetic"), f"narration: ready {language or 'Chinese'} voiceover required; captions/music alone are incomplete")
        require(nonempty(narration_id), "narration: recorded voiceover asset_id required")
        require(nonempty(narration.get("series_sample_reference")), "narration: first shared series voice sample reference required")
    elif not ready:
        notes.append(f"narration: pending {language or 'Chinese'} voiceover; captions/music alone are not a completed episode")
    # Shotbook declarations constrain the packet; they never prove visual quality.
    def seconds(value):
        try:
            return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0
        except OverflowError:
            return False

    last_end = 0
    for ident, shot in shots.items():
        book = shot.get("shotbook")
        if book is None and stage == "plan":
            notes.append(f"{ident}: shotbook pending; complete after final voiceover and visual selection")
            continue
        if not require(isinstance(book, dict), f"{ident}: shotbook required"):
            continue
        start, end = book.get("start"), book.get("end")
        timed = seconds(start) and seconds(end) and start < end
        timing = book.get("timing_basis", {})
        relative = stage == "plan" and isinstance(timing, dict) and timing.get("mode") == "relative_plan"
        require(not (complete and isinstance(timing, dict) and timing.get("mode") == "relative_plan"),
                f"{stage}: actual audio timing required; relative_plan is only a G1/plan artifact")
        if relative:
            phases = timing.get("relative_phases")
            require(isinstance(phases, list) and bool(phases) and all(nonempty(p) for p in phases)
                    and nonempty(timing.get("note")), f"{ident}: relative_plan needs concrete phases and timing note")
            require(start is None and end is None, f"{ident}: relative_plan must not claim absolute start/end")
            notes.append(f"{ident}: relative expression plan; audio timing and viewed media remain pending")
        else:
            require(timed, f"{ident}: shotbook needs finite start < end seconds")
        if timed:
            require(start >= last_end, f"{ident}: shotbook shots overlap or are out of order")
            last_end = end
        for key in ("subject", "action", "framing", "claim_support", "motion_purpose"):
            require(nonempty(book.get(key)), f"{ident}: shotbook.{key} required")
        action_fields = {
            "localization_and_label": ("appearance_condition", "follow_target", "hold_duration"),
            "scale_transition": ("original_object", "spatial_anchor", "local_frame", "return_location"),
            "deformation": ("topology_states", "fixed_boundary", "sliding_boundary", "trajectory"),
            "propagation_and_change": ("cause", "origin", "direction", "delay", "end_state"),
            "observation": ("learning_task", "duration"),
        }
        classes = book.get("action_class", [])
        if require(isinstance(classes, list) and all(isinstance(c, str) and c in action_fields for c in classes)
                   and len(set(classes)) == len(classes), f"{ident}: invalid action_class"):
            details = book.get("action_class_details", {})
            if classes and require(isinstance(details, dict), f"{ident}: action_class_details required"):
                for action_class in classes:
                    detail = details.get(action_class, {})
                    if require(isinstance(detail, dict), f"{ident}: {action_class} details required"):
                        for field in action_fields[action_class]:
                            value = detail.get(field)
                            # Numeric times and coordinates may legitimately be zero.
                            valid = nonempty(value) or (isinstance(value, (list, dict)) and bool(value)) or (
                                field in ("duration", "delay", "hold_duration") and seconds(value))
                            require(valid, f"{ident}: {action_class}.{field} required")
            if complete and classes:
                timing = book.get("timing_basis", {})
                require(isinstance(timing, dict) and timing.get("mode") == "real_audio"
                        and timing.get("audio_sha256") == narration.get("audio_sha256")
                        and nonempty(timing.get("note")), f"{ident}: action timing must bind real audio")
        beats = book.get("beats")
        if require(isinstance(beats, list), f"{ident}: semantic beats must be a list"):
            if not beats and not relative:
                require(nonempty(book.get("silence_reason")), f"{ident}: silent observation needs silence_reason")
            previous = start if timed else 0
            for beat in beats:
                if not require(isinstance(beat, dict), f"{ident}: beat must be an object"):
                    continue
                at = beat.get("at")
                if relative:
                    require(at is None and nonempty(beat.get("phase")), f"{ident}: planned beat needs phase, not an invented absolute time")
                elif require(seconds(at), f"{ident}: beat.at must be finite seconds"):
                    require(timed and start <= at < end and at >= previous, f"{ident}: beat outside shot or out of order")
                    previous = at
                for key in ("trigger_words", "attention_subject", "action"):
                    require(nonempty(beat.get(key)), f"{ident}: beat.{key} required")
        candidates = book.get("candidates")
        chosen = []
        pending_candidates = relative and isinstance(candidates, list) and not candidates
        if pending_candidates:
            require(nonempty(book.get("alternatives_note")), f"{ident}: pending media selection needs a specific note")
        elif require(isinstance(candidates, list) and bool(candidates), f"{ident}: viewed candidates required"):
            for candidate in candidates:
                if not require(isinstance(candidate, dict), f"{ident}: candidate must be an object"):
                    continue
                for key in ("source", "viewing_note", "decision_reason"):
                    require(nonempty(candidate.get(key)), f"{ident}: candidate.{key} required")
                selected = candidate.get("selected")
                require(isinstance(selected, bool), f"{ident}: candidate.selected must be boolean")
                if selected is True:
                    chosen.append(candidate)
                    require(isinstance(shot.get("asset_ids"), list) and candidate.get("asset_id") in shot["asset_ids"], f"{ident}: chosen candidate must use a shot asset")
                    interval = candidate.get("source_interval")
                    require(nonempty(interval), f"{ident}: chosen candidate source_interval required (still/full or actual in-out)")
            require(len(chosen) == 1, f"{ident}: exactly one selected primary candidate required")
            if len(candidates) < 2:
                require(nonempty(book.get("alternatives_note")), f"{ident}: explain unavailable alternatives")
        if complete:
            keyframe = book.get("keyframe_review", {})
            if not isinstance(keyframe, dict):
                keyframe = {}
            require(keyframe.get("status") == "pass" and nonempty(keyframe.get("note")), f"{ident}: finished keyframe review required before animation")
            frame = local_file(keyframe.get("file"), f"{ident} keyframe")
            if frame:
                require(keyframe.get("sha256") == file_sha256(frame), f"{ident}: stale keyframe review hash")
    if complete:
        audio = assets.get(narration_id) if isinstance(narration_id, str) else None
        audio_file = local_file(audio.get("file"), "shotbook narration") if audio else None
        if audio_file:
            require(narration.get("audio_sha256") == file_sha256(audio_file), "shotbook: audio changed or unbound; realign beats and review")
        qa_book = data.get("qa", {}).get("shotbook", {}) if isinstance(data.get("qa"), dict) else {}
        if not isinstance(qa_book, dict):
            qa_book = {}
        qa_book_view = qa_book.get("viewing", {}) if isinstance(qa_book.get("viewing"), dict) else {}
        shotbook_passed = (is_pass_status(qa_book.get("status")) and nonempty(qa_book.get("note"))) or (
            qa_book.get("status") in (None, "", "pending")
            and is_pass_status(qa_book_view.get("status"))
            and nonempty(qa_book_view.get("note"))
        )
        require(shotbook_passed, "qa.shotbook: actual full voiced roughcut review required")
        binding_version = qa_book.get("review_binding_version", 1)
        require(type(binding_version) is int and binding_version in (1, 2), "qa.shotbook: unknown review binding version")
        if binding_version == 2:
            require(isinstance(data.get("execution"), dict) and data["execution"].get("contract_version") == 2,
                    "qa.shotbook: semantic review binding requires explicit execution contract version 2")
        require(qa_book.get("reviewed_sha256") == shotbook_sha256(data), "qa.shotbook: stale audio/shotbook context; review again")
    errors.extend(check_topic(data, root, "delivery" if complete else stage, shots))
    if complete:
        errors.extend(check_visual_logic(shots, assets))
    if stage == "plan":
        notes.append("PLAN ONLY: no footage, rights, decoding, scientific accuracy or visual/mobile approval is established")
        return errors, notes

    already_reported = set(errors)
    stage_errors, stage_warnings = check_stage_with_warnings(
        data, root, "G6" if stage == "publish_ready" else "G5", stored_video=stored_video
    )
    errors.extend(e for e in stage_errors if e not in already_reported)
    notes.extend(w for w in stage_warnings if w not in notes)
    errors.extend(check_finesse(data))
    require(nonempty(data.get("production_statement")), "actual production_statement required")
    deliverables = data.get("deliverables", {})
    qa = data.get("qa", {})
    if not isinstance(deliverables, dict):
        require(False, "deliverables must be an object")
        deliverables = {}
    if not isinstance(qa, dict):
        require(False, "qa must be an object")
        qa = {}
    for key in REVIEW_KEYS:
        if (stage != "publish_ready" and key == "mobile_preview") or (key == "covers" and not cover_keys(data)):
            continue
        record = qa.get(key, {})
        ok = isinstance(record, dict) and is_pass_status(record.get("status")) and nonempty(record.get("note"))
        if not ok and isinstance(record, dict) and record.get("status") in (None, "", "pending"):
            if key == "visual_frames":
                v = record.get("viewing", {}) if isinstance(record.get("viewing"), dict) else {}
                ok = is_pass_status(v.get("status")) and nonempty(v.get("note"))
            elif key == "audio":
                listening = record.get("listening", {}) if isinstance(record.get("listening"), dict) else {}
                ok = any(isinstance(v, dict) and is_pass_status(v.get("status")) and nonempty(v.get("note")) for v in listening.values())
        require(ok, f"qa.{key}: actual pass and specific review note required")
    comprehension = qa.get("comprehension", {})
    if not isinstance(comprehension, dict):
        comprehension = {}
    comprehension_status = comprehension.get("status")
    require(comprehension_status in ("editor_reviewed", "audience_checked") and nonempty(comprehension.get("note")), "qa.comprehension: editor_reviewed or audience_checked with a specific note required; pending/fail cannot pass delivery")
    if comprehension_status == "audience_checked":
        require(nonempty(comprehension.get("audience_feedback_reference")), "qa.comprehension: actual audience feedback reference required")
    elif comprehension_status == "editor_reviewed":
        notes.append("Comprehension: internal explanation/expression acceptance is distinct from audience research; no population understanding rate is established")
    narration_review = qa.get("narration", {})
    require(isinstance(narration_review, dict) and narration_review.get("review_scope") == "final_export", "qa.narration: final_export listening scope required; short-sample approval does not approve a full episode")
    if stage == "publish_ready":
        preview = qa.get("mobile_preview", {})
        if not isinstance(preview, dict):
            preview = {}
        require(preview.get("review_scope") == "target_platform", "qa.mobile_preview: actual target_platform review required")
        require(preview.get("surface") in ("actual_device", "desktop_platform_preview"), "qa.mobile_preview: surface must distinguish actual_device from desktop_platform_preview; bare players/proxies are insufficient")
        require(nonempty(preview.get("platform")) and nonempty(preview.get("account")), "qa.mobile_preview: actual platform and account required")
        preview_hash = platform_metadata_sha256(data, preview)
        require(preview.get("reviewed_metadata_sha256") == preview_hash, f"qa.mobile_preview: missing/stale preview context hash; current hash {preview_hash}")
    reviewed = qa.get("reviewed_sha256", {})
    if not isinstance(reviewed, dict):
        require(False, "qa.reviewed_sha256 must be an object")
        reviewed = {}
    probe, decoder = shutil.which("ffprobe"), shutil.which("ffmpeg")
    require(bool(probe), "ffprobe unavailable: dimensions/streams cannot be verified")
    require(bool(decoder), "ffmpeg unavailable: full decoding cannot be verified")
    for key in ("video", *cover_keys(data)):
        target = local_file(deliverables.get(key), key)
        if target is None:
            continue
        digest = selection.evidence_digest(target)
        require(reviewed.get(key) == digest, f"{key}: reviewed_sha256 missing/stale; current hash {digest}")
        if not probe:
            continue
        try:
            raw = subprocess.run([probe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(target)], capture_output=True, text=True, timeout=60)
            if raw.returncode:
                require(False, f"{key}: ffprobe failed: {raw.stderr.strip()[:400]}")
                continue
            media = json.loads(raw.stdout)
            streams = media.get("streams", [])
            videos = [s for s in streams if s.get("codec_type") == "video"]
            if not require(bool(videos), f"{key}: no visual stream"):
                continue
            width, height = videos[0].get("width", 0), videos[0].get("height", 0)
            if not require(all(type(v) is int and v > 0 for v in (width, height)), f"{key}: invalid pixel dimensions"):
                continue
            if key == "video":
                validate_output_dimensions(data, videos[0], require, "video")
            require(videos[0].get("sample_aspect_ratio", "1:1") in ("1:1", "N/A", "0:1"), f"{key}: normalize non-square pixels before checking layout")
            rotations = [s.get("rotation", 0) for s in videos[0].get("side_data_list", [])]
            rotations.append(videos[0].get("tags", {}).get("rotate", 0))
            require(all(float(r) % 360 == 0 for r in rotations), f"{key}: normalize rotation metadata before checking layout")
            notes.append(f"{key}: {width}x{height}")
            if key == "cover_3_4":
                require(width * 4 == height * 3, "cover_3_4: incorrect aspect ratio")
            elif key == "cover_4_3":
                require(width * 3 == height * 4, "cover_4_3: incorrect aspect ratio")
            else:
                require(any(s.get("codec_type") == "audio" for s in streams), "video: audio stream missing")
                duration = float(media.get("format", {}).get("duration", 0))
                require(math.isfinite(duration) and duration > 0, "video: duration missing/invalid")
                for shot_id, shot in shots.items():
                    book = shot.get("shotbook")
                    if isinstance(book, dict) and seconds(book.get("end")):
                        require(book["end"] <= duration, f"{shot_id}: shotbook exceeds actual video duration")
                if width >= height:
                    notes.append("video: landscape/square; manually confirm the intended destination")
            if decoder:
                decoded = subprocess.run([decoder, "-hide_banner", "-v", "error", "-xerror", "-nostdin", "-i", str(target), "-map", "0:v", "-map", "0:a?", "-f", "null", "-"], capture_output=True, text=True, timeout=600)
                require(decoded.returncode == 0 and not decoded.stderr.strip(), f"{key}: decode failure: {decoded.stderr.strip()[:400]}")
        except (OSError, subprocess.TimeoutExpired, ValueError, TypeError) as exc:
            require(False, f"{key}: unable to verify: {exc}")
    notes.append("Local checks cannot verify legal rights, scientific truth, optical centering, mobile readability or publication")
    notes.append("An audio stream or approved short sample does not prove full-episode quality; actual listening must verify naturalness, pronunciation, pacing, voice consistency, subtitle sync and the mix")
    notes.append("QA fields and preview hashes are declarations/context checks, not proof of real viewing, audience understanding, visual quality or platform fit")
    return errors, notes


# Keep this list in step with the checker's direct and transitive local imports.
# The receipt tests verify that import coverage (including lazy imports) cannot drift.
VALIDATION_RESOURCE_PATHS = (
    "scripts/check_episode.py",
    "scripts/evidence_scope.py",
    "scripts/blender_batch.py",
    "scripts/colab_cli.py",
    "scripts/media_rates.py",
    "scripts/native_render_sources.py",
    "scripts/native_scene_reuse.py",
    "scripts/picture_compare.py",
    "scripts/picture_guard.py",
    "scripts/connection_guard.py",
    "scripts/cover_guard.py",
    "scripts/episode_reference_guard.py",
    "scripts/feedback_guard.py",
    "scripts/global_skill.py",
    "scripts/label_permission_guard.py",
    "scripts/model_source_guard.py",
    "scripts/narration_wording.py",
    "scripts/opening_alignment_guard.py",
    "scripts/opening_hook.py",
    "scripts/origin_guard.py",
    "scripts/presentation_checks.py",
    "scripts/realism_guard.py",
    "scripts/render_gate.py",
    "scripts/review_delta.py",
    "scripts/review_impact.py",
    "scripts/review_playback.py",
    "scripts/gain_review.py",
    "scripts/host_reference.py",
    "scripts/prepare_voice_master.py",
    "scripts/visual_gate.py",
    "config/legacy-driver-deltas.json",
    "scripts/scene_context_guard.py",
    "scripts/stage_checks.py",
    "scripts/story_gate.py",
    "scripts/subject_motion.py",
    "scripts/task_scope.py",
    "scripts/title_wording.py",
    "scripts/topic_index.py",
    "scripts/topic_selection_guard.py",
    "scripts/video_storage.py",
    "scripts/voice_provenance.py",
    "config/production-policy.json",
    "config/series-profile.json",
    "assets/production-asset.schema.json",
    "indexes/rule-owners.json",
)


def validation_resources():
    """Fingerprint shipped validation rules, not machine-local settings or external evidence."""
    root = Path(__file__).resolve().parents[1]
    return {name: file_sha256(root / name) for name in VALIDATION_RESOURCE_PATHS}


def receipt_voice_source(data):
    """Select the same voice provenance for final QA and the packaged copy."""
    narration = data["narration"]
    if narration.get("voice_type") == "human":
        return "human"
    if narration.get("voice_type") != "synthetic":
        raise ValueError("narration: ready narration requires voice_type human or synthetic")
    design = data.get("design")
    cloud = isinstance(design, dict) and design.get("production_route") == "google_flow"
    source, issue = voice_source(narration, cloud=cloud)
    if issue:
        raise ValueError(issue)
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path)
    parser.add_argument("--stage", choices=("plan", "covers", "delivery", "publish_ready", *GATES), required=True)
    parser.add_argument("--stored-video", type=Path,
                        help="verify a reviewed video in any configured storage tier")
    parser.add_argument("--archive-root", type=Path, help="Storage root for --stored-video")
    parser.add_argument("--config", type=Path, help="Private storage configuration for --stored-video")
    parser.add_argument("--report", type=Path,
                        help="save a JSON local-check receipt to a NEW file; never changes QA or approvals")
    args = parser.parse_args()
    started_at = datetime.now(timezone.utc).isoformat()
    errors, notes = [], []
    packet_hash, resources, stored_video, voice_index = None, {}, None, None
    result, exit_code = "invalid_input", 2
    try:
        # Refuse existing files (including dangling symlinks) before expensive checks.
        if args.report and (args.report.exists() or args.report.is_symlink()):
            raise FileExistsError(f"report already exists; choose a new receipt path: {args.report}")
        raw = args.episode.read_bytes()
        packet_hash = hashlib.sha256(raw).hexdigest()
        resources = validation_resources() if args.report else {}
        data = evidence_scope.parse(raw)
        if not isinstance(data, dict):
            raise ValueError("episode JSON must be an object")
        episode_dir = args.episode.resolve().parent
        if args.stored_video is not None:
            if args.stage not in ("delivery", "publish_ready", "G5", "G6", "G7"):
                raise ValueError("--stored-video applies only to final delivery and release checks")
            stored_video = bind_stored_video(data, episode_dir, args.stored_video,
                                             config=args.config, archive_root=args.archive_root)
            errors, notes = check(data, episode_dir, args.stage, stored_video=stored_video)
            if not stored_video.unchanged():
                errors.append("stored video changed during validation")
        else:
            errors, notes = check(data, episode_dir, args.stage)
        if not errors and args.stage in ("G5", "delivery", "publish_ready"):
            try:
                voice_index = verified_voice_sources(data, receipt_voice_source(data), episode_dir)
            except (OSError, ValueError, RuntimeError) as exc:
                errors.append(f"Cannot verify current voice sources: {exc}")
        if file_sha256(args.episode) != packet_hash:
            errors.append("episode changed during validation; rerun against a stable packet")
        if args.report and validation_resources() != resources:
            errors.append("checker resources changed during validation; rerun with a fixed checker version")
        result, exit_code = ("blocked", 1) if errors else ("local_checks_pass", 0)
    except (OSError, ValueError, TypeError) as exc:
        errors.append(str(exc))
    from review_delta import group_errors
    groups = group_errors(errors)
    if args.report:
        receipt = {
            "error_groups": groups,
            "schema_version": 1, "kind": "local_check_receipt",
            "stage": args.stage, "result": result, "exit_code": exit_code,
            "started_at": started_at, "completed_at": datetime.now(timezone.utc).isoformat(),
            "episode": {"file": str(args.episode.resolve()), "sha256": packet_hash},
            "validation_resources": resources, "errors": errors, "notes": notes,
            "limits": "Local record/file checks only. Not scientific, rights, audiovisual, quality or publication approval. Referenced media are not snapshotted; rerun after any change.",
        }
        if stored_video is not None:
            receipt["stored_video"] = {"episode_file": stored_video.episode_file,
                                       "file": str(stored_video.path), "sha256": stored_video.sha256}
        if not errors and voice_index is not None:
            receipt["voice_sources"] = voice_index
        try:
            # Exclusive creation protects packets, media and earlier receipts.
            with args.report.open("x", encoding="utf-8") as handle:
                handle.write(json.dumps(receipt, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
        except (OSError, ValueError) as exc:
            errors.append(f"cannot save report: {exc}")
            result, exit_code = "invalid_input", 2
    stream = sys.stderr if exit_code == 2 else sys.stdout
    for note in notes:
        print(f"NOTE: {note}", file=stream)
    for group in groups:
        if group["count"] > 1:
            print(f"GROUP: {group['contract']} ({group['count']} details below)", file=stream)
    for error in errors:
        print(f"ERROR: {error}", file=stream)
    print(f"{args.stage.upper()}: {result.upper().replace('_', ' ')}", file=stream)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
