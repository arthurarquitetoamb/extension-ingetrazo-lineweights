"""Parametric Lines: turn simple lines into volumes.

The panel is pinned in the plugins window from the start.

A plugin for IngeTrazo that takes the lines the user selects
in the viewport and versions them into volumes, giving each
one a section at the same time. By default the section is the
rectangle formed by Thickness and Height: each selected line
becomes a solid slab, a closed manifold volume standing on
the line, rising by the height and as thick as the thickness,
centred on the line. A floor plan's outline becomes walls; a
sketch becomes panels.

When another section is wanted -- an L, a T, a trapezoid, a
hollow tube -- the user draws it as a face, selects the group
that holds that face (or the face itself) and clicks "Use
selected as profile": the largest face of the selected group
becomes the section, swept along the lines instead of the
rectangle, and Thickness and Height switch off. "Rectangle
profile" goes back to Thickness x Height. The section is read
as drawn, in a vertical plane: its horizontal becomes the
thickness direction and its vertical becomes the height axis.
It is anchored like the rectangle, base on the line and
centred on it, and "Flip profile" mirrors an asymmetric
section. The profile is remembered by the panel, so the
Update control rebuilds with the same section.

The source lines are the edges of the selected groups, plus
the loose mesh when the panel asks for it; the group that
holds the profile face is never read as lines. A line is one
straight segment between two points; a curve is its edges.
The volumes are native geometry: real faces in a real group,
so they select, move and export like anything drawn by hand.
The user defines the height axis in the panel: each volume
rises from its line along that axis, and the thickness (or
the profile's width) runs along the normal to that axis,
perpendicular to the line and to the axis.

The reference lines are never destroyed by the build. A
volume whose lines came from a group becomes a child of that
group, so it moves with the reference lines and is deleted
with them: move the group and the volumes follow, delete the
group and the volumes go too. A volume from a loose line is a
top-level group. Volumes are named "BL Face NN"; volumes
built when the plugin was called Lines Up Faces ("LUF ...")
are still recognised by every control.

With the rectangle profile, faces that connect are welded
into one solid: the footprints of the connected lines are
unioned and the union is extruded, so a corner forms an L, a
branch a T and a crossing an X, instead of separate boxes
that merely overlap. Where lines meet, each footprint is
extended by half the thickness past the shared endpoint, so
the bend's outer corner is filled instead of leaving a
cavity. With a custom profile, the section is swept along
each chain of connected lines with mitred corners, so a
corner is one manifold solid with no cavity; a branch or
crossing is its own chain whose end overlaps the volume it
meets, instead of welding into it. A line that does not
connect to any other keeps its own volume either way.

Building only adds volumes: a new volume never deletes the
previous ones. Lines built together in one build connect
among themselves.

One control keeps the volumes in step with the lines.
"Update objects and connections" rebuilds the active mode's
volumes from every source's lines at once, so volumes
follow lines that were moved and connections re-weld in the
same pass: a new line connects to the volumes that already
exist, and one that no longer touches separates. Selecting
volumes, lines, or nothing all work; a selection adds its
lines to the rebuild. A volume that spans two sources (a
group and the loose mesh, or two groups) stays top-level
and is rebuilt from all of its lines together, so its
original connections are kept.

That rebuild is the boolean union, still subordinate to
the reference lines: the volumes are rebuilt together from
their lines, so overlapping volumes become single solids
and the result is still a volume this plugin built, which
the Update control rebuilds again from the lines when they
move.

Connections are spatial, not only in plan: where a line
rises from a junction -- a point lifted to Z = 1, say --
the section stays vertical and each member's nearby
points extend along their run and converge onto the
junction's bisector plane, meeting face to face there,
so the weld fuses the connection into one solid.

A build that makes several volumes returns a single group
holding them, named after the mode, so the result selects
and moves as one object; the volumes stay editable inside
it.

A whole group can also be distributed along the lines:
select the group that holds the module, click "Use selected
as module", choose a distribution -- at the vertices, an
even count, or a fixed spacing -- and copies of the module
are placed along each chain of lines, base on the line and
centred on it, its forward axis along the line. Copies stay
subordinate to the lines like the volumes: the Update
controls rebuild them where the lines now are, and clearing
the module and updating removes them.

Copies and branch volumes overlap what they meet; welding
them into single volumes is a boolean union. With "Weld
volumes (boolean)" on, the volumes one build makes that
overlap or touch are fused with IngeTrazo's native solid
boolean as an internal step of the build, so a T branch or
a copy against a wall becomes one solid, still rebuilt from
the reference lines on every Update. When the boolean is
unavailable or refuses a case, the overlapping volumes are
kept and the status line says so.

Two visibility controls clean up the view. "Hide volumes"
hides every volume this plugin built (the object stays in
the document but draws, picks, snaps and exports as if it
were not there) and unchecking it shows them again. "Hide
reference lines" hides the lines the volumes were built from
and unchecking it shows them again; only the lines of
sources that have volumes are hidden, other geometry is left
alone.

Install: close IngeTrazo, copy this file into the plugins
folder (``C:\\Program Files\\IngeTrazo\\_internal\\plugins``
or ``%APPDATA%\\ingetrazo\\plugins``), remove any older copy
(including the old Lines Up Faces file), and open IngeTrazo
again. The plugin is registered by its Tool class alone,
with no setup step: open Extensions > Parametric Lines and the
panel appears in the side tray, or as a floating dialog when
the tray is unavailable. From the console the module is
``ingetrazo_plugin_parametric_lines``.

Tested on IngeTrazo 0.6.5.1 (Windows).

Copyright (C) 2026 Arthur and contributors.

This program is free software: you can redistribute it and/or
modify it under the terms of the GNU General Public License as
published by the Free Software Foundation, either version 3 of
the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.

SPDX-License-Identifier: GPL-3.0-or-later
"""

import math
import time

try:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QVector3D
    from PySide6.QtWidgets import (
        QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QHBoxLayout,
        QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget,
    )
except Exception:  # pragma: no cover - the plugin cannot run without Qt
    Qt = None
    QColor = None
    QVector3D = None
    QCheckBox = None
    QColorDialog = None
    QSpinBox = None
    QComboBox = None
    QDoubleSpinBox = None
    QHBoxLayout = None
    QLabel = None
    QPushButton = None
    QVBoxLayout = None
    QWidget = None

try:
    from core.group import Group
    from core.mesh import Mesh
except Exception:  # pragma: no cover - replaced by stubs in tests
    Group = None
    Mesh = None

try:
    from core.group import iter_placements
except Exception:  # pragma: no cover - older builds may differ
    iter_placements = None

try:
    # The native solid boolean, used inside the build to weld
    # overlapping volumes into single solids.
    from core.solids import run as _solids_run
except Exception:  # pragma: no cover - older builds may differ
    _solids_run = None

try:
    from core.history import InsertGroupCommand
except Exception:  # pragma: no cover
    InsertGroupCommand = None

try:
    from tools.base import Tool
except Exception:  # pragma: no cover - older builds may differ
    try:
        from plugins import Tool
    except Exception:  # pragma: no cover - replaced by stubs in tests
        Tool = object

try:
    from views.extension_api import ExtensionApp
except Exception:  # pragma: no cover - replaced by stubs in tests
    ExtensionApp = None


# The group name prefix of every volume this plugin builds, so
# "Remove faces" knows what to delete and nothing else is
# touched. Volumes built when the plugin was called Lines Up
# Faces carry the legacy "LUF" prefix; they are still
# recognised, so hide, remove and the Update controls keep
# working on models saved with the old name.
PREFIX = "BL"
LEGACY_PREFIXES = ("LUF",)


def _is_volume_name(name):
    """True when a group name is one of this plugin's volumes."""
    name = str(name or "")
    if name.startswith(PREFIX + " "):
        return True
    return any(name.startswith(legacy + " ")
               for legacy in LEGACY_PREFIXES)


# One mode runs at a time: the Height x Thickness rectangle,
# a captured profile swept along the lines, or a captured
# module copied along them. Each mode names its volumes
# after itself, so the Update controls rebuild only the
# active mode's volumes and leave the other modes' work
# standing. Volumes from before the modes (BL Face, and the
# legacy LUF Face) count as the rectangle mode.
MODES = ("plane", "profile", "copies")
MODE_NAMES = {"plane": "Face", "profile": "Sweep",
              "copies": "Copy"}


def _volume_kind(name):
    """The mode a volume belongs to, or None."""
    name = str(name or "")
    for mode in MODES:
        if name.startswith("%s %s " % (PREFIX, MODE_NAMES[mode])):
            return mode
    if any(name.startswith(legacy + " ")
           for legacy in LEGACY_PREFIXES):
        return "plane"
    return None

# Default height and thickness, in the units configured in the
# system. No unit is shown in the panel: the unit depends on
# the user's system settings.
DEFAULT_HEIGHT = 3.0
DEFAULT_THICKNESS = 0.15

# A segment shorter than this is dust, not a line: it gets no
# face, so a stray vertex never becomes a sliver.
MIN_SEGMENT_LENGTH = 1e-9

# The height axis the user can choose in the panel: each face
# rises from its line along this axis, and the thickness runs
# along the normal to this axis. Z is the default, the same as
# the fixed up direction of the first version.
HEIGHT_AXES = {"X": (1.0, 0.0, 0.0),
               "Y": (0.0, 1.0, 0.0),
               "Z": (0.0, 0.0, 1.0)}
DEFAULT_HEIGHT_AXIS = "Z"
FACE_NORMAL_AXIS = "Face normals"


def _face_normal_of(points):
    """Unit Newell normal of a face loop, or None."""
    if not points or len(points) < 3:
        return None
    nx = ny = nz = 0.0
    for i in range(len(points)):
        a = points[i]
        b = points[(i + 1) % len(points)]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    return _norm((nx, ny, nz))


def _selected_face_normal(scene):
    """Normal of the largest selected reference face.

    Looks at directly selected faces and at faces inside
    selected groups; the largest by area wins, so the height
    axis can follow the reference face the user picked and
    the junctions align to its plane. None when no face is
    selected.
    """
    best = None
    best_area = 0.0

    def consider(points):
        nonlocal best, best_area
        if not points or len(points) < 3:
            return
        normal = _face_normal_of(points)
        if normal is None:
            return
        # Twice the area magnitude from the Newell vector.
        area = 0.0
        for i in range(len(points)):
            a = points[i]
            b = points[(i + 1) % len(points)]
            area += _length(_cross(a, b))
        if area > best_area:
            best_area = area
            best = normal

    def walk(item, depth=0):
        if item is None or depth > 6:
            return
        loops = _face_loops_3d(item)
        if loops:
            consider(loops[0])
        mesh = getattr(item, "mesh", None)
        for face in list(getattr(mesh, "faces", None) or []):
            loops = _face_loops_3d(face)
            if loops:
                consider(loops[0])
        for child in list(getattr(item, "children", None) or []):
            walk(child, depth + 1)

    for item in list(getattr(scene, "selection", None) or []):
        walk(item)
    return best


def _selected_face_normals(scene):
    """Every distinct normal among the selected faces.

    Multiple reference faces give multiple height axes: each
    segment then rises along the normal of the face in whose
    plane it lies, so junctions on different planes each
    align to their own reference.
    """
    normals = []

    def walk(item, depth=0):
        if item is None or depth > 6:
            return
        loops = _face_loops_3d(item)
        if loops:
            normal = _face_normal_of(loops[0])
            if normal is not None and all(
                    abs(_dot(normal, known)) < 0.999999
                    for known in normals):
                normals.append(normal)
        mesh = getattr(item, "mesh", None)
        for face in list(getattr(mesh, "faces", None) or []):
            loops = _face_loops_3d(face)
            if loops:
                normal = _face_normal_of(loops[0])
                if normal is not None and all(
                        abs(_dot(normal, known)) < 0.999999
                        for known in normals):
                    normals.append(normal)
        for child in list(getattr(item, "children", None) or []):
            walk(child, depth + 1)

    for item in list(getattr(scene, "selection", None) or []):
        walk(item)
    return normals


# The faces' colour: the same light grey as a quote's field in
# the Markdown plugin, light enough to read as a face against
# the model's own material.
DEFAULT_FACE_COLOR = (0.75, 0.77, 0.81)


def _log_error(text):
    """Log a failure to the plugin logger. A windowed build has
    no stderr, and a Qt slot swallows an exception silently, so
    a build that fails must leave a trace here and in the
    panel's status line instead of doing nothing."""
    try:
        import logging
        logging.getLogger("ingetrazo.plugins").exception(text)
    except Exception:
        pass


# ------------------------------------------------------------------
# Small vector helpers (plain tuples, so the geometry is testable
# without Qt; QVector3D is only built at the mesh boundary).
# ------------------------------------------------------------------

def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _length(a):
    return math.sqrt(_dot(a, a))


def _norm(a):
    n = _length(a)
    if n <= 1e-12:
        return None
    return _mul(a, 1.0 / n)


def _to_tuple(point):
    """A QVector3D (or anything with x/y/z) as a plain tuple."""
    if point is None:
        return None
    if isinstance(point, (tuple, list)) and len(point) == 3:
        try:
            return (float(point[0]), float(point[1]), float(point[2]))
        except Exception:
            return None
    try:
        return (float(point.x()), float(point.y()), float(point.z()))
    except Exception:
        pass
    try:
        return (float(point.x), float(point.y), float(point.z))
    except Exception:
        return None


def _vertex_point(vertex):
    """The position of a mesh vertex, as a plain tuple, or None."""
    if vertex is None:
        return None
    point = _to_tuple(vertex)
    if point is not None:
        return point
    for attr in ("position", "pos", "point"):
        try:
            point = _to_tuple(getattr(vertex, attr, None))
        except Exception:
            point = None
        if point is not None:
            return point
    return None


def _edge_endpoints(edge):
    """(a, b) plain tuples for one mesh edge, or None.

    The endpoint attributes differ between builds, so several
    spellings are tried: ``a``/``b``, ``v0``/``v1``,
    ``start``/``end``, ``p0``/``p1``, and a ``vertices`` list.
    """
    if edge is None:
        return None
    for first, second in (("a", "b"), ("v0", "v1"),
                          ("start", "end"), ("p0", "p1")):
        try:
            a = _vertex_point(getattr(edge, first, None))
            b = _vertex_point(getattr(edge, second, None))
        except Exception:
            a = b = None
        if a is not None and b is not None:
            return (a, b)
    for attr in ("vertices", "verts", "points"):
        try:
            pair = getattr(edge, attr, None)
        except Exception:
            pair = None
        if pair is None:
            continue
        try:
            pair = list(pair)
        except Exception:
            continue
        if len(pair) == 2:
            a = _vertex_point(pair[0])
            b = _vertex_point(pair[1])
            if a is not None and b is not None:
                return (a, b)
    return None


def _mesh_edges(mesh):
    """The edges of a mesh, as a list, or an empty list."""
    if mesh is None:
        return []
    for attr in ("edges", "edge_list"):
        try:
            edges = getattr(mesh, attr, None)
        except Exception:
            edges = None
        if edges is None:
            continue
        try:
            return list(edges)
        except Exception:
            return []
    return []


def _group_mesh(group):
    """The mesh of a group, or None."""
    if group is None:
        return None
    try:
        return getattr(group, "mesh", None)
    except Exception:
        return None


def _is_edge_like(item):
    """True when an item looks like an edge itself, not a group.

    An edge may carry a back-reference to its mesh; what
    makes it an edge is having two endpoints and no children
    and no volume name.
    """
    if item is None:
        return False
    try:
        if getattr(item, "children", None):
            return False
    except Exception:
        pass
    if _is_volume_group(item):
        return False
    return _edge_endpoints(item) is not None


def _is_volume_group(item):
    """True when the item is a wall this plugin built."""
    try:
        name = str(getattr(item, "name", "") or "")
    except Exception:
        return False
    return _is_volume_name(name)


def _parent_group_of(scene, group):
    """The group that owns ``group`` as a child, or None.

    Walks the scene's groups; a top-level group has no parent.
    """
    found = [None]

    def _walk(items):
        if items is None or found[0] is not None:
            return
        for item in list(items):
            try:
                children = getattr(item, "children", None)
            except Exception:
                children = None
            if not children:
                continue
            try:
                if group in list(children):
                    found[0] = item
                    return
            except Exception:
                pass
            _walk(children)

    try:
        _walk(getattr(scene, "groups", None))
    except Exception:
        pass
    return found[0]


def _resolve_line_source(scene, item):
    """The group whose lines a selected item stands for.

    A wall this plugin built (a ``BL ...`` group) is not a
    source of lines: its own edges are the wall's faces, and
    reading them as lines would build a second wall on top of
    it. Such a group stands for the group that owns it (its
    parent), or for the loose mesh when it is top-level. Any
    other item stands for itself.
    """
    if not _is_volume_group(item):
        return item
    # Walk up through volume ancestors: a copy inside the
    # single result group stands for the group that owns the
    # result, not for the result group itself.
    current = item
    seen = set()
    while _is_volume_group(current) and id(current) not in seen:
        seen.add(id(current))
        current = _parent_group_of(scene, current)
        if current is None:
            return None
    return current


def _read_segments(scene, include_loose=True):
    """The line segments the user selected, as (a, b, source) triples.

    Each segment is one straight edge of a selected group, and
    ``source`` is the group it came from, or None for a loose
    edge or a loose-mesh line. When nothing is selected and
    ``include_loose`` is set, the loose mesh's edges are used
    instead, so lines drawn with the line tool work without
    selecting anything first. Duplicates (the same segment
    twice, or once each way round) are dropped, and segments
    shorter than dust are dropped too. The reference lines are
    never destroyed: reading only reads them.
    """
    segments = []
    seen = set()

    def _add_segment(a, b, source):
        if a is None or b is None:
            return
        if _length(_sub(b, a)) < MIN_SEGMENT_LENGTH:
            return
        key = (tuple(round(v, 9) for v in a),
               tuple(round(v, 9) for v in b))
        rev = (key[1], key[0])
        if key in seen or rev in seen:
            return
        seen.add(key)
        segments.append((a, b, source))

    def _add_mesh(mesh, source):
        # Only lines are references: an edge that borders a
        # face is that face's boundary, never a reference
        # line, however it was selected.
        for edge in _mesh_edges(mesh):
            if list(getattr(edge, "faces", None) or []):
                continue
            pair = _edge_endpoints(edge)
            if pair is not None:
                _add_segment(pair[0], pair[1], source)

    selected = []
    try:
        selected = list(getattr(scene, "selection", None) or [])
    except Exception:
        selected = []
    def _add_group_lines(group, source, seen_ids):
        """Lines of a group and, recursively, its children.

        Reference lines often sit in a nested group; selecting
        the parent must accept them. Volume groups built by
        this plugin are skipped, so their face edges are never
        read as lines.
        """
        if group is None or id(group) in seen_ids:
            return
        seen_ids.add(id(group))
        if _is_volume_group(group):
            return
        _add_mesh(_group_mesh(group), source)
        try:
            children = list(getattr(group, "children", None)
                            or [])
        except Exception:
            children = []
        for child in children:
            _add_group_lines(child, source, seen_ids)

    def _add_face_lines(item):
        """Boundary edges of a selected face, as lines."""
        loops = []
        for attr in ("vertices", "loop", "points"):
            try:
                loop = getattr(item, attr, None)
            except Exception:
                loop = None
            if loop:
                try:
                    loops.append(list(loop))
                except Exception:
                    pass
                break
        for loop in loops:
            points = [_vertex_point(vertex) for vertex in loop]
            points = [point for point in points
                      if point is not None]
            for i in range(len(points)):
                _add_segment(points[i],
                             points[(i + 1) % len(points)],
                             None)

    for item in selected:
        if _is_edge_like(item):
            pair = _edge_endpoints(item)
            if pair is not None:
                _add_segment(pair[0], pair[1], None)
            continue
        # A wall group stands for the group that owns it, so
        # its own face edges are never read as lines.
        source = _resolve_line_source(scene, item)
        if source is None:
            continue
        _add_group_lines(source, source, set())
    if not segments and include_loose:
        # The loose mesh is scene.loose_mesh: scene.mesh is the
        # active mesh, which swaps to a group's mesh while a
        # group is open for editing. Fall back to scene.mesh
        # for builds where loose_mesh is not exposed.
        try:
            loose = getattr(scene, "loose_mesh", None)
        except Exception:
            loose = None
        if loose is None:
            try:
                loose = getattr(scene, "mesh", None)
            except Exception:
                loose = None
        try:
            _add_mesh(loose, None)
        except Exception:
            pass
    return segments


# ------------------------------------------------------------------
# The slab: one line segment becomes a solid with height and
# thickness.
# ------------------------------------------------------------------

def _slab_corners(a, b, height, thickness, up=(0.0, 0.0, 1.0)):
    """The 8 corners of the slab for one segment.

    The segment is the slab's bottom centreline. The slab rises
    by ``height`` along ``up`` (the height axis the user chose)
    and is ``thickness`` wide, centred on the line: half the
    thickness to each side, along the normal (the line's
    direction crossed with the height axis). A line parallel to
    the height axis has no such normal, so a direction
    perpendicular to the height axis is used instead. Returns
    (corners, normal) where corners is a dict of the 8 points,
    or None when the segment is dust.
    """
    direction = _sub(b, a)
    length = _length(direction)
    if length < MIN_SEGMENT_LENGTH:
        return None
    along = _mul(direction, 1.0 / length)
    normal = _cross(along, up)
    if _length(normal) < 1e-9:
        # A line parallel to the height axis: the thickness runs
        # along a direction perpendicular to the height axis.
        # Y is the reference unless the axis is Y itself.
        if abs(up[1]) < 0.9:
            ref = (0.0, 1.0, 0.0)
        else:
            ref = (1.0, 0.0, 0.0)
        normal = _cross(up, ref)
    normal = _norm(normal)
    if normal is None:
        return None
    half = float(thickness) / 2.0
    rise = _mul(up, float(height))
    corners = {}
    for label, point in (("a", a), ("b", b)):
        for side, sign in (("1", -1.0), ("2", 1.0)):
            base = _add(point, _mul(normal, sign * half))
            corners[label + side] = base
            corners[label + side + "t"] = _add(base, rise)
    return (corners, normal)


