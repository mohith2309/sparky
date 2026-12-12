# Board Doctor and Board Files (Sparky 4.0).
#
# Doctor: every reason a board might not show up, each with its fix.
# Files: see, copy, add and delete files on a MicroPython board.
# Board work runs on a worker thread so the window never freezes.

import threading
from html import escape
from pathlib import Path

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout,
                             QHeaderView, QLabel,
                             QMessageBox, QProgressBar, QTableWidget, QTableWidgetItem,
                             QVBoxLayout, QWidget)

from ..hw import detect, doctor
from ..hw.boardfs import BoardFiles, info_words, size_words
from ..hw.repl import RawRepl, ReplError
from .icons import pixmap
from .widgets import IconButton, text_button

ICON = {doctor.OK: ("check", "success"), doctor.WARN: ("warning", "sun"),
        doctor.BAD: ("error", "danger"), doctor.INFO: ("info", "muted")}
FALLBACK = {"success": "#2e9e6a", "sun": "#c08a1c", "danger": "#d64545", "muted": "#6b7280"}


def _label(text, name="CardText"):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


class _Worker(QObject):
    done = pyqtSignal(object, object)       # result, error

    def run(self, fn):
        def body():
            try:
                self.done.emit(fn(), None)
            except Exception as err:        # shown to the user in plain words
                self.done.emit(None, err)
        threading.Thread(target=body, daemon=True).start()


class BoardDoctor(QDialog):
    def __init__(self, main_window, env=None):
        super().__init__(main_window)
        self.main = main_window
        self.setWindowTitle("Board Doctor")
        self.env_factory = env or (lambda: doctor.real_env(detect.scan()))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        layout.addWidget(_label("Board Doctor", "SubHeading"))
        self.summary = _label("Checking…", "CardTitle")
        layout.addWidget(self.summary)
        self.list_host = QWidget()
        self.rows = QVBoxLayout(self.list_host)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(12)
        layout.addWidget(self.list_host)
        layout.addStretch(1)
        foot = QHBoxLayout()
        foot.addWidget(_label("Plug a board in or change something, then check again."), 1)
        self.again = text_button("Check again", "refresh", "Primary")
        self.again.setAutoDefault(False)
        self.again.clicked.connect(self.check)
        foot.addWidget(self.again)
        layout.addLayout(foot)
        self.worker = _Worker()
        self.worker.done.connect(self.show_checks)
        self.resize(620, 520)
        self.check()

    def check(self):
        self.again.setEnabled(False)
        self.summary.setText("Checking…")
        self.worker.run(lambda: doctor.examine(self.env_factory()))

    def show_checks(self, checks, error):
        self.again.setEnabled(True)
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if error is not None:
            self.summary.setText(f"The check itself failed: {error}")
            return
        self.checks = checks
        self.summary.setText(doctor.summary(checks))
        colours = getattr(self.main, "palette_colors", {}) or {}
        for c in checks:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(10)
            name, colour_key = ICON[c.status]
            mark = QLabel()
            mark.setPixmap(pixmap(name, colours.get(colour_key, FALLBACK[colour_key]), 18))
            mark.setAlignment(Qt.AlignmentFlag.AlignTop)
            mark.setFixedWidth(22)
            h.addWidget(mark)
            text = QVBoxLayout()
            text.setSpacing(2)
            says = _label(f"<b>{escape(c.name)}</b>&nbsp;&nbsp;{escape(c.says)}", "")
            says.setTextFormat(Qt.TextFormat.RichText)
            text.addWidget(says)
            if c.fix:
                fix = _label(c.fix, "Muted")
                fix.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                text.addWidget(fix)
            h.addLayout(text, 1)
            if c.fix and c.status in (doctor.BAD, doctor.WARN):
                copy = IconButton("copy", "Copy the fix")
                copy.clicked.connect(lambda _c=False, f=c.fix: QGuiApplication.clipboard()
                                     .setText(f))
                h.addWidget(copy, 0, Qt.AlignmentFlag.AlignTop)
            self.rows.addWidget(row)


