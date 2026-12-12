# Sparky 4.0 third round: the board simulator, printable build sheets and
# board info. No board and no browser needed.
# Run with: python3 tests/test_hw_sim.py

import contextlib
import io
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sparky.hw import pins, project, sheet, sim, templates  # noqa: E402
from sparky.hw.boardfs import BoardFiles, info_words  # noqa: E402
from sparky.hw.repl import RawRepl  # noqa: E402
from fake_micropython import FakeMicroPython  # noqa: E402

passed = 0


def check(name, got, want):
    global passed
    assert got == want, f"FAILED: {name}\n  got:  {got!r}\n  want: {want!r}"
    passed += 1
    print(f"  ok - {name}")


def run(board, parts, ms=1000, code=None, **inputs):
    s = sim.Simulator(pins.plan_pins(board, parts), code=code, speed=0)
    for key, value in inputs.items():
        var, _, what = key.partition("__")
        s.set_input(var, what or next(iter(s.inputs[var])), value)
    return s, s.run_for(ms)


print("simulator: Sparky's own code on every idea")
for idea in templates.IDEAS:
    for board in idea.boards:
        b = project.from_idea(idea, board)
        _s, snap = sim.Simulator(b.plan(), speed=0), None
        snap = _s.run_for(1500)
        check(f"{idea.id} on {board} runs clean", (snap.error, snap.ms >= 1500), ("", True))

print("simulator: outputs")
s, snap = run("pico", ["led"], ms=250)
check("LED off in the first half second", snap.parts["led1"]["level"], 0.0)
s, snap = run("pico", ["led"], ms=750)
check("LED on in the next half second", snap.parts["led1"]["level"], 1.0)
_s, snap = run("pico", ["servo"], ms=900)
check("servo sweeps to 90° at 0.9 s", abs(snap.parts["servo1"]["angle"] - 90) <= 2, True)
check("servo angle maths", (sim.servo_angle(int(0.5 / 20 * 65535)),
                            sim.servo_angle(int(1.5 / 20 * 65535)),
                            sim.servo_angle(int(2.5 / 20 * 65535))), (0, 90, 180))
_s, snap = run("pico", ["buzzer"], ms=100)
check("buzzer beeps at 880 Hz", (snap.parts["buzzer1"]["on"], snap.parts["buzzer1"]["freq"]),
      (True, 880))
_s, snap = run("pico", ["buzzer"], ms=400)
check("buzzer quiet between beeps", snap.parts["buzzer1"]["on"], False)
_s, snap = run("pico", ["neopixel"], ms=300)
colors = snap.parts["pixels1"]["colors"]
check("8 NeoPixels coloured", (len(colors), all(any(c) for c in colors)), (8, True))
_s, snap = run("esp32", ["oled"], ms=2600)
check("OLED shows the seconds", snap.parts["oled1"]["texts"], [(0, 28, "2 s")])
_s, snap = run("esp32", ["motor"], ms=1000)
check("motor forward first", (snap.parts["motor1"]["direction"],
                              snap.parts["motor1"]["speed"]), ("forward", 0.58))
_s, snap = run("esp32", ["motor"], ms=4000)
check("motor backs up after 3 s", snap.parts["motor1"]["direction"], "back")
_s, snap = run("esp32", ["relay"], ms=2500)
check("relay clicks on at 2 s", snap.parts["relay1"]["on"], True)

print("simulator: inputs are sliders")
_s, snap = run("pico", ["knob"], ms=300, knob1=1234)
check("knob value printed", snap.printed[-1], "knob1_value:1234")
_s, snap = run("pico", ["button"], ms=300, button1=True)
check("pressed button reads pressed", snap.printed[-1], "button1_pressed:True")
_s, snap = run("pico", ["sonar"], ms=300, sonar1=25)
check("distance comes back in cm", snap.printed[-1], "sonar1_cm:25")
_s, snap = run("pico", ["sonar"], ms=600, sonar1=450)
check("too far: nothing echoes", snap.printed[-1], "sonar1_cm:0")
_s, snap = run("esp32", ["dht11"], ms=2100, dht1__temp=31, dht1__humidity=70)
check("thermometer reads the slider", snap.printed[-1], "dht1_temp:31 dht1_hum:70")
light = sim.Simulator(pins.plan_pins("esp8266", ["light"]), speed=0)
light.set_input("light1", "value", 999)
check("ESP8266 ADC(0) finds the light sensor", light.run_for(300).printed[-1],
      "light1_value:999")
