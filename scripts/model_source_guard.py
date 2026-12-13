"""Bounded, non-executing source checks; neither an importer nor an art verdict."""
from array import array
import ast
import json
import math
from pathlib import Path, PureWindowsPath
import re

from realism_guard import obj
from scene_context_guard import concrete

HEADER_LIMIT = 64 * 1024
OBJ_LIMIT = 64 * 1024 * 1024
DRIVER_LIMIT = 4 * 1024 * 1024
FLOAT = re.compile(rb"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?")
INDEX = re.compile(rb"[+-]?\d{1,10}")
OBJ_METADATA = frozenset(b"o g s usemtl mtllib l p vp mg usemap maplib bevel c_interp d_interp lod".split())


def _index(raw, count):
    if not INDEX.fullmatch(raw):
        raise ValueError("invalid OBJ index")
    value = int(raw)
    if value == 0 or abs(value) > count:
        raise ValueError("OBJ index out of range")
    return value - 1 if value > 0 else count + value


def _face_point(token, vertices, counts):
    fields = token.split(b"/")
    if len(fields) > 3 or not fields[-1]:
        raise ValueError("invalid OBJ face token")
    if len(fields) > 1 and fields[1]:
        _index(fields[1], counts[b"vt"])
    if len(fields) == 3:
        _index(fields[2], counts[b"vn"])
    offset = 3 * _index(fields[0], len(vertices) // 3)
    return vertices[offset:offset + 3]


def _area(a, b, c):
    x, y, z = (i - j for i, j in zip(b, a))
    u, v, w = (i - j for i, j in zip(c, a))
    cross = (y*w - z*v, z*u - x*w, x*v - y*u)
    return all(map(math.isfinite, cross)) and any(cross)


def _obj_mesh(stream):
    """Require an indexed non-collinear polygon; don't infer volume or visual fit."""
    vertices, counts, found = array("d"), {b"vt": 0, b"vn": 0}, False
    total = 0
    for raw in iter(lambda: stream.readline(HEADER_LIMIT + 1), b""):
        total += len(raw)
        if len(raw) > HEADER_LIMIT or total > OBJ_LIMIT or b"\0" in raw:
            return False
        parts = raw.removeprefix(b"\xef\xbb\xbf").partition(b"#")[0].split()
        if not parts:
            continue
        op, values = parts[0], parts[1:]
        if op in (b"v", b"vn", b"vt"):
            if not 1 <= len(values) <= 8 or not all(FLOAT.fullmatch(v) for v in values):
                return False
            numbers = list(map(float, values))
            if not all(map(math.isfinite, numbers)):
                return False
            if op == b"v":
                if len(values) not in (3, 4, 6, 7, 8):
                    return False
                vertices.extend(numbers[:3])
            else:
                if len(values) > 3 or op == b"vn" and len(values) != 3:
                    return False
                counts[op] += 1
        elif op == b"f":
            if len(values) < 3:
                return False
            points = [_face_point(token, vertices, counts) for token in values]
            found = found or any(_area(points[0], b, c) for b, c in zip(points[1:], points[2:]))
        elif op not in OBJ_METADATA:
            return False
    return found


def _envelope(suffix, head, size):
    """Framing only. Never sufficient without the importer's report."""
    text = head.removeprefix(b"\xef\xbb\xbf").lstrip()
    if suffix == ".obj":  # Large files require importer evidence as well as an OBJ prefix.
        for line in text.splitlines():
            fields = line.partition(b"#")[0].split()
            if not fields or fields[0] in OBJ_METADATA:
                continue
            return fields[0] == b"v" and len(fields) >= 4 and all(FLOAT.fullmatch(v) for v in fields[1:4])
        return False
    if suffix == ".glb":
        return (size > 20 and head[:8] == b"glTF\x02\0\0\0" and int.from_bytes(head[8:12], "little") == size
                and head[16:20] == b"JSON" and 0 < int.from_bytes(head[12:16], "little") <= size - 20)
    if suffix == ".gltf":
        if not text.startswith(b"{") or size > len(head):
            return text.startswith(b"{")  # Embedded buffers may exceed the bounded header.
        meshes = obj(json.loads(text)).get("meshes")
        return isinstance(meshes, list) and any(obj(m).get("primitives") for m in meshes)
    if suffix == ".blend":
        return size > 12 and head.startswith((b"BLENDER", b"\x1f\x8b", b"\x28\xb5\x2f\xfd"))
    if suffix == ".fbx":
        return head.startswith(b"Kaydara FBX Binary  \0") or text.startswith((b"; FBX", b"FBXHeaderExtension:"))
    if suffix == ".ply":
        return bool(re.match(rb"ply\r?\nformat (?:ascii|binary_little_endian|binary_big_endian) 1\.0\r?\n", head))
    if suffix == ".stl":
        return ((text.startswith(b"solid") and b"facet" in text)
                or size > 84 and size == 84 + 50 * int.from_bytes(head[80:84], "little"))
    if suffix == ".dae":
        text = re.sub(rb"<!--.*?-->", b"", text, flags=re.S).lstrip()
        return bool(re.match(rb"(?:<\?xml[^>]*>\s*)?<(?:[\w.-]+:)?COLLADA\b", text))
    if suffix in (".usd", ".usda", ".usdc"):
        return ((suffix != ".usdc" and text.startswith(b"#usda "))
                or (suffix != ".usda" and head.startswith(b"PXR-USDC")))
    if suffix == ".usdz":
        return head.startswith(b"PK\x03\x04") and head[30:30 + int.from_bytes(head[26:28], "little")].lower().endswith(
            (b".usd", b".usda", b".usdc"))
    return suffix == ".abc" and head.startswith((b"Ogawa", b"\x89HDF\r\n\x1a\n"))


def _current_path(checks, ref, *, planning=False):
    name, digest = ref.get("file"), ref.get("sha256")
    if not concrete(name) or PureWindowsPath(name).anchor or "\0" in name:
        return None
    if not planning or "sha256" in ref:
        if not isinstance(digest, str) or not re.fullmatch("[a-f0-9]{64}", digest):
            return None
    path = checks.file_path(name)
    if path is None or not path.is_relative_to(checks.root):
        return None
    if not path.exists():
        return path if planning else None
    if not path.is_file() or digest and checks.evidence_digest(path) != digest:
        return None
    return path


def import_ref(asset):
    ref = obj(obj(asset.get("origin")).get("geometry_import"))
    name = ref.get("file")
    return ref if concrete(name) and "\0" not in name and name.lower().endswith(".json") else {}


def _unique(fields):
    result = dict(fields)
    if len(result) != len(fields):
        raise ValueError("duplicate geometry-import field")
    return result


def _imported(checks, asset, path):
    report = _current_path(checks, import_ref(asset))
    if not report or report == path:
        return False
    with report.open("rb") as stream:
        contents = stream.read(HEADER_LIMIT + 1)
    if len(contents) > HEADER_LIMIT:
        return False
    record = obj(json.loads(contents, object_pairs_hook=_unique))
    return (record.get("kind") == "geometry_import" and record.get("status") == "pass"
            and type(record.get("schema_version")) is int and record["schema_version"] == 1
            and record.get("source") == {"file": asset["file"], "sha256": asset.get("sha256")}
            and bool(asset.get("sha256"))
            and all(concrete(record.get(key)) for key in ("importer", "importer_version"))
            and all(type(record.get(k)) is int and record[k] >= minimum
                    for k, minimum in (("mesh_count", 1), ("vertex_count", 3), ("face_count", 1))))


def native_source(checks, asset, *, planning):
    """Existing source bytes must be current. Only a future plan can omit them."""
    try:
        path = _current_path(checks, asset, planning=planning)
        declared = "geometry_import" in obj(asset.get("origin"))
        if not path or not path.exists():
            return bool(path and planning and not declared)
        suffix, size = Path(asset["file"]).suffix.lower(), path.stat().st_size
        imported = declared and _imported(checks, asset, path)
        if declared and not imported:
            return False
        with path.open("rb") as stream:
            if suffix == ".obj" and size <= OBJ_LIMIT:
                # Repeated shots/roles may share a mesh. Recheck actual bytes before reusing a parse.
                digest = asset.get("sha256")
                if not digest:
                    return _obj_mesh(stream)
                key = ("obj_mesh", digest)
                if key not in checks.cache:
                    checks.cache[key] = _obj_mesh(stream)
                return checks.cache[key]
            return imported and _envelope(suffix, stream.read(HEADER_LIMIT), size)
    except (OSError, RuntimeError, ValueError, OverflowError):
        return False


def scene_driver(checks, ref, *, planning):
    """Recognize a documented procedural input without importing or executing it."""
    try:
        path = _current_path(checks, ref, planning=planning)
        if not path or not path.exists():
            return bool(path and planning)
        with path.open("rb") as stream:
            content = stream.read(DRIVER_LIMIT + 1)
        if not content or len(content) > DRIVER_LIMIT or b"\0" in content:
            return False
        suffix = Path(ref["file"]).suffix.lower()
        if suffix == ".py":
            return bool(ast.parse(content.decode("utf-8-sig")).body)
        if suffix == ".json":
            value = json.loads(content)
            return isinstance(value, (dict, list)) and bool(value)
        return suffix == ".slang" and bool(re.search(rb"\b\w+\s*(?:\([^;{}]*\))?\s*\{", content))
    except (OSError, RuntimeError, ValueError, SyntaxError, OverflowError):
        return False
