# Prototype Lab (Sparky 4.0): from an idea to a working board in one window.
#
# Idea -> Wiring -> Parts -> Code -> Try it -> Flash -> Watch. Every step is built from
# the same pin plan, so the diagram, the parts list and the code always agree,
# and the whole build saves to one .sparkbuild file.

from pathlib import Path

from PyQt6.QtCore import QByteArray, QSize, Qt
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtSvgWidgets import QSvgWidget
from PyQt6.QtWidgets import (QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout,
                             QHeaderView, QLabel, QLineEdit, QListWidget, QMessageBox,
                             QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QStackedWidget,
                             QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..hw import boards as B
from ..hw import bom, diagram, pins, project, templates
from .build_sheet import BuildSheetPreview
from .simulator import SimPanel
from .widgets import text_button

STEPS = ("Idea", "Wiring", "Parts", "Code", "Try it", "Flash", "Watch")
TRY = STEPS.index("Try it")
SHORT = {"knob": "Knob", "light": "Light sensor", "sonar": "Distance sensor",
         "dht11": "Temp + humidity", "oled": "OLED screen", "neopixel": "NeoPixel strip",
         "motor": "Motor driver", "relay": "Relay"}


def _label(text, name="CardText"):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


def _page(title, intro):
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    layout.addWidget(_label(title, "SubHeading"))
    layout.addWidget(_label(intro))
    return page, layout


class PrototypeLab(QDialog):
    def __init__(self, main_window, build=None):
        super().__init__(main_window)
        self.main = main_window
        self.setWindowTitle("Prototype Lab")
        self.build = build or project.from_idea(templates.get("blink"))
        self.path = None
        self.plan = None
        self._loading = False

        outer = QHBoxLayout(self)
        outer.setContentsMargins(18, 18, 22, 18)
        outer.setSpacing(18)
        self.steps = QListWidget()
        self.steps.setObjectName("SettingsNav")
        self.steps.setAccessibleName("Steps")
        for i, name in enumerate(STEPS):
            self.steps.addItem(f"{i + 1}  {name}")
        self.steps.setFixedWidth(150)
        self.steps.currentRowChanged.connect(self.go)
        outer.addWidget(self.steps)

        right = QVBoxLayout()
        self.stack = QStackedWidget()
        for make in (self._idea_page, self._wiring_page, self._parts_page, self._code_page,
                     self._try_page, self._flash_page, self._watch_page):
            self.stack.addWidget(make())
        right.addWidget(self.stack, 1)

        foot = QHBoxLayout()
        self.open_button = text_button("Open build…", "open", "GhostButton",
                                       "Open a .sparkbuild file")
        self.open_button.clicked.connect(self.open_build)
        self.save_button = text_button("Save build…", "save", "GhostButton",
                                       "Save board, parts and pins to a .sparkbuild file")
        self.save_button.clicked.connect(self.save_build)
        self.sheet_button = text_button("Build sheet…", "list", "GhostButton",
                                        "A printable page with everything for this build")
        self.sheet_button.clicked.connect(self.show_sheet)
        self.back_button = text_button("Back", None, "GhostButton")
        self.back_button.clicked.connect(lambda: self.steps.setCurrentRow(self.step() - 1))
        self.next_button = text_button("Next", None, "Primary")
        self.next_button.setAutoDefault(False)
        self.next_button.clicked.connect(lambda: self.steps.setCurrentRow(self.step() + 1))
        foot.addWidget(self.open_button)
        foot.addWidget(self.save_button)
        foot.addWidget(self.sheet_button)
        foot.addStretch(1)
        foot.addWidget(self.back_button)
        foot.addWidget(self.next_button)
        right.addLayout(foot)
        outer.addLayout(right, 1)

        self.resize(1060, 760)
        self.load(self.build)
        self.steps.setCurrentRow(0)

    # ---------- pages ----------

    def _idea_page(self):
        page, layout = _page("What do you want to build?",
                             "Pick an idea. Sparky plans the wiring, the parts and the code "
                             "for it, and you can change anything later.")
        grid = QGridLayout()
        grid.setSpacing(10)
        self.idea_cards = {}
        for i, idea in enumerate(templates.IDEAS):
            dots = "●" * idea.level + "○" * (3 - idea.level)
            card = QPushButton()
            card.setObjectName("IdeaCard")
            card.setAccessibleName(f"{idea.name}: {idea.blurb}")
            inner = QVBoxLayout(card)
            inner.setContentsMargins(14, 10, 14, 10)
            inner.setSpacing(2)
            for text, name in ((f"{idea.name}   {dots}", "CardTitle"), (idea.blurb, "CardText")):
                label = _label(text, name)
                label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                inner.addWidget(label)
            card.setCheckable(True)
            card.setAutoDefault(False)
            card.setCursor(Qt.CursorShape.PointingHandCursor)
            card.setToolTip(f"You'll learn: {idea.learn}")
            card.setMinimumHeight(64)
            card.clicked.connect(lambda _c=False, i=idea: self.pick_idea(i))
            self.idea_cards[idea.id] = card
            grid.addWidget(card, i // 2, i % 2)
        layout.addLayout(grid)
        row = QHBoxLayout()
        row.addWidget(_label("Name", "FieldLabel"))
        self.name_edit = QLineEdit()
        self.name_edit.setAccessibleName("Build name")
        self.name_edit.textChanged.connect(lambda t: setattr(self.build, "name", t))
        row.addWidget(self.name_edit, 1)
        row.addWidget(_label("Board", "FieldLabel"))
        self.board_box = QComboBox()
        self.board_box.setAccessibleName("Board")
        for board in B.BOARDS:
            self.board_box.addItem(board.name, board.id)
        self.board_box.currentIndexChanged.connect(self.board_changed)
        row.addWidget(self.board_box, 1)
        layout.addLayout(row)
        self.idea_hint = _label("")
        layout.addWidget(self.idea_hint)
        layout.addStretch(1)
        return page

    def _wiring_page(self):
        page, layout = _page("Wiring", "Every wire, drawn. Change the parts and the drawing "
                                       "follows.")
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        self.counts = {}
        for i, part in enumerate(pins.PARTS.values()):
            spin = QSpinBox()
            spin.setRange(0, 4)
            spin.setAccessibleName(part.name)
            spin.setToolTip(part.name)
            spin.setFixedWidth(64)
            spin.valueChanged.connect(self.counts_changed)
            self.counts[part.id] = spin
            grid.addWidget(spin, i // 4, (i % 4) * 2)
            name = QLabel(SHORT.get(part.id, part.name))
            name.setToolTip(part.name)
            grid.addWidget(name, i // 4, (i % 4) * 2 + 1)
        layout.addLayout(grid)
        self.diagram_view = QSvgWidget()
        self.diagram_view.setObjectName("LabDiagram")
        scroll = QScrollArea()
        scroll.setWidgetResizable(False)
        scroll.setWidget(self.diagram_view)
        scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(scroll, 1)
        self.wiring_notes = _label("")
        self.wiring_notes.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.wiring_notes)
        row = QHBoxLayout()
        row.addStretch(1)
        export = text_button("Save drawing…", "image", "GhostButton",
                             "Save the wiring diagram as an SVG picture")
        export.clicked.connect(self.export_svg)
        row.addWidget(export)
        layout.addLayout(row)
        return page

    def _parts_page(self):
        page, layout = _page("Parts list", "Everything to gather before you build, with the "
                                           "small parts that are easy to forget.")
        self.parts_table = QTableWidget(0, 3)
        self.parts_table.setObjectName("LabTable")
        self.parts_table.setHorizontalHeaderLabels(["Qty", "Part", "Why"])
        self.parts_table.verticalHeader().hide()
        self.parts_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.parts_table.setWordWrap(True)
        self.parts_table.setAccessibleName("Parts list")
        layout.addWidget(self.parts_table, 1)
        row = QHBoxLayout()
        row.addStretch(1)
        copy = text_button("Copy list", "copy", "GhostButton", "Copy the list as text")
        copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(
            bom.markdown(self.plan)))
        csv = text_button("Save as CSV…", "save", "GhostButton", "Open it in a spreadsheet")
        csv.clicked.connect(self.export_csv)
        row.addWidget(copy)
        row.addWidget(csv)
        layout.addLayout(row)
        return page

    def _code_page(self):
        page, layout = _page("Code", "Starter code that tests every part on the pins above. "
                                     "Open it in a tab and make it yours.")
        row = QHBoxLayout()
        self.lang_box = QComboBox()
        self.lang_box.setAccessibleName("Language")
        self.lang_box.addItem("Arduino (C++)", "arduino")
        self.lang_box.addItem("MicroPython", "python")
        self.lang_box.currentIndexChanged.connect(self.refresh_code)
        row.addWidget(self.lang_box)
        row.addStretch(1)
        self.open_code_button = text_button("Open in a tab", "code", "Primary")
        self.open_code_button.setAutoDefault(False)
        self.open_code_button.clicked.connect(self.open_code)
        row.addWidget(self.open_code_button)
        layout.addLayout(row)
        self.code_view = QPlainTextEdit()
        self.code_view.setReadOnly(True)
        self.code_view.setObjectName("Console")
        self.code_view.setAccessibleName("Code preview")
        layout.addWidget(self.code_view, 1)
        self.code_notes = _label("")
        layout.addWidget(self.code_notes)
        return page

    def _try_page(self):
        page, layout = _page("Try it", "No parts yet? Run the code on a pretend board. "
                                       "Move the sensor sliders and watch every part react.")
        self.sim_panel = SimPanel(self.main)
        layout.addWidget(self.sim_panel, 1)
        return page

    def _flash_page(self):
        page, layout = _page("Flash", "Plug the board in with a data USB cable. Flash Station "
                                      "finds it, checks it's the right chip and sends the "
                                      "code you opened.")
        self.flash_summary = _label("")
        layout.addWidget(self.flash_summary)
        row = QHBoxLayout()
        doctor = text_button("Board Doctor", "shield", "GhostButton",
                             "Check why a board won't show up")
        doctor.clicked.connect(lambda: self._call("show_board_doctor"))
        flash = text_button("Open Flash Station", "bolt", "Primary")
        flash.setAutoDefault(False)
        flash.clicked.connect(self.open_flash)
        row.addWidget(doctor)
        row.addStretch(1)
        row.addWidget(flash)
        layout.addLayout(row)
        layout.addStretch(1)
        return page

    def _watch_page(self):
        page, layout = _page("Watch it work", "Your starter code prints every sensor. Watch "
                                              "the numbers live, or draw them as a graph.")
        self.watch_summary = _label("")
        layout.addWidget(self.watch_summary)
        row = QHBoxLayout()
        files = text_button("Files on the board", "files", "GhostButton",
                            "MicroPython boards: see, copy and delete files")
        files.clicked.connect(lambda: self._call("show_board_files"))
        monitor = text_button("Serial Monitor", "console", "GhostButton")
        monitor.clicked.connect(lambda: self._call("show_serial", "monitor"))
        plotter = text_button("Serial Plotter", "list", "Primary")
        plotter.setAutoDefault(False)
        plotter.clicked.connect(lambda: self._call("show_serial", "plotter"))
        row.addWidget(files)
        row.addStretch(1)
        row.addWidget(monitor)
        row.addWidget(plotter)
        layout.addLayout(row)
        layout.addStretch(1)
        return page

    # ---------- state ----------

    def step(self):
        return self.steps.currentRow()

    def go(self, row):
        if row < 0:
            return
        if self.stack.currentIndex() == TRY and row != TRY:
            self.sim_panel.stop()
        self.stack.setCurrentIndex(row)
        self.back_button.setEnabled(row > 0)
        self.next_button.setEnabled(row < len(STEPS) - 1)
        self.next_button.setText(f"Next: {STEPS[row + 1]}" if row < len(STEPS) - 1 else "Next")

    def load(self, build):
        self._loading = True
        self.build = build
        self.name_edit.setText(build.name)
        self.board_box.setCurrentIndex(max(0, self.board_box.findData(build.board)))
        for card_id, card in self.idea_cards.items():
            card.setChecked(card_id == build.idea)
        for pid, spin in self.counts.items():
            spin.setValue(build.parts.count(pid))
        self._loading = False
        self.refresh()

    def pick_idea(self, idea):
        board = self.board_box.currentData()
        self.load(project.from_idea(idea, board if board in idea.boards else None))

    def board_changed(self, *_):
        if self._loading:
            return
        self.build.board = self.board_box.currentData()
        self.build.fixed = {}
        self.refresh()

    def counts_changed(self, *_):
        if self._loading:
            return
        order = list(dict.fromkeys(self.build.parts)) + \
            [p for p in self.counts if p not in self.build.parts]
        self.build.parts = [p for p in order for _ in range(self.counts[p].value())]
        self.build.fixed = {}
        self.refresh()

    def refresh(self):
        self.plan = self.build.plan()
        idea = templates.BY_ID.get(self.build.idea)
        if idea:
            good = ", ".join(B.get(b).name for b in idea.boards)
            self.idea_hint.setText(f"You'll learn {idea.learn}. Good boards: {good}.")
        else:
            self.idea_hint.setText("")
        svg = diagram.svg(self.plan, dark=bool(getattr(self.main, "dark", False)))
        self.diagram_view.load(QByteArray(svg.encode("utf-8")))
        size = self.diagram_view.renderer().defaultSize()
        self.diagram_view.setFixedSize(size if size.isValid() else QSize(780, 200))
        lines = [f"STOP: {e}" for e in self.plan.errors] + \
                [f"Careful: {w}" for w in self.plan.warnings]
        self.wiring_notes.setText("\n".join(lines))
        items = bom.parts_list(self.plan)
        self.parts_table.setRowCount(len(items))
        for r, item in enumerate(items):
            for c, value in enumerate((str(item.qty), item.name, item.why)):
                self.parts_table.setItem(r, c, QTableWidgetItem(value))
        self.parts_table.resizeColumnsToContents()
        self.parts_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.parts_table.resizeRowsToContents()
        self.refresh_code()
        self.sim_panel.set_plan(self.plan)
        n = len(self.plan.rows)
        board = self.plan.board
        self.flash_summary.setText(
            f"{self.build.name} on {board.name}: {n} wire{'s' if n != 1 else ''} to the board. "
            f"Open the code (step 4), try it on the pretend board (step 5), then flash it. "
            f"{board.name} flashes with "
            f"{', '.join(board.methods)}.")
        self.watch_summary.setText(
            "Open the Serial Plotter, press Connect and pick the same port you flashed. "
            "Each sensor gets its own line on the graph.")

    def refresh_code(self, *_):
        if self.plan is None:
            return
        lang = self.lang_box.currentData()
        if not self.plan.ok or not self.plan.rows:
            code = None
            why = ("Fix the STOP notes in Wiring first." if not self.plan.ok
                   else "Add a part in Wiring to get code.")
        elif lang == "python":
            code = pins.micropython_code(self.plan)
            why = "" if code else f"{self.plan.board.name} doesn't run MicroPython."
        else:
            code, why = pins.arduino_code(self.plan), ""
        self.code_view.setPlainText(code or "")
        self.open_code_button.setEnabled(code is not None)
        libs = self.plan.libraries() if lang == "arduino" and code else []
        if libs:
            why = "Install these Arduino libraries first: " + ", ".join(libs)
        elif lang == "python" and code:
            notes = [pins.PARTS[p].mp_note for p, _, _ in self.plan.parts
                     if pins.PARTS[p].mp_note]
            why = " ".join(dict.fromkeys(notes))
        self.code_notes.setText(why)

    # ---------- actions ----------

    def _call(self, name, *args):
        fn = getattr(self.main, name, None)
        if fn:
            return fn(*args)

    def open_code(self):
        code = self.code_view.toPlainText()
        if not code:
            return
        if self.lang_box.currentData() == "python":
            self._call("open_text", code, "main.py", "python")
        else:
            stem = "".join(c if c.isalnum() else "_" for c in self.build.name.lower()) or "build"
            self._call("open_text", code, f"{stem}.ino", "arduino")

    def open_flash(self):
        self._call("show_flash_station")
        station = getattr(self.main, "flash_station", None)
        if station is not None and hasattr(station, "board_box"):
            i = station.board_box.findData(self.build.board)
            if i >= 0:
                station.board_box.setCurrentIndex(i)

    def _ask_path(self, title, suffix, kind):
        stem = "".join(c if c.isalnum() or c in " -_" else "" for c in self.build.name)
        start = str((self.path.parent if self.path else Path.home()) /
                    f"{stem.strip() or 'build'}{suffix}")
        path, _ = QFileDialog.getSaveFileName(self, title, start, kind)
        return Path(path) if path else None

    def save_build(self):
        path = self._ask_path("Save build", project.SUFFIX,
                              f"Sparky builds (*{project.SUFFIX})")
        if path:
            self.path = self.build.save(path)

    def open_build(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Open build", str(Path.home()),
                                                  f"Sparky builds (*{project.SUFFIX})")
        if not path:
            return
        try:
            build = project.load(path)
        except (OSError, project.BuildError) as err:
            QMessageBox.warning(self, "Couldn't open the build", str(err))
            return
        self.path = Path(path)
        self.load(build)

    def export_svg(self):
        path = self._ask_path("Save wiring drawing", ".svg", "SVG pictures (*.svg)")
        if path:
            diagram.save(self.plan, path)

    def export_csv(self):
        path = self._ask_path("Save parts list", ".csv", "Spreadsheets (*.csv)")
        if path:
            path.write_text(bom.csv_text(self.plan), encoding="utf-8")

    def show_sheet(self):
        self.sheet = BuildSheetPreview(self, self.build, self.lang_box.currentData())
        self.sheet.show()
        return self.sheet

    def done(self, result):
        self.sim_panel.stop()
        super().done(result)
