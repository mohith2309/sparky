"""Tools round 2: temperature sensor, RGB LED and slide switch in the circuit simulator,
servo transmissions in the URDF export, and animation export to GIF."""
import json
import os
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('SPARKY_USER_DIR', tempfile.mkdtemp(prefix='sparky-tools2-'))

from sparky.maker.circuits import simulate, tmp36_volts
from sparky.maker.code import run
from sparky.maker.courses import component, smart_barrier
from sparky.maker.project import MakerProject, ProjectError, new_project, validate_project
from sparky.maker.robotics import urdf


def circuit(*parts, wires=()):
    """parts: components; wires: ((component, pin), (component, pin)) pairs."""
    data = new_project()
    data['circuit']['components'] = list(parts)
    data['circuit']['wires'] = [{'id': f'w{i}', 'from': {'componentId': a['id'], 'pin': p},
                                 'to': {'componentId': b['id'], 'pin': q}} for i, ((a, p), (b, q)) in enumerate(wires)]
    return validate_project(data)


def gif_delays(raw):
    """Frame delays (1/100 s) found by walking the GIF's blocks, not by searching bytes."""
    i, flags = 13, raw[10]
    if flags & 0x80:
        i += 3 * (2 << (flags & 7))
    delays = []
    while raw[i] != 0x3B:
        if raw[i] == 0x21:                                   # extension
            if raw[i + 1] == 0xF9:
                delays.append(struct.unpack('<H', raw[i + 4:i + 6])[0])
            i += 2
        elif raw[i] == 0x2C:                                 # image: descriptor, local table, LZW size
            flags, i = raw[i + 9], i + 10
            if flags & 0x80:
                i += 3 * (2 << (flags & 7))
            i += 1
        else:
            raise AssertionError(f'unexpected GIF block {raw[i]:#x} at {i}')
        while raw[i]:                                        # data sub-blocks
            i += raw[i] + 1
        i += 1
    return delays


class TemperatureSensor(unittest.TestCase):
    def setUp(self):
        self.uno, self.sensor = component('uno'), component('temperature_sensor')

    def project(self, powered=True, celsius=25):
        self.sensor['properties']['value'] = celsius
        wires = [((self.sensor, 'OUT'), (self.uno, 'A2')), ((self.sensor, 'GND'), (self.uno, 'GND'))]
        if powered:
            wires.append(((self.sensor, 'VCC'), (self.uno, '5V')))
        data = circuit(self.uno, self.sensor, wires=wires)
        data['code']['source'] = 'read analog A2 into heat\n'
        return data

    def test_output_voltage_and_reading(self):
        for celsius, volts in [(25, 0.75), (0, 0.5), (125, 1.75), (-40, 0.1), (200, 1.75), (-90, 0.1)]:
            data = self.project(celsius=celsius)
            self.assertAlmostEqual(tmp36_volts(celsius), volts, places=12)
            result = simulate(data['circuit'])
            self.assertAlmostEqual(result.voltages[f"{self.uno['id']}:A2"], volts, places=9)
            state = result.components[self.sensor['id']]
            self.assertTrue(state['powered'])
            self.assertAlmostEqual(run(data)['variables']['heat'], volts / 5, places=9)

    def test_unpowered_sensor_has_no_output(self):
        data = self.project(powered=False)
        result = simulate(data['circuit'])
        self.assertFalse(result.components[self.sensor['id']]['powered'])
        self.assertTrue(any('Temperature sensor needs' in d['message'] for d in result.diagnostics))
        with self.assertRaises(ProjectError):
            run(data)                                      # a floating analog pin is an error to fix


