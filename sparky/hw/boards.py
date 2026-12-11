# Every board Sparky 4.0 knows, in one place.
#
# A Board says how to recognise it over USB, how big its flash is, which ways
# it can be flashed, and what each of its pins can safely do. The pin planner,
# the detector and the flash planner all read from here, so adding a board is
# one entry.

from dataclasses import dataclass

# ways to put code on a board
ARDUINO = "arduino"          # arduino-cli upload (compiles a sketch first)
UF2 = "uf2"                  # copy a .uf2 file onto the board's USB drive
ESPTOOL = "esptool"          # esptool write_flash of a raw image
MICROPYTHON = "micropython"  # send .py files over the MicroPython REPL

# UF2 family IDs (from the UF2 spec's families list)
FAMILY_RP2040 = 0xE48BFF56
FAMILY_RP2350_ARM_S = 0xE48BFF59
FAMILY_RP2350_RISCV = 0xE48BFF5A
FAMILY_RP2XXX_ABSOLUTE = 0xE48BFF57
FAMILY_RP2XXX_DATA = 0xE48BFF58
FAMILY_ESP32S2 = 0xBFDD4EEE
FAMILY_ESP32S3 = 0xC47E5767
FAMILY_SAMD21 = 0x68ED2B88
FAMILY_NRF52840 = 0xADA52840

FAMILY_NAMES = {
    FAMILY_RP2040: "RP2040", FAMILY_RP2350_ARM_S: "RP2350 (Arm)",
    FAMILY_RP2350_RISCV: "RP2350 (RISC-V)", FAMILY_RP2XXX_ABSOLUTE: "RP2xxx absolute",
    FAMILY_RP2XXX_DATA: "RP2xxx data", FAMILY_ESP32S2: "ESP32-S2", FAMILY_ESP32S3: "ESP32-S3",
    FAMILY_SAMD21: "SAMD21", FAMILY_NRF52840: "nRF52840",
}

# pin abilities
DIN, DOUT, PWM, ADC, DAC, IRQ, SDA, SCL, TOUCH = (
    "in", "out", "pwm", "adc", "dac", "irq", "sda", "scl", "touch")


@dataclass(frozen=True)
class Pin:
    name: str                 # what you write in code: "13", "A0", "GP15", "GPIO4"
    can: frozenset            # abilities, see above
    label: str = ""           # what's printed on the board, if different ("D2", "A4")
    warn: str = ""            # usable, but say why it's a bad first choice
    code: str = ""            # how Arduino code names it, if not `name`
    mp: object = None         # how MicroPython names it (int or str), if it can run it

    def does(self, need):
        return need in self.can

    def silk(self):
        return self.label or self.name


@dataclass(frozen=True)
class Board:
    id: str
    name: str
    family: str               # avr, renesas, esp32, esp32s3, esp32c3, esp8266, rp2040, rp2350
    volts: float              # logic level
    flash_bytes: int          # space for a program
    methods: tuple            # ways to flash, best first
    fqbn: str = ""            # Arduino core board id
    core: str = ""            # Arduino core package to install
    usb: tuple = ()           # (vid, pid) when running a program
    boot_usb: tuple = ()      # (vid, pid) in bootloader mode
    uf2_family: int = 0
    uf2_drive: str = ""       # the drive's Board-ID / volume name
    esp_chip: str = ""        # esptool --chip
    esp_offset: int = 0       # where a full MicroPython image starts
    touch_reset: bool = False  # 1200-baud touch enters the bootloader
    led: str = ""             # the built-in LED's pin name
    i2c: tuple = ()           # default (sda, scl)
    pins: tuple = ()          # [Pin]
    notes: tuple = ()         # things a beginner should know
    clone_ok: bool = True     # often sold with a USB-serial clone chip

    def pin(self, name):
        for p in self.pins:
            if p.name == name or p.label == name:
                return p
        return None

    def can_flash(self, method):
        return method in self.methods


