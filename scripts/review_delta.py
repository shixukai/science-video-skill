#!/usr/bin/env python3
"""Compare stage contexts, derive text-channel coverage, triage findings, or plan scoped rechecks.

Never writes approval or substitutes localized rechecks for full final-export G5 acceptance.
"""
import argparse
import copy
import json
import re
import unicodedata
from pathlib import Path
import sys
from stage_checks import context_sha256, GATES

SEVERE_LEVELS = {"p0", "p1", "blocker", "critical", "severe"}
MINOR_LEVELS = {"p2", "p3", "minor", "polish", "suggestion", "advisory"}
SEVERE_CATEGORIES = {
    "science_error", "source_error", "factual_error", "safety", "rights",
    "permission", "wrong_version", "missing_content", "missing_evidence",
    "missing_premise", "undefined_referent", "comprehension_failure",
    "audiovisual_break", "voice_downgrade", "production_disclaimer",
}


def group_errors(errors):
    """Group by failed contract. Raw error positions remain stable."""
    groups = {}
    for index, error in enumerate(errors):
        key = re.sub(r"\[\d+\]", "[]", error)
        match = re.match(r"(?:stage: )?(explanation_logic internal review|expression_plan internal review|"
                         r"G[1-7]|narration|3D visual evidence|science review|visual_frames|"
                         r"expression_review|explanation_review)(?:\s|:|$)", key)
        groups.setdefault(match[1] if match else key, []).append(index)
    return [{"contract": key, "error_indices": indices, "count": len(indices)}
            for key, indices in groups.items()]


def normalize_channels(data):
    """Only derive inventory membership; no inference about rendered media."""
    result = copy.deepcopy(data)
    inventory = result.get("presentation_text")
    if not isinstance(inventory, dict) or not isinstance(inventory.get("items"), list):
        raise ValueError("A declared presentation_text.items list is required")
    surfaces = {"frame", "caption", "voiceover", "cover"}
    if any(not isinstance(item, dict) or item.get("surface") not in surfaces for item in inventory["items"]):
        raise ValueError("Invalid item surface; fix classification before deriving coverage")
    channels = inventory.setdefault("channels", {})
    if not isinstance(channels, dict) or set(channels) - surfaces:
        raise ValueError("Invalid channel inventory")
    for surface in sorted(surfaces):
        channel = channels.setdefault(surface, {})
        if not isinstance(channel, dict):
            raise ValueError("Channel must be an object")
        channel["status"] = "present" if any(item["surface"] == surface for item in inventory["items"]) else "absent"
        if not isinstance(channel.get("note"), str) or not channel["note"].strip():
            channel["note"] = "Coverage derived from declared items; actual media inspection remains separate."
    return result


def compare(before, after):
    return {"kind": "review_context_delta", "stages": {
        gate: {"before": context_sha256(before, gate), "after": context_sha256(after, gate),
               "changed": context_sha256(before, gate) != context_sha256(after, gate)} for gate in GATES},
        "meaning": "Triage only. Unchanged context is not approval; verify original evidence, actual files, scope and unresolved failures. Old receipts are not rewritten."}


def _nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _identity(value):
    if not isinstance(value, str):
        return ""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return " ".join("".join(c for c in normalized if unicodedata.category(c) != "Cf").split())


def _evidence_key(value):
    return _identity(value).replace(" ", "")


