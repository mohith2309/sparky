"""Polygon sketches, the light sensor and keyframe animation tracks
(docs/4.0/SHARED-FORMAT-ADDITIONS.md), checked against the shared fixture the web tests use too."""
import json
import math
import os
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('SPARKY_USER_DIR', tempfile.mkdtemp(prefix='sparky-format-additions-'))

from sparky.maker.animation import angles_at, pose
from sparky.maker.circuits import ldr_resistance, simulate
from sparky.maker.code import run
from sparky.maker.geometry import GeometryEngine, kernel_available
from sparky.maker.project import MakerProject, ProjectError, validate_project

FIXTURES = Path(__file__).parent / 'fixtures'


def fixture():
    return json.loads((FIXTURES / 'format-additions.sparkmaker').read_text())


EXPECTED = json.loads((FIXTURES / 'format-additions.expected.json').read_text())


def rejects(data):
    try:
        validate_project(data)
    except ProjectError:
        return True
    return False


class Polygon(unittest.TestCase):
    def test_fixture_volume_and_first_corner_without_the_kernel(self):
        engine = GeometryEngine(fixture(), use_kernel=False).build()
        want = EXPECTED['polygon']
        self.assertAlmostEqual(engine.volume(want['solidId']), want['volumeMm3'], places=9)
        mesh = engine.meshes[want['solidId']]
        self.assertTrue(any(all(abs(v[i] - want['firstCorner'][i]) < 1e-9 for i in range(3)) for v in mesh.vertices))
        self.assertEqual(len(mesh.vertices), 2 * want['sides'] + 2)

    @unittest.skipUnless(kernel_available(), 'CAD kernel not installed')
    def test_fixture_volume_and_first_corner_with_the_kernel(self):
        engine = GeometryEngine(fixture(), use_kernel=True).build()
        want = EXPECTED['polygon']
        self.assertAlmostEqual(engine.volume(want['solidId']), want['volumeMm3'], delta=want['volumeMm3'] * 1e-9)
        corners = [v.toTuple() for v in engine.shapes[want['solidId']].vertices().vals()]
        self.assertTrue(any(all(abs(c[i] - want['firstCorner'][i]) < 1e-6 for i in range(3)) for c in corners))
        self.assertEqual(len(corners), 2 * want['sides'])

    def test_sides_rules(self):
        for sides in (2, 13, 6.0, True, None):
            data = fixture()
            data['sketches'][-1]['entities'][0]['sides'] = sides
            self.assertTrue(rejects(data), sides)
        data = fixture()
        data['sketches'][-1]['constraints'] = [{'entityId': 'hex', 'property': 'sides', 'value': 6}]
        self.assertTrue(rejects(data))

    def test_add_polygon_from_the_project_api(self):
        project = MakerProject()
        solid_id = project.add_sketch('polygon', radius=12, sides=5)
        sketch = next(s for s in project.data['sketches'] if s['id'] == next(
            p['sketchId'] for p in project.data['solids'] if p['id'] == solid_id))
        self.assertEqual((sketch['entities'][0]['type'], sketch['entities'][0]['sides']), ('polygon', 5))


class LightSensor(unittest.TestCase):
    def test_resistance_curve(self):
        self.assertAlmostEqual(ldr_resistance(0), 1e6)
        self.assertAlmostEqual(ldr_resistance(1), 1e3)
        self.assertAlmostEqual(ldr_resistance(0.5), 10 ** 4.5)
        self.assertAlmostEqual(ldr_resistance(-3), 1e6)
        self.assertAlmostEqual(ldr_resistance(7), 1e3)

    def test_fixture_divider_voltage_and_code_read(self):
        data, want = fixture(), EXPECTED['lightSensor']
        result = simulate(data['circuit'])
        self.assertTrue(result.safe_to_run)
        self.assertAlmostEqual(result.voltages[want['boardPin']], want['a1Volts'], delta=want['a1Volts'] * 1e-9)
        state = result.components[want['componentId']]
        self.assertEqual(state['light'], 0.5)
        self.assertAlmostEqual(state['resistance'], want['resistanceOhms'], delta=1e-6)
        outcome = run(data)
        self.assertAlmostEqual(outcome['variables'][want['variable']], want['readAnalogValue'], delta=1e-9)

    def test_brighter_light_raises_the_divider_voltage(self):
        data = fixture()
        ldr = next(c for c in data['circuit']['components'] if c['id'] == 'ldr')
        readings = []
        for light in (0, 0.5, 1):
            ldr['properties']['value'] = light
            readings.append(simulate(data['circuit']).voltages[EXPECTED['lightSensor']['boardPin']])
        self.assertLess(readings[0], readings[1])
        self.assertLess(readings[1], readings[2])
        self.assertAlmostEqual(readings[2], 5 * 10000 / 11000, places=9)


