# The pin planner: pick a board and some parts, get a pin for every wire,
# warnings that save boards, and starter code for Arduino and MicroPython.
#
# Scarce pins (analog, PWM, I2C, interrupts) are kept for the parts that need
# them, risky pins (strapping, USB serial, the LED) are used only when nothing
# else is left, and pins that can't do the job are never offered.

import re
from dataclasses import dataclass, field

from . import boards as B
from .boards import ADC, DAC, DIN, DOUT, IRQ, PWM, SCL, SDA, TOUCH


@dataclass(frozen=True)
class Wire:
    role: str            # "signal", "trig", "echo", "in1"...
    need: str            # the pin ability it needs
    prefer: tuple = ()   # abilities that make a pin better for it
    bus: str = ""        # "i2c": shared by every I2C part
    pullup: bool = False  # needs the pin's own pull-up resistor


@dataclass(frozen=True)
class Part:
    id: str
    name: str            # "LED"
    var: str             # "led", used for variable names
    wires: tuple
    power: str = ""      # what it plugs into besides the signal wires
    five_volt_out: bool = False   # sends 5 V back to the board
    needs_own_power: bool = False
    arduino_libs: tuple = ()
    mp_note: str = ""


PARTS = {p.id: p for p in (
    Part("led", "LED", "led", (Wire("signal", DOUT, (PWM,)),),
         "the long leg to the pin through a 220 Ω resistor, the short leg to GND"),
    Part("button", "Button", "button", (Wire("signal", DIN, (IRQ,), pullup=True),),
         "one side to the pin, the other side to GND (Sparky turns on the pull-up)"),
    Part("knob", "Knob (potentiometer)", "knob", (Wire("wiper", ADC),),
         "outer legs to 3.3 V/5 V and GND, the middle leg to the pin"),
    Part("light", "Light sensor (LDR)", "light", (Wire("signal", ADC),),
         "LDR from the board's voltage to the pin, a 10 kΩ resistor from the pin to GND"),
    Part("servo", "Servo", "servo", (Wire("signal", PWM),),
         "brown to GND, red to 5 V, orange to the pin", needs_own_power=True,
         arduino_libs=("Servo",)),
    Part("buzzer", "Buzzer", "buzzer", (Wire("signal", PWM),),
         "+ to the pin, - to GND"),
    Part("sonar", "Ultrasonic distance sensor (HC-SR04)", "sonar",
         (Wire("trig", DOUT), Wire("echo", DIN)),
         "VCC to 5 V, GND to GND", five_volt_out=True),
    Part("dht11", "Temperature and humidity sensor (DHT11)", "dht",
         (Wire("data", DOUT),), "VCC to 3.3 V, GND to GND, a 10 kΩ pull-up on data",
         arduino_libs=("DHT sensor library",)),
    Part("oled", "OLED screen 128×64 (SSD1306, I2C)", "oled",
         (Wire("sda", SDA, bus="i2c"), Wire("scl", SCL, bus="i2c")),
         "VCC to 3.3 V, GND to GND", arduino_libs=("Adafruit SSD1306", "Adafruit GFX Library"),
         mp_note="Needs ssd1306.py on the board: run `mpremote mip install ssd1306` once."),
    Part("neopixel", "NeoPixel strip (WS2812, 8 LEDs)", "pixels", (Wire("data", DOUT),),
         "5V to 5 V, GND to GND, a 330 Ω resistor in the data wire", needs_own_power=True,
         arduino_libs=("Adafruit NeoPixel",)),
    Part("motor", "DC motor driver (L298N), one motor", "motor",
         (Wire("ena", PWM), Wire("in1", DOUT), Wire("in2", DOUT)),
         "12 V to a battery pack, GND to the battery AND the board's GND",
         needs_own_power=True),
    Part("relay", "Relay module", "relay", (Wire("signal", DOUT),),
         "VCC to 5 V, GND to GND", needs_own_power=False),
)}

SCARCE = {ADC: 6, PWM: 3, SDA: 5, SCL: 5, IRQ: 1, DAC: 4, TOUCH: 1}
RISKY = 100


@dataclass
class Row:
    part: str            # "LED 1"
    var: str             # "led1"
    part_id: str
    role: str
    pin: B.Pin
    note: str = ""


