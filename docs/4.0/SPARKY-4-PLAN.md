# Sparky 4.0 plan: idea to a blinking board, in one app

Built fresh on top of Sparky 3.0 (`main`, tag `v3.0.0`). Nothing from older 4.0 experiments is used.

## The one-line pitch

Sparky 3.0 can write and compile code. Sparky 4.0 takes a kid (or a maker) from **"I want a light that turns on when it's dark"** all the way to **a real board running it**, without leaving the app:

```
Idea  ->  Pin plan  ->  Code  ->  Flash  ->  Watch it run
(parts)   (wiring)     (starter)  (any board) (serial monitor / plotter)
```

## Why this order

3.0's biggest gap is the last step. It hands everything to `arduino-cli compile --upload`, so only boards with an installed Arduino core work, uploads were never tested on real hardware, and the most popular cheap boards (Raspberry Pi Pico, ESP32 running MicroPython) can't be flashed at all. Fixing flashing first makes every other 4.0 feature actually reach a board. The pin plan comes next because wrong wiring is the number one reason a first project "doesn't work".

## Pillars

### 1. Flash engine (`sparky/hw/`, no Qt)

One engine, many boards, every step explained in plain words before it runs.

| Board family | Ways to flash | How |
|---|---|---|
| Arduino AVR (Uno, Nano, Mega, Leonardo) | Arduino sketch | `arduino-cli upload` (compiles first), Leonardo gets the 1200-baud reset |
| Arduino Uno R4 | Arduino sketch | `arduino-cli upload` |
| Raspberry Pi Pico / Pico W / Pico 2 | UF2 file, MicroPython script, Arduino sketch | copy the `.uf2` onto the `RPI-RP2` / `RP2350` drive and check it vanished; scripts go over the MicroPython REPL; Arduino via arduino-pico |
| ESP32 / S3 / C3, ESP8266 | firmware `.bin`, MicroPython script, Arduino sketch | `esptool write_flash` at the right offset for the chip; scripts over the REPL; Arduino via arduino-esp32 |

Over-engineered on purpose, where it protects the board:

- **Board detection** by USB vendor and product ID, plus UF2 drives found by their `INFO_UF2.TXT`. Clone chips (CH340, CP2102, CH9102) are flagged as "could be several boards".
- **Firmware inspection** before anything is written: real UF2 block parsing (magic numbers, family ID, address range), Intel HEX checksums and size, ESP image magic byte, ELF refused with a helpful note.
- **Safety gates**: too big for the board, UF2 for the wrong chip family (RP2040 file on a Pico 2), ESP32 image at the wrong offset, `.hex` sent to a Pico. Errors stop the plan; warnings ask first.
- **A plan before the flash**: every flash is a list of steps (reset, wait for the drive, copy, verify) the app shows first and a dry run can print.
- **Our own MicroPython raw-REPL uploader** (no extra tool needed): interrupt, raw mode, write in chunks, verify size, soft reset.
- **UF2 builder**: wrap any raw `.bin` as UF2 for a chosen family.
- **Friendly errors**: busy port, no permission (Linux `dialout`), board not answering, missing tools, each with one fix.

### 2. Pin planner (`sparky/hw/pins.py`)

Pick a board, tick the parts (LED, button, knob, servo, buzzer, ultrasonic, DHT11, OLED, NeoPixel, motor driver, relay, light sensor), get:

- a pin for every wire, chosen so scarce pins (analog, PWM, I2C) stay free and risky pins are avoided: ESP32 flash pins 6 to 11 are never used, strapping pins only as a last resort with a warning, input-only pins only for inputs, ADC2 flagged when Wi-Fi is on, Uno pins 0 and 1 kept for USB serial;
- warnings that save boards: 5 V sensors on 3.3 V boards, servos and motors needing their own power;
- a wiring table and starter code for **Arduino** and **MicroPython**, with the libraries to install.

### 3. Flash Station and Pin Planner windows (`sparky/ide/`)

Native PyQt6, same tokens as 3.0. Flash Station: live device list (refreshes every 1.5 s), file or current program, the plan in words, one big Flash button, live log, a fix for every known failure. Pin Planner: board, parts, the wiring table, "Open the starter code" into a new tab.

### 4. Command line

`python -m sparky flash ...` and `python -m sparky pins ...` so everything is scriptable and testable without a screen.

## Design rules for 4.0 screens

Calm and plain, built from 3.0's tokens (no new hard-coded colors). One primary action per window. Under 0.4 s to react to every click (detection and flashing run off the UI thread). Errors say what happened and the one thing to do next. No hand-drawn icons: reuse 3.0's icon set. Big hit areas, fewer choices: the board picker shows detected boards first.

## Later in 4.x (not in this branch)

- Sparky words straight to MicroPython, so a Sparky program can run on a Pico with no Arduino core.
- Firmware downloader for official MicroPython builds with SHA-256 checks.
- Live pin view while the board runs (read pins over the REPL).
- Simulating Arduino sketches, not only MicroPython.
- Accent color: 4.0 keeps 3.0's coral accent (Mohith's call, Dec 12).

