"""Native end-to-end maker controls, local persistence and actual mesh motion."""
import os
import tempfile
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['SPARKY_USER_DIR'] = tempfile.mkdtemp(prefix='sparky-maker-ui-')
import unittest
from PyQt6.QtWidgets import QApplication
from sparky.maker.workspace import MakerWindow
from sparky.maker.courses import COURSES, smart_barrier, course_starter, completed, checkpoint
from sparky.maker.project import MakerProject, validate_project, ProjectError


class MakerUiTests(unittest.TestCase):
    def test_clearance_uses_current_parts_and_rejects_self(self):
        w = self.window
        w.parts.setCurrentRow(0)
        w.boolean_other.setCurrentIndex(0)
        self.assertIsNone(w.measure_clearance())
        w.boolean_other.setCurrentIndex(1)
        first = w.measure_clearance()
        w.project.change(lambda d: d['solids'][1].update(position=[500, 0, 0]))
        moved = w.measure_clearance()
        w.project.undo()
        self.assertIn('Box separation:', first)
        self.assertNotEqual(first, moved)
        self.assertEqual(first, w.measure_clearance())

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = MakerWindow()
        self.window.project = smart_barrier()
        self.window.refresh(True)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.timer.stop()
        self.window.animation_timer.stop()
        self.window.project.saved_revision = self.window.project.data['revision']
        self.window.close()
        self.app.processEvents()

    def test_motor_program_reports_wired_pwm_readings_in_code_view(self):
        w = self.window
        w.project = MakerProject.load(Path(__file__).parent / 'fixtures/motor-driver.sparkmaker')
        w.refresh(True); w.go('Code')
        w.run_code()
        self.assertIn('speed=0.502', w.code_feedback.toPlainText())
        self.assertIn('mode=forward', w.code_feedback.toPlainText())
        source = w.code_editor.toPlainText().replace('D2 high', 'D2 low').replace('D3 low', 'D3 high')
        w.code_editor.setPlainText(source); w.run_code()
        self.assertIn('speed=-0.502', w.code_feedback.toPlainText())
        self.assertIn('mode=reverse', w.code_feedback.toPlainText())

    def test_edit_existing_joint_updates_document_and_can_undo(self):
        w = self.window; w.go('Test'); w.joints.setCurrentRow(0)
        original = w.project.data['robot']['joints'][0]['origin'][:]
        w.joint_name.setText('Lid hinge'); w.joint_origin[0].setValue(12); w.joint_max.setValue(75)
        w.edit_joint()
        self.assertEqual(w.project.data['robot']['joints'][0]['name'], 'Lid hinge')
        self.assertEqual(w.project.data['robot']['joints'][0]['origin'][0], 12)
        self.assertEqual(w.project.data['robot']['joints'][0]['limits'], [0,75])
        w.undo(); w.undo(); self.assertEqual(w.project.data['robot']['joints'][0]['origin'], original)

    def test_animation_scrub_moves_real_geometry_and_roundtrips(self):
        w = self.window; w.go('Animate')
        w.animation_start.setValue(0); w.animation_end.setValue(90); w.animation_duration.setValue(2)
        w.save_animation(); w.animation_timeline.setValue(0); w.show_animation(0)
        before = w.animation_view.meshes[1].bounds()
        w.animation_timeline.setValue(1000)
        after = w.animation_view.meshes[1].bounds()
        self.assertGreater(after[2][1], before[2][1]+50)
        self.assertTrue(checkpoint(w.project,'mechanisms-motion','animation')[0])
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'animated.sparkmaker'; w.project.save(path)
            restored = MakerProject.load(path)
            self.assertEqual(restored.data['extensions']['animation'], w.project.data['extensions']['animation'])

    def test_deleting_animated_joint_removes_dangling_animation(self):
        w = self.window; w.save_animation(); w.joints.setCurrentRow(0); w.remove_joint()
        self.assertNotIn('animation', w.project.data['extensions'])
        validate_project(w.project.data)

    def test_course_uses_canonical_progress_and_spark_next_step(self):
        w = self.window; w.course_picker.setCurrentIndex(0); w.course_steps.setCurrentRow(0)
        w.check_lesson()
        self.assertIn('barrier:shape', w.project.data['courses']['completed'])
        self.assertIn('1/5', w.spark_guide.text())
        w.next_lesson(); self.assertEqual(w.current_lesson()['id'], 'wire')
        self.assertEqual(w.current_page(), 'Learn')

    def test_unsaved_code_is_in_recovery_and_theme_persists(self):
        w = self.window
        source = 'set angle to 30\nservo D9 to angle\n'
        w.code_editor.setPlainText(source); w.save_recovery()
        restored = MakerProject.load(w.recovery_path)
        self.assertEqual(restored.data['code']['source'], source)
        w.keep_code(); w.theme_picker.setCurrentIndex(w.theme_picker.findData('midnight'))
        self.assertEqual(w.project.data['appearance']['theme'], 'midnight')
        self.assertEqual(w.project.data['code']['source'], source)

    def test_navigation_preserves_unsaved_code_before_custom_theme_edits(self):
        w = self.window; w.go('Code')
        source = 'set angle to 60\nservo D9 to angle\n'
        w.code_editor.setPlainText(source)
        w.go('Customize')
        w.change(lambda d: d['appearance'].update(customColors={'bg':'#10151c','text':'#f6f8ff','stage_bg':'#131a23'}))
        self.assertEqual(w.project.data['code']['source'],source)
        self.assertEqual(w.project.data['appearance']['customColors']['bg'],'#10151c')
        self.assertIn('Meets',w.theme_contrast.text())
        with self.assertRaises(ProjectError):
            w.project.change(lambda d: d['appearance']['customColors'].update(bg='url(secret)'))

    def test_active_course_and_portable_appearance_restore_in_native_controls(self):
        w = self.window
        w.project = course_starter('sketch-shape')
        w.project.change(lambda d: d['appearance'].update(theme='midnight', customColors={'bg':'#10151c','text':'#f6f8ff'}, fontScale=1.15, reducedMotion=True))
        w.refresh()
        self.assertEqual(w.current_course()['id'], 'sketch-shape')
        self.assertEqual(w.theme_scale.currentData(), 1.15)
        self.assertTrue(w.reduce_motion.isChecked())
        w.course_picker.setCurrentIndex(w.course_picker.findData('print-build'))
        self.assertEqual(w.project.data['courses']['active'], 'print-build')
        w.theme_picker.setCurrentIndex(w.theme_picker.findData('daylight'))
        self.assertNotIn('customColors', w.project.data['appearance'])


