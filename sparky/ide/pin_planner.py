# Pin Planner (Sparky 4.0): parts in, wiring and starter code out.

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QGuiApplication
from PyQt6.QtWidgets import (QComboBox, QDialog, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                             QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..hw import boards as B
from ..hw import pins
from .widgets import text_button


def _label(text, name):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


class PinPlanner(QDialog):
    def __init__(self, main_window, board_id="uno"):
        super().__init__(main_window)
        self.main = main_window
        self.setWindowTitle("Pin Planner")
        self.plan = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(8)
        layout.addWidget(_label("Pin Planner", "SubHeading"))
        layout.addWidget(_label("Pick a board and your parts. Sparky picks a pin for every "
                                "wire and writes code that tests them all.", "CardText"))
        row = QHBoxLayout()
        row.addWidget(_label("Board", "FieldLabel"))
        self.board_box = QComboBox()
        self.board_box.setAccessibleName("Board")
        for board in B.BOARDS:
            self.board_box.addItem(board.name, board.id)
        self.board_box.setCurrentIndex(max(0, self.board_box.findData(board_id)))
        self.board_box.currentIndexChanged.connect(self.update_plan)
        row.addWidget(self.board_box, 1)
        layout.addLayout(row)

        layout.addWidget(_label("PARTS", "SectionTitle"))
        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 0, 0, 0)
        self.counts = {}
        for i, part in enumerate(pins.PARTS.values()):
            spin = QSpinBox()
            spin.setRange(0, 4)
            spin.setAccessibleName(part.name)
            spin.valueChanged.connect(self.update_plan)
            self.counts[part.id] = spin
            grid.addWidget(spin, i // 2, (i % 2) * 2)
            grid.addWidget(QLabel(part.name), i // 2, (i % 2) * 2 + 1)
        layout.addWidget(grid_host)

        layout.addWidget(_label("WIRING", "SectionTitle"))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Part", "Wire", "Pin", "How"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAccessibleName("Wiring")
        self.table.setWordWrap(True)
        layout.addWidget(self.table, 1)
        self.notes = _label("", "CardText")
        self.notes.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.notes)

        buttons = QHBoxLayout()
        self.copy_button = text_button("Copy wiring", "copy", "GhostButton",
                                       "Copy the table as text")
        self.copy_button.clicked.connect(self.copy_table)
        self.mp_button = text_button("MicroPython code", "code", "GhostButton",
                                     "Open main.py for this wiring in a new tab")
        self.mp_button.clicked.connect(self.open_micropython)
        self.arduino_button = text_button("Arduino code", "code", "Primary",
                                          "Open a sketch for this wiring in a new tab")
        self.arduino_button.clicked.connect(self.open_arduino)
        buttons.addWidget(self.copy_button)
        buttons.addStretch(1)
        buttons.addWidget(self.mp_button)
        buttons.addWidget(self.arduino_button)
        layout.addLayout(buttons)
        self.counts["led"].setValue(1)
        self.resize(760, 680)
        self.update_plan()

    def parts(self):
        out = []
        for pid, spin in self.counts.items():
            out += [pid] * spin.value()
        return out

    def update_plan(self, *_):
        board = self.board_box.currentData()
        self.plan = pins.plan_pins(board, self.parts())
        p = getattr(self.main, "palette_colors", {}) or {}
        self.table.setRowCount(len(self.plan.rows))
        for r, row in enumerate(self.plan.rows):
            for c, value in enumerate((row.part, row.role, row.pin.silk(), row.note)):
                item = QTableWidgetItem(value)
                if c == 2 and row.pin.warn:
                    item.setToolTip(row.pin.warn)
                    item.setForeground(QColor(p.get("sun", "#c08a1c")))
                self.table.setItem(r, c, item)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.table.resizeRowsToContents()      # wrap the wiring hints instead of cutting them
        lines = [f"STOP: {e}" for e in self.plan.errors] + \
                [f"Careful: {w}" for w in self.plan.warnings]
        libs = self.plan.libraries()
        if libs:
            lines.append("Arduino libraries to install: " + ", ".join(libs))
        self.notes.setText("\n".join(lines))
        has_parts = bool(self.plan.rows)
        self.arduino_button.setEnabled(self.plan.ok and has_parts)
        can_mp = self.plan.ok and has_parts and pins.micropython_code(self.plan) is not None
        self.mp_button.setEnabled(can_mp)
        self.mp_button.setToolTip("Open main.py for this wiring in a new tab" if can_mp else
                                  f"{self.plan.board.name} doesn't run MicroPython")

    def copy_table(self):
        QGuiApplication.clipboard().setText(self.plan.table())

    def open_arduino(self):
        if hasattr(self.main, "open_text"):
            self.main.open_text(pins.arduino_code(self.plan), "pin_plan.ino", "arduino")

    def open_micropython(self):
        code = pins.micropython_code(self.plan)
        if code and hasattr(self.main, "open_text"):
            self.main.open_text(code, "main.py", "python")
