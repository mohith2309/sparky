"""The 3D views. A graphics-card view with a real depth buffer wherever OpenGL is available,
and a slower painted view where it is not (tests, remote desktops, old machines).
Both share one camera, the same hit testing and the same handles for moving and sizing parts."""
from array import array
from collections import OrderedDict
import math
import os

from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import (QBrush, QColor, QFont, QGuiApplication, QMatrix4x4, QOffscreenSurface, QOpenGLContext, QPainter, QPen,
                         QPolygonF, QRadialGradient, QSurfaceFormat, QTransform, QVector3D)
from PyQt6.QtWidgets import QHBoxLayout, QToolButton, QWidget

from .geometry import Mesh
from .icons import icon
from .widgets import alpha, ui_font

LIGHT = (-.38, .55, .74)           # the key light, in view space: right, up, toward the viewer
CREASE = math.cos(math.radians(28))
MAX_SPLIT_TRIANGLES = 6000
MAX_EDGE_TRIANGLES = 30000
VIEWS = {'home': (-35, 25), 'top': (0, 89.9), 'front': (0, 0), 'side': (-90, 0)}
AXIS_COLORS = {'x': '#d9534f', 'y': '#4f9a44', 'z': '#3f7fd0'}
SNAP = 5   # mm: dragged parts land on the floor grid unless Alt is held


def _snap(move, low, free):
    """Move a part so its lower corner lands on the grid."""
    if free:
        return round(move)
    return round((low + move) / SNAP) * SNAP - low


HANDLE_WORDS = {'move': 'Drag to move', 'size': 'Drag to change size', 'turn': 'Drag to turn'}
GROUND = 'floor'   # A mesh with this id is the ground itself: painted first, casts no shadow.
AXIS_VECTORS = {'x': (1, 0, 0), 'y': (0, 1, 0), 'z': (0, 0, 1)}


class _Topology:
    """How a mesh is welded, split for sorting and which edges are worth drawing.
    Moving parts keep their triangle list, so every frame shares one of these."""
    __slots__ = ('triangles', 'keep', 'parents', 'faces', 'edges', 'corners', 'creases')

    def __init__(self, triangles):
        self.triangles = triangles      # holding a reference keeps the cache key valid
        self.corners = None
        self.creases = None


_topologies = OrderedDict()


def _normal(a, b, c):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    length = math.sqrt(nx * nx + ny * ny + nz * nz)
    return (nx / length, ny / length, nz / length) if length > 1e-12 else None


