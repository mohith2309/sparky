"""Motor-driver behavior and native/web agreement, without CAD/GUI dependencies."""
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from sparky.maker.circuits import COMPONENTS, simulate
from sparky.maker.code import run, arduino_source
from sparky.maker.project import MakerProject, ProjectError


def component(kind, cid):
    return {'id': cid, 'kind': kind, 'name': COMPONENTS[kind]['name'],
            'position': [0, 0], 'properties': deepcopy(COMPONENTS[kind].get('defaults', {}))}


def wire(circuit, a, ap, b, bp):
    circuit['wires'].append({'id': f'wire-{len(circuit["wires"])}',
                            'from': {'componentId': a, 'pin': ap},
                            'to': {'componentId': b, 'pin': bp}, 'color': '#d97757'})


def motor_circuit():
    c = {'components': [component('uno', 'board'), component('motor_driver', 'driver'),
                        component('motor', 'motor')], 'wires': []}
    for a, ap, b, bp in [('board', '5V', 'driver', 'VCC'), ('board', '5V', 'driver', 'VM'),
                         ('board', 'GND', 'driver', 'GND'), ('board', 'D2', 'driver', 'IN1'),
                         ('board', 'D3', 'driver', 'IN2'), ('board', 'D5', 'driver', 'EN'),
                         ('driver', 'OUT1', 'motor', '+'), ('driver', 'OUT2', 'motor', '-')]:
        wire(c, a, ap, b, bp)
    return c


def outputs(a=5, b=0, enable=5):
    return {'board': {'D2': a, 'D3': b, 'D5': enable}}


def disconnect(circuit, cid, pin):
    circuit['wires'] = [w for w in circuit['wires']
                        if all(w[end] != {'componentId': cid, 'pin': pin} for end in ('from', 'to'))]


