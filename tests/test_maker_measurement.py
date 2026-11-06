import math
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from sparky.maker.measurement import clearance
from sparky.maker.project import MakerProject, ProjectError, new_project
from sparky.maker.geometry import GeometryEngine, kernel_available


class MeasurementTests(unittest.TestCase):
    def test_separation_touching_containment(self):
        a = [(-5, 5), (-5, 5), (0, 10)]
        b = [(8, 18), (9, 19), (0, 10)]
        result = clearance(a, b)
        self.assertEqual(result['gaps'], [3, 4, 0])
        self.assertEqual(result['distance'], 5)
        self.assertEqual(result['method'], 'bounding-box')
        self.assertEqual(result['status'], 'unknown')
        self.assertEqual(result['delta'], [13, 14, 0])
        self.assertAlmostEqual(result['centerDistance'], math.hypot(13, 14))
        self.assertEqual(clearance(b, a)['distance'], 5)
        self.assertEqual(clearance(a, [(5, 15), (-5, 5), (0, 10)])['distance'], 0)
        self.assertEqual(clearance(a, [(-1, 1), (-1, 1), (1, 2)])['distance'], 0)

    def test_rotated_geometry_rebuild_changes_clearance(self):
        project = MakerProject(new_project())
        first = project.add_sketch('rectangle')
        second = project.add_sketch('rectangle')
        project.change(lambda d: d['solids'][1].update(position=[100, 0, 0]))
        def measure():
            engine = GeometryEngine(project.data, use_kernel=False).build()
            return clearance(engine.meshes[first].bounds(), engine.meshes[second].bounds())
        before = measure()['distance']
        project.change(lambda d: d['solids'][1].update(rotation=[0, 0, 45]))
        self.assertNotEqual(measure()['distance'], before)
        project.undo()
        self.assertEqual(measure()['distance'], before)

    @staticmethod
    def pair(shape='rectangle', **dimensions):
        project = MakerProject(new_project())
        project.add_sketch(shape, **dimensions)
        project.add_sketch(shape, **dimensions)
        return project

    @staticmethod
    def measure(engine, reverse=False):
        first, second = [s['id'] for s in engine.project['solids']]
        if reverse:
            first, second = second, first
        return clearance(
            engine.meshes[first].bounds(), engine.meshes[second].bounds(),
            first_shape=engine.shapes[first].val() if engine.use_kernel else None,
            second_shape=engine.shapes[second].val() if engine.use_kernel else None)

    @unittest.skipUnless(kernel_available(), 'CAD kernel unavailable')
    def test_exact_diagonally_separated_boxes(self):
        project = self.pair(width=10, height=10, depth=10)
        project.change(lambda d: d['solids'][1].update(position=[13, 14, 0]))
        engine = GeometryEngine(project.data).build()
        result = self.measure(engine)
        self.assertEqual(result['method'], 'kernel')
        self.assertEqual(result['status'], 'separated')
        self.assertAlmostEqual(result['distance'], 5)
        self.assertEqual(result['gaps'], [3, 4, 0])
        self.assertAlmostEqual(self.measure(engine, reverse=True)['distance'], 5)

    @unittest.skipUnless(kernel_available(), 'CAD kernel unavailable')
    def test_exact_rotated_boxes_with_overlapping_bounds(self):
        project = self.pair(width=10, height=2, depth=10)
        def pose(d):
            d['solids'][0].update(position=[23, -17, 11], rotation=[0, 0, 45])
            d['solids'][1].update(position=[23 - 3 / math.sqrt(2), -17 + 3 / math.sqrt(2), 11],
                                  rotation=[0, 0, 45])
        project.change(pose)
        result = self.measure(GeometryEngine(project.data).build())
        self.assertAlmostEqual(result['distance'], 1)
        self.assertEqual(result['boxDistance'], 0)
        self.assertEqual(result['status'], 'separated')

    @unittest.skipUnless(kernel_available(), 'CAD kernel unavailable')
    def test_exact_cylinders_with_overlapping_bounds(self):
        project = self.pair('circle', radius=5, depth=10)
        project.change(lambda d: d['solids'][1].update(position=[8, 8, 0]))
        result = self.measure(GeometryEngine(project.data).build())
        self.assertAlmostEqual(result['distance'], math.hypot(8, 8) - 10, places=7)
        self.assertEqual(result['boxDistance'], 0)
        self.assertEqual(result['status'], 'separated')

    @unittest.skipUnless(kernel_available(), 'CAD kernel unavailable')
    def test_face_edge_and_vertex_contact_is_touching(self):
        project = self.pair(width=10, height=10, depth=10)
        for position in ([10, 0, 0], [10, 10, 0], [10, 10, 10]):
            with self.subTest(position=position):
                project.change(lambda d: d['solids'][1].update(position=position))
                result = self.measure(GeometryEngine(project.data).build())
                self.assertEqual(result['distance'], 0)
                self.assertEqual(result['status'], 'touching')

    @unittest.skipUnless(kernel_available(), 'CAD kernel unavailable')
    def test_overlap_and_coincident_solids_are_intersecting(self):
        project = self.pair(width=10, height=10, depth=10)
        for position in ([9, 0, 0], [0, 0, 0]):
            with self.subTest(position=position):
                project.change(lambda d: d['solids'][1].update(position=position))
                result = self.measure(GeometryEngine(project.data).build())
                self.assertEqual(result['distance'], 0)
                self.assertEqual(result['status'], 'intersecting')

    @unittest.skipUnless(kernel_available(), 'CAD kernel unavailable')
    def test_containment_has_zero_clearance_and_is_intersecting(self):
        project = MakerProject(new_project())
        project.add_sketch(width=10, height=10, depth=10)
        project.add_sketch(width=2, height=2, depth=2)
        project.change(lambda d: d['solids'][1].update(position=[0, 0, 4]))
        engine = GeometryEngine(project.data).build()
        for reverse in (False, True):
            result = self.measure(engine, reverse=reverse)
            self.assertEqual(result['distance'], 0)
            self.assertEqual(result['status'], 'intersecting')

    def test_kernel_unavailable_fallback_cannot_claim_contact(self):
        project = self.pair('circle', radius=5, depth=10)
        for position, expected in (([8, 8, 0], 0), ([13, 14, 0], 5)):
            with self.subTest(position=position):
                project.change(lambda d: d['solids'][1].update(position=position))
                with patch('sparky.maker.geometry.kernel_available', return_value=False):
                    engine = GeometryEngine(project.data).build()
                self.assertFalse(engine.use_kernel)
                result = self.measure(engine)
                self.assertEqual(result['method'], 'bounding-box')
                self.assertEqual(result['status'], 'unknown')
                self.assertAlmostEqual(result['distance'], expected)
                self.assertEqual(result['distance'], result['boxDistance'])

    @unittest.skipUnless(kernel_available(), 'CAD kernel unavailable')
    def test_kernel_failure_is_not_an_exact_result_or_silent_fallback(self):
        engine = GeometryEngine(self.pair().data).build()
        with patch('OCP.BRepExtrema.BRepExtrema_DistShapeShape') as extrema:
            extrema.return_value.IsDone.return_value = False
            with self.assertRaisesRegex(ProjectError, 'could not determine'):
                self.measure(engine)

    @unittest.skipUnless(kernel_available(), 'CAD kernel unavailable')
    def test_dialog_labels_exact_contact_and_kernel_unavailable_fallback(self):
        from sparky.maker.workspace import MakerWindow
        project = self.pair(width=10, height=10, depth=10)
        first, second = project.data['solids']
        window = SimpleNamespace(
            project=project, selected_part=lambda: first,
            boolean_other=SimpleNamespace(currentData=lambda: second['id']),
            guard=lambda action: action(), show_gap=lambda report: None)
        for x, expected in ((20, 'Parts are separated.'), (10, 'Parts touch'),
                            (9, 'Parts are intersecting')):
            with self.subTest(x=x):
                project.change(lambda d: d['solids'][1].update(position=[x, 0, 0]))
                text = MakerWindow.measure_clearance(window)
                self.assertIn('Closest-surface clearance:', text)
                self.assertIn(expected, text)
                self.assertIn('Mesh bounding-box diagnostics', text)
        with patch('sparky.maker.geometry.kernel_available', return_value=False):
            text = MakerWindow.measure_clearance(window)
        self.assertIn('Bounding-box fallback, CAD kernel unavailable.', text)
        self.assertIn('does not prove that surfaces touch', text)
        self.assertNotIn('Closest-surface clearance:', text)
