"""Versioned, bounded and deterministic JSON shared by desktop and web.

All dimensions are millimetres and all angles are degrees. Geometry caches,
credentials, paths and runtime state deliberately do not belong in projects.
"""
from copy import deepcopy
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import uuid

from .constraints import check as check_rule

FORMAT = 'sparky-maker'
SCHEMA_VERSION = 1
MAX_BYTES = 8 * 1024 * 1024
MAX_ENTRIES = 1000


class ProjectError(ValueError):
    pass


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def identifier():
    return str(uuid.uuid4())


def new_project(name='Untitled maker project'):
    now = timestamp()
    return {'format': FORMAT, 'schemaVersion': SCHEMA_VERSION, 'id': identifier(),
            'name': name, 'units': 'mm', 'revision': 0, 'createdAt': now, 'updatedAt': now,
            'sketches': [], 'solids': [], 'circuit': {'components': [], 'wires': []},
            'robot': {'joints': [], 'scenario': {'gravity': -9.81, 'duration': 5}, 'tests': []},
            'code': {'language': 'sparky', 'source': ''}, 'courses': {'completed': []},
            'appearance': {'theme': 'daylight', 'accent': '#d97757'}, 'extensions': {}}


def number(value, label, minimum=-100000, maximum=100000):
    if type(value) not in (int, float) or not math.isfinite(value) or not minimum <= value <= maximum:
        raise ProjectError(f'{label} must be a finite number from {minimum} to {maximum}.')
    return value


def text(value, label, maximum=200, empty=False):
    if not isinstance(value, str) or len(value) > maximum or (not empty and not value.strip()):
        raise ProjectError(f'{label} must be text with at most {maximum} characters.')
    return value


def safe_id(value, label):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', value) or value in ('__proto__', 'prototype', 'constructor'):
        raise ProjectError(f'{label} must use 1 to 100 letters, digits, underscores or hyphens.')
    return value


def items(value, label, maximum=MAX_ENTRIES):
    if not isinstance(value, list) or len(value) > maximum:
        raise ProjectError(f'{label} must be a list with at most {maximum} entries.')
    return value


def vector(value, label, size=3):
    if not isinstance(value, list) or len(value) != size:
        raise ProjectError(f'{label} needs {size} coordinates.')
    for n in value:
        number(n, label)


def _orient(a, b, c):
    turn = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return 0 if abs(turn) < 1e-9 else 1 if turn > 0 else -1


def _within(a, b, p):
    return (min(a[0], b[0]) - 1e-9 <= p[0] <= max(a[0], b[0]) + 1e-9
            and min(a[1], b[1]) - 1e-9 <= p[1] <= max(a[1], b[1]) + 1e-9)


def _touch(a, b, c, d):
    """Do segments ab and cd cross or touch?"""
    o1, o2, o3, o4 = _orient(a, b, c), _orient(a, b, d), _orient(c, d, a), _orient(c, d, b)
    if o1 != o2 and o3 != o4:
        return True
    return ((o1 == 0 and _within(a, b, c)) or (o2 == 0 and _within(a, b, d))
            or (o3 == 0 and _within(c, d, a)) or (o4 == 0 and _within(c, d, b)))


def signed_area(points):
    return sum(points[i][0] * points[(i + 1) % len(points)][1] - points[(i + 1) % len(points)][0] * points[i][1]
               for i in range(len(points))) / 2


