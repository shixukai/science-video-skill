"""Read-only inspection of disposable packages built by the real G5 and delivery CLIs."""
import json
import unittest

import test_review_r7_delivery as fixture


class ManifestInspectionTests(unittest.TestCase):
    def setUp(self):
        c = self.case = fixture.DeliveryEvidenceTests()
        self.addCleanup(c.doCleanups)
        c.setUp()
        c.receipt()
        c.cli(c.stage)
        self.archive = c.out / 'archive/test'
        self.receipt = self.archive / 'archive-manifest.json'
        self.inspect = ['inspect', *c.base, '--tier', 'archive']

    def archive_directly(self):
        c = self.case
        c.cli(['archive', *c.base, '--source', 'review-pending', '--allow-skip-review', '--yes'])
        self.assertEqual(c.cli(self.inspect)['status'], 'ok')

    def test_truncation_and_missing_files_report_the_exact_filename_without_repair(self):
        c = self.case
        for tier, move in (('review-pending', 'approve'), ('release-candidate', 'archive'), ('archive', None)):
            root = c.out / tier / 'test'
            inspect = ['inspect', *c.base, '--tier', tier]
            (root / 'qa/.DS_Store').write_bytes(b'system metadata')
            names = ['delivery-manifest.md', 'delivery-manifest.json']
            if tier == 'archive':
                names += ['archive-manifest.json', 'archive-manifest.md']
            for name in names:
                with self.subTest(tier=tier, name=name):
                    path = root / name
                    raw = path.read_bytes()
                    try:
                        path.write_bytes(b'{')
                        result = c.cli(inspect, 1)
                        self.assertEqual(result['status'], 'issues_found')
                        self.assertIn(name, str(result['errors']))
                        self.assertEqual(path.read_bytes(), b'{')
                        path.unlink()
                        self.assertIn(name, str(c.cli(inspect, 1)['errors']))
                        self.assertFalse(path.exists())
                    finally:
                        path.write_bytes(raw)
                    self.assertEqual(c.cli(inspect)['status'], 'ok')
            if move:
                c.cli([move, *c.base, '--yes'])

    def test_valid_markdown_cannot_mask_a_wrong_receipt_or_transfer_row(self):
        self.archive_directly()
        original = json.loads(self.receipt.read_bytes())
        rows = original['transferred_files']
        media = next(row for row in rows if row['rel_path'] == 'synthetic.bin')
        book = next(row for row in rows if row['rel_path'] == 'delivery-manifest.json')
        digest = media['destination_sha256']
        other = digest[:-1] + ('1' if digest[-1] == '0' else '0')  # Same printed prefix.

        def changed(target, **edits):
            return [dict(row, **edits) if row is target else row for row in rows]

        def reject(**edits):
            data = dict(original, **edits)
            fixture.delivery.write_json_atomic(self.receipt, data)
            fixture.delivery.write_md_atomic(self.receipt.with_suffix('.md'),
                                             fixture.delivery.render_archive_manifest_md(data))
            self.assertIn(self.receipt.name, str(self.case.cli(self.inspect, 1)['errors']))

        for key, value in (('schema_version', True), ('manifest_type', 'delivery_manifest'),
                           ('slug', 'another'), ('destination_dir', original['source_dir'])):
            with self.subTest(field=key):
                reject(**{key: value})
        for name, invalid_rows in (
            ('missing', [r for r in rows if r is not book]),
            ('duplicate', rows + [media]),
            ('self', rows + [dict(media, rel_path=self.receipt.name)]),
            ('alias', changed(media, rel_path='SYNTHETIC.bin')),
            ('size', changed(media, bytes=media['bytes'] + 1)),
            ('verified', changed(media, verified=1)),
            ('digest', changed(media, source_sha256=other, destination_sha256=other)),
            ('source', changed(media, source_sha256=other)),
            ('regenerated', changed(media, regenerated=True, source_sha256=other)),
            ('stale', changed(book, destination_sha256=book['source_sha256'])),
        ):
            with self.subTest(change=name):
                reject(transferred_files=invalid_rows)

    def test_malformed_receipt_is_an_inspection_issue_not_an_exception(self):
        self.archive_directly()
        raw = self.receipt.read_bytes()
        for key, value in (('transferred_files', {}), ('transferred_files', [None]),
                           ('published_platforms', [False]), ('topic_index_sync', 'ok')):
            with self.subTest(key=key, value=value):
                fixture.delivery.write_json_atomic(self.receipt, dict(json.loads(raw), **{key: value}))
                self.assertIn(self.receipt.name, str(self.case.cli(self.inspect, 1)['errors']))
        for prefix in (b'{"slug":"other",', b'{"bad":NaN,'):
            with self.subTest(prefix=prefix):
                self.receipt.write_bytes(prefix + raw[1:])
                self.assertIn(self.receipt.name, str(self.case.cli(self.inspect, 1)['errors']))

    def test_legacy_unmarked_rows_only_pass_if_source_and_final_bytes_match(self):
        self.archive_directly()
        data = json.loads(self.receipt.read_bytes())
        rows = data['transferred_files']
        publish = next(r for r in rows if r['rel_path'] == 'publish_kit/publish-manifest.json')
        self.assertEqual(publish['source_sha256'], publish['destination_sha256'])
        publish.pop('regenerated')
        fixture.delivery.write_json_atomic(self.receipt, data)
        self.assertEqual(self.case.cli(self.inspect)['status'], 'ok')
        book = next(r for r in rows if r['rel_path'] == 'delivery-manifest.json')
        self.assertNotEqual(book['source_sha256'], book['destination_sha256'])
        book.pop('regenerated')
        fixture.delivery.write_json_atomic(self.receipt, data)
        self.assertIn(book['rel_path'], str(self.case.cli(self.inspect, 1)['errors']))

    def test_rewriting_both_delivery_files_does_not_rebind_the_archived_digest(self):
        self.archive_directly()
        path = self.archive / 'delivery-manifest.json'
        data = json.loads(path.read_bytes())
        data['notes'] = 'edited after archival'
        fixture.delivery.write_json_atomic(path, data)
        fixture.delivery.write_md_atomic(path.with_suffix('.md'), fixture.delivery.render_delivery_manifest_md(data))
        errors = self.case.cli(self.inspect, 1)['errors']
        self.assertIn(self.receipt.name, str(errors))
        self.assertIn(path.name, str(errors))
