"""Building blocks of the Maker: the path, tools, fields, lists and the timeline."""
import re

from PyQt6.QtCore import (QEasingCurve, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation,
                          pyqtSignal)
from PyQt6.QtGui import (QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPolygonF, QSyntaxHighlighter,
                         QTextCharFormat, QTextCursor, QTextFormat)
from PyQt6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QPlainTextEdit,
                             QPushButton, QSizePolicy, QStyle, QStyledItemDelegate, QTextEdit, QToolButton, QVBoxLayout, QWidget)

from ..ide.design import CODE_FONTS, UI_FONTS, _mix, is_dark
from .icons import pixmap, icon

STAGE_ICONS = {'plan': 'stage_plan', 'design': 'stage_design', 'wire': 'stage_wire', 'code': 'stage_code',
               'move': 'stage_move', 'test': 'stage_test', 'make': 'stage_make'}


def stage_colors(p):
    """One colour per stage: the same hue marks its place on the path and its tools."""
    return {'plan': p['muted'], 'design': p['sky'], 'wire': p['sun'], 'code': p['grape'],
            'move': _mix(p['sky'], p['sage'], .55), 'test': p['sage'], 'make': p['accent']}


def alpha(color, value):
    result = QColor(color)
    result.setAlphaF(value)
    return result


def ink_on(color):
    """Readable ink for text sitting on a filled colour."""
    return '#141413' if QColor(color).lightness() > 165 else '#fffefb'


def ui_font(size, weight=QFont.Weight.Normal):
    font = QFont(UI_FONTS[0])
    font.setFamilies(UI_FONTS)
    font.setPixelSize(round(size))
    font.setWeight(weight)
    return font


def code_font(size, weight=QFont.Weight.Normal):
    font = QFont(CODE_FONTS[0])
    font.setFamilies(CODE_FONTS)
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setPixelSize(round(size))
    font.setWeight(weight)
    return font


