"""Launch the local native maker alpha without touching v3 documents."""
import sys
from PyQt6.QtWidgets import QApplication
from ..ide.crash import install_crash_handler
from ..ide.theme import load_fonts
from ..paths import ASSETS_DIR
from .workspace import MakerWindow

app = QApplication(sys.argv)
app.setApplicationName('Sparky Maker')
install_crash_handler(app)
load_fonts(ASSETS_DIR)
window = MakerWindow()
if len(sys.argv) > 1:
    window.open_path(sys.argv[1])
window.show()
sys.exit(app.exec())
