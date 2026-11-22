"""Phase 5 of the 4.0 design plan, "moving machine": swing it, save a pose, play."""
import os
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['SPARKY_USER_DIR'] = tempfile.mkdtemp(prefix='sparky-phase5-')
os.environ['SPARKY_SETTINGS_FILE'] = os.path.join(tempfile.mkdtemp(prefix='sparky-settings-'), 's.ini')

from PyQt6.QtWidgets import QApplication

from sparky.maker.animation import tracks_of
from sparky.maker.geometry import kernel_available


@unittest.skipUnless(kernel_available(), 'Open Cascade CAD kernel not installed in this runtime')
class Poses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from sparky.maker.workspace import MakerWindow
        MakerWindow.settings().clear()
        self.w = MakerWindow()
        self.w.load_barrier()
        self.w.project.change(lambda d: d['extensions'].pop('animation', None))
        self.w.refresh(True)
        self.w.go('Move')
        self.w.joints.setCurrentRow(0)

    def tearDown(self):
        self.w.project.saved_revision = self.w.project.data['revision']
        self.w.autosave.stop(); self.w.close()

    def test_pose_one_pose_two_play(self):
        w = self.w
        w.swing.setValue(0)
        w.animation_timeline.setValue(0)
        w.save_pose()
        w.swing.setValue(1000)
        w.animation_timeline.setValue(1000)
        w.save_pose()
        keys = tracks_of(w.project.data['extensions']['animation'])[0]['keyframes']
        angles = {k['time']: k['angle'] for k in keys}
        low, high = w.project.data['robot']['joints'][0]['limits']
        self.assertEqual(angles[0], low)
        self.assertEqual(angles[max(angles)], high)
        self.assertIn('Saved a pose', w.spark_note.text())
        w.play_animation()
        self.assertTrue(w.animation_timer.isActive())
        w.stop_animation()

    def test_numbers_are_folded_and_the_timeline_is_big(self):
        w = self.w
        self.assertFalse(w.pivot_field.isVisibleTo(w))
        self.assertFalse(w.animation_start.isVisibleTo(w))
        self.assertTrue(w.save_pose_button.isVisibleTo(w))
        w.move_exact_button.setChecked(True)
        self.assertTrue(w.pivot_field.isVisibleTo(w))
        self.assertGreaterEqual(w.animation_timeline.height(), 120)

    def test_save_a_pose_without_a_hinge_says_what_to_do(self):
        w = self.w
        w.joints.setCurrentRow(-1)
        w.save_pose()
        self.assertIn('Add a hinge first', w.spark_note.text())


if __name__ == '__main__':
    unittest.main()
