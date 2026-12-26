# What still needs the Python and the QML

Read from the code on 26 December 2026, at `blood-all` a818fe4, not from the table in blood-port.md. The proofs are the comparisons that
are in the repo; they weren't run again for this list. **Nothing the launcher starts is Blood today:** `host` and `router` have no choice
file on the laptop, so the Rust rigd and the Python router play.

Who: *here* means nobody else has it, so it's done on `blood-last-python`. The other names are branches.

## What the launcher starts

| Runs today | What it does | In Blood | Missing | Who |
|---|---|---|---|---|
| `guitarmood.desktop`: `uv run … guitarmood` | Opens the app, or brings its window forward | `guitarmood window`; the entry's text is `shell/install.blood` (golden/shell/make_shell.py) | Writing the entry, the icon and Hyprland's rules: `guitarmood install` and `uninstall` | here |
| `app.py`, QML, bridges | The window | `app/`, `screens/`, one room a screen | What each room still says isn't connected | the screens' branches |
| `engine.py` | Starts or joins the rig, the router, warnings, the way down | `shell/rig.blood`, `runner/` (runner/side/life.py, made-up programs) | It still runs `python3 tone3000.py build` and `python3 qtractor_rig.py build` (`Tools.rigd`), and starts the Rust rigd whatever `host` says | here |
| `qtractor_rig.py build` | Session and rigd's config | `guitarmood rig session` (golden/app/end_to_end.py) | It refuses the live folders, so the live build is Python's | here |
| systemd unit `rigd` | The audio host, Rust, started by `systemd-run` | `rigd/`, chosen with `host blood` (rigd/check/live.sh) | The owner's trial by ear | blood-rigd |
| `fcb_router.py`, inside the app | The pedal's addresses to the rig's messages | `router/` (golden/router/make.py) | The owner's trial. `guitarmood router` still asks `rig.py layout` for the board when it's given `--repo`, though `guitarmood rig layout` makes the same | here |
| `practice.py` in the router, `coach_worker.py`, `live_judge.py` | Learn's player, capture and scoring | `learning/`, `listen/` (golden/learning/check_session.py, golden/listen/check_listen.py) | The room | blood-live-learn |
| `metronome.py` | The click | `listen/metronome.blood` (golden/listen/make.py), rigd's own | The room | blood-live-learn |
| `gig.py`, `minigames.py` | Gig and the mini-games | `applogic/`, `playing/` (golden/app/gig.py, golden/app/games.py) | Adding a tab file from Gig | blood-live-play |
| `filming.py`, `render.py`, `qc.py`, `angles.py`, `cues.py`, `pipeline.py` | Film, render, check, queue | `filming/`, run as `guitarmood-film` (golden/filming/make.py) | Real cameras | blood-live-film |
| `youtube.py` | Sign-in, status, upload | `filming/youtube.blood` against a stand-in (golden/filming/youtube_fake.py) | Real requests, and all of `auth` and `setup-help` | sign-in: here |
| `studio.py`, `tabs.py`, `notes.py` | Songs, Backings, tabs, corrections | `guitarmood songs` (golden/songwork/check.py), `tabs/`, `listen/` | Nothing but the two models below | done |
| `tone_bridge`, `turns`, `gear`, `knobs.py` | Knobs and words | `guitarmood tone serve`, `guitarmood knobs` (golden/app/tone.py, golden/presets/cli.py) | Turning them on the real rig | blood-all |
| `calibrate`, `silence`, `tuner`, `guitar_match` | Listening to the guitar | `rigapp/` (golden/rigapp/make.py) | The recorders in the rooms | blood-all, blood-live-rig |
| `health`, `drops`, `doctor` | `pw-top`, the journal, causes and fixes | the logic (golden/rigapp/make.py, golden/applogic/make.py) | Reading the system, doing the fixes | blood-live-rig |
| `vibe.py`, `retune.py`, `guitars.py` | Vibe, pitch shift, guitars | the logic (golden/rigapp/make.py, golden/applogic/make.py) | The rooms | blood-live-rig |
| `fcb_setup.py` | Sets up a new pedal through `rig.py ports`, `send`, `monitor` | `rigapp/setup.blood`, its screen | The MIDI itself, see `rig.py` below | MIDI: here |
| `remote.py`, `remote.html` | The phone page | the server and pairing, `remote/` (remote/side/compare.py) | Nothing in the app starts it; its actions and the Takes' phone copies | blood-live-rig |
| `history.py` | Undo | files and cells (pedal/golden/make_files.py) | Taking an installed tone back; the app says "isn't connected" | here |
| `covers.py` | Downloads album art once at the start | names and folders, `rigapp/covers.blood` | The downloads, and a song's own cover from its file | here |
| `theme.py` | The desktop's colors, followed live | `shell/theme.blood` (golden/shell/make_shell.py) | Nothing reads it: the window has its own two palettes | owner |

