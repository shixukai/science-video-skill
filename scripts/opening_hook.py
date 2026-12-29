#!/usr/bin/env python3
"""First-two-seconds hook measurement and evidence contract.

``measure`` decodes only the opening window of an actual export with local
FFmpeg and records objective technical openers that commonly lose feed viewers:
black/fade-in starts, a frozen or barely moving first half-second, late sound onset, late first
caption and a murky low-contrast first frame. It also writes local phone-feed
previews for the cold two-second test.

The numbers are screening evidence, never a perceptual pass: whether the first
two seconds actually stop a scrolling viewer is decided by the recorded
cold test of a reviewer who actually watched and heard the bound file.
"""
import argparse
import hashlib
import json
import math
import os
from fractions import Fraction
from functools import cache
from pathlib import Path, PureWindowsPath
import re
import shutil
import struct
import subprocess
import sys
from types import SimpleNamespace

if __package__:
    from .narration_wording import narration_wording_issue
    from .origin_guard import model_evidence, model_file
    from .model_source_guard import native_source, procedural_source, scene_file
    from .scene_context_guard import MODEL_KINDS, sources
else:
    from narration_wording import narration_wording_issue
    from origin_guard import model_evidence, model_file
    from model_source_guard import native_source, procedural_source, scene_file
    from scene_context_guard import MODEL_KINDS, sources

SCHEMA_VERSION = 1
FLAGS = (
    "black_first_frame", "fade_in_from_black", "low_motion_first_half_second",
    "low_motion_until_payload_deadline", "late_audio_onset", "late_first_caption",
    "low_contrast_first_frame", "incomplete_opening_av",
)
PATTERNS = (
    "result_first", "strange_phenomenon", "extreme_contrast", "question_with_evidence",
    "satisfying_process", "stakes_in_action", "extreme_scale", "failure_or_breakage",
    "everyday_pain_point", "overlooked_detail",
)
HOST_RELATIONS = ("standalone", "part_of_host")
FORMATS = (
    "prediction_duel", "controlled_ab_test", "limit_challenge", "scale_zoom",
    "object_life_journey", "what_if_boundary", "everyday_fix_quest", "common_claim_check",
    "inside_reveal",
)
# Fabricated or unverifiable authority shortcuts are forbidden in the hook line and trust cue.
FAKE_AUTHORITY_RE = re.compile(
    r"(?:(?:专家|教授|工程师|博士|院士|科学家|老师傅|医生|权威人士)(?:都|们)?"
    r"(?:说|表示|告诉(?:你|我们|大家)|提醒|透露|建议|认证|推荐)|"
    r"(?:哈佛|斯坦福|麻省理工|牛津|剑桥|清华|北大|NASA)(?:的)?(?:专家|教授|研究员|科学家|学霸|学生|实验室)|"
    r"据(?:专家|权威|内部人士)(?:称|说|表示|透露)|"
    r"\b(?:experts?|scientists?|engineers?|doctors?)\s+(?:say|says|said|warn|reveal|recommend)\b|"
    r"\b(?:harvard|stanford|mit|nasa|oxford)\s+(?:experts?|professors?|scientists?|researchers?)\b)",
    re.IGNORECASE,
)
COLD_METHODS = (
    "normal_speed_continuous_av",
    "continuous_playback",
    "frame_and_audio_inspection",
    "separated_av_inspection",
    "segmented_av_inspection",
)
CLICKBAIT_HOOK_RE = re.compile(
    r"(?:竟能?[^，。！？\n]{1,12}[，,][^，。！？\n]{0,14}怎么(?:做到的|回事)|"
    r"明明[^，。！？\n]{1,10}却[^，。！？\n]{1,10}[，,][^，。！？\n]{0,14}怎么(?:做到的|回事)|"
    r"\d{2,3}\s*%\s*的人(?:都)?(?:被误导|不知道|做错了|搞错了|猜错了)|"
    r"凭什么|凭啥|"
    r"^\s*(?:你以为|很多人以为|不是[^，。！？\n]{1,14}[，,]?而是))"
)
OPENING_FILLER_RE = re.compile(
    r"(?:^\s*(?:大家好|嗨大家好|你知道吗|今天我们来聊)|"
    r"(?:^|[，。！？\n])\s*(?:什么是[^，。！？\n]{1,12}|所谓[^，。！？\n]{1,12}是指|"
    r"从(?:定义|物理学|科学)上(?:来说|来讲|讲|看)|根据[^，。！？\n]{1,12}(?:公式|定律))|"
    r"看到最后你就(?:明白|知道)了|揭开[^，。！？\n]{0,6}秘密|"
    r"先(?:来)?了解(?:一下)?它的(?:基本)?(?:结构|构造|历史|原理)|"
    r"(?:其实|说到底|简单来说)?(?:原理|原因|答案)(?:其实)?很简单|"
    r"简单来说就是因为|说到底就是因为|直接告诉你答案)"
)
NO_POWER_SENSOR_CLICHE_RE = re.compile(
    r"(?:既?[没不]有?(?:插电|通电|接电|带电|接电源|用电|电线)[，,、\s]*(?:也|又)?[没不]有?(?:装|带|接|连|配|用)?(?:传感器|感应器|电机|马达|芯片|电路|电脑|电子|探头|雷达|开关|遮光)|"
    r"既?[没不]有?(?:装|带|用)?(?:传感器|感应器|电机|马达|芯片|电路|电脑)[，,、\s]*(?:也|又)?[没不]有?(?:插电|通电|接电|带电|用电|电线))"
)
FRAME_W, FRAME_H, FRAME_FPS = 64, 36, 10
AUDIO_RATE, AUDIO_WINDOW_S = 16000, 0.01
HOOK_SECONDS = 5
TIME_TOLERANCE = 0.002  # Millisecond time bases can round adjacent PTS and durations differently.


