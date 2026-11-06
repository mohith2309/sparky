"""Top-down rover arena: the shared arena, recorded path and live readings.

Drag an obstacle or the start marker to move it, double-click empty floor to
add an obstacle, Delete removes the selected one and arrow keys nudge it.
Every finished gesture becomes one undoable project edit (via `edited`).
"""
import math
from copy import deepcopy

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QWidget

from .rover import RAYS


class RoverArena(QWidget):
    edited = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.settings = None
        self.preview = None
        self.result = None
        self.frame = 0
        self.selected = -1
        self.drag = None
        self.palette_colors = {'bg': '#faf9f5', 'surface': '#fffefb', 'text': '#141413', 'muted': '#6f6d66',
                               'border': '#e2ded2', 'accent': '#d97757', 'stage_bg': '#f5f2ea', 'stage_grid': '#e6e1d4'}
        self.setMinimumSize(320, 240)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName('Rover arena')
        self.setAccessibleDescription('Drag obstacles or the start marker. Double-click empty floor to add an obstacle. '
                                      'Arrow keys move the selected obstacle; Delete removes it.')

    # ---------- state ----------

    def set_settings(self, settings):
        self.settings = deepcopy(settings)
        self.preview = None
        self.drag = None
        count = len(settings['obstacles']) if settings else 0
        if self.selected >= count:
            self.selected = count - 1
        self.update()

    def set_result(self, result):
        self.result = result
        self.frame = len(result['frames']) - 1 if result else 0
        self.update()

    def set_frame(self, index):
        if self.result:
            self.frame = max(0, min(index, len(self.result['frames']) - 1))
            self.update()

    def current(self):
        return self.preview or self.settings

    # ---------- coordinates (arena +y is up; the screen's is down) ----------

    def _fit(self):
        s = self.current()
        width, height = s['arena']['width'], s['arena']['height']
        margin = 18
        scale = min((self.width() - 2 * margin) / width, (self.height() - 2 * margin - 22) / height)
        scale = max(scale, 0.01)
        left = (self.width() - width * scale) / 2
        top = (self.height() - 22 - height * scale) / 2 + 22
        return scale, left, top, height

    def to_screen(self, x, y):
        scale, left, top, height = self._fit()
        return QPointF(left + x * scale, top + (height - y) * scale)

    def to_arena(self, point):
        scale, left, top, height = self._fit()
        return (point.x() - left) / scale, height - (point.y() - top) / scale

    def _rect(self, box):
        a, b = self.to_screen(box['x'], box['y'] + box['height']), self.to_screen(box['x'] + box['width'], box['y'])
        return QRectF(a, b)

    # ---------- painting ----------

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = self.palette_colors
        painter.fillRect(self.rect(), QColor(p.get('stage_bg', p['bg'])))
        s = self.current()
        if not s:
            painter.setPen(QColor(p['muted']))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, 'This project has no rover arena yet.')
            return
        width, height = s['arena']['width'], s['arena']['height']
        scale = self._fit()[0]
        floor = QRectF(self.to_screen(0, height), self.to_screen(width, 0))
        painter.fillRect(floor, QColor(p.get('surface', p['bg'])))
        grid = QColor(p.get('stage_grid', p['border']))
        for step, alpha in ((100, 110), (500, 255)):
            pen = QPen(grid if alpha == 255 else QColor(grid.red(), grid.green(), grid.blue(), alpha), 1)
            painter.setPen(pen)
            for x in range(step, int(width), step):
                painter.drawLine(self.to_screen(x, 0), self.to_screen(x, height))
            for y in range(step, int(height), step):
                painter.drawLine(self.to_screen(0, y), self.to_screen(width, y))
        painter.setPen(QPen(QColor(p['text']), 2)); painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(floor)
        accent = QColor(p['accent'])
        block = QColor(p['muted']); block.setAlpha(150)
        for index, box in enumerate(s['obstacles']):
            painter.setBrush(block)
            painter.setPen(QPen(accent if index == self.selected else QColor(p['text']), 2.5 if index == self.selected else 1))
            painter.drawRoundedRect(self._rect(box), 3, 3)
        radius = s['radius'] * scale
        start = s['start']
        centre = self.to_screen(start['x'], start['y'])
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(p['muted']), 1.5, Qt.PenStyle.DashLine))
        painter.drawEllipse(centre, radius, radius)
        self._arrow(painter, start['x'], start['y'], start['heading'], s['radius'], QColor(p['muted']))
        frames = self.result['frames'] if self.result else []
        if frames:
            path = QPainterPath(self.to_screen(frames[0]['x'], frames[0]['y']))
            for f in frames[1:self.frame + 1]:
                path.lineTo(self.to_screen(f['x'], f['y']))
            trail = QColor(accent); trail.setAlpha(200)
            painter.setPen(QPen(trail, 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(path)
            self._rover(painter, frames[self.frame], s, scale)
            # Bumps go on top: the latest one is often under the rover itself.
            for bump in self.result['events']:
                if bump['t'] <= frames[self.frame]['t'] + 1e-9:
                    point = self.to_screen(bump['x'], bump['y'])
                    painter.setPen(QPen(QColor(p.get('surface', p['bg'])), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    for a, b in ((QPointF(-8, -8), QPointF(8, 8)), (QPointF(-8, 8), QPointF(8, -8))):
                        painter.drawLine(point + a, point + b)
                    painter.setPen(QPen(QColor('#d64545'), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                    for a, b in ((QPointF(-8, -8), QPointF(8, 8)), (QPointF(-8, 8), QPointF(8, -8))):
                        painter.drawLine(point + a, point + b)
        self._hud(painter, s, frames[self.frame] if frames else None, scale)

    def _arrow(self, painter, x, y, heading, length, color):
        angle = math.radians(heading)
        tip = self.to_screen(x + length * math.cos(angle), y + length * math.sin(angle))
        painter.setPen(QPen(color, 2)); painter.drawLine(self.to_screen(x, y), tip)

    def _rover(self, painter, frame, s, scale):
        p = self.palette_colors
        accent = QColor(p['accent'])
        x, y, heading = frame['x'], frame['y'], math.radians(frame['heading'])
        r = s['radius']
        ox, oy = x + r * math.cos(heading), y + r * math.sin(heading)
        ray = QColor(accent); ray.setAlpha(120)
        painter.setPen(QPen(ray, 1.5, Qt.PenStyle.DashLine))
        reach = min(frame['reading'], 4000)
        for spread in RAYS:
            angle = heading + math.radians(spread)
            painter.drawLine(self.to_screen(ox, oy), self.to_screen(ox + reach * math.cos(angle), oy + reach * math.sin(angle)))
        # Wheels sit on the axle line, beside the body.
        dark = QColor(p['text'])
        for side in (-1, 1):
            cx, cy = x + side * r * 0.82 * -math.sin(heading), y + side * r * 0.82 * math.cos(heading)
            corners = []
            for along, across in ((-0.5, -0.17), (0.5, -0.17), (0.5, 0.17), (-0.5, 0.17)):
                corners.append(self.to_screen(cx + r * (along * math.cos(heading) - across * -math.sin(heading)),
                                              cy + r * (along * math.sin(heading) - across * math.cos(heading))))
            painter.setPen(Qt.PenStyle.NoPen); painter.setBrush(dark)
            painter.drawPolygon(QPolygonF(corners))
        body = QColor(p.get('surface', p['bg']))
        painter.setBrush(body); painter.setPen(QPen(accent, 2.5))
        painter.drawEllipse(self.to_screen(x, y), r * scale * 0.78, r * scale * 0.78)
        painter.setPen(QPen(accent, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(self.to_screen(x, y), self.to_screen(x + r * 0.7 * math.cos(heading), y + r * 0.7 * math.sin(heading)))

    def _hud(self, painter, s, frame, scale):
        p = self.palette_colors
        painter.setPen(QColor(p['muted']))
        if frame:
            label = (f't = {frame["t"]:.1f} s   ·   ahead {frame["reading"] / 10:.0f} cm   ·   '
                     f'left {frame["left"]:+.2f}   right {frame["right"]:+.2f}')
        else:
            label = 'Run the rover to record its path. Drag obstacles to change the course.'
        painter.drawText(QRectF(18, 2, self.width() - 36, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
        bar = 500 * scale
        right, bottom = self.width() - 18, self.height() - 6
        painter.setPen(QPen(QColor(p['text']), 2))
        painter.drawLine(QPointF(right - bar, bottom - 6), QPointF(right, bottom - 6))
        painter.drawText(QRectF(right - bar - 80, bottom - 24, bar + 80, 16), Qt.AlignmentFlag.AlignRight, '500 mm')

    # ---------- editing ----------

    def _hit(self, point):
        s = self.current()
        x, y = self.to_arena(point)
        for index in range(len(s['obstacles']) - 1, -1, -1):
            box = s['obstacles'][index]
            if box['x'] <= x <= box['x'] + box['width'] and box['y'] <= y <= box['y'] + box['height']:
                return 'obstacle', index, x - box['x'], y - box['y']
        if math.hypot(x - s['start']['x'], y - s['start']['y']) <= s['radius']:
            return 'start', -1, x - s['start']['x'], y - s['start']['y']
        return None

    def _place(self, settings, kind, index, x, y):
        width, height = settings['arena']['width'], settings['arena']['height']
        if kind == 'obstacle':
            box = settings['obstacles'][index]
            box['x'] = round(min(max(x, 0), width - box['width']))
            box['y'] = round(min(max(y, 0), height - box['height']))
        else:
            r = settings['radius']
            settings['start']['x'] = round(min(max(x, r), width - r))
            settings['start']['y'] = round(min(max(y, r), height - r))

    def mousePressEvent(self, event):
        if not self.settings or event.button() != Qt.MouseButton.LeftButton:
            return
        self.setFocus()
        hit = self._hit(event.position())
        self.drag = hit
        self.selected = hit[1] if hit and hit[0] == 'obstacle' else -1
        self.update()

    def mouseMoveEvent(self, event):
        if not self.drag:
            return
        kind, index, dx, dy = self.drag
        x, y = self.to_arena(event.position())
        self.preview = deepcopy(self.settings)
        self._place(self.preview, kind, index, x - dx, y - dy)
        self.update()

    def mouseReleaseEvent(self, event):
        preview, self.drag = self.preview, None
        if preview is not None and preview != self.settings:
            self.edited.emit(preview)
        else:
            self.preview = None
            self.update()

    def mouseDoubleClickEvent(self, event):
        if not self.settings or self._hit(event.position()):
            return
        x, y = self.to_arena(event.position())
        updated = deepcopy(self.settings)
        updated['obstacles'].append({'x': 0, 'y': 0, 'width': 150, 'height': 150})
        self._place(updated, 'obstacle', len(updated['obstacles']) - 1, x - 75, y - 75)
        self.selected = len(updated['obstacles']) - 1
        self.edited.emit(updated)

    def keyPressEvent(self, event):
        if not self.settings or self.selected < 0:
            return super().keyPressEvent(event)
        updated = deepcopy(self.settings)
        key = event.key()
        if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            updated['obstacles'].pop(self.selected)
            self.selected = -1
            self.edited.emit(updated)
            return
        step = 50 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 10
        moves = {Qt.Key.Key_Left: (-step, 0), Qt.Key.Key_Right: (step, 0), Qt.Key.Key_Up: (0, step), Qt.Key.Key_Down: (0, -step)}
        if key not in moves:
            return super().keyPressEvent(event)
        box = updated['obstacles'][self.selected]
        self._place(updated, 'obstacle', self.selected, box['x'] + moves[key][0], box['y'] + moves[key][1])
        if updated != self.settings:
            self.edited.emit(updated)
