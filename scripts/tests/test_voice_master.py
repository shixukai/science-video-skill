"""Behavior tests using disposable local records and synthetic audio only."""
from contextlib import contextmanager
import copy
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave


HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "prepare_voice_master.py"
if not SCRIPT.is_file():
    SCRIPT = HERE.parent / "prepare_voice_master.py"
spec = importlib.util.spec_from_file_location("voice_master_under_test", SCRIPT)
master = importlib.util.module_from_spec(spec)
spec.loader.exec_module(master)



_check_spec = importlib.util.spec_from_file_location("voice_segment_checks", HERE.parent / "check_episode.py")
checks = importlib.util.module_from_spec(_check_spec)
_check_spec.loader.exec_module(checks)


def profile():
    return {"audio": {"mix_preset": {
        "id": "mandarin-continuous-master-v1",
        "narration_master": {"target_i_lufs": -18.0, "true_peak_ceiling_dbtp": -2.0,
                             "output_sample_rate_hz": 48000,
                             "processing_mode": "whole_track_linear_gain"},
        "pitch_shift_semitones": 0, "speed_factor": 1, "per_shot_normalization": False,
        "optional_processors": {"equalizer": "bypass", "compressor": "bypass",
                                "denoiser": "bypass", "limiter": "bypass"}}}}


