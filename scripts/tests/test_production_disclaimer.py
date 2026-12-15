"""Offline speech, reuse and presentation regressions, not actual media review."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import colab_cli
import compose_cover
import feed_package
import gemini_api_cli
import google_flow_audit as flow
from narration_wording import production_disclaimer_issue
from presentation_checks import caption_body, prohibited_cue, validate_text_plan
from stage_checks import Checks, file_digest, validate_ready_voice_source
import story_gate
from tests_story_fixture import fixture


class ProductionDisclaimerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.script = self.root / "text.txt"
        self.parts = ["这是杠杆原理示意。", "并非实物结构。"]
        self.script.write_text("\n".join(self.parts), encoding="utf-8")

    def test_screen_uses_spoken_words_not_isolated_terms(self):
        for line in ("".join(self.parts), "這是機構示意，並非實機的內部結構。",
                     "这里只是传动示意，\n不<是|shi4>实\u200b际构造。", "本动画仅供参考。",
                     "这只是一个简化模型，并不代表真实的内部结构。", "为了方便理解，我们简化了结构。",
                     "这是原理示意图，不是实物构造。", "这里用动画示意一下，并不是实际结构。",
                     "这是结构的简化示意，并不是真实部件。", "This is a schematic, not the actual mechanism.",
                     "This animation does not depict the actual structure.",
                     "The animation does not show the actual mechanism.",
                     "This is a schematic rather than the actual structure."):
            with self.subTest(line=line):
                self.assertIn("production_disclaimer", production_disclaimer_issue(line))
        for line in ("根据报告，位置是估计值。", "这是实物。", "原理示意图", "他只是示意小朋友站稳。",
                     "分子模型并非实物大小。", "动画并非实际结构发生变化的证据。", "图中的线表示速度。",
                     "公开资料没有说明内部构造。", "AI 生成，非实拍。", "并非按比例绘制。",
                     "这个模型仅适用于低速运动。", "The model cannot predict the exact value."):
            with self.subTest(line=line):
                self.assertIsNone(production_disclaimer_issue(line))

    def test_even_a_matching_old_story_review_blocks_before_work(self):
        with patch.object(story_gate, "production_disclaimer_issue", return_value=None):
            fixture(self.script)  # Simulate a byte-matched review under the previous rules.
        review = story_gate.review_path(self.script)
        original = review.read_bytes()
        with self.assertRaisesRegex(ValueError, "production_disclaimer"):
            story_gate.require(self.script)
        runner = Mock()
        args = SimpleNamespace(story_script=str(self.script), script_file=str(self.script),
                               text=[], dry_run=False, receipt=None)
        for cmd in (gemini_api_cli.cmd_tts, gemini_api_cli.cmd_image, gemini_api_cli.cmd_video):
            with self.subTest(cmd=cmd.__name__), self.assertRaisesRegex(ValueError, "production_disclaimer"):
                cmd(args, runner=runner)
        args = SimpleNamespace(story_script=str(self.script), session="offline", cpu=True, upload=[], download=[])
        with patch.object(colab_cli, "resolve_transport") as transport:
            self.assertEqual(colab_cli.cmd_run_ephemeral(args, runner=runner), 2)
            transport.assert_not_called()
        runner.assert_not_called()
        self.assertEqual(review.read_bytes(), original)

    def test_stop_before_voice_engine_or_upload(self):
        import synthesize_edge_tts as edge
        import synthesize_indextts2 as index_tts
        import synthesize_qwen3_clone as qwen
        options = dict(text_file=self.script, output_wav=self.root/"voice.wav", record_path=self.root/"record.json")
        for adapter, synth in ((index_tts, index_tts.synthesize_indextts2), (qwen, qwen.synthesize_qwen3_clone)):
            with self.subTest(adapter=adapter.__name__), patch.object(adapter, "load_profile_defaults") as setup:
                with self.assertRaisesRegex(index_tts.SynthesisError, "production_disclaimer"):
                    synth(**options)
                setup.assert_not_called()
        with patch.object(edge.asyncio, "run") as network:
            with self.assertRaisesRegex(ValueError, "production_disclaimer"):
                edge.synthesize_edge(**options, allow_chinese_fallback=True, confirmation_reference="fixture only")
            network.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [self.script])

    def test_actual_ready_track_must_match_accepted_script_too(self):
        audio = self.root / "synthetic.wav"
        audio.write_bytes(b"offline fixture; not a real audio take")
        self.script.write_text("支点离手越远，力臂就越长。", encoding="utf-8")
        pair = dict(script_sha256=file_digest(self.script), audio_sha256=file_digest(audio))
        reuse = dict(status="previously_accepted", reference="synthetic fixture only", **pair)
        voice = dict(status="ready", language="zh", voice_type="synthetic", disclosure="AI generated",
                     script_file=self.script.name, asset_id="voice", reuse_record=reuse, **pair)
        asset = dict(id="voice", kind="audio", file=audio.name, sha256=pair["audio_sha256"])

        def errors():
            checks = Checks(dict(narration=voice, assets=[asset]), self.root)
            with patch.object(checks, "duration", return_value=1):
                validate_ready_voice_source(checks)
            return checks.errors

        self.assertEqual(errors(), [])
        self.script.write_text("支点位置改变了力臂。", encoding="utf-8")
        voice["script_sha256"] = file_digest(self.script)
        self.assertIn("script_sha256", " ".join(errors()))
        reuse.pop("script_sha256")
        self.assertIn("script_sha256", " ".join(errors()))
        self.script.write_text("".join(self.parts), encoding="utf-8")
        reuse["script_sha256"] = voice["script_sha256"] = file_digest(self.script)
        self.assertIn("production_disclaimer", " ".join(errors()))
        voice["status"] = "pending"
        self.assertEqual(errors(), [])

    def test_public_copy_cannot_hide_in_another_surface_or_purpose(self):
        for surface in ("voiceover", "caption", "frame", "cover"):
            items = [dict(id=str(i), surface=surface, text=part, purposes=["scientific_condition"])
                     for i, part in enumerate(self.parts)]
            checks = Checks({"presentation_text": {"items": items}}, self.root)
            validate_text_plan(checks)
            self.assertIn(surface + " production_disclaimer", " ".join(checks.errors))
            self.assertTrue(prohibited_cue(dict(items[0], text="".join(self.parts)), {}))
        checks = Checks({"shots": [{"shotbook": {"narration_exact_text": part}} for part in self.parts]}, self.root)
        validate_text_plan(checks)
        self.assertIn("planned copy production_disclaimer", " ".join(checks.errors))
        with self.assertRaisesRegex(ValueError, "production_disclaimer"):
            compose_cover.parse_lines("杠杆", "\n".join(self.parts))
        with self.assertRaisesRegex(ValueError, "production_disclaimer"):
            feed_package.Renderer.check_header(SimpleNamespace(policy={"header": {}}), "杠杆", self.parts)
        checks = Checks({"shots": [{"prompt": self.parts}], "qa": {"rejected": self.parts}}, self.root)
        validate_text_plan(checks)
        self.assertNotIn("production_disclaimer", " ".join(checks.errors))

    def test_caption_body_not_timing_even_when_master_empty(self):
        path = self.root / "words.srt"
        source = ("1\n00:00:00,000 --> 00:00:00,700\n这是<b>原理示意</b>。\n\n"
                  "2\n00:00:00,700 --> 00:00:01,200\n并非实际结构。\n")
        path.write_text(source, encoding="utf-8")
        self.assertIn("production_disclaimer", production_disclaimer_issue(caption_body(source, ".srt")))
        with self.assertRaisesRegex(ValueError, "production_disclaimer"):
            feed_package.parse_captions(path)
        self.script.write_bytes(b"")
        episode = {"_dir": self.root, "narration": {"script_file": self.script.name}}
        for edition, cues in (("zh", flow.parse_srt(path)),
                              ("en", [dict(text="This diagram is for illustration only.", start_s=0, end_s=1)])):
            flags = []
            flow._check_speech_and_holds(edition, episode, cues, 2, {}, flags)
            reasons = [r for flag in flags for r in flag.get("reasons", [])]
            self.assertIn("production_disclaimer", reasons)
            self.assertNotIn("ambiguous_spoken_action", reasons)
