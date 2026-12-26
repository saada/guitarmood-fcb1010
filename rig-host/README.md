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
       → rigd-bus     compressor, volume (EXP B), x42 dpl limiter → outputs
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
```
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

Run it with `PIPEWIRE_QUANTUM=512/48000` like the rig, and only when Qtractor is down, because both
take the guitar input. The rig's quantum is a per-host setting (`qtractor_rig.QUANTUMS`; rigd 512 until
256 runs clean while recording on a quiet laptop, D97), and `RIG_QUANTUM=256` at `up` tries it. `--silent` leaves the outputs unlinked, for a bench with nobody playing.

The guitar comes from the Scarlett's raw capture channel (`Scarlett 2i2 3rd Gen 0:capture_AUX1`),
not the "Input 2" source PipeWire shows: that source is a UCM split, a loopback one quantum behind
the raw port (D97). `export.py` writes both into the config's `guitar_ports`, raw first, found by
their PipeWire properties (`qtractor_rig.guitar_ports`). rigd links the first that links, and only
that one, and says which in its journal (`rigd: guitar from …`). `RIG_GUITAR=split` at `up` keeps
the split.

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
