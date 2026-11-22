"""The 4.0 workflow and engineering tools: the path, Spark's advice, arcs, sketch rules,
picked edges, imports, live editing and the build sheet."""
import json
import math
import os
import struct
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('SPARKY_USER_DIR', tempfile.mkdtemp(prefix='sparky-workflow-'))
os.environ['SPARKY_SETTINGS_FILE'] = os.path.join(tempfile.mkdtemp(prefix='sparky-settings-'), 's.ini')

from sparky.maker.constraints import check, residual, solve
from sparky.maker.courses import component, obstacle_rover, smart_barrier
from sparky.maker.geometry import GeometryEngine, kernel_available
from sparky.maker.importer import read_part, read_stl
from sparky.maker.project import MakerProject, ProjectError, new_project, outline, outline_area, validate_project
from sparky.maker.workflow import build_sheet, kind_of, next_step, path_of, sheet_html, stages, test_report

FIXTURES = Path(__file__).parent / 'fixtures'


def states(data, **session):
    return {s['id']: s['state'] for s in stages(data, **session)}


class Path_(unittest.TestCase):
    def test_blank_project_starts_with_the_plan(self):
        data = new_project()
        self.assertIsNone(kind_of(data))
        self.assertEqual(next_step(data)['stage'], 'plan')

    def test_plan_shapes_the_path(self):
        data = new_project()
        data['extensions']['plan'] = {'kind': 'part', 'goal': 'A hook', 'goals': []}
        self.assertEqual(path_of(data), ('plan', 'design', 'make'))
        found = states(data)
        self.assertEqual((found['plan'], found['wire'], found['code']), ('done', 'skip', 'skip'))
        self.assertEqual(path_of(smart_barrier().data), ('plan', 'design', 'wire', 'code', 'move', 'test', 'make'))
        unplanned = new_project()
        self.assertEqual(len(path_of(unplanned)), 7)
        self.assertEqual(next_step(data)['focus'], 'tool-box')

    def test_starters_are_truthful(self):
        found = states(smart_barrier().data)
        self.assertEqual([found[k] for k in ('plan', 'design', 'wire', 'code', 'move')], ['done'] * 5)
        self.assertEqual(found['test'], 'active')
        self.assertEqual(next_step(smart_barrier().data)['focus'], 'run-tests')
        self.assertEqual(states(obstacle_rover().data)['move'], 'skip')

    def test_a_wiring_fault_is_a_problem_and_the_next_step(self):
        project = smart_barrier()
        project.change(lambda d: d['circuit']['wires'].pop(2))
        data = project.data
        self.assertIn(states(data)['wire'], ('active', 'problem'))
        self.assertEqual(next_step(data)['stage'], 'wire')

    def test_broken_code_is_reported(self):
        project = smart_barrier()
        project.change(lambda d: d['code'].update(source='wobble D9\n'))
        self.assertEqual(states(project.data)['code'], 'problem')
        self.assertEqual(next_step(project.data)['stage'], 'code')
        self.assertTrue(any(r['id'] == 'code' and r['state'] == 'fail' for r in test_report(project.data)))

    def test_plan_validation(self):
        for plan in ({'kind': 'spaceship'}, {'kind': 'part', 'extra': 1}, {'kind': 'part', 'goal': 'x' * 301},
                     {'kind': 'part', 'goals': [{'id': 'a', 'text': ''}]},
                     {'kind': 'part', 'goals': [{'id': 'a', 'text': 'x'}, {'id': 'a', 'text': 'y'}]}):
            data = new_project()
            data['extensions']['plan'] = plan
            with self.assertRaises(ProjectError, msg=plan):
                validate_project(data)

    def test_build_sheet_counts_parts_and_escapes_everything(self):
        project = smart_barrier()
        project.change(lambda d: d.update(name='<script>alert(1)</script>'))
        sheet = build_sheet(project.data, GeometryEngine(project.data).build())
        self.assertIn({'item': 'Resistor 220 Ω', 'count': 1}, sheet['shopping'])
        self.assertEqual(sheet['printed'][0]['size'], [40, 40, 35])
        self.assertEqual(sheet['wires'], 9)
        self.assertTrue(any(p['pin'] == 'D9' for p in sheet['pins']))
        html = sheet_html(sheet)
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)


