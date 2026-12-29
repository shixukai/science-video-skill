"""Read-only native Blender provenance. No job execution or visual approval."""
import ast
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
import re
import subprocess

import blender_batch as batch
import colab_cli
import visual_gate
from media_rates import parse_rate
from model_source_guard import native_source, procedural_source, scene_file
from origin_guard import model_evidence
from scene_context_guard import MODEL_KINDS, concrete, ids, obj, seq


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _sha(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def _reuse(data):
    # Even an empty or malformed declaration must go through the reuse gate.
    return "native_scene_reuse" in obj(data.get("design"))


def _positive(value):
    return type(value) is int and value > 0


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


class _Inputs:
    """Resolve references below their record, recording canonical episode-relative paths."""
    def __init__(self, checks):
        self.checks = checks
        self.root = checks.root
        self.files = {}

    def local(self, path):
        path = Path(path)
        _require(path.is_absolute() and path.is_relative_to(self.root) and ".." not in path.parts
                 and ":" not in str(path.relative_to(self.root)),
                 "native input outside episode")
        path = path.resolve(strict=True)
        _require(path.is_relative_to(self.root), "native input resolves outside episode")
        return path

    def bind(self, path, expected=None):
        path = self.local(path)
        name = path.relative_to(self.root).as_posix()
        _require(path.is_file(), "missing native file " + name)
        actual = batch.file_hash(path)
        _require((expected is None or expected == actual) and self.files.setdefault(name, actual) == actual,
                 "native input hash changed: " + name)
        return path

    def ref(self, ref, parent=None, *, allow_absolute=False):
        name, digest = ref["file"], ref["sha256"]
        _require(concrete(name) and _sha(digest) and "\0" not in name,
                 "expected native file reference and SHA-256")
        if allow_absolute and Path(name).is_absolute():
            return self.bind(name, digest)
        _require(not PureWindowsPath(name).anchor and ":" not in name and ".." not in PureWindowsPath(name).parts,
                 "unsafe native file reference")
        base = parent or self.root
        path = self.local(base / name)
        _require(path.is_relative_to(base), "native reference escapes its record directory")
        return self.bind(path, digest)


def _model(inputs, asset_id):
    matches = [a for a in seq(inputs.checks.data.get("assets")) if obj(a).get("id") == asset_id]
    _require(len(matches) == 1 and matches[0].get("kind") in MODEL_KINDS,
             "native source needs one matching episode model")
    asset = matches[0]
    path = inputs.ref(asset)
    for ref, _ in model_evidence(asset):
        inputs.ref(ref)
    if scene_file(asset):
        for key in ("entrypoint", "design"):
            inputs.ref(asset["origin"][key])
        valid = procedural_source(inputs.checks, asset, planning=False)
    else:
        valid = native_source(inputs.checks, asset, planning=False)
    _require(valid, "native model or evaluated geometry is missing, invalid or stale")
    return path


def _coverage(first, last, rate, used):
    _require(type(first) is int and type(last) is int and 0 <= first < last
             and first <= min(used) <= max(used) <= last,
             "native animation must cover all requested frames, including retime neighbours")
    # Native timing is checked against the renderer and its output. The
    # explicit per-frame mapping can retime it to a different edit rate.
    _require(_number(rate) and rate > 0, "invalid native frame rate")


def _dimensions(inputs, render, phase):
    if phase == "roughcut":
        _require(_positive(render["width"]) and _positive(render["height"]), "invalid roughcut dimensions")
        return
    from stage_checks import validate_output_dimensions
    checks = inputs.checks
    before = len(checks.errors)
    validate_output_dimensions(checks.data, render, checks.need, phase + " native render")
    if len(checks.errors) != before:
        raise ValueError(" | ".join(checks.errors[before:]))


def _review(inputs, digest, blend, asset_id):
    """Bind the historical render to the actual approved packet and frozen G1 scene.

    Stage gates separately reassess the complete visual review under current rules.
    Rechecking a previous file binding here must never confer a fresh approval.
    """
    data = inputs.checks.data
    refs = [r for r in seq(obj(data.get("execution")).get("visual_reviews"))
            if obj(r).get("sha256") == digest]
    _require(_sha(digest) and len(refs) == 1, "native render needs its exact episode visual review")
    review_path = inputs.ref(refs[0])
    root = review_path.parent
    packet = visual_gate.read_formal(review_path)
    plan_path = inputs.ref(packet["plan"], root)
    base = plan_path.parent
    plan = visual_gate.read_formal(plan_path)
    plan_blend = inputs.ref(plan["blend"], base)
    _require(plan_blend == blend or batch.file_hash(plan_blend) == batch.file_hash(blend),
             "native review refers to a different packed blend")
    frozen_path = inputs.ref(plan["g1_episode"], base)
    frozen = visual_gate.read_formal(frozen_path)
    g1 = visual_gate.read_formal(inputs.ref(plan["g1_receipt"], base))
    visual_gate._passed_g1(g1, plan)
    _require(concrete(data.get("episode_id"))
             and packet["producer"] == data["brief"]["roles"]["producer"]
             and ids(packet["shot_ids"]) and set(packet["shot_ids"]) == {s["id"] for s in frozen["shots"]}
             and any(asset_id in seq(s.get("asset_ids")) for s in frozen["shots"]),
             "native review does not cover this episode and scene")
    if _reuse(data):
        from native_scene_reuse import require_packet
        require_packet(data, inputs.root, frozen, digest, asset_id)
    else:
        _require(visual_gate.scene_identity(frozen) == visual_gate.scene_identity(data),
                 "native review does not cover this episode and scene")
    planned, = [a for a in frozen["assets"] if a["id"] == asset_id]
    # G1 may precede the packed asset. An existing frozen hash must agree.
    _require(planned["kind"] in MODEL_KINDS
             and (not planned.get("sha256") or planned["sha256"] == batch.file_hash(blend)
                  or inputs.ref(planned, frozen_path.parent) == blend),
             "packed scene changed since the reviewed G1 model")
    visual_gate.independent(packet, frozen)
    audit = visual_gate.read_formal(inputs.ref(plan["audit"], base))
    visual_gate.audit_contract(audit)
    _require(audit.get("passed") is True and audit.get("blocking_issues") == []
             and audit.get("profile") == colab_cli.MODELING_PROFILE_HIGH_POLY
             and audit["blend"]["sha256"] == plan["blend"]["sha256"], "missing passing review blend audit")
    visual_gate.verify_approval(root, packet, bind=inputs.ref)
    for field in ("engineering", "look"):
        inputs.ref(plan[field], base)
    inputs.ref(packet["cover"], root)
    visual_gate.read_formal(inputs.ref(packet["cover_report"], root))
    visual_gate.host_targets(plan, audit, frozen)
    host_path = inputs.ref(packet["host_review"], root)
    host = visual_gate.read_formal(host_path)
    visual_gate.formal(host, packet, plan, frozen)
    visual_gate.independent(host, frozen)
    import host_reference
    host_reference.check(base, plan, frozen, host_review=host, bind=inputs.ref,
                         legacy=visual_gate.is_legacy_g1(base, plan))
    _require(inputs.ref(host["plan"], host_path.parent) == plan_path, "opening belongs to another plan")
    frames = visual_gate.still_exports(visual_gate.read_formal(inputs.ref(packet["stills"], root)),
                                       plan, packet["plan"]["sha256"], packet["host_review"]["sha256"])
    opening = visual_gate.still_exports(visual_gate.read_formal(inputs.ref(host["stills"], host_path.parent)),
                                        plan, packet["plan"]["sha256"], None)
    inputs.ref(host["frame"], host_path.parent)
    seen = set()
    for frame in packet["frames"]:
        inputs.ref(frame, root)
        expected = opening if frame["role"] == "host" else frames
        _require(frame["sha256"] in expected.values(), "review still was not rendered from this blend")
        seen.add(frame["sha256"])
    _require(len(seen) == len(packet["frames"]) in (3, 4) and host["frame"]["sha256"] in seen
             and host["frame"]["sha256"] in opening.values()
             and {"host", "result", "mechanism"} <= {r["role"] for r in packet["frames"]},
             "incomplete or repeated review stills")


def _driver(receipt, source):
    """Rebuild the temporary CLI script as bytes only. Never read or run its recorded path."""
    job, script = receipt["blender_render"], receipt["script"]
    kwargs = {key: job[key] for key in (
        "frame_start", "frame_end", "width", "height", "fps", "samples", "adaptive_threshold",
        "modeling_profile", "min_scene_triangles", "strict_modeling_audit", "shards")}
    if "adaptive_min_samples" in job:
        _require(type(job["adaptive_min_samples"]) is int
                 and 0 <= job["adaptive_min_samples"] <= job["samples"],
                 "invalid adaptive_min_samples setting")
        kwargs["adaptive_min_samples"] = job["adaptive_min_samples"]
    kwargs.update(remote_blend=receipt["uploads"][0]["remote"], remote_mp4=receipt["downloads"][0]["remote"],
                  remote_meta=receipt["downloads"][1]["remote"], backend=job["selected_backend"],
                  blender_url=source.get("blender_url", colab_cli.DEFAULT_BLENDER_LINUX_URL))
    fields = {"driver_version", "crf", "strict_heuristics"}
    versioned = bool(fields.intersection(job))
    limits = receipt["remote_blender_meta"]["industrial_modeling_audit"]["thresholds"]
    if versioned:
        _require(fields <= job.keys() and job["driver_version"] == colab_cli.SEQUENCE_DRIVER_VERSION
                 and type(job["crf"]) is int and 0 <= job["crf"] <= 51
                 and type(job["strict_heuristics"]) is bool
                 and limits.get("strict_heuristics") is job["strict_heuristics"],
                 "incomplete or inconsistent Blender driver settings")
    _require(_positive(script["bytes"]) and _sha(script["sha256"]), "invalid driver fingerprint")
    modes = (job["strict_heuristics"],) if versioned else (False, True)
    crfs = (job["crf"],) if versioned else tuple(dict.fromkeys((14, 15, *range(52))))
    for strict in modes:
        if "strict_heuristics" in limits and limits["strict_heuristics"] is not strict:
            continue
        code = colab_cli._build_remote_blender_driver(**kwargs, crf=15, strict_heuristics=strict)
        line = code.splitlines()[3]
        _require(line.startswith("CFG = json.loads(") and line.endswith(")"), "unknown driver configuration")
        config = line[len("CFG = json.loads("):-1]
        base = code.replace(line, "CFG = json.loads(__CFG__)", 1)
        cfg = json.loads(json.loads(config))

        def matches(template):
            for crf in crfs:
                cfg["crf"] = crf
                encoded = json.dumps(json.dumps(cfg, ensure_ascii=False))
                code = template.replace("__CFG__", encoded, 1)
                for text in (code, code.replace("\n", "\r\n")):
                    raw = text.encode("utf-8")
                    if len(raw) == script["bytes"] and hashlib.sha256(raw).hexdigest() == script["sha256"]:
                        return True
            return False

        if matches(base):
            return
        if versioned:
            continue
        # Only pinned historical source deltas, never receipt-supplied code or a script path.
        history = visual_gate.read_formal(Path(__file__).resolve().parents[1] / "config/legacy-driver-deltas.json")
        if hashlib.sha256(base.encode()).hexdigest() != history["base_sha256"]:
            continue
        chunks = re.split(r'(?<=\n)|(?<=\\n)', base)
        for tag in ("metro-2.6.2", "git-3a12dfb"):
            if tag == "git-3a12dfb" and (strict or "strict_heuristics" in limits):
                continue
            row = history[tag]
            template = "".join(x if isinstance(x, str) else "".join(chunks[x[0]:x[1]])
                               for x in row["delta"])
            if hashlib.sha256(template.encode()).hexdigest() == row["template_sha256"] and matches(template):
                return
    raise ValueError("Colab script hash does not match the Blender sequence driver and settings")


def _probe(video, job, count):
    # Force the local MP4 demuxer. A renamed still, external playlist, truncated
    # bitstream or a header advertising extra frames is not a native sequence.
    fields = ("codec_name,width,height,nb_frames,r_frame_rate,avg_frame_rate,"
              "pix_fmt,color_space,color_primaries,color_transfer,color_range")
    proc = subprocess.run(["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "mov",
                           "-show_entries", "stream=" + fields, "-of", "json", str(video)],
                          capture_output=True, stdin=subprocess.DEVNULL, timeout=180)
    _require(proc.returncode == 0 and not proc.stderr.strip(), "Colab MP4 cannot be decoded cleanly")
    stream, = json.loads(proc.stdout)["streams"]
    _require(stream["codec_name"] == "h264" and stream["pix_fmt"] == "yuv420p"
             and stream["color_range"] == "tv"
             and all(stream[k] == "bt709" for k in ("color_space", "color_primaries", "color_transfer"))
             and all(stream[k] == job[k] for k in ("width", "height"))
             and all(parse_rate(stream[k]) == job["fps"] for k in ("avg_frame_rate", "r_frame_rate"))
             and stream["nb_frames"] == str(count),
             "Colab decoded video conflicts with native frame count, dimensions, rate or encoding")
    # One full decode for both coverage and the all-identical-still screen.
    # CRCs only compare decoded frames. Receipt and file identities use SHA-256.
    proc = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-threads", "2",
                           "-protocol_whitelist", "file", "-f", "mov", "-i", str(video), "-map", "0:v:0",
                           "-fps_mode", "passthrough", "-threads", "1", "-f", "framehash", "-hash", "crc32", "pipe:1"],
                          capture_output=True, timeout=300)
    hashes = [row.rsplit(b",", 1)[-1].strip() for row in proc.stdout.splitlines() if row.startswith(b"0,")]
    _require(proc.returncode == 0 and not proc.stderr.strip() and len(hashes) == count,
             "incomplete Colab decode or unexpected native frame count")
    _require(len(set(hashes)) > 1, "a repeated still is not a native sequence")


