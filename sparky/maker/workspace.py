"""The native Maker: one project on one path, from Plan to Make, with Spark always one line away."""
from copy import deepcopy
import json
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QAction, QColor, QKeySequence
from PyQt6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox,
                             QPushButton, QScrollArea, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ..ide import design, mascot
from ..ide.projects import atomic_write, user_root
from ..ide.theme import build_qss
from .cloud_panel import CloudPanel
from .courses import COURSES, completed, obstacle_rover, smart_barrier
from .geometry import GeometryEngine, kernel_available
from .icons import icon
from .pages.code import CodePage
from .pages.common import (ART, art, atomic_write_bytes, button, number_box, scroll, side_panel, three_split, wrap)
from .pages.design import DesignPage
from .pages.home import HomePage
from .pages.learn import LearnPage
from .pages.make import MakePage
from .pages.move import MovePage
from .pages.plan import PlanPage
from .pages.settings import SettingsPage
from .pages.testing import TestPage
from .pages.wire import WirePage
from .project import MakerProject, ProjectError, identifier, new_project, validate_project
from .robotics import physics_available
from .ui import compact, maker_qss, text
from .guide import GO, PRESS, Session, current as guide_current
from .widgets import PathBar, Spotlight, Toast, stage_colors
from .workflow import KINDS, STAGES, kind_of, live_circuit, next_step, stages

PAGES = ('Start', 'Plan', 'Design', 'Wire', 'Code', 'Move', 'Test', 'Make', 'Learn', 'Customize', 'Account')
ALIASES = {'Animate': 'Move'}


SPARK_MODES = (('guide', 'Guide me'), ('hints', 'Hints only'), ('quiet', 'Quiet'))


def _now():
    import time
    return time.monotonic()