class Arcs(unittest.TestCase):
    SLOT = [[0, 0], [40, 0], [40, 20], [0, 20]]

    def test_area_and_volume_are_exact(self):
        self.assertAlmostEqual(outline_area(self.SLOT, [0, 1, 0, 1]), 800 + math.pi * 100)
        self.assertAlmostEqual(outline_area(self.SLOT, [0, -1, 0, -1]), 800 - math.pi * 100)
        project = MakerProject()
        sid = project.add_profile(self.SLOT, depth=10, bulges=[0, 1, 0, 1])
        basic = GeometryEngine(project.data, use_kernel=False).build()
        self.assertAlmostEqual(basic.volume(sid), 11141.592653589794, places=6)
        self.assertEqual(basic.meshes[sid].bounds()[0], (-10, 50))
        if kernel_available():
            self.assertAlmostEqual(GeometryEngine(project.data).build().volume(sid), 11141.592653589794, places=6)

    def test_invalid_arcs(self):
        with self.assertRaises(ProjectError):
            outline(self.SLOT, [0, 1])
        with self.assertRaises(ProjectError):
            outline(self.SLOT, [0, 9, 0, 0])
        with self.assertRaises(ProjectError):      # two arcs big enough to run into each other
            outline([[0, 0], [10, 0], [10, 2], [0, 2]], [3, 0, 0, 0] and [0, -3, 0, -3])


class Rules(unittest.TestCase):
    CORNERS = [[0, 0], [40, 1], [42, 31], [-1, 30]]

    def test_solver_makes_a_rectangle(self):
        rules = [{'kind': 'horizontal', 'edge': 0}, {'kind': 'vertical', 'edge': 1}, {'kind': 'perpendicular', 'edge': 2, 'other': 1},
                 {'kind': 'vertical', 'edge': 3}, {'kind': 'length', 'edge': 0, 'value': 50}]
        solved = solve(self.CORNERS, rules)
        for rule in rules:
            check(solved, rule)
        self.assertAlmostEqual(solved[1][0] - solved[0][0], 50, places=6)

    def test_pinned_corner_stays_and_equal_and_parallel_hold(self):
        rules = [{'kind': 'equal', 'edge': 0, 'other': 2}, {'kind': 'parallel', 'edge': 0, 'other': 2}]
        solved = solve(self.CORNERS, rules, {1})
        self.assertEqual(solved[1], self.CORNERS[1])
        for rule in rules:
            self.assertLessEqual(abs(residual(solved, rule)), 1e-6)

    def test_impossible_rules_are_refused(self):
        self.assertIsNone(solve(self.CORNERS, [{'kind': 'horizontal', 'edge': 0}, {'kind': 'vertical', 'edge': 0}]))

    def test_saved_rules_must_hold(self):
        project = MakerProject()
        square = [[0, 0], [10, 0], [10, 10], [0, 10]]
        project.add_profile(square, rules=[{'kind': 'horizontal', 'edge': 0}])

        def bend(d):
            d['sketches'][0]['entities'][0]['points'][1] = [10, 3]
        with self.assertRaises(ProjectError):
            project.change(bend)


class CurvesAndAngles(unittest.TestCase):
    def test_angle_rule(self):
        corners = [[0, 0], [40, 0], [30, 30], [0, 25]]
        rule = {'kind': 'angle', 'edge': 0, 'other': 1, 'value': 120}
        solved = solve(corners, [{'kind': 'horizontal', 'edge': 0}, rule])
        check(solved, rule)
        (ax, ay), (bx, by), (cx, cy) = solved[:3]
        turn = math.degrees(math.atan2(cy - by, cx - bx) - math.atan2(by - ay, bx - ax))
        self.assertAlmostEqual(abs(turn), 120, places=4)
        with self.assertRaises(ValueError):
            check(solved, dict(rule, value=180))

    def test_smooth_outline_matches_on_every_engine(self):
        project = MakerProject()
        sid = project.add_profile([[0, 0], [40, 0], [40, 30], [0, 30]], depth=5, smooth=True)
        basic = GeometryEngine(project.data, use_kernel=False).build()
        self.assertGreater(basic.volume(sid), 40 * 30 * 5)      # the curve bulges past the corners' box sides
        if kernel_available():
            self.assertAlmostEqual(GeometryEngine(project.data).build().volume(sid), basic.volume(sid), places=4)

    def test_smooth_rules(self):
        data = MakerProject().data
        project = MakerProject()
        project.add_profile([[0, 0], [10, 0], [10, 10]], smooth=True)
        bad = deepcopy(project.data)
        bad['sketches'][0]['entities'][0]['bulges'] = [0, 0, 1]
        with self.assertRaises(ProjectError):
            validate_project(bad)
        bad = deepcopy(project.data)
        bad['sketches'][0]['entities'][0]['smooth'] = 1
        with self.assertRaises(ProjectError):
            validate_project(bad)


