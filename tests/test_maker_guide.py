"""Spark's guide from the first step to the last, the 3D rover, the size handles on turned parts
and the painted 3D view that runs where there is no GPU."""
import math
import os
import tempfile
import time
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('SPARKY_USER_DIR', tempfile.mkdtemp(prefix='sparky-guide-'))
os.environ['SPARKY_SETTINGS_FILE'] = os.path.join(tempfile.mkdtemp(prefix='sparky-settings-'), 's.ini')

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QColor, QMouseEvent
from PyQt6.QtWidgets import QApplication

from sparky.maker.courses import ROVER_ARENA, obstacle_rover
from sparky.maker.geometry import GeometryEngine, kernel_available, rotate
from sparky.maker.guide import BUILDERS, GO, PRESS, Session, current, steps_for
from sparky.maker.project import MakerProject, new_project
from sparky.maker.rover3d import arena_meshes, beam, body_centre, box_mesh, placed, start_ring, trail
from sparky.maker.view3d import GROUND, SoftViewport

KINDS = {'machine': 23, 'rover': 18, 'gadget': 14, 'part': 6, 'animation': 10}


class Steps(unittest.TestCase):
    def test_every_step_points_somewhere_real_and_says_something(self):
        for kind, count in KINDS.items():
            steps = BUILDERS[kind]()
            self.assertEqual(len(steps), count, kind)
            self.assertEqual(len({s['id'] for s in steps}), count, kind)
            for step in steps:
                self.assertIn(step['stage'], GO)
                self.assertTrue(step['title'] and step['say'] and step['target'])
                self.assertNotIn('—', step['say'] + step['title'])

    def test_a_project_with_no_plan_asks_what_you_are_making(self):
        project = MakerProject(new_project('Blank'))
        self.assertEqual(current(project.data, Session())[1]['id'], 'kind')

    def test_work_done_by_hand_moves_the_guide_on(self):
        project = MakerProject(new_project('Mine'))
        project.change(lambda d: d['extensions'].update(plan={'kind': 'part', 'goal': 'A hook', 'goals': []}))
        session = Session(page='Design')
        self.assertEqual(current(project.data, session)[1]['id'], 'part-1')
        project.add_sketch('rectangle', width=60, height=30, depth=8)
        self.assertNotEqual(current(project.data, session)[1]['id'], 'part-1')

    def test_a_finished_rover_skips_to_testing(self):
        project = obstacle_rover()
        project.change(lambda d: d['extensions']['plan'].update(goal='Goes round things'))
        at = current(project.data, Session(page='Test', ran_code=True))
        self.assertEqual(steps_for(project.data)[at[0]]['stage'], 'test')


class Rover3D(unittest.TestCase):
    def test_arena_has_a_floor_four_walls_and_every_block(self):
        settings = {**ROVER_ARENA, 'radius': 90}
        meshes = arena_meshes(settings)
        ids = [m.solid_id for m in meshes]
        self.assertEqual(ids.count(GROUND), 1)
        self.assertEqual(ids.count('wall'), 4)
        self.assertEqual(sum(i.startswith('block-') for i in ids), len(settings['obstacles']))
        floor = meshes[0].bounds()
        self.assertLess(floor[2][1], 0)      # The grid and shadows sit just above it.

    def test_parts_turn_with_the_heading_and_land_on_the_spot(self):
        body = [box_mesh(-10, -5, 0, 30, 5, 10, '#123456', 'a')]
        centre = body_centre(body)
        self.assertEqual(centre, (10, 0))
        moved = placed(body, centre, 500, 300, 90)[0]
        low, high, tall = moved.bounds()
        self.assertAlmostEqual((low[0] + low[1]) / 2, 500, places=6)
        self.assertAlmostEqual((high[0] + high[1]) / 2, 300, places=6)
        self.assertAlmostEqual(high[1] - high[0], 40, places=6)     # Long way now runs along y.
        self.assertEqual(tall, (0, 10))

    def test_trail_and_beam_follow_the_run(self):
        frames = [{'x': i * 10, 'y': 0, 'heading': 0, 'reading': 300} for i in range(10)]
        lines = trail(frames, 9)
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[-1][1][:2], (90, 0))
        self.assertEqual(trail(frames, 0), [])
        start, end, _color, solid = beam(frames[2])[0]
        self.assertTrue(solid)
        self.assertEqual(end[:2], (320.0, 0.0))
        self.assertGreater(end[0], start[0])

    def test_start_ring_closes_round_the_start(self):
        ring = start_ring({'start': {'x': 200, 'y': 100, 'heading': 0}, 'radius': 70})
        self.assertAlmostEqual(ring[0][0][0], ring[-1][1][0])
        for a, _b, _c, _d in ring:
            self.assertAlmostEqual(math.hypot(a[0] - 200, a[1] - 100), 100)


