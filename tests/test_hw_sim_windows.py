# Sparky 4.0 third round in the app: the Try it step (board simulator), the
# build sheet preview and board info, without a screen and without a board.
# Run with: python3 tests/test_hw_sim_windows.py

import faulthandler
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

faulthandler.dump_traceback_later(120, exit=True)   # never hang CI
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["HOME"] = tempfile.mkdtemp(prefix="sparky-home-")
os.environ["SPARKY_SAFE_MODE"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PyQt6.QtWidgets import QApplication, QCheckBox  # noqa: E402

app = QApplication([])

from fake_micropython import FakeMicroPython  # noqa: E402
from sparky.hw import project, templates  # noqa: E402
from sparky.ide.app import MainWindow  # noqa: E402
from sparky.ide.board_tools import BoardFilesWindow  # noqa: E402
from sparky.ide.prototype_lab import STEPS, TRY, PrototypeLab  # noqa: E402

passed = 0


def check(name, got, want):
    global passed
    assert got == want, f"FAILED: {name}\n  got:  {got!r}\n  want: {want!r}"
    passed += 1
    print(f"  ok - {name}")


def wait(cond, seconds=6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


main = MainWindow()
main.settings.setValue("first_run_done", True)

print("Try it: the board simulator in the Prototype Lab")
check("Try it comes after Code", STEPS[TRY - 1:TRY + 2], ("Code", "Try it", "Flash"))
lab = PrototypeLab(main, project.from_idea(templates.get("servo_dial"), "pico"))
panel = lab.sim_panel
lab.steps.setCurrentRow(TRY)
check("Try it page shown", lab.stack.currentIndex(), TRY)
check("ready to run", (panel.play_button.isEnabled(), panel.play_button.text()), (True, "Run"))
check("a slider per sensor", sorted(panel.sliders), [("knob1", "value")])
check("code ready to edit", "from machine import" in panel.code_edit.toPlainText(), True)
panel.speed_box.setCurrentIndex(3)                      # 4x so the test is quick
panel.sliders[("knob1", "value")].setValue(2000)
panel.play_button.click()
check("runs", wait(lambda: panel.sim.snapshot().ms > 600), True)
check("button says Pause while running", panel.play_button.text(), "Pause")
check("printed lines show up", wait(lambda: "knob1_value:2000" in panel.printed.toPlainText()),
      True)
panel.sliders[("knob1", "value")].setValue(5000)
check("moving the slider changes the reading",
      wait(lambda: "knob1_value:5000" in panel.printed.toPlainText()), True)
check("servo tile has an angle", wait(lambda: panel.view.snap.parts["servo1"]["angle"]
                                      is not None), True)
check("clock ticks", wait(lambda: panel.clock.text() != "0.0 s"), True)
panel.play_button.click()
check("pause", (panel.sim.paused, panel.play_button.text()), (True, "Go on"))
panel.play_button.click()
check("go on", panel.sim.paused, False)
lab.steps.setCurrentRow(TRY + 1)
check("leaving the step stops the board", wait(lambda: not panel.sim.running), True)

print("Try it: your own code")
lab.steps.setCurrentRow(TRY)
panel.tabs.setCurrentIndex(1)
panel.code_edit.setPlainText("import time\nprint('hello')\nservo.duty_u16(1)\n")
panel.play_button.click()
check("mistake shown with its line", wait(lambda: not panel.error.isHidden()), True)
check("error names the line", "Line 3: NameError" in panel.error.text(), True)
check("printed before the mistake", "hello" in panel.printed.toPlainText(), True)
panel.reset_code()
check("Sparky's code comes back", "from machine import" in panel.code_edit.toPlainText(), True)
panel.restart_button.click()
check("restart clears the error", wait(lambda: panel.error.isHidden()), True)
panel.stop_button.click()
check("stop", wait(lambda: not panel.sim.running), True)

print("Try it: every kind of build")
lab.idea_cards["reaction"].click()
check("buttons are hold boxes", isinstance(panel.sliders[("button1", "pressed")], QCheckBox), True)
lab.idea_cards["weather"].click()
check("thermometer has two sliders", sorted(k[1] for k in panel.sliders), ["humidity", "temp"])
lab.board_box.setCurrentIndex(lab.board_box.findData("uno"))
check("Uno tried as a Pico, and says so", "Pico" in panel.note.text(), True)
lab.idea_cards["blink"].click()
check("no sensors: says so", panel.sliders, {})
for spin in lab.counts.values():
    spin.setValue(4)
check("too many parts: nothing to run", (panel.play_button.isEnabled(), "STOP" in
                                         panel.note.text()), (False, True))
panel.play_button.click()
check("pressing Run then does nothing", panel.sim, None)
lab.idea_cards["disco"].click()
check("fixed again: ready", panel.play_button.isEnabled(), True)

print("build sheet")
sheet = lab.show_sheet()
html = sheet.page.toHtml()
check("preview shows the build", "Disco lights" in html, True)
check("preview has the parts", "NeoPixel strip" in html, True)
check("preview has the wiring picture", sheet.page.document().resource(
    2, __import__("PyQt6.QtCore", fromlist=["QUrl"]).QUrl("sparky://wiring.png")) is not None,
      True)
with tempfile.TemporaryDirectory() as tmp:
    saved = sheet.save_html(path=str(Path(tmp) / "disco"))
    check("saves a web page", (saved.suffix, "<svg" in saved.read_text()), (".html", True))
    check("says where", "disco.html" in sheet.status.text(), True)
    from PyQt6.QtPrintSupport import QPrinter
    printer = QPrinter(QPrinter.PrinterMode.ScreenResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    pdf = Path(tmp) / "disco.pdf"
    printer.setOutputFileName(str(pdf))
    check("prints", sheet.print_sheet(printer=printer), True)
    check("printout made", pdf.exists() and pdf.read_bytes()[:4] == b"%PDF", True)
check("Uno: only Arduino code offered", sheet.lang_box.count(), 1)
sheet.close()
lab.board_box.setCurrentIndex(lab.board_box.findData("pico"))
sheet = lab.show_sheet()
sheet.lang_box.setCurrentIndex(sheet.lang_box.findData("python"))
check("switch to MicroPython code", "main.py" in sheet.page.toPlainText(), True)
sheet.close()
lab.close()

print("board info in Files on the board")
board = FakeMicroPython({"/main.py": b"print('hi')\n"},
                        about={"release": "1.24.1", "freq": 125_000_000,
                               "free": 190_000, "used": 2_000})
device = SimpleNamespace(kind="serial", address="/dev/ttyACM0",
                         words=lambda: "Raspberry Pi Pico on ttyACM0")
files = BoardFilesWindow(main, scan=lambda: [device], open_port=lambda _a: board)
check("hidden before connecting", files.about.isHidden(), True)
files.connect_button.click()
check("connects", wait(lambda: files.files is not None and not files.busy), True)
words = [files.about_grid.itemAt(i).widget().text() for i in range(files.about_grid.count())]
check("board info shown", (files.about.isHidden(), "1.24.1" in words, "125 MHz" in words),
      (False, True, True))
files.connect_button.click()
check("hidden after disconnecting", files.about.isHidden(), True)
old = FakeMicroPython({"/main.py": b""})
files2 = BoardFilesWindow(main, scan=lambda: [device], open_port=lambda _a: old)
files2.connect_button.click()
check("a board that says nothing still connects",
      (wait(lambda: files2.files is not None and not files2.busy), files2.about.isHidden()),
      (True, True))
files2.connect_button.click()

print("menus")
names = [a.text() for a in main.findChildren(type(main.menuBar().actions()[0]))]
check("Board Simulator in the menus", "Board Simulator…" in names, True)
sim_lab = main.show_board_simulator()
check("opens the lab on Try it", sim_lab.stack.currentIndex(), TRY)
sim_lab.close()

print(f"\nAll {passed} checks passed.")
