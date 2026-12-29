"""Classify declared review evidence. No inference about unseen media or authority."""
from enum import Enum
import re
import unicodedata

HARD_LEVELS = {"p0", "blocker", "critical", "severe"}
MINOR_LEVELS = {"p2", "p3", "minor", "polish", "suggestion", "advisory"}
HARD_CATEGORIES = {
    "rights", "permission", "false_causality", "key_action_obscured", "severe_av_desync",
    "obvious_distortion", "release_risk", "masked_core_speech", "visual_degradation_or_fake_motion",
    "scientific_causality_error", "core_action_unreadable_or_severe_av_desync",
    "rights_privacy_spend_or_release_violation",
}
REQUIREMENTS = {
    "wrong_version", "hard_requirement", "missing_content", "production_disclaimer", "safety",
    "source_error", "science_error", "factual_error", "missing_premise", "undefined_referent",
    "comprehension_failure", "audiovisual_break", "voice_downgrade", "impossible_motion",
    "obvious_intersection", "disconnection", "procedural_toy_vehicle_or_host",
}
IMPACT_KEYS = {"science_misleading", "delivery_visible", "core_broken", "rights_or_release_risk"}


def structured_impact(record):
    if "impact_version" not in record:
        return False
    if type(record["impact_version"]) is not int or record["impact_version"] != 1:
        raise ValueError("Unsupported impact_version")
    return True


class Evidence(Enum):
    """What the text reports. File binding and reviewer independence are separate checks."""
    OBSERVATION = "observation"
    NOT_DETECTED = "not_detected"
    UNAVAILABLE = "unavailable"
    UNCLEAR = "unclear"

    @property
    def established(self):
        return self in (Evidence.OBSERVATION, Evidence.NOT_DETECTED)


# Interpret the object of a negative statement before interpreting its result.
# Not seeing the sample means no check. Not seeing a flaw in the sample is a result.
_SOURCE = r"(?:sample|footage|clip|preview|film|recording|video|audio|sound|narration|file|source|media|material|review|inspection|playback|evidence)"
_SOURCE_ZH = r"(?:样片|原片|片段|视频|画面|音频|音轨|录音|素材|文件|回放|记录|证据|审查|核验|数据)"
_DENIED = r"(?:not|never|unable to|cannot|can t|couldn t|didn t|haven t|hasn t)(?: actually| yet| been| be| able to)*"
_NO_CHECK = re.compile(
    rf"\b(?:{_SOURCE} (?:is |was |still |remains |has been )*(?:missing|absent|incomplete|"
    rf"{_DENIED} (?:supplied|provided|performed|done|seen|heard|received|delivered))"
    rf"|(?:no|without) (?:access to )?(?:the )?{_SOURCE}(?: available| supplied| provided| received|$)"
    rf"|{_DENIED} (?:available|accessible|review(?:ed)?|check(?:ed)?|tested|verif(?:y|ied)|inspect(?:ed)?|"
    r"viewed|watch(?:ed)?|assessed|evaluated|confirm|listen|access(?:ed)?|play(?:ed)?|opened)"
    r"|not yet (?:been )?(?:seen|heard)|(?:have|has|had) not (?:seen|heard)(?: it|$)"
    r"|(?:^|phone |replay )not (?:seen|heard)"
    r"|no (?:evidence of |actual )?(?:review|inspection|verification|assessment|playback|listening|observation|evaluation|access)"
    r"|unreviewed|unverified|unchecked|unavailable|inaccessible|no evidence(?! of )|missing evidence|evidence missing"
    r"|pending|unknown|tbd|todo)\b")
_NO_CHECK_ZH = re.compile(
    r"(?:未|没有|没|无法|不能)(?:能够?|机会|有机会)?(?:经|实际|实)?"
    r"(?:审|核|验|[看听](?!见|到|出)|查看|复查|查证|确认|检查|观察(?!到)|测|观看|播放|获取|拿到|收到|访问|打开)"
    rf"|{_SOURCE_ZH}(?:仍|尚)?(?:不可用|缺失|不全|未提供|未送达|无法访问|无法取得|[拿收]不到)"
    rf"|[看听拿收]不到(?:该|这段)?{_SOURCE_ZH}(?!中|里|上|内|的)"
    r"|待(?:审|查|验|核|补|测|样验|实看|实听|回看|播放)|未知|(?:没有|暂无|无|缺少|缺乏)(?:证据|听感)")
