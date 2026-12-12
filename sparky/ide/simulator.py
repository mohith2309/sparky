# Board Simulator (Sparky 4.0): try a build on a pretend board before you
# wire anything. The real starter code runs; the parts are drawn live (LEDs
# glow, the servo arm turns, the buzzer rings, the OLED shows text, motors
# spin) and the sensors are sliders. Edit the code right here and run it again.

import math

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPen, QRadialGradient
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel,
                             QPlainTextEdit, QScrollArea, QSizePolicy, QSlider,
                             QTabWidget, QVBoxLayout, QWidget)

from ..hw import sim
from ..hw.diagram import short_title
from .design import DAYLIGHT
from .widgets import IconButton, _ButtonTint, _last, _tint_now, text_button

SPEEDS = (("½×", 0.5), ("1×", 1.0), ("2×", 2.0), ("4×", 4.0))
SHORT = {"led": "LED", "button": "Button", "knob": "Knob", "light": "Light sensor",
         "servo": "Servo", "buzzer": "Buzzer", "sonar": "Distance sensor",
         "dht11": "Temp + humidity", "oled": "OLED screen", "neopixel": "NeoPixel strip",
         "motor": "Motor", "relay": "Relay"}
LED_RED = QColor("#ff5a4a")
OLED_INK = QColor("#7fd6ff")
TILE_W, TILE_H, GAP = 178, 158, 12


def short_name(state):
    label = state["label"]
    base = SHORT.get(state["kind"], label)
    tail = label.rsplit(" ", 1)[-1]
    return f"{base} {tail}" if tail.isdigit() else short_title(base, 22)


