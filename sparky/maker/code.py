"""A bounded hardware command subset; expressions never execute Python code.

The language and its rules are shared with the web studio; see
docs/4.0/ROVER.md for the block and distance-sensor contract.
"""
import ast
import math
import re
from .circuits import simulate
from .project import ProjectError

EXAMPLE = '''# Read the wired knob and position the barrier.
read analog A0 into knob
servo D9 to knob * 180
write D13 high
'''

PWM_PINS = {'D3', 'D5', 'D6', 'D9', 'D10', 'D11'}
MAX_DEPTH = 8
_PIN = r'D(?:1[0-3]|[0-9])'
_NAME = r'[a-zA-Z_][a-zA-Z_0-9]*'
COMMANDS = [
    ('read', re.compile(rf'read analog (A[0-5]) into ({_NAME})')),
    ('distance', re.compile(rf'read distance ({_PIN}) ({_PIN}) into ({_NAME})')),
    ('write', re.compile(rf'write ({_PIN}) (high|low)')),
    ('servo', re.compile(rf'servo ({_PIN}) to (.+)')),
    ('pwm', re.compile(rf'pwm ({_PIN}) to (.+)')),
    ('set', re.compile(rf'set ({_NAME}) to (.+)')),
    ('wait', re.compile(r'wait (\d+(?:\.\d+)?)')),
]
MAX_WAIT = 10        # seconds in one wait
MAX_LOOP_TIME = 30   # seconds of waiting in one loop
IF_RE = re.compile(r'if (.+?) (<=|>=|==|!=|<|>) (.+)')
COMPARE = {'<': lambda a, b: a < b, '>': lambda a, b: a > b, '<=': lambda a, b: a <= b,
           '>=': lambda a, b: a >= b, '==': lambda a, b: a == b, '!=': lambda a, b: a != b}
_ALLOWED = (ast.Expression, ast.Constant, ast.Name, ast.Load, ast.UnaryOp, ast.UAdd, ast.USub,
            ast.BinOp, ast.Add, ast.Sub, ast.Mult, ast.Div)
# Names the Arduino exporter cannot declare as float variables.
RESERVED = set('''int float char void long short double bool boolean byte word if else for while do
switch case break continue return goto const static volatile unsigned signed struct class union enum
public private protected new delete this true false auto register sizeof typedef template namespace
using operator virtual inline extern friend default try catch throw and or not xor bitand bitor compl
HIGH LOW INPUT OUTPUT INPUT_PULLUP PI setup loop delay delayMicroseconds millis micros analogRead
analogWrite digitalRead digitalWrite pinMode pulseIn constrain map min max abs Serial Servo String
sparkyDistanceCm'''.split())


def _parse_tree(source):
    try:
        root = ast.parse(source, mode='eval')
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        # deeply nested input makes Python's parser give up with Recursion/MemoryError
        raise ProjectError('Use a number, variable, +, -, *, or / in expressions.') from exc
    if sum(1 for _ in ast.walk(root)) > 50:
        raise ProjectError('Expression is too complex.')
    return root


def check_syntax(source):
    """Validate an expression on any branch without evaluating it."""
    root = _parse_tree(source)
    for node in ast.walk(root):
        if not isinstance(node, _ALLOWED) or (isinstance(node, ast.Constant) and type(node.value) not in (float, int)):
            raise ProjectError('Unknown variable or unsupported expression.')
    return {node.id for node in ast.walk(root) if isinstance(node, ast.Name)}


