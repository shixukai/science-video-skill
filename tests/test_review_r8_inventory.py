"""Exercise the real G5 and delivery CLIs with disposable synthetic evidence only."""
import json
import unittest
from unittest import mock

import test_review_r7_delivery as fixture


class PackageInventoryTests(unittest.TestCase):
    def setUp(self):
        c = self.case = fixture.DeliveryEvidenceTests()
        self.addCleanup(c.doCleanups)
        c.setUp()
        c.cloud_voice()
        (c.records / 'boundaries.json').rename(c.root / 'cloud.txt')
        (c.root / 'take.bin').rename(c.root / 'take.wav')
        c.record.update(cloud_evidence=c.f.ref('cloud.txt'), output=c.f.ref('take.wav'))
        c.post['source'] = c.record['output']
        c.voice.update(generation_record=c.f.write('nested/voice/generation.json', c.record),
                       postprocess_record=c.f.write('nested/voice/post.json', c.post))
        c.receipt()
        rows = json.loads((c.qa / 'G5.json').read_bytes())['voice_sources']
        for name in ('script.txt', 'take.wav', 'cloud.txt'):
            self.assertTrue(any(row['file'] == name and row['sha256'] == c.f.ref(name)['sha256']
                                for row in rows), rows)
        self.inspect = ['inspect', *c.base]
        self.approve = ['approve', *c.base, '--yes']
        self.archive = ['archive', *c.base, '--yes']
        self.skip = [*self.archive, '--source', 'review-pending', '--allow-skip-review']

    def test_unlisted_payload_cannot_travel_in_place_of_an_omission(self):
        c = self.case
        c.cli(c.stage)
        for tier, moves in (('review-pending', [self.approve, self.skip]),
                            ('release-candidate', [self.archive]), ('archive', [])):
            root = c.out / tier / 'test'
            metadata = ('qa/.DS_Store', 'materials/audio/._take.wav', 'materials/script/desktop.ini',
                        'materials/records/@eaDir/cloud.txt', '#recycle/audio.bin', 'qa/Thumbs.db')
            for rel in metadata:
                path = root / rel
                self.assertFalse(path.exists())  # Metadata must not have travelled.
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(b'metadata')
            c.cli(self.inspect)
            for rel in ('materials/script/script.txt', 'materials/audio/take.wav', 'qa/cloud.txt',
                        'materials/records/nested/cloud', 'MaTeRiAlS/AuDiO/nested/TAKE.WAV',
                        'QA/deep/CLOUD.TXT', 'qa/job.json', 'qa/archive-manifest.md',
                        'materials/captions/take.wav', 'publish_kit/not-listed', 'stray.bin'):
                with self.subTest(tier=tier, rel=rel):
                    path = root / rel
                    self.assertFalse(path.exists())
                    path.parent.mkdir(exist_ok=True, parents=True)
                    path.write_bytes(b'stale synthetic bytes')
                    try:
                        errors = c.cli(self.inspect, 1)['errors']
                        self.assertIn('Untracked', str(errors))
                        self.assertIn(path.name, str(errors))
                        with mock.patch.object(fixture.delivery.shutil, 'copy2',
                                               side_effect=AssertionError('copy before verification')):
                            for move in moves:
                                for flags in (['--dry-run'], ['--force']):
                                    self.assertIn(path.name, c.cli([*move, *flags], 2)['message'])
                        self.assertEqual(path.read_bytes(), b'stale synthetic bytes')
                    finally:
                        path.unlink()
            if moves:
                c.cli(moves[0])

    def test_wrong_inventory_role_cannot_hide_extra_audio(self):
        c = self.case
        c.cli(c.stage)
        root = c.out / 'review-pending/test'
        manifest = root / 'delivery-manifest.json'
        for rel, role in (('materials/audio/take.wav', 'captions'),
                          ('materials/audio/nested/take.wav', 'audio')):
            with self.subTest(rel=rel):
                path = root / rel
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(b'stale')
                original = manifest.read_bytes()
                data = json.loads(original)
                data['materials'][role].append({'rel_path': rel, 'sha256': fixture.delivery.sha256_file(path),
                                                'bytes': path.stat().st_size})
                manifest.write_text(json.dumps(data), encoding='utf-8')
                try:
                    self.assertIn(rel, str(c.cli(self.inspect, 1)['errors']))
                    c.cli(self.approve, 1)
                    c.cli(self.skip, 1)
                finally:
                    path.unlink()
                    manifest.write_bytes(original)
        c.cli(self.skip)
        c.cli(self.inspect)

    def test_non_json_inserted_into_temporary_bundle_cannot_replace_destination(self):
        c = self.case
        copy = fixture.delivery.shutil.copy2

        def inject(source, target):
            result = copy(source, target)
            if source.name == 'episode.json':
                target.with_name('late.wav').write_bytes(b'stale')
            return result

        for command, tier in ((c.release, 'release-candidate'), (c.stage, 'review-pending'),
                              (self.approve, 'release-candidate'), (self.archive, 'archive')):
            with self.subTest(command=command[0], tier=tier):
                root = c.out / tier / 'test'
                root.mkdir(parents=True)
                old = root / 'keep.txt'
                old.write_bytes(b'previous')
                with mock.patch.object(fixture.delivery.shutil, 'copy2', inject):
                    self.assertIn('late.wav', c.cli([*command, '--replace'], 2)['message'])
                self.assertEqual(old.read_bytes(), b'previous')
                self.assertEqual(list(root.parent.iterdir()), [root])
                old.unlink()
                root.rmdir()
                if command != c.release:
                    c.cli(command)
        c.cli(self.inspect)

    def test_file_added_to_source_during_transfer_is_neither_copied_nor_deleted(self):
        c = self.case
        c.cli(c.stage)
        copy = fixture.delivery.shutil.copy2
        for command, before, after in ((self.approve, 'review-pending', 'release-candidate'),
                                       (self.archive, 'release-candidate', 'archive')):
            source = c.out / before / 'test'
            extra = source / 'qa/cloud.txt'

            def inject(path, target):
                self.assertNotEqual(path, extra)
                extra.write_bytes(b'late source')
                return copy(path, target)

            with mock.patch.object(fixture.delivery.shutil, 'copy2', inject):
                self.assertIn(extra.name, c.cli(command, 2)['message'])
            self.assertFalse((c.out / after / 'test').exists())
            self.assertEqual(extra.read_bytes(), b'late source')
            extra.unlink()
            c.cli(command)
        c.cli(self.inspect)
