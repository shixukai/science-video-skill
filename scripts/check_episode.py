#!/usr/bin/env python3
"""Check a local packet without changing it; optional receipts never grant approval."""
import argparse
from datetime import date, datetime, timezone
import hashlib
import json
import math
import re
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from task_scope import cover_keys, validate_scope
from video_storage import bind_stored_video
from opening_alignment_guard import check_opening_plan
from cover_guard import validate_cover_review, LIMITS as COVER_LIMITS
from stage_checks import Checks, narration_language, validate_output_dimensions
from stage_checks import GATES, check_stage, context_sha256 as stage_context_sha256, semantic_warnings, content_scope, used_asset_ids, substantive, local_repair_scope


REVIEW_KEYS = ("science", "rights", "visual_frames", "mobile_preview", "audio", "narration", "covers")
KINDS = {"real_capture", "real_observation", "screen_recording", "simulation", "ai_generated", "graphic", "audio", "font", "model_3d"}
OUTPUTS = ("video", "cover_3_4", "cover_4_3")


def check_finesse(data):
    """Check evidence declarations, never infer aesthetics from a score."""
    errors = []
    qa = data.get("qa", {})
    qa = qa if isinstance(qa, dict) else {}
    hashes = qa.get("reviewed_sha256", {})
    hashes = hashes if isinstance(hashes, dict) else {}
    visual = qa.get("visual_frames", {}) if isinstance(qa, dict) else {}
    record = visual.get("finesse", {}) if isinstance(visual, dict) else {}
    record = record if isinstance(record, dict) else {}
    def need(ok, message):
        if not ok:
            errors.append("finesse: " + message)
    def text(value):
        return isinstance(value, str) and bool(value.strip())
    need(record.get("status") == "pass" and record.get("target_level") == "L3", "L3 target and actual pass required")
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


def _is_google_flow_url(location):
    if not substantive(location):
        return False
    try:
        service = urlparse(str(location).strip())
        if service.scheme != "https" or service.username:
            return False
        if service.hostname in (
            "speech.platform.bing.com",
            "flow.google.com",
            "aistudio.google.com",
            "generativelanguage.googleapis.com",
        ):
            return True
        return bool(service.hostname == "labs.google" and service.path.startswith(("/fx/tools/flow", "/flow")))
    except ValueError:
        return False


def _is_google_flow_tool(tool_val):
    if not substantive(tool_val):
        return False
    raw = str(tool_val).strip()
    low = raw.lower()
    stem = Path(raw.replace("\\", "/")).stem.lower()
    if low in (
        "qwen3_tts_clone",
        "synthesize_qwen3_clone",
        "synthesize_qwen3_clone.py",
        "scripts/synthesize_qwen3_clone.py",
    ) or stem == "synthesize_qwen3_clone":
        return True
    if any(bad in low for bad in ("synthesize_voice", "qwen", "os_tts")):
        return False
    if low in (
        "indextts2",
        "synthesize_indextts2",
        "synthesize_indextts2.py",
        "scripts/synthesize_indextts2.py",
        "edge-tts",
        "synthesize_edge_tts",
        "synthesize_edge_tts.py",
        "scripts/synthesize_edge_tts.py",
        "google_flow",
        "google flow",
        "google_ai_studio",
        "google ai studio",
        "gemini_tts",
        "gemini-api",
        "gemini_api",
        "gemini-api-cli",
        "gemini_api_cli",
        "gemini_api_cli.py",
        "scripts/gemini_api_cli.py",
        "ffmpeg",
        "prepare_voice_master",
        "prepare_voice_master.py",
        "scripts/prepare_voice_master.py",
    ) or stem in ("indextts2", "synthesize_indextts2", "edge-tts", "synthesize_edge_tts", "gemini-api", "gemini_api_cli", "ffmpeg", "prepare_voice_master"):
        return True
    return _is_google_flow_url(raw)


def _is_indextts2_record(generated):
    return (
        isinstance(generated, dict)
        and generated.get("provider") == "IndexTTS"
        and generated.get("backend") == "local_indextts2"
    )


def _is_qwen3_clone_record(generated):
    return (
        isinstance(generated, dict)
        and generated.get("provider") == "Qwen3-TTS"
        and generated.get("backend") == "local_qwen3_tts_clone"
    )


def _is_creator_clone_record(generated):
    return _is_indextts2_record(generated) or _is_qwen3_clone_record(generated)


def check_qwen3_clone_voice_generation(generated, need, label, language):
    need(
        generated.get("schema_version") == 1
        and generated.get("status") == "generated"
        and generated.get("provider") == "Qwen3-TTS"
        and generated.get("backend") == "local_qwen3_tts_clone"
        and substantive(generated.get("model_id")),
        label + " actual Qwen3-TTS-Base voice clone generation record required",
    )
    voice = generated.get("voice")
    need(
        isinstance(voice, dict)
        and language is not None
        and voice.get("language") == language
        and voice.get("speaker") == "user_clone",
        label + " Qwen3-TTS-Base clone speaker (user_clone) and matching language required",
    )
    ref_sha = voice.get("reference_prompt_sha256") if isinstance(voice, dict) else None
    need(
        bool(re.fullmatch(r"[0-9a-f]{64}", str(ref_sha or ""))),
        label + " Qwen3-TTS-Base clone reference_prompt_sha256 required",
    )
    model_fp = generated.get("model_fingerprint_sha256")
    has_fp = bool(re.fullmatch(r"[0-9a-f]{64}", str(model_fp or "")))
    need(
        substantive(generated.get("model_version_reference")) or has_fp,
        label + " Qwen3-TTS-Base clone model_version_reference or fingerprint digest required",
    )
    need(
        isinstance(generated.get("load_parameters"), dict) and bool(generated.get("load_parameters")),
        label + " actual Qwen3-TTS-Base clone load_parameters required",
    )
    need(
        isinstance(generated.get("effective_generation_params"), dict)
        and bool(generated.get("effective_generation_params")),
        label + " actual Qwen3-TTS-Base clone effective_generation_params required",
    )


