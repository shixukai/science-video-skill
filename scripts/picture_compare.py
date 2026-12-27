"""Replay declared source pictures against the decoded output.

This measures visual correspondence at reduced resolution. It cannot establish
3D provenance, the meaning of a motion, or the quality of the finished film.
"""
from collections import defaultdict
from contextlib import contextmanager, nullcontext
from fractions import Fraction
from functools import lru_cache
import math
import subprocess
import tempfile

try:
    from PIL import Image, ImageChops
except ImportError:
    Image = None


_SIZE = (128, 72)
_BYTES = math.prod(_SIZE) * 3
_LOCAL = ["-protocol_whitelist", "file", "-format_whitelist",
          "mov,matroska,avi,mpegts,flv,mpeg,ogg,nut,mxf"]


def _run(command, destination):
    result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=destination,
                            stderr=subprocess.PIPE, timeout=1200)
    if result.returncode or result.stderr.strip():
        detail = result.stderr.decode("utf-8", "replace").strip()[:300]
        raise ValueError(f"{command[0]} failed ({result.returncode}): {detail}")
    destination.seek(0)


def _records(probe, kind):
    probe.seek(0)
    for line in probe:
        if line.startswith(kind):
            fields = line.decode("ascii").strip().split("|")[1:]
            yield dict(field.split("=", 1) for field in fields if "=" in field)


def _timeline(path, fps, count, *, native=False):
    if type(fps) not in (int, float) or not math.isfinite(fps) or fps <= 0:
        raise ValueError("Invalid picture frame rate")
    # Check presentation times of decoded frames, including exception frames.
    # Keep the per-frame probe out of memory even for a long or incorrect input.
    with tempfile.TemporaryFile() as probe:
        _run(["ffprobe", "-v", "error", "-threads", "2", "-select_streams", "v",
              "-show_entries", "stream=avg_frame_rate,time_base,duration_ts,nb_frames:format=duration:"
              "stream_disposition=attached_pic:frame=pts,duration,pkt_duration:frame_side_data=",
              "-of", "compact", *_LOCAL, str(path)], probe)
        streams = list(_records(probe, b"stream|"))
        if len(streams) != 1 or streams[0].get("disposition:attached_pic") != "0":
            raise ValueError(f"{path}: expected one timed video stream")
        stream = streams[0]
        rate = float(Fraction(stream["avg_frame_rate"]))
        tick = float(Fraction(stream["time_base"]))
        if tick <= 0 or rate <= 0 or not math.isclose(rate, fps, rel_tol=2e-6):
            raise ValueError(f"{path}: frame rate {rate} does not match {fps}")
        # Allow time base rounding (e.g. millisecond ticks in Matroska).
        tolerance = min(tick, .05 / rate) + 1e-8
        seen, duration, origin = 0, "N/A", 0
        for row in _records(probe, b"frame|"):
            pts = int(row["pts"])
            # Native indexing is relative to the first decoded picture. The
            # finished edit must still start at zero on the delivery clock.
            if native and not seen:
                origin = pts
            if abs((pts - origin) * tick - seen / rate) > tolerance:
                raise ValueError(f"{path}: unexpected timestamp at frame {seen}")
            duration = row.get("duration", row.get("pkt_duration", "N/A"))
            if duration != "N/A" and abs(int(duration) * tick - 1 / rate) > tolerance:
                raise ValueError(f"{path}: unexpected duration at frame {seen}")
            seen += 1
        if seen != count or stream.get("nb_frames", "N/A") not in ("N/A", str(count)):
            raise ValueError(f"{path}: expected {count} frames, decoded {seen}")
        length = stream.get("duration_ts", "N/A")
        if length == "N/A" and duration == "N/A":
            raise ValueError(f"{path}: missing final frame duration")
        if length != "N/A" and abs(int(length) * tick - count / rate) > tolerance:
            raise ValueError(f"{path}: unexpected video duration")
        if not native:
            container, = _records(probe, b"format|")
            # Also catch an audio tail extending the edit past its last frame.
            if not math.isclose(float(container["duration"]), count / rate, abs_tol=max(.001, .5 / rate)):
                raise ValueError(f"{path}: unexpected output duration")