def _remote_settings(job, meta, count, phase):
    keys = ("fps", "width", "height", "samples", "shards")
    _require(all(_positive(job[k]) for k in keys)
             and type(job["proxy_mode"]) is bool and (phase == "roughcut" or not job["proxy_mode"])
             and (min(job["width"], job["height"]) >= 1080 or job["proxy_mode"])
             and job["selected_backend"] in ("CUDA", "OPTIX")
             and job["modeling_profile"] == colab_cli.MODELING_PROFILE_HIGH_POLY
             and job["denoising_input_passes"] == colab_cli.DEFAULT_DENOISING_INPUT_PASSES
             and job["strict_modeling_audit"] is True
             and type(job["min_scene_triangles"]) is int and job["min_scene_triangles"] >= 0
             and _number(job["adaptive_threshold"]) and 0 < job["adaptive_threshold"] < 1,
             "invalid or proxy Colab render settings")
    if "adaptive_min_samples" in job:
        _require(type(job["adaptive_min_samples"]) is int
                 and 0 <= job["adaptive_min_samples"] <= job["samples"]
                 and meta.get("adaptive_min_samples") == job["adaptive_min_samples"],
                 "remote Blender metadata differs from adaptive_min_samples request")
    shared = ("frame_start", "frame_end", "fps", "width", "height", "samples", "adaptive_threshold",
              "modeling_profile", "denoising_input_passes")
    _require(all(type(job[k]) is type(meta[k]) and job[k] == meta[k] for k in shared)
             and meta["requested_backend"] == job["selected_backend"]
             and _positive(meta["shards"]) and meta["shards"] == min(count, job["shards"])
             and _positive(meta["total_frames"]) and meta["total_frames"] == count
             and concrete(meta["gpu"]) and meta["blender_version"].startswith("Blender "),
             "remote Blender metadata differs from the Colab request")
    audit = meta["industrial_modeling_audit"]
    visual_gate.audit_contract(audit, local=False)
    summary, limits = audit["summary"], audit["thresholds"]
    camera = summary["camera_staging"]
    warnings = audit["warnings"]
    _require(isinstance(warnings, list)
             and all(w["severity"] == "warning" and concrete(w["code"]) for w in warnings)
             and audit["strict_passed"] is (not warnings)
             and audit["profile"] == job["modeling_profile"]
             and audit["passed"] is True and audit["blocking_issues"] == []
             and limits["require_packed"] is True and limits["shards"] == meta["shards"]
             and limits["min_scene_triangles"] == job["min_scene_triangles"]
             and _positive(summary["mesh_object_count"]) and _positive(summary["evaluated_triangle_count"])
             and (summary["evaluated_triangle_count"] >= job["min_scene_triangles"]
                  or any(w["code"] == "low_poly_scene" for w in warnings))
             and not (meta["shards"] > 1 and summary.get("has_active_rigidbody_world"))
             and summary["unpacked_external_image_count"] == summary["missing_library_count"] == 0
             and summary["frame"] == job["frame_start"] and camera["fps"] == job["fps"]
             and camera["frame_start"] <= job["frame_start"] <= job["frame_end"] <= camera["frame_end"],
             "missing or inconsistent packed Blender scene audit")


