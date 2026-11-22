"""Phase 4 of the 4.0 design plan, "robot car": ready-made arenas that match real challenges."""
import os
import tempfile
import unittest
from copy import deepcopy

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['SPARKY_USER_DIR'] = tempfile.mkdtemp(prefix='sparky-phase4-')
os.environ['SPARKY_SETTINGS_FILE'] = os.path.join(tempfile.mkdtemp(prefix='sparky-settings-'), 's.ini')

from PyQt6.QtWidgets import QApplication

from sparky.maker.courses import ARENAS, obstacle_rover
from sparky.maker.rover import collides, resolve, simulate_rover


class Arenas(unittest.TestCase):
    def test_every_arena_is_valid_and_drivable(self):
        for key, (name, about, arena) in ARENAS.items():
            with self.subTest(key):
                self.assertTrue(name and about)
                settings = resolve(arena)
                self.assertFalse(collides(settings, settings['start']['x'], settings['start']['y']))
                project = obstacle_rover().data
                project['extensions']['rover'].update(deepcopy({k: arena[k] for k in ('arena', 'start', 'obstacles')}))
                run = simulate_rover(project)
                self.assertGreater(run['path'], 500)          # The example car really gets going in every arena.

    def test_the_race_loop_is_driven_without_bumps(self):
        project = obstacle_rover().data
        project['extensions']['rover'].update(deepcopy({k: ARENAS['loop'][2][k] for k in ('arena', 'start', 'obstacles')}))
        self.assertEqual(simulate_rover(project)['collisions'], 0)


class Picker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_choosing_an_arena_keeps_the_car_and_rebuilds_the_3d_floor(self):
        from sparky.maker.workspace import MakerWindow
        w = MakerWindow()
        w.load_rover()
        motors = w.project.data['extensions']['rover']['leftMotorId']
        w.choose_arena('maze')
        rover = w.project.data['extensions']['rover']
        self.assertEqual(rover['obstacles'], ARENAS['maze'][2]['obstacles'])
        self.assertEqual(rover['leftMotorId'], motors)
        self.assertEqual(len([m for m in w.rover_view.meshes if m.solid_id.startswith('block-')]), 2)
        self.assertEqual(w.arena_picker.currentData(), 'maze')
        w.undo()
        self.assertEqual(w.arena_picker.currentData(), 'blocks')
        w.project.saved_revision = w.project.data['revision']
        w.autosave.stop(); w.close()


if __name__ == '__main__':
    unittest.main()
