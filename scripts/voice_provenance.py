"""Shared current-voice evidence for plan, rendering gates and final QA.

These checks bind records and bytes. They do not confer rights or listening approval.
"""
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import unicodedata
from urllib.parse import urlparse

if __package__:
    from . import evidence_scope
    from .narration_wording import narration_wording_issue
    from .scene_context_guard import concrete, obj
else:
    import evidence_scope
    from narration_wording import narration_wording_issue
    from scene_context_guard import concrete, obj


VOICE_RECORDS = {"gain_review", "gain_acceptance", "generation_record", "generation_manifest", "postprocess_record", "upstream_record"}


def _voice_ref_declared(ref):
    """Only absent or blank template slots are inactive, not malformed references."""
    return ref is not None and (not isinstance(ref, dict) or any(v not in (None, "") for v in ref.values()))


def voice_source_path(name):
    """Reject absolute and parent paths before normalizing away their spelling."""
    return text(name) and not PureWindowsPath(name).anchor and ".." not in PureWindowsPath(name).parts


def active_voice(narration, source):
    """Check the selected branch, never a provider's retained review history."""
    if evidence_scope.veto(narration):
        raise ValueError("narration declaration is ineligible")
    fields = ["gain_review", "source_listen_review"]
    if source in ("generation_record", "generation_manifest"):
        fields += [source, "postprocess_record", "execution", "voice_override"]
    elif source == "reuse":
        fields.append("reuse_record")
    evidence_scope.formal(*(narration.get(k) for k in fields))


def voice_record(raw, ref):
    body = evidence_scope.checked(evidence_scope.parse(raw), ref)
    if body.get("dry_run", False) is not False or any(
            type(body[k]) is not int or body[k] != 0 for k in ("returncode", "exit_code") if k in body):
        raise ValueError("unsuccessful or simulated voice evidence")
    if "schema_version" in body and type(body["schema_version"]) is not int:
        raise ValueError("voice evidence schema_version must be an integer")
    return body


def read_voice_source(path, row):
    """Parse a parent only from the bytes bound by its referring record."""
    evidence_scope.formal(row)
    role = row["role"]
    if role in VOICE_RECORDS:
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
    else:
        with path.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if row["sha256"] != digest:
        raise ValueError(f"Stale {role} SHA-256: {path.name}")
    if role in VOICE_RECORDS:
        data = voice_record(raw, row)
        if not isinstance(data, dict) or not data:
            raise ValueError(f"Malformed {role}: {path.name}")
        return data


def ready_voice_asset(data):
    """Identify the current narration track, independent of how it was produced."""
    narration = obj(data.get("narration"))
    ident = narration.get("asset_id")
    assets = data.get("assets")
    matches = [obj(asset) for asset in assets if obj(asset).get("id") == ident] if isinstance(assets, list) else []
    if not concrete(ident) or len(matches) != 1 or matches[0].get("kind") != "audio":
        raise ValueError("narration: asset_id must reference exactly one audio asset")
    digest = narration.get("audio_sha256")
    if not text(digest) or digest != matches[0].get("sha256"):
        raise ValueError("narration: ready audio_sha256 must match the audio asset")
    evidence_scope.formal(matches[0])
    return matches[0]


def reuse_subtitles(data):
    """Return the active legacy subtitle edge, if declared, for ready, G5 and delivery."""
    reuse = data["narration"]["reuse_record"]
    if "subtitles" not in reuse:
        return None
    ref = obj(reuse["subtitles"])
    evidence_scope.formal(ref)
    name, digest = ref.get("file"), ref.get("sha256")
    if not voice_source_path(name) or "\x00" in name or name.endswith(("/", "\\")):
        raise ValueError("accepted subtitles require an episode-relative file")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("accepted subtitles require a SHA-256")
    current = obj(data.get("deliverables")).get("captions")
    reviewed = obj(obj(data.get("qa")).get("reviewed_sha256"))
    if current and current != name:
        raise ValueError("accepted subtitles differ from current captions")
    if "captions" in reviewed and reviewed["captions"] != digest:
        raise ValueError("accepted subtitles differ from reviewed captions SHA-256")
    return ref


