"""Bind declared cover review to actual files. Never certifies visual perception."""
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess


VARIANTS = {"cover_3_4": (3, 4), "cover_4_3": (4, 3)}
STYLE_2D = "detailed_2d_nature"
CONTROLLED_3D_STYLES = ("controlled_3d", "controlled_3d_realistic")
OBSERVATIONS = ("style_match", "large_natural_subject", "upper_left_title_and_short_question",
                "independent_composition", "scientific_appearance", "mobile_readability",
                "no_mechanism_page_or_subtitle_capture")
LIMITS = ("Cover record/file checks only: hashes, declarations and tests do not prove actual "
          "viewing, appearance, scientific truth, authorization or publication. Keep unviewed work pending.")
_IMAGE_SIZES = {}
_POLICY_PATH = Path(__file__).resolve().parents[1] / "config" / "production-policy.json"


def _cover_typography_spec():
    data = json.loads(_POLICY_PATH.read_text(encoding="utf-8"))
    return obj(data.get("cover_typography"))


def _norm_hex(value):
    return value.strip().upper() if isinstance(value, str) else ""


def validate_cover_typography(checks, row, name, label):
    """Enforce locked font family, exact per-ratio pixel sizing, margins and closed color presets."""
    spec = _cover_typography_spec()
    typo = obj(row.get("typography"))
    if not checks.need(bool(typo), label + " locked typography record required"):
        return
    checks.need(typo.get("spec_version") == spec.get("version"),
                label + " typography spec_version must match locked cover_typography.version")
    lang = typo.get("lang")
    fonts = obj(spec.get("fonts"))
    if not checks.need(isinstance(lang, str) and lang in fonts,
                       label + " typography lang must be one of " + "/".join(sorted(fonts))):
        return
    font_cfg = obj(fonts.get(lang))
    checks.need(typo.get("font_family") == font_cfg.get("family"),
                label + " font_family must equal locked " + str(font_cfg.get("family")))
    checks.need(type(typo.get("main_weight")) is int and typo.get("main_weight") == font_cfg.get("main_weight")
                and type(typo.get("subtitle_weight")) is int and typo.get("subtitle_weight") == font_cfg.get("subtitle_weight"),
                label + " main_weight/subtitle_weight must match locked cover_typography weights")
    ratio_cfg = obj(obj(spec.get("ratios")).get(name))
    lang_sizes = obj(ratio_cfg.get(lang))
    for field in ("margin_x", "margin_y"):
        checks.need(type(typo.get(field)) is int and typo.get(field) == ratio_cfg.get(field),
                    label + " " + field + " must match locked cover_typography grid")
    for field in ("main_size_px", "subtitle_size_px", "tier_gap_px", "line_gap_px"):
        checks.need(type(typo.get(field)) is int and typo.get(field) == lang_sizes.get(field),
                    label + " " + field + " must match locked cover_typography pixel size")
    presets = obj(spec.get("color_presets"))
    palette = typo.get("palette")
    if checks.need(isinstance(palette, str) and palette in presets,
                   label + " palette must be a locked cover_typography.color_presets key"):
        preset = obj(presets.get(palette))
        checks.need(_norm_hex(typo.get("main_color_hex")) == _norm_hex(preset.get("main_hex"))
                    and _norm_hex(typo.get("subtitle_color_hex")) == _norm_hex(preset.get("subtitle_hex")),
                    label + " main_color_hex/subtitle_color_hex must exactly match locked preset " + palette)
        series_allowed = spec.get("series_allowed_palettes")
        if (spec.get("require_explicit_light_override") is True
                and isinstance(series_allowed, list) and series_allowed
                and palette not in series_allowed):
            override_ok = (row.get("light_palette_override_authorized") is True
                           and meaningful(row.get("light_palette_override_ref")))
            checks.need(override_ok,
                        label + " light palette " + repr(palette) + " violates unified dark series cover baseline ("
                        + "/".join(series_allowed) + ") without explicit light_palette_override_authorized and light_palette_override_ref")
    checks.need(type(typo.get("main_lines")) is int and typo.get("main_lines") == spec.get("main_lines")
                and type(typo.get("subtitle_lines")) is int and typo.get("subtitle_lines") == spec.get("subtitle_lines"),
                label + " main_lines must be 1 and subtitle_lines must be 2")
    checks.need(typo.get("stroke_shadow_or_backing") is False,
                label + " stroke_shadow_or_backing must be false (flat fill only)")


def obj(value):
    return value if isinstance(value, dict) else {}


def is_controlled_3d_episode(data):
    """Return True when the episode declares the controlled_3d production route."""
    root = obj(data)
    route = obj(root.get("design")).get("production_route") or root.get("production_route") or root.get("route")
    return route == "controlled_3d"


