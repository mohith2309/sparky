"""Native Qt 3D viewport and interactive circuit board, no browser engine."""
from collections import OrderedDict
import math

from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient, QTransform)
from PyQt6.QtWidgets import QHBoxLayout, QToolButton, QToolTip, QWidget

from .circuits import pins_for
from .icons import icon
from .widgets import alpha, code_font, ink_on, ui_font

LIGHT = (-.38, .55, .74)           # the key light, in view space: right, up, toward the viewer
CREASE = math.cos(math.radians(28))
MAX_SPLIT_TRIANGLES = 6000
MAX_EDGE_TRIANGLES = 30000
VIEWS = {'home': (-35, 25), 'top': (0, 89.9), 'front': (0, 0), 'side': (-90, 0)}


class _Topology:
    """How a mesh is welded, split for sorting and which edges are worth drawing.
    Moving parts keep their triangle list, so every frame shares one of these."""
    __slots__ = ('triangles', 'keep', 'parents', 'faces', 'edges', 'bytes')

    def __init__(self, triangles):
        self.triangles = triangles      # holding a reference keeps the cache key valid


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
    # Long thin triangles sort badly when parts overlap, so split them on their longest edge.
    if len(faces) <= MAX_SPLIT_TRIANGLES:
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
    while len(_topologies) > 96:
        _topologies.popitem(last=False)
    return shape