def _transfers(receipt, session):
    """Cross-check transfer endpoints, including the wrapper's ephemeral files."""
    node, times = receipt["compute_node"], receipt["timings_s"]
    script = receipt["script"]
    upload, = receipt["uploads"]
    movie, sidecar = receipt["downloads"]

    def host(row):
        # WSL plans use a mount name. Temporary paths are text only and must
        # never be opened or resolved against the current machine.
        raw = row["local"]
        if node["transport"] == "wsl":
            path = PureWindowsPath(raw)
            _require(path.is_absolute() and re.fullmatch("[a-zA-Z]:", path.drive), "invalid WSL endpoint")
            return "/mnt/" + path.drive[0].lower() + path.as_posix()[2:]
        return raw

    expected = [["upload", "-s", session, host(upload), upload["remote"]],
                ["exec", "-s", session, "--timeout", "0", "-f", host(script)],
                ["download", "-s", session, movie["remote"], host(movie)],
                ["download", "-s", session, sidecar["remote"], host(sidecar)]]

    def matches(row, args):
        if not isinstance(row, list) or len(row) <= len(args):
            return False
        actual = row[-len(args):]
        if node["transport"] == "native":
            # Native Windows filenames may differ in case. Remote Colab
            # filenames, session IDs and command flags are always exact.
            local = -2 if args[0] == "upload" else -1
            if Path(actual[local]) == Path(args[local]):
                actual[local] = args[local]
        return actual == args

    start = 0 if node["reuse_session"] else 1
    commands = receipt["planned_commands"][start:start + len(expected)]
    _require(PureWindowsPath(script["local"]).name == f"{session}_driver.py"
             and PureWindowsPath(sidecar["local"]).name == f"{session}_meta.json"
             and len(commands) == len(expected)
             and all(matches(row, args) for row, args in zip(commands, expected))
             and all(_number(times[k]) and times[k] >= 0 for k in ("upload", "execute", "download", "total")),
             "Colab commands do not bind this upload, driver and completed downloads")
    meta = receipt["remote_blender_meta"]
    # The CLI only retains the end of stdout. The remote driver prints these
    # two values last, after the (potentially much larger) scene audit.
    tail = json.dumps({k: meta[k] for k in ("mp4_bytes", "remote_elapsed_s")})[1:]
    _require(_number(meta["remote_elapsed_s"]) and meta["remote_elapsed_s"] > 0
             and tail in receipt["exec_stdout_tail"],
             "Colab execution output differs from the downloaded render metadata")


