# What still needs the Python and the QML

Read from the code on 26 December 2026, at `blood-all` a818fe4, not from the table in blood-port.md. The proofs are the comparisons that
are in the repo; they weren't run again for this list, except for the rows that name `rig_commands.py`, `installed.py`, `effects.py`,
`pedal_midi.py`, `taken_back.py`, `youtube_signin.py` (all in `golden/app`) and `window.py`'s `own`, `installed` and `taken_back`: those ran the same day.
Later that day everything in `golden/app` and `runner/side/life.py` ran on one build with a trap in place of every `python` and `uv`:
nothing the app runs asked for one.
 **Nothing the launcher starts is Blood today:** `host` and `router` have no choice
file on the laptop, so the Rust rigd and the Python router play.

Who: *owner* means that only a try on the real thing is left. The other names are branches.

## What the launcher starts

| Runs today | What it does | In Blood | Missing | Who |
|---|---|---|---|---|
| `guitarmood.desktop`: `uv run … guitarmood` | Opens the app, or brings its window forward | `guitarmood window`; the entry's text is `shell/install.blood` (golden/shell/make_shell.py); `guitarmood install` and `uninstall` write it, the icon and Hyprland's rules (golden/app/installed.py, in made-up homes); it opens on the owner's own board and presets, read as board.py reads them (golden/app/window.py installed) | The owner's own first start. `guitarmood install --python` puts the Python launcher back; `blood/rehearse-switch` goes there and back on made-up state and lists every file that differs | owner |
| `app.py`, QML, bridges | The window | `app/`, `screens/`, one room a screen | The cameras (below). The rest that says "isn't connected" is on made-up screens only | blood-live-film |
| `engine.py` | Starts or joins the rig, the router, warnings, the way down | `shell/rig.blood`, `runner/`; its commands are `guitarmood`'s own, and the unit is the chosen host's (golden/app/window.py own: every Python on the PATH a trap); a song's echo and harmony at each preset change, and SW10's mute, from the router itself (golden/app/effects.py); a click on the board is the router's `press`, as the pedal's own (golden/app/window.py clicks, effects.py), and one list, `Translator.again`, tells a rig that starts or crashed the mute, the guitar's match and gate, EXP A's job, the pitch shift, the preset, the effects and EXP B's volume (effects.py start, crash) | The real rig hasn't been tried | owner |
| `qtractor_rig.py build` | Session and rigd's config | `guitarmood rig build`, the live one (golden/app/rig_commands.py) | No preset has a tail today, so the live build's WAVs are only covered by pedal/golden | done |
| systemd unit `rigd` | The audio host, Rust, started by `systemd-run` | `rigd/`, chosen with `host blood` (rigd/check/live.sh) | The owner's trial by ear | blood-rigd |
| `fcb_router.py`, inside the app | The pedal's addresses to the rig's messages | `router/` (golden/router/make.py); the window's reads `guitarmood rig layout` | The owner's trial | owner |
| `practice.py` in the router, `coach_worker.py`, `live_judge.py` | Learn's player, capture and scoring | `learning/`, `listen/` (golden/learning/check_session.py, golden/listen/check_listen.py) | A real guitar; its room is golden/app/learn.py | done |
| `metronome.py` | The click | `listen/metronome.blood` (golden/listen/make.py), rigd's own | By ear; its room is golden/app/learn.py alone | done |
| `gig.py`, `minigames.py` | Gig and the mini-games | `applogic/`, `playing/` (golden/app/gig.py, golden/app/games.py) | Adding a tab file from Gig | blood-live-play |
| `filming.py`, `render.py`, `qc.py`, `angles.py`, `cues.py`, `pipeline.py` | Film, render, check, queue | `filming/`, run as `guitarmood-film` (golden/filming/make.py). A Take's song and sound: `guitarmood rig take` (golden/app/take.py) | **The cameras: it opens none yet** (below) | blood-live-film |
| `youtube.py` | Sign-in, status, upload | `guitarmood youtube auth`, `status`, `setup-help`, `publish`, `finish` against a made-up Google (golden/app/youtube_signin.py, youtube_publish.py, window.py published). `publish` is a dry run without `--send`, and private; only the installed app, in its user's own home, can reach the real site (`app/outside.blood`) | The owner's own sign-in and first upload | owner |
| `studio.py`, `tabs.py`, `notes.py` | Songs, Backings, tabs, corrections | `guitarmood songs` (golden/songwork/check.py), `tabs/`, `listen/` | Nothing but the two models below | done |
| `tone_bridge`, `turns`, `gear`, `knobs.py` | Knobs and words | `guitarmood tone serve`, `guitarmood knobs` (golden/app/tone.py, golden/presets/cli.py) | Turning them on the real rig | blood-all |
| `calibrate`, `silence`, `tuner`, `guitar_match` | Listening to the guitar | `rigapp/` (golden/rigapp/make.py), `guitarmood guitar` (golden/app/guitar.py) | A real guitar | done |
| `health`, `drops`, `doctor` | `pw-top`, the journal, causes and fixes | the logic (golden/rigapp/make.py, golden/applogic/make.py), and the doctor's room with the journals, the silence watch and `drops.jsonl` (`golden/app/window.py only doctor`) | A real laptop's faults. The silence watch's two taps beside `rigd`: they have D64's settings, but only stand-ins so far | done |
| `vibe.py`, `retune.py`, `guitars.py` | Vibe, pitch shift, guitars | the logic (golden/rigapp/make.py, golden/applogic/make.py), and the rooms | Connect has only met a made-up TONE3000 (golden/app/window.py connect) | done |
| `fcb_setup.py` | Sets up a new pedal through `rig.py ports`, `send`, `monitor` | `rigapp/setup.blood`, its screen, on the commands below: `send` asks first and names the port (golden/app/window.py pedal_guide) | A real pedal | owner |
| `remote.py`, `remote.html` | The phone page | the server and pairing, `remote/` (remote/side/compare.py), and its room (golden/app/phone_acts.py, golden/app/window.py phone). UPLOAD asks first and the app holds to it (remote/README.md "What asks first") | A real phone on the Wi-Fi | owner |
| `history.py` | Undo | files and cells (pedal/golden/make_files.py); an installed tone, `guitarmood vibe revert` (golden/app/taken_back.py with real git, golden/app/window.py taken_back) | GitHub itself: `gh` is a stand-in in both | done |
| `covers.py` | Downloads album art once at the start | names and folders, `rigapp/covers.blood`; each missing one is fetched once, from a stand-in so far (golden/app/covers_fetch.py, window.py covers and cover_comes) | The real sites. A song's own cover comes from its file (golden/app/window.py paying) | owner |
| `theme.py` | The desktop's colors, followed live | `shell/theme.blood` (golden/shell/make_shell.py) | Nothing reads it: the window has its own two palettes | owner |

