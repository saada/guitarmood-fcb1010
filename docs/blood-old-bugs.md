# Old bugs the Blood port met

"Today" is the Python, QML and Rust that went after commit `137b513`.

What today's code gets wrong on some input, and what the port does about it. A port matches the old answer unless a line
here says it differs on purpose.

| Where | Input | Today | The port |
|---|---|---|---|
| `state.parse` | `Program change 0, controller 1, value 2` (and `Control change 0, program 5`) | raises `TypeError` | differs on purpose: no event (`applogic.state.parse`) |
| `retune.write_star` | a tone.csv with CRLF line ends | every line comes back with LF, though its doc says no other byte changes | the same (`applogic.retune.star_text`) |
| `onboarding.scored_pass` | two passes logged, none scored | says "2 passs logged" | the same (`applogic.onboarding`) |
| `tuner.py` `tuned`, `TunerView.qml` | a string that was held in tune and is out again | its check stays while the tuner says how far off it is, and it still counts for "All in tune" | differs on purpose: the check goes while the last reading of that string was out (`Tuner.done` in `screens/pages/tuner.blood`). `rigapp.tuner` still gives the old `tuned` |
| `RigState.feed` | CC 24, 26 or 31 with value 127 on MIDI channel 1: DELAY, LEAD or MOD on a preset without `fx` (only Maiden Harmony today, which SW1-5 don't load) | turns the tuner on, and the rig mutes | the same (`applogic.rig`) |

`aseqdump` never prints the first one, so no real input meets the difference.

## The pedal's modules

The port gives the Python's answers, wrong ones too, so the two can be compared byte for byte. These are fixed after the
switch, not during it. Lines are those of the Python file; the Blood copy is in the last column.

| # | Where | What happens | What it should do | In Blood |
|---|---|---|---|---|
| 1 | `lib/fcb1010.py:265` (read at 182) | `get_raw_sysex` marks relay 1 with bit 1 of byte 2334, which is always set already (line 261), and `parse_sysex` reads bit 2. A dump never carries relay 1. | Write bit 2 (`\|= 4`), checked against a dump of the real pedal | `pedal/sysex.blood`, `Fcb.to_sysex` |
| 2 | `lib/fcb1010.py:168` | `parse_sysex` puts a preset's note in `.note`, but the note is `.note_value` everywhere else. A parsed dump always shows note 60. | Set `note_value` | `pedal/sysex.blood`, `Fcb.from_sysex` |
| 3 | `lib/fcb1010.py:350-352` | `load` puts CC 2's three columns on CC 1, over CC 1's own. CC 2 keeps what it had. | Set `cc2_*` | `pedal/config_text.blood`, `Fcb.load_csv` |
| 4 | `lib/fcb1010.py:404-406` | `save` writes CC 1 in CC 2's columns, so CC 2 isn't saved. | Write `cc2_*` | `pedal/config_text.blood`, `Fcb.save_csv` |
| 5 | `lib/fcb1010.py:388` | `save` counts banks and presets from 0 but subtracts 1 from each, so every row holds the preset 11 places earlier, and the first rows wrap to the end. | `bank * 10 + offset` | `pedal/config_text.blood`, `Fcb.save_csv` |
| 6 | `lib/fcb1010.py:390` (read at 331-334) | `save` numbers banks and presets 0 to 9, and `load` takes 1 to 10 and skips the rest. | Write `bank + 1, offset + 1` | `pedal/config_text.blood`, `Fcb.save_csv` |
| 7 | `lib/fcb1010.py:373` (read at 304) | `save` breaks four column titles over two lines, and `load` wants them on one. `load` refuses every file `save` wrote. | Write the titles `load` wants | `pedal/config_text.blood`, `CSV_FIRST_SAVED` |

The rig calls none of `load` and `save`, and its dumps use neither relays nor notes, so none of these reach the pedal today.
# Bugs in the old code, found while porting to Blood

The port matches the old behavior unless an entry says otherwise.

## `fcb_router.py`

- **`fcb_router.py table` crashes** with `IndexError: tuple index out of range`. `table()` prints every event as a PC or a CC, but
  since D121 the layout also holds `("fx", "lead")` markers. Only that command is affected. The Blood `table` prints them as `fx lead`.
- **The router dies when the rig goes away under a message.** `drain_output()` raises `ALSAError: No such file or directory` when the
  rig's port vanishes between the message and its delivery. GuitarMood starts a new router 2 s later, so the pedal is dead until
  then. The Blood router drops that one burst and joins the new rig at its next check, within 1 s.
- **Two paths into the rig at shutdown.** `_close()` links the pedal straight to the rig before the router's own client is gone, so a
  message in that moment can arrive twice. The Blood router takes its own link out first.
# Bugs the port found in the old code

Each is matched on purpose or fixed in both, so old and new can be compared.

| Where | What happens | What's right | Now |
|---|---|---|---|
| `tabs.py` through PyGuitarPro 0.11 (`getTiedNoteValue`), GP3 to GP5 | A tied note can get the wrong fret. The library finds the beat it is reading by value, not by place, so an earlier beat of the bar that looks the same hides what came after it. Open string, held, fret 5, held (quarters on string 1) reads as 0, 0, 5, **0** | The tie holds the note before it: 0, 0, 5, **5**. The drawn tab shows the wrong fret; attacks merge ties, so timing and judging don't change. Made-up file: `blood/golden/tabs/files/ties.gp5` | Fixed in Blood, and in `tabs.py` by PR #147. `blood/golden/tabs` is made with that fix |
| `tabs.py` `read_gpif`, .gp and .gpx | A track that names no capo gets the capo of the last track before it that named one (`locals().get("capo", 0)`), which moves all its pitches | No capo named is capo 0 | Fixed in Blood, and in `tabs.py` by PR #147. `blood/golden/tabs` is made with that fix |

| `notes.py` `synth` (the bar preview) | A note that starts up to 1 ms before the stretch is let in, but its place is then negative and numpy raises `ValueError`, so there is no preview | It starts with the stretch | Fixed in Blood (`blood/listen/metronome.blood`); `notes.py` still does it |
| `notes.py` `load_corrections` | A damaged `notes.corrections.json` reads as no corrections, and the next edit saves over it | Say so and leave the file alone | Fixed in Blood (`tabs.corrections` fails); `notes.py` still does it |

## `remote.py`, the phone page

- A POST that is refused (403 or 404) or longer than 4,096 bytes keeps its connection open with the body unread. The server then
  reads that body as the next request. It still needs the token, so nothing gets in.
- Every connection gets its own thread, with no limit and no timeout. 100 unfinished requests from anyone on the network held
  100 threads. The Blood server keeps 64 connections, drops the oldest unfinished one for a new one, and gives a request 30 s
  (`blood/remote/side/limits.py` tries it with 200 strangers).
- `HEAD /api/events` opens the stream, though a HEAD has no body. The Blood server does the same.
- A Take whose file is gone ends the connection with no answer. The Blood server does the same.

### The token travels in the open

The page is plain HTTP, and the token is in its address (`?t=`). Anyone who can read the network's traffic, the phone's history or
a photo of the QR code can press switches, and watch and delete Takes, until the remote is turned off. On a home Wi-Fi with a
password that is few people. On a venue's or a hotel's it can be anyone. The Blood server has the same exposure in its `token` mode.

| Option | Stops | Doesn't stop | Costs |
|---|---|---|---|
| The token expires: after 12 hours, and after 30 minutes with no phone | an old link, a photo of the code | someone listening now | a new scan now and then |
| The QR code holds a code for one use, traded for a cookie | history, screenshots, a second scan of the code | someone listening now, who can copy the cookie | a new code for each phone |
| The token works only from the first phone's address | most copies on the same network | someone who takes over that address | a new scan when the phone's address changes, one phone a code |
| HTTPS with a certificate of our own | listening | a person who accepts any certificate | a full-page warning on each phone |
| A private network between phone and laptop (WireGuard, Tailscale) | listening, and strangers reaching the page at all | | an app on the phone |

Recommended: the first two together. They need nothing on the phone, and end what a leaked address is worth. Against someone
listening, only the last two help: until then, turn the remote off on a network that isn't yours. The Blood server has
both, behind its `pair` line (blood/remote/README.md). The live server is unchanged.

## `app.py` and `engine.py`, starting and closing

`blood/shell/rig.blood` differs on purpose in all of these.

- **Closing the window while the rig starts can leave it on.** `stop()` sees no rig yet and the program ends, while the start's
  thread has just asked for one. The port waits for that step, then stops what it started.
- **It can join and stop somebody else's rigd.** `pid()` takes the first `rigd` that `pgrep` names, also a `--silent` test copy.
  The port passes those over, and stops only the process id it started or took over.
- **A second GuitarMood takes the first one's rig along when it closes.** The launcher prevents it, a terminal doesn't. In the
  port the second one is a guest: it starts no router while another runs, and leaves the rig on.
- **A failed start leaves its rigd running** until the window closes. The port stops it at once.
- **GuitarMood killed in the middle of a start leaves rigd on.** The port has a small guard program for those seconds
  (`blood/shell/guard`). Once the rig is live, a crash leaves it on as today, and the next start joins it.

## `Main.qml`

- LEARN's tab, pressed on the practice stage, should go to LEARN's home. `pickMode` sets `learnPick` to "home", and `go()` then
  sets it back to "auto", so the stage stays. The port does the same (`blood/shell/nav.blood`).

# Bugs the port found in the old code

Each is matched on purpose or fixed in both, so old and new can be compared.

| Where | What happens | What's right | Now |
|---|---|---|---|
| `tabs.py` through PyGuitarPro 0.11 (`getTiedNoteValue`), GP3 to GP5 | A tied note can get the wrong fret. The library finds the beat it is reading by value, not by place, so an earlier beat of the bar that looks the same hides what came after it. Open string, held, fret 5, held (quarters on string 1) reads as 0, 0, 5, **0** | The tie holds the note before it: 0, 0, 5, **5**. The drawn tab shows the wrong fret; attacks merge ties, so timing and judging don't change. Made-up file: `blood/golden/tabs/files/ties.gp5` | Fixed in Blood, and in `tabs.py` by PR #147. `blood/golden/tabs` is made with that fix |
| `tabs.py` `read_gpif`, .gp and .gpx | A track that names no capo gets the capo of the last track before it that named one (`locals().get("capo", 0)`), which moves all its pitches | No capo named is capo 0 | Fixed in Blood, and in `tabs.py` by PR #147. `blood/golden/tabs` is made with that fix |
| `notes.py` `synth` (the bar preview) | A note that starts up to 1 ms before the stretch is let in, but its place is then negative and numpy raises `ValueError`, so there is no preview | It starts with the stretch | Fixed in Blood (`blood/listen/metronome.blood`); `notes.py` still does it |
| `notes.py` `load_corrections` | A damaged `notes.corrections.json` reads as no corrections, and the next edit saves over it | Say so and leave the file alone | Fixed in Blood (`tabs.corrections` fails); `notes.py` still does it |
# Bugs in the old code, found while porting to Blood

The port copies the old behavior unless a line here says otherwise. The old code is left as it is.

- `pipeline.title_from` (PIPELINE's card titles) raises `IndexError` when a Section's name is only a word whose lowercase is
  longer than itself, like "İzmir": it cuts the name at an index counted in the lowercase copy.
- `youtube.fill`: when `upload.json` holds its tags as a list and YouTube's limits refuse the edits, the SHORT preview shows
  the list as Python prints it (`['one'`, `'two']`), because it splits `str(list)` at the commas. The port matches it.
- `youtube.publish` raises on a `youtube.json` that isn't JSON. The port refuses instead, names the file, and says a Short may
  be up already, so a broken file never leads to a second upload.
- `render._master` means to refuse a silent mix ("the mix is silent"), but ffmpeg's ebur128 reports silence as -70 LUFS, never
  -inf, so it masters the silence with a gain of 224 dB instead. The port matches it.

## `studio.py`

- `rig_live` counts every rigd, so Demucs also stood still for an offline render, a bench or a `--silent` test copy. The Blood worker
  uses the shared rule in `blood/quiet`: only a host the owner plays through.
## Practice, NOTES and "Done for today"
| Where | What the owner sees | The port |
|---|---|---|
| `studio.job` and `session_bridge.Session._tick` | After "Done for today", a queue file that can't be read (cut short when the disk filled up, say) counts as a job that isn't there. The screen says the queue is finished and shows the recap, though a Backing or a render may still be waiting and never ran. No message | Differs on purpose: the screen stays on the queue, names the broken file and says to delete it and queue that job again (`learning.queue`, `learning.session_screen`). It goes on by itself once the file is gone |
| `notes_bridge.ab_clip` | The listen check of a bar with a note up to 1 ms before its start plays nothing and says "listen: operands could not be broadcast together…" | Differs on purpose: it plays, with that note on the bar's start |
| `notes_bridge.ab_clip` | The listen check of a bar that starts after the stem's end plays nothing and says "listen: zero-size array…" | Differs on purpose: it plays the tab, and nothing follows it |
| `board.py` `_toggle` | GuitarMood doesn't start (`KeyError: 30`) once `rig.SCENE_BANK_NUMBERS` lists a bank that has all four scene presets: a scene bank's SW9 is CC 30, which `board.TOGGLES` doesn't know | Two entries: `30: ("echo", "t3k")` in `TOGGLES`, and `"echo": "Echo"` among `_toggle`'s labels. Tried on a copy: bank 1 then loads with all ten switches | Not fixed in Python: no bank is listed. Blood names it "echo" already |
| `tone_bridge.py`, a word or a reset whose rebuild fails | The screen shows an error, but tone.csv keeps the word, and one of two preset files can have it | All of it or none | `blood/rigapp/tone.blood` puts back the sheet's cells and the files. HISTORY keeps the entry, whose undo then changes nothing |
| `tone_bridge.py`, A whose rebuild or MIDI send fails | The screen goes back to B while the live file can be A's until the next word, B or start | B's files back at once | Fixed in Blood |
| `tone_bridge.py` `write` | A cell someone else changes between the plan and the write is overwritten, and undo brings back the value before theirs | Their value stays, and the tap says so | Fixed in Blood. An edit of any other cell is kept by both |
| `calibrate.py` `_listen` | A take whose last read is 1 to 3 bytes is lost (`ValueError: zero-size array`) | The take without them | Fixed in Blood (`rigapp/record.blood`) |

## `metronome_bridge.py`, the click beside a record

One cause for the first two: `Follower` doesn't know that a hit is sent earlier than its beat, by how far mpv's position runs behind what's heard
(`position_lag`: 15 ms at 100 %, 50 ms at 50 %). #159 fixed all but the dropouts in today's app. Counted on a made-up player over five minutes (experiments D141):
`blood run learning.bench.main -- clicks python` from `blood/` shows what's left of them, and `-- clicks` shows Blood's answer.

| Where | What the owner hears, and how to see it | How often | The port |
|---|---|---|---|
| `Follower._forget` | A beat clicks twice, about 13 ms apart, like a flam. Metronome on, and change the speed (SW2, SW3) just as a beat sounds: it counts as not struck yet and is asked for again | 12 of 59 changes of speed | Fixed in both: Blood first, and the Python in #159 (D144) |
| `Follower.poll`, `reach` | One click comes up to 32 ms late just after a change of speed, or after the loop goes round, at 60 % and under. It looks 37 ms ahead there, less than the 36 to 50 ms a click has to be early | Some loops at 60 % | Fixed in both: Blood first, and the Python in #159 (D144) |
| `Follower.poll`, a loop | The first click of the count-in is missing each time round, when the loop starts right on a beat, as a loop of whole bars does. mpv stands at the loop's start for the last 0.2 s of a round, which is taken for a pause: the click is taken back. Loop bars with the metronome on and count: "2, 3, 4" | Beside a real mpv 3 of 4 rounds, and 23 ms late in the fourth (D142) | Fixed in both: Blood first, and the Python in #159 (D144) |
| `SongClock`, 10 s of polls | After an audio dropout the clicks stay up to 41 ms off the record for about 5 s, until half the polls are new ones. Heard when the laptop is busy | 183 clicks over 10 ms off after 14 made-up dropouts, 8 in Blood; seen beside mpv under load too (D142) | Differs on purpose for the metronome: six polls running on one side start the line anew. The live judge has the same clock and still does as the Python |
| `Metronome`, as it starts | The first ten clicks or so are up to 10 ms early: mpv stands at the start there too, and those polls count. Heard against a record with a sharp beat | Once in the one run beside mpv (D142) | Fixed in both: Blood first, and the Python in #159 (D144) |

The slow return after a dropout is the one that's left in Python.

Blood keeps two rules of its own, and 5 of the 64,508 golden checks differ by them (case and step of `golden/learning/bridges.json`):

- **10, 222:** the record jumps 71 ms, and Blood is back on it after six polls. The Python's line stays 65 ms off, so it doesn't ask for the next beat when it's due.
- **1, 18**, after a jump back: the click was due 7 ms ago, so it could only sound beside the record's beat. Blood leaves it out.
- **4, 3**, as the metronome starts in the middle of a record: the same, 15 ms late.
- **11, 216**, in a pause: the Python clicks 16 ms late while nothing plays, after a poll without an answer.
- **10, 404**, as a pause ends: 51 ms late. `rigd` strikes nothing over 30 ms late, so both sound the same.

## `rigsim.py`

- **Every render has the gate at -60 dB, whatever tone.csv's `gate_db` says.** `state_for` loads the preset, then writes
  `GLOBAL_PARAMS` over it, and that holds `gateThreshold`. The result's name in the cache does include `gate_db`, so a changed
  value renders again and sounds the same. `gate_hold`, `gate_release` and `gate_range` aren't touched and render as set. The port
  (`presets/sim`) matches it.
  - **Presets with another value: none.** Only the `*` row sets `gate_db`, to -60. Master of Puppets has its own hold and
    release (10 and 15 ms), which rigsim does render.
  - **It never was another value.** All 40 commits of `rigs/tone.csv`, on every branch, have -60 there and nowhere else. No
    `rigs/*.json` in git ever set `gateThreshold`. The builder's own number has been -60 since before rigsim's first commit; the
    -35 dB of the first days is older than rigsim.
  - **So no committed level or tone was measured with a wrong gate threshold.** That covers every notebook entry that levels or
    voices with rigsim. The one thing git can't show is a what-if sheet (`--sheet`) that tried another `gate_db` and wasn't
    committed. The notebook names none: D52's gate work was on the guitar gate before TONE3000, which rigsim doesn't render.
  - It matters from the first preset that gets its own `gate_db`: rigsim would say "no change".
- **A Tone word can put a downshift in twice** (`tone_bridge.py`, `Core.build`; read, not run). `tone3000.py build` writes a preset's file
  through `build_preset`, which leaves out the pitch that rigd plays itself (D124). A word goes through `build_preset_and_tails`, which
  doesn't, so with `downshift` set to `rigd` and the rig tuned below 0 the file it writes has the shift too. The port builds as `build` does.
- **Three taps of LEAD can end the day** (`rig.py`'s state, `app.Bridge._on_event`; read, not run). On a preset without an `fx` section, LEAD,
  DELAY and MOD are taken for the tuner's switch, and three taps of that in two seconds arm DONE FOR TODAY. The port counts SW10's own CC only.
- **Pitch shift: the rig moves, the files don't.** When rigd has the new pitch and tone.csv or a preset can't be written, `retune.set_tuning` puts the
  files back and GuitarMood shows the old pitch, while the rig still plays the new one until its next start. `app/pitch.blood` does the same, and
  says the error on the page.

## `fcb_router.py`, after a rig crash

- **A rig that crashes comes back without its echo, harmony, scene and switches until the next press** (read, and shown by
  golden/app/effects.py: Python sends it only the whammy's rest). **Better on purpose in Blood**: `router/journal.blood` keeps what makes
  the rig sound as it does, and tells a rig that has started once rigd's state file names the new process: the tuner's mute, the match and
  gate of the guitar in the hand, EXP A's job with the bar as it stands, the pitch shift, the preset, SW6 to SW10 as they stood, stored knobs,
  the song's echo and harmony, and EXP B's volume. It's one list (`Translator.again`), also for the first start, and nothing is sent to a rig
  that isn't up yet: a switch pressed then goes into the list. Not kept: knobs stored on presets other than the one playing, which come from the preset files at the next `up`.
- **The helper sends the first song's echo and harmony whenever it starts**, also when systemd starts it again beside a rig that has played on
  (read). In Blood a file beside rigd's state, `told`, names the rig that was told: that one hears only the guitar's match and the bar at rest.

- **The phone page shows a folder of the laptop** (`remote.py`, the state's `text`). Without a Section, Practice says "no Section yet
  (/home/…/section.json)", and the phone gets it whole. **The Blood window leaves the file out**, on the phone and on its own screen.
- **The phone page takes all that's sent to it** (`remote.py`; `blood/remote/side/attack.py` has the attacks). 300 half-sent requests are 300
  threads that never end, and one phone got 26,000 actions through in 2 seconds, each a job for the window. Its link opens for any phone until
  OFF, so whoever sees it once is in. It answers under any name, which alone lets nobody in without the token. **The Blood server** has
  limits for each, a code for one use, and answers only to its own address and page.
- **A recording that nobody stops** (`practice.py`). Killed with -9, GuitarMood leaves the host recording and mpv playing to the Section's end, and a
  folder without a take.json, which no screen shows. When the rig dies in a Take, its WAVs say they're 0 long, and the DI can lack its last third of a
  second. On a full disk the same, and take.json isn't written. **Blood** writes take.json first, notes the recording on the disk, and
  finishes it from the note when Film opens, mends the WAVs' heads, and ends a Take while 200 MB are left (`app/take.blood`).
- **`take.json` is written in place** (`practice.py`, `_finish` and `_settle`), so for a moment a screen reads it empty. Met in
  `golden/app/take.py`. Blood replaces it whole.
- **A Take right after another can get both's sound** (`_collect`): it takes every WAV written since a second before it began. Read from the
  code, not run. Blood takes those that weren't there before.

## `rig-host`, the Rust rigd

- **It can crash while it stops** (SIGSEGV, seen in tests on a busy laptop, D135). The jack crate (0.14) deactivates a client and
  then sets its port and client callbacks to null. PipeWire's libjack tells clients about ports that come and go on a second
  thread, which checks the callback, lets go of its lock and then calls it: null by then. rigd's own clients leaving one after the
  other make such news. The sound has stopped and a take's files are closed by then. What stays behind is `state.json`, `ears.sock`
  and a crash notice. Not fixed in Rust. A fix, not tried: call `jack_deactivate` directly and `std::mem::forget` the clients.
  **The Blood rigd avoids it:** it never registers those callbacks, so there's nothing to call (`blood/audio/jack.blood`).

## `covers.py`

- **A cover whose download breaks off ends the whole fetch** (seen in golden/app/covers_fetch.py): `http.client.IncompleteRead` isn't an
  `OSError`, so `fetch_missing` doesn't catch it, and the records after it wait for the next launch. In Blood it's one cover that didn't come.

## `doctor.py` and `onboarding.py`, on the page

- **"All good" with a warning under it**: a mixer without the input warns even when the guitar is linked straight into the rig and nothing is
  wrong. The ported logic still says so (its golden files are Python's), and Blood's Doctor page shows it as not needed.
- **SETUP says "not set up yet" for a pedal that's connected and routed.** Blood's page says so, and that a press ends the step.
