"""Ask Spark. A connected model answers if one is set up in Settings; otherwise Spark answers
from what it knows offline. Only a short summary of the project is ever sent, never files or keys."""
from .workflow import KINDS, kind_of

SYSTEM = """You are Spark, the friendly guide inside Sparky Maker, helping a young maker build a real project.
Answer in at most four short sentences of plain words. Give one next action. Hardware code uses only:
read analog A0 into x, read distance D7 D8 into x, write D13 high, pwm D5 to 0.5, servo D9 to x * 180,
set x to 1, if x < 1 ... else ... end. Mention safety if real electricity or tools are involved.
Say so when you are not sure. Simulations are teaching models, not proof that real hardware is safe."""

ANSWERS = (
    (('hinge', 'pivot', 'axis', 'joint'), 'A hinge joins a fixed part to a moving part. On the Move page set the pivot, where it turns, then drag Try it to check the swing.'),
    (('servo',), 'A servo turns to an angle you ask for. Wire VCC to 5V, GND to GND and SIG to a D pin, then write: servo D9 to 90.'),
    (('resistor', 'ohm'), 'A resistor limits current so an LED does not burn out. 220 ohms is a safe start for an LED on 5V.'),
    (('led', 'light up'), 'An LED needs a path: 5V or a D pin, a resistor, the LED long leg A, then K to GND.'),
    (('pwm', 'speed', 'dim'), 'PWM switches a pin on and off very fast, like a dimmer. Try: pwm D5 to 0.5. It works on D3, D5, D6, D9, D10 and D11.'),
    (('motor', 'driver'), 'A motor needs a driver, because Uno pins are too weak. Wire IN1, IN2 and EN to the Uno and OUT1 and OUT2 to the motor.'),
    (('sensor', 'distance', 'ultrasonic'), 'The distance sensor times an echo. Wire TRIG and ECHO to two D pins, then write: read distance D7 D8 into gap.'),
    (('fillet', 'round', 'bevel', 'chamfer'), 'Select a part, press Round or Bevel, and watch the preview. Choose Pick on the model to pick single edges.'),
    (('sketch', 'outline', 'curve', 'arc'), 'Press Sketch and click corners. In Edit, drag the square dot on an edge to bend it, and add rules like Horizontal or Equal.'),
    (('print', 'stl', '3mf', 'export'), 'Go to Make and export All parts as 3MF, or This part as STL, then open it in your slicer.'),
    (('wire', 'pin', 'connect'), 'Drag from one pin to another to add a wire. Hover over a pin to see its voltage.'),
    (('code', 'loop', 'variable', 'if '), 'Double-click a command on the Code page to add it, then press Run once to watch each line.'),
    (('test', 'check', 'prove'), 'On the Test page press Run all tests. Anything that fails tells you what to fix and where.'),
)


def summary(data, statuses):
    """What Spark may know: counts and status lines. No file paths, names of people or accounts."""
    kind = kind_of(data)
    plan = data['extensions'].get('plan') or {}
    lines = [f'Project kind: {KINDS[kind]["title"] if kind else "not chosen yet"}.', f'Goal: {plan.get("goal", "")[:300] or "none yet"}.']
    lines += [f'{s["title"]}: {s["summary"]}.' for s in statuses if s['onPath']]
    source = data['code']['source'][:2000]
    if source.strip():
        lines.append('Code:\n' + source)
    return '\n'.join(lines)


def local_answer(question, advice):
    words = question.lower()
    for keys, answer in ANSWERS:
        if any(key in words for key in keys):
            return answer
    return 'Here is what I would do next: ' + advice['text']


def connected(config):
    """A model is usable if it has a key, or runs on this computer."""
    return bool(config['key']) or 'localhost' in config['base_url'] or '127.0.0.1' in config['base_url']