def voice_sources(data, source, read):
    """Walk only typed episode-relative voice links, never arbitrary provider paths."""
    narration = data["narration"]
    active_voice(narration, source)
    rows = []

    def visit(role, ref, parent=""):
        ref = obj(ref)
        evidence_scope.formal(ref)
        row = {"role": role, "file": ref.get("file"), "sha256": ref.get("sha256"), "parent": parent}
        rows.append(row)
        body = read(row)
        if not body:
            return
        name = row["file"]
        if role == "gain_review":
            visit("gain_acceptance", body.get("acceptance"), name)
            visit("gain_captions", body.get("captions"), name)
        elif role == "gain_acceptance":
            visit("listening_evidence", body.get("evidence"), name)
        elif role == "generation_manifest":
            segments = body.get("segments")
            if not isinstance(segments, list) or len(segments) < 2:
                raise ValueError("Invalid narration generation_manifest segments")
            visit("reason_evidence", obj(body.get("reason")).get("evidence"), name)
            for segment in segments:
                for key in ("generation_record", "input", "output"):
                    visit(key, obj(segment).get(key), name)
        elif role == "generation_record":
            # Synthesis input/output may be digest-only or provider-relative.
            if _voice_ref_declared(body.get("cloud_evidence")):
                visit("cloud_evidence", body["cloud_evidence"], name)
        elif role in ("postprocess_record", "upstream_record"):
            if role == "postprocess_record" and _voice_ref_declared(body.get("upstream_record")):
                visit("upstream_record", body["upstream_record"], name)
            for key in ("source", "output"):
                if body.get(key):
                    visit(key, body[key], name)

    # These are packet roots even when a mastering record also names the final
    # track. Omitting that optional parent must not hide an included master.
    ready = narration.get("status") == "ready"
    if ready or narration.get("asset_id"):
        visit("output", ready_voice_asset(data))
    if ready or narration.get("script_file"):
        visit("script", {"file": narration.get("script_file"), "sha256": narration.get("script_sha256")})
    if source == "reuse":
        subtitles = reuse_subtitles(data)
        if subtitles is not None:
            visit("reuse_captions", subtitles)
    if source in ("generation_record", "generation_manifest"):
        visit(source, narration.get(source))
        if _voice_ref_declared(narration.get("postprocess_record")):
            visit("postprocess_record", narration["postprocess_record"])
    if _voice_ref_declared(narration.get("gain_review")):
        visit("gain_review", narration["gain_review"])
    if source == "generation_manifest":
        boundaries = obj(narration.get("source_listen_review")).get("boundaries", [])
        if not isinstance(boundaries, list):
            raise ValueError("Invalid narration boundary list")
        for boundary in boundaries:
            visit("listening_evidence", obj(boundary).get("evidence"))
    return rows


def verified_voice_sources(data, source, root):
    """Final receipt inventory. Recheck every reachable edge before issuing it."""
    def read(row):
        name = row["file"]
        if not voice_source_path(name):
            raise ValueError(f"Invalid {row['role']} source path")
        path = (root / name).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"Missing or unsafe {row['role']} source")
        return read_voice_source(path, row)

    return voice_sources(data, source, read)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def substantive(value):
    return text(value) and value.strip().lower() not in (
        "n/a", "na", "none", "not_applicable", "not applicable", "pending", "todo", "tbd", "不适用", "无")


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


# Only an explicitly English, Han-free script is eligible for the English route.
# Include Bopomofo, compatibility ideographs and supplementary CJK extensions.
_CHINESE_SCRIPT = re.compile(
    r"[\u3007\u3100-\u312f\u31a0-\u31bf\u3400-\u4dbf\u4e00-\u9fff"
    r"\uf900-\ufaff\U00020000-\U0002fa1f\U00030000-\U00033fff]"
)


def _approval_reference(value, *, series_default=False):
    """Check for a concrete pointer; the operator must verify the approval it points to."""
    if not isinstance(value, str):
        return False
    ref = unicodedata.normalize("NFKC", value).strip().casefold()
    if not concrete(ref) or not substantive(ref) or not ref.isprintable():
        return False
    words = re.sub(r"[\W_]+", " ", ref).strip()
    if not concrete(words) or not substantive(words) or words in {
        "n a", "auto", "fallback", "default", "null", "true", "false", "yes", "no",
        "approved", "approval", "confirmed", "placeholder", "explicit", "已授权", "同意", "已批准",
    }:
        return False
    if re.search(r"\b(?:pending|denied|rejected|blocked|unauthori[sz]ed|not reviewed|"
                 r"(?:not|no|without) (?:yet |creator |user )?(?:approval|approved|permission|"
                 r"consent|confirmed|authori[sz]ed|authori[sz]ation))\b"
                 r"|(?:未|待|无|没有|禁止)(?:获(?:得)?|经)?(?:批准|确认|授权|同意)", words):
        return False
    return "explicit tts invocation" not in words and (series_default or "series default" not in words)


