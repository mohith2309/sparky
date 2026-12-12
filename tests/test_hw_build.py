# Sparky 4.0 build tools: parts list, wiring diagram, project ideas, build
# files, Board Doctor, files on a MicroPython board and the new CLI commands.
# No board needed: the board is a fake MicroPython with a pretend drive.
# Run with: python3 tests/test_hw_build.py

import contextlib
import io
import os
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sparky.hw import boards as B  # noqa: E402
from sparky.hw import bom, diagram, doctor, pins, project, templates  # noqa: E402
from sparky.hw.boardfs import BoardFiles, size_words  # noqa: E402
from sparky.hw.repl import RawRepl, ReplError  # noqa: E402
from sparky.hw.tools import Tools  # noqa: E402
from fake_micropython import FakeMicroPython  # noqa: E402

passed = 0


def check(name, got, want):
    global passed
    assert got == want, f"FAILED: {name}\n  got:  {got!r}\n  want: {want!r}"
    passed += 1
    print(f"  ok - {name}")


def raises(name, fn, error, text=None):
    global passed
    try:
        fn()
    except error as err:
        if text is not None:
            assert text in str(err), f"FAILED: {name}\n  message: {err}\n  wanted: {text!r}"
        passed += 1
        print(f"  ok - {name}")
        return
    raise AssertionError(f"FAILED: {name}: no {error.__name__}")


def items(plan):
    return {i.name: i.qty for i in bom.parts_list(plan)}


print("parts list")
p = pins.plan_pins("uno", ["led", "led", "button"])
got = items(p)
check("board first", bom.parts_list(p)[0].name, B.get("uno").name)
check("one 220 Ω per LED", got["220 Ω resistor"], 2)
check("LEDs counted", got["LED"], 2)
check("no pull-up resistor for a button", "10 kΩ resistor" in got, False)
check("breadboard", got["Breadboard (half size or bigger)"], 1)
check("jumper wires: 3 signal, 3 ground, 2 spare", got["Jumper wires"], 8)
check("no divider on a 5 V board", "1 kΩ resistor" in items(pins.plan_pins("uno", ["sonar"])),
      False)
pico = items(pins.plan_pins("pico", ["sonar", "sonar"]))
check("divider per sonar on 3.3 V", (pico["1 kΩ resistor"], pico["2 kΩ resistor"]), (2, 2))
check("LDR and DHT share the 10 kΩ count",
      items(pins.plan_pins("esp32", ["light", "dht11"]))["10 kΩ resistor"], 2)
robot = items(pins.plan_pins("esp32", ["motor", "motor"]))
check("two motors", robot["DC motor"], 2)
check("one battery pack for the whole robot", robot["Battery pack (6 to 12 V)"], 1)
check("servos get their own supply", "5 V power supply (2 A or more)" in
      items(pins.plan_pins("uno", ["servo", "servo"])), True)
check("one servo stays on USB", "5 V power supply (2 A or more)" in
      items(pins.plan_pins("uno", ["servo"])), False)
check("NeoPixel needs a capacitor", items(pins.plan_pins("pico", ["neopixel"]))
      ["1000 µF capacitor"], 1)
check("empty build: board and cable only", len(bom.parts_list(pins.plan_pins("uno", []))), 2)
md = bom.markdown(p)
check("markdown table", md.splitlines()[2], "| Qty | Part | Why |")
csv = bom.csv_text(pins.plan_pins("uno", ["led"]))
check("CSV header", csv.splitlines()[0], "qty,part,why")
check("CSV quotes commas", '"make sure it carries data, not only charging"' in csv, True)

print("wiring diagram")
plan = pins.plan_pins("pico", ["sonar", "buzzer", "led", "servo"])
board_pins, cards, wires, (w, h) = diagram.layout(plan)
check("one card per part", len(cards), 4)
check("board shows only used pins", len(board_pins), len(plan.rows) + 2)   # + VBUS + GND
check("Pico calls 5 V VBUS", "VBUS" in board_pins and "5V" not in board_pins, True)
check("GND last on the board", list(board_pins)[-1], "GND")
check("every signal row is a wire", sum(1 for x in wires if x["kind"] != "power"),
      len(plan.rows))
check("ground wires are dark", {x["colour"] for x in wires if x["from"] == "GND"},
      {diagram.GROUND})
check("power wires are red", {x["colour"] for x in wires if x["from"] == "VBUS"},
      {diagram.POWER_RED})
signal_colours = [x["colour"] for x in wires if x["kind"] != "power"]
check("signal wires all different", len(set(signal_colours)), len(signal_colours))
check("echo marked for a divider",
      [x["role"] for x in wires if x["kind"] == "divider"], ["echo"])
