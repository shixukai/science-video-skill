#!/usr/bin/env python3
"""Reusable local Blender image-sequence jobs. Outputs are always unreviewed.

The job contains scene inputs, not approvals. Use the existing episode gate when
assembling audiovisual samples or final media. No installation or device fallback.
"""
import argparse
from array import array
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import importlib.machinery
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time
import uuid
import zlib


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, value):
    path = Path(path)
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def resolve(root, path):
    if not isinstance(path, str) or not path.strip():
        raise ValueError("A nonempty file/directory path is required")
    return (Path(root) / path).resolve()


def parse_frames(value):
    """Blender frame numbers; preserve gaps for patches, reject duplicates."""
    if isinstance(value, str):
        frames = []
        for part in value.split(","):
            match = re.fullmatch(r"\s*(-?\d+)(?:\s*:\s*(-?\d+))?\s*", part)
            if not match:
                raise ValueError("Frames use comma-separated integers or inclusive start:end")
            first = int(match[1]); last = int(match[2]) if match[2] is not None else first
            if last < first:
                raise ValueError("Descending frame range")
            frames.extend(range(first, last + 1))
    else:
        frames = value
    if (not isinstance(frames, list) or not frames or
            any(type(frame) is not int for frame in frames) or len(set(frames)) != len(frames)):
        raise ValueError("Frames must be a nonempty unique integer list")
    return sorted(frames)


RENDER_KEYS = frozenset((
    "engine", "width", "height", "fps", "fps_base", "format", "color_mode", "threads",
    "device", "samples", "persistent_data", "denoise", "denoiser", "max_bounces",
    "noise_threshold", "backend", "device_name", "device_id", "color_management",
))
COLOR_MANAGEMENT_KEYS = ("display_device", "view_transform", "look", "exposure", "gamma")


def validate_render_settings(render):
    """Job settings are explicit; scene-specific settings stay in the scene/driver."""
    if not isinstance(render, dict):
        raise ValueError("render must be an object")
    unknown = set(render) - RENDER_KEYS
    if unknown:
        raise ValueError("Unsupported job render setting(s): " +
                         ", ".join("render." + str(key) for key in sorted(unknown, key=str)) +
                         ". Supported job render keys: " + ", ".join(sorted(RENDER_KEYS)) +
                         ". Color settings belong in render.color_management; other scene, "
                         "material and light settings belong in the driver or baked blend")
    if "color_management" not in render:
        return
    color = render["color_management"]
    if not isinstance(color, dict):
        raise ValueError("render.color_management must be an object")
    unknown = set(color) - set(COLOR_MANAGEMENT_KEYS)
    if unknown:
        raise ValueError("Unsupported render.color_management setting(s): " +
                         ", ".join(str(key) for key in sorted(unknown, key=str)) +
                         ". Supported color keys: " + ", ".join(COLOR_MANAGEMENT_KEYS))
    for key, value in color.items():
        if key in ("display_device", "view_transform", "look"):
            if not isinstance(value, str) or not value.strip():
                raise ValueError("render.color_management." + key + " must be a nonempty string")
        else:
            try:
                finite = type(value) in (int, float) and math.isfinite(value)
            except OverflowError:
                finite = False
            if not finite or (key == "gamma" and value <= 0):
                raise ValueError("render.color_management." + key + " must be finite" +
                                 (" and positive" if key == "gamma" else ""))


def validate_spec(spec):
    if spec.get("schema_version") != 1 or not re.fullmatch(r"[A-Za-z0-9_.-]+", spec.get("job_id", "")):
        raise ValueError("schema_version=1 and a simple job_id are required")
    if spec.get("purpose") not in ("motion_preview", "lookdev", "appearance", "shot_frames", "patch"):
        raise ValueError("Unknown intermediate-asset purpose")
    if bool(spec.get("blend")) == bool(spec.get("driver")):
        raise ValueError("Choose exactly one baked blend or Python driver")
    if not spec.get("blender_executable"):
        raise ValueError("Pin the existing Blender executable in the job spec")
    frames = parse_frames(spec.get("frames"))
    if spec["purpose"] == "motion_preview" and frames != list(range(frames[0], frames[-1] + 1)):
        raise ValueError("Motion previews require every native frame; use lookdev for sparse stills")
    render = spec.get("render", {})
    validate_render_settings(render)
    for key in ("width", "height", "fps"):
        if type(render.get(key)) is not int or render[key] <= 0:
            raise ValueError("Positive integer render." + key + " required")
    if not isinstance(render.get("fps_base", 1), (int, float)) or not math.isfinite(render.get("fps_base", 1)) or render.get("fps_base", 1) <= 0:
        raise ValueError("fps_base must be finite and positive")
    if render.get("engine") not in ("CYCLES", "BLENDER_EEVEE_NEXT", "BLENDER_WORKBENCH"):
        raise ValueError("Unsupported engine; validate a new engine before extending this executor")
    if spec["purpose"] == "appearance" and render["engine"] == "BLENDER_WORKBENCH":
        raise ValueError("Appearance jobs require Cycles or EEVEE; Workbench is an internal geometry/motion diagnostic")
    if render.get("format", "PNG") not in ("PNG", "OPEN_EXR"):
        raise ValueError("Use PNG or OPEN_EXR image sequences")
    if render["engine"] == "CYCLES":
        if render.get("device") not in ("CPU", "GPU"):
            raise ValueError("Select CPU or GPU explicitly")
        if render["device"] == "GPU" and (not render.get("backend") or not render.get("device_name")):
            raise ValueError("GPU requires the actual backend and exact enumerated device_name")
        if render["device"] == "CPU" and render.get("denoiser") == "OPTIX" and render.get("denoise", True):
            raise ValueError("CPU-only rendering requires a CPU-capable denoiser")
        if type(render.get("samples")) is not int or render["samples"] <= 0:
            raise ValueError("Positive Cycles samples required")
    for key in ("threads", "max_bounces"):
        if key in render and (type(render[key]) is not int or render[key] < (1 if key == "threads" else 0)):
            raise ValueError("Invalid render." + key)
    return frames