_UNCERTAIN = re.compile(
    r"\b(?:not sure|unsure|unclear|uncertain|inconclusive|maybe|cannot tell|can t tell|"
    r"(?:don t|do not) know|can t say)\b|(?:不确定|说不准|不清楚|无法判断|无法确定|难以判断|看不清楚是否)")
_NEGATIVE = re.compile(
    r"\b(?:not (?:be )?(?:visible|audible|perceptible|detectable|seen|heard|detected|found|observed)"
    r"|(?:did not|didn t|could not|couldn t|cannot|can t) (?:see|hear|detect|find|notice)"
    r"|no (?:visible|audible|evidence of) \w+"
    r"|no (?:contact|graze|clipping|overlap|interference|defect|artifact|distortion)s?)\b"
    r"|(?:未|没|没有)(?:能)?(?:[看听][见到]|观察到|发现|检出|见到|察觉到)|[看听]不[到见](?=.)|未见|不可见")
_NEGATED_EFFECT = re.compile(
    r"\b(?:not|never|didn t) (?:obscure|hide|cover|mask|block|overlap|touch|interfere|affect|change|distort|clip)\w*\b"
    r"|(?:没有|没|未)(?:再|明显的?|发生|出现|产生|造成|影响|妨碍|遮|挡|穿|接触|碰|擦|重叠|错位|变化|异常)")


def _source_unchecked(text):
    """Resolve negation against the input or the observed feature in each clause."""
    for clause in re.split(r"[,;.!?，。；！？\n]", text):
        words = " ".join(re.findall(r"[^\W_]+", clause))
        if re.search(rf"\b{_SOURCE}\b", words) and re.search(rf"\b{_DENIED}\b", words):
            result = _NEGATIVE.search(words)
            if not result:
                if not _NEGATED_EFFECT.search(words):
                    return True
                continue
            # In "did not see the scratch in the clip", the clip is the
            # viewing context. In "did not see the exported clip" it is the object.
            before, after = words[:result.start()].strip(), words[result.end():].strip()
            target = re.split(r"\b(?:in|at|on|during|from|when)\b", after, 1)[0].strip()
            if (re.search(rf"\b{_SOURCE}$", target)
                    or re.search(rf"\b{_SOURCE}(?: (?:is|was|were|are|itself|still|could|can))*$", before)):
                return True
        compact = words.replace(" ", "")
        if re.search(rf"{_SOURCE_ZH}|声音|旁白", compact) and re.search(r"没|未|无法|不能|缺少|不[到见]|不可", compact):
            result = _NEGATIVE.search(compact)
            # The head of the object matters. In 未听到旁白爆音 the absent object
            # is clipping, whereas 未听到旁白 denies access to the narration.
            if result and re.search(rf"(?:{_SOURCE_ZH}|声音|旁白)$", compact[result.end():]):
                return True
            if not result and not _NEGATED_EFFECT.search(compact):
                return True
    return False


# Look for an identifiable measurement, source, state or relationship. Legacy
# review references are citations, not observations of playback in themselves.
_REFERENCE = re.compile(
    r"(?:sha256[: ]*)?[0-9a-f]{64}|(?:photo|frame|figure|fig|table|page|section|trace|log|drawing|reference|receipt)"
    r"\s+[\w.-]+|[^\s]+\.(?:png|jpe?g|pdf|json|csv|txt|mp4)|第?\d+[页帧]|(?:图号|图纸|照片)\s*[\w.-]+")
