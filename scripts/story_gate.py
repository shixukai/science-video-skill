"""Require a complete, independent, prefix-by-prefix review before production.

Supports full sequential Round-1 cold reads (with non-blocking minor suggestions
kept separate from blockers) and verified scoped revision rechecks (--base) that
bind the exact new full-script SHA-256 while reusing only unchanged, unaffected
passed pauses from an authenticated cold-read chain.
"""
import argparse
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
import sys


if __package__:
    from .evidence_scope import blocked
    from .narration_wording import production_disclaimer_issue
    from .review_impact import classify, structured_impact
else:
    from evidence_scope import blocked
    from narration_wording import production_disclaimer_issue
    from review_impact import classify, structured_impact

PLACEHOLDER_NAMES = {"pending", "unknown", "none", "n/a", "tbd"}
PLACEHOLDER_NOTES = {"pass", "true", "none", "pending", "todo", "unreviewed", "通过审核", "没有问题", "无问题。"}
SWITCH_BACK_RE = re.compile(r"^(?:再|又|现在|接着|然后|如果|那就|这次|我们)*换回")
PRIOR_SWITCH_RE = re.compile(
    r"换成|换上|换了|换掉|改用|原来用|原先用|原本用|本来用|之前用|刚才用|先用|原来的|起初用|原先是|原本是|原来是"
)
MAX_REVISION_CHAIN = 10
DISCOURSE_CHECKS = ("full_text_bare_read", "problem_solution_continuity",
                    "no_unjustified_mid_body_questions")


def need(condition, detail):
    if not condition:
        raise ValueError("STORY BLOCKED: " + detail)


def unique(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, "duplicate key " + key)
        result[key] = value
    return result


def substantive(value):
    return (isinstance(value, str) and len(value.strip()) >= 4
            and value.strip().casefold() not in PLACEHOLDER_NOTES
            and len(set(value.strip())) >= 3)


def review_path(script):
    return script.with_name(script.name + ".story.json")


def _split_clauses(raw):
    text = raw.decode("utf-8-sig").strip()
    # Also rerun on verify: even a matching, previously passed review can be stale.
    if issue := production_disclaimer_issue(text):
        raise ValueError("STORY BLOCKED: " + issue)
    clauses = [x.strip() for x in re.split(r"(?<=[，。！？；：、,!?;:])|(?<=\.)\s+|\n+", text) if x.strip()]
    need(clauses, "empty script")
    return clauses


def _discourse_draft(clauses):
    # The opening sentence may span several comma-delimited pauses.
    opening_end = next((i for i, q in enumerate(clauses, 1)
                        if q.endswith(("。", "！", "？", ".", "!", "?"))), len(clauses))
    return dict(
        discourse_coherence=dict.fromkeys(DISCOURSE_CHECKS, False) | {"note": ""},
        mid_body_questions=[
            dict(pause_id=i, quote=q, natural_follow_from_previous=None, reason="")
            for i, q in enumerate(clauses, 1) if i > opening_end and ("？" in q or "?" in q)
        ],
    )


def _check_discourse(data, expected):
    if "discourse_coherence" not in data and "mid_body_questions" not in data:
        need(data.get("schema") == 1 and "impact_version" not in data
             and "revision" not in data and data.get("review_mode") != "scoped_revision",
             "full_text_bare_read and continuity fields required")
        return  # Historical full cold reads predate both fields.
    questions = data.get("mid_body_questions")
    for index, question in enumerate(expected["mid_body_questions"]):
        pid = question["pause_id"]
        row = questions[index] if isinstance(questions, list) and index < len(questions) else None
        need(isinstance(row, dict) and row.get("pause_id") == pid and row.get("quote") == question["quote"],
             f"pause {pid}: missing or mismatched mid-body question {question['quote']}")
        need(row.get("natural_follow_from_previous") is True and substantive(row.get("reason")),
             f"pause {pid}: mid-body question needs natural_follow_from_previous=true and a specific reason")
    need(isinstance(questions, list) and len(questions) == len(expected["mid_body_questions"]),
         "mid_body_questions must match the script exactly")
    checks = data.get("discourse_coherence")
    for key in DISCOURSE_CHECKS:
        if (key == "full_text_bare_read" and data.get("review_mode") == "scoped_revision"
                and isinstance(data.get("revision"), dict) and data.get("cold_read") is False):
            # Scope, unchanged evidence and the original cold read are checked by _inheritance
            # and _validate_base_chain. Older revisions may also have had a full read.
            need(isinstance(checks, dict) and type(checks.get(key)) is bool,
                 f"discourse_coherence.{key} must record the actual reading scope")
            continue
        need(isinstance(checks, dict) and checks.get(key) is True, f"discourse_coherence.{key} must be true")


