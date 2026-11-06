"""Real CAD: freeform outlines, revolve, fillet, chamfer, shell and drilled holes,
checked against exact formulas, with and without the Open Cascade kernel."""
import math
import os
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('SPARKY_USER_DIR', tempfile.mkdtemp(prefix='sparky-real-cad-'))

from sparky.maker.geometry import GeometryEngine, kernel_available
from sparky.maker.project import MakerProject, ProjectError, outline, validate_project
from sparky.maker.robotics import mass_properties

L_BRACKET = [[0, 0], [40, 0], [40, 10], [10, 10], [10, 30], [0, 30]]     # 600 mm²


def mesh_volume(mesh):
    return mass_properties([tuple(c / 1000 for c in v) for v in mesh.vertices], mesh.triangles, 1)[0] * 1e9


def box(project, width=40, height=30, depth=20):
    return project.add_sketch('rectangle', width=width, height=height, depth=depth)


class Outline(unittest.TestCase):
    def test_valid_outlines(self):
        outline(L_BRACKET)
        outline(L_BRACKET[::-1])                                 # clockwise is fine
        outline([[0, 0], [10, 0], [5, 8]])

    def test_invalid_outlines(self):
        for label, points in [
                ('crossing', [[0, 0], [10, 10], [10, 0], [0, 10]]),
                ('touching', [[0, 0], [20, 0], [20, 20], [10, 0], [0, 20]]),
                ('folding back', [[0, 0], [10, 0], [5, 0], [5, 10]]),
                ('repeated point', [[0, 0], [10, 0], [10, 0], [0, 10]]),
                ('no area', [[0, 0], [10, 0], [20, 0]]),
                ('too few', [[0, 0], [1, 1]]),
                ('not numbers', [[0, 0], [10, 0], ['5', 5]]),
                ('too many', [[math.cos(i / 40), math.sin(i / 40)] for i in range(201)])]:
            with self.assertRaises(ProjectError, msg=label):
                outline(points)

    def test_extruded_outline_volume_both_ways(self):
        project = MakerProject()
        solid = project.add_profile(L_BRACKET, depth=8)
        flipped = project.add_profile(L_BRACKET[::-1], depth=8)
        engines = [False] + ([True] if kernel_available() else [])
        for kernel in engines:
            g = GeometryEngine(project.data, use_kernel=kernel).build()
            for sid in (solid, flipped):
                self.assertAlmostEqual(g.volume(sid), 4800, delta=1e-6)
                self.assertAlmostEqual(mesh_volume(g.meshes[sid]), 4800, delta=1e-3)

    def test_outline_on_every_plane(self):
        project = MakerProject()
        for plane in ('XY', 'XZ', 'YZ'):
            project.add_profile(L_BRACKET, plane=plane, depth=8)
        g = GeometryEngine(project.data, use_kernel=False).build()
        spans = sorted(tuple(round(b - a, 6) for a, b in m.bounds()) for m in g.meshes.values())
        self.assertEqual(spans, sorted([(40, 30, 8), (40, 8, 30), (8, 40, 30)]))


