# Sparky 4.0 handoff from Claude to Codex (2026-11-07)

**Update 20 Nov:** Claude picked the work back up and is following the master plan (`~/my projects/PLAN.md`). The web port was checked and fixed, Phase 0 mockups and Phase 1 are done. See PROGRESS.md for the current state; the list below is older.

**Update 21 Nov:** Phases 0 to 6 are built on desktop and web; Phase 7 needs real kids. The Mac test app was rebuilt with a new build venv, `build/test-4.0/macvenv` (a clone of `.maker-venv` plus PyInstaller). Run `scripts/build_standalone.sh` from staging with `MAC_VENV` set to it and `BUILD_PY` set to `.buildvenv/bin/python`. It now has `anthropic` 1.13.0 (downloaded with the owner's OK). Full three-platform builds: `BUILD_PY=.buildvenv/bin/python ./build/test-4.0/build_test.sh` (that Python has pynsist and dmgbuild). Linux AI helpers live per Python in `app/ai-runtime/<version>`; never unpack them into `app/`. Full `verify_release.sh` and the matrix passed on 21 Nov. Browser checks use Helium (`/Applications/Helium.app/Contents/MacOS/Helium`), since the Playwright Chromium cache below is gone. Use gpt-6-luna; gpt-6.1-sol no longer works.

Claude ran out of usage. Use gpt-6.1-sol, not Astra. No helper agents. Keep updates short.

## Goal

Finish Sparky 4.0 Maker after the owner's complaint: modeling broken, wiring parts too small, no first-time Spark guide, rover not what he expected. He also wants Spark pictures on the path bar.

## Rules (still in force)

- Work on 4.0 only. Leave 3.0 untouched: no patches, releases or deployment changes.
- Preserve existing local changes. Do not publish private 4.0 source or assets to public repositories or Firebase. No memory updates.
- Commit only when the user asks. Never push. Local branch is `4.0-maker` in both `sparky` and `mohith-sites`.
- Never permanently delete data. Never create accounts or enter passwords. Never upload signing keys or AI keys. Do not bypass Firebase's executable ban.
- Never open or use the Razorpay LIVE key (`rzp-key (1).csv` in Downloads), even if offered. Secrets are added by the user.
- Codex Security: three canonical Standard scans were completed and sealed on 21 Nov (`sparky/` with partial coverage, `scripts/`, `sparky_boot.py`). Coverage inside `sparky/` is partial, so never call the native app fully scanned. Details in `build/security-4.0/report.md`.
- Do not remove `/tmp/sparky-verify-*`. A restart clears them, after builds finish.
- Never install into `.venv`, `.maker-venv` or `.buildvenv`.
- Test by hand in the real window before saying something works. Offscreen tests missed everything the owner complained about.

## State right now

Committed 22 Nov on branch `4.0-maker`: `f37ec34` (sparky) and `c2f1b90` (mohith-sites). mohith-sites is pushed to its private GitHub repo. sparky's `4.0-maker` branch is pushed to the public `mohith2309/sparky` (owner said yes, 22 Nov). Never push keys, the passcode or decompiled code.

Desktop, done:

- `sparky/maker/view3d.py`: GL view, painted fallback, drag, size squares, arrows, turn button, live numbers. Turned parts keep their handles.
- `sparky/maker/guide.py`: Spark's guide for all five kinds, large Spark bar, rings, Do it for me.
- `sparky/maker/rover3d.py` and `pages/testing.py`: 3D arena, 11 part rover, trail, beam, chase camera, click a block, 2D map behind Edit the map.
- Wire: big picture cards, groups, search, Tidy up. Path bar: Spark doing each stage.
- Docs updated: WHATS-NEW, PROGRESS, WORKFLOW, DESIGN.

Checked by hand in the real window: guided barrier to step 21 of 23, guided rover all steps (before the `details` step was split out), Drive, chase camera, remove and undo a block, move, size, turn, size handles appearing on a turned part, sketch, bend an arc, Create part.

Tests, last run:

- Full Maker suite: 210 pass. The dark arena colours in `rover3d.py` and `pages/testing.py` were edited around or after that run, so run it again.
- `tests/test_native_security.py` 35 pass, `tests/test_update.py` 54 pass (`.maker-venv`). `tests/test_ai.py` 16 pass (`.venv`).

NOT checked yet:

- A size drag on a turned part in the real window. The first try lost its mouse release (likely the test tool), so the commit was only proven offscreen. Added a guard that finishes a stuck drag on the next mouse move.
- Tidy up, the dark arena colours and the theme switch in the real window. Midnight was only seen offscreen, before the dark colours.
- Gadget, part and animation guides in the real window (tests walk them to the end).

## Web job (may still be running)

A Codex job is porting the rework to `~/my projects/mohith-sites/sparky-alpha`.

- Prompt copy: `docs/4.0/CODEX-WEB-JOB.md`
- Log and report: `/private/tmp/claude-501/-Users-mohith-my-projects/8225be58-0db2-4fb1-8956-8ab6d4a4a23d/scratchpad/jobs/web-rework.log` and `web-rework-report.md`
- Check `pgrep -fl "codex exec"` first. If it died, resume from `git status` there. Remove `.tmp-job` when finished.

It started before these desktop changes, so mirror them on the web:

- `guide.py`: the `details` rover step, `tool-cylinder` target, `PRESS`, `wider`, `_work_left` in `current`, new Open Code wording.
- Last step's Skip reads Finish. Total of 1 step reads LET'S START.
- `rover.py` LIMITS plain wording (web `ROVER_LIMITS` in `src/rover.js`).
- `start_ring`, dark arena colours, Tidy up.
- Sketch panel: Create part near the top, rules and corner points behind "Rules and exact numbers".
- Size handles on turned parts, hover labels and live numbers.
- `courses.py`: finished rover no longer sets an active course.

Then run yourself, outside the sandbox (browsers fail inside it): `npm test`, `npm run build`, `node tests/polish-browser.mjs`, `node tests/account-browser.mjs`, with:

```bash
export SPARKY_PLAYWRIGHT_MODULE=/Users/mohith/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs
export SPARKY_BROWSER_EXECUTABLE="/Users/mohith/Library/Caches/ms-playwright/chromium-1248/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
```

Backend: `sparky-cloud`, `npm test` (33 pass last run).

## Remaining work, in order

1. Run the full Maker suite again:

```bash
QT_QPA_PLATFORM=offscreen .maker-venv/bin/python -m unittest tests.test_maker tests.test_maker_ui tests.test_maker_circuits tests.test_maker_measurement tests.test_maker_cloud tests.test_maker_cloud_ui tests.test_tour_regressions tests.test_maker_rover tests.test_maker_rover_ui tests.test_maker_urdf tests.test_maker_format_additions tests.test_maker_real_cad tests.test_maker_tools_round2 tests.test_maker_patterns tests.test_maker_workflow tests.test_maker_guide -q
```

2. Do the NOT checked items above in the real app: `sh scripts/run_maker.sh`. Stop it only with `pkill -f -- "-m sparky\.maker"`.
3. Finish and verify the web port.
4. Ask the user before committing. Local only, no push.
5. Rebuild packages. The packaged apps are OLD (Nov 6, labelled alpha.0, none of this rework). Only `sh scripts/run_maker.sh` shows the rework today.
   - Sync: `rsync -a --exclude __pycache__ --exclude '/__init__.py' sparky/ build/test-4.0/src/sparky/`, plus assets and scripts. Staging `__init__.py` and `sparky_boot.py` say `4.0.0-rc.1`.
   - Syncing `tests/` overwrites the staging `tests/platform/verify_release.sh` edits (OTA envs rc.2 and rc.99, signature step replaced by checksums only). Re-apply them if so.
   - Build: `./build/test-4.0/build_test.sh`. Docker must be running. Disk has only 16 GB free and `build/test-4.0/src` is 36 GB, so check space first. A PyPI drop killed the last full build; if the build fails, stop.
   - Verify from `build/test-4.0/src`: `timeout 5400 zsh tests/platform/verify_release.sh ../verifyN.log`. It needs a temporary symlink `build/test-4.0/sparky-release-signing` to `~/my projects/sparky-release-signing`. Remove the link afterwards. Always use `timeout`.
   - Matrix: `MAKER_TEST_PACKAGE_DIR="$PWD/build/release" bash tests/platform/verify_maker_matrix.sh`.

## What still needs the user

Hosting and download hosting, Razorpay keys and the first real payment (a new test key allows a full check), his Spark server address, a real Windows PC (the installer cannot be verified under Wine here) and real boards, Apple notarisation, the m.ai webhook ignoring Sparky orders, a restart to clear about 21 GB of `/tmp`.
