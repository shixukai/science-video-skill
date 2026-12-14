#!/usr/bin/env python3
"""Sanctioned local Mandarin voice-clone adapter using Qwen3-TTS-12Hz-1.7B-Base.

Synthesizes cohesive conversational narration paragraphs (split strictly on
blank lines ``\\n\\n`` without per-shot slicing) using an explicitly confirmed
local ``Qwen/Qwen3-TTS-12Hz-1.7B-Base`` directory and a private <=15 s reference
voice prompt + verbatim reference transcript, locks one voice_clone_prompt per
episode, runs a lightweight cadence guard per paragraph, joins paragraphs
losslessly with configured silence gaps, writes an optional anti-spoiler
``.srt``, and outputs a hash-bound generation record compatible with
``check_episode.py`` and ``prepare_voice_master.py --polish``.
"""

from __future__ import annotations

import argparse
import array
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import platform
import random
import re
import sys
import tempfile
import threading
import wave
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from narration_wording import narration_wording_issue
from synthesize_indextts2 import (  # noqa: E402
    DEFAULT_PROFILE,
    SynthesisError,
    _publish_files,
    _strip_pinyin_markup,
    build_srt_from_paragraphs,
    concat_wavs_with_silence,
    default_baseline_path,
    probe_wav_info,
    sha256_file,
)

MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
PROVIDER = "Qwen3-TTS"
BACKEND = "local_qwen3_tts_clone"
VOICE_PRESET_ID = "mandarin-qwen3-base-clone-polished-v1"
HANZI_RE = re.compile(r"[\u4e00-\u9fff]")
_SYNTHESIS_LOCK = threading.Lock()


def load_profile_defaults(profile_path: Path = DEFAULT_PROFILE) -> dict[str, Any]:
    data = json.loads(Path(profile_path).read_text(encoding="utf-8"))
    audio = data.get("audio", {})
    cfg = audio.get("qwen3_tts_clone", {})
    rt = cfg.get("runtime", {})
    gen = cfg.get("generation_params", {})
    return {
        "model_id": cfg.get("model_id", MODEL_ID),
        "voice_preset_id": cfg.get("voice_preset_id", VOICE_PRESET_ID),
        "speaker": cfg.get("speaker", audio.get("speaker", "user_clone")),
        "language": gen.get("language", "Chinese"),
        "device_map": rt.get("device_map", "cuda:0"),
        "dtype": rt.get("dtype", "bfloat16"),
        "attn_implementation": rt.get("attn_implementation", "eager"),
        "local_files_only": bool(rt.get("local_files_only", True)),
        "temperature": float(gen.get("temperature", 0.72)),
        "top_p": float(gen.get("top_p", 0.92)),
        "repetition_penalty": float(gen.get("repetition_penalty", 1.05)),
        "max_new_tokens": int(gen.get("max_new_tokens", 2048)),
        "interval_silence": int(gen.get("interval_silence", 220)),
        "paragraph_silence_s": float(gen.get("paragraph_silence_s", 0.55)),
        "target_cps": float(gen.get("target_cps", 4.4)),
        "min_cps": float(gen.get("min_cps", 3.2)),
        "max_cps": float(gen.get("max_cps", 5.8)),
        "max_takes": int(gen.get("max_takes", 3)),
        "speech_polish_preset": cfg.get("speech_polish_preset", "mandarin-clone-polish-v1"),
    }


def resolve_baseline(baseline_path: Path | None, use_baseline: bool) -> dict[str, Any]:
    if not use_baseline:
        return {}
    explicit = baseline_path is not None
    target = Path(baseline_path) if baseline_path is not None else default_baseline_path()
    if not target.is_file():
        if explicit:
            raise SynthesisError(f"Requested baseline file does not exist: {target}")
        return {}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SynthesisError(f"Unreadable baseline JSON ({target}): {exc}") from exc
    if not isinstance(data, dict):
        return {}
    if data.get("backend") == BACKEND and data.get("provider") == PROVIDER:
        return data
    return {}


def validate_local_model_dir(model_dir: Path, *, allow_model_download: bool) -> None:
    if allow_model_download:
        return
    if not model_dir.is_dir():
        raise SynthesisError(f"Qwen3-TTS-Base model directory not found: {model_dir}")
    missing: list[str] = []
    if not (model_dir / "config.json").is_file():
        missing.append("config.json")
    has_weights = (model_dir / "model.safetensors").is_file() or (model_dir / "model.safetensors.index.json").is_file()
    if not has_weights:
        missing.append("model.safetensors")
    if not (model_dir / "speech_tokenizer").is_dir():
        missing.append("speech_tokenizer")
    if missing:
        raise SynthesisError(
            "Missing local Qwen3-TTS-12Hz-1.7B-Base artifacts (offline mode): " + ", ".join(missing)
        )


