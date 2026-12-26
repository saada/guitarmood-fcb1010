# rigs/ — one TONE3000 preset per file

Every number we tune lives in **`tone.csv`**, one sheet; the JSONs keep captures, ids, files and research.
- **Add columns** (`add dB`: levels, `in_db`, `eq_*`): a `*` or `@tag` cell is an offset added to each preset's own value.
- **Set columns** (`set …`: switches, echo, ambience, gate, tone stack): a `*` or `@tag` cell is the default for presets whose own cell is empty.

Precedence: JSON → `*` → `@tag` rows (file order) → the preset's row. Empty cell = inherit.

Workflow, from words to sound:
1. Say it: "make all cleans fatter".
2. `guitarmood tone3000 tune @clean fatter` edits one row of tone.csv and prints each affected preset's before → after (`x2` doubles, `--undo` reverts).
3. `sim`: render the affected presets offline (`affected()` + `build_presets()`) before `build` puts them on the rig.

`guitarmood tone3000 build` turns every `NN-slug.json` here into a TONE3000 preset and
loads them into PC order (`pc` 0–37; bank 1 = Maiden scene presets, banks 0 and 2–7 = song
switches: Dream Theater PC 33–37 (one preset per album and its clean, D41; Octavarium, D42), 80s PC 3–7, 80s Clean PC 18–22, Variety PC 8–12, Modern PC 13–17, 80s Leads PC 23–27, Legends PC 28–32; `blood/pedal/tables.blood` SONGS
maps PCs to switches, so a new bank takes the next free PCs). `rigs/archive/` keeps retired presets (the seven Maiden era banks and the song
presets no longer on the board) for their research; the builder only reads `rigs/*.json`. Captures and
IRs come from the public [TONE3000](https://www.tone3000.com) catalog by id.

Builds are cached in `~/.cache/tone3000-rig/builds` (experiments D34): a preset is rebuilt only
when its JSON, its tone.csv row (or a `*`/`@tag` row that reaches it), a local file it reads or
tone3000.py itself changes, so a rig start, `build`, `tune` and rigsim reuse the rest. A hit is
byte-identical to the build it stored. `T3K_BUILD_CACHE=0` builds everything from scratch.

## Research helpers

```
guitarmood tone3000 search <words> [--gear=amp|amp-cab|pedal|cab|outboard|space|experimental] [--arch=2|1|any]
guitarmood tone3000 models <tone_id> [...]     # description + every model id/name
guitarmood tone3000 check [rigs/NN-x.json ...] # validate + resolve + build in memory
```

`--gear=amp-cab` is a full rig (amp + cab); `amp` is a DI/preamp capture that
needs a `cab` IR; `cab` = speaker IRs; `space` = reverb IRs. Catalog NAM blocks use A2
models (`a2` in `models` output). IR blocks use `a-` models.

## File format

```jsonc
{
  "pc": 10,                          // program change = FCB song switch
  "name": "Iron Maiden",             // preset name (stable: it keys the preset file)
  "reference": "The Evil That Men Do — Seventh Son of a Seventh Son (1988)",
  "rig": "who played what through what, on that record",
  "sources": ["https://..."],        // where the rig facts come from
  "notes": "what's approximated and why",
  "left":  [ /* blocks, slot 1..n */ ],
  "split_after": 2,                  // optional: dual-rig stereo, split after left slot N
  "right": [ /* blocks, slot R1..n */ ],
  "params": { "spreadEnabled": 1.0 }, // optional global-param overrides
  "fx": { /* delay, reverb, chorus, double and the lead: see "The effects" below */ },
  "instance": "clean",              // optional, song presets: play on the clean TONE3000 (D32)
  "record": { /* the record's real rig, structured: see "The record" below */ }
}
```

### The record (`record`)

Every preset ends with `record`: the gear on the record (or, for a non-record preset, the rig it
copies), structured so GuitarMood can draw it under the pedalboard. It is research, like `rig`,
`notes` and `sources`, and the builder ignores it.

```jsonc
"record": {
  "guitar": "Ibanez 'Picasso' (six-string)",  // what played the part, short; "" if unknown
  "chain": [                                  // signal order, guitar excluded, never empty
    {"kind": "amp", "name": "Mesa/Boogie Road King Series I", "detail": "Red channel", "sure": "documented"}
  ],
  "right": {"guitar": "...", "chain": [ ... ]}, // optional: a dual-rig preset's second player or rig
  "note": "one short sentence of caveats, or \"\""
}
```

- `kind`: `pedal`, `wah`, `preamp`, `amp`, `power`, `cab`, `rack`, `fx` or `studio` (console,
  mics, plates and other mix-stage effects).
- `sure`: `documented` (a cited source states it), `reported` (forum, fan or secondhand) or
  `inferred` (the prose's own inference, or our stand-in). Never more certain than `rig`,
  `notes` and `sources` say; gear nobody documented is one honest `undocumented` entry.
- `name` is at most 32 characters and `detail` at most 28 (one UI chip each).
- A new claim needs its URL in `sources`. `check` validates the block (`validate_record`),
  `docs` prints it as "The record:" in RIGS.md, and `blood/check-all` requires
  it on every preset.

### Slots are fixed (footswitch mappings are positional)

| Left slot | role | FCB | default |
|---|---|---|---|
| 1 | `boost` — the lead pedal | SW8, with the lead scene (CC 22) when it loads off | off; on when it's always on in the song |
| 2 | `drive` — the song's drive pedal | SW9 in Variety and Modern (CC 23) | on if always-on in the song |
| 3 | `amp` — amp capture (full rig or DI) | — | on |
| 4 | `cab` — cab IR, or `insert` if slot 3 is a full rig | — | on |

Right chain (only with `split_after`): R1 `amp`, R2 `cab`. Everything before the split (slots 1..N)
feeds both. A pair is two *different* rigs, level with each other and in polarity (experiments D121);
one amp on both sides is one amp, and its width is `fx.double`.

**TONE3000 counts blocks, not slots.** Its "Block 2" is the second *real* block: an `insert` isn't
counted, so an empty slot 1 used to put every footswitch on the wrong block (D121). The builder
therefore writes an empty slot that something follows as a dry block, switched off.

Other globals: EXP B (CC 7) is not a TONE3000 param: it is the DAW's Volume stage before the limiter, so
presets never reset it (experiments D22).

### The effects (`fx`, experiments D120, D121)

Everything with a tail, a tempo or a stereo image plays in rigd's effects section, once, after the
amps: level and mids, the double, the modulation, the delay, the reverb. A preset says what it wants in
`fx`; docs/board-redesign.md has each song's evidence, and `fx.note` what is documented and what is
judgment. docs/rigd.md lists every parameter, its range and its CC; `guitarmood knobs STEM` prints a
preset's two scenes.

```jsonc
"fx": {
  "double": {"mode": "side", "ms": 19, "cents": 4, "db": -6},      // a second guitar that vanishes in mono
  "mod": {"on": false, "mode": "ce2", "rate_hz": 0.6},              // ce1, ce2, tri, jc120, flanger
  "delay": {"on": false, "time": [420, 560], "feedback": 0.35, "db": -9.6}, // ms (left, right) or note values with bpm
  "reverb": {"ir": {"tone_id": 88464, "model_id": 745823, "seconds": 1.0}, "db": -12.7},
  "lead": {"level": {"db": 3.2, "mid_db": 1.5, "mid_hz": 900}, "double": {"on": false}, "delay": {"db": -6, "duck_db": 4}},
  "note": "why these"
}
```

- **Levels are dB against the dry guitar**: `delay.db` is the first repeat, `reverb.db` the reverb.
- **`lead` is SW8's scene**: the rhythm with these laid over it. Naming a block switches it on, so
  `"delay": {}` brings the song's own delay in with the solo.
- **A song loads with exactly these effects.** Its Program Change sets both scenes and lands on the
  rhythm; SW8, SW9 (`delay.on`) and SW7 (`mod.on`) are absolute CCs that the router works out.
- `check` refuses a TONE3000 `echo`, `echo2` or `ambience` block beside `fx`: the wet would play twice.
- **Qtractor has no effects section.** The fallback plays every such preset dry.

A preset without `fx` still works the old way (delay and room blocks in TONE3000, `chorus`): the rest of
this file's "echo", "ambience" and DAW-tail text is about those (rigs/archive).

### The DAW vibe (`vibe`, Legends bank)

No Uni-Vibe LV2 is installed, so `blood/pedal/` `VIBE` is LSP Phaser Stereo set up like one:
four all-pass stages swept together by a sine LFO, staggered across 150 Hz–2 kHz, no feedback,
both sides in phase. It sits *before* the heavy TONE3000 (a Uni-Vibe in front of the amp),
bypassed by default and toggled by SW7 (CC 92) in the Legends bank (experiments D28). A
preset's optional `vibe` block sets `rate_hz` (0.01–20), `depth` (LSP's Depth, 0–10: 1 = the
deepest notches, the Uni-Vibe's Chorus mode; higher leans to its Vibrato mode) and `mix` (0–1);
missing keys take `VIBE_DEFAULT` (1.5 Hz, 1.0, 1.0). `qtractor_rig.vibe_ccs(pc)` turns them
into CC 93/94/95 after the PC. Only presets with a `vibe` block send them, so every preset in a
bank whose SW7 is VIBE needs one (else the last song's rate stays). Not in tone.csv or the simulator.

### Dream Theater: one preset per album, the lead as a scene (experiments D41, D121)

The album presets (`34-images-and-words`, `36-train-of-thought`, `37-octavarium`) load as the rhythm. SW8
turns on slot 1 (the album's lead pedal, with a pre-model mid push in its `eq`: -2 / 0 / +3 / +2 / 0 / -2)
and `fx.lead`: about 3 dB louder, the double off so the solo is centered, the album's solo delay.

### Block types

| type | fields |
|---|---|
| `nam` | `tone_id`, `model_id` (A2), `enabled`, optional `mix`, `eq`, `eq_pre`, `label`, `in_db` (drive the capture harder/softer, ±24), `out_db`, `file` (see Local files) |
| `ir` | `tone_id`, `model_id`, `enabled`, optional `mix` (wet/dry), `trim_seconds` (long reverbs: trims to mono N s), `eq`, `label`, `file` |
| `echo` | generated analog (BBD) delay IR: `delay_ms`, `feedback` (0–0.8), `cutoff_hz` (repeat darkening), `mix`, `enabled`, `label`; optional `reverb` = `{tone_id, model_id, trim_seconds, level_db}` (a catalog reverb IR summed into the same block, so SW10 toggles delay *and* reverb). `delay_ms` 0 = reverb only |
| `insert` | empty slot |

### Long reverbs and echoes run in the DAW (automatic, experiments D25)

TONE3000 convolves an IR longer than 1.0 s in bursts: once every 8192 frames (every 32nd
5.3 ms cycle) it computes the whole tail partition inside one audio callback. Qtractor runs
all three TONE3000s and every plugin in one thread, so these bursts are where the rig's
deadline goes. The builder therefore moves such blocks out of the preset by itself. Write
presets as before; nothing in the JSON changes.

- **What moves:** an `echo` or `ir` block with role `echo`, `echo2` or `ambience` moves when:
  - it comes after its lane's last amp;
  - it is enabled;
  - its kernel is longer than 1.0 s after TONE3000's own trim;
  - it has no `eq`, `in_db` or `out_db`;
  - no footswitch toggles its slot while the preset is loaded (clean, acoustic and harmony
    presets: none; heavy and song presets: their banks' toggle CCs).

  On a split rig, both lanes need the same `mix`. They also need either hard-panned chains
  or the same IR.
- **What the DAW does:** the slot becomes an empty insert, so slot numbers and CC maps don't
  change.
  - `guitarmood rig build` puts one x42 zeroconvolv per distinct stage right after that
    TONE3000. Its kernel is the WAV TONE3000 would load, with TONE3000's trim and normalisation,
    times the mix (`qtractor_rig.tail_wav`); the dry level is 1 − mix and the plugin's wet
    level stays 0 dB. zita-convolver runs the late partitions on its own real-time threads, on
    other cores. Until D30 the kernel went in without the mix, so every moved reverb played
    1/mix (12–22 dB) louder than designed.
  - Each preset's Program Change brings absolute CCs on MIDI ch 9/10/11 (heavy/clean/harmony
    instance) that enable exactly that preset's convolvers (`guitarmood rig layout`, from
    `~/Music/fcb-rig/tails/tails.json`).
- **What stays in TONE3000:** echoes a footswitch toggles (the 80s banks' SW9 song delay,
  Maiden SW8/SW9) and IRs of 1.0 s or less. Short IRs run uniformly, with no bursts. So to keep
  a toggled echo cheap, keep its IR at 1.0 s or less.
- **Build order:** `guitarmood tone3000 build`, then `guitarmood rig build`. The latter refuses to run
  if the installed presets still hold the moved blocks, because those reverbs would play twice.
  `T3K_DAW_TAILS=0` on both builds goes back to everything inside TONE3000.
- **Checking a preset:** `uv run experiments/callback_cost.py NAME --variant as-is --variant
  daw-tails` times every 256-frame callback against the 5.33 ms deadline. rigsim renders the
  DAW stages too.

`eq` = 6 gains in dB for bands [lowshelf 100 Hz, bell 250, bell 650, bell 1600,
bell 3500, highshelf 8 kHz]; `eq_pre: true` applies it before the model. A block has one EQ,
either before or after its model. For a pickup voicing, use the preset's `voicing` (below), not
a hand-written `eq_pre`.

### Voicing, low B and tuning (the owner's JP70, experiments D29)

The owner plays a Sterling by Music Man JP70 seven-string: two ceramic humbuckers (bridge about
18 kΩ, neck about 10 kΩ, measured on two used JP70s; Sterling publishes no pickup specs), a
3-way toggle with no coil split, B E A D G B E. `~/Music/fcb-rig/di-ref.wav` and
`di-palm-b.wav` are this guitar.

**`voicing`**: every preset names the pickup on its record, and the builder turns that name into
pre-model EQ on the amp capture (`tone3000.VOICINGS`, gains per `eq` band):

| voicing | for | curve (100 / 250 / 650 / 1.6k / 3.5k / 8k) |
|---|---|---|
| `humbucker` | PAF and hot humbuckers (no EQ) | 0 0 0 0 0 0 |
| `single-coil` | Strat, Tele, Rickenbacker toasters | −2 −2 −1.5 0 +4 +4 |
| `p90` | P-90 | −1.5 −1 0 +1 +1.5 −0.5 |
| `filtertron` | Gretsch Filter'Tron | −2 −2 −1 +0.5 +4 +5 |
| `piezo` | undersaddle piezo / acoustic | −6 −4 −1 +3 +6 +6 |

- **Form:** `"voicing": "single-coil"` voices every chain; `{"left": "filtertron", "right":
  "humbucker"}` voices each side of a dual rig (two guitarists).
- **Where it sits:** on the `amp` block. `"voicing_block": "drive"` moves it to the slot-2 capture,
  for a chain with no amp (the acoustic), or for an always-on fuzz in front of the amp (Voodoo
  Child, Comfortably Numb), so that the fuzz hears the single coil. On Comfortably Numb, the same
  curve on the Hiwatt after the Big Muff added 790 Hz of centroid. SW9 then switches the voicing
  off with the pedal.
- **Overrides:** a block that sets its own `eq_pre` keeps its curve (Bohemian Rhapsody's
  out-of-phase Tri-Sonics).
- **tone.csv:** its `eq_*` columns post-EQ the chain's end block. On a full-rig amp (the amp is
  the end block) that carries a voicing, a `*`/`@tag` EQ offset skips that block, and a preset
  cell is an error.
- **Why these curves:** pickup physics. The coil's inductance and the cable's capacitance make a
  resonant low-pass. The JP70 bridge (about 8 H, estimated from its 18 kΩ) peaks near 2 kHz; a
  Strat or Tele (about 2 H) near 4 kHz; a Filter'Tron (1.4–1.8 H) near 5 kHz; a P-90 (about 6 H)
  near 2.4 kHz. A humbucker's two coils also comb away some upper harmonics of the wound
  strings. `experiments/pickup_voicing.py` computes the gap and fits it to the six bands; the
  rig caps each band at ±6 dB, because the model's +15 dB or more above 5 kHz would only be fizz
  and hiss after a 4x12. Each curve is loudness-balanced: on a clean preset through `di-ref.wav`
  it moves the level by 0.5 dB or less (`experiments/voicing_check.py`). Re-level with `out_db`
  after changing one anyway, because a fuzz or high-gain preset reacts to the drive.

**`tight_db`** (tone.csv, add, −12…0 dB): extra cut on the amp's pre-model 100 Hz low shelf,
on top of the voicing. It is meant to keep palm-muted B1/C#2 from booming into a gain amp
against E2–A2, while open low chords keep their body. Only Maiden Heavy uses it (−6). D29
measured it on 24 gain presets with `experiments/palm_boom.py` and `palm_lowb.py`:
- At equal input (the synthetic sweep), B1/C#2 already come out 1.7–5.8 LU under E2–A2 on every
  preset tested.
- On the owner's palm take, the low notes are 2–3.5 LU louder because they were picked 4.6 dB
  harder.
- −6 dB cuts the fundamental's share by up to 4 dB, but on most high-gain captures it makes
  the low notes slightly louder relative to E2–A2.

Measure before you set it.

**The whammy's range** (no column): with a hardtail guitar (its profile's `"exp_a": "whammy"`,
`blood/pedal/`), EXP A is a Floyd Rose bar on every preset: toe = rest, heel = strings slack, along a
bar's tension curve (experiments D49). There is no per-preset depth.

**`pitch_st`** (tone.csv, set, semitones; empty or 0 = off): TONE3000's input pitch shifter
(`pitchEnabled` + `pitchSemitones`). It adds 11–31 ms of latency, so it is opt-in and off by
default. Presets whose record is a half step down carry the tag `eb`: Van Halen I, Van Halen
1984 (Panama; Hot for Teacher is in standard), Sweet Child O' Mine, Eruption, Pride and Joy and
Voodoo Child.
- It is one setting for the whole rig, the `*` row's (GuitarMood's TUNING). On rigd no preset change moves
  it, so a cell in one preset's row does nothing there (experiments D124).
