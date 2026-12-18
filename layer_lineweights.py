# Layer Lineweights for IngeTrazo
# GPL-3.0-or-later
import json
import logging
import math
import os

try:
    from PySide6.QtCore import Qt, QPointF, QTimer
    from PySide6.QtGui import (
        QBrush, QColor, QPainter, QPainterPath, QPen)
    from PySide6.QtWidgets import (QGraphicsRectItem,
        QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog,
        QGraphicsLineItem,
        QHBoxLayout, QInputDialog, QLabel, QMessageBox,
        QPushButton,
        QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
        QHeaderView)
except Exception:
    from PyQt6.QtCore import Qt, QPointF, QTimer
    from PyQt6.QtGui import (
        QBrush, QColor, QPainter, QPainterPath, QPen)
    from PyQt6.QtWidgets import (QGraphicsRectItem,
        QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog,
        QGraphicsLineItem,
        QHBoxLayout, QInputDialog, QLabel, QMessageBox,
        QPushButton,
        QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
        QHeaderView)

from pathlib import Path
from tools.base import Tool

try:
    import core.layers as core_layers
except Exception:
    core_layers = None
try:
    import formats.svg_out as svg_out
except Exception:
    svg_out = None

log = logging.getLogger("layer_lineweights")
STANDARD_WEIGHTS_MM = [0.05, 0.09, 0.13, 0.15, 0.18, 0.20,
                       0.25, 0.30, 0.35, 0.40, 0.50, 0.60,
                       0.70, 0.80, 0.90, 1.00, 1.40, 2.00]
DEFAULT_LINEWEIGHT_MM = 0.25
PLUGIN_KEY = "layer_lineweights"
STATE_VERSION = 1


def _document_window(candidate):
    """Top-level IngeTrazo window behind ``candidate``, if any."""
    if candidate is None:
        return None
    try:
        win = candidate.window()
    except Exception:
        return None
    if win is None or not hasattr(win, "documents"):
        return None
    return win


def _window_active_viewport(win):
    if win is None:
        return None
    try:
        return getattr(win, "viewport", None)
    except Exception:
        return None


def _get_layers(scene):
    return list(getattr(scene, "layers", None) or [])


def _layer_name(layer):
    return getattr(layer, "name", None)


def _group_layer(name):
    # Sheet line groups are "<layer>" or "<layer>-PERFIL";
    # stripping at the last hyphen would cut a hyphenated
    # layer name itself.
    text = str(name)
    for suffix in ("-PERFIL", "-CORTE", "-OCULTAS"):
        if text.endswith(suffix):
            return text[:-len(suffix)]
    return text


def _weight_map(scene):
    result = {}
    for layer in _get_layers(scene):
        weight = getattr(layer, "lineweight", None)
        result[_layer_name(layer)] = float(
            weight) if weight else DEFAULT_LINEWEIGHT_MM
    return result


def _color_map(scene):
    result = {}
    for layer in _get_layers(scene):
        colour = None
        if core_layers is not None:
            try:
                colour = core_layers.layer_color(layer)
            except Exception:
                colour = None
        if not colour:
            colour = getattr(layer, "color", None) or (0.1, 0.1, 0.1)
        result[_layer_name(layer)] = tuple(
            float(v) for v in colour[:3])
    return result


def _point(edge_point):
    pos = getattr(edge_point, "position", edge_point)
    if hasattr(pos, "x"):
        return (float(pos.x()), float(pos.y()), float(pos.z()))
    return tuple(float(v) for v in pos[:3])


_selected_segments = []
_hidden_segments = []
_wireframe = False
_viewport = None
_hide_layers = set()
_eye = None



def _edge_visible(edge):
    if _wireframe or _eye is None:
        return True

    faces = list(getattr(edge, "faces", None) or [])
    if not faces:
        return True
    for face in faces:
        pts = [_point(v) for v in list(
            getattr(face, "vertices", None) or [])]
        if len(pts) < 3:
            return True
        ux = [pts[1][i] - pts[0][i] for i in range(3)]
        vx = [pts[2][i] - pts[0][i] for i in range(3)]
        normal = (ux[1] * vx[2] - ux[2] * vx[1],
                  ux[2] * vx[0] - ux[0] * vx[2],
                  ux[0] * vx[1] - ux[1] * vx[0])
        view = [_eye[i] - pts[0][i] for i in range(3)]
        if sum(normal[i] * view[i] for i in range(3)) > 0:
            return True
    return False



_occlusion_cache_key = None
_occlusion_cache_tris = None
_occlusion_edge_cache = {}


def _face_is_front(face, eye):
    pts = [_point(v) for v in list(getattr(face, "vertices", None) or [])]
    if len(pts) < 3:
        return True
    ux = [pts[1][i] - pts[0][i] for i in range(3)]
    vx = [pts[2][i] - pts[0][i] for i in range(3)]
    normal = (ux[1] * vx[2] - ux[2] * vx[1],
              ux[2] * vx[0] - ux[0] * vx[2],
              ux[0] * vx[1] - ux[1] * vx[0])
    view = [eye[i] - pts[0][i] for i in range(3)]
    return sum(normal[i] * view[i] for i in range(3)) > 0


def _is_silhouette(edge):
    faces = list(getattr(edge, "faces", None) or [])
    if len(faces) < 2 or _eye is None:
        return False
    signs = [_face_is_front(face, _eye) for face in faces]
    return any(signs) and not all(signs)


def _ensure_occlusion_cache(scene):
    global _occlusion_cache_key, _occlusion_cache_tris, _occlusion_edge_cache
    if _eye is None or scene is None:
        return None
    section_key = tuple(
        (tuple(round(v, 4) for v in _point(getattr(item, "lo", (0, 0, 0)))),
         tuple(round(v, 4) for v in _point(getattr(item, "hi", (0, 0, 0)))),
         bool(getattr(item, "active", False)))
        for item in list(getattr(scene, "section_boxes", None) or []))
    section_key += tuple(
        (tuple(round(v, 4) for v in _point(getattr(item, "normal", (0, 0, 0)))),
         tuple(round(v, 4) for v in _point(getattr(item, "point", (0, 0, 0)))),
         bool(getattr(item, "active", False)))
        for item in list(getattr(scene, "section_planes", None) or []))
    key = (round(_eye[0], 3), round(_eye[1], 3), round(_eye[2], 3),
           getattr(scene, "version", 0), section_key)
    if key == _occlusion_cache_key and _occlusion_cache_tris is not None:
        return _occlusion_cache_tris
    tris = []

    def add_mesh(mesh):
        for face in list(getattr(mesh, "faces", None) or []):
            pts = [_point(v) for v in list(
                getattr(face, "vertices", None) or [])]
            if len(pts) < 3:
                continue
            centre = tuple(sum(q[j] for q in pts) / len(pts)
                           for j in range(3))
            if _section_clip(scene, (centre, centre)) is None:
                continue
            fid = id(face)
            p0 = pts[0]
            for i in range(1, len(pts) - 1):
                tris.append((fid, p0, pts[i], pts[i + 1]))

    def walk(group):
        if getattr(group, "hidden", False):
            return
        add_mesh(getattr(group, "mesh", None))
        for child in list(getattr(group, "children", None) or []):
            walk(child)

    add_mesh(getattr(scene, "loose_mesh", None))
    for group in list(getattr(scene, "groups", None) or []):
        walk(group)

    _occlusion_cache_key = key
    _occlusion_cache_tris = tris
    _occlusion_edge_cache = {}
    return tris


def _ray_hits_triangle(origin, direction, tri):
    """Möller-Trumbore test: returns True if ray hits triangle strictly between 0 and 1."""
    _fid, v0, v1, v2 = tri
    e1 = (v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2])
    e2 = (v2[0] - v0[0], v2[1] - v0[1], v2[2] - v0[2])
    h = (direction[1] * e2[2] - direction[2] * e2[1],
         direction[2] * e2[0] - direction[0] * e2[2],
         direction[0] * e2[1] - direction[1] * e2[0])
    a = e1[0] * h[0] + e1[1] * h[1] + e1[2] * h[2]
    if -1e-9 < a < 1e-9:
        return False
    f = 1.0 / a
    s = (origin[0] - v0[0], origin[1] - v0[1], origin[2] - v0[2])
    u = f * (s[0] * h[0] + s[1] * h[1] + s[2] * h[2])
    if u < -1e-6 or u > 1.0 + 1e-6:
        return False
    q = (s[1] * e1[2] - s[2] * e1[1],
         s[2] * e1[0] - s[0] * e1[2],
         s[0] * e1[1] - s[1] * e1[0])
    v = f * (direction[0] * q[0] + direction[1] * q[1] + direction[2] * q[2])
    if v < -1e-6 or u + v > 1.0 + 1e-6:
        return False
    t = f * (e2[0] * q[0] + e2[1] * q[1] + e2[2] * q[2])
    return 1e-5 < t < 1.0 - 1e-3


def _point_visible_from_eye(eye, pt, triangles, skip_fids):
    direction = (pt[0] - eye[0], pt[1] - eye[1], pt[2] - eye[2])
    for tri in triangles:
        if tri[0] in skip_fids:
            continue
        if _ray_hits_triangle(eye, direction, tri):
            return False
    return True


def _lerp_pt(p0, p1, t):
    return (p0[0] + (p1[0] - p0[0]) * t,
            p0[1] + (p1[1] - p0[1]) * t,
            p0[2] + (p1[2] - p0[2]) * t)


def _visible_edge_subsegments(scene, edge, segment, samples=8):
    """Split a back-facing boundary edge into camera-visible and occluded sub-segments.

    Cached by (camera_eye, scene.version) so idle 50ms redraws do zero ray-casting.
    """
    tris = _ensure_occlusion_cache(scene)
    if not tris or _eye is None:
        return [], [segment]
    edge_id = id(edge)
    cached = _occlusion_edge_cache.get(edge_id)
    if cached is not None:
        return cached
    skip_fids = {id(f) for f in list(getattr(edge, "faces", None) or [])}
    p0, p1 = segment
    ts = [i / float(samples) for i in range(samples + 1)]
    vis = [_point_visible_from_eye(_eye, _lerp_pt(p0, p1, t), tris, skip_fids)
           for t in ts]

    def refine(ta, va, tb):
        lo, hi = ta, tb
        for _ in range(4):
            mid = 0.5 * (lo + hi)
            vm = _point_visible_from_eye(_eye, _lerp_pt(p0, p1, mid), tris, skip_fids)
            if vm == va:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)

    visible_ranges = []
    hidden_ranges = []
    for i in range(samples):
        ta, tb = ts[i], ts[i + 1]
        va, vb = vis[i], vis[i + 1]
        if va == vb:
            (visible_ranges if va else hidden_ranges).append((ta, tb))
        else:
            tm = refine(ta, va, tb)
            if va:
                visible_ranges.append((ta, tm))
                hidden_ranges.append((tm, tb))
            else:
                hidden_ranges.append((ta, tm))
                visible_ranges.append((tm, tb))

    def merge(ranges):
        if not ranges:
            return []
        merged = [list(ranges[0])]
        for a, b in ranges[1:]:
            if abs(a - merged[-1][1]) < 1e-6:
                merged[-1][1] = b
            else:
                merged.append([a, b])
        return [(_lerp_pt(p0, p1, a), _lerp_pt(p0, p1, b)) for a, b in merged
                if b - a > 1e-4]

    result = (merge(visible_ranges), merge(hidden_ranges))
    _occlusion_edge_cache[edge_id] = result
    return result


