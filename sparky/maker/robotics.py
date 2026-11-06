"""Real rigid-body robotics through MuJoCo; deterministic kinematic preview.

The preview remains available without dependencies and explicitly reports its
mode. Physics uses convex mesh collision geometry in metres, derived from CAD.
"""
from dataclasses import dataclass, field
import importlib.util
import math
from pathlib import Path
import re
import struct
import xml.etree.ElementTree as ET
from .geometry import GeometryEngine, Mesh, rotate
from .project import ProjectError

DENSITY = 700   # kg/m³, the same material the MuJoCo model gives every part


def physics_available():
    return importlib.util.find_spec('mujoco') is not None


def _v(values):
    return ' '.join(f'{n:.9g}' for n in values)


def mjcf(project, geometry=None):
    geometry = geometry or GeometryEngine(project).build()
    root = ET.Element('mujoco', model='sparky_maker')
    ET.SubElement(root, 'compiler', angle='degree', autolimits='true')
    # Position-actuator velocity damping needs implicit integration. Explicit
    # actuator damping can chatter at the force limit even on a light arm.
    ET.SubElement(root, 'option', timestep='0.005', integrator='implicitfast',
                  gravity=f'0 0 {project["robot"]["scenario"].get("gravity", -9.81)}')
    assets = ET.SubElement(root, 'asset')
    world = ET.SubElement(root, 'worldbody')
    ET.SubElement(world, 'geom', name='floor', type='plane', size='2 2 0.1', rgba='.2 .22 .24 1', friction='1 .1 .01')
    actuator = ET.SubElement(root, 'actuator')
    parts = {m.solid_id: m for m in geometry.visible_meshes()}
    joint_by_child = {j['childId']: j for j in project['robot']['joints']}
    if any(j['parentId'] not in parts or j['childId'] not in parts for j in project['robot']['joints']):
        raise ProjectError('Robot joints must use visible assembled parts, not hidden boolean operands.')
    name_map = {part: f'part_{i}' for i, part in enumerate(parts)}
    origins = {}
    for part, mesh in parts.items():
        joint = joint_by_child.get(part)
        origins[part] = joint.get('origin', [0, 0, 0]) if joint else [0, 0, 0]
        points = [tuple((v[i] - origins[part][i]) / 1000 for i in range(3)) for v in mesh.vertices]
        ET.SubElement(assets, 'mesh', name=name_map[part], vertex=_v([n for v in points for n in v]),
                      face=' '.join(str(n) for f in mesh.triangles for n in f))

    def body_for(part, parent_element, parent_origin):
        origin = origins[part]
        body = ET.SubElement(parent_element, 'body', name=name_map[part], pos=_v([(origin[i]-parent_origin[i])/1000 for i in range(3)]))
        joint = joint_by_child.get(part)
        if joint and joint['type'] == 'hinge':
            name = 'joint_' + name_map[part]
            ET.SubElement(body, 'joint', name=name, type='hinge', axis=_v(joint.get('axis', [0, 0, 1])),
                          range=_v(joint.get('limits', [-180, 180])), damping='0.05', armature='0.001')
            if joint.get('actuatorId'):
                ET.SubElement(actuator, 'position', name='actuator_' + name_map[part], joint=name,
                              kp='20', kv='1', ctrlrange=_v([math.radians(v) for v in joint.get('limits', [-180, 180])]), forcerange='-2 2')
        mesh = parts[part]
        color = [int(mesh.color[i:i+2], 16)/255 for i in (1, 3, 5)] + [1]
        ET.SubElement(body, 'geom', type='mesh', mesh=name_map[part], density='700', rgba=_v(color), friction='1 .1 .01')
        for candidate in parts:
            if joint_by_child.get(candidate, {}).get('parentId') == part:
                body_for(candidate, body, origin)

    for part in parts:
        if part not in joint_by_child:
            body_for(part, world, [0, 0, 0])
    return ET.tostring(root, encoding='unicode'), name_map, origins


