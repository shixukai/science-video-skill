"""Strict QA evidence at stage and on already bound synthetic delivery packages."""
import json
import unittest

import deliver_episode as delivery
import test_review_r7_delivery as fixture
from test_review_r9_transfer import contents


def conflicts(raw):
    failed = b'"result":"blocked","exit_code":1,"errors":["stale"]'
    return (b'{' + failed + b',' + raw[1:], raw.rstrip()[:-1] + b',' + failed + b'}')


class StrictReceiptTests(unittest.TestCase):
    def setUp(self):
        c = self.c = fixture.DeliveryEvidenceTests()
        self.addCleanup(c.doCleanups)
        c.setUp()
        c.receipt()
        self.report = c.qa / 'G5.json'
        self.raw = self.report.read_bytes()
        self.approve = ['approve', *c.base, '--yes']
        self.archive = ['archive', *c.base, '--yes']

    def test_structure_cannot_be_waived_or_quarantined_as_a_gate_result(self):
        c = self.c
        extras = [b'{"key":1,"key":2}', b'NaN', b'Infinity', b'-Infinity', b'1e9999', b'-1e9999']
        invalid = [*conflicts(self.raw), *(b'{"extra":' + x + b',' + self.raw[1:] for x in extras)]
        for i, data in enumerate(invalid):
            self.report.write_bytes(data)
            for args in (c.stage, c.release):
                for flags in ([], ['--force'], ['--dry-run']):
                    with self.subTest(case=i, target=args[-1], flags=flags):
                        error = c.cli([*args, *flags], 2)
                        self.assertIn(self.report.name, error['message'])
                        self.assertFalse(contents(c.out))
        self.report.write_bytes(b'\xef\xbb\xbf' + self.raw)
        c.cli(c.release)
        c.cli(['inspect', *c.base])

    def test_existing_packages_reject_both_orders_even_with_matching_manifest_hashes(self):
        c = self.c
        direct = [*self.archive, '--source', 'review-pending', '--allow-skip-review']
        c.cli(c.stage)
        for tier, moves in (('review-pending', [self.approve, direct]), ('release-candidate', [self.archive])):
            src = c.out / tier / 'test'
            dj, dm = (src / n for n in delivery.MANIFEST_FILENAMES['delivery_manifest'])
            report = src / 'qa/G5.json'
            original = {p: p.read_bytes() for p in (dj, dm, report)}
            for i, raw in enumerate(conflicts(self.raw)):
                with self.subTest(tier=tier, order=i):
                    try:
                        report.write_bytes(raw)
                        manifest = json.loads(original[dj])
                        row = next(r for r in manifest['qa_files'] if r['rel_path'] == 'qa/G5.json')
                        row.update(bytes=len(raw), sha256=delivery.sha256_file(report))
                        delivery.write_json_atomic(dj, manifest)
                        delivery.write_md_atomic(dm, delivery.render_delivery_manifest_md(manifest))
                        self.assertFalse(delivery._verify_manifest_files(src, manifest)[1])
                        before = contents(c.out)
                        self.assertIn('duplicate JSON key', str(c.cli(['inspect', *c.base], 1)['errors']))
                        for move in moves:
                            for flags in ([], ['--force']):
                                self.assertIn('duplicate JSON key', c.cli([*move, *flags], 2)['message'])
                        self.assertEqual(contents(c.out), before)
                    finally:
                        for path, prior in original.items():
                            path.write_bytes(prior)
            c.cli(moves[0])
            c.cli(['inspect', *c.base])

    def test_valid_blocked_qa_remains_quarantined_but_cannot_hide_ambiguous_json(self):
        c = self.c
        blocked = dict(json.loads(self.raw), result='blocked', exit_code=1, errors=['stale'])
        self.report.write_text(json.dumps(blocked), encoding='utf-8')
        c.cli(c.stage)
        c.cli(['inspect', *c.base])
        c.cli([*self.approve, '--force'], 2)
        src = c.out / 'review-pending/test'
        dj, dm = (src / n for n in delivery.MANIFEST_FILENAMES['delivery_manifest'])
        manifest = json.loads(dj.read_bytes())
        self.assertEqual(manifest['qa_summary']['gate_status'], 'blocked')
        report = src / 'qa/G5.json'
        report.write_bytes(conflicts(self.raw)[0])
        row = next(r for r in manifest['qa_files'] if r['rel_path'] == 'qa/G5.json')
        row.update(bytes=report.stat().st_size, sha256=delivery.sha256_file(report))
        delivery.write_json_atomic(dj, manifest)
        delivery.write_md_atomic(dm, delivery.render_delivery_manifest_md(manifest))
        self.assertIn('duplicate JSON key', str(c.cli(['inspect', *c.base], 1)['errors']))
        self.assertIn('duplicate JSON key', c.cli([*self.approve, '--force'], 2)['message'])