def repair_scope(spec):
    """Optional task binding for raw video-repair diagnostics, not approval."""
    if "repair_scope" not in spec:
        return None
    path = Path(spec["repair_scope"])
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if isinstance(spec.get("inputs"), dict) and spec["inputs"].get(str(path)) != sha:
        raise ValueError("Repair scope changed from the prepared input")
    scope = json.loads(raw.decode("utf-8-sig"))
    if (not isinstance(scope, dict) or scope.get("schema_version") != 1 or
            not isinstance(scope.get("task_id"), str) or
            not re.fullmatch(r"[A-Za-z0-9_.-]+", scope.get("task_id", "")) or
            not isinstance(scope.get("issue"), str) or not scope["issue"].strip()):
        raise ValueError("Repair scope needs schema_version=1, task_id and the defect/expected change in issue")
    frames = parse_frames(scope.get("frames"))
    if frames != list(range(frames[0], frames[-1] + 1)):
        raise ValueError("Repair scope frames must be the complete native interval")
    if type(scope.get("max_diagnostic_batches")) is not int or scope["max_diagnostic_batches"] < 0:
        raise ValueError("Repair scope requires a task-specific max_diagnostic_batches >= 0")
    render = spec["render"]
    if (type(scope.get("fps")) is not int or scope["fps"] <= 0 or
            type(scope.get("fps_base", 1)) not in (int, float) or
            not math.isfinite(scope.get("fps_base", 1)) or scope.get("fps_base", 1) <= 0 or
            scope["fps"] != render["fps"] or scope.get("fps_base", 1) != render.get("fps_base", 1)):
        raise ValueError("Repair scope must declare the job's native fps/fps_base")
    root = resolve(path.parent, scope.get("output_root"))
    output = Path(spec["output_dir"])
    if output == root or not output.is_relative_to(root):
        raise ValueError("Repair job output must be below its fixed task output_root")
    if not set(spec["frames"]) <= set(frames):
        raise ValueError("Repair job frames are outside the task's native interval")
    return {"path": str(path), "sha256": sha, "task_id": scope["task_id"]}, root, frames, scope


def prepare(spec_path, job_path):
    spec_path = Path(spec_path).resolve(); root = spec_path.parent
    spec = read(spec_path); spec["frames"] = validate_spec(spec)
    spec["output_dir"] = str(resolve(root, spec["output_dir"]))
    output = Path(spec["output_dir"])
    if output.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Outputs belong in the private project, outside the global Skill")
    files = list(spec.get("inputs", []))
    for key in ("blend", "driver", "blender_executable"):
        if spec.get(key):
            spec[key] = str(resolve(root, spec[key])); files.append(spec[key])
    if spec.get("resource_check"):
        # An existing project check, not a new utilization/VRAM threshold.
        spec["resource_check"] = str(resolve(root, spec["resource_check"]))
        files.append(spec["resource_check"])
    if "repair_scope" in spec:
        spec["repair_scope"] = str(resolve(root, spec["repair_scope"]))
        files.append(spec["repair_scope"])
        repair_scope(spec)
    inputs = {}
    for item in files:
        path = resolve(root, item)
        if not path.is_file() or path.is_relative_to(output):
            raise ValueError("Input must be an existing file outside this job's output: " + str(path))
        inputs[str(path)] = file_hash(path)
    spec["inputs"] = inputs
    spec["executor_sha256"] = file_hash(__file__)
    job = {"kind": "blender_sequence_job", "created_at": now(), "spec": spec, "signature": digest(spec)}
    path = Path(job_path)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(job, stream, ensure_ascii=False, indent=2); stream.write("\n")
    return job


def verify(job):
    spec = job["spec"]
    validate_spec(spec)
    if job.get("kind") != "blender_sequence_job" or digest(spec) != job.get("signature"):
        raise ValueError("Job modified; prepare a new version")
    if file_hash(__file__) != spec["executor_sha256"]:
        raise ValueError("Executor changed; explicitly migrate this job")
    for path, expected in spec["inputs"].items():
        if file_hash(path) != expected:
            raise ValueError("Input changed: " + path)


def verify_completed_reuse(job, migration_path, migration_sha256, frames):
    """Verify already completed historical frames only; never authorizes execution.

    The caller must bind migration_sha256 to trusted episode evidence. This
    separately verifies the original job, migration and its old/current lock,
    signed output owner and completed attempt, source inputs, and every
    requested image/receipt with the current decoder. No old signature,
    frame, receipt, or lock is modified, and quality remains unreviewed.
    """
    migration_path = Path(migration_path).resolve(strict=True)
    if file_hash(migration_path) != migration_sha256:
        raise ValueError("Completed reuse migration evidence changed")
    migration = read(migration_path)
    if migration.get("kind") != "blender_completed_job_reuse_migration" or migration.get("schema_version") != 1:
        raise ValueError("Invalid completed reuse migration")
    spec = job["spec"]
    validate_spec(spec)
    if job.get("kind") != "blender_sequence_job" or digest(spec) != job.get("signature"):
        raise ValueError("Job modified; prepare a new version")

    def checked_lock(ref, expected_executor):
        if not isinstance(ref, dict) or not isinstance(ref.get("file"), str):
            raise ValueError("Missing migration Skill lock")
        path = Path(ref["file"])
        if not path.is_absolute():
            path = migration_path.parent / path
        if file_hash(path) != ref.get("sha256"):
            raise ValueError("Migration Skill lock changed")
        lock = read(path)
        files = lock.get("files")
        if (lock.get("kind") != "production_skill_lock" or lock.get("schema_version") != 1 or
                not isinstance(files, dict) or digest(files) != lock.get("tree_sha256") or
                files.get("scripts/blender_batch.py") != expected_executor):
            raise ValueError("Migration Skill lock does not bind the executor")

    checked_lock(migration.get("prior_lock"), spec["executor_sha256"])
    checked_lock(migration.get("current_lock"), file_hash(__file__))
    entries = migration.get("jobs")
    matches = [item for item in entries if isinstance(item, dict) and item.get("signature") == job["signature"]] if isinstance(entries, list) else []
    if len(matches) != 1:
        raise ValueError("Job not uniquely bound by reuse migration")
    output = Path(spec["output_dir"]).resolve(strict=True)
    signed_job, state_path = output / "job.json", output / "state.json"
    entry = matches[0]
    if (file_hash(signed_job) != entry.get("signed_job_sha256") or read(signed_job) != job or
            file_hash(state_path) != entry.get("state_sha256")):
        raise ValueError("Historical output ownership or state changed")
    state = read(state_path)
    if (state.get("signature") != job["signature"] or state.get("status") != "complete_unreviewed" or
            state.get("valid_frames") != len(spec["frames"])):
        raise ValueError("Historical job is not complete")
    selected = list(frames)
    if (not selected or any(type(n) is not int for n in selected) or len(set(selected)) != len(selected) or
            not set(selected).issubset(set(spec["frames"]))):
        raise ValueError("Invalid completed reuse frame selection")
    for path, expected in spec["inputs"].items():
        if file_hash(path) != expected:
            raise ValueError("Input changed: " + path)
    verifier = FrameVerifier(job)
    snapshots = []
    for frame in selected:
        if not verifier.valid_frame(frame):
            raise ValueError("Invalid historical image or frame receipt: " + str(frame))
        image, receipt = frame_paths(output, frame, spec)
        frame_record = read(receipt)
        if file_hash(image) != frame_record.get("sha256"):
            raise ValueError("Historical image changed during verification: " + str(frame))
        snapshots.append((frame, image, receipt, frame_record["sha256"], file_hash(receipt)))
    # Recheck the input and migration identities in case they changed while
    # decoding. This performs no write, no resume, and no execution.
    for path, expected in spec["inputs"].items():
        if file_hash(path) != expected:
            raise ValueError("Input changed during completed reuse: " + path)
    for frame, image, receipt, image_hash, receipt_hash in snapshots:
        if file_hash(image) != image_hash or file_hash(receipt) != receipt_hash:
            raise ValueError("Historical frame changed during verification: " + str(frame))
    if file_hash(migration_path) != migration_sha256 or file_hash(signed_job) != entry["signed_job_sha256"] or file_hash(state_path) != entry["state_sha256"]:
        raise ValueError("Completed reuse evidence changed during verification")
    checked_lock(migration.get("prior_lock"), spec["executor_sha256"])
    checked_lock(migration.get("current_lock"), file_hash(__file__))
    return {"status": "completed_frames_verified_unreviewed", "job_signature": job["signature"],
            "frames": len(selected), "historical_executor_sha256": spec["executor_sha256"],
            "current_executor_sha256": file_hash(__file__), "migration_sha256": migration_sha256,
            "note": "Read-only integrity verification, not rendering, approval or authorization to resume."}


