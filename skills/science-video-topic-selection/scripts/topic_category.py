#!/usr/bin/env python3
"""Route one private research run to exactly one topic standard. No network or approval."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
BINDING = "topic-category.json"


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)


def category_index():
    """Read only routing metadata. Top-level groups use leaves; subgroups use children."""
    return _read(ROOT / "config/category-routes.json")


def _leaf(node):
    return "children" not in node and "leaves" not in node


def _entry(node):
    return {
        "id": node["id"],
        "label": node["title"],
        "leaf": _leaf(node),
        **({"description": node["outcome"]} if "outcome" in node else {}),
    }


def _children(node):
    return node.get("leaves", node.get("children", ()))


def _eligible(node):
    if node.get("commissioned_only"):
        return False
    return _leaf(node) or any(_eligible(child) for child in _children(node))


def choices(path):
    """Choices for this level only; no standard and no private run binding."""
    nodes = category_index()
    selected = []
    for key in path:
        node = next((node for node in nodes if node["id"] == key and _eligible(node)), None)
        if node is None:
            raise ValueError("Selection is not an available choice at this level")
        selected.append(node)
        nodes = _children(node)
    return {
        "path": [node["id"] for node in selected],
        "leaf_id": selected[-1]["id"] if selected and _leaf(selected[-1]) else None,
        "options": [_entry(node) for node in nodes if _eligible(node)],
    }


def routes():
    """Flatten terminal standards for the binding/checker, not for the picker."""
    result = {}
    seen = set()

    def visit(node, parents=(), commissioned=False):
        key = node["id"]
        if key in seen or not re.fullmatch("[a-z]+(?:[-_][a-z]+)*", key):
            raise ValueError(f"Invalid or duplicate category ID: {key}")
        seen.add(key)
        reserved = commissioned or node.get("commissioned_only", False)
        if not _leaf(node):
            if not _children(node):
                raise ValueError(f"Category needs at least one child: {key}")
            for child in _children(node):
                visit(child, (*parents, node["title"]), reserved)
        else:
            if "_" in key:
                raise ValueError(f"Invalid leaf category ID: {key}")
            result[key] = ("/".join(parents), {**node, "commissioned_only": True} if reserved else node)

    for group in category_index():
        visit(group)
    return result


def binding_path(run_dir):
    run_dir = run_dir.resolve()
    # Installed standalone Skill or companion source inside the production repository.
    base = ROOT
    if (ROOT / "SKILL.src.md").is_file() and (ROOT.parents[1] / "SKILL.md").is_file():
        base = ROOT.parents[1]
    if not run_dir.is_dir() or run_dir.is_relative_to(base):
        raise ValueError("Use an existing private run directory outside the Skill")
    return run_dir / BINDING


def read_binding(run_dir):
    path = binding_path(run_dir)
    if path.is_symlink():
        raise ValueError("Expected a regular run binding")
    binding = _read(path)
    if not isinstance(binding, dict) or type(binding.get("commissioned")) is not bool:
        raise ValueError("Invalid run binding")
    return binding


def load(run_dir, category, commissioned=False):
    available = routes()
    route = available.get(category)
    if route is None:
        raise ValueError("Select a single terminal category via the picker")
    if route[1].get("commissioned_only") and not commissioned:
        raise ValueError("This category is reserved for a specific creator commission")
    # Claim before reading a body, including on concurrent starts. Never replace a
    # different or incomplete binding. Only a complete binding permits retries.
    requested = {"category_id": category, "commissioned": commissioned}
    try:
        with binding_path(run_dir).open("x", encoding="utf-8") as out:
            json.dump(requested, out)
    except FileExistsError:
        existing = read_binding(run_dir)
        retired = existing.get("category_id")
        if isinstance(retired, str) and retired not in available:
            raise ValueError("Binding no longer names a terminal category; preserve it and start a new run with a confirmed category") from None
        if existing != requested:
            raise ValueError("This run already has a different category or scope") from None
    return standard_text(category)


def standard_text(category):
    path = ROOT / "references/categories" / f"{category}.md"
    if path.resolve() != path or not path.is_file():
        raise ValueError("Missing or redirected category standard")
    body = path.read_text(encoding="utf-8")
    if not body.startswith("# ") or not all(field in body for field in
            ("**Scope.**", "**Search.**", "**Evidence.**", "**Observable test.**", "**Reject.**")):
        raise ValueError("Incomplete category standard")
    return body


def check(run_dir, input_json):
    """Only compare declared scope. The editor checks the meaning; topic-outline checks evidence."""
    binding = read_binding(run_dir)
    category = binding.get("category_id")
    route = routes().get(category) if isinstance(category, str) else None
    if route is None or binding["commissioned"] or route[1].get("commissioned_only"):
        raise ValueError("Editorial outlines require an open-discovery run")
    # A first load may have bound the run but failed before returning a usable standard.
    standard_text(category)
    payload = _read(input_json)
    rows = payload.get("items") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty items array")
    for number, item in enumerate(rows, 1):
        if not isinstance(item, dict) or item.get("category_id") != category:
            raise ValueError(f"Missing or mismatched category_id on row {number}")
    return f"Category only: {len(rows)} row(s) in {category}. Still run topic-outline."


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("index", help="List routing metadata, no standards")
    menu = commands.add_parser("choices", help="List only the next native-picker choices")
    menu.add_argument("path", nargs="*", help="Selected IDs from the root in order")
    select = commands.add_parser("load", allow_abbrev=False)
    select.add_argument("run_dir", type=Path, help="Existing private directory, one per run")
    select.add_argument("category_id")
    select.add_argument("--commissioned", action="store_true",
                        help="Only for an existing specific creator commission, not permission")
    test = commands.add_parser("check")
    test.add_argument("run_dir", type=Path)
    test.add_argument("input_json", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "index":
            for key, (parent, leaf) in routes().items():
                note = " [commissioned only]" if leaf.get("commissioned_only") else ""
                detail = f": {leaf['outcome']}" if "outcome" in leaf else ""
                print(f"{key} {parent}/{leaf['title']}{detail}{note}")
        elif args.command == "choices":
            print(json.dumps(choices(args.path), ensure_ascii=False))
        elif args.command == "load":
            print(load(args.run_dir, args.category_id, args.commissioned), end="")
        else:
            print(check(args.run_dir, args.input_json))
    except (KeyError, OSError, ValueError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