def _extract_findings_from_payload(payload):
    if isinstance(payload, list):
        return payload, [], True
    if not isinstance(payload, dict):
        raise ValueError("Findings payload must be an object or list")
    segments = payload.get("segments") or []
    if not isinstance(segments, list):
        raise ValueError("segments must be a list when supplied")
    passes = payload.get("independent_passes")
    if "independent_passes" in payload and "findings" in payload:
        raise ValueError("Mixed top-level findings and independent passes require separate triage")
    if "independent_passes" not in payload:
        if _identity(payload.get("stage")) == "g5":
            raise ValueError("G5 aggregation requires independent passes")
        findings = payload.get("findings", [])
        if not isinstance(findings, list):
            raise ValueError("findings must be a list")
        return findings, segments, True
    if not isinstance(passes, list) or not passes:
        raise ValueError("independent_passes must be a nonempty list when supplied")
    reviewers = set()
    all_complete = len(passes) >= 2
    if _identity(payload.get("stage")) == "g5":
        all_complete = (_identity(payload.get("producer")) not in ("", "unknown", "pending")
                        and len(passes) == 2 and all(isinstance(p, dict) and p.get("independent") is True for p in passes)
                        and {_identity(p.get("lane")) for p in passes} == {"explanation", "expression"})
    combined = []
    for idx, entry in enumerate(passes, 1):
        if not isinstance(entry, dict) or not _nonempty_str(entry.get("reviewer")):
            raise ValueError(f"independent_passes[{idx}] requires a reviewer identity")
        rev_key = _identity(entry["reviewer"])
        if not rev_key or rev_key in ("unknown", "pending", _identity(payload.get("producer"))):
            raise ValueError("Named independent reviewer required")
        if rev_key in reviewers:
            raise ValueError(f"Duplicate reviewer '{entry['reviewer']}' in independent_passes")
        reviewers.add(rev_key)
        status = str(entry.get("status", "unreviewed")).strip().casefold()
        if status != "completed":
            all_complete = False
        items = entry.get("findings", [])
        if not isinstance(items, list):
            raise ValueError(f"independent_passes[{idx}].findings must be a list")
        for f in items:
            if isinstance(f, dict) and "reviewer" not in f:
                combined.append({**f, "reviewer": entry["reviewer"].strip()})
            else:
                combined.append(f)
    if not all_complete:
        combined = [f for f in combined if isinstance(f, dict) and (
            str(f.get("severity")).strip().casefold() in SEVERE_LEVELS
            or str(f.get("category")).strip().casefold() in SEVERE_CATEGORIES
            or any(f.get(k) is True for k in ("hard_requirement", "wrong_version",
                                              "missing_evidence", "invalidates_downstream",
                                              "accumulates_to_blocker"))
            or f.get("state") in ("pending_evidence", "pending_sample"))]
    if not all_complete and not combined and not payload.get("allow_early_severe_alert", False):
        raise ValueError(
            "Independent initial reviews must complete in isolation before aggregating minor summaries"
        )
    return combined, segments, all_complete


