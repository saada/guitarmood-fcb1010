# Old bugs the Blood port met

What today's code gets wrong on some input, and what the port does about it. A port matches the old answer unless a line
here says it differs on purpose.

| Where | Input | Today | The port |
|---|---|---|---|
| `state.parse` | `Program change 0, controller 1, value 2` (and `Control change 0, program 5`) | raises `TypeError` | differs on purpose: no event (`applogic.state.parse`) |
| `retune.write_star` | a tone.csv with CRLF line ends | every line comes back with LF, though its doc says no other byte changes | the same (`applogic.retune.star_text`) |
| `onboarding.scored_pass` | two passes logged, none scored | says "2 passs logged" | the same (`applogic.onboarding`) |
| `RigState.feed` | CC 24, 26 or 31 with value 127 on MIDI channel 1: DELAY, LEAD or MOD on a preset without `fx` (only Maiden Harmony today, which SW1-5 don't load) | turns the tuner on, and the rig mutes | the same (`applogic.rig`) |
| `suggest.result` | a proposal file whose JSON is a list, a number or text | raises `AttributeError` | differs on purpose: no proposal (`applogic.suggest.proposal`) |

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

| Where | What happens | What's right |
|---|---|---|
| `tabs.py` through PyGuitarPro 0.11 (`getTiedNoteValue`), GP3 to GP5 | A tied note can get the wrong fret. The library finds the beat it is reading by value, not by place, so an earlier beat of the bar that looks the same hides what came after it. Open string, held, fret 5, held (quarters on string 1) reads as 0, 0, 5, **0** | The tie holds the note before it: 0, 0, 5, **5**. The drawn tab shows the wrong fret; attacks merge ties, so timing and judging don't change. Made-up file: `blood/golden/tabs/files/ties.gp5` |
| `tabs.py` `read_gpif`, .gp and .gpx | A track that names no capo gets the capo of the last track before it that named one (`locals().get("capo", 0)`), which moves all its pitches | No capo named is capo 0 |
| Where | What happens | What's right | Now |
|---|---|---|---|
| `tabs.py` through PyGuitarPro 0.11 (`getTiedNoteValue`), GP3 to GP5 | A tied note can get the wrong fret. The library finds the beat it is reading by value, not by place, so an earlier beat of the bar that looks the same hides what came after it. Open string, held, fret 5, held (quarters on string 1) reads as 0, 0, 5, **0** | The tie holds the note before it: 0, 0, 5, **5**. The drawn tab shows the wrong fret; attacks merge ties, so timing and judging don't change. Made-up file: `blood/golden/tabs/files/ties.gp5` | Fixed in Blood, and in `tabs.py` by PR #147. `blood/golden/tabs` is made with that fix |
| `tabs.py` `read_gpif`, .gp and .gpx | A track that names no capo gets the capo of the last track before it that named one (`locals().get("capo", 0)`), which moves all its pitches | No capo named is capo 0 | Fixed in Blood, and in `tabs.py` by PR #147. `blood/golden/tabs` is made with that fix |

## `remote.py`, the phone page

- A POST that is refused (403 or 404) or longer than 4,096 bytes keeps its connection open with the body unread. The server then
  reads that body as the next request. It still needs the token, so nothing gets in.
- Every connection gets its own thread, with no limit and no timeout. 100 unfinished requests from anyone on the network held
  100 threads.
- `HEAD /api/events` opens the stream, though a HEAD has no body. The Blood server does the same.
- A Take whose file is gone ends the connection with no answer. The Blood server does the same.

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
