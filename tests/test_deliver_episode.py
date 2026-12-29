"""Core delivery, confirmation-guard, overwrite-prevention and archive-hash tests."""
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


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


deliver = _load("deliver_episode", DELIVER_SCRIPT)
video_storage = _load("video_storage", STORAGE_SCRIPT)
fixtures = _load("topic_selection_fixture", ROOT / "scripts/tests/topic_selection_fixture.py")
ARCHIVE_EVIDENCE = ["--platforms", "douyin", "--confirmation-basis", "creator_confirmed"]


def _run_cli(argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = deliver.main(argv)
    return rc, json.loads(buf.getvalue())


class DeliverEpisodeCoreTests(unittest.TestCase):
    def _receipt(self, episode, **updates):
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

    def _cover_receipt(self, files, ratio="4_3", *, palette="dark_ocean_gold", name=None):
        path = files["qa_dir"] / (name or f"receipt-{ratio}.json")
        path.write_text(json.dumps({
            "tool": "scripts/compose_cover.py", "ratio_key": "cover_" + ratio,
            "typography": {"palette": palette},
            "files": {"export": {"sha256": deliver.sha256_file(files["cover" + ratio.replace("_", "")])}},
        }), encoding="utf-8")
        return path

    def _seed_workspace(self, work: Path, slug: str) -> dict[str, Path]:
        work.mkdir(parents=True, exist_ok=True)
        master = work / f"{slug}-zh.mp4"
        feed = work / f"{slug}-zh-feed916.mp4"
        textless = work / f"{slug}-zh-textless.mp4"
        master.write_bytes(b"FAKE-MP4-MASTER-16x9-CONTENT")
        feed.write_bytes(b"FAKE-MP4-FEED-9x16-CONTENT")
        textless.write_bytes(b"FAKE-MP4-TEXTLESS-CONTENT")
        cover34 = work / "cover_3x4.png"; cover34.write_bytes(b"PNG34")
        cover43 = work / "cover_4x3.png"; cover43.write_bytes(b"PNG43")
        copy_md = work / "publish_copy.md"; copy_md.write_text("# 发布文案\n测试内容\n", encoding="utf-8")
        qa_dir = work / "qa"; qa_dir.mkdir()
        captions_dir = work / "captions"; captions_dir.mkdir()
        (captions_dir / "subtitles.zh.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\n你好\n", encoding="utf-8")
        ep_json = work / "episode.json"
        ep_json.write_text(json.dumps({
            "episode_id": slug, "deliverables": {"video": master.name},
            "qa": {"reviewed_sha256": {"video": deliver.sha256_file(master),
                                       "cover_3_4": deliver.sha256_file(cover34),
                                       "cover_4_3": deliver.sha256_file(cover43)}},
            "title": "电水壶为什么水开就自动断电？", "cover_topic": "电水壶双金属片",
            "douyin_collection": {"title": "透视日常造物"},
            "design": {"production_route": "local_realistic"},
            "topic_alignment": {"opening": {"hook": {"pattern": "counter_intuitive",
                "format": {"id": "inside_reveal"}, "trust_cue": "真实水壶内部拆解实景"}}},
        }, ensure_ascii=False), encoding="utf-8")
        return {"master": master, "feed": feed, "textless": textless, "cover34": cover34,
                "cover43": cover43, "copy_md": copy_md, "qa_dir": qa_dir,
                "captions_dir": captions_dir, "ep_json": ep_json}

    def _delivery_case(self, root):
        files = self._seed_workspace(root / "source", "case")
        self._write_receipt(files)
        base = ["--archive-root", str(root / "out"), "--slug", "case"]
        stage = ["stage", *base, "--master", str(files["master"]), "--episode-json", str(files["ep_json"]),
                 "--qa-dir", str(files["qa_dir"]), "--yes"]
        return files, base, stage

    def _direct_case(self, root):
        master = root / "final.mp4"
        master.write_bytes(b"finished video")
        base = ["--archive-root", str(root / "nas"), "--slug", "case"]
        stage = ["stage", *base, "--master", str(master), "--route", "controlled_3d",
                 "--target", "release-candidate", "--direct-release", "--topic", "家用电水壶",
                 "--title-subject", "电水壶", "--title", "电水壶为什么会自动断电？"]
        return base, stage

    def test_direct_release_archive_bilibili(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base, stage = self._direct_case(root)
            evidence = "创作者已验收本版并授权提交"
            stage += ["--creator-acceptance", evidence]
            self.assertEqual(_run_cli(stage + ["--dry-run"])[1]["gate_status"], "creator_accepted_direct")
            self.assertEqual(_run_cli(stage + ["--yes"])[0], 0)
            for tier, status in (("release-candidate", "待发布"), ("archive", "已发布")):
                folder = root / "nas" / tier / "case"
                if tier == "archive":
                    rc, result = _run_cli(["archive", *base, "--platforms", "douyin", "bilibili",
                                           "--work-id", "bilibili=BVtest", "--yes",
                                           "--confirmation-basis", "authorized_live_check"])
                    self.assertEqual(rc, 0, result)
                    receipt = json.loads((folder / "archive-manifest.json").read_bytes())
                    self.assertEqual(receipt["work_ids"]["bilibili"], "BVtest")
                    self.assertFalse((root / "nas/release-candidate/case").exists())
                self.assertEqual(_run_cli(["inspect", *base, "--tier", tier])[0], 0)
                manifest = json.loads((folder / "delivery-manifest.json").read_bytes())
                self.assertIs(manifest["direct_release"], True)
                self.assertEqual(manifest["creator_acceptance"], evidence)
                self.assertEqual(manifest["qa_summary"]["gate_status"], "creator_accepted_direct")
                self.assertIn(evidence, (folder / "delivery-manifest.md").read_text(encoding="utf-8"))
                rows = deliver.topic_index.read_topic_index(root / "nas/已制作科普选题索引.md")
                self.assertEqual([(r["slug"], r["status"]) for r in rows], [("case", status)])

    def test_direct_release_requires_acceptance_and_valid_title(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, stage = self._direct_case(Path(tmp))
            accepted = ["--creator-acceptance", "Approved final"]
            for extra, reason in (([], "--creator-acceptance"), (["--creator-acceptance", "  "], "--creator-acceptance"),
                                  (accepted + ["--title", "电水壶＠作者"], "30 code points"),
                                  (accepted + ["--title", "电水壶" + "长" * 28], "30 code points"),
                                  (accepted + ["--title", "为什么会断电？"], "title_subject"),
                                  (accepted + ["--gate-status", "local_checks_pass"], "--gate-status")):
                with self.subTest(extra=extra):
                    rc, result = _run_cli(stage + extra + ["--dry-run"])
                    self.assertEqual(rc, 2)
                    self.assertIn(reason, result["message"])

    def test_direct_release_rejects_missing_evidence_on_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, stage = self._direct_case(Path(tmp))
            self.assertEqual(_run_cli(stage + ["--creator-acceptance", "Accepted", "--yes"])[0], 0)
            folder = Path(tmp) / "nas/release-candidate/case"
            path = folder / "delivery-manifest.json"
            manifest = json.loads(path.read_bytes())
            manifest["creator_acceptance"] = " "
            path.write_text(json.dumps(manifest), encoding="utf-8")
            (folder / "delivery-manifest.md").write_bytes(deliver.render_delivery_manifest_md(manifest).encode())
            self.assertEqual(_run_cli(["inspect", *base])[0], 1)
            self.assertNotEqual(_run_cli(["archive", *base, *ARCHIVE_EVIDENCE, "--yes"])[0], 0)

    def test_direct_release_rejects_replaced_master(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, stage = self._direct_case(Path(tmp))
            self.assertEqual(_run_cli(stage + ["--creator-acceptance", "Accepted", "--yes"])[0], 0)
            (Path(tmp) / "nas/release-candidate/case/final.mp4").write_bytes(b"modified video")
            rc, result = _run_cli(["inspect", *base])
            self.assertEqual(rc, 1)
            self.assertIn("sha256 mismatch", str(result["errors"]))
            self.assertEqual(_run_cli(["archive", *base, *ARCHIVE_EVIDENCE, "--yes"])[0], 1)

    def test_full_lifecycle_confirmation_guard_archive_and_tamper_inspect(self):
        slug = "20261206-kettle-bimetallic-strip"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp); archive_root = base / "nas"; work = base / "work"
            files = self._seed_workspace(work, slug)
            self._write_receipt(files); self._cover_receipt(files); self._cover_receipt(files, "3_4")
            stage_args = [
                "stage", "--archive-root", str(archive_root), "--slug", slug, "--target", "review-pending",
                "--master", str(files["master"]), "--feed916", str(files["feed"]), "--textless", str(files["textless"]),
                "--cover", str(files["cover34"]), "--cover", str(files["cover43"]),
                "--publish-copy", str(files["copy_md"]), "--qa-dir", str(files["qa_dir"]),
                "--captions-dir", str(files["captions_dir"]), "--episode-json", str(files["ep_json"]),
            ]
            # Without --yes -> blocked with confirmation_required, zero writes
            rc, res = _run_cli(stage_args)
            self.assertEqual((rc, res["status"]), (2, "confirmation_required"))
            self.assertFalse((archive_root / "review-pending" / slug).exists())
            # Stage -> Approve -> Archive -> Inspect
            self.assertEqual(_run_cli(stage_args + ["--yes"])[0], 0)
            self.assertEqual(_run_cli(["approve", "--archive-root", str(archive_root), "--slug", slug])[0], 2)
            self.assertEqual(_run_cli(["approve", "--archive-root", str(archive_root), "--slug", slug, "--yes"])[0], 0)
            self.assertEqual(_run_cli(["archive", "--archive-root", str(archive_root), "--slug", slug, "--yes"])[0], 2)
            rc_ar, _ = _run_cli(["archive", "--archive-root", str(archive_root), "--slug", slug,
                                 "--platforms", "douyin", "xiaohongshu", "--confirmation-basis", "creator_confirmed",
                                 "--work-id", "douyin=7000001", "--yes"])
            self.assertEqual(rc_ar, 0)
            self.assertEqual(_run_cli(["inspect", "--archive-root", str(archive_root), "--slug", slug])[0], 0)
            # Tamper master -> inspect detects SHA-256 mismatch
            (archive_root / "archive" / slug / f"{slug}-zh.mp4").write_bytes(b"TAMPERED")
            rc_tamp, res_tamp = _run_cli(["inspect", "--archive-root", str(archive_root), "--slug", slug])
            self.assertEqual(rc_tamp, 1)
            self.assertTrue(any("sha256 mismatch" in e for e in res_tamp["errors"]))

    def test_stage_rejects_output_collisions_before_dry_run_or_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files, _, stage = self._delivery_case(root)
            for arg, name in (("--cover", "cover_4x3.png"), ("--publish-copy", "publish-manifest.json"),
                              ("--master", "Delivery-manifest.JSON")):
                path = root / name; path.write_bytes(b"conflict")
                args = stage + ["--cover", str(files["cover43"]), arg, str(path)]
                with mock.patch.object(deliver, "copy_file_verified") as copy:
                    dry = _run_cli(args + ["--dry-run"])
                    self.assertEqual(dry[0], 2)
                    copy.assert_not_called()

    def test_temp_package_verified_before_exposing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files, _, stage = self._delivery_case(root)
            orig_write = deliver.write_md_atomic

            def corrupt(path, text):
                res = orig_write(path, text)
                if path.name == "delivery-manifest.md":
                    (path.parent / files["master"].name).write_bytes(b"corrupted")
                return res

            with mock.patch.object(deliver, "write_md_atomic", corrupt):
                rc, res = _run_cli(stage + ["--target", "release-candidate"])
                self.assertEqual(rc, 2)
                self.assertIn("sha256", res["message"].lower())
            self.assertFalse((root / "out/release-candidate/case").exists())

    def test_release_requires_current_g5_receipt_and_matching_master(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = self._seed_workspace(root / "work", "proof")
            args = ["stage", "--target", "release-candidate", "--archive-root", str(root), "--slug", "proof",
                    "--master", str(files["master"]), "--episode-json", str(files["ep_json"]),
                    "--qa-dir", str(files["qa_dir"]), "--yes"]
            valid = self._receipt(files["ep_json"])
            report = files["qa_dir"] / "g5.json"
            for patch in ({"exit_code": 1}, {"stage": "plan"}, {"episode": {"sha256": "e" * 64}},
                          {"revoked": True}, {"purpose": "G1-A"}, {"formal_evidence": False},
                          {"episode": dict(valid["episode"], internal_only=True)}):
                report.write_text(json.dumps(dict(valid, **patch)), encoding="utf-8")
                self.assertEqual(_run_cli(args + ["--force"])[0], 2)
            superseded = dict(valid, completed_at="2026-12-09T02:00:00+00:00", revoked=True)
            (files["qa_dir"] / "older.json").write_text(json.dumps(superseded), encoding="utf-8")
            report.write_text(json.dumps(valid), encoding="utf-8")
            self.assertEqual(_run_cli(args + ["--dry-run"])[0], 0)
            source = files["ep_json"].parent / "feedback-sources.json"
            episode = json.loads(files["ep_json"].read_bytes())
            source.write_text(json.dumps(dict(episode_id=episode["episode_id"], feedback_sources=[
                dict(origin="user", feedback_id="F", source_ref="synthetic later correction")])))
            self.assertEqual(_run_cli(args + ["--force", "--dry-run"])[0], 2)
            source.unlink()
            files["master"].write_bytes(b"unreviewed replacement")
            self.assertEqual(_run_cli(args)[0], 2)

    def test_accepted_reuse_rechecks_declared_subtitles_through_delivery(self):
        from check_episode import receipt_voice_source
        from voice_provenance import verified_voice_sources

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            files, _, stage = self._delivery_case(root)
            episode = files["ep_json"]
            work = episode.parent
            report = files["qa_dir"] / "check-g5-v2.json"
            audio, script = work / "voice.wav", work / "script.txt"
            audio.write_bytes(b"synthetic audio")
            script.write_bytes(b"synthetic script")
            captions = files["captions_dir"] / "subtitles.zh.srt"
            original = captions.read_bytes()
            name = captions.relative_to(work).as_posix()
            digest = deliver.sha256_file(captions)
            data = json.loads(episode.read_bytes())
            data["deliverables"]["captions"] = name
            data["qa"]["reviewed_sha256"]["captions"] = digest
            reuse = dict(status="previously_accepted", reference="synthetic fixture approval",
                         script_sha256=deliver.sha256_file(script), audio_sha256=deliver.sha256_file(audio))
            data["assets"] = [dict(id="VOICE", kind="audio", file=audio.name, sha256=reuse["audio_sha256"])]
            data["narration"] = dict(status="ready", voice_type="synthetic", asset_id="VOICE",
                                     script_file=script.name, script_sha256=reuse["script_sha256"],
                                     audio_sha256=reuse["audio_sha256"], reuse_record=reuse)

            def receipt(index):
                episode.write_text(json.dumps(data), encoding="utf-8")
                report.write_text(json.dumps(self._receipt(episode, voice_sources=index)), encoding="utf-8")

            release = stage + ["--target", "release-candidate"]
            with_captions = release + ["--captions-dir", str(captions.parent)]
            old = verified_voice_sources(data, receipt_voice_source(data), work)
            receipt(old)
            self.assertEqual(_run_cli(release + ["--dry-run"])[0], 0)
            reuse["subtitles"] = dict(file=name, sha256=digest)
            receipt(old)
            self.assertIn("G5 voice sources", _run_cli(with_captions + ["--dry-run"])[1]["message"])
            current = verified_voice_sources(data, receipt_voice_source(data), work)
            receipt([*old, dict(current[-1], sha256="0" * 64)])
            self.assertIn("G5 voice sources", _run_cli(with_captions + ["--dry-run"])[1]["message"])
            receipt(current)

            def blocked(args):
                rc, result = _run_cli(args + ["--dry-run", "--force"])
                self.assertEqual(rc, 2, result)
                self.assertIn("reuse_captions", result["message"])

            blocked(release)
            other = work / "other"
            other.mkdir()
            (other / captions.name).write_bytes(original)
            blocked(release + ["--captions-dir", str(other)])
            renamed = captions.rename(captions.with_name("different.srt"))
            blocked(with_captions)
            renamed.rename(captions)
            captions.write_bytes(original + b"changed")
            blocked(with_captions)
            captions.write_bytes(original)
            rc, result = _run_cli(with_captions)
            self.assertEqual(rc, 0, result)

            bundle = root / "out/release-candidate/case"
            manifest = json.loads((bundle / "delivery-manifest.json").read_bytes())
            bindings = manifest["videos"]["masters"][0]["generation_records"]
            dest = "materials/captions/" + captions.name
            self.assertEqual(bindings[name], dest)
            captions.unlink()  # The relocated package must stand on its own.
            deliver._validate_staged_release(bundle, manifest, force=False)
            for bad in ("materials/script/" + captions.name, "materials/captions/different.srt"):
                bindings[name] = bad
                (bundle / bad).write_bytes(original)
                group = manifest["materials"][bad.split("/")[1]]
                group.append(dict(manifest["materials"]["captions"][0], rel_path=bad))
                with self.assertRaisesRegex(ValueError, "reuse_captions"):
                    deliver._validate_staged_release(bundle, manifest, force=True)
                group.pop()
            bindings[name] = dest
            shipped = bundle / dest
            shipped.write_bytes(original + b"changed")
            with self.assertRaisesRegex(ValueError, "Stale reuse_captions"):
                deliver._validate_staged_release(bundle, manifest, force=False)
            shipped.unlink()
            with self.assertRaisesRegex(ValueError, "reuse_captions"):
                deliver._validate_staged_release(bundle, manifest, force=False)

    def test_delivery_record_scope_precedes_copy_and_covers_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files, base, stage = self._delivery_case(root)
            work = files["ep_json"].parent
            shared = work / "records"
            shared.mkdir()
            (shared / "summary.md").write_text("Synthetic handoff")
            (shared / "topic-anchor.json").write_text(json.dumps({"episode_id": "case", "topic": "fixture"}))
            # A current packet can be selected once even if no private files exist alongside it.
            self.assertEqual(_run_cli(stage + ["--records-dir", str(work), "--dry-run"])[0], 0)
            index = work / "feedback-sources.json"
            index.write_text(json.dumps({"episode_id": "case", "feedback_sources": [], "note": "private marker"}))

            def rejected(*args):
                with mock.patch.object(deliver, "copy_file_verified") as copying:
                    code, result = _run_cli(stage + list(args))
                    self.assertEqual(code, 2, result)
                    self.assertIn("Private or unverified delivery record", result["message"])
                    self.assertNotIn("private marker", str(result))
                    copying.assert_not_called()

            rejected("--records-dir", str(work))
            rejected("--qa-dir", str(work), "--force", "--dry-run")
            alias = shared / "handoff.md"
            alias.hardlink_to(index)
            rejected("--records-dir", str(shared), "--force")
            alias.unlink()
            alias.write_text(json.dumps(json.loads(index.read_bytes()), indent=2))
            rejected("--script-dir", str(shared))
            alias.write_text(json.dumps({"episode_id": "case", "qa": {"feedback_sources": []}}))
            rejected("--records-dir", str(shared))
            disguised = alias.rename(shared / "extra.bin")
            disguised.write_bytes(b" " * 8192 + index.read_bytes())
            rejected("--publish-copy", str(disguised))
            disguised.unlink()
            code, result = _run_cli(stage + ["--records-dir", str(shared)])
            self.assertEqual(code, 0, result)
            bundle = Path(result["destination_dir"])
            self.assertEqual({p.name for p in (bundle / "materials/records").iterdir()},
                             {"episode.json", "topic-anchor.json", "summary.md"})
            self.assertEqual(_run_cli(["approve", *base, "--dry-run"])[0], 0)

            # A previously staged leak can have a consistent inventory and perfectly valid QA.
            leaked = bundle / "materials/records/old-summary.md"
            leaked.write_bytes(index.read_bytes())
            dj, dm = (bundle / name for name in deliver.MANIFEST_FILENAMES["delivery_manifest"])
            manifest = json.loads(dj.read_bytes())
            manifest["materials"]["records"].append(dict(rel_path=leaked.relative_to(bundle).as_posix(),
                bytes=leaked.stat().st_size, sha256=deliver.sha256_file(leaked)))
            dj.write_text(json.dumps(manifest), encoding="utf8")
            dm.write_bytes(deliver.render_delivery_manifest_md(manifest).encode("utf8"))
            for args in (["approve", *base, "--force", "--dry-run"],
                         ["archive", *base, "--source", "review-pending", "--allow-skip-review",
                          *ARCHIVE_EVIDENCE, "--force", "--dry-run"], ["inspect", *base]):
                code, result = _run_cli(args)
                self.assertNotEqual(code, 0, result)
                self.assertIn("Private or unverified delivery record", str(result))
                self.assertNotIn("private marker", str(result))
                self.assertNotIn("old-summary.md", str(result))

    def test_local_sources_are_never_a_palette_exception(self):
        import copy
        import sys
        import check_episode
        from stage_fixture import technical_packet
        from environment_fixture import native_fixture
        from tests.test_check_episode import PROJECT, paper

        def packet(path, prior):
            path.mkdir()
            (path / "topic-anchor.json").write_bytes((PROJECT / "examples/blue-sky/topic-anchor.json").read_bytes())
            plan = copy.deepcopy(paper)
            native_fixture(plan, path)
            return technical_packet(path, plan, check_episode, three_shots=True, prior=prior)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "work"
            data = packet(root, False)
            old = packet(root / "prior", True)
            prior = root / "prior" / "episode.json"
            prior.write_text(json.dumps(old))
            ep = root / "current.json"
            qa = data["qa"]
            ref = dict(file="prior/episode.json", sha256=deliver.sha256_file(prior))
            qa["gates"]["G5"]["local_recheck"] = dict(
                prior=ref, media_sha256=qa["reviewed_sha256"]["video"], change_scope="local",
                lanes=["expression"], dependencies=[], context_evidence="Last shot rim finish only.",
                unchanged_explanation="The marked contact and direction remain identical.")
            for key in ("visual_frames", "expression_review"):
                qa[key]["viewing"].update(method="scoped_recheck", ranges=[[.6, 1]])
            for view in (qa["explanation_review"]["viewing"], qa["audio"]["listening"]["headphones"]):
                view.update(method="unchanged_reuse", ranges=[], watched=False, heard=False,
                            actual_viewed=False, actually_heard=False)
            ep.write_text(json.dumps(data))
            reports = root / "qa"
            reports.mkdir()
            report = reports / "delivery.json"
            argv = ["check_episode.py", str(ep), "--stage", "delivery", "--report", str(report)]
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(check_episode.main(), 0)

            base = ["--archive-root", str(Path(tmp) / "out"), "--slug", "fixture"]
            stage = ["stage", *base, "--master", str(root / "master.mp4"), "--episode-json", str(ep),
                     "--qa-dir", str(reports), "--yes"]
            light = ["--cover", str(root / "l.png")]
            self._cover_receipt({"qa_dir": reports, "cover43": root / "l.png"}, palette="daylight_terracotta")
            candidate = ["--target", "release-candidate", "--force", "--dry-run"]
            approve = ["approve", *base, "--dry-run"]
            # An approved palette cannot authorize the inherited packet, its directory or a copy.
            alias_dir = root / "separate"
            alias_dir.mkdir()
            alias = alias_dir / "summary.md"
            alias.write_bytes(prior.read_bytes())
            for role, folder in (("--records-dir", prior.parent), ("--script-dir", prior.parent),
                                 ("--records-dir", alias_dir), ("--audio-dir", prior.parent)):
                with self.subTest(role=role, folder=folder), mock.patch.object(deliver, "copy_file_verified") as copy_file:
                    code, result = _run_cli(stage + light + [role, str(folder), "--force"])
                    self.assertEqual(code, 2, result)
                    self.assertIn("Private or unverified delivery record", result["message"])
                    copy_file.assert_not_called()
            self.assertEqual(_run_cli(stage + ["--dry-run"])[1]["gate_status"], "local_checks_pass")
            code, result = _run_cli(stage + light)
            self.assertEqual(code, 0, result)
            bundle = Path(result["destination_dir"])
            self.assertFalse(any(p.name in ("script.txt", "episode.json") for p in bundle.rglob("*")))
            self.assertEqual(_run_cli(approve)[0], 2)
            self.assertEqual(_run_cli(approve + ["--force"])[0], 0)
            self.assertEqual(_run_cli(stage + light + candidate)[0], 0)

            # Historical drafts cannot prove why they were blocked. Keep the manifest pair consistent.
            dj, dm = (bundle / name for name in deliver.MANIFEST_FILENAMES["delivery_manifest"])
            manifest = json.loads(dj.read_bytes())
            summary = manifest["qa_summary"]
            self.assertIsNone(summary["creator_override"])
            self.assertEqual(summary["gate_status"], "blocked")
            pending = summary.pop("pending_override")
            self.assertEqual([s["scope"] for s in pending["scopes"]], ["light_cover_palette"])
            for message in ("pending creator exception", "local source check"):
                if message == "local source check":
                    manifest["videos"]["masters"][0].pop("local_source_sha256")
                dj.write_text(json.dumps(manifest), encoding="utf8")
                dm.write_bytes(deliver.render_delivery_manifest_md(manifest).encode("utf8"))
                code, result = _run_cli(approve + ["--force"])
                self.assertEqual(code, 2, result)
                self.assertIn(message, result["message"])

            # Both pending and release must stop before copying, even with explicit palette consent.
            script = prior.parent / "script.txt"
            original = script.read_bytes()
            script.unlink()
            for cause in ("script", "full primary explanation evidence incomplete"):
                if cause != "script":
                    script.write_bytes(original)
                    old["qa"]["visual_frames"]["process_steps"] = []
                    prior.write_text(json.dumps(old))
                    ref["sha256"] = deliver.sha256_file(prior)
                    ep.write_text(json.dumps(data))
                    forged = json.loads(report.read_bytes())
                    forged["episode"]["sha256"] = deliver.sha256_file(ep)
                    report.write_text(json.dumps(forged))
                for options in (["--replace"], [*light, "--replace", "--force"], light + candidate):
                    with self.subTest(cause=cause, options=options):
                        code, result = _run_cli(stage + options)
                        self.assertEqual(code, 2, result)
                        self.assertIn("Current G5 local reuse blocked", result["message"])
                        self.assertIn(cause, result["message"])

    def test_pending_qa_cannot_promote_or_archive_even_with_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            files = self._seed_workspace(root / "work", "pending")
            base = ["--archive-root", str(root), "--slug", "pending", "--yes"]
            args = ["stage", *base, "--episode-json", str(files["ep_json"]),
                    "--master", str(files["master"]), "--qa-dir", str(files["qa_dir"])]
            self.assertEqual(_run_cli(args)[0], 0)
            self.assertEqual(_run_cli(["approve", *base, "--force"])[0], 2)
            self.assertEqual(_run_cli(["archive", *base, *ARCHIVE_EVIDENCE, "--source", "review-pending",
                                       "--allow-skip-review", "--force"])[0], 2)

    def test_release_candidate_blocks_failed_g5_and_light_cover_palette(self):
        slug = "20261210-rc-gate"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp); archive_root = base / "nas"; files = self._seed_workspace(base / "work", slug)
            (files["qa_dir"] / "g5-fail.json").write_text(json.dumps(self._receipt(files["ep_json"], result="blocked", exit_code=1)), encoding="utf-8")
            cmd = ["stage", "--archive-root", str(archive_root), "--slug", slug, "--target", "release-candidate",
                   "--master", str(files["master"]), "--qa-dir", str(files["qa_dir"]),
                   "--cover", str(files["cover34"]), "--episode-json", str(files["ep_json"]), "--yes"]
            self.assertEqual(_run_cli(cmd)[0], 2)
            (files["qa_dir"] / "g5-fail.json").unlink()
            self._write_receipt(files); self._cover_receipt(files, "3_4", palette="daylight_terracotta")
            self.assertEqual(_run_cli(cmd)[0], 2)
            self._cover_receipt(files, "3_4")
            self.assertEqual(_run_cli(cmd)[0], 0)

    def test_release_candidate_blocks_silent_non_clone_mandarin_voice(self):
        slug = "20261212-voice-gate"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp); archive_root = base / "nas"; work = base / "work"
            files = self._seed_workspace(work, slug)
            edge_gen = files["qa_dir"] / "tts-edge.json"
            edge_gen.write_text(json.dumps({"schema_version": 1, "status": "generated", "provider": "Microsoft Edge",
                "backend": "edge-tts", "model_id": "edge-tts", "voice": {"speaker": "zh-CN-YunxiNeural", "language": "Chinese"}}), encoding="utf-8")
            audio, script = work / "voice.wav", work / "script.txt"
            audio.write_bytes(b"SYNTH"); script.write_bytes(b"Script")
            ep_data = json.loads(files["ep_json"].read_text(encoding="utf-8"))
            ep_data["assets"] = [{"id": "VOICE", "kind": "audio", "file": audio.name, "sha256": deliver.sha256_file(audio)}]
            ep_data["narration"] = {"asset_id": "VOICE", "audio_sha256": deliver.sha256_file(audio),
                "script_file": script.name, "script_sha256": deliver.sha256_file(script),
                "language": "zh-CN", "status": "ready", "voice_type": "synthetic",
                "execution": {"status": "confirmed", "mode": "service", "location": "edge-tts", "confirmation_reference": "default"},
                "generation_record": {"file": "qa/tts-edge.json", "sha256": deliver.sha256_file(edge_gen)}}
            files["ep_json"].write_text(json.dumps(ep_data, ensure_ascii=False), encoding="utf-8")
            self._write_receipt(files)
            rc, res = _run_cli(["stage", "--archive-root", str(archive_root), "--slug", slug, "--target", "release-candidate",
                                "--master", str(files["master"]), "--qa-dir", str(files["qa_dir"]),
                                "--episode-json", str(files["ep_json"]), "--yes"])
            self.assertEqual(rc, 2)
            self.assertIn("non-clone voice", res["message"])

    def test_video_storage_three_tier_layout_and_root_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve(); ep_dir = base / "ep"; ep_dir.mkdir()
            nas = base / "nas"; nas.mkdir()
            cfg = nas / "video-storage.local.json"
            cfg.write_text(json.dumps({"archive_root": str(nas)}), encoding="utf-8")
            payload = b"REVIEWED-FINAL-MP4-BYTES"
            digest = hashlib.sha256(payload).hexdigest()
            data = {"deliverables": {"video": "final.mp4"}, "qa": {"reviewed_sha256": {"video": digest}}}
            for tier in ("review-pending", "release-candidate", "archive"):
                nested = nas / tier / "20261206-demo" / "final.mp4"
                nested.parent.mkdir(parents=True, exist_ok=True); nested.write_bytes(payload)
                self.assertEqual(video_storage.bind_stored_video(data, ep_dir, nested, config=cfg).sha256, digest)
            too_deep = nas / "archive" / "20261206-demo" / "sub" / "final.mp4"
            too_deep.parent.mkdir(parents=True, exist_ok=True); too_deep.write_bytes(payload)
            with self.assertRaisesRegex(ValueError, "configured release-candidate or archive"):
                video_storage.bind_stored_video(data, ep_dir, too_deep, config=cfg)

    def test_all_four_manifest_templates_valid_and_free_of_private_paths(self):
        private_re = re.compile(r"(?:[A-Za-z]:[/\\]|\\\\[A-Za-z0-9_.-]+\\)")
        manifests_dir = ROOT / "assets" / "manifests"
        for j_name, m_name, m_type in (
            ("topic-decision.template.json", "topic-decision.template.md", "topic_decision"),
            ("delivery-manifest.template.json", "delivery-manifest.template.md", "delivery_manifest"),
            ("publish-manifest.template.json", "publish-manifest.template.md", "publish_manifest"),
            ("archive-manifest.template.json", "archive-manifest.template.md", "archive_manifest"),
        ):
            j_text = (manifests_dir / j_name).read_text(encoding="utf-8")
            m_text = (manifests_dir / m_name).read_text(encoding="utf-8")
            self.assertEqual(json.loads(j_text)["manifest_type"], m_type)
            self.assertIsNone(private_re.search(j_text))
            self.assertIsNone(private_re.search(m_text))


if __name__ == "__main__":
    unittest.main()
