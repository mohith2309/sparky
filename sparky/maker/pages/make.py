"""Make: turn the project into real things. Every file you need, and a build sheet to work from."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QCheckBox, QFileDialog, QFrame, QListWidget, QListWidgetItem, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from ...ide.projects import atomic_write
from ..icons import pixmap
from ..robotics import export_urdf
from ..ui import compact, text
from ..widgets import PartCard
from ..workflow import BUILD_DAY, build_sheet, safe_filename, sheet_html, wire_steps
from .common import art, button, scroll, section, side_panel, side_split, wrap

ROWS = (('PRINT IT', (('part', 'stage_design', 'This part', 'STL, 3MF or STEP for the selected part.', 'export_part'),
                      ('print', 'stage_make', 'All parts', 'One coloured 3MF file for a slicer.', 'export_all_3mf'))),
        ('PROGRAM IT', (('sketch', 'chip_small', 'Arduino sketch', 'Real code for a real Uno.', 'export_arduino'),)),
        ('SHOW IT', (('gif', 'film', 'Animation', 'A looping GIF of your hinges moving.', 'export_animation_gif'),
                     ('robot', 'robot', 'Robot file', 'URDF and meshes for ROS, Gazebo or MuJoCo.', 'export_robot'))),
        ('BUILD IT', (('sheet', 'file_html', 'Build sheet', 'Shopping list, parts, pins and wiring, as a page or PDF.', 'export_sheet'),)),
        ('KEEP IT', (('project', 'save', 'Project file', 'The editable source of everything here.', 'save'),)))


class MakePage:
    def make_page(self):
        left = QVBoxLayout()
        left.addWidget(text('Make it real', 'MakerHeading'))
        left.addWidget(text('Everything you need to build this, in one place.', 'MakerCaption'))
        self.make_marks = {}
        self.make_icons = []
        host = QWidget()
        host.setObjectName('MakerPanel')
        self.focus_targets['make-list'] = host
        stack = QVBoxLayout(host)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(4)
        for title, rows in ROWS:
            stack.addWidget(section(title))
            for key, glyph, name, detail, action in rows:
                line = QHBoxLayout()
                line.setSpacing(10)
                mark = QLabel()
                mark.setFixedSize(22, 22)
                self.make_icons.append((mark, glyph))
                line.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
                words = QVBoxLayout()
                words.setSpacing(0)
                words.addWidget(text(name, 'MakerBody2'))
                words.addWidget(text(detail, 'MakerCaption'))
                line.addLayout(words, 1)
                self.make_marks[key] = compact(button('Export…', getattr(self, action)))
                line.addWidget(self.make_marks[key], 0, Qt.AlignmentFlag.AlignVCenter)
                stack.addLayout(line)
        left.addWidget(host)
        left.addStretch(1)
        main = QVBoxLayout()
        main.setContentsMargins(20, 14, 20, 0)
        main.setSpacing(6)
        main.addWidget(text('⚠  Ask a grown-up before soldering or using a battery pack.', 'MakerBadge', False))
        main.addWidget(section('BUILD DAY'))
        main.addWidget(text('Tick each step after you do it for real. It is yours, and it is optional.', 'MakerCaption'))
        self.build_steps = {}
        for key, image, title, line in BUILD_DAY:
            tick = QCheckBox()
            tick.setAccessibleName(f'{title}: done')
            tick.toggled.connect(lambda done, k=key: self.tick_build_step(k, done))
            card_ = PartCard(title, line, art(image))
            card_.setEnabled(True)
            card_.clicked.connect(lambda _checked=False, t=tick: t.toggle())
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(tick)
            row.addWidget(card_, 1)
            main.addLayout(row)
            self.build_steps[key] = (tick, card_)
            if key == 'wire':
                self.wire_steps_button = QPushButton('Show the wires one by one  ▸')
                self.wire_steps_button.setObjectName('MakerQuiet')
                self.wire_steps_button.setCheckable(True)
                self.wire_steps_button.toggled.connect(self.toggle_wire_steps)
                main.addWidget(self.wire_steps_button, 0, Qt.AlignmentFlag.AlignLeft)
                self.wire_list = QListWidget()
                self.wire_list.setAccessibleName('Wires to connect on the real board, one per line. Space ticks one.')
                self.wire_list.setObjectName('MakerWireSteps')
                self.wire_list.setFixedHeight(220)
                self.wire_list.itemChanged.connect(self.tick_wire)
                self.wire_list.hide()
                main.addWidget(self.wire_list)
        main.addWidget(section('BUILD SHEET'))
        self.sheet_view = QTextBrowser()
        self.sheet_view.setMinimumHeight(460)
        self.sheet_view.setObjectName('MakerSheet')
        self.sheet_view.setOpenLinks(False)
        self.sheet_view.setOpenExternalLinks(False)
        self.sheet_view.setAccessibleName('Build sheet preview')
        main.addWidget(self.sheet_view)
        return side_split(side_panel(left), scroll(wrap(main)), [380, 720])

    def note_made(self, key):
        self.made.add(key)
        if key in self.make_marks:
            self.make_marks[key].setText('Done ✓')
        self.update_guide()

    def export_robot(self):
        folder = QFileDialog.getExistingDirectory(self, 'Choose where the robot folder goes')
        if not folder:
            return None
        target = self.guard(lambda: export_urdf(self.project.data, folder))
        if target is not None:
            self.note_made('robot')
            self.tell(f'Robot exported to {target}. Links sit at their hinge pivots; servo-driven hinges carry ROS transmissions.')
        return target

    def sheet(self):
        return build_sheet(self.project.data, self.geometry)

    def export_sheet(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, 'Save build sheet', safe_filename(self.project.data['name']) + '-build-sheet.html', 'Web page (*.html);;PDF (*.pdf)')
            if not path:
                return None
        html = sheet_html(self.sheet())

        def write():
            if str(path).lower().endswith('.pdf'):
                from PyQt6.QtGui import QPageSize, QPdfWriter, QTextDocument
                document = QTextDocument()
                document.setHtml(html)
                writer = QPdfWriter(str(path))
                writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
                document.print(writer)
            else:
                atomic_write(path, html)
            self.note_made('sheet')
            self.tell('Build sheet saved.')
            return path
        return self.guard(write)

    def toggle_wire_steps(self, shown):
        self.wire_list.setVisible(shown)
        self.wire_steps_button.setText('Hide the wires  ▾' if shown else 'Show the wires one by one  ▸')

    def tick_wire(self, item):
        if self._refreshing or getattr(self, '_filling_wires', False):
            return
        wire_id, done = item.data(Qt.ItemDataRole.UserRole), item.checkState() == Qt.CheckState.Checked

        def edit(d):
            day = d['extensions'].setdefault('buildDay', {'done': []})
            have = [w for w in day.get('wires', []) if w != wire_id]
            day['wires'] = have + [wire_id] if done else have
        self.change(edit)

    def tick_build_step(self, key, done):
        if self._refreshing:
            return

        def edit(d):
            day = d['extensions'].setdefault('buildDay', {'done': []})
            day['done'] = [k for k, *_ in BUILD_DAY if (k in day['done'] and k != key) or (k == key and done)]
        self.change(edit)
        if done:
            left = [title for k, _i, title, _l in BUILD_DAY if k not in self.project.data['extensions']['buildDay']['done']]
            self.tell('Nice! Next: ' + left[0] + '.' if left else 'Build day done. You made a real thing!')

    def refresh_make(self):
        day = self.project.data['extensions'].get('buildDay') or {}
        done = set(day.get('done', []))
        wired = set(day.get('wires', []))
        self._filling_wires = True
        self.wire_list.clear()
        steps = wire_steps(self.project.data['circuit'])
        for number, step in enumerate(steps, 1):
            item = QListWidgetItem(f'{number}. {step["text"]}')
            item.setData(Qt.ItemDataRole.UserRole, step['id'])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if step['id'] in wired else Qt.CheckState.Unchecked)
            self.wire_list.addItem(item)
        self._filling_wires = False
        self.wire_steps_button.setVisible(bool(steps))
        if steps:
            count = sum(1 for s in steps if s['id'] in wired)
            self.wire_steps_button.setText(('Hide the wires  ▾' if self.wire_list.isVisible() else f'Show the wires one by one ({count} of {len(steps)} done)  ▸'))
        for key, (tick, card_) in self.build_steps.items():
            tick.blockSignals(True)
            tick.setChecked(key in done)
            tick.blockSignals(False)
            card_.colors, card_.scale = self.colors, self.scale
            card_.setFixedHeight(round(72 * self.scale))
            card_.update()
        for mark, glyph in self.make_icons:
            mark.setPixmap(pixmap(glyph, self.colors['muted'], 20))
        for key, widget in self.make_marks.items():
            widget.setText('Done ✓' if key in self.made else 'Export…')
        scroll = self.sheet_view.verticalScrollBar().value()
        self.sheet_view.setHtml(sheet_html(self.sheet()))
        self.sheet_view.verticalScrollBar().setValue(scroll)
