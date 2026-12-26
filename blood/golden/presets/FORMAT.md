# presets: golden inputs and answers

What `tone3000.py`, `fx.py` and `knobs.py` answer today. A port is right when it gives the same answers. `make.py` writes the
files; `blood run presets.golden.main -- golden/presets/*.json` checks the port. Trees, captures, IRs and mistakes are made up.
The presets are `rigs/*.json` (without `record`, `sources` and `notes`) and `rigs/tone.csv` as committed.

Every comparison is exact: bytes, text, and floats written with the fewest digits that read back as the same double.
Rendered IRs are compared as their 24-bit WAV bytes. A number where a text is expected is the CRC-32 of the text.
Texts are `json.dumps` with its default separators, keys in the order Python holds them.

| File | Holds |
|---|---|
| `t3kb.json` | `trees`: a tree, its `T3KB` bytes and its `.t3kpreset` bytes in hex. `broken`: bytes that must be refused. `floats`: a double's bits, its `repr`, `:g`, and `round` to 0, 1, 2, 3, 4 and 6 places |
| `sheet.json` | `file_sets`: the preset files. `sheets`: a csv (or `tone_csv`), `edits` made to it by `cells_text`, then `errors`, or `rigs` as [resolved, settings, params, file pitch with TONE3000 then rigd playing a downshift, knobs]. `reach` is `affected`; `turns` is [preset, knob, value, `cell_for`, default] |
| `fx.json` | `params`: the table. `fx`: an `fx` object, both scenes, their words, lamps and mistakes, `set` and `turning` MIDI. `wrong`: objects with mistakes |
| `build.json` | `captures`: catalog records and files. `builds`: a preset and its bytes' length and CRC (in full when short). Block ids are `id0`, `id1`... in the order made. Built with `T3K_DAW_TAILS=0` |
