# Board Doctor: why won't my board show up? Every check that has bitten a
# beginner, each with a plain status and the exact fix. The outside world is
# passed in, so every check runs in the tests without a board.

import importlib.util
import os
import shutil
import sys
from dataclasses import dataclass, field

OK, WARN, BAD, INFO = "ok", "warn", "bad", "info"


@dataclass
class Check:
    name: str
    status: str
    says: str
    fix: str = ""


@dataclass
class Env:
    platform: str = sys.platform
    python: tuple = sys.version_info[:3]
    has_module: object = None          # name -> bool
    tools: object = None               # Tools
    groups: list = None                # the user's group names
    exists: object = os.path.exists
    processes: list = None             # running program names
    devices: list = field(default_factory=list)
    uid: int = os.getuid() if hasattr(os, "getuid") else -1

    def module(self, name):
        if self.has_module:
            return self.has_module(name)
        return importlib.util.find_spec(name) is not None


def real_env(devices=None):
    from .tools import Tools
    groups = []
    if hasattr(os, "getgroups"):
        try:
            import grp
            groups = [grp.getgrgid(g).gr_name for g in os.getgroups()]
        except (ImportError, KeyError):
            groups = []
    return Env(tools=Tools.find(), groups=groups, processes=_processes(),
               devices=list(devices or []))


def _processes():
    names = []
    if os.path.isdir("/proc"):
        for pid in os.listdir("/proc"):
            if pid.isdigit():
                try:
                    with open(f"/proc/{pid}/comm") as f:
                        names.append(f.read().strip())
                except OSError:
                    pass
    return names


def examine(env):
    checks = []
    add = checks.append
    v = ".".join(map(str, env.python))
    add(Check("Python", OK if env.python >= (3, 9) else BAD, f"Python {v}",
              "" if env.python >= (3, 9) else "Sparky needs Python 3.9 or newer."))
    if env.module("serial"):
        add(Check("pyserial", OK, "Sparky can talk to boards over USB."))
    else:
        add(Check("pyserial", BAD, "Sparky can't talk to boards over USB yet.",
                  f"{sys.executable} -m pip install pyserial"))
    tools = env.tools
    if tools and tools.arduino_cli:
        add(Check("Arduino tools", OK, "arduino-cli is set up."))
    else:
        add(Check("Arduino tools", WARN, "Arduino boards can't be flashed yet.",
                  "Open the Arduino panel and press 'Set up Arduino'."))
    if tools and tools.esptool:
        add(Check("esptool", OK, "ESP32 and ESP8266 boards can be flashed."))
    else:
        add(Check("esptool", WARN, "ESP32 firmware can't be flashed yet.",
                  f"{sys.executable} -m pip install esptool"))

    linux = env.platform.startswith("linux")
    procs = set(env.processes or ())
    if linux:
        want = {"dialout", "uucp"}
        if env.uid != 0 and env.groups is not None and not want & set(env.groups):
            add(Check("USB permission", BAD, "Your user can't open serial ports.",
                      "sudo usermod -aG dialout $USER, then log out and back in."))
        else:
            add(Check("USB permission", OK, "Your user can open serial ports."))
        if "brltty" in procs or env.exists("/usr/lib/udev/rules.d/85-brltty.rules"):
            add(Check("brltty", WARN, "brltty (a braille screen reader) grabs CH340 boards on "
                      "Ubuntu, so they vanish a second after you plug them in.",
                      "If you don't use a braille display: sudo apt remove brltty"))
        if "ModemManager" in procs:
            add(Check("ModemManager", WARN, "ModemManager pokes new serial ports and can "
                      "break uploads.", "sudo systemctl stop ModemManager"))
    clones = sorted({d.chip for d in env.devices if getattr(d, "chip", "")})
    for chip in clones:
        if chip.startswith("CH34") and env.platform == "darwin":
            add(Check(f"{chip} driver", INFO, f"Found a board with a {chip} USB chip.",
                      "macOS has a driver built in. If uploads still fail, install WCH's "
                      "CH34x driver from wch-ic.com."))
        elif env.platform.startswith("win"):
            add(Check(f"{chip} driver", INFO, f"Found a board with a {chip} USB chip.",
                      f"If it has no COM port in Device Manager, install the {chip} driver "
                      "from the chip maker's site."))
    if env.devices:
        names = "; ".join(d.words() for d in env.devices[:3])
        add(Check("Boards", OK, f"Found {len(env.devices)}: {names}"))
    else:
        add(Check("Boards", INFO, "No board is plugged in right now.",
                  "Plug one in with a USB cable that carries data (some only charge)."))
    return checks


def summary(checks):
    bad = [c for c in checks if c.status == BAD]
    warn = [c for c in checks if c.status == WARN]
    if bad:
        return f"{len(bad)} thing{'s' if len(bad) > 1 else ''} to fix before flashing."
    if warn:
        return f"Ready for some boards. {len(warn)} thing{'s' if len(warn) > 1 else ''} to " \
               "set up for the rest."
    return "Everything looks good. Plug a board in and flash away."


def which(name):
    return shutil.which(name)
