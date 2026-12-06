"""Unit tests for scripts/topic_index.py using isolated temporary directories."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import re
import tempfile
import unittest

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
    def test_duplicate_check_rejects_missing_or_non_directory_archive_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            missing = base / "missing"
            regular_file = base / "not-an-archive"
            regular_file.write_text("not a directory", encoding="utf-8")
            empty = base / "empty"
            empty.mkdir()

            for root in (missing, regular_file):
                for flags in (["--topic", "合成核对题"], ["--list"]):
                    with self.subTest(root=root.name, flags=flags):
                        rc, result = _run_cli(["check-duplicate", "--archive-root", str(root), *flags])
                        self.assertEqual((rc, result["status"]), (2, "error"))
                        self.assertIn(str(root), result["message"])
            self.assertFalse(missing.exists())
            self.assertEqual(regular_file.read_text(encoding="utf-8"), "not a directory")

            rc, result = _run_cli([
                "check-duplicate", "--archive-root", str(empty), "--topic", "合成核对题",
            ])
            self.assertEqual((rc, result["status"]), (0, "clear"))
            self.assertEqual(list(empty.iterdir()), [])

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
