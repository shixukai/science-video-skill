"""Read-only G1-A checks for private, shot-limited local Blender experiments."""
import argparse
import hashlib
import math
import re
import json
from pathlib import Path
import subprocess

from visual_gate import audit_contract, digest, evidence as bound_path, note, picture, read, require, INVALID


def active(record):
    """A bound digest never cancels an explicit veto on either side of a trial link."""
    require(isinstance(record, dict) and record.get("revoked", False) is False
            and record.get("active", True) is True
            and str(record.get("status", "")).strip().casefold() not in {"revoked", "inactive", "withdrawn"}
            and record.get("formal_evidence", False) is False
            and all(record.get(k, True) is True for k in ("local_test", "private_creator_display",
                                                           "cleared", "display_safe", "native_log_inspected",
                                                           "native_scene_inspected", "media_inspected"))
            and record.get("decision", "pass") == "pass" and record.get("blockers", []) == [],
            "revoked, inactive or conflicting trial evidence")
    return record


def evidence(root, ref):
    return bound_path(root, active(ref))


def proof(root, ref):
    path = evidence(root, ref)
    require(path.stat().st_size, "missing trial proof")
    if path.suffix.casefold() == ".json":
        active(read(path))


def scoped(root, ref, kind, scope):
    doc = active(read(evidence(root, ref)))
    require(doc.get("kind") == kind and doc.get("scope") == scope
            and ref.get("kind", kind) == kind and ref.get("scope", scope) == scope,
            "wrong type or mismatched trial scope")
    return doc


def native_scene(path):
    """Check uncompressed Blender 3/4 file structure without loading or running scene code."""
    size = path.stat().st_size
    with path.open("rb") as stream:
        header = stream.read(12)
        require(path.suffix.lower() == ".blend" and re.fullmatch(rb"BLENDER[-_][vV][34]\d\d", header),
                "uncompressed native Blender 3/4 scene required")
        block_size = 24 if header[7:8] == b"-" else 20
        endian = "little" if header[8:9] == b"v" else "big"
        blocks = set()
        while stream.tell() < size:
            block = stream.read(block_size)
            code = block[:4]
            length = int.from_bytes(block[4:8], endian)
            require(len(block) == block_size and stream.tell() + length <= size, "truncated Blender block")
            if code == b"ENDB":
                require(length == 0 and stream.tell() == size and
                        {b"DNA1", b"SC\0\0", b"CA\0\0", b"ME\0\0"} <= blocks, "incomplete native scene")
                return
            if code == b"DNA1":
                require(length >= 8 and stream.read(8) == b"SDNANAME", "invalid native DNA")
                length -= 8
            if length:
                blocks.add(code)
            stream.seek(length, 1)
    raise ValueError("missing native scene terminator")


def single_shot(camera, scope):
    times = camera["hard_cut_times_s"]
    fps, first = scope["fps"], camera["frame_start"]
    require(type(first) is int and type(camera["frame_end"]) is int
            and isinstance(times, list) and type(camera["hard_cut_count"]) is int
            and camera["hard_cut_count"] == len(times)
            and type(camera.get("shot_count", 0)) is int and type(camera.get("unresolved_scale_count", 0)) is int
            and 0 <= camera.get("shot_count", 0) + camera.get("unresolved_scale_count", 0) <= len(times) + 1
            and all(type(t) in (float, int) and math.isfinite(t) for t in times), "missing cut evidence")
    # The industrial screen rounds shot boundaries to hundredths of a second.
    cuts = [first + round(t * fps) for t in times]
    require(cuts == sorted(set(cuts)) and all(first < f <= camera["frame_end"]
            and abs((f - first) / fps - t) <= .005001 for f, t in zip(cuts, times))
            and not any(scope["start"] < f <= scope["end"] for f in cuts), "invalid or crossed hard cut")


