"""Small helpers every Maker page builds with."""
from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QFormLayout, QFrame, QLabel, QListWidget, QPushButton, QScrollArea, QSplitter, QVBoxLayout, QWidget

from ...paths import ASSETS_DIR
from ..project import ProjectError, identifier
from ..ui import text
from ..widgets import Number

ART = ASSETS_DIR / 'maker'     # inside the shared assets folder, which every package ships


def art(name):
    """A bundled illustration, or a null pixmap if the file is missing."""
    return QPixmap(str(ART / name))


def button(label, callback, role=''):
    widget = QPushButton(label)
    if role:
        widget.setObjectName(role)
    widget.clicked.connect(lambda checked=False: callback())
    return widget


def number_box(value=0, minimum=-10000, maximum=10000, decimals=2):
    return Number(value, minimum, maximum, decimals)


def wrap(layout):
    widget = QWidget()
    widget.setLayout(layout)
    return widget


def atomic_write_bytes(path, data):
    path = Path(path)
    if path.is_symlink():
        raise ProjectError('Save to a regular file, not a shortcut.')
    temporary = path.with_name(path.name + '.' + identifier() + '.tmp')
    temporary.write_bytes(data)
    temporary.replace(path)


def scroll(widget):
    view = QScrollArea()
    view.setFrameShape(QFrame.Shape.NoFrame)
    view.setWidgetResizable(True)
    view.setWidget(widget)
    return view


class SidePanel(QScrollArea):
    """Scrolls up and down only, and is never squeezed narrower than its widest control."""
    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        inner = self.widget().minimumSizeHint().width() if self.widget() else 0
        return QSize(max(hint.width(), inner + self.verticalScrollBar().sizeHint().width() + 2 * self.frameWidth()),
                     hint.height())


def side_panel(layout):
    view = SidePanel()
    view.setObjectName('MakerPanelScroll')
    view.setFrameShape(QFrame.Shape.NoFrame)
    view.setWidgetResizable(True)
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(8)
    inner = wrap(layout)
    inner.setObjectName('MakerPanel')
    view.setWidget(inner)
    return view


def section(title, gap=True):
    label = text(title, 'MakerEyebrow')
    if gap:
        label.setContentsMargins(0, 8, 0, 0)
    return label


def form_layout():
    form = QFormLayout()
    form.setContentsMargins(0, 0, 0, 0)
    form.setHorizontalSpacing(10)
    form.setVerticalSpacing(6)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return form


def wrapping_list():
    """Long component and wire names wrap instead of scrolling sideways."""
    view = QListWidget()
    view.setWordWrap(True)
    view.setResizeMode(QListWidget.ResizeMode.Adjust)
    view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return view


def three_split(left, main, right, sizes):
    """Side panels keep their width; the main view takes the rest."""
    split = QSplitter()
    split.setChildrenCollapsible(False)
    for widget in (left, main, right):
        split.addWidget(widget)
    split.setStretchFactor(1, 1)
    split.setSizes(sizes)
    return split


def side_split(panel, main, sizes):
    """Panel keeps its width; extra room goes to the main view."""
    split = QSplitter()
    split.setChildrenCollapsible(False)
    split.addWidget(panel)
    split.addWidget(main)
    split.setStretchFactor(1, 1)
    split.setSizes(sizes)
    return split