class StageButton(QAbstractButton):
    """One step on the path: its state, its name and a line of real project status."""

    def __init__(self, key, title, number):
        super().__init__()
        self.key, self.title, self.number = key, title, number
        self.state, self.summary, self.on_path = 'todo', '', True
        self.colors, self.color, self.scale = None, '#888888', 1
        self.last = False
        self.image = None
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setToolTip(f'{title} (Ctrl+{number})')

    def sizeHint(self):
        return QSize(round(128 * self.scale), round(64 * self.scale))

    def minimumSizeHint(self):
        return QSize(round(96 * self.scale), round(64 * self.scale))

    def set_status(self, status):
        self.state, self.summary, self.on_path = status['state'], status['summary'], status['onPath']
        self.setAccessibleName(f'{self.title}: {self.summary}')
        self.update()

    def _paint_picture(self, painter, rect, quiet):
        """Spark doing this stage, with a small badge for how it is going."""
        s, p = self.scale, self.colors
        size = 44 * s
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setOpacity(.38 if quiet else 1)
        fit = min(size / self.image.width(), size / self.image.height())
        width, height = self.image.width() * fit, self.image.height() * fit
        painter.drawPixmap(QRectF(rect.left() + 2 * s + (size - width) / 2, self.height() / 2 - height / 2, width, height), self.image, QRectF(self.image.rect()))
        painter.setOpacity(1)
        badge = QPointF(rect.left() + 2 * s + size - 6 * s, self.height() / 2 + size / 2 - 7 * s)
        if self.state in ('done', 'problem'):
            tone = self.color if self.state == 'done' else p['danger']
            painter.setPen(QPen(QColor(p['surface']), 1.6))
            painter.setBrush(QColor(tone))
            painter.drawEllipse(badge, 8 * s, 8 * s)
            mark = pixmap('check' if self.state == 'done' else 'warning', ink_on(tone), round(10 * s), 2.0, 3)
            painter.drawPixmap(QPointF(badge.x() - mark.width() / 4, badge.y() - mark.height() / 4), mark)

    def paintEvent(self, _event):
        p, s = self.colors, self.scale
        if not p:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(2 * s, 4 * s, -2 * s, -4 * s)
        color = QColor(self.color)
        if self.isChecked():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(alpha(color, .24 if is_dark(p) else .15))
            painter.drawRoundedRect(rect, 9 * s, 9 * s)
        elif self.underMouse():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p['surface2']))
            painter.drawRoundedRect(rect, 9 * s, 9 * s)
        if self.hasFocus():
            painter.setPen(QPen(QColor(p['focus']), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect, 9 * s, 9 * s)
        radius = 13 * s
        centre = QPointF(rect.left() + 9 * s + radius, self.height() / 2)
        quiet = self.state == 'skip'
        painter.setPen(Qt.PenStyle.NoPen)
        if self.image is not None and not self.image.isNull():
            self._paint_picture(painter, rect, quiet)
            radius = 20 * s
            centre = QPointF(rect.left() + 4 * s + radius, self.height() / 2)
            glyph = None
        elif self.state == 'done':
            painter.setBrush(color)
            painter.drawEllipse(centre, radius, radius)
            glyph = pixmap('check', ink_on(self.color), round(14 * s), 2.0, 3)
        elif self.state == 'problem':
            painter.setBrush(QColor(p['danger']))
            painter.drawEllipse(centre, radius, radius)
            glyph = pixmap('warning', ink_on(p['danger']), round(15 * s), 2.0, 2.4)
        else:
            ring = QPen(QColor(p['faint'] if quiet else self.color if self.state == 'active' or self.isChecked() else p['border']),
                        2 if self.state == 'active' else 1.4)
            if quiet:
                ring.setDashPattern([2.5, 2.5])
            painter.setPen(ring)
            painter.setBrush(alpha(color, .16) if self.state == 'active' else Qt.BrushStyle.NoBrush)
            painter.drawEllipse(centre, radius - 1, radius - 1)
            tone = p['faint'] if quiet else self.color if self.isChecked() or self.state == 'active' else p['muted']
            glyph = pixmap(STAGE_ICONS[self.key], tone, round(15 * s), 2.0, 2)
        if glyph is not None:
            painter.drawPixmap(QPointF(centre.x() - glyph.width() / 4, centre.y() - glyph.height() / 4), glyph)
        left = centre.x() + radius + 8 * s
        chevron = 0 if self.last else 12 * s
        width = rect.right() - left - chevron - 2 * s
        title_font = ui_font(13 * s, QFont.Weight.Bold if self.isChecked() else QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QColor(p['faint'] if quiet else p['text']))
        painter.drawText(QRectF(left, centre.y() - 17 * s, width, 18 * s), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.title)
        small = ui_font(11 * s)
        painter.setFont(small)
        painter.setPen(QColor(p['faint'] if quiet else p['danger'] if self.state == 'problem' else p['muted']))
        summary = QFontMetrics(small).elidedText(self.summary, Qt.TextElideMode.ElideRight, max(10, int(width)))
        painter.drawText(QRectF(left, centre.y() + 1 * s, width, 16 * s), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, summary)
        if not self.last:
            x, y = rect.right() - 6 * s, centre.y()
            painter.setPen(QPen(QColor(p['faint']), 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPolyline(QPolygonF([QPointF(x - 3 * s, y - 5 * s), QPointF(x + 1 * s, y), QPointF(x - 3 * s, y + 5 * s)]))
        painter.end()


class PathBar(QFrame):
    """The whole project at a glance. The stages are the navigation."""
    chosen = pyqtSignal(str)

    def __init__(self, stages):
        super().__init__()
        self.setObjectName('MakerPath')
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(0)
        self.buttons = {}
        for number, (key, title) in enumerate(stages, 1):
            item = StageButton(key, title, number)
            item.toggled.connect(lambda checked, k=key: checked and self.chosen.emit(k))
            layout.addWidget(item, 1)
            self.buttons[key] = item
        item.last = True
        # Exclusive buttons cannot all be off, so a hidden one holds the check while on Home, Learn or Settings.
        self.none = StageButton('plan', '', 0)
        self.none.setParent(self)
        self.none.hide()
        # Only this project's stages show. The rest wait behind More, so the path never lies about what is needed.
        end = QVBoxLayout()
        end.setContentsMargins(8, 0, 4, 0)
        end.setSpacing(3)
        self.count = QLabel()
        self.count.setObjectName('MakerPathCount')
        self.count.setAlignment(Qt.AlignmentFlag.AlignRight)
        end.addWidget(self.count)
        self.more = QPushButton('More')
        self.more.setObjectName('MakerChip')
        self.more.setCheckable(True)
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.setAccessibleName('Show the stages this project does not need')
        self.more.toggled.connect(lambda _on: self.set_statuses(self.statuses))
        end.addWidget(self.more, 0, Qt.AlignmentFlag.AlignRight)
        layout.addLayout(end)
        self.statuses = []

    def set_colors(self, palette, scale):
        colors = stage_colors(palette)
        for key, item in self.buttons.items():
            item.colors, item.color, item.scale = palette, colors[key], scale
            item.update()
        self.setFixedHeight(round(66 * scale))

    def set_statuses(self, statuses):
        self.statuses = statuses
        shown = []
        for status in statuses:
            button = self.buttons[status['id']]
            button.set_status(status)
            visible = status['onPath'] or self.more.isChecked()
            button.setVisible(visible)
            button.last = False
            if visible:
                shown.append(button)
        if shown:
            shown[-1].last = True
        on_path = [s for s in statuses if s['onPath']]
        done = sum(1 for s in on_path if s['state'] == 'done')
        self.count.setText(f'All {len(on_path)} done' if on_path and done == len(on_path) else f'{done} of {len(on_path)} done')
        hidden = len(statuses) - len(on_path)
        self.more.setVisible(hidden > 0)
        self.more.setText('Fewer' if self.more.isChecked() else f'More ({hidden})')

    def select(self, key):
        target = self.buttons.get(key) or self.none
        target.blockSignals(True)
        target.setChecked(True)
        target.blockSignals(False)


class Toast(QLabel):
    """A short message over the work area. Errors stay a little longer."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName('Toast')
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)

    def say(self, message, error=False):
        self.setProperty('state', 'error' if error else 'info')
        self.style().unpolish(self)
        self.style().polish(self)
        self.setText(message)
        self.place()
        self.show()
        self.raise_()
        self.timer.start(7000 if error else 3800)

    def place(self):
        parent = self.parentWidget()
        width = min(620, parent.width() - 48)
        self.setFixedWidth(width)
        self.setFixedHeight(self.heightForWidth(width) if self.heightForWidth(width) > 0 else self.sizeHint().height())
        bottom = getattr(parent, 'toast_bottom', lambda: parent.height() - 24)()
        self.move((parent.width() - width) // 2, bottom - self.height() - 12)


class Spotlight(QWidget):
    """'Show me': a ring around one control. It never blocks the mouse or traps anyone."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.hide()
        self.target, self.color, self.phase = QRectF(), QColor('#3f7fbf'), 0.0
        self.followed = None
        self.tracker = QTimer(self)
        self.tracker.setInterval(150)
        self.tracker.timeout.connect(self._track)
        self.animation = QVariantAnimation(self)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.setDuration(1100)
        self.animation.setLoopCount(3)
        self.animation.setEasingCurve(QEasingCurve.Type.OutQuart)
        self.animation.valueChanged.connect(self._tick)
        self.animation.finished.connect(lambda: self.followed is None and self.hide())
        self.hold = QTimer(self)
        self.hold.setSingleShot(True)
        self.hold.timeout.connect(self.hide)

    def _tick(self, value):
        self.phase = value
        self.update()

    def follow(self, widget, color, still=False):
        """Keep a ring on one control until the step is done, wherever the window goes."""
        self.followed, self.color = widget, QColor(color)
        self.animation.stop()
        self.animation.setLoopCount(1 if still else -1)
        self.animation.setDuration(1500)
        self._track()
        if not still:
            self.animation.start()
        self.tracker.start()

    def stop_following(self):
        self.followed = None
        self.tracker.stop()
        self.animation.stop()
        self.hide()

    def _track(self):
        widget, root = self.followed, self.parentWidget()
        if widget is None:
            return
        if not widget.isVisible():
            self.hide()
            return
        self.setGeometry(root.rect())
        self.target = QRectF(QRect(widget.mapTo(root, QPoint(0, 0)), widget.size())).adjusted(-3, -3, 3, 3)
        self.raise_()
        self.show()
        self.update()

    def show_on(self, widget, color, still=False):
        self.followed = None
        self.tracker.stop()
        self.animation.setLoopCount(3)
        self.animation.setDuration(1100)
        root = self.parentWidget()
        self.setGeometry(root.rect())
        self.target = QRectF(QRect(widget.mapTo(root, QPoint(0, 0)), widget.size())).adjusted(-3, -3, 3, 3)
        self.color = QColor(color)
        self.raise_()
        self.show()
        if still:
            self.phase = 0
            self.update()
            self.hold.start(2600)
        else:
            self.animation.stop()
            self.animation.start()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(self.color, 2.5))
        painter.drawRoundedRect(self.target, 10, 10)
        grow = 12 * self.phase
        painter.setPen(QPen(alpha(self.color, .7 * (1 - self.phase)), 3))
        painter.drawRoundedRect(self.target.adjusted(-grow, -grow, grow, grow), 10 + grow, 10 + grow)
        painter.end()


class ToolButton(QToolButton):
    """A labelled tool: icon over a short word, so nobody has to guess."""

    def __init__(self, icon_name, label, tip, slot=None):
        super().__init__()
        self.icon_name = icon_name
        self.setObjectName('MakerTool')
        self.setText(label)
        self.setToolTip(tip)
        self.setAccessibleName(label)
        self.setAccessibleDescription(tip)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setIconSize(QSize(22, 22))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        if slot:
            self.clicked.connect(lambda _checked=False: slot())


class Ribbon(QFrame):
    """Named groups of tools in one row. Labels drop away when the window gets narrow."""

    def __init__(self):
        super().__init__()
        self.setObjectName('MakerRibbon')
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(10, 4, 10, 4)
        self.row.setSpacing(0)
        self.tools = []
        self.scale = 1
        self.groups = []
        self.show_more = False

    def group(self, title, tools, more=False):
        """A named set of tools. Groups marked more stay hidden until More tools is opened."""
        holder = QWidget()
        outer = QHBoxLayout(holder)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        line = QHBoxLayout()
        line.setSpacing(1)
        for tool in tools:
            line.addWidget(tool)
            self.tools.append(tool)
        box.addLayout(line)
        caption = QLabel(title)
        caption.setObjectName('MakerRibbonTitle')
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(caption)
        if self.row.count():
            rule = QFrame()
            rule.setObjectName('MakerRule')
            rule.setFixedWidth(1)
            outer.addSpacing(7)
            outer.addWidget(rule)
            outer.addSpacing(7)
        outer.addLayout(box)
        self.row.addWidget(holder)
        self.groups.append((holder, tools, more))
        holder.setVisible(not more or self.show_more)

    def set_more(self, shown):
        self.show_more = shown
        for holder, _tools, more in self.groups:
            holder.setVisible(not more or shown)
        self.fit()

    def tail(self, widget):
        self.row.addStretch(1)
        self.row.addWidget(widget)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def fit(self):
        shown = [tool for _holder, tools, more in self.groups if not more or self.show_more for tool in tools]
        wide = sum(58 * self.scale for _ in shown) + 200 < self.width()
        style = Qt.ToolButtonStyle.ToolButtonTextUnderIcon if wide else Qt.ToolButtonStyle.ToolButtonIconOnly
        for tool in self.tools:
            tool.setToolButtonStyle(style)
            if wide:   # As wide as its words, so "Draw a shape" is never cut short.
                words = tool.fontMetrics().horizontalAdvance(tool.text()) + round(16 * self.scale)
                tool.setFixedSize(max(round(58 * self.scale), words), round(46 * self.scale))
            else:
                tool.setFixedSize(round(38 * self.scale), round(36 * self.scale))


class Number(QDoubleSpinBox):
    """A number field that only changes when it has been clicked, so scrolling a panel can never edit a part."""

    def __init__(self, value=0, minimum=-10000, maximum=10000, decimals=2):
        super().__init__()
        self.setRange(minimum, maximum)
        self.setDecimals(decimals)
        self.setValue(value)
        self.setKeyboardTracking(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCorrectionMode(QAbstractSpinBox.CorrectionMode.CorrectToNearestValue)

    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()

    def textFromValue(self, value):
        return f'{value:.{self.decimals()}f}'.rstrip('0').rstrip('.') if self.decimals() else f'{value:.0f}'


class Vec3(QWidget):
    """Three numbers on one line, with the axis colours used by the 3D view."""
    changed = pyqtSignal()
    AXES = (('X', '#d9534f'), ('Y', '#5a9e4b'), ('Z', '#4a7fd0'))

    def __init__(self, minimum=-100000, maximum=100000, decimals=2, label=''):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.fields = []
        for name, color in self.AXES:
            tag = QLabel(name)
            tag.setStyleSheet(f'color: {color}; font-weight: 700; font-size: 11px; background: transparent;')
            field = Number(0, minimum, maximum, decimals)
            field.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
            field.setObjectName('MakerAxis')
            field.setMinimumWidth(30)
            field.setAccessibleName(f'{label} {name}')
            field.valueChanged.connect(lambda _value: self.changed.emit())
            row.addWidget(tag)
            row.addWidget(field, 1)
            self.fields.append(field)

    def values(self):
        return [field.value() for field in self.fields]

    def set_values(self, values):
        for field, value in zip(self.fields, values):
            field.blockSignals(True)
            field.setValue(value)
            field.blockSignals(False)


class HistoryDelegate(QStyledItemDelegate):
    """The feature tree: what each step made, with folded-in parts shown quieter."""
    colors, scale = None, 1

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), round(38 * self.scale))

    def paint(self, painter, option, index):
        row = index.data(Qt.ItemDataRole.UserRole)
        if not self.colors or not row:
            return super().paint(painter, option, index)
        p, s = self.colors, self.scale
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(1, 1, -1, -1)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        if selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p['accent_soft']))
            painter.drawRoundedRect(rect, 7 * s, 7 * s)
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p['surface2']))
            painter.drawRoundedRect(rect, 7 * s, 7 * s)
        folded = row['folded']
        tone = p['faint'] if folded else p['text']
        pix = pixmap(row['icon'], p['faint'] if folded else row['color'], round(17 * s), 2.0, 1.9)
        painter.drawPixmap(QPointF(rect.left() + 8 * s, rect.center().y() - pix.height() / 4), pix)
        left = rect.left() + 33 * s
        width = rect.width() - 40 * s
        font = ui_font(13 * s, QFont.Weight.DemiBold if selected else QFont.Weight.Medium)
        painter.setFont(font)
        painter.setPen(QColor(tone))
        name = QFontMetrics(font).elidedText(row['name'], Qt.TextElideMode.ElideRight, max(10, int(width)))
        painter.drawText(QRectF(left, rect.top() + 3 * s, width, 17 * s), Qt.AlignmentFlag.AlignVCenter, name)
        painter.setFont(ui_font(11 * s))
        painter.setPen(QColor(p['faint'] if folded else p['muted']))
        painter.drawText(QRectF(left, rect.top() + 19 * s, width, 14 * s), Qt.AlignmentFlag.AlignVCenter, row['note'])
        painter.restore()


