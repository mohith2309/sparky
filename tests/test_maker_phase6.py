"""Phase 6 of the 4.0 design plan, "make it real": Build day on the Make page."""
import os
import tempfile
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['SPARKY_USER_DIR'] = tempfile.mkdtemp(prefix='sparky-phase6-')
os.environ['SPARKY_SETTINGS_FILE'] = os.path.join(tempfile.mkdtemp(prefix='sparky-settings-'), 's.ini')

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from sparky.maker.project import MakerProject, ProjectError, validate_project
from sparky.maker.workflow import BUILD_DAY


class Format(unittest.TestCase):
    def test_only_known_steps_once_each(self):
        data = MakerProject().data
        data['extensions']['buildDay'] = {'done': ['print', 'wire']}
        validate_project(data)
        for bad in ({'done': ['fly']}, {'done': ['print', 'print']}, {'done': 'print'}, {'done': [], 'extra': 1}, []):
            data['extensions']['buildDay'] = bad
            with self.assertRaises(ProjectError, msg=bad):
                validate_project(data)


class Page(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_ticking_steps_is_saved_undone_and_cheered(self):
        from sparky.maker.workspace import MakerWindow
        w = MakerWindow()
        w.load_rover()
        w.go('Make')
        self.assertEqual(list(w.build_steps), [key for key, *_ in BUILD_DAY])
        w.build_steps['wire'][0].setChecked(True)
        w.build_steps['print'][0].setChecked(True)
        self.assertEqual(w.project.data['extensions']['buildDay']['done'], ['print', 'wire'])   # Always in build order.
        self.assertIn('Get the parts', w.spark_note.text())
        w.undo()
        w.go('Make')
        self.assertFalse(w.build_steps['print'][0].isChecked())
        self.assertTrue(w.build_steps['wire'][0].isChecked())
        w.build_steps['wire'][1].click()                       # The card ticks its own box too.
        self.assertFalse(w.build_steps['wire'][0].isChecked())
        w.project.saved_revision = w.project.data['revision']
        w.autosave.stop(); w.close()

    def test_wire_it_for_real_lists_every_wire_power_first(self):
        from sparky.maker.workspace import MakerWindow
        from sparky.maker.workflow import wire_steps
        w = MakerWindow()
        w.load_rover()
        steps = wire_steps(w.project.data['circuit'])
        self.assertEqual(len(steps), len(w.project.data['circuit']['wires']))
        kinds = [s['text'].split(':')[0] for s in steps]
        self.assertEqual(kinds, sorted(kinds, key=['Red wire (power)', 'Black wire (ground)', 'Any colour (signal)'].index))
        self.assertTrue(any('Pin 13' in s['text'] or 'Pin 12' in s['text'] for s in steps))
        self.assertTrue(all('GND' in s['text'] for s in steps if s['text'].startswith('Black')))
        w.go('Make')
        w.wire_steps_button.setChecked(True)
        self.assertEqual(w.wire_list.count(), len(steps))
        w.wire_list.item(0).setCheckState(Qt.CheckState.Checked)
        self.assertEqual(w.project.data['extensions']['buildDay']['wires'], [steps[0]['id']])
        w.go('Make')
        self.assertEqual(w.wire_list.item(0).checkState(), Qt.CheckState.Checked)
        w.project.saved_revision = w.project.data['revision']
        w.autosave.stop(); w.close()


if __name__ == '__main__':
    unittest.main()
