# Plan a flash before doing it.
#
# make_plan() turns (board, firmware, where it's plugged in) into a list of
# steps in plain words, plus anything that stops it (errors) or deserves a
# second look (warnings). Nothing touches a board here: the IDE shows the plan,
# the command line can print it with --dry-run, and run.py carries it out.

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import boards as B
from . import firmware as F
from . import uf2
from .tools import Tools

RP2_FLASH_BASE = 0x10000000
ESP_APP_OFFSET = 0x10000
SAFE_BAUD = 460800


@dataclass
class Step:
    kind: str            # touch, wait_drive, copy, wait_gone, run, convert, repl_put, repl_reset, you
    words: str           # what this step does, for people
    args: dict = field(default_factory=dict)


@dataclass
class Plan:
    board: B.Board
    firmware: F.Firmware
    method: str = ""
    steps: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.errors and bool(self.steps)

    def add(self, kind, words, **args):
        self.steps.append(Step(kind, words, args))

    def words(self):
        lines = [f"Flash {self.firmware.path.name} ({self.firmware.words()}) "
                 f"onto {self.board.name}" + (f" using {self.method}" if self.method else "")]
        for problem in self.errors:
            lines.append(f"  STOP: {problem}")
        for note in self.warnings:
            lines.append(f"  Careful: {note}")
        for n, step in enumerate(self.steps, 1):
            lines.append(f"  {n}. {step.words}")
        return "\n".join(lines)


def _target(target):
    """A Device, a port name, a drive folder, or None -> (port, drive)."""
    if target is None:
        return None, None
    kind = getattr(target, "kind", None)
    if kind == "drive":
        return None, target.address
    if kind == "serial":
        return target.address, None
    text = str(target)
    if Path(text).is_dir():
        return None, text
    return text, None


def _human_size(n):
    if n >= 1024 * 1024:
        return f"{n / (1024 * 1024):.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n} bytes"


def make_plan(board, firmware, target=None, tools=None, erase=False, offset=None,
              main_name="main.py", scratch=None):
    """Everything about this flash, decided up front."""
    if isinstance(board, str):
        board = B.get(board)
    if not isinstance(firmware, F.Firmware):
        firmware = F.inspect(firmware)
    tools = tools or Tools.find()
    port, drive = _target(target)
    plan = Plan(board, firmware)
    plan.errors.extend(firmware.problems)
    kind = firmware.kind

    if kind in (F.SKETCH, F.SPARK):
        _plan_arduino(plan, port, tools, scratch)
    elif kind == F.HEX:
        if board.family not in ("avr", "renesas"):
            plan.errors.append(f"HEX files are for Arduino AVR boards. {board.name} needs "
                               + ("a .uf2 file." if B.UF2 in board.methods else "a .bin file."))
        else:
            _plan_arduino(plan, port, tools, scratch)
    elif kind == F.UF2:
        _plan_uf2(plan, firmware.path, firmware.uf2, port, drive)
    elif kind in (F.ESP_BIN, F.BIN):
        if B.ESPTOOL in board.methods:
            _plan_esptool(plan, port, tools, erase, offset)
        elif B.UF2 in board.methods and board.uf2_family:
            _plan_bin_to_uf2(plan, port, drive, offset, scratch)
        else:
            plan.errors.append(f"{board.name} doesn't take raw .bin files. Use an Arduino "
                               "sketch or a .hex file.")
    elif kind == F.PYTHON:
        _plan_micropython(plan, port, tools, main_name)
    elif kind == F.ELF:
        pass     # firmware.problems already says why
    else:
        plan.errors.append(f"Sparky can't flash {firmware.words()} yet.")
    if not plan.steps and not plan.errors:
        plan.errors.append("There's nothing to do.")
    return plan


# ---------- Arduino (arduino-cli) ----------