def _check_identities(data):
    need(not blocked(data), "experimental, internal or revoked script review")
    need(type(data.get("schema")) is int, "invalid script review schema")
    names = [data.get(k) for k in ("author", "reviewer")]
    need(all(isinstance(v, str) and v.strip() and v.strip().casefold() not in PLACEHOLDER_NAMES for v in names)
         and len({v.strip().casefold() for v in names}) == 2, "independent reviewer required")


def _current_impact(data):
    current = structured_impact(data)
    schema = data.get("schema")
    need(type(schema) is int and schema in (1, 2), "invalid script review schema")
    need(schema == 1 or current, "current reviews require impact_version 1")
    return current


def _validate_suggestion_item(item, idx, *, structured):
    if isinstance(item, str):
        need(bool(item.strip()), f"suggestion {idx}: empty text")
        return
    need(isinstance(item, dict), f"suggestion {idx}: expected string or object")
    sev = str(item.get("severity", "")).strip().casefold()
    need(classify(item, structured=structured) in ("minor", "cumulative_blocker"),
         f"suggestion {idx}: blocker or pending review cannot be downgraded to suggestion")
    need(sev != "p3" or item.get("disposition") in (None, "suggest_only"),
         "P3 is advisory only")
    issue = item.get("issue") or item.get("note") or item.get("suggestion")
    need(isinstance(issue, str) and bool(issue.strip()), f"suggestion {idx}: issue/note text required")
    if "disposition" in item and item["disposition"] is not None:
        need(str(item["disposition"]).strip() in ("batch_fix", "suggest_only"),
             f"suggestion {idx}: invalid disposition {item['disposition']}")


def _collect_all_suggestions(data):
    combined = []
    if "suggestions" in data:
        top = data["suggestions"]
        need(isinstance(top, list), "suggestions must be a list when supplied")
        combined.extend(top)
    for row in data.get("pauses", []):
        if isinstance(row, dict) and "suggestions" in row:
            row_items = row["suggestions"]
            need(isinstance(row_items, list), f"pause {row.get('id')}: suggestions must be a list")
            for item in row_items:
                if isinstance(item, dict):
                    if "pause_id" not in item and "pauses" not in item:
                        item = {**item, "pause_id": row.get("id")}
                    if structured_impact(row):
                        item = {"impact_version": 1, **item}
                combined.append(item)
    return combined


def deduplicate_suggestions(suggestions, *, escalate_threshold=4, structured=True):
    """Deduplicate cross-pause minor notes by (owner, root_cause) into one batch table."""
    need(isinstance(suggestions, list), "suggestions must be a list")
    groups = {}
    advisory = []
    escalated = []
    for idx, item in enumerate(suggestions, 1):
        _validate_suggestion_item(item, idx, structured=structured)
        if isinstance(item, str):
            text = item.strip()
            advisory.append({"root_cause": f"note_{idx}", "owner": "script", "pauses": [],
                             "occurrences": 1, "disposition": "suggest_only", "summary": text})
            continue
        owner = str(item.get("owner") or "script").strip()
        cause = str(item.get("root_cause") or item.get("issue") or item.get("note") or f"item_{idx}").strip()
        summary = str(item.get("issue") or item.get("note") or item.get("suggestion") or cause).strip()
        disposition = str(item.get("disposition") or ("suggest_only" if item.get("preference_only") or str(item.get("severity")).strip().casefold() == "p3" else "batch_fix")).strip()
        raw_pauses = item.get("pauses") if isinstance(item.get("pauses"), list) else (
            [item["pause_id"]] if "pause_id" in item else []
        )
        pauses = [p for p in raw_pauses if type(p) is int and p > 0]
        key = (owner.casefold(), cause.casefold(), disposition)
        entry = groups.get(key)
        if entry is None:
            entry = {
                "owner": owner,
                "root_cause": cause,
                "disposition": disposition,
                "pauses": [],
                "occurrences": 0,
                "summary": summary,
                "details": [],
                "accumulates_to_blocker": False,
            }
            groups[key] = entry
        entry["details"].append(item)
        entry["occurrences"] += 1
        for p in pauses:
            if p not in entry["pauses"]:
                entry["pauses"].append(p)
        if item.get("accumulates_to_blocker") is True:
            entry["accumulates_to_blocker"] = True
    batched_by_owner = {}
    for entry in groups.values():
        entry["pauses"].sort()
        span_count = len(entry["pauses"]) or entry["occurrences"]
        entry["repeated"] = span_count >= escalate_threshold
        if entry["accumulates_to_blocker"]:
            escalated.append({**entry, "escalated_severity": "P0"})
        elif entry["disposition"] == "suggest_only":
            advisory.append(entry)
        else:
            batched_by_owner.setdefault(entry["owner"], []).append(entry)
    return {
        "batched_by_owner": batched_by_owner,
        "advisory_suggestions": advisory,
        "escalated_blockers": escalated,
    }