class Imports(unittest.TestCase):
    def tetra(self):
        p = [(0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10)]
        faces = [(0, 2, 1), (0, 1, 3), (1, 2, 3), (2, 0, 3)]
        raw = b'\0' * 80 + struct.pack('<I', 4)
        for f in faces:
            raw += struct.pack('<12fH', 0, 0, 0, *[c for i in f for c in p[i]], 0)
        return raw

    def test_binary_and_text_stl(self):
        mesh = read_stl(self.tetra())
        self.assertEqual((len(mesh['vertices']), len(mesh['triangles'])), (12, 12))
        text = 'solid t\n' + ''.join(f'facet normal 0 0 1\nouter loop\nvertex {a}\nvertex {b}\nvertex {c}\nendloop\nendfacet\n'
                                     for a, b, c in [('0 0 0', '1 0 0', '0 1 0')]) + 'endsolid t\n'
        self.assertEqual(len(read_stl(text.encode())['triangles']), 3)

    def test_bad_files_are_refused(self):
        for raw in (b'', b'not a mesh at all' * 10, b'\0' * 80 + struct.pack('<I', 10 ** 6) + b'\0' * (50 * 10 ** 6),
                    b'\0' * 80 + struct.pack('<I', 1) + struct.pack('<12fH', 0, 0, 0, float('nan'), 0, 0, 1, 0, 0, 0, 1, 0, 0)):
            with self.assertRaises(ProjectError):
                read_stl(raw)

    def test_imported_mesh_places_measures_and_refuses_cutting(self):
        project = MakerProject()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'tetra.stl'
            path.write_bytes(self.tetra())
            part = project.add_import(read_part(path))
        project.change(lambda d: d['solids'][0].update(position=[5, 0, 0]))
        engine = GeometryEngine(project.data).build()
        self.assertAlmostEqual(engine.volume(part), 1000 / 6, places=3)
        self.assertEqual(engine.meshes[part].bounds()[0], (5, 15))
        if kernel_available():
            project.add_feature('mirror', part, plane='YZ')
            with self.assertRaisesRegex(ProjectError, 'Import a STEP file'):
                GeometryEngine(project.data).build()

    def test_mesh_bounds(self):
        base = {'id': 'a', 'name': 'a', 'operation': 'import', 'source': 'a.stl', 'position': [0, 0, 0], 'rotation': [0, 0, 0], 'color': '#112233'}
        for mesh in ({'vertices': [0, 0], 'triangles': [0, 0, 0]}, {'vertices': [0, 0, 0], 'triangles': [0, 1, 2]},
                     {'vertices': [1e9, 0, 0], 'triangles': [0, 0, 0]}):
            data = new_project()
            data['solids'].append(dict(base, mesh=mesh))
            with self.assertRaises(ProjectError):
                validate_project(data)

    @unittest.skipUnless(kernel_available(), 'CAD kernel unavailable')
    def test_step_round_trip_stays_exact(self):
        project = MakerProject()
        sid = project.add_sketch('rectangle', width=20, height=10, depth=5)
        engine = GeometryEngine(project.data).build()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'block.step'
            engine.export(sid, path)
            fresh = MakerProject()
            part = fresh.add_import(read_part(path))
        rounded = fresh.add_feature('fillet', part, radius=1, edges='vertical')
        built = GeometryEngine(fresh.data).build()
        self.assertAlmostEqual(built.volume(part), 1000, places=4)
        self.assertLess(built.volume(rounded), 1000)


