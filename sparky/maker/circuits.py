"""Small deterministic educational DC circuit solver.

Wires form electrical nets. Resistors/potentiometers use nodal analysis;
LEDs use a 2 V threshold plus 10 ohm dynamic resistance. This is a teaching
model, not a SPICE replacement or a hardware safety certification.
"""
from dataclasses import dataclass, field
import math

COMPONENTS = {
    'uno': {'name': 'Arduino Uno', 'pins': ['5V', '3V3', 'GND'] + [f'D{i}' for i in range(14)] + [f'A{i}' for i in range(6)]},
    'resistor': {'name': 'Resistor', 'pins': ['1', '2'], 'defaults': {'resistance': 220}},
    'led': {'name': 'LED', 'pins': ['A', 'K']},
    'button': {'name': 'Button', 'pins': ['1', '2'], 'defaults': {'pressed': False}},
    'potentiometer': {'name': 'Potentiometer', 'pins': ['VCC', 'OUT', 'GND'], 'defaults': {'value': 0.5, 'resistance': 10000}},
    'servo': {'name': 'Servo', 'pins': ['VCC', 'SIG', 'GND'], 'defaults': {'angle': 90}},
    'motor': {'name': 'DC motor', 'pins': ['+', '-'], 'defaults': {'resistance': 20}},
    'motor_driver': {'name': 'Motor driver', 'pins': ['VCC', 'VM', 'GND', 'IN1', 'IN2', 'EN', 'OUT1', 'OUT2']},
    'buzzer': {'name': 'Buzzer', 'pins': ['+', '-']},
    'distance_sensor': {'name': 'Distance sensor', 'pins': ['VCC', 'TRIG', 'ECHO', 'GND'], 'defaults': {'value': 100}},
    'photoresistor': {'name': 'Light sensor (LDR)', 'pins': ['1', '2'], 'defaults': {'value': 0.5}},
    'temperature_sensor': {'name': 'Temperature sensor', 'pins': ['VCC', 'OUT', 'GND'], 'defaults': {'value': 25}},
    'rgb_led': {'name': 'RGB LED', 'pins': ['R', 'G', 'B', 'K']},
    'switch': {'name': 'Slide switch', 'pins': ['COM', 'A', 'B'], 'defaults': {'pressed': False}},
    'breadboard': {'name': 'Breadboard', 'pins': [f'{row}{col}' for row in range(1, 11) for col in 'abcde'] + ['+', '-']},
}


RGB_DROPS = {'R': 2.0, 'G': 3.0, 'B': 3.0}     # forward voltages of a common-cathode RGB LED


def tmp36_volts(celsius):
    """TMP36-style analog temperature sensor: 0.5 V at 0 °C, 10 mV per °C, -40 to 125 °C."""
    return 0.5 + 0.01 * max(-40, min(125, celsius))


def ldr_resistance(light):
    """Teaching model of a light-dependent resistor: 1 MΩ dark, 1 kΩ bright (log scale)."""
    return 10 ** (6 - 3 * max(0, min(1, light)))


def pins_for(component):
    return COMPONENTS[component['kind']]['pins']


class UnionFind:
    def __init__(self, points):
        self.parent = {point: point for point in points}

    def find(self, point):
        if self.parent[point] != point:
            self.parent[point] = self.find(self.parent[point])
        return self.parent[point]

    def union(self, a, b):
        self.parent[self.find(b)] = self.find(a)


@dataclass
class CircuitResult:
    voltages: dict = field(default_factory=dict)
    components: dict = field(default_factory=dict)
    diagnostics: list = field(default_factory=list)
    nets: list = field(default_factory=list)

    @property
    def safe_to_run(self):
        return not any(d['severity'] == 'error' for d in self.diagnostics)


def _solve(matrix, rhs):
    """Partial-pivot elimination, kept dependency-free for offline core."""
    n = len(rhs)
    for k in range(n):
        pivot = max(range(k, n), key=lambda i: abs(matrix[i][k]))
        if abs(matrix[pivot][k]) < 1e-14:
            return None
        matrix[k], matrix[pivot] = matrix[pivot], matrix[k]
        rhs[k], rhs[pivot] = rhs[pivot], rhs[k]
        for i in range(k + 1, n):
            factor = matrix[i][k] / matrix[k][k]
            for j in range(k, n):
                matrix[i][j] -= factor * matrix[k][j]
            rhs[i] -= factor * rhs[k]
    answer = [0.0] * n
    for i in range(n - 1, -1, -1):
        answer[i] = (rhs[i] - sum(matrix[i][j] * answer[j] for j in range(i + 1, n))) / matrix[i][i]
    return answer