@dataclass
class PinPlan:
    board: B.Board
    parts: list
    rows: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.errors

    def pin_for(self, var, role):
        for row in self.rows:
            if row.var == var and row.role == role:
                return row.pin
        return None

    def libraries(self):
        libs = []
        for part_id, _var, _label in self.parts:
            for lib in PARTS[part_id].arduino_libs:
                if lib == "Servo" and self.board.family.startswith("esp32"):
                    lib = "ESP32Servo"
                if lib == "Servo" and self.board.family.startswith("rp2"):
                    continue                  # built into the Pico core
                if lib not in libs:
                    libs.append(lib)
        return libs

    def table(self):
        lines = [f"Wiring for {self.board.name}", "",
                 "| Part | Wire | Board pin | How |", "|---|---|---|---|"]
        for row in self.rows:
            lines.append(f"| {row.part} | {row.role} | {row.pin.silk()} | {row.note} |")
        if self.warnings:
            lines += ["", "Careful:"] + [f"- {w}" for w in self.warnings]
        return "\n".join(lines)


def _risk(pin, wire):
    """How much worse a first choice this pin is, from what its warning is about."""
    warn = pin.warn.lower()
    if not warn:
        return 0
    if "serial" in warn or "usb data" in warn or "uart" in warn:
        return 2 * RISKY            # breaks uploads and printing
    if "psram" in warn:
        return int(1.5 * RISKY)
    if "strapping" in warn or "boot pin" in warn:
        return RISKY + 20
    if "input only" in warn:
        return 60 if wire.pullup else 0
    if "wi-fi" in warn:
        return 40 if wire.need == ADC else 5
    if "built-in led" in warn:
        return 30
    if "only analog" in warn:
        return 0
    if "no pwm" in warn:
        return 10
    return RISKY // 2


def _cost(pin, wire, part_id, board):
    cost = _risk(pin, wire)
    if pin.name == board.led and part_id != "led":
        cost += 30
    for ability, weight in SCARCE.items():
        if ability in pin.can and ability != wire.need and ability not in wire.prefer:
            cost += weight
    for ability in wire.prefer:
        if ability not in pin.can:
            cost += 8
    return cost


def _number(pin):
    digits = re.findall(r"\d+", pin.name)
    return (pin.name[:1].isalpha(), int(digits[0]) if digits else 0)


def plan_pins(board, part_ids, fixed=None):
    """board: Board or id. part_ids: ["led", "servo", "led"]. fixed: {"led1.signal": "9"}."""
    if isinstance(board, str):
        board = B.get(board)
    fixed = dict(fixed or {})
    counts, parts = {}, []
    for pid in part_ids:
        if pid not in PARTS:
            raise KeyError(f"Sparky doesn't know a part called '{pid}'. Try: {', '.join(PARTS)}")
        counts[pid] = counts.get(pid, 0) + 1
    seen = {}
    for pid in part_ids:
        seen[pid] = seen.get(pid, 0) + 1
        n = seen[pid]
        base = PARTS[pid]
        label = base.name if counts[pid] == 1 else f"{base.name} {n}"
        parts.append((pid, f"{base.var}{n}", label))
    plan = PinPlan(board, parts)
    used = {}                     # pin name -> (var, role)
    bus_pins = {}                 # (bus, role) -> Pin

    # I2C: every I2C part shares the board's default pair
    for pid, var, label in parts:
        for wire in PARTS[pid].wires:
            if wire.bus == "i2c":
                key = ("i2c", wire.need)
                if key not in bus_pins:
                    want = board.i2c[0] if wire.need == SDA else board.i2c[1] if board.i2c else None
                    pin = board.pin(fixed.get(f"{var}.{wire.role}", want)) if want else None
                    if pin is None:
                        plan.errors.append(f"{board.name} has no I2C pins for the {label}.")
                        continue
                    bus_pins[key] = pin
                    used[pin.name] = ("i2c", wire.role)
                plan.rows.append(Row(label, var, pid, wire.role, bus_pins[key],
                                     "shared I2C bus" if _i2c_count(parts) > 1 else "I2C"))

    # pins the person chose themselves
    pending = []
    for pid, var, label in parts:
        for wire in PARTS[pid].wires:
            if wire.bus:
                continue
            key = f"{var}.{wire.role}"
            if key in fixed:
                pin = board.pin(str(fixed[key]))
                if pin is None:
                    plan.errors.append(f"{board.name} has no pin called {fixed[key]} "
                                       f"(for the {label}).")
                    continue
                if wire.need not in pin.can:
                    plan.errors.append(f"Pin {pin.silk()} can't do {_need_words(wire.need)}, "
                                       f"which the {label} needs.")
                    continue
                if pin.name in used:
                    plan.errors.append(f"Pin {pin.silk()} is already used by "
                                       f"{_who(used[pin.name], parts)}.")
                    continue
                used[pin.name] = (var, wire.role)
                plan.rows.append(Row(label, var, pid, wire.role, pin, "you chose this pin"))
            else:
                pending.append((pid, var, label, wire))

    # the rest, hardest to place first
    order = {ADC: 0, SDA: 0, SCL: 0, PWM: 1, IRQ: 2, DIN: 3, DOUT: 3}
    pending.sort(key=lambda item: order.get(item[3].need, 4))
    for pid, var, label, wire in pending:
        options = [p for p in board.pins if wire.need in p.can and p.name not in used]
        if not options:
            plan.errors.append(f"No free pin can do {_need_words(wire.need)} for the {label}. "
                               "Take a part away, or use a bigger board.")
            continue
        options.sort(key=lambda p: (_cost(p, wire, pid, board), _number(p)))
        pin = options[0]
        used[pin.name] = (var, wire.role)
        note = PARTS[pid].power if wire is PARTS[pid].wires[0] else ""
        if _risk(pin, wire) >= 30:
            plan.warnings.append(f"{label} is on {pin.silk()}: {pin.warn}")
        plan.rows.append(Row(label, var, pid, wire.role, pin, note))

    for row in plan.rows:
        if not row.note and row.role != "signal":
            row.note = PARTS[row.part_id].power if row.role == PARTS[row.part_id].wires[0].role \
                else ""
    _safety(plan)
    plan.rows.sort(key=lambda r: [v for _, v, _ in parts].index(r.var))
    return plan


