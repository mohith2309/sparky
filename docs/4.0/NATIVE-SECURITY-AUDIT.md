# Security Review: Sparky native app

Completed 2026-11-01 by Claude (Opus 5.5), picking up the native audit that Codex Security started before its workers reached their usage limit. The canonical scan had reached discovery after preflight and remains incomplete. This is a separate manual review (threat model, per-surface review, proof-of-concept validation, fixes, recheck). It does not prove there are no other bugs.

Codex handoff verification, 2026-11-01: inspected the patch and independently reran `tests/test_native_security.py` (32 checks) and `tests/test_update.py` (54 checks), each in its own process with `.maker-venv` and offscreen Qt. Both exited successfully after allowing the local sockets needed by the tests; the restricted sandbox prevented those socket checks. `git diff --check` also passed. This verification did not repeat the two-account Docker attacks or the full suite and does not complete the canonical scan. No release was made.

## Scope

- Target: `~/my projects/sparky`, HEAD `dc070df` plus the uncommitted 4.0 working tree as of 2026-11-01.
- Surfaces covered: updates (OTA packs and full updates), extensions (Sparky packs and VS Code themes/snippets), project imports, code execution, cloud access, the AI helper, Arduino tooling, and the single-window launcher.
- Read in full: `sparky_boot.py`, `sparky/paths.py`, everything in `sparky/update/`, `ide/extension_manager.py`, `ide/vscode.py`, the Extensions panel in `ide/panels.py`, `ide/projects.py`, `ide/preferences_io.py`, `ide/process_runner.py`, `ide/languages.py`, `ide/export.py`, `ide/classroom.py`, `ide/assignment_ui.py`, `ide/single.py`, `ide/feeds.py`, `ide/crash.py`, `maker/cloud.py`, `maker/project.py`, and `arduino/download.py`.
- Read in part: the file-open, run, theme and startup paths in `ide/app.py`; the provider, rendering and insert code in `ide/ai.py`; `arduino/cli.py`; the expression parser and evaluator in `maker/code.py`; and the statements in `lang/interpreter.py` that touch files.
- Covered only by searching for risky calls (subprocess, eval/exec, file writes, temp folders, URL openers, rich-text labels): the remaining UI and computation modules, such as the editor, stage, learn panels and the Maker viewport, rover, geometry and robotics code. These were not read line by line.
- Excluded: third-party wheels (PyQt6, the anthropic SDK, certifi), arduino-cli internals except for behaviour observed directly, the web studio and backend (they have their own audits), release scripts (only scanned for secrets and signing-key handling), and live deployments.

### Scan Summary

| Field | Value |
| --- | --- |
| Outcome | completed, findings fixed and rechecked locally |
| Reportable findings | 4 |
| Severity mix | 1 high, 1 medium, 2 low |
| Confidence | all high (each one reproduced) |
| Validation | proof-of-concept runs on macOS, a two-account Linux run in Docker (debian:12 arm64), and arduino-cli 1.5.1 behaviour |
| Regression tests | `tests/test_native_security.py`: 33 checks (32 at first fix, +Windows handshake and restart fallback) |

## Threat Model

Sparky is a PyQt6 desktop IDE for kids. It runs Sparky, Python, JavaScript and C programs, builds Arduino sketches, installs VS Code color themes and snippets, loads Python "Sparky packs" from `~/Sparky/extensions`, updates itself with signed code packs, and (in 4.0) syncs Maker projects with a cloud account.

### Assets

- The kid's files: `~/Sparky` (Projects, gallery, extensions) and everything else the account can reach.
- Code that runs at startup: the `~/Sparky/extensions/*.py` packs, plus the update packs in `<data>/updates/packs`.
- The release signing key (`../sparky-release-signing`, outside the repo) and the trusted public key in `sparky/update/keys.py`.
- The AI provider key in Sparky's settings, and the cloud bearer token (held in memory only).
- Firmware on the kid's Arduino, including robots.

### Trust Boundaries

