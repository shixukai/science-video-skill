#!/usr/bin/env python3
"""Standardized episode delivery, interactive confirmation, and manifest manager for science-video-production.

NEVER hardcodes private local or NAS paths. Resolves the three-tier archive root dynamically:
  1. --archive-root CLI flag
  2. SCIENCE_VIDEO_ARCHIVE_ROOT environment variable
  3. <skill_root>/config/video-storage.local.json ("archive_root", plus optional
     "review_dir", "release_candidate_dir", "archive_dir" overrides)

Three-tier directory layout under <archive_root>:
  - review-pending/<slug>/     : Completed G5 episodes awaiting creator review (待评审)
  - release-candidate/<slug>/  : Creator-approved episodes ready to publish (待发布)
  - archive/<slug>/            : Publication-confirmed episodes (已发布)
  - 已制作科普选题索引.md       : Made-topics index (kept in sync automatically)

Four standardized dual-format (.json + .md) manifest artifacts:
  1. topic-decision.json / topic-decision.md        (Topic Selection & Hook Lab manifest)
  2. delivery-manifest.json / delivery-manifest.md  (Post-G5 Review & Delivery manifest)
  3. publish_kit/publish-manifest.json / .md        (Release & Platform Copy manifest)
  4. archive-manifest.json / archive-manifest.md    (Confirmed Publication Archive receipt)

Subcommands:
  status          Show resolved directories, queue counts, and index sync state
  topic-outline   Check each proposed question before showing an outline or pitch
  topic-manifest  Emit standardized Topic Decision Manifest (.json + .md)
  stage           Package finished episode into review-pending/<slug>/ (or release-candidate / local-only),
                  emitting delivery-manifest + publish-manifest and updating topic index
  approve         Verify SHA-256 and promote review-pending/<slug>/ -> release-candidate/<slug>/
  archive         Verify SHA-256 and move release-candidate/<slug>/ -> archive/<slug>/,
                  emitting archive-manifest (.json + .md) and updating topic index
  inspect         Read-only SHA-256 & structure check of any episode folder across tiers

Safety:
  Managed writes require --yes for the authorized operation. Without it return
  confirmation_required and exit 2. A dry run or local-only bundle never transfers to NAS.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, nullcontext
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata
from typing import Any, Iterator, NamedTuple
from uuid import uuid4

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import evidence_scope
import topic_index  # noqa: E402
from title_wording import title_subject_for, title_wording_issue
from topic_selection_guard import meaningful, series_check_issue

SCHEMA_VERSION = 1
DIRECT_GATE = "creator_accepted_direct"
TIER_NAMES = ("review-pending", "release-candidate", "archive")
TIER_LABELS_ZH = {
    "review-pending": "待评审",
    "release-candidate": "待发布",
    "archive": "已发布",
}
TIER_STAGE_KEYS = {
    "review-pending": "pending_review",
    "release-candidate": "release_candidate",
    "archive": "archived",
}
OS_METADATA_NAMES = {"thumbs.db", ".ds_store", "desktop.ini", "@eadir", "#recycle"}
MEDIA_EXTS = {".mp4", ".mov", ".mkv"}
COVER_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
QA_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".json", ".md", ".txt", ".mp4"}
CAPTION_EXTS = {".srt", ".ass", ".vtt"}
SCRIPT_EXTS = {".md", ".txt", ".json"}
AUDIO_EXTS = {".wav", ".flac", ".m4a", ".mp3", ".json"}
MANIFEST_FILENAMES = {
    "topic_decision": ("topic-decision.json", "topic-decision.md"),
    "delivery_manifest": ("delivery-manifest.json", "delivery-manifest.md"),
    "publish_manifest": ("publish-manifest.json", "publish-manifest.md"),
    "archive_manifest": ("archive-manifest.json", "archive-manifest.md"),
}
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,120}$")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today_local() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def is_os_metadata(path: Path) -> bool:
    name = path.name.lower()
    return name in OS_METADATA_NAMES or name.startswith("._")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_slug(slug: str) -> str:
    s = (slug or "").strip()
    if not s or not SLUG_RE.fullmatch(s) or ".." in s or "/" in s or "\\" in s:
        raise ValueError(f"Invalid episode slug {slug!r}; expected safe ASCII identifier such as YYYYMMDD-topic-slug")
    return s


def resolve_storage(
    archive_root: str | Path | None = None,
    config_path: str | Path | None = None,
) -> dict[str, Path]:
    """Use the same tier paths for delivery, inventory and duplicate checks."""
    return topic_index.resolve_storage(archive_root=archive_root, config_path=config_path)


def probe_video_stream(path: Path) -> dict[str, Any] | None:
    """Return compact ffprobe video metadata when ffprobe is available, else None."""
    if not shutil.which("ffprobe") or path.suffix.lower() not in MEDIA_EXTS or not path.is_file():
        return None
    try:
        proc = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=width,height,r_frame_rate,avg_frame_rate,codec_name:format=duration",
                "-of", "json", str(path),
            ],
            capture_output=True, text=True, timeout=20, check=True,
        )
        data = json.loads(proc.stdout)
        stream = (data.get("streams") or [{}])[0]
        fmt = data.get("format") or {}
        dur = float(fmt["duration"]) if fmt.get("duration") else None
        return {
            "width": stream.get("width"),
            "height": stream.get("height"),
            "r_frame_rate": stream.get("r_frame_rate"),
            "codec": stream.get("codec_name"),
            "duration_s": round(dur, 3) if dur is not None else None,
        }
    except Exception:
        return None


def copy_file_verified(src: Path, dst: Path, *, record_sha256: str | None = None) -> dict[str, Any]:
    """SMB-safe atomic copy via temp sibling with read-back size & SHA-256 verification."""
    if not src.is_file():
        raise FileNotFoundError(f"Missing source file: {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    src_size = src.stat().st_size
    # Write exactly the bytes screened for privacy. Detect replacement before a destination write.
    record = src.read_bytes() if record_sha256 is not None else None
    src_hash = hashlib.sha256(record).hexdigest() if record is not None else sha256_file(src)
    if record_sha256 is not None and src_hash != record_sha256:
        raise _PrivateRecord()
    tmp = dst.parent / f".{dst.name}.{os.getpid()}.part"
    try:
        if record is None:
            shutil.copy2(src, tmp)
        else:
            tmp.write_bytes(record)
        dst_size = tmp.stat().st_size
        dst_hash = sha256_file(tmp)
        if dst_size != src_size or dst_hash != src_hash:
            raise IOError(f"Verification mismatch copying {src.name}: src={src_hash} dst={dst_hash}")
        os.replace(tmp, dst)
    except BaseException:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        raise
    return {"bytes": dst_size, "sha256": dst_hash}


def write_json_atomic(path: Path, payload: dict[str, Any]) -> dict[str, Any]:
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    topic_index.write_text_atomic(path, text)
    return {"bytes": path.stat().st_size, "sha256": sha256_file(path)}


def write_md_atomic(path: Path, text: str) -> dict[str, Any]:
    content = text if text.endswith("\n") else text + "\n"
    topic_index.write_text_atomic(path, content)
    return {"bytes": path.stat().st_size, "sha256": sha256_file(path)}


def _classify_cover_ratio(path: Path) -> str:
    n = path.stem.lower()
    if "3x4" in n or "3_4" in n or "vertical" in n:
        return "3:4"
    if "4x3" in n or "4_3" in n or "xhs" in n or "xiaohongshu" in n:
        return "4:3"
    if "16x9" in n or "16_9" in n:
        return "16:9"
    if "1x1" in n or "1_1" in n or "square" in n:
        return "1:1"
    return "unspecified"


class _NotReviewed(ValueError):
    """No final receipt: a pending or local bundle may still be staged."""


def _reviewed_cover_hashes(packet: dict[str, Any]) -> dict[str, Any]:
    """Do not revive leftover hashes for ratios outside the actual G5 review scope."""
    from task_scope import cover_keys

    qa = packet.get("qa")
    hashes = qa.get("reviewed_sha256") if isinstance(qa, dict) else None
    return {k: hashes.get(k) for k in cover_keys(packet)} if isinstance(hashes, dict) else {}


def _reviewed_cover_ratio(cover: Path, digest: str, hashes: dict[str, Any]) -> str:
    """A filename hint must agree with the review; a neutral name can use an unambiguous hash."""
    ratio = _classify_cover_ratio(cover)
    if ratio == "unspecified":
        matches = [r for r in ("3:4", "4:3")
                   if hashes.get("cover_" + r.replace(":", "_")) == digest]
        if len(matches) == 1:
            return matches[0]
    return ratio


def _cover_exceptions(covers: list[Path], hashes: dict[str, Any],
                      receipts: dict[str, list[tuple[str, dict[str, Any]]]], *,
                      force: bool, defer: bool = False) -> list[dict[str, str]]:
    """Use the primary master's reviewed cover and only the receipts for that exact export."""
    if not covers:
        return []
    policy = json.loads((SCRIPT_DIR.parent / "config/production-policy.json").read_text(encoding="utf-8"))
    spec = policy["cover_typography"]
    overrides = []
    for cover in covers:
        digest = sha256_file(cover)
        ratio = _reviewed_cover_ratio(cover, digest, hashes)
        key = "cover_" + ratio.replace(":", "_")
        if ratio == "unspecified" or hashes.get(key) != digest:
            raise ValueError(f"{cover.name} does not match reviewed_sha256.{key} for the publish master")
        matches = []
        for name, receipt in receipts.get(key, []):
            files = receipt.get("files")
            export = files.get("export") if isinstance(files, dict) else None
            if not isinstance(export, dict) or export.get("sha256") != digest:
                continue
            evidence_scope.formal(receipt)
            typography = receipt.get("typography")
            palette = typography.get("palette") if isinstance(typography, dict) else None
            if not isinstance(palette, str) or not palette.strip():
                raise ValueError(f"Missing cover palette in {name} for {cover.name}")
            matches.append((name, palette))
        if not matches:
            raise ValueError(f"No matching {key} composition receipt for {cover.name}; verify export SHA-256")
        if len({palette for _, palette in matches}) > 1:
            raise ValueError(f"Conflicting {key} palettes for {cover.name}; reissue the composition receipt")
        palette = matches[0][1]
        if not spec.get("require_explicit_light_override") or palette in spec["series_allowed_palettes"]:
            continue
        if not (force or defer) or palette not in spec.get("light_override_palettes", []):
            raise ValueError(f"Refusing {key} palette {palette!r} for {cover.name}; re-compose a dark cover "
                             "or pass --force only for an explicitly authorized light palette")
        for name, _ in matches:
            overrides.append({"scope": "light_cover_palette", "receipt": f"qa/{name}",
                              "ratio": key, "palette": palette})
    return overrides


def _strict_json(raw: bytes) -> Any:
    """Reject ambiguous objects and non-finite numbers at any depth in manifests and QA evidence."""
    def unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate JSON key")
        return obj

    def reject_constant(token: str) -> None:
        raise ValueError(f"invalid JSON literal {token}")

    def finite_float(token: str) -> float:
        value = float(token)
        if not math.isfinite(value):
            raise ValueError("non-finite JSON number")
        return value

    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys,
                      parse_constant=reject_constant, parse_float=finite_float)


class _InvalidSource(ValueError):
    """Private input failures cannot be quarantined as pending creator exceptions."""


class _InvalidQAJSON(_InvalidSource):
    """An unreadable evidence record is not a well-formed, negative gate result."""


def _qa_documents(qa_files: list[Path]) -> list[tuple[Path, dict[str, Any]]]:
    # Parse the whole set before trusting even the kind or stage of a receipt.
    documents = []
    for qf in sorted(qa_files, key=lambda p: p.name):
        if qf.suffix.lower() == ".json":
            try:
                data = _strict_json(qf.read_bytes())
            except (OSError, ValueError, RecursionError) as exc:
                raise _InvalidQAJSON(f"Unreadable QA JSON: {qf.name}: {exc}") from exc
            if isinstance(data, dict):
                documents.append((qf, data))
    return documents


def _uses_local_recheck(checks) -> bool:
    return any("local_recheck" in checks.record("gates." + gate) for gate in ("G2", "G5"))


def _validate_release_candidate_qa(
    qa_files: list[Path], *, episodes: list[Path] | None = None,
    masters: list[Path] | None = None, force: bool = False, covers: list[Path] | None = None,
    voice_indexes: dict[str, list] | None = None, packaged: bool = False,
    source_checks: dict[str, str] | None = None, defer: bool = False,
) -> list[dict[str, str]]:
    """Require distinct reviewed packets and masters. Return only exceptions actually needed."""
    from check_episode import validation_resources

    receipts: list[tuple[datetime, str, dict[str, Any]]] = []
    cover_receipts: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for qf, data in _qa_documents(qa_files):
        if data.get("kind") == "local_check_receipt" and data.get("stage") in ("G5", "delivery", "publish_ready"):
            try:
                stamp = datetime.fromisoformat(str(data.get("completed_at")))
                if stamp.tzinfo is None:
                    raise ValueError("missing time zone")
            except ValueError as exc:
                raise ValueError(f"Invalid completed_at in {qf.name}") from exc
            binding = data.get("episode")
            if not isinstance(binding, dict) or not re.fullmatch(r"[0-9a-f]{64}", str(binding.get("sha256") or "")):
                raise ValueError(f"Invalid episode SHA-256 in {qf.name}")
            receipts.append((stamp, qf.name, data))
        elif data.get("tool") == "scripts/compose_cover.py" and isinstance(data.get("ratio_key"), str):
            cover_receipts.setdefault(data["ratio_key"], []).append((qf.name, data))

    if not receipts:
        raise _NotReviewed("Missing G5/delivery local_check_receipt; run check_episode.py --stage G5 --report")
    if not episodes or not masters or len(episodes) != len(masters):
        raise ValueError("Each --master needs its own --episode-json and matching G5 receipt")
    rules = validation_resources()
    packet_paths: set[Path] = set()
    packet_hashes: set[str] = set()
    master_hashes: set[str] = set()
    primary_hashes = {}
    for packet, master in zip(episodes, masters):
        raw = packet.read_bytes()
        episode_hash = hashlib.sha256(raw).hexdigest()
        canonical = packet.resolve()
        if canonical in packet_paths or episode_hash in packet_hashes:
            raise ValueError(f"Duplicate --episode-json: {packet.name}; each master needs a distinct packet")
        packet_paths.add(canonical)
        packet_hashes.add(episode_hash)
        episode = evidence_scope.parse(raw)
        evidence_scope.formal(evidence_scope.episode_claims(episode))
        if (not isinstance(episode, dict) or not isinstance(episode.get("episode_id"), str)
                or not episode["episode_id"].strip()):
            raise ValueError(f"Missing episode_id in {packet.name}")
        # Reconcile any later local corrections before staging. Never package the private index.
        from feedback_guard import reconcile_sources
        from stage_checks import Checks
        intake = Checks(episode, packet.parent)
        try:
            reconcile_sources(intake, intake.qa.get("feedback", []))
        except (OSError, ValueError) as exc:
            raise _InvalidSource(f"Cannot verify feedback sources for {packet.name}") from exc
        if intake.errors:
            raise _InvalidSource("Outstanding feedback source mismatch in " + packet.name)
        try:
            video = episode["deliverables"]["video"]
            reviewed = episode["qa"]["reviewed_sha256"]["video"]
        except (KeyError, TypeError) as exc:
            raise ValueError(f"Missing reviewed video binding in {packet.name}") from exc
        if not isinstance(video, str) or not video.strip() or not master.stat().st_size or reviewed != sha256_file(master):
            raise ValueError(f"Reviewed video does not match master {master.name}")
        if reviewed in master_hashes:
            raise ValueError(f"Duplicate master content: {master.name}; aliases are not distinct versions")
        master_hashes.add(reviewed)
        if len(master_hashes) == 1:  # publish_manifest.landscape_master is always masters[0].
            primary_hashes = _reviewed_cover_hashes(episode)

        current = [(t, name, r) for t, name, r in receipts
                   if r["episode"]["sha256"] == episode_hash]
        if not current:
            raise ValueError(f"No G5 receipt for current {packet.name} SHA-256")
        # An unrelated packet or a lexically later filename cannot clear a blocker.
        latest = max(t for t, _, _ in current)
        indexes = []
        stored_master = False
        for stamp, name, record in current:
            if stamp != latest:
                continue
            evidence_scope.formal(record)
            if (type(record.get("schema_version")) is not int or record["schema_version"] != 1
                    or record.get("result") != "local_checks_pass" or record.get("errors") != []
                    or type(record.get("exit_code")) is not int or record["exit_code"] != 0):
                raise ValueError(f"Latest G5/delivery receipt {name} does not explicitly pass local checks")
            if record.get("validation_resources") != rules:
                raise ValueError(f"Stale or missing checker resources in {name}; rerun check_episode.py")
            if "stored_video" in record:
                stored_master = True
                stored = record["stored_video"]
                if not isinstance(stored, dict) or stored.get("episode_file") != video or stored.get("sha256") != reviewed:
                    raise ValueError(f"Wrong stored video binding in {name}")
            indexes.append(record.get("voice_sources"))
        if _uses_local_recheck(intake):
            # Persist only an input binding. Never resolve private paths from a relocated bundle.
            binding = hashlib.sha256(json.dumps([episode_hash, reviewed, rules], sort_keys=True,
                                                separators=(",", ":")).encode()).hexdigest()
            if packaged:
                if (source_checks or {}).get(packet.name) != binding:
                    raise _InvalidSource(f"Missing or stale local source check for {packet.name}. Restage from source")
            else:
                from check_episode import check
                from video_storage import StoredVideo, file_identity
                try:
                    bound = StoredVideo(video, master, reviewed, file_identity(master)) if stored_master else None
                    errors, _ = check(episode, packet.parent, "G5", stored_video=bound)
                    if errors or (bound and not bound.unchanged()):
                        raise ValueError(" | ".join(errors or ["master changed"]))
                except (ValueError, OSError) as exc:
                    raise _InvalidSource(f"Current G5 local reuse blocked: {exc}") from exc
                if source_checks is not None:
                    source_checks[packet.name] = binding
        if any(index != indexes[0] for index in indexes):
            raise ValueError(f"Conflicting G5 voice sources for {packet.name}; rerun check_episode.py")
        narration = episode.get("narration")
        if not indexes[0] and isinstance(narration, dict) and narration.get("status") == "ready":
            raise ValueError(f"Missing G5 voice sources for {packet.name}; rerun check_episode.py")
        if indexes[0] is not None:
            if not isinstance(indexes[0], list):
                raise ValueError(f"Invalid G5 voice sources for {packet.name}")
            if voice_indexes is not None:
                voice_indexes[packet.name] = indexes[0]

    return _cover_exceptions(covers or [], primary_hashes, cover_receipts, force=force, defer=defer)


