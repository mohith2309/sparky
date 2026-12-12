# Build sheet preview (Sparky 4.0): the printable page for a build, shown in
# the app with Print and Save buttons. The saved .html keeps the drawing as
# SVG; the preview and the printout use a sharp picture of it.

from pathlib import Path

from PyQt6.QtCore import QByteArray, QSize, QUrl
from PyQt6.QtGui import QColor, QDesktopServices, QImage, QPainter, QTextDocument
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                             QTextBrowser, QVBoxLayout)

from ..hw import boards as B
from ..hw import diagram, sheet
from .widgets import text_button

DRAWING = "sparky://wiring.png"


def drawing_image(plan, scale=2):
    renderer = QSvgRenderer(QByteArray(diagram.svg(plan).encode("utf-8")))
    size = renderer.defaultSize()
    if not size.isValid():
        size = QSize(780, 200)
    image = QImage(size * scale, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    image.setDevicePixelRatio(scale)
    return image


class BuildSheetPreview(QDialog):
    def __init__(self, main_window, build, lang="auto"):
        super().__init__(main_window)
        self.main, self.build = main_window, build
        self.setWindowTitle(f"Build sheet: {build.name}")
        self.saved = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        top = QHBoxLayout()
        intro = QLabel("One page with the drawing, the parts, every wire to tick off and "
                       "the code. Print it for a desk or a classroom.")
        intro.setObjectName("CardText")
        intro.setWordWrap(True)
        self.lang_box = QComboBox()
        self.lang_box.setAccessibleName("Code language")
        methods = build.plan().board.methods
        if B.ARDUINO in methods:
            self.lang_box.addItem("Arduino code", "arduino")
        if B.MICROPYTHON in methods:
            self.lang_box.addItem("MicroPython code", "python")
        self.lang_box.setCurrentIndex(max(0, self.lang_box.findData(
            sheet.pick_language(build.plan().board, lang))))
        self.lang_box.currentIndexChanged.connect(self.refresh)
        top.addWidget(intro, 1)
        top.addWidget(self.lang_box)
        layout.addLayout(top)
        self.page = QTextBrowser()
        self.page.setObjectName("SheetPreview")
        self.page.setAccessibleName("Build sheet preview")
        self.page.setOpenLinks(False)
        layout.addWidget(self.page, 1)
        foot = QHBoxLayout()
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        save = text_button("Save as web page…", "save", "GhostButton",
                           "An .html file that opens in any browser")
        save.clicked.connect(self.save_html)
        print_button = text_button("Print…", None, "Primary")
        print_button.setAutoDefault(False)
        print_button.clicked.connect(self.print_sheet)
        foot.addWidget(self.status, 1)
        foot.addWidget(save)
        foot.addWidget(print_button)
        layout.addLayout(foot)
        self.resize(860, 760)
        self.refresh()

    def lang(self):
        return self.lang_box.currentData()

    def document(self):
        doc = QTextDocument(self)
        doc.addResource(QTextDocument.ResourceType.ImageResource, QUrl(DRAWING),
                        drawing_image(self.build.plan()))
        doc.setHtml(sheet.html_sheet(self.build, self.lang(), drawing=DRAWING))
        return doc

    def refresh(self, *_):
        self.page.setDocument(self.document())

    def save_html(self, *_, path=None):
        if path is None:
            stem = "".join(c if c.isalnum() or c in " -_" else "" for c in self.build.name)
            start = str(Path.home() / f"{stem.strip() or 'build'} sheet.html")
            path, _ = QFileDialog.getSaveFileName(self, "Save build sheet", start,
                                                  "Web pages (*.html)")
        if not path:
            return None
        self.saved = sheet.save(self.build, path, self.lang())
        self.status.setText(f"Saved {self.saved.name}. Open it in a browser to print it.")
        return self.saved

    def open_saved(self):
        if self.saved:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.saved)))

    def print_sheet(self, *_, printer=None):
        from PyQt6.QtPrintSupport import QPrintDialog, QPrinter
        if printer is None:
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            dialog = QPrintDialog(printer, self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return False
        self.document().print(printer)
        self.status.setText("Sent to the printer.")
        return True
