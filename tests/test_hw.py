# Sparky 4.0 board flashing: boards, UF2 files, firmware sniffing, the plan,
# the runner, the MicroPython uploader, board detection and the pin planner.
# Nothing here needs a real board: drives are temp folders, serial ports and
# tools are fakes. Run with: python3 tests/test_hw.py

import struct
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sparky.hw import boards as B  # noqa: E402
from sparky.hw import detect, firmware as F, pins, uf2  # noqa: E402
from sparky.hw.plan import make_plan  # noqa: E402
from sparky.hw.repl import RawRepl, ReplError  # noqa: E402
from sparky.hw.run import Hooks, explain, run_plan  # noqa: E402
from sparky.hw.tools import Tools  # noqa: E402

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


TMP = Path(tempfile.mkdtemp(prefix="sparky-hw-test-"))
ALL_TOOLS = Tools(arduino_cli=["arduino-cli"], esptool=["esptool"], serial_ok=True)
NO_TOOLS = Tools()


def write(name, data):
    path = TMP / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        path.write_text(data, encoding="utf-8")
    else:
        path.write_bytes(data)
    return path


print("boards")
check("every board id is unique", len(B.BY_ID), len(B.BOARDS))
for board in B.BOARDS:
    check(f"{board.id} has a way to flash", bool(board.methods), True)
    names = [p.name for p in board.pins]
    check(f"{board.id} pin names are unique", len(names), len(set(names)))
    if B.UF2 in board.methods:
        check(f"{board.id} knows its UF2 family", bool(board.uf2_family), True)
    if B.ESPTOOL in board.methods:
        check(f"{board.id} knows its esptool chip", bool(board.esp_chip), True)
esp32 = B.get("esp32")
check("ESP32 flash pins are never offered", [p for p in esp32.pins if p.name in
                                             {"6", "7", "8", "9", "10", "11"}], [])
check("ESP32 GPIO34 is input only", esp32.pin("34").does(B.DOUT), False)
check("Pico onboard LED", B.get("pico").led, "GP25")
raises("unknown board explains", lambda: B.get("arduino-banana"), KeyError, "uno")
check("CH340 clones match AVR boards",
      {b.id for b, _ in B.matches(0x1A86, 0x7523)} >= {"uno", "nano"}, True)
check("Pico bootloader is boot mode", B.matches(0x2E8A, 0x0003)[0][1], "boot")


print("UF2 files")
payload = bytes(range(256)) * 9 + b"tail"
blob = uf2.from_bin(payload, 0x10000000, B.FAMILY_RP2040)
check("UF2 is whole 512-byte blocks", len(blob) % 512, 0)
info = uf2.read(blob)
check("block count", info.blocks, 10)
check("start address", info.start, 0x10000000)
check("end address is whole 256-byte pages", info.end, 0x10000000 + 10 * 256)
check("family", info.main_family(), B.FAMILY_RP2040)
start, image = uf2.to_bin(blob)
check("round trip back to bytes", (start, image[:len(payload)]), (0x10000000, payload))
check("last page padded with zeros", image[len(payload):], bytes(10 * 256 - len(payload)))
check("magic numbers", struct.unpack_from("<II", blob, 0), (0x0A324655, 0x9E5D5157))
check("end magic", struct.unpack_from("<I", blob, 508)[0], 0x0AB16F30)
raises("half a block is refused", lambda: uf2.read(blob[:700]), uf2.UF2Error)
raises("empty file is refused", lambda: uf2.read(b""), uf2.UF2Error)
broken = bytearray(blob)
struct.pack_into("<I", broken, 512 * 3, 0xDEADBEEF)
raises("bad magic is caught", lambda: uf2.read(bytes(broken)), uf2.UF2Error)
missing = blob[:512 * 4] + blob[512 * 5:]
raises("a missing block is caught", lambda: uf2.read(missing), uf2.UF2Error)
check("INFO_UF2.TXT", uf2.parse_info_txt("UF2 Bootloader v3.0\nModel: Raspberry Pi RP2\n"
                                        "Board-ID: RPI-RP2\n")["Board-ID"], "RPI-RP2")


print("firmware sniffing")


def hex_line(addr, data, kind=0):
    body = bytes([len(data), addr >> 8, addr & 255, kind]) + data
    return ":" + (body + bytes([(-sum(body)) & 255])).hex().upper()


