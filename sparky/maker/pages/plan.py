"""Plan: say what you are making. The answer shapes the whole path and the checks at the end."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QButtonGroup, QCheckBox, QGridLayout, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from ..project import identifier
from ..ui import compact, text
from ..widgets import ChoiceTile
from ..workflow import KINDS, STAGES
from .common import art, button, scroll, section


class PlanPage:
    def plan_page(self):
        page = QWidget()
        page.setObjectName('MakerPage')
        outer = QHBoxLayout(page)
        outer.setContentsMargins(24, 28, 24, 28)
        column = QVBoxLayout()
        column.setSpacing(10)
        outer.addStretch(1)
        outer.addLayout(column, 10)
        outer.addStretch(1)
        column.addWidget(text('What are you making?', 'MakerDisplay'))
        column.addWidget(text('Pick one. Your path changes to fit, and you can always change your mind.', 'MakerLead'))
        tiles = QGridLayout()
        tiles.setSpacing(10)
        self.plan_tiles = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        for index, (key, kind) in enumerate(KINDS.items()):
            tile = ChoiceTile(kind['title'], kind['detail'], art(f'kind-{key}.png'))
            tile.toggled.connect(lambda checked, k=key: checked and not self._refreshing and self.choose_kind(k))
            group.addButton(tile)
            self.plan_tiles[key] = tile
            tiles.addWidget(tile, 0, index)
        host = QWidget()
        host.setLayout(tiles)
        self.focus_targets['plan-kind'] = host
        column.addWidget(host)
        self.plan_path = text('', 'MakerCaption')
        column.addWidget(self.plan_path)
        column.addWidget(section('WHAT SHOULD IT DO?'))
        self.plan_goal = QLineEdit()
        self.plan_goal.setAccessibleName('What should it do?')
        self.plan_goal.setPlaceholderText('In one sentence. For example: a barrier that lifts when I turn a knob.')
        self.plan_goal.setMaxLength(300)
        self.plan_goal.editingFinished.connect(self.save_goal)
        self.focus_targets['plan-goal'] = self.plan_goal
        column.addWidget(self.plan_goal)
        column.addWidget(section('HOW WILL YOU KNOW IT WORKS?'))
        column.addWidget(text('These become your own checks on the Test page.', 'MakerCaption'))
        self.plan_goals = QListWidget()
        self.plan_goals.setAccessibleName('Your checks')
        self.plan_goals.setMaximumHeight(130)
        column.addWidget(self.plan_goals)
        add = QHBoxLayout()
        self.plan_new_goal = QLineEdit()
        self.plan_new_goal.setAccessibleName('New check')
        self.plan_new_goal.setPlaceholderText('Add a check of your own')
        self.plan_new_goal.setMaxLength(120)
        self.plan_new_goal.returnPressed.connect(self.add_goal)
        add.addWidget(self.plan_new_goal, 1)
        add.addWidget(compact(button('Add', self.add_goal)))
        add.addWidget(compact(button('Remove', self.remove_goal)))
        column.addLayout(add)
        go = QHBoxLayout()
        self.plan_next = button('Start building →', self.start_building, 'MakerLarge')
        go.addWidget(self.plan_next)
        go.addStretch(1)
        column.addSpacing(6)
        column.addLayout(go)
        column.addStretch(1)
        return scroll(page)

    def plan(self):
        return self.project.data['extensions'].get('plan')

    def choose_kind(self, kind):
        def edit(d):
            plan = d['extensions'].get('plan')
            starters = [{'id': identifier(), 'text': goal, 'done': False} for goal in KINDS[kind]['goals']]
            if plan is None:
                d['extensions']['plan'] = {'kind': kind, 'goal': self.plan_goal.text().strip(), 'goals': starters}
            else:
                if not any(g['text'] not in KINDS[plan['kind']]['goals'] for g in plan.get('goals', [])):
                    plan['goals'] = starters    # keep anything the maker wrote; swap only the suggestions
                plan['kind'] = kind
        self.change(edit)

    def save_goal(self):
        goal = self.plan_goal.text().strip()
        if self.plan() is None:
            if goal:
                self.tell('Pick what you are making first.')
            return
        self.change(lambda d: d['extensions']['plan'].update(goal=goal))

    def add_goal(self):
        words = self.plan_new_goal.text().strip()
        if not words:
            return
        if self.plan() is None:
            self.tell('Pick what you are making first.')
            return
        self.plan_new_goal.clear()
        self.change(lambda d: d['extensions']['plan'].setdefault('goals', []).append({'id': identifier(), 'text': words, 'done': False}))

    def remove_goal(self):
        row = self.plan_goals.currentRow()
        if row >= 0:
            self.change(lambda d: d['extensions']['plan']['goals'].pop(row))

    def start_building(self):
        self.save_goal()
        from ..workflow import path_of
        following = [s for s in path_of(self.project.data) if s != 'plan']
        self.go(self.stage_page(following[0]))

    def refresh_plan(self, d):
        plan = d['extensions'].get('plan')
        self.plan_goal.setText(plan.get('goal', '') if plan else '')
        for key, tile in self.plan_tiles.items():
            tile.colors, tile.scale = self.colors, self.scale
            tile.setFixedHeight(round(176 * self.scale))
            tile.update()
        if plan:
            self.plan_tiles[plan['kind']].setChecked(True)
            names = dict(STAGES)
            self.plan_path.setText('Your path: ' + ' → '.join(names[s] for s in KINDS[plan['kind']]['stages']))
        else:
            self.plan_path.setText('')
        self.plan_goals.clear()
        for goal in (plan or {}).get('goals', []):
            self.plan_goals.addItem(('✓  ' if goal.get('done') else '') + goal['text'])
        self.plan_next.setEnabled(plan is not None)
