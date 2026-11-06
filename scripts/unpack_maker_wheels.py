"""Unpack one Python ABI's engine wheels, hard-linking identical data across ABIs.

Pure Python files MUST remain in ABI-specific directories: numpy/scipy releases
can differ between Python versions. Hard links only share byte-identical files.
"""
import hashlib
import os
from pathlib import Path
import sys
import zipfile

wheels, target, pool = map(Path, sys.argv[1:])
target.mkdir(parents=True, exist_ok=True)
pool.mkdir(parents=True, exist_ok=True)
for wheel in sorted(wheels.glob('*.whl')):
    with zipfile.ZipFile(wheel) as archive:
        for entry in archive.infolist():
            if entry.is_dir():
                continue
            name = Path(entry.filename)
            # Wheel .data/{purelib,platlib} payload belongs at site-packages root.
            if len(name.parts) > 2 and name.parts[0].endswith('.data') and name.parts[1] in ('purelib', 'platlib'):
                name = Path(*name.parts[2:])
            if name.is_absolute() or '..' in name.parts:
                raise ValueError(name)
            data = archive.read(entry)
            shared = pool / hashlib.sha256(data).hexdigest()
            if not shared.exists():
                shared.write_bytes(data)
                shared.chmod((entry.external_attr >> 16) & 0o777 or 0o644)
            dest = target / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists():
                dest.unlink()
            os.link(shared, dest)
