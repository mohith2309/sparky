# Shared project format additions (2026-11-01)

Three additions to the `sparky-maker` project format (schema version stays 1). Desktop (`sparky/maker/`) and web (`mohith-sites/sparky-alpha/src/`) must both accept, validate, build and simulate these exactly as written here. Projects that don't use them are unchanged. A project that uses them fails validation in an older client.

## 1. CAD: regular polygon sketch shape

A sketch entity may now be:

```json
{"id": "<safe id>", "type": "polygon", "x": 0, "y": 0, "radius": 20, "sides": 6}
```

- `x` and `y` follow the same rules as for the other shapes. They give the polygon's centre in the sketch plane.
- `radius` is the distance from the centre to each corner (the circumradius). It must be a finite number from 0.01 to 10000.
- `sides` must be an integer (not a bool, not a float) from 3 to 12.
- Corner `i`, for `i` from 0 to `sides - 1`, sits at angle `2*pi*i/sides` from the +x axis of the sketch plane, counter-clockwise. That puts the first corner at `(x + radius, y)`. The plane mapping (XY/XZ/YZ) and the extrusion are the same as for rectangles and circles.
- Dimension constraints may target `x`, `y` and `radius` on a polygon. `sides` cannot be constrained.
- The cross-section area is `sides / 2 * radius^2 * sin(2*pi/sides)`, so the volume of an extrusion is that area times `depth`.
- Desktop uses CadQuery `Workplane.polygon(sides, 2*radius)`, which puts its first corner at angle 0. The mesh fallback uses the same corners. The web can use Manifold `CrossSection.circle(radius, sides)`, which also starts at angle 0 and goes counter-clockwise.

## 2. Circuits: light sensor (LDR)

A new component kind:

```json
{"id": "...", "kind": "photoresistor", "name": "Light sensor", "position": [x, y], "properties": {"value": 0.5}}
```

- Display name: "Light sensor (LDR)". Pins: `["1", "2"]`. Default properties: `{"value": 0.5}`.
- `value` is the light level from 0 (dark) to 1 (bright). It is validated like other `value` properties, and the simulator clamps it to 0..1.
- The simulator treats it as a resistor between pins 1 and 2 with resistance `R = 10 ** (6 - 3 * value)` ohms. That is 1 MΩ in the dark, about 31.6 kΩ at 0.5 and 1 kΩ in bright light. This is a teaching model, not a datasheet curve.
- The component's simulation state reports `light` (the clamped value) and `resistance` (R in ohms).
- Typical use: a voltage divider (5V → LDR → A0 → 10 kΩ resistor → GND), then `read analog A0 into light` in Maker code. No language change is needed.
- UI label for the value field: "Light level (0 dark – 1 bright)", with a range of 0 to 1.

## 3. Animation: several hinges and multiple keyframes

`extensions.animation` keeps every existing field (`jointId`, `duration`, `start`, `end`), still required and validated exactly as before. Two optional fields are added:

- `easing`: `"linear"` (the default when missing) or `"smooth"`.
- `tracks`: a list of 1 to 6 tracks.
  - Each track is `{"jointId": "<existing hinge id>", "keyframes": [{"time": t, "angle": a}, ...]}`.
  - Each `jointId` is a hinge, and is unique across tracks.
  - Each track has 2 to 16 keyframes. `time` is a finite number in seconds with strictly increasing values. The first time is exactly 0 and the last time equals `duration` (within 1e-9). `angle` is a finite number from -360 to 360.
  - When `tracks` is present, `jointId` must equal `tracks[0].jointId`, `start` must equal `tracks[0].keyframes[0].angle`, and `end` must equal the last keyframe angle of `tracks[0]`. That way an older client still shows a sensible single-hinge version.

Posing at fraction `f` (0..1, clamped) works like this:

1. Take `t = f * duration`.
2. With no `tracks`, there is one implicit track for `jointId` with keyframes `(0, start)` and `(duration, end)`.
3. For each track, find the keyframes `k` and `k+1` with `time_k <= t <= time_{k+1}`. Use the last segment when `t == duration`.
4. Compute `u = (t - time_k) / (time_{k+1} - time_k)`.
5. If `easing` is `"smooth"`, replace `u` with `u*u*(3 - 2*u)`.
6. The hinge angle is `angle_k + (angle_{k+1} - angle_k) * u`. Then clamp it to the joint's `limits`, exactly as today.