good_hex = "\n".join([hex_line(0, b"\x0c\x94\x5c\x00" * 4), hex_line(16, b"\x01\x02"),
                      ":00000001FF"]) + "\n"
lo, hi, total = F.parse_hex(good_hex)
check("HEX range", (lo, hi, total), (0, 18, 18))
raises("HEX checksum is checked", lambda: F.parse_hex(good_hex.replace("0C94", "0C95", 1)),
       F.FirmwareError)
check("HEX file kind", F.inspect(write("blink.hex", good_hex)).kind, F.HEX)
check("UF2 by content even with an odd name",
      F.inspect(write("firmware.dat", blob)).kind, F.UF2)
esp_s3 = bytearray(b"\xE9\x03\x02\x20" + bytes(8) + b"\x09\x00" + bytes(2000))
fw = F.inspect(write("micropython-s3.bin", bytes(esp_s3)))
check("ESP image found", fw.kind, F.ESP_BIN)
check("ESP chip read from the header", fw.esp_chip, "esp32s3")
check("plain bin", F.inspect(write("app.bin", b"\x00\x20\x04\x20" * 64)).kind, F.BIN)
check("ELF explains itself", bool(F.inspect(write("app.elf", b"\x7fELF" + bytes(60))).problems),
      True)
bad_py = F.inspect(write("bad.py", "print('hi'\n"))
check("Python syntax mistakes stop the flash", bool(bad_py.problems), True)
sketch = TMP / "Blink"
sketch.mkdir(exist_ok=True)
(sketch / "Blink.ino").write_text("void setup(){}\nvoid loop(){}\n")
check("sketch folder", F.inspect(sketch).kind, F.SKETCH)
raises("missing file", lambda: F.inspect(TMP / "nope.uf2"), F.FirmwareError)


print("the plan")
pico_uf2 = write("pico-fw.uf2", blob)
plan = make_plan("pico", pico_uf2, tools=ALL_TOOLS)
check("UF2 with no board plugged in asks for BOOTSEL", [s.kind for s in plan.steps],
      ["note", "you", "wait_drive", "copy", "wait_gone"])
check("UF2 plan is ok", plan.ok, True)
plan = make_plan("pico2", pico_uf2, tools=ALL_TOOLS)
check("RP2040 file on a Pico 2 stops", plan.ok, False)
check("…and says what to download", "Pico 2 (RP2350) build" in plan.errors[0], True)
plan = make_plan("pico", pico_uf2, target="/dev/ttyACM0", tools=ALL_TOOLS)
check("Pico running a program gets the 1200 baud touch", plan.steps[1].kind, "touch")
drive = TMP / "RPI-RP2"
drive.mkdir(exist_ok=True)
(drive / "INFO_UF2.TXT").write_text("Model: Raspberry Pi RP2\nBoard-ID: RPI-RP2\n")
plan = make_plan("pico", pico_uf2, target=str(drive), tools=ALL_TOOLS)
check("drive already there: copy straight away", [s.kind for s in plan.steps],
      ["note", "copy", "wait_gone"])
big = uf2.from_bin(bytes(3 * 1024 * 1024), 0x10000000, B.FAMILY_RP2040)
check("too big for the Pico's 2 MB", make_plan("pico", write("big.uf2", big),
                                               tools=ALL_TOOLS).ok, False)
raw = write("app.bin", b"\x00\x20\x04\x20" * 64)
plan = make_plan("pico", raw, tools=ALL_TOOLS, scratch=str(TMP / "scratch"))
check(".bin on a Pico is turned into UF2 first", plan.steps[0].kind, "convert")
check("…at the start of flash", plan.steps[0].args["base"], 0x10000000)

s3_fw = TMP / "micropython-s3.bin"
plan = make_plan("esp32s3", s3_fw, target="/dev/ttyUSB0", tools=ALL_TOOLS, erase=True)
check("ESP32-S3 erase then write", [s.kind for s in plan.steps], ["run", "run", "note"])
check("esptool command", plan.steps[1].args["cmd"][:8],
      ["esptool", "--chip", "esp32s3", "--port", "/dev/ttyUSB0", "--baud", "460800",
       "write_flash"])