check("tall enough for every card", h >= cards[-1]["y"] + cards[-1]["h"], True)
svg = diagram.svg(plan)
root = ET.fromstring(svg)
check("valid SVG", root.tag, "{http://www.w3.org/2000/svg}svg")
check("one curve per wire", svg.count("<path d=\"M"), len(wires))
check("names escaped", "&lt;" in diagram.svg(SimpleNamespace(
    board=SimpleNamespace(name="A<B", volts=5, family="avr"), parts=[], rows=[])), True)
check("dark mode changes the background", diagram.svg(plan, dark=True) != svg, True)
check("5 V board: LDR on 5V", "5V" in diagram.layout(pins.plan_pins("uno", ["light"]))[0], True)
check("3.3 V board: LDR on 3V3", "3V3" in diagram.layout(pins.plan_pins("esp32",
                                                                          ["light"]))[0], True)
check("short titles", diagram.short_title("Ultrasonic distance sensor (HC-SR04) 2"),
      "Ultrasonic distance sensor 2")
check("short titles leave short names", diagram.short_title("LED 1"), "LED 1")
empty = diagram.svg(pins.plan_pins("uno", []))
check("empty build says what to do", "Add a part" in empty, True)
with tempfile.TemporaryDirectory() as tmp:
    out = diagram.save(plan, Path(tmp) / "w.svg")
    check("saved to disk", Path(out).read_text().startswith("<svg"), True)

print("project ideas")
check("ten ideas", len(templates.IDEAS), 10)
check("ids unique", len(templates.BY_ID), len(templates.IDEAS))
for idea in templates.IDEAS:
    for board in idea.boards:
        idea_plan = pins.plan_pins(board, list(idea.parts))
        assert idea_plan.ok, f"{idea.id} on {board}: {idea_plan.errors}"
        assert pins.arduino_code(idea_plan)
check("every idea wires up on every board it suggests", True, True)
check("levels 1 to 3", {i.level for i in templates.IDEAS}, {1, 2, 3})
raises("unknown idea lists the real ones", lambda: templates.get("rocket"), KeyError, "blink")

print("build files")
build = project.from_idea(templates.get("parking"))
check("from an idea", (build.board, build.parts, build.name), ("uno", ["sonar", "buzzer", "led"],
                                                                "Parking sensor"))
check("other board", project.from_idea(templates.get("parking"), "pico").board, "pico")
with tempfile.TemporaryDirectory() as tmp:
    build.fixed = {"led1.signal": "13"}
    saved = build.save(Path(tmp) / "car")
    check("suffix added", saved.suffix, ".sparkbuild")
    again = project.load(saved)
    check("round trip", again, build)
    check("chosen pin kept", again.plan().pin_for("led1", "signal").silk(), "D13")
raises("not JSON", lambda: project.loads("{nope"), project.BuildError, "damaged")
raises("not a build", lambda: project.loads("{}"), project.BuildError, "isn't a Sparky build")
raises("newer Sparky", lambda: project.loads('{"sparky_build": 9}'), project.BuildError, "newer")
raises("unknown board", lambda: project.loads('{"sparky_build": 1, "board": "zx81"}'),
       project.BuildError, "zx81")
raises("unknown part", lambda: project.loads(
    '{"sparky_build": 1, "board": "uno", "parts": ["laser"]}'), project.BuildError, "laser")

print("Board Doctor")


def env(**kw):
    base = dict(platform="linux", python=(3, 11, 4), has_module=lambda n: True,
                tools=Tools(["arduino-cli"], ["esptool"], True), groups=["dialout"],
                exists=lambda p: False, processes=[], devices=[], uid=1000)
    base.update(kw)
    return doctor.Env(**base)


def by_name(checks):
    return {c.name: c for c in checks}


good = doctor.examine(env())
check("healthy Linux has no problems", [c.name for c in good
                                         if c.status in (doctor.BAD, doctor.WARN)], [])
check("no board is only info", by_name(good)["Boards"].status, doctor.INFO)
check("summary: all good when only info", doctor.summary(
    [c for c in good if c.name != "Boards"]).startswith("Everything looks good"), True)
c = by_name(doctor.examine(env(groups=["users"])))["USB permission"]
check("not in dialout", (c.status, "usermod -aG dialout" in c.fix), (doctor.BAD, True))
check("Arch uucp counts", by_name(doctor.examine(env(groups=["uucp"])))["USB permission"].status,
      doctor.OK)
check("root can open ports", by_name(doctor.examine(env(groups=[], uid=0)))
      ["USB permission"].status, doctor.OK)
check("brltty spotted", "apt remove brltty" in by_name(doctor.examine(
    env(processes=["brltty"])))["brltty"].fix, True)
check("brltty rules file spotted", "brltty" in by_name(doctor.examine(
    env(exists=lambda p: p.endswith("85-brltty.rules")))), True)
check("ModemManager spotted", by_name(doctor.examine(env(processes=["ModemManager"])))
      ["ModemManager"].status, doctor.WARN)