class BoardFilesWindow(QDialog):
    def __init__(self, main_window, scan=None, open_port=None):
        super().__init__(main_window)
        self.main = main_window
        self.setWindowTitle("Files on the board")
        self.scan = scan or detect.scan
        self.open_port = open_port or _open_serial
        self.port = None
        self.files = None
        self.busy = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        layout.addWidget(_label("Files on the board", "SubHeading"))
        layout.addWidget(_label("For MicroPython boards. main.py runs every time the board "
                                "starts; boot.py runs before it."))
        row = QHBoxLayout()
        self.port_box = QComboBox()
        self.port_box.setAccessibleName("Board")
        row.addWidget(self.port_box, 1)
        self.refresh_ports_button = IconButton("refresh", "Look for boards again")
        self.refresh_ports_button.clicked.connect(self.find_ports)
        row.addWidget(self.refresh_ports_button)
        self.connect_button = text_button("Connect", "chip", "Primary")
        self.connect_button.setAutoDefault(False)
        self.connect_button.clicked.connect(self.toggle_connect)
        row.addWidget(self.connect_button)
        layout.addLayout(row)
        self.about = QWidget()
        self.about.setObjectName("BoardInfo")
        self.about_grid = QGridLayout(self.about)
        self.about_grid.setContentsMargins(14, 10, 14, 10)
        self.about_grid.setHorizontalSpacing(18)
        self.about_grid.setVerticalSpacing(4)
        self.about.setAccessibleName("About this board")
        self.about.hide()
        layout.addWidget(self.about)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Name", "Size"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setAccessibleName("Files")
        self.table.setObjectName("LabTable")
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.itemDoubleClicked.connect(lambda *_: self.open_selected())
        layout.addWidget(self.table, 1)
        self.space = QProgressBar()
        self.space.setTextVisible(False)
        self.space.setAccessibleName("Space used on the board")
        layout.addWidget(self.space)
        info = QHBoxLayout()
        self.status = _label("")
        self.space_words = _label("")
        self.space_words.setAlignment(Qt.AlignmentFlag.AlignRight)
        info.addWidget(self.status, 1)
        info.addWidget(self.space_words)
        layout.addLayout(info)
        buttons = QHBoxLayout()
        self.upload_button = text_button("Add a file…", "plus", "GhostButton")
        self.upload_button.clicked.connect(self.upload)
        self.download_button = text_button("Save a copy…", "save", "GhostButton")
        self.download_button.clicked.connect(self.download)
        self.delete_button = text_button("Delete", "trash", "GhostButton")
        self.delete_button.clicked.connect(self.delete)
        self.open_button = text_button("Open in Sparky", "code", "Primary")
        self.open_button.setAutoDefault(False)
        self.open_button.clicked.connect(self.open_selected)
        for b in (self.upload_button, self.download_button, self.delete_button):
            buttons.addWidget(b)
        buttons.addStretch(1)
        buttons.addWidget(self.open_button)
        layout.addLayout(buttons)
        self.worker = _Worker()
        self.worker.done.connect(self._finished)
        self._then = None
        self.resize(640, 560)
        self.find_ports()
        self.update_buttons()

    # ---------- plumbing ----------

    def run(self, words, fn, then):
        self.busy = True
        self.status.setText(words)
        self._then = then
        self.update_buttons()
        self.worker.run(fn)

    def _finished(self, result, error):
        self.busy = False
        then, self._then = self._then, None
        if error is not None:
            self.status.setText(str(error) if isinstance(error, ReplError)
                                else f"Something went wrong: {error}")
        elif then:
            then(result)
        self.update_buttons()

    def selected(self):
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def update_buttons(self):
        connected = self.files is not None
        entry = self.selected()
        is_file = bool(entry) and not entry[2]
        self.connect_button.setText("Disconnect" if connected else "Connect")
        self.connect_button.setEnabled(not self.busy and (connected or self.port_box.count() > 0
                                                          and bool(self.port_box.currentData())))
        self.upload_button.setEnabled(connected and not self.busy)
        for b in (self.download_button, self.open_button):
            b.setEnabled(connected and not self.busy and is_file)
        self.delete_button.setEnabled(connected and not self.busy and bool(entry))

    # ---------- actions ----------

    def find_ports(self):
        self.port_box.clear()
        for dev in self.scan():
            if dev.kind == "serial":
                self.port_box.addItem(dev.words(), dev.address)
        if not self.port_box.count():
            self.port_box.addItem("No boards found. Plug one in with a data USB cable.", "")
        self.update_buttons()

    def toggle_connect(self):
        if self.files is not None:
            self.disconnect_board()
            return
        address = self.port_box.currentData()

        def connect():
            port = self.open_port(address)
            try:
                repl = RawRepl(port)
                repl.enter()
                files = BoardFiles(repl)
                try:
                    about = files.info()
                except ReplError:
                    about = {}
                return port, files, files.ls(), files.df(), about
            except Exception:
                port.close()
                raise
        self.run("Connecting…", connect, self._connected)

    def _connected(self, result):
        self.port, self.files, entries, space, about = result
        self.show_about(about)
        self.show_listing(entries, space)

    def show_about(self, about):
        while self.about_grid.count():
            item = self.about_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        rows = info_words(about)
        for i, (label, words) in enumerate(rows):
            name = _label(label, "Muted")
            value = _label(words)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            r, c = divmod(i, 2)
            self.about_grid.addWidget(name, r, c * 2)
            self.about_grid.addWidget(value, r, c * 2 + 1)
        self.about_grid.setColumnStretch(1, 1)
        self.about_grid.setColumnStretch(3, 1)
        self.about.setVisible(bool(rows))

    def disconnect_board(self):
        if self.files is not None:
            try:
                self.files.repl.leave(reset=False)
                self.port.close()
            except Exception:
                pass
        self.files = self.port = None
        self.about.hide()
        self.table.setRowCount(0)
        self.space.reset()
        self.space_words.setText("")
        self.status.setText("Disconnected.")
        self.update_buttons()

    def reload(self, words="Done."):
        files = self.files
        self.run("Reading the board…", lambda: (files.ls(), files.df()),
                 lambda r: (self.show_listing(*r), self.status.setText(words)))

    def show_listing(self, entries, space):
        self.table.setRowCount(len(entries))
        for r, entry in enumerate(entries):
            name, size, is_dir = entry
            item = QTableWidgetItem(name + ("/" if is_dir else ""))
            item.setData(Qt.ItemDataRole.UserRole, entry)
            self.table.setItem(r, 0, item)
            self.table.setItem(r, 1, QTableWidgetItem("folder" if is_dir else size_words(size)))
        total, free = space
        self.space.setRange(0, max(1, total))
        self.space.setValue(total - free)
        self.space_words.setText(f"{size_words(free)} free of {size_words(total)}")
        n = len(entries)
        self.status.setText(f"{n} item{'s' if n != 1 else ''} on the board.")

    def open_selected(self):
        entry = self.selected()
        if not entry or entry[2]:
            return
        files = self.files

        def opened(data):
            text = data.decode("utf-8", "replace")
            lang = "python" if entry[0].endswith(".py") else "sparky"
            if hasattr(self.main, "open_text"):
                self.main.open_text(text, entry[0], lang)
            self.status.setText(f"Opened {entry[0]} from the board. Flash it back when "
                                "you've changed it.")
        self.run(f"Copying {entry[0]}…", lambda: files.get(entry[0]), opened)

    def download(self):
        entry = self.selected()
        if not entry:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save a copy", str(Path.home() / entry[0]))
        if not path:
            return
        files = self.files
        self.run(f"Copying {entry[0]}…", lambda: Path(path).write_bytes(files.get(entry[0])),
                 lambda _r: self.status.setText(f"Saved {Path(path).name}."))

    def upload(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Add a file to the board",
                                                  str(Path.home()))
        if not path:
            return
        path = Path(path)
        files = self.files
        self.run(f"Sending {path.name}…", lambda: files.put(path.name, path.read_bytes()),
                 lambda _r: self.reload(f"Sent {path.name}."))

    def delete(self, confirm=True):
        entry = self.selected()
        if not entry:
            return
        if confirm:
            answer = QMessageBox.question(
                self, "Delete from the board?",
                f"Delete {entry[0]} from the board? This can't be undone.")
            if answer != QMessageBox.StandardButton.Yes:
                return
        files = self.files
        self.run(f"Deleting {entry[0]}…", lambda: files.rm(entry[0]),
                 lambda _r: self.reload(f"Deleted {entry[0]}."))

    def done(self, code):
        self.disconnect_board()
        super().done(code)


def _open_serial(address):
    import serial
    return serial.Serial(address, 115200, timeout=0.05)