## Done means

Every engine piece has tests that run without hardware (fake drives, fake serial, fake tools). Real-board checks stay on the checklist until someone plugs a board in: this branch does not claim hardware testing it hasn't had.

## What's in this first build

- `sparky/hw/`: the flash engine. `boards.py` (13 boards, their pins and USB ids),
  `firmware.py` (what a file is), `uf2.py`, `plan.py` (every step in plain words,
  and every reason to stop, before anything touches a board), `run.py`,
  `repl.py` (MicroPython file upload), `detect.py`, `pins.py`, `cli.py`.
- **Run → Flash Station…** (Ctrl/Cmd+Shift+U) and **Run → Pin Planner…** in the IDE.
- From a terminal: `python3 -m sparky boards`, `devices`, `flash FILE --board pico --dry-run`,
  `pins --board esp32 --parts led,servo,sonar --arduino`, `uf2 app.bin --make pico`.
- Tests: `python3 tests/test_hw.py` and `python3 tests/test_hw_windows.py`. They use
  fake drives, fake serial ports and fake tools, so they prove the logic, not a real board.

## Second build: the Prototype Lab

Mohith asked for more, so the idea-to-board path is now one window.

- **Run → Prototype Lab…** (Ctrl/Cmd+Shift+B): six steps, Idea → Wiring → Parts → Code →
  Flash → Watch, all built from one pin plan so the drawing, the parts list and the code
  always agree. Saves and opens `.sparkbuild` files (double-click one to open the lab).
- `templates.py`: 10 project ideas (blink to robot car), each checked to wire up on every
  board it suggests.
- `diagram.py`: the wiring drawn as SVG in pure Python. Red for power, dark for ground, a
  different colour per signal, the 5 V echo divider marked. Saves as a picture.
- `bom.py`: the parts list, with the easy-to-forget bits (a 220 Ω per LED, pull-ups, the
  echo divider on 3.3 V boards, a battery pack for motors, jumper wire count). Markdown
  and CSV.
- `doctor.py` + **Run → Board Doctor…**: pyserial, Arduino tools, esptool, Linux `dialout`,
  brltty eating CH340 boards, ModemManager, CH340 driver notes, boards found. Each with
  its exact fix and a copy button.
- `boardfs.py` + **Run → Files on the Board…**: list, open in Sparky, add, save a copy,
  delete (asks first), free space, all over the raw REPL with no mpremote.
- New terminal commands: `ideas`, `new parking --board pico`, `bom`, `diagram`, `doctor`,
  `files PORT`.
- Icons in windows opened after start-up now get their colour straight away (before, the
  refresh button in Flash Station had no icon).
- Tests: `tests/test_hw_build.py` (93 checks, with a fake MicroPython board that really
  runs the file code) and `tests/test_hw_build_windows.py` (46 checks).

## Third build: try it before you wire it

Mohith asked for more features first, so the lab can now run a build with no parts.

- `sim.py` + the lab's new **Try it** step (also **Run → Board Simulator…**): the build's
  MicroPython starter code really runs, against fake `machine`, `time`, `dht`, `neopixel`
  and `ssd1306` modules that know which part is on which pin. LEDs glow, the servo arm
  turns, the buzzer rings, NeoPixels show their colours, the OLED shows its text, motors
  spin, the relay clicks. The knob, light sensor, distance sensor, thermometer and
  button are sliders and tick boxes. Pretend time keeps pace with real time (½× to 4×),
  with Pause, Restart and Stop. Edit the code in the Code tab and run it again; a mistake
  shows its line. Timers fire on the pretend clock. A loop that never sleeps can still be
  stopped. Boards that only run Arduino code (Uno, Nano, Mega) are tried as a Pico with
  the same parts, and the window says so.
- `sheet.py` + **Build sheet…** in the lab: one printable page with the drawing, the parts
  list, a tick box per wire (power first, the echo divider spelled out on 3.3 V boards),
  the careful notes and the code. Print from the app or save an `.html` that opens
  anywhere with no internet.
- Board info in **Files on the Board**: MicroPython version, chip, speed, free memory and
  the board's unique id, read over the same REPL.
- New terminal commands: `sim` (e.g. `sim --board pico --parts knob,servo --set knob1=1200`),
  `sheet build.sparkbuild`, and `files PORT --info`.
- Tests: `tests/test_hw_sim.py` (85 checks) and `tests/test_hw_sim_windows.py` (43 checks).
- What the simulator is not: it doesn't model electricity (a wrong wire still works in it),
  and it runs MicroPython code only, not Arduino sketches.

## Still to try on real boards

Nothing here has touched real hardware yet. Before release, flash one of each:
Uno (sketch and .hex), a CH340 Nano clone, ESP32 and ESP32-S3 (MicroPython .bin with
erase), Pico (UF2 drag-and-drop, .bin → UF2, MicroPython main.py) and Pico 2.
Also: Files on the Board (and its board info) against a real Pico and ESP32, Board Doctor
on Ubuntu, macOS and Windows, and one simulated build flashed for real to check the
simulator and the board agree.
