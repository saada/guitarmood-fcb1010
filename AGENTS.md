# AGENTS.md

A free, Linux-native guitar rig that agents build and operate end to end: an FCB1010 drives
TONE3000 (NAM captures + IRs) through a generated session, hosted by rigd (each TONE3000 on its
own core), and GuitarMood shows and drives the board. All of it is one program, `guitarmood`, in
Blood 0.0.23 (`blood/`, compiler `~/.local/opt/blood-0.0.23/blood`; use the blood skill).
`guitarmood help` lists its commands.

## Presets are code
The owner plays and agents change the rig, through files and generators, so the rig rebuilds
the same way every time and nobody clicks.
- Sounds live in `rigs/*.json`: edit, then `guitarmood tone3000 check`, `build`, `docs` (RIGS.md is generated).
- GuitarMood's pedalboard knobs are `guitarmood knobs STEM delay.db=-12 hicut.freq=6000`:
  turn the same knob the owner would, so every change is one they can see and turn back.
- Effects (delay, reverb, chorus, double, the SW8 lead scene) are each preset's `fx` object, played by
  rigd (`blood/rigfx/`, rigs/README.md "The effects"). Qtractor plays them dry.
- Every number we tune (levels, EQ, drive, switches, echo, gate, tone stack) lives in
  `rigs/tone.csv` and wins over the JSON. Tune by words with `guitarmood tone3000 tune @tag <word>`
  (rigs/vocab.csv); rigs/README.md has the rules.
- The session is an output of `guitarmood rig build`: change the generator (`blood/pedal/`, `blood/presets/`) and rebuild `rig.qtr`.
  rigd hosts it (`up` writes rigd's config from it and builds `blood/out/rigd`); Qtractor is the fallback
  host, chosen with `guitarmood rig host qtractor`. Code that names the rig's ports, process or MIDI client
  reads them from `pedal.Host`, so both hosts keep working. A rigd change: `blood/check-all rigd host rigfx dsp ear` (docs/rigd.md).
- The FCB layout lives in `blood/pedal/tables.blood` and changes often, so read it fresh each time from
  `guitarmood rig show` and the README practice guide. It's compiled in: `blood/check-board` checks an edit, and it plays after
  `blood/build-app` and a new start (GuitarMood's own Install does both, `blood/update`).
- Layout changes never need a flash. The pedal holds the universal address map for good, and
  `blood/router/` maps addresses to the layout live (README "FCB1010 side"). Never ask
  the owner to flash for a layout change.
- Free software only: rigd/Qtractor, LV2/CLAP plugins, Omarchy plugins, all native (Wine never got
  the latency right, experiments B1).
- A change to the code: `blood check app.main --all-errors` in `blood/`, `blood/check-all PACKAGE...`, then `blood/build-app OUT`.
  The answers in `blood/golden` came from the old Python and Rust; change one only with a change that's meant.
- No Python runs in the rig. Two song tools are outside Pythons that `uv` fetches: Demucs and Basic Pitch (`blood/listen/`). The checks that
  drive the real window are Python scripts with stand-ins (`blood/golden/app/window.py`), and so are most scripts in `experiments/`.
- The Python, QML and Rust that came before are in git under the tag `old-python`, with the retired Wine rig (`biasfx2.py`; TONES.md and the
  BIAS FX 2 parts of RIG-NOTES.md are its history). To run an old experiment: `git worktree add ../old-python old-python`.
  docs/blood-trial.md is the owner's way back.

## The owner's guitar
Every preset is voiced for one instrument: a Sterling JP70 seven-string, two hot ceramic
humbuckers, a 3-way switch with no coil split, tuned B E A D G B E. The DI WAVs in
`~/Music/fcb-rig/` are this guitar, so any bench result already includes it. rigs/README.md
"Voicing, low B and tuning" has the curves, the columns and the evidence (experiments D29).
- A song recorded on another pickup gets the matching `voicing` (`single-coil`, `p90`,
  `filtertron`, `piezo`), because the JP70 alone can't sound like a Strat or a Gretsch.
- Low-B tightening on a gain preset is tone.csv `tight_db`, set only where the palm bench shows
  it helps. At equal input the gain presets don't boom on B1/C#2, and the owner's low notes come
  out louder mainly because they are picked harder.
- A record tuned off standard (`eb` tag) gets its retune from TUNING only, never from its preset, because the
  owner plays in standard. TUNING is one setting for the whole rig, and only the owner's own pitch
  controls move it: no preset change (D124), and no Section or GIG song with a saved `pitch_st`, which is only said (D138).
- The owner also plays a Strandberg Boden Original N2.7: a seven-string with active Fishman
  POWR:D pickups, Voice 1 and Voice 2, and a 5-way switch. Other guitars never get their own
  presets. Each one is a profile (`rigs/guitars/`) whose match, a level trim plus
  six bands in the session's Guitar Match stage, makes it hit the rig like the JP70. GuitarMood
  calibrates that match from live playing. Level comes from note-paired attacks, and tone only
  from a same-phrase take of the JP70 (experiments D37). Keep voicing and levelling presets on
  the JP70 DI. The saved, calibrated profiles are in `~/.config/guitarmood/guitars/`.
- A profile's `exp_a` gives EXP A + SW6 a job: `wah` (default, the JP70) or `whammy` (the hardtail
  Boden: gx_detune realtime after Guitar Match, a 14-bit pitch bend glided by the router,
  experiments D39). EXP A is a Floyd Rose bar on every preset: toe = rest, heel = slack (D49).

## Fixed slots
TONE3000 maps CCs to block positions, so slot order is fixed (rigs/README.md). A Program
Change re-applies the preset's params after any CCs in the same burst (experiments D8): a
switch that sends a PC sends only CC values equal to the preset's own, and a switch that
changes a param sends CCs alone. `guitarmood rig syx` and `send` refuse a layout that breaks this (`rig verify`).
SW7-SW9's effects are absolute CCs on channel 12 that the router works out (`router`'s effects switches), and a song
change switches every DAW toggle off (`EFFECT_STATE` in `blood/pedal/`), so a song loads with exactly its own
effects (experiments D121).
So a control that must survive a preset change, like EXP B's volume, lives in the DAW, not in
TONE3000's MIDI map (experiments D22).

