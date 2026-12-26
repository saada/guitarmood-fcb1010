# shell

What `app.py` decides, without a window: each part takes a `Msg` and returns `Do`s, and touches nothing itself.
`blood/app` carries the `Do`s out. It isn't used by the live GuitarMood yet.

| File | What it decides | From |
|---|---|---|
| `rig.blood` | start the rig or join it, the one router, rest, restart, shutdown | `engine.py`, `app.py` |
| `nav.blood` | modes, pages, sheets, Back, keys, retune presses | `qml/Main.qml` |
| `desk.blood` | looking at a bank, pressing again after a restart, when the board is drawn | `app.py`'s Bridge |
| `settings.blood` | the GUITARMOOD_ variables and what each does at the start | `app.py`'s `run()` |
| `wiring.blood` | the parts in order, what each is given, and which close | `app.py`'s `run()` |
| `install.blood`, `theme.blood` | the launcher entry, Hyprland's rules, the desktop's colors | the same names |
| `guard/` | a program that stops a rig whose GuitarMood died while starting it | new |

## What `blood/app` owes `rig.blood`
- Every `Do` that names an answer gets exactly one, also when it fails, and in bounded time (`StopRouter` within 2 s, then kill).
  A teardown waits for that answer.
- `Arm` starts `guard` with the command that stops the rig, and keeps its stdin open. `Disarm` writes `ok`. Nothing else may hold
  that pipe, so start every other program without it.
- `StopRig` and `KillRig` stop the process id they are given, and no other.
- The guard tries three times in 2 s. A GuitarMood started in those 2 s after a crash can lose its rig to it, and shows that as failed.

## Checks
`check-all shell` runs the tests and the golden comparison. `side/guard.sh GUARD` runs the guard on fake programs.
`golden/shell/make_nav.py` and `make_shell.py` make the golden data from today's code; `--check` says if that code has moved on.
Only made-up programs and data are used. With the real rig it hasn't run.
