"""Validate declared playback and narrowly scoped reuse. Never infer perception."""
from fractions import Fraction
import json
import re
from pathlib import Path
import subprocess
import unicodedata

import evidence_scope
from review_impact import Evidence, evidence_state, evidence_withheld, has_observation


def policy():
    return json.loads((Path(__file__).resolve().parents[1] / "config/production-policy.json")
                      .read_text(encoding="utf-8"))


def identity(value):
    if not isinstance(value, str):
        return ""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return " ".join("".join(c for c in normalized if unicodedata.category(c) != "Cf").split())


def independent(data, record):
    from stage_checks import obj
    roles = obj(obj(data.get("brief")).get("roles"))
    authors = {identity(roles.get(k)) for k in ("producer", "science_editor", "director",
                                               "art_animation", "audio_caption")}
    return (identity(record.get("reviewer")) not in authors | {"", "user", "producer", "unknown", "pending"}
            and record.get("independent", True) is True
            and record.get("independent_of_generation_context", True) is True
            and record.get("self_review", False) is False)


# Exclusive diagnostic methods remain inadmissible even when a form claims AV.
_DIAGNOSTIC_ONLY = re.compile(
    r"(?:仅|只)(?:检查|核对)?(?:波形|截图)|\b(?:waveforms?|screenshots?|frames?) only\b")


def unavailable_observation(row):
    """Interpret reported findings separately from the capability declaration."""
    if row.get("method") == "unchanged_reuse" or (
            isinstance(row.get("viewing"), dict) and row["viewing"].get("method") == "unchanged_reuse"):
        # A statement about no fresh playback is expected. The original observation
        # and the verified mapping are checked separately by validate_local.
        return False
    for field in ("note", "observation", "evidence"):
        value = row.get(field)
        if isinstance(value, str) and value and (
                evidence_state(value, citation=True) is Evidence.UNAVAILABLE
                or _DIAGNOSTIC_ONLY.search(identity(value))):
            return True
    return False


def review_hold(r):
    """Explicit negatives on an active record override a pass. Pending templates stay neutral."""
    if not isinstance(r, dict):
        return False
    status = identity(r.get("status"))
    if status in ("fail", "failed", "blocked", "needs_changes", "rejected", "open", "unresolved",
                  "pending_evidence", "missing_evidence") or evidence_scope.veto(r):
        return True
    if evidence_withheld(dict(r, status="") if status == "pending" else r):
        return True
    if any(r.get(k) for k in ("blockers", "unresolved_blockers", "unresolved_risks", "unreviewed", "unreviewed_ranges",
                             "gaps", "unheard_ranges", "unwatched_ranges", "diagnostic_only",
                             "offline", "segmented", "separate_tracks")):
        return True
    if r.get("actual_media_inspected") is False and status in ("pass", "passed", "completed"):
        return True
    return False


# Capability is a declaration, not a search for suspicious words in an observation.
# Read the entire declaration. A recognizable prefix cannot authorize an unknown suffix.
_CHANNELS = {
    "visual": ("visual_review_capable", ("watched", "actual_viewed", "actually_watched")),
    "audio": ("audio_review_capable", ("heard", "actually_heard", "actual_heard")),
}
# Canonical labels and compatible affirmative descriptions of the same channels.
_AV = re.compile(
    r"(?:(?:human|actual|full|continuous|normal speed|1x|synchronized|can) )*"
    r"(?:av|a/v|audio ?visual|audio (?:and |with )?video|video (?:and |with )?audio|"
    r"watch(?:ed)? and listen(?:ed)?|visual and audio)"
    r"(?: (?:playback|review|reviewer|inspection|capability|capable|enabled))*"
    r"|(?:具备|可以|能够|支持|真人|人工|可|能|已|实际|全程|完整|连续|正常|原速|常速|同步|1倍速)*"
    r"(?:视听|音画|音视频|有声视频|实看实听|看听|看和听|观看并收听|能看能听|可看可听|"
    r"(?:看|观看|看到|看见)(?:视频|画面)?(?:并|且|和|与|同时)*(?:能|可|实际)?(?:听|听到|听取|收听)(?:声音|音频|旁白)?)"
    r"(?:能力|播放|审片|审查|检查|均可|正常|可用|完整)*")