def arc_points(a, b, bulge, segments):
    """Points strictly between a and b on an arc. Bulge is tan(sweep / 4): 0 is straight, 1 a half circle,
    and a positive bulge sweeps counter-clockwise, so it curves to the right of the direction of travel."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    chord = math.hypot(dx, dy)
    sweep = 4 * math.atan(bulge)
    radius = chord / (2 * math.sin(abs(sweep) / 2))
    reach = (1 - bulge * bulge) / (4 * bulge) * chord
    cx, cy = (a[0] + b[0]) / 2 - dy / chord * reach, (a[1] + b[1]) / 2 + dx / chord * reach
    start = math.atan2(a[1] - cy, a[0] - cx)
    return [[cx + radius * math.cos(start + sweep * k / segments), cy + radius * math.sin(start + sweep * k / segments)]
            for k in range(1, segments)]


def arc_steps(bulge, step):
    return max(2, math.ceil(4 * math.atan(abs(bulge)) / step))


def smooth_ring(points, steps=12):
    """A closed spline through every corner (uniform Catmull-Rom), as `steps` straight pieces per span."""
    ring, n = [], len(points)
    for i in range(n):
        p0, p1, p2, p3 = points[i - 1], points[i], points[(i + 1) % n], points[(i + 2) % n]
        for k in range(steps):
            t = k / steps
            ring.append([.5 * (2 * p1[a] + (p2[a] - p0[a]) * t + (2 * p0[a] - 5 * p1[a] + 4 * p2[a] - p3[a]) * t * t
                               + (3 * p1[a] - p0[a] - 3 * p2[a] + p3[a]) * t ** 3) for a in (0, 1)])
    return ring


def entity_ring(entity, step=math.pi / 24, spans=12):
    return smooth_ring(entity['points'], spans) if entity.get('smooth') else outline_ring(entity['points'], entity.get('bulges'), step)


def outline_ring(points, bulges=None, step=math.pi / 24):
    """An outline's boundary as straight segments, with each arc followed in steps of at most `step` radians."""
    if not bulges or not any(bulges):
        return [list(p) for p in points]
    ring = []
    for i, point in enumerate(points):
        ring.append(list(point))
        if bulges[i]:
            ring.extend(arc_points(point, points[(i + 1) % len(points)], bulges[i], arc_steps(bulges[i], step)))
    return ring


def outline_area(points, bulges=None):
    """Exact signed area: the corners' polygon plus the circular segment each arc adds or takes away."""
    area = signed_area(points)
    for i, bulge in enumerate(bulges or []):
        if bulge:
            a, b = points[i], points[(i + 1) % len(points)]
            sweep = 4 * math.atan(abs(bulge))
            radius = math.hypot(b[0] - a[0], b[1] - a[1]) / (2 * math.sin(sweep / 2))
            area += math.copysign(radius * radius / 2 * (sweep - math.sin(sweep)), bulge)
    return area


def smooth_outline(points):
    """A spline outline: 3 to 60 corners, and the curve through them must not cross itself."""
    _simple_ring(points)
    if len(points) > 60:
        raise ProjectError('A smooth outline can have at most 60 points.')
    _simple_ring(smooth_ring(points, 4), 1000)
    return points


def outline(points, bulges=None):
    """A freeform sketch outline: a simple closed shape of straight edges and arcs (docs/4.0/SHARED-FORMAT-ADDITIONS.md)."""
    if bulges is not None:
        if not isinstance(bulges, list) or not isinstance(points, list) or len(bulges) != len(points):
            raise ProjectError('An outline needs one bulge per edge.')
        for bulge in bulges:
            number(bulge, 'Edge bulge', -8, 8)
        if sum(1 for b in bulges if b) > 60:
            raise ProjectError('An outline can have at most 60 curved edges.')
    _simple_ring(points)
    if bulges and any(bulges):
        _simple_ring(outline_ring(points, bulges, math.pi / 4), 1000)
    return points


