#!/usr/bin/env python3
"""Made-topics index and duplicate-check manager for science-video-production.

Resolves the storage archive root dynamically (never hardcodes private paths):
  1. --archive-root CLI argument
  2. SCIENCE_VIDEO_ARCHIVE_ROOT environment variable
  3. <skill_root>/config/video-storage.local.json ("archive_root" key)

Index file: <archive_root>/已制作科普选题索引.md
Subcommands:
  status           Show archive root, index counts, and unindexed folders
  init-index       Create 已制作科普选题索引.md if missing and import unindexed folders
  index-add        Add or update an entry in 已制作科普选题索引.md under file lock
  check-duplicate  Check index + archive/release-candidate/review-pending folders before pitching/starting
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys
from typing import Any


def editorial_exclusion(*subject_fields: object) -> str | None:
    """Match only the proposed subject, never analytics, prior feedback or rejected rivals."""
    profile = Path(__file__).resolve().parents[1] / "config" / "series-profile.json"
    rules = json.loads(profile.read_text(encoding="utf-8"))["editorial_positioning"]["exclude_from_editorial_picks"]
    fields = [field.casefold() for field in subject_fields if isinstance(field, str)]
    compact = ["".join(c for c in field if c.isalnum()) for field in fields]

    def phrase_pattern(term: str) -> str:
        return r"(?<![a-z])" + r"[ _-]*".join(map(re.escape, term.split())) + r"s?(?![a-z])"

    def matches(term: str, exceptions: dict[str, list[str]]) -> bool:
        # Ignore this alias inside an unrelated phrase, not the whole field.
        ignored = exceptions.get(term, ())
        if term.isascii():
            pattern = phrase_pattern(term)
            for field in fields:
                for phrase in ignored:
                    field = re.sub(phrase_pattern(phrase), " ", field)
                if re.search(pattern, field):
                    return True
            return False
        for field in compact:
            for phrase in ignored:
                field = field.replace(phrase, " ")
            if term in field:
                return True
        return False

    for family in rules:
        groups = family.get("all_groups")
        exceptions = family.get("term_context_exceptions", {})
        if any(matches(term, exceptions) for term in family.get("terms", [])) or (
            groups and all(any(matches(term, exceptions) for term in group) for group in groups)
        ):
            return family["id"]
    return None


TOPIC_INDEX_FILENAME = "已制作科普选题索引.md"
LOCK_FILENAME = ".science-topic-index.lock"
DEFAULT_CONFIG_REL = Path("config") / "video-storage.local.json"
INDEX_HEADERS = [
    "主题对象",
    "核心问题/标题",
    "核心机制关键词",
    "合集分类",
    "剧集标识",
    "当前状态",
    "日期",
    "平台/备注",
]
STORAGE_BUCKETS = (
    ("archive", "已发布"),
    ("release-candidate", "待发布"),
    ("review-pending", "待评审"),
)

_STRIP_RE = re.compile(
    r"[\s《》〈〉「」『』“”\"'‘’【】\[\]()（）？?！!，,。、：:；;·•・\-_—/+]+"
)
_BACKTICK_RE = re.compile(r"`([^`]+)`")
_TOKEN_SPLIT_RE = re.compile(r"[、,，/；;\s（）()]+")
_SLUG_PREFIX_RE = re.compile(r"^(?:\d{8}-|ep\d+-|w\d+[_-])", re.IGNORECASE)
_SLUG_GENERIC = {
    "video", "final", "zh", "en", "v1", "v2", "v3", "v4", "v5", "v6", "v7", "v8",
    "nas", "v001", "v002", "vork", "feed", "feed916", "textless", "1080p",
    "science", "principle", "project", "ep01", "ep02", "ep03", "ep04", "ep05",
}
_GENERIC_WORDS = {
    "为什么", "怎么", "怎样", "如何", "什么", "原理", "机制", "科学", "科普",
    "居然", "竟然", "还是", "总是", "一直", "其实", "到底", "不会", "不能",
    "可以", "没有", "这么", "那么", "一种", "一个", "这个", "那个",
} | _SLUG_GENERIC


def resolve_archive_root(
    archive_root: str | Path | None = None,
    config_path: str | Path | None = None,
) -> Path:
    """Resolve archive_root from CLI arg, env override, or gitignored local config."""
    if archive_root:
        root = Path(archive_root)
        if not root.is_absolute():
            raise ValueError(f"--archive-root must be an absolute path: {root}")
        return root

    env_val = os.environ.get("SCIENCE_VIDEO_ARCHIVE_ROOT", "").strip()
    if env_val:
        root = Path(env_val)
        if not root.is_absolute():
            raise ValueError(f"SCIENCE_VIDEO_ARCHIVE_ROOT must be an absolute path: {root}")
        return root

    cfg = Path(config_path) if config_path else (Path(__file__).resolve().parents[1] / DEFAULT_CONFIG_REL)
    if not cfg.is_file():
        raise ValueError(
            f"Archive root not configured: set SCIENCE_VIDEO_ARCHIVE_ROOT or create {cfg.name}"
        )
    data = json.loads(cfg.read_text(encoding="utf-8-sig"))
    raw = data.get("archive_root", "") if isinstance(data, dict) else ""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"{cfg} must define a non-empty archive_root")
    root = Path(raw.strip())
    if not root.is_absolute():
        raise ValueError(f"archive_root in {cfg} must be an absolute path: {root}")
    return root


def normalize_text(text: str) -> str:
    return _STRIP_RE.sub("", (text or "").strip()).lower()


def _escape_cell(value: str) -> str:
    return (value or "").replace("|", "｜").replace("\r", " ").replace("\n", " ").strip()


def _status_bucket(status: str) -> str:
    s = (status or "").strip()
    if s.startswith("已发布"):
        return "published"
    if s.startswith("待发布") or s.startswith("已投稿"):
        return "release_candidate"
    if s.startswith("待评审"):
        return "review_pending"
    return "local_or_wip"


def _row_sort_key(row: dict[str, str]) -> tuple[int, str, str]:
    d = (row.get("date") or "").strip()
    # Sort newest date first, empty dates last, then slug ascending
    if d:
        inv = "".join(chr(255 - ord(c)) for c in d[:10])
        return (0, inv, (row.get("slug") or row.get("topic") or "").lower())
    return (1, "", (row.get("slug") or row.get("topic") or "").lower())


def _extract_backtick_aliases(notes: str) -> list[str]:
    aliases: list[str] = []
    for token in _BACKTICK_RE.findall(notes or ""):
        t = token.strip()
        if t and ("-" in t or "_" in t or t.startswith("ep")):
            aliases.append(t)
    return aliases


def _is_cjk_char(ch: str) -> bool:
    return "\u4e00" <= ch <= "\u9fff"


def _clean_keywords(text: str) -> list[str]:
    out: list[str] = []
    for raw in _TOKEN_SPLIT_RE.split(text or ""):
        norm = normalize_text(raw)
        if not norm or norm in _GENERIC_WORDS:
            continue
        has_cjk = any(_is_cjk_char(c) for c in norm)
        if (has_cjk and len(norm) >= 2) or (not has_cjk and len(norm) >= 4):
            if norm not in out:
                out.append(norm)
    return out


def slug_tokens(slug: str) -> set[str]:
    cleaned = _SLUG_PREFIX_RE.sub("", (slug or "").strip().lower())
    tokens: set[str] = set()
    for part in re.split(r"[-_.\s]+", cleaned):
        p = part.strip()
        if len(p) >= 3 and p not in _SLUG_GENERIC and not p.isdigit():
            tokens.add(p)
    return tokens


def _merge_delimited(old: str, new: str, sep: str = "、") -> str:
    items: list[str] = []
    for chunk in (old or "", new or ""):
        for part in re.split(r"[、,，]+", chunk):
            p = part.strip()
            if p and p not in items:
                items.append(p)
    return sep.join(items)


def _merge_notes(old: str, new: str) -> str:
    a = (old or "").strip()
    b = (new or "").strip()
    if not a:
        return b
    if not b or b in a:
        return a
    if a in b:
        return b
    return f"{a}；{b}"


@contextmanager
def exclusive_file_lock(path: Path):
    """Advisory file lock with clean release on Windows and POSIX."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as stream:
        stream.seek(0)
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.{os.getpid()}.tmp"
    try:
        with tmp.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        raise


