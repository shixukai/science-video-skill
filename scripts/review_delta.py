#!/usr/bin/env python3
"""Compare stage contexts, derive text-channel coverage, triage findings, or plan scoped rechecks.

Never writes approval or substitutes localized rechecks for full final-export G5 acceptance.
"""
import argparse
import copy
import json
import re
import subprocess
import unicodedata
from pathlib import Path
import sys
from stage_checks import context_sha256, GATES
from review_impact import (Evidence, MINOR_LEVELS, classify, evidence_state, evidence_withheld,
                           has_observation, structured_impact)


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
    reviewers, tasks = set(), set()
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
        task = _identity(entry.get("review_task_id"))
        if task and task in tasks:
            raise ValueError("Duplicate review task in independent passes")
        if task:
            tasks.add(task)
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
        combined = [f for f in combined if isinstance(f, dict) and classify(f) != "minor"]
    if not all_complete and not combined and not payload.get("allow_early_severe_alert", False):
        raise ValueError(
            "Independent initial reviews must complete in isolation before aggregating minor summaries"
        )
    return combined, segments, all_complete


def triage_findings(payload, *, escalate_threshold=None):
    """Triage review findings by actual impact and deduplicate minor items into one batch table."""
    structured = isinstance(payload, dict) and structured_impact(payload)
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
    sample_actions = []
    sample_segment_ids = set()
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
    pending = {"pending_evidence": [], "pending_sample": [], "pending_requirement": []}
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
        result = classify(item, structured=structured)
        if result == "cumulative_blocker":
            result = "blocker"
        state = result if result in pending else "finding"
        if raw_sev == "p3":
            if disposition not in ("", "suggest_only"):
                raise ValueError("P3 is advisory only")
            disposition = "suggest_only"
        if result != "minor" and (raw_sev in MINOR_LEVELS or disposition in ("suggest_only", "batch_fix")
                                  or item.get("preference_only") is True):
            raise ValueError(
                f"Finding {idx}: hard requirement, missing evidence, wrong version, or severe category "
                f"'{category}' cannot be downgraded to minor/suggest_only"
            )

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
        impact = str(item.get("impact") or {
            "blocker": phenomenon, "pending_sample": "check at the scheduled sample",
            "pending_evidence": "required evidence missing", "pending_requirement": "unmet delivery requirement", "minor": "local polish",
        }[result]).strip()

        cause = str(item.get("root_cause") or phenomenon).strip()
        if not cause or (seg_order and (len(raw_segs) != len(hit_segs) or set(hit_segs) - set(seg_order))):
            raise ValueError("Empty root cause or unknown affected segment")
        causes.setdefault(_identity(cause), {"root_cause": cause, "details": []})["details"].append(item)
        if state in pending:
            pending[state].append({**item, "state": state})
        if result != "minor":
            evidence = str(item.get("evidence") or phenomenon).strip()
            sample = result == "pending_sample"
            paused_deps = item.get("paused_dependencies", hit_segs)
            if not isinstance(paused_deps, list) or not all(_nonempty_str(d) for d in paused_deps):
                raise ValueError("paused_dependencies must list segment IDs")
            paused_deps = [s.strip() for s in paused_deps]
            if seg_order and set(paused_deps) - set(seg_order):
                raise ValueError("Unknown paused segment dependency")
            hit_segs = list(dict.fromkeys(hit_segs + [s for s in paused_deps if s in seg_deps]))
            if not hit_segs and not sample:
                if location in seg_deps:
                    hit_segs = [location]
                elif seg_order and result in ("blocker", "pending_requirement") and (structured or structured_impact(item)):
                    raise ValueError("Locate the P0 in the affected segments before assigning repairs")
                else:
                    # Legacy failures and missing prerequisites cannot be silently cleared.
                    hit_segs = list(seg_order)
            actions = sample_actions if sample else immediate_actions
            actions.append({
                "state": state,
                "root_cause": cause,
                "id": str(item.get("id") or (f"SAMPLE-{idx}" if sample else f"BLK-{idx}")),
                "severity": {"blocker": "P0", "pending_sample": "P1", "pending_evidence": None, "pending_requirement": None}[result],
                "next_action": {"blocker": "resolve_blocker", "pending_sample": "inspect_at_planned_sample",
                                "pending_evidence": "obtain_prerequisite", "pending_requirement": "meet_requirement"}[result],
                "category": category,
                "owner": owner,
                "location": location,
                "segments": hit_segs,
                "evidence": evidence,
                "impact": impact,
                "paused_dependencies": [] if sample else list(dict.fromkeys(paused_deps + hit_segs)),
                "interrupt_dependent_work": not sample,
                "reviewer_self_edits_allowed": False,
            })
            if sample:
                if seg_order and not hit_segs:
                    raise ValueError("Locate the sample risk in the supplied segments before scoping acceptance")
                sample_segment_ids.update(hit_segs)
                continue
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
                "repair_required": False,
                "accumulates_to_blocker": False,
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

    batched_minor_by_owner = {}
    batch_table = []
    for group in minor_groups.values():
        unlocated = group.pop("_unlocated", False)
        span_count = max(len(group["segments"]), len(set(group["locations"])) if unlocated else 0)
        group["repeated"] = span_count >= escalate_threshold
        if group["disposition"] == "suggest_only":
            advisory_preferences.append(group)
        else:
            batched_minor_by_owner.setdefault(group["owner"], []).append(group)
            batch_table.append(group)

    def affected(seeds):
        result = set(seeds)
        while True:
            added = {s for s, deps in seg_deps.items() if s not in result and result.intersection(deps)}
            if not added:
                return result
            result.update(added)

    following = set(seg_order[invalidate_following_from + 1:]) if invalidate_following_from is not None else set()
    stopped = affected(blocked_segment_ids | following)
    blocked_ordered = [s for s in seg_order if s in blocked_segment_ids]
    unreviewed_ordered = [s for s in seg_order if s in stopped and s not in blocked_segment_ids]
    # Only acceptance and expansion wait for the sample. A hard stop always takes priority.
    waiting = affected(sample_segment_ids) - stopped
    for action in sample_actions:
        withheld = [s for s in action["segments"] if s in stopped]
        action["withheld_segments"] = withheld
        if withheld:
            action["next_action"] = "resolve_prerequisites_before_affected_test"
    halted_union = stopped | waiting
    safe_continue = [s for s in seg_order if s not in halted_union]
    resume_breakpoint = next((s for s in seg_order if s in halted_union), None)

    return {
        "kind": "review_finding_triage",
        "aggregation_deferred": not all_complete,
        "root_causes": list(causes.values()),
        **pending,
        "has_severe_blockers": any(action["severity"] == "P0" for action in immediate_actions),
        "has_acceptance_holds": bool(immediate_actions or sample_actions or not all_complete),
        "sample_actions": sample_actions,
        "grants_authorization": False,
        "formal_evidence": False,
        "immediate_actions": immediate_actions,
        "batched_minor_by_owner": batched_minor_by_owner,
        "batch_table": batch_table,
        "advisory_preferences": advisory_preferences,
        "continuation": {
            "blocked_segments": blocked_ordered,
            "awaiting_sample_segments": [s for s in seg_order if s in waiting],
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


def _has_review_evidence(seg, state):
    """An explicitly missing segment observation takes precedence over global defaults."""
    if not _nonempty_str(seg.get("reviewer", state.get("reviewer"))) or evidence_withheld(seg):
        return False
    for key in ("evidence", "observation"):
        source = seg if key in seg else state
        if key == "observation" and key not in source:
            continue
        if not has_observation(source.get(key), record=source, citation=key == "evidence"):
            return False
    return True


def _segment_has_valid_evidence(seg, state):
    if not re.fullmatch("[a-f0-9]{64}", str(seg.get("sha256"))) or (
            "decision" in seg and seg["decision"] != "pass"):
        return False
    verified_flag = seg.get("verified")
    if verified_flag is None:
        verified_flag = seg.get("decision") == "pass" or state.get("verified") is True
    if verified_flag is not True:
        return False
    return _has_review_evidence(seg, state)


def _open_finding(issue):
    """A retry record may identify only a cause. Keep that scope pending without inventing a grade."""
    if not isinstance(issue, dict):
        raise ValueError("Each open issue must be an object")
    finding = dict(issue)
    if not any(finding.get(k) for k in ("phenomenon", "issue", "note", "evidence")):
        finding["issue"] = finding.get("root_cause") or finding.get("id")
    if (not finding.get("severity") and not finding.get("disposition")
            and finding.get("preference_only") is not True and "impact_checks" not in finding
            and finding.get("state", "finding") == "finding"):
        finding["state"] = "pending_evidence"
    return finding


def _snapshot_triage(state):
    """Use the snapshot's own graph, including explicit holds and forward invalidation."""
    notes = state.get("new_notes", [])
    issues = state.get("open_issues", [])
    if not isinstance(notes, list) or not isinstance(issues, list):
        raise ValueError("new_notes and open_issues must be lists")
    findings = [*notes, *(_open_finding(issue) for issue in issues)]
    payload = {"findings": findings, "segments": state.get("segments", []) if findings else []}
    if "impact_version" in state:
        payload["impact_version"] = state["impact_version"]
    return triage_findings(payload)


def retry_decisions(before, after):
    """Count observed failed review rounds, never reviewers, versions or edits.

    Keep an issue linked by any stable ID or original cause as its wording evolves.
    An unlabeled legacy pair can require diagnosis but cannot prove three rounds.
    """
    from review_playback import policy
    rules = policy()["review_operations"]
    events, aliases = [], {}

    def find(key):
        aliases.setdefault(key, key)
        while aliases[key] != key:
            aliases[key] = aliases[aliases[key]]
            key = aliases[key]
        return key

    def round_key(value):
        return str(value) if type(value) is int and value > 0 else _identity(value)

    def add(item, fallback, current=False):
        if not isinstance(item, dict):
            raise ValueError("Invalid retry observation")
        if item.get("status") in ("planned", "unreviewed", "cancelled", "resolved", "pass", "passed"):
            return
        if classify(_open_finding(item)) == "minor":
            return
        keys = [("cause" if k in ("root_cause", "original_cause") else "id", _evidence_key(item[k]))
                for k in ("root_cause", "original_cause", "root_cause_id", "feedback_id", "id")
                if _identity(item.get(k))]
        if not keys and (item.get("progress") is False or item.get("no_progress") is True):
            raise ValueError("Review retry held: no progress, identify the issue and change method")
        if not keys:
            if current or fallback:
                return
            raise ValueError("Identify the original cause or issue")
        for key in keys[1:]:
            aliases[find(key)] = find(keys[0])
        rid = round_key(item.get("round_id")) or fallback
        if not rid:
            raise ValueError("Identify the actual review round in review_history")
        events.append((keys[0], rid, item, current))

    for side, state in enumerate((before, after)):
        history = state.get("review_history", [])
        if not isinstance(history, list):
            raise ValueError("review_history must be a list")
        for row in history:
            if not isinstance(row, dict):
                raise ValueError("Invalid review history")
            if row.get("status") in ("planned", "unreviewed", "pending", "cancelled", "resolved", "passed", "pass"):
                continue
            if not any(k in row for k in ("open_issues", "new_notes", "root_cause", "root_cause_id", "feedback_id", "round_id")):
                # Descriptive historical metadata supplies neither review rounds nor clearance.
                continue
            if "open_issues" not in row and "new_notes" not in row:
                add(row, round_key(row.get("round_id")))
            else:
                for key in ("open_issues", "new_notes"):
                    items = row.get(key, [])
                    if not isinstance(items, list):
                        raise ValueError("Invalid review history issues")
                    for item in items:
                        add(item, round_key(row.get("round_id")))
        for key in ("open_issues", "new_notes"):
            items = state.get(key, [])
            if not isinstance(items, list):
                raise ValueError("Invalid current review issues")
            for item in items:
                add(item, round_key(state.get("round_id")) or ("legacy", side), bool(side))

    groups = {}
    for key, rid, item, current in events:
        group = groups.setdefault(find(key), {"rounds": {}, "current": {}})
        if current:
            group["current"].setdefault(rid, []).append(item)
        group["rounds"].setdefault(rid, []).append(item)
    decisions = []
    for group in groups.values():
        rounds, current = group["rounds"], group["current"]
        if not current:
            continue
        real = {rid for rid in rounds if isinstance(rid, str)}
        # An undated restatement is not another round. If different current
        # round IDs compete, only an explicit selection can establish freshness.
        selected = real.intersection(current)
        latest = round_key(after.get("round_id"))
        if latest not in selected:
            latest = next(iter(selected)) if len(selected) == 1 else None
        if not real:
            latest = ("legacy", 1)
        no_progress = any(row.get("progress") is False or row.get("no_progress") is True
                          or row.get("progress") in ("none", "stalled", "no_progress")
                          for rows in rounds.values() for row in rows)
        count = len(real) or len(rounds)
        if count < rules["unresolved_rounds_before_analysis"] and not no_progress:
            continue
        earlier = {_evidence_key(row.get("new_evidence")) for rid, rows in rounds.items()
                   if rid != latest and (not real or rid in real) for row in rows}
        # A complete, verified account can accompany other observations of the
        # same round. Never splice incomplete statements into a synthetic receipt.
        candidates = [row for rows in current.values() for row in rows]
        proofs = [row for row in rounds.get(latest, [])
                  if row.get("method_changed") is True and row.get("evidence_verified") is True
                  and has_observation(row.get("analysis"))
                  and has_observation(row.get("new_evidence"), record=row, citation=True)
                  and _evidence_key(row.get("new_evidence")) not in earlier]
        fresh = bool(proofs)
        item = min(proofs or candidates, key=lambda row: json.dumps(row, sort_keys=True, ensure_ascii=False))
        stop = (rules["stop_on_no_progress"] and no_progress) or len(real) >= rules["stop_original_method_by_round"]
        decisions.append(dict(id=item.get("id"), root_cause=item.get("root_cause") or item.get("id"),
            owner=item.get("owner") or "production", unresolved_rounds=len(real), requires_root_cause_analysis=True,
            method_changed=item.get("method_changed") is True, halt_blind_retry=stop or not fresh,
            stop_original_method=stop, grants_authorization=False,
            next_action=("stop_original_method_and_report_to_creator" if stop else
                         "verify_new_method_on_affected_scope" if fresh else
                         "escalate_root_cause_and_change_method_before_retry")))
    return decisions


def plan_recheck(before, after):
    """Compute scoped revision recheck targets, stalled-defect halts, and evidence-reuse limits."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("before and after states must be objects")

    prior_notes = _snapshot_triage(before)
    triage_of_notes = _snapshot_triage(after)
    stalled_issues = retry_decisions(before, after) if before.get("episode_id") == after.get("episode_id") else []
    global_change = any(after.get(k) for k in ("global_change", "major_change", "global_mix",
                                               "global_remix", "timing_changed", "timeline_changed"))

    before_order, before_segs = _index_segments(before, "before")
    after_order, after_segs = _index_segments(after, "after")
    holds, sample_ids = set(), set()
    for report in (prior_notes, triage_of_notes):
        scope = report["continuation"]
        holds.update(scope["blocked_segments"])
        holds.update(scope["unreviewed_dependent_segments"])
        sample_ids.update(scope["awaiting_sample_segments"])
    sample_ids -= holds

    component_changes = {}
    for sid in after_order:
        a, b = after_segs[sid], before_segs.get(sid, {})
        fields = a.keys() | b.keys()
        changes = sorted(key for key in fields - {"skill_version", "reviewer", "verified", "evidence", "observation", "decision", "sha256"}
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
            and _has_review_evidence(before, before)
            and _nonempty_str(before.get("media_sha256"))
        )
    )

    context_changed = (any("timeline_sha256" in changes
                           for changes in component_changes.values()) or any(before.get(k) != after.get(k) for k in
                           ("mechanism_sha256", "dependencies", "episode_id"))
                       or any(dep not in after_segs for seg in after_segs.values() for dep in seg["depends_on"]))
    if (
        same_scope
        and not context_changed
        and not global_change
        and not prior_notes["has_acceptance_holds"]
        and not triage_of_notes["has_acceptance_holds"]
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
            "advisory_preferences": triage_of_notes["advisory_preferences"],
            "claims_full_final_acceptance": False,
            "reason": "Unchanged verified version and scope. Minor notes and preferences do not reopen review.",
        }

    reordered = ([s for s in before_order if s in after_segs] !=
                 [s for s in after_order if s in before_segs])
    if (not after_order or global_change or not same_scope or context_changed
            or reordered or (same_segments and not same_top_media and
                                          (before.get("media_sha256") or after.get("media_sha256")))):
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

    changed = set()
    missing_evidence = set()
    for sid in after_order:
        a_seg = after_segs[sid]
        b_seg = before_segs.get(sid)
        if b_seg is None or not re.fullmatch("[a-f0-9]{64}", str(a_seg.get("sha256"))) or a_seg.get("sha256") != b_seg.get("sha256"):
            changed.add(sid)
        elif sid in component_changes:
            changed.add(sid)
        elif not _segment_has_valid_evidence(b_seg, before):
            missing_evidence.add(sid)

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

    # An outstanding finding is not an edit. Carry its scope across both dependency graphs.
    invalidated = changed | missing_evidence | deleted_before | sample_ids | holds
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

    required_set = invalidated | adjacent | dependent
    required_ordered = [sid for sid in after_order if sid in required_set]
    reused_ordered = [sid for sid in after_order if sid not in required_set]
    sample_only = bool(sample_ids) and not (changed or deleted_before or missing_evidence or holds)

    if not reused_ordered and not sample_only:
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
            "reason": "Every range needs verification. Retain the scope of each check.",
        }

    return {
        "kind": "scoped_recheck_plan",
        "mode": "scoped_recheck",
        "blocked_note_segments": [sid for sid in after_order if sid in holds],
        "pending_sample_segments": [sid for sid in after_order if sid in sample_ids],
        "changed_inputs": component_changes,
        "reopen_review": not sample_only,
        "changed_segments": [sid for sid in after_order if sid in changed],
        "adjacent_join_segments": [sid for sid in after_order if sid in adjacent],
        "dependent_segments": [sid for sid in after_order if sid in dependent],
        "missing_evidence_segments": [sid for sid in after_order if sid in missing_evidence],
        "required_recheck_segments": required_ordered,
        "reused_segments": reused_ordered,
        "stalled_issues": stalled_issues,
        "halt_blind_retry": any(s["halt_blind_retry"] for s in stalled_issues),
        "claims_full_final_acceptance": False,
        "reason": ("Use the planned sample for the outstanding question. No separate review."
                   if sample_only else "Check changed ranges, joins, evidence gaps and affected dependents."),
    }


COMPONENTS = {
    "script": ["independent_pause_review", "joins", "voice", "captions", "timing", "explanation"],
    "voice": ["source_listening", "joins", "caption_sync", "mix", "expression"],
    "captions": ["text", "safe_area", "contrast", "sync", "expression"],
    "camera": ["framing", "occlusion", "landmarks", "motion", "expression"],
    "lighting": ["materials", "reflections", "readability", "flicker", "expression"],
    "model": ["rights", "engineering", "clearance", "host", "motion", "explanation", "expression"],
    "mechanism": ["science", "story", "all_dependents", "explanation", "expression"],
    "timeline": ["timing", "joins", "voice", "caption_sync", "motion", "expression"],
    "media": ["explanation", "expression"],
}


def _sample_has_audio(path):
    """Check the actual local segment used for a playback resolution."""
    try:
        run = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                              "-count_frames", "-show_entries", "stream=codec_type,nb_read_frames",
                              "-of", "json", str(path)], capture_output=True, stdin=subprocess.DEVNULL,
                             check=True, timeout=180)
    except subprocess.SubprocessError as exc:
        raise ValueError("Cannot decode the resolution sample") from exc
    streams = json.loads(run.stdout)["streams"]
    video = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if (run.stderr or len(video) != 1 or int(video[0].get("nb_read_frames", 0)) < 2
            or any(int(s.get("nb_read_frames", 0)) < 1 for s in audio)):
        raise ValueError("Missing motion or invalid sample streams")
    return bool(audio)


def _resolved_samples(root, references, prior_hash, before, after, media):
    """Only independent, file-bound playback receipts can retire a prior sample question."""
    from visual_gate import evidence, formal, note, read

    if not isinstance(references, list):
        raise ValueError("sample_resolutions must be a list")
    _, old = _index_segments(before, "before")
    _, new = _index_segments(after, "after")
    seen, resolved = set(), set()
    audio = {}
    for ref in references:
        receipt = read(evidence(root, ref))
        formal(ref, receipt)
        if any(evidence_withheld(r) or r.get("active", True) is not True or r.get("decision", "pass") != "pass"
               or r.get("blockers", []) != [] for r in (receipt, ref)):
            raise ValueError("Inactive or conflicting sample resolution")
        index = receipt.get("note_index")
        reviewer = _identity(receipt.get("reviewer"))
        from review_playback import continuous
        speed_ok = continuous(receipt)
        if (type(index) is not int or not 0 <= index < len(before["new_notes"]) or index in seen
                or receipt.get("kind") != "sample_resolution_v1"
                or receipt.get("prior_snapshot_sha256") != prior_hash
                or receipt.get("episode_id") != before["episode_id"] or before["episode_id"] != after["episode_id"]
                or [receipt.get("lane"), receipt.get("scope")] != before["scope"] or before["scope"] != after["scope"]
                or receipt.get("independent") is not True or receipt.get("revoked") is not False
                or receipt.get("decision") != "pass" or receipt.get("blockers") != []
                or evidence_state(reviewer) is Evidence.UNAVAILABLE
                or reviewer in {_identity(before["producer"]), _identity(after["producer"])}
                or not speed_ok):
            raise ValueError("Invalid or stale independent sample resolution")
        seen.add(index)
        original = before["new_notes"][index]
        report = _snapshot_triage(dict(before, new_notes=[original], open_issues=[]))
        required = report["continuation"]["awaiting_sample_segments"]
        rows = receipt.get("observations")
        if (not required or not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows)
                or [r.get("segment_id") for r in rows] != required):
            raise ValueError("Resolution must cover exactly the prior sample risk and its dependents")
        complete = True
        for row in rows:
            sid = row["segment_id"]
            seg = old[sid]
            if (sid not in new or any(seg[key] != new[sid][key] for key in
                                      ["depends_on", *(k + "_sha256" for k in COMPONENTS)])
                    or row.get("media_sha256") != seg["media_sha256"] or row.get("watched") is not True
                    or type(row.get("heard")) is not bool or (seg["voice_sha256"] and not row["heard"])):
                raise ValueError("Missing playback evidence or changed sample inputs for " + sid)
            for key in ("full_width", "phone", "sound"):
                result = evidence_state(row.get(key), record=row)
                if result is Evidence.UNAVAILABLE:
                    raise ValueError("Missing playback evidence for " + sid + " " + key)
                if result is Evidence.UNCLEAR:
                    complete = False
                else:
                    note(row[key], "sample " + key)
            if seg["media_sha256"] not in audio:
                audio[seg["media_sha256"]] = _sample_has_audio(media[sid])
            if row["heard"] != audio[seg["media_sha256"]]:
                raise ValueError("Sample hearing declaration differs from the actual audio stream")
        # Leave an unclear observation on its original hold without disturbing other receipts.
        if complete:
            resolved.add(index)
    return resolved


def evidence_plan(prior, current):
    """Verify actual file snapshots for a single lane. A plan cannot sign G5."""
    from visual_gate import read, evidence, note, formal, digest

    prior_reviews = {}
    current_media = {}

    def load(path, reviewed):
        root = path.resolve().parent
        doc = read(path)
        formal(doc)
        lane = doc["lane"]
        if (not doc["segments"] or not _nonempty_str(doc["producer"]) or doc["kind"] != "review_scope_v1" or lane not in ("explanation", "expression")
                or not _nonempty_str(doc["episode_id"]) or not _nonempty_str(doc["scope"])):
            raise ValueError("Identify the episode, lane and scope")
        state = dict(episode_id=doc["episode_id"], producer=doc["producer"], scope=[lane, doc["scope"]],
                     sample_resolutions=doc.get("sample_resolutions", []),
                     global_change=any(doc.get(k) for k in ("global_change", "major_change", "global_mix",
                                                           "global_remix", "timing_changed", "timeline_changed")),
                     review_history=doc.get("review_history", []), round_id=doc.get("round_id"),
                     open_issues=doc.get("open_issues", []), new_notes=doc.get("new_notes", []), segments=[])
        if "impact_version" in doc:
            state["impact_version"] = doc["impact_version"]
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
                component = evidence(root, ref)
                if not component.stat().st_size:
                    raise ValueError("Empty component evidence")
                if key == "media" and not reviewed:
                    current_media[row["id"]] = component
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
                observed = (not evidence_withheld(row["review"])
                            and has_observation(record.get("observation"), record=record))
                if observed:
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
                segment.update(verified=observed, reviewer=record["reviewer"], evidence=row["review"]["sha256"])
            state["segments"].append(segment)
        return state

    prior_hash = digest(prior)
    before = load(prior, True)
    after = load(current, False)
    resolved = _resolved_samples(current.resolve().parent, after["sample_resolutions"], prior_hash,
                                 before, after, current_media)
    if digest(prior) != prior_hash:
        raise ValueError("Prior snapshot changed during verification")
    if resolved:
        before["new_notes"] = [n for i, n in enumerate(before["new_notes"]) if i not in resolved]
    plan = plan_recheck(before, after)
    old = {s["id"]: s for s in before["segments"]}
    impacts = {}
    for row in after["segments"]:
        prior_row = old.get(row["id"], {})
        changed = [key for key in COMPONENTS if row[key + "_sha256"] != prior_row.get(key + "_sha256")]
        if changed:
            impacts[row["id"]] = dict(changed=changed,
                                      checks=sorted({check for k in changed for check in COMPONENTS[k]}))
    plan.update(component_impacts=impacts, lane=after["scope"][0], formal_evidence=False,
                resolved_sample_indices=sorted(resolved))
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
    triage_cmd.add_argument("--escalate-threshold", type=int, default=None,
                            help="Flag recurring polish for batching. Frequency alone cannot establish harm.")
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