_AUDIO = re.compile(r"(?:(?:human|actual|continuous|full) )*(?:audio|listening|hearing)"
                    r"(?: (?:playback|review|capability|capable|enabled))*"
                    r"|(?:具备|能|可|实际|全程|完整|连续|正常)*(?:实听|听音|听到声音|音频播放|听觉)(?:能力|正常|可用)*")


def capability_ok(row, *, audio=False, required=True):
    """Each supplied claim must be affirmative. No inference from file streams or job titles."""
    channels = {"audio"} if audio else set(_CHANNELS)
    declared = set()
    for name in channels:
        key = _CHANNELS[name][0]
        if key in row:
            if row[key] is not True:
                return False
            declared.add(name)
    if "capability" in row:
        value = identity(row["capability"])
        value = re.sub(r"[_-]+", " ", value).strip(" .。")
        value = re.sub(r"\s*(?:\+|&)\s*", " and ", value)
        if _AV.fullmatch(value):
            declared.update(_CHANNELS)
        elif _AUDIO.fullmatch(value):
            declared.add("audio")
        else:
            return False
    return (not required and not declared) or channels <= declared


def consistent_playback(row, *, audio=False, reuse=False):
    """A parent may omit detail. Its explicit claims must agree with the selected playback."""
    expected = not reuse
    for name, (_, actions) in _CHANNELS.items():
        if audio and name == "visual":
            continue
        if any(row[k] is not expected for k in actions if k in row):
            return False
    if any(row[k] is not expected for k in ("continuous", "normal_speed_continuous_av") if k in row):
        return False
    return capability_ok(row, audio=audio, required=False)


def paired_playback(parent, view):
    """Compare only one responsibility and its own media, not sibling reviewers or other gates."""
    reuse = view.get("method") == "unchanged_reuse"
    if not all(consistent_playback(row, reuse=reuse) for row in (parent, view)):
        return False
    if any(parent[k] != view.get(k) for k in ("method", "playback_speed", "ranges", "duration") if k in parent):
        return False
    if any(parent[k] != view.get("sha256") for k in ("media_sha256", "video_sha256") if k in parent):
        return False
    if any(parent[k] != view[k] for k in ("context_sha256", "lane", "episode_id") if k in parent and k in view):
        return False
    return "scope" not in parent or parent["scope"] == view.get("scope")


# Traverse typed review edges at any depth. Histories, planning inputs, alternative versions
# and resolved failure ledgers have independent contracts and are never inferred as children.
_REVIEW_EDGES = {"viewing", "subject_motion", "local_recheck", "evidence", "independent_review_evidence",
                 "steps", "process_steps", "units", "semantic_units", "spans", "screen_resolutions",
                 "transitions", "observations", "links", "cuts", "shots", "companion_notices", "items",
                 "review", "reviews", "checks", "results", "subreviews", "subchecks",
                 "object_result_review", "connection_review", "composite_review",
                 "protected_notices_review", "hold_review", "excluded_motion_review"}
_REVIEW_MAPS = {"criteria", "channel_reviews", "understanding_goals", "dimension_results", "responsibilities"}


def active_reviews(path, row):
    """Walk declared children, including arrays and maps of scoped results, without a depth limit."""
    pending = [(path, row)]
    while pending:
        label, node = pending.pop()
        if isinstance(node, list):
            pending.extend((f"{label}[{i}]", item) for i, item in enumerate(node))
        if not isinstance(node, dict):
            continue
        yield label, node
        for key, child in node.items():
            if not isinstance(child, (dict, list)):
                continue
            if key in _REVIEW_MAPS and isinstance(child, dict):
                pending.extend((label + "." + key + "." + name, value) for name, value in child.items())
            elif key in _REVIEW_EDGES or key in _REVIEW_MAPS:
                pending.append((label + "." + key, child))