def _review_suggestions(data):
    structured = _current_impact(data)
    return deduplicate_suggestions(_collect_all_suggestions(data), structured=structured)


def _passed_base_pauses(rows, expected_clauses):
    """Return set of 1-based pause IDs in a base review that carry valid pass evidence."""
    need(isinstance(rows, list) and len(rows) == len(expected_clauses), "base review has incomplete pause coverage")
    seen_notes = set()
    valid_pass = set()
    for i, (row, quote) in enumerate(zip(rows, expected_clauses), 1):
        need(isinstance(row, dict) and row.get("id") == i and row.get("quote") == quote,
             f"base pause {i}: wrong id or quote")
        verdict = row.get("decision")
        need(verdict in ("pass", "reject", "pending", "unreviewed"),
             f"base pause {i}: invalid decision {verdict!r}")
        has_escalated_suggestion = False
        if "suggestions" in row:
            need(isinstance(row["suggestions"], list), f"base pause {i}: suggestions must be a list")
            for s_item in row["suggestions"]:
                if isinstance(s_item, dict) and s_item.get("accumulates_to_blocker") is True:
                    has_escalated_suggestion = True
        if verdict != "pass" or has_escalated_suggestion:
            continue
        note = row.get("understood")
        refs = row.get("depends_on")
        if not (substantive(note) and note not in seen_notes and note.strip() != quote
                and isinstance(refs, list) and all(type(j) is int and 0 < j < i for j in refs)):
            continue
        if SWITCH_BACK_RE.match(quote):
            if not (refs and any(PRIOR_SWITCH_RE.search(rows[j - 1]["quote"]) for j in refs)):
                continue
        seen_notes.add(note)
        valid_pass.add(i)
    return valid_pass


def _inheritance(data, parent, clauses):
    base = parent["data"]["pauses"]
    scope = compute_revision_scope(parent["clauses"], base, parent["valid_pass"], clauses)
    rev = data["revision"]
    need(all(rev.get(key) == scope[key] and all(type(x) is int for x in rev[key])
             for key in ("changed_pauses", "context_pauses", "required_recheck_pauses", "reused_pauses")),
         "revision scope does not match actual changed, adjacent and dependent pauses")
    for i, row in enumerate(data["pauses"], 1):
        need(isinstance(row, dict), "invalid pause record")
        prior = scope["new_to_base"].get(i)
        if i in scope["required_recheck_pauses"]:
            need("reused_from" not in row, f"pause {i}: changed, adjacent or dependent pause must be freshly reviewed")
            if prior is not None and row.get("decision") == "pass":
                need(str(row.get("understood", "")).strip() != str(base[prior - 1].get("understood", "")).strip()
                     or substantive(row.get("recheck_note")),
                     f"pause {i}: adjacent or dependent pause requires fresh understanding or recheck_note")
        else:
            need(prior is not None and type(row.get("reused_from")) is int and row["reused_from"] == prior
                 and row.get("decision") == "pass" and row.get("understood") == base[prior - 1]["understood"]
                 and row.get("depends_on") == [scope["base_to_new"][d] for d in base[prior - 1]["depends_on"]]
                 and all(type(d) is int for d in row["depends_on"]),
                 f"pause {i}: reused pause diverges from verified base review")
    return scope


