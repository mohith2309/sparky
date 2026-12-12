# Sparky 4.0 Prototype Lab, Board Doctor and Board Files windows, without a
# screen and without a board. Run with: python3 tests/test_hw_build_windows.py

import faulthandler
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

faulthandler.dump_traceback_later(90, exit=True)   # never hang CI
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["HOME"] = tempfile.mkdtemp(prefix="sparky-home-")
os.environ["SPARKY_SAFE_MODE"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PyQt6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from fake_micropython import FakeMicroPython  # noqa: E402
from sparky.hw import doctor, project, templates  # noqa: E402
from sparky.hw.tools import Tools  # noqa: E402
from sparky.ide.app import MainWindow  # noqa: E402
from sparky.ide.board_tools import BoardDoctor, BoardFilesWindow  # noqa: E402
from sparky.ide.prototype_lab import STEPS as lab_steps, PrototypeLab  # noqa: E402

passed = 0


def check(name, got, want):
    global passed
    assert got == want, f"FAILED: {name}\n  got:  {got!r}\n  want: {want!r}"
    passed += 1
    print(f"  ok - {name}")


def wait(cond, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


main = MainWindow()
main.settings.setValue("first_run_done", True)

print("Prototype Lab")
lab = PrototypeLab(main)
check("starts at the idea step", lab.stack.currentIndex(), 0)
check("ten idea cards", len(lab.idea_cards), 10)
check("blink picked", lab.idea_cards["blink"].isChecked(), True)
lab.idea_cards["parking"].click()
check("idea picks its parts", lab.build.parts, ["sonar", "buzzer", "led"])
check("only one card checked", sum(c.isChecked() for c in lab.idea_cards.values()), 1)
check("spin boxes follow the idea", lab.counts["sonar"].value(), 1)
check("hint names what you learn", "distance" in lab.idea_hint.text(), True)
lab.next_button.click()
check("next goes to wiring", lab.stack.currentIndex(), 1)
check("next says where it goes", lab.next_button.text(), "Next: Parts")
check("diagram drawn", lab.diagram_view.renderer().isValid(), True)
lab.board_box.setCurrentIndex(lab.board_box.findData("pico"))
check("3.3 V board warns about the echo", "voltage divider" in lab.wiring_notes.text(), True)
lab.counts["servo"].setValue(1)
check("parts follow the spin boxes", lab.build.parts, ["sonar", "buzzer", "led", "servo"])
rows = {lab.parts_table.item(r, 1).text(): lab.parts_table.item(r, 0).text()
        for r in range(lab.parts_table.rowCount())}
check("parts list has the divider", rows.get("1 kΩ resistor"), "1")
check("parts list has the servo", "Servo" in rows, True)
lab.steps.setCurrentRow(3)
check("Arduino code shown", "void setup()" in lab.code_view.toPlainText(), True)
lab.lang_box.setCurrentIndex(1)
check("MicroPython code shown", "from machine import" in lab.code_view.toPlainText(), True)
before = main.tabs.count()
lab.open_code()
check("code opens in a tab", (main.tabs.count() - before, main.tabs.currentWidget().language.id),
      (1, "python"))
lab.board_box.setCurrentIndex(lab.board_box.findData("uno"))
check("no MicroPython on an Uno", (lab.open_code_button.isEnabled(),
                                   "doesn't run MicroPython" in lab.code_notes.text()),
      (False, True))
lab.lang_box.setCurrentIndex(0)
lab.idea_cards["weather"].click()
check("weather on Uno keeps the board", lab.build.board, "uno")
check("library hint for Arduino", "Adafruit SSD1306" in lab.code_notes.text(), True)
for spin in lab.counts.values():
    spin.setValue(4)
check("too many parts: no code", lab.open_code_button.isEnabled(), False)
check("too many parts: STOP shown", lab.wiring_notes.text().startswith("STOP"), True)
lab.steps.setCurrentRow(len(lab_steps) - 1)
check("last step has no next", lab.next_button.isEnabled(), False)
with tempfile.TemporaryDirectory() as tmp:
    path = project.from_idea(templates.get("disco"), "esp32").save(Path(tmp) / "disco")
    lab.open_build(str(path))
    check("open a build", (lab.build.idea, lab.board_box.currentData(),
                           lab.counts["neopixel"].value()), ("disco", "esp32", 1))
    bad = Path(tmp) / "bad.sparkbuild"
    bad.write_text("{}")
    opened = main.open_path(bad)
    check("a broken build doesn't open a lab", opened, None)
    lab2 = main.open_path(path)
    check("double-click a build opens the lab", isinstance(lab2, PrototypeLab), True)
    lab2.close()

print("Board Doctor")


def fake_env():
    return doctor.Env(platform="linux", python=(3, 11, 0), has_module=lambda n: True,
                      tools=Tools(), groups=["users"], exists=lambda p: False,
                      processes=["brltty"], devices=[], uid=1000)


doc = BoardDoctor(main, env=fake_env)
check("checks come back", wait(lambda: doc.summary.text() != "Checking…"), True)
check("summary", doc.summary.text(), "1 thing to fix before flashing.")
check("one row per check", doc.rows.count(), len(doctor.examine(fake_env())))

print("Files on the board")
board = FakeMicroPython({"/boot.py": b"# boot\n", "/main.py": b"print('hi')\n", "/lib": None})
device = SimpleNamespace(kind="serial", address="/dev/ttyACM0",
                         words=lambda: "Raspberry Pi Pico on ttyACM0")
files = BoardFilesWindow(main, scan=lambda: [device], open_port=lambda _a: board)
check("board offered", files.port_box.currentData(), "/dev/ttyACM0")
check("nothing to do before connecting", files.upload_button.isEnabled(), False)
files.connect_button.click()
check("connects", wait(lambda: files.files is not None and not files.busy), True)
check("lists files, folders first", [files.table.item(r, 0).text()
                                     for r in range(files.table.rowCount())],
      ["lib/", "boot.py", "main.py"])
check("free space shown", "free of" in files.space_words.text(), True)
files.table.selectRow(2)
check("file buttons on", files.open_button.isEnabled(), True)
before = main.tabs.count()
files.open_selected()
check("opens main.py in a tab", wait(lambda: main.tabs.count() == before + 1), True)
check("with its code", main.tabs.currentWidget().toPlainText(), "print('hi')\n")
with tempfile.TemporaryDirectory() as tmp:
    new = Path(tmp) / "song.py"
    new.write_text("notes = [1, 2, 3]\n")
    files.upload(str(new))
    check("upload lands", wait(lambda: not files.busy and "Sent" in files.status.text()), True)
    check("on the drive", board.drive.get("/song.py"), b"notes = [1, 2, 3]\n")
names = [files.table.item(r, 0).text() for r in range(files.table.rowCount())]
files.table.selectRow(names.index("song.py"))
files.delete(confirm=False)
check("delete works", wait(lambda: not files.busy and "Deleted" in files.status.text()), True)
check("gone from the drive", "/song.py" in board.drive, False)
files.connect_button.click()
check("disconnect", (files.files, files.table.rowCount()), (None, 0))
empty = BoardFilesWindow(main, scan=lambda: [], open_port=lambda _a: board)
check("no board: can't connect", empty.connect_button.isEnabled(), False)

print("menus")
names = [a.text() for a in main.findChildren(type(main.menuBar().actions()[0]))]
for name in ("Prototype Lab…", "Board Doctor…", "Files on the Board…"):
    check(f"{name} in the menus", name in names, True)

print(f"\nAll {passed} checks passed.")
