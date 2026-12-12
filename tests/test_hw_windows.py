# Sparky 4.0 Flash Station and Pin Planner windows, without a screen and
# without a board. Run with: python3 tests/test_hw_windows.py

import faulthandler
import os
import sys
faulthandler.dump_traceback_later(90, exit=True)   # never hang CI
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["HOME"] = tempfile.mkdtemp(prefix="sparky-home-")   # keep real settings untouched
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from sparky.hw import detect, uf2  # noqa: E402
from sparky.hw import boards as B  # noqa: E402
from sparky.hw.tools import Tools  # noqa: E402
from sparky.ide.app import MainWindow  # noqa: E402
from sparky.ide.flash_station import FlashStation  # noqa: E402
from sparky.ide.pin_planner import PinPlanner  # noqa: E402

passed = 0


def check(name, got, want):
    global passed
    assert got == want, f"FAILED: {name}\n  got:  {got!r}\n  want: {want!r}"
    passed += 1
    print(f"  ok - {name}")


def lines(station):
    return [station.steps.item(i).text() for i in range(station.steps.count())]


def settle(station):
    for _ in range(50):
        app.processEvents()
        if not station.running:
            return


os.environ["SPARKY_SAFE_MODE"] = "1"     # no update checks or extensions
main = MainWindow()
main.settings.setValue("first_run_done", True)   # no welcome dialog
tools = Tools(arduino_cli=["arduino-cli"], esptool=["esptool"], serial_ok=True)
TMP = Path(tempfile.mkdtemp(prefix="sparky-win-"))
drives = TMP / "drives"
drives.mkdir()

print("Flash Station")
pico_port = detect.Device("serial", "/dev/ttyACM0", "Board in FS mode", 0x2E8A, 0x0005,
                          candidates=[B.get("pico"), B.get("pico_w"), B.get("pico2")])
station = FlashStation(main, scan=lambda: [pico_port], tools=tools, auto_refresh=False)
station.got_devices([pico_port])
check("plugged-in Pico is listed", station.where_box.currentText().startswith("Raspberry Pi Pico"),
      True)
check("board follows the plugged-in device", station.board_box.currentData(), "pico")
main.open_text("from machine import Pin\nPin(25, Pin.OUT).on()\n", "main.py", "python")
station.replan()
text = lines(station)
check("the plan says what it will do", any("Save main.py on the board as main.py" in t
                                           for t in text), True)
check("Flash is ready", station.flash_button.isEnabled(), True)
check("erase box only for ESP boards", station.erase.isHidden(), True)

main.open_text("this is not ( python\n", "broken.py", "python")
station.replan()
check("a Python mistake stops the flash", station.flash_button.isEnabled(), False)
check("…and says why", any(t.startswith("STOP") and "Line 1" in t for t in lines(station)), True)

firmware = TMP / "blink.uf2"
firmware.write_bytes(uf2.from_bin(bytes(1000), 0x10000000, B.FAMILY_RP2040))
station.use_file(str(firmware))
station.board_box.setCurrentIndex(station.board_box.findData("pico2"))
station.replan()
check("wrong chip family stops", station.flash_button.isEnabled(), False)
station.board_box.setCurrentIndex(station.board_box.findData("pico"))
station.replan()
check("right family is fine", station.flash_button.isEnabled(), True)

# flash it for real into a fake drive: the board "reboots" when the file lands
drive = drives / "RPI-RP2"
drive.mkdir()
(drive / "INFO_UF2.TXT").write_text("Board-ID: RPI-RP2\n")
station.got_devices(detect.uf2_drives([drives]))
check("bootloader drive is picked up", station.where_box.currentText().startswith(
    "Raspberry Pi Pico, ready for a UF2 file"), True)
station.replan()
results = []
station.bridge.done.connect(results.append)
station.flash()
check("Flash button waits while flashing", station.flash_button.isEnabled(), False)
import time  # noqa: E402
deadline = time.monotonic() + 10
while (drive / "blink.uf2").exists() is False and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.02)
(drive / "INFO_UF2.TXT").unlink()
while not results and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.02)
app.processEvents()
check("flash finished", results and results[0].ok, True)
check("file is on the drive", (drive / "blink.uf2").read_bytes(), firmware.read_bytes())
check("result shown", station.result.text().startswith("✓"), True)
check("log shows the steps", "✓ Done." in station.log.toPlainText(), True)
station.close()

print("Pin Planner")
planner = PinPlanner(main, board_id="esp32")
planner.counts["servo"].setValue(1)
planner.counts["sonar"].setValue(1)
check("wiring rows", planner.table.rowCount(), 4)
check("5 V warning shown", "voltage divider" in planner.notes.text(), True)
check("library hint", "ESP32Servo" in planner.notes.text(), True)
before = main.tabs.count()
planner.open_arduino()
planner.open_micropython()
check("two code tabs opened", main.tabs.count() - before, 2)
check("Arduino tab is Arduino", main.tabs.widget(before).language.id, "arduino")
planner.board_box.setCurrentIndex(planner.board_box.findData("uno"))
check("Uno has no MicroPython", planner.mp_button.isEnabled(), False)
for part in planner.counts.values():
    part.setValue(4)
check("too many parts stops the code buttons", planner.arduino_button.isEnabled(), False)

print("menus")
names = [a.text() for a in main.findChildren(type(main.menuBar().actions()[0]))]
check("Flash Station in the menus", "Flash Station…" in names, True)
check("Pin Planner in the menus", "Pin Planner…" in names, True)

print(f"\nAll {passed} checks passed.")
