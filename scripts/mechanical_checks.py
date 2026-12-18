"""Numerical diagnostics for selected mechanical shots. No rendering or approval."""
import math


def gear_residuals(driver, driven, teeth_in, teeth_out, *, internal=False, carrier=None):
    """Return measured minus expected output displacement in radians per sample.

    Use unwrapped angles about consistently oriented parallel axes during a
    single engagement. Supply carrier angles for an orbiting mesh. This tests
    relative travel only, not starting alignment, geometry, torque or contact.
    """
    if any(type(n) is not int or n <= 0 for n in (teeth_in, teeth_out)):
        raise ValueError("positive integer tooth counts required")
    if type(internal) is not bool:
        raise ValueError("internal must be a boolean")
    a, b = list(driver), list(driven)
    c = [0.] * len(a) if carrier is None else list(carrier)
    if len(a) < 2 or len(a) != len(b) or len(a) != len(c):
        raise ValueError("synchronized tracks with at least two samples required")
    ratio = (1 if internal else -1) * teeth_in / teeth_out
    result = []
    for x, y, z in zip(a, b, c):
        if not all(type(v) in (int, float) and math.isfinite(v) for v in (x, y, z)):
            raise ValueError("finite radian samples required")
        orbit = z - c[0]
        residual = y - b[0] - orbit - ratio * (x - a[0] - orbit)
        if not math.isfinite(residual):
            raise ValueError("non-finite displacement")
        result.append(residual)
    return result


def _surface(obj, graph):
    from mathutils.bvhtree import BVHTree

    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        if mesh is None or not mesh.polygons:
            raise ValueError(f"No evaluated faces for {obj.name}")
        world = evaluated.matrix_world
        vertices = [world @ vertex.co for vertex in mesh.vertices]
        return BVHTree.FromPolygons(vertices, [tuple(face.vertices) for face in mesh.polygons])
    finally:
        evaluated.to_mesh_clear()


def sweep(names, pairs, *, start, end, substeps=1):
    """In Blender, sample selected surfaces and the active camera over [start, end].

    Returns raw surface intersections (including intended contacts) and
    eye-to-surface distance. No claim about solid containment or unsampled time.
    """
    if any(type(v) is not int for v in (start, end, substeps)) or end < start or substeps < 1:
        raise ValueError("inclusive integer frames and positive substeps required")
    names, pairs = tuple(names), tuple(pairs)
    if not names or len(set(names)) != len(names) or not all(isinstance(n, str) and n for n in names):
        raise ValueError("supply distinct mesh names")
    if any(a == b or a not in names or b not in names for a, b in pairs):
        raise ValueError("each pair must name two different selected meshes")

    import bpy

    scene = bpy.context.scene
    objects = {name: scene.objects.get(name) for name in names}
    for name, obj in objects.items():
        if obj is None or obj.type != "MESH":
            raise ValueError(f"Missing scene mesh: {name}")
    original = scene.frame_current, scene.frame_subframe
    closest, hits = None, []
    count = (end - start) * substeps + 1
    try:
        for i in range(count):
            offset, remainder = divmod(i, substeps)
            scene.frame_set(start + offset, subframe=remainder / substeps)
            graph = bpy.context.evaluated_depsgraph_get()
            if scene.camera is None:
                raise ValueError("active camera required")
            eye = scene.camera.evaluated_get(graph).matrix_world.translation.copy()
            frame = start + i / substeps
            surfaces = {n: _surface(obj, graph) for n, obj in objects.items()}
            for name, surface in surfaces.items():
                distance = surface.find_nearest(eye)[3]
                if distance is None or not math.isfinite(distance):
                    raise ValueError(f"No valid nearest surface on {name} at {frame}")
                if closest is None or distance < closest["distance_bu"]:
                    closest = dict(frame=frame, mesh=name, camera=scene.camera.name, distance_bu=distance)
            for a, b in pairs:
                overlap = surfaces[a].overlap(surfaces[b])
                if overlap:
                    hits.append(dict(frame=frame, pair=[a, b], face_pair_count=len(overlap)))
    finally:
        scene.frame_set(original[0], subframe=original[1])
    return dict(start=start, end=end, substeps=substeps, samples=count, meshes=names, pairs=pairs,
                units="Blender units", unit_system=scene.unit_settings.system,
                scale_length=scene.unit_settings.scale_length, nearest_camera_surface=closest,
                surface_overlaps=hits)
