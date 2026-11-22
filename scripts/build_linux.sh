#!/bin/bash
# Builds portable Linux packages of Sparky on macOS or Linux:
#   build/linux/Sparky-Linux-x86_64.tar.gz    (most PCs and laptops)
#   build/linux/Sparky-Linux-arm64.tar.gz     (Raspberry Pi 4/5 with 64-bit OS)
#
# Each package bundles Qt (PyQt6 wheels, unpacked) and uses the Python 3.10+
# that Linux desktops already have. Unpack and run ./sparky, or run
# ./install.sh to add Sparky to the app menu (no sudo needed).
#
#   BUILD_PY=/path/to/python-with-pip ./scripts/build_linux.sh

set -euo pipefail
cd "$(dirname "$0")/.."
unset PIP_NO_CACHE_DIR  # cache downloads only in the driver-selected staging cache
BUILD_PY="${BUILD_PY:-$PWD/.buildvenv/bin/python}"
OUT=build/linux
if compgen -G "$OUT/Sparky-Linux-*.tar.gz" >/dev/null; then
  "$BUILD_PY" scripts/archive_build.py "$OUT"
fi
mkdir -p "$OUT"

# glibc floors: x86_64 engine wheels need glibc 2.31+ (Ubuntu 20.04+);
# arm64 stops at 2.36 so Raspberry Pi OS (Debian 12) works.
platforms() {
  case "$1" in
    x86_64) echo manylinux_2_31_x86_64 manylinux_2_28_x86_64 manylinux2014_x86_64 manylinux1_x86_64 ;;
    arm64)  echo manylinux_2_36_aarch64 manylinux_2_35_aarch64 manylinux_2_34_aarch64 \
                 manylinux_2_31_aarch64 manylinux_2_28_aarch64 manylinux2014_aarch64 ;;
  esac
}