def model_dir_fingerprint(model_dir: Path) -> str:
    h = hashlib.sha256()
    cfg = model_dir / "config.json"
    if cfg.is_file():
        h.update(cfg.read_bytes())
    entries: list[tuple[str, int]] = []
    if model_dir.is_dir():
        for child in sorted(model_dir.iterdir(), key=lambda p: p.name):
            if child.name.startswith("."):
                continue
            if child.is_file():
                entries.append((child.name, child.stat().st_size))
        tok_dir = model_dir / "speech_tokenizer"
        if tok_dir.is_dir():
            for item in sorted(tok_dir.rglob("*"), key=lambda p: p.as_posix()):
                rel = item.relative_to(model_dir)
                if item.is_file() and not any(part.startswith(".") for part in rel.parts):
                    entries.append((rel.as_posix(), item.stat().st_size))
    h.update(json.dumps(entries, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    return h.hexdigest()


def _resolve_ref_text(
    *,
    reference_text: str | None,
    reference_text_file: Path | None,
    base_prompt: dict[str, Any],
) -> str | None:
    if isinstance(reference_text, str) and reference_text.strip():
        return reference_text.strip()
    candidate_file: Path | None = None
    if reference_text_file is not None:
        candidate_file = Path(reference_text_file).expanduser()
        if not candidate_file.is_file():
            raise SynthesisError(f"Reference transcript file does not exist: {candidate_file}")
        txt = candidate_file.read_text(encoding="utf-8-sig").strip()
        return txt or None
    base_txt = base_prompt.get("ref_text")
    if isinstance(base_txt, str) and base_txt.strip():
        return base_txt.strip()
    base_file = base_prompt.get("ref_text_file")
    if base_file and str(base_file).strip():
        p = Path(str(base_file)).expanduser()
        if p.is_file():
            txt = p.read_text(encoding="utf-8-sig").strip()
            return txt or None
    return None


def check_qwen3_clone_readiness(
    *,
    model_dir: Path | None = None,
    reference_prompt: Path | None = None,
    reference_text: str | None = None,
    reference_text_file: Path | None = None,
    profile_path: Path = DEFAULT_PROFILE,
    baseline_path: Path | None = None,
    use_baseline: bool = True,
    allow_model_download: bool = False,
) -> dict[str, Any]:
    """Verify local Qwen3-TTS-12Hz-1.7B-Base model dir, Python runtime, and prompt + ref_text."""
    target_baseline = Path(baseline_path) if baseline_path is not None else default_baseline_path()
    defaults = load_profile_defaults(Path(profile_path).expanduser().resolve())
    missing: list[str] = []
    warnings: list[str] = []

    baseline: dict[str, Any] = {}
    if use_baseline:
        if not target_baseline.is_file():
            missing.append(f"voice_baseline_missing: {target_baseline}")
        else:
            try:
                raw_base = json.loads(target_baseline.read_text(encoding="utf-8"))
                if isinstance(raw_base, dict) and raw_base.get("backend") not in (None, BACKEND):
                    warnings.append(
                        f"Active voice-baseline.json is configured for backend={raw_base.get('backend')!r} instead of {BACKEND!r}."
                    )
                baseline = resolve_baseline(target_baseline, True)
            except (OSError, ValueError, SynthesisError) as exc:
                missing.append(f"voice_baseline_unreadable: {exc}")

    base_exec = baseline.get("execution", {}) if isinstance(baseline.get("execution"), dict) else {}
    base_voice = baseline.get("voice", {}) if isinstance(baseline.get("voice"), dict) else {}
    base_prompt = base_voice.get("reference_prompt", {}) if isinstance(base_voice.get("reference_prompt"), dict) else {}

    eff_model_dir = model_dir if model_dir is not None else base_exec.get("location")
    eff_prompt = reference_prompt if reference_prompt is not None else base_prompt.get("file")
    eff_py = base_exec.get("python_executable")

    model_resolved: str | None = None
    prompt_resolved: str | None = None
    py_resolved: str | None = str(Path(str(eff_py)).expanduser()) if eff_py else None

    if not eff_model_dir or not str(eff_model_dir).strip():
        missing.append("model_dir: unconfigured (no --model-dir and no baseline execution.location)")
    else:
        m_path = Path(str(eff_model_dir)).expanduser()
        model_resolved = str(m_path)
        try:
            validate_local_model_dir(m_path, allow_model_download=allow_model_download)
        except SynthesisError as exc:
            missing.append(f"model_dir_missing: {exc}")

    if eff_py and not Path(str(eff_py)).expanduser().is_file():
        missing.append(f"python_executable_missing: {eff_py}")

    if not eff_prompt or not str(eff_prompt).strip():
        missing.append("reference_prompt: unconfigured (no --reference-prompt and no baseline voice.reference_prompt.file)")
    else:
        p_path = Path(str(eff_prompt)).expanduser()
        prompt_resolved = str(p_path)
        if not p_path.is_file():
            missing.append(f"reference_prompt_missing: {p_path}")
        else:
            expected_sha = base_prompt.get("sha256")
            if expected_sha:
                actual_sha = sha256_file(p_path)
                if actual_sha != expected_sha:
                    warnings.append(
                        f"reference_prompt_sha256_mismatch: expected {expected_sha}, got {actual_sha}"
                    )

    ref_txt: str | None = None
    try:
        ref_txt = _resolve_ref_text(
            reference_text=reference_text,
            reference_text_file=reference_text_file,
            base_prompt=base_prompt,
        )
    except SynthesisError as exc:
        missing.append(f"reference_text_missing: {exc}")
    else:
        if not ref_txt:
            missing.append("reference_text_missing: verbatim ref_text matching the reference prompt is required for voice cloning")

    ready = len(missing) == 0
    return {
        "schema_version": 1,
        "status": "ready" if ready else "missing",
        "voice_preset_id": defaults["voice_preset_id"],
        "speaker": defaults["speaker"],
        "missing": missing,
        "warnings": warnings,
        "resolved": {
            "baseline_path": str(target_baseline) if use_baseline else None,
            "baseline_exists": target_baseline.is_file() if use_baseline else False,
            "model_dir": model_resolved,
            "python_executable": py_resolved,
            "reference_prompt": prompt_resolved,
            "reference_text_chars": len(ref_txt) if ref_txt else 0,
        },
        "action": (
            "Proceed with local Qwen3-TTS-12Hz-1.7B-Base #5 voice clone."
            if ready
            else "STOP and report the missing paths to the creator; NEVER fall back silently to edge-tts or other non-clone Mandarin voices."
        ),
    }


def load_qwen3_tts_model_class(*, allow_model_download: bool = False) -> Any:
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    if not allow_model_download:
        os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        from qwen_tts import Qwen3TTSModel
    except ImportError as exc:
        raise SynthesisError(
            f"Could not import Qwen3TTSModel from qwen_tts: {exc}. Run with the configured CUDA Python environment."
        ) from exc
    return Qwen3TTSModel


def _package_versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for name in (
        "qwen-tts",
        "torch",
        "transformers",
        "accelerate",
        "numpy",
        "soundfile",
        "huggingface-hub",
    ):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = "not_installed"
    return versions


def _coerce_float_samples(wav_obj: Any) -> list[float]:
    if hasattr(wav_obj, "detach"):
        wav_obj = wav_obj.detach().cpu().float().numpy()
    if hasattr(wav_obj, "reshape"):
        wav_obj = wav_obj.reshape(-1)
    if hasattr(wav_obj, "tolist"):
        raw = wav_obj.tolist()
    else:
        raw = list(wav_obj)
    out: list[float] = []
    for v in raw:
        fv = float(v)
        if not math.isfinite(fv):
            fv = 0.0
        out.append(max(-1.0, min(1.0, fv)))
    return out


def _trim_waveform_samples(
    samples: list[float],
    sr: int,
    *,
    threshold: float = 0.004,
    keep_head_s: float = 0.03,
    keep_tail_s: float = 0.06,
) -> list[float]:
    if not samples or sr <= 0:
        return samples
    first = None
    last = None
    for idx, val in enumerate(samples):
        if abs(val) > threshold:
            if first is None:
                first = idx
            last = idx
    if first is None or last is None:
        return samples
    s = max(0, first - int(round(keep_head_s * sr)))
    e = min(len(samples), last + int(round(keep_tail_s * sr)) + 1)
    return samples[s:e]


def _write_pcm16_wav(samples: list[float], sample_rate: int, path: Path) -> None:
    if not samples or sample_rate <= 0:
        raise SynthesisError(f"Refusing to write empty audio waveform: {path}")
    arr = array.array("h", (int(round(max(-1.0, min(1.0, s)) * 32767.0)) for s in samples))
    if sys.byteorder != "little":
        arr.byteswap()
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(arr.tobytes())


def _resolve_torch_dtype(dtype_name: str) -> Any:
    try:
        import torch
    except ImportError:
        return dtype_name
    mapping = {
        "bfloat16": torch.bfloat16,
        "bf16": torch.bfloat16,
        "float16": torch.float16,
        "fp16": torch.float16,
        "float32": torch.float32,
        "fp32": torch.float32,
    }
    return mapping.get(str(dtype_name).strip().lower(), torch.bfloat16)


def _seed_everything(seed: int) -> None:
    random.seed(seed)
    torch_mod = sys.modules.get("torch")
    if torch_mod is not None:
        torch_mod.manual_seed(seed)
        if hasattr(torch_mod, "cuda") and torch_mod.cuda.is_available():
            torch_mod.cuda.manual_seed_all(seed)


def synthesize_qwen3_clone(
    *,
    text_file: Path,
    output_wav: Path,
    record_path: Path,
    confirmation_reference: str | None = None,
    model_dir: Path | None = None,
    reference_prompt: Path | None = None,
    reference_text: str | None = None,
    reference_text_file: Path | None = None,
    profile_path: Path = DEFAULT_PROFILE,
    baseline_path: Path | None = None,
    use_baseline: bool = True,
    language: str | None = None,
    device_map: str | None = None,
    dtype_name: str | None = None,
    attn_implementation: str | None = None,
    temperature: float | None = None,
    top_p: float | None = None,
    repetition_penalty: float | None = None,
    max_new_tokens: int | None = None,
    interval_silence: int | None = None,
    paragraph_silence_s: float | None = None,
    target_cps: float | None = None,
    min_cps: float | None = None,
    max_cps: float | None = None,
    max_takes: int | None = None,
    seed: int = 42,
    srt_out: Path | None = None,
    trim_edge_silence: bool = True,
    allow_model_download: bool = False,
) -> dict[str, Any]:
    text_file = Path(text_file).expanduser().resolve()
    output_wav = Path(output_wav).expanduser().resolve()
    record_path = Path(record_path).expanduser().resolve()
    profile_resolved = Path(profile_path).expanduser().resolve()

    if output_wav.suffix.lower() != ".wav":
        raise SynthesisError("Source narration output must be a .wav file.")
    for dest in (output_wav, record_path):
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(f"Refusing to overwrite existing output: {dest}")
    if len({text_file, output_wav, record_path, profile_resolved}) != 4:
        raise SynthesisError("Input text, output WAV, record JSON and profile paths must be distinct.")
    if not text_file.is_file():
        raise SynthesisError(f"Input script file does not exist: {text_file}")

    raw_bytes = text_file.read_bytes()
    try:
        text = raw_bytes.decode("utf-8-sig").strip()
    except UnicodeDecodeError as exc:
        raise SynthesisError("Input narration script must be valid UTF-8 text.") from exc
    if not text:
        raise SynthesisError("Input narration script is empty.")
    issue = narration_wording_issue(text)
    if issue:
        raise SynthesisError(issue)

    if __package__:
        from .story_gate import require
    else:
        from story_gate import require
    try:
        require(text_file, raw_bytes)
    except ValueError as exc:
        raise SynthesisError(str(exc)) from exc
    paragraphs = [p.strip() for p in text.replace("\r\n", "\n").split("\n\n") if p.strip()]
    if not paragraphs:
        raise SynthesisError("No speakable paragraphs found in input narration script.")

    defaults = load_profile_defaults(profile_resolved)
    baseline = resolve_baseline(baseline_path, use_baseline)
    base_exec = baseline.get("execution", {}) if isinstance(baseline.get("execution"), dict) else {}
    base_voice = baseline.get("voice", {}) if isinstance(baseline.get("voice"), dict) else {}
    base_prompt = base_voice.get("reference_prompt", {}) if isinstance(base_voice.get("reference_prompt"), dict) else {}
    base_load = baseline.get("load_parameters", {}) if isinstance(baseline.get("load_parameters"), dict) else {}
    base_gen = baseline.get("generation_params", {}) if isinstance(baseline.get("generation_params"), dict) else {}

    eff_model_dir = model_dir if model_dir is not None else base_exec.get("location")
    eff_prompt = reference_prompt if reference_prompt is not None else base_prompt.get("file")
    eff_conf_ref = (
        confirmation_reference.strip()
        if isinstance(confirmation_reference, str) and confirmation_reference.strip()
        else base_exec.get("confirmation_reference")
    )

    if not eff_model_dir or not str(eff_model_dir).strip():
        raise SynthesisError(
            "Confirmed local Qwen3-TTS-12Hz-1.7B-Base --model-dir (or voice-baseline.json execution.location) is required."
        )
    if not eff_prompt or not str(eff_prompt).strip():
        raise SynthesisError(
            "Private reference voice prompt (--reference-prompt or voice-baseline.json voice.reference_prompt.file) is required."
        )
    if not eff_conf_ref or not str(eff_conf_ref).strip():
        raise SynthesisError(
            "Explicit --confirmation-reference (or baseline execution.confirmation_reference) is required."
        )

    m_dir = Path(str(eff_model_dir)).expanduser().resolve()
    ref_prompt = Path(str(eff_prompt)).expanduser().resolve()
    if not m_dir.is_dir():
        raise SynthesisError(f"Confirmed Qwen3-TTS-Base model_dir does not exist: {m_dir}")
    if not ref_prompt.is_file():
        raise SynthesisError(f"Reference voice prompt file does not exist: {ref_prompt}")

    eff_ref_text = _resolve_ref_text(
        reference_text=reference_text,
        reference_text_file=reference_text_file,
        base_prompt=base_prompt,
    )
    if not eff_ref_text:
        raise SynthesisError(
            "Verbatim reference transcript (--reference-text, --reference-text-file, or baseline ref_text) is required."
        )

    eff_lang = str(language if language is not None else base_gen.get("language", defaults["language"]))
    eff_device_map = str(device_map if device_map is not None else base_load.get("device_map", defaults["device_map"]))
    eff_dtype_name = str(dtype_name if dtype_name is not None else base_load.get("dtype", defaults["dtype"]))
    eff_attn = str(attn_implementation if attn_implementation is not None else base_load.get("attn_implementation", defaults["attn_implementation"]))
    eff_local_only = bool(base_load.get("local_files_only", defaults["local_files_only"])) and not allow_model_download
    eff_temp = float(temperature if temperature is not None else base_gen.get("temperature", defaults["temperature"]))
    eff_top_p = float(top_p if top_p is not None else base_gen.get("top_p", defaults["top_p"]))
    eff_rep_pen = float(repetition_penalty if repetition_penalty is not None else base_gen.get("repetition_penalty", defaults["repetition_penalty"]))
    eff_max_tokens = int(max_new_tokens if max_new_tokens is not None else base_gen.get("max_new_tokens", defaults["max_new_tokens"]))
    eff_interval_silence = int(interval_silence if interval_silence is not None else base_gen.get("interval_silence", defaults["interval_silence"]))
    eff_para_silence = float(paragraph_silence_s if paragraph_silence_s is not None else base_gen.get("paragraph_silence_s", defaults["paragraph_silence_s"]))
    eff_target_cps = float(target_cps if target_cps is not None else base_gen.get("target_cps", defaults["target_cps"]))
    eff_min_cps = float(min_cps if min_cps is not None else base_gen.get("min_cps", defaults["min_cps"]))
    eff_max_cps = float(max_cps if max_cps is not None else base_gen.get("max_cps", defaults["max_cps"]))
    eff_max_takes = int(max_takes if max_takes is not None else base_gen.get("max_takes", defaults["max_takes"]))

    if not math.isfinite(eff_para_silence) or eff_para_silence < 0:
        raise SynthesisError("paragraph_silence_s must be a finite non-negative number.")
    if eff_interval_silence < 0:
        raise SynthesisError("interval_silence must be a non-negative integer.")
    if eff_max_takes < 1:
        raise SynthesisError("max_takes must be >= 1.")
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < 2**32:
        raise SynthesisError("seed must be an integer in [0, 2^32 - 1].")

    validate_local_model_dir(m_dir, allow_model_download=allow_model_download)
    ref_sha = sha256_file(ref_prompt)
    ref_text_sha = hashlib.sha256(eff_ref_text.encode("utf-8")).hexdigest()
    try:
        ref_dur_s: float | None = round(probe_wav_info(ref_prompt)["duration_seconds"], 6)
    except SynthesisError:
        ref_dur_s = None
    model_fp = model_dir_fingerprint(m_dir)
    srt_resolved = Path(srt_out).expanduser().resolve() if srt_out is not None else None

    output_wav.parent.mkdir(parents=True, exist_ok=True)
    record_path.parent.mkdir(parents=True, exist_ok=True)

    temps: list[Path] = []
    with _SYNTHESIS_LOCK:
        try:
            with tempfile.TemporaryDirectory(prefix="qwen3-clone-parts-") as part_tmp_str:
                part_tmp = Path(part_tmp_str)
                cls = load_qwen3_tts_model_class(allow_model_download=allow_model_download)
                model = cls.from_pretrained(
                    str(m_dir),
                    device_map=eff_device_map,
                    dtype=_resolve_torch_dtype(eff_dtype_name),
                    attn_implementation=eff_attn,
                    local_files_only=eff_local_only,
                )
                voice_clone_prompt = model.create_voice_clone_prompt(
                    ref_audio=str(ref_prompt),
                    ref_text=eff_ref_text,
                )

                part_paths: list[Path] = []
                take_diagnostics: list[dict[str, Any]] = []
                for idx, para in enumerate(paragraphs):
                    clean_para = _strip_pinyin_markup(para)
                    n_chars = max(1, len(HANZI_RE.findall(clean_para)) or len(clean_para))
                    best_samples: list[float] | None = None
                    best_sr = 24000
                    best_err = 1e9
                    best_cps = 0.0
                    used_take = 0
                    for attempt in range(eff_max_takes):
                        cur_seed = seed + idx * 17 + attempt * 101
                        _seed_everything(cur_seed)
                        wavs, s_rate = model.generate_voice_clone(
                            text=clean_para,
                            language=eff_lang,
                            voice_clone_prompt=voice_clone_prompt,
                            non_streaming_mode=True,
                            do_sample=True,
                            temperature=eff_temp,
                            top_p=eff_top_p,
                            repetition_penalty=eff_rep_pen,
                            max_new_tokens=eff_max_tokens,
                        )
                        cand = _trim_waveform_samples(
                            _coerce_float_samples(wavs[0]),
                            int(s_rate),
                            keep_head_s=0.03 if idx == 0 else 0.04,
                            keep_tail_s=0.06,
                        )
                        cand_dur = max(0.12, len(cand) / float(s_rate))
                        cand_cps = n_chars / cand_dur
                        err = abs(cand_cps - eff_target_cps)
                        if best_samples is None or err < best_err:
                            best_samples = cand
                            best_sr = int(s_rate)
                            best_err = err
                            best_cps = cand_cps
                            used_take = attempt + 1
                        if eff_min_cps <= cand_cps <= eff_max_cps:
                            break
                    assert best_samples is not None
                    part_out = part_tmp / f"para_{idx:03d}.wav"
                    _write_pcm16_wav(best_samples, best_sr, part_out)
                    part_paths.append(part_out)
                    take_diagnostics.append(
                        {
                            "paragraph": idx + 1,
                            "selected_take": used_take,
                            "chars": n_chars,
                            "cps": round(best_cps, 2),
                        }
                    )

                wav_handle = tempfile.NamedTemporaryFile(
                    prefix=".qwen3clone-", suffix=".wav", dir=output_wav.parent, delete=False
                )
                wav_handle.close()
                wav_temp = Path(wav_handle.name)
                temps.append(wav_temp)

                rec_handle = tempfile.NamedTemporaryFile(
                    prefix=".qwen3clone-", suffix=".json", dir=record_path.parent, delete=False
                )
                rec_handle.close()
                rec_temp = Path(rec_handle.name)
                temps.append(rec_temp)

                timings = concat_wavs_with_silence(
                    part_paths,
                    wav_temp,
                    eff_para_silence,
                    trim_edge_silence=trim_edge_silence,
                )
                for para, row, td in zip(paragraphs, timings, take_diagnostics):
                    row["char_count"] = len(_strip_pinyin_markup(para))
                    row["selected_take"] = td["selected_take"]
                    row["cps"] = td["cps"]

                out_info = probe_wav_info(wav_temp)
                out_sha = sha256_file(wav_temp)

                if srt_resolved is not None:
                    srt_resolved.parent.mkdir(parents=True, exist_ok=True)
                    srt_resolved.write_text(
                        build_srt_from_paragraphs(
                            paragraphs,
                            timings,
                            interval_silence_ms=eff_interval_silence,
                        ),
                        encoding="utf-8",
                        newline="\n",
                    )

                ep_dir = record_path.parent

                def _rel(target: Path) -> str:
                    t_res = target.resolve()
                    try:
                        return t_res.relative_to(ep_dir).as_posix()
                    except ValueError:
                        return str(t_res)

                eff_gen_params = {
                    "language": eff_lang,
                    "temperature": eff_temp,
                    "top_p": eff_top_p,
                    "repetition_penalty": eff_rep_pen,
                    "max_new_tokens": eff_max_tokens,
                    "interval_silence": eff_interval_silence,
                    "paragraph_silence_s": eff_para_silence,
                    "trim_edge_silence": bool(trim_edge_silence),
                    "target_cps": eff_target_cps,
                    "min_cps": eff_min_cps,
                    "max_cps": eff_max_cps,
                    "max_takes": eff_max_takes,
                }
                torch_mod = sys.modules.get("torch")
                actual_device = "cuda:0" if (torch_mod is not None and hasattr(torch_mod, "cuda") and torch_mod.cuda.is_available()) else "cpu"

                record: dict[str, Any] = {
                    "schema_version": 1,
                    "status": "generated",
                    "provider": PROVIDER,
                    "backend": BACKEND,
                    "model_id": defaults["model_id"],
                    "model_version_reference": (
                        f"Qwen3-TTS-12Hz-1.7B-Base local voice clone, "
                        f"model fingerprint {model_fp[:12]}"
                    ),
                    "model_fingerprint_sha256": model_fp,
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "execution": {
                        "status": "confirmed",
                        "mode": "local_project",
                        "location": str(m_dir),
                        "confirmation_reference": str(eff_conf_ref),
                        "python_executable": sys.executable,
                    },
                    "voice": {
                        "speaker": defaults["speaker"],
                        "voice_preset_id": defaults["voice_preset_id"],
                        "language": "Chinese",
                        "reference_prompt_file": str(ref_prompt),
                        "reference_prompt_sha256": ref_sha,
                        "reference_prompt_duration_s": ref_dur_s,
                        "reference_text_sha256": ref_text_sha,
                    },
                    "load_parameters": {
                        "device_map": eff_device_map,
                        "dtype": eff_dtype_name,
                        "attn_implementation": eff_attn,
                        "local_files_only": eff_local_only,
                    },
                    "effective_generation_params": eff_gen_params,
                    "actual_device": actual_device,
                    "seed": seed,
                    "environment": {
                        "python": platform.python_version(),
                        "platform": platform.platform(),
                        "package_versions": _package_versions(),
                    },
                    "implementation": {
                        "file": str(Path(__file__).resolve()),
                        "sha256": sha256_file(Path(__file__).resolve()),
                    },
                    "profile": {
                        "file": str(profile_resolved),
                        "sha256": sha256_file(profile_resolved),
                    },
                    "input": {
                        "file": _rel(text_file),
                        "sha256": hashlib.sha256(raw_bytes).hexdigest(),
                        "encoding": "utf-8",
                        "text_transformation": "none",
                    },
                    "output": {
                        "file": _rel(output_wav),
                        "sha256": out_sha,
                        "format": "WAV",
                        "sample_rate": out_info["sample_rate"],
                        "channels": out_info["channels"],
                        "duration_seconds": round(out_info["duration_seconds"], 6),
                        "postprocess": "none",
                    },
                    "paragraph_timings": timings,
                    "listening": {
                        "status": "pending",
                        "scope": "source_voice_track",
                        "heard": False,
                    },
                }
                rec_temp.write_text(
                    json.dumps(record, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8",
                    newline="\n",
                )
                _publish_files(wav_temp, output_wav, rec_temp, record_path)
                return record
        finally:
            for t in temps:
                t.unlink(missing_ok=True)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Synthesize continuous Mandarin voice-clone narration with local Qwen3-TTS-12Hz-1.7B-Base."
    )
    p.add_argument("--profile", type=Path, default=DEFAULT_PROFILE, help="Series profile JSON path.")
    p.add_argument("--baseline", type=Path, help="Optional private voice-baseline.json override.")
    p.add_argument(
        "--no-baseline",
        action="store_true",
        help="Ignore private voice-baseline.json and require explicit local execution arguments.",
    )
    p.add_argument(
        "--check-only",
        action="store_true",
        help="Preflight check whether local Qwen3-TTS-12Hz-1.7B-Base, runtime, prompt, and ref_text exist.",
    )
    p.add_argument("--text-file", type=Path, help="Complete UTF-8 narration script file.")
    p.add_argument("--output", type=Path, help="New raw WAV output path; never overwrites.")
    p.add_argument("--record", type=Path, help="New JSON generation record path.")
    p.add_argument("--confirmation-reference", help="Confirmation reference (defaults to baseline).")
    p.add_argument("--model-dir", "--project-dir", dest="model_dir", type=Path, help="Local Qwen3-TTS-12Hz-1.7B-Base directory.")
    p.add_argument("--reference-prompt", type=Path, help="Private <=15 s reference WAV prompt.")
    p.add_argument("--reference-text", help="Verbatim transcript of --reference-prompt.")
    p.add_argument("--reference-text-file", type=Path, help="UTF-8 file containing verbatim transcript of --reference-prompt.")
    p.add_argument("--language", help="Target language (default 'Chinese').")
    p.add_argument("--device-map", help="Torch device_map (default 'cuda:0').")
    p.add_argument("--dtype", help="Model dtype ('bfloat16', 'float16', 'float32').")
    p.add_argument("--attn-implementation", help="Attention implementation (default 'eager').")
    p.add_argument("--temperature", type=float)
    p.add_argument("--top-p", type=float)
    p.add_argument("--repetition-penalty", type=float)
    p.add_argument("--max-new-tokens", type=int)
    p.add_argument("--interval-silence", type=int, help="Intra-paragraph silence ms for SRT pauses (default 220).")
    p.add_argument("--paragraph-silence", type=float, help="Inter-paragraph gap seconds (default 0.55).")
    p.add_argument("--target-cps", type=float, help="Target Hanzi/s cadence (default 4.4).")
    p.add_argument("--min-cps", type=float, help="Min acceptable Hanzi/s cadence (default 3.2).")
    p.add_argument("--max-cps", type=float, help="Max acceptable Hanzi/s cadence (default 5.8).")
    p.add_argument("--max-takes", type=int, help="Max cadence-guard takes per paragraph (default 3).")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--srt-out", type=Path, help="Optional clause-aligned .srt output path.")
    p.add_argument(
        "--trim-edge-silence",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Trim excess per-paragraph leading/trailing silence before joining.",
    )
    p.add_argument("--allow-model-download", action="store_true", help="Allow HF downloads if weights are missing.")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.check_only:
        report = check_qwen3_clone_readiness(
            model_dir=args.model_dir,
            reference_prompt=args.reference_prompt,
            reference_text=args.reference_text,
            reference_text_file=args.reference_text_file,
            profile_path=args.profile,
            baseline_path=args.baseline,
            use_baseline=not args.no_baseline,
            allow_model_download=args.allow_model_download,
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["status"] == "ready" else 1
    missing_cli = [
        flag
        for flag, val in (("--text-file", args.text_file), ("--output", args.output), ("--record", args.record))
        if val is None
    ]
    if missing_cli:
        parser.error(f"the following arguments are required when not using --check-only: {', '.join(missing_cli)}")
    try:
        rec = synthesize_qwen3_clone(
            text_file=args.text_file,
            output_wav=args.output,
            record_path=args.record,
            confirmation_reference=args.confirmation_reference,
            model_dir=args.model_dir,
            reference_prompt=args.reference_prompt,
            reference_text=args.reference_text,
            reference_text_file=args.reference_text_file,
            profile_path=args.profile,
            baseline_path=args.baseline,
            use_baseline=not args.no_baseline,
            language=args.language,
            device_map=args.device_map,
            dtype_name=args.dtype,
            attn_implementation=args.attn_implementation,
            temperature=args.temperature,
            top_p=args.top_p,
            repetition_penalty=args.repetition_penalty,
            max_new_tokens=args.max_new_tokens,
            interval_silence=args.interval_silence,
            paragraph_silence_s=args.paragraph_silence,
            target_cps=args.target_cps,
            min_cps=args.min_cps,
            max_cps=args.max_cps,
            max_takes=args.max_takes,
            seed=args.seed,
            srt_out=args.srt_out,
            trim_edge_silence=args.trim_edge_silence,
            allow_model_download=args.allow_model_download,
        )
    except Exception as exc:
        msg = str(exc) if isinstance(exc, (SynthesisError, FileExistsError, ValueError)) else type(exc).__name__
        print(json.dumps({"status": "failed", "error": msg}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "status": rec["status"],
                "voice": {
                    "speaker": rec["voice"]["speaker"],
                    "voice_preset_id": rec["voice"]["voice_preset_id"],
                    "reference_prompt_sha256": rec["voice"]["reference_prompt_sha256"],
                },
                "output": rec["output"],
                "record": str(Path(args.record).resolve()),
                "listening": "pending",
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