def write_wave(path, duration=6, channels=1, transient=False, silence=False):
    rate = 24000
    data = bytearray()
    for n in range(int(duration * rate)):
        value = 0 if silence else (0.006 if transient else 0.055) * math.sin(2 * math.pi * 220 * n / rate)
        if transient and int(rate * 3) <= n < int(rate * 3) + 4:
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
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise AssertionError("Expected fixture float WAV")
    offset = 12
    chunks = {}
    while offset + 8 <= len(raw):
        kind, size = struct.unpack_from("<4sI", raw, offset)
        chunks[kind] = raw[offset + 8:offset + 8 + size]
        offset += 8 + size + size % 2
    channels, rate = struct.unpack_from("<HI", chunks[b"fmt "], 2)
    values = struct.unpack("<" + "f" * (len(chunks[b"data"]) // 4), chunks[b"data"])
    return rate, channels, values


class Fixtures(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get("VOICE_MASTER_TEST_TEMP"))
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.src = self.root / "source [literal] ' $(safe).wav"
        self.src.write_bytes(b"synthetic pending fixture")
        self.out = self.root / "audio" / "master.wav"
        self.rec = self.root / "records" / "master.json"
        self.profile = self.root / "profile.json"
        self.profile.write_text(json.dumps(profile()), encoding="utf-8")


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
                "reviewer": "mock reviewer", "capability": "fixture only", "environment": "fixture device",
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


class GainPlanTests(unittest.TestCase):
    def test_quiet_source_uses_one_gain_without_peak_limiting(self):
        result = master.gain_plan({"i_lufs": -25, "true_peak_dbtp": -15}, -18, -2)
        self.assertAlmostEqual(result["applied_gain_db"], 7)
        self.assertFalse(result["peak_limited"])

    def test_transient_headroom_wins_over_loudness_goal(self):
        result = master.gain_plan({"i_lufs": -30, "true_peak_dbtp": -1}, -18, -2)
        self.assertAlmostEqual(result["applied_gain_db"], -1.1)
        self.assertTrue(result["peak_limited"])

    def test_loud_source_is_attenuated_uniformly(self):
        result = master.gain_plan({"i_lufs": -10, "true_peak_dbtp": -0.5}, -18, -2)
        self.assertAlmostEqual(result["applied_gain_db"], -8)
        self.assertFalse(result["peak_limited"])

    def test_nonfinite_measurements_are_rejected(self):
        for value in ("-inf", "nan", float("inf"), None, True):
            with self.subTest(value=value), self.assertRaises(master.VoiceMasterError):
                master.gain_plan({"i_lufs": value, "true_peak_dbtp": -10}, -18, -2)


class ConfigurationAndFilesTests(Fixtures):
    def test_actual_preset_values_are_loaded(self):
        _, target, ceiling, rate, digest = master.read_preset(self.profile)
        self.assertEqual((target, ceiling, rate), (-18, -2, 48000))
        self.assertEqual(digest, master.sha256(self.profile))

    def test_unsupported_processor_and_per_shot_settings_are_not_ignored(self):
        for key, value in (("pitch_shift_semitones", 1), ("speed_factor", 1.1),
                           ("per_shot_normalization", True),
                           ("optional_processors", {"compressor": "enabled"})):
            item = profile()
            item["audio"]["mix_preset"][key] = value
            self.profile.write_text(json.dumps(item), encoding="utf-8")
            with self.subTest(key=key), self.assertRaises(master.VoiceMasterError):
                master.read_preset(self.profile)

    def test_malformed_preset_does_not_create_output(self):
        for value in ([], {"audio": []}, {"audio": {"mix_preset": []}},
                      {"audio": {"mix_preset": {"narration_master": []}}}):
            self.profile.write_text(json.dumps(value), encoding="utf-8")
            with self.subTest(value=value), self.assertRaises(master.VoiceMasterError):
                master.prepare(self.root, self.src, self.out, self.rec, self.profile)
            self.assertFalse(self.out.exists())

    def test_existing_output_and_record_are_preserved(self):
        for target in (self.out, self.rec):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b"existing user artifact")
            with self.subTest(target=target), self.assertRaises(master.VoiceMasterError):
                master.paths(self.root, self.src, self.out, self.rec, self.profile)
            self.assertEqual(target.read_bytes(), b"existing user artifact")
            target.unlink()

    def test_in_place_and_record_collisions_are_rejected(self):
        for output, record in ((self.src, self.rec), (self.out, self.out),
                               (self.out, self.profile), (self.out, self.src)):
            with self.subTest(output=output, record=record), self.assertRaises(master.VoiceMasterError):
                master.paths(self.root, self.src, output, record, self.profile)

    def test_outputs_cannot_escape_episode(self):
        with self.assertRaises(master.VoiceMasterError):
            master.paths(self.root, self.src, self.root.parent / "escaped.wav", self.rec, self.profile)

    def test_relative_audio_paths_are_rooted_at_the_episode(self):
        _, source, output, record, _ = master.paths(self.root, self.src.name,
            "audio/master.wav", "records/master.json", self.profile)
        self.assertEqual((source, output, record), (self.src, self.out, self.rec))

    def test_exclusive_reservation_preserves_a_concurrent_record_writer(self):
        self.rec.parent.mkdir(parents=True)
        self.rec.write_bytes(b"other writer")
        with self.assertRaises(FileExistsError):
            with master.reserve(self.out, self.rec):
                self.fail("A competing record must not be adopted")
        self.assertFalse(self.out.exists())
        self.assertEqual(self.rec.read_bytes(), b"other writer")

    def test_failed_work_removes_only_owned_placeholders(self):
        with self.assertRaises(RuntimeError):
            with master.reserve(self.out, self.rec):
                raise RuntimeError("fixture failure")
        self.assertFalse(self.out.exists())
        self.assertFalse(self.rec.exists())
        self.assertEqual(self.src.read_bytes(), b"synthetic pending fixture")

    def test_missing_local_tool_is_an_explicit_error(self):
        with self.assertRaises(master.VoiceMasterError):
            master.find_tool(str(self.root / "missing-ffmpeg"), "ffmpeg")

    def test_commands_are_argument_arrays_without_a_shell(self):
        with patch.object(master.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "ok", "")) as mocked:
            command = ["ffmpeg", "-i", str(self.src)]
            master.run(command)
        self.assertEqual(mocked.call_args.args[0], command)
        self.assertIs(mocked.call_args.kwargs["shell"], False)

    def test_measurement_rejects_silence_and_invalid_numbers(self):
        for value in ("-inf", "nan"):
            stderr = json.dumps({"input_i": value, "input_tp": "-inf", "input_lra": "0"})
            with self.subTest(value=value), patch.object(master, "run", return_value=subprocess.CompletedProcess([], 0, "", stderr)):
                with self.assertRaises(master.VoiceMasterError):
                    master.measure(self.src, "ffmpeg", -18, -2)

    def test_upstream_concat_hashes_bind_the_actual_source(self):
        left, right = self.root / "left.wav", self.root / "right.wav"
        left.write_bytes(b"left synthetic source")
        right.write_bytes(b"right synthetic source")
        upstream = self.root / "concat.json"
        data = {"schema_version": 1, "status": "processed", "mode": "concatenate_full_segments",
                "sources": [{"segment_id": p.stem, "file": p.name, "sha256": master.sha256(p)}
                            for p in (left, right)],
                "output": {"file": self.src.name, "sha256": master.sha256(self.src)},
                "steps": [{"tool": "fixture_concat", "version": "1", "parameters": {"fixture": True}}]}
        upstream.write_text(json.dumps(data), encoding="utf-8")
        result = master.read_upstream(upstream, self.root, self.src, master.sha256(self.src),
                                      self.out, self.rec, self.profile)
        self.assertEqual(result["file"], "concat.json")
        self.assertEqual(result["sha256"], master.sha256(upstream))
        upstream.write_text(json.dumps(dict(data, revoked=True)),encoding="utf-8")
        with self.assertRaises(master.VoiceMasterError):
            master.read_upstream(upstream, self.root, self.src, master.sha256(self.src), self.out, self.rec, self.profile)
        data["output"]["sha256"] = "0" * 64
        upstream.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(master.VoiceMasterError):
            master.read_upstream(upstream, self.root, self.src, master.sha256(self.src),
                                 self.out, self.rec, self.profile)

    def test_upstream_cannot_be_an_unsafe_or_other_processing_mode(self):
        upstream = self.root / "concat.json"
        for data in ({"schema_version": 1, "status": "processed", "mode": "crop"},
                     {"schema_version": 1, "status": "processed", "mode": "concatenate_full_segments",
                      "output": {"file": "../outside.wav", "sha256": "0" * 64}}):
            upstream.write_text(json.dumps(data), encoding="utf-8")
            with self.subTest(data=data), self.assertRaises(master.VoiceMasterError):
                master.read_upstream(upstream, self.root, self.src, master.sha256(self.src),
                                     self.out, self.rec, self.profile)

    def test_speech_polish_preset_validation(self):
        preset, target, ceiling, lra, rate, _ = master.read_speech_polish_preset(master.DEFAULT_PROFILE)
        self.assertEqual(preset["id"], "mandarin-clone-polish-v1")
        self.assertEqual((target, ceiling, lra, rate), (-18.0, -2.0, 9.0, 48000))
        self.assertEqual(preset["echo"], "none")

        base = json.loads(Path(master.DEFAULT_PROFILE).read_text(encoding="utf-8"))
        for key, value in (
            ("echo", "subtle"),
            ("speed_factor", 1.1),
            ("per_shot_normalization", True),
            ("filter_chain", "highpass=f=75,aecho=0.8:0.88:18:0.05"),
        ):
            mutated = copy.deepcopy(base)
            mutated["audio"]["speech_polish_preset"][key] = value
            self.profile.write_text(json.dumps(mutated), encoding="utf-8")
            with self.subTest(key=key), self.assertRaises(master.VoiceMasterError):
                master.read_speech_polish_preset(self.profile)


