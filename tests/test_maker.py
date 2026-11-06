"""Functional maker checks, runnable with stdlib unittest in both runtimes."""
from copy import deepcopy
import json
import math
from pathlib import Path
import tempfile
import unittest

from sparky.maker.project import MakerProject, ProjectError, identifier, new_project, validate_project
from sparky.maker.geometry import GeometryEngine, kernel_available
from sparky.maker.circuits import simulate
from sparky.maker.code import run, expression, arduino_source
from sparky.maker.courses import smart_barrier, component, checkpoint
from sparky.maker.robotics import RobotSimulation, physics_available


class ProjectTests(unittest.TestCase):
    def test_fixture_roundtrip_preserves_all_fields(self):
        fixture = Path(__file__).parent/'fixtures'/'smart-barrier.sparkmaker'
        project = MakerProject.load(fixture)
        with tempfile.TemporaryDirectory() as root:
            target = Path(root)/'barrier.sparkmaker'
            project.save(target)
            self.assertEqual(project.data, MakerProject.load(target).data)

    def test_failed_transaction_is_atomic(self):
        project = smart_barrier(); before = deepcopy(project.data)
        with self.assertRaises(ProjectError):
            project.change(lambda d: d['solids'][0].update(depth=-1))
        self.assertEqual(project.data, before)

    def test_ids_are_portable_to_web_attributes_and_object_maps(self):
        for value in ['__proto__', 'constructor', 'with spaces', '<img>', '" onclick="alert(1)']:
            bad = smart_barrier().data
            bad['circuit']['components'][0]['id'] = value
            with self.assertRaises(ProjectError):
                validate_project(bad)

    def test_undo_redo_keep_monotonic_revisions(self):
        p = MakerProject(); p.add_sketch(); revision = p.data['revision']
        self.assertTrue(p.undo()); self.assertFalse(p.data['solids'])
        self.assertTrue(p.redo()); self.assertEqual(len(p.data['solids']), 1)
        self.assertGreater(p.data['revision'], revision)

    def test_dimension_constraint_rebuilds_source(self):
        p = MakerProject(); p.add_sketch()
        sketch = p.data['sketches'][0]
        p.constrain(sketch['id'], sketch['entities'][0]['id'], 'width', 80)
        self.assertEqual(p.data['sketches'][0]['entities'][0]['width'], 80)
        self.assertEqual(GeometryEngine(p.data, False).build().volume(p.data['solids'][0]['id']), 80*40*10)

    def test_unknown_version_nonfinite_and_dangling_refs_rejected(self):
        p = smart_barrier().data
        for mutation in [lambda d: d.update(schemaVersion=999), lambda d: d['solids'][0].update(depth=math.inf),
                         lambda d: d['solids'][0].update(sketchId='missing'),
                         lambda d: d['circuit']['wires'][0]['to'].update(pin='no-pin')]:
            bad = deepcopy(p); mutation(bad)
            with self.assertRaises(ProjectError): validate_project(bad)

    def test_cycles_and_duplicate_ids_rejected(self):
        p = smart_barrier().data
        bad = deepcopy(p); joint = deepcopy(bad['robot']['joints'][0]); joint['id'] = identifier()
        joint['childId'], joint['parentId'] = joint['parentId'], joint['childId']; bad['robot']['joints'].append(joint)
        with self.assertRaises(ProjectError): validate_project(bad)
        bad = deepcopy(p); bad['solids'].append(deepcopy(bad['solids'][0]))
        with self.assertRaises(ProjectError): validate_project(bad)

    def test_save_history_preserves_previous_version(self):
        p = smart_barrier()
        with tempfile.TemporaryDirectory() as root:
            target = Path(root)/'project.sparkmaker'; p.save(target)
            before = target.read_text(); p.change(lambda d: d.update(name='Changed')); p.save()
            history = list((Path(root)/'.project.sparkmaker.history').glob('*.json'))
            self.assertEqual(len(history), 1); self.assertEqual(history[0].read_text(), before)
            self.assertFalse(p.dirty)

    def test_save_rejects_symlink(self):
        p = smart_barrier()
        with tempfile.TemporaryDirectory() as root:
            target = Path(root)/'target'; target.write_text('keep')
            link = Path(root)/'link'; link.symlink_to(target)
            with self.assertRaises(ProjectError): p.save(link)
            self.assertEqual(target.read_text(), 'keep')

    def test_malformed_reference_types_and_test_values_raise_readable_errors(self):
        p = smart_barrier().data
        for mutation in [lambda d: d['solids'][0].update(sketchId=[]),
                         lambda d: d['circuit']['components'][0].update(kind=[]),
                         lambda d: d['circuit']['wires'][0]['from'].update(componentId={}),
                         lambda d: d['robot']['joints'][0].update(parentId=[]),
                         lambda d: d['robot']['tests'][0].update(minimum='bad')]:
            bad = deepcopy(p); mutation(bad)
            with self.assertRaises(ProjectError): validate_project(bad)


