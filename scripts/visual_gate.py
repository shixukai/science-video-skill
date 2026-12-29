"""Evidence gate for 3D look development. No algorithm certifies aesthetic quality."""
import argparse
import hashlib
import json
from pathlib import Path

from evidence_scope import experimental, formal, read_formal

MACRO_REVIEW_MM = 75.0  # cue to inspect the sampled frame, never a focal-length limit


def require(condition, why):
    if not condition:
        raise ValueError("visual gate: " + why)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    def unique(pairs):
        record = dict(pairs)
        require(len(record) == len(pairs), f"ambiguous evidence in {path.name}")
        return record

    value = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    require(isinstance(value, dict), f"expected JSON object in {path.name}")
    return value


def evidence(root, ref):
    name = ref["file"]
    path = (root / name).resolve()
    require(not Path(name).is_absolute() and path.is_relative_to(root) and path.is_file(),
            f"missing or unsafe evidence: {name}")
    require(digest(path) == ref["sha256"], f"stale evidence: {name}")
    return path


_PLACEHOLDER_NOTES = {
    "", "pending", "unknown", "approved", "placeholder", "pass", "passed", "ok",
    "tbd", "todo", "none", "n/a", "na", "无", "通过", "待审", "待验", "未验", "未审", "待定", "待补",
}


def note(value, label):
    require(isinstance(value, str), "specific observation required for " + label)
    cleaned = value.strip()
    require(len(cleaned) >= 2 and len(set(cleaned.casefold())) >= 2
            and cleaned.casefold() not in _PLACEHOLDER_NOTES,
            "specific observation required for " + label)
    return cleaned.casefold()


def picture(path, hd=False):
    from PIL import Image
    with Image.open(path) as im:
        require(getattr(im, "n_frames", 1) == 1 and not getattr(im, "is_animated", False),
                "single decoded frame required: " + path.name)
        im.load()
        if hd:
            require(im.format == "PNG" and im.size == (1920, 1080), "need full 1920x1080 PNG: " + path.name)
        gray = im.convert("L")
        lo, hi = gray.getextrema()
        require(hi - lo >= 12, "blank or nearly uniform: " + path.name)
        return hashlib.sha256(im.convert("RGB").tobytes()).hexdigest()