def require_cloud_tts_approval(text, language, reference, *, allow_chinese_fallback, edge=False):
    """Check script and declared route before either adapter prepares a cloud request."""
    locale = (language or "").strip().lower().replace("_", "-")
    english = bool(re.fullmatch(r"english|en(?:-[a-z0-9]{1,8})*", locale))
    if english and not _CHINESE_SCRIPT.search(text):
        if not _approval_reference(reference, series_default=edge):
            raise ValueError("A concrete --confirmation-reference is required for English cloud TTS.")
        return "English", None

    if allow_chinese_fallback is not True:
        raise ValueError(
            "Refusing silent Chinese fallback: use the configured local Mandarin clone. "
            "Only with explicit approval for this episode pass --allow-chinese-fallback "
            "and --confirmation-reference."
        )
    if not _approval_reference(reference):
        raise ValueError(
            "Explicit creator authorization reference required via --confirmation-reference "
            "(generic series default references cannot bypass the Mandarin clone lock)."
        )
    if locale and not re.fullmatch(r"chinese|mandarin|(?:zh|cmn|zho|yue)(?:-[a-z0-9]{1,8})*", locale):
        raise ValueError("Use the Chinese language setting for Chinese or mixed narration, not an English label.")
    if issue := narration_wording_issue(text):
        raise ValueError(issue)
    return "Chinese", {
        "authorized_chinese_fallback": True,
        "reason": "explicit_user_authorized_chinese_fallback",
        "user_authorization_reference": reference.strip(),
    }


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
        reason_ok = concrete(reason) and substantive(reason) and str(reason).strip().lower() not in placeholders
        if flag and reason_ok and _approval_reference(auth_ref):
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
        and voice.get("speaker") == "user_clone",
        label + " IndexTTS-2.5 voice speaker (user_clone) and matching language required",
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


def _check_legacy_mandarin(generated, execution, need, label, segmented):
    """Legacy continuous runs need not claim per-segment runtime evidence."""
    need(execution.get("status") == "confirmed" and execution.get("mode") in ("local_project", "service")
         and substantive(execution.get("location")) and substantive(execution.get("confirmation_reference")),
         label + " confirmed Qwen execution location/reference required")
    need((not segmented or generated.get("schema_version") == 1) and generated.get("status") == "generated"
         and generated.get("provider") in ("IndexTTS", "Microsoft Edge", "Qwen")
         and text(generated.get("backend")) and text(generated.get("model_id")),
         label + " actual synthesis backend/model required")
    revision, model_hash = generated.get("resolved_model_revision"), generated.get("model_manifest_sha256")
    if revision or model_hash:
        need(bool(re.fullmatch(r"[0-9a-f]{40}", str(revision)))
             and bool(re.fullmatch(r"[0-9a-f]{64}", str(model_hash))),
             label + " resolved model revision/manifest required when claimed")
    else:
        need(text(generated.get("model_version_reference")),
             label + " actual model version reference or unavailable-version evidence required")
    voice = obj(generated.get("voice"))
    if generated.get("provider") == "Microsoft Edge":
        need(voice.get("speaker") == "zh-CN-YunxiNeural" and voice.get("language") == "Chinese"
             and voice.get("rate", "+4%") == "+4%", label + " current voice configuration changed")
    else:
        need(voice.get("speaker") == "Serena" and voice.get("language") == "Chinese"
             and (not segmented or text(voice.get("instruct"))), label + " current voice configuration changed")
    if segmented:
        effective = generated.get("effective_generation_params")
        runtime = generated.get("load_parameters" if execution.get("mode") == "local_project" else "runtime_parameters")
        need(isinstance(effective, dict) and bool(effective), label + " actual effective generation parameters required")
        need(isinstance(runtime, dict) and bool(runtime), label + " actual runtime parameters required")


