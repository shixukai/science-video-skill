"""Synthetic cover records and colored pixels only; no actual visual approval."""
import hashlib
import json
from pathlib import Path
import struct
import zlib

from cover_guard import OBSERVATIONS, VARIANTS, expected_cover_styles


def png(path, width, height, rgb=(24, 98, 165)):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    raw = b"".join(b"\0" + bytes(rgb) * width for _ in range(height))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def ref(root, name):
    return {"file": name, "sha256": hashlib.sha256((root / name).read_bytes()).hexdigest()}


def attach_cover_fixture(data, root, *, prior=False, style=None):
    root = Path(root); root.mkdir(parents=True, exist_ok=True)
    qa = data.setdefault("qa", {}); exports = data.setdefault("deliverables", {})
    hashes = qa.setdefault("reviewed_sha256", {})
    png(root / "synthetic-approved-cover.png", 12, 16)
    (root / "synthetic-cover-approval.txt").write_text("Synthetic fixture; no actual user, review, or authorization.")
    baseline = ref(root, "synthetic-approved-cover.png")
    record = {"schema_version": 1, "status": "pass", "producer": "synthetic producer",
              "reviewer": "synthetic independent reviewer", "reviewed_at": "2026-01-01T00:00:00Z",
              "independent_review": True, "method": "actual_images_and_mobile_comparison",
              "baseline": {"kind": "initial_style_reference", "scope": "cover_appearance", "image": baseline,
                           "reference_source": "current_episode", "selection_reason": "Synthetic trial",
                           "actually_opened": True,
                           "observation": "Synthetic observation fixture; no actual perception."}, "variants": {}}
    if prior:
        grant = "synthetic-cover-permission.json"
        (root / grant).write_text(json.dumps({
            "kind": "explicit_user_episode_reference", "source_episode_id": "SYNTH-COVER",
            "target_episode_id": data.setdefault("episode_id", "SYNTH-CURRENT"),
            "scope": "cover", "allowed_aspects": "synthetic contrast only",
            "user_instruction": "Synthetic fixture only. Use SYNTH-COVER contrast for this cover."
        }), encoding="utf-8")
        data.setdefault("design", {}).setdefault("prior_episode_permissions", []).append(ref(root, grant))
        record["baseline"].update(kind="approved_cover", reference_source="prior_episode",
                                  source_episode_id="SYNTH-COVER", approved_image_sha256=baseline["sha256"],
                                  approval_evidence=ref(root, "synthetic-cover-approval.txt"),
                                  approval_reference="Synthetic fixture only, not real approval")
    for name, ratio in VARIANTS.items():
        if not exports.get(name) or Path(exports[name]).suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
            exports[name] = name + ".png"
            png(root / exports[name], ratio[0] * 16, ratio[1] * 16)
        export = ref(root, exports[name]); hashes[name] = export["sha256"]
        preview_name = name + "-phone.png"; comparison_name = name + "-comparison.png"
        png(root / preview_name, ratio[0] * 2, ratio[1] * 2)
        png(root / comparison_name, 24, 16, (18, 133, 144))
        preview = dict(ref(root, preview_name), source_sha256=export["sha256"], display_width_px=270 if name == "cover_3_4" else 360,
                       display_context="phone_thumbnail", actually_opened=True)
        resolved_style = expected_cover_styles(data)[0] if style is None else style
        record["variants"][name] = {
            "export": export, "actual_export_opened": True, "baseline_compared": True,
            "layout_kind": "independent_cover_scene", "style": resolved_style, "title_position": "upper_left",
            "typography": {
                "spec_version": "cover-typography-locked-v1",
                "lang": "zh",
                "font_family": "Noto Sans SC",
                "main_weight": 850,
                "subtitle_weight": 740,
                "main_size_px": 114 if name == "cover_3_4" else 110,
                "subtitle_size_px": 60 if name == "cover_3_4" else 58,
                "margin_x": 64 if name == "cover_3_4" else 72,
                "margin_y": 68 if name == "cover_3_4" else 62,
                "tier_gap_px": 24 if name == "cover_3_4" else 22,
                "line_gap_px": 16 if name == "cover_3_4" else 14,
                "palette": "dark_terracotta",
                "main_color_hex": "#E39B78",
                "subtitle_color_hex": "#EAE4D8",
                "main_lines": 1,
                "subtitle_lines": 2,
                "stroke_shadow_or_backing": False,
            },
            "subject": "Synthetic natural subject", "title": "Synthetic title", "question": "Synthetic question?",
            "prohibited_elements": [], "mobile_preview": preview,
            "comparison": dict(ref(root, comparison_name), actually_opened=True, baseline_sha256=baseline["sha256"],
                               export_sha256=export["sha256"], preview_sha256=preview["sha256"]),
            "observations": {key: {"status": "pass", "observation": "Synthetic record check only; no actual visual review."} for key in OBSERVATIONS}}
    qa.setdefault("covers", {}).update(status="pass", reviewer=record["reviewer"], note="Synthetic declared cover review only", evidence="synthetic-cover-review.json")
    import importlib.util
    spec = importlib.util.spec_from_file_location("cover_origin_fixture", Path(__file__).with_name("origin_fixture.py"))
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    attach_origin_fixture = module.attach_origin_fixture
    originals = []
    for name in VARIANTS:
        originals.append({'id':'synthetic-' + name, 'kind':'graphic', **ref(root, exports[name]),
            'source':'Synthetic fixture creation, no actual production', 'creator':'Synthetic fixture',
            'rights':{'status':'cleared', 'evidence':'Synthetic fixture only', 'scope':'Synthetic tests only'}})
        data.setdefault('deliverable_asset_ids', {})[name] = ['synthetic-' + name]
    packet = {'assets':originals}
    attach_origin_fixture(packet, root)
    data.setdefault('origin_contract', packet['origin_contract'])
    original_ids = {a['id'] for a in originals}
    data['assets'] = [a for a in data.get('assets', []) if a.get('id') not in original_ids] + originals
    save_cover_fixture(data, root, record)
    return record


def save_cover_fixture(data, root, record):
    root = Path(root); name = "synthetic-cover-review.json"
    (root / name).write_text(json.dumps(record, ensure_ascii=False))
    data["qa"]["covers"]["visual_review"] = ref(root, name)
