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

    def test_offline_separated_av_cannot_sign_g2_g3_g5_or_retest(self):
        # Diagnostic only: Honest offline Codex separated/frame+audio inspection + single local_audio_review (no physical devices)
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
                self.rejects('continuous 1x playback',stage)
        self.d = copy.deepcopy(self.base)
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
        self.rejects('actual audiovisual sample inspection required', 'G5')
        retest_doc.update(independent=True, heard=True, method='continuous_playback',
                          normal_speed_continuous_av=True, playback_speed=1)
        retest_path.write_text(json.dumps(retest_doc), encoding='utf-8')
        fb_item['retest_evidence'][0]['sha256'] = gates.file_digest(retest_path)
        fb_item['next_similar_case'] = {'status': 'pending'}
        self.d['qa']['feedback_sources'] = [dict(feedback_id=fb_item['feedback_id'],
                                             source_ref=fb_item['source_ref'], origin='user')]
        self.assertEqual(self.errors('G5'), [])
        qa = self.d['qa']
        source = qa['feedback_sources'][0]
        qa['corrections'] = [dict(source, status='open', dimensions=fb_item['dimensions'], progress=False)]
        self.rejects('active feedback source conflicts', 'G5')
        self.rejects('stop_original_method_and_report_to_creator', 'G5')
        qa['corrections'] = []
        fb_item['next_similar_case'] = dict(status='verified', evidence=fb_item['retest_evidence'][0])
        self.rejects('different actual comparable case', 'G5')
        del fb_item['next_similar_case']
        fb_item['applies_to_gates'] = ['G2']
        retest_doc['feedback_context_sha256'] = feedback_guard.feedback_context_sha256(fb_item)
        retest_path.write_text(json.dumps(retest_doc), encoding='utf-8')
        fb_item['retest_evidence'][0]['sha256'] = gates.file_digest(retest_path)
        self.assertEqual(self.errors('G2'), [])
        other = self.root/'other-repair.mp4'
        other.write_bytes((self.root/'v.mp4').read_bytes() + bytes([0,0,0,8]) + b'free')
        retest_doc['media_sha256'] = gates.file_digest(other)
        fb_item['repair_artifacts'] = [dict(file=other.name,sha256=retest_doc['media_sha256'])]
        retest_path.write_text(json.dumps(retest_doc), encoding='utf-8')
        fb_item['retest_evidence'][0]['sha256'] = gates.file_digest(retest_path)
        self.rejects('stale retest cannot approve current media', 'G2')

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


    def test_signed_playback_boundaries_and_distinct_people(self):
        for method, speed, ranges in (
                ('segmented_av_inspection', 2, [[0, .5], [.5, 1]]),
                ('continuous_playback', 1, [[0, .5], [.5, 1]]),
                ('continuous_playback', 2, [[0, 1]]),
                ('continuous_playback', 1, [[.01, 1]]),
                ('continuous_playback', 1, [[0, .96]])):
            with self.subTest(method=method, speed=speed, ranges=ranges):
                self.d['qa']['shotbook']['viewing'].update(method=method, playback_speed=speed, ranges=ranges)
                self.assertTrue(self.errors('G2'))
        self.d = copy.deepcopy(self.base)
        q = self.d['qa']
        q['shotbook']['viewing']['note'] = '实际未听到声音，仅核对波形'
        self.rejects('actual uninterrupted perception', 'G2')
        q['shotbook']['viewing']['note'] = '未听到明显杂音，接缝自然'
        q['audio']['environments'] = ['headphones']
        del q['audio']['listening']['phone_speaker']
        self.assertEqual(self.errors('G5'), [])
        q['audio']['listening']['headphones'].update(method='digital_audio_inspection', playback_speed=1)
        self.rejects('continuous 1x', 'G5')
        q['audio']['listening']['headphones']['method'] = 'continuous_playback'
        q['expression_review']['reviewer_kind'] = 'human'
        q['expression_review']['reviewer'] = q['explanation_review']['reviewer'].upper() + '\u200b'
        self.rejects('must not reuse the same reviewer', 'G5')
        q['expression_review']['reviewer'] = self.d['brief']['roles']['producer']
        self.rejects('independent lane reviewer', 'G5')

    def test_active_holds_override_pass_and_survive_complete_sample(self):
        q = self.d['qa']
        for gate, parent in (('G2', 'shotbook'), ('G5', 'visual_frames')):
            with self.subTest(gate=gate):
                q['gates'][gate]['missing_evidence'] = True
                self.rejects('qa.gates.' + gate, gate)
                del q['gates'][gate]['missing_evidence']
                view = q[parent]['viewing']
                for denial in ('未听', 'no actual listening'):
                    view['capability'] = denial
                    self.rejects('actual uninterrupted perception', gate)
                view.update(capability='实看实听', note='未听见杂音，接缝清晰')
                self.assertEqual(self.errors(gate), [])
        for row in (q['audio']['continuity']['G3'], q['presentation_text']['G3']):
            row['blockers'] = ['unresolved']
            self.rejects('G3 active review', 'G3')
            del row['blockers']
        q['audio']['continuity']['G3']['criteria']['joins']['missing_evidence'] = True
        self.rejects('qa.audio.continuity.G3.criteria', 'G5')

    def test_scoped_capability_and_parent_child_agreement(self):
        q = self.d['qa']
        rough = q['shotbook']['viewing']
        rough.update(visual_review_capable=True, audio_review_capable=True)
        for declaration in ('仅画面，无音频能力', '只能读画面', '只听音轨', '无从确认',
                            'video only', 'AV playback without audio', 'unknown device'):
            rough['capability'] = declaration
            with self.subTest(capability=declaration):
                self.rejects('affirmative playback capability', 'G2')
        del rough['capability']
        rough['note']='未听到旁白爆音，接缝自然'
        self.assertEqual(self.errors('G2'), [])
        del rough['audio_review_capable']
        self.rejects('affirmative playback capability', 'G2')
        rough['capability']='具备完整视听能力'
        for key, flag, child in (('expression_review','watched',False),
                                 ('explanation_review','actually_heard',True),
                                 ('visual_frames','actual_viewed',False)):
            with self.subTest(role=key,flag=flag):
                parent=q[key]
                row=parent['viewing'] if child else parent
                row[flag]=False
                other=parent if child else parent['viewing']
                other.setdefault(flag,True)
                self.rejects('qa.'+key+'.viewing','G5')
                row[flag]=True
        self.assertEqual(self.errors('G5'), [])

    def prepare_no_sample(self):
        d, q, root = self.d, self.d['qa'], self.root
        from tests_story_fixture import fixture
        fixture(root/'script.txt')
        v=q['shotbook']['viewing']
        from PIL import Image
        Image.new("RGB",(80,80)).save(root/"ref.png")
        d['design']['approved_film_reference']=dict(kind='initial_style_reference',reference_source='current_episode',reference=dict(file='ref.png',sha256=gates.file_digest(root/'ref.png'),reference_source='current_episode'),actually_opened=True, selection_reason='synthetic fixture style',applicable_style='synthetic material test',observation='synthetic edge lighting',reviewer='synthetic fixture reviewer',reviewed_at=v['reviewed_at'])
        q['visual_frames']['animation'] = {}
        # An untouched template receipt must not commission a representative sample.
        d['execution']['sample_receipt'] = {'file': '', 'sha256': ''}
        refresh(d)
        q['visual_frames'].pop('animation')
        q['gates'].pop('G3')

    def test_conditional_sample_through_full_preflight_and_release(self):
        import render_gate
        self.prepare_no_sample()
        d, q, root = self.d, self.d['qa'], self.root
        ids = [shot['id'] for shot in d['shots']]
        self.assertEqual(render_gate.preflight(d, root, 'full', ids), [])
        self.assertEqual(self.errors('G7'), [])
        for branch, owner in (('audio.continuity', q['audio']['continuity']),
                              ('presentation_text', q['presentation_text'])):
            saved = owner['G3']
            for hold in (dict(status='failed', blockers=['open']), dict(status='failed'),
                         dict(status='pass', blockers=['open']), dict(status='pending', missing_evidence=True)):
                with self.subTest(branch=branch, hold=hold):
                    owner['G3'] = hold
                    expected = 'qa.' + branch + '.G3'
                    self.assertIn(expected, str(render_gate.preflight(d, root, 'full', ids)))
                    self.rejects(expected, 'G4')
            owner['G3'] = saved
        q['presentation_text']['G3'] = dict(status='pending')
        q['audio']['continuity']['G3'] = dict(status='not_reviewed')
        self.assertEqual(render_gate.preflight(d, root, 'full', ids), [])
        q['visual_frames']['failures'] = [dict(id='closed', status='resolved', scope='segment',
            note='synthetic previous failure', resolution=dict(evidence='synthetic closure',
            context_sha256=gates.context_sha256(d,'G5'), sha256=q['reviewed_sha256']['video']))]
        self.assertEqual(self.errors('G7'), [])
        q['visual_frames']['failures'][0]['resolution']['sha256'] = '0' * 64
        self.rejects('failure resolution stale', 'G5')
        q['visual_frames']['failures'] = []
        failed = dict(status='failed',blockers=['unresolved'])
        for item in (dict(subject_motion=dict(object_result_review=failed)),
                     dict(subject_motion=dict(object_result_review=dict(units=[dict(missing_evidence=True)]))),
                     dict(connection_review=dict(links=[failed])),
                     dict(composite_review=dict(shots=[dict(checks=[dict(status='open')])]))):
            q['visual_frames']['animation'] = item
            self.assertIn('qa.visual_frames.animation.', str(render_gate.preflight(d,root,'full',ids)))
            self.rejects('qa.visual_frames.animation.', 'G5')
        q['visual_frames']['animation']=dict(status='pending', subject_motion=dict(
            object_result_review=dict(status='pending',units=[],history=[failed])),review_history=[failed])
        self.assertEqual(render_gate.preflight(d,root,'full',ids), [])
        self.assertEqual(self.errors('G5'), [])
        q['visual_frames']['animation'] = dict(subject_motion=dict(status='failed'))
        self.assertIn('qa.visual_frames.animation.subject_motion', str(render_gate.preflight(d, root, 'full', ids)))
        del q['visual_frames']['animation']
        d['brief']['sample_required'] = True
        self.rejects('G3 not passed', 'G5')
        self.assertIn('G3 not passed', str(render_gate.preflight(d, root, 'full', ids)))
        del d['brief']['sample_required']
        q['gates']['G3'] = dict(status='blocked', required=False)
        self.rejects('G3 not passed', 'G4')
        del q['gates']['G3']
        q['visual_frames']['failures'] = [dict(id='X', status='open', scope='segment', note='unreadable')]
        self.rejects('failure blocks expansion', 'G4')
        q['visual_frames']['failures'] = []
        q['gates']['G2']['status'] = 'pending'
        self.assertIn('G2 not passed', str(render_gate.preflight(d, root, 'full', ids)))

    def test_local_recheck_on_decoded_candidate_and_actual_joins(self):
        import contextlib, io, sys
        from unittest import mock
        import check_episode, deliver_episode
        from stage_fixture import technical_packet
        from environment_fixture import native_fixture
        from tests.test_check_episode import PROJECT, paper

        def packet(root, prior):
            root.mkdir()
            (root/'topic-anchor.json').write_bytes((PROJECT/'examples/blue-sky/topic-anchor.json').read_bytes())
            plan = copy.deepcopy(paper)
            native_fixture(plan, root)
            return technical_packet(root, plan, check_episode, three_shots=True, prior=prior)

        self.root = self.root / 'local-pair'
        self.d = packet(self.root, False)
        base = copy.deepcopy(self.d)
        prior = packet(self.root/'prior', True)
        q, oq = self.d['qa'], prior['qa']
        priorpath = self.root/'prior'/'episode.json'
        priorpath.write_text(json.dumps(prior))
        q['gates']['G5']['local_recheck']=dict(prior=dict(file='prior/episode.json',sha256=gates.file_digest(priorpath)),media_sha256=q['reviewed_sha256']['video'],change_scope='local',lanes=['expression'],dependencies=[],context_evidence='Only the rim finish changed in the last shot.',unchanged_explanation='The marked contact and direction remain identical.')
        for parent in ('visual_frames','expression_review'):
         q[parent]['viewing'].update(method='scoped_recheck',ranges=[[.6,1]])
        q['explanation_review']['viewing'].update(method='unchanged_reuse',ranges=[],watched=False,heard=False,
                                                  actual_viewed=False, actually_heard=False)
        q['audio']['listening']['headphones'].update(method='unchanged_reuse',ranges=[],watched=False,
                                                     heard=False, actual_viewed=False, actually_heard=False)

        def receipt(packet, stage, tag, cause=None):
            report = packet.parent / f'{stage}-{tag}.json'
            argv = ['check_episode.py', str(packet), '--stage', stage, '--report', str(report)]
            with mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()):
                code = check_episode.main()
            result = json.loads(report.read_text(encoding='utf8'))
            self.assertEqual(code, int(bool(cause)), result['errors'])
            if cause:
                self.assertIn(cause, str(result['errors']))
            if stage != 'delivery':
                return
            master = packet.parent / 'master.mp4'
            tracked = {'materials/records/'+p.relative_to(packet.parent).as_posix(): p
                       for p in packet.parent.rglob('*') if p.is_file()}
            def candidate():
                return deliver_episode._validate_release_candidate_qa([report], episodes=[packet], masters=[master])
            def release():
                return deliver_episode._gate_status([report], [packet], [master], release=True, force=False,
                    covers=[], tracked=tracked, voice_bindings={packet.name:{}}, bind_inputs=True)
            if cause:
                for call in (candidate, release):
                    with self.assertRaisesRegex(ValueError, 'Latest G5/delivery receipt'):
                        call()
            else:
                self.assertEqual(candidate(), [])
                self.assertEqual(release(), ('local_checks_pass', []))

        def compare(gate, tag, cause=None):
            priorpath.write_text(json.dumps(prior))
            original = priorpath.read_bytes()
            q['gates'][gate]['local_recheck']['prior']['sha256'] = gates.file_digest(priorpath)
            current = self.root / 'current.json'
            current.write_text(json.dumps(self.d))
            for packet in (priorpath, current):
                receipt(packet, gate, tag, cause)
                if gate == 'G5':
                    receipt(packet, 'delivery', tag, cause)
            self.assertEqual(priorpath.read_bytes(), original)

        steps = oq['visual_frames']['process_steps']
        self.assertEqual(len(steps), 2)
        oq['visual_frames']['process_steps'] = []
        compare('G5', 'missing', 'full primary explanation evidence incomplete')
        oq['visual_frames']['process_steps'] = steps
        compare('G5', 'complete')
        # A live candidate cannot rely on the success receipt after a source disappears.
        priorpath.rename(priorpath.with_suffix('.held'))
        try:
            with self.assertRaisesRegex(ValueError, 'Current G5 local reuse blocked'):
                deliver_episode._validate_release_candidate_qa([self.root/'delivery-complete.json'],
                    episodes=[self.root/'current.json'], masters=[self.root/'master.mp4'])
        finally:
            priorpath.with_suffix('.held').rename(priorpath)
        q['explanation_review']['viewing']['note']='本次没有实听新版、复用旧证'
        self.assertEqual(self.errors('G5'), [])
        src_ref=q['gates']['G5']['local_recheck']['prior']
        q['expression_review']['viewing']['worker_id']='shared'
        for field in ('step','self_review','worker_id','audio','motion','refs','issue','chain'):
            with self.subTest(field=field):
                rejected=copy.deepcopy(prior)
                lane=rejected['qa']['explanation_review']
                if field=='step': lane['steps'][0]['status']='fail'
                if field=='self_review': lane['self_review']=True
                if field=='worker_id': lane['viewing']['worker_id']='shared'
                if field=='audio': del rejected['qa']['audio']
                if field=='motion': rejected['qa']['visual_frames']['motion']['status']='failed'
                if field=='refs': rejected['qa']['gates']['G5']['review_refs']=[]
                if field=='chain': rejected['qa']['gates']['G5']['local_recheck']=copy.deepcopy(q['gates']['G5']['local_recheck'])
                if field=='issue':
                    rejected['qa']['open_issues']=[dict(id='wrong',severity='P0',category='false_causality',
                        shot_ids=['SH1'], issue='wrong force direction')]
                priorpath.write_text(json.dumps(rejected))
                src_ref['sha256']=gates.file_digest(priorpath)
                self.rejects('require complete playback', 'G5')
        priorpath.write_text(json.dumps(prior))
        src_ref['sha256']=gates.file_digest(priorpath)
        q['expression_review']['viewing']['ranges'] = [[2/3, 1]]
        self.rejects('adjacent join', 'G5')
        q['expression_review']['viewing']['ranges'] = [[.6, 1]]
        local = q['gates']['G5']['local_recheck']
        for flag in ('timing_changed', 'major_change', 'global_mix'):
            local[flag] = True
            self.rejects('require complete playback', 'G5')
            del local[flag]
        local['lanes'].append('explanation')
        self.rejects('affected responsibility', 'G5')
        local['prior']['sha256'] = '0' * 64
        self.rejects('hash stale', 'G5')

        # The same source-gate contract governs rough-cut reuse.
        self.d=base
        q=self.d['qa']
        q['shotbook']['viewing'].update(method='scoped_recheck',ranges=[[.6,1]])
        q['audio']['continuity']['G2'].update(method='unchanged_reuse',ranges=[],actual_viewed=False,actually_heard=False)
        ref=dict(file='prior/episode.json')
        q['gates']['G2']['local_recheck']=dict(prior=ref, media_sha256=q['shotbook']['viewing']['sha256'],
            change_scope='local',lanes=['roughcut'],dependencies=[],context_evidence='Last shot rim finish only.')
        compare('G2', 'complete')
        oq['gates']['G2']['review_refs']=[]
        compare('G2', 'missing', 'required QA references missing')
        oq['gates']['G2']['local_recheck'] = copy.deepcopy(q['gates']['G2']['local_recheck'])
        priorpath.write_text(json.dumps(prior))
        ref['sha256']=gates.file_digest(priorpath)
        self.rejects('original uninterrupted source required','G2')

    def test_sample_and_g2_share_retry_stops_across_issue_lists(self):
        import render_gate
        self.prepare_no_sample()
        d, q = self.d, self.d['qa']
        ids = [s['id'] for s in d['shots']]
        item = dict(id='X',severity='P1',root_cause='drive missing',note='check contact',round_id='1')
        q['new_notes'] = [item]
        def sample():
            return render_gate.preflight(d, self.root, 'sample', ids)
        self.assertEqual(sample(), [])
        self.assertEqual(self.errors('G2'), [])
        item['progress'] = False
        self.assertIn('stop_original_method_and_report_to_creator', str(sample()))
        self.rejects('stop_original_method_and_report_to_creator', 'G2')
        del item['progress']
        q['review_history']=[dict(round_id='1',new_notes=[dict(item)],open_issues=[dict(item)])]
        item['round_id']='2'
        self.assertIn('escalate_root_cause_and_change_method', str(sample()))
        item.update(method_changed=True,analysis='incorrect lever angle',new_evidence='new contact trace',evidence_verified=True)
        self.assertEqual(sample(), [])
        peer=dict(id='peer',severity='P1',root_cause=item['root_cause'],round_id='2',note='same risk')
        for order in ([item, peer], [peer, item]):
            q['new_notes']=order
            self.assertEqual(sample(), [])
            self.assertEqual(self.errors('G2'), [])
        peer['progress']=False
        self.assertIn('stop_original_method_and_report_to_creator', str(sample()))
        q['new_notes']=[item]
        q['review_history'].append(dict(round_id='2',open_issues=[dict(item)]))
        item.update(round_id='3',new_evidence='different contact trace')
        self.assertIn('stop_original_method_and_report_to_creator', str(sample()))
        self.rejects('stop_original_method_and_report_to_creator', 'G2')

    def test_known_source_survives_empty_lists_and_retry_stops(self):
        q = self.d['qa']
        q.update(feedback=[], feedback_expected_ids=[])
        self.assertEqual(self.errors('G5'), [])
        index = self.root/'feedback-sources.json'
        try:
            source = dict(feedback_id='C1', source_ref='synthetic-issue', origin='self_check')
            index.write_text(json.dumps(dict(episode_id=self.d['episode_id'], feedback_sources=[source])))
            self.rejects('known feedback source missing', 'G5')
        finally:
            index.unlink(missing_ok=True)
        q['review_history'] = [dict(id='F', round_id=str(i), root_cause='lost drive') for i in (1, 2, 3)]
        q['open_issues'] = [dict(id='F', root_cause='renamed', round_id='3', method_changed=True,
                                 analysis='incorrect lever angle', evidence_verified=True, new_evidence='new trace')]
        self.rejects('stop_original_method_and_report_to_creator', 'G5')

    def test_changed_bundle_blocks_release_at_g6(self):
        self.d['title'] = 'changed'
        self.rejects('release approval stale', 'G6')

    def test_unconfirmed_publication_blocks_g7(self):
        self.d['qa']['publication']['state'] = 'submitted_unknown'
        self.rejects('publication not confirmed', 'G7')


if __name__ == '__main__':
    unittest.main()
