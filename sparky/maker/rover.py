"""Top-down rover arena: differential drive, an ultrasonic sensor and bumps.

A kinematic teaching model shared with the web studio (docs/4.0/ROVER.md):
wheels never slip, motors reach their commanded speed at once and the sensor
sees the nearest surface along three rays. It does not certify a real robot.
"""
import json
import math
from copy import deepcopy
from .code import run
from .project import ProjectError, number, safe_id

CONTROL_DT = 0.1
SUBSTEPS = 5
RAYS = (-7.5, 0.0, 7.5)
SENSOR_MAX = 4000
DEFAULTS = {'arena': {'width': 2000, 'height': 1400}, 'start': {'x': 250, 'y': 700, 'heading': 0},
            'obstacles': [], 'radius': 90, 'wheelBase': 140, 'maxSpeed': 250, 'duration': 20}
TEST_KINDS = ('rover_no_collision', 'rover_travel')
LIMITS = 'This is a simple model. Real wheels slip, motors lag, batteries fade and sensors get noisy, so test it on a real floor too. The sensor here sees three rays.'


def _keys(value, label, allowed):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise ProjectError(f'{label} has unsupported settings.')
    return value


def validate_rover(data):
    rover = data['extensions'].get('rover')
    if rover is None:
        return None
    _keys(rover, 'Rover', ('leftMotorId', 'rightMotorId', 'sensorId', 'arena', 'start', 'obstacles',
                           'radius', 'wheelBase', 'maxSpeed', 'duration'))
    for key in ('leftMotorId', 'rightMotorId', 'sensorId'):
        if key in rover:
            safe_id(rover[key], 'Rover part')
    settings = resolve(rover)
    width = number(_keys(settings['arena'], 'Rover arena', ('width', 'height'))['width'], 'Arena width', 500, 10000)
    height = number(settings['arena']['height'], 'Arena height', 500, 10000)
    radius = number(settings['radius'], 'Rover radius', 30, 300)
    number(settings['wheelBase'], 'Wheel base', 50, 600)
    number(settings['maxSpeed'], 'Top speed', 50, 1000)
    number(settings['duration'], 'Rover run time', 1, 60)
    start = _keys(settings['start'], 'Rover start', ('x', 'y', 'heading'))
    number(start['x'], 'Start X', radius, width - radius)
    number(start['y'], 'Start Y', radius, height - radius)
    number(start['heading'], 'Start heading', -360, 360)
    if not isinstance(settings['obstacles'], list) or len(settings['obstacles']) > 40:
        raise ProjectError('The arena supports up to 40 obstacles.')
    for box in settings['obstacles']:
        _keys(box, 'Obstacle', ('x', 'y', 'width', 'height'))
        if set(box) != {'x', 'y', 'width', 'height'}:
            raise ProjectError('Each obstacle needs x, y, width and height.')
        number(box['width'], 'Obstacle width', 10, 5000); number(box['height'], 'Obstacle height', 10, 5000)
        number(box['x'], 'Obstacle X', 0, width - box['width'])
        number(box['y'], 'Obstacle Y', 0, height - box['height'])
    return rover


def validate_tests(test):
    if test['kind'] == 'rover_travel':
        number(test.get('minimum'), 'Travel distance', 0, 100000)


def resolve(rover):
    """Defaults plus saved settings, as an independent copy (never aliases the project)."""
    settings = deepcopy(DEFAULTS)
    settings.update(deepcopy(rover or {}))
    return settings


def parts(data, settings):
    components = data['circuit']['components']
    motors = [c for c in components if c['kind'] == 'motor']
    by_id = {c['id']: c for c in components}
    def pick(key, kind, fallback):
        chosen = by_id.get(settings.get(key))
        return chosen['id'] if chosen and chosen['kind'] == kind else fallback
    left = pick('leftMotorId', 'motor', motors[0]['id'] if motors else None)
    right = pick('rightMotorId', 'motor', next((m['id'] for m in motors if m['id'] != left), None))
    if not left or not right or left == right:
        raise ProjectError("Add two DC motors for the rover's wheels.")
    sensor = pick('sensorId', 'distance_sensor', next((c['id'] for c in components if c['kind'] == 'distance_sensor'), None))
    return left, right, sensor


def _ray_box(ox, oy, dx, dy, box):
    low, high = -math.inf, math.inf
    for origin, direction, start, end in ((ox, dx, box['x'], box['x'] + box['width']), (oy, dy, box['y'], box['y'] + box['height'])):
        if abs(direction) < 1e-12:
            if origin < start or origin > end:
                return None
            continue
        t1, t2 = (start - origin) / direction, (end - origin) / direction
        if t1 > t2:
            t1, t2 = t2, t1
        low, high = max(low, t1), min(high, t2)
        if low > high:
            return None
    if high < 0:
        return None
    return max(low, 0.0)


