# Golden data: the router's translator

What the Python router answered on the day it went (commit 137b513 has it, and the `make.py` that wrote this). All input is made up; the layouts are
`rig.py layout`'s output and a variant of it. Every float is a Python repr.

- `layout.json`: the layout of that day. `alt.json`: the same with the EXP A job `whammy`, dives that differ by preset
  and some switches gone.
- `funcs.txt`: `NAME<tab>INPUT<tab>ANSWER` for the pure functions (`-` = None).
- `trace.txt`: one action a line, `OP TIME ARGS`. `want.txt`: its answer, line for line: `BANK,SW|EVENT;EVENT` (`-` = no address).

Actions: `E` an incoming message, `T` a tick, `M` the guitar changed, `A` SW6 on screen, `R` the stage at rest (startup),
`G` the mini-games on (1) or off (0), `B` a preset picked on screen in that bank, `P` messages a press on screen sent
(`pc:0:5,cc:0:81:127`), `S` a Section's sound (`PC BANK SW`, `-` = not given; the answer is `none`, `playing` or the press),
`L` the layout reloaded (`layout` or `alt`).

## Tolerance (set before the first comparison)

Exact: every MIDI message, address, order, word, count, and the whammy status (rounded to 0.01 st by the old code).
Within 1e-9: the volume status's dB, `volume_db`, `volume14_db`, `volume_taper_db`, `volume_travel`: Blood's `log10` isn't glibc's, so the
last bits may differ, and nothing but a display reads them.
