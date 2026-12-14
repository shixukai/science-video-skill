"""Exercise actual CLI and render preflights. No TTS, render or listening is performed."""
from contextlib import redirect_stdout
import copy
import io
import json
import sys
import unittest
from unittest.mock import patch

import test_workflow_gate_efficiency as fixture
from environment_fixture import grant
from voice_gate_fixture import attach_segmented_voice, probe


class ReadyVoicePreflightTests(unittest.TestCase):
    def setUp(self):
        self.fx = fixture.GatesRegression()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.packet = self.fx.d
        self.voice = self.packet["narration"]
        self.report_id = 0

    def all_gates(self, expected=None):
        # Bind all unrelated receipts to the changed packet. Only the source
        # under test should block, not a stale gate or renderer fingerprint.
        data, root = self.packet, self.fx.root
        fixture.stage_fixture.refresh(data)
        data["qa"]["shotbook"]["reviewed_sha256"] = fixture.check.shotbook_sha256(data)
        data["qa"]["topic_alignment"]["reviewed_sha256"] = fixture.check.topic_review_sha256(data)
        results = {"sample": fixture.render_gate.preflight(data, root, "sample", ["SH1"]),
                   "full": self.fx.full_preflight(),
                   "stage G3": fixture.stage.check_stage(data, root, "G3")}
        self.fx.write("episode.json", data)
        for gate in ("G3", "G5"):
            self.report_id += 1
            report = root / f"check-{self.report_id}.json"
            argv = ["check_episode.py", str(root / "episode.json"), "--stage", gate, "--report", str(report)]
            with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()):
                code = fixture.check.main()
            receipt = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(code, int(bool(receipt["errors"])), receipt["errors"])
            results["CLI " + gate] = receipt["errors"]
        for entry, errors in results.items():
            with self.subTest(entry=entry, expected=expected):
                if expected is None:
                    self.assertEqual(errors, [])
                else:
                    self.assertTrue(any(expected in e for e in errors), errors)

    def test_single_source_checks_current_input_confirmed_execution_and_consent(self):
        voice, original, _ = self.fx.single_voice_master()
        self.all_gates()
        for key in ("status", "mode", "location", "confirmation_reference"):
            with self.subTest(key=key):
                changed = copy.deepcopy(original)
                changed["execution"][key] = "different"
                voice["generation_record"] = self.fx.write("generation.json", changed)
                self.all_gates("generation execution differs")
        changed = dict(original, input={"sha256": "a" * 64})
        voice["generation_record"] = self.fx.write("generation.json", changed)
        self.all_gates("generation input differs from current script")
        original.pop("voice_override")
        voice["generation_record"] = self.fx.write("generation.json", original)
        self.all_gates("voice_override authorization")

    def test_single_take_cannot_hide_segmented_generation_behind_a_master(self):
        voice, _, post = self.fx.single_voice_master()
        post["upstream_record"] = {"file": "not-read.json", "sha256": "a" * 64}
        voice["postprocess_record"] = self.fx.write("post.json", post)
        self.all_gates("postprocess source/output/steps")
        voice["voice_type"] = "human"
        self.all_gates("requires synthetic voice")

    def local_clone(self):
        voice, generated, _ = self.fx.single_voice_master(cloud=True)
        generated.pop("voice_override")
        generated["execution"].update(mode="local_project", location="synthetic clip test")
        generated.update(provider="IndexTTS", backend="local_indextts2", model_id="IndexTeam/IndexTTS-2.5",
                         load_parameters={"device": "cpu"}, effective_generation_params={"lang": "ZH"},
                         voice={"speaker": "user_clone", "language": "Chinese", "reference_prompt_sha256": "a" * 64})
        voice["generation_record"] = self.fx.write("generation.json", generated)
        return voice, generated

    def use_local_route(self):
        # This changes the environment scope, not the synthetic voice record under test.
        self.packet["design"]["production_route"] = "local_realistic"
        grant(self.packet, self.fx.root)

    def test_local_clone_is_bound_to_the_speaker_on_both_routes(self):
        voice, generated = self.local_clone()
        self.all_gates()
        self.use_local_route()
        self.all_gates()
        generated["voice"]["speaker"] = "different"
        voice["generation_record"] = self.fx.write("generation.json", generated)
        self.all_gates("user_clone")

    def test_optional_cloud_evidence_on_local_clones_is_bound_before_rendering(self):
        voice, generated = self.local_clone()
        job = self.fx.root / "job.json"
        original = job.read_bytes()
        job.write_bytes(b"stale synthetic job")
        self.all_gates("cloud generation evidence")
        self.use_local_route()
        job.write_bytes(original)
        self.fx.stack.enter_context(patch("subprocess.run", side_effect=probe))
        attach_segmented_voice(self.fx, voice, dict(generated, voice_override={}))
        self.all_gates()
        job.write_bytes(b"stale synthetic segment job")
        self.all_gates("segment 2 cloud generation evidence")

    def test_legacy_raw_take_allows_blank_slots_but_not_stale_evidence_or_mismatched_audio(self):
        voice, generated, _ = self.fx.single_voice_master()
        (self.fx.root / "job.json").write_bytes(b"changed evidence")
        self.all_gates("cloud generation evidence")
        voice["postprocess_record"] = {"file": "", "sha256": ""}
        generated.pop("cloud_evidence")
        voice["generation_record"] = self.fx.write("generation.json", generated)
        self.all_gates("generated output differs")
        generated["output"] = {"sha256": voice["audio_sha256"]}
        voice["generation_record"] = self.fx.write("generation.json", generated)
        self.all_gates()
        generated["cloud_evidence"] = {"file": "", "sha256": ""}
        voice["generation_record"] = self.fx.write("generation.json", generated)
        self.all_gates()
        voice["postprocess_record"]["sha256"] = "f" * 64
        self.all_gates("postprocess record evidence file required")

    def test_flow_language_and_evidence_are_checked_before_rendering(self):
        voice, generated, _ = self.fx.single_voice_master(cloud=True)
        generated.pop("voice_override")
        voice["generation_record"] = self.fx.write("generation.json", generated)
        self.all_gates("voice_override authorization")
        voice["language"] = "en-US"
        generated["voice"].update(language="English", speaker="en-US-AndrewMultilingualNeural")
        voice["generation_record"] = self.fx.write("generation.json", generated)
        self.all_gates()
        (self.fx.root / "job.json").write_bytes(b"changed evidence")
        self.all_gates("cloud generation evidence")

    def test_ready_requires_real_type_but_human_and_pending_sample_still_work(self):
        self.voice.pop("reuse_record")
        self.voice["voice_type"] = "human"
        self.all_gates()
        for value in (None, "unknown", "pending"):
            with self.subTest(voice_type=value):
                self.voice["voice_type"] = value
                self.all_gates("ready narration requires voice_type")
        self.voice["status"] = "pending"
        self.assertEqual(self.fx.complete("plan"), [])
        self.assertEqual(fixture.render_gate.preflight(self.packet, self.fx.root, "sample", ["SH1"]), [])
        self.packet.pop("narration")
        self.assertEqual(fixture.render_gate.preflight(self.packet, self.fx.root, "sample", ["SH1"]), [])

    def segmented(self, *, mastered=False):
        voice, single, _ = self.fx.single_voice_master()
        self.fx.stack.enter_context(patch("subprocess.run", side_effect=probe))
        attach_segmented_voice(self.fx, voice, single, mastered=mastered)

    def test_upstream_concat_below_whole_track_master_must_still_match(self):
        self.segmented(mastered=True)
        self.all_gates()
        path = self.fx.root / "nested/voice/concat.json"
        path.write_bytes(path.read_bytes() + b" ")
        self.all_gates("upstream concatenation record hash stale/missing")

    def test_fresh_child_hash_cannot_mask_a_different_generation_input(self):
        self.segmented()
        name = self.voice["generation_manifest"]["file"]
        manifest = json.loads((self.fx.root / name).read_bytes())
        child = manifest["segments"][1]
        generation = child["generation_record"]["file"]
        record = json.loads((self.fx.root / generation).read_bytes())
        record["input"]["sha256"] = manifest["segments"][0]["input"]["sha256"]
        child["generation_record"] = self.fx.write(generation, record)
        self.voice["generation_manifest"] = self.fx.write(name, manifest)
        self.voice["delivery_plan"]["generation_manifest"] = self.voice["generation_manifest"]
        self.all_gates("segment 2 generation input mismatch")

    def test_segment_children_concat_and_listening_require_fresh_ordered_evidence(self):
        self.segmented()
        self.all_gates()
        for name, error in (("nested/voice/segment-2.json", "segment 2 generation record hash stale/missing"),
                            ("job.json", "cloud generation evidence"),
                            ("segment-2.txt", "segment 2 input hash stale/missing"),
                            ("segment-2.wav", "segment 2 output hash stale/missing"),
                            ("nested/voice/concat.json", "multi-source postprocess record hash stale/missing")):
            with self.subTest(file=name):
                path = self.fx.root / name
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                self.all_gates(error)
                path.write_bytes(original)
        self.voice["source_listen_review"]["heard"] = False
        self.all_gates("normal-speed boundary listening")
        self.voice["source_listen_review"]["heard"] = True
        name = self.voice["postprocess_record"]["file"]
        post = json.loads((self.fx.root / name).read_bytes())
        post["sources"].reverse()
        self.voice["postprocess_record"] = self.fx.write(name, post)
        self.all_gates("postprocess sources must match all ordered segment outputs")

    def test_ready_track_needs_one_audio_asset_even_without_a_visual_composite(self):
        asset = next(a for a in self.packet["assets"] if a["id"] == self.voice["asset_id"])
        asset["kind"] = "font"
        self.all_gates("asset_id must reference exactly one audio asset")
        asset["kind"] = "audio"
        self.packet["assets"].append(dict(asset))
        self.all_gates("asset_id must reference exactly one audio asset")

    def test_ready_human_cannot_drop_the_track_or_digest(self):
        self.voice.pop("reuse_record")
        self.voice["voice_type"] = "human"
        ident = self.voice.pop("asset_id")
        self.voice.pop("audio_sha256")
        self.all_gates("asset_id must reference exactly one audio asset")
        self.voice["asset_id"] = ident
        self.all_gates("ready audio_sha256 must match")
        self.voice["audio_sha256"] = "f" * 64
        self.all_gates("ready audio_sha256 must match")

    def test_ready_human_and_reuse_cannot_omit_the_script(self):
        self.voice.pop("script_file")
        self.all_gates("narration script")
        self.voice.pop("reuse_record")
        self.voice["voice_type"] = "human"
        self.voice.pop("script_sha256")
        self.all_gates("narration script")

    def test_generation_path_cannot_escape_and_return_to_its_original_file(self):
        voice, _, _ = self.fx.single_voice_master()
        (self.fx.root / "alias").mkdir()
        voice["generation_record"]["file"] = "alias/../generation.json"
        self.all_gates("generation_record path missing/unsafe")

    def test_ready_track_requires_current_bytes_and_an_audio_stream(self):
        asset = next(a for a in self.packet["assets"] if a["id"] == self.voice["asset_id"])
        (self.fx.root / asset["file"]).write_bytes(b"changed synthetic bytes")
        self.all_gates("source narration evidence hash stale")
        asset.update(self.fx.ref("p.png"))
        self.voice["audio_sha256"] = asset["sha256"]
        self.all_gates("source narration has no audio")

    def test_ready_human_and_local_reuse_cannot_ignore_an_active_postprocess_record(self):
        for kind in ("synthetic", "human"):
            with self.subTest(kind=kind):
                if kind == "human":
                    self.voice.pop("reuse_record")
                self.voice["voice_type"] = kind
                self.voice["postprocess_record"] = {"file": "", "sha256": ""}
                self.all_gates()
                self.voice["postprocess_record"] = {"file": "missing-master.json", "sha256": "a" * 64}
                self.all_gates("postprocess_record requires")

    def test_same_bytes_at_another_path_are_not_the_declared_master(self):
        self.fx.single_voice_master()
        asset = next(a for a in self.packet["assets"] if a["id"] == self.voice["asset_id"])
        duplicate = self.fx.root / "unreviewed-copy.bin"
        duplicate.write_bytes((self.fx.root / asset["file"]).read_bytes())
        asset["file"] = duplicate.name
        self.all_gates("master must reference the narration asset file")

    def test_segment_listening_and_master_cannot_point_away_from_the_actual_track(self):
        self.segmented(mastered=True)
        asset = next(a for a in self.packet["assets"] if a["id"] == self.voice["asset_id"])
        duplicate = self.fx.root / "copy.bin"
        duplicate.write_bytes((self.fx.root / asset["file"]).read_bytes())
        asset["file"] = duplicate.name
        self.all_gates("master must reference the narration asset file")

    def test_pending_template_slots_are_not_inputs_but_partial_claims_still_block(self):
        self.packet["narration"] = pending = {
            "voice_type": "pending", "status": "pending", "script_file": "", "script_sha256": "", "audio_sha256": ""}
        self.assertEqual(fixture.render_gate.preflight(self.packet, self.fx.root, "sample", ["SH1"]), [])
        for key, value, label in (("script_file", "missing.txt", "narration script"),
                                  ("audio_sha256", "f" * 64, "narration audio")):
            with self.subTest(key=key):
                pending[key] = value
                errors = fixture.render_gate.preflight(self.packet, self.fx.root, "sample", ["SH1"])
                self.assertTrue(any(label in e for e in errors), errors)
                pending[key] = ""