@contextmanager
def job_lock(output, label="output job"):
    """OS lock is held by Blender itself, including if its launcher disappears."""
    output.mkdir(parents=True, exist_ok=True)
    path = output / ".render.lock"
    with path.open("a+b") as stream:
        stream.seek(0, 2)
        if stream.tell() == 0:
            stream.write(b"0"); stream.flush()
        stream.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError("This " + label + " is already running; inspect it, do not resubmit") from error
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == "nt":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def admit_repair(job, frames, todo, resume, attempt, attempt_path, state_path):
    bound = repair_scope(job["spec"])
    if bound is None:
        return
    identity, root, interval, scope = bound
    # Hold only admission, not the render. A charged attempt reserves its place
    # before another output can count history and begin building.
    with job_lock(root, "repair task admission"):
        binding = root / ".repair-scope.json"
        if binding.exists():
            if read(binding) != identity:
                raise ValueError("Repair task scope is already frozen; preserve its decision and history")
        else:
            write(binding, identity)
        admission = {"scope": identity, "charged": False}
        attempt["repair_admission"] = admission
        if not todo:
            admission["reason"] = "no_render_work"
        elif frames == interval:
            admission["reason"] = "complete_native_interval"
        else:
            prior = []
            for path in root.rglob("attempts/*.json"):
                record = read(path)
                if (record.get("kind") == "blender_sequence_attempt" and
                        record.get("repair_admission", {}).get("scope") == identity and
                        record["repair_admission"].get("charged") is True):
                    prior.append(record)
            admission["used_batches"] = len(prior)
            admission["max_diagnostic_batches"] = scope["max_diagnostic_batches"]
            reused = resume and any(record.get("signature") == job["signature"] and
                                    set(frames) <= set(record["selected_frames"]) for record in prior)
            if reused:
                admission["reason"] = "frozen_selection_resume"
            elif len(prior) >= scope["max_diagnostic_batches"]:
                admission["reason"] = "diagnostic_budget_exhausted"
                raise ValueError("Repair diagnostic budget exhausted; request the complete native interval or a parent decision")
            else:
                admission.update(charged=True, reason="new_diagnostic_batch")
        write(attempt_path, attempt); write(state_path, attempt)


def frame_paths(output, frame, spec):
    stem = "frame_" + str(frame).zfill(6)
    return output / (stem + (".png" if spec["render"].get("format", "PNG") == "PNG" else ".exr")), output / (stem + ".json")