try:
    s.set_input("nope", "value", 1)
    check("unknown input refused", False, True)
except KeyError:
    check("unknown input refused", True, True)

print("simulator: your own code")
code = """from machine import Pin, Timer
import time
led = Pin({pin}, Pin.OUT)
ticks = []
t = Timer(-1)
t.init(period=100, mode=Timer.PERIODIC, callback=lambda _: ticks.append(1))
while len(ticks) < 5:
    time.sleep_ms(10)
led.on()
print('ticks', len(ticks))
"""
plan = pins.plan_pins("pico", ["led"])
pin = plan.rows[0].pin.mp
s = sim.Simulator(plan, code=code.format(pin=pin), speed=0)
snap = s.run_for(5000)
check("timers fire on the pretend clock", (snap.printed, snap.finished, snap.ms),
      (["ticks 5"], True, 500))
check("LED lit by your code", snap.parts["led1"]["level"], 1.0)
s = sim.Simulator(plan, code="x = 1\nprint(x)\nled = Pin(1)\n", speed=0)
snap = s.run_for(100)
check("mistakes point at the line", snap.error.splitlines()[0],
      "Line 3: NameError: name 'Pin' is not defined")
s = sim.Simulator(plan, code="import socket\n", speed=0)
check("unknown modules explained", s.run_for(100).error.splitlines()[0],
      "Line 1: ImportError: The simulator doesn't have a 'socket' module yet.")
s = sim.Simulator(plan, code="print(open('x'))\n", speed=0)
check("no files from your computer", "NameError" in s.run_for(100).error, True)
s = sim.Simulator(plan, code="while True:\n    pass\n", speed=0)
check("a loop that never waits is caught", "never waits" in s.run_for(100).error, True)
s = sim.Simulator(plan, code="try:\n    while True:\n        pass\nexcept Exception:\n"
                  "    print('caught')\n", speed=0)
s.max_lines = 10_000
check("Stop can't be caught by except Exception", s.run_for(100).printed, [])
s = sim.Simulator(plan, code="print('a', end='')\nprint('b')\nprint(1, 2, sep='-')\n", speed=0)
check("print with end and sep", s.run_for(10).printed, ["ab", "1-2"])
s = sim.Simulator(plan, code="def f(:\n", speed=0)
check("syntax errors point at the line", s.run_for(10).error.startswith("Line 1: SyntaxError"),
      True)

print("simulator: runs in the background")
s = sim.Simulator(pins.plan_pins("pico", ["knob", "led"]), speed=4.0)
s.start()
time.sleep(0.4)
check("running in the background", s.running, True)
s.set_input("knob1", "value", 4321)
time.sleep(0.4)
snap = s.snapshot()
check("pretend clock keeps pace (4x)", 2000 < snap.ms < 5000, True)
check("slider moved while running", snap.printed[-1], "knob1_value:4321")
s.pause()
time.sleep(0.15)
frozen = s.snapshot().ms
time.sleep(0.3)
check("pause freezes the clock", s.snapshot().ms, frozen)
s.pause(False)
time.sleep(0.3)
check("play goes on", s.snapshot().ms > frozen, True)
s.stop()
check("stop ends the run", s.running, False)
s.start()
time.sleep(0.2)
check("start again restarts at 0", s.snapshot().ms < 1500, True)
s.stop()
spin = sim.Simulator(plan, code="while True:\n    pass\n", speed=1.0)
spin.start()
time.sleep(0.2)
spin.stop()
check("Stop works on a loop that never waits", spin.running, False)

