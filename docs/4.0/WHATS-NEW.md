# What's new in Sparky 4.0 — Maker

Status: private alpha. Not released. This page describes what is built and
tested today; anything still in progress is listed at the end.

## One project, one path

Every project now moves along one path: **Plan, Design, Wire, Code, Move, Test, Make**. The path sits at the top of the window, shows real status for each stage, and is how you get around. A `.sparkmaker` file holds it all, and the desktop app and the web studio open the same file.

- **Plan**: say what you are making. The path changes to fit: a printed part skips the circuit, a gadget skips the 3D parts. Your own checks come back on the Test page.
- **Spark**: always at the bottom of the window with one next step and a button that takes you there and points at the control. A running course lives here too, beside your work. **Ask Spark** answers offline, or uses a model you connect in Settings.
- **Design**: real CAD. Sketch outlines with straight edges, true arcs of an exact radius or smooth spline curves, with rules like horizontal, equal, square and angle that a solver keeps true while you drag. Extrude, revolve, round, bevel, hollow, drill, pattern, mirror, join, cut and overlap. Pick single edges on the model. Every feature stays editable, runs with a live preview, and a bad number is refused without breaking anything. Import STL and STEP files. Duplicate, delete and recolour parts.
- **Wire**: a visual parts list and a live board. LEDs glow, servos turn, knobs point and problems show on the part. Drag pin to pin. Includes an Uno, breadboard, resistors, LEDs, RGB LEDs, buttons, switches, knobs, light, temperature and distance sensors, buzzers, servos, motors and drivers.
- **Code**: a small, safe hardware language with colours, line numbers and marked errors. Export a real Arduino sketch.
- **Move**: join parts with hinges, swing them to check the pivot, and animate up to six hinges on a keyframe timeline. Export a GIF.
- **Test**: Run all tests proves wiring, code, the machine and the rover, then shows the evidence and your own checks in one report. Machines run with rigid-body physics in the full runtime. The rover drives a top-down arena you can rearrange.
- **Make**: every file in one place: STL, 3MF, STEP, Arduino sketch, URDF robot, GIF, and a build sheet with a shopping list, print list, pins and wiring, as a web page or PDF.
- **Learn**: eight courses with 30 checkpoints, each checked against your real project.

## Make it yours

- Daylight, Midnight, Candy and High-contrast themes, any accent colour, and
  per-colour custom themes with a live contrast check.
- Text size from 80% to 150% and a reduced-motion setting.
- Export a theme file and import it on another computer or in the web studio.

## Your work is safe

- Autosave, crash recovery, 100 steps of undo/redo and saved versions you can
  restore.
- Optional free cloud space (100 projects, 25 MB) with conflict protection: if
  another device changed a project, Sparky keeps both versions instead of
  overwriting one.
- Account dashboard: profile, theme sync, authenticator app sign-in with
  recovery codes, export all your data, delete your cloud data.
- Optional donations through Razorpay. Sparky stays free; a donation never
  unlocks features.

## Good to know

- Circuit and rover simulations are teaching models. They do not prove real
  wiring or a real robot is safe; each screen says what its model leaves out.
- The rover model is kinematic: no wheel slip, inertia, motor lag or sensor
  noise.

## Still needed before release

- Hosting the cloud service, the downloads and a real payment test (needs the owner's keys and a host).
- Testing on real boards, a real Windows PC and with real learners, and Apple notarisation.
