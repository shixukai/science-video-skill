"""Core opening-hook plan, cold-test and 0-2s measurement smoke tests."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from opening_hook import check_hook_plan, load_policy, measure, sha256_file, validate_opening_hook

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


class OpeningHookCoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_front_loaded_plan_passes_and_context_first_line_fails(self):
        self.assertEqual(check_hook_plan(good_opening(), POLICY), [])
        opening = good_opening()
        opening["hook"]["first_line"] = "杯子里放着一块普通的冰，同样是水，结冰后为什么会浮在水上？"
        opening["hook"]["payload_clause"] = "为什么会浮在水上"
        opening["voiceover"] = opening["hook"]["first_line"]
        self.assertTrue(any("front-load" in e for e in check_hook_plan(opening, POLICY)))

    def test_clickbait_filler_and_premature_spoiler_rejected(self):
        bad = good_opening()
        bad["hook"]["first_line"] = "圆出口竟能拉出方便便，袋熊是怎么做到的？"
        bad["hook"]["payload_clause"] = "圆出口竟能拉出方便便"
        bad["voiceover"] = bad["hook"]["first_line"]
        self.assertTrue(any("clickbait" in e for e in check_hook_plan(bad, POLICY)))

        spoiler = good_opening()
        spoiler["hook"]["first_line"] = "你知道吗，冰其实原理很简单。"
        spoiler["hook"]["payload_clause"] = "冰其实原理很简单"
        spoiler["voiceover"] = spoiler["hook"]["first_line"]
        self.assertTrue(any("premature answer spoilers" in e for e in check_hook_plan(spoiler, POLICY)))

    def test_part_of_host_hook_requires_macro_host_and_bridge(self):
        opening = good_opening()
        opening["hook"]["host_relation"] = "part_of_host"
        errs = check_hook_plan(opening, POLICY)
        self.assertTrue(any("host_system" in e for e in errs))
        self.assertTrue(any("whole_to_part_bridge" in e for e in errs))
        opening["hook"]["host_system"] = "一整台客机发动机短舱"
        opening["hook"]["whole_to_part_bridge"] = "0-1.5s 看完整短舱进气，1.5-5.0s 剖开外壳推入压气机级间"
        self.assertEqual(check_hook_plan(opening, POLICY), [])

    def test_bound_cold_tested_report_passes_and_stale_or_unheard_fails(self):
        (self.root / "exports").mkdir()
        video = self.root / "exports" / "final.mp4"
        video.write_bytes(b"synthetic-final-video")
        cold = {"status": "pass", "reviewer": "fresh-reviewer-17", "review_task_id": "task-17",
                "context": "cold_view", "method": "normal_speed_continuous_av",
                "actually_watched": True, "actually_heard": True,
                "muted_at_1s": "冰块落水", "muted_at_2s": "冰块浮起",
                "sound_at_2s": "入水声与旁白", "object_named": "冰块和水杯",
                "tension_or_question": "固体为何浮起", "would_stop": True, "swipe_reason_if_any": ""}

        def check_report(**changes):
            rep = {"schema_version": 1, "video": {"file": "final.mp4", "sha256": sha256_file(video)},
                   "window_s": [0, round(POLICY["payload_deadline_s"] + 0.05, 2)],
                   "flags": [], "exceptions": {}, "cold_test": copy.deepcopy(cold)}
            rep.update(changes)
            p = self.root / "exports" / "hook.json"
            p.write_text(json.dumps(rep, ensure_ascii=False), encoding="utf-8")
            ev = {"file": "exports/hook.json", "sha256": sha256_file(p)}
            qa = {"opening_hook": {"status": "pass", "final": {"status": "pass", "evidence": ev}},
                  "reviewed_sha256": {"video": sha256_file(video)}}
            checks = FakeChecks(self.root, qa)
            validate_opening_hook(checks, FULL_POLICY, "G5")
            return checks.errors

        self.assertEqual(check_report(), [])
        self.assertTrue(check_report(flags=["black_first_frame"]))
        unheard = copy.deepcopy(cold); unheard["actually_heard"] = False
        self.assertTrue(check_report(cold_test=unheard))

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg/ffprobe unavailable")
    def test_moving_open_with_immediate_sound_has_no_flags(self):
        out = self.root / "good.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=3",
                        "-f", "lavfi", "-i", "sine=frequency=300:duration=3", "-shortest",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(out)], check=True, capture_output=True)
        report = measure(out, POLICY, preview_dir=self.root / "prev", report_path=self.root / "r.json")
        self.assertEqual(report["flags"], [])
        self.assertTrue((self.root / "prev" / "good-hook-strip.png").is_file())

    @unittest.skipUnless(HAS_FFMPEG, "ffmpeg/ffprobe unavailable")
    def test_black_static_late_sound_and_caption_are_flagged(self):
        out = self.root / "bad.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:size=640x360:rate=30:duration=3",
                        "-f", "lavfi", "-i", "sine=frequency=300:duration=3", "-filter_complex", "[1:a]adelay=1000|1000[a]",
                        "-map", "0:v", "-map", "[a]", "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", str(out)], check=True, capture_output=True)
        captions = self.root / "bad.srt"
        captions.write_text("1\n00:00:00,900 --> 00:00:02,000\n测试\n", encoding="utf-8")
        flags = set(measure(out, POLICY, captions=captions)["flags"])
        self.assertTrue({"black_first_frame", "low_motion_first_half_second", "late_audio_onset", "late_first_caption"} <= flags, flags)


if __name__ == "__main__":
    unittest.main()