class ReportDelegate(QStyledItemDelegate):
    """Test results: a clear pass, fail or still-to-prove mark, then the evidence."""
    colors, scale = None, 1

    def _detail_height(self, width, text):
        metrics = QFontMetrics(ui_font(12 * self.scale))
        return metrics.boundingRect(QRect(0, 0, max(40, int(width)), 400), Qt.TextFlag.TextWordWrap, text).height()

    def sizeHint(self, option, index):
        row = index.data(Qt.ItemDataRole.UserRole)
        s = self.scale
        width = (option.rect.width() or 240) - 48 * s
        return QSize(option.rect.width(), round(32 * s + self._detail_height(width, row['detail']) if row else 40))

    def paint(self, painter, option, index):
        row = index.data(Qt.ItemDataRole.UserRole)
        if not self.colors or not row:
            return super().paint(painter, option, index)
        p, s = self.colors, self.scale
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(1, 1, -1, -1)
        if option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p['surface2']))
            painter.drawRoundedRect(rect, 7 * s, 7 * s)
        colors = {'pass': p['success'], 'fail': p['danger'], 'wait': p['faint']}
        tone = colors[row['state']]
        centre = QPointF(rect.left() + 18 * s, rect.top() + 17 * s)
        painter.setPen(Qt.PenStyle.NoPen if row['state'] != 'wait' else QPen(QColor(tone), 1.5))
        painter.setBrush(QColor(tone) if row['state'] != 'wait' else Qt.BrushStyle.NoBrush)
        painter.drawEllipse(centre, 9 * s, 9 * s)
        if row['state'] != 'wait':
            pix = pixmap('check' if row['state'] == 'pass' else 'close', ink_on(tone), round(12 * s), 2.0, 3.2)
            painter.drawPixmap(QPointF(centre.x() - pix.width() / 4, centre.y() - pix.height() / 4), pix)
        left, width = rect.left() + 36 * s, rect.width() - 44 * s
        font = ui_font(13 * s, QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(p['text']))
        title = QFontMetrics(font).elidedText(row['title'], Qt.TextElideMode.ElideRight, max(10, int(width)))
        painter.drawText(QRectF(left, rect.top() + 7 * s, width, 20 * s), Qt.AlignmentFlag.AlignVCenter, title)
        painter.setFont(ui_font(12 * s))
        painter.setPen(QColor(p['muted']))
        painter.drawText(QRectF(left, rect.top() + 27 * s, width, rect.height() - 29 * s), int(Qt.TextFlag.TextWordWrap), row['detail'])
        painter.restore()