def check_image(path, render, raw=None):
    width, height = render["width"], render["height"]
    if render.get("format", "PNG") == "PNG":
        raw = path.read_bytes() if raw is None else raw
        offset = 8; compressed = bytearray(); ihdr = None; ended = False
        if raw[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("Invalid PNG signature: " + str(path))
        while offset + 12 <= len(raw):
            length = struct.unpack(">I", raw[offset:offset+4])[0]
            end = offset + length + 12
            if end > len(raw): break
            kind = raw[offset+4:offset+8]; payload = raw[offset+8:end-4]
            crc = struct.unpack(">I", raw[end-4:end])[0]
            if zlib.crc32(kind + payload) != crc:
                raise ValueError("PNG chunk checksum failed: " + str(path))
            if ihdr is None and kind != b"IHDR":
                raise ValueError("PNG must begin with IHDR")
            if kind == b"IHDR":
                if ihdr is not None or length != 13: raise ValueError("Invalid PNG IHDR")
                ihdr = struct.unpack(">IIBBBBB", payload)
            elif kind == b"IDAT": compressed.extend(payload)
            elif kind == b"IEND":
                ended = length == 0 and end == len(raw); break
            offset = end
        if not ended or not ihdr or ihdr[:2] != (width, height) or not compressed:
            raise ValueError("Incomplete PNG or wrong dimensions: " + str(path))
        _, _, depth, color, compression, filtering, interlace = ihdr
        channels = {0:1, 2:3, 3:1, 4:2, 6:4}.get(color)
        if not channels or depth not in (1, 2, 4, 8, 16) or (compression, filtering, interlace) != (0, 0, 0):
            raise ValueError("Unsupported PNG encoding; expected non-interlaced Blender output")
        stride = (width * channels * depth + 7) // 8 + 1
        expected = stride * height; decoder = zlib.decompressobj()
        try:
            pixels = decoder.decompress(compressed, expected + 1)
        except zlib.error as error:
            raise ValueError("PNG pixel stream cannot be decoded") from error
        if len(pixels) != expected or not decoder.eof or decoder.unused_data or any(pixels[i] > 4 for i in range(0, expected, stride)):
            raise ValueError("Incomplete/invalid PNG pixel stream")
    else:
        with path.open("rb") as stream: header = stream.read(24)
        if len(header) < 24 or header[:4] != b"\x76\x2f\x31\x01" or path.stat().st_size <= 24:
            raise ValueError("Invalid EXR file: " + str(path))
        try:
            import bpy
        except ImportError as error:
            raise ValueError("EXR verification requires the actual Blender worker decoder") from error
        image = None
        try:
            image = bpy.data.images.load(str(path), check_existing=False)
            if tuple(image.size) != (width, height) or not image.has_data or len(image.pixels[:]) != width * height * image.channels:
                raise ValueError("EXR pixels cannot be decoded at the expected dimensions")
        except RuntimeError as error:
            raise ValueError("EXR decoder rejected image") from error
        finally:
            if image is not None: bpy.data.images.remove(image)


FRAME_VALIDATOR_VERSION = 1


class FrameVerifier:
    """Content-bound technical decode evidence; never visual approval.

    Every reuse reads and hashes the actual image. PNG hashing and decoding use
    the same bytes. EXR's path-based Blender decoder needs a second hash after
    decoding. The derived cache upgrades legacy receipts without rewriting them.
    """
    def __init__(self, job):
        self.job = job; self.spec = job["spec"]
        self.cache_path = Path(self.spec["output_dir"]) / "frame-validation-cache.json"
        decoder = {"python": sys.version, "zlib": zlib.ZLIB_RUNTIME_VERSION}
        if self.spec["render"].get("format", "PNG") == "OPEN_EXR":
            try:
                import bpy
                app = getattr(bpy, "app", None)
                decoder["blender"] = {"version": getattr(app, "version_string", None),
                                      "build_hash": str(getattr(app, "build_hash", None))}
            except ImportError:
                decoder["blender"] = None
        self.context = digest({"validator_version": FRAME_VALIDATOR_VERSION,
                               "executor_sha256": file_hash(__file__),
                               "job_signature": job["signature"], "render": self.spec["render"],
                               "decoder": decoder})
        self.records = {}
        try:
            cache = read(self.cache_path)
            if (isinstance(cache, dict) and cache.get("schema_version") == 1 and
                    cache.get("context_sha256") == self.context and isinstance(cache.get("frames"), dict)):
                self.records = cache["frames"]
        except (OSError, ValueError):
            pass
        self.metrics = {"validation_seconds": 0.0, "content_hash_seconds": 0.0,
                        "decode_seconds": 0.0, "frame_checks": 0, "content_hashes": 0,
                        "decoded_frames": 0, "cached_decode_reuses": 0}

    def content(self, image):
        tic = time.perf_counter()
        try:
            if self.spec["render"].get("format", "PNG") == "PNG":
                raw = image.read_bytes()
                return hashlib.sha256(raw).hexdigest(), raw
            return file_hash(image), None
        finally:
            self.metrics["content_hashes"] += 1
            self.metrics["content_hash_seconds"] += time.perf_counter() - tic

    def evidence_matches(self, evidence, sha):
        return (isinstance(evidence, dict) and evidence.get("context_sha256") == self.context and
                evidence.get("sha256") == sha and isinstance(evidence.get("validated_at"), str) and
                bool(evidence["validated_at"]))

    def decode(self, image, sha, raw):
        tic = time.perf_counter()
        try:
            self.metrics["decoded_frames"] += 1
            check_image(image, self.spec["render"], raw=raw)
        finally:
            self.metrics["decode_seconds"] += time.perf_counter() - tic
        if raw is None and self.content(image)[0] != sha:
            raise ValueError("EXR changed during verification: " + str(image))
        return {"context_sha256": self.context, "sha256": sha, "validated_at": now()}

    def rendered_image(self, image, frame):
        tic = time.perf_counter()
        try:
            sha, raw = self.content(image)
            evidence = self.decode(image, sha, raw)
            self.records[str(frame)] = evidence
            return sha, evidence
        finally:
            self.metrics["validation_seconds"] += time.perf_counter() - tic

    def valid_frame(self, frame):
        image, receipt = frame_paths(Path(self.spec["output_dir"]), frame, self.spec)
        tic = time.perf_counter(); self.metrics["frame_checks"] += 1
        try:
            record = read(receipt)
            if (not isinstance(record, dict) or record.get("signature") != self.job["signature"] or
                    type(record.get("frame")) is not int or record["frame"] != frame or
                    not isinstance(record.get("sha256"), str) or
                    not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])):
                self.records.pop(str(frame), None)
                return False
            sha, raw = self.content(image)
            if record["sha256"] != sha:
                self.records.pop(str(frame), None)
                return False
            evidence = self.records.get(str(frame))
            if not self.evidence_matches(evidence, sha):
                evidence = record.get("validation")
            if self.evidence_matches(evidence, sha):
                self.metrics["cached_decode_reuses"] += 1
            else:
                evidence = self.decode(image, sha, raw)
            self.records[str(frame)] = evidence
            return True
        except (OSError, ValueError, KeyError):
            self.records.pop(str(frame), None)
            return False
        finally:
            self.metrics["validation_seconds"] += time.perf_counter() - tic

    def save(self):
        write(self.cache_path, {"schema_version": 1, "context_sha256": self.context,
                                "frames": self.records})


def valid_frame(job, frame):
    return FrameVerifier(job).valid_frame(frame)


def archive_invalid(output, paths):
    """Preserve only conflicting files within this already-owned output folder."""
    existing = [p for p in paths if p.exists()]
    if not existing:
        return
    destination = output / "invalid" / uuid.uuid4().hex
    destination.mkdir(parents=True)
    for path in existing:
        if not path.resolve().is_relative_to(output.resolve()) or not path.is_file():
            raise ValueError("Unexpected output path: " + str(path))
        path.replace(destination / path.name)


