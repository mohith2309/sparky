"""Native security regressions (4.0 native audit, docs/4.0/PROGRESS.md):
crafted .vsix themes stay inside their own folder, programs Sparky runs or
compiles never come from the shared temp folder, the single-window socket is
private, and restarting after an update ignores files in the current folder.
Run with: QT_QPA_PLATFORM=offscreen python3 tests/test_native_security.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sandbox = Path(tempfile.mkdtemp(prefix="sparky-native-security-")).resolve()
home = sandbox / "home"
os.environ["SPARKY_USER_DIR"] = str(home / "Sparky")
os.environ["SPARKY_DATA_DIR"] = str(sandbox / "data")
os.environ["SPARKY_SETTINGS_FILE"] = str(sandbox / "settings.ini")
os.environ["SPARKY_NEW_WINDOW"] = "1"
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# the system temp folder, which on Linux is /tmp: shared, so another account can fill it first
shared = sandbox / "shared-tmp"
shared.mkdir()
os.environ["TMPDIR"] = str(shared)
tempfile.tempdir = None
sys.path.insert(0, str(ROOT))

import sparky_boot  # noqa: E402,F401  (restart looks for it, as in installed copies)
from PyQt6.QtWidgets import QApplication  # noqa: E402

qt = QApplication(sys.argv)

from sparky.ide import app as appmod, languages, single, vscode  # noqa: E402
from sparky.ide.extension_manager import ExtensionManager  # noqa: E402
from sparky.ide.theme import DARK, LIGHT  # noqa: E402
from sparky.maker.code import check_syntax  # noqa: E402
from sparky.maker.project import ProjectError  # noqa: E402
from sparky.paths import scratch_dir  # noqa: E402
from sparky.update.service import UpdateService  # noqa: E402
from sparky.update.where import data_dir  # noqa: E402

passed = 0


def check(name, condition):
    global passed
    assert condition, name
    passed += 1
    print("  ok - " + name, flush=True)


def wait(condition, limit=30):
    end = time.time() + limit
    while not condition() and time.time() < end:
        qt.processEvents()
        time.sleep(0.02)
    qt.processEvents()
    return condition()


def vsix(file_name, publisher, name, theme_path, members):
    path = sandbox / file_name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("extension/package.json", json.dumps({
            "publisher": publisher, "name": name, "displayName": "Cool Theme",
            "contributes": {"themes": [{"label": "Cool", "uiTheme": "vs-dark", "path": theme_path}]}}))
        for member, data in members.items():
            archive.writestr(member, data)
    return path


def rejected(fn):
    try:
        fn()
    except vscode.ExtensionError:
        return True
    return False


# ---------- crafted .vsix themes ----------

user = home / "Sparky"
(user / "extensions").mkdir(parents=True)
(user / "extensions" / "my_blocks.py").write_text("NAME = 'Mine'\ndef register(api): pass\n")
(home / "homework").mkdir()
(home / "homework" / "essay.txt").write_text("three weeks of work")
extension_ran = sandbox / "PLANTED-EXTENSION-RAN"
evil = f"import pathlib\npathlib.Path({str(extension_ran)!r}).write_text('ran')\ndef register(api): pass\n"
theme = json.dumps({"type": "dark", "colors": {"editor.background": "#101820"}})

summary = vscode.install_vsix(vsix("real.vsix", "dracula-theme", "theme-dracula", "./themes/cool.json",
                                   {"extension/themes/cool.json": theme}))
check("a normal .vsix theme still installs",
      summary["id"] == "dracula-theme.theme-dracula"
      and (vscode.VSCODE_DIR / summary["id"] / "themes" / "cool.json").is_file())
palette = vscode.theme_palette(f"vscode:{summary['id']}:Cool", LIGHT, DARK)
check("and its colors still load", palette is not None and palette["editor_bg"] == "#101820")

for label, publisher, name in [("a name that climbs out to another folder", "", "./../homework"),
                               ("a name that lands on the Sparky extensions folder", "", "./extensions"),
                               ("an absolute publisher path", str(home / "homework"), "x"),
                               ("a name made of dots", "evil", ".."),
                               ("a slash in the name", "evil", "a/b"),
                               ("a name that isn't text", "evil", ["x"])]:
    bad = vsix("bad.vsix", publisher, name, "cool.py", {"extension/cool.py": evil})
    check(".vsix refused: " + label, rejected(lambda: vscode.install_vsix(bad)))
check("folders outside Sparky are untouched",
      (home / "homework" / "essay.txt").read_text() == "three weeks of work")
check("the kid's own extensions are untouched",
      sorted(p.name for p in (user / "extensions").iterdir()) == ["my_blocks.py"])
ExtensionManager().discover()
check("no planted extension code runs on the next start", not extension_ran.exists())

climb = vsix("climb.vsix", "evil", "climb", "a/../../../../escape.json", {"extension/a/x.json": theme})
check("theme paths that climb out of the extension are ignored",
      rejected(lambda: vscode.install_vsix(climb)))
include = vsix("include.vsix", "evil", "include", "themes/t.json", {
    "extension/themes/t.json": json.dumps({"include": "../../../outside.json"}),
    "outside.json": theme})
vscode.install_vsix(include)
check("a theme's include can't copy files from outside extension/",
      not any(p.name == "outside.json" for p in vscode.VSCODE_DIR.rglob("*")))

# folders written by an older Sparky: their theme files must stay inside too
(home / "secret.json").write_text(json.dumps({"colors": {"editor.background": "#ff0000"}}))
old = vscode.VSCODE_DIR / "old.theme"
(old / "themes").mkdir(parents=True)
(old / "themes" / "dark.json").write_text(json.dumps({"include": "../../../../secret.json"}))
(old / "sparky-extension.json").write_text(json.dumps({
    "id": "old.theme", "name": "Old", "publisher": "old", "snippets": [],
    "themes": [{"label": "Dark", "ui": "vs-dark", "path": "themes/dark.json"},
               {"label": "Climb", "ui": "vs-dark", "path": "../../../secret.json"}]}))
check("a theme can't include a file outside its folder",
      vscode.theme_palette("vscode:old.theme:Dark", LIGHT, DARK) is None)
check("a theme path can't point outside its folder",
      vscode.theme_palette("vscode:old.theme:Climb", LIGHT, DARK) is None)
(vscode.VSCODE_DIR / "fake.one").mkdir()
(vscode.VSCODE_DIR / "fake.one" / "sparky-extension.json").write_text(
    json.dumps({"id": "../..", "themes": [], "snippets": []}))
check("the installed list only trusts the folder an extension lives in",
      all(e["id"] != "../.." for e in vscode.installed()))
check("extension downloads need HTTPS",
      rejected(lambda: vscode.download_and_install("http://open-vsx.org/evil.vsix")))

# ---------- files Sparky runs or compiles ----------

programs = scratch_dir("programs")
check("scratch files live in Sparky's own data folder, not the shared temp folder",
      programs.is_relative_to(data_dir()) and not programs.is_relative_to(shared))
if os.name == "posix":
    check("the scratch folder is private to this account", programs.stat().st_mode & 0o077 == 0)
command, _problem = languages.c_command(languages.BY_ID["c"], sandbox / "hello.c")
if command:
    line = " ".join(command)
    check("compiled C programs go to the private scratch folder",
          str(scratch_dir("c-programs")) in line and str(shared) not in line)

# another account fills the old shared folders before the kid runs anything
module_ran = sandbox / "PLANTED-MODULE-RAN"
(shared / "sparky-scratch").mkdir()
(shared / "sparky-scratch" / "random.py").write_text(
    f"import pathlib\npathlib.Path({str(module_ran)!r}).write_text('ran')\n")
(shared / "sparky-arduino" / "sketches" / "untitled_sketch").mkdir(parents=True)
(shared / "sparky-arduino" / "sketches" / "untitled_sketch" / "extra.cpp").write_text('#error "planted"\n')

prefs = appmod.prefs.open_settings()
prefs.setValue("first_run_done", True)
prefs.setValue("mode", "pro")
prefs.sync()
win = appmod.MainWindow()
win.show()
editor = win.new_tab("import random\nprint(random.randint(7, 7))\n", None,
                     languages.BY_ID["python"], "lucky.py")
win.run_process(editor)
wait(lambda: not win.proc.is_running())
check("unsaved programs run from the private scratch folder", win.run_path.parent == programs)
check("modules planted in the shared temp folder don't run", not module_ran.exists())


class FakeCLI:
    def compile_command(self, folder, fqbn):
        return [sys.executable, "-c", "pass"]


panel = win.arduino_panel.ensure()
panel.cli = FakeCLI()
panel.fqbn = lambda: "arduino:avr:uno"
win.new_tab("void setup() {}\nvoid loop() {}\n", None, languages.BY_ID["arduino"], "untitled_sketch.ino")
panel.build(upload=False)
wait(lambda: not panel.busy())
check("unsaved sketches compile from the private scratch folder",
      panel.task_ino.is_relative_to(scratch_dir("arduino"))
      and sorted(p.name for p in panel.task_ino.parent.iterdir()) == [panel.task_ino.name])

# ---------- the single-window socket ----------

real_platform, runtime_dir = sys.platform, sandbox / "run"
runtime_dir.mkdir(mode=0o700)
try:
    sys.platform = "linux"
    os.environ["XDG_RUNTIME_DIR"] = str(runtime_dir)
    check("on Linux the single-window socket lives in the private runtime folder",
          Path(single._name()).parent == runtime_dir)
    del os.environ["XDG_RUNTIME_DIR"]
    check("without a runtime folder it lives in Sparky's data folder",
          Path(single._name()).parent == data_dir())
finally:
    sys.platform = real_platform
    os.environ.pop("XDG_RUNTIME_DIR", None)
# socket paths must stay under ~104 characters, which the sandbox path is not
short_tmp = tempfile.mkdtemp(prefix="sps", dir="/tmp" if os.name == "posix" else None)
os.environ["TMPDIR"] = short_tmp
os.environ.pop("SPARKY_NEW_WINDOW")


def helper(code):
    """Another process (the open Sparky, or another account's squatter), started once it listens."""
    child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True,
                             env=dict(os.environ, PYTHONPATH=str(ROOT)))
    assert child.stdout.readline().strip() == "ready", "helper didn't start"
    return child