check("S3 firmware goes at 0x0", plan.steps[1].args["cmd"][-2], "0x0")
plan = make_plan("esp32", s3_fw, target="/dev/ttyUSB0", tools=ALL_TOOLS)
check("S3 firmware on a plain ESP32 stops", plan.ok, False)
check("…and names the right build", "ESP32 build" in plan.errors[0], True)
check("no esptool explains how to get it",
      "pip install esptool" in make_plan("esp32s3", s3_fw, target="COM4",
                                         tools=NO_TOOLS).errors[0], True)
plan = make_plan("esp32", raw, target="COM4", tools=ALL_TOOLS, offset=0x10000)
check("app .bin at 0x10000", plan.steps[0].args["cmd"][-2], "0x10000")

plan = make_plan("uno", sketch, target="/dev/ttyACM0", tools=ALL_TOOLS)
check("Arduino sketch uses compile --upload", plan.steps[0].args["cmd"][:6],
      ["arduino-cli", "compile", "--upload", "--fqbn", "arduino:avr:uno", "--port"])
plan = make_plan("uno", TMP / "blink.hex", target="/dev/ttyACM0", tools=ALL_TOOLS)
check("HEX uses upload --input-file", "--input-file" in plan.steps[0].args["cmd"], True)
check("HEX on a Pico stops", make_plan("pico", TMP / "blink.hex", tools=ALL_TOOLS).ok, False)
check("no port, no flash", make_plan("uno", sketch, tools=ALL_TOOLS).ok, False)
check("no arduino-cli explains", "Set up Arduino" in
      make_plan("uno", sketch, target="COM3", tools=NO_TOOLS).errors[0], True)
leo = make_plan("leonardo", sketch, target="COM3", tools=ALL_TOOLS)
check("Leonardo warns that its port blinks", bool(leo.warnings), True)

py = write("blink.py", "from machine import Pin\nPin(25, Pin.OUT).on()\n")
plan = make_plan("pico", py, target="/dev/ttyACM0", tools=ALL_TOOLS)
check("MicroPython: save as main.py then restart", [s.kind for s in plan.steps],
      ["repl_put", "repl_reset"])
check("MicroPython on an Uno stops", make_plan("uno", py, target="COM3",
                                               tools=ALL_TOOLS).ok, False)
plan = make_plan("pico", py, target="/dev/ttyACM0", tools=ALL_TOOLS, main_name="lib.py")
check("another name warns it won't start alone", bool(plan.warnings), True)
check("dry-run words mention the board", "Raspberry Pi Pico" in plan.words(), True)


print("running a plan (fake drives, fake tools)")


def fake_drives(folder):
    return lambda: detect.uf2_drives([folder])


drive2 = TMP / "drives" / "RPI-RP2"
drive2.mkdir(parents=True, exist_ok=True)
(drive2 / "INFO_UF2.TXT").write_text("Board-ID: RPI-RP2\n")
plan = make_plan("pico", pico_uf2, tools=ALL_TOOLS)
lines, progress, clock = [], [], [0.0]


def tick(seconds):
    clock[0] += seconds
    (drive2 / "INFO_UF2.TXT").unlink(missing_ok=True)   # the board "reboots"


hooks = Hooks(log=lines.append, progress=lambda d, t: progress.append((d, t)),
              find_drives=fake_drives(TMP / "drives"), sleep=tick, clock=lambda: clock[0])
result = run_plan(plan, hooks)
check("UF2 flash works", result.ok, True)
check("file landed on the drive", (drive2 / "pico-fw.uf2").read_bytes(), blob)
check("progress reached 100%", progress[-1][0], progress[-1][1])
check("log ends with done", lines[-1], "✓ Done.")

empty = TMP / "nodrives"
empty.mkdir(exist_ok=True)
clock[0] = 0
hooks = Hooks(log=lambda _l: None, find_drives=fake_drives(empty),
              sleep=lambda s: clock.__setitem__(0, clock[0] + s), clock=lambda: clock[0])
result = run_plan(make_plan("pico", pico_uf2, tools=ALL_TOOLS), hooks)
check("no drive: gives up with a reason", (result.ok, "BOOTSEL" in result.message), (False, True))
check("stop button stops", run_plan(make_plan("pico", pico_uf2, tools=ALL_TOOLS),
                                    Hooks(log=lambda _l: None, cancelled=lambda: True)).ok, False)