- The whole rig in another tuning (A# or C standard on the B-tuned guitar): GuitarMood's TUNING
  buttons write the `*` row's cell and apply it live (README, "GuitarMood").
- This Charming Man is tuned up a whole step (Marr: "tuned up to F#, fingered in G"), so its
  opt-in is `2`.

Shifting the B string down a semitone also shifts B1 to A#1. Tuning the guitar down instead
costs no latency.

### Local files (packs outside the catalog)

A `nam` or `ir` block may add `"file"`, the path of a `.nam` model or IR `.wav` on this
machine. At build time the file replaces the block's catalog `tone_id`/`model_id` (keep
those as the fallback and the credit) and is embedded in the preset like a catalog model.
A missing file fails `check` and `build` with its path; delete the field to fall back.

```jsonc
{"role": "amp", "type": "nam", "tone_id": 1627, "model_id": 425687,
 "file": "~/Music/fcb-rig/packs/ola/randall-satan-50.nam", "label": "...", "out_db": 0.0}
```

Drop folder: `~/Music/fcb-rig/packs/<pack>/`, e.g. `packs/ola/` for Ola Englund's free
Randall Satan 50 and Solar CHUG models (olaenglundshop.com). Pack files never go in git:
the repo is public and those packs grant no redistribution. TONE3000 0.0.12 plays both NAM
generations, A2 (`SlimmableContainer`) and A1 (plain `WaveNet`), so an older free `.nam`
works. A1 files may lack loudness metadata, so re-level with `out_db` after a swap
(experiments D17: the A1 Satan 50 played 5.7 dB under its A2 twin).

