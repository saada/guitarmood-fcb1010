# rigd: a prototype audio host for the rig

Qtractor runs the three TONE3000 instances one after another in one realtime thread (experiments D25).
`rigd` makes each instance its own audio client, so PipeWire runs them on separate cores in the
same cycle (D82). It loads `~/.clap/TONE3000.clap` natively, with the same state blobs Qtractor's
session carries, and adds a bus client for the volume pedal and the −1 dBFS limiter.

Milestone 1 covers only the audio path: the three instances, their DAW reverb tails, scene
selection, the tuner mute, the harmony toggle, the EXP volume and the limiter. It also receives MIDI
from the FCB router. It is a bench, not the rig: GuitarMood, recording and the rest of the chain
(below) still need Qtractor.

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
- `src/rig.rs`: the rig's logic, unit tested.
  - What each MIDI message does, and which instance hears the guitar (`input_open`).
  - The EXP volume (14-bit, toe = unity).
  - Gain ramps over one block.
  - The tails: a uniform 512-frame FFT convolution, so each cycle does the same work.
  - The limiter: rigsim's, streamed.
- `src/main.rs`: the JACK clients (one per instance, plus `rigd-bus`) and the offline `render`.
- `export.py`: the config from the rig's own sources (`qtractor_rig`, `fcb_router`).

## Checked
- Offline (`render`): heavy and harmony null against rigsim at −126 dB. Clean matches it in RMS and
  bands to 0.0 dB, but its null is only −49 dB. Two rigd renders of clean differ by −51 dB too, so
  something in the clean preset varies from run to run.
- Live (D83, quantum 512, nobody playing): the cycle's critical path is 0.20 mean and 0.22 max. Qtractor's
  full rig reads 0.46–0.48 mean and 0.53–0.58 max. Each instance costs the same as under Carla, but only
  since TONE3000 is activated with the real cycle: activated at an 8192-frame maximum, it cost about
  twice as much.

## Not yet
- The rest of the chain:
  - Heavy: the gate, guitar-match EQ, whammy, wah, vibe, octaver, chorus and solo echo.
  - Clean: its chorus.
  - Harmony: its pitch stages.
  - The bus compressor.
- Recording/MMC, GuitarMood, a systemd unit.
