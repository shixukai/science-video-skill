"""Exercise the real receipt and bundle CLIs with synthetic data, not speech or approval."""
import contextlib
import io
import json
from pathlib import Path
import sys
import unittest
from unittest import mock
import wave

import test_review_r7_delivery as packages
import test_workflow_gate_efficiency as fixtures
from voice_gate_fixture import attach_segmented_voice
import check_episode as checker
import deliver_episode as delivery


class ReadyVoiceDelivery(unittest.TestCase):
    cli = packages.DeliveryEvidenceTests.cli

    def setUp(self):
        self.f = f = fixtures.GatesRegression()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.root = f.root
        self.qa = self.root / 'qa'
        self.qa.mkdir()
        self.out = self.root / 'out'
        self.base = ['--archive-root', str(self.out), '--slug', 'test']
        self.bare = ['stage', *self.base, '--master', str(self.root / 'synthetic.bin'),
                     '--episode-json', str(self.root / 'episode.json'), '--qa-dir', str(self.qa), '--yes']
        self.tracks = self.root / 'narration'
        self.tracks.mkdir()
        self.stage = [*self.bare, '--audio-dir', str(self.tracks), '--script-dir', str(self.tracks)]
        self.release = [*self.stage, '--target', 'release-candidate']
        self.voice = f.d['narration']

    def track(self, *, human):
        """A one-second silent PCM fixture. Probing, not byte verification, is mocked."""
        if human:
            self.voice.pop('reuse_record')
            self.voice['voice_type'] = 'human'
        with wave.open(str(self.tracks / 'voice.wav'), 'wb') as pcm:
            pcm.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
            pcm.writeframes(b'\0\0' * 8000)
        audio = next(a for a in self.f.d['assets'] if a['id'] == self.voice['asset_id'])
        audio.update(self.f.ref('narration/voice.wav'))
        self.voice['audio_sha256'] = audio['sha256']
        (self.root / 'script.txt').rename(self.tracks / 'script.txt')
        self.voice['script_file'] = 'narration/script.txt'
        for gate in ('G2', 'G3', 'G5'):
            view = self.f.d['qa']['presentation_text'][gate]
            view['sources']['voiceover']['file'] = self.voice['script_file']

    def report(self, stage='G5'):
        f = self.f
        fixtures.stage_fixture.refresh(f.d)
        f.d['qa']['shotbook']['reviewed_sha256'] = checker.shotbook_sha256(f.d)
        f.d['qa']['topic_alignment']['reviewed_sha256'] = checker.topic_review_sha256(f.d)
        f.write('episode.json', f.d)
        path = self.qa / (stage + '.json')
        args = ['check_episode.py', str(self.root / 'episode.json'), '--stage', stage, '--report', str(path)]
        with mock.patch.object(sys, 'argv', args), contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(checker.main(), 0, buf.getvalue())
        return json.loads(path.read_bytes())

    def check_receipts(self, *, human):
        self.track(human=human)
        for stage in ('G5', 'delivery', 'publish_ready'):
            with self.subTest(stage=stage):
                receipt = self.report(stage)
                self.assertCountEqual(receipt.get('voice_sources', []), [
                    {'role': 'output', 'parent': '', **self.f.ref('narration/voice.wav')},
                    {'role': 'script', 'parent': '', **self.f.ref('narration/script.txt')}])
                self.cli([*self.release, '--dry-run'])
        # Even when these optional files are not shipped, the index is mandatory.
        path = self.qa / 'publish_ready.json'
        bare = [*self.bare, '--target', 'release-candidate']
        for index in (None, [], receipt['voice_sources'][:-1], list(reversed(receipt['voice_sources']))):
            changed = dict(receipt, voice_sources=index)
            if index is None:
                changed.pop('voice_sources')
            path.write_text(json.dumps(changed), encoding='utf-8')
            self.cli([*bare, '--dry-run', '--force'], 2)
        path.write_text(json.dumps(receipt), encoding='utf-8')
        moved = self.tracks.rename(self.root / 'not-the-declared-source')
        for flag in ('--audio-dir', '--script-dir'):
            self.cli([*bare, flag, str(moved), '--dry-run', '--force'], 2)
        self.cli(bare)
        self.cli(['inspect', *self.base])
        self.cli(['archive', *self.base, '--yes'])
        self.cli(['inspect', *self.base])

    def test_reuse_receipts_and_optional_omission(self):
        self.check_receipts(human=False)

    def test_human_receipts_and_optional_omission(self):
        self.check_receipts(human=True)

    def test_last_source_read_is_not_optional_without_report(self):
        self.track(human=True)
        self.report()
        path = self.tracks / 'script.txt'
        original = path.read_bytes()
        check = checker.check

        def edit_after_checks(*args, **kwargs):
            result = check(*args, **kwargs)
            path.write_bytes(original + b' late change')
            return result

        for stage in ('G5', 'delivery', 'publish_ready'):
            report = self.root / (stage + '-late.json')
            for flags in ([], ['--report', str(report)]):
                with self.subTest(stage=stage, report=bool(flags)):
                    path.write_bytes(original)
                    args = ['check_episode.py', str(self.root / 'episode.json'), '--stage', stage, *flags]
                    with mock.patch.object(sys, 'argv', args), mock.patch.object(checker, 'check', edit_after_checks), \
                            contextlib.redirect_stdout(io.StringIO()) as buf:
                        self.assertEqual(checker.main(), 1, buf.getvalue())
                    self.assertIn('Stale script SHA-256', buf.getvalue())
                    if flags:
                        self.assertNotIn('voice_sources', json.loads(report.read_bytes()))

    def test_mastered_voice_keeps_track_independent_of_generation_chain(self):
        self.f.single_voice_master()
        rows = self.report()['voice_sources']
        for name, role in (('audio.bin', 'output'), ('script.txt', 'script'),
                           ('generation.json', 'generation_record'), ('post.json', 'postprocess_record')):
            self.assertIn({'role': role, 'parent': '', **self.f.ref(name)}, rows)
        self.assertIn({'role': 'output', 'parent': 'post.json', **self.f.ref('audio.bin')}, rows)

    def check_lifecycle(self, *, human):
        self.track(human=human)
        self.report()
        self.cli([*self.release, '--dry-run'])
        files = (('script', 'script.txt'), ('audio', 'voice.wav'))
        copy = delivery.copy_file_verified
        for group, name in files:
            with self.subTest(name=name):
                path = self.tracks / name
                raw = path.read_bytes()
                stale = raw[:-1] + bytes([raw[-1] ^ 1])
                args = [*self.bare, '--target', 'release-candidate', f'--{group}-dir', str(self.tracks)]
                try:
                    path.write_bytes(stale)
                    self.assertTrue(any('hash stale' in msg for msg in self.f.complete('G5')))
                    for flags in (['--dry-run', '--force'], []):
                        self.assertIn(name, self.cli([*args, *flags], 2)['message'])
                    path.write_bytes(raw)

                    def change_before_copy(src, dest):
                        if src == path:
                            src.write_bytes(stale)
                        return copy(src, dest)

                    with mock.patch.object(delivery, 'copy_file_verified', change_before_copy):
                        self.assertIn(name, self.cli(args, 2)['message'])
                    self.assertFalse((self.out / 'release-candidate/test').exists())
                finally:
                    path.write_bytes(raw)
        self.cli(self.stage)
        self.tracks.rename(self.root / 'originals-offline')
        for tier in ('review-pending', 'release-candidate', 'archive'):
            folder = self.out / tier / 'test'
            index = folder / 'delivery-manifest.json'
            original = index.read_bytes()
            for group, name in files:
                with self.subTest(tier=tier, name=name):
                    manifest = json.loads(original)
                    rel = f'materials/{group}/{name}'
                    mapping = manifest['videos']['masters'][0]['generation_records']
                    self.assertEqual(mapping.get('narration/' + name), rel)
                    path = folder / rel
                    raw = path.read_bytes()
                    try:
                        path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
                        # A fresh transfer checksum does not supersede the G5 source.
                        row = next(r for r in manifest['materials'][group] if r['rel_path'] == rel)
                        row['sha256'] = delivery.sha256_file(path)
                        index.write_text(json.dumps(manifest), encoding='utf-8')
                        errors = self.cli(['inspect', *self.base], 1)['errors']
                        self.assertIn(name, ' '.join(errors))
                        if tier == 'review-pending':
                            self.cli(['approve', *self.base, '--yes', '--force'], 2)
                            self.cli(['archive', *self.base, '--source', tier, '--allow-skip-review', '--yes'], 2)
                        if tier == 'release-candidate':
                            self.cli(['archive', *self.base, '--yes', '--force'], 2)
                    finally:
                        path.write_bytes(raw)
                        index.write_bytes(original)
            self.cli(['inspect', *self.base])
            if tier == 'review-pending':
                self.cli(['approve', *self.base, '--yes'])
            if tier == 'release-candidate':
                self.cli(['archive', *self.base, '--yes'])

    def test_reuse_track_and_script_through_copy_promotion_and_archive(self):
        self.check_lifecycle(human=False)

    def test_human_track_and_script_through_copy_promotion_and_archive(self):
        self.check_lifecycle(human=True)


