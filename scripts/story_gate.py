"""Require a complete, independent, prefix-by-prefix review before production."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


if __package__:
    from .narration_wording import production_disclaimer_issue
else:
    from narration_wording import production_disclaimer_issue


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
    return (isinstance(value, str) and len(value.strip()) >= 4 and
            value.strip().casefold() not in {"pass", "true", "none", "pending", "todo", "通过审核", "没有问题", "无问题。"}
            and len(set(value.strip())) >= 3)


def draft(script, raw):
    text = raw.decode("utf-8-sig").strip()
    # Also rerun on verify: even a matching, previously passed review can be stale.
    if issue := production_disclaimer_issue(text):
        raise ValueError("STORY BLOCKED: " + issue)
    clauses = [x.strip() for x in re.split(r"(?<=[，。！？；：、,!?;:])|(?<=\.)\s+|\n+", text) if x.strip()]
    need(clauses, "empty script")
    return dict(schema=1, script=script.name, sha256=hashlib.sha256(raw).hexdigest(),
                author="", reviewer="", cold_read=False, decision="pending", blockers=[],
                opening="", causal_chain="", payoff="", possible_misreading="",
                pauses=[dict(id=i, quote=q, understood="", depends_on=[], decision="pending")
                        for i, q in enumerate(clauses, 1)])


def review_path(script):
    return script.with_name(script.name + ".story.json")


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
    for key in ("schema", "script", "sha256"):
        need(data.get(key) == expected[key], "wrong or stale " + key)
    names = [data.get(k) for k in ("author", "reviewer")]
    need(all(isinstance(v, str) and v.strip() and v.strip().casefold() not in
             {"pending", "unknown", "none", "n/a", "tbd"} for v in names)
         and len({v.strip().casefold() for v in names}) == 2, "independent reviewer required")
    need(data.get("cold_read") is True and data.get("decision") == "pass" and data.get("blockers") == [],
         "cold review missing, rejected or unresolved")
    notes = [data.get(k) for k in ("opening", "causal_chain", "payoff", "possible_misreading")]
    need(all(map(substantive, notes)) and len(set(notes)) == len(notes), "missing or repeated narrative evidence")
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
        if re.match(r"^(?:再|又|现在|接着|然后|如果|那就|这次|我们)*换回", quote):
            need(refs and any(re.search(r"换成|换上|换了|换掉|改用|原来用|原先用|原本用|本来用|之前用|刚才用|先用|原来的|起初用|原先是|原本是|原来是", rows[j-1]["quote"])
                              for j in refs), f"pause {i}: 换回 needs an earlier explicit baseline or switch")
    return data["sha256"]


def check(args):
    if not getattr(args, "dry_run", False):
        require(getattr(args, "story_script", None))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("draft", "verify"))
    parser.add_argument("script", type=Path)
    args = parser.parse_args()
    path = args.script.resolve()
    if args.action == "draft":
        record = draft(path, path.read_bytes())
        with review_path(path).open("x", encoding="utf8") as out:
            json.dump(record, out, ensure_ascii=False, indent=2)
        print("PENDING", review_path(path))
    else:
        print("PASS", require(path))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
