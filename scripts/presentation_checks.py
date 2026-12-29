"""Classified text and declared continuous listening; no perceptual verdicts."""
import re
import html
import unicodedata
from task_scope import cover_keys
from narration_wording import narration_wording_issue, production_disclaimer_issue
from pathlib import Path
from subject_motion import text as meaningful
from label_permission_guard import (validate_label_plan, validate_overlay_review, marking_cue,
                                    scientific_subject_review, scientific_condition_review,
                                    validate_spatial_text_plan, three_d_text_scope)

SURFACES = {"frame", "caption", "voiceover", "cover"}
ALLOWED = {"topic", "mechanism", "accessibility", "scientific_condition", "attribution", "license", "ai_simulation", "watermark"}
PROTECTED = {"scientific_condition", "attribution", "license", "ai_simulation"}
FORBIDDEN = {"material_defect", "internal_qa", "production_excuse", "production_meta"}
VOICE_CRITERIA = {"tone", "rhythm", "speech_rate", "loudness", "joins"}
# Screening is supplementary: category/necessity and actual-media reviews remain
# required, including for wording that does not match any of these patterns.
EXCUSE_CUES = (
    re.compile(r"(?:原(?:始)?(?:视频|片|素材)|素材).{0,8}(?:无|没有|缺少).{0,5}(?:音轨|声音|原声)"),
    re.compile(r"(?:本片|本视频|制作端|成片).{0,10}(?:待验|未验|测试通过|审查通过|验收通过)"),
    re.compile(r"(?:素材|模型|渲染|制作|导出).{0,8}(?:受限|不足|失败|不支持|方便|省时)"),
    re.compile(r"(?:不作|不做|未做).{0,8}(?:飞行声音|原声|音轨).{0,4}(?:比较|对比)"),
)
# Bounded combinations of view/scene description + explanatory wording screen
# generic production headings, wherever positioned. "示意" alone, scientific
# units, comparison conditions and named mechanisms are not prohibited cues.
BODY_META_CUES = (
    re.compile(r"(?:投影|观察|观看|镜头|摄像机|相机)(?:方向|角度|视角)(?:示意|说明)"),
    re.compile(r"(?:局部|通用|一般|简化|泛化).{0,12}(?:结构|排列|布局|构型|场景|模型)(?:示意|说明)"),
    re.compile(r"(?:场景|模型|动画|渲染|镜头)(?:结构|效果|视角|内容)?(?:示意|说明)"),
    re.compile(r"本(?:片|视频|画面|镜头|模型|场景).{0,8}(?:仅为|仅作|仅供|示意|说明)"),
)


# Hard-banned confrontational/clickbait interrogatives and cliché templates across all audience text surfaces
# (narration, captions, titles, covers and feed headers).
BANNED_RHETORICAL_RE = re.compile(
    r"凭什么|凭啥|"
    r"既?[没不]有?(?:插电|通电|接电|带电|接电源|用电|电线)[，,、\s]*(?:也|又)?[没不]有?(?:装|带|接|连|配|用)?(?:传感器|感应器|电机|马达|芯片|电路|电脑|电子|探头|雷达|开关|遮光)|"
    r"既?[没不]有?(?:装|带|用)?(?:传感器|感应器|电机|马达|芯片|电路|电脑)[，,、\s]*(?:也|又)?[没不]有?(?:插电|通电|接电|带电|用电|电线)"
)


def body_meta_cue(item, data):
    if item.get('surface') not in {'frame', 'caption', 'voiceover'} or not three_d_text_scope(item, data):
        return False
    raw = unicodedata.normalize('NFKC', str(item.get('text', '')))
    raw = ''.join(c for c in raw if not c.isspace() and not unicodedata.category(c).startswith('C'))
    return any(pattern.search(raw) for pattern in BODY_META_CUES)


