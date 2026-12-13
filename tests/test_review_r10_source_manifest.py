"""The inspector and all source routes must agree before moving a synthetic package."""
import json
import unittest
from unittest import mock

import deliver_episode as delivery
import test_review_r7_delivery as fixture
from test_review_r9_transfer import contents


class SourceManifestTests(unittest.TestCase):
    def setUp(self):
        c = self.case = fixture.DeliveryEvidenceTests()
        self.addCleanup(c.doCleanups)
        c.setUp()
        c.receipt()
        c.cli(c.stage)
        self.approve = ['approve', *c.base, '--yes']
        self.archive = ['archive', *c.base, '--yes']
        self.direct = [*self.archive, '--source', 'review-pending', '--allow-skip-review']

    def test_bad_source_pair_is_not_repaired_by_any_transfer(self):
        c = self.case
        for tier, moves in (('review-pending', [self.approve, self.direct]),
                            ('release-candidate', [self.archive])):
            src = c.out / tier / 'test'
            dj, dm = (src / name for name in delivery.MANIFEST_FILENAMES['delivery_manifest'])
            raw, markdown = dj.read_bytes(), dm.read_bytes()
            inspect = ['inspect', *c.base, '--tier', tier]
            for change in ('tier', 'stage', 'markdown', 'duplicate', 'schema_version', 'constant'):
                with self.subTest(tier=tier, change=change):
                    if change == 'markdown':
                        dm.write_bytes(b'{')
                    elif change in ('duplicate', 'constant'):
                        prefix = b'{"slug":"different",' if change == 'duplicate' else b'{"extra":NaN,'
                        dj.write_bytes(prefix + raw[1:])
                    else:
                        data = json.loads(raw)
                        data[change] = {'tier': 'archive', 'stage': 'archived', 'schema_version': True}[change]
                        delivery.write_json_atomic(dj, data)
                        delivery.write_md_atomic(dm, delivery.render_delivery_manifest_md(data))
                    expected = dm.name if change == 'markdown' else dj.name
                    before = contents(c.out)
                    try:
                        self.assertIn(expected, str(c.cli(inspect, 1)['errors']))
                        for move in moves:
                            for flags in ([], ['--force'], ['--dry-run']):
                                with self.subTest(move=move[0], flags=flags):
                                    result = c.cli([*move, *flags], 2)
                                    self.assertIn(expected, result['message'])
                                    target = 'archive' if move[0] == 'archive' else 'release-candidate'
                                    self.assertFalse((c.out / target / 'test').exists())
                                    self.assertEqual(contents(c.out), before)
                    finally:
                        dj.write_bytes(raw)
                        dm.write_bytes(markdown)
            # Harmless JSON layout differences should not prevent promotion.
            dj.write_bytes(b'\xef\xbb\xbf' + json.dumps(json.loads(raw)).encode('utf-8'))
            c.cli(inspect)
            c.cli(moves[0])
        c.cli(['inspect', *c.base, '--tier', 'archive'])

    def test_promotion_cannot_erase_an_invalid_positive_claim(self):
        c = self.case
        src = c.out / 'review-pending/test'
        dj, dm = (src / name for name in delivery.MANIFEST_FILENAMES['delivery_manifest'])
        data = json.loads(dj.read_bytes())
        self.assertEqual(data['qa_summary']['gate_status'], 'local_checks_pass')
        data['qa_summary']['creator_override'] = {'scopes': ['unrelated']}
        delivery.write_json_atomic(dj, data)
        delivery.write_md_atomic(dm, delivery.render_delivery_manifest_md(data))
        before = contents(c.out)
        c.cli(['inspect', *c.base], 1)
        for cmd in (self.approve, self.direct):
            self.assertIn('creator override', c.cli([*cmd, '--force'], 2)['message'])
        self.assertEqual(contents(c.out), before)

    def test_snapshot_cannot_rebind_validation_to_a_later_manifest(self):
        c = self.case
        src = c.out / 'review-pending/test'
        snapshot = delivery._SourceSnapshot
        for name in delivery.MANIFEST_FILENAMES['delivery_manifest']:
            with self.subTest(name=name):
                path = src / name
                raw = path.read_bytes()
                # The JSON would still compare equal using a last-key-wins parser.
                late = b'{"slug":"different",' + raw[1:] if name.endswith('.json') else b'{'

                def replace_before_snapshot(*args, **kwargs):
                    path.write_bytes(late)
                    return snapshot(*args, **kwargs)

                try:
                    with mock.patch.object(delivery, '_SourceSnapshot', replace_before_snapshot):
                        self.assertIn(name, c.cli(self.direct, 2)['message'])
                    self.assertEqual(path.read_bytes(), late)
                    self.assertFalse((c.out / 'archive/test').exists())
                finally:
                    path.write_bytes(raw)
        c.cli(self.direct)
        c.cli(['inspect', *c.base, '--tier', 'archive'])