@contextmanager
def declared_source_imports(spec):
    """Execute declared project .py bytes, never timestamp-valid stale bytecode."""
    sources = {str(Path(path).resolve()): sha for path, sha in spec["inputs"].items()
               if Path(path).suffix == ".py"}

    class SourceLoader(importlib.machinery.SourceFileLoader):
        def get_code(self, fullname):
            data = Path(self.path).read_bytes()
            if hashlib.sha256(data).hexdigest() != sources[str(Path(self.path).resolve())]:
                raise ValueError("Imported source changed: " + self.path)
            return self.source_to_code(data, self.path)

    class SourceFinder:
        def find_spec(self, fullname, path=None, target=None):
            found = importlib.machinery.PathFinder.find_spec(fullname, path, target)
            if (found and found.origin and
                    isinstance(found.loader, importlib.machinery.SourceFileLoader) and
                    str(Path(found.origin).resolve()) in sources):
                found.loader = SourceLoader(fullname, found.origin)
                return found
            return None

    def declared(module):
        origin = getattr(module, "__file__", None)
        return bool(origin and str(Path(origin).resolve()) in sources)

    previous = {name: module for name, module in list(sys.modules.items()) if declared(module)}
    for name in previous:
        del sys.modules[name]
    original_path = list(sys.path)
    finder = SourceFinder(); sys.meta_path.insert(0, finder)
    try:
        yield
    finally:
        sys.meta_path.remove(finder)
        sys.path[:] = original_path
        for name, module in list(sys.modules.items()):
            if declared(module):
                del sys.modules[name]
        sys.modules.update(previous)


def load_module(path, name):
    sys.path.insert(0, str(Path(path).parent))
    module_spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(module_spec)
    previous = sys.modules.get(name)
    sys.modules[name] = module
    try:
        # Direct entry modules also bypass .pyc and support normal dataclasses.
        exec(compile(Path(path).read_bytes(), str(path), "exec"), module.__dict__)
    except BaseException:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
        raise
    return module



def image_file_paths(image, abspath):
    """External file/tile paths; evaluated ImageUser adds sequence frames below."""
    raw = getattr(image, "filepath", "")
    if not raw or raw.startswith("<") or getattr(image, "packed_file", None):
        return []
    if getattr(image, "source", "FILE") == "TILED":
        if "<UDIM>" not in raw and "<UVTILE>" not in raw:
            raise ValueError("UDIM image needs an explicit <UDIM> or <UVTILE> file pattern")
        names = []
        for tile in image.tiles:
            number = tile.number; u = (number - 1001) % 10 + 1; v = (number - 1001) // 10 + 1
            names.append(raw.replace("<UDIM>", str(number)).replace("<UVTILE>", f"u{u}_v{v}"))
    else:
        names = [raw]
    return [Path(abspath(name, library=getattr(image, "library", None))).resolve() for name in names]


def check_external_path(path, spec):
    path = Path(path).resolve()
    if not path.is_file() or str(path) not in spec["inputs"]:
        raise ValueError("Declare actual external Blender dependency in inputs: " + str(path))


def audit_blender_inputs(spec, bpy, evaluated=False):
    # Recheck after state changes: an adapter can load a different image/library.
    for collection in (bpy.data.libraries, bpy.data.images, bpy.data.fonts):
        for block in collection:
            for path in image_file_paths(block, bpy.path.abspath):
                check_external_path(path, spec)
    if not evaluated:
        return
    graph = bpy.context.evaluated_depsgraph_get(); graph.update()

    def check_user(owner):
        image = getattr(owner, "image", None); user = getattr(owner, "image_user", None)
        if (image is not None and user is not None and image.source == "SEQUENCE" and
                not getattr(image, "packed_file", None)):
            # Original image_user.frame_current can stay at 0 until rendering.
            # The evaluated datablock carries Blender's real offset/cyclic mapping.
            check_external_path(image.filepath_from_user(image_user=user), spec)

    visited = set()
    def check_tree(tree):
        if tree is None or tree.as_pointer() in visited:
            return
        visited.add(tree.as_pointer())
        for node in tree.nodes:
            check_user(node)
            check_tree(getattr(node, "node_tree", None))

    # A saved fake-user material can have users=1 yet not participate in this
    # scene's dependency graph. Its unevaluated frame_current=0 is not evidence
    # of a missing texture. Inspect actual evaluated IDs and their node trees.
    for block in graph.ids:
        check_tree(block if isinstance(block, bpy.types.NodeTree) else getattr(block, "node_tree", None))
        check_user(block)
        if isinstance(block, bpy.types.Object) and block.type == "EMPTY" and isinstance(block.data, bpy.types.Image):
            if block.data.source == "SEQUENCE":
                check_external_path(block.data.filepath_from_user(image_user=block.image_user), spec)
        if isinstance(block, bpy.types.Camera):
            for background in block.background_images:
                check_user(background)



APPEARANCE_OBJECT_TYPES = frozenset(("MESH", "CURVE", "SURFACE", "META", "FONT",
                                     "CURVES", "POINTCLOUD", "VOLUME"))


def _appearance_layer_objects(layer):
    """Render-enabled collection paths; viewport hiding is not render hiding."""
    found = {}

    holdouts = set()

    def visit(branch, holdout=False):
        if getattr(branch, "exclude", False) or branch.collection.hide_render:
            return
        holdout = holdout or getattr(branch, "holdout", False)
        for obj in branch.collection.objects:
            if not obj.hide_render:
                found[obj.as_pointer()] = obj
                if holdout:
                    holdouts.add(obj.as_pointer())
        for child in branch.children:
            visit(child, holdout)

    visit(layer.layer_collection)
    return found, holdouts


def _appearance_material_output(material, engine):
    """Only the selected renderer's active output, not an unused PBR node."""
    if material is None or not material.use_nodes or material.node_tree is None:
        return (), "missing node material"
    target = "CYCLES" if engine == "CYCLES" else "EEVEE"
    output = material.node_tree.get_output_node(target)
    if output is None or getattr(output, "mute", False):
        return (), "missing active material output"
    channels = tuple(name for name in ("Surface", "Volume")
                     if output.inputs.get(name) is not None and output.inputs[name].is_linked)
    return (channels, None) if channels else ((), "active output has no connected Surface or Volume")