def expected_cover_styles(data):
    """Return the closed set of truthful cover style labels allowed for this episode's route."""
    return CONTROLLED_3D_STYLES if is_controlled_3d_episode(data) else (STYLE_2D,)


def meaningful(value):
    return isinstance(value, str) and value.strip().casefold() not in {
        "", "pending", "todo", "tbd", "unknown", "n/a", "none", "pass", "ok", "true",
        "待审", "未验", "待验", "待核", "通过", "完成", "合格", "无", "不适用"}


def image_size(checks, reference, label):
    """ffprobe checks an actual still image, not the visual assertions about it."""
    path = checks.evidence(reference, label)
    if path is None:
        return None
    # Cache decoded metadata by the current bytes, never by a declared hash or
    # filename. Every call still verifies containment and the supplied digest.
    with path.open("rb") as handle:
        actual_digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if actual_digest in _IMAGE_SIZES:
        return _IMAGE_SIZES[actual_digest]
    key = ("cover-image", path, actual_digest)
    if key in checks.cache:
        return checks.cache[key]
    result = None
    probe = shutil.which("ffprobe")
    if not checks.need(bool(probe), label + " ffprobe required for image verification"):
        return None
    try:
        p = subprocess.run([probe, "-v", "error", "-count_frames", "-show_streams", "-show_format", "-of", "json", str(path)],
                           capture_output=True, text=True, timeout=30)
        metadata = obj(json.loads(p.stdout))
        streams = metadata.get("streams", [])
        video = [s for s in streams if isinstance(s, dict) and s.get("codec_type") == "video"]
        valid = (p.returncode == 0 and not p.stderr.strip() and len(video) == 1
                 and video[0].get("nb_read_frames") == "1"
                 and obj(metadata.get("format")).get("format_name") in ("png_pipe", "jpeg_pipe", "webp_pipe", "image2")
                 and video[0].get("codec_name") in ("png", "mjpeg", "webp")
                 and all(type(video[0].get(k)) is int and video[0][k] > 0 for k in ("width", "height")))
        if checks.need(valid, label + " must be an actual PNG/JPEG/WebP still image"):
            result = (video[0]["width"], video[0]["height"])
            if len(_IMAGE_SIZES) >= 256:
                _IMAGE_SIZES.clear()
            _IMAGE_SIZES[actual_digest] = result
    except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
        checks.need(False, label + " image unreadable")
    checks.cache[key] = result
    return result