def _check_picture_masters(episodes, masters, route, feeds=(), textless=(), qa=(), *, local=False):
    """Return the bytes to pin through the copy, including any picture derivatives."""
    from picture_guard import required, assert_reviewable, declaration, prepare
    from render_gate import obj, seq, validate_receipt
    from stage_checks import Checks
    packets = [evidence_scope.parse(p.read_bytes()) for p in episodes]
    if not packets and not (local and route in ("local_realistic", "google_flow")):
        raise ValueError("stage needs --episode-json for the master, including review-pending")
    if route == "controlled_3d" and not all(required(d) for d in packets):
        raise ValueError("controlled 3D staging needs a bound 3D episode for each master")
    pins, native = {}, []
    for i, data in enumerate(packets):
        assert_reviewable(data, "full")
        if required(data) or declaration(data, "full"):
            if len(episodes) != len(masters):
                raise ValueError("each controlled 3D master needs its own native picture evidence")
            checks = Checks(data, episodes[i].parent)
            ref = obj(data.get("execution")).get("full_receipt")
            receipt = validate_receipt(checks, ref, "full")
            ids = [obj(row).get("id") for row in seq(data.get("shots"))]
            checks.need(ids and receipt.get("shot_ids") == ids, "controlled 3D master must cover all shots")
            digest = obj(receipt.get("output")).get("sha256")
            checks.need(digest == sha256_file(masters[i]), "controlled 3D master differs from guarded full output")
            if checks.errors:
                raise ValueError(" / ".join(checks.errors))
            pins[masters[i]] = digest
            pins[episodes[i]] = sha256_file(episodes[i])
            native.append((checks, ids))
    if not native:
        return pins
    allowed = {pins[m] for m in masters if m in pins}
    for path in textless:
        original = sha256_file(path)
        for checks, ids in native:
            plan = prepare(checks, "full", ids)
            if not plan or checks.errors:
                raise ValueError("unverified textless source")
            try:
                if plan.compare(path):
                    break
            except ValueError:
                continue
        else:
            raise ValueError("textless video does not match any native master")
        pins[path] = original
        allowed.add(original)
    for path in feeds:
        original = sha256_file(path)
        for report in qa:
            if report.suffix.lower() != ".json":
                continue
            try:
                info = evidence_scope.parse(report.read_bytes())
            except (ValueError, OSError):
                continue  # Not a selectable feed receipt.
            if (info.get("tool") == "scripts/feed_package.py" and type(info.get("schema_version")) is int
                    and info["schema_version"] == 2
                    and obj(info.get("source_master")).get("sha256") in allowed
                    and obj(info.get("output")).get("sha256") == original):
                evidence_scope.formal(info)
                pins[path] = original
                pins[report] = sha256_file(report)
                break
        else:
            raise ValueError("controlled 3D feed needs its matching feed_package report and verified source")
    return pins


def _verify_picture_copy(pins, src, info):
    if src in pins and pins[src] != info["sha256"]:
        raise ValueError("picture evidence changed while staging: " + src.name)


def _require_acceptance(value: Any) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("--direct-release requires a nonblank --creator-acceptance")


def _gate_status(qa_files: list[Path], episodes: list[Path], masters: list[Path], *,
                 release: bool, force: bool, covers: list[Path], tracked: dict[str, Path],
                 voice_bindings: dict[str, dict[str, str]],
                 direct: bool = False, packaged: bool = False,
                 source_checks: dict[str, str] | None = None,
                 asserted: str | None = None, bind_inputs: bool = False) -> tuple[str, list[dict[str, str]]]:
    """Apply the same evidence and status assertion to the inputs and the packaged bytes."""
    if direct:
        _qa_documents(qa_files)
        if asserted is not None and asserted != DIRECT_GATE:
            raise ValueError(f"--gate-status cannot override verified state: {DIRECT_GATE}")
        return DIRECT_GATE, []
    if source_checks is None:
        source_checks = {}
    try:
        indexes = {}
        qa_issue = None
        try:
            overrides = _validate_release_candidate_qa(
                qa_files, episodes=episodes, masters=masters, covers=covers, force=release and force,
                voice_indexes=indexes, packaged=packaged, source_checks=source_checks, defer=not release)
        except _InvalidSource:
            raise
        except (ValueError, OSError) as exc:
            # An earlier receipt error must never hide an unchecked local source.
            if not release:
                from stage_checks import Checks
                for packet in episodes:
                    if packet.name not in source_checks and _uses_local_recheck(
                            Checks(evidence_scope.parse(packet.read_bytes()), packet.parent)):
                        raise _InvalidSource(f"Local source check incomplete for {packet.name}: {exc}") from exc
            qa_issue = exc
        # Resolve every master's sources even for pending bundles needing a creator exception.
        voice_exceptions = []
        unresolved, resolved = set(), set()
        for packet in episodes:
            if _validate_release_candidate_voice(packet, tracked=tracked, binding=voice_bindings.get(packet.name),
                                                 bind_inputs=bind_inputs, inventory=indexes.get(packet.name),
                                                 unresolved=unresolved, resolved=resolved):
                voice_exceptions.append({"scope": "non_clone_mandarin", "packet": f"materials/records/{packet.name}"})
        if qa_issue is not None:
            raise qa_issue
        # Identical basenames are legitimate when bound to another exact source.
        if unresolved - resolved:
            raise ValueError(f"Unbound voice source: {min(unresolved - resolved)}; include its exact directory")
        if voice_exceptions and release and not force:
            raise ValueError(
                "Refusing promotion to release-candidate: Mandarin episode uses non-clone voice without explicit "
                "creator voice_override authorization. Use the configured IndexTTS or Qwen3 clone "
                "or pass --force only for an explicitly authorized exception."
            )
        overrides.extend(voice_exceptions)
        # A blocked draft can request precisely these scopes only after all checks above pass.
        status = "blocked" if overrides and not release else "local_checks_pass"
    except (ValueError, OSError) as exc:
        if release or isinstance(exc, _InvalidSource):
            raise
        status = "unverified" if isinstance(exc, _NotReviewed) else "blocked"
        overrides = []
    if asserted is not None and asserted != status:
        raise ValueError(f"--gate-status cannot override verified state: {status}")
    return status, overrides


_VOICE_GROUPS = ("qa", "materials/records", "materials/audio", "materials/script")


def _voice_destination(root: Path, rel: Path, planned: dict[str, Path]) -> str | None:
    """Resolve a source on its own filesystem; never infer identity from a folded name."""
    source = root / rel
    try:
        if not source.resolve().is_relative_to(root):
            raise ValueError(f"Voice record outside the episode: {rel}")
        candidates = [(dest, path) for dest, path in planned.items()
                      if path.is_relative_to(root)
                      and _target_key(path.relative_to(root).as_posix()) == _target_key(rel.as_posix())]
        if not candidates:
            return None
        matches = [dest for dest, path in candidates if source.is_file()
                   and path.resolve().is_relative_to(root)
                   and path.parent.samefile(source.parent) and path.samefile(source)]
    except RuntimeError as exc:
        raise ValueError(f"Unsafe voice record path: {rel}") from exc
    if len(matches) != 1:
        raise ValueError(f"Ambiguous voice record: {rel}; include its directory only once")
    return matches[0]