def gate_holds(qa, gate):
    """Select active roots by stage before following their review evidence."""
    def record(path):
        row = qa
        for key in path.split("."):
            row = row.get(key) if isinstance(row, dict) else None
        return row if isinstance(row, dict) else {}

    parent = {"G2": "shotbook", "G3": "visual_frames.animation", "G5": "visual_frames"}[gate]
    paths = ["gates." + gate, parent, "audio.continuity." + gate, "presentation_text." + gate]
    if gate == "G5":
        paths.append("audio")
        for role in ("explanation", "expression"):
            paths.append(role + "_review" if role + "_review" in qa else
                         "comprehension.internal_review.responsibilities." + role)
    refs = record("gates." + gate).get("review_refs")
    if isinstance(refs, list):
        paths.extend(ref for ref in refs if isinstance(ref, str))
    holds = []
    for path in dict.fromkeys(paths):
        root = record(path)
        for label, row in active_reviews(path, root):
            if review_hold(row):
                holds.append(label)
            view = row.get("viewing")
            if isinstance(view, dict) and view and (
                    view.get("file") or view.get("method") or view.get("capability")
                    or view.get("status") not in ("pending", "not_reviewed", "not_applicable")):
                if not paired_playback(row, view) or unavailable_observation(view):
                    holds.append(label + ".viewing")
        if path == "gates." + gate and (not consistent_playback(root) or unavailable_observation(root)):
            holds.append(path)
        if path == "audio.continuity." + gate and (root.get("method") or root.get("status") in ("pass", "passed")):
            if not available(root, audio=True, reuse=root.get("method") == "unchanged_reuse"):
                holds.append(path)
    return list(dict.fromkeys(holds))


def available(r, *, reuse=False, audio=False):
    return (not review_hold(r) and not unavailable_observation(r)
            and r.get("status") in (None, "", "pass", "passed", "completed", "previously_accepted")
            and consistent_playback(r, audio=audio, reuse=reuse))


def continuous(r, *, audio=False):
    rules = policy()["director_review"]["formal_playback"]
    method = r.get("method")
    implicit = audio and method == "normal_speed_continuous_listening"
    speed = r.get("playback_speed", 1 if implicit else None)
    return (available(r, audio=audio) and (method == rules["method"] or implicit)
            and type(speed) in (int, float) and speed == rules["speed"]
            and r.get("heard", True) is True and (audio or r.get("watched", True) is True))


def continuous_av(r):
    if r.get("method") == "normal_speed_continuous_av":
        r = dict(r, method="continuous_playback", playback_speed=r.get("playback_speed", 1))
    return continuous(r)


def review_identity_errors(qa, inherited=None):
    """A human/agent label cannot turn one reviewer or task into two."""
    from stage_checks import obj
    nested = obj(obj(obj(qa.get("comprehension")).get("internal_review")).get("responsibilities"))
    rows = [obj(qa.get(k + "_review", nested.get(k))) for k in ("explanation", "expression")]
    errors = []
    for key in ("reviewer", "review_task_id", "session_id", "worker_id"):
        ids = []
        for lane, row in zip(("explanation", "expression"), rows):
            values = {identity(entry.get(key)) for entry in (row, obj(row.get("viewing")))} - {""}
            if len(values) > 1:
                errors.append("G5 inconsistent review and playback " + key)
            if inherited:
                prior = inherited.record(lane + "_review")
                old_ids = {identity(entry.get(key)) for entry in (prior, obj(prior.get("viewing")))} - {""}
                if (obj(row.get("viewing")).get("method") == "unchanged_reuse"
                        and old_ids and values and old_ids != values):
                    errors.append("G5 inherited reviewer identity changed: " + key)
                values.update(old_ids)
            ids.append(values)
        if ids[0] & ids[1]:
            errors.append("G5 independent reviews must not reuse the same " + key)
    return errors


def _decoded(path):
    """Transient decoded AV comparisons only for requested reuse, never a playback verdict."""
    try:
        result = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist",
            "file,pipe", "-copyts", "-i", str(path), "-map", "0:v", "-map", "0:a",
            "-fps_mode", "passthrough", "-enc_time_base:v", "demux", "-c:a", "pcm_f64le",
            "-f", "framehash", "-"], capture_output=True, check=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("cannot compare local AV, full playback required") from exc
    clocks, header, frames = {}, [], []
    for line in result.stdout.decode().splitlines():
        if line.startswith("#tb "):
            k, value = line[4:].split(":")
            clocks[int(k)] = Fraction(value.strip())
        if line.startswith("#"):
            header.append(line)
            continue
        stream, dts, pts, length, size, digest = map(str.strip, line.split(",")[:6])
        clock = clocks[int(stream)]
        frames.append((int(stream), clock * int(pts), clock * int(length), dts, size, digest))
    if result.stderr or set(clocks) != {0, 1} or {row[0] for row in frames} != {0, 1}:
        raise ValueError("ambiguous or missing tracks, full playback required")
    return header, sorted(frames)


