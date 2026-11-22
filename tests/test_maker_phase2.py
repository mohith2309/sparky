"""Phase 2 of the 4.0 design plan, "first win in 5 minutes": wait in the code, First light in eight steps,
Play that shows the light blink, and pins that say what they are."""
import os
import tempfile
import time
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['SPARKY_USER_DIR'] = tempfile.mkdtemp(prefix='sparky-phase2-')
os.environ['SPARKY_SETTINGS_FILE'] = os.path.join(tempfile.mkdtemp(prefix='sparky-settings-'), 's.ini')

from PyQt6.QtWidgets import QApplication

from sparky.maker.code import arduino_source, compile_program, run
from sparky.maker.guide import BLINK, GO, Session, _blueprint, current, steps_for
from sparky.maker.project import ProjectError
from sparky.maker.viewport import pin_words
from sparky.maker.workflow import validate_plan


class Wait(unittest.TestCase):
    def project(self, source):
        data = _blueprint('gadget').data
        data['code']['source'] = source
        return data

    def test_a_blink_has_on_and_off_moments(self):
        outcome = run(self.project(BLINK))
        self.assertEqual(outcome['loopSeconds'], 1.0)
        self.assertEqual([(f['time'], f['outputs'].get('D13')) for f in outcome['frames']], [(0.0, 5), (0.5, 0), (1.0, 0)])

    def test_wait_becomes_delay_in_the_arduino_sketch(self):
        sketch = arduino_source(self.project(BLINK))
        self.assertEqual(sketch.count('delay(500);'), 2)

    def test_bad_waits_are_refused(self):
        for line in ('wait 0', 'wait 11', 'wait -1', 'wait half', 'wait'):
            with self.assertRaises(ProjectError, msg=line):
                compile_program(line)
        with self.assertRaisesRegex(ProjectError, '30 seconds'):
            run(self.project('wait 10\nwait 10\nwait 10\nwait 1\n'))

    def test_without_wait_nothing_changes(self):
        outcome = run(self.project('write D13 high\n'))
        self.assertEqual(outcome['loopSeconds'], 0)


class FirstLightSteps(unittest.TestCase):
    def test_eight_steps_and_only_one_wire_for_the_kid(self):
        data = {'extensions': {'plan': {'kind': 'gadget', 'goal': 'Blink', 'goals': [], 'firstLight': True}}}
        steps = steps_for(data)
        self.assertLessEqual(len(steps), 8)
        self.assertEqual([s['id'] for s in steps if s['stage'] == 'wire' and not s['id'].startswith('go-')], ['brain', 'light', 'safe', 'pin13'])

    def test_the_plan_flag_is_checked(self):
        with self.assertRaises(ProjectError):
            validate_plan({'extensions': {'plan': {'kind': 'gadget', 'goal': '', 'goals': [], 'firstLight': 'yes'}}})


class PinWords(unittest.TestCase):
    def test_pins_say_what_they_are(self):
        self.assertIn('power', pin_words('uno', '5V'))
        self.assertIn('ground', pin_words('uno', 'GND'))
        self.assertTrue(pin_words('uno', 'D13').startswith('Pin 13'))
        self.assertIn('Long leg', pin_words('led', 'A'))
        self.assertIn('Short leg', pin_words('led', 'K'))


class Window(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from sparky.maker.workspace import MakerWindow
        MakerWindow.settings().clear()
        self.w = MakerWindow()
        self.w.resize(1440, 900)
        self.w.show()

    def tearDown(self):
        w = self.w
        w.project.saved_revision = w.project.data['revision']
        w.stop_code(); w.timer.stop(); w.animation_timer.stop(); w.autosave.stop(); w.close()

    def settle(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()

    def test_first_light_from_lets_go_to_a_blinking_light(self):
        w = self.w
        w.coach_acted()                                   # Let's go
        self.assertEqual(w.current_page(), 'Wire')
        seen = []
        for _ in range(40):
            w.update_guide()
            task = w.coach_task
            if task[0] != 'step':
                break
            step = task[1]
            seen.append(step['id'])
            if step['id'].startswith('go-') or GO[step['stage']] != w.current_page():
                w.coach_acted()
            else:
                w.guide_do()
            self.settle(.05)
        self.assertEqual(w.coach_task[0], 'doors')
        self.assertEqual((w.coach_head.text(), w.coach_action.text(), w.coach_do.text()), ('Your light blinks!', 'Make it real', 'Back to Home'))
        self.assertLessEqual(len(set(seen)), 8)
        # Play really blinks: the light is on in one moment and off in another.
        lit = set()
        for _ in range(30):
            self.settle(.06)
            led = next(c for c in w.project.data['circuit']['components'] if c['kind'] == 'led')
            lit.add(bool(w.code_board.result.components.get(led['id'], {}).get('lit')))
        self.assertEqual(lit, {True, False})
        w.stop_code()
        self.assertFalse(w.code_play_timer.isActive())
        w.guide_do()                                      # Back to Home
        self.assertEqual(w.current_page(), 'Start')

    def test_parts_spark_adds_never_cover_parts_you_added(self):
        from sparky.maker.guide import add_safe_parts
        from sparky.maker.viewport import overlaps
        w = self.w
        w.coach_acted()
        w.add_kind('uno')
        w.add_kind('led')          # By hand, so it lands wherever the board put it.
        add_safe_parts(w.project)
        parts = w.project.data['circuit']['components']
        self.assertEqual(len(parts), 3)
        for i, a in enumerate(parts):
            for b in parts[i + 1:]:
                self.assertFalse(overlaps(a, b, gap=0), (a['name'], b['name']))


if __name__ == '__main__':
    unittest.main()
