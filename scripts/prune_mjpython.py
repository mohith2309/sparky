"""Remove MuJoCo's unused nested mjpython app before signing the frozen bundle."""
from pathlib import Path
import shutil
import sys
app = Path(sys.argv[1])
for root in ('Contents/Frameworks/mujoco', 'Contents/Resources/mujoco'):
    directory = app / root
    if not directory.is_dir():
        continue
    for child in directory.iterdir():
        if child.name.startswith('MuJoCo') and (child.name.endswith('.app') or '__dot__app' in child.name):
            if child.is_symlink():
                child.unlink()
            elif child.is_dir():
                shutil.rmtree(child)
            print('Removed unused mjpython launcher:', child)
