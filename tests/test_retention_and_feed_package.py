"""Core 9:16 vertical feed packaging and AV decode smoke tests."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import feed_package  # noqa: E402

POLICY = json.loads((ROOT / "config/production-policy.json").read_text(encoding="utf-8"))
FEED = POLICY["feed_package"]
HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


class FeedPackageCoreTests(unittest.TestCase):
    def test_default_and_native_feed_layouts_and_zoom_limits(self):
        geo = feed_package.layout(FEED, 1920, 1080, 1.0, caption_band=True)
        self.assertEqual(geo["scaled_w"], 1080)
        self.assertEqual(geo["crop_fraction_each_side"], 0)
        self.assertGreater(geo["caption_top"], geo["picture_bottom"])
        with self.assertRaises(ValueError):
            feed_package.layout(FEED, 1920, 1080, FEED["max_zoom"] + 0.1)
        native = feed_package.layout_native(FEED, caption_band=True)
        self.assertEqual(native["picture_screen_ratio"], 1.0)

    def test_palette_night_contrast_and_glare_rejection(self):
        self.assertNotIn(FEED["default_palette"], FEED["contrast"]["exempt_palettes"])
        policy = copy.deepcopy(FEED)
        policy["palettes"]["bright"] = {"band": "#FFFBF1", "topic": "#994B37", "question": "#193E4B", "caption": "#243840"}
        with self.assertRaises(ValueError):
            feed_package.check_palette(policy, "bright")

    def test_caption_wrap_and_parse_srt_ass_rejects_overlap(self):
        measure = lambda text: 54 * len(text)
        lines = feed_package.wrap("同样是水分子，结冰后却排成了带空隙的六边形。", measure, 828, 2)
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(line[0] not in feed_package.CLOSING for line in lines))
        with tempfile.TemporaryDirectory() as tmp:
            srt = Path(tmp) / "c.srt"
            srt.write_text("1\n00:00:00,000 --> 00:00:01,500\n冰是固体，\n却浮在水上。\n", encoding="utf-8")
            self.assertEqual(feed_package.parse_captions(srt)[0], (0.0, 1.5, "冰是固体，却浮在水上。"))
            bad = Path(tmp) / "bad.srt"
            bad.write_text("1\n00:00:00,000 --> 00:00:02,000\n甲\n\n2\n00:00:01,000 --> 00:00:03,000\n乙\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                feed_package.parse_captions(bad)

    def test_font_candidates_non_proprietary_and_resolved_bold(self):
        proprietary = ("msyh", "microsoft yahei", "pingfang", "segoe", "arial", "simhei", "simsun")
        for cand in FEED["font_candidates"]:
            self.assertFalse(any(p in cand.lower() for p in proprietary), cand)
        try:
            font_path = feed_package.find_font(FEED)
        except ValueError:
            self.skipTest("no CJK bold font installed on this host")
        pal, _ = feed_package.check_palette(FEED, FEED["default_palette"])
        renderer = feed_package.Renderer(FEED, font_path, pal)
        self.assertIn(renderer.font_family, {"Noto Sans SC", "Noto Sans CJK SC"})

    @unittest.skipUnless(HAVE_FFMPEG, "ffmpeg/ffprobe required")
    def test_feed_package_composes_landscape_to_vertical_canvas(self):
        try:
            font = feed_package.find_font(FEED)
        except ValueError:
            self.skipTest("no CJK bold font on this machine")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            master = root / "master169.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=24",
                            "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000", "-t", "2",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(master)], check=True)
            out = root / "feed.mp4"
            report = feed_package.compose(master, "浮冰", "冰是固体，\n为什么会浮在水上？", out, FEED, font=str(font),
                                          report_path=root / "feed.json")
            self.assertEqual([report["output"]["width"], report["output"]["height"]], FEED["canvas"])
            self.assertTrue(report["output"]["audio_stream"])
            self.assertEqual(report["phone_view"]["status"], "pending")

    @unittest.skipUnless(HAVE_FFMPEG, "ffmpeg/ffprobe required")
    def test_native_vertical_master_composes_full_bleed_and_rejects_bright_zone(self):
        try:
            font = feed_package.find_font(FEED)
        except ValueError:
            self.skipTest("no CJK bold font on this machine")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dark = root / "native_dark.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0x101418:s=1080x1920:r=24",
                            "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000", "-t", "2",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(dark)], check=True)
            srt = root / "native.srt"
            srt.write_text("1\n00:00:00,200 --> 00:00:01,600\n锁芯顺滑转开。\n", encoding="utf-8")
            out = root / "native_feed.mp4"
            report = feed_package.compose(dark, "弹子门锁", "钥匙齿只差半毫米\n怎么就拧不动？", out, FEED, font=str(font), captions=srt)
            self.assertEqual(report["geometry"]["mode"], "native_vertical_caption_overlay")
            self.assertEqual([report["output"]["width"], report["output"]["height"]], FEED["canvas"])
            bright = root / "native_bright.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=0xE0E0E0:s=1080x1920:r=24",
                            "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(bright)], check=True)
            with self.assertRaises(ValueError):
                feed_package.compose(bright, "弹子门锁", "钥匙齿只差半毫米\n怎么就拧不动？", root / "bad.mp4", FEED, font=str(font))


if __name__ == "__main__":
    unittest.main()