class SharedCloudRecord(unittest.TestCase):
    def prepare(self, *, shared):
        case = packages.DeliveryEvidenceTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.cloud_voice()
        attach_segmented_voice(case.f, case.voice, case.record)
        original = case.records / 'boundaries.json'
        alias = case.records / 'BOUNDARIES.JSON'
        if not alias.exists():
            if shared:
                # Simulate a case-insensitive directory: two spellings, one file, one entry.
                alias.hardlink_to(original)
                iterdir = Path.iterdir
                case.f.stack.enter_context(mock.patch.object(
                    Path, 'iterdir', lambda p: (x for x in iterdir(p) if x != alias)))
            else:
                alias.write_bytes(original.read_bytes())
        elif not shared:
            self.skipTest('requires a case-sensitive directory')
        self.assertEqual(original.samefile(alias), shared)
        second = json.loads((case.records / 'segment-2.json').read_bytes())
        second['cloud_evidence'] = case.f.ref('nested/voice/BOUNDARIES.JSON')
        manifest = json.loads((case.records / 'manifest.json').read_bytes())
        manifest['segments'][1]['generation_record'] = case.f.write('nested/voice/segment-2.json', second)
        ref = case.f.write('nested/voice/manifest.json', manifest)
        case.voice['generation_manifest'] = case.voice['delivery_plan']['generation_manifest'] = ref
        case.receipt()
        return case

    def test_same_file_can_serve_both_checked_spellings_after_relocation(self):
        case = self.prepare(shared=True)
        case.cli([*case.release, '--dry-run'])
        case.cli(case.stage)
        case.records.rename(case.root / 'originals-offline')
        for tier in ('review-pending', 'release-candidate', 'archive'):
            folder = case.out / tier / 'test'
            manifest = json.loads((folder / 'delivery-manifest.json').read_bytes())
            binding = manifest['videos']['masters'][0]['generation_records']
            receipt = json.loads((folder / 'qa/G5.json').read_bytes())
            dest = 'materials/records/boundaries.json'
            for n, key in enumerate(('nested/voice/boundaries.json', 'nested/voice/BOUNDARIES.JSON'), 1):
                self.assertEqual(binding[key], dest)
                self.assertIn({'role': 'cloud_evidence', 'file': key, 'parent': f'nested/voice/segment-{n}.json',
                               'sha256': delivery.sha256_file(folder / dest)}, receipt['voice_sources'])
            case.cli(['inspect', *case.base])
            if tier == 'review-pending':
                case.cli(['approve', *case.base, '--yes'])
            if tier == 'release-candidate':
                case.cli(['archive', *case.base, '--yes'])

    def test_distinct_files_with_identical_bytes_cannot_alias(self):
        case = self.prepare(shared=False)
        case.cli([*case.release, '--dry-run'], 2)
        # Even one selected entry cannot satisfy its distinct case-sensitive neighbour.
        alias = case.records / 'BOUNDARIES.JSON'
        iterdir = Path.iterdir
        with mock.patch.object(Path, 'iterdir', lambda p: (x for x in iterdir(p) if x != alias)):
            case.cli([*case.release, '--force'], 2)
        self.assertFalse((case.out / 'release-candidate/test').exists())