## Tone sheet (`tone.csv`)

`guitarmood tone3000 csv` prints what every preset resolves to (`L/R` where its two chains
differ, `-` where it has no such block); `column -t -s, rigs/tone.csv` shows the raw sheet.
Rows: the header, a `#rule` row (each column's rule and unit), `*`, any `@tag` rows, then one row
per preset keyed by its JSON stem. A preset's `tags` cell (space separated: bank `maiden` `80s`
`80s-clean` `variety` `modern` `80s-leads` `legends` `dream-theater`; the 80s Clean and 80s Leads presets carry `80s` too, character `clean` `crunch` `heavy` `lead` `acoustic` `blues`, `stereo`) is what
`@tag` rows match; edit the tags freely. `check` rejects unknown stems, columns and tags,
non-numbers and out-of-range cells, and names the line, row and column.

| column | sets | rule |
|---|---|---|
| `out_db` | preset fader: added to each chain's end block (its cab, or its amp when the cab slot is empty) | add, and the preset cell adds too |
| `in_db` | drive into every amp capture (`in_db` of the amp blocks, both chains) | add |
| `tight_db` | low-B tightening: a cut on the amp captures' pre-model 100 Hz shelf, on top of the voicing (−12…0; "Voicing, low B and tuning") | add |
| `boost_db` `drive_db` `amp_db` `cab_db` | `out_db` of slots 1–4, left/mono chain | add |
| `r_amp_db` `r_cab_db` | `out_db` of R1, R2 | add |
| `eq_100` `eq_250` `eq_650` `eq_1k6` `eq_3k5` `eq_8k` | the six `eq` bands (dB) of each chain's end block | add |
| `boost_on` `drive_on` `echo_on` | slot 1, slot 2, slot 5 + R3 on at preset load (0/1) | set |
| `echo_ms` `echo_fb` `echo_mix` `echo_cutoff` | the echo blocks' `delay_ms`, `feedback`, `mix`, `cutoff_hz` (slot 5 + R3) | set |
| `amb_mix` | `mix` of the ambience IRs | set |
| `echo2_mix` | `mix` of the second delay (`echo2`, slot 6 + R4: the album and Maiden banks' DELAY pedal) | set |
| `verb_db` | every always-on reverb against the dry sound, in dB ("Reverb level" below); with `fx`, `reverb.db` | add, and the preset cell adds too |
| `delay_ms` `delay_fb` `delay_db` `reverb_db` `double_db` `mod_mix` | the preset's `fx`: `delay.time` (the left side; the right keeps its ratio), `delay.feedback`, `delay.db`, `reverb.db`, `double.db`, `mod.mix` | set |
| `lead_db` `lead_delay_db` | the lead scene's `level.db` and `delay.db` | set |
| `gate_db` `gate_hold` `gate_release` `gate_range` | `gateThreshold` (beats `GLOBAL_PARAMS`), `gateHold`, `gateRelease`, `gateRange` | set |
| `bass` `mid` `treble` | the TONE3000 tone stack, 0–10, 5 = flat | set |
| `pitch_st` | opt-in retune in semitones (`pitchEnabled` + `pitchSemitones`); empty or 0 = off; adds 11–31 ms while on | set |
| `hicut_hz` | the High Cut's cutoff (2000–20000 Hz): the DAW low-pass after each TONE3000 ("High Cut" below), not a preset param; `rig["daw"]` | set |

A preset cell overrides its blocks on both chains. Where the two chains differ today (U2 and
Radiohead echoes, Van Halen I ambience, the acoustic's cab EQ), `csv --init` left the cell empty
and the JSON keeps the numbers; `*` and `@tag` offsets still reach both chains. Pickup
voicings (`voicing`, `eq_pre`; that block's `eq_*` cells stay empty too), `echo2`'s time and feedback, reverb tails and `params` stay in the JSON.
`csv --init [--force]` regenerates the sheet from the JSONs. The bootstrap built all 19 presets
byte for byte as before, also with every CSV-covered JSON field deleted.

`tune` moves come from **`vocab.csv`** (word, column steps, why): fatter, thinner, brighter,
darker, tighter, looser, more/less attack, more/less gain, less fizz, warmer, more air, scooped,
mid-forward, drier, wetter, roomier. A `*`/`@tag` add cell moves its offset; an empty preset cell starts from the
preset's JSON value; a set cell starts from today's resolved value. A tune that would take a
value out of range leaves tone.csv unchanged. History is `rigs/.tune-history` (gitignored).
Hooks for the simulator and docs, in tone3000.py: `resolved(name)` (merged settings, params and
resolved blocks), `affected(target)` (preset names a `*`/`@tag`/preset target reaches) and
`build_presets(names, out_dir)` (the `.t3kpreset` files, never into `~/.config/TONE3000`).

### Reverb level (`verb_db`, experiments D30)

The house reverb level is Back in Black's: its 480L Small Wood Room plays 12.6 dB under the dry
sound (the **wet ratio**, `experiments/verb_ratio.py`). Every preset's always-on reverb sits within
±1.5 dB of it; cleans may sit up to +2 dB over it, if the preset notes give the record's reason.
- `verb_db` (add, −24…+12 dB; like `out_db`, a preset cell adds to `*` and `@tag`) moves every
  always-on reverb of a preset together:
  - an ambience IR, or a reverb-only echo (`delay_ms` 0): its `mix`, so that wet:dry moves by the
    given dB;
  - an echo on at load with a summed `reverb`: `reverb.level_db`, plus a mix rescale that keeps
    the echo repeats at their level. TONE3000 normalises each IR to unit energy, so `level_db`
    alone mostly moved the echo, not the reverb.
  - The DAW tails take the scaled mix, so a moved reverb follows.
- Footswitched echoes (off at load) keep their reverb.
- Words: `drier` (−3), `wetter` (+3), `roomier` (+1.5). After a move, check it with
  `uv run experiments/verb_ratio.py STEM` and re-level (`experiments/level_loop.py`).

### Delay level (`echo_mix`, `echo2_mix`, experiments D90)

The house delay level is Back in Black's: its repeats play 9.2 dB under the dry beside them
(`experiments/echo_ratio.py`: E(on − (1 − mix)·off) / E((1 − mix)·off), the delay switched on
against off). Every delay sits at or under it, so a solo delay is heard behind the note, not
over it. A block's `mix` is not that ratio: `analog_echo` peak-normalises its low-passed repeats,
which plays them about 8 dB hotter in the guitar's range than a unit-gain wet, and TONE3000's
unit-energy normalisation only ever turns an IR down. So before D90 a "25 %" solo delay played its
repeats 1.4–3 dB under the dry, and Purple Rain's (35 %) 2.9 dB over it.
- The ratio scales exactly with the mix's wet:dry m / (1 − m), so `tone3000.scale_mix(m, target −
  measured)` lands a delay on the target in one step. Delays already under it stay as voiced (the
  always-on clean delays, −10 to −12 dB).
- GuitarMood's pedalboard turns a Delay's or Room's MIX knob live (drag or scroll, Shift = fine):
  it writes the preset's `echo_mix`, `echo2_mix` or `amb_mix` cell (solved through `verb_db`
  where that rescales the block), patches the live preset and reloads it (`blood/app/`).
  An agent turns the same knob with `guitarmood knobs STEM delay.mix=0.12` ("Knobs" below).
  A taste that ends up hotter than the house level is the owner's call; check new presets with
  `uv run experiments/echo_ratio.py STEM`.

### High Cut (`hicut_hz`, experiments D91)

Every pedalboard ends with a High Cut: a 24 dB/oct Butterworth low-pass (LSP Filter Stereo, IIR,
no latency) last on each TONE3000's track, after its DAW tails, so it darkens the delays and
reverbs too. House 7 kHz, `@clean` 10 kHz, `@acoustic` 16 kHz.
- Why 7 kHz at 24 dB/oct: over all 39 presets it takes 10.3 dB off the five fizziest presets'
  8–12 kHz (Satan 50 Modern and Low Tuned, Van Halen I and 1984, Eruption) and 0.02 dB (worst
  0.03) off any preset's 2–5 kHz presence; loudness moves 0.16 LU at most. A 12 dB/oct slope at
  7 kHz cuts less fizz (6.4 dB) and more presence (0.17 dB); 6 kHz at 24 dB/oct cuts 15.9 dB for
  0.06 dB of presence, so it stays a per-preset move (`less fizz`). `experiments/d91/`.
- The cell's cutoff goes out as an absolute CC right after the preset's Program Change (the layout
  `layout()`, `qtractor_rig.hicut_ccs`): CC 102 heavy, 103 clean, 104 harmony (which follows its
  heavy), linear over the stage's 10 Hz–24 kHz, 189 Hz a step. rigsim plays the same filter.
- Words: `less fizz` takes it 1 kHz lower (with the 8 kHz shelf), `more air` 2 kHz higher.
- GuitarMood's pedalboard shows it as the last pedal, and its FREQ knob turns live (its CC, no
  reload); `guitarmood knobs STEM hicut.freq=6000` is the same turn.

### Knobs (`blood/presets/knobs.blood`)

The pedalboard's knobs and the columns they turn, in one table, so the owner (GuitarMood) and an
agent (Vibe, the CLI) turn the same knob the same way:

| knob | column | GuitarMood plays a turn |
|---|---|---|
| `delay.db` `delay.time` `delay.feedback` `reverb.db` `double.db` `mod.mix` | `delay_db` `delay_ms` `delay_fb` `reverb_db` `double_db` `mod_mix` | its CC, no reload, kept in rigd's copy of the preset (D121) |
| `lead.db` `lead.delay` | `lead_db` `lead_delay_db` | the same, in the lead scene |
| `delay.mix` `delay2.mix` `room.mix` (presets without `fx`) | `echo_mix` `echo2_mix` `amb_mix` (solved through `verb_db`) | the preset reloads with the block patched (D90) |
| `hicut.freq` | `hicut_hz` | its CC, no reload (D91) |

`guitarmood knobs STEM` lists a preset's knobs and values, `guitarmood knobs STEM delay.db=-12
hicut.freq=6500` turns them (tone.csv only, the preset's own row), `--list` shows the table.

A knob's **default** is the preset as shipped: what it reads with its own tone.csv cell as
committed at HEAD of the checkout, every other cell as it is now (D92). So the voicing in tone.csv
survives a reset, and the owner's turns (the working tree) are what goes back. `guitarmood knobs STEM`
marks a knob off its default with `*`; `guitarmood knobs STEM --reset [KNOB ...]` writes HEAD's cell
text back (or empties the cell where HEAD has none) for those knobs, or all of the preset's, and
touches no other cell. GuitarMood's double-click and pedal menu are the same reset, heard live.

### "More attack"

| lever | move | rough effect on pick attack | basis |
|---|---|---|---|
| `eq_3k5` | +1.5 dB | +1.5 dB at 3.5 kHz and about +0.7 dB at 2.5 and 5 kHz (bell, Q 1.4): the pick click rises against the note body. The cleanest lever. | EQ curve; not yet measured on the rig |
| `in_db` | −1 to −3 dB | On high-gain captures less drive means less of the capture's own compression, so each pick stands further above the sustain; +3 dB does the reverse (more grind, softer edge). On clean or edge-of-breakup captures, + adds bite instead. Re-level with `out_db`. | not yet measured |
| `gate_hold` / `gate_release` | 50 / 100 → 10 / 15 ms | Leaves the onset alone (picks at −30 to −50 dBFS pass with 0.0 dB change; a −60 dBFS pick loses 4.9 dB) but ends each chug sooner, so the next one starts from silence and reads punchier. | experiments D16, simulated |
| bus compressor | keep bypassed | Its −18 dB threshold, 3:1 ratio and 10 ms attack take a pick 6 dB over threshold down by about 4 dB after the first 10 ms; it flattened palm mutes ("too muffled"). It is one bus for all presets (`blood/pedal/` `COMPRESSOR`), not a tone.csv column. | experiments D16 |

A NAM block's optional `"slim": 0` runs its A2 capture at LITE size. It costs far less CPU but
changes the sound and adds distortion, and no preset uses it (experiments D31).

### Useful `params`

`spreadEnabled`, `spreadWobble` (0–1), `spreadWobbleEnabled` — stereo
widening / chorus-like movement; no preset uses it since D121 (nor `align*`: it delays one side of
one performance, which combs in mono). For dual rigs: `chainPanLeft` 0 / `chainPanRight` 1,
`chainInvertRight` 1 where the two captures are out of polarity (measured, `experiments/d121/polarity.py`). `toneBass`/`toneMid`/`toneTreble` (0–10, 5 = flat).
Gate (TONE3000 ≥ 0.0.11): `gateRelease` (5–500 ms, default here 100), `gateHold` (0–200 ms,
here 50), `gateRange` (20–80 dB, here 80): the builder's defaults reproduce v0.0.9's fixed gate;
a tight high-gain preset can set e.g. release 15 / hold 10. Pitch (≥ 0.0.11, off by default):
`pitchEnabled`, `pitchSemitones` (−24…24), `pitchStep` (1 = whole semitones), `pitchTonality`
(1000–20000 Hz, 20000 = off), `pitchWindow` (0–3 = 20/30/40/60 ms; adds 11/16/21/31 ms latency
while on). Unknown ids are an error. The full baseline is `BASE_PARAMS` in tone3000.py.
Output level (+12 dB) and gate (on at −60 dB) are global (`GLOBAL_PARAMS`) and win over `params`; tone.csv's gate and tone-stack columns win over both.
`outputLevel` is a fixed per-preset level, not the volume pedal: EXP B drives the DAW's Volume
stage on top of it (0 dB at full toe and until the pedal moves, heel silent; `blood/router/`, D22).

IRs that aren't 48 kHz, or whose data chunk has an odd byte length, load as *silence*
in TONE3000; the builder re-encodes them
automatically (mono, first channel), so any catalog IR is usable.

TONE3000 has no modulation, wah or delay blocks (chorus/flanger/phaser/wah): use Spread/Align
never for width (it combs the mono sum): chorus, flanger, double and delay are rigd's (`fx` above). Since v0.0.11 it can pitch-shift the whole
input (see Useful `params`), but with no dry blend and no scale awareness.

## The Maiden bank (FCB bank 1): album model since D41

The Maiden bank has three presets: heavy on the Brave New World / Dance of Death chain,
clean on Strat-voiced Fender Twins with a chorus for the Revelations and Infinite
Dreams intros, and acoustic as steel-string body IRs for 2 A.M., with no capture that distorts
(experiments D31). Since D41 it plays like Dream Theater: SW1 loads the heavy preset (rhythm) and
its generated harmony partner on ch 3, SW2/SW3 the clean and the acoustic on the clean instance,
SW8 LEAD is Gers' GE-7 mid boost (slot 1) with the lead scene, SW9 DELAY The Evil That Men Do's 375 ms. The Madness delay and the CRUNCH scene are retired (the guitar's volume
knob is the crunch). The presets keep their `scene` kinds, which pick the TONE3000 instance
(`heavy` ch 1, `clean`/`acoustic` ch 2) and generate the harmony partner:

| `scene` | loaded into | used by |
|---|---|---|
| `heavy` | heavy instance (PC on MIDI ch 1) | SW1 MAIDEN HEAVY |
| `clean` | clean instance (PC on ch 1 + 2, CC 81 127) | SW2 MAIDEN CLEAN |
| `acoustic` | clean instance (PC on ch 1 + 2, CC 81 127) | SW3 MAIDEN ACOUSTIC |

The scene machinery (`tone3000.SCENES`, CC 80 drive / CC 81 rig, five scene switches) is still in
the code: put a bank number in `blood/pedal/tables.blood` `SCENE_BANK_NUMBERS` to play a bank's scene presets as
scenes again.

Add `"scene"` and `"bank"` to these presets. Because SW10 only reaches the heavy
instance, `clean` and `acoustic` presets keep their delay and reverb switched *on*.

### Per-song settings and generated harmony presets

A heavy scene preset can carry a `song` block, which `guitarmood rig helper` sends to the
DAW when the bank loads. `harmony_scale` names the x42 autotune scale that has the same notes,
e.g. E natural minor = "G Major" and D Dorian = "C Major":

```jsonc
"song": {"reference": "The Trooper", "harmony_scale": "G Major", "tempo_bpm": 160,
         "solo_delay_ms": 375, "harmony_trim_db": -0.5, "sources": ["..."]}
```

The builder also generates one `harmony` preset per bank from the heavy preset's partner
chain (amp and cab only), numbered after the files. The FCB loads it on PC channel 3 for the
DAW's harmony TONE3000. Reverb tails in `echo.reverb` and `ambience` blocks are capped at
`IR_TAIL_MAX_S` (2.0 s), because long convolutions cost xruns with three instances.
