# Board simulator: runs a build's MicroPython main.py against a pretend board,
# so you can try the build before you own a single part. The code really runs
# (it's Python), but `machine`, `time`, `dht`, `neopixel` and `ssd1306` are
# fakes that know which part sits on which pin. LEDs light, the servo turns,
# the buzzer beeps, the OLED shows text, and the knob, light sensor, button,
# distance sensor and thermometer are sliders you move yourself.
#
# Time is pretend too: sleep_ms(5) moves a pretend clock 5 ms on. In the app
# the pretend clock keeps pace with the real one; in tests it runs flat out.

import builtins
import math
import random
import sys
import threading
import time as _real_time
import traceback
from dataclasses import dataclass, field

from . import boards as B
from .pins import micropython_code, plan_pins

STAND_IN = "pico"          # boards that can't run MicroPython are tried as a Pico
OLED_ADDRESS = 0x3C
MAX_PRINTED = 400
LINE_CHECK = 2000          # look at the stop button every this many lines of code


class Stopped(BaseException):
    """Raised inside the running code to stop it. BaseException, so a kid's
    `except Exception:` can't swallow the Stop button."""


class SimError(RuntimeError):
    pass


class NeverWaits(BaseException):
    """A loop with no sleep in it, when there's no real clock to stop it.
    BaseException for the same reason as Stopped."""


NEVER_WAITS = ("Your loop never waits, so the pretend board never gets a turn. "
               "Add time.sleep_ms(10) inside it.")


# What each input part starts at, and its range (low, high, step).
INPUTS = {
    "button": ("pressed", False, None),
    "knob": ("value", 32768, (0, 65535, 1)),
    "light": ("value", 40000, (0, 65535, 1)),
    "sonar": ("cm", 60, (2, 400, 1)),
    "dht11": ("temp", 24, (-10, 50, 1)),
}
DHT_HUMIDITY = ("humidity", 55, (5, 95, 1))


@dataclass
class Snapshot:
    ms: int = 0
    running: bool = False
    error: str = ""
    finished: bool = False
    parts: dict = field(default_factory=dict)   # var -> {"kind": part id, ...}
    printed: list = field(default_factory=list)
    total_printed: int = 0                      # lines ever printed (printed keeps the last few)


def sim_code(plan):
    """(code, plan it runs on, note). A board without MicroPython is tried as a
    Pico with the same parts: they act the same, only the pin numbers differ."""
    if not plan.ok:
        raise SimError("Fix the STOP notes in Wiring first, then try it here.")
    if not plan.parts:
        raise SimError("Add a part in Wiring to try it here.")
    code = micropython_code(plan)
    if code is not None:
        return code, plan, ""
    stand_in = plan_pins(STAND_IN, [pid for pid, _v, _l in plan.parts])
    code = micropython_code(stand_in) if stand_in.ok else None
    if code is None:
        raise SimError("The simulator can't run this build yet: it doesn't fit on a "
                       f"{B.get(STAND_IN).name}, the board it pretends with.")
    note = (f"The {plan.board.name} runs Arduino code, so the simulator plays the same "
            f"build as MicroPython on a {B.get(STAND_IN).name}. The parts act the same; "
            "the pin numbers are the Pico's.")
    return code, stand_in, note


def servo_angle(duty_u16):
    """Angle 0 to 180 from a 50 Hz servo pulse (0.5 ms to 2.5 ms)."""
    pulse_ms = duty_u16 / 65535 * 20
    return max(0, min(180, round((pulse_ms - 0.5) / 2.0 * 180)))


def _friendly(err, code):
    """'Line 12: NameError: name 'lde' is not defined' and the line itself."""
    line = None
    for frame in traceback.extract_tb(err.__traceback__):
        if frame.filename == "main.py":
            line = frame.lineno
    words = f"{type(err).__name__}: {err}"
    if line is None:
        if isinstance(err, SyntaxError) and err.lineno:
            line = err.lineno
        else:
            return words
    text = code.splitlines()[line - 1].strip() if 0 < line <= len(code.splitlines()) else ""
    return f"Line {line}: {words}" + (f"\n    {text}" if text else "")


