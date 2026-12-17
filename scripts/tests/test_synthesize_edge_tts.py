"""Offline unit tests for scripts/synthesize_edge_tts.py default voice adapter."""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import synthesize_edge_tts as edge_adapter

HAS_FFMPEG = bool(shutil.which("ffmpeg"))


class EdgeApprovalTests(unittest.TestCase):
    def test_cloud_approval_guard_precedes_stream_and_output_creation(self):
        from tests_story_fixture import fixture
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(edge_adapter, "_stream_edge_tts") as stream:
            script = Path(tmp) / "script.txt"
            out = Path(tmp) / "blocked"
            argv = ["--text-file", str(script), "--output", str(out / "raw.wav"), "--record", str(out / "gen.json")]
            for text, flags, ref in (
                ("A test 中文。", ["--language", "en"], "series default English"),
                ("中文。", ["--language", "English", "--allow-chinese-fallback"], "test-order:42"),
                ("A test.", ["--language", "en", "--voice", "zh-CN-YunxiNeural"], "series default English"),
                ("A test.", ["--language", "en"], " "),
                ("中文。", ["--allow-chinese-fallback"], "<approval>"),
                ("中文。", ["--allow-chinese-fallback"], "not_reviewed"),
                ("中文。", ["--allow-chinese-fallback"], "unknown"),
                ("中文。", ["--allow-chinese-fallback"], "ＰＥＮＤＩＮＧ"),
                ("中文。", ["--allow-chinese-fallback"], "not approved"),
                ("中文。", ["--allow-chinese-fallback"], "no approval"),
                ("中文。", ["--allow-chinese-fallback"], "未批准"),
                ("中文。", ["--allow-chinese-fallback"], "待批准"),
                ("中文。", ["--allow-chinese-fallback"], "gemini-api-cli explicit tts invocation"),
            ):
                with self.subTest(flags=flags, ref=ref), mock.patch("sys.stderr", io.StringIO()) as err:
                    script.write_text(text, encoding="utf-8")
                    fixture(script)
                    rc = edge_adapter.main([*argv, *flags, "--confirmation-reference", ref])
                    self.assertEqual(rc, 1)
                    self.assertRegex(err.getvalue(), "Chinese|Mandarin|confirmation-reference")
                    stream.assert_not_called()
                    self.assertFalse(out.exists())


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg unavailable")
class SynthesizeEdgeTtsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.sample_mp3 = self.root / "fixture.mp3"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=220:duration=1.2",
                "-c:a",
                "libmp3lame",
                str(self.sample_mp3),
            ],
            check=True,
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_profile_defaults_to_yunxi_plus4_and_writes_valid_record_and_srt(self) -> None:
        defaults = edge_adapter.load_profile_defaults(edge_adapter.DEFAULT_PROFILE)
        self.assertEqual(defaults["speaker"], "zh-CN-YunxiNeural")
        self.assertEqual(defaults["rate"], "+4%")

        script = self.root / "script.zh.txt"
        script.write_text("山坡的斜石上，稳稳停着几颗方方正正的粪粒。袋熊末端只是柔软圆环。\n", encoding="utf-8")
        from tests_story_fixture import fixture
        fixture(script)
        out_wav = self.root / "voice.zh.wav"
        rec_json = self.root / "voice.zh.generation.json"
        srt_out = self.root / "captions.zh.srt"

        async def fake_stream(text: str, voice: str, rate: str, pitch: str, volume: str, mp3_path: Path):
            self.assertEqual(voice, "zh-CN-YunxiNeural")
            self.assertEqual(rate, "+4%")
            mp3_path.write_bytes(self.sample_mp3.read_bytes())
            return [
                {"type": "SentenceBoundary", "offset_s": 0.05, "duration_s": 0.65, "text": "山坡的斜石上，稳稳停着几颗方方正正的粪粒。"},
                {"type": "SentenceBoundary", "offset_s": 0.75, "duration_s": 0.40, "text": "袋熊末端只是柔软圆环。"},
            ]

        with mock.patch.object(edge_adapter, "_stream_edge_tts", side_effect=fake_stream):
            rec = edge_adapter.synthesize_edge(
                text_file=script,
                output_wav=out_wav,
                record_path=rec_json,
                confirmation_reference="user explicit override ref #42",
                srt_out=srt_out,
                allow_chinese_fallback=True,
            )

        self.assertEqual(rec["provider"], "Microsoft Edge")
        self.assertEqual(rec["backend"], "edge-tts")
        self.assertEqual(rec["voice"]["speaker"], "zh-CN-YunxiNeural")
        self.assertEqual(rec["voice"]["rate"], "+4%")
        self.assertTrue(rec["voice_override"]["authorized_chinese_fallback"])
        self.assertTrue(out_wav.is_file() and out_wav.stat().st_size > 1000)
        self.assertTrue(srt_out.is_file() and "稳稳停着几颗方方正正的粪粒" in srt_out.read_text(encoding="utf-8"))

    def test_refuses_silent_chinese_fallback_and_allows_english_without_override(self) -> None:
        script_zh = self.root / "script_guard.zh.txt"
        script_zh.write_text("测试中文旁白。\n", encoding="utf-8")
        from tests_story_fixture import fixture
        fixture(script_zh)
        out_zh = self.root / "voice_guard.zh.wav"
        rec_zh = self.root / "voice_guard.zh.json"

        with self.assertRaises(ValueError) as ctx:
            edge_adapter.synthesize_edge(
                text_file=script_zh,
                output_wav=out_zh,
                record_path=rec_zh,
                confirmation_reference="user explicit override ref #42",
                language="Chinese",
            )
        self.assertIn("Refusing silent Chinese fallback", str(ctx.exception))

        with self.assertRaises(ValueError) as ctx_generic:
            edge_adapter.synthesize_edge(
                text_file=script_zh,
                output_wav=out_zh,
                record_path=rec_zh,
                confirmation_reference="series default v1.6.30",
                language="Chinese",
                allow_chinese_fallback=True,
            )
        self.assertIn("generic series default references cannot bypass", str(ctx_generic.exception))

        script_en = self.root / "script_ok.en.txt"
        script_en.write_text("Testing English voiceover.\n", encoding="utf-8")
        from tests_story_fixture import fixture
        fixture(script_en)
        out_en = self.root / "voice_ok.en.wav"
        rec_en = self.root / "voice_ok.en.json"

        async def fake_en(text: str, voice: str, rate: str, pitch: str, volume: str, mp3_path: Path):
            self.assertEqual(voice, "en-US-AndrewMultilingualNeural")
            mp3_path.write_bytes(self.sample_mp3.read_bytes())
            return [{"type": "SentenceBoundary", "offset_s": 0.05, "duration_s": 0.65, "text": "Testing English voiceover."}]

        with mock.patch.object(edge_adapter, "_stream_edge_tts", side_effect=fake_en):
            rec = edge_adapter.synthesize_edge(
                text_file=script_en,
                output_wav=out_en,
                record_path=rec_en,
                confirmation_reference="series default English",
                language="English",
            )
        self.assertEqual(rec["voice"]["speaker"], "en-US-AndrewMultilingualNeural")
        self.assertNotIn("voice_override", rec)

    def test_anti_spoiler_clause_splits_on_dashes_and_pivots_for_zh_and_en(self) -> None:
        zh_cues = edge_adapter._split_zh_clauses("按理说东西越冷越紧实——可冰块放进水里，却稳稳浮在上面。")
        self.assertEqual(zh_cues, ["按理说东西越冷越紧实", "可冰块放进水里", "却稳稳浮在上面"])

        en_dash = edge_adapter._split_en_clauses("By all rights, frozen water should sink — yet an ice cube bobs right back up.")
        self.assertEqual(en_dash, ["By all rights, frozen water should sink", "yet an ice cube bobs right back up."])

        en_pivot = edge_adapter._split_en_clauses("That seals the hole nicely, but it creates a brand new snag right away.")
        self.assertEqual(en_pivot, ["That seals the hole nicely,", "but it creates a brand new snag right away."])


if __name__ == "__main__":
    unittest.main()
