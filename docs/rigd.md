# rigd: the rig's audio host

`rigd` runs each of the three TONE3000 instances as an audio client of its own, so PipeWire runs them on separate cores in the
same cycle (D82). It loads `~/.clap/TONE3000.clap` natively and the LV2 plugins through lilv. `guitarmood rig up` makes its config from `rigs/`
(`blood/pedal/session.blood`, `export.blood`): the state blobs, the plugins' port values and their MIDI bindings.

```
guitar → rigd-front   gate, guitar match, whammy (once, as the Heavy track's front end)
       → rigd-heavy   wah, vibe → TONE3000 → 11 tails → octaver, chorus, solo echo
         rigd-clean   TONE3000 → its tail → clean chorus                          } in parallel
         rigd-harmony 3 × fat1 → TONE3000
       → rigd-bus     (effects section, if configured) compressor, volume (EXP B), x42 dpl limiter → outputs
```

- MIDI comes in on the ALSA sequencer port `rigd:FCB`, where the router connects and GuitarMood and `guitarmood rig send` send.
- MMC records a take: three float WAVs in `~/Music/fcb-rig/`, `rig-Rig_Print-N.wav` (the bus, stereo), `rig-DI-N.wav` (the guitar, mono) and
  `rig-Record_Print-N.wav` (Practice's player, stereo, into `rigd-bus:print_l/r`). They're sample-aligned.
- `~/Music/fcb-rig/rigd/state.json` says which plugins and inserts are on, and whether it's recording. GuitarMood reads it when it joins a running rigd.
- `~/Music/fcb-rig/rigd/ears.sock` (named in state.json as `ears`): GuitarMood's live judge and tuner hear the guitar here, from the samples
  rigd-front already has (D112). The onset detector and the tuner's estimator are `blood/dsp`'s, the same ones the judge scores with. The tap writes
  a lock-free ring only while someone listens, and the detection runs on an idle-class thread, so it never takes a core from the audio threads.

## Starting and stopping it
rigd is the only host. GuitarMood starts it when it opens and stops it when it closes; `guitarmood rig up` and `down` do the same by hand. `up` writes the
config, builds `blood/out/rigd` if the source moved on, and starts the `rigd` user unit (`journalctl --user -u rigd`).

**When it dies**, systemd starts it again after a second, three times in five minutes at most. GuitarMood starts a router that ended again itself. The board says so in red,
and what to do when it can't stay up: close GuitarMood, run `blood/update`, open it again (D154). Nothing from a failed run stops the next start: opening
GuitarMood again always tries afresh. A rigd that doesn't build leaves the last one playing.

A stop that isn't done after 3 s says in the log where it stood and ends by itself (D151), so systemd's 8 s are only the outer limit.

By hand:
```
(cd blood && ~/.local/opt/blood-0.0.23/blood build rigd.main --release -o out/rigd)
blood/out/rigd run ~/Music/fcb-rig/rigd/config.json [--silent] [-v]
guitarmood rigsim "Maiden Heavy"       # a preset's level and bands, offline
blood/check-all rigd host rigfx dsp ear
```
Run it with `PIPEWIRE_QUANTUM=512/48000` like the rig, and only when no other rigd runs, because both take the guitar input. `RIG_QUANTUM=256` at `up` tries
another quantum. `--silent` leaves the outputs unlinked, for a bench with nobody playing.

The guitar comes from the Scarlett's raw capture channel (`Scarlett 2i2 3rd Gen 0:capture_AUX1`),
not the "Input 2" source PipeWire shows: that source is a UCM split, a loopback one quantum behind
the raw port (D97). The config's `guitar_ports` has both, raw first, found by
their PipeWire properties. rigd links the first that links, and only
that one, and says which in its journal (`rigd: guitar from …`). `RIG_GUITAR=split` at `up` keeps
the split.

## The effects section (`fx`)
Everything with a tail, a tempo or a stereo image, once, after the amps (`blood/rigfx/`, docs/board-redesign.md, D120).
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

The config's `fx` comes from the `"fx"` object of each `rigs/*.json` that has one. In a preset, `reverb.ir` is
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

A type or mode brings its own defaults for what the preset doesn't say (`blood/rigfx/`, `character`): tape is darker, wobbles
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

## Cores
On a processor with fast and slow cores each big amp has a fast core of its own, the front and the bus go with the clean amp, and the harmony has the slow ones (`blood/rigd/cores.blood`, D156). An amp may leave its core for a slow one and is sent back between two cycles. Don't keep
it there for good and don't use core scheduling: an amp that waits for one of TONE3000's locks then stands still for up to half a second. While it plays, rigd holds `/dev/cpu_dma_latency` so cores wake fast; that needs the group `realtime`.
`blood/rigd/check/worst.sh` measures the worst cycle.

## Layout
- `blood/rigd/`: the JACK clients (`rigd-front`, one per instance, `rigd-bus`), the sequencer port, the state file, the ears' socket, the metronome, and
  `rigd play`, which plays one preset offline for `guitarmood rigsim`.
- `blood/host/`: the config, and the rig's logic: what the inserts' MIDI does, which instance hears the guitar, gain ramps over one block, the tails.
- `blood/host/plugin/`: the CLAP and LV2 hosts, with the MIDI controller rules the presets were made for (Qtractor's).
- `blood/rigfx/`: the effects section. `blood/dsp/`: the downshift, the onset detector and the tuner's estimator. `blood/ear/`: the live judge.
- `blood/audio/`: libjack and PipeWire, the lock-free rings and the recorder.

`~/Music/fcb-rig/downshift` (or `RIG_DOWNSHIFT`) with the word `rigd` plays a retune below 0 in rigd, and TONE3000's own shifter stays off (D122).

## Checked
- The Rust rigd was measured against Qtractor (D83 to D85), and Blood's gave its samples bit for bit (D129, D130, D135, D151).
- Three amps at 512 kept time on an audio server of their own (D146, D147).

## Not yet
- The LSP plugins' saved UI state (`configs`) isn't restored: rigd sets their ports only.
