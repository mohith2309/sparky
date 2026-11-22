"""The sketcher: draw an outline on a millimetre grid, bend any edge into an arc, and add rules
such as horizontal, equal or perpendicular that a solver keeps true while you drag."""
import math

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QListWidget, QPlainTextEdit, QPushButton,
                             QToolButton, QVBoxLayout, QWidget)

from .constraints import ONE_EDGE, TWO_EDGES, solve
from .icons import icon
from .project import ProjectError, arc_points, outline, outline_ring, smooth_outline, smooth_ring
from .widgets import alpha, code_font, ui_font

SNAP = 5      # mm
SPAN = 120    # the canvas shows at least -SPAN..SPAN mm on both axes
RULE_TITLES = {'horizontal': 'Horizontal', 'vertical': 'Vertical', 'length': 'Length', 'equal': 'Equal', 'parallel': 'Parallel', 'perpendicular': 'Square', 'angle': 'Angle'}
RULE_MARKS = {'horizontal': 'H', 'vertical': 'V', 'equal': '=', 'parallel': '∥', 'perpendicular': '⟂'}


def parse_points(text):
    """'x, y' per line (or separated by ;) to [[x, y], ...]."""
    points = []
    for line in text.replace(';', '\n').splitlines():
        if not line.strip():
            continue
        parts = line.replace(',', ' ').split()
        try:
            if len(parts) != 2:
                raise ValueError
            points.append([float(parts[0]), float(parts[1])])
        except ValueError:
            raise ProjectError(f'Write each point as "x, y": {line.strip()}') from None
    return points


def format_points(points):
    return '\n'.join(f'{x:g}, {y:g}' for x, y in points)


def outline_problem(points, revolve_axis=None, bulges=None, smooth=False):
    """None if the points make a valid outline (for revolving: on one side of the axis), else why not."""
    try:
        smooth_outline(points) if smooth else outline(points, bulges)
    except ProjectError as err:
        return str(err)
    if revolve_axis:
        values = [p[0 if revolve_axis == 'Y' else 1] for p in (smooth_ring(points) if smooth else outline_ring(points, bulges))]
        if min(values) < -1e-9 and max(values) > 1e-9 or min(values) == max(values) == 0:
            return f'To revolve around the {revolve_axis} axis, keep the outline on one side of it.'
    return None