def compile_program(source):
    """Return statements with block jumps; checks every line, taken or not."""
    statements, stack = [], []
    for line_no, raw in enumerate(source.splitlines(), 1):
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        try:
            if line == 'else':
                if not stack:
                    raise ProjectError("'else' needs an 'if' above it.")
                opener = statements[stack[-1]]
                if opener['else'] is not None:
                    raise ProjectError("An 'if' can only have one 'else'.")
                opener['else'] = len(statements)
                statements.append({'line': line_no, 'text': line, 'kind': 'else', 'args': (), 'end': None})
            elif line == 'end':
                if not stack:
                    raise ProjectError("'end' has no matching 'if'.")
                opener = statements[stack.pop()]
                opener['end'] = len(statements)
                if opener['else'] is not None:
                    statements[opener['else']]['end'] = len(statements)
                statements.append({'line': line_no, 'text': line, 'kind': 'end', 'args': ()})
            elif line == 'if' or line.startswith('if '):
                match = IF_RE.fullmatch(line)
                if not match:
                    raise ProjectError('Write a comparison like: if gap < 30')
                check_syntax(match[1]); check_syntax(match[3])
                if len(stack) >= MAX_DEPTH:
                    raise ProjectError('Blocks can nest up to 8 levels.')
                stack.append(len(statements))
                statements.append({'line': line_no, 'text': line, 'kind': 'if', 'args': match.groups(), 'else': None, 'end': None})
            else:
                for kind, pattern in COMMANDS:
                    match = pattern.fullmatch(line)
                    if match:
                        break
                else:
                    raise ProjectError('Expected read analog, read distance, write, pwm, servo, set, wait, if, else or end. See the example.')
                if kind in ('servo', 'pwm', 'set'):
                    check_syntax(match[2])
                if kind == 'pwm' and match[1] not in PWM_PINS:
                    raise ProjectError('Uno PWM uses D3, D5, D6, D9, D10 or D11.')
                if kind == 'distance' and match[1] == match[2]:
                    raise ProjectError('Use two different pins for TRIG and ECHO.')
                if kind == 'wait' and not 0 < float(match[1]) <= MAX_WAIT:
                    raise ProjectError(f'Wait between 0 and {MAX_WAIT} seconds, for example: wait 0.5')
                statements.append({'line': line_no, 'text': line, 'kind': kind, 'args': match.groups()})
        except ProjectError as exc:
            raise ProjectError(f'Line {line_no}: {exc}') from exc
    if stack:
        raise ProjectError(f"Line {statements[stack[-1]]['line']}: Close this 'if' with 'end'.")
    return statements


def check_pin_usage(program):
    """Keep the teaching controller compatible with the Uno AVR exporter."""
    statements = compile_program(program) if isinstance(program, str) else program
    servo_pins, driven_pins, pwm_pins, sensor_pins = set(), set(), set(), set()
    for st in statements:
        if st['kind'] == 'servo':
            servo_pins.add(st['args'][0])
        elif st['kind'] == 'pwm':
            pwm_pins.add(st['args'][0]); driven_pins.add(st['args'][0])
        elif st['kind'] == 'write':
            driven_pins.add(st['args'][0])
        elif st['kind'] == 'distance':
            sensor_pins.update(st['args'][:2])
    if servo_pins & driven_pins:
        raise ProjectError('A servo signal pin cannot also use write or PWM commands.')
    if servo_pins and pwm_pins & {'D9', 'D10'}:
        raise ProjectError('Uno servos use the timer for PWM D9/D10. Choose PWM D3, D5, D6 or D11.')
    if sensor_pins & (driven_pins | servo_pins):
        raise ProjectError('Distance sensor pins cannot also be outputs.')


