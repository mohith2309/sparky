"""Offline maker lessons checked against the actual shared project."""
from copy import deepcopy
from .project import MakerProject, identifier, new_project
from .circuits import COMPONENTS, simulate
from .code import EXAMPLE, run

COURSES = [
    {'id': 'barrier', 'title': 'Build a smart barrier', 'description': 'Design an arm, wire its controller, and test a servo-driven mechanism.', 'steps': [
        {'id': 'shape', 'title': '1. Shape the mechanism', 'workspace': 'Design', 'instruction': 'Create a rectangular base and a longer arm. Give both sketches a depth. Select a part to edit its dimensions and position.', 'hint': 'A base 40 × 40 × 35 mm and arm 100 × 10 × 5 mm make a good start.'},
        {'id': 'wire', 'title': '2. Connect the controller', 'workspace': 'Wire', 'instruction': 'Add an Uno, potentiometer and servo. Wire both VCC pins to 5V and both grounds to GND. Connect the knob OUT to A0 and servo SIG to D9. Check wiring.', 'hint': 'Click a pin, then the second pin to add a wire. Every sensor needs a power and return path.'},
        {'id': 'code', 'title': '3. Read the knob', 'workspace': 'Code', 'instruction': 'Read analog A0 into knob, then command servo D9 to knob * 180. Run a hardware step and inspect the actual analog value.', 'hint': 'Analog readings use 0 to 1. Multiply by 180 to get degrees.'},
        {'id': 'joint', 'title': '4. Make the arm move', 'workspace': 'Move', 'instruction': 'Create a hinge from the base to the arm. Attach the servo to that joint and set its pivot and axis. Swing it with Try it, then run it on the Test page.', 'hint': 'For the starter barrier, pivot is (0, 0, 35) mm and axis is (0, -1, 0).'},
        {'id': 'test', 'title': '5. Test and keep your work', 'workspace': 'Test', 'instruction': 'Run the simulation long enough for the arm to settle. Check that it reaches the requested angle and stays within its limits. Save the whole project.', 'hint': 'Disconnect servo power and run again: a powered control signal alone cannot drive the arm.'},
    ]},
    {'id': 'first-solid', 'title': 'Your first printable part', 'description': 'Dimension a sketch, extrude it, measure it, and export a mesh.', 'steps': [
        {'id': 'design', 'title': '1. Draw and extrude', 'workspace': 'Design', 'instruction': 'Create a rectangle or circle. Change its dimensions, then choose an extrusion depth.', 'hint': 'All project dimensions are millimetres.'},
        {'id': 'constraint', 'title': '2. Lock a dimension', 'workspace': 'Design', 'instruction': 'Select a part and lock a size under Lock a size. Changing the constrained value changes both the sketch and the rebuilt solid.', 'hint': 'A width or radius constraint makes your design intent explicit.'},
        {'id': 'export', 'title': '3. Measure and export', 'workspace': 'Design', 'instruction': 'Read the selected part volume and bounding dimensions. Export STL for printing, or STEP from the CAD runtime for engineering exchange.', 'hint': 'An exported mesh is a copy; the project keeps the editable sketches.'},
    ]},
    {'id': 'first-circuit', 'title': 'Light an LED safely', 'description': 'Learn power paths, series resistance, polarity and debugging.', 'steps': [
        {'id': 'wire', 'title': '1. Close the circuit', 'workspace': 'Wire', 'instruction': 'Place an Uno, resistor and LED. Wire 5V to resistor 1, resistor 2 to LED A, and LED K to ground.', 'hint': 'A wire connects pins electrically; merely crossing another wire does not connect it.'},
        {'id': 'current', 'title': '2. Read the current', 'workspace': 'Wire', 'instruction': 'Check wiring. The LED should light and its current should remain at or below 25 mA. Try different resistor values.', 'hint': 'A 220 ohm series resistor produces roughly 13 mA in this LED model.'},
    ]},
]


