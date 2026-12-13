"""Opening-hook plan, measurement and evidence tests on synthetic media only."""
import copy
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from opening_hook import check_hook_plan, hook_plan_sha256, load_policy, measure, sha256_file, spoken_units, validate_opening_hook
from opening_alignment_guard import check_opening_plan

POLICY = load_policy()
FULL_POLICY = {"opening_hook": POLICY}
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def good_opening():
    return {
        "shot_ids": ["SH1"],
        "voiceover": "冰是固体，却浮在水上。同样多的水，结冰后体积变大了。",
        "hook": {
            "pattern": "strange_phenomenon",
            "first_frame": "冰块正落入透明水杯",
            "visual_event": "冰块落入杯中并浮起",
            "frame0_motion": "冰块在第0帧已在下落途中",
            "first_sound": "冰块入水的清脆声与旁白同时起",
            "first_line": "冰是固体，却浮在水上。",
            "payload_clause": "却浮在水上",
            "tension": "固体通常更密，冰却浮起",
            "muted_read": "静音也能看到冰落水后浮起并读到首句字幕",
            "phone_read": "竖屏信息流中横屏小窗内冰块占画面高度一半",
            "source_shot_id": "SH1",
            "return_in_body": "SH6 回到同一杯水解释密度",
            "candidates": [
                {"pattern": "strange_phenomenon", "first_frame": "冰块正落入透明水杯",
                 "source_shot_id": "SH1", "visual_event": "冰块落入杯中并浮起", "first_line": "冰是固体，却浮在水上。",
                 "tension": "反常", "selected": True, "lost_because": ""},
                {"pattern": "extreme_contrast", "first_frame": "冰与石子并排入水", "first_line": "冰浮起，固体石子却沉底。",
                 "visual_event": "石子下沉而冰块浮起",
                 "tension": "同为固体结果相反", "selected": False, "lost_because": "需要额外解释石子，首帧主体变成两个"},
                {"pattern": "stakes_in_action", "first_frame": "冻裂的水管", "first_line": "这根水管，是被冰撑裂的。",
                 "visual_event": "裂缝沿水管延伸",
                 "tension": "日常损失", "selected": False, "lost_because": "答案偏向膨胀力而不是浮起，承诺偏题"},
            ],
        },
    }


def current_episode():
    opening = good_opening()
    opening.update(title="浮冰", spoken_question="为什么冰能浮起？", answer_route="解释密度",
                   question_comparison="都是问冰浮起的原因", question_relation="specific_equivalent",
                   visual_handoff="跟着冰进入水面", cover_question="为什么冰能浮起？")
    return dict(workflow_version=3, scope={"kind": "episode"}, episode_id="SYNTHETIC",
                shots=[{"id": "SH1", "shotbook": {"action": opening["hook"]["visual_event"]}}],
                topic_alignment={"opening": opening})