def read_topic_index(index_path: Path | None) -> list[dict[str, str]]:
    if index_path is None or not index_path.is_file():
        return []
    rows: list[dict[str, str]] = []
    for raw_line in index_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 2:
            continue
        if cells[0] == INDEX_HEADERS[0] and cells[1] == INDEX_HEADERS[1]:
            continue
        if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
            continue
        if not any(cells):
            continue
        rows.append({
            "topic": cells[0] if len(cells) > 0 else "",
            "title": cells[1] if len(cells) > 1 else "",
            "mechanisms": cells[2] if len(cells) > 2 else "",
            "collection": cells[3] if len(cells) > 3 else "",
            "slug": cells[4] if len(cells) > 4 else "",
            "status": cells[5] if len(cells) > 5 else "",
            "date": cells[6] if len(cells) > 6 else "",
            "notes": cells[7] if len(cells) > 7 else "",
        })
    return rows


def _format_table(rows: list[dict[str, str]]) -> list[str]:
    lines = [
        "| " + " | ".join(INDEX_HEADERS) + " |",
        "| " + " | ".join(["---"] * len(INDEX_HEADERS)) + " |",
    ]
    for r in rows:
        vals = [
            _escape_cell(r.get("topic", "")),
            _escape_cell(r.get("title", "")),
            _escape_cell(r.get("mechanisms", "")),
            _escape_cell(r.get("collection", "")),
            _escape_cell(r.get("slug", "")),
            _escape_cell(r.get("status", "")),
            _escape_cell(r.get("date", "")),
            _escape_cell(r.get("notes", "")),
        ]
        lines.append("| " + " | ".join(vals) + " |")
    return lines