def _colab(inputs, source, model, phase, used):
    receipt = visual_gate.read_formal(inputs.ref(source["receipt"]))
    video = inputs.ref(source["media"])
    node = receipt["compute_node"]
    _require(type(receipt["schema_version"]) is int and receipt["schema_version"] == 1
             and receipt["source_id"] == colab_cli.SOURCE_ID and receipt["usage_mode"] == "runtime"
             and receipt["status"] == "completed" and receipt["review_status"] == "complete_unreviewed"
             and receipt["dry_run"] is False and type(receipt["exec_returncode"]) is int
             and receipt["exec_returncode"] == 0 and receipt["error"] is None
             and node["selected"] == "colab_cli" and node["access_mode"] == "google_colab_cli"
             and node["requested_gpu"] in colab_cli.SUPPORTED_GPUS and node["transport"] in ("native", "wsl"),
             "a successful live Colab Blender render receipt is required")
    session = colab_cli.validate_session_name(node["session"])
    job, meta = receipt["blender_render"], receipt["remote_blender_meta"]
    if _reuse(inputs.checks.data):
        _require(job.get("visual_review_sha256") == source["visual_review_sha256"],
                 "Colab receipt and source disagree on visual_review_sha256")
    first, last = job["frame_start"], job["frame_end"]
    _coverage(first, last, job["fps"], used)
    _dimensions(inputs, job, phase)
    count = last - first + 1
    _remote_settings(job, meta, count, phase)
    upload, = receipt["uploads"]
    movie, sidecar = receipt["downloads"]
    _require(model.suffix.lower() == ".blend" and inputs.local(job["blend"]) == model and _sha(upload["sha256"])
             and inputs.bind(upload["local"], upload["sha256"]) == model
             and upload["remote"].startswith("/content/")
             and Path(upload["remote"].removeprefix("/content/")) == Path(model.name)
             and upload["bytes"] == model.stat().st_size
             and receipt["total_upload_bytes"] == upload["bytes"] + receipt["script"]["bytes"],
             "Colab upload does not match this episode's packed blend")
    _require(video.suffix.lower() == ".mp4" and inputs.local(movie["local"]) == video
             and movie["sha256"] == source["media"]["sha256"]
             and movie["remote"] == f"/content/{session}_render.mp4"
             and movie["bytes"] == video.stat().st_size == meta["mp4_bytes"]
             and receipt["total_download_bytes"] == movie["bytes"] + sidecar["bytes"],
             "Colab download does not match the original native movie")
    # The wrapper deletes the remote metadata file's local temporary copy.
    # Its exact downloaded bytes survive in the receipt as an ordered object.
    raw = json.dumps(meta, indent=2, allow_nan=False).encode("utf-8")
    _require(sidecar["remote"] == f"/content/{session}_meta.json" and len(raw) == sidecar["bytes"]
             and hashlib.sha256(raw).hexdigest() == sidecar["sha256"],
             "downloaded Colab metadata hash mismatch")
    _transfers(receipt, session)
    _driver(receipt, source)
    _review(inputs, job["visual_review_sha256"], model, source["asset_id"])
    _probe(video, job, count)
    return dict(video=video, first=first, last=last, images={}, fps=float(job["fps"]))