class HookPlanTests(unittest.TestCase):
    def test_hook_candidates_need_different_events_and_the_real_winner(self):
        opening = good_opening()
        rows = opening["hook"]["candidates"]
        for row in rows:
            row["first_frame"] = rows[0]["first_frame"]
            del row["visual_event"]
        self.assertTrue(any("distinct visual events" in e for e in check_hook_plan(opening, POLICY)))
        rows[1]["visual_event"] = "Synthetic distinct action"
        rows[2]["first_frame"] = "A different first frame"
        self.assertTrue(any("same first_frame" in e for e in check_hook_plan(opening, POLICY)))
        for i, row in enumerate(rows):
            row["visual_event"] = f"Synthetic distinct action {i}"
        opening["hook"]["visual_event"] = rows[0]["visual_event"]
        self.assertEqual(check_hook_plan(opening, POLICY), [])
        rows[0]["first_line"] = "Another draft line"
        self.assertTrue(any("selected candidate first_line" in e for e in check_hook_plan(opening, POLICY)))
        rows[1]["pattern"] = []
        rows[1]["selected"] = "false"
        issues = check_hook_plan(opening, POLICY)
        self.assertTrue(any("pattern invalid" in e for e in issues))
        self.assertTrue(any("selected must be boolean" in e for e in issues))

    def test_cjk_spacing_does_not_create_a_new_visual_event(self):
        opening = good_opening()
        rows = opening["hook"]["candidates"]
        for row, frame in zip(rows, ("冰块，落入水杯", "冰块 落入水杯", "冰块落入水杯")):
            row["visual_event"] = frame
        self.assertTrue(any("distinct visual events" in e for e in check_hook_plan(opening, POLICY)))

    def test_current_plan_needs_explicit_events_not_first_frame_paraphrases(self):
        opening = good_opening()
        rows = opening["hook"]["candidates"]
        for row, frame in zip(rows, ("冰块掉进透明杯里的水，然后浮起来", "一块冰落入玻璃杯中的水，随后浮到水面",
                                     "杯中的水接住落下的冰块，冰块接着浮上来")):
            row["first_frame"] = frame
            del row["visual_event"]
        opening["hook"]["first_frame"] = rows[0]["first_frame"]
        self.assertTrue(any("distinct visual events" in e for e in check_hook_plan(opening, POLICY)))

    def test_current_plan_needs_the_winning_frame_and_real_first_action(self):
        data = current_episode()
        self.assertEqual(check_opening_plan(data), [])  # No media needed at G1.
        hook = data["topic_alignment"]["opening"]["hook"]
        winner = hook["candidates"][0]
        for key, value in (("first_frame", "车轮驶过海堤"), ("visual_event", "车轮转动"),
                           ("source_shot_id", "SH999")):
            winner[key] = value
            self.assertTrue(any("selected candidate " + key in e for e in check_opening_plan(data)))
            winner[key] = hook[key]
        winner["source_shot_id"] = hook["source_shot_id"] = "SH999"
        data["topic_alignment"]["opening"]["shot_ids"] = ["SH999"]
        self.assertTrue(any("unique first shot" in e for e in check_opening_plan(data)))
        data = current_episode()
        data["shots"][0]["shotbook"]["action"] = "车轮转动"
        self.assertTrue(any("shotbook.action" in e for e in check_opening_plan(data)))

    def test_current_plan_cannot_skip_hook_with_missing_or_null_record(self):
        data = current_episode()
        opening = data["topic_alignment"]["opening"]
        del opening["hook"]
        self.assertTrue(check_opening_plan(data))
        opening["hook"] = None
        self.assertTrue(check_opening_plan(data))
        data["qa"] = {"opening_hook": {"status": "not_applicable"}}
        self.assertTrue(check_opening_plan(data))
        data["qa"]["opening_hook"].update(not_applicable_reason="课堂内单独播放", commission_reference="委托书第2项")
        self.assertTrue(any("cannot waive" in e for e in check_opening_plan(data)))
        data["workflow_version"] = 2
        self.assertEqual(check_opening_plan(data), [])
        del data["qa"]
        data["workflow_version"] = 3
        data["scope"]["kind"] = "chapter"
        self.assertEqual(check_opening_plan(data), [])

    def test_current_hook_checked_through_stage_entry(self):
        from stage_checks import check_stage
        data = current_episode()
        data["qa"] = {"visual_frames": {"animation": {"next_action": "expand"}}}
        opening = data["topic_alignment"]["opening"]
        with tempfile.TemporaryDirectory() as folder:
            def hook_errors(stage):
                return [e for e in check_stage(data, folder, stage) if "opening hook" in e]
            self.assertEqual(hook_errors("G1"), [])
            self.assertTrue(any("qa.opening_hook required" in e for e in hook_errors("G3")))
            self.assertTrue(any("qa.opening_hook required" in e for e in hook_errors("G5")))
            data["qa"]["opening_hook"] = {"status": "not_applicable", "commission_reference": "draft note",
                                            "not_applicable_reason": "classroom"}
            for stage in ("G1", "G3", "G5"):
                self.assertTrue(any("cannot waive" in e for e in hook_errors(stage)))
            del data["qa"]["opening_hook"]
            data["qa"]["visual_frames"]["animation"]["next_action"] = "repair_sample"
            self.assertEqual(hook_errors("G3"), [])
            self.assertTrue(any("qa.opening_hook required" in e for e in hook_errors("G5")))
            del opening["hook"]
            for stage in ("G1", "G3", "G5"):
                self.assertTrue(any("requires opening.hook" in e for e in hook_errors(stage)))

    def test_complete_front_loaded_plan_passes(self):
        self.assertEqual(check_hook_plan(good_opening(), POLICY), [])

    def test_context_first_line_is_rejected(self):
        opening = good_opening()
        opening["hook"]["first_line"] = "杯子里放着一块普通的冰，同样是水，结冰后为什么会浮在水上？"
        opening["hook"]["payload_clause"] = "为什么会浮在水上"
        opening["voiceover"] = opening["hook"]["first_line"]
        errors = check_hook_plan(opening, POLICY)
        self.assertTrue(any("front-load" in e for e in errors), errors)

    def test_payload_must_be_quoted_and_voiceover_must_start_with_line(self):
        opening = good_opening()
        opening["hook"]["payload_clause"] = "冰会漂浮"
        opening["voiceover"] = "大家好。" + opening["voiceover"]
        errors = check_hook_plan(opening, POLICY)
        self.assertTrue(any("verbatim" in e for e in errors))
        self.assertTrue(any("must start with" in e for e in errors))

    def test_candidates_need_comparison(self):
        opening = good_opening()
        opening["hook"]["candidates"] = opening["hook"]["candidates"][:1]
        self.assertTrue(any("candidates" in e for e in check_hook_plan(opening, POLICY)))
        opening = good_opening()
        for c in opening["hook"]["candidates"]:
            c["pattern"] = "strange_phenomenon"
        self.assertTrue(any("two different patterns" in e for e in check_hook_plan(opening, POLICY)))
        opening = good_opening()
        opening["hook"]["candidates"][1]["lost_because"] = ""
        self.assertTrue(any("lost_because" in e for e in check_hook_plan(opening, POLICY)))

    def test_spoken_units_count_cjk_and_words(self):
        self.assertEqual(spoken_units("冰是固体，却浮在水上"), 9)
        self.assertEqual(spoken_units("5G芯片"), 3)

    def test_opening_guard_checks_hook_only_when_present(self):
        data = {"scope": {"kind": "episode"}, "topic_alignment": {"opening": {}}}
        legacy = check_opening_plan(data)
        self.assertFalse(any("opening hook" in e for e in legacy))
        data["topic_alignment"]["opening"]["hook"] = {}
        self.assertTrue(any("opening hook" in e for e in check_opening_plan(data)))

    def test_part_of_host_hook_requires_macro_host_and_whole_to_part_bridge(self):
        opening = good_opening()
        opening["hook"]["host_relation"] = "standalone"
        self.assertEqual(check_hook_plan(opening, POLICY), [])
        opening["hook"]["host_relation"] = "invalid_scope"
        self.assertTrue(any("host_relation" in e for e in check_hook_plan(opening, POLICY)))
        opening["hook"]["host_relation"] = "part_of_host"
        errors = check_hook_plan(opening, POLICY)
        self.assertTrue(any("host_system" in e for e in errors), errors)
        self.assertTrue(any("whole_to_part_bridge" in e for e in errors), errors)
        opening["hook"]["host_system"] = "一整台行驶中的双发客机发动机短舱"
        opening["hook"]["whole_to_part_bridge"] = "0-1.5s 先看到机翼下完整短舱进气，1.5-5.0s 连续半透明剖开外壳推入高压压气机级间安装位"
        self.assertEqual(check_hook_plan(opening, POLICY), [])

    def test_natural_everyday_opening_passes_while_clickbait_contrast_hook_fails(self):
        opening = good_opening()
        opening["hook"]["first_line"] = "岩石坡上稳稳停着几颗两厘米见方的粪粒。"
        opening["hook"]["payload_clause"] = "稳稳停着几颗两厘米见方的粪粒"
        opening["voiceover"] = opening["hook"]["first_line"] + "它的肠道出口明明是柔软的圆环。"
        opening["hook"]["candidates"][0]["first_line"] = opening["hook"]["first_line"]
        self.assertEqual(check_hook_plan(opening, POLICY), [])

        bad = good_opening()
        bad["hook"]["first_line"] = "圆出口竟能拉出方便便，袋熊是怎么做到的？"
        bad["hook"]["payload_clause"] = "圆出口竟能拉出方便便"
        bad["voiceover"] = bad["hook"]["first_line"]
        errors = check_hook_plan(bad, POLICY)
        self.assertTrue(any("clickbait contrast slogans" in e for e in errors), errors)

    def test_opening_filler_and_premature_spoiler_in_promise_are_rejected(self):
        bad_line = good_opening()
        bad_line["hook"]["first_line"] = "你知道吗，冰其实原理很简单。"
        bad_line["hook"]["payload_clause"] = "冰其实原理很简单"
        bad_line["voiceover"] = bad_line["hook"]["first_line"]
        errors = check_hook_plan(bad_line, POLICY)
        self.assertTrue(any("premature answer spoilers" in e for e in errors), errors)

        bad_promise = good_opening()
        bad_promise["viewing_promise"] = {"line": "其实原理很简单，就是密度变小了。", "fulfilled_by_scope_id": "R1", "time_s": 6.0}
        errors_p = check_hook_plan(bad_promise, POLICY)
        self.assertTrue(any("viewing_promise.line" in e for e in errors_p), errors_p)

        good_promise = good_opening()
        good_promise["viewing_promise"] = {"line": "温度越低，水分子怎么反而越排越松？", "fulfilled_by_scope_id": "R1", "time_s": 6.0}
        self.assertEqual(check_hook_plan(good_promise, POLICY), [])

    def test_everyday_pain_point_and_overlooked_detail_patterns_pass_while_definition_and_percentage_clickbait_fail(self):
        pain = good_opening()
        pain["hook"]["pattern"] = "everyday_pain_point"
        pain["hook"]["first_line"] = "端起敞口杯慢倒水，水反而顺着杯壁往下淌。"
        pain["hook"]["payload_clause"] = "水反而顺着杯壁往下淌"
        pain["voiceover"] = pain["hook"]["first_line"]
        pain["hook"]["candidates"][0]["pattern"] = "everyday_pain_point"
        pain["hook"]["candidates"][1]["pattern"] = "overlooked_detail"
        pain["hook"]["candidates"][0]["first_line"] = pain["hook"]["first_line"]
        self.assertEqual(check_hook_plan(pain, POLICY), [])

        detail = good_opening()
        detail["hook"]["pattern"] = "overlooked_detail"
        detail["hook"]["first_line"] = "加油枪嘴旁这颗小圆孔，决定了油满就自动停。"
        detail["hook"]["payload_clause"] = "决定了油满就自动停"
        detail["voiceover"] = detail["hook"]["first_line"]
        detail["hook"]["candidates"][0]["pattern"] = "overlooked_detail"
        detail["hook"]["candidates"][0]["first_line"] = detail["hook"]["first_line"]
        self.assertEqual(check_hook_plan(detail, POLICY), [])

        bad_def = good_opening()
        bad_def["hook"]["first_line"] = "所谓康达效应是指流体贴壁流动。"
        bad_def["hook"]["payload_clause"] = "流体贴壁流动"
        bad_def["voiceover"] = bad_def["hook"]["first_line"]
        self.assertTrue(any("premature answer spoilers" in e or "throat-clearing" in e for e in check_hook_plan(bad_def, POLICY)))

        bad_pct = good_opening()
        bad_pct["hook"]["first_line"] = "冰浮在水上，90%的人都被误导了。"
        bad_pct["hook"]["payload_clause"] = "90%的人都被误导了"
        bad_pct["voiceover"] = bad_pct["hook"]["first_line"]
        self.assertTrue(any("clickbait contrast slogans" in e for e in check_hook_plan(bad_pct, POLICY)))

    def test_format_shell_requires_known_id_shell_and_unpredictable_variable(self):
        opening = good_opening()
        opening["hook"]["format"] = {"id": "", "familiar_shell": "", "unpredictable_variable": ""}
        self.assertEqual(check_hook_plan(opening, POLICY), [], "unfilled template format stays optional")
        opening["hook"]["format"] = {"id": "controlled_ab_test", "familiar_shell": "两杯水并排放，只改一个变量",
                                     "unpredictable_variable": "冰块是浮起还是沉底"}
        self.assertEqual(check_hook_plan(opening, POLICY), [])
        opening["hook"]["format"] = {"id": "random_new_format", "familiar_shell": "x", "unpredictable_variable": ""}
        errors = check_hook_plan(opening, POLICY)
        self.assertTrue(any("hook.format.id" in e for e in errors), errors)
        self.assertTrue(any("unpredictable_variable" in e for e in errors), errors)
        opening["hook"]["format"] = "prediction_duel"
        self.assertTrue(any("must be an object" in e for e in check_hook_plan(opening, POLICY)))

    def test_fabricated_authority_is_rejected_in_first_line_and_trust_cue(self):
        opening = good_opening()
        opening["hook"]["trust_cue"] = "真实冷饮店操作台，温度计读数清晰可见"
        self.assertEqual(check_hook_plan(opening, POLICY), [])
        opening["hook"]["trust_cue"] = "哈佛教授亲自示范"
        self.assertTrue(any("hook.trust_cue" in e for e in check_hook_plan(opening, POLICY)))
        bad = good_opening()
        bad["hook"]["first_line"] = "工程师告诉你，冰是固体却浮在水上。"
        bad["hook"]["payload_clause"] = "冰是固体却浮在水上"
        bad["voiceover"] = bad["hook"]["first_line"]
        self.assertTrue(any("fabricated or unverifiable authority" in e for e in check_hook_plan(bad, POLICY)))
        honest = good_opening()
        honest["hook"]["first_line"] = "修车师傅手里这根扭力扳手，咔哒一声就停了。"
        honest["hook"]["payload_clause"] = "咔哒一声就停了"
        honest["voiceover"] = honest["hook"]["first_line"]
        self.assertFalse(any("authority" in e for e in check_hook_plan(honest, POLICY)))