def write_topic_index(index_path: Path, rows: list[dict[str, str]]) -> dict[str, int]:
    """Group rows by status, sort deterministically, and write atomic Markdown."""
    grouped: dict[str, list[dict[str, str]]] = {
        "published": [],
        "release_candidate": [],
        "review_pending": [],
        "local_or_wip": [],
    }
    for row in rows:
        grouped[_status_bucket(row.get("status", ""))].append(row)
    for bucket in grouped.values():
        bucket.sort(key=_row_sort_key)

    n1 = len(grouped["published"])
    n2 = len(grouped["release_candidate"])
    n3 = len(grouped["review_pending"])
    n4 = len(grouped["local_or_wip"])
    total = n1 + n2 + n3 + n4

    lines = [
        "# 已制作科普选题索引",
        "",
        "> 本文件位于科普归档根目录（`config/video-storage.local.json` 中配置的 `archive_root`），用于记录已发布、待发布、待评审及本地已制作/已启动的科普选题。",
        "> 每次策划或启动新选题前须先运行 `scripts/topic_index.py check-duplicate` 检索本表（同时核对 `archive/`、`release-candidate/` 与 `review-pending/` 目录），避免重复选题；剧集交付、放行或归档时通过 `scripts/deliver_episode.py` 或 `index-add` / `init-index` 自动同步。",
        f"> 统计：已发布 {n1} 条 · 待发布成片 {n2} 条 · 待评审成片 {n3} 条 · 本地成片/制作中 {n4} 条 · 合计 {total} 条（不含私密非科普视频及已撤稿删除条目）。",
        "",
        "## 一、已发布作品",
        "",
        *_format_table(grouped["published"]),
        "",
        "## 二、待发布成片（release-candidate）",
        "",
        *_format_table(grouped["release_candidate"]),
        "",
        "## 三、待评审成片（review-pending）",
        "",
        *_format_table(grouped["review_pending"]),
        "",
        "## 四、本地已完成或已启动选题（本地成片 / 制作中）",
        "",
        *_format_table(grouped["local_or_wip"]),
        "",
    ]
    write_text_atomic(index_path, "\n".join(lines))
    return {
        "published": n1,
        "release_candidate": n2,
        "review_pending": n3,
        "local_or_wip": n4,
        "total": total,
    }