def _changed_spans(previous, current):
    info, before = _decoded(previous)
    new_info, after = _decoded(current)
    if info != new_info or len(before) != len(after):
        raise ValueError("AV format or timing changed, full playback required")
    changes = []
    for old, new in zip(before, after):
        if old[:-1] != new[:-1]:
            raise ValueError("timeline changed, full playback required")
        if old[-1] != new[-1]:
            stream, start, duration = new[:3]
            if duration <= 0:
                raise ValueError("unknown change duration")
            changes.append((stream, float(start), float(start + duration)))
    return changes


def validate_local(checks, gate):
    """Revalidate the original paired evidence without rewriting or upgrading its locks."""
    from stage_checks import Checks, obj, seq, number, relation_steps
    record = checks.record("gates." + gate)
    if "local_recheck" not in record:
        return
    local = obj(record["local_recheck"])
    data = checks.data
    final = gate == "G5"
    label = gate + " local reuse: "
    def need(ok, explanation):
        if not ok:
            raise ValueError(label + explanation + ", require complete playback")

    for owner in (local, record, data, checks.qa, obj(data.get("brief"))):
        need(not any(owner.get(k) for k in ("major_change", "global_change", "global_mix",
                 "timing_changed", "major_restructure", "timeline_changed", "global_remix")),
             "major, global or timing change")
    need(local.get("change_scope") == "local" and has_observation(local.get("context_evidence")),
         "identify the local edit and unchanged context")
    ref = local.get("prior")
    path = checks.evidence(ref, label + "prior episode record")
    if not path:
        return
    old = evidence_scope.read_formal(path, ref)
    from check_episode import check
    prior = Checks(old, path.parent)
    need(data.get("episode_id") and data["episode_id"] == old.get("episode_id"), "episode mismatch")
    # A source must stand on its own at this gate. G5 can only descend to G2,
    # and G2 cannot inherit another G2. Never follow a same-gate chain.
    need("local_recheck" not in prior.record("gates." + gate), "original uninterrupted source required")
    errors, _ = check(old, path.parent, gate)
    if errors:
        raise ValueError(label + "current " + gate + " source check failed: "
                         + " | ".join(errors) + ", require complete playback")
    # From here on, only compare accepted evidence with the new candidate.
    keys = ("topic", "topic_alignment", "sources", "claims", "scope", "brief", "narration",
            "presentation_text", "workflow_version")
    need(all(old.get(k) == data.get(k) for k in keys), "meaning, timing or context changed")
    if final:
        need(prior.record("reviewed_sha256").get("captions") == checks.record("reviewed_sha256").get("captions"),
             "caption context changed")
    parent = "visual_frames" if final else "shotbook"
    before = prior.record(parent + ".viewing")
    current = checks.record(parent + ".viewing")
    src = prior.evidence(before, label + "source")
    dst = checks.evidence(current, label + "candidate")
    need(src and dst and not prior.errors, "invalid original track or evidence")
    need(before.get("sha256") == prior.evidence_digest(src) and current.get("sha256") == checks.evidence_digest(dst),
         "stale local media")
    dur = checks.duration(dst, formal_output=final)
    need(number(dur) and dur == prior.duration(src) and current.get("duration") == dur, "duration mismatch")
    need(local.get("media_sha256") == current.get("sha256") and before.get("sha256") != current.get("sha256"),
         "bind the changed candidate")
    lanes = {"explanation", "expression"} if final else {"roughcut"}
    affected = local.get("lanes")
    need(isinstance(affected, list) and affected and set(affected) <= lanes, "missing affected responsibilities")
    prior_views = {"roughcut": before}
    audio_sources = [(checks.record("audio.continuity." + gate), prior.record("audio.continuity." + gate))]
    if final:
        need(not review_identity_errors(checks.qa, prior), "overlapping or inconsistent inherited reviewer identity")
        prior_views = {lane: prior.record(lane + "_review")["viewing"] for lane in lanes}
        for env in prior._listening_environments(prior.record("audio")):
            audio_sources.append((obj(checks.record("audio.listening").get(env)),
                                  obj(prior.record("audio.listening").get(env))))
    shots = seq(data.get("shots"))
    prior_shots = seq(old.get("shots"))
    need(shots and len(shots) == len(prior_shots), "shot count changed")
    spans, changed = {}, set()
    cursor = 0
    for a, b in zip(prior_shots, shots):
        sid = b["id"]
        book = b["shotbook"]
        start, end = book["start"], book["end"]
        need(a["id"] == sid and sid not in spans and a["shotbook"] == book and
             number(start) and number(end) and 0 <= start < end <= dur + .05 and abs(start - cursor) <= .001, "shot timing or context changed")
        cursor = end
        spans[sid] = (start, min(end, dur))
        if a != b:
            changed.add(sid)
    need(abs(cursor - dur) <= .001, "shot timeline does not cover the candidate")
    edits = _changed_spans(src, dst)
    need(edits, "no verified local difference")
    for stream, start, end in edits:
        found = {k for k, (left, right) in spans.items() if left < end and start < right}
        need(found and start >= 0 and end <= dur + .05, "unmapped AV change")
        changed.update(found)
    need(not final or "expression" in affected, "changed AV requires expression review")
    steps = [step for c in data["topic_alignment"]["coverage"] for step in relation_steps(c)]
    required = set(changed)
    extra = local.get("dependencies")
    need(isinstance(extra, list) and set(extra) <= spans.keys(), "map dependent shots")
    required.update(extra)
    while True:
        active = {s["id"] for s in steps if required.intersection(s["shot_ids"])}
        more = {sid for s in steps if any(obj(x).get("step_id") in active for x in seq(s.get("prerequisites")))
                for sid in s["shot_ids"]}
        more.update(s["id"] for s in shots if required.intersection(seq(s.get("depends_on"))))
        if more <= required:
            break
        required.update(more)
    need(required <= spans.keys() and required != spans.keys(), "unbounded or whole-film change")
    if final and "explanation" not in affected:
        need(has_observation(local.get("unchanged_explanation")), "explain why causal interpretation is unchanged")
    checks.local[gate] = dict(required=[spans[k] for k in required], affected=set(affected),
                              prior=prior_views, audio_sources=audio_sources, duration=dur, digest=current["sha256"],
                              audio_changed=any(i[0] == 1 for i in edits))