def expression(source, variables):
    root = _parse_tree(source)
    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (float, int):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in variables:
            return variables[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return visit(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            a, b = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add): return a + b
            if isinstance(node.op, ast.Sub): return a - b
            if isinstance(node.op, ast.Mult): return a * b
            if b == 0: raise ProjectError('Cannot divide by zero.')
            return a / b
        raise ProjectError('Unknown variable or unsupported expression.')
    try:
        value = visit(root)
        if not math.isfinite(value) or abs(value) > 1e9:
            raise ProjectError('Expression result is outside the supported range.')
        return value
    except OverflowError as exc:
        raise ProjectError('Expression result is too large.') from exc


def distance_sensor(circuit, result, board_id, trig, echo):
    """The first sensor whose TRIG/ECHO nets reach the given Uno pins."""
    net = {}
    for index, group in enumerate(result.nets):
        for point in group:
            net[(point['componentId'], point['pin'])] = index
    for c in circuit['components']:
        if c['kind'] == 'distance_sensor' and net.get((c['id'], 'TRIG')) == net.get((board_id, trig)) \
                and net.get((c['id'], 'ECHO')) == net.get((board_id, echo)):
            if not result.components.get(c['id'], {}).get('powered'):
                raise ProjectError('Power the distance sensor: VCC to 5V and GND to GND.')
            return c
    raise ProjectError(f'No distance sensor has TRIG on {trig} and ECHO on {echo}.')


def run(project, sensors=None):
    """Run one controller loop. `sensors` maps distance-sensor ids to mm."""
    if project['code']['language'] != 'sparky':
        raise ProjectError('The maker simulator runs Sparky hardware commands. Use the existing IDE for Python or Arduino.')
    boards = [c for c in project['circuit']['components'] if c['kind'] == 'uno']
    if len(boards) != 1:
        raise ProjectError('Add exactly one Arduino Uno for this hardware program.')
    board = boards[0]
    statements = compile_program(project['code']['source'])
    check_pin_usage(statements)
    variables, outputs, commands, trace = {}, {board['id']: {}}, {}, []
    frames, clock = [], 0.0   # What the pins looked like at each wait, so a blink can be played back.
    index = 0
    while index < len(statements):
        st = statements[index]
        kind, args = st['kind'], st['args']
        if kind in ('else', 'end'):
            index = st['end'] if kind == 'else' else index + 1
            continue
        if len(trace) >= 500:
            raise ProjectError('Hardware programs are limited to 500 commands per step.')
        jump = index + 1
        try:
            if kind == 'if':
                if not COMPARE[args[1]](expression(args[0], variables), expression(args[2], variables)):
                    jump = st['else'] + 1 if st['else'] is not None else st['end']
            elif kind in ('read', 'distance'):
                result = simulate(project['circuit'], outputs, commands)
                if not result.safe_to_run:
                    raise ProjectError('Fix the circuit errors before running code.')
                if kind == 'read':
                    volts = result.voltages.get(f'{board["id"]}:{args[0]}')
                    if volts is None:
                        raise ProjectError(f'{args[0]} is floating. Wire a powered sensor or knob to it.')
                    variables[args[1]] = max(0, min(1, volts / 5))
                else:
                    sensor = distance_sensor(project['circuit'], result, board['id'], args[0], args[1])
                    mm = (sensors or {}).get(sensor['id'], sensor['properties'].get('value', 100))
                    variables[args[2]] = math.floor(max(20, min(4000, mm)) + .5) / 10
            elif kind == 'write':
                outputs[board['id']][args[0]] = 5 if args[1] == 'high' else 0
            elif kind == 'servo':
                commands[f'{board["id"]}:{args[0]}'] = max(0, min(180, expression(args[1], variables)))
            elif kind == 'pwm':
                duty = max(0, min(1, expression(args[1], variables)))
                outputs[board['id']][args[0]] = math.floor(duty * 255 + .5) / 255 * 5
            elif kind == 'set':
                variables[args[0]] = expression(args[1], variables)
            elif kind == 'wait':
                frames.append({'time': clock, 'outputs': dict(outputs[board['id']]), 'servoCommands': dict(commands)})
                clock += float(args[0])
                if clock > MAX_LOOP_TIME:
                    raise ProjectError(f'One loop can wait {MAX_LOOP_TIME} seconds at most.')
        except ProjectError as exc:
            raise ProjectError(f'Line {st["line"]}: {exc}') from exc
        trace.append({'line': st['line'], 'command': st['text'], 'variables': dict(variables)})
        index = jump
    result = simulate(project['circuit'], outputs, commands)
    frames.append({'time': clock, 'outputs': dict(outputs[board['id']]), 'servoCommands': dict(commands)})
    return {'circuit': result, 'variables': variables, 'trace': trace, 'outputs': outputs, 'servoCommands': commands,
            'frames': frames, 'loopSeconds': clock, 'boardId': board['id']}


DISTANCE_HELPER = '''float sparkyDistanceCm(int trig, int echo) {
  digitalWrite(trig, LOW);
  delayMicroseconds(2);
  digitalWrite(trig, HIGH);
  delayMicroseconds(10);
  digitalWrite(trig, LOW);
  unsigned long echoTime = pulseIn(echo, HIGH, 30000UL);
  if (echoTime == 0) return 400.0;
  return constrain(echoTime / 58.0, 2.0, 400.0);
}'''


def arduino_source(project):
    """Export supported commands for the real IDE's verify/upload workflow."""
    board = next((c for c in project['circuit']['components'] if c['kind'] == 'uno'), None)
    if board is None:
        raise ProjectError('Add an Arduino Uno before exporting.')
    # Validate the program and its wiring first; no arbitrary source injection.
    outcome = run(project)
    if not outcome['circuit'].safe_to_run:
        raise ProjectError('Fix the circuit errors before exporting an Arduino sketch.')
    statements = compile_program(project['code']['source'])
    assigned = set()
    for st in statements:
        name = {'read': 1, 'distance': 2, 'set': 0}.get(st['kind'])
        if name is not None:
            variable = st['args'][name]
            if variable in RESERVED or variable.startswith('servo_'):
                raise ProjectError(f'Line {st["line"]}: Choose another name; "{variable}" is reserved in Arduino.')
            assigned.add(variable)
    for st in statements:
        sources = {'if': (0, 2), 'servo': (1,), 'pwm': (1,), 'set': (1,)}.get(st['kind'], ())
        for position in sources:
            unknown = check_syntax(st['args'][position]) - assigned
            if unknown:
                raise ProjectError(f'Line {st["line"]}: Unknown variable {sorted(unknown)[0]}.')
    lines, servos, outputs, sensors, depth = [], set(), set(), [], 1
    for st in statements:
        kind, a = st['kind'], st['args']
        if kind == 'read':
            lines.append((depth, f'{a[1]} = analogRead({a[0]}) / 1023.0;'))
        elif kind == 'distance':
            pins = (a[0][1:], a[1][1:])
            if pins not in sensors:
                sensors.append(pins)
            lines.append((depth, f'{a[2]} = sparkyDistanceCm({pins[0]}, {pins[1]});'))
        elif kind == 'servo':
            servos.add(a[0][1:]); lines.append((depth, f'servo_{a[0][1:]}.write(constrain({a[1]}, 0, 180));'))
        elif kind == 'write':
            outputs.add(a[0][1:]); lines.append((depth, f'digitalWrite({a[0][1:]}, {a[1].upper()});'))
        elif kind == 'pwm':
            outputs.add(a[0][1:]); lines.append((depth, f'analogWrite({a[0][1:]}, int(constrain(({a[1]}), 0.0f, 1.0f) * 255.0f + 0.5f));'))
        elif kind == 'set':
            lines.append((depth, f'{a[0]} = {a[1]};'))
        elif kind == 'wait':
            lines.append((depth, f'delay({round(float(a[0]) * 1000)});'))
        elif kind == 'if':
            lines.append((depth, f'if (({a[0]}) {a[1]} ({a[2]})) {{')); depth += 1
        elif kind == 'else':
            lines.append((depth - 1, '} else {'))
        elif kind == 'end':
            depth -= 1; lines.append((depth, '}'))
    declarations = ['#include <Servo.h>'] + [f'Servo servo_{p};' for p in sorted(servos)] + [f'float {v} = 0;' for v in sorted(assigned)]
    if sensors:
        declarations += ['', DISTANCE_HELPER]
    setup = [f'servo_{p}.attach({p});' for p in sorted(servos)] + [f'pinMode({p}, OUTPUT);' for p in sorted(outputs)]
    for trig, echo in sensors:
        setup += [f'pinMode({trig}, OUTPUT);', f'pinMode({echo}, INPUT);']
    body = '\n'.join('  ' * level + text for level, text in lines)
    return '\n'.join(declarations) + '\n\nvoid setup() {\n  ' + '\n  '.join(setup) + '\n}\n\nvoid loop() {\n' + body + '\n  delay(20);\n}\n'
