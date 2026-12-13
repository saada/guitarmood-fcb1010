# rigd: a prototype audio host for the rig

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

It covers the whole audio path, and every client listens to the FCB router. It is a bench, not yet
the rig: GuitarMood, recording/MMC and the per-song helper still need Qtractor.

```
uv run rig-host/export.py                 # ~/Music/fcb-rig/rigd/{config.json, heavy,clean,harmony.t3kb}
cd rig-host && cargo build --release
target/release/rigd run ~/Music/fcb-rig/rigd/config.json [--silent] [-v]
target/release/rigd render ~/Music/fcb-rig/rigd/config.json heavy di.wav out.wav [B0:76:00 ...]  # MIDI first
cargo test
```

Run it with `PIPEWIRE_QUANTUM=512/48000` like the rig, and only when Qtractor is down, because both
take the guitar input. `--silent` leaves the outputs unlinked, for a bench with nobody playing.

## Layout
- `src/clap.rs`: a minimal CLAP host. It covers state, the params, latency, audio and note port
  queries, thread checks, log and tail extensions, and MIDI events into `process`.
- `src/lv2.rs`: the session's LV2 plugins (livi/lilv) with Qtractor's MIDI controller rules, unit
  tested: latch or toggle, hook (soft takeover), the log curve, 14-bit CC pairs, pitch bend, and a
  re-activation when a plugin is switched back on.
- `src/rig.rs`: the rig's logic, unit tested.
  - What the inserts' MIDI does, and which instance hears the guitar (`input_open`).
  - Gain ramps over one block.
  - The tails: a uniform 512-frame FFT convolution, so each cycle does the same work.
- `src/main.rs`: the JACK clients (`rigd-front`, one per instance, `rigd-bus`) and the offline `render`.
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

## Not yet
- Recording/MMC, the per-song helper's CCs, GuitarMood, a systemd unit.
- The LSP plugins' saved UI state (`configs`) isn't restored: rigd sets their ports only.