def _step(key, title, workspace, instruction, hint):
    return {'id': key, 'title': title, 'workspace': workspace, 'instruction': instruction, 'hint': hint}


# Six complete skill tracks. Every step has an observable project checkpoint.
# Keep this data free of Python callables so the web client can load course_data.json.
COURSES = [COURSES[0],
    {'id': 'rover', 'title': 'Build an obstacle-avoiding rover', 'description': 'Drive two motors, sense the road ahead and steer around obstacles.', 'starter': 'rover', 'steps': [
        _step('shape', '1. Shape the chassis', 'Design', 'Give the rover a chassis and two wheels: three solid parts. Select a part to change its size or position, then orbit to check that the wheels sit beside the chassis.', 'The starter chassis is 160 × 120 × 30 mm and each wheel is a circle of radius 35 mm extruded 20 mm, turned 90° about X.'),
        _step('drive-wire', '2. Wire two motors', 'Wire', 'Each wheel motor needs its own powered driver: VCC and VM to 5V, GND to GND, IN1, IN2 and EN to Uno pins, OUT1 and OUT2 to the motor terminals. Check wiring.', 'EN must be a PWM pin (D5 or D6) so code can set the speed. Swapping OUT1 and OUT2 reverses that wheel.'),
        _step('sonar-wire', '3. Give it eyes', 'Wire', 'Wire the distance sensor: VCC to 5V, GND to GND, TRIG to D7 and ECHO to D8. Check wiring and confirm the sensor is powered.', 'An ultrasonic sensor times an echo. TRIG starts a ping and ECHO reports how long the sound took to return.'),
        _step('sense-code', '4. Measure the road', 'Code', 'Add read distance D7 D8 into gap as the first line and run one hardware step. Inspect gap: it is the distance ahead in centimetres.', 'Change the sensor value in Wire (in millimetres) and run again to see gap change.'),
        _step('avoid', '5. Avoid every obstacle', 'Test', 'Use if gap < 35 … else … end so the rover turns when something is close and drives forward otherwise. Run the rover arena until it travels 1.5 m without a bump, then save.', 'To spin right, drive the left wheel forward and the right wheel backward. Lower the speed if it turns too late.'),
    ]},
    {'id': 'sketch-shape', 'title': 'Sketch & shape', 'description': 'Turn dimensions into editable solids.', 'starter': 'blank', 'steps': [
        _step('shape', '1. Extrude your first sketch', 'Design', 'Add a rectangle. Set width to 60 mm, height to 40 mm and depth to 10 mm. Then orbit the model to see all six faces.', 'Extrusion gives a flat sketch depth. All dimensions here are millimetres.'),
        _step('constraint', '2. Give a dimension a rule', 'Design', 'Select the rectangle, choose width under Lock a size and enter 80. Press Lock this size, then inspect the updated solid and volume.', 'A dimensional constraint is stored with the sketch so the design remains editable.'),
        _step('transform', '3. Place a second part', 'Design', 'Add a circle and extrude it. Change one part’s X position or rotation so the two parts have different placements. Orbit to inspect the relationship.', 'Select a part in the list before applying its transform. Undo lets you explore safely.'),
    ]},
    {'id': 'circuits-signals', 'title': 'Circuits & signals', 'description': 'Follow power, current and changing sensor signals.', 'starter': 'circuit', 'steps': [
        _step('wire', '1. Close the LED circuit', 'Wire', 'Connect Uno 5V to resistor 1, resistor 2 to LED A, and LED K to Uno GND. Check wiring and find the lit LED.', 'Anode A points toward positive power. Crossing a wire does not connect it: join actual pins.'),
        _step('current', '2. Control the current', 'Wire', 'Set the resistor to 220 ohms and check again. Read the LED current. Raise the resistance and notice the lower current; stay below 25 mA.', 'The teaching LED model drops about 2 V. The remaining voltage is dropped across the resistor.'),
        _step('sensor', '3. Read a changing voltage', 'Wire', 'Add a potentiometer. Connect VCC to 5V, GND to ground, and OUT to Uno A0. Change its value between 0 and 1 and inspect the OUT voltage.', 'At value 0.5, a correctly powered knob gives about 2.5 V at OUT.'),
    ]},
    {'id': 'code-control', 'title': 'Code & control', 'description': 'Translate sensor values into bounded commands.', 'starter': 'controller', 'steps': [
        _step('sensor-code', '1. Read the real knob', 'Code', 'Write read analog A0 into knob and run one hardware step. Inspect the variable. Change the knob value in Wire and run again.', 'Analog input is normalized: 0 V is 0 and 5 V is 1. A floating pin is an error to fix in Wire.'),
        _step('code', '2. Command a servo', 'Code', 'Add servo D9 to knob * 180. Run the step. Confirm the powered servo receives a target in degrees through its SIG wire.', 'Expressions support variables, numbers, parentheses and +, -, *, /. No arbitrary Python code runs here.'),
        _step('digital', '3. Switch the indicator', 'Code', 'Add write D13 high to light the wired indicator. Try low, then high again. Inspect the LED state after running.', 'A digital output supplies 0 or 5 V. The LED still needs a resistor and return path.'),
    ]},
    {'id': 'mechanisms-motion', 'title': 'Mechanisms & motion', 'description': 'Connect editable parts, joints and authored motion.', 'starter': 'mechanism', 'steps': [
        _step('joint', '1. Attach an arm', 'Move', 'Choose the base as parent and arm as moving part. Add a hinge with pivot (0, 0, 35), axis (0, -1, 0) and limits 0 to 90 degrees. Map its actuator to the servo.', 'The pivot and axis define the movement. A part can have only one parent to avoid an ambiguous assembly.'),
        _step('animation', '2. Author two keyframes', 'Move', 'Choose that hinge. Set a start angle of 0, end angle of 90 and 3 seconds, then press Animate this hinge. Drag the timeline, then play.', 'Authored animation previews your intended movement. It is separate from controller code and physics test evidence.'),
        _step('test', '3. Check the real mechanism', 'Test', 'Add range and target checks, then press Run all tests. Run the powered controller and physics scenario, inspect the recorded results, then save the project.', 'If the servo is unpowered, it cannot hold the target. The physics engine includes gravity and contacts.'),
    ]},
    {'id': 'print-build', 'title': 'Print & build', 'description': 'Prepare a dimensioned, portable part for fabrication.', 'starter': 'blank', 'steps': [
        _step('shape', '1. Design a useful part', 'Design', 'Create a rectangle or circle and choose dimensions for a small physical object. Add depth so it becomes a solid, then inspect the bounds in millimetres.', 'Start with a small spacer or plate. Bounds report overall dimensions after transforms.'),
        _step('constraint', '2. Preserve a critical size', 'Design', 'Constrain a width, height or radius that matters to the part’s fit. Check the rebuilt dimensions before exporting.', 'An exact source dimension is more useful than trying to measure a picture.'),
        _step('export', '3. Export and keep the source', 'Design', 'Export the selected part as STL for a slicer or STEP from the CAD runtime for editable engineering exchange. Save the maker project too.', 'STL stores the surface. The maker project preserves sketches, dimensions and feature history for later edits.'),
    ]},
    {'id': 'own-invention', 'title': 'Your own invention', 'description': 'Connect design, sensing and control in a complete project.', 'starter': 'blank', 'steps': [
        _step('shape', '1. Build two purposeful parts', 'Design', 'Choose a simple mechanism such as a flag, lid or barrier. Model a base and moving part with useful dimensions.', 'Keep the first design small enough to explain in one sentence: a sensor changes something that moves.'),
        _step('wire', '2. Give it a sensor and actuator', 'Wire', 'Wire an Uno, potentiometer and servo with power, ground and separate signal pins. Check wiring before writing the controller.', 'Use A0 for the knob and D9 for the servo while learning, so the reference program is easy to compare.'),
        _step('code', '3. Make the connection in code', 'Code', 'Read the sensor into a variable and calculate a bounded servo angle. Run a hardware step and inspect the observed values.', 'Try a narrower range, such as knob * 90, if your mechanism should only turn a quarter turn.'),
        _step('joint', '4. Assemble the mechanism', 'Move', 'Create a hinge between the two parts and map the servo. Set a meaningful pivot, axis and angle limits.', 'Use the 3D view to inspect both endpoints of the movement before building physical parts.'),
        _step('test', '5. Prove and preserve it', 'Test', 'Add checks for the intended range and target, run the scenario and inspect results. Give the project a useful name and save it.', 'A saved passing test is evidence for this model and scenario. Physical construction still needs its own verification.'),
    ]},
]


