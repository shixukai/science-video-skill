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
from unittest import mock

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


fixtures = _load("topic_selection_fixture", ROOT / "scripts/tests/topic_selection_fixture.py")


class DeliverEpisodeTests(unittest.TestCase):
    def test_ambiguous_title_stops_pitch_selection_and_late_override(self):
        bad = "自行车换大盘，链条怎么有时要等一下才爬上去？"
        missing = "拨了变速杆，链条为什么有时不能马上挂上大齿盘？"
        good = "骑自行车换挡，链条为什么有时不能马上挂上大齿盘？"
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "topic.json"
            for title, expected in ((bad, 2), (missing, 2), (good, 0)):
                row = {"topic": "自行车变速", "title": title,
                       "editorial_screen": fixtures.synthetic_editorial_screen(title),
                       "mechanisms": ["Synthetic shift"],
                       "duplicate_check": fixtures.synthetic_series_check("自行车变速", title, ["Synthetic shift"])}
                for command, data in ((["topic-outline"], {"items": [row]}),
                                      (["topic-manifest", "--slug", "test-gear", "--out-dir", tmp], row)):
                    src.write_text(json.dumps(data), encoding="utf-8")
                    code, result = _run_cli(command + ["--input-json", str(src)])
                    self.assertEqual(code, expected, result)
                    if expected:
                        self.assertIn("title wording", str(result))
                        self.assertNotIn(title, str(result))
                        self.assertFalse((Path(tmp) / "topic-decision.json").exists())
            decision = Path(tmp) / "topic-decision.json"
            self.assertEqual(json.loads(decision.read_text(encoding="utf-8"))["title_subject"], "自行车")
            master = Path(tmp) / "test.mp4"
            master.write_bytes(b"synthetic")
            for title in (bad, missing):
                code, result = _run_cli(["stage", "--slug", "test-gear", "--local-only",
                                         "--local-out-dir", tmp, "--master", str(master),
                                         "--topic-decision", str(decision), "--topic", "链条", "--title", title])
                self.assertEqual(code, 2)
                self.assertIn("title wording", str(result))
                self.assertFalse((Path(tmp) / "test-gear").exists())

    def test_title_subject_survives_compound_topic_and_public_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "input.json"
            cmd = ["topic-manifest", "--slug", "test-cabin", "--out-dir", tmp, "--input-json", str(src)]
            for text, expected in (("进站后，车厢为什么会慢下来？", 2),
                                   ("进站后，缆车为什么会慢下来？", 0)):
                row = {"topic": "脱挂式客运索道进站减速", "title_subject": "缆车", "title": text,
                       "editorial_screen": fixtures.synthetic_editorial_screen(text),
                       "mechanisms": ["Synthetic guide"],
                       "duplicate_check": fixtures.synthetic_series_check("脱挂式客运索道进站减速", text, ["Synthetic guide"])}
                src.write_text(json.dumps(row), encoding="utf-8")
                code, result = _run_cli(cmd)
                self.assertEqual(code, expected, result)
                if expected:
                    self.assertIn("title_subject", str(result))
            decision = Path(tmp) / "topic-decision.json"
            self.assertEqual(json.loads(decision.read_text(encoding="utf-8"))["title_subject"], "缆车")
            self.assertIn("标题中要写明的对象**　缆车", (Path(tmp) / "topic-decision.md").read_text(encoding="utf-8"))
            master = Path(tmp) / "test.mp4"
            master.write_bytes(b"synthetic")
            stage = ["stage", "--slug", "test-cabin", "--local-only", "--local-out-dir", tmp,
                     "--master", str(master), "--topic-decision", str(decision)]
            self.assertEqual(_run_cli(stage + ["--title", "进站后，车厢为什么会慢下来？"])[0], 2)
            self.assertEqual(_run_cli(stage)[0], 0)
            published = Path(tmp) / "test-cabin" / "publish_kit" / "publish-manifest.json"
            copy = json.loads(published.read_text(encoding="utf-8"))["public_copy"]
            self.assertEqual(copy["title_subject"], "缆车")
            self.assertEqual(copy["title"], text)

    def test_open_topic_manifest_rejects_unsupported_or_recycled_pitch(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "input.json"
            cmd = ["topic-manifest", "--slug", "synthetic-guard-test", "--out-dir", tmp,
                   "--input-json", str(src)]
            case = fixtures.synthetic_editorial_screen()
            case["comparisons"][1]["same_payoff"] = True
            simple = fixtures.synthetic_editorial_screen()
            simple["single_reveal_sufficient"] = True
            for item, reason in [
                ({"topic":"普通物件"}, "editorial_screen required"),
                ({"topic":"普通物件","editorial_screen":simple, "duplicate_check":{"index_exists":True,"index_count":9,"status":"clear"}}, "single-reveal"),
                ({"topic":"普通物件","editorial_screen":fixtures.synthetic_editorial_screen()}, "series index unchecked"),
                ({"topic":"普通物件","editorial_screen":case}, "recycled"),
                ({"topic":"轴承","title":"最后一颗钢珠怎么进去"}, "excluded"),
                ({"topic":"太空","title":"换个说法"}, "excluded"),
                ({"topic":"进纸机构","title":"换个说法"}, "excluded"),
            ]:
                src.write_text(json.dumps(item), encoding="utf-8")
                code, result = _run_cli(cmd)
                self.assertEqual(code, 2)
                self.assertIn(reason, result["message"])
                self.assertFalse((Path(tmp) / "topic-decision.json").exists())
            self.assertEqual(_run_cli(cmd+["--decision","reject"])[0], 0)
            recorded = json.loads((Path(tmp)/"topic-decision.json").read_text(encoding="utf-8"))
            self.assertEqual(recorded["duplicate_check"]["status"], "unchecked")


    def test_batch_and_manifest_reject_shallow_even_with_a_complete_old_screen(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "pitch.json"
            batch = ["topic-outline","--input-json",str(src)]
            single = ["topic-manifest","--slug","test-guard","--input-json",str(src),"--out-dir",tmp]
            def row(question):
                return {"topic":"一般物件","title":question,
                        "editorial_screen":fixtures.synthetic_editorial_screen(question),
                        "mechanisms":["Synthetic coupling"],
                        "duplicate_check":fixtures.synthetic_series_check("一般物件",question,["Synthetic coupling"])}
            good = row("Synthetic reviewed question")
            src.write_text(json.dumps({"items":[good]}), encoding="utf-8")
            self.assertEqual(_run_cli(batch)[0], 0)
            old = row("Synthetic legacy question")
            del old["editorial_screen"]["depth_review"]
            thin = row("Another synthetic question")
            thin["editorial_screen"]["depth_review"]["dependencies"].pop()
            niche = row("Synthetic narrow question")
            niche["editorial_screen"]["daily_reach"]["audience"] = "repair_technicians"
            rare = row("Synthetic occasional question")
            rare["editorial_screen"]["daily_reach"]["frequency"] = "occasional"
            staged = row("Synthetic lab-only question")
            del staged["editorial_screen"]["depth_review"]["everyday_change"]
            disguised = row("Synthetic repackaged mechanism")
            disguised["editorial_screen"]["depth_review"]["dependencies"][0]["mechanism"] = "单向啮合"
            toy = row("装两袋坚果，为什么先凑够整整 100 克，反倒装不成了？")
            for item, reason in ((old,"depth_review required"), (thin,"indispensable"),
                                 (niche,"daily_reach"), (rare,"daily_reach"), (staged,"everyday_change"),
                                 (disguised,"declined_ratchet_freewheel_family"),
                                 (toy,"simple_two_bag_pairing")):
                src.write_text(json.dumps({"items":[good,item]}), encoding="utf-8")
                code, result = _run_cli(batch)
                self.assertEqual(code, 2)
                self.assertEqual([x["row"] for x in result["failed"]], [2])
                self.assertIn(reason, str(result["failed"]))
                self.assertNotIn(item["title"], str(result))
                src.write_text(json.dumps(item),encoding="utf-8")
                code, result = _run_cli(single)
                self.assertEqual(code, 2)
                self.assertIn(reason, result["message"])
                self.assertFalse((Path(tmp)/"topic-decision.json").exists())
            for rows in ([],[None],[good,good],[good,row("Renamed synthetic question")],
                         [dict(good,decision="pending")],[dict(good,decision="user_commissioned")]):
                src.write_text(json.dumps({"items":rows}), encoding="utf-8")
                self.assertEqual(_run_cli(batch)[0], 2)

    def test_wording_repair_requires_reviews_and_series_lookup_on_new_question(self):
        # Synthetic votes test exact binding only, not what any reviewer actually saw.
        old = "自行车换大盘，链条为什么有时不能马上挂上去？"
        revised = "骑自行车换挡，链条为什么有时不能马上挂上大齿盘？"
        topic = "自行车变速"
        mechanisms = ["Synthetic shift"]
        screen = fixtures.synthetic_editorial_screen(revised)
        fresh_votes = screen["independent_review"]
        for role in ("audience", "technical"):
            fresh_votes[role]["agent_id"] = f"synthetic-fresh-{role}"
            fresh_votes[role]["reply_ref"] = f"evidence:synthetic-fresh-{role}"
        stale_votes = fixtures.synthetic_editorial_screen(old)["independent_review"]
        stale_votes["audience"]["verdict"] = "reject"
        screen["independent_review"] = stale_votes
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "private-outline.json"
            topic_index.upsert_topic_index(Path(tmp), topic="Unrelated synthetic work")

            def lookup(question):
                with contextlib.redirect_stdout(io.StringIO()) as buf:
                    rc = topic_index.main(["check-duplicate", "--archive-root", tmp, "--topic", topic,
                                           "--title", question, "--mechanisms", ",".join(mechanisms)])
                self.assertEqual(rc, 0, buf.getvalue())
                return json.loads(buf.getvalue())

            row = {"topic": topic, "title": revised, "mechanisms": mechanisms,
                   "editorial_screen": screen, "duplicate_check": lookup(old)}

            def check():
                path.write_text(json.dumps({"items": [row]}), encoding="utf-8")
                return _run_cli(["topic-outline", "--input-json", str(path)])

            rc, result = check()
            self.assertEqual(rc, 2)
            self.assertIn("series lookup candidate title", str(result))
            self.assertIn("independent audience approval", str(result))
            self.assertIn("independent technical approval", str(result))
            row["duplicate_check"] = lookup(revised)
            screen["independent_review"]["audience"] = fresh_votes["audience"]
            rc, result = check()
            self.assertEqual(rc, 2)
            self.assertIn("independent technical approval", str(result))
            screen["independent_review"] = fresh_votes
            self.assertEqual(check()[0], 0)

    def test_outline_checks_only_the_submitted_survivor_without_waiving_any_veto(self):
        def row(topic, title):
            mechanisms = ["Synthetic " + topic]
            return {"topic": topic, "title": title, "mechanisms": mechanisms,
                    "editorial_screen": fixtures.synthetic_editorial_screen(title),
                    "duplicate_check": fixtures.synthetic_series_check(topic, title, mechanisms)}

        recycled = row("Synthetic A", "Synthetic overlap question")
        recycled["editorial_screen"]["comparisons"][0]["same_payoff"] = True
        answered = row("Synthetic B", "Synthetic resolved question")
        answered["editorial_screen"]["independent_review"]["technical"]["settles_question"] = True
        pending = row("Synthetic C", "Synthetic unread question")
        pending["editorial_screen"]["comparisons"].pop()
        ready = row("Synthetic D", "Synthetic fully checked question")

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "private-outline.json"

            def check(*rows):
                path.write_text(json.dumps({"items": rows}), encoding="utf-8")
                return _run_cli(["topic-outline", "--input-json", str(path)])

            rc, result = check(recycled, answered, pending, ready)
            self.assertEqual(rc, 2)
            self.assertEqual([failure["row"] for failure in result["failed"]], [1, 2, 3])
            self.assertIn("recycled", str(result["failed"][0]))
            self.assertIn("strongest one-sentence answer settles", str(result["failed"][1]))
            self.assertIn("at least two distinct closest or adjacent works", str(result["failed"][2]))
            for item in (recycled, answered, pending, ready):
                self.assertNotIn(item["title"], str(result))
            self.assertEqual(check(ready), (0, {"status": "checked", "checked": 1, "failed": []}))


    def test_engineering_outline_and_decision_require_visible_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "input.json"
            screen = fixtures.synthetic_editorial_screen()
            screen.pop("daily_reach")
            reach = screen["engineering_reach"] = fixtures.synthetic_engineering_reach()
            row = {"topic": "Synthetic transport device", "title": screen["depth_review"]["question"],
                   "mechanisms": ["Synthetic guide"],
                   "duplicate_check": fixtures.synthetic_series_check(
                       "Synthetic transport device", screen["depth_review"]["question"], ["Synthetic guide"]),
                   "hook_lab": {"first_visible_change": "10 s, guide separates from carrier"},
                   "editorial_screen": screen}
            for key in ("decisive_frame", "source", None):
                with self.subTest(missing=key):
                    screen["engineering_reach"] = {k: v for k, v in reach.items() if k != key}
                    src.write_text(json.dumps({"items": [row]}), encoding="utf-8")
                    self.assertEqual(_run_cli(["topic-outline", "--input-json", str(src)])[0], 2 if key else 0)
                    src.write_text(json.dumps(row), encoding="utf-8")
                    code, msg = _run_cli(["topic-manifest", "--input-json", str(src),
                                          "--out-dir", tmp, "--slug", "synthetic-transport"])
                    self.assertEqual(code, 2 if key else 0, msg)
                    if key:
                        self.assertFalse((Path(tmp) / "topic-decision.json").exists())
            manifest = json.loads(Path(msg["json_file"]).read_text(encoding="utf-8"))
            self.assertEqual(manifest["editorial_lane"], "heavy_and_precision_engineering")
            self.assertEqual(manifest["editorial_screen"]["engineering_reach"], reach)
            notes = Path(msg["md_file"]).read_text(encoding="utf-8")
            for expected in (reach["tracked_subject"], reach["decisive_frame"], screen["unresolved_result"],
                             row["hook_lab"]["first_visible_change"]):
                self.assertIn(expected, notes)

    def test_series_lookup_round_trip_binds_outline_manifest_and_cli_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            topic_index.upsert_topic_index(root, topic="Unrelated indexed entry", slug="unrelated")
            buf = io.StringIO()
            question = "Synthetic reviewed question"
            with contextlib.redirect_stdout(buf):
                code = topic_index.main(["check-duplicate", "--archive-root", tmp, "--topic", "Test subject",
                                         "--title", question, "--mechanisms", "First,Second"])
            self.assertEqual(code, 0)
            row = {"topic": "Test subject", "title": question, "mechanisms": ["First", "Second"],
                   "editorial_screen": fixtures.synthetic_editorial_screen(question),
                   "duplicate_check": json.loads(buf.getvalue())}
            src = root / "input.json"
            for cmd in (["topic-outline"], ["topic-manifest", "--out-dir", tmp, "--slug", "test-subject"]):
                def run(item, override=()):
                    src.write_text(json.dumps({"items": [item]} if cmd[0] == "topic-outline" else item),
                                   encoding="utf-8")
                    return _run_cli(cmd + ["--input-json", str(src), *override])
                for patch in ({"topic": "Other object"}, {"mechanisms": ["Other mechanism"]},
                              {"title": "Other question",
                               "editorial_screen": fixtures.synthetic_editorial_screen("Other question")}):
                    code, result = run(dict(row, **patch))
                    self.assertEqual(code, 2)
                    self.assertIn("series lookup candidate", str(result))
                if cmd[0] == "topic-manifest":
                    self.assertEqual(run(row, ["--mechanisms", "Other"])[0], 2)
                    self.assertFalse((root / "topic-decision.json").exists())
                self.assertEqual(run(row)[0], 0)
            decision = json.loads((root / "topic-decision.json").read_text(encoding="utf-8"))
            self.assertEqual(decision["duplicate_check"], row["duplicate_check"])

    def test_commission_label_alone_is_no_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)/"pitch.json"
            cmd = ["topic-manifest","--input-json",str(src),"--out-dir",tmp,
                   "--slug","test-guard","--decision","user_commissioned"]
            src.write_text("{}",encoding="utf-8")
            self.assertEqual(_run_cli(cmd)[0], 2)
            content = b'Synthetic commission for the specific example'
            proof = Path(tmp)/"brief.txt"
            proof.write_bytes(content)
            src.write_text(json.dumps({"topic":"specific example",
                "user_request_reference":"synthetic request", "scope_reason":"explicit example",
                "user_request_evidence":{"file":"brief.txt","sha256":hashlib.sha256(content).hexdigest()}}),
                encoding="utf-8")
            self.assertEqual(_run_cli(cmd)[0],0)
            proof.write_bytes(b'changed')
            self.assertEqual(_run_cli(cmd)[0],2)

    def _receipt(self, episode, **updates):
        # Synthetic check_episode.py --report shape, not human or audiovisual approval.
        from check_episode import validation_resources
        packet = json.loads(episode.read_bytes())
        narration = packet.get("narration", {})
        if narration.get("status") == "ready" and narration.get("generation_record"):
            audio = next(a for a in packet["assets"] if a["id"] == narration["asset_id"])
            updates.setdefault("voice_sources", [
                {"role": "output", "parent": "", "file": audio["file"], "sha256": audio["sha256"]},
                {"role": "script", "parent": "", "file": narration["script_file"], "sha256": narration["script_sha256"]},
                {"role": "generation_record", "parent": "", **narration["generation_record"]}])
        return dict({
            "schema_version": 1, "kind": "local_check_receipt", "stage": "G5",
            "result": "local_checks_pass", "exit_code": 0, "errors": [],
            "episode": {"file": str(episode), "sha256": deliver.sha256_file(episode)},
            "validation_resources": validation_resources(),
            "completed_at": "2026-12-10T02:00:00+00:00",
        }, **updates)

    def _write_receipt(self, files, episode=None):
        report = files["qa_dir"] / "check-g5-v2.json"
        report.write_text(json.dumps(self._receipt(episode or files["ep_json"])), encoding="utf-8")
        return report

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
            "episode_id": slug, "deliverables": {"video": master.name},
            "qa": {"reviewed_sha256": {"video": deliver.sha256_file(master),
                                        "cover_3_4": deliver.sha256_file(cover34),
                                        "cover_4_3": deliver.sha256_file(cover43)}},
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

    def _cover_receipt(self, files, ratio="4_3", *, palette="dark_ocean_gold", name=None, digest=None):
        path = files["qa_dir"] / (name or f"receipt-{ratio}.json")
        path.write_text(json.dumps({
            "tool": "scripts/compose_cover.py", "ratio_key": "cover_" + ratio,
            "typography": {"palette": palette},
            "files": {"export": {"sha256": digest or deliver.sha256_file(files["cover" + ratio.replace("_", "")])}},
        }), encoding="utf-8")
        return path

    def _delivery_case(self, root):
        files = self._seed_workspace(root / "source", "case")
        self._write_receipt(files)
        base = ["--archive-root", str(root / "out"), "--slug", "case"]
        stage = ["stage", *base, "--master", str(files["master"]), "--episode-json", str(files["ep_json"]),
                 "--qa-dir", str(files["qa_dir"]), "--yes"]
        return files, base, stage

    def test_supplied_cover_must_match_the_reviewed_primary_master_and_ratio(self):
        for mode in ("replaced", "wrong-ratio", "secondary-only", "missing-hash", "video-only", "other-ratio"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                files, base, stage = self._delivery_case(root)
                self._cover_receipt(files)
                cover = files["cover43"]
                packet = json.loads(files["ep_json"].read_bytes())
                if mode in ("missing-hash", "video-only", "other-ratio"):
                    if mode == "missing-hash":
                        del packet["qa"]["reviewed_sha256"]["cover_4_3"]
                    elif mode == "video-only":
                        packet["delivery_scope"] = "video_only"
                    else:
                        packet["requested_cover_keys"] = ["cover_3_4"]
                    files["ep_json"].write_text(json.dumps(packet))
                    self._write_receipt(files)
                elif mode == "wrong-ratio":
                    cover.write_bytes(files["cover34"].read_bytes())
                    self._cover_receipt(files)
                else:
                    cover.write_bytes(b"new cover")
                    if mode == "secondary-only":
                        second = root / "second.mp4"
                        second.write_bytes(b"second master")
                        packet["deliverables"]["video"] = second.name
                        packet["qa"]["reviewed_sha256"].update(
                            video=deliver.sha256_file(second), cover_4_3=deliver.sha256_file(cover))
                        ep2 = root / "second.json"
                        ep2.write_text(json.dumps(packet))
                        (files["qa_dir"] / "second.json").write_text(json.dumps(self._receipt(ep2)))
                        self._cover_receipt(files)
                        stage += ["--master", str(second), "--episode-json", str(ep2)]
                stage += ["--cover", str(cover)]
                direct = stage + ["--target", "release-candidate", "--force"]
                for args in (direct + ["--dry-run"], direct):
                    rc, result = _run_cli(args)
                    self.assertEqual(rc, 2, result)
                    self.assertIn("cover_4_3", result["message"])
                self.assertEqual(_run_cli(stage + ["--gate-status", "blocked"])[0], 0)
                self.assertEqual(_run_cli(["approve", *base, "--yes", "--force"])[0], 2)
                self.assertFalse((root / "out/release-candidate/case").exists())

    def test_cover_receipt_order_never_grants_a_palette_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files, base, stage = self._delivery_case(root)
            self._cover_receipt(files, palette="daylight_navy", name="light.json")
            old = self._cover_receipt(files, name="a-old.json", digest="f" * 64)
            direct = stage + ["--target", "release-candidate", "--cover", str(files["cover43"])]
            for path in ("a-old.json", "z-old.json"):
                if old.name != path:
                    old = old.rename(old.with_name(path))
                rc, result = _run_cli(direct)
                self.assertEqual(rc, 2, result)
                self.assertIn("daylight_navy", result["message"])
            self.assertEqual(_run_cli(direct + ["--force"])[0], 0)
            self.assertEqual(_run_cli(["inspect", *base])[0], 0)
            self._cover_receipt(files, name="z-old.json")
            rc, result = _run_cli(direct + ["--replace", "--force"])
            self.assertEqual(rc, 2, result)
            self.assertIn("conflicting", result["message"].lower())
            self.assertEqual(_run_cli(["inspect", *base])[0], 0)

    def test_cover_receipt_requires_matching_export_even_for_dark_palette(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files, base, stage = self._delivery_case(root)
            direct = stage + ["--target", "release-candidate"]
            self._cover_receipt(files, digest="0" * 64)
            self.assertEqual(_run_cli(direct + ["--cover", str(files["cover43"]), "--force"])[0], 2)
            # Without a supplied cover, stale receipts are not a staged asset.
            self.assertEqual(_run_cli(direct)[0], 0)
            pub = root / "out/release-candidate/case/publish_kit/publish-manifest.json"
            self.assertEqual(json.loads(pub.read_bytes())["platforms"]["xiaohongshu"]["status"], "needs_4_3_cover")
            self.assertEqual(_run_cli(["inspect", *base])[0], 0)

    def test_inspect_rechecks_current_cover_not_just_manifest_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files, base, stage = self._delivery_case(root)
            self._cover_receipt(files)
            self.assertEqual(_run_cli(stage + ["--target", "release-candidate", "--cover", str(files["cover43"])])[0], 0)
            dest = root / "out/release-candidate/case"
            dm = dest / "delivery-manifest.json"
            manifest = json.loads(dm.read_bytes())
            kit = manifest["publish_kit"]
            row = kit["covers"][0]
            cover = dest / row["rel_path"]
            cover.write_bytes(b"other")
            row.update(bytes=cover.stat().st_size, sha256=deliver.sha256_file(cover))
            pub = json.loads((dest / "publish_kit/publish-manifest.json").read_bytes())
            pub["covers"] = kit["covers"]
            kit["files"] = deliver._write_publish_pair(dest, pub)
            dm.write_text(json.dumps(manifest))
            rc, result = _run_cli(["inspect", *base])
            self.assertEqual(rc, 1, result)
            self.assertIn("cover_4_3", str(result["errors"]))

    def test_stale_voice_record_cannot_change_engine_or_grant_override(self):
        for mode in ("engine", "override", "missing-hash"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                files, base, stage = self._delivery_case(root)
                path = files["qa_dir"] / "tts.json"
                path.write_text(json.dumps({"provider": "Edge", "backend": "other"}))
                ref = {"file": "qa/tts.json", "sha256": deliver.sha256_file(path)}
                if mode == "missing-hash":
                    del ref["sha256"]
                packet = json.loads(files["ep_json"].read_bytes())
                packet["narration"] = {"voice_type": "synthetic", "generation_record": ref}
                files["ep_json"].write_text(json.dumps(packet))
                self._write_receipt(files)
                record = {"provider": "IndexTTS", "backend": "local_indextts2"}
                if mode == "override":
                    record = {"voice_override": {"authorized_non_clone_mandarin": True,
                                                 "confirmation_reference": "synthetic approval"}}
                path.write_text(json.dumps(record))
                direct = stage + ["--target", "release-candidate"]
                for args in (direct, direct + ["--force", "--dry-run"]):
                    rc, result = _run_cli(args)
                    self.assertEqual(rc, 2, result)
                    self.assertIn("tts.json", result["message"])
                self.assertEqual(_run_cli(stage)[0], 0)
                self.assertEqual(_run_cli(["approve", *base, "--yes", "--force"])[0], 2)

    def test_packaged_generation_record_must_be_tracked_and_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files, base, stage = self._delivery_case(root)
            records = root / "source/records"
            records.mkdir()
            voice = records / "voice.json"
            voice.write_text(json.dumps({"provider": "IndexTTS", "backend": "local_indextts2"}))
            # A same-basename record in a different input group isn't the referenced record.
            (files["qa_dir"] / voice.name).write_bytes(voice.read_bytes())
            packet = json.loads(files["ep_json"].read_bytes())
            packet["narration"] = {"voice_type": "synthetic", "generation_record": {
                "file": "records/voice.json", "sha256": deliver.sha256_file(voice)}}
            files["ep_json"].write_text(json.dumps(packet))
            self._write_receipt(files)
            direct = stage + ["--target", "release-candidate", "--force"]
            self.assertEqual(_run_cli(direct + ["--dry-run"])[0], 2)
            self.assertEqual(_run_cli(direct + ["--records-dir", str(records)])[0], 0)
            self.assertEqual(_run_cli(["inspect", *base])[0], 0)
            dest = root / "out/release-candidate/case"
            dm = dest / "delivery-manifest.json"
            manifest = json.loads(dm.read_bytes())
            rows = manifest["materials"]["records"]
            voice_row = next(r for r in rows if r["rel_path"].endswith("voice.json"))
            rows.remove(voice_row)
            dm.write_text(json.dumps(manifest))
            rc, result = _run_cli(["inspect", *base])
            self.assertEqual(rc, 1, result)
            self.assertIn("voice.json", str(result["errors"]))
            staged = dest / voice_row["rel_path"]
            staged.write_bytes(staged.read_bytes() + b" ")
            voice_row.update(sha256=deliver.sha256_file(staged), bytes=staged.stat().st_size)
            rows.append(voice_row)
            dm.write_text(json.dumps(manifest))
            self.assertEqual(_run_cli(["inspect", *base])[0], 1)
            self.assertEqual(_run_cli(["archive", *base, "--force", "--yes"])[0], 2)

    def _voice_packet(self, files, ref, *, language="zh-CN", **updates):
        packet = files["ep_json"]
        data = json.loads(packet.read_bytes())
        if language.startswith("en"):
            data["design"]["production_route"] = "google_flow"
        data["narration"] = {
            "voice_type": "synthetic", "language": language, "audio_sha256": "a" * 64,
            "execution": {"mode": "local_project", "location": "fixture/indextts2"},
            "generation_record": ref, **updates,
        }
        packet.write_text(json.dumps(data))
        self._write_receipt(files, packet)

    def test_pending_reuse_and_english_do_not_waive_the_record_hash(self):
        for language in ("zh-CN", "en-US"):
            with self.subTest(language=language), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                files, base, stage = self._delivery_case(root)
                voice = files["qa_dir"] / "voice.json"
                voice.write_text(json.dumps({"provider": "IndexTTS", "backend": "local_indextts2"}))
                ref = {"file": "qa/voice.json", "sha256": deliver.sha256_file(voice)}
                self._voice_packet(files, ref, language=language,
                                   reuse_record={"status": "pending", "reference": "unreviewed take"})
                self.assertEqual(_run_cli(stage + ["--target", "release-candidate", "--dry-run"])[0], 0)
                voice.write_text(json.dumps({"provider": "another service"}))
                direct = stage + ["--target", "release-candidate", "--force"]
                for command in (direct + ["--dry-run"], direct):
                    rc, error = _run_cli(command)
                    self.assertEqual(rc, 2, error)
                    self.assertIn("Stale generation_record", error["message"])
                self.assertEqual(_run_cli(stage)[0], 0)
                self.assertEqual(_run_cli(["approve", *base, "--yes", "--force"])[0], 2)
                # Released-tier inspection must not accept the stale record either.
                (root / "out/release-candidate").mkdir()
                (root / "out/review-pending/case").rename(root / "out/release-candidate/case")
                rc, result = _run_cli(["inspect", *base])
                self.assertEqual(rc, 1, result)
                self.assertIn("Stale generation_record", str(result["errors"]))

    def test_single_record_exceptions_match_g5(self):
        accepted = {"status": "previously_accepted", "reference": "fixture", "audio_sha256": "a" * 64}
        with tempfile.TemporaryDirectory() as tmp:
            files, base, stage = self._delivery_case(Path(tmp))
            direct = stage + ["--target", "release-candidate"]
            for reuse in ({}, dict(accepted, status="pending"), dict(accepted, reference=" "),
                          dict(accepted, reference="pending"), dict(accepted, reference="未验"),
                          dict(accepted, reference=True), dict(accepted, audio_sha256="b" * 64),
                          {"status": "previously_accepted", "reference": "fixture"}):
                with self.subTest(reuse=reuse):
                    self._voice_packet(files, {}, reuse_record=reuse)
                    self.assertEqual(_run_cli(direct + ["--dry-run", "--force"])[0], 2)
            self._voice_packet(files, {"file": "", "sha256": ""},
                               generation_manifest={"file": "voice/segments.json", "sha256": "c" * 64})
            self.assertEqual(_run_cli(direct + ["--dry-run"])[0], 0)
            self._voice_packet(files, {"file": "qa/missing.json", "sha256": "d" * 64}, reuse_record=accepted)
            self.assertEqual(_run_cli(direct + ["--dry-run", "--force"])[0], 2)
            self._voice_packet(files, {}, reuse_record=accepted)
            self.assertEqual(_run_cli(direct)[0], 0)
            self.assertEqual(_run_cli(["inspect", *base])[0], 0)
            packet = json.loads(files["ep_json"].read_bytes())
            packet["design"]["production_route"] = "google_flow"
            files["ep_json"].write_text(json.dumps(packet))
            self._write_receipt(files)
            self.assertEqual(_run_cli(direct + ["--dry-run", "--force"])[0], 2)

    def test_local_sources_are_exclusive_even_with_current_receipts_and_force(self):
        accepted = {"status": "previously_accepted", "reference": "fixture", "audio_sha256": "a" * 64}
        segments = {"file": "voice/segments.json", "sha256": "c" * 64}
        for sources in ("reuse+single", "reuse+segments", "single+segments"):
            with self.subTest(sources=sources), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                files, base, stage = self._delivery_case(root)
                voice = files["qa_dir"] / "voice.json"
                voice.write_text(json.dumps({"provider": "Microsoft Edge", "backend": "edge-tts",
                                             "output": {"sha256": "b" * 64}}))
                record = {"file": "qa/voice.json", "sha256": deliver.sha256_file(voice)}
                self._voice_packet(files, record if "single" in sources else {},
                                   reuse_record=accepted if "reuse" in sources else {},
                                   generation_manifest=segments if "segments" in sources else {})
                direct = stage + ["--target", "release-candidate", "--force"]
                for command in (direct + ["--dry-run"], direct):
                    rc, error = _run_cli(command)
                    self.assertEqual(rc, 2, error)
                    self.assertIn("choose exactly one", error["message"])
                self.assertEqual(_run_cli(stage)[0], 0)  # Quarantine remains possible.
                self.assertEqual(_run_cli(["approve", *base, "--yes", "--force"])[0], 2)
                (root / "out/release-candidate").mkdir()
                (root / "out/review-pending/case").rename(root / "out/release-candidate/case")
                rc, result = _run_cli(["inspect", *base])
                self.assertEqual(rc, 1, result)
                self.assertIn("choose exactly one", str(result["errors"]))

    def test_flow_reuse_never_displaces_its_required_generation_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            files, _, stage = self._delivery_case(Path(tmp))
            voice = files["qa_dir"] / "voice.json"
            voice.write_text(json.dumps({"provider": "Google Flow", "backend": "flow_speech",
                                         "output": {"sha256": "a" * 64}}))
            record = {"file": "qa/voice.json", "sha256": deliver.sha256_file(voice)}
            accepted = {"status": "previously_accepted", "reference": "fixture", "audio_sha256": "a" * 64}
            direct = stage + ["--target", "release-candidate", "--dry-run"]
            self._voice_packet(files, record, language="en-US", reuse_record=accepted)
            self.assertEqual(_run_cli(direct)[0], 0)
            voice.write_text("{}")
            self.assertEqual(_run_cli(direct + ["--force"])[0], 2)
            self._voice_packet(files, {}, language="en-US", reuse_record=accepted,
                               generation_manifest={"file": "voice/segments.json", "sha256": "c" * 64})
            self.assertEqual(_run_cli(direct)[0], 0)

    def test_voice_record_mapping_uses_the_exact_episode_relative_input(self):
        for folder in ("qa/voice", "voice", "records"):
            with self.subTest(folder=folder), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                files, base, stage = self._delivery_case(root)
                voice = root / "source" / folder / "record.json"
                voice.parent.mkdir(parents=True)
                voice.write_text(json.dumps({"provider": "IndexTTS", "backend": "local_indextts2"}))
                self._voice_packet(files, {"file": folder + "/record.json", "sha256": deliver.sha256_file(voice)})
                other = root / "unrelated" / voice.name
                other.parent.mkdir()
                other.write_bytes(voice.read_bytes())
                wrong = stage + ["--records-dir", str(other.parent)]
                self.assertEqual(_run_cli(wrong + ["--target", "release-candidate", "--dry-run"])[0], 2)
                self.assertEqual(_run_cli(wrong)[0], 0)
                self.assertEqual(_run_cli(["approve", *base, "--yes", "--force"])[0], 2)
                args = stage + ["--records-dir", str(voice.parent), "--replace"]
                self.assertEqual(_run_cli(args + ["--target", "release-candidate", "--dry-run"])[0], 0)
                self.assertEqual(_run_cli(args)[0], 0)
                voice.unlink()  # Promotion checks packaged bytes only, never the original source.
                self.assertEqual(_run_cli(["approve", *base, "--yes"])[0], 0)
                self.assertEqual(_run_cli(["inspect", *base])[0], 0)

    def test_same_named_voice_files_are_bound_to_their_own_masters(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files, base, stage = self._delivery_case(root)
            primary = root / "source/voice/record.json"
            secondary = root / "en/voice/record.json"
            for path in (primary, secondary):
                path.parent.mkdir(parents=True)
            primary.write_text(json.dumps({"provider": "IndexTTS", "backend": "local_indextts2"}))
            secondary.write_text(json.dumps({"provider": "Edge", "backend": "edge-tts"}))
            # Only the second master's optional same-name postprocess file travels.
            omitted, included = root / "source/post.json", secondary.parent / "post.json"
            omitted.write_text('{"label":"first"}')
            included.write_text('{"label":"second"}')
            self._voice_packet(files, {"file": "voice/record.json", "sha256": deliver.sha256_file(primary)},
                               postprocess_record={"file": "post.json", "sha256": deliver.sha256_file(omitted)})
            master = root / "en/secondary.mp4"
            master.write_bytes(b"SYNTHETIC-SECONDARY")
            packet = root / "en/secondary.json"
            data = json.loads(files["ep_json"].read_bytes())
            data["design"]["production_route"] = "google_flow"
            data["deliverables"]["video"] = master.name
            data["qa"]["reviewed_sha256"]["video"] = deliver.sha256_file(master)
            data["narration"] = {"language": "en-US", "voice_type": "synthetic", "generation_record": {
                "file": "voice/record.json", "sha256": deliver.sha256_file(secondary)}, "postprocess_record": {
                "file": "voice/post.json", "sha256": deliver.sha256_file(included)}}
            packet.write_text(json.dumps(data))
            (files["qa_dir"] / "en-receipt.json").write_text(json.dumps(self._receipt(packet)))
            args = stage + ["--master", str(master), "--episode-json", str(packet),
                            "--records-dir", str(primary.parent), "--audio-dir", str(secondary.parent),
                            "--target", "release-candidate"]
            rc, result = _run_cli(args)
            self.assertEqual(rc, 0, result)
            self.assertEqual(_run_cli(["inspect", *base])[0], 0)
            secondary.write_bytes(primary.read_bytes())
            self.assertEqual(_run_cli(args + ["--dry-run", "--force"])[0], 2)

    def test_voice_record_paths_are_portable_and_unambiguous(self):
        with tempfile.TemporaryDirectory() as tmp:
            files, _, stage = self._delivery_case(Path(tmp))
            voice = files["qa_dir"] / "record.json"
            voice.write_text(json.dumps({"provider": "IndexTTS", "backend": "local_indextts2"}))
            direct = stage + ["--target", "release-candidate", "--dry-run", "--force"]
            drive = "X:"
            for name in (str(voice), drive + r"\qa\record.json", drive + r"qa\record.json", r"..\qa\record.json",
                         "qa/../qa/record.json", "qa/record.json/"):
                with self.subTest(name=name):
                    self._voice_packet(files, {"file": name, "sha256": deliver.sha256_file(voice)})
                    self.assertEqual(_run_cli(direct)[0], 2)
            self._voice_packet(files, {"file": r"qa\record.json", "sha256": deliver.sha256_file(voice)})
            self.assertEqual(_run_cli(direct)[0], 0)
            self.assertEqual(_run_cli(direct + ["--records-dir", str(voice.parent)])[0], 2)

    def test_stage_rejects_output_collisions_before_dry_run_or_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files, _, stage = self._delivery_case(root)
            for arg, name, same in (("--cover", "cover_4x3.png", True), ("--cover", "COVER_4x3.PNG", False),
                                    ("--publish-copy", "cover_4x3.png", True),
                                    ("--publish-copy", "Publish-manifest.MD", True),
                                    ("--publish-copy", "publish-manifest.json", False),
                                    ("--master", "Delivery-manifest.JSON", False)):
                path = root / name
                path.write_bytes(files["cover43"].read_bytes() if same else b"conflict")
                args = stage + ["--cover", str(files["cover43"]), arg, str(path)]
                with self.subTest(name=name, arg=arg), mock.patch.object(deliver, "copy_file_verified") as copy:
                    dry = _run_cli(args + ["--dry-run"])
                    self.assertEqual(dry[0], 2, dry)
                    self.assertIn("duplicate", dry[1]["message"].lower())
                    self.assertEqual(_run_cli(args), dry)
                    copy.assert_not_called()
                    self.assertFalse((root / "out").exists())

    def test_temp_package_is_verified_before_exposing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files, _, stage = self._delivery_case(root)
            write = deliver.write_md_atomic

            def corrupt_after_manifest(path, text):
                result = write(path, text)
                if path.name == "delivery-manifest.md":
                    (path.parent / files["master"].name).write_bytes(b"changed after gate check")
                return result

            with mock.patch.object(deliver, "write_md_atomic", corrupt_after_manifest):
                rc, result = _run_cli(stage + ["--target", "release-candidate"])
                self.assertEqual(rc, 2, result)
                self.assertIn("sha256", result["message"].lower())
            self.assertFalse((root / "out/release-candidate/case").exists())

    def test_full_lifecycle_manifests_confirmation_and_inspect(self):
        slug = "20261206-kettle-bimetallic-strip"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            archive_root = base / "nas"
            work = base / "work"
            files = self._seed_workspace(work, slug)

            self._write_receipt(files)
            self._cover_receipt(files)
            self._cover_receipt(files, "3_4")
            # 1. Emit Manifest #1: Topic Decision (.json + .md)
            td_input = work / "topic-input.json"
            td_input.write_text(json.dumps({
                "editorial_screen": fixtures.synthetic_editorial_screen("电水壶为什么水开就自动断电？"),
                "duplicate_check": fixtures.synthetic_series_check(
                    "电水壶双金属片", "电水壶为什么水开就自动断电？", ["双金属片受热弯曲", "蒸汽导管", "弹片跳闸开关"]),
                "topic": "电水壶双金属片",
                "title_subject": "电水壶",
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
            dm = json.loads((local_out / slug / "delivery-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(dm["qa_summary"]["gate_status"], "unverified")
            local_manifest = local_out / slug / "publish_kit" / "publish-manifest.json"
            local_note = json.loads(local_manifest.read_text(encoding="utf-8"))["platforms"]["xiaohongshu"]
            self.assertEqual(local_note["status"], "needs_4_3_cover")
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
            publish_kit = rp_dir / "publish_kit"
            manifest = json.loads((publish_kit / "publish-manifest.json").read_text(encoding="utf-8"))
            note = manifest["platforms"]["xiaohongshu"]
            self.assertEqual(note["video_role"], "landscape_16_9")
            self.assertEqual(note["cover_ratio"], "4:3")
            self.assertEqual(note["status"], "ready_for_agent_submission")
            summary = (publish_kit / "publish-manifest.md").read_text(encoding="utf-8")
            self.assertIn(note["status"], summary)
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
            self.assertEqual(dm_rc["qa_summary"]["gate_status"], "local_checks_pass")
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

    def test_release_requires_current_success_for_exact_packet_rules_and_master(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = self._seed_workspace(root / "work", "proof")
            args = ["stage", "--target", "release-candidate", "--archive-root", str(root),
                    "--slug", "proof", "--master", str(files["master"]), "--yes"]
            self.assertEqual(_run_cli(args + ["--force"])[0], 2)
            args += ["--episode-json", str(files["ep_json"]), "--qa-dir", str(files["qa_dir"])]
            valid = self._receipt(files["ep_json"])
            dest = root / "release-candidate" / "proof"
            report = files["qa_dir"] / "g5.json"
            for patch in ({"result": None}, {"exit_code": False}, {"exit_code": 1}, {"result": "passed"},
                          {"errors": ["still blocked"]}, {"stage": "plan"}, {"completed_at": "invalid"},
                          {"episode": {"sha256": "e" * 64}}, {"validation_resources": {}},
                          {"stored_video": {"episode_file": files["master"].name, "sha256": "a" * 64}}):
                with self.subTest(patch=patch):
                    receipt = dict(valid, **patch)
                    if "result" in patch and patch["result"] is None:
                        del receipt["result"]
                    report.write_text(json.dumps(receipt), encoding="utf-8")
                    self.assertEqual(_run_cli(args + ["--force"])[0], 2)
                    self.assertFalse(dest.exists())
            report.write_text(json.dumps(valid), encoding="utf-8")
            # A newer or tied failure wins even when sorted filenames or offsets suggest otherwise.
            failed = files["qa_dir"] / "a-failed.json"
            for stamp in ("2026-12-10T02:00:00Z", "2026-12-09T23:00:00-04:00"):
                failed.write_text(json.dumps(dict(valid, completed_at=stamp, result="blocked")), encoding="utf-8")
                self.assertEqual(_run_cli(args)[0], 2)
            failed.write_text(json.dumps(dict(valid, episode={}, result="blocked")), encoding="utf-8")
            self.assertEqual(_run_cli(args)[0], 2)
            failed.unlink()
            self.assertEqual(_run_cli(args + ["--dry-run"])[0], 0)
            files["master"].write_bytes(b"unreviewed replacement")
            self.assertIn("master", _run_cli(args)[1]["message"])
            self.assertFalse(dest.exists())

    def test_pending_qa_is_not_a_release_even_with_force_or_a_status_label(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = self._seed_workspace(root / "work", "pending")
            base = ["--archive-root", str(root), "--slug", "pending", "--yes"]
            args = ["stage", *base, "--episode-json", str(files["ep_json"]),
                    "--master", str(files["master"]), "--qa-dir", str(files["qa_dir"]),
                    "--cover", str(files["cover43"])]
            self.assertEqual(_run_cli(args + ["--gate-status", "G5_passed"])[0], 2)
            self.assertEqual(_run_cli(args)[0], 0)
            staged = root / "review-pending" / "pending"
            dm = staged / "delivery-manifest.json"
            pm = staged / "publish_kit" / "publish-manifest.json"
            self.assertEqual(json.loads(dm.read_text())["qa_summary"]["gate_status"], "unverified")
            self.assertEqual(json.loads(pm.read_text())["platforms"]["xiaohongshu"]["status"], "needs_qa")
            self.assertEqual(_run_cli(["approve", *base, "--force"])[0], 2)
            receipt = self._receipt(files["ep_json"], result="blocked", exit_code=1)
            (files["qa_dir"] / "failed.json").write_text(json.dumps(receipt), encoding="utf-8")
            self.assertEqual(_run_cli(args + ["--replace"])[0], 0)
            manifest = json.loads(dm.read_text())
            self.assertEqual(manifest["qa_summary"]["gate_status"], "blocked")
            manifest["qa_summary"]["gate_status"] = "G5_passed"
            dm.write_text(json.dumps(manifest), encoding="utf-8")
            self.assertEqual(_run_cli(["approve", *base])[0], 2)
            self.assertEqual(_run_cli(["archive", *base, "--source", "review-pending",
                                       "--allow-skip-review", "--force"])[0], 2)
            self.assertTrue(staged.is_dir())
            self.assertFalse((root / "archive" / "pending").exists())
            self.assertFalse((root / "release-candidate" / "pending").exists())

    def test_each_language_needs_its_own_packet_and_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = self._seed_workspace(root / "work", "dual")
            self._write_receipt(files)
            second = root / "other-language.mp4"
            second.write_bytes(b"independent-language-master")
            packet = root / "episode-en.json"
            packet.write_text(json.dumps({"episode_id": "dual-en", "deliverables": {"video": second.name},
                                         "qa": {"reviewed_sha256": {"video": deliver.sha256_file(second)}}}))
            base = ["--archive-root", str(root), "--slug", "dual", "--yes"]
            args = ["stage", *base, "--master", str(files["master"]), "--master", str(second),
                    "--episode-json", str(files["ep_json"]), "--qa-dir", str(files["qa_dir"])]
            target = ["--target", "release-candidate"]
            self.assertEqual(_run_cli(args + target)[0], 2)
            args += ["--episode-json", str(packet)]
            self.assertEqual(_run_cli(args + target)[0], 2)
            (files["qa_dir"] / "check-en.json").write_text(json.dumps(self._receipt(packet)))
            self.assertEqual(_run_cli(args)[0], 0)
            self.assertEqual(_run_cli(["approve", *base])[0], 0)
            self.assertEqual(_run_cli(["inspect", *base[:-1]])[0], 0)
            (root / "release-candidate" / "dual" / second.name).write_bytes(b"changed")
            self.assertEqual(_run_cli(["archive", *base, "--force"])[0], 1)

    def test_release_rejects_duplicate_packets_and_renamed_master_copies(self):
        for variant in ("same_path", "copied_packet", "copied_master"):
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                files = self._seed_workspace(root / "work", "dual")
                self._write_receipt(files)
                second = root / "other-language.mp4"
                second.write_bytes(files["master"].read_bytes())
                packet = files["ep_json"]
                if variant != "same_path":
                    packet = root / "other-language.json"
                    packet.write_bytes(files["ep_json"].read_bytes())
                if variant == "copied_master":
                    data = json.loads(packet.read_bytes())
                    data["deliverables"]["video"] = second.name
                    packet.write_text(json.dumps(data), encoding="utf-8")
                    (files["qa_dir"] / "other.json").write_text(json.dumps(self._receipt(packet)))
                base = ["--archive-root", str(root), "--slug", "dual"]
                args = ["stage", *base, "--master", str(files["master"]), "--master", str(second),
                        "--episode-json", str(files["ep_json"]), "--episode-json", str(packet),
                        "--qa-dir", str(files["qa_dir"]), "--yes", "--force"]
                self.assertEqual(_run_cli(args + ["--target", "release-candidate"])[0], 2)
                self.assertEqual(_run_cli(args)[0], 0)
                pending = root / "review-pending" / "dual"
                manifest = json.loads((pending / "delivery-manifest.json").read_bytes())
                self.assertEqual(manifest["qa_summary"]["gate_status"], "blocked")
                self.assertEqual(_run_cli(["approve", *base, "--yes", "--force"])[0], 2)
                # Simulate an already staged legacy package; labels cannot cure a duplicate.
                (root / "release-candidate").mkdir(exist_ok=True)
                pending.rename(root / "release-candidate" / "dual")
                self.assertEqual(_run_cli(["inspect", *base])[0], 1)
                self.assertEqual(_run_cli(["archive", *base, "--yes", "--force"])[0], 2)

    def test_stage_assertion_matches_dry_run_and_rechecks_copied_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = self._seed_workspace(root / "work", "dry-run")
            args = ["stage", "--archive-root", str(root / "nas"), "--slug", "dry-run",
                    "--master", str(files["master"]), "--episode-json", str(files["ep_json"]),
                    "--qa-dir", str(files["qa_dir"]), "--yes"]
            for expected in ("unverified", "blocked", "local_checks_pass"):
                if expected != "unverified":
                    report = self._write_receipt(files)
                    if expected == "blocked":
                        report.write_text(json.dumps(self._receipt(files["ep_json"], result="blocked")))
                assertion = ["--gate-status", "blocked" if expected != "blocked" else "unverified"]
                actual = _run_cli(args + assertion)
                self.assertEqual(actual[0], 2)
                self.assertEqual(_run_cli(args + assertion + ["--dry-run"]), actual)
                rc, dry = _run_cli(args + ["--dry-run", "--gate-status", expected])
                self.assertEqual(rc, 0, dry)
                self.assertEqual(dry["gate_status"], expected)
                self.assertFalse((root / "nas").exists())
            direct = [*args, "--target", "release-candidate", "--gate-status", "blocked"]
            self.assertEqual(_run_cli(direct + ["--dry-run"])[0], 2)
            self.assertEqual(_run_cli(direct)[0], 2)
            copy = deliver.copy_file_verified

            def change_before_copy(source, destination):
                if source == report:
                    source.write_text(json.dumps(self._receipt(files["ep_json"], result="blocked")))
                return copy(source, destination)

            with mock.patch.object(deliver, "copy_file_verified", change_before_copy):
                rc, error = _run_cli(args + ["--gate-status", "local_checks_pass"])
                self.assertEqual(rc, 2, error)
                self.assertIn("blocked", error["message"])
            self.assertFalse((root / "nas" / "review-pending" / "dry-run").exists())

    def test_light_cover_authorization_is_bound_and_publish_state_follows_promotion(self):
        for route in ("approve", "direct", "skip_review"):
            with self.subTest(route=route), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                files = self._seed_workspace(root / "work", "light")
                self._write_receipt(files)
                receipt = files["qa_dir"] / "cover_4x3.json"
                receipt.write_text(json.dumps({
                    "tool": "scripts/compose_cover.py", "ratio_key": "cover_4_3",
                    "typography": {"palette": "daylight_navy"},
                    "files": {"export": {"sha256": deliver.sha256_file(files["cover43"])}},
                }))
                base = ["--archive-root", str(root), "--slug", "light"]
                stage = ["stage", *base, "--master", str(files["master"]),
                         "--episode-json", str(files["ep_json"]), "--qa-dir", str(files["qa_dir"]),
                         "--cover", str(files["cover43"]), "--yes"]
                if route == "direct":
                    self.assertEqual(_run_cli(stage + ["--target", "release-candidate", "--force"])[0], 0)
                else:
                    self.assertEqual(_run_cli(stage + ["--force"])[0], 0)
                    pending = root / "review-pending" / "light"
                    manifest = json.loads((pending / "delivery-manifest.json").read_bytes())
                    self.assertIsNone(manifest["qa_summary"].get("creator_override"))
                    self.assertEqual(manifest["qa_summary"]["gate_status"], "blocked")
                    self.assertIn("needs_qa", (pending / "publish_kit" / "publish-manifest.md").read_text(encoding="utf-8"))
                    move = ["approve", *base] if route == "approve" else [
                        "archive", *base, "--source", "review-pending", "--allow-skip-review"]
                    self.assertEqual(_run_cli(move + ["--yes"])[0], 2)
                    self.assertEqual(_run_cli(move + ["--dry-run", "--force"])[0], 0)
                    self.assertEqual(_run_cli(move + ["--yes"])[0], 2)
                    self.assertEqual(_run_cli(move + ["--yes", "--force"])[0], 0)
                tier = "archive" if route == "skip_review" else "release-candidate"
                dest = root / tier / "light"
                inspect = ["inspect", *base, "--tier", tier]
                rc, result = _run_cli(inspect)
                self.assertEqual(rc, 0, result.get("errors"))
                dm = dest / "delivery-manifest.json"
                original = dm.read_bytes()
                manifest = json.loads(original)
                summary = manifest["qa_summary"]
                self.assertEqual(summary["gate_status"], "local_checks_pass")
                self.assertIn("daylight_navy", json.dumps(summary["creator_override"]))
                self.assertIn("daylight_navy", (dest / "delivery-manifest.md").read_text(encoding="utf-8"))
                for entry in manifest["publish_kit"]["files"]:
                    pub = dest / entry["rel_path"]
                    self.assertEqual(deliver.sha256_file(pub), entry["sha256"])
                    self.assertEqual(pub.stat().st_size, entry["bytes"])
                    self.assertIn("ready_for_agent_submission", pub.read_text(encoding="utf-8"))
                summary.pop("creator_override")
                dm.write_text(json.dumps(manifest))
                self.assertEqual(_run_cli(inspect)[0], 1)
                if tier == "release-candidate":
                    self.assertNotEqual(_run_cli(["archive", *base, "--yes"])[0], 0)
                dm.write_bytes(original)
                # Updating the ordinary file hash must not silently re-authorize new evidence.
                for rel in ["qa/cover_4x3.json", "qa/check-g5-v2.json", "publish_kit/cover_4x3.png"]:
                    changed = dest / rel
                    raw = changed.read_bytes()
                    changed.write_bytes(raw + b" ")
                    manifest = json.loads(original)
                    rows = manifest["qa_files"] + manifest["publish_kit"]["covers"]
                    row = next(item for item in rows if item["rel_path"] == rel)
                    row.update(sha256=deliver.sha256_file(changed), bytes=changed.stat().st_size)
                    dm.write_text(json.dumps(manifest))
                    self.assertEqual(_run_cli(inspect)[0], 1, rel)
                    dm.write_bytes(original)
                    changed.write_bytes(raw)
                with mock.patch("check_episode.validation_resources", return_value={"stale": "yes"}):
                    self.assertEqual(_run_cli(inspect)[0], 1)
                if tier == "release-candidate":
                    self.assertEqual(_run_cli(["archive", *base, "--yes"])[0], 0)
                    self.assertEqual(_run_cli(["inspect", *base, "--tier", "archive"])[0], 0)
                archived = root / "archive" / "light"
                transfer = json.loads((archived / "archive-manifest.json").read_bytes())
                for row in transfer["transferred_files"]:
                    self.assertEqual(row["destination_sha256"], deliver.sha256_file(archived / row["rel_path"]))

    def test_release_candidate_blocks_failed_g5_receipt_and_light_cover_palette(self):
        slug = "20261210-rc-gate-check"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            archive_root = base / "nas"
            work = base / "work"
            files = self._seed_workspace(work, slug)

            # 1. Blocked G5 check receipt prevents direct stage into release-candidate
            g5_blocked = files["qa_dir"] / "check-g5-v1.json"
            blocked = self._receipt(files["ep_json"], result="blocked", exit_code=1,
                                    completed_at="2026-12-10T01:00:00+00:00")
            g5_blocked.write_text(json.dumps(blocked), encoding="utf-8")
            rc_blk, res_blk = _run_cli([
                "stage",
                "--archive-root", str(archive_root),
                "--slug", slug,
                "--target", "release-candidate",
                "--master", str(files["master"]),
                "--qa-dir", str(files["qa_dir"]),
                "--episode-json", str(files["ep_json"]),
                "--yes",
            ])
            self.assertEqual(rc_blk, 2)
            self.assertEqual(res_blk["status"], "error")
            self.assertIn("check-g5-v1.json", res_blk["message"])
            self.assertFalse((archive_root / "release-candidate" / slug).exists())

            # Newer passing G5 receipt clears the G5 block, but a light-palette cover receipt is still blocked
            self._write_receipt(files)
            self._cover_receipt(files, "3_4", palette="daylight_terracotta")
            rc_lgt, res_lgt = _run_cli([
                "stage",
                "--archive-root", str(archive_root),
                "--slug", slug,
                "--target", "release-candidate",
                "--master", str(files["master"]),
                "--qa-dir", str(files["qa_dir"]),
                "--cover", str(files["cover34"]),
                "--episode-json", str(files["ep_json"]),
                "--yes",
            ])
            self.assertEqual(rc_lgt, 2)
            self.assertIn("daylight_terracotta", res_lgt["message"])
            self.assertFalse((archive_root / "release-candidate" / slug).exists())

            # Reissue the receipt with a dark palette for this export.
            self._cover_receipt(files, "3_4")
            rc_ok, res_ok = _run_cli([
                "stage",
                "--archive-root", str(archive_root),
                "--slug", slug,
                "--target", "release-candidate",
                "--master", str(files["master"]),
                "--qa-dir", str(files["qa_dir"]),
                "--cover", str(files["cover34"]),
                "--episode-json", str(files["ep_json"]),
                "--yes",
            ])
            self.assertEqual(rc_ok, 0, res_ok)
            self.assertEqual(res_ok["status"], "staged")
            self.assertTrue((archive_root / "release-candidate" / slug / "delivery-manifest.json").is_file())

    def test_release_candidate_blocks_silent_non_clone_mandarin_voice(self):
        slug = "20261212-voice-gate-check"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            archive_root = base / "nas"
            work = base / "work"
            files = self._seed_workspace(work, slug)

            edge_gen = files["qa_dir"] / "tts-record-edge.json"
            edge_gen.write_text(json.dumps({
                "schema_version": 1,
                "status": "generated",
                "provider": "Microsoft Edge",
                "backend": "edge-tts",
                "model_id": "edge-tts",
                "voice": {"speaker": "zh-CN-YunxiNeural", "language": "Chinese", "rate": "+4%"},
            }), encoding="utf-8")

            ep_data = json.loads(files["ep_json"].read_text(encoding="utf-8"))
            audio, script = work / "voice.wav", work / "script.txt"
            audio.write_bytes(b"SYNTHETIC-AUDIO-FIXTURE")
            script.write_bytes(b"Synthetic script fixture")
            track = {"asset_id": "VOICE", "audio_sha256": deliver.sha256_file(audio),
                     "script_file": script.name, "script_sha256": deliver.sha256_file(script)}
            ep_data["assets"] = [{"id": "VOICE", "kind": "audio", "file": audio.name, "sha256": track["audio_sha256"]}]
            ep_data["narration"] = {
                **track,
                "language": "zh-CN",
                "status": "ready",
                "voice_type": "synthetic",
                "execution": {
                    "status": "confirmed",
                    "mode": "service",
                    "location": "edge-tts-cloud-service",
                    "confirmation_reference": "series default",
                },
                "generation_record": {"file": "qa/tts-record-edge.json", "sha256": deliver.sha256_file(edge_gen)},
            }
            files["ep_json"].write_text(json.dumps(ep_data, ensure_ascii=False, indent=2), encoding="utf-8")

            self._write_receipt(files)
            # Direct release-candidate staging MUST block silent non-clone Chinese voice
            rc_blk, res_blk = _run_cli([
                "stage",
                "--archive-root", str(archive_root),
                "--slug", slug,
                "--target", "release-candidate",
                "--master", str(files["master"]),
                "--qa-dir", str(files["qa_dir"]),
                "--episode-json", str(files["ep_json"]),
                "--yes",
            ])
            self.assertEqual(rc_blk, 2)
            self.assertIn("non-clone voice", res_blk["message"])
            self.assertFalse((archive_root / "release-candidate" / slug).exists())

            # Staging into review-pending works, and approve MUST also block promotion until voice is fixed or overridden
            rc_rp, _ = _run_cli([
                "stage",
                "--archive-root", str(archive_root),
                "--slug", slug,
                "--target", "review-pending",
                "--master", str(files["master"]),
                "--qa-dir", str(files["qa_dir"]),
                "--episode-json", str(files["ep_json"]),
                "--yes",
            ])
            self.assertEqual(rc_rp, 0)
            rc_ap_blk, res_ap_blk = _run_cli([
                "approve",
                "--archive-root", str(archive_root),
                "--slug", slug,
                "--yes",
            ])
            self.assertEqual(rc_ap_blk, 2)
            self.assertIn("non-clone voice", res_ap_blk["message"])

            # Explicit --force overrides block on explicit creator override during approve
            rc_ap_force, res_ap_force = _run_cli([
                "approve",
                "--archive-root", str(archive_root),
                "--slug", slug,
                "--force",
                "--yes",
            ])
            self.assertEqual(rc_ap_force, 0, res_ap_force)

            # Explicit voice_override allows release-candidate staging without --force
            ep_ov = json.loads(json.dumps(ep_data))
            ep_ov["narration"]["voice_override"] = {
                "authorized_chinese_fallback": True,
                "reason": "explicit creator override",
                "user_authorization_reference": "creator explicit override #99",
            }
            ov_ep_path = work / "episode_override.json"
            ov_ep_path.write_text(json.dumps(ep_ov, ensure_ascii=False, indent=2), encoding="utf-8")
            self._write_receipt(files, ov_ep_path)
            rc_ov, res_ov = _run_cli([
                "stage",
                "--archive-root", str(archive_root),
                "--slug", f"{slug}-override",
                "--target", "release-candidate",
                "--master", str(files["master"]),
                "--qa-dir", str(files["qa_dir"]),
                "--episode-json", str(ov_ep_path),
                "--yes",
            ])
            self.assertEqual(rc_ov, 0, res_ov)

            # Switching to local IndexTTS-2.5 clone passes cleanly into release-candidate
            idx_gen = files["qa_dir"] / "tts-record-idx.json"
            idx_gen.write_text(json.dumps({
                "schema_version": 1,
                "status": "generated",
                "provider": "IndexTTS",
                "backend": "local_indextts2",
                "model_id": "IndexTeam/IndexTTS-2.5",
                "voice": {"speaker": "user_clone", "language": "Chinese"},
            }), encoding="utf-8")
            ep_data["narration"] = {
                **track,
                "language": "zh-CN",
                "status": "ready",
                "voice_type": "synthetic",
                "voice_preset_id": "mandarin-indextts25-clone-polished-v1",
                "execution": {
                    "status": "confirmed",
                    "mode": "local_project",
                    "location": "/fixture-only/indextts2",
                    "confirmation_reference": "audition #5",
                },
                "generation_record": {"file": "qa/tts-record-idx.json", "sha256": deliver.sha256_file(idx_gen)},
            }
            files["ep_json"].write_text(json.dumps(ep_data, ensure_ascii=False, indent=2), encoding="utf-8")
            self._write_receipt(files)
            rc_ok, res_ok = _run_cli([
                "stage",
                "--archive-root", str(archive_root),
                "--slug", f"{slug}-clone",
                "--target", "release-candidate",
                "--master", str(files["master"]),
                "--qa-dir", str(files["qa_dir"]),
                "--episode-json", str(files["ep_json"]),
                "--yes",
            ])
            self.assertEqual(rc_ok, 0, res_ok)
            self.assertTrue((archive_root / "release-candidate" / f"{slug}-clone").is_dir())

            # Switching to local Qwen3-TTS-Base voice clone also passes cleanly into release-candidate
            q3_gen = files["qa_dir"] / "tts-record-q3.json"
            q3_gen.write_text(json.dumps({
                "schema_version": 1,
                "status": "generated",
                "provider": "Qwen3-TTS",
                "backend": "local_qwen3_tts_clone",
                "model_id": "Qwen/Qwen3-TTS-12Hz-1.7B-Base",
                "voice": {"speaker": "user_clone", "language": "Chinese"},
            }), encoding="utf-8")
            ep_q3 = json.loads(json.dumps(ep_data))
            ep_q3["narration"].update({
                "voice_preset_id": "mandarin-qwen3-base-clone-polished-v1",
                "execution": {
                    "status": "confirmed",
                    "mode": "local_project",
                    "location": "/fixture-only/qwen3-tts-base",
                    "confirmation_reference": "recovered #5 Option 3",
                },
                "generation_record": {"file": "qa/tts-record-q3.json", "sha256": deliver.sha256_file(q3_gen)},
            })
            q3_ep_path = work / "episode_q3.json"
            q3_ep_path.write_text(json.dumps(ep_q3, ensure_ascii=False, indent=2), encoding="utf-8")
            self._write_receipt(files, q3_ep_path)
            rc_q3, res_q3 = _run_cli([
                "stage",
                "--archive-root", str(archive_root),
                "--slug", f"{slug}-q3clone",
                "--target", "release-candidate",
                "--master", str(files["master"]),
                "--qa-dir", str(files["qa_dir"]),
                "--episode-json", str(q3_ep_path),
                "--yes",
            ])
            self.assertEqual(rc_q3, 0, res_q3)
            self.assertTrue((archive_root / "release-candidate" / f"{slug}-q3clone").is_dir())


if __name__ == "__main__":
    unittest.main()