_MEASUREMENT = re.compile(
    r"\d+(?:\.\d+)?\s*(?:px|cm|mm|nm|m|ms|hz|db|fps|rpm)\b|"
    r"\d+(?:\.\d+)?\s*(?:毫米|厘米|像素|毫秒|度)|(?:示波器|测量|实测).+")
_RESULT = re.compile(
    r"\b(?:visib\w*|readab\w*|audib\w*|legib\w*|imperceptible|traceable|intelligible|clear|stable|"
    r"continuous|synchron\w*|motion|silent|silence|measur\w*|align\w*|contact|timing|clearance|"
    r"hidden|static|opaque|overlap\w*|obscur\w*|occlu\w*|mask\w*|preserv\w*|kept|remain\w*|"
    r"match\w*|unchanged|throughout|movement|track\w*|cold read|in sync)\b"
    r"|可见|可读|可辨|清晰|清楚|连续|正常|对齐|遮|静叠|重叠|稳定|跟踪|轨迹|运动|同步|"
    r"音量|听清|无声|不影响|不变|一致|间隙|公差|完整|未变|读懂|实测|符合")
_CONTEXT = re.compile(
    r"\b(?:i|we|it|this|the|a|an|is|are|was|were|have|has|had|been|on|at|in|and|for|of|it s|"
    r"maybe|probably|perhaps|seems?|looks?|appears?|all|very|just|fine|good|ok(?:ay)?|normal|"
    r"pass(?:ed)?|approved|done|completed?|confirmed|visual|verdict|status|"
    r"checked|reviewed|verified|watched|seen|inspected|phone|mobile|sample|clip|video|playback|replay|1x)\b"
    r"|(?:大概|可能|似乎|好像|应该|看起来|还行|没问题|正常|不确定|说不准|不清楚|"
    r"已|经|完成|通过|确认|检查|复核|核实|校验|看过|审过|回看|回放|手机|样片|原速|了)")


def evidence_withheld(record):
    """An explicit missing check vetoes credit, even with a pass or a matching digest."""
    return (record.get("missing_evidence") is True or record.get("state") == "pending_evidence"
            or record.get("verified") is False or record.get("evidence_verified") is False
            or str(record.get("status", "")).strip().casefold() in
            {"pending", "unreviewed", "unverified", "unavailable", "incomplete", "unknown"})


def evidence_state(value, *, record=None, citation=False):
    """Classify one declaration without letting a positive flag override the body."""
    if record is not None and evidence_withheld(record):
        return Evidence.UNAVAILABLE
    if not isinstance(value, str):
        return Evidence.UNAVAILABLE
    text = unicodedata.normalize("NFKC", value).casefold()
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    words = " ".join(re.findall(r"[^\W_]+", text))
    key = words.replace(" ", "")
    if key in {"", "na", "none", "nil", "null", "pass", "ok", "todo", "tbd", "placeholder",
               "unknown", "pending", "unreviewed", "unverified", "notapplicable", "notavailable",
               "noevidence", "unchecked", "未审", "未验", "未看", "未听", "未知", "无", "暂无",
               "待审", "待验", "待补", "待定", "待样验", "未核实", "未确认", "无证据", "缺证",
               "待观察", "未完成", "无样", "不适用", "无资料", "未提供", "unavailable", "unassessed",
               "notdone", "notprovided", "missing", "notyet", "notknown", "noproof"}:
        return Evidence.UNAVAILABLE
    if _NO_CHECK.search(words) or _NO_CHECK_ZH.search(key) or _source_unchecked(text):
        return Evidence.UNAVAILABLE
    if _UNCERTAIN.search(words):
        return Evidence.UNCLEAR
    if _NEGATIVE.search(words) or _NEGATED_EFFECT.search(words):
        return Evidence.NOT_DETECTED
    if _REFERENCE.fullmatch(text.strip()):
        return Evidence.OBSERVATION if citation else Evidence.UNCLEAR
    if _MEASUREMENT.search(text):
        return Evidence.OBSERVATION
    detail = _CONTEXT.sub(" ", words).split()
    if not detail or re.fullmatch(_SOURCE, " ".join(detail)) or re.fullmatch(_SOURCE_ZH, "".join(detail)):
        return Evidence.UNCLEAR
    if _RESULT.search(words) or citation:
        return Evidence.OBSERVATION
    # Keep open-ended descriptions such as a measured relation or a diagnosis,
    # without requiring particular playback terminology or a fixed unit.
    subject = re.sub(rf"\b{_SOURCE}\b|{_SOURCE_ZH}", " ", " ".join(detail)).strip()
    if len(subject.split()) >= 2 or re.search(r"[\u3400-\u9fff]{4,}", subject):
        return Evidence.OBSERVATION
    return Evidence.UNCLEAR


