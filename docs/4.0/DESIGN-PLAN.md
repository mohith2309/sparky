# Sparky 4.0 design plan: the whole workflow

Proposal by Claude, 10 Nov 2026. **Not approved by Mohith yet. Nothing in this file is built.**
No code was changed to write it.

It builds on two files that stay in force:

- `WORKFLOW.md`: the path (Plan, Design, Wire, Code, Move, Test, Make) and its rules stay.
- `docs/DESIGN.md`: the colours, fonts and clay art stay.

What I looked at: WORKFLOW, REQUIREMENTS, WHATS-NEW, PROGRESS, DESIGN, the clay art, and a screenshot of the Design page from 6 Nov.
The 7 Nov rework came after that screenshot. So some problems below may already be better. Those say **check**.

---

## The six big moves

1. **A real start.** Home asks "What will you make?". A first run takes a new kid to a blinking light in 5 minutes.
2. **One frame for every page.** A kid learns the layout once and it never moves.
3. **Starter tools first.** The full set is one click away.
4. **Kid words on top, real words on hover.**
5. **Spark is one bar with three modes.** It helps and it never traps anyone.
6. **Make ends with a real thing.** Print, wire, send the code, first power-on checks.

And one small rule that changes a lot: **one main button per screen.**

---

## 1. Who it is for, and the promise

- **For:** kids about 9 to 14 who want to make a real thing. Also the parent or teacher sitting next to them.
- **Promise:** from an idea to a real thing you can hold, with Spark beside you.
- **Two numbers we design for:**
  - First win in under 5 minutes.
  - A real thing in under a weekend.
- **No kit needed to start.** Everything can be finished and proven on screen. Real parts are the optional last step.

---

## 2. What is wrong today

| Problem | How we know | Status |
|---|---|---|
| A new kid does not know where to start | Your words: "no first-time guide", "feels lost" | Spark's guide was added 7 Nov. Home and first run still need design. **check** |
| Words made for engineers | The 6 Nov screen says History, extruded, Bevel, Pattern, Bounds, Volume, Lock a size | Open |
| Too many tools at once | 14 tools in the Design bar, all the same size | Open |
| Small things | 24 px icons, small labels, a tiny Spark in the bar | Bigger Spark bar and wiring cards added 7 Nov. **check** |
| Two main buttons fight | A coral Save at the top and a coral Go to Test at the bottom | Open |
| Messages pop up in two places | A black toast floats over the work while Spark talks below it | Open |
| The robot car was not what you expected | Your words | Rebuilt as a 3D arena on 7 Nov. Needs your eyes. **check** |
| Tests passed while the real window was broken | 7 Nov | Rule added: check by hand. This plan keeps it |

---

## 3. The whole journey

| Step | Screen | What happens | The kid feels |
|---|---|---|---|
| 1 | First run | Spark says hi and offers a 5 minute build | Welcome |
| 2 | Home | Pick what to make, or keep going on an old project | Curious |
| 3 | Plan | Name it. Say what it should do. Choose how to build | It is mine |
| 4 | Design | Make the 3D parts | I can shape things |
| 5 | Wire | Connect the parts | I get how it connects |
| 6 | Code | Tell it what to do | I am in charge |
| 7 | Move | Add hinges and poses | It is alive |
| 8 | Test | Run all tests and see proof | It really works |
| 9 | Make | Files, a build sheet, then the real build | I made a real thing |
| 10 | After | Show it, learn the next thing, start another | I want to make more |

The kind of project decides which of steps 4 to 7 are on the path. That rule stays as it is in WORKFLOW.md.

---

## 4. Seven design rules for Sparky

1. **Never lost.** Every screen answers three things: where am I, what is next, how do I go back.
2. **The thing is the hero.** The model, board or arena gets at least 60% of the window.
3. **Seven or fewer.** No group shows more than 7 choices at once.
4. **Starter first.** Start with the few tools that matter. More tools are one click away and stay open once opened.
5. **Kid words.** The real engineering word shows on hover, so kids still learn it.
6. **Spark helps, never traps.** No pop-up tours. Nothing blocks a click. Spark can always be made quiet.
7. **Proven by hand.** A page is not done until someone walks it in the real window and you have tried it.

