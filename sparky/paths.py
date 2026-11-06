# Where Sparky's files live — in all the lives it leads:
#
# 1. Running from the repo (developers, from-source): read-only data
#    (assets, examples) sits next to the code, and writable folders
#    (gallery, extensions) live in the repo too.
#
# 2. Running as a frozen standalone app (PyInstaller bundle, macOS):
#    read-only data is baked INSIDE the app.
#
# 3. Running from an installed copy (Windows installer, Linux package):
#    the code and data sit in a folder the user may not be allowed to
#    write to, marked by a `sparky-installed.txt` file next to the code.
#
# 4. Running from an update pack (see sparky_boot.py): the pack folder holds
#    the code and the read-only data, and has a pack.json next to them.
#
# In cases 2, 3 and 4 the writable folders move to a friendly ~/Sparky
# folder, so the installed app itself never changes.

import shutil
import os
import sys
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
_CODE_ROOT = Path(__file__).resolve().parent.parent

PACK = (_CODE_ROOT / "pack.json").exists()

if FROZEN and not PACK:
    RESOURCES = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    RESOURCES = _CODE_ROOT

INSTALLED = FROZEN or PACK or (_CODE_ROOT / "sparky-installed.txt").exists()
USER_DIR = (Path(os.environ['SPARKY_USER_DIR']).expanduser().resolve() if os.environ.get('SPARKY_USER_DIR')
            else Path.home() / "Sparky" if INSTALLED else _CODE_ROOT)

ASSETS_DIR = RESOURCES / "assets"
EXAMPLES_DIR = RESOURCES / "examples"
GALLERY_DIR = USER_DIR / "gallery"
EXTENSIONS_DIR = USER_DIR / "extensions"


def scratch_dir(*parts):
    """A private folder for files Sparky writes and then runs, compiles or loads
    (unsaved programs, sketches, icons). Never the system temp folder: on Linux
    that is the shared /tmp, where another account could put files there first."""
    from .update.where import data_dir
    folder = data_dir().joinpath("scratch", *parts)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    return folder


def prepare_user_dirs():
    """Create ~/Sparky (or repo folders) and seed the sample extension."""
    GALLERY_DIR.mkdir(parents=True, exist_ok=True)
    EXTENSIONS_DIR.mkdir(parents=True, exist_ok=True)
    if INSTALLED:
        for sample in sorted((RESOURCES / 'extensions').glob('*.py')):
            target = EXTENSIONS_DIR / sample.name
            if not target.exists():
                try:
                    shutil.copy(sample, target)
                except OSError:
                    pass