class FakeChecks:
    def __init__(self, root, qa):
        self.root = Path(root).resolve()
        self.qa = qa
        self.errors = []

    def need(self, ok, message):
        if not ok:
            self.errors.append(message)
        return bool(ok)

    def evidence(self, ref, label):
        ref = ref if isinstance(ref, dict) else {}
        name = ref.get("file")
        if not self.need(isinstance(name, str) and name, label + " evidence file required"):
            return None
        path = (self.root / name).resolve()
        if not self.need(path.is_file(), label + " missing"):
            return None
        self.need(ref.get("sha256") == sha256_file(path), label + " evidence hash stale")
        return path


class HookEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "exports").mkdir()
        self.video = self.root / "exports" / "final.mp4"
        self.video.write_bytes(b"synthetic-final-video")
        self.cold = {"status": "pass", "reviewer": "fresh-reviewer-task-17", "review_task_id": "task-17",
                     "context": "cold_view", "method": "normal_speed_continuous_av",
                     "actually_watched": True, "actually_heard": True,
                     "muted_at_1s": "冰块正在落入水杯", "muted_at_2s": "冰块浮在水面，字幕读到却浮在水上",
                     "sound_at_2s": "入水声后旁白说冰是固体却浮在水上", "object_named": "冰块和一杯水",
                     "tension_or_question": "固体为什么会浮起", "would_stop": True, "swipe_reason_if_any": ""}

    def tearDown(self):
        self.tmp.cleanup()

    def write_report(self, name="hook-final-001.json", **changes):
        report = {"schema_version": 1, "video": {"file": "final.mp4", "sha256": sha256_file(self.video)},
                  "window_s": [0, round(POLICY["payload_deadline_s"] + 0.05, 2)], "flags": [], "exceptions": {}, "cold_test": copy.deepcopy(self.cold)}
        report.update(changes)
        path = self.root / "exports" / name
        path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        return {"file": "exports/" + name, "sha256": sha256_file(path)}

    def qa(self, evidence, **record):
        base = {"status": "pass", "final": {"status": "pass", "evidence": evidence}}
        base.update(record)
        return {"opening_hook": base, "reviewed_sha256": {"video": sha256_file(self.video)}}

    def run_validate(self, qa, stage="G5"):
        checks = FakeChecks(self.root, qa)
        validate_opening_hook(checks, FULL_POLICY, stage)
        return checks.errors

    def test_bound_cold_tested_report_passes(self):
        self.assertEqual(self.run_validate(self.qa(self.write_report())), [])

    @patch("opening_hook._probe", return_value=(5, {}, {"index": 1}, 5))
    def test_current_reports_require_observation_and_plan_binding(self, probe):
        data = current_episode()
        def errors(qa, stage):
            checks = FakeChecks(self.root, qa)
            checks.data = data
            checks.duration = lambda *a, **kw: 5.0  # Only a declaration test.
            validate_opening_hook(checks, FULL_POLICY, stage)
            return checks.errors
        for stage in ("G3", "G5"):
            self.assertTrue(any("qa.opening_hook required" in e for e in errors({}, stage)))
            excuse = {"status": "not_applicable", "commission_reference": "draft", "not_applicable_reason": "classroom"}
            self.assertTrue(any("cannot waive" in e for e in errors({"opening_hook": excuse}, stage)))
        cold = dict(self.cold, matches_selected_visual=True)
        def evidence():
            return self.write_report(cold_test=cold, opening_plan_sha256=hook_plan_sha256(data))
        qa = self.qa(evidence())
        qa["opening_hook"]["sample"] = qa["opening_hook"]["final"]
        self.assertTrue(any("candidate boards" in e for e in errors(qa, "G3")))
        self.assertEqual(errors(qa, "G5"), [])
        cold.update(distinct_candidate_events=True, candidate_comparison="单杯中回浮、双物反向、水管开裂")
        qa = self.qa(evidence())
        qa["opening_hook"]["sample"] = qa["opening_hook"]["final"]
        for stage in ("G3", "G5"):
            self.assertEqual(errors(qa, stage), [])
        data["shots"][0]["shotbook"]["subject"] = "replacement"
        for stage in ("G3", "G5"):
            self.assertTrue(any("stale opening plan" in e for e in errors(qa, stage)))
        cold["matches_selected_visual"] = False
        self.assertTrue(any("selected shot" in e for e in errors(self.qa(evidence()), "G5")))

    @patch("opening_hook._probe", return_value=(5, {}, {"index": 1}, 5))
    def test_paraphrase_is_not_an_independent_board_review(self, probe):
        data = current_episode()
        rows = data["topic_alignment"]["opening"]["hook"]["candidates"]
        rows[1]["visual_event"] = "同一块冰掉进杯里浮起"
        rows[2]["visual_event"] = "杯中冰块落水后上浮"
        cold = dict(self.cold, matches_selected_visual=True, candidate_comparison="三者都是同一块冰落水上浮",
                    distinct_candidate_events=False)
        for change, message in (({}, "candidate boards"), ({"review_task_id": ""}, "review_task_id")):
            evidence = self.write_report(cold_test=dict(cold, **change), opening_plan_sha256=hook_plan_sha256(data))
            checks = FakeChecks(self.root, {"opening_hook": {"sample": {"status": "pass", "evidence": evidence}}})
            checks.data = data
            checks.duration = lambda *a, **kw: 5.0
            validate_opening_hook(checks, FULL_POLICY, "G3")
            self.assertTrue(any(message in e for e in checks.errors), checks.errors)

    @patch("opening_hook._probe", return_value=(5, {}, {"index": 1}, 5))
    def test_hook_binds_opening_sources_and_layers_not_tail_only_assets(self, probe):
        data = current_episode()
        data["shots"][0]["asset_ids"] = ["model", "plate"]
        data["shots"].extend([
            dict(id="SH2", shotbook=dict(start=4, end=5), asset_ids=["cut"]),
            dict(id="SH3", shotbook=dict(start=5, end=8), asset_ids=["tail"])])
        data["assets"] = [dict(id=i, file=i + ".blend", sha256="a"*64)
                          for i in ("model", "plate", "cut", "tail", "texture")]
        model, plate, cut, tail, texture = data["assets"]
        model["origin"] = dict(inputs=[dict(asset_id="texture")])
        layers = dict(SH1=dict(mode="flat", model_objects=["ice"], plate_layers=["plate"],
                                asset_bindings=dict(ice=dict(asset_id="model", path="/Glass/Ice"))),
                      SH3=dict(mode="native", model_objects=["tail"], plate_layers=[]))
        data["design"] = dict(cinematic_2d_background=dict(use=True, composite_shots=layers))
        cold = dict(self.cold, matches_selected_visual=True, distinct_candidate_events=True,
                    candidate_comparison="Synthetic three-board comparison only")
        evidence = self.write_report(cold_test=cold, opening_plan_sha256=hook_plan_sha256(data))
        qa = self.qa(evidence)
        qa["opening_hook"]["sample"] = qa["opening_hook"]["final"]

        def errors(stage):
            checks = FakeChecks(self.root, qa)
            checks.data, checks.duration = data, lambda *args, **kw: 5.0
            validate_opening_hook(checks, FULL_POLICY, stage)
            return checks.errors

        data["assets"].reverse()
        data["shots"][0]["asset_ids"].reverse()
        tail["sha256"] = "b"*64
        layers["SH3"]["model_objects"] = ["new tail"]
        for stage in ("G3", "G5"):
            self.assertEqual(errors(stage), [])
            for obj, key, changed in ((model, "sha256", "c"*64), (plate, "file", "new.png"),
                                      (cut, "sha256", "d"*64), (texture, "sha256", "e"*64),
                                      (layers["SH1"]["asset_bindings"]["ice"], "path", "/Glass/Water")):
                previous, obj[key] = obj[key], changed
                self.assertIn("stale opening plan", str(errors(stage)), (stage, key))
                obj[key] = previous

    @patch("subprocess.run")
    def test_stream_fixture_selects_only_an_advertised_sync_option(self, run):
        for options, expected in ((b"-fps_mode[:<stream_spec>] mode", "-fps_mode"),
                                  (b"-vsync sync\n-fps_mode mode", "-fps_mode"),
                                  (b"-vsync <> sync", "-vsync")):
            with self.subTest(options=options):
                run.return_value.stdout = options
                run.return_value.stderr = b""
                self.make_streams(5, 5)
                args = run.call_args.args[0]
                self.assertEqual(args[args.index("passthrough") - 1], expected)
        run.return_value.stdout = b""
        with self.assertRaisesRegex(RuntimeError, "passthrough"):
            self.make_streams(5, 5)

    def make_streams(self, video_s, audio_s, video_offset=0, audio_offset=0):
        help_run = subprocess.run(["ffmpeg", "-hide_banner", "-h", "full"], check=True,
                                  capture_output=True, timeout=30)
        flags = re.findall(rb"(?m)^\s*(-fps_mode|-vsync)(?=[\s\[:]|$)", help_run.stdout + b"\n" + help_run.stderr)
        sync = next((flag for flag in ("-fps_mode", "-vsync") if flag.encode() in flags), None)
        if not sync:
            raise RuntimeError("FFmpeg does not advertise a passthrough sync option")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-itsoffset", str(video_offset),
                        "-i", f"testsrc2=size=1920x1080:rate=30:duration={video_s}",
                        "-f", "lavfi", "-itsoffset", str(audio_offset), "-i", f"sine=frequency=400:duration={audio_s}",
                        sync, "passthrough", "-c:v", "libx264", "-threads", "2", "-preset", "ultrafast",
                        "-crf", "35", "-c:a", "pcm_s16le" if self.video.suffix == ".mkv" else "aac",
                        str(self.video)], check=True, capture_output=True, timeout=120)

    def measure_cli(self, data, report):
        episode = self.root / "episode.json"
        episode.write_text(json.dumps(data), encoding="utf-8")
        return subprocess.run([sys.executable, "-X", "utf8", str(Path(__file__).resolve().parents[1] / "opening_hook.py"),
                               "measure", str(self.video), "--episode", str(episode), "--report", str(report)],
                              capture_output=True, encoding="utf-8", timeout=120)

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg/ffprobe unavailable")
    def test_opening_binds_decoded_voice_and_timed_words_not_the_tail(self):
        from stage_checks import Checks
        data = current_episode()
        self.make_streams(5, 5)
        book = data["shots"][0]["shotbook"]
        book.update(start=0, end=4, narration_exact_text="冰是固体，却浮在水上。", beats=[dict(at=1.5)])
        second = dict(start=4, end=5, narration_exact_text="同样多的水，")
        tail = dict(start=5, end=7, narration_exact_text="结冰后体积变大了。")
        data["shots"].extend([dict(id="SH2", shotbook=second), dict(id="SH3", shotbook=tail)])
        audio = self.root / "voice.wav"
        asset = dict(id="voice", file=audio.name, kind="audio")
        data["assets"] = [asset]
        narration = data["narration"] = dict(asset_id="voice", script_file="master.txt")

        def set_voice(first, last):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
                            "-i", f"sine=frequency={first}:duration=5", "-f", "lavfi",
                            "-i", f"sine=frequency={last}:duration=2",
                            "-filter_complex", "[0:a][1:a]concat=n=2:v=0:a=1", str(audio)],
                           check=True, capture_output=True, timeout=30)
            narration["audio_sha256"] = asset["sha256"] = sha256_file(audio)

        def set_script():
            script = self.root / narration["script_file"]
            script.write_text("".join(s["shotbook"]["narration_exact_text"] for s in data["shots"]),
                              encoding="utf-8")
            narration["script_sha256"] = sha256_file(script)

        def errors(stage="G3"):
            checks = Checks(data, self.root)
            validate_opening_hook(checks, FULL_POLICY, stage)
            return checks.errors

        for direct in (False, True):
            with self.subTest(direct_shot_reference=direct):
                data["shots"][0]["asset_ids"] = ["voice"] if direct else []
                set_voice(400, 400)
                set_script()
                path = self.root / "exports" / f"measured-{direct}.json"
                result = self.measure_cli(data, path)
                self.assertEqual(result.returncode, 0, result.stderr)
                report = json.loads(path.read_text(encoding="utf-8"))
                report["cold_test"].update(self.cold, matches_selected_visual=True,
                                           distinct_candidate_events=True, candidate_comparison="Synthetic only")
                evidence = self.write_report(**report)
                data["qa"] = self.qa(evidence)
                data["qa"]["opening_hook"]["sample"] = data["qa"]["opening_hook"]["final"]
                self.assertEqual(errors(), [])
                set_voice(400, 800)
                tail["narration_exact_text"] += "看。"
                set_script()
                self.assertEqual(errors(), [])
                # Only the source stem changes. Existing sample and report bytes stay untouched.
                set_voice(800, 800)
                for stage in ("G3", "G5"):
                    self.assertIn("stale opening plan", str(errors(stage)))
                set_voice(400, 400)
                for row, key, changed in ((book, "narration_exact_text", "首句已改。"),
                                          (second, "narration_exact_text", "下一句也改了。"),
                                          (book["beats"][0], "at", 1.8), (second, "start", 4.1)):
                    previous, row[key] = row[key], changed
                    set_script()
                    self.assertIn("stale opening plan", str(errors()), key)
                    row[key] = previous
                set_script()
                self.assertEqual(errors(), [])
                for row, key in ((narration, "audio_sha256"), (asset, "sha256")):
                    previous, row[key] = row[key], "0" * 64
                    self.assertIn("narration", str(errors()))
                    row[key] = previous
                audio.write_bytes(b"not decodable audio")
                narration["audio_sha256"] = asset["sha256"] = sha256_file(audio)
                self.assertIn("narration", str(errors()))

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg/ffprobe unavailable")
    def test_measure_and_g3_reject_short_or_delayed_tracks_even_with_five_second_container(self):
        from stage_checks import check_stage
        data = current_episode()
        cold = dict(self.cold, matches_selected_visual=True, distinct_candidate_events=True,
                    candidate_comparison="Synthetic comparison; no human review")
        for streams in ((1, 5), (5, 1), (5, 5, 1, 0), (5, 5, 0, 1)):
            with self.subTest(streams=streams):
                self.make_streams(*streams)
                report = self.root / "measurement.json"
                cli = self.measure_cli(data, report)
                self.assertEqual(cli.returncode, 2, cli.stderr)
                self.assertIn("both cover", cli.stderr)
                self.assertFalse(report.exists())
                if min(streams[:2]) == 1:
                    diagnostic = measure(self.video, POLICY)
                    self.assertLessEqual(diagnostic["window_s"][1], 1.001)
                    self.assertIn("incomplete_opening_av", diagnostic["flags"])
                # Even a re-hashed report claiming a longer window cannot pass G3.
                evidence = self.write_report(cold_test=cold, opening_plan_sha256=hook_plan_sha256(data))
                data["qa"] = dict(opening_hook=dict(sample=dict(evidence=evidence, status="pass")),
                                  visual_frames=dict(animation=dict(next_action="expand")))
                errors = check_stage(data, self.root, "G3")
                self.assertIn("both cover", str(errors))
                self.assertIn("window exceeds decoded", str(errors))

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg/ffprobe unavailable")
    def test_g5_follows_only_verified_master_not_sample_alias_or_outside_path(self):
        from stage_checks import Checks
        from video_storage import bind_stored_video
        # Matroska often omits per-track duration; use actual decoded timestamps.
        self.video = self.video.with_suffix(".mkv")
        self.make_streams(5, 5)
        data = current_episode()
        data["deliverables"] = dict(video="exports/final.mkv")
        path = self.root / "reports" / "hook.json"
        path.parent.mkdir()
        result = self.measure_cli(data, path)
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        report = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(report["video"]["file"], "../exports/final.mkv")
        report["cold_test"].update(self.cold, matches_selected_visual=True,
                                   distinct_candidate_events=True, candidate_comparison="Synthetic only")
        evidence = dict(file="reports/hook.json")
        data["qa"] = self.qa(evidence)
        data["qa"]["opening_hook"]["sample"] = data["qa"]["opening_hook"]["final"]

        def errors(stored=None, stage="G5", name="../exports/final.mkv"):
            report["video"]["file"] = name
            path.write_text(json.dumps(report), encoding="utf-8")
            evidence["sha256"] = sha256_file(path)
            checks = Checks(data, self.root, stored_video=stored)
            validate_opening_hook(checks, FULL_POLICY, stage)
            return checks.errors

        self.assertEqual(errors(), [])
        with tempfile.TemporaryDirectory() as directory:
            storage = Path(directory).resolve()
            config = storage / "storage.json"
            config.write_text(json.dumps(dict(archive_root=str(storage))), encoding="utf-8")
            destination = storage / "release-candidate" / "synthetic" / "master.mkv"
            destination.parent.mkdir(parents=True)
            self.video.rename(destination)
            stored = bind_stored_video(data, self.root, destination, config=config)
            self.assertTrue(errors())
            self.assertEqual(errors(stored), [])
            self.assertTrue(errors(stored, "G3"))
            for name in ("../missing/final.mkv", "../alias/../exports/final.mkv", str(self.video), str(destination),
                         f"../../{storage.name}/release-candidate/synthetic/master.mkv"):
                self.assertTrue(errors(stored, name=name), name)
            destination.write_bytes(b"changed after binding")
            self.assertIn("hash stale", str(errors(stored)))

    def test_two_second_observation_does_not_require_finished_sentence(self):
        # Observation evidence and measurement coverage have different jobs.
        # This checks report semantics, not the perception of synthetic bytes.
        cold = dict(self.cold, sound_at_2s="冰块已辨认；旁白自然首句尚未说完，继续听至3.5秒")
        self.assertEqual(self.run_validate(self.qa(self.write_report(cold_test=cold))), [])
        short = self.write_report(name="short-window.json", cold_test=cold, window_s=[0, 2.0])
        self.assertTrue(any("payload deadline" in e for e in self.run_validate(self.qa(short))))

    def test_unidentified_detail_cannot_pass_by_technical_measurement(self):
        cold = dict(self.cold, status="fail", object_named="无法辨认显微纹理的对象", would_stop=False)
        errors = self.run_validate(self.qa(self.write_report(cold_test=cold)))
        self.assertTrue(any("failed/unreviewed" in e for e in errors), errors)
        self.assertTrue(any("would not stop" in e for e in errors), errors)

    def test_legacy_record_without_field_is_not_required(self):
        self.assertEqual(self.run_validate({"reviewed_sha256": {}}), [])

    def test_stale_video_and_unresolved_flag_fail(self):
        evidence = self.write_report(flags=["late_audio_onset"])
        qa = self.qa(evidence)
        qa["reviewed_sha256"]["video"] = "0" * 64
        errors = self.run_validate(qa)
        self.assertTrue(any("current reviewed final video" in e for e in errors))
        self.assertTrue(any("unresolved technical flag" in e for e in errors))

    def test_flag_with_concrete_exception_passes(self):
        evidence = self.write_report(flags=["low_contrast_first_frame"],
                                     exceptions={"low_contrast_first_frame": "真实雾中观测条件，主体由运动和声音识别"})
        self.assertEqual(self.run_validate(self.qa(evidence)), [])

    def test_informed_or_unheard_or_non_stopping_cold_test_fails(self):
        for change in ({"context": "informed"}, {"actually_heard": False}, {"would_stop": False}, {"muted_at_2s": ""}):
            cold = dict(self.cold, **change)
            errors = self.run_validate(self.qa(self.write_report(name="r-%d.json" % len(change), cold_test=cold)))
            self.assertTrue(errors, change)

    def test_not_applicable_needs_commission_reason(self):
        self.assertTrue(self.run_validate({"opening_hook": {"status": "not_applicable"}}))
        ok = {"opening_hook": {"status": "not_applicable", "not_applicable_reason": "课堂内嵌讲解，不进入信息流",
                               "commission_reference": "user message 2026-11-11 21:00"}}
        self.assertEqual(self.run_validate(ok), [])

    def test_g3_sample_report_is_required(self):
        evidence = self.write_report(name="hook-sample-001.json")
        qa = {"opening_hook": {"status": "pending", "sample": {"status": "pass", "evidence": evidence}}}
        self.assertEqual(self.run_validate(qa, "G3"), [])
        qa["opening_hook"]["sample"]["status"] = "pending"
        self.assertTrue(self.run_validate(qa, "G3"))

    def test_local_sample_scope_does_not_need_a_feed_hook(self):
        checks = FakeChecks(self.root, {"opening_hook": {"status": "pending"}})
        checks.data = {"scope": {"kind": "local_sample"}}
        validate_opening_hook(checks, FULL_POLICY, "G3")
        self.assertEqual(checks.errors, [])

    def test_part_of_host_cold_test_requires_visual_host_and_part_in_whole_clarity(self):
        plan_data = {"scope": {"kind": "episode"},
                     "topic_alignment": {"opening": {"hook": {"host_relation": "part_of_host"}}}}
        missing_host = self.write_report(name="hook-part-missing.json")
        checks = FakeChecks(self.root, self.qa(missing_host))
        checks.data = plan_data
        validate_opening_hook(checks, FULL_POLICY, "G5")
        self.assertTrue(any("host_system_seen" in e for e in checks.errors), checks.errors)
        self.assertTrue(any("recognizable host or functional cabin/bay" in e for e in checks.errors), checks.errors)

        unclear_cold = dict(self.cold, host_system_seen="仅见孤立金属台架壳体，看不出所属设备或舱室", part_in_whole_clear=False)
        unclear_rep = self.write_report(name="hook-part-unclear.json", cold_test=unclear_cold)
        checks2 = FakeChecks(self.root, self.qa(unclear_rep))
        checks2.data = plan_data
        validate_opening_hook(checks2, FULL_POLICY, "G5")
        self.assertTrue(any("recognizable host or functional cabin/bay" in e for e in checks2.errors), checks2.errors)

        cabin_cold = dict(self.cold, host_system_seen="敞门汽车驾驶室（方向盘、座椅、三点式安全带与B柱安装位）", part_in_whole_clear=True)
        cabin_rep = self.write_report(name="hook-part-cabin-clear.json", cold_test=cabin_cold)
        checks_cabin = FakeChecks(self.root, self.qa(cabin_rep))
        checks_cabin.data = plan_data
        validate_opening_hook(checks_cabin, FULL_POLICY, "G5")
        self.assertEqual(checks_cabin.errors, [])

        clear_cold = dict(self.cold, host_system_seen="完整机翼与发动机短舱外轮廓", part_in_whole_clear=True)
        clear_rep = self.write_report(name="hook-part-clear.json", cold_test=clear_cold)
        checks3 = FakeChecks(self.root, self.qa(clear_rep))
        checks3.data = plan_data
        validate_opening_hook(checks3, FULL_POLICY, "G5")
        self.assertEqual(checks3.errors, [])


