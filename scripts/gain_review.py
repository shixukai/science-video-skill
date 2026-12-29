"""Verify a narrow pronunciation carry-over. Never issue a listening verdict."""
import argparse
import json
import math
import re
from pathlib import Path
import subprocess

import prepare_voice_master as master
from visual_gate import read_formal as read, evidence, note, formal, INVALID


def need(ok, detail):
    if not ok:
        raise ValueError("gain review: " + detail)


def pcm(path, ffmpeg, gain=None):
    args = [ffmpeg, "-v", "error", "-xerror", "-nostdin", "-protocol_whitelist", "file,pipe",
            "-f", "wav", "-i", str(path), "-map", "0:a:0"]
    if gain is not None:
        args += ["-af", f"volume={gain:.10f}dB:precision=double:eval=once"]
    raw = subprocess.run(args + ["-f", "f32le", "-"], capture_output=True, timeout=120)
    need(raw.returncode == 0 and raw.stdout, "PCM decode failed")
    return raw.stdout


def caption_bounds(path, frames, rate):
    """Reject unsupported or impossible timing. Reading and speech alignment remain human checks."""
    def millis(stamp):
        h, m, s, ms = map(int, re.split("[:,]", stamp))
        return ((h * 60 + m) * 60 + s) * 1000 + ms

    stamp = r"([0-9]{2}:[0-5][0-9]:[0-5][0-9],[0-9]{3})"
    previous = 0
    for cue in re.split(r"\n[ \t]*\n+", path.read_text(encoding="utf-8-sig").strip()):
        lines = cue.splitlines()
        match = re.fullmatch(stamp + r"\s+-->\s+" + stamp, lines[1]) if len(lines) >= 3 else None
        need(match and lines[0].isdigit() and any(s.strip() for s in lines[2:])
             and not any("-->" in s for s in lines[2:]), "expected a complete SRT cue")
        start, end = map(millis, match.groups())
        need(previous <= start < end <= math.ceil(frames * 1000 / rate), "caption outside narration timeline")
        previous = end