class ChoiceTile(QAbstractButton):
    """One choice among a few, with a picture: used to say what a project is."""

    def __init__(self, title, detail, image=None):
        super().__init__()
        self.title, self.detail, self.image = title, detail, image
        self.colors, self.scale = None, 1
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(title)
        self.setAccessibleDescription(detail)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(round(150 * self.scale), round(176 * self.scale))

    def paintEvent(self, _event):
        p, s = self.colors, self.scale
        if not p:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        checked = self.isChecked()
        painter.setBrush(QColor(p['accent_soft'] if checked else p['surface2'] if self.underMouse() else p['surface']))
        painter.setPen(QPen(QColor(p['accent'] if checked else p['focus'] if self.hasFocus() else p['border']), 2 if checked or self.hasFocus() else 1))
        painter.drawRoundedRect(rect, 12 * s, 12 * s)
        top = rect.top() + 10 * s
        if self.image is not None and not self.image.isNull():
            size = 84 * s
            painter.drawPixmap(QRectF(rect.center().x() - size / 2, top, size, size), self.image, QRectF(self.image.rect()))
        top += 90 * s
        painter.setFont(ui_font(13 * s, QFont.Weight.Bold))
        painter.setPen(QColor(p['text']))
        painter.drawText(QRectF(rect.left() + 10 * s, top, rect.width() - 20 * s, 20 * s), Qt.AlignmentFlag.AlignCenter, self.title)
        painter.setFont(ui_font(11 * s))
        painter.setPen(QColor(p['muted']))
        painter.drawText(QRectF(rect.left() + 10 * s, top + 21 * s, rect.width() - 20 * s, rect.bottom() - top - 24 * s),
                         int(Qt.AlignmentFlag.AlignHCenter) | int(Qt.TextFlag.TextWordWrap), self.detail)
        painter.end()


