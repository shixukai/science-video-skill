"""Offline checks for spoken-action clarity from planning through synthesis."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from google_flow_audit import _check_speech_and_holds
from narration_wording import narration_wording_issue
from opening_hook import check_hook_plan, load_policy
from presentation_checks import caption_body, validate_text_plan
from stage_checks import Checks
import synthesize_edge_tts as edge
import synthesize_indextts2 as index_tts
import synthesize_qwen3_clone as qwen


class SpokenActionTests(unittest.TestCase):
    def test_missing_action_and_callbacks(self):
        for text in ("人都停了，手机上的步数怎么还在涨？", "已经走完了。所以人停了，数字还在变。",
                     "人 都 已 经 停 了！", "“人早就停了。”", "人\u200b都<停|ting2>了，",
                     "脚步声消失了。\n人都\n停了\n步数还在增加", "人停了手机怎么还在计步？"):
            with self.subTest(text=text):
                self.assertIn("ambiguous_spoken_action", narration_wording_issue(text))

    def test_preserve_clear_actions_and_distinct_subjects(self):
        for text in ("我已经停下脚步了，手机上怎么又多了两步？", "脚步都停了。",
                     "走到饮水机，我停下来接了杯水。", "人都停下了脚步。", "人都停了下来。",
                     "车停了，车轮也停了。", "行人停在路边。", "机器人停了，电机还在转。",
                     "人都停了车才进门。", "秒表停了。", "人都停了两秒才起跑。", "I stopped walking."):
            with self.subTest(text=text):
                self.assertIsNone(narration_wording_issue(text))

    def test_opening_and_second_sentence(self):
        for first, second in (("人都停了，", "数字还在变。"), ("看手机。", "人停了，数字才变。")):
            errors = check_hook_plan({"hook": {"first_line": first}, "voiceover": first + second}, load_policy())
            self.assertTrue(any("ambiguous_spoken_action" in error for error in errors))

    def test_master_even_when_shot_text_matches(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder)/"speech.txt"
            script.write_text("刚走完十步。所以人停了，步数还在涨。", encoding="utf-8")
            check = Checks({"shots": [{"shotbook": {"narration_exact_text": script.read_text(encoding="utf-8")}}]}, folder)
            check.narration_sequence(script)
            self.assertEqual(len(check.errors), 1)
            self.assertIn("ambiguous_spoken_action", check.errors[0])

    def test_caption_breaks_and_off_media_notes(self):
        source = "1\n00:00:00,000 --> 00:00:00,700\n人都\n\n2\n00:00:00,700 --> 00:00:01,200\n停了\n"
        words = caption_body(source, ".srt").splitlines()
        for surface in ("caption", "voiceover"):
            items = [dict(id=str(number), surface=surface, text=word, necessity="人都停了，原稿有歧义。")
                     for number, word in enumerate(words)]
            for last, expected in (("停了", True), ("停下脚步了", False)):
                items[-1]["text"] = last
                checks = Checks({"presentation_text": {"items": items}}, Path.cwd())
                validate_text_plan(checks)
                self.assertEqual(any("ambiguous_spoken_action" in error for error in checks.errors), expected)

    def test_flow_checks_captions_even_with_clear_narration(self):
        flags = []
        _check_speech_and_holds("zh", {"narration": {"text": "我停下了脚步。"}},
                                [{"text": "人都停了，数字还在变。", "start_s": 0, "end_s": 2}], 2, {}, flags)
        self.assertTrue(any("ambiguous_spoken_action" in flag.get("reasons", []) for flag in flags))

    def test_adapters_stop_before_inference_or_upload(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root/"speech.txt"
            script.write_text("以下是测试句子。人都停了，步数还在变。", encoding="utf-8")
            options = dict(text_file=script, output_wav=root/"voice.wav", record_path=root/"record.json")
            for adapter, function in ((index_tts, index_tts.synthesize_indextts2), (qwen, qwen.synthesize_qwen3_clone)):
                with self.subTest(adapter=adapter.__name__), patch.object(adapter, "load_profile_defaults",
                        side_effect=AssertionError("Must reject before model setup")):
                    with self.assertRaisesRegex(index_tts.SynthesisError, "ambiguous_spoken_action") as caught:
                        function(**options)
                    self.assertNotIn("以下是测试句子", str(caught.exception))
            with patch.object(edge.asyncio, "run", side_effect=AssertionError("No network")):
                with self.assertRaisesRegex(ValueError, "ambiguous_spoken_action"):
                    edge.synthesize_edge(**options, allow_chinese_fallback=True, confirmation_reference="fixture only")
            self.assertEqual(list(root.iterdir()), [script])


if __name__ == "__main__":
    unittest.main()