class Revolve(unittest.TestCase):
    def cases(self):
        # (points, axis, angle, Pappus volume)
        ring = [[10, 0], [20, 0], [20, 30], [10, 30]]                 # area 300, centroid u = 15
        under = [[0, -10], [30, -10], [30, -20], [0, -20]]            # area 300, centroid v = -15
        return [(ring, 'Y', 90, 300 * 15 * math.pi / 2), (ring, 'Y', 360, 300 * 15 * 2 * math.pi),
                ([[-x, y] for x, y in ring], 'Y', 120, 300 * 15 * math.radians(120)),
                (under, 'X', 90, 300 * 15 * math.pi / 2), (under, 'X', 360, 300 * 15 * 2 * math.pi)]

    def test_volumes_and_orientation_match_the_kernel(self):
        for points, axis, angle, want in self.cases():
            project = MakerProject()
            sid = project.add_profile(points, revolve={'angle': angle, 'axis': axis})
            basic = GeometryEngine(project.data, use_kernel=False).build()
            self.assertAlmostEqual(basic.volume(sid), want, delta=want * 1e-12)
            self.assertAlmostEqual(mesh_volume(basic.meshes[sid]), want, delta=want * 0.01)   # 48 facets per turn
            if kernel_available():
                exact = GeometryEngine(project.data, use_kernel=True).build()
                self.assertAlmostEqual(exact.volume(sid), want, delta=want * 1e-6)
                for (a, b), (c, d) in zip(basic.meshes[sid].bounds(), exact.meshes[sid].bounds()):
                    self.assertAlmostEqual(a, c, delta=0.6)
                    self.assertAlmostEqual(b, d, delta=0.6)

    def test_revolve_must_not_cross_its_axis(self):
        project = MakerProject()
        with self.assertRaises(ProjectError):
            project.add_profile([[-5, 0], [5, 0], [5, 10], [-5, 10]], revolve={'angle': 360, 'axis': 'Y'})
        with self.assertRaises(ProjectError):
            project.add_profile([[0, 0], [0, 10], [0, 20]], revolve={'angle': 360, 'axis': 'Y'})
        sid = project.add_profile([[0, 0], [10, 0], [10, 20], [0, 20]], revolve={'angle': 360, 'axis': 'Y'})
        if kernel_available():   # touching the axis is a solid cylinder
            self.assertAlmostEqual(GeometryEngine(project.data).build().volume(sid), math.pi * 100 * 20, delta=1e-6)

    def test_revolved_circle_is_a_torus(self):
        project = MakerProject()
        sid = project.add_sketch('circle', radius=5, depth=1)
        project.change(lambda d: (next(s for s in d['sketches'] if s['entities'][0]['type'] == 'circle')['entities'][0].update(x=20),
                                  next(s for s in d['solids'] if s['id'] == sid).update(operation='revolve', angle=360, axis='Y'),
                                  next(s for s in d['solids'] if s['id'] == sid).pop('depth')))
        want = math.pi * 25 * 2 * math.pi * 20
        self.assertAlmostEqual(GeometryEngine(project.data, use_kernel=False).build().volume(sid), want, delta=1e-6)
        if kernel_available():
            self.assertAlmostEqual(GeometryEngine(project.data).build().volume(sid), want, delta=want * 1e-6)


@unittest.skipUnless(kernel_available(), 'CAD kernel not installed')
class Features(unittest.TestCase):
    def build(self, project, sid):
        return GeometryEngine(project.data).build().volume(sid)

    def test_exact_feature_volumes(self):
        r, t, h = 5, 2, 20
        for operation, params, want in [
                ('fillet', {'radius': r, 'edges': 'vertical'}, 40 * 30 * h - 4 * (1 - math.pi / 4) * r * r * h),
                ('chamfer', {'radius': r, 'edges': 'vertical'}, 40 * 30 * h - 4 * r * r / 2 * h),
                ('shell', {'thickness': t, 'openFace': 'top'}, 40 * 30 * h - (40 - 2 * t) * (30 - 2 * t) * (h - t)),
                ('shell', {'thickness': t, 'openFace': 'bottom'}, 40 * 30 * h - (40 - 2 * t) * (30 - 2 * t) * (h - t))]:
            project = MakerProject()
            base = box(project)
            sid = project.add_feature(operation, base, **params)
            self.assertAlmostEqual(self.build(project, sid), want, delta=want * 1e-6, msg=operation)
            visible = [m.solid_id for m in GeometryEngine(project.data).build().visible_meshes()]
            self.assertEqual(visible, [sid])           # the original stays as hidden history

    def test_rounding_every_edge_and_the_top(self):
        project = MakerProject()
        base = box(project)
        everything = project.add_feature('fillet', base, radius=3, edges='all')
        top = project.add_feature('chamfer', base, radius=3, edges='top')
        g = GeometryEngine(project.data).build()
        self.assertLess(g.volume(everything), 24000)
        self.assertLess(g.volume(top), 24000)
        self.assertGreater(g.volume(top), g.volume(everything))

    def test_impossible_feature_is_refused_without_damage(self):
        from PyQt6.QtWidgets import QApplication
        from sparky.maker.workspace import MakerWindow
        app = QApplication.instance() or QApplication([])
        window = MakerWindow()
        window.project = MakerProject()
        base = box(window.project)
        window.refresh(True)
        before = window.project.data
        self.assertIsNone(window.add_feature('fillet', base, radius=50, edges='all'))
        self.assertEqual(window.project.data, before)
        window.project.saved_revision = window.project.data['revision']
        window.timer.stop(); window.animation_timer.stop(); window.close()
        app.processEvents()

    def test_fallback_refuses_features(self):
        project = MakerProject()
        project.add_feature('shell', box(project), thickness=2, openFace='top')
        with self.assertRaises(ProjectError):
            GeometryEngine(project.data, use_kernel=False).build()

    def test_feature_validation(self):
        project = MakerProject()
        base = box(project)
        for bad in [{'radius': 0, 'edges': 'all'}, {'radius': 2, 'edges': 'sideways'}, {'radius': 2}]:
            with self.assertRaises(ProjectError, msg=bad):
                project.add_feature('fillet', base, **bad)
        with self.assertRaises(ProjectError):
            project.add_feature('shell', base, thickness=2, openFace='front')
        data = project.data
        data['solids'].append({'id': 'later', 'name': 'x', 'operation': 'fillet', 'operands': ['missing'],
                               'radius': 1, 'edges': 'all', 'position': [0, 0, 0], 'rotation': [0, 0, 0], 'color': '#336699'})
        with self.assertRaises(ProjectError):
            validate_project(data)


