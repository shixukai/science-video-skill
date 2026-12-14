"""Synthetic environment records for offline tests only. Not actual approvals or viewing."""
import hashlib
import json
from pathlib import Path

from cover_fixture import png, ref
from scene_context_guard import downgrade_scope, environment_modes


def grant(data, root, through="episode"):
    """Explicitly rebind a simulated exception when testing a different fixture plan."""
    background = data["design"]["cinematic_2d_background"]
    ids = [sid for sid, mode in environment_modes(data).items() if mode != "layered"]
    if not ids:
        background["downgrades"] = []
        return
    record = dict(role="user", decision="allow_environment_downgrade",
                  message_reference="synthetic:environment", through=through,
                  scope=downgrade_scope(data, ids), reason="test isolated legacy visual record",
                  impact="No layered set in this test case",
                  verbatim="Synthetic software fixture only. No actual viewer, request or approval.")
    content = json.dumps(record).encode()
    filename = "synthetic-environment-" + hashlib.sha256(content).hexdigest() + ".json"
    (Path(root) / filename).write_bytes(content)
    background["downgrades"] = [ref(Path(root), filename)]


def native_fixture(data, root):
    root = Path(root)
    frame = "synthetic-environment.png"
    png(root / frame, 96, 54)
    design = data.setdefault("design", {})
    design.setdefault("production_route", "local_realistic")
    design["cinematic_2d_background"] = dict(
        use=False, reason="synthetic test only", shot_scope="all fixture shots", treatment="native fixture",
        visible_environment="synthetic set for software tests",
        review=dict(status="pass", shot_id=data["shots"][0]["id"], observation="synthetic fixture, no real viewing",
                    frame=ref(root, frame)))
    grant(data, root)
