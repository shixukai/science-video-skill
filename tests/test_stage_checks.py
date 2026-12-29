"""Core G1-G7 stage-check smoke regressions; synthetic fixtures never certify real media."""
import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from stage_fixture import gates, upgrade, refresh


class CanonicalStageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        subprocess.run(
            ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
             '-f', 'lavfi', '-i', 'color=c=blue:s=1080x1440:r=2',
             '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=mono', '-t', '1',
             '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(cls.root / 'v.mp4')],
            check=True,
        )
        d = json.loads((Path(__file__).resolve().parents[1] / 'examples/blue-sky/episode.json').read_text())
        d['deliverables'] = {k: 'v.mp4' for k in ('video', 'cover_3_4', 'cover_4_3')}
        d['qa'] = {k: {'status': 'pass', 'note': 'synthetic only'}
                   for k in ('science', 'rights', 'visual_frames', 'audio', 'narration', 'covers', 'shotbook', 'mobile_preview')}
        d['qa']['mobile_preview'].update(platform='synthetic', account='synthetic')
        d['qa']['comprehension'] = {'status': 'editor_reviewed', 'note': 'synthetic only'}
        d['qa']['reviewed_sha256'] = {k: gates.file_digest(cls.root / 'v.mp4') for k in d['deliverables']}
        cls.base = upgrade(d, cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.d = copy.deepcopy(self.base)

    def errors(self, stage='G6'):
        return gates.check_stage(self.d, self.root, stage)

    def rejects(self, part, stage='G6'):
        errs = self.errors(stage)
        self.assertTrue(any(part in e for e in errs), errs)

    def test_valid_passes_g1_through_g7(self):
        for stage in ('G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'G7'):
            with self.subTest(stage=stage):
                self.assertEqual(self.errors(stage), [])

    def test_g1_shot_order_change_invalidates_paper_review(self):
        self.d['shots'].reverse()
        self.rejects('stale context', 'G1')

    def test_no_g2_blocks_g3(self):
        self.d['qa']['gates']['G2']['status'] = 'not_reviewed'
        self.rejects('G2 not passed', 'G3')

    def test_missing_or_failed_expansion_blocks_g3(self):
        self.d['qa']['visual_frames']['animation'].pop('next_action')
        self.rejects('next_action', 'G3')
        self.d['qa']['visual_frames']['animation']['next_action'] = 'expand'
        self.d['qa']['visual_frames']['status'] = 'fail'
        self.d['qa']['visual_frames']['failures'] = [{'id': 'F', 'scope': 'whole_episode', 'note': 'known', 'status': 'open'}]
        self.rejects('blocks expansion', 'G3')

    def test_repair_sample_not_deadlocked_on_g3_but_blocks_g6(self):
        self.d['qa']['visual_frames']['animation']['next_action'] = 'repair_sample'
        self.d['qa']['visual_frames']['status'] = 'fail'
        self.d['qa']['visual_frames']['failures'] = [{'id': 'F', 'scope': 'whole_episode', 'note': 'known', 'status': 'open'}]
        self.assertEqual(self.errors('G3'), [])
        self.rejects('known failure blocks', 'G6')

    def test_unrecognized_method_unheard_or_range_gap_rejected(self):
        self.d['qa']['visual_frames']['animation']['viewing']['method'] = 'sampled_frames'
        self.rejects('recognized actual inspection method')
        self.d = copy.deepcopy(self.base)
        self.d['qa']['shotbook']['viewing']['heard'] = False
        self.rejects('actual viewing and listening')
        self.d = copy.deepcopy(self.base)
        self.d['qa']['shotbook']['viewing']['watched'] = False
        self.rejects('actual viewing and listening')
        self.d = copy.deepcopy(self.base)
        self.d['qa']['visual_frames']['animation']['viewing']['ranges'] = [[0.2, 1]]
        self.rejects('range gap')
        self.d = copy.deepcopy(self.base)
        self.d['qa']['visual_frames']['viewing']['playback_speed'] = True
        self.rejects('continuous_playback requires playback_speed=1')

    def test_same_agent_review_identity_or_task_blocked_at_g5(self):
        self.d['qa']['expression_review']['reviewer'] = self.d['qa']['explanation_review']['reviewer']
        self.rejects('must not reuse the same reviewer', 'G5')
        self.d = copy.deepcopy(self.base)
        for name in ('explanation_review', 'expression_review'):
            self.d['qa'][name]['review_task_id'] = 'same-task'
        self.rejects('must not reuse the same review_task_id', 'G5')

    def test_plan_audio_or_media_hash_change_invalidates_review(self):
        self.d['shots'][0]['visual_note'] = 'changed'
        self.rejects('stale stage context')
        self.d = copy.deepcopy(self.base)
        self.d['narration']['audio_sha256'] = '0' * 64
        self.rejects('stale animation')
        self.d = copy.deepcopy(self.base)
        self.d['qa']['visual_frames']['animation']['viewing']['sha256'] = '0' * 64
        self.rejects('hash stale')

    def test_missing_listening_design_approval_or_caption_checks_rejected(self):
        self.d['qa']['audio']['environments'] = []
        self.d['qa']['audio']['listening'] = {}
        self.rejects('at least one actual listening environment required', 'G5')
        self.d = copy.deepcopy(self.base)
        self.d['design']['approval']['status'] = 'fail'
        refresh(self.d)
        self.rejects('design approval missing/failed', 'G3')
        self.d = copy.deepcopy(self.base)
        # 2.9.0: empty/omitted actual_contrast_checks is advisory; missing caption note or malformed contrast still blocks.
        self.d['qa']['captions']['actual_contrast_checks'] = []
        self.assertEqual(gates.check_stage(self.d, self.root, 'G5'), [])
        self.d['qa']['captions']['note'] = ''
        self.rejects('caption actual note required')
        self.d = copy.deepcopy(self.base)
        self.d['qa']['captions']['actual_contrast_checks'] = [{'ratio': 3.0, 'unrounded': False}]
        self.rejects('unrounded actual contrast measurement required')

    def test_offline_separated_av_and_single_local_audio_pass_g2_g3_g5_and_retest(self):
        # Positive 1: Honest offline Codex separated/frame+audio inspection + single local_audio_review (no physical devices)
        self.d['qa']['shotbook']['viewing']['method'] = 'separated_av_inspection'
        self.d['qa']['shotbook']['viewing'].pop('playback_speed', None)
        self.d['qa']['shotbook']['viewing']['note'] = 'Offline frame-by-frame inspection plus decoded WAV audio check across 0-1s.'
        self.d['qa']['visual_frames']['animation']['viewing']['method'] = 'frame_and_audio_inspection'
        self.d['qa']['visual_frames']['animation']['viewing'].pop('playback_speed', None)
        self.d['qa']['visual_frames']['animation']['viewing']['note'] = 'Inspected full animation frames and separate audio track across 0-1s.'
        self.d['qa']['visual_frames']['viewing']['method'] = 'separated_av_inspection'
        self.d['qa']['visual_frames']['viewing'].pop('playback_speed', None)
        self.d['qa']['visual_frames']['viewing']['note'] = 'Full-range offline separated visual and audio inspection on final export.'
        for lane, m in (('explanation_review', 'separated_av_inspection'), ('expression_review', 'frame_and_audio_inspection')):
            self.d['qa'][lane]['viewing']['method'] = m
            self.d['qa'][lane]['viewing'].pop('playback_speed', None)
            self.d['qa'][lane]['viewing']['note'] = f'Independent {lane} full-range offline visual + audio check across 0-1s.'
            self.d['qa'][lane]['note'] = f'Independent {lane} verified causal steps and alignment across 0-1s.'
        local_listen = copy.deepcopy(self.d['qa']['audio']['listening']['headphones'])
        local_listen['method'] = 'local_audio_inspection'
        local_listen.pop('playback_speed', None)
        local_listen['note'] = 'Offline decoded PCM listening review confirmed clear speech and clean mix across 0-1s.'
        self.d['qa']['audio']['environments'] = ['local_audio_review']
        self.d['qa']['audio']['listening'] = {'local_audio_review': local_listen}
        for gate_name, cm in (('G2', 'local_audio_inspection'), ('G3', 'separated_audio_inspection'), ('G5', 'local_audio_review')):
            self.d['qa']['audio']['continuity'][gate_name]['method'] = cm
        # Audio failure resolved under single local_audio_review
        self.d['qa']['visual_frames']['failures'] = [{
            'id': 'AUD-1',
            'scope': 'audio',
            'note': 'Initial synthetic audio seam note',
            'status': 'resolved',
            'resolution': {
                'scope': 'full_episode',
                'context_sha256': gates.context_sha256(self.d, 'G5'),
                'sha256': self.d['qa']['reviewed_sha256']['video'],
                'evidence': 'Rechecked full decoded audio track under local_audio_review; seam clean.',
            },
        }]
        refresh(self.d)
        # Re-bind resolution context_sha256 after refresh
        self.d['qa']['visual_frames']['failures'][0]['resolution']['context_sha256'] = gates.context_sha256(self.d, 'G5')
        for stage in ('G2', 'G3', 'G5'):
            with self.subTest(stage=stage):
                self.assertEqual(self.errors(stage), [])
        # Failure retest using separated_av_inspection (normal_speed_continuous_av=False)
        import feedback_guard
        change_path = self.root / 'change_offline.txt'
        change_path.write_text('Adjusted animation keyframe curve for offline retest fixture.', encoding='utf-8')
        change_ref = {'file': 'change_offline.txt', 'sha256': gates.file_digest(change_path)}
        reg_doc = {
            'rule_id': 'offline-retest-fixture-v1',
            'rule_version': '2.8.6',
            'change_sha256': change_ref['sha256'],
            'exit_code': 0,
            'result': 'tests_pass',
            'command': 'python -m unittest tests/test_stage_checks.py',
            'executed': True,
        }
        reg_path = self.root / 'reg_offline.json'
        reg_path.write_text(json.dumps(reg_doc), encoding='utf-8')
        fb_item = {
            'feedback_id': 'FB-OFFLINE-1',
            'contract_version': 1,
            'origin': 'user',
            'received_at': '2026-12-28T00:00:00Z',
            'source_ref': 'synthetic feedback note',
            'original_feedback': 'Motion timing looked slightly uneven at 0.4s.',
            'media_version': 'v1',
            'media_sha256': '1' * 64,
            'scope': 'whole_episode',
            'scope_kind': 'whole_episode',
            'time_range_s': [0.0, 1.0],
            'applies_to_gates': ['G3', 'G5'],
            'dimensions': {'motion': {'status': 'fail', 'note': 'uneven motion timing'}},
            'what_changes': 'Smoothed motion curve across 0-1s.',
            'repair_time_range_s': [0.0, 1.0],
            'repair_artifacts': [{'file': 'v.mp4', 'sha256': self.d['qa']['reviewed_sha256']['video']}],
            'status': 'resolved',
            'skill_update': {
                'disposition': 'execution_fix',
                'proposed_change': 'Adjusted animation keyframe curve.',
                'status': 'implemented',
                'rule_id': 'offline-retest-fixture-v1',
                'rule_version': '2.8.6',
                'change_evidence': change_ref,
                'regression_evidence': [{'file': 'reg_offline.json', 'sha256': gates.file_digest(reg_path)}],
            },
        }
        retest_doc = {
            'feedback_id': 'FB-OFFLINE-1',
            'feedback_context_sha256': feedback_guard.feedback_context_sha256(fb_item),
            'scope_kind': 'whole_episode',
            'scope': 'full_episode',
            'source_time_range_s': [0.0, 1.0],
            'scope_mapping': '0-1s original maps to 0-1s repaired full export',
            'media_sha256': self.d['qa']['reviewed_sha256']['video'],
            'status': 'pass',
            'ranges': [[0.0, 1.0]],
            'actual_viewed': True,
            'normal_speed_continuous_av': False,
            'method': 'separated_av_inspection',
            'reviewer': 'offline-codex-reviewer',
            'observation': 'Checked repaired frames and aligned audio across 0-1s; motion curve is smooth.',
            'dimension_results': {'motion': {'status': 'pass', 'observation': 'Motion timing is smooth across 0-1s.'}},
        }
        retest_path = self.root / 'retest_offline.json'
        retest_path.write_text(json.dumps(retest_doc), encoding='utf-8')
        fb_item['retest_evidence'] = [{'file': 'retest_offline.json', 'sha256': gates.file_digest(retest_path)}]
        self.d['qa']['feedback'] = [fb_item]
        self.d['qa']['feedback_expected_ids'] = ['FB-OFFLINE-1']
        legacy_fail = {'id': 'VIS-1', 'scope': 'whole_episode', 'note': 'Prior motion roughness', 'status': 'resolved', 'feedback_id': 'FB-OFFLINE-1'}
        legacy_fail['resolution'] = {
            'binding_version': 2,
            'feedback_id': 'FB-OFFLINE-1',
            'legacy_failure_sha256': gates.legacy_failure_sha256(legacy_fail),
            'scope': 'full_episode',
            'context_sha256': gates.context_sha256(self.d, 'G5'),
            'sha256': self.d['qa']['reviewed_sha256']['video'],
            'evidence': 'Retested via separated_av_inspection on repaired full export.',
        }
        self.d['qa']['visual_frames']['failures'] = [legacy_fail]
        refresh(self.d)
        self.d['qa']['visual_frames']['failures'][0]['resolution']['context_sha256'] = gates.context_sha256(self.d, 'G5')
        self.assertEqual(self.errors('G5'), [])

    def test_placeholder_or_withheld_viewing_notes_strictly_rejected(self):
        for bad_note in ('未能看到样片', 'Looks fine', 'Review unavailable', '未实看也未实听'):
            with self.subTest(note=bad_note):
                self.d = copy.deepcopy(self.base)
                self.d['qa']['visual_frames']['viewing']['note'] = bad_note
                self.rejects('concrete actual inspection note required', 'G5')
        for bad_note in ('未能看到样片', 'Looks fine'):
            with self.subTest(lane_note=bad_note):
                self.d = copy.deepcopy(self.base)
                self.d['qa']['explanation_review']['note'] = bad_note
                self.rejects('concrete actual review note required', 'G5')

    def test_unsafe_path_and_deprecated_or_expired_asset_rejected(self):
        self.d['qa']['gates']['G1']['evidence'][0]['file'] = '../outside'
        self.rejects('path missing/unsafe')
        self.d = copy.deepcopy(self.base)
        self.d['assets'][0]['catalog']['stage'] = 'deprecated'
        refresh(self.d)
        self.rejects('catalog state blocks')
        self.d = copy.deepcopy(self.base)
        self.d['assets'][0]['catalog']['rights']['expires_on'] = '2000-01-01'
        refresh(self.d)
        self.rejects('rights expired')

    def test_model_catalog_accepts_current_and_retired_ids_only(self):
        catalog = next(a['catalog'] for a in self.d['assets'] if a['kind'] == 'simulation')
        for rule in ('deduplicated-asset-catalog-and-optional-model-reuse',
                     'deduplicated-asset-catalog-and-reuse-first', 'unknown-model-rule'):
            with self.subTest(rule=rule):
                catalog['rules'] = [rule]
                checks = gates.Checks(self.d, self.root)
                checks.asset_catalog([], representative=False)
                if rule == 'unknown-model-rule':
                    self.assertTrue(any('rules required/unknown' in e for e in checks.errors))
                else:
                    self.assertEqual(checks.errors, [])

    def test_changed_bundle_blocks_release_at_g6(self):
        self.d['title'] = 'changed'
        self.rejects('release approval stale', 'G6')

    def test_unconfirmed_publication_blocks_g7(self):
        self.d['qa']['publication']['state'] = 'submitted_unknown'
        self.rejects('publication not confirmed', 'G7')


if __name__ == '__main__':
    unittest.main()
