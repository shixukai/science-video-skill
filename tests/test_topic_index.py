"""Unit tests for scripts/topic_index.py using isolated temporary directories."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "topic_index.py"
spec = importlib.util.spec_from_file_location("topic_index", SCRIPT)
topic_index = importlib.util.module_from_spec(spec)
spec.loader.exec_module(topic_index)


def _run_cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = topic_index.main(argv)
    return rc, json.loads(buf.getvalue())


class TopicIndexTests(unittest.TestCase):
    def test_metadata_updates_do_not_publish_a_topic(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = ["index-add", "--archive-root", tmp, "--topic", "Example", "--slug", "example"]
            result = _run_cli(args)[1]
            self.assertEqual(result["entry"]["status"], "制作中/试样")
            self.assertEqual(result["counts"]["published"], 0)
            self.assertEqual(_run_cli([*args, "--status", "待评审"])[0], 0)
            edited = _run_cli([*args, "--notes", "metadata only"])[1]
            self.assertEqual(edited["entry"]["status"], "待评审")

    def test_same_subject_different_question_still_needs_a_reviewed_distinction(self):
        with tempfile.TemporaryDirectory() as tmp:
            old, new = "缆车进站为什么会慢下来？", "缆车为什么能通过支架？"
            topic_index.upsert_topic_index(Path(tmp), topic="缆车", title=old, slug="station-x",
                                           mechanisms="脱挂抱索器")
            check = ["check-duplicate", "--archive-root", tmp]
            for extra in (["--topic", "缆车"], ["--topic", "架空缆车"], ["--topic", "缆车", "--title", "缆车"],
                          ["--title", old.rstrip("？")], ["--topic", "缆车", "--title", new, "--slug", "station-x"]):
                code, data = _run_cli(check + extra)
                self.assertEqual((code, data["status"]), (1, "duplicate"), extra)
            for subject in ("缆车", "架空缆车"):
                code, lookup = _run_cli(check + ["--topic", subject, "--title", new, "--mechanisms", "托索轮组"])
                self.assertEqual((code, lookup["status"], lookup["matches"]), (0, "possible_overlap", []))
                self.assertEqual([w["title"] for w in lookup["warnings"]], [old])

            item = dict(topic=subject, title=new, mechanisms=["托索轮组"], duplicate_check=lookup)
            source = Path(tmp) / "input.json"
            for update, expected in (({}, 2), (dict(distinct_angle_verified=True), 2),
                                     (dict(note="The support sheaves, not the station grip."), 0)):
                lookup.update(update)
                for args, payload in ((["topic-outline"], {"items": [item]}),
                                      (["topic-manifest", "--slug", "support", "--out-dir", tmp], item)):
                    source.write_text(json.dumps(payload), encoding="utf-8")
                    run = subprocess.run(
                        [sys.executable, "-B", "-X", "utf8", str(SCRIPT.with_name("deliver_episode.py")),
                         *args, "--input-json", str(source)], capture_output=True, encoding="utf-8", timeout=30)
                    self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
                    if expected:
                        self.assertIn("series lookup", run.stdout)
                        self.assertFalse((Path(tmp) / "topic-decision.json").exists())

    def test_literal_slug_beats_shared_subject_in_both_row_orders_and_round_trips(self):
        for order in (("station-x", "station_x"), ("station_x", "station-x")):
            with self.subTest(order=order), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / topic_index.TOPIC_INDEX_FILENAME
                rows = [dict(slug=s, topic="缆车", title=f"Question {i}", status="待评审", date=f"2026-01-0{2-i}",
                             mechanisms=f"mechanism {i}", notes=f"notes {i}") for i, s in enumerate(order)]
                topic_index.write_topic_index(path, rows)
                before = topic_index.read_topic_index(path)
                self.assertEqual([r["slug"] for r in before], list(order))
                add = ["index-add", "--archive-root", tmp, "--topic", "缆车", "--status", "待发布", "--slug"]
                self.assertEqual(_run_cli(add + ["station_x"])[1]["action"], "updated")
                self.assertEqual(_run_cli(add + ["stationx", "--title", "Other question"])[1]["action"], "added")
                after = topic_index.read_topic_index(path)
                self.assertEqual(len(after), 3)
                actual = {r["slug"]: r for r in after}
                self.assertEqual(set(actual), {"station-x", "station_x", "stationx"})
                for row in before:
                    if row["slug"] == "station_x":
                        row["status"] = "待发布"
                    self.assertEqual(actual[row["slug"]], row)
                for slug in actual:
                    code, result = _run_cli(["check-duplicate", "--archive-root", tmp, "--slug", slug])
                    self.assertEqual((code, [r["slug"] for r in result["matches"]]), (1, [slug]))

    def test_ambiguous_index_updates_leave_exact_bytes_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / topic_index.TOPIC_INDEX_FILENAME
            a = dict(topic="Station", title="First question", slug="id-1", notes="含 `alias`")
            b = dict(topic="Station", title="Second question", slug="id-2", notes="替代旧版 `alias`")
            for other, extra in ((b, []), (b, ["--slug", "alias"]), (dict(b, slug="id-1"), ["--slug", "id-1"]),
                                 (b, ["--slug", "id-1", "--aliases", "id-2"])):
                topic_index.write_topic_index(path, [a, other])
                before = path.read_bytes()
                code, data = _run_cli(["index-add", "--archive-root", tmp, "--topic", "Station", *extra])
                self.assertEqual(code, 2, data)
                self.assertIn("Ambiguous", data["message"])
                self.assertEqual(before, path.read_bytes())

    def test_legacy_unkeyed_row_and_explicit_alias_but_not_arbitrary_backticks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cmd = ["index-add", "--archive-root", tmp, "--topic", "Station", "--title", "Which exit?"]
            self.assertEqual(_run_cli(cmd)[1]["action"], "added")
            self.assertEqual(_run_cli(cmd + ["--slug", "id-1", "--aliases", "oldslug", "old-2",
                                            "--notes", "来自 `release-candidate` 目录自动扫描"])[1]["action"], "updated")
            self.assertEqual(_run_cli(cmd + ["--slug", "oldslug"])[1]["action"], "updated")
            rows = topic_index.read_topic_index(root / topic_index.TOPIC_INDEX_FILENAME)
            self.assertEqual(len(rows), 1)
            self.assertEqual(topic_index.indexed_slug_set(rows), {"id-1", "oldslug", "old-2"})
            self.assertEqual(_run_cli(cmd + ["--slug", "release-candidate"])[1]["action"], "added")

    def test_negative_or_incidental_notes_do_not_alias_unrelated_slugs(self):
        for notes in ("不含 `tower`", "不包含 `tower`", "Not an alias `tower`",
                      "检查完毕；并非别名 `tower`", "引用同名 (alias `tower`)"):
            with self.subTest(notes=notes), tempfile.TemporaryDirectory() as tmp:
                index = Path(tmp) / topic_index.TOPIC_INDEX_FILENAME
                add = ["index-add", "--archive-root", tmp]
                self.assertEqual(_run_cli([*add, "--topic", "Railway", "--slug", "station-x",
                                           "--status", "已发布", "--notes", notes])[0], 0)
                before = index.read_bytes()
                original, = topic_index.read_topic_index(index)
                code, lookup = _run_cli(["check-duplicate", "--archive-root", tmp, "--slug", "tower"])
                self.assertEqual((code, lookup["status"]), (0, "clear"))
                self.assertEqual(before, index.read_bytes())

                code, update = _run_cli([*add, "--topic", "Building", "--slug", "tower", "--status", "待评审"])
                self.assertEqual((code, update["action"]), (0, "added"))
                after = {row["slug"]: row for row in topic_index.read_topic_index(index)}
                self.assertEqual(set(after), {"station-x", "tower"})
                self.assertEqual(after["station-x"], original)

    def test_explicit_alias_is_appended_not_swallowed_by_negative_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            index = Path(tmp) / topic_index.TOPIC_INDEX_FILENAME
            add = ["index-add", "--archive-root", tmp, "--topic", "Station", "--slug", "station-x"]
            note = "不含 `tower`"
            self.assertEqual(_run_cli([*add, "--notes", note])[0], 0)
            explicit = [*add, "--aliases", "tower"]
            self.assertEqual(_run_cli(explicit)[0], 0)
            before = index.read_bytes()
            row, = topic_index.read_topic_index(index)
            self.assertEqual(row["notes"], "不含 `tower`；含 `tower`")
            self.assertEqual(topic_index.indexed_slug_set([row]), {"station-x", "tower"})
            self.assertEqual(_run_cli(explicit)[0], 0)
            self.assertEqual(before, index.read_bytes())

    @patch.dict(os.environ, {"SCIENCE_VIDEO_ARCHIVE_ROOT": ""})
    def test_three_custom_tiers_batch_episodes_and_literal_ids_in_list_status_and_sync(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "config.json"
            settings = {"archive_root": tmp}
            tiers = {"archive_dir": ("archive", "station_x"),
                     "release_candidate_dir": ("release-candidate", "stationx"),
                     "review_dir": ("review-pending", "batch_valid")}
            topic_index.upsert_topic_index(root, topic="Existing", slug="station-x")
            for key, (tier, slug) in tiers.items():
                base = root / f"custom-{tier}"
                settings[key] = str(base)
                (base / slug).mkdir(parents=True)
                (base / "batch_container").mkdir()
                (base / slug / "delivery-manifest.json").write_text(
                    json.dumps({"topic": f"Subject {slug}", "title": f"Question {slug}"}), encoding="utf-8")
            config.write_text(json.dumps(settings), encoding="utf-8")
            cfg = ["--config", str(config)]
            expected = {slug for _, slug in tiers.values()}
            _, status = _run_cli(["status", *cfg])
            self.assertEqual({r["slug"] for r in status["unindexed_folders"]}, expected)
            for tier, slug in tiers.values():
                self.assertEqual(status[tier.replace("-", "_") + "_folder_count"], 1)
                code, data = _run_cli(["check-duplicate", *cfg, "--slug", slug])
                self.assertEqual((code, data["matches"][0]["source"]), (1, tier))
            _, listed = _run_cli(["check-duplicate", *cfg, "--list"])
            self.assertEqual({r["slug"] for r in listed["unindexed_folders"]}, expected)
            self.assertEqual(set(_run_cli(["init-index", *cfg])[1]["synced_folders"]), expected)
            self.assertEqual(_run_cli(["init-index", *cfg])[1]["synced_folders"], [])
            self.assertEqual(_run_cli(["status", *cfg])[1]["index_count"], 4)
            rows = topic_index.read_topic_index(root / topic_index.TOPIC_INDEX_FILENAME)
            self.assertEqual(topic_index.indexed_slug_set(rows), expected | {"station-x"})

    def test_scan_prefers_public_and_episode_titles_to_working_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "archive" / "batch_title"

            def put(name, record):
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(record), encoding="utf-8")

            def check(title, topic="Station"):
                code, data = _run_cli(["check-duplicate", "--archive-root", tmp, "--list"])
                self.assertEqual(code, 0)
                row, = data["unindexed_folders"]
                self.assertEqual((row["title"], row["topic"]), (title, topic))

            put("materials/script/topic-decision.json", {"topic": "Station", "title": "Working label"})
            check("Working label")
            packet = {"title": " ", "topic": {"current": {"title": "Packet title", "question": "Draft?"}}}
            put("materials/records/episode.json", packet)
            check("Packet title")
            put("materials/records/episode.json", dict(packet, title="Reviewed title"))
            check("Reviewed title")
            publish = "publish_kit/publish-manifest.json"
            put(publish, {"public_copy": {"title": "Published title", "title_subject": "Railway"}})
            check("Published title", "Railway")
            put("delivery-manifest.json", {"title": "Delivered title", "topic": "Station"})
            check("Delivered title")
            put("delivery-manifest.json", {"topic": "Station"})
            put(publish, {"public_copy": {"title": ""}})
            put("materials/records/episode.json", {})
            check("")

    @patch.dict(os.environ, {"SCIENCE_VIDEO_ARCHIVE_ROOT": ""})
    def test_unavailable_override_never_clears_or_writes_but_explicit_roots_take_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            topic_index.upsert_topic_index(root, topic="Existing", slug="known")
            index = root / topic_index.TOPIC_INDEX_FILENAME
            before = index.read_bytes()
            config = root / "config.json"
            cfg = ["--config", str(config)]
            for path in ("relative", str(root / "missing")):
                config.write_text(json.dumps({"archive_root": tmp, "review_dir": path}), encoding="utf-8")
                for cmd in (["check-duplicate", "--topic", "Other"], ["init-index"]):
                    self.assertEqual(_run_cli(cmd + cfg)[0], 2)
                    self.assertEqual(index.read_bytes(), before)
                cmd = ["check-duplicate", *cfg, "--slug", "known"]
                self.assertEqual(_run_cli(cmd + ["--archive-root", tmp])[0], 1)
                with patch.dict(os.environ, {"SCIENCE_VIDEO_ARCHIVE_ROOT": tmp}):
                    self.assertEqual(_run_cli(cmd)[0], 1)
                    self.assertEqual(_run_cli(cmd + ["--archive-root", ""])[0], 2)

    def test_no_rows_cannot_imply_novelty(self):
        with tempfile.TemporaryDirectory() as tmp:
            for contents in (None, "", "unparseable"):
                if contents is not None:
                    (Path(tmp) / topic_index.TOPIC_INDEX_FILENAME).write_text(contents, encoding="utf-8")
                rc, data = _run_cli(["check-duplicate","--archive-root",tmp,"--topic","Synthetic"])
                self.assertEqual(rc, 2)
                self.assertEqual(data["status"], "unchecked")
                self.assertEqual(data["index_count"], 0)

    def test_init_index_imports_unindexed_and_skips_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "archive" / "ep-alpha-v2").mkdir(parents=True)
            (root / "archive" / "ep-alpha-v1").mkdir(parents=True)
            (root / "archive" / "ep-beta").mkdir(parents=True)
            (root / "release-candidate" / "ep-gamma").mkdir(parents=True)
            (root / "release-candidate" / "ep-gamma" / "topic-anchor.json").write_text(
                json.dumps({
                    "title": "伽马装置为什么能单向锁死？",
                    "cover_topic": "伽马单向锁",
                    "douyin_collection": {"title": "透视日常造物"},
                }, ensure_ascii=False),
                encoding="utf-8",
            )

            # Seed an existing entry covering ep-alpha-v2 and its alias ep-alpha-v1
            rc_add, _ = _run_cli([
                "index-add",
                "--archive-root", str(root),
                "--topic", "阿尔法阀门",
                "--title", "阿尔法阀门为什么不漏水？",
                "--mechanisms", "弹性密封圈、单向阀瓣",
                "--collection", "透视日常造物",
                "--slug", "ep-alpha-v2",
                "--status", "已发布",
                "--date", "2026-11-20",
                "--notes", "抖音（替代旧版 `ep-alpha-v1`）",
            ])
            self.assertEqual(rc_add, 0)

            rc_stat, stat = _run_cli(["status", "--archive-root", str(root)])
            self.assertEqual(rc_stat, 0)
            self.assertEqual(stat["index_count"], 1)
            unindexed_slugs = {item["slug"] for item in stat["unindexed_folders"]}
            self.assertEqual(unindexed_slugs, {"ep-beta", "ep-gamma"})

            rc_init, init_res = _run_cli(["init-index", "--archive-root", str(root)])
            self.assertEqual(rc_init, 0)
            self.assertEqual(init_res["status"], "synced")
            self.assertEqual(set(init_res["synced_folders"]), {"ep-beta", "ep-gamma"})
            self.assertEqual(init_res["counts"]["total"], 3)
            self.assertEqual(init_res["counts"]["published"], 2)
            self.assertEqual(init_res["counts"]["release_candidate"], 1)

            rows = topic_index.read_topic_index(root / topic_index.TOPIC_INDEX_FILENAME)
            gamma = next(r for r in rows if r["slug"] == "ep-gamma")
            self.assertEqual(gamma["topic"], "伽马单向锁")
            self.assertEqual(gamma["title"], "伽马装置为什么能单向锁死？")
            self.assertEqual(gamma["collection"], "透视日常造物")

    def test_index_add_upsert_and_promote_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rc1, res1 = _run_cli([
                "index-add",
                "--archive-root", str(root),
                "--topic", "气动弹簧杆",
                "--title", "升降椅怎么一拉把手就上下？",
                "--mechanisms", "高压氮气、单向阀门",
                "--collection", "透视日常造物",
                "--slug", "20261126-chair-lift",
                "--status", "待发布",
                "--date", "2026-11-26",
                "--notes", "NAS release-candidate",
            ])
            self.assertEqual(rc1, 0)
            self.assertEqual(res1["action"], "added")
            self.assertEqual(res1["counts"]["release_candidate"], 1)
            self.assertEqual(res1["counts"]["published"], 0)

            # Promote to 已发布 and merge notes/mechanisms
            rc2, res2 = _run_cli([
                "index-add",
                "--archive-root", str(root),
                "--topic", "气动弹簧杆",
                "--mechanisms", "气压回弹锁位",
                "--slug", "20261126-chair-lift",
                "--status", "已发布",
                "--date", "2026-11-27",
                "--notes", "抖音已发布",
            ])
            self.assertEqual(rc2, 0)
            self.assertEqual(res2["action"], "updated")
            self.assertEqual(res2["counts"]["release_candidate"], 0)
            self.assertEqual(res2["counts"]["published"], 1)
            self.assertIn("高压氮气", res2["entry"]["mechanisms"])
            self.assertIn("气压回弹锁位", res2["entry"]["mechanisms"])
            self.assertIn("NAS release-candidate", res2["entry"]["notes"])
            self.assertIn("抖音已发布", res2["entry"]["notes"])

            text = (root / topic_index.TOPIC_INDEX_FILENAME).read_text(encoding="utf-8")
            sec1_pos = text.index("## 一、已发布作品")
            sec2_pos = text.index("## 二、待发布成片")
            row_pos = text.index("20261126-chair-lift")
            self.assertTrue(sec1_pos < row_pos < sec2_pos)

    def test_check_duplicate_modes_and_unindexed_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _run_cli([
                "index-add",
                "--archive-root", str(root),
                "--topic", "老式电饭煲",
                "--title", "电饭煲没有芯片，饭熟怎么自动跳保温？",
                "--mechanisms", "居里点铁氧体磁钢、103℃失磁、微动开关",
                "--collection", "透视日常造物",
                "--slug", "20261122-rice-cooker-curie-magnet",
                "--status", "已发布",
                "--date", "2026-11-23",
            ])
            # Also put an unindexed folder directly in release-candidate
            (root / "release-candidate" / "20261130-unindexed-kettle").mkdir(parents=True)
            (root / "release-candidate" / "20261130-unindexed-kettle" / "topic-anchor.json").write_text(
                json.dumps({"title": "电水壶不盖盖子怎么一直烧？", "cover_topic": "电水壶蒸汽跳闸"}, ensure_ascii=False),
                encoding="utf-8",
            )

            # Exact slug match -> exit 1
            rc, res = _run_cli(["check-duplicate", "--archive-root", str(root), "--slug", "20261122-rice-cooker-curie-magnet"])
            self.assertEqual(rc, 1)
            self.assertEqual(res["status"], "duplicate")

            # Exact topic match -> exit 1
            rc, res = _run_cli(["check-duplicate", "--archive-root", str(root), "--topic", "老式电饭煲"])
            self.assertEqual(rc, 1)
            self.assertEqual(res["status"], "duplicate")

            # Likely substring match -> exit 1
            rc, res = _run_cli(["check-duplicate", "--archive-root", str(root), "--topic", "电饭煲"])
            self.assertEqual(rc, 1)
            self.assertEqual(res["status"], "duplicate")
            self.assertEqual(res["matches"][0]["match_type"], "likely")

            # Query match -> exit 1
            rc, res = _run_cli(["check-duplicate", "--archive-root", str(root), "--query", "居里点"])
            self.assertEqual(rc, 1)
            self.assertEqual(res["status"], "duplicate")
            self.assertEqual(res["matches"][0]["match_type"], "query")

            # Unindexed folder catch -> exit 1
            rc, res = _run_cli(["check-duplicate", "--archive-root", str(root), "--topic", "电水壶"])
            self.assertEqual(rc, 1)
            self.assertEqual(res["status"], "duplicate")
            self.assertEqual(res["matches"][0]["source"], "release-candidate")

            # Mechanism overlap -> exit 0, possible_overlap
            rc, res = _run_cli([
                "check-duplicate",
                "--archive-root", str(root),
                "--topic", "恒温焊台烙铁",
                "--mechanisms", "居里点铁氧体磁钢",
            ])
            self.assertEqual(rc, 0)
            self.assertEqual(res["status"], "possible_overlap")
            self.assertFalse(res["duplicate"])

            # Genuinely new topic -> exit 0, clear
            rc, res = _run_cli([
                "check-duplicate",
                "--archive-root", str(root),
                "--topic", "机械键盘青轴开关",
                "--title", "机械键盘青轴按下去为什么会发出清脆咔哒声？",
                "--mechanisms", "发声滑块、金属弹片",
            ])
            self.assertEqual(rc, 0)
            self.assertEqual(res["status"], "clear")
            self.assertEqual(res["matches"], [])
            self.assertEqual(res["warnings"], [])

    def test_review_pending_bucket_and_manifest_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rp_ep = root / "review-pending" / "20261206-review-sample"
            rp_ep.mkdir(parents=True)
            (rp_ep / "delivery-manifest.json").write_text(
                json.dumps({
                    "topic": "液压缓冲铰链",
                    "title": "橱柜门为什么快关上时会自动慢下来？",
                    "mechanisms": "硅油阻尼、单向节流孔",
                    "collection": "透视日常造物",
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            rc_init, res_init = _run_cli(["init-index", "--archive-root", str(root)])
            self.assertEqual(rc_init, 0)
            self.assertEqual(res_init["counts"]["review_pending"], 1)

            text = (root / topic_index.TOPIC_INDEX_FILENAME).read_text(encoding="utf-8")
            self.assertIn("## 三、待评审成片（review-pending）", text)
            self.assertIn("液压缓冲铰链", text)
            self.assertIn("硅油阻尼", text)

            rc_dup, res_dup = _run_cli(["check-duplicate", "--archive-root", str(root), "--topic", "液压缓冲铰链"])
            self.assertEqual(rc_dup, 1)
            self.assertEqual(res_dup["status"], "duplicate")

    def test_no_private_paths_in_script_or_tests(self):
        private_re = re.compile(r"(?:[A-Za-z]:[/\\]|\\\\[A-Za-z0-9_.-]+\\)")
        for path in (SCRIPT, Path(__file__)):
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(private_re.search(text), f"Private path found in {path}")


if __name__ == "__main__":
    unittest.main()
