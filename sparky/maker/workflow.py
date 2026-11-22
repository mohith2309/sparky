"""The maker path: what a project is for, how far it has come and the next useful step.

Everything here is worked out from the real project, so nothing is ticked off until the
work exists. Plain Python with no Qt; the web studio follows the same rules
(docs/4.0/WORKFLOW.md).
"""
from html import escape
import re

from .circuits import COMPONENTS, pins_for, simulate
from .code import run
from .project import ProjectError, items, safe_id, text

STAGES = (('plan', 'Plan'), ('design', 'Design'), ('wire', 'Wire'), ('code', 'Code'),
          ('move', 'Move'), ('test', 'Test'), ('make', 'Make'))
STAGE_IDS = tuple(key for key, _ in STAGES)

KINDS = {
    'machine': {'title': 'A moving machine', 'detail': 'Parts, a circuit and code that make something move.',
                'stages': STAGE_IDS, 'goals': ['It moves when I change the input', 'Nothing hits anything while it moves']},
    'rover': {'title': 'A robot car', 'detail': 'Motors and sensors that find their own way.',
              'stages': ('plan', 'design', 'wire', 'code', 'test', 'make'), 'goals': ['It drives around obstacles without bumping']},
    'gadget': {'title': 'A gadget', 'detail': 'A circuit and code. No 3D parts needed.',
               'stages': ('plan', 'wire', 'code', 'test', 'make'), 'goals': ['It reacts when I change the input']},
    'part': {'title': 'A printed part', 'detail': 'One useful object, measured and ready to print.',
             'stages': ('plan', 'design', 'make'), 'goals': ['It is the right size for the job']},
    'animation': {'title': 'An animation', 'detail': 'Parts and hinges, animated to show how it works.',
                  'stages': ('plan', 'design', 'move', 'make'), 'goals': ['The motion looks right from every side']},
}

PLA_GRAMS_PER_MM3 = 1.24e-3


BUILD_DAY = (('print', 'stage-make.png', 'Print the parts', 'Use the 3MF or STL files. Check each part fits your printer first.'),
             ('get', 'part-motor.png', 'Get the parts', 'Everything is on the shopping list in the build sheet.'),
             ('wire', 'stage-wire.png', 'Wire it for real', 'One wire at a time, the same as on screen. Unplug power while you wire.'),
             ('code', 'stage-code.png', 'Send the code', 'Export the Arduino sketch and upload it to your board.'),
             ('power', 'stage-test.png', 'First power-on checks', 'Motors turn the right way, each sensor reads, then a real run.'))


def wire_steps(circuit):
    """Every wire of the circuit as one plain step for wiring the real thing: power first, then ground, then signals."""
    from .viewport import pin_words
    parts = {c['id']: c for c in circuit['components']}

    def end(e):
        part = parts.get(e['componentId'])
        return f'{part["name"]} {pin_words(part["kind"], e["pin"]).split(":")[0]}' if part else e['pin']

    def rank(w):
        pins = {w['from']['pin'], w['to']['pin']}
        return 0 if pins & {'5V', '3V3', 'VCC', 'VM'} else 1 if 'GND' in pins else 2   # A motor's minus leg is not ground.
    steps = []
    for w in sorted(circuit['wires'], key=rank):
        kind = ('Red wire (power)', 'Black wire (ground)', 'Any colour (signal)')[rank(w)]
        steps.append({'id': w['id'], 'text': f'{kind}: {end(w["from"])} to {end(w["to"])}'})
    return steps


def validate_build_day(data):
    """extensions.buildDay: the Build day steps the maker has ticked after doing them for real."""
    day = data['extensions'].get('buildDay')
    if day is None:
        return
    known = {key for key, *_ in BUILD_DAY}
    wires = day.get('wires', []) if isinstance(day, dict) else None
    if not isinstance(wires, list) or len(wires) > 400 or any(not isinstance(w, str) or len(w) > 80 for w in wires) or len(set(wires)) != len(wires):
        raise ProjectError('Build day keeps a list of the wires you have done.')
    if not isinstance(day, dict) or set(day) - {'done', 'wires'} or not isinstance(day.get('done', []), list) \
            or any(not isinstance(k, str) or k not in known for k in day.get('done', [])) or len(set(day.get('done', []))) != len(day.get('done', [])):
        raise ProjectError('Build day keeps a list of the steps you have done.')