class KindTile(QAbstractButton):
    """What will you make? One big picture tile per kind of project, with its level and time."""

    def __init__(self, title, detail, meta, image=None):
        super().__init__()
        self.title, self.detail, self.meta, self.image = title, detail, meta, image
        self.colors, self.scale, self.ring = None, 1, False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(f'{title}. {detail} {" · ".join(meta)}')
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(round(220 * self.scale), round(246 * self.scale))

    def minimumSizeHint(self):
        return QSize(round(150 * self.scale), round(246 * self.scale))

    def paintEvent(self, _event):
        p, s = self.colors, self.scale
        if not p:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        lit = self.underMouse() or self.hasFocus() or self.ring
        painter.setBrush(QColor(p['surface']))
        painter.setPen(QPen(QColor(p['accent'] if self.ring else p['focus'] if self.hasFocus() else p['faint'] if lit else p['border']),
                            2 if lit else 1))
        painter.drawRoundedRect(rect, 16 * s, 16 * s)
        well = QRectF(rect.left() + 12 * s, rect.top() + 12 * s, rect.width() - 24 * s, 118 * s)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p['surface2']))
        painter.drawRoundedRect(well, 11 * s, 11 * s)
        if self.image is not None and not self.image.isNull():
            fit = min((well.width() - 16 * s) / self.image.width(), (well.height() - 12 * s) / self.image.height())
            w, h = self.image.width() * fit, self.image.height() * fit
            painter.drawPixmap(QRectF(well.center().x() - w / 2, well.center().y() - h / 2, w, h), self.image, QRectF(self.image.rect()))
        left, width = rect.left() + 14 * s, rect.width() - 28 * s
        top = well.bottom() + 12 * s
        painter.setFont(ui_font(16 * s, QFont.Weight.ExtraBold))
        painter.setPen(QColor(p['text']))
        painter.drawText(QRectF(left, top, width, 22 * s), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         QFontMetrics(ui_font(16 * s, QFont.Weight.ExtraBold)).elidedText(self.title, Qt.TextElideMode.ElideRight, int(width)))
        painter.setFont(ui_font(13 * s))
        painter.setPen(QColor(p['muted']))
        painter.drawText(QRectF(left, top + 24 * s, width, 36 * s), int(Qt.AlignmentFlag.AlignLeft) | int(Qt.TextFlag.TextWordWrap), self.detail)
        x, y = left, rect.bottom() - 34 * s
        chip_font = ui_font(11 * s, QFont.Weight.Bold)
        painter.setFont(chip_font)
        for word in self.meta:
            w = QFontMetrics(chip_font).horizontalAdvance(word) + 16 * s
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p['surface2']))
            painter.drawRoundedRect(QRectF(x, y, w, 22 * s), 11 * s, 11 * s)
            painter.setPen(QColor(p['muted']))
            painter.drawText(QRectF(x, y, w, 22 * s), Qt.AlignmentFlag.AlignCenter, word)
            x += w + 6 * s
        painter.end()