def _validate_base_chain(base_path, seen=None):
    """Verify base script + review exist on disk and trace back to an independent cold_read."""
    seen = set() if seen is None else set(seen)
    need(len(seen) < MAX_REVISION_CHAIN, "revision chain exceeds maximum depth")
    base_path = Path(base_path).resolve()
    rev_file = review_path(base_path)
    try:
        raw = base_path.read_bytes()
        raw_rev = rev_file.read_bytes()
        data = json.loads(raw_rev.decode("utf-8-sig"), object_pairs_hook=unique)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"STORY BLOCKED: missing or unreadable revision base {base_path.name}: {exc}") from exc
    need(isinstance(data, dict), "invalid base review")
    sha = hashlib.sha256(raw).hexdigest()
    need(sha not in seen, "cyclic revision base chain")
    seen.add(sha)
    clauses = _split_clauses(raw)
    need(data.get("script") == base_path.name and data.get("sha256") == sha,
         "wrong or stale revision base metadata")
    _check_identities(data)
    summary = _review_suggestions(data)
    if data.get("decision") == "pass":
        _check_discourse(data, _discourse_draft(clauses))
    valid_pass = _passed_base_pauses(data.get("pauses"), clauses)
    if data.get("decision") == "pass":
        need(len(valid_pass) == len(clauses) and data.get("blockers") == []
             and not summary["escalated_blockers"],
             "inconsistent passing ancestor review")
    if "revision" not in data and data.get("review_mode") in (None, "full_cold_read"):
        need(data.get("cold_read") is True, "revision base requires an independent cold_read")
        need(all("reused_from" not in row for row in data["pauses"]),
             "base cold_read cannot contain unverified reused pauses")
    else:
        need(data.get("review_mode") == "scoped_revision" and isinstance(data.get("revision"), dict)
             and data.get("cold_read") is False, "invalid intermediate scoped_revision in base chain")
        parent_rev = data["revision"]
        parent_name = parent_rev.get("base_script")
        parent_review_name = parent_rev.get("base_review")
        need(isinstance(parent_name, str) and Path(parent_name).name == parent_name
             and isinstance(parent_review_name, str) and Path(parent_review_name).name == parent_review_name,
             "unsafe parent path in revision chain")
        parent_path = (base_path.parent / parent_name).resolve()
        parent_review_path = (base_path.parent / parent_review_name).resolve()
        need(parent_path.parent == base_path.parent and parent_review_path == review_path(parent_path)
             and parent_path.is_file() and parent_review_path.is_file(),
             "missing parent evidence in revision chain")
        need(hashlib.sha256(parent_path.read_bytes()).hexdigest() == parent_rev.get("base_sha256")
             and hashlib.sha256(parent_review_path.read_bytes()).hexdigest() == parent_rev.get("base_review_sha256"),
             "stale parent hash in revision chain")
        parent = _validate_base_chain(parent_path, seen)
        _inheritance(data, parent, clauses)
    return {
        "path": base_path,
        "review_path": rev_file,
        "sha256": sha,
        "review_sha256": hashlib.sha256(raw_rev).hexdigest(),
        "clauses": clauses,
        "data": data,
        "valid_pass": valid_pass,
    }


def compute_revision_scope(base_clauses, base_pauses, valid_base_pass, new_clauses):
    """Determine changed pauses, adjacent context pauses, transitive dependents and reusable pauses."""
    matcher = SequenceMatcher(None, base_clauses, new_clauses, autojunk=False)
    opcodes = matcher.get_opcodes()
    base_to_new = {}
    new_to_base = {}
    for tag, i1, i2, j1, j2 in opcodes:
        if tag == "equal":
            for offset in range(i2 - i1):
                b_id = i1 + offset + 1
                n_id = j1 + offset + 1
                base_to_new[b_id] = n_id
                new_to_base[n_id] = b_id

    unchanged_count = len(new_to_base)
    total_scale = max(len(base_clauses), len(new_clauses))
    need(unchanged_count * 2 > total_scale,
         "major script rewrite exceeds localized revision scope; run a full sequential cold read")

    changed_new = {n_id for n_id in range(1, len(new_clauses) + 1) if n_id not in new_to_base}
    adjacent_new = set()
    for tag, _i1, _i2, j1, j2 in opcodes:
        if tag == "equal":
            continue
        if j1 >= 1 and j1 not in changed_new:
            adjacent_new.add(j1)
        if j2 < len(new_clauses) and (j2 + 1) not in changed_new:
            adjacent_new.add(j2 + 1)

    invalid_base = {
        b_id for b_id in range(1, len(base_clauses) + 1)
        if b_id not in base_to_new or b_id not in valid_base_pass
    }
    progressed = True
    while progressed:
        progressed = False
        for b_id in range(1, len(base_clauses) + 1):
            if b_id in invalid_base:
                continue
            refs = base_pauses[b_id - 1].get("depends_on")
            if not isinstance(refs, list) or any(d in invalid_base for d in refs):
                invalid_base.add(b_id)
                progressed = True

    dependent_new = {
        n_id for b_id, n_id in base_to_new.items()
        if b_id in invalid_base and n_id not in changed_new
    }
    required_recheck = sorted(changed_new | adjacent_new | dependent_new)
    reused = sorted(set(range(1, len(new_clauses) + 1)) - set(required_recheck))
    need(reused or valid_base_pass, "no verified base pauses available for a scoped recheck")
    return {
        "base_to_new": base_to_new,
        "new_to_base": new_to_base,
        "changed_pauses": sorted(changed_new),
        "context_pauses": sorted(adjacent_new | dependent_new),
        "required_recheck_pauses": required_recheck,
        "reused_pauses": reused,
    }