def obj(value):
    return value if isinstance(value, dict) else {}


def seq(value):
    return value if isinstance(value, list) else []


def concrete(value):
    return isinstance(value, str) and value.strip().lower() not in (
        "", "pass", "ok", "pending", "unknown", "todo", "tbd", "n/a", "none",
        "未验", "待验", "待审", "通过", "无")


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_policy(root=None):
    root = Path(root) if root else Path(__file__).resolve().parents[1]
    policy = json.loads((root / "config/production-policy.json").read_text(encoding="utf-8"))
    return policy["opening_hook"]


def spoken_units(text):
    """Count Mandarin syllable-bearing units: CJK characters plus Latin/digit words."""
    if not isinstance(text, str):
        return 0
    cjk = len(re.findall(r"[\u3400-\u9fff\uf900-\ufaff]", text))
    words = len(re.findall(r"[A-Za-z0-9]+(?:[.%][A-Za-z0-9]+)*", text))
    return cjk + words


def _current(data):
    # Only the untouched historical contract may omit the feed records.
    version = data.get("workflow_version", 2)
    return not (type(version) is int and version == 2)


def _exemption_error(data, record):
    # Two free-text fields do not establish a commissioned exception.
    if _current(data):
        return "opening hook: not_applicable cannot waive a workflow 3 episode"
    if not all(concrete(record.get(k)) for k in ("commission_reference", "not_applicable_reason")):
        return "opening hook: not_applicable needs the commission reference and concrete non-feed reason"
    return None


def episode_hook_errors(data):
    """One feed-plan entry point for episode stages and the standalone CLI."""
    version = data.get("workflow_version", 2)
    if type(version) is not int or version not in (2, 3):
        return ["opening hook: workflow_version must be 2 or 3"]
    if obj(data.get("scope")).get("kind") in ("local_sample", "chapter"):
        return []
    opening = obj(obj(data.get("topic_alignment")).get("opening"))
    record = obj(obj(data.get("qa")).get("opening_hook"))
    if record.get("status") == "not_applicable":
        error = _exemption_error(data, record)
        return [error] if error else []
    if "hook" not in opening:
        return ["opening hook: complete episode requires opening.hook"] if _current(data) else []
    return check_hook_plan(opening, load_policy(), episode=data)


def _opening_voice(data, episode_root):
    """Verify the whole source, but bind only what the opening can play."""
    if "narration" not in data:
        return None
    narration = obj(data.get("narration"))
    aid = narration.get("asset_id")
    matches = [obj(a) for a in seq(data.get("assets")) if obj(a).get("id") == aid]
    if not concrete(aid) or len(matches) != 1 or matches[0].get("kind") != "audio":
        raise ValueError("opening narration must identify one audio asset")
    asset = matches[0]
    name = asset.get("file")
    if episode_root is None:
        # Metadata-only callers can compare plans, never mint a verified report.
        return [aid, name, "declared", asset.get("sha256"), narration.get("audio_sha256")]
    root = Path(episode_root).resolve()
    if not concrete(name) or Path(name).anchor or PureWindowsPath(name).anchor:
        raise ValueError("opening narration needs an episode-relative file")
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("opening narration source missing or outside the episode")
    if not (asset.get("sha256") == narration.get("audio_sha256") == sha256_file(path)):
        raise ValueError("opening narration source hash missing or stale")

    # Hash raw samples at the native rate and channel count. A mono downmix
    # could hide a change to one channel. The hash muxer excludes file tags.
    probe = _run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                  "stream=sample_rate,channels,channel_layout,start_time", "-of", "json", str(path)])
    streams = seq(obj(json.loads(probe.stdout)).get("streams"))
    if probe.stderr or len(streams) != 1:
        raise ValueError("opening narration audio stream unavailable")
    run = _run(["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", str(path), "-map", "0:a:0",
                "-t", str(HOOK_SECONDS), "-c:a", "pcm_f64le", "-hash", "sha256", "-f", "hash", "-"])
    match = re.fullmatch(rb"SHA256=([a-f0-9]{64})", run.stdout.strip())
    if run.stderr or not match or match[1].decode() == hashlib.sha256(b"").hexdigest():
        raise ValueError("cannot decode opening narration")
    return [aid, name, "pcm_f64le", HOOK_SECONDS, streams[0], match[1].decode()]


def _opening_file(ref, checks):
    """Use the same episode-relative file identity as the render input snapshot."""
    name, digest = obj(ref).get("file"), obj(ref).get("sha256")
    if checks is not None:
        if not concrete(name) or PureWindowsPath(name).anchor:
            raise ValueError("opening input needs an episode-relative file")
        path = checks.file_path(name)
        if not path.is_relative_to(checks.root) or not path.is_file() or checks.evidence_digest(path) != digest:
            raise ValueError("opening input missing, outside the episode or stale")
        name = path.relative_to(checks.root).as_posix()
    return [name, digest]


def _opening_origin(origin, checks):
    """Bind declared shot/asset generation inputs, not reviews or a film-wide renderer."""
    result = {k: origin[k] for k in ("planned_method", "method", "entry_version") if k in origin}
    for key in ("entrypoint", "design"):
        if key in origin:
            result[key] = _opening_file(origin[key], checks)
    return result