def validate_plan(data):
    plan = data['extensions'].get('plan')
    if plan is None:
        return None
    if not isinstance(plan, dict) or set(plan) - {'kind', 'goal', 'goals', 'firstLight'}:
        raise ProjectError('A project plan has a kind, a goal and a list of goals.')
    if type(plan.get('firstLight', False)) is not bool:
        raise ProjectError('First light is on or off.')
    if plan.get('kind') not in KINDS:
        raise ProjectError('Choose what kind of project this is.')
    text(plan.get('goal', ''), 'Project goal', 300, empty=True)
    seen = set()
    for goal in items(plan.get('goals', []), 'Project goals', 20):
        if not isinstance(goal, dict) or set(goal) - {'id', 'text', 'done'}:
            raise ProjectError('A project goal has an id, text and whether it is done.')
        safe_id(goal.get('id'), 'Goal id')
        text(goal.get('text'), 'Goal', 120)
        if type(goal.get('done', False)) is not bool:
            raise ProjectError('A goal is done or not done.')
        if goal['id'] in seen:
            raise ProjectError('Project goals need different ids.')
        seen.add(goal['id'])
    return plan


def kind_of(data):
    """The project's kind: the one its plan names, otherwise what its contents suggest."""
    plan = data['extensions'].get('plan')
    if plan:
        return plan['kind']
    if 'rover' in data['extensions']:
        return 'rover'
    parts, circuit = bool(data['solids']), bool(data['circuit']['components'])
    if data['robot']['joints'] or (parts and circuit):
        return 'machine'
    return 'gadget' if circuit else 'part' if parts else None


def path_of(data):
    """Only a chosen plan narrows the path: what is on the bench so far must not hide a stage."""
    plan = data['extensions'].get('plan')
    return KINDS[plan['kind']]['stages'] if plan else STAGE_IDS


def code_lines(data):
    return [line for line in data['code']['source'].splitlines() if line.split('#', 1)[0].strip()]


def live_circuit(data):
    """The circuit as the code drives it. Outputs set by code leave parts powered that a bare wiring check would flag."""
    try:
        return run(data)['circuit']
    except ValueError:
        return simulate(data['circuit'])


def _plural(count, word):
    return f'{count} {word}{"" if count == 1 else "s"}'


def _problems(result):
    errors = [d for d in result.diagnostics if d['severity'] == 'error']
    warnings = [d for d in result.diagnostics if d['severity'] == 'warning']
    return errors, warnings


def _stage(key, state, summary, on_path=True):
    return {'id': key, 'title': dict(STAGES)[key], 'state': state, 'summary': summary, 'onPath': on_path}


def _plan_stage(data):
    plan = data['extensions'].get('plan')
    if not plan:
        return 'todo', 'Say what you are making'
    return ('done', KINDS[plan['kind']]['title']) if plan.get('goal', '').strip() else ('active', 'Add your goal')


def _design_stage(data):
    used = {s for solid in data['solids'] for s in solid.get('operands', [])}
    count = sum(1 for solid in data['solids'] if solid['id'] not in used)
    return ('done', _plural(count, 'part')) if count else ('todo', 'No parts yet')


def _wire_stage(data, result):
    parts, wires = data['circuit']['components'], data['circuit']['wires']
    if not parts:
        return 'todo', 'No circuit yet'
    errors, warnings = _problems(result)
    if errors:
        return 'problem', _plural(len(errors), 'problem')
    if warnings or not wires:
        return 'active', _plural(len(wires), 'wire') if wires else 'Not wired yet'
    return 'done', f'{_plural(len(parts), "part")}, {_plural(len(wires), "wire")}'


def _code_stage(data):
    lines = code_lines(data)
    if not lines:
        return 'todo', 'Nothing written yet'
    if data['code']['language'] != 'sparky':
        return 'active', 'Runs in the code editor'
    try:
        run(data)
    except ValueError:
        return 'problem', 'Does not run yet'
    return 'done', _plural(len(lines), 'line')


def _move_stage(data):
    hinges = [j for j in data['robot']['joints'] if j['type'] == 'hinge']
    if not hinges:
        return 'todo', 'No hinges yet'
    servos = any(c['kind'] == 'servo' for c in data['circuit']['components'])
    if servos and not any(j.get('actuatorId') for j in hinges):
        return 'active', 'Link a servo'
    return 'done', _plural(len(hinges), 'hinge')


def _test_stage(rows):
    done = [row for row in rows if row['state'] != 'wait']
    failed = sum(1 for row in rows if row['state'] == 'fail')
    if not rows:
        return 'todo', 'Nothing to test yet'
    if failed:
        return 'problem', f'{failed} of {len(rows)} failing'
    if len(done) < len(rows):
        return ('active', f'{len(done)} of {len(rows)} proven') if done else ('todo', 'Not run yet')
    return 'done', f'{len(rows)} of {len(rows)} pass'