def prohibited_cue(item, record, data=None):
    """Ambiguous scientific-model limits require a matching protected notice.

    Purpose labels never exempt material defects, QA, banned confrontational
    rhetorical phrases or production-choice excuses. Actual scientific purpose
    still requires current-media review.
    """
    wording = item.get("text", "")
    if production_disclaimer_issue(wording):
        return True
    if isinstance(wording, str) and BANNED_RHETORICAL_RE.search(wording):
        return True
    data = data if isinstance(data, dict) else {}
    if body_meta_cue(item, data) and not (scientific_condition_review(item, record) or scientific_subject_review(item)):
        return True
    if marking_cue(wording):
        purposes = item.get("purposes", [])
        if not (scientific_subject_review(item) or (isinstance(purposes, list) and ("watermark" in purposes or ("ai_simulation" in purposes and meaningful(item.get("notice_id")))))):
            return True
    for index, pattern in enumerate(EXCUSE_CUES):
        if not pattern.search(wording): continue
        review = item.get("cue_review")
        review = review if isinstance(review, dict) else {}
        purposes = item.get("purposes", [])
        if not isinstance(purposes, list): purposes = []
        # The stronger current-text/claim/evidence exception is part of the 3D
        # rule. Other routes retain the pre-existing scientific-model exception.
        notices = record.get('required_notices', [])
        if not isinstance(notices, list): notices = []
        protected = any(isinstance(n, dict) and n.get('id') == item.get('notice_id')
                        and n.get('purpose') == 'scientific_condition' and n.get('text') == wording
                        and meaningful(n.get('basis')) and review.get('scientific_basis') == n.get('basis')
                        for n in notices)
        scientific_condition = (scientific_condition_review(item, record) if three_d_text_scope(item, data)
                                else 'scientific_condition' in purposes and protected)
        scientific_model = (index == 2 and scientific_condition
                            and not (set(p for p in purposes if isinstance(p, str)) & FORBIDDEN)
                            and review.get("status") == "pass" and review.get("interpretation") == "scientific_condition"
                            and meaningful(review.get("audience_task")) and meaningful(review.get("note"))
                            and "模型" in wording and not re.search(r"素材|渲染|制作|导出", wording))
        if not scientific_model: return True
    return False


def caption_body(raw, suffix):
    if suffix == ".ass":
        lines = [line.split(",", 9)[-1] for line in raw.splitlines() if line.startswith("Dialogue:")]
        return re.sub(r"\{[^}]*\}", "", "\n".join(lines)).replace("\\N", "\n").replace("\\n", "\n")
    if suffix == ".txt":
        return raw
    if suffix not in (".srt", ".vtt"):
        raise ValueError("caption text extraction needs txt/srt/vtt/ass; convert other formats to a supported formal caption format and review it")
    bodies = []
    for block in re.split(r"\r?\n\s*\r?\n", raw.strip()):
        lines = block.splitlines()
        time = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if time is not None:
            # Numeric years, quantities and frequency values after the cue's
            # time line are audience text, not sequence indices.
            bodies.extend(lines[time+1:])
        elif block and not (suffix == ".vtt" and lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "REGION"))):
            raise ValueError("caption cue has no time line")
    # Strip only recognized caption markup and ASS override tags ({\an3}, {\pos(...)}, etc.),
    # not mathematical inequalities or set notation.
    markup = r"</?(?:b|i|u|font|c|ruby|rt)(?:[ \t][^<>]*|\.[\w.-]+)?\s*>|<(?:v|lang)[ \t]+[^<>]+>|</(?:v|lang)>|<\d{2}:\d{2}(?::\d{2})?[.,]\d{3}>|\{\\[^}]*\}"
    cleaned = re.sub(markup, "", "\n".join(bodies), flags=re.IGNORECASE)
    return html.unescape(cleaned).replace("\\N", "\n").replace("\\n", "\n")


def normalized(raw):
    return re.sub(r"\s+", "", raw)