## What's typed or run by an agent

| Command | In Blood | Missing |
|---|---|---|
| `tone3000.py` check, build, docs, csv, map, tune, configure, search, models, cached, auth, connect | All twelve: `guitarmood tone3000` (golden/presets/cli.py, golden/presets/real.py) | After `tune` it runs `rigsim.py` with `uv`; without `uv` it says that the render didn't run (golden/app/installed.py) |
| `knobs.py` | `guitarmood knobs` (golden/presets/cli.py) | |
| `rig.py show`, `layout`, checks | `guitarmood rig show`, `verify`, `layout` (pedal/golden/make.py) | |
| `rig.py syx`, `ports`, `send`, `monitor`, `pull` | `guitarmood rig` and the same words (golden/app/pedal_midi.py). `send` needs `--port`, else it's a dry run; there's no `--legacy` | A real pedal |
| `qtractor_rig.py` up, down, host, router, build | `guitarmood rig` and the same words, and `status` (golden/app/rig_commands.py) | A real systemd. `up` starts Python's `helper` while the router is Python's |
| `qtractor_rig.py helper` | `guitarmood rig helper` (golden/app/effects.py) | Fretwise and Chromatic themselves: golden/app/helper.py has stand-ins, beside Python's calls. FILM's switches need the window |
| `qtractor_rig.py` record, stop, map | `guitarmood rig` and the same words (golden/app/rig_commands.py) | |
| `fcb_router.py` table, volume, bench | `guitarmood router` and the same words | |
| `youtube.py` auth, status, setup-help, publish, finish | `guitarmood youtube` (golden/app/youtube_signin.py, youtube_publish.py) | |
| `coach.py`, `studio_analysis.py`, `studio.py`, `guitar_match.py`, `rigsim.py` | `guitarmood coach`, `studio_analysis`, `studio`, `guitar_match`, `rigsim`; the old names work with `.py` too, and `qtractor_rig` is `rig`, `fcb_router` is `router` (golden/app/installed.py) | `rigsim` needs `RIGSIM_HOST` for a new sound |
| `notes.py show`, `cues.py`, `practice.py`, `filming.py`, `render.py`, `qc.py` from a terminal | The same work through the app's programs | Their old words |
| `guitarmood covers`, `install`, `uninstall` | The same words (golden/app/installed.py) | `covers missing` only says which aren't here |
| `bootstrap.sh` | `bootstrap-blood.sh`, beside it: no Python, nothing downloaded, nothing switched (golden/app/bootstrap_blood.py, with stand-ins) | A real fresh laptop. cargo still builds the Rust rigd |