class Animation(unittest.TestCase):
    def test_fixture_angles_match_the_spec(self):
        animation = fixture()['extensions']['animation']
        for sample in EXPECTED['animation']:
            got = angles_at(animation, sample['fraction'])
            self.assertEqual(set(got), set(sample['angles']))
            for joint, angle in sample['angles'].items():
                self.assertAlmostEqual(got[joint], angle, delta=1e-9)

    def test_legacy_animation_is_unchanged(self):
        animation = {'jointId': 'j', 'duration': 2, 'start': -30, 'end': 90}
        for fraction in (0, 0.3, 1, 1.5, -1):
            f = max(0, min(1, fraction))
            self.assertAlmostEqual(angles_at(animation, fraction)['j'], -30 + 120 * f, delta=1e-12)

    def test_posing_clamps_to_joint_limits_and_moves_children(self):
        data = fixture()
        animation = data['extensions']['animation']
        animation['tracks'][1]['keyframes'][-1]['angle'] = -90      # elbow limit is -45
        validate_project(data)
        meshes = GeometryEngine(data, use_kernel=False).build().visible_meshes()
        start = {m.solid_id: m.vertices for m in pose(data, meshes, 0)}
        end = {m.solid_id: m.vertices for m in pose(data, meshes, 1)}
        same = {m.solid_id: m.vertices for m in pose(dict(data, extensions={'animation': dict(
            animation, tracks=[animation['tracks'][0], {'jointId': 'elbow', 'keyframes': [
                {'time': 0, 'angle': 0}, {'time': 3, 'angle': -45}]}])}), meshes, 1)}
        self.assertNotEqual(start['forearm'], end['forearm'])
        for a, b in zip(end['forearm'], same['forearm']):
            for i in range(3):
                self.assertAlmostEqual(a[i], b[i], delta=1e-9)

    def test_invalid_tracks_are_refused(self):
        def changed(edit):
            data = fixture()
            edit(data['extensions']['animation'])
            return rejects(data)
        self.assertTrue(changed(lambda a: a.update(easing='bouncy')))
        self.assertTrue(changed(lambda a: a['tracks'][1].update(jointId=a['tracks'][0]['jointId'])))
        self.assertTrue(changed(lambda a: a['tracks'][0]['keyframes'][1].update(time=3)))
        self.assertTrue(changed(lambda a: a['tracks'][0]['keyframes'][0].update(time=0.1)))
        self.assertTrue(changed(lambda a: a['tracks'][1]['keyframes'][-1].update(time=2)))
        self.assertTrue(changed(lambda a: a.update(start=10)))
        self.assertTrue(changed(lambda a: a['tracks'][1].update(jointId='missing')))
        self.assertTrue(changed(lambda a: a['tracks'][0]['keyframes'][1].update(angle=400)))
        self.assertTrue(changed(lambda a: a['tracks'][1].update(keyframes=[
            {'time': i * 3 / 16, 'angle': 0} for i in range(17)])))
        self.assertTrue(changed(lambda a: a.update(tracks=[])))
        self.assertTrue(changed(lambda a: a['tracks'][1]['keyframes'][0].update(time=True)))


