# Screens in Blood's `ui` 0.0.23

`blood/vendor/` is our unpatched copy of the official `ui` packages (its README says why). Three packages build on it:

| Package in `blood/screens/` | Holds | May use `ui` |
|---|---|---|
| `drawing` | every number and color: `theme.blood`, places, curves, wrapping, charts | no |
| `kit` | `kit.blood` draws at a place (the highway); `controls.blood` has the controls and lays pages out; `more.blood` has knobs, cards and focus; `check.blood` finds what's cut | yes |
| `highway`, `pages`, `rig` | what's drawn, and what it asks | through `kit` first |

## Rules
1. **One theme, two looks.** `drawing.Theme.new(.Forge or .Plain, w, h, still)` once a frame. Sizes come from `t.ui`, colors from `t.c`,
   motion from `t.m`. A new color, radius or duration goes in `drawing/theme.blood`, for both looks, never in a screen.
2. **Numbers go in `drawing`, as pure functions.** Port one against today's QML with golden values (`drawing/golden`); for something new,
   test what it promises (`drawing/tests.blood`). Then break it and see the test fail.
3. **A page is `kit.page`:** name and Close on top, the middle scrolls, the main actions at the bottom. `kit.narrow(t)` picks one column.
   `kit.buttons`, `kit.tabs` and `kit.grid` wrap; pass them the width they really have (`kit.inner(t)`, less the padding of a panel).
4. **Words:** `kit.say` wraps, `kit.word` is one line as wide as it is, `kit.text` is one line at a place, sized with `drawing.fit_px`.
5. **`kit.dialog` and `kit.toast` go beside the page in one filling stack,** or they land off screen (`pages/controls.blood`).
   A dialog's safe answer has the key `"no"` or `"cancel"`, and `kit.Held` starts the keyboard there.
6. **Focus is the one bright edge.** `accent` means picked. A new control sets `pressed_border` to `t.c.bright`, and works from the keys.
7. **Never color alone:** a state also has a word or a mark (`kit.mark`: tick, `!`, cross, dash).
8. **At a place, mind the order in a group:** rectangles, then pictures, then texts. Light gets its own `kit.place` under the numbers, and
   comes from `kit.Lights`' three shared pictures. Places can't be negative.
   **Paint first, then open children:** what a group paints after one of its children never shows. `kit.faults` finds it.
9. **Mix see-through colors yourself:** `c.alpha(0.3).on(behind)`. `ui` blends in linear light and Qt in sRGB.
10. **Call `kit.fonts(mut sh)` once** after opening the window.
11. **Icons are drawn, never letters:** `kit.icon` and `kit.icon_at`, from one set with one stroke (`icon.blood`). A button's icon comes from
   its words, in `icon_for`: add the word there.
12. **A picture is a `kit.Pic`,** drawn with `kit.picture`. `ui` has no mipmaps, so a `Pic` holds up to four sizes and draws the one nearest
   to what the screen needs (`Theme.at(dots)` knows the scale). `kit.guitar(v, t, key, r, pic)` draws the owner's guitar anywhere;
   the board has it in `Board.guitar`. Without a photo, `drawing.guitar_picture` draws one: a headless shape or a headed one.
   Covers and guitar photos are read from the owner's own folder and never go in the repo.

## Build, look, time
From `blood/`, with `BLOOD_CC` set to the `clang-wgpu` wrapper beside wgpu-native (its flags stay on):
```
blood build screens.highway.main --release -o OUT/highway
OUT/highway screens/highway/demo.json shot OUT.png 12.3 forge        # or today; add -still for reduced motion
python3 screens/highway/judge.py OUT/highway                          # both looks at the owner's size, 40 s, fails at a p99 of 8 ms
python3 screens/highway/bench.py OUT/highway screens/highway/demo.json 600 10.5 forge
python3 screens/highway/cost.py OUT/highway screens/highway/demo.json 20.5 forge draws.so    # draw calls and CPU a frame
blood build screens.play.main --release -o OUT/play
OUT/play time forge                                                   # Gig, a dense song at full heat, at the owner's size; fails at a p99 of 14 ms
VK_DRIVER_FILES=/usr/share/vulkan/icd.d/intel_icd.json OUT/play time forge      # the Intel chip
OUT/play games forge 2376 1296@1.6 time                               # any screen of play, learn or pages: `time` for the file's name; 8 ms
blood build screens.pages.main --release -o OUT/pages
OUT/pages history forge 600 800 OUT.png                               # fails when ui's layout checks find something
```
None opens a window. The bench draws every frame in full, waits for the GPU, and refuses beside a live rig. Every time check runs at the owner's
size: 2376 x 1296 points on a display with scale 1.6 is 3802 x 2074 dots, and dots are what costs. The Intel chip slows its clock when it
has time to spare, so a frame's time alone says little: `kit.bench` also says the clock and what the frame takes at full clock, and that is what's judged.
Run it on a quiet machine: other work slows the chip and the wait for it.