def _section_clip(scene, segment):
    first, second = segment
    t0, t1 = 0.0, 1.0
    direction = [second[j] - first[j] for j in range(3)]
    planes = []
    for plane in list(getattr(scene, "section_planes", None) or []):
        if getattr(plane, "active", False):
            planes.append((_point(plane.normal),
                           _point(plane.point)))
    for box in list(getattr(scene, "section_boxes", None) or []):
        if not getattr(box, "active", False):
            continue
        lo, hi = _point(box.lo), _point(box.hi)
        for axis in range(3):
            normal = [0.0, 0.0, 0.0]
            normal[axis] = 1.0
            planes.append((tuple(normal), hi))
            normal[axis] = -1.0
            planes.append((tuple(normal), lo))
    for normal, point in planes:
        denom = sum(direction[j] * normal[j] for j in range(3))
        dist = sum((first[j] - point[j]) * normal[j]
                   for j in range(3))
        if abs(denom) < 1e-12:
            if dist > 0:
                return None
            continue
        t = -dist / denom
        if denom > 0:
            t1 = min(t1, t)
        else:
            t0 = max(t0, t)
        if t0 > t1:
            return None
    return (tuple(first[j] + direction[j] * t0 for j in range(3)),
            tuple(first[j] + direction[j] * t1 for j in range(3)))


def _section_segments(scene):
    """Cross-section outline segments, each with the layer of
    the face that was cut.

    The layer comes from the original reference: the face
    attribute for loose geometry, otherwise the group layer
    (face.layer is None in IngeTrazo), inherited by children.
    Section box faces are clipped to the box, so a box face
    never draws its plane extended past the box.
    """
    planes = []
    for plane in list(getattr(scene, "section_planes", None) or []):
        if getattr(plane, "active", False):
            planes.append((_point(plane.normal),
                           _point(plane.point)))
    for box in list(getattr(scene, "section_boxes", None) or []):
        if not getattr(box, "active", False):
            continue
        lo, hi = _point(box.lo), _point(box.hi)
        for axis in range(3):
            normal = [0.0, 0.0, 0.0]
            normal[axis] = 1.0
            planes.append((tuple(normal), hi))
            normal[axis] = -1.0
            planes.append((tuple(normal), lo))
    if not planes:
        return []

    faces = []

    def add_mesh(mesh, layer):
        for face in list(getattr(mesh, "faces", None) or []):
            attrs = getattr(face, "attrs", None) or {}
            if attrs.get("texture"):
                continue
            faces.append((attrs.get("layer") or layer, face))

    def walk(group, parent_layer):
        if getattr(group, "hidden", False):
            return
        raw = getattr(group, "layer", None)
        layer = raw if isinstance(raw, str) else \
            _layer_name(raw) or parent_layer
        add_mesh(getattr(group, "mesh", None), layer)
        for child in list(getattr(group, "children", None) or []):
            walk(child, layer)

    add_mesh(getattr(scene, "loose_mesh", None), None)
    for group in list(getattr(scene, "groups", None) or []):
        walk(group, None)

    result = []
    seen = set()
    for layer, face in faces:
        pts = [_point(v) for v in list(
            getattr(face, "vertices", None) or [])]
        if len(pts) < 3:
            continue
        for normal, point in planes:
            hits = []
            for i in range(len(pts)):
                a, b = pts[i], pts[(i + 1) % len(pts)]
                da = sum((a[j] - point[j]) * normal[j]
                         for j in range(3))
                db = sum((b[j] - point[j]) * normal[j]
                         for j in range(3))
                hit = None
                if da == 0:
                    hit = a
                elif da * db < 0:
                    t = da / (da - db)
                    hit = tuple(a[j] + (b[j] - a[j]) * t
                                for j in range(3))
                if hit is not None and not any(
                        sum((hit[j] - old[j]) ** 2
                            for j in range(3)) < 1e-18
                        for old in hits):
                    hits.append(hit)
            if len(hits) < 2:
                continue
            # Pair hits along the cut direction so a concave
            # face gives its separate spans, not one span
            # across the notch.
            axis = max(range(3), key=lambda j: abs(
                hits[-1][j] - hits[0][j]))
            hits.sort(key=lambda hit: hit[axis])
            for i in range(0, len(hits) - 1, 2):
                segment = _section_clip(
                    scene, (hits[i], hits[i + 1]))
                if not segment:
                    continue
                key = (layer, tuple(
                    tuple(round(v, 9) for v in end)
                    for end in segment))
                reverse = (layer, (key[1][1], key[1][0]))
                if key in seen or reverse in seen:
                    continue
                seen.add(key)
                result.append((layer, segment))
    return result


def _section_planes(scene):
    planes = []
    for plane in list(getattr(scene, "section_planes", None) or []):
        if getattr(plane, "active", False):
            planes.append((_point(plane.normal),
                           _point(plane.point)))
    for box in list(getattr(scene, "section_boxes", None) or []):
        if not getattr(box, "active", False):
            continue
        lo, hi = _point(box.lo), _point(box.hi)
        for axis in range(3):
            normal = [0.0, 0.0, 0.0]
            normal[axis] = 1.0
            planes.append((tuple(normal), hi))
            normal[axis] = -1.0
            planes.append((tuple(normal), lo))
    return planes


def _plane_basis(normal):
    length = math.sqrt(sum(v * v for v in normal)) or 1.0
    n = tuple(v / length for v in normal)
    axis = max(range(3), key=lambda j: abs(n[j]))
    if abs(n[axis]) > 0.999:
        # Axis-aligned cut: keep the natural plan axes, so a
        # horizontal cut hatches in world x/y at the cut z.
        others = [j for j in range(3) if j != axis]
        u = [0.0, 0.0, 0.0]
        v = [0.0, 0.0, 0.0]
        u[others[0]] = 1.0
        v[others[1]] = 1.0
        return n, tuple(u), tuple(v)
    ref = (0.0, 0.0, 1.0)
    u = (ref[1] * n[2] - ref[2] * n[1],
         ref[2] * n[0] - ref[0] * n[2],
         ref[0] * n[1] - ref[1] * n[0])
    length = math.sqrt(sum(t * t for t in u)) or 1.0
    u = tuple(t / length for t in u)
    v = (n[1] * u[2] - n[2] * u[1],
         n[2] * u[0] - n[0] * u[2],
         n[0] * u[1] - n[1] * u[0])
    return n, u, v


def _chain_rings(segments):
    """Chain cut segments into closed rings by shared ends."""
    def key(point):
        return tuple(round(c, 6) for c in point)
    adjacency = {}
    for index, (a, b) in enumerate(segments):
        adjacency.setdefault(key(a), []).append(index)
        adjacency.setdefault(key(b), []).append(index)
    used = [False] * len(segments)
    rings = []
    for start in range(len(segments)):
        if used[start]:
            continue
        used[start] = True
        ring = [segments[start][0], segments[start][1]]
        while key(ring[-1]) != key(ring[0]):
            nxt = None
            for index in adjacency.get(key(ring[-1]), []):
                if not used[index]:
                    nxt = index
                    break
            if nxt is None:
                break
            used[nxt] = True
            a, b = segments[nxt]
            ring.append(b if key(a) == key(ring[-1]) else a)
        if len(ring) >= 4 and key(ring[-1]) == key(ring[0]):
            rings.append(ring[:-1])
    return rings


def _hatch_groups(scene):
    """Cut contours grouped by layer and by cut plane.

    Grouping by layer alone merged every plane of a section
    box into one bounding box drawn on a mid plane; each
    contour instead keeps its own plane, basis and ring, so
    hatch marks land on the cross-section that was cut.
    """
    planes = _section_planes(scene)
    if not planes:
        return []
    layers = {_layer_name(layer): layer
              for layer in _get_layers(scene)}
    segments = _section_segments(scene)
    # A segment on a box edge lies in two planes; give it to
    # the plane holding most of the contour.
    counts = [0] * len(planes)
    containing = []
    for _name, segment in segments:
        hits = []
        for index, (normal, point) in enumerate(planes):
            if all(abs(sum((end[j] - point[j]) * normal[j]
                           for j in range(3))) < 1e-6
                   for end in segment):
                hits.append(index)
                counts[index] += 1
        containing.append(hits)
    grouped = {}
    for (name, segment), hits in zip(segments, containing):
        if not hits:
            continue
        index = max(hits, key=lambda i: counts[i])
        grouped.setdefault((name, index), []).append(segment)
    result = []
    for (name, index), segs in grouped.items():
        layer = layers.get(name)
        key = getattr(layer, "hatch", None)
        if not key:
            continue
        normal, plane_point = planes[index]
        n, u, v = _plane_basis(normal)
        # Origin at the world origin projected on the cut
        # plane, so a horizontal cut hatches in world x/y
        # coordinates, as the native section fill does.
        dist = sum(n[j] * plane_point[j] for j in range(3))
        point = tuple(n[j] * dist for j in range(3))
        rings = _chain_rings(segs)
        if not rings:
            pts = [end for seg in segs for end in seg]
            lo = [min(p[j] for p in pts) for j in range(3)]
            hi = [max(p[j] for p in pts) for j in range(3)]
            axis = min(range(3), key=lambda j: hi[j] - lo[j])
            others = [j for j in range(3) if j != axis]
            ring = []
            for a, b in ((lo[others[0]], lo[others[1]]),
                         (hi[others[0]], lo[others[1]]),
                         (hi[others[0]], hi[others[1]]),
                         (lo[others[0]], hi[others[1]])):
                pt = [0.0, 0.0, 0.0]
                pt[axis] = (lo[axis] + hi[axis]) / 2
                pt[others[0]], pt[others[1]] = a, b
                ring.append(tuple(pt))
            rings = [ring]
        def to2d(pt):
            d = [pt[j] - point[j] for j in range(3)]
            return (sum(d[j] * u[j] for j in range(3)),
                    sum(d[j] * v[j] for j in range(3)))
        rings2d = [[to2d(pt) for pt in ring] for ring in rings]
        flat = [pt for ring in rings2d for pt in ring]
        box = (min(pt[0] for pt in flat),
               min(pt[1] for pt in flat),
               max(pt[0] for pt in flat),
               max(pt[1] for pt in flat))
        result.append({
            "layer_name": name, "layer": layer, "key": key,
            "normal": n, "point": point, "u": u, "v": v,
            "rings": rings, "rings2d": rings2d, "box": box})
    return result


def _hatch_marks_3d(group):
    """Native hatch marks of one contour, as 3D primitives.

    hatch_marks returns marks extending past the box (the
    caller clips), in lines/dots/circles/polys/closed; all
    of them are converted, not only lines, so patterns such
    as dots or hexagon render too. Yields (kind, points)
    with kind line/poly/dot.
    """
    try:
        import core.hatches as core_hatches
    except Exception:
        return
    layer = group["layer"]
    scale = float(getattr(layer, "hatch_scale", 1.0) or 1.0)
    angle = float(getattr(layer, "hatch_angle", 0.0) or 0.0)
    angles = [angle]
    if getattr(layer, "hatch_cross", False):
        angles.append(angle + 90.0)
    point, u, v = group["point"], group["u"], group["v"]

    def to3d(x, y):
        return tuple(point[j] + u[j] * x + v[j] * y
                     for j in range(3))
    for turn in angles:
        try:
            marks = core_hatches.hatch_marks(
                group["key"], group["box"],
                scale=scale, angle=turn)
        except Exception:
            continue
        for item in marks.get("lines", []) or []:
            try:
                x1, y1, x2, y2 = [float(t) for t in item[:4]]
            except Exception:
                continue
            yield "line", [to3d(x1, y1), to3d(x2, y2)]
        for name in ("polys", "closed"):
            for item in marks.get(name, []) or []:
                try:
                    pts = [to3d(float(x), float(y))
                           for x, y in item]
                except Exception:
                    continue
                if len(pts) >= 2:
                    yield "poly", pts
        for item in marks.get("circles", []) or []:
            try:
                cx, cy, radius = [float(t) for t in item[:3]]
            except Exception:
                continue
            pts = [to3d(cx + radius * math.cos(t),
                        cy + radius * math.sin(t))
                   for t in [i * math.pi / 12
                             for i in range(24)]]
            yield "poly", pts
        for item in marks.get("dots", []) or []:
            try:
                x, y = float(item[0]), float(item[1])
            except Exception:
                continue
            yield "dot", [to3d(x, y)]


