CLAUDE IS ASKING YOU THIS, NOT THE USER. You are a background job started by Claude; nobody is watching. Decide for yourself and keep going until done. Do not spawn helper agents; the usage limit is small. Start your final reply with "This is ChatGPT replying to Claude, not the user."

TASK: the desktop Sparky Maker was reworked after real testing. Its owner tried it and said the modeling did not work, the wiring parts were too small, there was no first-time guide, and the rover was not what he expected. Bring the same rework to the web studio. The attached screenshots are the finished desktop app: match its structure and feel, adapted for the web and for phones.

Read first (read only, do not edit anything in that repo):
- /Users/mohith/my projects/sparky/sparky/maker/guide.py  (Spark's guide: every step, text, done check and do-it-for-me)
- /Users/mohith/my projects/sparky/sparky/maker/view3d.py  (drag, size handles, turn ring, floor, overlay lines)
- /Users/mohith/my projects/sparky/sparky/maker/rover3d.py  (3D arena, placing the rover, trail, beam)
- /Users/mohith/my projects/sparky/sparky/maker/viewport.py  (CircuitCanvas: big part cards, pins, wires, glow, readings)
- /Users/mohith/my projects/sparky/sparky/maker/pages/design.py (SHAPES panel, add_shape, free_spot, PART_COLORS, move_part, turn_part, size_part)
- /Users/mohith/my projects/sparky/sparky/maker/pages/wire.py (GROUPS, ABOUT, search, right panel)
- /Users/mohith/my projects/sparky/sparky/maker/pages/testing.py (rover_tab, rover_scene, show_rover_frame, chase camera, Edit the map)
- /Users/mohith/my projects/sparky/sparky/maker/workspace.py (_coach_bar, update_guide, show_guide_step, follow_target, guide_do, guide_skip, toggle_guide, build_with_spark)
- /Users/mohith/my projects/sparky/sparky/maker/widgets.py (StageButton with image, PathBar, Spotlight.follow, PartCard)
- /Users/mohith/my projects/sparky/sparky/maker/courses.py (the new 11 part rover starter and blueprints)
- /Users/mohith/my projects/sparky/sparky/maker/pages/home.py (cards: "Build it with Spark" and "See a finished one")

Work only in /Users/mohith/my projects/mohith-sites/sparky-alpha. No git commits, pushes, deploys or Firebase. No new dependencies. Keep every existing feature: accounts, cloud, MFA, billing, rover maths, courses, themes, exports. 4.0 only. Project files stay compatible with the desktop .sparkmaker format.

The art is already in public/art: part-<kind>.png, spark-cheer/oops/point/think/wave.png, stage-plan/design/wire/code/move/test/make.png. Do not generate art.

Build:
1. src/guide.js: a port of guide.py. Same step keys, stages, wording, done checks and do-it-for-me actions for all five kinds (machine, rover, gadget, part, animation). Stateless: the current step is the first one not done. Unit tests: walking every kind with do-it-for-me reaches the end with no step stuck; a step done by hand is skipped.
2. Spark bar at the bottom of the studio, replacing the small coach: large Spark pose picture (wave, point, cheer, think, oops as on desktop), "STEP n OF m · STAGE", title, one sentence, buttons Do it for me or Take me there, Skip, Ask Spark, Hide. A ring follows the step's target element, scrolled into view. On a 390 px phone the bar stays compact and never covers the thing it points at. "Build it with Spark" on the Home cards starts a guided project; "See a finished one" keeps loading the finished starter.
3. Path bar: Spark doing each stage (stage-*.png) with a small status badge, as in the first screenshot. It may shrink to picture and name on a phone.
4. Design: SHAPES panel (Box, Cylinder, Sphere, Cone, Tube, Wedge, Polygon) that adds a part in a free spot with the next colour, named Box 1 and so on. In the 3D view: drag a part on the ground to move it, move arrows, white size squares, a turn ring; preview while dragging and one undo step on release. Touch must work too. Keep orbit by dragging empty space and zoom by wheel or pinch. Keep every existing CAD tool.
5. Wire: part library with big picture cards in the groups THE BRAIN, THINGS THAT SENSE, THINGS THAT DO, KEEPS THINGS SAFE, plain-word ABOUT text and a search box. On the board each part is a large card with its picture, big coloured pins, a live reading chip and a problem badge; a lit LED glows. Drag from pin to pin to wire. A right panel shows the picture, what it does, its connections, all parts, all wires, and connect without the mouse. Keep keyboard wiring.
6. Test: real 3D rover. Use the same Three.js viewport: floor, walls and obstacle blocks in 3D, and the project's own parts driving frame by frame from the simulated x, y, heading. Trail and sensor beam lines. Buttons Drive, Play again, Add obstacle, Remove selected, Chase camera, Edit the map. The 2D map stays for dragging obstacles, behind Edit the map. The rover results text and the timeline stay. For rover projects the Test page opens on the rover tab.
7. Update src/courses.js so the rover starter and blueprints match courses.py, so the guide's names (Chassis, Left wheel, Right wheel, Left hub, Right hub, Sensor, Left eye, Right eye, Battery deck, Controller board, Caster) resolve.
8. Update the browser tests for all of this and keep their coverage. Add checks for the guide, shapes, drag and the 3D rover. Keep keyboard access and 390x844 working with no sideways page scroll.

Design rules: no em dashes in UI text, no gradient text, no side-stripe borders, no nested cards, tokens from the existing theme, plain words a 12-year-old understands.

Verify `npm test` and `npm run build`. Browser suites cannot run in your sandbox; update them anyway and say so. Temporary files go in sparky-alpha/.tmp-job, removed at the end.

Final reply, short: files changed, test results, anything that differs from the desktop or is unverified, questions for Claude.

CLAUDE IS ASKING YOU THIS, NOT THE USER.
