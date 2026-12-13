"""Real gate and report entry points on synthetic bytes; no synthesis or rendering."""
from contextlib import redirect_stdout
import io
import json
import sys
import unittest
from unittest.mock import patch

import test_workflow_gate_efficiency as fixture


class VoicePathTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.GatesRegression()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        (self.f.root / "alias").mkdir()
        self.voice = self.f.d["narration"]
        self.audio = next(a for a in self.f.d["assets"] if a["id"] == self.voice["asset_id"])
        self.check_id = 0

    def check_gates(self, expected=None):
        f = self.f
        self.check_id += 1
        # Refresh parent hashes and unrelated synthetic receipts, not just the child.
        fixture.stage_fixture.refresh(f.d)
        f.d["qa"]["shotbook"]["reviewed_sha256"] = fixture.check.shotbook_sha256(f.d)
        f.d["qa"]["topic_alignment"]["reviewed_sha256"] = fixture.check.topic_review_sha256(f.d)
        errors = {"sample": fixture.render_gate.preflight(f.d, f.root, "sample", ["SH1"]),
                  "full": f.full_preflight(), "G3": f.errors("G3")}
        f.write("episode.json", f.d)
        for gate in ("G3", "G5"):
            report = f.root / f"{gate}-{self.check_id}.json"
            argv = ["check_episode.py", str(f.root / "episode.json"), "--stage", gate]
            for extra in ([], ["--report", str(report)]):
                label = "CLI " + gate + (" --report" if extra else "")
                with patch.object(sys, "argv", argv + extra), redirect_stdout(io.StringIO()) as log:
                    code = fixture.check.main()
                errors[label] = [s[7:] for s in log.getvalue().splitlines() if s.startswith("ERROR: ")]
                self.assertEqual(code, int(bool(errors[label])), log.getvalue())
            receipt = json.loads(report.read_bytes())
            self.assertEqual(receipt["errors"], errors["CLI " + gate + " --report"])
            with self.subTest(parity=gate):
                self.assertEqual(receipt["errors"], errors["CLI " + gate])
        for entry, issues in errors.items():
            with self.subTest(entry=entry):
                if expected:
                    self.assertTrue(any(expected in error for error in issues), issues)
                else:
                    self.assertEqual(issues, [])

    def test_nested_aliases_are_rejected_despite_matching_files_and_sha256(self):
        voice, generated, post = self.f.single_voice_master(cloud=True)
        for body, key, label in ((post, "source", "postprocess source"),
                                 (post, "output", "postprocess output"),
                                 (generated, "cloud_evidence", "cloud generation evidence")):
            with self.subTest(key=key):
                ref = body[key]
                original = ref["file"]
                ref["file"] = "alias/../" + original
                self.assertEqual(ref, self.f.ref(ref["file"]))
                voice["postprocess_record"] = self.f.write("post.json", post)
                voice["generation_record"] = self.f.write("generation.json", generated)
                self.check_gates(label + " path missing/unsafe")
                ref["file"] = original

    def test_raw_take_with_blank_slots_can_omit_but_not_alias_a_cloud_job(self):
        voice, generated, _ = self.f.single_voice_master()
        voice["postprocess_record"] = {"file": "", "sha256": ""}
        generated["output"] = {"sha256": voice["audio_sha256"]}
        for job, issue in (({"file": "", "sha256": ""}, None),
                           (self.f.ref("alias/../job.json"), "cloud generation evidence path missing/unsafe")):
            generated["cloud_evidence"] = job
            voice["generation_record"] = self.f.write("generation.json", generated)
            self.check_gates(issue)

    def test_portable_nested_paths_and_digest_only_synthesis_are_valid(self):
        voice, generated, post = self.f.single_voice_master()
        root = self.f.root
        (root / "nested/voice").mkdir(parents=True)
        for ref in (post["source"], post["output"], generated["cloud_evidence"]):
            name = ref["file"]
            ref["file"] = "nested/voice/" + name
            (root / name).rename(root / ref["file"])
        self.audio.update(post["output"])
        generated["output"] = {"sha256": post["source"]["sha256"]}
        voice["postprocess_record"] = self.f.write("nested/voice/post.json", post)
        voice["generation_record"] = self.f.write("nested/voice/generation.json", generated)
        self.check_gates()

    def test_human_script_and_reused_audio_obey_the_same_path_contract(self):
        self.audio["file"] = "alias/../audio.bin"
        self.check_gates("source narration path missing/unsafe")
        self.audio["file"] = "audio.bin"
        self.voice.pop("reuse_record")
        self.voice.update(voice_type="human", script_file="alias/../" + self.voice["script_file"])
        self.check_gates("narration script path missing/unsafe")