def _simple_ring(points, limit=200):
    if not isinstance(points, list) or not 3 <= len(points) <= limit:
        raise ProjectError('A sketch outline needs 3 to 200 points.')
    for point in points:
        if not isinstance(point, list) or len(point) != 2:
            raise ProjectError('Each outline point needs an x and a y.')
        for n in point:
            number(n, 'Outline point')
    n = len(points)
    for i in range(n):
        a, b, c = points[i - 1], points[i], points[(i + 1) % n]
        if a == b:
            raise ProjectError('Outline points must not repeat one after another.')
        # a corner that doubles straight back would make a zero-width spike
        if _orient(a, b, c) == 0 and (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < 0:
            raise ProjectError('An outline must not fold back on itself.')
    if abs(signed_area(points)) < 1e-6:
        raise ProjectError('An outline must enclose an area.')
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue    # the closing edge meets the first edge at their shared corner
            if _touch(points[i], points[i + 1], points[j], points[(j + 1) % n]):
                raise ProjectError('An outline must not cross or touch itself.')
    return points


def extent(entity, axis):
    """(low, high) of a sketch entity along local axis 0 (x) or 1 (y)."""
    if entity['type'] == 'profile':
        values = [p[axis] for p in entity_ring(entity)]
        return min(values), max(values)
    centre = entity['x' if axis == 0 else 'y']
    half = entity['width' if axis == 0 else 'height'] / 2 if entity['type'] == 'rectangle' else entity['radius']
    return centre - half, centre + half


def _unique(entries, label):
    seen = set()
    for entry in items(entries, label):
        if not isinstance(entry, dict):
            raise ProjectError(f'Every {label} entry must be an object.')
        key = safe_id(entry.get('id'), f'{label} ID')
        if key in seen:
            raise ProjectError(f'Duplicate {label} ID: {key}')
        seen.add(key)
    return seen


MAX_IMPORT_TRIANGLES = 20000
MAX_IMPORT_STEP = 4_000_000     # base64 characters


def validate_import(solid):
    """A part from another program: a bounded triangle mesh, optionally with its STEP source."""
    text(solid.get('source'), 'Imported file name', 200)
    mesh = solid.get('mesh')
    if not isinstance(mesh, dict) or set(mesh) != {'vertices', 'triangles'}:
        raise ProjectError('An imported part needs a mesh.')
    vertices, triangles = mesh['vertices'], mesh['triangles']
    if not isinstance(vertices, list) or not isinstance(triangles, list) or len(vertices) % 3 or len(triangles) % 3 or not triangles:
        raise ProjectError('An imported mesh must list whole points and triangles.')
    if len(triangles) > 3 * MAX_IMPORT_TRIANGLES or len(vertices) > 9 * MAX_IMPORT_TRIANGLES:
        raise ProjectError(f'Imported meshes can have at most {MAX_IMPORT_TRIANGLES} triangles.')
    if any(type(v) not in (int, float) or not -100000 <= v <= 100000 for v in vertices):
        raise ProjectError('Imported mesh points must be numbers within 100 metres.')
    count = len(vertices) // 3
    if any(type(i) is not int or not 0 <= i < count for i in triangles):
        raise ProjectError('An imported triangle points at a missing corner.')
    step = solid.get('step')
    if step is not None and (not isinstance(step, str) or len(step) > MAX_IMPORT_STEP or not re.fullmatch(r'[A-Za-z0-9+/=]*', step)):
        raise ProjectError('The stored STEP file is not valid.')


def validate_project(data):
    """Validate before replacing any document; returns the original object."""
    if not isinstance(data, dict) or data.get('format') != FORMAT:
        raise ProjectError('This is not a Sparky maker project.')
    if data.get('schemaVersion') != SCHEMA_VERSION:
        raise ProjectError('This project version is not supported. Update Sparky to open it.')
    # Also reject NaN/Infinity and excessively nested/non-JSON payloads.
    try:
        encoded = json.dumps(data, allow_nan=False)
    except (ValueError, TypeError, RecursionError) as exc:
        raise ProjectError('Project contains invalid JSON values.') from exc
    if len(encoded.encode('utf-8')) > MAX_BYTES:
        raise ProjectError('Maker projects must be smaller than 8 MB.')
    safe_id(data.get('id'), 'Project ID')
    text(data.get('name'), 'Project name', 120)
    if data.get('units') != 'mm':
        raise ProjectError('Project units must be mm.')
    if type(data.get('revision')) is not int or not 0 <= data['revision'] < 2**53:
        raise ProjectError('Project revision must be a nonnegative integer.')
    for field in ('createdAt', 'updatedAt'):
        try:
            datetime.fromisoformat(text(data.get(field), field, 60).replace('Z', '+00:00'))
        except ValueError as exc:
            raise ProjectError(f'{field} must be an ISO date.') from exc
    sketches = data.get('sketches')
    sketch_ids = _unique(sketches, 'sketches')
    for sketch in sketches:
        text(sketch.get('name'), 'Sketch name')
        if sketch.get('plane') not in ('XY', 'XZ', 'YZ'):
            raise ProjectError('Sketch plane must be XY, XZ or YZ.')
        entity_ids = _unique(sketch.get('entities'), 'sketch entities')
        if not entity_ids:
            raise ProjectError('A sketch needs at least one closed shape.')
        for entity in sketch['entities']:
            kind = entity.get('type')
            if kind not in ('rectangle', 'circle', 'polygon', 'profile'):
                raise ProjectError('Supported sketch shapes are rectangle, circle, polygon and outline.')
            if kind == 'profile':
                if 'smooth' in entity and entity['smooth'] is not True:
                    raise ProjectError('A smooth outline is marked with true.')
                if entity.get('smooth'):
                    if 'bulges' in entity:
                        raise ProjectError('An outline is either smooth or has arcs, not both.')
                    smooth_outline(entity.get('points'))
                else:
                    outline(entity.get('points'), entity.get('bulges'))
                continue
            for axis in ('x', 'y'):
                number(entity.get(axis), 'Sketch coordinate')
            for dim in (('width', 'height') if kind == 'rectangle' else ('radius',)):
                number(entity.get(dim), f'Sketch {dim}', 0.01, 10000)
            if kind == 'polygon' and (type(entity.get('sides')) is not int or not 3 <= entity['sides'] <= 12):
                raise ProjectError('A polygon needs a whole number of sides from 3 to 12.')
        for constraint in items(sketch.get('constraints', []), 'constraints'):
            if not isinstance(constraint, dict) or not isinstance(constraint.get('entityId'), str) or constraint['entityId'] not in entity_ids:
                raise ProjectError('A constraint must refer to an existing sketch entity.')
            entity = next(e for e in sketch['entities'] if e['id'] == constraint['entityId'])
            if 'kind' in constraint:
                if entity['type'] != 'profile':
                    raise ProjectError('Geometric rules apply to outlines.')
                try:
                    check_rule(entity['points'], constraint)
                except ValueError as exc:
                    raise ProjectError(str(exc)) from exc
                continue
            axis = constraint.get('property')
            if axis not in ('x', 'y', 'width', 'height', 'radius') or axis not in entity:
                raise ProjectError('A dimensional constraint needs a valid shape property.')
            number(constraint.get('value'), 'Constraint value', -10000, 10000)
            if entity[axis] != constraint['value']:
                raise ProjectError('Shape dimensions must satisfy their constraints.')
    solids = data.get('solids')
    solid_ids = _unique(solids, 'solids')
    built = set()
    for solid in solids:
        text(solid.get('name'), 'Solid name')
        op = solid.get('operation')
        if op == 'extrude':
            if not isinstance(solid.get('sketchId'), str) or solid['sketchId'] not in sketch_ids:
                raise ProjectError('An extrusion must reference an existing sketch.')
            number(solid.get('depth'), 'Extrusion depth', 0.01, 10000)
        elif op == 'revolve':
            if not isinstance(solid.get('sketchId'), str) or solid['sketchId'] not in sketch_ids:
                raise ProjectError('A revolve must reference an existing sketch.')
            number(solid.get('angle'), 'Revolve angle', 1, 360)
            if solid.get('axis') not in ('X', 'Y'):
                raise ProjectError('Revolve around the sketch X or Y axis.')
            sketch = next(s for s in sketches if s['id'] == solid['sketchId'])
            across = [extent(e, 1 if solid['axis'] == 'X' else 0) for e in sketch['entities']]
            low, high = min(a for a, _ in across), max(b for _, b in across)
            if low < 0 < high or low == high == 0:
                raise ProjectError('A revolved sketch must stay on one side of its axis.')
        elif op in ('fillet', 'chamfer', 'shell', 'pattern', 'mirror'):
            operands = solid.get('operands')
            if not isinstance(operands, list) or len(operands) != 1 or not isinstance(operands[0], str) or operands[0] not in built:
                raise ProjectError(('A pattern or mirror' if op in ('pattern', 'mirror') else 'Rounding, bevelling or hollowing')
                                   + ' needs one earlier part.')
            if op == 'shell':
                number(solid.get('thickness'), 'Wall thickness', 0.01, 1000)
                if solid.get('openFace') not in ('top', 'bottom'):
                    raise ProjectError('A hollow part opens at its top or bottom.')
            elif op == 'mirror':
                if solid.get('plane') not in ('XY', 'XZ', 'YZ'):
                    raise ProjectError('Mirror across the XY, XZ or YZ plane.')
            elif op == 'pattern':
                if type(solid.get('count')) is not int or not 2 <= solid['count'] <= 32:
                    raise ProjectError('A pattern makes 2 to 32 copies.')
                if solid.get('pattern') == 'linear':
                    vector(solid.get('offset'), 'Pattern offset')
                    if not any(solid['offset']):
                        raise ProjectError('A row pattern needs a spacing that is not zero.')
                elif solid.get('pattern') == 'circular':
                    number(solid.get('angle'), 'Pattern angle', 1, 360)
                    if solid.get('axis') not in ('X', 'Y', 'Z'):
                        raise ProjectError('Turn a circular pattern around the X, Y or Z axis.')
                else:
                    raise ProjectError('A pattern is linear (in a row) or circular (around an axis).')
            else:
                number(solid.get('radius'), 'Edge size', 0.01, 1000)
                edges = solid.get('edges')
                if isinstance(edges, dict):
                    near = edges.get('near')
                    if set(edges) != {'near'} or not isinstance(near, list) or not 1 <= len(near) <= 64:
                        raise ProjectError('Picked edges need 1 to 64 points.')
                    for point in near:
                        vector(point, 'Picked edge')
                elif edges not in ('all', 'vertical', 'top', 'bottom'):
                    raise ProjectError('Choose all, vertical, top or bottom edges.')
        elif op == 'import':
            validate_import(solid)
        elif op in ('union', 'cut', 'intersect'):
            operands = solid.get('operands')
            if not isinstance(operands, list) or len(operands) != 2 or any(not isinstance(s,str) or s not in built for s in operands):
                raise ProjectError('Boolean operations need two earlier solids, without cycles.')
            if operands[0] == operands[1]:
                raise ProjectError('Choose two different solids for a boolean operation.')
        else:
            raise ProjectError('Unknown solid operation.')
        vector(solid.get('position'), 'Solid position')
        vector(solid.get('rotation'), 'Solid rotation')
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(solid.get('color', ''))):
            raise ProjectError('Solid colors use #RRGGBB.')
        built.add(solid['id'])
    circuit = data.get('circuit')
    if not isinstance(circuit, dict):
        raise ProjectError('Circuit must be an object.')
    components = circuit.get('components')
    component_ids = _unique(components, 'components')
    from .circuits import COMPONENTS, pins_for
    by_id = {}
    for component in components:
        if not isinstance(component.get('kind'), str) or component['kind'] not in COMPONENTS:
            raise ProjectError('Unknown circuit component.')
        text(component.get('name'), 'Component name')
        vector(component.get('position'), 'Component position', 2)
        if not isinstance(component.get('properties'), dict):
            raise ProjectError('Component properties must be an object.')
        for key, value in component['properties'].items():
            if key in ('value', 'resistance', 'angle', 'speed'):
                number(value, f'Component {key}')
            elif key in ('pressed',):
                if type(value) is not bool:
                    raise ProjectError(f'Component {key} must be true or false.')
            elif key == 'outputs':
                if not isinstance(value, dict) or any(pin not in pins_for(component) for pin in value):
                    raise ProjectError('Board outputs must name supported pins.')
                for voltage in value.values():
                    number(voltage, 'Output voltage', 0, 5)
            else:
                raise ProjectError(f'Unsupported component property: {key}')
        by_id[component['id']] = component
    _unique(circuit.get('wires'), 'wires')
    for wire in circuit['wires']:
        for end in ('from', 'to'):
            endpoint = wire.get(end)
            if not isinstance(endpoint, dict) or not isinstance(endpoint.get('componentId'),str) or endpoint['componentId'] not in component_ids:
                raise ProjectError('Wire endpoints must reference existing components.')
            if endpoint.get('pin') not in pins_for(by_id[endpoint['componentId']]):
                raise ProjectError('Wire endpoint pin does not exist.')
        if wire['from'] == wire['to']:
            raise ProjectError('A wire must join two different pins.')
        if 'color' in wire and not re.fullmatch(r'#[0-9a-fA-F]{6}', str(wire['color'])):
            raise ProjectError('Wire colors use #RRGGBB.')
    robot = data.get('robot')
    if not isinstance(robot, dict):
        raise ProjectError('Robot must be an object.')
    _unique(robot.get('joints'), 'robot joints')
    for joint in robot['joints']:
        if any(not isinstance(joint.get(key),str) or joint[key] not in solid_ids for key in ('parentId','childId')):
            raise ProjectError('Robot joints must reference existing solids.')
        if joint['parentId'] == joint['childId']:
            raise ProjectError('A joint needs two different parts.')
        if joint.get('type') not in ('fixed', 'hinge'):
            raise ProjectError('Supported joints are fixed and hinge.')
        vector(joint.get('axis', [0, 0, 1]), 'Joint axis')
        if sum(n*n for n in joint.get('axis', [0, 0, 1])) < 1e-12:
            raise ProjectError('Joint axis cannot be zero.')
        vector(joint.get('origin', [0, 0, 0]), 'Joint origin')
        limits = joint.get('limits', [-180, 180])
        vector(limits, 'Joint limits', 2)
        if limits[0] >= limits[1]:
            raise ProjectError('Joint minimum must be below its maximum.')
        actuator = joint.get('actuatorId')
        if actuator is not None and (not isinstance(actuator,str) or actuator not in by_id or by_id[actuator]['kind'] != 'servo'):
            raise ProjectError('A joint actuator must reference a servo.')
    # An assembly is a forest; one parent per child, no cycles.
    parents = {}
    for joint in robot['joints']:
        if joint['childId'] in parents:
            raise ProjectError('Each robot part can have one parent joint.')
        parents[joint['childId']] = joint['parentId']
    for child in parents:
        seen = {child}
        parent = parents[child]
        while parent in parents:
            if parent in seen:
                raise ProjectError('Robot assembly cannot contain a cycle.')
            seen.add(parent)
            parent = parents[parent]
    scenario = robot.get('scenario')
    if not isinstance(scenario, dict):
        raise ProjectError('Robot scenario must be an object.')
    number(scenario.get('gravity', -9.81), 'Gravity', -30, 0)
    number(scenario.get('duration', 5), 'Simulation duration', 0.1, 120)
    joint_ids = {j['id'] for j in robot['joints']}
    for test in items(robot.get('tests', []), 'robot tests', 100):
        if not isinstance(test, dict) or test.get('kind') not in ('angle_range','reaches_angle','rover_no_collision','rover_travel'):
            raise ProjectError('Robot tests must be angle-range, target or rover checks.')
        text(test.get('name'), 'Robot test name', 200)
        if test['kind'].startswith('rover_'):
            from .rover import validate_tests
            validate_tests(test)
            continue
        if not isinstance(test.get('jointId'),str) or test['jointId'] not in joint_ids:
            raise ProjectError('Robot checks must reference an existing joint.')
        if test['kind'] == 'angle_range':
            number(test.get('minimum'), 'Test minimum angle', -720, 720)
            number(test.get('maximum'), 'Test maximum angle', -720, 720)
            if test['minimum'] > test['maximum']:
                raise ProjectError('Test minimum must not exceed its maximum.')
        else:
            number(test.get('target'), 'Target angle', -720, 720)
            number(test.get('tolerance',5), 'Target tolerance', 0, 180)
    code = data.get('code')
    if not isinstance(code, dict) or code.get('language') not in ('sparky', 'arduino', 'python'):
        raise ProjectError('Choose a supported code language.')
    text(code.get('source'), 'Code', 200000, empty=True)
    if not isinstance(data.get('courses'), dict):
        raise ProjectError('Course progress must be an object.')
    for entry in items(data['courses'].get('completed'), 'course progress', 2000):
        text(entry, 'Course checkpoint', 100)
    active_course = data['courses'].get('active')
    if active_course is not None and (not isinstance(active_course, str) or not re.fullmatch(r'[a-z0-9-]{1,80}', active_course)):
        raise ProjectError('Active course must be a portable course ID.')
    appearance = data.get('appearance')
    if not isinstance(appearance, dict) or appearance.get('theme') not in ('daylight', 'midnight', 'candy', 'contrast'):
        raise ProjectError('Choose a supported base theme.')
    if not re.fullmatch(r'#[0-9a-fA-F]{6}', str(appearance.get('accent', ''))):
        raise ProjectError('Accent color uses #RRGGBB.')
    custom = appearance.get('customColors', {})
    allowed_colors = {'bg', 'surface', 'panel', 'panel2', 'text', 'muted', 'border', 'editor_bg', 'stage_bg', 'stage_grid'}
    if not isinstance(custom, dict) or any(key not in allowed_colors for key in custom):
        raise ProjectError('Custom theme contains an unsupported color token.')
    if any(not re.fullmatch(r'#[0-9a-fA-F]{6}', str(value)) for value in custom.values()):
        raise ProjectError('Custom theme colors must use #RRGGBB.')
    if 'fontScale' in appearance:
        number(appearance['fontScale'], 'Text scale', .8, 1.5)
    if 'reducedMotion' in appearance and not isinstance(appearance['reducedMotion'], bool):
        raise ProjectError('Reduced motion must be a checkbox value.')
    if not isinstance(data.get('extensions'), dict):
        raise ProjectError('Project extensions must be an object.')
    from .animation import validate_animation
    from .rover import validate_rover
    from .workflow import validate_build_day, validate_plan
    validate_animation(data)
    validate_rover(data)
    validate_plan(data)
    validate_build_day(data)
    return data


