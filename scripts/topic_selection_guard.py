"""Editorial selection evidence only. No prediction of audience interest or popularity."""
import hashlib
import json
import re
from urllib.parse import parse_qs, urlparse
from datetime import date

if __package__:
    from . import topic_index
    from .title_wording import title_subject_for, title_wording_issue
else:
    import topic_index
    from title_wording import title_subject_for, title_wording_issue

LIMITS = "Topic checks verify a declared editorial decision and its inputs, not real audience interest, scientific truth or production approval."
DISQUALIFIERS = {"common_knowledge_only", "definition_only", "title_only_change", "asset_led", "unsupported_hook", "no_explanatory_payoff", "unvisualizable", "unfeasible", "specialist_only_hook", "no_viewer_entry"}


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
    if meaningful(row.get("editorial_exclusion")):
        return "series lookup reports an excluded editorial subject"
    if row.get("duplicate") is True or status == "duplicate":
        return "series lookup found an existing episode"
    if row.get("index_exists") is not True or type(count) is not int or count < 1:
        return "series index unchecked or empty"
    if ("editorial_exclusion" not in row or row["editorial_exclusion"] is not None
            or not meaningful(row.get("index_path")) or row["index_path"].strip().startswith("<")):
        return "series lookup missing or invalid exclusion or index metadata; rerun check-duplicate"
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
        if (not meaningful(expected) or expected.strip().startswith("<")
                or not isinstance(candidate.get(name), str)
                or candidate[name].strip() != expected.strip()):
            return f"series lookup candidate {name} missing or different; rerun check-duplicate"

    # CLI reports one string; the decision stores a list. Preserve case and signs.
    def keywords(value):
        return {k.strip() for k in re.split(r"[、,，;；]", value) if k.strip()}

    recorded = candidate.get("mechanisms")
    if (not seq(mechanisms) or not isinstance(recorded, str)
            or not all(meaningful(k) and not k.strip().startswith("<") for k in mechanisms)):
        return "series lookup candidate mechanisms required; rerun check-duplicate"
    expected_keys = keywords("、".join(mechanisms))
    if not expected_keys or keywords(recorded) != expected_keys:
        return "series lookup candidate mechanisms differ; rerun check-duplicate"
    if not all(isinstance(candidate.get(field), str) for field in ("slug", "query")):
        return "series lookup candidate missing slug or query strings; rerun check-duplicate"
    if (not all(_verified_overlap(w, candidate) for w in warnings)
            or sum(w["source"] == "topic_index" for w in warnings) > count):
        return "series lookup warnings do not substantiate possible_overlap; rerun check-duplicate"
    return None


def editorial_subject_fields(screen):
    """Screen the proposed mechanism, not comparisons, prior feedback or rejected rivals."""
    details = obj(screen)
    review = obj(details.get("depth_review"))
    engineering = obj(details.get("engineering_reach"))
    return (
        details.get("everyday_incident"), details.get("visible_test"), details.get("causal_link"),
        obj(details.get("daily_reach")).get("routine"), review.get("everyday_change"),
        engineering.get("tracked_subject"), engineering.get("visible_difference"),
        engineering.get("decisive_frame"),
        *(obj(link).get("mechanism") for link in seq(review.get("dependencies"))),
    )


def _decode_unreserved(path):
    """Decode once, without turning encoded delimiters into path structure."""
    def decode(match):
        char = chr(int(match[1], 16))
        return char if char.isascii() and (char.isalnum() or char in "-._~") else match[0]

    return re.sub(r"%([0-9A-Fa-f]{2})", decode, path)


