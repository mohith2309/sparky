#!/bin/zsh
# Builds the fully self-contained Sparky app: Python, Qt, code, examples,
# assets — everything inside one Sparky.app. Output: dist/Sparky.app,
# dist/Sparky-macOS.zip and dist/Sparky-Installer.dmg (the Mac download).
#
# Needs: .venv with PyQt6 + pyinstaller, and assets/sparky.icns
# (run scripts/make_app_bundle.sh once first if the icns is missing).

set -e
cd "$(dirname "$0")/.."
MAC_VENV="${MAC_VENV:-$PWD/.venv}"
BUILD_PY="${BUILD_PY:-$PWD/.buildvenv/bin/python}"
"$MAC_VENV/bin/python" scripts/archive_build.py dist build/Sparky

echo "Building standalone Sparky.app (this takes a minute)..."
EXTRA=($("$MAC_VENV/bin/python" scripts/stdlib_imports.py))
"$MAC_VENV/bin/pyinstaller" --noconfirm --clean --windowed \
  --name Sparky \
  --paths . \
  --hidden-import anthropic \
  --hidden-import sparky_boot \
  "${EXTRA[@]}" \
  --collect-data certifi \
  --collect-all OCP \
  --collect-all cadquery \
  --collect-all mujoco \
  --collect-all vtkmodules \
  --collect-all casadi \
  --collect-all numba \
  --collect-all llvmlite \
  --icon assets/sparky.icns \
  --osx-bundle-identifier io.github.mohith2309.sparky \
  --add-data "assets:assets" \
  --add-data "examples:examples" \
  --add-data "extensions:extensions" \
  --add-data "GUIDE.md:." \
  --add-data "sparky/maker/assets:sparky/maker/assets" \
  scripts/sparky_entry.py

# MuJoCo's optional standalone mjpython app is not used by Sparky. PyInstaller
# relocates its nested .app as circular links; remove only that optional launcher.
"$MAC_VENV/bin/python" scripts/prune_mjpython.py dist/Sparky.app
"$MAC_VENV/bin/python" scripts/mac_plist.py dist/Sparky.app

echo "Zipping for release (this zip is also the Mac over-the-air full update)..."
rm -f dist/Sparky-macOS.zip
ditto --norsrc --noextattr --noqtn -c -k --keepParent dist/Sparky.app dist/Sparky-macOS.zip

echo "Building the drag-to-Applications installer..."
"$BUILD_PY" scripts/make_dmg.py

echo "Done:"
du -sh dist/Sparky.app dist/Sparky-macOS.zip dist/Sparky-Installer.dmg