def _plan_arduino(plan, port, tools, scratch):
    board, fw = plan.board, plan.firmware
    plan.method = "Arduino"
    if B.ARDUINO not in board.methods or not board.fqbn:
        plan.errors.append(f"{board.name} can't run Arduino sketches.")
        return
    missing = tools.missing(B.ARDUINO)
    if missing:
        plan.errors.append(missing)
        return
    if not port:
        plan.errors.append(f"Plug in the {board.name} and pick its port.")
        return
    folder = fw.path
    if fw.kind == F.SPARK:
        from ..arduino.cli import sketch_folder
        from ..arduino.translate import to_arduino
        try:
            code = to_arduino(fw.path.read_text(encoding="utf-8"))
        except Exception as err:      # the translator explains Sparky mistakes itself
            plan.errors.append(f"This Sparky program can't become Arduino code: {err}")
            return
        folder, _ = sketch_folder(fw.path, code, scratch or tempfile.mkdtemp(prefix="sparky-"))
        plan.add("note", "Turn the Sparky program into Arduino code")
    if board.touch_reset:
        plan.warnings.append(f"The {board.name} restarts into upload mode by itself. "
                             "If the port disappears for a moment, that's normal.")
    if fw.kind == F.HEX:
        cmd = tools.arduino_cli + ["upload", "--fqbn", board.fqbn, "--port", port,
                                   "--input-file", str(fw.path)]
        plan.add("run", f"Send the program to the board on {port}", cmd=cmd, tool="arduino")
    else:
        cmd = tools.arduino_cli + ["compile", "--upload", "--fqbn", board.fqbn, "--port", port,
                                   str(folder)]
        plan.add("run", f"Compile the sketch for {board.name} and send it on {port}", cmd=cmd,
                 tool="arduino")
    if fw.kind == F.HEX and fw.size > board.flash_bytes:
        plan.errors.append(f"The program is {_human_size(fw.size)} but the {board.name} only "
                           f"has room for {_human_size(board.flash_bytes)}.")


# ---------- UF2 drives ----------

def _uf2_families(board):
    if board.family == "rp2350":
        return {B.FAMILY_RP2350_ARM_S, B.FAMILY_RP2350_RISCV, B.FAMILY_RP2XXX_ABSOLUTE,
                B.FAMILY_RP2XXX_DATA}
    if board.family == "rp2040":
        return {B.FAMILY_RP2040, B.FAMILY_RP2XXX_DATA}
    return {board.uf2_family}


def _plan_uf2(plan, path, info, port, drive, made_here=False):
    board = plan.board
    plan.method = "UF2 drive"
    if B.UF2 not in board.methods:
        plan.errors.append(f"{board.name} has no UF2 drive. "
                           + ("Use a .bin file." if B.ESPTOOL in board.methods else
                              "Use an Arduino sketch."))
        return
    families = set(info.families)
    allowed = _uf2_families(board)
    if 0 in families and len(families) == 1:
        plan.warnings.append("This UF2 file doesn't say which chip it's for. Make sure it's "
                             f"made for the {board.name}.")
    elif not families & allowed:
        names = ", ".join(info.family_names())
        hint = ""
        if board.family == "rp2350" and B.FAMILY_RP2040 in families:
            hint = " RP2040 files don't run on a Pico 2: download the Pico 2 (RP2350) build."
        elif board.family == "rp2040" and families & {B.FAMILY_RP2350_ARM_S,
                                                       B.FAMILY_RP2350_RISCV}:
            hint = " That's a Pico 2 file: download the RP2040 build for this board."
        plan.errors.append(f"This file is for {names}, not the {board.name}.{hint}")
        return
    if board.family.startswith("rp2") and info.start < RP2_FLASH_BASE and \
            info.main_family() != B.FAMILY_RP2XXX_ABSOLUTE:
        plan.warnings.append("This file writes to RAM, not flash: it runs once and is gone "
                             "after the next unplug.")
    flash_used = info.end - max(info.start, RP2_FLASH_BASE) if board.family.startswith("rp2") \
        else info.payload_bytes
    if flash_used > board.flash_bytes:
        plan.errors.append(f"The file needs {_human_size(flash_used)} but the {board.name} has "
                           f"{_human_size(board.flash_bytes)} of flash.")
        return
    if not made_here:
        plan.add("note", f"Checked the file: {info.describe()}")
    if drive:
        plan.add("copy", f"Copy {path.name} onto the {Path(drive).name} drive", src=str(path),
                 drive=drive)
    else:
        if port and board.touch_reset:
            plan.add("touch", f"Ask the board on {port} to restart into its UF2 drive", port=port)
            plan.add("wait_drive", f"Wait for the {board.uf2_drive} drive to appear",
                     name=board.uf2_drive, timeout=15)
        else:
            if board.family.startswith("rp2"):
                how = (f"Unplug the {board.name}, hold its BOOTSEL button, plug it back in, "
                       "then let go")
            else:
                how = f"Press the {board.name}'s reset button twice, quickly"
            plan.add("you", how, name=board.uf2_drive)
            plan.add("wait_drive", f"Wait for the {board.uf2_drive or 'UF2'} drive to appear",
                     name=board.uf2_drive, timeout=120)
        plan.add("copy", f"Copy {path.name} onto the drive", src=str(path), drive=None)
    plan.add("wait_gone", "Wait for the board to restart (the drive disappears when it's done)",
             timeout=30)