def mass_properties(points, triangles, density=DENSITY):
    """Mass (kg), centre of mass and inertia tensor about it (kg·m²) of a closed mesh in metres.

    Sums signed tetrahedra from the origin to each triangle, so it is exact for
    any closed mesh, convex or not, whichever way its triangles face."""
    volume, first = 0.0, [0.0, 0.0, 0.0]
    second = [[0.0] * 3 for _ in range(3)]
    for face in triangles:
        a, b, c = (points[i] for i in face)
        v = (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
             + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6
        s = [a[i] + b[i] + c[i] for i in range(3)]
        volume += v
        for i in range(3):
            first[i] += v * s[i] / 4
            for j in range(3):
                second[i][j] += v / 20 * (a[i] * a[j] + b[i] * b[j] + c[i] * c[j] + s[i] * s[j])
    if volume < 0:
        volume, first, second = -volume, [-n for n in first], [[-n for n in row] for row in second]
    if not volume > 0:
        raise ProjectError('A robot part has no volume, so it has no mass.')
    com = [n / volume for n in first]
    spread = [[density * (second[i][j] - volume * com[i] * com[j]) for j in range(3)] for i in range(3)]
    trace = spread[0][0] + spread[1][1] + spread[2][2]
    inertia = [[(trace if i == j else 0.0) - spread[i][j] for j in range(3)] for i in range(3)]
    return density * volume, com, inertia


def _slug(name, taken):
    base = re.sub(r'[^a-z0-9]+', '_', str(name).lower()).strip('_') or 'part'
    base = 'part_' + base if base[0].isdigit() else base
    slug, n = base, 2
    while slug in taken:
        slug, n = f'{base}_{n}', n + 1
    taken.add(slug)
    return slug


def _binary_stl(points, triangles):
    out = [b'Sparky Maker part'.ljust(80, b' '), struct.pack('<I', len(triangles))]
    for face in triangles:
        a, b, c = (points[i] for i in face)
        u, w = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
        n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]]
        length = math.sqrt(sum(x * x for x in n)) or 1
        out.append(struct.pack('<12fH', *(x / length for x in n), *a, *b, *c, 0))
    return b''.join(out)


def urdf(project, geometry=None):
    """A URDF robot description and one binary STL mesh per link.

    Returns (urdf text, {file name: STL bytes}). Units are metres. Frames match
    the MuJoCo model: a part's link sits at its joint pivot in the design pose,
    and parts without a parent are fixed to a "base" link. Mass and inertia come
    from each part's closed mesh at DENSITY. A hinge driven by a servo gets a ROS
    <transmission> (position interface, 1:1); servo dynamics are not described."""
    geometry = geometry or GeometryEngine(project).build()
    parts = {m.solid_id: m for m in geometry.visible_meshes()}
    joints = project['robot']['joints']
    if any(j['parentId'] not in parts or j['childId'] not in parts for j in joints):
        raise ProjectError('Robot joints must use visible assembled parts, not hidden boolean operands.')
    by_child = {j['childId']: j for j in joints}
    names = {s['id']: s['name'] for s in project['solids']}
    taken = {'base'}
    links = {part: _slug(names.get(part, 'part'), taken) for part in parts}
    origins = {part: by_child[part].get('origin', [0, 0, 0]) if part in by_child else [0, 0, 0] for part in parts}
    robot = ET.Element('robot', name=_slug(project['name'], set()))
    ET.SubElement(robot, 'link', name='base')
    files = {}
    for part, mesh in parts.items():
        points = [tuple((v[i] - origins[part][i]) / 1000 for i in range(3)) for v in mesh.vertices]
        mass, com, inertia = mass_properties(points, mesh.triangles)
        link = ET.SubElement(robot, 'link', name=links[part])
        inertial = ET.SubElement(link, 'inertial')
        ET.SubElement(inertial, 'origin', xyz=_v(com), rpy='0 0 0')
        ET.SubElement(inertial, 'mass', value=f'{mass:.9g}')
        ET.SubElement(inertial, 'inertia', **{key: f'{inertia[i][j]:.9g}' for key, i, j in (
            ('ixx', 0, 0), ('ixy', 0, 1), ('ixz', 0, 2), ('iyy', 1, 1), ('iyz', 1, 2), ('izz', 2, 2))})
        filename = links[part] + '.stl'
        files[filename] = _binary_stl(points, mesh.triangles)
        for tag in ('visual', 'collision'):
            element = ET.SubElement(link, tag)
            ET.SubElement(element, 'origin', xyz='0 0 0', rpy='0 0 0')
            ET.SubElement(ET.SubElement(element, 'geometry'), 'mesh', filename=filename)
            if tag == 'visual':
                material = ET.SubElement(element, 'material', name=links[part] + '_color')
                ET.SubElement(material, 'color', rgba=_v([int(mesh.color[i:i+2], 16) / 255 for i in (1, 3, 5)] + [1]))
    for part in parts:
        joint = by_child.get(part)
        parent_origin = origins[joint['parentId']] if joint else [0, 0, 0]
        hinge = joint is not None and joint['type'] == 'hinge'
        element = ET.SubElement(robot, 'joint', name=links[part] + '_joint', type='revolute' if hinge else 'fixed')
        ET.SubElement(element, 'parent', link=links[joint['parentId']] if joint else 'base')
        ET.SubElement(element, 'child', link=links[part])
        ET.SubElement(element, 'origin', xyz=_v([(origins[part][i] - parent_origin[i]) / 1000 for i in range(3)]), rpy='0 0 0')
        if hinge:
            axis = joint.get('axis', [0, 0, 1])
            length = math.sqrt(sum(a * a for a in axis))
            ET.SubElement(element, 'axis', xyz=_v([a / length for a in axis]))
            low, high = joint.get('limits', [-180, 180])
            # effort matches the MuJoCo servo force range; velocity is a nominal hobby-servo speed
            ET.SubElement(element, 'limit', lower=repr(math.radians(low)), upper=repr(math.radians(high)),
                          effort='2', velocity='6.283')
    servos, actuators = {c['id']: c['name'] for c in project['circuit']['components']}, set()
    for part in parts:
        joint = by_child.get(part)
        if joint is None or joint['type'] != 'hinge' or not joint.get('actuatorId'):
            continue
        transmission = ET.SubElement(robot, 'transmission', name=links[part] + '_transmission')
        ET.SubElement(transmission, 'type').text = 'transmission_interface/SimpleTransmission'
        ET.SubElement(ET.SubElement(transmission, 'joint', name=links[part] + '_joint'),
                      'hardwareInterface').text = 'hardware_interface/PositionJointInterface'
        actuator = ET.SubElement(transmission, 'actuator', name=_slug(servos.get(joint['actuatorId'], 'servo'), actuators))
        ET.SubElement(actuator, 'mechanicalReduction').text = '1'
    return '<?xml version="1.0"?>\n' + ET.tostring(robot, encoding='unicode') + '\n', files


