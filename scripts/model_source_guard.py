"""Bounded, non-executing source checks; neither an importer nor an art verdict."""
from array import array
import ast
import base64
import json
import math
from pathlib import Path, PureWindowsPath
import re
from urllib.parse import unquote

from realism_guard import obj
from scene_context_guard import SCENE_SUFFIXES, concrete

HEADER_LIMIT = 64 * 1024
OBJ_LIMIT = 64 * 1024 * 1024
GLTF_JSON_LIMIT = 64 * 1024 * 1024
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
    continued = bytearray()
    for raw in iter(lambda: stream.readline(HEADER_LIMIT + 1), b""):
        total += len(raw)
        if len(continued) + len(raw) > HEADER_LIMIT or total > OBJ_LIMIT or b"\0" in raw:
            return False
        line = raw.removeprefix(b"\xef\xbb\xbf").partition(b"#")[0].rstrip()
        if line.endswith(b"\\"):
            continued.extend(line[:-1] + b" ")
            continue
        if continued:
            line = bytes(continued) + line
            continued.clear()
        parts = line.split()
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
    return found and not continued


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


def report_ref(asset, kind):
    ref = obj(obj(asset.get("origin")).get(kind))
    name = ref.get("file")
    return ref if concrete(name) and "\0" not in name and name.lower().endswith(".json") else {}


def _unique(fields):
    result = dict(fields)
    if len(result) != len(fields):
        raise ValueError("duplicate field")
    return result


def _ref(item):
    return {k: item.get(k) for k in ("file", "sha256")}


def _report(checks, asset, kind):
    report = _current_path(checks, report_ref(asset, kind))
    if not report:
        return {}
    with report.open("rb") as stream:
        contents = stream.read(HEADER_LIMIT + 1)
    if len(contents) > HEADER_LIMIT:
        return {}
    record = obj(json.loads(contents, object_pairs_hook=_unique))
    dependencies = obj(asset.get("origin")).get("dependencies", [])
    if (record.get("kind") != kind or record.get("status") != "pass"
            or type(record.get("schema_version")) is not int or record["schema_version"] != 1
            or record.get("source") != _ref(asset) or not asset.get("sha256")
            or not isinstance(dependencies, list)
            or record.get("dependencies", []) != [_ref(obj(d)) for d in dependencies]):
        return {}
    return record


def _imported(checks, asset):
    record = _report(checks, asset, "geometry_import")
    return (all(concrete(record.get(key)) for key in ("importer", "importer_version"))
            and all(type(record.get(k)) is int and record[k] >= minimum
                    for k, minimum in (("mesh_count", 1), ("vertex_count", 3), ("face_count", 1))))


def _gltf_document(stream, size, binary):
    """Read all core resource declarations, never just a prefix or the entire GLB payload."""
    length, bin_size = size, 0
    if binary:
        header = stream.read(20)
        length = int.from_bytes(header[12:16], "little")
        if (header[:8] != b"glTF\x02\0\0\0" or int.from_bytes(header[8:12], "little") != size
                or header[16:20] != b"JSON" or length % 4 or length + 20 > size):
            raise ValueError("invalid GLB header")
    if not 0 < length <= GLTF_JSON_LIMIT:
        raise ValueError("use a bounded glTF JSON chunk and separate buffers")
    doc = obj(json.loads(stream.read(length).decode("utf-8-sig"), object_pairs_hook=_unique))
    if binary:
        chunk = stream.read(8)
        if chunk[4:] == b"BIN\0":
            bin_size = int.from_bytes(chunk[:4], "little")
            if bin_size % 4 or stream.tell() + bin_size > size:
                raise ValueError("invalid BIN chunk")
    return doc, bin_size


def _resource_size(uri, parent, dependencies, *, image=False):
    """No fetching. Only data URIs and explicitly hash-checked episode files."""
    if not isinstance(uri, str) or not uri:
        return 0
    if uri[:5].lower() == "data:":
        media, _, payload = uri.partition(",")
        allowed = (r"data:image/[\w.+-]+;base64" if image
                   else r"data:application/(?:octet-stream|gltf-buffer);base64")
        return len(base64.b64decode(payload, validate=True)) if re.fullmatch(allowed, media, re.I) else 0
    name = unquote(uri, errors="strict")
    if (PureWindowsPath(name).anchor or re.search(r"[:\\?#\x00-\x1f]", name)
            or re.search(r"%(?![0-9a-fA-F]{2})", uri)):
        return 0
    return dependencies.get((parent / name).resolve(), 0)


def _gltf(stream, size, binary, path, dependencies):
    """Check core glTF 2 resource bindings. Mesh decoding remains the importer's job."""
    doc, bin_size = _gltf_document(stream, size, binary)
    meshes, buffers, images = doc.get("meshes"), doc.get("buffers"), doc.get("images", [])
    if (obj(doc.get("asset")).get("version") != "2.0"
            or not isinstance(meshes, list)
            or not any(isinstance(obj(m).get("primitives"), list) and m["primitives"] for m in meshes)
            or not isinstance(buffers, list) or not buffers or not isinstance(images, list)):
        return False
    for i, raw in enumerate(buffers):
        buffer = obj(raw)
        length = buffer.get("byteLength")
        if type(length) not in (int, float) or length < 1 or length % 1:
            return False
        if "uri" in buffer:
            if _resource_size(buffer["uri"], path.parent, dependencies) < length:
                return False
        elif i or not length <= bin_size <= length + 3:
            return False
    for image in images:
        if "uri" in obj(image):
            if not _resource_size(image["uri"], path.parent, dependencies, image=True):
                return False
        elif type(obj(image).get("bufferView")) is not int:
            return False
    return True