def audit_appearance_bindings(spec, scene, bpy):
    """Fail obvious appearance binding gaps; this is not rendered-quality QA.

    Use evaluated objects/instances in enabled render view layers. Collection
    exclusion and render hiding are respected; viewport-only visibility and
    modifiers do not prove the final raster visibility or appearance. Connected
    group outputs are accepted without claiming every internal shader path is
    correct. Re-evaluate each frame so later driver changes cannot inherit a pass.
    """
    if spec.get("purpose") != "appearance":
        return None
    engine = scene.render.engine
    if engine not in ("CYCLES", "BLENDER_EEVEE_NEXT"):
        raise ValueError("Actual appearance renderer is not Cycles or EEVEE")
    context = bpy.context
    active = context.view_layer
    layers = ([active] if getattr(scene.render, "use_single_layer", False)
              else [layer for layer in scene.view_layers if layer.use])
    bindings, materials, objects, failures = set(), set(), set(), set()
    instance_count, holdout_count, unsupported = 0, 0, set()
    for layer in layers:
        eligible, holdouts = _appearance_layer_objects(layer)
        # The active graph was updated by audit_blender_inputs immediately before
        # this call. Other enabled layers need their own evaluated graph, once.
        with context.temp_override(scene=scene, view_layer=layer):
            graph = context.evaluated_depsgraph_get()
            if layer != active:
                graph.update()
            material_cache, data_indices = {}, {}
            def inspect_evaluated(obj, collection_holdout, ephemeral=False):
                # Instance-backed evaluated RNA may expire as soon as Blender
                # advances depsgraph.object_instances. Inspect it right here.
                nonlocal holdout_count
                data = obj.data
                slots = list(obj.material_slots)
                original = getattr(obj, "original", obj)
                if (collection_holdout or getattr(original, "is_holdout", False) or
                        (hasattr(original, "holdout_get") and original.holdout_get(view_layer=layer))):
                    holdout_count += 1
                    return
                indexed = (data.polygons if obj.type == "MESH" else
                           data.splines if obj.type in ("CURVE", "SURFACE") else
                           data.body_format if obj.type == "FONT" else None)
                if indexed is not None:
                    if not len(indexed) or (obj.type == "FONT" and not data.body.strip()):
                        return
                    key = data.as_pointer()
                    if ephemeral or key not in data_indices:
                        # Read native RNA in bulk: dense industrial meshes should
                        # not require one Python object/property access per face.
                        values = array("i", [0]) * len(indexed)
                        indexed.foreach_get("material_index", values)
                        data_indices[key] = ({value for char, value in zip(data.body, values) if not char.isspace()}
                                             if obj.type == "FONT" else set(values))
                    indices = data_indices[key]
                elif obj.type == "CURVES" and not len(data.curves):
                    return
                elif obj.type == "POINTCLOUD" and not len(data.points):
                    return
                else:
                    indices = set(range(len(slots)))
                override = getattr(layer, "material_override", None)
                if override is not None:
                    slots, indices = [override], {0}
                name = getattr(original, "name_full", obj.name)
                objects.add((layer.name, name))
                if not slots:
                    failures.add((layer.name, name, "no assigned material"))
                for index in indices:
                    material = (override if override is not None else
                                slots[index].material if index < len(slots) else None)
                    key = material.as_pointer() if material is not None else None
                    if key not in material_cache:
                        material_cache[key] = _appearance_material_output(material, engine)
                    channels, error = material_cache[key]
                    if error:
                        failures.add((layer.name, name, f"slot {index}: {error}"))
                    else:
                        materials.add(material.name_full)
                        bindings.add((layer.name, name, index, material.name_full, channels))
            for original in eligible.values():
                if (getattr(original, "is_instancer", False) and
                        not getattr(original, "show_instancer_for_render", True)):
                    continue
                if original.type in APPEARANCE_OBJECT_TYPES:
                    obj = original.evaluated_get(graph)
                    inspect_evaluated(obj, original.as_pointer() in holdouts)
                elif original.type == "GREASEPENCIL":
                    unsupported.add(original.type)
            for instance in graph.object_instances:
                if not instance.is_instance or not instance.show_self:
                    continue
                parent = instance.parent
                parent_original = getattr(parent, "original", parent)
                if parent_original is None or parent_original.as_pointer() not in eligible:
                    continue
                obj = instance.object
                if obj.hide_render:
                    continue
                if obj.type in APPEARANCE_OBJECT_TYPES:
                    instance_count += 1
                    inspect_evaluated(obj, parent_original.as_pointer() in holdouts, ephemeral=True)
                elif obj.type == "GREASEPENCIL":
                    unsupported.add(obj.type)
    if failures:
        details = sorted(failures)
        text = "; ".join(f"{layer}/{obj}: {error}" for layer, obj, error in details[:12])
        if len(details) > 12:
            text += f"; {len(details) - 12} more binding gaps"
        raise ValueError("Appearance binding check failed before frame render: " + text)
    # Keep receipts compact; stream the digest instead of serializing a large
    # per-frame binding inventory into a second JSON document.
    checksum = hashlib.sha256()
    for binding in sorted(bindings):
        checksum.update(json.dumps(binding, ensure_ascii=False, separators=(",", ":")).encode())
        checksum.update(b"\n")
    return {"status": "bindings_checked", "quality": "unreviewed",
            "scope": "evaluated enabled-view-layer assignments and connected active outputs; not pixel or material-quality approval",
            "view_layers": [layer.name for layer in layers], "surface_objects": len(objects),
            "materials": len(materials), "bindings": len(bindings),
            "evaluated_instances": instance_count, "holdout_objects": holdout_count,
            "unassessed_object_types": sorted(unsupported),
            "limits": "viewport depsgraph; render-only evaluation changes and nonmesh procedural components are unassessed",
            "binding_sha256": checksum.hexdigest()}


def apply_color_management(scene, color):
    # Display changes can affect transforms, and transforms can affect looks.
    # Omitted properties are inherited from the authored scene, with no style preset.
    for key in COLOR_MANAGEMENT_KEYS:
        if key not in color:
            continue
        owner = scene.display_settings if key == "display_device" else scene.view_settings
        value = color[key]
        try:
            setattr(owner, key, value)
            actual = getattr(owner, key)
        except (AttributeError, TypeError, ValueError, RuntimeError, OverflowError) as error:
            raise ValueError(f"Cannot apply render.color_management.{key}={value!r} "
                             f"in this Blender/OCIO configuration: {error}") from error
        matches = (math.isclose(actual, value, rel_tol=1e-6, abs_tol=0.0)
                   if key in ("exposure", "gamma") else actual == value)
        if not matches:
            raise ValueError(f"render.color_management.{key}={value!r} was not applied "
                             f"by this Blender/OCIO configuration (actual {actual!r})")