def _quad_outward(points, outward):
    """A quad's points ordered so its normal points ``outward``.

    The normal is the cross product of the first two edges; when
    it points the wrong way the order is reversed. A degenerate
    quad (no area) is returned as given.
    """
    if len(points) != 4:
        return list(points)
    e1 = _sub(points[1], points[0])
    e2 = _sub(points[2], points[1])
    normal = _cross(e1, e2)
    if _length(normal) < 1e-12:
        return list(points)
    if _dot(normal, outward) < 0.0:
        return [points[0], points[3], points[2], points[1]]
    return list(points)


def _slab_faces(a, b, height, thickness, up=(0.0, 0.0, 1.0),
                cut_a=None, cut_b=None):
    """The 6 quad faces of one segment's slab, as point lists.

    Each face is a list of 4 plain tuples, wound so its normal
    points out of the solid: the two long sides, the top, the
    bottom, and the two ends. The 8 corners are computed once
    and shared by the faces, so the slab is one closed manifold
    volume: 12 edges, each shared by exactly 2 faces, and every
    face's normal pointing out. Returns an empty list when the
    segment is dust.
    """
    found = _slab_corners(a, b, height, thickness, up)
    if found is None:
        return []
    c, normal = found
    along = _norm(_sub(b, a))
    up_n = _norm(up)
    # Junction ends extend and converge onto the bisector
    # plane: corners slide along the line onto it.
    # Cap the slide at half the thickness: a wide, flat
    # section would otherwise stretch into a long triangle
    # reaching for the bisector plane.
    limit = float(thickness) / 2.0
    for cut, labels in ((cut_a, ("a1", "a2", "a1t", "a2t")),
                        (cut_b, ("b1", "b2", "b1t", "b2t"))):
        if cut is None:
            continue
        if len(cut) > 4 and cut[4]:
            # Advance the whole end along its travel, into
            # the neighbouring volume: no point slides, the
            # section stays rigid, and the weld fuses the
            # buried part. Sliding corners to a plane left
            # an open wedge at spatial neighbour points.
            # Advance in plan only: following the slanted
            # travel would push the end face out through
            # the neighbour wall's outer face, leaving a
            # vertical fin at the neighbour point.
            plan = _norm(_sub(cut[0], _mul(
                up_n, _dot(cut[0], up_n)))) or cut[0]
            for label in labels:
                c[label] = _add(c[label],
                                _mul(plan, cut[4]))
            continue
        exact = len(cut) > 3 and cut[3]
        for label in labels:
            c[label] = _slide_to_plane(
                c[label], cut[0], cut[1], cut[2],
                None if exact else limit)
    faces = []
    # Long side 1: outward is -normal.
    faces.append(_quad_outward(
        [c["a1"], c["b1"], c["b1t"], c["a1t"]], _mul(normal, -1.0)))
    # Long side 2: outward is +normal.
    faces.append(_quad_outward(
        [c["a2"], c["b2"], c["b2t"], c["a2t"]], normal))
    # Top: outward is +up.
    faces.append(_quad_outward(
        [c["a1t"], c["a2t"], c["b2t"], c["b1t"]], up_n))
    # Bottom: outward is -up.
    faces.append(_quad_outward(
        [c["a1"], c["a2"], c["b2"], c["b1"]], _mul(up_n, -1.0)))
    # End at a: outward is -along.
    faces.append(_quad_outward(
        [c["a1"], c["a2"], c["a2t"], c["a1t"]], _mul(along, -1.0)))
    # End at b: outward is +along.
    faces.append(_quad_outward(
        [c["b1"], c["b2"], c["b2t"], c["b1t"]], along))
    return faces


def _slab_size(a, b, height, thickness):
    """(length, height, thickness) of one segment's slab."""
    return (_length(_sub(b, a)), float(height), float(thickness))


# ------------------------------------------------------------------
# Welding: faces that connect are one solid, forming L, T or X.
#
# Each segment's footprint is a rectangle in the plane
# perpendicular to the height axis (the segment's line, widened
# by the thickness). Where footprints overlap, the faces are
# welded: the union of the footprints is computed in 2D and the
# union is extruded by the height, so connected lines become
# one closed manifold solid instead of separate boxes that
# merely overlap. A line that does not connect to any other
# keeps its own slab.
# ------------------------------------------------------------------

_EPS = 1e-9


def _basis(up):
    """Two orthonormal vectors spanning the plane perpendicular
    to the height axis ``up``."""
    ux, uy, uz = (float(v) for v in up)
    length = _length((ux, uy, uz))
    if length < 1e-12:
        return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    up_n = (ux / length, uy / length, uz / length)
    # A reference that is not parallel to the height axis.
    if abs(up_n[1]) < 0.9:
        ref = (0.0, 1.0, 0.0)
    else:
        ref = (1.0, 0.0, 0.0)
    u = _cross(up_n, ref)
    u = _norm(u)
    v = _cross(up_n, u)
    return (u, v)


def _to_2d(point, u, v):
    """A 3D point projected onto the (u, v) plane, as (x, y)."""
    return (_dot(point, u), _dot(point, v))


def _to_3d(x, y, h, u, v, up):
    """A 2D point at height-axis coordinate ``h`` back in 3D."""
    return (_add(_add(_mul(u, x), _mul(v, y)), _mul(up, h)))


def _footprint_rect(a2, b2, thickness):
    """The footprint rectangle of one segment in 2D, as 4
    corners in order. The segment is the rectangle's centreline;
    the rectangle is ``thickness`` wide, half to each side."""
    dx = b2[0] - a2[0]
    dy = b2[1] - a2[1]
    length = math.sqrt(dx * dx + dy * dy)
    if length < MIN_SEGMENT_LENGTH:
        return []
    nx = -dy / length
    ny = dx / length
    half = float(thickness) / 2.0
    return [(a2[0] + nx * half, a2[1] + ny * half),
            (b2[0] + nx * half, b2[1] + ny * half),
            (b2[0] - nx * half, b2[1] - ny * half),
            (a2[0] - nx * half, a2[1] - ny * half)]


def _extended_rect(a2, b2, thickness, ext_a, ext_b):
    """The footprint rectangle of a segment whose ends are
    extended by ``ext_a`` (before the start) and ``ext_b``
    (after the end), along the segment's direction.

    The extension fills the cavity at a bend: where two lines
    meet, each footprint is extended by half the thickness past
    the shared endpoint, so the outer corner of the L is a
    clean square instead of a notch. A free end is not
    extended (its extension is zero).
    """
    dx = b2[0] - a2[0]
    dy = b2[1] - a2[1]
    length = math.sqrt(dx * dx + dy * dy)
    if length < MIN_SEGMENT_LENGTH:
        return []
    ux = dx / length
    uy = dy / length
    a3 = (a2[0] - ux * ext_a, a2[1] - uy * ext_a)
    b3 = (b2[0] + ux * ext_b, b2[1] + uy * ext_b)
    return _footprint_rect(a3, b3, thickness)


def _clip_bisector(polygon, point, own_dir, other_dir):
    """Clip a footprint polygon by the bisector plane.

    The plane passes through the junction point with normal
    own_dir - other_dir; the kept side is the one holding
    the segment's own interior. Both members of a junction
    end on this same plane, so they meet face to face at
    any angle -- acute, right or obtuse -- with no spike
    and no gap. This is the mitre cut.
    """
    normal = (own_dir[0] - other_dir[0],
              own_dir[1] - other_dir[1])
    if abs(normal[0]) < 1e-12 and abs(normal[1]) < 1e-12:
        return polygon
    # Interior reference: a step back along the own line.
    ref = (point[0] + own_dir[0], point[1] + own_dir[1])
    sign = 1.0
    if ((ref[0] - point[0]) * normal[0]
            + (ref[1] - point[1]) * normal[1]) < 0:
        sign = -1.0

    def side(q):
        return sign * ((q[0] - point[0]) * normal[0]
                       + (q[1] - point[1]) * normal[1])

    result = []
    count = len(polygon)
    for i in range(count):
        current = polygon[i]
        following = polygon[(i + 1) % count]
        d_cur, d_next = side(current), side(following)
        if d_cur >= -1e-12:
            result.append(current)
        if (d_cur >= -1e-12) != (d_next >= -1e-12):
            frac = d_cur / (d_cur - d_next)
            result.append((
                current[0]
                + (following[0] - current[0]) * frac,
                current[1]
                + (following[1] - current[1]) * frac))
    return result


def _clip_faces_bisector3d(faces, point, own_dir, other_dir,
                           up=None):
    """Clip a slab volume by the 3D bisector plane.

    The plane passes through the junction point -- raised
    or not -- with normal own_dir - other_dir, the real
    spatial directions. Every face is clipped by the
    half-space holding the segment's interior and the cut
    is capped, so both members end on the same inclined
    plane and meet face to face in space.
    """
    normal = _sub(own_dir, other_dir)
    if up is not None:
        # Attraction along the whole height: the plane
        # contains the height axis, so the snap holds at
        # the top of the wall, far from the reference
        # line, not only at its base.
        normal = _sub(normal, _mul(up, _dot(normal, up)))
    if _length(normal) < 1e-12:
        return faces
    ref = _add(point, own_dir)
    sign = 1.0 if _dot(_sub(ref, point), normal) >= 0 else -1.0

    def side(q):
        return sign * _dot(_sub(q, point), normal)

    result = []
    cap_points = []
    for face in faces:
        clipped = []
        count = len(face)
        for i in range(count):
            current = face[i]
            following = face[(i + 1) % count]
            d_cur, d_next = side(current), side(following)
            if d_cur >= -1e-12:
                clipped.append(current)
            if (d_cur >= -1e-12) != (d_next >= -1e-12):
                frac = d_cur / (d_cur - d_next)
                hit = _add(current, _mul(
                    _sub(following, current), frac))
                clipped.append(hit)
                cap_points.append(hit)
        if len(clipped) >= 3:
            result.append(clipped)
    # Cap the cut: unique intersection points ordered
    # around their centroid in the plane's own basis.
    unique = []
    seen = set()
    for q in cap_points:
        key = _key3(q)
        if key not in seen:
            seen.add(key)
            unique.append(q)
    if len(unique) >= 3:
        centre = tuple(sum(q[i] for q in unique) / len(unique)
                       for i in range(3))
        axis_u = _norm(_cross(normal, (0.0, 0.0, 1.0))) \
            or _norm(_cross(normal, (0.0, 1.0, 0.0)))
        if axis_u is not None:
            axis_v = _norm(_cross(normal, axis_u))
            unique.sort(key=lambda q: math.atan2(
                _dot(_sub(q, centre), axis_v),
                _dot(_sub(q, centre), axis_u)))
            # Skip the cap when the clipped faces already
            # close on the plane (their edges already lie
            # there); adding it would duplicate edges.
            existing = {}
            for face in result:
                for i in range(len(face)):
                    edge = tuple(sorted((
                        _key3(face[i]),
                        _key3(face[(i + 1) % len(face)]))))
                    existing[edge] = existing.get(edge, 0) + 1
            cap_edges = [tuple(sorted((
                _key3(unique[i]),
                _key3(unique[(i + 1) % len(unique)]))))
                for i in range(len(unique))]
            if not all(existing.get(edge, 0) >= 2
                       for edge in cap_edges):
                result.append(unique)
    return result


def _seg_intersect(p1, p2, p3, p4):
    """Intersection points of two 2D segments, as a list.

    Returns [] (no intersection), [pt] (one point: a crossing
    or a touch), or [pt_a, pt_b] (a collinear overlap, its two
    endpoints)."""
    d1 = (p2[0] - p1[0], p2[1] - p1[1])
    d2 = (p4[0] - p3[0], p4[1] - p3[1])
    denom = d1[0] * d2[1] - d1[1] * d2[0]
    r = (p3[0] - p1[0], p3[1] - p1[1])
    if abs(denom) > _EPS:
        # A single crossing: solve p1 + t*d1 = p3 + s*d2.
        t = (r[0] * d2[1] - r[1] * d2[0]) / denom
        s = (r[0] * d1[1] - r[1] * d1[0]) / denom
        if -_EPS <= t <= 1.0 + _EPS and -_EPS <= s <= 1.0 + _EPS:
            t = max(0.0, min(1.0, t))
            return [(p1[0] + t * d1[0], p1[1] + t * d1[1])]
        return []
    # Parallel: only a collinear overlap counts.
    if abs(r[0] * d1[1] - r[1] * d1[0]) > _EPS:
        return []
    # Project both segments onto d1 and take the overlap.
    len2 = d1[0] * d1[0] + d1[1] * d1[1]
    if len2 < _EPS:
        return []
    def _param(pt):
        return ((pt[0] - p1[0]) * d1[0] + (pt[1] - p1[1]) * d1[1]) / len2
    t0 = max(0.0, min(_param(p3), _param(p4)))
    t1 = min(1.0, max(_param(p3), _param(p4)))
    if t1 < t0 - _EPS:
        return []
    if t1 - t0 < _EPS:
        return [(p1[0] + t0 * d1[0], p1[1] + t0 * d1[1])]
    return [(p1[0] + t0 * d1[0], p1[1] + t0 * d1[1]),
            (p1[0] + t1 * d1[0], p1[1] + t1 * d1[1])]


def _point_in_polygon(pt, poly):
    """True when a 2D point is inside a polygon (ray casting,
    even-odd rule). Points on the boundary count as inside."""
    x, y = pt
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        # On the edge itself.
        cross = (x - x1) * (y2 - y1) - (y - y1) * (x2 - x1)
        if abs(cross) < _EPS:
            if min(x1, x2) - _EPS <= x <= max(x1, x2) + _EPS and \
               min(y1, y2) - _EPS <= y <= max(y1, y2) + _EPS:
                return True
        if (y1 > y) != (y2 > y):
            x_at = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < x_at:
                inside = not inside
    return inside


def _key2(pt):
    """A point's key, for merging points that coincide."""
    return (round(pt[0], 9), round(pt[1], 9))