def validate_text_plan(checks):
    from stage_checks import obj, seq, text
    substantive = meaningful
    # G1: screen any available spoken beats before the formal master exists.
    excerpts = (obj(obj(shot).get("shotbook")).get("narration_exact_text")
                for shot in seq(checks.data.get("shots")))
    narration = obj(checks.data.get("narration"))
    for words in (checks.data.get("title"), narration.get("text"), narration.get("spoken_text"),
                  narration.get("script"), "\n".join(s for s in excerpts if text(s))):
        if issue := production_disclaimer_issue(words):
            checks.need(False, "planned copy " + issue)
    record = obj(checks.data.get("presentation_text"))
    def warn(message):
        if hasattr(checks, "warn"):
            checks.warn(message)
    if not record:
        # Optional inventory: still verify any used asset's required_notice_ids are not silently dropped.
        used, _, _ = __import__("stage_checks").dependencies(checks.data)
        for asset in seq(checks.data.get("assets")):
            asset = obj(asset)
            if asset.get("id") not in used:
                continue
            refs = asset.get("required_notice_ids", [])
            if refs:
                checks.need(False, "presentation used asset required notice unresolved")
        warn("presentation_text inventory omitted (optional; copy screening and required notices still enforced)")
        return {}
    channels = obj(record.get("channels"))
    if set(channels) != SURFACES:
        warn("presentation text four-surface channel table incomplete (advisory)")
    items = seq(record.get("items")); found = {}; surfaces = set()
    for item in items:
        item = obj(item); ident = item.get("id"); surface = item.get("surface")
        checks.need(text(ident) and ident not in found, "presentation text item ID missing/duplicate")
        if text(ident): found[ident] = item
        checks.need(surface in SURFACES, "presentation text unknown surface")
        if surface in SURFACES: surfaces.add(surface)
        purposes = item.get("purposes")
        valid = isinstance(purposes, list) and bool(purposes) and all(isinstance(p, str) and p in ALLOWED | FORBIDDEN for p in purposes)
        checks.need(valid, "presentation text classified purpose required")
        checks.need(valid and not (set(purposes) & FORBIDDEN), "presentation text material defects/internal QA/production excuses cannot enter audience media")
        checks.need(substantive(item.get("text")), "presentation text text required")
        for key in ("necessity", "removal_loss"):
            if not substantive(item.get(key)):
                warn(f"presentation text {ident or '?'}: {key} omitted (advisory)")
        if text(item.get("text")):
            checks.need(not prohibited_cue(item, record, checks.data), "presentation text production/material-defect cue: fix the source and preserve required disclosures")
        validate_spatial_text_plan(checks, item)
        if scientific_subject_review(item) or (three_d_text_scope(item, checks.data) and scientific_condition_review(item, record)):
            review = obj(item.get('cue_review'))
            known = {obj(c).get('id') for c in seq(checks.data.get('claims')) if text(obj(c).get('id'))}
            checks.need(set(review['claim_ids']) <= known, 'scientific subject/condition cue review must link actual claim IDs')
            checks.evidence(review.get('evidence'), 'scientific subject/condition semantic review')
    for surface in SURFACES:
        channel = obj(channels.get(surface)); state = channel.get("status")
        wording = "\n".join(item["text"] for item in found.values()
                            if item.get("surface") == surface and text(item.get("text")))
        screen = narration_wording_issue if surface in ("voiceover", "caption") else production_disclaimer_issue
        if issue := screen(wording):
            checks.need(False, "presentation " + surface + " " + issue)
        if channel:
            if not (state in ("present", "absent") and substantive(channel.get("note"))):
                warn("presentation text channel coverage incomplete (advisory): " + surface)
            elif (state == "present") != (surface in surfaces):
                warn("presentation text channel/item inventory differs (advisory): " + surface)
    required = record.get("required_notices", [])
    checks.need(isinstance(required, list), "presentation text protected notices must be a list")
    notice_ids = set()
    for notice in seq(required):
        notice = obj(notice); ident = notice.get("id")
        checks.need(text(ident) and ident not in notice_ids, "presentation protected notice ID missing/duplicate")
        if text(ident): notice_ids.add(ident)
        checks.need(isinstance(notice.get("purpose"), str) and notice.get("purpose") in PROTECTED and substantive(notice.get("text")) and substantive(notice.get("basis")), "presentation protected notice scientific/rights basis required")
        placement = notice.get("placement")
        checks.need(notice.get("purpose") != "ai_simulation" or placement == "companion" or (placement == "audience" and bool([x for x in items if obj(x).get("notice_id") == ident])),
                    "on-frame AI disclosure needs a matching notice item and specific user consent")
        checks.need(placement in ("audience", "companion") and substantive(notice.get("placement_basis")),
                    "presentation protected notice explicit placement and basis required")
        matches = [x for x in items if obj(x).get("notice_id") == ident]
        if placement == "audience":
            checks.need(bool(matches), "presentation required attribution/license/AI/scientific condition removed or changed")
        elif placement == "companion":
            checks.need(substantive(notice.get("companion_destination")), "presentation companion notice planned destination required")
        checks.need(all(obj(x).get("text") == notice.get("text") and notice.get("purpose") in seq(obj(x).get("purposes")) for x in matches), "presentation required attribution/license/AI/scientific condition removed or changed")
    # Referenced asset obligations cannot disappear just by deleting the notice.
    used, _, _ = __import__("stage_checks").dependencies(checks.data)
    for asset in seq(checks.data.get("assets")):
        asset = obj(asset)
        if asset.get("id") not in used: continue
        refs = asset.get("required_notice_ids", [])
        checks.need(isinstance(refs, list) and all(text(i) and i in notice_ids for i in refs), "presentation used asset required notice unresolved")
    validate_label_plan(checks, found)
    return found