def progress_key(course_id, step_id):
    return f'{course_id}:{"shape" if step_id == "design" else step_id}'


def completed(project, course_id, step_id):
    entries = set(project['courses']['completed'])
    keys = {progress_key(course_id, step_id), f'{course_id}/{step_id}'}
    if step_id == 'shape': keys.add(f'{course_id}/design')
    return bool(entries & keys)


def course_starter(course_id):
    project = _course_starter(course_id)
    project.change(lambda data: data['courses'].update(active=course_id))
    return project


def _course_starter(course_id):
    course = next(c for c in COURSES if c['id'] == course_id)
    if course_id == 'barrier': return smart_barrier()
    if course_id == 'rover': return obstacle_rover(complete=False)
    kind = course.get('starter', 'blank')
    if kind == 'blank': return MakerProject(new_project(course['title']))
    if kind == 'circuit':
        p = MakerProject(new_project(course['title']))
        p.change(lambda d: d['circuit']['components'].extend([component('uno', position=[40,40]), component('resistor', position=[340,40]), component('led', position=[640,40])]))
        return p
    p = smart_barrier()
    def edit(d):
        d['name'] = course['title']
        d['courses']['completed'] = []
        if kind == 'controller': d['code']['source'] = '# Read the knob, then control the servo.\n'
        if kind == 'mechanism': d['robot']['joints'] = []; d['robot']['tests'] = []
    p.change(edit)
    return p