def permit(path):
    root, p = path.parent, read(path)
    limits = read(Path(__file__).resolve().parents[1] / "config/production-policy.json")["prototype"]["limits"]
    require(p.get("kind") == "prototype_request_v1" and set(p) == {
        "kind", "scope", "authorization", "science", "engineering", "blend", "audit", "producer",
        "unreviewed", "question"}, "use an isolated experimental request")
    s = p["scope"]
    for key in ("episode", "revision", "shot"):
        require(isinstance(s[key], str) and s[key].strip(), "identify trial " + key)
    require(set(s) == {"episode", "revision", "shot", "blend_sha256", "start", "end", "fps",
                       "width", "height", "samples", "mode", "route", "node"}
            and s["route"] == "controlled_3d" and s["node"] == "local"
            and s["blend_sha256"] == p["blend"]["sha256"], "local controlled 3D only")
    require(all(type(s[k]) is int and s[k] > 0 for k in ("fps", "width", "height", "samples"))
            and all(type(s[k]) is int and s[k] >= 0 for k in ("start", "end"))
            and s["fps"] <= limits["fps"] and max(s["width"], s["height"]) <= limits["max_side"]
            and s["width"] * s["height"] <= limits["max_pixels"] and s["samples"] <= limits["samples"], "trial budget exceeded")
    count = s["end"] - s["start"] + 1
    require((s["mode"] == "still" and count == 1)
            or (s["mode"] == "clip" and 2 <= count <= min(limits["frames"], limits["seconds"] * s["fps"])), "one still or short clip only")
    note(p["question"], "visual question")
    require(isinstance(p["unreviewed"], list) and p["unreviewed"]
            and all(isinstance(x, str) and x.strip() for x in p["unreviewed"]), "list unreviewed work")
    blend = evidence(root, p["blend"])
    native_scene(blend)
    auth = scoped(root, p["authorization"], "prototype_authority_v1", s)
    require(auth["basis"] in ("authorized_owned", "explicit_grant") and auth["active"] is True and auth.get("revoked") is False
            and auth["local_test"] is True and auth["private_creator_display"] is True
            and auth["assets"] and isinstance(auth["assets"], list), "no active scoped local and display rights")
    for row in [auth, *auth["assets"]]:
        active(row)
        note(row["rights_scope"], "trial rights")
        proof(root, row["proof"])
    require(any(row.get("sha256") == s["blend_sha256"] for row in auth["assets"]),
            "authorization inventory must include the packed native scene")
    for row in auth["assets"]:
        require(row["cleared"] is True and evidence(root, row).stat().st_size, "uncleared source")
    for key, checks in (("science", ("mechanism", "limits")),
                        ("engineering", ("native_geometry", "assembly", "clearance", "visibility", "motion_range"))):
        doc = scoped(root, p[key], "prototype_" + key + "_v1", s)
        require(doc["decision"] == "pass" and doc["blockers"] == []
                and doc["reviewer"].strip().casefold() not in ("", "pending", "unknown", p["producer"].strip().casefold())
                and p["producer"].strip(), "independent shot check required")
        for field in checks:
            note(doc[field], field)
        proof(root, doc["proof"])
    audit = active(read(evidence(root, p["audit"])))
    audit_contract(audit)
    active(audit["blend"])
    camera = audit["summary"]["camera_staging"]
    require(audit["blend"]["sha256"] == s["blend_sha256"] and audit["summary"]["frame"] == s["start"]
            and camera["frame_start"] <= s["start"] <= s["end"] <= camera["frame_end"]
            and camera["fps"] == s["fps"], "audit frame, fps or packed scene differs")
    single_shot(camera, s)
    return p