---

## 5. The frame: the same on every page

```text
+-----------------------------------------------------------------------+
| Sparky | Maker / Code Studio | Project name . Saved     Learn  ...    |  app bar
+-----------------------------------------------------------------------+
| Plan > Design > Wire > Code > Test > Make               3 of 6 done   |  path bar
+-------------+-------------------------------------------+-------------+
| Things      |  starter tools            [More tools]    | This one    |
| to add      |                                           |             |
|             |             YOUR THING                    | name        |
| (shapes,    |          (the biggest part)               | colour      |
|  parts,     |                                           | size        |
|  blocks)    |                                           | [Exact      |
|             |                                           |  numbers]   |
+-------------+-------------------------------------------+-------------+
| (Spark)  One sentence about the next step.   [Do it for me] [Go there]|  Spark bar
+-----------------------------------------------------------------------+
```

| Piece | Rule |
|---|---|
| App bar | Logo, the two rooms, project name, a quiet "Saved" label, Learn, a menu. **Change:** no big Save button. Autosave already exists. "Save a copy" and "Versions" live in the menu |
| Path bar | Only the stages on this project's path show as big steps. The others sit behind a small "More" chip. Each step has Spark doing that stage, the name, and one true status line. The active step is filled and bold. A problem shows a mark and a word, not just a colour |
| Left: Things to add | What you can put in. Pictures with a word. Seven or fewer per group |
| Middle: your thing | Always the biggest. A short row of starter tools sits above it |
| Right: This one | Shows only when something is picked. Name, colour, size. Everything else is under "Exact numbers". With nothing picked it shows your plan card |
| Spark bar | The only place messages appear. **Change:** no floating black toasts |
| Main button | One per screen, and it is Spark's next step |
| Sizes | Must work at 1024 x 768 and 1440 x 900. Tool buttons about 56 wide with a 28 icon and a word. Main buttons 44 tall. Base text 15. Nothing under 13 |

---

## 6. Home and first run

**First run (once)**

- Spark waves. "Hi, I am Spark. Want to make a light blink? It takes 5 minutes."
- Two buttons: **Let's go** and **I will look around**.
- "Let's go" starts a short build called First light: add the brain, add a light, drag one wire, tap four code blocks, press Run. The light blinks. Spark cheers.
- Eight steps at most. Spark adds the safe resistor and the ground wire and says why. The kid does the one wire that matters.
- The end offers two doors: **Make it real** or **Back to Home**.

**Home**

```text
What will you make?

[ A gadget ]  [ A printed part ]  [ An animation ]  [ A robot car ]  [ A moving machine ]
  lights,       one 3D shape         parts that        drives and        hinges, a motor
  buzzers,      you can print        move on screen    avoids walls      and a knob
  sensors
  level 1       level 1              level 2           level 3           level 3
  20 min        20 min               30 min            1 hour            1 hour

Keep going:    [ Smart barrier . 4 of 7 ]  [ My rover . 2 of 6 ]
Open a finished one:   [ ... ]  [ ... ]  [ ... ]
Learn:         [ First light ]  [ Knob and servo ]  [ ... ]
Just want to code?  Open the Code Studio.
```

| Rule | Why |
|---|---|
| Five big picture tiles, easiest first | The kid picks by picture, not by reading |
| Each tile says the level and the time | No surprise half way |
| "Keep going" shows the path progress | One click back into yesterday's work |
| One line under it all: "Works fully on screen. Real parts are optional." | Kids without a kit are not shut out |

---

## 7. Plan

- **Job:** make it theirs in under a minute.
- **Three small steps, one at a time. Not a form.**
  1. Name it.
  2. "What should it do?" Tap example chips or type. Each one becomes a check on the Test page. Example: "It opens when I turn the knob."
  3. "How do you want to build?" **With Spark**, **On my own**, or **Start from a finished one**.
- **Result:** a plan card. It shows again in the right panel when nothing is picked, and on the Test page.
- **Done when:** there is a name, a kind and at least one check.

---

## 8. Design (3D parts)