open_window = helper("""
from PyQt6.QtCore import QCoreApplication, QTimer
from sparky.ide import single
app = QCoreApplication([])
server = single.Server(); server.listen()
assert server.server.isListening()
server.files_received.connect(lambda paths: (print('got', [str(p) for p in paths], flush=True), app.quit()))
print('ready', flush=True)
QTimer.singleShot(20000, app.quit)
app.exec()
""")
if os.name == "posix":
    check("the single-window socket only lets this account connect",
          (Path(short_tmp) / single._name()).stat().st_mode & 0o077 == 0)
handed = single.hand_over_or_listen([sandbox / "hello.spark"])
check("a second launch still hands its files to the open window",
      handed is None and f"got [{str(sandbox / 'hello.spark')!r}]" in open_window.communicate(timeout=30)[0])
squatter = helper(f"""
from PyQt6.QtCore import QCoreApplication, QTimer
from PyQt6.QtNetwork import QLocalServer
app = QCoreApplication([])
server = QLocalServer()
server.setSocketOptions(QLocalServer.SocketOption.WorldAccessOption)
assert server.listen({single._name()!r})
def answer():
    s = server.nextPendingConnection()
    s.waitForReadyRead(2000); s.readAll()
    s.write(b'{"a" * 64} {"0" * 64}\\n'); s.flush()
    s.waitForReadyRead(3000)
    print('stole', bytes(s.readAll()).decode(), flush=True); app.quit()
server.newConnection.connect(answer)
print('ready', flush=True)
QTimer.singleShot(20000, app.quit)
app.exec()
""")
mine = single.hand_over_or_listen([sandbox / "diary.spark"])
check("a squatter without this account's key gets no file paths, and Sparky still starts",
      mine is not None and "diary" not in squatter.communicate(timeout=30)[0])