def component(kind, name=None, position=None, **properties):
    return {'id': identifier(), 'kind': kind, 'name': name or COMPONENTS[kind]['name'],
            'position': position or [100, 100], 'properties': {**COMPONENTS[kind].get('defaults', {}), **properties}}


def smart_barrier():
    project = MakerProject(new_project('Smart barrier'))
    base = project.add_sketch(width=40, height=40, depth=35)
    arm = project.add_sketch(width=100, height=10, depth=5)
    board = component('uno', position=[40, 40])
    pot = component('potentiometer', position=[340, 40])
    servo = component('servo', position=[340, 260])
    resistor = component('resistor', position=[640, 40])
    led = component('led', position=[640, 260])
    wires = []
    def wire(a, ap, b, bp, color='#d97757'):
        wires.append({'id': identifier(), 'from': {'componentId': a['id'], 'pin': ap}, 'to': {'componentId': b['id'], 'pin': bp}, 'color': color})
    for c in (pot, servo):
        wire(board, '5V', c, 'VCC', '#df715a')
        wire(board, 'GND', c, 'GND', '#52657b')
    wire(board, 'A0', pot, 'OUT', '#7b9d6f')
    wire(board, 'D9', servo, 'SIG', '#b39ae6')
    wire(board, 'D13', resistor, '1')
    wire(resistor, '2', led, 'A')
    wire(led, 'K', board, 'GND', '#52657b')
    joint_id = identifier()
    def edit(d):
        d['extensions']['plan'] = {'kind': 'machine', 'goal': 'A barrier that lifts when I turn a knob.',
                                   'goals': [{'id': identifier(), 'text': 'The arm lifts when I turn the knob', 'done': False}]}
        d['solids'][0].update(name='Base', position=[-20, 0, 0], color='#7b9d6f')
        d['solids'][1].update(name='Barrier arm', position=[55, 0, 35], color='#d97757')
        d['circuit'] = {'components': [board, pot, servo, resistor, led], 'wires': wires}
        d['code']['source'] = EXAMPLE
        d['robot']['joints'] = [{'id': joint_id, 'name': 'Barrier hinge', 'type': 'hinge', 'parentId': base, 'childId': arm,
                                 'origin': [0, 0, 35], 'axis': [0, -1, 0], 'limits': [0, 90], 'actuatorId': servo['id']}]
        d['robot']['tests'] = [{'name': 'Arm stays within safe range', 'kind': 'angle_range', 'jointId': joint_id, 'minimum': -3, 'maximum': 95},
                               {'name': 'Arm reaches 90 degrees', 'kind': 'reaches_angle', 'jointId': joint_id, 'target': 90, 'tolerance': 5}]
    project.change(edit)
    return project


