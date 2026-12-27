"""Self-cleaning correspondence tests using generated pictures only."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import picture_compare as compare

try:
    from PIL import Image, ImageDraw, ImageFilter
except ImportError:
    Image = None


def subject(i):
    frame = Image.new("RGB", (320, 180), "#080c14")
    draw = ImageDraw.Draw(frame)
    x = 48 + 38 * i
    draw.ellipse((x, 38, x + 80, 118), fill="#508ad0", outline="#ddd", width=5)
    draw.rectangle((x + 20, 60, x + 40, 96), fill="#ee6227")
    return frame


def annotate(image, i):
    frame = image.point([round(16 + .86 * v) for v in range(256)] * 3)
    draw = ImageDraw.Draw(frame)
    draw.line((26, 45, 53, 60), fill="#ffdc33", width=3)
    draw.rectangle((64, 144, 256, 169), fill="black")
    draw.text((100, 148), f"SYNCHRONIZED {i}", fill="white")
    return frame


def layer(i, solid=False):
    frame = Image.new("RGBA", (320, 180), (255, 0, 255, 0))  # Hidden RGB is arbitrary.
    draw = ImageDraw.Draw(frame)
    x = 44 + 22 * i
    draw.ellipse((x, 32, x + 92, 124), fill="#508ad0", outline=None if solid else "#eee", width=5)
    if not solid:
        draw.rectangle((x + 22, 53, x + 52, 98), fill="#e54d21")
    return frame


def composite(image, i):
    background = Image.new("RGB", image.size, ("#191e1f", "#a3b399", "#412963", "#b9c055")[i])
    ImageDraw.Draw(background).line((10 + 20 * i, 0, 120 + 20 * i, 180), fill="#ea2616", width=16)
    background.paste(image, (0, 0), image)
    return background


@unittest.skipUnless(Image and shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "Picture tests require Pillow, ffmpeg and ffprobe")
class PictureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.native = [subject(i) for i in range(4)]
        self.frames = [["A", i] for i in range(150, 154)]

    def encode(self, frames, name="output.mp4", fps=10, options=()):
        path = self.root / name
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "rgb24",
                        "-s", "320x180", "-framerate", str(fps), "-i", "pipe:0",
                        "-c:v", "libx264", "-threads", "1", "-crf", "23", "-pix_fmt", "yuv420p",
                        *options, str(path)], input=b"".join(f.tobytes() for f in frames),
                       check=True, timeout=30)
        return path

    def source(self, pictures, video=False, first=150):
        source = {"first": first, "last": first + len(pictures) - 1, "fps": 5.0, "video": None,
                  "images": {}, "input_files": {}, "asset_id": "synthetic"}
        if video:
            source["video"] = self.encode(pictures, "source.mp4", 5)
        else:
            for i, frame in enumerate(pictures, first):
                path = self.root / f"image {i}.png"
                frame.save(path)
                source["images"][i] = path
        return source

    def test_retimed_video_and_images_with_levels_caption_label_and_exception(self):
        a, b, c, d = self.native
        sources = {"A": self.source(self.native, video=True), "B": self.source(self.native)}
        frames = [["A", 150], ["A", 150.25], ["A", 151], None,
                  ["B", 151.5], ["B", 152], ["A", 152.75], ["A", 153.0]]
        sequence = [a, Image.blend(a, b, .25), b, Image.new("RGB", a.size, "red"),
                    Image.blend(b, c, .5), c, Image.blend(c, d, .75), d]
        output = self.encode([annotate(frame, i) for i, frame in enumerate(sequence)])
        with mock.patch.object(compare, "_run", wraps=compare._run) as run:
            report = compare.verify_pictures(output, 10, frames, sources)
        self.assertEqual(run.call_count, 4)  # One probe and one decode for each video.
        self.assertEqual(report["output_frames"], 8)
        self.assertEqual(report["checked_frames"], 7)
        self.assertEqual(report["interpolated_frames"], 3)
        self.assertEqual(report["skipped_frames"], 1)
        self.assertGreater(report["motion_checks"], 0)
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)),
                         compare.verify_pictures(output, 10, frames, sources))

    def test_zero_based_images_and_offset_video_keep_their_own_clocks(self):
        images = self.source(self.native, first=0)
        clip = self.encode(self.native, "offset.mp4", 5, ("-output_ts_offset", "1.6"))
        video = dict(images, video=clip, images={})
        a, b, c, d = self.native
        output = self.encode([a, Image.blend(a, b, .5), b, a, c, d])
        frames = [["V", 0], ["V", .5], ["V", 1], ["I", 0], ["I", 2], ["I", 3]]
        result = compare.verify_pictures(output, 10, frames, {"V": video, "I": images})
        self.assertEqual(result["checked_frames"], 6)
        with self.assertRaisesRegex(ValueError, "timestamp at frame 0"):
            compare.verify_pictures(clip, 5, [None] * 4, {})
        with self.assertRaisesRegex(ValueError, "frame rate"):
            compare.verify_pictures(output, 10, frames, {"V": dict(video, fps=10), "I": images})

    def test_output_cannot_extend_past_video_with_audio_tail(self):
        clip = self.encode(self.native)
        output = self.root / "extended.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(clip), "-f", "lavfi",
                        "-i", "anullsrc=duration=0.9", "-c:v", "copy", "-c:a", "aac", str(output)],
                       check=True, timeout=30)
        with self.assertRaisesRegex(ValueError, "output duration"):
            compare.verify_pictures(output, 10, [None] * 4, {})

    def test_rgba_subject_over_different_backgrounds_and_retimed_edge(self):
        layers = [layer(i) for i in range(4)]
        sources = {"A": self.source(layers)}
        a, b, c, d = [composite(image, i) for i, image in enumerate(layers)]
        frames = [self.frames[0], ["A", 150.5], *self.frames[1:]]
        output = self.encode([a, Image.blend(a, b, .5), b, c, d])
        report = compare.verify_pictures(output, 10, frames, sources)
        self.assertEqual(report["masked_frames"], 5)
        for i, replacement in enumerate((composite(layers[0], 2), composite(layer(2, solid=True), 2))):
            wrong = self.encode([a, b, replacement, d], f"wrong-{i}.mp4")
            with self.subTest(i=i), self.assertRaisesRegex(ValueError, "Output frame 2.*picture mismatch"):
                compare.verify_pictures(wrong, 10, self.frames, sources)

    def test_matching_solid_fill_cannot_fake_a_moving_rgba_silhouette(self):
        layers = [layer(i, solid=True) for i in range(4)]
        sources = {"A": self.source(layers)}
        good = self.encode([composite(image, i) for i, image in enumerate(layers)])
        self.assertEqual(compare.verify_pictures(good, 10, self.frames, sources)["motion_checks"], 3)
        frozen = self.encode([Image.new("RGB", (320, 180), "#508ad0")] * 4, "no-motion.mp4")
        with self.assertRaisesRegex(ValueError, "motion mismatch"):
            compare.verify_pictures(frozen, 10, self.frames, sources)

    def test_hidden_rgb_without_enough_opaque_subject_is_inconclusive(self):
        output = self.encode([self.native[0]])
        for alpha in (0, 128, 254):
            image = self.native[0].convert("RGBA")
            image.putalpha(alpha)
            if alpha:
                ImageDraw.Draw(image).rectangle((30, 30, 33, 33), fill="white")
            with self.subTest(alpha=alpha), self.assertRaisesRegex(ValueError, "insufficient opaque"):
                compare.verify_pictures(output, 10, self.frames[:1], {"A": self.source([image])})

    def test_opaque_rgba_caption_band_is_not_a_blanket_exemption(self):
        image = self.native[0]
        sources = {"A": self.source([image.convert("RGBA")])}
        captioned, covered = image.copy(), image.copy()
        ImageDraw.Draw(captioned).rectangle((0, 148, 319, 165), fill="white")
        ImageDraw.Draw(captioned).text((104, 150), "SYNCHRONIZED", fill="black")
        ImageDraw.Draw(covered).rectangle((0, 135, 319, 179), fill="white")
        output = self.encode([captioned, covered])
        compare.verify_pictures(output, 10, [self.frames[0], None], sources)
        with self.assertRaisesRegex(ValueError, "picture mismatch"):
            compare.verify_pictures(output, 10, [None, self.frames[0]], sources)

    def test_wrong_picture_in_one_interior_frame(self):
        sources = {"A": self.source(self.native, video=True)}
        for name, wrong in (("different", subject(4)), ("black", Image.new("RGB", (320, 180))),
                            ("flat", Image.new("RGB", (320, 180), "orange"))):
            with self.subTest(name=name):
                pictures = self.native.copy()
                pictures[2] = wrong
                output = self.encode(pictures, name + ".mp4")
                with self.assertRaisesRegex(ValueError, "Output frame 2.*native frame 152"):
                    compare.verify_pictures(output, 10, self.frames, sources)

    def test_tiny_subject_on_black_cannot_disappear_or_move(self):
        black = Image.new("RGB", (320, 180))
        image = black.copy()
        ImageDraw.Draw(image).ellipse((157, 87, 163, 93), fill="white")
        shifted = black.copy()
        ImageDraw.Draw(shifted).ellipse((183, 87, 189, 93), fill="white")
        sources = {"A": self.source([image])}
        output = self.encode([annotate(image, 0), annotate(black, 1), annotate(shifted, 2)])
        for index in range(3):
            frames = [None] * 3
            frames[index] = ["A", 150]
            with self.subTest(index=index):
                if not index:
                    self.assertEqual(compare.verify_pictures(output, 10, frames, sources)["checked_frames"], 1)
                else:
                    with self.assertRaisesRegex(ValueError, "picture mismatch"):
                        compare.verify_pictures(output, 10, frames, sources)

    def test_changing_captions_cannot_mask_frozen_motion_on_detailed_background(self):
        pictures = []
        for i in range(4):
            frame = subject(1)
            draw = ImageDraw.Draw(frame)
            for y in range(0, 70, 7):
                draw.line((0, y, 319, y), fill="#999", width=2)
            x = 200 + 7 * i
            draw.rectangle((x, 85, x + 5, 90), fill="white")
            pictures.append(frame)
        sources = {"A": self.source(pictures)}
        good = self.encode([annotate(frame, i) for i, frame in enumerate(pictures)])
        self.assertEqual(compare.verify_pictures(good, 10, self.frames, sources)["motion_checks"], 3)
        frozen = self.encode([annotate(pictures[0], i) for i in range(4)], "frozen.mp4")
        with self.assertRaisesRegex(ValueError, "motion mismatch"):
            compare.verify_pictures(frozen, 10, self.frames, sources)

    def test_declared_hold_then_gradual_change_cannot_freeze(self):
        pictures = [subject(2) for _ in range(4)]
        for i, image in enumerate(pictures):
            ImageDraw.Draw(image).rectangle((136, 48, 194, 107), fill=(70 + 7 * i,) * 3)
        sources = {"A": self.source(pictures)}
        frames = [self.frames[0], *self.frames]
        good = self.encode([pictures[0], *pictures])
        self.assertEqual(compare.verify_pictures(good, 10, frames, sources)["motion_checks"], 1)
        frozen = self.encode([pictures[0]] * len(frames), "still.mp4")
        with self.assertRaisesRegex(ValueError, "Output frame 4.*motion mismatch"):
            compare.verify_pictures(frozen, 10, frames, sources)

    def test_soft_dim_subject_and_equal_luma_color_replacement(self):
        dark = Image.new("RGB", (320, 180), "#050505")
        soft = dark.copy()
        ImageDraw.Draw(soft).ellipse((146, 76, 174, 104), fill="#2a2a2a")
        soft = soft.filter(ImageFilter.GaussianBlur(7))
        blue = Image.new("RGB", dark.size, "blue")
        gray = blue.convert("L").convert("RGB")
        sources = {"A": self.source([soft, blue])}
        output = self.encode([annotate(soft, 0), annotate(dark, 1), gray])
        compare.verify_pictures(output, 10, [["A", 150], None, None], sources)
        for frames in ([None, ["A", 150], None], [None, None, ["A", 151]]):
            with self.subTest(frames=frames), self.assertRaisesRegex(ValueError, "picture mismatch"):
                compare.verify_pictures(output, 10, frames, sources)

    def test_wrong_source_frame_missing_neighbor_and_invalid_mapping(self):
        output = self.encode(self.native)
        source = self.source(self.native)
        for position in (150.5, 152, 149, 153.1, float("nan"), True, None):
            with self.subTest(position=position), self.assertRaises(ValueError):
                compare.verify_pictures(output, 10, [["A", position], None, None, None], {"A": source})
        del source["images"][151]
        with self.assertRaisesRegex(ValueError, "151"):
            compare.verify_pictures(output, 10, [["A", 150.1], None, None, None], {"A": source})

    def test_wrong_frame_count_and_fps_on_both_sides(self):
        output = self.encode(self.native)
        source = self.source(self.native, video=True)
        for count, fps in ((3, 10), (5, 10), (4, 5), (4, float("inf"))):
            with self.subTest(count=count, fps=fps), self.assertRaises(ValueError):
                compare.verify_pictures(output, fps, [None] * count, {})
        for patch in ({"last": 154}, {"fps": 10}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                compare.verify_pictures(output, 10, self.frames, {"A": {**source, **patch}})

    def test_irregular_pts_despite_correct_average_rate_and_count(self):
        options = ["-bf", "0", "-vf", "settb=expr=1/1000,setpts='PTS+if(eq(N,2),40,0)'",
                   "-enc_time_base", "1:1000", "-fps_mode", "passthrough"]
        output = self.encode(self.native, options=options)
        with self.assertRaisesRegex(ValueError, "(timestamp|duration) at frame"):
            compare.verify_pictures(output, 10, [None] * 4, {})
        shifted = self.encode(self.native, "shifted.mp4", options=[*options, "-output_ts_offset", "1.6"])
        source = dict(video=shifted, first=150, last=153, fps=10, images={})
        with self.assertRaisesRegex(ValueError, "(timestamp|duration) at frame [12]"):
            compare.verify_pictures(self.encode(self.native, "good.mp4"), 10, self.frames, {"A": source})

    def test_corrupt_input_and_failed_or_incomplete_decode(self):
        broken = self.root / "broken.mp4"
        broken.write_bytes(b"not media")
        with self.assertRaisesRegex(ValueError, "ffprobe"):
            compare.verify_pictures(broken, 10, [None], {})
        with mock.patch.object(compare, "_timeline"):
            for status, errors in ((1, b""), (0, b"decode error"), (0, b"")):
                result = subprocess.CompletedProcess(["ffmpeg"], status, stderr=errors)
                with self.subTest(status=status, errors=errors), \
                        mock.patch.object(subprocess, "run", return_value=result), self.assertRaises(ValueError):
                    compare.verify_pictures(broken, 10, [None], {})


if __name__ == "__main__":
    unittest.main()