def _scene_faces(scene):
    """(layer, points, attrs) for loose and group faces."""
    faces = []

    def add_mesh(mesh, layer):
        for face in list(getattr(mesh, "faces", None) or []):
            attrs = getattr(face, "attrs", None) or {}
            pts = [_point(v) for v in list(
                getattr(face, "vertices", None) or [])]
            if len(pts) >= 3:
                faces.append((attrs.get("layer") or layer,
                              pts, attrs))

    def walk(group, parent_layer):
        if getattr(group, "hidden", False):
            return
        raw = getattr(group, "layer", None)
        layer = raw if isinstance(raw, str) else \
            _layer_name(raw) or parent_layer
        add_mesh(getattr(group, "mesh", None), layer)
        for child in list(getattr(group, "children", None)
                          or []):
            walk(child, layer)

    add_mesh(getattr(scene, "loose_mesh", None), None)
    for group in list(getattr(scene, "groups", None) or []):
        walk(group, None)
    return faces


def _is_layer_hidden(key, hide_layers):
    if key in hide_layers:
        return True
    if key is None and "Layer 0" in hide_layers:
        return True
    return False


def _edge_is_soft(edge):
    """Return True for softened/smoothed edges so curved models do not show segment lines."""
    for attr in ("soft", "smooth", "soften"):
        if getattr(edge, attr, False):
            return True
    attrs = getattr(edge, "attrs", None)
    if isinstance(attrs, dict):
        for key in ("soft", "smooth", "soften", "hidden"):
            if attrs.get(key):
                return True
    return False


def _selected_edge_ids(scene):
    """Collect object ids of selected edges from common IngeTrazo selection containers."""
    ids = set()
    candidates = [getattr(scene, "selected_edges", None)]
    selection = getattr(scene, "selection", None)
    if selection is not None:
        candidates.append(getattr(selection, "edges", None))
        candidates.append(selection)
    for container in candidates:
        if not container:
            continue
        try:
            for item in container:
                ids.add(id(item))
        except TypeError:
            continue
    return ids


def _edge_is_selected(edge, selected_ids):
    return bool(getattr(edge, "selected", False) or id(edge) in selected_ids)


def _collect_segments(scene):
    global _selected_segments, _hidden_segments
    _selected_segments = []
    _hidden_segments = []
    groups = {}
    colors = _color_map(scene)
    selected_ids = _selected_edge_ids(scene)

    def process_edge(edge, fallback_layer, skip_textured=False):
        try:
            segment = (_point(edge.v0), _point(edge.v1))
        except Exception:
            return
        is_selected = _edge_is_selected(edge, selected_ids)
        if is_selected:
            sel_clipped = _section_clip(scene, segment)
            if sel_clipped:
                _selected_segments.append(sel_clipped)
        if getattr(edge, "hidden", False) and not _wireframe:
            return
        if _edge_is_soft(edge) and not _wireframe \
                and not _is_silhouette(edge):
            return
        if skip_textured:
            faces = list(getattr(edge, "faces", None) or [])
            if faces and all(
                    (getattr(face, "attrs", None) or {}).get(
                        "texture") for face in faces):
                return
        edge_layer = getattr(edge, "layer", None)
        key = (edge_layer if isinstance(edge_layer, str)
               else _layer_name(edge_layer) or fallback_layer)
        if not _edge_visible(edge):
            faces = list(getattr(edge, "faces", None) or [])
            if len(faces) == 1 and _eye is not None and not _wireframe:
                vis_subs, hid_subs = _visible_edge_subsegments(scene, edge, segment)
                for sub in vis_subs:
                    clipped = _section_clip(scene, sub)
                    if clipped:
                        groups.setdefault(key, []).append(clipped)
                if not _is_layer_hidden(key, _hide_layers):
                    for sub in hid_subs:
                        _hidden_segments.append((key, sub))
                return
            if not _is_layer_hidden(key, _hide_layers):
                _hidden_segments.append((key, segment))
            return
        clipped = _section_clip(scene, segment)
        if clipped:
            groups.setdefault(key, []).append(clipped)

    def walk(group):
        layer = getattr(group, "layer", None)
        name = layer if isinstance(layer, str) else _layer_name(layer)
        mesh = getattr(group, "mesh", None)
        if getattr(group, "hidden", False):
            return
        for edge in list(getattr(mesh, "edges", None) or []):
            process_edge(edge, name, skip_textured=True)
        for child in list(getattr(group, "children", None) or []):
            walk(child)

    for group in list(getattr(scene, "groups", None) or []):
        walk(group)
    loose = getattr(scene, "loose_mesh", None)
    for edge in list(getattr(loose, "edges", None) or []):
        process_edge(edge, None, skip_textured=False)
    linetypes = {_layer_name(layer): str(
        getattr(layer, "linetype", "") or "").upper()
        for layer in _get_layers(scene)}
    return [(name, segs, linetypes.get(name, "SOLID"),
             colors.get(name, (0.1, 0.1, 0.1)))
            for name, segs in groups.items()]


_DXF_LINETYPES = {
    "": "CONTINUOUS", "SOLID": "CONTINUOUS",
    "CONTINUOUS": "CONTINUOUS", "CONTINUA": "CONTINUOUS",
    "DASHED": "DASHED", "DASH": "DASHED", "HIDDEN": "DASHED",
    "OCULTA": "DASHED", "TRACEJADA": "DASHED",
    "DOT": "DOT", "DOTTED": "DOT", "PONTILHADA": "DOT",
    "DASHDOT": "DASHDOT", "DASH_DOT": "DASHDOT",
    "CENTER": "CENTER", "CENTRE": "CENTER",
    "CENTERLINE": "CENTER", "CENTRO": "CENTER",
    "PHANTOM": "PHANTOM", "DIVIDE": "DIVIDE",
    "BORDER": "BORDER",
}

# Pattern lengths are in drawing units. The export uses screen
# pixel coordinates, so patterns are sized for that space;
# sub-unit patterns would render as a solid line.
_DXF_PATTERNS = [
    ("CONTINUOUS", []),
    ("DASHED", [12.0, -6.0]),
    ("DOT", [0.0, -6.0]),
    ("DASHDOT", [12.0, -6.0, 0.0, -6.0]),
    ("CENTER", [30.0, -6.0, 6.0, -6.0]),
    ("PHANTOM", [30.0, -6.0, 6.0, -6.0, 6.0, -6.0]),
    ("DIVIDE", [12.0, -6.0, 0.0, -6.0, 0.0, -6.0]),
    ("BORDER", [12.0, -6.0, 12.0, -6.0, 0.0, -6.0]),
]


def _dxf_linetype(raw):
    key = str(raw or "").strip().upper().replace("-", "_") \
        .replace(" ", "_")
    return _DXF_LINETYPES.get(key, "CONTINUOUS")


def _dxf_layer_name(name):
    cleaned = "".join(
        "_" if char in '<>/\\":;?*|=\x60' else char
        for char in str(name or "0")).strip()
    return cleaned or "0"


def _aci_color(rgb):
    """Nearest basic AutoCAD Colour Index, as a fallback for
    readers that ignore the 420 true colour."""
    r, g, b = (max(0.0, min(1.0, float(v))) for v in rgb[:3])
    palette = {
        1: (1, 0, 0), 2: (1, 1, 0), 3: (0, 1, 0),
        4: (0, 1, 1), 5: (0, 0, 1), 6: (1, 0, 1),
        7: (1, 1, 1), 8: (0.5, 0.5, 0.5),
        9: (0.75, 0.75, 0.75), 250: (0.2, 0.2, 0.2),
        251: (0.32, 0.32, 0.32), 252: (0.45, 0.45, 0.45),
        253: (0.58, 0.58, 0.58), 254: (0.71, 0.71, 0.71),
        255: (0.84, 0.84, 0.84),
    }
    return min(palette, key=lambda code: sum(
        (a - c) ** 2 for a, c in zip((r, g, b), palette[code])))


def _true_color(rgb):
    return (int(round(max(0.0, min(1.0, rgb[0])) * 255)) << 16) \
        + (int(round(max(0.0, min(1.0, rgb[1])) * 255)) << 8) \
        + int(round(max(0.0, min(1.0, rgb[2])) * 255))


