"""Unit tests for scripts/deliver_episode.py and 3-tier video_storage.py support."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
DELIVER_SCRIPT = ROOT / "scripts" / "deliver_episode.py"
STORAGE_SCRIPT = ROOT / "scripts" / "video_storage.py"
TOPIC_SCRIPT = ROOT / "scripts" / "topic_index.py"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


deliver = _load("deliver_episode", DELIVER_SCRIPT)
video_storage = _load("video_storage", STORAGE_SCRIPT)
topic_index = _load("topic_index", TOPIC_SCRIPT)


def _run_cli(argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = deliver.main(argv)
    return rc, json.loads(buf.getvalue())


class DeliverEpisodeTests(unittest.TestCase):
    def _seed_workspace(self, work: Path, slug: str) -> dict[str, Path]:
        work.mkdir(parents=True, exist_ok=True)
        master = work / f"{slug}-zh.mp4"
        feed = work / f"{slug}-zh-feed916.mp4"
        textless = work / f"{slug}-zh-textless.mp4"
        master.write_bytes(b"FAKE-MP4-MASTER-16x9-CONTENT")
        feed.write_bytes(b"FAKE-MP4-FEED-9x16-CONTENT")
        textless.write_bytes(b"FAKE-MP4-TEXTLESS-CONTENT")

        cover34 = work / "cover_3x4.png"
        cover43 = work / "cover_4x3.png"
        cover34.write_bytes(b"PNG34")
        cover43.write_bytes(b"PNG43")

        copy_md = work / "publish_copy.md"
        copy_md.write_text("# 发布文案\n测试内容\n", encoding="utf-8")

        qa_dir = work / "qa"
        qa_dir.mkdir()
        (qa_dir / "opening-review.json").write_text(json.dumps({"status": "passed"}), encoding="utf-8")

        captions_dir = work / "captions"
        captions_dir.mkdir()
        (captions_dir / "subtitles.zh.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\n你好\n", encoding="utf-8")

        ep_json = work / "episode.json"
        ep_json.write_text(json.dumps({
            "title": "电水壶为什么水开就自动断电？",
            "cover_topic": "电水壶双金属片",
            "douyin_collection": {"title": "透视日常造物"},
            "design": {"production_route": "controlled_3d"},
            "topic_alignment": {
                "opening": {
                    "hook": {
                        "pattern": "counter_intuitive",
                        "format": {"id": "inside_reveal"},
                        "trust_cue": "真实水壶内部拆解实景",
                    }
                }
            },
        }, ensure_ascii=False), encoding="utf-8")

        return {
            "master": master,
            "feed": feed,
            "textless": textless,
            "cover34": cover34,
            "cover43": cover43,
            "copy_md": copy_md,
            "qa_dir": qa_dir,
            "captions_dir": captions_dir,
            "ep_json": ep_json,
        }

    def test_full_lifecycle_manifests_confirmation_and_inspect(self):
        slug = "20261206-kettle-bimetallic-strip"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            archive_root = base / "nas"
            work = base / "work"
            files = self._seed_workspace(work, slug)

            # 1. Emit Manifest #1: Topic Decision (.json + .md)
            td_input = work / "topic-input.json"
            td_input.write_text(json.dumps({
                "topic": "电水壶双金属片",
                "title": "电水壶为什么水开就自动断电？",
                "mechanisms": ["双金属片受热弯曲", "蒸汽导管", "弹片跳闸开关"],
                "collection": "透视日常造物",
                "recommended_route": "controlled_3d",
                "one_sentence_answer": "水沸腾后的水蒸气顺着蒸汽管加热双金属片，使弹片瞬间翻折顶开开关。",
                "narrative_frame": "everyday_problem_solving",
                "audience_pull": {
                    "relevance_radius": "几乎每天烧水都会用到",
                    "viewer_stake_ladder": "双金属片 -> 水开自动跳闸 -> 不用守在旁边也不会烧干",
                    "timing_window": "none",
                    "dominant_emotion": "satisfaction",
                    "aha_frame": "蒸汽冲向底座双金属片瞬间翻折弹开触点",
                    "retell_line": "电水壶不是测水温，而是靠水开后的蒸汽把底座双金属片吹弯跳闸的。",
                    "share_motive": "in_the_know",
                    "sharer_line": "难怪不盖盖子电水壶会一直烧！原来它是靠蒸汽跳闸的",
                    "search_words": ["电水壶 自动断电", "双金属片 跳闸"],
                },
                "hook_lab": {
                    "pattern": "counter_intuitive",
                    "format": {
                        "id": "controlled_ab_test",
                        "familiar_shell": "盖盖子 vs 不盖盖子烧同一壶水",
                        "unpredictable_variable": "不盖盖子水滚开了也不会跳闸",
                    },
                    "trust_cue": "透明底座实景切开展示双金属片开关",
                    "host_relation": "part_of_host",
                    "first_frame": "两只同款水壶同时沸腾，一只立刻啪地跳停，开盖那只一直狂滚",
                    "first_line": "同样一壶开水，不盖盖子它居然一直烧不停？",
                    "viewing_promise": "把水壶底座剖开，看里面那片指甲大的铁片怎么被蒸汽顶翻。",
                },
                "engagement_seed": "你以前有没有试过忘了盖电水壶盖结果满屋水蒸气？",
            }, ensure_ascii=False), encoding="utf-8")

            rc_tm, res_tm = _run_cli([
                "topic-manifest",
                "--slug", slug,
                "--out-dir", str(work),
                "--input-json", str(td_input),
            ])
            self.assertEqual(rc_tm, 0)
            self.assertEqual(res_tm["status"], "ok")
            td_json = Path(res_tm["json_file"])
            td_md = Path(res_tm["md_file"])
            self.assertTrue(td_json.is_file())
            self.assertTrue(td_md.is_file())
            self.assertIn("双金属片受热弯曲", td_md.read_text(encoding="utf-8"))

            # 2. Stage WITHOUT --yes -> exit 2 + confirmation_required + native_qa_prompt (zero NAS writes!)
            stage_base_args = [
                "stage",
                "--archive-root", str(archive_root),
                "--slug", slug,
                "--target", "review-pending",
                "--master", str(files["master"]),
                "--feed916", str(files["feed"]),
                "--textless", str(files["textless"]),
                "--cover", str(files["cover34"]),
                "--cover", str(files["cover43"]),
                "--publish-copy", str(files["copy_md"]),
                "--qa-dir", str(files["qa_dir"]),
                "--captions-dir", str(files["captions_dir"]),
                "--episode-json", str(files["ep_json"]),
                "--topic-decision", str(td_json),
            ]
            rc_guard, res_guard = _run_cli(stage_base_args)
            self.assertEqual(rc_guard, 2)
            self.assertEqual(res_guard["status"], "confirmation_required")
            self.assertIn("native_qa_prompt", res_guard)
            self.assertEqual(len(res_guard["native_qa_prompt"]["options"]), 4)
            self.assertFalse((archive_root / "review-pending" / slug).exists())

            # 3. Stage --local-only -> emits standardized local bundle without touching archive_root
            local_out = base / "local_bundle"
            rc_loc, res_loc = _run_cli([
                "stage",
                "--slug", slug,
                "--master", str(files["master"]),
                "--local-only",
                "--local-out-dir", str(local_out),
            ])
            self.assertEqual(rc_loc, 0)
            self.assertEqual(res_loc["status"], "staged_local")
            self.assertTrue((local_out / slug / "delivery-manifest.json").is_file())
            self.assertTrue((local_out / slug / "delivery-manifest.md").is_file())
            self.assertTrue((local_out / slug / "publish_kit" / "publish-manifest.json").is_file())
            self.assertTrue((local_out / slug / "publish_kit" / "publish-manifest.md").is_file())
            self.assertFalse(archive_root.exists())

            # 4. Stage WITH --yes -> populates review-pending/<slug>/ + Manifest #2 & #3 + topic index
            rc_st, res_st = _run_cli(stage_base_args + ["--yes"])
            self.assertEqual(rc_st, 0)
            self.assertEqual(res_st["status"], "staged")
            rp_dir = archive_root / "review-pending" / slug
            self.assertTrue((rp_dir / f"{slug}-zh.mp4").is_file())
            self.assertTrue((rp_dir / f"{slug}-zh-feed916.mp4").is_file())
            self.assertTrue((rp_dir / "delivery-manifest.json").is_file())
            self.assertTrue((rp_dir / "delivery-manifest.md").is_file())
            self.assertTrue((rp_dir / "publish_kit" / "publish-manifest.json").is_file())
            self.assertTrue((rp_dir / "publish_kit" / "publish-manifest.md").is_file())
            self.assertTrue((rp_dir / "materials" / "script" / "topic-decision.json").is_file())
            self.assertTrue((rp_dir / "materials" / "script" / "topic-decision.md").is_file())
            self.assertTrue((rp_dir / "materials" / "records" / "episode.json").is_file())
            self.assertEqual(res_st["topic_index_sync"]["counts"]["review_pending"], 1)

            # Inspect review-pending -> ok
            rc_in1, res_in1 = _run_cli(["inspect", "--archive-root", str(archive_root), "--slug", slug])
            self.assertEqual(rc_in1, 0)
            self.assertEqual(res_in1["tier"], "review-pending")
            self.assertTrue(res_in1["manifests_present"]["topic_decision"]["json"])
            self.assertTrue(res_in1["manifests_present"]["delivery_manifest"]["json"])
            self.assertTrue(res_in1["manifests_present"]["publish_manifest"]["json"])

            # Detect untracked stray video in top-level folder
            stray = rp_dir / "stray-untracked.mp4"
            stray.write_bytes(b"STRAY")
            rc_bad, res_bad = _run_cli(["inspect", "--archive-root", str(archive_root), "--slug", slug])
            self.assertEqual(rc_bad, 1)
            self.assertTrue(any("untracked top-level video" in e for e in res_bad["errors"]))
            stray.unlink()

            # 5. Approve WITHOUT --yes -> exit 2
            rc_ap_guard, res_ap_guard = _run_cli(["approve", "--archive-root", str(archive_root), "--slug", slug])
            self.assertEqual(rc_ap_guard, 2)
            self.assertEqual(res_ap_guard["status"], "confirmation_required")

            # Approve WITH --yes -> promotes review-pending -> release-candidate & removes source
            rc_ap, res_ap = _run_cli(["approve", "--archive-root", str(archive_root), "--slug", slug, "--yes"])
            self.assertEqual(rc_ap, 0)
            self.assertEqual(res_ap["status"], "approved")
            self.assertFalse(rp_dir.exists())
            rc_dir = archive_root / "release-candidate" / slug
            self.assertTrue(rc_dir.is_dir())
            dm_rc = json.loads((rc_dir / "delivery-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(dm_rc["tier"], "release-candidate")
            self.assertEqual(dm_rc["stage"], "release_candidate")
            self.assertIsNotNone(dm_rc["approved_at_utc"])
            self.assertEqual(res_ap["topic_index_sync"]["counts"]["release_candidate"], 1)
            self.assertEqual(res_ap["topic_index_sync"]["counts"]["review_pending"], 0)

            # 6. Archive WITH --yes -> moves release-candidate -> archive + emits Manifest #4
            rc_ar, res_ar = _run_cli([
                "archive",
                "--archive-root", str(archive_root),
                "--slug", slug,
                "--platforms", "douyin", "toutiao", "xiaohongshu",
                "--work-id", "douyin=7000001",
                "--yes",
            ])
            self.assertEqual(rc_ar, 0)
            self.assertEqual(res_ar["status"], "archived")
            self.assertFalse(rc_dir.exists())
            ar_dir = archive_root / "archive" / slug
            self.assertTrue((ar_dir / "archive-manifest.json").is_file())
            self.assertTrue((ar_dir / "archive-manifest.md").is_file())
            am = json.loads((ar_dir / "archive-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(am["manifest_type"], "archive_manifest")
            self.assertEqual(am["published_platforms"], ["douyin", "toutiao", "xiaohongshu"])
            self.assertEqual(am["work_ids"], {"douyin": "7000001"})
            self.assertTrue(all(f["verified"] for f in am["transferred_files"]))
            dm_ar = json.loads((ar_dir / "delivery-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(dm_ar["tier"], "archive")
            self.assertEqual(dm_ar["stage"], "archived")
            self.assertEqual(res_ar["topic_index_sync"]["counts"]["published"], 1)
            self.assertEqual(res_ar["topic_index_sync"]["counts"]["release_candidate"], 0)

            # Inspect archived folder -> ok with all 4 manifest pairs present
            rc_in2, res_in2 = _run_cli(["inspect", "--archive-root", str(archive_root), "--slug", slug])
            self.assertEqual(rc_in2, 0)
            self.assertEqual(res_in2["tier"], "archive")
            for k in ("topic_decision", "delivery_manifest", "publish_manifest", "archive_manifest"):
                self.assertTrue(res_in2["manifests_present"][k]["json"], k)
                self.assertTrue(res_in2["manifests_present"][k]["md"], k)

            # Tamper master video -> inspect catches SHA-256 mismatch
            (ar_dir / f"{slug}-zh.mp4").write_bytes(b"TAMPERED")
            rc_tamp, res_tamp = _run_cli(["inspect", "--archive-root", str(archive_root), "--slug", slug])
            self.assertEqual(rc_tamp, 1)
            self.assertTrue(any("sha256 mismatch" in e for e in res_tamp["errors"]))

            # Status command works cleanly
            rc_stat, res_stat = _run_cli(["status", "--archive-root", str(archive_root)])
            self.assertEqual(rc_stat, 0)
            self.assertEqual(res_stat["tiers"]["archive"]["episode_count"], 1)
            self.assertEqual(res_stat["tiers"]["release-candidate"]["episode_count"], 0)
            self.assertEqual(res_stat["tiers"]["review-pending"]["episode_count"], 0)

    def test_video_storage_accepts_three_tier_episode_subdirs_and_legacy_flat(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            ep_dir = base / "ep"
            ep_dir.mkdir()
            nas = base / "nas"
            cfg = nas / "video-storage.local.json"
            nas.mkdir()
            cfg.write_text(json.dumps({"archive_root": str(nas)}), encoding="utf-8")

            payload = b"REVIEWED-FINAL-MP4-BYTES"
            digest = hashlib.sha256(payload).hexdigest()
            data = {
                "deliverables": {"video": "final.mp4"},
                "qa": {"reviewed_sha256": {"video": digest}},
            }

            for tier in ("review-pending", "release-candidate", "archive"):
                # Standardized episode subfolder layout: <nas>/<tier>/<slug>/final.mp4
                nested = nas / tier / "20261206-demo" / "final.mp4"
                nested.parent.mkdir(parents=True, exist_ok=True)
                nested.write_bytes(payload)
                bound = video_storage.bind_stored_video(data, ep_dir, nested, config=cfg)
                self.assertEqual(bound.sha256, digest)

                # Legacy flat layout: <nas>/<tier>/final.mp4
                flat = nas / tier / "final.mp4"
                flat.write_bytes(payload)
                bound_flat = video_storage.bind_stored_video(data, ep_dir, flat, config=cfg)
                self.assertEqual(bound_flat.sha256, digest)

            # Deeper nesting is rejected
            too_deep = nas / "archive" / "20261206-demo" / "sub" / "final.mp4"
            too_deep.parent.mkdir(parents=True, exist_ok=True)
            too_deep.write_bytes(payload)
            with self.assertRaisesRegex(ValueError, "configured release-candidate or archive"):
                video_storage.bind_stored_video(data, ep_dir, too_deep, config=cfg)

    def test_all_four_manifest_templates_are_valid_and_free_of_private_paths(self):
        private_re = re.compile(r"(?:[A-Za-z]:[/\\]|\\\\[A-Za-z0-9_.-]+\\)")
        manifests_dir = ROOT / "assets" / "manifests"
        expected_pairs = (
            ("topic-decision.template.json", "topic-decision.template.md", "topic_decision"),
            ("delivery-manifest.template.json", "delivery-manifest.template.md", "delivery_manifest"),
            ("publish-manifest.template.json", "publish-manifest.template.md", "publish_manifest"),
            ("archive-manifest.template.json", "archive-manifest.template.md", "archive_manifest"),
        )
        for j_name, m_name, m_type in expected_pairs:
            jp = manifests_dir / j_name
            mp = manifests_dir / m_name
            self.assertTrue(jp.is_file(), jp)
            self.assertTrue(mp.is_file(), mp)
            j_text = jp.read_text(encoding="utf-8")
            m_text = mp.read_text(encoding="utf-8")
            parsed = json.loads(j_text)
            self.assertEqual(parsed["manifest_type"], m_type)
            self.assertEqual(parsed["schema_version"], 1)
            self.assertIsNone(private_re.search(j_text), f"Private path in {jp}")
            self.assertIsNone(private_re.search(m_text), f"Private path in {mp}")

        for code_path in (DELIVER_SCRIPT, STORAGE_SCRIPT, Path(__file__)):
            text = code_path.read_text(encoding="utf-8")
            self.assertIsNone(private_re.search(text), f"Private path in {code_path}")


if __name__ == "__main__":
    unittest.main()
