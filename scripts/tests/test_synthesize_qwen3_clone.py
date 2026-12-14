"""Offline unit tests for scripts/synthesize_qwen3_clone.py (#5 recovered Qwen3-TTS-Base adapter)."""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import synthesize_indextts2 as idx_adapter
import synthesize_qwen3_clone as q3_adapter


def _write_sine_wav(path: Path, duration_s: float = 0.8, rate: int = 24000, freq: float = 180.0) -> None:
    import struct

    path.parent.mkdir(parents=True, exist_ok=True)
    nframes = int(round(duration_s * rate))
    frames = bytearray()
    for i in range(nframes):
        val = int(round(0.2 * math.sin(2 * math.pi * freq * i / rate) * 32767))
        frames.extend(struct.pack("<h", val))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(frames))


def _create_fake_model_dir(model_dir: Path) -> Path:
    model_dir.mkdir(parents=True, exist_ok=True)
    (model_dir / "config.json").write_text('{"model_type": "qwen3_tts"}\n', encoding="utf-8")
    (model_dir / "model.safetensors").write_bytes(b"fake-qwen3-weights")
    tok = model_dir / "speech_tokenizer"
    tok.mkdir(exist_ok=True)
    (tok / "config.json").write_text("{}\n", encoding="utf-8")
    return model_dir


