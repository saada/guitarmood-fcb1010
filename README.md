# guitarmood-fcb1010

A free, Linux-native guitar rig that agents build and operate end to end: a Behringer FCB1010
drives TONE3000 (NAM captures + IRs) inside a generated session, and GuitarMood shows and drives
the board. No front-panel foot-dance, no MIDI-learn clicking: every sound, switch and session is
generated from plain files.

It's one program, `guitarmood`, written in [Blood](https://github.com/anomalyco/blood) 0.0.23 (`blood/`), with three small ones beside it:

- **`guitarmood window`** is the desktop app that starts, shows and closes the rig.
- **`guitarmood rig`** is the board and the session: `blood/pedal/tables.blood` declares the FCB1010 layout, the pedal holds one universal map,
  and `blood/router/` maps its addresses live, so a layout change never needs a flash.
- **`guitarmood tone3000`** builds the presets from `rigs/*.json` and `rigs/tone.csv`.
- **LEARN** (bank 9, `blood/learning/`) loops a song's Section slowed down, pitch unchanged, drills its weak spots or chains it from the last bar;
  **FILM** (bank 8, `blood/filming/`) records Takes with the cameras, makes a kept Take's Short and checks it before it can be uploaded.
- **rigd** (`blood/rigd/`, [docs/rigd.md](docs/rigd.md)) is the audio host.

`guitarmood help` lists every command. `blood/build-app ~/.local/bin/guitarmood` builds it, `blood/check-all` checks it. Two song tools are outside
Python programs that `uv` fetches: Demucs (stems) and Basic Pitch (notes). Until December 2026 the rig was Python, QML and Rust: that is the tag
`old-python`, and [docs/blood-trial.md](docs/blood-trial.md) has the way back to it. The scripts in `experiments/` need it too.

The repo started as `fcb1010-biasfx2`, automating Positive Grid BIAS FX 2 under Wine. The BIAS FX 2 section below is that retired rig, kept as history
(`biasfx2.py`, also under the tag).

## The layout: full pedal map

Declared once, as data, in `blood/pedal/tables.blood` (`guitarmood rig show` prints it). Everything is on
MIDI channel 1, except PC 2 (channel 2, the DAW's clean rig) and PC 3 (channel 3, its
harmony rig).

```
BANK 0  DREAM THEATER: one preset per album, rhythm at load, the lead as a pedal (two DOWN from 80s)
          SW1 IMAGES AND WORDS   SW2 I&W CLEAN   SW3 TRAIN OF THOUGHT   SW4 ToT CLEAN   SW5 OCTAVARIUM
          SW6 WAH      SW7 CHORUS   SW8 LEAD         SW9 DELAY          SW10 TUNER
          (LEAD = the album's lead pedal, +3 dB, mids and the solo delay, centered; DELAY = the delay
          on or off by itself. SW7-SW9 work on the cleans too, whose chorus is on at load)

BANK 1  MAIDEN (Brave New World / Dance of Death tone; GuitarMood starts here)
          SW1 MAIDEN HEAVY   SW2 MAIDEN CLEAN   SW3 MAIDEN ACOUSTIC   SW4 —   SW5 —
          SW6 WAH      SW7 HARMONY  SW8 LEAD         SW9 DELAY          SW10 TUNER
          (LEAD = Gers' GE-7 mid boost, +3 dB, mids; DELAY = The Evil That Men Do, 375 ms.
          SW8 and SW9 work on the clean and the acoustic too)

BANK 2  80s: one song preset per switch
          SW1 VAN HALEN I   SW2 VAN HALEN 1984   SW3 DEF LEPPARD PYROMANIA   SW4 DEF LEPPARD HYSTERIA   SW5 U2 STREETS
          SW6 WAH      SW7 CHORUS   SW8 LEAD         SW9 DELAY          SW10 TUNER

BANK 3  80s CLEAN: the chorused cleans, one song preset per switch (one UP from the 80s bank)
          SW1 IS THIS LOVE   SW2 RULE THE WORLD   SW3 EVERY BREATH YOU TAKE   SW4 HYSTERIA CLEAN   SW5 THIS CHARMING MAN
          SW6 WAH      SW7 CHORUS   SW8 LEAD         SW9 DELAY          SW10 TUNER

BANK 4  VARIETY: one song preset per switch
          SW1 COMFORTABLY NUMB   SW2 RADIOHEAD   SW3 NIRVANA   SW4 DJENT   SW5 PURPLE RAIN
          SW6 WAH      SW7 OCTAVER  SW8 LEAD (+ solo delay)  SW9 DRIVE  SW10 TUNER

BANK 5  MODERN: Randall Satan sounds (Ola Englund's rig) and Glenn Fricker's Stormblade, one preset per switch
          SW1 SATAN FULL RIG   SW2 SATAN 50 MODERN   SW3 SATAN 50 LOW TUNED   SW4 SATAN 50 LEAD   SW5 STORMBLADE
          SW6 WAH      SW7 OCTAVER  SW8 LEAD (+ solo delay)  SW9 DRIVE  SW10 TUNER

BANK 6  80s LEADS: classic 80s solo tones, one song preset per switch (one UP from Modern)
          SW1 WHO'S CRYING NOW   SW2 SWEET CHILD O' MINE   SW3 CRAZY TRAIN   SW4 MASTER OF PUPPETS   SW5 ERUPTION
          SW6 WAH      SW7 CHORUS   SW8 LEAD         SW9 DELAY          SW10 TUNER

BANK 7  LEGENDS: 60s-80s guitar heroes, one song preset per switch (the last bank: one UP from 80s Leads)
          SW1 PRIDE AND JOY   SW2 VOODOO CHILD   SW3 BOHEMIAN RHAPSODY   SW4 WHOLE LOTTA LOVE   SW5 BACK IN BLACK
          SW6 WAH      SW7 VIBE     SW8 LEAD         SW9 DELAY          SW10 TUNER

BANK 8  FILM: film a Section's Short, 3 Takes, the best kept (one UP from Legends; the preset keeps playing)
          SW1 START / STOP   SW2 RETAKE   SW3 HEAR LAST   SW4 KEEP   SW5 NEXT SECTION
          SW6-SW10: the top row of the bank your preset came from

BANK 9  LEARN: practice a song's Section slowed down (two UP from Legends; the preset keeps playing)
          SW1 PLAY / STOP (the first press of the day starts TODAY'S PLAN)   SW2 −5 %   SW3 +5 %
          SW4 DRILL: weak spots → chain → whole Section   SW5 NEXT (the plan's next step, else the next Section)
          SW6-SW10: the top row of the bank your preset came from

EVERY BANK:  EXP A = wah sweep (CC 27)    EXP B = volume (CC 7): heel silent, toe = 0 dB = YouTube level (rock it forward to reset)
```

| Switch | Sends | Does |
|---|---|---|
| Maiden SW1 MAIDEN HEAVY | PC 0 + PC 38 (ch 3, the harmony partner), CC 80 = 63, CC 81 = 0 | twin-guitar rhythm (Murray JMP-1 left, Smith JCM2000 right), LEAD and DELAY off |
| Maiden SW2 MAIDEN CLEAN | PC 1 (ch 1 + 2), CC 81 = 127 | the reverby clean with its chorus (its own 380 ms echo is always on) |
| Maiden SW3 MAIDEN ACOUSTIC | PC 2 (ch 1 + 2), CC 81 = 127 | electric-to-acoustic (Journeyman) |
| SW8 LEAD (every bank) | CC 110 on ch 12 (absolute), and CC 22 first when the song has a lead pedal | the song's **lead scene**: +3 dB (measured), a mid bump, the double off so the solo sits in the center, the solo delay where the record has one; plus the lead pedal in slot 1 (Dream Theater, Maiden). Again = the rhythm. Experiments D121 |
| SW9 DELAY (all but Variety and Modern) | CC 40 on ch 12 (absolute) | the song's own delay on or off (on at load in U2 Streets, Who's Crying Now, I&W Clean and the 80s cleans whose record has it) |
| Song SW1–5 (banks 0, 2–7) | PC 34, 33, 36, 35, 37 (Dream Theater), 3–7 (80s), 18–22 (80s Clean), 8–12 (Variety), 13–17 (Modern), 23–27 (80s Leads), 28–32 (Legends); CC 80 = 63, CC 81 = 0 | loads the song; resets the scene state |
| SW6 WAH | CC 20 (toggle) | Guitarix wah (DAW); EXP A sweeps it |
| SW7 HARMONY / CHORUS / VIBE / OCTAVER | CC 25 (toggle) / CC 20 on ch 12 (absolute) / CC 92 / CC 21 (toggle) | Maiden: twin-lead harmony a third up in E minor; Dream Theater, 80s, 80s Clean and 80s Leads: the song's own chorus in rigd's effects section, on at load where the record has it (nothing on a song whose record has none); Van Halen I, 1984 and Eruption: the Phase 90 instead; Nirvana and Purple Rain: their chorus instead of the octaver; Legends: a Uni-Vibe-style 4-stage phaser (LSP, DAW, before the amp) at the song's rate, depth and mix (CC 93–95); Variety/Modern: octave down |
| Variety/Modern SW9 DRIVE | CC 23 (toggle) | the song's drive pedal (Modern: the Fortin 33 or Solar CHUG) |
| SW10 TUNER | CC 28 (toggle) | mutes the rig and turns GuitarMood into a tuner on the dry input (without GuitarMood: the Fretwise bar plugin); press again to play |

Every song switch loads **exactly that song's effects** (D121): its delay, chorus, double and reverb
come with the Program Change, LEAD goes off, and the burst switches the wah, octaver, vibe and
harmony off by absolute CCs, so nothing of the last song's plays on. The effects are rigd's
(`fx` in each preset, docs/rigd.md). **Under Qtractor there is no effects section:** the
rig still starts and plays every song's dry amp sound with the wah, octaver, vibe, harmony, lead
pedal and drive, but has no delay, reverb, chorus, double or lead lift.

