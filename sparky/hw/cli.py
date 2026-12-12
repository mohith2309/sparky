# `python -m sparky flash|boards|devices|pins|uf2|ideas|new|bom|diagram|doctor|files`: Sparky 4.0's hardware
# tools without a window, for scripts, classrooms and tests.

import argparse
import sys
from pathlib import Path

from . import boards as B
from . import bom, detect, diagram, doctor, firmware, pins, project, sim, templates, uf2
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


def cmd_ideas(_args):
    for idea in templates.IDEAS:
        stars = "●" * idea.level + "○" * (3 - idea.level)
        print(f"{idea.id:12} {stars}  {idea.name:16} {idea.blurb}")


def cmd_new(args):
    idea = templates.get(args.idea)
    build = project.from_idea(idea, args.board)
    out = build.save(Path(args.out or idea.id))
    plan = build.plan()
    print(f"Started {idea.name} on {plan.board.name}: {out}")
    print(plan.table())
    for e in plan.errors:
        print("STOP:", e)


def _build_from(args):
    if args.build:
        return project.load(args.build)
    if not (args.board and args.parts):
        raise SystemExit("Give a .sparkbuild file, or --board and --parts.")
    return project.Build(board=args.board,
                         parts=[p.strip() for p in args.parts.split(",") if p.strip()])


def _plan_from(args):
    return _build_from(args).plan()


def cmd_sim(args):

    plan = _plan_from(args)
    code = Path(args.code).read_text(encoding="utf-8") if args.code else None
    board = sim.Simulator(plan, code=code, speed=0)
    for item in args.set or ():
        name, _, value = item.partition("=")
        var, _, what = name.partition(".")
        if not what and var in board.inputs:
            what = next(iter(board.inputs[var]))
        if var not in board.inputs or what not in board.inputs[var]:
            choices = ", ".join(f"{v}.{k}" for v, d in board.inputs.items() for k in d)
            raise SystemExit(f"No input '{name}'. " + (f"Try: {choices}" if choices else
                                                         "This build has no inputs to set."))
        old = board.inputs[var][what]
        board.set_input(var, what, value.lower() in ("1", "true", "yes", "on")
                        if isinstance(old, bool) else float(value) if "." in value else int(value))
    if board.note:
        print(board.note)
    snap = board.run_for(args.ms)
    for line in snap.printed[-args.lines:]:
        print("  |", line)
    print(f"After {snap.ms / 1000:g} pretend seconds:")
    for line in sim.describe(snap):
        print("  " + line)
    if snap.error:
        print("The code stopped with an error:\n  " + snap.error.replace("\n", "\n  "))
        sys.exit(1)


def cmd_sheet(args):
    from . import sheet
    out = sheet.save(_build_from(args), args.out or "build-sheet.html", lang=args.lang)
    print(f"Build sheet: {out} (open it in a browser and print it)")


def cmd_bom(args):
    plan = _plan_from(args)
    print(bom.csv_text(plan) if args.csv else bom.markdown(plan))


def cmd_diagram(args):
    plan = _plan_from(args)
    out = diagram.save(plan, args.out or "wiring.svg", dark=args.dark)
    print(f"Wiring diagram: {out}")


def cmd_doctor(_args):
    checks = doctor.examine(doctor.real_env(detect.scan()))
    marks = {doctor.OK: "✓", doctor.WARN: "!", doctor.BAD: "✗", doctor.INFO: "·"}
    for c in checks:
        print(f"{marks[c.status]} {c.name}: {c.says}")
        if c.fix:
            print(f"    fix: {c.fix}")
    print(doctor.summary(checks))
    sys.exit(1 if any(c.status == doctor.BAD for c in checks) else 0)


def cmd_files(args):
    import serial
    from .boardfs import BoardFiles, size_words
    from .repl import RawRepl
    port = serial.Serial(args.port, 115200, timeout=0.05)
    repl = RawRepl(port)
    repl.enter()
    files = BoardFiles(repl)
    try:
        if args.get:
            Path(Path(args.get).name).write_bytes(files.get(args.get))
            print(f"Copied {args.get} from the board.")
        elif args.rm:
            files.rm(args.rm)
            print(f"Deleted {args.rm} from the board.")
        else:
            if args.info:
                from .boardfs import info_words
                for label, words in info_words(files.info()) or [("Board", "didn't say")]:
                    print(f"{label:12} {words}")
                return
            for name, size, is_dir in files.ls(args.path):
                print(f"{name}/" if is_dir else f"{name:30} {size_words(size)}")
            total, free = files.df()
            print(f"{size_words(free)} free of {size_words(total)}")
    finally:
        repl.leave(reset=False)
        port.close()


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
    sub.add_parser("ideas", help="project ideas to start from").set_defaults(fn=cmd_ideas)
    n = sub.add_parser("new", help="start a build from an idea")
    n.add_argument("idea")
    n.add_argument("--board")
    n.add_argument("--out")
    n.set_defaults(fn=cmd_new)
    for name, fn, text in (("bom", cmd_bom, "the parts list for a build"),
                           ("diagram", cmd_diagram, "draw the wiring as SVG"),
                           ("sim", cmd_sim, "try a build on a pretend board"),
                           ("sheet", cmd_sheet, "a printable build sheet (HTML)")):
        c = sub.add_parser(name, help=text)
        c.add_argument("build", nargs="?", help="a .sparkbuild file")
        c.add_argument("--board")
        c.add_argument("--parts")
        if name == "bom":
            c.add_argument("--csv", action="store_true")
        elif name == "diagram":
            c.add_argument("--out")
            c.add_argument("--dark", action="store_true")
        elif name == "sim":
            c.add_argument("--ms", type=int, default=3000, help="pretend milliseconds to run")
            c.add_argument("--set", nargs="*", metavar="INPUT=VALUE",
                           help="e.g. knob1=1000 sonar1.cm=12 button1=yes")
            c.add_argument("--code", help="run this main.py instead of Sparky's")
            c.add_argument("--lines", type=int, default=6, help="printed lines to show")
        else:
            c.add_argument("--out")
            c.add_argument("--lang", choices=("auto", "arduino", "python"), default="auto")
        c.set_defaults(fn=fn)
    sub.add_parser("doctor", help="why won't my board show up?").set_defaults(fn=cmd_doctor)
    fl = sub.add_parser("files", help="files on a MicroPython board")
    fl.add_argument("port")
    fl.add_argument("path", nargs="?", default="/")
    fl.add_argument("--get", metavar="NAME")
    fl.add_argument("--rm", metavar="NAME")
    fl.add_argument("--info", action="store_true", help="what the board says about itself")
    fl.set_defaults(fn=cmd_files)
    args = parser.parse_args(argv)
    try:
        args.fn(args)
    except (KeyError, firmware.FirmwareError, uf2.UF2Error, project.BuildError,
            sim.SimError) as err:
        raise SystemExit(str(err).strip("'\""))


HW_COMMANDS = ("boards", "devices", "flash", "pins", "uf2", "ideas", "new", "bom", "diagram",
               "doctor", "files", "sim", "sheet")