def _actual_settings(render, actual):
    expected = dict(engine=render["engine"], width=render["width"], height=render["height"], fps=render["fps"],
                    fps_base=render.get("fps_base", 1), format=render.get("format", "PNG"),
                    color_mode=render.get("color_mode", "RGBA"), **render.get("color_management", {}))
    if render["engine"] == "CYCLES":
        gpu = render["device"] == "GPU"
        expected.update(samples=render["samples"], device=render["device"],
                        persistent_data=render.get("persistent_data", True))
        cycles = dict(use_denoising=render.get("denoise", True), denoising_use_gpu=gpu)
        if "denoiser" in render or not gpu:
            cycles["denoiser"] = render.get("denoiser", "OPENIMAGEDENOISE")
        if "noise_threshold" in render:
            cycles.update(use_adaptive_sampling=True, adaptive_threshold=render["noise_threshold"])
        if "max_bounces" in render:
            cycles["max_bounces"] = render["max_bounces"]
        _match_fields(cycles, actual["cycles"])
        if gpu:
            device, = [d for d in actual["devices"] if d["use"]]
            _require(device["type"] == render["backend"] and device["name"] == render["device_name"]
                     and ("device_id" not in render or device["id"] == render["device_id"]),
                     "actual Blender GPU differs from prepared job")
    _match_fields(expected, actual)
    binding = actual["appearance_binding_check"]
    _require(concrete(actual["blender_version"]) and concrete(actual["blender_build_hash"])
             and binding["status"] == "bindings_checked" and binding["quality"] == "unreviewed"
             and all(_positive(binding[k]) for k in ("surface_objects", "materials", "bindings"))
             and _sha(binding["binding_sha256"]) and binding["binding_sha256"] != hashlib.sha256(b"").hexdigest(),
             "frame is missing actual Blender appearance bindings")