def local_indextts2_execution(execution):
    return (
        isinstance(execution, dict)
        and execution.get("status") == "confirmed"
        and execution.get("mode") == "local_project"
        and substantive(execution.get("location"))
        and substantive(execution.get("confirmation_reference"))
    )


def voice_reuse_flags(narration):
    """Return (claimed, valid); an unreviewed take is not accepted reuse."""
    reuse = narration.get("reuse_record")
    if not isinstance(reuse, dict) or reuse.get("status") != "previously_accepted":
        return False, False
    reference = reuse.get("reference")
    digest = narration.get("audio_sha256")
    valid = (isinstance(reference, str) and bool(reference.strip())
             and isinstance(digest, str) and bool(re.fullmatch(r"[0-9a-f]{64}", digest))
             and reuse.get("audio_sha256") == digest)
    return True, valid


def _has_explicit_mandarin_voice_override(narration, generated=None):
    """Return True iff Mandarin non-clone fallback carries an explicit non-placeholder user override."""
    placeholders = {"", "pending", "not_reviewed", "blocked", "auto", "fallback", "default", "n/a", "none", "待审", "待验"}
    candidates = []
    if isinstance(narration, dict) and isinstance(narration.get("voice_override"), dict):
        candidates.append(narration["voice_override"])
    if isinstance(generated, dict) and isinstance(generated.get("voice_override"), dict):
        candidates.append(generated["voice_override"])
    for ov in candidates:
        flag = (
            ov.get("authorized_chinese_fallback") is True
            or ov.get("authorized_non_clone_mandarin") is True
        )
        reason = ov.get("reason")
        auth_ref = ov.get("user_authorization_reference") or ov.get("confirmation_reference")
        reason_ok = substantive(reason) and str(reason).strip().lower() not in placeholders
        ref_str = str(auth_ref or "").strip().lower()
        ref_ok = (
            substantive(auth_ref)
            and ref_str not in placeholders
            and "series default" not in ref_str
        )
        if flag and reason_ok and ref_ok:
            return True
    return False


def check_indextts2_voice_generation(generated, need, label, language):
    need(
        generated.get("schema_version") == 1
        and generated.get("status") == "generated"
        and generated.get("provider") == "IndexTTS"
        and generated.get("backend") == "local_indextts2"
        and substantive(generated.get("model_id")),
        label + " actual IndexTTS-2.5 generation record required",
    )
    voice = generated.get("voice")
    need(
        isinstance(voice, dict)
        and language is not None
        and voice.get("language") == language
        and substantive(voice.get("speaker")),
        label + " IndexTTS-2.5 voice speaker and matching language required",
    )
    ref_sha = voice.get("reference_prompt_sha256") if isinstance(voice, dict) else None
    need(
        bool(re.fullmatch(r"[0-9a-f]{64}", str(ref_sha or ""))),
        label + " IndexTTS-2.5 reference_prompt_sha256 required",
    )
    commit = generated.get("repo_commit")
    ckpt_fp = generated.get("checkpoints_fingerprint_sha256")
    has_hashes = bool(re.fullmatch(r"[0-9a-f]{40}", str(commit or ""))) and bool(
        re.fullmatch(r"[0-9a-f]{64}", str(ckpt_fp or ""))
    )
    need(
        substantive(generated.get("model_version_reference")) or has_hashes,
        label + " IndexTTS-2.5 model_version_reference or repo/checkpoints digest required",
    )
    need(
        isinstance(generated.get("load_parameters"), dict) and bool(generated.get("load_parameters")),
        label + " actual IndexTTS-2.5 load_parameters required",
    )
    need(
        isinstance(generated.get("effective_generation_params"), dict)
        and bool(generated.get("effective_generation_params")),
        label + " actual IndexTTS-2.5 effective_generation_params required",
    )


def cloud_voice_execution(execution):
    location = execution.get("location")
    if (execution.get("status") != "confirmed" or execution.get("mode") != "service"
            or not substantive(location) or not substantive(execution.get("confirmation_reference"))):
        return False
    return _is_google_flow_url(location)