**Whose solo?** Both guitarists play at once, Murray left and Smith or Gers right. To tell
the soloists apart, switch pickups: neck for Murray's fluid legato, bridge for Smith's and
Gers' bite. LEAD then adds the push on top; SW9 adds the delay.

## GuitarMood: the rig as an Omarchy app

GuitarMood is the rig's face. Open it and the rig starts; close it and the
rig is saved and shut down. It shows the board as it sits under your feet, live: the bank
and era, what every switch does in that bank, which scene and toggles are on, both
expression pedals, the song's key, tempo and solo echo, and what UP/DOWN would take you to.

```
guitarmood install   # once: Omarchy launcher entry + Hyprland rules
```

Then **SUPER+SPACE → GuitarMood** turns the rig on and **SUPER+W** turns it off. Launching
it again only focuses the window, so there is never a second rig.

- **Two-way:** click a switch (or press **1–9, 0** for SW1–SW10) and the rig switches exactly as
  if you stomped it. GuitarMood sends the same messages the FCB would, taken from the layout
  `blood/pedal/tables.blood` uploads, into the same Qtractor port. Clicking a bank in the setlist or the UP/DOWN
  tile (or pressing **↑/↓**) only shows that bank: nothing plays until you press one of its
  switches (a click, 1–9/0, or the pedal), and the sound playing stays as it was (experiments D100).
  The FCB1010 itself can't be told what happened, so its display keeps its own bank, and
  GuitarMood marks the press "on screen". Toggles work from any bank on the pedal.
