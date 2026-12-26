# rigd: the rig's audio host (Rust)

Qtractor runs the three TONE3000 instances one after another in one realtime thread (experiments D25).
`rigd` makes each instance its own audio client, so PipeWire runs them on separate cores in the
same cycle (D82). It loads `~/.clap/TONE3000.clap` natively, with the same state blobs Qtractor's
session carries, and the session's LV2 plugins through lilv, with their port values and MIDI bindings
read from `qtractor_rig.session_xml` (D84):

```
guitar → rigd-front   gate, guitar match, whammy (once, as the Heavy track's front end)
       → rigd-heavy   wah, vibe → TONE3000 → 11 tails → octaver, chorus, solo echo
         rigd-clean   TONE3000 → its tail → clean chorus                          } in parallel
         rigd-harmony 3 × fat1 → TONE3000
       → rigd-bus     (effects section, if configured) compressor, volume (EXP B), x42 dpl limiter → outputs
```

It covers the whole audio path, and it stands in for Qtractor everywhere the rig talks to it (D85):
- MIDI comes in on the ALSA sequencer port `rigd:FCB` (`src/midi.rs`), where the FCB router connects and
  GuitarMood and `qtractor_rig.py` send with `aseqsend`, as they did to Qtractor's FCB bus.
- MMC records a take as Qtractor's armed tracks did (`src/recorder.rs`). The take is three float WAVs in
  `~/Music/fcb-rig/`, named the way Qtractor named them: `rig-Rig_Print-N.wav` (the bus, stereo),
  `rig-DI-N.wav` (the guitar, mono) and `rig-Record_Print-N.wav` (practice.py's player, stereo, into
  `rigd-bus:print_l/r`). The three parts are sample-aligned.
- `~/Music/fcb-rig/rigd/state.json` says which session plugins and inserts are on, and whether it's
  recording. GuitarMood reads it when it joins a running rigd, where it asked Qtractor to save its session.

- `~/Music/fcb-rig/rigd/ears.sock` (named in state.json as `ears`): GuitarMood's live judge and tuner hear the
  guitar here, from the samples rigd-front already has (`src/ears.rs`, D112). The live judge's onset detector
  (`src/detect.rs`) and the tuner's estimator (`src/pitch.rs`) are line-for-line ports of `live_judge.py` and
  `guitarmood/tuner.py`, and give the same onsets, pitches and readings. The tap writes a lock-free ring only while
  someone listens, and the detection runs on an idle-class thread, so it never takes a core from the audio threads.
  Without the socket (Qtractor, an older rigd, `RIG_EARS=0`) GuitarMood uses its own capture, as before.

## Choosing it
rigd is the rig's host since D87. `rig_host.py` decides: `RIG_HOST` in the environment, else
`~/Music/fcb-rig/host`, else rigd. With the rig down (GuitarMood closed):
```
uv run qtractor_rig.py host qtractor   # Qtractor hosts the session instead; host rigd (back); host (show)
uv run qtractor_rig.py host blood      # rigd written in Blood (../blood/rigd, experiments D135); host rigd (back)
```
`host blood` builds it first, and changes nothing if that fails. It keeps rigd's unit, process name, ports, state file and
ears. The unit runs `blood-host.sh`, which leaves a note before each start. rigd removes it when it's asked to stop. If it's still there,
the last run crashed, hung or never started, and the Rust rigd plays from then on, until a new Blood build or `host blood`
again. `up` says which of the two came up.

A stop that isn't done after 3 s says in the log where it stood and ends by itself (D151), so systemd's 8 s are only the outer limit.

Proven at the rig's 512 frames, on an audio server without a sound card: the same samples as Rust, and five minutes with no late
cycle (D135). Not proven yet: a sound card, the pedal, the real systemd unit, GuitarMood with it, and anyone's ears.
`qtractor_rig.py up/down/record/stop`, GuitarMood and the FCB router use the chosen host. `up` builds the
session as before, writes rigd's config from it (`export.py`), rebuilds the binary if the source moved on,
and starts the `rigd` user unit (`journalctl --user -u rigd`).

By hand:
```
uv run rig-host/export.py                 # ~/Music/fcb-rig/rigd/{config.json, heavy,clean,harmony.t3kb}
cd rig-host && cargo build --release
target/release/rigd run ~/Music/fcb-rig/rigd/config.json [--silent] [-v]
target/release/rigd render ~/Music/fcb-rig/rigd/config.json heavy di.wav out.wav [B0:76:00 ...]  # MIDI first
cargo test
```
`RIGD_FX_LIB=/path/librigfx.so` (off by default) plays the effects from the Blood library in `../blood/rigfx`
(docs/blood-port.md, experiments D129, D130).

Run it with `PIPEWIRE_QUANTUM=512/48000` like the rig, and only when Qtractor is down, because both
take the guitar input. The rig's quantum is a per-host setting (`qtractor_rig.QUANTUMS`; rigd 512 until
256 runs clean while recording on a quiet laptop, D97), and `RIG_QUANTUM=256` at `up` tries it. `--silent` leaves the outputs unlinked, for a bench with nobody playing.