def validate_scoped_view(checks, gate, r, label, lane, audio):
    from stage_checks import seq, number
    mapping = checks.local[gate]
    dur = mapping["duration"]
    need = lambda ok, message: checks.need(ok, label + " " + message)
    need(available(r, audio=audio, reuse=r.get("method") == "unchanged_reuse"), "missing local evidence")
    need(r.get("sha256", r.get("media_sha256")) == mapping["digest"] and r.get("duration", dur) == dur,
         "local review must identify the exact candidate")
    if gate == "G2" and not audio:
        lane = "roughcut"
    if r.get("method") == "unchanged_reuse":
        need((audio and not mapping["audio_changed"]) or (lane and lane not in mapping["affected"]),
             "affected responsibility requires independent recheck")
        if audio:
            prior = next((old for new, old in mapping["audio_sources"] if new is r), None)
            need(prior and identity(prior.get("reviewer")) == identity(r.get("reviewer")),
                 "missing matching original listening review")
        elif lane:
            need(identity(r.get("reviewer")) == identity(mapping["prior"][lane].get("reviewer")),
                 "preserve original reviewer on unchanged scope")
        need(r.get("ranges") == [] and all(r.get(k, False) is False
                 for k in ("heard", "watched", "actual_viewed", "actually_heard", "normal_speed_continuous_av")),
             "do not claim fresh playback for unchanged reuse")
        return
    need(continuous(dict(r, method="continuous_playback"), audio=audio) and
         r.get("heard", r.get("actually_heard")) is True and (audio or r.get("watched") is True),
         "independent 1x AV recheck required")
    ranges = seq(r.get("ranges"))
    if not need(ranges and all(isinstance(span, list) and len(span) == 2 and all(number(t) for t in span)
                               and 0 <= span[0] < span[1] <= dur for span in ranges), "invalid actual ranges"):
        return
    for left, right in mapping["required"]:
        need(any((start < left or start == left == 0) and (stop > right or stop == right == dur)
                 for start, stop in ranges), "missing changed shot, dependency or adjacent join")