def check_cloud_voice_generation(generated, need, evidence, label, language):
    backend = str(generated.get("backend") or "")
    provider = generated.get("provider")
    bad_backend = any(tok in backend.lower() for tok in ("local", "qwen", "os_tts"))
    need(generated.get("schema_version") == 1 and generated.get("status") == "generated"
         and provider in ("Microsoft Edge", "Google Flow", "Google AI Studio", "Google Gemini API", "Google")
         and substantive(backend) and not bad_backend
         and substantive(generated.get("model_id")),
         label + " actual edge-tts (Microsoft Edge), Google AI Studio, Google Gemini API, or Google Flow voice synthesis provider/backend/model required")
    voice = generated.get("voice")
    need(isinstance(voice, dict) and language is not None and voice.get("language") == language,
         label + " cloud voice language must match the narration version")
    if provider == "Microsoft Edge" and isinstance(voice, dict):
        if language == "Chinese":
            need(voice.get("speaker") == "zh-CN-YunxiNeural" and voice.get("rate", "+4%") == "+4%",
                 label + " default Chinese edge-tts voice must be zh-CN-YunxiNeural at rate +4%")
        elif language == "English":
            need(substantive(voice.get("speaker")) and str(voice.get("speaker")).endswith("Neural"),
                 label + " English edge-tts voice must specify a valid Neural speaker")
    evidence(generated.get("cloud_evidence"), label + " cloud generation evidence")