| Intel chip, 3802 x 2074, forge, as at its full 1300 MHz | Before (median / p99) | After |
|---|---|---|
| Gig, dense song, full heat | 13.8 / 19.2 ms | 3.0 / 7.9 ms |
| Play, the board | 11.0 / 12.1 | 6.6 / 7.9 |
| Play, the games | 7.5 / 8.2 | 2.1 / 2.6 |
| Learn, live | 12.3 / 12.8 | 2.1 / 2.6 |
| Learn, Practice | 6.5 / 6.8 | 1.5 / 2.0 |

As the clock really was: Gig's p99 went from 19.7 ms (1267 MHz) to 9.5 (1200). The board's is 11.1 at 917 MHz, the closest to its limit.

The window used to draw 4752 x 2592 dots there, 56 % more. What it costs a dot is in `vendor/README.md`: keep big areas plain rects, solid where
they can be, and lines straight. **Memory on the chip:** about 350 MB at that size (419 before). 122 are the four pictures Mesa's
Wayland wants at least, and 192 are two pools wgpu-native takes at the start, nearly empty; its C API has no way to ask for smaller ones.

## The two highways
- `today.blood`: HighwayView.qml as it is (`screens/pictures/today-over-blood.png`, today's on top).
- `forge.blood`: notes are steel that heats on its way to the anvil, a hit strikes sparks, and a combo takes the metal from cold iron to
  white hot. A plate keeps its string's color to the anvil, and its heat is the light behind it; the next one has the only white edge.

## Plugging the screens into the app
A screen draws state that the ported logic made, and sends messages. It never touches a file, the rig or a thread. The app keeps the
state, hands `draw` the theme, and does what comes back:

| Screen (`screens.pages`) | State | Draw | Messages |
|---|---|---|---|
| Board | `Board { snap: applogic.rig.Snapshot, since, unset, covers, guitar, guitar_name, record, turned }` | `b.draw(t, mut v)`; under other pages `b.draw_strip(strip, t, mut v)`, `drawing.strip_for` says which | `Ask` |
| History | `history.Panel` (`history.on` in `blood/window` fills it) | `draw_history(p, t, mut v)` | `Ask` |
| Doctor | `Doctor { verdict: applogic.doctor.diagnose(facts), drops, now, latency_ms, busy, said }` | `d.draw(t, mut v)` | `Ask` |
| Setup | `Start { data: onboarding.look(phones) }` | `s.draw(t, mut v)` | `StartMsg`; `s.on(msg)` gives the `Ask`s |
| Progress | `Progress { data: learning.progress_screen.State, current }` | `p.draw(t, mut v)` | `ProgressMsg`; `p.on(msg)` gives the `Ask`s |
| Tuner | `Tuner`, fed by `heard(Reading.from(json))` and `tick(dt)` | `s.draw(t, mut v)` | `Ask` |
| Metronome | `Metronome { m: learning.metronome.State, bpm, more, now }` | `s.draw(t, mut v)` | `Ask`; `metronome_msg(ask)` gives the state's message |
| Tone | the ported Tone state | `draw_tone(s, t, mut v)` | `Ask`; `tone_msg(ask)` gives the state's message |
| Highway (`screens.highway`) | `State.new(view, played, w, h)`, then `skin`, `still`, `lights` | `draw_today` or `draw_forge` | `Msg`; `s.update(msg)` |

The panels around the rig (`screens.rig`; pictures `rig-…`, drawn by `blood build screens.rig.main`) have messages of their own:

| Screen | State | Messages |
|---|---|---|
| Vibe | `Vibe { s: shell.vibes.Vibes, jobs, log, at, current }`: `jobs` are `rigapp.vibe.status`' and `log` the picked one's lines | `VibeMsg`; `s.on(msg)` gives `VibeDo`s |
| Guitars | `Guitars { view, s: rigapp.guitar_screen.State }`: `view` is what app.py's `_guitars` returns | `GuitarsMsg`; `s.on(msg)` gives the state's effects. Keep it open while `locked()` |
| Pedal setup, calibration too | `rigapp.setup.State` | `PedalMsg`: `Do` is the state's own message. Nothing here sends to the pedal |
| Find | `Find { all: board.index(..), covers }` | `FindMsg`; `s.on(msg)` gives the bank and switch to press |
| Learn's home | `Home { plan: learning.today.Status, now, sections, current, songs, week_minutes, phone }` | `HomeMsg` |
| Section editor | `Section { s: filming.desk.State, playing }` | `SectionMsg`; `s.on(msg)` gives `SectionDo`s |
| Pitch, setlist, dropouts, phone, keys, the band | `Pitch`, `draw_setlist`, `Dropouts`, `Phone`, `draw_keys`, `Band` | `SheetMsg` |
| The bar's doctor and guitar | `Light { level, headline, open }`, `InHand { name, voice, matched, listening, look }` | the app's own; give `draw` the width that `width(t, room)` said |
| Banner over any page | `draw_banner(finding, busy, t, mut v)`, while the doctor says "stop" | `BannerMsg` |

`Band.faders` also fits inside Practice. The phone's address has a token in it: don't log it. In the editor the wheel doesn't zoom and Shift doesn't place
a marker freely: "Zoom in" and the 0.1 s buttons do.

LEARN's screens (`screens.learn`; pictures `learn-…`, drawn by `blood build screens.learn.main`) have an `Ask` of their own:

| Screen | State | Messages |
|---|---|---|
| Practice, stopped and playing | `Practice.new(learning.coach.read(section), plan, now, said)`, then `playing`, `sections` | `PracticeMsg`; `p.on(msg)` gives the `Ask`s |
| Live scoring and the pass's result | `Live { road, view, level }`: `fit(t)` first, `song_at(t)` each frame, `on(effect, bars, best)` for `learning.live_screen`'s effects | `LiveMsg`; `l.update(msg)` |
| Today's plan | `Plan { st: learning.today.status(..), now }` | `PlanMsg`; `p.on(msg)` |
| Done for today | `Day { s: learning.session_screen.State, tomorrow }` | `Ask`; `day_msg(ask)` for the session |
| Doctor, Progress | `doctor_page(state, ..)`, `progress_page(state, current)` make the pages above | `doctor_msg(ask)` |

After each `learning.live_screen` effect give `l.waits(state.wait, state.paused_at.is_some())`: "Wait for me" and the note it stands at. The recap's `ready` are
the kept Takes with a Short that isn't up; its `Ask.Short` goes to Takes as `TakesMsg.See`, which opens Takes' own question. Nothing in `screens.learn` uploads.

**The pitch shift is one setting for the whole rig, and only the owner moves it.** A song's or a Section's saved `pitch_st` is shown as a note
(`drawing.record_words`) beside a button that opens Pitch shift. Send no pitch when a song, a Section or a preset starts.

**How it moves.** Every key and button for it is the shell's `Retune` or `RetuneTo`. When the presses settle, `Screen.did(.SetTuning)` calls
`PitchRoom.set` (`app/pitch.blood`), and nothing else may: `golden/app/pitch.py` reads the sources for that, and compares the files with
retune.py's byte for byte. The rig hears it first; then `rigwork tuning ST` writes tone.csv's `*` row and the built presets, all of it or none.

**The pedal's strip** (`drawing.strip_for`): under 600 high no page has it, under 900 it is one line of numbers and names, and from 900 it is
the pedal's rows. Play draws its own. A page's own content, `kit.content`, gets at least half the window, and `app/screen_tests.blood` checks every
live screen for it at 1200x700, 1000x700 and 700x500.

While a pass plays, `-` and `=` are slower and faster, `l` loops the weak bars or goes back to the whole Section, `p` stops.

`Ask` (`pages/ask.blood`) is everything a page can want:

| Ask | The app |
|---|---|
| `Close`, `Open { panel }` | the shell. Panels: setlist, fcb, guitars, doctor, studio, shorts, cameras, takes, phone, vibe, drops |
| `Undo { id }`, `UndoLast`, `RedoLast` | `history.on(mut panel, store, moment, ask)` on the file lane; then show `said` and run `effects` |
| `Check`, `Skip { id, on }`, `Dismiss { on }` | `onboarding.look`, `.skip`, `.dismiss`, then `look` again; `.seen()` when Setup opens |
| `Fix { action }`, `Recheck` | the doctor's action by name, with `busy` set until it ends; new facts |
| `Press { sw }`, `Job { key }`, `Bank { number }`, `NewSong { bank, sw }` | what the foot's press does, a practice or gig job, another bank, Vibe for an empty switch |

| `Turn { knob, v, done }` | `applogic.turns`: heard while it turns, kept when `done`; keep `turned` until the snapshot has it |
| `TunerOff`, `Shift { by }`, `SetA4 { hz }` | leave the tuner; the rig's pitch shift; the tuner's A4 |
| `Click`, `ClickSound { name }`, `ClickLevel { n }`, `ClickTurn { turn }` | through `metronome_msg`. `ClickMore` is the app's: it opens and closes the rest. Without a record it has beats of its own, struck by `rigd metronome` as built beside the app (OUT-click); while it sounds, send `.Look` a frame |
| `Say { word }`, `Before`, `Now`, `Shipped`, `ToneUndo` | through `tone_msg` |

Set `since` to the seconds since the last press while it's under half a second, so the switch answers.
`covers` are the loaded pictures by the snapshot's paths, and `record` is `applogic.rig.Rig.record`. `made_up.blood` shows how each state
is built. Give `HoldBefore` and the time to a `Hold`: it answers with `Before` or `Now`.

## A live screen
A drawn screen comes alive in one file of its own, `blood/app/NAME.blood`. **`tuner.blood` is the example**: read it first, then the contract
at the top of `live.blood`. Every screen of `screens.play`, `screens.songs`, `screens.film` and `screens.rig` has its file and its lines
in the lists already, and what isn't wired says "isn't connected in Blood yet". So wiring one touches only its own file. The Section editor, the
keys and the band have no place in the shell: `.Go(.Open { name: "section" })` opens them over the page, and `Leave` closes them. The banner shows
over any page while `BannerRoom.page` has a finding.

| Its struct has | |
|---|---|
| `hear(mut r, h: Heard, here) -> Vec<Act>` | What happened. `Shown(true)`: start reading and listening. `Shown(false)`: stop. Then its answers, a `Tick` while it moves, and every line of the router's news |
| `on(mut r, move m, here) -> Vec<Act>` | The owner's hand: hand `m` to the ported state, and turn each of its `Do`s into an `Act` |
| `draw(r, t, mut v)` | The drawing in `screens` |
| `missing(r) -> str` | Why it can't be drawn yet, in the owner's words, or "" |

- **Nothing here touches a file, a program or a clock.** Ask with an `Act`: `Read`, `Write`, `Run` (ends by itself), `Keep` (stays), `Wire` (a
  socket that stays), `Tell`, `End`, `After`, `Router`, `Go`, `Say`. The answer is a `Heard` with the `key` you gave. Keys are your own: no other
  screen sees them. Give each new `Keep` and `Wire` a new key, so the end of the last one isn't taken for this one's.
- **`here`** has the paths, the time, the board (`here.desk`) and `here.rig`. While `here.rig` is false nothing may reach the rig, a camera or the network.
- **Made-up content** (`guitarmood window made-up=1`) goes in `Rooms.made_up`; the real one comes with `Shown(true)`.
- **Check** it like `live_tests.blood`: call `hear` and `on`, and compare the `Act`s. No window, no threads.
- **Guitars listens with `guitarmood guitar listen`** (`app/guitar_work.blood`), a program of its own that holds the take until the owner keeps it. `golden/app/guitar.py` compares it with today's on made-up takes.
- **The rig's screens ask `rigwork`** (`blood/rigwork`, "guitarmood rigwork HOME REPO VERB"): one small job on files, one line of JSON back. Guitars, Find,
  Learn's home, the band's levels, the dropouts and the pedal's setup are live. Not yet: listening to a guitar, sending a new match to the running rig, today's
  plan, and the pedal's upload, which is a dry run that says how much it would send.
- **A screen that has no file yet** is one line in each list in `live.blood`: `Room`, `ROOMS`, `Rooms`, `RoomMsg`, `hear`, `on`, `missing`, `draw`, and
  `moving` if it moves by itself. `room_at` says at which place of the shell it shows.

**Tone and Gear** share one helper, `guitarmood tone serve` (`tone_work.blood`): it owns tone.csv, the preset files and what the rig is told, one
job at a time. `Act.Plays` says which preset is on, `Act.Shipped` puts turned knobs on the board, and `Heard.Undone` says History took a knob or a
word back. `golden/app/tone.py` compares every file and message with today's GuitarMood in two scratch repos (6 s); `golden/app/tone_window.py`
does a word, Before, a knob and their undos with the mouse (25 s).

**Practice, for other screens.** `.Practice { section, bars }` as an `Act` makes that library Section the one that's practiced, opens
Learn's stage and starts it: Studio's "Save and practice", Gig's "Practice these bars" (`bars` from 0, or none for the whole Section). It
never moves the rig's pitch shift. What starts stops whatever played, on any page: `app/one_plays.blood`, and a new page that plays goes in its lists. The loop itself is `guitarmood practice REPO serve QUANTUM SOCKET` (`blood/practice`), which `app/learn.blood`
starts and talks to in lines: a press in, what it says and where it is out, as JSON. The metronome is `.Open { name: "metronome" }`, and it follows Practice's
player. "Wait for me" sends it `pause` and `resume`.

**Another speed in the middle of a song.** mpv takes it while it plays, without a gap and without another pitch: send
`learning.player.line(.Speed(0.85))` into its `--input-ipc-server` socket (a `Wire` that stays, then `Tell`), or call `learning.mpv.Mpv.set_speed(0.85)`
from a program that holds the `Mpv`. Start it with `--af=scaletempo2`, as `learning.player.Playback.args` does. Whoever follows its position must
hear of the new speed too: `learning.capture.Passes.speed_changed`, `learning.metronome.Follower.moved`, and `.Tick(.Some(Playing { speed, .. }))` for
`learning.live_screen`. The pass it happens in isn't scored. Practice takes 50 % to 120 %; 42 changes in two passes match Python's (experiments D139).

**Building and looking around.** `blood/build-app OUT` makes the app and what must stand beside it: `OUT-film`, which the filming screens ask for
everything, and `OUT-guard`. `blood/try-it [plain|forge] [PLACE]` opens it for the owner with made-up songs, a home folder that's thrown away, and
no rig. `golden/app/window.py` checks the real window on a display of its own; `golden/filming/live/window.py` films made-up clips there.

**The graphics card.** The app uses the built-in one unless `~/.config/guitarmood/gpu` says `any` (or `gpu=any`). The board is on the display 0.27 s
after the start (0.26 to 0.41, five starts, measured by pixels), against 2.58 s when the NVIDIA card has to wake up.

### The doctor, practice, the phone, Vibe and the Section editor

- **Doctor** (`app/banner.blood`, `guitarmood doctor`). Once a second it looks at the engine, rigd's process and `pw-top`; the interface, the
  links and the mixer are read more seldom. The light is in the top bar on every page, and the banner is only for what stops the sound. It
  fixes something only on a press. Not looked at yet: heat and busy programs, the disk, TONE3000's log, and silence while playing.
- **Practice** starts with one act: `.Practice { section, bars }`. The plan's buttons are `.Shorts { action: "plan", arg }`, because the plan
  runs in Practice's own program.
- **Phone** (`app/phone.blood`, `guitarmood phone`, remote/README.md). It does what `remote.py` does, and `golden/app/phone_acts.py` compares
  the two on 225 requests. An action is another screen's own press: `.As(RoomMsg)` presses that room's button, `.Then` says it's done, and
  `.Watch` keeps Takes, Film or Tone going for a phone while the window shows something else. Nothing listens before Turn on. Then it's this
  laptop's Wi-Fi address, or `GUITARMOOD_REMOTE_HOST`; every check sets that to 127.0.0.1. The address holds a one-use code: it goes to the
  screen, never to a log. Record and
  Discard are Film's program with one Take (`guitarmood-film … one SECTION`). Its sound, and that of FILM IT's Takes, is `guitarmood take`
  (`app/take.blood`): it plays the Section once, has the host record, and links the three WAVs into the Take. With the rig off both say so.
  A Take that lost sound, because the laptop was too busy, has `lost_s` in its take.json: red among the Takes, failed in its check and on the phone, never FILM's best (D146).
  A Take that nobody looks after ends by itself: Blood's rigd stops it 30 s after the last word from `guitarmood take`, after 15 minutes (practice.py has
  no limit), or with under 2 GB free. The Take up to there is kept, and the window says so when it opens next. `rig record` and practice.py say no such word,
  so rigd records on for them as before. The Rust rigd and Qtractor don't know the word: there a Take still ends when the app opens.
  `golden/app/take.sh` records with it and with practice.py and compares. What may be tried against the page: `remote/side/attack.py`.