class MotorDriverTests(unittest.TestCase):
    def test_motor_project_schema_and_pwm_program_roundtrip(self):
        project = MakerProject.load(Path(__file__).parent / 'fixtures/motor-driver.sparkmaker')
        schema = json.loads((Path(__file__).parents[1] / 'sparky/maker/schema.json').read_text())
        kinds = schema['properties']['circuit']['properties']['components']['items']['properties']['kind']['enum']
        self.assertEqual(set(kinds), set(COMPONENTS))
        for value in (0, .25, .5, 1):
            project.data['circuit']['components'][-1]['properties']['value'] = value
            outcome = run(project.data)
            expected = int(value * 255 + .5) / 255
            self.assertAlmostEqual(outcome['circuit'].components['motor']['speed'], expected)
        source = arduino_source(project.data)
        self.assertIn('analogWrite(5, int(constrain((knob), 0.0f, 1.0f) * 255.0f + 0.5f));', source)
        self.assertIn('pinMode(5, OUTPUT);', source)
        project.data['code']['source'] = project.data['code']['source'].replace('D2 high', 'D2 low').replace('D3 low', 'D3 high')
        self.assertEqual(run(project.data)['circuit'].components['motor']['speed'], -1)

    def test_pwm_clamps_and_rejects_unavailable_or_conflicting_pins(self):
        project = MakerProject.load(Path(__file__).parent / 'fixtures/motor-driver.sparkmaker')
        for value, expected in [(-4, 0), (2, 1)]:
            project.data['code']['source'] = f'write D2 high\nwrite D3 low\npwm D5 to {value}'
            self.assertEqual(run(project.data)['circuit'].components['motor']['speed'], expected)
        for source in ['pwm D2 to .5', 'pwm D5 to __import__("os")',
                       'servo D9 to 90\npwm D10 to .5', 'pwm D9 to .5\nservo D4 to 90',
                       'servo D5 to 90\npwm D5 to .5', 'servo D5 to 90\nwrite D5 high']:
            project.data['code']['source'] = source
            with self.subTest(source=source), self.assertRaises(ProjectError):
                run(project.data)

    def test_unsafe_wiring_cannot_export_an_arduino_program(self):
        project = MakerProject.load(Path(__file__).parent / 'fixtures/motor-driver.sparkmaker')
        project.data['code']['source'] = 'write D2 high\nwrite D3 low\npwm D5 to 1'
        wire(project.data['circuit'], 'driver', 'OUT1', 'driver', 'OUT2')
        with self.assertRaisesRegex(ProjectError, 'circuit errors'):
            arduino_source(project.data)

    def test_forward_reverse_and_pwm_voltage_current(self):
        for a, b, enable, speed in [(5, 0, 5, 1), (0, 5, 5, -1), (5, 0, 2.5, .5), (0, 5, 1.25, -.25)]:
            with self.subTest(speed=speed):
                result = simulate(motor_circuit(), outputs(a, b, enable))
                self.assertTrue(result.safe_to_run)
                self.assertAlmostEqual(result.components['motor']['speed'], speed)
                self.assertAlmostEqual(result.components['motor']['voltage'], speed * 5)
                self.assertAlmostEqual(result.components['motor']['currentMA'], abs(speed) * 250)
                self.assertEqual(result.components['driver']['mode'], 'forward' if speed > 0 else 'reverse')

    def test_brake_has_grounded_outputs_but_coast_is_high_impedance(self):
        for high in (0, 5):
            result = simulate(motor_circuit(), outputs(high, high))
            self.assertEqual(result.components['driver']['mode'], 'brake')
            self.assertEqual(result.voltages['driver:OUT1'], 0)
            self.assertEqual(result.voltages['driver:OUT2'], 0)
            self.assertEqual(result.components['motor']['speed'], 0)
        result = simulate(motor_circuit(), outputs(enable=0))
        self.assertEqual(result.components['driver']['mode'], 'coast')
        self.assertIsNone(result.voltages['driver:OUT1'])
        self.assertIsNone(result.voltages['driver:OUT2'])
        self.assertEqual(result.components['motor']['speed'], 0)

    def test_missing_power_or_control_wire_stops_motor(self):
        for pin in ('VCC', 'VM', 'GND', 'IN1', 'IN2', 'EN'):
            with self.subTest(pin=pin):
                c = motor_circuit()
                disconnect(c, 'driver', pin)
                result = simulate(c, outputs())
                self.assertEqual(result.components['motor']['speed'], 0)
                self.assertFalse(result.components['driver']['enabled'])
                self.assertTrue(any(d['severity'] == 'warning' for d in result.diagnostics))

    def test_ambiguous_direction_input_coasts(self):
        result = simulate(motor_circuit(), outputs(a=2.5))
        self.assertEqual(result.components['driver']['mode'], 'coast')
        self.assertEqual(result.components['motor']['speed'], 0)
        self.assertTrue(any('ambiguous' in d['message'] for d in result.diagnostics))

    def test_broken_motor_wire_removes_current_and_motion(self):
        for pin in ('+', '-'):
            c = motor_circuit()
            disconnect(c, 'motor', pin)
            result = simulate(c, outputs())
            self.assertEqual(result.components['motor']['speed'], 0)
            self.assertEqual(result.components['motor']['currentMA'], 0)

    def test_short_between_outputs_is_an_error(self):
        c = motor_circuit()
        wire(c, 'driver', 'OUT1', 'driver', 'OUT2')
        result = simulate(c, outputs())
        self.assertFalse(result.safe_to_run)
        self.assertTrue(any('conflict' in d['message'].lower() for d in result.diagnostics))

    def test_gpio_motor_power_is_rejected(self):
        c = motor_circuit()
        disconnect(c, 'motor', '+')
        wire(c, 'board', 'D6', 'motor', '+')
        result = simulate(c, {'board': {**outputs()['board'], 'D6': 5}})
        self.assertFalse(result.safe_to_run)
        self.assertTrue(any('GPIO' in d['message'] for d in result.diagnostics))

    def test_feedback_driver_wiring_is_explicitly_unsupported(self):
        c = motor_circuit()
        disconnect(c, 'driver', 'IN1')
        wire(c, 'driver', 'OUT1', 'driver', 'IN1')
        result = simulate(c, outputs())
        self.assertFalse(result.safe_to_run)
        self.assertTrue(any('feed driver' in d['message'] for d in result.diagnostics))

    def test_enable_reads_passive_voltage_not_only_direct_board_pins(self):
        c = motor_circuit()
        c['components'].append(component('potentiometer', 'knob'))
        c['components'][-1]['properties']['value'] = .25
        disconnect(c, 'driver', 'EN')
        for a, ap, b, bp in [('board', '5V', 'knob', 'VCC'), ('board', 'GND', 'knob', 'GND'),
                             ('knob', 'OUT', 'driver', 'EN')]:
            wire(c, a, ap, b, bp)
        result = simulate(c, outputs())
        self.assertAlmostEqual(result.components['motor']['speed'], .25)

    def test_two_wheels_independent_and_order_does_not_change_results(self):
        c = motor_circuit()
        c['components'] += [component('motor_driver', 'right-driver'), component('motor', 'right-motor')]
        for a, ap, b, bp in [('board', '5V', 'right-driver', 'VCC'), ('board', '5V', 'right-driver', 'VM'),
                             ('board', 'GND', 'right-driver', 'GND'), ('board', 'D7', 'right-driver', 'IN1'),
                             ('board', 'D8', 'right-driver', 'IN2'), ('board', 'D9', 'right-driver', 'EN'),
                             ('right-driver', 'OUT1', 'right-motor', '+'), ('right-driver', 'OUT2', 'right-motor', '-')]:
            wire(c, a, ap, b, bp)
        pins = {'board': {**outputs()['board'], 'D7': 0, 'D8': 5, 'D9': 2.5}}
        result = simulate(c, pins)
        self.assertEqual(result.components['motor']['speed'], 1)
        self.assertEqual(result.components['right-motor']['speed'], -.5)
        c['components'].reverse()
        c['wires'].reverse()
        self.assertEqual(result.components, simulate(c, pins).components)

    def test_limits_are_exposed_and_project_is_not_mutated(self):
        c = motor_circuit()
        before = deepcopy(c)
        result = simulate(c, outputs())
        self.assertEqual(c, before)
        self.assertTrue(any('No inertia, back-EMF' in d['message'] for d in result.diagnostics))

    def test_web_matches_native_and_accepts_driver_project_roundtrip(self):
        web = Path(os.environ.get('SPARKY_WEB_DIR', Path(__file__).resolve().parents[2] / 'mohith-sites' / 'sparky-alpha'))
        node = shutil.which('node')
        if not node or not (web / 'src/circuits.js').exists():
            self.skipTest('Sibling web workspace and Node are needed for client parity.')
        scenarios = [(motor_circuit(), outputs(a, b, en)) for a, b, en in
                     [(5, 0, 5), (0, 5, 5), (5, 0, 2.5), (0, 5, 1.25), (5, 5, 5), (0, 0, 5), (5, 0, 0), (2.5, 0, 5)]]
        for pin in ('VCC', 'VM', 'GND', 'IN1', 'IN2', 'EN'):
            c = motor_circuit()
            disconnect(c, 'driver', pin)
            scenarios.append((c, outputs()))
        c = motor_circuit()
        wire(c, 'driver', 'OUT1', 'driver', 'OUT2')
        scenarios.append((c, outputs()))
        script = '''import fs from 'node:fs';
import {simulate} from './src/circuits.js';
import {newProject,validate} from './src/project.js';
const cases=JSON.parse(fs.readFileSync(0,'utf8'));
for(const [c] of cases){const p=newProject();p.circuit=c;validate(JSON.parse(JSON.stringify(p)));}
process.stdout.write(JSON.stringify(cases.map(([c,o])=>simulate(c,o))));'''
        completed = subprocess.run([node, '--input-type=module', '-e', script], cwd=web,
                                   input=json.dumps(scenarios), text=True, capture_output=True, check=True, timeout=20)
        web_results = json.loads(completed.stdout)
        for (c, pins), actual in zip(scenarios, web_results):
            expected = simulate(c, pins)
            self.assertEqual(expected.safe_to_run, actual['safe'])
            self.assertEqual(expected.components, actual['components'])
            self.assertEqual(expected.voltages, actual['voltages'])


if __name__ == '__main__':
    unittest.main()