def _i2c_count(parts):
    return sum(1 for pid, _, _ in parts if any(w.bus == "i2c" for w in PARTS[pid].wires))


def _who(owner, parts):
    var, role = owner
    if var == "i2c":
        return "the I2C bus"
    for _pid, v, label in parts:
        if v == var:
            return f"the {label} ({role})"
    return var


def _need_words(need):
    return {DIN: "input", DOUT: "output", PWM: "PWM (dimming and servos)", ADC: "analog input",
            IRQ: "interrupts", SDA: "I2C data", SCL: "I2C clock", DAC: "analog output"}.get(need,
                                                                                         need)


def _safety(plan):
    board = plan.board
    seen = set()
    for pid, var, label in plan.parts:
        part = PARTS[pid]
        if part.five_volt_out and board.volts < 5 and pid not in seen:
            plan.warnings.append(f"The {part.name} sends 5 V back on its echo wire, and the "
                                 f"{board.name} is a 3.3 V board. Put a voltage divider on echo "
                                 "(1 kΩ from echo to the pin, 2 kΩ from the pin to GND).")
        if part.needs_own_power and pid not in seen:
            if pid == "motor":
                plan.warnings.append("Motors need their own batteries. Never power a motor from "
                                     "the board's pins.")
            elif pid == "servo" and sum(1 for p, _, _ in plan.parts if p == "servo") > 1:
                plan.warnings.append("More than one servo can pull too much current through USB. "
                                     "Give the servos their own 5 V supply (and join the GNDs).")
            elif pid == "neopixel":
                plan.warnings.append("8 NeoPixels at full white draw about 0.5 A. Keep the "
                                     "brightness low on USB power.")
        seen.add(pid)
    if board.family == "esp32":
        analog_on_adc2 = [r for r in plan.rows if r.pin.name in
                          ("0", "2", "4", "12", "13", "14", "15", "25", "26", "27")
                          and PARTS[r.part_id].wires[0].need == ADC]
        for row in analog_on_adc2:
            plan.warnings.append(f"{row.part} reads analog on {row.pin.silk()}, which stops "
                                 "working while Wi-Fi is on.")
    if board.family == "avr" and any(p == "servo" for p, _, _ in plan.parts):
        for row in plan.rows:
            if row.part_id == "motor" and row.role == "ena" and row.pin.name in ("9", "10"):
                plan.warnings.append(f"The Servo library turns off PWM on pins 9 and 10, so the "
                                     f"{row.part}'s speed pin ({row.pin.silk()}) won't work. "
                                     "Pick another PWM pin for it.")
    if board.family == "esp8266":
        analog = [r for r in plan.rows if r.pin.does(ADC) and PARTS[r.part_id].wires[0].need == ADC]
        if len(analog) > 1:
            plan.warnings.append("The ESP8266 has only one analog pin.")