class SynthesizeQwen3CloneTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.model_dir = _create_fake_model_dir(self.root / "Qwen3-TTS-12Hz-1.7B-Base")
        self.ref_prompt = self.root / "recovered-12s.wav"
        _write_sine_wav(self.ref_prompt, duration_s=1.2, rate=48000)
        self.ref_text = "往耳朵里放声音，怎么反而更安静？"
        self.script = self.root / "script.zh.txt"
        self.script.write_text(
            "按理说铅芯这么细，一写字就会缩回去。\n\n"
            "可笔尖里其实藏着三瓣<黄铜|HUANG2 TONG2>小夹爪。\n",
            encoding="utf-8",
            newline="\n",
        )
        from tests_story_fixture import fixture
        fixture(self.script)
        self.out_wav = self.root / "ep" / "raw-voice.wav"
        self.rec_json = self.root / "ep" / "raw-voice.generation.json"
        self.srt_out = self.root / "ep" / "captions.zh.srt"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_profile_defaults_match_qwen3_base_clone_settings(self) -> None:
        defaults = q3_adapter.load_profile_defaults(q3_adapter.DEFAULT_PROFILE)
        self.assertEqual(defaults["model_id"], "Qwen/Qwen3-TTS-12Hz-1.7B-Base")
        self.assertEqual(defaults["voice_preset_id"], "mandarin-qwen3-base-clone-polished-v1")
        self.assertEqual(defaults["speaker"], "user_clone")
        self.assertEqual(defaults["device_map"], "cuda:0")
        self.assertEqual(defaults["dtype"], "bfloat16")
        self.assertTrue(defaults["local_files_only"])
        self.assertEqual(defaults["speech_polish_preset"], "mandarin-clone-polish-v1")

    def test_check_only_preflight_reports_ready_and_missing_items(self) -> None:
        baseline_file = self.root / "voice-baseline-q3.json"
        baseline_payload = {
            "schema_version": 1,
            "preset_id": "mandarin-qwen3-base-clone-polished-v1",
            "provider": "Qwen3-TTS",
            "backend": "local_qwen3_tts_clone",
            "execution": {
                "status": "confirmed",
                "mode": "local_project",
                "location": str(self.model_dir),
                "confirmation_reference": "recovered #5 Option 3",
            },
            "voice": {
                "speaker": "user_clone",
                "language": "Chinese",
                "reference_prompt": {
                    "file": str(self.ref_prompt),
                    "sha256": q3_adapter.sha256_file(self.ref_prompt),
                    "ref_text": self.ref_text,
                },
            },
        }
        baseline_file.write_text(json.dumps(baseline_payload, ensure_ascii=False), encoding="utf-8")

        res_ok = q3_adapter.check_qwen3_clone_readiness(baseline_path=baseline_file)
        self.assertEqual(res_ok["status"], "ready")
        self.assertEqual(res_ok["missing"], [])
        self.assertEqual(q3_adapter.main(["--check-only", "--baseline", str(baseline_file)]), 0)

        # Missing ref_text blocks readiness
        bad_base = json.loads(json.dumps(baseline_payload))
        bad_base["voice"]["reference_prompt"].pop("ref_text")
        bad_base_file = self.root / "voice-baseline-notext.json"
        bad_base_file.write_text(json.dumps(bad_base), encoding="utf-8")
        res_notext = q3_adapter.check_qwen3_clone_readiness(baseline_path=bad_base_file)
        self.assertEqual(res_notext["status"], "missing")
        self.assertTrue(any("reference_text_missing" in m for m in res_notext["missing"]))

        # Missing weights & prompt trigger exit 1
        (self.model_dir / "model.safetensors").unlink()
        self.ref_prompt.unlink()
        res_missing = q3_adapter.check_qwen3_clone_readiness(baseline_path=baseline_file)
        self.assertEqual(res_missing["status"], "missing")
        self.assertTrue(any("model_dir_missing" in m for m in res_missing["missing"]))
        self.assertTrue(any("reference_prompt_missing" in m for m in res_missing["missing"]))
        self.assertEqual(q3_adapter.main(["--check-only", "--baseline", str(baseline_file)]), 1)

    def test_synthesize_qwen3_clone_locks_prompt_guards_cadence_and_writes_record(self) -> None:
        baseline_file = self.root / "voice-baseline-q3.json"
        baseline_payload = {
            "schema_version": 1,
            "preset_id": "mandarin-qwen3-base-clone-polished-v1",
            "provider": "Qwen3-TTS",
            "backend": "local_qwen3_tts_clone",
            "execution": {
                "status": "confirmed",
                "mode": "local_project",
                "location": str(self.model_dir),
                "confirmation_reference": "recovered #5 Option 3",
            },
            "voice": {
                "speaker": "user_clone",
                "language": "Chinese",
                "reference_prompt": {
                    "file": str(self.ref_prompt),
                    "sha256": q3_adapter.sha256_file(self.ref_prompt),
                    "ref_text": self.ref_text,
                },
            },
            "load_parameters": {"device_map": "cuda:0", "dtype": "bfloat16", "attn_implementation": "eager", "local_files_only": True},
            "generation_params": {"language": "Chinese", "paragraph_silence_s": 0.55, "interval_silence": 220, "target_cps": 4.4, "min_cps": 3.2, "max_cps": 5.8, "max_takes": 3},
        }
        baseline_file.write_text(json.dumps(baseline_payload, ensure_ascii=False), encoding="utf-8")

        prompt_calls: list[dict] = []
        gen_calls: list[dict] = []
        from_pretrained_calls: list[tuple] = []

        def _tone(dur_s: float, sr: int = 24000) -> list[float]:
            n = int(round(dur_s * sr))
            return [0.2 * math.sin(2 * math.pi * 160.0 * i / sr) for i in range(n)]

        class FakeQwen3TTSModel:
            @classmethod
            def from_pretrained(cls, path, **kwargs):
                from_pretrained_calls.append((path, kwargs))
                return cls()

            def create_voice_clone_prompt(self, **kwargs):
                prompt_calls.append(kwargs)
                return {"locked_prompt": True}

            def generate_voice_clone(self, **kwargs):
                gen_calls.append(kwargs)
                # Paragraph 1 (15 Hanzi -> ~3.4 s @ 4.4 cps): take 1 abnormally slow (8.0s), take 2 clean (3.4s)
                idx = len(gen_calls)
                if idx == 1:
                    return [_tone(8.0)], 24000
                return [_tone(3.4)], 24000

        with mock.patch.object(q3_adapter, "load_qwen3_tts_model_class", return_value=FakeQwen3TTSModel):
            rec = q3_adapter.synthesize_qwen3_clone(
                text_file=self.script,
                output_wav=self.out_wav,
                record_path=self.rec_json,
                baseline_path=baseline_file,
                srt_out=self.srt_out,
            )

        self.assertEqual(len(from_pretrained_calls), 1)
        self.assertEqual(len(prompt_calls), 1)
        self.assertEqual(prompt_calls[0]["ref_text"], self.ref_text)
        # Paragraph 1 took 2 takes (8.0s rejected by cadence guard -> 3.4s accepted), Paragraph 2 took 1 take
        self.assertEqual(len(gen_calls), 3)
        self.assertNotIn("HUANG2", gen_calls[2]["text"])
        self.assertIn("黄铜小夹爪", gen_calls[2]["text"])

        self.assertEqual(rec["provider"], "Qwen3-TTS")
        self.assertEqual(rec["backend"], "local_qwen3_tts_clone")
        self.assertEqual(rec["voice"]["speaker"], "user_clone")
        self.assertEqual(rec["voice"]["reference_prompt_sha256"], q3_adapter.sha256_file(self.ref_prompt))
        self.assertEqual(rec["voice"]["reference_text_sha256"], hashlib.sha256(self.ref_text.encode("utf-8")).hexdigest())
        self.assertEqual(rec["input"]["sha256"], hashlib.sha256(self.script.read_bytes()).hexdigest())
        self.assertEqual(rec["output"]["sha256"], q3_adapter.sha256_file(self.out_wav))
        self.assertTrue(self.srt_out.is_file())
        srt_txt = self.srt_out.read_text(encoding="utf-8")
        self.assertIn("黄铜小夹爪", srt_txt)
        self.assertNotIn("HUANG2", srt_txt)

        info = idx_adapter.probe_wav_info(self.out_wav)
        # 3.4s + 0.55s + 3.4s ~= 7.35s
        self.assertAlmostEqual(info["duration_seconds"], 7.35, delta=0.25)

        # Must refuse overwriting existing outputs
        with self.assertRaises(FileExistsError):
            with mock.patch.object(q3_adapter, "load_qwen3_tts_model_class", return_value=FakeQwen3TTSModel):
                q3_adapter.synthesize_qwen3_clone(
                    text_file=self.script,
                    output_wav=self.out_wav,
                    record_path=self.rec_json,
                    baseline_path=baseline_file,
                )


if __name__ == "__main__":
    unittest.main()