def verify_clip(path, frames, scope):
    cmd = ["-v", "error", "-protocol_whitelist", "file,pipe", "-f", "mov", "-i", str(path)]
    probe = subprocess.run(["ffprobe", *cmd, "-show_streams", "-show_frames", "-of", "json"],
                           capture_output=True, timeout=45, check=True)
    info = json.loads(probe.stdout)
    stream, = info["streams"]
    require(stream["codec_type"] == "video" and stream["codec_name"] == "h264"
            and (stream["width"], stream["height"]) == (scope["width"], scope["height"])
            and len(info["frames"]) == len(frames)
            and all(abs(float(row["best_effort_timestamp_time"]) - i / scope["fps"]) <= 0.00001
                    for i, row in enumerate(info["frames"]))
            and abs(float(stream["duration"]) - len(frames) / scope["fps"]) <= 0.0001,
            "single silent video with native timing required")
    # Compare all decoded RGB samples to the native files, including ordering and duplicates.
    with subprocess.Popen(["ffmpeg", "-nostdin", "-xerror", *cmd, "-fps_mode", "passthrough",
                           "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE) as proc:
        try:
            size = scope["width"] * scope["height"] * 3
            for signature in frames:
                raw = proc.stdout.read(size)
                require(len(raw) == size and hashlib.sha256(raw).hexdigest() == signature,
                        "clip differs from native RGB sequence")
            require(not proc.stdout.read(1) and proc.wait(timeout=20) == 0, "extra frames or broken decode")
        finally:
            if proc.poll() is None:
                proc.kill()


def present(path):
    from PIL import Image
    root, packet = path.parent, read(path)
    require(packet["kind"] == "prototype_display_v1" and set(packet) == {
        "kind", "request", "capture", "inspection"}, "never mix trial and formal records")
    request = evidence(root, packet["request"])
    p = permit(request)
    s = p["scope"]
    capture = scoped(root, packet["capture"], "prototype_blender_capture_v1", s)
    require(capture["request_sha256"] == digest(request) and capture["engine"] == "CYCLES"
            and capture["native_camera"] is True and capture["sequencer"] is False
            and capture["compositor"] is False and type(capture["returncode"]) is int and capture["returncode"] == 0
            and evidence(root, capture["log"]).stat().st_size, "native local Blender receipt required")
    note(capture["blender_build"], "Blender version and build")
    log = scoped(root, capture["log"], "prototype_local_log_v1", s)
    require(log["request_sha256"] == digest(request) and log["blender_build"] == capture["blender_build"]
            and log["engine"] == "CYCLES" and log["frames"] == capture["frames"]
            and log["camera"] == capture["camera"] and log["device"] in ("CPU", "GPU")
            and log["single_shot_checked"] is True and log["hard_cut_frames"] == [],
            "mismatched local frame log")
    require(isinstance(log["camera"], str) and log["camera"].strip(), "native camera name required")
    raw = evidence(root, log["stdout"]).read_text(encoding="utf-8-sig")
    saved = [Path(line.split("Saved: ", 1)[1].strip().strip("'").strip('"')).name
             for line in raw.splitlines() if "Saved: " in line]
    require("Blender " in raw and saved == [Path(r["file"]).name for r in capture["frames"]],
            "missing native Blender console output for frame")
    frames = capture["frames"]
    require(all(type(r["frame"]) is int for r in frames) and [r["frame"] for r in frames] == list(range(s["start"], s["end"] + 1)), "missing native frames")
    hashes = []
    for row in frames:
        frame = evidence(root, row)
        with Image.open(frame) as im:
            require(im.format == "PNG" and im.mode == "RGB" and im.size == (s["width"], s["height"]),
                    "wrong native PNG")
        hashes.append(picture(frame))
    media = evidence(root, capture["media"])
    if s["mode"] == "still":
        require(media == evidence(root, frames[0]), "display only the original frame")
    else:
        require(len(set(hashes)) > 1, "static sequence")
        verify_clip(media, hashes, s)
    check = scoped(root, packet["inspection"], "prototype_inspection_v1", s)
    require(check["capture_sha256"] == digest(evidence(root, packet["capture"]))
            and check["reviewer"].strip().casefold() not in ("", "unknown", "pending", p["producer"].strip().casefold())
            and check["native_log_inspected"] is True and check["native_scene_inspected"] is True and check["media_inspected"] is True
            and check["blockers"] == [] and check["display_safe"] is True, "inspect scene and actual output")
    note(check["observation"], "actual observation")
    for ref in (packet["request"], packet["capture"], packet["inspection"], capture["media"]):
        evidence(root, ref)
    return dict(kind="prototype_display_only", label="EXPERIMENT G1-A / UNREVIEWED FOR PRODUCTION",
                scope=s, media=str(media), sha256=digest(media), observation=check["observation"],
                keyframes=[frames[0], frames[-1]] if len(frames) > 1 else frames,
                unreviewed=p["unreviewed"], formal_evidence=False, creator_approval=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("permit", "present"))
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        path = args.file.resolve()
        if args.mode == "permit":
            print(json.dumps(dict(kind="prototype_local_only", scope=permit(path)["scope"],
                                  request_sha256=digest(path), formal_evidence=False, display=False)))
        else:
            print(json.dumps(present(path), ensure_ascii=False, indent=2))
    except INVALID + (subprocess.SubprocessError,) as exc:
        parser.error(str(exc))