def triage_findings(payload, *, escalate_threshold=None):
    """Triage review findings by actual impact and deduplicate minor items into one batch table."""
    if escalate_threshold is None:
        escalate_threshold = (
            payload.get("escalate_threshold", 3)
            if isinstance(payload, dict) and type(payload.get("escalate_threshold")) is int
            else 3
        )
    if type(escalate_threshold) is not int or escalate_threshold < 2:
        raise ValueError("escalate_threshold must be an integer >= 2")
    findings, segments, all_complete = _extract_findings_from_payload(payload)

    immediate_actions = []
    minor_groups = {}
    advisory_preferences = []
    blocked_segment_ids = set()
    invalidate_following_from = None

    seg_order = []
    seg_deps = {}
    for seg in segments:
        if not isinstance(seg, dict) or not _nonempty_str(seg.get("id")):
            raise ValueError("Each segment requires a nonempty string id")
        sid = seg["id"].strip()
        if sid in seg_deps:
            raise ValueError(f"Duplicate segment id: {sid}")
        deps = seg.get("depends_on", [])
        if not isinstance(deps, list) or not all(_nonempty_str(d) for d in deps):
            raise ValueError(f"Segment {sid} depends_on must be a list of segment ids")
        seg_order.append(sid)
        seg_deps[sid] = [d.strip() for d in deps]

    if any(dep not in seg_deps for deps in seg_deps.values() for dep in deps):
        raise ValueError("Unknown segment dependency")
    pending = {"pending_evidence": [], "pending_sample": []}
    causes = {}
    for idx, item in enumerate(findings, 1):
        if not isinstance(item, dict):
            raise ValueError(f"Finding {idx} must be an object")
        raw_sev = str(item.get("severity") or "").strip().casefold()
        category = str(item.get("category") or "general").strip().casefold()
        disposition = str(
            item.get("disposition")
            or ("suggest_only" if item.get("preference_only") else "")
        ).strip().casefold()
        state = item.get("state", "finding")
        if state != "finding" and state not in pending:
            raise ValueError(f"Finding {idx}: invalid state")
        if raw_sev == "p3":
            if disposition not in ("", "suggest_only"):
                raise ValueError("P3 is advisory only")
            disposition = "suggest_only"
        is_hard = (
            state in pending or item.get("invalidates_downstream") is True
            or item.get("hard_requirement") is True
            or item.get("missing_evidence") is True
            or item.get("wrong_version") is True
            or category in SEVERE_CATEGORIES
        )
        if is_hard and (raw_sev in MINOR_LEVELS or disposition == "suggest_only"):
            raise ValueError(
                f"Finding {idx}: hard requirement, missing evidence, wrong version, or severe category "
                f"'{category}' cannot be downgraded to minor/suggest_only"
            )
        is_severe = is_hard or raw_sev in SEVERE_LEVELS or item.get("invalidates_downstream") is True
        if not is_severe and raw_sev not in MINOR_LEVELS and raw_sev != "":
            raise ValueError(f"Finding {idx}: unrecognized severity {item.get('severity')!r}")

        owner = str(item.get("owner") or "production").strip()
        location = str(item.get("location") or item.get("timecode") or item.get("segment_id") or f"item_{idx}").strip()
        raw_segs = item.get("segments") if isinstance(item.get("segments"), list) else (
            [item["segment_id"]] if _nonempty_str(item.get("segment_id")) else []
        )
        hit_segs = [s.strip() for s in raw_segs if _nonempty_str(s)]
        phenomenon = str(
            item.get("phenomenon") or item.get("issue") or item.get("note") or item.get("evidence") or ""
        ).strip()
        if not phenomenon:
            raise ValueError(f"Finding {idx}: phenomenon/issue/evidence text required")
        impact = str(item.get("impact") or ("blocks validity or comprehension" if is_severe else "local polish")).strip()

        cause = str(item.get("root_cause") or phenomenon).strip()
        if not cause or (seg_order and (len(raw_segs) != len(hit_segs) or set(hit_segs) - set(seg_order))):
            raise ValueError("Empty root cause or unknown affected segment")
        causes.setdefault(_identity(cause), {"root_cause": cause, "details": []})["details"].append(item)
        if state in pending:
            pending[state].append(item)
        if is_severe or item.get("accumulates_to_blocker") is True:
            evidence = str(item.get("evidence") or phenomenon).strip()
            sev_label = "P0" if raw_sev == "p0" or category in {"safety", "rights", "wrong_version", "science_error", "permission"} else "P1"
            paused_deps = item.get("paused_dependencies")
            if not isinstance(paused_deps, list):
                paused_deps = list(hit_segs)
            hit_segs = list(dict.fromkeys(hit_segs + [s for s in paused_deps if s in seg_deps])) or list(seg_order)
            immediate_actions.append({
                "state": state,
                "root_cause": cause,
                "id": str(item.get("id") or f"BLK-{idx}"),
                "severity": sev_label,
                "category": category,
                "owner": owner,
                "location": location,
                "segments": hit_segs,
                "evidence": evidence,
                "impact": impact,
                "paused_dependencies": list(dict.fromkeys(paused_deps + hit_segs)),
                "interrupt_dependent_work": True,
                "reviewer_self_edits_allowed": False,
            })
            blocked_segment_ids.update(hit_segs)
            if item.get("invalidates_all_following") is True and hit_segs:
                for sid in hit_segs:
                    if sid in seg_order:
                        pos = seg_order.index(sid)
                        if invalidate_following_from is None or pos < invalidate_following_from:
                            invalidate_following_from = pos
            continue

        if not all_complete:
            continue

        eff_disp = disposition if disposition in ("batch_fix", "suggest_only") else "batch_fix"
        if disposition and disposition not in ("batch_fix", "suggest_only"):
            raise ValueError(f"Finding {idx}: invalid minor disposition {disposition!r}")
        key = (owner.casefold(), _identity(cause), eff_disp)
        group = minor_groups.get(key)
        if group is None:
            group = {
                "owner": owner,
                "root_cause": cause,
                "severity": "P3" if eff_disp == "suggest_only" else "P2",
                "disposition": eff_disp,
                "segments": [],
                "locations": [],
                "occurrences": 0,
                "phenomenon": phenomenon,
                "impact": impact,
                "interrupt_playback": False,
                "accumulates_to_blocker": False,
                "_non_escalating": False,
            }
            minor_groups[key] = group
        group["occurrences"] += 1
        if not hit_segs:
            group["_unlocated"] = True
        for s in hit_segs:
            if s not in group["segments"]:
                group["segments"].append(s)
        if location and location not in group["locations"]:
            group["locations"].append(location)
        if item.get("accumulates_to_blocker") is True:
            group["accumulates_to_blocker"] = True
        elif item.get("accumulates_to_blocker") is False:
            group["_non_escalating"] = True

    batched_minor_by_owner = {}
    batch_table = []
    for group in minor_groups.values():
        non_escalating = group.pop("_non_escalating")
        unlocated = group.pop("_unlocated", False)
        span_count = max(len(group["segments"]), len(set(group["locations"])) if unlocated else 0)
        if group["accumulates_to_blocker"] or (
            group["disposition"] == "batch_fix"
            and span_count >= escalate_threshold
            and not non_escalating
        ):
            if unlocated:
                group["segments"] = list(seg_order)
            immediate_actions.append({
                "id": f"ESC-{group['owner']}-{len(immediate_actions) + 1}",
                "severity": "P1",
                "category": "cumulative_escalation",
                "owner": group["owner"],
                "location": ", ".join(group["locations"]) or "multiple",
                "segments": list(group["segments"]),
                "evidence": group["phenomenon"],
                "impact": f"Cumulative defect across {span_count} occurrences/ranges: {group['impact']}",
                "paused_dependencies": list(group["segments"]),
                "interrupt_dependent_work": True,
                "reviewer_self_edits_allowed": False,
                "escalated_from_minor": True,
                "root_cause": group["root_cause"],
            })
            blocked_segment_ids.update(group["segments"])
        elif group["disposition"] == "suggest_only":
            advisory_preferences.append(group)
        else:
            batched_minor_by_owner.setdefault(group["owner"], []).append(group)
            batch_table.append(group)

    unreviewed_dependent = set()
    if seg_order:
        if invalidate_following_from is not None:
            for sid in seg_order[invalidate_following_from + 1:]:
                if sid not in blocked_segment_ids:
                    unreviewed_dependent.add(sid)
        progressed = True
        while progressed:
            progressed = False
            for sid in seg_order:
                if sid in blocked_segment_ids or sid in unreviewed_dependent:
                    continue
                if any(d in blocked_segment_ids or d in unreviewed_dependent for d in seg_deps[sid]):
                    unreviewed_dependent.add(sid)
                    progressed = True

    blocked_ordered = [s for s in seg_order if s in blocked_segment_ids]
    unreviewed_ordered = [s for s in seg_order if s in unreviewed_dependent]
    safe_continue = [
        s for s in seg_order
        if s not in blocked_segment_ids and s not in unreviewed_dependent
    ]
    halted_union = set(blocked_ordered) | set(unreviewed_ordered)
    resume_breakpoint = next((s for s in seg_order if s in halted_union), None)

    return {
        "kind": "review_finding_triage",
        "aggregation_deferred": not all_complete,
        "root_causes": list(causes.values()),
        **pending,
        "has_severe_blockers": bool(immediate_actions),
        "immediate_actions": immediate_actions,
        "batched_minor_by_owner": batched_minor_by_owner,
        "batch_table": batch_table,
        "advisory_preferences": advisory_preferences,
        "continuation": {
            "blocked_segments": blocked_ordered,
            "unreviewed_dependent_segments": unreviewed_ordered,
            "safe_continue_segments": safe_continue,
            "resume_breakpoint": resume_breakpoint,
        },
    }


