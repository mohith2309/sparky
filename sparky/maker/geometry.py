"""Parametric CAD with an optional Open Cascade kernel and native meshes."""
from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import importlib.util
import json
import math
from pathlib import Path
from .project import ProjectError, _orient, arc_points, entity_ring, outline_area, signed_area, smooth_ring, validate_project


def kernel_available():
    return importlib.util.find_spec('cadquery') is not None


@dataclass
class Mesh:
    vertices: list
    triangles: list
    color: str = '#d97757'
    solid_id: str = ''

    def bounds(self):
        return tuple((min(v[i] for v in self.vertices), max(v[i] for v in self.vertices)) for i in range(3))


def rotate(point, angles):
    x, y, z = point
    rx, ry, rz = (math.radians(a) for a in angles)
    y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
    x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
    x, y = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
    return x, y, z


def transform(point, solid):
    return tuple(a + b for a, b in zip(rotate(point, solid['rotation']), solid['position']))


def _ring(entity):
    """An entity's outline in sketch coordinates, counter-clockwise."""
    if entity['type'] == 'profile':
        ring = [tuple(p) for p in entity_ring(entity)]
        return ring if signed_area(ring) > 0 else ring[::-1]
    x, y = entity['x'], entity['y']
    if entity['type'] == 'rectangle':
        w, h = entity['width'] / 2, entity['height'] / 2
        return [(x - w, y - h), (x + w, y - h), (x + w, y + h), (x - w, y + h)]
    # circles as 64-gons; polygons with their corner 0 on the +x axis
    n = entity['sides'] if entity['type'] == 'polygon' else 64
    return [(x + entity['radius'] * math.cos(i * math.tau / n), y + entity['radius'] * math.sin(i * math.tau / n)) for i in range(n)]


def _inside(p, a, b, c):
    return _orient(a, b, p) >= 0 and _orient(b, c, p) >= 0 and _orient(c, a, p) >= 0


def ears(ring):
    """Counter-clockwise triangles (index triples) covering a simple counter-clockwise polygon."""
    left, out = list(range(len(ring))), []
    while len(left) > 3:
        for k in range(len(left)):
            i, j, l = left[k - 1], left[k], left[(k + 1) % len(left)]
            turn = _orient(ring[i], ring[j], ring[l])
            if turn == 0:            # a straight corner adds no area
                del left[k]
                break
            if turn > 0 and not any(_inside(ring[m], ring[i], ring[j], ring[l]) for m in left if m not in (i, j, l)):
                out.append((i, j, l))
                del left[k]
                break
        else:
            break                    # numerically stuck: fan the rest
    out += [(left[0], left[k], left[k + 1]) for k in range(1, len(left) - 1)]
    return out


def _place(local, sketch, solid):
    """Sketch-plane points (u, v, along the normal) to world coordinates."""
    if sketch['plane'] == 'XZ':
        local = [(a, -z, b) for a, b, z in local]
    elif sketch['plane'] == 'YZ':
        local = [(z, a, b) for a, b, z in local]
    return [transform(v, solid) for v in local]


def _basic_mesh(sketch, solid):
    vertices, faces = [], []
    for entity in sketch['entities']:
        ring = _ring(entity)
        n, offset = len(ring), len(vertices)
        local = [(a, b, z) for z in (0, solid['depth']) for a, b in ring]
        if entity['type'] == 'profile':     # may be concave: ear-clipped caps
            for i, j, l in ears(ring):
                faces.extend([(offset + l, offset + j, offset + i), (offset + n + i, offset + n + j, offset + n + l)])
        else:                               # convex: center fans
            local += [(entity['x'], entity['y'], 0), (entity['x'], entity['y'], solid['depth'])]
            for i in range(n):
                j = (i + 1) % n
                faces.extend([(offset + 2*n, offset + j, offset + i), (offset + 2*n + 1, offset + n+i, offset + n+j)])
        for i in range(n):
            j = (i + 1) % n
            faces.extend([(offset + i, offset + j, offset + n+j), (offset + i, offset + n+j, offset + n+i)])
        vertices.extend(_place(local, sketch, solid))
    return Mesh(vertices, faces, solid['color'], solid['id'])