## Can go

- With the switch: `biasfx2.py` with its step in `bootstrap.sh`, `blood_router.py`, `rig_host.py`, `coach_worker.py`, `quiet.py`, `guitarmood/tests`, the layout audit,
  `rig-host/export.py`.
- `rigsim_validate.py`: a one-off check of rigsim against recordings (its numbers are in the notebook).
- `rig.py syx` without `--universal`, `send --legacy`: the old layout for the pedal, which AGENTS.md forbids sending.

**The old Python stays in git, not in a folder.** 130 scripts in `experiments/` and 64 golden makers in `blood/` import it. At the switch
it gets a tag, `old-python`; to run one of them: `git worktree add ../old-python old-python`. The tag isn't made yet.

## The owner decides

Until they say otherwise: Qtractor stays as the fallback until they have played on the Blood host for a while; the note detector (Basic
Pitch) stays an outside Python like Demucs; the Python `rigsim.py` is kept; `biasfx2.py` goes at the switch.

1. The window's colors: the desktop theme's, as today, or the app's own two looks.
2. When `host blood` and `router blood` get their first evening.

## What's left before the Python can go, in order

1. **The cameras.** `filming.hands.Place.home` names no camera, so in the owner's home Cameras finds none, the pre-flight has no pictures and
   its check fails, so FILM IT's START stays off. Practice's own Take (Record, the pedal's SW4) works without one. Missing: the program that records one (`camera`), the list
   of USB cameras (`found`) and their live pictures (`clips`). Python opens them with ffmpeg; the recorder's own logic is ported and tested.
2. **The doctor's last sources:** the kernel's and PipeWire's journal (USB cuts), silence while the guitar plays, and writing the drop log
   itself. Nobody has them yet.
3. **The phone page** on a real phone: every check keeps it on 127.0.0.1.
4. **The owner's evenings** with `host blood`, then `router blood`, then `guitarmood install`: the real rig, pedal, guitar, cameras,
   sign-ins and covers have only had stand-ins. Each goes back with one command (`host rigd`, `router python`, `install --python`).
5. **The switch** (the coordinator): the tag `old-python`, `bootstrap-blood.sh` in `bootstrap.sh`'s place, then the files under "Can go" and
   the rest of the Python and QML. Outside Python that stays: Demucs, Basic Pitch, `rigsim.py`.
