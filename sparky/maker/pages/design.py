"""Design: the CAD page. Tools along the top, history on the left, the model in the middle and
one inspector on the right, which also hosts every running command with a live preview."""
from copy import deepcopy

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QColorDialog, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                             QListWidgetItem, QMenu, QPushButton, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from ..geometry import GeometryEngine, kernel_available
from ..icons import SOLID_ICONS
from ..measurement import clearance
from ..project import MakerProject, ProjectError, identifier
from ..sketcher import SketchEditor
from ..ui import compact, text
from ..viewport import OrbitViewport
from ..widgets import HistoryDelegate, Ribbon, ToolButton, Vec3
from .common import art, button, form_layout, number_box, section, side_panel, three_split, wrap

VERBS = {'extrude': 'extruded', 'revolve': 'revolved', 'union': 'joined', 'cut': 'cut', 'intersect': 'intersected',
         'fillet': 'rounded', 'chamfer': 'bevelled', 'shell': 'hollowed', 'pattern': 'patterned', 'mirror': 'mirrored', 'import': 'imported'}
COMMANDS = {'fillet': ('Round edges', 'Round'), 'chamfer': ('Bevel edges', 'Bevel'), 'shell': ('Hollow out', 'Hollow'), 'hole': ('Drill a hole', 'Drill'),
            'pattern': ('Pattern', 'Make copies'), 'mirror': ('Mirror', 'Mirror'), 'union': ('Join', 'Join'), 'cut': ('Cut', 'Cut'),
            'intersect': ('Keep the overlap', 'Keep overlap'), 'gap': ('Measure the gap', 'Measure')}
EDGE_CHOICES = [('All edges', 'all'), ('Upright edges', 'vertical'), ('Top edges', 'top'), ('Bottom edges', 'bottom')]