class SketchCanvas(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setMinimumSize(320, 300)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName('Sketch canvas. Pen tool: click to add corners, Backspace removes the last one. '
                               'Select tool: drag corners, drag a dot on an edge to bend it. The panel lists every corner as text.')
        self.span = SPAN
        self.hover = None
        self._drag = None

    def scale(self):
        return min(self.width(), self.height()) / (2 * self.span)

    def screen(self, x, y):
        s = self.scale()
        return QPointF(self.width() / 2 + x * s, self.height() / 2 - y * s)

    def world(self, point):
        s = self.scale()
        return (point.x() - self.width() / 2) / s, (self.height() / 2 - point.y()) / s

    def snapped(self, point, free=False):
        x, y = self.world(point)
        if free:
            return [round(x, 2), round(y, 2)]
        return [round(x / SNAP) * SNAP, round(y / SNAP) * SNAP]

    def fit(self):
        extent = max([abs(v) for p in self.editor.current_points() for v in p] + [SPAN / 1.2])
        self.span = math.ceil(extent * 1.2 / 10) * 10
        self.update()

    def corner_at(self, point):
        for i, (x, y) in enumerate(self.editor.current_points()):
            if (self.screen(x, y) - point).manhattanLength() < 12:
                return i
        return None

    def handle(self, index):
        points, bulges = self.editor.current_points(), self.editor.bulges()
        a, b = points[index], points[(index + 1) % len(points)]
        if bulges[index] and not self.editor.smooth():
            return arc_points(a, b, bulges[index], 2)[0]
        return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]

    def handle_at(self, point):
        count = len(self.editor.current_points())
        if count < 3:
            return None
        for i in range(count):
            if (self.screen(*self.handle(i)) - point).manhattanLength() < 11:
                return i
        return None

    def mousePressEvent(self, event):
        self.setFocus()
        point, editor = event.position(), self.editor
        if event.button() == Qt.MouseButton.RightButton:
            editor.undo_point()
            return
        if editor.tool == 'pen':
            editor.add_point(*self.snapped(point, bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)))
            return
        corner = self.corner_at(point)
        if corner is not None:
            self._drag = ('corner', corner)
            return
        edge = self.handle_at(point)
        if edge is not None:
            editor.pick_edge(edge, bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            self._drag = ('bend', edge)
            return
        editor.pick_edge(None)

    def mouseMoveEvent(self, event):
        point, editor = event.position(), self.editor
        if self._drag:
            kind, index = self._drag
            free = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
            if kind == 'corner':
                editor.move_corner(index, self.snapped(point, free))
            else:
                editor.bend_edge(index, self.world(point))
            return
        if editor.tool == 'pen':
            self.hover = self.snapped(point)
            self.update()
        else:
            self.setCursor(Qt.CursorShape.PointingHandCursor if self.corner_at(point) is not None or self.handle_at(point) is not None else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, _event):
        self._drag = None

    def mouseDoubleClickEvent(self, event):
        if self.editor.tool == 'select':
            edge = self.handle_at(event.position())
            if edge is not None:
                self.editor.split_edge(edge)

    def leaveEvent(self, _event):
        self.hover = None
        self.update()

    def wheelEvent(self, event):
        self.span = max(20, min(2000, self.span * (1 / 1.15 if event.angleDelta().y() > 0 else 1.15)))
        self.update()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self.editor.undo_point()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = self.editor.colors
        painter.fillRect(self.rect(), QColor(p['stage_bg']))
        step = 10 if self.span <= 200 else 50 if self.span <= 800 else 100
        limit = int(self.span * 1.5 // step * step)
        for mm in range(-limit, limit + 1, step):
            major = mm % (step * 5) == 0
            painter.setPen(QPen(QColor(p['stage_grid']), 1.4 if major else .8))
            painter.drawLine(self.screen(mm, -limit), self.screen(mm, limit))
            painter.drawLine(self.screen(-limit, mm), self.screen(limit, mm))
        painter.setPen(QPen(QColor('#d9534f'), 1.3))
        painter.drawLine(self.screen(-limit, 0), self.screen(limit, 0))
        painter.setPen(QPen(QColor('#5a9e4b'), 1.3))
        painter.drawLine(self.screen(0, -limit), self.screen(0, limit))
        editor = self.editor
        axis = editor.revolve()['axis'] if editor.revolve() else None
        if axis:
            painter.setPen(QPen(QColor(p['grape']), 2, Qt.PenStyle.DashLine))
            painter.drawLine(*((self.screen(0, -limit), self.screen(0, limit)) if axis == 'Y' else (self.screen(-limit, 0), self.screen(limit, 0))))
        points = editor.current_points()
        painter.setFont(ui_font(12))
        if not points:
            painter.setPen(QColor(p['muted']))
            painter.drawText(self.rect().adjusted(16, 14, -16, -14), Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                             'Click to place corners (5 mm snap, hold Alt for free). Right-click or Backspace removes the last one.')
            painter.end()
            return
        accent = QColor(p['accent'])
        closed = len(points) >= 3
        ring = smooth_ring(points) if closed and editor.smooth() else outline_ring(points, editor.bulges() if closed else None)
        shape = QPolygonF([self.screen(x, y) for x, y in ring])
        if closed and editor.problem() is None:
            painter.setBrush(alpha(accent, .2))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(shape)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(accent, 2.2))
        if closed:
            painter.drawPolygon(shape)
        else:
            painter.drawPolyline(shape)
        if editor.tool == 'pen' and self.hover is not None:
            painter.setPen(QPen(accent, 1.4, Qt.PenStyle.DashLine))
            painter.drawLine(self.screen(*points[-1]), self.screen(*self.hover))
        for i, (x, y) in enumerate(points):
            spot = self.screen(x, y)
            painter.setPen(QPen(QColor(p['stage_bg']), 1.6))
            painter.setBrush(accent)
            painter.drawEllipse(spot, 5, 5)
        if closed and editor.tool == 'select':
            for i in range(len(points)):
                spot = self.screen(*self.handle(i))
                chosen = i in editor.picked
                painter.setPen(QPen(QColor(p['focus'] if chosen else p['muted']), 1.5))
                painter.setBrush(QColor(p['focus'] if chosen else p['stage_bg']))
                painter.drawRect(QRectF(spot.x() - 4, spot.y() - 4, 8, 8))
                if chosen:
                    a, b = points[i], points[(i + 1) % len(points)]
                    painter.setFont(code_font(11, QFont.Weight.Medium))
                    painter.setPen(QColor(p['text']))
                    painter.drawText(QRectF(spot.x() + 8, spot.y() - 20, 90, 16), Qt.AlignmentFlag.AlignLeft, f'{math.hypot(b[0] - a[0], b[1] - a[1]):.1f} mm')
        marks = {}
        for rule in editor.rules():
            mark = RULE_MARKS.get(rule['kind'], f'{rule.get("value", 0):g}' + ('°' if rule['kind'] == 'angle' else ''))
            for edge in (rule['edge'], rule.get('other')):
                if edge is not None and edge < len(points) and closed:
                    marks.setdefault(edge, []).append(mark)
        painter.setFont(ui_font(10, QFont.Weight.Bold))
        for edge, labels in marks.items():
            spot = self.screen(*self.handle(edge))
            label = ' '.join(labels)
            width = 10 + 7 * len(label)
            box = QRectF(spot.x() - width / 2, spot.y() + 8, width, 16)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p['grape']))
            painter.drawRoundedRect(box, 5, 5)
            painter.setPen(QColor('#fffefb'))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
        painter.end()