## Shared hardware
The rig is the owner's instrument, and they may be playing it right now.
- Before any `up`, `down`, `build` or GuitarMood launch, check what's live:
  `pgrep -a qtractor; pgrep -a rigd; pgrep -a TONE3000; pgrep -af '[g]uitarmood'`.
  If it's running, adopt it or wait for the owner; the owner's processes stay untouched.
- `guitarmood tone3000 build` and `guitarmood rig build` overwrite the live `~/.config/TONE3000`
  and `~/Music/fcb-rig/`, whichever worktree runs them.
- A GuitarMood that joins a running rig also owns its shutdown: closing it stops the rig.
- The owner's launcher runs `~/.local/bin/guitarmood` on this worktree's checkout. `guitarmood install`
  run anywhere else repoints it, and `blood/build-app ~/.local/bin/guitarmood` replaces what they play.
- Heavy work (`check-all`, builds, renders, benches) never runs beside a live rig, at any priority: two suites
  at idle class and nice 19 put 1,800 dropouts into the owner's practice (experiments D116). `blood/quiet-check` makes a script
  refuse, and `quiet.live()` a program; a new heavy script calls it first.
- Leave nothing running: every process, recorder, `pw-top` and MIDI sender you start, you stop.

## Measure, then claim
Laptop speakers and intuition both mislead, so a sound change is done only when a number from
a run backs it.
- Evidence: xruns (ERR) and B/Q from `pw-top`, loudness of a `pw-record` capture,
  `journalctl --user -u rigd` (or `-u qtractor-rig`), and `Loaded preset:` in `~/.config/TONE3000/TONE3000.log`.
- Reuse the notebook's bench: a dry DI WAV played into the host's guitar input (`rigd-front:in`
  and `rigd-bus:di`, or `Qtractor:Guitar/in_*`) and the FCB's exact messages sent with `aseqsend`
  into its `FCB` port (`rigd:FCB`). Keep recorder and player nodes
  persistent, because graph churn makes its own xruns, and give `pw-play` real WAV files,
  because it plays headerless `.raw` as silence (D10).
- experiments/README.md is the lab notebook. Each finding gets the next numbered entry
  (question → hypothesis → method → result → conclusion), with raw data as a CSV beside it
  and a note on whatever was simulated or not yet measured. Cite the entry in the commit subject.

## Secrets and privacy
`~/.config/TONE3000` holds the owner's sign-in and license tokens next to the presets.
Read it through `guitarmood tone3000`, or grep for the one key you need, so token values stay out of
output, commits and web requests. The repo is public, so write LAN addresses as placeholders.

## GuitarMood without a display
The board on made-up content, with no rig and no window, then Read the PNG; `keys` go to it as a keyboard's would, so they open any page:
```
guitarmood shot /tmp/gm.png look=forge keys="T"     # `guitarmood shot` says what else it takes
```
The real window, by keys and clicks on a display of its own with stand-ins for the rig: `blood/golden/app/window.py`
(`only NAME...` for one case). It never touches the owner's screen, sound or rig. `blood/try-it` opens one to look at, in a home of its own.

## Git
Commit and push every iteration on a branch, so the owner can follow and roll back. Push
with `git push origin HEAD`, because branches here may track `main`. Changes reach `main`
by PR, and the owner merges.

Once your PR merges, remove its worktree and branch: `git worktree remove <path>` (never
`--force`; it refuses uncommitted work) and `git branch -D <branch>`. Leave locked worktrees
and ones another session is working in. Stale worktrees once filled the laptop's disk.
