"""Bind selection to the series duplicate lookup only."""
import hashlib
import json
import re

if __package__:
    from . import topic_index
else:
    import topic_index


def obj(x):
    return x if isinstance(x, dict) else {}


def seq(x):
    return x if isinstance(x, list) else []


def meaningful(x):
    return isinstance(x, str) and x.strip().casefold() not in {"", "todo", "pending", "tbd", "unknown", "n/a", "none", "pass", "ok", "待定", "待补", "待审", "未审", "待验", "未验", "待核", "不适用", "未核实", "未完成", "无", "通过", "涨知识", "有趣", "提高兴趣"}


def selection_context_sha256(data):
    brief = obj(data.get("brief")); card = obj(brief.get("topic_selection"))
    refs = seq(card.get("source_ids"))
    payload = {"topic": obj(data.get("topic")).get("current"),
               "audience": brief.get("audience"), "prior_knowledge": obj(brief.get("audience_start")).get("assumed_knowledge"),
               "answer": brief.get("one_sentence_answer"), "payoff": obj(brief.get("understanding_targets")).get("transfer"),
               "card": {k: v for k, v in card.items() if k != "review"},
               "sources": [s for s in seq(data.get("sources")) if obj(s).get("id") in refs]}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _verified_overlap(warning, candidate):
    """Recheck the recorded row with the producer's logic, never a live archive path."""
    rec = obj(warning)
    sources = ("topic_index", "local_episodes", *(folder for folder, _ in topic_index.STORAGE_BUCKETS))
    fields = ("topic", "title", "slug", "mechanisms", "collection", "status", "date", "notes")
    if (rec.get("match_type") != "possible_overlap" or rec.get("source") not in sources
            or not all(isinstance(rec.get(k), str) for k in fields)
            or not any(meaningful(rec[k]) for k in ("topic", "title", "slug"))
            or (rec["source"] != "topic_index" and not meaningful(rec["slug"]))):
        return False
    return (not topic_index.matches_query(candidate["query"], rec)
            and topic_index.match_topic(candidate["topic"], candidate["title"], candidate["slug"],
                                        candidate["mechanisms"], rec) == "possible_overlap")


def series_check_issue(check, *, topic, question, mechanisms):
    """Keep archive coverage distinct from the public saturation assessment."""
    row = obj(check)
    status = row.get("status")
    count = row.get("index_count")
    if row.get("duplicate") is True or status == "duplicate":
        return "series lookup found an existing episode"
    if row.get("index_exists") is not True or type(count) is not int or count < 1:
        return "series index unchecked or empty"
    if not meaningful(row.get("index_path")) or row["index_path"].strip().startswith("<"):
        return "series lookup missing index metadata; rerun check-duplicate"
    matches, warnings = row.get("matches"), row.get("warnings")
    if row.get("duplicate") is not False or not isinstance(matches, list) or not isinstance(warnings, list):
        return "series lookup requires duplicate=false and explicit matches and warnings lists; rerun check-duplicate"
    if status == "possible_overlap":
        if matches:
            return "series lookup found duplicate matches, not just a possible overlap"
        if (not warnings or row.get("distinct_angle_verified") is not True
                or not meaningful(row.get("note")) or row["note"].strip().startswith("<")):
            return "series lookup unresolved or missing the reviewed distinction"
    elif status != "clear":
        return "series lookup unresolved or missing the reviewed distinction"
    elif matches or warnings:
        return "series lookup clear contradicts recorded matches or warnings"

    # Bind actual check-duplicate output to the pitch, not a packaging title or optional slug.
    candidate = obj(row.get("candidate"))
    for name, expected in (("topic", topic), ("title", question)):
        if (not isinstance(expected, str) or not expected.strip() or expected.strip().startswith("<")
                or not isinstance(candidate.get(name), str)
                or candidate[name].strip() != expected.strip()):
            return f"series lookup candidate {name} missing or different; rerun check-duplicate"

    # CLI reports one string; the decision stores a list. Preserve case and signs.
    def keywords(value):
        return {k.strip() for k in re.split(r"[、,，;；]", value) if k.strip()}

    recorded = candidate.get("mechanisms")
    if (not isinstance(mechanisms, list) or not isinstance(recorded, str)
            or not all(isinstance(k, str) and k.strip() and not k.strip().startswith("<") for k in mechanisms)):
        return "series lookup candidate mechanisms required; rerun check-duplicate"
    expected_keys = keywords("、".join(mechanisms))
    if keywords(recorded) != expected_keys:
        return "series lookup candidate mechanisms differ; rerun check-duplicate"
    if not all(isinstance(candidate.get(field), str) for field in ("slug", "query")):
        return "series lookup candidate missing slug or query strings; rerun check-duplicate"
    if (not all(_verified_overlap(w, candidate) for w in warnings)
            or sum(w["source"] == "topic_index" for w in warnings) > count):
        return "series lookup warnings do not substantiate possible_overlap; rerun check-duplicate"
    return None


def validate_topic_selection(checks):
    """Apply the same duplicate check at planning and render entry."""
    data = checks.data
    card = obj(obj(data.get("brief")).get("topic_selection"))
    current = obj(obj(data.get("topic")).get("current"))
    if card.get("selection_origin") == "user_requested":
        # Preserve the existing verified explicit commission path for requested remakes.
        checks.evidence(card.get("user_request_evidence"), "topic selection original user request")
        checks.need(meaningful(card.get("user_request_reference")) and meaningful(card.get("scope_reason")),
                    "topic selection: user-requested topic needs original scope and explanation rationale")
        return
    topic = card.get("topic", current.get("subject"))
    if current.get("subject") is not None:
        checks.need(topic == current["subject"], "topic selection: series lookup subject differs from current topic")
    issue = series_check_issue(card.get("duplicate_check"), topic=topic,
                               question=current.get("question"), mechanisms=card.get("mechanisms", []))
    if issue:
        checks.need(False, "topic selection: " + issue)