def export_dxf_with_lineweights(path, scene, viewport=None,
                                section_inherit=True,
                                section_color=(1.0, 0.0, 0.0),
                                section_width=0.50,
                                layer_colors=None):
    """Write the current view as an R2000 (AC1015) DXF.

    The header version matters: without it readers assume R12
    and drop the 420 true colour and 370 lineweight. Every
    linetype named by a layer or entity is defined in the
    LTYPE table, and colours carry both 62 (ACI) and 420.
    """
    weights = _weight_map(scene)
    colors = _color_map(scene)
    collected = _collect_segments(scene)
    hidden_by_layer = {}
    for layer_name, segment in _hidden_segments:
        clipped = _section_clip(scene, segment)
        if clipped:
            hidden_by_layer.setdefault(layer_name, []).append(
                clipped)
    for layer_name, segs in hidden_by_layer.items():
        collected.append((layer_name, segs, "DASHED",
                          colors.get(layer_name,
                                     (0.5, 0.5, 0.5))))
    # Cross-section outline: inherited from the cut layer, or
    # the user colour and width on its own DXF layer. The
    # collected tuples carry colour but not width, so the
    # user width travels in weights under that layer name.
    section_by_layer = {}
    for layer_name, segment in _section_segments(scene):
        if section_inherit:
            name = layer_name
            rgb = (layer_colors or {}).get(
                layer_name, colors.get(
                    layer_name, section_color))
        else:
            name = "Cross-section"
            rgb = section_color
            weights[name] = section_width
        section_by_layer.setdefault(
            (name, rgb), []).append(segment)
    for (name, rgb), segs in section_by_layer.items():
        collected.append((name, segs, "CONTINUOUS", rgb))

    # Project first, so entity handles and the handseed are
    # known before the header is written.
    entities = []
    for name, segs, ltype, rgb in collected:
        dxf_name = _dxf_layer_name(name)
        code = int(round(weights.get(
            name, 0.50 if name is None
            else DEFAULT_LINEWEIGHT_MM) * 100))
        for first, second in segs:
            if viewport is not None:
                try:
                    import numpy
                    proj = viewport.world_to_pixels(
                        numpy.array([first, second], dtype=float))
                    px, py, front = proj
                    if not (front[0] and front[1]):
                        continue
                    first = (float(px[0]), -float(py[0]), 0.0)
                    second = (float(px[1]), -float(py[1]), 0.0)
                except Exception:
                    pass
            entities.append((dxf_name, _dxf_linetype(ltype),
                             rgb, code, first, second))

    layer_rows = [("0", (0.1, 0.1, 0.1), "CONTINUOUS", 50)]
    seen = {"0"}
    if not section_inherit and section_by_layer:
        layer_rows.append((
            "Cross-section", section_color, "CONTINUOUS",
            int(round(section_width * 100))))
        seen.add("Cross-section")
    for layer in _get_layers(scene):
        name = _layer_name(layer)
        dxf_name = _dxf_layer_name(name)
        if dxf_name in seen:
            continue
        seen.add(dxf_name)
        layer_rows.append((
            dxf_name, colors.get(name, (0.1, 0.1, 0.1)),
            _dxf_linetype(getattr(layer, "linetype", "")),
            int(round(weights.get(
                name, DEFAULT_LINEWEIGHT_MM) * 100))))

    handle = [0x10]

    def next_handle():
        handle[0] += 1
        return "%X" % handle[0]

    # Reserve handles: tables, records, blocks, entities.
    table_handles = {}
    for table in ("VPORT", "LTYPE", "LAYER", "STYLE", "VIEW",
                  "UCS", "APPID", "DIMSTYLE", "BLOCK_RECORD"):
        table_handles[table] = next_handle()
    ltype_handles = [(name, pattern, next_handle())
                     for name, pattern in _DXF_PATTERNS]
    layer_handles = [(row, next_handle()) for row in layer_rows]
    style_handle = next_handle()
    appid_handle = next_handle()
    dimstyle_handle = next_handle()
    vport_handle = next_handle()
    model_record = next_handle()
    paper_record = next_handle()
    model_block = next_handle()
    model_endblk = next_handle()
    paper_block = next_handle()
    paper_endblk = next_handle()
    entity_handles = [next_handle() for _ in entities]
    handseed = "%X" % (handle[0] + 1)

    lines = []

    def add(*pairs):
        for code, value in pairs:
            lines.append(str(code))
            lines.append(str(value))

    add((0, "SECTION"), (2, "HEADER"),
        (9, "$ACADVER"), (1, "AC1015"),
        (9, "$DWGCODEPAGE"), (3, "ANSI_1252"),
        (9, "$HANDSEED"), (5, handseed),
        (9, "$LTSCALE"), (40, "1.0"),
        (9, "$LWDISPLAY"), (290, "1"),
        (9, "$INSUNITS"), (70, "0"),
        (9, "$MEASUREMENT"), (70, "1"),
        (0, "ENDSEC"),
        (0, "SECTION"), (2, "TABLES"))

    def table(name, count):
        add((0, "TABLE"), (2, name),
            (5, table_handles[name]), (330, "0"),
            (100, "AcDbSymbolTable"), (70, count))

    table("VPORT", 1)
    add((0, "VPORT"), (5, vport_handle),
        (330, table_handles["VPORT"]),
        (100, "AcDbSymbolTableRecord"),
        (100, "AcDbViewportTableRecord"), (2, "*Active"),
        (70, "0"), (10, "0.0"), (20, "0.0"),
        (11, "1.0"), (21, "1.0"), (12, "0.0"), (22, "0.0"),
        (13, "0.0"), (23, "0.0"), (14, "0.5"), (24, "0.5"),
        (15, "0.5"), (25, "0.5"), (16, "0.0"), (26, "0.0"),
        (36, "1.0"), (17, "0.0"), (27, "0.0"), (37, "0.0"),
        (40, "1000.0"), (41, "1.34"), (42, "50.0"),
        (43, "0.0"), (44, "0.0"), (50, "0.0"), (51, "0.0"),
        (71, "0"), (72, "1000"), (73, "1"), (74, "3"),
        (75, "0"), (76, "0"), (77, "0"), (78, "0"),
        (281, "0"), (65, "0"), (146, "0.0"),
        (0, "ENDTAB"))

    table("LTYPE", len(ltype_handles))
    for name, pattern, record in ltype_handles:
        add((0, "LTYPE"), (5, record),
            (330, table_handles["LTYPE"]),
            (100, "AcDbSymbolTableRecord"),
            (100, "AcDbLinetypeTableRecord"),
            (2, name), (70, "0"), (3, name), (72, "65"),
            (73, len(pattern)),
            (40, sum(abs(v) for v in pattern)))
        for value in pattern:
            add((49, value), (74, "0"))
    add((0, "ENDTAB"))

    table("LAYER", len(layer_handles))
    for (name, rgb, ltype, code), record in layer_handles:
        add((0, "LAYER"), (5, record),
            (330, table_handles["LAYER"]),
            (100, "AcDbSymbolTableRecord"),
            (100, "AcDbLayerTableRecord"),
            (2, name), (70, "0"),
            (62, _aci_color(rgb)), (420, _true_color(rgb)),
            (6, ltype), (370, code))
    add((0, "ENDTAB"))

    table("STYLE", 1)
    add((0, "STYLE"), (5, style_handle),
        (330, table_handles["STYLE"]),
        (100, "AcDbSymbolTableRecord"),
        (100, "AcDbTextStyleTableRecord"),
        (2, "Standard"), (70, "0"), (40, "0.0"), (41, "1.0"),
        (50, "0.0"), (71, "0"), (42, "2.5"), (3, "txt"),
        (4, ""), (0, "ENDTAB"))
    table("VIEW", 0)
    add((0, "ENDTAB"))
    table("UCS", 0)
    add((0, "ENDTAB"))
    table("APPID", 1)
    add((0, "APPID"), (5, appid_handle),
        (330, table_handles["APPID"]),
        (100, "AcDbSymbolTableRecord"),
        (100, "AcDbRegAppTableRecord"),
        (2, "ACAD"), (70, "0"), (0, "ENDTAB"))
    table("DIMSTYLE", 1)
    add((100, "AcDbDimStyleTable"),
        (0, "DIMSTYLE"), (105, dimstyle_handle),
        (330, table_handles["DIMSTYLE"]),
        (100, "AcDbSymbolTableRecord"),
        (100, "AcDbDimStyleTableRecord"),
        (2, "Standard"), (70, "0"), (0, "ENDTAB"))
    table("BLOCK_RECORD", 2)
    for record, name in ((model_record, "*Model_Space"),
                         (paper_record, "*Paper_Space")):
        add((0, "BLOCK_RECORD"), (5, record),
            (330, table_handles["BLOCK_RECORD"]),
            (100, "AcDbSymbolTableRecord"),
            (100, "AcDbBlockTableRecord"), (2, name))
    add((0, "ENDTAB"), (0, "ENDSEC"),
        (0, "SECTION"), (2, "BLOCKS"))
    for record, block, endblk, name in (
            (model_record, model_block, model_endblk,
             "*Model_Space"),
            (paper_record, paper_block, paper_endblk,
             "*Paper_Space")):
        add((0, "BLOCK"), (5, block), (330, record),
            (100, "AcDbEntity"), (8, "0"),
            (100, "AcDbBlockBegin"), (2, name), (70, "0"),
            (10, "0.0"), (20, "0.0"), (30, "0.0"),
            (3, name), (1, ""),
            (0, "ENDBLK"), (5, endblk), (330, record),
            (100, "AcDbEntity"), (8, "0"),
            (100, "AcDbBlockEnd"))
    add((0, "ENDSEC"),
        (0, "SECTION"), (2, "ENTITIES"))
    for entity, record in zip(entities, entity_handles):
        name, ltype, rgb, code, first, second = entity
        add((0, "LINE"), (5, record), (330, model_record),
            (100, "AcDbEntity"), (8, name), (6, ltype),
            (62, _aci_color(rgb)), (420, _true_color(rgb)),
            (370, code), (100, "AcDbLine"),
            (10, first[0]), (20, first[1]), (30, first[2]),
            (11, second[0]), (21, second[1]),
            (31, second[2]))
    add((0, "ENDSEC"), (0, "EOF"))
    with open(path, "w", encoding="cp1252",
              errors="replace") as handle_file:
        handle_file.write("\n".join(lines) + "\n")
    return len(entities)


class _App:
    """Scene/viewport resolved at action time.

    Never pinned to the viewport captured when the panel was built:
    several projects can be open in the same window, and every
    action (Refresh, table edits, export, overlay) belongs to the
    document in front."""

    def __init__(self, app=None, viewport=None):
        self._app = app
        self._viewport = viewport

    @property
    def viewport(self):
        # Inside the app the window's active viewport always wins,
        # even when there is none right now (workspace): returning
        # the viewport captured at setup would draw the wrong file.
        win = _document_window(self._viewport)
        if win is not None:
            return _window_active_viewport(win)
        if self._app is not None:
            try:
                active = getattr(self._app, "viewport", None)
            except Exception:
                active = None
            if active is not None:
                return active
        return self._viewport

    @property
    def scene(self):
        viewport = self.viewport
        scene = getattr(viewport, "scene", None)
        if scene is not None:
            return scene
        if self._app is not None:
            try:
                return getattr(self._app, "scene", None)
            except Exception:
                return None
        return None

    def world_to_pixels(self, points):
        viewport = self.viewport
        try:
            import numpy
            points = numpy.array(points, dtype=float)
        except Exception:
            pass
        if viewport is None:
            return []
        result = viewport.world_to_pixels(points)
        # NumPy (px, py, in_front) arrays to triples.
        try:
            px, py, in_front = result
            return [(float(px[i]), float(py[i]), bool(in_front[i]))
                    for i in range(len(px))]
        except Exception:
            return result



class _OverlayWidget(QWidget):
    def __init__(self, panel, parent):
        super().__init__(parent)
        self._panel = panel
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

    def paintEvent(self, event):
        painter = QPainter(self)
        self._panel.draw_overlay(self.parent(), painter)
        painter.end()


