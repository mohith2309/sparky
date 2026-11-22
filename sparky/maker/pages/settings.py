"""Settings: how Sparky looks. Theme and accent travel with the project."""
import json
from pathlib import Path

from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QCheckBox, QColorDialog, QComboBox, QFileDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ...ide import design
from ...ide.projects import atomic_write
from ..project import ProjectError
from ..ui import compact, text
from .common import button, form_layout, scroll, section


class SettingsPage:
    def customize_page(self):
        page = QWidget()
        page.setObjectName('MakerPage')
        outer = QHBoxLayout(page)
        outer.setContentsMargins(24, 28, 24, 28)
        layout = QVBoxLayout()
        layout.setSpacing(10)
        outer.addStretch(1)
        outer.addLayout(layout, 5)
        outer.addStretch(1)
        layout.addWidget(text('Make it yours', 'MakerDisplay'))
        layout.addWidget(text('Theme and accent travel with the project.', 'MakerLead'))
        form = form_layout()
        self.theme_picker = QComboBox()
        self.theme_picker.setAccessibleName('Theme')
        for key, value in design.THEMES.items():
            self.theme_picker.addItem(value['name'], key)
        self.theme_picker.currentIndexChanged.connect(self.choose_base_theme)
        form.addRow('Theme', self.theme_picker)
        self.theme_scale = QComboBox()
        self.theme_scale.setAccessibleName('Text size')
        for scale in (.8, 1, 1.15, 1.3, 1.5):
            self.theme_scale.addItem(f'{round(scale*100)}%', scale)
        self.theme_scale.currentIndexChanged.connect(lambda _: self.change(lambda d: d['appearance'].update(fontScale=self.theme_scale.currentData())))
        form.addRow('Text size', self.theme_scale)
        layout.addLayout(form)
        self.reduce_motion = QCheckBox('Reduce interface motion (mechanisms play only when asked)')
        self.reduce_motion.toggled.connect(lambda checked: self.change(lambda d: d['appearance'].update(reducedMotion=checked)))
        layout.addWidget(self.reduce_motion)
        layout.addWidget(section('COLOURS'))
        row = QHBoxLayout()
        row.addWidget(compact(button('Choose an accent…', self.choose_accent)))
        row.addStretch(1)
        layout.addLayout(row)
        custom = QHBoxLayout()
        self.color_token = QComboBox()
        self.color_token.setAccessibleName('Colour to change')
        for key, label in [('bg', 'Background'), ('surface', 'Surface'), ('panel', 'Panel'), ('panel2', 'Secondary panel'), ('text', 'Main text'), ('muted', 'Secondary text'), ('border', 'Borders'), ('editor_bg', 'Editor'), ('stage_bg', '3D stage'), ('stage_grid', '3D grid')]:
            self.color_token.addItem(label, key)
        custom.addWidget(self.color_token, 1)
        custom.addWidget(compact(button('Choose colour…', self.choose_token_color)))
        layout.addLayout(custom)
        self.theme_contrast = QLabel()
        self.theme_contrast.setWordWrap(True)
        self.theme_contrast.setObjectName('MakerCaption')
        layout.addWidget(self.theme_contrast)
        layout.addWidget(button('Reset custom colours', lambda: self.change(lambda d: d['appearance'].pop('customColors', None)), 'MakerQuiet'))
        layout.addWidget(section('SHARE A THEME'))
        files = QHBoxLayout()
        files.addWidget(compact(button('Save theme file…', self.export_theme)))
        files.addWidget(compact(button('Load theme file…', self.import_theme)))
        files.addStretch(1)
        layout.addLayout(files)
        layout.addStretch(1)
        return scroll(page)

    def toggle_theme(self):
        theme = 'daylight' if design.is_dark(design.theme(self.project.data['appearance']['theme'])) else 'midnight'
        self.theme_picker.setCurrentIndex(self.theme_picker.findData(theme))

    def choose_accent(self):
        color = QColorDialog.getColor(QColor(self.project.data['appearance']['accent']), self, 'Custom accent')
        if color.isValid():
            self.change(lambda d: d['appearance'].update(accent=color.name()))

    def choose_base_theme(self):
        key = self.theme_picker.currentData()

        def apply(data):
            data['appearance'].update(theme=key, accent=design.theme(key)['accent'])
            data['appearance'].pop('customColors', None)
        self.change(apply)
        if not self._refreshing:       # only the maker's own choice, not showing an opened project
            self.settings().setValue('maker/theme', key)    # new projects and examples open in this look too

    def choose_token_color(self):
        key = self.color_token.currentData()
        appearance = self.project.data['appearance']
        current = appearance.get('customColors', {}).get(key, design.theme(appearance['theme'])[key])
        color = QColorDialog.getColor(QColor(current), self, self.color_token.currentText())
        if color.isValid():
            self.change(lambda d: d['appearance'].setdefault('customColors', {}).update({key: color.name()}))

    def export_theme(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Save maker theme', 'my-theme.json', 'Theme (*.json)')
        if path:
            self.guard(lambda: atomic_write(path, json.dumps({'format': 'sparky-maker-theme', 'version': 1, 'appearance': self.project.data['appearance']}, indent=2)))

    def import_theme(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Load maker theme', '', 'Theme (*.json)')
        if not path:
            return

        def load():
            if Path(path).stat().st_size > 4096:
                raise ProjectError('Theme files must be under 4 KB.')
            data = json.loads(Path(path).read_text())
            if data.get('format') != 'sparky-maker-theme' or data.get('version') != 1:
                raise ProjectError('Choose a Sparky maker theme file.')
            self.change(lambda d: d.update(appearance=data['appearance']))
        self.guard(load)