@contextmanager
def _video(path, fps, count, *, native=False):
    _timeline(path, fps, count, native=native)
    # One thumbnail pass per video, including retimes and reused shots.
    # Only the output and one source are open. Both temporary files self-delete.
    with tempfile.TemporaryFile() as raw:
        scale = f"scale={_SIZE[0]}:{_SIZE[1]}:flags=bilinear+accurate_rnd+full_chroma_int"
        _run(["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-threads", "2", *_LOCAL,
              "-i", str(path), "-map", "0:v:0", "-fps_mode", "passthrough", "-vf", scale,
              "-threads", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"], raw)
        if raw.seek(0, 2) != count * _BYTES:
            raise ValueError(f"{path}: incomplete or extra decoded picture data")

        def read(index):
            raw.seek(index * _BYTES)
            return Image.frombytes("RGB", _SIZE, raw.read(_BYTES))

        yield read


@contextmanager
def _source(source):
    first, last = source["first"], source["last"]
    video, images = source["video"], source["images"]
    if type(first) is not int or type(last) is not int or not 0 <= first <= last:
        raise ValueError("Invalid native frame range")
    if (video is not None) == bool(images):
        raise ValueError("Expected either a source video or native frame images")
    data = _video(video, source["fps"], last - first + 1, native=True) if video is not None else nullcontext()
    with data as read:
        @lru_cache(maxsize=2)
        def native(number):
            if read is not None:
                return read(number - first)
            if number not in images:
                raise ValueError(f"Missing native image for frame {number}")
            with Image.open(images[number]) as image:
                if getattr(image, "n_frames", 1) != 1:
                    raise ValueError(f"Expected a single native image for frame {number}")
                return image.convert("RGBA").resize(_SIZE, Image.Resampling.BILINEAR)

        def picture(position):
            if type(position) not in (int, float) or not first <= position <= last:
                raise ValueError(f"Invalid native frame {position!r} for {first}..{last}")
            low = math.floor(position)
            if position == low:
                return native(low)
            return Image.blend(native(low), native(low + 1), position - low)

        yield picture


def _visible(image, label):
    if image.mode == "RGB":
        return image, None
    rgb, alpha = image.convert("RGB"), image.getchannel("A")
    if alpha.getextrema()[0] == 255:
        return rgb, None
    # Only a fully opaque interior is independent of the composited background.
    # Require at least an 8x8 patch's worth of evidence at comparison resolution.
    solid = alpha.point([0] * 255 + [255])
    if solid.histogram()[255] < 64:
        raise ValueError(f"{label}: insufficient opaque subject for picture comparison")
    clear = alpha.point([255] + [0] * 255)
    return rgb, (solid, clear)


def _tables(channels, floor, slack):
    # Halve signed differences to fit in one byte with neutral at 128.
    signal = [max(0, abs(i - 128) - floor) for i in range(256)]
    error = [max(0, i - slack) for i in range(256)]
    return signal * channels, error * channels


# Color subsampling needs more slack than differences in luma.
_RGB = _tables(3, 8, 6)
_LUMA = _tables(1, 4, 3)


def _total(image, mask):
    return sum(level * amount for level, amount in enumerate(image.convert("L").histogram(mask)))


def _contrast(reference, baseline, actual, counterpart, tables=_RGB, mask=None):
    # Charge only missing source contrast. Extra subtitle edges in a flat
    # area cost nothing and a large dark background cannot dilute the score.
    expected = ImageChops.subtract(reference, baseline, 2, 128)
    observed = ImageChops.subtract(actual, counterpart, 2, 128)
    signal = expected.point(tables[0])
    error = ImageChops.difference(expected, observed).point(tables[1])
    return _total(ImageChops.darker(signal, error), mask), _total(signal, mask)


def _edges(reference, actual, distance, tables, mask):
    lost = signal = 0
    width, height = _SIZE
    for dx, dy in ((distance, 0), (0, distance)):
        a = (0, 0, width - dx, height - dy)
        b = (dx, dy, width, height)
        # Both ends of an edge must be on the subject. Masking RGB to black
        # would invent a matching silhouette even for a wrong picture.
        pair = ImageChops.darker(mask.crop(a), mask.crop(b)) if mask is not None else None
        loss, weight = _contrast(reference.crop(a), reference.crop(b), actual.crop(a), actual.crop(b),
                                 tables, pair)
        lost += loss
        signal += weight
    return lost / max(signal, 64)


def _changed_area(luma, color, mask=None):
    pixels = mask.histogram()[255] if mask is not None else None
    return max(sum(luma.histogram(mask)[25:]) / (pixels or math.prod(luma.size)),
               max(sum(b.histogram(mask)[65:]) for b in color.split()) / (pixels or math.prod(color.size)))


def _spatial(reference, actual, support):
    y1, y2 = reference.convert("L"), actual.convert("L")
    luma = ImageChops.difference(y1, y2)
    mask = support[0] if support is not None else None
    if mask is not None:
        area = _changed_area(luma, ImageChops.difference(reference, actual), mask)
        lower = 0.0
    else:
        # Coarse color catches equal-luma replacements without counting
        # ordinary 4:2:0 edge bleed. Measure the caption band separately.
        def region(top, bottom, rows):
            box = (0, top, _SIZE[0], bottom)
            small = [im.crop(box).resize((32, rows), Image.Resampling.BILINEAR) for im in (reference, actual)]
            return _changed_area(luma.crop(box), ImageChops.difference(*small))

        split = 3 * _SIZE[1] // 4
        area, lower = region(0, split, 14), region(split, _SIZE[1], 5)
    # A longer baseline picks up soft, dim subjects with few sharp edges.
    edges = max(_edges(reference, actual, 2, _RGB, mask), _edges(y1, y2, 10, _LUMA, mask))
    return area, lower, edges


def _motion(reference, actual, support, anchor):
    previous, encoded, old = anchor
    mask = support[0] if support is not None else None
    if old is not None:
        mask = old[0] if mask is None else ImageChops.darker(mask, old[0])
    lost, signal = _contrast(reference, previous, actual, encoded, mask=mask)
    # Wait for about five fully changed pixels to avoid scoring codec noise.
    losses = [lost / signal] if signal >= 600 else []
    if support is not None and old is not None:
        # A solid subject can move without any internal texture changing.
        # Check actual changes where it enters or leaves clear background.
        # Partial alpha at an antialiased or retimed edge is inconclusive.
        delta = ImageChops.difference(actual, encoded).convert("L")
        for solid, clear in ((support[0], old[1]), (old[0], support[1])):
            histogram = delta.histogram(ImageChops.darker(solid, clear))
            pixels = sum(histogram)
            if pixels >= 16:
                losses.append(sum(histogram[:13]) / pixels)
    return max(losses, default=None)


def _compare(output, fps, frames, sources):
    if not isinstance(frames, list) or not frames:
        raise ValueError("A complete picture timeline is required")
    groups = defaultdict(list)
    for index, row in enumerate(frames):
        if row is None:
            continue
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            raise ValueError(f"Invalid picture mapping at output frame {index}")
        groups[row[0]].append(index)

    checked = blended = changes = masked = 0
    max_area = max_lower = max_edges = max_motion = 0.0
    with _video(output, fps, len(frames)) as decoded:
        for source_id, indices in groups.items():
            with _source(sources[source_id]) as picture:
                previous = None
                for index in indices:
                    position = frames[index][1]
                    label = f"Output frame {index} vs {source_id} native frame {position}"
                    reference, support = _visible(picture(position), label)
                    actual = decoded(index)
                    area, lower, edges = _spatial(reference, actual, support)
                    if area > .06 or lower > .60 or edges > .50:
                        raise ValueError(f"{label}: picture mismatch "
                                         f"(changed area {area:.3f}, lower band {lower:.3f}, edge loss {edges:.3f})")
                    max_area, max_edges = max(area, max_area), max(edges, max_edges)
                    max_lower = max(lower, max_lower)
                    # Keep the anchor across sub-threshold changes so a sequence
                    # of small movements cannot be replaced by one still.
                    if previous is None or index != previous + 1:
                        anchor = reference, actual, support
                    else:
                        motion = _motion(reference, actual, support, anchor)
                        if motion is not None:
                            if motion > .72:
                                raise ValueError(f"{label}: motion mismatch (change loss {motion:.3f})")
                            max_motion = max(max_motion, motion)
                            changes += 1
                            anchor = reference, actual, support
                    previous = index
                    checked += 1
                    masked += support is not None
                    blended += position != math.floor(position)
    return {"method": "picture_correspondence_v1", "output_frames": len(frames),
            "checked_frames": checked, "skipped_frames": len(frames) - checked,
            "interpolated_frames": blended, "masked_frames": masked, "motion_checks": changes,
            "max_lower_fraction": round(max_lower, 6),
            "max_changed_fraction": round(max_area, 6), "max_edge_loss": round(max_edges, 6),
            "max_motion_loss": round(max_motion, 6)}


def verify_pictures(output, fps, frames, sources):
    """Return replayable measurements or raise ValueError on any failed check.

    Output indices start at zero. Each mapping gives a source ID and a native
    position, interpolated between neighbors when fractional. Only a
    None entry skips the picture match. The caller validates those exceptions
    and binds the sources and the output to their evidence.
    """
    if Image is None:
        raise ValueError("Picture comparison requires Pillow")
    try:
        return _compare(output, fps, frames, sources)
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, OverflowError,
            ZeroDivisionError, Image.DecompressionBombError) as exc:
        raise ValueError(f"Picture verification failed: {exc}") from exc