class LayerLineweightsPanel(QWidget):
    def __init__(self, app=None, viewport=None):
        super().__init__()
        self._app = _App(app, viewport)
        self._state_key = PLUGIN_KEY
        try:
            key = getattr(app, "key", None)
        except Exception:
            key = None
        if key:
            self._state_key = str(key)
        self.enabled = True
        self.use_layer_colors = True
        self.wireframe = False
        self.px_per_mm = 2.0
        self._no_layer_weight = 0.50
        self._hidden_layers = set()
        self.section_inherit = True
        self.section_color = (1.0, 0.0, 0.0)
        self.section_width = 0.50
        self._layer_colors = {}
        self._layer_scales = {}
        self._hide_known = set()
        self._bound_scene = None
        self._building = False
        self._loading_state = False
        self._build()
        self.refresh()
        self._register_overlay()
        if svg_out is not None:
            self._hook_svg_pens()

    def _sync_overlay(self):
        """Keep the overlay child on the active document's viewport."""
        viewport = self._app.viewport
        overlay = getattr(self, "_overlay_widget", None)
        if viewport is None:
            if overlay is not None:
                try:
                    overlay.hide()
                except Exception:
                    pass
            return None
        if overlay is None:
            overlay = _OverlayWidget(self, viewport)
            self._overlay_widget = overlay
            try:
                overlay.setGeometry(viewport.rect())
            except Exception:
                pass
            overlay.show()
            overlay.raise_()
            return viewport
        try:
            parent = overlay.parentWidget()
        except Exception:
            parent = None
        if parent is not viewport:
            # Another project came to the front: follow it, or its
            # canvas would be left without the plugin drawing.
            try:
                overlay.setParent(viewport)
                overlay.show()
            except Exception:
                pass
        try:
            if overlay.geometry() != viewport.rect():
                overlay.setGeometry(viewport.rect())
            overlay.raise_()
            overlay.update()
        except Exception:
            pass
        return viewport

    def _register_overlay(self):
        self._sync_overlay()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._follow_view)
        self._timer.start(50)

    def _section_active(self):
        scene = self._app.scene
        return any(getattr(item, "active", False)
                   for item in list(getattr(
                       scene, "section_planes", None) or [])
                   + list(getattr(
                       scene, "section_boxes", None) or []))

    def _hidden_wanted(self):
        # Native OCULTAS is frame-wide and unclipped, so it is
        # wanted only with a real layer unchecked and no
        # section active; otherwise it must stay off, or the
        # native canvas and exports show hidden lines past
        # the cut and under Render hide.
        return any(
            _layer_name(layer) not in self._hidden_layers
            for layer in _get_layers(self._app.scene)
            if _layer_name(layer) not in (None, "Layer 0"))

    def _sheet_hidden(self, composer, frame, groups):
        """Hidden sheet rows the plugin itself must draw.

        The rows come from the native OCULTAS group, which
        exists only while frame.hidden_lines is on; the
        model-segment difference is only a fallback, because
        the visible groups already cover every model segment.
        No hidden rows while a section is active: OCULTAS is
        not clipped by the cut, so it would show past it.
        Returns (styled, rows): styled holds only the rows
        inherited by a Render-hide-unchecked layer, with its
        colour and weight; rows holds every OCULTAS row, so
        the caller can hide the native solid item of each
        one, including rows dropped here because their layer
        has Render hide checked. Without that, a dropped row
        stayed on the sheet as a native solid line.
        """
        scene = self._app.scene
        unchecked = [
            _layer_name(layer)
            for layer in _get_layers(scene)
            if _layer_name(layer) not in (None, "Layer 0")
            and _layer_name(layer) not in self._hidden_layers]
        if not unchecked:
            return [], []
        visible = set()
        for group in groups:
            if "OCULT" in str(group[0]):
                continue
            for row in group[1]:
                visible.add(tuple(
                    round(float(v), 4) for v in row))
        rows = []
        for group in groups:
            if "OCULT" in str(group[0]):
                rows.extend(list(group[1]))
        if not rows:
            rows = [row for row in
                    composer.model_view_segments(frame)
                    if tuple(round(float(v), 4) for v in row)
                    not in visible]
        # Inherit colour/weight from the layer whose visible
        # endpoints come closest to BOTH ends of the row:
        # OCULTAS rows carry no layer, but a hidden edge
        # shares vertices with visible edges of its own
        # layer. Scoring one end only let a vertex shared
        # with another layer steal the row, or drop it when
        # that other layer came first. An exact tie between
        # layers is ambiguous (coincident vertices at both
        # ends), so the row is dropped rather than painted
        # in a colour that may belong to another layer.
        anchors = {}
        for group in groups:
            if "OCULT" in str(group[0]) or len(group) < 4:
                continue
            layer = _group_layer(group[0])
            points = anchors.setdefault(layer, [])
            for row in group[1]:
                points.append((row[0], row[1]))
                points.append((row[2], row[3]))
        colors = _color_map(scene)
        weights = _weight_map(scene)
        styled = []
        for row in rows:
            scores = []
            for layer, points in anchors.items():
                score = (
                    min((x - row[0]) ** 2 + (y - row[1]) ** 2
                        for x, y in points)
                    + min((x - row[2]) ** 2 + (y - row[3]) ** 2
                          for x, y in points))
                scores.append((score, layer))
            if not scores:
                continue
            scores.sort(key=lambda item: item[0])
            if len(scores) > 1 and \
                    scores[1][0] - scores[0][0] < 1e-12:
                continue
            best = scores[0][1]
            if best not in unchecked:
                continue
            styled.append((row, self._layer_colors.get(
                best, colors.get(best, (0.5, 0.5, 0.5))),
                weights.get(best, 0.25)))
        return styled, rows

    def _draw_sheet_lines(self, composer, canvas):
        for item in list(getattr(self, "_sheet_items", [])):
            try:
                canvas.removeItem(item)
            except Exception:
                pass
        self._sheet_items = []
        self._sheet_children = []
        weights = _weight_map(self._app.scene)
        for frame in list(getattr(
                getattr(composer, "comp", None), "frames", None)
                or []):
            wanted = self._hidden_wanted()
            if frame.hidden_lines != wanted:
                frame.hidden_lines = wanted
                refresh = getattr(
                    composer, "refresh_all_frames", None)
                if callable(refresh):
                    refresh()
            try:
                groups = composer.frame_line_groups(frame)
            except Exception:
                continue
            # One clip per frame, not one per segment: every
            # plugin line in the sheet, visible or hidden
            # dashed, must respect the frame margin. The
            # clip itself carries the high Z value, because
            # a child's Z value is only local to its parent;
            # with the clip at Z 0 the whole subtree could
            # fall under native composer items.
            clip = QGraphicsRectItem(
                frame.x_mm, frame.y_mm,
                frame.w_mm, frame.h_mm)
            clip.setFlag(
                clip.GraphicsItemFlag.ItemClipsChildrenToShape)
            clip.setPen(QPen(Qt.PenStyle.NoPen))
            clip.setBrush(QBrush(Qt.BrushStyle.NoBrush))
            clip.setZValue(100)
            canvas.addItem(clip)
            self._sheet_items.append(clip)
            for group in groups:
                # OCULTAS is drawn once, by _sheet_hidden
                # below, with the unchecked layer colour and
                # weight; drawing it here too doubled it at
                # the default weight.
                if len(group) < 4:
                    continue
                name, array, linetype, rgb = group[:4]
                layer = _group_layer(name)
                pen = QPen(QColor.fromRgbF(*rgb),
                           weights.get(layer, 0.25) * 0.25)
                if str(linetype).upper() == "DASHED":
                    # Qt dash values are multiples of the
                    # pen width, so quartering the width
                    # alone would also quarter the dash
                    # and fuse it; x4 keeps the dash
                    # length it had before the thinning.
                    pen.setDashPattern([16.0, 12.0])
                for row in array:
                    item = QGraphicsLineItem(
                        frame.x_mm + frame.w_mm / 2 + row[0] * 1000.0 / frame.scale_n,
                        frame.y_mm + frame.h_mm / 2 - row[1] * 1000.0 / frame.scale_n,
                        frame.x_mm + frame.w_mm / 2 + row[2] * 1000.0 / frame.scale_n,
                        frame.y_mm + frame.h_mm / 2 - row[3] * 1000.0 / frame.scale_n)
                    item.setPen(pen)
                    item.setZValue(1)
                    # Parenting to the clip puts the item in
                    # the canvas; adding it to the canvas as
                    # well is at best a warning every redraw.
                    item.setParentItem(clip)
                    self._sheet_children.append(item)
            try:
                rows, all_rows = self._sheet_hidden(
                    composer, frame, groups)
                # Native items are hidden for every OCULTAS
                # row, not only the styled ones: a row dropped
                # because its layer has Render hide checked
                # must not stay as a native solid line.
                placed = [(
                    frame.x_mm + frame.w_mm / 2
                    + row[0] * 1000.0 / frame.scale_n,
                    frame.y_mm + frame.h_mm / 2
                    - row[1] * 1000.0 / frame.scale_n,
                    frame.x_mm + frame.w_mm / 2
                    + row[2] * 1000.0 / frame.scale_n,
                    frame.y_mm + frame.h_mm / 2
                    - row[3] * 1000.0 / frame.scale_n)
                    for row in all_rows]
                for row, rgb, weight in rows:
                    # Quarter of the thinned hidden
                    # weight shown before, not of the
                    # full layer weight.
                    pen = QPen(QColor.fromRgbF(*rgb),
                               min(weight, 0.5) * 0.25)
                    pen.setDashPattern([16.0, 12.0])
                    coords = (
                        frame.x_mm + frame.w_mm / 2
                        + row[0] * 1000.0 / frame.scale_n,
                        frame.y_mm + frame.h_mm / 2
                        - row[1] * 1000.0 / frame.scale_n,
                        frame.x_mm + frame.w_mm / 2
                        + row[2] * 1000.0 / frame.scale_n,
                        frame.y_mm + frame.h_mm / 2
                        - row[3] * 1000.0 / frame.scale_n)
                    item = QGraphicsLineItem(*coords)
                    item.setPen(pen)
                    item.setZValue(0)
                    item.setParentItem(clip)
                    self._sheet_children.append(item)
                # Turning hidden_lines on also makes the
                # composer draw OCULTAS itself, solid, under
                # the dashes, filling the gaps. Hide native
                # line items matching a hidden segment; the
                # plugin dashed item stays on top.
                own = set(map(id, self._sheet_items)) | set(
                    map(id, self._sheet_children))
                for item in list(canvas.items()):
                    if id(item) in own:
                        continue
                    line = getattr(item, "line", None)
                    if not callable(line):
                        continue
                    try:
                        seg = line()
                        got = (seg.x1(), seg.y1(),
                               seg.x2(), seg.y2())
                    except Exception:
                        continue
                    for coords in placed:
                        rev = (coords[2], coords[3],
                               coords[0], coords[1])
                        if all(abs(a - b) < 0.02 for a, b
                               in zip(got, coords)) or \
                                all(abs(a - b) < 0.02
                                    for a, b in zip(got, rev)):
                            try:
                                item.setVisible(False)
                            except Exception:
                                pass
                            break
            except Exception:
                pass


    def _hook_composer(self, composer):
        # A recreated panel must replace the panel captured by an
        # earlier hook, or exports keep stale scene weights.
        composer._llw_panel = self
        if getattr(composer, "_llw_hooked", False):
            return
        composer._llw_hooked = True
        original = composer.export_frame_svg

        def export_frame_svg(frame, path, faces=None,
                             paper=None, builder=None):
            panel = getattr(composer, "_llw_panel", None)
            wanted = panel._hidden_wanted() \
                if panel is not None else False
            if getattr(frame, "hidden_lines", False) != wanted:
                frame.hidden_lines = wanted
                refresh = getattr(
                    composer, "refresh_all_frames", None)
                if callable(refresh):
                    refresh()
            try:
                groups = composer.frame_line_groups(frame)
            except Exception:
                groups = []
            # Native export with hidden_lines off, or it writes
            # its own solid OCULTAS under the plugin dashes;
            # the plugin adds the dashed rows below.
            frame.hidden_lines = False
            try:
                result = original(
                    frame, path, faces, paper, builder)
            finally:
                frame.hidden_lines = wanted
            try:
                text = Path(path).read_text()
                weights = _weight_map(panel._app.scene)
                lines = []
                for group in groups:
                    if len(group) < 4:
                        continue
                    name, array, linetype, rgb = group[:4]
                    layer = _group_layer(name)
                    color = "rgb(%d,%d,%d)" % tuple(
                        int(c * 255) for c in rgb[:3])
                    dash = (' stroke-dasharray="6,4"'
                            if str(linetype).upper() == "DASHED"
                            else "")
                    for row in array:
                        lines.append(
                            '<line x1="%.3f" y1="%.3f" '
                            'x2="%.3f" y2="%.3f" stroke="%s" '
                            'stroke-width="%.3f"%s/>'
                            % (frame.x_mm + frame.w_mm / 2
                               + row[0] * 1000 / frame.scale_n,
                               frame.y_mm + frame.h_mm / 2
                               - row[1] * 1000 / frame.scale_n,
                               frame.x_mm + frame.w_mm / 2
                               + row[2] * 1000 / frame.scale_n,
                               frame.y_mm + frame.h_mm / 2
                               - row[3] * 1000 / frame.scale_n,
                               color,
                               weights.get(layer, 0.25)
                               * 0.25, dash))
                rows, _all_rows = panel._sheet_hidden(
                    composer, frame, groups)
                for row, rgb, weight in rows:
                    color = "rgb(%d,%d,%d)" % tuple(
                        int(c * 255) for c in rgb[:3])
                    lines.append(
                        '<line x1="%.3f" y1="%.3f" '
                        'x2="%.3f" y2="%.3f" stroke="%s" '
                        'stroke-width="%.3f" '
                        'stroke-dasharray="6,4"/>'
                        % (frame.x_mm + frame.w_mm / 2
                           + row[0] * 1000 / frame.scale_n,
                           frame.y_mm + frame.h_mm / 2
                           - row[1] * 1000 / frame.scale_n,
                           frame.x_mm + frame.w_mm / 2
                           + row[2] * 1000 / frame.scale_n,
                           frame.y_mm + frame.h_mm / 2
                           - row[3] * 1000 / frame.scale_n,
                           color,
                           min(weight, 0.5) * 0.25))
                # The exported lines obey the same frame
                # margin as the sheet canvas.
                clipped = (
                    '<defs><clipPath id="llw-frame-clip">'
                    '<rect x="%.3f" y="%.3f" width="%.3f" '
                    'height="%.3f"/></clipPath></defs>'
                    '<g clip-path="url(#llw-frame-clip)">'
                    % (frame.x_mm, frame.y_mm,
                       frame.w_mm, frame.h_mm)
                    + "\n".join(lines) + "</g>")
                text = text.replace(
                    "</svg>", clipped + "</svg>")
                Path(path).write_text(text)
            except Exception:
                pass
            return result

        composer.export_frame_svg = export_frame_svg
        original_pdf = composer.export_pdf

        def export_pdf(path):
            panel = getattr(composer, "_llw_panel", None)
            panel._draw_sheet_lines(composer, composer.canvas)
            from PySide6.QtCore import QRectF
            from PySide6.QtGui import (
                QPainter as _QP, QPdfWriter, QPageSize)
            writer = QPdfWriter(path)
            writer.setPageSize(QPageSize(
                QPageSize.PageSizeId.A4))
            painter = _QP(writer)
            composer.canvas.render(
                painter,
                QRectF(0, 0, writer.width(), writer.height()),
                composer.canvas.sceneRect())
            painter.end()

        composer.export_pdf = export_pdf

    def _ensure_active_document(self):
        """Bring the table, controls and state of the document in
        front when the window switched projects."""
        try:
            scene = self._app.scene
        except Exception:
            scene = None
        if scene is getattr(self, "_bound_scene", None):
            return False
        if scene is None and getattr(self, "_bound_scene", None) is None:
            return False
        try:
            self.refresh()
        except Exception:
            log.exception(
                "Layer Lineweights: could not follow the active document")
        return True

    def _on_document_changed(self):
        """Hook for app.on_document_changed / window documentChanged."""
        try:
            self._ensure_active_document()
            self._sync_overlay()
        except Exception:
            log.exception("Layer Lineweights: document change failed")

    def _follow_view(self):
        self._ensure_active_document()
        scene = self._app.scene
        if scene is not getattr(self, "_bound_scene", None) or \
                len(_get_layers(scene)) != self._table.rowCount():
            self.refresh()
        viewport = self._sync_overlay()
        if viewport is None:
            return
        try:
            composer = getattr(
                viewport.window(), "_composer", None)
            check = getattr(composer, "layer_colours_check", None)
            if check is not None and not check.isChecked():
                check.setChecked(True)
                refresh = getattr(
                    composer, "refresh_all_frames", None)
                if callable(refresh):
                    refresh()
            comp = getattr(composer, "comp", None)
            for frame in list(getattr(comp, "frames", None) or []):
                if not getattr(frame, "layer_colours", False):
                    frame.layer_colours = True
                    refresh = getattr(
                        composer, "refresh_all_frames", None)
                    if callable(refresh):
                        refresh()
            canvas = getattr(composer, "canvas", None)
            if canvas is not None:
                self._hook_composer(composer)
                self._draw_sheet_lines(composer, canvas)
        except Exception:
            pass

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        top = QHBoxLayout()
        self._chk_enable = QCheckBox("Render Layer Lineweights (Viewport & Sheets)")
        self._chk_enable.setChecked(self.enabled)
        self._chk_enable.toggled.connect(self._on_toggle)
        top.addWidget(self._chk_enable)

        btn_ref = QPushButton("Refresh")
        btn_ref.setFixedWidth(70)
        btn_ref.clicked.connect(self.refresh)
        top.addWidget(btn_ref)
        root.addLayout(top)

        opt = QHBoxLayout()
        self._chk_color = QCheckBox("Use Layer Colors")
        self._chk_color.setChecked(self.use_layer_colors)
        self._chk_color.toggled.connect(self._on_color)
        opt.addWidget(self._chk_color)
        opt.addStretch(1)
        opt.addWidget(QLabel("Scale (px/mm):"))
        self._spin_scale = QDoubleSpinBox()
        self._spin_scale.setRange(1.0, 20.0)
        self._spin_scale.setSingleStep(0.5)
        self._spin_scale.setValue(self.px_per_mm)
        self._spin_scale.valueChanged.connect(self._on_scale)
        opt.addWidget(self._spin_scale)
        root.addLayout(opt)

        self._table = QTableWidget(0, 4)
        self._table.setHorizontalHeaderLabels(["Render hide", "Layer", "Color", "Lineweight (mm)"])
        self._table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self._table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self._table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self._table.verticalHeader().setVisible(False)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        root.addWidget(self._table)

        prow = QHBoxLayout()
        prow.addWidget(QLabel("Apply to selected:"))
        self._combo = QComboBox()
        for w in STANDARD_WEIGHTS_MM:
            self._combo.addItem(f"{w:.2f} mm", w)
        self._combo.setCurrentText("0.25 mm")
        prow.addWidget(self._combo)
        btn_set = QPushButton("Set")
        btn_set.clicked.connect(self._apply_preset)
        prow.addWidget(btn_set)
        root.addLayout(prow)


        sec = QHBoxLayout()
        self._chk_section = QCheckBox(
            "Cross-section inherits layer")
        self._chk_section.setChecked(True)
        self._chk_section.toggled.connect(self._on_section_inherit)
        sec.addWidget(self._chk_section)
        self._btn_section_color = QPushButton("Section color")
        self._btn_section_color.clicked.connect(
            self._pick_section_color)
        sec.addWidget(self._btn_section_color)
        self._spin_section = QDoubleSpinBox()
        self._spin_section.setRange(0.05, 5.0)
        self._spin_section.setValue(0.50)
        self._spin_section.valueChanged.connect(self._on_section_width)
        sec.addWidget(self._spin_section)
        root.addLayout(sec)
        btn_dxf = QPushButton("Export CAD (.DXF) with Layer Lineweights...")
        btn_dxf.clicked.connect(self._export_dxf)
        root.addWidget(btn_dxf)
        btn_img = QPushButton(
            "Export view JPG/PNG/SVG...")
        btn_img.clicked.connect(self._export_view)
        root.addWidget(btn_img)
        btn_sheet = QPushButton("Export sheet PDF/SVG...")
        btn_sheet.clicked.connect(self._export_sheet)
        root.addWidget(btn_sheet)

    def _render_preview(self) -> None:
        try:
            viewport = self._app.viewport
            if viewport is None:
                QMessageBox.warning(self, "Render Preview", "No viewport available.")
                return
            viewport.update()
            viewport.repaint()
            notify = getattr(viewport, "notify_scene_changed", None)
            if callable(notify):
                notify()
            log.info("Render Preview triggered - viewport updated")
        except Exception as e:
            log.exception("Failed to render preview")
            QMessageBox.critical(self, "Render Preview Error", str(e))

    def _collect_state(self, scene):
        """JSON-safe state of the panel for the scene's document."""
        names = set()
        for layer in _get_layers(scene):
            name = _layer_name(layer)
            if name is not None:
                names.add(str(name))
        known = set(getattr(self, "_hide_known", set()) or set())
        all_names = sorted(names | {str(n) for n in known})
        render_hide = {}
        for name in all_names:
            render_hide[name] = name in self._hidden_layers
        return {
            "version": STATE_VERSION,
            "enabled": bool(self.enabled),
            "use_layer_colors": bool(self.use_layer_colors),
            "wireframe": bool(self.wireframe),
            "px_per_mm": float(self.px_per_mm),
            "no_layer_weight": float(self._no_layer_weight),
            "section_inherit": bool(self.section_inherit),
            "section_color": [float(c)
                              for c in tuple(self.section_color)[:3]],
            "section_width": float(self.section_width),
            "render_hide": render_hide,
            "layer_colors": {
                str(name): [float(c) for c in tuple(rgb)[:3]]
                for name, rgb in self._layer_colors.items()
                if name is not None},
            "layer_scales": {
                str(name): float(value)
                for name, value in self._layer_scales.items()
                if name is not None},
        }

    def _store_state(self, scene=None):
        """Write the panel state into scene.plugin_data (saved .igz)."""
        if scene is None:
            scene = self._app.scene
        if scene is None:
            return
        try:
            data = getattr(scene, "plugin_data", None)
            if not isinstance(data, dict):
                data = {}
                scene.plugin_data = data
            state = self._collect_state(scene)
            json.dumps(state)
            data[self._state_key] = state
        except Exception:
            log.exception("Layer Lineweights: could not store document state")

    def _load_document_state(self, scene):
        """Restore this document's panel state (defaults for a new one)."""
        state = None
        if scene is not None:
            data = getattr(scene, "plugin_data", None)
            if isinstance(data, dict):
                raw = data.get(self._state_key)
                if not isinstance(raw, dict) and \
                        self._state_key != PLUGIN_KEY:
                    raw = data.get(PLUGIN_KEY)
                if isinstance(raw, dict):
                    state = raw
        self._loading_state = True
        try:
            self.enabled = True
            self.use_layer_colors = True
            self.wireframe = False
            self.px_per_mm = 2.0
            self._no_layer_weight = 0.50
            self.section_inherit = True
            self.section_color = (1.0, 0.0, 0.0)
            self.section_width = 0.50
            self._layer_colors = {}
            self._layer_scales = {}
            self._hidden_layers = set()
            self._hide_known = set()
            if state:
                self.enabled = bool(state.get("enabled", True))
                self.use_layer_colors = bool(
                    state.get("use_layer_colors", True))
                self.wireframe = bool(state.get("wireframe", False))
                try:
                    self.px_per_mm = max(1.0, min(
                        20.0, float(state.get("px_per_mm", 2.0))))
                except Exception:
                    pass
                try:
                    self._no_layer_weight = max(
                        0.01, float(state.get("no_layer_weight", 0.50)))
                except Exception:
                    pass
                self.section_inherit = bool(
                    state.get("section_inherit", True))
                try:
                    rgb = list(state.get(
                        "section_color", (1.0, 0.0, 0.0)))
                    if len(rgb) >= 3:
                        self.section_color = tuple(
                            float(c) for c in rgb[:3])
                except Exception:
                    pass
                try:
                    self.section_width = max(0.05, min(
                        5.0, float(state.get("section_width", 0.50))))
                except Exception:
                    pass
                mapping = state.get("render_hide")
                if isinstance(mapping, dict):
                    for name, checked in mapping.items():
                        self._hide_known.add(name)
                        if checked:
                            self._hidden_layers.add(name)
                colors = state.get("layer_colors")
                if isinstance(colors, dict):
                    for name, rgb in colors.items():
                        try:
                            self._layer_colors[name] = tuple(
                                float(c) for c in list(rgb)[:3])
                        except Exception:
                            pass
                scales = state.get("layer_scales")
                if isinstance(scales, dict):
                    for name, value in scales.items():
                        try:
                            self._layer_scales[name] = float(value)
                        except Exception:
                            pass
            self._apply_state_to_controls()
        finally:
            self._loading_state = False

    def _apply_state_to_controls(self):
        for widget, value in (
                (getattr(self, "_chk_enable", None), bool(self.enabled)),
                (getattr(self, "_chk_color", None),
                 bool(self.use_layer_colors)),
                (getattr(self, "_spin_scale", None),
                 float(self.px_per_mm)),
                (getattr(self, "_chk_section", None),
                 bool(self.section_inherit)),
                (getattr(self, "_spin_section", None),
                 float(self.section_width))):
            if widget is None:
                continue
            try:
                widget.setChecked(value)
            except Exception:
                try:
                    widget.setValue(value)
                except Exception:
                    pass

    def _redraw(self, mark_dirty=True) -> None:
        try:
            scene = self._app.scene
            if scene is not None and mark_dirty:
                scene.version += 1
            self._sync_overlay()
            viewport = self._app.viewport
            if viewport is not None:
                viewport.update()
        except Exception:
            pass

    def _persist_state(self) -> None:
        """Persist this document's state and repaint."""
        try:
            self._store_state()
        except Exception:
            pass
        self._redraw()

    def refresh(self) -> None:
        scene = self._app.scene
        switched = scene is not getattr(self, "_bound_scene", None)
        if switched:
            self._bound_scene = scene
            self._load_document_state(scene)
        self._building = True
        try:
            self._table.setRowCount(0)
            known = getattr(self, "_hide_known", None)
            if not isinstance(known, set):
                known = set()
                self._hide_known = known
            for r_idx, ly in enumerate(_get_layers(scene)):
                name = getattr(ly, "name", f"Layer {r_idx}")
                self._table.insertRow(r_idx)
                it_name = QTableWidgetItem(name)
                it_name.setFlags(it_name.flags() & ~Qt.ItemIsEditable)
                # A layer created after the state was saved starts
                # with Render hide marked, like a fresh document.
                if name not in known:
                    self._hidden_layers.add(name)
                    known.add(name)
                chk = QCheckBox()
                chk.setChecked(name in self._hidden_layers)
                chk.toggled.connect(
                    lambda on, n=name: self._on_layer_hide(n, on))
                self._table.setCellWidget(r_idx, 0, chk)
                self._table.setItem(r_idx, 1, it_name)
                r, g, b = core_layers.layer_color(ly)
                sw = QPushButton()
                sw.setStyleSheet(
                    "background-color: rgb(%d,%d,%d)"
                    % (r * 255, g * 255, b * 255))
                sw.clicked.connect(
                    lambda _c=False, obj=ly, btn=sw:
                    self._pick_layer_color(obj, btn))
                self._table.setCellWidget(r_idx, 2, sw)
                lw = getattr(ly, "lineweight", None)
                if lw is None or lw <= 0:
                    lw = DEFAULT_LINEWEIGHT_MM
                    ly.lineweight = lw
                sp = QDoubleSpinBox()
                sp.setRange(0.05, 5.00)
                sp.setSingleStep(0.05)
                sp.setDecimals(2)
                sp.setSuffix(" mm")
                sp.setValue(float(lw))
                sp.valueChanged.connect(
                    lambda v, obj=ly: self._on_lw(obj, v))
                self._table.setCellWidget(r_idx, 3, sp)
        finally:
            self._building = False
            self._hide_initialised = True
        self._store_state(scene)
        if switched:
            # Switching tabs must not mark the new document modified.
            self._sync_overlay()
            self._redraw(mark_dirty=False)


    def _draw_hatches(self, painter, scene, colors):
        for group in _hatch_groups(scene):
            layer = group["layer"]
            color = getattr(layer, "hatch_color", None) or \
                colors.get(group["layer_name"], (0.0, 0.0, 0.0))
            color = tuple(float(c) for c in tuple(color)[:3])
            # Clip to the projected cut contour: native marks
            # extend past their box, so without this they
            # cross the cross-section border.
            path = QPainterPath()
            path.setFillRule(Qt.OddEvenFill)
            for ring in group["rings"]:
                proj = self._app.world_to_pixels(list(ring))
                if not all(p[2] for p in proj):
                    continue
                path.moveTo(QPointF(proj[0][0], proj[0][1]))
                for px, py, _front in proj[1:]:
                    path.lineTo(QPointF(px, py))
                path.closeSubpath()
            if path.isEmpty():
                continue
            painter.save()
            painter.setClipPath(path)
            if group["key"] == "solid":
                ground = getattr(layer, "hatch_ground", None) \
                    or color
                painter.fillPath(path, QBrush(QColor.fromRgbF(
                    *[float(c) for c in tuple(ground)[:3]])))
            pen = QPen(QColor.fromRgbF(*color), 1.0)
            pen.setCosmetic(True)
            painter.setPen(pen)
            for kind, pts in _hatch_marks_3d(group):
                proj = self._app.world_to_pixels(list(pts))
                if not all(p[2] for p in proj):
                    continue
                if kind == "dot":
                    painter.drawPoint(
                        QPointF(proj[0][0], proj[0][1]))
                    continue
                for i in range(len(proj) - 1):
                    painter.drawLine(
                        QPointF(proj[i][0], proj[i][1]),
                        QPointF(proj[i + 1][0],
                                proj[i + 1][1]))
                if kind == "poly" and len(proj) > 2:
                    painter.drawLine(
                        QPointF(proj[-1][0], proj[-1][1]),
                        QPointF(proj[0][0], proj[0][1]))
            painter.restore()

    def _on_section_inherit(self, on):
        if self._loading_state:
            return
        self.section_inherit = bool(on)
        self._persist_state()

    def _on_section_width(self, value):
        if self._loading_state:
            return
        self.section_width = float(value)
        self._persist_state()

    def _pick_section_color(self):
        if self._loading_state:
            return
        chosen = QColorDialog.getColor(
            QColor.fromRgbF(*self.section_color), self,
            "Section color")
        if chosen.isValid():
            self.section_color = (
                chosen.redF(), chosen.greenF(), chosen.blueF())
            self._persist_state()

    def _on_layer_show(self, name, on):
        if self._loading_state:
            return
        self._hide_known.add(name)
        if on:
            self._hidden_layers.discard(name)
        else:
            self._hidden_layers.add(name)
        self._persist_state()

    def _pick_layer_color(self, obj, btn):
        if self._loading_state:
            return
        name = getattr(obj, "name", None)
        current = self._layer_colors.get(name, (0.1, 0.1, 0.1))
        chosen = QColorDialog.getColor(
            QColor.fromRgbF(*current), self, "Layer color")
        if chosen.isValid():
            self._layer_colors[name] = (
                chosen.redF(), chosen.greenF(), chosen.blueF())
            for layer in _get_layers(self._app.scene):
                if _layer_name(layer) == name:
                    layer.color = self._layer_colors[name]
            btn.setStyleSheet(
                "background-color: %s" % chosen.name())
            self._persist_state()

    def _on_layer_scale(self, name, value):
        if self._loading_state:
            return
        self._layer_scales[name] = float(value)
        self._persist_state()

    def _on_layer_hide(self, name, on):
        if self._loading_state:
            return
        self._hide_known.add(name)
        if on:
            self._hidden_layers.add(name)
        else:
            self._hidden_layers.discard(name)
        self._persist_state()

    def _on_lw(self, obj, val: float) -> None:
        if not self._building and not self._loading_state:
            obj.lineweight = round(float(val), 3)
            self._persist_state()

    def _on_toggle(self, c: bool) -> None:
        if self._loading_state:
            return
        self.enabled = bool(c)
        self._persist_state()

    def _on_wireframe(self, c: bool) -> None:
        if self._loading_state:
            return
        self.wireframe = bool(c)
        self._persist_state()

    def _on_color(self, c: bool) -> None:
        if self._loading_state:
            return
        self.use_layer_colors = bool(c)
        self._persist_state()

    def _on_scale(self, v: float) -> None:
        if self._loading_state:
            return
        self.px_per_mm = float(v)
        self._persist_state()

    def _apply_preset(self) -> None:
        w = float(self._combo.currentData())
        rows = {i.row() for i in self._table.selectedIndexes()} or set(
            range(self._table.rowCount())
        )
        for r in rows:
            sp = self._table.cellWidget(r, 3)
            if isinstance(sp, QDoubleSpinBox):
                sp.setValue(w)


    def _export_view(self):
        viewport = self._app.viewport
        scene = self._app.scene
        if viewport is None or scene is None:
            return
        path, chosen = QFileDialog.getSaveFileName(
            self, "Export view", "view.png",
            "PNG (*.png);;JPG (*.jpg *.jpeg);;SVG (*.svg)")
        if not path:
            return
        lower = path.lower()
        if not lower.endswith((".png", ".jpg", ".jpeg",
                                ".svg")):
            ext = ".svg" if "SVG" in chosen else \
                ".jpg" if "JPG" in chosen else ".png"
            path += ext
            lower = path.lower()
        if lower.endswith(".svg"):
            Path(path).write_text(
                self._view_svg(viewport, scene),
                encoding="utf-8")
            return
        # Hide the overlay child while grabbing, or the grab
        # already contains it and drawing it again doubles
        # every line. The pixmap may be device-pixel sized,
        # so scale the painter back to logical pixels.
        width, ok = QInputDialog.getInt(
            self, "Resolution", "Width (px):",
            viewport.width() * 2, 100, 8000)
        if not ok:
            return
        overlay = getattr(self, "_overlay_widget", None)
        if overlay is not None:
            overlay.hide()
        try:
            pixmap = viewport.grab()
        finally:
            if overlay is not None:
                overlay.show()
                overlay.raise_()
        if pixmap is None or pixmap.isNull():
            return
        if pixmap.width() != width:
            pixmap = pixmap.scaledToWidth(
                width, Qt.SmoothTransformation)
        painter = QPainter(pixmap)
        # Overlay coordinates are logical viewport pixels;
        # scale them to the requested image width, which
        # also covers a device-pixel-ratio grab.
        ratio = pixmap.width() / max(1, viewport.width())
        if ratio != 1.0:
            painter.scale(ratio, ratio)
        self.draw_overlay(viewport, painter)
        painter.end()
        pixmap.save(path, "JPG" if lower.endswith(
            (".jpg", ".jpeg")) else "PNG")

    def _view_svg(self, viewport, scene):
        """Current view as SVG carrying the scene style:
        sky/background, face fills back to front, then the
        layer lines at their weights, hidden lines dashed,
        cross-section and its hatch clipped to the cut."""
        style = getattr(scene, "display_style", None)
        colors = _color_map(scene)
        weights = _weight_map(scene)

        def rgb(color):
            return "rgb(%d,%d,%d)" % tuple(
                int(max(0.0, min(1.0, float(c))) * 255)
                for c in tuple(color)[:3])

        def project(pts):
            proj = self._app.world_to_pixels(list(pts))
            if not all(p[2] for p in proj):
                return None
            return [(p[0], p[1]) for p in proj]

        def line(seg, color, width, dash=""):
            proj = project(seg)
            if proj is None:
                return ""
            return ('<line x1="%.1f" y1="%.1f" x2="%.1f" '
                    'y2="%.1f" stroke="%s" stroke-width="%.2f"'
                    '%s stroke-linecap="round"/>'
                    % (proj[0][0], proj[0][1], proj[1][0],
                       proj[1][1], rgb(color), width, dash))

        dashes = {
            "DASHED": ' stroke-dasharray="8,5"',
            "HIDDEN": ' stroke-dasharray="8,5"',
            "DOT": ' stroke-dasharray="1,4"',
            "DOTTED": ' stroke-dasharray="1,4"',
            "DASHDOT": ' stroke-dasharray="10,4,1,4"',
            "CENTER": ' stroke-dasharray="16,4,4,4"',
            "PHANTOM": ' stroke-dasharray="16,4,4,4,4,4"',
        }
        width, height = viewport.width(), viewport.height()
        parts = ['<svg xmlns="http://www.w3.org/2000/svg" '
                 'width="%d" height="%d" viewBox="0 0 %d %d">'
                 % (width, height, width, height)]
        background = getattr(style, "background",
                             (0.9, 0.91, 0.92))
        if getattr(style, "sky", False):
            sky = getattr(style, "sky_color", background)
            ground = getattr(style, "ground_color",
                             background)
            parts.append(
                '<defs><linearGradient id="sky" x1="0" '
                'y1="0" x2="0" y2="1">'
                '<stop offset="0" stop-color="%s"/>'
                '<stop offset="1" stop-color="%s"/>'
                '</linearGradient></defs>'
                '<rect width="100%%" height="100%%" '
                'fill="url(#sky)"/>' % (rgb(sky), rgb(ground)))
        else:
            parts.append(
                '<rect width="100%%" height="100%%" '
                'fill="%s"/>' % rgb(background))
        # Face fills, far to near, in their own colours.
        eye = None
        try:
            raw_eye = viewport.camera.eye()
            eye = (raw_eye.x(), raw_eye.y(), raw_eye.z())
        except Exception:
            pass
        faces = _scene_faces(scene)
        if eye is not None:
            faces.sort(key=lambda item: -sum(
                (sum(p[j] for p in item[1]) / len(item[1])
                 - eye[j]) ** 2 for j in range(3)))
        for layer_name, pts, attrs in faces:
            if attrs.get("texture"):
                continue
            centre = tuple(sum(q[j] for q in pts) / len(pts)
                           for j in range(3))
            if _section_clip(scene, (centre, centre)) is None:
                continue
            proj = project(pts)
            if proj is None:
                continue
            color = attrs.get("color") or (0.92, 0.91, 0.89)
            opacity = attrs.get("opacity")
            extra = (' fill-opacity="%.2f"' % float(opacity)
                     if isinstance(opacity, (int, float))
                     else "")
            parts.append(
                '<polygon points="%s" fill="%s"%s/>'
                % (" ".join("%.1f,%.1f" % p for p in proj),
                   rgb(color), extra))
        # Layer lines at weight and linetype.
        for name, segs, ltype, raw_rgb in \
                _collect_segments(scene):
            color = (self._layer_colors.get(
                name, colors.get(name, raw_rgb))
                if self.use_layer_colors
                else (0.08, 0.08, 0.08))
            px = max(1.0, weights.get(
                name, self._no_layer_weight) * self.px_per_mm)
            dash = dashes.get(str(ltype).upper(), "")
            for segment in segs:
                parts.append(line(segment, color, px, dash))
        for name, raw_segment in _hidden_segments:
            segment = _section_clip(scene, raw_segment)
            if segment and not _is_layer_hidden(name, self._hidden_layers):
                parts.append(line(
                    segment,
                    self._layer_colors.get(
                        name, colors.get(name, (0.5, 0.5, 0.5))),
                    1.0, dashes["DASHED"]))
        # Hatch, clipped to each cut contour.
        try:
            hatch_groups = _hatch_groups(scene)
        except Exception:
            hatch_groups = []
        for index, group in enumerate(hatch_groups):
            layer = group["layer"]
            color = getattr(layer, "hatch_color", None) or \
                colors.get(group["layer_name"], (0.0, 0.0, 0.0))
            clip = []
            for ring in group["rings"]:
                proj = project(ring)
                if proj:
                    clip.append(
                        '<polygon points="%s"/>'
                        % " ".join("%.1f,%.1f" % p
                                   for p in proj))
            if not clip:
                continue
            parts.append('<clipPath id="cut%d">%s</clipPath>'
                         % (index, "".join(clip)))
            parts.append('<g clip-path="url(#cut%d)">' % index)
            if group["key"] == "solid":
                ground = getattr(layer, "hatch_ground",
                                 None) or color
                for ring in group["rings"]:
                    proj = project(ring)
                    if proj:
                        parts.append(
                            '<polygon points="%s" fill="%s"/>'
                            % (" ".join("%.1f,%.1f" % p
                                        for p in proj),
                               rgb(ground)))
            for kind, pts in _hatch_marks_3d(group):
                if kind == "dot":
                    proj = project(pts)
                    if proj:
                        parts.append(
                            '<circle cx="%.1f" cy="%.1f" '
                            'r="1.5" fill="%s"/>'
                            % (proj[0][0], proj[0][1],
                               rgb(color)))
                    continue
                ring = pts + pts[:1] if kind == "poly" else pts
                for i in range(len(ring) - 1):
                    parts.append(line(
                        (ring[i], ring[i + 1]), color, 1.0))
            parts.append("</g>")
        # Cross-section outline over the hatch.
        for name, segment in _section_segments(scene):
            if self.section_inherit:
                color = self._layer_colors.get(
                    name, colors.get(name, self.section_color))
                px = max(1.0, weights.get(
                    name, self.section_width) * self.px_per_mm)
            else:
                color = self.section_color
                px = max(1.0, self.section_width
                         * self.px_per_mm)
            parts.append(line(segment, color, px))
        parts.append("</svg>")
        return "\n".join(p for p in parts if p)


    def _export_sheet(self):
        viewport = self._app.viewport
        window = viewport.window() \
            if viewport is not None else None
        composer = getattr(window, "_composer", None)
        if composer is None:
            QMessageBox.warning(
                self, "Sheet", "Open the sheet composer first.")
            return
        path, chosen = QFileDialog.getSaveFileName(
            self, "Export sheet", "sheet.pdf",
            "PDF (*.pdf);;SVG (*.svg)")
        if not path:
            return
        # The typed extension wins; without one, the chosen
        # filter decides, so PDF bytes never land in a .svg
        # name and an SVG choice never writes a PDF.
        lower = path.lower()
        if lower.endswith(".svg"):
            want_svg = True
        elif lower.endswith(".pdf"):
            want_svg = False
        elif "svg" in str(chosen).lower():
            want_svg = True
            path += ".svg"
        else:
            want_svg = False
            path += ".pdf"
        frames = list(getattr(
            getattr(composer, "comp", None), "frames", None)
            or [])
        if want_svg and not frames:
            QMessageBox.warning(
                self, "Sheet",
                "No frame in the sheet composer to export.")
            return
        try:
            self._hook_composer(composer)
            canvas = getattr(composer, "canvas", None)
            if canvas is not None:
                self._draw_sheet_lines(composer, canvas)
            written = []
            if want_svg:
                # export_frame_svg is per frame: export every
                # frame, suffixing names when there are several,
                # instead of silently dropping all but the first.
                stem = path[:-4]
                for index, frame in enumerate(frames, 1):
                    target = path if len(frames) == 1 else \
                        "%s_%d.svg" % (stem, index)
                    composer.export_frame_svg(frame, target)
                    written.append(target)
            else:
                from PySide6.QtGui import QPainter as _QP
                from PySide6.QtGui import QPdfWriter, QPageSize
                writer = QPdfWriter(path)
                writer.setPageSize(QPageSize(
                    QPageSize.PageSizeId.A4))
                painter = _QP(writer)
                from PySide6.QtCore import QRectF
                composer.canvas.render(
                    painter,
                    QRectF(0, 0, writer.width(),
                           writer.height()),
                    composer.canvas.sceneRect())
                painter.end()
                written.append(path)
            missing = [p for p in written
                       if not Path(p).is_file()
                       or Path(p).stat().st_size == 0]
            if missing:
                raise IOError(
                    "Export produced no file: %s"
                    % ", ".join(missing))
        except Exception as exc:
            QMessageBox.critical(
                self, "Sheet Export Error", str(exc))
            return
        QMessageBox.information(
            self, "Sheet",
            "Exported:\n" + "\n".join(written))

    def _export_dxf(self) -> None:
        sc = self._app.scene
        if sc is None:
            QMessageBox.warning(self, "Layer Lineweights", "No active scene found.")
            return
        p, _ = QFileDialog.getSaveFileName(
            self,
            "Export CAD DXF with Layer Lineweights",
            "model_lineweights.dxf",
            "AutoCAD DXF (*.dxf)",
        )
        if not p:
            return
        try:
            n = export_dxf_with_lineweights(
                p, sc, self._app.viewport,
                section_inherit=self.section_inherit,
                section_color=self.section_color,
                section_width=self.section_width,
                layer_colors=dict(self._layer_colors))
            QMessageBox.information(
                self,
                "Export Complete",
                f"Exported {n} segments with DXF Code 370 lineweights to:\n{p}",
            )
        except Exception as exc:
            log.exception("DXF export failed")
            QMessageBox.critical(self, "DXF Export Error", str(exc))

    def draw_overlay(self, viewport, painter: QPainter) -> None:
        if not self.enabled or self._app.scene is None:
            return

        scene = self._app.scene
        weights = _weight_map(scene)
        colors = _color_map(scene)
        global _wireframe, _viewport
        _wireframe = self.wireframe
        _viewport = viewport
        global _hide_layers
        _hide_layers = set(self._hidden_layers)
        global _eye
        try:
            eye = viewport.camera.eye()
            _eye = (eye.x(), eye.y(), eye.z())
        except Exception:
            _eye = None
        groups = _collect_segments(scene)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)

        for layer_name, segs, ltype, rgb in groups:
            if not segs:
                continue

            px_w = max(1.0, weights.get(layer_name, self._no_layer_weight) * self.px_per_mm)
            r, g, b = (
                self._layer_colors.get(layer_name, colors.get(layer_name, rgb)) if self.use_layer_colors else (0.08, 0.08, 0.08)
            )

            pen = QPen(QColor.fromRgbF(r, g, b, 1.0), px_w)
            pen.setCosmetic(True)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)

            if ltype == "DASHED":
                pen.setStyle(Qt.DashLine)
            elif ltype == "DOT":
                pen.setStyle(Qt.DotLine)
            elif ltype == "DASHDOT":
                pen.setStyle(Qt.DashDotLine)
            else:
                pen.setStyle(Qt.SolidLine)

            painter.setPen(pen)

            pts_3d = []
            for p0, p1 in segs:
                if hasattr(p0, "x"):
                    pts_3d.append((float(p0.x()), float(p0.y()), float(getattr(p0, "z", 0.0))))
                else:
                    pts_3d.append((float(p0[0]), float(p0[1]), float(p0[2]) if len(p0) > 2 else 0.0))

                if hasattr(p1, "x"):
                    pts_3d.append((float(p1.x()), float(p1.y()), float(getattr(p1, "z", 0.0))))
                else:
                    pts_3d.append((float(p1[0]), float(p1[1]), float(p1[2]) if len(p1) > 2 else 0.0))

            if not pts_3d:
                continue

            try:
                proj = self._app.world_to_pixels(pts_3d)
            except Exception as e:
                log.error(f"world_to_pixels failed for {layer_name}: {e}")
                proj = None

            if not proj:
                continue

            for idx in range(0, len(proj) - 1, 2):
                p0, p1 = proj[idx], proj[idx + 1]
                try:
                    x0, y0, in_front0 = p0
                    x1, y1, in_front1 = p1
                except (TypeError, ValueError):
                    continue

                if in_front0 and in_front1:
                    if (
                        math.isfinite(x0)
                        and math.isfinite(y0)
                        and math.isfinite(x1)
                        and math.isfinite(y1)
                    ):
                        painter.drawLine(QPointF(x0, y0), QPointF(x1, y1))

        for layer_name, raw_segment in _hidden_segments:
            segment = _section_clip(scene, raw_segment)
            if not segment:
                continue
            if _is_layer_hidden(layer_name, self._hidden_layers):
                continue
            color = self._layer_colors.get(
                layer_name, colors.get(
                    layer_name, (0.5, 0.5, 0.5)))
            pen = QPen(QColor.fromRgbF(*color), 1.0)
            pen.setCosmetic(True)
            pen.setStyle(Qt.DashLine)
            painter.setPen(pen)
            proj = self._app.world_to_pixels(list(segment))
            if proj[0][2] and proj[1][2]:
                painter.drawLine(
                    QPointF(proj[0][0], proj[0][1]),
                    QPointF(proj[1][0], proj[1][1]))
        self._draw_hatches(painter, scene, colors)
        for layer_name, segment in _section_segments(scene):
            if self.section_inherit:
                color = self._layer_colors.get(
                    layer_name, colors.get(
                        layer_name, self.section_color))
                width = weights.get(
                    layer_name, self.section_width)
            else:
                color, width = (self.section_color,
                                self.section_width)
            pen = QPen(QColor.fromRgbF(*color),
                       max(1.0, width * self.px_per_mm))
            pen.setCosmetic(True)
            painter.setPen(pen)
            proj = self._app.world_to_pixels(list(segment))
            if proj[0][2] and proj[1][2]:
                painter.drawLine(
                    QPointF(proj[0][0], proj[0][1]),
                    QPointF(proj[1][0], proj[1][1]))
        if _selected_segments:
            pen = QPen(QColor(255, 128, 0), 3.5)
            pen.setCosmetic(True)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            pts = []
            for first, second in _selected_segments:
                pts.extend([first, second])
            proj = self._app.world_to_pixels(pts)
            for idx in range(0, len(proj) - 1, 2):
                x0, y0, front0 = proj[idx]
                x1, y1, front1 = proj[idx + 1]
                if front0 and front1:
                    painter.drawLine(QPointF(x0, y0),
                                     QPointF(x1, y1))
        painter.restore()

    def _hook_svg_pens(self) -> None:
        if getattr(svg_out, "_lw_plugin_hooked", False):
            return
        orig_text, orig_save, panel = svg_out.svg_text, svg_out.save_svg_layers, self

        def _merged(pens):
            if not panel.enabled or panel._app.scene is None:
                return pens
            m = dict(_weight_map(panel._app.scene))
            if pens:
                m.update(pens)
            return m

        svg_out.svg_text = lambda groups, scale_n=100.0, pens=None, *a, **kw: orig_text(
            groups, scale_n=scale_n, pens=_merged(pens), *a, **kw
        )
        svg_out.save_svg_layers = lambda path, groups, scale_n=100.0, pens=None, *a, **kw: orig_save(
            path, groups, scale_n=scale_n, pens=_merged(pens), *a, **kw
        )
        svg_out._lw_plugin_hooked = True