- **Vibe** (`app/vibe.blood`, `guitarmood vibe`). Builds are in vibe.py's folder and form, and outlive the window. Connect is
  `guitarmood vibe connect` (`app/connect.blood`): the key goes in on stdin, and the sign-in goes to its own file and nowhere else. It has only
  been run against the stand-in in `golden/app/window.py`, never the real site.
- **An empty screen** uses `kit.nothing`: what's missing, how it gets there, and one button that starts it.
- **Film without its helper** (`app/repair.blood`) offers Repair, which is `blood/build-app OUT film`, and never while the rig plays.
- **Section editor** (`app/section.blood`) is Studio's room with another page, so there is one way to read, play and save a Section.

`golden/app/window.py APP GUARD SCRATCH only NAME...` runs single cases, and `only sheet` or `only sheet_forge` takes a picture of every live
screen.
`only full` and `only full_forge` (full.py, about 4 minutes each) do the same with a life in it, all made up: songs, Takes, scores, a week of practice, a preset playing and sound coming in,
each place 1200 and 600 wide. Their sheets are `screens/pictures/full-plain.png` and `full-forge.png`.

## What the window's loop owes the kit
`ui` gives the keyboard only to controls that show, so two things need the `Scene`:
- **Tab:** call `kit.tab(mut w, back)` before giving `ui` a Tab. When it returns an id, draw a frame and send `.Focus { id }` instead.
- **Dialogs:** keep one `kit.Held` and call `held.next(w)` after every frame and input; send what it returns as `.Focus { id }`. The keyboard
  then starts on the safe answer, stays in the dialog, and goes back when it closes.

