"""Merged core tests for voice mastering (loudness/clipping) and voice segment ordering/anti-swap."""
import copy
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
import wave

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent

_master_spec = importlib.util.spec_from_file_location("voice_master_under_test", SCRIPTS / "prepare_voice_master.py")
master = importlib.util.module_from_spec(_master_spec)
_master_spec.loader.exec_module(master)

_check_spec = importlib.util.spec_from_file_location("voice_segment_checks", SCRIPTS / "check_episode.py")
checks = importlib.util.module_from_spec(_check_spec)
_check_spec.loader.exec_module(checks)

FFMPEG = os.environ.get("VOICE_MASTER_TEST_FFMPEG") or shutil.which("ffmpeg")
FFPROBE = os.environ.get("VOICE_MASTER_TEST_FFPROBE") or (
    str(Path(FFMPEG).with_name("ffprobe" + Path(FFMPEG).suffix)) if FFMPEG else None)


def profile():
    return {"audio": {"mix_preset": {
        "id": "mandarin-continuous-master-v1",
        "narration_master": {"target_i_lufs": -18.0, "true_peak_ceiling_dbtp": -2.0,
                             "output_sample_rate_hz": 48000, "processing_mode": "whole_track_linear_gain"},
        "pitch_shift_semitones": 0, "speed_factor": 1, "per_shot_normalization": False,
        "optional_processors": {"equalizer": "bypass", "compressor": "bypass",
                                "denoiser": "bypass", "limiter": "bypass"}}}}


def write_wave(path, duration=4, channels=1, transient=False, silence=False):
    rate = 24000
    data = bytearray()
    for n in range(int(duration * rate)):
        value = 0 if silence else (0.006 if transient else 0.055) * math.sin(2 * math.pi * 220 * n / rate)
        if transient and int(rate * 2) <= n < int(rate * 2) + 4:
            value = 0.95 if n % 2 else -0.95
        for channel in range(channels):
            data.extend(struct.pack("<h", round(value * (1 if channel == 0 else 0.7) * 32767)))
    with wave.open(str(path), "wb") as output:
        output.setnchannels(channels)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes(data)


