# Wiring diagram as SVG, drawn from a pin plan with nothing but Python.
#
# The board sits on the left with only the pins this build uses, every part
# is a card on the right, and each wire is a curve in a colour that means
# something: red for power, near-black for ground, a calm palette for signals.
# Plain SVG, so it shows in the IDE, prints, and opens in any browser.

from html import escape

from .pins import PARTS

POWER_RED = "#d64545"
GROUND = "#3a3f47"
SIGNALS = ("#2f7fd8", "#2e9e6a", "#8a5cd6", "#1c9aa8", "#d0508f", "#c99a16", "#7a8a2e",
           "#e06c3c", "#4a5fc1", "#a0522d")

# power wires each part needs: "V" is the board's own logic voltage
POWER = {
    "led": ("GND",), "button": ("GND",), "knob": ("V", "GND"), "light": ("V", "GND"),
    "servo": ("5V", "GND"), "buzzer": ("GND",), "sonar": ("5V", "GND"),
    "dht11": ("3V3", "GND"), "oled": ("3V3", "GND"), "neopixel": ("5V", "GND"),
    "motor": ("GND",), "relay": ("5V", "GND"),
}

ROW = 24
CARD_TOP = 34
PIN_TOP = 66            # first board pin, below the board's name
FONT = "font-family=\"Inter, 'Segoe UI', 'DejaVu Sans', sans-serif\""


def short_title(label, limit=30):
    """'Ultrasonic distance sensor (HC-SR04) 1' -> 'Ultrasonic distance sensor 1'."""
    if len(label) <= limit:
        return label
    base, _, rest = label.partition(" (")
    number = rest.rsplit(")", 1)[-1].strip() if rest else ""
    label = f"{base} {number}".strip()
    return label if len(label) <= limit else label[:limit - 1].rstrip() + "…"


def _rail(name, board):
    if name == "V":
        name = "5V" if board.volts >= 4 else "3V3"
    if name == "5V" and board.family.startswith("rp2"):
        return "VBUS"
    return name


def layout(plan):
    """Where everything goes. Returns (board_pins, cards, wires, size) so tests
    can check the drawing without parsing SVG."""
    board = plan.board
    rails, signals = [], []
    cards = []
    for part_id, var, label in plan.parts:
        divider = PARTS[part_id].five_volt_out and board.volts < 4
        terms = [(r.role, r.pin.silk(), "divider" if divider and r.role == "echo" else "signal")
                 for r in plan.rows if r.var == var]
        for p in POWER.get(part_id, ("GND",)):
            rail = _rail(p, board)
            terms.append(("GND" if rail == "GND" else "+" + rail, rail, "power"))
            if rail not in rails:
                rails.append(rail)
        cards.append({"var": var, "title": short_title(label), "part_id": part_id,
                      "terms": terms})
    for row in plan.rows:
        if row.pin.silk() not in signals:
            signals.append(row.pin.silk())
    order = [r for r in ("5V", "VBUS", "3V3") if r in rails] + signals + \
            (["GND"] if "GND" in rails else [])
    board_pins = {name: PIN_TOP + i * ROW for i, name in enumerate(order)}

    y = 20
    for card in cards:
        card["y"] = y
        card["h"] = CARD_TOP + len(card["terms"]) * ROW
        y += card["h"] + 18
    height = max(y, PIN_TOP + len(order) * ROW + 12, 160)

    wires, colour = [], 0
    for card in cards:
        for i, (role, pin, kind) in enumerate(card["terms"]):
            if kind == "power":
                c = GROUND if pin == "GND" else POWER_RED
            else:
                c = SIGNALS[colour % len(SIGNALS)]
                colour += 1
            wires.append({"from": pin, "y1": board_pins[pin], "to": card["var"], "role": role,
                          "y2": card["y"] + CARD_TOP + i * ROW + 12, "colour": c,
                          "kind": kind})
    return board_pins, cards, wires, (780, height)


def svg(plan, dark=False):
    board_pins, cards, wires, (width, height) = layout(plan)
    bg, card_bg, ink, muted, line = (("#16181c", "#202329", "#e8e6e3", "#9aa0a8", "#33373e")
                                     if dark else
                                     ("#fbfaf8", "#ffffff", "#1f2328", "#6b7280", "#e2ded8"))
    board_h = PIN_TOP - 20 + max(1, len(board_pins)) * ROW
    bx, bw = 24, 210
    cx, cw = 520, 236
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
           f'viewBox="0 0 {width} {height}" {FONT}>',
           f'<rect width="{width}" height="{height}" fill="{bg}"/>',
           f'<rect x="{bx}" y="20" width="{bw}" height="{board_h}" rx="12" fill="#1f5f52"/>',
           f'<text x="{bx + 16}" y="42" font-size="14" font-weight="600" fill="#ffffff">'
           f'{escape(plan.board.name)}</text>']
    for name, y in board_pins.items():
        out.append(f'<rect x="{bx + bw - 64}" y="{y - 9}" width="56" height="18" rx="4" '
                   f'fill="#ffffff" fill-opacity="0.14"/>')
        out.append(f'<text x="{bx + bw - 36}" y="{y + 4}" font-size="11" text-anchor="middle" '
                   f'fill="#ffffff">{escape(name)}</text>')
        out.append(f'<circle cx="{bx + bw}" cy="{y}" r="4" fill="#e9c46a"/>')
    for w in wires:
        y1 = w["y1"]
        x1, x2 = bx + bw + 4, cx - 4
        mid = (x1 + x2) / 2
        out.append(f'<path d="M{x1},{y1} C{mid},{y1} {mid},{w["y2"]} {x2},{w["y2"]}" '
                   f'fill="none" stroke="{w["colour"]}" stroke-width="2.5" '
                   f'stroke-linecap="round"/>')
    for card in cards:
        y = card["y"]
        out.append(f'<rect x="{cx}" y="{y}" width="{cw}" height="{card["h"]}" rx="10" '
                   f'fill="{card_bg}" stroke="{line}"/>')
        out.append(f'<text x="{cx + 14}" y="{y + 22}" font-size="13" font-weight="600" '
                   f'fill="{ink}">{escape(card["title"])}</text>')
        for i, (role, pin, kind) in enumerate(card["terms"]):
            ty = y + CARD_TOP + i * ROW + 12
            colour = next(w["colour"] for w in wires
                          if w["to"] == card["var"] and w["role"] == role and w["from"] == pin)
            out.append(f'<circle cx="{cx}" cy="{ty}" r="4" fill="{colour}"/>')
            out.append(f'<text x="{cx + 14}" y="{ty + 4}" font-size="12" fill="{ink}">'
                       f'{escape(role)}</text>')
            tip = f"to {pin} via 1k/2k divider" if kind == "divider" else f"to {pin}"
            out.append(f'<text x="{cx + cw - 14}" y="{ty + 4}" font-size="11" '
                       f'text-anchor="end" fill="{"#b7791f" if kind == "divider" else muted}">'
                       f'{escape(tip)}</text>')
    if not cards:
        out.append(f'<text x="{cx}" y="60" font-size="13" fill="{muted}">'
                   'Add a part to see its wires.</text>')
    out.append("</svg>")
    return "\n".join(out)


def save(plan, path, dark=False):
    from pathlib import Path
    Path(path).write_text(svg(plan, dark), encoding="utf-8")
    return path