class CourseDataTests(unittest.TestCase):
    def test_kinematic_preview_cannot_complete_physics_checkpoint(self):
        from types import SimpleNamespace
        preview = SimpleNamespace(physics=False, checks=lambda:[{'passed':True}])
        self.assertFalse(checkpoint(smart_barrier(),'barrier','test',preview,saved=True)[0])

    def test_all_six_tracks_have_real_valid_starters_and_checkpoints(self):
        # Two capstones (barrier, rover) plus six skill tracks.
        self.assertEqual(len(COURSES),8)
        self.assertEqual([c['id'] for c in COURSES][:2],['barrier','rover'])
        self.assertEqual(sum(len(c['steps']) for c in COURSES),30)
        for course in COURSES:
            project = course_starter(course['id'])
            validate_project(project.data)
            for step in course['steps']:
                self.assertTrue(step['instruction']); self.assertTrue(step['hint'])
                passed, message = checkpoint(project,course['id'],step['id'])
                self.assertNotEqual(message,'This checkpoint is not available.')

    def test_legacy_progress_still_reads_without_changing_document(self):
        project = smart_barrier().data
        project['courses']['completed'] = ['barrier/design']
        self.assertTrue(completed(project,'barrier','shape'))
        self.assertEqual(project['courses']['completed'], ['barrier/design'])

    def test_web_curriculum_json_is_identical(self):
        import json
        data = json.loads((Path(__file__).parents[1]/'sparky/maker/course_data.json').read_text())
        self.assertEqual(data,COURSES)

    def test_invalid_animation_is_rejected_before_replacing_project(self):
        p = smart_barrier(); before = p.data['revision']
        with self.assertRaises(ProjectError):
            p.change(lambda d: d['extensions'].update(animation={'jointId':'missing','duration':3,'start':0,'end':90}))
        self.assertEqual(p.data['revision'],before)


if __name__ == '__main__':
    unittest.main()
