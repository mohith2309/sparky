"""The rover in 3D: your real parts driving round a real arena."""
import math

from .geometry import Mesh
from .view3d import GROUND

FLOOR, WALL, BLOCK = '#f1ead9', '#c8c0ae', '#d9925f'
DARK_FLOOR, DARK_WALL = '#3b3833', '#5c574e'
WALL_HEIGHT, BLOCK_HEIGHT = 70, 130


def box_mesh(x0, y0, z0, x1, y1, z1, color, part=''):
    corners = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    quads = ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5))
    return Mesh(corners, [t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))], color, part)


def arena_meshes(settings, dark=False):
    """The floor, the walls and every obstacle."""
    width, height = settings['arena']['width'], settings['arena']['height']
    thick = 24
    wall = DARK_WALL if dark else WALL
    meshes = [box_mesh(0, 0, -8, width, height, -1, DARK_FLOOR if dark else FLOOR, GROUND),
              box_mesh(-thick, -thick, -8, width + thick, 0, WALL_HEIGHT, wall, 'wall'),
              box_mesh(-thick, height, -8, width + thick, height + thick, WALL_HEIGHT, wall, 'wall'),
              box_mesh(-thick, 0, -8, 0, height, WALL_HEIGHT, wall, 'wall'),
              box_mesh(width, 0, -8, width + thick, height, WALL_HEIGHT, wall, 'wall')]
    for index, block in enumerate(settings['obstacles']):
        meshes.append(box_mesh(block['x'], block['y'], 0, block['x'] + block['width'], block['y'] + block['height'], BLOCK_HEIGHT, BLOCK, f'block-{index}'))
    return meshes


def body_centre(meshes):
    xs = [v[0] for m in meshes for v in m.vertices]
    ys = [v[1] for m in meshes for v in m.vertices]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def placed(meshes, centre, x, y, heading):
    """Your rover's parts, turned to its heading and moved to its spot on the floor."""
    c, s = math.cos(math.radians(heading)), math.sin(math.radians(heading))
    out = []
    for mesh in meshes:
        points = []
        for vx, vy, vz in mesh.vertices:
            dx, dy = vx - centre[0], vy - centre[1]
            points.append((x + dx * c - dy * s, y + dx * s + dy * c, vz))
        out.append(Mesh(points, mesh.triangles, mesh.color, mesh.solid_id))
    return out


def start_ring(settings):
    """Where the rover sets off."""
    start, radius, count = settings['start'], settings['radius'] + 30, 28
    ring = [(start['x'] + radius * math.cos(k * math.tau / count), start['y'] + radius * math.sin(k * math.tau / count), 2) for k in range(count + 1)]
    return [(a, b, '#3f8f6a', True) for a, b in zip(ring, ring[1:])]


def trail(frames, upto, step=3):
    """The path so far, as solid lines on the floor."""
    lines = []
    for k in range(step, upto + 1, step):
        a, b = frames[k - step], frames[k]
        lines.append(((a['x'], a['y'], 2), (b['x'], b['y'], 2), '#d97757', True))
    return lines


def beam(frame):
    """What the sensor sees, straight ahead."""
    reach = frame.get('reading') or 0
    h = math.radians(frame['heading'])
    start = (frame['x'] + 80 * math.cos(h), frame['y'] + 80 * math.sin(h), 60)
    end = (frame['x'] + reach * math.cos(h), frame['y'] + reach * math.sin(h), 60)
    return [(start, end, '#e0b13c', True)]