def g1_refresh_path(root, data, resources):
    """Name an additive check of the original G1 bytes under one exact ruleset."""
    scope = [data["g1_episode"], data["g1_receipt"], resources]
    key = hashlib.sha256(json.dumps(scope, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return root / ("g1-recheck-" + key + ".json")


def _passed_g1(receipt, data):
    import re
    formal(receipt)
    res = receipt.get("validation_resources")
    valid_res = (isinstance(res, dict) and bool(res)
                 and all(isinstance(k, str) and k.strip()
                         and isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v)
                         for k, v in res.items()))
    require(type(receipt.get("schema_version")) is int and type(receipt.get("exit_code")) is int
            and receipt.get("kind") == "local_check_receipt" and receipt.get("schema_version") == 1
            and receipt.get("stage") == "G1" and receipt.get("result") == "local_checks_pass"
            and receipt.get("exit_code") == 0 and receipt.get("errors") == []
            and receipt["episode"]["sha256"] == data["g1_episode"]["sha256"]
            and valid_res,
            "failed, stale or mismatched G1 receipt")


def is_legacy_g1(root, data):
    """Return True when a valid passed G1 receipt predates the current Skill ruleset."""
    from check_episode import validation_resources
    try:
        receipt = read_formal(evidence(root, data["g1_receipt"]))
        _passed_g1(receipt, data)
    except INVALID:
        return False
    resources = validation_resources()
    if receipt["validation_resources"] == resources:
        return False
    path = g1_refresh_path(root, data, resources)
    return not path.is_file()


def current_g1(root, data, *, refresh=False):
    """Never rewrite a plan, still approval or original receipt to update rule hashes.

    Under 2.9.0 cross-version exemption, an untouched valid passed G1 receipt whose
    episode SHA-256 and validation_resources are intact is preserved without blocking
    on newer Skill ruleset fingerprints; explicit ``refresh=True`` still writes an
    additive current recheck receipt when requested.
    """
    from check_episode import validation_resources
    formal(data)
    receipt = read_formal(evidence(root, data["g1_receipt"]))
    _passed_g1(receipt, data)
    resources = validation_resources()
    if receipt["validation_resources"] == resources:
        return None
    source = evidence(root, data["g1_episode"])
    path = g1_refresh_path(root, data, resources)
    require(not path.is_symlink() and path.resolve().parent == root.resolve(), "unsafe G1 recheck path")
    if path.is_file():
        earlier = read_formal(path)
        if (earlier.get("result") == "blocked" and earlier.get("exit_code") == 1
                and earlier.get("episode") == receipt["episode"] and earlier.get("errors")):
            # Retain a genuine failed run. Never overwrite a mismatched or forged pass.
            path = path.with_name(path.stem + "-retry.json")
            require(not path.is_symlink() and path.resolve().parent == root.resolve(), "unsafe retry path")
    if refresh and not path.exists():
        import subprocess
        import sys
        import tempfile
        with tempfile.TemporaryDirectory(dir=root) as scratch:
            candidate = Path(scratch) / "current.json"
            command = [sys.executable, "-B", "-X", "utf8", str(Path(__file__).with_name("check_episode.py")),
                       str(source), "--stage", "G1", "--report", str(candidate)]
            require(subprocess.run(command, check=False).returncode == 0, "current G1 validation failed")
            trial = read(candidate)
            _passed_g1(trial, data)
            require(trial["validation_resources"] == resources and digest(source) == data["g1_episode"]["sha256"],
                    "inputs changed during G1 validation")
            with path.open("xb") as output:
                output.write(candidate.read_bytes())
    if path.is_file():
        updated = read(path)
        _passed_g1(updated, data)
        require(updated["validation_resources"] == resources and validation_resources() == resources
                and digest(source) == data["g1_episode"]["sha256"], "invalid or stale G1 recheck")
        return path
    require(digest(source) == data["g1_episode"]["sha256"], "G1 snapshot changed during validation")
    return None


def g1_scene(root, data):
    """Validate a frozen planning snapshot before either live GPU entry point."""
    from check_episode import check
    from scene_context_guard import validate_scene_context
    from stage_checks import Checks

    require(isinstance(data.get("g1_episode"), dict) and isinstance(data.get("g1_receipt"), dict),
            "missing g1_episode / g1_receipt: validate the scene and background at G1 before rendering")
    source = evidence(root, data["g1_episode"])
    snapshot = read(source)
    formal(snapshot)
    legacy = is_legacy_g1(root, data)
    current_g1(root, data)
    design = snapshot.get("design", {})
    require(design.get("production_route") == "controlled_3d", "G1 must declare controlled_3d")
    if not legacy:
        checks = Checks(snapshot, source.parent)
        validate_scene_context(checks)
        require(not checks.errors, "G1 scene: " + " | ".join(checks.errors))
        bg = design["cinematic_2d_background"]
        if bg["use"] is False:
            note(bg.get("visible_environment"), "visible_environment for native 3D instead of a 2D plate")
        errors, _ = check(snapshot, source.parent, "G1")
        require(not errors, "G1 recheck: " + " | ".join(errors[:8]))
    else:
        require(isinstance(snapshot.get("shots"), list) and bool(snapshot["shots"]), "G1 shots required")
        require(isinstance(snapshot.get("brief", {}).get("roles", {}).get("producer"), str)
                and bool(snapshot["brief"]["roles"]["producer"].strip()), "G1 producer required")
    require(digest(source) == data["g1_episode"]["sha256"], "G1 snapshot changed during validation")
    return snapshot


def scene_identity(data):
    design = data.get("design", {})
    bg = dict(design.get("cinematic_2d_background", {}))
    bg.pop("review", None)
    hook = data.get("topic_alignment", {}).get("opening", {}).get("hook", {})
    return (data.get("episode_id"), design.get("production_route"), design.get("scene_context"), bg,
            tuple(hook.get(key) for key in ("host_relation", "host_system", "whole_to_part_bridge")),
            (design.get("native_scene_reuse") or {}).get("sha256"), design.get("host_reference"))


HOST_CHECKS = ("silhouette", "construction", "materials", "scale")


def independent(packet, snapshot):
    reviewer, producer = packet["reviewer"], packet["producer"]
    require(all(isinstance(x, str) and x.strip().casefold() not in ("", "unknown", "pending", "tbd", "none", "n/a")
                for x in (reviewer, producer)) and reviewer.strip().casefold() != producer.strip().casefold(),
            "named independent reviewer required")
    require(producer == snapshot["brief"]["roles"]["producer"], "G1 producer mismatch")
    require(packet["decision"] == "pass" and packet["blockers"] == [], "independent review blocked")


def host_targets(data, audit, snapshot):
    from scene_context_guard import concrete, three_d
    require(isinstance(data.get("host"), dict), "refresh plan.json with the opening host and photo targets")
    host, look = data["host"], data["look"]
    first = audit["summary"]["camera_staging"]["frame_start"]
    require(type(first) is int and first >= 0 and type(host["frame"]) is int and host["frame"] == first
            and type(audit["summary"]["frame"]) is int and audit["summary"]["frame"] == first,
            "use the audited scene start for the recognizable assembled host or installed working section")
    require(look["kind"] == "real_photo" and look["rights"]["status"] == "cleared",
            "cleared real appearance photograph required")
    for key in ("evidence", "scope"):
        note(look["rights"][key], "look rights " + key)
    require(host["shot_id"] in {s["id"] for s in snapshot["shots"] if three_d(s)},
            "bind the audited opening to a frozen 3D shot")
    require(host["scope"] in ("specific_variant", "representative_class", "original_engineering")
            and concrete(host["subject"]) and concrete(look["photo_subject"]),
            "specify the host and photographed subject")
    if host["scope"] == "specific_variant":
        require(host["subject"].strip().casefold() == look["photo_subject"].strip().casefold(),
                "photograph must match the exact host variant")
    else:
        note(look["equivalence_basis"], "class match source, shared features and limits")
    targets = look["targets"]
    require(isinstance(targets, dict) and set(targets) == set(HOST_CHECKS),
            "appearance targets required")
    for key in HOST_CHECKS:
        note(targets[key], key)


def audit_contract(audit, *, local=True, study=False):
    """Only the existing industrial screen may reach formal readers."""
    allowed = {"schema_version", "profile", "review_status", "passed", "strict_passed",
               "thresholds", "summary", "blocking_issues", "warnings", "review_cues", "candidates"}
    if local:
        allowed.update({"checked_at", "blend", "blender_executable", "strict", "strict_heuristics"})
    limits, summary = audit["thresholds"], audit["summary"]
    require(type(audit.get("schema_version")) is int and audit["schema_version"] == 1
            and set(audit) <= allowed and audit["profile"] == "high_poly_industrial_v1"
            and audit["review_status"] == "technical_screening_only_not_visual_acceptance"
            and limits["require_packed"] is True and type(limits["min_scene_triangles"]) is int
            and limits["min_scene_triangles"] >= 50000, "unsupported or mixed industrial audit")
    if "candidates" in audit:
        names = audit["candidates"]
        require(set(names) == {"flat_shaded_curved_meshes", "unbeveled_low_detail_meshes"}
                and all(isinstance(items, list) and all(isinstance(n, str) and n for n in items)
                        for items in names.values()), "invalid raw candidate lists")
        for key, items in names.items():
            entries = [w for w in audit["warnings"] + audit["blocking_issues"] if w["code"] == key]
            require((not items and not entries) or (items and len(entries) == 1
                    and items[:20] == entries[0]["items"]
                    and str(len(items)) == entries[0]["message"].split()[0]),
                    "raw candidate count, ordering or screening result changed")
    if study:
        require(local and audit["strict"] is True and audit["passed"] is (not audit["blocking_issues"])
                and audit["strict_passed"] is (not audit["warnings"] and not audit["blocking_issues"]),
                "inconsistent raw study screen")
    elif local:
        require(audit["passed"] is True and audit["passed"] is (not audit["blocking_issues"])
                and audit["blocking_issues"] == []
                and summary["mesh_object_count"] > 0
                and summary["missing_library_count"] == summary["unpacked_external_image_count"] == 0,
                "failed or inconsistent industrial hard-fault audit")


def plan(path, blend=None):
    data = read(path)
    root = path.parent
    formal(data)
    legacy = is_legacy_g1(root, data)
    snapshot = g1_scene(root, data)
    actual = evidence(root, data["blend"])
    require(actual.suffix.lower() == ".blend", "review must match the packed Blender input")
    if blend is not None:
        blend_path = Path(blend).resolve()
        require(blend_path.is_file() and blend_path.suffix.lower() == ".blend"
                and (actual == blend_path or digest(blend_path) == data["blend"]["sha256"]),
                "review must match the packed Blender input")
    if "native_scene_reuse" in snapshot["design"]:
        import native_scene_reuse as reuse
        scope = reuse.planning(snapshot, evidence(root, data["g1_episode"]).parent)
        expected_model = scope.models[scope.rules["current_asset_id"]]
        require(actual == expected_model or digest(actual) == digest(expected_model),
                "a combined design requires fresh stills from the new packed scene")
        host = data["host"]
        new = scope.rules["current_asset_id"]
        changed = {sid for sid, assets in scope.usage.items() if new in assets}
        if len(changed) == 4:
            require(any(s["asset_id"] == new and s["first_native"] <= host["frame"] <= s["last_native"]
                        for s in scope.spans.get(host["shot_id"], [])),
                    "only an in-range opening proof can represent a fourth changed shot")
    audit = read_formal(evidence(root, data["audit"]))
    audit_contract(audit)
    require(audit["blend"]["sha256"] == data["blend"]["sha256"],
            "industrial audit missing, failed or for a different blend")
    require(data["cutaway"] is True or data["cutaway"] is False, "declare cutaway")
    references = set()
    for field in ("engineering", "look"):
        ref = data[field]
        references.add(picture(evidence(root, ref)))
        note(ref["source"], field + " source")
        note(ref["match"], field + " reference comparison")
    require(len(references) == 2 and data["engineering"]["sha256"] != data["look"]["sha256"],
            "separate engineering and look evidence")
    host_targets(data, audit, snapshot)
    import host_reference
    host_reference.check(root, data, snapshot, legacy=legacy)
    for field in ("mounting", "motion_chain", "material_targets", "audit_changes"):
        note(data[field], field)
    return data


def still_exports(receipt, design, plan_sha, host_sha):
    """Only one checked host render may come from outside the follow-up batch."""
    formal(receipt)
    job, node = receipt["blender_stills"], receipt["compute_node"]
    require(type(receipt["exec_returncode"]) is int and receipt["source_id"] == "google-colab-cli" and node["selected"] == "colab_cli"
            and node["access_mode"] == "google_colab_cli" and receipt["status"] == "completed"
            and receipt["dry_run"] is False and receipt["exec_returncode"] == 0
            and job["proxy_mode"] is False and (job["width"], job["height"]) == (1920, 1080)
            and job["visual_plan_sha256"] == plan_sha and job["host_review_sha256"] == host_sha
            and [r["sha256"] for r in receipt["uploads"]] == [design["blend"]["sha256"]],
            "completed HD Colab still receipt for this plan, blend and host review required")
    frames, exports = job["frames"], receipt["extracted_stills"]
    require(isinstance(frames, list) and isinstance(exports, list) and 1 <= len(frames) == len(exports) <= 8,
            "incomplete sparse still exports")
    first = design["host"]["frame"]
    if host_sha is None:
        require(len(frames) == 1, "host receipt must be a single diagnostic")
    downloads = {(row["local"], row["sha256"]) for row in receipt["downloads"]}
    by_number = {}
    for (stem, number), row in zip(frames, exports):
        require(type(number) is int and (number == first if host_sha is None else number > first)
                and number not in by_number, "unexpected or repeated still frame")
        require(row["file"].replace("\\", "/").split("/")[-1] == stem + ".png"
                and (row["file"], row["sha256"]) in downloads, "still must match the actual download")
        by_number[number] = row["sha256"]
    return by_number


def host_review(path, blend=None, *, expected_plan=None):
    """Validate the independent first-frame evidence; never grant creator approval."""
    path = path.resolve()
    root, record = path.parent, read(path)
    plan_file = evidence(root, record["plan"])
    require(expected_plan is None or plan_file == expected_plan, "host review belongs to another plan")
    design = plan(plan_file, blend)
    snapshot = read_formal(evidence(plan_file.parent, design["g1_episode"]))
    formal(record)
    independent(record, snapshot)
    frame, look = record["frame"], design["look"]
    require(record["look_sha256"] == look["sha256"] and record["unannotated"] is True
            and record["phone_width"] == 390 and frame["shot_id"] == design["host"]["shot_id"]
            and set(frame) == {"file", "sha256", "shot_id"},
            "review the actual photo and unannotated opening at full and phone width")
    exports = still_exports(read_formal(evidence(root, record["stills"])), design, record["plan"]["sha256"], None)
    require(exports[design["host"]["frame"]] == frame["sha256"], "host absent from first-frame receipt")
    signature = picture(evidence(root, frame), hd=True)
    import host_reference
    require(signature not in host_reference.check(plan_file.parent, design, snapshot, host_review=record,
                                                  legacy=is_legacy_g1(plan_file.parent, design)),
            "reference substituted for native host frame")
    require(all(signature != picture(evidence(plan_file.parent, design[key])) for key in ("look", "engineering")),
            "a reference cannot stand in for the host render")
    checks = record["checks"]
    require(isinstance(checks, dict) and set(checks) == set(HOST_CHECKS), "missing or unexpected host checks")
    for key in HOST_CHECKS:
        row = checks[key]
        require(row["decision"] in ("pass", "passed") and row["defects"] == [], "unresolved host " + key)
        for size in ("full", "phone"):
            note(row[size], key + "." + size)
    return record


def review(path, blend=None, *, approved=True):
    path = path.resolve()
    root = path.parent
    packet = read(path)
    formal(packet)
    plan_file = evidence(root, packet["plan"])
    require(isinstance(packet.get("host_review"), dict), "missing host_review: review the opening separately")
    host = host_review(evidence(root, packet["host_review"]), blend, expected_plan=plan_file)
    design = read_formal(plan_file)
    snapshot = read_formal(evidence(plan_file.parent, design["g1_episode"]))
    from scene_context_guard import environment_modes, ids, layer_notes, three_d, validate_downgrades
    require(ids(packet["shot_ids"]) and packet["shot_ids"], "unique shot IDs required")
    covered = set(packet["shot_ids"])
    planned = {s["id"] for s in snapshot["shots"]}
    require(covered <= planned, "review shots missing from G1")
    opening = next((s["id"] for s in snapshot["shots"] if s["id"] in covered and three_d(s)), None)
    require(host["frame"]["shot_id"] == opening, "host must open this reviewed 3D family")
    layered = {sid for sid, mode in environment_modes(snapshot).items() if mode == "layered"}
    if blend is not None:
        # CLI frame numbers are not a verified shot boundary inside the packed scene.
        require(covered == planned, "direct sequence requires review coverage of every G1 shot")
        from stage_checks import Checks
        checks = Checks(snapshot, plan_file.parent)
        validate_downgrades(checks, "episode")
        require(not checks.errors, " | ".join(checks.errors))
    exported = still_exports(read_formal(evidence(root, packet["stills"])), design,
                             packet["plan"]["sha256"], packet["host_review"]["sha256"])
    report = read_formal(evidence(root, packet["cover_report"]))
    cover = evidence(root, packet["cover"])
    require(report["files"]["export"]["sha256"] == digest(cover)
            and report["typography"]["palette"] in ("dark_terracotta", "dark_ocean_gold"),
            "current dark compose_cover export required")
    pixels = {picture(cover)}
    frames = packet["frames"]
    require(isinstance(frames, list) and len(frames) in (3, 4), "review 3 or 4 distinct frames")
    roles, observations = set(), set()
    for frame in frames:
        image = evidence(root, frame)
        if frame["role"] == "host":
            require(frame["sha256"] == host["frame"]["sha256"]
                    and frame["shot_id"] == host["frame"]["shot_id"] and frame["shot_id"] in covered,
                    "reuse only the reviewed first-frame host in its reviewed shot")
        else:
            require(frame["sha256"] in exported.values(), "frame absent from Colab receipt: " + image.name)
        signature = picture(image, hd=True)
        require(signature not in pixels, "repeated image: " + image.name)
        pixels.add(signature)
        role = frame["role"]
        require(role in ("host", "mechanism", "result", "detail") and role not in roles, "invalid or repeated role")
        roles.add(role)
        require(frame["decision"] in ("pass", "passed") and frame["defects"] == [], role + " has unresolved defects")
        for field in ("visible", "phone_read", "reference_comparison", "scene_observation"):
            note(frame[field], role + "." + field)
        if role == "mechanism":
            points = set()
            for part in ("drive", "joint", "output", "host"):
                point = frame["landmarks"][part]
                require(isinstance(point, list) and len(point) == 2
                        and all(type(n) is int and 0 <= n < bound for n, bound in zip(point, (1920, 1080))),
                        "missing or off-screen landmark: " + part)
                points.add(tuple(point))
            require(len(points) == 4, "mark four distinct visible features on one frame")
    require({"host", "mechanism", "result"} <= roles, "host, mechanism and result required")
    if "native_scene_reuse" in snapshot["design"]:
        import native_scene_reuse as reuse
        scope = reuse.planning(snapshot, evidence(plan_file.parent, design["g1_episode"]).parent)
        require(evidence(plan_file.parent, design["blend"]) == scope.models[scope.rules["current_asset_id"]],
                "the new packet must inspect the new packed scene")
        reuse.check_stills(scope, frames, exported, design["host"]["frame"])
    stage = read_formal(evidence(plan_file.parent, design["audit"]))["summary"]["camera_staging"]
    if float(stage.get("max_lens_mm") or 0) > MACRO_REVIEW_MM:
        number = stage.get("max_lens_frame")
        exported[design["host"]["frame"]] = host["frame"]["sha256"]
        require(type(number) is int and exported.get(number) in {frame["sha256"] for frame in frames},
                "include the sampled longest-lens frame in the existing visual review")
    independent(packet, snapshot)
    checks = ["mounting", "motion_chain", "occlusion", "materials", "lighting", "muted_phone", "cover_read",
              "visible_environment", "host_continuity", "silent_causality"]
    if covered & layered:
        proof = packet["checks"]["layered_environment"]
        sid = proof.get("shot_id")
        require(isinstance(sid, str) and sid in covered & layered
                and any(frame.get("shot_id") == sid and frame["sha256"] == proof.get("frame_sha256")
                        for frame in frames), "layered environment needs an inspected proof frame from a covered shot")
        rows = snapshot["design"]["cinematic_2d_background"]["composite_shots"]
        plates = rows[sid]["plate_layers"]
        if "native_scene_reuse" in snapshot["design"] and len(scope.usage[sid]) > 1:
            active = scope.rules["current_asset_id"]
            plates = [name for name in plates if rows[sid]["asset_bindings"][name]["asset_id"] == active]
        require(layer_notes(proof.get("layers"), plates),
                "layered environment requires distinct visible findings for each planned layer")
        checks.append("layered_environment")
    if design["cutaway"]:
        checks += ["wall_thickness", "section_continuity"]
    for field in checks:
        result = packet["checks"][field]
        require(result["decision"] in ("pass", "passed"), "failed " + field)
        note(result["observation"], field)
    if approved:
        verify_approval(root, packet)
    return packet


def verify_approval(root, packet, *, bind=None):
    """Validate visual-gate sign-off for creator (`user`) or delegated director (`delegated_director`).

    Never impersonate `user`, never self-approve (`approver == producer`), and never expand
    final delivery, spend/compute, offsite transfer or publication authority.
    """
    resolve = (lambda ref, parent: evidence(parent, ref)) if bind is None else bind
    approval = read_formal(resolve(packet["approval"], root), packet["approval"])
    role = approval.get("role")
    require(approval.get("decision") == "approve_visuals"
            and approval.get("review_sha256") == review_id(packet),
            "missing or stale visual sign-off")
    note(approval.get("message_reference"), "approval message reference")
    require(isinstance(approval.get("verbatim"), str) and approval["verbatim"].strip(),
            "exact approval reply required")
    original = resolve(approval["message_file"], root).read_text(encoding="utf-8-sig").strip()
    require(original == approval["verbatim"].strip(), "approval message differs from recorded reply")
    if role == "user":
        return approval
    if role == "delegated_director":
        approver = note(approval.get("approver"), "delegated director identity")
        producer = packet.get("producer")
        require(isinstance(producer, str) and producer.strip()
                and approver != producer.strip().casefold(),
                "delegated director cannot match producer (no self-approval)")
        delegation = approval.get("delegation")
        require(isinstance(delegation, dict), "delegation record required for delegated_director")
        formal(delegation)
        require(delegation.get("granted_by") == "user", "delegation must be granted by user")
        note(delegation.get("delegate"), "delegated director role")
        require(delegation.get("scope") == "visual_gate_review",
                "delegation scope must be visual_gate_review")
        require(delegation.get("active") is True and delegation.get("revoked") is False,
                "delegation must be active and not revoked")
        require(delegation.get("expands_final_delivery") is False,
                "delegation must not expand final delivery authority")
        require(delegation.get("expands_spend_or_compute") is False,
                "delegation must not expand spend or compute authority")
        require(delegation.get("expands_offsite_or_publish") is False,
                "delegation must not expand offsite transfer or publication authority")
        note(delegation.get("source_reference"), "delegation source reference")
        require(isinstance(delegation.get("verbatim"), str) and delegation["verbatim"].strip(),
                "exact delegation verbatim text required")
        require(isinstance(delegation.get("source_file"), dict),
                "delegation source_file reference required")
        delegation_original = resolve(delegation["source_file"], root).read_text(encoding="utf-8-sig").strip()
        require(delegation_original == delegation["verbatim"].strip(),
                "delegation source file differs from recorded verbatim text")
        return approval
    require(False, "unsupported visual approval role: " + str(role))


def review_id(packet):
    content = {k: v for k, v in packet.items() if k != "approval"}
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False, separators=(",", ":")).encode()).hexdigest()


