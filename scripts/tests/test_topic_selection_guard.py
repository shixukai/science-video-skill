"""Synthetic editorial-input regressions; never proof of interest or actual selection."""
import contextlib
import copy
from datetime import date, timedelta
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
from topic_selection_fixture import attach_topic_selection_fixture, refresh_topic_selection_fixture, synthetic_engineering_reach
from topic_selection_guard import DISQUALIFIERS, selection_context_sha256, validate_topic_selection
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

    def test_one_principle_needs_verified_contrast_and_both_votes(self):
        screen = self.card["editorial_screen"]
        depth = screen["depth_review"]
        depth["dependencies"].pop()
        pair = dict(baseline="Synthetic steady travel", changed="Synthetic stall",
                    source="evidence:trial", inspected_at="Trial A and B")
        depth["contrast"] = pair
        self.assertEqual(self.errors(), [])
        for key in pair:
            depth["contrast"] = dict(pair, **{key: None})
            self.rejected("inspected contrast")
        depth["contrast"] = dict(pair, changed=pair["baseline"])
        self.rejected("inspected contrast")
        depth["contrast"] = pair
        screen["independent_review"]["technical"]["settles_question"] = True
        self.rejected("strongest one-sentence")
        screen["independent_review"]["technical"]["settles_question"] = False
        screen["independent_review"]["audience"]["verdict"] = "reject"
        self.rejected("independent audience")

    def test_known_conclusion_requires_new_discriminating_demonstration(self):
        row = self.card["editorial_screen"]["comparisons"][0]
        row.update(same_knowledge=True, same_question=True, same_demonstration=False,
                   same_payoff=True, new_test="Synthetic timing trial separates load from delay")
        self.assertEqual(self.errors(), [])
        for value in (None, row["visible_proof"], "<pending>"):
            row["new_test"] = value
            self.rejected("new_test")
        row.update(same_demonstration=True, same_payoff=False)
        self.rejected("repeats knowledge")
        row.update(same_question=False, same_payoff=True)
        self.rejected("recycled")
        row.update(same_payoff=False, same_question=None)
        self.rejected("needs reviewed")
        row.update(same_question=False)
        self.assertEqual(self.errors(), [])

    def test_independent_vetoes(self):
        screen = self.card["editorial_screen"]
        votes = screen.pop("independent_review")
        self.rejected("independent review")
        for role, key, value, error in [
            ("audience", "agent_id", votes["proposer_id"], "distinct proposer"),
            ("technical", "agent_id", votes["audience"]["agent_id"], "distinct proposer"),
            ("technical", "reply_ref", votes["audience"]["reply_ref"], "reply references"),
            ("audience", "title_only", False, "title alone"),
            ("audience", "verdict", "reject", "audience approval"),
            ("technical", "verdict", "reject", "technical approval"),
            ("technical", "question", "Earlier title", "exact question"),
            ("technical", "interaction", "", "interaction"),
            ("technical", "strongest_answer", "Weaker answer", "first_explanation"),
        ]:
            with self.subTest(role=role, key=key):
                screen["independent_review"] = copy.deepcopy(votes)
                screen["independent_review"][role][key] = value
                self.rejected(error)

    def test_escalator_one_sentence_veto_even_with_two_passes(self):
        from topic_selection_guard import editorial_screen_errors
        from topic_selection_fixture import synthetic_editorial_screen
        title = "自动扶梯到了出口，两级台阶怎么就齐平了？"
        screen = synthetic_editorial_screen(title)
        review = screen["independent_review"]["technical"]
        review["strongest_answer"] = screen["first_explanation"] = "前一级已经走平，后一级继续上升，直到追平。"
        review["settles_question"] = True
        errors = editorial_screen_errors(screen, title, title_subject="自动扶梯")
        self.assertIn("strongest one-sentence answer settles the question or was not tested", errors)
        review["settles_question"] = False
        self.assertTrue(any("retired automatic pitch" in e for e in editorial_screen_errors(screen, title)))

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

    def test_work_identity_and_independent_inspection_evidence(self):
        rows = self.card["editorial_screen"]["comparisons"]
        rows[0]["source"] = "https://www.youtube.com/watch?v=123456ABCDE"
        for alias in ("https://youtu.be/123456ABCDE?t=42",
                      "https://m.youtube.com/shorts/123456ABCDE"):
            rows[1]["source"] = alias
            self.rejected("distinct original work")
        rows[1]["source"] = "https://www.youtube.com/watch?v=123456ABCDF"
        self.assertEqual(self.errors(), [])
        rows[0]["source"] = "https://www.douyin.com/video/1234567890123456789"
        rows[1]["source"] = "https://www.iesdouyin.com/share/video/1234567890123456789/"
        self.rejected("distinct original work")
        rows[1]["source"] = "https://www.douyin.com/discover?modal_id=1234567890123456789"
        self.rejected("distinct original work")
        rows[1]["source"] = "https://v.douyin.com/unresolved/"
        self.rejected("distinct original work")
        rows[1]["source"] = "https://www.douyin.com/video/1234567890123456788"
        self.assertEqual(self.errors(), [])
        for field in ("answer", "visible_proof", "remaining_gap"):
            rows[1][field] = rows[0][field]
        self.rejected("same evidence description")
        rows[0]["visible_proof"] = "The gauge reads -10 C"
        rows[1]["visible_proof"] = "The gauge reads 10 C"
        self.assertEqual(self.errors(), [])

    def test_mobile_aliases_and_unresolved_short_links_do_not_add_works(self):
        first, other = self.card["editorial_screen"]["comparisons"]
        for original, alias in (
            ("youtube.com/watch?v=123456ABCDE", "music.youtube.com/watch?v=123456ABCDE&list=other"),
            ("douyin.com/video/123", "m.douyin.com/video/123/?share=2"),
            ("douyin.com/video/123", "m.iesdouyin.com/share/video/123"),
            ("bilibili.com/video/BV1abcdeFG23", "m.bilibili.com/video/BV1abcdeFG23/?p=2"),
        ):
            with self.subTest(alias=alias):
                first["source"], other["source"] = "https://" + original, "https://" + alias
                self.rejected("distinct original work")
        for unresolved in ("b23.tv/code", "v.douyin.com/code", "www.b23.tv./code",
                           "music.youtube.com/watch?v=123456ABCDE&v=123456ABCDF"):
            other["source"] = "https://" + unresolved
            self.rejected("distinct original work")
        other["source"] = "https://music.youtube.com/watch?v=123456ABCDF"
        self.assertEqual(self.errors(), [])

    def test_bilibili_encoded_aliases_and_unreadable_video_routes(self):
        first, other = self.card["editorial_screen"]["comparisons"]
        first["source"] = "https://www.bilibili.com/video/BV1abcdeFG23"
        for path in ("video/%42V1abcdeFG23", "%76ideo/BV1ab%63de%46G23/?p=2", "video",
                     "video/%2542V1abcdeFG23", "video/not-a-work", "video/BV1abcdeFG24/extra",
                     "video/BV1abcdeFG24%2F", "video%2FBV1abcdeFG24", "video/BV%ZZ", "video/BV123"):
            with self.subTest(path=path):
                other["source"] = "https://m.bilibili.com/" + path
                self.rejected("distinct original work")
        # Do not fold the identifier's case or reject non-video articles.
        for path in ("video/BV1abcdefG23", "video/%42V1abcdeFG24", "read/cv123"):
            other["source"] = "https://m.bilibili.com/" + path
            self.assertEqual(self.errors(), [])
        first["source"] = "https://www.bilibili.com/video/av123"
        other["source"] = "https://m.bilibili.com/video/%61v1%323"
        self.rejected("distinct original work")

    def test_scientific_comparisons_preserve_units_signs_and_precision(self):
        first, other = self.card["editorial_screen"]["comparisons"]
        for field in ("answer", "remaining_gap"):
            other[field] = first[field]
        for a, b in (("1 mW", "1 MW"), ("-1.5 V", "+1.5 V"), ("1.5 V", "15 V"), ("Co", "CO")):
            with self.subTest(reading=a):
                first["visible_proof"], other["visible_proof"] = a, b
                self.assertEqual(self.errors(), [])
                other["visible_proof"] = f"  {a}。 "
                self.rejected("same evidence description")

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
            for field in ("duplicate", "matches", "warnings", "index_path", "editorial_exclusion"):
                with self.subTest(status=check["status"], missing=field):
                    self.card["duplicate_check"] = {k: v for k, v in check.items() if k != field}
                    self.rejected("series lookup")
            for field, bad in (("duplicate", 0), ("duplicate", None), ("duplicate", "false"),
                               ("matches", None), ("matches", {}), ("warnings", None),
                               ("warnings", False), ("index_path", ""), ("editorial_exclusion", [])):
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

    def test_editorial_hypothesis_needs_no_fabricated_feedback_or_popularity(self):
        self.assertEqual(self.card['audience_evidence'], [])
        self.assertEqual(self.errors(), [])
        self.assertNotIn('popularity', self.card)

    def test_title_wording_is_checked_separately_from_topic_merit(self):
        current = self.data["topic"]["current"]
        for question in ("自行车 换大盘，链条怎么没上去？", "为什么公路车切到大盘时链条会响？",
                         "电梯按了关门键，门怎么还没关？"):
            with self.subTest(question=question):
                current["question"] = self.card["editorial_screen"]["depth_review"]["question"] = question
                for vote in ("audience", "technical"):
                    self.card["editorial_screen"]["independent_review"][vote]["question"] = question
                self.rejected("title wording")
        for question in ("给自行车换大盘需要拆链条吗？", "骑自行车换挡时，链条为什么会响？",
                         "电梯门为什么又开了？", "按了关门键，电梯门为什么没马上关上？",
                         "缆车进站后为什么会慢下来？"):
            current["question"] = self.card["editorial_screen"]["depth_review"]["question"] = question
            for vote in ("audience", "technical"):
                self.card["editorial_screen"]["independent_review"][vote]["question"] = question
            self.card["duplicate_check"]["candidate"]["title"] = question
            self.assertEqual(self.errors(), [], question)
        for obj in (current, self.data):
            obj["title"] = "自行车换大盘，链条怎么没上去？"
            self.rejected("title wording")
            del obj["title"]

    def test_title_subject_in_question_and_export_without_forcing_it_first(self):
        current = self.data["topic"]["current"]
        current["title_subject"] = "自行车"
        for text, valid in (("骑自行车换挡，链条为什么有时不能马上挂上大齿盘？", True),
                            ("换挡时，自行车链条为什么会响？", True),
                            ("换挡时，链条为什么会响？", False)):
            current["question"] = self.card["editorial_screen"]["depth_review"]["question"] = text
            for vote in ("audience", "technical"):
                self.card["editorial_screen"]["independent_review"][vote]["question"] = text
            self.card["duplicate_check"]["candidate"]["title"] = text
            if valid:
                self.assertEqual(self.errors(), [])
            else:
                self.rejected("title_subject")
        current["question"] = self.card["editorial_screen"]["depth_review"]["question"] = "自行车链条为什么会响？"
        for vote in ("audience", "technical"):
            self.card["editorial_screen"]["independent_review"][vote]["question"] = "自行车链条为什么会响？"
        self.card["duplicate_check"]["candidate"]["title"] = current["question"]
        self.data["title"] = "链条为什么会响？"
        self.rejected("title_subject")
        self.data["title"] = "Why does the chain on a bicycle make noise?"
        self.assertEqual(self.errors(), [])

    def test_excluded_subject_in_open_pilot_or_demonstration(self):
        for title in ("打 印 机进纸为何不停？", "Laser-printers feed", "搓纸轮为什么不打滑？",
                      "两张纸一起走，下面那张怎么停住了？"):
            with self.subTest(title=title):
                self.data['topic']['current']['title'] = title
                self.rejected('creator excluded')
        self.data['topic']['current']['title'] = '两张纸怎么只走一张？'
        self.card['causal_visualization'] = '让观众看清分纸垫'
        self.rejected('creator excluded')

    def test_exclusion_does_not_scan_reasons_or_block_unrelated_words(self):
        self.data['topic']['current']['question'] = 'How fast can a sprinter run?'
        self.card['editorial_screen']['depth_review']['question'] = self.data['topic']['current']['question']
        for vote in ("audience", "technical"):
            self.card["editorial_screen"]["independent_review"][vote]["question"] = self.data['topic']['current']['question']
        self.card['duplicate_check']['candidate']['title'] = self.data['topic']['current']['question']
        self.card['alternatives'][0]['not_selected_reason'] = 'Creator ruled out printers.'
        self.card['alternatives'][0]['not_selected_reason'] += ' 棘轮和推车也已排除。'
        self.assertEqual(self.errors(), [])

    def test_declined_families_follow_mechanisms_not_every_wheel(self):
        for title in ('棘轮梅花扳手', '自行车飞轮', '手 推 车', '万向轮侧摆',
                      '购物车轮子抖', 'caster shimmy', 'ratcheting wrench', 'bike freehub'):
            with self.subTest(title=title):
                self.data['topic']['current']['title'] = title
                self.rejected('creator excluded')
        for title in ('飞轮储能', '水龙头手柄', '购物车优惠券', '洗衣机滚筒'):
            with self.subTest(title=title):
                self.data['topic']['current']['title'] = title
                self.assertEqual(self.errors(), [])
        mechanism = self.card['editorial_screen']['depth_review']['dependencies'][0]
        mechanism['mechanism'] = '换了外壳的超越离合器'
        self.rejected('declined_ratchet_freewheel_family')

    def test_public_and_frequent_are_independent_requirements(self):
        screen = self.card['editorial_screen']
        reach = screen.pop('daily_reach')
        self.rejected('daily_reach')
        for audience, frequency in (('specialists', 'daily'), ('general_public', 'occasional'),
                                    ('general_public', None), ('unknown', 'most_days')):
            with self.subTest(audience=audience, frequency=frequency):
                screen['daily_reach'] = dict(reach, audience=audience, frequency=frequency)
                self.rejected('general-public')
        screen['daily_reach'] = dict(reach, frequency='daily')
        self.assertEqual(self.errors(), [])

    def test_engineering_reach_needs_its_own_evidence_and_one_route(self):
        screen = self.card['editorial_screen']
        reach = synthetic_engineering_reach()
        screen['engineering_reach'] = reach
        self.rejected('choose one')
        screen['daily_reach'] = None
        self.assertEqual(self.errors(), [])
        del screen['daily_reach']
        self.assertEqual(self.errors(), [])
        for field in reach:
            with self.subTest(field=field):
                screen['engineering_reach'] = dict(reach, **{field: '<placeholder>'})
                self.rejected('engineering_reach')
        for invalid in (dict(audience='specialists'), dict(source=screen['incident_source']),
                        dict(decisive_frame=reach['visible_difference'])):
            with self.subTest(invalid=invalid):
                screen['engineering_reach'] = dict(reach, **invalid)
                self.rejected('engineering_reach')
        screen['engineering_reach'] = None
        self.rejected('daily_reach')

    def test_engineering_reach_keeps_depth_exclusions_and_review_binding(self):
        screen = self.card['editorial_screen']
        del screen['daily_reach']
        reach = screen['engineering_reach'] = synthetic_engineering_reach()
        self.assertEqual(self.errors(), [])
        reach['decisive_frame'] = 'A different contact on the second run'
        self.rejected('stale topic', refresh=False)
        reach['tracked_subject'] = '被遮住的打印机'
        self.rejected('creator excluded')
        screen['engineering_reach'] = synthetic_engineering_reach()
        screen['depth_review']['dependencies'].pop()
        self.rejected('indispensable')

    def test_missing_engineering_proof_stops_plan_and_g1(self):
        screen = self.card['editorial_screen']
        del screen['daily_reach']
        screen['engineering_reach'] = synthetic_engineering_reach()
        del screen['engineering_reach']['decisive_frame']
        refresh_topic_selection_fixture(self.data)
        plan, _ = check_episode.check(self.data, self.root, 'plan')
        for errors in (plan, check_stage(self.data, self.root, 'G1')):
            self.assertTrue(any('engineering_reach' in e for e in errors), errors)

    def test_single_incident_and_copied_claims_do_not_establish_reach(self):
        screen = self.card['editorial_screen']
        reach = screen['daily_reach']
        screen['incident_source'] = 'https://example.org/thread'
        for invalid in (dict(source='https://www.example.org/thread?share=2'),
                        dict(source='pending'), dict(inspected_at='<placeholder>'),
                        dict(routine=screen['everyday_incident']), dict(basis=reach['routine'])):
            with self.subTest(invalid=invalid):
                screen['daily_reach'] = dict(reach, **invalid)
                self.rejected('daily_reach')

    def test_depth_needs_an_ordinary_contrast_and_a_failed_prediction(self):
        screen = self.card['editorial_screen']
        for invalid in (None, '待定', screen['visible_test'], screen['daily_reach']['routine']):
            with self.subTest(invalid=invalid):
                screen['depth_review']['everyday_change'] = invalid
                self.rejected('everyday_change')
        screen['expected_result'] = screen['new_judgment']
        self.rejected('failed everyday prediction')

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

    def test_retired_angles_and_astronomy_are_rejected_before_production(self):
        for question in ('土星的环去哪了', '银河系有多大', '为什么月球越走越远',
                         '火车外轮多走的路', '钢珠怎样进入轴承', '铝板变易拉罐',
                         '超市购物车在斜坡上靠什么停住'):
            with self.subTest(question=question):
                self.data['topic']['current']['question'] = question
                self.rejected('creator excluded')

    def test_unrelated_application_still_eligible(self):
        for title in ('太阳能热水器', '轴承异响', '火车座椅', '易拉罐外壁水滴'):
            with self.subTest(title=title):
                self.data['topic']['current']['title'] = title
                self.assertEqual(self.errors(), [])

    def test_unsourced_everyday_premise_or_transparent_hype_blocked(self):
        self.card['editorial_screen']['incident_source'] = 'real life'
        self.card['editorial_screen']['new_judgment'] = '涨知识'
        self.rejected('traceable source')
        self.rejected('new_judgment')

    def test_same_result_or_unread_comparison_is_not_a_winner(self):
        for value in (True, None, 'false'):
            self.card['editorial_screen']['comparisons'][0]['same_payoff'] = value
            self.rejected('recycled or unverified')

    def test_comparisons_must_be_distinct_and_inspected(self):
        a, b = self.card['editorial_screen']['comparisons']
        b['source'] = a['source'] + '?share=2'
        a['inspected_at'] = ''
        self.rejected('distinct original work')
        self.rejected('inspected_at')

    def test_repeat_query_and_search_surface_not_independent(self):
        case = self.card['editorial_screen']
        case.update(queries=['same', 'Same?'],surfaces=['site','site'])
        self.rejected('formulations')
        self.rejected('surfaces')

    def test_no_selection_by_omitting_editorial_evidence(self):
        del self.card['editorial_screen']
        self.rejected('editorial_screen required')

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

    def test_one_step_and_unassessed_are_not_selections(self):
        case = self.card['editorial_screen']
        del case['single_reveal_sufficient']
        self.rejected('single-reveal')
        for value in (True, None, 'false'):
            case['single_reveal_sufficient'] = value
            self.rejected('single-reveal')

    def test_repeating_first_answer_does_not_create_depth(self):
        case = self.card['editorial_screen']
        for field in ('unresolved_result','causal_link','new_judgment'):
            old = case[field]
            case[field] = case['first_explanation'] + '!'
            self.rejected('depth test')
            case[field] = old

    def test_missing_or_template_depth_is_not_accepted(self):
        case = self.card['editorial_screen']
        del case['causal_link']
        self.rejected('depth test')
        case['causal_link'] = '<explain the next step>'
        self.rejected('depth test')

    def test_declined_drum_angle_is_narrow(self):
        here = self.data['topic']['current']
        for question in ('衣服明明一边一半，洗衣机怎么还会跳？', '滚筒内两团湿衣一样重为什么还抖',
                         '洗衣机脱水，前后错位的衣物为什么会引起扭摆'):
            with self.subTest(question=question):
                here['question'] = question
                self.rejected('creator excluded')
        for question in ('洗衣机门封为什么积水', '洗衣机排水泵为什么振动', '洗碗机怎么烘干'):
            with self.subTest(question=question):
                here['question'] = question
                self.card['editorial_screen']['depth_review']['question'] = question
                for vote in ("audience", "technical"):
                    self.card["editorial_screen"]["independent_review"][vote]["question"] = question
                self.card['duplicate_check']['candidate']['title'] = question
                self.assertEqual(self.errors(), [])

    def test_depth_review_cannot_be_omitted_or_reused(self):
        screen = self.card['editorial_screen']
        review = screen.pop('depth_review')
        self.rejected('depth_review required')
        screen['depth_review'] = review
        review['question'] = 'A different question'
        self.rejected('different question')

    def test_depth_review_blocks_toy_and_unassessed_cases(self):
        review = self.card['editorial_screen']['depth_review']
        for findings in (None, False, '[]', ['single_rule'], ['toy_arithmetic'],
                         ['routine_sequence'], ['cosmetic_variant'], ['independent_facts']):
            with self.subTest(findings=findings):
                review['disqualifiers'] = findings
                self.rejected('depth disqualifiers')
        del review['disqualifiers']
        self.rejected('depth disqualifiers')

    def test_each_indispensable_mechanism_needs_its_own_loss_and_passage(self):
        review = self.card['editorial_screen']['depth_review']
        one, two = review['dependencies']
        for deps in ([], [one], [one,None], [one, dict(two,mechanism=one['mechanism']+'!')],
                     [one, dict(two,loss_if_removed=one['loss_if_removed']+'。')],
                     [one, dict(two,loss_if_removed='<explain later>')]):
            with self.subTest(deps=deps):
                review['dependencies'] = deps
                self.rejected('indispensable mechanisms')
        for bad in (dict(two,source='unread'), dict(two,inspected_at='TODO'),
                    dict(two,inspected_at=one['inspected_at']+'!')):
            review['dependencies'] = [one,bad]
            self.rejected('traceable source passage')
        review['dependencies'] = [one,two]
        self.assertEqual(self.errors(), [])

    def test_simple_pairing_and_counting_vetoes_are_narrow(self):
        for title in ('四个秤斗怎么配对装两袋', '坚果装两袋为何不能先凑100克',
                      '把楼层键搬到电梯外面能少停几站'):
            self.data['topic']['current']['title'] = title
            self.rejected('creator excluded')
        for title in ('包装机如何连续封口', '电梯的曳引系统'):
            self.data['topic']['current']['title'] = title
            self.assertEqual(self.errors(), [])

    def test_depth_failure_stops_plan_and_g1(self):
        del self.card['editorial_screen']['depth_review']
        refresh_topic_selection_fixture(self.data)
        plan, _ = check_episode.check(self.data, self.root, 'plan')
        for errors in (plan, check_stage(self.data, self.root, 'G1')):
            self.assertTrue(any('depth_review required' in e for e in errors), errors)

    def test_daily_reach_failure_stops_plan_and_g1(self):
        self.card['editorial_screen']['daily_reach']['frequency'] = 'occasional'
        refresh_topic_selection_fixture(self.data)
        plan, _ = check_episode.check(self.data, self.root, 'plan')
        for errors in (plan, check_stage(self.data, self.root, 'G1')):
            self.assertTrue(any('daily_reach' in issue for issue in errors), errors)

    def test_missing_card_blocks(self):
        self.data['brief'].pop('topic_selection'); self.rejected('selection card', False)

    def test_child_audience_cannot_replace_adult_editorial_scope(self):
        self.card['audience_category'] = 'primary_school'; self.rejected('ordinary adult')

    def test_prior_knowledge_required(self):
        self.data['brief']['audience_start']['assumed_knowledge'] = []; self.rejected('prior knowledge')

    def test_specific_audience_required(self):
        self.data['brief']['audience'] = 'TODO'; self.rejected('specific adult')

    def test_answer_and_transfer_payoff_required(self):
        for obj, field in ((self.data['brief'], 'one_sentence_answer'), (self.data['brief']['understanding_targets'], 'transfer')):
            old = obj[field]; obj[field] = ''; self.rejected('payoff'); obj[field] = old

    def test_question_required(self):
        self.data['topic']['current']['question'] = '待定'; self.rejected('specific topic question')

    def test_each_core_card_field_required(self):
        for field in ('conflict_or_question', 'adult_relevance', 'knowledge_increment', 'causal_visualization'):
            old = self.card[field]; self.card[field] = '有趣'; self.rejected(field); self.card[field] = old

    def test_declared_unreviewed_placeholders_are_missing_not_editorial_content(self):
        for placeholder in ('待审', '未审', '待验', '未验', '待核', '不适用', '未核实', '未完成'):
            for field in ('conflict_or_question', 'adult_relevance', 'knowledge_increment', 'causal_visualization'):
                old = self.card[field]; self.card[field] = placeholder; self.rejected(field); self.card[field] = old
            for field in ('materials_and_rights_plan', 'method', 'constraints'):
                old = self.card['feasibility'][field]; self.card['feasibility'][field] = placeholder
                self.rejected('feasibility ' + field); self.card['feasibility'][field] = old
            for field in ('reviewer', 'reason'):
                old = self.card['review'][field]; self.card['review'][field] = placeholder
                self.rejected('actual editor'); self.card['review'][field] = old

    def test_feasible_plan_does_not_require_already_made_assets(self):
        self.assertNotIn('assets', self.data); self.assertEqual(self.errors(), [])

    def test_feasibility_plan_fields_required(self):
        for field in ('materials_and_rights_plan', 'method', 'constraints'):
            old = self.card['feasibility'][field]; self.card['feasibility'][field] = 'TODO'
            self.rejected('feasibility ' + field); self.card['feasibility'][field] = old

    def test_unresolved_feasibility_gap_blocks(self):
        self.card['feasibility']['blocking_gaps'] = ['No permitted way to show the claimed event']
        self.rejected('unresolved feasibility')

    def test_common_knowledge_title_repackaging_and_asset_led_reject_even_selected(self):
        for reason in DISQUALIFIERS:
            with self.subTest(reason=reason):
                self.card['disqualifiers'] = [reason]; self.rejected('disqualifiers')
        self.card['disqualifiers'] = ['another declared failure']; self.rejected('disqualifiers')

    def test_renaming_title_cannot_clear_declared_failure(self):
        self.card['disqualifiers'] = ['title_only_change']; self.data['title'] = 'A dramatic new headline'
        self.rejected('disqualifiers')

    def test_rejected_pending_or_revise_decision_blocks(self):
        for status in ('pending', 'revise', 'rejected', 'pass', None):
            self.card['review']['status'] = status; self.rejected('editorial decision')

    def test_editor_and_reason_cannot_be_empty_or_machine_score(self):
        for field in ('reviewer', 'reason'):
            old = self.card['review'][field]; self.card['review'][field] = 'pass'
            self.rejected('actual editor'); self.card['review'][field] = old

    def test_real_source_ids_required_unique_and_resolved(self):
        for refs in ([], ['missing'], [None], ['TOPIC_SELECTION_SYNTHETIC'] * 2, 'TOPIC_SELECTION_SYNTHETIC'):
            self.card['source_ids'] = refs; self.assertTrue(self.errors())

    def test_ambiguous_source_id_blocks(self):
        self.data['sources'].append(copy.deepcopy(self.data['sources'][0])); self.rejected('ambiguous')

    def test_source_url_malformed_or_nonweb_blocks_without_crash(self):
        for url in ('', 'file:///tmp/source', 'https://[bad', 'https:///no-host', 123):
            self.data['sources'][0]['url'] = url; self.rejected('traceable URL')

    def test_source_scope_publisher_title_required(self):
        for field in ('title', 'publisher', 'scope_note'):
            old = self.data['sources'][0][field]; self.data['sources'][0][field] = ''
            self.rejected('main source ' + field); self.data['sources'][0][field] = old

    def test_source_check_date_actual_and_not_future(self):
        for value in ('not-a-date', (date.today() + timedelta(days=1)).isoformat(), None):
            self.data['sources'][0]['accessed_on'] = value; self.rejected('date')

    def test_observed_interest_claim_requires_real_traceable_evidence(self):
        self.card['interest_basis'] = 'observed_audience_evidence'; self.rejected('real evidence')

    def add_evidence(self):
        (self.root/'audience.txt').write_text('Synthetic evidence bytes, no actual participant or audience claim.')
        self.card['audience_evidence'] = [{'file': 'audience.txt', 'sha256': hashlib.sha256((self.root/'audience.txt').read_bytes()).hexdigest(),
            'origin_reference': 'Synthetic local fixture only', 'observed_scope': 'Synthetic field test only', 'limitations': 'No real interest measured'}]
        self.card['interest_basis'] = 'observed_audience_evidence'

    def test_optional_evidence_hash_and_limitations_checked(self):
        self.add_evidence(); self.assertEqual(self.errors(), [])
        self.card['audience_evidence'][0]['limitations'] = ''; self.rejected('limitations')

    def test_claimed_audience_evidence_missing_or_stale_bytes_rejected(self):
        self.add_evidence(); (self.root/'audience.txt').write_text('changed')
        self.rejected('hash')
        (self.root/'audience.txt').unlink(); self.rejected('missing')

    def test_audience_evidence_outside_packet_rejected(self):
        self.add_evidence(); self.card['audience_evidence'][0]['file'] = '../outside.txt'; self.rejected('unsafe')

    def test_unknown_interest_basis_rejected(self):
        self.card['interest_basis'] = 'guaranteed_viral'; self.rejected('interest basis')

    def test_context_locks_topic_audience_payoff_and_sources(self):
        for obj, field in ((self.data['topic']['current'], 'question'), (self.data['brief'], 'audience'),
                           (self.data['brief']['understanding_targets'], 'transfer'), (self.data['sources'][0], 'scope_note'),
                           (self.card['feasibility'], 'method')):
            old = obj[field]; obj[field] += ' changed'; self.rejected('stale', False); obj[field] = old

    def test_review_metadata_only_does_not_change_design_context(self):
        before = selection_context_sha256(self.data)
        self.card['review']['reason'] = 'A clarified synthetic rationale'; self.card['review']['reviewer'] = 'Different synthetic editor'
        self.assertEqual(selection_context_sha256(self.data), before); self.assertEqual(self.errors(False), [])

    def test_topic_selection_context_changes_sample_design_context(self):
        before = render_gate.design_context(self.data, [])
        self.card['knowledge_increment'] += ' changed'; refresh_topic_selection_fixture(self.data)
        self.assertNotEqual(render_gate.design_context(self.data, []), before)

    def test_nonfinite_selection_input_reports_error(self):
        self.card['unexpected_number'] = float('nan'); self.rejected('finite JSON', False)

    def test_real_plan_and_direct_g1_require_card(self):
        self.data['brief'].pop('topic_selection')
        errors, _ = check_episode.check(self.data, self.root, 'plan')
        self.assertTrue(any('selection card' in e for e in errors))
        self.assertTrue(any('selection card' in e for e in check_stage(self.data, self.root, 'G1')))

    def test_sample_and_full_reject_before_any_adapter_subprocess(self):
        self.card['disqualifiers'] = ['common_knowledge_only']
        self.card['editorial_screen']['depth_review']['dependencies'].pop()
        refresh_topic_selection_fixture(self.data)
        (self.root/'adapter.py').write_text('raise RuntimeError("must never run")')
        self.data['execution'] = {'entrypoint': {'file': 'adapter.py', 'sha256': hashlib.sha256((self.root/'adapter.py').read_bytes()).hexdigest()}}
        (self.root/'episode.json').write_text(json.dumps(self.data))
        # Only unrelated lock/baseline are isolated; actual entry/hash and selection run.
        with patch.object(render_gate, 'check_lock'), patch.object(render_gate, 'check_baseline'), patch.object(render_gate.subprocess, 'run') as child:
            for phase in ('sample', 'full'):
                code, record = render_gate.run_render(self.root/'episode.json', phase, [], phase+'.mp4', phase+'.json')
                self.assertEqual(code, 1); self.assertEqual(record['result'], 'blocked')
                self.assertTrue(any('disqualifiers' in e for e in record['preflight_errors']))
                self.assertTrue(any('indispensable mechanisms' in e for e in record['preflight_errors']))
            child.assert_not_called()

    def test_cover_only_does_not_invent_topic_selection_approval(self):
        errors, _ = check_episode.check({}, self.root, 'covers')
        self.assertFalse(any('topic selection' in e for e in errors)); self.assertTrue(errors)


    def test_editorial_selection_requires_a_real_alternative(self):
        for value in (None, [], 'another topic'):
            self.card['alternatives']=value
            self.rejected('alternative')

    def test_alternative_needs_a_question_and_specific_reason(self):
        for field in ('question','not_selected_reason'):
            self.card['alternatives']=[{'question':'A different synthetic question','not_selected_reason':'Synthetic comparative editorial rationale'}]
            self.card['alternatives'][0][field]='有趣'
            self.rejected('alternative')

    def test_selected_question_cannot_be_its_own_alternative(self):
        self.card['alternatives'][0]['question']=' SYNTHETIC TOPIC QUESTION?! '
        self.rejected('distinct question')

    def test_duplicate_alternative_questions_are_rejected(self):
        self.card['alternatives']*=2
        self.rejected('distinct question')

    def test_changed_comparison_requires_selection_review(self):
        self.card['alternatives'][0]['not_selected_reason']+=' changed'
        self.rejected('stale',False)

    def test_explicit_user_topic_does_not_require_fabricated_alternatives(self):
        (self.root/'request.txt').write_text('Synthetic explicit technical teaching request.',encoding='utf-8')
        self.card.update(selection_origin='user_requested',user_request_reference='synthetic request',
            user_request_evidence={'file':'request.txt','sha256':hashlib.sha256((self.root/'request.txt').read_bytes()).hexdigest()},
            scope_reason='Explain the requested technical foundation to its specified audience')
        self.card.pop('alternatives',None)
        self.card['disqualifiers']=['specialist_only_hook']
        self.assertEqual(self.errors(),[])


if __name__ == '__main__': unittest.main()