def _validate_release_candidate_voice(
    episode_json: Path,
    *,
    tracked: dict[str, Path],
    binding: dict[str, str] | None,
    inventory: list | None,
    unresolved: set[str],
    resolved: set[str],
    bind_inputs: bool = False,
) -> bool:
    """Verify voice evidence for this master; return whether a creator exception is needed."""
    from check_episode import _has_explicit_mandarin_voice_override, _is_creator_clone_record, receipt_voice_source
    from voice_provenance import VOICE_RECORDS, read_voice_source, voice_sources

    ep = evidence_scope.parse(episode_json.read_bytes())
    nar = ep.get("narration")
    if not isinstance(nar, dict) or (nar.get("status") != "ready" and nar.get("voice_type") != "synthetic"):
        return False
    source = receipt_voice_source(ep)

    used, omitted = set(), set()
    destinations = {}
    record = None

    def read(ref):
        """A source may stay out; a shipped child record needs its actual parent."""
        nonlocal record
        name, label, parent = ref["file"], ref["role"], ref["parent"]
        required = label in ("generation_record", "reuse_captions") and not parent
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Missing narration {label}.file")
        rel = Path(name.replace("\\", "/"))
        if (rel.is_absolute() or PureWindowsPath(name).anchor or ".." in rel.parts or "\x00" in name
                or not rel.name or name.endswith(("/", "\\"))
                or (label in VOICE_RECORDS and rel.suffix.lower() != ".json")):
            raise ValueError(f"Invalid {label} path: {name}")
        digest = ref.get("sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"Invalid {label} SHA-256: {name}")

        key = rel.as_posix()
        if bind_inputs:
            # Leave a failed binding blocked through quarantine; promotion must never
            # retry by basename or silently turn an ambiguous match into an omission.
            binding[key] = ""
            dest = _voice_destination(episode_json.parent, rel, tracked)
        elif binding is None:
            # Legacy packages recorded only the standard layout, not arbitrary source paths.
            groups = {".": "materials/records", "records": "materials/records", "audio": "materials/audio",
                      "materials/records": "materials/records", "materials/audio": "materials/audio", "qa": "qa"}
            group = groups.get(rel.parent.as_posix())
            dest = f"{group}/{rel.name}" if group else None
            if dest not in tracked:
                dest = None
        else:
            dest = binding.get(key)

        def eligible(target: str) -> bool:
            folder, _, filename = target.rpartition("/")
            if label == "reuse_captions":
                return folder == "materials/captions" and _target_key(filename) == _target_key(rel.name)
            return folder in _VOICE_GROUPS and _target_key(filename) == _target_key(rel.name)

        # A same-name file can veto an omission, never establish a binding.
        if dest is None and not required:
            unresolved.update(p for p in tracked if eligible(p))
            omitted.add(name)
            if bind_inputs:
                del binding[key]
            return None

        path = tracked.get(dest) if isinstance(dest, str) and eligible(dest) else None
        if path is None or not path.is_file():
            if label == "reuse_captions":
                raise ValueError(f"Missing or misbound reuse_captions: {name}. Include its exact --captions-dir and restage")
            raise ValueError(f"Missing, ambiguous or untracked {label}: {name}; "
                             "include its exact QA, records, script or audio directory once")
        if parent in omitted and (label in VOICE_RECORDS or label == "cloud_evidence"):
            raise ValueError(f"Include {parent} with its {label}: {name}")
        # At stage each spelling must independently pass samefile above. After
        # relocation replay those exact keys, never merging by basename or hash.
        identity = (_target_key(key), digest)
        if destinations.setdefault(dest, identity) != identity:
            raise ValueError(f"Unmatched or ambiguous voice record mapping: {name}")
        if bind_inputs:
            binding[key] = dest
        used.add(key)
        resolved.add(dest)
        body = read_voice_source(path, ref)
        if required and label == "generation_record":
            record = body
        return body

    actual = voice_sources(ep, source, read)
    if inventory is not None:
        # The receipt is in traversal order. An omitted parent can no longer
        # be opened, but its checked child identities must not disappear.
        expected = []
        for row in inventory:
            if (not isinstance(row, dict) or set(row) != {"role", "file", "sha256", "parent"}
                    or not all(isinstance(value, str) for value in row.values())):
                raise ValueError("Invalid G5 voice source entry")
            if row["parent"] in omitted:
                read(row)
            else:
                expected.append(row)
        if expected != actual:
            raise ValueError("G5 voice sources do not match the packaged records")
    if binding and used != binding.keys():
        raise ValueError("Unmatched or ambiguous voice record mapping; restage this episode")
    lang_raw = str(nar.get("language") or "zh-CN").strip().lower()
    return (source == "generation_record" and (lang_raw.startswith("zh") or lang_raw == "chinese")
            and not _has_explicit_mandarin_voice_override(nar, record) and not _is_creator_clone_record(record))


class _PrivateRecord(ValueError):
    def __init__(self):
        # Paths, source text and JSON diagnostics can themselves identify a private input.
        super().__init__("Private or unverified delivery record. Select separate shareable inputs and restage")


def _private_review_inputs(packets, *, live):
    """Follow only active G2/G5 source edges. Never open paths from a relocated packet."""
    from stage_checks import Checks, obj

    hashes, private_dirs, identities = set(), set(), set()
    roots = {path.parent for path in packets}
    pending = [(path, data, ("G2", "G5")) for path, data in packets.items()]
    while pending:
        path, data, gates = pending.pop()
        checks = Checks(data, path.parent)
        if live:
            index = path.parent / "feedback-sources.json"
            if index.is_file():
                identities.add(_entry_id(index, directory=False))
                hashes.add(sha256_file(index))
        for gate in gates:
            local = obj(checks.record("gates." + gate).get("local_recheck"))
            ref = obj(local.get("prior"))
            if not ref:
                continue
            if isinstance(ref.get("sha256"), str):
                hashes.add(ref["sha256"])
            if not live or not isinstance(ref.get("file"), str):
                continue
            prior = checks.file_path(ref["file"])
            if prior is None or not prior.is_file():
                continue  # The live gate rejects missing evidence.
            identities.add(_entry_id(prior, directory=False))
            if prior.parent not in roots:
                private_dirs.add(prior.parent)
            raw = prior.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            hashes.add(digest)
            if digest == ref.get("sha256"):
                # Both source roots have their own private index. Only G5 can descend to G2.
                pending.append((prior, evidence_scope.parse(raw), ("G2",) if gate == "G5" else ()))
    return hashes, private_dirs, identities


def _record_scope(inputs: dict[str, Path], packet_names: set[str], *, live: bool) -> dict[Path, str]:
    """Check all selected roles before copying and again from the portable inventory."""
    pins, packets = {}, {}
    try:
        for rel, path in inputs.items():
            packet = rel in packet_names
            if (path.is_symlink() or _target_key(path.name) == "feedback-sources.json"
                    or (rel.startswith("materials/records/") and not packet
                        and path.suffix.lower() not in (".json", ".md"))):
                raise _PrivateRecord()
            # A renamed JSON document is still a record even in a media or script slot.
            structured = packet or path.suffix.lower() == ".json"
            if not structured and path.suffix.lower() not in (".md", ".txt"):
                with path.open("rb") as stream:
                    head = stream.read(4096).removeprefix(b"\xef\xbb\xbf").lstrip()
                    while not head and (chunk := stream.read(4096)):
                        head = chunk.lstrip()
                if not head.startswith((b"{", b"[")):
                    continue
            raw = path.read_bytes()
            pins[path] = hashlib.sha256(raw).hexdigest()
            if not structured and not raw.removeprefix(b"\xef\xbb\xbf").lstrip().startswith((b"{", b"[")):
                continue
            try:
                data = _strict_json(raw)
            except ValueError:
                if structured:
                    raise _PrivateRecord() from None
                continue  # Ordinary Markdown and script text may start with a bracket.
            if packet:
                if not isinstance(data, dict):
                    raise _PrivateRecord()
                packets[path] = data
            for row in data if isinstance(data, list) else [data]:
                if not isinstance(row, dict):
                    continue
                qa = row.get("qa")
                episode = isinstance(qa, dict) and "deliverables" in row
                source_index = "feedback_sources" in row or (isinstance(qa, dict) and "feedback_sources" in qa)
                if ((source_index and not (packet and episode))
                        or {"feedback_id", "source_ref"} <= row.keys()
                        or row.get("private") is True or row.get("visibility") == "private"
                        or (episode and not packet)):
                    raise _PrivateRecord()
        hashes, private_dirs, identities = _private_review_inputs(packets, live=live)
        for path in inputs.values():
            if (pins.get(path) in hashes or any(path.resolve().is_relative_to(d) for d in private_dirs)
                    or (identities and _entry_id(path, directory=False) in identities)):
                raise _PrivateRecord()
    except (OSError, ValueError, RecursionError, TypeError):
        raise _PrivateRecord() from None
    return pins


def _check_bundle_records(src: Path, manifest: dict[str, Any]) -> None:
    """Only master-bound packets and explicitly selected direct-release history are episode records."""
    direct = manifest.get("direct_release") is True
    names = set() if direct else {row.get("episode_record", "materials/records/episode.json")
                                  for row in manifest["videos"]["masters"]}
    inputs = {}
    for folder, row in _manifest_entries(manifest):
        rel = row["rel_path"]
        path = src / rel
        if not path.resolve().is_relative_to(src.resolve()):
            raise _PrivateRecord()
        if direct and folder == "materials/records" and row.get("historical_episode") is True:
            names.add(rel)
        if path.is_file():  # The inventory and voice checks diagnose absent payloads.
            inputs[rel] = path
    _record_scope(inputs, names, live=False)


def _list_clean_files(directory: Path | None, exts: set[str] | None = None) -> list[Path]:
    if directory is None or not directory.is_dir():
        return []
    out: list[Path] = []
    for p in sorted(directory.iterdir()):
        if not p.is_file() or is_os_metadata(p):
            continue
        if exts and p.suffix.lower() not in exts:
            continue
        out.append(p)
    return out


# ---------------------------------------------------------------------------
# Manifest #1: Topic Decision Manifest (.json + .md)
# ---------------------------------------------------------------------------

def render_topic_decision_md(manifest: dict[str, Any]) -> str:
    pull = manifest.get("audience_pull") or {}
    hook = manifest.get("hook_lab") or {}
    fmt = hook.get("format") or {}
    dup = manifest.get("duplicate_check") or {}
    lines = [
        f"# 选题立项清单（Topic Decision Manifest）— {manifest.get('topic') or manifest.get('slug')}",
        "",
        f"- **清单类型**: `topic_decision` (v{manifest.get('schema_version', SCHEMA_VERSION)})",
        f"- **生成时间 (UTC)**: `{manifest.get('created_at_utc', '')}`",
        f"- **决策结果**: `{manifest.get('decision', 'select')}`",
        f"- **剧集标识 (`slug`)**: `{manifest.get('slug', '')}`",
        f"- **主题对象**: {manifest.get('topic', '')}",
        *([f"- **标题中要写明的对象**　{manifest['title_subject']}"] if manifest.get("title_subject") else []),
        f"- **核心问题 / 标题**: {manifest.get('title', '')}",
        f"- **频道赛道 (`editorial_lane`)**: `{manifest.get('editorial_lane', '')}`",
        f"- **推荐制作路线**: `{manifest.get('recommended_route', '')}`",
        f"- **抖音合集分类**: {manifest.get('collection', '')}",
        f"- **核心机制关键词**: {'、'.join(manifest.get('mechanisms') or [])}",
        f"- **一句话答案与带走收获**: {manifest.get('one_sentence_answer', '')}",
        "",
        "## 1. 查重与竞品对照",
        f"- **选题索引查重 (`topic_index.py check-duplicate`)**: `{dup.get('status', 'pending')}` {dup.get('note', '')}".rstrip(),
        f"- **最强竞品与差异**: {manifest.get('closest_comparison', '')}",
        "",
        *([
        "## 2. 观众拉力与转发设计",
        f"- **生活半径**: {pull.get('relevance_radius', '')}",
        f"- **三层为什么（Viewer Stake）**: {pull.get('viewer_stake_ladder', '')}",
        f"- **时令/节点**: {pull.get('timing_window', 'none')}",
        f"- **主导情绪**: `{pull.get('dominant_emotion', '')}`",
        f"- **Aha 画面**: {pull.get('aha_frame', '')}",
        f"- **一句话复述**: {pull.get('retell_line', '')}",
        f"- **分享动机与转发原话**: `{pull.get('share_motive', '')}` — {pull.get('sharer_line', '')}",
        f"- **搜索词**: {', '.join(pull.get('search_words') or [])}",
        "",
        ] if pull else []),
        *([
        "## 3. 科学依据、叙事框架与 0–5 s Hook Lab",
        f"- **一手依据 (`S1..Sn`)**: {', '.join(manifest.get('primary_sources') or [])}",
        f"- **叙事框架 (`narrative_frame`)**: `{manifest.get('narrative_frame', '')}`",
        f"- **熟悉格式壳 + 不可预测变量 (`hook.format`)**: `{fmt.get('id', '')}` — 熟悉壳：{fmt.get('familiar_shell', '')} / 未知变量：{fmt.get('unpredictable_variable', '')}",
        f"- **前 2 秒信任线索 (`hook.trust_cue`)**: {hook.get('trust_cue', '')}",
        f"- **宿主关系 (`host_relation`)**: `{hook.get('host_relation', '')}`",
        f"- **Frame 0 与首句**: {hook.get('first_frame', '')} ｜ {hook.get('first_line', '')}",
        f"- **~8 s 不剧透观看承诺**: {hook.get('viewing_promise', '')}",
        *([f"- 首个可验证的变化　{hook['first_visible_change']}"] if hook.get('first_visible_change') else []),
        f"- **置顶评论互动引子（不放视频尾部）**: {manifest.get('engagement_seed', '')}",
        "",
        ] if hook or manifest.get("primary_sources") or manifest.get("narrative_frame") or manifest.get("engagement_seed") else []),
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Manifest #2: Delivery / Review Manifest (.json + .md)
# ---------------------------------------------------------------------------

def render_delivery_manifest_md(manifest: dict[str, Any]) -> str:
    slug = manifest["slug"]
    tier = manifest.get("tier", "review-pending")
    tier_zh = TIER_LABELS_ZH.get(tier, tier)
    lines = [
        f"# 视频审核与交付清单（Delivery Manifest）— `{slug}`",
        "",
        f"- **清单类型**: `delivery_manifest` (v{manifest.get('schema_version', SCHEMA_VERSION)})",
        f"- **当前生命周期目录**: `{tier}`（{tier_zh}）",
        f"- **状态 (`stage`)**: `{manifest.get('stage', '')}`",
        f"- **主题对象**: {manifest.get('topic', '')}",
        f"- **视频标题**: {manifest.get('title', '')}",
        f"- **制作路线**: `{manifest.get('production_route', '')}`",
        f"- **合集分类**: {manifest.get('collection', '')}",
        f"- **交付时间 (UTC)**: `{manifest.get('staged_at_utc', '')}`",
    ]
    if manifest.get("approved_at_utc"):
        lines.append(f"- **审核通过时间 (UTC)**: `{manifest['approved_at_utc']}`")
    lines += [
        f"- **存放路径**: `{manifest.get('destination_dir', '')}`",
        "",
        "## 1. 成片与衍生文件（含 SHA-256）",
        "",
        "| 角色 | 相对路径 | 规格 | 大小 (MB) | SHA-256（前 16 位） |",
        "| --- | --- | --- | --- | --- |",
    ]
    for group_label, key in (
        ("16:9 成品主视频", "masters"),
        ("9:16 竖屏成片", "feed_packages"),
        ("16:9 无字幕母版", "textless_masters"),
    ):
        for item in manifest.get("videos", {}).get(key, []):
            probe = item.get("probe") or {}
            spec = f"{probe.get('width', '?')}×{probe.get('height', '?')} @ {probe.get('r_frame_rate', '?')} ({probe.get('duration_s', '?')}s)" if probe else "—"
            mb = f"{item['bytes'] / (1024 * 1024):.2f}"
            lines.append(f"| {group_label} | `{item['rel_path']}` | {spec} | {mb} | `{item['sha256'][:16]}` |")

    lines += [
        "",
        "## 2. 封面与发布包 (`publish_kit/`)",
        "",
        "| 类型 | 相对路径 | 大小 (KB) | SHA-256（前 16 位） |",
        "| --- | --- | --- | --- |",
    ]
    for c in manifest.get("publish_kit", {}).get("covers", []):
        kb = f"{c['bytes'] / 1024:.1f}"
        lines.append(f"| 封面 ({c.get('ratio', '?')}) | `{c['rel_path']}` | {kb} | `{c['sha256'][:16]}` |")
    for extra in manifest.get("publish_kit", {}).get("files", []):
        kb = f"{extra['bytes'] / 1024:.1f}"
        lines.append(f"| 发布文档 | `{extra['rel_path']}` | {kb} | `{extra['sha256'][:16]}` |")

    qa_files = manifest.get("qa_files") or []
    mats = manifest.get("materials") or {}
    lines += [
        "",
        "## 3. QA 证据与归档素材统计",
        f"- **`qa/` 证据文件数**: {len(qa_files)}",
        f"- **`materials/script/`**: {len(mats.get('script', []))} 个",
        f"- **`materials/captions/`**: {len(mats.get('captions', []))} 个",
        f"- **`materials/records/`**: {len(mats.get('records', []))} 个",
        f"- **`materials/audio/`**: {len(mats.get('audio', []))} 个",
        "",
        "## 4. 审核门禁状态（实测指标与人工观听分开记录）",
    ]
    qa_sum = manifest.get("qa_summary") or {}
    override = qa_sum.get("creator_override")
    if manifest.get("direct_release") is True:
        lines += [
            "- direct_release: true",
            f"- creator_acceptance: {manifest['creator_acceptance']}",
            f"- gate_status: {qa_sum['gate_status']}（成片直发，未执行 G1–G5 生产检查）",
        ]
    else:
        lines.append(f"- **G1–G5 本地检查**: `{qa_sum.get('gate_status', 'unverified')}`")
    lines += [
        f"- **创作者授权例外**: `{json.dumps(override, ensure_ascii=False) if override else '无'}`",
        f"- **0–5 s 冷测 (`opening_hook`)**: `{qa_sum.get('opening_hook_status', 'see_qa_dir')}`",
        f"- **成片听音核验（可选双设备复听）**: `{qa_sum.get('dual_listening_status', 'see_qa_dir')}`",
        f"- **待确认 / 备注**: {manifest.get('notes', '无') or '无'}",
        "",
        "## 5. 下一步标准命令",
    ]
    if tier == "review-pending":
        lines.append(f"- 审核通过转入待发布：`python -X utf8 scripts/deliver_episode.py approve --slug {slug} --yes`")
    elif tier == "release-candidate":
        if manifest.get("direct_release") is True:
            lines.append(f"- 发布确认后转入已发布归档：`python -X utf8 scripts/deliver_episode.py archive --slug {slug} --platforms <已确认平台> --confirmation-basis <确认依据> --yes`")
        else:
            lines.append(f"- 发布确认后转入已发布归档：`python -X utf8 scripts/deliver_episode.py archive --slug {slug} --platforms douyin --yes`")
    lines.append(f"- 校验完整性：`python -X utf8 scripts/deliver_episode.py inspect --slug {slug} --tier {tier}`")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Manifest #3: Publish-Kit Manifest (publish_kit/publish-manifest.json + .md)
# ---------------------------------------------------------------------------

def render_publish_manifest_md(manifest: dict[str, Any]) -> str:
    slug = manifest["slug"]
    copy_blk = manifest.get("public_copy") or {}
    spoiler_check = copy_blk.get("lines_1_2_non_spoiling")
    tags = manifest.get("creative_tags") or {}
    platforms = manifest.get("platforms") or {}
    dy = platforms.get("douyin_composer_group") or {}
    xhs = platforms.get("xiaohongshu") or {}
    yt = platforms.get("youtube") or {}
    audience = yt.get("made_for_kids")
    if not isinstance(audience, bool):
        audience = "待核实"
    lines = [
        f"# 发布包清单（Publish-Kit Manifest）— `{slug}`",
        "",
        f"- **清单类型**: `publish_manifest` (v{manifest.get('schema_version', SCHEMA_VERSION)})",
        f"- **剧集标识 (`slug`)**: `{slug}`",
        f"- **语言版本**: `{manifest.get('language', 'zh')}`",
        f"- **生成时间 (UTC)**: `{manifest.get('created_at_utc', '')}`",
        "",
        "## 1. 平台视频与封面绑定",
        f"- **横屏 16:9 主成片（小红书 / YouTube / 归档）**: `{manifest.get('landscape_master', {}).get('rel_path', '')}` ｜ SHA-256: `{str(manifest.get('landscape_master', {}).get('sha256', ''))[:16]}`",
        f"- **竖屏 9:16 信息流版（抖音系一键同步）**: `{manifest.get('vertical_feed_video', {}).get('rel_path', '未生成')}` ｜ SHA-256: `{str(manifest.get('vertical_feed_video', {}).get('sha256', ''))[:16]}`",
    ]
    for c in manifest.get("covers") or []:
        lines.append(f"- **封面 ({c.get('ratio', '?')})**: `{c['rel_path']}` ｜ SHA-256: `{c['sha256'][:16]}`")
    lines += [
        "",
        "## 2. 公开文案与防剧透检查",
        f"- **发布标题（`<= 30` 字）**: {copy_blk.get('title', '')}",
        *([f"- **标题中要写明的对象**　{copy_blk['title_subject']}"] if copy_blk.get("title_subject") else []),
        f"- **文案文件**: `{copy_blk.get('copy_file') or '未提供'}`",
        f"- **前两行防剧透检查**: `{spoiler_check if spoiler_check is not None else '未检查'}`",
        f"- **置顶评论草稿（含互动问题 / 转发金句）**: {copy_blk.get('pinned_comment', '')}",
        "",
        "## 3. 创意复盘标签（Creative Tags）",
        f"- `hook.pattern`: `{tags.get('hook_pattern', '')}` ｜ `hook.format`: `{tags.get('hook_format', '')}` ｜ `narrative_frame`: `{tags.get('narrative_frame', '')}`",
        f"- `dominant_emotion`: `{tags.get('dominant_emotion', '')}` ｜ `share_motive`: `{tags.get('share_motive', '')}` ｜ `trust_cue`: `{tags.get('trust_cue', '')}`",
        f"- `search_words`: {', '.join(tags.get('search_words') or [])}",
        "",
        "## 4. 各平台发前核对清单",
        f"- **抖音创作者中心**: 合集=`{dy.get('collection', '')}` ｜ 必选标签=`科普` ｜ 同步=`{', '.join(dy.get('cross_posts') or [])}` ｜ 允许下载=`{dy.get('allow_download', False)}` ｜ AI 声明=`{dy.get('ai_disclosure', True)}`",
        f"- **小红书（Agent 协同发布）** ｜ 16:9 横屏主视频 + 4:3 横屏封面 ｜ 状态=`{xhs.get('status', 'pending')}`",
        f"- **YouTube**: `made_for_kids={audience}` ｜ 状态=`{yt.get('status', 'optional')}`",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Manifest #4: Archive Receipt Manifest (archive-manifest.json + .md)
# ---------------------------------------------------------------------------

def render_archive_manifest_md(manifest: dict[str, Any]) -> str:
    slug = manifest["slug"]
    lines = [
        f"# 已发布归档回执清单（Archive Manifest）— `{slug}`",
        "",
        f"- **清单类型**: `archive_manifest` (v{manifest.get('schema_version', SCHEMA_VERSION)})",
        f"- **剧集标识 (`slug`)**: `{slug}`",
        f"- **归档时间 (UTC)**: `{manifest.get('archived_at_utc', '')}`",
        f"- **确认依据**: `{manifest.get('confirmation_basis', '未记录')}`",
        f"- **发布日期**: `{manifest.get('published_date', '')}`",
        f"- **已确认发布平台**: {', '.join(manifest.get('published_platforms') or [])}",
        f"- **源目录**: `{manifest.get('source_dir', '')}`",
        f"- **归档目标目录**: `{manifest.get('destination_dir', '')}`",
        f"- **选题索引同步 (`已制作科普选题索引.md`)**: `{manifest.get('topic_index_sync', {}).get('action', 'pending')}`",
    ]
    work_ids = manifest.get("work_ids") or {}
    if work_ids:
        lines.append(f"- **创作者提供的 G7 作品 ID / 链接**: `{json.dumps(work_ids, ensure_ascii=False)}`")
    lines += [
        "",
        "## 搬迁与 SHA-256 回读校验清单",
        "",
        "| 相对路径 | 大小 (Bytes) | 搬迁前 SHA-256（前 16 位） | 搬迁后 SHA-256（前 16 位） | 校验 |",
        "| --- | ---: | --- | --- | --- |",
    ]
    for row in manifest.get("transferred_files") or []:
        ok = "PASS" if row.get("verified") else "FAIL"
        lines.append(
            f"| `{row['rel_path']}` | {row['bytes']} | `{row['source_sha256'][:16]}` | `{row['destination_sha256'][:16]}` | {ok} |"
        )
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Helpers for metadata extraction & confirmation guard
# ---------------------------------------------------------------------------

def _read_optional_json(path: Path | None) -> dict[str, Any]:
    if path is None or not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _extract_episode_meta(episode_json: Path | None, topic_decision_json: Path | None, *,
                          local_preview: bool = False) -> dict[str, Any]:
    ep = _read_optional_json(episode_json)
    td = _read_optional_json(topic_decision_json)
    ta = ep.get("topic_alignment") if isinstance(ep.get("topic_alignment"), dict) else {}
    opening = ta.get("opening") if isinstance(ta.get("opening"), dict) else {}
    hook = opening.get("hook") if isinstance(opening.get("hook"), dict) else {}
    fmt = hook.get("format") if isinstance(hook.get("format"), dict) else {}
    design = ep.get("design") if isinstance(ep.get("design"), dict) else {}
    topic_blk = ep.get("topic") if isinstance(ep.get("topic"), dict) else {}
    cur_topic = topic_blk.get("current") if isinstance(topic_blk.get("current"), dict) else {}
    pull = td.get("audience_pull") if isinstance(td.get("audience_pull"), dict) else {}

    # The platform preview and release approval bind the primary packet's top-level
    # title. A topic decision can be just a working label, never a release fallback.
    candidates = (ep.get("title"), cur_topic.get("title"), td.get("title") if local_preview else None)
    title = next((value for value in candidates if isinstance(value, str) and value.strip()), "")
    topic_name = td.get("topic") or ep.get("cover_topic") or cur_topic.get("subject") or ""
    collection = td.get("collection") or (ep.get("douyin_collection") or {}).get("title", "") if isinstance(ep.get("douyin_collection"), dict) else (td.get("collection") or "")
    route = design.get("production_route") or td.get("recommended_route") or ""
    raw_mechs = td.get("mechanisms") or []
    if isinstance(raw_mechs, list):
        mechs_str = "、".join(str(m).strip() for m in raw_mechs if str(m).strip())
    else:
        mechs_str = str(raw_mechs or "")
    return {
        "topic": str(topic_name or ""),
        "title_subject": title_subject_for(cur_topic.get("subject") or td.get("topic"),
                                           cur_topic.get("title_subject") or td.get("title_subject")),
        "title": title,
        "mechanisms": mechs_str,
        "collection": str(collection or ""),
        "production_route": str(route or ""),
        "creative_tags": {
            "hook_pattern": str(hook.get("pattern") or (td.get("hook_lab") or {}).get("pattern") or ""),
            "hook_format": str(fmt.get("id") or ((td.get("hook_lab") or {}).get("format") or {}).get("id") or ""),
            "narrative_frame": str(td.get("narrative_frame") or ""),
            "dominant_emotion": str(pull.get("dominant_emotion") or ""),
            "share_motive": str(pull.get("share_motive") or ""),
            "trust_cue": str(hook.get("trust_cue") or (td.get("hook_lab") or {}).get("trust_cue") or ""),
            "search_words": list(pull.get("search_words") or []),
        },
        "pinned_comment": str(td.get("engagement_seed") or ""),
    }


def _confirmation_payload(action: str, slug: str, source_desc: str, target_desc: str) -> dict[str, Any]:
    """Describe only the requested transfer. No destination or publication is inferred."""
    label = {"stage": "生成交付包", "approve": "转入待发布目录", "archive": "归档已确认发布的版本"}[action]
    return {
        "status": "confirmation_required",
        "action": action,
        "slug": slug,
        "source": source_desc,
        "destination": target_desc,
        "native_qa_prompt": {
            "question": f"是否为《{slug}》{label}？目标目录为 {target_desc}",
            "options": ["暂不执行", label],
        },
    }


def _target_key(rel: str) -> str:
    """Use the same conservative, case-insensitive key on Linux, macOS and Windows."""
    return unicodedata.normalize("NFC", rel).casefold()


def _stage_inputs(groups: dict[str, list[Path]]) -> dict[str, Path]:
    """Reserve all generated names and reject cross-role collisions before creating anything."""
    reserved = [*MANIFEST_FILENAMES["delivery_manifest"], *MANIFEST_FILENAMES["archive_manifest"],
                *(f"publish_kit/{name}" for name in MANIFEST_FILENAMES["publish_manifest"]),
                "publish_kit", "materials", "qa"]
    seen = {_target_key(name) for name in reserved}
    inputs = {}
    for folder, files in groups.items():
        for path in files:
            rel = (Path(folder) / path.name).as_posix()
            key = _target_key(rel)
            if key in seen:
                raise ValueError(f"Duplicate package destination: {rel}")
            if not path.is_file():
                raise ValueError(f"Missing package input: {path.name}")
            seen.add(key)
            inputs[rel] = path
    return inputs


def _manifest_entries(manifest: dict[str, Any]) -> Iterator[tuple[str, Any]]:
    """Pair each payload row with the directory assigned to its role by stage."""
    videos = manifest.get("videos", {})
    kit = manifest.get("publish_kit", {})
    materials = manifest.get("materials", {})
    if not all(isinstance(section, dict) for section in (videos, kit, materials)):
        raise ValueError("Invalid delivery manifest inventory")
    groups = [
        *(("", videos.get(key, [])) for key in ("masters", "feed_packages", "textless_masters")),
        *(("publish_kit", kit.get(key, [])) for key in ("covers", "files")),
        ("qa", manifest.get("qa_files", [])),
        *((f"materials/{key}", materials.get(key, [])) for key in ("script", "captions", "records", "audio")),
    ]
    for folder, rows in groups:
        if not isinstance(rows, list):
            raise ValueError(f"Invalid delivery inventory for {folder or 'videos'}")
        for row in rows:
            yield folder, row


def _verify_manifest_files(ep_dir: Path, manifest: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """Verify every file recorded in delivery-manifest.json against disk size and SHA-256."""
    checked: list[dict[str, Any]] = []
    errors: list[str] = []

    seen_rel: set[str] = set()
    for folder, item in _manifest_entries(manifest):
        rel = item.get("rel_path") if isinstance(item, dict) else None
        if (not isinstance(rel, str) or not rel or _target_key(rel) in seen_rel
                or rel.rpartition("/")[0] != folder or rel != rel.rstrip(" .") or "\x00" in rel
                or PureWindowsPath(rel).anchor or PureWindowsPath(rel).as_posix() != rel
                or Path(rel).is_absolute() or Path(rel).as_posix() != rel or ".." in Path(rel).parts
                or not (ep_dir / rel).resolve().is_relative_to(ep_dir.resolve())):
            errors.append(f"invalid or duplicate tracked file: {rel}")
            continue
        expected = item.get("sha256")
        seen_rel.add(_target_key(rel))
        fp = ep_dir / rel
        if not fp.is_file():
            errors.append(f"missing tracked file: {rel}")
            checked.append({"rel_path": rel, "status": "missing", "expected_sha256": expected})
            continue
        actual = sha256_file(fp)
        size = fp.stat().st_size
        size_ok = type(item.get("bytes")) is int and item["bytes"] == size
        if not size_ok:
            errors.append(f"delivery-manifest.json: byte count mismatch on {rel}")
        if actual != expected:
            errors.append(f"sha256 mismatch on {rel}: expected {expected}, got {actual}")
        checked.append({
            "rel_path": rel,
            "bytes": size,
            "expected_sha256": expected,
            "actual_sha256": actual,
            "status": "ok" if size_ok and actual == expected else "mismatch",
        })

    return checked, errors


def _scope_binding(manifest: dict[str, Any], scopes: list[dict[str, str]]) -> dict[str, Any] | None:
    """Bind explicit exceptions to verified input hashes, not to mutable tier or generated manifests."""
    if not scopes:
        return None
    inputs = {
        "slug": manifest["slug"], "videos": manifest["videos"],
        "covers": manifest["publish_kit"]["covers"], "qa_files": manifest["qa_files"],
        "materials": manifest["materials"],
    }
    digest = hashlib.sha256(json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"scopes": scopes, "inputs_sha256": digest}


def _creator_override(manifest: dict[str, Any], scopes: list[dict[str, str]]) -> dict[str, Any] | None:
    binding = _scope_binding(manifest, scopes)
    return {"authorization": "explicit_creator_approval_via_--force", **binding} if binding else None


def _xiaohongshu_status(covers: list[dict[str, Any]], gate_status: str) -> str:
    if not any(c.get("ratio") == "4:3" for c in covers):
        return "needs_4_3_cover"
    if gate_status == DIRECT_GATE:
        return DIRECT_GATE
    return "ready_for_agent_submission" if gate_status == "local_checks_pass" else "needs_qa"


def _write_publish_pair(directory: Path, publish: dict[str, Any]) -> list[dict[str, Any]]:
    pj, pm = (f"publish_kit/{name}" for name in MANIFEST_FILENAMES["publish_manifest"])
    return [
        {"rel_path": pj, **write_json_atomic(directory / pj, publish)},
        {"rel_path": pm, **write_md_atomic(directory / pm, render_publish_manifest_md(publish))},
    ]


def _bundle_files(root: Path) -> Iterator[Path]:
    """Enumerate actual directory entries without following links or OS metadata."""
    for path in root.iterdir():
        if is_os_metadata(path):
            continue
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            raise ValueError(f"Unsupported package link: {path.name}")
        if path.is_dir():
            yield from _bundle_files(path)
        elif path.is_file():
            yield path
        else:
            raise ValueError(f"Unsupported package entry: {path.name}")


def _checked_package_inventory(src: Path, checked: list[dict[str, Any]], *, archived: bool = False) -> list[str]:
    """Only the generated top-level manifest pairs sit outside the hashed payload."""
    expected = {row["rel_path"] for row in checked}
    expected.update(MANIFEST_FILENAMES["delivery_manifest"])
    if archived:
        expected.update(MANIFEST_FILENAMES["archive_manifest"])
    # Never fold actual entries: a second spelling cannot borrow another file's binding.
    actual = {path.relative_to(src).as_posix() for path in _bundle_files(src)}
    if extra := actual - expected:
        rel = min(extra)
        if "/" not in rel and Path(rel).suffix.lower() in MEDIA_EXTS:
            raise ValueError(f"untracked top-level video file: {rel}")
        raise ValueError(f"Untracked package file: {rel}; restage this episode")
    if missing := expected - actual:
        raise ValueError(f"Missing package file: {min(missing)}; restage this episode")
    return sorted(actual)


def _validate_staged_release(src: Path, manifest: dict[str, Any], *, force: bool,
                             promoting: bool = False, expected_slug: str | None = None) -> dict[str, Any]:
    """Recheck packaged evidence, not a caller's old gate label or original absolute paths."""
    slug = expected_slug or src.name
    if manifest.get("slug") != slug or manifest.get("manifest_type") != "delivery_manifest":
        raise ValueError("Current episode delivery manifest required")
    _check_bundle_records(src, manifest)
    direct = manifest.get("direct_release") is True
    if direct:
        _require_acceptance(manifest.get("creator_acceptance"))
        if promoting or manifest.get("tier") not in ("release-candidate", "archive"):
            raise ValueError("Direct release cannot promote a review draft")
        if not manifest.get("videos", {}).get("masters"):
            raise ValueError("Missing direct release master")
    elif "creator_acceptance" in manifest:
        raise ValueError("Unexpected creator acceptance without direct release")
    records = {r["rel_path"] for r in (manifest.get("materials") or {}).get("records", [])}
    masters, episodes = [], []
    voice_bindings = {}
    source_checks = {}
    for row in (manifest.get("videos") or {}).get("masters", []):
        rel = row["rel_path"]
        if direct:
            if "episode_record" in row or "generation_records" in row:
                raise ValueError("Direct release cannot claim production bindings")
            masters.append(src / rel)
            continue
        packet = row.get("episode_record", "materials/records/episode.json")
        if (Path(rel).name != rel or not isinstance(packet, str) or packet not in records
                or Path(packet).parent != Path("materials/records")):
            raise ValueError("Master and episode packet must be tracked in this bundle")
        masters.append(src / rel)
        episodes.append(src / packet)
        if "local_source_sha256" in row:
            source_checks[Path(packet).name] = row["local_source_sha256"]
        if "generation_records" in row:
            if not isinstance(row["generation_records"], dict):
                raise ValueError(f"Invalid generation_record binding for {packet}")
            voice_bindings[Path(packet).name] = row["generation_records"]
    tracked = {r["rel_path"] for r in manifest.get("qa_files", [])}
    qa_files = [src / row["rel_path"] for row in manifest.get("qa_files", [])]
    summary = manifest.get("qa_summary")
    kit = manifest.get("publish_kit")
    if not isinstance(summary, dict) or not isinstance(kit, dict) or not isinstance(kit.get("covers"), list):
        raise ValueError("Missing QA summary or publish kit; restage this episode")
    primary = _read_optional_json(episodes[0]) if episodes else {}
    hashes = _reviewed_cover_hashes(primary)
    for c in kit["covers"]:
        path = src / c["rel_path"]
        if path.parent != src / "publish_kit" or c.get("ratio") != _reviewed_cover_ratio(path, c["sha256"], hashes):
            raise ValueError(f"Cover path or ratio does not match the reviewed export: {path.name}")
    audio = {r["rel_path"] for r in (manifest.get("materials") or {}).get("audio", [])}
    scripts = {r["rel_path"] for r in (manifest.get("materials") or {}).get("script", [])}
    captions = {r["rel_path"] for r in (manifest.get("materials") or {}).get("captions", [])}
    # Only promotion can grant an exception. Subsequent checks must reproduce it exactly.
    saved = summary.get("creator_override")
    gate, scopes = _gate_status(
        qa_files, episodes, masters, release=True, force=force if promoting else saved is not None, direct=direct, packaged=True,
        source_checks=source_checks, covers=[src / c["rel_path"] for c in kit["covers"]],
        tracked={rel: src / rel for rel in tracked | records | audio | scripts | captions}, voice_bindings=voice_bindings,
    )
    expected = _creator_override(manifest, scopes)
    # Only a quarantined bundle needs a new decision. Never rewrite a false positive
    # or a mismatched publish pair that inspection would already have rejected.
    grant = promoting and summary.get("gate_status") != "local_checks_pass"
    if grant:
        if (summary.get("gate_status") != "blocked" or saved is not None or not force or not scopes
                or summary.get("pending_override") != _scope_binding(manifest, scopes)):
            raise ValueError("No matching pending creator exception. Restage from verified sources")
        del summary["pending_override"]
        summary.update(gate_status=gate, creator_override=expected)
    elif "pending_override" in summary or saved != expected or summary.get("gate_status") != gate:
        raise ValueError("Gate status or creator override does not match the current evidence; restage and review")

    pj, pm = (f"publish_kit/{name}" for name in MANIFEST_FILENAMES["publish_manifest"])
    kit_files = {r["rel_path"] for r in kit.get("files", [])}
    if not {pj, pm}.issubset(kit_files):
        raise ValueError("Both publish manifests must be tracked")
    publish, _ = _read_bundle_manifest(src / "publish_kit", "publish_manifest", slug)
    platforms = publish.get("platforms")
    xhs = platforms.get("xiaohongshu") if isinstance(platforms, dict) else None
    if (publish.get("covers") != kit["covers"] or not isinstance(xhs, dict)
            or publish.get("landscape_master") != manifest["videos"]["masters"][0]
            or publish.get("vertical_feed_video") != (manifest["videos"].get("feed_packages") or [{}])[0]):
        raise ValueError("Publish manifest does not match the staged video or cover bindings")
    copy = publish.get("public_copy")
    if (not isinstance(copy, dict) or copy.get("title") != manifest.get("title")
            or (manifest.get("tier") != "local" and not meaningful(copy.get("title")))):
        raise ValueError("Missing or conflicting release title; restage with the reviewed --title")
    if direct:
        _validate_release_title(copy["title"], copy.get("title_subject"))
    status = _xiaohongshu_status(kit["covers"], gate)
    actual_md = (src / pm).read_text(encoding="utf-8")
    expected_md = render_publish_manifest_md(publish)
    # v1 displayed the allow_download flag under a reversed label. Compare the exact
    # old pair before clearing its prefilled audience claim on a verified transfer.
    yt = platforms.get("youtube") or {}
    legacy = (yt.get("made_for_kids") is False and
              actual_md == expected_md.replace(" ｜ 允许下载=`", " ｜ 禁止下载=`", 1))
    if (not grant and xhs.get("status") != status) or (actual_md != expected_md and not legacy):
        raise ValueError("Publish manifest status or Markdown does not match the verified package")
    if legacy:
        yt["made_for_kids"] = None
    if grant:
        xhs["status"] = status

    # Compare the original pair before normalizing old v1 defaults in memory. The
    # source is never edited. Only a verified transfer writes a regenerated pair.
    copy_paths = kit_files - {pj, pm}
    check = copy.get("lines_1_2_non_spoiling")
    if check is True:
        # Old stage always emitted True, even without a file. It is not proof.
        if not copy_paths:
            if copy.get("copy_file") != "publish_kit/publish_copy.md":
                raise ValueError("First-two-lines check has no publish copy")
            copy["copy_file"] = None
        copy["lines_1_2_non_spoiling"] = None
    elif check is not None and check is not False:
        raise ValueError("Invalid first-two-lines check in publish manifest")
    if len(copy_paths) > 1 or copy.get("copy_file") != next(iter(copy_paths), None):
        raise ValueError("Publish copy must match the tracked copy file")
    return publish


def _read_bundle_manifest(directory: Path, kind: str, slug: str) -> tuple[dict[str, Any], bytes]:
    """A required manifest must identify this episode unambiguously, even in quarantine."""
    path = directory / MANIFEST_FILENAMES[kind][0]

    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Missing or invalid {path.name}; restage legacy packages")
    try:
        raw = path.read_bytes()
        data = _strict_json(raw)
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"Invalid {path.name}: {exc}") from exc
    if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
            or data["schema_version"] != SCHEMA_VERSION or data.get("manifest_type") != kind
            or data.get("slug") != slug):
        raise ValueError(f"{path.name}: wrong schema_version, manifest_type or slug")
    return data, raw


def _check_archive_receipt(directory: Path, manifest: dict[str, Any], checked: list[dict[str, Any]]) -> None:
    """Bind each transfer row to the final bytes, not just the printed digest prefix."""
    aj, am = MANIFEST_FILENAMES["archive_manifest"]
    receipt, _ = _read_bundle_manifest(directory, "archive_manifest", manifest["slug"])
    rows = receipt.get("transferred_files")
    platforms = receipt.get("published_platforms")
    work_ids = receipt.get("work_ids", {})
    sync = receipt.get("topic_index_sync")
    if (receipt.get("source_tier") not in ("release-candidate", "review-pending")
            or receipt.get("confirmation_basis") not in ("creator_confirmed", "authorized_live_check")
            or receipt.get("destination_dir") != manifest.get("destination_dir")
            or not all(isinstance(receipt.get(key), str) and receipt[key] for key in
                       ("source_dir", "destination_dir", "archived_at_utc", "published_date"))
            or not isinstance(platforms, list) or not platforms
            or not all(isinstance(p, str) and p.strip() == p and p for p in platforms)
            or len(set(platforms)) != len(platforms)
            or not isinstance(work_ids, dict) or not set(work_ids) <= set(platforms)
            or not all(isinstance(v, str) and v.strip() for v in work_ids.values())
            or not isinstance(sync, dict) or sync.get("action") not in ("added", "updated")
            or not isinstance(sync.get("index_path"), str) or not sync["index_path"]
            or not isinstance(rows, list)):
        raise ValueError(f"{aj}: invalid archive metadata or transferred_files")

    # The receipt cannot hash itself. Only delivery and publish pairs may be regenerated.
    # Reuse disk read-backs for large payloads; never open a path supplied by the receipt.
    expected = {r["rel_path"]: (r["bytes"], r["actual_sha256"]) for r in checked}
    generated = {f"publish_kit/{name}" for name in MANIFEST_FILENAMES["publish_manifest"]}
    for name in MANIFEST_FILENAMES["delivery_manifest"]:
        path = directory / name
        expected[name] = (path.stat().st_size, sha256_file(path))
        generated.add(name)
    for row in rows:
        rel = row.get("rel_path") if isinstance(row, dict) else None
        if not isinstance(rel, str) or rel not in expected:
            raise ValueError(f"{aj}: unexpected or duplicate transfer row: {rel}")
        size, digest = expected.pop(rel)
        source = row.get("source_sha256")
        regenerated = row.get("regenerated", False)
        if (row.get("verified") is not True or type(row.get("bytes")) is not int or row["bytes"] != size
                or row.get("destination_sha256") != digest):
            raise ValueError(f"{aj}: final verification, byte count or SHA-256 mismatch on {rel}")
        if (not isinstance(source, str) or not re.fullmatch("[0-9a-f]{64}", source)
                or not isinstance(regenerated, bool) or (regenerated and rel not in generated)
                or (not regenerated and source != digest)):
            raise ValueError(f"{aj}: invalid source SHA-256 or regeneration claim on {rel}")
    if expected:
        raise ValueError(f"{aj}: missing transfer row for {min(expected)}")
    if (directory / am).read_bytes() != render_archive_manifest_md(receipt).encode("utf-8"):
        raise ValueError(f"{am} does not match {aj}")


class _DeliveryCheck(NamedTuple):
    manifest: dict[str, Any]
    checked: list[dict[str, Any]]
    errors: list[str]
    raw: bytes
    inventory: list[str]

    def verify_pair(self, directory: Path, tier: str) -> dict[str, str]:
        """Bind the physical source tier and the exact bytes parsed and compared."""
        dj, dm = MANIFEST_FILENAMES["delivery_manifest"]
        if (self.manifest.get("tier") != tier
                or self.manifest.get("stage") != TIER_STAGE_KEYS.get(tier, "local_preview")):
            raise ValueError(f"{dj}: wrong tier or stage")
        markdown = (directory / dm).read_bytes()
        try:
            if markdown != render_delivery_manifest_md(self.manifest).encode("utf-8"):
                raise ValueError(f"{dm} does not match {dj}")
        except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
            raise ValueError(f"Malformed {dj}: {exc}") from exc
        return {dj: hashlib.sha256(self.raw).hexdigest(), dm: hashlib.sha256(markdown).hexdigest()}


def _read_delivery_bundle(directory: Path, tier: str, *,
                          expected_manifest: dict[str, Any] | None = None) -> _DeliveryCheck:
    slug = expected_manifest["slug"] if expected_manifest is not None else directory.name
    manifest, raw = _read_bundle_manifest(directory, "delivery_manifest", slug)
    if expected_manifest is not None and manifest != expected_manifest:
        raise ValueError("Temporary delivery-manifest.json read-back failed")
    checked, errors = _verify_manifest_files(directory, manifest)
    inventory = [] if errors else _checked_package_inventory(directory, checked, archived=tier == "archive")
    return _DeliveryCheck(manifest, checked, errors, raw, inventory)


def _inspect_bundle(directory: Path, tier: str, *,
                    expected_manifest: dict[str, Any] | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Check even quarantined bundles structurally. Reproduce every positive gate claim."""
    checked, errors = [], []
    try:
        check = _read_delivery_bundle(directory, tier, expected_manifest=expected_manifest)
        manifest, checked, errors = check.manifest, check.checked, check.errors
        if not errors:
            summary = manifest.get("qa_summary")
            passed = isinstance(summary, dict) and summary.get("gate_status") == "local_checks_pass"
            if tier in ("release-candidate", "archive") or passed or manifest.get("direct_release") is True:
                _validate_staged_release(directory, manifest, force=False, expected_slug=manifest["slug"])
            else:
                _check_bundle_records(directory, manifest)
                # Quarantine may defer approval, never the structural integrity of evidence.
                _qa_documents([directory / row["rel_path"] for row in manifest.get("qa_files", [])])
            check.verify_pair(directory, tier)
            if tier == "archive":
                _check_archive_receipt(directory, manifest, checked)
    except _PrivateRecord as exc:
        return [], [str(exc)]
    except (KeyError, TypeError, AttributeError, IndexError, OverflowError) as exc:
        errors.append(f"Malformed delivery-manifest.json: {exc}")
    except (OSError, ValueError) as exc:
        errors.append(str(exc))
    return checked, errors


def _check_temporary_bundle(directory: Path, manifest: dict[str, Any]) -> None:
    """Read back the serialized package with the inspection checks before replacing anything."""
    _, errors = _inspect_bundle(directory, manifest["tier"], expected_manifest=manifest)
    if errors:
        raise ValueError("; ".join(errors))


def _entry_stat(path: Path, *, directory: bool) -> os.stat_result:
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(info.st_mode) or not info.st_ino or (hasattr(path, "is_junction") and path.is_junction()):
        raise ValueError(f"Cannot establish a stable package entry identity: {path}")
    return info


def _entry_id(path: Path, *, directory: bool = True) -> tuple[int, int]:
    info = _entry_stat(path, directory=directory)
    return info.st_dev, info.st_ino


def _destination_id(path: Path) -> tuple[int, int] | None:
    try:
        return _entry_id(path)
    except FileNotFoundError:
        return None


def _same_directory(path: Path, identity: tuple[int, int] | None) -> bool:
    """Cleanup and recovery must not infer ownership from a private filename."""
    try:
        return identity is not None and _entry_id(path) == identity
    except (OSError, ValueError):
        return False


class _SourceSnapshot:
    """Bind the verified payload AND both untracked delivery files before promotion mutates the plan."""

    def __init__(self, src: Path, tier: str, check: _DeliveryCheck):
        if check.errors:
            raise ValueError("; ".join(check.errors))
        pair_hashes = check.verify_pair(src, tier)
        self.identity = _entry_id(src)
        self.checked = check.checked
        self.inventory = check.inventory
        self.versions = {rel: self._version(src / rel) for rel in self.inventory}
        self.hashes = {row["rel_path"]: row["actual_sha256"] for row in self.checked}
        # Pin the bytes actually parsed/compared, not a later, possibly different disk read.
        for rel, digest in pair_hashes.items():
            if sha256_file(src / rel) != digest:
                raise ValueError(f"Source changed during verification: {rel}")
            self.hashes[rel] = digest

    @staticmethod
    def _version(path: Path) -> tuple[int, ...]:
        info = _entry_stat(path, directory=False)
        return info.st_size, info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns

    def verify(self, directory: Path) -> None:
        if _entry_id(directory) != self.identity:
            raise ValueError(f"Source directory was replaced: {directory}")
        for rel in _checked_package_inventory(directory, self.checked):
            path = directory / rel
            if self._version(path) != self.versions[rel] or sha256_file(path) != self.hashes[rel]:
                raise ValueError(f"Source changed during transfer: {rel}")
        # A file hashed early in the pass can still change while reading a large video.
        for rel in _checked_package_inventory(directory, self.checked):
            if self._version(directory / rel) != self.versions[rel]:
                raise ValueError(f"Source changed during transfer: {rel}")
        if _entry_id(directory) != self.identity:
            raise ValueError(f"Source directory was replaced: {directory}")


def _copy_bundle(src_dir: Path, tmp_dir: Path, dst_dir: Path, snapshot: _SourceSnapshot,
                 manifest: dict[str, Any], publish: dict[str, Any], tier: str) -> list[dict[str, Any]]:
    """Verify the copy against the source snapshot, then regenerate the destination-specific pairs."""
    transferred: list[dict[str, Any]] = []
    for rel in snapshot.inventory:
        dst_file = tmp_dir / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_dir / rel, dst_file)
        digest = sha256_file(dst_file)
        size = dst_file.stat().st_size
        if size != snapshot.versions[rel][0] or digest != snapshot.hashes[rel]:
            raise OSError(f"Transfer verification failed for {rel}")
        transferred.append({"rel_path": rel, "bytes": size, "source_sha256": digest,
                            "destination_sha256": digest, "verified": True})

    manifest.update(tier=tier, stage=TIER_STAGE_KEYS[tier], destination_dir=str(dst_dir))
    if tier == "release-candidate":
        manifest["approved_at_utc"] = utc_now_iso()
    refreshed = {row["rel_path"]: row for row in _write_publish_pair(tmp_dir, publish)}
    for row in manifest["publish_kit"]["files"]:
        if row["rel_path"] in refreshed:
            row.update(refreshed[row["rel_path"]])
    dj, dm = MANIFEST_FILENAMES["delivery_manifest"]
    refreshed[dj] = write_json_atomic(tmp_dir / dj, manifest)
    refreshed[dm] = write_md_atomic(tmp_dir / dm, render_delivery_manifest_md(manifest))
    for row in transferred:
        if info := refreshed.get(row["rel_path"]):
            row.update(bytes=info["bytes"], destination_sha256=info["sha256"], regenerated=True)
    return transferred


def _rename_no_replace(source: Path, target: Path) -> None:
    """Atomically refuse even an empty target directory; never fall back to POSIX rename."""
    if os.name == "nt":
        os.rename(source, target)  # Windows refuses existing targets.
        return
    try:
        import ctypes
    except ImportError as exc:
        raise OSError("Atomic no-replace rename unavailable") from exc
    libc = ctypes.CDLL(None, use_errno=True)
    src, dst = os.fsencode(source), os.fsencode(target)
    if sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        # AT_FDCWD, RENAME_NOREPLACE
        status = libc.renameat2(-100, src, -100, dst, 1)
    elif sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        status = libc.renamex_np(src, dst, 0x4)  # RENAME_EXCL
    else:
        raise OSError("Atomic no-replace rename unavailable on this system")
    if status:
        code = ctypes.get_errno()
        raise OSError(code, f"Atomic no-replace rename failed: {os.strerror(code)}", str(target))


def _move_reversibly(source: Path, target: Path, rollback: ExitStack, identity: tuple[int, int],
                     *, exclusive: bool = False, parking: bool = False) -> None:
    """Register compensation first: rename can take effect even if the caller observes an error."""
    if _entry_id(source) != identity:
        raise OSError(f"Directory identity changed before rename: {source}")
    if os.path.lexists(target):
        raise FileExistsError(f"Destination appeared during transfer: {target}")
    rename = _rename_no_replace if exclusive else Path.rename
    restore_id = identity

    def restore():
        if not os.path.lexists(target) or _same_directory(source, restore_id):
            return
        if os.path.lexists(source) or _entry_id(target) != restore_id:
            raise OSError(f"Cannot safely restore {source}; check recovery paths")
        rename(target, source)
        if _entry_id(source) != restore_id:
            raise OSError(f"Directory identity changed during recovery: {source}")

    rollback.callback(restore)
    rename(source, target)
    moved = _entry_id(target)
    if moved != identity:
        # Another owner took the official name just before it was parked. Return that
        # observed directory only if the name is still free. Never do this on publication.
        if parking:
            restore_id = moved
        raise OSError(f"Directory identity changed on rename: {target}")


_IndexSnapshot = tuple[tuple[int, int], bytes]


def _index_snapshot(path: Path) -> _IndexSnapshot | None:
    try:
        identity = _entry_id(path, directory=False)
    except FileNotFoundError:
        return None
    data = path.read_bytes()
    if _entry_id(path, directory=False) != identity:
        raise OSError(f"Topic index changed during read: {path}")
    return identity, data


def _prepare_index(index: Path, work: Path, index_fields: dict[str, str]) -> tuple[
        Path, _IndexSnapshot | None, _IndexSnapshot, dict[str, Any]]:
    """Build and verify a private index while holding the real index-writer lock."""
    candidate = work / index.name
    previous = _index_snapshot(index)
    if previous is not None:
        candidate.write_bytes(previous[1])
        # Keep a manual recovery copy for conflicts, not an input to compensation.
        with (work / "previous").open("xb") as backup:
            backup.write(previous[1])
    sync = topic_index.upsert_topic_index(work, **index_fields)
    if sync.get("status") != "ok" or not any(
            row["slug"] == index_fields["slug"] and row["status"] == index_fields["status"]
            for row in topic_index.read_topic_index(candidate)):
        raise OSError("Staged topic index read-back failed")
    expected = _index_snapshot(candidate)
    if expected is None:
        raise OSError("Staged topic index disappeared")
    sync["index_path"] = str(index)
    return candidate, previous, expected, sync


def _restore_index(index: Path, expected: _IndexSnapshot, data: bytes) -> None:
    """Restore exact bytes on the live filesystem, never via a possibly displaced workspace."""
    handle = tempfile.NamedTemporaryFile(dir=index.parent, prefix=".restore-index.", delete=False)
    path = Path(handle.name)
    identity = None
    try:
        with handle:
            info = os.fstat(handle.fileno())
            identity = info.st_dev, info.st_ino
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if _index_snapshot(path) != (identity, data) or _index_snapshot(index) != expected:
            raise OSError("Topic index changed during rollback")
        os.replace(path, index)
        if _index_snapshot(index) != (identity, data):
            raise OSError("Restored topic index read-back failed")
    finally:
        try:
            if identity is not None and _entry_id(path, directory=False) == identity:
                path.unlink()
        except (OSError, ValueError):
            pass


def _install_index(index: Path, candidate: Path, previous: _IndexSnapshot | None, expected: _IndexSnapshot,
                   rollback: ExitStack, recovery: dict[str, str], work_id: tuple[int, int]) -> None:
    """Replace under the real index lock. Roll back only this transaction's own file."""
    if _index_snapshot(index) != previous or _index_snapshot(candidate) != expected:
        raise ValueError("Topic index changed during transfer")

    def restore():
        try:
            current = _index_snapshot(index)
            if current == previous:
                return
            if current != expected:
                raise OSError("Cannot safely restore a changed topic index")
            if previous is None:
                index.unlink()
            else:
                _restore_index(index, expected, previous[1])
        except (OSError, ValueError):
            if _same_directory(candidate.parent, work_id):
                recovery["index_workspace"] = str(candidate.parent)
            raise

    rollback.callback(restore)
    os.replace(candidate, index)
    if _index_snapshot(index) != expected:
        raise OSError("Topic index read-back failed")


def _stage_target(path: Path) -> tuple[int, int, int] | None:
    """Pin absence or directory identity before copying, including a guard against inode reuse."""
    try:
        info = _entry_stat(path, directory=True)
    except FileNotFoundError:
        return None
    return info.st_dev, info.st_ino, info.st_ctime_ns


def _commit_stage(tmp_dir: Path, tmp_id: tuple[int, int], dst_dir: Path, existing: tuple[int, int, int] | None,
                  manifest: dict[str, Any], index: Path | None, index_fields: dict[str, str],
                  recovery: dict[str, str]) -> dict[str, Any]:
    """Compensate observed failures, not power loss or independent writes across volumes."""
    previous_dst = dst_dir.with_name(f".{dst_dir.name}.{uuid4().hex}.previous")
    work = work_id = None
    attempted = False
    sync = {"status": "skipped_local_only"}
    try:
        lock = (topic_index.exclusive_file_lock(index.parent / topic_index.LOCK_FILENAME)
                if index is not None else nullcontext())
        with lock, ExitStack() as rollback:
            if index is not None:
                work = Path(tempfile.mkdtemp(prefix=".topic-index.", dir=index.parent))
                work_id = _entry_id(work)
                candidate, previous, expected, sync = _prepare_index(index, work, index_fields)
            if _stage_target(dst_dir) != existing:
                raise ValueError(f"Destination changed during staging: {dst_dir}")
            if existing is not None:
                _move_reversibly(dst_dir, previous_dst, rollback, existing[:2], exclusive=True, parking=True)
            if index is not None:
                if _entry_id(work) != work_id:
                    raise OSError(f"Topic index workspace changed during staging: {work}")
                _install_index(index, candidate, previous, expected, rollback, recovery, work_id)
            attempted = True
            _move_reversibly(tmp_dir, dst_dir, rollback, tmp_id, exclusive=True)
            _check_temporary_bundle(dst_dir, manifest)
            if index is not None and _index_snapshot(index) != expected:
                raise ValueError("Topic index changed while publishing the stage")
            if _entry_id(dst_dir) != tmp_id:
                raise ValueError(f"Destination changed while publishing: {dst_dir}")
            rollback.pop_all()
        return sync
    finally:
        # Never discard a displaced package, even if its owner changed during the rename.
        if existing is not None and os.path.lexists(previous_dst):
            owner = "previous_destination" if _same_directory(previous_dst, existing[:2]) else "conflicting_backup"
            recovery[owner] = str(previous_dst)
        if attempted and _same_directory(tmp_dir, tmp_id):
            recovery["uncommitted_destination"] = str(tmp_dir)
        if work is not None and "index_workspace" not in recovery and _same_directory(work, work_id):
            shutil.rmtree(work, ignore_errors=True)


def _write_archive_pair(directory: Path, destination: Path, receipt: dict[str, Any]) -> dict[str, str]:
    aj, am = MANIFEST_FILENAMES["archive_manifest"]
    expected_json = (json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    expected_md = render_archive_manifest_md(receipt)
    aj_info = write_json_atomic(directory / aj, receipt)
    am_info = write_md_atomic(directory / am, expected_md)
    if ((directory / aj).read_bytes() != expected_json
            or (directory / am).read_bytes() != expected_md.encode("utf-8")):
        raise ValueError("Temporary archive manifest read-back failed")
    return {"archive_json": str(destination / aj), "archive_json_sha256": aj_info["sha256"],
            "archive_md": str(destination / am), "archive_md_sha256": am_info["sha256"]}


def _transfer_directory_verified(src_dir: Path, dst_dir: Path, *, snapshot: _SourceSnapshot,
                                 manifest: dict[str, Any], publish: dict[str, Any], tier: str,
                                 index: Path, index_fields: dict[str, str], recovery: dict[str, str],
                                 archive: dict[str, Any] | None = None, replace: bool = False) -> dict[str, Any]:
    """Prepare privately, then compensate observed failures under the cooperating index-writer lock.

    This is not a crash-atomic transaction across storage devices. Rename isolates the source
    pathname but cannot revoke open handles, so retain the isolated originals for recovery.
    """
    recovery["source"] = str(src_dir)
    if src_dir.resolve().is_relative_to(dst_dir.resolve()) or dst_dir.resolve().is_relative_to(src_dir.resolve()):
        raise ValueError("Source and destination directories must be disjoint")
    existing = _destination_id(dst_dir)
    if existing is not None and not replace:
        raise FileExistsError(f"Destination already exists (pass --replace to overwrite): {dst_dir}")
    dst_dir.parent.mkdir(parents=True, exist_ok=True)
    token = uuid4().hex
    held = src_dir.with_name(f".{src_dir.name}.{token}.recovery")
    previous_dst = dst_dir.with_name(f".{dst_dir.name}.{token}.previous")
    tmp_dir = dst_dir.with_name(f".{dst_dir.name}.{token}.transfer")
    tmp_dir.mkdir()
    tmp_id = _entry_id(tmp_dir)
    work = None
    work_id = None
    publication_attempted = False
    try:
        rows = _copy_bundle(src_dir, tmp_dir, dst_dir, snapshot, manifest, publish, tier)
        result = {"transferred_count": len(rows), "source_disposition": "retained_for_recovery", "recovery": recovery}
        with topic_index.exclusive_file_lock(index.parent / topic_index.LOCK_FILENAME), ExitStack() as rollback:
            # Stage the upsert on a private copy. Even write-then-raise cannot change the real index.
            work = Path(tempfile.mkdtemp(prefix=".topic-index.", dir=index.parent))
            work_id = _entry_id(work)
            candidate, previous, expected, sync = _prepare_index(index, work, index_fields)
            result["topic_index_sync"] = sync
            if archive is not None:
                archive.update(transferred_files=rows, topic_index_sync={
                    "action": sync["action"], "index_path": str(index)})
                result["manifests"] = _write_archive_pair(tmp_dir, dst_dir, archive)
            _check_temporary_bundle(tmp_dir, manifest)
            snapshot.verify(src_dir)
            _move_reversibly(src_dir, held, rollback, snapshot.identity)
            snapshot.verify(held)
            if os.path.lexists(src_dir):
                raise ValueError(f"Source recreated during transfer: {src_dir}")
            if _destination_id(dst_dir) != existing:
                raise ValueError(f"Destination changed during transfer: {dst_dir}")
            if existing is not None:
                _move_reversibly(dst_dir, previous_dst, rollback, existing)
            if _entry_id(work) != work_id:
                raise OSError(f"Topic index workspace changed during transfer: {work}")
            _install_index(index, candidate, previous, expected, rollback, recovery, work_id)
            publication_attempted = True
            _move_reversibly(tmp_dir, dst_dir, rollback, tmp_id)
            # A late filesystem error or changed candidate must still be compensable.
            _check_temporary_bundle(dst_dir, manifest)
            snapshot.verify(held)
            if os.path.lexists(src_dir) or _index_snapshot(index) != expected:
                raise ValueError("Source or index changed while publishing the destination")
            if _entry_id(dst_dir) != tmp_id:
                raise ValueError(f"Destination changed while publishing: {dst_dir}")
            rollback.pop_all()
        return result
    finally:
        recovery.pop("source", None)
        for path in (held, src_dir, tmp_dir, work):
            if path is not None and _same_directory(path, snapshot.identity):
                recovery["source"] = str(path)
                break
        if _same_directory(previous_dst, existing):
            recovery["previous_destination"] = str(previous_dst)
        if _same_directory(tmp_dir, tmp_id):
            if publication_attempted:
                # Once visible, even a rolled-back candidate may have acquired another writer.
                recovery["uncommitted_destination"] = str(tmp_dir)
            else:
                shutil.rmtree(tmp_dir, ignore_errors=True)
        if work is not None and "index_workspace" not in recovery and _same_directory(work, work_id):
            shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------

def cmd_status(args: argparse.Namespace) -> int:
    try:
        st = resolve_storage(args.archive_root, args.config)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False))
        return 2

    tiers_out: dict[str, Any] = {}
    for tier in TIER_NAMES:
        d = st[tier]
        folders = (
            sorted(p.name for p in d.iterdir() if topic_index.is_episode_folder(p))
            if d.is_dir()
            else []
        )
        loose = (
            sorted(p.name for p in d.iterdir() if p.is_file() and not p.name.startswith(".") and not is_os_metadata(p))
            if d.is_dir()
            else []
        )
        tiers_out[tier] = {
            "label_zh": TIER_LABELS_ZH[tier],
            "path": str(d),
            "exists": d.is_dir(),
            "episode_count": len(folders),
            "episodes": folders[:50],
            "legacy_loose_files": loose[:20],
        }

    idx_path = st["topic_index"]
    rows = topic_index.read_topic_index(idx_path)
    out = {
        "status": "ok",
        "archive_root": str(st["root"]),
        "archive_root_accessible": st["root"].is_dir(),
        "topic_index_path": str(idx_path),
        "topic_index_exists": idx_path.is_file(),
        "topic_index_count": len(rows),
        "tiers": tiers_out,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def _pitch_errors(item: dict[str, Any]) -> list[str]:
    """Check one question before showing it or selecting it. No asset or score override."""
    errors = []
    mechanisms = item.get("mechanisms", [])
    if not isinstance(mechanisms, list) or not all(isinstance(x, str) for x in mechanisms):
        return ["Expected a list of mechanisms"]
    question = item.get("title")
    issue = series_check_issue(item.get("duplicate_check"), topic=item.get("topic"),
                               question=question, mechanisms=mechanisms)
    if issue:
        errors.append(issue)
    return errors


def cmd_topic_outline(args: argparse.Namespace) -> int:
    """Private, read-only batch check. No title is released by a failed batch."""
    rows = _read_optional_json(Path(args.input_json)).get("items")
    if not isinstance(rows, list) or not rows:
        print(json.dumps({"status": "blocked", "message": "Expected nonempty items[]"}))
        return 2
    failed = []
    seen = set()
    for i, item in enumerate(rows, 1):
        if not isinstance(item, dict):
            issues = ["Expected a topic object"]
        else:
            issues = _pitch_errors(item)
            title = item.get("title")
            if isinstance(title, str):
                key = "".join(c for c in title.casefold() if c.isalnum())
                if key in seen:
                    issues.append("Repeated outline question")
                seen.add(key)
        if issues:
            failed.append({"row": i, "issues": issues})
    print(json.dumps({"status": "blocked" if failed else "checked", "checked": len(rows),
                      "failed": failed}, ensure_ascii=False))
    return 2 if failed else 0


def cmd_topic_manifest(args: argparse.Namespace) -> int:
    try:
        slug = validate_slug(args.slug)
        base_data = _read_optional_json(Path(args.input_json)) if args.input_json else {}
        out_dir = Path(args.out_dir).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)

        mechs_arg = [m.strip() for m in re.split(r"[、,，]+", args.mechanisms or "") if m.strip()] if args.mechanisms else []
        base_mechs = base_data.get("mechanisms") or []
        if isinstance(base_mechs, str):
            base_mechs = [m.strip() for m in re.split(r"[、,，]+", base_mechs) if m.strip()]

        manifest = {
            "schema_version": SCHEMA_VERSION,
            "manifest_type": "topic_decision",
            "created_at_utc": base_data.get("created_at_utc") or utc_now_iso(),
            "decision": args.decision or base_data.get("decision") or "select",
            "slug": slug,
            "topic": args.topic or base_data.get("topic") or "",
            "title": args.title or base_data.get("title") or "",
            "title_subject": title_subject_for(args.topic or base_data.get("topic"), base_data.get("title_subject")),
            "mechanisms": mechs_arg or base_mechs,
            "editorial_lane": args.lane or base_data.get("editorial_lane") or "",
            "recommended_route": args.route or base_data.get("recommended_route") or "",
            "collection": args.collection or base_data.get("collection") or "",
            "one_sentence_answer": args.answer or base_data.get("one_sentence_answer") or "",
            "closest_comparison": base_data.get("closest_comparison") or "",
            "duplicate_check": base_data.get("duplicate_check") or {"status": "unchecked", "note": ""},
            "primary_sources": base_data.get("primary_sources") or [],
            "narrative_frame": args.narrative_frame or base_data.get("narrative_frame") or "",
            "audience_pull": base_data.get("audience_pull"),
            "hook_lab": base_data.get("hook_lab"),
            "engagement_seed": base_data.get("engagement_seed") or "",
        }
        # Optional production notes are included only when supplied.
        for field in ("audience_pull", "hook_lab", "engagement_seed", "primary_sources",
                      "closest_comparison", "one_sentence_answer", "narrative_frame",
                      "recommended_route", "editorial_lane", "collection"):
            if not manifest.get(field):
                manifest.pop(field, None)
        if manifest["decision"] not in ("select", "reject", "revise", "pending", "user_commissioned"):
            raise ValueError("Unsupported topic decision")
        if manifest["decision"] == "select":
            issues = _pitch_errors(manifest)
            if issues:
                raise ValueError("Open topic not selected. " + " / ".join(issues))
        elif manifest["decision"] == "user_commissioned":
            from stage_checks import Checks
            proof = base_data.get("user_request_evidence")
            ref = base_data.get("user_request_reference")
            reason = base_data.get("scope_reason")
            check = Checks({}, out_dir)
            original = check.evidence(proof, "original commission")
            if (check.errors or not original or not original.stat().st_size
                    or not all(meaningful(v) and not v.strip().startswith("<") for v in (ref, reason))):
                raise ValueError("Explicit commission requires verified original request evidence and scope")
            manifest.update(user_request_evidence=proof, user_request_reference=ref, scope_reason=reason)
        j_name, m_name = MANIFEST_FILENAMES["topic_decision"]
        j_path, m_path = out_dir / j_name, out_dir / m_name
        j_info = write_json_atomic(j_path, manifest)
        m_info = write_md_atomic(m_path, render_topic_decision_md(manifest))
        print(json.dumps({
            "status": "ok",
            "manifest_type": "topic_decision",
            "slug": slug,
            "json_file": str(j_path),
            "json_sha256": j_info["sha256"],
            "md_file": str(m_path),
            "md_sha256": m_info["sha256"],
        }, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False))
        return 2


def _validate_release_title(title: str, subject: str | None, *, local: bool = False) -> None:
    if not local and (len(title) > 30 or "@" in title or "＠" in title):
        raise ValueError("Release title must be at most 30 code points without @ mentions")
    if issue := title_wording_issue(title, title_subject=subject):
        raise ValueError(issue)


def cmd_stage(args: argparse.Namespace) -> int:
    recovery: dict[str, str] = {}
    try:
        slug = validate_slug(args.slug)
        target_tier = args.target
        if target_tier not in ("review-pending", "release-candidate"):
            raise ValueError(f"Unsupported stage target {target_tier!r}; expected review-pending or release-candidate")
        direct = args.direct_release
        if direct:
            _require_acceptance(args.creator_acceptance)
            if target_tier != "release-candidate" or args.local_only:
                raise ValueError("--direct-release requires --target release-candidate without --local-only")
        elif args.creator_acceptance is not None or args.title_subject is not None:
            raise ValueError("--creator-acceptance and --title-subject require --direct-release")

        masters = [Path(p).resolve() for p in (args.master or [])]
        if not masters:
            raise ValueError("At least one --master 16:9 video is required")
        for m in masters:
            if not m.is_file():
                raise FileNotFoundError(f"Master video not found: {m}")

        feeds = [Path(p).resolve() for p in (args.feed916 or [])]
        textless = [Path(p).resolve() for p in (args.textless or [])]
        covers = [Path(p).resolve() for p in (args.cover or [])]
        for p in feeds + textless + covers:
            if not p.is_file():
                raise FileNotFoundError(f"Declared deliverable not found: {p}")

        if args.local_only:
            if not args.local_out_dir:
                raise ValueError("--local-out-dir is required with --local-only")
            dest_dir = Path(args.local_out_dir).resolve() / slug
            storage = None
        else:
            storage = resolve_storage(args.archive_root, args.config)
            dest_dir = storage[target_tier] / slug

        if not args.local_only and not args.dry_run and not args.yes:
            print(json.dumps(
                _confirmation_payload("stage", slug, str(masters[0].parent), str(dest_dir)),
                ensure_ascii=False, indent=2,
            ))
            return 2

        existing = _stage_target(dest_dir) if not args.dry_run else None
        if existing is not None and not args.replace:
            raise FileExistsError(f"Destination already exists (pass --replace to overwrite): {dest_dir}")

        packets = [Path(path).resolve() for path in args.episode_json]
        # Optional historical packets travel as records only for an accepted finished file.
        episodes = [] if direct else packets
        td_json = Path(args.topic_decision).resolve() if args.topic_decision else None
        # Gather optional companion artifacts
        copy_file = Path(args.publish_copy).resolve() if args.publish_copy else None
        qa_inputs = _list_clean_files(Path(args.qa_dir).resolve(), QA_EXTS) if args.qa_dir else []
        release = target_tier == "release-candidate" and not args.local_only
        script_inputs = _list_clean_files(Path(args.script_dir).resolve(), SCRIPT_EXTS) if args.script_dir else []
        caption_inputs = _list_clean_files(Path(args.captions_dir).resolve(), CAPTION_EXTS) if args.captions_dir else []
        audio_inputs = _list_clean_files(Path(args.audio_dir).resolve(), AUDIO_EXTS) if args.audio_dir else []
        record_inputs: list[Path] = []
        if args.records_dir:
            record_inputs.extend(_list_clean_files(Path(args.records_dir).resolve(), {".json", ".md"}))
        for packet in packets:
            if packet not in record_inputs:
                record_inputs.append(packet)
        if td_json and td_json.is_file() and td_json not in script_inputs:
            script_inputs.append(td_json)
            td_md = td_json.with_suffix(".md")
            if td_md.is_file() and td_md not in script_inputs:
                script_inputs.append(td_md)

        planned = _stage_inputs({
            "": masters + feeds + textless,
            "publish_kit": covers + ([copy_file] if copy_file else []),
            "qa": qa_inputs, "materials/script": script_inputs, "materials/captions": caption_inputs,
            "materials/records": record_inputs, "materials/audio": audio_inputs,
        })
        packet_names = {f"materials/records/{path.name}" for path in packets}
        record_pins = _record_scope(planned, packet_names, live=True)

        environment_errors = []
        for packet in episodes:
            from visual_gate import episode as visual_evidence
            from stage_checks import Checks
            from scene_context_guard import validate_scene_context

            check = Checks(_read_optional_json(packet), packet.parent)
            visual_evidence(check)
            if check.errors:
                raise ValueError(" / ".join(check.errors))
            if check.data.get("shots"):
                validate_scene_context(check, inspect_frames=True, phase="episode")
                environment_errors.extend(check.errors)
        ep_json = episodes[0] if episodes else None
        meta = _extract_episode_meta(ep_json, td_json, local_preview=args.local_only)
        topic_name = args.topic or meta["topic"] or slug
        title = args.title if args.title is not None else meta["title"]
        if args.title is not None and not title.strip():
            raise ValueError("--title cannot be blank")
        title_subject = meta.get("title_subject") or title_subject_for(args.topic)
        if args.title_subject is not None:
            title_subject = args.title_subject
        _validate_release_title(title, title_subject, local=args.local_only)
        mechanisms = args.mechanisms or meta["mechanisms"]
        collection = args.collection or meta["collection"]
        route = args.route or meta["production_route"]

        pins = {} if direct else _check_picture_masters(
            episodes, masters, route, feeds, textless, qa_inputs, local=args.local_only)
        voice_bindings = {packet.name: {} for packet in episodes}
        if direct:
            pins = {path: sha256_file(path) for path in set(planned.values())}
        source_checks = {}
        initial_gate, initial_scopes = _gate_status(
            qa_inputs, episodes, masters, release=release, force=args.force, covers=covers, direct=direct,
            tracked=planned, voice_bindings=voice_bindings, asserted=args.gate_status, bind_inputs=True, source_checks=source_checks,
        )
        # Preserve blocked diagnostic quarantine; it cannot be promoted as a cleared package.
        if not args.local_only and initial_gate in ("local_checks_pass", DIRECT_GATE) and not meaningful(title):
            raise ValueError("Missing final episode title; provide the reviewed --title, not a topic label")
        if environment_errors and (release or initial_scopes or initial_gate != "blocked"):
            raise ValueError(" / ".join(environment_errors))
        if args.dry_run:
            print(json.dumps({
                "status": "dry_run",
                "action": "stage",
                "slug": slug,
                "tier": target_tier,
                "gate_status": initial_gate,
                "destination_dir": str(dest_dir),
                "counts": {
                    "masters": len(masters),
                    "feed_packages": len(feeds),
                    "textless_masters": len(textless),
                    "covers": len(covers),
                    "qa_files": len(qa_inputs),
                    "script_files": len(script_inputs),
                    "caption_files": len(caption_inputs),
                    "record_files": len(record_inputs),
                    "audio_files": len(audio_inputs),
                },
            }, ensure_ascii=False, indent=2))
            return 0

        # A private sibling keeps the final rename on the destination filesystem.
        dest_dir.parent.mkdir(parents=True, exist_ok=True)
        tmp_dir = dest_dir.with_name(f".{dest_dir.name}.{uuid4().hex}.stage")
        tmp_dir.mkdir()
        tmp_id = _entry_id(tmp_dir)
        try:
            (tmp_dir / "publish_kit").mkdir()
            (tmp_dir / "qa").mkdir()
            for sub in ("script", "captions", "records", "audio"):
                (tmp_dir / "materials" / sub).mkdir(parents=True)

            primary = _read_optional_json(ep_json)
            hashes = _reviewed_cover_hashes(primary)

            def _copy_list(items: list[Path], subdir: str, *, probe: bool = False, cover: bool = False) -> list[dict[str, Any]]:
                out_rows: list[dict[str, Any]] = []
                for src in items:
                    rel = f"{subdir}/{src.name}" if subdir else src.name
                    info = copy_file_verified(src, tmp_dir / rel, record_sha256=record_pins.get(src))
                    _verify_picture_copy(pins, src, info)
                    row: dict[str, Any] = {"rel_path": rel, "bytes": info["bytes"], "sha256": info["sha256"]}
                    if probe:
                        row["probe"] = probe_video_stream(tmp_dir / rel)
                    if cover:
                        row["ratio"] = _reviewed_cover_ratio(src, info["sha256"], hashes)
                    out_rows.append(row)
                return out_rows

            master_rows = _copy_list(masters, "", probe=True)
            feed_rows = _copy_list(feeds, "", probe=True)
            textless_rows = _copy_list(textless, "", probe=True)
            cover_rows = _copy_list(covers, "publish_kit", cover=True)
            pk_files = _copy_list([copy_file] if copy_file else [], "publish_kit")

            qa_rows = _copy_list(qa_inputs, "qa")
            script_rows = _copy_list(script_inputs, "materials/script")
            caption_rows = _copy_list(caption_inputs, "materials/captions")
            record_rows = _copy_list(record_inputs, "materials/records")
            if direct:
                for row in record_rows:
                    if row["rel_path"] in packet_names:
                        row["historical_episode"] = True
            audio_rows = _copy_list(audio_inputs, "materials/audio")

            # Recheck the bytes that will actually be staged, not just the initial paths.
            packet_paths = [f"materials/records/{p.name}" for p in episodes]
            for row, packet_path in zip(master_rows, packet_paths):
                row["episode_record"] = packet_path
                name = Path(packet_path).name
                row["generation_records"] = voice_bindings[name]
                if name in source_checks:
                    row["local_source_sha256"] = source_checks[name]
            gate_status, scopes = _gate_status(
                [tmp_dir / row["rel_path"] for row in qa_rows],
                [tmp_dir / rel for rel in packet_paths],
                [tmp_dir / row["rel_path"] for row in master_rows],
                release=release, force=args.force, covers=[tmp_dir / row["rel_path"] for row in cover_rows],
                tracked={rel: tmp_dir / rel for rel in planned}, voice_bindings=voice_bindings,
                asserted=args.gate_status, direct=direct, packaged=True, source_checks=source_checks,
            )
            if (gate_status, scopes) != (initial_gate, initial_scopes):
                raise ValueError("Evidence or required exceptions changed during staging; review the inputs again")
            copied_meta = _extract_episode_meta(
                tmp_dir / packet_paths[0] if packet_paths else None,
                tmp_dir / "materials/script" / td_json.name if td_json else None,
                local_preview=args.local_only,
            )
            if copied_meta != meta:
                raise ValueError("Episode or topic metadata changed during staging; review the inputs again")

            now_iso = utc_now_iso()
            # Standard Manifest #3: publish_kit/publish-manifest.json + .md
            pub_manifest = {
                "schema_version": SCHEMA_VERSION,
                "manifest_type": "publish_manifest",
                "slug": slug,
                "language": args.language or "zh",
                "created_at_utc": now_iso,
                "landscape_master": master_rows[0] if master_rows else {},
                "vertical_feed_video": feed_rows[0] if feed_rows else {},
                "covers": cover_rows,
                "public_copy": {
                    "title": title,
                    "title_subject": title_subject,
                    "copy_file": pk_files[0]["rel_path"] if pk_files else None,
                    # Packaging verifies bytes, not the meaning of the opening lines.
                    "lines_1_2_non_spoiling": None,
                    "pinned_comment": args.pinned_comment or meta["pinned_comment"],
                },
                "creative_tags": meta["creative_tags"],
                "platforms": {
                    "douyin_composer_group": {
                        "video_role": "vertical_feed_9_16" if feed_rows else "landscape_16_9",
                        "collection": collection,
                        "required_tag": "科普",
                        "cross_posts": ["抖音", "西瓜视频", "今日头条", "番茄小说"],
                        "allow_download": False,
                        "ai_disclosure": True,
                    },
                    "xiaohongshu": {
                        "video_role": "landscape_16_9",
                        "cover_ratio": "4:3",
                        "status": _xiaohongshu_status(cover_rows, gate_status),
                    },
                    "youtube": {
                        "video_role": "landscape_16_9",
                        "made_for_kids": None,
                        "status": "optional",
                    },
                },
            }
            pj_name, pm_name = MANIFEST_FILENAMES["publish_manifest"]
            pk_files.extend(_write_publish_pair(tmp_dir, pub_manifest))

            # Standard Manifest #2: delivery-manifest.json + .md
            delivery_manifest = {
                "schema_version": SCHEMA_VERSION,
                "manifest_type": "delivery_manifest",
                "slug": slug,
                "tier": "local" if args.local_only else target_tier,
                "stage": "local_preview" if args.local_only else TIER_STAGE_KEYS[target_tier],
                "staged_at_utc": now_iso,
                "approved_at_utc": now_iso if target_tier == "release-candidate" and not args.local_only else None,
                "topic": topic_name,
                "title": title,
                "mechanisms": mechanisms,
                "collection": collection,
                "production_route": route,
                "destination_dir": str(dest_dir),
                "videos": {
                    "masters": master_rows,
                    "feed_packages": feed_rows,
                    "textless_masters": textless_rows,
                },
                "publish_kit": {
                    "covers": cover_rows,
                    "files": pk_files,
                },
                "qa_files": qa_rows,
                "materials": {
                    "script": script_rows,
                    "captions": caption_rows,
                    "records": record_rows,
                    "audio": audio_rows,
                },
                "qa_summary": {
                    "gate_status": gate_status,
                    "opening_hook_status": args.hook_status or "see_qa_dir",
                    "dual_listening_status": args.listening_status or "see_qa_dir",
                },
                "notes": args.notes or "",
            }
            if direct:
                delivery_manifest.update(direct_release=True, creator_acceptance=args.creator_acceptance)
            summary = delivery_manifest["qa_summary"]
            summary["creator_override"] = _creator_override(delivery_manifest, scopes) if release else None
            if scopes and not release:
                summary["pending_override"] = _scope_binding(delivery_manifest, scopes)
            dj_name, dm_name = MANIFEST_FILENAMES["delivery_manifest"]
            dj_info = write_json_atomic(tmp_dir / dj_name, delivery_manifest)
            dm_info = write_md_atomic(tmp_dir / dm_name, render_delivery_manifest_md(delivery_manifest))

            _check_temporary_bundle(tmp_dir, delivery_manifest)
            index_sync = _commit_stage(
                tmp_dir, tmp_id, dest_dir, existing, delivery_manifest,
                storage["topic_index"] if storage is not None else None,
                dict(topic=topic_name, title=title, mechanisms=mechanisms, collection=collection,
                     slug=slug, status=TIER_LABELS_ZH[target_tier], date=args.date or today_local(),
                     notes=args.notes or f"NAS {target_tier}"),
                recovery,
            )
        except BaseException:
            if "uncommitted_destination" not in recovery and _same_directory(tmp_dir, tmp_id):
                shutil.rmtree(tmp_dir, ignore_errors=True)
            raise

        print(json.dumps({
            "status": "staged_local" if args.local_only else "staged",
            "slug": slug,
            "tier": "local" if args.local_only else target_tier,
            "destination_dir": str(dest_dir),
            "manifests": {
                "delivery_json": str(dest_dir / dj_name),
                "delivery_json_sha256": dj_info["sha256"],
                "delivery_md": str(dest_dir / dm_name),
                "delivery_md_sha256": dm_info["sha256"],
                "publish_json": str(dest_dir / "publish_kit" / pj_name),
                "publish_md": str(dest_dir / "publish_kit" / pm_name),
            },
            "topic_index_sync": index_sync,
            **({"recovery": recovery} if recovery else {}),
        }, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "message": str(exc),
                          **({"recovery": recovery} if recovery else {})}, ensure_ascii=False))
        return 2


def cmd_approve(args: argparse.Namespace) -> int:
    recovery: dict[str, str] = {}
    try:
        slug = validate_slug(args.slug)
        st = resolve_storage(args.archive_root, args.config)
        src_dir = st["review-pending"] / slug
        dst_dir = st["release-candidate"] / slug
        if not src_dir.is_dir():
            raise FileNotFoundError(f"Episode not found in review-pending: {src_dir}")

        if not args.dry_run and not args.yes:
            print(json.dumps(
                _confirmation_payload("approve", slug, str(src_dir), str(dst_dir)),
                ensure_ascii=False, indent=2,
            ))
            return 2

        dj_name, dm_name = MANIFEST_FILENAMES["delivery_manifest"]
        check = _read_delivery_bundle(src_dir, "review-pending")
        if check.errors:
            print(json.dumps({"status": "verification_failed", "slug": slug, "errors": check.errors},
                             ensure_ascii=False, indent=2))
            return 1
        snapshot = _SourceSnapshot(src_dir, "review-pending", check)
        manifest = check.manifest
        publish = _validate_staged_release(src_dir, manifest, force=args.force, promoting=True)

        if args.dry_run:
            print(json.dumps({
                "status": "dry_run",
                "action": "approve",
                "slug": slug,
                "source_dir": str(src_dir),
                "destination_dir": str(dst_dir),
            }, ensure_ascii=False, indent=2))
            return 0

        transferred = _transfer_directory_verified(
            src_dir, dst_dir, snapshot=snapshot, replace=args.replace, recovery=recovery,
            manifest=manifest, publish=publish, tier="release-candidate",
            index=st["topic_index"], index_fields={
                "topic": manifest.get("topic") or slug, "title": manifest.get("title", ""),
                "mechanisms": manifest.get("mechanisms", ""), "collection": manifest.get("collection", ""),
                "slug": slug, "status": "待发布", "date": today_local(), "notes": "审核通过，已转入 release-candidate",
            },
        )
        print(json.dumps({
            "status": "approved",
            "slug": slug,
            "source_removed": str(src_dir),
            "destination_dir": str(dst_dir),
            "delivery_manifest_json": str(dst_dir / dj_name),
            "delivery_manifest_md": str(dst_dir / dm_name),
            **transferred,
        }, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "message": str(exc), "recovery": recovery}, ensure_ascii=False))
        return 2