def _match_fields(expected, actual):
    for key, value in expected.items():
        seen = actual.get(key)
        if key in ("fps_base", "exposure", "gamma", "adaptive_threshold"):
            ok = _number(seen) and _number(value) and math.isclose(seen, value, rel_tol=1e-6)
        else:
            ok = type(seen) is type(value) and seen == value
        _require(ok, "actual frame settings differ from the Blender job: " + key)


def _driver_api(path):
    """Check the runner's scene adapter API without importing project code."""
    try:
        module = ast.parse(path.read_text(encoding="utf-8-sig"))
    except SyntaxError as exc:
        raise ValueError("invalid Blender scene driver") from exc
    names = set()
    for node in module.body:
        if isinstance(node, ast.FunctionDef):
            names.add(node.name)
        elif isinstance(node, ast.ImportFrom):
            names.update(alias.asname or alias.name for alias in node.names)
        elif isinstance(node, ast.Assign):
            names.update(target.id for target in node.targets if isinstance(target, ast.Name))
    _require({"build", "set_frame"} <= names, "missing Blender scene driver build or set_frame")


def _batch_paths(inputs, spec, model):
    output = inputs.local(spec["output_dir"])
    declared = spec["inputs"]
    # Path equality follows the host filesystem's case convention.
    paths = {Path(raw) for raw in declared}
    _require(len(paths) == len(declared), "ambiguous frozen Blender paths")
    for key in ("blend", "driver", "blender_executable", "resource_check", "repair_scope"):
        if spec.get(key):
            _require(Path(spec[key]) in paths, "missing frozen Blender input: " + key)
    for raw, digest in declared.items():
        path = Path(raw)
        _require(path.is_absolute() and _sha(digest), "invalid frozen Blender input")
        if path == Path(spec["blender_executable"]) and not path.is_relative_to(inputs.root):
            # A system Blender installation is the only external input. The
            # signed job carries this hash; batch.verify checks the real binary.
            _require(path.name.lower() in ("blender", "blender.exe") and not raw.startswith(("\\\\", "//"))
                     and path.resolve(strict=True) == path and path.is_file(),
                     "invalid pinned Blender executable")
            continue
        local = inputs.local(path)
        _require(local == path and local.is_file() and not local.is_relative_to(output),
                 "unsafe or redirected Blender input")
        name = local.relative_to(inputs.root).as_posix()
        _require(inputs.files.setdefault(name, digest) == digest, "conflicting Blender input hashes")
    if spec.get("blend"):
        _require(model.suffix.lower() == ".blend" and inputs.local(spec["blend"]) == model,
                 "Blender job does not render this episode's scene")
    else:
        driver = inputs.local(spec["driver"])
        _require(driver.suffix.lower() == ".py" and model in paths,
                 "Blender driver does not bind this episode's model")
        _driver_api(driver)
    return output