# ---------- starter code ----------

def _apin(pin):
    return pin.code or pin.name


def arduino_code(plan):
    """A complete, compilable sketch that shows every part working."""
    board = plan.board
    esp32 = board.family.startswith("esp32")
    inc, glob, setup, loop, show = [], [], [], [], []
    for pid, var, label in plan.parts:
        p = {r.role: _apin(r.pin) for r in plan.rows if r.var == var}
        up = var.upper()
        if pid == "led":
            glob.append(f"const int {up}_PIN = {p['signal']};")
            setup.append(f"pinMode({up}_PIN, OUTPUT);")
            loop.append(f"digitalWrite({up}_PIN, (now / 500) % 2);       // {label}: blink")
        elif pid == "button":
            glob.append(f"const int {up}_PIN = {p['signal']};")
            setup.append(f"pinMode({up}_PIN, INPUT_PULLUP);")
            loop.append(f"bool {var} = digitalRead({up}_PIN) == LOW;     // {label}: pressed?")
            show.append(var)
        elif pid in ("knob", "light"):
            role = "wiper" if pid == "knob" else "signal"
            glob.append(f"const int {up}_PIN = {p[role]};")
            loop.append(f"int {var} = analogRead({up}_PIN);           // {label}")
            show.append(var)
        elif pid == "servo":
            lib = "ESP32Servo.h" if esp32 else "Servo.h"
            if f"#include <{lib}>" not in inc:
                inc.append(f"#include <{lib}>")
            glob += [f"const int {up}_PIN = {p['signal']};", f"Servo {var};"]
            setup.append(f"{var}.attach({up}_PIN);")
            loop += [f"int {var}Step = (now / 10) % 360;                // {label}: sweep",
                     f"{var}.write({var}Step < 180 ? {var}Step : 360 - {var}Step);"]
        elif pid == "buzzer":
            glob.append(f"const int {up}_PIN = {p['signal']};")
            loop += [f"if ((now / 250) % 8 == 0) tone({up}_PIN, 880);   // {label}: a short beep",
                     f"else noTone({up}_PIN);"]
        elif pid == "sonar":
            glob += [f"const int {up}_TRIG = {p['trig']};", f"const int {up}_ECHO = {p['echo']};"]
            setup += [f"pinMode({up}_TRIG, OUTPUT);", f"pinMode({up}_ECHO, INPUT);"]
            loop += [f"digitalWrite({up}_TRIG, LOW); delayMicroseconds(2);   // {label}",
                     f"digitalWrite({up}_TRIG, HIGH); delayMicroseconds(10);",
                     f"digitalWrite({up}_TRIG, LOW);",
                     f"long {var}Us = pulseIn({up}_ECHO, HIGH, 30000UL);",
                     f"int {var}Cm = {var}Us / 58;                       // 0 means nothing in range"]
            show.append(f"{var}Cm")
        elif pid == "dht11":
            if "#include <DHT.h>" not in inc:
                inc.append("#include <DHT.h>")
            glob += [f"DHT {var}({p['data']}, DHT11);", f"float {var}Temp = 0, {var}Hum = 0;"]
            setup.append(f"{var}.begin();")
            loop += [f"if (now % 2000 < 20) {{                     // {label}: every 2 s",
                     f"  float t = {var}.readTemperature(), h = {var}.readHumidity();",
                     f"  if (!isnan(t)) {{ {var}Temp = t; {var}Hum = h; }}",
                     "}"]
            show += [f"{var}Temp", f"{var}Hum"]
        elif pid == "oled":
            for line in ("#include <Wire.h>", "#include <Adafruit_GFX.h>",
                         "#include <Adafruit_SSD1306.h>"):
                if line not in inc:
                    inc.append(line)
            glob.append(f"Adafruit_SSD1306 {var}(128, 64, &Wire, -1);")
            setup_lines = []
            if esp32 or board.family == "esp8266":
                setup_lines.append(f"Wire.begin({p['sda']}, {p['scl']});")
            elif board.family.startswith("rp2"):
                setup_lines += [f"Wire.setSDA({p['sda']});", f"Wire.setSCL({p['scl']});",
                                "Wire.begin();"]
            setup_lines.append(f"if (!{var}.begin(SSD1306_SWITCHCAPVCC, 0x3C)) "
                               f"Serial.println(\"{label}: not found at 0x3C\");")
            setup += setup_lines
            loop += [f"if (now % 500 < 20) {{                      // {label}: show the time",
                     f"  {var}.clearDisplay(); {var}.setTextSize(2); "
                     f"{var}.setTextColor(SSD1306_WHITE);",
                     f"  {var}.setCursor(0, 20); {var}.print(now / 1000); {var}.print(\" s\");",
                     f"  {var}.display();", "}"]
        elif pid == "neopixel":
            if "#include <Adafruit_NeoPixel.h>" not in inc:
                inc.append("#include <Adafruit_NeoPixel.h>")
            glob.append(f"Adafruit_NeoPixel {var}(8, {p['data']}, NEO_GRB + NEO_KHZ800);")
            setup += [f"{var}.begin();", f"{var}.setBrightness(30);"]
            loop += [f"for (int i = 0; i < 8; i++)                     // {label}: rainbow",
                     f"  {var}.setPixelColor(i, {var}.ColorHSV((now * 20 + i * 8192) & 0xFFFF));",
                     f"{var}.show();"]
        elif pid == "motor":
            glob += [f"const int {up}_EN = {p['ena']};", f"const int {up}_IN1 = {p['in1']};",
                     f"const int {up}_IN2 = {p['in2']};"]
            setup += [f"pinMode({up}_IN1, OUTPUT);", f"pinMode({up}_IN2, OUTPUT);",
                      f"pinMode({up}_EN, OUTPUT);"]
            loop += [f"bool {var}Forward = (now / 3000) % 2 == 0;     // {label}: 3 s each way",
                     f"digitalWrite({up}_IN1, {var}Forward);",
                     f"digitalWrite({up}_IN2, !{var}Forward);",
                     f"analogWrite({up}_EN, 150);                    // speed, 0 to 255"]
        elif pid == "relay":
            glob.append(f"const int {up}_PIN = {p['signal']};")
            setup.append(f"pinMode({up}_PIN, OUTPUT);")
            loop.append(f"digitalWrite({up}_PIN, (now / 2000) % 2);    // {label}: click every 2 s")
    out = [f"// Made by Sparky's pin planner for {board.name}.",
           "// Every part does something small so you can check the wiring.", ""]
    out += inc + ([""] if inc else []) + glob + ["", "void setup() {", "  Serial.begin(115200);"]
    out += ["  " + s for s in setup] + ["}", "", "void loop() {", "  unsigned long now = millis();"]
    out += ["  " + s for s in loop]
    if show:
        out += ["", "  static unsigned long lastPrint = 0;",
                "  if (now - lastPrint >= 250) {                 // for the Serial Plotter",
                "    lastPrint = now;"]
        for i, name in enumerate(show):
            end = "println" if i == len(show) - 1 else "print"
            out.append(f'    Serial.print("{name}:"); Serial.{end}({name});' if end == "println"
                       else f'    Serial.print("{name}:"); Serial.print({name}); Serial.print(" ");')
        out.append("  }")
    out += ["  delay(5);", "}", ""]
    return "\n".join(out)