class BoardView(QWidget):
    """Every part as a tile, drawn from the latest snapshot."""

    def __init__(self, colours):
        super().__init__()
        self.colours = colours
        self.snap = sim.Snapshot()
        self.spin = {}                      # motor var -> wheel angle
        self.setAccessibleName("Pretend board")
        self.setMinimumHeight(TILE_H + 2 * GAP)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

    def c(self, key):
        return QColor(self.colours.get(key, DAYLIGHT[key]))

    def columns(self):
        return max(1, (self.width() - GAP) // (TILE_W + GAP))

    def sizeHint(self):
        n = max(1, len(self.snap.parts))
        cols = 4
        rows = math.ceil(n / cols)
        return QSize(cols * (TILE_W + GAP) + GAP, rows * (TILE_H + GAP) + GAP)

    def heightForWidth(self, width):
        cols = max(1, (width - GAP) // (TILE_W + GAP))
        return math.ceil(max(1, len(self.snap.parts)) / cols) * (TILE_H + GAP) + GAP

    def show_snapshot(self, snap, dt=0.033):
        self.snap = snap
        for var, s in snap.parts.items():
            if s["kind"] == "motor" and s["direction"] != "stopped":
                sign = 1 if s["direction"] == "forward" else -1
                self.spin[var] = (self.spin.get(var, 0) + sign * s["speed"] * 720 * dt) % 360
        self.setMinimumHeight(self.heightForWidth(self.width()))
        self.update()

    def resizeEvent(self, event):
        self.setMinimumHeight(self.heightForWidth(self.width()))
        super().resizeEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cols = self.columns()
        for i, (var, s) in enumerate(self.snap.parts.items()):
            x = GAP + (i % cols) * (TILE_W + GAP)
            y = GAP + (i // cols) * (TILE_H + GAP)
            self.tile(p, QRectF(x, y, TILE_W, TILE_H), var, s)
        p.end()

    def tile(self, p, r, var, s):
        p.setPen(QPen(self.c("line"), 1))
        p.setBrush(self.c("surface"))
        p.drawRoundedRect(r, 12, 12)
        title = QFont(self.font())
        title.setPointSizeF(max(8.0, self.font().pointSizeF() * 0.92))
        title.setWeight(QFont.Weight.DemiBold)
        p.setFont(title)
        p.setPen(self.c("text"))
        p.drawText(r.adjusted(12, 8, -12, 0), Qt.AlignmentFlag.AlignLeft, short_name(s))
        art = QRectF(r.x() + 12, r.y() + 32, r.width() - 24, r.height() - 62)
        words = getattr(self, "art_" + s["kind"], self.art_none)(p, art, var, s)
        small = QFont(self.font())
        small.setPointSizeF(max(7.5, self.font().pointSizeF() * 0.85))
        p.setFont(small)
        p.setPen(self.c("muted"))
        p.drawText(r.adjusted(12, 0, -12, -9),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, words)

    # each art_ draws in `a` and returns the caption under it
    def art_none(self, p, a, var, s):
        return ""

    def _dot(self, p, centre, radius, colour, glow=0.0):
        if glow > 0:
            g = QRadialGradient(centre, radius * 2.6)
            halo = QColor(colour)
            halo.setAlphaF(0.45 * glow)
            g.setColorAt(0, halo)
            halo.setAlphaF(0)
            g.setColorAt(1, halo)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
            p.drawEllipse(centre, radius * 2.6, radius * 2.6)
        p.setPen(QPen(self.c("line").darker(115), 1.2))
        p.setBrush(colour)
        p.drawEllipse(centre, radius, radius)

    def art_led(self, p, a, var, s):
        level = s["level"]
        off = self.c("surface2")
        colour = QColor(LED_RED) if level > 0 else off
        if 0 < level < 1:
            colour = QColor.fromRgbF(off.redF() + (LED_RED.redF() - off.redF()) * level,
                                     off.greenF() + (LED_RED.greenF() - off.greenF()) * level,
                                     off.blueF() + (LED_RED.blueF() - off.blueF()) * level)
        self._dot(p, a.center(), 17, colour, glow=level)
        return "on" if level >= 0.99 else "off" if level == 0 else f"{round(level * 100)}%"

    def art_relay(self, p, a, var, s):
        c = a.center()
        left, right = QPointF(c.x() - 30, c.y() + 8), QPointF(c.x() + 30, c.y() + 8)
        p.setPen(QPen(self.c("muted"), 3, cap=Qt.PenCapStyle.RoundCap))
        end = QPointF(right.x() - 4, right.y() - 2) if s["on"] else QPointF(c.x() + 22, c.y() - 22)
        p.drawLine(left, end)
        for pt in (left, right):
            self._dot(p, pt, 5, self.c("success") if s["on"] else self.c("surface2"))
        return "clicked on" if s["on"] else "off"

    def art_servo(self, p, a, var, s):
        c = QPointF(a.center().x(), a.bottom() - 6)
        radius = min(a.width() / 2 - 8, a.height() - 10)
        arc = QRectF(c.x() - radius, c.y() - radius, 2 * radius, 2 * radius)
        p.setPen(QPen(self.c("line"), 6, cap=Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(arc, 0, 180 * 16)
        angle = s["angle"]
        if angle is not None:
            p.setPen(QPen(self.c("accent"), 6, cap=Qt.PenCapStyle.RoundCap))
            p.drawArc(arc, 180 * 16, -angle * 16)
            rad = math.radians(180 - angle)
            tip = QPointF(c.x() + math.cos(rad) * (radius - 4), c.y() - math.sin(rad) * (radius - 4))
            p.setPen(QPen(self.c("text"), 4, cap=Qt.PenCapStyle.RoundCap))
            p.drawLine(c, tip)
        self._dot(p, c, 6, self.c("text"))
        return "not moved yet" if angle is None else f"{angle}°"

    def art_buzzer(self, p, a, var, s):
        c = QPointF(a.center().x() - 14, a.center().y())
        self._dot(p, c, 16, self.c("text") if s["on"] else self.c("surface2"))
        self._dot(p, c, 4, self.c("surface"))
        if s["on"]:
            p.setBrush(Qt.BrushStyle.NoBrush)
            for i in range(3):
                p.setPen(QPen(self.c("accent"), 2.4, cap=Qt.PenCapStyle.RoundCap))
                rr = 24 + i * 9
                p.drawArc(QRectF(c.x() - rr, c.y() - rr, 2 * rr, 2 * rr), -40 * 16, 80 * 16)
        return f"beeping, {s['freq']} Hz" if s["on"] else "quiet"

    def art_neopixel(self, p, a, var, s):
        colours = s["colors"] or [(0, 0, 0)] * 8
        n = len(colours)
        step = a.width() / n
        lit = 0
        for i, (r, g, b) in enumerate(colours):
            top = max(r, g, b)
            centre = QPointF(a.x() + step * (i + 0.5), a.center().y())
            if top:
                lit += 1
                boost = 255 / top            # starter code is dim on purpose; show the hue
                colour = QColor(min(255, int(r * boost)), min(255, int(g * boost)),
                                min(255, int(b * boost)))
                self._dot(p, centre, min(7.5, step / 2 - 2), colour, glow=0.6)
            else:
                self._dot(p, centre, min(7.5, step / 2 - 2), self.c("surface2"))
        return f"{lit} of {n} lit"

    def art_oled(self, p, a, var, s):
        h = min(a.height(), a.width() / 2)
        screen = QRectF(a.center().x() - h, a.center().y() - h / 2, 2 * h, h)
        p.setPen(QPen(QColor("#2a2a2a"), 3))
        p.setBrush(QColor("#08090c"))
        p.drawRoundedRect(screen, 4, 4)
        mono = QFont("DejaVu Sans Mono")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        mono.setPixelSize(max(8, int(screen.height() / 64 * 10)))
        p.setFont(mono)
        p.setPen(OLED_INK)
        sx, sy = screen.width() / 128, screen.height() / 64
        for x, y, text in s["texts"]:
            p.drawText(QPointF(screen.x() + 3 + x * sx, screen.y() + 3 + (y + 8) * sy), text)
        return "showing text" if s["texts"] else "blank"

    def art_motor(self, p, a, var, s):
        c = a.center()
        self._dot(p, c, 26, self.c("surface2"))
        p.save()
        p.translate(c)
        p.rotate(self.spin.get(var, 0))
        p.setPen(QPen(self.c("accent") if s["speed"] else self.c("muted"), 4,
                      cap=Qt.PenCapStyle.RoundCap))
        for k in range(3):
            p.rotate(120)
            p.drawLine(QPointF(0, 0), QPointF(0, -20))
        p.restore()
        self._dot(p, c, 5, self.c("text"))
        if s["direction"] == "stopped":
            return "stopped"
        return f"{s['direction']}, {round(s['speed'] * 100)}%"

    def art_button(self, p, a, var, s):
        c = a.center()
        self._dot(p, c, 22, self.c("surface2"))
        self._dot(p, c, 14 if s["pressed"] else 16,
                  self.c("accent") if s["pressed"] else self.c("muted"))
        return "pressed" if s["pressed"] else "not pressed"

    def _dial(self, p, a, value, high, colour):
        c = a.center()
        radius = min(a.width(), a.height()) / 2 - 4
        box = QRectF(c.x() - radius, c.y() - radius, 2 * radius, 2 * radius)
        p.setPen(QPen(self.c("line"), 6, cap=Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(box, 225 * 16, -270 * 16)
        p.setPen(QPen(colour, 6, cap=Qt.PenCapStyle.RoundCap))
        p.drawArc(box, 225 * 16, int(-270 * 16 * value / high))

    def art_knob(self, p, a, var, s):
        self._dial(p, a, s["value"], 65535, self.c("accent"))
        return f"reads {s['value']}"

    def art_light(self, p, a, var, s):
        self._dial(p, a, s["value"], 65535, self.c("sun"))
        return f"reads {s['value']}"

    def art_sonar(self, p, a, var, s):
        c = a.center()
        for dx in (-20, 20):
            self._dot(p, QPointF(c.x() + dx, c.y()), 15, self.c("surface2"))
            self._dot(p, QPointF(c.x() + dx, c.y()), 7, self.c("muted"))
        return f"{s['cm']} cm away" if s["cm"] <= 400 else "nothing in range"

    def art_dht11(self, p, a, var, s):
        c = a.center()
        tube = QRectF(c.x() - 7, a.y() + 2, 14, a.height() - 18)
        p.setPen(QPen(self.c("line"), 1.5))
        p.setBrush(self.c("surface2"))
        p.drawRoundedRect(tube, 7, 7)
        fill = (min(50, max(-10, s["temp"])) + 10) / 60
        level = QRectF(tube.x() + 3, tube.bottom() - (tube.height() - 6) * fill - 3,
                       tube.width() - 6, (tube.height() - 6) * fill)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self.c("danger"))
        p.drawRoundedRect(level, 4, 4)
        self._dot(p, QPointF(c.x(), tube.bottom() + 4), 9, self.c("danger"))
        return f"{s['temp']} °C, {s['humidity']}% humid"


class SimPanel(QWidget):
    """Controls, the pretend board, the sensor sliders, printed lines and code."""

    def __init__(self, main_window, plan=None):
        super().__init__()
        self.main = main_window
        self.sim = None
        self.base_plan = None
        self.sliders = {}
        colours = getattr(main_window, "palette_colors", None) or DAYLIGHT
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        bar = QHBoxLayout()
        self.play_button = text_button("Run", "play", "Primary", "Run the code on the pretend board")
        self.play_button.setAutoDefault(False)
        self.play_button.clicked.connect(self.play_pause)
        self.restart_button = IconButton("refresh", "Start again from 0 s")
        self.restart_button.clicked.connect(self.restart)
        self.stop_button = IconButton("stop", "Stop")
        self.stop_button.clicked.connect(self.stop)
        self.speed_box = QComboBox()
        self.speed_box.setAccessibleName("Speed")
        for name, value in SPEEDS:
            self.speed_box.addItem(name, value)
        self.speed_box.setCurrentIndex(1)
        self.speed_box.currentIndexChanged.connect(self.speed_changed)
        self.clock = QLabel("0.0 s")
        self.clock.setObjectName("CardTitle")
        self.clock.setAccessibleName("Pretend time")
        bar.addWidget(self.play_button)
        bar.addWidget(self.restart_button)
        bar.addWidget(self.stop_button)
        bar.addWidget(self.speed_box)
        bar.addStretch(1)
        bar.addWidget(self.clock)
        layout.addLayout(bar)

        self.note = QLabel("")
        self.note.setObjectName("Muted")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.error = QLabel("")
        self.error.setObjectName("SimError")
        self.error.setWordWrap(True)
        self.error.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.error.hide()
        layout.addWidget(self.error)

        middle = QHBoxLayout()
        middle.setSpacing(12)
        self.view = BoardView(colours)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setObjectName("LabDiagram")
        scroll.setWidget(self.view)
        middle.addWidget(scroll, 1)
        self.inputs_box = QWidget()
        self.inputs_box.setObjectName("SimInputs")
        self.inputs_box.setFixedWidth(230)
        self.inputs_layout = QVBoxLayout(self.inputs_box)
        self.inputs_layout.setContentsMargins(12, 10, 12, 10)
        self.inputs_layout.setSpacing(6)
        middle.addWidget(self.inputs_box)
        layout.addLayout(middle, 3)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.printed = QPlainTextEdit()
        self.printed.setReadOnly(True)
        self.printed.setObjectName("Console")
        self.printed.setAccessibleName("What the code printed")
        self.printed.setMaximumBlockCount(sim.MAX_PRINTED)
        self.code_edit = QPlainTextEdit()
        self.code_edit.setObjectName("Console")
        self.code_edit.setAccessibleName("Code to run")
        self.code_edit.setTabStopDistance(32)
        code_page = QWidget()
        cl = QVBoxLayout(code_page)
        cl.setContentsMargins(0, 6, 0, 0)
        cl.addWidget(self.code_edit, 1)
        row = QHBoxLayout()
        self.code_hint = QLabel("Change anything, then press Run. The pretend board runs "
                                "MicroPython code.")
        self.code_hint.setObjectName("Muted")
        reset = text_button("Use Sparky's code", None, "GhostButton")
        reset.clicked.connect(self.reset_code)
        row.addWidget(self.code_hint, 1)
        row.addWidget(reset)
        cl.addLayout(row)
        self.tabs.addTab(self.printed, "Printed")
        self.tabs.addTab(code_page, "Code")
        layout.addWidget(self.tabs, 2)

        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.tick)
        self._shown_lines = 0
        if plan is not None:
            self.set_plan(plan)

    # ---------------------------------------------------------- setup
    def set_plan(self, plan):
        self.stop()
        self.base_plan = plan
        try:
            code, run_plan, note = sim.sim_code(plan)
        except sim.SimError as err:
            self.note.setText(str(err))
            self.play_button.setEnabled(False)
            self.sim = None
            self.view.show_snapshot(sim.Snapshot())
            self.code_edit.setPlainText("")
            self.clear_inputs()
            return
        self.play_button.setEnabled(True)
        self.made_code = code
        self.code_edit.setPlainText(code)
        self.note.setText(note or f"A pretend {run_plan.board.name}, running the same "
                                  "MicroPython starter code you'd flash.")
        self.sim = sim.Simulator(plan, code=code, speed=self.speed_box.currentData())
        self.build_inputs()
        self.view.show_snapshot(self.sim.snapshot())
        self.clock.setText("0.0 s")
        self.printed.clear()
        self._shown_lines = 0
        self.show_error("")

    def clear_inputs(self):
        while self.inputs_layout.count():
            item = self.inputs_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.sliders = {}

    def build_inputs(self):
        self.clear_inputs()
        title = QLabel("Sensors")
        title.setObjectName("CardTitle")
        self.inputs_layout.addWidget(title)
        if not self.sim.inputs:
            none = QLabel("This build has no sensors to move. Its parts only show what "
                          "the code does.")
            none.setObjectName("Muted")
            none.setWordWrap(True)
            self.inputs_layout.addWidget(none)
        labels = {v: label for p, v, label in self.sim.plan.parts}
        kinds = {v: p for p, v, _l in self.sim.plan.parts}
        for var, values in self.sim.inputs.items():
            for name, value in values.items():
                kind = kinds[var]
                spec = sim.DHT_HUMIDITY if name == "humidity" else sim.INPUTS[kind]
                caption = short_name({"label": labels[var], "kind": kind})
                if kind == "dht11":
                    caption = "Temperature" if name == "temp" else "Humidity"
                if spec[2] is None:
                    box = QCheckBox(f"Hold {caption.lower()} down")
                    box.setAccessibleName(f"{caption} pressed")
                    box.toggled.connect(lambda on, v=var, n=name: self.sim.set_input(v, n, on))
                    self.inputs_layout.addWidget(box)
                    self.sliders[(var, name)] = box
                    continue
                low, high, step = spec[2]
                head = QLabel()
                head.setObjectName("CardText")
                slider = QSlider(Qt.Orientation.Horizontal)
                slider.setRange(low, high)
                slider.setSingleStep(step)
                slider.setValue(value)
                slider.setAccessibleName(caption)
                unit = {"cm": " cm", "temp": " °C", "humidity": "%"}.get(name, "")

                def moved(v, var=var, name=name, head=head, caption=caption, unit=unit):
                    head.setText(f"{caption}: {v}{unit}")
                    self.sim.set_input(var, name, v)
                slider.valueChanged.connect(moved)
                moved(value)
                self.inputs_layout.addWidget(head)
                self.inputs_layout.addWidget(slider)
                self.sliders[(var, name)] = slider
        self.inputs_layout.addStretch(1)

    # ---------------------------------------------------------- controls
    def play_pause(self):
        if self.base_plan is None or not self.play_button.isEnabled():
            return
        if self.sim.running:
            self.sim.pause(not self.sim.paused)
        else:
            self.run_code()
        self.update_buttons()

    def run_code(self):
        values = {key: (w.isChecked() if isinstance(w, QCheckBox) else w.value())
                  for key, w in self.sliders.items()}
        if self.sim is not None:
            self.sim.stop()
        self.sim = sim.Simulator(self.base_plan, code=self.code_edit.toPlainText(),
                                 speed=self.speed_box.currentData())
        for (var, name), value in values.items():
            self.sim.set_input(var, name, value)
        self.printed.clear()
        self._shown_lines = 0
        self.show_error("")
        self.sim.start()
        self.timer.start()

    def restart(self):
        if self.sim is not None or self.play_button.isEnabled():
            self.run_code()
            self.update_buttons()

    def stop(self):
        if self.sim is not None:
            self.sim.stop()
        if hasattr(self, "timer"):
            self.timer.stop()
            if self.sim is not None:
                self.tick()
        self.update_buttons()

    def speed_changed(self, *_):
        if self.sim is not None:
            self.sim.speed = self.speed_box.currentData()
            self.sim._real_start = None

    def reset_code(self):
        self.code_edit.setPlainText(getattr(self, "made_code", ""))

    def update_buttons(self):
        running = self.sim is not None and self.sim.running
        paused = running and self.sim.paused
        self.play_button.setText("Pause" if running and not paused else
                                 "Go on" if paused else "Run")
        icon = "pause" if running and not paused else "play"
        if getattr(self.play_button, "icon_name", icon) != icon:
            self.play_button.icon_name = icon
            if _last["palette"] is not None:

                _tint_now(_ButtonTint(self.play_button))
        self.stop_button.setEnabled(running)

    def show_error(self, text):
        self.error.setText(f"The code stopped. {text}" if text else "")
        self.error.setVisible(bool(text))

    def tick(self):
        if self.sim is None:
            return
        snap = self.sim.snapshot()
        self.view.show_snapshot(snap, self.timer.interval() / 1000 * self.sim.speed)
        self.clock.setText(f"{snap.ms / 1000:.1f} s")
        fresh = min(snap.total_printed - self._shown_lines, len(snap.printed))
        if fresh > 0:
            self.printed.appendPlainText("\n".join(snap.printed[-fresh:]))
        self._shown_lines = snap.total_printed
        if snap.error:
            self.show_error(snap.error)
        if not snap.running and self.timer.isActive():
            self.timer.stop()
            self.update_buttons()

    def closeEvent(self, event):
        self.stop()
        super().closeEvent(event)