class Simulator:
    def __init__(self, plan, code=None, speed=1.0, clock=_real_time.monotonic,
                 sleep=_real_time.sleep):
        made, run_plan, note = sim_code(plan)
        self.plan, self.code, self.note = run_plan, code if code is not None else made, note
        self.speed = speed               # 1.0 real time, 0 as fast as possible
        self._clock, self._sleep = clock, sleep
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._go = threading.Event()
        self._go.set()
        self._thread = None
        self.owner = {}                  # MicroPython pin id -> (var, part id, role)
        for row in run_plan.rows:
            self.owner.setdefault(row.pin.mp, (row.var, row.part_id, row.role))
        self.inputs = {}
        for pid, var, _label in run_plan.parts:
            if pid in INPUTS:
                name, value, _rng = INPUTS[pid]
                self.inputs[var] = {name: value}
                if pid == "dht11":
                    self.inputs[var][DHT_HUMIDITY[0]] = DHT_HUMIDITY[1]
        self._reset_state()

    # ------------------------------------------------------------- state
    def _reset_state(self):
        self.ms = 0.0
        self.pins = {}                   # pin id -> {"value": 0/1, "freq": n, "duty": n, "pwm": bool}
        self.pixels = {}                 # var -> [(r, g, b)]
        self.screens = {}                # var -> [(x, y, text)]
        self.printed = []
        self.total_printed = 0
        self.error = ""
        self.finished = False
        self.timers = []
        self._lines = 0
        self._real_start = None
        self._partial = ""

    def set_input(self, var, name, value):
        with self._lock:
            if var not in self.inputs or name not in self.inputs[var]:
                raise KeyError(f"No input called {var}.{name}")
            self.inputs[var][name] = value

    def _input(self, var, name):
        with self._lock:
            return self.inputs[var][name]

    def _pin(self, pid):
        return self.pins.setdefault(pid, {"value": 0, "freq": 0, "duty": 0, "pwm": False})

    # ------------------------------------------------------------- the clock
    def advance(self, ms):
        if self._stop.is_set():
            raise Stopped()
        if not self._go.is_set():
            while not self._go.wait(0.05):
                if self._stop.is_set():
                    raise Stopped()
            self._real_start = None      # don't race to catch up after a pause
        with self._lock:
            self.ms += max(0.0, ms)
            due = [t for t in self.timers if t["next"] <= self.ms]
        for timer in due:
            timer["next"] = self.ms + timer["period"] if timer["periodic"] else math.inf
            timer["callback"](timer["obj"])
        if self.max_ms is not None and self.ms >= self.max_ms:
            raise Stopped()
        if self.speed > 0:
            now = self._clock()
            if self._real_start is None:
                self._real_start = (now, self.ms)
            start_real, start_ms = self._real_start
            ahead = (self.ms - start_ms) / 1000 / self.speed - (now - start_real)
            while ahead > 0:
                if self._stop.is_set():
                    raise Stopped()
                self._sleep(min(ahead, 0.05))
                ahead -= min(ahead, 0.05)

    def _trace(self, frame, event, arg):
        if event == "line":
            self._lines += 1
            if self._lines % LINE_CHECK == 0:
                if self._stop.is_set():
                    raise Stopped()
                if self.speed == 0 and self._lines > self.max_lines:
                    raise NeverWaits()
        return self._trace

    # ------------------------------------------------------------- running
    max_ms = None
    max_lines = 5_000_000

    def run_for(self, ms):
        """Run the code for `ms` pretend milliseconds right here (tests, CLI)."""
        self._reset_state()
        self._stop.clear()
        self.max_ms = ms
        self._run()
        return self.snapshot()

    def start(self):
        self.stop()
        self._reset_state()
        self._stop.clear()
        self._go.set()
        self.max_ms = None
        self._thread = threading.Thread(target=self._run, name="sparky-sim", daemon=True)
        self._thread.start()

    def pause(self, paused=True):
        (self._go.clear if paused else self._go.set)()

    @property
    def paused(self):
        return not self._go.is_set()

    def stop(self, wait=2.0):
        self._stop.set()
        self._go.set()
        if self._thread is not None:
            self._thread.join(wait)
            self._thread = None

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def _run(self):
        modules = self._modules()
        real_import = builtins.__import__

        def sim_import(name, globals=None, locals=None, fromlist=(), level=0):
            top = name.split(".")[0]
            if top in modules:
                return modules[top]
            if top in ALLOWED:
                return real_import(name, globals, locals, fromlist, level)
            raise ImportError(f"The simulator doesn't have a '{name}' module yet.")

        def sim_print(*args, sep=" ", end="\n", **_):
            self._printed(sep.join(str(a) for a in args) + end)

        safe = {k: getattr(builtins, k) for k in dir(builtins) if not k.startswith("_")}
        for k in ("open", "input", "exec", "eval", "compile", "breakpoint", "exit", "quit",
                  "help", "memoryview"):
            safe.pop(k, None)
        safe.update(__import__=sim_import, print=sim_print, __build_class__=builtins.__build_class__)
        scope = {"__builtins__": safe, "__name__": "__main__"}
        try:
            program = compile(self.code, "main.py", "exec")
            sys.settrace(self._trace)
            try:
                exec(program, scope)
            finally:
                sys.settrace(None)
            with self._lock:
                self.finished = True
        except Stopped:
            pass
        except NeverWaits:
            with self._lock:
                self.error = NEVER_WAITS
        except SimError as err:
            with self._lock:
                self.error = str(err)
        except Exception as err:      # the kid's code failed: show it like a board would
            with self._lock:
                self.error = _friendly(err, self.code)

    def _printed(self, text):
        with self._lock:
            text = self._partial + text
            lines = text.split("\n")
            self._partial = lines.pop()
            self.printed += lines
            self.total_printed += len(lines)
            del self.printed[:-MAX_PRINTED]

    # ------------------------------------------------------------- what the UI sees
    def snapshot(self):
        with self._lock:
            parts = {}
            for pid, var, label in self.plan.parts:
                parts[var] = self._part_state(pid, var, label)
            return Snapshot(int(self.ms), self.running, self.error, self.finished, parts,
                            list(self.printed), self.total_printed)

    def _pins_of(self, var):
        return {row.role: self.pins.get(row.pin.mp) for row in self.plan.rows if row.var == var}

    def _part_state(self, pid, var, label):
        pins = self._pins_of(var)
        state = {"kind": pid, "label": label}
        state.update(self.inputs.get(var, {}))
        first = next(iter(pins.values()), None) or {}
        if pid in ("led", "relay"):
            if first.get("pwm"):
                level = first["duty"] / 65535 if first.get("freq") else 0.0
            else:
                level = float(bool(first.get("value")))
            state["level" if pid == "led" else "on"] = round(level, 3) if pid == "led" \
                else level > 0
        elif pid == "servo":
            state["angle"] = servo_angle(first["duty"]) if first.get("duty") else None
        elif pid == "buzzer":
            on = bool(first.get("duty")) and bool(first.get("freq"))
            state["on"], state["freq"] = on, first.get("freq", 0) if on else 0
        elif pid == "neopixel":
            state["colors"] = list(self.pixels.get(var, []))
        elif pid == "oled":
            state["texts"] = list(self.screens.get(var, []))
        elif pid == "motor":
            en, a, b = pins.get("ena") or {}, pins.get("in1") or {}, pins.get("in2") or {}
            speed = en.get("duty", 0) / 65535 if en.get("pwm") else float(bool(en.get("value")))
            fwd, back = bool(a.get("value")), bool(b.get("value"))
            state["direction"] = "forward" if fwd and not back else "back" if back and not fwd \
                else "stopped"
            state["speed"] = round(speed if state["direction"] != "stopped" else 0.0, 3)
        return state

    # ------------------------------------------------------------- the fake modules
    def _modules(self):
        sim = self

        class Pin:
            IN, OUT, OPEN_DRAIN = 0, 1, 2
            PULL_UP, PULL_DOWN = 1, 2
            IRQ_RISING, IRQ_FALLING = 1, 2

            def __init__(self, pid, mode=-1, pull=-1, value=None):
                self.id, self.mode, self.pull = pid, mode, pull
                with sim._lock:
                    sim._pin(pid)
                if value is not None:
                    self.value(value)

            def init(self, mode=-1, pull=-1, value=None):
                self.mode, self.pull = mode, pull
                if value is not None:
                    self.value(value)

            def value(self, v=None):
                if v is None:
                    return sim._read(self.id)
                with sim._lock:
                    state = sim._pin(self.id)
                    state["value"], state["pwm"] = 1 if v else 0, False
                return None

            __call__ = value

            def on(self):
                self.value(1)

            def off(self):
                self.value(0)

            def toggle(self):
                self.value(not sim._pin(self.id)["value"])

            def irq(self, handler=None, trigger=3):
                return None

            def __repr__(self):
                return f"Pin({self.id!r})"

        def _pid(pin):
            return pin.id if isinstance(pin, Pin) else pin

        class PWM:
            def __init__(self, pin, freq=None, duty_u16=None, **_):
                self.id = _pid(pin)
                with sim._lock:
                    sim._pin(self.id)["pwm"] = True
                if freq is not None:
                    self.freq(freq)
                if duty_u16 is not None:
                    self.duty_u16(duty_u16)

            def freq(self, f=None):
                if f is None:
                    return sim._pin(self.id)["freq"]
                with sim._lock:
                    sim._pin(self.id).update(freq=int(f), pwm=True)

            def duty_u16(self, d=None):
                if d is None:
                    return sim._pin(self.id)["duty"]
                with sim._lock:
                    sim._pin(self.id).update(duty=max(0, min(65535, int(d))), pwm=True)

            def duty(self, d=None):          # ESP boards: 0 to 1023
                if d is None:
                    return self.duty_u16() >> 6
                self.duty_u16(int(d) * 64)

            def duty_ns(self, ns=None):
                freq = sim._pin(self.id)["freq"] or 50
                if ns is None:
                    return int(self.duty_u16() / 65535 * 1e9 / freq)
                self.duty_u16(int(ns * freq / 1e9 * 65535))

            def deinit(self):
                with sim._lock:
                    sim._pin(self.id).update(duty=0, pwm=False)

        class ADC:
            ATTN_0DB, ATTN_2_5DB, ATTN_6DB, ATTN_11DB = 0, 1, 2, 3
            WIDTH_9BIT, WIDTH_10BIT, WIDTH_11BIT, WIDTH_12BIT = 0, 1, 2, 3

            def __init__(self, pin, atten=None):
                self.id = _pid(pin)

            def read_u16(self):
                return sim._analog(self.id)

            def read(self):
                return sim._analog(self.id) >> 4

            def atten(self, _a):
                pass

            def width(self, _w):
                pass

        def time_pulse_us(pin, level, timeout_us=1_000_000):
            var, pid, role = sim.owner.get(_pid(pin), (None, None, None))
            if pid == "sonar" and role == "echo" and level == 1:
                cm = sim._input(var, "cm")
                if cm > 400:
                    sim.advance(timeout_us / 1000)
                    return -2
                us = int(cm * 58)
                sim.advance(us / 1000)
                return us
            sim.advance(timeout_us / 1000)
            return -2

        class I2C:
            def __init__(self, *args, **kwargs):
                pass

            def scan(self):
                return [OLED_ADDRESS] if any(p == "oled" for p, _v, _l in sim.plan.parts) else []

        class Timer:
            ONE_SHOT, PERIODIC = 0, 1

            def __init__(self, *args, **kwargs):
                self.entry = None
                if "callback" in kwargs:
                    self.init(**kwargs)

            def init(self, mode=1, period=1000, freq=None, callback=None):
                self.deinit()
                if freq:
                    period = 1000 / freq
                self.entry = {"next": sim.ms + period, "period": period, "periodic": mode == 1,
                              "callback": callback or (lambda _t: None), "obj": self}
                with sim._lock:
                    sim.timers.append(self.entry)

            def deinit(self):
                with sim._lock:
                    if self.entry in sim.timers:
                        sim.timers.remove(self.entry)

        def _reset():
            raise Stopped()

        machine = _module("machine", Pin=Pin, PWM=PWM, ADC=ADC, time_pulse_us=time_pulse_us,
                          I2C=I2C, SoftI2C=I2C, Timer=Timer, reset=_reset, soft_reset=_reset,
                          freq=lambda *_: 125_000_000, unique_id=lambda: b"\xe6\x61\x38\x10\x43\x2b\x54\x2f",
                          idle=lambda: sim.advance(1), lightsleep=lambda ms=0: sim.advance(ms),
                          deepsleep=lambda ms=0: _reset())

        start_epoch = _real_time.time()
        utime = _module(
            "time",
            ticks_ms=lambda: int(sim.ms), ticks_us=lambda: int(sim.ms * 1000),
            ticks_cpu=lambda: int(sim.ms * 1000), ticks_diff=lambda a, b: a - b,
            ticks_add=lambda a, b: a + b, sleep=lambda s: sim.advance(s * 1000),
            sleep_ms=lambda ms: sim.advance(ms), sleep_us=lambda us: sim.advance(us / 1000),
            time=lambda: int(start_epoch + sim.ms / 1000),
            time_ns=lambda: int((start_epoch + sim.ms / 1000) * 1e9),
            localtime=lambda secs=None: _real_time.localtime(
                start_epoch + sim.ms / 1000 if secs is None else secs)[:8],
        )

        class DHT11:
            def __init__(self, pin):
                self.var = sim.owner.get(_pid(pin), (None,))[0]
                self.t = self.h = None

            def measure(self):
                sim.advance(20)
                if self.var is None or self.var not in sim.inputs:
                    raise OSError(110)      # ETIMEDOUT, like a sensor that isn't there
                self.t = sim._input(self.var, "temp")
                self.h = sim._input(self.var, "humidity")

            def temperature(self):
                return self.t

            def humidity(self):
                return self.h

        class NeoPixel:
            def __init__(self, pin, n, bpp=3, timing=1):
                self.var = sim.owner.get(_pid(pin), (None,))[0]
                self.n, self.buf = n, [(0, 0, 0)] * n

            def __len__(self):
                return self.n

            def __setitem__(self, i, color):
                self.buf[i] = tuple(int(c) & 255 for c in color[:3])

            def __getitem__(self, i):
                return self.buf[i]

            def fill(self, color):
                self.buf = [tuple(int(c) & 255 for c in color[:3])] * self.n

            def write(self):
                if self.var is not None:
                    with sim._lock:
                        sim.pixels[self.var] = list(self.buf)

        oled_vars = [v for p, v, _l in sim.plan.parts if p == "oled"]

        class SSD1306_I2C:
            def __init__(self, width, height, i2c, addr=OLED_ADDRESS, external_vcc=False):
                self.width, self.height = width, height
                self.var = oled_vars[0] if oled_vars else None
                self.drawn = []

            def fill(self, c):
                self.drawn = [] if not c else [("fill", 0, 0, "")]

            def text(self, s, x, y, c=1):
                self.drawn.append(("text", int(x), int(y), str(s)))

            def show(self):
                if self.var is not None:
                    with sim._lock:
                        sim.screens[self.var] = [(x, y, s) for kind, x, y, s in self.drawn
                                                 if kind == "text"]

            def _nothing(self, *a, **k):
                return None

            pixel = hline = vline = line = rect = fill_rect = scroll = _nothing
            contrast = invert = poweron = poweroff = rotate = _nothing

        gc_module = _module("gc", collect=lambda: None, mem_free=lambda: 182_016,
                            mem_alloc=lambda: 10_240, enable=lambda: None, disable=lambda: None)
        micropython = _module("micropython", const=lambda x: x, opt_level=lambda *a: 0,
                              mem_info=lambda *a: None)
        return {
            "machine": machine, "time": utime, "utime": utime,
            "dht": _module("dht", DHT11=DHT11, DHT22=DHT11),
            "neopixel": _module("neopixel", NeoPixel=NeoPixel),
            "ssd1306": _module("ssd1306", SSD1306_I2C=SSD1306_I2C),
            "gc": gc_module, "micropython": micropython,
            "urandom": random, "umath": math,
        }

    def _read(self, pid):
        var, part, role = self.owner.get(pid, (None, None, None))
        if part == "button":
            return 0 if self._input(var, "pressed") else 1    # pull-up: pressed reads 0
        if part == "sonar" and role == "echo":
            return 0
        with self._lock:
            return self._pin(pid)["value"]

    def _analog(self, pid):
        var, part, _role = self.owner.get(pid, (None, None, None))
        if part is None and pid == 0:                         # ESP8266's one ADC(0)
            var, part = next(((v, p) for p, v, _l in self.plan.parts if p in ("knob", "light")),
                             (None, None))
        if part in ("knob", "light"):
            return int(self._input(var, "value"))
        return 0


