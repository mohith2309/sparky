"""Home: pick up where you left off, or start something new."""
from datetime import datetime
import json
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QProgressBar, QPushButton, QSizePolicy,
                             QVBoxLayout, QWidget)

from ...ide import mascot
from ...ide.projects import atomic_write, user_root
from ..ui import compact, text
from ..viewport import OrbitViewport
from ..courses import COURSES
from ..widgets import KindTile, PartCard
from ..workflow import KINDS, path_of, stages
from .common import art, button, scroll, section


class Picture(QLabel):
    """An illustration that keeps its shape as the layout changes."""

    def __init__(self, name, height):
        super().__init__()
        self.source = art(name)
        self.target = height
        self.setMinimumHeight(height)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(height)
        self._width = 0

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.source.isNull() or self.width() == self._width:
            return
        self._width = self.width()
        ratio = self.devicePixelRatioF()
        image = self.source.scaled(round(self.width() * ratio), round(self.target * ratio), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        image.setDevicePixelRatio(ratio)
        self.setPixmap(image)


HOME_KINDS = (('gadget', 'My gadget', ('Level 1', '20 min')), ('part', 'My part', ('Level 1', '20 min')),
              ('animation', 'My animation', ('Level 2', '30 min')), ('rover', 'My rover', ('Level 3', '1 hour')),
              ('machine', 'My machine', ('Level 3', '1 hour')))
HOME_COURSES = (('first-light', 'course-circuits-signals.png', '5 minutes · start here'),
                ('barrier', 'course-barrier.png', 'A knob that moves an arm'), ('rover', 'course-rover.png', 'A car that sees walls'))


class HomePage:
    def start_page(self):
        """What will you make? Pictures first, then yesterday's work, then learning."""
        page = QWidget()
        page.setObjectName('MakerPage')
        layout = QVBoxLayout(page)
        layout.setContentsMargins(40, 26, 40, 22)
        layout.setSpacing(18)
        top = QHBoxLayout()
        words = QVBoxLayout()
        words.setSpacing(2)
        self.home_greeting = text('What will you make?', 'MakerDisplay')
        words.addWidget(self.home_greeting)
        words.addWidget(text('Pick a picture. Spark helps you all the way.', 'MakerLead'))
        top.addLayout(words, 1)
        note = text('✓  Works fully on screen. Real parts are optional.', 'MakerBadge', False)
        top.addWidget(note, 0, Qt.AlignmentFlag.AlignBottom)
        top.addWidget(compact(button('Open…', self.open, 'MakerQuiet')), 0, Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(top)

        self.start_grid = QGridLayout()
        self.start_grid.setSpacing(14)
        self.start_cards = []
        for key, name, meta in HOME_KINDS:
            tile = KindTile(KINDS[key]['title'], KINDS[key]['detail'], meta, art(f'kind-{key}.png'))
            tile.clicked.connect(lambda _checked=False, k=key, n=name: self.build_with_spark(k, n))
            self.focus_targets['home-' + key] = tile
            self.start_cards.append(tile)
        self.kind_tiles = self.start_cards
        for index, widget in enumerate(self.start_cards):
            self.start_grid.addWidget(widget, 0, index)
        layout.addLayout(self.start_grid)

        lower = QHBoxLayout()
        lower.setSpacing(28)
        keep = QVBoxLayout()
        keep.setSpacing(8)
        keep.addWidget(section('KEEP GOING'))
        bench = QFrame()
        bench.setObjectName('MakerCard')
        row = QHBoxLayout(bench)
        row.setContentsMargins(10, 10, 14, 10)
        row.setSpacing(14)
        self.project_preview = OrbitViewport(compact=True)
        self.project_preview.setFixedSize(150, 96)
        row.addWidget(self.project_preview)
        about = QVBoxLayout()
        about.setSpacing(2)
        self.current_title = text('', 'MakerTitle')
        about.addWidget(self.current_title)
        self.current_details = text('', 'MakerCaption')
        about.addWidget(self.current_details)
        self.current_progress = QProgressBar()
        self.current_progress.setObjectName('MakerProgress')
        self.current_progress.setTextVisible(False)
        self.current_progress.setFixedHeight(6)
        about.addWidget(self.current_progress)
        row.addLayout(about, 1)
        row.addWidget(compact(button('Keep going →', self.continue_project), True))
        self.bench_card = bench
        keep.addWidget(bench)
        self.recent_rows = QVBoxLayout()   # Real buttons, so a mouse, a keyboard and a screen reader can all open them.
        self.recent_rows.setSpacing(2)
        keep.addLayout(self.recent_rows)
        self.recent_empty = text('Projects you make show up here. Sparky saves them as you go.', 'MakerCaption')
        keep.addWidget(self.recent_empty)
        finished = QHBoxLayout()
        finished.setSpacing(4)
        finished.addWidget(text('Open a finished one:', 'MakerCaption', False))
        finished.addWidget(compact(button('Smart barrier', self.load_barrier, 'MakerQuiet')))
        finished.addWidget(compact(button('Obstacle rover', self.load_rover, 'MakerQuiet')))
        finished.addStretch(1)
        self.recover_button = compact(button('Recover last autosave', self.recover, 'MakerQuiet'))
        self.recover_button.setVisible(self.recovery_path.exists())
        finished.addWidget(self.recover_button)
        keep.addLayout(finished)
        keep.addStretch(1)
        lower.addLayout(keep, 3)

        learn = QVBoxLayout()
        learn.setSpacing(8)
        learn.addWidget(section('LEARN BY MAKING'))
        self.course_cards = []
        for course_id, image, meta in HOME_COURSES:
            title = 'First light: make a light blink' if course_id == 'first-light' else next(c for c in COURSES if c['id'] == course_id)['title']
            card_ = PartCard(title, meta, art(image))
            card_.clicked.connect(lambda _checked=False, c=course_id: self.open_course(c))
            self.course_cards.append(card_)
            learn.addWidget(card_)
        self.learning_summary = text('', 'MakerCaption')
        learn.addWidget(self.learning_summary)
        learn.addStretch(1)
        lower.addLayout(learn, 2)
        layout.addLayout(lower)

        code = QHBoxLayout()
        code.setSpacing(2)
        self.code_line = text('Just want to code?', 'MakerCaption', False)
        code.addWidget(self.code_line)
        self.code_line_button = compact(button('Open the Code Studio →', self.open_code_editor, 'MakerQuiet'))
        code.addWidget(self.code_line_button)
        code.addStretch(1)
        layout.addLayout(code)
        layout.addStretch(1)
        return scroll(page)

    def open_course(self, course_id):
        if course_id == 'first-light':
            self.build_with_spark('gadget', 'First light', first_light=True)
            return
        self.go('Learn')
        self.course_picker.setCurrentIndex(self.course_picker.findData(course_id))

    def continue_project(self):
        from ..workflow import next_step
        self.go(self.stage_page(next_step(self.project.data, self.simulation, self.rover_result, self.made)['stage']))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow_start()
        self.place_overlays()

    def reflow_start(self):
        if not hasattr(self, 'start_cards'):
            return
        columns = 5 if self.width() >= 1180 else 3 if self.width() >= 860 else 2
        if getattr(self, '_start_columns', None) == columns:
            return
        self._start_columns = columns
        for i, widget in enumerate(self.start_cards):
            self.start_grid.removeWidget(widget)
            self.start_grid.addWidget(widget, i // columns, i % columns)

    def recent_path(self):
        return user_root() / '.maker' / 'recent.json'

    def recent_projects(self):
        try:
            found = json.loads(self.recent_path().read_text())
            return [p for p in found if isinstance(p, str)][:8] if isinstance(found, list) else []
        except (OSError, ValueError):
            return []

    def remember_recent(self, path):
        path = str(path)
        if path.endswith('recovery.sparkmaker'):
            return
        recent = [path] + [p for p in self.recent_projects() if p != path]
        self.guard(lambda: (self.recent_path().parent.mkdir(parents=True, exist_ok=True), atomic_write(self.recent_path(), json.dumps(recent[:8]))))

    def open_recent(self, item):
        self.open_recent_path(item.data(Qt.ItemDataRole.UserRole))

    def open_recent_path(self, path):
        if self.confirm_replace():
            self.open_path(path)

    def refresh_home(self, d):
        self.current_title.setText(d['name'])
        used = {s for solid in d['solids'] for s in solid.get('operands', [])}
        parts = sum(1 for s in d['solids'] if s['id'] not in used)
        statuses = [s for s in stages(d, self.simulation, self.rover_result, self.made, self.circuit_now()) if s['onPath']]
        done = sum(1 for s in statuses if s['state'] == 'done')
        self.current_details.setText(f'{parts} part{"" if parts == 1 else "s"} · {len(d["circuit"]["components"])} electronics · {done} of {len(statuses)} done')
        self.current_progress.setRange(0, max(1, len(statuses)))
        self.current_progress.setValue(done)
        started = parts or d['circuit']['components'] or d['extensions'].get('plan')
        self.bench_card.setVisible(bool(started))
        done_courses = len(d['courses']['completed'])
        self.learning_summary.setText(f'{done_courses} checkpoint{"" if done_courses == 1 else "s"} done on this project. Each course ends in something that works.')
        self.project_preview.set_colors(self.colors)
        for widget in (self.code_line, self.code_line_button):
            widget.setVisible(self._code_opener is not None)
        while self.recent_rows.count():
            widget = self.recent_rows.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        shown = 0
        for path in self.recent_projects():
            if Path(path).exists() and path != str(self.project.path or '') and shown < 4:
                row = QPushButton(Path(path).stem.replace('-', ' ').capitalize() + '   ·   ' + datetime.fromtimestamp(Path(path).stat().st_mtime).strftime('%d %b, %H:%M'))
                row.setObjectName('MakerRow')
                row.setCursor(Qt.CursorShape.PointingHandCursor)
                row.setAccessibleName('Open ' + Path(path).stem.replace('-', ' '))
                row.clicked.connect(lambda _checked=False, p=path: self.open_recent_path(p))
                self.recent_rows.addWidget(row)
                shown += 1
        self.recent_empty.setVisible(shown == 0 and not started)
        self.reflow_start()