More pieces: `dial` (a slider stays the default), `stars`, `card` (takes the keyboard), `slider_held` (says when it's let go), `show` (scroll
to a thing), `picture`, `big`, and `file_box` with `paths` (a pasted file path).

## Nothing cut
`kit.faults(scene, …)` runs everything here. On the highway it gets the road's place, where notes may be cut at the sides, and only there.
`kit.cuts(scene, w, h)` finds words and buttons cut by the window or their group, or closer than 4 px to its edge. `ui.lint_layout` can't:
it reads layout nodes, and text at a place (`kit.text`) isn't one. The picture programs fail on either, and the tests run both on every
page in both looks at five sizes, and check that each Tab stop has the bright edge. Add a new screen to `faults` in `pages/tests.blood`.

A place that scrolls says so: after each frame `kit.fold` finds the ones with more below what shows, and `Screen.draw` lays "More" and a fade over
their foot (`kit.more_below`). A page needs nothing for it, but its content has to be `.Hug`: a `.Fill` row in a scroll can't be scrolled to its end.
The tab goes further: `drawing.folds` leaves space so that no line of bars is cut at the foot, and `Notes.fit` draws a little smaller when that shows one more.

## Today's QML in `ui`
| QML | Here |
|---|---|
| Repeater, ListView | a `for` loop; `v.list` with `ui.VList` for long lists |
| Behavior, NumberAnimation | a curve in `drawing`, from the time; or `Style.animate`, `v.spring` |
| Shortcut | `v.key(key, mods, msg)`; Ctrl arrives as `cmd` |
| Image, UiIcon | `v.image`, `v.icon` |
| TextInput | `v.field`, `v.text_field` |
| Slanted lines, strokes | `v.canvas`: smooth edges, which triangles don't have |

