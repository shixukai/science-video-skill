"""Cross-check the frozen subject, real reference views and independently measured fit."""
import math
from visual_gate import evidence, read_formal as read, require, picture, note, HOST_CHECKS

ORIGINAL = "original_engineering"


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def valid_contract(contract):
    return (isinstance(contract, dict)
            and contract.get("scope") in ("specific_variant", "representative_class", ORIGINAL)
            and isinstance(contract.get("subject"), str) and bool(contract["subject"].strip())
            and type(contract.get("named_variant")) is bool
            and (not contract["named_variant"] or contract["scope"] == "specific_variant")
            and (contract["scope"] != ORIGINAL or isinstance(contract.get("inventory"), dict)))


def check(root, plan, frozen, *, host_review=None, bind=None, legacy=False):
    host, look = plan["host"], plan["look"]
    contract = frozen["design"].get("host_reference")
    if contract is None and (bind is not None or legacy):  # Historical native provenance / legacy frozen G1.
        require("original" not in plan and (legacy or host["scope"] == "specific_variant"),
                "legacy provenance cannot establish class equivalence or original scope")
        return set()
    require(valid_contract(contract)
            and contract["scope"] == host["scope"] and contract["subject"] == host["subject"]
            and (contract["named_variant"] is False or
                 (contract["named_variant"] is True and host["scope"] == "specific_variant")),
            "commissioned identity cannot change during look development")
    if host["scope"] != ORIGINAL:
        require("original" not in plan, "mixed reference paths")
        return set()

    def file(ref):
        path = bind(ref, root) if bind else evidence(root, ref)
        require(path.stat().st_size > 0, "empty evidence file")
        return path

    producer = frozen["brief"]["roles"]["producer"].strip().casefold()
    inv = read(file(contract["inventory"]))
    require(inv["kind"] == "original_host_inventory_v1" and inv["episode"] == frozen["episode_id"]
            and inv["subject"] == host["subject"] and inv["shot"] == host["shot_id"]
            and inv["scope"] == ORIGINAL and inv["named_variant"] is False
            and inv["same_unit_claim"] is False and inv["independent_of_model"] is True
            and inv["author"].strip().casefold() not in ("", "unknown", "pending", producer),
            "independent original-design inventory required")
    file(inv["commission"])
    file(plan["engineering"]["rights"]["proof"])
    require(plan["engineering"]["rights"]["status"] == "cleared", "uncleared engineering reference")
    note(plan["engineering"]["rights"]["scope"], "engineering rights")
    note(inv["construction_basis"], "independent construction basis")
    original = plan["original"]
    require(original["inventory"] == contract["inventory"] and original["same_unit_claim"] is False
            and original["label"] == "original_engineering", "no exact-unit or same-vessel claim")
    note(original["differences"], "differences from the real references")
    fit = read(file(original["fit"]))
    require(fit["kind"] == "assembly_measurements_v1" and fit["inventory"] == contract["inventory"]
            and fit["blend"] == plan["blend"] and fit["units"] == "mm"
            and fit["reviewer"].strip().casefold() not in ("", "unknown", "pending", producer)
            and fit["blockers"] == [] and fit["decision"] == "pass", "independent assembly check required")
    expected = inv["interfaces"]
    require(expected and set(expected) == set(fit["interfaces"]), "missing assembly interface")
    dimensions = set()
    for key, spec in expected.items():
        actual = fit["interfaces"][key]
        require(spec["type"] in ("dimension", "clearance") and isinstance(spec["parts"], list)
                and len(spec["parts"]) == 2
                and all(isinstance(x, str) and x.strip() for x in spec["parts"])
                and len(set(spec["parts"])) == 2 and spec["parts"] == actual["parts"]
                and actual["complete_range"] is True, "both interface sides and complete travel required")
        dimensions.add(spec["type"])
        note(spec["basis"], "drawing and design limits")
        note(actual["extrema"], "travel and extrema")
        file(spec["drawing"])
        file(spec["rights_proof"])
        file(actual["measurement"])
        values = [spec["min"], actual["min"], actual["max"], spec["max"]]
        require(all(number(x) for x in values) and values == sorted(values)
                and values[0] >= 0 and (spec["type"] != "dimension" or values[1] > 0),
                "assembly outside documented bounds")
    require(dimensions == {"dimension", "clearance"}, "both dimensions and clearances required")
    photos = original["photos"]
    require(isinstance(photos, dict) and len(photos) >= 2 and photos["primary"] == look,
            "multiple real photos including the primary comparison required")
    pixels, sources = set(), set()
    for key, photo in photos.items():
        require(photo["kind"] == "real_photo" and photo["rights"]["status"] == "cleared"
                and photo["rights"]["research_only"] is True, "cleared reference-only photographs required")
        for field in ("source", "match", "photo_subject", "differences"):
            note(photo[field], key + " " + field)
        sources.add(photo["source"].strip().casefold())
        note(photo["rights"]["scope"], "per-photo scope")
        note(photo["rights"]["evidence"], "per-photo evidence")
        file(photo["rights"]["proof"])
        pixels.add(picture(file(photo)))
    require(len(pixels) == len(photos) and len(sources) >= 2 and picture(file(plan["engineering"])) not in pixels,
            "distinct sources and separate engineering evidence required")
    targets = inv["visible_targets"]
    require(set(targets) == set(original["comparisons"]) and {x["aspect"] for x in targets.values()} == set(HOST_CHECKS),
            "cover every declared visual target and all four appearance checks")
    used, findings = set(), set()
    for key, spec in targets.items():
        note(spec["feature"], "visible feature")
        row = original["comparisons"][key]
        ids = row["photos"]
        require(isinstance(ids, list) and ids and len(set(ids)) == len(ids) and set(ids) <= set(photos),
                "bind every target to its photographs")
        used.update(ids)
        note(row["difference"], "target-specific difference")
        if host_review is not None:
            result = host_review["target_checks"][key]
            require(result["decision"] == "pass" and result["defects"] == [] and result["photos"] == ids,
                    "unresolved individual target")
            for size in ("full", "phone"):
                finding = note(result[size], key + " " + size)
                require(finding not in findings and finding != row["difference"].strip().casefold(),
                        "independent full and phone observations required")
                findings.add(finding)
    require(used == set(photos), "unmapped reference photo")
    if host_review is not None:
        require(set(host_review["target_checks"]) == set(targets) and host_review["same_unit_claim"] is False,
                "review scope or identity mismatch")
    return pixels