def _check_generation(narration, generated, need, evidence, label, *, cloud, language, segmented):
    """Apply the same authorization, route and execution contract to every take."""
    execution = obj(narration.get("execution"))
    need(not evidence_scope.blocked(generated) and not evidence_scope.blocked(execution)
         and not evidence_scope.veto(narration) and not evidence_scope.blocked(narration.get("voice_override"))
         and ("schema_version" not in generated or type(generated["schema_version"]) is int),
         label + " ineligible generation or execution evidence")
    if not cloud:
        language = "Chinese"
    clone = language == "Chinese" and _is_creator_clone_record(generated)
    if clone:
        if _is_indextts2_record(generated):
            provider, validator = "IndexTTS-2.5", check_indextts2_voice_generation
        else:
            provider, validator = "Qwen3-TTS-Base", check_qwen3_clone_voice_generation
        need(local_indextts2_execution(execution),
             label + f" confirmed local {provider} execution location/reference required")
        validator(generated, need, label, language)
    else:
        if language == "Chinese":
            need(_has_explicit_mandarin_voice_override(narration, generated),
                 label + " Mandarin episodes require the creator's local IndexTTS-2.5 cloned voice "
                 "(local_indextts2 / user_clone); non-clone Chinese voice requires explicit narration.voice_override authorization")
        if cloud:
            need(cloud_voice_execution(execution), label + " confirmed cloud service location/reference required")
            check_cloud_voice_generation(generated, need, evidence, label, language)
        else:
            _check_legacy_mandarin(generated, execution, need, label, segmented)
    # Cloud synthesis requires evidence above. Other routes need not have a
    # cloud job, but any declared job must match the same bytes at every gate.
    if (clone or not cloud) and _voice_ref_declared(generated.get("cloud_evidence")):
        evidence(generated["cloud_evidence"], label + " cloud generation evidence")
    actual = obj(generated.get("execution"))
    need(all(text(execution.get(k)) and actual.get(k) == execution.get(k)
             for k in ("status", "mode", "location", "confirmation_reference")),
         label + " generation execution differs from confirmed location")


def check_single_generation(checks, narration, generated, *, cloud, language):
    def need(ok, message):
        if not ok:
            checks.errors.append(message)

    need(not evidence_scope.blocked(narration.get("generation_record")), "narration: ineligible generation reference")
    _check_generation(narration, generated, need, checks.voice_evidence, "narration:",
                      cloud=cloud, language=language, segmented=False)
    script = narration.get("script_sha256")
    need(text(script) and obj(generated.get("input")).get("sha256") == script,
         "narration: generation input differs from current script")


def check_voice_segments(narration, root, *, cloud=False, cloud_language="Chinese"):
    """Bind ordered whole segments and listening evidence; never infer voice quality."""
    root = Path(root).resolve()
    errors = []

    def need(ok, message):
        if not ok:
            errors.append("narration segments: " + message)
        return bool(ok)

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
        if not need(voice_source_path(name), label + " path missing/unsafe"):
            return None
        try:
            path = (root / name).resolve()
            if not need(path.is_relative_to(root) and path.is_file(),
                        label + " path missing/unsafe"):
                return None
            with path.open("rb") as handle:
                digest = hashlib.file_digest(handle, "sha256").hexdigest()
            if not need(ref.get("sha256") == digest, label + " hash stale/missing"):
                return None
            return path
        except (OSError, ValueError, RuntimeError):
            need(False, label + " path unreadable/unsafe")
            return None

    def read_record(ref, label):
        path = evidence(ref, label)
        if path:
            try:
                result = voice_record(path.read_bytes(), ref)
                if need(isinstance(result, dict), label + " must be an object"):
                    return result
            except (OSError, ValueError) as exc:
                need(False, label + " unreadable JSON or ineligible record: " + str(exc))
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

    try:
        active_voice(narration, "generation_manifest")
    except ValueError as exc:
        need(False, str(exc))
        return errors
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
        _check_generation(narration, generated, need, evidence, label,
                          cloud=cloud, language=cloud_language, segmented=True)
        runtime = generated.get("load_parameters" if execution.get("mode") == "local_project" else "runtime_parameters")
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
         and not post.get("upstream_record"),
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
    listen_methods = (
        "continuous_playback", "normal_speed_continuous_listening",
        "frame_and_audio_inspection", "separated_av_inspection", "segmented_av_inspection",
        "local_audio_inspection", "separated_audio_inspection",
        "local_audio_review", "digital_audio_inspection",
    )
    method = review.get("method")
    speed = review.get("playback_speed")
    if method == "continuous_playback":
        speed_ok = speed == 1 and not isinstance(speed, bool)
    else:
        speed_ok = speed is None or (number(speed) and speed > 0)
    need(review.get("status") == "pass" and review.get("scope") == "assembled_voice_track"
         and review.get("heard") is True and method in listen_methods and speed_ok,
         "ready segmented narration requires actual boundary audio inspection")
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
