"""Regression tests for deterministic locked cover typography (scripts/compose_cover.py)."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from PIL import Image, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import compose_cover  # noqa: E402


class ComposeCoverTests(unittest.TestCase):
    def test_title_wording_across_cover_lines_keeps_label_separate(self):
        with self.assertRaisesRegex(ValueError, "title wording"):
            compose_cover.parse_lines("链条", "自行车换\n大盘时会怎样？")
        self.assertEqual(compose_cover.parse_lines("自行车", "换挡时链条\n怎么没跟上？"),
                         ("自行车", ["换挡时链条", "怎么没跟上？"]))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.spec = compose_cover.load_spec()

    def tearDown(self):
        self.tmp.cleanup()

    def _make_bg(self, name: str, size: tuple[int, int], rgb: tuple[int, int, int]) -> Path:
        p = self.dir / name
        Image.new("RGB", size, rgb).save(p, "PNG")
        return p

    def test_only_real_locked_faces_can_be_selected(self):
        disguised = self.dir / "NotoSans-Bold.ttf"
        collection = self.dir / "NotoSansCJK-Bold.ttc"
        regular = self.dir / "NotoSansCJK-Regular.ttc"
        latin = self.dir / "NotoSans.ttf"
        faces = {
            disguised: [("DejaVu Sans", "Bold")],
            collection: [("Noto Sans CJK JP", "Bold"), ("Noto Sans CJK SC", "Regular"),
                         ("Noto Sans CJK SC", "Bold")],
            regular: [("Noto Sans CJK SC", "Regular")],
            latin: [("Noto Sans", "Bold")],
        }
        for path in faces:
            path.touch()

        def probe(filename, size, index):
            available = faces[Path(filename)]
            if index >= len(available):
                raise OSError("no more faces")
            face = mock.Mock(getname=lambda: available[index])
            face.get_variation_axes.side_effect = OSError("static face")
            return face

        zh, en = (self.spec["fonts"][lang] for lang in ("zh", "en"))
        with mock.patch.object(ImageFont, "FreeTypeFont", side_effect=probe):
            for cfg in (zh, en):
                cfg["candidates"] = [str(disguised)]
                with self.assertRaisesRegex(FileNotFoundError, "Locked cover font"):
                    compose_cover.resolve_font_path(cfg)
                cfg["candidates"].append(str(collection))
                self.assertEqual(compose_cover.resolve_font_face(cfg), (collection, 2, "Noto Sans CJK SC"))
                with self.assertRaisesRegex(ValueError, "locked family"):
                    compose_cover.resolve_font_path(cfg, explicit_font=disguised)
                with self.assertRaisesRegex(ValueError, "locked family"):
                    compose_cover.resolve_font_path(cfg, explicit_font=regular)
            with self.assertRaisesRegex(ValueError, "locked family"):
                compose_cover.resolve_font_path(zh, explicit_font=latin)
            self.assertEqual(compose_cover.resolve_font_face(en, latin), (latin, 0, "Noto Sans"))

    def test_cover_font_must_support_both_locked_variable_weights(self):
        path = self.dir / "NotoSansSC-VF.ttf"
        path.touch()
        cfg = self.spec["fonts"]["zh"]
        face = mock.Mock(getname=lambda: ("Noto Sans SC", "Thin"))
        axis = {"name": b"Weight", "minimum": 100, "maximum": 900, "default": 100}
        face.get_variation_axes.return_value = [axis]
        with mock.patch.object(ImageFont, "FreeTypeFont", side_effect=[face]) as probe:
            self.assertEqual(compose_cover.resolve_font_face(cfg, path), (path, 0, "Noto Sans SC"))
            probe.assert_called_once_with(str(path), size=16, index=0)
            self.assertEqual(face.set_variation_by_axes.call_args_list, [mock.call([850]), mock.call([740])])
        axis["maximum"] = 800
        with mock.patch.object(ImageFont, "FreeTypeFont", side_effect=[face, OSError("no more faces")]):
            with self.assertRaisesRegex(ValueError, "locked family"):
                compose_cover.resolve_font_face(cfg, path)

    def test_bad_explicit_font_never_falls_back_to_installed_namesake(self):
        cfg = self.spec["fonts"]["zh"]
        broken = self.dir / compose_cover.resolve_font_path(cfg).name
        broken.write_bytes(b"not a font")
        with self.assertRaisesRegex(ValueError, "locked family"):
            compose_cover.resolve_font_face(cfg, explicit_font=broken)

    def test_compose_3_4_default_dark_terracotta_and_receipt_contract(self):
        raw = self._make_bg("raw_3_4_dark.png", (1080, 1440), (16, 20, 26))
        out = self.dir / "cover-3x4.png"
        rep = self.dir / "cover-3x4.json"
        receipt = compose_cover.compose_cover(
            raw, "cover_3_4", "加油枪", "油一满，没电线的枪嘴\n怎么知道该停？", out, rep,
            lang="zh",
        )
        self.assertTrue(out.is_file())
        self.assertTrue((self.dir / "cover-3x4-background.png").is_file())
        self.assertTrue((self.dir / "cover-3x4-text-layer.png").is_file())
        self.assertTrue((self.dir / "cover-3x4-preview-270w.png").is_file())
        with Image.open(out) as im:
            self.assertEqual(im.size, (1080, 1440))
        with Image.open(self.dir / "cover-3x4-preview-270w.png") as pv:
            self.assertEqual(pv.size, (270, 360))
        typo = receipt["typography"]
        self.assertEqual(typo["font_family"], "Noto Sans SC")
        self.assertIn(typo["font_face_family"], {"Noto Sans SC", "Noto Sans CJK SC"})
        self.assertEqual(ImageFont.FreeTypeFont(typo["font_file"], size=16, index=typo["font_face_index"]).getname()[0],
                         typo["font_face_family"])
        self.assertEqual(typo["main_weight"], 850)
        self.assertEqual(typo["subtitle_weight"], 740)
        self.assertEqual(typo["main_size_px"], 114)
        self.assertEqual(typo["subtitle_size_px"], 60)
        self.assertEqual(typo["palette"], "dark_terracotta")
        self.assertEqual(typo["main_color_hex"], "#E39B78")
        self.assertEqual(typo["subtitle_color_hex"], "#EAE4D8")
        self.assertFalse(typo["stroke_shadow_or_backing"])
        self.assertGreaterEqual(receipt["measurements"]["main_contrast_ratio"], 3.2)
        self.assertGreaterEqual(receipt["measurements"]["subtitle_contrast_ratio"], 4.5)
        # Reusing the same receipt path refuses overwrite
        with self.assertRaises(FileExistsError):
            compose_cover.compose_cover(
                raw, "cover_3_4", "加油枪", "油一满，没电线的枪嘴\n怎么知道该停？", out, rep,
                palette="dark_terracotta", lang="zh",
            )

    def test_compose_4_3_dark_presets_and_16_9_english_plus_explicit_light_override(self):
        raw_dark = self._make_bg("raw_4_3_dark.png", (1440, 1080), (14, 34, 48))
        out43 = self.dir / "cover-4x3.png"
        rep43 = self.dir / "cover-4x3.json"
        r43 = compose_cover.compose_cover(
            raw_dark, "cover_4_3", "深海无鱼区", "海沟深达一万一千米，\n为何鱼类止步八千四？", out43, rep43,
            palette="dark_ocean_gold", lang="zh",
        )
        self.assertEqual(r43["typography"]["main_size_px"], 110)
        self.assertEqual(r43["typography"]["subtitle_size_px"], 58)
        self.assertEqual(r43["typography"]["main_color_hex"], "#F2C14E")
        self.assertEqual(r43["typography"]["subtitle_color_hex"], "#E6F1F5")

        # Light presets are blocked by default unless allow_light_override=True is passed
        raw_169_light = self._make_bg("raw_16_9.png", (1920, 1080), (242, 238, 228))
        with self.assertRaisesRegex(ValueError, "unified dark series cover baseline"):
            compose_cover.compose_cover(
                raw_169_light, "cover_16_9", "Fuel Nozzles", "Zero Wires Inside:\nHow Does It Click Off?",
                self.dir / "blocked.png", self.dir / "blocked.json",
                palette="daylight_navy", lang="en",
            )

        out169 = self.dir / "cover-16x9-en.png"
        rep169 = self.dir / "cover-16x9-en.json"
        r169 = compose_cover.compose_cover(
            raw_169_light, "cover_16_9", "Fuel Nozzles", "Zero Wires Inside:\nHow Does It Click Off?", out169, rep169,
            palette="daylight_navy", lang="en", allow_light_override=True,
        )
        self.assertEqual(r169["typography"]["font_family"], "Noto Sans / Noto Sans SC")
        self.assertIn(r169["typography"]["font_face_family"], {"Noto Sans", "Noto Sans SC", "Noto Sans CJK SC"})
        self.assertEqual(r169["typography"]["main_size_px"], 108)
        self.assertEqual(r169["typography"]["subtitle_size_px"], 54)
        self.assertEqual(r169["typography"]["main_color_hex"], "#1E3246")
        self.assertEqual(r169["typography"]["subtitle_color_hex"], "#243F4D")

    def test_compose_1_1_collection_cover_and_preview_contract(self):
        raw_sq = self._make_bg("raw_1_1.png", (1080, 1080), (12, 16, 20))
        out11 = self.dir / "collection-1x1.png"
        rep11 = self.dir / "collection-1x1.json"
        r11 = compose_cover.compose_cover(
            raw_sq, "cover_1_1", "透视日常造物", "拆开身边器物\n看清精密机关", out11, rep11,
            palette="dark_terracotta", lang="zh",
        )
        self.assertTrue(out11.is_file())
        with Image.open(out11) as im:
            self.assertEqual(im.size, (1080, 1080))
        with Image.open(self.dir / "collection-1x1-preview-270w.png") as pv:
            self.assertEqual(pv.size, (270, 270))
        self.assertEqual(r11["typography"]["main_size_px"], 108)
        self.assertEqual(r11["typography"]["subtitle_size_px"], 56)
        self.assertEqual(r11["typography"]["main_color_hex"], "#E39B78")
        self.assertEqual(r11["typography"]["subtitle_color_hex"], "#EAE4D8")

    def test_rejects_unregistered_palette_wrong_background_tone_and_overflow(self):
        raw_light = self._make_bg("light.png", (1080, 1440), (245, 245, 245))
        raw_dark = self._make_bg("dark.png", (1080, 1440), (15, 22, 30))

        # Unregistered palette rejected
        with self.assertRaisesRegex(ValueError, "color_presets"):
            compose_cover.compose_cover(
                raw_light, "cover_3_4", "加油枪", "第一行\n第二行", self.dir / "a.png", self.dir / "a.json",
                palette="freestyle_neon",
            )
        # Light palette on dark background rejected (even when light override allowed)
        with self.assertRaisesRegex(ValueError, "dark upper-left"):
            compose_cover.compose_cover(
                raw_dark, "cover_3_4", "加油枪", "第一行\n第二行", self.dir / "b.png", self.dir / "b.json",
                palette="daylight_terracotta", allow_light_override=True,
            )
        # Dark palette on bright background rejected
        with self.assertRaisesRegex(ValueError, "bright upper-left"):
            compose_cover.compose_cover(
                raw_light, "cover_3_4", "加油枪", "第一行\n第二行", self.dir / "c.png", self.dir / "c.json",
                palette="dark_terracotta",
            )
        # Wrong line counts rejected
        with self.assertRaisesRegex(ValueError, "single non-empty line"):
            compose_cover.compose_cover(
                raw_dark, "cover_3_4", "第一行\n第二行", "问一\n问二", self.dir / "d.png", self.dir / "d.json",
            )
        with self.assertRaisesRegex(ValueError, "strictly 2"):
            compose_cover.compose_cover(
                raw_dark, "cover_3_4", "加油枪", "只有一行没有换行", self.dir / "e.png", self.dir / "e.json",
            )
        # Overlong text rejected rather than silently shrunk (no_auto_shrink=true)
        with self.assertRaisesRegex(ValueError, "no_auto_shrink"):
            compose_cover.compose_cover(
                raw_dark, "cover_3_4", "这是一段刻意超长用来触发宽度拦截的标题文字", "第一行\n第二行",
                self.dir / "f.png", self.dir / "f.json",
            )
        # Stretched mismatched aspect ratio rejected
        raw_wide = self._make_bg("wide.png", (1920, 1080), (15, 22, 30))
        with self.assertRaisesRegex(ValueError, "aspect ratio"):
            compose_cover.compose_cover(
                raw_wide, "cover_3_4", "加油枪", "第一行\n第二行", self.dir / "g.png", self.dir / "g.json",
            )

    def test_cli_list_palettes_works(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "compose_cover.py"), "list-palettes"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["default_palette"], "dark_terracotta")
        self.assertEqual(payload["series_baseline_tone"], "dark")
        self.assertEqual(payload["series_allowed_palettes"], ["dark_terracotta", "dark_ocean_gold"])
        self.assertTrue(payload["require_explicit_light_override"])
        self.assertEqual(payload["fonts"]["zh"]["family"], "Noto Sans SC")
        self.assertEqual(payload["fonts"]["en"]["family"], "Noto Sans / Noto Sans SC")
        self.assertEqual(set(payload["color_presets"]), {
            "daylight_terracotta", "daylight_navy", "dark_terracotta", "dark_ocean_gold"
        })


if __name__ == "__main__":
    unittest.main()
