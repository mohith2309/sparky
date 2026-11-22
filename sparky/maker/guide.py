"""Spark's guide: every kind of project, walked through one step at a time.

Each step knows where to point, how to tell it has been done from the real project, and how to
do it for you. Nothing is stored: the guide always stands on the first step not yet done, so it
keeps up however you work, and a project that is already built simply skips ahead.
"""
from copy import deepcopy

from .circuits import simulate
from .code import run
from .courses import _connected, _uno_pin, component, obstacle_rover, smart_barrier
from .project import MakerProject, identifier, new_project
from .viewport import free_spot
from .workflow import code_lines, test_report

GO = {'plan': 'Plan', 'design': 'Design', 'wire': 'Wire', 'code': 'Code', 'move': 'Move', 'test': 'Test', 'make': 'Make'}
INPUTS = ('button', 'switch', 'potentiometer', 'photoresistor', 'temperature_sensor', 'distance_sensor')
PRESS = ('run-code', 'run-tests', 'animate-hinge')   # Do it for me simply presses these buttons.


class Session:
    """What the window knows that the project file does not."""

    def __init__(self, page='Start', made=(), ran_code=False, simulation=None, rover=None, bounds=None, skipped=()):
        self.page, self.made, self.ran_code = page, made, ran_code
        self.simulation, self.rover, self.bounds, self.skipped = simulation, rover, bounds or {}, skipped


def _parts(d):
    used = {s for solid in d['solids'] for s in solid.get('operands', [])}
    return [s for s in d['solids'] if s['id'] not in used]


def _board(d, *kinds):
    return [c for c in d['circuit']['components'] if c['kind'] in kinds]


def _touching(session):
    boxes = list(session.bounds.values())
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if all(a[k][0] - 6 <= b[k][1] and b[k][0] - 6 <= a[k][1] for k in range(3)):
                return True
    return False


def _powered(d):
    """Every part with VCC and GND reaches the board's power and ground."""
    boards = _board(d, 'uno')
    if not boards:
        return False
    result = simulate(d['circuit'])
    uno = boards[0]['id']
    needs = [c for c in d['circuit']['components'] if {'VCC', 'GND'} <= set(_pins(c))]
    for c in needs:
        if not (_connected(result, (c['id'], 'VCC'), (uno, '5V')) or _connected(result, (c['id'], 'VCC'), (uno, '3V3'))):
            return False
        if not _connected(result, (c['id'], 'GND'), (uno, 'GND')):
            return False
    return bool(needs) or len(d['circuit']['wires']) > 0


def _pins(c):
    from .circuits import pins_for
    return pins_for(c)


def _signals(d):
    """Sensors reach an input pin, and things that act reach an output pin."""
    result = simulate(d['circuit'])
    for c in d['circuit']['components']:
        wanted = {'potentiometer': [('OUT', 'A')], 'temperature_sensor': [('OUT', 'A')], 'servo': [('SIG', 'D')],
                  'distance_sensor': [('TRIG', 'D'), ('ECHO', 'D')], 'motor_driver': [('IN1', 'D'), ('IN2', 'D'), ('EN', 'D')]}.get(c['kind'], [])
        for pin, prefix in wanted:
            if not _uno_pin(d, result, c['id'], pin, prefix):
                return False
    return True


def _led_path(d):
    result = simulate(d['circuit'])
    boards = _board(d, 'uno')
    if not boards:
        return False
    for led in _board(d, 'led', 'rgb_led'):
        cathode = 'K'
        if not _connected(result, (led['id'], cathode), (boards[0]['id'], 'GND')):
            return False
    return bool(_board(d, 'led', 'rgb_led')) and bool(d['circuit']['wires'])


def _code_runs(d):
    if not code_lines(d):
        return False
    try:
        run(d)
        return True
    except ValueError:
        return False


def _tests_ran(d, s):
    rows = [r for r in test_report(d, s.simulation, s.rover) if r['stage'] != 'plan']
    return bool(rows) and all(r['state'] == 'pass' for r in rows)


def _goals_ticked(d):
    goals = (d['extensions'].get('plan') or {}).get('goals', [])
    return bool(goals) and all(g.get('done') for g in goals)