def _p(name, *can, label="", warn="", code="", mp=None):
    return Pin(name, frozenset(can), label, warn, code, mp)


# ---------- Arduino AVR ----------

def _uno_pins(extra_analog=()):
    pwm = {3, 5, 6, 9, 10, 11}
    irq = {2, 3}
    out = []
    for n in range(14):
        can = [DIN, DOUT] + ([PWM] if n in pwm else []) + ([IRQ] if n in irq else [])
        warn = "Used by USB serial. Leave it free so uploads and Serial work." if n in (0, 1) else ""
        if n == 13:
            warn = "The built-in LED is on this pin too."
        out.append(_p(str(n), *can, label=f"D{n}", warn=warn))
    for n in range(6):
        can = [DIN, DOUT, ADC] + ([SDA] if n == 4 else []) + ([SCL] if n == 5 else [])
        out.append(_p(f"A{n}", *can))
    for name in extra_analog:     # Nano's A6/A7 are analog only
        out.append(_p(name, ADC, warn="Analog input only."))
    return tuple(out)


def _mega_pins():
    pwm = set(range(2, 14)) | {44, 45, 46}
    irq = {2, 3, 18, 19, 20, 21}
    out = []
    for n in range(54):
        can = [DIN, DOUT] + ([PWM] if n in pwm else []) + ([IRQ] if n in irq else [])
        can += [SDA] if n == 20 else [SCL] if n == 21 else []
        warn = "Used by USB serial." if n in (0, 1) else ""
        out.append(_p(str(n), *can, label=f"D{n}", warn=warn))
    for n in range(16):
        out.append(_p(f"A{n}", DIN, DOUT, ADC))
    return tuple(out)


def _leonardo_pins():
    pwm = {3, 5, 6, 9, 10, 11, 13}
    irq = {0, 1, 2, 3, 7}
    out = []
    for n in range(14):
        can = [DIN, DOUT] + ([PWM] if n in pwm else []) + ([IRQ] if n in irq else [])
        can += [SDA] if n == 2 else [SCL] if n == 3 else []
        out.append(_p(str(n), *can, label=f"D{n}"))
    for n in range(6):
        out.append(_p(f"A{n}", DIN, DOUT, ADC))
    return tuple(out)


# ---------- ESP ----------

ESP32_STRAP = "A strapping pin: it decides how the board boots. Parts on it can stop uploads."
ESP32_ADC2 = "Analog here stops working while Wi-Fi is on. Prefer pins 32 to 39."


def _esp32_pins():
    out = []
    usable = [0, 1, 2, 3, 4, 5, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33,
              34, 35, 36, 39]
    adc1 = {32, 33, 34, 35, 36, 39}
    adc2 = {0, 2, 4, 12, 13, 14, 15, 25, 26, 27}
    touch = {0, 2, 4, 12, 13, 14, 15, 27, 32, 33}
    for n in usable:
        if n >= 34:
            can = [DIN, ADC]
            warn = "Input only, and no pull-up resistor inside."
        else:
            can = [DIN, DOUT, PWM, IRQ]
            if n in adc1 | adc2:
                can.append(ADC)
            warn = ""
        if n in touch:
            can.append(TOUCH)
        if n in (25, 26):
            can.append(DAC)
        if n == 21:
            can.append(SDA)
        if n == 22:
            can.append(SCL)
        if n in (0, 2, 5, 12, 15):
            warn = ESP32_STRAP
        elif n in (1, 3):
            warn = "USB serial (TX/RX). Leave it free."
        elif n in adc2 and not warn:
            warn = ESP32_ADC2 if ADC in can else ""
        out.append(_p(str(n), *can, label=f"GPIO{n}", warn=warn, mp=n))
    return tuple(out)