def cmd_archive(args: argparse.Namespace) -> int:
    recovery: dict[str, str] = {}
    try:
        slug = validate_slug(args.slug)
        st = resolve_storage(args.archive_root, args.config)
        src_tier = args.source
        if src_tier not in ("release-candidate", "review-pending"):
            raise ValueError(f"Unsupported --source tier {src_tier!r}")
        if src_tier == "review-pending" and not args.allow_skip_review:
            raise ValueError("Archiving directly from review-pending requires --allow-skip-review")

        src_dir = st[src_tier] / slug
        dst_dir = st["archive"] / slug
        if not src_dir.is_dir():
            raise FileNotFoundError(f"Episode not found in {src_tier}: {src_dir}")

        if not args.dry_run and not args.yes:
            print(json.dumps(
                _confirmation_payload("archive", slug, str(src_dir), str(dst_dir)),
                ensure_ascii=False, indent=2,
            ))
            return 2

        check = _read_delivery_bundle(src_dir, src_tier)
        if check.errors:
            print(json.dumps({"status": "verification_failed", "slug": slug, "errors": check.errors},
                             ensure_ascii=False, indent=2))
            return 1
        snapshot = _SourceSnapshot(src_dir, src_tier, check)
        manifest = check.manifest
        publish = _validate_staged_release(src_dir, manifest, force=args.force, promoting=src_tier == "review-pending")

        if args.dry_run:
            print(json.dumps({
                "status": "dry_run",
                "action": "archive",
                "slug": slug,
                "source_dir": str(src_dir),
                "destination_dir": str(dst_dir),
                "platforms": args.platforms or [],
            }, ensure_ascii=False, indent=2))
            return 0

        platforms = [value.strip() for value in args.platforms]
        if not platforms or any(not value for value in platforms) or not args.confirmation_basis:
            raise ValueError("Archive requires confirmed --platforms and --confirmation-basis")
        if len(set(platforms)) != len(platforms):
            raise ValueError("Duplicate confirmed platform")
        work_ids: dict[str, str] = {}
        for pair in args.work_id:
            key, _, value = pair.partition("=")
            key, value = key.strip(), value.strip()
            if key not in platforms or not value or key in work_ids:
                raise ValueError("Use one --work-id platform=value per confirmed destination")
            work_ids[key] = value

        pub_date = args.date or today_local()
        index_fields = dict(
            topic=args.topic or manifest.get("topic") or slug,
            title=args.title or manifest.get("title", ""),
            mechanisms=args.mechanisms or manifest.get("mechanisms", ""),
            collection=args.collection or manifest.get("collection", ""),
            slug=slug,
            status="已发布",
            date=pub_date,
            notes=args.notes or "已发布：" + "、".join(platforms),
        )

        # Standard Manifest #4: archive-manifest.json + .md
        archive_manifest = {
            "schema_version": SCHEMA_VERSION,
            "manifest_type": "archive_manifest",
            "slug": slug,
            "archived_at_utc": utc_now_iso(),
            "confirmation_basis": args.confirmation_basis,
            "published_date": pub_date,
            "published_platforms": platforms,
            "work_ids": work_ids,
            "source_tier": src_tier,
            "source_dir": str(src_dir),
            "destination_dir": str(dst_dir),
            "notes": args.notes or "",
        }
        transferred = _transfer_directory_verified(
            src_dir, dst_dir, snapshot=snapshot, replace=args.replace, recovery=recovery,
            manifest=manifest, publish=publish, tier="archive", archive=archive_manifest,
            index=st["topic_index"], index_fields=index_fields,
        )

        print(json.dumps({
            "status": "archived",
            "slug": slug,
            "source_removed": str(src_dir),
            "destination_dir": str(dst_dir),
            **transferred,
        }, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "message": str(exc), "recovery": recovery}, ensure_ascii=False))
        return 2