def _make_stage(made):
    return ('done', _plural(len(made), 'file') + ' made') if made else ('todo', 'Nothing exported yet')


def test_report(data, simulation=None, rover=None, result=None):
    """Every check this project can prove, in the order a maker would fix them."""
    from .rover import checks as rover_checks, fingerprint
    result = result or live_circuit(data)
    rows = []
    if data['circuit']['components']:
        errors, warnings = _problems(result)
        trouble = errors or warnings
        rows.append({'id': 'wiring', 'title': 'The wiring is safe', 'stage': 'wire', 'state': 'fail' if trouble else 'pass',
                     'detail': trouble[0]['message'] if trouble else 'No shorts, no missing power, no overloaded parts.'})
    if code_lines(data):
        try:
            outcome = run(data)
            rows.append({'id': 'code', 'title': 'The code runs', 'stage': 'code', 'state': 'pass',
                         'detail': f'{_plural(len(outcome["trace"]), "command")} ran in one loop.'})
        except ValueError as exc:
            rows.append({'id': 'code', 'title': 'The code runs', 'stage': 'code', 'state': 'fail', 'detail': str(exc)})
    robot_tests = [t for t in data['robot'].get('tests', []) if not t.get('kind', '').startswith('rover_')]
    if robot_tests:
        recorded = simulation.checks() if simulation is not None and simulation.history else []
        for index, test in enumerate(robot_tests):
            if recorded:
                check = recorded[index]
                angle = check['lastAngle']
                rows.append({'id': f'robot-{index}', 'title': check['name'], 'stage': 'test', 'state': 'pass' if check['passed'] else 'fail',
                             'detail': f'{check["samples"]} samples recorded' + (f', ended at {angle:.1f}°' if angle is not None else '') + '.'})
            else:
                rows.append({'id': f'robot-{index}', 'title': test['name'], 'stage': 'test', 'state': 'wait', 'detail': 'Run the machine to record this.'})
    rover_tests = [t for t in data['robot'].get('tests', []) if t.get('kind', '').startswith('rover_')]
    if rover_tests:
        fresh = rover is not None and rover.get('fingerprint') == fingerprint(data)
        recorded = rover_checks(data, rover) if fresh else []
        for index, test in enumerate(rover_tests):
            if recorded:
                check = recorded[index]
                rows.append({'id': f'rover-{index}', 'title': check['name'], 'stage': 'test', 'state': 'pass' if check['passed'] else 'fail', 'detail': check['detail'] + '.'})
            else:
                rows.append({'id': f'rover-{index}', 'title': test['name'], 'stage': 'test', 'state': 'wait', 'detail': 'Run the rover to record this.'})
    plan = data['extensions'].get('plan') or {}
    for goal in plan.get('goals', []):
        rows.append({'id': 'goal-' + goal['id'], 'goalId': goal['id'], 'title': goal['text'], 'stage': 'plan',
                     'state': 'pass' if goal.get('done') else 'wait', 'detail': 'You checked this yourself.' if goal.get('done') else 'Tick this once you have seen it work.'})
    return rows


def stages(data, simulation=None, rover=None, made=(), result=None):
    """The status of every stage on the bar. `made` lists what was exported this session."""
    result = result or live_circuit(data)
    rows = test_report(data, simulation, rover, result)
    worked = {'plan': _plan_stage(data), 'design': _design_stage(data), 'wire': _wire_stage(data, result),
              'code': _code_stage(data), 'move': _move_stage(data), 'test': _test_stage(rows), 'make': _make_stage(made)}
    path = path_of(data)
    out = []
    for key, _title in STAGES:
        state, summary = worked[key]
        if key in path:
            out.append(_stage(key, state, summary))
        else:   # off this project's path: quiet unless work has been done there anyway
            out.append(_stage(key, state if state != 'todo' else 'skip', summary if state != 'todo' else 'Not needed', False))
    return out


def _advice(stage, text_, action, focus=None):
    return {'stage': stage, 'text': text_, 'action': action, 'focus': focus}