def _reach(stage, d, s, later):
    """A 'go here' step is done once you are there or have already got further."""
    return s.page == GO[stage] or later


def _step(key, stage, title, say, target, done, do=None):
    return {'id': key, 'stage': stage, 'title': title, 'say': say, 'target': target, 'done': done, 'do': do}


def _go(stage, later, say):
    return _step('go-' + stage, stage, f'Open {GO[stage]}', say, 'stage-' + stage, lambda d, s: _reach(stage, d, s, later(d)))


# ---- doing a step for you: copy that piece from a finished example ----
def _blueprint(kind):
    if kind == 'rover':
        return obstacle_rover()
    project = smart_barrier()
    if kind == 'gadget':
        project = MakerProject(new_project('Night light'))
        uno, resistor, led, knob = (component('uno', position=[40, 40]), component('resistor', position=[340, 40]),
                                    component('led', position=[640, 40]), component('potentiometer', position=[340, 280]))

        def wire(a, ap, b, bp, color):
            return {'id': identifier(), 'from': {'componentId': a['id'], 'pin': ap}, 'to': {'componentId': b['id'], 'pin': bp}, 'color': color}

        def edit(d):
            d['circuit'] = {'components': [uno, resistor, led, knob], 'wires': [
                wire(uno, 'D13', resistor, '1', '#d97757'), wire(resistor, '2', led, 'A', '#d97757'), wire(led, 'K', uno, 'GND', '#52657b'),
                wire(uno, '5V', knob, 'VCC', '#df715a'), wire(uno, 'GND', knob, 'GND', '#52657b'), wire(knob, 'OUT', uno, 'A0', '#7b9d6f')]}
            d['code']['source'] = 'read analog A0 into level\nif level > 0.5\n  write D13 high\nelse\n  write D13 low\nend\n'
        project.change(edit)
    return project


def take_parts(project, kind, names):
    source = _blueprint(kind).data

    def edit(d):
        for name in names:
            solid = deepcopy(next(s for s in source['solids'] if s['name'] == name))
            if any(s['name'] == name for s in d['solids']):
                continue
            sketch = deepcopy(next(k for k in source['sketches'] if k['id'] == solid['sketchId']))
            d['sketches'].append(sketch)
            d['solids'].append(solid)
    project.change(edit)


def take_components(project, kind, kinds):
    source = _blueprint(kind).data

    def edit(d):
        for wanted in kinds:
            have = sum(1 for c in d['circuit']['components'] if c['kind'] == wanted)
            models = [c for c in source['circuit']['components'] if c['kind'] == wanted]
            for model in models[have:]:
                part = deepcopy(model)
                part['position'] = free_spot(d['circuit']['components'], part, model['position'])
                d['circuit']['components'].append(part)
    project.change(edit)


def take_wires(project, kind, keep):
    """Join the same pins as the example, on whichever parts of that kind are on your board."""
    source = _blueprint(kind).data
    models = {c['id']: c for c in source['circuit']['components']}

    def mine(d, end):
        model = models[end['componentId']]
        same = [c for c in source['circuit']['components'] if c['kind'] == model['kind']]
        have = [c for c in d['circuit']['components'] if c['kind'] == model['kind']]
        index = same.index(model)
        return {'componentId': have[index]['id'], 'pin': end['pin']} if index < len(have) else None

    def edit(d):
        for wire in source['circuit']['wires']:
            if not keep(wire):
                continue
            first, second = mine(d, wire['from']), mine(d, wire['to'])
            if first and second and not any({tuple(w['from'].items()), tuple(w['to'].items())} == {tuple(first.items()), tuple(second.items())} for w in d['circuit']['wires']):
                d['circuit']['wires'].append({'id': identifier(), 'from': first, 'to': second, 'color': wire.get('color', '#d97757')})
    project.change(edit)


def _power_wire(wire):
    pins = {wire['from']['pin'], wire['to']['pin']}
    return bool(pins & {'5V', 'GND', 'VCC', 'VM', '3V3'})


def set_code(project, kind):
    source = _blueprint(kind).data['code']['source']
    project.change(lambda d: d['code'].update(language='sparky', source=source))