ROVER_CODE = """# Obstacle-avoiding rover: look ahead, then turn or drive.
read distance D7 D8 into gap
if gap < 35
  # Too close: spin right (left wheel forward, right wheel back).
  write D2 high
  write D3 low
  write D4 low
  write D12 high
  pwm D5 to 0.7
  pwm D6 to 0.7
else
  # The road is clear: drive forward.
  write D2 high
  write D3 low
  write D4 high
  write D12 low
  pwm D5 to 0.8
  pwm D6 to 0.8
end
"""
ROVER_STARTER_CODE = """# Drive forward. Then add the distance sensor and decide when to turn.
write D2 high
write D3 low
write D4 high
write D12 low
pwm D5 to 0.8
pwm D6 to 0.8
"""
ROVER_ARENA = {'arena': {'width': 2000, 'height': 1400}, 'start': {'x': 250, 'y': 700, 'heading': 0},
               'obstacles': [{'x': 900, 'y': 450, 'width': 200, 'height': 500},
                             {'x': 1500, 'y': 120, 'width': 160, 'height': 360},
                             {'x': 1450, 'y': 1000, 'width': 320, 'height': 160}],
               'radius': 90, 'wheelBase': 140, 'maxSpeed': 250, 'duration': 20}

# Ready-made arenas that match real challenges. Each keeps the same car settings as ROVER_ARENA.
ARENAS = {
    'blocks': ('Blocks', 'An open floor with three blocks to steer round.', ROVER_ARENA),
    'loop': ('Race loop', 'A track round an island, like a wall-following race.',
             {**ROVER_ARENA, 'start': {'x': 250, 'y': 700, 'heading': 90},
              'obstacles': [{'x': 560, 'y': 420, 'width': 880, 'height': 560}]}),
    'maze': ('Little maze', 'Two walls with gaps. Find the way through.',
             {**ROVER_ARENA, 'start': {'x': 250, 'y': 1150, 'heading': 0},
              'obstacles': [{'x': 650, 'y': 400, 'width': 60, 'height': 1000},
                            {'x': 1300, 'y': 0, 'width': 60, 'height': 1000}]}),
}


