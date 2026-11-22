"""Wire: a visual parts list, a live board and an inspector for the chosen part."""
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtWidgets import QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QSlider, QVBoxLayout, QWidget

from ..circuits import COMPONENTS, pins_for, simulate
from ..courses import component
from ..project import identifier
from ..ui import compact, text
from ..viewport import WIDTH, CircuitCanvas, free_spot, part_height
from ..widgets import PartCard
from .common import art, button, form_layout, number_box, section, side_panel, three_split, wrap, wrapping_list

GROUPS = (('THE BRAIN', ('uno', 'breadboard')),
          ('THINGS THAT SENSE', ('button', 'switch', 'potentiometer', 'photoresistor', 'temperature_sensor', 'distance_sensor')),
          ('THINGS THAT DO', ('led', 'rgb_led', 'buzzer', 'servo', 'motor', 'motor_driver')),
          ('KEEPS THINGS SAFE', ('resistor',)))
ABOUT = {'uno': 'The brain. It runs your code and powers the rest.', 'breadboard': 'Joins parts together with no solder.',
         'button': 'Press it to let electricity through.', 'switch': 'Slide it to pick one of two paths.',
         'potentiometer': 'A knob. Turn it to change a number.', 'photoresistor': 'Feels how bright the room is.',
         'temperature_sensor': 'Feels how warm it is.', 'distance_sensor': 'Sees how far away things are, like a bat.',
         'led': 'A small light. Always give it a resistor.', 'rgb_led': 'One light that mixes red, green and blue.',
         'buzzer': 'Beeps when power reaches it.', 'servo': 'Turns an arm to an exact angle.',
         'motor': 'Spins a wheel. It needs a driver.', 'motor_driver': 'Gives motors the power a board cannot.',
         'resistor': 'Slows electricity down so parts stay safe.'}
POWER, GROUND = '#df715a', '#52657b'
SIGNALS = ('#6a9bcc', '#7b9d6f', '#b39ae6', '#e3b341', '#d97757', '#4fa3a5')


def wire_color(first, second, used):
    """Power red, ground slate, and each signal its own colour, so a board stays readable."""
    pins = {first['pin'], second['pin']}
    if pins & {'5V', 'VCC', 'VM', '3V3', '+'} and not pins & {'GND', '-', 'K'}:
        return POWER
    if pins & {'GND', '-', 'K'}:
        return GROUND
    return SIGNALS[used % len(SIGNALS)]