def _union_polygons(polys):
    """The union of 2D polygons, as boundary loops.

    Each input polygon is a list of (x, y) points (closed).
    Returns a list of loops, each a list of (x, y) points:
    outer boundaries are counter-clockwise, holes clockwise.
    The union may have several loops (disjoint parts, holes).
    """
    edges = []
    for poly in polys:
        n = len(poly)
        for i in range(n):
            a = poly[i]
            b = poly[(i + 1) % n]
            if (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 > _EPS:
                edges.append((a, b))
    if not edges:
        return []
    # Split points on each edge: its endpoints plus every
    # intersection with another edge.
    splits = [[a, b] for (a, b) in edges]
    for i in range(len(edges)):
        for j in range(i + 1, len(edges)):
            a, b = edges[i]
            c, d = edges[j]
            for pt in _seg_intersect(a, b, c, d):
                for idx in (i, j):
                    ea, eb = edges[idx]
                    # Add it when it is on the edge and new.
                    vx = eb[0] - ea[0]
                    vy = eb[1] - ea[1]
                    len2 = vx * vx + vy * vy
                    if len2 < _EPS:
                        continue
                    tt = ((pt[0] - ea[0]) * vx + (pt[1] - ea[1]) * vy) / len2
                    if -_EPS <= tt <= 1.0 + _EPS:
                        key = _key2(pt)
                        if all(_key2(q) != key for q in splits[idx]):
                            splits[idx].append(pt)
    # Atomic edges, split at every intersection, with merged
    # endpoints.
    atomic = []
    for idx, (a, b) in enumerate(edges):
        pts = splits[idx]
        # Sort along the edge by parameter.
        vx = b[0] - a[0]
        vy = b[1] - a[1]
        len2 = vx * vx + vy * vy
        def _param(pt, vx=vx, vy=vy, a=a, len2=len2):
            if len2 < _EPS:
                return 0.0
            return ((pt[0] - a[0]) * vx + (pt[1] - a[1]) * vy) / len2
        pts = sorted(pts, key=_param)
        for k in range(len(pts) - 1):
            p = pts[k]
            q = pts[k + 1]
            if _key2(p) == _key2(q):
                continue
            atomic.append((p, q))
    # A boundary edge has the union on exactly one side. Keep it
    # directed so the union stays on the left.
    boundary = []
    for (a, b) in atomic:
        mx = (a[0] + b[0]) / 2.0
        my = (a[1] + b[1]) / 2.0
        dx = b[0] - a[0]
        dy = b[1] - a[1]
        dl = math.sqrt(dx * dx + dy * dy)
        if dl < _EPS:
            continue
        nx = -dy / dl
        ny = dx / dl
        eps = 1e-7
        left = (mx + nx * eps, my + ny * eps)
        right = (mx - nx * eps, my - ny * eps)
        lin = any(_point_in_polygon(left, poly) for poly in polys)
        rin = any(_point_in_polygon(right, poly) for poly in polys)
        if lin and not rin:
            boundary.append((a, b))
        elif rin and not lin:
            boundary.append((b, a))
    if not boundary:
        return []
    # Trace the boundary edges into loops. At each vertex the
    # next edge is the one most clockwise from the reverse of
    # the edge we arrived on, which keeps the union on the left.
    outgoing = {}
    for (a, b) in boundary:
        outgoing.setdefault(_key2(a), []).append((a, b))
    used = set()
    loops = []
    for (a0, b0) in boundary:
        key0 = (_key2(a0), _key2(b0))
        if key0 in used:
            continue
        loop = [a0]
        cur_a, cur_b = a0, b0
        while True:
            used.add((_key2(cur_a), _key2(cur_b)))
            loop.append(cur_b)
            if _key2(cur_b) == _key2(a0):
                break
            # The reverse of the edge we arrived on.
            rev = math.atan2(cur_a[1] - cur_b[1], cur_a[0] - cur_b[0])
            cands = outgoing.get(_key2(cur_b), [])
            best = None
            best_ang = None
            for (x, y) in cands:
                if (_key2(x), _key2(y)) in used:
                    continue
                ang = math.atan2(y[1] - cur_b[1], y[0] - cur_b[0])
                # Clockwise from the reverse direction: the
                # largest angle below rev, wrapping around.
                rel = (rev - ang) % (2.0 * math.pi)
                if best_ang is None or rel < best_ang:
                    best_ang = rel
                    best = (x, y)
            if best is None:
                break
            cur_a, cur_b = best
            if len(loop) > len(boundary) + 2:
                break
        if len(loop) >= 4 and _key2(loop[-1]) == _key2(loop[0]):
            loops.append(_clean_loop(loop[:-1]))
    return loops


def _clean_loop(loop):
    """A loop with collinear vertices removed.

    The union keeps the corners of the input rectangles that
    lie on the boundary, so a straight side can carry extra
    points on it. Removing them leaves the same shape with
    the fewest vertices: a clean L has 6, not 8.
    """
    pts = list(loop)
    if len(pts) <= 3:
        return pts
    changed = True
    while changed and len(pts) > 3:
        changed = False
        out = []
        n = len(pts)
        for i in range(n):
            prev = pts[(i - 1) % n]
            cur = pts[i]
            nxt = pts[(i + 1) % n]
            cross = ((cur[0] - prev[0]) * (nxt[1] - cur[1])
                     - (cur[1] - prev[1]) * (nxt[0] - cur[0]))
            dot = ((cur[0] - prev[0]) * (nxt[0] - cur[0])
                   + (cur[1] - prev[1]) * (nxt[1] - cur[1]))
            if abs(cross) < _EPS and dot > 0:
                changed = True  # collinear and between: drop it
            else:
                out.append(cur)
        pts = out
    return pts


def _loop_area(loop):
    """Signed area of a 2D loop (positive = counter-clockwise)."""
    area = 0.0
    n = len(loop)
    for i in range(n):
        x1, y1 = loop[i]
        x2, y2 = loop[(i + 1) % n]
        area += x1 * y2 - x2 * y1
    return area / 2.0


def _rects_touch(r1, r2):
    """True when two footprint rectangles touch or overlap."""
    for poly in (r1, r2):
        for pt in poly:
            other = r2 if poly is r1 else r1
            if _point_in_polygon(pt, other):
                return True
    for i in range(4):
        for j in range(4):
            if _seg_intersect(r1[i], r1[(i + 1) % 4],
                              r2[j], r2[(j + 1) % 4]):
                return True
    return False


def _weld_components(segments, up, u, v, thickness):
    """Split segments into weldable components and individuals.

    A segment is weldable when it is flat against the height
    axis (both ends at the same height-axis coordinate) and it
    connects to another flat segment at the same level, through
    a shared endpoint or overlapping footprints. Returns
    (components, individuals): components is a list of lists of
    segment triples, individuals a list of segment triples that
    stay as their own slab (slanted, a lone level, or alone).
    """
    flat = []
    individuals = []
    for item in segments or []:
        if len(item) == 3:
            a, b, source = item
        else:
            a, b = item[0], item[1]
            source = None
        ha = _dot(a, up)
        hb = _dot(b, up)
        if abs(ha - hb) > 1e-9:
            individuals.append((a, b, source))
            continue
        a2 = _to_2d(a, u, v)
        b2 = _to_2d(b, u, v)
        rect = _footprint_rect(a2, b2, thickness)
        if not rect:
            continue
        flat.append({"a": a, "b": b, "source": source, "level": ha,
                     "a2": a2, "b2": b2, "rect": rect})
    # Union-find over flat segments: same level and footprints
    # that touch or overlap belong to one component.
    parent = list(range(len(flat)))

    def _find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def _union(i, j):
        ri, rj = _find(i), _find(j)
        if ri != rj:
            parent[ri] = rj

    for i in range(len(flat)):
        for j in range(i + 1, len(flat)):
            if abs(flat[i]["level"] - flat[j]["level"]) > 1e-9:
                continue
            if _rects_touch(flat[i]["rect"], flat[j]["rect"]):
                _union(i, j)
    groups = {}
    for i in range(len(flat)):
        groups.setdefault(_find(i), []).append(flat[i])
    components = []
    for members in groups.values():
        if len(members) >= 2:
            components.append(
                [(m["a"], m["b"], m["source"]) for m in members])
        else:
            m = members[0]
            individuals.append((m["a"], m["b"], m["source"]))
    return (components, individuals)


def _extrude_group(loops, base_h, height, name, color, u, v, up):
    """A classic group holding one welded solid, or None.

    ``loops`` are the union boundary loops in 2D (outer loops
    counter-clockwise, holes clockwise). The solid is extruded
    from ``base_h`` by ``height`` along the height axis: side
    faces for every loop edge, a top face and a bottom face for
    each outer loop, with its holes. The mesh is in world
    coordinates (no xform).
    """
    if Group is None or Mesh is None or QVector3D is None:
        return None
    if not loops:
        return None
    outers = [lp for lp in loops if _loop_area(lp) > 0]
    holes = [lp for lp in loops if _loop_area(lp) < 0]
    if not outers:
        return None
    # Assign each hole to the outer loop that contains it.
    def _assign_holes(outer):
        found = []
        for hole in holes:
            if _point_in_polygon(hole[0], outer):
                found.append(hole)
        return found
    try:
        mesh = Mesh()
        for outer in outers:
            hole_set = _assign_holes(outer)
            # Side faces, outer loop and its holes.
            for loop in [outer] + hole_set:
                n = len(loop)
                for i in range(n):
                    p2 = loop[i]
                    q2 = loop[(i + 1) % n]
                    dx = q2[0] - p2[0]
                    dy = q2[1] - p2[1]
                    # Outward is to the right of the edge.
                    ox, oy = dy, -dx
                    olen = math.sqrt(ox * ox + oy * oy)
                    if olen < _EPS:
                        continue
                    out3 = _add(_mul(u, ox / olen), _mul(v, oy / olen))
                    bp = _to_3d(p2[0], p2[1], base_h, u, v, up)
                    bq = _to_3d(q2[0], q2[1], base_h, u, v, up)
                    tq = _to_3d(q2[0], q2[1], base_h + height, u, v, up)
                    tp = _to_3d(p2[0], p2[1], base_h + height, u, v, up)
                    quad = _quad_outward([bp, bq, tq, tp], out3)
                    pts = [QVector3D(float(p[0]), float(p[1]), float(p[2]))
                           for p in quad]
                    face = mesh.add_face(pts)
                    if color is not None and face is not None:
                        try:
                            face.attrs["color"] = tuple(
                                float(vv) for vv in color)
                        except Exception:
                            pass
            # Top and bottom faces for this outer loop.
            top = [_to_3d(x, y, base_h + height, u, v, up)
                   for (x, y) in outer]
            bottom = [_to_3d(x, y, base_h, u, v, up)
                      for (x, y) in reversed(outer)]
            top_holes = [[_to_3d(x, y, base_h + height, u, v, up)
                          for (x, y) in hole] for hole in hole_set]
            bottom_holes = [[_to_3d(x, y, base_h, u, v, up)
                             for (x, y) in reversed(hole)]
                            for hole in hole_set]
            for loop3, holes3 in ((top, top_holes),
                                  (bottom, bottom_holes)):
                pts = [QVector3D(float(p[0]), float(p[1]), float(p[2]))
                       for p in loop3]
                holes_pts = [[QVector3D(float(p[0]), float(p[1]),
                                        float(p[2])) for p in h]
                             for h in holes3]
                try:
                    face = mesh.add_face(pts, holes_pts or None)
                except TypeError:
                    face = mesh.add_face(pts)
                if color is not None and face is not None:
                    try:
                        face.attrs["color"] = tuple(
                            float(vv) for vv in color)
                    except Exception:
                        pass
        group = Group(mesh, name=name)
        if color is not None:
            try:
                group.material = {"color": tuple(float(vv) for vv in color)}
            except Exception:
                pass
        return group
    except Exception:
        return None


def _make_face_group(faces, name, color=None):
    """A classic group holding one slab's faces, or None.

    The mesh is in world coordinates (no xform), so the group
    sits where the line was. ``color`` paints the group the way
    IngeTrazo paints a container.
    """
    if Group is None or Mesh is None or QVector3D is None:
        return None
    if not faces:
        return None
    try:
        mesh = Mesh()
        for loop in faces:
            points = [QVector3D(float(p[0]), float(p[1]), float(p[2]))
                      for p in loop]
            face = mesh.add_face(points)
            # Paint the face itself: face.attrs["color"] is the
            # render truth. The group's material is kept as the
            # group-level default below.
            if color is not None and face is not None:
                try:
                    face.attrs["color"] = tuple(
                        float(v) for v in color)
                except Exception:
                    pass
        group = Group(mesh, name=name)
        if color is not None:
            try:
                group.material = {"color": tuple(float(v) for v in color)}
            except Exception:
                pass
        return group
    except Exception:
        return None


# ------------------------------------------------------------------
# Profiles: a section other than the Thickness x Height rectangle.
#
# Thickness and Height form a rectangle profile. When the user
# wants another section -- an L, a T, a trapezoid, a hollow
# tube -- they draw it as a face, select the group that holds
# that face (or the face itself) and capture it as the profile,
# the same selection idiom as the sweep example plugin: the
# largest face of the selected group is the section. The
# profile is then swept along the reference lines instead of
# the rectangle, and the volumes stay subordinate to the lines:
# the Update controls rebuild them from the lines with the same
# profile.
#
# The section is read as drawn: its horizontal becomes the
# thickness direction (the normal to the height axis) and its
# vertical becomes the height axis, so draw it in a vertical
# plane, as the section is seen. It is anchored like the
# rectangle: its base sits on the line and it is centred on the
# line. "Flip profile" mirrors it for asymmetric sections.
#
# A custom profile is swept along each chain of connected
# lines with mitred corners, so a corner is one manifold solid
# with no cavity. A branch (T) or crossing (X) is its own
# chain whose end overlaps the volume it meets, instead of
# welding into it the way the rectangle profile does: the
# footprint union that welds L, T and X into one solid only
# exists for the rectangle. Each chain is still one closed
# manifold volume.
# ------------------------------------------------------------------



def _simplify_loop(loop):
    """Drop collinear and duplicate points from a 2D loop.

    A profile face drawn with subdivided edges carries
    intermediate points on straight sides; each one would
    generate its own edge along the swept volume, fanning
    out at a junction. Removing the collinear points merges
    those extra edges into the single central edge the
    geometry actually has.
    """
    points = []
    for point in loop:
        if not points or _length(
                (point[0] - points[-1][0],
                 point[1] - points[-1][1], 0.0)) > 1e-9:
            points.append(point)
    if len(points) > 1 and _length(
            (points[0][0] - points[-1][0],
             points[0][1] - points[-1][1], 0.0)) <= 1e-9:
        points.pop()
    changed = True
    while changed and len(points) > 3:
        changed = False
        kept = []
        count = len(points)
        for i in range(count):
            prev = points[(i - 1) % count]
            point = points[i]
            nxt = points[(i + 1) % count]
            d1 = (point[0] - prev[0], point[1] - prev[1])
            d2 = (nxt[0] - point[0], nxt[1] - point[1])
            cross = d1[0] * d2[1] - d1[1] * d2[0]
            scale = max(1.0, abs(d1[0]), abs(d1[1]),
                        abs(d2[0]), abs(d2[1]))
            if abs(cross) <= 1e-9 * scale * scale and \
                    d1[0] * d2[0] + d1[1] * d2[1] > 0.0:
                changed = True
                continue
            kept.append(point)
        points = kept
    return points


class _Profile:
    """A captured section: 2D loops anchored on the line.

    ``outer`` is counter-clockwise and ``holes`` are clockwise,
    in (u, v) coordinates where u runs along the thickness
    direction and v along the height axis. The loops are
    anchored like the rectangle profile: the bounding box is
    centred on u = 0 and its base sits at v = 0, so the base
    rests on the reference line. ``source`` is the group the
    profile face came from, or None for a directly selected
    face; its edges are never read as reference lines.
    """

    __slots__ = ("outer", "holes", "name", "source", "width",
                 "height", "centroid_v")

    def __init__(self, outer, holes, name="", source=None):
        self.outer = _simplify_loop(
            [(float(u), float(v)) for (u, v) in outer])
        self.holes = [_simplify_loop(
            [(float(u), float(v)) for (u, v) in loop])
            for loop in holes]
        self.name = str(name or "profile")
        self.source = source
        us = [p[0] for p in self.outer]
        vs = [p[1] for p in self.outer]
        self.width = max(us) - min(us)
        self.height = max(vs) - min(vs)
        # The section axis runs through the centroid, above the
        # reference line: auxiliary mitre planes pass through
        # it, not through the line point, or a round profile
        # leaves excess material at the junction.
        area2 = 0.0
        moment = 0.0
        loop = self.outer
        for i in range(len(loop)):
            ua, va = loop[i]
            ub, vb = loop[(i + 1) % len(loop)]
            cross = ua * vb - ub * va
            area2 += cross
            moment += (va + vb) * cross
        if abs(area2) > 1e-12:
            self.centroid_v = moment / (3.0 * area2)
        else:
            self.centroid_v = (max(vs) + min(vs)) / 2.0

    def flipped(self):
        """The mirror section, for asymmetric profiles."""
        def flip(loop):
            return [(-u, v) for (u, v) in reversed(loop)]
        return _Profile(flip(self.outer),
                        [flip(loop) for loop in self.holes],
                        self.name, self.source)


def _newell_normal(points):
    """A polygon's normal by Newell's method (not normalised)."""
    nx = ny = nz = 0.0
    count = len(points)
    for i in range(count):
        a = points[i]
        b = points[(i + 1) % count]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    return (nx, ny, nz)


def _signed_area_2d(loop):
    """Signed area of a 2D loop: positive counter-clockwise."""
    area = 0.0
    count = len(loop)
    for i in range(count):
        x1, y1 = loop[i]
        x2, y2 = loop[(i + 1) % count]
        area += x1 * y2 - x2 * y1
    return area * 0.5


def _dedupe_loop(loop):
    """A loop without repeated consecutive points."""
    out = []
    for point in loop:
        if not out or (abs(point[0] - out[-1][0]) > 1e-9
                       or abs(point[1] - out[-1][1]) > 1e-9):
            out.append(point)
    while len(out) > 1 and abs(out[0][0] - out[-1][0]) <= 1e-9 \
            and abs(out[0][1] - out[-1][1]) <= 1e-9:
        out.pop()
    return out


def _face_loops_3d(face, matrix=None):
    """(outer, holes) point tuples of a face, or None.

    The outer loop comes from ``face.vertices`` (positions, the
    spelling the sweep example uses) or ``face.loop``; holes
    from ``face.holes`` or ``face.hole_loops``. A placement
    matrix maps the points into world coordinates.
    """
    raw = getattr(face, "vertices", None)
    if raw is None:
        raw = getattr(face, "loop", None)
    if raw is None:
        try:
            raw = list(face)
        except Exception:
            return None
    try:
        outer = [_vertex_point(point) for point in list(raw)]
    except Exception:
        return None
    if len(outer) < 3 or any(point is None for point in outer):
        return None
    holes = []
    raw_holes = getattr(face, "holes", None)
    if raw_holes is None:
        raw_holes = getattr(face, "hole_loops", None)
    for raw_loop in list(raw_holes or []):
        try:
            loop = [_vertex_point(point) for point in list(raw_loop)]
        except Exception:
            continue
        if len(loop) >= 3 and all(point is not None
                                  for point in loop):
            holes.append(loop)
    if matrix is not None and QVector3D is not None:
        try:
            mapped = [_to_tuple(matrix.map(
                QVector3D(float(p[0]), float(p[1]), float(p[2]))))
                for p in outer]
            if all(point is not None for point in mapped):
                outer = mapped
                holes = [[_to_tuple(matrix.map(QVector3D(
                    float(p[0]), float(p[1]), float(p[2]))))
                    for p in loop] for loop in holes]
                holes = [loop for loop in holes
                         if all(point is not None for point in loop)]
        except Exception:
            pass
    return (outer, holes)


def _placements_of(group):
    """(placement, matrix) pairs for a group and its children.

    ``iter_placements`` is the documented idiom; without it the
    group and its children are walked directly, each with its
    own xform.
    """
    if iter_placements is not None:
        try:
            result = [(placement, matrix)
                      for placement, matrix in iter_placements(group)]
            if result:
                return result
        except Exception:
            pass
    result = []
    stack = [group]
    while stack:
        item = stack.pop()
        result.append((item, getattr(item, "xform", None)))
        try:
            children = list(getattr(item, "children", None) or [])
        except Exception:
            children = []
        stack.extend(children)
    return result


def _is_face_like(item):
    """True when a selected item looks like a face itself."""
    if item is None:
        return False
    try:
        if getattr(item, "mesh", None) is not None:
            return False
    except Exception:
        pass
    if _is_edge_like(item):
        return False
    if getattr(item, "vertices", None) is not None:
        return True
    if getattr(item, "holes", None) is not None:
        return True
    return (getattr(item, "loop", None) is not None
            and getattr(item, "attrs", None) is not None)


def _profile_from_loops(outer3d, holes3d, up, name, source):
    """A _Profile from a face's 3D loops, or None if degenerate.

    The section's vertical is the height axis projected into
    the face's plane, so a profile drawn in a vertical plane
    keeps its drawn up; its horizontal is then the thickness
    direction. A profile drawn flat (its plane perpendicular
    to the height axis) falls back to the plane's own axes.
    """
    normal = _norm(_newell_normal(outer3d))
    if normal is None:
        return None
    up_n = _norm(up) or (0.0, 0.0, 1.0)
    along = _dot(up_n, normal)
    v_axis = _norm(_sub(up_n, _mul(normal, along)))
    if v_axis is not None and abs(along) < 0.995:
        u_axis = _cross(v_axis, normal)
    else:
        # The face lies flat against the height axis: read it
        # in its own plane axes instead.
        if abs(normal[2]) < 0.9:
            ref = (0.0, 0.0, 1.0)
        else:
            ref = (1.0, 0.0, 0.0)
        u_axis = _norm(_cross(ref, normal))
        if u_axis is None:
            return None
        v_axis = _cross(normal, u_axis)
    count = float(len(outer3d))
    centre = (sum(p[0] for p in outer3d) / count,
              sum(p[1] for p in outer3d) / count,
              sum(p[2] for p in outer3d) / count)

    def to_2d(points):
        out = []
        for point in points:
            rel = _sub(point, centre)
            out.append((_dot(rel, u_axis), _dot(rel, v_axis)))
        return _dedupe_loop(out)

    outer = to_2d(outer3d)
    if len(outer) < 3 or abs(_signed_area_2d(outer)) < 1e-12:
        return None
    if _signed_area_2d(outer) < 0.0:
        outer.reverse()
    holes = []
    for loop3d in holes3d:
        loop = to_2d(loop3d)
        if len(loop) < 3 or abs(_signed_area_2d(loop)) < 1e-12:
            continue
        if _signed_area_2d(loop) > 0.0:
            loop.reverse()
        holes.append(loop)
    # Anchor like the rectangle: centred on the line, base on it.
    us = [p[0] for p in outer]
    vs = [p[1] for p in outer]
    shift_u = (min(us) + max(us)) / 2.0
    shift_v = min(vs)
    if max(us) - min(us) < 1e-9 or max(vs) - min(vs) < 1e-9:
        return None
    outer = [(u - shift_u, v - shift_v) for (u, v) in outer]
    holes = [[(u - shift_u, v - shift_v) for (u, v) in loop]
             for loop in holes]
    return _Profile(outer, holes, name, source)


def capture_profile(scene, up=(0.0, 0.0, 1.0)):
    """The profile from the current selection.

    Returns (profile, reason). The selection is meant to be
    the group that holds the profile face: its largest face is
    the section, in world coordinates. A directly selected
    face works too. A volume this plugin built is never taken
    as a profile. ``up`` is the panel's height axis, which
    becomes the section's vertical.
    """
    try:
        selected = list(getattr(scene, "selection", None) or [])
    except Exception:
        selected = []
    best = None  # (area, outer, holes, name, source)
    for item in selected:
        if _is_volume_group(item):
            continue
        if _group_mesh(item) is None \
                and not getattr(item, "children", None):
            continue
        try:
            label = str(getattr(item, "name", "") or "profile")
        except Exception:
            label = "profile"
        for placement, matrix in _placements_of(item):
            mesh = _group_mesh(placement)
            try:
                faces = list(getattr(mesh, "faces", None) or [])
            except Exception:
                faces = []
            for face in faces:
                if getattr(face, "interior", False):
                    continue
                loops = _face_loops_3d(face, matrix)
                if loops is None:
                    continue
                outer, holes = loops
                area = _length(_newell_normal(outer)) * 0.5
                if best is None or area > best[0]:
                    best = (area, outer, holes, label, item)
    if best is None:
        for item in selected:
            if not _is_face_like(item):
                continue
            loops = _face_loops_3d(item)
            if loops is None:
                continue
            outer, holes = loops
            area = _length(_newell_normal(outer)) * 0.5
            if best is None or area > best[0]:
                best = (area, outer, holes, "selected face", None)
    if best is None:
        return (None, "Select the group that holds the "
                      "profile face.")
    _area, outer, holes, label, source = best
    profile = _profile_from_loops(outer, holes, up, label, source)
    if profile is None:
        return (None, "The profile face is degenerate: draw a "
                      "closed face with area.")
    return (profile, "")


def _thickness_dir(direction, up):
    """The thickness direction for a line: its direction
    crossed with the height axis, with the parallel fallback
    the slab uses."""
    along = _norm(direction)
    if along is None:
        return None
    normal = _cross(along, up)
    if _length(normal) < 1e-9:
        if abs(up[1]) < 0.9:
            ref = (0.0, 1.0, 0.0)
        else:
            ref = (1.0, 0.0, 0.0)
        normal = _cross(up, ref)
    return _norm(normal)


def _ordered_outward(points, outward):
    """(points, reversed) with the normal pointing ``outward``."""
    points = list(points)
    if _dot(_newell_normal(points), outward) < 0.0:
        points.reverse()
        return (points, True)
    return (points, False)


def _key3(point):
    return (round(point[0], 9), round(point[1], 9),
            round(point[2], 9))


def _split_level_segments(flat, u, v, up):
    """Flat segments of one level split at their crossings.

    ``flat`` items carry a, b, source, level, a2, b2. Returns
    sub-segments (a, b, source, level) split wherever two
    centrelines cross or touch, so a T junction and an X
    crossing become graph vertices. Identical sub-segments
    (collinear overlaps) are kept once.
    """
    subsegs = []
    seen = set()
    for i, item in enumerate(flat):
        a2, b2 = item["a2"], item["b2"]
        points = [a2, b2]
        for j, other in enumerate(flat):
            if i == j:
                continue
            for point in _seg_intersect(a2, b2, other["a2"],
                                        other["b2"]):
                points.append(point)
        dx = b2[0] - a2[0]
        dy = b2[1] - a2[1]
        length2 = dx * dx + dy * dy
        if length2 < _EPS:
            continue

        def param(point):
            return ((point[0] - a2[0]) * dx
                    + (point[1] - a2[1]) * dy) / length2

        points.sort(key=param)
        cleaned = []
        for point in points:
            if not cleaned or abs(param(point)
                                  - param(cleaned[-1])) > 1e-9:
                cleaned.append(point)
        for k in range(len(cleaned) - 1):
            p2, q2 = cleaned[k], cleaned[k + 1]
            if math.hypot(q2[0] - p2[0], q2[1] - p2[1]) \
                    < MIN_SEGMENT_LENGTH:
                continue
            a = _to_3d(p2[0], p2[1], item["level"], u, v, up)
            b = _to_3d(q2[0], q2[1], item["level"], u, v, up)
            key = (_key3(a), _key3(b))
            if key in seen or (key[1], key[0]) in seen:
                continue
            seen.add(key)
            subsegs.append((a, b, item["source"], item["level"]))
    return subsegs


def _profile_chains(subsegs):
    """Chains of connected sub-segments, for sweeping.

    At each vertex, incident edges that continue each other are
    paired: an ordinary corner pairs its two edges, and at a T
    or X junction the straight continuations pair up, so the
    main line sweeps through the junction as one chain and the
    branch is its own chain. A fold too sharp to mitre (turn
    sharper than 150 degrees) does not pair: the chain ends
    there and a new one begins. A closed loop of lines is a
    closed chain. Each chain is {"points", "sources", "edges",
    "closed"}: the stations to sweep through, the sources its
    lines came from, and whether it closes on itself.
    """
    vertices = {}
    adjacency = {}
    for idx, (a, b, _source, _level) in enumerate(subsegs):
        ka, kb = _key3(a), _key3(b)
        vertices[ka] = a
        vertices[kb] = b
        adjacency.setdefault(ka, []).append((idx, kb))
        adjacency.setdefault(kb, []).append((idx, ka))

    def edge_dir(idx, from_key):
        a, b = subsegs[idx][0], subsegs[idx][1]
        if _key3(a) == from_key:
            return _norm(_sub(b, a))
        return _norm(_sub(a, b))

    # Pair incident edges at each vertex: (key, edge) -> edge.
    pairing = {}
    for key, incident in adjacency.items():
        if len(incident) == 2:
            d1 = edge_dir(incident[0][0], key)
            d2 = edge_dir(incident[1][0], key)
            # A spatial neighbour point -- one run flat, the
            # other leaving the plane -- always pairs, even
            # past the fold limit: breaking the chain there
            # is what loses the connection, and the spatial
            # fillet at that corner joins the two runs.
            spatial = d1 is not None and d2 is not None \
                and (abs(d1[2]) > 1e-9 or abs(d2[2]) > 1e-9)
            if d1 is not None and d2 is not None \
                    and (spatial
                         or _dot(d1, d2) <= 0.8660254):
                pairing[(key, incident[0][0])] = incident[1][0]
                pairing[(key, incident[1][0])] = incident[0][0]
            continue
        if len(incident) < 3:
            continue
        # Junction: pair the straightest continuations first.
        unpaired = [idx for idx, _other in incident]
        dirs = {idx: edge_dir(idx, key) for idx in unpaired}
        # Internal lines pair with internal lines and the
        # external frame pairs with itself: at a hexagon
        # vertex the straightest continuation mixes a spoke
        # with a ring segment and breaks the ring, which is
        # what left the frame open. Same class wins over
        # straightness, and a same-class pair may turn as
        # a corner does.
        internal = _internal_segments(
            [(s[0], s[1], s[2]) for s in subsegs])

        def is_internal(idx):
            return (_key3(subsegs[idx][0]),
                    _key3(subsegs[idx][1])) in internal

        while len(unpaired) >= 2:
            best = None
            for i in range(len(unpaired)):
                for j in range(i + 1, len(unpaired)):
                    d1, d2 = dirs[unpaired[i]], dirs[unpaired[j]]
                    if d1 is None or d2 is None:
                        continue
                    dot = _dot(d1, d2)
                    same = is_internal(unpaired[i]) == \
                        is_internal(unpaired[j])
                    score = dot - (2.0 if same else 0.0)
                    if best is None or score < best[0]:
                        best = (score, unpaired[i], unpaired[j],
                                dot, same)
            if best is None:
                break
            if best[4]:
                if best[3] > 0.8660254:
                    break
            elif best[3] > -0.8660254:
                break
            _score, first, second = best[0], best[1], best[2]
            pairing[(key, first)] = second
            pairing[(key, second)] = first
            unpaired.remove(first)
            unpaired.remove(second)

    used = [False] * len(subsegs)
    chains = []

    def other_key(idx, key):
        a, b = subsegs[idx][0], subsegs[idx][1]
        return _key3(b) if _key3(a) == key else _key3(a)

    for idx, (a, b, source, _level) in enumerate(subsegs):
        if used[idx]:
            continue
        used[idx] = True
        points = [a, b]
        edges = [idx]
        sources = [source]
        closed = False
        # Extend forward from b, following the pairings.
        edge, key = idx, _key3(b)
        while True:
            following = pairing.get((key, edge))
            if following is None or used[following]:
                break
            used[following] = True
            next_key = other_key(following, key)
            if next_key == _key3(points[0]) and len(points) >= 2:
                edges.append(following)
                sources.append(subsegs[following][2])
                closed = True
                break
            points.append(vertices[next_key])
            edges.append(following)
            sources.append(subsegs[following][2])
            edge, key = following, next_key
        # Extend backward from a, unless the chain already
        # closed on itself.
        if not closed:
            edge, key = idx, _key3(a)
            while True:
                following = pairing.get((key, edge))
                if following is None or used[following]:
                    break
                used[following] = True
                next_key = other_key(following, key)
                if next_key == _key3(points[-1]) \
                        and len(points) >= 2:
                    edges.insert(0, following)
                    sources.insert(0, subsegs[following][2])
                    closed = True
                    break
                points.insert(0, vertices[next_key])
                edges.insert(0, following)
                sources.insert(0, subsegs[following][2])
                edge, key = following, next_key
        chains.append({"points": points, "sources": sources,
                       "edges": edges, "closed": closed})
    # A closed chain of two stations is two lines between the
    # same points: sweep each on its own instead of a tube
    # folded back on itself.
    result = []
    for chain in chains:
        if chain["closed"] and len(chain["points"]) < 3:
            for idx in chain["edges"]:
                a, b, source, _level = subsegs[idx]
                result.append({"points": [a, b],
                               "sources": [source],
                               "edges": [idx], "closed": False})
        else:
            result.append(chain)
    return result


def _slide_to_plane(point, direction, plane_point, normal,
                    limit=None):
    """Slide a point along direction onto a plane."""
    denom = _dot(direction, normal)
    if abs(denom) < 1e-12:
        return point
    step = _dot(_sub(plane_point, point), normal) / denom
    if limit is not None:
        step = max(-limit, min(limit, step))
    return _add(point, _mul(direction, step))


def _bisector_normal(triples, point, travel,
                     up=(0.0, 0.0, 1.0)):
    """Cut plane: (normal, offset in widths, exact).

    Travel is the member's direction through the junction.
    Normally the cut is the bisector plane, halving the
    angle between this member and the members it meets.
    But when the angle is obtuse (over 90 degrees) and this
    member is the secondary one, the bisector would swing
    its end away from the main face's normal, generating a
    deviated volume. Then the secondary converges instead
    exactly at the intersection with the main face,
    following its normal and never passing it. None at
    a free end.
    """
    key = tuple(round(vv, 9) for vv in point)
    others = []  # (travel, length)
    own_length = 0.0
    skipped_own = False
    for (a, b, _source) in triples:
        if _point_on_segment(point, a, b):
            # A line passes through: end square to own travel,
            # inside that volume.
            return (travel, 0.0, False)
        for end, other_end in ((a, b), (b, a)):
            if tuple(round(vv, 9) for vv in end) != key:
                continue
            away = _norm(_sub(other_end, end))
            if away is None:
                continue
            other_travel = _mul(away, -1.0)
            length = _length(_sub(other_end, end))
            if not skipped_own and _length(
                    _sub(other_travel, travel)) < 1e-9:
                skipped_own = True
                own_length = length
                continue
            others.append((other_travel, length))
    if not others:
        return None
    total = (0.0, 0.0, 0.0)
    for other_travel, _length_ in others:
        total = _add(total, other_travel)
    reference = _norm(total)
    if reference is None:
        return (travel, 0.0, False)
    # Hierarchy: flat before rising, longer before shorter.
    def rank(direction, length):
        return (abs(_dot(direction, up)), -length)
    main_travel, main_length = min(
        others, key=lambda item: rank(item[0], item[1]))
    # A tie (symmetric peak) keeps both members on the
    # bisector plane.
    own_is_main = rank(travel, own_length) <= rank(
        main_travel, main_length)
    # Every member stops exactly on the bisector plane,
    # obtuse junctions included: it is the rigid frontier
    # between the members, so no face crosses through the
    # neighbour at the connection. Exact: no slide limit
    # may leave a point short of, or beyond, the plane.
    if _dot(travel, reference) < 0.0:
        normal = _norm(_sub(travel, reference))
        if normal is not None and _dot(normal, travel) > 0.05:
            return (normal, 0.0, True)
    normal = _norm(_sub(travel, reference))
    if normal is None or _dot(normal, travel) < 0.05:
        return (travel, 0.0, True)
    # Exact at every junction, acute included: a capped
    # slide stops short of the plane and one face slips
    # over the other without truly meeting. Rigorous
    # meeting means every end point lands on the plane.
    return (normal, 0.0, True)


def _sweep_chain_group(chain, profile, up, name, color,
                       cut_start=None, cut_end=None):
    """One chain swept with the profile, as a classic group.

    The section stands vertical on each station point, its
    base on the line, centred on it: u along the thickness
    direction, v along the height axis. At an interior
    corner the station is doubled -- one ring in the
    incoming run's frame, one in the outgoing run's -- and
    the loft between them is a zero-radius fillet transition
    filling the wedge between the two sections. Open ends
    are capped with the profile face itself. The result is
    one closed manifold volume, or None on failure.
    """
    if Group is None or Mesh is None or QVector3D is None:
        return None
    points = list(chain["points"])
    closed = chain["closed"]
    count = len(points)
    if count < 2:
        return None
    spans = count if closed else count - 1
    dirs = []
    for i in range(spans):
        direction = _norm(_sub(points[(i + 1) % count], points[i]))
        if direction is None:
            return None
        dirs.append(direction)
    # Stations: (point, direction, thickness dir, cut). At a
    # corner or a junction end, the ring points extend along
    # the run and converge onto the bisector plane, so both
    # members end exactly on that plane and meet face to
    # face. A cut is (travel, plane point, plane normal).
    vc = getattr(profile, "centroid_v", profile.height / 2.0)
    stations = []

    def corner_station(point, dir_in, dir_out):
        # Rigid section at the corner, the sweep example's
        # method: the ring stands perpendicular to the
        # bisector tangent and never distorts. Sliding ring
        # points onto a plane deforms the section and sends
        # inner points of a round profile across the
        # neighbouring span; a rigid rotated ring cannot.
        if _dot(dir_in, dir_out) > 0.999999:
            stations.append((point, dir_in,
                             _thickness_dir(dir_in, up), None))
            return
        bisector = _norm(_add(dir_in, dir_out)) or dir_out
        spatial = abs(_dot(dir_in, up)
                      - _dot(dir_out, up)) > 1e-9
        if spatial:
            # Spatial fillet at the raised point: square
            # rings in each run's frame, joined by
            # intermediate rings whose frame turns in steps
            # from the incoming to the outgoing direction,
            # so the connection to both neighbours is kept
            # through the height change.
            steps = 4
            for k in range(steps + 1):
                frac = k / float(steps)
                direction = _norm(_add(
                    _mul(dir_in, 1.0 - frac),
                    _mul(dir_out, frac))) or bisector
                plan = _norm(_sub(bisector, _mul(
                    up, _dot(bisector, up)))) or bisector
                centre = _add(point, _mul(
                    plan, (frac - 0.5) * min(profile.width, 0.4) * 0.5))
                stations.append((centre, direction,
                                 _thickness_dir(direction, up),
                                 None))
            return
        stations.append((point, bisector,
                         _thickness_dir(bisector, up), None))

    if closed:
        for i in range(count):
            corner_station(points[i], dirs[i - 1], dirs[i])
    else:
        stations.append((points[0], dirs[0],
                         _thickness_dir(dirs[0], up), cut_start))
        for i in range(1, count - 1):
            corner_station(points[i], dirs[i - 1], dirs[i])
        stations.append((points[-1], dirs[-1],
                         _thickness_dir(dirs[-1], up), cut_end))
    # Parallel transport of the section frame: each
    # station inherits the previous station's thickness
    # direction, projected perpendicular to its own
    # direction. The connection therefore disregards the
    # height axis -- a run parallel to that axis no longer
    # loses its reference and flips the section, which is
    # what opened the joint where a vertical run met a
    # horizontal one. The height axis only seeds the
    # first station.
    transported = []
    previous_thick = None
    for (point, direction, thick, cut) in stations:
        if previous_thick is not None:
            projected = _norm(_sub(
                previous_thick,
                _mul(direction,
                     _dot(previous_thick, direction))))
            if projected is not None:
                thick = projected
        transported.append((point, direction, thick, cut))
        previous_thick = thick
    stations = transported
    loops2d = [profile.outer] + profile.holes
    rings = []
    # Cap the slide at half the profile width: a wide, flat
    # profile would otherwise stretch into a long triangle
    # reaching for the bisector plane.
    limit = profile.width / 2.0
    for (point, direction, thick, cut) in stations:
        if thick is None:
            return None
        # Section perpendicular to the path, the sweep
        # method: the profile's vertical axis turns with
        # the direction instead of staying on the height
        # axis, so an inclined run keeps its full apparent
        # diameter instead of reading flattened by the
        # cosine of the inclination.
        v_axis = _norm(_cross(thick, direction)) or up
        station = []
        for loop in loops2d:
            ring = []
            for (pu, pv) in loop:
                ring_point = _add(
                    point, _add(_mul(thick, pu),
                                _mul(v_axis, pv)))
                if cut is not None and len(cut) > 4 and cut[4]:
                    # Branch end at a junction of more than
                    # two lines: advance the whole ring,
                    # rigid, into the main volume. Sliding
                    # its points to a plane deforms the
                    # section and makes the strange
                    # connection at a three-line vertex.
                    ring_point = _add(
                        ring_point, _mul(cut[0], cut[4]))
                elif cut is not None:
                    exact = len(cut) > 3 and cut[3]
                    ring_point = _slide_to_plane(
                        ring_point, cut[0], cut[1], cut[2],
                        None if exact else limit)
                ring.append(ring_point)
            station.append(ring)
        rings.append(station)
    try:
        mesh = Mesh()

        def add_face(loop3d, holes3d, outward):
            ordered, was_reversed = _ordered_outward(loop3d,
                                                     outward)
            holes = [list(reversed(hole)) if was_reversed
                     else list(hole) for hole in holes3d]
            pts = [QVector3D(float(p[0]), float(p[1]), float(p[2]))
                   for p in ordered]
            holes_pts = [[QVector3D(float(p[0]), float(p[1]),
                                    float(p[2])) for p in hole]
                         for hole in holes]
            try:
                face = mesh.add_face(pts, holes_pts or None)
            except TypeError:
                face = mesh.add_face(pts)
            if color is not None and face is not None:
                try:
                    face.attrs["color"] = tuple(
                        float(vv) for vv in color)
                except Exception:
                    pass
            return face

        total = len(stations)
        span_count = total if closed else total - 1
        for i in range(span_count):
            j = (i + 1) % total
            thick_i = stations[i][2]
            thick_j = stations[j][2]
            thick = _norm(_add(thick_i, thick_j)) or thick_i
            for loop_idx, loop2d in enumerate(loops2d):
                ring_i = rings[i][loop_idx]
                ring_j = rings[j][loop_idx]
                size = len(loop2d)
                for k in range(size):
                    k2 = (k + 1) % size
                    du = loop2d[k2][0] - loop2d[k][0]
                    dv = loop2d[k2][1] - loop2d[k][1]
                    outward = _add(_mul(thick, dv), _mul(up, -du))
                    quad = [ring_i[k], ring_i[k2],
                            ring_j[k2], ring_j[k]]
                    add_face(quad, [], outward)
        if not closed:
            add_face(rings[0][0], rings[0][1:],
                     _mul(dirs[0], -1.0))
            add_face(rings[-1][0], rings[-1][1:], dirs[-1])
        group = Group(mesh, name=name)
        if color is not None:
            try:
                group.material = {"color": tuple(
                    float(vv) for vv in color)}
            except Exception:
                pass
        return group
    except Exception:
        return None


def _point_on_segment(point, a, b):
    """True when point lies in the interior of segment a-b."""
    delta = _sub(b, a)
    length2 = _dot(delta, delta)
    if length2 < MIN_SEGMENT_LENGTH ** 2:
        return False
    t = _dot(_sub(point, a), delta) / length2
    if t <= 1e-9 or t >= 1.0 - 1e-9:
        return False
    closest = _add(a, _mul(delta, t))
    return _length(_sub(point, closest)) < 1e-7


def _junction_sphere(point, radius, up, name, color):
    """A sphere volume at a junction of three or more lines.

    The members meet the sphere instead of each other: each
    branch ends at the junction point and the sphere fills
    the meeting, so no deformed cut and no cap poking
    through a neighbour. Welded, it reads as a ball joint.
    """
    import math as _math
    faces = []
    rings = 8
    sectors = 16
    grid = []
    for i in range(rings + 1):
        phi = _math.pi * i / rings
        row = []
        for j in range(sectors):
            theta = 2.0 * _math.pi * j / sectors
            row.append((
                point[0] + radius * _math.sin(phi)
                * _math.cos(theta),
                point[1] + radius * _math.sin(phi)
                * _math.sin(theta),
                point[2] + radius * _math.cos(phi)))
        grid.append(row)
    for i in range(rings):
        for j in range(sectors):
            j2 = (j + 1) % sectors
            quad = [grid[i][j], grid[i][j2],
                    grid[i + 1][j2], grid[i + 1][j]]
            if len(set(quad)) >= 3:
                faces.append(quad)
    if not faces:
        return None
    return _make_face_group(faces, name, color)


def _internal_segments(triples):
    """Keys of the internal segments: bridges of the line
    graph, segments that belong to no cycle. A spoke from
    a hexagon vertex to its centre is internal; the ring
    segments are not. Only internal lines take the
    setback offset at a junction.
    """
    adjacency = {}
    edges = []
    for (a, b, _source) in triples:
        ka, kb = _key3(a), _key3(b)
        index = len(edges)
        edges.append((ka, kb))
        adjacency.setdefault(ka, []).append((kb, index))
        adjacency.setdefault(kb, []).append((ka, index))
    discovery = {}
    low = {}
    bridges = set()
    clock = [0]

    def visit(node, parent_edge):
        clock[0] += 1
        discovery[node] = low[node] = clock[0]
        for (other, index) in adjacency.get(node, []):
            if index == parent_edge:
                continue
            if other in discovery:
                low[node] = min(low[node], discovery[other])
            else:
                visit(other, index)
                low[node] = min(low[node], low[other])
                if low[other] > discovery[node]:
                    bridges.add(index)

    for node in list(adjacency):
        if node not in discovery:
            visit(node, -1)
    return set(edges[i] for i in bridges) | set(
        (edges[i][1], edges[i][0]) for i in bridges)


def _build_profile_volumes(triples, profile, up, u, v, color,
                           start_index):
    """Sweep the profile along the segments' chains.

    B-rep junction concept: no member is cut to meet
    another. A chain is one whole solid, set back from a
    junction point by half the profile width, and the
    boolean union of the overlapping solids traces the
    real intersection curves and sews the outer shell --
    the meeting is exact by construction, at a two-line
    corner and at a three-line vertex alike. The edge
    blend layer is the softening post-step on the
    intersection edges. Returns (built, next_index).
    """
    built = []
    index = int(start_index)
    degree = {}
    for (a, b, _source) in triples:
        for point in (a, b):
            entry = degree.setdefault(_key3(point),
                                      (point, 0))
            degree[_key3(point)] = (point, entry[1] + 1)
    internal = _internal_segments(triples)
    for chain in _chains_for_triples(triples, up, u, v):
        points = list(chain["points"])
        if not chain["closed"] and len(points) >= 2:
            ext = profile.width / 2.0
            # Junction detection, the step FollowMe lacks:
            # at a vertex of more than two lines, the
            # internal branch does not run through the
            # junction. It takes a setback offset -- half
            # the profile width back along its own line --
            # and butts against the main volume's surface,
            # so it never crosses or contaminates the
            # connection. The union then only has to fuse
            # a touching face, not sort out a crossing.
            # The external ring does the opposite: its
            # chain ends at a junction advance half the
            # profile width, so neighbouring ring members
            # overlap and the union closes the corner
            # instead of leaving an open gap with caps
            # showing.
            direction = _norm(_sub(points[1], points[0]))
            if direction is not None and degree.get(
                    _key3(points[0]), (None, 0))[1] >= 3:
                if (_key3(points[0]),
                        _key3(points[1])) in internal:
                    points[0] = _add(points[0],
                                     _mul(direction, ext))
            direction = _norm(_sub(points[-1], points[-2]))
            if direction is not None and degree.get(
                    _key3(points[-1]), (None, 0))[1] >= 3:
                if (_key3(points[-1]),
                        _key3(points[-2])) in internal:
                    points[-1] = _sub(points[-1],
                                      _mul(direction, ext))
            chain = dict(chain)
            chain["points"] = points
        name = "%s Sweep %02d" % (PREFIX, index)
        index += 1
        group = _sweep_chain_group(chain, profile, up, name,
                                   color, None, None)
        if group is not None:
            built.append((group, chain["sources"]))
    return (built, index)


def _is_junction(point, triples):
    """A point where lines meet: shared endpoint of two or
    more lines, or landing in another line's interior."""
    key = tuple(round(vv, 9) for vv in point)
    count = 0
    for (a, b, _source) in triples:
        for end in (a, b):
            if tuple(round(vv, 9) for vv in end) == key:
                count += 1
        if _point_on_segment(point, a, b):
            return True
    return count >= 2


def _face_color(face):
    """A face's painted colour as a tuple, or None."""
    try:
        raw = (getattr(face, "attrs", None) or {}).get("color")
        if raw is not None and len(raw) >= 3:
            return (float(raw[0]), float(raw[1]), float(raw[2]))
    except Exception:
        pass
    return None


def _group_color(group):
    """A group's material colour as a tuple, or None."""
    try:
        material = getattr(group, "material", None) or {}
        raw = material.get("color")
        if raw is not None and len(raw) >= 3:
            return (float(raw[0]), float(raw[1]), float(raw[2]))
    except Exception:
        pass
    return None


def _module_frame(forward_axis, up):
    """(forward, side, up) axes for reading a module.

    The forward axis is the one the user chose: it will run
    along the line. The module's up is the height axis where
    possible, so a module drawn standing keeps standing.
    """
    forward = HEIGHT_AXES.get(str(forward_axis), (1.0, 0.0, 0.0))
    v_axis = None
    for candidate in (up, (0.0, 0.0, 1.0), (0.0, 1.0, 0.0),
                      (1.0, 0.0, 0.0)):
        projected = _norm(_sub(
            candidate, _mul(forward, _dot(candidate, forward))))
        if projected is not None:
            v_axis = projected
            break
    side = _cross(forward, v_axis)
    return (forward, side, v_axis)


# ------------------------------------------------------------------
# Module copies along the lines, and welding into single volumes.
#
# Besides the profile, a whole group can be distributed along
# the lines -- columns, balusters, repeated panels -- the
# group copy of the sweep example plugin. The user selects
# the group that holds the module and captures it; copies are
# then placed along each chain of lines, at the vertices, in
# an even count, or at a fixed spacing. The module is anchored
# like the profile: base on the line, centred on it, its
# forward axis along the line and its up along the height
# axis. Copies are baked geometry named "BL Copy NN", and
# they stay subordinate to the lines: the panel remembers the
# module and the distribution, so the Update controls rebuild
# the copies where the lines now are. Clearing the module and
# updating removes the copies.
#
# Copies alone do not weld anything, and neither do the chain
# volumes of a custom profile at a T or X junction: they
# overlap. Welding into a single volume is a boolean union,
# so when "Weld volumes" is on, the volumes one build makes
# that overlap or touch are fused with IngeTrazo's native
# solid boolean (core.solids, manifold3d) as an internal step
# of the build. The result is still subordinate to the
# reference lines -- it is rebuilt from them on every Update
# -- and when the boolean is unavailable or refuses a case,
# the overlapping volumes are kept as they were and the
# status line says so.
# ------------------------------------------------------------------

# A safety cap on distributed copies in one build.
MAX_COPIES = 2000

COPY_MODES = ("vertices", "count", "spacing")


class _Module:
    """A captured group to copy along the lines.

    ``faces`` are (outer, holes, color) in local coordinates
    (forward, side, up), anchored like the profile: centred
    on forward and side, base at up = 0. ``source`` is the
    group the module came from; its edges are never read as
    reference lines.
    """

    __slots__ = ("faces", "name", "source", "size")

    def __init__(self, faces, name="", source=None):
        self.faces = faces
        self.name = str(name or "module")
        self.source = source
        points = [point for outer, _holes, _color in faces
                  for point in outer]
        self.size = tuple(
            max(p[i] for p in points) - min(p[i] for p in points)
            for i in range(3))


def _face_color(face):
    """A face's painted colour as a tuple, or None."""
    try:
        raw = (getattr(face, "attrs", None) or {}).get("color")
        if raw is not None and len(raw) >= 3:
            return (float(raw[0]), float(raw[1]), float(raw[2]))
    except Exception:
        pass
    return None


def _group_color(group):
    """A group's material colour as a tuple, or None."""
    try:
        material = getattr(group, "material", None) or {}
        raw = material.get("color")
        if raw is not None and len(raw) >= 3:
            return (float(raw[0]), float(raw[1]), float(raw[2]))
    except Exception:
        pass
    return None


def _module_frame(forward_axis, up):
    """(forward, side, up) axes for reading a module.

    The forward axis is the one the user chose: it will run
    along the line. The module's up is the height axis where
    possible, so a module drawn standing keeps standing.
    """
    forward = HEIGHT_AXES.get(str(forward_axis), (1.0, 0.0, 0.0))
    v_axis = None
    for candidate in (up, (0.0, 0.0, 1.0), (0.0, 1.0, 0.0),
                      (1.0, 0.0, 0.0)):
        projected = _norm(_sub(
            candidate, _mul(forward, _dot(candidate, forward))))
        if projected is not None:
            v_axis = projected
            break
    side = _cross(forward, v_axis)
    return (forward, side, v_axis)


def capture_module(scene, up=(0.0, 0.0, 1.0), forward_axis="X"):
    """The module from the current selection.

    Returns (module, reason). The selection is meant to be
    the group that holds the module; when several groups are
    selected, the one with the largest total face area is the
    module. Its faces are read in world coordinates. A volume
    this plugin built is never taken as a module.
    """
    try:
        selected = list(getattr(scene, "selection", None) or [])
    except Exception:
        selected = []
    best = None  # (area, faces, name, source)
    for item in selected:
        if _is_volume_group(item):
            continue
        if _group_mesh(item) is None \
                and not getattr(item, "children", None):
            continue
        try:
            label = str(getattr(item, "name", "") or "module")
        except Exception:
            label = "module"
        faces = []
        area = 0.0
        for placement, matrix in _placements_of(item):
            mesh = _group_mesh(placement)
            try:
                mesh_faces = list(getattr(mesh, "faces", None)
                                  or [])
            except Exception:
                mesh_faces = []
            for face in mesh_faces:
                if getattr(face, "interior", False):
                    continue
                loops = _face_loops_3d(face, matrix)
                if loops is None:
                    continue
                outer, holes = loops
                area += _length(_newell_normal(outer)) * 0.5
                color = _face_color(face)
                if color is None:
                    color = _group_color(placement)
                if color is None:
                    color = _group_color(item)
                faces.append((outer, holes, color))
        if faces and (best is None or area > best[0]):
            best = (area, faces, label, item)
    if best is None:
        return (None, "Select the group that holds the module.")
    _area, world_faces, label, source = best
    forward, side, v_axis = _module_frame(forward_axis, up)

    def to_local(points):
        return [(_dot(point, forward), _dot(point, side),
                 _dot(point, v_axis)) for point in points]

    local_faces = [(to_local(outer),
                    [to_local(loop) for loop in holes], color)
                   for outer, holes, color in world_faces]
    points = [point for outer, _holes, _color in local_faces
              for point in outer]
    if len(points) < 3:
        return (None, "The module group has no faces to copy.")
    shift = tuple(
        (min(p[i] for p in points) + max(p[i] for p in points))
        / 2.0 if i < 2 else min(p[i] for p in points)
        for i in range(3))

    def anchored(points):
        return [(p[0] - shift[0], p[1] - shift[1],
                 p[2] - shift[2]) for p in points]

    faces = [(anchored(outer),
              [anchored(loop) for loop in holes], color)
             for outer, holes, color in local_faces]
    return (_Module(faces, label, source), "")


def _chains_for_triples(triples, up, u, v):
    """Chains of connected lines, flat and slanted alike.

    Flat segments of one level are split at crossings and
    chained. Slanted segments chain together with the rest
    in 3D: a slanted segment used to be a chain of its own,
    so at a spatial corner each run became a separate
    capped volume and the two crossed through each other
    at the connection. Chained, they share one ring at the
    corner and form a single volume.
    """
    segments = [(a, b, source) for (a, b, source) in triples
                if _length(_sub(b, a)) >= MIN_SEGMENT_LENGTH]
    has_slanted = any(
        abs(_dot(a, up) - _dot(b, up)) > 1e-9
        for (a, b, _source) in segments)
    if has_slanted:
        subsegs = [(a, b, source, _dot(a, up))
                   for (a, b, source) in segments]
        return _profile_chains(subsegs)
    flat_by_level = {}
    chains = []
    for (a, b, source) in segments:
        ha = _dot(a, up)
        item = {"a": a, "b": b, "source": source, "level": ha,
                "a2": _to_2d(a, u, v), "b2": _to_2d(b, u, v)}
        flat_by_level.setdefault(round(ha, 9), []).append(item)
    for level_key in sorted(flat_by_level):
        subsegs = _split_level_segments(flat_by_level[level_key],
                                        u, v, up)
        chains.extend(_profile_chains(subsegs))
    return chains


def _chain_stations(chain, mode, count, spacing):
    """(point, direction) stations along one chain.

    ``mode`` is "vertices" (a copy at every vertex), "count"
    (an even count along the chain) or "spacing" (a fixed
    spacing from the start), as in the sweep example.
    """
    points = chain["points"]
    closed = chain["closed"]
    total_points = len(points)
    if total_points < 2:
        return []
    spans = total_points if closed else total_points - 1
    dirs = []
    lengths = []
    for i in range(spans):
        delta = _sub(points[(i + 1) % total_points], points[i])
        length = _length(delta)
        if length < MIN_SEGMENT_LENGTH:
            return []
        dirs.append(_mul(delta, 1.0 / length))
        lengths.append(length)
    if mode == "vertices":
        stations = []
        for i in range(total_points):
            if closed:
                direction = _norm(_add(dirs[i - 1], dirs[i])) \
                    or dirs[i]
            elif i == 0:
                direction = dirs[0]
            elif i == total_points - 1:
                direction = dirs[-1]
            else:
                direction = _norm(_add(dirs[i - 1], dirs[i])) \
                    or dirs[i]
            stations.append((points[i], direction))
        return stations
    total = sum(lengths)
    if total < MIN_SEGMENT_LENGTH:
        return []
    positions = []
    if mode == "count":
        copies = max(int(count), 1)
        if closed:
            positions = [total * i / copies
                         for i in range(copies)]
        elif copies == 1:
            positions = [0.0]
        else:
            positions = [total * i / (copies - 1)
                         for i in range(copies)]
    else:  # spacing
        step = max(float(spacing), MIN_SEGMENT_LENGTH)
        index = 0
        while True:
            position = index * step
            if closed and position >= total - 1e-9:
                break
            if not closed and position > total + 1e-9:
                break
            positions.append(min(position, total))
            index += 1
            if index > MAX_COPIES:
                break
    stations = []
    for position in positions:
        walked = 0.0
        for i in range(spans):
            if position <= walked + lengths[i] + 1e-9 \
                    or i == spans - 1:
                along = min(max(position - walked, 0.0),
                            lengths[i])
                point = _add(points[i], _mul(dirs[i], along))
                stations.append((point, dirs[i]))
                break
            walked += lengths[i]
    return stations


def _copy_group(module, station, direction, up, name, color):
    """One baked copy of the module at a station, or None."""
    if Group is None or Mesh is None or QVector3D is None:
        return None
    along = _norm(direction)
    thick = _thickness_dir(direction, up)
    if along is None or thick is None:
        return None

    def place(local):
        forward, side, rise = local
        return _add(station,
                    _add(_mul(along, forward),
                         _add(_mul(thick, side),
                              _mul(up, rise))))

    try:
        mesh = Mesh()
        for outer, holes, face_color in module.faces:
            pts = [QVector3D(float(p[0]), float(p[1]),
                             float(p[2]))
                   for p in (place(point) for point in outer)]
            holes_pts = [[QVector3D(float(p[0]), float(p[1]),
                                    float(p[2]))
                          for p in (place(point) for point in loop)]
                         for loop in holes]
            try:
                face = mesh.add_face(pts, holes_pts or None)
            except TypeError:
                face = mesh.add_face(pts)
            paint = face_color if face_color is not None else color
            if paint is not None and face is not None:
                try:
                    face.attrs["color"] = tuple(
                        float(vv) for vv in paint)
                except Exception:
                    pass
        group = Group(mesh, name=name)
        if color is not None:
            try:
                group.material = {"color": tuple(
                    float(vv) for vv in color)}
            except Exception:
                pass
        return group
    except Exception:
        return None


def _build_copies(triples, module, up, u, v, color, start_index,
                  mode, count, spacing):
    """Copies of the module along the segments' chains.

    Returns (built, next_index, capped): built is a list of
    (group, sources), capped says the copy cap was hit.
    """
    built = []
    index = int(start_index)
    made = 0
    capped = False
    for chain in _chains_for_triples(triples, up, u, v):
        for station, direction in _chain_stations(
                chain, mode, count, spacing):
            if made >= MAX_COPIES:
                capped = True
                break
            name = "%s Copy %02d" % (PREFIX, index)
            index += 1
            group = _copy_group(module, station, direction, up,
                                name, color)
            if group is not None:
                built.append((group, chain["sources"]))
                made += 1
        if capped:
            break
    return (built, index, capped)


def _group_bounds(group):
    """(min, max) corners of a built group's mesh, or None."""
    mesh = _group_mesh(group)
    try:
        faces = list(getattr(mesh, "faces", None) or [])
    except Exception:
        faces = []
    points = []
    for face in faces:
        loops = _face_loops_3d(face)
        if loops is not None:
            points.extend(loops[0])
    if not points:
        return None
    return (tuple(min(p[i] for p in points) for i in range(3)),
            tuple(max(p[i] for p in points) for i in range(3)))


def _bounds_touch(first, second):
    """True when two bounds overlap or touch."""
    if first is None or second is None:
        return False
    for i in range(3):
        if first[0][i] > second[1][i] + 1e-9 \
                or second[0][i] > first[1][i] + 1e-9:
            return False
    return True



def _loop_normal(loop):
    """Newell normal of a 3D loop, or None when degenerate."""
    nx = ny = nz = 0.0
    count = len(loop)
    for i in range(count):
        a = loop[i]
        b = loop[(i + 1) % count]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    return _norm((nx, ny, nz))


def _simplify_loop_3d(loop):
    """Drop duplicate and collinear points from a 3D loop."""
    points = []
    for point in loop:
        if not points or _length(
                _sub(point, points[-1])) > 1e-9:
            points.append(point)
    if len(points) > 1 and _length(
            _sub(points[0], points[-1])) <= 1e-9:
        points.pop()
    changed = True
    while changed and len(points) > 3:
        changed = False
        kept = []
        count = len(points)
        for i in range(count):
            prev = points[(i - 1) % count]
            point = points[i]
            nxt = points[(i + 1) % count]
            d1 = _sub(point, prev)
            d2 = _sub(nxt, point)
            cross = _cross(d1, d2)
            scale = max(1.0, _length(d1), _length(d2))
            if _length(cross) <= 1e-9 * scale * scale and \
                    _dot(d1, d2) > 0.0:
                changed = True
                continue
            kept.append(point)
        points = kept
    return points


def _merge_coplanar(faces):
    """Merge coplanar faces sharing an edge, repeatedly.

    ``faces`` is a list of (outer, holes, color). Two faces
    in the same plane, facing the same way and sharing an
    edge, become one face whose loop is the union outline;
    the shared edge disappears. This is the post-step that
    fuses the extra edges at a junction into the central
    edge between them.
    """
    faces = [(list(outer), holes, color)
             for (outer, holes, color) in faces]
    merged_any = True
    while merged_any:
        merged_any = False
        for i in range(len(faces)):
            if merged_any:
                break
            outer_i, holes_i, color_i = faces[i]
            if holes_i:
                continue
            normal_i = _loop_normal(outer_i)
            if normal_i is None:
                continue
            edges_i = {}
            for k in range(len(outer_i)):
                a = outer_i[k]
                b = outer_i[(k + 1) % len(outer_i)]
                edges_i[(a, b)] = k
            for j in range(len(faces)):
                if j == i:
                    continue
                outer_j, holes_j, _color_j = faces[j]
                if holes_j:
                    continue
                normal_j = _loop_normal(outer_j)
                if normal_j is None or _dot(
                        normal_i, normal_j) < 0.999999:
                    continue
                shared = None
                for k in range(len(outer_j)):
                    a = outer_j[k]
                    b = outer_j[(k + 1) % len(outer_j)]
                    if (b, a) in edges_i:
                        shared = (a, b)
                        break
                if shared is None:
                    continue
                a, b = shared
                # Union outline: i the long way from a to b,
                # then j the long way from b to a, the shared
                # edge removed from both.
                start_i = outer_i.index(a)
                part_i = [outer_i[(start_i + k) % len(outer_i)]
                          for k in range(len(outer_i))]
                part_i = part_i[:part_i.index(b) + 1]
                start_j = outer_j.index(b)
                part_j = [outer_j[(start_j + k) % len(outer_j)]
                          for k in range(len(outer_j))]
                part_j = part_j[1:part_j.index(a)]
                outline = _simplify_loop_3d(part_i + part_j)
                if len(outline) < 3:
                    continue
                faces[i] = (outline, [], color_i)
                del faces[j]
                merged_any = True
                break
    return faces


def _edge_is_intermediate(edge):
    """True when an edge only separates coplanar faces.

    Such an edge is not a real corner of the volume: the
    faces on both sides lie in one plane, facing the same
    way. It is an intermediate edge left by a cut or by the
    boolean weld.
    """
    try:
        faces = list(getattr(edge, "faces", None) or [])
    except Exception:
        return False
    if len(faces) != 2:
        return False
    normals = []
    for face in faces:
        loops = _face_loops_3d(face)
        if loops is None:
            return False
        normal = _loop_normal(loops[0])
        if normal is None:
            return False
        normals.append(normal)
    # Coplanar faces, and the shallow facets of a round
    # profile: below about 35 degrees the edge is not a
    # real corner of the volume, it is one facet step of a
    # smooth surface, and softening it lets the tube read
    # as round instead of striped.
    return _dot(normals[0], normals[1]) > 0.8191520


def _fuse_edges(group, color=None):
    """Post-step: reduce intermediate edges to the central.

    Rebuilding the mesh would give every face its own
    vertices and the renderer would draw each boundary as a
    new intermediate edge -- the opposite of the goal. So
    nothing is rebuilt: an edge that only separates
    coplanar faces is marked soft, the way the program
    itself suppresses intermediate edges on smooth
    surfaces, and it disappears from the view while the
    central edge of the junction, a real corner, stays.
    Returns how many edges were softened.
    """
    mesh = _group_mesh(group)
    if mesh is None:
        return 0
    softened = 0
    for edge in _mesh_edges(mesh):
        if not _edge_is_intermediate(edge):
            continue
        try:
            edge.soft = True
            softened += 1
        except Exception:
            pass
    # Children hold their own meshes; reduce theirs too.
    try:
        children = list(getattr(group, "children", None) or [])
    except Exception:
        children = []
    for child in children:
        softened += _fuse_edges(child, color)
    return softened



def _orient_faces(group, color=None):
    """Post-step: make every face normal point outward.

    Instead of trusting the normal computed while
    sweeping, orient the finished volume: neighbouring
    faces must traverse their shared edge in opposite
    directions (breadth-first flip propagation), and the
    signed volume then decides which side is out. The
    mesh is rebuilt with the corrected windings, holes
    and colours kept. Any failure keeps the original.
    """
    mesh = _group_mesh(group)
    if mesh is None or Mesh is None or QVector3D is None:
        return group
    try:
        faces = list(getattr(mesh, "faces", None) or [])
    except Exception:
        return group
    loops = []
    for face in faces:
        got = _face_loops_3d(face)
        if got is None:
            return group
        loops.append(got)
    if not loops:
        return group
    edge_faces = {}
    for idx, (outer, _holes) in enumerate(loops):
        size = len(outer)
        for k in range(size):
            a = _key3(outer[k])
            b = _key3(outer[(k + 1) % size])
            edge_faces.setdefault((a, b), []).append(idx)
    flip = [None] * len(loops)
    for seed in range(len(loops)):
        if flip[seed] is not None:
            continue
        flip[seed] = False
        queue = [seed]
        while queue:
            idx = queue.pop()
            outer = loops[idx][0]
            size = len(outer)
            for k in range(size):
                a = _key3(outer[k])
                b = _key3(outer[(k + 1) % size])
                for other in edge_faces.get((a, b), []):
                    if other == idx:
                        continue
                    # Same directed edge: one must flip
                    # relative to the other.
                    want = not flip[idx]
                    if flip[other] is None:
                        flip[other] = want
                        queue.append(other)
                for other in edge_faces.get((b, a), []):
                    if other == idx:
                        continue
                    want = flip[idx]
                    if flip[other] is None:
                        flip[other] = want
                        queue.append(other)
    volume = 0.0
    for idx, (outer, _holes) in enumerate(loops):
        ring = list(reversed(outer)) if flip[idx] else outer
        origin = ring[0]
        for k in range(1, len(ring) - 1):
            volume += _dot(origin, _cross(ring[k],
                                          ring[k + 1])) / 6.0
    if volume < 0.0:
        flip = [not item for item in flip]
    if not any(flip):
        return group
    try:
        new_mesh = Mesh()
        for idx, face in enumerate(faces):
            outer, holes = loops[idx]
            if flip[idx]:
                outer = list(reversed(outer))
                holes = [list(reversed(hole))
                         for hole in holes]
            pts = [QVector3D(float(q[0]), float(q[1]),
                             float(q[2])) for q in outer]
            holes_pts = [[QVector3D(float(q[0]), float(q[1]),
                                    float(q[2]))
                          for q in hole] for hole in holes]
            try:
                made = new_mesh.add_face(pts,
                                         holes_pts or None)
            except TypeError:
                made = new_mesh.add_face(pts)
            face_color = None
            try:
                face_color = face.attrs.get("color")
            except Exception:
                pass
            if face_color is None:
                face_color = color
            if made is not None and face_color is not None:
                try:
                    made.attrs["color"] = tuple(
                        float(vv) for vv in face_color)
                except Exception:
                    pass
        group.mesh = new_mesh
    except Exception:
        return group
    return group


def _outer_shell(group, color=None):
    """Remove burrs: keep only the volume's outer shell.

    The native solid kernel's outer_shell operation drops
    internal faces, slivers and burrs left at a connection
    by the cuts and by the boolean weld, keeping the clean
    external surface. Any failure keeps the original group.
    Returns the group to use.
    """
    if _solids_run is None or group is None:
        return group
    try:
        _removed, created = _solids_run("outer_shell", [group])
    except Exception:
        return group
    if not created or len(created) != 1:
        return group
    shell = created[0]
    try:
        shell.name = group.name
    except Exception:
        pass
    if color is not None:
        try:
            shell.material = {"color": tuple(
                float(vv) for vv in color)}
        except Exception:
            pass
    return shell


def _weld_volumes(built, color, start_index, mode="plane"):
    """Fuse overlapping volumes into single solids.

    ``built`` is a list of (group, sources). Volumes whose
    bounds overlap or touch are unioned with the native solid
    boolean; the result takes a fresh volume name and the
    cluster's sources. When the boolean is unavailable or
    refuses, the cluster's volumes are kept and a note says
    so. Returns (built, next_index, note).
    """
    if len(built) < 2:
        return (built, start_index, "")
    bounds = [_group_bounds(group) for group, _sources in built]
    parent = list(range(len(built)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(built)):
        for j in range(i + 1, len(built)):
            if _bounds_touch(bounds[i], bounds[j]):
                parent[find(i)] = find(j)
    clusters = {}
    for i in range(len(built)):
        clusters.setdefault(find(i), []).append(i)
    result = []
    index = int(start_index)
    notes = []
    for members in clusters.values():
        if len(members) == 1:
            result.append(built[members[0]])
            continue
        cluster = [built[i] for i in members]
        if _solids_run is None:
            result.extend(cluster)
            if "weld unavailable" not in notes:
                notes.append("weld unavailable: core.solids "
                             "not found")
            continue
        try:
            _removed, created = _solids_run(
                "union", [group for group, _sources in cluster])
        except Exception as exc:
            result.extend(cluster)
            notes.append("weld failed: %s" % exc)
            continue
        if not created or len(created) != 1:
            result.extend(cluster)
            notes.append("weld failed: no single result")
            continue
        group = created[0]
        try:
            group.name = "%s %s %02d" % (
                PREFIX, MODE_NAMES.get(mode, "Face"), index)
        except Exception:
            pass
        index += 1
        if color is not None:
            try:
                group.material = {"color": tuple(
                    float(vv) for vv in color)}
            except Exception:
                pass
        sources = []
        for _group, cluster_sources in cluster:
            for source in cluster_sources:
                if source not in sources:
                    sources.append(source)
        result.append((group, sources))
    return (result, index, "; ".join(notes))


def _single_group(built, mode, color, start_index):
    """Wrap one build's volumes in a single group per source.

    A build that makes several volumes -- copies above all --
    returns one group holding them, named after the mode, so
    the result selects and moves as one object; the volumes
    stay editable inside it. Volumes bound for different
    source groups get one result group each. A single volume
    is returned as it is. Returns (built, next_index).
    """
    if len(built) < 2:
        return (built, start_index)
    buckets = []
    by_key = {}
    for group, sources in built:
        uniq = []
        for src in sources:
            if src not in uniq:
                uniq.append(src)
        if len(uniq) == 1 and _linkable_group(uniq[0]):
            key = id(uniq[0])
        else:
            key = None
        if key not in by_key:
            by_key[key] = []
            buckets.append(by_key[key])
        by_key[key].append((group, sources))
    result = []
    index = int(start_index)
    for bucket in buckets:
        if len(bucket) == 1:
            result.append(bucket[0])
            continue
        name = "%s %s %02d" % (PREFIX,
                               MODE_NAMES.get(mode, "Face"),
                               index)
        index += 1
        parent = None
        if Group is not None and Mesh is not None:
            try:
                parent = Group(Mesh(), name=name)
                if color is not None:
                    parent.material = {"color": tuple(
                        float(vv) for vv in color)}
                for group, _sources in bucket:
                    parent.children.append(group)
            except Exception:
                parent = None
        if parent is None:
            result.extend(bucket)
            continue
        sources = []
        for _group, bucket_sources in bucket:
            for src in bucket_sources:
                if src not in sources:
                    sources.append(src)
        result.append((parent, sources))
    return (result, index)


def _leaf_count(groups):
    """How many volumes a build made, inside result groups."""
    count = 0
    for group in groups or []:
        try:
            children = list(getattr(group, "children", None)
                            or [])
        except Exception:
            children = []
        inner = [child for child in children
                 if _is_volume_group(child)]
        if inner:
            count += _leaf_count(inner)
        else:
            count += 1
    return count


class _InsertGroupsCommand:
    """Insert placed groups, and undo the insertion.

    Placements are (group, parent) pairs: a group with a
    parent goes into that parent's children (the linked
    volume inside its source group), a group without one
    goes to the scene's top level. Undo removes every group
    from wherever it was placed, so Ctrl+Z takes the whole
    build back, children included.
    """

    def __init__(self, placements, scene=None):
        self.placements = []
        for item in placements or []:
            if isinstance(item, tuple) and len(item) == 2:
                self.placements.append(item)
            else:
                self.placements.append((item, None))
        self.groups = [group for (group, _parent)
                       in self.placements]
        self.scene = scene

    def do(self, scene=None):
        scene = scene or self.scene
        for group, parent in self.placements:
            placed = False
            if parent is not None:
                try:
                    if group not in parent.children:
                        parent.children.append(group)
                    placed = True
                except Exception:
                    placed = False
            if not placed and scene is not None:
                try:
                    if group not in scene.groups:
                        scene.groups.append(group)
                except Exception:
                    pass
        if scene is not None:
            try:
                scene.version += 1
            except Exception:
                pass

    def undo(self, scene=None):
        scene = scene or self.scene
        for group, parent in self.placements:
            removed = False
            if parent is not None:
                try:
                    parent.children.remove(group)
                    removed = True
                except Exception:
                    pass
            if not removed and scene is not None:
                try:
                    scene.groups.remove(group)
                except Exception:
                    pass
        if scene is not None:
            try:
                scene.version += 1
            except Exception:
                pass


def _find_history(scene):
    """The history Ctrl+Z undoes through, wherever it lives."""
    candidates = [scene]
    try:
        candidates.append(getattr(scene, "viewport", None))
    except Exception:
        pass
    try:
        import __main__
        candidates.append(getattr(__main__, "viewport", None))
        candidates.append(getattr(__main__, "window", None))
        candidates.append(getattr(__main__, "scene", None))
    except Exception:
        pass
    for candidate in candidates:
        if candidate is None:
            continue
        try:
            history = getattr(candidate, "history", None)
        except Exception:
            history = None
        if history is not None and hasattr(history, "execute"):
            return history
    return None


def _apply_insert(scene, placements, undoable,
                  history=None):
    """Insert placed groups, through history when asked.

    Returns (applied, via_history, reason). A refused or
    failed history call falls back to a direct insert, and
    says so in the reason.
    """
    if not placements:
        return (False, False, "nothing to build")
    command = _InsertGroupsCommand(placements, scene)
    if undoable:
        history = history or _find_history(scene)
        if history is not None:
            try:
                result = history.execute(command)
                if result is False:
                    raise RuntimeError("history refused")
                return (True, True, "")
            except Exception:
                pass
        command.do(scene)
        return (True, False,
                "history unavailable, applied directly")
    command.do(scene)
    return (True, False, "")


def _linkable_group(source):
    """True when a source group can hold the faces as children.

    Only a classic group qualifies: one with a mesh and no
    transform (``xform is None``), so its mesh coordinates are
    world coordinates and a child's world-coordinate mesh sits
    where the line was. An instanced group (with an xform) has
    local mesh coordinates, so its faces stay top-level instead.
    """
    if source is None:
        return False
    try:
        if getattr(source, "mesh", None) is None:
            return False
    except Exception:
        return False
    try:
        xform = getattr(source, "xform", None)
    except Exception:
        xform = None
    return xform is None


def _attach_child(source, group):
    """Add a face group as a child of its source group.

    The face then moves with the source group and is deleted
    with it: moving or deleting the reference lines moves or
    deletes the faces too. Returns True when the child was
    attached, False when the faces must stay top-level instead.
    """
    try:
        children = getattr(source, "children", None)
    except Exception:
        children = None
    if children is None:
        try:
            source.children = []
            children = source.children
        except Exception:
            return False
    try:
        if group not in children:
            children.append(group)
        return True
    except Exception:
        return False


def _count_volumes(scene):
    """How many face groups this plugin has built, top-level
    and linked as children, so a new face never reuses a name
    that is already taken."""
    count = [0]

    def _collect(items):
        if items is None:
            return
        for item in list(items):
            try:
                name = str(getattr(item, "name", "") or "")
            except Exception:
                name = ""
            if _is_volume_name(name):
                count[0] += 1
            else:
                try:
                    _collect(getattr(item, "children", None))
                except Exception:
                    pass

    try:
        _collect(getattr(scene, "groups", None))
    except Exception:
        pass
    return count[0]


def _remove_faces_of(scene, sources, kind=None):
    """Remove the volumes that belong to the given sources,
    so a rebuild replaces them instead of duplicating them.

    For a source group, its child volumes go; when a loose
    line is among the sources, the top-level volumes go.
    Faces of other sources are left alone, and with ``kind``
    only that mode's volumes go, so updating one mode leaves
    the other modes' volumes standing. Returns how many
    were removed.
    """
    removed = 0
    loose = any(src is None for src in sources)
    groups = []
    for src in sources:
        if src is not None and src not in groups:
            groups.append(src)
    # Remove item by item with .remove(): a plain list method
    # the scene honours, where replacing the whole list by
    # slice assignment may silently leave the old faces in
    # place. Only faces actually taken out are counted.
    if loose:
        try:
            top = list(getattr(scene, "groups", None) or [])
        except Exception:
            top = []
        for item in top:
            try:
                name = str(getattr(item, "name", "") or "")
            except Exception:
                name = ""
            if not _is_volume_name(name):
                continue
            if kind is not None and _volume_kind(name) != kind:
                continue
            try:
                scene.groups.remove(item)
                removed += 1
            except Exception:
                pass
    for src in groups:
        try:
            children = getattr(src, "children", None)
        except Exception:
            children = None
        if children is None:
            continue
        for item in list(children):
            try:
                name = str(getattr(item, "name", "") or "")
            except Exception:
                name = ""
            if not _is_volume_name(name):
                continue
            if kind is not None and _volume_kind(name) != kind:
                continue
            try:
                children.remove(item)
                removed += 1
            except Exception:
                pass
    if removed:
        try:
            scene.version += 1
        except Exception:
            pass
    return removed


def build_faces(scene, segments, height, thickness, color=None,
                undoable=False, start_index=1,
                axis=(0.0, 0.0, 1.0), profile=None, module=None,
                copy_mode="vertices", copy_count=3,
                copy_spacing=1.0, weld=False, mode="plane",
                history=None, elevation=0.0):
    """Build face groups for the segments. Returns (groups,
    applied, via_history, reason). ``axis`` is the height axis
    the user chose; the thickness runs along its normal.
    ``segments`` are (a, b, source) triples from
    ``_read_segments`` (a plain (a, b) pair is read as a loose
    line, with no source).

    Segments that connect are welded into one solid: their
    footprints are unioned in 2D and the union is extruded, so
    a corner forms an L, a branch a T, a crossing an X, instead
    of separate boxes that merely overlap. A segment that does
    not connect to any other keeps its own slab. A face whose
    lines came from a classic group becomes a child of that
    group, so it moves with the reference lines and is deleted
    with them; the reference lines themselves are never
    destroyed. A face from a loose line, or from an instanced
    group, is a top-level group in the scene instead.

    Building only adds walls: it never deletes the walls
    that already exist, so a new wall never wipes out the
    previous ones. To replace a wall, use the Update controls.

    With ``profile`` (a captured section, see
    ``capture_profile``) the section is swept along each chain
    of connected lines with mitred corners instead of the
    Thickness x Height rectangle, and height and thickness
    are ignored. The volumes stay subordinate to the lines
    either way.

    One mode runs at a time. ``mode`` is "rectangle" (the
    Height x Thickness walls), "profile" (the captured
    section swept along the chains, named BL Sweep) or
    "copies" (the captured module distributed along the
    chains by ``copy_mode`` -- "vertices", "count" or
    "spacing" -- named BL Copy). The other modes' inputs are
    ignored, so a build never mixes walls, sweeps and copies.
    With ``weld``, the volumes this build makes that overlap
    or touch are fused into single solids with the native
    boolean, as an internal step: the result is rebuilt from
    the lines on every Update, and a refused weld keeps the
    overlapping volumes and says so in the returned reason.
    """
    if mode == "rectangle":
        mode = "plane"
    if mode not in MODES:
        mode = "plane"
    if mode == "profile" and profile is None:
        return ([], False, False,
                "capture a profile first: select the group that "
                "holds the profile face")
    if mode == "profile":
        # The junction is the boolean union itself: whole
        # solids overlap at the vertex and the kernel sews
        # the shell. Without the union there is no junction.
        weld = True
    if mode == "copies" and module is None:
        return ([], False, False,
                "capture a module first: select the group that "
                "holds the module")
    if isinstance(axis, (list, tuple)) and axis \
            and isinstance(axis[0], (list, tuple)):
        # Multiple reference normals: each segment rises
        # along the normal of the face in whose plane it
        # lies (the normal most square to the segment).
        normals = [n for n in (_norm(a) for a in axis)
                   if n is not None]
        if len(normals) > 1:
            buckets = {}
            for item in segments or []:
                a, b = item[0], item[1]
                direction = _norm(_sub(b, a))
                if direction is None:
                    continue
                best = min(range(len(normals)),
                           key=lambda i: abs(_dot(
                               direction, normals[i])))
                buckets.setdefault(best, []).append(item)
            all_groups = []
            applied_any = False
            via_any = False
            reasons = []
            index = int(start_index)
            for best in sorted(buckets):
                groups, applied, via, reason = build_faces(
                    scene, buckets[best], height, thickness,
                    color, undoable, index, normals[best],
                    profile, module, copy_mode, copy_count,
                    copy_spacing, weld, mode, history=history,
                    elevation=elevation)
                index += max(len(groups), 1)
                all_groups.extend(groups)
                applied_any = applied_any or applied
                via_any = via_any or via
                if reason:
                    reasons.append(reason)
            # Connection between normals: where segments of
            # different reference normals meet, a connector
            # volume stands at the shared point along the
            # average normal, bridging the two groups so
            # they overlap volumetrically and weld into one.
            point_normals = {}
            for best, items in buckets.items():
                for item in items:
                    for point in (item[0], item[1]):
                        point_normals.setdefault(
                            _key3(point), (point, set())
                        )[1].add(best)
            for point, owners in point_normals.values():
                if len(owners) < 2:
                    continue
                average = _norm(tuple(
                    sum(normals[i][k] for i in owners)
                    for k in range(3)))
                if average is None:
                    continue
                tip = _add(point, _mul(average,
                                       float(height)))
                faces = _slab_faces(point, tip, thickness,
                                    thickness, average)
                if not faces:
                    continue
                name = "%s Face %02d" % (PREFIX, index)
                index += 1
                connector = _make_face_group(faces, name,
                                             color)
                if connector is None:
                    continue
                connector = _outer_shell(connector, color)
                try:
                    scene.groups.append(connector)
                except Exception:
                    pass
                all_groups.append(connector)
                applied_any = True
            return (all_groups, applied_any, via_any,
                    "; ".join(reasons) or None)
        axis = normals[0] if normals else (0.0, 0.0, 1.0)
    up = _norm(axis)
    if up is None:
        up = (0.0, 0.0, 1.0)
    u, v = _basis(up)
    # Normalise to (a, b, source) triples.
    triples = []
    for item in segments or []:
        if len(item) == 3:
            triples.append((item[0], item[1], item[2]))
        else:
            triples.append((item[0], item[1], None))
    if elevation:
        # Elevation distances the created volume from the
        # reference lines along the height axis; negative
        # values sink it below them. The lines themselves
        # never move.
        shift = _mul(up, float(elevation))
        triples = [(_add(a, shift), _add(b, shift), source)
                   for (a, b, source) in triples]
    # Build faces only adds: it never deletes the walls that
    # already exist. Replacing a wall is the job of the Update
    # controls, which remove the old faces first and then build.
    index = int(start_index)
    groups = []
    top_groups = []
    child_pairs = []

    def _place(group, sources):
        """A built group goes to its source group as a child
        when every source is the same linkable group, else to
        the top level."""
        if group is None:
            return
        groups.append(group)
        uniq = []
        for src in sources:
            if src not in uniq:
                uniq.append(src)
        # Every source counts, including the loose mesh (None):
        # a volume spanning a group and the loose mesh is mixed
        # and stays top-level, so its loose lines are recognised
        # as a wall source and their connections are kept.
        if len(uniq) == 1 and _linkable_group(uniq[0]):
            child_pairs.append((group, uniq[0]))
        else:
            top_groups.append(group)

    built = []
    notes = []
    if mode == "profile":
        # A captured section swept along the chains of lines.
        walls, index = _build_profile_volumes(
            triples, profile, up, u, v, color, index)
        built.extend(walls)
    elif mode == "copies":
        pass  # copies are built below; no walls in this mode
    else:
        components, individuals = _weld_components(
            triples, up, u, v, thickness)
        # Welded components: one solid per component.
        for members in components:
            # A junction endpoint is shared by two or more lines of
            # the component. Each footprint is extended by half the
            # thickness past a junction endpoint, so the bend's
            # outer corner is filled (the cavity) instead of
            # leaving a notch. Free ends are not extended.
            half = float(thickness) / 2.0
            counts = {}
            ends = []
            for (a, b, source) in members:
                a2 = _to_2d(a, u, v)
                b2 = _to_2d(b, u, v)
                ends.append((a2, b2))
                for pt in (a2, b2):
                    key = _key2(pt)
                    counts[key] = counts.get(key, 0) + 1
            rects = []
            level = None
            sources = []

            def extension(point, own_other):
                # Extend past a junction by exactly the amount
                # that makes the outer corners of the two
                # footprints meet in a single point: half the
                # thickness times the tangent of half the turn
                # angle. A fixed half-thickness extension
                # overshoots at an obtuse junction (hexagon
                # corner, 120 degrees) and the union outline
                # steps out into a bastion of extra faces;
                # no extension leaves a notch at the junction
                # point. The exact amount leaves neither.
                own_dir = _norm(_sub(own_other, point))
                if own_dir is None:
                    return 0.0
                best = 0.0
                for (ma, mb, _ms) in members:
                    for end, other in ((ma, mb), (mb, ma)):
                        if _length(_sub(end, point)) > 1e-9:
                            continue
                        other_dir = _norm(_sub(other, end))
                        if other_dir is None:
                            continue
                        if _length(_sub(other_dir,
                                        own_dir)) < 1e-9:
                            continue
                        dot = max(-1.0, min(1.0, _dot(
                            own_dir, other_dir)))
                        theta = math.acos(dot)
                        if theta < 1e-9:
                            continue
                        amount = half * math.tan(
                            (math.pi - theta) / 2.0)
                        best = max(best, amount)
                return best

            for idx, (a, b, source) in enumerate(members):
                a2, b2 = ends[idx]
                ext_a = extension(a, b)
                ext_b = extension(b, a)
                rect = _extended_rect(a2, b2, thickness, ext_a, ext_b)
                if not rect:
                    continue
                # Mitre cut: clip the footprint by the
                # bisector plane at every junction end, so
                # both members end on the same plane.
                for point, own_other in ((a, b), (b, a)):
                    own_dir = _norm(_sub(own_other, point))
                    if own_dir is None:
                        continue
                    point2 = _to_2d(point, u, v)
                    _o = _to_2d(own_other, u, v)
                    _d = (_o[0] - point2[0], _o[1] - point2[1])
                    _l = math.hypot(_d[0], _d[1])
                    own2 = ((_d[0] / _l, _d[1] / _l)
                            if _l > 1e-12 else None)
                    if own2 is None:
                        continue
                    for (ma, mb, _ms) in members:
                        for end, other in ((ma, mb), (mb, ma)):
                            if _length(_sub(end, point)) > 1e-9:
                                continue
                            other_dir = _norm(_sub(other, end))
                            if other_dir is None:
                                continue
                            if _length(_sub(other_dir,
                                            own_dir)) < 1e-9:
                                continue
                            if _length(_sub(other,
                                            own_other)) < 1e-9:
                                continue
                            _o = _to_2d(other, u, v)
                            _d = (_o[0] - point2[0],
                                  _o[1] - point2[1])
                            _l = math.hypot(_d[0], _d[1])
                            other2 = ((_d[0] / _l, _d[1] / _l)
                                      if _l > 1e-12 else None)
                            if other2 is None:
                                continue
                            rect = _clip_bisector(
                                rect, point2, own2, other2)
                if len(rect) < 3:
                    continue
                rects.append(rect)
                if level is None:
                    level = _dot(a, up)
                sources.append(source)
            if not rects:
                continue
            loops = _union_polygons(rects)
            name = "%s Face %02d" % (PREFIX, index)
            index += 1
            group = _extrude_group(loops, level, height, name, color,
                                   u, v, up)
            if group is not None:
                built.append((group, sources))
            else:
                # The weld failed: fall back to one slab per segment.
                for (a, b, source) in members:
                    faces = _slab_faces(a, b, height, thickness, up)
                    if not faces:
                        continue
                    name = "%s Face %02d" % (PREFIX, index)
                    index += 1
                    single = _make_face_group(faces, name, color)
                    built.append((single, [source]))
        # Individuals: one slab each, section vertical. At a
        # spatial junction its end corners extend along the
        # line and converge onto the junction's bisector
        # plane, meeting the neighbour face to face there.
        def _flat_neighbour(point, own):
            # True when a flat segment meets this point: the
            # slanted end advances into that flat wall. At
            # the raised point itself both members slant,
            # and advancing there only duplicates the corner.
            for (x, y, _s) in triples:
                if (x, y) == own or (y, x) == own:
                    continue
                if _key3(x) == _key3(point) \
                        or _key3(y) == _key3(point):
                    d = _norm(_sub(y, x))
                    if d is not None \
                            and abs(_dot(d, up)) <= 1e-9:
                        return True
            return False

        for (a, b, source) in individuals:
            direction = _norm(_sub(b, a))
            cut_a = cut_b = None
            if direction is not None:
                half_h = _mul(up, float(height) / 2.0)
                travel_a = _mul(direction, -1.0)
                cut = _bisector_normal(triples, a, travel_a, up)
                if cut is not None:
                    normal, offset, exact = cut
                    plane_point = _add(
                        _add(a, half_h),
                        _mul(normal, float(thickness) * offset))
                    # Magnetic snap: advance past the
                    # junction so the bisector plane has
                    # material to cut; without it the clip
                    # only removes and a slit opens.
                    advance = float(thickness) * 0.75 \
                        if abs(_dot(direction, up)) > 1e-9 \
                        else 0.0
                    # Slab ends keep the capped slide: exact
                    # corners coincide at a raised point and
                    # duplicate the corner edge. The advance
                    # into a flat neighbour is its meeting.
                    cut_a = (travel_a, plane_point, normal,
                             False, advance)
                cut = _bisector_normal(triples, b, direction, up)
                if cut is not None:
                    normal, offset, exact = cut
                    plane_point = _add(
                        _add(b, half_h),
                        _mul(normal, float(thickness) * offset))
                    advance = float(thickness) * 0.75 \
                        if abs(_dot(direction, up)) > 1e-9 \
                        else 0.0
                    cut_b = (direction, plane_point, normal,
                             False, advance)
            faces = _slab_faces(a, b, height, thickness, up,
                                cut_a, cut_b)
            if not faces:
                continue
            # 3D bisector cut at every junction end: the
            # raised point's plane is inclined, and both
            # members end on it.
            if direction is not None:
                for point, own_other in ((a, b), (b, a)):
                    own_dir = _norm(_sub(own_other, point))
                    if own_dir is None:
                        continue
                    for (x, y, _s) in triples:
                        for end, other in ((x, y), (y, x)):
                            if _key3(end) != _key3(point):
                                continue
                            if _key3(other) == _key3(own_other):
                                continue
                            other_dir = _norm(_sub(other, end))
                            if other_dir is None:
                                continue
                            if _length(_sub(other_dir,
                                            own_dir)) < 1e-9:
                                continue
                            if abs(_dot(other_dir, up)) <= 1e-9 \
                                    or abs(_dot(own_dir, up)) <= 1e-9:
                                continue
                            faces = _clip_faces_bisector3d(
                                faces, point, own_dir,
                                other_dir, up)
            name = "%s Face %02d" % (PREFIX, index)
            index += 1
            group = _make_face_group(faces, name, color)
            if group is not None:
                built.append((group, [source]))
    if mode == "copies":
        copies, index, capped = _build_copies(
            triples, module, up, u, v, color, index,
            copy_mode, copy_count, copy_spacing)
        built.extend(copies)
        if capped:
            notes.append("copies capped at %d" % MAX_COPIES)
    if weld:
        built, index, weld_note = _weld_volumes(built, color,
                                                index, mode)
        if weld_note:
            notes.append(weld_note)
    # Post-step against burrs at the connections: extract
    # each volume's outer shell, dropping internal faces
    # and slivers, then soften any intermediate edge the
    # shell still carries between coplanar faces.
    built = [(_outer_shell(group, color), sources)
             for group, sources in built]
    built = [(_orient_faces(group, color), sources)
             for group, sources in built]
    for group, _sources in built:
        _fuse_edges(group, color)
    built, index = _single_group(built, mode, color, index)
    for group, sources in built:
        _place(group, sources)
    placements = [(group, None) for group in top_groups]
    placements.extend(child_pairs)
    applied, via_history, reason = _apply_insert(
        scene, placements, bool(undoable), history)
    if not applied:
        return ([], False, via_history, reason)
    if reason:
        notes.append(reason)
    return (groups, True, via_history, "; ".join(notes))


def remove_faces(scene):
    """Delete the groups this plugin built, wherever they sit.

    Removes top-level groups named ``BL ...`` and faces that
    are children of other groups (the linked faces), recursing
    into a group's children. Returns how many were removed.
    """
    removed = 0

    def _strip(items):
        nonlocal removed
        if items is None:
            return
        try:
            current = list(items)
        except Exception:
            return
        for item in current:
            try:
                name = str(getattr(item, "name", "") or "")
            except Exception:
                name = ""
            if _is_volume_name(name):
                try:
                    items.remove(item)
                    removed += 1
                except Exception:
                    pass
                continue
            try:
                children = getattr(item, "children", None)
            except Exception:
                children = None
            if children is not None:
                _strip(children)

    try:
        _strip(getattr(scene, "groups", None))
    except Exception:
        pass
    if removed:
        try:
            scene.version += 1
        except Exception:
            pass
    return removed


def _remove_mode_volumes(scene, kind):
    """Remove every volume of one mode, wherever it sits.

    Update objects rebuilds every source of the mode, so
    every old volume of the mode must go first -- including
    a welded or grouped result nested somewhere the scoped
    removal would miss. A survivor would overlap the rebuilt
    volume and show as a burr along the connection.
    """
    removed = 0

    def _strip(items):
        nonlocal removed
        if items is None:
            return
        for item in list(items):
            name = str(getattr(item, "name", "") or "")
            if _is_volume_name(name) and \
                    _volume_kind(name) == kind:
                try:
                    items.remove(item)
                    removed += 1
                except Exception:
                    pass
                continue
            children = getattr(item, "children", None)
            if children:
                _strip(children)

    try:
        _strip(getattr(scene, "groups", None))
    except Exception:
        pass
    if removed:
        try:
            scene.version += 1
        except Exception:
            pass
    return removed


def _segments_from_source(scene, source):
    """The line segments of one source, as (a, b, source) triples.

    ``source`` is a group (its mesh edges) or None for the loose
    mesh. The reference lines are only read, never destroyed.
    """
    segments = []
    seen = set()

    def _add(a, b):
        if a is None or b is None:
            return
        if _length(_sub(b, a)) < MIN_SEGMENT_LENGTH:
            return
        key = (tuple(round(v, 9) for v in a),
               tuple(round(v, 9) for v in b))
        rev = (key[1], key[0])
        if key in seen or rev in seen:
            return
        seen.add(key)
        segments.append((a, b, source))

    source = _resolve_line_source(scene, source)
    if source is None:
        try:
            loose = getattr(scene, "loose_mesh", None)
        except Exception:
            loose = None
        if loose is None:
            try:
                loose = getattr(scene, "mesh", None)
            except Exception:
                loose = None
        mesh = loose
    else:
        mesh = _group_mesh(source)
    for edge in _mesh_edges(mesh):
        pair = _edge_endpoints(edge)
        if pair is not None:
            _add(pair[0], pair[1])
    return segments


def _wall_sources(scene, kind=None):
    """The sources that already have walls, as a list.

    Each entry is a group whose children hold volumes, or
    None when top-level volumes exist (walls from loose
    lines). With ``kind``, only sources holding that mode's
    volumes count. A volume's own children (the copies inside
    a single result group) are not sources, and nested
    volumes never make the loose mesh a source.
    """

    def _counts(name):
        if not _is_volume_name(name):
            return False
        return kind is None or _volume_kind(name) == kind

    sources = []
    loose = [False]

    def _walk(items, top):
        if items is None:
            return
        for item in list(items):
            try:
                name = str(getattr(item, "name", "") or "")
            except Exception:
                name = ""
            if _is_volume_name(name):
                if top and _counts(name):
                    loose[0] = True
                continue
            try:
                children = getattr(item, "children", None)
            except Exception:
                children = None
            if children:
                has_wall = False
                for child in list(children):
                    try:
                        cname = str(getattr(child, "name", "")
                                    or "")
                    except Exception:
                        cname = ""
                    if _counts(cname):
                        has_wall = True
                        break
                if has_wall and item not in sources:
                    sources.append(item)
                _walk(children, False)

    try:
        _walk(getattr(scene, "groups", None), True)
    except Exception:
        pass
    if loose[0]:
        sources.append(None)
    return sources


def update_walls(scene, height, thickness, color=None,
                 axis=(0.0, 0.0, 1.0), profile=None, module=None,
                 copy_mode="vertices", copy_count=3,
                 copy_spacing=1.0, weld=False, mode="plane"):
    """Rebuild the active mode's volumes from its reference
    lines' current positions. Returns (groups, applied,
    reason).

    Use this after moving the reference lines: each volume is
    rebuilt where its lines now are, instead of staying where
    they were. Only the active mode's volumes are rebuilt;
    the other modes' volumes are left standing. The sources
    are found automatically (groups holding the mode's
    volumes, and the loose mesh when top-level ones exist),
    so no selection is needed. A volume whose lines no
    longer exist is removed.
    """
    if mode == "rectangle":
        mode = "plane"
    if mode not in MODES:
        mode = "plane"
    if mode == "profile" and profile is None:
        return ([], False,
                "capture a profile first: select the group that "
                "holds the profile face")
    if mode == "copies" and module is None:
        return ([], False,
                "capture a module first: select the group that "
                "holds the module")
    sources = _wall_sources(scene, mode)
    if not sources:
        return ([], False, "no %s volumes to update" % mode)
    groups = []
    notes = []
    for source in sources:
        segments = _segments_from_source(scene, source)
        # Remove this source's old volumes of the mode first,
        # then build fresh from the lines as they now are
        # (build_faces only adds).
        _remove_faces_of(scene, [source], mode)
        if not segments:
            continue
        built, applied, _, reason = build_faces(
            scene, segments, height, thickness, color,
            undoable=False, start_index=1, axis=axis,
            profile=profile, module=module, copy_mode=copy_mode,
            copy_count=copy_count, copy_spacing=copy_spacing,
            weld=weld, mode=mode)
        if not applied:
            return (groups, False, reason or "unknown")
        if reason:
            notes.append(reason)
        groups.extend(built)
    return (groups, True, "; ".join(notes))


def update_objects(scene, segments, height, thickness,
                       color=None, undoable=False,
                       start_index=1,
                       axis=(0.0, 0.0, 1.0), profile=None,
                       module=None, copy_mode="vertices",
                       copy_count=3, copy_spacing=1.0,
                       weld=False, mode="plane",
                       history=None, elevation=0.0):
    """Rebuild the mode's objects and connections together.
    Returns (groups, applied, via_history, reason).

    This is the boolean union, still subordinate to the
    reference lines: it is NOT the native solid boolean,
    which would make a standalone solid disconnected from
    the lines. Instead, the volumes are rebuilt together
    from their reference lines, so overlapping volumes weld
    into single solids and the result is still a volume this
    plugin built, which the Update controls rebuild again
    from the lines when they move. Use it after adding,
    removing or rearranging lines so they connect
    differently: the segments are re-grouped and re-welded,
    so a line that now touches another welds to it and one
    that no longer touches it separates. All lines of every
    source that already has walls are read, not only the
    selection, so a new line welds to the walls that already
    exist and the original connections are kept: a volume
    that spans two sources (a group and the loose mesh, or
    two groups) is rebuilt from all of its lines together,
    instead of from only one side of it. The old walls of
    those sources are removed first and built fresh.
    """
    # All lines of every source that already has walls, plus
    # the selection, so the rebuild sees the old lines
    # together with the new ones and welds them. A volume that
    # spans two sources is rebuilt from all of its lines, so
    # its original connections are not lost.
    all_segments = list(segments or [])
    seen = set()
    for (a, b, _src) in all_segments:
        key = (tuple(round(v, 9) for v in a),
               tuple(round(v, 9) for v in b))
        seen.add(key)
        seen.add((key[1], key[0]))
    if mode == "rectangle":
        mode = "plane"
    if mode not in MODES:
        mode = "plane"
    if mode == "profile" and profile is None:
        return ([], False, False,
                "capture a profile first: select the group that "
                "holds the profile face")
    if mode == "copies" and module is None:
        return ([], False, False,
                "capture a module first: select the group that "
                "holds the module")
    sources = []
    for (_a, _b, src) in all_segments:
        if src not in sources:
            sources.append(src)
    for src in _wall_sources(scene, mode):
        if src not in sources:
            sources.append(src)
    for src in sources:
        for (a, b, s) in _segments_from_source(scene, src):
            key = (tuple(round(v, 9) for v in a),
                   tuple(round(v, 9) for v in b))
            if key in seen or (key[1], key[0]) in seen:
                continue
            seen.add(key)
            seen.add((key[1], key[0]))
            all_segments.append((a, b, s))
    if not all_segments:
        return ([], False, False,
                "no %s objects to update: build first, or "
                "select lines" % mode)
    _remove_mode_volumes(scene, mode)
    _remove_faces_of(scene, sources, mode)
    return build_faces(scene, all_segments, height, thickness,
                       color, undoable, start_index, axis, profile,
                       module, copy_mode, copy_count,
                       copy_spacing, weld, mode, history,
                       elevation=elevation)


# The merged control's predecessor name, kept for callers
# that still use it.
update_connections = update_objects


def _volume_groups(scene):
    """Every group this plugin built, top-level and nested.

    Top-level groups named ``BL ...`` and faces that are
    children of other groups, found by walking the scene.
    """
    found = []

    def _walk(items):
        if items is None:
            return
        for item in list(items):
            try:
                name = str(getattr(item, "name", "") or "")
            except Exception:
                name = ""
            if _is_volume_name(name):
                found.append(item)
                continue
            try:
                children = getattr(item, "children", None)
            except Exception:
                children = None
            if children:
                _walk(children)

    try:
        _walk(getattr(scene, "groups", None))
    except Exception:
        pass
    return found


def set_volumes_hidden(scene, hidden):
    """Hide or show every volume this plugin built.
    Returns (count, applied, reason).

    Each volume group gets ``group.hidden = hidden``: the
    object stays in the document but draws, picks, snaps and
    exports as if it were not there, until it is shown again.
    """
    groups = _volume_groups(scene)
    if not groups:
        return (0, False, "no volumes to hide")
    for group in groups:
        try:
            group.hidden = bool(hidden)
        except Exception:
            pass
    try:
        scene.version += 1
    except Exception:
        pass
    return (len(groups), True, "")


def _points_close(p, q, tol=1e-6):
    """True when two points agree within ``tol`` on every axis."""
    try:
        return all(abs(float(x) - float(y)) <= tol
                   for x, y in zip(p, q))
    except Exception:
        return False


def _edge_for_segment(mesh, a, b):
    """The edge of ``mesh`` whose ends are ``a`` and ``b``.

    Returns None when no edge matches, in either direction.
    """
    for edge in _mesh_edges(mesh):
        pair = _edge_endpoints(edge)
        if pair is None:
            continue
        p, q = pair
        if (_points_close(p, a) and _points_close(q, b)) or \
           (_points_close(p, b) and _points_close(q, a)):
            return edge
    return None


def _reference_edges(scene):
    """The edges that are reference lines for the walls.

    For each source that has walls, the edges of its mesh whose
    ends match the segments the walls were built from. Only
    those edges are returned, so other geometry in the same
    group is left alone.
    """
    edges = []
    seen = set()
    for source in _wall_sources(scene):
        if source is None:
            try:
                loose = getattr(scene, "loose_mesh", None)
            except Exception:
                loose = None
            if loose is None:
                try:
                    loose = getattr(scene, "mesh", None)
                except Exception:
                    loose = None
            mesh = loose
        else:
            mesh = _group_mesh(source)
        for (a, b, _src) in _segments_from_source(scene, source):
            edge = _edge_for_segment(mesh, a, b)
            if edge is None:
                continue
            if id(edge) in seen:
                continue
            seen.add(id(edge))
            edges.append(edge)
    return edges


def set_lines_hidden(scene, hidden):
    """Hide or show the reference lines the walls were built
    from. Returns (count, applied, reason).

    Each reference edge gets ``edge.hidden = hidden``: a hidden
    edge draws neither as a line nor as a profile or
    silhouette. The walls themselves are left alone.
    """
    edges = _reference_edges(scene)
    if not edges:
        return (0, False, "no reference lines to hide")
    for edge in edges:
        try:
            edge.hidden = bool(hidden)
        except Exception:
            pass
    try:
        scene.version += 1
    except Exception:
        pass
    return (len(edges), True, "")


# ------------------------------------------------------------------
# The panel.
# ------------------------------------------------------------------

_APP = None
_PANEL = None
_DIALOG = None


class ParametricLinesWidget(QWidget):
    """The side-tray panel: height, thickness, colour, build."""

    def __init__(self, viewport, app=None):
        super().__init__()
        self._viewport = viewport
        self._app = app
        self._dock = None
        self._scene = None
        self._segments = []
        self._built = 0
        self._color = tuple(DEFAULT_FACE_COLOR)
        # The captured profile section, or None for the
        # Thickness x Height rectangle.
        self._profile = None
        # The captured module group to copy along the lines,
        # or None for no copies.
        self._module = None

        self.setWindowTitle("Parametric Lines")

        layout = QVBoxLayout(self)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Mode:"))
        self.mode_combo = QComboBox()
        for name in ("Plane", "Profile", "Copies"):
            self.mode_combo.addItem(name)
        self.mode_combo.setCurrentText("Plane")
        mode_row.addWidget(self.mode_combo)
        layout.addLayout(mode_row)
        try:
            self.mode_combo.currentTextChanged.connect(
                lambda _text: self._refresh_mode_ui())
        except Exception:
            pass

        height_row = QHBoxLayout()
        height_row.addWidget(QLabel("Height:"))
        self.height_spin = QDoubleSpinBox()
        self.height_spin.setRange(0.01, 100.0)
        self.height_spin.setSingleStep(0.1)
        self.height_spin.setDecimals(3)
        self.height_spin.setValue(DEFAULT_HEIGHT)
        height_row.addWidget(self.height_spin)
        layout.addLayout(height_row)

        thick_row = QHBoxLayout()
        thick_row.addWidget(QLabel("Thickness:"))
        self.thick_spin = QDoubleSpinBox()
        self.thick_spin.setRange(0.001, 10.0)
        self.thick_spin.setSingleStep(0.01)
        self.thick_spin.setDecimals(3)
        self.thick_spin.setValue(DEFAULT_THICKNESS)
        thick_row.addWidget(self.thick_spin)
        layout.addLayout(thick_row)

        elevation_row = QHBoxLayout()
        elevation_row.addWidget(QLabel("Elevation:"))
        self.elevation_spin = QDoubleSpinBox()
        self.elevation_spin.setRange(-100.0, 100.0)
        self.elevation_spin.setSingleStep(0.1)
        self.elevation_spin.setDecimals(3)
        self.elevation_spin.setValue(0.0)
        elevation_row.addWidget(self.elevation_spin)
        layout.addLayout(elevation_row)

        axis_row = QHBoxLayout()
        axis_row.addWidget(QLabel("Height axis:"))
        self.axis_combo = QComboBox()
        for name in ("X", "Y", "Z", "Face normals"):
            self.axis_combo.addItem(name)
        self.axis_combo.setCurrentText(DEFAULT_HEIGHT_AXIS)
        axis_row.addWidget(self.axis_combo)
        layout.addLayout(axis_row)

        color_row = QHBoxLayout()
        color_row.addWidget(QLabel("Color:"))
        self.color_button = QPushButton("Choose...")
        self.color_button.clicked.connect(self._choose_color)
        color_row.addWidget(self.color_button)
        layout.addLayout(color_row)
        self._paint_color_button()

        profile_row = QHBoxLayout()
        profile_row.addWidget(QLabel("Profile:"))
        self.profile_label = QLabel("Plane")
        profile_row.addWidget(self.profile_label)
        layout.addLayout(profile_row)

        profile_btn_row = QHBoxLayout()
        self.profile_button = QPushButton(
            "Use selected as profile")
        self.profile_button.clicked.connect(self._use_profile)
        profile_btn_row.addWidget(self.profile_button)
        self.rectangle_button = QPushButton("Plane profile")
        self.rectangle_button.clicked.connect(self._clear_profile)
        profile_btn_row.addWidget(self.rectangle_button)
        layout.addLayout(profile_btn_row)

        flip_row = QHBoxLayout()
        self.flip_check = QCheckBox("Flip profile")
        flip_row.addWidget(self.flip_check)
        layout.addLayout(flip_row)

        module_row = QHBoxLayout()
        module_row.addWidget(QLabel("Module:"))
        self.module_label = QLabel("None")
        module_row.addWidget(self.module_label)
        layout.addLayout(module_row)

        module_btn_row = QHBoxLayout()
        self.module_button = QPushButton(
            "Use selected as module")
        self.module_button.clicked.connect(self._use_module)
        module_btn_row.addWidget(self.module_button)
        self.no_module_button = QPushButton("No module")
        self.no_module_button.clicked.connect(self._clear_module)
        module_btn_row.addWidget(self.no_module_button)
        layout.addLayout(module_btn_row)

        dist_row = QHBoxLayout()
        dist_row.addWidget(QLabel("Distribution:"))
        self.dist_combo = QComboBox()
        for name in ("At vertices", "Even count",
                     "Fixed spacing"):
            self.dist_combo.addItem(name)
        dist_row.addWidget(self.dist_combo)
        layout.addLayout(dist_row)
        try:
            self.dist_combo.currentTextChanged.connect(
                lambda _text: self._refresh_module_ui())
        except Exception:
            pass

        copy_row = QHBoxLayout()
        copy_row.addWidget(QLabel("Count:"))
        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 1000)
        self.count_spin.setValue(3)
        copy_row.addWidget(self.count_spin)
        copy_row.addWidget(QLabel("Spacing:"))
        self.spacing_spin = QDoubleSpinBox()
        self.spacing_spin.setRange(0.001, 1000.0)
        self.spacing_spin.setSingleStep(0.1)
        self.spacing_spin.setDecimals(3)
        self.spacing_spin.setValue(1.0)
        copy_row.addWidget(self.spacing_spin)
        layout.addLayout(copy_row)

        forward_row = QHBoxLayout()
        forward_row.addWidget(QLabel("Module forward:"))
        self.forward_combo = QComboBox()
        for name in ("X", "Y", "Z", "Face normals"):
            self.forward_combo.addItem(name)
        self.forward_combo.setCurrentText("X")
        forward_row.addWidget(self.forward_combo)
        layout.addLayout(forward_row)

        loose_row = QHBoxLayout()
        self.loose_check = QCheckBox("Include loose mesh")
        self.loose_check.setChecked(True)
        loose_row.addWidget(self.loose_check)
        layout.addLayout(loose_row)

        undo_row = QHBoxLayout()
        self.undo_check = QCheckBox("Undoable build (slower)")
        self.undo_check.setChecked(True)
        undo_row.addWidget(self.undo_check)
        layout.addLayout(undo_row)

        weld_row = QHBoxLayout()
        self.weld_check = QCheckBox("Weld volumes (boolean)")
        self.weld_check.setChecked(True)
        weld_row.addWidget(self.weld_check)
        layout.addLayout(weld_row)

        self.build_button = QPushButton("Build faces")
        self.build_button.clicked.connect(self._build)
        layout.addWidget(self.build_button)

        self.update_button = QPushButton(
            "Update objects and connections")
        self.update_button.clicked.connect(self._update_objects)
        layout.addWidget(self.update_button)


        self.hide_volumes_check = QCheckBox("Hide volumes")
        self.hide_volumes_check.stateChanged.connect(
            self._hide_volumes_changed)
        layout.addWidget(self.hide_volumes_check)

        self.hide_lines_check = QCheckBox("Hide reference lines")
        self.hide_lines_check.stateChanged.connect(
            self._hide_lines_changed)
        layout.addWidget(self.hide_lines_check)

        self.count_label = QLabel("Select lines, then Build faces.")
        layout.addWidget(self.count_label)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        layout.addStretch(1)
        self._refresh_mode_ui()

    # -- plumbing -------------------------------------------------

    def set_viewport(self, viewport):
        self._viewport = viewport

    def _scene_of(self):
        viewport = self._viewport
        if viewport is None:
            return None
        scene = getattr(viewport, "scene", None)
        if scene is None:
            scene = getattr(self._app, "scene", None)
        if scene is None:
            try:
                import __main__
                scene = getattr(__main__, "scene", None)
            except Exception:
                scene = None
        return scene

    def _status(self, text):
        try:
            self.status_label.setText(text)
        except Exception:
            pass
        try:
            if self._viewport is not None:
                self._viewport.flash_status(text, 3000)
        except Exception:
            pass

    def _paint_color_button(self):
        try:
            r, g, b = self._color
            color = QColor(int(round(r * 255)), int(round(g * 255)),
                           int(round(b * 255)))
            self.color_button.setStyleSheet(
                "background-color: %s;" % color.name())
            self.color_button.setText(
                "Color (%.2f, %.2f, %.2f)" % (r, g, b))
        except Exception:
            pass

    # -- actions ---------------------------------------------------

    def _choose_color(self):
        try:
            r, g, b = self._color
            start = QColor(int(round(r * 255)), int(round(g * 255)),
                           int(round(b * 255)))
            picked = QColorDialog.getColor(start, self, "Face color")
            if picked is not None and picked.isValid():
                self._color = (picked.redF(), picked.greenF(),
                               picked.blueF())
                self._paint_color_button()
        except Exception:
            pass

    def _mode(self):
        """The active mode: one runs at a time."""
        try:
            text = str(self.mode_combo.currentText())
        except Exception:
            text = "Plane"
        return {"Plane": "plane",
                "Profile": "profile",
                "Copies": "copies"}.get(text, "plane")

    def _refresh_mode_ui(self):
        """Only the active mode's controls are enabled."""
        self._refresh_profile_ui()
        self._refresh_module_ui()

    def _refresh_profile_ui(self):
        """Show the current profile; Height and Thickness only
        apply in Plane mode, the profile controls only in
        Profile mode."""
        try:
            if self._profile is None:
                self.profile_label.setText("Plane")
            else:
                self.profile_label.setText(
                    "%s (%.3g x %.3g)" % (self._profile.name,
                                           self._profile.width,
                                           self._profile.height))
        except Exception:
            pass
        custom = self._profile is not None
        mode = self._mode()
        for widget, enabled in (
                (self.height_spin, mode == "plane"),
                (self.thick_spin, mode == "plane"),
                (self.profile_button, mode == "profile"),
                (self.rectangle_button,
                 mode == "profile" and custom),
                (self.flip_check, mode == "profile" and custom)):
            try:
                widget.setEnabled(enabled)
            except Exception:
                pass

    def _effective_profile(self):
        """The profile to build with, flipped when asked."""
        if self._profile is None:
            return None
        try:
            if self.flip_check.isChecked():
                return self._profile.flipped()
        except Exception:
            pass
        return self._profile

    def _use_profile(self):
        try:
            self._use_profile_guarded()
        except Exception as exc:
            _log_error("Parametric Lines: profile capture failed: %s"
                       % exc)
            self._status("Profile capture failed: %s" % exc)

    def _use_profile_guarded(self):
        scene = self._scene_of()
        if scene is None:
            self._status("No scene found.")
            return
        _height, _thickness, axis, _undo = self._params()
        profile, reason = capture_profile(scene, axis)
        if profile is None:
            self._status(reason or "Select the group that holds "
                                   "the profile face.")
            return
        self._profile = profile
        self._refresh_profile_ui()
        self._status(
            "Profile set from %s: %.3g x %.3g, %d point(s). "
            "Thickness and Height are off; Build faces sweeps "
            "this profile along the lines."
            % (profile.name, profile.width, profile.height,
               len(profile.outer)))

    def _clear_profile(self):
        self._profile = None
        self._refresh_profile_ui()
        self._status("Plane profile: Thickness x Height.")

    def _refresh_module_ui(self):
        """Show the current module; distribution controls only
        apply while a module is captured."""
        try:
            if self._module is None:
                self.module_label.setText("None")
            else:
                self.module_label.setText(
                    "%s (%.3g x %.3g x %.3g)"
                    % ((self._module.name,) + self._module.size))
        except Exception:
            pass
        active = self._module is not None
        dist = self._copy_mode()
        in_mode = self._mode() == "copies"
        for widget, enabled in (
                (self.module_button, in_mode),
                (self.no_module_button, in_mode and active),
                (self.dist_combo, in_mode and active),
                (self.count_spin,
                 in_mode and active and dist == "count"),
                (self.spacing_spin,
                 in_mode and active and dist == "spacing"),
                (self.forward_combo, in_mode)):
            try:
                widget.setEnabled(enabled)
            except Exception:
                pass

    def _copy_mode(self):
        try:
            text = str(self.dist_combo.currentText())
        except Exception:
            text = "At vertices"
        return {"At vertices": "vertices",
                "Even count": "count",
                "Fixed spacing": "spacing"}.get(text, "vertices")

    def _copy_params(self):
        """Module, distribution and weld flag for a build."""
        count = 3
        spacing = 1.0
        weld = False
        try:
            count = int(self.count_spin.value())
        except Exception:
            pass
        try:
            spacing = float(self.spacing_spin.value())
        except Exception:
            pass
        try:
            weld = bool(self.weld_check.isChecked())
        except Exception:
            pass
        return (self._module, self._copy_mode(), count, spacing,
                weld)

    def _use_module(self):
        try:
            self._use_module_guarded()
        except Exception as exc:
            _log_error("Parametric Lines: module capture failed: %s"
                       % exc)
            self._status("Module capture failed: %s" % exc)

    def _use_module_guarded(self):
        scene = self._scene_of()
        if scene is None:
            self._status("No scene found.")
            return
        _height, _thickness, axis, _undo = self._params()
        forward = "X"
        try:
            forward = str(self.forward_combo.currentText())
        except Exception:
            pass
        module, reason = capture_module(scene, axis, forward)
        if module is None:
            self._status(reason or "Select the group that holds "
                                   "the module.")
            return
        self._module = module
        self._refresh_module_ui()
        self._status(
            "Module set from %s: %.3g x %.3g x %.3g. Build "
            "faces distributes copies along the lines."
            % ((module.name,) + module.size))

    def _clear_module(self):
        self._module = None
        self._refresh_module_ui()
        self._status("No module: no copies will be built.")

    def _read_lines(self):
        scene = self._scene_of()
        if scene is None:
            self._segments = []
            self.count_label.setText("No scene found.")
            return []
        include_loose = False
        try:
            include_loose = bool(self.loose_check.isChecked())
        except Exception:
            pass
        self._segments = _read_segments(scene, include_loose)
        # The groups that hold the profile face and the module
        # are not sources of reference lines: their edges are
        # the section's and the module's own geometry.
        excluded = []
        if self._profile is not None \
                and self._profile.source is not None:
            excluded.append(self._profile.source)
        if self._module is not None \
                and self._module.source is not None:
            excluded.append(self._module.source)
        if excluded:
            self._segments = [
                segment for segment in self._segments
                if all(segment[2] is not source
                       for source in excluded)]
        # Selecting a reference face must not change the
        # lines: with Face normals active, a selected group
        # that holds faces contributes its normals only, so
        # building from lines plus faces gives the same
        # connections as building from the lines alone.
        try:
            choice = str(self.axis_combo.currentText())
        except Exception:
            choice = ""
        if choice == FACE_NORMAL_AXIS:
            face_sources = []
            for item in list(getattr(scene, "selection",
                                     None) or []):
                mesh = getattr(item, "mesh", None)
                if mesh is not None and list(
                        getattr(mesh, "faces", None) or []):
                    face_sources.append(item)
            others = [segment for segment in self._segments
                      if all(segment[2] is not source
                             for source in face_sources)]
            if face_sources and others:
                self._segments = others
        count = len(self._segments)
        if count == 1:
            self.count_label.setText("1 line ready.")
        else:
            self.count_label.setText("%d lines ready." % count)
        return self._segments

    def _build(self):
        t0 = time.perf_counter()
        try:
            self._build_guarded(t0)
        except Exception as exc:
            _log_error("Parametric Lines: build failed: %s" % exc)
            self._status("Build failed: %s" % exc)

    def _build_guarded(self, t0):
        scene = self._scene_of()
        if scene is None:
            self._status("No scene found.")
            return
        segments = self._read_lines()
        if not segments:
            self._status("Nothing to build: select lines in the "
                         "viewport first, or draw them in the "
                         "loose mesh.")
            return
        height = float(self.height_spin.value())
        thickness = float(self.thick_spin.value())
        axis = self._axis_vector(scene)
        undoable = False
        try:
            undoable = bool(self.undo_check.isChecked())
        except Exception:
            pass
        start = 1
        try:
            # Count every face already built, top-level and
            # linked as children, so a new face never reuses a
            # name that is already taken.
            existing = []

            def _collect(items):
                if items is None:
                    return
                for item in list(items):
                    try:
                        name = str(getattr(item, "name", "") or "")
                    except Exception:
                        name = ""
                    if _is_volume_name(name):
                        existing.append(item)
                    else:
                        try:
                            _collect(getattr(item, "children", None))
                        except Exception:
                            pass

            _collect(getattr(scene, "groups", None))
            start = len(existing) + 1
        except Exception:
            pass
        module, dist, count, spacing, weld = self._copy_params()
        groups, applied, via_history, reason = build_faces(
            scene, segments, height, thickness, self._color,
            undoable, start, axis, self._effective_profile(),
            module, dist, count, spacing, weld, self._mode(),
            history=getattr(self._viewport, "history", None),
            elevation=float(self.elevation_spin.value()))
        if not applied:
            self._status("Could not build faces: %s" % (reason or "unknown"))
            return
        self._built += _leaf_count(groups)
        elapsed = time.perf_counter() - t0
        note = ""
        if via_history:
            note = " (undoable)"
        elif reason:
            note = " (%s)" % reason
        self._status("Built %d face(s) in %.2fs%s."
                     % (_leaf_count(groups), elapsed, note))

    def _axis_vector(self, scene):
        """Height axis: X/Y/Z, or the selected face normal."""
        axis = HEIGHT_AXES.get(DEFAULT_HEIGHT_AXIS,
                               (0.0, 0.0, 1.0))
        try:
            choice = str(self.axis_combo.currentText())
        except Exception:
            return axis
        if choice == FACE_NORMAL_AXIS:
            normal = None
            try:
                normal = _selected_face_normals(scene)
            except Exception:
                normal = None
            if normal:
                return normal
            self._status("No reference face selected: "
                         "using Z. Select a face, then build.")
            return axis
        return HEIGHT_AXES.get(choice, axis)

    def _params(self):
        """The current Height, Thickness, axis and undo flag."""
        height = float(self.height_spin.value())
        thickness = float(self.thick_spin.value())
        axis = self._axis_vector(self._scene_of())
        undoable = False
        try:
            undoable = bool(self.undo_check.isChecked())
        except Exception:
            pass
        return (height, thickness, axis, undoable)

    def _update_objects(self):
        t0 = time.perf_counter()
        try:
            self._update_objects_guarded(t0)
        except Exception as exc:
            _log_error("Parametric Lines: update objects failed: %s"
                       % exc)
            self._status("Update objects failed: %s" % exc)

    def _update_objects_guarded(self, t0):
        """One control for objects and connections together.

        The active mode's volumes are rebuilt from every
        source's lines at once, so moved lines are followed
        and connections re-weld in the same pass. Selecting
        volumes, lines, or nothing all work: a selection adds
        its lines (a new line welds to the existing objects),
        and with no selection every object of the mode is
        updated where it stands.
        """
        scene = self._scene_of()
        if scene is None:
            self._status("No scene found.")
            return
        try:
            selected = list(getattr(scene, "selection", None)
                            or [])
        except Exception:
            selected = []
        segments = self._read_lines() if selected else []
        height, thickness, axis, undoable = self._params()
        start = _count_volumes(scene) + 1
        module, dist, count, spacing, weld = self._copy_params()
        groups, applied, via_history, reason = update_objects(
            scene, segments, height, thickness, self._color,
            undoable, start, axis, self._effective_profile(),
            module, dist, count, spacing, weld, self._mode(),
            history=getattr(self._viewport, "history", None),
            elevation=float(self.elevation_spin.value()))
        if not applied:
            self._status("Nothing to update: %s"
                         % (reason or "unknown"))
            return
        self._built += _leaf_count(groups)
        elapsed = time.perf_counter() - t0
        note = ""
        if via_history:
            note = " (undoable)"
        elif reason:
            note = " (%s)" % reason
        self._status("Updated %d object(s) in %.2fs%s."
                     % (_leaf_count(groups), elapsed, note))

    def _hide_volumes_changed(self, state):
        try:
            self._hide_volumes_guarded(bool(state))
        except Exception as exc:
            _log_error("Parametric Lines: hide volumes failed: %s" % exc)
            self._status("Hide volumes failed: %s" % exc)

    def _hide_volumes_guarded(self, hide):
        scene = self._scene_of()
        if scene is None:
            self._status("No scene found.")
            return
        count, applied, reason = set_volumes_hidden(scene, hide)
        if not applied:
            self._status("Nothing to hide: %s" % (reason or "unknown"))
            return
        if hide:
            self._status("Hid %d volume(s)." % count)
        else:
            self._status("Showed %d volume(s)." % count)

    def _hide_lines_changed(self, state):
        try:
            self._hide_lines_guarded(bool(state))
        except Exception as exc:
            _log_error("Parametric Lines: hide lines failed: %s" % exc)
            self._status("Hide reference lines failed: %s" % exc)

    def _hide_lines_guarded(self, hide):
        scene = self._scene_of()
        if scene is None:
            self._status("No scene found.")
            return
        count, applied, reason = set_lines_hidden(scene, hide)
        if not applied:
            self._status("Nothing to hide: %s" % (reason or "unknown"))
            return
        if hide:
            self._status("Hid %d reference line(s)." % count)
        else:
            self._status("Showed %d reference line(s)." % count)

    def _remove(self):
        try:
            scene = self._scene_of()
        except Exception as exc:
            _log_error("Parametric Lines: remove failed: %s" % exc)
            self._status("Remove failed: %s" % exc)
            return
        if scene is None:
            self._status("No scene found.")
            return
        try:
            removed = remove_faces(scene)
        except Exception as exc:
            _log_error("Parametric Lines: remove failed: %s" % exc)
            self._status("Remove failed: %s" % exc)
            return
        if removed:
            self._built = max(0, self._built - removed)
            self._status("Removed %d face(s)." % removed)
        else:
            self._status("No faces to remove.")


class ParametricLinesDialog(QWidget):
    """The same controls in a floating dialog, when the side
    tray is unavailable."""

    def __init__(self, viewport, parent=None):
        super().__init__(parent)
        self._inner = ParametricLinesWidget(viewport)
        layout = QVBoxLayout(self)
        layout.addWidget(self._inner)
        self.setWindowTitle("Parametric Lines")

    def set_viewport(self, viewport):
        self._inner.set_viewport(viewport)


def _get_app(viewport):
    """The IngeTrazo app object for the side tray, or None.

    The plugin has no setup step, so the Tool builds the app
    itself when it is activated: ExtensionApp is constructed
    from the main window, and add_panel puts the widget in the
    side tray. Asking again for a panel that exists returns it.
    """
    if ExtensionApp is None:
        return None
    try:
        window = viewport.window() if hasattr(viewport, "window") else None
    except Exception:
        window = None
    if window is None:
        return None
    try:
        return ExtensionApp(window, "parametric_lines")
    except Exception:
        return None


def setup(app):
    """Pin the panel in the plugins window from the start.

    The loader calls this when the plugin loads, so the panel
    is in the side tray before the first command instead of
    appearing only on the first activation. Never raises: a
    panel failure must not stop the plugin from loading, and
    the Tool entry still opens the panel (or its dialog
    fallback) on activation.
    """
    global _APP, _PANEL
    _APP = app
    try:
        viewport = getattr(app, "viewport", None)
        widget = ParametricLinesWidget(viewport, app=app)
        _PANEL = widget
        try:
            dock = app.add_panel("Parametric Lines", widget,
                                 name="parametric_lines")
            widget._dock = dock
        except Exception:
            widget._dock = None
        return widget
    except Exception:
        _PANEL = None
        return None


class ParametricLinesTool(Tool):
    """Extensions menu entry: brings the pinned Parametric Lines
    panel forward, or creates it (side tray first, floating
    dialog as fallback) when setup could not."""

    name = "Parametric Lines"
    description = ("Turn selected lines into volumes with a "
                   "rectangle or a selected profile.")
    uses_snap = False
    allow_inferences = False

    def on_activate(self, viewport):
        global _PANEL, _APP, _DIALOG
        # The panel already exists: bring it forward.
        if _PANEL is not None:
            try:
                if _APP is not None and getattr(_PANEL, "_dock", None) is not None:
                    _APP.show_panel(_PANEL._dock)
            except Exception:
                pass
            try:
                _PANEL.set_viewport(viewport)
                _PANEL.show()
                _PANEL.raise_()
            except Exception:
                pass
            try:
                viewport.flash_status("Parametric Lines panel opened.", 3000)
            except Exception:
                pass
            return
        # First activation: create the panel and try the side tray.
        app = _get_app(viewport)
        if app is not None:
            _APP = app
        widget = None
        try:
            widget = ParametricLinesWidget(viewport, app=_APP)
        except Exception:
            widget = None
        if widget is not None and _APP is not None:
            try:
                dock = _APP.add_panel("Parametric Lines", widget,
                                      name="parametric_lines")
                widget._dock = dock
                _PANEL = widget
            except Exception:
                widget._dock = None
                _PANEL = None
        if _PANEL is not None:
            try:
                _PANEL.show()
                _PANEL.raise_()
            except Exception:
                pass
            try:
                viewport.flash_status("Parametric Lines panel opened.", 3000)
            except Exception:
                pass
            return
        # Fallback: the same controls in a floating dialog.
        try:
            parent = viewport.window() if hasattr(viewport, "window") else None
        except Exception:
            parent = None
        if _DIALOG is not None:
            try:
                _DIALOG.set_viewport(viewport)
                _DIALOG.show()
                _DIALOG.raise_()
                _DIALOG.activateWindow()
                return
            except Exception:
                _DIALOG = None
        dialog = ParametricLinesDialog(viewport, parent=parent)
        _DIALOG = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        try:
            viewport.flash_status("Parametric Lines dialog opened.", 3000)
        except Exception:
            pass

    def on_deactivate(self, viewport):
        pass
