"""Code: the program in the middle, what it did on the right, commands one click away."""
from copy import deepcopy
import re
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QListWidgetItem, QPlainTextEdit, QVBoxLayout

from ...ide.projects import atomic_write
from ..circuits import simulate
from ..code import arduino_source, run
from ..viewport import CircuitCanvas
from ..ui import compact, text
from ..widgets import CodeEditor
from .common import button, section, side_panel, side_split, wrap, wrapping_list
from ..workflow import safe_filename

COMMANDS = [('write D13 high', 'Turn pin 13 on. A light wired to it glows.'),
            ('write D13 low', 'Turn pin 13 off.'),
            ('wait 0.5', 'Wait half a second before the next line.'),
            ('read analog A0 into knob', 'Analog input, 0 to 1 (volts ÷ 5).'),
            ('read distance D7 D8 into gap', 'Distance sensor TRIG and ECHO pins; gap is in cm.'),
            ('servo D9 to knob * 180', 'Servo angle in degrees from an expression.'),
            ('pwm D5 to 0.5', 'PWM duty 0 to 1 on D3, D5, D6, D9, D10 or D11.'),
            ('set speed to 0.5', 'A variable from an expression (+ - * /).'),
            ('if gap < 35\n  write D13 high\nelse\n  write D13 low\nend', 'Choose with <, >, <=, >=, == or !=.')]


def _clock():
    return time.monotonic()


def _same(a, b):
    return a.components == b.components


class CodePage:
    def code_page(self):
        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(14, 8, 14, 8)
        run_button = compact(button('▶  Play', self.run_code), True)
        run_button.setAccessibleName('Play: run your program again and again on the circuit you wired')
        self.focus_targets['run-code'] = run_button
        bar.addWidget(run_button)
        self.stop_button = compact(button('■  Stop', self.stop_code))
        self.stop_button.setEnabled(False)
        bar.addWidget(self.stop_button)
        bar.addWidget(text('Your program runs again and again, like on a real board. Watch it on the right.', 'MakerCaption', False))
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
        side.addWidget(section('YOUR BOARD', False))
        self.code_board = CircuitCanvas()
        self.code_board.setFixedHeight(250)
        self.code_board.setAccessibleName('Your circuit, live while the program plays')
        self.code_board.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.code_board.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        side.addWidget(self.code_board, 2)
        self.code_play_timer = QTimer(self)
        self.code_play_timer.setInterval(40)
        self.code_play_timer.timeout.connect(self.code_play_tick)
        self.code_play = None
        side.addWidget(section('WHAT HAPPENED'))
        self.code_feedback = QPlainTextEdit()
        self.code_feedback.setObjectName('MakerLog')
        self.code_feedback.setReadOnly(True)
        self.code_feedback.setAccessibleName('Hardware step output')
        self.code_feedback.setPlaceholderText('Press Play to see each line run.')
        self.code_feedback.setMaximumHeight(110)
        side.addWidget(self.code_feedback)
        side.addWidget(section('COMMANDS'))
        side.addWidget(text('Double-click to add one.', 'MakerCaption'))
        self.code_commands = wrapping_list()
        self.code_commands.setMaximumHeight(180)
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
            self.show_code_board(outcome['circuit'])
            self.code_board.update()
            if outcome['loopSeconds'] > 0:
                self.code_play = (outcome, _clock())
                self.code_play_timer.start()
                self.stop_button.setEnabled(True)
            def said(t):
                known = ', '.join(f'{name} = {value:.3g}' for name, value in t['variables'].items())
                return f'Line {t["line"]}: {t["command"]}' + (f'   ({known})' if known else '')
            readings = [line for line in self.circuit_feedback.toPlainText().splitlines() if '=' in line and not line.isupper()]
            self.code_feedback.setPlainText('\n'.join(said(t) for t in outcome['trace'])
                                            + ('\n\nYour parts now\n' + '\n'.join(readings) if readings else ''))
            self.code_editor.mark_error(None)
            self.ran_code = True
            self.update_guide()
            if not outcome['circuit'].safe_to_run:
                self.tell('Fix the circuit errors before running your program.', True)
            elif outcome['loopSeconds'] == 0:
                self.tell('Ran once. Add a wait to see it change over time.')
            return outcome
        try:
            return execute()
        except (ValueError, OSError, KeyError) as exc:
            found = re.match(r'Line (\d+)', str(exc))
            self.code_editor.mark_error(int(found.group(1)) if found else None)
            self.code_feedback.setPlainText(str(exc))
            self.tell(str(exc), True)
            return None

    def show_code_board(self, result):
        self.code_board.set_circuit(deepcopy(self.project.data['circuit']))
        self.code_board.result = result
        QTimer.singleShot(0, self.code_board.fit_view)

    def code_play_tick(self):
        """Show the pins as they are at this moment of the loop."""
        if self.code_play is None:
            return
        outcome, started = self.code_play
        moment = (_clock() - started) % outcome['loopSeconds']
        frame = outcome['frames'][0]
        for candidate in outcome['frames']:
            if candidate['time'] <= moment:
                frame = candidate
        result = simulate(self.project.data['circuit'], {outcome['boardId']: frame['outputs']}, frame['servoCommands'])
        if self.code_board.result is not None and _same(self.code_board.result, result):
            return
        self.code_board.result = result
        self.code_board.update()
        self.circuit_canvas.result = result
        self.circuit_canvas.update()

    def stop_code(self):
        self.code_play_timer.stop()
        self.code_play = None
        self.stop_button.setEnabled(False)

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