def export_urdf(project, folder, geometry=None):
    """Write <folder>/<robot>_urdf/ with the .urdf and its meshes. Never overwrites a folder."""
    text, files = urdf(project, geometry)
    name = _slug(project['name'], set())
    target, n = Path(folder) / f'{name}_urdf', 2
    while target.exists() or target.is_symlink():
        target, n = Path(folder) / f'{name}_urdf_{n}', n + 1
    target.mkdir(parents=True)
    for filename, data in files.items():
        (target / filename).write_bytes(data)
    (target / f'{name}.urdf').write_text(text, encoding='utf-8')
    return target


@dataclass
class RobotFrame:
    time: float
    meshes: list
    joints: dict
    contacts: int = 0
    mode: str = 'kinematic preview'


class RobotSimulation:
    def __init__(self, project, geometry=None, physics=None):
        self.project = project
        self.geometry = geometry or GeometryEngine(project).build()
        self.physics = physics_available() if physics is None else physics
        self.time = 0.0
        self.history = []
        if self.physics:
            if not physics_available():
                raise ProjectError('MuJoCo is not installed in this runtime.')
            import mujoco
            xml, self.names, self.origins = mjcf(project, self.geometry)
            try:
                self.model = mujoco.MjModel.from_xml_string(xml)
                self.data = mujoco.MjData(self.model)
                mujoco.mj_forward(self.model, self.data)
            except Exception as exc:
                raise ProjectError(f'Cannot simulate this assembly: {str(exc)[:200]}') from exc

    def reset(self):
        self.time = 0.0
        self.history.clear()
        if self.physics:
            import mujoco
            mujoco.mj_resetData(self.model, self.data)
            mujoco.mj_forward(self.model, self.data)

    def step(self, seconds=0.02, circuit_result=None):
        seconds = max(0.005, min(0.1, seconds))
        angles = {}
        for joint in self.project['robot']['joints']:
            state = circuit_result.components.get(joint.get('actuatorId'), {}) if circuit_result else {}
            # A servo target is the joint angle, clamped to authored limits.
            angle = state.get('angle', 0) if state.get('powered', False) else 0
            limits = joint.get('limits', [-180, 180])
            angles[joint['id']] = max(limits[0], min(limits[1], angle))
        if self.physics:
            import mujoco
            for joint in self.project['robot']['joints']:
                if joint.get('actuatorId') and joint['type'] == 'hinge':
                    name = 'actuator_' + self.names[joint['childId']]
                    aid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_ACTUATOR, name)
                    state = circuit_result.components.get(joint['actuatorId'], {}) if circuit_result else {}
                    self.model.actuator_gainprm[aid, 0] = 20 if state.get('powered') else 0
                    self.model.actuator_biasprm[aid, 1] = -20 if state.get('powered') else 0
                    self.model.actuator_biasprm[aid, 2] = -1 if state.get('powered') else 0
                    self.data.ctrl[aid] = math.radians(angles[joint['id']])
            for _ in range(max(1, round(seconds / self.model.opt.timestep))):
                mujoco.mj_step(self.model, self.data)
            mujoco.mj_forward(self.model, self.data)
            self.time = float(self.data.time)
            meshes = []
            for mesh in self.geometry.visible_meshes():
                bid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_BODY, self.names[mesh.solid_id])
                matrix, pos, origin = self.data.xmat[bid], self.data.xpos[bid], self.origins[mesh.solid_id]
                points = []
                for vertex in mesh.vertices:
                    local = [(vertex[i]-origin[i])/1000 for i in range(3)]
                    points.append(tuple((sum(matrix[3*i+j] * local[j] for j in range(3)) + pos[i]) * 1000 for i in range(3)))
                meshes.append(Mesh(points, mesh.triangles, mesh.color, mesh.solid_id))
            for joint in self.project['robot']['joints']:
                if joint['type'] == 'hinge':
                    jid = mujoco.mj_name2id(self.model, mujoco.mjtObj.mjOBJ_JOINT, 'joint_' + self.names[joint['childId']])
                    angles[joint['id']] = math.degrees(float(self.data.qpos[self.model.jnt_qposadr[jid]]))
            frame = RobotFrame(self.time, meshes, angles, int(self.data.ncon), 'MuJoCo physics · convex CAD collisions')
        else:
            self.time += seconds
            by_child = {j['childId']: j for j in self.project['robot']['joints']}
            def move(point, part):
                joint = by_child.get(part)
                if not joint:
                    return point
                if joint['type'] == 'hinge':
                    origin, axis = joint.get('origin', [0, 0, 0]), joint.get('axis', [0, 0, 1])
                    norm = math.sqrt(sum(a*a for a in axis))
                    a = [n/norm for n in axis]
                    v = [point[i]-origin[i] for i in range(3)]
                    angle = math.radians(angles[joint['id']])
                    c, s, dot = math.cos(angle), math.sin(angle), sum(a[i]*v[i] for i in range(3))
                    cross = [a[1]*v[2]-a[2]*v[1], a[2]*v[0]-a[0]*v[2], a[0]*v[1]-a[1]*v[0]]
                    point = tuple(origin[i] + v[i]*c + cross[i]*s + a[i]*dot*(1-c) for i in range(3))
                return move(point, joint['parentId'])
            meshes = [Mesh([move(v, mesh.solid_id) for v in mesh.vertices], mesh.triangles, mesh.color, mesh.solid_id) for mesh in self.geometry.visible_meshes()]
            frame = RobotFrame(self.time, meshes, angles)
        self.history.append(frame)
        self.history = self.history[-6000:]
        return frame

    def checks(self):
        """Evaluate saved angle/settling checks against actual recorded frames."""
        results = []
        for test in self.project['robot'].get('tests', []):
            if test.get('kind', '').startswith('rover_'):
                continue  # Rover checks belong to the arena run (rover.py).
            values = [f.joints.get(test.get('jointId')) for f in self.history]
            values = [v for v in values if v is not None]
            kind = test.get('kind')
            if kind == 'angle_range':
                passed = bool(values) and all(test['minimum'] <= v <= test['maximum'] for v in values)
            elif kind == 'reaches_angle':
                passed = bool(values) and abs(values[-1] - test['target']) <= test.get('tolerance', 5)
            else:
                passed = False
            results.append({'name': test.get('name', 'Robot check'), 'passed': passed, 'samples': len(values), 'lastAngle': values[-1] if values else None})
        return results
