# Parts list (bill of materials) for a pin plan: every part, every resistor
# the wiring notes ask for, power, a breadboard and roughly how many jumper
# wires, so a kid can buy or gather everything before building.

from dataclasses import dataclass


from .pins import PARTS


@dataclass
class Item:
    name: str
    qty: int
    why: str = ""


# extra pieces each part needs, beyond itself (qty 0: one for the whole build)
EXTRAS = {
    "led": [("220 Ω resistor", 1, "keeps the LED from burning out")],
    "light": [("10 kΩ resistor", 1, "makes a voltage the board can read")],
    "dht11": [("10 kΩ resistor", 1, "pull-up on the data wire")],
    "neopixel": [("330 Ω resistor", 1, "protects the first LED's data pin"),
                 ("1000 µF capacitor", 1, "across the strip's 5 V and GND")],
    "motor": [("DC motor", 1, "the motor the driver turns"),
              ("Battery pack (6 to 12 V)", 0, "motors need more power than USB gives")],
}
# wires that go to power or GND, per part (signal wires are counted from the plan)
POWER_WIRES = {"led": 1, "button": 1, "knob": 2, "light": 2, "servo": 2, "buzzer": 1,
               "sonar": 2, "dht11": 2, "oled": 2, "neopixel": 2, "motor": 2, "relay": 2}


def parts_list(plan):
    """[Item] for a PinPlan, most important first."""
    board = plan.board
    items = {}

    def add(name, qty, why=""):
        # qty 0 means "one shared by every part that needs it"
        if qty == 0:
            if name not in items:
                items[name] = Item(name, 1, why)
            return
        if name in items:
            items[name].qty += qty
        else:
            items[name] = Item(name, qty, why)

    add(board.name, 1, "the brain")
    add("USB cable for the board", 1, "make sure it carries data, not only charging")
    for part_id, _var, _label in plan.parts:
        add(PARTS[part_id].name, 1)
    for part_id, _var, _label in plan.parts:
        for name, qty, why in EXTRAS.get(part_id, ()):
            add(name, qty, why)
    if board.volts < 4 and any(PARTS[p].five_volt_out for p, _, _ in plan.parts):
        n = sum(1 for p, _, _ in plan.parts if PARTS[p].five_volt_out)
        add("1 kΩ resistor", n, "voltage divider: 5 V echo down to 3.3 V")
        add("2 kΩ resistor", n, "voltage divider: 5 V echo down to 3.3 V")
    hungry = [p for p, _, _ in plan.parts if PARTS[p].needs_own_power and p != "motor"]
    if len(hungry) >= 2 or "neopixel" in hungry:
        add("5 V power supply (2 A or more)", 1, "servos and LED strips can reset the board "
                                                 "if they share its USB power")
    signal = len(plan.rows)
    power = sum(POWER_WIRES.get(p, 1) for p, _, _ in plan.parts)
    if plan.parts:
        add("Breadboard (half size or bigger)", 1)
        add("Jumper wires", signal + power + 2, f"{signal} signal, {power} power, 2 spare")
    return list(items.values())


def markdown(plan):
    lines = [f"Parts for {plan.board.name}", "", "| Qty | Part | Why |", "|---|---|---|"]
    for item in parts_list(plan):
        lines.append(f"| {item.qty} | {item.name} | {item.why} |")
    return "\n".join(lines)


def csv_text(plan):
    def cell(text):
        text = str(text)
        return '"' + text.replace('"', '""') + '"' if any(c in text for c in ',"\n') else text
    rows = ["qty,part,why"] + [f"{i.qty},{cell(i.name)},{cell(i.why)}" for i in parts_list(plan)]
    return "\n".join(rows) + "\n"