def indexed_slug_set(rows: list[dict[str, str]]) -> set[str]:
    covered: set[str] = set()
    for row in rows:
        slug_norm = normalize_text(row.get("slug", ""))
        if slug_norm:
            covered.add(slug_norm)
        for alias in _extract_backtick_aliases(row.get("notes", "")):
            alias_norm = normalize_text(alias)
            if alias_norm:
                covered.add(alias_norm)
    return covered


def _extract_folder_metadata(ep_dir: Path) -> dict[str, str]:
    title = ""
    topic = ""
    mechanisms = ""
    collection = ""
    candidates = (
        "delivery-manifest.json",
        "publish_kit/publish-manifest.json",
        "materials/script/topic-decision.json",
        "materials/records/topic-anchor.json",
        "materials/records/episode.zh.json",
        "materials/records/episode.json",
        "topic-anchor.json",
        "episode.zh.json",
        "episode.json",
    )
    for candidate in candidates:
        fp = ep_dir / candidate
        if not fp.is_file():
            continue
        try:
            data = json.loads(fp.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        if not title:
            t = data.get("title")
            if not t and isinstance(data.get("topic"), dict):
                t = (data["topic"].get("current") or {}).get("title")
            if isinstance(t, str) and t.strip():
                title = t.strip()
        if not topic:
            ct = data.get("cover_topic")
            if isinstance(ct, str) and ct.strip():
                topic = ct.strip()
            elif isinstance(data.get("topic"), str) and data["topic"].strip():
                topic = data["topic"].strip()
        if not mechanisms:
            mechs = data.get("mechanisms")
            if isinstance(mechs, list):
                joined = "、".join(str(m).strip() for m in mechs if str(m).strip())
                if joined:
                    mechanisms = joined
            elif isinstance(mechs, str) and mechs.strip():
                mechanisms = mechs.strip()
        if not collection:
            col_val = data.get("collection")
            if isinstance(col_val, str) and col_val.strip():
                collection = col_val.strip()
            elif isinstance(data.get("douyin_collection"), dict):
                col = data["douyin_collection"].get("title")
                if isinstance(col, str) and col.strip():
                    collection = col.strip()
    return {
        "topic": topic,
        "title": title,
        "mechanisms": mechanisms,
        "collection": collection,
    }


def scan_storage_folders(
    archive_root: Path,
    local_episodes: Path | None = None,
) -> list[dict[str, str]]:
    """Scan archive/, release-candidate/, review-pending/, and optional local episodes dir."""
    dirs: list[tuple[str, str, Path]] = []
    for folder_name, status_label in STORAGE_BUCKETS:
        dirs.append((folder_name, status_label, archive_root / folder_name))
    if local_episodes is not None:
        dirs.append(("local_episodes", "本地成片/制作中", Path(local_episodes)))

    entries: list[dict[str, str]] = []
    for source_label, status_label, base in dirs:
        if not base.is_dir():
            continue
        for sub in sorted(base.iterdir()):
            if not sub.is_dir() or sub.name.startswith(".") or sub.name.startswith("batch_"):
                continue
            meta = _extract_folder_metadata(sub)
            dt = datetime.fromtimestamp(sub.stat().st_mtime).strftime("%Y-%m-%d")
            entries.append({
                "source": source_label,
                "slug": sub.name,
                "topic": meta["topic"] or sub.name,
                "title": meta["title"],
                "mechanisms": meta["mechanisms"],
                "collection": meta["collection"],
                "status": status_label,
                "date": dt,
                "notes": f"来自 `{source_label}` 目录自动扫描",
            })
    return entries


def upsert_topic_index(
    archive_root: Path,
    *,
    topic: str,
    title: str = "",
    mechanisms: str = "",
    collection: str = "",
    slug: str = "",
    status: str = "已发布",
    date: str = "",
    notes: str = "",
    aliases: list[str] | None = None,
) -> dict[str, Any]:
    index_path = archive_root / TOPIC_INDEX_FILENAME
    lock_path = archive_root / LOCK_FILENAME
    norm_cand_slug = normalize_text(slug)
    norm_cand_topic = normalize_text(topic)
    if not norm_cand_slug and not norm_cand_topic:
        raise ValueError("At least one of topic or slug is required")

    final_notes = (notes or "").strip()
    if aliases:
        alias_str = "、".join(f"`{a.strip()}`" for a in aliases if a and a.strip())
        if alias_str:
            final_notes = _merge_notes(final_notes, f"含 {alias_str}")
    date_val = (date or "").strip() or datetime.now().strftime("%Y-%m-%d")

    with exclusive_file_lock(lock_path):
        rows = read_topic_index(index_path)
        matched_idx: int | None = None
        for idx, row in enumerate(rows):
            row_slug = normalize_text(row.get("slug", ""))
            row_topic = normalize_text(row.get("topic", ""))
            row_aliases = {normalize_text(a) for a in _extract_backtick_aliases(row.get("notes", ""))}
            if norm_cand_slug and (norm_cand_slug == row_slug or norm_cand_slug in row_aliases):
                matched_idx = idx
                break
            if norm_cand_topic and row_topic and norm_cand_topic == row_topic:
                matched_idx = idx
                break

        if matched_idx is not None:
            cur = rows[matched_idx]
            if topic.strip():
                cur["topic"] = topic.strip()
            if title.strip():
                cur["title"] = title.strip()
            if mechanisms.strip():
                cur["mechanisms"] = _merge_delimited(cur.get("mechanisms", ""), mechanisms.strip())
            if collection.strip():
                cur["collection"] = collection.strip()
            if slug.strip():
                cur["slug"] = slug.strip()
            if status.strip():
                cur["status"] = status.strip()
            if (date or "").strip():
                cur["date"] = date.strip()
            elif not cur.get("date"):
                cur["date"] = date_val
            if final_notes:
                cur["notes"] = _merge_notes(cur.get("notes", ""), final_notes)
            action = "updated"
            entry = cur
        else:
            entry = {
                "topic": topic.strip() or slug.strip(),
                "title": title.strip(),
                "mechanisms": _merge_delimited("", mechanisms.strip()),
                "collection": collection.strip(),
                "slug": slug.strip(),
                "status": status.strip() or "已发布",
                "date": date_val,
                "notes": final_notes,
            }
            rows.append(entry)
            action = "added"

        counts = write_topic_index(index_path, rows)

    return {
        "status": "ok",
        "action": action,
        "index_path": str(index_path),
        "entry": entry,
        "counts": counts,
    }


def matches_query(query: str, rec: dict[str, str]) -> bool:
    """A query hit is a match even when the same record also produces a warning."""
    key = normalize_text(query)
    return bool(key) and key in normalize_text(" ".join(
        rec.get(k, "") for k in ("topic", "title", "mechanisms", "collection", "slug", "notes")
    ))


def match_topic(
    cand_topic: str,
    cand_title: str,
    cand_slug: str,
    cand_mechanisms: str,
    rec: dict[str, str],
) -> str | None:
    """Compare candidate topic against an index row or scanned folder record."""
    c_slug = normalize_text(cand_slug)
    r_slug = normalize_text(rec.get("slug", ""))
    r_aliases = {normalize_text(a) for a in _extract_backtick_aliases(rec.get("notes", ""))}
    if c_slug and ((r_slug and c_slug == r_slug) or c_slug in r_aliases):
        return "exact"

    c_topic = normalize_text(cand_topic)
    r_topic = normalize_text(rec.get("topic", ""))
    if c_topic and r_topic and c_topic == r_topic:
        return "exact"

    c_title = normalize_text(cand_title)
    r_title = normalize_text(rec.get("title", ""))

    if c_topic and len(c_topic) >= 2:
        if (r_topic and (c_topic in r_topic or (len(r_topic) >= 2 and r_topic in c_topic))) or (
            r_title and c_topic in r_title
        ):
            return "likely"
    if c_title and len(c_title) >= 4:
        if r_title and (c_title == r_title or c_title in r_title or (len(r_title) >= 4 and r_title in c_title)):
            return "likely"

    c_mech_kws = _clean_keywords(cand_mechanisms)
    r_mech_kws = _clean_keywords(rec.get("mechanisms", ""))
    if c_mech_kws and r_mech_kws:
        for ck in c_mech_kws:
            for rk in r_mech_kws:
                if ck == rk or (len(ck) >= 3 and len(rk) >= 3 and (ck in rk or rk in ck)):
                    return "possible_overlap"

    c_all = set(_clean_keywords(" ".join((cand_topic, cand_title, cand_mechanisms))))
    r_all = set(_clean_keywords(" ".join((rec.get("topic", ""), rec.get("title", ""), rec.get("mechanisms", "")))))
    if len(c_all & r_all) >= 2:
        return "possible_overlap"

    if cand_slug and rec.get("slug"):
        if len(slug_tokens(cand_slug) & slug_tokens(rec["slug"])) >= 2:
            return "possible_overlap"

    return None


def cmd_status(args: argparse.Namespace) -> int:
    try:
        root = resolve_archive_root(args.archive_root, args.config)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False))
        return 2

    index_path = root / TOPIC_INDEX_FILENAME
    rows = read_topic_index(index_path)
    counts = {
        "published": sum(1 for r in rows if _status_bucket(r.get("status", "")) == "published"),
        "release_candidate": sum(1 for r in rows if _status_bucket(r.get("status", "")) == "release_candidate"),
        "review_pending": sum(1 for r in rows if _status_bucket(r.get("status", "")) == "review_pending"),
        "local_or_wip": sum(1 for r in rows if _status_bucket(r.get("status", "")) == "local_or_wip"),
        "total": len(rows),
    }

    covered = indexed_slug_set(rows)
    local_dir = Path(args.local_episodes) if args.local_episodes else None
    scanned = scan_storage_folders(root, local_episodes=local_dir)
    unindexed = [
        {"source": e["source"], "slug": e["slug"], "title": e["title"]}
        for e in scanned
        if normalize_text(e["slug"]) not in covered
    ]

    archive_dir = root / "archive"
    rc_dir = root / "release-candidate"
    rp_dir = root / "review-pending"
    out = {
        "status": "ok",
        "archive_root": str(root),
        "archive_root_accessible": root.is_dir(),
        "index_path": str(index_path),
        "index_exists": index_path.is_file(),
        "index_count": len(rows),
        "status_counts": counts,
        "archive_folder_count": sum(1 for p in archive_dir.iterdir() if p.is_dir() and not p.name.startswith(".")) if archive_dir.is_dir() else 0,
        "release_candidate_folder_count": sum(1 for p in rc_dir.iterdir() if p.is_dir() and not p.name.startswith(".") and not p.name.startswith("batch_")) if rc_dir.is_dir() else 0,
        "review_pending_folder_count": sum(1 for p in rp_dir.iterdir() if p.is_dir() and not p.name.startswith(".") and not p.name.startswith("batch_")) if rp_dir.is_dir() else 0,
        "unindexed_folders": unindexed,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_init_index(args: argparse.Namespace) -> int:
    try:
        root = resolve_archive_root(args.archive_root, args.config)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False))
        return 2

    index_path = root / TOPIC_INDEX_FILENAME
    lock_path = root / LOCK_FILENAME
    local_dir = Path(args.local_episodes) if args.local_episodes else None

    with exclusive_file_lock(lock_path):
        existed = index_path.is_file()
        rows = read_topic_index(index_path)
        covered = indexed_slug_set(rows)
        scanned = scan_storage_folders(root, local_episodes=local_dir)
        synced: list[str] = []
        for item in scanned:
            norm_s = normalize_text(item["slug"])
            if not norm_s or norm_s in covered:
                continue
            covered.add(norm_s)
            rows.append({
                "topic": item["topic"],
                "title": item["title"],
                "mechanisms": item["mechanisms"],
                "collection": item["collection"],
                "slug": item["slug"],
                "status": item["status"],
                "date": item["date"],
                "notes": item["notes"],
            })
            synced.append(item["slug"])
        if not existed or synced:
            counts = write_topic_index(index_path, rows)
        else:
            counts = {
                "published": sum(1 for r in rows if _status_bucket(r.get("status", "")) == "published"),
                "release_candidate": sum(1 for r in rows if _status_bucket(r.get("status", "")) == "release_candidate"),
                "review_pending": sum(1 for r in rows if _status_bucket(r.get("status", "")) == "review_pending"),
                "local_or_wip": sum(1 for r in rows if _status_bucket(r.get("status", "")) == "local_or_wip"),
                "total": len(rows),
            }

    state = "created" if not existed else ("synced" if synced else "exists")
    print(json.dumps({
        "status": state,
        "index_path": str(index_path),
        "synced_folders": synced,
        "counts": counts,
    }, ensure_ascii=False, indent=2))
    return 0


