# Circuit and motor integration checkpoint

2026-10-26. Private development only; nothing pushed or deployed.

The existing circuits worker was resumed, implemented the single-channel motor driver and tests, then hit its usage limit. Root reviewed the saved files and completed project-schema, controller, UI and export integration. CAD was not resumed while the worker limit remained active.

## Working behavior

- Native and web component catalogs include the same eight-pin motor driver: VCC, VM, GND, IN1, IN2, EN, OUT1 and OUT2. The native JSON schema matches the runtime catalog.
- Circuit simulation resolves actual connected nets before driver outputs: forward, reverse, averaged PWM, equal-input braking and high-impedance coasting. Missing power/control wiring stops the command; conflicting outputs and direct GPIO motor power report errors. Independent two-wheel circuits are order-independent.
- `pwm D5 to knob` uses a bounded 0–1 expression, quantized to 8-bit duty, with matching native/web results. Unsupported PWM pins, servo/output reuse and Uno servo timer conflicts are rejected. Arduino export generates `analogWrite` and refuses circuit errors.
- Browser Code/Test views display driver mode, duty, motor voltage/current and normalized command. The native Code view also includes circuit readings. Browser Wire properties have a connected-wire list with explicit Disconnect buttons, so connections behind component boxes remain editable.
- `tests/fixtures/motor-driver.sparkmaker` is a real editable Uno/knob/driver/motor project that imports into both clients.

## Evidence

- Native full maker/circuit/UI/tour suite: 56 passed in 12.857 seconds, including actual CadQuery and MuJoCo checks. One subsequent native UI regression also passed: forward/reverse motor readings appear in the Code view. Total current native tests: 57, with the new UI case run separately.
- Web `npm test`: 20 passed. Browser HTTP/WebGL walkthrough passed imported motor control, reverse PWM, explicit ground-wire disconnection stopping the motor, undo restoring it, and the existing assembly/course/theme/account/MFA/injected-donation flows. No page errors; no real payment.
- Motor and appearance screenshots inspected at `/tmp/sparky-account-browser/motor-code.png` and `/tmp/sparky-account-browser/appearance.png`. The offscreen skip-link clipping issue is fixed; keyboard-focus retention checks still pass.
- Production build passed: initial JS 110.59 KB / 38.93 KB gzip, on-demand viewport 552.69 KB / 137.99 KB gzip.
- Generated motor sketch compiled for `arduino:avr:uno` with the installed Arduino IDE CLI: 2,616 bytes flash, 50 bytes RAM. Source/log/build are under `/tmp/sparky4-motor-compile`. No upload or real motor/hardware test occurred.

The PWM pin/resolution contract follows [Arduino's PWM documentation](https://support.arduino.cc/hc/en-us/articles/9350537961500-Use-PWM-output-with-Arduino). Timer exclusions follow the [Servo timer selection](https://github.com/arduino-libraries/Servo/blob/master/src/avr/ServoTimers.h) and [Servo library constraints](https://github.com/arduino-libraries/Servo/blob/master/src/Servo.h).

## Remaining

This is an ideal 5 V teaching driver with resistive current and normalized signed speed, not a transistor-level driver or physical motor model. There is no inertia, back-EMF, torque, heat, battery sag or stopping-distance prediction. Continuous wheel/joint mapping, distance-sensor controller commands, obstacle scenarios, an integrated rover course and physical/hardware validation remain. Native cloud UI, wider CAD tools, full browser physics, protected deployment and the final Codex Security scan remain part of the full 4.0 scope.