class OrbitViewport(QWidget):
    selected = pyqtSignal(str)
    pick_changed = pyqtSignal()

    def __init__(self, parent=None, compact=False):
        super().__init__(parent)
        self.compact = compact
        self.setMinimumSize(*((100, 100) if compact else (300, 260)))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName('3D model viewport. Drag to orbit, Shift-drag to pan, scroll to zoom; Home fits the model.')
        self.meshes = []
        self.azimuth, self.elevation, self.zoom = VIEWS['home'][0], VIEWS['home'][1], 1
        self.center = [0, 0, 0]
        self.radius = 100
        self.pan = QPointF(0, 0)
        self.selected_id = ''
        self.overlay_lines = []        # (start, end, colour): hinge axes and the like, in model space
        self.pick_lines, self.picked = [], set()   # edges offered for picking: (midpoint, polyline)
        self.empty_text = 'Your next idea starts here' if compact else 'Add a part to start your model'
        self.empty_image = None
        self.reduced_motion = False
        self.palette_colors = {'bg': '#fffefb', 'text': '#141413', 'border': '#e2ded2', 'muted': '#6f6d66', 'accent': '#d97757'}
        self._drag = None
        self._faces = []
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
            for name, glyph, tip in [('home', 'view_home', 'Fit the model (Home)'), ('top', 'view_top', 'Look from above'),
                                     ('front', 'view_front', 'Look from the front'), ('side', 'view_side', 'Look from the side')]:
                tool = QToolButton()
                tool.setObjectName('MakerViewTool')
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
            tool.setIcon(icon(glyph, palette['muted'], 18))
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self.compact:
            self.tool_row.adjustSize()
            self.tool_row.move(self.width() - self.tool_row.width() - 10, 10)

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
        if points:
            low = [min(v[i] for v in points) for i in range(3)]
            high = [max(v[i] for v in points) for i in range(3)]
            self.center = [(a + b) / 2 for a, b in zip(low, high)]
            self.radius = max(10, max(b - a for a, b in zip(low, high)))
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

    def project(self, point):
        x, y, z = [point[i] - self.center[i] for i in range(3)]
        az, el = math.radians(self.azimuth), math.radians(self.elevation)
        x, y = x * math.cos(az) - y * math.sin(az), x * math.sin(az) + y * math.cos(az)
        vertical, depth = z * math.cos(el) - y * math.sin(el), z * math.sin(el) + y * math.cos(el)
        scale = self._scale()
        return QPointF(self.width() / 2 + self.pan.x() + x * scale, self.height() / 2 + self.pan.y() - vertical * scale), depth

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = self.palette_colors
        painter.fillRect(self.rect(), QColor(p.get('stage_bg', p['bg'])))
        self._grid(painter, p)
        if self.elevation > 0:
            self._shadows(painter)
        items = []
        selected = QColor(p.get('accent', '#d97757'))
        ink = QColor(p.get('text', '#141413'))
        az, el = math.radians(self.azimuth), math.radians(self.elevation)
        ca, sa, ce, se = math.cos(az), math.sin(az), math.cos(el), math.sin(el)
        toward = (sa * ce, ca * ce, se)
        right = (ca, -sa, 0)
        up = (-sa * se, -ca * se, ce)
        limit = 2 ** round(math.log2(max(1, self.radius / 5)))
        scale = self._scale()
        cx, cy = self.width() / 2 + self.pan.x(), self.height() / 2 + self.pan.y()
        c0, c1, c2 = self.center
        for mesh in self.meshes:
            shape = _topology(mesh, limit)
            points = [mesh.vertices[i] for i in shape.keep]
            for a, b in shape.parents:
                pa, pb = points[a], points[b]
                points.append(((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2, (pa[2] + pb[2]) / 2))
            screen, depths = [], []
            for x, y, z in points:
                x, y, z = x - c0, y - c1, z - c2
                rx, ry = x * ca - y * sa, x * sa + y * ca
                screen.append(QPointF(cx + rx * scale, cy - (z * ce - ry * se) * scale))
                depths.append(z * se + ry * ce)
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
                items.append(((depths[a] + depths[b] + depths[c]) / 3, 0, QPolygonF([screen[a], screen[b], screen[c]]), color, mesh.solid_id))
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
                    items.append(((depths[u] + depths[v]) / 2 + 1e-3, 1, screen[u], screen[v], line, 1.6 if chosen else 1.0))
        self._faces = []
        items.sort(key=lambda item: item[0])
        for item in items:
            if item[1] == 0:
                _, _, polygon, color, solid_id = item
                painter.setBrush(color)
                painter.setPen(QPen(color, .7))
                painter.drawPolygon(polygon)
                self._faces.append((item[0], polygon, color, solid_id))
            else:
                painter.setPen(QPen(item[4], item[5]))
                painter.drawLine(item[2], item[3])
        for index, (_middle, line) in enumerate(self.pick_lines):
            chosen = index in self.picked
            painter.setPen(QPen(selected if chosen else QColor(p.get('focus', '#3f7fbf')), 3.4 if chosen else 1.6))
            painter.drawPolyline(QPolygonF([self.project(spot)[0] for spot in line]))
        for start, end, color in self.overlay_lines:
            painter.setPen(QPen(QColor(color), 2.2, Qt.PenStyle.DashLine))
            a, b = self.project(start)[0], self.project(end)[0]
            painter.drawLine(a, b)
            painter.setBrush(QColor(color))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse((a + b) / 2, 4, 4)
        if not self.compact:
            self._gizmo(painter, ca, sa, ce, se, p)
        if not self.meshes:
            self._empty(painter, p)
        painter.end()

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

    def _grid(self, painter, p):
        grid = QColor(p.get('stage_grid', p['border']))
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

    def _gizmo(self, painter, ca, sa, ce, se, p):
        origin = QPointF(38, self.height() - 38)
        painter.setFont(ui_font(10, QFont.Weight.Bold))
        ends = []
        for label, color, (x, y, z) in (('X', '#d9534f', (1, 0, 0)), ('Y', '#5a9e4b', (0, 1, 0)), ('Z', '#4a7fd0', (0, 0, 1))):
            rx, ry = x * ca - y * sa, x * sa + y * ca
            ends.append((z * se + ry * ce, label, color, QPointF(rx * 22, -(z * ce - ry * se) * 22)))
        for _, label, color, end in sorted(ends, key=lambda e: e[0]):
            painter.setPen(QPen(QColor(color), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(origin, origin + end)
            painter.drawText(QRectF(origin.x() + end.x() * 1.32 - 8, origin.y() + end.y() * 1.32 - 8, 16, 16), Qt.AlignmentFlag.AlignCenter, label)

    def mousePressEvent(self, event):
        if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton, Qt.MouseButton.RightButton):
            panning = event.button() != Qt.MouseButton.LeftButton or bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self._drag = (event.position(), self.azimuth, self.elevation, QPointF(self.pan), panning)
            self.setFocus()

    def mouseMoveEvent(self, event):
        if self._drag:
            delta = event.position() - self._drag[0]
            if self._drag[4]:
                self.pan = self._drag[3] + delta
            else:
                self.azimuth = self._drag[1] + delta.x() * .5
                self.elevation = max(-85, min(89.9, self._drag[2] + delta.y() * .5))
            self.update()

    def mouseReleaseEvent(self, event):
        if self._drag and self.pick_lines and (event.position() - self._drag[0]).manhattanLength() < 5:
            edge = self._edge_at(event.position())
            if edge is not None:
                self.picked ^= {edge}
                self.pick_changed.emit()
        elif self._drag and not self._drag[4] and (event.position() - self._drag[0]).manhattanLength() < 5:
            for _, polygon, _, solid_id in reversed(self._faces):
                if polygon.containsPoint(event.position(), Qt.FillRule.OddEvenFill):
                    self.selected_id = solid_id
                    self.selected.emit(solid_id)
                    break
        self._drag = None
        self.update()

    def wheelEvent(self, event):
        self.zoom = max(.1, min(20, self.zoom * (1.15 if event.angleDelta().y() > 0 else 1 / 1.15)))
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Home:
            self.fit()
        elif event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            self.azimuth += 10 if event.key() == Qt.Key.Key_Right else -10 if event.key() == Qt.Key.Key_Left else 0
            self.elevation = max(-85, min(89.9, self.elevation + (10 if event.key() == Qt.Key.Key_Up else -10 if event.key() == Qt.Key.Key_Down else 0)))
            self.update()
        else:
            super().keyPressEvent(event)


BODY = {'uno': ('#0e7c7b', '#fffefb'), 'motor_driver': ('#9c3f3a', '#fffefb'), 'servo': ('#3f6fa8', '#fffefb'), 'motor': ('#5b6470', '#fffefb'),
        'distance_sensor': ('#2d6ea3', '#fffefb'), 'temperature_sensor': ('#2f3a44', '#fffefb')}
WIDTH = 130


def part_height(component):
    pins = pins_for(component)
    return max(70, math.ceil(len(pins) / 2) * 20 + 35)


def pin_position(component, index, count):
    x, y = component['position']
    half = math.ceil(count / 2)
    side = index >= half
    row = index - (half if side else 0)
    return QPointF(x + WIDTH if side else x, y + 40 + row * 20), side


class CircuitCanvas(QWidget):
    wire_requested = pyqtSignal(dict, dict)
    component_moved = pyqtSignal(str, list)
    component_selected = pyqtSignal(str)
    wire_selected = pyqtSignal(str)
    delete_pressed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(320, 300)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName('Circuit wiring board. Drag from pin to pin to wire. The panel beside it lists every part, pin and wire.')
        self.circuit = {'components': [], 'wires': []}
        self.result = None
        self.colors = {'bg': '#fffefb', 'text': '#141413', 'border': '#e2ded2', 'muted': '#6f6d66', 'surface': '#f3f1ea', 'accent': '#d97757', 'stage_grid': '#ece8dd', 'focus': '#3f7fbf', 'danger': '#c4432b', 'sun': '#c08a1c'}
        self.pending_pin = None
        self.selected_id, self.selected_wire = '', ''
        self.empty_image = None
        self.zoom, self.offset, self._fit_key = 1.0, QPointF(0, 0), None
        self._pins, self._boxes, self._wires = {}, {}, []
        self._drag = self._pan = None
        self._cursor = None
        self._hover_pin = None

    # ---- world and screen ----
    def world(self, point):
        return (point - self.offset) / self.zoom

    def fit_view(self):
        parts = self.circuit['components']
        if not parts:
            self.zoom, self.offset = 1.0, QPointF(0, 0)
            self.update()
            return
        left = min(c['position'][0] for c in parts) - 46
        top = min(c['position'][1] for c in parts) - 16
        right = max(c['position'][0] + WIDTH for c in parts) + 46
        bottom = max(c['position'][1] + part_height(c) for c in parts) + 26
        self.zoom = max(.35, min(1.25, min(self.width() / (right - left), self.height() / (bottom - top))))
        self.offset = QPointF((self.width() - (right - left) * self.zoom) / 2 - left * self.zoom,
                              (self.height() - (bottom - top) * self.zoom) / 2 - top * self.zoom)
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_view()

    def set_circuit(self, circuit, fit=False):
        self.circuit = circuit
        if fit:
            self.fit_view()
        self.update()

    # ---- drawing ----
    def _layout(self):
        self._pins, self._boxes = {}, {}
        for c in self.circuit['components']:
            pins = pins_for(c)
            self._boxes[c['id']] = QRectF(c['position'][0], c['position'][1], WIDTH, part_height(c))
            for i, pin in enumerate(pins):
                self._pins[(c['id'], pin)] = pin_position(c, i, len(pins))

    def _wire_path(self, a, a_right, b, b_right):
        reach = max(34, min(110, abs(b.x() - a.x()) * .5))
        path = QPainterPath(a)
        path.cubicTo(QPointF(a.x() + (reach if a_right else -reach), a.y()), QPointF(b.x() + (reach if b_right else -reach), b.y()), b)
        return path

    def _net_of(self, point):
        if self.result is None or point is None:
            return set()
        for net in self.result.nets:
            members = {(p['componentId'], p['pin']) for p in net}
            if point in members:
                return members
        return set()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = self.colors
        painter.fillRect(self.rect(), QColor(p.get('stage_bg', p['bg'])))
        step = 20 * self.zoom
        if step >= 8:
            painter.setPen(QPen(QColor(p.get('stage_grid', p['border'])), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            x = self.offset.x() % step
            while x < self.width():
                y = self.offset.y() % step
                while y < self.height():
                    painter.drawPoint(QPointF(x, y))
                    y += step
                x += step
        painter.translate(self.offset)
        painter.scale(self.zoom, self.zoom)
        self._layout()
        self._wires = []
        hover_net = self._net_of(self._hover_pin)
        for wire in self.circuit['wires']:
            start = self._pins.get((wire['from']['componentId'], wire['from']['pin']))
            end = self._pins.get((wire['to']['componentId'], wire['to']['pin']))
            if start is None or end is None:
                continue
            path = self._wire_path(start[0], start[1], end[0], end[1])
            self._wires.append((wire['id'], path))
            hot = wire['id'] == self.selected_wire or (wire['from']['componentId'], wire['from']['pin']) in hover_net
            color = QColor(wire.get('color', p['accent']))
            if hot:
                painter.setPen(QPen(alpha(color, .28), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawPath(path)
            painter.setPen(QPen(color, 3 if hot else 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawPath(path)
        for c in self.circuit['components']:
            self._part(painter, c, hover_net)
        if self.pending_pin is not None and self._cursor is not None:
            start = self._pins.get((self.pending_pin['componentId'], self.pending_pin['pin']))
            if start is not None:
                painter.setPen(QPen(QColor(p['accent']), 2.4, Qt.PenStyle.DashLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(start[0], self._cursor)
        painter.resetTransform()
        if not self.circuit['components']:
            rect = QRectF(self.rect())
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            top = rect.center().y() - 16
            if self.empty_image is not None and not self.empty_image.isNull():
                width = min(rect.width() * .42, 300.0)
                height = width * self.empty_image.height() / self.empty_image.width()
                top = rect.center().y() + height / 2 - 34
                painter.drawPixmap(QRectF(rect.center().x() - width / 2, rect.center().y() - height / 2 - 26, width, height),
                                   self.empty_image, QRectF(self.empty_image.rect()))
            painter.setFont(ui_font(13))
            painter.setPen(QColor(p['muted']))
            painter.drawText(QRectF(rect.left(), top, rect.width(), 32), Qt.AlignmentFlag.AlignCenter, 'Add a board from the parts list to begin')
        painter.end()

    def _part(self, painter, c, hover_net):
        p = self.colors
        box = self._boxes[c['id']]
        state = self.result.components.get(c['id'], {}) if self.result else {}
        fill, ink = BODY.get(c['kind'], (p['surface'], p['text']))
        selected = c['id'] == self.selected_id
        trouble = None
        if self.result:
            for diagnostic in self.result.diagnostics:
                if diagnostic.get('componentId') == c['id'] and diagnostic['severity'] in ('error', 'warning'):
                    if trouble != 'error':
                        trouble = diagnostic['severity']
        if selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(alpha(p['accent'], .22))
            painter.drawRoundedRect(box.adjusted(-5, -5, 5, 5), 13, 13)
        painter.setPen(QPen(QColor(p['accent'] if selected else QColor(fill).darker(125) if c['kind'] in BODY else p['border']), 1.6))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(box, 9, 9)
        painter.setFont(ui_font(12, QFont.Weight.DemiBold))
        painter.setPen(QColor(ink))
        name = QFontMetrics(painter.font()).elidedText(c['name'], Qt.TextElideMode.ElideRight, WIDTH - 22)
        painter.drawText(box.adjusted(10, 6, -10, -box.height() + 28), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        self._glyph(painter, c, box, state, ink)
        painter.setFont(ui_font(9.5, QFont.Weight.Medium))
        for pin in pins_for(c):
            point, right = self._pins[(c['id'], pin)]
            key = (c['id'], pin)
            lit = self.pending_pin == {'componentId': c['id'], 'pin': pin} or key == self._hover_pin
            painter.setPen(QPen(QColor(p['stage_bg'] if 'stage_bg' in p else p['bg']), 1.4))
            painter.setBrush(QColor(p['accent'] if lit else p['focus'] if key in hover_net else QColor(ink).darker(105) if c['kind'] in BODY else p['muted']))
            painter.drawEllipse(point, 6 if lit else 4.6, 6 if lit else 4.6)
            painter.setPen(QColor(ink))
            area = QRectF(point.x() - 50, point.y() - 8, 42, 16) if right else QRectF(point.x() + 8, point.y() - 8, 42, 16)
            painter.drawText(area, (Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter, pin)
        if trouble:
            badge = QPointF(box.right() - 3, box.top() + 3)
            color = QColor(p['danger'] if trouble == 'error' else p['sun'])
            painter.setPen(QPen(QColor(p['stage_bg'] if 'stage_bg' in p else p['bg']), 2))
            painter.setBrush(color)
            painter.drawEllipse(badge, 9, 9)
            painter.setFont(ui_font(12, QFont.Weight.Bold))
            painter.setPen(QColor(ink_on(color.name())))
            painter.drawText(QRectF(badge.x() - 9, badge.y() - 9, 18, 18), Qt.AlignmentFlag.AlignCenter, '!')

    def _glyph(self, painter, c, box, state, ink):
        """A small live picture of what the part is doing right now."""
        p = self.colors
        kind, properties = c['kind'], c['properties']
        centre = QPointF(box.center().x(), box.top() + 42 if box.height() < 100 else box.center().y() + 8)
        label = None
        painter.save()
        if kind in ('led', 'rgb_led'):
            if kind == 'led':
                tones = [('#f2b63c', state.get('lit'))]
            else:
                channels = state.get('channels', {})
                tones = [(hue, channels.get(pin, {}).get('lit')) for pin, hue in (('R', '#e5484d'), ('G', '#46a758'), ('B', '#3e8ed0'))]
            for i, (hue, lit) in enumerate(tones):
                spot = centre + QPointF((i - (len(tones) - 1) / 2) * 15, 0)
                if lit:
                    glow = QRadialGradient(spot, 24)
                    glow.setColorAt(0, alpha(hue, .75))
                    glow.setColorAt(1, alpha(hue, 0))
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QBrush(glow))
                    painter.drawEllipse(spot, 24, 24)
                painter.setPen(QPen(QColor(hue).darker(130), 1.2))
                painter.setBrush(QColor(hue) if lit else alpha(hue, .25))
                painter.drawEllipse(spot, 7.5, 7.5)
            if kind == 'led' and state.get('currentMA'):
                label = f'{state["currentMA"]:.1f} mA'
        elif kind == 'resistor':
            painter.setPen(QPen(QColor(p['muted']), 1.6))
            painter.drawLine(centre + QPointF(-26, 0), centre + QPointF(26, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor('#d8b98a'))
            painter.drawRoundedRect(QRectF(centre.x() - 18, centre.y() - 6, 36, 12), 5, 5)
            for x, hue in ((-10, '#8a4a2a'), (-3, '#c23f3f'), (4, '#2f2f2f'), (11, '#c9a227')):
                painter.setBrush(QColor(hue))
                painter.drawRect(QRectF(centre.x() + x - 1.3, centre.y() - 6, 2.6, 12))
            value = properties.get('resistance', 220)
            label = f'{value / 1000:g} kΩ' if value >= 1000 else f'{value:g} Ω'
        elif kind == 'potentiometer':
            turn = max(0, min(1, properties.get('value', .5)))
            angle = math.radians(225 - 270 * turn)
            painter.setPen(QPen(QColor(p['muted']), 1.4))
            painter.setBrush(QColor(p.get('surface2', p['surface'])))
            painter.drawEllipse(centre, 13, 13)
            painter.setPen(QPen(QColor(p['accent']), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(centre, centre + QPointF(math.cos(angle) * 11, -math.sin(angle) * 11))
        elif kind == 'servo':
            angle = math.radians(180 - state.get('angle', properties.get('angle', 90)))
            painter.setPen(QPen(QColor(ink), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(centre + QPointF(0, 8), centre + QPointF(math.cos(angle) * 20, 8 - math.sin(angle) * 20))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(ink))
            painter.drawEllipse(centre + QPointF(0, 8), 4.5, 4.5)
            label = f'{state.get("angle", properties.get("angle", 90)):.0f}°'
        elif kind == 'motor':
            painter.setPen(QPen(QColor(ink), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(centre, 12, 12)
            speed = state.get('speed', 0) or 0
            if abs(speed) > .01:
                painter.drawArc(QRectF(centre.x() - 18, centre.y() - 18, 36, 36), 30 * 16, int(-120 * 16 if speed > 0 else 120 * 16))
                label = f'{abs(speed) * 100:.0f}%'
        elif kind == 'buzzer':
            painter.setPen(QPen(QColor(p['text']), 2))
            painter.setBrush(QColor('#2f2f2f'))
            painter.drawEllipse(centre, 11, 11)
            if state.get('active'):
                painter.setBrush(Qt.BrushStyle.NoBrush)
                for r in (16, 21):
                    painter.drawArc(QRectF(centre.x() - r, centre.y() - r, 2 * r, 2 * r), -45 * 16, 90 * 16)
        elif kind == 'button':
            down = properties.get('pressed', False)
            painter.setPen(QPen(QColor(p['muted']), 1.3))
            painter.setBrush(QColor(p['accent'] if down else p.get('surface2', p['surface'])))
            painter.drawRoundedRect(QRectF(centre.x() - 13, centre.y() - 10 + (3 if down else 0), 26, 20 - (3 if down else 0)), 6, 6)
        elif kind == 'switch':
            right = properties.get('pressed', False)
            painter.setPen(QPen(QColor(p['muted']), 1.3))
            painter.setBrush(QColor(p.get('surface2', p['surface'])))
            painter.drawRoundedRect(QRectF(centre.x() - 18, centre.y() - 7, 36, 14), 7, 7)
            painter.setBrush(QColor(p['accent']))
            painter.drawEllipse(centre + QPointF(10 if right else -10, 0), 6, 6)
        elif kind == 'distance_sensor':
            painter.setPen(QPen(QColor(ink), 1.6))
            painter.setBrush(alpha('#000000', .2))
            for side in (-1, 1):
                painter.drawEllipse(centre + QPointF(side * 13, -2), 10, 10)
            label = f'{properties.get("value", 100) / 10:g} cm'
        elif kind == 'temperature_sensor':
            label = f'{properties.get("value", 25):g} °C'
        elif kind == 'photoresistor':
            painter.setPen(QPen(QColor(p['sun']), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            level = max(0, min(1, properties.get('value', .5)))
            painter.setBrush(alpha(p['sun'], .25 + .6 * level))
            painter.drawEllipse(centre, 8, 8)
            for k in range(8):
                a = k * math.pi / 4
                painter.drawLine(centre + QPointF(math.cos(a) * 11, math.sin(a) * 11), centre + QPointF(math.cos(a) * (13 + 3 * level), math.sin(a) * (13 + 3 * level)))
        painter.restore()
        if label:
            painter.setFont(code_font(10.5, QFont.Weight.Medium))
            painter.setPen(QColor(ink))
            painter.drawText(QRectF(box.left(), box.bottom() - 19, box.width(), 16), Qt.AlignmentFlag.AlignCenter, label)

    # ---- mouse ----
    def _pin_at(self, point):
        best, nearest = None, 12
        for key, (position, _right) in self._pins.items():
            distance = (position - point).manhattanLength()
            if distance <= nearest:
                best, nearest = key, distance
        return best

    def mousePressEvent(self, event):
        self.setFocus()
        if event.button() in (Qt.MouseButton.MiddleButton, Qt.MouseButton.RightButton) or event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self._pan = (event.position(), QPointF(self.offset))
            return
        point = self.world(event.position())
        key = self._pin_at(point)
        if key:
            endpoint = {'componentId': key[0], 'pin': key[1]}
            if self.pending_pin is not None and endpoint != self.pending_pin:
                self.wire_requested.emit(self.pending_pin, endpoint)
                self.pending_pin = None
            else:
                self.pending_pin = endpoint
                self._cursor = point
            self.update()
            return
        for cid, box in reversed(list(self._boxes.items())):
            if box.contains(point):
                self.selected_id, self.selected_wire = cid, ''
                self.component_selected.emit(cid)
                self._drag = (cid, point, [box.x(), box.y()], False)
                self.update()
                return
        for wire_id, path in reversed(self._wires):
            near = QPainterPath()
            near.addEllipse(point, 7, 7)
            if path.intersects(near):
                self.selected_wire, self.selected_id = wire_id, ''
                self.wire_selected.emit(wire_id)
                self.update()
                return
        self.pending_pin = None
        self.selected_wire = ''
        self.update()

    def mouseMoveEvent(self, event):
        if self._pan:
            self.offset = self._pan[1] + event.position() - self._pan[0]
            self.update()
            return
        point = self.world(event.position())
        if self._drag:
            # Move only a display copy while dragging; one undo event on release.
            cid, start, position, _moved = self._drag
            delta = point - start
            for c in self.circuit['components']:
                if c['id'] == cid:
                    c['position'] = [round((position[0] + delta.x()) / 10) * 10, round((position[1] + delta.y()) / 10) * 10]
            self._drag = (cid, start, position, True)
            self.update()
            return
        pin = self._pin_at(point)
        if pin != self._hover_pin:
            self._hover_pin = pin
            self.setCursor(Qt.CursorShape.CrossCursor if pin else Qt.CursorShape.ArrowCursor)
            if pin and self.result is not None:
                volts = self.result.voltages.get(f'{pin[0]}:{pin[1]}')
                QToolTip.showText(event.globalPosition().toPoint(), pin[1] + (f': {volts:.2f} V' if volts is not None else ': not connected'), self)
            self.update()
        if self.pending_pin is not None:
            self._cursor = point
            self.update()

    def mouseReleaseEvent(self, event):
        if self._pan:
            self._pan = None
            return
        if self._drag:
            cid, _start, _position, moved = self._drag
            self._drag = None
            if moved:
                position = next(c['position'] for c in self.circuit['components'] if c['id'] == cid)
                self.component_moved.emit(cid, [max(-4000, min(4000, position[0])), max(-4000, min(4000, position[1]))])
            return
        if self.pending_pin is not None:   # dragged from one pin and let go on another
            key = self._pin_at(self.world(event.position()))
            if key and {'componentId': key[0], 'pin': key[1]} != self.pending_pin:
                self.wire_requested.emit(self.pending_pin, {'componentId': key[0], 'pin': key[1]})
                self.pending_pin = None
                self.update()

    def wheelEvent(self, event):
        before = self.world(event.position())
        self.zoom = max(.3, min(2.5, self.zoom * (1.12 if event.angleDelta().y() > 0 else 1 / 1.12)))
        self.offset = event.position() - before * self.zoom
        self.update()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_pressed.emit()
        elif event.key() == Qt.Key.Key_Escape:
            self.pending_pin = None
            self.update()
        elif event.key() == Qt.Key.Key_Home:
            self.fit_view()
        else:
            super().keyPressEvent(event)
