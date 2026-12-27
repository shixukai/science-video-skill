"""Eligibility of active production evidence, independent of media or artistic checks."""
import json


# These fields are descriptive only. A record selected independently through a
# typed edge is always checked again, even if also listed in a history.
_HISTORY = frozenset({"history", "review_history", "source_history", "provenance_history"})


def veto(record, *, internal=True):
    """Inspect one declaration without following any path or parsing free text."""
    if not isinstance(record, dict):
        return False
    tags = {str(record.get(k, "")).strip().casefold() for k in ("kind", "stage", "purpose", "mode")}
    return ("g1-a" in tags or any(t.startswith(("prototype_", "surface_study_")) for t in tags)
            or record.get("formal_evidence", True) is not True or record.get("revoked", False) is not False
            or str(record.get("status", "")).strip().casefold() == "revoked"
            or (internal and (bool(tags & {"internal_diagnostic", "internal_only"})
                              or record.get("internal_only", False) is not False
                              or record.get("for_delivery", True) is not True
                              or record.get("result") == "rendered_internal_only")))


def blocked(record, *, internal=True):
    if isinstance(record, list):
        return any(blocked(item, internal=internal) for item in record)
    return isinstance(record, dict) and (veto(record, internal=internal) or any(
        blocked(value, internal=internal) for key, value in record.items() if key not in _HISTORY))


def episode_claims(data):
    """Google Flow always selects generation, even when it retains a prior reuse note."""
    if not isinstance(data, dict):
        return data
    design, voice = data.get("design"), data.get("narration")
    if (isinstance(design, dict) and design.get("production_route") == "google_flow"
            and isinstance(voice, dict) and "reuse_record" in voice):
        return dict(data, narration={k: v for k, v in voice.items() if k != "reuse_record"})
    return data


def experimental(record):
    # Planning may still declare an internal diagnostic. Its output can never
    # become the selected evidence of a production review.
    return blocked(episode_claims(record), internal=False)


def formal(*records):
    if any(blocked(r) for r in records):
        raise ValueError("experimental, internal or revoked evidence cannot enter a formal gate")


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("ambiguous evidence: duplicate JSON field")
    return result


def parse(raw):
    value = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise ValueError("expected JSON evidence object")
    return value


def checked(record, *links):
    """Validate a selected record plus its reference and active parent declarations."""
    formal(record, *links)
    return record


def read_formal(path, *links):
    return checked(parse(path.read_bytes()), *links)