def validate_text_review(checks, gate, viewing, items):
    from stage_checks import obj, seq, context_sha256, digest, is_pass_status
    substantive = meaningful
    r = obj(obj(checks.record("presentation_text")).get(gate))
    label = gate+" presentation text "
    def need(ok, message): return checks.need(ok, label+message)
    def warn(message):
        if hasattr(checks, "warn"):
            checks.warn(label + message)

    # Check companion protected notices (attribution/license/AI) whenever declared.
    def check_companion_notices(rec):
        required = [obj(n) for n in seq(obj(checks.data.get("presentation_text")).get("required_notices"))
                    if obj(n).get("placement") == "companion"]
        if gate == "G3":
            used, _, _ = __import__("stage_checks").dependencies(checks.data, True)
            selected_notices = {ref for asset in seq(checks.data.get("assets")) if obj(asset).get("id") in used
                                for ref in seq(obj(asset).get("required_notice_ids")) if isinstance(ref, str)}
            required = [n for n in required if isinstance(n.get("id"), str) and n.get("id") in selected_notices]
        expected_notices = {n.get("id"): n for n in required if isinstance(n.get("id"), str)}
        if not expected_notices:
            return
        companion_reviews = rec.get("companion_notices", [])
        need(isinstance(companion_reviews, list), "companion notice review list required")
        seen = set()
        for entry in seq(companion_reviews):
            entry = obj(entry); ident = entry.get("notice_id")
            valid = isinstance(ident, str) and ident in expected_notices and ident not in seen
            need(valid, "companion notice review unknown/duplicate")
            if not valid: continue
            seen.add(ident)
            need(is_pass_status(entry.get("status")) and substantive(entry.get("observation")), "companion notice actual placement unreviewed")
            path = checks.evidence(entry, label+"companion notice "+ident)
            if path:
                try:
                    content = path.read_text(encoding="utf-8")
                    wording = expected_notices[ident].get("text")
                    need(isinstance(wording, str) and bool(wording.strip()) and normalized(wording) in normalized(content),
                         "companion file omits required notice text")
                except (OSError, UnicodeError, ValueError):
                    need(False, "companion notice UTF-8 file unreadable")
        need(seen == set(expected_notices), "companion notice actual file/review coverage incomplete")

    status = r.get("status")
    if status in ("fail", "failed", "needs_changes", "blocked", "rejected"):
        need(False, "explicit presentation text failure must be resolved")
        return
    if not r or status in (None, "", "pending", "not_reviewed"):
        # Slimmed 2.9.0 gate: do not block on the 17-field three-surface table when omitted;
        # still require non-empty clean captions at G5 and preserve required companion notices.
        if gate == "G5":
            cap_file = obj(checks.data.get("deliverables")).get("captions")
            cap_sha = obj(checks.qa.get("reviewed_sha256")).get("captions")
            if cap_file and cap_sha:
                cap_path = checks.evidence({"file": cap_file, "sha256": cap_sha}, label + "caption")
                if cap_path:
                    try:
                        body = caption_body(cap_path.read_text(encoding="utf-8-sig"), cap_path.suffix)
                        need(bool(normalized(body)), "formal caption file is empty")
                        issue = narration_wording_issue(body)
                        if issue:
                            need(False, "caption " + issue)
                    except (OSError, UnicodeError, ValueError):
                        need(False, "caption UTF-8 text extraction/source unreadable")
        check_companion_notices(r)
        warn("detailed three-surface table omitted/pending (optional; actual caption and visual review govern)")
        return

    need(is_pass_status(status), "actual review failed/unreviewed")
    if viewing.get("sha256") and r.get("media_sha256") != viewing.get("sha256"):
        need(False, "stale media binding")
    if r.get("context_sha256") and r.get("context_sha256") != context_sha256(checks.data, gate):
        warn("context_sha256 differs from current stage digest (advisory)")
    if r.get("inventory_sha256") and checks.data.get("presentation_text") and r.get("inventory_sha256") != digest(checks.data.get("presentation_text")):
        warn("inventory_sha256 differs from presentation_text (advisory)")
    if r.get("actual_media_inspected") is False:
        need(False, "actual media text/voice inspection required; OCR/source-only checks do not qualify")

    channels = SURFACES if gate == "G5" and cover_keys(checks.data) else SURFACES-{"cover"}
    reviews = obj(r.get("channel_reviews"))
    ids = set()
    if reviews:
        for surface, raw_rev in reviews.items():
            review = obj(raw_rev)
            if review.get("status") in ("fail", "failed", "needs_changes", "blocked"):
                need(False, surface + " actual review explicitly failed")
            selected = review.get("item_ids")
            if isinstance(selected, list):
                ids.update(i for i in selected if isinstance(i, str) and i in items)
        missing_surfaces = channels - set(reviews)
        if missing_surfaces:
            warn("channel_reviews omits optional surfaces: " + ", ".join(sorted(missing_surfaces)))
    if r.get("overlay_evidence"):
        validate_overlay_review(checks, gate, viewing, r, items, ids)
    sources = obj(r.get("sources"))
    for surface in ("voiceover", "caption"):
        if not sources.get(surface):
            continue
        path = checks.evidence(sources.get(surface), label+surface)
        expected = (obj(checks.data.get("narration")).get("script_file") if gate != "G3" else None) if surface == "voiceover" else (
            obj(checks.record("visual_frames.animation").get("captions")).get("file") if gate == "G3" else
            obj(checks.data.get("deliverables")).get("captions") if gate == "G5" else None)
        if expected: need(obj(sources.get(surface)).get("file") == expected, surface+" source must bind formal current file")
        if path:
            try:
                raw = path.read_text(encoding="utf-8-sig")
                if surface == "caption": raw = caption_body(raw, path.suffix)
                need(bool(normalized(raw)), surface + " formal text is empty")
                issue = narration_wording_issue(raw)
                if issue:
                    need(False, surface + " " + issue)
                if ids:
                    classified = "".join(item.get("text", "") for ident, item in items.items() if ident in ids and item.get("surface") == surface)
                    if classified and normalized(classified) != normalized(raw):
                        warn(surface + " classified inventory differs from formal source text (advisory)")
            except (OSError, UnicodeError, ValueError): need(False, surface+" UTF-8 text extraction/source unreadable")
    if gate == "G5" and r.get("cover_files"):
        refs = r.get("cover_files"); actual = []
        for ref in seq(refs):
            checks.evidence(ref, label+"cover"); actual.append(obj(ref).get("file"))
        need(isinstance(refs, list) and len(actual) == len(cover_keys(checks.data)) and set(actual) == {
            obj(checks.data.get("deliverables")).get(k) for k in cover_keys(checks.data)}, "requested actual cover versions required")
    check_companion_notices(r)