def cmd_index_add(args: argparse.Namespace) -> int:
    try:
        root = resolve_archive_root(args.archive_root, args.config)
        res = upsert_topic_index(
            root,
            topic=args.topic or "",
            title=args.title or "",
            mechanisms=args.mechanisms or "",
            collection=args.collection or "",
            slug=args.slug or "",
            status=args.status or "已发布",
            date=args.date or "",
            notes=args.notes or "",
            aliases=args.aliases,
        )
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


def cmd_check_duplicate(args: argparse.Namespace) -> int:
    try:
        root = resolve_archive_root(args.archive_root, args.config)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False))
        return 2

    index_path = root / TOPIC_INDEX_FILENAME
    rows = read_topic_index(index_path)
    covered = indexed_slug_set(rows)
    local_dir = Path(args.local_episodes) if args.local_episodes else None
    scanned = scan_storage_folders(root, local_episodes=local_dir)
    unindexed = [e for e in scanned if normalize_text(e["slug"]) not in covered]

    if args.list_all:
        print(json.dumps({
            "status": "ok",
            "index_path": str(index_path),
            "index_exists": index_path.is_file(),
            "index_count": len(rows),
            "indexed_topics": rows,
            "unindexed_folders": unindexed,
        }, ensure_ascii=False, indent=2))
        return 0

    cand_topic = (args.topic or "").strip()
    cand_title = (args.title or "").strip()
    cand_slug = (args.slug or "").strip()
    cand_mech = (args.mechanisms or "").strip()
    query = (args.query or "").strip()

    if not any((cand_topic, cand_title, cand_slug, cand_mech, query)):
        print(json.dumps({
            "status": "error",
            "message": "Pass --topic, --title, --slug, --mechanisms, --query, or --list",
        }, ensure_ascii=False))
        return 2

    matches: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    def _inspect_record(rec: dict[str, str], source: str) -> None:
        if query:
            if matches_query(query, rec):
                matches.append({"source": source, "match_type": "query", **rec})
            if not any((cand_topic, cand_title, cand_slug, cand_mech)):
                return
        level = match_topic(cand_topic, cand_title, cand_slug, cand_mech, rec)
        if level in ("exact", "likely"):
            if not any(m.get("slug") == rec.get("slug") and m.get("topic") == rec.get("topic") and m.get("source") == source for m in matches):
                matches.append({"source": source, "match_type": level, **rec})
        elif level == "possible_overlap":
            warnings.append({"source": source, "match_type": level, **rec})

    for row in rows:
        _inspect_record(row, "topic_index")
    for entry in unindexed:
        _inspect_record(entry, entry["source"])

    is_dup = len(matches) > 0
    if is_dup:
        status_str = "duplicate"
    elif not rows:
        # An absent, empty or unparseable index is not evidence of novelty.
        status_str = "unchecked"
    elif warnings:
        status_str = "possible_overlap"
    else:
        status_str = "clear"

    out = {
        "status": status_str,
        "duplicate": is_dup,
        "editorial_exclusion": editorial_exclusion(cand_topic, cand_title, cand_slug, cand_mech),
        "candidate": {
            "topic": cand_topic,
            "title": cand_title,
            "slug": cand_slug,
            "mechanisms": cand_mech,
            "query": query,
        },
        "index_path": str(index_path),
        "index_exists": index_path.is_file(),
        "index_count": len(rows),
        "matches": matches,
        "warnings": warnings,
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if status_str == "unchecked":
        return 2
    return 1 if is_dup else 0


def _add_common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--archive-root", default=None, help="Override archive_root directory")
    parser.add_argument("--config", default=None, help="Override path to video-storage.local.json")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_stat = sub.add_parser("status", help="Show archive root, index status, and unindexed folders")
    _add_common_args(p_stat)
    p_stat.add_argument("--local-episodes", default=None, help="Optional local episodes directory to scan")
    p_stat.set_defaults(func=cmd_status)

    p_init = sub.add_parser("init-index", help="Create 已制作科普选题索引.md if missing and import unindexed folders")
    _add_common_args(p_init)
    p_init.add_argument("--local-episodes", default=None, help="Optional local episodes directory to import")
    p_init.set_defaults(func=cmd_init_index)

    p_add = sub.add_parser("index-add", help="Add or update a made science-video topic entry")
    _add_common_args(p_add)
    p_add.add_argument("--topic", default="", help="Concrete object or phenomenon name")
    p_add.add_argument("--title", default="", help="Main question or video title")
    p_add.add_argument("--mechanisms", default="", help="Core physical/scientific mechanism keywords")
    p_add.add_argument("--collection", default="", help="Douyin standing collection title")
    p_add.add_argument("--slug", default="", help="Episode folder slug/ID")
    p_add.add_argument("--status", default="已发布", help="Status (已发布, 待发布, 待评审, 已投稿待归档, 本地成片, 制作中/试样)")
    p_add.add_argument("--date", default="", help="Date (YYYY-MM-DD; defaults to today)")
    p_add.add_argument("--notes", default="", help="Platform/archive notes and superseded alias slugs")
    p_add.add_argument("--aliases", nargs="*", default=None, help="Additional folder slugs covered by this entry")
    p_add.set_defaults(func=cmd_index_add)

    p_dup = sub.add_parser("check-duplicate", help="Check 已制作科普选题索引.md and archive/release-candidate/review-pending folders")
    _add_common_args(p_dup)
    p_dup.add_argument("--topic", default="", help="Candidate object/phenomenon name")
    p_dup.add_argument("--title", default="", help="Candidate question/title")
    p_dup.add_argument("--slug", default="", help="Candidate episode slug")
    p_dup.add_argument("--mechanisms", default="", help="Candidate core mechanism keywords")
    p_dup.add_argument("--query", default="", help="Free-text search keyword")
    p_dup.add_argument("--list", dest="list_all", action="store_true", help="List all indexed topics and unindexed folders")
    p_dup.add_argument("--local-episodes", default=None, help="Optional local episodes directory to include")
    p_dup.set_defaults(func=cmd_check_duplicate)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