class PartCard(QAbstractButton):
    """A part you can add: its picture, its name and what it does, in plain words."""

    def __init__(self, title, detail, image):
        super().__init__()
        self.title, self.detail, self.image = title, detail, image
        self.colors, self.scale = None, 1
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName('Add ' + title)
        self.setAccessibleDescription(detail)
        self.setToolTip(detail)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(round(250 * self.scale), round(84 * self.scale))

    def paintEvent(self, _event):
        p, s = self.colors, self.scale
        if not p:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        hot = self.underMouse() or self.hasFocus()
        painter.setBrush(QColor(p['surface2'] if self.underMouse() else p['surface']))
        painter.setPen(QPen(QColor(p['accent'] if hot else p['line']), 1.4 if hot else 1))
        painter.drawRoundedRect(rect, 11 * s, 11 * s)
        size = 66 * s
        if self.image is not None and not self.image.isNull():
            fit = min(size / self.image.width(), size / self.image.height())
            width, height = self.image.width() * fit, self.image.height() * fit
            painter.drawPixmap(QRectF(rect.left() + 8 * s + (size - width) / 2, rect.center().y() - height / 2, width, height), self.image, QRectF(self.image.rect()))
        left = rect.left() + size + 18 * s
        painter.setFont(ui_font(14 * s, QFont.Weight.Bold))
        painter.setPen(QColor(p['text']))
        painter.drawText(QRectF(left, rect.top() + 11 * s, rect.width() - size - 26 * s, 20 * s), Qt.AlignmentFlag.AlignVCenter, self.title)
        painter.setFont(ui_font(12 * s))
        painter.setPen(QColor(p['muted']))
        painter.drawText(QRectF(left, rect.top() + 33 * s, rect.width() - size - 26 * s, rect.height() - 38 * s), int(Qt.TextFlag.TextWordWrap), self.detail)
        painter.end()


class HardwareHighlighter(QSyntaxHighlighter):
    WORDS = re.compile(r'\b(read analog|read distance|into|write|servo|pwm|set|to|if|else|end)\b')
    VALUES = re.compile(r'\b(high|low|[AD]\d+)\b')
    NUMBER = re.compile(r'(?<![\w.])\d+(?:\.\d+)?')

    def __init__(self, document):
        super().__init__(document)
        self.formats = {}

    def set_colors(self, p):
        self.formats = {}
        for key, color in (('word', p['syn_cmd']), ('value', p['syn_word']), ('number', p['syn_num']), ('comment', p['syn_com'])):
            shape = QTextCharFormat()
            shape.setForeground(QColor(color))
            if key == 'word':
                shape.setFontWeight(QFont.Weight.DemiBold)
            self.formats[key] = shape
        self.rehighlight()

    def highlightBlock(self, line):
        if not self.formats:
            return
        code, _, _comment = line.partition('#')
        for pattern, key in ((self.NUMBER, 'number'), (self.VALUES, 'value'), (self.WORDS, 'word')):
            for match in pattern.finditer(code):
                self.setFormat(match.start(), match.end() - match.start(), self.formats[key])
        if len(code) < len(line):
            self.setFormat(len(code), len(line) - len(code), self.formats['comment'])


