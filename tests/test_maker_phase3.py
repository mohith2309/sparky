"""Phase 3 of the 4.0 design plan, "Design feels good": starter tools with More tools, This part with Exact
numbers folded, views in words, a coin and a printer bed for real size, and parts that snap to the grid."""
import os
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['SPARKY_USER_DIR'] = tempfile.mkdtemp(prefix='sparky-phase3-')
os.environ['SPARKY_SETTINGS_FILE'] = os.path.join(tempfile.mkdtemp(prefix='sparky-settings-'), 's.ini')
os.environ['SPARKY_DATA_DIR'] = tempfile.mkdtemp(prefix='sparky-data-')

from PyQt6.QtCore import QEvent, QPointF, Qt
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import QApplication

from sparky.maker.geometry import kernel_available
from sparky.maker.view3d import SNAP, _snap


class Snap(unittest.TestCase):
    def test_the_corner_lands_on_the_grid_unless_alt_is_held(self):
        self.assertEqual((7 + _snap(11.4, 7, False)) % SNAP, 0)
        self.assertEqual(_snap(11.4, 7, True), 11)
        self.assertEqual(_snap(-3, 0, False), -5)


@unittest.skipUnless(kernel_available(), 'Open Cascade CAD kernel not installed in this runtime')
class Design(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from sparky.maker.workspace import MakerWindow
        MakerWindow.settings().clear()
        self.w = MakerWindow()
        self.w.resize(1440, 900)
        self.w.show()
        self.w.go('Design')
        self.app.processEvents()

    def tearDown(self):
        w = self.w
        w.project.saved_revision = w.project.data['revision']
        w.autosave.stop(); w.close()

    def visible_tools(self):
        return [t.text() for t in self.w.ribbon.tools if t.isVisibleTo(self.w) and t is not self.w.more_tools]

    def test_starter_tools_first_and_the_rest_one_click_away(self):
        w = self.w
        starters = self.visible_tools()
        self.assertEqual(starters, ['Draw a shape', 'Colour', 'Hole', 'Join'])
        w.more_tools.setChecked(True)
        w.toggle_more_tools()
        shown = self.visible_tools()
        for word in ('Round', 'Slant', 'Hollow', 'Copies', 'Mirror', 'Cut out', 'Keep overlap', 'Measure', 'Import'):
            self.assertIn(word, shown)
        self.assertEqual(w.settings().value('maker/moreTools'), 'true')    # Stays open once opened.

    def test_tool_buttons_are_as_wide_as_their_words(self):
        tool = next(t for t in self.w.tinted_tools if t.text() == 'Draw a shape')
        self.assertGreaterEqual(tool.width(), tool.fontMetrics().horizontalAdvance('Draw a shape'))

    def test_this_part_shows_size_and_folds_the_rest(self):
        w = self.w
        w.add_shape('rectangle')
        self.assertTrue(w.dimensions['width'].isVisibleTo(w))
        self.assertFalse(w.position_field.isVisibleTo(w))
        w.exact_button.setChecked(True)
        self.assertTrue(w.position_field.isVisibleTo(w))
        self.assertIn('Size:', w.measurement.text())

    def test_views_in_words(self):
        words = [tool.text() for tool in self.w.viewport.view_tools.values() if tool.text()]
        self.assertEqual(words, ['Front', 'Top', 'Side', '3D'])

    def test_coin_and_printer_bed_show_real_size(self):
        w = self.w
        w.add_shape('rectangle')
        w.size_helpers['bed'].setChecked(True)
        w.size_helpers['coin'].setChecked(True)
        self.assertEqual(w.viewport.helpers, {'bed', 'coin'})
        self.assertGreaterEqual(w.viewport.radius, 90)     # Home fits the whole bed, not just the part.
        picture = w.viewport.grab()
        self.assertFalse(picture.isNull())
        w.size_helpers['coin'].setChecked(False)
        self.assertEqual(w.viewport.helpers, {'bed'})

    def test_drop_down_boxes_show_an_arrow_and_lists_never_scroll_sideways(self):
        import re
        from pathlib import Path
        w = self.w
        arrow = re.search(r'QComboBox::down-arrow \{ image: url\("([^"]+)"\)', w.styleSheet())
        self.assertIsNotNone(arrow)                              # A styled box would otherwise look like a text field.
        self.assertIn('<path', Path(arrow.group(1)).read_text())
        self.assertEqual(w.parts.horizontalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def test_a_dragged_part_lands_on_the_grid(self):
        w = self.w
        w.add_shape('rectangle')
        self.app.processEvents()
        view = w.viewport
        part = w.selected_part()['id']
        mesh = next(m for m in view.meshes if m.solid_id == part)
        view._drag = {'kind': 'slide', 'start': QPointF(0, 0), 'id': part, 'ground': 0, 'from': (0.0, 0.0), 'mesh': mesh, 'moved': False}
        view.on_plane = lambda point, ground=0: (12.6, -7.2)
        move = QMouseEvent(QEvent.Type.MouseMove, QPointF(40, 40), QPointF(40, 40), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier)
        view.mouseMoveEvent(move)
        low = mesh.bounds()
        for axis in range(2):
            self.assertEqual((low[axis][0] + view._drag['offset'][axis]) % SNAP, 0)

    def test_a_part_dragged_onto_another_sits_on_top(self):
        w = self.w
        w.add_shape('rectangle')
        base = w.selected_part()['id']
        w.add_shape('rectangle')
        self.app.processEvents()
        view = w.viewport
        top = w.selected_part()['id']
        mesh = next(m for m in view.meshes if m.solid_id == top)
        under = next(m for m in view.meshes if m.solid_id == base)
        offset = (under.bounds()[0][0] - mesh.bounds()[0][0], under.bounds()[1][0] - mesh.bounds()[1][0])
        self.assertAlmostEqual(view._rest_height(mesh, offset), under.bounds()[2][1] - mesh.bounds()[2][0], places=3)
        self.assertEqual(view._rest_height(mesh, (500, 500)), 0)      # Off on its own: stays on the floor.


if __name__ == '__main__':
    unittest.main()