no_serial = by_name(doctor.examine(env(has_module=lambda n: n != "serial")))["pyserial"]
check("no pyserial", (no_serial.status, "pip install pyserial" in no_serial.fix),
      (doctor.BAD, True))
check("old Python", by_name(doctor.examine(env(python=(3, 7, 0))))["Python"].status, doctor.BAD)
no_tools = by_name(doctor.examine(env(tools=Tools())))
check("no Arduino tools is a warning", no_tools["Arduino tools"].status, doctor.WARN)
check("no esptool is a warning", no_tools["esptool"].status, doctor.WARN)
mac = doctor.examine(env(platform="darwin", groups=None))
check("no Linux checks on a Mac", "USB permission" in by_name(mac), False)
clone = SimpleNamespace(chip="CH340", words=lambda: "Arduino Uno on ttyUSB0")
check("CH340 note on a Mac", by_name(doctor.examine(env(platform="darwin", devices=[clone])))
      ["CH340 driver"].status, doctor.INFO)
check("CH340 note on Windows", "Device Manager" in by_name(doctor.examine(
    env(platform="win32", devices=[clone])))["CH340 driver"].fix, True)
check("board found", by_name(doctor.examine(env(devices=[clone])))["Boards"].says,
      "Found 1: Arduino Uno on ttyUSB0")
check("summary counts problems", doctor.summary(doctor.examine(
    env(groups=[], has_module=lambda n: False))), "2 things to fix before flashing.")
check("summary for setup left", doctor.summary(doctor.examine(env(tools=Tools()))),
      "Ready for some boards. 2 things to set up for the rest.")

print("files on the board")


board = FakeMicroPython({"/boot.py": b"# boot\n", "/main.py": b"print('hi')\n", "/lib": None,
                         "/lib/ssd1306.py": b"x" * 3000})
repl = RawRepl(board, sleep=lambda _s: None)
repl.enter()
fs = BoardFiles(repl)
check("list: folders first, then files", fs.ls(), [("lib", 0, True), ("boot.py", 7, False),
                                                   ("main.py", 12, False)])
check("list a folder", fs.ls("/lib"), [("ssd1306.py", 3000, False)])
check("read a file", fs.get("main.py"), b"print('hi')\n")
blob = bytes(range(256)) * 5
fs.put("data.bin", blob)
check("binary round trip", fs.get("data.bin"), blob)
check("free space", fs.df(), (4096 * 256, 4096 * (256 - (3000 + 7 + 12 + len(blob)) // 4096)))
fs.rm("data.bin")
check("delete a file", "/data.bin" in board.drive, False)
fs.mkdir("sounds")
check("make a folder", board.drive.get("/sounds", "missing"), None)
fs.rm("sounds")
check("delete an empty folder", "/sounds" in board.drive, False)
raises("folder with files stays", lambda: fs.rm("lib"), ReplError, "board said")
raises("missing file explained", lambda: fs.get("nope.py"), ReplError, "board said")
raises("sneaky names refused", lambda: fs.get("../etc/passwd"), ReplError, "isn't allowed")
raises("whole drive refused", lambda: fs.rm("/"), ReplError, "won't delete")
check("size words", (size_words(12), size_words(3000), size_words(5 * 1024 * 1024)),
      ("12 bytes", "2.9 KB", "5.0 MB"))

print("command line")
from sparky.hw import cli  # noqa: E402


def run_cli(*argv):
    out = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out):
        try:
            cli.main(list(argv))
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
            if isinstance(e.code, str):
                print(e.code)
    return code, out.getvalue()


with tempfile.TemporaryDirectory() as tmp:
    old = os.getcwd()
    os.chdir(tmp)
    try:
        code, text = run_cli("ideas")
        check("ideas listed", ("parking" in text, text.count("\n")), (True, 10))
        code, text = run_cli("new", "weather", "--board", "esp32")
        check("new build saved", Path("weather.sparkbuild").exists(), True)
        check("new prints wiring", "OLED" in text, True)
        code, text = run_cli("bom", "weather.sparkbuild")
        check("bom from a build", "10 kΩ resistor" in text, True)
        code, text = run_cli("bom", "--board", "uno", "--parts", "led", "--csv")
        check("bom as CSV", text.startswith("qty,part,why"), True)
        code, text = run_cli("diagram", "weather.sparkbuild", "--out", "w.svg")
        check("diagram saved", Path("w.svg").read_text().startswith("<svg"), True)
        code, text = run_cli("new", "rocket")
        check("bad idea is a plain error", (code, "blink" in text), (1, True))
        check("new commands routed from python -m sparky",
              {"ideas", "new", "bom", "diagram", "doctor", "files"} <= set(cli.HW_COMMANDS),
              True)
    finally:
        os.chdir(old)

print(f"\nAll {passed} checks passed.")
