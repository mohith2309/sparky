# Obstacle-avoiding rover — shared native/web contract

Status: in development. Both clients must implement exactly these rules so the
same project produces the same trajectory (parity test compares them).

## 1. Hardware language additions

Existing commands are unchanged: `read analog A0 into x`, `write D2 high|low`,
`servo D9 to <expr>`, `pwm D5 to <expr>`, `set x to <expr>`. Comments start
with `#`; blank lines are ignored; leading indentation is ignored.

### `read distance D<trig> D<echo> into <name>`

- Pins `D0`–`D13`; TRIG and ECHO must differ (`Use two different pins for TRIG and ECHO.`).
- Simulate the circuit with the current outputs (like `read analog`); it must be
  safe to run (`Fix the circuit errors before running code.`).
- Find the first `distance_sensor` (component order) whose TRIG net contains Uno
  pin `D<trig>` and whose ECHO net contains Uno pin `D<echo>`. None:
  `No distance sensor has TRIG on D7 and ECHO on D8.` Found but not powered:
  `Power the distance sensor: VCC to 5V and GND to GND.`
- Raw distance in mm = sensor override (rover arena) if given for that sensor id,
  else `properties.value` (default 100).
- Variable value in **centimetres**: `floor(clamp(mm, 20, 4000) + 0.5) / 10`
  (use floor(x+0.5), never Python's banker's `round`).

### Blocks: `if <expr> <op> <expr>` … `else` … `end`

- Line regex: `^if (.+?) (<=|>=|==|!=|<|>) (.+)$` (spaces around the operator
  required). No match: `Write a comparison like: if gap < 30`.