class MakerWindow(HomePage, PlanPage, DesignPage, WirePage, CodePage, MovePage, TestPage, MakePage, LearnPage, SettingsPage, QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumSize(960, 640)
        self.resize(1380, 900)
        self.project = self.start_fresh(MakerProject())
        self.geometry = None
        self.simulation = None
        self.rover_result = None
        self.last_circuit = None
        self.exported = False
        self.made = set()
        self.colors = design.theme('daylight')
        self.scale = 1
        self.focus_targets = {}
        self.coach_note = ''
        self.spark_message = None
        self.spark_mode = self.settings().value('maker/sparkMode', 'guide')
        self.first_run_seen = self.settings().value('maker/firstRunSeen', 'false') == 'true'
        self.step_since = (None, 0.0)
        self._last_snapshot = 0.0
        self.guide_hidden = self.spark_mode == 'quiet'
        self.guide_skipped = set()
        self.guide_index = None
        self.guide_jump = True
        self.ran_code = False
        self.spotlight_target = None
        self._code_opener = None
        self.spark_worker = None
        self.tinted_tools = []
        self._refreshing = False
        self._autosave_revision = None
        self.recovery_path = user_root() / '.maker' / 'recovery.sparkmaker'
        self.body = QWidget()
        self.body.setObjectName('MakerBody')
        self.body.toast_bottom = lambda: self.coach.y()
        self.setCentralWidget(self.body)
        root = QVBoxLayout(self.body)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._app_bar())
        self.path = PathBar(STAGES)
        self.path.chosen.connect(lambda key: self.go(self.stage_page(key)))
        for key, stage in self.path.buttons.items():
            self.focus_targets['stage-' + key] = stage
            stage.image = art(f'stage-{key}.png')
        root.addWidget(self.path)
        self.pages = QStackedWidget()
        root.addWidget(self.pages, 1)
        root.addWidget(self._coach_bar())
        self.status = Toast(self.body)
        self.spotlight = Spotlight(self.body)
        self.pages.addWidget(self.start_page())
        self.pages.addWidget(self.plan_page())
        self.pages.addWidget(self.design_page())
        self.pages.addWidget(self.wire_page())
        self.pages.addWidget(self.code_page())
        self.pages.addWidget(self.move_page())
        self.pages.addWidget(self.test_page())
        self.pages.addWidget(self.make_page())
        self.pages.addWidget(self.learn_page())
        self.pages.addWidget(self.customize_page())
        self.cloud_panel = CloudPanel(self.cloud_snapshot, self)
        self.cloud_panel.project_ready.connect(self.open_cloud_project)
        self.cloud_panel.appearance_ready.connect(self.apply_cloud_appearance)
        self.cloud_panel.status_changed.connect(self.tell)
        self.pages.addWidget(scroll(self.cloud_panel))
        self.pages.currentChanged.connect(self.page_changed)
        for shortcut, callback in [('Ctrl+S', self.save_now), ('Ctrl+O', self.open), ('Ctrl+Z', self.undo), ('Ctrl+Shift+Z', self.redo)]:
            self._shortcut(shortcut, callback)
        for number, (key, _title) in enumerate(STAGES, 1):
            self._shortcut(f'Ctrl+{number}', lambda k=key: self.go(self.stage_page(k)))
        self.timer = QTimer(self)
        self.timer.setInterval(20)
        self.timer.timeout.connect(self.tick)
        self.animation_timer = QTimer(self)
        self.animation_timer.setInterval(16)
        self.animation_timer.timeout.connect(self.animate_tick)
        self.animation_started = 0
        self.rover_timer = QTimer(self)
        self.rover_timer.setInterval(40)
        self.rover_timer.timeout.connect(self.rover_play_tick)
        self.autosave = QTimer(self)
        self.autosave.setInterval(5000)
        self.autosave.timeout.connect(self.save_recovery)
        self.autosave.timeout.connect(self.autosave_project)
        self.autosave.start()
        self.message_timer = QTimer(self)
        self.message_timer.setSingleShot(True)
        self.message_timer.timeout.connect(self.clear_message)
        self.stuck_timer = QTimer(self)
        self.stuck_timer.setInterval(15000)
        self.stuck_timer.timeout.connect(self.check_stuck)
        self.stuck_timer.start()
        self.refresh(fit=True)
        self.go('Start')

    def _shortcut(self, keys, callback):
        action = QAction(self)
        action.setShortcut(QKeySequence(keys))
        action.triggered.connect(lambda _checked=False: callback())
        self.addAction(action)

    def _app_bar(self):
        bar = QFrame()
        bar.setObjectName('MakerAppBar')
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 7, 14, 7)
        row.setSpacing(6)
        self.brand = QToolButton()
        self.brand.setObjectName('MakerBrand')
        self.brand.setText('Sparky')
        self.brand.setToolTip('Home')
        self.brand.setAccessibleName('Home')
        self.brand.setIconSize(QSize(24, 24))
        self.brand.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.brand.setIcon(self._brand_icon())
        self.brand.setCursor(Qt.CursorShape.PointingHandCursor)
        self.brand.clicked.connect(lambda _checked=False: self.go('Start'))
        row.addWidget(self.brand)
        row.addSpacing(6)
        self.rooms = QFrame()
        self.rooms.setObjectName('MakerRooms')
        rooms = QHBoxLayout(self.rooms)
        rooms.setContentsMargins(3, 3, 3, 3)
        rooms.setSpacing(2)
        maker_room = QPushButton('Maker')
        maker_room.setObjectName('MakerRoom')
        maker_room.setCheckable(True)
        maker_room.setChecked(True)
        maker_room.setAccessibleName('Maker room, open')
        rooms.addWidget(maker_room)
        self.studio_room = QPushButton('Code Studio')
        self.studio_room.setObjectName('MakerRoom')
        self.studio_room.setToolTip('Classic Sparky: drawing, games, music, Python and Arduino')
        self.studio_room.setAccessibleName('Open the Code Studio')
        self.studio_room.setCursor(Qt.CursorShape.PointingHandCursor)
        self.studio_room.clicked.connect(lambda _checked=False: self.open_code_editor())
        rooms.addWidget(self.studio_room)
        self.rooms.setVisible(False)
        row.addWidget(self.rooms)
        row.addSpacing(8)
        self.project_name = QLineEdit(self.project.data['name'])
        self.project_name.setObjectName('MakerProjectName')
        self.project_name.setAccessibleName('Project name')
        self.project_name.setMinimumWidth(120)
        self.project_name.setMaximumWidth(280)
        self.project_name.setCursorPosition(0)
        self.project_name.editingFinished.connect(self.rename_project)
        row.addWidget(self.project_name)
        self.save_state = text('', 'MakerSaved', False)
        row.addWidget(self.save_state)
        row.addStretch(1)
        self.alpha_badge = text('4.0 PREVIEW', 'MakerBadge', False)
        row.addWidget(self.alpha_badge)
        self.bar_tools = {}
        for key, glyph, label, tip, slot in (('undo', 'undo', '', 'Undo (Ctrl+Z)', self.undo), ('redo', 'redo', '', 'Redo (Ctrl+Shift+Z)', self.redo),
                                             ('learn', 'book', 'Learn', 'Courses', lambda: self.go('Learn')),
                                             ('cloud', 'cloud', 'Cloud', 'Cloud projects and your account', lambda: self.go('Account')),
                                             ('theme', 'moon', '', 'Light or dark', self.toggle_theme),
                                             ('settings', 'settings', '', 'Appearance', lambda: self.go('Customize'))):
            tool = QToolButton()
            tool.setObjectName('MakerBar')
            tool.setToolTip(tip)
            tool.setAccessibleName(tip)
            tool.setCursor(Qt.CursorShape.PointingHandCursor)
            tool.setIconSize(QSize(18, 18))
            if label:
                tool.setText(label)
                tool.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            tool.clicked.connect(lambda _checked=False, s=slot: s())
            row.addWidget(tool)
            self.bar_tools[key] = (tool, glyph)
        self.theme_toggle = self.bar_tools['theme'][0]
        self.theme_toggle.setVisible(False)
        self.bar_tools['settings'][0].setVisible(False)
        self.bar_tools['code-editor'] = (self.studio_room, None)
        menu = QMenu(self)
        for name, action in [('New project', self.new), ('Open project…', self.open), ('Save a copy…', self.save),
                             ('Saved versions', self.show_versions), (None, None), ('Light or dark', self.toggle_theme),
                             ('Appearance and text size', lambda: self.go('Customize'))]:
            if name is None:
                menu.addSeparator()
            else:
                menu.addAction(name, action)
        more = QToolButton()
        more.setObjectName('MakerBar')
        more.setAccessibleName('Project menu')
        more.setToolTip('Project')
        more.setMenu(menu)
        more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        more.setIconSize(QSize(18, 18))
        row.addWidget(more)
        self.bar_tools['more'] = (more, 'menu_dots')
        return bar

    @property
    def code_opener(self):
        return self._code_opener

    @code_opener.setter
    def code_opener(self, opener):
        self._code_opener = opener
        self.rooms.setVisible(opener is not None)

    def open_code_editor(self):
        if self._code_opener:
            self._code_opener()

    @staticmethod
    def _brand_icon():
        from PyQt6.QtGui import QIcon
        return QIcon(mascot.pixmap(24, 'happy'))

    def _coach_bar(self):
        """Spark: big, friendly and always here. One step at a time, pointing at the control."""
        self.coach = QFrame()
        self.coach.setObjectName('MakerCoach')
        stack = QVBoxLayout(self.coach)
        stack.setContentsMargins(14, 8, 14, 8)
        stack.setSpacing(6)
        self.ask_row = QWidget()
        ask = QVBoxLayout(self.ask_row)
        ask.setContentsMargins(100, 0, 0, 2)
        ask.setSpacing(4)
        self.ask_answer = text('', 'MakerBody2')
        self.ask_answer.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        ask.addWidget(self.ask_answer)
        self.ask_input = QLineEdit()
        self.ask_input.setAccessibleName('Ask Spark a question')
        self.ask_input.setPlaceholderText('Ask Spark anything about your project')
        self.ask_input.setMaxLength(400)
        self.ask_input.returnPressed.connect(self.ask_spark)
        ask.addWidget(self.ask_input)
        self.ask_row.hide()
        stack.addWidget(self.ask_row)
        row = QHBoxLayout()
        row.setSpacing(10)
        stack.addLayout(row)
        self.coach_face = QLabel()
        self.coach_face.setFixedSize(84, 84)
        self.coach_face.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.coach_face)
        self.coach_bubble = QFrame()
        self.coach_bubble.setObjectName('MakerBubble')
        words = QVBoxLayout(self.coach_bubble)
        words.setContentsMargins(14, 8, 14, 8)
        words.setSpacing(1)
        self.coach_title = text('', 'MakerEyebrow', False)
        words.addWidget(self.coach_title)
        self.coach_head = text('', 'MakerStep')
        words.addWidget(self.coach_head)
        self.spark_guide = text('', 'MakerSay')
        words.addWidget(self.spark_guide)
        self.spark_note = text('', 'MakerNote')
        self.spark_note.hide()
        words.addWidget(self.spark_note)
        row.addWidget(self.coach_bubble, 1)
        side = QVBoxLayout()
        side.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.coach_do = compact(button('Do it for me', self.guide_do))
        top.addWidget(self.coach_do)
        self.coach_action = compact(button('', self.coach_acted))
        self.coach_action.setObjectName('MakerPrimary')
        top.addWidget(self.coach_action)
        side.addLayout(top)
        small = QHBoxLayout()
        small.setSpacing(0)
        small.addStretch(1)
        self.coach_hint = compact(button('Hint', self.coach_hint_clicked))
        self.coach_hint.setObjectName('MakerQuiet')
        small.addWidget(self.coach_hint)
        self.coach_steps = compact(button('All steps', self.next_lesson))
        self.coach_steps.setObjectName('MakerQuiet')
        small.addWidget(self.coach_steps)
        self.coach_skip = compact(button('Skip', self.guide_skip))
        self.coach_skip.setObjectName('MakerQuiet')
        small.addWidget(self.coach_skip)
        self.coach_ask = compact(button('Ask Spark', self.toggle_ask))
        self.coach_ask.setObjectName('MakerQuiet')
        small.addWidget(self.coach_ask)
        self.coach_hide = compact(button('Hide', self.toggle_guide))
        self.coach_hide.setObjectName('MakerQuiet')
        small.addWidget(self.coach_hide)
        self.coach_hide.hide()   # Quiet in the mode menu does this now.
        self.mode_menu = QMenu(self)
        for key, label in SPARK_MODES:
            action = self.mode_menu.addAction(label, lambda k=key: self.set_spark_mode(k))
            action.setCheckable(True)
            action.setData(key)
        self.coach_mode = QToolButton()
        self.coach_mode.setObjectName('MakerBar')
        self.coach_mode.setAccessibleName('How much Spark helps')
        self.coach_mode.setMenu(self.mode_menu)
        self.coach_mode.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.coach_mode.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        small.insertWidget(0, self.coach_mode)
        side.addLayout(small)
        row.addLayout(side)
        return self.coach

    # ---- messages ----
    def tell(self, message, error=False):
        """Every message goes to Spark. Nothing floats over the work."""
        self.status.setText(message)
        self.spark_message = (message, error)
        self.message_timer.start(7000 if error else 4500)
        self.show_message()

    def show_message(self):
        if not hasattr(self, 'spark_note'):
            return
        message = self.spark_message
        self.spark_note.setVisible(message is not None)
        if message is not None:
            self.spark_note.setText(message[0])
            self.spark_note.setProperty('state', 'error' if message[1] else 'info')
            self.spark_note.style().unpolish(self.spark_note)
            self.spark_note.style().polish(self.spark_note)
            if message[1]:
                self.set_face('oops')

    def clear_message(self):
        self.spark_message = None
        self.update_guide()

    @staticmethod
    def settings():
        from PyQt6.QtCore import QSettings
        import os
        path = os.environ.get('SPARKY_SETTINGS_FILE')
        return QSettings(path, QSettings.Format.IniFormat) if path else QSettings('Sparky', 'Sparky')

    # ---- Spark's three modes ----
    def set_spark_mode(self, mode):
        self.spark_mode = mode
        self.guide_hidden = mode == 'quiet'
        self.settings().setValue('maker/sparkMode', mode)
        self.update_guide()

    def check_stuck(self):
        """In Hints only, a step that has not moved for a minute brings Spark back with one hint."""
        if self.spark_mode == 'hints' and self.step_since[0] is not None and _now() - self.step_since[1] >= 60:
            self.update_guide()

    def guard(self, function):
        try:
            return function()
        except (ValueError, OSError, KeyError) as exc:
            self.tell(str(exc), True)
            return None

    def place_overlays(self):
        if hasattr(self, 'status') and self.status.isVisible():
            self.status.place()

    def change(self, edit, fit=False):
        if self._refreshing:
            return

        def apply():
            if not self.project.change(edit):
                return
            self.timer.stop()
            self.animation_timer.stop()
            self.simulation = None
            self.refresh(fit=fit)
        self.guard(apply)

    # ---- moving around ----
    @staticmethod
    def stage_page(key):
        return dict(STAGES)[key]

    def go(self, name):
        self.pages.setCurrentIndex(PAGES.index(ALIASES.get(name, name)))
        self.path.setVisible(ALIASES.get(name, name) != 'Start')
        if name == 'Test' and kind_of(self.project.data) == 'rover':
            self.test_tabs.setCurrentIndex(1)

    def current_page(self):
        return PAGES[self.pages.currentIndex()]

    def page_changed(self, index):
        name = PAGES[index]
        if not self._refreshing:
            self.keep_code()
        self.path.select(name.lower())
        self.path.setVisible(name != 'Start')   # Home asks what to make; the path belongs to a project.
        tool, _glyph = self.bar_tools['learn']
        if name == 'Move' and self.geometry:
            self.select_joint(self.joints.currentRow())
        if name == 'Make':
            self.refresh_make()
        if name == 'Code':
            self.show_code_board(self.last_circuit)
        elif name != 'Wire':
            self.stop_code()
        self.update_guide()

    def show_me(self, focus):
        target = self.focus_targets.get(focus)
        if target is not None and target.isVisible():
            still = self.project.data['appearance'].get('reducedMotion', False)
            self.spotlight.show_on(target, self.colors['focus'], still)

    # ---- the coach ----
    def circuit_now(self):
        return live_circuit(self.project.data)

    def active_step(self):
        """The course step in progress, if a course is running and has steps left."""
        d = self.project.data
        course = next((c for c in COURSES if c['id'] == d['courses'].get('active')), None)
        if course is None:
            return None, None
        for index, step in enumerate(course['steps']):
            if not completed(d, course['id'], step['id']):
                return course, index
        return course, None

    def guide_session(self):
        bounds = {m.solid_id: m.bounds() for m in self.geometry.visible_meshes()} if self.geometry else {}
        return Session(self.current_page(), self.made, self.ran_code, self.simulation, self.rover_result, bounds, self.guide_skipped)

    def set_face(self, pose, mood='happy'):
        picture = art(f'spark-{pose}.png')
        size = round((84 if not self.guide_hidden else 40) * min(self.scale, 1.2))
        self.coach_face.setFixedSize(size, size)
        if picture.isNull():
            self.coach_face.setPixmap(mascot.pixmap(size // 2 - 8, mood))
            return
        ratio = self.devicePixelRatioF()
        scaled = picture.scaled(round(size * ratio), round(size * ratio), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        scaled.setDevicePixelRatio(ratio)
        self.coach_face.setPixmap(scaled)

    def update_guide(self, *_args):
        if not hasattr(self, 'test_summary'):
            return
        d = self.project.data
        circuit = self.circuit_now()
        statuses = stages(d, self.simulation, self.rover_result, self.made, circuit)
        self.path.set_statuses(statuses)
        course, index = self.active_step()
        page = self.current_page()
        self.coach_hint.setVisible(False)
        self.coach_steps.setVisible(course is not None)
        self.coach_do.setVisible(False)
        self.coach_do.setText('Do it for me')
        self.coach_skip.setVisible(False)
        self.coach_head.setVisible(not self.guide_hidden)
        label = dict(SPARK_MODES)[self.spark_mode]
        self.coach_mode.setText(label + '  ▾')
        for action in self.mode_menu.actions():
            action.setChecked(action.data() == self.spark_mode)
        self.coach_task = None
        self.coach_hide.setText('Show Spark' if self.guide_hidden else 'Hide')
        self.spotlight_target = None
        if course is not None and index is not None:
            step = course['steps'][index]
            self.coach_title.setText(f'{course["title"].upper()} · STEP {index + 1} OF {len(course["steps"])} · {index}/{len(course["steps"])} DONE')
            self.coach_head.setText(step['title'])
            self.spark_guide.setText(f'Spark · {index}/{len(course["steps"])} complete · Next: {step["title"]}. {step["instruction"]}')
            self.coach_hint.setVisible(True)
            wanted = ALIASES.get(step['workspace'], step['workspace'])
            self.coach_task = ('check', course, index) if wanted == page else ('go', wanted)
            self.coach_action.setText('Check my work' if wanted == page else f'Go to {wanted}')
            self.coach_action.setVisible(True)
            pose = 'point'
        else:
            pose = self.show_guide_step(d, statuses, circuit, course, page)
        if self.coach_note:
            self.spark_guide.setText(self.coach_note + '  ' + self.spark_guide.text())
            self.coach_note = ''
            pose = 'cheer'
        pose = self.first_run(page, course, pose)
        pose = self.hints_only(statuses, pose)
        self.set_face(pose)
        self.show_message()
        self.follow_target()

    def first_run(self, page, course, pose):
        """The very first time: a light that blinks in five minutes, or look around on your own."""
        task = self.coach_task
        if self.first_run_seen or page != 'Start' or course is not None or not (task and task[0] == 'step' and task[1]['id'] == 'kind'):
            return pose
        self.coach_title.setText('HI, I AM SPARK')
        self.coach_head.setText('Want to make a light blink?')
        self.spark_guide.setText('It takes 5 minutes, and I will show you every step.')
        self.coach_task = ('first-run',)
        self.coach_do.setText('I will look around')
        self.coach_do.setVisible(True)
        self.coach_action.setText("Let's go")
        self.coach_action.setVisible(True)
        self.coach_skip.setVisible(False)
        self.spotlight_target = None
        return 'wave'

    def finish_first_run(self):
        self.first_run_seen = True
        self.settings().setValue('maker/firstRunSeen', 'true')

    def hints_only(self, statuses, pose):
        """Hints only: quiet while things go well, back with one hint on a problem or after a minute stuck."""
        task = self.coach_task
        step = task[1]['id'] if task and task[0] == 'step' else None
        if step != self.step_since[0]:
            self.step_since = (step, _now())
        if self.spark_mode != 'hints' or step is None:
            return pose
        trouble = any(s['state'] == 'problem' for s in statuses if s['onPath'])
        if trouble or _now() - self.step_since[1] >= 60:
            return pose
        self.coach_title.setText('HINTS ONLY')
        self.coach_head.setText('All good so far.')
        self.spark_guide.setText('I will speak up if something goes wrong, or if you get stuck.')
        for widget in (self.coach_do, self.coach_action, self.coach_skip):
            widget.setVisible(False)
        self.spotlight_target = None
        return 'think'

    def show_guide_step(self, d, statuses, circuit, course, page):
        at = guide_current(d, self.guide_session())
        if at is None and (d['extensions'].get('plan') or {}).get('firstLight'):
            # The first win: two doors, make it real or go and pick something new.
            self.guide_index = None
            self.coach_title.setText('YOU DID IT')
            self.coach_head.setText('Your light blinks!')
            self.spark_guide.setText('Make it real with a real board, or go back Home and pick what to make next.')
            self.coach_task = ('doors',)
            self.coach_do.setText('Back to Home')
            self.coach_do.setVisible(True)
            self.coach_action.setText('Make it real')
            self.coach_action.setVisible(True)
            return 'cheer'
        if at is None:
            self.guide_index = None
            finished = all(s['state'] == 'done' for s in statuses if s['onPath'])
            advice = next_step(d, self.simulation, self.rover_result, self.made, circuit)
            self.coach_title.setText('ALL DONE' if finished else 'NEXT STEP')
            self.coach_head.setText('You did it!' if finished else 'Keep going')
            self.spark_guide.setText(advice['text'])
            self.coach_task = ('show', advice)
            self.coach_action.setText('Show me' if self.stage_page(advice['stage']) == page else advice['action'])
            self.coach_action.setVisible(not (finished and advice['focus'] is None))
            return 'cheer' if finished else 'think'
        index, step, total = at
        cheering = self.guide_index is not None and index > self.guide_index and not self.guide_jump
        self.guide_jump = False
        self.guide_index = index
        self.coach_title.setText(f'STEP {index + 1} OF {total} · {GO[step["stage"]].upper()}' if total > 1 else "LET'S START")
        self.coach_head.setText(('Nice! ' if cheering else '') + step['title'])
        self.spark_guide.setText(step['say'])
        wanted = GO[step['stage']]
        self.coach_task = ('step', step)
        here = wanted == page or step['id'].startswith('go-')
        self.coach_do.setVisible((step['do'] is not None or (here and step['target'] in PRESS)) and not self.guide_hidden)
        self.coach_skip.setVisible(index > 0 and not self.guide_hidden)
        self.coach_skip.setText('Finish' if index == total - 1 else 'Skip')
        self.coach_action.setVisible(not here or step['id'].startswith('go-'))
        self.coach_action.setText('Take me there')
        if here and not self.guide_hidden:
            self.spotlight_target = step['target']
        problem = any(s['state'] == 'problem' for s in statuses if s['onPath'])
        return 'cheer' if cheering else 'oops' if problem else 'wave' if index == 0 else 'point'

    def follow_target(self):
        target = self.focus_targets.get(self.spotlight_target)
        if target is None:
            self.spotlight.stop_following()
            return
        parent = target.parentWidget()
        while parent is not None:
            if isinstance(parent, QScrollArea):
                parent.ensureWidgetVisible(target, 8, 30)
                break
            parent = parent.parentWidget()
        self.spotlight.follow(target, self.colors['accent'], self.project.data['appearance'].get('reducedMotion', False))

    def guide_do(self):
        task = self.coach_task
        if task and task[0] == 'first-run':
            self.finish_first_run()
            self.update_guide()
            return
        if task and task[0] == 'doors':
            self.go('Start')
            return
        if not task or task[0] != 'step':
            return
        if task[1]['do'] is None:
            if task[1]['target'] in PRESS:
                self.focus_targets[task[1]['target']].click()
            return

        def run_step():
            self.cancel_command()
            task[1]['do'](self.project)
            self.simulation = None
            self.refresh(fit=True)
            self.circuit_canvas.fit_view()
        self.guard(run_step)

    def guide_skip(self):
        task = self.coach_task
        if task and task[0] == 'step':
            self.guide_skipped.add(task[1]['id'])
            self.guide_jump = True
            self.update_guide()

    def toggle_guide(self):
        self.set_spark_mode('guide' if self.guide_hidden else 'quiet')

    def coach_acted(self):
        task = self.coach_task
        if task is None:
            return
        if task[0] == 'first-run':
            self.finish_first_run()
            self.build_with_spark('gadget', 'First light', first_light=True)
            return
        if task[0] == 'doors':
            self.go('Make')
            return
        if task[0] == 'go':
            self.go(task[1])
        elif task[0] == 'step':
            self.go(GO[task[1]['stage']])
        elif task[0] == 'check':
            _kind, course, index = task
            self.course_picker.setCurrentIndex(self.course_picker.findData(course['id']))
            self.course_steps.setCurrentRow(index)
            self.check_lesson()
        else:
            advice = task[1]
            self.go(self.stage_page(advice['stage']))
            if advice['focus']:
                QTimer.singleShot(60, lambda: self.show_me(advice['focus']))

    def toggle_ask(self):
        self.ask_row.setVisible(not self.ask_row.isVisible())
        if self.ask_row.isVisible():
            self.ask_input.setFocus()

    def ask_spark(self):
        from ..ide.ai import AIWorker, provider_config
        from ..ide.classroom import blocked
        from ..ide.prefs import open_settings
        from .spark import SYSTEM, connected, local_answer, summary
        question = self.ask_input.text().strip()
        if not question or (self.spark_worker and self.spark_worker.isRunning()):
            return
        self.ask_input.clear()
        d = self.project.data
        circuit = self.circuit_now()
        advice = next_step(d, self.simulation, self.rover_result, self.made, circuit)
        settings = open_settings()
        config = provider_config(settings)
        if not connected(config) or settings.value('offline', False, type=bool) or blocked(settings, 'ai'):
            self.ask_answer.setText(local_answer(question, advice))
            return
        statuses = stages(d, self.simulation, self.rover_result, self.made, circuit)
        self.ask_answer.setText('Thinking…')
        self.spark_reply = ''
        self.spark_worker = AIWorker(config, SYSTEM, [{'role': 'user', 'content': question + '\n\nMy project:\n' + summary(d, statuses)}], self)
        self.spark_worker.chunk.connect(self.spark_chunk)
        self.spark_worker.failed.connect(lambda _message: self.ask_answer.setText(local_answer(question, advice)))
        self.spark_worker.start()

    def spark_chunk(self, words):
        self.spark_reply += words
        self.ask_answer.setText(self.spark_reply)

    def coach_hint_clicked(self):
        course, index = self.active_step()
        if course is not None and index is not None:
            self.tell('Spark: ' + course['steps'][index]['hint'])

    # ---- one refresh for the whole window ----
    def apply_theme(self, d):
        p = design.theme(d['appearance']['theme'])
        p.update(d['appearance'].get('customColors', {}))
        p['accent'] = d['appearance']['accent']
        # Recompute accent derivatives with contrast-aware readable text.
        for key in ('accent_hover', 'accent_text', 'accent_soft'):
            p.pop(key, None)
        p = design.complete(p)

        def luminance(color):
            c = QColor(color)
            values = [c.redF(), c.greenF(), c.blueF()]
            values = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in values]
            return sum(v * w for v, w in zip(values, [.2126, .7152, .0722]))
        levels = sorted([luminance(p['bg']), luminance(p['text'])])
        ratio = (levels[1] + .05) / (levels[0] + .05)
        self.theme_contrast.setText(f'Main text on background: {ratio:.1f}:1. ' + ('Meets the 4.5:1 target for normal text.' if ratio >= 4.5 else 'Choose lighter text or a darker background (or the reverse) so text stays readable.'))
        scale = d['appearance'].get('fontScale', 1)
        changed = (p, scale) != (self.colors, self.scale) or not self.styleSheet()
        self.colors, self.scale = p, scale
        if changed:
            self.setStyleSheet(build_qss(p, scale) + maker_qss(p, scale))
            self.cloud_panel.set_colors(p, scale)
            self.path.set_colors(p, scale)
            for tool, glyph in self.bar_tools.values():
                if glyph:
                    tool.setIcon(icon(glyph, p['muted'], 18))
            for tool in self.tinted_tools:
                tool.setIcon(icon(tool.icon_name, p['text'], 22, disabled=p['faint']))
            self.ribbon.scale = scale
            self.ribbon.fit()
            self.history_delegate.colors, self.history_delegate.scale = p, scale
            for card_ in [*self.part_tiles.values(), *self.course_cards]:
                card_.colors, card_.scale = p, scale
                card_.setFixedHeight(round(84 * scale))
            for tile in self.kind_tiles:
                tile.colors, tile.scale = p, scale
                tile.setFixedHeight(round(246 * scale))
            self.report_delegate.colors, self.report_delegate.scale = p, scale
            self.code_editor.set_colors(p, scale)
            self.sketcher.set_colors(p)
            self.circuit_canvas.colors = p
            self.code_board.colors = p
            self.animation_timeline.colors, self.animation_timeline.scale = p, scale
            for view in (self.viewport, self.machine_view, self.animation_view):
                view.set_colors(p)
        dark = design.is_dark(p)
        self.theme_toggle.setIcon(icon('sun' if dark else 'moon', p['muted'], 18))
        self.theme_toggle.setToolTip('Light mode' if dark else 'Dark mode')
        self.theme_toggle.setText('')
        motion = d['appearance'].get('reducedMotion', False)
        for view in (self.viewport, self.machine_view, self.animation_view):
            view.reduced_motion = motion

    def show_save_state(self):
        project = self.project
        self.setWindowTitle(project.data['name'] + ' — Sparky Maker')
        self.save_state.setText(('Saving…' if project.dirty else '✓ Saved') if project.path else 'Saving…' if project.dirty else 'Saves as you go')

    def refresh(self, fit=False):
        self._refreshing = True
        old_part = self.parts.currentRow()
        d = self.project.data
        if self.project_name.text() != d['name']:
            self.project_name.setText(d['name'])
            self.project_name.setCursorPosition(0)
        self.project_name.setFixedWidth(min(280, max(120, self.project_name.fontMetrics().horizontalAdvance(d['name']) + 34)))
        self.show_save_state()
        self.apply_theme(d)
        self.theme_picker.setCurrentIndex(self.theme_picker.findData(d['appearance']['theme']))
        self.theme_scale.setCurrentIndex(self.theme_scale.findData(d['appearance'].get('fontScale', 1)))
        self.reduce_motion.setChecked(d['appearance'].get('reducedMotion', False))
        course_index = self.course_picker.findData(d['courses'].get('active', 'barrier'))
        if course_index < 0:
            course_index = 0
        previous_row = self.course_steps.currentRow() if self.course_picker.currentIndex() == course_index else 0
        self.course_picker.blockSignals(True)
        self.course_picker.setCurrentIndex(course_index)
        self.course_picker.blockSignals(False)
        self.fill_course()
        self.course_steps.setCurrentRow(max(0, previous_row))
        self.refresh_parts(d)
        if self.code_editor.toPlainText() != d['code']['source']:
            self.code_editor.setPlainText(d['code']['source'])
        self.engine_tip = ('Open Cascade CAD' if kernel_available() else 'Basic geometry: rounding, cutting and joining need the CAD engine') + ' · ' + ('MuJoCo physics' if physics_available() else 'Kinematic preview: no gravity or collisions')
        self.alpha_badge.setToolTip(self.engine_tip)
        try:
            self.geometry = GeometryEngine(d).build()
            meshes = self.geometry.visible_meshes()
            self.viewport.set_meshes(meshes, fit)
            self.project_preview.set_meshes(meshes, True)
            self.machine_view.set_meshes(meshes, fit)
            self.animation_view.set_meshes(meshes, fit)
        except ValueError as exc:
            self.geometry = None
            for view in (self.project_preview, self.viewport, self.machine_view, self.animation_view):
                view.set_meshes([])
            self.tell(str(exc), True)
        self.parts.setCurrentRow(min(max(0, old_part), self.parts.count() - 1))
        self.select_part(self.parts.currentRow())
        self.refresh_wire(d, fit)
        self.refresh_move(d)
        self.refresh_test(d, fit)
        self.refresh_plan(d)
        self.refresh_home(d)
        if self.current_page() == 'Make':
            self.refresh_make()
        else:
            self.refresh_make_marks()
        self.cloud_panel.update_current_project(d)
        self._refreshing = False
        self.update_guide()

    def refresh_make_marks(self):
        for mark, glyph in self.make_icons:
            mark.setPixmap(self.mark_pixmap(glyph))

    def mark_pixmap(self, glyph):
        from .icons import pixmap
        return pixmap(glyph, self.colors['muted'], 20)

    def reset_session(self):
        self.ran_code = False
        self.guide_skipped = set()
        self.guide_index = None
        self.guide_jump = True
        self.simulation = None
        self.rover_result = None
        self.exported = False
        self.made = set()
        self.timer.stop()
        self.animation_timer.stop()

    # ---- projects ----
    def cloud_snapshot(self):
        self.keep_code()
        return deepcopy(self.project.data)

    def open_cloud_project(self, data):
        candidate = MakerProject(data)
        if not self.confirm_replace():
            self.cloud_panel.tell('Opening canceled. Your local work and its saved cloud revision are preserved.')
            return
        candidate.saved_revision = -1
        self.project = candidate
        self.reset_session()
        self.guard(lambda: self.cloud_panel.record_opened(data))
        self.refresh(True)
        self.go('Design')
        self.save_recovery()
        self.tell('Opened your cloud project. Save a local file to keep an offline backup.')

    def apply_cloud_appearance(self, appearance):
        self.change(lambda data: data.update(appearance=deepcopy(appearance)))

    def rename_project(self):
        if self.project_name.text() != self.project.data['name']:
            self.change(lambda d: d.update(name=self.project_name.text()))

    def start_fresh(self, project):
        """A new project or example opens in the look the maker chose last (not always Daylight),
        with nothing to undo: Undo must not take an example apart or flip its colours."""
        key = self.settings().value('maker/theme')
        if key in design.THEMES and project.data['appearance'].get('theme') != key:
            look = {k: v for k, v in project.data['appearance'].items() if k != 'customColors'}
            project.data['appearance'] = dict(look, theme=key, accent=design.theme(key)['accent'])
        project.fresh_start()
        return project

    def confirm_replace(self):
        self.keep_code()
        if not self.project.dirty or self.autosave_project(quiet=False):
            return True
        answer = QMessageBox.question(self, 'Save your maker project?', 'Save your changes before opening another project?',
                                      QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Cancel:
            return False
        if answer == QMessageBox.StandardButton.Save:
            return self.save()
        return True

    def new(self):
        if not self.confirm_replace():
            return
        self.project = self.start_fresh(MakerProject())
        self.reset_session()
        self.refresh(True)
        self.go('Plan')

    def load_barrier(self):
        if not self.confirm_replace():
            return
        self.project = self.start_fresh(smart_barrier())   # Only looking: nothing to save until you change it.
        self.reset_session()
        self.refresh(True)
        self.fill_course()
        self.go('Design')
        self.tell('This is a finished barrier. Change anything you like.')

    def build_with_spark(self, kind, name, first_light=False):
        """A fresh project with Spark beside you from the first part to the last."""
        if not self.confirm_replace():
            return
        self.project = MakerProject(new_project(name))
        goals = [{'id': identifier(), 'text': goal, 'done': False} for goal in KINDS[kind]['goals']]
        plan = {'kind': kind, 'goal': '', 'goals': goals}
        if first_light:
            plan = {'kind': kind, 'goal': 'Make a light blink.', 'goals': [{'id': identifier(), 'text': 'It blinks', 'done': False}],
                    'firstLight': True}
        self.project.change(lambda d: d['extensions'].update(plan=plan))
        self.start_fresh(self.project)
        self.reset_session()
        self.refresh(True)
        self.fill_course()
        self.go('Wire' if first_light else 'Plan')

    def load_rover(self):
        if not self.confirm_replace():
            return
        self.project = self.start_fresh(obstacle_rover())   # Only looking: nothing to save until you change it.
        self.reset_session()
        self.refresh(True)
        self.fill_course()
        self.go('Test')
        self.test_tabs.setCurrentIndex(1)
        self.tell('The obstacle rover is ready. Run it, drag the obstacles, then change its code.')

    def open(self):
        if not self.confirm_replace():
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Open maker project', str(user_root()), 'Sparky maker (*.sparkmaker *.json)')
        if path:
            self.open_path(path)

    def open_path(self, path):
        def load():
            candidate = MakerProject.load(path)
            self.project = candidate
            self.reset_session()
            self.refresh(True)
            self.fill_course()
            self.remember_recent(path)
            self.continue_project()
            self.tell('Opened ' + candidate.data['name'])
        self.guard(load)

    def autosave_path(self):
        """A new project gets its own file in the Sparky folder the first time it changes."""
        from .workflow import safe_filename
        folder = user_root() / 'Maker'
        stem = safe_filename(self.project.data['name'], 'my-project')
        target, number = folder / (stem + '.sparkmaker'), 2
        while target.exists():
            target, number = folder / f'{stem}-{number}.sparkmaker', number + 1
        return target

    def autosave_project(self, quiet=True):
        """Save by itself: there is no Save button to forget. Earlier versions are kept every ten minutes."""
        self.keep_code()
        if not self.project.dirty:
            return True
        try:
            target = self.project.path
            if not target:
                target = self.autosave_path()
                if target.parent.is_symlink() or target.parent.parent.is_symlink():
                    raise ProjectError('The Sparky folder must not be a shortcut to somewhere else.')
                target.parent.mkdir(parents=True, exist_ok=True)
            keep = _now() - self._last_snapshot >= 600
            self.project.save(target, snapshot=keep)
            if keep:
                self._last_snapshot = _now()
            self.remember_recent(target)
            self.show_save_state()
            return True
        except (ValueError, OSError) as exc:
            if not quiet:
                self.tell('Could not save: ' + str(exc), True)
            self.save_state.setText('Not saved: ' + str(exc)[:60])
            return False

    def save_now(self):
        if self.autosave_project(quiet=False):
            self.tell('Saved.')

    def save(self):
        """Save a copy somewhere you choose. Sparky carries on in the copy."""
        self.keep_code()
        path, _ = QFileDialog.getSaveFileName(self, 'Save maker project', str(user_root() / (self.project.data['name'] + '.sparkmaker')), 'Sparky maker (*.sparkmaker)')
        if not path:
            return False
        try:
            self.project.save(path)
            self.remember_recent(path)
            self.refresh()
            self.tell('Saved a copy. Sparky keeps saving there now.')
            return True
        except (ValueError, OSError) as exc:
            self.tell(str(exc), True)
            return False

    def undo(self):
        if self.project.undo():
            self.simulation = None
            self.timer.stop()
            self.refresh(True)

    def redo(self):
        if self.project.redo():
            self.simulation = None
            self.timer.stop()
            self.refresh(True)

    def show_versions(self):
        path = self.project.path
        if path is None:
            self.tell('Save this project first. Later saves keep the previous version.')
            return
        history = path.parent / ('.' + path.name + '.history')
        if history.is_symlink():
            self.tell('Project history must be a regular folder.', True)
            return
        versions = sorted((p for p in history.glob('*.json') if not p.is_symlink()), key=lambda p: p.stat().st_mtime, reverse=True)[:100]
        if not versions:
            self.tell('There are no earlier saved versions yet.')
            return
        labels = [f'{datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")} · {i+1}' for i, p in enumerate(versions)]
        label, ok = QInputDialog.getItem(self, 'Saved maker versions', 'Restore a previous version as a new edit (Undo remains available):', labels, 0, False)
        if not ok:
            return

        def restore():
            previous = MakerProject.load(versions[labels.index(label)]).data
            if previous['id'] != self.project.data['id']:
                raise ProjectError('This saved version belongs to another project.')
            self.project.change(lambda d: (d.clear(), d.update(previous)))
            self.simulation = None
            self.timer.stop()
            self.animation_timer.stop()
            self.refresh(True)
            self.fill_course()
            self.tell('Restored a previous version as an unsaved edit. Review it, then Save or Undo.')
        self.guard(restore)

    def save_recovery(self):
        source = self.code_editor.toPlainText()
        signature = (self.project.data['id'], self.project.data['revision'], source)
        if signature == self._autosave_revision:
            return
        candidate = deepcopy(self.project.data)
        candidate['code']['source'] = source
        try:
            validate_project(candidate)
            if self.recovery_path.is_symlink() or self.recovery_path.parent.is_symlink():
                raise ProjectError('Recovery folder must not be a shortcut.')
            atomic_write(self.recovery_path, json.dumps(candidate, allow_nan=False))
            self._autosave_revision = signature
        except (ValueError, OSError) as exc:
            self.tell('Autosave could not finish: ' + str(exc), True)

    def recover(self):
        if self.confirm_replace():
            self.open_path(self.recovery_path)
            self.project.path = None
            self.project.saved_revision = -1
            self.tell('Recovered a copy. Save it to your own project file.')

    def closeEvent(self, event):
        if self.confirm_replace():
            self.cloud_panel.shutdown()
            self.timer.stop()
            self.animation_timer.stop()
            self.autosave.stop()
            self.save_recovery()
            event.accept()
        else:
            event.ignore()
