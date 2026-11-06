"""Test: one run proves the wiring, the code and the machine, and shows the evidence."""
from copy import deepcopy

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem, QPlainTextEdit, QSlider, QTabWidget, QVBoxLayout

from ..code import run
from ..circuits import simulate
from ..courses import ROVER_ARENA
from ..project import ProjectError
from ..robotics import RobotSimulation
from ..rover import LIMITS as ROVER_LIMITS, checks as rover_checks, collides, resolve as rover_resolve, simulate_rover
from ..rover_view import RoverArena
from ..ui import compact, text
from ..viewport import OrbitViewport
from ..widgets import ReportDelegate
from ..workflow import test_report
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
        side.addWidget(button('Add range and target checks', self.add_robot_checks))

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        self.robot_view = OrbitViewport()
        self.robot_view.empty_image = art('empty-test.png')
        self.robot_view.empty_text = 'Add parts and a hinge to test a machine'
        right.addWidget(self.robot_view, 1)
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
        layout.addWidget(self.arena, 1)
        row = QHBoxLayout()
        row.setContentsMargins(12, 6, 12, 2)
        self.rover_setup = button('Set up an arena', self.setup_rover_arena)
        row.addWidget(self.rover_setup)
        self.rover_buttons = [button('Run rover', self.run_rover), button('Play', self.play_rover),
                              button('Add obstacle', self.add_obstacle), button('Remove selected', self.remove_obstacle)]
        for widget in self.rover_buttons:
            row.addWidget(widget)
        row.addStretch()
        layout.addLayout(row)
        self.rover_timeline = QSlider(Qt.Orientation.Horizontal)
        self.rover_timeline.setRange(0, 0)
        self.rover_timeline.setAccessibleName('Replay the recorded rover run')
        self.rover_timeline.valueChanged.connect(self.arena.set_frame)
        layout.addWidget(self._padded(self.rover_timeline))
        self.rover_feedback = QPlainTextEdit()
        self.rover_feedback.setObjectName('MakerLog')
        self.rover_feedback.setReadOnly(True)
        self.rover_feedback.setMaximumHeight(92)
        self.rover_feedback.setAccessibleName('Rover results')
        layout.addWidget(self._padded(self.rover_feedback))
        return wrap(layout)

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
            self.run_rover()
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
            self.robot_view.set_meshes(frame.meshes)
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
        self.robot_view.set_meshes(self.geometry.visible_meshes() if self.geometry else [], fit=True)
        self.timeline.setRange(0, 0)

    def replay(self, index):
        if self.simulation and not self.timer.isActive() and index < len(self.simulation.history):
            frame = self.simulation.history[index]
            self.robot_view.set_meshes(frame.meshes)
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
            self.tell('Click an obstacle in the arena to select it first.')
            return
        obstacles = settings['obstacles'][:self.arena.selected] + settings['obstacles'][self.arena.selected + 1:]
        self.arena.selected = -1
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
            self.show_rover_result()
            self.refresh_report()
            self.update_guide()
            self.tell('Rover run recorded. Press Play or drag the slider to replay it.')
        self.guard(go)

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
        self.arena.set_settings(rover)
        self.rover_setup.setVisible(rover is None)
        for widget in self.rover_buttons:
            widget.setEnabled(rover is not None)
        if self.rover_result and (rover is None or self.rover_result['fingerprint'] != rover_fingerprint(d)):
            self.rover_result = None
            self.rover_timer.stop()
            self.arena.set_result(None)
            self.rover_timeline.setRange(0, 0)
        if self.rover_result is None:
            self.show_rover_result()
        if fit and rover is not None and not d['robot']['joints']:
            self.test_tabs.setCurrentIndex(1)
        self.refresh_report()