def native_source(checks, asset, *, planning):
    """Existing source bytes must be current. Only a future plan can omit them."""
    try:
        path = _current_path(checks, asset, planning=planning)
        declared = "geometry_import" in obj(asset.get("origin"))
        if not path or not path.exists():
            return bool(path and planning and not declared)
        suffix, size = Path(asset["file"]).suffix.lower(), path.stat().st_size
        dependencies = {}
        declared_files = obj(asset.get("origin")).get("dependencies", [])
        if not isinstance(declared_files, list):
            return False
        for raw in declared_files:
            dependency = _current_path(checks, obj(raw))
            if not dependency or dependency == path or dependency in dependencies:
                return False
            dependencies[dependency] = dependency.stat().st_size
        imported = declared and _imported(checks, asset)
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
            if suffix in (".gltf", ".glb"):
                return imported and _gltf(stream, size, suffix == ".glb", path, dependencies)
            return imported and _envelope(suffix, stream.read(HEADER_LIMIT), size)
    except (OSError, RuntimeError, ValueError, OverflowError):
        return False


def _scene_driver(checks, ref, *, planning):
    """Screen inert inputs only. Plausible syntax never establishes geometry."""
    try:
        path = _current_path(checks, ref, planning=planning)
        if not path or not path.exists():
            return bool(path and planning)
        with path.open("rb") as stream:
            content = stream.read(DRIVER_LIMIT + 1)
        if not ref.get("sha256") or not content or len(content) > DRIVER_LIMIT or b"\0" in content:
            return False
        suffix = Path(ref["file"]).suffix.lower()
        if suffix == ".py":
            tree = ast.parse(content.decode("utf-8-sig"))
            return any(isinstance(n, ast.Call) and not (isinstance(n.func, ast.Name) and n.func.id == "print")
                       or isinstance(n, (ast.List, ast.Tuple)) and n.elts for n in ast.walk(tree))
        if suffix == ".json":
            value = json.loads(content, object_pairs_hook=_unique)
            if not isinstance(value, (dict, list)):
                return False
            values = value if isinstance(value, list) else (
                v for k, v in value.items() if k not in ("status", "version", "schema_version"))
            return any(type(v) in (int, float) or isinstance(v, (dict, list)) and v for v in values)
        code = re.sub(rb"//[^\n]*|/\*.*?\*/", b"", content, flags=re.S)
        return suffix == ".slang" and bool(re.search(rb"\{[^{};]+;", code))
    except (OSError, RuntimeError, ValueError, SyntaxError, OverflowError):
        return False


def scene_file(asset):
    return concrete(asset.get("file")) and Path(asset["file"]).suffix.lower() in SCENE_SUFFIXES


def procedural_source(checks, asset, *, planning):
    """Require the evaluator's versioned source-to-mesh result, never run a project driver here."""
    origin = obj(asset.get("origin"))
    entry, design = obj(origin.get("entrypoint")), obj(origin.get("design"))
    declared = any(k in origin for k in ("geometry_evaluation", "evaluated_geometry", "geometry_import"))
    future = planning and not declared
    try:
        if (origin.get("category") not in ("self_rendered", "self_designed")
                or origin.get("method") != "procedural_3d" or not concrete(origin.get("entry_version"))
                or not scene_file(entry) or not scene_file(asset)
                or not _current_path(checks, design, planning=future) or not design.get("sha256")
                or design["file"] in (asset["file"], entry["file"])
                or design["sha256"] in (asset.get("sha256"), entry.get("sha256"))
                or not _scene_driver(checks, asset, planning=future)
                or _ref(asset) != _ref(entry) and not _scene_driver(checks, entry, planning=future)):
            return False
        if future:
            return True
        report = _report(checks, asset, "geometry_evaluation")
        geometry = obj(origin.get("evaluated_geometry"))
        if (report.get("asset_id") != asset.get("id") or report.get("entry_version") != origin["entry_version"]
                or report.get("entrypoint") != _ref(entry) or report.get("design") != _ref(design)
                or report.get("inputs") != origin.get("inputs") or not isinstance(origin.get("inputs"), list)
                or not all(concrete(report.get(key)) for key in ("evaluator", "evaluator_version"))
                or report.get("evaluated_geometry") != _ref(geometry)
                or geometry.get("sha256") in (asset["sha256"], entry["sha256"], design["sha256"])):
            return False
        # Opaque exports still require an import record for the exported bytes, not the script.
        return native_source(checks, {**_ref(geometry), "origin": origin}, planning=False)
    except (OSError, RuntimeError, ValueError, OverflowError):
        return False