def _opening_model(asset, checks):
    """Bind the same source files as the render gate, not later approval or QA records."""
    origin = obj(asset.get("origin"))
    procedural = scene_file(asset) and origin.get("method") == "procedural_3d"
    if checks is not None:
        if (model_file(asset) and not native_source(checks, asset, planning=False)
                or procedural and not procedural_source(checks, asset, planning=False)):
            raise ValueError("opening model needs current geometry, dependencies and import/evaluation evidence")
    refs = [(asset, "source"), *model_evidence(asset)]
    return [[role, *_opening_file(ref, checks)] for ref, role in refs]


def hook_plan_sha256(data, episode_root=None):
    """Bind the opening, not later QA verdicts or an unrelated high-risk sample."""
    opening = obj(obj(data.get("topic_alignment")).get("opening"))
    ids = seq(opening.get("shot_ids"))
    background = obj(obj(data.get("design")).get("cinematic_2d_background"))
    layers = obj(background.get("composite_shots"))
    voice = _opening_voice(data, episode_root)
    # Measurement can run separately from the representative render. Recheck files
    # here too, sharing reads only within this one opening fingerprint.
    checks = None
    if episode_root is not None:
        root = Path(episode_root).resolve()
        checks = SimpleNamespace(root=root, cache={}, file_path=lambda name: (root / name).resolve(),
                                 evidence_digest=cache(sha256_file))
    rows, used = [], set()
    for raw in seq(data.get("shots")):
        shot = obj(raw)
        sid, book = shot.get("id"), obj(shot.get("shotbook"))
        # A second shot can enter the five-second sample even if only SH1 is named.
        start, end = book.get("start"), book.get("end")
        visible = finite(start) and finite(end) and start < HOOK_SECONDS and end > 0
        if not concrete(sid) or not (sid in ids or visible):
            continue
        asset_ids = sorted(i for i in seq(shot.get("asset_ids")) if concrete(i))
        composite = obj(layers.get(sid))
        used.update(asset_ids)
        used.update(aid for _, aid, _ in sources(composite) if concrete(aid))
        rows.append([sid, asset_ids, composite, _opening_origin(obj(book.get("origin")), checks),
                     {k: book.get(k) for k in ("subject", "action", "framing", "start", "end", "beats",
                                              "narration_exact_text")}])
    assets = {}
    for asset in seq(data.get("assets")):
        if concrete(obj(asset).get("id")):
            assets.setdefault(asset["id"], []).append(asset)
    versions = {}
    while used:
        aid = used.pop()
        # A shot can also reference the same continuous voice asset directly.
        if aid in versions or (voice and aid == voice[0]):
            continue
        matches = assets.get(aid, [])
        if checks is not None and len(matches) != 1:
            raise ValueError("missing or ambiguous opening asset")
        asset = matches[0] if matches else {}
        origin = obj(asset.get("origin"))
        inputs = seq(origin.get("inputs"))
        parents = sorted(i["asset_id"] for i in inputs if concrete(obj(i).get("asset_id")))
        if asset.get("kind") in MODEL_KINDS:
            versions[aid] = [parents, _opening_model(asset, checks)]
        else:
            versions[aid] = [asset.get("file"), asset.get("sha256"), parents]
        if asset.get("kind") not in ("audio", "font"):
            versions[aid].append(_opening_origin(origin, checks))
        used.update(parents)
    context = [data.get("episode_id"), data.get("workflow_version"), opening, rows, versions, voice]
    return hashlib.sha256(json.dumps(context, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def check_hook_plan(opening, policy, *, episode=None):
    """Plan-level structure for a newly designed hook; never a judgment of appeal."""
    hook = obj(opening.get("hook"))
    current = episode is None or _current(episode)
    errors = []
    def need(ok, message):
        if not ok:
            errors.append("opening hook: " + message)
    for key in ("first_frame", "frame0_motion", "first_sound", "first_line", "payload_clause",
                "tension", "muted_read", "phone_read"):
        need(concrete(hook.get(key)), "hook." + key + " concrete plan required")
    need(hook.get("pattern") in PATTERNS, "hook.pattern must be one of " + "/".join(PATTERNS))
    if current:
        source = hook.get("source_shot_id")
        need(concrete(source), "hook.source_shot_id required")
        need(concrete(hook.get("visual_event")), "hook.visual_event required")
        if episode is not None:
            shots = episode.get("shots")
            first = obj(shots[0]) if isinstance(shots, list) and shots else {}
            ids = opening.get("shot_ids")
            need(concrete(source) and source == first.get("id") and isinstance(ids, list) and ids[:1] == [source]
                 and sum(obj(s).get("id") == source for s in shots) == 1,
                 "source_shot_id must identify the unique first shot of the opening and storyboard")
            action = obj(first.get("shotbook")).get("action")
            need(concrete(action) and hook.get("visual_event") == action,
                 "hook.visual_event must match the first shotbook.action")
    if any(k in hook for k in ("host_relation", "host_system", "whole_to_part_bridge")):
        relation = hook.get("host_relation")
        need(relation in HOST_RELATIONS, "hook.host_relation must be one of " + "/".join(HOST_RELATIONS))
        if relation == "part_of_host":
            need(concrete(hook.get("host_system")),
                 "hook.host_system concrete host object or functional host cabin/bay required when host_relation=part_of_host")
            need(concrete(hook.get("whole_to_part_bridge")),
                 "hook.whole_to_part_bridge concrete 0-5 s host-to-mechanism single-take/cutaway orientation plan required when host_relation=part_of_host")
    line, payload = hook.get("first_line"), hook.get("payload_clause")
    if concrete(line):
        need(not CLICKBAIT_HOOK_RE.search(line),
             "avoid formulaic AI/clickbait contrast slogans in hook.first_line; describe the concrete observation in natural everyday grammar")
        need(not OPENING_FILLER_RE.search(line),
             "avoid throat-clearing, empty suspense, or premature answer spoilers in hook.first_line; open on the concrete physical contradiction")
        need(not NO_POWER_SENSOR_CLICHE_RE.search(line),
             "banned cliché ('既没插电也没装传感器/电机/芯片') is forbidden in hook.first_line; state the real physical contradiction directly")
        need(not FAKE_AUTHORITY_RE.search(line),
             "fabricated or unverifiable authority ('专家说'/'工程师告诉你'/'哈佛教授') is forbidden in hook.first_line; "
             "earn trust through a real setting, readable instrument or genuine hardware in hook.trust_cue")
    fmt = hook.get("format")
    if isinstance(fmt, dict) and any(concrete(fmt.get(k)) for k in ("id", "familiar_shell", "unpredictable_variable")):
        need(fmt.get("id") in FORMATS, "hook.format.id must be one of " + "/".join(FORMATS))
        need(concrete(fmt.get("familiar_shell")),
             "hook.format.familiar_shell must state what viewers already expect from this format")
        need(concrete(fmt.get("unpredictable_variable")),
             "hook.format.unpredictable_variable must state what viewers cannot predict inside the familiar shell")
    elif fmt is not None and not isinstance(fmt, dict):
        need(False, "hook.format must be an object with id/familiar_shell/unpredictable_variable")
    cue = hook.get("trust_cue")
    if concrete(cue):
        need(not FAKE_AUTHORITY_RE.search(cue),
             "hook.trust_cue must be an honest visible cue (real setting, instrument or hardware), never a fabricated authority claim")
    promise_line = obj(opening.get("viewing_promise")).get("line")
    if concrete(promise_line):
        need(not OPENING_FILLER_RE.search(promise_line),
             "avoid empty suspense or premature answer spoilers in viewing_promise.line; name the concrete physical puzzle or clue without dumping the final answer")
        need(not NO_POWER_SENSOR_CLICHE_RE.search(promise_line),
             "banned cliché ('既没插电也没装传感器/电机/芯片') is forbidden in viewing_promise.line")
    if concrete(line) and concrete(payload):
        position = line.find(payload)
        need(position >= 0, "hook.payload_clause must be quoted verbatim from hook.first_line")
        if position >= 0:
            units = spoken_units(line[:position + len(payload)])
            limit = policy["payload_max_spoken_units"]
            need(units <= limit, f"hook payload ends after {units} spoken units; front-load it within "
                 f"{limit} so it lands by about {policy['payload_deadline_s']} s at series pace")
    voiceover = opening.get("voiceover")
    for field, wording in (("hook.first_line", line), ("opening.voiceover", voiceover),
                           ("viewing_promise.line", promise_line)):
        issue = narration_wording_issue(wording)
        if issue:
            need(False, field + " " + issue)
            break
    if concrete(voiceover):
        need(not NO_POWER_SENSOR_CLICHE_RE.search(voiceover),
             "banned cliché ('既没插电也没装传感器/电机/芯片') is forbidden in opening.voiceover")
    if concrete(line) and concrete(voiceover):
        need(voiceover.strip().startswith(line.strip()), "opening.voiceover must start with hook.first_line")
    candidates = hook.get("candidates")
    minimum = policy["min_candidates"]
    valid = isinstance(candidates, list) and len(candidates) >= minimum
    need(valid, f"at least {minimum} compared hook candidates required")
    if valid:
        selected = [c for c in candidates if obj(c).get("selected") is True]
        need(len(selected) == 1, "exactly one selected hook candidate required")
        patterns = {obj(c).get("pattern") for c in candidates if obj(c).get("pattern") in PATTERNS}
        need(len(patterns) >= 2, "hook candidates must explore at least two different patterns")
        def scene_key(value):
            if not concrete(value):
                return ""
            key = " ".join(value.casefold().split()).rstrip(".,!?;。，！？；")
            return re.sub(r"(?<=[㐀-鿿])[ ,，]+(?=[㐀-鿿])", "", key)
        by_frame = {}
        distinct_events = set()
        for index, raw in enumerate(candidates):
            candidate = obj(raw)
            frame = scene_key(candidate.get("first_frame"))
            event = scene_key(candidate.get("visual_event"))
            if frame:
                by_frame.setdefault(frame, []).append(event)
                if current:
                    need(bool(event), f"candidate {index + 1} visual_event required; first-frame prose is not event evidence")
                if event or not current:
                    distinct_events.add(event or frame)
        need(len(distinct_events) >= minimum, "hook candidates need distinct visual events, not relabeled copies")
        for events in by_frame.values():
            if len(events) > 1:
                need(all(events) and len(set(events)) == len(events),
                     "same first_frame candidates need explicit distinct visual events for each")
        if len(selected) == 1:
            chosen = selected[0]
            if current:
                for key in ("source_shot_id", "first_frame", "visual_event"):
                    need(concrete(chosen.get(key)) and chosen[key] == hook.get(key),
                         "selected candidate " + key + " must match the opening plan")
            need(chosen.get("pattern") == hook.get("pattern"),
                 "selected candidate pattern must match the opening plan")
            need(concrete(line) and concrete(chosen.get("first_line"))
                 and chosen["first_line"].strip() == line.strip(),
                 "selected candidate first_line must match the opening plan")
        for index, value in enumerate(candidates):
            c = obj(value)
            for key in ("first_frame", "first_line", "tension"):
                need(concrete(c.get(key)), f"candidate {index + 1} {key} required")
            need(c.get("pattern") in PATTERNS, f"candidate {index + 1} pattern invalid")
            need(type(c.get("selected")) is bool, f"candidate {index + 1} selected must be boolean")
            if c.get("selected") is not True:
                need(concrete(c.get("lost_because")), f"candidate {index + 1} lost_because required")
    return errors


# ---------------------------------------------------------------- measurement

def _run(args, timeout=120):
    return subprocess.run(args, capture_output=True, check=True, timeout=timeout)


def _seconds(value):
    try:
        seconds = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return seconds if math.isfinite(seconds) else None


def _decoded_end(stream, frames, origin):
    """End of continuous playback from frame zero, not the container duration."""
    start, duration = _seconds(stream.get("start_time")), _seconds(stream.get("duration"))
    try:
        frame_period = 1 / float(Fraction(stream.get("avg_frame_rate", "0")))
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        frame_period = 0
    sample_rate = _seconds(stream.get("sample_rate"))
    end = None
    for frame in frames:
        if frame.get("stream_index") != stream["index"]:
            continue
        pts = _seconds(frame.get("best_effort_timestamp_time", frame.get("pts_time")))
        if pts is None:
            return 0
        # Allow only codec priming at the start; do not bridge missing media.
        if pts > (end + TIME_TOLERANCE if end is not None else origin + 0.03):
            break
        span = _seconds(frame.get("duration_time")) or _seconds(frame.get("pkt_duration_time"))
        if sample_rate and frame.get("nb_samples"):
            samples = frame["nb_samples"] / sample_rate
            span = min(samples, span) if span else samples
        span = span or frame_period
        if span <= 0:
            return 0
        end = max(end if end is not None else pts, pts + span)
    if end is None:
        return 0
    if start is not None and duration is not None:
        end = min(end, start + duration)
    return max(0, end - origin)


def _probe(path):
    # A little decode headroom for reordered frames; never scan the whole master.
    run = _run(["ffprobe", "-v", "error", "-read_intervals", f"%+{HOOK_SECONDS + 1}",
                "-show_entries", "format=duration,start_time:"
                "stream=index,codec_type,width,height,start_time,duration,sample_rate,avg_frame_rate:"
                "frame=stream_index,best_effort_timestamp_time,pts_time,duration_time,pkt_duration_time,nb_samples",
                "-of", "json", str(path)], 60)
    if run.stderr:
        raise ValueError("opening stream decode failed")
    meta = json.loads(run.stdout)
    container = obj(meta.get("format"))
    duration = _seconds(container.get("duration"))
    origin = max(0, _seconds(container.get("start_time")) or 0)
    streams, frames = seq(meta.get("streams")), seq(meta.get("frames"))
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None or not duration or duration <= 0:
        raise ValueError("opening hook media needs a decodable video stream")
    coverage = min(duration, _decoded_end(video, frames, origin))
    if audio:
        coverage = min(coverage, _decoded_end(audio, frames, origin))
    return duration, video, audio, coverage


def _frames(path, seconds):
    run = _run(["ffmpeg", "-v", "error", "-i", str(path), "-t", f"{seconds:.3f}", "-map", "0:v:0", "-an",
                "-vf", f"fps={FRAME_FPS},scale={FRAME_W}:{FRAME_H}:flags=area,format=gray",
                "-f", "rawvideo", "-pix_fmt", "gray", "-"])
    n = FRAME_W * FRAME_H
    raw = run.stdout
    if len(raw) < n:
        raise ValueError("opening frames could not be decoded")
    return [raw[i * n:(i + 1) * n] for i in range(len(raw) // n)]


def _mean(frame):
    return sum(frame) / (255.0 * len(frame))


def _std(frame):
    m = sum(frame) / len(frame)
    return math.sqrt(sum((v - m) ** 2 for v in frame) / len(frame)) / 255.0


def _mae(a, b):
    return sum(abs(x - y) for x, y in zip(a, b)) / (255.0 * len(a))


def _audio_onset(path, seconds, gate_dbfs):
    run = _run(["ffmpeg", "-v", "error", "-i", str(path), "-t", f"{seconds:.3f}", "-map", "0:a:0", "-vn",
                "-ac", "1", "-ar", str(AUDIO_RATE), "-f", "s16le", "-"])
    raw = run.stdout
    count = len(raw) // 2
    if not count:
        return None
    samples = struct.unpack("<%dh" % count, raw[:count * 2])
    window = int(AUDIO_RATE * AUDIO_WINDOW_S)
    for start in range(0, count - window + 1, window):
        chunk = samples[start:start + window]
        rms = math.sqrt(sum(s * s for s in chunk) / window) / 32768.0
        if rms > 0 and 20 * math.log10(rms) >= gate_dbfs:
            return round(start / AUDIO_RATE, 3)
    return None


def _caption_start(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    times = []
    for h, m, s, frac in re.findall(r"(\d+):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->", text):
        times.append(int(h) * 3600 + int(m) * 60 + int(s) + int(frac.ljust(3, "0")) / 1000)
    for h, m, s, cs in re.findall(r"^Dialogue:[^,]*,(\d+):(\d{2}):(\d{2})\.(\d{2}),", text, re.M):
        times.append(int(h) * 3600 + int(m) * 60 + int(s) + int(cs) / 100)
    if not times:
        raise ValueError("no SRT/VTT/ASS cue times found in caption file")
    return round(min(times), 3)


def _previews(path, out_dir, stem, rel):
    out_dir.mkdir(parents=True, exist_ok=True)
    strip = out_dir / (stem + "-hook-strip.png")
    clip = out_dir / (stem + "-hook-feed-0-3s.mp4")
    tile = "scale=270:480:force_original_aspect_ratio=decrease,pad=270:480:(ow-iw)/2:(oh-ih)/2:color=black"
    _run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-t", "2.25", "-map", "0:v:0", "-an",
          "-vf", f"fps=2,{tile},tile=5x1:padding=6:margin=6:color=0x505050", "-frames:v", "1", str(strip)])
    feed = "scale=540:960:force_original_aspect_ratio=decrease,pad=540:960:(ow-iw)/2:(oh-ih)/2:color=black"
    _run(["ffmpeg", "-v", "error", "-y", "-i", str(path), "-t", "3", "-map", "0:v:0", "-map", "0:a:0?", "-vf", feed,
          "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", "-b:a", "128k",
          "-movflags", "+faststart", str(clip)], 180)
    return {
        "strip": {"file": rel(strip), "sha256": sha256_file(strip),
                  "content": "frames at 0.0/0.5/1.0/1.5/2.0 s inside a 9:16 phone-feed tile"},
        "feed_clip": {"file": rel(clip), "sha256": sha256_file(clip),
                      "content": "first 3 s letterboxed into a 540x960 phone-feed canvas, with sound"},
    }


def measure(video, policy, captions=None, preview_dir=None, report_path=None, host_relation=None, *,
            episode=None, episode_root=None):
    if host_relation is not None and host_relation not in HOST_RELATIONS:
        raise ValueError("host_relation must be one of " + "/".join(HOST_RELATIONS))
    video = Path(video)
    base = Path(report_path).resolve().parent if report_path else video.resolve().parent
    def rel(path):
        return Path(os.path.relpath(Path(path).resolve(), base)).as_posix()
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("ffmpeg and ffprobe are required for opening hook measurement")
    duration, vstream, astream, coverage = _probe(video)
    if episode is not None and _current(episode) and (not astream or coverage < HOOK_SECONDS - TIME_TOLERANCE):
        raise ValueError("video and audio streams must both cover the 0–5 s hook")
    if coverage <= 0:
        raise ValueError("no decodable opening window from frame zero")
    deadline = policy["payload_deadline_s"]
    window = min(coverage, deadline + 0.05)
    frames = _frames(video, window)
    window = min(window, len(frames) / FRAME_FPS)
    first = frames[0]
    half = max(2, int(round(0.5 * FRAME_FPS)) + 1)
    early = frames[:half]
    later = frames[half - 1:]
    def mean_motion(seq):
        diffs = [_mae(a, b) for a, b in zip(seq, seq[1:])]
        return round(sum(diffs) / len(diffs), 6) if diffs else None
    m = {
        "first_frame_luma_mean": round(_mean(first), 4),
        "first_frame_luma_std": round(_std(first), 4),
        "luma_mean_at_0_5s": round(_mean(frames[min(len(frames) - 1, half - 1)]), 4),
        "motion_mae_0_to_0_5s": mean_motion(early),
        "motion_mae_0_5s_to_deadline": mean_motion(later),
        "audio_stream": astream is not None,
        "audio_onset_s": _audio_onset(video, window, policy["audio_gate_dbfs"]) if astream else None,
        "first_caption_s": _caption_start(captions) if captions else None,
        "frame_sample": {"fps": FRAME_FPS, "size": [FRAME_W, FRAME_H], "decoded_frames": len(frames)},
    }
    flags = []
    if coverage < min(duration, HOOK_SECONDS) - TIME_TOLERANCE:
        flags.append("incomplete_opening_av")
    if m["first_frame_luma_mean"] < policy["black_luma_max"]:
        flags.append("black_first_frame")
    elif (m["luma_mean_at_0_5s"] > policy["black_luma_max"] * 2
          and m["first_frame_luma_mean"] < policy["fade_in_ratio"] * m["luma_mean_at_0_5s"]):
        flags.append("fade_in_from_black")
    if m["motion_mae_0_to_0_5s"] is not None and m["motion_mae_0_to_0_5s"] < policy["static_mae_max"]:
        flags.append("low_motion_first_half_second")
    if m["motion_mae_0_5s_to_deadline"] is not None and m["motion_mae_0_5s_to_deadline"] < policy["static_mae_max"]:
        flags.append("low_motion_until_payload_deadline")
    if m["audio_onset_s"] is None or m["audio_onset_s"] > policy["audio_onset_max_s"]:
        flags.append("late_audio_onset")
    if m["first_caption_s"] is not None and m["first_caption_s"] > policy["first_caption_max_s"]:
        flags.append("late_first_caption")
    if m["first_frame_luma_std"] < policy["first_frame_contrast_min"]:
        flags.append("low_contrast_first_frame")
    report = {
        "schema_version": SCHEMA_VERSION,
        "tool": "scripts/opening_hook.py",
        "video": {"file": rel(video), "sha256": sha256_file(video), "duration_s": round(duration, 3),
                  "width": vstream.get("width"), "height": vstream.get("height")},
        "captions": {"file": rel(captions), "sha256": sha256_file(captions)} if captions else None,
        "window_s": [0, round(window, 3)],
        "policy": {k: policy[k] for k in ("payload_deadline_s", "audio_onset_max_s", "first_caption_max_s",
                                          "static_mae_max", "black_luma_max", "fade_in_ratio",
                                          "first_frame_contrast_min", "audio_gate_dbfs")},
        "measurements": m,
        "flags": flags,
        "exceptions": {},
        "previews": _previews(video, Path(preview_dir), video.stem, rel) if preview_dir else None,
        "cold_test": {
            "status": "pending", "reviewer": "", "review_task_id": "", "context": "pending",
            "method": "pending", "actually_watched": False, "actually_heard": False,
            "muted_at_1s": "", "muted_at_2s": "", "sound_at_2s": "", "object_named": "",
            "host_system_seen": "", "part_in_whole_clear": None,
            "tension_or_question": "", "would_stop": None, "swipe_reason_if_any": "",
        },
        "limits": "Technical screen only; the cold test records actual perception. No audience prediction.",
    }
    if host_relation is not None:
        report["host_relation"] = host_relation
    if episode is not None and _current(episode):
        report["opening_plan_sha256"] = hook_plan_sha256(episode, episode_root or video.resolve().parent)
        report["cold_test"].update(matches_selected_visual=None, distinct_candidate_events=None,
                                   candidate_comparison="")
    return report


# ---------------------------------------------------------------- evidence validation

def _report_video(checks, report, name, label):
    """Resolve a report-relative name before considering a verified master move."""
    if not concrete(name) or Path(name).anchor or PureWindowsPath(name).anchor:
        return None
    try:
        parts = list(report.parent.relative_to(checks.root).parts)
        for part in Path(name).parts:
            if part == "..":
                if not parts:
                    return None
                parts.pop()
            else:
                parts.append(part)
        logical = Path(*parts)
        actual = (report.parent / name).resolve()
        if not actual.is_relative_to(checks.root):
            return None
        final = obj(obj(getattr(checks, "data", {})).get("deliverables")).get("video")
        if (label == "final" and getattr(checks, "stored_video", None) and concrete(final)
                and logical.as_posix() == Path(final).as_posix() and actual == checks.root / logical
                and Path(name) == Path(os.path.relpath(actual, report.parent))):
            return checks.file_path(final)
        return actual
    except (OSError, RuntimeError, ValueError):
        return None


def _validate_report(checks, entry, label, policy, expected_sha=None, host_relation=None):
    def need(ok, message):
        return checks.need(ok, "opening hook " + label + ": " + message)
    entry = obj(entry)
    entry_status = entry.get("status")
    need(entry_status in ("pass", "passed"), "actual measured and cold-tested pass required")
    if entry_status in (None, "", "pending", "not_reviewed"):
        return
    path = checks.evidence(entry.get("evidence"), "opening hook " + label + " report")
    if not path:
        return
    try:
        from evidence_scope import read_formal
        report = read_formal(path, entry)
    except (OSError, ValueError, UnicodeError):
        need(False, "unreadable hook report")
        return
    need(type(report.get("schema_version")) is int and report["schema_version"] == SCHEMA_VERSION,
         "hook report schema_version must be integer 1")
    video = obj(report.get("video"))
    media = _report_video(checks, path, video.get("file"), label)
    coverage = None
    data = obj(getattr(checks, "data", {}))
    current = _current(data)
    if need(media is not None and media.is_file(),
            "measured video must exist inside the episode or be its verified stored final"):
        need(video.get("sha256") == sha256_file(media), "measured video hash stale")
        if current:
            checks.duration(media, label="opening hook " + label, formal_output=True)
            try:
                _, _, audio, coverage = _probe(media)
                need(audio and coverage >= HOOK_SECONDS - TIME_TOLERANCE,
                     "video and audio streams must both cover the 0–5 s hook")
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                need(False, "cannot verify decoded opening streams")
    if current:
        try:
            digest = hook_plan_sha256(data, checks.root)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
            need(False, "cannot verify current opening model inputs, generation files, narration source, hashes or decoded audio")
        else:
            need(report.get("opening_plan_sha256") == digest,
                 "missing or stale opening plan; measure with --episode")
    if expected_sha is not None:
        need(video.get("sha256") == expected_sha, "hook report must measure the current reviewed final video")
    window = report.get("window_s")
    rep_deadline = obj(report.get("policy")).get("payload_deadline_s")
    effective_deadline = rep_deadline if (finite(rep_deadline) and 2.0 <= rep_deadline <= policy["payload_deadline_s"]) else policy["payload_deadline_s"]
    need(isinstance(window, list) and len(window) == 2 and window[0] == 0 and finite(window[1])
         and window[1] >= effective_deadline, "measurement window must start at frame 0 and cover the payload deadline")
    if coverage is not None and isinstance(window, list) and len(window) == 2 and finite(window[1]):
        need(window[1] <= coverage + TIME_TOLERANCE, "measurement window exceeds decoded opening streams")
    flags = report.get("flags")
    need(isinstance(flags, list) and all(f in FLAGS for f in flags), "known technical flag list required")
    exceptions = obj(report.get("exceptions"))
    for flag in flags if isinstance(flags, list) else []:
        need(concrete(exceptions.get(flag)), "unresolved technical flag " + str(flag) +
             "; repair the opening or record a concrete scientific/commission exception")
    cold = obj(report.get("cold_test"))
    if current:
        need(concrete(cold.get("review_task_id")), "independent cold review_task_id required")
        msv = cold.get("matches_selected_visual")
        if msv is False:
            need(False, "after blind playback, observed action did not match the selected shot")
        elif msv is None:
            need(False, "cold test matches_selected_visual is pending/unreviewed")
        elif msv is not True:
            need(False, "cold test matches_selected_visual must be boolean")
        if label == "sample":
            dce = cold.get("distinct_candidate_events")
            if dce is False:
                need(False, "candidate boards did not show distinct visual events")
            elif dce is None:
                need(False, "cold test distinct_candidate_events is pending/unreviewed")
            elif dce is not True or not concrete(cold.get("candidate_comparison")):
                need(False, "after blind playback, compare the actual candidate boards; different text is not proof")
    need(cold.get("status") in ("pass", "passed"), "cold two-second test failed/unreviewed")
    need(cold.get("context") == "cold_view", "cold two-second test must be a first view without script/package context")
    need(cold.get("method") in COLD_METHODS, "actual audiovisual cold inspection required")
    need(cold.get("actually_watched") is True and cold.get("actually_heard") is True,
         "cold test must actually watch and hear the bound file")
    # The 2 s fields record first-view observations, not sentence completion.
    # Actual payload timing uses the configured deadline and normal-speed review.
    for key in ("reviewer", "muted_at_1s", "muted_at_2s", "sound_at_2s", "object_named", "tension_or_question"):
        need(concrete(cold.get(key)), "cold test " + key + " observation required")
    effective_relation = host_relation if host_relation is not None else report.get("host_relation")
    if effective_relation is not None:
        need(effective_relation in HOST_RELATIONS,
             "hook host_relation must be one of " + "/".join(HOST_RELATIONS))
    if effective_relation == "part_of_host":
        need(concrete(cold.get("host_system_seen")),
             "cold test host_system_seen visual observation required when host_relation=part_of_host")
        piw = cold.get("part_in_whole_clear")
        if piw is False:
            need(False,
                 "cold viewer could not visually place the mechanism inside its recognizable host or functional cabin/bay; establish macro host-to-part orientation in the 0-5 s opening")
        elif piw is None:
            need(False, "cold test part_in_whole_clear is pending/unreviewed")
        elif piw is not True:
            need(False, "cold test part_in_whole_clear must be boolean")
    ws = cold.get("would_stop")
    if ws is False:
        need(False, "cold viewer would not stop; redesign the first two seconds")
    elif ws is None:
        need(False, "cold test would_stop is pending/unreviewed")
    elif ws is not True:
        need(False, "cold test would_stop must be boolean")


def validate_opening_hook(checks, policy, stage):
    """G3 expansion and G5 use separate, plan-bound evidence for current episodes."""
    qa = checks.qa
    data = obj(getattr(checks, "data", {}))
    if obj(data.get("scope")).get("kind", "episode") != "episode":
        return
    if "opening_hook" not in qa:
        checks.need(not _current(data), "opening hook: qa.opening_hook required for complete episode")
        return
    record = obj(qa.get("opening_hook"))
    hook_policy = policy["opening_hook"]
    if record.get("status") == "not_applicable":
        error = _exemption_error(data, record)
        if error:
            checks.need(False, error)
        return
    plan_hook = obj(obj(obj(data.get("topic_alignment")).get("opening")).get("hook"))
    host_relation = plan_hook.get("host_relation") if "host_relation" in plan_hook else None
    if stage == "G3":
        _validate_report(checks, record.get("sample"), "sample", hook_policy, host_relation=host_relation)
    else:
        expected = obj(qa.get("reviewed_sha256")).get("video")
        if _current(data):
            checks.need(concrete(expected), "opening hook: reviewed final video hash required")
        _validate_report(checks, record.get("final"), "final", hook_policy,
                         expected_sha=expected, host_relation=host_relation)
        checks.need(record.get("status") in ("pass", "passed"), "opening hook: final opening hook status must be pass")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    m = sub.add_parser("measure", help="measure the first seconds of an actual export")
    m.add_argument("video", type=Path)
    m.add_argument("--captions", type=Path, help="SRT/VTT/ASS caption file used by this export")
    m.add_argument("--episode", type=Path, help="bind sample/final report to the current episode opening (workflow 3)")
    m.add_argument("--preview-dir", type=Path, help="write local phone-feed strip and 0-3 s feed clip here")
    m.add_argument("--host-relation", choices=HOST_RELATIONS,
                   help="standalone subject or part_of_host subsystem requiring macro host-to-part orientation")
    m.add_argument("--report", type=Path, required=True, help="new JSON report path inside the episode directory")
    p = sub.add_parser("plan", help="check topic_alignment.opening.hook in an episode.json")
    p.add_argument("episode", type=Path)
    args = parser.parse_args(argv)
    try:
        policy = load_policy()
        if args.command == "plan":
            data = json.loads(args.episode.read_text(encoding="utf-8"))
            errors = episode_hook_errors(data)
            if not errors and "hook" not in obj(obj(data.get("topic_alignment")).get("opening")):
                print("No feed hook in this legacy or explicitly exempt episode.")
                return 0
            for error in errors:
                print("ERROR:", error)
            if not errors:
                print("Hook plan structure passed; appeal still needs the cold two-second test on actual media.")
            return 1 if errors else 0
        if args.report.exists():
            raise ValueError("report exists; use a new receipt filename")
        data = None
        if args.episode:
            data = json.loads(args.episode.read_text(encoding="utf-8"))
            errors = episode_hook_errors(data)
            if errors:
                raise ValueError("; ".join(errors))
        report = measure(args.video, policy, args.captions, args.preview_dir, args.report, args.host_relation,
                         episode=data, episode_root=args.episode.resolve().parent if args.episode else None)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"report": str(args.report), "flags": report["flags"],
                          "measurements": report["measurements"]}, ensure_ascii=False, indent=2))
        return 1 if report["flags"] else 0
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        print("ERROR:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