@unittest.skipUnless(HAS_FFMPEG, "ffmpeg/ffprobe unavailable")
class HookMeasurementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, name, video_filter, audio_filter):
        out = self.root / name
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", video_filter, "-f", "lavfi",
                        "-i", "sine=frequency=300:duration=3", "-filter_complex", audio_filter,
                        "-map", "0:v", "-map", "[a]", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", str(out)], check=True, capture_output=True, timeout=120)
        return out

    def test_moving_open_with_immediate_sound_has_no_flags(self):
        video = self.make("good.mp4", "testsrc2=size=640x360:rate=30:duration=3", "[1:a]anull[a]")
        report = measure(video, POLICY, preview_dir=self.root / "prev", report_path=self.root / "r.json")
        self.assertEqual(report["flags"], [])
        self.assertEqual(report["video"]["file"], "good.mp4")
        self.assertTrue((self.root / "prev" / "good-hook-strip.png").is_file())

    def test_black_static_late_sound_and_caption_are_flagged(self):
        video = self.make("bad.mp4", "color=c=black:size=640x360:rate=30:duration=3",
                          "[1:a]adelay=1000|1000[a]")
        captions = self.root / "bad.srt"
        captions.write_text("1\n00:00:00,900 --> 00:00:02,000\n测试\n", encoding="utf-8")
        flags = set(measure(video, POLICY, captions=captions)["flags"])
        self.assertTrue({"black_first_frame", "low_motion_first_half_second", "late_audio_onset",
                         "late_first_caption", "low_contrast_first_frame"} <= flags, flags)


if __name__ == "__main__":
    unittest.main()
