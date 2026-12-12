# Flash Station (Sparky 4.0): one window to put anything on any board.
#
# Pick the board (plugged-in boards are found by themselves), pick what to
# send (the open program or a firmware file), read the plan in plain words,
# press Flash. Detection and flashing run on worker threads, so the window
# answers every click straight away.

import re
import tempfile
import threading
from pathlib import Path

from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                             QListWidget, QListWidgetItem, QPlainTextEdit, QProgressBar,
                             QVBoxLayout)

from ..hw import boards as B
from ..hw import detect, firmware
from ..hw.plan import make_plan
from ..hw.run import Hooks, run_plan
from ..hw.tools import Tools
from .widgets import IconButton, text_button

SCRATCH = Path(tempfile.gettempdir()) / "sparky-flash"
OPEN_PROGRAM = "__open__"


class Bridge(QObject):
    """Signals from worker threads back to the window."""
    devices = pyqtSignal(list)
    tools = pyqtSignal(object)
    log = pyqtSignal(str)
    progress = pyqtSignal(int, int)
    step = pyqtSignal(int)
    done = pyqtSignal(object)


def _label(text, name):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


class FlashStation(QDialog):
    def __init__(self, main_window, scan=None, tools=None, auto_refresh=True):
        super().__init__(main_window)
        self.main = main_window
        self.setWindowTitle("Flash Station")
        self.setObjectName("FlashStation")
        self.scan = scan or detect.scan
        self.tools = tools
        self.devices = []
        self.file = None
        self.plan = None
        self.running = False
        self.stop_flag = threading.Event()
        self.bridge = Bridge()
        self.bridge.devices.connect(self.got_devices)
        self.bridge.tools.connect(self.got_tools)
        self.bridge.log.connect(self.add_log)
        self.bridge.progress.connect(self.got_progress)
        self.bridge.step.connect(self.got_step)
        self.bridge.done.connect(self.flash_done)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(8)
        layout.addWidget(_label("Flash Station", "SubHeading"))
        layout.addWidget(_label("Put your program, or any firmware, on a real board. "
                                "Sparky shows every step before it starts.", "CardText"))

        top = QHBoxLayout()
        board_col = QVBoxLayout()
        board_col.addWidget(_label("Board", "FieldLabel"))
        self.board_box = QComboBox()
        self.board_box.setAccessibleName("Board")
        for board in B.BOARDS:
            self.board_box.addItem(board.name, board.id)
        self.board_box.activated.connect(self.replan)
        board_col.addWidget(self.board_box)
        top.addLayout(board_col, 1)

        where_col = QVBoxLayout()
        where_row = QHBoxLayout()
        where_row.addWidget(_label("Plugged in", "FieldLabel"))
        where_row.addStretch(1)
        refresh = IconButton("refresh", "Look for boards again", size=15)
        refresh.clicked.connect(self.refresh)
        where_row.addWidget(refresh)
        where_col.addLayout(where_row)
        self.where_box = QComboBox()
        self.where_box.setAccessibleName("Where the board is plugged in")
        self.where_box.activated.connect(self.where_chosen)
        where_col.addWidget(self.where_box)
        top.addLayout(where_col, 1)
        layout.addLayout(top)

        layout.addWidget(_label("What to send", "FieldLabel"))
        what = QHBoxLayout()
        self.what_box = QComboBox()
        self.what_box.setAccessibleName("What to send")
        self.what_box.addItem("The program that's open", OPEN_PROGRAM)
        self.what_box.activated.connect(self.replan)
        what.addWidget(self.what_box, 1)
        choose = text_button("Choose a file…", "open", "GhostButton",
                             ".uf2, .bin, .hex, .py or an Arduino sketch")
        choose.clicked.connect(self.choose_file)
        what.addWidget(choose)
        layout.addLayout(what)

        self.erase = QCheckBox("Erase the whole board first (ESP boards: do this when "
                               "installing MicroPython the first time)")
        self.erase.toggled.connect(self.replan)
        layout.addWidget(self.erase)

        layout.addWidget(_label("THE PLAN", "SectionTitle"))
        self.steps = QListWidget()
        self.steps.setAccessibleName("The plan")
        self.steps.setMinimumHeight(150)
        self.steps.setWordWrap(True)            # long STOP reasons must be readable
        layout.addWidget(self.steps, 3)

        buttons = QHBoxLayout()
        self.result = _label("", "CardText")
        buttons.addWidget(self.result, 1)
        self.stop_button = text_button("Stop", "stop", "GhostButton", "Stop after this step")
        self.stop_button.clicked.connect(self.stop)
        self.stop_button.hide()
        buttons.addWidget(self.stop_button)
        self.flash_button = text_button("Flash", "send", "Primary",
                                        "Put it on the board (Ctrl/Cmd+Enter)")
        self.flash_button.setMinimumHeight(38)
        self.flash_button.setMinimumWidth(140)
        self.flash_button.setAutoDefault(False)   # Enter must never flash by accident
        self.flash_button.clicked.connect(self.flash)
        buttons.addWidget(self.flash_button)
        layout.addLayout(buttons)

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setMaximumHeight(6)
        self.bar.hide()
        layout.addWidget(self.bar)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setAccessibleName("What happened")
        self.log.setMaximumBlockCount(2000)
        mono = QFont(getattr(main_window, "code_font", "") or "Menlo")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        self.log.setFont(mono)
        self.log.setPlaceholderText("What happens while flashing shows up here.")
        self.log.setMinimumHeight(110)
        layout.addWidget(self.log, 1)

        self.resize(720, 640)
        self.timer = QTimer(self)
        self.timer.setInterval(1500)
        self.timer.timeout.connect(self.refresh)
        if auto_refresh:
            self.timer.start()
        if self.tools is None:
            threading.Thread(target=lambda: self.bridge.tools.emit(Tools.find()),
                             daemon=True).start()
        self.refresh()

    # ---------- devices ----------

    def refresh(self):
        if self.running:
            return

        def work():
            try:
                found = self.scan()
            except Exception:          # a flaky USB stack must not close the window
                found = []
            self.bridge.devices.emit(found)

        threading.Thread(target=work, daemon=True).start()

    def got_devices(self, found):
        keys = [(d.kind, d.address, d.mode) for d in found]
        if keys == [(d.kind, d.address, d.mode) for d in self.devices] and self.where_box.count():
            return
        before = self.where_box.currentData()
        self.devices = found
        self.where_box.clear()
        for dev in found:
            self.where_box.addItem(dev.words(), dev.address)
        if not found:
            self.where_box.addItem("No board found yet. Plug one in.", None)
        index = self.where_box.findData(before)
        self.where_box.setCurrentIndex(max(0, index))
        if index < 0 and found:
            self.where_chosen()        # a new board: follow it
        else:
            self.replan()

    def device(self):
        address = self.where_box.currentData()
        for dev in self.devices:
            if dev.address == address:
                return dev
        return None

    def where_chosen(self, _index=None):
        dev = self.device()
        if dev is not None and dev.candidates:
            # one possible board: pick it. Several (Pico or Pico W?): keep the
            # board already picked when it fits, else the likeliest one
            ids = [b.id for b in dev.candidates]
            if self.board_box.currentData() not in ids or len(ids) == 1:
                self.board_box.setCurrentIndex(self.board_box.findData(ids[0]))
        self.replan()

    def got_tools(self, tools):
        self.tools = tools
        self.replan()

    # ---------- what to send ----------

    def choose_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose firmware or a program", str(Path.home()),
            "Firmware and programs (*.uf2 *.bin *.hex *.py *.ino *.spark);;All files (*)")
        if path:
            self.use_file(path)

    def use_file(self, path):
        self.file = Path(path)
        index = self.what_box.findData(str(self.file))
        if index < 0:
            self.what_box.addItem(self.file.name, str(self.file))
            index = self.what_box.count() - 1
        self.what_box.setCurrentIndex(index)
        self.replan()

    def open_program(self):
        """The editor's program as a file the planner can read."""
        tabs = getattr(self.main, "tabs", None)
        editor = tabs.currentWidget() if tabs is not None else None
        if editor is None or not hasattr(editor, "toPlainText"):
            return None
        text = editor.toPlainText()
        lang = getattr(getattr(editor, "language", None), "id", "sparky")
        SCRATCH.mkdir(parents=True, exist_ok=True)
        if getattr(editor, "path", None):
            stem = Path(editor.path).stem
        else:                               # unsaved: use the tab's name
            title = tabs.tabText(tabs.currentIndex()).strip(" *•●")
            stem = re.sub(r"[^A-Za-z0-9_-]", "_", Path(title).stem) or "program"
        if lang == "arduino":
            from ..arduino.cli import sketch_folder
            folder, _ = sketch_folder(editor.path, text, SCRATCH)
            return folder
        suffix = {"python": ".py", "sparky": ".spark"}.get(lang)
        if suffix is None:
            return None
        path = SCRATCH / f"{stem}{suffix}"
        path.write_text(text, encoding="utf-8")
        return path

    # ---------- the plan ----------

    def board(self):
        return B.get(self.board_box.currentData())

    def replan(self, *_):
        if self.running:
            return
        self.steps.clear()
        p = getattr(self.main, "palette_colors", {}) or {}
        source = self.what_box.currentData()
        try:
            path = self.open_program() if source == OPEN_PROGRAM else Path(source)
            if path is None:
                raise firmware.FirmwareError("Open a Sparky, Arduino or Python program first, "
                                             "or choose a file.")
            target = self.device() or None
            self.plan = make_plan(self.board(), path, target, tools=self.tools or Tools(),
                                  erase=self.erase.isChecked(), scratch=str(SCRATCH))
        except (firmware.FirmwareError, OSError, KeyError) as err:
            self.plan = None
            self._line(f"STOP: {err}", p.get("danger", "#c4432b"))
            self.flash_button.setEnabled(False)
            return
        self.erase.setVisible(self.plan.board.can_flash(B.ESPTOOL))
        words = self.plan.firmware.words()
        head = f"{words[:1].upper()}{words[1:]} onto the {self.plan.board.name}"
        if self.plan.method:
            head += f", using {self.plan.method}"
        self._line(head, p.get("text"), bold=True)
        for problem in self.plan.errors:
            self._line(f"STOP: {problem}", p.get("danger", "#c4432b"))
        for note in self.plan.warnings:
            self._line(f"Careful: {note}", p.get("sun", "#c08a1c"))
        for n, step in enumerate(self.plan.steps, 1):
            self._line(f"{n}.  {step.words}", p.get("text"))
        for note in self.plan.board.notes:
            self._line(f"Good to know: {note}", p.get("muted", "#6f6d66"))
        self.flash_button.setEnabled(self.plan.ok)

    def _line(self, text, color=None, bold=False):
        item = QListWidgetItem(text)
        if color:
            item.setForeground(QColor(color))
        if bold:
            font = item.font()
            font.setBold(True)
            item.setFont(font)
        self.steps.addItem(item)
        return item

    # ---------- flashing ----------

    def flash(self):
        if self.running or self.plan is None or not self.plan.ok:
            return
        self.running = True
        self.stop_flag.clear()
        self.log.clear()
        self.result.setText("Flashing… keep the board plugged in.")
        self.flash_button.setEnabled(False)
        self.stop_button.show()
        self.bar.show()
        self.bar.setRange(0, 0)
        bridge, plan, stop = self.bridge, self.plan, self.stop_flag
        hooks = Hooks(log=bridge.log.emit, progress=bridge.progress.emit,
                      step=lambda i, _s: bridge.step.emit(i), cancelled=stop.is_set)
        threading.Thread(target=lambda: bridge.done.emit(run_plan(plan, hooks)),
                         daemon=True).start()

    def add_log(self, line):
        self.log.appendPlainText(line)

    def got_progress(self, done, total):
        if total > 0:
            self.bar.setRange(0, total)
            self.bar.setValue(min(done, total))

    def got_step(self, index):
        self.bar.setRange(0, 0)
        p = getattr(self.main, "palette_colors", {}) or {}
        offset = self.steps.count() - len(self.plan.steps) - len(self.plan.board.notes)
        for i in range(len(self.plan.steps)):
            item = self.steps.item(offset + i)
            if item is None:
                continue
            font = item.font()
            font.setBold(i == index)
            item.setFont(font)
            if i < index:
                item.setForeground(QColor(p.get("success", "#3f8a52")))

    def stop(self):
        self.stop_flag.set()
        self.result.setText("Stopping after this step…")

    def flash_done(self, result):
        if result.ok:                           # every step finished: show them all done
            self.got_step(len(self.plan.steps))
        self.running = False
        self.stop_button.hide()
        self.bar.hide()
        self.flash_button.setEnabled(True)
        self.result.setText(("✓ " if result.ok else "✗ ") + result.message)
        if result.ok and hasattr(self.main, "toast"):
            self.main.toast(result.message, 3000)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and \
                event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.flash()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self.timer.stop()
        self.stop_flag.set()
        super().closeEvent(event)