class WirePage:
    def wire_page(self):
        left = QVBoxLayout()
        left.addWidget(text('Parts', 'MakerHeading'))
        left.addWidget(text('Click a part to put it on the board.', 'MakerCaption'))
        self.part_search = QLineEdit()
        self.part_search.setPlaceholderText('Find a part')
        self.part_search.setAccessibleName('Find a part')
        self.part_search.textChanged.connect(self.filter_parts)
        left.addWidget(self.part_search)
        self.part_tiles = {}
        self.part_titles = []
        host = QWidget()
        host.setObjectName('MakerPanel')
        self.focus_targets['parts-list'] = host
        stack = QVBoxLayout(host)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(6)
        for title, kinds in GROUPS:
            label = section(title)
            stack.addWidget(label)
            cards = []
            for kind in kinds:
                card_ = PartCard(COMPONENTS[kind]['name'], ABOUT[kind], art(f'part-{kind}.png'))
                card_.clicked.connect(lambda _checked=False, k=kind: self.add_kind(k))
                stack.addWidget(card_)
                self.part_tiles[kind] = card_
                self.focus_targets['part-' + kind] = card_
                cards.append(card_)
            self.part_titles.append((label, cards))
        left.addWidget(host)
        left.addStretch(1)
        self.component_kind = QComboBox(self)
        self.component_kind.hide()
        for key, value in COMPONENTS.items():
            self.component_kind.addItem(value['name'], key)

        right = QVBoxLayout()
        self.component_empty = text('Click a part on the board to see what it does.', 'MakerCaption')
        right.addWidget(self.component_empty)
        self.component_picture = QLabel()
        self.component_picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        right.addWidget(self.component_picture)
        self.component_title = text('', 'MakerTitle')
        right.addWidget(self.component_title)
        self.component_about = text('', 'MakerCaption')
        right.addWidget(self.component_about)
        self.component_value_label = text('Value', 'MakerBody2')
        right.addWidget(self.component_value_label)
        value_row = QHBoxLayout()
        self.component_slider = QSlider(Qt.Orientation.Horizontal)
        self.component_slider.setRange(0, 1000)
        self.component_slider.setAccessibleName('Part value')
        self.component_slider.valueChanged.connect(self.slide_component)
        value_row.addWidget(self.component_slider, 1)
        self.component_value = number_box(.5, 0, 100000)
        self.component_value.setMaximumWidth(92)
        self.component_value.valueChanged.connect(self.component_edited)
        value_row.addWidget(self.component_value)
        right.addLayout(value_row)
        self.component_pressed = QCheckBox('Button pressed')
        self.component_pressed.toggled.connect(self.component_edited)
        right.addWidget(self.component_pressed)
        self.component_pins = text('', 'MakerMono')
        right.addWidget(self.component_pins)
        self.component_remove = button('Remove this part', self.remove_component, 'MakerQuiet')
        right.addWidget(self.component_remove)
        right.addWidget(section('ALL PARTS'))
        self.components = wrapping_list()
        self.components.setAccessibleName('Components in this circuit')
        self.components.setMaximumHeight(130)
        self.components.currentRowChanged.connect(self.select_component)
        right.addWidget(self.components)
        right.addWidget(section('ALL WIRES'))
        self.wires = wrapping_list()
        self.wires.setAccessibleName('Wires in this circuit')
        self.wires.setMinimumHeight(70)
        self.wires.setMaximumHeight(150)
        right.addWidget(self.wires)
        right.addWidget(button('Remove selected wire', self.remove_wire, 'MakerQuiet'))
        right.addWidget(section('CONNECT WITHOUT THE MOUSE'))
        self.endpoint_components = [QComboBox(), QComboBox()]
        self.endpoint_pins = [QComboBox(), QComboBox()]
        form = form_layout()
        for index in range(2):
            pair = QHBoxLayout()
            pair.setSpacing(4)
            pair.addWidget(self.endpoint_components[index], 2)
            pair.addWidget(self.endpoint_pins[index], 1)
            form.addRow('From' if index == 0 else 'To', pair)
            self.endpoint_components[index].setAccessibleName('From part' if index == 0 else 'To part')
            self.endpoint_pins[index].setAccessibleName('From pin' if index == 0 else 'To pin')
            self.endpoint_components[index].currentIndexChanged.connect(lambda _, i=index: self.fill_pins(i))
        right.addLayout(form)
        right.addWidget(button('Connect these pins', self.connect_controls))
        right.addStretch(1)

        middle = QVBoxLayout()
        middle.setContentsMargins(0, 0, 0, 0)
        middle.setSpacing(0)
        self.circuit_canvas = CircuitCanvas()
        self.circuit_canvas.empty_image = art('empty-wire.png')
        self.circuit_canvas.wire_requested.connect(self.connect_pins)
        self.circuit_canvas.component_moved.connect(self.move_component)
        self.circuit_canvas.component_selected.connect(self.select_component_id)
        self.circuit_canvas.wire_selected.connect(self.select_wire_id)
        self.circuit_canvas.delete_pressed.connect(self.delete_selected)
        self.circuit_canvas.part_pressed.connect(self.press_part)
        self.focus_targets['circuit-canvas'] = self.circuit_canvas
        middle.addWidget(self.circuit_canvas, 1)
        strip = QFrame()
        strip.setObjectName('MakerPanel')
        readings = QVBoxLayout(strip)
        readings.setContentsMargins(14, 7, 14, 7)
        readings.setSpacing(4)
        head = QHBoxLayout()
        words = QVBoxLayout()   # The status and its note stack, so a small window does not squeeze the note.
        words.setSpacing(0)
        self.wire_status = text('', 'MakerTitle', False)
        words.addWidget(self.wire_status)
        self.wire_detail = text('', 'MakerCaption')
        words.addWidget(self.wire_detail)
        head.addLayout(words, 1)
        self.tidy_button = button('Tidy up', self.tidy_circuit, 'MakerQuiet')
        self.tidy_button.setToolTip('Line every part up so nothing overlaps.')
        head.addWidget(self.tidy_button)
        self.readings_button = button('Readings', self.toggle_readings, 'MakerQuiet')
        head.addWidget(self.readings_button)
        head.addWidget(compact(button('Check wiring', self.check_wiring), True))
        readings.addLayout(head)
        self.circuit_feedback = QPlainTextEdit()
        self.circuit_feedback.setObjectName('MakerLog')
        self.circuit_feedback.setAccessibleName('Circuit readings and problems')
        self.circuit_feedback.setReadOnly(True)
        self.circuit_feedback.setMaximumHeight(96)
        self.circuit_feedback.hide()
        readings.addWidget(self.circuit_feedback)
        self.focus_targets['wire-problems'] = strip
        middle.addWidget(strip)
        return three_split(side_panel(left), wrap(middle), side_panel(right), [296, 760, 262])

    def toggle_readings(self):
        self.circuit_feedback.setVisible(not self.circuit_feedback.isVisible())

    def filter_parts(self, words):
        words = words.strip().lower()
        for label, cards in self.part_titles:
            shown = 0
            for card_ in cards:
                match = not words or words in (card_.title + ' ' + card_.detail).lower()
                card_.setVisible(match)
                shown += match
            label.setVisible(shown > 0)

    def press_part(self, cid):
        c = next(x for x in self.project.data['circuit']['components'] if x['id'] == cid)
        if c['kind'] in ('button', 'switch'):
            self.change(lambda d: next(x for x in d['circuit']['components'] if x['id'] == cid)['properties'].update(pressed=not c['properties'].get('pressed', False)))

    def add_kind(self, kind):
        made = component(kind)
        made['position'] = free_spot(self.project.data['circuit']['components'], made)
        self.change(lambda d: d['circuit']['components'].append(made))
        self.components.setCurrentRow(self.components.count() - 1)
        self.circuit_canvas.fit_view()

    def add_component(self):
        self.add_kind(self.component_kind.currentData())

    def select_component_id(self, cid):
        self.components.setCurrentRow(next((i for i, c in enumerate(self.project.data['circuit']['components']) if c['id'] == cid), -1))

    def select_wire_id(self, wire_id):
        self.wires.setCurrentRow(next((i for i, w in enumerate(self.project.data['circuit']['wires']) if w['id'] == wire_id), -1))

    def selected_component(self):
        row = self.components.currentRow()
        return self.project.data['circuit']['components'][row] if 0 <= row < len(self.project.data['circuit']['components']) else None

    def select_component(self, row):
        c = self.selected_component()
        shown = c is not None
        self.component_empty.setVisible(not shown)
        for widget in (self.component_title, self.component_about, self.component_picture, self.component_pins, self.component_remove):
            widget.setVisible(shown)
        if not shown:
            for widget in (self.component_value_label, self.component_slider, self.component_value, self.component_pressed):
                widget.setVisible(False)
            return
        self.circuit_canvas.selected_id = c['id']
        self.circuit_canvas.update()
        kind = c['kind']
        self.component_title.setText(c['name'])
        self.component_about.setText(ABOUT[kind])
        picture = art(f'part-{kind}.png')
        if not picture.isNull():
            self.component_picture.setPixmap(picture.scaledToHeight(round(118 * self.scale), Qt.TransformationMode.SmoothTransformation))
        names = {x['id']: x['name'] for x in self.project.data['circuit']['components']}
        joined = []
        for wire in self.project.data['circuit']['wires']:
            for mine, other in (('from', 'to'), ('to', 'from')):
                if wire[mine]['componentId'] == c['id']:
                    joined.append(f'{wire[mine]["pin"]} → {names[wire[other]["componentId"]]} {wire[other]["pin"]}')
        self.component_pins.setText('\n'.join(joined) or 'Nothing connected yet.\nDrag from a pin to another pin.')
        field = 'resistance' if kind in ('resistor', 'motor') else 'angle' if kind == 'servo' else 'value'
        editable = kind in ('resistor', 'motor', 'servo', 'potentiometer', 'distance_sensor', 'photoresistor', 'temperature_sensor')
        self._loading_component = True
        self.component_value_label.setText('Resistance (ohms)' if field == 'resistance' else 'Servo angle (degrees)' if field == 'angle' else 'Knob position (0–1)' if kind == 'potentiometer' else 'Light level (0 dark – 1 bright)' if kind == 'photoresistor' else 'Temperature (°C)' if kind == 'temperature_sensor' else 'Sensor distance (mm)')
        low = .01 if field == 'resistance' else -40 if kind == 'temperature_sensor' else 0
        high = 1 if kind in ('potentiometer', 'photoresistor') else 125 if kind == 'temperature_sensor' else 180 if kind == 'servo' else 4000 if kind == 'distance_sensor' else 100000
        self.component_value.setRange(low, high)
        self.component_value.setValue(c['properties'].get(field, 0))
        self.component_value.setEnabled(editable)
        slides = editable and field != 'resistance'
        self.component_slider.setRange(0, 1000)
        self.component_slider.setValue(round((self.component_value.value() - low) / (high - low) * 1000) if slides else 0)
        self.component_pressed.setText('Switched to B' if kind == 'switch' else 'Button pressed')
        self.component_pressed.setChecked(c['properties'].get('pressed', False))
        self._loading_component = False
        self.component_value_label.setVisible(editable)
        self.component_value.setVisible(editable)
        self.component_slider.setVisible(slides)
        self.component_pressed.setVisible(kind in ('button', 'switch'))

    def slide_component(self, value):
        if getattr(self, '_loading_component', False):
            return
        low, high = self.component_value.minimum(), self.component_value.maximum()
        self.component_value.setValue(low + (high - low) * value / 1000)

    def component_edited(self, *_args):
        if not getattr(self, '_loading_component', False) and not self._refreshing:
            self.apply_component()

    def apply_component(self):
        c = self.selected_component()
        if not c:
            return

        def edit(d):
            target = next(x for x in d['circuit']['components'] if x['id'] == c['id'])
            kind = target['kind']
            field = 'resistance' if kind in ('resistor', 'motor') else 'angle' if kind == 'servo' else 'pressed' if kind in ('button', 'switch') else 'value'
            if kind in ('resistor', 'motor', 'servo', 'potentiometer', 'distance_sensor', 'photoresistor', 'temperature_sensor', 'button', 'switch'):
                target['properties'][field] = self.component_pressed.isChecked() if field == 'pressed' else self.component_value.value()
        self.change(edit)

    def fill_pins(self, index):
        cid = self.endpoint_components[index].currentData()
        self.endpoint_pins[index].clear()
        c = next((c for c in self.project.data['circuit']['components'] if c['id'] == cid), None)
        if c:
            self.endpoint_pins[index].addItems(pins_for(c))

    def connect_controls(self):
        self.connect_pins(*[{'componentId': self.endpoint_components[i].currentData(), 'pin': self.endpoint_pins[i].currentText()} for i in range(2)])

    def connect_pins(self, first, second):
        if any({tuple(w['from'].items()), tuple(w['to'].items())} == {tuple(first.items()), tuple(second.items())} for w in self.project.data['circuit']['wires']):
            self.tell('Those pins are already connected.')
            return
        self.change(lambda d: d['circuit']['wires'].append({'id': identifier(), 'from': first, 'to': second,
                                                            'color': wire_color(first, second, len(d['circuit']['wires']))}))

    def move_component(self, cid, position):
        self.change(lambda d: next(c for c in d['circuit']['components'] if c['id'] == cid).update(position=position))

    def remove_wire(self):
        row = self.wires.currentRow()
        if row >= 0:
            self.change(lambda d: d['circuit']['wires'].pop(row))
        self.circuit_canvas.selected_wire = ''

    def delete_selected(self):
        if self.circuit_canvas.selected_wire:
            self.select_wire_id(self.circuit_canvas.selected_wire)
            self.remove_wire()
        elif self.circuit_canvas.selected_id:
            self.remove_component()

    def remove_component(self):
        c = self.selected_component()
        if not c:
            return

        def edit(d):
            d['circuit']['components'] = [x for x in d['circuit']['components'] if x['id'] != c['id']]
            d['circuit']['wires'] = [w for w in d['circuit']['wires'] if c['id'] not in (w['from']['componentId'], w['to']['componentId'])]
            for j in d['robot']['joints']:
                if j.get('actuatorId') == c['id']:
                    j.pop('actuatorId')
        self.change(edit)
        self.circuit_canvas.selected_id = ''

    def refresh_wire(self, d, fit):
        old = self.components.currentRow()
        self.components.clear()
        for combo in self.endpoint_components:
            combo.clear()
        for c in d['circuit']['components']:
            self.components.addItem(c['name'])
            for combo in self.endpoint_components:
                combo.addItem(c['name'], c['id'])
        self.wires.clear()
        names = {c['id']: c['name'] for c in d['circuit']['components']}
        for w in d['circuit']['wires']:
            self.wires.addItem(f'{names[w["from"]["componentId"]]} {w["from"]["pin"]} → {names[w["to"]["componentId"]]} {w["to"]["pin"]}')
        from copy import deepcopy
        self.circuit_canvas.set_circuit(deepcopy(d['circuit']), fit)
        self.components.setCurrentRow(min(max(0, old), self.components.count() - 1))
        self.select_component(self.components.currentRow())
        self.check_wiring()

    def show_circuit_result(self, result):
        self.last_circuit = result
        self.circuit_canvas.result = result
        self.circuit_canvas.update()
        names = {c['id']: c['name'] for c in self.project.data['circuit']['components']}
        lines = [f'{d["severity"].upper()}: {names.get(d.get("componentId"), "Circuit")}: {d["message"]}' for d in result.diagnostics]
        for cid, state in result.components.items():
            lines.append(names[cid] + ': ' + ', '.join(f'{key}={value:.3g}' if isinstance(value, float) else f'{key}={value}' for key, value in state.items() if key != 'kind'))
        self.circuit_feedback.setPlainText('\n'.join(lines) or 'Add components and connect their pins to begin.')
        errors = sum(1 for d in result.diagnostics if d['severity'] == 'error')
        warnings = sum(1 for d in result.diagnostics if d['severity'] == 'warning')
        problem = next((d for d in result.diagnostics if d['severity'] in ('error', 'warning')), None)
        if not names:
            self.wire_status.setText('Nothing wired yet')
            self.wire_detail.setText('Drag from one pin to another to add a wire.')
        elif problem:
            self.wire_status.setText(f'{errors + warnings} thing{"s" if errors + warnings != 1 else ""} to fix')
            self.wire_detail.setText(f'{names.get(problem.get("componentId"), "Circuit")}: {problem["message"]}')
        else:
            self.wire_status.setText('Wiring looks good')
            self.wire_detail.setText('Teaching model. Check real wiring yourself.')

    def tidy_circuit(self):
        """Boards first, then everything else in neat columns with room for the wires."""
        def edit(d):
            parts = sorted(d['circuit']['components'], key=lambda c: c['kind'] not in ('uno', 'breadboard'))
            x, y = 40, 40
            for part in parts:
                height = part_height(part)
                if y > 40 and y + height > 860:
                    x, y = x + WIDTH + 130, 40
                part['position'] = [x, y]
                y += height + 44
        self.change(edit)
        self.circuit_canvas.fit_view()

    def check_wiring(self):
        from ..workflow import live_circuit
        self.guard(lambda: self.show_circuit_result(live_circuit(self.project.data)))
