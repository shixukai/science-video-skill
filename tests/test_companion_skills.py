"""Regression tests for the 3-skill split (Topic Selection / Production / Publishing)."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/sync_companion_skills.py"
spec = importlib.util.spec_from_file_location("sync_companion_skills", SCRIPT)
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class CompanionSkillsContractTests(unittest.TestCase):
    def test_no_nested_skill_md_prevents_recursive_duplicate_discovery(self):
        found = [
            p.relative_to(ROOT).as_posix()
            for p in ROOT.rglob("SKILL.md")
            if ".git" not in p.parts
        ]
        self.assertEqual(found, ["SKILL.md"])

    def test_companion_skills_are_self_contained_and_route_clean(self):
        for name in sync.SKILL_NAMES:
            with self.subTest(skill=name):
                files = sync.validate_companion_source(ROOT / "skills", name)
                self.assertTrue(any(rel.as_posix() == sync.SOURCE_ENTRY_NAME for rel, _ in files))
                for rel, path in files:
                    if path.suffix.lower() != ".md":
                        continue
                    text = path.read_text(encoding="utf-8")
                    self.assertNotIn("MoneyPrinterTurbo", text)
                    self.assertNotRegex(text, r"(?i)\bvork\b")
                    self.assertNotIn("google-flow-production.md", text)

    def test_topic_positioning_config_matches_series_profile(self):
        series = json.loads((ROOT / "config/series-profile.json").read_text(encoding="utf-8"))
        topic_cfg = json.loads(
            (ROOT / "skills/science-video-topic-selection/config/topic-positioning.json").read_text(encoding="utf-8")
        )
        for key in ("id", "preserves_user_commissioned_topics", "core_proposition",
                    "exclude_from_editorial_picks", "content_mix_guidance", "question_framing", "scope_discipline"):
            self.assertEqual(topic_cfg[key], series["editorial_positioning"][key], key)

    def test_publishing_profile_matches_series_operations(self):
        series = json.loads((ROOT / "config/series-profile.json").read_text(encoding="utf-8"))
        pub_cfg = json.loads(
            (ROOT / "skills/science-video-publishing/config/publishing-profile.json").read_text(encoding="utf-8")
        )
        ops = series["operations"]
        self.assertEqual(pub_cfg["timezone"], ops["timezone"])
        self.assertEqual(pub_cfg["youtube_made_for_kids"], ops["youtube_made_for_kids"])
        self.assertEqual(pub_cfg["required_publication_tag"], ops["required_publication_tag"])
        self.assertEqual(pub_cfg["optional_ai_creation"], ops["optional_ai_creation"])
        self.assertEqual(pub_cfg["publication_spacing"]["recommended_min_gap_hours"],
                         ops["publication_spacing"]["recommended_min_gap_hours"])
        self.assertEqual(pub_cfg["video_download"]["allow_download"], ops["video_download"]["allow_download"])
        self.assertEqual(
            [c["title"] for c in pub_cfg["douyin_collections"]["collections"]],
            [c["title"] for c in ops["douyin_collections"]["collections"]],
        )
        self.assertEqual(pub_cfg["copy_limits"]["title_max_codepoints"],
                         series["delivery"]["title_max_codepoints"])
        self.assertEqual(pub_cfg["copy_limits"]["description_and_tags_max_codepoints"],
                         series["delivery"]["description_and_tags_max_codepoints"])
        policy = json.loads((ROOT / "config/production-policy.json").read_text(encoding="utf-8"))
        self.assertEqual(policy["feed_package"]["destinations"], ["douyin_composer_group"])
        self.assertIn("xiaohongshu", policy["feed_package"]["master_destinations"])
        pub_md = (ROOT / "skills/science-video-publishing/SKILL.src.md").read_text(encoding="utf-8")
        xhs = pub_cfg["xiaohongshu"]
        self.assertTrue(xhs["enabled"])
        self.assertEqual(xhs["mode"], "agent_submission")
        self.assertEqual(xhs["video_aspect_ratio"], "16:9")
        self.assertEqual(xhs["cover_aspect_ratio"], "4:3")
        self.assertIn("pinned comment (`置顶评论`)", pub_md)
        topic_md = (ROOT / "skills/science-video-topic-selection/SKILL.src.md").read_text(encoding="utf-8")
        self.assertIn("everyday_pain_point", topic_md)
        self.assertIn("overlooked_detail", topic_md)
        self.assertIn("narrative_frame", topic_md)
        self.assertIn("Audience pull check", topic_md)
        self.assertIn("Title–cover division of labor", topic_md)
        self.assertIn("Search findability & creative tags", pub_md)
        retro = (ROOT / "skills/science-video-publishing/references/platform-retrospective.md").read_text(encoding="utf-8")
        self.assertIn("Compare creative patterns across episodes", retro)
        viral = (ROOT / "references/viral-appeal-and-packaging.md").read_text(encoding="utf-8")
        self.assertIn("## Engineer the emotional payoff, aha frame and share triggers", viral)
        self.assertIn("Loop-friendly last frame", viral)
        self.assertIn("<= 3.5 s", viral)
        # Story-mechanics coverage (format shell, trust cue, setups, share motive, viewer-path diagnosis)
        for token in ("hook.format", "hook.trust_cue", "Viewer stake (why-ladder)", "Share motive & sharer line",
                      "Never fabricate authority"):
            self.assertIn(token, topic_md)
        for token in ("### Familiar format shell, unpredictable variable", "### Honest trust cue",
                      "### Pay off every setup; every shot adds information", "Share motive (social currency)"):
            self.assertIn(token, viral)
        self.assertIn("eyes-closed picture test", (ROOT / "references/voice-reference.md").read_text(encoding="utf-8"))
        self.assertIn("five-stage viewer path", retro)
        self.assertIn("sharer line", pub_md)
        card = (ROOT / "skills/science-video-topic-selection/assets/topic-decision-template.md").read_text(encoding="utf-8")
        for token in ("Format shell (`hook.format`)", "Trust cue (`hook.trust_cue`)", "Share motive", "why-ladder",
                      "Default Layered 2.5D"):
            self.assertIn(token, card)
        # Standardized 3-tier delivery, 4 dual-format manifests & mandatory native interactive Q&A
        self.assertIn("deliver_episode.py topic-manifest", topic_md)
        self.assertIn("review-pending/", topic_md)
        self.assertIn('deliver_episode.py" inspect', pub_md)
        self.assertIn("deliver_episode.py archive", pub_md)
        self.assertIn("archive-manifest.json", pub_md)
        self.assertIn("native interactive Q&A", pub_md)
        delivery_doc = (ROOT / "references/delivery-and-manifests.md").read_text(encoding="utf-8")
        for token in ("review-pending", "release-candidate", "archive", "ask_question", "topic-decision.json",
                      "delivery-manifest.json", "publish-manifest.json", "archive-manifest.json"):
            self.assertIn(token, delivery_doc)

    def test_topic_selection_enforces_layered_2_5d_body_default(self):
        topic_md = (ROOT / "skills/science-video-topic-selection/SKILL.src.md").read_text(encoding="utf-8")
        self.assertIn("layered 2.5d environment", topic_md.lower())
        self.assertIn("allow_environment_downgrade", topic_md)
        self.assertNotIn("high-contrast dark industrial studio cutaways", topic_md.lower())
        card = (ROOT / "skills/science-video-topic-selection/assets/topic-decision-template.md").read_text(encoding="utf-8")
        self.assertIn("Body Environment Plan (Default Layered 2.5D)", card)

    def test_sync_install_check_and_backup_in_temp_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "codex"
            (home / "skills/unrelated-skill").mkdir(parents=True)
            (home / "skills/unrelated-skill/SKILL.md").write_text("---\nname: unrelated-skill\n---\n", encoding="utf-8")
            plan = sync.plan_sync(ROOT / "skills", home)
            self.assertTrue(all(r["status"] == "missing" for r in plan))
            sync.install(plan)
            checked = sync.plan_sync(ROOT / "skills", home)
            self.assertTrue(all(r["status"] == "current" for r in checked))
            target_md = home / "skills/science-video-publishing/SKILL.md"
            original = target_md.read_bytes()
            target_md.write_bytes(original + b"\n# local tweak\n")
            diff_plan = sync.plan_sync(ROOT / "skills", home)
            with self.assertRaises(ValueError):
                sync.install(diff_plan, replace_existing=False)
            sync.install(diff_plan, replace_existing=True)
            self.assertEqual(target_md.read_bytes(), original)
            self.assertTrue((home / "skills/.science-video-skill-backups/science-video-publishing").is_dir())
            self.assertTrue((home / "skills/unrelated-skill/SKILL.md").is_file())

    def test_escaping_link_in_companion_skill_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "skills"
            bad = src / "science-video-topic-selection"
            bad.mkdir(parents=True)
            (bad / "SKILL.src.md").write_text(
                "---\nname: science-video-topic-selection\n---\n[escape](../../config/series-profile.json)\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "escapes"):
                sync.validate_companion_source(src, "science-video-topic-selection")


if __name__ == "__main__":
    unittest.main()