build_arch() {
  local arch="$1" pkg="$OUT/Sparky"
  local wheels="$OUT/wheels-$arch"
  local plat=()
  for p in $(platforms "$arch"); do plat+=(--platform "$p"); done

  echo "== $arch: fetching Qt"
  mkdir -p "$wheels"
  "$BUILD_PY" -m pip download --quiet --only-binary=:all: "${plat[@]}" \
    --python-version 3.12 --implementation cp -d "$wheels" PyQt6
  for v in 3.10 3.11 3.13 3.14; do   # one sip build per Python version
    "$BUILD_PY" -m pip download --quiet --only-binary=:all: "${plat[@]}" \
      --python-version "$v" --implementation cp --no-deps -d "$wheels" PyQt6-sip
  done
  echo "== $arch: fetching the AI helper's Claude SDK"
  # its compiled parts differ per Python; pip resolves markers for the Python
  # running the build, so name backports older Pythons need (exceptiongroup)
  # Each Python gets its own resolved set in app/ai-runtime/<version> (see the launcher), never
  # the shared app/ folder: unpacked over one another, a newer helper for 3.11+ (httpx2 2.16)
  # replaced the 3.10 one, and app/ comes first on sys.path because the launcher runs a file there.
  for v in 3.10 3.11 3.12 3.13 3.14; do
    local aw="$OUT/ai-$arch/$v"
    rm -rf "$aw" && mkdir -p "$aw"
    "$BUILD_PY" -m pip download --quiet --only-binary=:all: "${plat[@]}" \
      --python-version "$v" --implementation cp -d "$aw" anthropic==1.13.0 certifi \
      exceptiongroup \
      || echo "   (no AI helper wheels for Python $v on $arch)"
  done

  echo "== $arch: assembling"
  rm -rf "$pkg"
  mkdir -p "$pkg/app"
  for w in "$wheels"/*.whl; do
    "$BUILD_PY" -m zipfile -e "$w" "$pkg/app/"
  done
  # Keep each interpreter's complete engine dependency graph isolated. Unpacking
  # all NumPy/SciPy wheels over one another silently mixes incompatible releases.
  local maker="$OUT/maker-$arch" pool="$OUT/maker-pool-$arch"
  mkdir -p "$pkg/app/maker-runtime"
  : > "$pkg/app/maker-runtime/availability.txt"
  for v in 3.10 3.11 3.12 3.13 3.14; do
    local vw="$maker/$v" target="$pkg/app/maker-runtime/$v"
    mkdir -p "$vw"
    echo "== $arch / Python $v: fetching CAD and physics"
    "$BUILD_PY" scripts/fetch_maker_wheels.py --arch "$arch" \
      --python-version "$v" "${plat[@]}" --dest "$vw" \
      --report "$pkg/app/maker-runtime/availability.txt"
    "$BUILD_PY" scripts/unpack_maker_wheels.py "$vw" "$target" "$pool"
    cp "$vw/engines.json" "$target/engines.json"
    "$BUILD_PY" -c 'from pathlib import Path; import sys; print("\n".join(p.name for p in sorted(Path(sys.argv[1]).glob("*.whl"))))' "$vw" > "$target/wheels.txt"
    rm -rf "$vw"
  done
  for v in 3.10 3.11 3.12 3.13 3.14; do
    for w in "$OUT/ai-$arch/$v"/*.whl; do
      [ -e "$w" ] || continue
      mkdir -p "$pkg/app/ai-runtime/$v"
      "$BUILD_PY" -m zipfile -e "$w" "$pkg/app/ai-runtime/$v/"
    done
  done
  cp -R sparky sparky_boot.py assets examples extensions GUIDE.md "$pkg/app/"
  find "$pkg/app/sparky" -name "__pycache__" -type d -prune -exec rm -rf {} +
  echo "Installed copy of Sparky (user files live in ~/Sparky)." > "$pkg/app/sparky-installed.txt"
  cp assets/logo_256.png "$pkg/sparky.png"

  cat > "$pkg/sparky" <<'RUN'
#!/bin/sh
# Starts Sparky. Works from wherever this folder lives.
HERE="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PY=""
for c in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ]; then
  echo "Sparky needs Python 3.10 or newer. Install it with your package manager (for example: sudo apt install python3)." >&2
  exit 1
fi
# prefer Wayland when the desktop uses it, fall back to X11
if [ -n "${WAYLAND_DISPLAY:-}" ] && [ -z "${QT_QPA_PLATFORM:-}" ]; then
  export QT_QPA_PLATFORM="wayland;xcb"
fi
ABI=$("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])')
export PYTHONPATH="$HERE/app/maker-runtime/$ABI:$HERE/app/ai-runtime/$ABI:$HERE/app${PYTHONPATH:+:$PYTHONPATH}"
# run the file itself, so a "sparky" folder in the current directory can't shadow the app
exec "$PY" "$HERE/app/sparky_boot.py" "$@"
RUN

  cat > "$pkg/install.sh" <<'INST'
#!/bin/sh
# Adds Sparky to your app menu and to the terminal as `sparky`. No sudo.
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/sparky"
mkdir -p "$DEST" "$HOME/.local/bin" "$HOME/.local/share/applications" \
         "$HOME/.local/share/icons/hicolor/256x256/apps"
if [ -d "$DEST/app" ]; then mv "$DEST/app" "$DEST/app-previous-$(date +%s)"; fi
cp -a "$SRC/app" "$SRC/sparky" "$SRC/sparky.png" "$SRC/uninstall.sh" "$DEST/"
chmod +x "$DEST/sparky" "$DEST/uninstall.sh"
ln -sf "$DEST/sparky" "$HOME/.local/bin/sparky"
cp "$SRC/sparky.png" "$HOME/.local/share/icons/hicolor/256x256/apps/sparky.png"
cat > "$HOME/.local/share/applications/sparky.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Sparky
Comment=A coding app for kids
Exec="$DEST/sparky" %f
Icon=sparky
Terminal=false
Categories=Education;Development;
MimeType=text/x-sparky;application/x-sparky-project;application/x-sparky-task;
DESK
mkdir -p "$HOME/.local/share/mime/packages"
cat > "$HOME/.local/share/mime/packages/sparky.xml" <<'MIME'
<?xml version="1.0" encoding="UTF-8"?>
<mime-info xmlns="http://www.freedesktop.org/standards/shared-mime-info">
<mime-type type="text/x-sparky"><comment>Sparky program</comment><sub-class-of type="text/plain"/><glob pattern="*.spark"/></mime-type>
<mime-type type="application/x-sparky-project"><comment>Sparky project</comment><sub-class-of type="application/zip"/><glob pattern="*.sparky"/></mime-type>
<mime-type type="application/x-sparky-task"><comment>Sparky assignment</comment><sub-class-of type="application/json"/><glob pattern="*.sparkytask"/></mime-type>
</mime-info>
MIME
command -v update-mime-database >/dev/null 2>&1 && update-mime-database "$HOME/.local/share/mime" >/dev/null 2>&1 || true
if command -v xdg-mime >/dev/null 2>&1; then
  xdg-mime default sparky.desktop text/x-sparky application/x-sparky-project application/x-sparky-task || true
fi
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
echo "Sparky is installed. Find it in your app menu, or type: sparky"
if command -v ldconfig >/dev/null 2>&1 && ! ldconfig -p 2>/dev/null | grep -q libxcb-cursor; then
  echo "Tip: if Sparky doesn't open on X11, run: sudo apt install libxcb-cursor0"
fi
INST

  cat > "$pkg/uninstall.sh" <<'UNINST'
#!/bin/sh
# Removes Sparky. Your programs in ~/Sparky are kept.
rm -rf "$HOME/.local/share/sparky"
rm -f "$HOME/.local/bin/sparky" "$HOME/.local/share/applications/sparky.desktop" \
      "$HOME/.local/share/icons/hicolor/256x256/apps/sparky.png" "$HOME/.local/share/mime/packages/sparky.xml"
command -v update-mime-database >/dev/null 2>&1 && update-mime-database "$HOME/.local/share/mime" >/dev/null 2>&1 || true
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
echo "Sparky was removed. Your programs in ~/Sparky are still there."
UNINST

  cat > "$pkg/README.txt" <<'TXT'
Sparky for Linux
================

Run it right away:     ./sparky
Add it to your menu:   ./install.sh     (no sudo; remove with ./uninstall.sh)

Needs Python 3.10 or newer, which most Linux desktops already have.
Linux desktop libraries (normally already installed):
  libgl1 libegl1 libxkbcommon0 libfontconfig1 libdbus-1-3 libglib2.0-0
  libxrender1 libsm6 libxt6
If Sparky doesn't open on an X11 desktop:  sudo apt install libxcb-cursor0

Your programs, gallery and extensions live in ~/Sparky.
Made by Mohith - https://mohith2309.web.app
TXT

  chmod +x "$pkg/sparky" "$pkg/install.sh" "$pkg/uninstall.sh"
  local name="Sparky-Linux-$arch.tar.gz"
  (cd "$OUT" && COPYFILE_DISABLE=1 tar --no-xattrs -czf "$name" Sparky)
  rm -rf "$pkg" "$pool"
  ls -lh "$OUT/$name"
}

build_arch x86_64
build_arch arm64