The guitar comes from the Scarlett's raw capture channel (`Scarlett 2i2 3rd Gen 0:capture_AUX1`),
not the "Input 2" source PipeWire shows: that source is a UCM split, a loopback one quantum behind
the raw port (D97). `export.py` writes both into the config's `guitar_ports`, raw first, found by
their PipeWire properties (`qtractor_rig.guitar_ports`). rigd links the first that links, and only
that one, and says which in its journal (`rigd: guitar from …`). `RIG_GUITAR=split` at `up` keeps
the split.

## The effects section (`fx`)
Everything with a tail, a tempo or a stereo image, once, after the amps (`src/fx.rs`, docs/board-redesign.md, D120).
A config without an `fx` object has no section, and rigd sounds exactly as before.

```
amps → level, low cut, mids → double → modulation → EXP B ─┬──────────── dry ────────────┬→ limiter
                                                           ├→ delay ─────────────────────┤
                                                           └→ (+ from_delay) → reverb ───┘
```
- The dry guitar gains no latency. A block that's off passes its samples bit for bit.
- EXP B keeps its law and its CC 7 + 39, but sits before the delay and reverb: heel down silences the guitar, and what
  rang rings on. Its gain moves in a straight line over each cycle.
- The section follows the Program Changes of the heavy and clean amps and the Selector. Every change is absolute: it
  loads that preset's whole scene. A preset without `fx` plays with every block off.
- A change never cuts a tail. A changed delay keeps its old settings until it fades, and an old room rings out. Up to
  three delays and three rooms sound at once; after that the quietest delay or the oldest room fades.
- The tuner mute also mutes and empties the tails.

`export.py` writes `fx` from the `"fx"` object of each `rigs/*.json` that has one. In a preset, `reverb.ir` is
`{"tone_id", "model_id"}` or `{"file"}`, with an optional `"seconds"` (2.5). In rigd's config it's a name in `fx.irs`:
```json
"fx": {
  "irs": [{"name": "hall", "file": "/path/hall.wav", "seconds": 2.5}],
  "presets": [{
    "pc": 34, "bpm": 100,
    "double": {"mode": "side", "ms": 17, "cents": 4, "db": -3},
    "delay": {"on": false, "time": ["1/4", "1/8."], "feedback": 0.35, "db": -12, "high_cut_hz": 7000},
    "reverb": {"ir": "hall", "db": -18, "predelay_ms": 25},
    "lead": {"level": {"db": 2.5, "mid_db": 3}, "double": {"on": false}, "delay": {"db": -8, "duck_db": 6}}
  }]
}
```
- A block that's named is on, unless it says `"on": false`. `lead` holds only what the lead changes.
- `delay.time` is ms, a note value at `bpm` (`"1/8."` dotted, `"1/4t"` triplet), or a `[left, right]` pair.
- `fx.irs` files have 1, 2 or 4 channels (4 = true stereo: LL LR RL RR), at any rate. Each is levelled at load, so
  `reverb.db` is the reverb against the dry guitar (100 Hz–2 kHz). `delay.db` is the first repeat against the dry.
- Also in `fx`: `start` (the preset before any Program Change) and `channel` (0-based, 11 by default).
- A mistake names its field: `rigd fx check CONFIG`. Live, a bad `fx` costs the effects, not the rig: the journal says why.