def take_hinge(project):
    model = smart_barrier().data

    def edit(d):
        parts = d['solids']
        joint = deepcopy(model['robot']['joints'][0])
        joint.update(parentId=parts[0]['id'], childId=parts[1]['id'])
        servo = next((c for c in d['circuit']['components'] if c['kind'] == 'servo'), None)
        joint.pop('actuatorId', None)
        if servo:
            joint['actuatorId'] = servo['id']
        d['robot']['joints'].append(joint)
    project.change(edit)


def link_servo(project):
    def edit(d):
        servo = next(c for c in d['circuit']['components'] if c['kind'] == 'servo')
        d['robot']['joints'][0]['actuatorId'] = servo['id']
    project.change(edit)


def add_checks(project):
    def edit(d):
        joint = next((j for j in d['robot']['joints'] if j['type'] == 'hinge'), None)
        if joint:
            low, high = joint.get('limits', [0, 90])
            d['robot']['tests'] += [{'name': joint.get('name', 'Hinge') + ' stays in range', 'kind': 'angle_range', 'jointId': joint['id'], 'minimum': low - 3, 'maximum': high + 3}]
    project.change(edit)


def set_rover(project):
    from .courses import ROVER_ARENA

    def edit(d):
        motors = [c for c in d['circuit']['components'] if c['kind'] == 'motor']
        sonar = next(c for c in d['circuit']['components'] if c['kind'] == 'distance_sensor')
        d['extensions']['rover'] = {'leftMotorId': motors[0]['id'], 'rightMotorId': motors[1]['id'], 'sensorId': sonar['id'], **deepcopy(ROVER_ARENA)}
        if not any(t.get('kind', '').startswith('rover_') for t in d['robot']['tests']):
            d['robot']['tests'] += [{'name': 'Rover never bumps into anything', 'kind': 'rover_no_collision'},
                                    {'name': 'Rover explores at least 1.5 m', 'kind': 'rover_travel', 'minimum': 1500}]
    project.change(edit)


def tick_goals(project):
    project.change(lambda d: [g.update(done=True) for g in d['extensions']['plan'].get('goals', [])])


def plan_steps(example):
    def set_goal(project):
        project.change(lambda d: d['extensions']['plan'].update(goal=example))
    return [_step('goal', 'plan', 'Say what it should do', 'Write one sentence about what your project should do. It keeps you on track.',
                  'plan-goal', lambda d, s: bool((d['extensions'].get('plan') or {}).get('goal', '').strip()), set_goal)]


def finish_steps(kind):
    return [_go('make', lambda d: False, 'Time to make it real. Click Make at the top.'),
            _step('export', 'make', 'Export what you need', 'Save your parts for printing, your code for the board, or the build sheet with the shopping list.',
                  'make-list', lambda d, s: bool(s.made))]


def design_steps(kind, first, second=None):
    names = {'machine': ('Base', 'Barrier arm'), 'animation': ('Base', 'Barrier arm')}.get(kind)
    steps = [_go('design', lambda d: bool(_parts(d)), 'Design is where you shape parts. Click it at the top.'),
             _step('part-1', 'design', first[0], first[1], 'tool-box', lambda d, s: len(_parts(d)) >= 1,
                   (lambda project: take_parts(project, kind, [names[0]])) if names else None)]
    if second:
        steps.append(_step('part-2', 'design', second[0], second[1], 'tool-box', lambda d, s: len(_parts(d)) >= 2,
                           lambda project: take_parts(project, kind, [names[1]])))
        steps.append(_step('place', 'design', 'Put them together',
                           'Drag a part with the mouse and use the blue arrow to lift it, so the two parts touch.', 'design-view',
                           lambda d, s: _touching(s), lambda project: take_parts(project, kind, []) or _snap(project)))
    return steps


def _snap(project):
    def edit(d):
        first, second = d['solids'][0], d['solids'][1]
        second['position'] = [first['position'][0] + 75, first['position'][1], first['position'][2] + 35]
    project.change(edit)