print("simulator: boards without MicroPython")
s = sim.Simulator(pins.plan_pins("uno", ["led", "knob"]), speed=0)
check("Uno is tried as a Pico", (s.plan.board.id, "Pico" in s.note), ("pico", True))
check("same parts, same names", [v for _p, v, _l in s.plan.parts], ["led1", "knob1"])
check("describe words", sim.describe(s.run_for(300)),
      ["LED: off", "Knob (potentiometer): reads 32768"])

print("build sheet")
build = project.from_idea(templates.get("parking"), "esp32")
page = sheet.html_sheet(build)
check("is a whole page", (page.startswith("<!doctype html>"), page.rstrip().endswith("</html>")),
      (True, True))
check("has the drawing inline", "<svg" in page and "<?xml" not in page, True)
check("has the parts", "220 Ω resistor" in page and "Jumper wires" in page, True)
check("has the divider step on 3.3 V", "Put the 1 kΩ and 2 kΩ divider" in page, True)
check("ESP32 sheet has Arduino code", "The code (Arduino)" in page, True)
check("Python when asked", "main.py" in sheet.html_sheet(build, lang="python"), True)
check("Arduino first when the board can", sheet.pick_language(pins.plan_pins("pico", []).board),
      "arduino")
uno = project.Build(board="uno", parts=["led"], name="<b>Mine</b>")
check("Uno asked for Python gets Arduino", "The code (Arduino)" in sheet.html_sheet(uno, "python"),
      True)
check("names are escaped", "&lt;b&gt;Mine&lt;/b&gt;" in sheet.html_sheet(uno), True)
check("app preview can swap the drawing", "<img src='sparky://wiring.png'" in
      sheet.html_sheet(uno, drawing="sparky://wiring.png"), True)
steps = sheet.steps(uno.plan())
check("first step unplugs", steps[0].startswith("Unplug the Arduino Uno"), True)
check("a step per wire", any("connect its wire to" in s for s in steps), True)
with tempfile.TemporaryDirectory() as tmp:
    out = sheet.save(uno, Path(tmp) / "mine")
    check("saved as .html", (out.suffix, out.exists()), (".html", True))

print("board info")
for about, want in (
        ({"release": "1.24.1", "freq": 125_000_000, "free": 190_000, "used": 2_000},
         [("Board", "Raspberry Pi Pico with RP2040"), ("MicroPython", "1.24.1"),
          ("Speed", "125 MHz"), ("Memory free", "185.5 KB of 187.5 KB"),
          ("Unique id", "e6613810")]),
        ({"freq": (240_000_000, 80_000_000)},
         [("Speed", "240 MHz"), ("Memory free", "175.8 KB of 187.5 KB"),
          ("Unique id", "e6613810")]),
        (None, [])):
    board = FakeMicroPython(about=about)
    repl = RawRepl(board, timeout=2)
    repl.enter()
    check(f"board info {len(want)} rows", info_words(BoardFiles(repl).info()), want)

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
        code, text = run_cli("sim", "--board", "pico", "--parts", "knob,servo",
                             "--set", "knob1=1200", "--ms", "2000")
        check("sim runs from the command line", (code, "knob1_value:1200" in text,
                                                  "Servo: at" in text), (0, True, True))
        code, text = run_cli("sim", "--board", "pico", "--parts", "led", "--set", "x=1")
        check("sim explains a missing input", (code, "no inputs" in text), (1, True))
        Path("bad.py").write_text("lde.on()\n")
        code, text = run_cli("sim", "--board", "pico", "--parts", "led", "--code", "bad.py")
        check("sim shows your mistake", (code, "Line 1: NameError" in text), (1, True))
        run_cli("new", "parking", "--board", "uno")
        code, text = run_cli("sheet", "parking.sparkbuild", "--out", "p")
        check("sheet saved", (code, Path("p.html").exists()), (0, True))
        check("sim and sheet routed", {"sim", "sheet"} <= set(cli.HW_COMMANDS), True)
    finally:
        os.chdir(old)

print(f"\nAll {passed} checks passed.")
