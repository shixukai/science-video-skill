"""Synthetic voice evidence only. Real G5 and package CLIs; no real speech or listening."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import test_workflow_gate_efficiency as fixtures
from fs_support import symlink_or_skip
from voice_gate_fixture import attach_segmented_voice, probe
import deliver_episode as delivery
import check_episode as checker


class DeliveryEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.f = f = fixtures.GatesRegression()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.stack.enter_context(mock.patch('subprocess.run', side_effect=probe))
        self.voice, self.record, self.post = f.single_voice_master()
        self.root = f.root
        self.records = self.root / 'nested' / 'voice'
        self.records.mkdir(parents=True)
        self.voice.update(generation_record=f.write('nested/voice/generation.json', self.record),
                          postprocess_record=f.write('nested/voice/post.json', self.post))
        self.qa = self.root / 'qa'
        self.qa.mkdir()
        self.out = self.root / 'out'
        self.base = ['--archive-root', str(self.out), '--slug', 'test']
        self.stage = ['stage', *self.base, '--master', str(self.root / 'synthetic.bin'),
                      '--episode-json', str(self.root / 'episode.json'), '--qa-dir', str(self.qa),
                      '--yes', '--records-dir', str(self.records)]
        self.release = [*self.stage, '--target', 'release-candidate']

    def receipt(self):
        f = self.f
        fixtures.stage_fixture.refresh(f.d)
        f.d['qa']['shotbook']['reviewed_sha256'] = checker.shotbook_sha256(f.d)
        f.d['qa']['topic_alignment']['reviewed_sha256'] = checker.topic_review_sha256(f.d)
        f.write('episode.json', f.d)
        args = ['check_episode.py', str(self.root / 'episode.json'), '--stage', 'G5',
                '--report', str(self.qa / 'G5.json')]
        with mock.patch.object(sys, 'argv', args), contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(checker.main(), 0, buf.getvalue())

    def cli(self, args, code=0):
        if args[0] == "archive":
            # These inventory and transaction tests model an already confirmed release.
            args = [*args, "--platforms", "douyin", "--confirmation-basis", "creator_confirmed"]
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(delivery.main(args), code, buf.getvalue())
        return json.loads(buf.getvalue())

    def check_record_changes(self, *names):
        self.receipt()
        self.cli([*self.release, '--dry-run'])
        for name in names:
            with self.subTest(name=name):
                source = self.records / name
                old = source.read_bytes()
                source.write_bytes(old + b' ')
                try:
                    self.assertTrue(any('hash' in e for e in self.f.complete('G5')))
                    self.cli([*self.release, '--force', '--dry-run'], 2)
                    self.cli(self.release, 2)
                    self.assertFalse((self.out / 'release-candidate/test').exists())
                finally:
                    source.write_bytes(old)
        self.cli(self.stage)
        for tier in ('review-pending', 'release-candidate', 'archive'):
            folder = self.out / tier / 'test'
            path = folder / 'delivery-manifest.json'
            original = path.read_bytes()
            manifest = json.loads(original)
            row = manifest['videos']['masters'][0]
            for name in names:
                with self.subTest(name=name, tier=tier):
                    rel = 'materials/records/' + name
                    self.assertEqual(row['generation_records']['nested/voice/' + name], rel)
                    file = folder / rel
                    data = file.read_bytes()
                    file.write_bytes(data + b' ')
                    item = next(r for r in manifest['materials']['records'] if r['rel_path'] == rel)
                    item.update(sha256=delivery.sha256_file(file), bytes=file.stat().st_size)
                    path.write_text(json.dumps(manifest))
                    try:
                        if tier == 'review-pending':
                            self.cli(['approve', *self.base, '--yes', '--force'], 2)
                            self.cli(['archive', *self.base, '--source', tier, '--allow-skip-review', '--yes'], 2)
                        else:
                            self.cli(['inspect', *self.base], 1)
                            if tier == 'release-candidate':
                                self.cli(['archive', *self.base, '--yes', '--force'], 2)
                    finally:
                        file.write_bytes(data)
                        path.write_bytes(original)
                        manifest = json.loads(original)
            if tier == 'review-pending':
                self.records.rename(self.root / 'no-original-records')
                self.cli(['approve', *self.base, '--yes'])
            else:
                self.cli(['inspect', *self.base])
                if tier == 'release-candidate':
                    self.cli(['archive', *self.base, '--yes'])

    def test_single_postprocess(self):
        self.check_record_changes('post.json')

    def test_malformed_optional_lists_are_blocked_without_crashing_quarantine(self):
        self.voice.pop('postprocess_record')
        assets = self.f.d['assets']
        self.f.d['assets'] = True
        self.f.write('episode.json', self.f.d)
        self.assertEqual(self.cli([*self.stage, '--dry-run'])['gate_status'], 'blocked')
        self.f.d['assets'] = assets
        attach_segmented_voice(self.f, self.voice, self.record)
        self.voice['source_listen_review']['boundaries'] = True
        self.f.write('episode.json', self.f.d)
        self.assertEqual(self.cli([*self.stage, '--dry-run'])['gate_status'], 'blocked')
        self.cli([*self.release, '--dry-run'], 2)

    def test_ordered_segment_records(self):
        attach_segmented_voice(self.f, self.voice, self.record)
        self.check_record_changes('manifest.json', 'segment-2.json', 'concat.json')

    def test_upstream_concatenation_and_master(self):
        attach_segmented_voice(self.f, self.voice, self.record, mastered=True)
        self.check_record_changes('master.json', 'concat.json')

    def cloud_voice(self):
        from environment_fixture import native_fixture
        self.f.d['design']['production_route']='google_flow'
        native_fixture(self.f.d, self.root)
        self.record['cloud_evidence'] = self.f.write('nested/voice/boundaries.json', {'job': 'synthetic'})
        self.voice['generation_record'] = self.f.write('nested/voice/generation.json', self.record)

    def test_single_cloud_evidence_lifecycle(self):
        self.cloud_voice()
        self.check_record_changes('boundaries.json')

    def test_segment_cloud_reason_and_boundary_evidence_lifecycle(self):
        self.cloud_voice()
        attach_segmented_voice(self.f, self.voice, self.record)
        manifest = json.loads((self.records / 'manifest.json').read_bytes())
        manifest['reason']['evidence'] = self.f.write('nested/voice/reason.json', {'limit': 'synthetic'})
        ref = self.f.write('nested/voice/manifest.json', manifest)
        self.voice['generation_manifest'] = self.voice['delivery_plan']['generation_manifest'] = ref
        boundary = self.voice['source_listen_review']['boundaries'][0]
        boundary['evidence'] = self.f.write('nested/voice/listen.json', {'observation': 'synthetic'})
        self.check_record_changes('boundaries.json', 'reason.json', 'listen.json')

    def test_removed_parents_do_not_hide_relocated_children_or_disqualify_unrelated_qa(self):
        self.cloud_voice()
        attach_segmented_voice(self.f, self.voice, self.record, mastered=True)
        self.receipt()
        bare = self.release[:self.release.index('--records-dir')] + ['--target', 'release-candidate']
        for name in ('manifest.json', 'master.json'):
            (self.records / name).unlink()
        (self.qa / 'thumbnail-review.json').write_text('{"kind":"thumbnail_comparison"}')
        with tempfile.TemporaryDirectory() as tmp:
            for name in ('segment-2.json', 'boundaries.json', 'concat.json'):
                moved = Path(tmp) / name
                moved.write_bytes((self.records / name).read_bytes() + b' ')
                (self.records / name).unlink()
                for flag in ('--records-dir', '--script-dir', '--audio-dir'):
                    with self.subTest(name=name, flag=flag):
                        error = self.cli([*bare, flag, tmp, '--force'], 2)
                        self.assertIn(name, error['message'])
                moved.unlink()
        self.cli(bare)
        self.cli(['inspect', *self.base])
        self.cli(['archive', *self.base, '--yes'])
        self.cli(['inspect', *self.base])

    def test_script_and_segment_audio_if_supplied_remain_bound(self):
        self.record.pop('cloud_evidence')
        attach_segmented_voice(self.f, self.voice, self.record)
        self.receipt()
        for name, flag in (('segment-2.wav', '--audio-dir'), ('script.txt', '--script-dir')):
            args = [*self.release, flag, str(self.root), '--dry-run']
            self.cli(args)
            path = self.root / name
            old = path.read_bytes()
            path.write_bytes(old + b' ')
            self.assertIn(name, self.cli(args, 2)['message'])
            path.write_bytes(old)

    def test_exact_ready_receipt_inventory_is_required_and_ties_must_agree(self):
        self.cloud_voice()
        self.receipt()
        path = self.qa / 'G5.json'
        receipt = json.loads(path.read_bytes())
        self.assertIn({'role': 'cloud_evidence', 'parent': 'nested/voice/generation.json',
                       **self.record['cloud_evidence']}, receipt['voice_sources'])
        conflicting = self.qa / 'G5-other.json'
        for index in (None, [], [{}], receipt['voice_sources'][:-1]):
            changed = dict(receipt, voice_sources=index)
            if index is None:
                changed.pop('voice_sources')
            path.write_text(json.dumps(changed))
            self.cli([*self.release, '--dry-run', '--force'], 2)
        conflicting.write_bytes(path.read_bytes())
        path.write_text(json.dumps(receipt))
        self.assertIn('Conflicting', self.cli(self.release, 2)['message'])
        changed['completed_at'] = '2000-01-01T00:00:00+00:00'
        conflicting.write_text(json.dumps(changed))
        self.cli(self.release)

    def test_optional_segment_records_may_stay_out_but_children_need_their_parent(self):
        attach_segmented_voice(self.f, self.voice, self.record)
        manifest = self.records / 'manifest.json'
        manifest.rename(self.root / 'parent.json')
        self.voice['generation_manifest']['file'] = 'parent.json'
        self.receipt()
        self.cli(self.release, 2)
        (self.root / 'parent.json').unlink()
        self.cli(self.release, 2)
        self.cli(self.release[:self.release.index('--records-dir')] + ['--target', 'release-candidate'])
        self.cli(['inspect', *self.base])

    def test_reject_changes_between_g5_preflight_and_copy(self):
        self.receipt()
        copy = delivery.copy_file_verified

        def changed(source, target):
            if source == self.records / 'post.json':
                source.write_bytes(source.read_bytes() + b' ')
            return copy(source, target)

        with mock.patch.object(delivery, 'copy_file_verified', changed):
            error = self.cli(self.release, 2)
        self.assertIn('Stale postprocess_record', error['message'])
        self.assertFalse((self.out / 'release-candidate/test').exists())

    def test_duplicate_and_escaping_sources_cannot_qualify(self):
        self.receipt()
        self.cli([*self.release, '--audio-dir', str(self.records)], 2)
        with tempfile.TemporaryDirectory() as tmp:
            outside = Path(tmp) / 'post.json'
            (self.records / 'post.json').rename(outside)
            symlink_or_skip(self, self.records / 'post.json', outside)
            self.cli([*self.release, '--force'], 2)

    def test_native_case_alias_keeps_actual_directory_spelling(self):
        real = self.records / 'generation.json'
        alias = self.records / 'GENERATION.JSON'
        if not alias.exists():
            # Model a case-insensitive directory: same file, one directory entry.
            alias.hardlink_to(real)
            iterdir = Path.iterdir
            self.f.stack.enter_context(mock.patch.object(
                Path, 'iterdir', lambda p: (x for x in iterdir(p) if x != alias)))
        self.assertTrue(real.samefile(alias))
        key = self.voice['generation_record']['file'] = 'nested/voice/GENERATION.JSON'
        self.receipt()
        self.cli(self.release)
        folder = self.out / 'release-candidate/test'
        row = json.loads((folder / 'delivery-manifest.json').read_bytes())['videos']['masters'][0]
        self.assertEqual(row['generation_records'][key], 'materials/records/generation.json')
        self.cli(['inspect', *self.base])

    def test_case_distinct_directories_cannot_substitute_identical_bytes(self):
        upper = self.records.with_name('VOICE')
        if upper.exists():
            self.skipTest('requires a case-sensitive directory')
        upper.mkdir()
        (upper / 'generation.json').write_bytes((self.records / 'generation.json').read_bytes())
        self.voice['generation_record']['file'] = 'nested/VOICE/generation.json'
        self.receipt()
        self.cli([*self.release, '--force'], 2)

    def test_untracked_json_cannot_ride_an_optional_omission(self):
        original = (self.records / 'post.json').rename(self.root / 'post-actual.json')
        self.voice['postprocess_record']['file'] = original.name
        self.receipt()
        script = self.root / 'script'
        script.mkdir()
        (script / 'notes-é.json').write_bytes(b'{"note":"synthetic script metadata"}')
        self.cli([*self.stage, '--script-dir', str(script)])
        for tier in ('review-pending', 'release-candidate', 'archive'):
            folder = self.out / tier / 'test'
            records = folder / 'materials/records'
            self.assertFalse((records / original.name).exists())
            notes = folder / 'materials/script/notes-é.json'
            self.assertTrue(notes.is_file())
            self.assertFalse((records / '._post-actual.json').exists())
            (records / '._post-actual.json').write_bytes(b'AppleDouble')
            metadata = records / '@eaDir' / 'index.json'
            self.assertFalse(metadata.exists())
            metadata.parent.mkdir(exist_ok=True)
            metadata.write_bytes(b'{}')
            self.cli(['inspect', *self.base])
            for rel in ('materials/records/post-actual.json', 'materials/audio/nested/POST-ACTUAL.JSON',
                        'MaTeRiAlS/ScRiPt/extra.json', 'qa/nested/stale.json',
                        'materials/records/GENERATION.JSON', 'materials/script/notes-e\u0301.json'):
                with self.subTest(tier=tier, rel=rel):
                    stray = folder / rel
                    if stray.exists():  # Native alias, not a second directory entry.
                        self.assertTrue(stray.samefile(records / 'generation.json') or stray.samefile(notes))
                        continue
                    stray.parent.mkdir(parents=True, exist_ok=True)
                    stray.write_bytes(b'{' if rel.endswith('extra.json') else original.read_bytes() + b' ')
                    try:
                        report = self.cli(['inspect', *self.base], 1)
                        self.assertIn('Untracked', ' '.join(report['errors']))
                        if tier == 'review-pending':
                            self.cli(['approve', *self.base, '--yes', '--force'], 2)
                            self.cli(['archive', *self.base, '--source', tier, '--allow-skip-review', '--yes'], 2)
                        elif tier == 'release-candidate':
                            self.cli(['archive', *self.base, '--yes', '--force'], 2)
                    finally:
                        stray.unlink()
            if tier == 'review-pending':
                self.cli(['approve', *self.base, '--yes'])
            elif tier == 'release-candidate':
                self.cli(['archive', *self.base, '--yes'])

    def test_untracked_json_injected_during_copy_never_reaches_destination(self):
        self.receipt()
        copy = delivery.shutil.copy2

        def inject(source, target):
            result = copy(source, target)
            if source.name == 'episode.json':
                target.with_name('late.json').write_bytes(b'{}')
            return result

        for command, tier in ((self.release, 'release-candidate'), (self.stage, 'review-pending'),
                              (['approve', *self.base, '--yes'], 'release-candidate'),
                              (['archive', *self.base, '--yes'], 'archive')):
            with self.subTest(command=command[0], tier=tier), mock.patch.object(delivery.shutil, 'copy2', inject):
                self.assertIn('late.json', self.cli(command, 2)['message'])
                self.assertFalse((self.out / tier / 'test').exists())
            if command != self.release:
                self.cli(command)