def _index_segments(state, label):
    segs = state.get("segments")
    if segs is None:
        return [], {}
    if not isinstance(segs, list):
        raise ValueError(f"{label}.segments must be a list")
    order = []
    by_id = {}
    for idx, seg in enumerate(segs, 1):
        if not isinstance(seg, dict) or not _nonempty_str(seg.get("id")):
            raise ValueError(f"{label}.segments[{idx}] requires a nonempty string id")
        sid = seg["id"].strip()
        if sid in by_id:
            raise ValueError(f"{label}.segments duplicate id: {sid}")
        deps = seg.get("depends_on", [])
        if not isinstance(deps, list) or not all(_nonempty_str(d) for d in deps):
            raise ValueError(f"{label}.segments[{sid}].depends_on must be a list of segment ids")
        order.append(sid)
        by_id[sid] = {
            **seg,
            "id": sid,
            "depends_on": [d.strip() for d in deps],
        }
    return order, by_id


def _segment_has_valid_evidence(seg, state):
    if not re.fullmatch("[a-f0-9]{64}", str(seg.get("sha256"))) or (
            "decision" in seg and seg["decision"] != "pass"):
        return False
    verified_flag = seg.get("verified")
    if verified_flag is None:
        verified_flag = seg.get("decision") == "pass" or state.get("verified") is True
    if verified_flag is not True:
        return False
    reviewer = seg.get("reviewer") or state.get("reviewer")
    evidence = seg.get("evidence") or state.get("evidence")
    return _nonempty_str(reviewer) and _nonempty_str(evidence)