def configure(scene, render, bpy, refresh_devices=False):
    validate_render_settings(render)
    scene.render.engine = render["engine"]
    scene.render.resolution_x = render["width"]; scene.render.resolution_y = render["height"]
    scene.render.resolution_percentage = 100
    scene.render.fps = render["fps"]; scene.render.fps_base = render.get("fps_base", 1)
    scene.render.image_settings.file_format = render.get("format", "PNG")
    scene.render.image_settings.color_mode = render.get("color_mode", "RGBA")
    scene.render.use_file_extension = True
    if "threads" in render:
        scene.render.threads_mode = "FIXED"; scene.render.threads = render["threads"]
    apply_color_management(scene, render.get("color_management", {}))
    devices = []
    if scene.render.engine == "CYCLES":
        scene.cycles.device = render["device"]; scene.cycles.samples = render["samples"]
        scene.render.use_persistent_data = render.get("persistent_data", True)
        scene.cycles.use_denoising = render.get("denoise", True)
        scene.cycles.denoising_use_gpu = render["device"] == "GPU"
        if render["device"] == "CPU":
            scene.cycles.denoiser = render.get("denoiser", "OPENIMAGEDENOISE")
        elif "denoiser" in render:
            scene.cycles.denoiser = render["denoiser"]
        if "max_bounces" in render:
            scene.cycles.max_bounces = render["max_bounces"]
        if "noise_threshold" in render:
            scene.cycles.use_adaptive_sampling = True
            scene.cycles.adaptive_threshold = render["noise_threshold"]
        if render["device"] == "GPU":
            prefs = bpy.context.preferences.addons["cycles"].preferences
            if refresh_devices or prefs.compute_device_type != render["backend"]:
                prefs.compute_device_type = render["backend"]; prefs.refresh_devices()
            selected = [d for d in prefs.devices if d.type == render["backend"] and d.name == render["device_name"] and
                        ("device_id" not in render or d.id == render["device_id"])]
            if len(selected) != 1:
                raise RuntimeError("Requested GPU is unavailable/ambiguous; no CPU fallback")
            for device in prefs.devices:
                device.use = device == selected[0]
            devices = [{"name": d.name, "id": d.id, "type": d.type, "use": d.use} for d in prefs.devices]
    return {"engine": scene.render.engine, "width": scene.render.resolution_x,
            "height": scene.render.resolution_y, "fps": scene.render.fps,
            "fps_base": scene.render.fps_base, "devices": devices,
            "device": scene.cycles.device if scene.render.engine == "CYCLES" else None,
            "samples": scene.cycles.samples if scene.render.engine == "CYCLES" else None,
            "format": scene.render.image_settings.file_format,
            "color_mode": scene.render.image_settings.color_mode,
            "motion_blur": scene.render.use_motion_blur,
            "view_transform": scene.view_settings.view_transform,
            "look": scene.view_settings.look,
            "exposure": scene.view_settings.exposure,
            "gamma": scene.view_settings.gamma,
            "display_device": scene.display_settings.display_device,
            "persistent_data": scene.render.use_persistent_data,
            "cycles": {key: getattr(scene.cycles, key) for key in
                       ("use_denoising", "denoiser", "denoising_use_gpu", "denoising_input_passes",
                        "denoising_prefilter", "denoising_quality", "use_adaptive_sampling",
                        "adaptive_threshold", "adaptive_min_samples", "max_bounces", "diffuse_bounces",
                        "glossy_bounces", "transmission_bounces", "volume_bounces", "transparent_max_bounces",
                        "sample_clamp_direct", "sample_clamp_indirect", "blur_glossy",
                        "caustics_reflective", "caustics_refractive", "seed", "use_animated_seed")
                       if hasattr(scene.cycles, key)}
                      if scene.render.engine == "CYCLES" else None}