@unittest.skipUnless(kernel_available(), 'CAD kernel unavailable')
class PickedEdges(unittest.TestCase):
    def test_only_the_picked_edge_is_rounded_and_a_stale_pick_is_explained(self):
        project = MakerProject()
        base = project.add_sketch('rectangle', width=20, height=20, depth=10)
        engine = GeometryEngine(project.data).build()
        upright = next(m for m, line in engine.edge_lines(base) if abs(line[0][2] - line[-1][2]) > 5)
        one = project.add_feature('chamfer', base, radius=2, edges={'near': [list(upright)]})
        built = GeometryEngine(project.data).build()
        self.assertAlmostEqual(built.volume(one), 4000 - 2 * 10, places=4)      # one 2 × 2 corner triangle, 10 tall
        project.change(lambda d: d['solids'][-1].update(edges={'near': [[99, 99, 99]]}))
        with self.assertRaisesRegex(ProjectError, 'pick the edges again'):
            GeometryEngine(project.data).build()


class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from sparky.maker.workspace import MakerWindow
        self.w = MakerWindow()
        self.w.confirm_replace = lambda: True

    def tearDown(self):
        self.w.project.saved_revision = self.w.project.data['revision']
        self.w.timer.stop(); self.w.animation_timer.stop(); self.w.close()

    def load(self, project):
        self.w.project = project
        self.w.reset_session()
        self.w.refresh(True)

    def test_path_is_the_navigation(self):
        w = self.w
        self.load(smart_barrier())
        w.path.buttons['wire'].click()
        self.assertEqual(w.current_page(), 'Wire')
        self.assertTrue(w.path.buttons['wire'].isChecked())
        w.go('Start')
        self.assertFalse(any(b.isChecked() for b in w.path.buttons.values()))
        w.go('Animate')
        self.assertEqual(w.current_page(), 'Move')

    def test_new_project_goes_to_the_plan_and_the_plan_changes_the_path(self):
        w = self.w
        w.new()
        self.assertEqual(w.current_page(), 'Plan')
        w.plan_tiles['gadget'].click()
        w.plan_goal.setText('A night light')
        w.save_goal()
        self.assertEqual(w.project.data['extensions']['plan']['goal'], 'A night light')
        self.assertEqual(w.path.buttons['design'].state, 'skip')
        w.start_building()
        self.assertEqual(w.current_page(), 'Wire')

    def test_coach_action_goes_where_it_says(self):
        w = self.w
        self.load(smart_barrier())
        w.go('Wire')
        self.assertIn('Run all tests', w.spark_guide.text())
        w.coach_action.click()
        self.assertEqual(w.current_page(), 'Test')

    def test_goals_tick_from_the_report(self):
        w = self.w
        self.load(smart_barrier())
        row = next(i for i in range(w.report.count()) if 'goalId' in w.report.item(i).data(256))
        w.open_report_row(w.report.item(row))
        self.assertTrue(w.project.data['extensions']['plan']['goals'][0]['done'])

    def test_live_edit_applies_and_a_bad_number_cannot_break_the_model(self):
        w = self.w
        project = MakerProject()
        base = project.add_sketch('rectangle', width=20, height=20, depth=10)
        self.load(project)
        w.select_part_id(base)
        w.dimensions['width'].setValue(30)
        self.assertEqual(project.data['sketches'][0]['entities'][0]['width'], 30)
        if kernel_available():
            rounded = w.add_feature('fillet', base, radius=5, edges='vertical')
            w.select_part_id(base)
            w.dimensions['width'].setValue(4)            # too thin for a 5 mm radius
            self.assertEqual(project.data['sketches'][0]['entities'][0]['width'], 30)
            self.assertTrue(w.status.text())
            w.select_part_id(rounded)
            w.feature_fields['radius'].setValue(3)
            self.assertEqual(next(s for s in project.data['solids'] if s['id'] == rounded)['radius'], 3)

    def test_delete_cascades_and_undo_restores_and_duplicate_clones_history(self):
        w = self.w
        self.load(smart_barrier())
        w.select_part_id(w.project.data['solids'][1]['id'])
        w.duplicate_part()
        self.assertEqual(len(w.project.data['solids']), 3)
        self.assertEqual(len(w.project.data['sketches']), 3)
        w.undo()
        w.select_part_id(w.project.data['solids'][0]['id'])
        w.delete_part()
        self.assertEqual(len(w.project.data['solids']), 1)
        self.assertEqual(w.project.data['robot']['joints'], [])
        validate_project(w.project.data)
        w.undo()
        self.assertEqual(len(w.project.data['robot']['joints']), 1)

    @unittest.skipUnless(kernel_available(), 'CAD kernel unavailable')
    def test_commands_preview_without_touching_the_project(self):
        w = self.w
        project = MakerProject()
        base = project.add_sketch('rectangle', width=20, height=20, depth=10)
        self.load(project)
        w.select_part_id(base)
        before = deepcopy(project.data)
        w.start_feature('hole')
        self.assertIn('Volume after', w.command_note.text())
        self.assertEqual(project.data, before)
        w.cancel_command()
        self.assertEqual(project.data, before)
        w.start_feature('hole')
        hole = w.accept_command()
        self.assertEqual(w.selected_part()['id'], hole)

    @unittest.skipUnless(kernel_available(), 'CAD kernel unavailable')
    def test_pick_edges_in_the_command(self):
        w = self.w
        project = MakerProject()
        base = project.add_sketch('rectangle', width=20, height=20, depth=10)
        self.load(project)
        w.select_part_id(base)
        w.start_feature('chamfer')
        w.command['fields']['choice'].setCurrentIndex(w.command['fields']['choice'].findData('pick'))
        self.assertGreater(len(w.viewport.pick_lines), 8)
        w.preview_command()
        self.assertIn('Click the edges', w.command_note.text())
        w.viewport.picked = {0}
        w.preview_command()
        self.assertTrue(w.accept_command())
        self.assertEqual(w.viewport.pick_lines, [])

    def test_sketch_in_the_page_with_an_arc_and_a_rule(self):
        w = self.w
        w.go('Design')
        w.draw_outline()
        editor = w.sketcher
        self.assertEqual(w.design_center.currentIndex(), 1)
        for point in ([0, 0], [40, 5], [40, 20], [0, 20]):
            editor.add_point(*point)
        editor.set_tool('select')
        editor.pick_edge(0)
        self.assertTrue(editor.add_rule('horizontal'))
        editor.bend_edge(2, (20, 30))
        self.assertGreater(abs(editor.bulges()[2]), 0)
        editor.accept()
        self.assertEqual(w.design_center.currentIndex(), 0)
        sketch = w.project.data['sketches'][0]
        self.assertTrue(sketch['entities'][0]['bulges'][2])
        self.assertEqual(sketch['constraints'][0]['kind'], 'horizontal')
        w.edit_outline()
        editor.depth_box.setValue(25)
        editor.accept()
        self.assertEqual(w.project.data['solids'][0]['depth'], 25)

    def test_exact_arc_radius_and_smooth_sketch(self):
        w = self.w
        w.go('Design')
        w.draw_outline()
        editor = w.sketcher
        for point in ([0, 0], [40, 0], [40, 20], [0, 20]):
            editor.add_point(*point)
        editor.set_tool('select')
        editor.pick_edge(1)
        editor.radius_box.setValue(5)
        self.assertFalse(editor.set_radius())           # a 20 mm edge cannot be a 5 mm arc
        editor.radius_box.setValue(10)
        self.assertTrue(editor.set_radius())
        self.assertAlmostEqual(editor.bulges()[1], 1)   # a half circle
        editor.smooth_box.setChecked(True)
        self.assertIsNone(editor.problem())
        editor.accept()
        entity = w.project.data['sketches'][0]['entities'][0]
        self.assertTrue(entity['smooth'])
        self.assertNotIn('bulges', entity)

    def test_new_parts_land_beside_each_other_and_every_shape_builds(self):
        w = self.w
        w.go('Design')
        ids = [w.add_shape(kind) for kind in ('rectangle', 'circle', 'sphere', 'cone', 'tube', 'wedge', 'polygon')]
        self.assertTrue(all(ids))
        engine = GeometryEngine(w.project.data, use_kernel=False).build()
        spans = sorted(engine.meshes[i].bounds()[0] for i in ids)
        for (_low, high), (low, _high) in zip(spans, spans[1:]):
            self.assertLess(high, low)              # nothing lands inside the part before it
        for i in ids:
            self.assertGreaterEqual(engine.meshes[i].bounds()[2][0], -.01)   # everything stands on the ground
        names = [s['name'] for s in w.project.data['solids']]
        self.assertEqual(names[:3], ['Box 1', 'Cylinder 1', 'Sphere 1'])
        sphere = engine.volume(ids[2])
        self.assertAlmostEqual(sphere, 4 / 3 * math.pi * 8000, delta=sphere * .03)

    def test_dragging_moves_sizes_and_turns_parts_with_one_undo_each(self):
        from PyQt6.QtCore import QPointF, Qt
        w = self.w
        w.resize(1300, 860)
        w.show()
        w.go('Design')
        part = w.add_shape('rectangle')
        self.app.processEvents()
        view = w.viewport
        start = w.project.data['solids'][0]['position'][:]
        from PyQt6.QtGui import QMouseEvent
        spot = view.project((12, 12, 20))[0]

        def mouse(kind, point):
            buttons = Qt.MouseButton.NoButton if kind == QMouseEvent.Type.MouseButtonRelease else Qt.MouseButton.LeftButton
            return QMouseEvent(kind, point, view.mapToGlobal(point), Qt.MouseButton.LeftButton, buttons, Qt.KeyboardModifier.NoModifier)
        view.mousePressEvent(mouse(QMouseEvent.Type.MouseButtonPress, spot))
        view.mouseMoveEvent(mouse(QMouseEvent.Type.MouseMove, spot + QPointF(40, 30)))
        view.mouseReleaseEvent(mouse(QMouseEvent.Type.MouseButtonRelease, spot + QPointF(40, 30)))
        moved = w.project.data['solids'][0]['position']
        self.assertNotEqual(moved[:2], start[:2])
        self.assertEqual(moved[2], 0)
        w.undo()
        self.assertEqual(w.project.data['solids'][0]['position'], start)
        w.size_part(part, 'x+', 20, False)
        self.assertEqual(w.project.data['sketches'][0]['entities'][0]['width'], 40)     # preview only
        w.size_part(part, 'x+', 20, True)
        self.assertEqual(w.project.data['sketches'][0]['entities'][0]['width'], 60)
        self.assertEqual(w.project.data['solids'][0]['position'][0], 10)                # the far side stayed put
        w.size_part(part, 'z+', -500, True)
        self.assertEqual(w.project.data['solids'][0]['depth'], 1)
        w.turn_part(part, 45)
        self.assertEqual(w.project.data['solids'][0]['rotation'][2], 45)

    def test_make_page_writes_a_build_sheet(self):
        w = self.w
        self.load(smart_barrier())
        w.go('Make')
        self.assertIn('Shopping list', w.sheet_view.toPlainText())
        with tempfile.TemporaryDirectory() as folder:
            for name in ('sheet.html', 'sheet.pdf'):
                path = Path(folder) / name
                self.assertEqual(w.export_sheet(path), path)
                self.assertGreater(path.stat().st_size, 500)
        self.assertIn('sheet', w.made)

    def test_spark_answers_offline_without_sending_anything(self):
        w = self.w
        self.load(smart_barrier())
        w.coach_ask.click()
        self.assertTrue(w.ask_row.isVisibleTo(w.coach))
        w.ask_input.setText('How does a servo work?')
        w.ask_spark()
        self.assertIn('SIG', w.ask_answer.text())
        self.assertIsNone(w.spark_worker)
        from sparky.maker.spark import summary
        text = summary(w.project.data, stages(w.project.data))
        self.assertIn('A moving machine', text)
        self.assertNotIn(str(Path.home()), text)

    def test_4x_starts_in_the_maker_and_can_reach_the_code_editor(self):
        from unittest import mock
        from sparky.ide import app as ide
        with mock.patch.object(ide, '__version__', '4.0.0'):
            self.assertTrue(ide.starts_in_maker([]))
            self.assertFalse(ide.starts_in_maker(['game.spark']))
        with mock.patch.object(ide, '__version__', '3.0.0'):
            self.assertFalse(ide.starts_in_maker([]))
        tool = self.w.bar_tools['code-editor'][0]
        self.assertFalse(tool.isVisibleTo(self.w))
        opened = []
        self.w.code_opener = lambda: opened.append(1)
        self.assertTrue(tool.isVisibleTo(self.w))
        tool.click()
        self.assertEqual(opened, [1])

    def test_timeline_adds_and_moves_keys(self):
        w = self.w
        self.load(smart_barrier())
        w.save_animation()
        w.timeline_add(0, 1.5)
        keys = w.project.data['extensions']['animation']['tracks'][0]['keyframes']
        self.assertEqual(len(keys), 3)
        w.timeline_move(0, 1, 2)
        self.assertEqual(w.project.data['extensions']['animation']['tracks'][0]['keyframes'][1]['time'], 2)


if __name__ == '__main__':
    unittest.main()