def _completion(inputs, job, output):
    owner = visual_gate.read_formal(inputs.bind(output / "job.json"))
    state_path = inputs.bind(output / "state.json")
    state = visual_gate.read_formal(state_path)
    _require(owner == job and state["kind"] == "blender_sequence_attempt"
             and state["signature"] == job["signature"] and state["status"] == "complete_unreviewed"
             and state["valid_frames"] == len(job["spec"]["frames"])
             and concrete(state["finished_at"]), "Blender output ownership or completed state mismatch")
    _require(isinstance(state["selected_frames"], list), "invalid completed frame selection")
    selected = batch.parse_frames(state["selected_frames"])
    _require(set(selected).issubset(job["spec"]["frames"])
             and all(type(state[k]) is int and state[k] >= 0 for k in ("reused_frames", "rendered_frames"))
             and state["reused_frames"] + state["rendered_frames"] == len(selected),
             "invalid completed Blender attempt counts")
    # A resumed job's last selection can be a subset, even all reuses.
    attempts = inputs.local(output / "attempts")
    mirrored = False
    for candidate in attempts.glob("*.json"):
        attempt = visual_gate.read_formal(inputs.bind(candidate))
        _require(attempt.get("status") != "inputs_changed", "Blender inputs changed during execution")
        if attempt == state:
            mirrored = True
    _require(mirrored, "missing completed Blender attempt receipt")


