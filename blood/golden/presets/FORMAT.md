# presets: golden inputs and answers

What `tone3000.py`, `fx.py` and `knobs.py` answer today. A port is right when it gives the same answers. `make.py` writes the
files; `blood run presets.golden.main -- golden/presets/*.json` checks the port. Trees, captures, IRs and mistakes are made up.
The presets are `rigs/*.json` (without `record`, `sources` and `notes`) and `rigs/tone.csv` as committed.

Every comparison is exact: bytes, text, and floats written with the fewest digits that read back as the same double.
Rendered IRs are compared as their 24-bit WAV bytes. A number where a text is expected is the CRC-32 of the text.
Texts are `json.dumps` with its default separators, keys in the order Python holds them.

| File | Holds |
|---|---|
| `t3kb.json` | `trees`: a tree, its `T3KB` bytes and its `.t3kpreset` bytes in hex. `broken`: bytes that must be refused. `floats`: a double's bits, its `repr`, `:g`, and `round` to 0, 1, 2, 3, 4 and 6 places, then `format_number`. `cints`: an integer and its compressed bytes. `odd`: files with negative counts and sizes. `base64`, `decoded`: JUCE's base64, both ways and cut short. `headers`: a file, then `preset_header`'s id and name |
| `sheet.json` | `file_sets`: the preset files. `sheets`: a csv (or `tone_csv`), `edits` made to it by `cells_text`, then `errors`, or `rigs` as [resolved, settings, params, file pitch with TONE3000 then rigd playing a downshift, knobs]. `reach` is `affected`; `turns` is [preset, knob, value, `cell_for`, default]; `pedal` is `pedal_presets`. `tunes`: a word on a target, and the cells and csv after it, or why not. `vocabs`: a vocab.csv as `read_vocab` reads it |
| `fx.json` | `params`: the table. `fx`: an `fx` object, both scenes, their words, lamps and mistakes, `set` and `turning` MIDI. `wrong`: objects with mistakes |
| `build.json` | `captures`: catalog records and files. `builds`: a preset and its bytes' length and CRC (in full when short). Block ids are `id0`, `id1`... in the order made. `stages`: the IRs that move out of the preset, as mix, labels, and each side's length and CRC of its doubles. `tails` false is `T3K_DAW_TAILS=0`. `files` are local file blocks' files; `board` is the pedal's layout |
| `check.json` | `rigs`: a preset and `validate`'s mistakes. `lines`: a `record` and its `record_line`. `adopted`: a running rigd's `fx` state and the MIDI |

`real.py SCRATCH BLOOD` is the check on the real thing: every preset of `rigs/` with its real captures, built by both and compared
byte for byte. Its output holds the owner's captures, so it stays in the scratch folder.

`cli.py SCRATCH PROGRAM CACHE PACKS` runs the command line (`presets.cli`) and the old programs side by side in two scratch repos:
their words, exit codes and files, builds at three TUNINGs with rigd playing a downshift, writes cut off halfway, and times.

`web.py SCRATCH PROGRAM` does the same for the catalog, the downloads and the sign-in, against a server on this machine with
made-up tokens, and looks for those tokens in every process's command line and environment while curl runs.

`bench.py SCRATCH GOLDEN MATCH [WAV ...]` compares the measuring code (`presets.bench`) with rigsim.py, guitar_match.py and quiet.py
on made-up audio and the DI WAVs. Rounded results must be equal; samples and unrounded dB may differ by 1e-9.

`sim.py SCRATCH PROGRAM CACHE PACKS` runs rigsim.py and the port (`presets.sim`) on the same commands, with a made-up plugin whose sound
depends on every byte of its state: words, results and their names in the cache must be equal, so each finds the other's renders. TONE3000
itself never runs. The port has no host for it: `presets/sim/render.blood` says what a host program is given and gives back. Left in
rigsim.py: the VST3 wrapping of the state and the cache of blocks. `--jobs N` runs N hosts at once, one by default where rigsim.py takes
every core; `jobs` checks that 1 and 4 answer the same. Rendering is refused while the rig runs (`quiet`), which rigsim.py never did.