- **Job:** make the parts.
- **Left:** shapes to add. **Middle:** the 3D view. **Right:** This part.
- **Starter tools:** Box, Cylinder, Draw a shape, Colour, Hole, Join.
- **More tools:** Round, Slant, Hollow, Copies, Mirror, Cut out, Keep overlap, Measure, Import.
- **Handles (built 7 Nov, check):** arrows move, white squares size, the round button turns. Each shows a live number.

| Change | Detail |
|---|---|
| "History" becomes **My parts** | The list of parts. Each part shows its steps as small chips you can click to edit: Box, Hole, Round |
| The right panel becomes **This part** | Name, colour, then Width, Depth and Height with big steppers. Move, Turn, Lock, Size and Volume go under **Exact numbers** |
| Sits on things | A dragged part snaps to the floor grid and on top of other parts. Hold a key to move freely |
| How big is it really? | A switch shows a coin or a hand next to the model. A second switch shows your printer's bed, so "does it fit" is clear before Make |
| Views in words | Front, Top, Side, 3D, and a Home button |
| Mistakes are free | Delete does not ask. It shows Undo for a few seconds |

- **Done when:** the parts the plan needs exist. Same check as today.

---

## 9. Wire

- **Job:** connect the parts so the circuit is real and safe.
- **Left:** part cards in plain groups (built 7 Nov, check): the brain, things that sense, things that do, keeps things safe.
- **Starter parts:** Brain (Uno), Light, Button, Knob, Buzzer, Servo, Distance sensor.
- **More parts:** breadboard, colour light, switch, light sensor, heat sensor, motor and its driver.

| Change | Detail |
|---|---|
| Pins say what they are | "5V power", "GND ground", "Pin 9". Big targets, at least 28 across |
| Wires get their colour by job | Red is power, black is ground, other colours are signals. The kid does not choose |
| Spark does the boring wires | On request Spark adds power, ground and the safe resistor, and says why in one line. The kid connects the signal wire |
| Problems sit on the part | A small mark and one sentence: "This light has no resistor. It could burn out." Plus a **Fix it** button |
| You can play with it | Turn the knob and press the button right on the board with the mouse |
| Later | A breadboard view that matches the real build, for the Make page |

- **Done when:** the circuit has no problems, judged the way WORKFLOW.md says.

---

## 10. Code

- **Job:** tell the thing what to do, and see it happen right away.
- **Layout:** blocks on the left, code in the middle, a small live view of the board or model on the right, messages in the Spark bar.
- **Starter blocks:** When it starts, Forever, Wait, Turn pin on or off, Read pin, Move servo to, Beep, If.
- **More blocks:** numbers you can name, teach a new word, maths.

| Change | Detail |
|---|---|
| Three ways in, one code | Tap a block and it types real code. Or type. Or ask Spark |
| See it run | Play and Stop are the two big buttons. The live view sits beside the code, so the light blinks while you read the line that does it |
| Errors are kind | The line is marked. Spark says "Oops, line 4. Did you mean wait?" |
| A bridge to grown-up code | A switch shows the same program as an Arduino sketch, read-only |

- **Done when:** the code runs with no errors and drives the circuit.

---

## 11. Move

- **Job:** make parts move.
- **Starter tools:** Add a hinge, Swing it, Save a pose, Play.
- **Change:** say **Pose**, not keyframe. "Pose 1, Pose 2, Play." The timeline is one big bar you can drag.
- **Done when:** at least one hinge moves the way the plan says.

---

## 12. Test

- **Job:** prove it works.
- **One giant button:** Run all tests.
- **The report card:** one row per check. A tick or a cross, one plain sentence, and a **Show me** button that jumps to the spot.
- **Your checks:** the ones from Plan. The kid watches and ticks them. They are labelled "your checks" so nobody confuses them with the automatic ones.
- **Robot cars:** the 3D arena (built 7 Nov, check). Proposal: ready-made arenas that match real challenges. An open floor with blocks. A wall corridor for wall following. A hump.
- **When everything passes:** Spark cheers, a short sound plays, the path fills in, and one button appears: **Make it real**.
- **Honest line stays:** the simulation is a teaching model. It says what it leaves out.

---

## 13. Make

- **Job:** turn the project into a real thing.
- **Top:** your files in one place, as today. STL, 3MF, STEP, the Arduino sketch, the build sheet.
- **New: Build day.** Five steps with pictures. The kid ticks each one after doing it for real.

