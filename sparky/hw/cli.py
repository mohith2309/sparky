# `python -m sparky flash|boards|devices|pins|uf2 ...`: Sparky 4.0's hardware
# tools without a window, for scripts, classrooms and tests.

import argparse
import sys
from pathlib import Path

from . import boards as B
from . import detect, firmware, pins, uf2
from .plan import make_plan
from .run import Hooks, run_plan


def _board_or_detect(board_id, device):
    if board_id:
        return B.get(board_id)
    if device is not None and device.board() is not None:
        return device.board()
    raise SystemExit("Say which board with --board (see: python -m sparky boards).")


def _pick_device(port):
    found = detect.scan()
    if port:
        for dev in found:
            if dev.address == port:
                return dev
        return port
    if len(found) == 1:
        return found[0]
    return None


def cmd_boards(_args):
    for b in B.BOARDS:
        print(f"{b.id:15} {b.name:26} {b.volts:.1f} V  {', '.join(b.methods)}")


def cmd_devices(_args):
    found = detect.scan()
    if not found:
        print("No boards found. Plug one in with a data USB cable (some cables only charge).")
    for dev in found:
        print(f"{dev.address:28} {dev.words()}")


def cmd_flash(args):
    target = _pick_device(args.port)
    board = _board_or_detect(args.board, target if not isinstance(target, str) else None)
    offset = int(args.offset, 0) if args.offset else None
    plan = make_plan(board, Path(args.file), target, erase=args.erase, offset=offset,
                     main_name=args.name)
    print(plan.words())
    if args.dry_run or not plan.ok:
        sys.exit(0 if plan.ok else 1)
    if plan.warnings and not args.yes:
        if input("Go ahead? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Nothing was flashed.")
            sys.exit(1)
    result = run_plan(plan, Hooks(log=print))
    print(result.message)
    sys.exit(0 if result.ok else 1)


def cmd_pins(args):
    fixed = dict(item.split("=", 1) for item in args.fix or [])
    plan = pins.plan_pins(args.board, [p.strip() for p in args.parts.split(",") if p.strip()],
                          fixed)
    print(plan.table())
    for e in plan.errors:
        print("STOP:", e)
    if args.arduino:
        Path(args.arduino).write_text(pins.arduino_code(plan), encoding="utf-8")
        print(f"Arduino sketch: {args.arduino}")
    if args.micropython:
        code = pins.micropython_code(plan)
        if code is None:
            print(f"{plan.board.name} can't run MicroPython.")
        else:
            Path(args.micropython).write_text(code, encoding="utf-8")
            print(f"MicroPython: {args.micropython}")
    if plan.libraries():
        print("Arduino libraries to install:", ", ".join(plan.libraries()))
    sys.exit(0 if plan.ok else 1)


def cmd_uf2(args):
    path = Path(args.file)
    if args.make:
        board = B.get(args.make)
        if not board.uf2_family:
            raise SystemExit(f"{board.name} doesn't use UF2 files.")
        base = int(args.base, 0) if args.base else (0x10000000 if board.family.startswith("rp2")
                                                    else 0)
        out = Path(args.out or path.with_suffix(".uf2"))
        out.write_bytes(uf2.from_bin(path.read_bytes(), base, board.uf2_family))
        print(f"Wrote {out} ({uf2.read(out.read_bytes()).describe()})")
        return
    fw = firmware.inspect(path)
    print(f"{path.name}: {fw.words()}")
    if fw.uf2:
        print("  " + fw.uf2.describe())
    if fw.esp_chip:
        print(f"  made for {fw.esp_chip}")
    for p in fw.problems:
        print("  problem:", p)


def main(argv):
    parser = argparse.ArgumentParser(prog="python -m sparky")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("boards", help="every board Sparky knows").set_defaults(fn=cmd_boards)
    sub.add_parser("devices", help="boards plugged in right now").set_defaults(fn=cmd_devices)
    f = sub.add_parser("flash", help="put a program or firmware on a board")
    f.add_argument("file")
    f.add_argument("--board")
    f.add_argument("--port", help="serial port or UF2 drive folder")
    f.add_argument("--erase", action="store_true", help="ESP: erase everything first")
    f.add_argument("--offset", help="ESP/raw .bin: where to write (e.g. 0x10000)")
    f.add_argument("--name", default="main.py", help="MicroPython: the name on the board")
    f.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    f.add_argument("--yes", action="store_true", help="don't ask about warnings")
    f.set_defaults(fn=cmd_flash)
    p = sub.add_parser("pins", help="plan pins and make starter code")
    p.add_argument("--board", required=True)
    p.add_argument("--parts", required=True, help="e.g. led,button,servo")
    p.add_argument("--fix", nargs="*", help="choose pins yourself, e.g. servo1.signal=9")
    p.add_argument("--arduino", help="write the Arduino sketch here")
    p.add_argument("--micropython", help="write main.py here")
    p.set_defaults(fn=cmd_pins)
    u = sub.add_parser("uf2", help="look inside firmware, or make a UF2 from a .bin")
    u.add_argument("file")
    u.add_argument("--make", metavar="BOARD", help="wrap a .bin as UF2 for this board")
    u.add_argument("--base", help="start address (default: the board's flash)")
    u.add_argument("--out")
    u.set_defaults(fn=cmd_uf2)
    args = parser.parse_args(argv)
    try:
        args.fn(args)
    except (KeyError, firmware.FirmwareError, uf2.UF2Error) as err:
        raise SystemExit(str(err).strip("'\""))


HW_COMMANDS = ("boards", "devices", "flash", "pins", "uf2")