def _batch(inputs, source, model, phase, used):
    job = visual_gate.read_formal(inputs.ref(source["job"]))
    spec = job["spec"]
    _require(job["kind"] == "blender_sequence_job" and batch.digest(spec) == job["signature"]
             and _sha(spec["executor_sha256"]) and type(spec["schema_version"]) is int,
             "invalid frozen Blender job signature")
    _require(spec["purpose"] == "appearance" and spec["render"]["engine"] in ("CYCLES", "BLENDER_EEVEE_NEXT"),
             "only Blender appearance renders may enter review")
    _require(isinstance(spec["frames"], list), "expected frozen native frame numbers")
    frames = batch.validate_spec(spec)
    _require(frames == spec["frames"] and len(frames) == frames[-1] - frames[0] + 1,
             "sparse Blender stills cannot establish a continuous native sequence")
    render = spec["render"]
    rate = render["fps"] / render.get("fps_base", 1)
    _coverage(frames[0], frames[-1], rate, used)
    _dimensions(inputs, render, phase)
    output = _batch_paths(inputs, spec, model)
    if _reuse(inputs.checks.data):
        # Only the baked path checked above opens the approved scene directly.
        # A driver can list it as an input while building a different scene.
        _require(spec.get("blend"), "native scene reuse needs a batch rendering the reviewed blend directly")
        _review(inputs, source["visual_review_sha256"], model, source["asset_id"])
    _completion(inputs, job, output)
    images, hashes = {}, set()
    for frame in sorted(used):
        image, record = batch.frame_paths(output, frame, spec)
        receipt = visual_gate.read_formal(inputs.bind(record))
        _require(receipt["signature"] == job["signature"] and type(receipt["frame"]) is int
                 and receipt["frame"] == frame and _sha(receipt["sha256"]) and concrete(receipt["completed_at"]),
                 f"mismatched Blender receipt for native frame {frame}")
        if "validation" in receipt or "migration" not in source:
            validation = receipt["validation"]
            _require(validation["sha256"] == receipt["sha256"] and _sha(validation["context_sha256"])
                     and concrete(validation["validated_at"]), f"invalid Blender decode receipt for frame {frame}")
        _actual_settings(render, receipt["actual_render"])
        images[frame] = inputs.bind(image, receipt["sha256"])
        hashes.add(receipt["sha256"])
        # Validate actual pixels even if a hand-edited cache claims a decode.
        batch.check_image(images[frame], render)
    _require(len(used) == 1 or len(hashes) > 1, "a repeated still is not a native sequence")
    if "migration" in source:
        migration_path = inputs.ref(source["migration"])
        migration = visual_gate.read_formal(migration_path)
        for key in ("prior_lock", "current_lock"):
            inputs.ref(migration[key], migration_path.parent, allow_absolute=True)
        cache = output / "frame-validation-cache.json"
        if cache.is_symlink() or cache.exists():
            inputs.local(cache)
        batch.verify_completed_reuse(job, migration_path, source["migration"]["sha256"], sorted(used))
    else:
        batch.verify(job)
    return dict(video=None, first=frames[0], last=frames[-1], images=images, fps=rate)


def load_source(checks, source, *, phase, fps, used_frames):
    """Return a checked native source or raise ValueError, without starting any renderer."""
    try:
        visual_gate.formal(source)
        before = len(checks.errors)
        _require(concrete(source["id"]) and concrete(source["asset_id"]), "missing native source or asset ID")
        _require(isinstance(used_frames, (set, frozenset)) and used_frames
                 and all(type(n) is int and n >= 0 for n in used_frames)
                 and _number(fps) and fps > 0, "expected nonnegative native frames and positive timeline fps")
        loader = {"colab_blender": _colab, "blender_batch": _batch}.get(source["kind"])
        _require(loader is not None, "unsupported native Blender source")
        reuse = _reuse(checks.data)
        if reuse:
            _require(_sha(source.get("visual_review_sha256")), "native scene reuse requires source.visual_review_sha256")
        inputs = _Inputs(checks)
        model = _model(inputs, source["asset_id"])
        result = loader(inputs, source, model, phase, used_frames)
        if len(checks.errors) != before:
            raise ValueError(" | ".join(checks.errors[before:]))
        if reuse:
            result["visual_review_sha256"] = source["visual_review_sha256"]
        return dict(result, asset_id=source["asset_id"], input_files=inputs.files)
    except (OSError, KeyError, IndexError, AttributeError, TypeError, ArithmeticError, RuntimeError,
            ImportError, subprocess.SubprocessError) as exc:
        raise ValueError(f"invalid native Blender evidence: {exc}") from exc