- `else` and `end` are whole lines. Nesting depth ≤ 8
  (`Blocks can nest up to 8 levels.`). Errors, all prefixed `Line N: `:
  - `else` with no open `if`: `'else' needs an 'if' above it.`
  - a second `else`: `An 'if' can only have one 'else'.`
  - `end` with no open `if`: `'end' has no matching 'if'.`
  - unclosed `if` (N = that if's line): `Close this 'if' with 'end'.`
- Structure AND the syntax of every command/expression on every line (taken or
  not) are validated before anything runs. Expression syntax = numbers,
  variable names, `+ - * /`, unary `+ -`, parentheses, ≤ 50 tokens/nodes.
  Unknown variables are only detected when an expression is evaluated.
- Execution: a false condition jumps to the statement after its `else`, or to its
  `end`. Reaching `else` from the true branch jumps to its `end`. `end` is a no-op.
- Trace: every executed command **including `if` lines** appends
  `{line, command, variables}`; `else`/`end` are not traced. Limit 500 traced
  commands per run (existing message).
- Pin rules (static, all lines): TRIG/ECHO pins of any `read distance` cannot be
  used by `write`, `pwm` or `servo` (`Distance sensor pins cannot also be outputs.`).
  Existing servo/PWM rules unchanged.
- Each run (one Arduino `loop()`) starts with no variables.
- Order of checks: structure and syntax (compile) → pin rules → execution.

## 2. Arena settings: `extensions.rover`

```json
{"leftMotorId": "motorL", "rightMotorId": "motorR", "sensorId": "sonar",
 "arena": {"width": 2000, "height": 1400},
 "start": {"x": 250, "y": 700, "heading": 0},
 "obstacles": [{"x": 900, "y": 450, "width": 200, "height": 500}],
 "radius": 90, "wheelBase": 140, "maxSpeed": 250, "duration": 20}
```

Validation (reject unknown keys at every level; numbers finite):
- ids optional; when present a portable id (`[A-Za-z0-9_-]{1,100}`, not
  `__proto__`/`prototype`/`constructor`). Stale ids are allowed.
- arena width/height 500–10000; radius 30–300; wheelBase 50–600;
  maxSpeed 50–1000 (mm/s at speed 1); duration 1–60 s.
- start.x in [radius, width−radius], start.y in [radius, height−radius],
  heading −360…360 (degrees, counter-clockwise from +x).
- obstacles ≤ 40; each `{x, y, width, height}` with x, y ≥ 0, width/height
  10–5000, x+width ≤ arena width, y+height ≤ arena height. (x, y) is the
  minimum corner.
- Coordinates are mathematical: +y is up. Renderers flip y for screens.

Resolution: left/right motor = the configured id if it names a `motor`, else
the first/second `motor` in component order; sensor = configured id if it names
a `distance_sensor`, else the first one. Missing defaults use the values above
(obstacles default `[]`). Fewer than two motors: `Add two DC motors for the
rover's wheels.`; no sensor is allowed (reading stays at its property value).

## 3. Simulation (deterministic)

Constants: `CONTROL_DT = 0.1` s, `SUBSTEPS = 5` (dt = 0.02 s),
rays at heading + (−7.5°, 0°, +7.5°), `SENSOR_MAX = 4000` mm.

```
steps = floor(duration * 10 + 0.5)    # integer
state: x, y (mm), th = heading in radians, path = 0, collisions = 0, contact = false
frames = [frame(t=0, reading=sense(state), left=0, right=0)]
for k in 0 … steps-1:
  reading = sense(state)
  outcome = run(project, sensors={sensorId: reading})   # errors stop the run
  left  = outcome.circuit.components[leftId].speed  (missing → 0)
  right = outcome.circuit.components[rightId].speed (missing → 0)
  vl = left * maxSpeed; vr = right * maxSpeed
  v = (vl + vr) / 2;  w = (vr - vl) / wheelBase      # rad/s, CCW positive
  repeat SUBSTEPS:
    mid = th + w*dt/2
    nx = x + v*cos(mid)*dt;  ny = y + v*sin(mid)*dt;  nth = th + w*dt
    if collides(nx, ny):
       th = nth
       if not contact: collisions += 1; events.push({t, x, y}); contact = true
         (t = k*0.1 + (substep+1)*0.02)
    else:
       path += hypot(nx-x, ny-y); x, y, th = nx, ny, nth; contact = false
  frames.push(frame(t=(k+1)*0.1, reading, left, right))
```

- `frame = {t, x, y, heading (degrees), reading (mm), left, right}`.
- `collides(x, y)`: `x−r < 0 or x+r > W or y−r < 0 or y+r > H`, or for any
  obstacle the closest point of the rectangle to (x, y) is at distance `< r`.
- `sense`: origin = (x + r·cos th, y + r·sin th). For each ray, distance to the
  arena wall exit and to each obstacle (slab ray/AABB test, hits at t ≥ 0; an
  origin inside a box gives 0). Reading = min over rays and surfaces, clamped
  to [0, 4000].
- Result: `{model: 'kinematic-rover', frames, collisions, events, path,
  final: {x, y, heading}, steps}`.

### Rover tests (`robot.tests`)

- `{"name": "…", "kind": "rover_no_collision"}` passes when `collisions == 0`.
- `{"name": "…", "kind": "rover_travel", "minimum": 1500}` passes when
  `path >= minimum` (minimum 0–100000 mm).
- Neither has `jointId`. Angle checks ignore rover kinds and vice versa.

Model limits shown to learners: kinematic only — no wheel slip, inertia, motor
lag, battery sag, sensor noise, echoes or beam width beyond three rays.

## 4. Course `rover` (data in `sparky/maker/course_data.json`)

Steps: `shape` (≥ 3 solids: chassis + two wheels), `drive-wire` (two powered
motor drivers, each with IN1/IN2/EN on Uno digital pins and OUT1/OUT2 on the two
terminals of a distinct motor), `sonar-wire` (a powered distance sensor with
TRIG and ECHO on two different Uno digital pins), `sense-code` (a successful
run whose trace contains a `read distance` command), `avoid` (a rover run of
the current circuit/code/settings with 0 collisions, path ≥ 1500 mm, code
containing an `if`, and the project saved).

Starter (`starter: "rover"`): chassis and wheels, Uno, two drivers and motors
fully wired, distance sensor placed but unwired, drive-forward-only code, the
arena and both rover tests. Template/fixture
`tests/fixtures/obstacle-rover.sparkmaker` is the complete working rover.

## 5. Arduino export (native)

`read distance` → `gap = sparkyDistanceCm(7, 8);` with a `pulseIn` helper
(30 ms timeout → 400 cm, constrained 2–400 cm), `pinMode(trig, OUTPUT)` and
`pinMode(echo, INPUT)` in setup. Blocks export as C++ `if ((a) < (b)) {`,
`} else {`, `}`.
