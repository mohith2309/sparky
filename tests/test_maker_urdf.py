"""URDF robot export: exact mesh mass properties, frames that match the MuJoCo model,
and a file MuJoCo itself loads with the same hinge pivots, axes and limits."""
import json
import math
import tempfile
import unittest
import xml.etree.ElementTree as ET
from copy import deepcopy
from pathlib import Path

from sparky.maker.courses import smart_barrier
from sparky.maker.geometry import GeometryEngine
from sparky.maker.project import ProjectError, validate_project
from sparky.maker.robotics import DENSITY, _slug, export_urdf, mass_properties, mjcf, physics_available, urdf


def box(origin, size, inward=False):
    points = [tuple(origin[k] + size[k] * ((i >> k) & 1) for k in range(3)) for i in range(8)]
    faces = [(0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6), (0, 1, 5), (0, 5, 4),
             (2, 6, 7), (2, 7, 3), (0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5)]
    return points, [f[::-1] for f in faces] if inward else faces


def chain():
    """The smart barrier plus a forearm on a second hinge, a rotated part and a fixed joint."""
    data = deepcopy(smart_barrier().data)
    base, arm = data['solids'][0], data['solids'][1]
    forearm = dict(deepcopy(arm), id='forearm', name='Fore arm', position=[arm['position'][0] + 60, 0, 45])
    tilted = dict(deepcopy(base), id='tilted', name='Tilted plate', position=[-80, 30, 0], rotation=[0, 0, 30])
    data['solids'] += [forearm, tilted]
    data['robot']['joints'] += [
        {'id': 'elbow', 'name': 'Elbow', 'parentId': arm['id'], 'childId': 'forearm', 'type': 'hinge',
         'axis': [1, 0, 0], 'origin': [arm['position'][0] + 60, 0, 45], 'limits': [-45, 90]},
        {'id': 'weld', 'name': 'Weld', 'parentId': base['id'], 'childId': 'tilted', 'type': 'fixed'}]
    return validate_project(data)