def _revolve_mesh(sketch, solid):
    """A revolved sketch: right-handed about the sketch's X or Y axis, like the CAD kernel."""
    vertices, faces = [], []
    full, about_y = solid['angle'] >= 360, solid['axis'] == 'Y'
    steps = max(8, round(48 * solid['angle'] / 360))
    for entity in sketch['entities']:
        ring = _ring(entity)
        n, offset = len(ring), len(vertices)
        local = []
        for k in range(steps if full else steps + 1):
            c, s = math.cos(math.radians(solid['angle']) * k / steps), math.sin(math.radians(solid['angle']) * k / steps)
            local += [(u * c, v, -u * s) if about_y else (u, v * c, v * s) for u, v in ring]

        def at(k, i):
            return offset + (k % steps if full else k) * n + i
        # The sketch sweeps toward +normal (forward) or -normal; that sets the winding.
        side = sum(u for u, _ in ring) if about_y else sum(v for _, v in ring)
        forward = (-side if about_y else side) > 0
        for k in range(steps):
            for i in range(n):
                a, b, c, d = at(k, i), at(k, (i + 1) % n), at(k + 1, (i + 1) % n), at(k + 1, i)
                faces += [(a, b, c), (a, c, d)] if forward else [(a, c, b), (a, d, c)]
        if not full:
            for i, j, l in ears(ring):
                start, end = (at(0, i), at(0, j), at(0, l)), (at(steps, i), at(steps, j), at(steps, l))
                faces += [start[::-1], end] if forward else [start, end[::-1]]
        vertices.extend(_place(local, sketch, solid))
    return Mesh(vertices, faces, solid['color'], solid['id'])


def _kernel_outline(wp, entity):
    """The exact outline: straight edges and true circular arcs."""
    if entity.get('smooth'):    # the same sampled curve as every other client, so sizes always agree
        return wp.polyline([tuple(p) for p in smooth_ring(entity['points'])]).close()
    points, bulges = entity['points'], entity.get('bulges') or [0] * len(entity['points'])
    if not any(bulges):
        return wp.polyline([tuple(p) for p in points]).close()
    wp = wp.moveTo(*points[0])
    for i, bulge in enumerate(bulges):
        end = points[(i + 1) % len(points)]
        if bulge:
            wp = wp.threePointArc(tuple(arc_points(points[i], end, bulge, 2)[0]), tuple(end))
        elif i < len(points) - 1:
            wp = wp.lineTo(*end)
    return wp.close()


def _kernel_profile(cq, sketch, entity, solid):
    """One sketch entity extruded or revolved by the CAD kernel."""
    wp = cq.Workplane(sketch['plane'])
    if solid['operation'] == 'extrude':
        if entity['type'] == 'profile':
            return _kernel_outline(wp, entity).extrude(solid['depth'])
        wp = wp.center(entity['x'], entity['y'])
        if entity['type'] == 'rectangle':
            profile = wp.rect(entity['width'], entity['height'])
        elif entity['type'] == 'polygon':   # corner 0 at angle 0, like the web
            profile = wp.polygon(entity['sides'], 2 * entity['radius'])
        else:
            profile = wp.circle(entity['radius'])
        return profile.extrude(solid['depth'])
    # Revolve: keep the workplane origin on the axis, so draw at absolute sketch positions.
    if entity['type'] == 'profile':
        profile = _kernel_outline(wp, entity)
    else:
        wp = wp.moveTo(entity['x'], entity['y'])
        profile = (wp.rect(entity['width'], entity['height']) if entity['type'] == 'rectangle'
                   else wp.polygon(entity['sides'], 2 * entity['radius']) if entity['type'] == 'polygon'
                   else wp.circle(entity['radius']))
    return profile.revolve(solid['angle'], (0, 0, 0), (1, 0, 0) if solid['axis'] == 'X' else (0, 1, 0))


EDGES = {'all': None, 'vertical': '|Z', 'top': '>Z', 'bottom': '<Z'}
AXES = {'X': (1, 0, 0), 'Y': (0, 1, 0), 'Z': (0, 0, 1)}


def pattern_step(solid):
    """Degrees between circular copies: a full turn shares 360° out evenly, a partial one ends on its angle."""
    return solid['angle'] / (solid['count'] if solid['angle'] == 360 else solid['count'] - 1)


MAX_MESH_POINTS = 3_000_000
_built = OrderedDict()      # finished solids, so an edit rebuilds only what it touched