def editorial_screen_errors(screen, question=None, *, title_subject=None):
    """Structural evidence check only. The editor must inspect each source and judge the claim."""
    errors = []
    if issue := title_wording_issue(question, title_subject=title_subject):
        errors.append(issue)
    if not isinstance(screen, dict) or not screen:
        return errors + ["editorial_screen required before suggesting or selecting an open topic"]

    def filled(value):
        return meaningful(value) and not value.strip().startswith("<")

    def distinct(values):
        return {"".join(c for c in v.casefold() if c.isalnum()) for v in seq(values) if filled(v)} - {""}

    def source_key(value):
        if not filled(value):
            return ""
        value = value.strip()
        if value.startswith("evidence:") and filled(value[9:]):
            return value
        try:
            parsed = urlparse(value)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                return ""
            host = parsed.hostname.rstrip(".").removeprefix("www.")
            path = parsed.path.strip("/")
            parts = path.split("/")
            if host in ("youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "youtube-nocookie.com"):
                video = ""
                if host == "youtu.be" and len(parts) == 1:
                    video = parts[0]
                elif path == "watch":
                    ids = set(parse_qs(parsed.query, keep_blank_values=True).get("v", []))
                    if len(ids) == 1:
                        video = ids.pop()
                elif len(parts) == 2 and parts[0] in ("shorts", "embed", "live"):
                    video = parts[1]
                return "youtube:" + video if re.fullmatch(r"[A-Za-z0-9_-]{11}", video) else ""
            if host in ("douyin.com", "m.douyin.com", "iesdouyin.com", "m.iesdouyin.com"):
                match = re.fullmatch(r"(?:share/)?video/([0-9]+)", path)
                modal_ids = parse_qs(parsed.query).get("modal_id", [])
                video_ids = set(modal_ids + ([match[1]] if match else []))
                if len(video_ids) == 1 and re.fullmatch(r"[0-9]+", next(iter(video_ids))):
                    return "douyin:" + next(iter(video_ids))
                return ""
            if host in ("v.douyin.com", "b23.tv", "bili2233.cn"):
                return ""  # Resolve the short link before claiming a distinct work.
            if host in ("bilibili.com", "m.bilibili.com"):
                path = _decode_unreserved(path)
                if re.match(r"video(?:/|%|$)", path, re.IGNORECASE):
                    match = re.fullmatch(r"video/(BV[A-Za-z0-9]{10}|av[0-9]+)", path)
                    return "bilibili:" + match[1] if match else ""
            if path:
                return host + "/" + path
        except ValueError:
            pass
        return ""

    for field in ("everyday_incident", "expected_result", "visible_test", "new_judgment",
                  "strongest_objection", "why_it_survives", "coverage_limits"):
        if not filled(screen.get(field)):
            errors.append("editorial_screen needs " + field)
    # Older daily cards need no migration. Engineering is a separate evidence
    # path, never an optional frequency value that relaxes the daily test.
    engineering = screen.get("engineering_reach") is not None
    reach_key = "engineering_reach" if engineering else "daily_reach"
    reach = obj(screen.get(reach_key))
    if engineering:
        if screen.get("daily_reach") is not None:
            errors.append("choose one of daily_reach or engineering_reach")
        if reach.get("audience") != "general_public":
            errors.append("engineering_reach needs an immediately legible general-public situation")
        fields = ("familiar_situation", "tracked_subject", "visible_difference", "decisive_frame")
        reach_claims = distinct([reach.get(k) for k in fields])
        if (len(reach_claims) != len(fields)
                or reach_claims & distinct([screen.get("everyday_incident"), question])):
            errors.append("engineering_reach needs a distinct familiar_situation, tracked_subject, visible_difference and decisive_frame")
    else:
        if reach.get("audience") != "general_public" or reach.get("frequency") not in ("daily", "most_days"):
            errors.append("daily_reach needs a general-public experience on most days, not an occasional or niche activity")
        reach_claims = distinct([reach.get("routine"), reach.get("basis")])
        if len(reach_claims) != 2 or reach_claims & distinct([screen.get("everyday_incident"), question]):
            errors.append("daily_reach needs the common routine and a separate basis for how widely the outcome recurs")
    support = source_key(reach.get("source"))
    if not support or support == source_key(screen.get("incident_source")) or not filled(reach.get("inspected_at")):
        errors.append(reach_key + " needs an inspected source independent of the single incident")
    # Structural checks only. Compare the original replies separately.
    if distinct([question]) == {"自动扶梯到了出口两级台阶怎么就齐平了"}:
        errors.append("retired automatic pitch: a single motion already explains the result")
    votes = obj(screen.get("independent_review"))
    audience, technical = (obj(votes.get(role)) for role in ("audience", "technical"))
    ids = [votes.get("proposer_id"), audience.get("agent_id"), technical.get("agent_id")]
    if not all(filled(x) for x in ids) or len({x.strip().casefold() for x in ids}) != 3:
        errors.append("independent review requires distinct proposer, audience and technical agents")
    refs = [v.get("reply_ref") for v in (audience, technical)]
    if not all(filled(x) and x.startswith("evidence:") and filled(x[9:]) for x in refs) or len(distinct(refs)) != 2:
        errors.append("independent review needs two separate evidence: reply references")
    for role, vote, fields in (
        ("audience", audience, ("scene", "curiosity", "swipe_reason")),
        ("technical", technical, ("strongest_answer", "failed_prediction", "observation", "interaction")),
    ):
        if vote.get("question") != question or vote.get("verdict") != "pass":
            errors.append(f"independent {role} approval required for this exact question")
        claims = distinct([vote.get(field) for field in fields])
        if len(claims) != len(fields) or "" in claims or claims & distinct([question]):
            errors.append(f"independent {role} review needs separate " + ", ".join(fields))
    if audience.get("title_only") is not True:
        errors.append("audience review must see the title alone")
    if technical.get("settles_question") is not False:
        errors.append("strongest one-sentence answer settles the question or was not tested")
    if technical.get("strongest_answer") != screen.get("first_explanation"):
        errors.append("first_explanation must match the independent strongest answer")
    if screen.get("single_reveal_sufficient") is not False:
        errors.append("single-reveal or unreviewed explanation cannot qualify")
    depth_fields = ("first_explanation", "unresolved_result", "causal_link", "new_judgment")
    if len(distinct([screen.get(k) for k in depth_fields])) != len(depth_fields):
        errors.append("depth test needs a distinct first explanation, unresolved result, causal link and prediction")
    # An outline row, stand-alone pitch and production record all use this test.
    # Evidence for a necessary mechanism includes the observable loss without it.
    review = obj(screen.get("depth_review"))
    if not review:
        errors.append("depth_review required for every editorial question, including outlines")
    else:
        if not distinct([question]) or distinct([question]) != distinct([review.get("question")]):
            errors.append("depth review missing or bound to a different question")
        change = distinct([review.get("everyday_change")])
        if not change or change & (reach_claims | distinct([question, screen.get("visible_test")])):
            errors.append("depth needs an everyday_change outside the demonstration that tests the first explanation")
        if len(distinct([screen.get("expected_result"), screen.get("unresolved_result"), screen.get("new_judgment")])) != 3:
            prediction = "intuitive" if engineering else "everyday"
            errors.append(f"depth needs a failed {prediction} prediction, a contrasting result and a new judgment")
        if review.get("disqualifiers") != []:
            errors.append("depth disqualifiers or incomplete review block this question")
        links = seq(review.get("dependencies"))
        claims = [obj(link).get(field) for link in links for field in ("mechanism", "loss_if_removed")]
        repeated = distinct([screen.get(k) for k in depth_fields]) | distinct([question])
        contrast = review.get("contrast")
        if len(links) == 1:
            # One principle can teach a new prediction through a real controlled contrast.
            pair = obj(contrast)
            outcomes = [pair.get(k) for k in ("baseline", "changed")]
            if (len(distinct(outcomes)) != 2 or not source_key(pair.get("source"))
                    or not filled(pair.get("inspected_at"))):
                errors.append("depth needs two indispensable mechanisms or one with an inspected contrast")
        elif contrast is not None:
            errors.append("use contrast with exactly one dependency")
        if (not links or len(distinct(claims)) != len(claims)
                or distinct(claims) & repeated):
            errors.append("depth needs indispensable mechanisms with distinct losses if removed")
        anchors = set()
        for i, link in enumerate(links, 1):
            key = source_key(obj(link).get("source"))
            at = distinct([obj(link).get("inspected_at")])
            anchor = (key, next(iter(at), ""))
            if not key or not at or anchor in anchors:
                errors.append(f"depth dependency {i} needs its own traceable source passage or timestamp")
            anchors.add(anchor)
    if not source_key(screen.get("incident_source")):
        errors.append("observed incident needs a traceable source or evidence ID")
    try:
        if date.fromisoformat(screen.get("checked_on", "")) > date.today():
            raise ValueError
    except (TypeError, ValueError):
        errors.append("editorial_screen needs an actual non-future search date")
    if len(distinct(screen.get("queries"))) < 2:
        errors.append("search both everyday and mechanism formulations")
    if len(distinct(screen.get("surfaces"))) < 2:
        errors.append("check independent search surfaces and report any Douyin access limits")
    seen, evidence_descriptions = set(), set()
    for i, raw in enumerate(seq(screen.get("comparisons")), 1):
        item = obj(raw)
        key = source_key(item.get("source"))
        if not key:
            errors.append(f"comparison {i} needs a distinct original work; supply a resolved link or a traceable evidence ID")
        elif key in seen:
            errors.append(f"comparison {i} needs a distinct original work, not a duplicate URL")
        else:
            seen.add(key)
        for field in ("inspected_at", "answer", "visible_proof", "remaining_gap"):
            if not filled(item.get(field)):
                errors.append(f"comparison {i} needs {field}")
        compared = [item.get(field) for field in ("answer", "visible_proof", "remaining_gap")]
        if all(filled(value) for value in compared):
            # Unit and chemical-symbol case matters (mW/MW, Co/CO), as do signs and decimals.
            signature = tuple(" ".join(value.split()).rstrip(".,!?;。，！？；") for value in compared)
            if signature in evidence_descriptions:
                errors.append(f"comparison {i} repeats the same evidence description; document each inspected work")
            evidence_descriptions.add(signature)
        # Legacy records with a distinct payoff predate the three overlap axes.
        axes = ("same_knowledge", "same_question", "same_demonstration")
        overlap = [item.get(k) for k in axes]
        if any(k in item for k in axes) or item.get("same_payoff") is True:
            if not all(type(flag) is bool for flag in overlap):
                errors.append(f"comparison {i} needs reviewed knowledge, question and demonstration overlap")
            elif all(overlap):
                errors.append(f"comparison {i} repeats knowledge, question and demonstration")
        if item.get("same_payoff") is True and item.get("same_demonstration") is False:
            # A known conclusion needs a test that distinguishes rival predictions.
            proof = item.get("new_test")
            if (not filled(proof) or not distinct([proof])
                    or distinct([proof]) & distinct(compared + [question])):
                errors.append(f"comparison {i} needs a discriminating new_test for a familiar conclusion")
        elif item.get("same_payoff") is not False:
            errors.append(f"comparison {i} has a recycled or unverified payoff")
    if len(seen) < 2:
        errors.append("inspect at least two distinct closest or adjacent works before selection")
    return errors


def validate_topic_selection(checks):
    """Require current selection before plan/G1/render; no legacy/render exemption."""
    data = checks.data; brief = obj(data.get("brief")); card = obj(brief.get("topic_selection"))
    need = lambda ok, text: checks.need(ok, "topic selection: " + text)
    need(bool(card), "editorial selection card required before production")
    need(card.get("audience_category") == "ordinary_adults" or (card.get("selection_origin") == "user_requested" and meaningful(card.get("audience_category"))), "default ordinary adult audience or explicit user-requested audience required")
    need(meaningful(brief.get("audience")), "specific adult audience context required")
    known = obj(brief.get("audience_start")).get("assumed_knowledge")
    need(isinstance(known, list) and bool(known) and all(meaningful(k) for k in known), "explicit audience prior knowledge required")
    need(meaningful(brief.get("one_sentence_answer")) and meaningful(obj(brief.get("understanding_targets")).get("transfer")), "concrete answer and explanatory payoff required")
    current = obj(obj(data.get("topic")).get("current"))
    need(meaningful(current.get("question")), "specific topic question required")
    subject = title_subject_for(current.get("subject"), current.get("title_subject"))
    if issue := title_wording_issue(data.get("title"), current.get("title"), title_subject=subject):
        need(False, issue)
    for field in ("conflict_or_question", "adult_relevance", "knowledge_increment", "causal_visualization"):
        need(meaningful(card.get(field)), field + " must explain why this question merits production")
    feasibility = obj(card.get("feasibility"))
    for field in ("materials_and_rights_plan", "method", "constraints"):
        need(meaningful(feasibility.get(field)), "feasibility " + field + " required; existing assets are not a selection rationale")
    need(feasibility.get("blocking_gaps") == [], "unresolved feasibility gaps block production")
    reasons = card.get("disqualifiers")
    user_selected = card.get("selection_origin") == "user_requested"
    if user_selected:
        checks.evidence(card.get("user_request_evidence"), "topic selection original user request")
        need(meaningful(card.get("user_request_reference")) and meaningful(card.get("scope_reason")), "user-requested topic needs original scope and explanation rationale")
    preference_only = {"common_knowledge_only", "definition_only", "title_only_change", "specialist_only_hook", "no_viewer_entry"}
    valid_reasons = isinstance(reasons, list) and all(isinstance(x, str) and x in DISQUALIFIERS for x in reasons)
    need(valid_reasons and (not reasons or (user_selected and set(reasons) <= preference_only)), "declared factual/feasibility disqualifiers block selection; editorial taste alone cannot veto a user-requested topic")
    if not user_selected:
        exclusion = topic_index.editorial_exclusion(
            current.get("title"), current.get("question"), current.get("subject"),
            card.get("topic"), *seq(card.get("mechanisms")),
            card.get("conflict_or_question"), card.get("causal_visualization"),
            *editorial_subject_fields(card.get("editorial_screen")))
        need(not exclusion, f"creator excluded this automatic topic ({exclusion})")
        # Preserve signed anchors: new editorial metadata belongs on the card.
        # If the current anchor already specifies the subject, it must agree.
        chosen_topic = card.get("topic", current.get("subject"))
        if current.get("subject") is not None:
            need(chosen_topic == current["subject"], "series lookup subject differs from current topic")
        lookup_issue = series_check_issue(card.get("duplicate_check"), topic=chosen_topic,
                                          question=current.get("question"), mechanisms=card.get("mechanisms"))
        if lookup_issue:
            need(False, lookup_issue)
        for issue in editorial_screen_errors(card.get("editorial_screen"), current.get("question"), title_subject=subject):
            need(False, issue)
        alternatives = card.get("alternatives")
        need(isinstance(alternatives, list) and bool(alternatives), "editorial choice needs a feasible alternative question and comparison reason")
        question = obj(obj(data.get("topic")).get("current")).get("question")
        key = lambda value: "".join(c.casefold() for c in value if c.isalnum()) if isinstance(value, str) else ""
        seen = {key(question)}
        for raw in seq(alternatives):
            alternative = obj(raw); candidate = alternative.get("question")
            valid_question = meaningful(candidate) and bool(key(candidate))
            need(valid_question and key(candidate) not in seen, "alternative must be a distinct question, not the selected question or a duplicate")
            need(meaningful(alternative.get("not_selected_reason")), "alternative needs a concrete not_selected_reason comparing viewer entry, visual payoff or feasibility")
            if valid_question: seen.add(key(candidate))
    refs = card.get("source_ids"); sources = seq(data.get("sources"))
    valid = isinstance(refs, list) and bool(refs) and all(isinstance(i, str) and i for i in refs)
    need(valid and len(refs) == len(set(refs)) if valid else False, "unique factual main-source IDs required")
    for ident in refs if valid else []:
        matches = [obj(s) for s in sources if obj(s).get("id") == ident]
        if not need(len(matches) == 1, "factual main source missing/ambiguous: " + ident):
            continue
        source = matches[0]; url = source.get("url")
        try:
            parsed = urlparse(url) if isinstance(url, str) else None
        except ValueError:
            parsed = None
        need(parsed is not None and parsed.scheme in ("http", "https") and bool(parsed.netloc), "main source needs traceable URL")
        for field in ("title", "publisher", "scope_note"):
            need(meaningful(source.get(field)), "main source " + field + " required")
        try:
            checked = date.fromisoformat(source.get("accessed_on", "")); need(checked <= date.today(), "source check date cannot be in future")
        except (ValueError, TypeError):
            need(False, "actual main-source check date required")
    basis = card.get("interest_basis")
    need(basis in ("editorial_hypothesis", "observed_audience_evidence"), "interest basis must distinguish editorial hypothesis from actual audience evidence")
    evidence = card.get("audience_evidence")
    need(isinstance(evidence, list), "audience evidence must be explicit; [] is valid for an editorial hypothesis")
    if basis == "observed_audience_evidence":
        need(bool(seq(evidence)), "claimed observed audience interest requires real evidence")
    for item in seq(evidence):
        item = obj(item)
        checks.evidence(item, "topic selection actual audience evidence")
        for field in ("origin_reference", "observed_scope", "limitations"):
            need(meaningful(item.get(field)), "audience evidence " + field + " required")
    review = obj(card.get("review"))
    need(review.get("status") == "selected", "pending/revise/rejected editorial decision blocks production")
    need(meaningful(review.get("reviewer")) and meaningful(review.get("reason")), "actual editor and selection reason required; no automatic interest score")
    try:
        actual_context = selection_context_sha256(data)
    except (ValueError, TypeError):
        actual_context = None
        need(False, "selection inputs must be finite JSON data")
    need(actual_context is not None and review.get("context_sha256") == actual_context, "stale topic/audience/source/feasibility selection; re-review before production")
