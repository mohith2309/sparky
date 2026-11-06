"""Exercise tour controls and lifecycle, including the reported lost/hidden UI."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from types import SimpleNamespace
from PyQt6.QtCore import QPoint
from PyQt6.QtWidgets import QApplication, QWidget
from sparky.ide.tour import Step, TourOverlay


class TourRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = QWidget()
        self.window.palette_colors = {'accent': '#d97757'}
        self.window.resize(1000, 700)
        self.target = QWidget(self.window)
        self.target.setGeometry(0, 0, 1000, 700)
        self.window.show()
        self.app.processEvents()
        self.tour = None

    def tearDown(self):
        if self.tour and not self.tour.closed:
            self.tour.finish(False)
        self.window.close()
        self.app.processEvents()

    def test_large_highlight_does_not_hide_or_disable_callout_buttons(self):
        self.tour = TourOverlay(self.window, [Step('large', 'Explore', 'A large real target.', target=lambda: self.target)])
        self.app.processEvents()
        center = self.tour.next.mapTo(self.tour, self.tour.next.rect().center())
        self.assertTrue(self.tour.mask().contains(center))
        self.assertTrue(self.tour.next.isVisible())
        self.assertTrue(self.tour.next.isEnabled())

    def test_text_only_step_reflows_after_window_resize(self):
        self.tour = TourOverlay(self.window, [Step('intro', 'Start here', 'A clear next step. ' * 15)])
        self.window.resize(520, 600)
        self.app.processEvents()
        self.tour.tick()
        self.assertTrue(self.tour.rect().contains(self.tour.callout.geometry()))
        center = self.tour.next.mapTo(self.tour, self.tour.next.rect().center())
        self.assertTrue(self.tour.mask().contains(center))

    def test_completed_action_remains_complete_when_revisiting(self):
        completed = [False]
        self.tour = TourOverlay(self.window, [Step('action', 'Try it', 'Do something.', done=lambda: completed[0]), Step('next', 'Next', 'Next step.')])
        self.assertFalse(self.tour.next.isEnabled())
        completed[0] = True
        self.tour.tick()
        self.tour.advance()
        completed[0] = False
        self.tour.go(0)
        self.assertTrue(self.tour.next.isEnabled())

    def test_finish_is_idempotent_and_late_helper_does_not_run(self):
        effects, outcomes = [], []
        self.tour = TourOverlay(self.window, [Step('helper', 'Try it', 'Example.', helper=lambda: effects.append('changed'))])
        self.tour.finished.connect(outcomes.append)
        self.tour.finish(False)
        self.tour.finish(True)
        self.tour.run_helper()
        self.tour.tick()
        self.assertEqual(effects, [])
        self.assertEqual(outcomes, [False])


if __name__ == '__main__':
    unittest.main()
