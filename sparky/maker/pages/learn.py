"""Learn: the course library. A running course lives in the coach bar, right beside the work."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QListWidget, QVBoxLayout

from ..courses import COURSES, checkpoint, completed, course_starter, progress_key
from ..ui import card, compact, text
from .common import art, button, section, side_panel, side_split, wrap


class LearnPage:
    def learn_page(self):
        left = QVBoxLayout()
        left.addWidget(text('Courses', 'MakerHeading'))
        left.addWidget(text('Each step is checked against your real project.', 'MakerCaption'))
        self.course_picker = QComboBox()
        self.course_picker.setAccessibleName('Course')
        for course in COURSES:
            self.course_picker.addItem(course['title'], course['id'])
        left.addWidget(self.course_picker)
        self.course_cover = QLabel()
        self.course_cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.course_cover)
        self.course_about = text('', 'MakerCaption')
        left.addWidget(self.course_about)
        left.addWidget(compact(button('Load this course’s starter project', self.load_course_starter), True))
        left.addWidget(button('Leave this course', self.leave_course, 'MakerQuiet'))
        left.addWidget(section('STEPS'))
        self.course_steps = QListWidget()
        self.course_steps.setAccessibleName('Course steps')
        left.addWidget(self.course_steps, 1)
        lesson, content = card()
        content.addWidget(text('THIS STEP', 'MakerEyebrow'))
        self.lesson_text = QLabel()
        self.lesson_text.setWordWrap(True)
        self.lesson_text.setObjectName('MakerTitle')
        content.addWidget(self.lesson_text)
        self.lesson_hint = QLabel()
        self.lesson_hint.setWordWrap(True)
        self.lesson_hint.setObjectName('MakerCaption')
        content.addWidget(self.lesson_hint)
        row = QHBoxLayout()
        row.addWidget(compact(button('Open this workspace', self.open_lesson_workspace), True))
        row.addWidget(compact(button('Spark, give me a hint', self.show_hint)))
        row.addWidget(compact(button('Check my work', self.check_lesson)))
        row.addStretch()
        content.addLayout(row)
        self.lesson_result = QLabel()
        self.lesson_result.setWordWrap(True)
        content.addWidget(self.lesson_result)
        main = QVBoxLayout()
        main.setContentsMargins(20, 20, 20, 20)
        main.addWidget(lesson)
        main.addStretch()
        self.course_picker.currentIndexChanged.connect(self.select_course)
        self.course_steps.currentRowChanged.connect(self.select_lesson)
        self.fill_course()
        return side_split(side_panel(left), wrap(main), [320, 780])

    def current_course(self):
        return COURSES[self.course_picker.currentIndex()]

    def select_course(self):
        course_id = self.course_picker.currentData()
        if not self._refreshing:
            self.change(lambda data: data['courses'].update(active=course_id))
        self.fill_course()

    def leave_course(self):
        self.change(lambda data: data['courses'].pop('active', None))
        self.tell('Course closed. Your progress stays with the project.')

    def current_lesson(self):
        course = self.current_course()
        row = self.course_steps.currentRow()
        return course['steps'][row] if 0 <= row < len(course['steps']) else course['steps'][0]

    def fill_course(self):
        self.course_steps.clear()
        course = self.current_course()
        cover = art(f'course-{course["id"]}.png')
        if not cover.isNull():
            self.course_cover.setPixmap(cover.scaledToWidth(240, Qt.TransformationMode.SmoothTransformation))
        self.course_about.setText(course.get('description', ''))
        for step in course['steps']:
            self.course_steps.addItem(('✓ ' if completed(self.project.data, course['id'], step['id']) else '') + step['title'])
        self.course_steps.setCurrentRow(0)

    def select_lesson(self, row):
        lesson = self.current_lesson()
        self.lesson_text.setText(lesson['instruction'])
        self.lesson_hint.clear()
        self.lesson_result.clear()
        self.update_guide()

    def show_hint(self):
        self.lesson_hint.setText('Spark: ' + self.current_lesson()['hint'])

    def open_lesson_workspace(self):
        self.go(self.current_lesson()['workspace'])

    def check_lesson(self):
        course, lesson = self.current_course(), self.current_lesson()
        if self.project.data['courses'].get('active') != course['id']:
            self.project.change(lambda d: d['courses'].update(active=course['id']))
        passed, evidence = checkpoint(self.project, course['id'], lesson['id'], self.simulation, not self.project.dirty and self.project.path is not None, self.exported, rover=self.rover_result)
        if passed:
            key = progress_key(course['id'], lesson['id'])
            if key not in self.project.data['courses']['completed']:
                self.project.change(lambda d: d['courses']['completed'].append(key))
            row = self.course_steps.currentRow()
            self.fill_course()
            self.course_steps.setCurrentRow(row)
        self.lesson_result.setText(('✓ ' if passed else 'Next: ') + evidence)
        self.coach_note = ('✓ ' if passed else '') + evidence
        self.update_guide()
        return passed

    def load_course_starter(self):
        course_id = self.current_course()['id']
        if not self.confirm_replace():
            return
        self.project = course_starter(course_id)
        self.project.saved_revision = self.project.data['revision']   # Only looking: nothing to save until you change it.
        self.reset_session()
        self.refresh(True)
        self.fill_course()
        self.go(self.current_course()['steps'][0]['workspace'])
        self.tell('Starter loaded. Spark will walk you through it, one step at a time.')

    def next_lesson(self):
        course = self.current_course()
        row = next((i for i, s in enumerate(course['steps']) if not completed(self.project.data, course['id'], s['id'])), len(course['steps']) - 1)
        self.course_steps.setCurrentRow(row)
        self.go('Learn')

    def show_context_hint(self):
        self.tell('Spark: ' + self.current_lesson()['hint'])