class _Gutter(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.gutter_width(), 0)

    def paintEvent(self, event):
        self.editor.paint_gutter(event)


class CodeEditor(QPlainTextEdit):
    """The hardware code editor: line numbers, colours and a marked error line."""

    def __init__(self):
        super().__init__()
        self.setObjectName('MakerCode')
        self.gutter = _Gutter(self)
        self.highlighter = HardwareHighlighter(self.document())
        self.error_line = None
        self.run_line = None
        self.colors = None
        self.blockCountChanged.connect(lambda _count: self.setViewportMargins(self.gutter_width(), 0, 0, 0))
        self.updateRequest.connect(self._scroll_gutter)
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)
        self.setTabChangesFocus(True)

    def set_colors(self, p, scale=1):
        self.colors = p
        self.setFont(code_font(14 * scale))
        self.highlighter.set_colors(p)
        self.gutter.update()
        self._mark()

    def gutter_width(self):
        digits = max(2, len(str(self.blockCount())))
        return 18 + self.fontMetrics().horizontalAdvance('9') * digits

    def _scroll_gutter(self, rect, dy):
        if dy:
            self.gutter.scroll(0, dy)
        else:
            self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        box = self.contentsRect()
        self.gutter.setGeometry(QRect(box.left(), box.top(), self.gutter_width(), box.height()))

    def paint_gutter(self, event):
        if not self.colors:
            return
        p = self.colors
        painter = QPainter(self.gutter)
        painter.fillRect(event.rect(), QColor(p['editor_bg']))
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        painter.setFont(self.font())
        while block.isValid() and top <= event.rect().bottom():
            bottom = top + self.blockBoundingRect(block).height()
            number = block.blockNumber() + 1
            if block.isVisible() and bottom >= event.rect().top():
                painter.setPen(QColor(p['danger'] if number == self.error_line else p['gutter']))
                painter.drawText(QRectF(0, top, self.gutter.width() - 8, self.fontMetrics().height()), Qt.AlignmentFlag.AlignRight, str(number))
            block = block.next()
            top = bottom
        painter.end()

    def mark_error(self, line):
        self.error_line = line
        self._mark()
        self.gutter.update()

    def _mark(self):
        selections = []
        if self.colors and self.error_line:
            block = self.document().findBlockByNumber(self.error_line - 1)
            if block.isValid():
                mark = QTextEdit.ExtraSelection()
                mark.format.setBackground(QColor(self.colors['err_hl']))
                mark.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
                mark.cursor = QTextCursor(block)
                selections.append(mark)
        self.setExtraSelections(selections)