def _wall(ox, oy, dx, dy, width, height):
    hits = []
    for origin, direction, size in ((ox, dx, width), (oy, dy, height)):
        if direction > 1e-12:
            hits.append((size - origin) / direction)
        elif direction < -1e-12:
            hits.append(-origin / direction)
    return max(0.0, min(hits)) if hits else SENSOR_MAX


def sense(settings, x, y, heading):
    width, height, radius = settings['arena']['width'], settings['arena']['height'], settings['radius']
    ox, oy = x + radius * math.cos(heading), y + radius * math.sin(heading)
    best = SENSOR_MAX
    for spread in RAYS:
        angle = heading + spread * math.pi / 180
        dx, dy = math.cos(angle), math.sin(angle)
        best = min(best, _wall(ox, oy, dx, dy, width, height))
        for box in settings['obstacles']:
            hit = _ray_box(ox, oy, dx, dy, box)
            if hit is not None:
                best = min(best, hit)
    return max(0.0, min(SENSOR_MAX, best))


def collides(settings, x, y):
    width, height, radius = settings['arena']['width'], settings['arena']['height'], settings['radius']
    if x - radius < 0 or x + radius > width or y - radius < 0 or y + radius > height:
        return True
    for box in settings['obstacles']:
        cx = min(max(x, box['x']), box['x'] + box['width'])
        cy = min(max(y, box['y']), box['y'] + box['height'])
        if math.hypot(x - cx, y - cy) < radius:
            return True
    return False


def fingerprint(data):
    """What the rover outcome depends on; course evidence must match it."""
    tests = [t for t in data['robot'].get('tests', []) if t.get('kind') in TEST_KINDS]
    return json.dumps([data['circuit'], data['code'], data['extensions'].get('rover'), tests], sort_keys=True)


def simulate_rover(data):
    data = getattr(data, 'data', data)
    settings = resolve(data['extensions'].get('rover'))
    left_id, right_id, sensor_id = parts(data, settings)
    x, y = float(settings['start']['x']), float(settings['start']['y'])
    heading = settings['start']['heading'] * math.pi / 180
    steps, dt = math.floor(settings['duration'] * 10 + .5), CONTROL_DT / SUBSTEPS
    path, collisions, contact, events = 0.0, 0, False, []
    def frame(t, reading, left, right):
        return {'t': t, 'x': x, 'y': y, 'heading': heading * 180 / math.pi, 'reading': reading, 'left': left, 'right': right}
    frames = [frame(0.0, sense(settings, x, y, heading), 0, 0)]
    for k in range(steps):
        reading = sense(settings, x, y, heading)
        outcome = run(data, sensors={sensor_id: reading} if sensor_id else None)
        states = outcome['circuit'].components
        left = states.get(left_id, {}).get('speed', 0) or 0
        right = states.get(right_id, {}).get('speed', 0) or 0
        vl, vr = left * settings['maxSpeed'], right * settings['maxSpeed']
        velocity, turn = (vl + vr) / 2, (vr - vl) / settings['wheelBase']
        for sub in range(SUBSTEPS):
            middle = heading + turn * dt / 2
            nx, ny, nh = x + velocity * math.cos(middle) * dt, y + velocity * math.sin(middle) * dt, heading + turn * dt
            if collides(settings, nx, ny):
                heading = nh
                if not contact:
                    collisions += 1
                    events.append({'t': k * CONTROL_DT + (sub + 1) * dt, 'x': x, 'y': y})
                    contact = True
            else:
                path += math.hypot(nx - x, ny - y)
                x, y, heading = nx, ny, nh
                contact = False
        frames.append(frame((k + 1) * CONTROL_DT, reading, left, right))
    return {'model': 'kinematic-rover', 'frames': frames, 'collisions': collisions, 'events': events, 'path': path,
            'final': {'x': x, 'y': y, 'heading': heading * 180 / math.pi}, 'steps': steps,
            'fingerprint': fingerprint(data), 'limits': LIMITS}


def checks(data, result):
    data = getattr(data, 'data', data)
    results = []
    for test in data['robot'].get('tests', []):
        if test.get('kind') == 'rover_no_collision':
            results.append({'name': test.get('name', 'No bumps'), 'passed': result['collisions'] == 0,
                            'detail': f'{result["collisions"]} bumps'})
        elif test.get('kind') == 'rover_travel':
            results.append({'name': test.get('name', 'Travel'), 'passed': result['path'] >= test['minimum'],
                            'detail': f'{result["path"] / 1000:.2f} m of {test["minimum"] / 1000:.2f} m'})
    return results