| Block | Parameters |
|---|---|
| | `bpm` |
| `level` | `db`, `low_cut_hz`, `mid_db`, `mid_hz`, `mid_q` |
| `double` | `on`, `mode`, `ms`, `cents`, `db`, `low_cut_hz`, `high_cut_hz`. Mode `side`: the mono sum is the dry guitar. `wide`: a copy per side, not mono-safe |
| `mod` | `on`, `mode`, `rate_hz`, `depth`, `mix`, `feedback` (flanger, phaser), `width` (the right side's LFO offset). Modes `ce2`, `ce1`, `jc120` (left dry, right chorused), `tri`, `dimension`, `flanger`, `phaser` |
| `delay` | `on`, `type` (`digital`, `tape`, `bbd`), `pattern` (`stereo`, `pingpong`), `time` (live: `ms_l`, `ms_r`, `div_l`, `div_r`), `feedback`, `db`, `low_cut_hz`, `high_cut_hz`, `duck_db`, `duck_at_db`, `duck_ms`, `mod_ms`, `mod_hz`, `drive`, `balance` |
| `reverb` | `on`, `ir`, `db`, `predelay_ms`, `low_cut_hz`, `high_cut_hz`, `from_delay` |

A type or mode brings its own defaults for what the preset doesn't say (`params.rs`, `character`): tape is darker, wobbles
and saturates; a BBD is darker still. A low cut of 20 Hz or a high cut of 20 kHz is off, and −60 dB is silence.

**Live**, on MIDI channel 12 of `rigd:FCB`: every parameter has a CC, listed with its range and curve by
`rigd fx params` (JSON). 0–127 spans the range. For a finer value, send CC 119 with the low 7 bits first.
`rigd fx midi delay.db=-9 mod.on=on` prints the bytes, a line per parameter, for `aseqsend`. A choice takes its index.
- CC 110 is the lead scene: 64 and up on, below off. Absolute, not a toggle.
- A Program Change loads the preset as stored, so a knob turned before it is gone. CC 118 at 127 stores what plays now
  into the scene, until rigd restarts. In one burst, send the Program Change first and the knobs after it.
- `state.json` has `fx`: the preset, whether the lead is on, and every value.

**Offline.** `rigd render` runs the section. `rigd fx render CONFIG AMP.wav OUT.wav [--key DI.wav] [MIDI...]` runs it
alone on an amp's sound, without the volume pedal and limiter. Both take `C0:22`, `7.5@C0:21` (at 7.5 s) and `delay.db=-9`.
`rigd fx bench [CONFIG]` prints each block's cost.

## Layout
- `src/clap.rs`: a minimal CLAP host. It covers state, the params, latency, audio and note port
  queries, thread checks, log and tail extensions, and MIDI events into `process`.
- `src/lv2.rs`: the session's LV2 plugins (livi/lilv) with Qtractor's MIDI controller rules, unit
  tested: latch or toggle, hook (soft takeover), the log curve, 14-bit CC pairs, pitch bend, and a
  re-activation when a plugin is switched back on.
- `src/rig.rs`: the rig's logic, unit tested.
  - What the inserts' MIDI does, and which instance hears the guitar (`input_open`).
  - Gain ramps over one block.
  - The tails: a uniform 512-frame FFT convolution, so each cycle does the same work. On an
    instance's tail channel (ch 9/10/11) CC n switches tail n and CC 64 + n sets its wet/dry mix
    live, value / 127, gliding over one block: GuitarMood's MIX knob on a moved reverb (D90).
- `src/fx.rs`, `src/fx/`: the effects section. `params.rs` is the one table of names, CCs and ranges, and reads the
  config; `delay.rs`, `modulation.rs` (with the double), `reverb.rs`, `convolver.rs`; `bench.rs`; `tests.rs`.

- `src/shift.rs`: rigd's own downshift, -1..-12 semitones, right before each TONE3000 (D122). Off unless the
  config says `"downshift": "rigd"`, which `export.py` writes when `RIG_DOWNSHIFT` or
  `~/Music/fcb-rig/downshift` holds the word `rigd`. Then a retune below 0 is played here and TONE3000's
  shifter stays off; a retune up is still TONE3000's. `rigd shift DI.wav OUT.wav SEMITONES` runs it alone.
  Unit tested.
- `src/midi.rs`: the sequencer port, and a lock-free broadcast of its messages to every audio client.
  `rigd-front` marks each cycle's messages, so a switch lands in the same cycle on every client. Unit tested.
- `src/recorder.rs`: MMC takes. The bus hands each cycle's five channels to a lock-free ring, and a writer
  thread writes the WAVs. Unit tested.
- `src/ears.rs`, `src/detect.rs`, `src/pitch.rs`: the ears (D112). `rigd ears onsets|tuner DI.wav` runs them
  offline, `rigd ears stdin SOCKET` serves them with the guitar from stdin (GuitarMood's tests). Unit tested, and
  held to the Python by `experiments/d112/equivalence.py`.
- `src/main.rs`: the JACK clients (`rigd-front`, one per instance, `rigd-bus`), the state file and the
  offline `render`.
- `export.py`: the config from the rig's own sources (`qtractor_rig`, `fcb_router`).

## Checked
- D83, TONE3000 and its tails only: heavy and harmony renders null against rigsim at −126 dB. Clean matches it in RMS and
  bands to 0.0 dB, but its null is only −49 dB. Two rigd renders of clean differ by −51 dB too, so
  something in the clean preset varies from run to run.
- Live (D83, quantum 512, nobody playing): the cycle's critical path is 0.20 mean and 0.22 max. Qtractor's
  full rig reads 0.46–0.48 mean and 0.53–0.58 max. Each instance costs the same as under Carla, but only
  since TONE3000 is activated with the real cycle: activated at an 8192-frame maximum, it cost about
  twice as much.

- D84, the whole chain: the DI through live Qtractor and through rigd matches in RMS within 0.15 dB
  and in three bands within 0.3 dB (`experiments/d84/parity.py`). The live capture's resampling
  wanders a few samples, so it can't null; rigd live against its own render sits at the same floor.

- D85, as the rig: `experiments/d85/e2e.py`, 51 checks, all passing.
  - Up in 3 s through `qtractor_rig.py`.
  - Every DAW switch and insert reaches it, and state.json follows.
  - A take by MMC holds three files of one length, with no frames lost and no dropouts. Its DI is the
    DI played, bit for bit, and its Rig Print sits at the same lag against an offline render. The Rig
    Print's left channel nulls against the render to −50 dB; TONE3000 varies its right from run to run.
  - The FCB router reaches it.
  - GuitarMood's engine starts it, joins it (adopting its switches) and stops it.

## Not yet
- A played guitar. The owner's own session with rigd chosen is the test that can make it the default.
- The LSP plugins' saved UI state (`configs`) isn't restored: rigd sets their ports only.
- Qtractor's "Backing" track (a song dropped on it in the GUI) has no counterpart.
