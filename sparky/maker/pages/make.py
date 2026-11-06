"""Make: turn the project into real things. Every file you need, and a build sheet to work from."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from ...ide.projects import atomic_write
from ..icons import pixmap
from ..robotics import export_urdf
from ..ui import compact, text
from ..workflow import build_sheet, safe_filename, sheet_html
from .common import button, section, side_panel, side_split, wrap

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
        main.setContentsMargins(0, 0, 0, 0)
        self.sheet_view = QTextBrowser()
        self.sheet_view.setObjectName('MakerSheet')
        self.sheet_view.setOpenLinks(False)
        self.sheet_view.setOpenExternalLinks(False)
        self.sheet_view.setAccessibleName('Build sheet preview')
        main.addWidget(self.sheet_view)
        return side_split(side_panel(left), wrap(main), [380, 720])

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

    def refresh_make(self):
        for mark, glyph in self.make_icons:
            mark.setPixmap(pixmap(glyph, self.colors['muted'], 20))
        for key, widget in self.make_marks.items():
            widget.setText('Done ✓' if key in self.made else 'Export…')
        scroll = self.sheet_view.verticalScrollBar().value()
        self.sheet_view.setHtml(sheet_html(self.sheet()))
        self.sheet_view.verticalScrollBar().setValue(scroll)