def machine():
    code = 'read analog A0 into knob\nservo D9 to knob * 180\n'
    steps = plan_steps('A barrier that lifts when I turn a knob.')
    steps += design_steps('machine', ('Add your first part', 'Click Box. This one will be the base that holds everything up.'),
                          ('Add the part that moves', 'Add one more part. This one will swing on a hinge.'))
    steps += [_go('wire', lambda d: bool(d['circuit']['components']), 'Now give it a brain. Click Wire at the top.'),
              _step('uno', 'wire', 'Add the board', 'Click Arduino Uno. It runs your code and powers everything else.', 'part-uno',
                    lambda d, s: bool(_board(d, 'uno')), lambda p: take_components(p, 'machine', ['uno'])),
              _step('input', 'wire', 'Add something to control it', 'Add a Potentiometer. It is a knob you can turn.', 'part-potentiometer',
                    lambda d, s: bool(_board(d, *INPUTS)), lambda p: take_components(p, 'machine', ['potentiometer'])),
              _step('servo', 'wire', 'Add something that moves', 'Add a Servo. It turns your hinge to an exact angle.', 'part-servo',
                    lambda d, s: bool(_board(d, 'servo')), lambda p: take_components(p, 'machine', ['servo'])),
              _step('power', 'wire', 'Connect the power', 'Drag from the red 5V pin to each VCC pin, then from GND to each GND pin.', 'circuit-canvas',
                    lambda d, s: _powered(d), lambda p: take_wires(p, 'machine', _power_wire)),
              _step('signal', 'wire', 'Connect the signals', 'Drag from the knob OUT to A0, and from the servo SIG to D9.', 'circuit-canvas',
                    lambda d, s: _signals(d), lambda p: take_wires(p, 'machine', lambda w: not _power_wire(w) and 'D13' not in (w['from']['pin'], w['to']['pin']) and {w['from']['pin'], w['to']['pin']} & {'OUT', 'SIG'}))]
    steps += [_go('code', lambda d: bool(code_lines(d)), 'Next, tell it what to do. Click Code at the top.'),
              _step('code', 'code', 'Write the program', 'Double-click commands to add them: read the knob, then turn the servo.', 'code-commands',
                    lambda d, s: _code_runs(d), lambda p: p.change(lambda d: d['code'].update(language='sparky', source=code))),
              _step('run', 'code', 'Run it', 'Press Run once and watch each line happen.', 'run-code', lambda d, s: s.ran_code or bool(d['robot']['joints']))]
    steps += [_go('move', lambda d: bool(d['robot']['joints']), 'Make it move. Click Move at the top.'),
              _step('hinge', 'move', 'Add a hinge', 'Press Add hinge. It joins your two parts so one can swing.', 'add-hinge',
                    lambda d, s: bool(d['robot']['joints']), take_hinge),
              _step('link', 'move', 'Link the servo', 'Under Driven by, choose your servo, so your code can turn the hinge.', 'joint-servo',
                    lambda d, s: any(j.get('actuatorId') for j in d['robot']['joints']), link_servo)]
    steps += [_go('test', lambda d: bool(d['robot']['tests']), 'Does it really work? Click Test at the top.'),
              _step('checks', 'test', 'Add a check', 'Press Add range and target checks, so Sparky can prove it stays safe.', 'test-checks',
                    lambda d, s: bool(d['robot']['tests']), add_checks),
              _step('test', 'test', 'Run all tests', 'Press Run all tests and watch your machine go.', 'run-tests', _tests_ran_step),
              _step('goals', 'test', 'Tick your own checks', 'Did it do what you planned? Click your own checks to tick them.', 'test-report',
                    lambda d, s: _goals_ticked(d) or not (d['extensions'].get('plan') or {}).get('goals'), tick_goals)]
    return steps + finish_steps('machine')


def _tests_ran_step(d, s):
    return _tests_ran(d, s)


