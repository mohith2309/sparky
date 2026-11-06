"""Patterns (copies in a row or around an axis) and mirrors, checked against exact volumes
and bounds in the shared fixture, plus validation and the Design page dialog."""
import json
import math
import os
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest import mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('SPARKY_USER_DIR', tempfile.mkdtemp(prefix='sparky-patterns-'))

from sparky.maker.geometry import GeometryEngine, kernel_available, pattern_step
from sparky.maker.project import MakerProject, ProjectError, validate_project

FIXTURES = Path(__file__).parent / 'fixtures'


def fixture():
    return json.loads((FIXTURES / 'patterns.sparkmaker').read_text()), json.loads((FIXTURES / 'patterns.expected.json').read_text())


class Validation(unittest.TestCase):
    def setUp(self):
        self.data, self.expected = fixture()
        self.row = next(s for s in self.data['solids'] if s['id'] == self.expected['rowGap']['solidId'])
        self.arc = next(s for s in self.data['solids'] if s['id'] == self.expected['arcX']['solidId'])
        self.mirror = next(s for s in self.data['solids'] if s['id'] == self.expected['mirror']['solidId'])

    def refused(self, solid, **change):
        data = deepcopy(self.data)
        target = next(s for s in data['solids'] if s['id'] == solid['id'])
        for key, value in change.items():
            if value is None:
                target.pop(key)
            else:
                target[key] = value
        with self.assertRaises(ProjectError, msg=change):
            validate_project(data)

    def test_fixture_is_valid(self):
        validate_project(self.data)

    def test_bad_patterns_and_mirrors(self):
        for count in (1, 33, 4.0, True, '4', None):
            self.refused(self.row, count=count)
        for offset in ([0, 0, 0], [1, 2], [1, 2, float('nan')], 'x', None):
            self.refused(self.row, offset=offset)
        self.refused(self.row, pattern='grid')
        self.refused(self.row, pattern=None)
        self.refused(self.row, operands=[self.row['operands'][0], self.arc['operands'][0]])
        self.refused(self.row, operands=[self.row['id']])                 # not an earlier part
        self.refused(self.row, operands=['missing'])
        for angle in (0, 361, None):
            self.refused(self.arc, angle=angle)
        for axis in ('W', 'x', None):
            self.refused(self.arc, axis=axis)
        for plane in ('XX', 'yz', None):
            self.refused(self.mirror, plane=plane)

    def test_step_between_circular_copies(self):
        self.assertEqual(pattern_step({'count': 6, 'angle': 360}), 60)
        self.assertEqual(pattern_step({'count': 3, 'angle': 90}), 45)
        self.assertEqual(pattern_step({'count': 2, 'angle': 90}), 90)

    def test_schema_lists_the_new_operations(self):
        schema = json.loads((Path(__file__).parents[1] / 'sparky/maker/schema.json').read_text())
        solid = schema['properties']['solids']['items']['properties']
        self.assertTrue({'pattern', 'mirror'} <= set(solid['operation']['enum']))
        self.assertEqual(solid['plane']['enum'], ['XY', 'XZ', 'YZ'])
        self.assertEqual((solid['count']['minimum'], solid['count']['maximum']), (2, 32))

    def test_without_the_engine_patterns_are_refused(self):
        with self.assertRaisesRegex(ProjectError, 'patterns, mirrors'):
            GeometryEngine(self.data, use_kernel=False).build()


