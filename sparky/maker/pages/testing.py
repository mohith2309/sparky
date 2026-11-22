"""Test: one run proves the wiring, the code and the machine, and shows the evidence."""
from copy import deepcopy
import math

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QListWidget, QListWidgetItem, QPlainTextEdit, QSlider, QStackedWidget, QTabWidget, QVBoxLayout

from ..code import run
from ..circuits import simulate
from ..courses import ARENAS, ROVER_ARENA
from ..project import ProjectError
from ..robotics import RobotSimulation
from ..rover import LIMITS as ROVER_LIMITS, checks as rover_checks, collides, resolve as rover_resolve, simulate_rover
from ..rover3d import arena_meshes, beam, body_centre, placed, start_ring, trail
from ..rover_view import RoverArena
from ..viewport import OrbitViewport
from ..widgets import ReportDelegate
from ..workflow import test_report
from ..ui import compact, text
from .common import art, button, section, side_panel, side_split, wrap


class TestPage:
    def test_page(self):
        side = QVBoxLayout()
        self.run_all_button = button('Run all tests', self.run_all_tests, 'MakerLarge')
        self.focus_targets['run-tests'] = self.run_all_button
        side.addWidget(self.run_all_button)
        self.test_summary = text('', 'MakerTitle')
        side.addWidget(self.test_summary)
        side.addWidget(section('WHAT WAS PROVEN'))
        self.report = QListWidget()
        self.report.setAccessibleName('Test results. Press Enter on a result to open what it checks.')
        self.report.setMouseTracking(True)
        self.report_delegate = ReportDelegate(self.report)
        self.report.setItemDelegate(self.report_delegate)
        self.report.itemActivated.connect(self.open_report_row)
        self.report.itemClicked.connect(self.open_report_row)
        self.focus_targets['test-report'] = self.report
        side.addWidget(self.report, 1)
        side.addWidget(section('CHECKS'))
        side.addWidget(text('Add checks for the hinge chosen on the Move page.', 'MakerCaption'))
        check_button = button('Add range and target checks', self.add_robot_checks)
        self.focus_targets['test-checks'] = check_button
        side.addWidget(check_button)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        self.machine_view = OrbitViewport()
        self.machine_view.empty_image = art('empty-test.png')
        self.machine_view.empty_text = 'Add parts and a hinge to test a machine'
        right.addWidget(self.machine_view, 1)
        row = QHBoxLayout()
        row.setContentsMargins(12, 6, 12, 2)
        for label, action in [('Run / pause', self.toggle_simulation), ('Step', self.tick), ('Reset', self.reset_simulation), ('Run checks', self.run_robot_checks)]:
            row.addWidget(button(label, action))
        row.addStretch(1)
        right.addLayout(row)
        self.timeline = QSlider(Qt.Orientation.Horizontal)
        self.timeline.setRange(0, 0)
        self.timeline.setAccessibleName('Replay recorded robot frames')
        self.timeline.valueChanged.connect(self.replay)
        right.addWidget(self._padded(self.timeline))
        self.robot_feedback = QPlainTextEdit()
        self.robot_feedback.setObjectName('MakerLog')
        self.robot_feedback.setReadOnly(True)
        self.robot_feedback.setMaximumHeight(92)
        right.addWidget(self._padded(self.robot_feedback))
        self.test_tabs = QTabWidget()
        self.test_tabs.setDocumentMode(True)
        self.test_tabs.tabBar().setDrawBase(False)
        self.test_tabs.tabBar().setElideMode(Qt.TextElideMode.ElideNone)
        self.test_tabs.tabBar().setExpanding(False)
        self.test_tabs.addTab(wrap(right), 'Machine')
        self.test_tabs.addTab(self.rover_tab(), 'Rover arena')
        return side_split(side_panel(side), self.test_tabs, [300, 800])

    @staticmethod
    def _padded(widget):
        layout = QVBoxLayout()
        layout.setContentsMargins(12, 2, 12, 4)
        layout.addWidget(widget)
        return wrap(layout)

    def rover_tab(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.arena = RoverArena()
        self.arena.edited.connect(self.edit_rover_settings)
        self.rover_view = OrbitViewport()
        self.rover_view.empty_text = 'Set up an arena to start driving'
        self.rover_view.azimuth, self.rover_view.elevation = -28, 34
        self.rover_view.selected.connect(self.pick_obstacle)
        self.rover_views = QStackedWidget()
        self.rover_views.addWidget(self.rover_view)
        self.rover_views.addWidget(self.arena)
        layout.addWidget(self.rover_views, 1)
        row = QHBoxLayout()
        row.setContentsMargins(12, 6, 12, 2)
        self.rover_setup = button('Set up an arena', self.setup_rover_arena)
        self.focus_targets['rover-setup'] = self.rover_setup
        row.addWidget(self.rover_setup)
        self.arena_picker = QComboBox()
        self.arena_picker.setAccessibleName('Which arena to drive in')
        for key, (name, about, _arena) in ARENAS.items():
            self.arena_picker.addItem(name, key)
            self.arena_picker.setItemData(self.arena_picker.count() - 1, about, Qt.ItemDataRole.ToolTipRole)
        self.arena_picker.activated.connect(lambda index: self.choose_arena(self.arena_picker.itemData(index)))
        row.addWidget(self.arena_picker)
        drive = compact(button('Drive', self.drive_rover), True)
        self.rover_buttons = [drive, button('Play again', self.play_rover), button('Add obstacle', self.add_obstacle), button('Remove selected', self.remove_obstacle)]
        for widget in self.rover_buttons:
            row.addWidget(widget)
        row.addStretch()
        self.rover_chase_button = button('Chase camera', self.toggle_chase, 'MakerQuiet')
        row.addWidget(self.rover_chase_button)
        self.rover_map_button = button('Edit the map', self.toggle_rover_map, 'MakerQuiet')
        row.addWidget(self.rover_map_button)
        layout.addLayout(row)
        self.rover_timeline = QSlider(Qt.Orientation.Horizontal)
        self.rover_timeline.setRange(0, 0)
        self.rover_timeline.setAccessibleName('Replay the recorded rover run')
        self.rover_timeline.valueChanged.connect(self.show_rover_frame)
        layout.addWidget(self._padded(self.rover_timeline))
        self.rover_feedback = QPlainTextEdit()
        self.rover_feedback.setObjectName('MakerLog')
        self.rover_feedback.setReadOnly(True)
        self.rover_feedback.setMaximumHeight(64)
        self.rover_feedback.setAccessibleName('Rover results')
        layout.addWidget(self._padded(self.rover_feedback))
        self.rover_chase = False
        return wrap(layout)

    def pick_obstacle(self, part):
        self.arena.selected = int(part[6:]) if part.startswith('block-') else -1
        self.arena.update()
        if not part.startswith('block-'):
            self.rover_view.selected_id = ''
            self.rover_view.update()

    def toggle_rover_map(self):
        showing = self.rover_views.currentIndex() == 0
        self.rover_views.setCurrentIndex(1 if showing else 0)
        self.rover_map_button.setText('Back to 3D' if showing else 'Edit the map')

    def toggle_chase(self):
        self.rover_chase = not self.rover_chase
        self.rover_chase_button.setText('Whole arena' if self.rover_chase else 'Chase camera')
        if not self.rover_chase:
            self.rover_view.azimuth, self.rover_view.elevation = -28, 34
            self.rover_view.fit()
        self.show_rover_frame(self.rover_timeline.value())

    def rover_scene(self):
        """Rebuild the arena and your rover's parts after an edit."""
        settings = self.rover_settings()
        self.rover_static, self.rover_body = [], []
        if settings is None:
            self.rover_view.floor = None
            self.rover_view.set_meshes([])
            return
        arena = settings['arena']
        self.rover_view.floor = (0, 0, arena['width'], arena['height'], 100)
        self.rover_static = arena_meshes(settings, QColor(self.colors['bg']).lightness() < 128)
        self.rover_body = self.geometry.visible_meshes() if self.geometry else []
        self.rover_centre = body_centre(self.rover_body) if self.rover_body else (0, 0)
        self.show_rover_frame(self.rover_timeline.value(), True)

    def show_rover_frame(self, index, fit=False):
        self.arena.set_frame(index)
        if not getattr(self, 'rover_static', None):
            return
        settings = self.rover_settings()
        result = self.rover_result
        if result and 0 <= index < len(result['frames']):
            frame = result['frames'][index]
            self.rover_view.overlay_lines = start_ring(settings) + trail(result['frames'], index) + beam(frame)
        else:
            start = settings['start']
            frame = {'x': start['x'], 'y': start['y'], 'heading': start['heading']}
            self.rover_view.overlay_lines = start_ring(settings)
        moved = placed(self.rover_body, self.rover_centre, frame['x'], frame['y'], frame['heading']) if self.rover_body else []
        view = self.rover_view
        view.set_meshes(self.rover_static + moved, fit)
        if self.rover_chase:
            h = math.radians(frame['heading'])
            view.center = [frame['x'], frame['y'], 40]
            view.radius, view.zoom, view.elevation = 620, 1, 24
            view.azimuth = math.degrees(math.atan2(-math.cos(h), -math.sin(h)))
            view.update()

    # ---- the report ----
    def refresh_report(self):
        d = self.project.data
        rows = test_report(d, self.simulation, self.rover_result, self.circuit_now())
        self.report.clear()
        for row in rows:
            item = QListWidgetItem(row['title'])
            item.setData(Qt.ItemDataRole.UserRole, row)
            self.report.addItem(item)
        failed = sum(1 for r in rows if r['state'] == 'fail')
        passed = sum(1 for r in rows if r['state'] == 'pass')
        self.test_summary.setText('Nothing to test yet' if not rows else
                                  f'{failed} failing' if failed else
                                  'Everything passes' if passed == len(rows) else f'{passed} of {len(rows)} proven')

    def open_report_row(self, item):
        row = item.data(Qt.ItemDataRole.UserRole)
        if 'goalId' in row:
            done = row['state'] != 'pass'

            def edit(d):
                goal = next(g for g in d['extensions']['plan']['goals'] if g['id'] == row['goalId'])
                goal['done'] = done
            self.change(edit)
        elif row['state'] == 'fail' and row['stage'] != 'test':
            self.go(self.stage_page(row['stage']))

    def run_all_tests(self):
        """Wiring and code are checked straight away, then every machine and rover run is recorded."""
        d = self.project.data
        self.keep_code()
        self.check_wiring()
        has_rover = d['extensions'].get('rover') is not None and any(t.get('kind', '').startswith('rover_') for t in d['robot']['tests'])
        has_machine = bool(d['robot']['joints']) and any(not t.get('kind', '').startswith('rover_') for t in d['robot']['tests'])
        if has_rover:
            self.test_tabs.setCurrentIndex(1)
            self.drive_rover()
        if has_machine:
            self.test_tabs.setCurrentIndex(0)
            self.reset_simulation()
            if self.guard(self.ensure_simulation):
                self.timer.start()
        self.refresh_report()
        self.update_guide()

    def add_robot_checks(self):
        row = self.joints.currentRow()
        if row < 0:
            self.tell('Add a hinge on the Move page first.')
            return
        joint = self.project.data['robot']['joints'][row]

        def edit(d):
            d['robot']['tests'].extend([{'name': joint['name'] + ' range', 'kind': 'angle_range', 'jointId': joint['id'], 'minimum': joint['limits'][0] - 3, 'maximum': joint['limits'][1] + 3},
                                        {'name': joint['name'] + ' reaches target', 'kind': 'reaches_angle', 'jointId': joint['id'], 'target': joint['limits'][1], 'tolerance': 5}])
        self.change(edit)

    # ---- the machine ----
    def ensure_simulation(self):
        if self.simulation is None:
            self.keep_code()
            self.simulation = RobotSimulation(self.project.data, self.geometry)
        return self.simulation

    def toggle_simulation(self):
        if self.timer.isActive():
            self.timer.stop()
            self.tell('Simulation paused. Drag the replay slider to inspect recorded frames.')
            return
        if self.guard(self.ensure_simulation):
            self.timer.start()

    def tick(self):
        def step():
            simulation = self.ensure_simulation()
            outcome = run(self.project.data) if self.project.data['code']['source'].strip() else None
            circuit = outcome['circuit'] if outcome else simulate(self.project.data['circuit'])
            if not circuit.safe_to_run:
                self.timer.stop()
                self.show_circuit_result(circuit)
                raise ProjectError('Circuit errors stopped the simulation.')
            frame = simulation.step(.02, circuit)
            self.machine_view.set_meshes(frame.meshes)
            self.robot_feedback.setPlainText(f'{frame.mode}\nTime {frame.time:.2f}s · contacts {frame.contacts}\n' + '\n'.join(f'{joint["name"]}: {frame.joints.get(joint["id"], 0):.1f}°' for joint in self.project.data['robot']['joints']))
            self.timeline.blockSignals(True)
            self.timeline.setRange(0, len(simulation.history) - 1)
            self.timeline.setValue(len(simulation.history) - 1)
            self.timeline.blockSignals(False)
            if frame.time >= self.project.data['robot']['scenario'].get('duration', 5):
                self.timer.stop()
                self.tell('Scenario finished. Run checks or replay any recorded frame.')
                self.refresh_report()
                self.update_guide()
        try:
            step()
        except (ValueError, OSError, KeyError) as exc:
            self.timer.stop()
            self.tell(str(exc), True)

    def reset_simulation(self):
        self.timer.stop()
        if self.simulation:
            self.simulation.reset()
        self.machine_view.set_meshes(self.geometry.visible_meshes() if self.geometry else [], fit=True)
        self.timeline.setRange(0, 0)

    def replay(self, index):
        if self.simulation and not self.timer.isActive() and index < len(self.simulation.history):
            frame = self.simulation.history[index]
            self.machine_view.set_meshes(frame.meshes)
            self.tell(f'Replay: {frame.time:.2f} seconds.')

    def run_robot_checks(self):
        if not self.simulation:
            self.tell('Run the simulation before checking its recorded behavior.')
            return
        self.robot_feedback.setPlainText('\n'.join(('PASS' if t['passed'] else 'FAIL') + ': ' + t['name'] + f' ({t["samples"]} samples; last {t["lastAngle"]})' for t in self.simulation.checks()) or 'Add checks for a joint first.')
        self.refresh_report()
        self.update_guide()

    # ---- the rover ----
    def rover_settings(self):
        rover = self.project.data['extensions'].get('rover')
        return rover_resolve(rover) if rover is not None else None

    def choose_arena(self, key):
        """Swap in a ready-made arena. Your car, its wiring and its code stay as they are."""
        name, about, arena = ARENAS[key]

        def edit(d):
            rover = d['extensions'].setdefault('rover', deepcopy(ROVER_ARENA))
            for field in ('arena', 'start', 'obstacles'):
                rover[field] = deepcopy(arena[field])
        self.rover_result = None
        self.change(edit, fit=True)
        self.tell(f'{name}: {about} Press Drive.')

    def setup_rover_arena(self):
        self.change(lambda d: d['extensions'].update(rover=deepcopy(ROVER_ARENA)))
        self.tell('Arena ready. Wire two motors and a distance sensor, then run the rover.')

    def edit_rover_settings(self, settings):
        before = self.project.data['revision']

        def edit(d):
            rover = d['extensions'].setdefault('rover', {})
            rover['obstacles'], rover['start'] = settings['obstacles'], settings['start']
        self.change(edit)
        if self.project.data['revision'] == before:
            self.arena.set_settings(self.rover_settings())  # Rejected: drop the preview.
        else:
            self.tell('Arena changed. Run the rover again to test the new course.')

    def add_obstacle(self):
        settings = self.rover_settings()
        if not settings:
            return
        width, height = settings['arena']['width'], settings['arena']['height']
        # First free 150 mm square on a 50 mm grid, away from the start circle.
        clear = dict(settings, radius=settings['radius'] + 40, obstacles=[])
        for y in range(height - 200, 0, -50):
            for x in range(width - 200, 0, -50):
                box = {'x': x, 'y': y, 'width': 150, 'height': 150}
                overlap = any(x < o['x'] + o['width'] and o['x'] < x + 150 and y < o['y'] + o['height'] and o['y'] < y + 150 for o in settings['obstacles'])
                if not overlap and not collides(dict(clear, obstacles=[box]), settings['start']['x'], settings['start']['y']):
                    self.arena.selected = len(settings['obstacles'])
                    self.edit_rover_settings(dict(settings, obstacles=settings['obstacles'] + [box]))
                    return
        self.tell('There is no free space left for another obstacle.')

    def remove_obstacle(self):
        settings = self.rover_settings()
        if not settings or not 0 <= self.arena.selected < len(settings['obstacles']):
            self.tell('Click a block in the arena to select it first.')
            return
        obstacles = settings['obstacles'][:self.arena.selected] + settings['obstacles'][self.arena.selected + 1:]
        self.arena.selected = -1
        self.rover_view.selected_id = ''
        self.edit_rover_settings(dict(settings, obstacles=obstacles))

    def run_rover(self):
        def go():
            self.keep_code()
            self.rover_timer.stop()
            result = simulate_rover(self.project.data)
            self.rover_result = result
            self.arena.set_result(result)
            self.rover_timeline.blockSignals(True)
            self.rover_timeline.setRange(0, len(result['frames']) - 1)
            self.rover_timeline.setValue(len(result['frames']) - 1)
            self.rover_timeline.blockSignals(False)
            self.show_rover_frame(self.rover_timeline.value())
            self.show_rover_result()
            self.refresh_report()
            self.update_guide()
            self.tell('Rover run recorded. Press Play or drag the slider to replay it.')
        self.guard(go)

    def drive_rover(self):
        self.run_rover()
        if self.rover_result:
            self.play_rover()

    def show_rover_result(self):
        result = self.rover_result
        if not result:
            self.rover_feedback.setPlainText('Run the rover to record its path, bumps and distance travelled.\n' + ROVER_LIMITS)
            return
        bumps = result['collisions']
        lines = [f'{bumps} bump{"s" if bumps != 1 else ""} · {result["path"] / 1000:.2f} m travelled in {result["steps"] / 10:g} s']
        lines += [('PASS' if c['passed'] else 'FAIL') + f': {c["name"]} ({c["detail"]})' for c in rover_checks(self.project.data, result)]
        lines.append(ROVER_LIMITS)
        self.rover_feedback.setPlainText('\n'.join(lines))

    def play_rover(self):
        if not self.rover_result:
            self.run_rover()
            if not self.rover_result:
                return
        if self.project.data['appearance'].get('reducedMotion'):
            self.rover_timeline.setValue(len(self.rover_result['frames']) - 1)
            return
        self.rover_timeline.setValue(0)
        self.rover_timer.start()

    def rover_play_tick(self):
        if not self.rover_result or self.rover_timeline.value() >= self.rover_timeline.maximum():
            self.rover_timer.stop()
            return
        self.rover_timeline.setValue(self.rover_timeline.value() + 1)

    def refresh_test(self, d, fit):
        from ..rover import fingerprint as rover_fingerprint
        self.arena.palette_colors = self.colors
        rover = self.rover_settings()
        self.rover_view.set_colors(self.colors)
        self.arena.set_settings(rover)
        self.rover_setup.setVisible(rover is None)
        self.arena_picker.setVisible(rover is not None)
        if rover is not None:
            match = next((key for key, (_n, _a, arena) in ARENAS.items() if arena['obstacles'] == rover['obstacles']), None)
            self.arena_picker.setCurrentIndex(self.arena_picker.findData(match) if match else -1)
            self.arena_picker.setPlaceholderText('Your own arena')
        for widget in self.rover_buttons:
            widget.setEnabled(rover is not None)
        if self.rover_result and (rover is None or self.rover_result['fingerprint'] != rover_fingerprint(d)):
            self.rover_result = None
            self.rover_timer.stop()
            self.arena.set_result(None)
            self.rover_timeline.setRange(0, 0)
        if self.rover_result is None:
            self.show_rover_result()
        self.rover_scene()
        if fit and rover is not None and not d['robot']['joints']:
            self.test_tabs.setCurrentIndex(1)
        self.refresh_report()