def obstacle_rover(complete=True):
    """Two driven wheels, an ultrasonic sensor and an obstacle arena."""
    project = MakerProject(new_project('Obstacle rover' if complete else 'Build an obstacle-avoiding rover'))
    chassis = project.add_sketch(width=160, height=110, depth=26)
    left_wheel = project.add_sketch('circle', radius=35, depth=20)
    right_wheel = project.add_sketch('circle', radius=35, depth=20)
    eye = project.add_sketch(width=14, height=70, depth=26)
    extras = [(project.add_sketch(width=96, height=78, depth=16), 'Battery deck', [-14, 0, 50], [0, 0, 0], '#2f3a44'),
              (project.add_sketch(width=64, height=46, depth=6), 'Controller board', [-14, 0, 66], [0, 0, 0], '#0e7c7b'),
              (project.add_sketch('circle', radius=15, depth=6), 'Left hub', [0, 84, 35], [90, 0, 0], '#d97757'),
              (project.add_sketch('circle', radius=15, depth=6), 'Right hub', [0, -78, 35], [90, 0, 0], '#d97757'),
              (project.add_sketch('circle', radius=11, depth=8), 'Left eye', [90, 18, 50], [0, 90, 0], '#c9ced4'),
              (project.add_sketch('circle', radius=11, depth=8), 'Right eye', [90, -18, 50], [0, 90, 0], '#c9ced4'),
              (project.add_sketch('circle', radius=9, depth=24), 'Caster', [-62, 0, 0], [0, 0, 0], '#5b6470')]
    board = component('uno', position=[40, 40])
    drivers = [component('motor_driver', 'Left driver', [340, 40]), component('motor_driver', 'Right driver', [340, 280])]
    motors = [component('motor', 'Left wheel motor', [640, 40]), component('motor', 'Right wheel motor', [640, 280])]
    sonar = component('distance_sensor', 'Distance sensor', [340, 520], value=1000)
    wires = []
    def wire(a, ap, b, bp, color):
        wires.append({'id': identifier(), 'from': {'componentId': a['id'], 'pin': ap}, 'to': {'componentId': b['id'], 'pin': bp}, 'color': color})
    for driver, motor, pins in zip(drivers, motors, (('D2', 'D3', 'D5'), ('D4', 'D12', 'D6'))):
        wire(board, '5V', driver, 'VCC', '#df715a'); wire(board, '5V', driver, 'VM', '#df715a')
        wire(board, 'GND', driver, 'GND', '#52657b')
        for pin, target, color in zip(pins, ('IN1', 'IN2', 'EN'), ('#6a9bcc', '#788c5d', '#b39ae6')):
            wire(board, pin, driver, target, color)
        wire(driver, 'OUT1', motor, '+', '#d97757'); wire(driver, 'OUT2', motor, '-', '#52657b')
    if complete:
        wire(board, '5V', sonar, 'VCC', '#df715a'); wire(board, 'GND', sonar, 'GND', '#52657b')
        wire(board, 'D7', sonar, 'TRIG', '#e3b341'); wire(board, 'D8', sonar, 'ECHO', '#7b9d6f')
    def edit(d):
        d['extensions']['plan'] = {'kind': 'rover', 'goal': 'A rover that finds its own way around obstacles.',
                                   'goals': [{'id': identifier(), 'text': 'It turns before it hits something', 'done': False}]}
        d['solids'][0].update(name='Chassis', position=[0, 0, 24], color='#4f8fce')
        d['solids'][1].update(name='Left wheel', position=[0, 78, 35], rotation=[90, 0, 0], color='#2b2d31')
        d['solids'][2].update(name='Right wheel', position=[0, -58, 35], rotation=[90, 0, 0], color='#2b2d31')
        d['solids'][3].update(name='Sensor', position=[84, 0, 37], color='#e3b341')
        for solid_id, name, position, rotation, color in extras:
            next(s for s in d['solids'] if s['id'] == solid_id).update(name=name, position=position, rotation=rotation, color=color)
        d['circuit'] = {'components': [board, *drivers, *motors, sonar], 'wires': wires}
        d['code']['source'] = ROVER_CODE if complete else ROVER_STARTER_CODE
        d['extensions']['rover'] = {'leftMotorId': motors[0]['id'], 'rightMotorId': motors[1]['id'], 'sensorId': sonar['id'],
                                    **deepcopy(ROVER_ARENA)}
        if not complete:
            d['courses']['active'] = 'rover'
        d['robot']['tests'] = [{'name': 'Rover never bumps into anything', 'kind': 'rover_no_collision'},
                               {'name': 'Rover explores at least 1.5 m', 'kind': 'rover_travel', 'minimum': 1500}]
    project.change(edit)
    return project


def _connected(result, a, b):
    return any({(p['componentId'], p['pin']) for p in net} >= {a, b} for net in result.nets)