class CircuitTests(unittest.TestCase):
    def setUp(self):
        self.project = smart_barrier().data
        self.board = next(c for c in self.project['circuit']['components'] if c['kind'] == 'uno')
        self.servo = next(c for c in self.project['circuit']['components'] if c['kind'] == 'servo')
        self.pot = next(c for c in self.project['circuit']['components'] if c['kind'] == 'potentiometer')

    def test_real_pot_voltage_drives_servo(self):
        for value in (0, .25, .5, 1):
            self.pot['properties']['value'] = value
            result = run(self.project)
            self.assertTrue(result['circuit'].safe_to_run)
            self.assertAlmostEqual(result['variables']['knob'], value, places=5)
            self.assertAlmostEqual(result['circuit'].components[self.servo['id']]['angle'], value*180, places=3)

    def test_led_current_follows_series_resistance(self):
        result = run(self.project)['circuit']
        led = next(state for state in result.components.values() if state['kind'] == 'led')
        self.assertTrue(led['lit']); self.assertAlmostEqual(led['currentMA'], 3000/230, places=2)

    def test_led_without_resistor_reports_overcurrent(self):
        resistor = next(c for c in self.project['circuit']['components'] if c['kind'] == 'resistor')
        resistor['properties']['resistance'] = 1
        result = run(self.project)['circuit']
        self.assertFalse(result.safe_to_run)
        self.assertTrue(any('25 mA' in d['message'] for d in result.diagnostics))

    def test_power_short_prevents_run(self):
        self.project['circuit']['wires'].append({'id': identifier(), 'from': {'componentId': self.board['id'], 'pin': '5V'}, 'to': {'componentId': self.board['id'], 'pin': 'GND'}})
        self.assertFalse(simulate(self.project['circuit']).safe_to_run)
        with self.assertRaises(ProjectError): run(self.project)

    def test_disconnected_servo_is_not_powered(self):
        self.project['circuit']['wires'] = [w for w in self.project['circuit']['wires'] if w['to'] != {'componentId': self.servo['id'], 'pin': 'GND'}]
        result = run(self.project)['circuit']
        self.assertFalse(result.components[self.servo['id']]['powered'])

    def test_floating_analog_is_an_error(self):
        self.project['circuit']['wires'] = [w for w in self.project['circuit']['wires'] if w['from'] != {'componentId': self.board['id'], 'pin': 'A0'}]
        with self.assertRaisesRegex(ProjectError, 'floating'): run(self.project)

    def test_breadboard_rows_are_actual_nets(self):
        breadboard = component('breadboard'); self.project['circuit']['components'].append(breadboard)
        self.project['circuit']['wires'].append({'id': identifier(), 'from': {'componentId': self.board['id'], 'pin': '5V'}, 'to': {'componentId': breadboard['id'], 'pin': '1a'}})
        result = simulate(self.project['circuit'])
        self.assertEqual(result.voltages[breadboard['id']+':1e'], 5)
        self.assertIsNone(result.voltages[breadboard['id']+':2a'])

    def test_code_cannot_call_or_import(self):
        for source in ['__import__("os")', 'x.__class__', '[0]*100000000', '2**1000000', '1/0']:
            with self.assertRaises(ProjectError): expression(source, {})

    def test_arduino_export_uses_wired_pins(self):
        source = arduino_source(self.project)
        self.assertIn('analogRead(A0) / 1023.0', source)
        self.assertIn('servo_9.attach(9)', source)
        self.assertIn('pinMode(13, OUTPUT)', source)