def draft(script, raw, *, base=None):
    clauses = _split_clauses(raw)
    sha = hashlib.sha256(raw).hexdigest()
    if base is None:
        return dict(
            schema=2,
            impact_version=1,
            script=script.name,
            sha256=sha,
            author="",
            reviewer="",
            cold_read=False,
            decision="pending",
            blockers=[],
            suggestions=[],
            **_discourse_draft(clauses),
            opening="",
            causal_chain="",
            payoff="",
            possible_misreading="",
            pauses=[
                dict(id=i, quote=q, understood="", depends_on=[], decision="pending")
                for i, q in enumerate(clauses, 1)
            ],
        )

    script_resolved = Path(script).resolve()
    base_resolved = Path(base).resolve()
    need(base_resolved != script_resolved, "revision base must be a prior script file, not the target itself")
    need(base_resolved.parent == script_resolved.parent,
         "revision base script must reside in the same directory as the revised script")
    base_info = _validate_base_chain(base_resolved)
    need(sha != base_info["sha256"],
         "script bytes are unchanged from base script; reuse verified script without reopening review")

    base_data = base_info["data"]
    base_pauses = base_data["pauses"]
    scope = compute_revision_scope(
        base_info["clauses"], base_pauses, base_info["valid_pass"], clauses
    )
    recheck_set = set(scope["required_recheck_pauses"])
    pauses = []
    for i, quote in enumerate(clauses, 1):
        if i not in recheck_set:
            b_id = scope["new_to_base"][i]
            b_row = base_pauses[b_id - 1]
            remapped = [scope["base_to_new"][d] for d in b_row["depends_on"]]
            pauses.append(dict(
                id=i,
                quote=quote,
                understood=b_row["understood"],
                depends_on=remapped,
                decision="pass",
                reused_from=b_id,
            ))
        else:
            hint_deps = []
            if i in scope["new_to_base"]:
                b_row = base_pauses[scope["new_to_base"][i] - 1]
                hint_deps = [
                    scope["base_to_new"][d]
                    for d in b_row.get("depends_on", [])
                    if type(d) is int and d in scope["base_to_new"] and scope["base_to_new"][d] < i
                ]
            pauses.append(dict(
                id=i,
                quote=quote,
                understood="",
                depends_on=hint_deps,
                decision="pending",
            ))

    discourse = _discourse_draft(clauses)
    # Only a checked question outside the affected scope keeps its original rationale.
    previous_questions = base_data.get("mid_body_questions") or []
    by_id = {q["pause_id"]: q for q in previous_questions if isinstance(q, dict)
             and type(q.get("pause_id")) is int} if isinstance(previous_questions, list) else {}
    for question in discourse["mid_body_questions"]:
        pid = question["pause_id"]
        prior = by_id.get(scope["new_to_base"].get(pid))
        if (pid not in recheck_set and prior and prior.get("quote") == question["quote"]
                and prior.get("natural_follow_from_previous") is True and substantive(prior.get("reason"))):
            question.update(natural_follow_from_previous=True, reason=prior["reason"])

    return dict(
        schema=2,
        impact_version=1,
        script=script_resolved.name,
        sha256=sha,
        review_mode="scoped_revision",
        author=base_data.get("author", ""),
        reviewer="",
        cold_read=False,
        decision="pending",
        blockers=[],
        suggestions=[],
        **discourse,
        opening="" if 1 in recheck_set else (base_data.get("opening") if substantive(base_data.get("opening")) else ""),
        causal_chain=base_data.get("causal_chain") if substantive(base_data.get("causal_chain")) else "",
        payoff="" if len(clauses) in recheck_set else (base_data.get("payoff") if substantive(base_data.get("payoff")) else ""),
        possible_misreading=base_data.get("possible_misreading") if substantive(base_data.get("possible_misreading")) else "",
        revision=dict(
            base_script=base_info["path"].name,
            base_sha256=base_info["sha256"],
            base_review=base_info["review_path"].name,
            base_review_sha256=base_info["review_sha256"],
            changed_pauses=scope["changed_pauses"],
            context_pauses=scope["context_pauses"],
            required_recheck_pauses=scope["required_recheck_pauses"],
            reused_pauses=scope["reused_pauses"],
        ),
        pauses=pauses,
    )


