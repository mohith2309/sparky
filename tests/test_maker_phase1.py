"""Phase 1 of the 4.0 design plan, "never lost": Home and the first run, the frame, the path bar, Spark's three
modes, kid words, one main button and saving by itself."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['SPARKY_USER_DIR'] = tempfile.mkdtemp(prefix='sparky-phase1-')
os.environ['SPARKY_SETTINGS_FILE'] = os.path.join(tempfile.mkdtemp(prefix='sparky-settings-'), 's.ini')

from PyQt6.QtWidgets import QApplication, QPushButton

from sparky.ide.projects import user_root
from sparky.maker.geometry import kernel_available


@unittest.skipUnless(kernel_available(), 'Open Cascade CAD kernel not installed in this runtime')
class PhaseOne(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from sparky.maker.workspace import MakerWindow
        MakerWindow.settings().clear()
        self.w = MakerWindow()
        self.w.resize(1440, 900)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        w = self.w
        w.project.saved_revision = w.project.data['revision']
        w.timer.stop(); w.animation_timer.stop(); w.rover_timer.stop(); w.autosave.stop(); w.close()

    def test_first_run_offers_a_light_that_blinks(self):
        w = self.w
        self.assertEqual(w.coach_title.text(), 'HI, I AM SPARK')
        self.assertEqual((w.coach_action.text(), w.coach_do.text()), ("Let's go", 'I will look around'))
        w.coach_acted()
        self.assertEqual(w.project.data['name'], 'First light')
        self.assertEqual(w.project.data['extensions']['plan']['kind'], 'gadget')
        self.assertTrue(w.settings().value('maker/firstRunSeen') == 'true')

    def test_looking_around_shows_the_normal_start(self):
        w = self.w
        w.guide_do()
        self.assertTrue(w.first_run_seen)
        self.assertEqual(w.coach_title.text(), "LET'S START")

    def test_home_has_five_picture_tiles_that_start_a_guided_build(self):
        w = self.w
        self.assertEqual([t.title for t in w.kind_tiles], ['A gadget', 'A printed part', 'An animation', 'A robot car', 'A moving machine'])
        self.assertTrue(all(t.meta[0].startswith('Level') for t in w.kind_tiles))
        self.assertFalse(w.path.isVisible())
        w.kind_tiles[3].click()
        self.assertEqual(w.project.data['extensions']['plan']['kind'], 'rover')
        self.assertTrue(w.path.isVisible())

    def test_no_save_button_and_work_saves_itself(self):
        w = self.w
        names = [b.text() for b in w.findChildren(QPushButton) if b.isVisibleTo(w)]
        self.assertNotIn('Save', names)
        w.build_with_spark('part', 'Wall hook')
        w.add_shape('rectangle')
        self.assertTrue(w.autosave_project())
        path = Path(w.project.path)
        self.assertEqual(path.parent, user_root() / 'Maker')
        self.assertEqual(path.name, 'wall-hook.sparkmaker')
        self.assertEqual(w.save_state.text(), '✓ Saved')
        w.add_shape('circle')
        w.autosave_project()
        history = path.parent / ('.' + path.name + '.history')
        self.assertFalse(history.exists() and any(history.iterdir()))   # Not every few seconds.
        w._last_snapshot -= 601
        w.add_shape('cone')
        w.autosave_project()
        self.assertEqual(len(list(history.iterdir())), 1)               # Every ten minutes.

    def test_looking_at_an_example_saves_nothing_until_you_change_it(self):
        w = self.w
        for load in (w.load_rover, w.load_barrier):
            load()
            self.assertTrue(w.autosave_project())
            self.assertIsNone(w.project.path)
        w.add_shape('rectangle')
        w.autosave_project()
        self.assertEqual(Path(w.project.path).name, 'smart-barrier.sparkmaker')

    def test_autosave_refuses_a_maker_folder_that_is_a_shortcut(self):
        import shutil
        w = self.w
        elsewhere = Path(tempfile.mkdtemp(prefix='sparky-elsewhere-'))
        folder = user_root() / 'Maker'
        moved = None
        if folder.exists():
            moved = folder.with_name('Maker-kept')
            folder.rename(moved)
        try:
            folder.symlink_to(elsewhere, target_is_directory=True)
            w.build_with_spark('part', 'Sneaky')
            w.add_shape('rectangle')
            self.assertFalse(w.autosave_project())
            self.assertEqual(list(elsewhere.iterdir()), [])
        finally:
            folder.unlink()
            if moved:
                moved.rename(folder)
            shutil.rmtree(elsewhere)

    def test_messages_go_to_spark_not_a_toast(self):
        w = self.w
        w.tell('That part is too thin to print.', True)
        self.assertTrue(w.spark_note.isVisible())
        self.assertEqual(w.spark_note.text(), 'That part is too thin to print.')
        self.assertFalse(w.status.isVisible())
        w.clear_message()
        self.assertFalse(w.spark_note.isVisible())

    def test_coral_is_for_sparks_button_only(self):
        w = self.w
        w.load_rover()
        for page in ('Design', 'Wire', 'Code', 'Move', 'Test', 'Make'):
            w.go(page)
            self.app.processEvents()
            coral = [b for b in w.findChildren(QPushButton) if b.objectName() in ('MakerPrimary', 'MakerLarge') and b.isVisibleTo(w)
                     and b.objectName() == 'MakerPrimary']
            self.assertEqual(coral, [w.coach_action] if w.coach_action.isVisibleTo(w) else [], page)

    def test_path_shows_only_this_projects_stages(self):
        w = self.w
        w.load_rover()
        self.assertFalse(w.path.buttons['move'].isVisibleTo(w))
        self.assertTrue(w.path.more.isVisibleTo(w))
        self.assertRegex(w.path.count.text(), r'^\d of 6 done$')
        w.path.more.setChecked(True)
        self.assertTrue(w.path.buttons['move'].isVisibleTo(w))
        self.assertEqual(w.path.more.text(), 'Fewer')

    def test_sparks_three_modes(self):
        w = self.w
        w.build_with_spark('gadget', 'Night light')
        w.set_spark_mode('hints')
        self.assertEqual(w.coach_title.text(), 'HINTS ONLY')
        self.assertFalse(w.coach_do.isVisibleTo(w))
        w.step_since = (w.step_since[0], w.step_since[1] - 61)
        w.update_guide()
        self.assertTrue(w.coach_title.text().startswith('STEP'))        # Stuck for a minute: one hint.
        w.set_spark_mode('quiet')
        self.assertTrue(w.guide_hidden)
        w.set_spark_mode('guide')
        self.assertFalse(w.guide_hidden)
        self.assertEqual(w.settings().value('maker/sparkMode'), 'guide')

    def test_the_chosen_look_follows_the_maker_to_new_projects(self):
        w = self.w
        look = lambda: w.project.data['appearance']['theme']
        w.toggle_theme()
        self.assertEqual(look(), 'midnight')
        w.build_with_spark('gadget', 'Night light')
        self.assertEqual(look(), 'midnight')                     # A new build keeps the chosen look.
        self.assertFalse(w.project.dirty)
        w.load_barrier()
        self.assertEqual(look(), 'midnight')                     # So does an example.
        self.assertEqual((w.project._undo, w.project.dirty), ([], False))   # Undo cannot take the example apart.
        mine = saved_project('daylight')
        path = Path(tempfile.mkdtemp(prefix='sparky-look-')) / 'mine.sparkmaker'
        mine.save(path)
        w.open_path(str(path))
        self.assertEqual(look(), 'daylight')                     # Your own saved project keeps its own look...
        w.new()
        self.assertEqual(look(), 'midnight')                     # ...and opening it did not change your choice.

    def test_kid_words_with_the_real_word_on_hover(self):
        w = self.w
        tools = {t.text(): t.toolTip() for t in w.tinted_tools}
        for word, real in [('Draw a shape', 'sketch'), ('Slant', 'bevel'), ('Copies', 'pattern'), ('Cut out', 'subtract'),
                           ('Keep overlap', 'intersect'), ('Measure', 'clearance'), ('Make files', 'export')]:
            self.assertIn(word, tools)
            self.assertIn('Also called', tools[word])
            self.assertIn(real, tools[word].lower())


def saved_project(theme):
    from sparky.maker.project import MakerProject, new_project
    data = new_project('Mine')
    data['appearance']['theme'] = theme
    return MakerProject(data)


if __name__ == '__main__':
    unittest.main()
