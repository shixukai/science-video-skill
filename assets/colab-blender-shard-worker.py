#!/usr/bin/env python3
"""Colab GPU shard worker for headless Blender Cycles animation (proven on the 20261210 pin-tumbler film).

Upload this file with `scripts/colab_cli.py run-ephemeral --script <this file>` together with a packed
`.blend`, one shard per runtime. It renders an inclusive frame range to JPEG on the VM, verifies the frame
count, encodes a compact Rec.709 CFR MP4 and leaves only that MP4 for download.

Environment (`--env KEY=VALUE`):
  SHARD_ID        label used in logs (default "1")
  START_FRAME     first frame, inclusive (required)
  END_FRAME       last frame, inclusive (required)
  BLEND_PATH      remote packed .blend (default /content/scene.blend)
  OUT_MP4         remote encoded shard (default /content/shard.mp4)
  SAMPLES         Cycles samples (default 28; adaptive sampling + GPU denoise keeps this clean)
  RES_X / RES_Y   output size (default 1920 x 1080; use 1080 x 1920 for a native 9:16 pass)
  CAMERA_SUFFIX   optional, e.g. "_9x16": each timeline-marker camera "Cam_X" is swapped for "Cam_X_9x16"
  FPS             encode frame rate (default 30)
  MAXRATE_K       encode maxrate in kbit/s (default 3800; keeps ~320 frames near 5-6 MB for reliable download)

Lessons encoded here (each one cost a failed Colab run):
  * Blender stdout goes to a log file; streaming per-sample progress wedges the Colab exec WebSocket.
  * Ray tracing uses OPTIX when present, but denoising uses OpenImageDenoise on the GPU. The OptiX denoiser
    failed to initialise on Colab T4 drivers and the CPU OIDN default stalled 2-vCPU runtimes past timeouts.
  * Frames are JPEG q96, never raw PNG directories; only the encoded MP4 crosses the wire.
  * One shard per runtime (~320 frames ~ 25 min on T4); at most two concurrent runtimes per account;
    if L4/A100 return HTTP 503, fall back to T4 instead of retrying the same accelerator.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

t0 = time.time()
SHARD_ID = os.environ.get("SHARD_ID", "1")
START_FRAME = int(os.environ["START_FRAME"])
END_FRAME = int(os.environ["END_FRAME"])
BLEND_PATH = os.environ.get("BLEND_PATH", "/content/scene.blend")
OUT_MP4 = Path(os.environ.get("OUT_MP4", "/content/shard.mp4"))
SAMPLES = int(os.environ.get("SAMPLES", "28"))
RES_X = int(os.environ.get("RES_X", "1920"))
RES_Y = int(os.environ.get("RES_Y", "1080"))
CAMERA_SUFFIX = os.environ.get("CAMERA_SUFFIX", "")
FPS = os.environ.get("FPS", "30")
MAXRATE_K = int(os.environ.get("MAXRATE_K", "3800"))
EXPECTED = END_FRAME - START_FRAME + 1
if EXPECTED <= 0:
    sys.exit("END_FRAME must be >= START_FRAME")

BLENDER_URL = "https://download.blender.org/release/Blender4.5/blender-4.5.10-linux-x64.tar.xz"
BLENDER_DIR = Path("/content/blender-4.5.10")
BLENDER_BIN = BLENDER_DIR / "blender"
FRAMES_DIR = Path("/content/shard_frames")
FRAMES_DIR.mkdir(parents=True, exist_ok=True)

gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                     capture_output=True, text=True, check=False).stdout.strip()
print(f"[shard {SHARD_ID}] GPU={gpu} frames={START_FRAME}..{END_FRAME} ({EXPECTED}f) {RES_X}x{RES_Y}", flush=True)

if not BLENDER_BIN.is_file():
    BLENDER_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.run(["curl", "-fsSL", BLENDER_URL, "-o", "/tmp/blender.tar.xz"], check=True)
    subprocess.run(["tar", "-xf", "/tmp/blender.tar.xz", "-C", str(BLENDER_DIR), "--strip-components=1"], check=True)
    Path("/tmp/blender.tar.xz").unlink(missing_ok=True)
    print(f"[shard {SHARD_ID}] Blender ready in {time.time() - t0:.1f}s", flush=True)

RENDER_PY = Path("/content/_shard_job.py")
RENDER_PY.write_text(f'''
import time
import bpy
from pathlib import Path

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "GPU"
scene.cycles.samples = {SAMPLES}
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.032
scene.cycles.adaptive_min_samples = 8
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
if hasattr(scene.cycles, "denoising_use_gpu"):
    scene.cycles.denoising_use_gpu = True
scene.cycles.sample_clamp_indirect = 6.0
if hasattr(scene.cycles, "use_light_tree"):
    scene.cycles.use_light_tree = True
scene.render.use_persistent_data = True
scene.render.resolution_x = {RES_X}
scene.render.resolution_y = {RES_Y}
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 96

prefs = bpy.context.preferences.addons["cycles"].preferences
selected = "CUDA"
for backend in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = backend
        prefs.get_devices()
        if [d for d in prefs.devices if d.type == backend]:
            for d in prefs.devices:
                d.use = (d.type == backend)
            selected = backend
            break
    except Exception as exc:
        print(f"[blender] {{backend}} skip: {{exc}}", flush=True)
print(f"[blender] backend={{selected}} + OIDN_GPU", flush=True)

suffix = "{CAMERA_SUFFIX}"
markers = sorted((m for m in scene.timeline_markers if m.camera), key=lambda m: m.frame)

def camera_for(frame):
    chosen = None
    for m in markers:
        if m.frame <= frame:
            chosen = m.camera
    if chosen is not None and suffix:
        alt = bpy.data.objects.get(chosen.name + suffix)
        if alt is None:
            raise RuntimeError("missing vertical camera " + chosen.name + suffix)
        chosen = alt
    return chosen

out = Path("/content/shard_frames")
t_r0 = time.time()
total = {END_FRAME} - {START_FRAME} + 1
for idx, f in enumerate(range({START_FRAME}, {END_FRAME} + 1), 1):
    scene.frame_set(f)
    cam = camera_for(f)
    if cam is not None:
        scene.camera = cam
    scene.render.filepath = str(out / f"frame_{{f:05d}}.jpg")
    bpy.ops.render.render(write_still=True)
    if idx in (1, total // 4, total // 2, (3 * total) // 4, total):
        el = time.time() - t_r0
        print(f"[blender] {{idx}}/{{total}} elapsed={{el:.1f}}s ({{el / idx:.2f}}s/f)", flush=True)
''', encoding="utf-8")

log_path = Path("/content/blender_shard.log")
with log_path.open("w", encoding="utf-8", errors="replace") as lf:
    proc = subprocess.run([str(BLENDER_BIN), "-b", BLEND_PATH, "-P", str(RENDER_PY)],
                          stdout=lf, stderr=subprocess.STDOUT, check=False)
log = log_path.read_text(encoding="utf-8", errors="replace")
for line in log.splitlines():
    if line.startswith("[blender]"):
        print(line, flush=True)
if proc.returncode != 0:
    print(log[-1500:], flush=True)
    sys.exit(proc.returncode)

frames = sorted(FRAMES_DIR.glob("frame_*.jpg"))
if len(frames) != EXPECTED:
    sys.exit(f"[shard {SHARD_ID}] expected {EXPECTED} frames, found {len(frames)}")

subprocess.run([
    "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
    "-framerate", FPS, "-start_number", str(START_FRAME), "-i", str(FRAMES_DIR / "frame_%05d.jpg"),
    "-frames:v", str(EXPECTED), "-c:v", "libx264", "-preset", "slow", "-crf", "16",
    "-maxrate", f"{MAXRATE_K}k", "-bufsize", f"{2 * MAXRATE_K}k", "-g", "30", "-bf", "2",
    "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
    "-movflags", "+faststart", str(OUT_MP4),
], check=True)
probe = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
                        "-show_entries", "stream=nb_read_frames,width,height", "-of", "csv=p=0", str(OUT_MP4)],
                       capture_output=True, text=True, check=True).stdout.strip()
print(f"[shard {SHARD_ID}] DONE {OUT_MP4} ({OUT_MP4.stat().st_size} bytes, probe={probe}) in {time.time() - t0:.1f}s",
      flush=True)