Hinges without a track stay at 0°. Child parts follow their parent hinges, as today.

## 4. Real CAD: freeform outlines, revolve, fillet, chamfer, shell, holes (2026-11-02)

### Freeform outline (sketch entity)

```json
{"id": "<safe id>", "type": "profile", "points": [[0, 0], [40, 0], [40, 10], [10, 10], [10, 30], [0, 30]]}
```

- `points` holds 3 to 200 corners in sketch coordinates, each a pair of finite numbers within ±100000. Either winding order is allowed.
- The outline must be a **simple polygon**:
  - No point may repeat the one before it, including the last point against the first.
  - No corner may fold straight back on itself (collinear with its neighbours and reversing direction).
  - The signed area must not be zero (|area| ≥ 1e-6).
  - No two non-adjacent edges may cross or touch.
  - The orientation test uses a 1e-9 tolerance. See `outline()` in `sparky/maker/project.py`.
- It has no `x` or `y`, and it can't be the target of a dimension constraint.
- Area is the shoelace formula, so an extrusion's volume is |area| × depth.
- Desktop: CadQuery `polyline(points).close()`. The no-engine fallback ear-clips the caps.

### Revolve (solid operation)

```json
{"id": "...", "name": "...", "operation": "revolve", "sketchId": "...", "angle": 90, "axis": "Y", "position": [0,0,0], "rotation": [0,0,0], "color": "#d97757"}
```

- `angle` is a number from 1 to 360. `axis` is `"X"` or `"Y"`: the sketch's own axis through its origin.
- Every entity of the sketch must stay on one side of the axis, judged by its extent along the other sketch coordinate. Touching the axis is allowed; crossing it, or sitting entirely on it, is not.
- Rotation is right-handed about the axis direction. With sketch coordinates (u, v) and w along the sketch normal (XY → normal +Z, XZ → normal −Y, YZ → normal +X, mapped to the world exactly as for extrusions), a point at angle θ is:
  - Y axis: (u·cosθ, v, −u·sinθ)
  - X axis: (u, v·cosθ, v·sinθ)
- Volume is Pappus' theorem: area × |centroid distance from the axis| × angle in radians.
- The part's own `position` and `rotation` then apply as for extrusions.
- Desktop: CadQuery `revolve(angle, (0,0,0), axis)`. The fallback mesh uses 48 steps per full turn.

### Fillet, chamfer, shell (solid operations on one earlier part)

```json
{"id": "...", "name": "Rounded Box", "operation": "fillet",  "operands": ["<earlier part>"], "radius": 3, "edges": "vertical", ...}
{"id": "...", "name": "Bevelled Box", "operation": "chamfer", "operands": ["<earlier part>"], "radius": 3, "edges": "all", ...}
{"id": "...", "name": "Hollow Box",  "operation": "shell",   "operands": ["<earlier part>"], "thickness": 2, "openFace": "top", ...}
```

- `operands` holds exactly one part built earlier. Like a boolean operand, the original is hidden and kept as history.
- `radius` (the fillet radius or chamfer size) and `thickness` are numbers from 0.01 to 1000.
- `edges` uses **world** axes on the posed part:
  - `all`: every edge
  - `vertical`: edges parallel to Z
  - `top`: edges at the part's highest Z
  - `bottom`: edges at its lowest Z
- `openFace` (`top` or `bottom`) is the face at the highest or lowest Z that a shell removes. The walls go inward by `thickness`.
- These operations need a B-rep CAD kernel. The desktop builds them exactly with OpenCascade.
- A client without a B-rep kernel must still **accept and validate** them. It shows the original part and says plainly that the rounded, bevelled or hollow shape is exact only in the desktop app. It must not report that part's volume or clearance as exact.

### Drilled hole (no new format)

"Drill a hole" uses only existing operations:

