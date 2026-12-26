# The FCB router in Blood

`fcb_router.py` as one program: the pedal's addresses in, the layout's messages out. It's off by default.

## On and off

With GuitarMood closed, in the checkout GuitarMood runs from:

```
uv run qtractor_rig.py router blood     on: builds it, then writes ~/Music/fcb-rig/router
uv run qtractor_rig.py router python    off
uv run qtractor_rig.py router           which one it is
```

It works however GuitarMood is started: the launcher gives it no shell environment, so the choice is a file. It stays until it's
changed, also after a reboot. `FCB_ROUTER=blood` or `=python` wins over the file for one start. Run `router blood` again after a
change to `blood/router`.

`blood_router.py` runs it for GuitarMood (and for the helper unit). It starts the program again when it
ends by itself, with the preset, effects, volume and mini-games as they were. After three such ends in 60 s, or when it isn't
built, the Python router takes over until GuitarMood restarts, and the board says so. A program that hangs without ending isn't noticed.

| Package | What it is |
|---|---|
| `router` | the translator, glides, effects switches, layout and line protocol: pure, the caller passes the time |
| `router/alsa` | the ALSA sequencer client, through libasound |
| `router/app` | the program: `run`, `table`, `volume` (options: any bad one prints them) |
| `router/golden`, `router/alsa/bench`, `router/side` | the checks |

## GuitarMood's lines

GuitarMood stays Python, so it starts the router with `--hooks` and talks to it in lines of UTF-8 text: commands on the router's
stdin, news on its stdout. The end of stdin stops the router, so it never outlives GuitarMood. A stop or SIGTERM links the pedal
straight to the rig, as the Python router does.

### Commands (`Router.inject`)

| Line | Meaning |
|---|---|
| `arm` | SW6 pressed on screen in whammy mode |
| `exp_a whammy` or `exp_a wah` | the guitar changed |
| `preset_bank 3` | a preset picked on screen, in that bank |
| `played pc 0 5;cc 0 81 127` | what a press on screen sent the rig (`pc CH PROGRAM`, `cc CH CC VALUE`, channels from 0) |
| `games 1=JOB 3=JOB` or `games off` | the mini-games came on screen, or went. A job has no spaces |
| `taps on` or `taps off` | "Tap with the pedal" on the metronome's page: in every bank SW1 starts and stops it and SW4 taps, and neither sends the rig anything |
| `sound PC BANK SW PITCH NAME` | a Section's sound. `-` for what isn't given; the name may have spaces |
| `volume RAW VALUE` | where EXP B (0-127) and its stage (0-16383) stand, from the router before this one: no jump at the next move |
| `press BANK SW` | a switch clicked on the board: just what the pedal's own press does |
| `send EVENTS` | messages for the rig as they are (`cc 11 41 77;cc 11 118 127`): a knob turned on the screen |
| `begin` | the rig is on its first song |
| `start` | the rig has just started: tell it everything below |
| `pitch ST` | the owner's press on the Pitch shift screen, -12 to 12. Nothing else sends it |
| `tuner on` or `tuner off` | the rig is in its tuner already, or not: SW10 goes on from there |
| `stop` | stop |

A rig that starts is told everything it has to know, in one list (`journal.blood`, `Translator.again`): the tuner's mute, the match and gate
of the guitar in the hand, EXP A's job and the bar, the pitch shift, the presets, controllers, switches and knobs, the song, EXP B. That's
after `start`, and after every crash, once `--state FILE`, rigd's state file, names a new process; without that option, 1.5 s after its port
is there. Until then it's sent nothing. The news then has `status told`. A rig that already played when the router started hears only the
guitar's match and the bar at rest. `golden/app/effects.py start` crashes the rig at a bad moment for each entry.

### After a preset

With `--program`, the layout is GuitarMood's own (`rig layout --songs`) and the router also sends what `qtractor_rig.py`'s helper and
GuitarMood's engine send today: a scene bank's echo time and harmony after its preset (CC 85 to 88), and the mute when SW10 is pressed (CC 29).
They follow the burst in the same write, and the news doesn't name them. `played` sends nothing: it says what the rig has already.
`golden/app/effects.py` compares every message with Python's. With `--repo` alone nothing changes: Python sends them.

### News

| Line | Meaning |
|---|---|
| `status ready N` | running, with N switches mapped |
| `status links PEDAL RIG` | 1 or 0 each, at the start and at every change |
| `status layout N` | the layout was reloaded |
| `status warning TEXT` | a broken layout edit (the last good one stays), or a line that isn't a command |
| `status stopped` | the last line |
| `event BANK,SW\|EVENT;EVENT` | a burst, already sent. `-` instead of `BANK,SW` when no switch was pressed |
| `missing NAME` | a Section's sound isn't on the board now |
| `pitch ST NAME` | the pitch a Section's record is at, after the sound's own burst. GuitarMood says it and moves nothing |

Events are `pc CH PROGRAM`, `cc CH CC VALUE`, `pb CH 0-16383`, `c14 CH CC 0-16383`, and three that never reach the rig:
`whammy MODE ARMED SEMITONES DIVE RAW`, `volume RAW DB` (`-` = silent), and the hooks:

- `shorts press ACTION`: LEARN's or FILM's bottom row. GuitarMood asks GIG first (`Router.gig`), then `practice.Practice.press`, and shows
  the words that come back. The Python router did that before `on_events`; here it's GuitarMood's, so a slow or failing hook can't hold a note.
- `games press JOB`: a mini-game's switch.
- `metronome press start` or `metronome press tap`: SW1 or SW4 after `taps on`.

The router never waits for a reader: a line that stdout can't take at once is dropped, while the MIDI still goes out.

## Checks

```
cd blood
blood run router.golden.main -- golden/router/{layout.json,alt.json,funcs.txt,trace.txt,want.txt}
blood run router.alsa.bench.main -- golden/router/layout.json golden/router/trace.txt
blood build router.app.main -o /tmp/router && blood build router.side.main -o /tmp/side
python router/side/protocol.py /tmp/router /tmp
python router/side/compare.py /tmp/router /tmp/side /tmp      # the old router, then the new one, about 40 s each
python router/side/shim.py      # crashes, the fallback, unplugging, one router at a time; needs router/app/fcb-router
```

They use ports of their own, never the pedal's or the rig's. `compare.py` and `golden/router/make.py` need GuitarMood's Python environment.

## Not the same as `fcb_router.py`

Its bugs that this router doesn't have are in docs/blood-old-bugs.md.

- There is no `bench` command: `router/side` measures both routers.
- When ALSA's input buffer overflows, this router goes on. The Python one stops with an error.
- `--rig` doesn't read the host choice (`rig_host.py`): GuitarMood passes the name.