def _esp32s3_pins():
    out = []
    for n in list(range(0, 22)) + list(range(35, 49)):
        if n in (19, 20):
            out.append(_p(str(n), DIN, DOUT, PWM, label=f"GPIO{n}",
                          warn="The native USB data lines. Using it drops the USB port.", mp=n))
            continue
        if n in (35, 36, 37):
            warn = "Used by the PSRAM on many S3 boards (N8R8, N16R8)."
        elif n in (0, 3, 45, 46):
            warn = "A strapping pin: it decides how the board boots."
        elif n in (43, 44):
            warn = "UART0 (TX/RX). Leave it free."
        else:
            warn = ""
        can = [DIN, DOUT, PWM, IRQ]
        if 1 <= n <= 20:
            can.append(ADC)
            if n >= 11:
                warn = warn or "Analog here (ADC2) stops working while Wi-Fi is on."
        if 1 <= n <= 14:
            can.append(TOUCH)
        if n == 8:
            can.append(SDA)
        if n == 9:
            can.append(SCL)
        out.append(_p(str(n), *can, label=f"GPIO{n}", warn=warn, mp=n))
    return tuple(out)


def _esp32c3_pins():
    out = []
    for n in range(0, 22):
        if n in range(11, 18):
            continue          # SPI flash
        can = [DIN, DOUT, PWM, IRQ]
        if n <= 4:
            can.append(ADC)
        warn = ""
        if n in (2, 8, 9):
            warn = "A strapping pin: it decides how the board boots."
        if n in (18, 19):
            warn = "The native USB data lines."
        if n in (20, 21):
            warn = "UART0 (RX/TX). Leave it free."
        if n == 8:
            can.append(SDA)
        if n == 9:
            can.append(SCL)
        out.append(_p(str(n), *can, label=f"GPIO{n}", warn=warn, mp=n))
    return tuple(out)


def _esp8266_pins():
    # NodeMCU labels -> GPIO numbers
    table = [("D0", 16), ("D1", 5), ("D2", 4), ("D3", 0), ("D4", 2), ("D5", 14), ("D6", 12),
             ("D7", 13), ("D8", 15), ("RX", 3), ("TX", 1)]
    out = []
    for label, n in table:
        can = [DIN, DOUT]
        if n != 16:
            can += [PWM, IRQ]
        warn = ""
        if n in (0, 2, 15):
            warn = "A boot pin: parts on it can stop the board starting."
        if n in (1, 3):
            warn = "USB serial. Leave it free."
        if n == 16:
            warn = "No PWM or interrupts on this pin."
        if n == 4:
            can.append(SDA)
        if n == 5:
            can.append(SCL)
        out.append(_p(str(n), *can, label=label, mp=n, warn=warn,
                       code=label if label.startswith("D") else str(n)))
    out.append(_p("A0", ADC, warn="The only analog pin. It reads 0 to 1 V on a bare chip "
                                  "(0 to 3.3 V on a NodeMCU).", mp=0))
    return tuple(out)


# ---------- Raspberry Pi RP2040 / RP2350 ----------

def _pico_pins(led_internal=True):
    out = []
    for n in list(range(0, 23)) + [26, 27, 28]:
        can = [DIN, DOUT, PWM, IRQ]
        if n >= 26:
            can.append(ADC)
        # I2C0 lives on GP0/1, 4/5, 8/9, 12/13, 16/17, 20/21; I2C1 on 2/3, 6/7, 10/11, ...
        if n % 4 == 0 and n <= 20:
            can.append(SDA)
        if n % 4 == 1 and n <= 21:
            can.append(SCL)
        warn = "UART0 (TX/RX) for serial printing." if n in (0, 1) else ""
        out.append(_p(f"GP{n}", *can, warn=warn, code=str(n), mp=n))
    if led_internal:
        out.append(_p("GP25", DOUT, warn="The built-in LED.", code="25", mp=25))
    return tuple(out)


RPI_VID = 0x2E8A