@unittest.skipUnless(kernel_available(), 'Open Cascade CAD kernel not installed in this runtime')
class Kernel(unittest.TestCase):
    def test_exact_volumes_and_bounds(self):
        data, expected = fixture()
        engine = GeometryEngine(data).build()
        for key, want in expected.items():
            with self.subTest(key):
                self.assertAlmostEqual(engine.volume(want['solidId']), want['volumeMm3'], delta=1e-6 * want['volumeMm3'])
                box = engine.shapes[want['solidId']].val().BoundingBox()
                got = [[box.xmin, box.xmax], [box.ymin, box.ymax], [box.zmin, box.zmax]]
                for axis in range(3):
                    for end in range(2):
                        self.assertAlmostEqual(got[axis][end], want['bounds'][axis][end], delta=0.01)
        # overlapping copies merge instead of counting twice, and originals stay as hidden history
        self.assertEqual(expected['rowOverlap']['volumeMm3'], 2000)
        self.assertEqual(expected['arcX']['volumeMm3'], 90 * math.pi)
        self.assertEqual(len(engine.visible_meshes()), len(expected))

    def test_pattern_of_a_feature_and_export(self):
        project = MakerProject()
        base = project.add_sketch('rectangle', width=10, height=10, depth=10)
        hollow = project.add_feature('shell', base, thickness=1, openFace='top')
        row = project.add_feature('pattern', hollow, pattern='linear', count=3, offset=[0, 12, 0])
        engine = GeometryEngine(project.data).build()
        self.assertAlmostEqual(engine.volume(row), 3 * engine.volume(hollow), delta=1e-6)
        with tempfile.TemporaryDirectory() as folder:
            for suffix in ('stl', 'step'):
                path = Path(folder) / f'row.{suffix}'
                engine.export(row, path)
                self.assertGreater(path.stat().st_size, 1000)


@unittest.skipUnless(kernel_available(), 'Open Cascade CAD kernel not installed in this runtime')
class DesignPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from sparky.maker.workspace import MakerWindow
        self.window = MakerWindow()
        self.window.project = MakerProject()
        self.base = self.window.project.add_sketch('rectangle', width=10, height=10, depth=10)
        self.window.refresh(True)
        self.window.select_part_id(self.base)

    def tearDown(self):
        self.window.project.saved_revision = self.window.project.data['revision']
        self.window.timer.stop(); self.window.animation_timer.stop(); self.window.close()

    def test_row_pattern_from_the_panel(self):
        w = self.window
        w.start_feature('pattern')
        self.assertTrue(w.command['fields']['offset'].isVisibleTo(w.command_host))
        self.assertFalse(w.command['fields']['angle'].isVisibleTo(w.command_host))
        sid = w.accept_command()
        solid = w.selected_part()
        self.assertEqual((solid['id'], solid['pattern'], solid['count'], solid['offset']), (sid, 'linear', 4, [15.0, 0, 0]))
        self.assertIn('Patterned', solid['name'])
        self.assertAlmostEqual(GeometryEngine(w.project.data).build().volume(sid), 4000, delta=1e-6)

    def test_circular_pattern_and_mirror_from_the_panel(self):
        w = self.window
        w.project.change(lambda d: next(s for s in d['solids'] if s['id'] == self.base).update(position=[20, 0, 0]))
        w.refresh(True); w.select_part_id(self.base)
        w.start_feature('pattern')
        w.command['fields']['pattern'].setCurrentIndex(1)
        sid = w.accept_command()
        solid = w.selected_part()
        self.assertEqual((solid['pattern'], solid['axis'], solid['angle'], solid['count']), ('circular', 'Z', 360, 4))
        w.start_feature('mirror')
        w.command['fields']['plane'].setCurrentIndex(1)
        mirrored = w.accept_command()
        self.assertEqual(w.selected_part()['plane'], 'XZ')
        engine = GeometryEngine(w.project.data).build()
        self.assertAlmostEqual(engine.volume(sid), 4000, delta=1e-6)
        self.assertAlmostEqual(engine.volume(mirrored), 4000, delta=1e-6)
        labels = [w.parts.item(i).text() for i in range(w.parts.count())]
        self.assertTrue(any('patterned · history' in label for label in labels))
        self.assertTrue(any(label.endswith('mirrored') for label in labels))


if __name__ == '__main__':
    unittest.main()
