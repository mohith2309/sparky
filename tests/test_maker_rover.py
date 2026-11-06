"""Rover capstone: block language, distance sensor, arena and course evidence."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from sparky.maker.code import arduino_source, compile_program, run
from sparky.maker.courses import checkpoint, course_starter, obstacle_rover, rover_wiring
from sparky.maker.project import MakerProject, ProjectError
from sparky.maker.rover import checks, collides, resolve, sense, simulate_rover

FIXTURE = Path(__file__).parent / 'fixtures/obstacle-rover.sparkmaker'
WEB = Path(__file__).resolve().parents[2] / 'mohith-sites/sparky-alpha'


def with_code(project, source):
    project = MakerProject(json.loads(json.dumps(project.data)))
    project.change(lambda d: d['code'].update(source=source))
    return project


class LanguageTests(unittest.TestCase):
    def setUp(self):
        self.rover = MakerProject.load(FIXTURE)

    def test_blocks_choose_one_branch_and_trace_if_lines(self):
        source = 'set a to 2\nif a < 3\n  set b to 1\nelse\n  set b to 2\nend\nif a >= 3\n  set c to 1\nend\n'
        outcome = run(with_code(self.rover, source).data)
        self.assertEqual(outcome['variables'], {'a': 2, 'b': 1})
        self.assertEqual([t['line'] for t in outcome['trace']], [1, 2, 3, 7])

    def test_nested_blocks_and_every_operator(self):
        for op, expected in (('<', 1), ('>', 0), ('<=', 1), ('>=', 0), ('==', 0), ('!=', 1)):
            outcome = run(with_code(self.rover, f'set a to 1\nset r to 0\nif a {op} 2\n if a == 1\n  set r to 1\n end\nend\n').data)
            self.assertEqual(outcome['variables']['r'], expected, op)

    def test_structure_errors_name_the_line(self):
        cases = {'else\n': "Line 1: 'else' needs an 'if' above it.",
                 'end\n': "Line 1: 'end' has no matching 'if'.",
                 'set a to 1\nif a < 2\nset b to 1\n': "Line 2: Close this 'if' with 'end'.",
                 'if 1 < 2\nelse\nelse\nend\n': "Line 3: An 'if' can only have one 'else'.",
                 'if gap\nend\n': 'Line 1: Write a comparison like: if gap < 30',
                 'if 1<2\nend\n': 'Line 1: Write a comparison like: if gap < 30',
                 ''.join('if 1 < 2\n' for _ in range(9)) + 'end\n' * 9: 'Line 9: Blocks can nest up to 8 levels.'}
        for source, message in cases.items():
            with self.assertRaises(ProjectError) as caught:
                compile_program(source)
            self.assertEqual(str(caught.exception), message)

    def test_untaken_branch_is_still_syntax_checked(self):
        with self.assertRaises(ProjectError) as caught:
            run(with_code(self.rover, 'if 1 > 2\n  pwm D5 to x.__class__\nend\n').data)
        self.assertTrue(str(caught.exception).startswith('Line 2:'))
        with self.assertRaises(ProjectError):
            run(with_code(self.rover, 'if 1 > 2\n  servo D9 to __import__("os")\nend\n').data)

    def test_distance_reads_centimetres_with_half_up_rounding(self):
        source = 'read distance D7 D8 into gap\n'
        for mm, cm in ((1000, 100), (5, 2), (9000, 400), (123.45, 12.3), (122.5, 12.3), (124.5, 12.5)):
            outcome = run(with_code(self.rover, source).data, sensors={'sonar': mm})
            self.assertEqual(outcome['variables']['gap'], cm, mm)
        self.assertEqual(run(with_code(self.rover, source).data)['variables']['gap'], 100)

    def test_distance_needs_matching_powered_wiring(self):
        with self.assertRaisesRegex(ProjectError, 'Line 1: No distance sensor has TRIG on D8 and ECHO on D7.'):
            run(with_code(self.rover, 'read distance D8 D7 into gap\n').data)
        with self.assertRaisesRegex(ProjectError, 'Line 1: Use two different pins'):
            run(with_code(self.rover, 'read distance D7 D7 into gap\n').data)
        unpowered = with_code(self.rover, 'read distance D7 D8 into gap\n')
        unpowered.change(lambda d: d['circuit'].update(wires=[w for w in d['circuit']['wires'] if not (w['to'] == {'componentId': 'sonar', 'pin': 'VCC'})]))
        with self.assertRaisesRegex(ProjectError, 'Line 1: Power the distance sensor'):
            run(unpowered.data)

    def test_sensor_pins_cannot_be_outputs(self):
        with self.assertRaisesRegex(ProjectError, 'Distance sensor pins cannot also be outputs.'):
            run(with_code(self.rover, 'read distance D7 D8 into gap\nwrite D7 high\n').data)

    def test_arduino_export_keeps_blocks_and_sensor_helper(self):
        source = arduino_source(self.rover.data)
        for expected in ('float gap = 0;', 'gap = sparkyDistanceCm(7, 8);', 'pulseIn(echo, HIGH, 30000UL)',
                         'pinMode(7, OUTPUT);', 'pinMode(8, INPUT);', '  if ((gap) < (35)) {', '  } else {',
                         '    digitalWrite(12, HIGH);', 'analogWrite(5, int(constrain((0.7), 0.0f, 1.0f) * 255.0f + 0.5f));'):
            self.assertIn(expected, source)
        self.assertEqual(source.count('{'), source.count('}'))

    def test_export_rejects_reserved_and_unknown_names(self):
        with self.assertRaisesRegex(ProjectError, 'reserved in Arduino'):
            arduino_source(with_code(self.rover, 'set delay to 1\n').data)
        with self.assertRaisesRegex(ProjectError, 'Line 3: Unknown variable ghost.'):
            arduino_source(with_code(self.rover, 'set a to 1\nif a > 2\n  pwm D5 to ghost\nend\n').data)

    def test_rover_sketch_compiles_with_the_real_arduino_toolchain(self):
        from sparky.arduino.cli import ArduinoCLI
        cli = ArduinoCLI.find()
        if not cli:
            self.skipTest('arduino-cli is not installed')
        with tempfile.TemporaryDirectory() as folder:
            sketch = Path(folder) / 'rover'
            sketch.mkdir()
            (sketch / 'rover.ino').write_text(arduino_source(self.rover.data))
            done = subprocess.run(cli.compile_command(sketch, 'arduino:avr:uno'), capture_output=True, text=True, timeout=240)
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])


class ArenaTests(unittest.TestCase):
    def setUp(self):
        self.rover = MakerProject.load(FIXTURE)

    def test_fixture_rover_avoids_every_obstacle(self):
        result = simulate_rover(self.rover.data)
        self.assertEqual(result['collisions'], 0)
        self.assertAlmostEqual(result['path'], 3500.0, places=6)
        self.assertEqual(len(result['frames']), 201)
        self.assertTrue(all(c['passed'] for c in checks(self.rover.data, result)))
        self.assertEqual(simulate_rover(self.rover.data)['final'], result['final'])

    def test_drive_forward_only_bumps_into_the_first_obstacle(self):
        result = simulate_rover(course_starter('rover').data)
        self.assertEqual(result['collisions'], 1)
        self.assertLess(result['path'], 700)
        self.assertFalse(all(c['passed'] for c in checks(course_starter('rover').data, result)))

    def test_sensor_rays_and_collisions(self):
        settings = resolve({'arena': {'width': 1000, 'height': 1000}, 'obstacles': [{'x': 600, 'y': 400, 'width': 100, 'height': 200}],
                            'start': {'x': 200, 'y': 500, 'heading': 0}})
        self.assertAlmostEqual(sense(settings, 200, 500, 0), 310)  # 600 - (200 + radius 90)
        self.assertAlmostEqual(sense(settings, 200, 200, 0), 1000 - 290)
        self.assertTrue(collides(settings, 520, 500))
        self.assertFalse(collides(settings, 505, 500))
        self.assertTrue(collides(settings, 80, 500))

    def test_invalid_arena_settings_are_rejected(self):
        bad = [lambda r: r.update(radius=5), lambda r: r.update(duration=600), lambda r: r.update(surprise=1),
               lambda r: r['obstacles'].append({'x': 1990, 'y': 0, 'width': 100, 'height': 100}),
               lambda r: r['obstacles'].append({'x': 10, 'y': 10, 'width': 100}),
               lambda r: r['start'].update(x=10), lambda r: r.update(leftMotorId='__proto__'),
               lambda r: r['obstacles'].extend([{'x': 0, 'y': 0, 'width': 10, 'height': 10}] * 41)]
        for mutate in bad:
            project = MakerProject.load(FIXTURE)
            with self.assertRaises(ProjectError):
                project.change(lambda d: mutate(d['extensions']['rover']))
        with self.assertRaises(ProjectError):
            MakerProject.load(FIXTURE).change(lambda d: d['robot']['tests'].append({'name': 'Far', 'kind': 'rover_travel', 'minimum': -1}))

    def test_removing_a_motor_reports_a_clear_error(self):
        project = MakerProject.load(FIXTURE)
        project.change(lambda d: d['circuit'].update(components=[c for c in d['circuit']['components'] if c['id'] != 'motorR'],
                                                     wires=[w for w in d['circuit']['wires'] if 'motorR' not in (w['from']['componentId'], w['to']['componentId'])]))
        with self.assertRaisesRegex(ProjectError, 'Add two DC motors'):
            simulate_rover(project.data)


class CourseTests(unittest.TestCase):
    def test_rover_course_evidence_flow(self):
        project = course_starter('rover')
        data = project.data
        self.assertEqual(data['courses']['active'], 'rover')
        self.assertTrue(checkpoint(project, 'rover', 'shape')[0])
        self.assertTrue(checkpoint(project, 'rover', 'drive-wire')[0])
        self.assertFalse(checkpoint(project, 'rover', 'sonar-wire')[0])
        self.assertFalse(checkpoint(project, 'rover', 'sense-code')[0])
        complete = MakerProject.load(FIXTURE)
        self.assertEqual(rover_wiring(complete.data)['sensor'], {'id': 'sonar', 'trig': 'D7', 'echo': 'D8'})
        self.assertTrue(checkpoint(complete, 'rover', 'sonar-wire')[0])
        ok, message = checkpoint(complete, 'rover', 'sense-code')
        self.assertTrue(ok); self.assertIn('100 cm', message)
        result = simulate_rover(complete.data)
        self.assertFalse(checkpoint(complete, 'rover', 'avoid', rover=result, saved=False)[0])
        self.assertTrue(checkpoint(complete, 'rover', 'avoid', rover=result, saved=True)[0])
        complete.change(lambda d: d['code'].update(source=d['code']['source'].replace('gap < 35', 'gap < 36')))
        ok, message = checkpoint(complete, 'rover', 'avoid', rover=result, saved=True)
        self.assertFalse(ok); self.assertIn('current wiring', message)
        bumped = simulate_rover(project.data)
        self.assertFalse(checkpoint(project, 'rover', 'avoid', rover=bumped, saved=True)[0])

    def test_unplugging_one_driver_input_fails_drive_wiring(self):
        project = obstacle_rover()
        project.change(lambda d: d['circuit'].update(wires=[w for w in d['circuit']['wires'] if w['to']['pin'] != 'EN' or w['from']['pin'] != 'D6']))
        ok, message = checkpoint(project, 'rover', 'drive-wire')
        self.assertFalse(ok); self.assertIn('1 of 2', message)


class WebParityTests(unittest.TestCase):
    def test_web_rover_matches_native(self):
        node = shutil.which('node')
        if not node or not (WEB / 'src/rover.js').exists():
            self.skipTest('web studio rover is not available')
        script = '''import fs from 'node:fs';
import {simulateRover} from './src/rover.js';
const project = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));
const r = simulateRover(project);
console.log(JSON.stringify({collisions: r.collisions, path: r.path, final: r.final, frames: r.frames.length, xs: r.frames.map(f => [f.x, f.y])}));'''
        done = subprocess.run([node, '--input-type=module', '-e', script, str(FIXTURE)], cwd=WEB, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        web = json.loads(done.stdout)
        native = simulate_rover(MakerProject.load(FIXTURE).data)
        self.assertEqual(web['collisions'], native['collisions'])
        self.assertEqual(web['frames'], len(native['frames']))
        self.assertAlmostEqual(web['path'], native['path'], places=3)
        for (x, y), frame in zip(web['xs'], native['frames']):
            self.assertAlmostEqual(x, frame['x'], places=3); self.assertAlmostEqual(y, frame['y'], places=3)


if __name__ == '__main__':
    unittest.main()


class PrintExportTests(unittest.TestCase):
    def test_3mf_package_is_valid_coloured_and_watertight(self):
        import xml.etree.ElementTree as ET
        import zipfile
        from collections import Counter
        from sparky.maker.geometry import GeometryEngine
        project = MakerProject.load(FIXTURE)
        project.change(lambda d: d['solids'][0].update(name='Chassis <&> "v2"'))
        engine = GeometryEngine(project.data, False).build()
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'rover.3mf'
            engine.export_3mf(target)
            with zipfile.ZipFile(target) as package:
                self.assertEqual(sorted(package.namelist()), ['3D/3dmodel.model', '[Content_Types].xml', '_rels/.rels'])
                root = ET.fromstring(package.read('3D/3dmodel.model'))
            ns = {'m': 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'}
            self.assertEqual(root.get('unit'), 'millimeter')
            objects = root.findall('m:resources/m:object', ns)
            self.assertEqual(len(objects), 4)
            self.assertEqual(objects[0].get('name'), 'Chassis <&> "v2"')
            colours = [b.get('displaycolor') for b in root.findall('m:resources/m:basematerials/m:base', ns)]
            self.assertEqual(colours[0], '#6A9BCCFF')
            self.assertEqual(len(root.findall('m:build/m:item', ns)), 4)
            for obj in objects:
                triangles = [tuple(int(t.get(k)) for k in ('v1', 'v2', 'v3')) for t in obj.findall('m:mesh/m:triangles/m:triangle', ns)]
                edges = Counter()
                for a, b, c in triangles:
                    for edge in ((a, b), (b, c), (c, a)): edges[edge] += 1
                # Closed and consistently oriented: every edge is matched by its reverse once.
                self.assertTrue(all(edges[(b, a)] == count == 1 for (a, b), count in edges.items()), obj.get('name'))
            engine.export(project.data['solids'][1]['id'], Path(folder) / 'wheel.3mf')
            with zipfile.ZipFile(Path(folder) / 'wheel.3mf') as package:
                self.assertEqual(len(ET.fromstring(package.read('3D/3dmodel.model')).findall('m:resources/m:object', ns)), 1)
            self.assertFalse(any(p.name.endswith('.partial') for p in Path(folder).iterdir()))