def _mpin(pin):
    return repr(pin.mp) if isinstance(pin.mp, str) else str(pin.mp)


def micropython_code(plan):
    """A main.py that does the same, or None when the board can't run MicroPython."""
    board = plan.board
    if B.MICROPYTHON not in board.methods:
        return None
    if any(r.pin.mp is None for r in plan.rows):
        return None
    head = ["# Made by Sparky's pin planner for " + board.name + ".",
            "# Save it on the board as main.py (Flash Station does that for you).",
            "from machine import Pin, PWM, ADC", "import time", ""]
    imports, setup, loop, show, notes = [], [], [], [], []
    for pid, var, label in plan.parts:
        p = {r.role: r.pin for r in plan.rows if r.var == var}
        if PARTS[pid].mp_note:
            notes.append("# " + PARTS[pid].mp_note)
        if pid == "led":
            setup.append(f"{var} = Pin({_mpin(p['signal'])}, Pin.OUT)   # {label}")
            loop.append(f"    {var}.value((now // 500) % 2)")
        elif pid == "button":
            setup.append(f"{var} = Pin({_mpin(p['signal'])}, Pin.IN, Pin.PULL_UP)   # {label}")
            loop.append(f"    {var}_pressed = {var}.value() == 0")
            show.append(f"{var}_pressed")
        elif pid in ("knob", "light"):
            role = "wiper" if pid == "knob" else "signal"
            if board.family == "esp8266":
                setup.append(f"{var} = ADC(0)   # {label}")
            else:
                setup.append(f"{var} = ADC(Pin({_mpin(p[role])}))   # {label}")
            loop.append(f"    {var}_value = {var}.read_u16()")
            show.append(f"{var}_value")
        elif pid == "servo":
            setup += [f"{var} = PWM(Pin({_mpin(p['signal'])}))   # {label}", f"{var}.freq(50)"]
            loop += ["    step = (now // 10) % 360",
                     "    angle = step if step < 180 else 360 - step",
                     f"    {var}.duty_u16(int((0.5 + angle / 180 * 2.0) / 20 * 65535))"]
        elif pid == "buzzer":
            setup += [f"{var} = PWM(Pin({_mpin(p['signal'])}))   # {label}", f"{var}.freq(880)"]
            loop.append(f"    {var}.duty_u16(32768 if (now // 250) % 8 == 0 else 0)")
        elif pid == "sonar":
            if "from machine import time_pulse_us" not in imports:
                imports.append("from machine import time_pulse_us")
            setup += [f"{var}_trig = Pin({_mpin(p['trig'])}, Pin.OUT)   # {label}",
                      f"{var}_echo = Pin({_mpin(p['echo'])}, Pin.IN)"]
            loop += [f"    {var}_trig.value(0); time.sleep_us(2)",
                     f"    {var}_trig.value(1); time.sleep_us(10); {var}_trig.value(0)",
                     f"    us = time_pulse_us({var}_echo, 1, 30000)",
                     f"    {var}_cm = us // 58 if us > 0 else 0"]
            show.append(f"{var}_cm")
        elif pid == "dht11":
            if "import dht" not in imports:
                imports.append("import dht")
            setup += [f"{var} = dht.DHT11(Pin({_mpin(p['data'])}))   # {label}",
                      f"{var}_temp = {var}_hum = 0"]
            loop += ["    if now % 2000 < 50:",
                     "        try:",
                     f"            {var}.measure()",
                     f"            {var}_temp, {var}_hum = {var}.temperature(), {var}.humidity()",
                     "        except OSError:",
                     "            pass   # the sensor missed a reading; the next one usually works"]
            show += [f"{var}_temp", f"{var}_hum"]
        elif pid == "oled":
            if "from machine import SoftI2C" not in imports:
                imports += ["from machine import SoftI2C", "import ssd1306"]
            setup += [f"{var}_bus = SoftI2C(sda=Pin({_mpin(p['sda'])}), scl=Pin({_mpin(p['scl'])}))",
                      f"{var} = ssd1306.SSD1306_I2C(128, 64, {var}_bus)   # {label}"]
            loop += ["    if now % 500 < 50:",
                     f"        {var}.fill(0)",
                     f"        {var}.text(str(now // 1000) + ' s', 0, 28)",
                     f"        {var}.show()"]
        elif pid == "neopixel":
            if "import neopixel" not in imports:
                imports.append("import neopixel")
            setup.append(f"{var} = neopixel.NeoPixel(Pin({_mpin(p['data'])}), 8)   # {label}")
            loop += ["    for i in range(8):",
                     "        hue = ((now // 20) + i * 32) % 256",
                     f"        {var}[i] = (hue // 8, (255 - hue) // 8, 8)",
                     f"    {var}.write()"]
        elif pid == "motor":
            setup += [f"{var}_en = PWM(Pin({_mpin(p['ena'])}))   # {label}", f"{var}_en.freq(1000)",
                      f"{var}_in1 = Pin({_mpin(p['in1'])}, Pin.OUT)",
                      f"{var}_in2 = Pin({_mpin(p['in2'])}, Pin.OUT)"]
            loop += ["    forward = (now // 3000) % 2 == 0",
                     f"    {var}_in1.value(forward); {var}_in2.value(not forward)",
                     f"    {var}_en.duty_u16(38000)   # speed, 0 to 65535"]
        elif pid == "relay":
            setup.append(f"{var} = Pin({_mpin(p['signal'])}, Pin.OUT)   # {label}")
            loop.append(f"    {var}.value((now // 2000) % 2)")
    out = head + imports + ([""] if imports else []) + notes + ([""] if notes else [])
    out += setup + ["", "last_print = 0", "while True:", "    now = time.ticks_ms()"]
    out += loop or ["    pass"]
    if show:
        out += ["    if time.ticks_diff(now, last_print) >= 250:",
                "        last_print = now",
                "        print(" + ", ".join(f"'{s}:' + str({s})" for s in show) + ")"]
    out += ["    time.sleep_ms(5)", ""]
    return "\n".join(out)
