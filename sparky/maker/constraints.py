"""Geometric rules on an outline and a small solver that keeps them true (no Qt, no numpy).

A rule names edges by index: edge i runs from corner i to corner i+1. The web studio reads the
same rules and checks them with the same residuals (docs/4.0/SHARED-FORMAT-ADDITIONS.md).
"""
import math

ONE_EDGE = ('horizontal', 'vertical', 'length')
TWO_EDGES = ('equal', 'parallel', 'perpendicular', 'angle')
TOLERANCE = 1e-6
MAX_SOLVED_CORNERS = 80


def _edge(points, index):
    a, b = points[index], points[(index + 1) % len(points)]
    return b[0] - a[0], b[1] - a[1]


def residual(points, rule):
    """Zero when the rule holds. Always in millimetres, so one tolerance fits every rule."""
    kind = rule['kind']
    dx, dy = _edge(points, rule['edge'])
    if kind == 'horizontal':
        return dy
    if kind == 'vertical':
        return dx
    first = math.hypot(dx, dy)
    if kind == 'length':
        return first - rule['value']
    ex, ey = _edge(points, rule['other'])
    second = math.hypot(ex, ey)
    if kind == 'equal':
        return first - second
    if kind == 'angle':     # turn from the first edge to the second, in degrees, either way round
        turn = math.atan2(dx * ey - dy * ex, dx * ex + dy * ey)
        miss = (abs(turn) - math.radians(rule['value']))
        return miss * (first + second) / 2
    scale = (first + second) / 2 / max(first * second, 1e-12)
    return (dx * ey - dy * ex) * scale if kind == 'parallel' else (dx * ex + dy * ey) * scale


def check(points, rule):
    """Raises ValueError unless the rule is well formed and true for these corners."""
    if not isinstance(rule, dict) or rule.get('kind') not in ONE_EDGE + TWO_EDGES:
        raise ValueError('Unknown sketch rule.')
    count = len(points)
    if type(rule.get('edge')) is not int or not 0 <= rule['edge'] < count:
        raise ValueError('A sketch rule must name an edge of its outline.')
    if rule['kind'] in TWO_EDGES:
        if type(rule.get('other')) is not int or not 0 <= rule['other'] < count or rule['other'] == rule['edge']:
            raise ValueError('This sketch rule needs two different edges.')
    if rule['kind'] == 'length':
        value = rule.get('value')
        if type(value) not in (int, float) or not math.isfinite(value) or not .01 <= value <= 100000:
            raise ValueError('An edge length must be from 0.01 to 100000 mm.')
    if rule['kind'] == 'angle':
        value = rule.get('value')
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value < 180:
            raise ValueError('An angle rule must be between 0 and 180 degrees.')
    if abs(residual(points, rule)) > TOLERANCE:
        raise ValueError('The outline must satisfy its sketch rules.')


def _linear_solve(matrix, rhs):
    n = len(rhs)
    for k in range(n):
        pivot = max(range(k, n), key=lambda i: abs(matrix[i][k]))
        if abs(matrix[pivot][k]) < 1e-14:
            return None
        matrix[k], matrix[pivot] = matrix[pivot], matrix[k]
        rhs[k], rhs[pivot] = rhs[pivot], rhs[k]
        for i in range(k + 1, n):
            factor = matrix[i][k] / matrix[k][k]
            if factor:
                row, top = matrix[i], matrix[k]
                for j in range(k, n):
                    row[j] -= factor * top[j]
                rhs[i] -= factor * rhs[k]
    result = [0.0] * n
    for i in range(n - 1, -1, -1):
        result[i] = (rhs[i] - sum(matrix[i][j] * result[j] for j in range(i + 1, n))) / matrix[i][i]
    return result


def solve(points, rules, pinned=(), iterations=80):
    """Move the corners as little as it takes to make every rule true, or return None if they cannot all hold."""
    if not rules:
        return [list(p) for p in points]
    if len(points) > MAX_SOLVED_CORNERS:
        return None
    current = [list(p) for p in points]
    free = [i for i in range(len(points)) if i not in pinned]
    if not free:
        return current if all(abs(residual(current, r)) <= TOLERANCE for r in rules) else None

    def errors(values):
        trial = [list(p) for p in current]
        for slot, corner in enumerate(free):
            trial[corner] = [values[2 * slot], values[2 * slot + 1]]
        return [residual(trial, rule) for rule in rules]

    values = [v for corner in free for v in current[corner]]
    damping = 1e-4
    now = errors(values)
    for _ in range(iterations):
        size = sum(e * e for e in now)
        if max(abs(e) for e in now) < 1e-10:
            break
        count = len(values)
        jacobian = []
        for v in range(count):
            step = values[:]
            step[v] += 1e-6
            moved = errors(step)
            jacobian.append([(a - b) / 1e-6 for a, b in zip(moved, now)])
        gradient = [sum(jacobian[v][k] * now[k] for k in range(len(now))) for v in range(count)]
        normal = [[sum(jacobian[a][k] * jacobian[b][k] for k in range(len(now))) for b in range(count)] for a in range(count)]
        for improved in range(10):
            system = [row[:] for row in normal]
            for v in range(count):
                system[v][v] += damping
            delta = _linear_solve(system, [-g for g in gradient])
            if delta is None:
                damping *= 8
                continue
            trial = [a + b for a, b in zip(values, delta)]
            after = errors(trial)
            if sum(e * e for e in after) < size:
                values, now = trial, after
                damping = max(1e-12, damping * .25)
                break
            damping *= 8
        else:
            break
    if max(abs(e) for e in now) > TOLERANCE / 4:
        return None
    for slot, corner in enumerate(free):
        current[corner] = [round(values[2 * slot], 9), round(values[2 * slot + 1], 9)]
    if any(math.hypot(*_edge(current, i)) < 1e-6 for i in range(len(current))):
        return None     # the rules collapsed an edge to nothing
    return current if all(abs(residual(current, r)) <= TOLERANCE for r in rules) else None