def plan_recheck(before, after):
    """Compute scoped revision recheck targets, stalled-defect halts, and evidence-reuse limits."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("before and after states must be objects")

    before_issues = before.get("open_issues") or []
    after_issues = after.get("open_issues") or []
    if not isinstance(before_issues, list) or not isinstance(after_issues, list):
        raise ValueError("open_issues must be a list when supplied")

    prior_causes = {}
    seen_evidence = {}
    for item in before_issues:
        if isinstance(item, dict):
            key = _identity(item.get("root_cause")) or _identity(item.get("id"))
            if key:
                prior_causes[key] = item
                seen_evidence.setdefault(key, set()).add(_evidence_key(item.get("new_evidence")))
    stalled_issues = []
    for item in after_issues:
        if not isinstance(item, dict):
            continue
        key = _identity(item.get("root_cause")) or _identity(item.get("id"))
        if key and key in prior_causes:
            placeholders = {"", "n/a", "none", "pending", "unknown", "tbd", "placeholder"}
            new = _evidence_key(item.get("new_evidence"))
            fresh = (item.get("method_changed") is True and item.get("evidence_verified") is True
                     and _identity(item.get("analysis")) not in placeholders
                     and any(c.isalnum() for c in new) and new not in placeholders and new not in seen_evidence[key])
            stalled_issues.append({
                "requires_root_cause_analysis": True,
                "id": item.get("id") or prior_causes[key].get("id") or key,
                "root_cause": item.get("root_cause") or prior_causes[key].get("root_cause") or key,
                "owner": item.get("owner") or prior_causes[key].get("owner") or "production",
                "method_changed": bool(item.get("method_changed")),
                "halt_blind_retry": not fresh,
                "next_action": (
                    "escalate_root_cause_and_change_method_before_retry"
                    if not fresh
                    else "verify_new_method_on_affected_scope"
                ),
            })

    new_notes = after.get("new_notes", [])
    if not isinstance(new_notes, list):
        raise ValueError("new_notes must be a list when supplied")
    triage_of_notes = triage_findings(new_notes) if new_notes else None
    has_required_note_changes = bool(
        triage_of_notes and (triage_of_notes["has_severe_blockers"] or triage_of_notes["batch_table"])
    )

    before_order, before_segs = _index_segments(before, "before")
    after_order, after_segs = _index_segments(after, "after")

    component_changes = {}
    for sid in after_order:
        a, b = after_segs[sid], before_segs.get(sid, {})
        fields = a.keys() | b.keys()
        changes = sorted(key for key in fields - {"reviewer", "verified", "evidence", "decision", "sha256"}
                         if a.get(key) != b.get(key))
        if changes:
            component_changes[sid] = changes

    same_scope = (before.get("scope") or "episode") == (after.get("scope") or "episode")
    same_top_media = (
        bool(re.fullmatch("[0-9a-f]{64}", str(before.get("media_sha256"))))
        and before.get("media_sha256") == after.get("media_sha256")
    )
    same_segments = (
        bool(after_order)
        and not component_changes
        and before_order == after_order
        and all(
            _nonempty_str(after_segs[sid].get("sha256"))
            and after_segs[sid].get("sha256") == before_segs[sid].get("sha256")
            for sid in after_order
        )
    )
    all_before_verified = (
        all(_segment_has_valid_evidence(before_segs[sid], before) for sid in before_order)
        if before_order
        else (
            before.get("verified") is True
            and _nonempty_str(before.get("reviewer"))
            and _nonempty_str(before.get("evidence"))
            and _nonempty_str(before.get("media_sha256"))
        )
    )

    unresolved = [*before_issues, *after_issues, *(new_notes if has_required_note_changes else [])]
    unlocated = any(not isinstance(item, dict) or not (
        set(item.get("segments") or []) | {item.get("segment_id")}) & set(after_order)
        for item in unresolved)
    context_changed = (any(before.get(k) != after.get(k) for k in
                           ("mechanism_sha256", "dependencies", "episode_id"))
                       or any(dep not in after_segs for seg in after_segs.values() for dep in seg["depends_on"]))
    if (
        same_scope
        and not context_changed
        and not after.get("global_change")
        and not before_issues
        and not after_issues
        and not has_required_note_changes
        and all_before_verified
        and ((same_segments and (same_top_media or not (before.get("media_sha256") or after.get("media_sha256")))) or (not before_order and not after_order and same_top_media))
    ):
        return {
            "kind": "scoped_recheck_plan",
            "mode": "no_reopen",
            "reopen_review": False,
            "changed_segments": [],
            "adjacent_join_segments": [],
            "dependent_segments": [],
            "missing_evidence_segments": [],
            "required_recheck_segments": [],
            "reused_segments": list(after_order),
            "stalled_issues": stalled_issues,
            "halt_blind_retry": any(s["halt_blind_retry"] for s in stalled_issues),
            "advisory_preferences": triage_of_notes["advisory_preferences"] if triage_of_notes else [],
            "claims_full_final_acceptance": False,
            "reason": "Unchanged verified version and scope; advisory preferences do not start a new review round.",
        }

    reordered = ([s for s in before_order if s in after_segs] !=
                 [s for s in after_order if s in before_segs])
    if (not after_order or after.get("global_change") or not same_scope or context_changed
            or reordered or unlocated or (same_segments and not same_top_media and
                                         (before.get("media_sha256") or after.get("media_sha256")))
            or any("mechanism_sha256" in keys for keys in component_changes.values())):
        return {
            "kind": "scoped_recheck_plan",
            "mode": "full_review_required",
            "reopen_review": True,
            "changed_segments": list(after_order),
            "adjacent_join_segments": [],
            "dependent_segments": [],
            "missing_evidence_segments": [
                sid for sid in after_order
                if sid not in before_segs or not _segment_has_valid_evidence(before_segs[sid], before)
            ],
            "required_recheck_segments": list(after_order),
            "reused_segments": [],
            "stalled_issues": stalled_issues,
            "halt_blind_retry": any(s["halt_blind_retry"] for s in stalled_issues),
            "claims_full_final_acceptance": False,
            "reason": "Global change or missing segment decomposition requires full sequential review.",
        }

    prior_failed_segs = set()
    for item in unresolved:
        if isinstance(item, dict):
            if _nonempty_str(item.get("segment_id")):
                prior_failed_segs.add(item["segment_id"].strip())
            if isinstance(item.get("segments"), list):
                prior_failed_segs.update(s.strip() for s in item["segments"] if _nonempty_str(s))

    changed = set()
    missing_evidence = set()
    unchanged_verified_count = 0
    for sid in after_order:
        a_seg = after_segs[sid]
        b_seg = before_segs.get(sid)
        if b_seg is None or not re.fullmatch("[a-f0-9]{64}", str(a_seg.get("sha256"))) or a_seg.get("sha256") != b_seg.get("sha256"):
            changed.add(sid)
        elif sid in prior_failed_segs or sid in component_changes:
            changed.add(sid)
        elif not _segment_has_valid_evidence(b_seg, before):
            missing_evidence.add(sid)
        else:
            unchanged_verified_count += 1

    deleted_before = set(before_order) - set(after_order)
    adjacent = set()
    for idx, sid in enumerate(after_order):
        if sid in changed:
            if idx > 0 and after_order[idx - 1] not in changed:
                adjacent.add(after_order[idx - 1])
            if idx + 1 < len(after_order) and after_order[idx + 1] not in changed:
                adjacent.add(after_order[idx + 1])
    if deleted_before and before_order:
        for b_idx, b_sid in enumerate(before_order):
            if b_sid in deleted_before:
                if b_idx > 0 and before_order[b_idx - 1] in after_segs and before_order[b_idx - 1] not in changed:
                    adjacent.add(before_order[b_idx - 1])
                if (
                    b_idx + 1 < len(before_order)
                    and before_order[b_idx + 1] in after_segs
                    and before_order[b_idx + 1] not in changed
                ):
                    adjacent.add(before_order[b_idx + 1])

    invalidated = set(changed) | set(missing_evidence) | deleted_before
    dependent = set()
    progressed = True
    while progressed:
        progressed = False
        for sid in after_order:
            if sid in invalidated or sid in dependent:
                continue
            if any(d in invalidated or d in dependent for d in after_segs[sid]["depends_on"]):
                dependent.add(sid)
                progressed = True

    required_set = changed | adjacent | dependent | missing_evidence
    required_ordered = [sid for sid in after_order if sid in required_set]
    reused_ordered = [sid for sid in after_order if sid not in required_set]
    total_scale = max(len(before_order), len(after_order))

    if unchanged_verified_count * 2 <= total_scale or not reused_ordered:
        return {
            "kind": "scoped_recheck_plan",
            "mode": "full_review_required",
            "reopen_review": True,
            "changed_segments": [sid for sid in after_order if sid in changed],
            "adjacent_join_segments": [sid for sid in after_order if sid in adjacent],
            "dependent_segments": [sid for sid in after_order if sid in dependent],
            "missing_evidence_segments": [sid for sid in after_order if sid in missing_evidence],
            "required_recheck_segments": list(after_order),
            "reused_segments": [],
            "stalled_issues": stalled_issues,
            "halt_blind_retry": any(s["halt_blind_retry"] for s in stalled_issues),
            "claims_full_final_acceptance": False,
            "reason": "Major rewrite or missing verifiable base evidence exceeds localized recheck bounds.",
        }

    return {
        "kind": "scoped_recheck_plan",
        "mode": "scoped_recheck",
        "changed_inputs": component_changes,
        "reopen_review": True,
        "changed_segments": [sid for sid in after_order if sid in changed],
        "adjacent_join_segments": [sid for sid in after_order if sid in adjacent],
        "dependent_segments": [sid for sid in after_order if sid in dependent],
        "missing_evidence_segments": [sid for sid in after_order if sid in missing_evidence],
        "required_recheck_segments": required_ordered,
        "reused_segments": reused_ordered,
        "stalled_issues": stalled_issues,
        "halt_blind_retry": any(s["halt_blind_retry"] for s in stalled_issues),
        "claims_full_final_acceptance": False,
        "reason": "Recheck only changed ranges, adjacent joins, and affected dependents; final G5 export still requires full normal-speed watch/listen.",
    }


COMPONENTS = {
    "script": ["full_sequential_read", "independent_pause_review", "voice", "captions", "timing", "explanation"],
    "voice": ["source_listening", "joins", "caption_sync", "mix", "expression"],
    "captions": ["text", "safe_area", "contrast", "sync", "expression"],
    "camera": ["framing", "occlusion", "landmarks", "motion", "expression"],
    "lighting": ["materials", "reflections", "readability", "flicker", "expression"],
    "model": ["rights", "engineering", "clearance", "host", "motion", "explanation", "expression"],
    "mechanism": ["science", "story", "all_dependents", "explanation", "expression"],
    "timeline": ["timing", "joins", "voice", "caption_sync", "motion", "expression"],
    "media": ["explanation", "expression"],
}


def evidence_plan(prior, current):
    """Verify actual file snapshots for a single lane. A plan cannot sign G5."""
    from visual_gate import read, evidence, note, formal

    prior_reviews = {}

    def load(path, reviewed):
        root = path.resolve().parent
        doc = read(path)
        formal(doc)
        lane = doc["lane"]
        if (not doc["segments"] or not _nonempty_str(doc["producer"]) or doc["kind"] != "review_scope_v1" or lane not in ("explanation", "expression")
                or not _nonempty_str(doc["episode_id"]) or not _nonempty_str(doc["scope"])):
            raise ValueError("Identify the episode, lane and scope")
        state = dict(episode_id=doc["episode_id"], scope=[lane, doc["scope"]],
                     global_change=doc.get("global_change", False),
                     open_issues=doc.get("open_issues", []), new_notes=doc.get("new_notes", []), segments=[])
        _index_segments(doc, lane)
        for row in doc["segments"]:
            sources = row["inputs"]
            if set(sources) != set(COMPONENTS):
                raise ValueError("Incomplete component map")
            values = {}
            for key, ref in sources.items():
                if ref is None and key in ("voice", "captions", "model", "lighting", "camera"):
                    values[key + "_sha256"] = None
                    continue
                if not evidence(root, ref).stat().st_size:
                    raise ValueError("Empty component evidence")
                values[key + "_sha256"] = ref["sha256"]
            segment = dict(id=row["id"], depends_on=row["depends_on"], sha256=values["media_sha256"], **values)
            if not reviewed and "review" in row:
                if row["id"] not in prior_reviews or row["review"] != prior_reviews[row["id"]]:
                    raise ValueError("Current review must be omitted or match the verified prior reference")
                evidence(root, row["review"])
            if reviewed:
                prior_reviews[row["id"]] = row["review"]
                record = read(evidence(root, row["review"]))
                formal(record)
                note(record["observation"], "prior independent finding")
                if (record["kind"] != "segment_review_v1" or record["decision"] != "pass"
                        or record["independent"] is not True or record["revoked"] is not False
                        or record["blockers"] != [] or record["lane"] != lane
                        or record["episode_id"] != doc["episode_id"] or record["scope"] != doc["scope"]
                        or record["segment_id"] != row["id"] or record["inputs"] != sources
                        or record["depends_on"] != row["depends_on"]
                        or record["reviewer"].strip().casefold() in ("", "unknown", "pending",
                                                                   doc["producer"].strip().casefold())):
                    raise ValueError("Stale or incomplete prior segment review")
                segment.update(verified=True, reviewer=record["reviewer"], evidence=row["review"]["sha256"])
            state["segments"].append(segment)
        return state

    before = load(prior, True)
    after = load(current, False)
    plan = plan_recheck(before, after)
    old = {s["id"]: s for s in before["segments"]}
    impacts = {}
    for row in after["segments"]:
        prior_row = old.get(row["id"], {})
        changed = [key for key in COMPONENTS if row[key + "_sha256"] != prior_row.get(key + "_sha256")]
        if changed:
            impacts[row["id"]] = dict(changed=changed,
                                      checks=sorted({check for k in changed for check in COMPONENTS[k]}))
    plan.update(component_impacts=impacts, lane=after["scope"][0], formal_evidence=False)
    return plan


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    normalize = sub.add_parser("normalize-text")
    normalize.add_argument("input")
    normalize.add_argument("output")
    delta = sub.add_parser("compare")
    delta.add_argument("before")
    delta.add_argument("after")
    triage_cmd = sub.add_parser("triage")
    triage_cmd.add_argument("findings")
    triage_cmd.add_argument("--escalate-threshold", type=int, default=None)
    recheck_cmd = sub.add_parser("recheck-plan")
    recheck_cmd.add_argument("before")
    recheck_cmd.add_argument("after")
    evidence_cmd = sub.add_parser("evidence-plan")
    evidence_cmd.add_argument("before", type=Path)
    evidence_cmd.add_argument("after", type=Path)
    args = parser.parse_args(argv)

    def read(path):
        def unique(pairs):
            if len(pairs) != len(dict(pairs)):
                raise ValueError("Conflicting duplicate fields in review payload")
            return dict(pairs)
        return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique)

    if args.command == "evidence-plan":
        print(json.dumps(evidence_plan(args.before, args.after), ensure_ascii=False, indent=2))
    elif args.command == "compare":
        print(json.dumps(compare(read(args.before), read(args.after)), ensure_ascii=False, indent=2))
    elif args.command == "triage":
        print(json.dumps(triage_findings(read(args.findings), escalate_threshold=args.escalate_threshold),
                         ensure_ascii=False, indent=2))
    elif args.command == "recheck-plan":
        print(json.dumps(plan_recheck(read(args.before), read(args.after)), ensure_ascii=False, indent=2))
    else:
        data = normalize_channels(read(args.input))
        with Path(args.output).open("x", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, AttributeError, TypeError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
