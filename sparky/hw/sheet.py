# Build sheet: one printable page with everything a build needs, for a desk,
# a classroom or the fridge. The wiring drawing, the parts to gather, a
# step-by-step wiring list with a tick box per wire, the careful notes and
# the code. Plain HTML with the drawing inside it, so it opens in any browser
# and prints on A4 or Letter with no internet.

import html
from pathlib import Path

from . import boards as B
from . import bom, diagram, templates
from .pins import PARTS, arduino_code, micropython_code

LEVELS = {1: "Easy", 2: "Medium", 3: "Hard"}

CSS = """
@page { size: auto; margin: 14mm; }
* { box-sizing: border-box; }
body { font: 11pt/1.5 -apple-system, "Segoe UI", "Helvetica Neue", Arial, sans-serif;
       color: #1d2433; margin: 0 auto; max-width: 820px; padding: 28px; }
header { border-bottom: 2px solid #e8775a; padding-bottom: 12px; margin-bottom: 18px; }
h1 { font-size: 22pt; margin: 0 0 4px; letter-spacing: -0.01em; }
h2 { font-size: 13pt; margin: 22px 0 8px; color: #1d2433; }
.meta { color: #5b6475; margin: 0; }
.pill { display: inline-block; background: #fbe9e3; color: #a3442b; border-radius: 99px;
        padding: 1px 10px; font-size: 9.5pt; margin-right: 6px; }
.drawing { border: 1px solid #e3e6ec; border-radius: 10px; padding: 8px; }
.drawing svg { width: 100%; height: auto; display: block; }
table { border-collapse: collapse; width: 100%; font-size: 10pt; }
th, td { text-align: left; padding: 5px 8px; border-bottom: 1px solid #e3e6ec;
         vertical-align: top; }
th { color: #5b6475; font-weight: 600; }
td.qty { width: 3em; font-variant-numeric: tabular-nums; }
.tick { width: 1.6em; }
.tick span { display: inline-block; width: 12px; height: 12px; border: 1.5px solid #8a93a5;
             border-radius: 3px; }
.careful { background: #fff6e0; border-radius: 8px; padding: 8px 14px; }
.careful li { margin: 3px 0; }
pre { background: #f5f6f9; border-radius: 8px; padding: 12px; font-size: 8.5pt;
      line-height: 1.4; white-space: pre-wrap; word-break: break-word; }
footer { color: #8a93a5; font-size: 9pt; margin-top: 24px; border-top: 1px solid #e3e6ec;
         padding-top: 8px; }
.page-break { break-before: page; }
"""


def pick_language(board, lang="auto"):
    """'arduino' or 'python': what the sheet's code is written in."""
    if lang in ("arduino", "python"):
        return lang
    return "arduino" if B.ARDUINO in board.methods else "python"


def steps(plan):
    """The wiring in the order to do it: power first, then each part's wires."""
    out = [f"Unplug the {plan.board.name} from USB before you wire anything."]
    if plan.parts:
        out.append("Push the board and the parts into the breadboard. Run a red wire from "
                   f"the board's {_volts(plan.board)} pin and a black wire from GND to the "
                   "breadboard's long side rails.")
    for row in plan.rows:
        wire = "wire" if row.role == "signal" else f"{row.role} wire"
        step = f"{row.part}: connect its {wire} to {row.pin.silk()}."
        if row.role == "echo" and PARTS[row.part_id].five_volt_out and plan.board.volts < 4:
            step += (" Put the 1 kΩ and 2 kΩ divider in this wire (1 kΩ from echo to the pin, "
                     "2 kΩ from the pin to GND) so 5 V comes down to 3.3 V.")
        out.append(step)
    for pid, _var, label in plan.parts:
        how = PARTS[pid].power
        if how:
            out.append(f"{label}: {how[0].upper() + how[1:]}.")
    out.append("Check every wire against the drawing, then plug the USB cable back in.")
    return out


def _volts(board):
    return "3V3" if board.volts < 4 else "5V"


def html_sheet(build, lang="auto", drawing=None):
    """The whole sheet as one HTML page. drawing: an image address to use
    instead of the inline SVG (the app's print preview can't show SVG)."""
    plan = build.plan()
    board = plan.board
    idea = templates.BY_ID.get(build.idea)
    lang = pick_language(board, lang)
    code = arduino_code(plan) if lang == "arduino" else micropython_code(plan)
    if code is None:                       # e.g. Python asked for on an Uno
        lang, code = "arduino", arduino_code(plan)
    e = html.escape
    out = ["<!doctype html>", "<html lang='en'><head><meta charset='utf-8'>",
           f"<title>{e(build.name)}: build sheet</title>", f"<style>{CSS}</style></head><body>"]
    pills = [f"<span class='pill'>&nbsp;{e(board.name)}&nbsp;</span>"]
    if idea:
        pills.append(f"<span class='pill'>&nbsp;{LEVELS.get(idea.level, '')}&nbsp;</span>")
    out += ["<header>", f"<h1>{e(build.name)}</h1>",
            f"<p class='meta'>{'&nbsp; '.join(pills)}"
            + (f"&nbsp;&nbsp; {e(idea.blurb)}" if idea else "") + "</p>"]
    if idea:
        out.append(f"<p class='meta'>You'll learn: {e(idea.learn)}.</p>")
    if build.notes:
        out.append(f"<p class='meta'>{e(build.notes)}</p>")
    out.append("</header>")

    if plan.errors:
        out += ["<h2>Fix these first</h2>", "<ul class='careful'>"]
        out += [f"<li>{e(err)}</li>" for err in plan.errors]
        out.append("</ul>")

    out += ["<h2>The wiring</h2>", "<div class='drawing'>", (f"<img src='{e(drawing)}' width='760'>" if drawing
                                                   else _inline_svg(plan)), "</div>"]

    out += ["<h2>What you need</h2>",
            "<table width='100%'><tr><th>Qty</th><th>Part</th><th>Why</th></tr>"]
    for item in bom.parts_list(plan):
        out.append(f"<tr><td class='qty'>{item.qty}</td><td>{e(item.name)}</td>"
                   f"<td>{e(item.why)}</td></tr>")
    out.append("</table>")

    out += ["<h2>Wire it step by step</h2>",
            "<table width='100%'><tr><th class='tick'></th><th>#</th><th>Do this</th></tr>"]
    for n, step in enumerate(steps(plan), 1):
        out.append(f"<tr><td class='tick'><span></span></td><td>{n}</td><td>{e(step)}</td></tr>")
    out.append("</table>")

    if plan.warnings:
        out += ["<h2>Careful</h2>", "<ul class='careful'>"]
        out += [f"<li>{e(w)}</li>" for w in plan.warnings]
        out.append("</ul>")

    if code:
        title = "The code (Arduino)" if lang == "arduino" else "The code (MicroPython, main.py)"
        out += ["<h2 class='page-break'>" + title + "</h2>", f"<pre>{e(code)}</pre>"]
    out += ["<footer>Made with Sparky. Open the .sparkbuild file in Sparky to change it, "
            "try it in the simulator and flash it.</footer>", "</body></html>"]
    return "\n".join(out) + "\n"


def _inline_svg(plan):
    text = diagram.svg(plan)
    if text.startswith("<?xml"):
        text = text.split("?>", 1)[1]
    return text.strip()


def save(build, path, lang="auto"):
    path = Path(path)
    if path.suffix.lower() not in (".html", ".htm"):
        path = path.with_suffix(".html")
    path.write_text(html_sheet(build, lang), encoding="utf-8")
    return path