def validate_cover_review(checks):
    """Required for cover-only delivery and G5–G7; old missing records do not pass."""
    from task_scope import cover_keys, validate_scope
    validate_scope(checks, body=False)  # Body gates already check their own scope; covers are independent.
    requested = cover_keys(checks.data)
    checks.need(bool(requested), "covers stage requires requested cover outputs")
    from origin_guard import validate_cover_origins
    validate_cover_origins(checks)
    qa = obj(checks.data.get("qa"))
    covers = obj(qa.get("covers"))
    checks.need(covers.get("status") == "pass", "covers review must pass after actual inspection")
    checks.need(meaningful(covers.get("note")), "covers actual review note required")
    path = checks.evidence(covers.get("visual_review"), "covers visual review")
    if path is None:
        return
    try:
        from evidence_scope import read_formal
        record = read_formal(path, covers)
    except (OSError, ValueError, UnicodeError):
        checks.need(False, "covers visual review JSON unreadable")
        return
    if not checks.need(isinstance(record, dict), "covers visual review must be an object"):
        return
    checks.need(type(record.get("schema_version")) is int and record["schema_version"] == 1,
                "covers visual review schema_version must be 1")
    checks.need(record.get("status") == "pass", "covers actual visual review pending/failed")
    checks.need(record.get("method") == "actual_images_and_mobile_comparison",
                "covers actual images and mobile comparison required; code-only review is insufficient")
    for field in ("producer", "reviewer", "reviewed_at"):
        checks.need(meaningful(record.get(field)), "covers " + field + " required")
    reviewer, producer = record.get("reviewer"), record.get("producer")
    checks.need(isinstance(reviewer, str) and isinstance(producer, str)
                and reviewer.strip().casefold() != producer.strip().casefold()
                and record.get("independent_review") is True,
                "covers independent reviewer must differ from producer")
    checks.need(covers.get("reviewer") == reviewer, "covers reviewer must match visual review")
    try:
        stamp = datetime.fromisoformat(str(record.get("reviewed_at")).replace("Z", "+00:00"))
        checks.need(stamp.utcoffset() is not None, "covers reviewed_at needs timezone")
        if stamp.utcoffset() is not None:
            checks.need(stamp <= datetime.now(timezone.utc), "covers review cannot be dated in the future")
    except ValueError:
        checks.need(False, "covers reviewed_at invalid")

    baseline = obj(record.get("baseline"))
    from episode_reference_guard import read_permissions, validate_source
    validate_source(checks, baseline, "cover", read_permissions(checks), "cover baseline")
    initial = baseline.get("kind") == "initial_style_reference"
    checks.need((initial or baseline.get("kind") == "approved_cover") and baseline.get("scope") == "cover_appearance",
                "covers baseline must be an approved cover or explicit initial style reference")
    checks.need(baseline.get("actually_opened") is True and meaningful(baseline.get("observation")),
                "covers baseline must actually be opened and observed")
    image_size(checks, baseline.get("image"), "covers baseline")
    if initial:
        checks.need(meaningful(baseline.get("selection_reason")), "initial cover reference needs selection reason; no historical approval implied")
    else:
        checks.evidence(baseline.get("approval_evidence"), "covers private approval evidence")
        checks.need(meaningful(baseline.get("approval_reference")), "covers approval reference required")
        checks.need(baseline.get("approved_image_sha256") == obj(baseline.get("image")).get("sha256"),
                    "covers approval must bind the exact baseline image")
    variant_baselines = obj(baseline.get("variant_images")) if initial else {}
    if not initial:
        checks.need("variant_images" not in baseline, "approved_cover baseline cannot override per-variant baseline_images")

    variants = obj(record.get("variants"))
    checks.need(set(variants) == set(requested), "covers both independently composed variants required")
    exports = obj(checks.data.get("deliverables"))
    hashes = obj(qa.get("reviewed_sha256"))
    for name in requested:
        ratio = VARIANTS[name]
        row = obj(variants.get(name)); label = "covers " + name
        reference = obj(row.get("export"))
        checks.need(reference.get("file") == exports.get(name) and meaningful(exports.get(name)),
                    label + " must bind actual deliverable path")
        checks.need(reference.get("sha256") == hashes.get(name) and meaningful(hashes.get(name)),
                    label + " stale/unbound export hash")
        size = image_size(checks, reference, label + " export")
        if size:
            checks.need(size[0] * ratio[1] == size[1] * ratio[0], label + " aspect ratio mismatch")
        checks.need(row.get("actual_export_opened") is True and row.get("baseline_compared") is True,
                    label + " actual export opening and baseline comparison required")
        checks.need(row.get("layout_kind") == "independent_cover_scene", label + " mechanism/slide/capture layout prohibited")
        allowed_styles = expected_cover_styles(checks.data)
        if is_controlled_3d_episode(checks.data):
            checks.need(row.get("style") in allowed_styles,
                        label + " controlled_3d episode requires truthful 3D cover style ("
                        + "/".join(allowed_styles) + "), not " + repr(row.get("style")))
        else:
            checks.need(row.get("style") in allowed_styles,
                        label + " series editorial subject style (" + STYLE_2D + ") required")
        checks.need(row.get("title_position") == "upper_left", label + " upper-left title position required")
        validate_cover_typography(checks, row, name, label)
        for field in ("subject", "title", "question"):
            checks.need(meaningful(row.get(field)), label + " " + field + " required")
        checks.need(row.get("prohibited_elements") == [], label + " unresolved prohibited cover elements, such as a stylized background or subtitle capture")
        # A question cover must show the unresolved state; the answer belongs to the film (20261210 pin-tumbler lesson).
        checks.need(row.get("depicted_state", "question_state") in ("question_state", "contrast_state"),
                    label + " depicted_state must be question_state or contrast_state; a cover showing the solved "
                    "answer_state spoils the question it asks")
        preview = obj(row.get("mobile_preview"))
        image_size(checks, preview, label + " mobile preview")
        checks.need(preview.get("file") != reference.get("file"), label + " separate mobile preview required")
        checks.need(preview.get("source_sha256") == reference.get("sha256"), label + " stale mobile preview source")
        width = preview.get("display_width_px")
        checks.need(type(width) in (int, float) and math.isfinite(width) and width > 0
                    and preview.get("display_context") == "phone_thumbnail",
                    label + " recorded phone-thumbnail display width and context required")
        checks.need(preview.get("actually_opened") is True, label + " mobile preview must actually be opened")
        comparison = obj(row.get("comparison"))
        image_size(checks, comparison, label + " comparison evidence")
        checks.need(comparison.get("actually_opened") is True, label + " comparison image must actually be opened")
        expected_base = obj(baseline.get("image"))
        if name in variant_baselines:
            expected_base = obj(variant_baselines.get(name))
            image_size(checks, expected_base, label + " baseline")
        checks.need(comparison.get("baseline_sha256") == expected_base.get("sha256")
                    and comparison.get("export_sha256") == reference.get("sha256")
                    and comparison.get("preview_sha256") == preview.get("sha256"),
                    label + " stale comparison bindings")
        observations = obj(row.get("observations"))
        for criterion in OBSERVATIONS:
            item = obj(observations.get(criterion))
            checks.need(item.get("status") == "pass" and meaningful(item.get("observation")),
                        label + " actual observation missing/failed: " + criterion)