FFMPEG = os.environ.get("VOICE_MASTER_TEST_FFMPEG") or shutil.which("ffmpeg")
FFPROBE = os.environ.get("VOICE_MASTER_TEST_FFPROBE") or (
    str(Path(FFMPEG).with_name("ffprobe" + Path(FFMPEG).suffix)) if FFMPEG else None)


@unittest.skipUnless(FFMPEG and FFPROBE and Path(FFMPEG).is_file() and Path(FFPROBE).is_file(),
                     "existing FFmpeg/ffprobe required for synthetic local smoke")
class NativeSyntheticTests(Fixtures):
    def process(self, **kwargs):
        return master.prepare(self.root, self.src, self.out, self.rec, self.profile,
                              FFMPEG, FFPROBE, **kwargs)

    def test_one_gain_preserves_stereo_duration_frequency_and_source(self):
        write_wave(self.src, channels=2)
        original = self.src.read_bytes()
        result = self.process()
        rate, channels, samples = float_wave(self.out)
        self.assertEqual((rate, channels, len(samples)), (48000, 2, 6 * 48000 * 2))
        signal = samples[::channels]
        crossings = sum(a <= 0 < b for a, b in zip(signal, signal[1:]))
        self.assertLess(abs(crossings / 6 - 220), 0.3)
        self.assertEqual(self.src.read_bytes(), original)
        self.assertAlmostEqual(result["measured_after"]["i_lufs"], -18, delta=0.1)
        self.assertLessEqual(result["measured_after"]["true_peak_dbtp"], -2)
        self.assertEqual(result["mode"], "whole_track_linear_gain")
        self.assertEqual(result["source"]["file"], self.src.name)
        self.assertEqual(result["output"]["sha256"], master.sha256(self.out))
        self.assertEqual(result["listening"], {"status": "pending", "heard": False})
        self.assertFalse(result["technical"]["quality_approval"])
        self.assertEqual(len(result["steps"]), 1)
        self.assertFalse(result["steps"][0]["parameters"]["dynamic_compression"])
        self.assertEqual(json.loads(self.rec.read_text(encoding="utf-8")), result)

    def test_transients_back_off_gain_and_report_mix_review_without_compression(self):
        write_wave(self.src, transient=True)
        result = self.process()
        self.assertTrue(result["gain"]["peak_limited"])
        self.assertLess(result["measured_after"]["i_lufs"], -20)
        self.assertLessEqual(result["measured_after"]["true_peak_dbtp"], -2)
        self.assertEqual(result["mix_review"], "needed_for_peak_limited_target")
        self.assertLessEqual(result["technical"]["render_attempts"], 2)

    def test_silent_source_does_not_publish_a_master(self):
        write_wave(self.src, silence=True)
        with self.assertRaises(master.VoiceMasterError):
            self.process()
        self.assertFalse(self.out.exists())
        self.assertFalse(self.rec.exists())

    def test_source_mutation_prevents_publication(self):
        write_wave(self.src)
        original_measure = master.measure
        calls = []

        def measured(path, *args):
            value = original_measure(path, *args)
            calls.append(path)
            if len(calls) == 2:
                with self.src.open("ab") as stream:
                    stream.write(b"fixture mutation")
            return value

        with patch.object(master, "measure", side_effect=measured), self.assertRaises(master.VoiceMasterError):
            self.process()
        self.assertFalse(self.out.exists())
        self.assertFalse(self.rec.exists())

    def test_profile_mutation_prevents_publication(self):
        write_wave(self.src)
        original_measure = master.measure
        calls = []

        def measured(path, *args):
            value = original_measure(path, *args)
            calls.append(path)
            if len(calls) == 2:
                with self.profile.open("ab") as stream:
                    stream.write(b" ")
            return value

        with patch.object(master, "measure", side_effect=measured), self.assertRaises(master.VoiceMasterError):
            self.process()
        self.assertFalse(self.out.exists())
        self.assertFalse(self.rec.exists())

    def test_whole_segment_concat_can_feed_one_processed_master(self):
        left, right = self.root / "left.wav", self.root / "right.wav"
        write_wave(left, duration=3)
        write_wave(right, duration=3)
        write_wave(self.src, duration=6)
        upstream = self.root / "concat.json"
        data = {"schema_version": 1, "status": "processed", "mode": "concatenate_full_segments",
                "sources": [{"segment_id": p.stem, "file": p.name, "sha256": master.sha256(p)}
                            for p in (left, right)],
                "output": {"file": self.src.name, "sha256": master.sha256(self.src)},
                "steps": [{"tool": "stdlib_wave_fixture", "version": "1",
                           "parameters": {"order": ["left", "right"]}}]}
        upstream.write_text(json.dumps(data), encoding="utf-8")
        result = self.process(upstream_record="concat.json")
        self.assertEqual(result["upstream_record"], {"file": "concat.json", "sha256": master.sha256(upstream)})
        self.assertEqual(result["source"], data["output"])
        self.assertEqual(result["mode"], "whole_track_linear_gain")

    def test_only_one_peak_correction_is_attempted(self):
        write_wave(self.src)
        measures = [{"i_lufs": -25, "true_peak_dbtp": -12, "lra_lu": 0},
                    {"i_lufs": -18, "true_peak_dbtp": -1.8, "lra_lu": 0},
                    {"i_lufs": -18.3, "true_peak_dbtp": -2.1, "lra_lu": 0}]
        with patch.object(master, "measure", side_effect=measures) as measured:
            result = self.process()
        self.assertEqual(measured.call_count, 3)
        self.assertEqual(result["technical"]["render_attempts"], 2)
        self.assertAlmostEqual(result["gain"]["applied_gain_db"], 6.7)

    def test_peak_failure_after_correction_does_not_loop_or_publish(self):
        write_wave(self.src)
        values = [{"i_lufs": -25, "true_peak_dbtp": -12, "lra_lu": 0},
                  {"i_lufs": -18, "true_peak_dbtp": -1.8, "lra_lu": 0},
                  {"i_lufs": -18.3, "true_peak_dbtp": -1.9, "lra_lu": 0}]
        with patch.object(master, "measure", side_effect=values) as measured, self.assertRaises(master.VoiceMasterError):
            self.process()
        self.assertEqual(measured.call_count, 3)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.rec.exists())

    def test_prepare_polish_processes_whole_track_to_target_without_echo(self):
        write_wave(self.src, duration=4, channels=1)
        original = self.src.read_bytes()
        result = master.prepare_polish(
            self.root, self.src, self.out, self.rec, master.DEFAULT_PROFILE, FFMPEG, FFPROBE
        )
        rate, channels, samples = float_wave(self.out)
        self.assertEqual((rate, channels), (48000, 1))
        self.assertAlmostEqual(len(samples) / rate, 4.0, delta=0.005)
        self.assertEqual(self.src.read_bytes(), original)
        self.assertEqual(result["mode"], "whole_track_speech_polish")
        self.assertEqual(result["preset_id"], "mandarin-clone-polish-v1")
        self.assertEqual(result["steps"][0]["parameters"]["echo"], "none")
        self.assertAlmostEqual(result["measured_after"]["i_lufs"], -18.0, delta=0.5)
        self.assertLessEqual(result["measured_after"]["true_peak_dbtp"], -2.0)
        self.assertEqual(result["listening"], {"status": "pending", "heard": False})
        self.assertIn("continuity_diagnostics", result)
        self.assertEqual(json.loads(self.rec.read_text(encoding="utf-8")), result)


