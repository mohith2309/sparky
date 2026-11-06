"""Renders every Maker page offscreen and reports overflow and sideways scrolling.

    QT_QPA_PLATFORM=offscreen .maker-venv/bin/python tests/platform/maker_shots.py <out-dir> [WxH ...]
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('SPARKY_USER_DIR', tempfile.mkdtemp(prefix='sparky-shots-'))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from PyQt6.QtWidgets import QAbstractScrollArea, QApplication, QLabel, QPushButton

from sparky.ide.theme import load_fonts
from sparky.maker.courses import smart_barrier
from sparky.maker.workspace import MakerWindow, PAGES
from sparky.paths import ASSETS_DIR

out = Path(sys.argv[1] if len(sys.argv) > 1 else 'maker-shots')
out.mkdir(parents=True, exist_ok=True)
sizes = [tuple(int(v) for v in a.split('x')) for a in sys.argv[2:]] or [(1024, 768), (1440, 900)]
app = QApplication([])
load_fonts(ASSETS_DIR)
problems = []
for theme in ('daylight', 'midnight'):
    for scale in (1, 1.15):
        window = MakerWindow()
        window.confirm_replace = lambda: True
        window.project = smart_barrier()
        window.project.change(lambda d: d['appearance'].update(theme=theme, fontScale=scale, accent='#d97757' if theme == 'daylight' else '#e08260'))
        window.refresh(True)
        window.show()
        for width, height in sizes:
            window.resize(width, height)
            for page in PAGES:
                window.go(page)
                for _ in range(4):
                    app.processEvents()
                name = f'{width}x{height}-{theme}-{round(scale * 100)}-{page}'
                window.grab().save(str(out / f'{name}.png'))
                if window.width() > width + 1 or window.height() > height + 1:
                    problems.append(f'{name}: window grew to {window.width()}x{window.height()}')
                for area in window.pages.currentWidget().findChildren(QAbstractScrollArea):
                    bar = area.horizontalScrollBar()
                    if area.isVisible() and bar.maximum() > 0 and area.objectName() not in ('MakerCode',):
                        problems.append(f'{name}: {type(area).__name__} {area.accessibleName() or area.objectName()} scrolls sideways by {bar.maximum()}')
                for button in window.pages.currentWidget().findChildren(QPushButton):
                    if button.isVisible() and button.text() and button.width() < button.fontMetrics().horizontalAdvance(button.text()) + 8:
                        problems.append(f'{name}: button "{button.text()}" is cut off')
        window.project.saved_revision = window.project.data['revision']
        window.close()
print('\n'.join(sorted(set(problems))) or 'no layout problems')
print('checked', len(sizes) * 4 * len(PAGES), 'views')
