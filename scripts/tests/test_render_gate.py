"""Core render_gate wrapper/child-process regressions with synthetic media; no actual art approval."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from topic_selection_fixture import attach_topic_selection_fixture
import render_gate as gate
from environment_fixture import native_fixture, grant
from stage_checks import Checks, check_stage


class RenderGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.media_tmp = tempfile.TemporaryDirectory()
        cls.media = Path(cls.media_tmp.name) / 'film.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=blue:s=1080x1920:d=0.5:r=10',
                        '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=mono', '-t', '0.5', '-c:v', 'libx264',
                        '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(cls.media)], check=True)
        cls.silent_media = Path(cls.media_tmp.name) / 'silent-film.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-i', str(cls.media), '-map', '0:v:0', '-c:v', 'copy', '-an', str(cls.silent_media)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.media_tmp.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        (self.root / 'baseline.mp4').write_bytes(self.media.read_bytes())
        (self.root / 'approval.txt').write_text('Synthetic approval fixture, no real approval.')
        adapter = self.root / 'adapter.py'
        adapter.write_text('''import argparse, pathlib, shutil, json
p=argparse.ArgumentParser()
for arg in ('episode','phase','shot-ids','output'):p.add_argument('--'+arg,required=True)
a=p.parse_args()
pathlib.Path('invoked.json').write_text(json.dumps(vars(a)))
shutil.copyfile('baseline.mp4',a.output)
''')
        gate.make_lock(self.root / 'skill-lock.json')
        (self.root / 'permission.json').write_text(json.dumps({
            'kind': 'explicit_user_episode_reference', 'source_episode_id': 'SYNTH-OLD',
            'target_episode_id': 'SYNTHETIC', 'scope': 'visuals', 'allowed_aspects': 'synthetic lighting only',
            'user_instruction': 'Synthetic fixture only. Use SYNTH-OLD lighting for SYNTHETIC.'}))
        view = {**self.ref('baseline.mp4'), 'duration': .5, 'ranges': [[0, .5]],
                'method': 'continuous_playback', 'playback_speed': 1, 'watched': True, 'heard': True,
                'reviewer': 'synthetic baseline reviewer', 'capability': 'audiovisual playback',
                'reviewed_at': gate.now(), 'note': 'Synthetic observation only, no actual acceptance.', 'scope': 'approved_film'}
        self.data = {'episode_id': 'SYNTHETIC', 'brief': {'roles': {'producer': 'synthetic producer'}},
                     'shots': [{'id': 'SH1', 'shotbook': {key: 'synthetic concrete ' + key for key in
                          ('claim_support', 'subject', 'action', 'attention_target', 'viewer_takeaway')}}],
                     'execution': {'skill_lock': self.ref('skill-lock.json'), 'entrypoint': self.ref('adapter.py')},
                     'design': {'prior_episode_permissions': [self.ref('permission.json')],
                         'approved_film_reference': {'kind': 'approved_finished_film',
                         'reference_source': 'prior_episode', 'source_episode_id': 'SYNTH-OLD',
                         'approval_reference': 'synthetic approval reference', 'approval_evidence': self.ref('approval.txt'),
                         'approved_media_sha256': view['sha256'], 'applicable_style': 'synthetic same style test', 'viewing': view}},
                     'qa': {'visual_frames': {'status': 'pending', 'animation': {'next_action': 'repair_sample'}}}}
        self.data['shots'][0]['shotbook']['connections'] = {'applicable': False, 'not_applicable_reason': 'Synthetic shape has no connector.', 'links': []}
        self.data['design']['visual_intent'] = {
            'target': 'scientific_realism', 'style_reference': dict(self.ref('baseline.mp4'),
                reference_source='prior_episode', source_episode_id='SYNTH-OLD'),
            'scientific_constraints': 'Synthetic fixture checks records only, not scientific truth.'}
        self.data['shots'][0]['shotbook']['realism'] = {
            'role': 'main', 'medium': 'pure_2d', 'renderer': 'raster_animation',
            'scientific_basis': 'Synthetic blue field, no real scientific claim.',
            'visible_motion': 'Synthetic fixture with no actual motion acceptance.',
            'exception': {'shot_id': 'SH1', 'scope': 'nonrealistic_full_frame_shot',
                          'reason': 'Explicit synthetic test-only exception, no production authorization.',
                          'user_evidence': self.ref('approval.txt')}}
        from origin_fixture import attach_origin_fixture
        attach_origin_fixture(self.data, self.root)
        attach_topic_selection_fixture(self.data)
        native_fixture(self.data, self.root)
        from tests_story_fixture import fixture
        story = fixture(self.root / 'story.txt')
        self.data.setdefault('narration', {}).update(script_file=story.name, script_sha256=gate.file_hash(story))
        self.save()

    def tearDown(self):
        self.tmp.cleanup()

    def ref(self, name):
        return {'file': name, 'sha256': gate.file_hash(self.root / name)}

    def save(self):
        (self.root / 'episode.json').write_text(json.dumps(self.data))

    def run_sample(self, suffix='1'):
        self.save()
        return gate.run_render(self.root / 'episode.json', 'sample', ['SH1'], 'sample' + suffix + '.mp4', 'run' + suffix + '.json')

    def prepared_sample(self):
        self.assertEqual(self.run_sample()[0], 0)
        self.data['execution']['sample_receipt'] = self.ref('run1.json')
        animation = self.data['qa']['visual_frames']['animation']
        animation.update(next_action='expand', viewing={**copy.deepcopy(self.data['design']['approved_film_reference']['viewing']),
             **self.ref('sample1.mp4'), 'scope': 'representative', 'reviewer': 'independent synthetic reviewer', 'reviewed_at': gate.now()},
             independent_review_evidence=self.ref('approval.txt'),
             style_comparison={'status': 'pass', 'actually_compared': True, 'baseline_sha256': self.ref('baseline.mp4')['sha256'],
                 'sample_sha256': self.ref('sample1.mp4')['sha256'], 'observation': 'Synthetic same-style comparison, no actual perception.'})
        self.save()

    def final_data(self):
        self.prepared_sample()
        record = json.loads((self.root / 'run1.json').read_text())
        record['phase'] = 'full'; (self.root / 'full.json').write_text(json.dumps(record))
        self.data['execution']['full_receipt'] = self.ref('full.json')
        self.data['deliverables'] = {'video': 'sample1.mp4'}
        self.data['qa']['reviewed_sha256'] = {'video': record['output']['sha256']}
        review = {**record['output'], 'reviewer': 'independent synthetic reviewer', 'reviewed_at': gate.now()}
        self.data['qa'].update(technical={'status': 'pass'}, audio={'status': 'pass', 'listening': {'headphones': copy.deepcopy(review), 'phone_speaker': copy.deepcopy(review)}})
        self.data['qa']['visual_frames'].update(status='pass', viewing=review)
        return record

    def final_errors(self):
        c = Checks(self.data, self.root); gate.validate_final_execution(c); return c.errors

    def visual_only_baseline(self):
        import struct, zlib
        def chunk(kind, data):
            return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
        png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 2, 2, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(b'\x00' + b'\x00\x00\xff' * 2 + b'\x00' + b'\x00\x00\xff' * 2)) + chunk(b'IEND', b'')
        (self.root / 'frame.png').write_bytes(png)
        view = self.data['design']['approved_film_reference']['viewing']
        view.update(method='frame_samples', scope='approved_film_visual_reference', purpose='appearance_only',
                    heard=False, playback_speed=None, ranges=[], frames=[{'time': .2, 'source_sha256': view['sha256'],
                    'image': self.ref('frame.png'), 'actually_opened': True,
                    'observation': 'Synthetic blue field at this point; no motion or hearing claim.'}])
        return view

    def silent_visual_baseline(self):
        (self.root / 'baseline.mp4').write_bytes(self.silent_media.read_bytes())
        baseline = self.data['design']['approved_film_reference']
        baseline['viewing'].update(self.ref('baseline.mp4'))
        baseline['approved_media_sha256'] = self.ref('baseline.mp4')['sha256']
        self.data['design']['visual_intent']['style_reference'].update(self.ref('baseline.mp4'))
        return self.visual_only_baseline()

    def test_skill_lock_ignores_tests_and_docs_but_tracks_core_scripts_and_skill_md(self):
        fake_skill = self.root / 'fake-skill'
        for rel, content in {
            'config/series-profile.json': '{"version": "1.0.0"}',
            'SKILL.md': '# Core skill\n',
            'scripts/render_gate.py': 'print("v1")\n',
            'tests/test_dummy.py': 'def test_a(): pass\n',
            'scripts/tests/test_inner.py': 'def test_b(): pass\n',
            'references/guide.md': '# Guide\n',
            'README.md': '# Readme\n',
            'AGENTS.md': '# Agents\n',
        }.items():
            p = fake_skill / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding='utf-8')

        snap1 = gate.skill_snapshot(fake_skill)
        self.assertEqual(set(snap1['files']), {'config/series-profile.json', 'SKILL.md', 'scripts/render_gate.py'})

        # Editing/deleting tests and docs must NOT drift tree_sha256
        (fake_skill / 'tests/test_dummy.py').unlink()
        (fake_skill / 'scripts/tests/test_inner.py').write_text('# changed\n', encoding='utf-8')
        (fake_skill / 'references/guide.md').write_text('# updated guide\n', encoding='utf-8')
        (fake_skill / 'README.md').write_text('# updated readme\n', encoding='utf-8')
        (fake_skill / 'AGENTS.md').write_text('# updated agents\n', encoding='utf-8')
        snap2 = gate.skill_snapshot(fake_skill)
        self.assertEqual(snap1['tree_sha256'], snap2['tree_sha256'])

        # Editing core scripts or SKILL.md MUST change tree_sha256
        (fake_skill / 'scripts/render_gate.py').write_text('print("v2")\n', encoding='utf-8')
        snap3 = gate.skill_snapshot(fake_skill)
        self.assertNotEqual(snap1['tree_sha256'], snap3['tree_sha256'])

        (fake_skill / 'scripts/render_gate.py').write_text('print("v1")\n', encoding='utf-8')
        (fake_skill / 'SKILL.md').write_text('# Core skill v2\n', encoding='utf-8')
        snap4 = gate.skill_snapshot(fake_skill)
        self.assertNotEqual(snap1['tree_sha256'], snap4['tree_sha256'])

    def test_changed_skill_bytes_block_even_same_version(self):
        actual = gate.skill_snapshot()
        actual['files']['SKILL.md'] = '0' * 64
        actual['tree_sha256'] = gate.digest(actual['files'])
        with patch.object(gate, 'skill_snapshot', return_value=actual):
            self.assertTrue(any('locked version/hash' in e for e in gate.preflight(self.data, self.root, 'sample', ['SH1'])))

    def test_missing_lock_overwrite_and_inside_skill_blocked(self):
        with self.assertRaises(FileExistsError):
            gate.make_lock(self.root / 'skill-lock.json')
        with self.assertRaises(ValueError):
            gate.make_lock(Path(gate.SKILL_ROOT) / 'must-not-create.json')
        self.data['execution'].pop('skill_lock')
        self.assertEqual(self.run_sample()[0], 1)

    def test_past_approval_alone_never_starts_the_renderer(self):
        self.data['design'].pop('prior_episode_permissions')
        code, record = self.run_sample()
        self.assertEqual(code, 1, record)
        self.assertIn('explicit user permission', str(record['preflight_errors']))
        self.assertFalse((self.root / 'invoked.json').exists())

    def test_stalled_sample_never_invokes_adapter(self):
        self.data['qa']['new_notes'] = [dict(id='join', severity='P1', root_cause='broken link',
                                             note='test the joint', progress=False)]
        code, record = self.run_sample()
        self.assertEqual(code, 1, record)
        self.assertIn('stop_original_method_and_report_to_creator', str(record['preflight_errors']))
        self.assertFalse((self.root / 'invoked.json').exists())

    def test_first_dynamic_sample_runs_without_future_g3(self):
        code, r = self.run_sample()
        self.assertEqual(code, 0)
        self.assertEqual(r['result'], 'rendered_unreviewed')
        self.assertTrue((self.root / 'invoked.json').is_file())
        self.assertEqual(self.data['qa']['visual_frames']['status'], 'pending')

    def test_missing_design_or_tampered_renderer_prevents_child(self):
        self.data['shots'][0]['shotbook'].pop('action')
        self.assertEqual(self.run_sample('bad')[0], 1)
        self.assertFalse((self.root / 'invoked.json').exists())
        self.data['shots'][0]['shotbook']['action'] = 'The synthetic object changes visible state.'
        (self.root / 'adapter.py').write_text('raise RuntimeError("must not run")')
        self.assertEqual(self.run_sample('tampered')[0], 1)
        self.assertFalse((self.root / 'invoked.json').exists())

    def test_full_without_g3_and_sample_does_not_execute(self):
        code, r = gate.run_render(self.root / 'episode.json', 'full', ['SH1'], 'full.mp4', 'full.json')
        self.assertEqual(code, 1)
        self.assertFalse((self.root / 'invoked.json').exists())
        self.assertTrue(any('G3' in e for e in r['preflight_errors']))

    def test_full_invocation_after_sample_uses_same_adapter_and_all_shots(self):
        self.prepared_sample()
        with patch('stage_checks.check_stage', return_value=[]) as g3:
            code, r = gate.run_render(self.root / 'episode.json', 'full', ['SH1'], 'full.mp4', 'full-run.json')
        self.assertEqual(code, 0)
        self.assertEqual(r['phase'], 'full')
        self.assertTrue(all(call.args[2] == 'G3' for call in g3.call_args_list))

    def test_render_preflight_rejects_revoked_story_without_rewriting_script(self):
        import story_gate
        path = story_gate.review_path(self.root / "story.txt")
        review = json.loads(path.read_bytes())
        self.assertEqual(gate.preflight(self.data, self.root, "sample", ["SH1"]), [])
        path.write_text(json.dumps(dict(review, revoked=True)))
        self.assertIn("revoked script review", str(gate.preflight(self.data, self.root, "sample", ["SH1"])))

    def test_preflight_and_verify_use_the_same_impact_contract(self):
        import story_gate
        from review_impact import IMPACT_KEYS
        script = self.root / "story.txt"
        path = story_gate.review_path(script)
        review = json.loads(path.read_bytes())
        valid = dict(issue="Use a shorter connector", severity="P2", impact_checks=dict.fromkeys(IMPACT_KEYS, False),
                     evidence="The full cold read preserves the causal sequence.")
        invalid = (dict(issue="Unassessed risk"), dict(severity="P2", issue="No impact matrix"),
                   dict(valid, evidence="未审"), dict(valid, evidence="Not yet reviewed."),
                   dict(valid, evidence="手机上未能核实"), dict(valid, evidence="Not yet seen"),
                   dict(valid, evidence="未能看到样片"), dict(valid, evidence="Review unavailable"))
        observed = dict(valid, evidence="On full-width and phone replays at 1x the graze was not seen")
        localized = dict(valid, evidence="原速和手机逐段回看，均未看到擦边。")
        for index, item in enumerate((*invalid, observed, localized, valid)):
            with self.subTest(item=item):
                path.write_text(json.dumps(dict(review, impact_version=1, suggestions=[item])))
                revised = self.root / f"revision-{index}.txt"
                revised.write_bytes(script.read_bytes() + b"\n")
                for args in (["verify", script], ["batch-suggestions", path], ["draft", revised, "--base", script]):
                    run = subprocess.run([sys.executable, "-B", story_gate.__file__, *args], capture_output=True)
                    self.assertEqual(run.returncode, 2 if item in invalid else 0, (args[0], run.stderr))
                    if item in invalid:
                        self.assertIn(b"impact_checks", run.stderr)
                errors = gate.preflight(self.data, self.root, "sample", ["SH1"])
                self.assertEqual(bool(errors), item in invalid)
        self.assertFalse((self.root / "invoked.json").exists())

    def test_formal_sample_and_full_reject_rebound_ineligible_receipts(self):
        self.final_data()
        for phase, name in (("sample", "run1.json"), ("full", "full.json")):
            path = self.root / name
            body = json.loads(path.read_bytes())
            for change in (dict(returncode=False), dict(schema_version=True), dict(revoked=True),
                           dict(purpose="G1-A"), dict(internal_only=True)):
                path.write_text(json.dumps(dict(body, **change)))
                ref = self.ref(name)
                self.data["execution"][phase + "_receipt"] = ref
                c = Checks(self.data, self.root)
                gate.validate_receipt(c, ref, phase)
                self.assertTrue(c.errors, (phase, change))
            path.write_text(json.dumps(body))
            self.data["execution"][phase + "_receipt"] = self.ref(name)
        self.assertEqual(self.final_errors(), [])

    def test_final_independent_results_and_no_self_review(self):
        self.final_data()
        self.assertEqual(self.final_errors(), [])
        self.data['qa']['visual_frames']['viewing']['reviewer'] = ' SYNTHETIC PRODUCER '
        self.assertTrue(any('differ from producer' in e for e in self.final_errors()))
        self.data['qa']['visual_frames']['viewing']['reviewer'] = 'independent synthetic reviewer'
        self.data['shots'][0]['shotbook']['action'] = 'Changed underlying action after rendering.'
        self.assertTrue(any('stale full design' in e for e in self.final_errors()))

    def test_child_failure_or_input_mutation_never_records_success(self):
        (self.root / 'asset.txt').write_text('before')
        self.data['assets'] = [{'id': 'A1', **self.ref('asset.txt')}]
        self.data['shots'][0]['asset_ids'] = ['A1']
        with (self.root / 'adapter.py').open('a') as f:
            f.write('\npathlib.Path("asset.txt").write_text("after")\n')
        self.data['execution']['entrypoint'] = self.ref('adapter.py')
        from origin_fixture import attach_origin_fixture
        attach_origin_fixture(self.data, self.root)
        code, r = self.run_sample()
        self.assertEqual(code, 2)
        self.assertTrue(any('input bytes changed' in e for e in r['output_checks']))


if __name__ == '__main__':
    unittest.main()
