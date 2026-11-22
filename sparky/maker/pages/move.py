"""Move: join parts with hinges, swing them to check the pivot, and animate them on a timeline."""
from copy import deepcopy
import math
import time

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton,
                             QSlider, QVBoxLayout, QWidget)

from ..animation import pose, remove_joint as remove_animation_joint, tracks_of, validate_animation
from ..project import ProjectError, identifier
from ..ui import compact, text
from ..viewport import OrbitViewport
from ..widgets import KeyTimeline, Vec3
from .common import art, atomic_write_bytes, button, form_layout, number_box, section, side_panel, side_split, wrap

AXES = [('Up and down hinge (Y)', [0, -1, 0]), ('Side to side hinge (X)', [1, 0, 0]), ('Turntable (Z)', [0, 0, 1]), ('My own direction', None)]


class MovePage:
    def move_page(self):
        controls = QVBoxLayout()
        controls.addWidget(section('HINGES', False))
        self.joints = QListWidget()
        self.joints.setAccessibleName('Assembly joints')
        self.joints.setMaximumHeight(64)
        self.joints.currentRowChanged.connect(self.select_joint)
        controls.addWidget(self.joints)
        add = compact(button('Add hinge', self.add_joint), True)
        self.focus_targets['add-hinge'] = add
        row = QHBoxLayout()
        row.addWidget(add)
        row.addWidget(button('Remove', self.remove_joint, 'MakerQuiet'))
        row.addStretch(1)
        controls.addLayout(row)
        self.joint_parent, self.joint_child, self.joint_servo = QComboBox(), QComboBox(), QComboBox()
        self.focus_targets['joint-servo'] = self.joint_servo
        for field, name in ((self.joint_parent, 'Fixed part'), (self.joint_child, 'Moving part'), (self.joint_servo, 'Servo')):
            field.setAccessibleName(name)
            field.currentIndexChanged.connect(self.joint_edited)
        form = form_layout()
        self.joint_name = QLineEdit('Hinge')
        self.joint_name.setAccessibleName('Hinge name')
        self.joint_name.editingFinished.connect(self.joint_edited)
        form.addRow('Name', self.joint_name)
        form.addRow('Fixed part', self.joint_parent)
        form.addRow('Moving part', self.joint_child)
        form.addRow('Driven by', self.joint_servo)
        self.pivot_field = Vec3(label='Pivot')
        self.axis_field = Vec3(-1, 1, 3, label='Axis')
        self.joint_origin, self.joint_axis = self.pivot_field.fields, self.axis_field.fields
        self.joint_axis[2].setValue(1)
        self.axis_preset = QComboBox()
        self.axis_preset.setAccessibleName('Hinge direction')
        for title, axis in AXES:
            self.axis_preset.addItem(title, axis)
        self.axis_preset.currentIndexChanged.connect(self.choose_axis)
        exact_form = form_layout()
        exact_form.addRow('Pivot (mm)', self.pivot_field)
        exact_form.addRow('Turns', self.axis_preset)
        exact_form.addRow('Axis', self.axis_field)
        self.joint_form = exact_form
        self.joint_min, self.joint_max = number_box(0, -360, 360), number_box(90, -360, 360)
        limits = QHBoxLayout()
        limits.addWidget(self.joint_min)
        limits.addWidget(text('to', 'MakerCaption', False))
        limits.addWidget(self.joint_max)
        exact_form.addRow('Range (°)', limits)
        self.pivot_field.changed.connect(self.joint_edited)
        self.axis_field.changed.connect(self.joint_edited)
        self.joint_min.valueChanged.connect(self.joint_edited)
        self.joint_max.valueChanged.connect(self.joint_edited)
        self.form_host = wrap(form)
        controls.addWidget(self.form_host)
        controls.addWidget(section('SWING IT'))
        self.swing_label = text('Swing it: 0°', 'MakerCaption')
        controls.addWidget(self.swing_label)
        self.swing = QSlider(Qt.Orientation.Horizontal)
        self.swing.setAccessibleName('Swing the hinge to check its pivot')
        self.swing.setRange(0, 1000)
        self.swing.valueChanged.connect(self.show_swing)
        controls.addWidget(self.swing)
        controls.addWidget(section('POSES'))
        controls.addWidget(text('Swing it where you want, then save it. Drag the timeline to the next moment and do it again.', 'MakerCaption'))
        pose_row = QHBoxLayout()
        self.save_pose_button = compact(button('Save this pose', self.save_pose), True)
        self.focus_targets['save-pose'] = self.save_pose_button
        pose_row.addWidget(self.save_pose_button)
        pose_row.addWidget(compact(button('Remove pose', self.remove_keyframe, 'MakerQuiet')))
        pose_row.addStretch(1)
        controls.addLayout(pose_row)
        self.pose_list_slot = QVBoxLayout()
        controls.addLayout(self.pose_list_slot)
        self.move_exact_button = QPushButton('Exact numbers  ▸')
        self.move_exact_button.setObjectName('MakerQuiet')
        self.move_exact_button.setCheckable(True)
        self.move_exact_button.setAccessibleName('Show exact numbers: pivot, direction, range, start, end, seconds and easing')
        controls.addWidget(self.move_exact_button)
        self.move_exact = QWidget()
        exact = QVBoxLayout(self.move_exact)
        exact.setContentsMargins(0, 0, 0, 0)
        exact.addWidget(wrap(exact_form))
        controls.addWidget(self.move_exact)
        self.move_exact_button.toggled.connect(self.toggle_move_exact)
        panel, controls = controls, exact
        controls.addWidget(section('ANIMATION'))
        self.animation_joint = QComboBox()
        self.animation_joint.setAccessibleName('Animated hinge')
        self.animation_start = number_box(0, -360, 360)
        self.animation_end = number_box(90, -360, 360)
        self.animation_duration = number_box(3, .1, 30)
        self.animation_easing = QComboBox()
        self.animation_easing.setAccessibleName('Animation easing')
        self.animation_easing.addItem('Linear', 'linear')
        self.animation_easing.addItem('Smooth', 'smooth')
        animate = form_layout()
        animate.addRow('Hinge', self.animation_joint)
        animate.addRow('Start °', self.animation_start)
        animate.addRow('End °', self.animation_end)
        animate.addRow('Seconds', self.animation_duration)
        animate.addRow('Easing', self.animation_easing)
        controls.addLayout(animate)
        save = button('Animate this hinge', self.save_animation)
        self.focus_targets['animate-hinge'] = save
        save.setToolTip('Makes a simple start-to-end motion for this hinge, replacing extra poses (Undo brings them back).')
        controls.addWidget(save)
        keys = form_layout()
        self.keyframe_time = number_box(1.5, 0, 30)
        self.keyframe_angle = number_box(45, -360, 360)
        keys.addRow('At second', self.keyframe_time)
        keys.addRow('Angle °', self.keyframe_angle)
        controls.addLayout(keys)
        controls.addWidget(button('Save a pose at these numbers', self.add_keyframe))
        self.keyframes = QListWidget()
        self.keyframes.setAccessibleName('Poses: where the hinge is at each moment (also called keyframes)')
        self.keyframes.setMaximumHeight(120)
        self.pose_list_slot.addWidget(self.keyframes)
        opened = self.settings().value('maker/moveExact', 'false') == 'true'
        self.move_exact_button.setChecked(opened)
        self.move_exact.setVisible(opened)

        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        self.animation_view = OrbitViewport()
        self.animation_view.empty_image = art('empty-move.png')
        self.animation_view.empty_text = 'Add parts in Design, then join them here'
        main.addWidget(self.animation_view, 1)
        self.animation_timeline = KeyTimeline()
        self.animation_timeline.valueChanged.connect(self.scrub_animation)
        self.animation_timeline.key_added.connect(self.timeline_add)
        self.animation_timeline.key_moved.connect(self.timeline_move)
        self.animation_timeline.key_chosen.connect(self.timeline_pick)
        main.addWidget(self.animation_timeline)
        row = QHBoxLayout()
        row.setContentsMargins(12, 6, 12, 6)
        row.addWidget(compact(button('Play', self.play_animation), True))
        row.addWidget(compact(button('Stop', self.stop_animation)))
        self.animation_feedback = text('Swing the hinge, press Save this pose, drag the timeline on, and save the next one. Then Play.', 'MakerCaption')
        row.addWidget(self.animation_feedback, 1)
        row.addWidget(compact(button('Export GIF…', self.export_animation_gif)))
        main.addLayout(row)
        panel.addStretch(1)
        return side_split(side_panel(panel), wrap(main), [290, 810])

    # ---- hinges ----
    def joint_values(self):
        return {'name': self.joint_name.text() or 'Hinge', 'parentId': self.joint_parent.currentData(), 'childId': self.joint_child.currentData(),
                'actuatorId': self.joint_servo.currentData(), 'origin': self.pivot_field.values(),
                'axis': self.axis_field.values(), 'limits': [self.joint_min.value(), self.joint_max.value()]}

    def add_joint(self):
        count = len(self.project.data['robot']['joints']) + 1
        parts = [s['id'] for s in self.project.data['solids']]
        if len(parts) < 2:
            self.tell('A hinge joins two parts. Add a second part in Design.')
            return
        taken = {j['childId'] for j in self.project.data['robot']['joints']}
        child = next((p for p in reversed(parts) if p not in taken), None)
        if child is None:
            self.tell('Every part already has a hinge.')
            return
        parent = next(p for p in parts if p != child)
        joint = {'id': identifier(), 'name': f'Hinge {count}', 'type': 'hinge', 'parentId': parent, 'childId': child,
                 'actuatorId': self.joint_servo.currentData(), 'origin': self.pivot_field.values(), 'axis': self.axis_field.values(),
                 'limits': [self.joint_min.value(), self.joint_max.value()]}
        self.change(lambda d: d['robot']['joints'].append(joint))
        self.joints.setCurrentRow(self.joints.count() - 1)

    def select_joint(self, row):
        has = 0 <= row < len(self.project.data['robot']['joints'])
        self.form_host.setEnabled(has)
        if not has:
            self.animation_view.overlay_lines = []
            return
        joint = self.project.data['robot']['joints'][row]
        self._loading_joint = True
        self.joint_name.setText(joint.get('name', 'Hinge'))
        for field, key in [(self.joint_parent, 'parentId'), (self.joint_child, 'childId'), (self.joint_servo, 'actuatorId')]:
            field.setCurrentIndex(field.findData(joint.get(key)))
        self.pivot_field.set_values(joint.get('origin', [0, 0, 0]))
        self.axis_field.set_values(joint.get('axis', [0, 0, 1]))
        self.joint_min.setValue(joint.get('limits', [-180, 180])[0])
        self.joint_max.setValue(joint.get('limits', [-180, 180])[1])
        axis = joint.get('axis', [0, 0, 1])
        preset = next((i for i, (_t, value) in enumerate(AXES) if value == list(axis)), len(AXES) - 1)
        self.axis_preset.setCurrentIndex(preset)
        self.joint_form.setRowVisible(self.axis_field, preset == len(AXES) - 1)
        self._loading_joint = False
        self.show_axis(joint)
        self.swing.setValue(0)

    def choose_axis(self, index):
        axis = self.axis_preset.itemData(index)
        self.joint_form.setRowVisible(self.axis_field, axis is None)
        if axis is not None and not getattr(self, '_loading_joint', False):
            self.axis_field.set_values(axis)
            self.joint_edited()

    def joint_edited(self, *_args):
        if not getattr(self, '_loading_joint', False) and not self._refreshing and self.joints.currentRow() >= 0:
            self.edit_joint()

    def edit_joint(self):
        row = self.joints.currentRow()
        if row < 0:
            self.tell('Select a joint to edit first.')
            return
        values = self.joint_values()
        self.change(lambda d: d['robot']['joints'][row].update(values))
        self.joints.setCurrentRow(row)

    def remove_joint(self):
        row = self.joints.currentRow()
        if row < 0:
            return

        def edit(d):
            joint = d['robot']['joints'].pop(row)
            d['robot']['tests'] = [t for t in d['robot']['tests'] if t.get('jointId') != joint['id']]
            remove_animation_joint(d, joint['id'])
        self.change(edit)

    def show_axis(self, joint):
        origin, axis = joint.get('origin', [0, 0, 0]), joint.get('axis', [0, 0, 1])
        length = math.sqrt(sum(a * a for a in axis)) or 1
        reach = max(20, self.animation_view.radius * .45)
        ends = [[origin[i] + sign * axis[i] / length * reach for i in range(3)] for sign in (-1, 1)]
        self.animation_view.overlay_lines = [(ends[0], ends[1], self.colors['accent'])]
        self.animation_view.update()

    def show_swing(self, value):
        """Swing the selected hinge through its range, so a wrong pivot shows at once."""
        row = self.joints.currentRow()
        if self._refreshing or not self.geometry or not 0 <= row < len(self.project.data['robot']['joints']):
            return
        joint = self.project.data['robot']['joints'][row]
        low, high = joint.get('limits', [-180, 180])
        angle = low + (high - low) * value / 1000
        self.swing_label.setText(f'Swing it: {angle:.0f}°')
        trial = {'robot': self.project.data['robot'], 'extensions': {'animation': {
            'jointId': joint['id'], 'duration': 1, 'start': angle, 'end': angle}}}
        self.animation_view.set_meshes(pose(trial, self.geometry.visible_meshes(), 0))

    # ---- animation ----
    def save_animation(self):
        animation = {'jointId': self.animation_joint.currentData(), 'duration': self.animation_duration.value(),
                     'start': self.animation_start.value(), 'end': self.animation_end.value(),
                     'easing': self.animation_easing.currentData()}
        self.change(lambda d: d['extensions'].update(animation=animation))
        self.scrub_animation(self.animation_timeline.value())

    def toggle_move_exact(self, opened):
        self.move_exact.setVisible(opened)
        self.move_exact_button.setText('Exact numbers  ▾' if opened else 'Exact numbers  ▸')
        self.settings().setValue('maker/moveExact', 'true' if opened else 'false')

    def save_pose(self):
        """Pose 1, Pose 2, Play: save where the hinge is swung to, at the moment the timeline shows."""
        row = self.joints.currentRow()
        joints = self.project.data['robot']['joints']
        if not 0 <= row < len(joints):
            self.tell('Add a hinge first.')
            return
        joint = joints[row]
        low, high = joint.get('limits', [-180, 180])
        angle = round(low + (high - low) * self.swing.value() / 1000, 1)
        duration = (self.project.data['extensions'].get('animation') or {}).get('duration', self.animation_duration.value())
        seconds = round(self.animation_timeline.value() / 1000 * duration, 2)
        self._add_key(joint['id'], seconds, angle)
        poses = sum(len(t['keyframes']) for t in tracks_of(self.project.data['extensions'].get('animation') or {}))
        nxt = min(1000, self.animation_timeline.value() + round(1000 / max(1, duration)))
        self.animation_timeline.setValue(nxt)   # On to the next moment, ready for the next pose.
        self.tell(f'Saved a pose: {angle:g}° at {seconds:g} s. {poses} poses so far. Swing it again, or press Play.')

    def add_keyframe(self):
        joint_id = self.animation_joint.currentData()
        if not joint_id:
            self.tell('Add a hinge first.')
            return
        self._add_key(joint_id, self.keyframe_time.value(), self.keyframe_angle.value())

    def _add_key(self, joint_id, seconds, angle):
        def edit(d):
            animation = d['extensions'].get('animation') or {
                'jointId': joint_id, 'duration': self.animation_duration.value(),
                'start': self.animation_start.value(), 'end': self.animation_end.value()}
            duration, tracks = animation['duration'], deepcopy(tracks_of(animation))
            track = next((t for t in tracks if t['jointId'] == joint_id), None)
            if track is None:
                if len(tracks) >= 6:
                    raise ProjectError('An animation can move at most 6 hinges.')
                track = {'jointId': joint_id, 'keyframes': [{'time': 0, 'angle': 0}, {'time': duration, 'angle': 0}]}
                tracks.append(track)
            at, keys = min(max(0, seconds), duration), track['keyframes']
            same = next((k for k in keys if abs(k['time'] - at) <= 1e-9), None)
            if same:
                same['angle'] = angle
            elif len(keys) >= 16:
                raise ProjectError('A hinge can have at most 16 keyframes.')
            else:
                keys.append({'time': at, 'angle': angle})
                keys.sort(key=lambda k: k['time'])
            first = tracks[0]['keyframes']
            d['extensions']['animation'] = {'jointId': tracks[0]['jointId'], 'duration': duration,
                                            'start': first[0]['angle'], 'end': first[-1]['angle'],
                                            'easing': self.animation_easing.currentData(), 'tracks': tracks}
        self.change(edit)
        self.scrub_animation(self.animation_timeline.value())

    def _rewrite_tracks(self, change_tracks):
        def edit(d):
            animation = d['extensions']['animation']
            tracks = deepcopy(tracks_of(animation))
            change_tracks(tracks)
            first = tracks[0]['keyframes']
            animation.update(jointId=tracks[0]['jointId'], start=first[0]['angle'], end=first[-1]['angle'], tracks=tracks)
        self.change(edit)
        self.scrub_animation(self.animation_timeline.value())

    def remove_keyframe(self):
        item = self.keyframes.currentItem()
        if item is None:
            self.tell('Choose a pose in the list first.')
            return
        track_index, key_index = item.data(Qt.ItemDataRole.UserRole)

        def edit(tracks):
            keys = tracks[track_index]['keyframes']
            if 0 < key_index < len(keys) - 1:
                del keys[key_index]
            elif track_index > 0:
                del tracks[track_index]     # an end keyframe of an extra hinge removes that hinge
            else:
                raise ProjectError('The first hinge keeps its start and end keyframes. Change them with Animate this hinge.')
        self._rewrite_tracks(edit)

    def timeline_add(self, track, seconds):
        animation = self.project.data['extensions'].get('animation')
        if not animation:
            return
        joint_id = tracks_of(animation)[track]['jointId']
        from ..animation import angles_at
        angle = angles_at(animation, seconds / animation['duration']).get(joint_id, 0)
        self._add_key(joint_id, seconds, round(angle, 2))

    def timeline_move(self, track, key, seconds):
        def edit(tracks):
            tracks[track]['keyframes'][key]['time'] = seconds
        self._rewrite_tracks(edit)

    def timeline_pick(self, track, key):
        if track < 0:
            return
        animation = self.project.data['extensions']['animation']
        chosen = tracks_of(animation)[track]['keyframes'][key]
        self.keyframe_time.setValue(chosen['time'])
        self.keyframe_angle.setValue(chosen['angle'])
        for row in range(self.keyframes.count()):
            if self.keyframes.item(row).data(Qt.ItemDataRole.UserRole) == (track, key):
                self.keyframes.setCurrentRow(row)

    def scrub_animation(self, value):
        if self._refreshing:
            return
        self.animation_timer.stop()
        self.show_animation(value / 1000)

    def show_animation(self, fraction):
        def display():
            animation = validate_animation(self.project.data)
            if animation is None or self.geometry is None:
                raise ProjectError('Save animation keyframes for an existing hinge first.')
            meshes = pose(self.project.data, self.geometry.visible_meshes(), fraction)
            self.animation_view.set_meshes(meshes)
            self.animation_feedback.setText(f'Time {fraction*animation["duration"]:.2f} / {animation["duration"]:g} s. Your planned motion, kept inside the hinge range.')
        self.guard(display)

    def export_animation_gif(self, path=None, fps=12):
        """Record the authored animation from the Move view as a looping GIF."""
        from pathlib import Path
        from PyQt6.QtWidgets import QApplication
        from ...ide.gif import GifWriter, frame_from_qimage
        animation = self.guard(lambda: validate_animation(self.project.data))
        if not animation:
            self.tell('Save some poses first.')
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, 'Export animation', 'animation.gif', 'Animated GIF (*.gif)')
            if not path:
                return None
        self.animation_timer.stop()
        view = self.animation_view
        if view.width() < 160 or view.height() < 120:      # not laid out yet (e.g. never shown)
            view.resize(640, 480)
        frames = max(2, min(240, round(animation['duration'] * fps) + 1))
        delay = 100 * animation['duration'] / (frames - 1)
        writer, shown = None, 0.0
        for k in range(frames):
            self.show_animation(k / (frames - 1))
            QApplication.processEvents()
            image = view.grab().toImage()
            if image.width() > 640:
                image = image.scaledToWidth(640, Qt.TransformationMode.SmoothTransformation)
            if writer is None:
                writer = GifWriter(image.width(), image.height())
            due = round(delay * (k + 1)) - round(shown)      # keep the total length exact
            writer.add(*frame_from_qimage(image), max(2, due))
            shown += max(2, due)
        data = writer.encode()
        self.guard(lambda: atomic_write_bytes(path, data))
        self.note_made('gif')
        self.tell(f'Animation saved: {frames} frames, {animation["duration"]:g} s.')
        return Path(path)

    def play_animation(self):
        if not self.guard(lambda: validate_animation(self.project.data)):
            self.tell('Save some poses first.')
            return
        self.timer.stop()
        self.animation_started = time.monotonic()
        self.animation_timer.start()

    def animate_tick(self):
        animation = self.project.data['extensions'].get('animation')
        if not animation:
            self.animation_timer.stop()
            return
        fraction = min(1, (time.monotonic() - self.animation_started) / animation['duration'])
        self.animation_timeline.blockSignals(True)
        self.animation_timeline.setValue(round(fraction * 1000))
        self.animation_timeline.blockSignals(False)
        self.show_animation(fraction)
        if fraction >= 1:
            self.animation_timer.stop()

    def stop_animation(self):
        self.animation_timer.stop()

    def refresh_move(self, d):
        old = self.joints.currentRow()
        self.joint_parent.clear()
        self.joint_child.clear()
        for part in d['solids']:
            for combo in (self.joint_parent, self.joint_child):
                combo.addItem(part['name'], part['id'])
        self.joint_servo.clear()
        self.joint_servo.addItem('Moved by hand', None)
        for c in d['circuit']['components']:
            if c['kind'] == 'servo':
                self.joint_servo.addItem(c['name'], c['id'])
        self.joints.clear()
        chosen_hinge = self.animation_joint.currentData()
        self.animation_joint.clear()
        for joint in d['robot']['joints']:
            self.joints.addItem(joint.get('name', 'Joint') + ' · ' + joint['type'])
            if joint['type'] == 'hinge':
                self.animation_joint.addItem(joint.get('name', 'Hinge'), joint['id'])
        animation = d['extensions'].get('animation')
        self.keyframes.clear()
        hinge_names = {j['id']: j.get('name', 'Hinge') for j in d['robot']['joints']}
        if animation:
            # keep the hinge being edited; otherwise show the animation's first hinge
            keep = self.animation_joint.findData(chosen_hinge)
            self.animation_joint.setCurrentIndex(keep if keep >= 0 else self.animation_joint.findData(animation['jointId']))
            self.animation_duration.setValue(animation['duration'])
            self.animation_start.setValue(animation['start'])
            self.animation_end.setValue(animation['end'])
            self.animation_easing.setCurrentIndex(max(0, self.animation_easing.findData(animation.get('easing', 'linear'))))
            tracks = deepcopy(tracks_of(animation))
            for track_index, track in enumerate(tracks):
                for key_index, key in enumerate(track['keyframes']):
                    item = QListWidgetItem(f"{hinge_names.get(track['jointId'], 'Hinge')} · {key['time']:g} s → {key['angle']:g}°")
                    item.setData(Qt.ItemDataRole.UserRole, (track_index, key_index))
                    self.keyframes.addItem(item)
            self.animation_timeline.set_data(tracks, [hinge_names.get(t['jointId'], 'Hinge') for t in tracks], animation['duration'])
        else:
            self.animation_timeline.set_data([], [], self.animation_duration.value())
        self.joints.setCurrentRow(min(max(0, old), self.joints.count() - 1))
        self.select_joint(self.joints.currentRow())