def rover():
    steps = plan_steps('A rover that finds its own way around obstacles.')
    steps += [_go('design', lambda d: bool(_parts(d)), 'First, build the body. Click Design at the top.'),
              _step('chassis', 'design', 'Add the chassis', 'Add a Box for the body of your rover.', 'tool-box', lambda d, s: len(_parts(d)) >= 1,
                    lambda p: take_parts(p, 'rover', ['Chassis'])),
              _step('wheels', 'design', 'Add two wheels', 'Add two Cylinders, one on each side. Use the ring to turn them on their side.', 'tool-cylinder',
                    lambda d, s: len(_parts(d)) >= 3, lambda p: take_parts(p, 'rover', ['Left wheel', 'Right wheel'])),
              _step('details', 'design', 'Give it a face', 'Add a sensor bar on the front, then anything you like. I can add eyes, hubs, a battery deck and a board.', 'tool-box',
                    lambda d, s: len(_parts(d)) >= 4, lambda p: take_parts(p, 'rover', ['Sensor', 'Left hub', 'Right hub', 'Left eye', 'Right eye', 'Battery deck', 'Controller board', 'Caster'])),
              _go('wire', lambda d: bool(d['circuit']['components']), 'Now the electronics. Click Wire at the top.'),
              _step('uno', 'wire', 'Add the board', 'Click Arduino Uno. It is the brain of your rover.', 'part-uno',
                    lambda d, s: bool(_board(d, 'uno')), lambda p: take_components(p, 'rover', ['uno'])),
              _step('drive', 'wire', 'Add motors and drivers', 'Add two Motors and two Motor drivers. The board is too weak to spin a wheel alone.', 'part-motor',
                    lambda d, s: len(_board(d, 'motor')) >= 2 and len(_board(d, 'motor_driver')) >= 2, lambda p: take_components(p, 'rover', ['motor_driver', 'motor'])),
              _step('eyes', 'wire', 'Give it eyes', 'Add a Distance sensor, so it can see what is ahead.', 'part-distance_sensor',
                    lambda d, s: bool(_board(d, 'distance_sensor')), lambda p: take_components(p, 'rover', ['distance_sensor'])),
              _step('wires', 'wire', 'Wire it all up', 'Join power, ground and signals. This is a big one, so try it or press Do it for me.', 'circuit-canvas',
                    lambda d, s: _powered(d) and _signals(d) and len(d['circuit']['wires']) >= 16, lambda p: take_wires(p, 'rover', lambda w: True)),
              _go('code', lambda d: bool(code_lines(d)), 'Teach it to decide. Click Code at the top. The speed pin warnings go away once your code drives them.'),
              _step('code', 'code', 'Write the program', 'Read the distance. If something is close, turn. If not, drive.', 'code-commands',
                    lambda d, s: _code_runs(d) and any(line.strip().startswith('if ') for line in code_lines(d)), lambda p: set_code(p, 'rover')),
              _go('test', lambda d: 'rover' in d['extensions'], 'Time to drive! Click Test at the top.'),
              _step('arena', 'test', 'Set up the arena', 'Press Set up an arena to lay out the floor and the obstacles.', 'rover-setup',
                    lambda d, s: 'rover' in d['extensions'], set_rover),
              _step('drive-run', 'test', 'Drive your rover', 'Press Run all tests and watch it go.', 'run-tests', lambda d, s: s.rover is not None),
              _step('goals', 'test', 'Did it work?', 'If it dodged everything, tick your own check.', 'test-report',
                    lambda d, s: _goals_ticked(d) or not (d['extensions'].get('plan') or {}).get('goals'), tick_goals)]
    return steps + finish_steps('rover')


def gadget():
    steps = plan_steps('A light that turns on when I turn a knob.')
    steps += [_go('wire', lambda d: bool(d['circuit']['components']), 'Gadgets start with a circuit. Click Wire at the top.'),
              _step('uno', 'wire', 'Add the board', 'Click Arduino Uno. It runs your code and gives power.', 'part-uno',
                    lambda d, s: bool(_board(d, 'uno')), lambda p: take_components(p, 'gadget', ['uno'])),
              _step('light', 'wire', 'Add a light', 'Add an LED and a Resistor. The resistor keeps the LED from burning out.', 'part-led',
                    lambda d, s: bool(_board(d, 'led', 'rgb_led', 'buzzer')) and bool(_board(d, 'resistor')), lambda p: take_components(p, 'gadget', ['resistor', 'led'])),
              _step('input', 'wire', 'Add a way to control it', 'Add a Potentiometer, a knob you can turn. Any sensor works too.', 'part-potentiometer',
                    lambda d, s: bool(_board(d, *INPUTS)), lambda p: take_components(p, 'gadget', ['potentiometer'])),
              _step('wires', 'wire', 'Connect everything', 'D13 to the resistor, the resistor to LED A, LED K to GND. Then the knob: VCC to 5V, GND to GND, OUT to A0.', 'circuit-canvas',
                    lambda d, s: _led_path(d), lambda p: take_wires(p, 'gadget', lambda w: True)),
              _go('code', lambda d: bool(code_lines(d)), 'Now tell it what to do. Click Code at the top.'),
              _step('code', 'code', 'Write the program', 'Read your input, then use if and else to switch the light.', 'code-commands',
                    lambda d, s: _code_runs(d), lambda p: set_code(p, 'gadget')),
              _step('run', 'code', 'Run it', 'Press Run once and see what happens.', 'run-code', lambda d, s: s.ran_code),
              _go('test', lambda d: False, 'Check it properly. Click Test at the top.'),
              _step('test', 'test', 'Run all tests', 'Press Run all tests.', 'run-tests', _tests_ran_step),
              _step('goals', 'test', 'Tick your own checks', 'Did it do what you planned? Click your checks to tick them.', 'test-report',
                    lambda d, s: _goals_ticked(d) or not (d['extensions'].get('plan') or {}).get('goals'), tick_goals)]
    return steps + finish_steps('gadget')