def _fingerprint(solid, sketch, operands, kernel):
    recipe = {k: v for k, v in solid.items() if k != 'name'}
    return hashlib.sha1(json.dumps([recipe, sketch, operands, kernel], sort_keys=True).encode()).hexdigest()


def _chosen_edges(base, choice):
    """A named set of edges, or edges picked on the model, stored by where their midpoints sit."""
    if isinstance(choice, str):
        return base.edges(EDGES[choice]) if EDGES[choice] else base.edges()
    edges, chosen = base.edges().vals(), []
    for point in choice['near']:
        spot = tuple(point)
        best = min(edges, key=lambda e: math.dist(e.positionAt(.5).toTuple(), spot))
        if math.dist(best.positionAt(.5).toTuple(), spot) > .5:
            raise ProjectError('An edge you picked is gone. The model has changed, so pick the edges again.')
        chosen.append(best)
    return base.newObject(chosen)


class GeometryEngine:
    def __init__(self, project, use_kernel=None):
        self.project = validate_project(project)
        self.use_kernel = kernel_available() if use_kernel is None else use_kernel
        if self.use_kernel and not kernel_available():
            raise ProjectError('The CAD kernel is not installed in this runtime.')
        self.shapes = {}
        self.meshes = {}
        self.mesh_points = 0

    def build(self):
        by_sketch = {s['id']: s for s in self.project['sketches']}
        if self.use_kernel:
            import cadquery as cq
        keys = {}
        for solid in self.project['solids']:
            key = keys[solid['id']] = _fingerprint(solid, by_sketch.get(solid.get('sketchId')), [keys[o] for o in solid.get('operands', [])], self.use_kernel)
            if key in _built:
                _built.move_to_end(key)
                shape, self.meshes[solid['id']] = _built[key]
                if shape is not None:
                    self.shapes[solid['id']] = shape
                continue
            self._build_solid(solid, by_sketch, cq if self.use_kernel else None)
            _built[key] = (self.shapes.get(solid['id']), self.meshes[solid['id']])
            while len(_built) > 256:
                _built.popitem(last=False)
        return self

    def _spend(self, sketch, solid):
        """Refuse a project whose meshes would be enormous, before any of it is allocated."""
        rows = 2 if solid['operation'] == 'extrude' else max(8, round(48 * solid['angle'] / 360)) + 1
        self.mesh_points += rows * sum(len(_ring(entity)) for entity in sketch['entities'])
        if self.mesh_points > MAX_MESH_POINTS:
            raise ProjectError('This project is too detailed to draw without the CAD engine.')

    def _operand(self, solid_id):
        if solid_id not in self.shapes:
            raise ProjectError('Imported meshes can be placed, measured and printed, but not cut or rounded. Import a STEP file for that.')
        return self.shapes[solid_id]

    def _build_import(self, solid, cq):
        """A part from another program. The stored mesh draws it everywhere; a stored STEP also gives exact CAD."""
        flat = solid['mesh']['vertices']
        local = [(flat[i], flat[i + 1], flat[i + 2]) for i in range(0, len(flat), 3)]
        flat = solid['mesh']['triangles']
        triangles = [(flat[i], flat[i + 1], flat[i + 2]) for i in range(0, len(flat), 3)]
        self.meshes[solid['id']] = Mesh([transform(v, solid) for v in local], triangles, solid['color'], solid['id'])
        if cq is not None and solid.get('step'):
            from .importer import step_shape
            result = step_shape(cq, solid['step'])
            for axis, angle in zip(((1, 0, 0), (0, 1, 0), (0, 0, 1)), solid['rotation']):
                if angle:
                    result = result.rotate((0, 0, 0), axis, angle)
            self.shapes[solid['id']] = result.translate(tuple(solid['position']))

    def edge_lines(self, solid_id):
        """Every real edge of a part as (midpoint, polyline), for picking on the model."""
        lines = []
        for edge in self._operand(solid_id).edges().vals():
            middle = edge.positionAt(.5).toTuple()
            lines.append((middle, [edge.positionAt(t / 12).toTuple() for t in range(13)]))
        return lines

    def _build_solid(self, solid, by_sketch, cq):
        if solid['operation'] == 'import':
            self._build_import(solid, cq)
            return
        if not self.use_kernel:
            if solid['operation'] not in ('extrude', 'revolve'):
                raise ProjectError('Boolean operations, patterns, mirrors, rounding, bevelling and hollowing need the CAD engine. Open this project with scripts/run_maker.sh.')
            build = _basic_mesh if solid['operation'] == 'extrude' else _revolve_mesh
            self._spend(by_sketch[solid['sketchId']], solid)
            self.meshes[solid['id']] = build(by_sketch[solid['sketchId']], solid)
            return
        try:
            if solid['operation'] in ('extrude', 'revolve'):
                sketch = by_sketch[solid['sketchId']]
                result = None
                for entity in sketch['entities']:
                    shape = _kernel_profile(cq, sketch, entity, solid)
                    result = shape if result is None else result.union(shape)
            elif solid['operation'] == 'shell':
                base = self._operand(solid['operands'][0])
                result = base.faces('>Z' if solid['openFace'] == 'top' else '<Z').shell(-solid['thickness'])
            elif solid['operation'] in ('fillet', 'chamfer'):
                base = self._operand(solid['operands'][0])
                edges = _chosen_edges(base, solid['edges'])
                result = edges.fillet(solid['radius']) if solid['operation'] == 'fillet' else edges.chamfer(solid['radius'])
            elif solid['operation'] == 'pattern':
                base = result = self._operand(solid['operands'][0])
                for i in range(1, solid['count']):
                    result = result.union(base.translate(tuple(i * d for d in solid['offset'])) if solid['pattern'] == 'linear'
                                          else base.rotate((0, 0, 0), AXES[solid['axis']], i * pattern_step(solid)))
            elif solid['operation'] == 'mirror':
                result = self._operand(solid['operands'][0]).mirror(solid['plane'], (0, 0, 0), union=True)
            else:
                first, second = (self._operand(s) for s in solid['operands'])
                result = {'union': first.union, 'cut': first.cut, 'intersect': first.intersect}[solid['operation']](second)
            for axis, angle in zip(((1, 0, 0), (0, 1, 0), (0, 0, 1)), solid['rotation']):
                if angle:
                    result = result.rotate((0, 0, 0), axis, angle)
            result = result.translate(tuple(solid['position']))
            if not result.solids().vals() or not result.val().isValid():
                raise ProjectError('This operation produces no valid solid. Check dimensions and overlap.')
            self.shapes[solid['id']] = result
            points, triangles = result.val().tessellate(0.15, 0.15)
            if len(triangles) > 100000:
                raise ProjectError('This part is too detailed for the interactive viewport.')
            self.meshes[solid['id']] = Mesh([p.toTuple() for p in points], triangles, solid['color'], solid['id'])
        except ProjectError:
            raise
        except Exception as exc:
            raise ProjectError(f'Cannot build {solid["name"]}: {str(exc)[:180]}') from exc
    def visible_meshes(self):
        operands = {s for solid in self.project['solids'] for s in solid.get('operands', [])}
        return [mesh for key, mesh in self.meshes.items() if key not in operands]

    def volume(self, solid_id):
        if solid_id in self.shapes:
            return self.shapes[solid_id].val().Volume()
        solid = next(s for s in self.project['solids'] if s['id'] == solid_id)
        if solid['operation'] == 'import':
            mesh = self.meshes[solid_id]
            return abs(sum(a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])
                           for a, b, c in ([mesh.vertices[i] for i in t] for t in mesh.triangles))) / 6
        sketch = next(s for s in self.project['sketches'] if s['id'] == solid['sketchId'])
        if len(sketch['entities']) != 1:
            raise ProjectError('Exact combined volume requires the CAD kernel.')
        entity = sketch['entities'][0]
        ring = _ring(entity)
        if entity['type'] == 'rectangle':
            area = entity['width'] * entity['height']
        elif entity['type'] == 'polygon':
            area = entity['sides'] / 2 * entity['radius'] ** 2 * math.sin(math.tau / entity['sides'])
        elif entity['type'] == 'profile':
            area = abs(signed_area(ring)) if entity.get('smooth') else abs(outline_area(entity['points'], entity.get('bulges')))
        else:
            area = math.pi * entity['radius'] ** 2
        if solid['operation'] == 'extrude':
            return area * solid['depth']
        # Pappus: area times the distance its centroid travels around the axis
        if entity['type'] == 'profile':
            a6 = 6 * signed_area(ring)
            centre = [sum((ring[i][k] + ring[i - 1][k]) * (ring[i - 1][0] * ring[i][1] - ring[i][0] * ring[i - 1][1])
                          for i in range(len(ring))) / a6 for k in (0, 1)]
        else:
            centre = [entity['x'], entity['y']]
        return area * abs(centre[0 if solid['axis'] == 'Y' else 1]) * math.radians(solid['angle'])

    def export(self, solid_id, path):
        path = Path(path)
        if path.is_symlink():
            raise ProjectError('Export to a regular file, not a shortcut.')
        if path.suffix.lower() not in ('.stl', '.step', '.stp', '.3mf'):
            raise ProjectError('Choose STL, 3MF or STEP as the export file type.')
        if path.suffix.lower() == '.3mf':
            self.export_3mf(path, [solid_id])
            return
        if solid_id in self.shapes:
            import cadquery as cq
            cq.exporters.export(self.shapes[solid_id], str(path))
            return
        if path.suffix.lower() != '.stl':
            raise ProjectError('STEP export needs the CAD engine and a part made in Sparky or imported from STEP.')
        mesh = self.meshes[solid_id]
        lines = ['solid sparky']
        for face in mesh.triangles:
            a, b, c = (mesh.vertices[i] for i in face)
            u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
            normal = [u[1]*v[2] - u[2]*v[1], u[2]*v[0] - u[0]*v[2], u[0]*v[1] - u[1]*v[0]]
            norm = math.sqrt(sum(n*n for n in normal)) or 1
            lines.append(' facet normal ' + ' '.join(f'{n/norm:.8g}' for n in normal))
            lines.append('  outer loop')
            lines.extend('   vertex ' + ' '.join(f'{n:.8g}' for n in p) for p in (a, b, c))
            lines += ['  endloop', ' endfacet']
        lines.append('endsolid sparky')
        path.write_text('\n'.join(lines) + '\n', encoding='ascii')

    def export_3mf(self, path, solid_ids=None):
        """A 3MF print package: one coloured object per part, in millimetres.

        Vertices shared by neighbouring triangles are merged so slicers see a
        closed surface. All visible parts are exported when no ids are given.
        """
        import zipfile
        from xml.sax.saxutils import escape, quoteattr
        path = Path(path)
        if path.is_symlink():
            raise ProjectError('Export to a regular file, not a shortcut.')
        names = {s['id']: s['name'] for s in self.project['solids']}
        meshes = [self.meshes[i] for i in solid_ids] if solid_ids else self.visible_meshes()
        if not meshes:
            raise ProjectError('Add a part before exporting a 3MF file.')
        materials, objects, items = [], [], []
        for index, mesh in enumerate(meshes):
            materials.append(f'<base name={quoteattr(names.get(mesh.solid_id, "Part"))} displaycolor="{mesh.color.upper()}FF"/>')
            merged, vertices, triangles = {}, [], []
            for vertex in mesh.vertices:
                key = tuple(round(c, 6) for c in vertex)
                if key not in merged:
                    merged[key] = len(merged)
                    vertices.append('<vertex x="%.6g" y="%.6g" z="%.6g"/>' % key)
            lookup = [merged[tuple(round(c, 6) for c in v)] for v in mesh.vertices]
            for a, b, c in mesh.triangles:
                a, b, c = lookup[a], lookup[b], lookup[c]
                if len({a, b, c}) == 3:
                    triangles.append(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>')
            object_id = index + 2
            objects.append(f'<object id="{object_id}" type="model" name={quoteattr(names.get(mesh.solid_id, "Part"))} pid="1" pindex="{index}">'
                           f'<mesh><vertices>{"".join(vertices)}</vertices><triangles>{"".join(triangles)}</triangles></mesh></object>')
            items.append(f'<item objectid="{object_id}"/>')
        model = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                 '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
                 f'<metadata name="Title">{escape(self.project["name"])}</metadata>'
                 '<metadata name="Application">Sparky Maker 4.0</metadata>'
                 f'<resources><basematerials id="1">{"".join(materials)}</basematerials>{"".join(objects)}</resources>'
                 f'<build>{"".join(items)}</build></model>\n')
        content_types = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                         '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                         '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>\n')
        relationships = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                         '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
                         'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>\n')
        temporary = path.with_name('.' + path.name + '.partial')
        with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED) as package:
            package.writestr('[Content_Types].xml', content_types)
            package.writestr('_rels/.rels', relationships)
            package.writestr('3D/3dmodel.model', model)
        temporary.replace(path)
