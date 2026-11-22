# Sparky 4.0 current implementation evidence

This is an active implementation, not a completed release. Do not push alpha source or artifacts to the public native repository or Firebase public directory.

## Verified in the current worktree

**Committed and pushed 22 Nov:** sparky branch `4.0-maker` (public repo `mohith2309/sparky`, owner's yes; `main` unchanged) and mohith-sites `4.0-maker` (private repo).

### Midnight and small-window pass (2026-11-22, Claude)

Every page rendered in Midnight at 1024 x 768 (the plan asks for both themes and both sizes). Found and fixed:

1. Choosing Midnight was forgotten: a new build, First light or an example opened in Daylight again. The choice is now remembered (`maker/theme`); new projects and examples open in it, and a kid's own saved project keeps the look it was saved with. Showing a project does not count as choosing.
2. Undo right after opening an example took the example apart (its build steps were still in undo). Examples and new projects now start with nothing to undo (`MakerProject.fresh_start`).
3. Drop-down boxes had no arrow anywhere (the shared style hides Qt's own), so the arena picker and the hinge boxes looked like text fields. They now show a small arrow in the theme's colour, saved once in Sparky's private scratch folder.
4. At 1024 wide the Design hint lost its start ("...empty space to turn the view"). It now gets its own line above the coin and printer-bed switches when it does not fit beside them.
5. My parts showed a sideways scrollbar. Gone.
6. On Wire, "Teaching model. Check real wiring yourself." was squeezed into a four-line column. The status and its note now stack.

Tests: a Phase 1 test for the remembered look and the clean undo, a Phase 3 test for the arrows and the scrollbar. Full Maker suite 249 pass, security 38, update 56.

Walked by hand in the real window (Midnight, 1024 x 768, scratch settings and a scratch project folder) until the screen locked: Home, First light opening in the remembered Midnight, adding the Uno and the LED by hand, the arrows on the From and To boxes, and the stacked Wire note. Still to walk by hand: the rest of First light in Midnight, Tidy up, a size drag on a turned part, the dark arena. A second try on 22 Nov got the Uno, LED and Spark's safe parts added through accessibility, but the window was behind other windows, so Qt did not draw it and nothing could be checked by eye. This walk needs the window on screen: best done with Mohith watching.

The web had the same look bug: the choice was kept in the browser but new projects ignored it. New projects, guided builds, First light, course starters and examples now open in it; imported files and cloud copies keep their own. Checked in a browser. Also on the web: coming back to Test with the map open made Back to 3D flash a tiny 3D view for a frame; it is now sized at once. Web: 91 tests, both browser harnesses pass.

All six test packages were rebuilt with these fixes on 22 Nov (`build_test.sh`, cached downloads). Full `verify_release.sh` passes again (Claude AI on Mac, both Linux systems and Windows; 10 of 10 Mac update steps; checksums match; Wine installer registration still UNVERIFIED), and the Linux matrix passes 10 of 10.

### Web parity checked, Mac test app rebuilt (2026-11-21, Claude)

- Web studio (a Codex gpt-6-luna job ported it; Claude reviewed, fixed and ran the browser checks): First light (same 8 steps as desktop), Play and Stop with a live board, Build day with the wire list, Save this pose, the LED "off until your code" note, and new parts placed in a free spot.
- Bugs found in review and fixed on the web:
  1. Save this pose saved the angle as text, so the project check refused every save.
  2. Spark's animation step pointed at a button hidden under Exact numbers. It now matches desktop: "Save some poses", pointing at Save this pose, with Do it for me.
  3. The Move page's Exact numbers fold closed after every change. The browser remembers it now.
  4. Play on a program with no `wait` showed nothing. It now lists each line with its values and "Your parts now", stops on circuit errors, and says "Ran once" like desktop.
  5. Edit the map on the rover page showed an empty box: the map is an SVG, and an SVG ignores `.hidden`, so it never came out of hiding. It uses `toggleAttribute` now.
  6. Browser checks still used the old Run buttons, the unfolded form and the old wire list; one clicked Code before an import finished, and one measured Spark's bar in the middle of a redraw.
  7. Move had the engineer fields first and Save this pose far below. It now follows desktop: Hinges, Swing it, Poses, then one Exact numbers fold.
  8. Wires could pass behind a card on the Wire page and the live board. They now route round underneath like desktop (`wirePaths`, 3 tests).
- Web checks (Helium as the browser, since the Playwright Chromium cache is gone): `npm test` 91 pass, build passes, the full polish run (312 screenshots at three sizes, two themes, two text sizes, 0 issues), the polish features run passes with 0 issues, and the account browser check passes with no page errors.
- Mac test app: rebuilt from staging (`4.0.0-rc.1`) with a new build venv (`build/test-4.0/macvenv`, a clone of `.maker-venv` plus PyInstaller 6.21.0, downloaded with Mohith's OK). `codesign --verify` passes. The packaged app's own checks pass: https, update signatures, OpenCascade CAD, MuJoCo, hardware step. Its screenshot shows the new 4.0 design.
- Earlier the same day, before the Linux and Windows rebuild, the Mac part of `verify_release.sh` was run by hand: the IDE self-check, `hdiutil verify` (VALID), `codesign --verify` and `ota_e2e.py` with test versions rc.2 and rc.99 all pass, 10 of 10 update steps (pack install, start from the pack, IDE and Arduino from the pack, roll back after failed starts, full update swap). The temporary `sparky-release-signing` link was removed straight after. The mock Claude streaming check was skipped because the build has no `anthropic` package.
- Security: three canonical Codex Security Standard scans completed and sealed today: `sparky/` (partial coverage), `scripts/`, and `sparky_boot.py` (scanned as an identical copy in its own folder, fully reviewed, no findings). Findings: 1 High (a planted link could carry an outside file into a release pack, `scripts/release/make_pack.py`) and 1 Low (VSIX total size not capped, `sparky/ide/vscode.py`). Both fixed with tests; update checks 56 pass, security checks 38 pass. The earlier SPARKY-4-001 and 4-002 are confirmed fixed. Details: `build/security-4.0/report.md`.
- Mac test app rebuilt again after the security fixes (the first build of the day is kept in staging `build/archive/`). The fix is confirmed inside the frozen app, and the same Mac release checks pass again: self-checks, DMG VALID, codesign, 10 of 10 update steps (the update test now uses the hardened pack builder).
- With Mohith's OK for the downloads, all six test packages were rebuilt from staging with `build_test.sh` (`BUILD_PY` = `.buildvenv`, which has pynsist and dmgbuild): Mac DMG 365 MB and zip 367 MB (now with `anthropic` 1.13.0, the same pin as Windows and Linux), Windows Setup.exe 310 MB and portable zip 424 MB, Linux x86_64 1.1 GB and arm64 840 MB, plus SHA256SUMS. All contain the two security fixes.
- Full `verify_release.sh` (all platforms) and the Linux Maker matrix now pass:
  - Mac: self-checks with a streamed Claude reply from the mock server, DMG VALID, codesign, 10 of 10 update steps.
  - Linux arm64 (Debian 12) and x86_64 (Ubuntu 22.04, Python 3.10): selfcheck with Claude, a program, the IDE, the Maker with OpenCascade and MuJoCo, install.sh, file types, pack update, full update and the engines after it.
  - Windows under Wine: selfcheck with Claude, a program, the IDE, the Maker, pack update, the portable copy. Installer registration is still UNVERIFIED under Wine (known 32-bit stub c0000018); the installer payload matches the tested build. A real Windows PC is still needed.
  - Checksums of all six files match. Matrix: 10 of 10 (Python 3.10 to 3.14 on arm64 and x86_64), now also checking that `anthropic` loads.
- Bug found by the full check and fixed: on Ubuntu 22.04 (Python 3.10) Claude did not work. The Linux build unpacked every Python's AI helper wheels into one `app/` folder, so `httpx2` 2.16 (Python 3.11+) replaced the 3.10 one, and `app/` is first on `sys.path` because the launcher runs a file there. Each Python now gets its own set in `app/ai-runtime/<version>`, put on `PYTHONPATH` by the launcher like `maker-runtime` (`scripts/build_linux.sh`). `tests/platform/verify_maker_matrix.sh` now checks `anthropic 1.13.0` on every Python so this cannot come back silently.

### Phase 5 poses, Build day wires, web parity, autosave check (2026-11-20, Claude)

- Move (Phase 5): Swing it, Save this pose (saves where the hinge is swung to, at the moment the timeline shows, then moves the timeline on), Remove pose, Play. Pivot, direction, range and the start/end/seconds/easing form are folded under Exact numbers. The timeline is one big bar with tall rows. The animation guide's last step now points at Save this pose.
- Build day: "Show the wires one by one" lists every wire of your own circuit as a plain step, power first, then ground, then signals, with ticks saved in `extensions.buildDay.wires`.
- Autosave refuses to write through a Sparky or Maker folder that is a shortcut to somewhere else.
- Web (4.1, kept in step): `wait` with playback frames and `delay()` export, the First light plan flag and Build day checks. `npm test` 82 pass, build passes. Not ported yet: the First light guide, Build day UI, Save this pose, the LED "waits for code" note.
- Tests: `tests/test_maker_phase5.py` (3), Build day wires test, autosave shortcut test. Full Maker suite: 247 pass.
- Walked by hand in the real window: the rover arena tab (the arena picker shows; choosing from it could not be driven by background control, so that part is covered by tests), Build day ticks with Spark naming the next step, the wire list (ticks kept after reopening the project), and Move with Save this pose, the pose list and the big timeline. Fixed from this walk: the Make page could not scroll so the wire list was squashed, wire ticks had no visible box, and a motor's minus wire was called ground.

### Phase 6: Build day (2026-11-20, Claude)

- Make page: a safety line (ask a grown-up before soldering or a battery pack), then Build day: print the parts, get the parts, wire it for real, send the code, first power-on checks. Each step has a picture and one line; tick it after doing it for real. Ticks are saved in the project (`extensions.buildDay`) and undo works. Spark names the next step. The build sheet stays below.
- Phase 5 (moving machine): the words are done (Save a pose, Remove pose), and the barrier guide was walked by hand on 7 Nov. The plan's single big timeline bar is not built yet.
- Phase 7 needs real kids, which only Mohith can arrange.
- Tests: `tests/test_maker_phase6.py` (2).

### Hand walk of Phases 1 to 3 in the real window, and Phase 4 (2026-11-20, Claude)

Walked by hand in the real window while the Mac was unlocked: Home, the first-run offer, First light from the course card through every step, the kid's own wire dragged with the mouse from Pin 13 to the resistor, Play, and the end doors. The light was seen on, on, then off as the loop played. Bugs found by hand and fixed:

- Spark's added parts landed on top of parts the kid had added (both used fixed spots). New parts now always go to a free spot (`viewport.free_spot`), and First light lines the board up as brain, resistor, light.
- Wires that had to pass a card were drawn behind it and looked plugged into the wrong pin. They now go round underneath.
- Keep going rows did not open from a screen reader press. They are real buttons now.
- A correctly wired light said "1 thing to fix" in red until the code ran. It now says, as a note, that the light is off until the code turns its pin on.
- First light could not be reopened after the first run. It is now the first course card on Home.

Phase 4, robot car: ready-made arenas (Blocks, Race loop, Little maze) in a picker on the rover tab. Your car, wiring and code stay; undo brings the old arena back. The example car drives the race loop with no bumps and gets one bump in the maze, so the maze is a real challenge. Tests: `tests/test_maker_phase4.py` (3).

Note: the hand walk saved three "First light" projects into `~/Sparky/Maker` (saving by itself working as designed). They can go to the Trash.

### Master plan Phase 3: Design feels good (2026-11-20, Claude)

- Starter tools first (Draw a shape, Colour, Hole, Join), every other tool under More tools, which stays open once opened. Tool buttons are as wide as their words.
- This part: name and colour, then Width, Height and Depth. Size, volume, Move, Turn and Keep this size are folded under Exact numbers (remembered).
- Views in words: Front, Top, Side, 3D, and a Home button.
- How big is it really: Show a coin (23 mm, beside the model) and Printer bed (180 mm outline on the floor). Home fits them in.
- Dragged parts land on the 5 mm grid (their corner snaps); hold Alt to move freely. Move arrows step 5 mm too.
- Delete never asks; Spark says Undo brings it back (this was already so).
- Fixed on the way: the printer bed was drawn filled over the model; with the helpers on, Home zoomed to the part alone.
- Sits on things: a part resting on the floor or on another part, dragged over a part, lands on top of it. Parts that float (an arm on a hinge) keep their height.
- Tests: `tests/test_maker_phase3.py` (8).
- Not yet: a printer bed size setting; hand walk.

### Master plan Phase 2: first win in 5 minutes (2026-11-20, Claude)

Built ahead of Mohith's try of Phase 1, because his standing goal is to keep going. Easy to change after his try.

- `wait <seconds>` in the code language, with playback frames and `delay()` in the Arduino sketch (shared-format section 8).
- First light: "Let's go" on the first run opens a gadget project on Wire with an eight-step guide. Spark adds the resistor and the ground wire and says why; the kid drags the one wire that matters (Pin 13), adds four blocks, presses Play. Then two doors: Make it real or Back to Home.
- Code page: Play and Stop (the loop runs again and again), a live board beside the code where the light really blinks, plain "What happened" lines, starter blocks first.
- Wire: point at a pin and it says what it is ("Pin 13: your code turns it on and off", "GND ground: the way back").
- Fixed while walking it offscreen: the live board was cut off by the side panel scrolling.
- Tests: `tests/test_maker_phase2.py` (8), including a full First light run where the LED is seen on and off during Play.
- Not yet: hand walk in the real window, his try.

### Master plan Phase 0 and Phase 1 (2026-11-20, Claude)

Following `~/my projects/PLAN.md` and `docs/4.0/DESIGN-PLAN.md`, which Mohith told Claude to follow on 20 Nov.

- Phase 0 mockups: 5 screens in Daylight and Midnight, built from the real art and real GL renders (`build/mockups-4.0/make.py`), pictures in `build/mockups-4.0/shots/`, and editable in the Figma file "Sparky 4.0 · Phase 0 mockups" (https://www.figma.com/design/OXVAOjWyc0pQgS6UMOw4pS). The older Sparky Figma file is not editable from his account.
- Phase 1 "never lost", desktop:
  - Home asks "What will you make?" with five picture tiles (level and time on each), Keep going with progress, finished examples, three courses and a Code Studio line. No path bar on Home.
  - First run: Spark offers a blinking light in 5 minutes ("Let's go" starts the gadget guide as First light) or "I will look around". Remembered in settings.
  - No Save button. Projects save themselves every 5 seconds into `~/Sparky/Maker/` (a new project gets its own file when it first changes). Earlier versions are kept at most every 10 minutes. Ctrl+S still saves at once; "Save a copy" is in the menu with Versions, Light or dark and Appearance.
  - Maker and Code Studio rooms beside the logo, when the Code Studio is available.
  - The path shows only this project's stages, "n of m done", and a More chip for the rest.
  - Every message goes to the Spark bar (red with the oops pose for problems). No floating toasts.
  - Coral is used only for Spark's own button. Page buttons are strong outlines.
  - Spark's three modes: Guide me, Hints only (quiet until a problem or a minute stuck), Quiet. Remembered.
  - Kid words on the Design tools with the real word in the hover tip (Draw a shape, Slant, Copies, Cut out, Keep overlap, Measure, Make files), My parts, Keep this size, Size, Pose, and plain project kinds.
- Tests: `tests/test_maker_phase1.py` (9). Full Maker suite passes.
- Web (4.1 per the plan, kept working): the 7 Nov rework port was checked here. `npm test` 78 pass, build passes, every browser feature check passes with Helium's Chromium. Found and fixed: quick clicks lost edits (edits now queue), and two test races.
- Not yet: Phase 1 walked by hand in the real window (the screen was locked), Phase 2 onward, packages, commit.

### Rework after the owner's own test (2026-11-07, Claude; web by ChatGPT GPT-6.1 Sol)

The owner opened the app and found modeling broken, wiring parts too small, no first-time guide and a rover that was not what he expected. Offscreen tests had passed all of it, so this round was tested by hand in the real window with the mouse.

- Modeling: `view3d.py` is new. The view is GL 2.1 with a painted fallback (`SoftViewport`) for Wine and machines with no OpenGL, shared `Orbit` camera and handles. SHAPES panel, drag on the ground, size squares, arrows, turn button, live numbers, one undo per gesture. Turned parts keep their handles along their own axes and the far side stays put. Hand-checked: move, size, turn, size after turning, sketch, bend an edge into an arc, Create part.
- Wiring: `viewport.py` draws large picture cards with big pins. `pages/wire.py` groups parts in plain words with search, a detail panel and Tidy up. 15 part pictures from ChatGPT image generation.
- Spark's guide: `guide.py`, five kinds, one step list each, stateless (first step not done), Do it for me copies each piece from the finished examples or presses the button. `workspace.py` holds the large Spark bar with poses. Rings follow the exact control and scroll it into view. Hand-walked in the real window: barrier and rover, every step. Tests walk all five kinds to the end and fail if a guide ever goes backwards; that test found the gadget guide bouncing between Test and Make, now fixed for every kind by `_work_left`.
- Rover: `rover3d.py` and `pages/testing.py`. Real 3D arena, the project's own parts drive frame by frame, trail, sensor beam, start ring, chase camera, click a block to select it, 2D map behind Edit the map. The rover starter has 11 parts. Hand-checked: Drive, chase camera, remove and undo a block, 0 bumps over 3.50 m.
- Path bar: seven pictures of Spark doing each stage, with status badges.
- Other fixes from real use: black tab bar on Test, project name cut off, finished examples no longer start a course, Create part was below the fold (rules and exact numbers now open on demand), a lost mouse release no longer leaves a drag stuck, plan tiles and sketch tools respond to accessibility presses, a stray `painter.end()` I introduced in the painted view was caught and is now covered by a pixel test.
- Tests: `tests/test_maker_guide.py` (19). Full Maker suite: 210 pass.

### New workflow and full redesign (2026-11-06/07, Claude; art and web by ChatGPT GPT-6.1 Sol)

- Workflow: `sparky/maker/workflow.py` and `docs/4.0/WORKFLOW.md`. The path bar replaces the sidebar, the coach bar replaces the guide and status lines, and the plan lives in `extensions.plan`.
- Native Maker rebuilt: `workspace.py` is now the shell, with one mixin per page in `sparky/maker/pages/`, new `widgets.py`, `icons.py`, `viewport.py` (crease and silhouette edges, shadows, axis gizmo, view buttons, pan), a live circuit board, inline commands with preview, inline sketcher, keyframe timeline, Test report and Make page.
- Gaps closed: parts can now be deleted, duplicated and recoloured; every feature is editable after creation; spin boxes no longer change when a panel scrolls; a stray status bar is gone.
- Engineering: arcs, sketch rules and solver (`constraints.py`), picked edges, STL and STEP import (`importer.py`), solid cache in `geometry.py`. Format in `SHARED-FORMAT-ADDITIONS.md` section 7.
- Spark: `spark.py`, offline answers, or a connected model, including a new "Spark (your own server)" provider. Only a project summary and up to 2000 characters of its code are sent. Not tested against the real m.ai endpoint.
- Web studio: same workflow, shell and pages (`sparky-alpha/WORKFLOW-4.0-HANDOFF.md`). 67 unit tests, `polish-browser` (300 layout shots, no issues) and `account-browser` pass, run by Claude. Fixed along the way: a stale status label after live edits, the mascot image, and old test selectors.
- Packages (2026-11-06, staging `build/test-4.0`, version 4.0.0-alpha.0, unsigned): Mac, Windows and both Linux rebuilt from the final code. `verify_release.sh` exit 0, log `build/test-4.0/verify3.out`. The NSIS installer's registration stays unverified under Wine (32-bit stub); its payload matches the tested build.
- Checkout: Spark logo in the Razorpay pop-up, webhook ignores orders it did not create, statement note names m.ai or Durgavaraprasad. Not run against real Razorpay.
- Art: 24 generated illustrations in `assets/maker/`, 2.7 MB, also in the web's `public/art`.
- Tests: `tests/test_maker_workflow.py`; layout checker `tests/platform/maker_shots.py`.
- Sketcher also has smooth spline outlines, angle rules and exact arc radius. Not done: hosting, real boards, a real Windows PC, notarisation.

### Patterns and mirrors in the Design page (2026-11-05, Claude)

- New solid operations `pattern` (copies in a row, or around the world X/Y/Z axis) and `mirror` (a part plus its reflection across XY/XZ/YZ), on one earlier part, kept as history. They are built exactly with OpenCascade. Without the CAD engine they are refused, like booleans. The format is in `SHARED-FORMAT-ADDITIONS.md` section 6, and `schema.json` is updated (revolve still only takes the X or Y axis).
- Design page: **Pattern…** and **Mirror…** under MODIFY. The pattern dialog shows only the fields for the chosen kind. Feature-tree verbs are "patterned" and "mirrored".
- Shared fixture `tests/fixtures/patterns.sparkmaker` + `patterns.expected.json`: a row with gaps (4000 mm³), an overlapping row that merges (2000), a 6-pin bolt circle (270π), a 90° pattern about X that proves the right-handed turn (90π), and a mirror across YZ (3000). Kernel volumes match exactly and bounds are within 0.01 mm.
- `tests/test_maker_patterns.py` has 9 tests: validation, schema, the fallback refusal, kernel volumes and bounds, a pattern of a hollowed part exported to STL and STEP, and the real dialogs. The Maker suite has 153 tests, all OK. The layout check shows no overflow at 1024×768 or 1440×900.
- The web side is part of the ChatGPT real-CAD prompt (not run yet).

### Native security audit (2026-11-01, Claude)

- Codex Security's native scan stopped at its usage limit during preflight. Its scan folder `~/.codex/state/plugins/codex-security/scans/sparky/dc070df…_p7adg94f` is empty. Claude completed the native audit by hand, following the same steps: threat model, per-surface review, proof-of-concept validation, fixes and recheck. Report: `NATIVE-SECURITY-AUDIT.md`. This is not the canonical Codex tool's sealed artifact, and it is not a claim that the native app has no other bugs.
- Four findings, each reproduced before it was fixed:
  1. **High.** A crafted `.vsix` theme could set its publisher/name to `../`, escape `~/Sparky/vscode-extensions`, delete folders, and plant a Python pack that ran on the next start. This has shipped since 1.1, so it is in the released 2.0 and 3.0 builds.
  2. **Medium, Linux.** Unsaved programs, C builds, Arduino sketches and icons used predictable folders in the shared `/tmp`. In a two-account Docker run, another account's planted `turtle.py` ran as the kid. A planted `.cpp` was compiled into the firmware, and a planted `sketch.yaml` made arduino-cli 1.5.1 try to fetch a board-package index.
  3. **Low, Linux.** Another account could claim the single-window socket name in `/tmp`. Sparky then quit at launch and handed that account the file paths.
  4. **Low, Linux.** "Restart to update" ran `python -m sparky_boot`, which loads `json.py` or `sparky_boot.py` from the folder Sparky was started in.
- Fixes:
  - VS Code extension names are validated and every theme/snippet path is kept inside its extension folder (`ide/vscode.py`).
  - New `paths.scratch_dir()` gives a private 0700 folder inside Sparky's data folder. Runs, C builds, sketches and icons use it, and on Linux arduino-cli gets a private `TMPDIR`.
  - The socket lives in `$XDG_RUNTIME_DIR` or the data folder, and only this account can connect (`ide/single.py`).
  - The restart runs the boot file by its path (`update/service.py`).
  - Hardening: Maker expressions that make Python's parser give up now raise the friendly ProjectError instead of opening the crash dialog.
- Verification:
  - `tests/test_native_security.py`: 32 checks pass.
  - The original proof-of-concept scripts fail against the fixed code.
  - A two-account Linux Docker recheck (debian:12 arm64, fixed source) passes.
  - Per-file runs of the existing suites, each in its own process: all 21 script suites exit 0 with 707 checks. That includes accessibility, AI/AI UI, Arduino 40, classroom 50, editor, extensions, feeds, final UI, IDE debug 34, language 66/33/54, learning, music 55, personalization, translation 35, update 54 and the new 32. The `.maker-venv` unittest run (maker, circuits, measurement, cloud, cloud UI, tour, rover, rover UI) ran 91 tests, OK.
  - The combined `unittest discover` run reports OK, then exits 139 (a segfault) at interpreter shutdown. A pristine copy without these changes crashes the same way, so this is a pre-existing Qt teardown crash when many window scripts share one process. Per-file runs were used instead.
- Not done:
  - Nothing has been released. The 3.0 builds people already downloaded still contain finding 1 until a signed pack ships.
  - Windows pipe-name squatting is blocked by a mutual key handshake (follow-up, 2026-11-01): 33 checks, including a fake-proof squatter process and the `-c` restart fallback. Not run on Windows.
  - The arduino-cli `TMPDIR` change has not been exercised on a real Linux machine.
  - Nothing is committed.

### CAD and physics engines bundled in the 4.0 test packages (2026-11-03/04, Codex GPT-6.1 Sol; verified by Claude)

- Codex worked only in `build/test-4.0`. Its first run was stopped by Claude by mistake (a too-broad `pkill`) and resumed from its own notes. Evidence is in `build/test-4.0/evidence/` (`RESULTS.md`, `selfcheck-lines.txt`, `changes.md`).
- The packages now bundle CadQuery 2.8.0, OCP 7.9.3.1.1 and MuJoCo 3.16.0, with `RUNTIME` 3. Sizes before → after, in MiB:
  - Mac DMG: 48 → 367
  - Mac zip: 48 → 370
  - Windows installer: 75 → 304
  - Windows portable: 95 → 419
  - Linux x86_64: 102 → 1090
  - Linux arm64: 83 → 835
- Codex's matrix: OpenCascade and MuJoCo on Mac arm64, Windows x64 (installed and portable, under Wine), Linux x86_64 with Python 3.10 to 3.14, and Linux arm64 with 3.11 to 3.14. Linux arm64 with Python 3.10 gets MuJoCo but falls back to basic geometry, because no compatible CadQuery/OCP wheel pair exists. Linux installs and full updates keep the engines.
- Claude re-checked the surviving packages: the checksums match for the DMG, Mac zip, installer and portable zip. Claude unpacked the Mac zip: the signature is valid and `selfcheck maker` reports OpenCascade and MuJoCo.
- **The Linux tarballs, `dist/Sparky.app` and the `build/linux` contents were deleted at 13:21 on 3 November**, after Codex finished at 12:01, and not by Codex (its cleanup list holds only temporary folders). They can be rebuilt with `SKIP_MAC_BUILD=1 SKIP_WINDOWS_BUILD=1 build/test-4.0/build_test.sh`.
- Ported into the real repo, after review:
  - the engine-aware `scripts/build_standalone.sh` (needs `MAC_VENV` pointing at a venv with cadquery, mujoco and pyinstaller, such as `build/test-4.0/macvenv`; never install into `.venv`), `build_windows.sh` and `build_linux.sh` (a separate engine runtime per Python version)
  - the new `scripts/maker-requirements.txt`, `fetch_maker_wheels.py`, `unpack_maker_wheels.py` and `prune_mjpython.py`
  - `make_dmg.py`, which drops Finder info that broke strict signature checks
  - `update/install.py` (`cp -a` keeps hard links)
  - a stricter `selfcheck maker` that builds real solids, exports STEP and runs a MuJoCo step
  - the engine checks in the platform tests and the Wine UCRT fixture
  - `RUNTIME = 3`
  - **Not ported:** the staging-only unsigned-checksum step, the test update versions and the 4.0.0-alpha.0 label. The real `verify_release.sh` still verifies the release signature.
  - After the port: update tests 54/54, security tests 33/33, and `selfcheck maker` passes from source with `.venv` (basic) and `.maker-venv` (engines).
- **Distribution:** with the engines, a full release set is about 3.4 GB and one Linux file is over 1 GB. That doesn't fit the 1 GB Hugging Face Space used for 3.0 downloads. The 4.0 alpha downloads should come from the private `sparky-cloud` release mount or another host.
- Not verified: a real Windows install (Wine can't run the installer stub), real Linux hardware, Apple notarisation.

### Real CAD, tools round 2 and the Design redesign (2026-11-02, Claude)

- **Real CAD (desktop).** Spec in section 4 of `SHARED-FORMAT-ADDITIONS.md`.
  - Freeform `profile` outlines (simple polygons with up to 200 points), drawn in a new sketch editor (`sparky/maker/sketcher.py`): click on a 5 mm grid or type the points, choose the plane, then extrude or revolve.
  - `revolve` around the sketch's X or Y axis, right-handed. Without the CAD engine the fallback mesh matches OpenCascade's orientation, and its volume uses Pappus' theorem.
  - `fillet`, `chamfer` and `shell` on one earlier part. Edges are chosen on world axes (all, vertical, top or bottom), and the original part is kept as history.
  - "Drill a hole" (through or blind), built from a cutter and a cut, so no format change is needed.
  - The no-engine fallback ear-clips concave outlines. Features that need the engine are refused there with a clear message.
- **Tools round 2 (desktop).** Spec in section 5.
  - New `temperature_sensor` (TMP36-style 0.5 V + 10 mV/°C, only when powered), `rgb_led` (three diodes at 2.0, 3.0 and 3.0 V) and `switch` (SPDT). The LED solver now handles any number of diodes. The Wire page has fields for all three.
  - The URDF export writes ROS `<transmission>` blocks for servo-driven hinges, and MuJoCo still loads the result.
  - The Animate page can export the animation as a looping GIF (`export_animation_gif`).
- **Design redesign.** A three-pane CAD layout: Create, Modify and the feature tree on the left, the model in the centre, and an Inspector (properties, dimension rule, with another part, export) on the right. Feature-tree labels use plain verbs and mark history parts. Widget names were kept, so the logic and tests are unchanged.
- **Tests.**
  - `tests/test_maker_real_cad.py` (15): outline validation, extrude and revolve volumes against exact formulas with and without the engine, kernel-matching orientation, and fillet, chamfer and shell volumes to within one part in a million. Also holes, refusing impossible features without damaging the project, and the Design page and sketch dialog.
  - `tests/test_maker_tools_round2.py` (8): sensor voltages and readings, RGB channel currents and over-current, switch routing, URDF transmissions, and GIF frames and timing read from the file's real block structure. The first version of that last check searched raw bytes and could be fooled by compressed image data; it was replaced.
  - Full `.maker-venv` run: 144 tests, OK. The layout check still finds no overflow.
- **Shared fixture** `tests/fixtures/real-cad.sparkmaker` and `real-cad.expected.json`. The real CAD web side was handed to ChatGPT (GPT-6.1 Sol), and its reply is pending. The web side of the round 2 circuit parts hasn't been handed over yet. Engine bundling for the packages is running in Codex (GPT-6.1 Sol), restricted to `build/test-4.0`.
- **Redesign, continued (2026-11-02):**
  - Wire is now three panes: the parts library and component list, the circuit canvas with readings, and an inspector with value, pin connections, wires and Check wiring.
  - Test has labelled Assembly joints, Joint and Robot sections with grouped actions.
  - Animate has Motion and Keyframes controls on the left, and the model with timeline, Play, Stop and Export GIF on the right.
  - The layout check finds no overflow in any of the 72 renders, and all 144 desktop tests pass.
- **Redesign, finished for every workspace page (2026-11-02):**
  - Overview gained a Quick start row: design a part, draw an outline, build a circuit, test a robot, animate.
  - Code has the editor with Run up top, an Output panel, and a command list you can insert from with Enter or a double-click.
  - Learn has the course and steps on the left and the current step as a lesson card.
  - The layout check caught the new command list scrolling sideways at 1024 wide; it now wraps. No overflow is left in any of the 72 renders, and all 144 desktop tests pass.
- Not done yet: a sketch solver with geometric constraints, arcs and splines in outlines, choosing individual edges, and STEP/STL import. (Patterns and mirrors were added on 2026-11-05.)

### Private 4.0 test packages (2026-11-02, Claude)

- Built from a staging copy (`build/test-4.0/src`, which git ignores) with the version set to `4.0.0-alpha.0` in the copy only. The working tree stays 3.0.0, and the repo's own `dist/` and `build/release` (the 3.0 outputs, dated 12 October) were not touched.
- Outputs in `build/test-4.0/src/build/release/`: `Sparky-Installer.dmg` and `Sparky-mac-arm64.zip` (48 MB each), `Sparky-Setup.exe` (75 MB), `Sparky-Portable.zip` (95 MB), `Sparky-Linux-x86_64.tar.gz` (102 MB) and `Sparky-Linux-arm64.tar.gz` (83 MB). `SHA256SUMS.txt` is **unsigned on purpose**. Nothing was published or uploaded.
- The packages use the existing PyQt6 runtime, so the Maker runs with basic geometry and a kinematic preview. OpenCascade and MuJoCo are not bundled yet.
- New `sparky selfcheck maker`: it opens the Maker offscreen, visits all 9 pages, runs a hardware step, adds a polygon, exports a URDF and saves a screenshot. It was added to `tests/platform/linux_test.sh`, `wine_test.sh` and `verify_release.sh`. `tests/ota_e2e.py` now reads `OTA_FULL_TEST_VERSION`, and its full-update expectation follows it.
- Install checks (staging `verify_release.sh` with the signature step replaced by a checksum check, and test update versions 4.0.0-alpha.1 for the pack and alpha.99 for the full update):
  - **macOS:** self-check with a streamed Claude reply, the IDE, the Maker check, a valid DMG, a valid ad-hoc code signature, and the complete OTA end-to-end run (pack install, start, IDE, Arduino, rollback, full app swap).
  - **Python 3.10:** every module compiles, and the 8 language/Arduino/editor/extension suites pass.
  - **Linux arm64 (Debian 12) and x86_64 (Ubuntu 22.04):** self-check, running a program, the IDE, the Maker check, `install.sh`, file associations, pack update and full update.
  - **Windows (Wine, Debian 13):** self-check, running a program, the IDE, the Maker check, pack update, and the portable launcher.
  - The installer-registration step can't run under this Wine (status c0000018: its 32-bit installer stub won't load). The 3.0 verification logs stop at the same step. Instead, the installer was unpacked with `7zz` and matches the Windows build that was tested, and all six checksums match.
- Test manifests were signed locally with the release key and served only on 127.0.0.1, as in the 3.0 verification. The temporary folders holding them were deleted afterwards.
- Not covered: real Windows and Linux machines, Apple notarisation, bundling the CAD and physics engines, and real Arduino hardware.

### Polygon sketches, light sensor, keyframe animation (2026-11-01, Claude; web side with ChatGPT)

- Shared spec: `SHARED-FORMAT-ADDITIONS.md`. The schema version stays 1, and older projects are unchanged.
  - **CAD:** regular `polygon` sketch entities with 3 to 12 sides, corner 0 on +x. Built with CadQuery `polygon` or the matching fallback mesh, with an exact volume.
  - **Circuits:** a `photoresistor` light sensor, a teaching model with R = 10^(6 - 3·light) Ω.
  - **Animation:** optional `easing` (linear or smooth) and up to 6 hinge `tracks` with 2 to 16 keyframes each. The legacy jointId/start/end fields must match the first track.
- Desktop changes:
  - `project.py`, `geometry.py`, `circuits.py`, `animation.py`, `schema.json`
  - Design page: "+ Polygon" button and a polygon-only "Sides" field
  - Wire page: "Light level" field
  - Animate page: easing, add/remove keyframe and a keyframe list. The hinge picker now keeps your selection across refreshes; a test caught it jumping back.
- Shared fixture: `tests/fixtures/format-additions.sparkmaker` and `format-additions.expected.json`. The expected values come straight from the spec formulas.
- `tests/test_maker_format_additions.py` (14 tests) covers:
  - polygon volume and first corner, with and without the CAD kernel
  - the light-sensor divider voltage and the `read analog` value
  - fixture animation angles at five fractions, and that legacy animation is unchanged
  - joint-limit clamping and invalid-input rejection
  - the real Design, Wire and Animate controls
- Full `.maker-venv` run: 120 tests, OK. The layout check still finds no overflow.
- Web side (ChatGPT GPT-6.1 Sol, verified by Claude on 2026-11-02):
  - Changed in `sparky-alpha`: `project.js`, `geometry.js`, `circuits.js`, a new `animation.js`, `app.js`, `assembly.js`, `viewport.js`, a new `tests/format-additions.test.js`, a new walkthrough helper `tests/format-additions-browser.mjs` (called by both browser suites), and `TESTING.md`. No native or backend file changed.
  - The web parity test loads the shared fixture and matches every expected value: volume 5845.671475544961 mm³, first corner exact on all three sketch planes, R 31622.776601683792 Ω, A1 1.2012653667602107 V, analog 0.24025307335204213, and all ten posed hinge angles.
  - Re-run by Claude: `npm test` 34/34, `npm run build` passes, and `account-browser.mjs` and `polish-browser.mjs` both pass, each running the additions walkthrough. Results: 312 screenshots, no layout issues, no page errors. The new 1024 and 390 animation screens were inspected by eye.
- Desktop fix found by comparing with the web: removing a hinge that has its own animation track was refused with a validation error. `animation.remove_joint` now follows the web rule: removing the first hinge drops the animation, and removing another hinge drops its track. There is a regression test. Full `.maker-venv` run: 121 tests, OK.
- Small, pre-existing difference left: the web names every new part "Part N", while the desktop uses the shape ("Rectangle N", "Circle N", "Polygon N").

### Web studio polish and desktop consistency (2026-11-01, ChatGPT GPT-6.1 Sol; verified by Claude)

- ChatGPT worked only in `mohith-sites/sparky-alpha`. It changed `src/app.js`, `src/style.css`, `index.html`, `tests/rover-browser-checks.mjs`, a new `tests/polish-browser.mjs` and `TESTING.md`. The sync script rewrote `src/data/*.json`, with no content change reported. Claude confirmed no native or backend file changed apart from Claude's own native work.
- Changes:
  - phone panel and header layout, flexible card sizes, 115% text, visible keyboard focus
  - the tour stays on the right element after a resize
  - a malformed CAD label that stretched the extrusion input
  - the clearance number now reads "bounding-box estimate, not exact surface clearance"
  - "High Contrast" naming and `.sparkmaker` exports match native; legacy `.sparkymaker` imports still work
- Re-run independently by Claude:
  - `npm test`: 28/28
  - `npm run build`: passes
  - `node tests/account-browser.mjs`: passes with no page errors, injected payment provider only
  - `node tests/polish-browser.mjs`: 12 viewport/theme/text combinations, 312 screenshots, no issues and no errors
  - Claude inspected the 390x844 dark/115% contact sheet by eye.
- Known differences kept on purpose: native CAD/STEP vs browser meshes, native physics vs browser kinematics, desktop code execution, and disk storage vs IndexedDB. Not covered: real phones, other browser engines, production.

### Robot export to URDF (2026-11-01, Claude)

- The native Test page has a new "Export robot (URDF)…" button. It writes a new folder (never overwriting an existing one) containing a `.urdf` and one binary STL per visible part, in metres, for ROS, Gazebo, PyBullet or MuJoCo.
  - Frames match Sparky's MuJoCo model: each link sits at its hinge pivot in the design pose, and parts with no parent are fixed to a `base` link.
  - Hinges become revolute joints with their axis and limits, and fixed joints stay fixed.
  - Mass, centre of mass and inertia are computed exactly from each closed mesh at the model's 700 kg/m³ (`robotics.mass_properties`).
  - Servo actuators are not exported, because URDF has no standard actuator element. The effort and velocity limits are nominal values.
  - Code is in `sparky/maker/robotics.py` (`urdf`, `export_urdf`) plus the button and handler in `workspace.py`. Nothing in the shared project format changed.
- `tests/test_maker_urdf.py` (6 tests) checks:
  - the box inertia formula against the exact answer, including inward-facing triangles and an offset from the origin
  - that every part's mass, centre of mass and principal inertia match what MuJoCo computes from the same mesh
  - that MuJoCo loads the exported URDF with each hinge pivot, axis and limit where the project says, and 200 physics steps stay finite
  - that names stay inside the export folder
  - the real button handler
- Full `.maker-venv` Maker, cloud, rover, tour and URDF run: 106 tests, OK. The layout check still reports no overflow after the new button.
- Not verified: loading the export in ROS, Gazebo or PyBullet (not installed here). The web studio has no URDF export.

### Native Maker layout pass (2026-11-01, Claude)

- Rendered all nine Maker pages offscreen at 1024x768 and 1440x900, light and dark, at 100% and 115% text. An automatic check flagged sideways scrolling and clipped controls in the Design, Wire and Test side panels: the splitter squeezed them below their widest control. The Wire lists also scrolled sideways at every size.
- Fix in `sparky/maker/workspace.py`:
  - The side panels scroll vertically only, can't be squeezed below their widest control, and leave extra width to the 3D or circuit view.
  - The Wire component and wire lists wrap long names.
  - The full-page scroll areas (Overview, Cloud) are unchanged.
- After the fix, the same check reports no overflow in any of the 72 renders, and the contact sheets were inspected by eye. All `.maker-venv` Maker, cloud, rover and tour suites pass (100 tests, OK).
- The web studio side of this task was handed to ChatGPT (GPT-6.1 Sol) through Mohith, and its reply is pending.

### Exact native part clearance (2026-11-01, Astra; reviewed by Claude)

- Native "Part clearance" now measures the closest surface-to-surface distance between the two posed CAD solids with OpenCascade `BRepExtrema_DistShapeShape`, and reports touching vs intersecting (shared volume) within kernel tolerance. Without the CAD kernel it falls back to the old world-axis box estimate, labelled as such; the dialog is plain text. Files: `sparky/maker/measurement.py`, `measure_clearance()` in `sparky/maker/workspace.py`, `tests/test_maker_measurement.py`.
- `.maker-venv` offscreen `tests.test_maker_measurement tests.test_maker tests.test_maker_ui`: 50 tests OK, rerun independently by Claude. The tests cover diagonal and rotated boxes, cylinders, touching, overlap, containment and the fallback. The dialog was not visually inspected.
- The web studio still uses bounding boxes, so desktop and web clearance numbers can differ.

### Account deletion finding remediated locally

- Reproduced the canonical stale-token finding with a disposable HTTP test: the old bearer returned 200 and deleted recreated data instead of 401.
- Added a shared transactional lifecycle guard. Deletion claims retain the previous authentication cutoff and assign an operation ID; every project/billing cleanup transaction and final MFA/tombstone transaction requires current ownership. Concurrent retries supersede older workers. Profile/project-removal/MFA writes check account state inside their transactions, and delayed provider rejection cannot recreate deleted checkout intent state.
- A fresh reviewer found an interrupted-deletion MFA recovery regression in the initial patch. Corrected it: MFA login remains possible during cleanup while settings writes remain blocked, allowing a new recent sign-in to resume deletion.
- Verification: syntax checks pass; full backend suite passed 25 tests before the final three additional regression cases. All seven dedicated deletion cases then passed, including stale bearer, superseded cleanup, generation cutoff, concurrent project/payment cleanup, MFA recovery and delayed provider rejection. The original HTTP trigger now returns 401 and preserves recreated data. Live Firestore deployment was not exercised.
- Changed backend lifecycle/app/projects/payments/MFA source, deletion tests, existing deletion setup and API documentation. The sealed scan remains evidence of the pre-fix snapshot; no claim that the remaining retention finding or pending web/native audits are complete.

### Canonical backend security audit

- Completed Codex Security Standard scan c264bac0-7d88-4221-9d8b-ad0322c81533 for current mohith-sites/sparky-cloud source. It includes independent baseline, architecture and lifecycle reviews, parent source validation and sealed generated report. Scope covers backend first-party files and dependency-lock metadata; web/native remain separate pending reviews.
- Two low-severity findings remain OPEN: stale pre-deletion credentials can repeat destructive deletion against a recreated account (including unfenced concurrent deletion), and distinct anonymous auth-email attempts accumulate permanent limiter records. The report records narrow prerequisites, rate limits and static-only validation.
- Next: fix account-generation enforcement across every destructive transaction, then implement bounded temporary-record retention; reproduce original cases and legitimate recovery paths. No finding is claimed fixed yet.
- Generated report: /Users/mohith/.codex/state/plugins/codex-security/scans/mohith-sites/c14c5b63dad013df314836807c8285fd61005efd_20261029T183244Z_y9e7a8vf/report.md

### Private cloud startup validation

- Production startup now checks the HTTPS origin, Firebase configuration, an absolute 32-byte MFA-key file and absolute private-release root before initializing Firebase or listening. Each configured alpha needs an index entry contained within its mounted version directory.
- Fixed the deployment guide's reversed tester-grant arguments and included administrative scripts in the container recipe. Documented the private mount layout and node-user read access.
- Container build remains unverified: Docker CLI is installed, but the local daemon socket is absent. No container runtime was started and no image was published.
- Backend: 21 tests pass, including missing configuration, invalid key length, unsafe origins, absent private entries and escaping symlinks. Existing actual HTTP account, MFA, revocation, ownership and payment-double checks pass. This is local implementation evidence, not a production deployment or canonical security audit.

### Part-clearance measurement

- Desktop Design and web part Properties now expose a two-part clearance comparison. Each request rebuilds current geometry; it reports world-axis bounding-box gaps, box separation and box-center distance in millimetres. The UI explains that this is a design-pose box measurement, not exact surface clearance or collision detection.
- Desktop rejects comparing a part with itself; web offers visible output parts and rejects matching selections. Edits and undo produce fresh measurements without changing the project format.
- Verification: 27 web tests and production build pass. The actual-browser regression passed with no page errors, including measurement selection, edit/rebuild and undo, plus existing rover, cloud, account and assembly flows. The measurement dialog screenshot was visually inspected at /tmp/sparky-account-browser/part-clearance.png. Two native measurement tests and the native Qt dialog test pass with the real CAD runtime.
- Broader CAD operations, production cloud integration and the canonical security audit remain unfinished. Nothing was published.

### 2026-10-27 web rover and 3MF integration

- Integrated the shared rover template and all five course checkpoints in the browser. Eight courses now contain thirty checkpoints. Run evidence is accepted only for matching code, circuit, arena and test settings.
- Added a worker-backed arena with sensor rays, path/bump display, replay/scrubbing, obstacle/start dragging, keyboard movement, numeric settings, add/delete and undo. Reduced-motion preferences disable autoplay. Phone layout gives the arena the full workspace width.
- Added a finished rover entry in Learn by making and updated the handbook/4.0 notes. 3MF exports colored parts from any workspace mode using a dedicated geometry worker. Browser wire-color validation now matches native rejection of explicit null and malformed colors.
- Verification: 26 web tests pass; production build passes. The actual-browser regression passes with no page errors, including rover simulation (3.50 m, zero bumps), drag/keyboard edits and undo, replay and reduced motion, current course evidence, 3MF download from Code, mobile layout, and existing cloud/account/circuit/assembly flows. Screenshots are in /tmp/sparky-account-browser. Build retains the known large on-demand 3D bundle warning.
- Native rover tests and native/web parity were checked during handoff recovery; the real Arduino Uno compile passed after granting access to its local toolchain cache. No device upload, public deployment or release occurred.

### 2026-10-27 (Claude) obstacle-avoiding rover, 3MF export, security review

- Rover capstone (the contract's second acceptance project) is implemented natively per `ROVER.md`: hardware language gains `read distance D7 D8 into gap` (centimetres, half-up rounding) and `if … else … end` blocks with six comparisons, nesting ≤ 8 and line-numbered structure errors; every line, including untaken branches, is syntax-checked before running. `rover.py` is a deterministic kinematic arena (differential drive, 0.1 s control loop, 5 substeps, three sensor rays, bump counting). Course `rover` (5 evidence checkpoints) and template `tests/fixtures/obstacle-rover.sparkmaker`: the complete rover drives 3.50 m with 0 bumps in 20 s; the drive-forward starter bumps after ≈0.56 m, which is the lesson.
- Native UI: Test page has a Rover arena tab (top-down view, path replay/Play, sensor rays, bump markers, drag obstacles and start marker, double-click to add, Delete/arrow keys, one undoable edit per gesture, reduced motion respected); start page has a rover card with its own illustration; course checks use the latest run only when its circuit/code/arena fingerprint matches. Light and dark renders inspected.
- Real toolchain: the exported rover sketch (pulseIn helper, nested blocks) compiled with the installed arduino-cli for `arduino:avr:uno`. No hardware upload.
- 3MF print export (desktop): per-part objects with colours, merged vertices, escaped names, atomic write. With the real Open Cascade kernel every exported rover and barrier part is closed and consistently oriented.
- Fixed while building: the rover settings helper aliased project lists (an in-place edit could skip undo); the start grid measured itself before layout and fell back to one column; the macOS spec did not bundle Maker illustrations; the Maker menu now appears automatically in 4.x builds (still hidden in 3.x).
- Security review (manual, by Claude; the user stopped the parallel audit agents to save usage): backend router, sessions, CSRF, MFA, access control, projects, payments, backups, Docker and Firestore rules found sound — no critical/high findings. Hardened the ingress limiter (IPv6 /64 grouping, lazy sweep, window reset) with a regression test. Client review: HTML sinks escape or whitelist their inputs; wire colours were unvalidated in both clients (render path already guarded) — native validator fixed, web pending. Desktop cloud client requires HTTPS except loopback, refuses redirects, uses timeouts and plain-text labels. This is not the canonical Codex Security scan.
- Tests: native 88 maker tests pass (1 skip = web parity until the web rover lands), backend 20 pass.

### 2026-10-27 native dashboard redesign and cloud integration

- Web cloud continuation: IndexedDB schema 2 atomically stores each device project with account-scoped cloud base revisions, outside exported project files. Existing schema 1 projects survive migration. Reopening restores the base; an already-open tab retains its own base and receives a conflict after another tab saves. The cloud picker now pages 20 projects at a time. Opening a cloud project first preserves different device content as a separate backup, including when local/cloud revision numbers happen to match. Optional server-checked account headers reject actions left over from another signed-in account.
- Verification for that continuation: 20 web tests, 19 backend tests, production build and the extended actual-browser walkthrough passed. Browser checks covered schema migration, save/reload/save, two-tab conflict without overwrite, 23 projects over two pages, device backup contents, account mismatch denial, existing circuits/geometry/courses/themes/MFA/injected payments and no page errors. This is still private local verification; no deployment or real payment occurred.
- Figma-guided native overview, compact header/navigation, light/dark switching, real current-project orbit preview and searchable cloud project cards are implemented. Account controls moved to a separate Profile/Appearance/Security dialog. Light/dark/custom 115% text and a 1024×768 overview were rendered and inspected; no horizontal overflow in the compact overview. See `../4.0-native-progress.md` for verification and scope.
- Native cloud operations use background HTTP jobs, session-only credentials, persisted account-scoped revision tracking and conflict-preserving saves. Thirteen native workspace tests and eight cloud transport/UI tests passed; the final account workflow rerun passed after layout fixes. Production account/hosting validation remains outstanding.
- Browser code edits now update the project on input, so Ctrl/Cmd+S includes the last text while the editor retains focus. Save status, footer revision and undo/redo availability update without rebuilding the editor; leaving during a pending or failed save prompts the browser's unsaved-work warning. The new IndexedDB assertion failed against the previous build and passed against the rebuilt app. Twenty web unit tests, the build and the full browser/account walkthrough passed, with no page errors. Private development only.

### 2026-10-26 motor driver and controller integration

- Reused the circuits worker, then completed its saved work locally after its usage limit. Native/web motor-driver simulation, PWM hardware commands, matching project schema, readable component results and explicit wire disconnection now work. See `CIRCUITS-PROGRESS.md` for behavior, evidence and model limitations.
- 56 native tests plus one subsequently added native motor-UI test passed; 20 web tests and the extended HTTP/WebGL browser walkthrough passed. The generated motor controller compiled with the real installed Arduino Uno toolchain, without uploading to hardware. No page errors in the browser test.
- CAD worker remains pending while the agent usage limit is active. The new motor driver is not a completed rover simulation or course.

### 2026-10-23 shared courses and portable appearance

- Native and web share seven course definitions with 25 checkpoints and four base palettes. `sparky-alpha/scripts/sync-shared-data.py` regenerates the web data from native sources. Course selection, canonical progress IDs and completed checkpoints survive save/reopen; older slash-style progress remains readable.
- Web courses now create appropriate editable starter projects and check actual project data. Dimension rules, recorded mechanism checks and contextual Spark guidance are available. Browser checks remain kinematic: physics checkpoints explicitly require the desktop physics engine, and native completion now rejects fallback kinematic results.
- Both clients support custom palette tokens, text scale and reduced-motion settings in project/theme files. Web account storage preserves the complete validated palette. Browser tests exercised custom colors, file export/import and account save/load. A browser-exported theme was imported into native, rendered at 115% text size, saved and reopened with exact colors, scale and active course preserved. Native screenshot: `/tmp/sparky4-native-imported-theme.png`.
- Latest full suites at this checkpoint: 17 web tests, 18 backend tests and 41 native CAD/physics/UI/tour tests passed. Browser HTTP/WebGL walkthrough also passed the seven-course list, dimension checkpoint and progress reload, palette roundtrip, keyboard-focus retention and all existing account/MFA/assembly/injected-payment checks with no page errors. Native and course screenshots were visually inspected. A full-page screenshot exposed the offscreen skip link; supplemental clipping was subsequently verified in the October 26 walkthrough.
- Latest web production build passed: initial JavaScript 105.53 KB / 36.92 KB gzip; lazy viewport 552.69 KB / 137.99 KB gzip. This remains private development evidence, not a released 4.0 build.

### 2026-10-23 account, assembly and design checkpoint

- Web account page now shows quota usage, profile editing, email verification, approved releases, data export/deletion, and authenticator enrollment/disable. Enrollment displays one-time recovery codes and clears sensitive dialog content when closed. Auth shell supports authenticator and recovery challenges.
- Real optional Razorpay checkout UI uses server-created orders, exact integer paise, account-scoped retry keys, resume-after-cancel/reload, server verification, and owned provider-status refresh. A callback is never treated as proof of payment. Ordinary local donations remain disabled; no real payment or charge was made.
- Web assembly editor adds/edits/removes fixed and hinge joints, parent/child links, servo mapping, pivots, axes and limits. Removal cleans dependent animation/tests and is undoable. Animation input is bounded and requires a real hinge. Motion framing now includes the swept poses, avoiding the clipped arm found during visual review.
- Web project IDs reject markup and special prototype keys; native runtime and schema now use the same portable ID character rules. Custom native color tokens survive validated web import; applying/editing all those tokens in the web UI is still pending.
- `sparky-alpha/tests/account-browser.mjs` passed against the real HTTP app and real WebGL UI with a disposable account/store and injected payment provider: assembly edits and invalid edits, servo limit clamp, animation scrub, removal/undo, profile change, MFA setup/recovery/disable, private denial before second factor, canceled checkout reload reusing exactly one order, unconfirmed callback remaining unpaid, provider refresh, mobile layout, export and account deletion. Page errors: none. Screenshots `/tmp/sparky-account-browser/{account,account-mobile,assembly}.png` were visually inspected. The motion-framing follow-up rerun is recorded in the tool results.
- Web `npm test`: 13 pass. `npm run build`: passes, initial app about 82 KB / 29 KB gzip, on-demand viewport about 553 KB / 138 KB gzip. Backend `npm test`: 17 pass, including actual HTTP MFA and provider refresh; no test providers contact a real payment gateway.
- Native actual CAD/physics/UI/tour run: 38 tests passed in 12.367 seconds. After the additional ID validation change, the 10 ProjectTests passed. Shared curriculum is available in `sparky/maker/course_data.json`; native includes 7 courses/25 checkpoints, joint editing, two-keyframe animation, custom color tokens, theme import/export and contextual Spark guidance.
- Figma metadata independently confirms seven fully composed editable frames and button components. See `FIGMA-DESIGN.md` for exact nodes and visual-review limitations. They are no longer empty skeletons.
- Backend worker completed read-only Firebase permission/configuration probes and reported that the supplied Razorpay test credential is rejected with HTTP 401. Real-provider payment verification therefore remains incomplete. The live key was not tried.

- Web source: sibling `mohith-sites/sparky-alpha`, built outside public hosting. Real Manifold WASM solid geometry, editable rectangle/circle extrusion, Boolean operations, dimensions/transforms, mesh export and orbit views.
- Browser maker project: local IndexedDB saves/history, transactional undo/redo, bounded validated import, shared native fixture, educational DC circuit solver and bounded hardware interpreter, wired servo kinematics, keyframe angle preview, guided checkpoint UI, themes and version/docs pages.
- Browser end-to-end test `/tmp/sparky-web-qa.mjs` passed after integration fixes: local test sign-up/private session, dashboard, CAD width edit with volume assertion, servo motion from the wired knob, angle-range check, circuit drawing, tour/escape, private cloud save, mobile horizontal overflow check. Console/page errors: none. Latest root browser pass includes centered geometry and the 9-wire barrier. Screenshots are `/tmp/sparky4-{dashboard,design,wiring,mobile}.png`.
- Web unit tests: `cd ../mohith-sites/sparky-alpha && npm test`: 6 pass. Covers real CSG volume/edit rebuild, native fixture bounds and unchanged roundtrip, broken wiring affecting motion, shorts/LED overcurrent, invalid edits/cycles, expression execution denial.
- Web production build: `npm run build` passes. Initial application bundle reduced to about 65 KB (23 KB gzip); 3D viewport loads on demand (~552 KB /138 KB gzip), separate WASM worker. No source maps emitted.
- Backend `mohith-sites/sparky-cloud`: 11 tests pass with loopback permission, including ownership/concurrent revision conflicts, private asset authorization/revocation/traversal, rates/quotas, donation idempotency/signatures/refunds using an injected test provider, encrypted backup/restore, account-data deletion, real HTTP cookie/CSRF/session flow.
- Native `.venv/bin/python -m unittest tests.test_maker`: 23 tests, 21 pass and 2 dependency-specific skips in the unchanged 3.14 runtime.
- Native isolated `.maker-venv/bin/python -m unittest tests.test_maker`: all 23 pass, including real CadQuery/OpenCascade Boolean/STEP roundtrip and real MuJoCo barrier settling. The earlier CadQuery import stall is no longer reproduced after loading the installed runtime.
- Native tour: `QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_tour_regressions`: 4 pass. Callout controls stay in the hit-test mask over large targets; resize reflows; revisiting a completed step remains usable; finish is idempotent and late helpers do nothing.
- Native physics defect fixed: explicit position-actuator velocity damping caused chatter near 83 degrees. `implicitfast` plus refreshed frame kinematics settles at the target under the existing tolerance. The test now also requires low final angular velocity. Reference: https://mujoco.readthedocs.io/en/stable/XMLreference.html#actuator-position

## Known unfinished work

- Finish responsive Figma alignment and polish (Appearance's last card reaches the frame clip), then final rendered verification. Design compositions exist; full native/web implementation parity is not complete.
- Native account/cloud UI and the native/web rover capstone are implemented and locally exercised; production integration, broader CAD sketch constraints/solid details, and other engineering/DIY workflows remain incomplete. Shared course paths, motor-driver/PWM behavior and custom palettes are now implemented; learner trials, broader constraints and browser physics remain. Spark is contextual local guidance; no connected model is running in this alpha workspace.
- Real Razorpay test-mode verification requires a credential the provider accepts. Production private backend deployment, real Firebase account/email/cloud smoke tests, operational controls, and protected native downloads remain incomplete. No live payment, new billing service or 4.0 deployment has occurred.
- Browser and native course checkpoint identifiers, shared curriculum and portable/account theme data now align. Browser physics checkpoints intentionally remain incomplete without desktop physics evidence. Model semantics agree on centered rectangles and plane orientation; circle tessellation differs from native exact BRep as expected.
- Canonical Codex Security backend scan completed with two findings: stale-session account deletion and persistent expired rate-limit records. Both have local patches; deletion regression tests and the backend suite pass. Web static audit completed on 2026-10-30, scan `9b6eefbd-bd7f-4cb5-b664-da988885db74`, with 39 first-party files reviewed and no reportable findings. Third-party implementation and live deployments were excluded. The native audit was completed by hand by Claude on 2026-11-01 (not the Codex tool). Its four findings are fixed locally; see `NATIVE-SECURITY-AUDIT.md`. Shipping those fixes to 3.0 users and the final integrated verification remain incomplete. The stale account/MFA/checkout dialog follow-up was fixed and browser-verified on 2026-11-01 (details below).

### Native integration recheck (2026-11-01)

- Reviewed desktop account lifecycle: credentials are held in each CloudClient's memory, not browser cookies. Qt serializes cloud jobs and disables account/settings controls while a request is active. Signing out clears account state and closes settings; the browser's cookie-switch defect is not reproduced by this flow.
- `.maker-venv/bin/python -m unittest tests.test_maker_cloud tests.test_maker_cloud_ui -q` with offscreen Qt and loopback permission: 8 passed against the real disposable HTTP backend, including cloud revisions/conflicts, pagination, account themes, MFA/recovery, revocation, deletion and actual Qt controls.
- Maker/kernel/circuit/rover/measurement/Qt suites: 79 checks exercised. 78 passed initially; the rover Arduino compile was blocked by sandbox cache permissions, then passed alone with normal cache access. No product change was needed. Real CadQuery/Manifold/MuJoCo paths and Qt maker/rover controls are covered by these suites; this is not real hardware or Windows/Linux evidence.
- Legacy language v1/v2/v3, Python translation, Arduino and tour regressions completed successfully with Arduino cache access. Detailed output: `/tmp/sparky-legacy-regression.log`. Compiler checks produce Uno binaries; no device was flashed.

### Web account-switch repair (2026-11-01)

- Account settings, export/deletion and MFA dialogs now bind requests to the account that opened them. Donation creation/verification and related reads also use server-checked account binding. Recovery codes are shown before any subsequent account-refresh request can fail.
- Browser checks switch actual disposable account cookies underneath open dialogs: profile, deletion, MFA confirmation and checkout reject stale actions; the other account stays intact and no provider order is created. Returning to the original account preserves checkout recovery.
- 28 web unit tests, production build and full Chromium account/maker walkthrough pass with no page errors. Test payments remain injected; no public deployment. This addresses the web scan's stale-dialog product follow-up; the sealed audit remains unchanged.

### Backend retention repair (2026-10-30)

- SQLite and Firestore now sweep expired `limit:` rows in bounded pages, including legacy/restored records. Firestore rereads candidates transactionally to preserve renewed buckets; permanent deletion cutoffs and credential revocations are excluded.
- Maintenance runs after successful listen, avoids overlapping work, backs off between complete sweeps/errors, and drains before storage shutdown.
- Full backend suite: 31 passing. Focused retention suite: 3 passing after the idle-backoff adjustment. Firestore behavior is covered by a transaction-ordering fake; live Firestore remains unverified. Source remains private and undeployed.
- Packaging/installers and Windows/Linux/macOS real release/hardware checks remain. No 4.0 release was published.

## Current processes and ownership

- The old loopback service on port 5056 is no longer listening at the latest check. Browser tests launch and close their own isolated service. Recheck before starting any persistent preview. No production configuration was changed.
- Existing native_maker, cloud_backend and figma_design workers previously reported a usage limit. At the user's request, circuits_brainstorm was resumed, saved its motor-driver implementation, then also hit the limit. Root completed and tested that integration locally. Resume the existing CAD worker when agent usage is available; do not spawn duplicates or repeatedly retry a confirmed limit.
- Root owns web app, integration tests, release criteria and final security audit. See REQUIREMENTS.md for full scope and privacy rules.
