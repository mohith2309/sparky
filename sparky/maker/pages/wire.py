"""Wire: a visual parts list, a live board and an inspector for the chosen part."""
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit, QSlider,
                             QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ..circuits import COMPONENTS, pins_for, simulate
from ..courses import component
from ..icons import PART_ICONS
from ..project import identifier
from ..ui import compact, text
from ..viewport import CircuitCanvas
from ..widgets import ToolButton
from .common import art, button, form_layout, number_box, section, side_panel, three_split, wrap, wrapping_list

GROUPS = (('BOARDS', ('uno', 'breadboard')),
          ('INPUTS', ('button', 'switch', 'potentiometer', 'photoresistor', 'temperature_sensor', 'distance_sensor')),
          ('OUTPUTS', ('led', 'rgb_led', 'buzzer', 'servo', 'motor', 'motor_driver')),
          ('BASICS', ('resistor',)))
SHORT = {'uno': 'Uno', 'breadboard': 'Breadboard', 'button': 'Button', 'switch': 'Switch', 'potentiometer': 'Knob', 'photoresistor': 'Light',
         'temperature_sensor': 'Temp', 'distance_sensor': 'Distance', 'led': 'LED', 'rgb_led': 'RGB LED', 'buzzer': 'Buzzer', 'servo': 'Servo',
         'motor': 'Motor', 'motor_driver': 'Driver', 'resistor': 'Resistor'}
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
        self.part_tiles = {}
        host = QWidget()
        host.setObjectName('MakerPanel')
        self.focus_targets['parts-list'] = host
        stack = QVBoxLayout(host)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(6)
        for title, kinds in GROUPS:
            stack.addWidget(section(title, title != 'BOARDS'))
            grid = QGridLayout()
            grid.setSpacing(2)
            for index, kind in enumerate(kinds):
                tile = ToolButton(PART_ICONS[kind], SHORT[kind], f'Add {COMPONENTS[kind]["name"]}', lambda k=kind: self.add_kind(k))
                tile.setFixedSize(66, 52)
                self.tinted_tools.append(tile)
                self.part_tiles[kind] = tile
                grid.addWidget(tile, index // 3, index % 3)
            stack.addLayout(grid)
        left.addWidget(host)
        left.addStretch(1)
        # Screen readers and keyboards get the same library as a plain list.
        self.component_kind = QComboBox()
        self.component_kind.setAccessibleName('Part to add')
        for key, value in COMPONENTS.items():
            self.component_kind.addItem(value['name'], key)
        left.addWidget(section('ADD BY NAME'))
        left.addWidget(self.component_kind)
        left.addWidget(button('Add this part', self.add_component))

        right = QVBoxLayout()
        right.addWidget(section('THIS CIRCUIT', False))
        self.components = wrapping_list()
        self.components.setAccessibleName('Components in this circuit')
        self.components.setMaximumHeight(150)
        self.components.currentRowChanged.connect(self.select_component)
        right.addWidget(self.components)
        self.component_title = section('SELECTED PART')
        right.addWidget(self.component_title)
        self.component_value_label = text('Value', 'MakerCaption')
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
        self.component_remove = button('Remove this part', self.remove_component, 'MakerQuiet')
        right.addWidget(self.component_remove)
        right.addWidget(section('WIRES'))
        self.wires = wrapping_list()
        self.wires.setAccessibleName('Wires in this circuit')
        self.wires.setMinimumHeight(90)
        right.addWidget(self.wires, 1)
        right.addWidget(button('Remove selected wire', self.remove_wire, 'MakerQuiet'))
        right.addWidget(section('CONNECT BY NAME'))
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
        self.focus_targets['circuit-canvas'] = self.circuit_canvas
        middle.addWidget(self.circuit_canvas, 1)
        strip = QFrame()
        strip.setObjectName('MakerPanel')
        readings = QVBoxLayout(strip)
        readings.setContentsMargins(14, 8, 14, 8)
        readings.setSpacing(4)
        head = QHBoxLayout()
        self.wire_status = text('', 'MakerTitle', False)
        head.addWidget(self.wire_status, 1)
        head.addWidget(text('Teaching model. Check real wiring yourself.', 'MakerCaption', False))
        head.addWidget(compact(button('Check wiring', self.check_wiring), True))
        readings.addLayout(head)
        self.circuit_feedback = QPlainTextEdit()
        self.circuit_feedback.setObjectName('MakerLog')
        self.circuit_feedback.setAccessibleName('Circuit readings and problems')
        self.circuit_feedback.setReadOnly(True)
        self.circuit_feedback.setMaximumHeight(96)
        readings.addWidget(self.circuit_feedback)
        self.focus_targets['wire-problems'] = strip
        middle.addWidget(strip)
        return three_split(side_panel(left), wrap(middle), side_panel(right), [236, 620, 276])

    def add_kind(self, kind):
        count = len(self.project.data['circuit']['components'])
        spot = [40 + (count % 4) * 200, 40 + (count // 4) * 200]
        self.change(lambda d: d['circuit']['components'].append(component(kind, position=spot)))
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
        for widget in (self.component_title, self.component_remove):
            widget.setVisible(shown)
        if not shown:
            for widget in (self.component_value_label, self.component_slider, self.component_value, self.component_pressed):
                widget.setVisible(False)
            return
        self.circuit_canvas.selected_id = c['id']
        self.circuit_canvas.update()
        kind = c['kind']
        self.component_title.setText(c['name'].upper())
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
        if not names:
            self.wire_status.setText('Nothing wired yet')
        elif errors or warnings:
            self.wire_status.setText(f'{errors + warnings} thing{"s" if errors + warnings != 1 else ""} to fix')
        else:
            self.wire_status.setText('Wiring looks good')

    def check_wiring(self):
        from ..workflow import live_circuit
        self.guard(lambda: self.show_circuit_result(live_circuit(self.project.data)))
