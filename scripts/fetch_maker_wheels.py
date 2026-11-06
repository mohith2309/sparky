"""Resolve engine wheels per Linux ABI; never mistake network failure for absence."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import urllib.request
from packaging.tags import compatible_tags, cpython_tags
from packaging.utils import parse_wheel_filename

parser = argparse.ArgumentParser()
parser.add_argument('--python-version', required=True)
parser.add_argument('--platform', action='append', required=True)
parser.add_argument('--arch', required=True)
parser.add_argument('--dest', type=Path, required=True)
parser.add_argument('--report', type=Path, required=True)
args = parser.parse_args()
version = tuple(map(int, args.python_version.split('.')))
valid = set(cpython_tags(version, platforms=args.platform)) | set(compatible_tags(version, platforms=args.platform))
args.dest.mkdir(parents=True, exist_ok=True)
engines = {}
for name, package, release, requirements in (
    ('MuJoCo', 'mujoco', '3.16.0', ['mujoco==3.16.0']),
    ('OpenCascade', 'cadquery-ocp',
     '7.8.1.1.post1' if version == (3, 10) else '7.9.3.1.1',
     ['cadquery==2.7.0', 'cadquery-ocp==7.8.1.1.post1'] if version == (3, 10)
     else ['cadquery==2.8.0', 'cadquery-ocp==7.9.3.1.1']),
):
    url = f'https://pypi.org/pypi/{package}/{release}/json'
    with urllib.request.urlopen(url, timeout=20) as response:
        metadata = json.load(response)
    candidates = [entry['filename'] for entry in metadata['urls']
                  if entry['filename'].endswith('.whl')
                  and parse_wheel_filename(entry['filename'])[3] & valid]
    if not candidates:
        engines[name] = {'available': False, 'reason': 'No compatible engine wheel on PyPI', 'source': url}
        continue
    command = [sys.executable, '-m', 'pip', 'download', '--quiet', '--only-binary=:all:',
               '--python-version', args.python_version, '--implementation', 'cp', '-d', str(args.dest)]
    for platform in args.platform:
        command += ['--platform', platform]
    # Dependency or download failures are real build failures, not permission
    # to silently ship a degraded runtime despite published compatible wheels.
    # pip cross-download checks Requires-Python but evaluates dependency
    # markers against this Mac/Python 3.12 build host. Supply 3.10 backports
    # used by aiohttp, older etils/matplotlib, and the SDK explicitly.
    backports = ['async-timeout', 'importlib_resources', 'tomli', 'exceptiongroup'] if version == (3, 10) else []
    subprocess.run(command + requirements + backports, check=True)
    engines[name] = {'available': True, 'version': release, 'candidates': candidates, 'source': url}
summary = f'{args.arch} Python {args.python_version}: ' + ' / '.join(
    name if data['available'] else f'{name} fallback ({data["reason"]})' for name, data in engines.items())
print(summary, flush=True)
with args.report.open('a') as report:
    report.write(summary + '\n')
(args.dest / 'engines.json').write_text(json.dumps(engines, indent=2) + '\n')