class SketchEditor(QWidget):
    """The sketch settings panel; `canvas` is the matching drawing surface. Emits finished(accepted)."""
    finished = pyqtSignal(bool)

    def __init__(self, number_box):
        super().__init__()
        self.setObjectName('MakerPanel')
        self.colors = {'stage_bg': '#ffffff', 'stage_grid': '#ece8dd', 'accent': '#d97757', 'muted': '#6f6d66', 'focus': '#3f7fbf',
                       'text': '#141413', 'grape': '#7f62c4', 'border': '#e2ded2'}
        self._points, self._bulges, self._rules = [], [], []
        self._text_error = None
        self.picked = []
        self.tool = 'pen'
        self.canvas = SketchCanvas(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        title = QLabel('Sketch')
        title.setObjectName('MakerTitle')
        layout.addWidget(title)
        tools = QHBoxLayout()
        tools.setSpacing(4)
        self.tool_buttons = {}
        for key, glyph, label, tip in (('pen', 'line_tool', 'Draw', 'Click to add corners.'),
                                       ('select', 'arc_tool', 'Edit', 'Drag corners. Drag an edge dot to bend it into an arc. Double-click a dot to split the edge.')):
            item = QToolButton()
            item.setObjectName('MakerBar')
            item.setText(label)
            item.setToolTip(tip)
            item.setCheckable(True)
            item.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            item.toggled.connect(lambda checked, k=key: self.set_tool(k if checked else self.tool))
            tools.addWidget(item)
            self.tool_buttons[key] = (item, glyph)
        tools.addStretch(1)
        for name, slot in [('Remove last', self.undo_point), ('Clear', self.clear)]:
            item = QPushButton(name)
            item.setObjectName('MakerQuiet')
            item.clicked.connect(slot)
            tools.addWidget(item)
        layout.addLayout(tools)
        self.rule_box = QWidget()
        rules = QVBoxLayout(self.rule_box)
        rules.setContentsMargins(0, 0, 0, 0)
        rules.setSpacing(6)
        label = QLabel('RULES')
        label.setObjectName('MakerEyebrow')
        rules.addWidget(label)
        self.rule_help = QLabel('Pick an edge dot. Shift-click a second edge for Equal, Parallel or Square.')
        self.rule_help.setObjectName('MakerCaption')
        self.rule_help.setWordWrap(True)
        rules.addWidget(self.rule_help)
        grid = QGridLayout()
        grid.setSpacing(4)
        self.rule_buttons = {}
        for index, kind in enumerate(('horizontal', 'vertical', 'equal', 'parallel', 'perpendicular')):
            item = QPushButton(RULE_TITLES[kind])
            item.clicked.connect(lambda _checked=False, k=kind: self.add_rule(k))
            grid.addWidget(item, index // 2, index % 2)
            self.rule_buttons[kind] = item
        rules.addLayout(grid)
        length = QHBoxLayout()
        self.length_box = number_box(40, 0.01, 100000)
        self.length_box.setAccessibleName('Edge length in millimetres')
        length.addWidget(self.length_box, 1)
        self.rule_buttons['length'] = QPushButton('Set length')
        self.rule_buttons['length'].clicked.connect(lambda _checked=False: self.add_rule('length'))
        length.addWidget(self.rule_buttons['length'])
        rules.addLayout(length)
        turn = QHBoxLayout()
        self.angle_rule_box = number_box(90, .1, 179.9)
        self.angle_rule_box.setAccessibleName('Angle between two edges in degrees')
        turn.addWidget(self.angle_rule_box, 1)
        self.rule_buttons['angle'] = QPushButton('Set angle')
        self.rule_buttons['angle'].clicked.connect(lambda _checked=False: self.add_rule('angle'))
        turn.addWidget(self.rule_buttons['angle'])
        rules.addLayout(turn)
        curve = QHBoxLayout()
        self.radius_box = number_box(20, .01, 100000)
        self.radius_box.setAccessibleName('Arc radius in millimetres')
        curve.addWidget(self.radius_box, 1)
        self.radius_button = QPushButton('Set radius')
        self.radius_button.setToolTip('Turn the picked edge into an arc of exactly this radius.')
        self.radius_button.clicked.connect(lambda _checked=False: self.set_radius())
        curve.addWidget(self.radius_button)
        rules.addLayout(curve)
        self.rule_list = QListWidget()
        self.rule_list.setAccessibleName('Rules on this sketch')
        self.rule_list.setMaximumHeight(84)
        rules.addWidget(self.rule_list)
        self.remove_rule_button = QPushButton('Remove rule')
        self.remove_rule_button.setObjectName('MakerQuiet')
        self.remove_rule_button.clicked.connect(self.remove_rule)
        rules.addWidget(self.remove_rule_button)
        self.smooth_box = QCheckBox('Smooth curve through the corners')
        self.smooth_box.setToolTip('A spline: one flowing curve instead of straight edges and arcs.')
        self.smooth_box.toggled.connect(self.update_state)
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(6)
        self.plane_box = QComboBox()
        for name, key in [('Ground (XY)', 'XY'), ('Front (XZ)', 'XZ'), ('Side (YZ)', 'YZ')]:
            self.plane_box.addItem(name, key)
        self.mode = QComboBox()
        self.mode.addItem('Extrude (push straight out)', 'extrude')
        self.mode.addItem('Revolve (spin around an axis)', 'revolve')
        self.depth_box = number_box(10, 0.01, 10000)
        self.axis_box = QComboBox()
        self.axis_box.addItem('Y axis (up the sketch)', 'Y')
        self.axis_box.addItem('X axis (across the sketch)', 'X')
        self.angle_box = number_box(360, 1, 360)
        self.form = form
        for name, field in [('Sketch on', self.plane_box), ('Make a solid', self.mode), ('Depth (mm)', self.depth_box),
                            ('Around', self.axis_box), ('Angle (°)', self.angle_box)]:
            form.addRow(name, field)
        caption = QLabel('Corner points (x, y in mm), one per line')
        caption.setObjectName('MakerCaption')
        self.text = QPlainTextEdit()
        self.text.setObjectName('MakerNotes')
        self.text.setAccessibleName('Outline corner points')
        self.text.setMaximumHeight(120)
        self.status = QLabel()
        self.status.setObjectName('MakerCaption')
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        self.ok = QPushButton('Create part')
        self.ok.setObjectName('MakerStrong')
        self.ok.clicked.connect(self.accept)
        cancel = QPushButton('Cancel')
        cancel.clicked.connect(lambda _checked=False: self.finished.emit(False))
        actions.addWidget(self.ok)
        actions.addWidget(cancel)
        actions.addStretch(1)
        layout.addLayout(actions)
        layout.addLayout(form)
        layout.addWidget(self.smooth_box)
        self.exact = QWidget()
        exact = QVBoxLayout(self.exact)
        exact.setContentsMargins(0, 0, 0, 0)
        exact.setSpacing(6)
        exact.addWidget(self.rule_box)
        exact.addWidget(caption)
        exact.addWidget(self.text)
        self.exact.setVisible(False)
        self.exact_button = QPushButton('Rules and exact numbers')
        self.exact_button.setObjectName('MakerQuiet')
        self.exact_button.setCheckable(True)
        self.exact_button.setAccessibleName('Show rules and exact numbers')
        self.exact_button.toggled.connect(self.exact.setVisible)
        layout.addWidget(self.exact_button)
        layout.addWidget(self.exact)
        layout.addStretch(1)
        self.text.textChanged.connect(self.read_text)
        self.mode.currentIndexChanged.connect(self.update_state)
        self.axis_box.currentIndexChanged.connect(self.update_state)
        self.set_tool('pen')
        self.write_text()

    def set_colors(self, palette):
        self.colors = palette
        for item, glyph in self.tool_buttons.values():
            item.setIcon(icon(glyph, palette['muted'], 16))
        self.canvas.update()

    def start(self, entity=None, plane='XY', depth=10, revolve=None, rules=()):
        """Begin a new outline, or load one to edit."""
        entity = entity or {}
        self._points = [list(p) for p in entity.get('points', [])]
        self._bulges = list(entity.get('bulges') or [0] * len(self._points))
        self._rules = [{k: v for k, v in rule.items() if k != 'entityId'} for rule in rules if 'kind' in rule]
        self.picked = []
        self.smooth_box.setChecked(bool(entity.get('smooth')))
        self.plane_box.setCurrentIndex(max(0, self.plane_box.findData(plane)))
        self.mode.setCurrentIndex(1 if revolve else 0)
        self.depth_box.setValue(depth)
        if revolve:
            self.angle_box.setValue(revolve['angle'])
            self.axis_box.setCurrentIndex(self.axis_box.findData(revolve['axis']))
        self.ok.setText('Update part' if entity else 'Create part')
        self.set_tool('select' if entity else 'pen')
        self.canvas.fit()
        self.write_text()

    def set_tool(self, tool):
        self.tool = tool
        for key, (item, _glyph) in self.tool_buttons.items():
            item.setChecked(key == tool)
        self.canvas.setCursor(Qt.CursorShape.CrossCursor if tool == 'pen' else Qt.CursorShape.ArrowCursor)
        self.canvas.update()

    # ---- the outline ----
    def current_points(self):
        return self._points

    def add_point(self, x, y):
        if self._points and self._points[-1] == [x, y]:
            return
        self._points.append([x, y])
        self._bulges.append(0)
        self.write_text()

    def undo_point(self):
        if self._points:
            self._points.pop()
            self._bulges.pop()
            limit = len(self._points) - 1
            self._rules = [r for r in self._rules if r['edge'] < limit and r.get('other', 0) < limit]
            self.picked = []
            self.write_text()

    def clear(self):
        self._points, self._bulges, self._rules, self.picked = [], [], [], []
        self.write_text()

    def pick_edge(self, edge, adding=False):
        if edge is None:
            self.picked = []
        elif adding and edge not in self.picked:
            self.picked = (self.picked + [edge])[-2:]
        elif not adding:
            self.picked = [edge]
        self.update_rules()
        self.canvas.update()

    def move_corner(self, index, position):
        moved = [list(p) for p in self._points]
        moved[index] = position
        solved = solve(moved, self._rules, {index})
        if solved is not None:
            self._points = solved
            self.write_text()

    def bend_edge(self, index, spot):
        a, b = self._points[index], self._points[(index + 1) % len(self._points)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        chord = math.hypot(dx, dy)
        if chord < 1e-9:
            return
        # positive bulge curves to the right of the direction of travel
        sagitta = ((spot[0] - (a[0] + b[0]) / 2) * dy - (spot[1] - (a[1] + b[1]) / 2) * dx) / chord
        self._bulges[index] = 0 if abs(sagitta) < 1.5 else round(max(-3, min(3, 2 * sagitta / chord)), 4)
        self.update_state()

    def split_edge(self, index):
        spot = self.canvas.handle(index)
        self._points.insert(index + 1, [round(spot[0], 3), round(spot[1], 3)])
        self._bulges[index] = 0
        self._bulges.insert(index + 1, 0)
        kept = []
        for rule in self._rules:
            if rule['edge'] == index or rule.get('other') == index:
                continue
            kept.append({**rule, 'edge': rule['edge'] + (rule['edge'] > index), **({'other': rule['other'] + (rule['other'] > index)} if 'other' in rule else {})})
        self._rules, self.picked = kept, []
        self.write_text()

    def add_rule(self, kind):
        needed = 2 if kind in TWO_EDGES else 1
        if len(self.picked) != needed:
            self.status.setText('Pick two edges first.' if needed == 2 else 'Pick an edge first.')
            return False
        rule = {'kind': kind, 'edge': self.picked[0]}
        if needed == 2:
            rule['other'] = self.picked[1]
        if kind == 'length':
            rule['value'] = self.length_box.value()
        if kind == 'angle':
            rule['value'] = self.angle_rule_box.value()
        rules = [r for r in self._rules if not (r['kind'] == kind and r['edge'] == rule['edge'] and r.get('other') == rule.get('other'))] + [rule]
        solved = solve(self._points, rules)
        if solved is None:
            self.status.setText('That rule cannot work together with the others.')
            return False
        self._points, self._rules = solved, rules
        self.write_text()
        return True

    def set_radius(self):
        """Bend the picked edge into an arc of an exact radius, keeping the way it already curves."""
        if len(self.picked) != 1:
            self.status.setText('Pick an edge first.')
            return False
        index = self.picked[0]
        a, b = self._points[index], self._points[(index + 1) % len(self._points)]
        half = math.hypot(b[0] - a[0], b[1] - a[1]) / 2
        radius = self.radius_box.value()
        if radius < half:
            self.status.setText(f'This edge needs a radius of at least {half:.2f} mm.')
            return False
        bulge = math.tan(math.asin(half / radius) / 2)
        self._bulges[index] = -bulge if self._bulges[index] < 0 else bulge
        self.update_state()
        return True

    def remove_rule(self):
        row = self.rule_list.currentRow()
        if 0 <= row < len(self._rules):
            del self._rules[row]
            self.update_state()

    def write_text(self):
        self.text.blockSignals(True)
        self.text.setPlainText(format_points(self._points))
        self.text.blockSignals(False)
        self._text_error = None
        self.update_state()

    def read_text(self):
        try:
            points = parse_points(self.text.toPlainText())
            if len(points) != len(self._points):
                self._bulges, self._rules, self.picked = [0] * len(points), [], []
            self._points = points
            self._text_error = None
        except ProjectError as err:
            self._text_error = str(err)
        self.update_state()

    def problem(self):
        if self._text_error:
            return self._text_error
        if len(self._points) < 3:
            return 'Add at least three corners.'
        return outline_problem(self._points, self.revolve()['axis'] if self.revolve() else None, self._bulges, self.smooth())

    def update_rules(self):
        self.rule_list.clear()
        for rule in self._rules:
            edges = f'edge {rule["edge"] + 1}' + (f' and {rule["other"] + 1}' if 'other' in rule else '')
            self.rule_list.addItem(f'{RULE_TITLES[rule["kind"]]}: {edges}' + (f', {rule["value"]:g} mm' if rule['kind'] == 'length' else f', {rule["value"]:g}°' if rule['kind'] == 'angle' else ''))
        for kind, item in self.rule_buttons.items():
            item.setEnabled(len(self.picked) == (2 if kind in TWO_EDGES else 1))
        self.rule_list.setVisible(bool(self._rules))
        self.remove_rule_button.setVisible(bool(self._rules))

    def update_state(self):
        revolving = self.mode.currentData() == 'revolve'
        self.form.setRowVisible(self.depth_box, not revolving)
        self.form.setRowVisible(self.axis_box, revolving)
        self.form.setRowVisible(self.angle_box, revolving)
        problem = self.problem()
        self.status.setText(problem or f'Ready: {len(self._points)} corners.')
        self.ok.setEnabled(problem is None)
        self.update_rules()
        self.canvas.update()

    def accept(self):
        if self.problem() is None:
            self.finished.emit(True)
        else:
            self.update_state()

    # ---- results ----
    def points(self):
        return [list(p) for p in self._points]

    def bulges(self):
        return [0] * len(self._bulges) if self.smooth() else list(self._bulges)

    def smooth(self):
        return self.smooth_box.isChecked()

    def rules(self):
        return [dict(rule) for rule in self._rules]

    def plane(self):
        return self.plane_box.currentData()

    def depth(self):
        return self.depth_box.value()

    def revolve(self):
        if self.mode.currentData() != 'revolve':
            return None
        return {'angle': self.angle_box.value(), 'axis': self.axis_box.currentData()}