class MakerProject:
    """Transactional edits, undo/redo, atomic saves and immutable versions."""
    def __init__(self, data=None):
        self.data = deepcopy(validate_project(data if data is not None else new_project()))
        self.path = None
        self._undo = []
        self._redo = []
        self.saved_revision = self.data['revision']

    def fresh_start(self):
        """Nothing to undo and nothing unsaved: a project that was just made, not one being worked on."""
        self._undo.clear()
        self._redo.clear()
        self.saved_revision = self.data['revision']

    @property
    def dirty(self):
        return self.data['revision'] != self.saved_revision

    def change(self, edit):
        candidate = deepcopy(self.data)
        edit(candidate)
        validate_project(candidate)
        if candidate == self.data:
            return False
        self._undo.append(deepcopy(self.data))
        self._undo = self._undo[-100:]
        self._redo.clear()
        candidate['revision'] = self.data['revision'] + 1
        candidate['updatedAt'] = timestamp()
        self.data = candidate
        return True

    def undo(self):
        if not self._undo:
            return False
        self._redo.append(deepcopy(self.data))
        previous = self._undo.pop()
        previous['revision'] = self.data['revision'] + 1
        previous['updatedAt'] = timestamp()
        self.data = previous
        return True

    def redo(self):
        if not self._redo:
            return False
        self._undo.append(deepcopy(self.data))
        candidate = self._redo.pop()
        candidate['revision'] = self.data['revision'] + 1
        candidate['updatedAt'] = timestamp()
        self.data = candidate
        return True

    def save(self, path=None, snapshot=True):
        """Write the project. With snapshot, the file it replaces is kept in the history folder beside it."""
        from ..ide.projects import atomic_write
        target = Path(path or self.path or '')
        if not path and not self.path:
            raise ProjectError('Choose a project location first.')
        if target.is_symlink():
            raise ProjectError('Save to a regular file, not a shortcut.')
        validate_project(self.data)
        content = json.dumps(self.data, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
        if snapshot and target.exists():
            previous = target.read_text(encoding='utf-8')
            if len(previous.encode()) > MAX_BYTES:
                raise ProjectError('Existing file is too large to snapshot safely.')
            if previous != content:
                history = target.parent / ('.' + target.name + '.history')
                if history.is_symlink():
                    raise ProjectError('Project history must be a regular folder.')
                atomic_write(history / (identifier() + '.json'), previous)
        atomic_write(target, content)
        self.path = target
        self.saved_revision = self.data['revision']

    @classmethod
    def load(cls, path):
        path = Path(path)
        if path.stat().st_size > MAX_BYTES:
            raise ProjectError('Maker projects must be smaller than 8 MB.')
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except (ValueError, RecursionError) as exc:
            raise ProjectError('This project is not valid JSON.') from exc
        result = cls(data)
        result.path = path
        return result

    def add_sketch(self, shape='rectangle', width=60, height=40, radius=20, depth=10, sides=6):
        sketch_id, entity_id, solid_id = identifier(), identifier(), identifier()
        entity = {'id': entity_id, 'type': shape, 'x': 0, 'y': 0}
        entity.update({'width': width, 'height': height} if shape == 'rectangle' else
                      {'radius': radius, 'sides': sides} if shape == 'polygon' else {'radius': radius})
        def edit(data):
            name = f'{shape.title()} {len(data["sketches"]) + 1}'
            data['sketches'].append({'id': sketch_id, 'name': name, 'plane': 'XY', 'entities': [entity], 'constraints': []})
            data['solids'].append({'id': solid_id, 'name': name, 'sketchId': sketch_id, 'operation': 'extrude',
                                   'depth': depth, 'position': [0, 0, 0], 'rotation': [0, 0, 0], 'color': data['appearance']['accent']})
        self.change(edit)
        return solid_id

    def constrain(self, sketch_id, entity_id, prop, value):
        def edit(data):
            sketch = next(s for s in data['sketches'] if s['id'] == sketch_id)
            entity = next(e for e in sketch['entities'] if e['id'] == entity_id)
            entity[prop] = value
            sketch['constraints'] = [c for c in sketch['constraints'] if (c['entityId'], c['property']) != (entity_id, prop)]
            sketch['constraints'].append({'entityId': entity_id, 'property': prop, 'value': value})
        self.change(edit)

    def add_profile(self, points, plane='XY', depth=10, revolve=None, name='Outline', bulges=None, rules=None, smooth=False):
        """A freeform outline, extruded by `depth` or, with revolve={'angle', 'axis'}, spun around a sketch axis."""
        sketch_id, entity_id, solid_id = identifier(), identifier(), identifier()
        entity = {'id': entity_id, 'type': 'profile', 'points': [list(p) for p in points]}
        if smooth:
            entity['smooth'] = True
        elif bulges and any(bulges):
            entity['bulges'] = list(bulges)
        def edit(data):
            label = f'{name} {len(data["sketches"]) + 1}'
            data['sketches'].append({'id': sketch_id, 'name': label, 'plane': plane, 'entities': [entity],
                                     'constraints': [dict(rule, entityId=entity_id) for rule in rules or []]})
            solid = {'id': solid_id, 'name': label, 'sketchId': sketch_id, 'position': [0, 0, 0],
                     'rotation': [0, 0, 0], 'color': data['appearance']['accent']}
            solid.update({'operation': 'revolve', 'angle': revolve['angle'], 'axis': revolve['axis']} if revolve
                         else {'operation': 'extrude', 'depth': depth})
            data['solids'].append(solid)
        self.change(edit)
        return solid_id

    def add_import(self, part):
        solid_id = identifier()
        self.change(lambda d: d['solids'].append({'id': solid_id, 'name': part['source'].rsplit('.', 1)[0][:120] or 'Imported part', 'operation': 'import',
                                                  'position': [0, 0, 0], 'rotation': [0, 0, 0], 'color': d['appearance']['accent'], **part}))
        return solid_id

    def add_feature(self, operation, base_id, **params):
        """Round (fillet), bevel (chamfer), hollow (shell), pattern or mirror an earlier part; the original stays as history."""
        solid_id = identifier()
        names = {'fillet': 'Rounded', 'chamfer': 'Bevelled', 'shell': 'Hollow', 'pattern': 'Patterned', 'mirror': 'Mirrored'}
        def edit(data):
            base = next(s for s in data['solids'] if s['id'] == base_id)
            data['solids'].append({'id': solid_id, 'name': f"{names[operation]} {base['name']}"[:120], 'operation': operation,
                                   'operands': [base_id], 'position': [0, 0, 0], 'rotation': [0, 0, 0],
                                   'color': base['color'], **params})
        self.change(edit)
        return solid_id

    def boolean(self, operation, first, second):
        solid_id = identifier()
        self.change(lambda d: d['solids'].append({'id': solid_id, 'name': operation.title(), 'operation': operation,
            'operands': [first, second], 'position': [0, 0, 0], 'rotation': [0, 0, 0], 'color': d['appearance']['accent']}))
        return solid_id
