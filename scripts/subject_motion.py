#!/usr/bin/env python3
"""Subject-ROI frame-difference screening; never a semantic motion verdict."""
import argparse
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import subprocess

ACTIVE = {"subject_change", "authentic_motion"}
IGNORED = {"captions", "titles", "decoration", "camera_transform", "static_cuts"}


def finite(x):
    try:
        return type(x) in (int, float) and math.isfinite(x)
    except OverflowError:
        return False


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def text(x):
    return isinstance(x, str) and bool(x.strip()) and x.strip().casefold() not in {
        "pending", "todo", "tbd", "n/a", "na", "none", "not_applicable", "not applicable",
        "未验", "待验", "待审", "未审", "不适用", "无"}


def timeline(rows, duration, label):
    if not isinstance(rows, list) or not rows:
        raise ValueError(label + " complete timeline required")
    cursor = 0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(label + " object required")
        a, b = row.get("start"), row.get("end")
        if not (finite(a) and finite(b) and abs(a-cursor) <= .001 and a < b <= duration+.001):
            raise ValueError(label + " gap/overlap/invalid interval")
        cursor = b
    if abs(cursor-duration) > .001:
        raise ValueError(label + " full media coverage required")


def rect(r):
    if not (isinstance(r, list) and len(r) == 4 and all(finite(x) for x in r)):
        raise ValueError("normalized ROI/mask [x,y,width,height] required")
    x, y, w, h = r
    if not (0 <= x < 1 and 0 <= y < 1 and w > 0 and h > 0 and x+w <= 1 and y+h <= 1):
        raise ValueError("ROI/mask outside frame")
    return r


@lru_cache(maxsize=48)
def _screen(path, media_sha, regions_json, settings_json):
    regions, settings = json.loads(regions_json), json.loads(settings_json)
    probe = subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
                           capture_output=True, text=True, check=True, timeout=60)
    meta = json.loads(probe.stdout)
    duration = float(meta["format"]["duration"])
    if not finite(duration) or duration <= 0 or not any(s["codec_type"] == "video" for s in meta["streams"]):
        raise ValueError("screen media needs a valid video duration")
    timeline(regions, duration, "screen regions")
    fps, size = settings["sample_fps"], settings["sample_size"]
    if not (type(fps) is int and 1 <= fps <= 30 and type(size) is int and 16 <= size <= 256):
        raise ValueError("invalid screen sampling settings")
    if not finite(settings["mae_threshold"]) or not 0 < settings["mae_threshold"] < 1:
        raise ValueError("invalid normalized MAE threshold")
    result = []
    for region in regions:
        if not text(region.get("subject")) or not text(region.get("isolation_note")):
            raise ValueError("subject identity and ROI isolation note required")
        x, y, w, h = rect(region.get("roi"))
        masks = region.get("masks")
        if not isinstance(masks, list):
            raise ValueError("explicit mask list required")
        filters = []
        for mask in masks:
            if not isinstance(mask, dict) or mask.get("kind") not in {"captions", "titles", "decoration"}:
                raise ValueError("mask kind must identify non-subject content")
            mx, my, mw, mh = rect(mask.get("rect"))
            # An opaque mask must cover the complete box, including thick edges.
            filters.append(f"drawbox=x=iw*{mx}:y=ih*{my}:w=iw*{mw}:h=ih*{mh}:color=black:t=fill")
        filters += [f"crop=iw*{w}:ih*{h}:iw*{x}:ih*{y}", f"fps={fps}", f"scale={size}:{size}", "format=gray"]
        run = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(region["start"]), "-i", path,
                              "-t", str(region["end"]-region["start"]), "-vf", ",".join(filters),
                              "-an", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                             capture_output=True, check=True, timeout=60)
        raw, n = run.stdout, size*size
        if len(raw) < n or len(raw) % n:
            raise ValueError("screen frame decode incomplete")
        count = len(raw)//n
        if abs(count/fps-(region["end"]-region["start"])) > 1/fps+.05:
            raise ValueError("screen frame coverage incomplete")
        previous, start, lows = None, region["start"], []
        for i in range(count):
            frame = raw[i*n:(i+1)*n]
            t = min(region["end"], region["start"]+i/fps)
            if previous is not None:
                mae = sum(abs(a-b) for a, b in zip(previous, frame))/(255*n)
                if mae >= settings["mae_threshold"]:
                    # Exclude the changing sample interval. Retain short still
                    # ranges until region boundaries are merged below.
                    if t-1/fps > start:
                        lows.append([round(start, 6), round(t-1/fps, 6)])
                    start = t
            previous = frame
        if region["end"] > start:
            lows.append([round(start, 6), region["end"]])
        result += lows
    # Region changes/cuts cannot reset an adjacent low-motion interval.
    joined = []
    for a, b in result:
        if joined and a <= joined[-1][1]+.001:
            joined[-1][1] = b
        else:
            joined.append([a, b])
    joined = [[a, b] for a, b in joined if b-a >= settings["candidate_min_seconds"]]
    return {"schema_version": 1, "kind": "subject_roi_screen_only", "media_sha256": media_sha,
            "duration": duration, "settings": settings, "regions": regions, "low_motion_ranges": joined,
            "longest_low_motion_seconds": max((b-a for a, b in joined), default=0)}