ALLOWED = {"math", "random", "struct", "json", "collections", "array", "re", "binascii",
           "ubinascii", "ujson", "ustruct", "ucollections", "uarray", "ure", "sys"}


def _module(name, **things):
    mod = type(sys)(name)
    mod.__dict__.update(things)
    return mod


def describe(snapshot):
    """One line per part, for the CLI and for tests."""
    lines = []
    for var, s in snapshot.parts.items():
        kind = s["kind"]
        if kind == "led":
            words = "on" if s["level"] >= 0.99 else "off" if s["level"] == 0 else \
                f"{round(s['level'] * 100)}% bright"
        elif kind == "relay":
            words = "clicked on" if s["on"] else "off"
        elif kind == "servo":
            words = "not moved yet" if s["angle"] is None else f"at {s['angle']}°"
        elif kind == "buzzer":
            words = f"beeping at {s['freq']} Hz" if s["on"] else "quiet"
        elif kind == "neopixel":
            lit = sum(1 for c in s["colors"] if any(c))
            words = f"{lit} of {len(s['colors'])} lit" if s["colors"] else "dark"
        elif kind == "oled":
            words = " / ".join(t for _x, _y, t in s["texts"]) or "blank"
            words = f"shows “{words}”" if s["texts"] else words
        elif kind == "motor":
            words = s["direction"] + ("" if s["direction"] == "stopped"
                                      else f" at {round(s['speed'] * 100)}%")
        elif kind == "button":
            words = "pressed" if s["pressed"] else "not pressed"
        elif kind in ("knob", "light"):
            words = f"reads {s['value']}"
        elif kind == "sonar":
            words = f"sees something {s['cm']} cm away"
        elif kind == "dht11":
            words = f"{s['temp']} °C, {s['humidity']}% humid"
        else:
            words = ""
        lines.append(f"{s['label']}: {words}")
    return lines
