# Carry out a flash plan, step by step, with a live log.
#
# run_plan() blocks, so the IDE calls it from a worker thread. It reports
# through callbacks, stops between steps when cancelled() says so, and turns
# known tool failures into one sentence with a fix.

import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import detect, uf2
from .repl import RawRepl, ReplError


class FlashError(RuntimeError):
    pass


@dataclass
class Result:
    ok: bool
    message: str
    log: list = field(default_factory=list)
    steps_done: int = 0


@dataclass
class Hooks:
    """How run_plan talks to its surroundings. Tests swap every one of these."""
    log: object = print                           # log(line)
    progress: object = None                       # progress(done, total)
    step: object = None                           # step(index, Step)
    cancelled: object = lambda: False
    find_drives: object = detect.uf2_drives       # find_drives() -> [Device]
    open_serial: object = None                    # open_serial(port, baud) -> serial object
    sleep: object = time.sleep
    clock: object = time.monotonic
    popen: object = subprocess.Popen


def _open_serial(port, baud):
    try:
        import serial
    except ImportError:
        raise FlashError("pyserial isn't installed, so Sparky can't talk to the port.")
    try:
        return serial.Serial(port, baud, timeout=0.05, write_timeout=2)
    except Exception as err:          # SerialException, OSError
        raise FlashError(explain(str(err)) or f"Couldn't open {port}: {err}")


def explain(log):
    """A fix for the failures people hit most, or None."""
    low = log.lower()
    if "failed to connect to esp" in low or "wrong boot mode" in low or \
            "no serial data received" in low:
        return ("The ESP didn't go into upload mode. Hold its BOOT button, start again, and "
                "let go when the writing starts.")
    if "a fatal error occurred: could not open port" in low or "could not open port" in low \
            or "resource busy" in low or "access is denied" in low or "port is busy" in low:
        return "The port is busy. Close the Serial Monitor (or Arduino IDE, or Thonny), then try again."
    if "permission denied" in low:
        return ("This computer won't let Sparky use that port. On Linux, add yourself to the "
                "dialout group (sudo usermod -aG dialout $USER), then log out and in.")
    if "no such file or directory" in low and ("/dev/" in low or "port" in low):
        return "The board isn't on that port any more. Plug it in again and pick its port."
    if "md5 of file does not match" in low or "verify failed" in low:
        return "The board didn't keep what was written. Try a shorter USB cable or a lower speed."
    if "not in sync" in low or "programmer is not responding" in low:
        return ("The board didn't answer. Check the board and port, press reset, and try again.")
    if "platform not installed" in low:
        return "This board's package isn't installed yet. Open Arduino, Boards, and install it."
    if "no space left" in low:
        return "The board's drive is full."
    return None


def run_plan(plan, hooks=None):
    hooks = hooks or Hooks()
    if hooks.open_serial is None:
        hooks.open_serial = _open_serial
    log = []

    def say(line):
        log.append(line)
        hooks.log(line)

    if not plan.ok:
        reason = plan.errors[0] if plan.errors else "There's nothing to do."
        return Result(False, reason, log)
    drive = None
    for index, step in enumerate(plan.steps):
        if hooks.cancelled():
            return Result(False, "Stopped. The board may need flashing again.", log, index)
        if hooks.step:
            hooks.step(index, step)
        say(f"▸ {step.words}")
        try:
            got = _do(step, plan, hooks, say, drive)
        except (FlashError, ReplError, uf2.UF2Error, OSError) as err:
            message = str(err)
            say(f"✗ {message}")
            return Result(False, message, log, index)
        if step.kind == "wait_drive":
            drive = got
    say("✓ Done.")
    return Result(True, f"{plan.board.name} is flashed.", log, len(plan.steps))