class FakeProc:
    def __init__(self, out, code):
        self.stdout = iter(out)
        self.code = code

    def wait(self):
        return self.code

    def kill(self):
        pass


ran = []


def popen_ok(cmd, **_kw):
    ran.append(cmd)
    return FakeProc(["Writing at 0x00000000... (50 %)\n", "Writing at 0x00010000... (100 %)\n",
                     "Hash of data verified.\n"], 0)


plan = make_plan("esp32s3", s3_fw, target="/dev/ttyUSB0", tools=ALL_TOOLS)
seen = []
result = run_plan(plan, Hooks(log=lambda _l: None, popen=popen_ok,
                              progress=lambda d, t: seen.append(d)))
check("esptool flash works", result.ok, True)
check("percent read from esptool", seen, [50, 100])
result = run_plan(plan, Hooks(log=lambda _l: None, popen=lambda c, **k: FakeProc(
    ["A fatal error occurred: Failed to connect to ESP32-S3: Wrong boot mode detected\n"], 2)))
check("boot mode failure explained", "BOOT button" in result.message, True)
check("busy port explained", "busy" in explain("could not open port /dev/ttyUSB0: Resource busy"),
      True)
check("Linux permission explained", "dialout" in explain("[Errno 13] Permission denied"), True)
check("unknown error stays quiet", explain("something odd"), None)


print("MicroPython raw REPL (fake board)")


class FakeBoard:
    """Just enough MicroPython raw REPL to take a file."""

    def __init__(self, broken=False):
        self.out = bytearray()
        self.buf = b""
        self.files = {}
        self.broken = broken
        self.closed = False
        self.dtr = True

    def write(self, data):
        for byte in data:
            self._byte(bytes([byte]))

    def _byte(self, b):
        if b == b"\x01":
            self.out += b"raw REPL; CTRL-B to exit\r\n>"
        elif b == b"\x04" and self.buf:
            code, self.buf = self.buf.decode(), b""
            self.out += b"OK"
            printed, err = self._run(code)
            self.out += printed.encode() + b"\x04" + err.encode() + b"\x04>"
        elif b not in (b"\x02", b"\x03", b"\r", b"\x04"):
            self.buf += b

    def _run(self, code):
        if self.broken:
            return "", "Traceback:\nOSError: 28\n"
        env = {"files": self.files}
        if code.startswith("f=open("):
            self.name = eval(code.split("(", 1)[1].split(",")[0])
            self.files[self.name] = b""
        elif code.startswith("w("):
            self.files[self.name] += eval(code[2:-1])
        elif "os.stat" in code:
            name = eval(code.split("os.stat(")[1].split(")")[0])
            return f"{len(self.files.get(name, b''))}\r\n", ""
        del env
        return "", ""

    def read(self, n):
        chunk, self.out = bytes(self.out[:n]), self.out[n:]
        return chunk

    in_waiting = 0

    def reset_input_buffer(self):
        self.out.clear()

    def close(self):
        self.closed = True


board = FakeBoard()
repl = RawRepl(board, sleep=lambda _s: None)
repl.enter()
code = ("x = 'quotes \" and \\\\ and ünïcode'\n" * 30).encode()
repl.put("main.py", code)
check("file arrives byte for byte", board.files["main.py"], code)
raises("odd names are refused", lambda: repl.put("../boot.py", b""), ReplError)
raises("full drive explained", lambda: RawRepl(FakeBoard(broken=True),
                                               sleep=lambda _s: None).exec("1"), ReplError, "full")
fake = FakeBoard()
plan = make_plan("pico", py, target="/dev/ttyACM0", tools=ALL_TOOLS)
result = run_plan(plan, Hooks(log=lambda _l: None, open_serial=lambda p, b: fake,
                              sleep=lambda _s: None))
check("MicroPython upload through the runner", fake.files.get("main.py"), py.read_bytes())
check("port closed afterwards", fake.closed, True)


print("finding boards")


def port(device, vid, pid, desc="USB"):
    return SimpleNamespace(device=device, vid=vid, pid=pid, description=desc, serial_number="1")