class LayerLineweightsTool(Tool):
    name = "Layer Lineweights"

    def activate(self, viewport=None, app=None):
        panel = LayerLineweightsPanel(app=app, viewport=viewport)
        panel.show()
        return panel


def _watch_documents(app, panel):
    """Refresh the panel when another project comes to the front."""
    hook = getattr(app, "on_document_changed", None)
    if callable(hook):
        try:
            hook(panel._on_document_changed)
            return
        except Exception:
            log.exception("Layer Lineweights: document hook failed")
    win = getattr(app, "window", None)
    try:
        win = win() if callable(win) else win
    except Exception:
        win = None
    signal = getattr(win, "documentChanged", None)
    if signal is not None and hasattr(signal, "connect"):
        try:
            signal.connect(panel._on_document_changed)
        except Exception:
            log.exception("Layer Lineweights: document signal failed")


def setup(app):
    try:
        try:
            viewport = getattr(app, "viewport", None)
        except Exception:
            viewport = None
        panel = LayerLineweightsPanel(app=app, viewport=viewport)
        add_panel = getattr(app, "add_panel", None)
        if callable(add_panel):
            add_panel("layer_lineweights", panel,
                      "Layer Lineweights")
        _watch_documents(app, panel)
        return panel
    except Exception:
        log.exception("Layer Lineweights setup failed")
        return None
