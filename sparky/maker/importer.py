"""Read parts from other programs. Files are untrusted: every size is checked before it is used."""
import base64
import math
import os
from pathlib import Path
import struct
import tempfile

from .geometry import kernel_available
from .project import MAX_IMPORT_STEP, MAX_IMPORT_TRIANGLES, ProjectError

MAX_STL_BYTES = 40 * 1024 * 1024
MAX_STEP_BYTES = MAX_IMPORT_STEP * 3 // 4


def _weld(corners):
    index, vertices, triangles = {}, [], []
    for corner in corners:
        if not all(math.isfinite(c) and abs(c) <= 100000 for c in corner):
            raise ProjectError('This file has points outside the 100 metre limit.')
        key = tuple(round(c, 4) for c in corner)
        if key not in index:
            index[key] = len(vertices) // 3
            vertices.extend(key)
        triangles.append(index[key])
    kept = []
    for i in range(0, len(triangles), 3):
        a, b, c = triangles[i:i + 3]
        if a != b and b != c and a != c:
            kept += [a, b, c]
    if not kept:
        raise ProjectError('This file has no triangles.')
    return {'vertices': vertices, 'triangles': kept}


def read_stl(raw):
    """Binary or text STL to a welded mesh."""
    if len(raw) >= 84:
        count = struct.unpack('<I', raw[80:84])[0]
        if len(raw) == 84 + 50 * count:
            if count > MAX_IMPORT_TRIANGLES:
                raise ProjectError(f'This file has {count} triangles. Sparky imports up to {MAX_IMPORT_TRIANGLES}.')
            corners = []
            for k in range(count):
                values = struct.unpack_from('<9f', raw, 84 + 50 * k + 12)
                corners += [values[0:3], values[3:6], values[6:9]]
            return _weld(corners)
    if not raw[:512].lstrip().lower().startswith(b'solid'):
        raise ProjectError('This does not look like an STL file.')
    corners = []
    try:
        for line in raw.decode('ascii', 'replace').splitlines():
            words = line.split()
            if len(words) == 4 and words[0] == 'vertex':
                corners.append(tuple(float(w) for w in words[1:]))
                if len(corners) > 3 * MAX_IMPORT_TRIANGLES:
                    raise ProjectError(f'Sparky imports up to {MAX_IMPORT_TRIANGLES} triangles.')
    except ValueError as exc:
        raise ProjectError('This STL file has a broken number in it.') from exc
    if not corners or len(corners) % 3:
        raise ProjectError('This STL file is incomplete.')
    return _weld(corners)


def step_shape(cq, encoded):
    """The exact solid from a stored STEP file. OpenCascade reads files, so it goes through a private temp file."""
    folder = tempfile.mkdtemp(prefix='sparky-step-')
    path = Path(folder) / 'part.step'
    try:
        path.write_bytes(base64.b64decode(encoded))
        os.chmod(path, 0o600)
        return cq.importers.importStep(str(path))
    finally:
        path.unlink(missing_ok=True)
        os.rmdir(folder)


def read_step(raw):
    if not kernel_available():
        raise ProjectError('Importing STEP needs the CAD engine.')
    if b'ISO-10303-21' not in raw[:200]:
        raise ProjectError('This does not look like a STEP file.')
    import cadquery as cq
    encoded = base64.b64encode(raw).decode('ascii')
    try:
        shape = step_shape(cq, encoded)
        points, triangles = shape.val().tessellate(.2, .2) if len(shape.vals()) == 1 else shape.combine().val().tessellate(.2, .2)
    except ProjectError:
        raise
    except Exception as exc:
        raise ProjectError('Sparky could not read this STEP file.') from exc
    if len(triangles) > MAX_IMPORT_TRIANGLES:
        raise ProjectError(f'This part needs {len(triangles)} triangles to draw. Sparky imports up to {MAX_IMPORT_TRIANGLES}.')
    mesh = _weld([points[i].toTuple() for t in triangles for i in t])
    return mesh, encoded


def read_part(path):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in ('.stl', '.step', '.stp'):
        raise ProjectError('Choose an STL or STEP file.')
    limit = MAX_STL_BYTES if suffix == '.stl' else MAX_STEP_BYTES
    if path.stat().st_size > limit:
        raise ProjectError(f'That file is too big. The limit is {limit // (1024 * 1024)} MB.')
    raw = path.read_bytes()
    if suffix == '.stl':
        return {'source': path.name[:200], 'mesh': read_stl(raw)}
    mesh, encoded = read_step(raw)
    return {'source': path.name[:200], 'mesh': mesh, 'step': encoded}
