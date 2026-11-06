"""Native rover arena: run, edit by gesture, undo, replay and course evidence."""
import os
import tempfile
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['SPARKY_USER_DIR'] = tempfile.mkdtemp(prefix='sparky-rover-ui-')
import unittest
from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from sparky.maker.workspace import MakerWindow


class RoverArenaUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MakerWindow()
        self.window.confirm_replace = lambda: True
        self.window.resize(1380, 920)
        self.window.show()
        self.window.load_rover()
        self.app.processEvents()

    def tearDown(self):
        self.window.rover_timer.stop()
        self.window.project.saved_revision = self.window.project.data['revision']
        self.window.close()

    def test_run_replay_and_results(self):
        w = self.window
        self.assertEqual(w.test_tabs.currentIndex(), 1)
        w.run_rover()
        self.assertIn('0 bumps · 3.50 m', w.rover_feedback.toPlainText())
        self.assertIn('PASS: Rover never bumps', w.rover_feedback.toPlainText())
        self.assertEqual(w.rover_timeline.maximum(), 200)
        w.rover_timeline.setValue(50)
        self.assertEqual(w.arena.frame, 50)
        w.play_rover()
        self.assertTrue(w.rover_timer.isActive())
        for _ in range(250): w.rover_play_tick()
        self.assertFalse(w.rover_timer.isActive())
        self.assertEqual(w.arena.frame, 200)

    def test_dragging_an_obstacle_is_one_undoable_edit(self):
        w = self.window
        w.run_rover()
        arena = w.arena
        box = w.project.data['extensions']['rover']['obstacles'][0]
        start = arena.to_screen(box['x'] + 50, box['y'] + 50)
        end = arena.to_screen(box['x'] - 150, box['y'] + 50)
        revision = w.project.data['revision']
        QTest.mousePress(arena, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start.toPoint())
        QTest.mouseMove(arena, end.toPoint())
        QTest.mouseRelease(arena, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end.toPoint())
        self.app.processEvents()
        moved = w.project.data['extensions']['rover']['obstacles'][0]
        self.assertEqual(w.project.data['revision'], revision + 1)
        self.assertAlmostEqual(moved['x'], 700, delta=5)
        self.assertIsNone(w.rover_result)  # The old run no longer matches the arena.
        QTest.keyClick(arena, Qt.Key.Key_Right)
        self.assertAlmostEqual(w.project.data['extensions']['rover']['obstacles'][0]['x'], moved['x'] + 10)
        w.undo(); w.undo()
        self.assertEqual(w.project.data['extensions']['rover']['obstacles'][0]['x'], 900)

    def test_add_remove_obstacle_and_bounds(self):
        w = self.window
        count = len(w.project.data['extensions']['rover']['obstacles'])
        w.add_obstacle()
        obstacles = w.project.data['extensions']['rover']['obstacles']
        self.assertEqual(len(obstacles), count + 1)
        w.arena.selected = len(obstacles) - 1
        w.remove_obstacle()
        self.assertEqual(len(w.project.data['extensions']['rover']['obstacles']), count)
        settings = w.rover_settings(); settings['obstacles'][0]['x'] = 5000
        w.edit_rover_settings(settings)  # Outside the arena: rejected, project unchanged.
        self.assertEqual(w.project.data['extensions']['rover']['obstacles'][0]['x'], 900)
        self.assertIn('Obstacle X', w.status.text())

    def test_avoid_checkpoint_needs_a_saved_current_run(self):
        w = self.window
        w.course_picker.setCurrentIndex(w.course_picker.findData('rover'))
        w.fill_course(); w.course_steps.setCurrentRow(4)
        w.check_lesson()
        self.assertIn('Run the rover arena', w.lesson_result.text())
        w.run_rover()
        w.project.save(Path(os.environ['SPARKY_USER_DIR']) / 'rover.sparkmaker')
        w.check_lesson()
        self.assertTrue(w.lesson_result.text().startswith('✓'), w.lesson_result.text())
        self.assertIn('rover:avoid', w.project.data['courses']['completed'])


if __name__ == '__main__':
    unittest.main()
