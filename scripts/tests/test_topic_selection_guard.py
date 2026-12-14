"""Synthetic editorial-input regressions; never proof of interest or actual selection."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from topic_selection_fixture import attach_topic_selection_fixture, refresh_topic_selection_fixture
from topic_selection_guard import validate_topic_selection
from stage_checks import Checks, check_stage
import check_episode
import render_gate
import topic_index


class TopicSelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        self.data = {}; attach_topic_selection_fixture(self.data)
        self.card = self.data['brief']['topic_selection']

    def tearDown(self):
        self.tmp.cleanup()

    def errors(self, refresh=True):
        if refresh: refresh_topic_selection_fixture(self.data)
        checks = Checks(self.data, self.root); validate_topic_selection(checks)
        return checks.errors

    def rejected(self, phrase, refresh=True):
        errors = self.errors(refresh); self.assertTrue(any(phrase in e for e in errors), errors)

    def overlap_check(self):
        """Exercise real index and unindexed-folder warnings, not invented match labels."""
        topic_index.upsert_topic_index(self.root, topic="Prior subject", mechanisms=self.card["mechanisms"][0])
        folder = self.root / "review-pending" / "other-subject"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "topic-anchor.json").write_text(json.dumps({"mechanisms": self.card["mechanisms"]}), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = topic_index.main(["check-duplicate", "--archive-root", str(self.root),
                                   "--topic", self.card["topic"], "--title", self.data["topic"]["current"]["question"],
                                   "--mechanisms", ",".join(self.card["mechanisms"])])
        self.assertEqual(rc, 0)
        check = json.loads(buf.getvalue())
        self.assertEqual(check["status"], "possible_overlap")
        self.assertEqual([w["source"] for w in check["warnings"]], ["topic_index", "review-pending"])
        return check

    def test_lookup_must_describe_this_subject_question_and_mechanisms_even_after_review(self):
        row = self.card["duplicate_check"]
        original = row.pop("candidate")
        self.rejected("series lookup candidate")
        for status in ("clear", "possible_overlap"):
            if status == "possible_overlap":
                row.update(self.overlap_check())
            row.update(status=status, distinct_angle_verified=True, note="Synthetic reviewed distinction")
            for replacement in (None, {}, dict(original, topic="Different object"),
                                dict(original, title="Different question"),
                                dict(original, mechanisms="Other mechanism"),
                                dict(original, mechanisms=None), dict(original, slug=None), dict(original, query=[])):
                with self.subTest(status=status, candidate=replacement):
                    row["candidate"] = replacement
                    self.rejected("series lookup candidate")
            row["candidate"] = dict(original, mechanisms=", ".join(reversed(self.card["mechanisms"])))
            self.assertEqual(self.errors(), [])
        self.data["topic"]["current"]["subject"] = "Different signed subject"
        self.rejected("subject differs")

    def test_lookup_wrong_question_stops_plan_and_direct_g1(self):
        self.card["duplicate_check"]["candidate"]["title"] = "A different question"
        refresh_topic_selection_fixture(self.data)
        plan, _ = check_episode.check(self.data, self.root, "plan")
        for errors in (plan, check_stage(self.data, self.root, "G1")):
            self.assertTrue(any("series lookup candidate title" in e for e in errors), errors)

    def test_clear_lookup_cannot_hide_matches_or_warnings(self):
        check = self.card["duplicate_check"]
        for field in ("matches", "warnings"):
            check[field] = ["Synthetic overlap"]
            self.rejected("clear contradicts")
            check[field] = []
        self.assertEqual(self.errors(), [])

    def test_receipt_requires_explicit_typed_results_for_both_statuses(self):
        for check in (self.card["duplicate_check"], self.overlap_check()):
            check.update(distinct_angle_verified=True, note="Synthetic independent demonstration")
            self.card["duplicate_check"] = check
            self.assertEqual(self.errors(), [])
            for field in ("duplicate", "matches", "warnings", "index_path"):
                with self.subTest(status=check["status"], missing=field):
                    self.card["duplicate_check"] = {k: v for k, v in check.items() if k != field}
                    self.rejected("series lookup")
            for field, bad in (("duplicate", 0), ("duplicate", None), ("duplicate", "false"),
                               ("matches", None), ("matches", {}), ("warnings", None),
                               ("warnings", False), ("index_path", "")):
                with self.subTest(status=check["status"], field=field, bad=bad):
                    self.card["duplicate_check"] = dict(check, **{field: bad})
                    self.rejected("series lookup")

    def test_both_pitch_commands_require_an_intact_lookup(self):
        import deliver_episode

        valid = self.overlap_check()
        valid.update(distinct_angle_verified=True, note="Different subject and demonstration")
        partial = {k: v for k, v in self.card["duplicate_check"].items() if k not in ("duplicate", "matches", "warnings")}
        item = {k: self.card[k] for k in ("topic", "mechanisms", "editorial_screen")}
        item["title"] = self.data["topic"]["current"]["question"]
        src = self.root / "input.json"
        for check, expected in ((partial, 2), (dict(valid, warnings=[]), 2), (valid, 0)):
            item["duplicate_check"] = check
            for command, data, extra in (("topic-outline", {"items": [item]}, []),
                                         ("topic-manifest", item, ["--out-dir", str(self.root), "--slug", "pitch"])):
                src.write_text(json.dumps(data), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    code = deliver_episode.main([command, "--input-json", str(src), *extra])
                self.assertEqual(code, expected, output.getvalue())
                if expected:
                    self.assertIn("series lookup", output.getvalue())
                    self.assertFalse((self.root / "topic-decision.json").exists())

    def test_reviewed_overlap_must_match_all_recorded_warnings(self):
        check = self.card["duplicate_check"] = self.overlap_check()
        check.update(distinct_angle_verified=True, note="Synthetic editorial distinction")
        self.assertEqual(self.errors(), [])
        original, second = check["warnings"]
        for bad in ([], [None], [{}], [{"match_type": "possible_overlap"}], [original, dict(second, source=[])],
                    [dict(original, match_type="exact")], [dict(original, mechanisms=[])],
                    [dict(original, topic=self.card["topic"])], [dict(original, topic=self.card["topic"] + " edition")],
                    [dict(original, mechanisms="Unrelated")], [original, original]):
            with self.subTest(warnings=bad):
                check["warnings"] = bad
                self.rejected("series lookup")
        check["warnings"] = [original, second]
        check["candidate"]["query"] = original["topic"]
        self.rejected("series lookup")
        check["candidate"]["query"] = ""
        check["matches"] = [{"match_type":"exact"}]
        self.rejected("duplicate matches")

    def test_specific_commission_keeps_evidence_check(self):
        self.data['topic']['current']['question'] = '打印机如何装配？'
        del self.card['editorial_screen']
        self.card.update(selection_origin='user_requested', user_request_reference='synthetic',
                         scope_reason='Explicitly commissioned demonstration')
        self.assertTrue(self.errors())
        content = '请专门讲打印机如何装配'.encode()
        (self.root/'explicit.txt').write_bytes(content)
        self.card['user_request_evidence'] = {'file':'explicit.txt','sha256':hashlib.sha256(content).hexdigest()}
        self.assertEqual(self.errors(), [])

    def test_unchecked_or_unresolved_overlap_does_not_select(self):
        row = self.card['duplicate_check']
        row.update(index_exists=False)
        self.rejected('unchecked')
        row.update(self.overlap_check())
        self.rejected('unresolved')
        row.update(note='<review differences>', distinct_angle_verified=True)
        self.rejected('unresolved')
        row.update(note='Synthetic independent mechanism and observable result', distinct_angle_verified=True)
        self.assertEqual(self.errors(),[])
        row.update(status='duplicate')
        self.rejected('existing episode')

    def test_sample_and_full_reject_before_any_adapter_subprocess(self):
        self.card["duplicate_check"].update(status="duplicate", duplicate=True)
        refresh_topic_selection_fixture(self.data)
        (self.root/'adapter.py').write_text('raise RuntimeError("must never run")')
        self.data['execution'] = {'entrypoint': {'file': 'adapter.py', 'sha256': hashlib.sha256((self.root/'adapter.py').read_bytes()).hexdigest()}}
        (self.root/'episode.json').write_text(json.dumps(self.data))
        # Only unrelated lock/baseline are isolated; actual entry/hash and selection run.
        with patch.object(render_gate, 'check_lock'), patch.object(render_gate, 'check_baseline'), patch.object(render_gate.subprocess, 'run') as child:
            for phase in ('sample', 'full'):
                code, record = render_gate.run_render(self.root/'episode.json', phase, [], phase+'.mp4', phase+'.json')
                self.assertEqual(code, 1); self.assertEqual(record['result'], 'blocked')
                self.assertTrue(any('existing episode' in e for e in record['preflight_errors']))
            child.assert_not_called()

    def test_cover_only_does_not_invent_topic_selection_approval(self):
        errors, _ = check_episode.check({}, self.root, 'covers')
        self.assertFalse(any('topic selection' in e for e in errors)); self.assertTrue(errors)

    def test_only_dedup_is_required(self):
        card = self.card
        lookup = card["duplicate_check"]
        lookup["candidate"]["mechanisms"] = ""
        lookup["editorial_exclusion"] = "legacy-ban"
        card.clear()
        card.update(topic=lookup["candidate"]["topic"], duplicate_check=lookup)
        self.data["brief"] = {"topic_selection": card}
        self.assertEqual(self.errors(False), [])
        card.update(editorial_screen={"invalid": True}, disqualifiers=["specialist_only_hook"])
        self.assertEqual(self.errors(False), [])
        card.pop("duplicate_check")
        self.rejected("unchecked", False)


if __name__ == "__main__":
    unittest.main()