def _plan_bin_to_uf2(plan, port, drive, offset, scratch):
    board, fw = plan.board, plan.firmware
    base = RP2_FLASH_BASE + (offset or 0) if board.family.startswith("rp2") else (offset or 0)
    if fw.size > board.flash_bytes:
        plan.errors.append(f"The file is {_human_size(fw.size)} but the {board.name} has "
                           f"{_human_size(board.flash_bytes)} of flash.")
        return
    out = Path(scratch or tempfile.mkdtemp(prefix="sparky-")) / (fw.path.stem + ".uf2")
    plan.add("convert", f"Turn {fw.path.name} into a UF2 file for {board.name} "
                        f"(starting at 0x{base:08x})", src=str(fw.path), dst=str(out),
             base=base, family=board.uf2_family)
    data = fw.path.read_bytes()
    info = uf2.read(uf2.from_bin(data, base, board.uf2_family))
    _plan_uf2(plan, out, info, port, drive, made_here=True)
    plan.method = "UF2 drive (made from a .bin)"


# ---------- ESP (esptool) ----------

def _plan_esptool(plan, port, tools, erase, offset):
    board, fw = plan.board, plan.firmware
    plan.method = "esptool"
    missing = tools.missing(B.ESPTOOL)
    if missing:
        plan.errors.append(missing)
        return
    if not port:
        plan.errors.append(f"Plug in the {board.name} and pick its port.")
        return
    if fw.kind == F.BIN:
        plan.warnings.append("This .bin doesn't start like an ESP firmware image. Only flash "
                             "it if you know it's for this chip.")
    if fw.esp_chip and board.family in ("esp32", "esp32s3", "esp32c3") and \
            fw.esp_chip != board.esp_chip:
        plan.errors.append(f"This firmware is for an {fw.esp_chip.upper()}, but the board is "
                           f"an {board.esp_chip.upper()}. Download the {board.esp_chip.upper()} "
                           "build.")
        return
    at = board.esp_offset if offset is None else offset
    if offset is None and board.esp_offset:
        plan.warnings.append(f"Writing at 0x{at:x}, where full firmware (like MicroPython) "
                             f"goes. An app-only .bin from Arduino goes at 0x{ESP_APP_OFFSET:x}.")
    if at + fw.size > board.flash_bytes:
        plan.errors.append(f"The image is {_human_size(fw.size)}; written at 0x{at:x} it runs "
                           f"past the end of the {board.name}'s {_human_size(board.flash_bytes)}"
                           " flash.")
        return
    base = tools.esptool + ["--chip", board.esp_chip, "--port", port, "--baud", str(SAFE_BAUD)]
    if erase:
        plan.add("run", "Erase the whole flash (everything on the board goes)",
                 cmd=base + ["erase_flash"], tool="esptool")
        plan.warnings.append("Erasing removes every file saved on the board.")
    plan.add("run", f"Write {fw.path.name} at 0x{at:x} and check it", tool="esptool",
             cmd=base + ["write_flash", "-z", f"0x{at:x}", str(fw.path)])
    plan.add("note", "The board restarts by itself when esptool is done")


# ---------- MicroPython (raw REPL) ----------

def _plan_micropython(plan, port, tools, main_name):
    board, fw = plan.board, plan.firmware
    plan.method = "MicroPython"
    if B.MICROPYTHON not in board.methods:
        plan.errors.append(f"{board.name} can't run MicroPython. Use an Arduino sketch.")
        return
    missing = tools.missing(B.MICROPYTHON)
    if missing:
        plan.errors.append(missing)
        return
    if not port:
        plan.errors.append(f"Plug in the {board.name} (with MicroPython on it) and pick its port.")
        return
    name = main_name or fw.path.name
    plan.add("repl_put", f"Save {fw.path.name} on the board as {name}", port=port,
             src=str(fw.path), name=name)
    if name == "main.py":
        plan.add("repl_reset", "Restart the board so main.py runs", port=port)
    else:
        plan.warnings.append(f"Only main.py runs by itself. {name} is saved but won't start "
                             "until main.py imports it.")
