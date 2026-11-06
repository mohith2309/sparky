"""Code: the program in the middle, what it did on the right, commands one click away."""
import re

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QListWidgetItem, QPlainTextEdit, QVBoxLayout

from ...ide.projects import atomic_write
from ..code import arduino_source, run
from ..ui import compact, text
from ..widgets import CodeEditor
from .common import button, section, side_panel, side_split, wrap, wrapping_list
from ..workflow import safe_filename

COMMANDS = [('read analog A0 into knob', 'Analog input, 0 to 1 (volts ÷ 5).'),
            ('read distance D7 D8 into gap', 'Distance sensor TRIG and ECHO pins; gap is in cm.'),
            ('servo D9 to knob * 180', 'Servo angle in degrees from an expression.'),
            ('write D13 high', 'Digital output: high or low.'),
            ('pwm D5 to 0.5', 'PWM duty 0 to 1 on D3, D5, D6, D9, D10 or D11.'),
            ('set speed to 0.5', 'A variable from an expression (+ - * /).'),
            ('if gap < 35\n  write D13 high\nelse\n  write D13 low\nend', 'Choose with <, >, <=, >=, == or !=.')]


class CodePage:
    def code_page(self):
        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(14, 8, 14, 8)
        bar.addWidget(compact(button('Run once', self.run_code), True))
        bar.addWidget(text('Runs one loop of your program on the circuit you wired.', 'MakerCaption', False))
        bar.addStretch()
        bar.addWidget(compact(button('Export Arduino sketch…', self.export_arduino)))
        main.addLayout(bar)
        self.code_editor = CodeEditor()
        self.code_editor.setAccessibleName('Sparky hardware code')
        self.code_editor.setPlaceholderText('read analog A0 into knob\nservo D9 to knob * 180\nwrite D13 high')
        self.code_editor.textChanged.connect(self.code_typed)
        self.focus_targets['code-editor'] = self.code_editor
        main.addWidget(self.code_editor, 1)
        self.code_timer = QTimer(self)
        self.code_timer.setSingleShot(True)
        self.code_timer.setInterval(700)
        self.code_timer.timeout.connect(self.settle_code)
        side = QVBoxLayout()
        side.addWidget(section('WHAT HAPPENED', False))
        self.code_feedback = QPlainTextEdit()
        self.code_feedback.setObjectName('MakerLog')
        self.code_feedback.setReadOnly(True)
        self.code_feedback.setAccessibleName('Hardware step output')
        self.code_feedback.setPlaceholderText('Press Run once to see each line run.')
        side.addWidget(self.code_feedback, 1)
        side.addWidget(section('COMMANDS'))
        side.addWidget(text('Double-click to add one.', 'MakerCaption'))
        self.code_commands = wrapping_list()
        self.code_commands.setAccessibleName('Hardware commands: press Enter or double-click to insert')
        self.focus_targets['code-commands'] = self.code_commands
        for snippet, tip in COMMANDS:
            item = QListWidgetItem(snippet.split('\n')[0] + (' …' if '\n' in snippet else ''))
            item.setData(Qt.ItemDataRole.UserRole, snippet)
            item.setToolTip(tip)
            self.code_commands.addItem(item)
        self.code_commands.itemActivated.connect(self.insert_command)
        side.addWidget(self.code_commands)
        side.addWidget(text('Motors need a driver. Speed is a teaching estimate, not RPM.', 'MakerCaption'))
        return side_split(wrap(main), side_panel(side), [800, 300])

    def insert_command(self, item):
        snippet = item.data(Qt.ItemDataRole.UserRole)
        cursor = self.code_editor.textCursor()
        if cursor.positionInBlock() > 0:
            cursor.movePosition(cursor.MoveOperation.EndOfBlock)
            cursor.insertText('\n')
        cursor.insertText(snippet + '\n')
        self.code_editor.setTextCursor(cursor)
        self.code_editor.setFocus()

    def code_typed(self):
        if not self._refreshing:
            self.code_editor.mark_error(None)
            self.code_timer.start()

    def settle_code(self):
        """Typing updates the path quietly; only saving the source, not a full rebuild."""
        source = self.code_editor.toPlainText()
        if source == self.project.data['code']['source']:
            return
        if self.guard(lambda: self.project.change(lambda d: d['code'].update(language='sparky', source=source))):
            self.simulation = None
            self.show_save_state()
            self.check_wiring()
            self.update_guide()

    def keep_code(self):
        source = self.code_editor.toPlainText()
        self.change(lambda d: d['code'].update(language='sparky', source=source))

    def run_code(self):
        self.keep_code()

        def execute():
            outcome = run(self.project.data)
            self.show_circuit_result(outcome['circuit'])
            trace = '\n'.join(f'Line {t["line"]}: {t["command"]}  {t["variables"]}' for t in outcome['trace'])
            self.code_feedback.setPlainText(trace + '\n\nCircuit readings\n' + self.circuit_feedback.toPlainText())
            self.code_editor.mark_error(None)
            self.tell('Hardware step finished.' if outcome['circuit'].safe_to_run else 'Fix the circuit errors before operating the robot.')
            return outcome
        try:
            return execute()
        except (ValueError, OSError, KeyError) as exc:
            found = re.match(r'Line (\d+)', str(exc))
            self.code_editor.mark_error(int(found.group(1)) if found else None)
            self.code_feedback.setPlainText(str(exc))
            self.tell(str(exc), True)
            return None

    def export_arduino(self):
        self.keep_code()
        source = self.guard(lambda: arduino_source(self.project.data))
        if source is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Export Arduino sketch', safe_filename(self.project.data['name']).replace('-', '_') + '.ino', 'Arduino sketch (*.ino)')
        if path:
            self.guard(lambda: atomic_write(path, source))
            self.note_made('sketch')
            self.tell('Sketch exported. Open it in Sparky’s Arduino workspace to verify and upload to your board.')