class MakerPages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from sparky.maker.workspace import MakerWindow
        self.window = MakerWindow()
        self.window.project = MakerProject(fixture())
        self.window.refresh(True)

    def tearDown(self):
        self.window.timer.stop()
        self.window.animation_timer.stop()
        self.window.project.saved_revision = self.window.project.data['revision']
        self.window.close()

    def test_polygon_button_and_sides_field(self):
        w = self.window
        before = len(w.project.data['solids'])
        w.add_shape('polygon')
        self.assertEqual(len(w.project.data['solids']), before + 1)
        self.assertFalse(w.part_form.isRowVisible(w.dimensions['width']))
        self.assertTrue(w.part_form.isRowVisible(w.dimensions['sides']))
        w.dimensions['sides'].setValue(8)
        w.apply_dimensions()
        entity = w.project.data['sketches'][-1]['entities'][0]
        self.assertEqual((entity['type'], entity['sides']), ('polygon', 8))
        self.assertIs(type(entity['sides']), int)

    def test_light_sensor_value_field(self):
        w = self.window
        row = next(i for i, c in enumerate(w.project.data['circuit']['components']) if c['kind'] == 'photoresistor')
        w.components.setCurrentRow(row)
        w.select_component(row)
        self.assertIn('Light level', w.component_value_label.text())
        self.assertTrue(w.component_value.isEnabled())
        w.component_value.setValue(0.9)
        w.apply_component()
        self.assertEqual(w.project.data['circuit']['components'][row]['properties']['value'], 0.9)

    def test_add_and_remove_keyframes(self):
        w = self.window
        elbow = w.animation_joint.findData('elbow')
        w.animation_joint.setCurrentIndex(elbow)
        w.keyframe_time.setValue(1)
        w.keyframe_angle.setValue(30)
        w.add_keyframe()
        track = w.project.data['extensions']['animation']['tracks'][1]
        self.assertEqual([k['time'] for k in track['keyframes']], [0, 1, 3])
        w.keyframe_angle.setValue(20)
        w.add_keyframe()                     # same time replaces the angle
        self.assertEqual(w.project.data['extensions']['animation']['tracks'][1]['keyframes'][1]['angle'], 20)
        middle = next(i for i in range(w.keyframes.count()) if w.keyframes.item(i).data(0x0100) == (1, 1))
        w.keyframes.setCurrentRow(middle)
        w.remove_keyframe()
        self.assertEqual(len(w.project.data['extensions']['animation']['tracks'][1]['keyframes']), 2)
        end = next(i for i in range(w.keyframes.count()) if w.keyframes.item(i).data(0x0100) == (1, 1))
        w.keyframes.setCurrentRow(end)
        w.remove_keyframe()                  # an end keyframe of an extra hinge removes that hinge
        self.assertEqual(len(w.project.data['extensions']['animation']['tracks']), 1)
        first_end = next(i for i in range(w.keyframes.count()) if w.keyframes.item(i).data(0x0100) == (0, 0))
        w.keyframes.setCurrentRow(first_end)
        w.remove_keyframe()                  # refused: the first hinge keeps its ends
        self.assertEqual(len(w.project.data['extensions']['animation']['tracks'][0]['keyframes']), 3)
        validate_project(w.project.data)

    def test_removing_a_hinge_keeps_the_animation_valid(self):
        w = self.window
        joints = w.project.data['robot']['joints']
        w.joints.setCurrentRow(next(i for i, j in enumerate(joints) if j['id'] == 'elbow'))
        w.remove_joint()                     # an extra hinge: only its track goes
        animation = w.project.data['extensions']['animation']
        self.assertEqual([t['jointId'] for t in animation['tracks']], [animation['jointId']])
        self.assertFalse(any(j['id'] == 'elbow' for j in w.project.data['robot']['joints']))
        validate_project(w.project.data)
        w.joints.setCurrentRow(0)
        w.remove_joint()                     # the first hinge: the animation goes
        self.assertNotIn('animation', w.project.data['extensions'])
        validate_project(w.project.data)


if __name__ == '__main__':
    unittest.main()