def simulate(circuit, outputs=None, servo_commands=None):
    outputs, servo_commands = outputs or {}, servo_commands or {}
    result = CircuitResult()
    components = circuit['components']
    points = [(c['id'], pin) for c in components for pin in pins_for(c)]
    if len(points) > 400:
        result.diagnostics.append({'severity': 'error', 'message': 'Simulation supports up to 400 pins per circuit.'})
        return result
    uf = UnionFind(points)
    for wire in circuit['wires']:
        uf.union((wire['from']['componentId'], wire['from']['pin']), (wire['to']['componentId'], wire['to']['pin']))
    for c in components:
        if c['kind'] == 'button' and c['properties'].get('pressed', False):
            uf.union((c['id'], '1'), (c['id'], '2'))
        if c['kind'] == 'switch':   # COM joins A, or B when switched
            uf.union((c['id'], 'COM'), (c['id'], 'B' if c['properties'].get('pressed', False) else 'A'))
        if c['kind'] == 'breadboard':
            for row in range(1, 11):
                for col in 'bcde':
                    uf.union((c['id'], f'{row}a'), (c['id'], f'{row}{col}'))
    groups = {}
    for point in points:
        groups.setdefault(uf.find(point), []).append(point)
    result.nets = [[{'componentId': c, 'pin': p} for c, p in group] for group in groups.values()]
    known = {}

    def diagnostic(severity, message, cid=None):
        result.diagnostics.append({'severity': severity, 'message': message, 'componentId': cid})

    def waits_for_code(led_id):
        """The LED's long leg reaches a board digital pin through one resistor, so code can light it."""
        boards = {c['id'] for c in components if c['kind'] == 'uno'}
        resistors = {c['id'] for c in components if c['kind'] == 'resistor'}
        for member in groups.get(uf.find((led_id, 'A')), []):
            if member[0] in resistors:
                other = (member[0], '2' if member[1] == '1' else '1')
                if any(b in boards and pin.startswith('D') for b, pin in groups.get(uf.find(other), [])):
                    return True
        return False

    def supply(point, value):
        net = uf.find(point)
        if net in known and abs(known[net] - value) > 0.05:
            diagnostic('error', f'Power or output conflict at {point[1]}: {known[net]:g} V connected to {value:g} V.', point[0])
        else:
            known[net] = value

    for c in components:
        if c['kind'] == 'uno':
            for pin, value in {'GND': 0, '5V': 5, '3V3': 3.3}.items():
                supply((c['id'], pin), value)
            for pin, value in {**c['properties'].get('outputs', {}), **outputs.get(c['id'], {})}.items():
                if pin in pins_for(c) and pin not in ('GND', '5V', '3V3'):
                    supply((c['id'], pin), max(0, min(5, value)))
    if not result.safe_to_run:
        return result
    branches = []

    def sensor_powered(c):
        vcc, gnd = known.get(uf.find((c['id'], 'VCC'))), known.get(uf.find((c['id'], 'GND')))
        return vcc is not None and gnd is not None and vcc - gnd >= 2.7
    diodes = []      # (key, anode net, cathode net, forward volts), 10 ohms when conducting

    def branch(c, p1, p2, resistance, drop=0):
        resistance = max(0.01, min(1e9, resistance))
        branches.append((uf.find((c['id'], p1)), uf.find((c['id'], p2)), resistance, drop))

    for c in components:
        props, kind = c['properties'], c['kind']
        if kind in ('resistor', 'motor'):
            if props.get('resistance', 220) <= 0:
                diagnostic('error', 'Resistance must be greater than zero.', c['id'])
                continue
            branch(c, '1' if kind == 'resistor' else '+', '2' if kind == 'resistor' else '-', props.get('resistance', 220 if kind == 'resistor' else 20))
        elif kind == 'photoresistor':
            branch(c, '1', '2', ldr_resistance(props.get('value', 0.5)))
        elif kind == 'potentiometer':
            v = max(0, min(1, props.get('value', 0.5)))
            r = max(1, props.get('resistance', 10000))
            branch(c, 'VCC', 'OUT', r * (1 - v))
            branch(c, 'OUT', 'GND', r * v)
        elif kind == 'led':
            diodes.append((c['id'], uf.find((c['id'], 'A')), uf.find((c['id'], 'K')), 2))
        elif kind == 'rgb_led':
            diodes.extend((f"{c['id']}:{pin}", uf.find((c['id'], pin)), uf.find((c['id'], 'K')), drop)
                          for pin, drop in RGB_DROPS.items())
        elif kind == 'temperature_sensor' and sensor_powered(c):
            branch(c, 'OUT', 'GND', 100, tmp36_volts(props.get('value', 25)))
    def solve_voltages():
        # A diode-active-set solve for the supported simple DC circuits.
        voltages, active = dict(known), set()
        for _ in range(12):
            working = branches + [(a, k, 10, drop) for key, a, k, drop in diodes if key in active]
            connected = set(known)
            while True:
                before = len(connected)
                for a, b, _, _ in working:
                    if a in connected or b in connected:
                        connected.update((a, b))
                if len(connected) == before:
                    break
            unknown = sorted(connected - set(known))
            if len(unknown) > 200:
                diagnostic('error', 'This teaching solver supports up to 200 unknown electrical nets.')
                return None
            index = {net: i for i, net in enumerate(unknown)}
            matrix = [[0.0] * len(unknown) for _ in unknown]
            rhs = [0.0] * len(unknown)
            for a, b, r, drop in working:
                if a not in connected or b not in connected or a == b:
                    continue
                conductance = 1 / r
                for node, other, direction in ((a, b, 1), (b, a, -1)):
                    if node not in index:
                        continue
                    i = index[node]
                    matrix[i][i] += conductance
                    rhs[i] += direction * drop * conductance
                    if other in index:
                        matrix[i][index[other]] -= conductance
                    else:
                        rhs[i] += known[other] * conductance
            solved = _solve(matrix, rhs)
            voltages = dict(known)
            if solved is not None:
                voltages.update(zip(unknown, solved))
            next_active = {key for key, a, k, drop in diodes if voltages.get(a, 0) - voltages.get(k, 0) >= drop - 1e-8}
            if next_active == active:
                break
            active = next_active
        return voltages

    voltages = solve_voltages()
    if voltages is None:
        return result
    # Sample inputs before any driver drives a load. Chained/feedback drivers
    # are outside this one-stage teaching model, so reject them explicitly.
    drivers = [c for c in components if c['kind'] == 'motor_driver']
    driver_outputs = {uf.find((c['id'], p)) for c in drivers for p in ('OUT1', 'OUT2')}
    driver_states = {}
    for c in drivers:
        state = {'kind': 'motor_driver', 'powered': False, 'enabled': False,
                 'mode': 'unpowered', 'direction': 0, 'dutyCycle': 0}
        driver_states[c['id']] = state
        if any(uf.find((c['id'], p)) in driver_outputs for p in ('VCC', 'VM', 'GND', 'IN1', 'IN2', 'EN')):
            diagnostic('error', 'Driver outputs cannot feed driver power or control pins in this teaching model.', c['id'])
            continue
        get = lambda pin: voltages.get(uf.find((c['id'], pin)))
        vcc, vm, gnd = get('VCC'), get('VM'), get('GND')
        if not (gnd is not None and abs(gnd) < 0.05 and vcc is not None and vm is not None
                and 4.5 <= vcc - gnd <= 5.5 and 4.5 <= vm - gnd <= 5.5):
            diagnostic('warning', 'Motor driver needs VCC and VM at 5 V and a common GND. This model supports 5 V motors only.', c['id'])
            continue
        state.update(powered=True, mode='coast')
        enable = get('EN')
        if enable is None or not 0 <= enable - gnd <= 5.5:
            diagnostic('warning', 'Wire EN to a defined 0–5 V control; a floating enable coasts.', c['id'])
            continue
        duty = max(0, min(1, (enable - gnd) / 5))
        state['dutyCycle'] = duty
        if duty == 0:
            continue  # High-impedance outputs, rather than forced zero volts.
        inputs = [get('IN1'), get('IN2')]
        if any(v is None or not (0 <= v - gnd <= 1.5 or 3 <= v - gnd <= 5.5) for v in inputs):
            diagnostic('warning', 'Wire IN1 and IN2 to defined low or high controls; floating or ambiguous inputs coast.', c['id'])
            continue
        direction = int(inputs[0] - gnd >= 3) - int(inputs[1] - gnd >= 3)
        state.update(enabled=True, direction=direction,
                     mode='forward' if direction > 0 else 'reverse' if direction < 0 else 'brake')
        drive = (vm - gnd) * duty
        supply((c['id'], 'OUT1'), gnd + (drive if direction > 0 else 0))
        supply((c['id'], 'OUT2'), gnd + (drive if direction < 0 else 0))
    if any(c['kind'] in ('motor', 'motor_driver') for c in components):
        diagnostic('info', 'Motor teaching model: ideal 5 V driver, averaged PWM, resistive current and normalized signed speed. No inertia, back-EMF, torque, heat or battery sag; coast/brake are electrical modes, not stopping-distance predictions.')
    if not result.safe_to_run:
        return result
    if drivers:
        voltages = solve_voltages()
        if voltages is None:
            return result
    for point in points:
        result.voltages[f'{point[0]}:{point[1]}'] = voltages.get(uf.find(point))

    def voltage(c, pin):
        return voltages.get(uf.find((c['id'], pin)))

    def powered(c):
        high, low = voltage(c, 'VCC'), voltage(c, 'GND')
        ok = high is not None and low is not None and 4.5 <= high - low <= 5.5
        if not ok:
            diagnostic('warning', 'Connect VCC to 5 V and GND to ground.', c['id'])
        return ok

    for c in components:
        kind = c['kind']
        state = {'kind': kind}
        if kind == 'rgb_led':
            k, channels = voltage(c, 'K'), {}
            for pin, drop in RGB_DROPS.items():
                a = voltage(c, pin)
                current = max(0, (a - k - drop) / 10) if a is not None and k is not None else 0
                channels[pin] = {'lit': current > 0.0005, 'currentMA': round(current * 1000, 3)}
                if current > 0.025:
                    diagnostic('error', f'RGB LED {pin} current exceeds 25 mA. Add or increase a series resistor.', c['id'])
            state.update(channels=channels, lit=any(ch['lit'] for ch in channels.values()))
            if k is None:
                diagnostic('warning', 'RGB LED needs its K (common cathode) connected to ground.', c['id'])
        elif kind == 'temperature_sensor':
            powered = sensor_powered(c)
            state.update(temperature=max(-40, min(125, c['properties'].get('value', 25))), powered=powered,
                         voltage=voltage(c, 'OUT') if powered else None)
            if not powered:
                diagnostic('warning', 'Temperature sensor needs VCC to 5V (or 3.3V) and GND to ground.', c['id'])
        elif kind == 'switch':
            state['position'] = 'B' if c['properties'].get('pressed', False) else 'A'
        if kind == 'led':
            a, k = voltage(c, 'A'), voltage(c, 'K')
            current = max(0, (a - k - 2) / 10) if a is not None and k is not None else 0
            state.update(lit=current > 0.0005, currentMA=round(current * 1000, 3))
            if current > 0.025:
                diagnostic('error', 'LED current exceeds 25 mA. Add or increase a series resistor.', c['id'])
            elif a is None and k is not None and waits_for_code(c['id']):
                # Wired right: the long leg reaches a board pin through a resistor, and that pin is just off for now.
                diagnostic('info', 'LED is off until your code turns its pin on.', c['id'])
            elif a is None or k is None:
                diagnostic('warning', 'LED needs a complete powered path through a resistor.', c['id'])
            elif a - k < -0.5:
                diagnostic('warning', 'LED polarity is reversed; anode A must be above cathode K.', c['id'])
        elif kind == 'resistor':
            a, b = voltage(c, '1'), voltage(c, '2')
            state['currentMA'] = None if a is None or b is None else abs(a - b) / max(0.01, c['properties'].get('resistance', 220)) * 1000
        elif kind == 'servo':
            ok = powered(c)
            command = None
            signal_net = uf.find((c['id'], 'SIG'))
            for board in components:
                if board['kind'] == 'uno':
                    for pin in pins_for(board):
                        if uf.find((board['id'], pin)) == signal_net and f'{board["id"]}:{pin}' in servo_commands:
                            command = servo_commands[f'{board["id"]}:{pin}']
            state.update(powered=ok, angle=max(0, min(180, command if command is not None else c['properties'].get('angle', 90))))
            if command is None:
                diagnostic('info', 'No servo command reaches SIG; holding the configured angle.', c['id'])
        elif kind == 'potentiometer':
            value = voltage(c, 'OUT')
            state['voltage'] = value
        elif kind == 'photoresistor':
            light = max(0, min(1, c['properties'].get('value', 0.5)))
            state.update(light=light, resistance=ldr_resistance(light))
        elif kind == 'motor':
            a, b = voltage(c, '+'), voltage(c, '-')
            delta = None if a is None or b is None else a - b
            state.update(voltage=delta, speed=0 if delta is None else max(-1, min(1, delta / 5)),
                         currentMA=None if delta is None else abs(delta) / max(0.01, c['properties'].get('resistance', 20)) * 1000)
            motor_nets = {uf.find((c['id'], p)) for p in ('+', '-')}
            if any(uf.find((board['id'], p)) in motor_nets for board in components if board['kind'] == 'uno'
                   for p in pins_for(board) if p.startswith(('D', 'A'))):
                diagnostic('error', 'Use a motor driver between Uno GPIO pins and a motor; GPIO pins cannot power a motor directly.', c['id'])
        elif kind == 'motor_driver':
            state = driver_states[c['id']]
        elif kind == 'buzzer':
            a, b = voltage(c, '+'), voltage(c, '-')
            state['active'] = a is not None and b is not None and a - b > 2
        elif kind == 'distance_sensor':
            state.update(powered=powered(c), distanceMM=max(0, c['properties'].get('value', 100)))
        result.components[c['id']] = state
    return result