class ContinuityDiagnosticsTests(Fixtures):
    def _write_two_segment_wave(self, path, amp1=0.08, freq1=180.0, amp2=0.08, freq2=180.0, spike=False):
        rate = 24000
        data = bytearray()
        for n in range(rate * 6):
            amp, freq = (amp1, freq1) if n < rate * 3 else (amp2, freq2)
            value = amp * math.sin(2 * math.pi * freq * n / rate)
            if spike and int(rate * 1.5) <= n < int(rate * 1.5) + 6:
                value = 0.92 if n % 2 == 0 else -0.92
            data.extend(struct.pack("<h", max(-32768, min(32767, round(value * 32767)))))
        with wave.open(str(path), "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(rate)
            output.writeframes(data)

    def test_uniform_tone_reports_nominal_continuity_and_accurate_f0(self):
        self._write_two_segment_wave(self.src, amp1=0.08, freq1=200.0, amp2=0.08, freq2=200.0)
        diag = master.analyze_continuity(self.src, boundaries=[3.0])
        self.assertEqual(diag["status"], "within_nominal_bounds")
        self.assertEqual(diag["flags"], [])
        self.assertAlmostEqual(diag["f0_median_hz"], 200.0, delta=3.0)
        self.assertEqual(len(diag["boundary_checks"]), 1)
        self.assertFalse(diag["boundary_checks"][0]["flagged"])

    def test_boundary_level_and_pitch_jumps_are_flagged_accurately(self):
        self._write_two_segment_wave(self.src, amp1=0.04, freq1=160.0, amp2=0.16, freq2=220.0)
        diag = master.analyze_continuity(self.src, boundaries=[3.0])
        self.assertEqual(diag["status"], "flagged_for_review")
        self.assertIn("adjacent_window_level_jump", diag["flags"])
        self.assertIn("pitch_register_jump", diag["flags"])
        self.assertIn("boundary_level_or_pitch_jump", diag["flags"])
        boundary = diag["boundary_checks"][0]
        self.assertTrue(boundary["flagged"])
        self.assertGreater(boundary["level_jump_db"], 10.0)
        self.assertGreater(boundary["semitone_jump"], 4.5)

    def test_isolated_transient_spike_is_pinpointed_in_diagnostics(self):
        self._write_two_segment_wave(self.src, amp1=0.02, freq1=180.0, amp2=0.02, freq2=180.0, spike=True)
        diag = master.analyze_continuity(self.src, peak_limited=True, target_shortfall_lu=4.0)
        self.assertIn("isolated_transient_limiting_gain", diag["flags"])
        self.assertTrue(diag["isolated_transient_peaks"])
        self.assertAlmostEqual(diag["isolated_transient_peaks"][0]["second"], 1.5, delta=0.1)

    def test_analyze_only_cli_runs_without_creating_master_files(self):
        self._write_two_segment_wave(self.src, amp1=0.05, freq1=190.0, amp2=0.12, freq2=240.0)
        code = master.main(["--analyze-only", "--episode-dir", str(self.root),
                            "--input", self.src.name, "--boundaries", "3.0"])
        self.assertEqual(code, 0)
        self.assertFalse(self.out.exists())
        self.assertFalse(self.rec.exists())

    def test_engagement_diagnostics_detect_late_onset_monotone_and_speech_wall(self):
        rate = 24000
        # 16.5 s total: 0.6 s leading silence + 15.9 s continuous 190 Hz monotone without breaths
        data = bytearray()
        lead_frames = int(0.6 * rate)
        tone_frames = int(15.9 * rate)
        data.extend(b"\x00\x00" * lead_frames)
        for n in range(tone_frames):
            val = 0.08 * math.sin(2 * math.pi * 190.0 * n / rate)
            data.extend(struct.pack("<h", round(val * 32767)))
        with wave.open(str(self.src), "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(rate)
            output.writeframes(data)

        diag = master.analyze_continuity(self.src)
        # Advisory engagement diagnostics must not alter nominal continuity status/flags
        self.assertEqual(diag["status"], "within_nominal_bounds")
        self.assertEqual(diag["flags"], [])
        eng = diag["engagement_diagnostics"]
        self.assertGreater(eng["opening_leading_silence_s"], 0.5)
        self.assertGreater(eng["longest_unbroken_speech_s"], 14.0)
        self.assertIn("late_opening_voice_onset", eng["engagement_notes"])
        self.assertIn("low_prosodic_variation", eng["engagement_notes"])
        self.assertIn("long_unbroken_speech_wall", eng["engagement_notes"])

    def test_engagement_diagnostics_clean_on_crisp_varied_phrasing_with_breaths(self):
        rate = 24000
        # 16 s total: crisp 0.05 s start, alternating pitch (165 / 195 / 175 / 205 Hz) with 0.3 s breath valleys every 3.7 s
        data = bytearray()
        freqs = (165.0, 195.0, 175.0, 205.0)
        for idx, freq in enumerate(freqs):
            lead = int(0.05 * rate) if idx == 0 else int(0.30 * rate)
            data.extend(b"\x00\x00" * lead)
            seg_frames = int(3.7 * rate)
            for n in range(seg_frames):
                val = 0.08 * math.sin(2 * math.pi * freq * n / rate)
                data.extend(struct.pack("<h", round(val * 32767)))
        with wave.open(str(self.src), "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(rate)
            output.writeframes(data)

        diag = master.analyze_continuity(self.src)
        eng = diag["engagement_diagnostics"]
        self.assertLessEqual(eng["opening_leading_silence_s"], 0.1)
        self.assertLess(eng["longest_unbroken_speech_s"], 5.0)
        self.assertEqual(eng["engagement_notes"], [])


if __name__ == "__main__":
    unittest.main()