def _ranges_cover_audio(ranges, min_end, max_end):
    """Verify gapless listening ranges from 0 through actual spoken audio without fabricating silent tails."""
    from stage_checks import number
    if not isinstance(ranges, list) or not ranges or not number(min_end) or not number(max_end):
        return False
    cursor = 0.0
    for span in ranges:
        if not (isinstance(span, list) and len(span) == 2 and all(number(v) for v in span)):
            return False
        a, b = span
        if not (0 <= a <= cursor + 0.05 and a < b and b <= max_end + 0.05):
            return False
        cursor = max(cursor, b)
    return cursor >= min_end - 0.05


def _effective_audio_end(checks, gate, viewing):
    """Allow an intentional silent visual tail (<= 5.0 s) while still rejecting truncated voice."""
    from stage_checks import obj, seq, number
    video_dur = viewing.get("duration")
    if not number(video_dur):
        return None
    candidates = []
    # 1. Actual audio stream duration inside the reviewed viewing media (if probed).
    vfile = viewing.get("file")
    if isinstance(vfile, str) and vfile.strip() and hasattr(checks, "audio_duration"):
        vpath = checks.file_path(vfile)
        if vpath is not None and vpath.is_file():
            stream_dur = checks.audio_duration(vpath)
            if number(stream_dur) and 0 <= video_dur - stream_dur <= 5.05:
                candidates.append(stream_dur)
    # 2. For full roughcut/episode (G2/G5), the bound narration audio file duration.
    if gate != "G3":
        narration = obj(checks.data.get("narration"))
        aid = narration.get("asset_id")
        audio = next((obj(a) for a in seq(checks.data.get("assets")) if obj(a).get("id") == aid), {})
        afile = audio.get("file")
        if isinstance(afile, str) and afile.strip():
            apath = checks.file_path(afile)
            if apath is not None and apath.is_file():
                voice_dur = checks.duration(apath, require_video=False, label="source narration")
                if number(voice_dur) and 0 <= video_dur - voice_dur <= 5.05:
                    candidates.append(voice_dur)
    return min(candidates) if candidates else video_dur