- **Tuning:** **TUNING − 0 st +** in the header (or **[ / ]**) shifts the whole rig a semitone
  per press, −12 to +12, from whatever the guitar is tuned to: TONE3000's input pitch shifter, on
  every preset and all three instances. **0 is the shifter off**; click the number to go back
  there. The guitar stays as it is and you play the same shapes: a C-standard six-string song on
  the seven-string's top six strings (E standard) is **−4** (experiments D88). Presses add up
  while the number pulses, and the total applies once they stop for a moment.
  **On rigd (the default host) it's live:** a 0.2 s pause after the last press, then GuitarMood
  sends a retune message (SysEx `F0 7D 01 <st+64> F7`) to rigd's `FCB` port and rigd moves
  TONE3000's two pitch params on all three instances within a cycle. No restart, the scene and
  DAW toggles stay where they are, and rigd's state file confirms it in about 50 ms (experiments
  D89). It then writes the `*` row's `pitch_st` in `rigs/tone.csv` so `guitarmood tone3000 build` and the next start keep it.
  **On Qtractor** (and a rigd older than D89) it writes the same files, then restarts the rig
  (the STARTING overlay, as at launch): the shifter is global, no Program Change moves it, and
  there a rig start is the one thing that sets it (experiments D33). The FCB router reconnects
  by itself and GuitarMood presses the scene or song you were on again. DAW toggles (wah,
  chorus, harmony, vibe) come back off, as at any start.
  After that restart GuitarMood saves the session and checks each instance's pitch shifter: the button goes
  back to steady only when all three match, and the footer says which one missed if not. While
  shifted, a yellow "−4 semitones · pitch shifted" chip sits next to the key: the shifter adds
  11–31 ms (rigd's own downshift adds none to a pick attack, D122). 0 turns it off. TUNING is the
  whole rig's: no preset change moves it (D124), and no Section or song does (D138).
- **Whammy (a guitar with no tremolo):** a guitar profile with `"exp_a": "whammy"` (both Boden
  profiles) turns EXP A into a pitch pedal and SW6 into its on/off, in every bank. Picking the
  guitar switches it live, and the board shows SW6 as WHAMMY and EXP A as the pitch ("-7.0 st").
  - **Toe:** no shift. At rest the stage is dry: bit-exact, no latency.
  - **Rocking back:** the shifted path fades in over 100 ms and the pitch glides down (a 14-bit
    pitch bend that the FCB router smooths between the pedal's 7-bit steps).
  - **Heel:** the bar all the way down, strings slack, on every preset. The travel follows a
    Floyd Rose's tension curve: a small rock is a wiggle, the last third is the dive bomb (D49).
  - **Back at the toe:** the pitch glides home, and after 250 ms the stage fades back to dry.
  - **While it shifts:** it plays about 10 ms late and drops everything above 6 kHz. Near 0 st it
    runs about 2 dB quieter, and the dive's level is trimmed (experiments D39).
  - The JP70 keeps its wah.
- **Guitars:** the **GUITAR** chip in the header (or **G**) opens the guitar list and calibration.
  Every preset is voiced and levelled on the JP70, so another guitar gets one stage in front of
  the whole rig, **Guitar Match** (x42 fil4, first on the Heavy track, before the tuner mute, the
  Selector and the harmony tap). It holds a level trim and six bands on TONE3000's EQ bands that
  make that guitar hit the amps the way the JP70 does. The DI track still records the raw guitar.
  - **Pick** the guitar that's plugged in. Its match moves live (CC 108–114, no restart), and the
    next rig start builds the session with it. Shipped profiles live in `rigs/guitars/`: the JP70
    (the reference, flat) and the Strandberg Boden Original N2.7, one guitar whose **Voice 1 / Voice 2**
    (its push/pull knob) are chips on its row, each voice with its own calibrated match.
    Calibrated copies and new guitars are saved in `~/.config/guitarmood/guitars/`, so the repo
    never changes. **reset** brings back a shipped profile, and **delete** removes a guitar you
    made.
  - **Calibrate:** press **● Calibrate**. Pick each open string 4 times, then play your usual
    riffs. GuitarMood listens to the dry input (`pw-record` at the rig's quantum) until it has
    30 s of playing, and shows the input level, the note it hears and a clip warning. It then
    compares the attacks of the notes both guitars played with the JP70's DI takes
    (`rigs/guitars/jp70.fingerprint.json`) and offers **Use level match**, or **Save new** to keep
    it as a new guitar (another switch position or voice). In simulation the level came out within
    0.5 dB when the playing was like the JP70 takes (open strings, palm mutes, riffs). With
    different material it was up to 4 dB off (experiments D37), so play the phrase.
  - **Tone** is matched only from the same phrase on both guitars. From free playing the
    estimate was off by up to 6 dB per band, because what you play moves the spectrum more than
    the pickups do (D37). So calibrate the JP70 once, **Save as tone reference**, then calibrate
    the other guitar with the same phrase, and **Use level + tone** appears. Without that, the
    guitar keeps its own tone and only its level is matched.
  - Calibrating the JP70 itself measures today's input gain against the takes the presets were
    levelled on.
- **Now playing:** under the top bar is the sound that's on (scene or song), the record it's after,
  and its signal path drawn as a **pedalboard**. Real-looking gear, cabled left to right: the
  plugged-in guitar, the wah, stompboxes, the amp head, the cab, the delay and reverb, the second
  rig of a dual preset, the DAW chorus, vibe, octaver and harmony, and last on every board the
  **High Cut**, a 24 dB/oct low-pass at 7 kHz (10 kHz on cleans, 16 kHz on the acoustic) that
  takes the fizz off the top and leaves the presence alone (`blood/applogic/`, experiments D91).
  - Knobs show the settings the preset records. They're parsed from the capture labels ("D0 T6
    L10", "V4 T6 M7 B5", "3 o'clock", "dimed"), from the effects section's
    numbers (delay, reverb, double, chorus, LEAD: dB against the dry guitar), and from the vibe's. An amp capture without
    recorded settings shows TONE3000's tone stack. A knob nobody recorded isn't drawn.
  - A ringed knob turns: drag it up or down, or scroll (Shift for fine steps), and the playing
    preset changes live and is kept in `rigs/tone.csv`: the delay's level, time and feedback, the
    reverb's, the double's and LEAD's level, the chorus's mix (D121). They move at once, with no reload.
    A preset that still has its delay or room inside TONE3000 turns its MIX with a reload. Clicking anywhere else on the pedal still stomps it (experiments D90). The High Cut's
    **FREQ** knob turns the same way and moves at once, with no reload (D91).
  - The knobs are the repo's `blood/presets/knobs.blood`, and VIBE's tuner turns the same ones
    (`guitarmood knobs "Maiden Heavy" hicut.freq=6000`), so whatever the agent changes is a knob
    you can see and turn back.
  - A dot on a knob's ring means it's off the preset as shipped. **Double-click** it (or hover it
    and press Backspace) and it turns back, heard at once like a turn. Right-click a pedal, or
    hold it, for **Reset this pedal's knobs** and **Reset all knobs on this preset**. Hover a knob
    to read its value and, if it's turned, where it shipped. Every turn and reset is in HISTORY (H),
    and Ctrl+Z puts the knob back and plays it (experiments D92).
  - Colours follow the real gear: a TS9 is green, a DS-1 orange, a Marshall head black with a gold
    panel.
  - A lit LED means it's in the sound. Bypassed gear dims. "?" means a joined rig can't know until
    the next press.
  - Below it, **THE RECORD** lists the gear the artist actually used (each preset's `record`
    field). A solid chip is documented, "?" means reported, "~" means inferred.
  - **The gear is the footswitch.** Each piece a switch toggles in this bank wears its number
    (SW6 wah, SW7 chorus, vibe, harmony or octaver, SW8 lead, SW9 delay or drive), and clicking it
    stomps that switch, exactly as the FCB would. A press from either flashes it. So the board
    shows SW1–SW5 (the scenes or songs) and UP/DOWN as tiles. The tuner is a pedal too, the first
    after the guitar (SW10, LED meter), and **▶ PLAY** on the tuner screen goes back.
  - **Bank names:** each bank has a display name and a tagline (`blood/app/files/bank_names.json`,
    keyed by its title in blood/pedal): Guitar Heroes, Arena Rock, Chorus & Jangle, Alt & Beyond, Modern
    Metal, Legends, Iron Maiden, Dream Theater. They lead the header and the setlist.
  - **VIBE (V, or ✦ VIBE in the top bar):** describe a **song**, an **album preset** or a **whole
    bank**. Claude Opus builds it the way every preset here was built (`blood/rigapp/vibe.blood`):
    - It researches the record's rig with sources, picks captures, writes the preset (with `record`,
      voicing and album), levels it with rigsim (−14 LUFS, cleans −15, LEAD +2.5–3 dB), places it
      on a free switch or a new bank, runs the tests, and opens a PR.
    - Each job runs headless (`claude -p --model opus`) in its own worktree on a `vibes/…` branch. It's
      detached, so it keeps going if GuitarMood closes, and the panel shows its live log.
    - The agent works from a tool allowlist. It can never build, touch the live rig, send MIDI or
      merge.
    - **Tune this sound** is tone by words for the preset you're playing ("the lead is too fizzy and
      thin on the low strings"). The agent renders it with your DI first, tunes it with the
      rigs/vocab.csv words (or tone.csv columns where no word fits), keeps the level within 0.3 LU,
      and renders it again. **A · before** and **B · after** then play the two renders in your
      headphones, looping at the same level, and switching keeps your place. Every job runs with
      `TONE3000_NO_LIVE=1`, which makes `blood/presets/` refuse `build`, `configure` and `tune --apply`.
    - **Add a pedal** puts a TONE3000 capture (a boost, a drive, another amp or cab) into the playing
      preset's fixed slot ("a Klon-style boost on SW8 for the solos"). It never moves the other slots,
      keeps the level (a lead boost +2.5–3 dB), and leaves the same before/after A/B. The board offers
      it too: **+ PEDAL** at the open end of the pedalboard opens VIBE on it.
    - **An empty switch** (a "—" tile) reads **+ New preset** under the mouse: clicking it opens VIBE
      on a song for that bank and switch.
    - **Install & play it** merges the PR, closes the rig, updates this checkout and restarts
      GuitarMood on the new preset (the restart rebuilds presets and session). **Discard** closes the
      PR and removes the branch. One job runs at a time, and a song takes Opus roughly 10–25 minutes.
    - **TONE3000 sign-in:** the catalog's public storage refuses downloads since late 2026 (HTTP 403).
      Without a sign-in, vibes use the captures already downloaded (`guitarmood tone3000 cached`). To
      unlock the whole catalog, paste a publishable key (tone3000.com/settings → API Keys) into
      the panel's **Connect** and enter the code it shows at tone3000.com/activate (OAuth device
      flow). The tokens stay in `~/.config/guitarmood/tone3000.json` (0600), and `blood/presets/` sends
      them only to tone3000.com when a capture isn't cached, never on to a host it redirects to.
      `guitarmood tone3000 auth` shows the state. The sign-in covers capture files only: catalog lookups
      (`search`, `models`, a tone not cached yet) use the site's public key, so if the catalog answers
      401 they stop there, signed in or not. Cached tones still build.
  - **Search (/ or Ctrl+K, or SEARCH in the top bar):** finds any scene or song across the banks by
    song, artist, album, year, bank or preset (every word must match), and every song in
    `rigs/songs.csv` (the song recipes below: "The Trooper" finds Maiden Heavy) with its one-line
    "how to play it". ↑↓ choose, **Enter** loads that bank and presses that switch, exactly as the
    pedal would. Esc closes.
  - **Album covers** are on each song or scene tile (like a record sleeve), on the "now playing"
    card and in the setlist. `rigs/albums/index.json` maps each preset to its record (artist,
    album, year); captures that aren't records have none. The images come from the Cover Art
    Archive (MusicBrainz) and are kept in `~/.config/guitarmood/covers/`, never in the repo.
    GuitarMood fetches any missing ones in the background at launch, or run
    `guitarmood covers`.
  - **The guitar lies on the board**, on its card, in the guitar list and in the top-bar chip. It
    shows its photo, `~/.config/guitarmood/guitars/<id>.png` (or .jpg/.webp, or the profile's
    `image`): a front shot with the background cut out (product shots on white work, for example
    `magick in.jpg -alpha set -fuzz 7% -fill none -floodfill +0+0 white -trim +repage out.png`).
    Photos stay on the machine and never go in the repo. A guitar without one is drawn from its
    profile's `look`: shape `superstrat` or `headless`, burst colours and hardware colour.
  - Every press flashes the switch or the gear it landed on, from the pedal or the screen.
- **Tuner (SW10, or T):** the rig mutes as before (Qtractor's Tuner Mute) and the window turns into
  a tuner reading the dry input, before the Guitar Match stage. It shows the note and octave, a
  needle over ±50 cents with a green ±2-cent zone, and a strobe that drifts right when sharp, left
  when flat, and stands still in tune. Below that is every string of the plugged-in guitar's
  tuning (its profile's `tuning`) with the one you're playing lit, its cents, and a ✓ once it has
  held in tune. A ring closes around the note when it's held. A4 is adjustable from 425 to 455 Hz
  and kept in `~/.config/guitarmood/tuner.json`. Accuracy: under 0.3 cents on synthetic strings,
  and under 0.25 cents with stiff wound strings, where period-only tracking reads 2–7 cents sharp
  (experiments D40). `GUITARMOOD_FRETWISE=1` brings back the Fretwise panel.
- **Autoscale:** everything is sized from the window, so any tile works. A wide tile adds the
  setlist; a small one shrinks to the scene name plus the toggles that are lit.
- **Themed:** colours come from the active Omarchy theme (`colors.toml`) and follow a theme
  switch live. The font is the system monospace.
- **Out of sight:** Qtractor opens on a hidden special workspace; **SUPER+CTRL+G** peeks at it.
- **One source of truth:** GuitarMood does the helper's job itself: it sends the per-song echo
  and harmony key, and runs the SW10 tuner. So the tuner light on screen is the real state.
  If the rig was already running (`guitarmood rig up`), GuitarMood joins it. It takes over
  the helper, reads the wah, harmony and tuner states from the running session, and shows
  "?" on anything only a press can tell (bank, scene, TONE3000 blocks) until you press a switch.
- **The state model** follows the rig's own rules. Wah, octaver, vibe and harmony are plugins
  that a song change switches off (D121). LEAD, DELAY and the chorus are rigd's effects section and
  boost and drive are TONE3000 blocks: every preset load puts them back to the preset's state. A scene is read from the CC 81 that
  ends each scene switch's burst. The FCB's UP/DOWN send no MIDI, so the bank shown is the one
  your last press came from.
- **Self-installing:** a fresh start (not a joined rig) first rebuilds the TONE3000 presets from
  `rigs/` and `tone.csv` (`tone3000.build`, cached, about 2 s), then the session. A merged preset
  change is live on the next launch. If the build fails, the rig starts on the installed presets
  and the footer says why. `GUITARMOOD_NO_BUILD=1` skips it.
- **Clean shutdown:** closing the window, logging out (SIGTERM) or Ctrl-C all close the
  tuner, save the session (SIGUSR1) and quit Qtractor.
- **Health strip (footer):** while the rig runs, four dots show whether it's playing right
  (`blood/rigapp/`, from the same evidence as "Measure, then claim"):
  - **AUDIO** gives Qtractor's share of each cycle (B/Q) and its dropouts in the last minute,
    from one persistent `pw-top -b`. It turns amber at 70 % or 1 dropout, and red at 90 % or 5.
  - **USB** turns red for 10 minutes after the audio interface (or a hub above it) drops off USB,
    and amber after a reset or a device on its hub failing to connect.
  - **PRESET** turns amber when a preset change logs no `Loaded preset:` line in TONE3000's log
    within 2.5 s. GuitarMood reads only those lines, because the folder holds sign-in tokens.
  - **DISK** shows the space free for recordings, amber under 5 GB and red under 1 GB. It's shown
    even with the rig off when space is low.

  A problem's words show in the footer's status line, and hovering a dot shows its detail.
- **Drops & cuts (D, or click the strip):** a log of every click and every silence, with when,
  what was going on and the likely cause (`blood/rigapp/`, experiments D62). It's passive: journals,
  sysfs, /proc and `pw-top`, with no audio node added.
  - A **drop** is a dropout (pw-top's ERR rising). It's logged with the preset, Qtractor's load, the
    quantum, the CPU temperature, the busiest processes and whatever joined the graph just before.
  - A **cut** is the audio interface leaving USB (the kernel's journal, with the hub that took it)
    or PipeWire losing the device. One hub dropping is one incident, and its length comes from when
    the device is back.
  - **USB** trouble that didn't cut (a reset, a device on the same hub failing to connect), and the
    graph's quantum leaving the rig's (what an OBS PulseAudio capture did), are logged too.
  - The log is `~/.local/state/guitarmood/drops.jsonl` (`GUITARMOOD_DROPS`). On start it catches up
    from the journals since its last entry, so a cut while GuitarMood was closed still shows.

`blood/check-all` runs every package's tests and compares it with answers kept in `blood/golden`.

## Practice guide

### Once

1. **Install** the packages from "DAW rig" below and the Fretwise tuner (`omarchy plugin add https://github.com/WayneKruger/omarchy-fretwise.git --enable`). Run `./bootstrap.sh` to build every preset and the session, then `guitarmood install`.
2. **Set up the FCB1010, once:** open GuitarMood and press **SET UP THE PEDAL** on the banner (or **F**).
   The guide takes you through it: pick the MIDI interface, put the pedal in receive mode, SEND, hold DOWN to save,
   calibrate the expression pedals, then press every switch and rock both pedals to check it. It puts the
   universal address map on the pedal; every layout change after that is software, so you never do this again.
   (A pedal that was set up before is recognised the first time you press a switch.)
   The rest of the way to a first scored pass and a kept Take is **SETUP** (the footer chip, **?** or **F1**;
   a new install opens on it): one checklist, *to play* (real-time audio, the interface, the pedal, your guitar,
   a sound check), *to learn* (a song, its Backing, a Section, a scored pass) and *to film* (cameras, a kept
   Take, YouTube, the phone), then TONE3000. Each step is one screen that ticks itself off from what GuitarMood
   finds, its button opens the panel that does it, and any step can be skipped (experiments D70, D103).
3. **Real-time audio:** add your user to the `realtime` group (`realtime-privileges`) and log out and back in. `~/.config/pipewire/jack.conf` turns rtkit off for JACK apps, because rtkit's 200 ms cap kills Qtractor.
4. **Gain staging:** set the Scarlett's monitor knob to your loudest comfortable level. The Linux output (sink) stays at 100 %. Play Spotify or YouTube at 100 %: the guitar is levelled to sit just above it.

### Every session

1. Plug in the Scarlett (guitar in **Input 2**) and the FCB, then open **GuitarMood** (SUPER+SPACE). It takes about 10 s and starts on the Maiden bank (bank 1; Dream Theater is one DOWN, bank 0).
2. **Tune:** press SW10 (or **T** in GuitarMood). The rig mutes and GuitarMood becomes a tuner: the note, a needle and a strobe, and every string of the plugged-in guitar. Tune, then press SW10 again.
3. **Pick a bank** with UP/DOWN. In the Dream Theater, Maiden, 80s, 80s Clean, Variety, Modern, 80s Leads and Legends banks each of SW1–5 is a song (Dream Theater: one per album and its clean; Maiden: heavy, clean, acoustic; in both, SW8 LEAD and SW9 DELAY are pedals). Dream Theater is the first bank, one DOWN from Maiden. 80s Leads is one UP from Modern, and Legends, the last bank, one UP from 80s Leads; its SW7 is **VIBE** (a Uni-Vibe-style phaser at each song's rate) instead of the chorus. The 80s Clean bank is one UP from the 80s bank: the chorus these songs live on is on when they load, at each song's own rate, depth and mix, and **SW7 CHORUS** switches it.
4. Play along with the track in Spotify or YouTube.
5. **Record** a take: `guitarmood rig record` / `stop`. It saves the full rig and the dry DI in `~/Music/fcb-rig/`, so you can re-amp later.
6. When you're done, close GuitarMood (SUPER+W): it saves and stops the rig.

### Practice a Section slowed down (LEARN, bank 9) and film it (FILM, bank 8)

The LEARN bank (bank 9, two UP from Legends) loops one part of a song in your headphones,
slowed down with its pitch unchanged, and records nothing (`blood/learning/`, experiments D54).
The FILM bank (bank 8, one DOWN from LEARN) films it (step 4). Both are software: the router
maps their switches live, so the pedal needed no new flash (experiments D100).

| LEARN (bank 9) | | FILM (bank 8) | |
|---|---|---|---|
| SW1 | PLAY / STOP the loop; the day's first press starts TODAY'S PLAN | SW1 | START / STOP: the first press arms the Section, the second rolls 3 Takes |
| SW2 | −5 % | SW2 | RETAKE: this Take again |
| SW3 | +5 % | SW3 | HEAR LAST: the last Take in your headphones (again: stop) |
| SW4 | DRILL: weak spots → CHAIN → whole Section | SW4 | KEEP: stop now and keep |
| SW5 | NEXT: the plan's next step, else the next Section | SW5 | NEXT SECTION |

SW6–10 stay the top row of the bank your preset came from, in both. `guitarmood rig show` prints it.

1. **Make the Section in the STUDIO** (GuitarMood: `Shift+S`, or STUDIO in the SHORTS panel; experiments D57):
   - **+ ADD SONG** (or drop a song file you own on the window). It's copied to `~/Projects/shorts/records/`,
     and its **Backing** is queued: Demucs separates it while the rig is closed (about 2–5 minutes a song,
     paused if you open the rig), and a notification says when it's ready.
   - **Name the part** ("the unison, part 1") and **ASK CLAUDE**: in a minute or two it puts FIRST NOTE and END
     on the waveform, with its reasons. The waveform shows the song (blue) and its guitar (orange).
   - **Listen and adjust:** click the waveform to play from there (Space pauses), drag the markers, nudge them
     ±0.1 s or set one at the playhead (◉ HERE). HEAR plays the song or a Backing. CUE (where each pass starts)
     follows FIRST NOTE with a two-bar run-in.
   - Pick what the Backing removes (guitar, or guitar + vocals) and **SAVE & PRACTICE**.
   - **SOUND** (experiments D100): a Section remembers the preset it plays on. A new
     Section gets the song's preset by itself when `rigs/songs.csv` knows the song, or its album
     (`rigs/albums/index.json`) or artist has one preset. **USE WHAT'S PLAYING** takes the preset
     you're on, **NO PRESET** leaves whatever is on. Starting practice or filming on the Section
     loads that preset once, before the first note, never mid-pass. **RECORD'S TUNING − / +** keeps
     how far the record is from your guitar's tuning. It's a number, not the rig's pitch: when the
     rig is elsewhere as a Section or a GIG song starts, GuitarMood says "The record is 1 semitone
     down: set it with the pitch buttons", and you press them or don't (experiments D138).
   - From a shell: `guitarmood studio songs | add FILE | queue ID`, and `guitarmood studio_analysis overview ID`.
2. **Go UP to bank 9.** A Section with a SOUND loads its preset as it starts; one without plays
   whatever preset you picked (e.g. bank 0, SW3 TRAIN OF THOUGHT). Only the bottom row changes:
   SW6–10 are still that bank's wah / chorus / lead / delay / tuner, and both expression pedals work.
3. **SW1** starts the loop at **50 %** (the day's first SW1 starts TODAY'S PLAN instead, below).
   **SW3** speeds it up 5 %, **SW2** slows it 5 %, up to 100 %.
   The speed is remembered per Section, so the next session picks up where you stopped. SW1 again stops it.
   **SW5** moves to the **next Section** of the library (the plan's next step while a plan runs).
   **Headphone cues** (`blood/learning/`, experiments D100): the speed is spoken on SW2/SW3 ("eighty five"), a
   soft chime marks a clean pass and a rising one the trainer or the chain stepping up, SW4 says
   "weak spots", "chain" or "whole section", and FILM says "take two of three". They're short files
   in `sounds/cues/` played into the interface, quiet (−20 dBFS peaks), and a chime that comes while
   you're playing the notes waits for the loop's run-in. The CUES chip in Practice (or
   the phone) turns them off.
   In GuitarMood, **▶ SHORTS** (or `S`) lists the Sections: click one to practice it, and pick
   **SONG** or **BACKING** (the record with the guitar removed, where the Section has one).
   The library is `~/Music/fcb-rig/shorts/sections/*.json`; Takes always play the song.
   **Lean on the record's guitar, then fade it out** (experiments D79): with BACKING playing, **GUIDE**
   (OFF, 25 %, 50 %, FULL) plays the record's own guitar stem under it at that level, and changes it live
   with no restart. **HEAR, THEN PLAY** alternates the loop: one pass with the guide at full to listen,
   the next at your level to play, and only your passes are scored. Both need the Section's Backing.
   **How close was that pass?** While the loop plays, GuitarMood listens to your dry guitar, and each time round
   it scores the pass 0–100 against the record's own guitar (its Demucs stem; `blood/learning/`, experiments D59/D60): the
   notes you hit within ±60 ms, on the right pitch class, and how tight they were. A pass you only listened to
   isn't scored. The score shows as a toast, and in the SHORTS panel:
   - **BARS:** the Section's bars, each coloured and filled by the notes you **missed** there (blue under 5 %,
     light blue 5–15 %, orange 15–30 %, vermillion 30 % or more): across your last passes once a bar has 4 scored
     passes over it, the last pass until then. Your three weakest bars carry a small 1, 2, 3. Tap two bars to
     **loop just those** (from one bar before), **ALL** for the whole Section.
   - **DRILL WEAK SPOTS** (experiments D71): loops your weakest bar (and the bar beside it, if that one is weak
     too) with its usual run-in, at the fastest speed it ever came out clean (else 10 % under the slowest you
     played it), and turns the TRAINER on, so it speeds up as it comes out clean. It ranks bars by notes missed
     only: that's what repeated between halves of your real passes. Timing (±ms) and pitch ("rough") are shown
     beside it, not ranked. A pass that lined up a note off (pitch under 50 %) is left out. On the pedal it's
     **SW4** in bank 9.
   - **CHAIN** (SW4's second press, experiments D100; backward chaining): loops the Section's **last bar**, and
     each clean pass adds the bar before it, until the whole Section goes round; then it says "chain done"
     and plays the whole Section. The speed stays where it is (the trainer waits while it runs). SW4 again
     goes back to the whole Section. With no weak spots ranked yet, SW4 goes straight to the chain.
   - **CLICK:** OFF, COUNT-IN (the beats before the first note), or ON. The click is on the record's own drummer,
     so it stays on the beat at any speed. Sections without a steady beat get none, and say so.
   - **TRAINER:** ON speeds the loop up 5 % after 3 **clean** passes in a row (≥ 93 % of the notes, ≤ 10 % extra,
     ≥ 75 % within ±25 ms).
   - The line under it is every pass's score over time, green dots clean, with the speed beneath.
   The first few passes also learn your rig's latency, then keep it. All of this is checked on synthetic
   passes only: it hasn't heard your real playing yet. In unisons, a keyboard note Demucs left in the
   stem counts as one to play. `guitarmood coach score DI.wav SECTION.json SPEED` scores a WAV from a shell, and
   the last 12 passes' DI are kept in `~/Music/fcb-rig/shorts/passes/`.
   **Am I getting better?** **PROGRESS** (`P`, or SHORTS → PROGRESS; experiments D72) reads the pass log: your
   day streak, minutes played a day over four weeks, and each Section's personal bests (the fastest clean
   pass, the best score). Per Section it charts score, timing and pitch a day, as the median at the speed
   you played most that day. A pass that sets a best says so in the toast ("New best: clean at 85 %"), and
   the phone shows the Section's best and the streak. Scores only compare under one score rule. A pass
   scored under an older rule is scored again from its kept DI, quietly, while the rig is up and Practice
   is idle (`practice-rescore.jsonl`, the log itself is never rewritten). One whose DI is gone counts in
   minutes and the streak only.
   **What do I practice today?** **TODAY'S PLAN** (the chip at the top of SHORTS, or the phone; experiments
   D74) is about 20 minutes built from your own passes, on the Section you practiced last: a **WARM-UP** (a
   Section that already came out clean, 10 % under that speed), **WEAK SPOTS** (exactly DRILL WEAK SPOTS; until
   a bar has 4 scored passes, **FIND WEAK SPOTS** plays the whole Section so they can rank), a **SPEED LADDER**
   (the trainer on, from your best clean speed), **PERFORM** (one whole pass at your best clean speed; at
   100 % it's a Take that waits for SW4 keep or SW5 discard, never kept for you) and an optional **REVIEW** of
   the Section you've played longest ago. Each step sets the Section, loop, speed and trainer, and moves on
   when its time is up **and** the pass ends, never mid-pass. On the pedal, the **day's first SW1** in bank 9
   starts it, **SW5** is **NEXT STEP** while a plan runs, and SW1 pauses (time only counts while you play).
   Each step's Section loads its own SOUND, and "next step" is heard. A plan survives a
   GuitarMood restart the same day: SW1 or RESUME picks it up. At the end it says what moved: minutes,
   passes, the best clean speed before and after, and the drilled bars' share of notes missed before today
   and today, with the caveat that one session is one point. A new user gets FIRST PASSES at 50 % instead.
   **What's next for each song?** **PIPELINE** (`I`, SHORTS → PIPELINE, or GET STARTED's good to know;
   experiments D75) shows every song you added in STUDIO as a card on its way to a public Short: imported,
   Backing ready, Sections marked, practicing, **ready to film**, filmed, rendered, checked, uploaded, public.
   Each stage is read from the files, and each card has one button for what to do next (mark Sections, start
   today's plan, practice a Section at a speed, FILM IT, render, check, upload, or make it public in the
   YouTube app). NEXT UP at the top is the first of them. A song is ready to film when **every Section has 3
   clean whole passes at 100 %** under today's score rule; until then its card says what each Section still
   needs ("unison, part 1: 1 of 3 clean at 100 %; best clean 85 %"). TODAY'S PLAN centres on the song
   closest to that gate (among the Sections played on your last day), and a filmed song's Sections come
   back as its REVIEW once a day.
   **What does the record play here?** **NOTES** (`N`, or SHORTS → NOTES; experiments D61) shows the Section as
   seven-string tab, transcribed from the record's guitar stem. It shows the bars and your loop, your weakest
   bars shaded (WEAK 1–3), and a ▲ with a thick ring on each note you missed in at least half of your last
   passes (more than half of those marks come back in your next passes: D71). While
   Practice plays, the tab scrolls under a playhead at the loop's speed. Otherwise drag it to read ahead.
   **TOP LINE** keeps only the highest part: a solo opens on it, so the rhythm guitar under it stays out of
   the way. **ALL** shows every note in the stem. The fingering is a suggestion that keeps your hand in
   position, not the record's own tab, and any keyboard Demucs left in the stem shows up as notes. A song's
   first open transcribes it (`guitarmood listen transcribe SONG_ID`, about 20 s; the first run also
   installs the model, about 1 GB) into `stems/<id>/notes.json`. `guitarmood tabs show SONG_ID` prints its tab in a shell.
   **The live tab** (experiments D78): after each scored pass, the notes it covered are marked **hit**
   (green), **early** (blue, E), **late** (orange, L), **wrong** (purple, W: rough, since a third of hits
   read wrong, D73) or **missed** (vermillion, M), with the two passes before it as small fading dots.
   Each bar's head shows how much of it was missed, early or late (longer means more), and **LAST PASS**
   says what to fix in two or three lines, worked out from the marks (no AI). **Tap a bar's number to loop
   it**, tap again inside the loop to widen it a bar each side, **WHOLE** goes back to the whole Section.
   **Correct the tab:** click a note, then type its fret, ↑↓ moves it a semitone, Shift+↑↓ puts the same
   note on another string, T steps through techniques (h p b b½ b1½ r / \\ ~ pm), ←→ the next note, Del
   deletes it; double-click a string to add a note. ♪ on a bar plays it as the tab says (a plucked string),
   then the record's guitar, at your Practice speed; ✓ marks a bar checked by ear, and the Section reads
   VERIFIED once every bar is. Corrections go to `stems/<id>/notes.corrections.json`, win over the model
   (a re-transcription keeps them), and Ctrl+Z or HISTORY (TAB) undoes them.
   **Judged as you play** (experiments D108): in LEARN's note highway, every tab note of the loop is marked
   hit, early, late, wrong or missed about a tenth of a second after you play it, by the same rules as the
   after-pass score (±60 ms to count, ±25 ms to be on time, a power chord's root or fifth both right), the
   pitch read off your guitar before the rig's pitch stage, so a tab played as recorded in its own tuning
   counts. An AUTO tab is a guess, so it's judged on timing only and never calls a note wrong. The
   first whole pass learns how you sit against the record, so a note played on the line reads on time.
   **Levels** 1–5 ask for the anchors first (a phrase's first note, the downbeats), then each bar's
   highest and lowest note, then every beat, every eighth, everything (`blood/live_levels/`); with **auto** on,
   two passes at 90 % move you up a level and two under 60 % move you down. **Wait** pauses the record on
   a note nobody played, until you play it right. The listening runs in its own idle-priority process
   (`blood/ear/`), only while live mode is on, and never adds a second recorder to the rig.
4. **Takes** (experiments D55) are filmed from the FILM bank (bank 8): the song plays once at full speed
   from the Cue Point, and the rig records its Rig Print, DI and the song as heard ("Record Print",
   sample-aligned), with every camera. A Take started from GuitarMood or the phone stops by itself at the
   Section's end: then **SW4 KEEP** keeps it and **SW2 RETAKE** discards it and records it again.
   Mid-Take, SW4 = stop + keep and SW2 = stop, discard and go again. The last kept Take of a Section is its
   `keeper` (in `~/Music/fcb-rig/shorts/takes/<section>/`), the one the Short is made from.
   **The cameras** are set in GuitarMood: SHORTS → CAMERAS. Add the USB camera it finds, and a phone
   (type the `srt://…` address it shows into Moblin). Give each its job (FRETBOARD for fast runs,
   PICKING for picked riffs, WIDE for big moments), turn it (⟳) and place the 9:16 frame; the card
   shows a live frame as the Short will. A camera that drops mid-Take beeps twice in your
   headphones and shows a red warning.
   **FILM IT** (SHORTS → ● FILM IT, the phone, or a song that's ready to film; experiments D76) is the
   whole filming session behind one button. Its pre-flight shows every camera's fresh frame and checks
   the Section (it must fit a Short), the rig, the disk, recent dropouts, your tuning (strum each open
   string while it's open) and your input level, each with what to do about it. A camera with no
   picture, too little disk, the rig not live or a string more than 10 cents off **blocks START**. A dim
   picture, a framing that moved since the last keeper, recent dropouts or a level that clips only warn.
   START (or **SW1 in bank 8**) then records **3 Takes** back to back at 100 %, count-in on and the trainer
   off, with 8 s between them ("take 2 of 3 in 7 s", and "take two of three" in your headphones). Each is
   scored between Takes, never during one. From the pedal alone, bank 8's first SW1 arms the current
   Section (its SOUND loads) and the second rolls, without GuitarMood's pre-flight. On the pedal:
   **SW1** stops the session, **SW4 KEEP** stops it now and keeps the best whole Take so far, and
   **SW2 RETAKE** discards the Take recording (or the one just recorded), which then goes again;
   **SW3 HEAR LAST** plays the last Take back. It keeps the best whole Take (clean first, then score, then timing), queues
   its Short and opens TAKES on it. The other Takes go to the desktop's trash, only
   once that Short has rendered and passed its check. If the trash can't be used, they stay and it says so.
5. **The Short renders itself** (`blood/filming/`, experiments D58). A kept Take becomes
   `<take>/short.mp4` (1080x1920, 60 fps, H.264 + AAC, about −14 LUFS), with `short.json` (the cuts,
   each camera's sync, the loudness, any warning) and `thumb.jpg`. Its sound is the Backing, the
   Rig Print and a little DI under it, with the guitar 3 dB over where the record had it. It
   **opens on your best 1–2 s** (the densest bar you played clean against the record's guitar, close
   up on the Fretboard camera), then plays the Section from its first bar with guitar and ends on a
   downbeat that runs straight back into that opening, so a Short that replays loops without a bump
   (experiments D101). It cuts between cameras on bar lines every 3–6 s. When the song's tab is
   transcribed in NOTES, the Short carries it as a scrolling strip with a now-line, the song and
   artist over it and a thin progress bar, inside the part of the screen YouTube's buttons leave
   free. It's encoded on the laptop's GPU (VAAPI, 6x faster than the CPU at the same quality), and on
   the CPU if that fails. Renders wait in the Backing queue and run only while the rig is closed: an
   encode in progress pauses the moment Qtractor starts. From a shell: `guitarmood-film home:$HOME list`,
   `queue TAKE_DIR` and `renders` (work through the queue here).
   **In GuitarMood:** SHORTS → **TAKES** lists every Take with its cameras (a dropped one in red).
   **HEAR** plays the Short's mastered sound in the headphones, **KEEP** makes the Take the Section's keeper,
   **RENDER** queues its Short (with progress, and "paused while the rig plays"), **WATCH** plays the
   finished Short in a window, **SHORT ▸ CHECK & UPLOAD** opens its preview (below) and **DELETE**, pressed twice, moves the Take to the trash.
6. **The Short checks itself** (`blood/filming/`, experiments D77). Right after a render, in the same quiet job,
   QC looks for whatever would embarrass you on YouTube and writes `<take>/qc.json`: the loudness and
   peaks, clipping on the guitar input, the guitar against the song, gaps and dropouts, the length
   against the Section, the 1080x1920 60 fps format, and, for each camera on screen, its sync (measured
   again on every shot), frozen or black pictures and frames that never arrived. The TAKES row says
   "QC: ready" or what's wrong; the notification does too. `guitarmood-film home:$HOME check TAKE_DIR` does it from a shell.
   **The SHORT preview** shows the Short (▶ plays it), its shots, each problem in plain words with its fix
   ("Fretboard camera froze for 2.0 s at 0:05: record again, or render again without the Fretboard
   camera", with a **RENDER WITHOUT FRETBOARD** button where a render setting fixes it), the title,
   description and tags filled from the song (edit any of them) and **UPLOAD · PRIVATE**. A Short that
   failed QC, or wasn't checked since its last render, asks **UPLOAD ANYWAY** first. Nothing leaves the
   laptop until you press it.
   QC also checks **the hook**: sound from the first quarter second, the guitar heard (and the hands on
   screen) within 2 s, no count-in clicking before the guitar, and, on a hook cut, that the loop doesn't
   jump in level or beat where it starts again. Each has its one-tap fix: **RENDER HOOK-FIRST**,
   **TRY ANOTHER HOOK**, or **RENDER WITHOUT THE TAB** while some of its bars aren't checked by ear in NOTES.
   **THE CUT** picks **HOOK FIRST** or **STRAIGHT** (D58's: first note to end), the tab on or off, and
   **THREE CUTS**: the straight cut, the hook cut and the hook cut with the tab, rendered side by side
   into `<take>/cuts/` with three titles, for YouTube Studio's title and A/B tests. Each choice renders again.

The song plays straight to the Scarlett beside the rig (not through it), levelled to −16 LUFS
over the Section so the guitar sits on top; GuitarMood shows the speed, the Take and any camera
that drops in its status line.

**Cameras (once):** list them in `~/Music/fcb-rig/shorts/angles.json`; with no file a Take is audio only.

```json
[{"name": "fretboard", "kind": "srt", "port": 9001},
 {"name": "picking",   "kind": "srt", "port": 9002},
 {"name": "wide",      "kind": "v4l2", "device": "/dev/v4l/by-id/usb-046d_Logitech_BRIO_BFDE5894-video-index0",
  "size": "1920x1080", "fps": 30, "audio": "hw:CARD=BRIO"}]
```

- **iPhones:** in Moblin, add an SRT stream to `srt://<this laptop's LAN IP>:9001` (the second phone 9002),
  vertical 1080x1920 or 4K, 30 or 60 fps, HEVC, on 5/6 GHz Wi-Fi. Start streaming before you sit down:
  the laptop listens from the Shorts bank's first press and records only during a Take.
- **BRIO:** it sits on a USB 2.0 hub, so it gives 1920x1080 MJPEG at 30 fps at most (no 4K). Mount it on
  its side and the Wide Angle is a full 1080x1920 picture. Its mic is read from ALSA, only for sync.

### Phone remote: Practice from the music stand

GuitarMood can serve Practice to your phone, so you don't have to walk back to the laptop
(`blood/remote/`, experiments D67). It's off until you turn it on:

1. In GuitarMood, **SHORTS → PHONE → ON**. A QR code appears. Scan it with the phone's camera
   on the same Wi-Fi. The button then reads **PHONE · ON**, and the card shows how many phones are connected.
2. The page has two tabs, sized for thumbs and readable on a music stand:
   - **PRACTICE:** the Section (SECTIONS lists them, NEXT moves on), SONG or BACKING, a big
     **▶ PRACTICE / ■ STOP**, **−5 % / +5 %** with the speed, CLICK (OFF, COUNT-IN, ON), TRAINER, GUIDE GUITAR,
     HEAR, THEN PLAY,
     the last pass's score (notes hit, timing within 25 ms, extras, pitch, what to work on next,
     every pass as a line), the bars (coloured by notes missed, as in SHORTS; tap two to loop them, ALL for
     the whole Section), **DRILL WEAK SPOTS** and the Take
     buttons (record, keep, discard: SW4/SW5's jobs).
   - **TAKES:** the last 30 Takes. **▶ PLAY** plays one on the phone: the Short if it's rendered,
     else its mastered sound, else the Rig Print mixed with the song as heard (a small AAC copy,
     made once as quiet background work), else the guitar alone. **KEEP** makes it the keeper, and **DELETE**,
     tapped twice, moves it to the trash. A rendered Short shows its QC verdict and **UPLOAD · PRIVATE**; one that
     didn't pass asks "upload anyway?" first, as in the window.
   - The top line is Practice's last word, as in the SHORTS panel. The dot says LIVE, RECONNECTING or OFFLINE.
     The page follows the Omarchy theme.
3. **OFF** (or closing GuitarMood) ends it. The next ON makes a new code, and the old link only gets
   "this link has ended". Every request needs the code's random token, and the server listens on
   the laptop's LAN address only (`http://<LAN IP>:8079`, or a free port if 8079 is taken). The
   firewall must let the LAN in (ufw: `allow from 192.168.0.0/16 proto tcp`).

The phone goes through the window's own objects: a tap does what the same click in SHORTS or TAKES
(or the same switch on the pedal) does. With
the rig off, the page can still pick the Section and SONG/BACKING, and it greys out the rest.

### Publishing a Short

**UPLOAD · PRIVATE** in GuitarMood's SHORT preview (or `guitarmood youtube publish TAKE_DIR`) uploads a rendered Keeper's `short.mp4` to your guitar channel as
**private**, titled like `Dream Theater – In the Name of God (Unison, Part 1)` with `#guitar #dreamtheater
#johnpetrucci` under it. It also sets `thumb.jpg` as the thumbnail, adds the Short to "Dream Theater playthroughs",
comments "Which section next?", writes `youtube.json` and sends a notification. You make it public in the
YouTube app, and pin the comment there with one tap (the API can't pin). `--dry-run` shows what it would send.
Your edits to the title, description and tags in the SHORT preview are kept in `<take>/upload.json` and are what goes up.
**Once:** `guitarmood youtube setup-help` walks you through a Google Cloud OAuth client (Personal mode, Desktop
app, about 10 minutes, free). Save its JSON as `~/.config/guitarmood/youtube/client_secret.json`, then press
**SIGN IN** in TAKES (or `guitarmood youtube auth`): Google's sign-in opens in the browser. Since 2 November 2026 YouTube no longer locks uploads from
unverified API projects to private, so private-then-public works. A custom thumbnail needs a verified channel.

### Song recipes

Maiden songs all play on bank 1, which has the Brave New World / Dance of Death tone.
The same songs are data in `rigs/songs.csv` (song, artist, preset, the record's tuning, a one-line
tip): GuitarMood's Search finds them by song, and STUDIO starts a new Section of one on its preset.

| Song (bank) | How to play it on the board |
|---|---|
| Pull Me Under / Take the Time / Under a Glass Moon (0) | SW1 IMAGES AND WORDS for the riffs; stomp **SW8 LEAD** for a solo: the TS9 push with mids, +3 dB, centered, with the stereo 420 / 560 ms delay (SW9 takes it off). SW2 I&W CLEAN for the chorused intros (Another Day, Surrounded; neck pickup). Standard tuning, top six strings. |
| This Dying Soul / Honor Thy Father / As I Am / In the Name of God (0) | SW3 TRAIN OF THOUGHT: the TS9 into the Road King's Red channel, double-tracked, tight on the low B. For a solo stomp **SW8 LEAD** (a hot TS808 with mids into the same amp, +3 dB, centered, a low 462 ms delay behind it); stomp it again for the rhythm. SW4 ToT CLEAN for the Endless Sacrifice intro. This Dying Soul is seven-string standard; the C-standard songs are one fret up on the low B (or the TUNING buttons). Experiments D41. |
| The Evil That Men Do (1) | SW1 MAIDEN HEAVY, then **SW9 DELAY** for the melodic lines and **SW8 LEAD** for the solo. SW7 HARMONY for the harmonised bridge. |
| Can I Play with Madness (1) | SW1 MAIDEN HEAVY, **SW8 LEAD** + **SW9 DELAY** for the lead lines and the solo (the Madness delay itself was retired in D41: the Evil one plays). |
| The Wicker Man / Blood Brothers (1) | SW1 MAIDEN HEAVY gallop → SW8 LEAD for the solos. SW7 HARMONY on the twin lines (E minor). |
| Revelations / Infinite Dreams (1) | SW2 MAIDEN CLEAN for the intros (Fender Twin, Strat voicing, chorus always on) → SW1 → SW8 LEAD. |
| Hallowed Be Thy Name / The Trooper (1) | SW2 MAIDEN CLEAN for the Hallowed intro → SW1 → SW8 LEAD. SW7 HARMONY for the twin lines. |
| Fear of the Dark (1) | SW1 with the guitar's volume rolled back + SW9 DELAY for the quiet intro melody → volume up for the gallop → SW8 LEAD. |
| 2 A.M. / Journeyman (1) | SW3 MAIDEN ACOUSTIC for the quiet parts, best on the neck pickup, picked lightly. |
| Ain't Talkin' 'bout Love / Runnin' with the Devil (2) | SW1 VAN HALEN I. SW8 LEAD for the solos. |
| Panama / Hot for Teacher (2) | SW2 VAN HALEN 1984. SW8 LEAD for the solo, with its 319 ms delay. |
| Photograph / Rock of Ages (2) | SW3 PYROMANIA. SW8 LEAD for Photograph's solo, with its 363 ms delay. |
| Pour Some Sugar on Me / Armageddon It (2) | SW4 HYSTERIA. SW8 LEAD for the solo, with its delay. |
| Where the Streets Have No Name (2) | SW5 U2 STREETS: the dotted-eighth delays are already on; play eighths. |
| Who's Crying Now, outro solo (6) | SW1 WHO'S CRYING NOW: a cranked '71 Fender Twin with the TS9 push and a 500 ms quarter-note delay (SW9) already on, SW8 LEAD to lift it; bridge humbucker, long vibrato. The amp is undocumented: this is an approximation. |
| Sweet Child O' Mine / Welcome to the Jungle (6) | SW2 SWEET CHILD O' MINE. SW8 LEAD for the solos, SW6 WAH + EXP A for Sweet Child's outro solo, SW9 DELAY (318 ms) for the Jungle intro. Eb tuning. |
| Crazy Train (6) | SW3 CRAZY TRAIN: the Distortion+ and its EQ curve are always on. SW8 LEAD for the solo, with a 120 ms slap. |
| Master of Puppets (6) | SW4 MASTER OF PUPPETS: stereo, tight gate. SW8 LEAD for Kirk's solo (its 400 ms delay comes with it). |
| Eruption (6) | SW5 ERUPTION: dry with its room, as on the record; SW9 DELAY (the 300 ms tape echo) for the ending, SW7 for the Phase 90. Half step down. |
| Pride and Joy (7) | SW1 PRIDE AND JOY: Vibroverb left + Dumble right with the TS9 always on, SW8 LEAD for the solo; neck/middle pickup if you have one (the rig adds a Strat voicing). SW7 VIBE is the slow Vibratone of Cold Shot. Half step down. |
| Voodoo Child (Slight Return) (7) | SW2 VOODOO CHILD: Fuzz Face into a 100 W Marshall, always on. SW6 WAH + EXP A for the intro; SW7 VIBE for the 1969-70 live versions (Uni-Vibe). Half step down. |
| Bohemian Rhapsody, guitar solo (7) | SW3 BOHEMIAN RHAPSODY: the treble booster into a dimed AC30 is always on; SW8 LEAD lifts it. |
| Whole Lotta Love (7) | SW4 WHOLE LOTTA LOVE: Les Paul into a Plexi (a stand-in for Page's Vox Super Beatle). For the solo, SW6 WAH and park EXP A forward. |
| Back in Black (7) | SW5 BACK IN BLACK: Malcolm's Super Bass left, Angus's Super Lead right, low gain. SW8 LEAD for the solos. |

The seven Maiden era banks (Number of the Beast to Dance of Death) are retired. Their research
is in `rigs/archive/`, and the builder skips it.

**Two soloists:** use the neck pickup for Murray's fluid legato and the bridge for Smith's and Gers' bite. **Wah** is SW6 plus EXP A; **volume swells** are EXP B.

**On the hardtail Boden** (any guitar whose profile says `exp_a: whammy`): SW6 + EXP A are the whammy instead of the wah. On a lead preset, rock back to the heel for a dive bomb (−12 st), and flick it for a gargle. On a clean preset, small rocks are bar wiggles (−2 st at the heel). SW6 disarms it, so a bumped pedal can't detune.

### When something's off

GuitarMood's **DOCTOR** runs this checklist for you (experiments D103). Whenever something stops the sound,
a banner across the top names the one cause and its fix at stage size ("EXP B is at the heel: rock it
forward", "The Scarlett 2i2 is unplugged", "The guitar isn't patched into the rig" with **RE-LINK THE PORTS**),
and **WHAT I CHECKED** (or **OPEN THE DOCTOR** in DROPS & CUTS, **D**) shows the signal from the guitar to the
headphones and every check. Its buttons do the fixes software can: restart the rig, re-link the ports, open
the guitar input in the mixer, turn the tuner off, reconnect the pedal, put the audio buffer back or raise it.
The table is what it checks, by hand:

| Symptom | Fix |
|---|---|
| No sound | The tuner mute may be on: press SW10. Otherwise check Input 2 and the Scarlett's monitor knob. |
| A song's lead stays on after a song change | It doesn't: a song's PC puts LEAD and DELAY back off. If the pedalboard shows "?", press the song again. |
| Crackles or dropouts | Close the tuner (SW10). Log out and in so Qtractor gets real-time priority. Avoid heavy apps while playing. |
| Guitar too loud or quiet next to the music | Use the Scarlett monitor knob for overall level and EXP B for the guitar; leave the Linux volume at 100 %. |
| The rig won't start | GuitarMood shows the error. Close it and open it again; from a terminal, `guitarmood rig down`, then `up`. For details: `journalctl --user -u rigd`. |
| GuitarMood shows "?" | It joined a rig that was already running: press a scene switch and it syncs. |

## FCB1010 side

**The pedal is a fixed address generator, flashed once; all mapping is software.** Every
switch sends only its own address on MIDI channel 16 (bank b: SW1–5 = PC `b*10 + sw-1`, SW6–10 =
CC 102–106 with value `b`; EXP A/B stay CC 27/7 on channel 1). `blood/router/`, a persistent
ALSA sequencer client ("FCB Router"), sits between the FCB and Qtractor's "FCB" bus: it turns
each address into exactly what `blood/pedal/tables.blood`'s layout defines for that switch (plus the song's
own settings after its PC; SW7-SW9's effects as absolute values, `fx.Pedal`), passes everything else through, and reloads the layout within a
second of any edit to `rigs/`. The switches themselves are in the program: after an edit to `blood/pedal/tables.blood`, run `blood/build-app` and
open GuitarMood again. **A layout change never needs a flash.**

```
FCB1010 ──ch16 address──► FCB Router ──the layout──► the host's "FCB" port ──► TONE3000s, DAW plugins
```

The router runs whenever the rig is up: inside GuitarMood, or inside the
`qtractor-rig-helper` unit that `guitarmood rig up` starts (never both: GuitarMood stops the
unit when it joins). It connects itself (FCB → router → Qtractor) and drops any direct
FCB → Qtractor link, so nothing arrives twice. If no router runs, GuitarMood's footer says
**FCB ROUTER DOWN** in red. It adds about 0.06 ms (experiments D21).

```
guitarmood rig show              # print the board layout
guitarmood router table      # every address and what it sends right now
guitarmood rig syx   # write ~/Music/fcb-rig/fcb1010-universal.syx (verified)
guitarmood rig send --port "USB Midi"   # the one-time flash: the universal address map
guitarmood rig monitor           # watch what each press sends (decodes the addresses)
guitarmood rig pull              # read back the device's memory and check it
guitarmood router bench      # measure the router's added latency on test ports
```

Upload flow (stock firmware, once; GuitarMood's **F** guide does all of it, with a press test at the end): hold DOWN while powering on → tap UP until the
CONFIGURATION LED lights → tap footswitch 7 (SYSEX RCV) → `guitarmood rig send --port "USB Midi"` →
**hold DOWN ~2.5 s to save** → recalibrate the expression pedals (hold 1+5
while powering on). Full details in [RIG-NOTES.md](RIG-NOTES.md).

The SysEx encoding comes from
[riban-bw/fcb1010](https://github.com/riban-bw/fcb1010) (MIT), verified
against real V2.5 hardware.

## BIAS FX 2 side (history: `biasfx2.py` is under the tag `old-python`)

BIAS FX 2 stores everything as JSON under
`~/Documents/PositiveGrid/BIAS_FX2/` — reverse-engineered here:

| File | Role |
|---|---|
| `midi.json` | global map: PC number → preset UUID (`preset.goto`), CC → app action (`utility.tuner`) |
| `GlobalPresets/bank.json` | bank registry (`LiveBanks`) |
| `GlobalPresets/<bank>/preset.json` | bank index (`LivePresets`) — presets invisible until listed here |
| `GlobalPresets/<bank>/<preset>/data.json` | signal chain (`sigPath`), scenes, embedded amps |
| `GlobalPresets/<bank>/<preset>/midi.json` | per-pedal CC wiring (`power_midi` toggle, `midi_param` sweep) |

Key findings that make file-level editing safe:

- A preset's `midi.json` references chain modules by the `id` field in
  `data.json` — stable UUIDs.
- Scene snapshots (`scenes.slot[].iTonesPreset.Fxs`) are keyed by module
  `uniqueid`, **not position**, so inserting modules doesn't corrupt scenes —
  append matching snapshot entries and everything stays consistent.
- PC targets any bank by UUID, so pedal-triggered presets don't have to share
  a bank (this repo builds a dedicated, PC-ordered bank anyway).

```
uv run biasfx2.py map      # preview PC -> preset and CC -> pedal wiring
uv run biasfx2.py wire     # build the bank, write all MIDI mappings
uv run biasfx2.py pedals   # insert missing pedals into chains, then wire
```

Quit BIAS FX 2 before running — it overwrites these files on exit.
`wire` is idempotent and preserves in-app chain edits; re-run it after adding
modules in the app and they get wired automatically.

## Hardware gotcha worth knowing

Cheap no-name USB-MIDI cables can pass 3-byte channel messages perfectly and
**silently drop SysEx — sometimes in one direction only**. A working
`monitor` proves nothing about dumps. `pull`'s byte count is the real test;
if it stays silent while the pedal's transmit LED blinks, the cable eats
SysEx and you need a proper interface (Roland UM-ONE mkII works).

## Adapting it

Fork, then edit `SONGS` and `TOGGLES` in `blood/pedal/tables.blood`, the presets in `rigs/`, and build. `TONES.md` documents
the reference rig's first 15 presets, from Gilmour to djent.

## TONE3000 side (Linux)

`guitarmood tone3000` builds the rig for the native TONE3000 plugin (NAM
captures + IRs), using full-stack captures of each player's actual record/live
rig from the public TONE3000 catalog.

The rig is built and measured against **TONE3000 v0.0.12** (linux-x64 release from
[GitHub](https://github.com/tone-3000/tone3000-plugin/releases/tag/v0.0.12), sha256
`c45ea5d64e6eef991b14f1883a4249ed1a883253db1a9d9f0605e0540aba5fc7`). `./bootstrap.sh`
checks and installs that release from `~/Downloads`; by hand it's `tar xzf` and the tarball's
`./install.sh` (VST3/LV2/CLAP/standalone + factory presets under `~/.config/TONE3000`),
then `guitarmood tone3000 configure` to restore the launcher's PipeWire quantum. Don't run
an older build: v0.0.9 sized every IR convolver to the host's *maximum* block (Qtractor
promises 2048 at a 256 quantum), which glitched the acoustic presets (experiments D15).

```
guitarmood tone3000 map        # preview presets and MIDI map
guitarmood tone3000 configure  # standalone: JACK 48k/256, guitar input, FCB MIDI in,
                              # mono input, NAM calibration, interface at unity
guitarmood tone3000 build      # download captures, write 15 presets + MIDI map
```

Quit TONE3000 first — the standalone rewrites its settings on exit.

What's reverse-engineered:

| File | Role |
|---|---|
| `~/.config/TONE3000/Presets/<id>.t3kpreset` | preset: `T3KH` + int32 header size + a `T3KPresetHeader` (id, name) ValueTree + the `T3KPreset` body (TONE3000 ≥ 0.0.10; v0.0.9's `T3KB` + body still loads, its id = the file stem); each block embeds its tone JSON and the raw `.nam`/`.wav` |
| `~/.config/TONE3000/Presets/order.json` | JSON array of `user:<id>` / `factory:<id>`; Program Change N = Nth entry |
| `~/.config/TONE3000/TONE3000.settings` | JUCE standalone settings; `filterState` (JUCE base64) holds plugin state incl. `MidiMappings`, `audioSetup` holds device + enabled MIDI inputs |

TONE3000 has no wah/modulation/delay blocks (v0.0.12 adds only a global input pitch
shifter, see TONE3000.md) and maps CCs globally by block
*position*, so every preset shares one layout: block 1 lead boost (CC 22),
block 2 song drive (CC 23), block 3 full stack; CC 20 noise gate, CC 21 stereo
spread, CC 27 treble sweep. Toggles flip on any value ≥ 64 (and on a
value < 64 that doesn't follow one ≥ 64, i.e. isn't a release),
so the stock FCB1010's constant 127 works. The tuner isn't MIDI-mappable.

## DAW rig (rigd, Linux)

`guitarmood rig build` generates the rig's session around the same TONE3000 presets. It adds real
pedals, a compressor and limiter after the amp, and recording, so there is nothing to click.
**rigd** (`blood/rigd/`) hosts it: each TONE3000 runs on its own core, using about a third
less of each cycle than Qtractor did (experiments D83–D87).

```
sudo pacman -S --needed clang lilv x42-plugins-lv2 lsp-plugins-lv2 guitarix uv
omarchy plugin add https://github.com/WayneKruger/omarchy-fretwise.git --enable   # the SW10 tuner
guitarmood rig up       # write ~/Music/fcb-rig/rig.qtr + rigd's config, build rigd, start it at quantum 512 (GuitarMood does this for you)
guitarmood rig record   # take: processed stereo rig + dry DI
guitarmood rig stop
guitarmood rig down
```

Qtractor can still host the same session (`sudo pacman -S qtractor`, then, with GuitarMood closed,
`guitarmood rig host qtractor`; `host rigd` goes back). GuitarMood, the FCB and the takes
work the same with either.

```
Scarlett In 2 ─► Wah ─► TONE3000 (CLAP) ─► Octaver ─► Compressor ─► Volume ─► Limiter ─► Scarlett out
FCB1010 ─► PC/CC straight into TONE3000; Qtractor binds SW6 wah, SW7 octaver, EXP A wah sweep,
           EXP B the Volume stage (Rig bus, before the limiter)
```

This brings back the FCB layout's original intent: SW6 wah, SW7 octaver, EXP A wah
sweep. TONE3000 keeps its block toggles (song banks: SW8 LEAD, SW9 drive; Maiden banks: SW8 boost, SW9 delay + reverb) SW10 is the tuner. EXP B is the
DAW's Volume stage on the Rig bus, just before the limiter: it covers all three rigs, a preset
change never resets it, and the router gives it an audio taper (heel silent, full toe = 0 dB,
where the rig starts: the presets' level, matched to YouTube's -14 LUFS for play-along;
`guitarmood router volume` prints the curve,
experiments D22). The
limiter keeps peaks under −1 dBFS. The compressor is in the chain but bypassed by default:
it cut the loudness spread across presets from 9.2 to 4.6 dB (`experiments/README.md` D0–D4),
but it also flattened palm mutes, and the rig sounds better without it (D16). Run the standalone
*or* the DAW, not both.

### Iron Maiden scenes (history: the seven era banks 03–09, now retired to rigs/archive; the Maiden bank, now bank 1, keeps the 2000s rig and the same scene mechanics)

*Since D41 the Maiden bank is a song bank (SW1 MAIDEN HEAVY, SW2 CLEAN, SW3 ACOUSTIC, SW8 LEAD, SW9 DELAY); the scene switches below are history, kept as the record of how it played.*

| Bank | Era | Rigs (Murray left, partner right) |
|---|---|---|
| 03 | The Number of the Beast (1982) | Marshall JMP 2204 / JMP 1987 jumpered |
| 04 | Piece of Mind (1983) | '76 JMP 50 W full rig / JMP 2204 |
| 05 | Powerslave (1984) | Marshall 1987 50 W / JMP 2203 |
| 06 | Somewhere in Time (1986) | Gallien-Krueger 250ML ×2 |
| 07 | Seventh Son (1988) | GK 250ML / GK 2000CPL |
| 08 | Fear of the Dark (1992) | JCM900 4100 / JCM800 2203 (Gers) |
| 09 | Brave New World / Dance of Death | Marshall JMP-1 / JCM2000 DSL |

Every bank has the same footswitches (full map at the top of this README):

```
SW1 RHYTHM   SW2 SOLO     SW3 CLEAN   SW4 ACOUSTIC        SW5 CRUNCH
SW6 wah      SW7 HARMONY  SW8 boost   SW9 delay + reverb  SW10 TUNER
EXP A wah sweep                        EXP B volume
```

Scenes switch instantly. The DAW runs a heavy and a clean TONE3000 side by side, and
each switch sends absolute CCs, never a mid-song preset load (which would leave a
60–170 ms hole). What each switch does:

- **SOLO** pushes the amps and adds +2 dB with a lead echo timed to the era's signature
  song (The Trooper 375 ms, Fear of the Dark 750 ms, …).
- **HARMONY** (toggle) adds the second guitarist, a diatonic third above whatever you play,
  in the song's key, through the partner's own amp: Smith or Gers for that era. It's built
  from x42 autotune stages on the clean DI, and pitch tests put 8/8 notes on the right third.
- **CRUNCH** is the volume-knob-down sound, like the Fear of the Dark intro.
- **CLEAN** and **ACOUSTIC** use the era's reverby clean and electric-to-acoustic presets.
- **Changing song or bank:** press RHYTHM, CLEAN or ACOUSTIC first; each of those loads the era.

All 21 presets are levelled and both guitar sides are balanced to within 0.1 dB
(experiments D8–D10). A small helper (`guitarmood rig helper`, started by `up`; GuitarMood does the same job in-process) applies
each song's echo time and harmony key when the era loads (D11–D12). The gear and its sources are in `rigs/RIGS.md` and each
`rigs/NN-maiden-*.json`.

Upload the FCB layout (`guitarmood rig syx out.syx && amidi -p hw:2,0 -s out.syx`, with the
FCB in SYSEX RCV mode; see RIG-NOTES.md), then open GuitarMood (or `guitarmood rig up`).
The SW10 tuner is [Fretwise](https://github.com/WayneKruger/omarchy-fretwise), a verified
Omarchy bar plugin. It listens only while its panel is open, so SW10 sets its `captureSource`
to the guitar input and summons the panel (`omarchy-shell shell summon`), and the next press
hides it. Off Omarchy, the helper falls back to Chromatic (Flathub), re-patched onto the guitar.

## License

MIT. The pedal's SysEx encoding (`blood/pedal/`) follows riban-bw/fcb1010, MIT © Brian Walton (riban.co.uk).
