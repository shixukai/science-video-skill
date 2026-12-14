"""Evidence gate for 3D look development. No algorithm certifies aesthetic quality."""
import argparse
import hashlib
import json
from pathlib import Path


def require(condition, why):
    if not condition:
        raise ValueError("visual gate: " + why)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(value, dict), f"expected JSON object in {path.name}")
    return value


def evidence(root, ref):
    name = ref["file"]
    path = (root / name).resolve()
    require(not Path(name).is_absolute() and path.is_relative_to(root) and path.is_file(),
            f"missing or unsafe evidence: {name}")
    require(digest(path) == ref["sha256"], f"stale evidence: {name}")
    return path


def note(value, label):
    require(isinstance(value, str) and len(value.strip()) >= 6
            and len(set(value.strip().lower())) >= 4
            and value.strip().lower() not in {"pending", "unknown", "approved", "placeholder"},
            "specific observation required for " + label)
    return value.strip().casefold()


def picture(path, hd=False):
    from PIL import Image
    with Image.open(path) as im:
        im.load()
        if hd:
            require(im.format == "PNG" and im.size == (1920, 1080), "need full 1920x1080 PNG: " + path.name)
        gray = im.convert("L")
        lo, hi = gray.getextrema()
        require(hi - lo >= 12, "blank or nearly uniform: " + path.name)
        return hashlib.sha256(im.convert("RGB").tobytes()).hexdigest()


def plan(path, blend=None):
    data = read(path)
    root = path.parent
    actual = evidence(root, data["blend"])
    require(actual.suffix.lower() == ".blend" and (blend is None or actual == blend.resolve()),
            "review must match the packed Blender input")
    audit = read(evidence(root, data["audit"]))
    require(audit["strict"] is True and audit["strict_passed"] is True
            and audit["profile"] == "high_poly_industrial_v1"
            and audit["blend"]["sha256"] == data["blend"]["sha256"],
            "strict industrial audit missing, failed or for a different blend")
    require(data["cutaway"] is True or data["cutaway"] is False, "declare cutaway")
    for field in ("engineering", "look"):
        ref = data[field]
        picture(evidence(root, ref))
        note(ref["source"], field + " source")
        note(ref["match"], field + " reference comparison")
    require(data["engineering"]["sha256"] != data["look"]["sha256"], "separate engineering and look evidence")
    for field in ("mounting", "motion_chain", "material_targets", "audit_changes"):
        note(data[field], field)
    return data


def review(path, blend=None, *, approved=True):
    path = path.resolve()
    root = path.parent
    packet = read(path)
    plan_file = evidence(root, packet["plan"])
    design = plan(plan_file, blend)
    receipt = read(evidence(root, packet["stills"]))
    job = receipt["blender_stills"]
    require(receipt["status"] == "completed" and receipt["dry_run"] is False
            and job["proxy_mode"] is False and (job["width"], job["height"]) == (1920, 1080)
            and job["visual_plan_sha256"] == digest(plan_file)
            and [r["sha256"] for r in receipt["uploads"]] == [design["blend"]["sha256"]],
            "real HD still receipt for this design and blend required")
    exported = {r["sha256"] for r in receipt["extracted_stills"]}
    report = read(evidence(root, packet["cover_report"]))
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
        require(frame["sha256"] in exported, "frame absent from Colab receipt: " + image.name)
        signature = picture(image, hd=True)
        require(signature not in pixels, "repeated image: " + image.name)
        pixels.add(signature)
        role = frame["role"]
        require(role in ("host", "mechanism", "result", "detail") and role not in roles, "invalid or repeated role")
        roles.add(role)
        require(frame["decision"] == "pass" and frame["defects"] == [], role + " has unresolved defects")
        for field in ("visible", "phone_read", "reference_comparison"):
            value = note(frame[field], role + "." + field)
            require(value not in observations, "copied observation: " + field)
            observations.add(value)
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
    reviewer, producer = packet["reviewer"], packet["producer"]
    require(all(isinstance(x, str) and x.strip().lower() not in ("", "unknown", "pending", "tbd")
                for x in (reviewer, producer)) and reviewer.strip().casefold() != producer.strip().casefold(),
            "named independent reviewer required")
    require(packet["decision"] == "pass" and packet["blockers"] == [], "independent review blocked")
    checks = ["mounting", "motion_chain", "occlusion", "materials", "lighting", "muted_phone", "cover_read"]
    if design["cutaway"]:
        checks += ["wall_thickness", "section_continuity"]
    for field in checks:
        result = packet["checks"][field]
        require(result["decision"] == "pass", "failed " + field)
        value = note(result["observation"], field)
        require(value not in observations, "duplicate finding: " + field)
        observations.add(value)
    require(isinstance(packet["shot_ids"], list) and packet["shot_ids"]
            and all(isinstance(i, str) and i.strip() for i in packet["shot_ids"]), "shot IDs required")
    if approved:
        approval = read(evidence(root, packet["approval"]))
        require(approval["decision"] == "approve_visuals" and approval["role"] == "user"
                and approval["review_sha256"] == review_id(packet), "missing or stale creator sign-off")
        note(approval["message_reference"], "creator message reference")
        require(isinstance(approval["verbatim"], str) and approval["verbatim"].strip(), "exact creator reply required")
        original = evidence(root, approval["message_file"]).read_text(encoding="utf-8-sig").strip()
        require(original == approval["verbatim"].strip(), "creator message differs from recorded reply")
    return packet


def review_id(packet):
    content = {k: v for k, v in packet.items() if k != "approval"}
    return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False, separators=(",", ":")).encode()).hexdigest()


INVALID = (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError, IndexError, OverflowError)


def episode(checks):
    from scene_context_guard import has_3d_inputs, three_d
    data = checks.data
    if not has_3d_inputs(data) and data.get("route") != "controlled_3d":
        return
    try:
        refs = data.get("execution", {}).get("visual_reviews")
        require(isinstance(refs, list) and refs, "execution.visual_reviews required")
        covered = set()
        for ref in refs:
            path = checks.evidence(ref, "visual review")
            if path:
                packet = review(path)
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
    parser.add_argument("mode", choices=("plan", "present", "verify"))
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "plan":
            plan(args.file.resolve())
            print("Design evidence checked. Sparse stills only.")
        else:
            packet = review(args.file, approved=args.mode == "verify")
            print(args.mode, review_id(packet), "Evidence only. Confirm actual viewing and creator message.")
    except INVALID as exc:
        parser.error("3D visual evidence invalid: " + str(exc))