def _is_revision_descendant(other_data, target_sha, directory):
    """Return True when other_data is a scoped_revision tracing back to target_sha."""
    cur = other_data
    visited = set()
    for _ in range(MAX_REVISION_CHAIN):
        rev = cur.get("revision") if isinstance(cur, dict) else None
        if not isinstance(rev, dict):
            return False
        base_sha = rev.get("base_sha256")
        if not isinstance(base_sha, str) or base_sha in visited:
            return False
        if base_sha == target_sha:
            return True
        visited.add(base_sha)
        base_rev_name = rev.get("base_review")
        if not isinstance(base_rev_name, str) or Path(base_rev_name).name != base_rev_name:
            return False
        parent_rev_path = (directory / base_rev_name).resolve()
        if parent_rev_path.parent != directory.resolve() or not parent_rev_path.is_file():
            return False
        try:
            cur = json.loads(parent_rev_path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return False
    return False


def _check_no_unverified_sibling_copy(path, review_file, data):
    """Block silent copy-paste of pause conclusions into a fake cold_read."""
    pairs = {
        (row.get("quote"), row.get("understood", "").strip())
        for row in data.get("pauses", [])
        if isinstance(row, dict) and isinstance(row.get("understood"), str)
    }
    if not pairs:
        return
    target_sha = data.get("sha256")
    for sibling in sorted(path.parent.glob("*.story.json")):
        if sibling.resolve() == review_file.resolve():
            continue
        try:
            other = json.loads(sibling.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        if not isinstance(other, dict) or other.get("sha256") == target_sha:
            continue
        if _is_revision_descendant(other, target_sha, path.parent):
            continue
        other_pauses = other.get("pauses")
        if not isinstance(other_pauses, list):
            continue
        other_pairs = {
            (r.get("quote"), r.get("understood", "").strip())
            for r in other_pauses
            if isinstance(r, dict) and isinstance(r.get("understood"), str) and r.get("understood").strip()
        }
        if pairs & other_pairs:
            raise ValueError(
                f"STORY BLOCKED: copied pause conclusions from {sibling.name} without verified revision scope; "
                "use story_gate.py draft <new> --base <prior> or perform a genuine cold read"
            )


def require(script, raw=None):
    need(script, "supply the full narration file (--story-script for standalone renders)")
    path = Path(script).resolve()
    review = review_path(path)
    try:
        content = path.read_bytes()
        need(raw is None or raw == content, "synthesis input differs from script")
        expected = draft(path, content)
        data = json.loads(review.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"STORY BLOCKED: cannot read script or independent review {review}: {exc}") from exc
    need(isinstance(data, dict), "invalid review")
    for key in ("script", "sha256"):
        need(data.get(key) == expected[key], "wrong or stale " + key)
    _check_discourse(data, expected)
    _check_identities(data)
    need(isinstance(data.get("pauses"), list), "incomplete pause coverage")
    suggestion_summary = _review_suggestions(data)
    need(not suggestion_summary["escalated_blockers"],
         "cumulative harm is P0. Resolve the blocker before passing the script")
    need(data.get("decision") == "pass" and data.get("blockers") == [],
         "cold review missing, rejected or unresolved")

    is_revision = "revision" in data or data.get("review_mode") == "scoped_revision"
    scope = None
    base_data = None
    if not is_revision:
        need(data.get("review_mode") in (None, "full_cold_read") and data.get("cold_read") is True,
             "cold review missing, rejected or unresolved")
        _check_no_unverified_sibling_copy(path, review, data)
    else:
        need(data.get("review_mode") == "scoped_revision" and isinstance(data.get("revision"), dict),
             "scoped revision requires review_mode='scoped_revision' and revision evidence")
        need(data.get("cold_read") is False,
             "scoped revision cannot claim full cold_read")
        rev = data["revision"]
        base_name = rev.get("base_script")
        base_rev_name = rev.get("base_review")
        need(isinstance(base_name, str) and Path(base_name).name == base_name
             and isinstance(base_rev_name, str) and Path(base_rev_name).name == base_rev_name,
             "invalid revision base filename")
        base_path = (path.parent / base_name).resolve()
        base_rev_path = (path.parent / base_rev_name).resolve()
        need(base_path != path and base_path.parent == path.parent
             and base_rev_path == review_path(base_path)
             and base_path.is_file() and base_rev_path.is_file(),
             "missing revision base script or base review evidence")
        need(hashlib.sha256(base_path.read_bytes()).hexdigest() == rev.get("base_sha256")
             and hashlib.sha256(base_rev_path.read_bytes()).hexdigest() == rev.get("base_review_sha256"),
             "stale or tampered revision base hash")
        need(rev.get("base_sha256") != data["sha256"],
             "unchanged script cannot open a revision review")
        base_info = _validate_base_chain(base_path)
        base_data = base_info["data"]
        scope = _inheritance(data, base_info, [p["quote"] for p in expected["pauses"]])

    notes = [data.get(k) for k in ("opening", "causal_chain", "payoff", "possible_misreading")]
    need(all(map(substantive, notes)) and len(set(notes)) == len(notes), "missing or repeated narrative evidence")
    if scope is not None and base_data is not None:
        recheck_set = set(scope["required_recheck_pauses"])
        if 1 in recheck_set and substantive(base_data.get("opening")):
            need(data["opening"].strip() != base_data["opening"].strip()
                 or substantive(data.get("opening_recheck_note")),
                 "revised opening pause requires refreshed opening summary or opening_recheck_note")
        if len(expected["pauses"]) in recheck_set and substantive(base_data.get("payoff")):
            need(data["payoff"].strip() != base_data["payoff"].strip()
                 or substantive(data.get("payoff_recheck_note")),
                 "revised final pause requires refreshed payoff summary or payoff_recheck_note")

    rows = data.get("pauses")
    need(isinstance(rows, list) and len(rows) == len(expected["pauses"]), "incomplete pause coverage")
    seen = set()
    for row, original in zip(rows, expected["pauses"]):
        i, quote = original["id"], original["quote"]
        need(isinstance(row, dict) and row.get("id") == i and row.get("quote") == quote
             and row.get("decision") == "pass", f"pause {i}: wrong quote, order or verdict")
        note = row.get("understood")
        need(substantive(note) and note not in seen and note.strip() != quote,
             f"pause {i}: explain the listener's understanding in your own words")
        seen.add(note)
        refs = row.get("depends_on")
        need(isinstance(refs, list) and all(type(j) is int and 0 < j < i for j in refs),
             f"pause {i}: only earlier clauses may explain this one")
        if SWITCH_BACK_RE.match(quote):
            need(refs and any(PRIOR_SWITCH_RE.search(rows[j - 1]["quote"]) for j in refs),
                 f"pause {i}: 换回 needs an earlier explicit baseline or switch")
        if scope is None:
            need("reused_from" not in row, f"pause {i}: reused_from requires verified revision provenance")
    return data["sha256"]


def check(args):
    if not getattr(args, "dry_run", False):
        require(getattr(args, "story_script", None))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("draft", "verify", "batch-suggestions"))
    parser.add_argument("script", type=Path, help="Narration script path (or .story.json for batch-suggestions)")
    parser.add_argument("--base", type=Path, default=None,
                        help="Prior reviewed script in the same directory for scoped revision drafting")
    args = parser.parse_args(argv)
    path = args.script.resolve()
    if args.action == "draft":
        record = draft(path, path.read_bytes(), base=args.base)
        with review_path(path).open("x", encoding="utf8") as out:
            json.dump(record, out, ensure_ascii=False, indent=2)
        print("PENDING", review_path(path))
    elif args.action == "batch-suggestions":
        target = path if path.name.endswith(".story.json") else review_path(path)
        data = json.loads(target.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        print(json.dumps(_review_suggestions(data), ensure_ascii=False, indent=2))
    else:
        need(args.base is None, "--base applies only to draft")
        print("PASS", require(path))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