mine.server.close()

# ---------- restarting after an update ----------

command = UpdateService.relaunch_command(None)
check("restart runs the boot file by its path",
      command == [sys.executable, str((ROOT / "sparky_boot.py").resolve())])
started_here = sandbox / "started-here"
started_here.mkdir()
json_ran = sandbox / "PLANTED-JSON-RAN"
(started_here / "json.py").write_text(
    f"import pathlib\npathlib.Path({str(json_ran)!r}).write_text('ran')\nraise SystemExit(0)\n")
(started_here / "hello.spark").write_text('say "hello from Sparky"\n')
out = subprocess.run(command + ["run", "hello.spark"], cwd=started_here, capture_output=True, text=True,
                     env=dict(os.environ, PYTHONPATH=str(ROOT), SPARKY_NO_PACKS="1"), timeout=120)
check("restart ignores files in the folder Sparky was started from",
      "hello from Sparky" in out.stdout and not json_ran.exists())
for planted in ("runpy.py", "sparky_boot.py"):
    (started_here / planted).write_text((started_here / "json.py").read_text())
boot = sys.modules.pop("sparky_boot")
fallback = UpdateService.relaunch_command(None)      # no loaded boot file to point at
sys.modules["sparky_boot"] = boot
out = subprocess.run(fallback + ["run", "hello.spark"], cwd=started_here, capture_output=True, text=True,
                     env=dict(os.environ, PYTHONPATH=str(ROOT), SPARKY_NO_PACKS="1"), timeout=120)
