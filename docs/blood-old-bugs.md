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