def check_voice_segments(narration, root, *, cloud=False, cloud_language="Chinese"):
    """Bind ordered whole segments and listening evidence; never infer voice quality."""
    root = Path(root).resolve()
    errors = []

    def need(ok, message):
        if not ok:
            errors.append("narration segments: " + message)
        return bool(ok)

    def obj(value):
        return value if isinstance(value, dict) else {}

    def text(value):
        return isinstance(value, str) and bool(value.strip())

    def number(value):
        try:
            return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        except OverflowError:
            return False

    def observed(value):
        return substantive(value) and value.strip().lower() not in (
            "not_reviewed", "not reviewed", "blocked", "未验", "待审", "待验", "待听验")

    def evidence(ref, label):
        ref = obj(ref)
        name = ref.get("file")
        if not need(text(name), label + " file required"):
            return None
        try:
            path = (root / name).resolve()
            if not need(not Path(name).is_absolute() and path.is_relative_to(root) and path.is_file(),
                        label + " path missing/unsafe"):
                return None
            if not need(ref.get("sha256") == file_sha256(path), label + " hash stale/missing"):
                return None
            return path
        except (OSError, ValueError, RuntimeError):
            need(False, label + " path unreadable/unsafe")
            return None

    def read_record(ref, label):
        path = evidence(ref, label)
        if path:
            try:
                result = json.loads(path.read_text(encoding="utf-8"))
                if need(isinstance(result, dict), label + " must be an object"):
                    return result
            except (OSError, ValueError):
                need(False, label + " unreadable JSON")
        return {}

    def audio_info(path, label):
        probe = shutil.which("ffprobe")
        if path is None or not need(bool(probe), "ffprobe required for segment audio bounds"):
            return None
        try:
            result = subprocess.run([probe, "-v", "error", "-show_format", "-show_streams",
                                     "-of", "json", str(path)], capture_output=True, text=True, timeout=60)
            meta = obj(json.loads(result.stdout))
            streams = meta.get("streams", [])
            streams = streams if isinstance(streams, list) else []
            audio = [s for s in streams if isinstance(s, dict) and s.get("codec_type") == "audio"]
            if not need(result.returncode == 0 and len(audio) == 1 and len(streams) == 1,
                        label + " must contain one PCM audio stream only"):
                return None
            stream = audio[0]
            duration = float(obj(meta.get("format")).get("duration", 0))
            rate, channels = int(stream.get("sample_rate", 0)), int(stream.get("channels", 0))
            codec = stream.get("codec_name", "")
            if not need(isinstance(codec, str) and codec.startswith("pcm_") and rate > 0 and channels > 0
                        and math.isfinite(duration) and duration > 0, label + " PCM format/duration invalid"):
                return None
            return {"format": (codec, rate, channels), "duration": duration}
        except (OSError, ValueError, TypeError, OverflowError, subprocess.TimeoutExpired):
            need(False, label + " audio unreadable")
            return None

    manifest = read_record(narration.get("generation_manifest"), "generation manifest")
    need(manifest.get("schema_version") == 1 and manifest.get("mode") == "ordered_full_segments",
         "ordered_full_segments manifest schema required")
    reason = obj(manifest.get("reason"))
    need(reason.get("kind") in ("interface_limit", "generation_stability", "contextual_retake")
         and observed(reason.get("note")), "actual necessary segmentation reason required")
    evidence(reason.get("evidence"), "segmentation reason evidence")
    script_ref = obj(manifest.get("script"))
    need(script_ref.get("file") == narration.get("script_file")
         and script_ref.get("sha256") == narration.get("script_sha256"), "manifest must bind current whole script")
    script_path = evidence(script_ref, "whole script")
    script_bytes = None
    if script_path:
        try:
            script_bytes = script_path.read_bytes()
            need(bool(script_bytes.decode("utf-8").strip()), "whole script must be nonempty UTF-8")
        except (OSError, UnicodeDecodeError):
            need(False, "whole script must be readable UTF-8")
    segments = manifest.get("segments")
    if not need(isinstance(segments, list) and len(segments) >= 2, "at least two ordered segments required"):
        segments = []
    ids, inputs, sources, infos = [], [], [], []
    baseline = None
    execution = obj(narration.get("execution"))
    for index, segment in enumerate(segments):
        segment = obj(segment)
        label = "segment " + str(index + 1)
        ident = segment.get("id")
        need(text(ident) and ident not in ids, label + " id missing/duplicate")
        ids.append(ident)
        input_ref, output_ref = obj(segment.get("input")), obj(segment.get("output"))
        input_path = evidence(input_ref, label + " input")
        if input_path:
            try:
                raw = input_path.read_bytes()
                need(bool(raw.decode("utf-8").strip()), label + " input must be nonempty UTF-8")
                inputs.append(raw)
            except (OSError, UnicodeDecodeError):
                need(False, label + " input must be readable UTF-8")
        output_path = evidence(output_ref, label + " output")
        infos.append(audio_info(output_path, label))
        sources.append({"segment_id": ident, "file": output_ref.get("file"), "sha256": output_ref.get("sha256")})
        generated = read_record(segment.get("generation_record"), label + " generation record")
        is_indextts2_seg = _is_indextts2_record(generated)
        is_qwen3_clone_seg = _is_qwen3_clone_record(generated)
        is_creator_clone_seg = is_indextts2_seg or is_qwen3_clone_seg
        if cloud:
            if is_indextts2_seg and cloud_language == "Chinese":
                check_indextts2_voice_generation(generated, need, label, cloud_language)
            elif is_qwen3_clone_seg and cloud_language == "Chinese":
                check_qwen3_clone_voice_generation(generated, need, label, cloud_language)
            else:
                if cloud_language == "Chinese":
                    need(
                        _has_explicit_mandarin_voice_override(narration, generated),
                        label + " Mandarin episodes require the creator's local IndexTTS-2.5 cloned voice (local_indextts2 / user_clone); non-clone Chinese voice requires explicit narration.voice_override authorization",
                    )
                check_cloud_voice_generation(generated, need, evidence, label, cloud_language)
        elif is_indextts2_seg:
            check_indextts2_voice_generation(generated, need, label, "Chinese")
        elif is_qwen3_clone_seg:
            check_qwen3_clone_voice_generation(generated, need, label, "Chinese")
        else:
            seg_voice = generated.get("voice") if isinstance(generated.get("voice"), dict) else {}
            if seg_voice.get("language") == "Chinese":
                need(
                    _has_explicit_mandarin_voice_override(narration, generated),
                    label + " Mandarin episodes require the creator's local IndexTTS-2.5 cloned voice (local_indextts2 / user_clone); non-clone Chinese voice requires explicit narration.voice_override authorization",
                )
            need(generated.get("schema_version") == 1 and generated.get("status") == "generated"
                 and generated.get("provider") in ("IndexTTS", "Microsoft Edge", "Qwen") and text(generated.get("backend"))
                 and text(generated.get("model_id")), label + " actual IndexTTS, edge-tts or Qwen generation record required")
        actual_execution = obj(generated.get("execution"))
        if cloud and not (is_creator_clone_seg and cloud_language == "Chinese"):
            confirmed_execution = cloud_voice_execution(execution)
        elif is_creator_clone_seg:
            confirmed_execution = local_indextts2_execution(execution)
        else:
            confirmed_execution = execution.get("status") == "confirmed" and execution.get("mode") in ("local_project", "service")
        need(confirmed_execution
             and all(text(execution.get(k)) and actual_execution.get(k) == execution.get(k)
                     for k in ("status", "mode", "location", "confirmation_reference")),
             label + " execution differs from confirmed location")
        revision, model_hash = generated.get("resolved_model_revision"), generated.get("model_manifest_sha256")
        voice = obj(generated.get("voice"))
        effective = generated.get("effective_generation_params")
        runtime = generated.get("load_parameters") if execution.get("mode") == "local_project" else generated.get("runtime_parameters")
        if not cloud and not is_creator_clone_seg:
            if revision or model_hash:
                need(bool(re.fullmatch(r"[0-9a-f]{40}", str(revision)))
                     and bool(re.fullmatch(r"[0-9a-f]{64}", str(model_hash))), label + " model version evidence invalid")
            else:
                need(text(generated.get("model_version_reference")), label + " model version evidence required")
            if generated.get("provider") == "Microsoft Edge":
                need(voice.get("speaker") == "zh-CN-YunxiNeural"
                     and voice.get("language") == "Chinese"
                     and voice.get("rate", "+4%") == "+4%",
                     label + " default edge-tts voice zh-CN-YunxiNeural (+4%) required")
            else:
                need(text(voice.get("speaker")) and voice.get("speaker") == "Serena"
                     and voice.get("language") == "Chinese"
                     and text(voice.get("instruct")), label + " actual voice and instruct required")
            need(isinstance(effective, dict) and bool(effective), label + " actual effective generation parameters required")
            need(isinstance(runtime, dict) and bool(runtime), label + " actual runtime parameters required")
        config = {key: generated.get(key) for key in ("backend", "provider", "model_id", "resolved_model_revision",
                  "model_manifest_sha256", "repo_commit", "checkpoints_fingerprint_sha256",
                  "model_fingerprint_sha256", "model_version_reference", "voice", "effective_generation_params",
                  "actual_device", "environment")}
        config["runtime"] = runtime
        try:
            encoded = json.dumps(config, ensure_ascii=False, sort_keys=True, allow_nan=False)
            if baseline is None:
                baseline = encoded
            else:
                need(encoded == baseline, label + " voice/model/runtime/effective parameters drift")
        except (TypeError, ValueError):
            need(False, label + " configuration must contain finite JSON values")
        generated_input, generated_output = obj(generated.get("input")), obj(generated.get("output"))
        need(generated_input.get("sha256") == input_ref.get("sha256")
             and generated_input.get("text_transformation") == "none", label + " generation input mismatch/transformation")
        need(generated_output.get("sha256") == output_ref.get("sha256"), label + " generation output mismatch")
    need(script_bytes is not None and len(inputs) == len(segments) and b"".join(inputs) == script_bytes,
         "ordered segment inputs must exactly reconstruct whole script bytes")

    final_post = read_record(narration.get("postprocess_record"), "multi-source postprocess record")
    master_mode = final_post.get("mode")
    mastered = master_mode in ("whole_track_linear_gain", "whole_track_speech_polish")
    post = (read_record(final_post.get("upstream_record"), "upstream concatenation record")
            if mastered else final_post)
    need(post.get("schema_version") == 1 and post.get("status") == "processed"
         and post.get("mode") == "concatenate_full_segments" and not post.get("source")
         and (not mastered or not post.get("upstream_record")),
         "multi-source postprocess must concatenate complete segments")
    need(post.get("sources") == sources, "postprocess sources must match all ordered segment outputs")
    steps = post.get("steps")
    need(isinstance(steps, list) and bool(steps)
         and all(isinstance(s, dict) and text(s.get("tool")) and text(s.get("version")) and bool(s.get("parameters"))
                 for s in steps), "postprocess actual tool/version/parameters required")
    if cloud and isinstance(steps, list):
        need(all(_is_google_flow_tool(s.get("tool")) for s in steps if isinstance(s, dict)),
             "narration: Google Flow voice processing must run in Google Flow without local audio tools")
    assembly_ref = obj(post.get("output"))
    assembly_path = evidence(assembly_ref, "assembled output")
    assembly_info = audio_info(assembly_path, "assembled output")
    output_ref = obj(final_post.get("output"))
    need(output_ref.get("sha256") == narration.get("audio_sha256"), "postprocess output must bind current narration")
    output_info = assembly_info
    if mastered:
        need(final_post.get("schema_version") == 1 and final_post.get("status") == "processed"
             and not final_post.get("sources"), "whole-track master record schema invalid")
        source_ref = obj(final_post.get("source"))
        need(all(source_ref.get(key) == assembly_ref.get(key) for key in ("file", "sha256")),
             "whole-track master source must exactly bind upstream assembled output")
        evidence(source_ref, "whole-track master source")
        master_steps = final_post.get("steps")
        valid_step = (isinstance(master_steps, list) and len(master_steps) == 1
                      and isinstance(master_steps[0], dict)
                      and text(master_steps[0].get("tool")) and text(master_steps[0].get("version")))
        need(valid_step, "whole-track master requires one actual gain/resample step")
        if cloud and valid_step:
            need(_is_google_flow_tool(master_steps[0].get("tool")),
                 "narration: Google Flow voice processing must run in Google Flow without local audio tools")
        params = obj(master_steps[0].get("parameters")) if valid_step else {}
        rate = params.get("output_sample_rate_hz")
        if master_mode == "whole_track_speech_polish":
            need(params.get("processing_mode") == "whole_track_speech_polish"
                 and params.get("speed_factor") == 1 and not isinstance(params.get("speed_factor"), bool)
                 and params.get("pitch_shift_semitones") == 0 and not isinstance(params.get("pitch_shift_semitones"), bool)
                 and params.get("channels") == "preserve" and params.get("codec") == "pcm_f32le"
                 and params.get("per_shot_normalization") is False and params.get("echo") == "none"
                 and text(params.get("filter_chain"))
                 and isinstance(rate, int) and not isinstance(rate, bool) and rate > 0,
                 "whole-track speech polish permits declared non-echo EQ/comp/loudnorm and resampling only, preserving pitch/speed")
        else:
            need(params.get("processing_mode") == "whole_track_linear_gain" and number(params.get("gain_db"))
                 and params.get("speed_factor") == 1 and not isinstance(params.get("speed_factor"), bool)
                 and params.get("pitch_shift_semitones") == 0 and not isinstance(params.get("pitch_shift_semitones"), bool)
                 and params.get("channels") == "preserve" and params.get("codec") == "pcm_f32le"
                 and params.get("per_shot_normalization") is False and params.get("dynamic_compression") is False
                 and isinstance(rate, int) and not isinstance(rate, bool) and rate > 0,
                 "whole-track master permits only declared constant gain and resampling, without pitch/speed/dynamic processing")
        output_path = evidence(output_ref, "whole-track master output")
        output_info = audio_info(output_path, "whole-track master output")
        if output_info is not None:
            need(output_info["format"][:2] == ("pcm_f32le", rate),
                 "whole-track master actual PCM codec/rate differs from declared transform")
        if assembly_info is not None and output_info is not None:
            need(assembly_info["format"][2] == output_info["format"][2],
                 "whole-track master must preserve assembled channels")
            # A rate conversion may round at the PCM sample boundary. This is
            # timing/provenance validation, not a voice-quality or pitch test.
            extra_tol = 0.005 if master_mode == "whole_track_speech_polish" else 0.000001
            precision = 1 / assembly_info["format"][1] + 1 / output_info["format"][1] + extra_tol
            need(abs(assembly_info["duration"] - output_info["duration"]) <= precision,
                 "whole-track master must preserve complete assembled duration; cuts/gaps/speed changes unsupported")
    valid_infos = bool(infos) and all(info is not None for info in infos) and assembly_info is not None
    boundaries = []
    if valid_infos:
        need(all(info["format"] == assembly_info["format"] for info in infos),
             "complete segments and output must share PCM codec/sample rate/channels")
        elapsed = 0.0
        for info in infos[:-1]:
            elapsed += info["duration"]
            boundaries.append(elapsed)
        need(abs(sum(info["duration"] for info in infos) - assembly_info["duration"]) < 0.05,
             "assembled duration must equal complete ordered source durations; cuts/gaps unsupported")

    review = obj(narration.get("source_listen_review"))
    need(review.get("status") == "pass" and review.get("scope") == "assembled_voice_track"
         and review.get("heard") is True and review.get("method") == "continuous_playback"
         and review.get("playback_speed") == 1 and not isinstance(review.get("playback_speed"), bool),
         "ready segmented narration requires actual normal-speed boundary listening")
    need(review.get("file") == output_ref.get("file") and review.get("sha256") == output_ref.get("sha256"),
         "boundary listening must bind current assembled audio")
    for key in ("reviewer", "capability", "environment", "reviewed_at"):
        need(observed(review.get(key)), "boundary listening " + key + " required")
    reviews = review.get("boundaries")
    if not need(isinstance(reviews, list) and len(reviews) == max(0, len(segments) - 1),
                "every adjacent segment boundary must have listening evidence"):
        reviews = []
    for index, item in enumerate(reviews):
        item = obj(item)
        label = "boundary " + str(index + 1)
        need(("status" not in item or item["status"] == "pass")
             and ("heard" not in item or item["heard"] is True),
             label + " explicit failed/unheard review cannot be overridden by overall pass")
        need(index + 1 < len(ids) and item.get("left_segment_id") == ids[index]
             and item.get("right_segment_id") == ids[index + 1], label + " segment order mismatch")
        at, span = item.get("at_seconds"), item.get("range")
        timing_valid = index < len(boundaries) and number(at) and abs(at - boundaries[index]) < 0.05
        need(timing_valid, label + " time must match actual source durations")
        valid_span = isinstance(span, list) and len(span) == 2 and all(number(v) for v in span)
        need(valid_span and timing_valid and 0 <= span[0] < at < span[1]
             and output_info is not None and span[1] <= output_info["duration"] + 0.001,
             label + " listening range must cross the actual join")
        need(observed(item.get("note")), label + " actual continuity observations required")
        evidence(item.get("evidence"), label + " listening evidence")
    return errors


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
            errors.extend(check_stage(data, root, stage, stored_video=stored_video))
        notes.append("Stage evidence checks only; no actual viewing, quality or authorization is supplied by the checker")
        return errors, notes
    complete = stage in ("delivery", "quality", "publish_ready")
    selection = Checks(data, root, stored_video=stored_video); validate_scope(selection); validate_topic_selection(selection)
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

    def hashed_file(ref, label):
        ref = ref if isinstance(ref, dict) else {}
        path = local_file(ref.get("file"), label)
        if path:
            require(ref.get("sha256") == selection.evidence_digest(path), label + " hash stale/missing")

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
    if voice_type == "synthetic":
        require(nonempty(narration.get("disclosure")), "narration: synthetic voice disclosure required")
    reused, valid_reuse = voice_reuse_flags(narration)
    execution = narration.get("execution", {})
    execution = execution if isinstance(execution, dict) else {}

    def _safe_read_rel_json(rel_name):
        if not isinstance(rel_name, str) or not rel_name.strip() or Path(rel_name).is_absolute():
            return None
        try:
            cand = (root / rel_name).resolve()
            if not cand.is_relative_to(root) or not cand.is_file():
                return None
            obj_val = json.loads(cand.read_text(encoding="utf-8"))
            return obj_val if isinstance(obj_val, dict) else None
        except (OSError, ValueError, RuntimeError):
            return None

    cloud_uses_indextts2 = False
    if cloud_narration and language == "Chinese":
        single_peek = narration.get("generation_record")
        if isinstance(single_peek, dict) and nonempty(single_peek.get("file")):
            rec_peek = _safe_read_rel_json(single_peek.get("file"))
            cloud_uses_indextts2 = _is_creator_clone_record(rec_peek)
        elif isinstance(narration.get("generation_manifest"), dict) and nonempty(narration["generation_manifest"].get("file")):
            man_peek = _safe_read_rel_json(narration["generation_manifest"].get("file"))
            segs_peek = man_peek.get("segments") if isinstance(man_peek, dict) else None
            if isinstance(segs_peek, list) and segs_peek and isinstance(segs_peek[0], dict):
                s0_ref = segs_peek[0].get("generation_record")
                if isinstance(s0_ref, dict):
                    cloud_uses_indextts2 = _is_creator_clone_record(_safe_read_rel_json(s0_ref.get("file")))

    if cloud_narration and (ready or complete):
        require(voice_type == "synthetic", "narration: the Google Flow route requires Google Flow-generated voiceover")
        if cloud_uses_indextts2:
            require(local_indextts2_execution(execution), "narration: confirmed local IndexTTS-2.5 execution location/reference required")
        else:
            require(cloud_voice_execution(execution), "narration: confirmed cloud service location/reference required")
    elif voice_type == "synthetic" and ready and not reused:
        require(execution.get("status") == "confirmed"
                and execution.get("mode") in ("local_project", "service")
                and nonempty(execution.get("location"))
                and nonempty(execution.get("confirmation_reference")),
                "narration: confirmed Qwen execution location/reference required")
    manifest_ref = narration.get("generation_manifest")
    has_manifest = bool(manifest_ref) and (not isinstance(manifest_ref, dict) or any(manifest_ref.values()))
    if has_manifest and (ready or complete):
        single_ref = narration.get("generation_record")
        has_single = bool(single_ref) and (not isinstance(single_ref, dict) or any(single_ref.values()))
        require(voice_type == "synthetic" and (cloud_narration or not reused) and not has_single,
                "narration: choose exactly one generation manifest, single generation record or accepted reuse")
        errors.extend(check_voice_segments(narration, root, cloud=cloud_narration, cloud_language=language))
    if complete:
        require(ready and voice_type in ("human", "synthetic"), f"narration: ready {language or 'Chinese'} voiceover required; captions/music alone are incomplete")
        require(nonempty(narration_id), "narration: recorded voiceover asset_id required")
        require(nonempty(narration.get("series_sample_reference")), "narration: first shared series voice sample reference required")
    if complete or (cloud_narration and ready):
        if voice_type == "synthetic":
            if reused:
                require(valid_reuse, "narration: existing accepted audio reference/hash required")
            if not has_manifest and (cloud_narration or not reused):
                record_ref = narration.get("generation_record", {})
                record_ref = record_ref if isinstance(record_ref, dict) else {}
                record_file = local_file(record_ref.get("file"), "narration generation record")
                if record_file:
                    require(file_sha256(record_file) == record_ref.get("sha256"), "narration: stale generation record hash")
                    try:
                        generated = json.loads(record_file.read_text(encoding="utf-8"))
                        require(isinstance(generated, dict), "narration: malformed generation record")
                        if not isinstance(generated, dict):
                            generated = {}
                        is_indextts2 = _is_indextts2_record(generated)
                        is_qwen3_clone = _is_qwen3_clone_record(generated)
                        is_creator_clone = is_indextts2 or is_qwen3_clone
                        if language == "Chinese" and not is_creator_clone:
                            require(
                                _has_explicit_mandarin_voice_override(narration, generated),
                                "narration: Mandarin episodes require the creator's local IndexTTS-2.5 cloned voice (local_indextts2 / user_clone); silent fallback to non-clone Chinese TTS is forbidden without explicit narration.voice_override authorization",
                            )
                        if cloud_narration:
                            if is_indextts2 and language == "Chinese":
                                check_indextts2_voice_generation(generated, require, "narration:", language)
                            elif is_qwen3_clone and language == "Chinese":
                                check_qwen3_clone_voice_generation(generated, require, "narration:", language)
                            else:
                                check_cloud_voice_generation(generated, require, hashed_file, "narration:", language)
                        elif is_indextts2:
                            check_indextts2_voice_generation(generated, require, "narration:", "Chinese")
                        elif is_qwen3_clone:
                            check_qwen3_clone_voice_generation(generated, require, "narration:", "Chinese")
                        else:
                            require(generated.get("status") == "generated" and nonempty(generated.get("backend"))
                                    and generated.get("provider") in ("IndexTTS", "Microsoft Edge", "Qwen")
                                    and nonempty(generated.get("model_id")), "narration: actual synthesis backend/model required")
                        actual_execution = generated.get("execution", {})
                        require(isinstance(actual_execution, dict)
                                and all(actual_execution.get(k) == execution.get(k)
                                        for k in ("status", "mode", "location", "confirmation_reference")),
                                "narration: generation execution differs from confirmed location")
                        if not cloud_narration and not is_creator_clone:
                            revision = generated.get("resolved_model_revision")
                            manifest = generated.get("model_manifest_sha256")
                            if revision or manifest:
                                require(bool(re.fullmatch(r"[0-9a-f]{40}", str(revision)))
                                        and bool(re.fullmatch(r"[0-9a-f]{64}", str(manifest))),
                                        "narration: resolved model revision/manifest required when claimed")
                            else:
                                require(nonempty(generated.get("model_version_reference")),
                                        "narration: actual model version reference or unavailable-version evidence required")
                            voice = generated.get("voice", {})
                            if generated.get("provider") == "Microsoft Edge":
                                require(isinstance(voice, dict) and voice.get("speaker") == "zh-CN-YunxiNeural"
                                        and voice.get("language") == "Chinese"
                                        and voice.get("rate", "+4%") == "+4%",
                                        "narration: current voice configuration changed")
                            else:
                                require(isinstance(voice, dict) and voice.get("speaker") == "Serena"
                                        and voice.get("language") == "Chinese",
                                        "narration: current voice configuration changed")
                        source = generated.get("input", {})
                        require(isinstance(source, dict) and source.get("sha256") == narration.get("script_sha256")
                                and nonempty(narration.get("script_sha256")), "narration: generation input differs from current script")
                        output = generated.get("output", {})
                        output = output if isinstance(output, dict) else {}
                        require(nonempty(output.get("sha256")), "narration: generation output hash required")
                        if narration.get("postprocess_record"):
                            post_ref = narration["postprocess_record"]
                            post_ref = post_ref if isinstance(post_ref, dict) else {}
                            post_file = local_file(post_ref.get("file"), "narration postprocess record")
                            if post_file:
                                require(file_sha256(post_file) == post_ref.get("sha256"), "narration: stale postprocess record hash")
                                post = json.loads(post_file.read_text(encoding="utf-8"))
                                valid_post = (isinstance(post, dict) and post.get("status") == "processed"
                                              and isinstance(post.get("source"), dict) and post["source"].get("sha256") == output.get("sha256")
                                              and isinstance(post.get("output"), dict) and post["output"].get("sha256") == narration.get("audio_sha256")
                                              and isinstance(post.get("steps"), list) and bool(post["steps"]))
                                require(valid_post, "narration: postprocess source/output/steps must bind actual audio")
                                if cloud_narration and valid_post:
                                    require(all(_is_google_flow_tool(s.get("tool")) for s in post["steps"] if isinstance(s, dict)),
                                            "narration: Google Flow voice processing must run in Google Flow without local audio tools")
                        else:
                            require(output.get("sha256") == narration.get("audio_sha256"), "narration: generated output differs from actual audio")
                    except (OSError, ValueError, TypeError) as exc:
                        require(False, "narration: unreadable generation/postprocess record: " + str(exc))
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
        require(qa_book.get("status") == "pass" and nonempty(qa_book.get("note")), "qa.shotbook: actual representative audiovisual review required")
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

    errors.extend(check_stage(data, root, "G6" if stage == "publish_ready" else "G5", stored_video=stored_video))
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
        require(isinstance(record, dict) and record.get("status") == "pass" and nonempty(record.get("note")), f"qa.{key}: actual pass and specific review note required")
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
    "scripts/scene_context_guard.py",
    "scripts/stage_checks.py",
    "scripts/subject_motion.py",
    "scripts/task_scope.py",
    "scripts/title_wording.py",
    "scripts/topic_index.py",
    "scripts/topic_selection_guard.py",
    "scripts/video_storage.py",
    "config/production-policy.json",
    "config/series-profile.json",
    "assets/production-asset.schema.json",
    "indexes/rule-owners.json",
)