def float_wave(path):
    raw = path.read_bytes()
    offset = 12
    chunks = {}
    while offset + 8 <= len(raw):
        kind, size = struct.unpack_from("<4sI", raw, offset)
        chunks[kind] = raw[offset + 8:offset + 8 + size]
        offset += 8 + size + size % 2
    channels, rate = struct.unpack_from("<HI", chunks[b"fmt "], 2)
    values = struct.unpack("<" + "f" * (len(chunks[b"data"]) // 4), chunks[b"data"])
    return rate, channels, values


class VoiceMasterCoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get("VOICE_MASTER_TEST_TEMP"))
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.src = self.root / "source.wav"
        self.src.write_bytes(b"synthetic pending fixture")
        self.out = self.root / "audio" / "master.wav"
        self.rec = self.root / "records" / "master.json"
        self.profile = self.root / "profile.json"
        self.profile.write_text(json.dumps(profile()), encoding="utf-8")

    def test_gain_plan_quiet_transient_loud_and_nonfinite(self):
        q = master.gain_plan({"i_lufs": -25, "true_peak_dbtp": -15}, -18, -2)
        self.assertAlmostEqual(q["applied_gain_db"], 7)
        self.assertFalse(q["peak_limited"])
        t = master.gain_plan({"i_lufs": -30, "true_peak_dbtp": -1}, -18, -2)
        self.assertAlmostEqual(t["applied_gain_db"], -1.1)
        self.assertTrue(t["peak_limited"])
        loud = master.gain_plan({"i_lufs": -10, "true_peak_dbtp": -0.5}, -18, -2)
        self.assertAlmostEqual(loud["applied_gain_db"], -8)
        for bad in ("-inf", "nan", float("inf"), None):
            with self.assertRaises(master.VoiceMasterError):
                master.gain_plan({"i_lufs": bad, "true_peak_dbtp": -10}, -18, -2)

    def test_preset_validation_and_file_overwrite_escape_protection(self):
        item = profile(); item["audio"]["mix_preset"]["per_shot_normalization"] = True
        self.profile.write_text(json.dumps(item), encoding="utf-8")
        with self.assertRaises(master.VoiceMasterError):
            master.read_preset(self.profile)
        self.profile.write_text(json.dumps(profile()), encoding="utf-8")
        with self.assertRaises(master.VoiceMasterError):
            master.paths(self.root, self.src, self.root.parent / "escaped.wav", self.rec, self.profile)
        self.out.parent.mkdir(parents=True, exist_ok=True)
        self.out.write_bytes(b"existing")
        with self.assertRaises(master.VoiceMasterError):
            master.paths(self.root, self.src, self.out, self.rec, self.profile)

    def test_upstream_concat_hashes_bind_the_actual_source(self):
        left, right = self.root / "left.wav", self.root / "right.wav"
        left.write_bytes(b"left"); right.write_bytes(b"right")
        upstream = self.root / "concat.json"
        data = {"schema_version": 1, "status": "processed", "mode": "concatenate_full_segments",
                "sources": [{"segment_id": p.stem, "file": p.name, "sha256": master.sha256(p)} for p in (left, right)],
                "output": {"file": self.src.name, "sha256": master.sha256(self.src)},
                "steps": [{"tool": "fixture_concat", "version": "1", "parameters": {"fixture": True}}]}
        upstream.write_text(json.dumps(data), encoding="utf-8")
        res = master.read_upstream(upstream, self.root, self.src, master.sha256(self.src), self.out, self.rec, self.profile)
        self.assertEqual(res["file"], "concat.json")
        upstream.write_text(json.dumps(dict(data, revoked=True)),encoding="utf-8")
        with self.assertRaises(master.VoiceMasterError):
            master.read_upstream(upstream, self.root, self.src, master.sha256(self.src), self.out, self.rec, self.profile)
        data["output"]["sha256"] = "0" * 64
        upstream.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(master.VoiceMasterError):
            master.read_upstream(upstream, self.root, self.src, master.sha256(self.src), self.out, self.rec, self.profile)

    @unittest.skipUnless(FFMPEG and FFPROBE and Path(FFMPEG).is_file() and Path(FFPROBE).is_file(), "FFmpeg required")
    def test_one_gain_preserves_stereo_loudness_and_peak_ceiling(self):
        write_wave(self.src, channels=2)
        result = master.prepare(self.root, self.src, self.out, self.rec, self.profile, FFMPEG, FFPROBE)
        rate, channels, samples = float_wave(self.out)
        self.assertEqual((rate, channels), (48000, 2))
        self.assertAlmostEqual(result["measured_after"]["i_lufs"], -18, delta=0.2)
        self.assertLessEqual(result["measured_after"]["true_peak_dbtp"], -2)

    @unittest.skipUnless(FFMPEG and FFPROBE and Path(FFMPEG).is_file() and Path(FFPROBE).is_file(), "FFmpeg required")
    def test_transients_back_off_gain_and_silent_source_fails(self):
        write_wave(self.src, transient=True)
        result = master.prepare(self.root, self.src, self.out, self.rec, self.profile, FFMPEG, FFPROBE)
        self.assertTrue(result["gain"]["peak_limited"])
        self.assertLessEqual(result["measured_after"]["true_peak_dbtp"], -2)
        self.out.unlink(); self.rec.unlink()
        write_wave(self.src, silence=True)
        with self.assertRaises(master.VoiceMasterError):
            master.prepare(self.root, self.src, self.out, self.rec, self.profile, FFMPEG, FFPROBE)
        self.assertFalse(self.out.exists())

    @unittest.skipUnless(FFMPEG and FFPROBE and Path(FFMPEG).is_file() and Path(FFPROBE).is_file(), "FFmpeg required")
    def test_prepare_polish_processes_whole_track_without_echo(self):
        write_wave(self.src, duration=4, channels=1)
        result = master.prepare_polish(self.root, self.src, self.out, self.rec, master.DEFAULT_PROFILE, FFMPEG, FFPROBE)
        self.assertEqual(result["mode"], "whole_track_speech_polish")
        self.assertEqual(result["steps"][0]["parameters"]["echo"], "none")
        self.assertLessEqual(result["measured_after"]["true_peak_dbtp"], -2.0)


@unittest.skipUnless(shutil.which("ffprobe"), "ffprobe required")
class VoiceSegmentCoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="science-voice-segments-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.execution = {"status": "confirmed", "mode": "local_project", "location": "/fixture-only/qwen",
                          "confirmation_reference": "mock record"}
        (self.root / "reason.txt").write_text("Synthetic interface length limit.")
        (self.root / "listening.txt").write_text("Synthetic evidence fixture.")
        inputs = ["第一段解释。\n\n", "所以，第二段继续解释。\n"]
        (self.root / "script.txt").write_text("".join(inputs), encoding="utf-8")
        self.manifest = {
            "schema_version": 1, "mode": "ordered_full_segments",
            "reason": {"kind": "interface_limit", "note": "Mock limitation", "evidence": self.ref("reason.txt")},
            "script": self.ref("script.txt"), "segments": [],
        }
        self.generations = []
        for index, text in enumerate(inputs):
            name = f"segment-{index + 1}"
            (self.root / (name + ".txt")).write_text(text, encoding="utf-8")
            self.wav(name + ".wav", 1600, value=1000 * (index + 1))
            seg = {"id": name, "input": self.ref(name + ".txt"), "output": self.ref(name + ".wav")}
            gen = {
                "schema_version": 1, "status": "generated", "backend": "local_qwen", "provider": "Qwen",
                "model_id": "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice",
                "resolved_model_revision": "1" * 40, "model_manifest_sha256": "2" * 64,
                "execution": copy.deepcopy(self.execution),
                "voice": {"speaker": "Serena", "language": "Chinese", "instruct": "连续讲述"},
                "effective_generation_params": {"top_p": 0.8},
                "load_parameters": {"device_map": "cpu", "dtype": "float32", "attn_implementation": "eager"},
                "input": {**seg["input"], "text_transformation": "none"}, "output": dict(seg["output"]),
                "seed": index, "note": "Mock generation record",
            }
            self.generations.append(gen)
            seg["generation_record"] = self.write_json(name + ".json", gen)
            self.manifest["segments"].append(seg)
        with wave.open(str(self.root / "assembled.wav"), "wb") as output:
            output.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            for seg in self.manifest["segments"]:
                with wave.open(str(self.root / seg["output"]["file"]), "rb") as src:
                    output.writeframes(src.readframes(src.getnframes()))
        self.post = {"schema_version": 1, "status": "processed", "mode": "concatenate_full_segments",
                     "sources": [{"segment_id": s["id"], **s["output"]} for s in self.manifest["segments"]],
                     "output": self.ref("assembled.wav"),
                     "steps": [{"tool": "Python wave fixture", "version": "stdlib", "parameters": {"action": "append"}}]}
        self.narration = {
            "status": "ready", "voice_type": "synthetic", "language": "zh-CN", "asset_id": "VOICE",
            "voice_override": {"authorized_non_clone_mandarin": True, "reason": "fixture", "user_authorization_reference": "fixture"},
            "disclosure": "Synthetic test declarations only", "execution": self.execution,
            "script_file": "script.txt", "script_sha256": self.ref("script.txt")["sha256"],
            "audio_sha256": self.ref("assembled.wav")["sha256"], "generation_record": {"file": "", "sha256": ""},
            "source_listen_review": {
                "status": "pass", "scope": "assembled_voice_track", **self.ref("assembled.wav"),
                "method": "continuous_playback", "playback_speed": 1, "heard": True,
                "reviewer": "mock reviewer", "capability": "audio playback", "environment": "fixture device",
                "reviewed_at": "2026-10-10T00:00:00Z",
                "boundaries": [{"left_segment_id": "segment-1", "right_segment_id": "segment-2",
                                "at_seconds": 0.2, "range": [0.1, 0.3], "note": "Mock observation",
                                "evidence": self.ref("listening.txt")}],
            },
        }
        self.save()

    def wav(self, name, frames, value=1000, rate=8000):
        with wave.open(str(self.root / name), "wb") as output:
            output.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            output.writeframes(struct.pack("<h", value) * frames)

    def ref(self, name):
        return {"file": name, "sha256": checks.file_sha256(self.root / name)}

    def write_json(self, name, value):
        (self.root / name).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return self.ref(name)

    def save(self):
        self.narration["generation_manifest"] = self.write_json("manifest.json", self.manifest)
        self.narration["postprocess_record"] = self.write_json("postprocess.json", self.post)

    def save_generation(self, index):
        seg = self.manifest["segments"][index]
        seg["generation_record"] = self.write_json(seg["generation_record"]["file"], self.generations[index])
        self.save()

    def rejects(self, phrase):
        errs = checks.check_voice_segments(self.narration, self.root)
        self.assertTrue(any(phrase in e for e in errs), errs)

    def test_single_generation_selected_record_reference_and_parent(self):
        from voice_provenance import verified_voice_sources
        take = copy.deepcopy(self.generations[0])
        voice = copy.deepcopy(self.narration)
        for key in ("postprocess_record", "generation_manifest", "source_listen_review"):
            voice.pop(key)
        audio = dict(take["output"], kind="audio", id=voice["asset_id"])
        voice.update(script_file=take["input"]["file"], script_sha256=take["input"]["sha256"],
                     audio_sha256=audio["sha256"])
        data = dict(narration=voice, assets=[audio])

        def validate(record, **flags):
            voice["generation_record"] = dict(self.write_json("one.json", record), **flags)
            c = checks.Checks(data, self.root)
            checks.validate_ready_voice_source(c)
            return c.errors

        # A genuine legacy single take can lack the optional version.
        take.pop("schema_version")
        self.assertEqual(validate(dict(take, source_history=[dict(revoked=True)])), [])
        self.assertTrue(verified_voice_sources(data, "generation_record", self.root))
        for bad in (dict(revoked=True), dict(purpose="G1-A"), dict(formal_evidence=False),
                    dict(schema_version=True), dict(returncode=False), dict(dry_run=True),
                    dict(execution=dict(take["execution"], internal_only=True))):
            with self.subTest(bad=bad):
                self.assertTrue(validate(dict(take, **bad)))
                with self.assertRaises(ValueError):
                    verified_voice_sources(data, "generation_record", self.root)
        self.assertTrue(validate(take, revoked=True))
        voice["execution"]["formal_evidence"] = False
        self.assertTrue(validate(take))
        voice["execution"].pop("formal_evidence")
        master = self.ref("assembled.wav")
        audio.update(master)
        voice.update(audio_sha256=master["sha256"])
        post = dict(schema_version=1, status="processed", source=take["output"], output=master,
                    steps=[dict(tool="whole track fixture")])
        voice["postprocess_record"] = self.write_json("one-master.json",post)
        self.assertEqual(validate(take), [])
        voice["postprocess_record"] = self.write_json("one-master.json",dict(post, revoked=True))
        self.assertTrue(validate(take))

    def test_legacy_reuse_checks_declared_subtitles_without_requiring_new_fields(self):
        n = dict(self.narration)
        for k in ("generation_manifest", "generation_record", "postprocess_record", "source_listen_review"):
            n.pop(k, None)
        n["reuse_record"] = dict(status="previously_accepted", reference="synthetic controlled approval",
                                 script_sha256=n["script_sha256"], audio_sha256=n["audio_sha256"])
        data = dict(narration=n, assets=[dict(self.ref("assembled.wav"), kind="audio", id=n["asset_id"])],
                    deliverables=dict(captions="test.srt"))
        def errors():
            c = checks.Checks(data, self.root)
            checks.validate_ready_voice_source(c)
            return c.errors
        self.assertEqual(errors(), [])
        (self.root / "test.srt").write_bytes(b"fixture")
        n["reuse_record"]["subtitles"] = self.ref("test.srt")
        self.assertEqual(errors(), [])
        n["reuse_record"]["subtitles"]["sha256"] = "0"*64
        self.assertIn("hash stale", str(errors()))
        from voice_provenance import verified_voice_sources
        ref = self.ref("test.srt")
        n["reuse_record"]["subtitles"] = ref
        data["qa"] = {"reviewed_sha256": {"captions": ref["sha256"]}}
        self.assertEqual(errors(), [])
        self.assertEqual(verified_voice_sources(data, "reuse", self.root)[-1],
                         dict(ref, role="reuse_captions", parent=""))
        data["qa"]["reviewed_sha256"]["captions"] = "0" * 64
        self.assertIn("reviewed captions", str(errors()))
        with self.assertRaisesRegex(ValueError, "reviewed captions"):
            verified_voice_sources(data, "reuse", self.root)
        data["qa"]["reviewed_sha256"]["captions"] = ref["sha256"]
        (self.root / "other.srt").write_bytes(b"fixture")
        for bad in (None, {}, dict(ref, file="other.srt"), dict(ref, revoked=True),
                    dict(ref, sha256="0"*64), dict(ref, sha256=True)):
            with self.subTest(ref=bad):
                n["reuse_record"]["subtitles"] = bad
                self.assertTrue(errors())
                with self.assertRaises(ValueError):
                    verified_voice_sources(data, "reuse", self.root)
        n["reuse_record"]["subtitles"] = ref
        (self.root / "test.srt").unlink()
        self.assertTrue(errors())
        with self.assertRaises(ValueError):
            verified_voice_sources(data, "reuse", self.root)
        (self.root / "test.srt").write_bytes(b"fixture")
        n["reuse_record"]["revoked"] = True
        self.assertIn("revoked", str(errors()))

    def test_segmented_chain_veto_after_rebinding(self):
        self.generations[0]["revoked"] = True
        self.save_generation(0)
        self.rejects("unreadable")
        self.generations[0].pop("revoked")
        self.save_generation(0)
        self.manifest["purpose"] = "G1-A"
        self.save()
        self.rejects("unreadable")
        self.manifest.pop("purpose")
        self.post["formal_evidence"] = False
        self.save()
        self.rejects("unreadable")
        self.post.pop("formal_evidence")
        self.save()
        self.assertEqual(checks.check_voice_segments(self.narration, self.root), [])

    def test_complete_ordered_segments_pass_with_different_seeds(self):
        self.assertEqual(checks.check_voice_segments(self.narration, self.root), [])

    def test_wrong_order_omission_and_duplicate_ids_rejected(self):
        original = copy.deepcopy(self.manifest)
        for op, phrase in ((lambda: self.manifest["segments"].reverse(), "exactly reconstruct"),
                           (lambda: self.manifest["segments"].pop(), "at least two"),
                           (lambda: self.manifest["segments"][1].update(id="segment-1"), "id missing/duplicate")):
            self.manifest = copy.deepcopy(original); op(); self.save(); self.rejects(phrase)

    def test_whitespace_normalization_cannot_bypass_script_reconstruction(self):
        seg = self.manifest["segments"][0]
        (self.root / seg["input"]["file"]).write_text("第一段解释。\n", encoding="utf-8")
        seg["input"] = self.ref(seg["input"]["file"])
        self.generations[0]["input"] = {**seg["input"], "text_transformation": "none"}
        self.save_generation(0)
        self.rejects("exactly reconstruct")

    def test_source_bytes_and_generation_record_hashes_verified(self):
        for name in ("segment-1.txt", "segment-1.wav", "script.txt", "manifest.json"):
            p = self.root / name; orig = p.read_bytes()
            p.write_bytes(orig + b"stale")
            self.rejects("hash stale/missing")
            p.write_bytes(orig)

    def test_generation_io_mismatch_and_parameter_drift_rejected(self):
        self.generations[0]["output"]["sha256"] = "0" * 64
        self.save_generation(0)
        self.rejects("generation output mismatch")
        self.generations[0]["output"] = self.ref("segment-1.wav")
        self.save_generation(0)
        self.generations[1]["voice"] = {"speaker": "Serena", "language": "Chinese", "instruct": "每段重新开场"}
        self.save_generation(1)
        self.rejects("parameters drift")


if __name__ == "__main__":
    unittest.main()
