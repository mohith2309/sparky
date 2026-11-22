# Sparky 4.0: your turn (updated 22 Nov 2026)

Everything Claude could do alone is built and checked (see PROGRESS.md). These steps need you. Do them in any order.

## 1. Save the work: done (22 Nov)

Committed on branch `4.0-maker` in `sparky` and `mohith-sites`. mohith-sites is pushed to its private repo. sparky is not pushed yet, because its GitHub repo is public: pushing would make the private 4.0 code public. Decide: push it anyway, or move 4.0 to a private repo.

## 2. Windows PC check (5 minutes)

Wine on this Mac cannot run the installer's registration step, so this needs a real Windows PC.

1. Copy `build/test-4.0/src/build/release/Sparky-Setup.exe` to a USB stick (310 MB). Do not upload it anywhere: it is a private test build.
2. On the Windows PC, run it. Windows will warn that it is unsigned: choose More info, then Run anyway.
3. Check these three things:
   - Sparky is in the Start menu and on the desktop.
   - Sparky is in Settings > Apps > Installed apps.
   - Double-clicking a `.spark` file opens it in Sparky.
4. Open Sparky, then Maker, and do First light.
5. Tell Claude what happened. A photo of any error is enough.

## 3. Kid test, Phase 7 (about 20 minutes per kid)

3 to 5 kids, with a parent's OK. Use the Mac app (`build/test-4.0/src/dist/Sparky.app`) or `sh scripts/run_maker.sh`.

Give them two tasks, then say nothing:

1. "Make the light blink."
2. "Make a box with a hole in it."

Watch where they stop. For each kid, write the first three places they got stuck. No names.

| Kid | Task | Stuck 1 | Stuck 2 | Stuck 3 | Finished? |
|---|---|---|---|---|---|
| A | Light | | | | |
| A | Box | | | | |
| B | Light | | | | |
| B | Box | | | | |
| C | Light | | | | |
| C | Box | | | | |

Give the table to Claude. It fixes everything that stopped more than one kid, then the test packages are rebuilt.

## 4. The 3.0 security fix

The Sparky 3.0.x security fix is ready but not released. Claude releases it only after you say a clear **"yes"** for that release.

## Already done, nothing to do

- Phases 0 to 6 of the plan, on desktop and on the web.
- Six test packages (Mac, Windows, Linux x86_64 and arm64), rebuilt 22 Nov with Claude AI, the security fixes and the Midnight and small-window fixes.
- The full release check on Mac, Linux and Windows (Wine), and the Linux matrix (10 of 10).
- Three Codex Security scans, sealed. Both findings fixed with tests.