class KeyTimeline(QWidget):
    """A real timeline: one row per hinge, keyframes as diamonds, a playhead you can drag."""
    key_chosen = pyqtSignal(int, int)       # track, key (-1, -1 for none)
    key_moved = pyqtSignal(int, int, float)  # track, key, seconds
    key_added = pyqtSignal(int, float)      # track, seconds
    valueChanged = pyqtSignal(int)          # the playhead, 0..1000, like a slider

    def __init__(self):
        super().__init__()
        self.setAccessibleName('Animation timeline. Drag the playhead to scrub. Double-click a row to add a keyframe.')
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.tracks, self.names, self.duration = [], [], 3.0
        self.fraction, self.selected = 0.0, (-1, -1)
        self.colors = {'bg': '#fffefb', 'text': '#141413', 'border': '#e2ded2', 'muted': '#6f6d66', 'accent': '#d97757', 'surface2': '#f1efe7', 'faint': '#aeaba1'}
        self.scale = 1
        self._drag = None
        self.setMinimumHeight(72)

    def sizeHint(self):
        return QSize(500, self._height())

    def _height(self):
        # One big bar you can drag: rows are tall enough to grab with a finger or a shaky mouse.
        return round((30 + 44 * max(2, len(self.tracks)) + 8) * self.scale)

    def _left(self):
        return 112 * self.scale

    def _x(self, seconds):
        return self._left() + (self.width() - self._left() - 14 * self.scale) * (seconds / self.duration if self.duration else 0)

    def _seconds(self, x):
        span = max(1, self.width() - self._left() - 14 * self.scale)
        return max(0.0, min(self.duration, (x - self._left()) / span * self.duration))

    def _row_y(self, row):
        return (30 + 44 * row + 22) * self.scale

    def set_data(self, tracks, names, duration):
        self.tracks, self.names, self.duration = tracks, names, duration or 1
        if self.selected[0] >= len(tracks) or (self.selected[0] >= 0 and self.selected[1] >= len(tracks[self.selected[0]]['keyframes'])):
            self.selected = (-1, -1)
        self.setFixedHeight(self._height())
        self.update()

    def set_fraction(self, fraction):
        self.fraction = max(0.0, min(1.0, fraction))
        self.update()

    def value(self):
        return round(self.fraction * 1000)

    def setValue(self, value):
        self.set_fraction(value / 1000)
        self.valueChanged.emit(self.value())

    def _key_at(self, point):
        for t, track in enumerate(self.tracks):
            for k, key in enumerate(track['keyframes']):
                if abs(point.x() - self._x(key['time'])) <= 8 * self.scale and abs(point.y() - self._row_y(t)) <= 11 * self.scale:
                    return t, k
        return None

    def paintEvent(self, _event):
        p, s = self.colors, self.scale
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(p['bg']))
        left, top = self._left(), 26 * s
        painter.setFont(code_font(10 * s))
        whole = max(1, round(self.duration / 8 + .5))
        second = 0
        while second <= self.duration + 1e-9:
            x = self._x(second)
            painter.setPen(QColor(p['border']))
            painter.drawLine(QPointF(x, top - 5 * s), QPointF(x, self.height()))
            painter.setPen(QColor(p['muted']))
            painter.drawText(QRectF(x - 20 * s, 2 * s, 40 * s, 17 * s), Qt.AlignmentFlag.AlignCenter, f'{second:g}s')
            second += whole
        if not self.tracks:
            painter.setFont(ui_font(12 * s))
            painter.setPen(QColor(p['muted']))
            painter.drawText(QRectF(left, top, self.width() - left, 44 * s), Qt.AlignmentFlag.AlignVCenter, 'Swing a hinge and press Save this pose. Your poses show here.')
        for t, track in enumerate(self.tracks):
            y = self._row_y(t)
            painter.setPen(QPen(QColor(p['border']), 1))
            painter.drawLine(QPointF(left, y), QPointF(self.width() - 14 * s, y))
            painter.setFont(ui_font(12 * s, QFont.Weight.Medium))
            painter.setPen(QColor(p['text']))
            name = QFontMetrics(painter.font()).elidedText(self.names[t] if t < len(self.names) else 'Hinge', Qt.TextElideMode.ElideRight, int(left - 16 * s))
            painter.drawText(QRectF(8 * s, y - 12 * s, left - 12 * s, 24 * s), Qt.AlignmentFlag.AlignVCenter, name)
            keys = track['keyframes']
            painter.setPen(QPen(alpha(p['accent'], .55), 2))
            for a, b in zip(keys, keys[1:]):
                painter.drawLine(QPointF(self._x(a['time']), y), QPointF(self._x(b['time']), y))
            for k, key in enumerate(keys):
                x, size = self._x(key['time']), 6.5 * s
                diamond = QPolygonF([QPointF(x, y - size), QPointF(x + size, y), QPointF(x, y + size), QPointF(x - size, y)])
                chosen = self.selected == (t, k)
                painter.setBrush(QColor(p['accent'] if chosen else p['bg']))
                painter.setPen(QPen(QColor(p['accent']), 2))
                painter.drawPolygon(diamond)
        x = self._x(self.fraction * self.duration)
        painter.setPen(QPen(QColor(p['text']), 1.6))
        painter.drawLine(QPointF(x, 18 * s), QPointF(x, self.height()))
        painter.setBrush(QColor(p['text']))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPolygon(QPolygonF([QPointF(x - 6 * s, 12 * s), QPointF(x + 6 * s, 12 * s), QPointF(x + 6 * s, 18 * s), QPointF(x, 25 * s), QPointF(x - 6 * s, 18 * s)]))
        painter.end()

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return
        self.setFocus()
        point = event.position()
        hit = self._key_at(point)
        if hit:
            self.selected = hit
            self.key_chosen.emit(*hit)
            track, key = hit
            keys = self.tracks[track]['keyframes']
            self._drag = ('key', track, key) if 0 < key < len(keys) - 1 else None
        else:
            self.selected = (-1, -1)
            self.key_chosen.emit(-1, -1)
            self._drag = ('head',)
            self.setValue(round(self._seconds(point.x()) / self.duration * 1000))
        self.update()

    def mouseMoveEvent(self, event):
        point = event.position()
        if not self._drag:
            self.setCursor(Qt.CursorShape.PointingHandCursor if self._key_at(point) else Qt.CursorShape.ArrowCursor)
            return
        if self._drag[0] == 'head':
            self.setValue(round(self._seconds(point.x()) / self.duration * 1000))
        else:
            _, track, key = self._drag
            keys = self.tracks[track]['keyframes']
            low, high = keys[key - 1]['time'] + .01, keys[key + 1]['time'] - .01
            keys[key]['time'] = round(max(low, min(high, self._seconds(point.x()))), 2)
            self.update()

    def mouseReleaseEvent(self, _event):
        if self._drag and self._drag[0] == 'key':
            _, track, key = self._drag
            self.key_moved.emit(track, key, self.tracks[track]['keyframes'][key]['time'])
        self._drag = None

    def mouseDoubleClickEvent(self, event):
        point = event.position()
        if self._key_at(point):
            return
        row = int((point.y() / self.scale - 30) // 44)
        if 0 <= row < len(self.tracks):
            self.key_added.emit(row, round(self._seconds(point.x()), 2))
        self._drag = None