def next_step(data, simulation=None, rover=None, made=(), result=None):
    """One clear thing to do next, with the place to do it."""
    result = result or live_circuit(data)
    statuses = {s['id']: s for s in stages(data, simulation, rover, made, result)}
    for key in path_of(data):
        status = statuses[key]
        if status['state'] == 'done':
            continue
        if key == 'plan':
            return _advice('plan', 'Start by saying what you are making. Your path adapts to it.', 'Open the plan', 'plan-kind')
        if key == 'design':
            return _advice('design', 'Add your first part. A box is a good start, and you can change it any time.', 'Go to Design', 'tool-box')
        if key == 'wire':
            parts = data['circuit']['components']
            if not any(c['kind'] == 'uno' for c in parts):
                return _advice('wire', 'Every circuit starts with a board. Add an Arduino Uno from the parts list.', 'Go to Wire', 'parts-list')
            errors, warnings = _problems(result)
            if not errors and code_lines(data) and statuses['code']['state'] == 'problem':
                continue    # parts driven by code look unpowered until the code runs, so fix the code first
            names = {c['id']: c['name'] for c in parts}
            for problem in errors + warnings:
                who = names.get(problem.get('componentId'))
                return _advice('wire', f'{who}: {problem["message"]}' if who else problem['message'], 'Fix the wiring', 'wire-problems')
            if len(parts) < 2:
                return _advice('wire', 'Now add the part you want to control, like an LED or a servo.', 'Go to Wire', 'parts-list')
            return _advice('wire', 'Click a pin, then click another pin to join them with a wire.', 'Go to Wire', 'circuit-canvas')
        if key == 'code':
            if not code_lines(data):
                return _advice('code', 'Write your first line of code. Double-click a command to add it.', 'Go to Code', 'code-commands')
            if data['code']['language'] == 'sparky':
                try:
                    run(data)
                except ValueError as exc:
                    return _advice('code', str(exc), 'Fix the code', 'code-editor')
            continue
        if key == 'move':
            visible = len(data['solids'])
            if status['state'] == 'active':
                return _advice('move', 'Link your hinge to the servo so your code can drive it.', 'Go to Move', 'joint-servo')
            if visible < 2:
                return _advice('design', 'A hinge joins two parts. Add a second part first.', 'Go to Design', 'tool-box')
            return _advice('move', 'Add a hinge so one part can turn against another.', 'Go to Move', 'add-hinge')
        if key == 'test':
            rows = test_report(data, simulation, rover, result)
            failing = next((row for row in rows if row['state'] == 'fail'), None)
            if failing:
                return _advice(failing['stage'] if failing['stage'] != 'plan' else 'test', f'{failing["title"]}: {failing["detail"]}', 'See the test', 'test-report')
            if not rows:
                return _advice('test', 'Add checks so your project can prove it works.', 'Go to Test', 'test-report')
            if any(row['state'] == 'wait' and row['stage'] != 'plan' for row in rows):
                return _advice('test', 'Everything is ready. Run the tests and see if it really works.', 'Go to Test', 'run-tests')
            goal = next((row for row in rows if row['state'] == 'wait'), None)
            if goal:
                return _advice('test', f'Have you seen this work? "{goal["title"]}"', 'Tick it off', 'test-report')
            continue
        if key == 'make':
            return _advice('make', 'Your project works. Export what you need to build it for real.', 'Go to Make', 'make-list')
    return _advice('make', 'Everything on your path is done. Change something and make it your own.', 'See what you made', None)


def _ohms(value):
    return f'{value / 1000:g} kΩ' if value >= 1000 else f'{value:g} Ω'


def _part_label(component):
    kind, properties = component['kind'], component['properties']
    if kind == 'resistor':
        return 'Resistor ' + _ohms(properties.get('resistance', 220))
    if kind == 'potentiometer':
        return 'Potentiometer ' + _ohms(properties.get('resistance', 10000))
    return COMPONENTS[kind]['name']


def build_sheet(data, geometry=None):
    """Everything needed to build the real thing: parts, shopping list, wiring and hinges."""
    used = {s for solid in data['solids'] for s in solid.get('operands', [])}
    printed = []
    for solid in data['solids']:
        if solid['id'] in used:
            continue
        row = {'name': solid['name'], 'size': None, 'volume': None, 'grams': None}
        if geometry is not None and solid['id'] in geometry.meshes:
            bounds = geometry.meshes[solid['id']].bounds()
            row['size'] = [round(b - a, 1) for a, b in bounds]
            try:
                row['volume'] = geometry.volume(solid['id'])
                row['grams'] = round(row['volume'] * PLA_GRAMS_PER_MM3, 1)
            except ValueError:
                pass
        printed.append(row)
    counts = {}
    for component in data['circuit']['components']:
        label = _part_label(component)
        counts[label] = counts.get(label, 0) + 1
    names = {c['id']: c['name'] for c in data['circuit']['components']}
    wiring = [{'from': f'{names[w["from"]["componentId"]]} {w["from"]["pin"]}', 'to': f'{names[w["to"]["componentId"]]} {w["to"]["pin"]}',
               'color': w.get('color')} for w in data['circuit']['wires']]
    board_pins = []
    if data['circuit']['components']:
        boards = {c['id'] for c in data['circuit']['components'] if c['kind'] == 'uno'}
        for net in simulate(data['circuit']).nets:
            pins = [p['pin'] for p in net if p['componentId'] in boards]
            others = [f'{names[p["componentId"]]} {p["pin"]}' for p in net if p['componentId'] not in boards]
            if pins and others:
                board_pins.append({'pin': ' + '.join(pins), 'goesTo': ', '.join(others)})
    solids = {s['id']: s['name'] for s in data['solids']}
    hinges = [{'name': j.get('name', 'Hinge'), 'fixed': solids[j['parentId']], 'moving': solids[j['childId']],
               'limits': j.get('limits', [-180, 180]), 'servo': names.get(j.get('actuatorId'))}
              for j in data['robot']['joints'] if j['type'] == 'hinge']
    plan = data['extensions'].get('plan') or {}
    return {'name': data['name'], 'goal': plan.get('goal', ''), 'printed': printed,
            'shopping': [{'item': label, 'count': count} for label, count in counts.items()],
            'wires': len(data['circuit']['wires']), 'wiring': wiring, 'pins': board_pins, 'hinges': hinges,
            'code': data['code']['source']}