## Gaps on Linux (read in ui's source, not tried)
No file drop: `ui`'s window refuses every drag, so a file comes in by its path. No file dialogs (`ui.desktop` returns `Unsupported`), no screen reader support, no input method under Wayland, no horizontal
scrolling, no pinch, no custom shaders and no blur of what's behind. Glows are pictures the kit makes at the start.
Also missing on Linux: an input method under Wayland, and horizontal scrolling.

## Glow and shaders (read)
- `Style.gradient` (two colors, linear) and `Style.shadow_blur` (a soft shadow) are there.
- `v.tris` takes a color per corner, so a fan of triangles makes a round glow. Triangle edges aren't antialiased.
- The Linux shader can draw a round glow (`QUAD_GLOW`, `ui.engine.glow_quad`), but no `View` call sends one.
- `PaintRect.material` picks a custom shader, but the Linux renderer has no code for it.
- No blur of what's behind on Linux: `frost` is macOS only.

## NOTES as data (runs)
`learning.drawn.sheet(...)` gives everything NOTES draws, compared number for number with `notes_bridge.section_view`. The
window draws the `Sheet` and works nothing out itself. How each number maps to the paper stands in the module's own doc.

| Draw | From |
|---|---|
| Bars, beats, beams, rests, tuplets, P.M. runs | `sheet.bars` (`tabs.DrawnBar`), `bar.w` cells wide, x from 0 to 1 inside the notes |
| String names and the tuning | `sheet.labels`, `sheet.first` (the owner's number for the top line), `sheet.tuning` |
| Colors over a note | `sheet.mark_of(note, beat)`: one mark per pass, newest first, plus missed, edited and added |
| Weak bars | `sheet.weak`, matched on `bar.cb` |
| The strip under the tab | `sheet.pass` |
| "Not a real tab" and guessed bars | `sheet.source`, `sheet.guessed_grid` |

Clicks go back as `learning.notes_screen.Msg`: a bar's number is `TapBar(bar.cb)`, a note's new fret `SetNote { id: note.id, … }`.
The playhead is `notes_screen.State.position`, in the song's seconds, between `bar.t0` and `bar.t1`; `beat.t` places it.

## Today's 72 QML files, and what replaces them
Read from each file's signals, buttons and calls to the rig on December 26, 2026. Then 14 had no home and 8 left an action behind; `screens.rig` now draws
15 of those 22, and six more pieces came after. Today: 49 are replaced, 1 are replaced but still leave an action behind, 20 are parts of the kit, 2 can go, and 0 have no home.
"Replaced" means drawn and tested on made-up data; the app still has to connect it. "play", "songs", "film", "learn" and "rig" are `screens.play` and so on.

**Replaced, with something missing**

| QML | Blood | No home yet |
|---|---|---|
| ModeBar | the bar in `blood/app/window.blood` and `screen.blood` | Search and the pitch shift in the bar: / and [ ] open them |

**Had no home until `screens.rig`**

| QML | Blood | What was missing |
|---|---|---|
| DoctorBanner | rig `draw_banner` | the one cause and its fix across every page when the sound stops |
| DropsPanel | rig `Dropouts` | every dropout with its likely cause; Clear the log; Open the doctor |
| FcbSetupPanel | rig `draw_pedal` | the five steps, calibration among them: Send the layout, It's saved, The light never flashed, Skip the test, Look again |
| GuitarArt | rig `Guitars` | the drawn guitar |
| GuitarPanel | rig `Guitars` | pick a guitar and voice, match it, name a new one, the tone reference, noise gate, reset or delete |
| HelpLayer | rig `draw_banner` and pages Doctor, over any page | it only holds the banner and the doctor's sheet |
| LearnHome | rig `Home` | Learn's first page: today's plan, Practice, Options, Tab, Add a song, each song's next step, Progress, phone |
| Main | `blood/app`, pages Board, rig `Pitch` and `draw_setlist` | the pitch shift sheet and the setlist sheet |
| RemoteCard | rig `Phone` | phone remote on and off, its code and address, who's connected |
| SearchPanel | rig `Find` | find a song or sound, and press its switch |
| SettingsPage | rig `draw_keys`, pages Start | every key, and the way to Pitch shift, History and Doctor |
| ShortsPanel | learn `practice`, pages Metronome, rig `Band` | how loud the record's guitar is (`Band` with only its Guitar part) |
| StemMixer | rig `Band` | the band's parts at their own levels, Reset |
| StudioView | songs `studio`, play `ask`, rig `Section` | the Section editor: Set here, Cue, First note, End, its sound, the record's pitch as a note, Save, Save and practice, Delete |
| VibePanel | rig `Vibe` | ask for a sound, watch it build, hear before and after, install, stop, discard, connect TONE3000 |

**Replaced**

| QML | Blood |
|---|---|
| CamerasPanel | film `cameras` |
| DoctorLight | rig `Light`, in the bar |
| DoctorSheet | pages Doctor, which the app shows over any page |
| DoctorView | pages Doctor |
| FilmItPanel | film `filming` |
| FootStrip | pages Board, `draw_strip` under every other mode |
| GetStartedPanel | pages Start |
| GigArt | play `gig` |
| GigButton | play `gig` |
| GigEnd | play `gig` |
| GigSongRow | play `gig` |
| GigStars | `kit.stars` |
| GigView | play `gig` |
| GuitarChip | rig `InHand`, in the bar |
| HighwayView | `screens.highway`, learn `live` ("Wait for me" too), pages Metronome |
| HistoryPanel | pages History |
| LearnQuest | rig `Home`, learn `plan` |
| LearnStage | learn `practice` |
| MiniGameArt | play `games` |
| MiniGameCard | play `games` |
| MiniGamesView | play `games` |
| NotesPanel | songs `notes` |
| Pedalboard | pages Board, with "Add pedal" at the chain's end; play `gear`; both draw each piece with `screens.gear`, whose places, rows and cable are pure numbers in `drawing/gear.blood` |
| PipelinePanel | film `songs` |
| PlanCard | learn `plan` |
| ProgressChart | `kit.chart` |
| ProgressPanel | pages Progress |
| ResultsCard | learn `result` |
| SessionRecap | learn `day`; its upload button asks with film `short`'s question |
| SetupView | pages Start |
| ShortPreview | film `short` |
| TakesPanel | film `takes` |
| ToneView | pages Tone |
| TunerView | pages Tuner |

**Parts of the kit**

| QML | Blood |
|---|---|
| Fx | `t.m` in the theme, off with `still` |
| FxBackdrop | `kit.Lights`, on the highway |
| FxBurst | the highway's sparks |
| FxCount | numbers show their value at once |
| FxEnter | nothing slides in: pages are there at once |
| FxPanel | `kit.panel`, `card` |
| FxShake | nothing shakes |
| ScrollMark | `ui`'s own bar |
| Ui | `drawing.Theme` |
| UiButton | `kit.button`, `buttons` |
| UiChip | `kit.chip`, `word` |
| UiFitRow | `kit.buttons` wraps instead of hiding |
| UiGrid | `kit.grid`, `drawing.columns` |
| UiIcon | `kit.mark` for states; the other icons became words |
| UiList | `ui`'s own scrolling |
| UiModal | `kit.page`, `kit.dialog` |
| UiRow | `kit.narrow(t)` picks one column |
| UiScroll | the middle of `kit.page` |
| UiStageText | `kit.big` |
| UiText | `kit.say`, `word`, `heading` |

**Can go**

| QML | Why |
|---|---|
| Scroller | nothing uses it today |
| UiKeyHints | nothing uses it today; the Keys sheet has every key |