def _uno_pin(data, result, component_id, pin, prefix='D'):
    boards = [c['id'] for c in data['circuit']['components'] if c['kind'] == 'uno']
    for net in result.nets:
        points = {(p['componentId'], p['pin']) for p in net}
        if (component_id, pin) in points:
            return next((p for b, p in sorted(points) if b in boards and p.startswith(prefix)), None)
    return None


def rover_wiring(data, result=None):
    """Evidence for the two drive channels and the distance sensor."""
    result = result or simulate(data['circuit'])
    states = result.components
    channels = []
    used_motors = set()
    for c in data['circuit']['components']:
        if c['kind'] != 'motor_driver' or not states.get(c['id'], {}).get('powered'):
            continue
        if not all(_uno_pin(data, result, c['id'], pin) for pin in ('IN1', 'IN2', 'EN')):
            continue
        for m in data['circuit']['components']:
            if m['kind'] == 'motor' and m['id'] not in used_motors and (
                    (_connected(result, (c['id'], 'OUT1'), (m['id'], '+')) and _connected(result, (c['id'], 'OUT2'), (m['id'], '-'))) or
                    (_connected(result, (c['id'], 'OUT1'), (m['id'], '-')) and _connected(result, (c['id'], 'OUT2'), (m['id'], '+')))):
                used_motors.add(m['id']); channels.append(c['id'])
                break
    sensor = None
    for c in data['circuit']['components']:
        if c['kind'] == 'distance_sensor' and states.get(c['id'], {}).get('powered'):
            trig, echo = _uno_pin(data, result, c['id'], 'TRIG'), _uno_pin(data, result, c['id'], 'ECHO')
            if trig and echo and trig != echo:
                sensor = {'id': c['id'], 'trig': trig, 'echo': echo}
                break
    return {'channels': channels, 'sensor': sensor, 'safe': result.safe_to_run}