@unittest.skipUnless(kernel_available(), 'CAD kernel not installed')
class DesignPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from sparky.maker.workspace import MakerWindow
        self.window = MakerWindow()
        self.window.project = MakerProject()
        self.base = box(self.window.project)
        self.window.refresh(True)

    def tearDown(self):
        self.window.project.saved_revision = self.window.project.data['revision']
        self.window.timer.stop(); self.window.animation_timer.stop(); self.window.close()

    def volume(self, sid):
        return GeometryEngine(self.window.project.data).build().volume(sid)

    def test_drill_through_and_blind_holes(self):
        through = self.window.drill_hole(self.base, 0, 0, 10, 0)
        self.assertAlmostEqual(self.volume(through), 24000 - math.pi * 25 * 20, delta=1e-3)
        blind = self.window.drill_hole(through, 12, 8, 4, 5)
        self.assertAlmostEqual(self.volume(blind), 24000 - math.pi * 25 * 20 - math.pi * 4 * 5, delta=1e-3)
        self.assertEqual(self.window.selected_part()['id'], blind)

    def test_outline_and_features_from_the_page(self):
        sid = self.window.add_outline(L_BRACKET, 'XY', 8)
        self.assertAlmostEqual(self.volume(sid), 4800, delta=1e-6)
        rounded = self.window.add_feature('fillet', sid, radius=1, edges='vertical')
        self.assertLess(self.volume(rounded), 4800)
        self.assertIn('Rounded', self.window.selected_part()['name'])

    def test_sketch_dialog(self):
        from sparky.maker.sketcher import SketchEditor, format_points, parse_points
        from sparky.maker.workspace import number_box
        self.assertEqual(parse_points('0, 0\n40,0; 40 10'), [[0, 0], [40, 0], [40, 10]])
        with self.assertRaises(ProjectError):
            parse_points('1, 2, 3')
        dialog = SketchEditor(number_box=number_box)
        for x, y in L_BRACKET[:2]:
            dialog.add_point(x, y)
        self.assertIn('three', dialog.problem())
        dialog.text.setPlainText(format_points(L_BRACKET))
        self.assertIsNone(dialog.problem())
        dialog.mode.setCurrentIndex(1)                      # revolve around Y: the L touches the axis, fine
        self.assertIsNone(dialog.problem())
        dialog.text.setPlainText(format_points([[x - 20, y] for x, y in L_BRACKET]))
        self.assertIn('one side', dialog.problem())
        dialog.undo_point()
        self.assertEqual(len(dialog.points()), 5)


if __name__ == '__main__':
    unittest.main()