BOARDS = (
    Board("uno", "Arduino Uno", "avr", 5.0, 32256, (ARDUINO,), fqbn="arduino:avr:uno",
          core="arduino:avr", usb=((0x2341, 0x0043), (0x2341, 0x0001), (0x2A03, 0x0043),
                                   (0x2341, 0x0243)),
          led="13", i2c=("A4", "A5"), pins=_uno_pins(),
          notes=("5 V logic. Most sensors just work.",)),
    Board("nano", "Arduino Nano", "avr", 5.0, 30720, (ARDUINO,), fqbn="arduino:avr:nano",
          core="arduino:avr", usb=((0x0403, 0x6001),), led="13", i2c=("A4", "A5"),
          pins=_uno_pins(extra_analog=("A6", "A7")),
          notes=("Clones with a CH340 chip may need the 'old bootloader' option.",)),
    Board("mega", "Arduino Mega 2560", "avr", 5.0, 253952, (ARDUINO,),
          fqbn="arduino:avr:mega", core="arduino:avr",
          usb=((0x2341, 0x0042), (0x2341, 0x0010), (0x2A03, 0x0042)), led="13",
          i2c=("20", "21"), pins=_mega_pins()),
    Board("leonardo", "Arduino Leonardo", "avr", 5.0, 28672, (ARDUINO,),
          fqbn="arduino:avr:leonardo", core="arduino:avr", usb=((0x2341, 0x8036),),
          boot_usb=((0x2341, 0x0036),), touch_reset=True, led="13", i2c=("2", "3"),
          pins=_leonardo_pins(), clone_ok=False,
          notes=("It restarts into its bootloader for 8 seconds during an upload.",)),
    Board("uno_r4_minima", "Arduino Uno R4 Minima", "renesas", 5.0, 262144, (ARDUINO,),
          fqbn="arduino:renesas_uno:minima", core="arduino:renesas_uno",
          usb=((0x2341, 0x0069),), touch_reset=True, led="13", i2c=("A4", "A5"),
          pins=_uno_pins(), clone_ok=False),
    Board("uno_r4_wifi", "Arduino Uno R4 WiFi", "renesas", 5.0, 262144, (ARDUINO,),
          fqbn="arduino:renesas_uno:unor4wifi", core="arduino:renesas_uno",
          usb=((0x2341, 0x1002),), touch_reset=True, led="13", i2c=("A4", "A5"),
          pins=_uno_pins(), clone_ok=False),
    Board("esp32", "ESP32 DevKit", "esp32", 3.3, 4 * 1024 * 1024,
          (ESPTOOL, MICROPYTHON, ARDUINO), fqbn="esp32:esp32:esp32", core="esp32:esp32",
          usb=((0x10C4, 0xEA60), (0x1A86, 0x7523), (0x1A86, 0x55D4)), esp_chip="esp32",
          esp_offset=0x1000, led="2", i2c=("21", "22"), pins=_esp32_pins(),
          notes=("3.3 V logic: 5 V sensor outputs need a voltage divider.",
                 "If an upload hangs on 'Connecting...', hold BOOT until it starts.")),
    Board("esp32s3", "ESP32-S3 DevKit", "esp32s3", 3.3, 8 * 1024 * 1024,
          (ESPTOOL, UF2, MICROPYTHON, ARDUINO), fqbn="esp32:esp32:esp32s3", core="esp32:esp32",
          usb=((0x303A, 0x1001),), esp_chip="esp32s3", esp_offset=0x0,
          uf2_family=FAMILY_ESP32S3, led="48", i2c=("8", "9"), pins=_esp32s3_pins(),
          clone_ok=False, notes=("Use the port marked USB (native) for MicroPython.",)),
    Board("esp32c3", "ESP32-C3 Super Mini", "esp32c3", 3.3, 4 * 1024 * 1024,
          (ESPTOOL, MICROPYTHON, ARDUINO), fqbn="esp32:esp32:esp32c3", core="esp32:esp32",
          usb=((0x303A, 0x1001),), esp_chip="esp32c3", esp_offset=0x0, led="8",
          i2c=("8", "9"), pins=_esp32c3_pins(), clone_ok=False),
    Board("esp8266", "NodeMCU ESP8266", "esp8266", 3.3, 4 * 1024 * 1024,
          (ESPTOOL, MICROPYTHON, ARDUINO), fqbn="esp8266:esp8266:nodemcuv2",
          core="esp8266:esp8266", usb=((0x1A86, 0x7523), (0x10C4, 0xEA60)),
          esp_chip="esp8266", esp_offset=0x0, led="2", i2c=("4", "5"), pins=_esp8266_pins(),
          notes=("The built-in LED is on when the pin is LOW.",)),
    Board("pico", "Raspberry Pi Pico", "rp2040", 3.3, 2 * 1024 * 1024,
          (UF2, MICROPYTHON, ARDUINO), fqbn="rp2040:rp2040:rpipico", core="rp2040:rp2040",
          usb=((RPI_VID, 0x0005), (RPI_VID, 0x000A)), boot_usb=((RPI_VID, 0x0003),),
          uf2_family=FAMILY_RP2040, uf2_drive="RPI-RP2", touch_reset=True, led="GP25",
          i2c=("GP4", "GP5"), pins=_pico_pins(), clone_ok=False,
          notes=("Hold BOOTSEL while plugging in to get the RPI-RP2 drive.",)),
    Board("pico_w", "Raspberry Pi Pico W", "rp2040", 3.3, 2 * 1024 * 1024,
          (UF2, MICROPYTHON, ARDUINO), fqbn="rp2040:rp2040:rpipicow", core="rp2040:rp2040",
          usb=((RPI_VID, 0x0005), (RPI_VID, 0x000A)), boot_usb=((RPI_VID, 0x0003),),
          uf2_family=FAMILY_RP2040, uf2_drive="RPI-RP2", touch_reset=True, led="LED",
          i2c=("GP4", "GP5"), pins=_pico_pins(led_internal=False), clone_ok=False,
          notes=("The LED is wired to the Wi-Fi chip: call it \"LED\" in MicroPython.",)),
    Board("pico2", "Raspberry Pi Pico 2", "rp2350", 3.3, 4 * 1024 * 1024,
          (UF2, MICROPYTHON, ARDUINO), fqbn="rp2040:rp2040:rpipico2", core="rp2040:rp2040",
          usb=((RPI_VID, 0x0005), (RPI_VID, 0x000A)), boot_usb=((RPI_VID, 0x000F),),
          uf2_family=FAMILY_RP2350_ARM_S, uf2_drive="RP2350", touch_reset=True, led="GP25",
          i2c=("GP4", "GP5"), pins=_pico_pins(), clone_ok=False,
          notes=("RP2040 UF2 files do not run on a Pico 2. Get the RP2350 build.",)),
)

BY_ID = {b.id: b for b in BOARDS}

# USB-serial chips sold on many different boards
CLONE_CHIPS = {
    (0x1A86, 0x7523): "CH340", (0x1A86, 0x55D4): "CH9102", (0x10C4, 0xEA60): "CP2102",
    (0x0403, 0x6001): "FTDI FT232",
}


def get(board_id):
    board = BY_ID.get(board_id)
    if board is None:
        raise KeyError(f"Sparky doesn't know a board called '{board_id}'. "
                       f"Try one of: {', '.join(BY_ID)}")
    return board


def matches(vid, pid):
    """Boards that could be on this USB id, best guess first. Returns
    [(board, mode)] where mode is 'app' or 'boot'."""
    out = []
    for board in BOARDS:
        if (vid, pid) in board.boot_usb:
            out.append((board, "boot"))
        elif (vid, pid) in board.usb:
            out.append((board, "app"))
    if (vid, pid) in CLONE_CHIPS:
        # cheap copies of these boards use the same few USB-serial chips, so
        # any of them could be on the other end
        out += [(board, "app") for board in BOARDS
                if board.clone_ok and all(board is not b for b, _ in out)]
    return out