def sheet_html(sheet):
    """The build sheet as one self-contained page. Every value is escaped: project files are untrusted."""
    def table(head, rows):
        cells = ''.join(f'<th>{escape(h)}</th>' for h in head)
        body = ''.join('<tr>' + ''.join(f'<td>{escape(str(c))}</td>' for c in row) + '</tr>' for row in rows)
        return f'<table cellpadding="5" cellspacing="0" width="100%"><thead><tr>{cells}</tr></thead><tbody>{body}</tbody></table>'
    html = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
            f'<title>{escape(sheet["name"])}: build sheet</title><style>',
            'body{font:15px/1.5 -apple-system,"Segoe UI",Roboto,sans-serif;color:#141413;background:#faf9f5;max-width:46rem;margin:0 auto;padding:2rem 1rem}',
            'h1{font-size:2rem;margin:0 0 .25rem}h2{font-size:1.1rem;margin:2rem 0 .5rem}p{margin:.25rem 0 1rem;color:#5f5d56}',
            'table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:.35rem .6rem .35rem 0;border-bottom:1px solid #e2ded2;vertical-align:top}',
            'th{font-size:.75rem;color:#6f6d66}pre{background:#f1efe7;padding:.8rem;border-radius:8px;overflow:auto;font:13px/1.45 ui-monospace,Menlo,Consolas,monospace}',
            '@media print{body{background:#fff;padding:0}}</style></head><body>',
            f'<h1>{escape(sheet["name"])}</h1>']
    if sheet['goal']:
        html.append(f'<p>{escape(sheet["goal"])}</p>')
    if sheet['shopping']:
        html.append('<h2>Shopping list</h2>')
        rows = [(s['count'], s['item']) for s in sheet['shopping']]
        if sheet['wires']:
            rows.append((sheet['wires'], 'Jumper wires'))
        html.append(table(['How many', 'Part'], rows))
    if sheet['printed']:
        html.append('<h2>Parts to print</h2>')
        html.append(table(['Part', 'Size (mm)', 'PLA estimate'], [
            (p['name'], ' × '.join(f'{v:g}' for v in p['size']) if p['size'] else '', f'{p["grams"]:g} g' if p['grams'] is not None else '')
            for p in sheet['printed']]))
    if sheet['pins']:
        html.append('<h2>Board pins</h2>')
        html.append(table(['Pin', 'Goes to'], [(p['pin'], p['goesTo']) for p in sheet['pins']]))
    if sheet['wiring']:
        html.append('<h2>Every wire</h2>')
        html.append(table(['From', 'To'], [(w['from'], w['to']) for w in sheet['wiring']]))
    if sheet['hinges']:
        html.append('<h2>Hinges</h2>')
        html.append(table(['Hinge', 'Fixed part', 'Moving part', 'Range', 'Driven by'], [
            (h['name'], h['fixed'], h['moving'], f'{h["limits"][0]:g}° to {h["limits"][1]:g}°', h['servo'] or 'By hand') for h in sheet['hinges']]))
    if sheet['code'].strip():
        html.append(f'<h2>Code</h2><pre>{escape(sheet["code"])}</pre>')
    html.append('<p>Made with Sparky. Simulations are teaching models: test the real thing carefully.</p></body></html>')
    return ''.join(html)


def safe_filename(name, fallback='project'):
    cleaned = re.sub(r'[^A-Za-z0-9 _-]+', '', name).strip().replace(' ', '-').lower()
    return cleaned[:60] or fallback