class DesignPage:
    def design_page(self):
        cad = kernel_available()

        def tool(glyph, label, tip, slot, needs_cad=False):
            widget = ToolButton(glyph, label, tip + ('' if cad or not needs_cad else ' Needs the CAD engine.'), slot)
            widget.setEnabled(cad or not needs_cad)
            self.tinted_tools.append(widget)
            return widget

        ribbon = self.ribbon = Ribbon()
        box = tool('box', 'Box', 'A rectangle sketch extruded into a block.', lambda: self.add_shape('rectangle'))
        self.focus_targets['tool-box'] = box
        ribbon.group('CREATE', [box,
                                tool('cylinder', 'Cylinder', 'A circle sketch extruded into a cylinder.', lambda: self.add_shape('circle')),
                                tool('polygon', 'Polygon', 'A regular polygon, 3 to 12 sides, extruded.', lambda: self.add_shape('polygon')),
                                tool('outline', 'Sketch', 'Draw any outline, then extrude it or revolve it.', self.draw_outline),
                                tool('import', 'Import', 'Bring in an STL or STEP file from another program.', self.import_part)])
        ribbon.group('SHAPE', [tool('round', 'Round', 'Fillet: round the edges of the selected part.', lambda: self.start_feature('fillet'), True),
                               tool('bevel', 'Bevel', 'Chamfer: cut the edges of the selected part at 45°.', lambda: self.start_feature('chamfer'), True),
                               tool('hollow', 'Hollow', 'Shell: hollow the selected part, open at its top or bottom.', lambda: self.start_feature('shell'), True),
                               tool('hole', 'Hole', 'Drill a round hole down into the selected part.', lambda: self.start_feature('hole'), True)])
        ribbon.group('REPEAT', [tool('pattern', 'Pattern', 'Copy the selected part in a row or around an axis.', lambda: self.start_feature('pattern'), True),
                                tool('mirror', 'Mirror', 'Reflect the selected part across a plane, keeping both halves.', lambda: self.start_feature('mirror'), True)])
        ribbon.group('COMBINE', [tool('join', 'Join', 'Join two parts into one.', lambda: self.start_feature('union'), True),
                                 tool('cut', 'Cut', 'Cut one part out of another.', lambda: self.start_feature('cut'), True),
                                 tool('intersect', 'Overlap', 'Keep only where two parts overlap.', lambda: self.start_feature('intersect'), True)])
        ribbon.group('CHECK', [tool('gap', 'Gap', 'Measure the gap between two parts.', lambda: self.start_feature('gap'))])
        export = ToolButton('export', 'Export', 'Export parts for printing or engineering.')
        self.tinted_tools.append(export)
        menu = QMenu(self)
        menu.addAction('This part (STL, 3MF or STEP)…', self.export_part)
        menu.addAction('All parts for printing (3MF)…', self.export_all_3mf)
        export.setMenu(menu)
        export.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        ribbon.tail(export)

        left = QVBoxLayout()
        left.addWidget(section('HISTORY', False))
        self.parts = QListWidget()
        self.parts.setAccessibleName('Feature tree: parts and the features built from them')
        self.parts.setMouseTracking(True)
        self.history_delegate = HistoryDelegate(self.parts)
        self.parts.setItemDelegate(self.history_delegate)
        self.parts.currentRowChanged.connect(self.select_part)
        left.addWidget(self.parts, 1)
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addWidget(button('Duplicate', self.duplicate_part, 'MakerQuiet'))
        row.addStretch(1)
        row.addWidget(button('Delete', self.delete_part, 'MakerQuiet'))
        left.addLayout(row)

        self.inspector_stack = QStackedWidget()
        self.inspector_stack.addWidget(self._part_inspector())
        self.inspector_stack.addWidget(self._command_panel())
        self.sketcher = SketchEditor(number_box=number_box)
        self.sketcher.finished.connect(self.finish_sketch)
        self.inspector_stack.addWidget(side_panel(self._boxed(self.sketcher)))

        self.viewport = OrbitViewport()
        self.viewport.empty_image = art('empty-design.png')
        self.viewport.selected.connect(self.select_part_id)
        self.viewport.pick_changed.connect(self.edge_pick_changed)
        self.design_center = QStackedWidget()
        self.design_center.addWidget(self.viewport)
        self.design_center.addWidget(self.sketcher.canvas)

        page = QVBoxLayout()
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        page.addWidget(ribbon)
        page.addWidget(three_split(side_panel(left), self.design_center, self.inspector_stack, [228, 640, 288]), 1)
        self.command = None
        self.command_timer = QTimer(self)
        self.command_timer.setSingleShot(True)
        self.command_timer.setInterval(140)
        self.command_timer.timeout.connect(self.preview_command)
        self._loading_part = False
        return wrap(page)

    @staticmethod
    def _boxed(widget):
        layout = QVBoxLayout()
        layout.addWidget(widget)
        return layout

    def _part_inspector(self):
        right = QVBoxLayout()
        self.inspector_empty = text('Select a part to change it, or add one from the tools above.', 'MakerCaption')
        right.addWidget(self.inspector_empty)
        self.inspector_body = QWidget()
        body = QVBoxLayout(self.inspector_body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(8)
        head = QHBoxLayout()
        self.part_name = QLineEdit()
        self.part_name.setAccessibleName('Part name')
        self.part_name.editingFinished.connect(self.apply_dimensions)
        head.addWidget(self.part_name, 1)
        self.part_color = QPushButton()
        self.part_color.setFixedSize(30, 30)
        self.part_color.setToolTip('Part colour')
        self.part_color.setAccessibleName('Part colour')
        self.part_color.clicked.connect(self.choose_part_color)
        head.addWidget(self.part_color)
        body.addLayout(head)
        self.measurement = text('', 'MakerMono')
        self.measurement.setMinimumHeight(34)
        body.addWidget(self.measurement)
        self.size_title = section('SIZE')
        body.addWidget(self.size_title)
        self.dimensions = {key: number_box(value, 0.01, 10000) for key, value in [('width', 60), ('height', 40), ('radius', 20)]}
        self.dimensions['sides'] = number_box(6, 3, 12, 0)
        self.dimensions['depth'] = number_box(10, 0.01, 10000)
        self.part_form = form_layout()
        for key, field in self.dimensions.items():
            self.part_form.addRow('Sides' if key == 'sides' else key.title() + ' (mm)', field)
            field.valueChanged.connect(self.inspector_changed)
        body.addLayout(self.part_form)
        self.edit_outline_button = button('Edit the sketch', self.edit_outline)
        body.addWidget(self.edit_outline_button)
        self.feature_title = section('FEATURE')
        body.addWidget(self.feature_title)
        self.feature_form = form_layout()
        body.addLayout(self.feature_form)
        self.feature_fields = {}
        body.addWidget(section('PLACE'))
        place = form_layout()
        self.position_field, self.rotation_field = Vec3(label='Position'), Vec3(-360, 360, label='Rotation')
        self.positions, self.rotations = self.position_field.fields, self.rotation_field.fields
        place.addRow('Move', self.position_field)
        place.addRow('Turn', self.rotation_field)
        self.position_field.changed.connect(self.inspector_changed)
        self.rotation_field.changed.connect(self.inspector_changed)
        body.addLayout(place)
        self.rule_title = section('LOCK A SIZE')
        body.addWidget(self.rule_title)
        rule = QHBoxLayout()
        self.constraint_property = QComboBox()
        self.constraint_property.setAccessibleName('Size to lock')
        self.constraint_property.addItems(['width', 'height', 'radius', 'x', 'y'])
        self.constraint_value = number_box(60)
        self.constraint_value.setAccessibleName('Locked value')
        rule.addWidget(self.constraint_property, 1)
        rule.addWidget(self.constraint_value, 1)
        body.addLayout(rule)
        self.constraint_button = button('Lock this size', self.add_constraint)
        body.addWidget(self.constraint_button)
        right.addWidget(self.inspector_body)
        right.addStretch(1)
        return side_panel(right)

    def _command_panel(self):
        layout = QVBoxLayout()
        self.command_title = text('', 'MakerTitle')
        layout.addWidget(self.command_title)
        self.command_about = text('', 'MakerCaption')
        layout.addWidget(self.command_about)
        self.command_host = QWidget()
        self.command_form = QFormLayout(self.command_host)
        self.command_form.setContentsMargins(0, 6, 0, 6)
        self.command_form.setVerticalSpacing(6)
        layout.addWidget(self.command_host)
        self.boolean_other = QComboBox()
        self.boolean_other.setAccessibleName('The other part')
        self.boolean_other.setParent(self.command_host)
        self.boolean_other.hide()
        self.boolean_other.currentIndexChanged.connect(lambda _index: self.command and self.command_timer.start())
        self.command_note = text('', 'MakerMono')
        layout.addWidget(self.command_note)
        row = QHBoxLayout()
        self.command_ok = compact(button('Apply', self.accept_command), True)
        row.addWidget(self.command_ok)
        row.addWidget(compact(button('Cancel', self.cancel_command)))
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(1)
        return side_panel(layout)

    # ---- the history and the inspector ----
    def selected_part(self):
        row = self.parts.currentRow()
        return self.project.data['solids'][row] if 0 <= row < len(self.project.data['solids']) else None

    def select_part_id(self, part_id):
        self.parts.setCurrentRow(next((i for i, p in enumerate(self.project.data['solids']) if p['id'] == part_id), -1))

    def refresh_parts(self, d):
        self.parts.clear()
        self.boolean_other.clear()
        used = {s for solid in d['solids'] for s in solid.get('operands', [])}
        for part in d['solids']:
            # parts that later features were built from stay listed as editable history
            verb = VERBS.get(part['operation'], part['operation'])
            item = QListWidgetItem(part['name'] + ' · ' + verb + (' · history' if part['id'] in used else ''))
            item.setData(Qt.ItemDataRole.UserRole, {'name': part['name'], 'note': verb + (' · inside a later step' if part['id'] in used else ''),
                                                    'icon': SOLID_ICONS.get(part['operation'], 'box'), 'color': part['color'], 'folded': part['id'] in used})
            self.parts.addItem(item)
            self.boolean_other.addItem(part['name'], part['id'])

    def select_part(self, row):
        solid = self.selected_part()
        self.inspector_empty.setVisible(solid is None)
        self.inspector_body.setVisible(solid is not None)
        if not solid:
            self.viewport.selected_id = ''
            self.viewport.update()
            return
        self._loading_part = True
        self.part_name.setText(solid['name'])
        self.part_color.setStyleSheet(f"QPushButton {{ background: {solid['color']}; border: 1px solid {self.colors['border']}; border-radius: 7px; padding: 0; }}")
        shaped = False
        profile = False
        if solid['operation'] in ('extrude', 'revolve'):
            sketch = next(s for s in self.project.data['sketches'] if s['id'] == solid['sketchId'])
            entity = sketch['entities'][0]
            profile = entity['type'] == 'profile'
            for key, field in self.dimensions.items():
                show = (key == 'depth' and solid['operation'] == 'extrude') or (key in entity and solid['operation'] == 'extrude')
                field.setEnabled(show)
                self.part_form.setRowVisible(field, show)
                shaped = shaped or show
                field.setValue(solid['depth'] if key == 'depth' and show else entity.get(key, 1))
        else:
            for field in self.dimensions.values():
                field.setEnabled(False)
                self.part_form.setRowVisible(field, False)
        self.size_title.setVisible(shaped)
        self.edit_outline_button.setVisible(profile)
        lockable = solid['operation'] == 'extrude' and not profile
        for widget in (self.rule_title, self.constraint_property, self.constraint_value, self.constraint_button):
            widget.setVisible(lockable)
        self._fill_feature_fields(solid)
        self.position_field.set_values(solid['position'])
        self.rotation_field.set_values(solid['rotation'])
        self._loading_part = False
        self.viewport.selected_id = solid['id']
        self.viewport.update()
        if self.geometry and solid['id'] in self.geometry.meshes:
            bounds = self.geometry.meshes[solid['id']].bounds()
            try:
                volume = f'{self.geometry.volume(solid["id"]):,.1f} mm³'
            except ValueError:
                volume = 'needs the CAD engine'
            self.measurement.setText('Bounds: ' + ' × '.join(f'{b-a:.1f}' for a, b in bounds) + ' mm\nVolume: ' + volume)
        else:
            self.measurement.clear()

    def _fill_feature_fields(self, solid):
        """Every feature stays editable after it is made: that is what makes the model parametric."""
        while self.feature_form.rowCount():
            self.feature_form.removeRow(0)
        self.feature_fields = {}
        op = solid['operation']

        def add(key, label, widget):
            self.feature_form.addRow(label, widget)
            self.feature_fields[key] = widget
            (widget.valueChanged if hasattr(widget, 'valueChanged') else widget.currentIndexChanged).connect(self.inspector_changed)

        def choice(key, label, options, value):
            box = QComboBox()
            box.setAccessibleName(label)
            for title, data in options:
                box.addItem(title, data)
            box.setCurrentIndex(max(0, box.findData(value)))
            add(key, label, box)

        if op == 'revolve':
            add('angle', 'Angle (°)', number_box(solid['angle'], 1, 360))
            choice('axis', 'Around', [('Y axis', 'Y'), ('X axis', 'X')], solid['axis'])
        elif op in ('fillet', 'chamfer'):
            add('radius', 'Radius (mm)' if op == 'fillet' else 'Size (mm)', number_box(solid['radius'], .01, 1000))
            if isinstance(solid['edges'], str):
                choice('edges', 'Edges', EDGE_CHOICES, solid['edges'])
        elif op == 'shell':
            add('thickness', 'Wall (mm)', number_box(solid['thickness'], .01, 1000))
            choice('openFace', 'Open at', [('The top', 'top'), ('The bottom', 'bottom')], solid['openFace'])
        elif op == 'pattern':
            add('count', 'Copies', number_box(solid['count'], 2, 32, 0))
            if solid['pattern'] == 'circular':
                add('angle', 'Spread (°)', number_box(solid['angle'], 1, 360))
                choice('axis', 'Around', [('Z axis', 'Z'), ('X axis', 'X'), ('Y axis', 'Y')], solid['axis'])
            else:
                step = Vec3(label='Step')
                step.set_values(solid['offset'])
                self.feature_form.addRow('Step', step)
                self.feature_fields['offset'] = step
                step.changed.connect(self.inspector_changed)
        elif op == 'mirror':
            choice('plane', 'Across', [('YZ plane', 'YZ'), ('XZ plane', 'XZ'), ('XY plane', 'XY')], solid['plane'])
        self.feature_title.setVisible(bool(self.feature_fields))

    def inspector_changed(self, *_args):
        if not self._loading_part and not self._refreshing:
            self.apply_dimensions()

    def add_shape(self, kind):
        def add():
            part_id = self.project.add_sketch(kind)
            self.simulation = None
            self.refresh(fit=True)
            self.select_part_id(part_id)
        self.guard(add)

    def apply_checked(self, edit):
        """Keep an edit only if the model still builds, so one bad number can never break the design."""
        def apply():
            candidate = MakerProject(deepcopy(self.project.data))
            try:
                candidate.change(edit)
                GeometryEngine(candidate.data).build()
            except ValueError:
                self.refresh()
                raise
            if self.project.change(edit):
                self.timer.stop()
                self.animation_timer.stop()
                self.simulation = None
                self.refresh()
        self.guard(apply)

    def apply_dimensions(self):
        solid = self.selected_part()
        if not solid:
            return
        fields = {key: (field.values() if hasattr(field, 'values') else field.value() if hasattr(field, 'value') else field.currentData())
                  for key, field in self.feature_fields.items()}

        def edit(d):
            part = next(s for s in d['solids'] if s['id'] == solid['id'])
            part.update(name=self.part_name.text() or part['name'], position=self.position_field.values(), rotation=self.rotation_field.values())
            for key, value in fields.items():
                part[key] = int(value) if key == 'count' else value
            if part['operation'] == 'extrude':
                part['depth'] = self.dimensions['depth'].value()
                sketch = next(s for s in d['sketches'] if s['id'] == part['sketchId'])
                entity = sketch['entities'][0]
                for key in ('width', 'height', 'radius'):
                    if key in entity:
                        entity[key] = self.dimensions[key].value()
                if 'sides' in entity:
                    entity['sides'] = int(round(self.dimensions['sides'].value()))
                for c in sketch['constraints']:
                    if c.get('entityId') == entity['id'] and 'property' in c:
                        c['value'] = entity[c['property']]
        self.apply_checked(edit)

    def choose_part_color(self):
        solid = self.selected_part()
        if not solid:
            return
        color = QColorDialog.getColor(QColor(solid['color']), self, 'Part colour')
        if color.isValid():
            self.change(lambda d: next(s for s in d['solids'] if s['id'] == solid['id']).update(color=color.name()))

    def add_constraint(self):
        part = self.selected_part()
        if not part or part['operation'] != 'extrude':
            return
        sketch = next(s for s in self.project.data['sketches'] if s['id'] == part['sketchId'])

        def apply():
            self.project.constrain(sketch['id'], sketch['entities'][0]['id'], self.constraint_property.currentText(), self.constraint_value.value())
            self.refresh(fit=True)
        self.guard(apply)

    def duplicate_part(self):
        solid = self.selected_part()
        if not solid:
            self.tell('Select a part to duplicate.')
            return

        def edit(d):
            by_id = {s['id']: s for s in d['solids']}
            copies = {}

            def clone(part_id):
                if part_id in copies:
                    return copies[part_id]
                copy = deepcopy(by_id[part_id])
                copy['id'] = copies[part_id] = identifier()
                if 'operands' in copy:
                    copy['operands'] = [clone(o) for o in copy['operands']]
                if 'sketchId' in copy:
                    sketch = deepcopy(next(s for s in d['sketches'] if s['id'] == copy['sketchId']))
                    sketch['id'] = copy['sketchId'] = identifier()
                    moved = {}
                    for entity in sketch['entities']:
                        moved[entity['id']] = entity['id'] = identifier()
                    for rule in sketch['constraints']:
                        rule['entityId'] = moved[rule['entityId']]
                    d['sketches'].append(sketch)
                d['solids'].append(copy)
                return copy['id']
            top = clone(solid['id'])
            part = next(s for s in d['solids'] if s['id'] == top)
            part['name'] = (part['name'] + ' copy')[:120]
            part['position'] = [part['position'][0] + 10, part['position'][1] + 10, part['position'][2]]
            self._new_copy = top
        self.apply_checked(edit)
        self.select_part_id(self._new_copy)

    def delete_part(self):
        solid = self.selected_part()
        if not solid:
            self.tell('Select a part to delete.')
            return
        from ..animation import remove_joint

        def edit(d):
            gone = {solid['id']}
            for part in d['solids']:                # solids come in build order, so one pass finds every dependant
                if gone & set(part.get('operands', [])):
                    gone.add(part['id'])
            d['solids'] = [s for s in d['solids'] if s['id'] not in gone]
            d['sketches'] = [k for k in d['sketches'] if any(s.get('sketchId') == k['id'] for s in d['solids'])]
            for joint in list(d['robot']['joints']):
                if joint['parentId'] in gone or joint['childId'] in gone:
                    d['robot']['joints'].remove(joint)
                    d['robot']['tests'] = [t for t in d['robot']['tests'] if t.get('jointId') != joint['id']]
                    remove_joint(d, joint['id'])
        self.change(edit, fit=True)
        self.tell(f'Deleted {solid["name"]}. Undo brings it back.')

    # ---- commands: every feature runs in the inspector with a live preview ----
    def start_feature(self, kind):
        part = self.selected_part()
        if not part:
            self.tell('Select a part first.')
            return None
        if kind in ('union', 'cut', 'intersect', 'gap') and len(self.project.data['solids']) < 2:
            self.tell('Add a second part first.')
            return None
        self.cancel_command()
        while self.command_form.rowCount():
            row = self.command_form.takeRow(0)
            for item in (row.labelItem, row.fieldItem):
                widget = item.widget() if item else None
                if widget is self.boolean_other:
                    widget.hide()
                    widget.setParent(self.command_host)
                elif widget:
                    widget.deleteLater()
        fields = {}
        title, action = COMMANDS[kind]
        self.command_title.setText(title)
        self.command_about.setText(part['name'])
        self.command_ok.setText(action)
        self.command_note.setText('')

        def add(key, label, widget):
            fields[key] = widget
            self.command_form.addRow(label, widget)
            signal = getattr(widget, 'valueChanged', None) or getattr(widget, 'changed', None) or widget.currentIndexChanged
            signal.connect(lambda *_: self.command_timer.start())
            return widget

        def choice(key, label, options):
            box = QComboBox()
            box.setAccessibleName(label)
            for text_, data in options:
                box.addItem(text_, data)
            return add(key, label, box)

        bounds = self.geometry.meshes[part['id']].bounds() if self.geometry and part['id'] in self.geometry.meshes else [[0, 10]] * 3
        if kind == 'hole':
            add('diameter', 'Diameter (mm)', number_box(5, .1, 100000))
            add('depth', 'Depth (0 = through)', number_box(0, 0, 100000))
            add('x', 'Centre X (mm)', number_box(sum(bounds[0]) / 2, -100000, 100000))
            add('y', 'Centre Y (mm)', number_box(sum(bounds[1]) / 2, -100000, 100000))
        elif kind == 'pattern':
            choice('pattern', 'Copies go', [('In a row', 'linear'), ('Around an axis', 'circular')])
            add('count', 'How many', number_box(4, 2, 32, 0))
            step = Vec3(label='Step')
            step.set_values([round(bounds[0][1] - bounds[0][0] + 5, 2), 0, 0])
            add('offset', 'Step (mm)', step)
            choice('axis', 'Around', [('Z axis', 'Z'), ('X axis', 'X'), ('Y axis', 'Y')])
            add('angle', 'Spread (°)', number_box(360, 1, 360))

            def show_rows():
                linear = fields['pattern'].currentData() == 'linear'
                self.command_form.setRowVisible(fields['offset'], linear)
                self.command_form.setRowVisible(fields['axis'], not linear)
                self.command_form.setRowVisible(fields['angle'], not linear)
            fields['pattern'].currentIndexChanged.connect(show_rows)
            show_rows()
        elif kind == 'mirror':
            choice('plane', 'Reflect', [('Left and right (YZ)', 'YZ'), ('Front and back (XZ)', 'XZ'), ('Top and bottom (XY)', 'XY')])
        elif kind in ('union', 'cut', 'intersect', 'gap'):
            self.command_form.addRow('With', self.boolean_other)
            self.boolean_other.show()
            others = [i for i in range(self.boolean_other.count()) if self.boolean_other.itemData(i) != part['id']]
            if self.boolean_other.currentData() == part['id'] and others:
                self.boolean_other.setCurrentIndex(others[-1])
        else:
            add('size', {'fillet': 'Radius (mm)', 'chamfer': 'Size (mm)', 'shell': 'Wall (mm)'}[kind], number_box(2, .01, 1000))
            choice('choice', 'Open at' if kind == 'shell' else 'Edges', [('The top', 'top'), ('The bottom', 'bottom')] if kind == 'shell' else EDGE_CHOICES + [('Pick on the model', 'pick')])
            if kind != 'shell':
                fields['choice'].currentIndexChanged.connect(self.toggle_edge_pick)
        self.command = {'kind': kind, 'part': part['id'], 'fields': fields}
        self.inspector_stack.setCurrentIndex(1)
        self.go('Design')
        if kind == 'gap':
            self.measure_clearance()
        else:
            self.preview_command()
        return self.command

    def command_params(self):
        kind, fields = self.command['kind'], self.command['fields']
        if kind == 'pattern':
            params = {'pattern': fields['pattern'].currentData(), 'count': int(fields['count'].value())}
            params.update({'offset': fields['offset'].values()} if params['pattern'] == 'linear'
                          else {'axis': fields['axis'].currentData(), 'angle': fields['angle'].value()})
            return params
        if kind == 'mirror':
            return {'plane': fields['plane'].currentData()}
        if kind == 'shell':
            return {'thickness': fields['size'].value(), 'openFace': fields['choice'].currentData()}
        edges = fields['choice'].currentData()
        if edges == 'pick':
            lines = self.viewport.pick_lines
            near = [list(lines[i][0]) for i in sorted(self.viewport.picked)]
            if not near:
                raise ProjectError('Click the edges you want on the model.')
            edges = {'near': near}
        return {'radius': fields['size'].value(), 'edges': edges}

    def command_edit(self, project):
        kind, part, fields = self.command['kind'], self.command['part'], self.command['fields']
        if kind == 'hole':
            return self.make_hole(project, part, *(fields[k].value() for k in ('x', 'y', 'diameter', 'depth')))
        if kind in ('union', 'cut', 'intersect'):
            other = self.boolean_other.currentData()
            if other == part:
                raise ProjectError('Choose a different part.')
            return project.boolean(kind, part, other)
        return project.add_feature(kind, part, **self.command_params())

    def preview_command(self):
        if not self.command or self.command['kind'] == 'gap':
            if self.command:
                self.measure_clearance()
            return
        try:
            candidate = MakerProject(deepcopy(self.project.data))
            solid_id = self.command_edit(candidate)
            engine = GeometryEngine(candidate.data).build()
            if not self.viewport.pick_lines:
                self.viewport.set_meshes(engine.visible_meshes())
                self.viewport.selected_id = solid_id
            self.command_note.setObjectName('MakerMono')
            self.command_note.setText(f'Volume after: {engine.volume(solid_id):,.1f} mm³')
            self.command_ok.setEnabled(True)
        except ValueError as exc:
            self.command_note.setObjectName('MakerProblem')
            self.command_note.setText(str(exc))
            self.command_ok.setEnabled(False)
        self.command_note.style().unpolish(self.command_note)
        self.command_note.style().polish(self.command_note)

    def accept_command(self):
        if not self.command:
            return None
        if self.command['kind'] == 'gap':
            self.measure_clearance()
            return None
        solid_id = self.guard(lambda: self.apply_built(self.command_edit))
        if solid_id:
            self.cancel_command()
            self.select_part_id(solid_id)
        return solid_id

    def toggle_edge_pick(self):
        picking = self.command is not None and self.command['fields']['choice'].currentData() == 'pick'
        self.viewport.set_pick(self.geometry.edge_lines(self.command['part']) if picking else [])

    def edge_pick_changed(self):
        self.command_timer.start()

    def cancel_command(self):
        self.command_timer.stop()
        self.viewport.set_pick([])
        was_running = self.command is not None
        self.command = None
        self.inspector_stack.setCurrentIndex(0)
        if was_running and self.geometry:
            self.viewport.set_meshes(self.geometry.visible_meshes())
            part = self.selected_part()
            self.viewport.selected_id = part['id'] if part else ''

    def add_feature(self, operation, base_id, **params):
        def apply():
            solid_id = self.apply_built(lambda project: project.add_feature(operation, base_id, **params))
            self.select_part_id(solid_id)
            return solid_id
        return self.guard(apply)

    def boolean(self, operation):
        first = self.selected_part()
        second = self.boolean_other.currentData()
        if not first or not second:
            return None

        def apply():
            solid_id = self.apply_built(lambda project: project.boolean(operation, first['id'], second))
            self.select_part_id(solid_id)
            return solid_id
        return self.guard(apply)

    def make_hole(self, project, base_id, x, y, diameter, depth=0):
        """A round hole straight down (-Z) from the part's top: a cylinder cut, so every client can build it."""
        bottom, top = GeometryEngine(project.data).build().meshes[base_id].bounds()[2]
        length, start = (top - bottom + 2, bottom - 1) if depth <= 0 else (depth, top - depth)
        base_name = next(s['name'] for s in project.data['solids'] if s['id'] == base_id)
        cutter = project.add_sketch('circle', radius=diameter / 2, depth=length)

        def place(d):
            solid = next(s for s in d['solids'] if s['id'] == cutter)
            next(s for s in d['sketches'] if s['id'] == solid['sketchId'])['entities'][0].update(x=x, y=y)
            solid.update(name='Hole cutter', position=[0, 0, start])
        project.change(place)
        hole = project.boolean('cut', base_id, cutter)
        project.change(lambda d: next(s for s in d['solids'] if s['id'] == hole).update(name=f'Drilled {base_name}'[:120]))
        return hole

    def drill_hole(self, base_id, x, y, diameter, depth=0):
        def apply():
            solid_id = self.apply_built(lambda project: self.make_hole(project, base_id, x, y, diameter, depth))
            self.select_part_id(solid_id)
            return solid_id
        return self.guard(apply)

    def apply_built(self, edit_project):
        """Make an edit on a copy and keep it only if the CAD engine can build the result."""
        candidate = MakerProject(deepcopy(self.project.data))
        result = edit_project(candidate)
        GeometryEngine(candidate.data).build()
        self.project.change(lambda d: (d.clear(), d.update(deepcopy(candidate.data))))
        self.simulation = None
        self.refresh(fit=True)
        return result

    def measure_clearance(self):
        first = self.selected_part()
        other_id = self.boolean_other.currentData()
        if not first or not other_id or first['id'] == other_id:
            self.tell('Select two different parts to compare.')
            return None

        def measure():
            # Rebuild from the current document, never use a stale viewport.
            engine = GeometryEngine(self.project.data).build()
            other = next(p for p in self.project.data['solids'] if p['id'] == other_id)
            result = clearance(
                engine.meshes[first['id']].bounds(), engine.meshes[other_id].bounds(),
                first_shape=engine.shapes[first['id']].val() if engine.use_kernel else None,
                second_shape=engine.shapes[other_id].val() if engine.use_kernel else None)
            axes = ' · '.join(f'{axis}: {value:.2f}' for axis, value in zip('XYZ', result['gaps']))
            if result['method'] == 'kernel':
                contact = {'separated': 'Parts are separated.',
                           'touching': 'Parts touch (within CAD kernel tolerance).',
                           'intersecting': 'Parts are intersecting (shared solid volume).'}[result['status']]
                summary = (f'Closest-surface clearance: {result["distance"]:.6g} mm\n{contact}\n'
                           'Measured from CAD solids in the design pose, within kernel tolerance.')
            else:
                summary = ('Bounding-box fallback, CAD kernel unavailable.\n'
                           f'Box clearance estimate: {result["distance"]:.6g} mm\n'
                           'Measured from mesh bounding boxes in the design pose. '
                           'Zero means boxes overlap or touch; it does not prove that surfaces touch. '
                           'This is not an exact surface-clearance or collision test.')
            report = (f'{first["name"]} → {other["name"]}\n\n{summary}\n\nMesh bounding-box diagnostics\n'
                      f'World-axis box gaps (mm)\n{axes}\n'
                      f'Box separation: {result["boxDistance"]:.2f} mm\n'
                      f'Box-center distance: {result["centerDistance"]:.2f} mm')
            self.show_gap(report)
            return report
        return self.guard(measure)

    def show_gap(self, report):
        self.command_note.setObjectName('MakerCaption')
        self.command_note.setText(report)
        self.command_note.style().unpolish(self.command_note)
        self.command_note.style().polish(self.command_note)

    # ---- sketching happens in the page, not in a pop-up ----
    def draw_outline(self):
        self.cancel_command()
        self.sketch_target = None
        self.sketcher.start()
        self.show_sketcher(True)

    def edit_outline(self):
        solid = self.selected_part()
        sketch = next((s for s in self.project.data['sketches'] if solid and s['id'] == solid.get('sketchId')), None)
        if sketch is None or sketch['entities'][0]['type'] != 'profile':
            return
        self.cancel_command()
        self.sketch_target = solid['id']
        entity = sketch['entities'][0]
        self.sketcher.start(entity, sketch['plane'], solid.get('depth', 10),
                            {'angle': solid['angle'], 'axis': solid['axis']} if solid['operation'] == 'revolve' else None, sketch['constraints'])
        self.show_sketcher(True)

    def show_sketcher(self, showing):
        self.design_center.setCurrentIndex(1 if showing else 0)
        self.inspector_stack.setCurrentIndex(2 if showing else 0)
        self.ribbon.setEnabled(not showing)
        self.parts.setEnabled(not showing)

    def finish_sketch(self, accepted):
        self.show_sketcher(False)
        if not accepted:
            return
        target = self.sketch_target
        editor = self.sketcher
        if target is None:
            self.add_outline(editor.points(), editor.plane(), editor.depth(), editor.revolve(), editor.bulges(), editor.rules(), editor.smooth())
            return

        def edit(d):
            solid = next(s for s in d['solids'] if s['id'] == target)
            sketch = next(s for s in d['sketches'] if s['id'] == solid['sketchId'])
            entity = sketch['entities'][0]
            entity['points'] = editor.points()
            entity.pop('bulges', None)
            entity.pop('smooth', None)
            if editor.smooth():
                entity['smooth'] = True
            elif any(editor.bulges()):
                entity['bulges'] = editor.bulges()
            sketch['plane'] = editor.plane()
            sketch['constraints'] = [dict(rule, entityId=entity['id']) for rule in editor.rules()]
            revolve = editor.revolve()
            for key in ('depth', 'angle', 'axis'):
                solid.pop(key, None)
            solid.update({'operation': 'revolve', **revolve} if revolve else {'operation': 'extrude', 'depth': editor.depth()})
        self.apply_checked(edit)

    def add_outline(self, points, plane='XY', depth=10, revolve=None, bulges=None, rules=None, smooth=False):
        def apply():
            solid_id = self.apply_built(lambda project: project.add_profile(points, plane, depth, revolve, bulges=bulges, rules=rules, smooth=smooth))
            self.select_part_id(solid_id)
            return solid_id
        return self.guard(apply)

    # ---- files ----
    def import_part(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Import a part', '', '3D files (*.stl *.step *.stp)')
        if path:
            self.import_path(path)

    def import_path(self, path):
        from ..importer import read_part

        def apply():
            part = read_part(path)
            solid_id = self.apply_built(lambda project: project.add_import(part))
            self.select_part_id(solid_id)
            self.tell(f'Imported {part["source"]}.')
            return solid_id
        return self.guard(apply)

    def export_part(self):
        part = self.selected_part()
        if not part or not self.geometry:
            self.tell('Select a part to export.')
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Export part', part['name'] + '.stl', 'STL mesh (*.stl);;3MF print file (*.3mf);;STEP solid (*.step)')
        if path:
            def export():
                self.geometry.export(part['id'], path)
                self.exported = True
                self.note_made('part')
                self.tell('Exported ' + str(path).rsplit('/', 1)[-1])
            self.guard(export)

    def export_all_3mf(self):
        if not self.geometry or not self.project.data['solids']:
            self.tell('Add a part before exporting a 3MF file.')
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Export all parts for printing', self.project.data['name'] + '.3mf', '3MF print file (*.3mf)')
        if path:
            def export():
                self.geometry.export_3mf(path)
                self.exported = True
                self.note_made('print')
                self.tell('Exported ' + str(path).rsplit('/', 1)[-1])
            self.guard(export)
