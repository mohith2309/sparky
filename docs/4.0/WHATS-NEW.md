# What's new in Sparky 4.0 — Maker

Status: private alpha. Not released. This page describes what is built and
tested today; anything still in progress is listed at the end.

## One project, one path

Every project now moves along one path: **Plan, Design, Wire, Code, Move, Test, Make**. The path sits at the top of the window, shows real status for each stage, and is how you get around. A `.sparkmaker` file holds it all, and the desktop app and the web studio open the same file.

- **Plan**: say what you are making. The path changes to fit: a printed part skips the circuit, a gadget skips the 3D parts. Your own checks come back on the Test page.
- **Spark**: your guide from the first step to the last. Pick "Build it with Spark" and Spark stands at the bottom of the window, says what to do next, puts a ring round the exact control and cheers when it is done. Every kind of project has its own steps: 23 for a machine, 18 for a rover, 14 for a gadget, 10 for an animation, 6 for a printed part. Press Do it for me on any step you want to skip past. Spark watches your real project, so work you do your own way moves the guide on too. A running course lives in the same bar.
- **Design**: pick a shape and it lands beside your other parts in the next colour. Drag a part to move it, drag the white squares to change its size, drag the arrows to lift it and the round button to turn it, each with a live number and one undo. Turned parts keep their handles. Then real CAD: sketch outlines with straight edges, true arcs of an exact radius or smooth spline curves, rules like horizontal, equal or square, round and bevel picked edges, hollow, holes, patterns, mirrors, joins and cuts, and STL or STEP import.
- **Wire**: big picture cards in plain groups (the brain, things that sense, things that do, keeps things safe), each with a line about what it does, and a search box. On the board every part is a large card with its picture and big coloured pins. LEDs glow, servos turn, knobs point and problems show on the part. Drag pin to pin. Tidy up lines every part up when a board gets crowded.
- **Code**: a small, safe hardware language with colours, line numbers and marked errors. Export a real Arduino sketch.
- **Move**: join parts with hinges, swing them to check the pivot, and animate up to six hinges on a keyframe timeline. Export a GIF.
- **Test**: Run all tests proves wiring, code, the machine and the rover, then shows the evidence and your own checks in one report. The rover drives in real 3D: your own parts roll round a walled arena past solid blocks, with the trail and the sensor beam drawn on the floor and a chase camera that follows it. Click a block to remove it, or open the map to drag obstacles. Machines run with rigid-body physics in the full runtime. The rover drives a top-down arena you can rearrange.
- **Make**: every file in one place: STL, 3MF, STEP, Arduino sketch, URDF robot, GIF, and a build sheet with a shopping list, print list, pins and wiring, as a web page or PDF.
- **Learn**: eight courses with 30 checkpoints, each checked against your real project.

## Never lost

- Home asks "What will you make?" with five big pictures, each with its level and how long it takes. The first time, Spark offers a light that blinks in 5 minutes.
- Your work saves itself as you go. There is no Save button to forget; "Save a copy" and earlier versions are in the menu.
- Spark has three modes: Guide me, Hints only and Quiet. Every message comes from Spark, never a pop-up over your work.
- The path shows only the steps your project needs, and how many are done.
- Buttons use kid words, with the real engineering word when you point at them.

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