def execute(job, renderer, resume=False, selected=None):
    """renderer builds once and renders frames; also used by offline tests."""
    verify(job)
    spec = job["spec"]; output = Path(spec["output_dir"])
    frames = parse_frames(selected) if selected is not None else spec["frames"]
    if not set(frames) <= set(spec["frames"]):
        raise ValueError("Selected frames are outside this job")
    with job_lock(output), declared_source_imports(spec):
        owner = output / "job.json"
        if owner.exists():
            if not resume or read(owner).get("signature") != job["signature"]:
                raise ValueError("Existing output needs matching job and --resume")
        else:
            if any(p.name != ".render.lock" for p in output.iterdir()):
                raise ValueError("Output directory is not empty and has no matching owner")
            write(owner, job)
        state_path = output / "state.json"
        if state_path.exists() and read(state_path).get("status") == "inputs_changed":
            raise ValueError("Inputs changed during a prior attempt; keep outputs untrusted and prepare a new job")
        verify(job)
        started = time.monotonic()
        verifier = FrameVerifier(job)
        attempt = {"kind": "blender_sequence_attempt", "signature": job["signature"], "started_at": now(),
                   "pid": os.getpid(), "status": "running", "selected_frames": frames,
                   "reused_frames": 0, "rendered_frames": 0,
                   "resource_check_seconds": 0.0, "build_seconds": 0.0,
                   "frame_state_seconds": 0.0, "render_write_seconds": 0.0,
                   "initial_scan_seconds": 0.0, "completion_scan_seconds": 0.0,
                   "frame_validation": verifier.metrics}
        attempts = output / "attempts"; attempts.mkdir(exist_ok=True)
        attempt_path = attempts / (uuid.uuid4().hex + ".json")
        write(attempt_path, attempt); write(state_path, attempt)
        try:
            tic = time.monotonic()
            initial = {frame: verifier.valid_frame(frame) for frame in frames}
            todo = [frame for frame in frames if not initial[frame]]
            attempt["initial_scan_seconds"] = time.monotonic() - tic
            attempt["reused_frames"] = len(frames) - len(todo)
            write(attempt_path, attempt); write(state_path, attempt)
            if not todo:
                admit_repair(job, frames, todo, resume, attempt, attempt_path, state_path)
            if todo:
                if spec.get("resource_check"):
                    tic = time.monotonic()
                    result = load_module(spec["resource_check"], "project_resource_check").check(spec)
                    attempt["resource_check"] = result
                    write(attempt_path, attempt)
                    if not isinstance(result, dict) or result.get("ok") is not True:
                        raise RuntimeError("Existing project resource check did not pass; see attempt record")
                    attempt["resource_check_seconds"] = time.monotonic() - tic
                admit_repair(job, frames, todo, resume, attempt, attempt_path, state_path)
                tic = time.monotonic()
                renderer.build(spec)
                attempt["build_seconds"] = time.monotonic() - tic
            for frame in todo:
                image, receipt = frame_paths(output, frame, spec)
                archive_invalid(output, (image, receipt))
                tic = time.monotonic(); metadata, actual = renderer.set_frame(frame, spec)
                state_seconds = time.monotonic() - tic
                tic = time.monotonic(); renderer.render(image)
                render_seconds = time.monotonic() - tic
                before = dict(verifier.metrics)
                sha, evidence = verifier.rendered_image(image, frame)
                write(receipt, {"frame": frame, "signature": job["signature"], "sha256": sha,
                                "validation": evidence,
                                "validation_metrics": {key: value - before[key] for key, value in verifier.metrics.items()},
                                "actual_render": actual, "metadata": metadata, "state_seconds": state_seconds,
                                "render_write_seconds": render_seconds, "completed_at": now()})
                attempt["rendered_frames"] += 1
                attempt["frame_state_seconds"] += state_seconds
                attempt["render_write_seconds"] += render_seconds
                write(state_path, attempt)
                print(json.dumps({"frame": frame, "rendered": attempt["rendered_frames"], "remaining": len(todo)-attempt["rendered_frames"]}), flush=True)
            verify(job)
            tic = time.monotonic()
            # A later render can modify an earlier frame, including an unselected
            # one. Rehash the entire spec whenever a renderer ran. Without any
            # render, the initial selected checks already belong to this scan.
            attempt["valid_frames"] = sum(
                initial[frame] if not todo and frame in initial else verifier.valid_frame(frame)
                for frame in spec["frames"])
            attempt["completion_scan_seconds"] = time.monotonic() - tic
            attempt["status"] = "complete_unreviewed" if attempt["valid_frames"] == len(spec["frames"]) else "partial_unreviewed"
        except Exception as error:
            attempt.update(status="failed", error=str(error))
            try:
                verify(job)
            except (OSError, ValueError):
                attempt["status"] = "inputs_changed"
            raise
        finally:
            try:
                verifier.save()
            except (OSError, ValueError) as error:
                # The derived cache is optional. Preserve the render outcome and
                # finalize its attempt even when cache persistence is unavailable.
                attempt["frame_validation_cache_error"] = str(error)
            attempt.update(finished_at=now(), batch_seconds=time.monotonic()-started)
            write(attempt_path, attempt); write(state_path, attempt)
        return attempt


class BlenderRenderer:
    def build(self, spec):
        import bpy
        self.bpy = bpy; self.driver = None
        if Path(bpy.app.binary_path).resolve() != Path(spec["blender_executable"]).resolve():
            raise ValueError("Worker Blender binary differs from the prepared job")
        if spec.get("blend"):
            bpy.ops.wm.open_mainfile(filepath=spec["blend"])
            self.scene = bpy.context.scene
        else:
            self.driver = load_module(spec["driver"], "scene_driver")
            self.scene = self.driver.build(spec)
            if self.scene is None:
                raise ValueError("driver.build(spec) must return its scene")
        bpy.context.window.scene = self.scene
        configure(self.scene, spec["render"], bpy, refresh_devices=True)
        audit_blender_inputs(spec, bpy)
        if spec.get("driver"):
            parent = Path(spec["driver"]).parent
            for module in list(sys.modules.values()):
                raw = getattr(module, "__file__", None)
                if raw:
                    path = Path(raw).resolve()
                    if path.is_file() and path.suffix == ".py" and path.is_relative_to(parent) and str(path) not in spec["inputs"]:
                        raise ValueError("Declare imported project helper in inputs: " + str(path))

    def set_frame(self, frame, spec):
        self.scene.frame_set(frame)
        metadata = self.driver.set_frame(self.scene, frame, spec) if self.driver else {}
        self.bpy.context.view_layer.update()
        actual = configure(self.scene, spec["render"], self.bpy)
        audit_blender_inputs(spec, self.bpy, evaluated=True)
        appearance = audit_appearance_bindings(spec, self.scene, self.bpy)
        if appearance is not None:
            actual['appearance_binding_check'] = appearance
        actual['blender_version'] = self.bpy.app.version_string
        actual['blender_build_hash'] = self.bpy.app.build_hash.decode('ascii')
        return metadata, actual

    def render(self, path):
        self.scene.render.filepath = str(path)
        self.bpy.ops.render.render(write_still=True, scene=self.scene.name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare_parser = sub.add_parser("prepare")
    prepare_parser.add_argument("spec"); prepare_parser.add_argument("job")
    for name in ("run", "worker"):
        p = sub.add_parser(name); p.add_argument("job"); p.add_argument("--resume", action="store_true")
        p.add_argument("--story-script", required=True)
        p.add_argument("--frames")
        if name == "run": p.add_argument("--blender", required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        result = prepare(args.spec, args.job)
        print(json.dumps({"job": str(Path(args.job).resolve()), "signature": result["signature"]})); return 0
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from story_gate import require
    require(args.story_script)
    job = read(args.job); verify(job)
    if args.command == "worker":
        print(json.dumps(execute(job, BlenderRenderer(), args.resume, args.frames))); return 0
    if Path(args.blender).resolve() != Path(job['spec']['blender_executable']).resolve():
        raise ValueError("Launch executable differs from the prepared job; prepare a new version")
    command = [str(Path(args.blender).resolve()), "--background", "--factory-startup", "--disable-autoexec",
               "--python-exit-code", "1", "--python", str(Path(__file__).resolve()), "--", "worker", str(Path(args.job).resolve())]
    command.extend(["--story-script", str(Path(args.story_script).resolve())])
    if args.resume: command.append("--resume")
    if args.frames: command.extend(("--frames", args.frames))
    return subprocess.run(command, check=False).returncode


if __name__ == "__main__":
    try:
        arguments = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else None
        raise SystemExit(main(arguments))
    except (OSError, ValueError, RuntimeError) as error:
        print(str(error), file=sys.stderr); raise SystemExit(1)