1. A circle sketch on XY at (x, y) with radius d/2, named "Hole cutter".
2. An extrusion by length L at position z0.
3. A `cut` of the base by that cutter, named "Drilled <base name>".

- **Through hole** (depth 0): L = (top − bottom) + 2, z0 = bottom − 1.
- **Blind hole** of depth D: L = D, z0 = top − D.
- top and bottom are the base part's world Z bounds.

### Shared fixture

`tests/fixtures/real-cad.sparkmaker` with `real-cad.expected.json`.

## 5. Circuit parts, round 2 (2026-11-02)

Three new component kinds. They follow the same validation as the other components.

- **`temperature_sensor`**: "Temperature sensor".
  - Pins `["VCC", "OUT", "GND"]`, default `{"value": 25}` (°C).
  - It is powered when both VCC and GND sit on nets with a known supply voltage (board pins) and VCC − GND ≥ 2.7 V.
  - When powered, OUT is a 0.5 V + 0.01 V × clamp(value, −40, 125) source referenced to GND, through 100 Ω. As a solver branch that is (OUT, GND, 100 Ω, drop).
  - When unpowered, OUT is left floating, so reading it is the usual floating-pin error, and the part gets a warning.
  - State: `temperature` (clamped), `powered`, and `voltage` (OUT, or null when unpowered).
  - UI: "Temperature (°C)", range −40 to 125.
- **`rgb_led`**: "RGB LED", common cathode.
  - Pins `["R", "G", "B", "K"]`.
  - Each colour is its own diode from that pin to K, solved with the same active-set rule and 10 Ω on-resistance as the LED. Forward voltages are R 2.0 V, G 3.0 V and B 3.0 V.
  - State: `channels` {R, G, B: {lit, currentMA}} (lit when the current is above 0.5 mA) and `lit` (any channel).
  - Each channel over 25 mA raises an error. K not connected raises a warning.
- **`switch`**: "Slide switch", SPDT.
  - Pins `["COM", "A", "B"]`, default `{"pressed": false}`.
  - COM is joined to A, or to B when `pressed` is true, like a closed button.
  - State: `position` ("A" or "B").
  - UI: a "Switched to B" checkbox.

Desktop-only additions with no format change: the URDF export writes a ROS `<transmission>` (SimpleTransmission, PositionJointInterface, reduction 1) for each servo-driven hinge, and the Animate page can export the animation as a looping GIF.

## 6. Patterns and mirrors (2026-11-05)

Two solid operations on one earlier part. Like the other features, the original is hidden and kept as history, and the part's own `position` and `rotation` apply afterwards.

```json
{"id": "...", "name": "Patterned Box", "operation": "pattern", "operands": ["<earlier part>"], "pattern": "linear", "count": 4, "offset": [15, 0, 0], ...}
{"id": "...", "name": "Patterned Pin", "operation": "pattern", "operands": ["<earlier part>"], "pattern": "circular", "count": 6, "axis": "Z", "angle": 360, ...}
{"id": "...", "name": "Mirrored Slab", "operation": "mirror",  "operands": ["<earlier part>"], "plane": "YZ", ...}
```

- `count` is an integer (not a bool or float) from 2 to 32. It includes the original.
- **Linear:** `offset` is a world vector in mm (each value within ±100000, not all zero). Copy `i` (0 to count − 1) is the posed operand moved by `i × offset`.
- **Circular:** `axis` is the world `X`, `Y` or `Z` axis through the origin, and `angle` is a number from 1 to 360. The step between copies is `angle / count` when `angle` is exactly 360, otherwise `angle / (count − 1)`, so a partial pattern ends on its angle. Copy `i` is the posed operand turned by `i × step`, right-handed about the axis (about X, +Y turns towards +Z).
- **Mirror:** `plane` is the world `XY`, `XZ` or `YZ` plane through the origin. The result is the operand **plus** its reflection, joined (YZ flips X, XZ flips Y, XY flips Z).
- The copies are joined with a union, so overlaps count once. Copies that don't touch stay as separate bodies of one part.
- Desktop: OpenCascade unions of `translate`/`rotate` copies, and `mirror(plane, (0,0,0), union=True)`. Without the CAD engine the desktop refuses these, as it does booleans. The web can build them exactly with Manifold transforms and union.
- Shared fixture: `tests/fixtures/patterns.sparkmaker` with `patterns.expected.json` (exact volumes, and bounds within 0.01 mm).