- **`.vsix` file author → theme installer.** The installer promises it reads only themes and snippets and never runs extension code.
- **Bundle, assignment, settings and `.sparkmaker` authors → importers.** These are bounded, schema-checked JSON and ZIP files.
- **Release signer → updater.** Ed25519 signatures cover the manifests, and the signed SHA-256 hashes cover the packs and installers.
- **Open VSX API → search and download.**
- **Cloud origin → Maker client.** HTTPS is required (plain HTTP only on loopback), redirects are refused, and responses are size-limited.
- **Other accounts on the same computer → shared temp folders.** On Linux the temp folder is `/tmp`, which every account can write to.
- **Current working directory → Python's module search path when restarting.**

### Out of scope by design

- An attacker running as the same account. That account can already edit update packs, extensions and settings.
- Sparky packs (`extensions/*.py`) running as Python. This is documented, and Classroom mode can hide packs.
- The classroom PIN, which the app itself describes as a local lock, not an operating-system security boundary.

## Findings

| # | Finding | Severity | Confidence | CWE | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | [A crafted `.vsix` theme escapes the themes folder: it can delete folders and plant code that runs on the next start](#finding-1) | high | high | CWE-22 | fixed |
| 2 | [Unsaved programs, C builds and Arduino sketches run from predictable folders in the shared temp folder (Linux)](#finding-2) | medium | high | CWE-379 | fixed |
| 3 | [Another account can claim the single-window socket name, so Sparky quits at launch and leaks file paths (Linux)](#finding-3) | low | high | CWE-283 | fixed (all platforms; Windows not run) |
| 4 | [Restarting after an update runs `python -m sparky_boot`, which loads files from the current folder (Linux)](#finding-4) | low | high | CWE-427 | fixed |

Line numbers in "Affected lines" refer to the source before the fix.

<a id="finding-1"></a>

### [1] A crafted `.vsix` theme escapes the themes folder

| Field | Value |
| --- | --- |
| Severity | high |
| Affected lines | `sparky/ide/vscode.py:86-110,144` (install), `:174-185,233,314` (loading), `sparky/ide/panels.py:421-429` (the VSIX… button), `sparky/ide/extension_manager.py:89-116` with `ide/app.py:169-172` (packs run at every start) |
| Shipped in | every build since Sparky 1.1, commit `8229763`, so the released 2.0 and 3.0 builds |

**What happens.** `install_vsix` built the install folder from `publisher` and `name` in the `.vsix` file's own `package.json`, with no validation:

```python
ext_id = f"{publisher}.{name}".lower()
target = VSCODE_DIR / ext_id
if target.exists():
    shutil.rmtree(target)
```

- A publisher of `""` and a name of `"./../homework"` gives `ext_id = "../../homework"`. That resolves to a folder next to `~/Sparky`, which is then deleted and refilled. A name that resolves to `"../.."` is the home folder itself.
- A name of `"./extensions"` resolves to `~/Sparky/extensions`. That folder is wiped and replaced with a `.py` file listed as a "theme". `ExtensionManager.discover()` then runs it on the next launch.
- Theme `include` and `tokenColors` references, and stored theme or snippet paths, could also read files outside the extension folder.

**Preconditions.** The kid has to install the crafted file with Extensions → VSIX…. `~/Sparky/vscode-extensions` must already exist. It does after any earlier theme install, and the first failed attempt creates it, so a simple retry is enough. Marketplace installs probably pass through Open VSX's own name checks, but Sparky should not depend on them.

**Validation.** `poc_vsix.py`, run with `SPARKY_USER_DIR` pointing into a throwaway sandbox:

- `homework/essay.txt` outside `~/Sparky` was deleted.
- The kid's own extension was wiped.
- The planted `cool.py` ran when `ExtensionManager().discover()` was called, which is what happens at startup.

**Fix.**

- `publisher` and `name` must match the marketplace character set (letters, digits and `- _ + $ ~`, with no dots or slashes). That makes `ext_id` always a single folder directly inside `VSCODE_DIR`, and a containment check and symlink check run before anything is deleted.
- Every copied, included and loaded file goes through `_inside()`, which normalises the path and checks the resolved result.
- `installed()` only trusts a summary whose `id` matches its own folder name.
- Broken or unsafe themes fall back to Sparky's own theme instead of crashing.
- Marketplace downloads must use HTTPS.

<a id="finding-2"></a>

### [2] Unsaved programs, C builds and Arduino sketches run from shared temp folders

| Field | Value |
| --- | --- |
| Severity | medium |
| Affected lines | `sparky/ide/app.py:2026-2030` with `:2044` (unsaved tabs: written to `<temp>/sparky-scratch` and run with that folder as the working directory), `sparky/ide/languages.py:231-238` (C/C++ binaries in `<temp>/sparky-c`), `sparky/ide/arduino_panel.py:37,395-397` with `sparky/arduino/cli.py:309-316` (sketches in `<temp>/sparky-arduino`, created with `exist_ok=True`), `sparky/ide/app.py:108-112` (icon SVGs in `<temp>`) |
| Platforms | Linux, where the temp folder is `/tmp` (mode 1777). macOS and Windows give each account its own temp folder, so they were not exposed. |

**What happens.** Another account on the same computer can create these folders before Sparky does, and `mkdir(exist_ok=True)` accepts a folder owned by someone else. From there:

- **Python module hijack, no timing race needed.** Python puts the script's own folder first on its module search path. When the kid runs an unsaved Python tab, any planted module there (`random.py`, `turtle.py`, …) runs with the kid's permissions. Code from "Show as Python" imports `turtle`, so this is the common path.
- **Firmware tampering.** Every source file in a sketch folder gets compiled. A planted `.cpp` ends up in the firmware sent to the kid's board.
- **Board package fetch.** With exactly Sparky's flags (`compile --fqbn <board> <folder>`), arduino-cli 1.5.1 read a planted `sketch.yaml` `default_profile` and tried to download that profile's platform index from the URL in the file. Board packages include build steps that run on the computer, so this probably leads to running code on the computer too. That last step was not tested end to end.
- **C binaries** can be swapped in the short gap between compiling and running them.

**Validation.**

- `poc_shared_tmp.py` drove the real `MainWindow.run_process`. A `turtle.py` planted in the scratch folder ran.
- The same script showed a planted `extra.cpp` in the real sketch scratch folder being compiled by the installed arduino-cli (it failed with the planted `#error`).
- The `sketch.yaml` index fetch was observed against an unreachable local URL, in a fresh sandboxed arduino-cli config.
- Docker (python:3.10-slim) with two real accounts: a `turtle.py` planted by `attacker` ran as `kid`.

**Fix.**

- New `paths.scratch_dir()` returns a folder inside Sparky's own app-data folder (`~/.local/state/sparky/scratch/...` on Linux), created with mode 0700. Unsaved programs, C builds, Arduino sketches and icon files all use it.
- On Linux, arduino-cli builds started by Sparky get a private `TMPDIR`, so its own build cache is also private.
- The icon paths in the stylesheet are now quoted, because the macOS data folder path contains a space.

<a id="finding-3"></a>

### [3] Another account can claim the single-window socket name

| Field | Value |
| --- | --- |
| Severity | low |
| Affected lines | `sparky/ide/single.py:12-17` (bare name `sparky-ide-<user>`, which becomes `/tmp/sparky-ide-<user>` on Linux), `:47-57` (the client trusts whoever is listening) |

**What happens.** Another account listens on `/tmp/sparky-ide-<kid>` first. Every time the kid starts Sparky, it connects, sends the paths of the files it was asked to open, and quits, thinking another window has them. Sparky can never start for that kid, and the attacker sees file paths.

**Validation.** `poc_socket.py`: with a squatter on the name, `hand_over_or_listen` gave its paths to the squatter and returned `None`, which makes `main()` exit.

**Fix.**

- On Linux and other non-macOS Unix systems, the socket lives in `$XDG_RUNTIME_DIR` when this account owns it, and otherwise in Sparky's data folder.
- The server uses `UserAccessOption`, so its socket is mode 0700.
- A two-account Docker run confirmed the squatter received nothing and Sparky kept running.
- **Windows (follow-up, 2026-11-01):** named pipes share one machine-wide namespace, so the name itself can't be made private. Both sides now run a mutual HMAC handshake using a per-account 32-byte key in Sparky's data folder (`single-window.key`, mode 0600). File paths are only sent after the server proves it knows the key, and the server only accepts paths from a client that proves it too. A squatter therefore gets no paths, and Sparky starts its own window. A test with a real squatter process that sends a fake proof confirms this. It was run on macOS only, not on Windows.

<a id="finding-4"></a>

### [4] Restarting after an update loads files from the current folder

| Field | Value |
| --- | --- |
| Severity | low |
| Affected lines | `sparky/update/service.py:206-212` (`relaunch_command`), used by `restart()` at `:214-221` |

**What happens.** The Linux launcher deliberately runs `app/sparky_boot.py` by its path ("so a 'sparky' folder in the current directory can't shadow the app"). But "Restart to update" ran `python -m sparky_boot`, which puts the current folder first on Python's module search path. If the kid started Sparky from a folder containing `sparky_boot.py`, `json.py`, `hashlib.py` or similar, that code ran after the update. This includes the kid's own practice scripts with stdlib names.

**Validation.** `poc_relaunch.py`: in a folder with a planted `json.py`, the launcher's form printed Sparky's normal output, and the relaunch form ran the planted file instead.

**Fix.** The restart runs the loaded boot file by its absolute path, the same way the launcher does. If no boot file is loaded, the fallback runs `python -c` and removes the current-folder entry before importing anything. Regression tests confirm a planted `json.py`, `runpy.py` and `sparky_boot.py` all stay inert on both paths.

## Hardening (not findings)

- **Maker expressions.** `maker/code.py`'s parser now turns `RecursionError`, `MemoryError` and `ValueError` from Python's parser into the usual friendly `ProjectError`. Before, an imported `.sparkmaker` with a deeply nested expression (for example 100,000 minus signs) escaped the Maker's error handling and opened the crash dialog when its code ran or a course checked it.
- **Extensions panel.** Installing a `.vsix` file now reports disk errors in the panel instead of opening the crash dialog.

## Reviewed Surfaces

| Surface | Outcome | Notes |
| --- | --- | --- |
| OTA signatures and packs | finding 4 only | Ed25519 verification follows RFC 8032 and rejects non-canonical points and scalars. The manifest is bound to its product and channel, versions are validated, `choose()` refuses downgrades, and download size and SHA-256 come from the signed manifest. Zip members are checked, helper scripts go in folders made with `mkdtemp`, and the macOS script quotes its paths. The boot loader's `pack-files.json` check catches damage, not tampering, which is fine because only the same account can write there. Manifests have no expiry, so a frozen mirror can delay updates but cannot downgrade. |
| Signed feeds | no issue | The same key signs them, with the channel set to `feed-<kind>`. Size, item count and length are bounded, links must be HTTPS, and featured projects are bounded Sparky source. |
| Sparky packs | by design | Python packs run with full rights (documented). Classroom mode hides them, and featured packs only switch on packs that ship with Sparky. |
| VS Code themes and snippets | finding 1 | Fixed as described above. |
| Project bundles (`.sparky`) | no issue | Rejects `..`, `.`, dot-names, absolute paths, backslashes and colons, symlinks, duplicate names regardless of case, file/folder clashes, and unknown file types. Declared sizes cap decompression. Imports go only into `Projects/<safe name>`. |
| Assignments, hand-ins and the settings file | no issue | Typed, bounded, finite JSON. Settings import uses an allowlist that excludes run commands, interpreter paths and AI keys. |
| `.sparkmaker` and the cloud | hardening only | The schema validates IDs, colours, numbers and references. The cloud client requires HTTPS (except loopback), refuses redirects, limits response size, checks the JSON content type and keeps the token in memory. |
| Code execution | finding 2 | The Sparky language has no network or shell. `use` and `backdrop` only read local files, and sound names are allowlisted before they reach paths. The Maker language uses an AST allowlist and never calls `eval`. Arduino strings are escaped. Programs run as argument lists, and the C path uses `shlex` quoting. Make-an-App sanitises names. Running a `.py` file the kid opened is intended behaviour. |
| AI helper | no issue (note) | The reply is HTML-escaped, the "Insert" button shows a preview and asks first, and there is no auto-run. The key is stored in plain text in Sparky's settings, which only the same account can read, and it is left out of the settings export. |
| URL and rich-text sinks | no issue | External links come from signed HTTPS feeds or static text, and `file://` opens only files the kid chose. |
| arduino-cli download | no issue | Size and SHA-256 are pinned, and only the executable is extracted. |
| Secrets | no issue | No keys or tokens in tracked or new files. The signing key sits outside the repo with mode 0600 in a 0700 folder, but it is an unencrypted PEM file. |

## Verification

- `QT_QPA_PLATFORM=offscreen .venv/bin/python tests/test_native_security.py`: 32 checks pass. They cover finding 1 (including older installed themes), the real `run_process` and Arduino build paths for finding 2, the Linux socket naming, 0700 socket permissions and real hand-over for finding 3, the restart command and its planted `json.py` for finding 4, and the Maker parser hardening.
- The original proof-of-concept scripts were rerun on the fixed code: the crafted `.vsix` is refused before anything is touched, and the restart command leaves the planted `json.py` alone.
- Two-account Docker run (debian:12 arm64, fixed source, PyQt6 from the Linux release build):
  - The squatter on `/tmp/sparky-ide-kid` received nothing, and Sparky kept running with its socket at `~/.local/state/sparky/`.
  - The unsaved program ran from `~/.local/state/sparky/scratch/programs` (`drwx------ kid`), and the planted `/tmp/sparky-scratch/random.py` never ran.
- The tab-bar close icons still render, with no stylesheet warnings, now that their paths are quoted.
- See `PROGRESS.md` for the full regression runs.

## Open Questions And Follow Up

- **Ship the fixes.** The released 3.0 builds (and 2.0) still contain finding 1. A signed 3.0.x pack with only these fixes would protect existing installs over the air. Nothing has been built or published.
- **Windows pipe-name squatting** (finding 3) is now blocked by the key handshake. It has not been run on Windows.
- **Arduino IDE itself** still uses the shared `/tmp/arduino` build cache on Linux. Only the builds Sparky starts are covered.
- **Untested on Linux:** the arduino-cli `TMPDIR` change was not run on Linux with a real arduino-cli. It is a two-line environment setting.
- **Signing key.** Consider a passphrase or a hardware-backed key. It is the trust root for every OTA install.
- **Codex Security run.** If you want the canonical Codex Security artifact for the native app, rerun its scan when usage allows. The interrupted run left an empty folder at `~/.codex/state/plugins/codex-security/scans/sparky/dc070df…_p7adg94f`.

## Follow-up: new input paths in the redesign (2026-11-07, Claude, by hand)

Not a scan. New untrusted inputs were reviewed by hand:

- STL and STEP import (`importer.py`): file size and triangle limits are checked before use, numbers must be finite and in range, and STEP goes through a private temporary file. OpenCascade's own STEP parser is native code and was not audited. Stored meshes and STEP data are validated on load.
- Build sheet: every project value is escaped, the preview does not follow links, and a test covers a script-tag project name.
- Ask Spark: sends a project summary and at most 2000 characters of code, only when a model is set up, and respects offline and classroom settings.
- `recent.json` holds local paths only; opening one uses the normal validated loader.

## Codex review, 2026-11-06

Codex (GPT-6.1 Sol) reviewed the native app by hand in one pass. The canonical Codex Security workflow did not complete: its launcher refused the artifact folder, and coverage outside the six priority modules is partial. Report: `build/security-4.0/report.md` (not committed). Two low findings, both fixed with checks in `tests/test_native_security.py`: a small project could demand huge meshes in basic geometry mode (now a point budget), and a small .vsix could inflate its manifest in memory (now a bounded read).