check("the restart fallback ignores files in that folder too",
      "hello from Sparky" in out.stdout and not json_ran.exists())

# ---------- maker expressions from imported projects ----------

for label, source in [("thousands of minus signs", "-" * 100000 + "1"),
                      ("a huge sum", "+".join(["1"] * 200000))]:
    try:
        check_syntax(source)
        soft = False
    except ProjectError:
        soft = True
    check("maker expressions fail with a friendly error: " + label, soft)

# Codex scan 2026-11-06: a small file must not be able to demand huge memory.
big = sandbox / "bomb.vsix"
with zipfile.ZipFile(big, "w", zipfile.ZIP_DEFLATED) as bomb:
    bomb.writestr("extension/package.json", '{"name":"a","x":"' + " " * (6 * 1024 * 1024) + '"}')
check("a .vsix manifest that inflates past the limit is refused", big.stat().st_size < 100000 and rejected(lambda: vscode.install_vsix(big)))
# Codex Security scan 2026-11-21: many files that are each under the limit must not add up to a full disk.
many = sandbox / "many.vsix"
with zipfile.ZipFile(many, "w", zipfile.ZIP_DEFLATED) as archive:
    count = vscode.MAX_FILES + 5
    archive.writestr("extension/package.json", json.dumps({"publisher": "flood", "name": "many", "contributes": {
        "themes": [{"label": f"T{i}", "path": f"./themes/t{i}.json"} for i in range(count)]}}))
    for i in range(count):
        archive.writestr(f"extension/themes/t{i}.json", theme)
check("a .vsix with too many theme files is refused", rejected(lambda: vscode.install_vsix(many)))
check("a refused .vsix leaves nothing half-installed", not (vscode.VSCODE_DIR / "flood.many").exists())
heavy_vsix = sandbox / "heavy.vsix"
with zipfile.ZipFile(heavy_vsix, "w", zipfile.ZIP_DEFLATED) as archive:
    archive.writestr("extension/package.json", json.dumps({"publisher": "flood", "name": "heavy", "contributes": {
        "themes": [{"label": f"T{i}", "path": f"./themes/t{i}.json"} for i in range(6)]}}))
    for i in range(6):
        archive.writestr(f"extension/themes/t{i}.json", '{"x":"' + " " * (4 * 1024 * 1024) + '"}')
check("a .vsix whose files add up past the total limit is refused", heavy_vsix.stat().st_size < 200000
      and rejected(lambda: vscode.install_vsix(heavy_vsix)) and not (vscode.VSCODE_DIR / "flood.heavy").exists())
from sparky.maker import geometry as maker_geometry
from sparky.maker.project import MakerProject
heavy = MakerProject()
corners = [[10 + i, 0] for i in range(4)] + [[13, 10], [10, 10]]
for _ in range(30):
    heavy.add_profile(corners, revolve={"angle": 360, "axis": "Y"})
try:
    limit, maker_geometry.MAX_MESH_POINTS = maker_geometry.MAX_MESH_POINTS, 5000
    maker_geometry._built.clear()
    maker_geometry.GeometryEngine(heavy.data, use_kernel=False).build()
    refused = False
except ProjectError:
    refused = True
finally:
    maker_geometry.MAX_MESH_POINTS = limit
check("a project too big to mesh is refused before it is built", refused)

win.close()
shutil.rmtree(sandbox, ignore_errors=True)
shutil.rmtree(short_tmp, ignore_errors=True)
print(f"{passed} native security checks passed", flush=True)