def validate_voice_continuity(checks, gate, viewing):
    import json
    from stage_checks import obj, seq, number, context_sha256, digest, is_pass_status
    substantive = meaningful
    label = gate+" voice continuity "
    def need(ok, message): return checks.need(ok, label+message)
    narration = obj(checks.data.get("narration")); plan = obj(narration.get("delivery_plan"))
    mode = plan.get("mode")
    need(mode in ("continuous_first", "context_preserving_segments"), "continuous-first or verified contextual segmentation required")
    # Pre-recording 4-field delivery_plan.target is optional reference only (2.9.0);
    # actual continuity is governed by the independent reviewer's heard evaluation below.
    target = obj(plan.get("target"))
    if target and (set(target) != VOICE_CRITERIA - {"joins"} or not all(substantive(x) for x in target.values())):
        if hasattr(checks, "warn"):
            checks.warn(label + "optional pre-recording delivery_plan.target is partial/incomplete (advisory)")
    def active_reference(value):
        return bool(value) and (not isinstance(value, dict) or any(value.values()))
    manifest_ref = narration.get("generation_manifest")
    has_manifest = active_reference(manifest_ref)
    manifest = {}
    if has_manifest:
        need(mode == "context_preserving_segments", "actual generation manifest requires contextual segmentation mode")
        need(plan.get("generation_manifest") == manifest_ref, "delivery plan must reference the current generation manifest")
        try:
            path = checks.evidence(manifest_ref, label+"generation manifest")
            if path:
                from evidence_scope import read_formal
                value = read_formal(path, manifest_ref, plan)
                need(isinstance(value, dict), "generation manifest must be an object")
                manifest = obj(value)
        except (OSError, ValueError, RuntimeError):
            need(False, "generation manifest unreadable/unsafe")
        need(type(manifest.get("schema_version")) is int and manifest["schema_version"] == 1 and manifest.get("mode") == "ordered_full_segments",
             "ordered full-segment generation manifest required")
        reason = obj(manifest.get("reason"))
        need(reason.get("kind") in ("interface_limit", "generation_stability", "contextual_retake")
             and substantive(reason.get("note")), "actual segmentation reason must come from the generation manifest")
        try:
            checks.evidence(reason.get("evidence"), label+"manifest segmentation reason")
        except (OSError, ValueError, RuntimeError):
            need(False, "manifest segmentation reason unreadable/unsafe")
    else:
        need(not active_reference(plan.get("generation_manifest")), "delivery plan manifest has no matching narration source")
    if mode == "context_preserving_segments":
        required = ("verified_method", "capability_evidence", "context_handoff")
        if not has_manifest: required = ("technical_limit", *required)
        for key in required:
            need(substantive(plan.get(key)), "segmentation "+key+" required; unverified fixed methods cannot qualify")
    r = obj(obj(checks.record("audio.continuity")).get(gate))
    if not obj(plan.get("target")) and hasattr(checks, "warn"):
        checks.warn(label + "narration.delivery_plan.target omitted (optional reference; actual listening governs)")
    need(is_pass_status(r.get("status")), "failed/unreviewed")
    need(r.get("context_sha256") == context_sha256(checks.data, gate) and r.get("media_sha256") == viewing.get("sha256")
         and r.get("audio_sha256") == narration.get("audio_sha256") and r.get("plan_sha256") == digest(plan), "stale media/audio/target plan")
    VOICE_CONTINUITY_METHODS = (
        "normal_speed_continuous_listening",
        "continuous_playback",
        "frame_and_audio_inspection",
        "separated_av_inspection",
        "segmented_av_inspection",
        "local_audio_inspection",
        "separated_audio_inspection",
        "local_audio_review",
        "digital_audio_inspection",
    )
    from review_impact import evidence_withheld, has_observation
    need(r.get("method") in VOICE_CONTINUITY_METHODS and r.get("actually_heard") is True
         and substantive(r.get("reviewer")) and substantive(r.get("capability")) and substantive(r.get("evidence"))
         and not evidence_withheld(r) and has_observation(r.get("evidence"), record=r, citation=True),
         "actual complete audio inspection required; same speaker/seed/ASR/decoding is insufficient")
    audio_end = _effective_audio_end(checks, gate, viewing)
    video_end = viewing.get("duration")
    ranges_ok = (r.get("ranges") == viewing.get("ranges")
                 or _ranges_cover_audio(r.get("ranges"), audio_end, video_end))
    need(ranges_ok, "listening must cover complete actual audio track")
    criteria = obj(r.get("criteria"))
    need(set(criteria) == VOICE_CRITERIA, "tone/rhythm/rate/loudness/joins criteria required")
    for key in VOICE_CRITERIA:
        item = obj(criteria.get(key))
        need(is_pass_status(item.get("status")) and substantive(item.get("observation")) and substantive(item.get("evidence")), key+" failure cannot be offset by technical checks")
    episode_shots = seq(checks.data.get("shots"))
    shots = [obj(s).get("id") for s in episode_shots if isinstance(obj(s).get("id"), str)]
    if gate == "G3":
        _, selected, _ = __import__("stage_checks").dependencies(checks.data, True)
        intervals = seq(checks.record("visual_frames.animation").get("shot_intervals"))
    else:
        selected = set(shots)
        intervals = [{"shot_id": obj(s).get("id"), **{k: obj(obj(s).get("shotbook")).get(k) for k in ("start", "end")}} for s in episode_shots]
    cursor = 0; timeline = []; boundaries = {}; valid_timeline = bool(intervals)
    for interval in intervals:
        interval = obj(interval); ident = interval.get("shot_id"); start, end = interval.get("start"), interval.get("end")
        valid = (isinstance(ident, str) and ident in shots and ident not in timeline and number(start) and number(end)
                 and number(viewing.get("duration")) and abs(start-cursor) <= .05 and start < end <= viewing["duration"]+.05)
        need(valid, "current-media shot timeline missing/invalid; self-reported transition times are insufficient")
        valid_timeline &= valid
        if valid:
            if timeline: boundaries[(timeline[-1], ident)] = start
            timeline.append(ident); cursor = end
    need(valid_timeline and selected <= set(timeline) and number(viewing.get("duration")) and abs(cursor-viewing["duration"]) <= .05,
         "current-media shot timeline must cover complete reviewed media and selected shots")
    # Full current-media listening above covers ordinary picture cuts. A cut
    # is not an audio splice and does not require its own pass ledger row.
    # Retain validation of any supplied targeted/legacy cut observations;
    # actual source-segment joins remain in source_listen_review.
    transitions = r.get("transitions", [])
    need(isinstance(transitions, list), "transition observations must be a list when supplied")
    expected = set(boundaries); found = set()
    for row in seq(transitions):
        row = obj(row); pair = (row.get("from_shot"), row.get("to_shot"))
        if not all(isinstance(v, str) for v in pair): need(False, "transition shot IDs invalid"); continue
        need(pair in expected and pair not in found, "transition missing/duplicate/irrelevant"); found.add(pair)
        at = row.get("at"); span = row.get("listen_range")
        need(number(at) and isinstance(span, list) and len(span) == 2 and all(number(x) for x in span)
             and number(viewing.get("duration")) and 0 <= span[0] < at < span[1] <= viewing["duration"]+.001,
             "cross-shot listening must actually straddle current-media boundary")
        need(pair in boundaries and number(at) and abs(at-boundaries.get(pair, 0)) <= .001,
             "transition time must match actual current-media shot boundary")
        need(row.get("status") == "pass" and substantive(row.get("observation")) and substantive(row.get("evidence")), "cross-shot change failed/unreviewed")
    if mode == "context_preserving_segments":
        segments = plan.get("segments"); need(isinstance(segments, list) and len(segments) >= 2, "segmented source/context records required")
        source_segments = seq(manifest.get("segments"))
        if has_manifest:
            need(isinstance(manifest.get("segments"), list) and len(source_segments) >= 2
                 and [obj(s).get("id") for s in seq(segments)] == [obj(s).get("id") for s in source_segments],
                 "delivery segments must match generation manifest IDs and order")
        previous = None
        for index, segment in enumerate(seq(segments)):
            segment = obj(segment)
            for key in ("id", "context_before", "context_after", "handoff_evidence"):
                need(substantive(segment.get(key)), "segment "+key+" required")
            source = obj(source_segments[index]) if index < len(source_segments) else {}
            for plan_key, source_key in (("script", "input"), ("audio", "output")):
                ref = source.get(source_key) if has_manifest else segment.get(plan_key)
                if has_manifest:
                    for declared_key in (plan_key, source_key):
                        if declared_key in segment:
                            need(segment[declared_key] == ref, "delivery segment "+declared_key+" differs from generation manifest source/hash")
                try:
                    checks.evidence(ref, label+"segment "+plan_key)
                except (OSError, ValueError, RuntimeError):
                    need(False, "segment "+plan_key+" unreadable/unsafe")
            if previous is not None:
                need(segment.get("context_before") == previous.get("context_after"), "segment narrative context handoff mismatch")
            previous = segment