def screen(path, regions, settings):
    return _screen(str(Path(path).resolve()), sha(path), json.dumps(regions, sort_keys=True), json.dumps(settings, sort_keys=True))


def validate_object_results(checks, record, units, media_sha, prefix=""):
    """Check scoped diagnostic declarations, not the pictures named by evidence."""
    def need(ok, message):
        return checks.need(ok, prefix + "object result " + message)
    version = checks.data.get("workflow_version", 2)
    valid_version = type(version) is int and version in (2, 3)
    need(valid_version, "workflow_version must be 2 or 3")
    if "object_result_review" not in record and valid_version and version == 2:
        return  # Untouched historical packets retain their original contract.
    review = record.get("object_result_review")
    if not isinstance(review, dict):
        need(False, "diagnostic required; null/omission is not a current review")
        return
    need(review.get("status") == "pass", "failed/unreviewed diagnostic")
    need(text(media_sha) and review.get("media_sha256") == media_sha, "stale media")
    rows = review.get("units")
    need(isinstance(rows, list) and bool(rows) and isinstance(units, list)
         and len(rows) == len(units), "complete semantic-unit diagnostic required")
    for index, row in enumerate(rows if isinstance(rows, list) else []):
        if not isinstance(row, dict):
            need(False, "unit must be an object")
            continue
        source = units[index] if isinstance(units, list) and index < len(units) else {}
        source = source if isinstance(source, dict) else {}
        need(all(finite(row.get(k)) and row[k] == source.get(k) for k in ("start", "end"))
             and row.get("start", 0) < row.get("end", 0), "unit range must match semantic unit")
        ids = row.get("step_ids")
        need(isinstance(ids, list) and bool(ids) and all(text(i) for i in ids)
             and len(set(i for i in ids if isinstance(i, str))) == len(ids)
             and ids == source.get("step_ids"), "unit steps must match semantic unit")
        need(row.get("status") == "pass", "unit failed/unreviewed")
        mode = row.get("mode")
        need(mode in ("visible_result", "diagram_only"), "explicit visible-result/diagram-only mode required")
        for key in ("subject", "overlay_isolation", "observation", "scientific_boundary", "evidence"):
            need(text(row.get(key)), "actual unit " + key + " required")
        if mode == "diagram_only":
            need(text(row.get("diagram_only_reason")), "diagram-only scientific reason required")