class SoftwareView(unittest.TestCase):
    """Windows under Wine and computers without OpenGL only ever see this view."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def pixels(self, view):
        view.resize(320, 240)
        picture = view.grab().toImage()
        return {picture.pixelColor(x, y).name() for x in range(0, 320, 7) for y in range(0, 240, 7)}, picture

    def test_it_really_paints_the_part_the_grid_and_the_overlay(self):
        view = SoftViewport()
        view.set_meshes([box_mesh(-20, -20, 0, 20, 20, 30, '#2060c0', 'a')], True)
        view.overlay_lines = [((-50, -50, 0), (50, 50, 0), '#ff0000', True)]
        colours, _picture = self.pixels(view)
        self.assertTrue(any(QColor(c).blue() > QColor(c).red() + 40 for c in colours), colours)
        self.assertGreater(len(colours), 6)

    def test_the_floor_goes_under_the_blocks_not_over_them(self):
        view = SoftViewport()
        view.floor = (0, 0, 400, 300, 100)
        view.set_meshes([box_mesh(0, 0, -8, 400, 300, -1, '#f1ead9', GROUND), box_mesh(150, 100, 0, 250, 200, 120, '#c03020', 'block-0')], True)
        colours, _picture = self.pixels(view)
        self.assertTrue(any(QColor(c).red() > QColor(c).blue() + 60 for c in colours), colours)


@unittest.skipUnless(kernel_available(), 'Open Cascade CAD kernel not installed in this runtime')
class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from sparky.maker.workspace import MakerWindow
        self.window = MakerWindow()
        self.window.resize(1327, 896)
        self.window.show()

    def tearDown(self):
        w = self.window
        w.project.saved_revision = w.project.data['revision']
        w.timer.stop(); w.animation_timer.stop(); w.rover_timer.stop(); w.close()

    def settle(self, seconds=.05):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()

    def walk(self, kind):
        w = self.window
        w.project.saved_revision = w.project.data['revision']
        w.build_with_spark(kind, 'Guided')
        self.assertTrue(w.project.data['extensions']['plan']['kind'] == kind)
        seen = []
        for _ in range(120):
            w.update_guide()
            task = w.coach_task
            if not task or task[0] != 'step':
                break
            step = task[1]
            if step['id'] in seen and seen[-1] != step['id']:
                self.fail(f'{kind} went back to {step["id"]} after {seen[-1]}')
            if step['id'] not in seen:
                seen.append(step['id'])
            page_wanted = GO[step['stage']]
            if step['id'].startswith('go-') or page_wanted != w.current_page():
                w.coach_acted()
            elif step['id'] == 'export':
                self.assertEqual(w.coach_skip.text(), 'Finish')
                w.guide_skip()
            elif step['do'] is not None or step['target'] in PRESS:
                self.assertFalse(w.coach_do.isHidden(), step['id'])
                before = seen.count(step['id'])
                w.guide_do()
                self.settle(.02)
                for _wait in range(100):
                    w.update_guide()
                    still = w.coach_task and w.coach_task[0] == 'step' and w.coach_task[1]['id'] == step['id']
                    if not still:
                        break
                    self.settle(.05)
                self.assertEqual(before, 1)
                self.assertFalse(w.coach_task and w.coach_task[0] == 'step' and w.coach_task[1]['id'] == step['id'], f'{kind} stuck on {step["id"]}')
            else:
                self.fail(f'{kind} step {step["id"]} cannot be finished')
        return seen

    def test_every_guide_runs_from_start_to_finish(self):
        for kind, count in KINDS.items():
            with self.subTest(kind):
                seen = self.walk(kind)
                self.assertEqual((seen[0], seen[-1]), ('goal', 'export'))
                order = [s['id'] for s in BUILDERS[kind]()]
                self.assertEqual(seen, [i for i in order if i in seen])     # Never backwards.
                self.assertGreaterEqual(len(seen), count - 2)
                self.assertFalse(self.window.coach_task and self.window.coach_task[0] == 'step')

    def test_rover_page_opens_on_the_arena_and_drives_your_own_parts(self):
        w = self.window
        w.load_rover()
        self.assertEqual(w.test_tabs.currentIndex(), 1)
        self.assertIsNone(w.project.data['courses'].get('active'))
        ids = [m.solid_id for m in w.rover_view.meshes]
        self.assertEqual(ids.count(GROUND), 1)
        part_ids = {s['id'] for s in w.project.data['solids']}
        self.assertEqual(len([i for i in ids if i in part_ids]), 11)
        start = next(m for m in w.rover_view.meshes if m.solid_id == w.project.data['solids'][0]['id']).bounds()
        w.run_rover()
        end_index = len(w.rover_result['frames']) - 1
        w.rover_timeline.setValue(end_index)
        finish = next(m for m in w.rover_view.meshes if m.solid_id == w.project.data['solids'][0]['id']).bounds()
        self.assertNotEqual(start, finish)
        self.assertGreater(len(w.rover_view.overlay_lines), 30)
        self.assertIn('0 bumps', w.rover_feedback.toPlainText())
        w.toggle_chase()
        frame = w.rover_result['frames'][end_index]
        self.assertAlmostEqual(w.rover_view.center[0], frame['x'])
        w.toggle_chase()
        self.assertFalse(w.rover_chase)
        w.toggle_rover_map()
        self.assertIs(w.rover_views.currentWidget(), w.arena)
        w.toggle_rover_map()
        self.assertIs(w.rover_views.currentWidget(), w.rover_view)

    def test_clicking_a_block_in_3d_lets_you_remove_it(self):
        w = self.window
        w.load_rover()
        count = len(w.rover_settings()['obstacles'])
        w.rover_view.selected.emit('block-1')
        self.assertEqual(w.arena.selected, 1)
        w.remove_obstacle()
        self.assertEqual(len(w.rover_settings()['obstacles']), count - 1)
        self.assertEqual(len([m for m in w.rover_view.meshes if m.solid_id.startswith('block-')]), count - 1)
        w.undo()
        self.assertEqual(len(w.rover_settings()['obstacles']), count)
        w.rover_view.selected.emit('wall')
        self.assertEqual(w.arena.selected, -1)
        self.assertEqual(w.rover_view.selected_id, '')

    def test_a_turned_part_keeps_its_handles_and_the_far_side_stays_put(self):
        w = self.window
        w.go('Design')
        w.add_shape('rectangle')
        part = w.selected_part()['id']
        w.turn_part(part, -45)
        self.settle()
        view = w.viewport
        self.assertTrue(view.sizable)
        view._layout_handles()
        self.assertEqual(sum(h['kind'] == 'size' for h in view._handles), 5)
        far = rotate((1, 0, 0), w.selected_part()['rotation'])

        def low_side():
            mesh = next(m for m in w.geometry.visible_meshes() if m.solid_id == part)
            return min(v[0] * far[0] + v[1] * far[1] + v[2] * far[2] for v in mesh.vertices)
        before = low_side()
        w.size_part(part, 'x+', 30, True)
        self.assertAlmostEqual(low_side(), before, places=2)
        self.assertEqual(next(s for s in w.project.data['sketches'] if s['id'] == w.selected_part()['sketchId'])['entities'][0]['width'], 70)

    def test_a_lost_mouse_release_does_not_leave_the_drag_stuck(self):
        w = self.window
        w.go('Design')
        w.add_shape('rectangle')
        self.settle()
        view = w.viewport
        view._layout_handles()
        handle = next(h for h in view._handles if h['kind'] == 'size')
        view._drag = {'kind': 'size', 'handle': handle, 'start': handle['tip'], 'id': w.selected_part()['id'], 'delta': 10.0, 'moved': True}
        move = QMouseEvent(QEvent.Type.MouseMove, QPointF(5, 5), QPointF(5, 5), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        view.mouseMoveEvent(move)
        self.assertIsNone(view._drag)

    def test_tidy_up_stops_parts_overlapping_and_undoes_in_one_step(self):
        from sparky.maker.viewport import WIDTH, part_height
        w = self.window
        w.load_rover()
        w.go('Wire')
        w.project.change(lambda d: [c.update(position=[10, 10]) for c in d['circuit']['components']])
        w.refresh()
        w.tidy_circuit()
        parts = w.project.data['circuit']['components']
        self.assertEqual(parts[0]['kind'], 'uno')
        self.assertEqual(parts[0]['position'], [40, 40])
        for i, a in enumerate(parts):
            for b in parts[i + 1:]:
                apart = (a['position'][0] + WIDTH <= b['position'][0] or b['position'][0] + WIDTH <= a['position'][0]
                         or a['position'][1] + part_height(a) <= b['position'][1] or b['position'][1] + part_height(b) <= a['position'][1])
                self.assertTrue(apart, (a['name'], b['name']))
        w.undo()
        self.assertEqual(w.project.data['circuit']['components'][0]['position'], [10, 10])

    def test_screen_readers_can_press_the_plan_tiles_and_sketch_tools(self):
        w = self.window
        w.go('Plan')
        w.plan_tiles['gadget'].setChecked(True)
        self.assertEqual(w.project.data['extensions']['plan']['kind'], 'gadget')
        tool = w.sketcher.tool_buttons['select'][0]
        tool.setChecked(True)
        self.assertEqual(w.sketcher.tool, 'select')
        self.assertFalse(w.sketcher.tool_buttons['pen'][0].isChecked())
        tool.setChecked(False)
        self.assertTrue(tool.isChecked())

    def test_finishing_a_sketch_stays_in_view_and_rules_can_be_opened(self):
        w = self.window
        sketch = w.sketcher
        layout = sketch.layout()
        order = [layout.itemAt(i).layout() or layout.itemAt(i).widget() for i in range(layout.count())]
        finish = next(i for i, item in enumerate(order) if hasattr(item, 'indexOf') and item.indexOf(sketch.ok) >= 0)
        self.assertLess(finish, order.index(sketch.exact_button))
        self.assertTrue(sketch.exact.isHidden())
        sketch.exact_button.setChecked(True)
        self.assertFalse(sketch.exact.isHidden())

    def test_project_name_shows_from_its_start_and_follows_the_project(self):
        w = self.window
        self.assertEqual(w.project_name.cursorPosition(), 0)
        w.load_rover()
        self.assertEqual(w.project_name.text(), w.project.data['name'])
        self.assertGreater(w.project_name.width(), 100)


if __name__ == '__main__':
    unittest.main()
