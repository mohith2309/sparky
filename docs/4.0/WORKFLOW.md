# The Sparky 4.0 workflow

One project moves along one path: **Plan → Design → Wire → Code → Move → Test → Make**. The path is the navigation. Desktop rules live in `sparky/maker/workflow.py`; the web studio must give the same answers.

## Principles

- Status comes from the real project, never from a tick someone can fake.
- Say what you are making first. The kind of project decides which stages are on the path. Other stages stay reachable, shown quietly.
- Spark is always in the same place, the coach bar at the bottom, with one next step and one button that goes there and points at the control. There is no separate tour to get trapped in.
- A running course lives in the coach bar beside the work, so nobody flips between a lesson and a workspace.
- Edits apply at once, and one bad number is refused without damaging the model. Undo covers everything.
- Commands (Round, Hole, Pattern...) run in the inspector with a live preview. Sketching happens in the page, not a pop-up.
- Test proves it: wiring, code, machine and rover checks and the maker's own goals, in one report. Make turns it into files and a build sheet.

## Project kinds and their paths

| Kind | Stages |
| --- | --- |
| machine | plan design wire code move test make |
| rover | plan design wire code test make |
| gadget | plan wire code test make |
| part | plan design make |
| animation | plan design move make |

`extensions.plan` is `{kind, goal (≤300 chars), goals: [{id, text (≤120), done}] (≤20)}`. With no plan the kind is inferred: rover extension → rover; joints, or parts and a circuit → machine; circuit → gadget; parts → part; otherwise none, and every stage shows.

## Spark's guide

`sparky/maker/guide.py` is one list of steps per project kind. A step has a stage, a title, one sentence, the control it points at, a `done` check and a way to do it for you. Nothing is stored: the guide stands on the first step not yet done, judged from the real project, so work done by hand moves it on and a finished project skips ahead. A "go here" step only counts while there is still work on that stage, so the guide can never bounce between two pages. Do it for me copies that piece from a finished example, or presses the button for steps that are just a press. Export is the one step Spark never does for you, because it opens a save window.

## Stage states

`todo`, `active`, `done`, `problem`, and `skip` for an untouched stage off the path. Wiring is judged on the circuit as the code drives it, because parts fed by code look unpowered otherwise. See `stages`, `test_report` and `next_step`.