```text
Build day
[ ] 1 Print the parts        files, print list, "fits my printer" check
[ ] 2 Get the parts          shopping list from your circuit
[ ] 3 Wire it for real       one wire per step, from your own circuit
[ ] 4 Send the code          export the sketch, upload with the Arduino panel
[ ] 5 First power-on checks  motors turn the right way, each sensor reads, then run it
```

- Step 5 is what real makers call bring-up. It is the same order as on your race car: motors first, then sensors, then a real run.
- A safety line sits at the top: ask a grown-up before soldering or using a battery pack.
- **Done when:** the files are exported. Build day is optional and belongs to the kid.

---

## 14. Spark

Spark is one bar at the bottom. That rule from WORKFLOW.md stays.

| Part | Rule |
|---|---|
| Picture | Spark at about 64 px with a pose that fits the moment: wave, point, think, cheer, oops |
| Words | One sentence, about 14 words or fewer. A small "Why?" opens one more sentence |
| Buttons | One main button (Go there, or Next) and **Do it for me**. Ask Spark sits to the side |
| Ring | A ring on the exact control. If it is off screen, the page scrolls to it |

**Three modes, switchable any time**

| Mode | What Spark does |
|---|---|
| Guide me | Step by step, as built on 7 Nov |
| Hints only | Quiet until there is a problem or the kid is stuck |
| Quiet | The bar shrinks to a small Spark. Problems still show |

**Stuck help:** after about a minute with no progress on a step, Spark offers one hint. After another minute it offers Do it for me. Never more than that.

**How Spark talks**

| Say | Not |
|---|---|
| "Drag a wire from the light to pin 13." | "Connect the anode of LED1 to digital pin 13." |
| "This light has no resistor. Want me to add one?" | "Error: missing current limiting resistor." |
| "It works. Nice build." | "All 5 assertions passed." |

Spark never blames. It says "that wire is loose", not "you made a mistake".

**No pressure tricks.** No coins, no streaks, no countdown timers. The reward is the thing working.

---

## 15. Learn

- Courses run in the Spark bar on a real project. That stays.
- The Learn page shows each course as a card: a picture of what you will build, the time, the level and a progress ring.
- The first course is First light, the same 5 minute build as the first run.
- Each course ends in something that passes Test, not in a quiz.

---

## 16. The two rooms: Maker and Code Studio

- Sparky has two rooms. **Maker** is this plan. **Code Studio** is classic Sparky: drawing, games, music, Python and Arduino.
- A switch at the top left, next to the logo, moves between them. Same theme, same Spark.
- Home has one line for kids who only want to code.
- Nothing from 3.0 is taken away.

---

## 17. Words

The kid word is on the button. The real word shows on hover, like "also called Extrude".

| Today | Proposed | Hover shows |
|---|---|---|
| History | My parts | |
| extruded | made from a drawing | Extrude |
| Sketch | Draw a shape | Sketch |
| Bevel | Slant | Bevel, chamfer |
| Pattern | Copies | Pattern |
| Cut | Cut out | Subtract |
| Overlap | Keep overlap | Intersect |
| Gap | Measure | Clearance |
| Bounds | Size | Bounding box |
| Lock a size | Keep this size | Dimension rule |
| Keyframe | Pose | Keyframe |
| Inspector | This part | |
| Export | Make files | Export |
| machine, rover, gadget, part | A moving machine, A robot car, A gadget, A printed part | |

Round, Hollow, Hole, Mirror, Join and Hinge are fine as they are.

---

## 18. Look and feel

**Stays:** cream and ink, coral accent, one hue per stage, Figtree, Bricolage Grotesque, JetBrains Mono, clay art, flat panels with thin lines, the four themes.

**Changes**

| Thing | Change |
|---|---|
| Size | Everything one step bigger. See the sizes in section 5 |
| Main button | Coral is used for exactly one button per screen |
| Stage colour | Used on the path bar and as a thin page accent. Never as the only signal |
| Messages | All in the Spark bar |
| Numbers | Mono, same-width digits, with the unit shown: 40 mm |
| Art | Only on Home, Plan, Learn, empty pages and the Spark bar. Tools stay as line icons |
| Motion | 150 to 250 ms. Spark's poses cross-fade. The reduce motion setting is followed |
| Sound | A soft cheer and a soft oops, in one key, with an off switch |