found = detect.serial_devices(lambda: [port("/dev/ttyACM0", 0x2E8A, 0x0005),
                                       port("/dev/ttyUSB0", 0x1A86, 0x7523),
                                       port("/dev/ttyS0", None, None),
                                       port("/dev/ttyACM9", 0x1234, 0x5678)])
check("only board-like ports", [d.address for d in found], ["/dev/ttyACM0", "/dev/ttyUSB0"])
check("Pico running MicroPython is recognised", found[0].candidates[0].id, "pico")
check("Pico, Pico W or Pico 2: asks which", found[0].words(),
      "Raspberry Pi Pico, Raspberry Pi Pico W or Raspberry Pi Pico 2 on ttyACM0 (pick which)")
check("CH340 clone is named", found[1].chip, "CH340")
check("clone asks which board", "pick which" in found[1].words(), True)
drives = detect.uf2_drives([TMP / "drives-for-scan"])
check("no drives folder, no crash", drives, [])
root = TMP / "drives-for-scan"
(root / "RP2350").mkdir(parents=True, exist_ok=True)
(root / "RP2350" / "INFO_UF2.TXT").write_text("Model: Raspberry Pi RP2350\nBoard-ID: RP2350\n")
drives = detect.uf2_drives([root])
check("Pico 2 drive found", drives[0].board().id, "pico2")


print("pin planner")
for board in B.BOARDS:
    p = pins.plan_pins(board, ["led", "button"])
    check(f"{board.id}: LED and button fit", p.ok, True)
    used = [r.pin.name for r in p.rows]
    check(f"{board.id}: no pin used twice", len(used), len(set(used)))
p = pins.plan_pins("esp32", ["led", "button", "knob", "servo", "sonar", "oled", "dht11"])
check("busy ESP32 plan works", p.ok, True)
risky = {"0", "1", "2", "3", "5", "12", "15"}
check("ESP32 avoids boot and serial pins", [r.pin.name for r in p.rows if r.pin.name in risky], [])
busy_pico = pins.plan_pins("pico", ["led"] * 6 + ["button"] * 6 + ["knob"] * 3)
check("Pico keeps GP0/GP1 free for serial",
      [r.pin.name for r in busy_pico.rows if r.pin.name in ("GP0", "GP1")], [])
check("knob on an analog pin", p.pin_for("knob1", "wiper").does(B.ADC), True)
check("OLED on the I2C pins", (p.pin_for("oled1", "sda").name, p.pin_for("oled1", "scl").name),
      ("21", "22"))
check("5 V echo warning", any("voltage divider" in w for w in p.warnings), True)
check("ESP32 uses ESP32Servo", "ESP32Servo" in p.libraries(), True)
two = pins.plan_pins("uno", ["oled", "oled"])
check("two I2C parts share one bus", two.pin_for("oled1", "sda").name,
      two.pin_for("oled2", "sda").name)
clash = pins.plan_pins("uno", ["led", "button"], fixed={"led1.signal": "4",
                                                       "button1.signal": "4"})
check("same pin twice is caught", clash.ok, False)
bad = pins.plan_pins("uno", ["knob"], fixed={"knob1.wiper": "4"})
check("knob on a digital-only pin is caught", bad.ok, False)
servo_motor = pins.plan_pins("uno", ["servo", "motor"], fixed={"motor1.ena": "9"})
check("Uno Servo library vs PWM on pin 9 warns",
      any("9" in w and "Servo" in w for w in servo_motor.warnings), True)
raises("unknown part explains", lambda: pins.plan_pins("uno", ["laser"]), KeyError, "led")
crowd = pins.plan_pins("esp8266", ["led"] * 4 + ["button"] * 4 + ["knob"] * 2)
check("too many parts says so", crowd.ok, False)

code = pins.arduino_code(p)
check("Arduino code has setup and loop", ("void setup()" in code, "void loop()" in code),
      (True, True))
check("Arduino code prints for the plotter", "Serial.print" in code, True)
mp = pins.micropython_code(pins.plan_pins("pico", ["led", "knob", "servo", "button"]))
compile(mp, "main.py", "exec")
check("MicroPython code compiles", "from machine import" in mp, True)
check("no MicroPython for an Uno", pins.micropython_code(pins.plan_pins("uno", ["led"])), None)
check("wiring table", pins.plan_pins("pico", ["led"]).table().startswith("Wiring for"), True)

print(f"\nAll {passed} checks passed.")
