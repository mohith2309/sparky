"""Native interactive circuit board, no browser engine. The 3D views live in view3d.py."""
import math

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt6.QtWidgets import QToolTip, QWidget

from .circuits import pins_for
from .pages.common import art
from .view3d import OrbitViewport  # noqa: F401  (pages import both views from here)
from .widgets import alpha, code_font, ink_on, ui_font

WIDTH, ROW, TOP = 210, 26, 46
POWER_PINS, GROUND_PINS = {'5V', '3V3', 'VCC', 'VM', '+'}, {'GND', '-', 'K'}


def part_height(component):
    rows = math.ceil(len(pins_for(component)) / 2)
    return max(168, rows * ROW + TOP + 34)


def overlaps(a, b, gap=24):
    ax, ay = a['position']
    bx, by = b['position']
    return ax < bx + WIDTH + gap and bx < ax + WIDTH + gap and ay < by + part_height(b) + gap and by < ay + part_height(a) + gap


def free_spot(components, new, wanted=None):
    """Where a new part can go without covering another: its wanted spot if clear, else the next clear place on a grid."""
    trial = dict(new)
    spots = ([list(wanted)] if wanted else []) + [[40 + column * 300, 40 + row * 260] for row in range(12) for column in range(4)]
    for spot in spots:
        trial['position'] = spot
        if not any(overlaps(trial, other) for other in components):
            return spot
    return [40 + 300 * (len(components) % 4), 40 + 260 * (len(components) // 4)]


def pin_position(component, index, count):
    x, y = component['position']
    half = math.ceil(count / 2)
    side = index >= half
    row = index - (half if side else 0)
    return QPointF(x + WIDTH if side else x, y + TOP + row * ROW + ROW / 2), side


def pin_words(kind, pin):
    """What a pin is, in words a beginner knows."""
    if pin in ('5V', '3V3', 'VCC', 'VM'):
        return f'{pin} power: where the electricity comes from'
    if pin in ('GND', '-'):
        return f'{pin} ground: the way back'
    if kind == 'uno' and pin.startswith('D'):
        return f'Pin {pin[1:]}: your code turns it on and off'
    if kind == 'uno' and pin.startswith('A'):
        return f'{pin}: reads a knob or sensor'
    if kind in ('led', 'rgb_led') and pin == 'A':
        return 'Long leg (+): from the resistor'
    if kind in ('led', 'rgb_led') and pin == 'K':
        return 'Short leg (−): to ground'
    if kind == 'resistor':
        return f'Resistor end {pin}: either way round works'
    return pin


class CircuitCanvas(QWidget):
    wire_requested = pyqtSignal(dict, dict)
    component_moved = pyqtSignal(str, list)
    component_selected = pyqtSignal(str)
    part_pressed = pyqtSignal(str)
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
        self._lanes = 0
        self._drag = self._pan = None
        self._cursor = None
        self._hover_pin = None
        self._pictures = {}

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
        bottom = max(c['position'][1] + part_height(c) for c in parts) + 60   # Room for wires that go round underneath.
        self.zoom = max(.5, min(1.2, min(self.width() / (right - left), self.height() / (bottom - top))))
        self.offset = QPointF(max(0, (self.width() - (right - left) * self.zoom) / 2) - left * self.zoom,
                              max(0, (self.height() - (bottom - top) * self.zoom) / 2) - top * self.zoom)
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
        boxes = [box.adjusted(8, 8, -8, -8) for box in self._boxes.values()]
        if not any(box.contains(path.pointAtPercent(t / 40)) for t in range(2, 39) for box in boxes):
            return path
        # A wire never hides behind a card, where it would look plugged into the wrong pin: it goes round underneath.
        self._lanes += 1
        lane = max(box.bottom() for box in boxes) + 20 + 9 * self._lanes
        out_a, out_b = a.x() + (18 if a_right else -18), b.x() + (18 if b_right else -18)
        route = QPainterPath(a)
        for x, y in ((out_a, a.y()), (out_a, lane), (out_b, lane), (out_b, b.y()), (b.x(), b.y())):
            route.lineTo(QPointF(x, y))
        return route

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
        self._lanes = 0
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
        self._pin_chip(painter)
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

    def _pin_chip(self, painter):
        """Point at a pin and it says what it is, in plain words."""
        if self._hover_pin is None or self._hover_pin not in self._pins:
            return
        component = next((c for c in self.circuit['components'] if c['id'] == self._hover_pin[0]), None)
        if component is None:
            return
        words = pin_words(component['kind'], self._hover_pin[1])
        point = self._pins[self._hover_pin][0] * self.zoom + self.offset
        p = self.colors
        font = ui_font(12, QFont.Weight.DemiBold)
        painter.setFont(font)
        width = QFontMetrics(font).horizontalAdvance(words) + 20
        chip = QRectF(point.x() - width / 2, point.y() - 40, width, 26)
        chip.moveLeft(max(4, min(self.width() - width - 4, chip.left())))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p['text']))
        painter.drawRoundedRect(chip, 8, 8)
        painter.setPen(QColor(p.get('surface', '#ffffff')))
        painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, words)

    def picture(self, kind):
        if kind not in self._pictures:
            self._pictures[kind] = art(f'part-{kind}.png')
        return self._pictures[kind]

    def _part(self, painter, c, hover_net):
        p = self.colors
        box = self._boxes[c['id']]
        state = self.result.components.get(c['id'], {}) if self.result else {}
        selected = c['id'] == self.selected_id
        trouble = None
        if self.result:
            for diagnostic in self.result.diagnostics:
                if diagnostic.get('componentId') == c['id'] and diagnostic['severity'] in ('error', 'warning'):
                    if trouble != 'error':
                        trouble = diagnostic['severity']
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(alpha('#000000', .07))
        painter.drawRoundedRect(box.adjusted(1, 3, 1, 4), 13, 13)
        if selected:
            painter.setBrush(alpha(p['accent'], .25))
            painter.drawRoundedRect(box.adjusted(-5, -5, 5, 5), 16, 16)
        painter.setPen(QPen(QColor(p['accent'] if selected else p['border']), 1.6))
        painter.setBrush(QColor(p.get('surface', '#ffffff')))
        painter.drawRoundedRect(box, 12, 12)
        painter.setFont(ui_font(14, QFont.Weight.Bold))
        painter.setPen(QColor(p['text']))
        name = QFontMetrics(painter.font()).elidedText(c['name'], Qt.TextElideMode.ElideRight, WIDTH - 24)
        painter.drawText(box.adjusted(12, 8, -12, -box.height() + 34), Qt.AlignmentFlag.AlignCenter, name)
        pins = pins_for(c)
        gutter = 40
        area = QRectF(box.left() + gutter, box.top() + 36, WIDTH - 2 * gutter, box.height() - 62)
        image = self.picture(c['kind'])
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if not image.isNull():
            scale = min(area.width() / image.width(), area.height() / image.height())
            shown = QRectF(0, 0, image.width() * scale, image.height() * scale)
            shown.moveCenter(area.center())
            self._glow(painter, c, state, shown)
            painter.drawPixmap(shown, image, QRectF(image.rect()))
        label = self._reading(c, state)
        if label:
            painter.setFont(code_font(12, QFont.Weight.DemiBold))
            width = QFontMetrics(painter.font()).horizontalAdvance(label) + 14
            chip = QRectF(box.center().x() - width / 2, box.bottom() - 25, width, 20)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p.get('surface2', p['surface'])))
            painter.drawRoundedRect(chip, 6, 6)
            painter.setPen(QColor(p['text']))
            painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, label)
        painter.setFont(ui_font(11.5, QFont.Weight.DemiBold))
        for pin in pins:
            point, right = self._pins[(c['id'], pin)]
            key = (c['id'], pin)
            lit = self.pending_pin == {'componentId': c['id'], 'pin': pin} or key == self._hover_pin
            tone = '#d9534f' if pin in POWER_PINS else '#3d4752' if pin in GROUND_PINS else '#2f9e9a'
            painter.setPen(QPen(QColor(p.get('surface', '#ffffff')), 2))
            painter.setBrush(QColor(p['accent'] if lit else p['focus'] if key in hover_net else tone))
            painter.drawEllipse(point, 9 if lit else 7, 9 if lit else 7)
            painter.setPen(QColor(p['text']))
            place = QRectF(point.x() - 12 - gutter, point.y() - 9, gutter, 18) if right else QRectF(point.x() + 12, point.y() - 9, gutter, 18)
            painter.drawText(place, (Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter, pin)
        if trouble:
            badge = QPointF(box.right() - 4, box.top() + 4)
            color = QColor(p['danger'] if trouble == 'error' else p['sun'])
            painter.setPen(QPen(QColor(p.get('surface', '#ffffff')), 2))
            painter.setBrush(color)
            painter.drawEllipse(badge, 12, 12)
            painter.setFont(ui_font(15, QFont.Weight.Bold))
            painter.setPen(QColor(ink_on(color.name())))
            painter.drawText(QRectF(badge.x() - 12, badge.y() - 12, 24, 24), Qt.AlignmentFlag.AlignCenter, '!')

    def _glow(self, painter, c, state, shown):
        """Lights really light up."""
        tones = []
        if c['kind'] == 'led' and state.get('lit'):
            tones = ['#ff5a45']
        elif c['kind'] == 'rgb_led':
            hues = (('R', '#e5484d'), ('G', '#46a758'), ('B', '#3e8ed0'))
            tones = [hue for pin, hue in hues if state.get('channels', {}).get(pin, {}).get('lit')]
        for hue in tones:
            glow = QRadialGradient(shown.center(), shown.width() * .95)
            glow.setColorAt(0, alpha(hue, .8))
            glow.setColorAt(1, alpha(hue, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(glow))
            painter.drawEllipse(shown.center(), shown.width() * .95, shown.width() * .95)

    def _reading(self, c, state):
        """The one number worth reading on this part right now."""
        kind, properties = c['kind'], c['properties']
        if kind == 'led':
            return f'{state["currentMA"]:.1f} mA' if state.get('currentMA') else 'off'
        if kind == 'rgb_led':
            return 'on' if state.get('lit') else 'off'
        if kind == 'resistor':
            value = properties.get('resistance', 220)
            return f'{value / 1000:g} kΩ' if value >= 1000 else f'{value:g} Ω'
        if kind == 'potentiometer':
            return f'{properties.get("value", .5) * 100:.0f}%'
        if kind == 'servo':
            return f'{state.get("angle", properties.get("angle", 90)):.0f}°'
        if kind == 'motor':
            return f'{abs(state.get("speed", 0) or 0) * 100:.0f}%'
        if kind == 'distance_sensor':
            return f'{properties.get("value", 100) / 10:g} cm'
        if kind == 'temperature_sensor':
            return f'{properties.get("value", 25):g} °C'
        if kind == 'photoresistor':
            return f'{properties.get("value", .5) * 100:.0f}% light'
        if kind == 'button':
            return 'pressed' if properties.get('pressed') else 'double-click'
        if kind == 'switch':
            return 'B' if properties.get('pressed') else 'A'
        if kind == 'buzzer':
            return 'beep' if state.get('active') else 'quiet'
        return ''

    # ---- mouse ----
    def _pin_at(self, point):
        best, nearest = None, 16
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

    def mouseDoubleClickEvent(self, event):
        point = self.world(event.position())
        for cid, box in reversed(list(self._boxes.items())):
            if box.contains(point):
                self.part_pressed.emit(cid)
                return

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