INVALID = (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, IndexError, OverflowError)


def episode(checks):
    from scene_context_guard import has_3d_inputs, obj, three_d
    data = checks.data
    if (not has_3d_inputs(data) and data.get("route") != "controlled_3d"
            and not (data.get("shots") and obj(data.get("design")).get("production_route") == "controlled_3d")):
        return
    try:
        refs = data.get("execution", {}).get("visual_reviews")
        require(isinstance(refs, list) and refs, "execution.visual_reviews required")
        if "native_scene_reuse" in obj(data.get("design")):
            from native_scene_reuse import approved
            approved(data, checks.root)
            return
        covered = set()
        for ref in refs:
            path = checks.evidence(ref, "visual review")
            if path:
                packet = review(path)
                planned = evidence(path.parent, packet["plan"])
                snapshot = read_formal(evidence(planned.parent, read_formal(planned)["g1_episode"]))
                require(scene_identity(snapshot) == scene_identity(data), "episode, scene or background changed since G1")
                require(packet["producer"] == data["brief"]["roles"]["producer"], "producer identity mismatch")
                ids = packet["shot_ids"]
                require(isinstance(ids, list) and ids, "identify reviewed shots")
                covered.update(ids)
        required = {s["id"] for s in data["shots"] if three_d(s)}
        require(required <= covered and covered <= {s["id"] for s in data["shots"]}, "3D shot coverage mismatch")
    except INVALID as exc:
        checks.need(False, "3D visual evidence invalid: " + str(exc))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "host", "present", "verify", "recheck"))
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "recheck":
            path = args.file.resolve()
            result = current_g1(path.parent, read(path), refresh=True)
            plan(path)
            print(result or "G1 rules are current.", "No still, viewing or creator approval changed.")
        elif args.mode == "plan":
            plan(args.file.resolve())
            print("Design evidence checked. One internal opening frame only.")
        elif args.mode == "host":
            host_review(args.file)
            print("Host evidence checked. Follow-up stills only; no creator approval.")
        else:
            packet = review(args.file, approved=args.mode == "verify")
            print(args.mode, review_id(packet), "Evidence only. Confirm actual viewing and creator or delegated director approval message.")
    except INVALID as exc:
        parser.error("3D visual evidence invalid: " + str(exc))