## 7. Curved outlines, sketch rules, picked edges, imported parts (2026-11-07)

### Arcs: `bulges` on a `profile`

Optional list, one number per edge (edge i runs from point i to point i+1, wrapping round). 0 is straight. A bulge is tan(sweep / 4), from −8 to 8: 1 is a half circle, and a positive bulge sweeps counter-clockwise, so it curves to the right of the direction of travel. At most 60 edges may be curved.

- Validity: the corners must be a simple polygon, and so must the outline with each arc followed in steps of at most π/4.
- Exact signed area = shoelace of the corners + Σ sign(bulge) · r²/2 · (θ − sin θ), with θ = 4·atan|bulge| and r = chord / (2 sin(θ/2)).
- Meshes follow each arc in steps of at most π/24. See `arc_points`, `outline_ring` and `outline_area` in `sparky/maker/project.py`.

### Rules: more kinds in `sketch.constraints`, for outlines only

`{"entityId": id, "kind": K, "edge": i}` for K `horizontal` or `vertical`; add `"value": mm` (0.01 to 100000) for `length`; add `"other": j` (a different edge) for `equal`, `parallel` or `perpendicular`. Lengths and directions use each edge's chord. Every rule's residual must be within 1e-6 mm when a project is validated (`residual` in `sparky/maker/constraints.py`, including the scale used for parallel and perpendicular). A client that cannot solve rules must still check and keep them, and must say so if an edit removes them.

`{"kind": "angle", "edge": i, "other": j, "value": degrees}` (above 0, below 180) holds the turn between two edges, either way round. See `residual`.

### Smooth outlines: `"smooth": true` on a `profile`

A spline through every corner, with 3 to 60 points. It cannot be combined with `bulges`. Every client uses the same curve: uniform closed Catmull-Rom, 12 straight pieces per span (`smooth_ring` in `project.py`), so sizes agree exactly; area is the shoelace of those pieces. Validity also checks the curve at 4 pieces per span.

### Picked edges

Besides the four names, a fillet or chamfer's `edges` may be `{"near": [[x, y, z], ...]}`, 1 to 64 points: for each point, the part's edge whose midpoint is nearest, within 0.5 mm, otherwise the build fails with a message asking to pick again. Clients without a B-rep kernel accept and validate it.

### Imported parts: `operation: "import"`

`{"operation": "import", "source": "bracket.stl", "mesh": {"vertices": [x, y, z, ...], "triangles": [a, b, c, ...]}, "step": "<base64>", position, rotation, color}`.

- At most 20000 triangles. Coordinates within ±100000. Indices must exist. `step` is optional, base64, at most 4,000,000 characters.
- Every client draws, places, measures and prints the mesh. Mesh volume is the signed tetrahedron sum, absolute value.
- Only a part with `step`, on a client with a CAD kernel, can be an operand. Otherwise using it as an operand fails with a plain message.

Shared fixture: `tests/fixtures/curves.sparkmaker` with `curves.expected.json`.

## 8. Waiting in code, and the First light plan (desktop 4.0, 20 Nov 2026)

- New command `wait <seconds>`: more than 0 and at most 10 seconds, and at most 30 seconds of waiting in one loop. The runner records what every pin looked like at each wait (`frames`, `loopSeconds`), so a blink can be played back. The Arduino export writes `delay(<milliseconds>);`.
- `extensions.plan.firstLight` (optional, true or false) marks the 5-minute first-run build. Guides use their eight-step First light list for it.
- The web studio reads `wait` (same frames and `delay()` export) and accepts the First light flag since 20 Nov. Its First light guide is not built yet.
- `extensions.buildDay` (optional): `{"done": [...], "wires": [...]}`. `done` holds Build day steps ticked after doing them for real (`print`, `get`, `wire`, `code`, `power`, each at most once); `wires` holds wire ids ticked while wiring the real board (at most 400, each once). Both apps validate it; only the desktop shows Build day so far.