def validate(checks, record, viewing, gate, policy, step_ids):
    """Validate declared continuous observations plus replayed media screening."""
    prefix = gate + " subject motion "
    def need(ok, msg):
        return checks.need(ok, prefix+msg)
    if not isinstance(record, dict):
        need(False, "review required")
        return
    need(record.get("status") == "pass", "failed/unreviewed")
    # This is the continuous viewing record, not the later ROI diagnostics.
    # Method, speed and ranges retain the existing Checks.viewing contract.
    if "frame_scope" in viewing:
        need(viewing["frame_scope"] == "full_frame",
             "declared viewing frame_scope does not establish full-frame comprehension")
    if "visual_review_capable" in viewing:
        need(viewing["visual_review_capable"] is True,
             "actual viewing reviewer's visual capability is unavailable or unconfirmed")
    from stage_checks import context_sha256
    need(record.get("context_sha256") == context_sha256(checks.data, gate), "stale context")
    need(record.get("media_sha256") == viewing.get("sha256"), "stale media")
    need(text(record.get("roi_review")), "actual subject/mask isolation review required")
    bypass = record.get("excluded_motion_review")
    need(isinstance(bypass, dict) and set(bypass) == IGNORED and all(text(v) for v in bypass.values()),
         "all caption/title/decoration/camera/static-cut bypasses must be reviewed")
    validate_object_results(checks, record, record.get("semantic_units"), viewing.get("sha256"), prefix)
    path = checks.evidence(record.get("screen"), prefix+"screen")
    if not path:
        return
    # A report is an immutable stage artifact, not just an unbound text link.
    evidence = checks.record("gates."+gate).get("evidence", [])
    need(isinstance(evidence, list) and record["screen"] in evidence, "screen must be bound in gate evidence")
    media = checks.evidence({"file": viewing.get("file"), "sha256": viewing.get("sha256")}, prefix+"media")
    try:
        from evidence_scope import read_formal
        report = read_formal(path, record["screen"])
        actual = screen(media, report["regions"], policy["screen"])
        need(report == actual, "screen stale/tampered; regenerate against current export/settings")
        duration = actual["duration"]
        spans = record.get("spans")
        timeline(spans, duration, prefix+"observed spans")
        units = record.get("semantic_units")
        timeline(units, duration, prefix+"spoken semantic units")
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        need(False, "screen/timeline invalid: "+str(exc))
        return
    flexible_holds = policy.get("timing_mode") == "review_triggers"
    def reviewed_hold(item):
        review = item.get("hold_review", {})
        return flexible_holds and isinstance(review, dict) and review.get("status") == "pass" and all(text(review.get(k)) for k in ("reviewer", "observation", "evidence"))
    inactive_start, longest = None, 0
    unclassified = []
    for span in spans:
        kind = span.get("kind")
        classified = isinstance(kind, str) and kind in ACTIVE | {"purposeful_read", "no_progress"}
        need(classified, "invalid observed span kind; progression remains unreviewed")
        for key in ("subject", "observation", "narration_relation", "evidence"):
            need(text(span.get(key)), "span "+key+" required")
        if not classified:
            unclassified.append(span)
            if inactive_start is not None:
                longest = max(longest, span["start"]-inactive_start)
            inactive_start = None
            continue  # Invalid data blocks review; it is not an observed still interval.
        if kind in ACTIVE:
            if inactive_start is not None:
                longest = max(longest, span["start"]-inactive_start)
            inactive_start = None
        elif inactive_start is None:
            inactive_start = span["start"]
        if kind == "purposeful_read":
            need(span["end"]-span["start"] <= policy["max_purposeful_read_seconds"] or reviewed_hold(span), "long purposeful read needs actual observation-task review")
            need(text(span.get("purpose")) and text(span.get("resume_evidence")), "read purpose/resumption evidence required")
    if inactive_start is not None:
        longest = max(longest, duration-inactive_start)
    held = [s for s in spans if not isinstance(s.get("kind"), str) or s.get("kind") not in ACTIVE]
    all_holds_reviewed = bool(held) and all(s.get("kind") == "purposeful_read" and reviewed_hold(s) for s in held)
    if unclassified:
        need(longest <= policy["max_no_progress_seconds"], "observed no-progression interval exceeds project limit; other intervals unreviewed")
    else:
        need(longest <= policy["max_no_progress_seconds"] or all_holds_reviewed, "longest interval without effective subject progression exceeds project limit without reviewed purposeful holds")
        need(finite(record.get("longest_no_progress_seconds")) and abs(record["longest_no_progress_seconds"]-longest) <= .001,
             "longest interval declaration inconsistent")
    def unknown_overlap(start, end):
        return any(min(s["end"], end)-max(s["start"], start) > 0 for s in unclassified)
    covered = set()
    for unit in units:
        ids = unit.get("step_ids")
        valid = isinstance(ids, list) and bool(ids) and all(isinstance(i, str) and i in step_ids for i in ids)
        need(valid, "semantic unit must map to reviewed explanation steps")
        if valid:
            covered.update(ids)
        for key in ("spoken_point", "progression_observed", "evidence"):
            need(text(unit.get(key)), "semantic unit "+key+" required")
        if unknown_overlap(unit["start"], unit["end"]):
            need(False, "semantic unit has unreviewed span classification; subject progression not established")
        else:
            observation_hold = unit.get("task_type") == "observation" and reviewed_hold(unit) and all(s.get("kind") == "purposeful_read" and reviewed_hold(s) for s in spans if min(s["end"], unit["end"])-max(s["start"], unit["start"]) > .001)
            need(observation_hold or any(isinstance(s.get("kind"), str) and s["kind"] in ACTIVE and min(s["end"], unit["end"])-max(s["start"], unit["start"]) > .001 for s in spans),
                 "complete spoken semantic unit is a slideshow; read pauses do not exempt it")
    need(covered == set(step_ids), "semantic units omit reviewed explanation coverage")
    resolutions = record.get("screen_resolutions")
    need(isinstance(resolutions, list) and len(resolutions) == len(actual["low_motion_ranges"]), "unresolved low-motion screen candidates")
    for interval, resolution in zip(actual["low_motion_ranges"], resolutions if isinstance(resolutions, list) else []):
        hold_resolution = (isinstance(resolution, dict) and resolution.get("result") == "purposeful_observation" and reviewed_hold(resolution)
                           and all(s.get("kind") == "purposeful_read" and reviewed_hold(s) for s in spans if min(s["end"], interval[1])-max(s["start"], interval[0]) > .001))
        need(isinstance(resolution, dict) and resolution.get("range") == interval
             and (resolution.get("result") == "effective_subject_progression" or hold_resolution)
             and text(resolution.get("observation")) and text(resolution.get("evidence")),
             "low-motion candidate needs actual continuous subject-change recheck; static/read-only resolution fails")
        if unknown_overlap(interval[0], interval[1]):
            need(False, "screen resolution overlaps unreviewed spans; effective progression not established")
        else:
            need(hold_resolution or any(isinstance(s.get("kind"), str) and s["kind"] in ACTIVE and min(s["end"], interval[1])-max(s["start"], interval[0]) > .001 for s in spans),
                 "screen resolution contradicts observed no-progression timeline")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("media", type=Path)
    p.add_argument("--regions", type=Path, required=True, help="JSON array covering the full clip; normalized ROIs/masks")
    p.add_argument("--report", type=Path, required=True, help="new immutable JSON file")
    args = p.parse_args()
    try:
        policy = json.loads((Path(__file__).resolve().parents[1]/"config/production-policy.json").read_text(encoding="utf-8"))
        result = screen(args.media, json.loads(args.regions.read_text(encoding="utf-8")), policy["subject_motion"]["screen"])
        with args.report.open("x", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print("Subject ROI screen saved; continuous semantic/audio-visual review still required.")
        return 0
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        print("Subject ROI screen failed: "+str(exc))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