def simple_animation(project):
    """Two poses: the hinge at one end of its range, then at the other, three seconds apart."""
    def edit(d):
        joint = d['robot']['joints'][0]
        low, high = joint.get('limits', [0, 90])
        d['extensions']['animation'] = {'jointId': joint['id'], 'duration': 3, 'start': low, 'end': high}
    project.change(edit)


def wider(project):
    def edit(d):
        for sketch in d['sketches'][:1]:
            for entity in sketch['entities']:
                if entity['type'] == 'rectangle':
                    entity['width'] += 20
                else:
                    entity['radius'] += 10
    project.change(edit)


def part():
    steps = plan_steps('A small hook for my wall.')
    steps += design_steps('part', ('Add a shape', 'Pick any shape on the left. A Box is a good start.'))
    steps[-1]['do'] = lambda p: p.add_sketch('rectangle', width=60, height=30, depth=8)
    steps += [_step('size', 'design', 'Make it the right size', 'Drag the white squares on the part, or type numbers on the right.', 'design-view',
                    lambda d, s: bool(s.bounds) and any(abs(b[0][1] - b[0][0] - 40) > .5 or abs(b[2][1] - b[2][0] - 20) > .5 for b in s.bounds.values()), wider)]
    return steps + finish_steps('part')


def animation():
    steps = plan_steps('A door that swings open.')
    steps += design_steps('animation', ('Add your first part', 'Click Box. This part stays still.'), ('Add the part that moves', 'Add one more part. This one will swing.'))
    steps += [_go('move', lambda d: bool(d['robot']['joints']), 'Click Move at the top.'),
              _step('hinge', 'move', 'Add a hinge', 'Press Add hinge to join the parts.', 'add-hinge', lambda d, s: bool(d['robot']['joints']), take_hinge),
              _step('keys', 'move', 'Save some poses', 'Swing it and press Save this pose. Drag the timeline on, swing again and save. Then Play.',
                    'save-pose', lambda d, s: 'animation' in d['extensions'], simple_animation)]
    return steps + finish_steps('animation')


BLINK = 'write D13 high\nwait 0.5\nwrite D13 low\nwait 0.5\n'


def _safe_wired(d):
    """The resistor leads to the light, and the light's short leg goes back to ground."""
    boards, leds, resistors = _board(d, 'uno'), _board(d, 'led'), _board(d, 'resistor')
    if not (boards and leds and resistors):
        return False
    result = simulate(d['circuit'])
    resistor, led = resistors[0]['id'], leds[0]['id']
    to_light = any(_connected(result, (resistor, pin), (led, 'A')) for pin in ('1', '2'))
    return to_light and _connected(result, (led, 'K'), (boards[0]['id'], 'GND'))


def _pin13_wired(d):
    boards, resistors = _board(d, 'uno'), _board(d, 'resistor')
    if not (boards and resistors):
        return False
    result = simulate(d['circuit'])
    return any(_connected(result, (boards[0]['id'], 'D13'), (resistors[0]['id'], pin)) for pin in ('1', '2'))