## What's typed or run by an agent

| Command | In Blood | Missing |
|---|---|---|
| `tone3000.py` check, build, docs, csv, map, tune, configure, search, models, cached, auth, connect | All twelve: `guitarmood tone3000` (golden/presets/cli.py, golden/presets/real.py) | After `tune` it runs `rigsim.py` with `uv` |
| `knobs.py` | `guitarmood knobs` (golden/presets/cli.py) | |
| `rig.py show`, `layout`, checks | `guitarmood rig show`, `verify`, `layout` (pedal/golden/make.py) | |
| `rig.py syx`, `ports`, `send`, `monitor`, `pull` | The dump's bytes, `pedal/sysex.blood` | All five |
| `qtractor_rig.py` up, down, record, stop, host, router, map, helper | The steps, `pedal/updown.blood` (pedal/golden/make.py) | Doing them: no command does |
| `fcb_router.py` table, volume, bench | `guitarmood router table`, `volume` | `bench` |
| `coach.py`, `studio_analysis.py`, `studio.py`, `guitar_match.py`, `rigsim.py` | Programs of their own: `listen.cli`, `listen.studio`, `presets.bench`, `presets.sim` | They aren't in `guitarmood`, so there's no one command to type |
| `notes.py show`, `cues.py`, `practice.py`, `filming.py`, `render.py`, `qc.py` from a terminal | The same work through the app's programs | Their old words |
| `guitarmood covers`, `install`, `uninstall` | | All three |
| `bootstrap.sh` | Stays a script | It calls `python3 tone3000.py`, `biasfx2.py`, `qtractor_rig.py` and cargo |

## Can go

- Now: `biasfx2.py` with its step in `bootstrap.sh`. Nothing else calls it.
- With the switch: `blood_router.py`, `rig_host.py`, `coach_worker.py`, `quiet.py`, `guitarmood/tests`, the layout audit, `guitarmood-host/`
  and `blood/window`'s Qt bridge, `rig-host/export.py`.
- `rigsim_validate.py`: a one-off check of rigsim against recordings (its numbers are in the notebook).
- `rig.py syx` without `--universal`, `send --legacy`: the old layout for the pedal, which AGENTS.md forbids sending.

**Not without a plan:** 130 scripts in `experiments/` and 64 golden makers in `blood/` import the old Python. The golden data is kept, but
neither can run again once it's gone.

## The owner decides

1. Those 194 scripts: keep the old Python in a folder that nothing starts, or only in git's history under a tag.
2. Qtractor as the fallback host: drop it, or keep its session and its save on the way down.
3. The note detector (Basic Pitch, Python 3.11 through `uv`): stays an outside program like Demucs?
4. `rigsim.py`: Blood's needs a program that runs TONE3000. Keep the Python one, or build that on the Blood rigd.
5. The window's colors: the desktop theme's, as today, or the app's own two looks.
6. When `host blood` and `router blood` get their first evening.

## Order of work here

1. The rig's commands: the live build, `up`, `down`, `record`, `stop`, `host`, `router`, `map`, `helper`; the app's own start without Python.
2. The pedal over MIDI: `syx`, `ports`, `send`, `monitor`, `pull`.
3. YouTube's sign-in, against a stand-in.
4. `install` and `uninstall`; album covers, against a stand-in.
5. Taking an installed tone back.
6. One command for the terminal tools, then `bootstrap.sh`.
