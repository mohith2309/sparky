"""Home: pick up where you left off, or start something new."""
from datetime import datetime
import json
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ...ide import mascot
from ...ide.projects import atomic_write, user_root
from ..ui import compact, text
from ..viewport import OrbitViewport
from ..workflow import path_of, stages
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


class HomePage:
    def start_page(self):
        page = QWidget()
        page.setObjectName('MakerPage')
        layout = QVBoxLayout(page)
        layout.setContentsMargins(36, 26, 36, 30)
        layout.setSpacing(16)
        top = QHBoxLayout()
        top.setSpacing(16)
        self.home_mascot = QLabel()
        self.home_mascot.setPixmap(mascot.pixmap(64, 'happy'))
        top.addWidget(self.home_mascot)
        words = QVBoxLayout()
        words.setSpacing(2)
        self.home_greeting = text('', 'MakerDisplay')
        words.addWidget(self.home_greeting)
        words.addWidget(text('What will you make today?', 'MakerLead'))
        top.addLayout(words, 1)
        top.addWidget(button('New project', self.new, 'MakerLarge'), 0, Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(compact(button('Open…', self.open)), 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(top)

        hero = QFrame()
        hero.setObjectName('MakerHero')
        row = QHBoxLayout(hero)
        row.setContentsMargins(22, 18, 22, 18)
        row.setSpacing(22)
        self.project_preview = OrbitViewport(compact=True)
        self.project_preview.setFixedSize(300, 186)
        row.addWidget(self.project_preview)
        about = QVBoxLayout()
        about.setSpacing(6)
        about.addWidget(text('ON YOUR BENCH', 'MakerEyebrow'))
        self.current_title = text('', 'MakerHeading')
        about.addWidget(self.current_title)
        self.current_details = text('', 'MakerCaption')
        about.addWidget(self.current_details)
        self.current_next = text('', 'MakerBody2')
        about.addWidget(self.current_next)
        about.addStretch(1)
        actions = QHBoxLayout()
        actions.addWidget(compact(button('Keep going →', self.continue_project), True))
        self.recover_button = compact(button('Recover last autosave', self.recover))
        self.recover_button.setVisible(self.recovery_path.exists())
        actions.addWidget(self.recover_button)
        actions.addStretch(1)
        about.addLayout(actions)
        row.addLayout(about, 1)
        self.hero_art = Picture('hero-workbench.png', 190)
        row.addWidget(self.hero_art, 1)
        layout.addWidget(hero)

        layout.addWidget(section('GUIDED BUILDS'))
        self.start_grid = QGridLayout()
        self.start_grid.setSpacing(14)
        self.start_cards = []
        for image, title, detail, label, action in (
                ('starter-barrier.png', 'A smarter little barrier', 'A model, a circuit and a moving arm.', 'Build the barrier →', self.load_barrier),
                ('starter-rover.png', 'A rover that sees', 'Two motors, a sensor and your decisions.', 'Drive the rover →', self.load_rover),
                ('starter-idea.png', 'Your own idea', 'Start from a blank bench and a plan.', 'Start planning →', self.new)):
            box = QFrame()
            box.setObjectName('MakerCard')
            inner = QVBoxLayout(box)
            inner.setContentsMargins(16, 12, 16, 14)
            inner.setSpacing(4)
            inner.addWidget(Picture(image, 118))
            inner.addWidget(text(title, 'MakerTitle'))
            inner.addWidget(text(detail, 'MakerCaption'))
            inner.addSpacing(4)
            inner.addWidget(compact(button(label, action)))
            self.start_cards.append(box)
        for index, widget in enumerate(self.start_cards):
            self.start_grid.addWidget(widget, 0, index)
        layout.addLayout(self.start_grid)

        lower = QHBoxLayout()
        lower.setSpacing(24)
        recent = QVBoxLayout()
        recent.setSpacing(4)
        recent.addWidget(section('RECENT'))
        self.recent_list = QListWidget()
        self.recent_list.setAccessibleName('Recent projects')
        self.recent_list.setMaximumHeight(150)
        self.recent_list.itemActivated.connect(self.open_recent)
        self.recent_list.itemClicked.connect(self.open_recent)
        recent.addWidget(self.recent_list)
        self.recent_empty = text('Projects you save will show up here.', 'MakerCaption')
        recent.addWidget(self.recent_empty)
        recent.addStretch(1)
        lower.addLayout(recent, 3)
        learn = QVBoxLayout()
        learn.setSpacing(4)
        learn.addWidget(section('LEARN BY MAKING'))
        self.learning_summary = text('', 'MakerBody2')
        learn.addWidget(self.learning_summary)
        learn.addWidget(text('Short courses, checked against your real project.', 'MakerCaption'))
        learn.addSpacing(4)
        learn.addWidget(compact(button('Explore courses →', lambda: self.go('Learn'))))
        learn.addStretch(1)
        lower.addLayout(learn, 2)
        layout.addLayout(lower)
        layout.addStretch(1)
        return scroll(page)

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
        columns = 3 if self.width() >= 860 else 1
        if getattr(self, '_start_columns', None) == columns:
            return
        self._start_columns = columns
        for i, widget in enumerate(self.start_cards):
            self.start_grid.removeWidget(widget)
            self.start_grid.addWidget(widget, i // columns, i % columns)
        self.hero_art.setVisible(self.width() >= 1180)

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
        path = item.data(Qt.ItemDataRole.UserRole)
        if self.confirm_replace():
            self.open_path(path)

    def refresh_home(self, d):
        hour = datetime.now().hour
        self.home_greeting.setText('Good morning!' if hour < 12 else 'Good afternoon!' if hour < 18 else 'Good evening!')
        self.current_title.setText(d['name'])
        used = {s for solid in d['solids'] for s in solid.get('operands', [])}
        parts = sum(1 for s in d['solids'] if s['id'] not in used)
        done = sum(1 for s in stages(d, self.simulation, self.rover_result, self.made, self.circuit_now()) if s['onPath'] and s['state'] == 'done')
        self.current_details.setText(f'{parts} part{"" if parts == 1 else "s"} · {len(d["circuit"]["components"])} electronics · {done} of {len(path_of(d))} stages done')
        self.learning_summary.setText(f'{len(d["courses"]["completed"])} checkpoint{"" if len(d["courses"]["completed"]) == 1 else "s"} complete on this project')
        self.project_preview.set_colors(self.colors)
        self.recent_list.clear()
        for path in self.recent_projects():
            if Path(path).exists():
                item = QListWidgetItem(Path(path).stem + '   ·   ' + datetime.fromtimestamp(Path(path).stat().st_mtime).strftime('%d %b, %H:%M'))
                item.setData(Qt.ItemDataRole.UserRole, path)
                self.recent_list.addItem(item)
        self.recent_list.setVisible(self.recent_list.count() > 0)
        self.recent_empty.setVisible(self.recent_list.count() == 0)
        self.reflow_start()