def _blinks(d):
    """Pin 13 is on at one moment of the loop and off at another."""
    if not code_lines(d):
        return False
    try:
        frames = run(d)['frames']
    except ValueError:
        return False
    states = {frame['outputs'].get('D13') for frame in frames}
    return {5, 0} <= states or ({5} <= states and None in states)


def add_safe_parts(project):
    """Add the resistor and the wire back to ground, then line the board up so the path reads left to right."""
    take_components(project, 'gadget', ['resistor'])
    take_wires(project, 'gadget', lambda w: {w['from']['pin'], w['to']['pin']} in ({'2', 'A'}, {'K', 'GND'}))
    order = {'uno': [40, 40], 'resistor': [340, 40], 'led': [640, 40]}

    def line_up(d):
        placed = set()
        for part in d['circuit']['components']:
            if part['kind'] in order and part['kind'] not in placed:
                part['position'] = list(order[part['kind']])
                placed.add(part['kind'])
        others = [p for p in d['circuit']['components'] if p['kind'] not in order]
        for index, part in enumerate(others):
            part['position'] = [40 + 300 * (index % 3), 340 + 260 * (index // 3)]
    project.change(line_up)


def first_light():
    """The first run: a light that blinks, in eight steps. Spark adds the safe parts; you do the wire that matters."""
    return [_go('wire', lambda d: bool(d['circuit']['components']), 'First the electronics. Click Wire at the top.'),
            _step('brain', 'wire', 'Add the brain', 'Click Arduino Uno. It is the brain that runs your code.', 'part-uno',
                  lambda d, s: bool(_board(d, 'uno')), lambda p: take_components(p, 'gadget', ['uno'])),
            _step('light', 'wire', 'Add a light', 'Click LED. That is your light.', 'part-led',
                  lambda d, s: bool(_board(d, 'led')), lambda p: take_components(p, 'gadget', ['led'])),
            _step('safe', 'wire', 'I will add the safe parts', 'A resistor so the light cannot burn out, and a wire back to ground. Press Do it for me.',
                  'circuit-canvas', lambda d, s: _safe_wired(d), add_safe_parts),
            _step('pin13', 'wire', 'Now your wire', 'Drag a wire from Pin 13 on the brain to the free end of the resistor.', 'circuit-canvas',
                  lambda d, s: _pin13_wired(d), lambda p: take_wires(p, 'gadget', lambda w: 'D13' in (w['from']['pin'], w['to']['pin']))),
            _go('code', lambda d: bool(code_lines(d)), 'Now tell it to blink. Click Code at the top.'),
            _step('code', 'code', 'Add the blocks', 'Double-click: light on, wait, light off, wait.', 'code-commands',
                  lambda d, s: _blinks(d), lambda p: p.change(lambda d: d['code'].update(language='sparky', source=BLINK))),
            _step('run', 'code', 'Press Play', 'Press Play and watch your light blink.', 'run-code', lambda d, s: s.ran_code)]


BUILDERS = {'machine': machine, 'rover': rover, 'gadget': gadget, 'part': part, 'animation': animation}
START = _step('kind', 'plan', 'What are you making?', 'Hi, I am Spark! Pick what you want to make and I will guide you all the way.', 'plan-kind',
              lambda d, s: bool(d['extensions'].get('plan')))
_cache = {}


def steps_for(data):
    plan = data['extensions'].get('plan')
    if not plan:
        return [START]
    kind = 'first-light' if plan.get('firstLight') else plan['kind']
    if kind not in _cache:
        _cache[kind] = first_light() if kind == 'first-light' else BUILDERS[kind]()
    return _cache[kind]


def _work_left(steps, index, data, session):
    """A 'go here' step only matters while there is still something to do there."""
    for step in steps[index + 1:]:
        if step['stage'] != steps[index]['stage']:
            break
        if step['id'] not in session.skipped and not step['done'](data, session):
            return True
    return False


def current(data, session):
    """(index, step, total), or None once everything is done."""
    steps = steps_for(data)
    for index, step in enumerate(steps):
        if step['id'] in session.skipped or step['done'](data, session):
            continue
        if step['id'].startswith('go-') and not _work_left(steps, index, data, session):
            continue
        return index, step, len(steps)
    return None
