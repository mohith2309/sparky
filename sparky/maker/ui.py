"""Small native presentation components, using the shared Sparky palette."""
import math
import re

from PyQt6.QtCore import QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (QFrame, QLabel, QListView, QListWidget, QSizePolicy,
    QStyledItemDelegate, QStyle, QVBoxLayout)

from ..ide.theme import font_stack
from ..ide.design import CODE_FONTS, HEADING_FONTS, UI_FONTS


def text(value='', role='', wrap=True):
    widget = QLabel(value)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    widget.setObjectName(role)
    return widget


def card():
    widget = QFrame()
    widget.setObjectName('MakerCard')
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(24, 24, 24, 24)
    layout.setSpacing(12)
    return widget, layout


def compact(widget, primary=False):
    widget.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    widget.setMinimumHeight(36)
    if primary:
        # Coral belongs to Spark's next step alone, so a page's own main button is strong but not coral.
        widget.setObjectName('MakerStrong')
    return widget


class ProjectCards(QListWidget):
    """Keyboard accessible cloud selection with a responsive card grid."""
    def __init__(self):
        super().__init__()
        self.setObjectName('ProjectCards')
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setSpacing(0)
        self.setWordWrap(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.setMinimumHeight(220)
        self.delegate = ProjectCardDelegate(self)
        self.setItemDelegate(self.delegate)
        self.scale = 1

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.reflow()

    def reflow(self):
        width = max(200, self.viewport().width())
        columns = max(1, min(3, math.floor(width / (260 * self.scale))))
        self.setGridSize(QSize(width // columns, round(192 * self.scale)))
        self.doItemsLayout()

    def set_colors(self, palette, scale):
        self.delegate.colors = palette
        self.scale = self.delegate.scale = scale
        self.reflow(); self.viewport().update()


class ProjectCardDelegate(QStyledItemDelegate):
    colors = None
    scale = 1

    def sizeHint(self, option, index):
        return self.parent().gridSize()

    def paint(self, painter, option, index):
        if not self.colors: return super().paint(painter, option, index)
        p, s = self.colors, self.scale
        data = index.data(Qt.ItemDataRole.UserRole)
        if not data: return
        painter.save(); painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(0, 0, -12, -12)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.setBrush(QColor(p['surface2'] if hovered else p['surface']))
        painter.setPen(QPen(QColor(p['accent'] if selected else p['border']), 2 if selected else 1))
        painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 12, 12)
        left, top, width = rect.left()+20*s, rect.top()+20*s, rect.width()-40*s
        painter.setPen(QColor(p['accent']))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(left, top+5*s, 28*s, 20*s), 3, 3)
        painter.drawLine(int(left+3*s), int(top+1*s), int(left+12*s), int(top+1*s))
        font = QFont(UI_FONTS[0]); font.setPixelSize(round(11*s)); painter.setFont(font)
        painter.setPen(QColor(p['muted']))
        painter.drawText(QRectF(left, top, width, 24*s), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, 'PRIVATE')
        font.setPixelSize(round(17*s)); font.setWeight(QFont.Weight.DemiBold); painter.setFont(font)
        painter.setPen(QColor(p['text']))
        title = painter.fontMetrics().elidedText(data['name'], Qt.TextElideMode.ElideRight, max(1,int(width)))
        painter.drawText(QRectF(left, top+43*s, width, 28*s), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        font.setPixelSize(round(12*s)); font.setWeight(QFont.Weight.Normal); painter.setFont(font)
        painter.setPen(QColor(p['muted']))
        painter.drawText(QRectF(left, top+76*s, width, 22*s), Qt.AlignmentFlag.AlignLeft, f'Revision {data["revision"]}  ·  {data["bytes"]/1024:.1f} KB')
        painter.setPen(QColor(p['accent'] if selected else p['text']))
        painter.drawText(QRectF(left, top+118*s, width, 22*s), Qt.AlignmentFlag.AlignLeft, 'Selected  ·  Open below' if selected else 'Select project  →')
        if option.state & QStyle.StateFlag.State_HasFocus:
            painter.setPen(QPen(QColor(p['focus']), 1, Qt.PenStyle.DashLine))
            painter.drawRoundedRect(rect.adjusted(5, 5, -5, -5), 8, 8)
        painter.restore()


def chevron(color):
    """A small down arrow for drop-down boxes, in the theme's colour. Without it a styled box looks like
    a text field and a kid cannot tell it opens. A style sheet can only show a picture from a file."""
    from ..paths import scratch_dir
    path = scratch_dir('maker-icons') / ('chevron-' + re.sub(r'[^0-9A-Za-z]', '', color) + '.svg')
    if not path.exists():
        path.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
                        f'<path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="{color}" stroke-width="1.7" '
                        'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return path.as_posix()


def maker_qss(p, scale=1):
    def px(value): return str(round(value * scale)) + 'px'
    ui = font_stack(UI_FONTS)
    head = font_stack(HEADING_FONTS)
    code = font_stack(CODE_FONTS)
    return f'''
    QWidget#MakerBody {{ background: {p['bg']}; }}
    QFrame#MakerAppBar {{ background: {p['surface']}; border: none; }}
    QFrame#MakerPath {{ background: {p['surface']}; border: none; border-top: 1px solid {p['line']}; border-bottom: 1px solid {p['border']}; }}
    QFrame#MakerRibbon {{ background: {p['surface']}; border: none; border-bottom: 1px solid {p['line']}; }}
    QFrame#MakerRule {{ background: {p['line']}; border: none; }}
    QFrame#MakerCoach {{ background: {p['surface']}; border: none; border-top: 1px solid {p['border']}; }}
    QFrame#MakerBubble {{ background: {p['bg']}; border: 1px solid {p['border']}; border-radius: 14px; }}
    QLabel#MakerSay {{ font-size: {px(14)}; color: {p['text']}; }}
    QLabel#MakerStep {{ font-family: {head}; font-size: {px(17)}; font-weight: 800; }}
    QFrame#MakerCard {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 12px; }}
    QFrame#MakerHero {{ background: {p['surface']}; border: 1px solid {p['line']}; border-radius: 16px; }}
    QFrame#MakerRow {{ background: transparent; border: none; border-bottom: 1px solid {p['line']}; }}
    QWidget#MakerPage, QWidget#MakerTransparent {{ background: transparent; }}
    QWidget#MakerPanel {{ background: {p['surface']}; }}
    QScrollArea#MakerPanelScroll, QScrollArea#MakerPanelScroll > QWidget > QWidget {{ background: {p['surface']}; }}
    QSplitter::handle {{ background: {p['line']}; }}
    QSplitter::handle:horizontal {{ width: 1px; }}
    QSplitter::handle:vertical {{ height: 1px; }}
    QLabel#MakerDisplay {{ font-family: {head}; font-size: {px(34)}; font-weight: 800; }}
    QLabel#MakerHeading {{ font-family: {head}; font-size: {px(22)}; font-weight: 800; }}
    QLabel#MakerTitle {{ font-family: {ui}; font-size: {px(16)}; font-weight: 700; }}
    QLabel#MakerLead {{ font-size: {px(15)}; color: {p['muted']}; }}
    QLabel#MakerBody2 {{ font-size: {px(13)}; }}
    QLabel#MakerCaption {{ font-size: {px(12)}; color: {p['muted']}; }}
    QLabel#MakerEyebrow {{ font-size: {px(11)}; color: {p['muted']}; font-weight: 700; }}
    QLabel#MakerMono {{ font-family: {code}; font-size: {px(12)}; color: {p['text']}; }}
    QLabel#MakerRibbonTitle {{ font-size: {px(10)}; color: {p['faint']}; font-weight: 600; }}
    QLabel#MakerSaved {{ color: {p['muted']}; font-size: {px(12)}; }}
    QLabel#MakerBadge {{ color: {p['muted']}; background: {p['surface2']}; border-radius: 5px; padding: 3px 7px; font-size: {px(10)}; font-weight: 700; }}
    QLabel#MakerProblem {{ color: {p['danger']}; font-size: {px(12)}; }}
    QLabel#MakerGood {{ color: {p['success']}; font-size: {px(12)}; font-weight: 600; }}
    QLabel#Heading, QLabel#SubHeading {{ font-family: {ui}; font-weight: 600; }}
    QListWidget#ProjectCards {{ border: none; background: transparent; outline: none; }}
    QListWidget {{ background: transparent; border: none; outline: none; }}
    QListWidget::item {{ border-radius: 6px; padding: {px(5)} {px(6)}; }}
    QListWidget::item:selected {{ background: {p['accent_soft']}; color: {p['text']}; }}
    QListWidget::item:hover:!selected {{ background: {p['surface2']}; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}
    QPushButton {{ font-weight: 600; border-radius: 8px; padding: {px(6)} {px(12)}; }}
    QPushButton#MakerPrimary {{ background: {p['accent']}; color: {p['accent_text']}; border-color: {p['accent']}; font-weight: 700; }}
    QPushButton#MakerPrimary:hover {{ background: {p['accent_hover']}; border-color: {p['accent_hover']}; }}
    QPushButton#MakerPrimary:disabled {{ background: {p['panel2']}; border-color: {p['border']}; color: {p['muted']}; }}
    QPushButton#MakerDanger {{ color: {p['danger']}; }}
    QPushButton#MakerDanger:hover {{ background: {p['danger_soft']}; }}
    QPushButton#MakerQuiet {{ background: transparent; border: none; color: {p['muted']}; padding: {px(5)} {px(8)}; }}
    QPushButton#MakerQuiet:hover {{ background: {p['surface2']}; color: {p['text']}; }}
    QPushButton#MakerLarge {{ background: {p['surface']}; color: {p['text']}; border: 1.5px solid {p['faint']}; border-radius: 10px; padding: {px(9)} {px(18)}; font-size: {px(14)}; font-weight: 700; }}
    QPushButton#MakerLarge:hover {{ background: {p['surface2']}; border-color: {p['text']}; }}
    QPushButton#MakerStrong {{ background: {p['surface']}; color: {p['text']}; border: 1.5px solid {p['faint']}; font-weight: 700; }}
    QPushButton#MakerStrong:hover {{ background: {p['surface2']}; border-color: {p['text']}; }}
    QPushButton#MakerStrong:disabled {{ color: {p['muted']}; border-color: {p['border']}; }}
    QPushButton#MakerChip {{ background: {p['surface']}; color: {p['muted']}; border: 1px solid {p['border']}; border-radius: {px(11)}; padding: {px(2)} {px(10)}; font-size: {px(11)}; font-weight: 700; }}
    QListWidget#MakerWireSteps::indicator {{ width: {px(18)}; height: {px(18)}; border: 1.5px solid {p['faint']}; border-radius: 5px; background: {p['surface']}; }}
    QListWidget#MakerWireSteps::indicator:checked {{ background: {p['success']}; border-color: {p['success']}; }}
    QListWidget#MakerWireSteps::item {{ padding: {px(6)} {px(4)}; }}
    QPushButton#MakerRow {{ background: transparent; border: none; border-radius: 8px; text-align: left; padding: {px(7)} {px(12)}; font-weight: 600; }}
    QPushButton#MakerRow:hover {{ background: {p['surface2']}; }}
    QPushButton#MakerChip:hover {{ background: {p['surface2']}; color: {p['text']}; }}
    QPushButton#MakerChip:checked {{ background: {p['accent_soft']}; color: {p['text']}; border-color: {p['accent']}; }}
    QPushButton#MakerRoom {{ background: transparent; color: {p['muted']}; border: none; border-radius: 7px; padding: {px(4)} {px(11)}; font-weight: 600; }}
    QPushButton#MakerRoom:checked {{ background: {p['surface']}; color: {p['text']}; }}
    QPushButton#MakerRoom:hover {{ color: {p['text']}; }}
    QFrame#MakerRooms {{ background: {p['surface2']}; border: 1px solid {p['border']}; border-radius: 10px; }}
    QProgressBar#MakerProgress {{ background: {p['surface2']}; border: none; border-radius: 3px; }}
    QProgressBar#MakerProgress::chunk {{ background: {p['accent']}; border-radius: 3px; }}
    QLabel#MakerPathCount {{ color: {p['muted']}; font-size: {px(12)}; font-weight: 700; }}
    QLabel#MakerNote {{ color: {p['text']}; font-size: {px(13)}; font-weight: 600; }}
    QLabel#MakerNote[state="error"] {{ color: {p['danger']}; }}
    QToolButton#MakerTool {{ border-radius: 7px; padding: {px(2)} {px(1)}; color: {p['text']}; font-size: {px(11)}; font-weight: 500; }}
    QToolButton#MakerTool:hover {{ background: {p['surface2']}; }}
    QToolButton#MakerTool:pressed, QToolButton#MakerTool:checked {{ background: {p['accent_soft']}; }}
    QToolButton#MakerTool:focus {{ border: 1px solid {p['focus']}; }}
    QToolButton#MakerTool:disabled {{ color: {p['faint']}; }}
    QToolButton#MakerBar {{ border-radius: 7px; padding: {px(5)}; color: {p['muted']}; font-weight: 600; font-size: {px(13)}; }}
    QToolButton#MakerBar:hover {{ background: {p['surface2']}; color: {p['text']}; }}
    QToolButton#MakerBar:checked {{ background: {p['accent_soft']}; color: {p['text']}; }}
    QToolButton#MakerBar:focus {{ border: 1px solid {p['focus']}; }}
    QToolButton#MakerBrand {{ font-family: {head}; font-size: {px(19)}; font-weight: 800; color: {p['text']}; border-radius: 8px; padding: {px(3)} {px(6)}; }}
    QToolButton#MakerBrand:hover {{ background: {p['surface2']}; color: {p['text']}; }}
    QWidget#MakerViewTools {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 8px; }}
    QToolButton#MakerViewTool {{ border-radius: 6px; padding: {px(4)} {px(8)}; color: {p['muted']}; font-weight: 600; }}
    QToolButton#MakerViewTool:hover {{ background: {p['surface2']}; }}
    QLineEdit#MakerProjectName {{ background: transparent; border: 1px solid transparent; font-weight: 600; font-size: {px(14)}; padding: {px(3)} {px(6)}; }}
    QLineEdit#MakerProjectName:hover, QLineEdit#MakerProjectName:focus {{ background: {p['bg']}; border-color: {p['border']}; }}
    QLineEdit {{ border-radius: 7px; padding: {px(5)} {px(8)}; }}
    QComboBox {{ border-radius: 7px; padding: {px(4)} {px(26)} {px(4)} {px(8)}; }}
    QComboBox::drop-down {{ border: none; width: {px(24)}; subcontrol-position: center right; }}
    QComboBox::down-arrow {{ image: url("{chevron(p['muted'])}"); width: {px(11)}; height: {px(11)}; }}
    QDoubleSpinBox, QSpinBox {{ background: {p['surface']}; color: {p['text']}; border: 1px solid {p['border']}; border-radius: 7px; padding: {px(4)} {px(6)}; font-family: {code}; font-size: {px(12)}; selection-background-color: {p['sel']}; selection-color: {p['text']}; }}
    QDoubleSpinBox:focus, QSpinBox:focus {{ border-color: {p['focus']}; }}
    QDoubleSpinBox:disabled {{ color: {p['faint']}; }}
    QDoubleSpinBox#MakerAxis {{ padding: {px(4)} {px(4)}; }}
    QPlainTextEdit#MakerCode {{ background: {p['editor_bg']}; color: {p['text']}; border: none; selection-background-color: {p['sel']}; selection-color: {p['text']}; padding-top: {px(8)}; }}
    QPlainTextEdit#MakerLog {{ background: transparent; border: none; font-family: {code}; font-size: {px(12)}; color: {p['text']}; }}
    QPlainTextEdit#MakerNotes {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 8px; padding: {px(6)}; }}
    QTextBrowser#MakerSheet {{ background: {p['surface']}; border: none; padding: {px(14)}; }}
    QSlider::groove:horizontal {{ height: {px(5)}; border-radius: {px(2)}; background: {p['panel2']}; }}
    QSlider::sub-page:horizontal {{ height: {px(5)}; border-radius: {px(2)}; background: {p['accent']}; }}
    QSlider::handle:horizontal {{ width: {px(15)}; height: {px(15)}; margin: {px(-5)} 0; border-radius: {px(7)}; background: {p['surface']}; border: 2px solid {p['accent']}; }}
    QMenu {{ background: {p['surface']}; padding: 6px; border: 1px solid {p['border']}; }}
    QMenu::item {{ padding: 8px 20px; border-radius: 5px; }}
    QMenu::item:selected {{ background: {p['accent_soft']}; color: {p['text']}; }}
    QTabWidget::pane {{ border: none; }}
    QTabBar {{ background: {p['surface']}; qproperty-drawBase: 0; }}
    QTabBar::tab {{ padding: {px(8)} {px(16)}; color: {p['muted']}; font-weight: 600; background: {p['surface']}; border: none; border-bottom: 2px solid transparent; min-width: {px(96)}; }}
    QTabBar::tab:selected {{ color: {p['text']}; border-bottom: 2px solid {p['accent']}; }}
    QLabel#Toast {{ background: {p['text']}; color: {p['bg']}; border-radius: {px(10)}; padding: {px(9)} {px(14)}; font-size: {px(13)}; font-weight: 600; }}
    QLabel#Toast[state="error"] {{ background: {p['danger']}; color: {ink_on_color(p['danger'])}; }}
    '''


def ink_on_color(color):
    return '#141413' if QColor(color).lightness() > 165 else '#fffefb'