class URDFExport(unittest.TestCase):
    def test_box_mass_properties_are_exact(self):
        a, b, c = 2.0, 4.0, 6.0
        mass = DENSITY * a * b * c
        for inward in (False, True):
            got_mass, com, inertia = mass_properties(*box((1, -2, 3), (a, b, c), inward))
            self.assertAlmostEqual(got_mass, mass, places=6)
            for got, want in zip(com, (2, 0, 6)):
                self.assertAlmostEqual(got, want, places=9)
            want = [mass / 12 * (b * b + c * c), mass / 12 * (a * a + c * c), mass / 12 * (a * a + b * b)]
            for i in range(3):
                self.assertAlmostEqual(inertia[i][i], want[i], places=4)
                for j in range(3):
                    if i != j:
                        self.assertAlmostEqual(inertia[i][j], 0, places=4)
        with self.assertRaises(ProjectError):
            mass_properties([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)])

    def test_urdf_structure_and_files(self):
        project = chain()
        text, files = urdf(project)
        robot = ET.fromstring(text.split('\n', 1)[1])
        links = {link.get('name'): link for link in robot.findall('link')}
        joints = {joint.get('name'): joint for joint in robot.findall('joint')}
        parts = GeometryEngine(project).build().visible_meshes()
        self.assertEqual(len(links), len(parts) + 1)
        self.assertIn('base', links)
        self.assertEqual(sorted(j.get('type') for j in joints.values()), ['fixed', 'fixed', 'revolute', 'revolute'])
        children = [j.find('child').get('link') for j in joints.values()]
        self.assertEqual(sorted(children), sorted(name for name in links if name != 'base'))   # a tree
        for name, link in links.items():
            if name == 'base':
                continue
            self.assertGreater(float(link.find('inertial/mass').get('value')), 0)
            filename = link.find('collision/geometry/mesh').get('filename')
            self.assertEqual(filename, name + '.stl')
            stl = files[filename]
            self.assertEqual(len(stl), 84 + 50 * int.from_bytes(stl[80:84], 'little'))
        elbow = joints['fore_arm_joint']
        self.assertEqual(elbow.find('parent').get('link'), 'barrier_arm')
        self.assertEqual([float(n) for n in elbow.find('axis').get('xyz').split()], [1, 0, 0])
        self.assertAlmostEqual(float(elbow.find('limit').get('lower')), math.radians(-45))

    def test_export_folder_is_new_and_names_stay_inside(self):
        project = chain()
        project['name'] = '../../Robot: my "arm"'
        project['solids'][1]['name'] = '../../evil'
        with tempfile.TemporaryDirectory() as folder:
            first, second = export_urdf(project, folder), export_urdf(project, folder)
            self.assertNotEqual(first, second)
            for target in (first, second):
                self.assertEqual(target.parent, Path(folder))
                self.assertTrue((target / 'robot_my_arm.urdf').is_file())
                self.assertTrue((target / 'evil.stl').is_file())
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), ['robot_my_arm_urdf', 'robot_my_arm_urdf_2'])

    def test_hidden_boolean_operands_are_refused(self):
        project = chain()
        base, arm = project['solids'][0]['id'], project['solids'][1]['id']
        project['solids'].append({'id': 'joined', 'name': 'Joined', 'operation': 'union', 'operands': [base, 'tilted'],
                                  'position': [0, 0, 0], 'rotation': [0, 0, 0], 'color': '#336699'})
        with self.assertRaises(ProjectError):
            urdf(validate_project(project))

    @unittest.skipUnless(physics_available(), 'MuJoCo is not installed')
    def test_mass_matches_mujoco_and_urdf_loads_with_the_same_joints(self):
        import mujoco
        project = chain()
        geometry = GeometryEngine(project).build()
        reference_xml, names, _ = mjcf(project, geometry)
        reference = mujoco.MjModel.from_xml_string(reference_xml)
        text, _ = urdf(project, geometry)
        robot = ET.fromstring(text.split('\n', 1)[1])
        solid_names = {s['id']: s['name'] for s in project['solids']}
        taken = {'base'}
        links = {m.solid_id: _slug(solid_names[m.solid_id], taken) for m in geometry.visible_meshes()}
        for part, body in names.items():
            link = robot.find(f"link[@name='{links[part]}']")
            index = mujoco.mj_name2id(reference, mujoco.mjtObj.mjOBJ_BODY, body)
            self.assertAlmostEqual(float(link.find('inertial/mass').get('value')), reference.body_mass[index],
                                   delta=reference.body_mass[index] * 1e-4)
            com = [float(n) for n in link.find('inertial/origin').get('xyz').split()]
            for got, want in zip(com, reference.body_ipos[index]):
                self.assertAlmostEqual(got, want, delta=1e-6)
            tensor = link.find('inertial/inertia')
            matrix = [[float(tensor.get(k)) for k in row] for row in
                      (('ixx', 'ixy', 'ixz'), ('ixy', 'iyy', 'iyz'), ('ixz', 'iyz', 'izz'))]
            principal = sorted(float(v) for v in __import__('numpy').linalg.eigvalsh(matrix))
            for got, want in zip(principal, sorted(reference.body_inertia[index])):
                self.assertAlmostEqual(got, want, delta=max(want * 1e-3, 1e-12))
        with tempfile.TemporaryDirectory() as folder:
            target = export_urdf(project, folder, geometry)
            model = mujoco.MjModel.from_xml_path(str(next(target.glob('*.urdf'))))
            data = mujoco.MjData(model)
            mujoco.mj_forward(model, data)
            hinges = [j for j in project['robot']['joints'] if j['type'] == 'hinge']
            self.assertEqual(model.njnt, len(hinges))
            for joint in hinges:
                name = links[joint['childId']] + '_joint'
                index = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, name)
                self.assertGreaterEqual(index, 0, name)
                for got, want in zip(data.xanchor[index], joint['origin']):
                    self.assertAlmostEqual(got, want / 1000, delta=1e-9)
                length = math.sqrt(sum(a * a for a in joint['axis']))
                for got, want in zip(data.xaxis[index], joint['axis']):
                    self.assertAlmostEqual(got, want / length, delta=1e-9)
                for got, want in zip(model.jnt_range[index], joint['limits']):
                    self.assertAlmostEqual(got, math.radians(want), delta=1e-9)
            for _ in range(200):
                mujoco.mj_step(model, data)
            self.assertTrue(all(math.isfinite(v) for v in data.qpos))


    def test_test_page_button_exports_a_robot_folder(self):
        import os
        from unittest.mock import patch
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PyQt6.QtWidgets import QApplication
        from sparky.maker.workspace import MakerWindow
        app = QApplication.instance() or QApplication([])
        window = MakerWindow()
        window.project = smart_barrier()
        window.refresh(True)
        try:
            with tempfile.TemporaryDirectory() as folder, \
                    patch('sparky.maker.workspace.QFileDialog.getExistingDirectory', return_value=folder):
                target = window.export_robot()
                app.processEvents()
                self.assertTrue(target is not None and any(target.glob('*.urdf')))
                self.assertEqual(len(list(target.glob('*.stl'))), 2)
        finally:
            window.timer.stop()
            window.animation_timer.stop()
            window.project.saved_revision = window.project.data['revision']
            window.close()

if __name__ == '__main__':
    unittest.main()
