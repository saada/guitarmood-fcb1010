# shell

What `app.py` decides, without a window: each part takes a `Msg` and returns `Do`s, and touches nothing itself.
It isn't used by the live GuitarMood yet.

| File | What it decides | From |
|---|---|---|
| `rig.blood` | start the rig or join it, the one router, rest, restart, shutdown | `engine.py`, `app.py` |
| `nav.blood` | modes, pages, sheets, Back, keys, retune presses | `qml/Main.qml` |
| `desk.blood` | looking at a bank, pressing again after a restart, when the board is drawn | `app.py`'s Bridge |
| `settings.blood` | the GUITARMOOD_ variables and what each does at the start | `app.py`'s `run()` |
| `wiring.blood` | the parts in order, what each is given, and which close | `app.py`'s `run()` |
| `install.blood`, `theme.blood` | the launcher entry, Hyprland's rules, the desktop's colors | the same names |
| `listen.blood` | the recorders of a calibration, the noise measure and the tuner; the sheet is `rigapp.guitar_screen` | `calibrate.py`, `tuner.py`, `app.py`'s Bridge |
| `vibes.blood` | VIBE's jobs, before and after, installing, and Connect TONE3000 | `vibe.py`, `app.py`'s Bridge |
| `guard/` | a program that stops a rig whose GuitarMood died while starting it | new |

`blood/runner` carries out what `rig.blood` decides. It answers every `Do` that names an answer once, also when it fails.
The guard tries three times in 2 s. A GuitarMood started in those 2 s after a crash can lose its rig to it, and shows that as failed.

`vibes.blood`'s sign-in asks `tone3000.py` for the code and the answer. Only that script touches the file that keeps the sign-in.

## Checks
`check-all shell` runs the tests and the golden comparison. `side/guard.sh GUARD` runs the guard on fake programs.
`listen.blood` and `vibes.blood` have tests, but no comparison with the Python yet.
`golden/shell/make_nav.py` and `make_shell.py` make the golden data from today's code; `--check` says if that code has moved on.
Only made-up programs and data are used. With the real rig it hasn't run.
