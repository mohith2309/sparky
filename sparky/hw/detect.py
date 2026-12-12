# Find boards that are plugged in: serial ports (by USB id) and UF2
# bootloader drives (by the INFO_UF2.TXT file every one of them has).

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import boards as B
from .uf2 import parse_info_txt


@dataclass
class Device:
    kind: str                       # "serial" or "drive"
    address: str                    # /dev/ttyACM0, COM4, or a mount point
    title: str
    vid: int = 0
    pid: int = 0
    serial_number: str = ""
    mode: str = "app"               # "app" (running a program) or "boot" (bootloader)
    candidates: list = field(default_factory=list)   # [Board]
    chip: str = ""                  # a USB-serial chip, when it's a clone
    info: dict = field(default_factory=dict)          # INFO_UF2.TXT

    def board(self):
        """The one board this must be, or None when it could be several."""
        return self.candidates[0] if len(self.candidates) == 1 else None

    def words(self):
        if self.kind == "drive":
            name = self.board().name if self.board() else self.info.get("Model", "a UF2 board")
            return f"{name}, ready for a UF2 file ({self.address})"
        if self.board():
            extra = " in bootloader mode" if self.mode == "boot" else ""
            return f"{self.board().name}{extra} on {short_port(self.address)}"
        if self.candidates:
            names = [b.name for b in self.candidates[:3]]
            names = ", ".join(names[:-1]) + " or " + names[-1]
            if len(self.candidates) > 3:
                names = names.replace(" or ", ", ") + " or another"
            via = f" with a {self.chip} chip" if self.chip else ""
            return f"{names}{via} on {short_port(self.address)} (pick which)"
        if self.chip:
            return f"A board with a {self.chip} chip on {short_port(self.address)} (pick which)"
        return f"Something on {short_port(self.address)}"


def short_port(address):
    return address.replace("/dev/cu.", "").replace("/dev/tty.", "").replace("/dev/", "")


def serial_devices(list_ports=None):
    """Serial devices that look like boards. `list_ports` can be swapped for tests."""
    if list_ports is None:
        try:
            from serial.tools import list_ports as lp
        except ImportError:
            return []
        list_ports = lp.comports
    out = []
    for port in list_ports():
        vid, pid = getattr(port, "vid", None), getattr(port, "pid", None)
        if vid is None or pid is None:
            continue         # Bluetooth and built-in ports have no USB id
        address = port.device
        if sys.platform == "darwin" and address.startswith("/dev/tty."):
            address = "/dev/cu." + address[len("/dev/tty."):]   # cu doesn't wait for carrier
        found = B.matches(vid, pid)
        dev = Device("serial", address, getattr(port, "description", "") or address, vid, pid,
                     getattr(port, "serial_number", "") or "")
        dev.candidates = [board for board, _ in found]
        dev.mode = "boot" if any(mode == "boot" for _, mode in found) else "app"
        dev.chip = B.CLONE_CHIPS.get((vid, pid), "")
        if found or dev.chip:
            out.append(dev)
    out.sort(key=lambda d: (d.board() is None, d.address))
    return out


def mount_roots():
    """Folders where removable drives appear on this computer."""
    if sys.platform.startswith("win"):
        import string
        return [Path(f"{letter}:\\") for letter in string.ascii_uppercase[3:]]
    if sys.platform == "darwin":
        return [Path("/Volumes")]
    user = os.environ.get("USER") or ""
    roots = [Path("/media") / user, Path("/run/media") / user, Path("/media"), Path("/mnt")]
    return [r for r in roots if str(r) not in ("/media/", "/run/media/")]


def uf2_drives(roots=None):
    """Mounted UF2 bootloader drives, each matched to a board when we can."""
    roots = mount_roots() if roots is None else [Path(r) for r in roots]
    seen, out = set(), []
    for root in roots:
        try:
            if (root / "INFO_UF2.TXT").is_file():
                candidates = [root]
            elif root.is_dir():
                candidates = [p for p in root.iterdir() if p.is_dir()]
            else:
                continue
        except OSError:
            continue
        for mount in candidates:
            info_file = mount / "INFO_UF2.TXT"
            try:
                if not info_file.is_file() or mount.resolve() in seen:
                    continue
                info = parse_info_txt(info_file.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            seen.add(mount.resolve())
            dev = Device("drive", str(mount), mount.name, mode="boot", info=info)
            board_id = info.get("Board-ID", "")
            model = info.get("Model", "")
            dev.candidates = [b for b in B.BOARDS if b.uf2_drive and
                              (board_id.startswith(b.uf2_drive) or b.uf2_drive in model)]
            # Pico and Pico W share one bootloader and one chip, so for a UF2
            # flash they are the same board
            if len({b.family for b in dev.candidates}) == 1:
                dev.candidates = dev.candidates[:1]
            out.append(dev)
    return out


def scan(list_ports=None, roots=None):
    """Everything plugged in, bootloader drives first (they're waiting for you)."""
    return uf2_drives(roots) + serial_devices(list_ports)