class RgbLedAndSwitch(unittest.TestCase):
    def test_each_channel_has_its_own_forward_voltage(self):
        uno, rgb = component('uno'), component('rgb_led')
        red, green = component('resistor', resistance=220), component('resistor', resistance=220)
        data = circuit(uno, rgb, red, green, wires=[
            ((uno, '5V'), (red, '1')), ((red, '2'), (rgb, 'R')),
            ((uno, '5V'), (green, '1')), ((green, '2'), (rgb, 'G')), ((rgb, 'K'), (uno, 'GND'))])
        channels = simulate(data['circuit']).components[rgb['id']]['channels']
        self.assertAlmostEqual(channels['R']['currentMA'], round(3 / 230 * 1000, 3))
        self.assertAlmostEqual(channels['G']['currentMA'], round(2 / 230 * 1000, 3))
        self.assertEqual([channels[c]['lit'] for c in 'RGB'], [True, True, False])

    def test_overcurrent_is_reported(self):
        uno, rgb, low = component('uno'), component('rgb_led'), component('resistor', resistance=50)
        data = circuit(uno, rgb, low, wires=[((uno, '5V'), (low, '1')), ((low, '2'), (rgb, 'B')), ((rgb, 'K'), (uno, 'GND'))])
        result = simulate(data['circuit'])
        self.assertTrue(any('RGB LED B current exceeds' in d['message'] for d in result.diagnostics))

    def test_switch_routes_power_to_a_or_b(self):
        uno, switch = component('uno'), component('switch')
        leds = [component('led'), component('led')]
        resistors = [component('resistor', resistance=220), component('resistor', resistance=220)]
        wires = [((uno, '5V'), (switch, 'COM'))]
        for throw, r, led in zip('AB', resistors, leds):
            wires += [((switch, throw), (r, '1')), ((r, '2'), (led, 'A')), ((led, 'K'), (uno, 'GND'))]
        data = circuit(uno, switch, *resistors, *leds, wires=wires)
        for pressed, want in [(False, [True, False]), (True, [False, True])]:
            switch['properties']['pressed'] = pressed
            data['circuit']['components'][1]['properties']['pressed'] = pressed
            result = simulate(data['circuit'])
            self.assertEqual([result.components[led['id']]['lit'] for led in leds], want)
            self.assertEqual(result.components[switch['id']]['position'], 'B' if pressed else 'A')


class ServoTransmission(unittest.TestCase):
    def test_servo_hinge_gets_a_ros_transmission(self):
        project = smart_barrier().data
        joint = project['robot']['joints'][0]
        self.assertTrue(joint.get('actuatorId'))
        robot = ET.fromstring(urdf(project)[0].split('\n', 1)[1])
        transmissions = robot.findall('transmission')
        self.assertEqual(len(transmissions), 1)
        t = transmissions[0]
        self.assertEqual(t.find('type').text, 'transmission_interface/SimpleTransmission')
        names = {j.get('name') for j in robot.findall('joint')}
        self.assertIn(t.find('joint').get('name'), names)
        self.assertEqual(t.find('joint/hardwareInterface').text, 'hardware_interface/PositionJointInterface')
        self.assertEqual(t.find('actuator/mechanicalReduction').text, '1')


class AnimationGif(unittest.TestCase):
    def test_export_records_every_frame(self):
        from PyQt6.QtWidgets import QApplication
        from sparky.maker.workspace import MakerWindow
        app = QApplication.instance() or QApplication([])
        data = json.loads((Path(__file__).parent / 'fixtures' / 'format-additions.sparkmaker').read_text())
        window = MakerWindow()
        window.project = MakerProject(data)
        window.refresh(True)
        try:
            with tempfile.TemporaryDirectory() as folder:
                path = window.export_animation_gif(Path(folder) / 'barrier.gif', fps=6)
                raw = path.read_bytes()
                self.assertEqual(raw[:6], b'GIF89a')
                self.assertEqual(raw[-1], 0x3B)
                width, height = struct.unpack('<HH', raw[6:10])
                self.assertGreaterEqual(width, 160)
                delays = gif_delays(raw)
                self.assertGreater(len(delays), 2)                        # the hinges really move
                self.assertAlmostEqual(sum(delays), 300 + 300 / 18, delta=3)  # 3 s, plus the held last frame
        finally:
            window.project.saved_revision = window.project.data['revision']
            window.timer.stop(); window.animation_timer.stop(); window.close()
            app.processEvents()

    def test_wire_page_labels(self):
        from PyQt6.QtWidgets import QApplication
        from sparky.maker.workspace import MakerWindow
        app = QApplication.instance() or QApplication([])
        window = MakerWindow()
        project = MakerProject()
        project.change(lambda d: d['circuit']['components'].extend([component('temperature_sensor'), component('switch')]))
        window.project = project
        window.refresh(True)
        try:
            window.components.setCurrentRow(0); window.select_component(0)
            self.assertEqual(window.component_value_label.text(), 'Temperature (°C)')
            self.assertEqual(window.component_value.minimum(), -40)
            window.components.setCurrentRow(1); window.select_component(1)
            self.assertEqual(window.component_pressed.text(), 'Switched to B')
            window.component_pressed.setChecked(True)
            window.apply_component()
            self.assertTrue(window.project.data['circuit']['components'][1]['properties']['pressed'])
        finally:
            window.project.saved_revision = window.project.data['revision']
            window.timer.stop(); window.animation_timer.stop(); window.close()
            app.processEvents()


if __name__ == '__main__':
    unittest.main()