def has_observation(value, *, complete=True, record=None, citation=False):
    """Only an open risk may cite a concrete basis alongside incomplete coverage."""
    if complete:
        return evidence_state(value, record=record, citation=citation).established
    if not isinstance(value, str):
        return False
    return any(evidence_state(part, citation=citation).established
               for part in re.split(r"[,;:，。；：\n]", value))


def classify(item, *, structured=False):
    """Return a disposition, keeping missing prerequisites separate from sample questions."""
    structured = structured_impact(item) or structured
    severity = str(item.get("severity") or "").strip().casefold()
    category = str(item.get("category") or "").strip().casefold()
    state = item.get("state", "finding")
    if state not in ("finding", "pending_sample", "pending_evidence"):
        raise ValueError("invalid finding state")
    if severity not in HARD_LEVELS | MINOR_LEVELS | {"", "p1"}:
        raise ValueError("unrecognized severity")
    checks = item.get("impact_checks", {})
    if "impact_checks" in item:
        if (not isinstance(checks, dict) or set(checks) != IMPACT_KEYS or
                any(v is not None and type(v) is not bool for v in checks.values())):
            raise ValueError("impact_checks requires all four Boolean or null answers")
        harmless = (checks["delivery_visible"] is not None
                    and all(checks[k] is False for k in IMPACT_KEYS - {"delivery_visible"}))
        if not has_observation(item.get("evidence"), complete=harmless, record=item):
            raise ValueError("impact_checks requires the observed evidence or concrete risk basis")

    confirmed = (category in HARD_CATEGORIES
                 or any(checks.get(k) is True for k in IMPACT_KEYS - {"delivery_visible"}))
    if confirmed:
        if structured and not has_observation(item.get("evidence") or item.get("issue"), citation=True):
            raise ValueError("Identify the specific harm and its basis for P0")
        return "blocker"
    if (category in REQUIREMENTS or any(item.get(k) is True for k in
            ("invalidates_downstream", "invalidates_all_following", "hard_requirement", "wrong_version"))):
        return "pending_requirement"
    if severity in HARD_LEVELS or item.get("accumulates_to_blocker") is True:
        if structured:
            raise ValueError("Identify one of the four actual harms for P0")
        # Retain the stop on an unclassified legacy report without inventing a grade.
        return "pending_evidence"
    if (state == "pending_evidence" or category == "missing_evidence" or item.get("missing_evidence") is True
            or any(checks.get(k, False) is None for k in ("science_misleading", "rights_or_release_risk"))):
        return "pending_evidence"
    disposition = str(item.get("disposition") or "").strip().casefold()
    advisory = (severity == "p3" or disposition == "suggest_only"
                or (item.get("preference_only") is True and not disposition))
    if structured and not checks and (not advisory or severity in ("p1", "p2") or state == "pending_sample"):
        raise ValueError("Use all four impact_checks for current sample or batch records")
    if (state == "pending_sample" or severity == "p1" or checks.get("core_broken", False) is None
            or checks.get("delivery_visible", False) is None):
        return "pending_sample"
    # Older records have no impact matrix. Preserve explicit minor and preference labels.
    if not checks and "evidence" in item and not has_observation(item["evidence"], record=item, citation=True):
        return "pending_evidence"
    if not checks and not severity and not advisory and item.get("disposition") != "batch_fix":
        return "pending_evidence"
    return "minor"