---

## 19. Empty, loading and error looks

Every page gets all three. Each is Spark art, one sentence and one button.

| Page | Empty look |
|---|---|
| Design | "Nothing here yet. Add your first shape." [Add a box] |
| Wire | "Every circuit starts with a brain." [Add the brain] |
| Code | "Tell your build what to do." [Add When it starts] |
| Move | "Pick two parts and add a hinge." [Add a hinge] |
| Test | "Let's see if it works." [Run all tests] |
| Make | "Pass the tests first, then make it real." [Go to Test] |

Errors say what happened and what to do next, in one line each. Loading shows Spark thinking, never a blank panel.

---

## 20. Web studio and accounts (later)

- The web studio uses the same frame, words and Spark. It comes after the desktop app is good.
- My advice: 4.0 ships as the desktop app with no account needed. The web studio, accounts and donations become 4.1.
- On a phone or small tablet the web studio is for looking and learning first. Building needs a bigger screen.

---

## 21. Build order

Each phase ends with a hand check, and then you try it. Nothing moves on before that.

| Phase | Name | What is in it |
|---|---|---|
| 0 | Mockups | Pictures of Home, the frame, Wire, the Test report and Build day, in Daylight and Midnight. You say yes or no before any app work. **Made 20 Nov:** Figma file "Sparky 4.0 · Phase 0 mockups" (https://www.figma.com/design/OXVAOjWyc0pQgS6UMOw4pS), pictures in `build/mockups-4.0/shots/`, source `build/mockups-4.0/make.py`. Waiting for your yes or no |
| 1 | Never lost | Home, first run, the frame, the path bar, Spark's three modes, the words, one main button, the Saved label. **Built 20 Nov, see PROGRESS.md. Needs the hand walk and your try** |
| 2 | First win in 5 minutes | The gadget path from Plan to Test, polished end to end, with First light. **First light, wait, Play and the live board built 20 Nov, see PROGRESS.md** |
| 3 | Design feels good | Starter tools, This part, snapping, the size helper, views in words. **Built 20 Nov, see PROGRESS.md** |
| 4 | Robot car | Design, Wire, Code and the arenas for a car, end to end. **Arenas built 20 Nov; the car guide was walked by hand on 7 Nov** |
| 5 | Moving machine | Move with poses, and the servo barrier end to end. **Swing it, Save this pose, Play and the big timeline built 20 Nov** |
| 6 | Make it real | Build day, the real wiring steps, sending the code. **Build day and wire-by-wire steps built 20 Nov** |
| 7 | Real kids | 3 to 5 kids try it. Fix the top 10 problems. Then release. **Test packages ready 21 Nov; your steps and the kid sheet are in `docs/4.0/YOUR-TURN.md`** |

---

## 22. How we check it

**Hand check (every phase)**

- Walk the phase's script in the real window on the Mac, with the mouse.
- At 1024 x 768 and at 1440 x 900.
- In Daylight and in Midnight.
- Record a short screen clip.
- Write down everything that broke. Fix. Walk it again.
- Then you try it.

**Kid test (phase 7)**

- 3 to 5 kids, about 20 minutes each, with a parent's OK.
- Two tasks: "make the light blink" and "make a box with a hole in it".
- Say nothing. Watch where they stop.
- Write down the first three places each kid got stuck. No names.
- Fix the things that stopped more than one kid.

---

## 23. Questions for you

| # | Question | My pick |
|---|---|---|
| 1 | Ship 4.0 as the desktop app first, with the web studio, accounts and donations later? | Yes |
| 2 | Starter tools with a More tools button? | Yes |
| 3 | Kid words on the buttons, real words on hover? Any word in section 17 you do not like? | Yes |
| 4 | First run is a light that blinks in 5 minutes? | Yes |
| 5 | Remove the big Save button and show "Saved"? | Yes |
| 6 | Mockups: picture pages I make here with no setup for you, or Figma (you would need to share the file with edit rights)? | Picture pages here |
| 7 | Can you find 3 to 5 kids to try it in January? | You tell me |