def checkpoint(project, course_id, step_id, simulation=None, saved=False, exported=False, rover=None):
    """Return evidence and a useful next action; never trust a completion flag."""
    data = project.data if isinstance(project, MakerProject) else project
    result = simulate(data['circuit'])
    if step_id in ('design', 'shape'):
        needed = 3 if course_id == 'rover' else 2 if course_id in ('barrier', 'own-invention') else 1
        ok = len(data['solids']) >= needed
        return ok, f'{len(data["solids"])} solid parts; need {needed}.'
    if step_id == 'constraint':
        ok = any(s['constraints'] for s in data['sketches'])
        return ok, 'Dimension is constrained.' if ok else 'Add a dimension constraint to a sketch.'
    if step_id == 'wire':
        if course_id in ('barrier', 'own-invention'):
            states = [s for s in result.components.values() if s['kind'] == 'servo']
            ok = result.safe_to_run and any(s.get('powered') for s in states)
            try: run(data)
            except ValueError: ok = False
        else:
            ok = result.safe_to_run and any(s.get('lit') for s in result.components.values())
        return ok, 'Powered circuit works.' if ok else 'Complete the powered circuit and fix wiring errors.'
    if step_id == 'code':
        try:
            outcome = run(data)
            ok = outcome['circuit'].safe_to_run and bool(outcome['servoCommands']) and bool(outcome['variables'])
            return ok, 'A real analog input drives a servo command.' if ok else 'Read a wired analog input and send a servo command.'
        except ValueError as exc:
            return False, str(exc)
    if step_id == 'joint':
        ok = any(j['type'] == 'hinge' and j.get('actuatorId') for j in data['robot']['joints'])
        return ok, 'Servo is mapped to a hinge.' if ok else 'Attach a servo actuator to a hinge joint.'
    if step_id == 'test':
        checks = simulation.checks() if simulation else []
        ok = bool(checks) and bool(getattr(simulation, 'physics', False)) and all(t['passed'] for t in checks) and saved
        return ok, 'Saved project passed its recorded physics tests.' if ok else 'Run all recorded robot checks with the physics engine and save the project. Kinematic previews do not complete this checkpoint.'
    if step_id == 'current':
        ok = result.safe_to_run and any(s.get('lit') and 0 < s.get('currentMA', 0) <= 25 for s in result.components.values())
        return ok, 'LED current is in range.' if ok else 'Light the LED with a series resistor and check its current.'
    if step_id == 'export':
        ok = exported and saved
        return ok, 'Part exported and editable source saved.' if ok else 'Export the selected part and save its editable project.'
    if step_id == 'transform':
        ok = len(data['solids']) >= 2 and any(any(abs(v) > 0 for v in s['position']+s['rotation']) for s in data['solids'])
        return ok, 'Two parts have authored placement.' if ok else 'Create a second part and change a position or rotation.'
    if step_id == 'sensor':
        values = [s.get('voltage') for s in result.components.values() if s['kind'] == 'potentiometer']
        ok = result.safe_to_run and any(v is not None and 0 <= v <= 5 for v in values)
        return ok, 'Powered knob produces an observed analog voltage.' if ok else 'Power the knob and inspect its output voltage.'
    if step_id in ('sensor-code', 'digital'):
        try:
            outcome = run(data)
            ok = bool(outcome['variables']) if step_id == 'sensor-code' else any(s.get('lit') for s in outcome['circuit'].components.values())
            ok = ok and outcome['circuit'].safe_to_run
            return ok, 'Hardware step produced the expected result.' if ok else 'Run the hardware program and inspect its input or indicator state.'
        except ValueError as exc: return False, str(exc)
    if step_id == 'animation':
        from .animation import validate_animation
        try:
            animation = validate_animation(data)
            ok = animation is not None and animation['start'] != animation['end']
            return ok, 'Two distinct hinge keyframes are saved.' if ok else 'Save two different angles on a valid hinge.'
        except ValueError as exc: return False, str(exc)
    if step_id == 'drive-wire':
        wiring = rover_wiring(data, result)
        ok = wiring['safe'] and len(wiring['channels']) >= 2
        return ok, 'Both wheel motors have a powered, controlled driver.' if ok else f'{len(wiring["channels"])} of 2 wheel motors are wired through a powered driver with IN1, IN2 and EN on Uno pins.'
    if step_id == 'sonar-wire':
        sensor = rover_wiring(data, result)['sensor']
        ok = result.safe_to_run and sensor is not None
        return ok, f'Distance sensor TRIG {sensor["trig"]}, ECHO {sensor["echo"]}.' if ok else 'Power the distance sensor and wire TRIG and ECHO to two different Uno pins.'
    if step_id == 'sense-code':
        try:
            outcome = run(data)
            reads = [t for t in outcome['trace'] if t['command'].startswith('read distance ')]
            if outcome['circuit'].safe_to_run and reads:
                name = reads[-1]['command'].rsplit(' ', 1)[1]
                return True, f'The rover sees {reads[-1]["variables"][name]:g} cm ahead.'
            return False, 'Run a program that reads the distance sensor.'
        except ValueError as exc:
            return False, str(exc)
    if step_id == 'avoid':
        from .rover import fingerprint
        decides = any(line.split('#', 1)[0].strip().startswith('if ') for line in data['code']['source'].splitlines())
        current = rover is not None and rover.get('fingerprint') == fingerprint(data)
        ok = current and decides and rover['collisions'] == 0 and rover['path'] >= 1500 and saved
        if ok:
            return True, f'Saved rover travelled {rover["path"] / 1000:.2f} m with no bumps.'
        if not current:
            return False, 'Run the rover arena with the current wiring, code and arena.'
        if not decides:
            return False, 'Use an if … else … end decision so the rover can react.'
        if rover['collisions'] or rover['path'] < 1500:
            return False, f'{rover["collisions"]} bumps and {rover["path"] / 1000:.2f} m travelled; need no bumps and 1.5 m.'
        return False, 'Save the project to keep the passing run.'
    return False, 'This checkpoint is not available.'