def verify(root, packet, episode=None):
    formal(packet)
    need(packet["kind"] == "gain_comparison_v1", "wrong packet type")
    accepted = read(evidence(root, packet["acceptance"]))
    post = read(evidence(root, packet["postprocess_record"]))
    source, output = post["source"], post["output"]
    refs = [source, output, packet["script"], packet["captions"], packet["acceptance"],
            packet["postprocess_record"], accepted["evidence"]]
    src, out, script, captions, _, _, receipt = [evidence(root, ref) for ref in refs]
    need(len({src, out, script, captions, receipt}) == 5, "independent source and evidence files required")
    listen_methods = (
        "continuous_playback", "normal_speed_continuous_listening",
        "frame_and_audio_inspection", "separated_av_inspection", "segmented_av_inspection",
        "local_audio_inspection", "separated_audio_inspection",
        "local_audio_review", "digital_audio_inspection",
    )
    method = accepted.get("method")
    speed = accepted.get("playback_speed")
    if method == "continuous_playback":
        speed_ok = type(speed) in (int, float) and speed == 1
    else:
        speed_ok = speed is None or (type(speed) in (int, float) and math.isfinite(speed) and speed > 0)
    need(accepted["kind"] == "accepted_narration_v1" and accepted["status"] == "previously_accepted"
         and accepted["audio"] == source and accepted["script"] == packet["script"]
         and accepted["captions"] == packet["captions"] and accepted["heard"] is True
         and accepted["caption_sync_checked"] is True and method in listen_methods
         and speed_ok
         and accepted["blockers"] == [] and accepted["revoked"] is False
         and receipt.stat().st_size and script.stat().st_size and captions.stat().st_size,
         "missing or stale original acceptance, script, captions or listening")
    for key in ("reference", "reviewer", "reviewed_at", "pronunciation", "phrasing"):
        note(accepted[key], key)
    need(packet["caption_recheck"]["output_sha256"] == output["sha256"] and
         packet["caption_recheck"]["captions_sha256"] == packet["captions"]["sha256"]
         and packet["caption_recheck"]["sync_checked"] is True, "recheck actual caption timing")
    note(packet["caption_recheck"]["observation"], "caption timing")
    if episode is not None:
        n = episode["narration"]
        need(episode["design"]["production_route"] != "google_flow"
             and n["postprocess_record"] == packet["postprocess_record"]
             and n["audio_sha256"] == output["sha256"]
             and n["script_file"] == packet["script"]["file"] and n["script_sha256"] == packet["script"]["sha256"]
             and episode["deliverables"]["captions"] == packet["captions"]["file"], "episode inputs differ")
    _, target, ceiling, rate, profile = master.read_preset(master.DEFAULT_PROFILE)
    step, = post["steps"]
    params = step["parameters"]
    gain = params["gain_db"]
    need(type(post["schema_version"]) is int and post["schema_version"] == 1 and post["kind"] == "whole_narration_master"
         and post["status"] == "processed" and post["mode"] == params["processing_mode"] == "whole_track_linear_gain"
         and post["profile_sha256"] == profile and type(gain) in (int, float) and math.isfinite(gain)
         and gain == post["gain"]["applied_gain_db"] and type(params["speed_factor"]) in (int, float)
         and params["speed_factor"] == 1 and type(params["pitch_shift_semitones"]) in (int, float)
         and params["pitch_shift_semitones"] == 0 and params["per_shot_normalization"] is False
         and params["dynamic_compression"] is False and params["channels"] == "preserve"
         and params["output_sample_rate_hz"] == rate and params["codec"] == "pcm_f32le",
         "only the current single constant gain recipe qualifies")
    ffmpeg = master.find_tool(None, "ffmpeg")
    probe = master.find_tool(None, "ffprobe", ffmpeg)
    for path in (src, out):
        with path.open("rb") as handle:
            header = handle.read(12)
        need(header[:4] in (b"RIFF", b"RF64") and header[8:] == b"WAVE", "PCM WAV only")
    a, b = (master.probe(p, probe) for p in (src, out))
    need(a["codec"] in ("pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_f32le")
         and b["codec"] == "pcm_f32le" and a["sample_rate_hz"] == rate
         and a["channels"] in (1, 2)
         and all(a[k] == b[k] for k in ("sample_rate_hz", "channels", "duration_seconds"))
         and (a["channel_layout"] or {1: "mono", 2: "stereo"}[a["channels"]]) ==
             (b["channel_layout"] or {1: "mono", 2: "stereo"}[b["channels"]]),
         "resampling, layout or duration change requires fresh listening")
    raw = pcm(out, ffmpeg)
    frames = len(raw) / (4 * b["channels"])
    need(frames.is_integer() and frames == round(rate * a["duration_seconds"])
         and accepted["sample_frames"] == frames and accepted["sample_rate_hz"] == rate
         and accepted["ranges_samples"] == [[0, frames]]
         and raw == pcm(src, ffmpeg, gain), "sample mismatch or incomplete accepted range")
    caption_bounds(captions, int(frames), rate)
    before, after = (master.measure(path, ffmpeg, target, ceiling) for path in (src, out))
    need(after["true_peak_dbtp"] <= ceiling and abs(after["i_lufs"] - target) <= 1
         and before == post["measured_before"] and after == post["measured_after"],
         "remeasured peak or loudness outside the carry-over envelope")
    for ref in refs:
        evidence(root, ref)
    return dict(kind="gain_comparison_only", sample_frames=int(frames), channels=b["channels"],
                before=before, after=after, output_sha256=output["sha256"],
                reusable=["pronunciation", "phrasing"], listening_approval=False,
                still_required=["mix", "joins", "final_audio_inspection", "final_dual_review"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.packet.resolve().parent, read(args.packet)), indent=2))
    except INVALID + (RuntimeError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