def _topology(mesh, limit):
    key = (id(mesh.triangles), limit)
    found = _topologies.get(key)
    if found is not None:
        _topologies.move_to_end(key)
        return found
    shape = _Topology(mesh.triangles)
    # Weld the copies a CAD kernel makes along shared edges, so edges can be followed across faces.
    welded, index_of, keep = [], {}, []
    for i, v in enumerate(mesh.vertices):
        spot = (round(v[0], 3), round(v[1], 3), round(v[2], 3))
        if spot not in index_of:
            index_of[spot] = len(keep)
            keep.append(i)
        welded.append(index_of[spot])
    points = [mesh.vertices[i] for i in keep]
    faces = [(welded[a], welded[b], welded[c]) for a, b, c in mesh.triangles]
    faces = [f for f in faces if f[0] != f[1] and f[1] != f[2] and f[0] != f[2]]
    parents = []
    # Long thin triangles sort badly when parts overlap, so the painted view splits them on their longest edge.
    if limit and len(faces) <= MAX_SPLIT_TRIANGLES:
        middle = {}

        def midpoint(a, b):
            pair = (a, b) if a < b else (b, a)
            if pair not in middle:
                middle[pair] = len(points)
                parents.append(pair)
                pa, pb = points[a], points[b]
                points.append(((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2, (pa[2] + pb[2]) / 2))
            return middle[pair]

        def length(a, b):
            pa, pb = points[a], points[b]
            return (pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2 + (pa[2] - pb[2]) ** 2

        work, done, cap = list(faces), [], MAX_SPLIT_TRIANGLES * 3
        limit2 = limit * limit
        while work:
            a, b, c = work.pop()
            sides = ((length(a, b), a, b, c), (length(b, c), b, c, a), (length(c, a), c, a, b))
            longest, p, q, r = max(sides, key=lambda s: s[0])
            if longest <= limit2 or len(done) + len(work) >= cap:
                done.append((a, b, c))
                continue
            m = midpoint(p, q)
            work.append((p, m, r))
            work.append((m, q, r))
        faces = done
    shape.keep, shape.parents, shape.faces = keep, parents, faces
    edges = []
    if len(faces) <= MAX_EDGE_TRIANGLES:
        sides = {}
        for index, (a, b, c) in enumerate(faces):
            for u, v in ((a, b), (b, c), (c, a)):
                sides.setdefault((u, v) if u < v else (v, u), []).append(index)
        edges = [(u, v, tuple(on[:2])) for (u, v), on in sides.items()]
    shape.edges = edges
    _topologies[key] = shape
    while len(_topologies) > 192:
        _topologies.popitem(last=False)
    return shape


def _welded_points(mesh, shape):
    points = [mesh.vertices[i] for i in shape.keep]
    for a, b in shape.parents:
        pa, pb = points[a], points[b]
        points.append(((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2, (pa[2] + pb[2]) / 2))
    return points


def gl_arrays(mesh):
    """Interleaved position and normal per triangle corner, plus the creases as line pairs.
    Curved faces get smooth normals; a real edge stays sharp."""
    shape = _topology(mesh, None)
    points = _welded_points(mesh, shape)
    normals = [_normal(points[a], points[b], points[c]) for a, b, c in shape.faces]
    if shape.corners is None:
        touching = {}
        for index, face in enumerate(shape.faces):
            for vertex in face:
                touching.setdefault(vertex, []).append(index)
        corners = []
        for index, face in enumerate(shape.faces):
            own = normals[index]
            for vertex in face:
                near = []
                if own is not None:
                    for other in touching[vertex]:
                        n = normals[other]
                        if n is not None and own[0] * n[0] + own[1] * n[1] + own[2] * n[2] >= CREASE:
                            near.append(other)
                corners.append(tuple(near) or (index,))
        shape.corners = corners
        creases = []
        for u, v, on in shape.edges:
            if len(on) == 1:
                creases.append((u, v))
            else:
                one, two = normals[on[0]], normals[on[1]]
                if one is not None and two is not None and one[0] * two[0] + one[1] * two[1] + one[2] * two[2] < CREASE:
                    creases.append((u, v))
        shape.creases = creases
    data = array('f')
    corner = 0
    for face in shape.faces:
        for vertex in face:
            x = y = z = 0.0
            for other in shape.corners[corner]:
                n = normals[other]
                if n is not None:
                    x += n[0]
                    y += n[1]
                    z += n[2]
            length = math.sqrt(x * x + y * y + z * z) or 1
            p = points[vertex]
            data.extend((p[0], p[1], p[2], x / length, y / length, z / length))
            corner += 1
    lines = array('f')
    for u, v in shape.creases:
        lines.extend(points[u])
        lines.extend(points[v])
    return data, lines


class Orbit:
    """Camera, picking and direct manipulation, shared by both kinds of view."""
    selected = pyqtSignal(str)
    pick_changed = pyqtSignal()
    part_moved = pyqtSignal(str, list)           # id, [dx, dy, dz] in mm, once the drag ends
    part_sizing = pyqtSignal(str, str, float, bool)   # id, handle such as 'x+', change in mm, finished
    part_turned = pyqtSignal(str, float)         # id, degrees about Z, once the drag ends
    delete_pressed = pyqtSignal()

    def setup(self, compact):
        self.compact = compact
        self.setMinimumSize(*((100, 100) if compact else (300, 260)))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAccessibleName('3D model view. Drag a part to move it, drag empty space to turn the view, scroll to zoom; Home fits the model.')
        self.meshes = []
        self.azimuth, self.elevation, self.zoom = VIEWS['home'][0], VIEWS['home'][1], 1
        self.center = [0, 0, 0]
        self.radius = 100
        self.pan = QPointF(0, 0)
        self.selected_id = ''
        self.editable = False          # parts can be dragged and sized
        self.sizable = False           # the selected part has size handles
        self.part_axes = None          # a turned part's own x, y, z; None when it is square to the world
        self.helpers = set()           # 'coin' and 'bed': how big is it really?
        self.bottom_row = None         # switches that sit on the view, bottom left
        self.bed_size = 180
        self.overlay_lines = []        # (start, end, colour): hinge axes and the like, in model space
        self.pick_lines, self.picked = [], set()   # edges offered for picking: (midpoint, polyline)
        self.floor = None              # (x0, y0, x1, y1, step): a fixed floor instead of the fitted grid
        self.empty_text = 'Your next idea starts here' if compact else 'Add a part to start your model'
        self.hint_text = ''
        self.empty_image = None
        self.reduced_motion = False
        self.palette_colors = {'bg': '#fffefb', 'text': '#141413', 'border': '#e2ded2', 'muted': '#6f6d66', 'accent': '#d97757'}
        self._drag = None
        self._handles = []
        self._hot = None
        self._reach_memo = (None, None)
        self.camera = QVariantAnimation(self)
        self.camera.setDuration(240)
        self.camera.setEasingCurve(QEasingCurve.Type.OutQuint)
        self.camera.setStartValue(0.0)
        self.camera.setEndValue(1.0)
        self.camera.valueChanged.connect(self._camera_step)
        self._from = self._to = (0, 0)
        self.view_tools = {}
        if not compact:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(2)
            self.tool_row = QWidget(self)
            self.tool_row.setObjectName('MakerViewTools')
            self.tool_row.setLayout(row)
            # Views in words: a beginner knows Front and Top before any icon.
            for name, glyph, tip in [('front', 'Front', 'Look from the front'), ('top', 'Top', 'Look from above'),
                                     ('side', 'Side', 'Look from the side'), ('home', '3D', 'Look from a corner and fit everything in'),
                                     ('home', 'view_home', 'Home: fit the whole model in the view')]:
                tool = QToolButton()
                tool.setObjectName('MakerViewTool')
                if not glyph.startswith('view_'):
                    tool.setText(glyph)
                    tool.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
                tool.setToolTip(tip)
                tool.setAccessibleName(tip)
                tool.setCursor(Qt.CursorShape.PointingHandCursor)
                tool.setFocusPolicy(Qt.FocusPolicy.TabFocus)
                tool.clicked.connect(lambda _checked=False, n=name: self.look(n))
                row.addWidget(tool)
                self.view_tools[glyph] = tool

    def set_colors(self, palette):
        self.palette_colors = palette
        for glyph, tool in self.view_tools.items():
            if glyph.startswith('view_'):
                tool.setIcon(icon(glyph, palette['muted'], 18))
        self.update()

    def place_tools(self):
        if not self.compact:
            self.tool_row.adjustSize()
            self.tool_row.move(self.width() - self.tool_row.width() - 10, 10)
        if self.bottom_row is not None:
            self.bottom_row.adjustSize()
            self.bottom_row.move(10, self.height() - self.bottom_row.height() - 10)

    def set_meshes(self, meshes, fit=False):
        self.meshes = meshes
        if fit:
            self.fit()
        self.update()

    def set_pick(self, lines):
        self.pick_lines, self.picked = lines, set()
        self.update()

    def _edge_at(self, point):
        best, nearest = None, 9.0
        for index, (_middle, line) in enumerate(self.pick_lines):
            for spot in line:
                gap = (self.project(spot)[0] - point).manhattanLength()
                if gap < nearest:
                    best, nearest = index, gap
        return best

    def fit(self):
        points = [p for m in self.meshes for p in m.vertices]
        if points and 'bed' in self.helpers:
            h = self.bed_size / 2
            points += [(-h, -h, 0), (h, h, 0)]
        if points and 'coin' in self.helpers:
            right = max(v[0] for v in points)
            points += [(right + 40, min(v[1] for v in points), 0)]
        if self.floor:
            x0, y0, x1, y1, _step = self.floor
            self.center = [(x0 + x1) / 2, (y0 + y1) / 2, 0]
            self.radius = max(x1 - x0, y1 - y0) * .56
        elif points:
            low = [min(v[i] for v in points) for i in range(3)]
            high = [max(v[i] for v in points) for i in range(3)]
            self.center = [(a + b) / 2 for a, b in zip(low, high)]
            self.radius = max(40, max(b - a for a, b in zip(low, high)) * 1.25)
        self.zoom = 1
        self.pan = QPointF(0, 0)
        self.update()

    def look(self, name):
        if name == 'home':
            self.fit()
        target = VIEWS[name]
        if self.reduced_motion:
            self.azimuth, self.elevation = target
            self.update()
            return
        self._from, self._to = (self.azimuth, self.elevation), target
        self.camera.stop()
        self.camera.start()

    def _camera_step(self, t):
        delta = (self._to[0] - self._from[0] + 180) % 360 - 180
        self.azimuth = self._from[0] + delta * t
        self.elevation = self._from[1] + (self._to[1] - self._from[1]) * t
        self.update()

    def _scale(self):
        return min(self.width(), self.height()) * 0.60 / self.radius * self.zoom

    def _basis(self):
        az, el = math.radians(self.azimuth), math.radians(self.elevation)
        ca, sa, ce, se = math.cos(az), math.sin(az), math.cos(el), math.sin(el)
        return (ca, -sa, 0), (-sa * se, -ca * se, ce), (sa * ce, ca * ce, se)     # right, up, toward the viewer

    def _distance(self):
        return self.radius * 4.2 / max(self.zoom, .25) if self.perspective else 0

    def project(self, point):
        right, up, toward = self._basis()
        x, y, z = [point[i] - self.center[i] for i in range(3)]
        sx = x * right[0] + y * right[1]
        sy = x * up[0] + y * up[1] + z * up[2]
        depth = x * toward[0] + y * toward[1] + z * toward[2]
        scale = self._scale()
        distance = self._distance()
        if distance:
            scale *= distance / max(distance - depth, distance * .05)
        return QPointF(self.width() / 2 + self.pan.x() + sx * scale, self.height() / 2 + self.pan.y() - sy * scale), depth

    def on_plane(self, point, height=0):
        """The spot under the mouse on a level plane: (x, y), or None if the view runs along it."""
        right, up, toward = self._basis()
        scale, distance = self._scale(), self._distance()
        a = (point.x() - self.width() / 2 - self.pan.x()) / scale
        b = -(point.y() - self.height() / 2 - self.pan.y()) / scale
        target = height - self.center[2]
        if distance:
            a, b = a / distance, b / distance
            slope = toward[2] - (a * right[2] + b * up[2])
            if abs(slope) < .02:
                return None
            depth = (target - (a * right[2] + b * up[2]) * distance) / slope
            sx, sy = a * (distance - depth), b * (distance - depth)
        else:
            if abs(toward[2]) < .02:
                return None
            depth = (target - a * right[2] - b * up[2]) / toward[2]
            sx, sy = a, b
        return (self.center[0] + sx * right[0] + sy * up[0] + depth * toward[0],
                self.center[1] + sx * right[1] + sy * up[1] + depth * toward[1])

    def hit_part(self, point):
        """The nearest part under the mouse."""
        best, nearest = '', -1e30
        px, py = point.x(), point.y()
        for mesh in self.meshes:
            spots = [self.project(v) for v in mesh.vertices]
            xs = [s[0].x() for s in spots]
            ys = [s[0].y() for s in spots]
            if not spots or px < min(xs) or px > max(xs) or py < min(ys) or py > max(ys):
                continue
            for a, b, c in mesh.triangles:
                ax, ay, bx, by, cx, cy = xs[a], ys[a], xs[b], ys[b], xs[c], ys[c]
                area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
                if abs(area) < 1e-9:
                    continue
                u = ((px - ax) * (cy - ay) - (cx - ax) * (py - ay)) / area
                v = ((bx - ax) * (py - ay) - (px - ax) * (by - ay)) / area
                if u >= 0 and v >= 0 and u + v <= 1:
                    depth = spots[a][1] * (1 - u - v) + spots[b][1] * u + spots[c][1] * v
                    if depth > nearest:
                        best, nearest = mesh.solid_id, depth
        return best

    # ---- handles on the selected part ----
    def selected_mesh(self):
        return next((m for m in self.meshes if m.solid_id == self.selected_id), None) if self.editable else None

    def _layout_handles(self):
        """Arrows lift and slide the part, squares change its size, the ring turns it."""
        self._handles = []
        mesh = self.selected_mesh()
        if mesh is None or self.pick_lines:
            return
        (x0, x1), (y0, y1), (z0, z1) = mesh.bounds()
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        top = self.project((cx, cy, z1))[0]
        for axis, anchor in (('x', (x1, cy, (z0 + z1) / 2)), ('y', (cx, y1, (z0 + z1) / 2)), ('z', (cx, cy, z1))):
            base = self.project(anchor)[0]
            step = self.project(tuple(anchor[i] + AXIS_VECTORS[axis][i] for i in range(3)))[0] - base
            length = math.hypot(step.x(), step.y())
            if length < 1e-6:
                continue
            tip = base + step / length * 46
            self._handles.append({'kind': 'move', 'axis': axis, 'base': base, 'tip': tip, 'per_mm': step})
        if self.sizable:
            axes = self.part_axes or (AXIS_VECTORS['x'], AXIS_VECTORS['y'], AXIS_VECTORS['z'])
            (u0, u1), (v0, v1), (w0, w1) = self._reach(mesh, axes)
            um, vm = (u0 + u1) / 2, (v0 + v1) / 2
            for key, at in (('x+', (u1, vm, w0)), ('x-', (u0, vm, w0)), ('y+', (um, v1, w0)), ('y-', (um, v0, w0)), ('z+', (um, vm, w1))):
                spot = tuple(sum(at[k] * axes[k][i] for k in range(3)) for i in range(3))
                base = self.project(spot)[0]
                axis = axes['xyz'.index(key[0])]
                sign = 1 if key[1] == '+' else -1
                step = self.project(tuple(spot[i] + sign * axis[i] for i in range(3)))[0] - base
                self._handles.append({'kind': 'size', 'axis': key, 'base': base, 'tip': base, 'per_mm': step})
        # The ring sits off the nearest bottom corner, where it is clear of the part.
        middle = self.project((cx, cy, z0))[0]
        corner = max(((x, y, z0) for x in (x0, x1) for y in (y0, y1)), key=lambda c: self.project(c)[1])
        spot = self.project(corner)[0]
        away = spot - middle
        reach = math.hypot(away.x(), away.y()) or 1
        self._handles.append({'kind': 'turn', 'axis': 'z', 'base': top, 'tip': spot + away / reach * 32, 'per_mm': None, 'centre': (cx, cy)})

    def _reach(self, mesh, axes):
        """How far a part goes along each of its own axes."""
        key = (id(mesh.vertices), tuple(axes))
        if self._reach_memo[0] != key:
            spans = []
            for axis in axes:
                along = [v[0] * axis[0] + v[1] * axis[1] + v[2] * axis[2] for v in mesh.vertices]
                spans.append((min(along), max(along)))
            self._reach_memo = (key, spans)
        return self._reach_memo[1]

    def _handle_at(self, point):
        for handle in self._handles:
            if (handle['tip'] - point).manhattanLength() <= 20:
                return handle
        return None

    def _paint_handles(self, painter):
        self._layout_handles()
        p = self.palette_colors
        for handle in self._handles:
            hot = self._hot is handle or (self._hot and self._hot.get('tip') == handle.get('tip'))
            if handle['kind'] == 'move':
                color = QColor(AXIS_COLORS[handle['axis']])
                painter.setPen(QPen(color, 3.4 if hot else 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(handle['base'], handle['tip'])
                run = handle['tip'] - handle['base']
                run = run / (math.hypot(run.x(), run.y()) or 1)
                side = QPointF(-run.y(), run.x())
                wide, long = (9, 15) if hot else (7.5, 13)
                painter.setPen(QPen(QColor('#ffffff'), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                painter.setBrush(color)
                painter.drawPolygon(QPolygonF([handle['tip'] + run * long, handle['tip'] + side * wide, handle['tip'] - side * wide]))
            elif handle['kind'] == 'size':
                size = 8 if hot else 6.5
                painter.setPen(QPen(QColor(p.get('accent', '#d97757')), 2.2))
                painter.setBrush(QColor('#ffffff'))
                painter.drawRoundedRect(QRectF(handle['tip'].x() - size, handle['tip'].y() - size, 2 * size, 2 * size), 2.5, 2.5)
            else:
                self._paint_turn(painter, handle['tip'], hot)
        self._paint_handle_label(painter)

    def _paint_turn(self, painter, centre, hot):
        """A round button with a curved arrow: drag it to spin the part."""
        accent = QColor(self.palette_colors.get('accent', '#d97757'))
        radius = 16 if hot else 14
        painter.setPen(QPen(accent, 2.2))
        painter.setBrush(QColor('#ffffff'))
        painter.drawEllipse(centre, radius, radius)
        loop = 7.5
        painter.setPen(QPen(accent, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(QRectF(centre.x() - loop, centre.y() - loop, 2 * loop, 2 * loop), 70 * 16, 270 * 16)
        end = math.radians(340)
        tip = QPointF(centre.x() + loop * math.cos(end), centre.y() - loop * math.sin(end))
        ahead = QPointF(-math.sin(end), -math.cos(end))     # the way the arc is heading
        side = QPointF(-ahead.y(), ahead.x())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        painter.drawPolygon(QPolygonF([tip + ahead * 5, tip + side * 4.5 - ahead, tip - side * 4.5 - ahead]))

    def _paint_handle_label(self, painter):
        """Say what a handle does, and while dragging how far it has gone."""
        drag = self._drag if self._drag and self._drag['kind'] in HANDLE_WORDS else None
        handle = drag['handle'] if drag else self._hot
        if not handle or handle['kind'] not in HANDLE_WORDS:
            return
        words = HANDLE_WORDS[handle['kind']]
        if drag and drag.get('delta'):
            words = f"{drag['delta']:+.0f}°" if handle['kind'] == 'turn' else f"{drag['delta']:+.0f} mm"
        p = self.palette_colors
        font = ui_font(11, QFont.Weight.DemiBold)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(words) + 18
        spot = QRectF(handle['tip'].x() + 18, handle['tip'].y() - 34, width, 24)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p.get('text', '#1a1612')))
        painter.drawRoundedRect(spot, 7, 7)
        painter.setPen(QColor(p.get('surface', '#ffffff')))
        painter.drawText(spot, Qt.AlignmentFlag.AlignCenter, words)

    def _paint_helpers(self, painter):
        """A coin beside the model and the printer bed on the floor, so real size is easy to judge."""
        if not self.helpers:
            return
        p = self.palette_colors
        tone = QColor(p.get('muted', '#6f6d66'))
        painter.setFont(ui_font(11, QFont.Weight.DemiBold))
        if 'bed' in self.helpers:
            h = self.bed_size / 2
            corners = [(-h, -h, 0), (h, -h, 0), (h, h, 0), (-h, h, 0)]
            painter.setPen(QPen(QColor(p.get('sky', '#3f7fbf')), 1.8, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPolygon(QPolygonF([self.project(c)[0] for c in corners]))
            label = self.project((-h, -h, 0))[0]
            painter.setPen(QColor(p.get('sky', '#3f7fbf')))
            painter.drawText(QPointF(label.x() + 6, label.y() + 16), f'Printer bed {self.bed_size} mm')
        if 'coin' in self.helpers and self.meshes:
            right = max(m.bounds()[0][1] for m in self.meshes)
            front = min(m.bounds()[1][0] for m in self.meshes)
            centre = (right + 25, front + 12)
            ring = [self.project((centre[0] + 11.5 * math.cos(a * math.tau / 32), centre[1] + 11.5 * math.sin(a * math.tau / 32), 0.5))[0]
                    for a in range(32)]
            painter.setPen(QPen(QColor('#a8873a'), 1.6))
            painter.setBrush(QColor(224, 189, 96, 170))
            painter.drawPolygon(QPolygonF(ring))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            spot = self.project((centre[0], centre[1] - 16, 0))[0]
            painter.setPen(tone)
            painter.drawText(QPointF(spot.x() - 30, spot.y() + 18), 'A coin, 23 mm')

    def _paint_overlay(self, painter):
        """Everything flat that sits over the model."""
        p = self.palette_colors
        selected = QColor(p.get('accent', '#d97757'))
        for index, (_middle, line) in enumerate(self.pick_lines):
            chosen = index in self.picked
            painter.setPen(QPen(selected if chosen else QColor(p.get('focus', '#3f7fbf')), 3.4 if chosen else 1.6))
            painter.drawPolyline(QPolygonF([self.project(spot)[0] for spot in line]))
        self._paint_helpers(painter)
        for line in self.overlay_lines:
            start, end, color = line[:3]
            dashed = len(line) < 4
            painter.setPen(QPen(QColor(color), 2.2, Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            a, b = self.project(start)[0], self.project(end)[0]
            painter.drawLine(a, b)
            if dashed:
                painter.setBrush(QColor(color))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse((a + b) / 2, 4, 4)
        self._paint_handles(painter)
        if not self.compact:
            self._gizmo(painter)
            if self.hint_text and self.meshes:
                painter.setFont(ui_font(11.5))
                painter.setPen(QColor(p['muted']))
                if self.bottom_row is not None:   # The switches sit bottom left, so the hint moves to the right.
                    left = self.bottom_row.width() + 24
                    room = self.width() - left - 12
                    if painter.fontMetrics().horizontalAdvance(self.hint_text) <= room:
                        painter.drawText(QRectF(left, self.height() - 30, room, 20),
                                         int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter), self.hint_text)
                    else:   # A small window: the hint gets its own line above the switches instead of losing its start.
                        line = painter.fontMetrics().elidedText(self.hint_text, Qt.TextElideMode.ElideRight, max(1, self.width() - 82))
                        painter.drawText(QRectF(70, self.bottom_row.y() - 24, self.width() - 82, 20),   # past the axis marker
                                         int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), line)
                else:
                    painter.drawText(QRectF(70, self.height() - 26, self.width() - 80, 20), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), self.hint_text)
        if not self.meshes:
            self._empty(painter, p)

    def _empty(self, painter, p):
        rect = QRectF(self.rect())
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        top = rect.center().y() - 16
        if self.empty_image is not None and not self.empty_image.isNull() and not self.compact:
            width = min(rect.width() * .42, 300.0)
            height = width * self.empty_image.height() / self.empty_image.width()
            top = rect.center().y() + height / 2 - 34
            painter.drawPixmap(QRectF(rect.center().x() - width / 2, rect.center().y() - height / 2 - 26, width, height),
                               self.empty_image, QRectF(self.empty_image.rect()))
        painter.setFont(ui_font(13))
        painter.setPen(QColor(p['muted']))
        painter.drawText(QRectF(rect.left(), top, rect.width(), 32), Qt.AlignmentFlag.AlignCenter, self.empty_text)

    def _gizmo(self, painter):
        right, up, toward = self._basis()
        origin = QPointF(38, self.height() - 38)
        painter.setFont(ui_font(10, QFont.Weight.Bold))
        ends = []
        for label, color, axis in (('X', AXIS_COLORS['x'], (1, 0, 0)), ('Y', AXIS_COLORS['y'], (0, 1, 0)), ('Z', AXIS_COLORS['z'], (0, 0, 1))):
            sx = sum(axis[i] * right[i] for i in range(3))
            sy = sum(axis[i] * up[i] for i in range(3))
            ends.append((sum(axis[i] * toward[i] for i in range(3)), label, color, QPointF(sx * 22, -sy * 22)))
        for _, label, color, end in sorted(ends, key=lambda e: e[0]):
            painter.setPen(QPen(QColor(color), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(origin, origin + end)
            painter.drawText(QRectF(origin.x() + end.x() * 1.32 - 8, origin.y() + end.y() * 1.32 - 8, 16, 16), Qt.AlignmentFlag.AlignCenter, label)

    # ---- the mouse ----
    def mousePressEvent(self, event):
        self.setFocus()
        point = event.position()
        if event.button() in (Qt.MouseButton.MiddleButton, Qt.MouseButton.RightButton) or event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self._drag = {'kind': 'pan', 'start': point, 'pan': QPointF(self.pan)}
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self.pick_lines:
            self._drag = {'kind': 'orbit', 'start': point, 'view': (self.azimuth, self.elevation), 'picking': True}
            return
        if self.editable:
            self._layout_handles()
            handle = self._handle_at(point)
            if handle:
                self._drag = {'kind': handle['kind'], 'handle': handle, 'start': point, 'id': self.selected_id, 'delta': 0.0, 'moved': False}
                if handle['kind'] == 'turn':
                    self._drag['from'] = self.on_plane(point) or handle['centre']
                self._hot = handle
                return
            part = self.hit_part(point)
            if part:
                if part != self.selected_id:
                    self.selected_id = part
                    self.selected.emit(part)
                mesh = next(m for m in self.meshes if m.solid_id == part)
                ground = mesh.bounds()[2][0]
                self._drag = {'kind': 'slide', 'start': point, 'id': part, 'ground': ground, 'from': self.on_plane(point, ground),
                              'mesh': mesh, 'moved': False, 'offset': (0, 0)}
                self.update()
                return
        self._drag = {'kind': 'orbit', 'start': point, 'view': (self.azimuth, self.elevation), 'click': True}

    def mouseMoveEvent(self, event):
        point = event.position()
        if self._drag and not event.buttons():
            self.mouseReleaseEvent(event)     # The button came up somewhere we could not see it.
            return
        drag = self._drag
        if drag is None:
            if self.editable:
                hot = self._handle_at(point)
                if hot is not self._hot:
                    self._hot = hot
                    self.setCursor(Qt.CursorShape.SizeAllCursor if hot else Qt.CursorShape.ArrowCursor)
                    self.update()
            return
        delta = point - drag['start']
        kind = drag['kind']
        if kind == 'pan':
            self.pan = drag['pan'] + delta
        elif kind == 'orbit':
            self.azimuth = drag['view'][0] + delta.x() * .5
            self.elevation = max(-85, min(89.9, drag['view'][1] + delta.y() * .5))
        elif kind == 'slide':
            spot = self.on_plane(point, drag['ground'])
            if spot and drag['from'] and delta.manhattanLength() > 3:
                drag['moved'] = True
                free = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
                low = drag['mesh'].bounds()
                drag['offset'] = tuple(_snap(spot[i] - drag['from'][i], low[i][0], free) for i in range(2))
                drag['lift'] = 0 if free else self._rest_height(drag['mesh'], drag['offset'])
                self._show_offset(drag['mesh'], (*drag['offset'], drag['lift']))
        elif kind in ('move', 'size'):
            step = drag['handle']['per_mm']
            length = step.x() ** 2 + step.y() ** 2
            if length > 1e-9:
                raw = (delta.x() * step.x() + delta.y() * step.y()) / length
                coarse = kind == 'move' and not event.modifiers() & Qt.KeyboardModifier.AltModifier
                drag['delta'] = float(round(raw / SNAP) * SNAP if coarse else round(raw))
                drag['moved'] = drag['delta'] != 0
                if kind == 'move':
                    axis = AXIS_VECTORS[drag['handle']['axis']]
                    mesh = drag.setdefault('mesh', next(m for m in self.meshes if m.solid_id == drag['id']))
                    self._show_offset(mesh, tuple(a * drag['delta'] for a in axis))
                else:
                    self.part_sizing.emit(drag['id'], drag['handle']['axis'], drag['delta'], False)
        elif kind == 'turn':
            centre = drag['handle']['centre']
            spot = self.on_plane(point)
            if spot:
                start = math.atan2(drag['from'][1] - centre[1], drag['from'][0] - centre[0])
                now = math.atan2(spot[1] - centre[1], spot[0] - centre[0])
                turned = (math.degrees(now - start) + 180) % 360 - 180
                drag['delta'] = float(round(turned / 15) * 15)
                drag['moved'] = drag['delta'] != 0
        self.update()

    def _rest_height(self, mesh, offset):
        """A part resting on the floor or on another part sits on top of whatever is under it after a drag."""
        (x0, x1), (y0, y1), (z0, _z1) = mesh.bounds()
        others = [m.bounds() for m in self.meshes if m.solid_id != mesh.solid_id and m.solid_id != GROUND]
        resting = abs(z0) < .5 or any(abs(z0 - b[2][1]) < .5 for b in others)
        if not resting:
            return 0
        x0, x1, y0, y1 = x0 + offset[0], x1 + offset[0], y0 + offset[1], y1 + offset[1]
        under = [b[2][1] for b in others if b[0][0] < x1 and x0 < b[0][1] and b[1][0] < y1 and y0 < b[1][1]]
        return round(max(under, default=0.0) - z0, 3)

    def _show_offset(self, mesh, offset):
        """While dragging only the picture moves; the project changes once, on release."""
        moved = Mesh([(v[0] + offset[0], v[1] + offset[1], v[2] + offset[2]) for v in mesh.vertices], mesh.triangles, mesh.color, mesh.solid_id)
        self.meshes = [moved if m.solid_id == mesh.solid_id else m for m in self.meshes]

    def mouseReleaseEvent(self, event):
        drag, self._drag = self._drag, None
        self._hot = None
        if drag is None:
            return
        point = event.position()
        kind = drag['kind']
        if kind == 'orbit' and (point - drag['start']).manhattanLength() < 5:
            if drag.get('picking'):
                edge = self._edge_at(point)
                if edge is not None:
                    self.picked ^= {edge}
                    self.pick_changed.emit()
            elif drag.get('click'):
                part = self.hit_part(point)
                if part or self.editable:
                    self.selected_id = part
                    self.selected.emit(part)
        elif kind == 'slide' and drag['moved']:
            self.part_moved.emit(drag['id'], [*drag['offset'], drag.get('lift', 0)])
        elif kind == 'move' and drag['moved']:
            axis = AXIS_VECTORS[drag['handle']['axis']]
            self.part_moved.emit(drag['id'], [a * drag['delta'] for a in axis])
        elif kind == 'size' and drag['moved']:
            self.part_sizing.emit(drag['id'], drag['handle']['axis'], drag['delta'], True)
        elif kind == 'turn' and drag['moved']:
            self.part_turned.emit(drag['id'], drag['delta'])
        self.update()

    def wheelEvent(self, event):
        self.zoom = max(.1, min(20, self.zoom * (1.12 if event.angleDelta().y() > 0 else 1 / 1.12)))
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Home:
            self.fit()
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.editable:
            self.delete_pressed.emit()
        elif event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.azimuth += 10 if event.key() == Qt.Key.Key_Right else -10 if event.key() == Qt.Key.Key_Left else 0
            self.elevation = max(-85, min(89.9, self.elevation + (10 if event.key() == Qt.Key.Key_Up else -10 if event.key() == Qt.Key.Key_Down else 0)))
            self.update()
        else:
            super().keyPressEvent(event)


class SoftViewport(Orbit, QWidget):
    """Painted with a depth sort. Used only when there is no OpenGL."""
    perspective = False

    def __init__(self, parent=None, compact=False):
        super().__init__(parent)
        self.setup(compact)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.place_tools()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = self.palette_colors
        painter.fillRect(self.rect(), QColor(p.get('stage_bg', p['bg'])))
        items, ground = [], []
        selected = QColor(p.get('accent', '#d97757'))
        right, up, toward = self._basis()
        limit = 2 ** round(math.log2(max(1, self.radius / 5)))
        scale = self._scale()
        cx, cy = self.width() / 2 + self.pan.x(), self.height() / 2 + self.pan.y()
        c0, c1, c2 = self.center
        for mesh in self.meshes:
            into = ground if mesh.solid_id == GROUND else items
            shape = _topology(mesh, limit)
            points = _welded_points(mesh, shape)
            screen, depths = [], []
            for x, y, z in points:
                x, y, z = x - c0, y - c1, z - c2
                screen.append(QPointF(cx + (x * right[0] + y * right[1]) * scale, cy - (x * up[0] + y * up[1] + z * up[2]) * scale))
                depths.append(x * toward[0] + y * toward[1] + z * toward[2])
            chosen = mesh.solid_id == self.selected_id
            base = QColor(mesh.color)
            if chosen:
                base = QColor.fromRgbF(*(base.getRgbF()[i] * .72 + selected.getRgbF()[i] * .28 for i in range(3)))
            red, green, blue = base.redF(), base.greenF(), base.blueF()
            normals, front = [], []
            for a, b, c in shape.faces:
                n = _normal(points[a], points[b], points[c])
                normals.append(n)
                front.append(n is not None and n[0] * toward[0] + n[1] * toward[1] + n[2] * toward[2] > 0)
            # A mesh with inside-out faces would vanish if hidden faces were dropped.
            flip = not any(front) if shape.faces else False
            for index, (a, b, c) in enumerate(shape.faces):
                n = normals[index]
                if n is None or (not front[index] and not flip):
                    continue
                nr = n[0] * right[0] + n[1] * right[1]
                nu = n[0] * up[0] + n[1] * up[1] + n[2] * up[2]
                nt = n[0] * toward[0] + n[1] * toward[1] + n[2] * toward[2]
                light = .60 + .46 * max(0, nr * LIGHT[0] + nu * LIGHT[1] + nt * LIGHT[2]) + .05 * max(0, nu)
                color = QColor.fromRgbF(min(1, red * light), min(1, green * light), min(1, blue * light))
                into.append(((depths[a] + depths[b] + depths[c]) / 3, 0, QPolygonF([screen[a], screen[b], screen[c]]), color))
            line = selected if chosen else QColor(base.darker(175))
            for u, v, on in shape.edges:
                one = normals[on[0]]
                if len(on) == 1:
                    draw = one is not None and (front[on[0]] or flip)
                else:
                    two = normals[on[1]]
                    if one is None or two is None:
                        continue
                    crease = one[0] * two[0] + one[1] * two[1] + one[2] * two[2] < CREASE
                    draw = (crease and (front[on[0]] or front[on[1]])) or front[on[0]] != front[on[1]]
                if draw:
                    into.append(((depths[u] + depths[v]) / 2 + 1e-3, 1, screen[u], screen[v], line, 1.6 if chosen else 1.0))
        self._paint_items(painter, ground)
        self._grid(painter, p)
        if self.elevation > 0:
            self._shadows(painter)
        self._paint_items(painter, items)
        self._paint_overlay(painter)
        painter.end()

    def _paint_items(self, painter, items):
        for item in sorted(items, key=lambda item: item[0]):
            if item[1] == 0:
                painter.setBrush(item[3])
                painter.setPen(QPen(item[3], .7))
                painter.drawPolygon(item[2])
            else:
                painter.setPen(QPen(item[4], item[5]))
                painter.drawLine(item[2], item[3])

    def _grid(self, painter, p):
        grid = QColor(p.get('stage_grid', p['border']))
        if self.floor:
            x0, y0, x1, y1, step = self.floor
            for i in range(int((x1 - x0) / step) + 1):
                painter.setPen(QPen(grid, 1))
                painter.drawLine(self.project((x0 + i * step, y0, 0))[0], self.project((x0 + i * step, y1, 0))[0])
            for i in range(int((y1 - y0) / step) + 1):
                painter.drawLine(self.project((x0, y0 + i * step, 0))[0], self.project((x1, y0 + i * step, 0))[0])
            return
        step = 10 ** math.floor(math.log10(max(self.radius, 10))) / 5
        extent = step * 10
        for i in range(-10, 11):
            painter.setPen(QPen(grid, 1.3 if i % 5 == 0 else .8))
            for a, b in (((i * step, -extent, 0), (i * step, extent, 0)), ((-extent, i * step, 0), (extent, i * step, 0))):
                painter.drawLine(self.project(a)[0], self.project(b)[0])

    def _shadows(self, painter):
        """Parts rest on the grid: a soft shadow on the ground under each one."""
        origin = self.project((0, 0, 0))[0]
        ex, ey = self.project((1, 0, 0))[0] - origin, self.project((0, 1, 0))[0] - origin
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setTransform(QTransform(ex.x(), ex.y(), ey.x(), ey.y(), origin.x(), origin.y()), True)
        for mesh in self.meshes:
            if mesh.solid_id == GROUND:
                continue
            low, high = mesh.bounds()[0], mesh.bounds()[1]
            cx, cy = (low[0] + low[1]) / 2, (high[0] + high[1]) / 2
            radius = max(low[1] - low[0], high[1] - high[0]) * .78 + 1
            gradient = QRadialGradient(QPointF(cx, cy), radius)
            shade = QColor(0, 0, 0)
            shade.setAlphaF(.17)
            gradient.setColorAt(0, shade)
            gradient.setColorAt(.55, alpha(shade, .10))
            gradient.setColorAt(1, alpha(shade, 0))
            painter.setBrush(QBrush(gradient))
            painter.drawEllipse(QPointF(cx, cy), radius, radius)
        painter.restore()


VERTEX = """
#version 120
attribute vec3 position;
attribute vec3 normal;
uniform mat4 camera;
uniform float flatten;
uniform float ground;
varying vec3 v_normal;
void main() {
    vec3 p = position;
    if (flatten > 0.5) {
        p.xy += vec2(0.22, -0.18) * (p.z - ground);
        p.z = ground + 0.05;
    }
    v_normal = normal;
    gl_Position = camera * vec4(p, 1.0);
}
"""
FRAGMENT = """
#version 120
uniform vec3 tint;
uniform float opacity;
uniform float lit;
uniform vec3 view_right;
uniform vec3 view_up;
uniform vec3 view_toward;
varying vec3 v_normal;
void main() {
    if (lit < 0.5) { gl_FragColor = vec4(tint, opacity); return; }
    vec3 n = normalize(v_normal);
    vec3 key = normalize(-0.38 * view_right + 0.62 * view_up + 0.70 * view_toward);
    vec3 fill = normalize(0.60 * view_right + 0.10 * view_up + 0.60 * view_toward);
    float sky = 0.5 + 0.5 * n.z;
    float light = 0.46 + 0.14 * sky + 0.46 * max(dot(n, key), 0.0) + 0.14 * max(dot(n, fill), 0.0);
    vec3 half_way = normalize(key + view_toward);
    float shine = pow(max(dot(n, half_way), 0.0), 40.0) * 0.14;
    gl_FragColor = vec4(tint * light + vec3(shine), opacity);
}
"""
GL_FLOAT, GL_TRIANGLES, GL_LINES = 0x1406, 4, 1
GL_DEPTH_TEST, GL_BLEND, GL_MULTISAMPLE, GL_POLYGON_OFFSET_FILL = 0x0B71, 0x0BE2, 0x809D, 0x8037
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT = 0x4000, 0x0100
GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_LEQUAL = 0x0302, 0x0303, 0x0203
GL_STENCIL_TEST, GL_STENCIL_BUFFER_BIT, GL_EQUAL, GL_KEEP, GL_INCR = 0x0B90, 0x0400, 0x0202, 0x1E00, 0x1E02


def _gl_functions(context):
    from PyQt6.QtOpenGL import QOpenGLVersionFunctionsFactory, QOpenGLVersionProfile
    profile = QOpenGLVersionProfile()
    profile.setVersion(2, 1)
    return QOpenGLVersionFunctionsFactory.get(profile, context)


_gl_state = None


def gl_ready():
    """True only where a real OpenGL 2.1 context can be made. Checked once, safely."""
    global _gl_state
    if _gl_state is None:
        _gl_state = False
        if os.environ.get('SPARKY_SOFTWARE_3D') != '1' and QGuiApplication.platformName() not in ('offscreen', 'minimal', 'vnc'):
            try:
                context = QOpenGLContext()
                surface = QOffscreenSurface()
                surface.create()
                if context.create() and context.makeCurrent(surface):
                    _gl_state = _gl_functions(context) is not None
                    context.doneCurrent()
            except (ImportError, RuntimeError, AttributeError):
                _gl_state = False
    return _gl_state


def _gl_viewport_class():
    from PyQt6.QtOpenGL import QOpenGLBuffer, QOpenGLShader, QOpenGLShaderProgram
    from PyQt6.QtOpenGLWidgets import QOpenGLWidget

    class GLViewport(Orbit, QOpenGLWidget):
        perspective = True

        def __init__(self, parent=None, compact=False):
            super().__init__(parent)
            surface = QSurfaceFormat()
            surface.setDepthBufferSize(24)
            surface.setStencilBufferSize(8)
            surface.setSamples(4)
            self.setFormat(surface)
            self.setup(compact)
            self.gl = None
            self.program = None
            self.buffers = {}
            self.grid_buffer = None
            self.grid_key = None

        def resizeGL(self, _width, _height):
            self.place_tools()

        def initializeGL(self):
            self.gl = _gl_functions(self.context())
            self.program = QOpenGLShaderProgram(self)
            self.program.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, VERTEX.strip())
            self.program.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, FRAGMENT.strip())
            self.program.bindAttributeLocation('position', 0)
            self.program.bindAttributeLocation('normal', 1)
            self.program.link()

        def _upload(self, data):
            buffer = QOpenGLBuffer(QOpenGLBuffer.Type.VertexBuffer)
            buffer.create()
            buffer.bind()
            buffer.allocate(data.tobytes(), len(data) * 4)
            buffer.release()
            return buffer

        def _sync(self):
            wanted = {}
            for mesh in self.meshes:
                key = id(mesh.vertices)
                found = self.buffers.pop(key, None)
                if found is None:
                    faces, lines = gl_arrays(mesh)
                    found = (mesh.vertices, self._upload(faces), len(faces) // 6, self._upload(lines) if len(lines) else None, len(lines) // 3)
                wanted[key] = found
            for _owner, faces, _count, lines, _lines in self.buffers.values():
                faces.destroy()
                if lines is not None:
                    lines.destroy()
            self.buffers = wanted

        def _camera(self):
            right, up, toward = self._basis()
            scale = self._scale()
            width, height = max(1, self.width()), max(1, self.height())
            c = self.center
            distance = self._distance()
            sx, sy = 2 * scale / width, 2 * scale / height
            px, py = 2 * self.pan.x() / width, -2 * self.pan.y() / height
            shift = [-sum(c[i] * v[i] for i in range(3)) for v in (right, up, toward)]
            if distance:
                near, far = max(1.0, distance * .05), distance + self.radius * 14
                ratio = (far + near) / (far - near)
                offset = 2 * far * near / (far - near)
                w = [-toward[i] / distance for i in range(3)] + [(distance - shift[2]) / distance * 1 - 0]
                w[3] = 1 - shift[2] / distance
                z = [(-toward[i] * ratio) / distance for i in range(3)] + [((distance - shift[2]) * ratio - offset) / distance]
            else:
                depth = self.radius * 20
                w = [0, 0, 0, 1]
                z = [-toward[i] / depth for i in range(3)] + [-shift[2] / depth]
            rows = [[right[i] * sx + px * w[i] for i in range(3)] + [shift[0] * sx + px * w[3]],
                    [up[i] * sy + py * w[i] for i in range(3)] + [shift[1] * sy + py * w[3]], z, w]
            return QMatrix4x4(*[v for row in rows for v in row])

        def _grid_lines(self):
            if self.floor:
                x0, y0, x1, y1, step = self.floor
            else:
                step = 10 ** math.floor(math.log10(max(self.radius, 10))) / 5
                span = step * 10
                x0, y0, x1, y1 = -span, -span, span, span
            key = (x0, y0, x1, y1, step)
            if key != self.grid_key:
                if self.grid_buffer is not None:
                    self.grid_buffer[0].destroy()
                    self.grid_buffer[1].destroy()
                major, minor = array('f'), array('f')
                for i in range(int(round((x1 - x0) / step)) + 1):
                    x = x0 + i * step
                    (major if abs(x / step) % 5 < 1e-6 else minor).extend((x, y0, 0, 0, 0, 1, x, y1, 0, 0, 0, 1))
                for i in range(int(round((y1 - y0) / step)) + 1):
                    y = y0 + i * step
                    (major if abs(y / step) % 5 < 1e-6 else minor).extend((x0, y, 0, 0, 0, 1, x1, y, 0, 0, 0, 1))
                self.grid_buffer = (self._upload(major), self._upload(minor), len(major) // 6, len(minor) // 6)
                self.grid_key = key
            return self.grid_buffer

        def _bind(self, buffer, stride=24):
            buffer.bind()
            self.program.enableAttributeArray(0)
            self.program.setAttributeBuffer(0, GL_FLOAT, 0, 3, stride)
            if stride == 24:
                self.program.enableAttributeArray(1)
                self.program.setAttributeBuffer(1, GL_FLOAT, 12, 3, stride)
            else:
                self.program.disableAttributeArray(1)

        def _tint(self, color, opacity=1.0, lit=0.0):
            c = QColor(color)
            self.program.setUniformValue('tint', QVector3D(c.redF(), c.greenF(), c.blueF()))
            self.program.setUniformValue('opacity', float(opacity))
            self.program.setUniformValue('lit', float(lit))

        def paintGL(self):
            gl, program = self.gl, self.program
            p = self.palette_colors
            back = QColor(p.get('stage_bg', p['bg']))
            gl.glClearColor(back.redF(), back.greenF(), back.blueF(), 1)
            gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
            gl.glEnable(GL_DEPTH_TEST)
            gl.glDepthFunc(GL_LEQUAL)
            gl.glEnable(GL_MULTISAMPLE)
            gl.glEnable(GL_BLEND)
            gl.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
            self._sync()
            program.bind()
            right, up, toward = self._basis()
            program.setUniformValue('camera', self._camera())
            program.setUniformValue('view_right', QVector3D(*right))
            program.setUniformValue('view_up', QVector3D(*up))
            program.setUniformValue('view_toward', QVector3D(*toward))
            program.setUniformValue('flatten', 0.0)
            program.setUniformValue('ground', 0.0)
            drawn = [(mesh, self.buffers[id(mesh.vertices)]) for mesh in self.meshes]
            standing = [item for item in drawn if item[0].solid_id != GROUND]
            for mesh, (_owner, faces, count, _lines, _line_count) in drawn:
                if mesh.solid_id == GROUND:
                    self._tint(QColor(mesh.color), 1.0, 1.0)
                    self._bind(faces)
                    gl.glDrawArrays(GL_TRIANGLES, 0, count)
            major, minor, major_count, minor_count = self._grid_lines()
            grid = p.get('stage_grid', p['border'])
            gl.glDisable(GL_DEPTH_TEST)
            self._tint(grid)
            self._bind(minor)
            gl.glDrawArrays(GL_LINES, 0, minor_count)
            self._tint(QColor(grid).darker(112))
            self._bind(major)
            gl.glDrawArrays(GL_LINES, 0, major_count)
            gl.glEnable(GL_DEPTH_TEST)
            if self.elevation > 0:
                # Each pixel of shadow is darkened once, however many triangles land on it.
                program.setUniformValue('flatten', 1.0)
                gl.glDisable(GL_DEPTH_TEST)
                gl.glClearStencil(0)
                gl.glClear(GL_STENCIL_BUFFER_BIT)
                gl.glEnable(GL_STENCIL_TEST)
                gl.glStencilFunc(GL_EQUAL, 0, 255)
                gl.glStencilOp(GL_KEEP, GL_KEEP, GL_INCR)
                self._tint('#1a1612', .15)
                for _mesh, (_owner, faces, count, _lines, _line_count) in standing:
                    self._bind(faces)
                    gl.glDrawArrays(GL_TRIANGLES, 0, count)
                gl.glDisable(GL_STENCIL_TEST)
                gl.glEnable(GL_DEPTH_TEST)
                program.setUniformValue('flatten', 0.0)
            accent = QColor(p.get('accent', '#d97757'))
            gl.glEnable(GL_POLYGON_OFFSET_FILL)
            gl.glPolygonOffset(1.0, 1.0)
            for mesh, (_owner, faces, count, _lines, _line_count) in standing:
                base = QColor(mesh.color)
                if mesh.solid_id == self.selected_id:
                    base = base.lighter(112)
                self._tint(base, 1.0, 1.0)
                self._bind(faces)
                gl.glDrawArrays(GL_TRIANGLES, 0, count)
            gl.glDisable(GL_POLYGON_OFFSET_FILL)
            for mesh, (_owner, _faces, _count, lines, line_count) in standing:
                if lines is not None:
                    chosen = mesh.solid_id == self.selected_id
                    self._tint(accent if chosen else QColor(mesh.color).darker(170), 1.0 if chosen else .55)
                    self._bind(lines, 12)
                    gl.glDrawArrays(GL_LINES, 0, line_count)
            program.disableAttributeArray(0)
            program.disableAttributeArray(1)
            QOpenGLBuffer.release(QOpenGLBuffer.Type.VertexBuffer)
            program.release()
            gl.glDisable(GL_DEPTH_TEST)
            gl.glDisable(GL_BLEND)
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._paint_overlay(painter)
            painter.end()

    return GLViewport


_GL_CLASS = None


def OrbitViewport(parent=None, compact=False):
    """The best 3D view this computer can run."""
    global _GL_CLASS
    if gl_ready():
        if _GL_CLASS is None:
            _GL_CLASS = _gl_viewport_class()
        return _GL_CLASS(parent, compact)
    return SoftViewport(parent, compact)