def cmd_inspect(args: argparse.Namespace) -> int:
    try:
        slug = validate_slug(args.slug)
        st = resolve_storage(args.archive_root, args.config)
        search_tiers = [args.tier] if args.tier else list(TIER_NAMES)
        found_tier = None
        ep_dir = None
        for t in search_tiers:
            cand = st[t] / slug
            if cand.is_dir():
                found_tier = t
                ep_dir = cand
                break
        if ep_dir is None or found_tier is None:
            print(json.dumps({"status": "not_found", "slug": slug, "searched_tiers": search_tiers}, ensure_ascii=False, indent=2))
            return 1

        dj_name, dm_name = MANIFEST_FILENAMES["delivery_manifest"]
        pj_name, pm_name = MANIFEST_FILENAMES["publish_manifest"]
        aj_name, am_name = MANIFEST_FILENAMES["archive_manifest"]
        tj_name, tm_name = MANIFEST_FILENAMES["topic_decision"]

        present_manifests = {
            "topic_decision": {
                "json": (ep_dir / "materials" / "script" / tj_name).is_file(),
                "md": (ep_dir / "materials" / "script" / tm_name).is_file(),
            },
            "delivery_manifest": {
                "json": (ep_dir / dj_name).is_file(),
                "md": (ep_dir / dm_name).is_file(),
            },
            "publish_manifest": {
                "json": (ep_dir / "publish_kit" / pj_name).is_file(),
                "md": (ep_dir / "publish_kit" / pm_name).is_file(),
            },
            "archive_manifest": {
                "json": (ep_dir / aj_name).is_file(),
                "md": (ep_dir / am_name).is_file(),
            },
        }
        checked, errors = _inspect_bundle(ep_dir, found_tier)

        out = {
            "status": "ok" if not errors else "issues_found",
            "slug": slug,
            "tier": found_tier,
            "tier_label_zh": TIER_LABELS_ZH[found_tier],
            "episode_dir": str(ep_dir),
            "manifests_present": present_manifests,
            "verified_files_count": len(checked),
            "errors": errors,
            "files": checked,
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if not errors else 1
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False))
        return 2


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--archive-root", default=None, help="Override archive_root directory")
    parser.add_argument("--config", default=None, help="Override path to video-storage.local.json")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_stat = sub.add_parser("status", help="Show resolved three-tier directories and topic index status")
    _add_common(p_stat)
    p_stat.set_defaults(func=cmd_status)

    p_outline = sub.add_parser("topic-outline", help="Check all proposed questions before sharing any")
    p_outline.add_argument("--input-json", required=True, help="JSON object with items[] of topic inputs")
    p_outline.set_defaults(func=cmd_topic_outline)

    p_tm = sub.add_parser("topic-manifest", help="Write standardized Topic Decision Manifest (.json + .md)")
    p_tm.add_argument("--slug", required=True)
    p_tm.add_argument("--out-dir", required=True, help="Directory to write topic-decision.json and topic-decision.md")
    p_tm.add_argument("--input-json", default=None, help="Optional JSON file with full Topic Decision fields")
    p_tm.add_argument("--decision", default=None)
    p_tm.add_argument("--topic", default=None)
    p_tm.add_argument("--title", default=None)
    p_tm.add_argument("--mechanisms", default=None)
    p_tm.add_argument("--lane", default=None)
    p_tm.add_argument("--route", default=None)
    p_tm.add_argument("--collection", default=None)
    p_tm.add_argument("--answer", default=None)
    p_tm.add_argument("--narrative-frame", default=None)
    p_tm.set_defaults(func=cmd_topic_manifest)

    p_st = sub.add_parser("stage", help="Stage finished episode into review-pending (or release-candidate / local-only)")
    _add_common(p_st)
    p_st.add_argument("--slug", required=True)
    p_st.add_argument("--target", default="review-pending", choices=["review-pending", "release-candidate"])
    p_st.add_argument("--direct-release", action="store_true",
                      help="Stage an accepted finished file into release-candidate without production gates")
    p_st.add_argument("--creator-acceptance", help="Creator acceptance and authorization evidence for direct release")
    p_st.add_argument("--title-subject", help="Direct release only: featured name in the title if different from --topic")
    p_st.add_argument("--master", action="append", required=True, help="16:9 landscape master MP4 (repeatable for zh/en)")
    p_st.add_argument("--feed916", action="append", default=[], help="9:16 vertical feed package MP4 (repeatable)")
    p_st.add_argument("--textless", action="append", default=[], help="16:9 textless master MP4 (repeatable)")
    p_st.add_argument("--cover", action="append", default=[], help="Reviewed cover PNG/JPG (repeatable)")
    p_st.add_argument("--publish-copy", default=None, help="Path to publish_copy.md")
    p_st.add_argument("--qa-dir", default=None, help="Directory of QA receipts/boards")
    p_st.add_argument("--script-dir", default=None, help="Directory of scripts/briefs")
    p_st.add_argument("--captions-dir", default=None, help="Directory of formal .srt/.ass captions")
    p_st.add_argument("--records-dir", default=None, help="Separate directory of shareable JSON and Markdown records. Select episode packets via --episode-json")
    p_st.add_argument("--audio-dir", default=None, help="Optional directory of mastered voice/mix audio")
    p_st.add_argument("--episode-json", action="append", default=[], help="One reviewed packet per --master in order; use distinct filenames")
    p_st.add_argument("--topic-decision", default=None, help="Path to topic-decision.json (extracts metadata + copies to materials/script)")
    p_st.add_argument("--topic", default=None)
    p_st.add_argument("--title", default=None, help="Reviewed final title; overrides the primary episode, not its approvals")
    p_st.add_argument("--mechanisms", default=None)
    p_st.add_argument("--collection", default=None)
    p_st.add_argument("--route", default=None)
    p_st.add_argument("--language", default="zh")
    p_st.add_argument("--pinned-comment", default=None)
    p_st.add_argument("--gate-status", default=None, help="Assert the calculated gate status; cannot override it")
    p_st.add_argument("--hook-status", default=None)
    p_st.add_argument("--listening-status", default=None)
    p_st.add_argument("--date", default=None)
    p_st.add_argument("--notes", default=None)
    p_st.add_argument("--local-only", action="store_true", help="Write standardized bundle & manifests locally without touching archive_root")
    p_st.add_argument("--local-out-dir", default=None, help="Parent folder when --local-only is set")
    p_st.add_argument("--replace", action="store_true", help="Replace the original destination and retain its recovery path")
    p_st.add_argument("--force", action="store_true", help="Override voice/palette only with explicit creator authorization")
    p_st.add_argument("--dry-run", action="store_true")
    p_st.add_argument("--yes", action="store_true", help="Confirm this authorized transfer")
    p_st.set_defaults(func=cmd_stage)

    p_ap = sub.add_parser("approve", help="Promote verified episode from review-pending/<slug>/ to release-candidate/<slug>/")
    _add_common(p_ap)
    p_ap.add_argument("--slug", required=True)
    p_ap.add_argument("--replace", action="store_true")
    p_ap.add_argument("--force", action="store_true", help="Override voice/palette only with explicit creator authorization")
    p_ap.add_argument("--dry-run", action="store_true")
    p_ap.add_argument("--yes", action="store_true")
    p_ap.set_defaults(func=cmd_approve)

    p_ar = sub.add_parser("archive", help="Archive confirmed published episode into archive/<slug>/ with archive-manifest")
    _add_common(p_ar)
    p_ar.add_argument("--slug", required=True)
    p_ar.add_argument("--source", default="release-candidate", choices=["release-candidate", "review-pending"])
    p_ar.add_argument("--allow-skip-review", action="store_true")
    p_ar.add_argument("--platforms", nargs="*", default=[], help="Confirmed platforms: douyin toutiao xigua fanqie_novel xiaohongshu bilibili youtube")
    p_ar.add_argument("--work-id", action="append", default=[], help="Optional user-supplied G7 work ID/URL as platform=value")
    p_ar.add_argument("--confirmation-basis", choices=["creator_confirmed", "authorized_live_check"])
    p_ar.add_argument("--topic", default=None)
    p_ar.add_argument("--title", default=None)
    p_ar.add_argument("--mechanisms", default=None)
    p_ar.add_argument("--collection", default=None)
    p_ar.add_argument("--date", default=None)
    p_ar.add_argument("--notes", default=None)
    p_ar.add_argument("--replace", action="store_true")
    p_ar.add_argument("--force", action="store_true")
    p_ar.add_argument("--dry-run", action="store_true")
    p_ar.add_argument("--yes", action="store_true")
    p_ar.set_defaults(func=cmd_archive)

    p_in = sub.add_parser("inspect", help="Read-only integrity and manifest check for an episode across tiers")
    _add_common(p_in)
    p_in.add_argument("--slug", required=True)
    p_in.add_argument("--tier", default=None, choices=list(TIER_NAMES))
    p_in.set_defaults(func=cmd_inspect)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