class GeometryTests(unittest.TestCase):
    def test_mesh_has_closed_oriented_edges_and_expected_bounds(self):
        p = MakerProject(); part = p.add_sketch(width=20, height=30, depth=10)
        engine = GeometryEngine(p.data, False).build(); mesh = engine.meshes[part]
        counts = {}
        for face in mesh.triangles:
            for a, b in zip(face, face[1:]+face[:1]): counts[(a,b)] = counts.get((a,b), 0)+1
        self.assertTrue(all(counts.get((b,a)) == count for (a,b), count in counts.items()))
        self.assertEqual(mesh.bounds(), ((-10,10),(-15,15),(0,10)))

    def test_stl_export_contains_real_triangles(self):
        p = MakerProject(); part = p.add_sketch('circle', radius=10, depth=5)
        engine = GeometryEngine(p.data, False).build()
        with tempfile.TemporaryDirectory() as root:
            target = Path(root)/'part.stl'; engine.export(part,target)
            self.assertEqual(target.read_text().count('facet normal'), 256)
            with self.assertRaises(ProjectError): engine.export(part,Path(root)/'part.step')

    @unittest.skipUnless(kernel_available(), 'Open Cascade not in this runtime')
    def test_cad_boolean_cut_changes_volume_and_step_roundtrips(self):
        p = MakerProject(); base = p.add_sketch(width=40, height=30, depth=10); hole = p.add_sketch('circle', radius=5, depth=10)
        cut = p.boolean('cut',base,hole); engine = GeometryEngine(p.data).build()
        self.assertAlmostEqual(engine.volume(cut),12000-math.pi*25*10, places=4)
        self.assertEqual(len(engine.visible_meshes()),1)
        with tempfile.TemporaryDirectory() as root:
            target = Path(root)/'part.step'; engine.export(cut,target)
            import cadquery as cq
            self.assertAlmostEqual(cq.importers.importStep(str(target)).val().Volume(),engine.volume(cut), places=4)


class RoboticsTests(unittest.TestCase):
    def test_kinematic_mesh_tracks_wired_servo(self):
        p = smart_barrier().data; g = GeometryEngine(p,False).build(); result=run(p)['circuit']
        sim = RobotSimulation(p,g,physics=False); frame=sim.step(.02,result)
        self.assertAlmostEqual(next(iter(frame.joints.values())),90)
        self.assertGreater(max(v[2] for v in frame.meshes[1].vertices),100)
        sim.reset(); self.assertEqual(sim.history,[])

    @unittest.skipUnless(physics_available(), 'MuJoCo not in this runtime')
    def test_physics_barrier_reaches_wired_target_and_passes_recorded_checks(self):
        p = smart_barrier().data; g = GeometryEngine(p,False).build(); result=run(p)['circuit']
        sim = RobotSimulation(p,g,physics=True)
        for _ in range(250): frame=sim.step(.02,result)
        self.assertGreater(frame.time,4.9)
        self.assertTrue(all(t['passed'] for t in sim.checks()),sim.checks())
        self.assertLess(abs(float(sim.data.qvel[0])), 0.01, 'The arm must settle, not chatter at a similar sampled angle.')

    def test_course_checks_actual_circuit_not_saved_progress(self):
        p = smart_barrier(); self.assertTrue(checkpoint(p,'barrier','wire')[0])
        p.data['circuit']['wires']=[]; p.data['courses']['completed']=['barrier/wire']
        self.assertFalse(checkpoint(p,'barrier','wire')[0])


if __name__ == '__main__':
    unittest.main()