def validation_resources():
    """Fingerprint shipped validation rules, not machine-local settings or external evidence."""
    root = Path(__file__).resolve().parents[1]
    return {name: file_sha256(root / name) for name in VALIDATION_RESOURCE_PATHS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("episode", type=Path)
    parser.add_argument("--stage", choices=("plan", "covers", "delivery", "publish_ready", *GATES), required=True)
    parser.add_argument("--stored-video", type=Path,
                        help="verify the accepted video at its configured release-candidate or archive location")
    parser.add_argument("--report", type=Path,
                        help="save a JSON local-check receipt to a NEW file; never changes QA or approvals")
    args = parser.parse_args()
    started_at = datetime.now(timezone.utc).isoformat()
    errors, notes = [], []
    packet_hash, resources, stored_video = None, {}, None
    result, exit_code = "invalid_input", 2
    try:
        # Refuse existing files (including dangling symlinks) before expensive checks.
        if args.report and (args.report.exists() or args.report.is_symlink()):
            raise FileExistsError(f"report already exists; choose a new receipt path: {args.report}")
        raw = args.episode.read_bytes()
        packet_hash = hashlib.sha256(raw).hexdigest()
        resources = validation_resources() if args.report else {}
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("episode JSON must be an object")
        episode_dir = args.episode.resolve().parent
        if args.stored_video is not None:
            if args.stage not in ("delivery", "publish_ready", "G5", "G6", "G7"):
                raise ValueError("--stored-video applies only to final delivery and release checks")
            stored_video = bind_stored_video(data, episode_dir, args.stored_video)
            errors, notes = check(data, episode_dir, args.stage, stored_video=stored_video)
            if not stored_video.unchanged():
                errors.append("stored video changed during validation")
        else:
            errors, notes = check(data, episode_dir, args.stage)
        if file_sha256(args.episode) != packet_hash:
            errors.append("episode changed during validation; rerun against a stable packet")
        if args.report and validation_resources() != resources:
            errors.append("checker resources changed during validation; rerun with a fixed checker version")
        result, exit_code = ("blocked", 1) if errors else ("local_checks_pass", 0)
    except (OSError, ValueError, TypeError) as exc:
        errors.append(str(exc))
    if args.report:
        receipt = {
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
    for error in errors:
        print(f"ERROR: {error}", file=stream)
    print(f"{args.stage.upper()}: {result.upper().replace('_', ' ')}", file=stream)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