def _do(step, plan, hooks, say, drive):
    a = step.args
    kind = step.kind
    if kind in ("note",):
        return None
    if kind == "you":
        say(f"  Your turn: {step.words}.")
        return None
    if kind == "touch":
        port = hooks.open_serial(a["port"], 1200)
        try:
            if hasattr(port, "dtr"):
                port.dtr = False
        finally:
            port.close()
        return None
    if kind == "wait_drive":
        deadline = hooks.clock() + a.get("timeout", 15)
        name = a.get("name", "")
        while True:
            for dev in hooks.find_drives():
                board_id = dev.info.get("Board-ID", "")
                if not name or name in board_id or name in Path(dev.address).name:
                    say(f"  Found the drive at {dev.address}")
                    return dev.address
            if hooks.cancelled():
                raise FlashError("Stopped while waiting for the drive.")
            if hooks.clock() > deadline:
                raise FlashError(f"The {name or 'UF2'} drive didn't appear. Unplug the board, "
                                 "hold BOOTSEL, plug it in, and try again.")
            hooks.sleep(0.25)
    if kind == "convert":
        data = Path(a["src"]).read_bytes()
        Path(a["dst"]).write_bytes(uf2.from_bin(data, a["base"], a["family"]))
        say(f"  Made {Path(a['dst']).name}")
        return None
    if kind == "copy":
        target = Path(a.get("drive") or drive or "")
        if not str(target) or not target.is_dir():
            raise FlashError("There's no UF2 drive to copy to.")
        src = Path(a["src"])
        uf2.read(src.read_bytes())          # check again: the file may have changed
        dest = target / src.name
        total, done = src.stat().st_size, 0
        with src.open("rb") as fin, dest.open("wb") as fout:
            while True:
                chunk = fin.read(64 * 1024)
                if not chunk:
                    break
                fout.write(chunk)
                done += len(chunk)
                if hooks.progress:
                    hooks.progress(done, total)
            fout.flush()
            try:
                os.fsync(fout.fileno())
            except OSError:
                pass                       # the board may already be rebooting
        say(f"  Copied {total:,} bytes")
        step.args["copied_to"] = str(target)
        return None
    if kind == "wait_gone":
        copied = next((s.args.get("copied_to") for s in plan.steps if s.kind == "copy"), None)
        if not copied:
            return None
        deadline = hooks.clock() + a.get("timeout", 30)
        while Path(copied).is_dir() and (Path(copied) / "INFO_UF2.TXT").exists():
            if hooks.clock() > deadline:
                raise FlashError("The drive is still there, so the board didn't take the file. "
                                 "It may be for a different chip.")
            hooks.sleep(0.25)
        say("  The board restarted with the new program")
        return None
    if kind == "run":
        return _run(a["cmd"], hooks, say)
    if kind in ("repl_put", "repl_reset"):
        port = hooks.open_serial(a["port"], 115200)
        try:
            repl = RawRepl(port, sleep=hooks.sleep, clock=hooks.clock)
            repl.enter()
            if kind == "repl_put":
                data = Path(a["src"]).read_bytes()
                repl.put(a["name"], data, hooks.progress)
                say(f"  Saved {len(data):,} bytes as {a['name']}")
                repl.leave(reset=False)
            else:
                repl.leave(reset=True)
        finally:
            port.close()
        return None
    raise FlashError(f"Sparky doesn't know how to '{kind}'.")


def _run(cmd, hooks, say):
    say("  $ " + " ".join(_quote(c) for c in cmd))
    try:
        proc = hooks.popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           bufsize=1, **_no_window())
    except OSError as err:
        raise FlashError(f"Couldn't start {Path(cmd[0]).name}: {err}")
    lines = []
    for line in proc.stdout:
        line = line.rstrip()
        lines.append(line)
        say("  " + line)
        if hooks.cancelled():
            proc.kill()
            raise FlashError("Stopped. The board may need flashing again.")
        if hooks.progress and "%" in line:
            pct = _percent(line)
            if pct is not None:
                hooks.progress(pct, 100)
    code = proc.wait()
    if code != 0:
        text = "\n".join(lines)
        raise FlashError(explain(text) or f"{Path(cmd[0]).name} stopped with an error "
                                          f"(code {code}). The log above says why.")
    return None


def _percent(line):
    import re
    found = re.findall(r"(\d{1,3}(?:\.\d+)?)\s?%", line)
    if not found:
        return None
    value = float(found[-1])
    return int(value) if 0 <= value <= 100 else None


def _quote(part):
    part = str(part)
    return f'"{part}"' if " " in part else part


def _no_window():
    if sys.platform.startswith("win"):
        return {"creationflags": 0x08000000}
    return {}
