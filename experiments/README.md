# Experiments log

Everything we measured while building the TONE3000 rig, written up as
question → hypothesis → method → result → conclusion. Raw data sits next to this file.

**Test bench:** ThinkPad X1 Yoga Gen 8 (i7-1365U, 12 threads, performance power
profile, on AC), Omarchy/Arch, PipeWire 1.6 with pipewire-jack, Focusrite Scarlett
2i2 3rd Gen (guitar on Input 2), FCB1010 over a USB-MIDI cable. TONE3000 v0.0.9
standalone, JACK, 48 kHz.

**Metrics** come from `pw-top` sampled once per second on the TONE3000 node:
- **B/Q** — busy time ÷ quantum period, i.e. the share of each audio cycle spent processing.
- **ERR** — xruns: cycles where the node missed its deadline. Each one is an audible click or dropout.

Program changes and CCs were injected with `aseqsend` into TONE3000's ALSA
sequencer port, so every run is repeatable without touching the pedal.

---

## L1 — Buffer size and oversampling (v1 single-rig presets)

*Data:* `latency-xruns.csv`, phase A (runs 1–9).

- **Question:** how small a buffer and how much oversampling can this laptop run cleanly?
- **Hypothesis:** at ~11% DSP load there's headroom for a 64-sample buffer and 4×/8× oversampling.
- **Method:** heaviest v1 preset (Slipknot: 3 A2-Full NAM blocks). Sweep oversampling (off/2×/4×/8×) at 128 samples, and buffer size (64/128) at off/2×. 15–60 s per run.
- **Result:**

| Buffer | OS | B/Q max | Xruns/min |
|---|---|---|---|
| 128 | 2× | 0.30 | **0** |
| 128 | 4× | 0.20 | 6 |
| 128 | 8× | 0.30 | 12 |
| 64 | 2× | 0.19 | 24 |
| 64 | off | 0.30 | 4 |

- **Conclusion:** *hypothesis rejected.* Xruns don't follow average load: 4× oversampling ran at *lower* average B/Q than 2× and still dropped out. What matters is bursty per-cycle work and scheduling jitter, not the mean. v1 ran at 128 / 2×.

## L2 — Why the researched v2 rigs started crackling

*Data:* `latency-xruns.csv`, phase B (runs 10–30).

The v2 presets added dual stereo rigs, generated echo IRs of 3–5 s and reverb IRs of 2–5 s. The user heard clipping and cutting. We changed one variable at a time:

| Variable changed (128 samples) | Xruns/min (PC 0 / 12 / 10) | Verdict |
|---|---|---|
| v2 presets, 2×, multi-core, nice 5 | 8 / 6–14 / 6 | regression |
| launched at nice 0 (systemd) | 14 / 32 / 32 | not the cause |
| multi-core **off** | 104 / 284 / 352 | multi-core is essential |
| oversampling off | 16 / 16 / 18 | helps a little |
| long IRs removed (diagnostic build) | 6 / 6 / 8 | IRs add load, not the root cause |
| output 0 dB, gate −60 dB, echo tails trimmed | 40 / 40 / 42 | no DSP effect (these fixed *audible* clipping and cutting) |

- **Conclusion:** at 128 samples the graph now misses deadlines even with light chains. B/Q max stays ≤ 0.66, so this is scheduling headroom rather than CPU. Two contributing factors: the session doesn't have the `realtime` group yet (log out/in), and another app was streaming 44.1 kHz audio into the 48 kHz graph, which has to be resampled.

## L3 — Buffer sweep for the v2 rigs

*Data:* `latency-xruns.csv`, phase C (runs 31–39).

| Buffer | OS | Xruns/min (worst preset) |
|---|---|---|
| 192 (4.0 ms) | off | 26 |
| **256 (5.3 ms)** | **off** | **0** (60 s on the two heaviest dual rigs) |
| 256 | 2× | 2 |

- **Conclusion:** **256 samples, oversampling off**, multi-core on: zero xruns, with 11–29% peak DSP load. 192 is worse than 256 even though it's smaller than 256 and bigger than 128. Non-power-of-two quanta don't line up with the USB transfer size.

## L4 — Output level and gate (audible clipping and cutting)

- **Observation:** the user reported "clipping / cutting" after setting output to +24 dB and the gate to −35 dB in every preset.
- **Analysis:** TONE3000 normalizes each capture to roughly −18 dB loudness, so +24 dB puts peaks well above 0 dBFS and the interface hard-clips. A −35 dB gate threshold closes on note decays and quiet passages.
- **Fix:** gate −60 dB (hiss only); output reset, then re-balanced in L5.

## L5 — Balancing the guitar against Spotify

*Data:* `levels.csv`.

- **Goal:** guitar level with the music, or slightly above, for playing along.
- **Method:** capture TONE3000's output and the Spotify stream at the same time (separate `pw-record` nodes linked by port id) while the user plays. Compare active RMS (400 ms windows) and peaks.
- **Result:** at 0 dB the guitar sat ~15 dB under the music (−30.6 vs −16.0 dBFS RMS). Putting all 15 dB on the guitar would leave < 2 dB of headroom, so it's split: **guitar +14 dB** (all presets) and **Spotify stream −3 dB**.
- **After:** guitar −18.3 dBFS RMS, peaks −7 dBFS; the music's loud passages sit around −19 dBFS. The guitar is about 1 dB on top with 7 dB of headroom.

## L6 — Gain staging from the top (the hidden −24 dB)

- **Symptom:** after L5 everything still felt quiet, and the monitors had to sit at 50%.
- **Audit, top down:**
  - *Hardware:* Scarlett Monitor knob at 50%.
  - *Linux:* the PipeWire Scarlett sink was at **40%**. That's a cubic scale, so 0.064 linear, i.e. **−24 dB** of software attenuation on *everything*, TONE3000 included.
  - *Interface:* Input 2 Inst ✓, Direct Monitor off ✓, but **Air on** (an analog presence boost before NAM).
  - *Apps:* Spotify's stream was still at −3 dB from L5. The Spotify backend hardcodes librespot's player config, so there's no loudness normalization to turn on.
- **Fix:** turn the knob fully down first (+24 dB is coming), then sink → 100%, Air off. Apps stay at 100%. The hardware knob is the only volume control. `tone3000.py configure` now enforces the Linux side.
- **Measurement** (`levels.csv`, step 3): guitar −16.3 dBFS RMS / −5.4 peak vs a YouTube video (normalized ~−14 LUFS) at −18.9 RMS / −14.3 loudest. With unity staging, TONE3000's +14 dB output already puts the guitar **~2.5 dB over the music with 5 dB of headroom**. The L5 "fix" had been compensating for the sink.

## L7 — Leveling 15 presets (and two measurement traps)

*Data:* `preset-loudness.csv`.

- **Symptom:** "Slipknot way louder than Nirvana." Toggling pedals also jumped the volume.
- **Trap 1: replaying a DI.** I recorded a 15 s reference DI from Input 2 and injected it into `TONE3000:in_1` with `pw-play`, recording each preset's output. All 15 presets measured **−12.7 LUFS ±0.1**, and a 41 dB swing of the output level moved the reading only 12 dB. *Conclusion:* injecting into the JACK input doesn't exercise the chain the way the live device input does, so the method was abandoned. Measure live instead.
- **Method (live):** the user plays one steady riff while a script steps PC 0–14, recording 5–10 s of TONE3000's output per preset. Metric: BS.1770 K-weighted, gated integrated loudness (LUFS), per preset and per output channel, plus sample peaks.
- **Result, untrimmed:** a **39 dB spread**, from Oasis +0.9 LUFS to Acoustic −38.6 LUFS. 10/15 presets peaked above 0 dBFS (up to +10 dBFS, clipping the DAC). Some dual rigs had 15–18 dB between sides (Slipknot, Tornado). Some captures have no loudness metadata, so TONE3000 can't normalize them.
- **Fix:** a per-chain `out_db` trim on the **last NAM block** of each chain, since only linear IRs follow it. Target −14 LUFS (≈ normalized music), lowered where a preset's crest factor would push peaks over −1 dBFS: cleans go to −15.5 to −19. Dual rigs: each side at target −3 dB, so the hard-panned sides sum to target.
- **Trap 2: random channel order.** The first trims made four dual rigs *worse*. The recorder's FL/FR ports came up in random id order, so left and right were swapped in some takes. Fixed by wiring by name (`TONE3000:out_1 → input_FL`), then re-measuring and correcting.
- **Result, trimmed:** distorted presets land within ±1 dB of −14 LUFS with balanced sides and peaks ≤ −2.5 dBFS. Cleans sit a few dB lower by design.

## B1 — BIAS FX 2 under Wine: latency never felt right

- **Observation:** BIAS FX 2 (Windows build under Wine 11 staging) *reported* ~10 ms in its own UI, but playing through it felt noticeably laggy.
- **What we tried:** PipeWire quantum 1024 → 128 via `PIPEWIRE_QUANTUM`; a WineASIO build (Wine 11 has no `wine64`, so it had to be registered by hand) at a fixed 128-sample buffer; BIAS's "Low" latency mode; realtime-privileges.
- **Result:** still not tight enough to play comfortably. The app's number only covers its own buffer, not Wine's audio layers (WASAPI/ASIO shim → PulseAudio/JACK bridge → PipeWire) stacked on top.
- **Conclusion:** the native Linux TONE3000 plugin at 256 samples feels better than BIAS FX under Wine at a nominal 128. We moved the rig to TONE3000.

---

## I1 — IRs that aren't 48 kHz load as silence

*Data:* `ir-loading.csv` (E1).

- **Observation:** the Lexicon 480L plate (44.1 kHz) logged `IR prepared: 1 ch, 0.00 s`.
- **Test:** resample it to 48 kHz and reload. It then logged `IR prepared: 3.13 s`.
- **Conclusion:** TONE3000 v0.0.9 silently drops IRs that aren't 48 kHz. The builder now resamples every IR to 48 kHz.

## I2 — IRs with an odd-length data chunk load as silence

*Data:* `ir-loading.csv` (E2).

- **Observation:** even after resampling, 9 of 53 IR instances across 5 presets still logged `0.00 s`.
- **Hypothesis:** RIFF word alignment. 24-bit mono with an odd frame count gives an odd-length `data` chunk, and the plugin's "repair missing pad byte" path isn't enough.
- **Test:** tabulate data-chunk parity for all 53 instances. All 9 failures were odd, and all 44 successes were even. That includes a catalog IR used as-is (6 KB Mesa 4x12 IR, 2271-byte data chunk).
- **Fix:** always write an even frame count, and re-encode any catalog IR with an odd chunk.
- **Result:** 15/15 presets, 53/53 IRs load, 0 silent.

## M1 — How TONE3000 handles MIDI toggles (disassembly)

- **Question:** the stock FCB1010 sends CC value 127 on *every* press. Will TONE3000 toggle, or just latch on?
- **Method:** disassembled `MidiMapper::applyEvent` in the TONE3000 binary.
- **Result:** for toggle targets, any value ≥ 64 flips the state and values ≤ 63 are ignored, so repeated 127s toggle. Continuous targets map `value / 127` straight onto the parameter.
- **Verified live:** CC 23 flipped the Slipknot TS808 block off, and the release (0) was ignored.

## M2 — One CC, two targets

- **Question:** can one footswitch toggle the echo on both sides of a dual rig (`block5Power` + `rightBlock3Power`)?
- **Method:** mapped CC 24 to two targets (gate + spread), sent one CC 24, and read back the saved state.
- **Result:** both flipped, and the app kept both mappings when it saved.
- **Conclusion:** SW10 drives the left and right echoes together.

## M3 — Program Change → preset order

- **Method:** sent PC 0–14 and read `Loaded preset:` from the log.
- **Result:** 15/15 correct. PC N = the Nth entry of `Presets/order.json`.

---

# The DAW rig (Qtractor)

Levelling presets by hand (L7) kept fighting the same thing: nothing sat after the
amp to catch peaks and even out loudness. So the rig moved into a DAW, with a real
compressor and limiter after TONE3000, real wah/octaver pedals, and recording.
`qtractor_rig.py` generates the whole session. Nothing is clicked.

**Bench:** same laptop and interface. Qtractor 1.6.4 on pipewire-jack at quantum 256 / 48 kHz,
running the TONE3000 **CLAP** plugin. Test input is the dry DI loop `di-ref.wav`, played
into the rig's insert with `pw-play`; the Scarlett is unplugged from the insert for the run.
Program changes and CCs go into Qtractor's `FCB` ALSA port with `aseqsend`. Output is
recorded from bus `Rig` and measured as BS.1770 integrated loudness. Unlike the old
DI replay into the standalone (L7), this goes through the same plugin instance as the
live guitar. PC switching was verified by reading `activePresetName` back from the
saved plugin state.

## D0 — Picking a DAW that a script can drive

- **Requirement:** light, Linux-native, no Wine, free, and fully scriptable, so the user never clicks.
- **Maolan 0.3.0 (AppImage):** it has an OSC API that covers tracks, plugins and routing, and the chain built fine over OSC. It was rejected because:
  - its GUI panicked twice in `f32::clamp` (min > max) when the window was small;
  - on JACK, `track add` always fails ("Engine needs to open audio device"), because it only checks the non-JACK driver. That's still the case in engine HEAD;
  - it has no OSC command to save a session;
  - MIDI learn can't target plugin parameters.
- **Qtractor 1.6.4:** sessions are plain XML, so the generator writes the entire rig:
  - buses and exact JACK connections;
  - a MIDI track holding the plugin chain;
  - per-plugin CC bindings;
  - the TONE3000 state blob (a qCompress'd T3KB).

  Transport and recording run over MMC. Save/quit is `SIGUSR1` then `SIGTERM`.
- **Two constraints found in Qtractor's source:**
  - Plugins only receive MIDI on MIDI tracks and buses. So the guitar comes in through an Audio Insert on a MIDI track.
  - Only CLAP gets raw Program Change; the VST3 path drops it.

## D1 — Does a compressor + limiter tame preset loudness?

*Data:* `daw-dynamics.csv` (pedal_state = as loaded).

- **Hypothesis:** LSP Compressor (−18 dB threshold, 3:1, 10/120 ms, +3 dB makeup) plus the x42 true-peak limiter at −1 dBTP shrink the loudness spread across presets and remove overs.
- **Method:** full 15-preset DI sweep, once with both plugins deactivated and once with both active. Otherwise the session is identical.
- **Result:**

| | Dynamics off | Dynamics on |
|---|---|---|
| Spread, all 15 presets | 9.2 dB (−18.0 … −8.8 LUFS) | 4.6 dB (−15.5 … −10.9) |
| Spread, 10 distorted presets | 3.0 dB | 1.5 dB |
| Worst peak | **+3.0 dBFS** (Acoustic, Petrucci Clean) | −1.0 dBFS |

- **Conclusion:** yes. Two presets were clipping the output outright; now nothing passes −1 dBFS, and the distorted presets sit within a 1.5 dB window. The cleans stay lower on purpose (Purple Rain −15.5).

## D2 — Pedal on/off jumps

*Data:* `daw-dynamics.csv` (pedal_state = drive toggled; SW9 / CC 23 sent after each PC).

| | Dynamics off | Dynamics on |
|---|---|---|
| Mean jump when drive is toggled | 1.47 dB | 1.13 dB |
| Largest jump | 5.9 dB (Acoustic) | 3.7 dB (Nirvana DS-1 off) |
| Worst peak with drive toggled | +3.9 dBFS | −1.0 dBFS |

- **Conclusion:** the compressor shaves the jumps. What's left is mostly musical: Purple Rain's solo drive (+3.3 dB) and dropping Nirvana's DS-1 (−3.7 dB).

## D3 — Load and xruns with every pedal on

- **Method:** wah and octaver switched on over CC 20/21 on top of Nirvana (PC 8), 12 s of DI, `pw-top` sampled 30×.
- **Result:** Qtractor used B/Q 0.19–0.30, about 1.0–1.6 ms of the 5.3 ms cycle. ERR stayed at 1 throughout; that one xrun predates the test (probably startup), and none were added.
- **Octaver check:** with the octaver on, the 40–120 Hz band rose +2.9 dB relative to 120–1000 Hz (−10.0 → −7.1 dB) at the same LUFS, so the octave-down voice is there.

## D4 — Recording by script

- **Method:** `qtractor_rig.py record` (MMC record + play), 6 s of DI, then `qtractor_rig.py stop`.
- **Result:** `rig-Rig_Print-1.wav` (stereo, processed, peak −1.0 dBFS) and `rig-DI-1.wav` (mono dry DI, peak −1.4 dBFS), both 320,512 frames and sample-aligned.
- **Controls:** SW6 → wah on, SW7 → octaver on, EXP A 32/127 → wah position 0.252. All read back from the saved session.

## D5 — What a Program Change costs mid-song

- **Question:** can scenes within a song (rhythm → solo → clean) just be separate presets?
- **Method:** the DI loop plays continuously; `aseqsend` fires a PC every 2 s. Bus `Rig` is recorded and the 10 ms RMS envelope around each switch is inspected. `pc_gap.py`, 4 switches per pair.
- **Result:**

| Switch | Time > 20 dB below the running level | Floor |
|---|---|---|
| Iron Maiden (dual rig) ↔ My Clean | 130–160 ms | digital silence (−140 dB) |
| Iron Maiden ↔ Slipknot | 60–170 ms | digital silence |
| Re-sending the PC already loaded | ≤ 10 ms | −37 … −48 dB, the DI's own dynamics |

- **Conclusion:** a PC mutes the plugin while it rebuilds the chain, for longer on heavier rigs. That's fine between songs, but mid-song it swallows the first chord. Re-sending the current PC doesn't reload, so scene switches can carry the song's PC harmlessly.

## D6 — Instant scenes: two TONE3000s and absolute CCs

- **Design:**
  - Qtractor runs a *heavy* TONE3000 (MIDI ch 1) and a *clean* one (ch 2).
  - A **Selector** Audio Insert sits at the top of the heavy chain. CC 81 activates it (latch at 64).
    - Bypassed, it passes the guitar on to the heavy chain.
    - Active, it sends the guitar to the clean rig's insert and mutes the heavy one.

    That is one parameter, so the choice is exclusive by construction.
  - CC 80 does two jobs:
    - the heavy TONE3000 reads it through its own MIDI map as `inputLevel` = value/127;
    - Qtractor switches a lead delay on above 63 (later the Solo block, D8).
  - Every FCB scene switch sends absolute values: both PCs plus CC 80 and CC 81. So a scene always lands in the same state, whatever came before.
- **Constraint found:** Qtractor allows one observer per (type, channel, CC). And a PC reaches controllers as a trigger with value 127 (key = program number), so a PC can only switch a parameter one way. Hence the Selector trick instead of binding CC 81 to two parameters.
- **Checks** (stand-ins: heavy = Iron Maiden, clean = My Clean):
  - Selector send with CC 81 = 0: −180 dBFS, so the clean rig hears nothing. With 127: −21.6 dBFS, the DI level.
  - CC 80 = 72 set heavy `inputLevel` to 0.567 and turned the lead delay on; the clean instance was untouched. Both read back from the saved session.
  - Scene walk rhythm → solo → clean → rhythm → crunch → clean: sound throughout. The minimum 10 ms level within 300 ms of each switch was −17 … −29 dB, against −16 … −19 dB for the same DI with no switch. No PC-style hole anywhere.

## D7 — Cost of the second instance

- `pw-top` during the scene walk: Qtractor B/Q 0.43–0.58 with both instances loaded (Iron Maiden dual rig + My Clean), against 0.19–0.30 with one. Zero xruns at quantum 256.
- The clean rig's input goes through a JACK self-connection (Selector send → Clean In). That should add one period (5.3 ms) on the clean and acoustic scenes only; this is expected from how JACK handles feedback connections, not measured.

# The Maiden banks

Seven research agents, one per album era (1982, 1983, 1984, 1986, 1988, 1992, 2000s), each
wrote a heavy, a clean and an acoustic preset from sourced gear and TONE3000 captures (rigs
15–35, with sources in each file). Everything below was measured on the DI loop through the DAW rig,
using the exact messages the FCB sends. *Data:* `maiden-levels.csv`.

## D8 — Two traps in scene switching

- **A Program Change wipes CC 80.**
  - Method: send the loaded preset's PC and CC 80 = 72 in one burst, then read the heavy `inputLevel` back from the saved session.
  - Result: 0.496, the preset's value. CC 80 on its own gives 0.567, and it also works when sent 100 ms after the PC.
  - Cause: TONE3000 re-applies a preset's parameters asynchronously after a PC, even for the preset already loaded.
  - Fix: SOLO and CRUNCH send only CCs. RHYTHM, CLEAN and ACOUSTIC send PCs, but at CC 80 = 63, which is exactly the preset's own drive, so the race can't change anything. `verify()` in rig.py, run by `rig.py syx` and `send`, enforces this.
- **Pushing a cranked amp's input barely raises the level.**
  - With dynamics bypassed, SOLO's input push (0.496 → 0.567, about +3.4 dB if the parameter spans ±24 dB like the block gains) gave only +0.4 … +1.1 LUFS.
  - Raising the Guitarix delay's GAIN from 0 to 120 moved the level by ≤ 0.2 dB, because it only scales the echoes.
  - Fix: the **Solo** block, an LSP Slap-back Delay with dry amount +2 dB and one 380 ms tap (feedback 0.3, 250 Hz – 4.5 kHz, −10 dB). It is switched on above CC 80 = 63 and is unity when bypassed.
  - Result: solo now sits +2.9 … +3.1 dB above rhythm before dynamics, and +1.4 … +2.1 dB after them.

## D9 — Leveling 21 presets and balancing the two guitarists

- **As delivered** (dynamics bypassed, where trims are linear):
  - Heavy rhythm ranged −9.1 … −13.7 LUFS.
  - Acoustic ranged from −15.5 up to **+10.9 LUFS with +25.9 dBFS peaks**.
  - Measured per side from the second pass onwards, the Murray | Smith sides differed by up to **13.1 dB** (83 Heavy: −9.3 / −22.4) and 11.3 dB (86 Heavy). With dynamics on, the limiter had hidden all of this.
- **Gain-staging audit:**
  - Two presets drove the Boss AC-3 capture far hotter than the validated Acoustic preset (PC 13) does: 92 Acoustic by +20 dB from a compressor, 86 Acoustic by +9 dB on the input. Both were set back to unity.
  - The trim script now skips partial-mix blocks, where a gain change only scales the wet part.
- **Trims:**
  - Each chain gets its trim on the last level-setting block before the echo and ambience, so the reverbs follow.
  - Each chain is shifted to the average of the two sides, balancing them.
  - Two linear passes toward heavy −14 and clean/acoustic −15.5 LUFS, dynamics bypassed.
- **Result:**

| | Before | After (no dynamics) | Final (with dynamics) |
|---|---|---|---|
| Heavy rhythm | −9.1 … −13.7 | −13.9 … −14.1 | −11.5 … −12.5 |
| Clean | −12.6 … −15.9 | −15.3 … −15.6 | −12.8 … −13.7 |
| Acoustic | −15.5 … +10.9 | −15.4 … −15.5 | −13.2 … −14.0 |
| L/R side mismatch, heavy | up to 13.1 dB | ≤ 0.1 dB | ≤ 0.1 dB |
| Solo over rhythm | +0.4 … +1.1 dB | +2.9 … +3.1 dB | +1.4 … +2.1 dB |
| Crunch under rhythm | | | 0.1 … 1.1 dB |

## D10 — Xruns: scenes vs. song changes

- **Method:** one continuous 3-minute DI stream, so no audio nodes are added or wired during the run. Count Qtractor's ERR from `pw-top`.
  - Phase A: 30 scene switches in 60 s, with PCs exactly as the FCB sends them.
  - Phase B: 10 bank changes in 60 s, each loading two presets.
- **Result:** A, 0 xruns. B, 1 xrun, so about 1 in 20 preset loads glitches, and only at a song change. The DSP median was 38 % of the cycle, with a peak of 87 %, reached during preset loads.
- **Correction (D11):** this run's loop was a headerless `.raw` file. `pw-play` can't read those, so the rig was processing silence. Re-measured with real audio, the two-instance rig at steady state gave B/Q 0.32 median and 0 xruns in 30 s. D11 has the scene and bank numbers for the final rig.
- **Side note:** an earlier sweep counted 9 xruns because its recorder and player joined the audio graph for every reading. Graph churn causes xruns too, so measure with persistent nodes.

## D11 — Twin-guitar harmony, and what it cost

The Maiden signature is two guitars a third apart. HARMONY (SW7 in the scene banks) adds the
second guitarist live: a diatonic third above whatever you play, in the song's key, through
his own amp.

- **Objective test:** a synthetic plucked melody runs up the scale an octave (E4 … E5 for E minor). The harmony voice is recorded on its own and pitch-tracked with YIN, 10 ms hops.
- **v1: Rubber Band +3.5 semitones, then x42 autotune snapping to the scale, all after the amp.** Right on 63.4 % of frames.
  - Isolated on a clean tone:
    - the autotune alone pulled every out-of-key note down onto G major;
    - Rubber Band alone shifted exactly +3.50;
    - together they gave 8/8 thirds, each within 0.02 semitones.
  - So the failure was pitch tracking on a distorted signal.
- **v2: harmonise the clean DI, then a third TONE3000** on its own track, loaded with the same era's rig. 8/8 notes, 100 % of frames, through the distorted Maiden 83 rig.
  - Cost, steady state with real audio: B/Q 0.53 median against 0.32 for two instances, and **80–85 xruns in 30 s**. Removing parts one at a time showed no single culprit; it was the sum:

| Parts running | Median | Max | Xruns / 30 s |
|---|---|---|---|
| heavy + clean (two instances) | 0.32 | 0.44 | 0 |
| + the input loop only | 0.33 | 0.50 | 0 |
| + Rubber Band and autotune only | 0.38 | 0.71 | 1 |
| + the third TONE3000 only | 0.45 | 0.68 | 0 |
| all of it | 0.52 | 0.70 | 85 |

- **v3: three autotune stages instead of Rubber Band.**
  - The autotune resolves a tie between two scale notes downward. So "shift +2 semitones, then snap" is always one scale step: a whole step that leaves the scale is pulled back to the half step.
  - Two steps plus a final snap make a diatonic third. The harmony TONE3000 loads a generated one-chain preset: the partner guitarist's amp and cab, without reverb IRs.
  - Result: **8/8 notes, 100 % of frames**. Steady state B/Q 0.48 median, 0.60 max, **0 xruns** in the first 30 s run.
- **Reverb tails:** with three instances, bank changes gave 71 xruns over 7 changes.
  - Without the long echo and reverb IRs: 0, and B/Q 0.40.
  - Capping every reverb tail at 2.0 s (`IR_TAIL_MAX_S`): **0 xruns over 7 bank changes**, 3 over 20 scene switches.
- **The real cause of the remaining randomness is scheduling.** Repeat steady runs gave 31, 4 and 12 xruns at a median of only 0.43–0.55, so the load itself isn't the limit.
  - No audio thread runs real-time: Qtractor's and PipeWire's data loops are `SCHED_OTHER`, `ulimit -r` = 0, and PipeWire logs "RTKit error: ServiceUnknown".
  - The user is in the `realtime` group (`realtime-privileges` is installed), but the group was added after this login, so no running process has it.
  - Fix: log out and back in, or install `rtkit`. Then re-measure.
- **Level:** the harmony voice is trimmed per era to 3 dB under the main pair, i.e. the same as one guitarist. Before trimming it measured −1.3 … −2.7 dB.

## D12 — Per-song settings from a helper

The FCB can send two CCs per switch, and both are taken. So `qtractor_rig.py helper`, a user
service started by `up`, watches the FCB. When a scene bank's heavy Program Change arrives, it
sends two values to Qtractor:
- the song's solo echo time, on CC 85, to the Solo block's `Delay 1 time`;
- its harmony scale, on CC 86 to 88, to the three autotune stages.

- **Settings** (the `song` block in rigs 15/18/…/33). The key and tempo of each era's signature harmony song were researched from Musicnotes official transcriptions and from note data extracted from Songsterr:

| Bank | Song | Scale | Solo echo |
|---|---|---|---|
| 03 | Hallowed Be Thy Name | E natural minor | 571 ms (105 BPM) |
| 04 | The Trooper | E natural minor | 375 ms (160) |
| 05 | Rime of the Ancient Mariner | E natural minor | 536 ms (112) |
| 06 | Wasted Years | E natural minor | 390 ms (154) |
| 07 | The Evil That Men Do | E natural minor | 375 ms (160) |
| 08 | Fear of the Dark | D Dorian | 750 ms (80, the intro melody) |
| 09 | Blood Brothers | E natural minor | 339 ms (177) |

- **Test:** a replayed FCB Program Change 30 set the Solo delay to 748 ms (one CC step is 7.9 ms) and all three autotune stages to scale 1 (C major, the note set of D Dorian). Both were read back from the saved session.

## D13 — A tuner on SW10, and muting in Qtractor

- **Tuner:** Chromatic (GTK4, Flathub `io.github.nate_xyz.Chromatic`).
  - On a CC 28 press the helper runs it with `PIPEWIRE_NODE` set to the guitar source. Its ALSA-on-PipeWire capture then hears only Input 2; by default it took Input 1. On the next press `flatpak kill` closes it; the sandboxed app outlives `flatpak run`.
  - A Hyprland rule makes it float, centred, 1100×760 and opaque. At the default tile (466×508) the gauge was clipped, and Omarchy's default opacity let the desktop show through.
  - Replay test, two presses: after the first, Tuner Mute = 1 and one window is open; after the second, Tuner Mute = 0 and no windows are left.
  - How it got there:
    - A hand-rolled Python tuner was dropped in favour of existing software.
    - x42 Tuna via `jalv` needed XWayland: x42 UIs embed as X11 and jalv's GtkPlug crashes under Wayland. Rejected: "ugly".
    - FMIT (Qt) had fixed layouts that tiling crushed; its note readout was cut off. Rejected.
    - TONE3000's own tuner is a click-only UI button (`setTunerEnabled` from its web UI, with no MIDI target), so no footswitch can reach it.
- **Muting while tuning:** four ways, tested with the DI loop, measuring bus `Rig`:

| Mute | Engaged | Released |
|---|---|---|
| Insert on bus `Rig`, toggle mode | −240 dBFS | **stays silent** |
| Insert at the head of the heavy track, toggle mode | −66.7 dBFS | **stays silent**, and the Guitar insert's input links are gone |
| `wpctl set-mute` on Qtractor's node | "does not support mute" (JACK node) | — |
| Insert at the head of the heavy track, latch mode (like the Selector), CC 29 = 127/0 from the helper | −42.5 dBFS within 0.5 s, reverb tails fading | −16.4 dBFS, input links intact |

- **Conclusion:** the helper turns each SW10 press into an absolute CC 29 value, and the mute copies the Selector exactly. It sits before the Selector and the harmony tap, so it silences all three rigs. Unplugging the guitar from the rig doesn't work either: Qtractor re-patches its saved insert connections within seconds.
- **Real-time audio:** `rtkit` gave PipeWire RR priority 20, but PipeWire's rtkit path also caps a real-time process at 200 ms of CPU. Qtractor, even with an empty session, was killed at 0.47 s every time.
  - Fix: `~/.config/pipewire/jack.conf` sets `rtkit.enabled` / `rtportal.enabled = false`. JACK clients then take real-time only from the `realtime` group's rlimits, with no cap, once that group is active in the login session.
  - TONE3000's multiCore stays on: steady xruns in 30 s were 56 with it off, 9 and 7 with it on.

## D14 — The tuner that listened to the mic, and the dropouts it caused

- **Symptom:** during a practice session the sound kept cutting up, and the tuner read the user's voice.
- **Measured:** Qtractor ERR went up about 250 in 12 s (6620 → 6870). Two Chromatic instances were running at about 96 % CPU combined, and both were recording from **Scarlett Input 1** (the mic), not Input 2 (the guitar).
- **Cause:**
  - Chromatic records through ALSA-on-PipeWire and takes the default source. `flatpak run --env=PIPEWIRE_NODE=…` didn't stick when the helper launched it.
  - A second instance had been left open by an earlier toggle.
- **Fix:**
  - The helper kills any running instance before opening one.
  - Once Chromatic's `ALSA plug-in [chromatic]:input_MONO` port appears, the helper replaces whatever is connected to it with the guitar source.
- **Result:** one window, fed only from Input 2, and closed cleanly by the second press. With the tuner closed, ERR went up by 1 in about 15 s at B/Q 0.43–0.58.
- **Still open:** Qtractor's audio thread runs `SCHED_OTHER` until the `realtime` group is active in the login session (see D13), which needs a re-login.

## D15 — TONE3000 v0.0.9 → v0.0.12: acoustic glitches and compatibility

- **Symptom:** acoustic presets hiccup, worse with delay on.
- **Cause:** Qtractor promises the CLAP a 2048-frame maximum block (`prepareToPlay … samplesPerBlock=2048`
  in TONE3000.log) while running 256-frame cycles. v0.0.9 prepared every IR convolver at that
  maximum, so each 256-frame callback ran a 2048-partition FFT per IR (upstream issue #146).
  v0.0.12 caps the convolver block at 256 (PR #223, `kIrConvolverMaxBlockSize`, ChainBlock.h).
- **Method:** DAW rig, dynamics bypassed, clean instance (PC ch 2, CC 81 = 127), continuous DI loop,
  Qtractor ERR from `pw-top -b` once a second; delay = CC 24 on ch 2 (slot 5 + R3).

| Preset | v0.0.9 delay on | v0.0.9 delay off | v0.0.12 delay on | v0.0.12 delay off |
|---|---|---|---|---|
| 13 Acoustic | 360/min | 64/min | 0 | 0 |
| 17 Maiden 82 Acoustic | 1401/min | 162/min | — | — |
| 20 Maiden 83 Acoustic | 0 | 0 | — | — |
| 23 Maiden 84 Acoustic | 62/min | 875/min | 5/min (1 in 12 s) | 0 |
| 26 Maiden 86 Acoustic | 4/min | 0 | — | — |
| 29 Maiden 88 Acoustic | 4/min | 80/min | — | — |
| 32 Maiden 92 Acoustic | 67/min | 381/min | — | — |
| 35 Maiden 2000s Acoustic | 2/min | 2611/min | 400/min right after the PC, **0** re-measured | 0 |

v0.0.9 runs were 30 s (B/Q up to 1.24), v0.0.12 runs 15 s. On v0.0.12 the only xruns left came in
the first seconds after a Program Change, while the new chain's convolvers were still loading; the
same preset settled read 0 with delay on and off. Generated echo IR lengths on these presets:
1.77–2.95 s (echo + reverb tail, `ir_lengths`), ambience 1.0–2.0 s.
- **Compatibility (v0.0.12):** all 43 presets loaded in PC order on the heavy instance (log
  `Loaded preset:` = expected name, 43/43, v0.0.9 sweep); the new builder's presets are identical
  to v0.0.9's in params and chains (only `id`, the `T3KH` header and the 0.0.11 gate/pitch params
  are added). Not yet re-run on v0.0.12: the full 43-preset level sweep and the CC 22/23/24
  audio toggle test.

## D16 — Palm mutes "too muffled": gate or compressor?

- **Symptom (owner):** "palm muting sounds too muffled like almost nothing gets through."
- **Gate:** cleared. An offline port of the v0.0.12 gate at the rig's settings (−60 dB threshold,
  hold 50 ms, release 100 ms, range 80 dB) passes 80 ms plucked bursts at −30, −40 and −50 dBFS peak
  with 0.0 dB change; only a −60 dBFS burst loses 4.9 dB of its pick. Simulation, not a rig run.
- **Compressor:** the bus compressor (−18 dB, 3:1, 10 ms attack, +3 dB makeup) sits on every heavy
  preset at the rig's +14 dB output, so it clamps each chug's pick transient. During the D15 runs
  (dynamics bypassed) the owner said the rig "sounds way better".
- **Change:** the compressor is bypassed by default; the −1 dBTP limiter stays. Not yet measured:
  a palm-mute level/transient A/B with the compressor on vs off on the rig.

## D17 — Bank 3 (Modern) levels, and does TONE3000 play A1 `.nam` files?

- **Question:** where do the five new Randall Satan presets (PC 13–17) sit against the −14 LUFS
  target, and can a local A1 `.nam` (the format of Ola Englund's 2023 free models) replace a
  catalog A2 model?
- **Hypothesis:** the full-rig capture runs hot like Djent's (−9.8 dB trim). TONE3000 is built on
  NAM A2, so A1 might not load.
- **Method:** bench, owner not playing. The DI loop (`pw-play`, persistent node) went into
  `Qtractor:Guitar/in_*` and each PC went into the FCB port with `aseqsend` (CC 80 = 63,
  CC 81 = 0 first). After 3 s to load, 5.2 s of `Qtractor:Rig/out_*` was recorded on a persistent
  `pw-record` node. Speakers and the live guitar input were unlinked during the run and relinked
  after. Measured with BS.1770 integrated loudness and sample peak (ffmpeg ebur128), per side
  too. Compressor bypassed (default since D16), limiter on. The A1 test was a temporary PC 18:
  PC 14 with its amp replaced by `"file"` = Jacovino's A1 Satan 50 Modern (model 81534).
- **Result** (`bank3-levels.csv`, four passes):

| PC | Preset | untrimmed | `out_db` | final LUFS | peak dBFS |
|---|---|---|---|---|---|
| 13 | Satan Full Rig | −6.0 | −12.5 | −14.1 | −3.3 |
| 14 | Satan 50 Modern | −15.0 | +1.0 | −14.1 | −4.4 |
| 15 | Satan 50 Low Tuned | −13.8 | −0.2 | −14.0 | −8.1 |
| 16 | Satan 50 Lead | −14.0 | 0 | −14.1 | −1.0 (limiter) |
| 17 | Satan Wall (L/R) | −13.4 (−15.3 / −17.9) | −1.7 / +0.9 | −13.5 (−16.3 / −16.7) | −1.0 (limiter) |

  - The full rig's trim isn't linear: −8 dB of `out_db` bought only 3.8 dB, because the limiter
    was holding its untrimmed −1 dBFS peaks. The second step was linear.
  - **A1:** TONE3000 0.0.12 loaded the A1 file (log: `Preparing NAM model … (407762 bytes)`,
    `NAM model reports -1 Hz; the chain runs at 48000 Hz regardless`, `Loaded preset: A1 Test`)
    and played it: −20.7 LUFS untrimmed, 5.7 dB under its A2 twin. Peak-to-loudness was 8.0 dB
    against the A2's 9.6 dB, so it was distorting rather than passing the DI through.
  - All five presets logged `Loaded preset:` with their own names and produced sound. Qtractor
    ran with B/Q 0.44 and 0 ERR in a closing `pw-top` sample.
- **Conclusion:** bank 3 sits at −14 ± 0.5 LUFS. A1 `.nam` files play, so a block's local
  `file` can take Ola's own free models once they're downloaded. Re-level with `out_db` after a
  swap, because an A1 file may carry no loudness metadata.
- **Not measured:** a live riff from the owner (L7: the DI bench can read differently), the CC 23
  and CC 26 toggles on these presets, and xruns over a long run. "Sounds best" among the
  @nillmtd models was not judged by ear: SW1 uses the author's "My EQ" model.

## D18 — Distinct cabs for bank 3, and Glenn Fricker's Stormblade A2 on SW5

- **Question:** (1) do local 96 kHz IRs load through a block's `"file"`? (2) Which of three free
  Lancaster Audio PLAP cab IRs (Cameron Webb Ubershall SM57, Warren Huart Marshall 4x12 V25,
  Ulrich Wild Albion 4x12 Audix D4) gives each Satan 50 preset its own voice, measured against the
  Res New Old Dude IR they all shared? (3) Does TONE3000 0.0.12 play the free Stormblade A2
  (`SlimmableContainer`, trainer 0.7.0) as a dual rig with its two UK V30 IRs?
- **Hypothesis:** Ubershall tightens Low Tuned, Marsh V25 smooths Lead's upper mids, and Albion
  suits Modern. Stormblade loads like any A2 file.
- **Method:** offline, each IR went through `build_block` and its embedded WAV was read back.
  Then the D17 bench, with one change: one persistent `pw-record` on `Qtractor:Rig/out_*` and one
  persistent `pw-play` of the DI repeated every 15 s, with each PC sent (CC 80 = 63, CC 81 = 0
  first) at a loop boundary and 4.0–14.5 s of each loop measured. Every preset hears the same
  10.5 s of DI. Measures: BS.1770 loudness and sample peak (ffmpeg ebur128), per side too; the
  energy share per band relative to 40 Hz–10 kHz; the spectral centroid; and a low-end tightness
  figure: the p90 − p10 spread of the 20 ms RMS envelope of the 60–150 Hz band (bigger = the low
  end stops between hits). Twelve temporary presets (PC 18–29: Modern, Low Tuned and Lead amps ×
  four cabs, otherwise identical) and a temporary single-chain Stormblade (PC 18) were removed
  after. Speakers and the live guitar input were unlinked during the runs. Compressor bypassed,
  limiter on.
- **Result** (`bank3-cabs.csv`, `bank3-levels.csv` passes 5–6):
  - **Local IR path:** no fix needed. `build_block` sends local files through the same
    `wav_loads_in_tone3000` gate as catalog files, so the 96 kHz files (odd 72003-byte data
    chunks) became 48 kHz mono 24-bit with even data chunks (36000 bytes). Band shares matched the
    96 kHz originals within 0.1 dB, and the sources hold only −42 dB above 24 kHz, so the linear
    resampler aliases nothing audible. TONE3000 logged `Preparing IR model: …` for each, and the
    presets measured −14 LUFS with cab-shaped spectra.
  - **A2 detection bug:** `local_tone` looked for `"SlimmableContainer"` in the file's first
    200 bytes. Trainer 0.7.0 writes `metadata` first (the key sits at byte 727 in Stormblade), so
    an A2 file was tagged A1. It now parses the JSON's `architecture`.
  - **Cabs** (band shares in dB; same amp, same DI; New Old Dude → chosen):

| Preset | Cab | 40–100 | 100–250 | 250–800 | 5–10 k | centroid | low spread |
|---|---|---|---|---|---|---|---|
| Modern | New Old Dude → **Marsh V25** | −13.4 → −18.3 | −6.6 → −9.2 | −6.8 → −5.3 | −15.2 → −12.4 | 1473 → 1755 Hz | 19.2 → 18.5 |
| Low Tuned | New Old Dude → **Ubershall** | −17.3 → −22.0 | −9.0 → −10.2 | −9.8 → −9.2 | −13.0 → −12.7 | 2456 → 2423 Hz | 18.9 → 19.3 |
| Lead | New Old Dude → **Albion** | −16.5 → −29.3 | −6.5 → −6.2 | −8.1 → −6.1 | −15.6 → −18.8 | 1828 → 1685 Hz | 19.7 → 20.9 |

  - The Marsh V25 was the *brightest* IR on every amp (+2.7 to +3.0 dB at 5–10 kHz against New Old
    Dude), so the "smoother upper mid" hypothesis for Lead is refuted. The Albion was the
    smoothest top (−3.1 to −3.2 dB at 5–10 kHz), the most midrange (+2 dB at 250–800 Hz) and the
    leanest bottom (−11.9 to −12.9 dB under 100 Hz). Its lean bottom suits a lead, not drop-tuned
    rhythm, where it also lowered the tightness figure (18.7). The Ubershall cut 4.7 dB of boom
    under 100 Hz while leaving the top within 0.3 dB, the closest to New Old Dude and the tightest
    on Low Tuned. The Albion was also the darkest on Modern (centroid 1303 Hz), so Modern took the
    Marsh: it cuts 4.9 dB under 100 Hz and 2.6 dB at 100–250 Hz, for a brighter, more aggressive
    rhythm, at a 0.7 dB lower tightness figure.
  - **Stormblade:** TONE3000 logged `Preparing NAM model: Stormblade A2 … (310620 bytes)` and
    `Loaded preset: Stormblade`. Against the dry DI it was distorted and cab-filtered:
    peak-to-loudness 10.5 dB against the DI's 18.1, and 2.5–5 kHz at −7.8 dB against −25.3. Dual
    against single SM57 chain: equal tightness (22.0 vs 22.2), more body (40–100 Hz −19.6 vs
    −23.2), and stereo width. Untrimmed it played −16.6 LUFS, with the SM57 side 3.4 dB under the
    MD 440 side (−21.6 / −18.2).
  - **Levels, final pass:**

| PC | Preset | `out_db` | LUFS | peak dBFS | L / R LUFS |
|---|---|---|---|---|---|
| 13 | Satan Full Rig (unchanged) | −12.5 | −14.3 | −1.0 | −17.3 / −17.3 |
| 14 | Satan 50 Modern (Marsh V25) | +2.4 | −14.2 | −5.2 | −17.2 / −17.2 |
| 15 | Satan 50 Low Tuned (Ubershall) | −0.9 | −14.0 | −3.8 | −17.0 / −17.0 |
| 16 | Satan 50 Lead (Albion) | 0 | −13.9 | −5.0 | −17.0 / −16.9 |
| 17 | Stormblade (57 L / 440 R) | +4.6 / +1.2 | −14.0 | −5.4 | −16.9 / −17.0 |

  - All five logged `Loaded preset:` with their own names. Closing `pw-top`: Qtractor B/Q
    0.43–0.45, and ERR held at 169 across the idle samples. That count accumulated over three
    launches' worth of PC loads and bench graph changes, not while playing.
- **Conclusion:** bank 3 now has five cab voices: the Full Rig's baked-in New Old Dude, Marsh V25
  (Modern), Ubershall (Low Tuned), Albion (Lead), and the Stormblade's own UK V30 pair. All sit at
  −14 ± 0.3 LUFS. Local 96 kHz IRs need no special handling. A2 files from newer trainers load
  once the architecture is read from the JSON.
- **Not measured / caveats:** nothing was judged by ear. The 10.5 s window read the unchanged
  New Old Dude Modern 1 dB quieter than D17's 5.2 s window (−15.1 vs −14.1), so these levels are
  internally consistent but not directly comparable with D17. Sample peaks moved by up to 4.6 dB
  between passes of the same preset (PC 15: −8.4 / −3.8). Lancaster's description of the Albion
  cab wasn't found online, so its identity comes from the file name only. The CC 23 and CC 26
  toggles on Stormblade (Fortin and CHUG into an unknown amp) were not measured.

## D19 — An offline simulator: the real TONE3000 engine, faster than real time

- **Question:** can presets be measured without the live rig, fast enough for a tune loop
  ("make the cleans fatter" in about 2 s, edit plus verify), and does it agree with the DI bench?
- **Hypothesis:** the native TONE3000 VST3, hosted offline by Spotify's pedalboard and handed the
  same state blob `qtractor_rig.py` gives the live instance, renders the same audio as the rig.
- **Method:** `rigsim.py` builds each preset in memory (`tone3000.build_preset`, so tone.csv
  applies), loads it into a fresh TONE3000 per process (sandbox HOME; ~/.config/TONE3000 only
  read), waits until the plugin's log shows every queued model prepared and its load mute lifts,
  renders the bench DI (`di-ref.wav`) on both inputs at a 256-sample block, applies a -1 dBFS
  lookahead limiter, and measures BS.1770 loudness and bands. `rigsim_validate.py` rebuilt every
  bank-3 sound the bench measured (D17 passes 1-4, D18 passes 5-6, the 12 cab candidates and both
  Stormblade variants) from git at 71e630c / fb43aed and compared (`sim-validation.csv`).
  Owner's Qtractor rig was running throughout; renders ran at nice 19, no audio device.
- **Result:**

| Set | n | Δ LUFS sim − live: mean | sd | range |
|---|---|---|---|---|
| D18 levels (passes 5-6), same 4.0-14.5 s window | 10 | +0.01 | 0.08 | -0.1 … +0.2 |
| D18 cab candidates + Stormblade, same window | 14 | +0.02 | 0.05 | -0.0 … +0.2 |
| D17 levels (passes 1-4), 5.2 s window at an unrecorded loop phase | 20 | -0.16 | 0.60 | -1.1 … +0.8 |

  - D18 rows match to the tenth in loudness. Sample peak matches in 17 of 24; live peaks of the
    same preset moved by up to 4.6 dB between passes (D18). Band shares match within 0.1 dB and
    the centroid within 13 Hz for PC 18-24 and Stormblade single.
  - PC 25-29 (Low Tuned/Albion and the four Lead cabs) match in loudness but read 135-270 Hz
    darker than the bench. Re-measuring the simulated audio with the window shifted reproduces
    the bench at +0.7 s (PC 25) and +1.0 to +1.2 s (PC 26-29), loudness within 0.1 dB. So the
    bench's window drifted about 1 s late over the second half of that 12-preset run. A
    distorted amp's loudness barely depends on which bar of the riff is measured, its spectrum
    does. The cab conclusions compare cabs on the same amp, which were measured in the same
    run, so they stand. The absolute Lead centroids (1828 → 1685 Hz) are about 250 Hz high.
  - D17's scatter is per preset and constant across passes (Modern -1.0 to -1.1 every pass, Lead
    -0.5, Low Tuned +0.2): the unknown window, as D18 already noted for Modern. The sim tracks the
    trims: Modern +1 dB of out_db = +1.0 dB live and simulated. The only within-preset miss is
    the untrimmed Full Rig (pass 1, limiter holding peaks): +0.8 dB, as the stand-in limiter is
    gentler than x42's true-peak one.
  - **Speed** (i7-1365U, rig live, nice 19): whole rig (19 presets) on the full 15 s DI in
    11.1-11.6 s wall (16-26 s under other load); on the 2.5 s clip, 3.9 s. Five presets on the
    clip, nothing cached: 1.3-1.5 s end to end with `uv run`; an `@clean` A/B (3 presets,
    before and after, 6 renders): 1.6 s cold, 0.3 s cached. Per preset: plugin load 0.09 s,
    state 0.32 s, models land 0.05-0.15 s, render 0.25-0.6 s.
  - **Clip vs exact:** the 2.5 s clip reads +0.2 ± 0.6 dB LUFS and bands within about ±1 dB of
    the 10.5 s window across all 19 presets, a per-preset offset. Deltas track: an `@clean`
    eq_100 +3 / eq_250 +2 what-if moved LUFS +1.2/+1.0/+0.3 (clip) vs +1.0/+1.0/+0.1 (exact) and
    2-5 kHz -1.4/-1.1/-0.4 vs -1.1/-1.1/-0.2.
- **Pitfalls found:** (1) the plugin lifts its load mute after 2 s with no model landing, so on a
  busy machine output can start with blocks still dry; output alone isn't proof that a preset
  loaded, and the sim reads each process's TONE3000.log. (2) Stereo rigs with spread/align
  wobble give a different mono-sum spectrum on every run (±0.6 dB, ±40 Hz), so bands are
  measured on L+R power.
- **Conclusion:** the offline engine is the rig, to 0.1 dB. Tune with `rigsim.py` and confirm
  on the bench only what the sim can't do.
- **Not simulated:** wah, octaver, Solo slap-delay and harmony tracks, the bypassed compressor,
  true-peak limiting, Program Change gaps, and CC moves after load. The older banks (0-2) were
  levelled live with a riff and the compressor on, so their sim levels (e.g. Hysteria -6.6 LUFS)
  are not comparable with those notes yet. That needs a bench pass.

## D20 — Bank 2 (80s Clean) levels, and a real chorus in the DAW

*Data:* `80s-clean-levels.csv` (rigsim `--exact`, after the trims).

- **Question:** what `out_db` puts the five new cleans (PC 18-22) at the rig's clean level, and
  can the rig get a real chorus, which TONE3000 can't do?
- **Hypothesis:** every capture carries loudness metadata (-10.9 to -24.8), so TONE3000
  normalizes them and the trims should be small. The DI captures into a cab IR would sit lower.
- **Method:** `uv run rigsim.py @80s-clean --exact --before none` (D19's DI bench, offline),
  untrimmed, then with tone.csv `out_db` trims, aiming at -16 LUFS: the cleans sit 2 dB under the
  -14 heavies, so the crest (19 dB) keeps pick peaks near the -1 dBFS limiter.
- **Result, untrimmed:** a 19 dB spread. Is This Love -23.2, Rule the World -25.8, This Charming
  Man -27.0 LUFS (all DI + cab IR), Every Breath -14.8 (JC-120 amp+cab capture), Hysteria Clean
  -7.9 (the Rockman's cab-simulated output, limited at -1 dBFS). Normalization doesn't cover the
  cab IR's loss.
- **Trims:** +7.2, +9.8, -1, -11.3, +11 dB. Hysteria needed -11.3, not -8, because the limiter
  had been hiding 3 dB.
- **Result, trimmed:** -15.7 to -16.2 LUFS, peaks -1.0 to -1.9 dBFS.
- **Chorus:** LSP Chorus Stereo (installed; Guitarix's `gx_chorus_stereo` is the alternative),
  after the heavy TONE3000, bypassed, toggled by CC 31 (SW7 in the 80s banks), with each preset's
  rate/depth/mix as CC 89-91 (`qtractor_rig.chorus_ccs`).
- **Not measured:** the chorus. Qtractor was running the owner's session, so there was no live
  `build` or smoke test, and rigsim has no DAW plugins. The CC-to-port mapping is assumed linear
  (`logarithmic=0` in the session, as for the Solo time). The rate port is marked logarithmic in
  its TTL, so check it on the first live run. Until whatever reads the FCB sends `chorus_ccs`,
  the session default plays: 0.6 Hz, 4 ms, 50 %.

## D21 — A universal flash and a software router: what the extra hop costs

- **Question:** if the FCB1010 only sends fixed addresses (channel 16) and a Python ALSA client
  (`fcb_router.py`) maps them to the layout, how much latency does the hop add?
- **Hypothesis:** well under 1 ms; Python dispatch is tens of µs, kernel sequencer hops are cheap.
- **Method:** `uv run fcb_router.py bench 2000` on test ports (no FCB, no Qtractor). A bench
  client sends each mapped address (50 switches, round robin) from its own port and stamps it,
  and receives the router's output on another of its ports (same process, same monotonic clock).
  Baseline: the same send with a direct link (bench out → bench in), no router. Laptop busy
  (Steam, desktop); router unprivileged, no RT priority. Raw data: router-latency.csv.
- **Result (µs):** direct link median 66, p99 254, max 554. Via the router, first message:
  median 114, p99 385, max 575; whole burst (up to 8 messages): median 153, p99 433, max 661.
  Added by the router: about 0.05 ms median, under 0.2 ms at p99. Earlier runs on the same
  machine gave a 0.05–0.09 ms median and a rare max of 0.8–1.3 ms (scheduler wake-up).
- **Conclusion:** the router is free in practice. It also shortens the wire: the FCB now sends
  one 2–3 byte message per press instead of a burst of up to 12 bytes over 31.25 kbaud DIN
  (320 µs per byte), so a scene switch's last message reaches the rig about 3 ms sooner
  (computed, not measured on the pedal).
- **Not measured:** the FCB's own DIN/USB path (it is not changed by the router), and RT priority.
- **Live smoke (same day, rig up through `qtractor_rig.py up`, router in the helper unit):**
  the wiring came up as USB Midi → FCB Router → Qtractor:FCB, with no direct link. Addresses
  injected with `aseqsend` into the router loaded the right presets (TONE3000 log: Van Halen I
  Brown, Rule the World, Satan Full Rig, then Maiden Clean/Heavy/Harmony), and the helper sent
  the Maiden song CCs. Bank 1 SW7 (CC 103 = 1) switched the Chorus on. The saved session showed
  Rate 0.6396 Hz, Depth 4.017 ms and Mix 50.39 % after the song's CC 89/90/91. So Qtractor maps
  CC 89 linearly (logarithmic=0), and `chorus_ccs` is right. Touching rig.py reloaded the layout
  within a second. A separate probe process timed 300 round trips through the live router,
  probe → router → probe (bank 0 SW2, two CCs): first message median 0.28 ms, p99 0.60 ms,
  max 0.64 ms; whole burst max 0.67 ms. That is two sequencer hops plus the probe, under audio load.

## D22 — EXP B: from a preset param to a DAW volume stage with a taper

- **Question:** the owner reported three things: toe is "super loud", a sound change resets the
  volume, and the default is too quiet next to what the pedal can reach. Why, and what fixes all three?
- **Hypothesis:** EXP B sent CC 7 straight into TONE3000's `outputLevel` (±24 dB span), so
  toe = +24 dB, 12 dB over the presets' own +12 dB and deep into the limiter. Every Program
  Change re-applies the preset's params (D8), outputLevel included, which resets the pedal. A
  gain stage in the DAW that no preset owns, with a taper and a toe only a little above the
  default, fixes all three.
- **Method:** CC 7 leaves TONE3000's MIDI map. A new "Volume" stage sits on Qtractor's Rig bus
  right before the x42 dpl limiter, so it covers heavy, clean and harmony and the limiter still
  guards it. dpl's own Input Gain only reaches −10 dB, so the stage is an LSP Slap-back Delay,
  dry only (proven here as the Solo block): "Dry amount" (0–10, linear) bound to CC 7 (hook,
  `logarithmic=0`, which D21 measured as linear), and a fixed "Output gain" of 0.25, so CC 127 =
  +8 dB, CC 1 ≈ −34 dB and CC 0 = silence. The router maps EXP B's raw 0–127 onto the CC that
  gives a dB-linear (audio) taper: −40 dB just off the heel, `VOLUME_NOMINAL_DB` = +3 dB at 78 %
  of the travel, `VOLUME_TOE_DB` = +6 dB at the toe (constants at the top of `fcb_router.py`;
  `uv run fcb_router.py volume` prints the curve). The session starts the stage at CC 72
  (+3.0 dB). Headroom: `uv run rigsim.py all --exact --before none --volume`, which now also keeps
  the pre-limiter render and runs the limiter at 0, +3 and +6 dB of stage gain.
  Raw data: volume-taper.csv, volume-headroom.csv.
- **Result, the curve (dB over the presets' own level):**

  | pedal | 0 % | 10 % | 20 % | 30 % | 40 % | 50 % | 60 % | 70 % | 75 % | 80 % | 90 % | 100 % |
  |---|---|---|---|---|---|---|---|---|---|---|---|---|
  | CC 7 | 0 | 1 | 2 | 3 | 6 | 12 | 23 | 43 | 59 | 74 | 86 | 101 |
  | dB | silent | −34.1 | −28.1 | −24.6 | −18.6 | −12.5 | −6.9 | −1.4 | +1.3 | +3.3 | +4.6 | +6.0 |

  Steps are 0.1–0.2 dB around nominal; the bottom fifth of the travel only has CC 1–2 to work
  with (≈ −34 / −28 dB), which a linear 0–10 port can't refine.
- **Result, headroom (sim, 24 presets, % of time the limiter holds > 0.5 dB / its deepest dB):**
  - Pre-limiter peaks at 0 dB: heavy presets −3.7 to −8.4 dBFS (Satan Full Rig −0.3); the cleans
    and 80s/Variety presets −2.6 to +4.1 dBFS; Def Leppard Hysteria +11.0 (it is −6.6 LUFS, 8 dB
    over the target).
  - At +3 (nominal): 15 presets limit < 1 % of the time (Maiden Heavy, Acoustic and Harmony, both Van Halens,
    Pyromania, Nirvana, Djent, the four Satans, Stormblade, Is This Love, Hysteria Clean);
    4 limit 3–6 % (Maiden Clean 5.0, Every Breath 6.4, Rule the World 3.8, Charming Man 3.0);
    4 limit 10–38 % (U2 Streets 38.4, Radiohead 35.0, Comfortably Numb 10.8, Purple Rain 10.3);
    Hysteria 98 %.
  - At +6 (toe): heavy presets 0–6 % (Nirvana 5.8), cleans 9–28 %, U2 Streets 85 %, Radiohead 63 %,
    Comfortably Numb 66 %. Old toe (+12 dB over default) was 6 dB beyond this.
- **Conclusion:** the pedal no longer resets on a preset change (CC 7 reaches only the DAW, and no
  switch burst carries CC 7: router tests), toe is +6 dB instead of +24, and the default is 3 dB
  louder. +3 is the right nominal for the heavy banks. The presets that over-limit at +3 already
  limit at 0 dB: their trims are too hot for their crest factor (17–19 dB), so the fix is per
  preset in tone.csv (Hysteria about −10 dB, U2 Streets and Radiohead −4 to −5, Comfortably Numb
  and Purple Rain −2 to −3), not a lower global nominal: even at 0 dB, Radiohead limits 10 % and
  Hysteria 98 %.
- **Not measured:** live. The owner's rig was running, so the stage hasn't been heard or
  metered in Qtractor; the sim's limiter is a sample-peak stand-in for dpl's true peak. The
  LSP stage's response to a fast sweep (zipper) is unmeasured. The FCB's EXP B may not reach
  raw 0 or 127; if heel isn't silent or toe isn't +6 dB, recalibrate it (README).

- **Revised the same day.** The owner asked "how do i quickly reset the pedal to 0db? and why is
  max at +6db?", then "whatever we should set for youtube play along". Full toe is now exactly
  0 dB (the stage's CC 127 = unity) and the rig starts there; heel is silent; the curve is
  dB-linear from -40 dB just off the heel to 0 dB at the toe. Like a real volume pedal it only
  turns down, so rocking it fully forward resets it. 0 dB is the presets' own level, which every
  preset is levelled to offline (rigsim --exact): -14 LUFS heavies, -15 cleans, matching YouTube's
  -14 LUFS normalization, so a YouTube backing track and the rig play balanced and the monitor
  knob sets both. The +3 dB baseline and the +6 dB toe are gone.

## D23 — "Palm-muted B is wildly louder": rig or room?

*Data:* `palm-boom.csv` (one row per note event: preset, variant, DI, loudness, peak, bands,
limiter), made by `palm_boom.py`.

- **Symptom (owner):** "the sound seems wildly louder when i play specific palm muted notes vs
  the rest of the sound … seems like the B note … im on maiden switch 1" (bank 0 RHYTHM =
  Maiden Heavy: JMP-1 → 1960BV V30 IR left, JCM2000 DSL → 1960A G12T-75 IR right).
- **Question:** which presets put out a louder palm mute on which pitches, and is it the amp
  capture, the cab IR or the bus? The owner's guitar turns out to be B-tuned on its low string
  (the recording runs B1 C#2 D#2 E2 F#2 G#2 A2 B2 C#3 on one string), so "the B" is B1
  (61.7 Hz) or B2 (123.5 Hz).
- **Hypothesis:** a cab IR's low resonance (the 4x12 bump at 120-180 Hz) lifts the B2
  fundamental, and the D16 bypass of the bus compressor left nothing to even it out.
- **Method:** all offline, in rigsim's engine (D19), rendered pre-limiter, with the −1 dBFS
  limiter applied per event to read its gain reduction. Two DIs:
  1. `~/Music/fcb-rig/di-palm-b.wav`, the owner's own recording of the problem (30 s, Scarlett
     Input 2, peak −3.2 dBFS; not committed). `palm_boom.py detect` finds 76 onsets with a pitch
     each (harmonic sum, within ±25 cents of a semitone on all real notes) and splits palm vs
     ringing by decay. Ghost notes under −25 dBFS input are left out of the summary.
  2. A synthetic sweep (`palm_boom.py di`): every semitone B1-B3 as a damped palm-mute burst
     (70-100 ms decay, pick click) at −6 dBFS peak, the bench DI's typical attack, then ringing
     notes and power chords at the same peak. Equal input per note, so it isolates the pitch.
  Per note: momentary loudness (BS.1770, 400 ms from the onset, L+R and per side), peak,
  60-200 Hz and fundamental-band energy, limiter GR. Attribution: the same render with both cab
  IRs disabled (`--variant no-cab`), and each cab IR's magnitude response (`palm_boom.py ir`).
  Presets: every heavy, crunch, lead and bank 4 Modern one (14).
- **Result, Maiden Heavy on the owner's DI (dB over the median palm note; n = events):**

  | note | n | input peak | out LUFS (400 ms) | over median | L (Murray) | R (Smith) | limiter GR |
  |---|---|---|---|---|---|---|---|
  | B1 61.7 Hz | 15 | −9.6 | −8.3 | −0.3 | −0.2 | +0.3 | 1.5 |
  | C#2 | 7 | −6.1 | −6.7 | +1.4 | +1.7 | +0.5 | 1.9 |
  | D#2 | 6 | −8.0 | −7.8 | +0.3 | +0.4 | +0.2 | 1.5 |
  | E2 | 7 | −11.6 | −9.5 | −1.4 | −1.7 | −0.4 | 0.8 |
  | F#2 | 6 | −12.4 | −10.2 | −2.1 | −2.3 | −1.0 | 0.0 |
  | G#2 | 5 | −10.8 | −7.4 | +0.7 | +0.2 | +2.2 | 2.1 |
  | A2 | 6 | −14.2 | −10.0 | −1.9 | −2.1 | −0.8 | 0.6 |
  | B2 123.5 Hz | 9 | −13.3 | −7.0 | +1.0 | +1.2 | +0.4 | 0.7 |
  | C#3 | 6 | −14.1 | −7.0 | +1.1 | +1.5 | −0.2 | 1.2 |

  Every note lands within −2.1 … +1.4 dB of the median; the B notes sit at −0.3 and +1.0, and
  unweighted RMS agrees (−0.2, +1.2). The limiter never holds more than 2.1 dB, and not on a B.
  Palm mutes are not louder than ringing notes here either (median palm −8.1 LUFS, ringing B1
  −8.8). On the synthetic sweep (equal input), Maiden's largest neighbour-relative bump is E3
  +1.5 dB; B1 and B2 are not outliers. The V30 IR (left) does carry the classic 4x12 bump,
  +10.3 dB at 123 Hz and +11.6 dB at its 149 Hz peak against 500-1500 Hz, so B2's fundamental
  comes out 12 dB stronger than E2's (fundamental band 33.2 vs 21.1 dB), but G#2, A2 and C#3
  get the same lift, so no note stands alone. With both cabs removed the span stays −2.6 … +1.7.
- **Result, other presets, owner's DI (notes > +2 dB over their median):**

  | preset | worst notes (dB over median) | cause | attribution (no-cab render) |
  |---|---|---|---|
  | Van Halen 1984 | B2 +5.4 (R +6.1), B1 +2.8 | ~120 Hz | amp capture: B2 still +4.5 with no cab |
  | Satan 50 Lead | B2 +4.0, C#2 +2.3 | 104-123 Hz edge of the Albion IR (−2.3 dB at 98 Hz → +11.7 at 123) | cab IR: B2 +0.3 with no cab |
  | Comfortably Numb | B1 +3.2, B2 +2.4 | ~62/123 Hz | amp (a full-rig capture, no IR) |
  | Radiohead | G#2 +4.9 (R +7.6), C#2 +3.7, B1 +3.0 | ~104 Hz, right chain | not split |
  | Stormblade | G#2 +4.7 | ~104 Hz | not split |
  | Satan 50 Modern / Low Tuned | G#2 +3.6 / C#2 +3.1 | 70-104 Hz | not split |

  Input levels vary per note in a real take (C#2 picked 7 dB harder than B2), so the synthetic
  sweep is the equal-input check: it agrees on Van Halen 1984 B2 (+3.3 dB over its neighbours)
  and Comfortably Numb B2 (+2.7). The synthetic sweep also shows Satan Full Rig and Satan 50
  Lead palm mutes 6.2-6.6 dB louder than ringing chords at the same peak (Maiden: 1.3 dB).
- **A narrow cut is possible, but needs a new column.** No tone.csv band fits a single
  semitone: eq_100 is a Q 0.71 shelf that cuts B1 and E2 harder than B2, and the eq_250 bell
  (Q 1) moves 123 Hz by about a quarter of its gain. A what-if that moved the end block's 250 Hz
  bell to 123.5 Hz at Q 4, −5 dB (`--variant notch:123.5:4:-5`) showed TONE3000 honours a
  band's freqHz and q: B2's fundamental band fell 5 dB and B2 went from +5.4 to +2.4 dB
  (Van Halen 1984) and +4.0 to +1.2 dB (Satan 50 Lead), with E2 within 0.9 dB. Band types are
  positional, though: the same move on band 0 (the low shelf) made a resonant shelf that cut
  G#2/A2 by 5-6 dB and lifted C#2 4 dB. So a notch belongs on the bell, as its own
  `notch_hz`/`notch_q`/`notch_db` columns rather than a reused eq_250.
- **Conclusion:** the rig does not make palm-muted B louder on Maiden Heavy. On the owner's
  own take, through the real engine, B1 and B2 sit within 1 dB of the other notes on both
  chains. So the jump the owner hears is downstream of the rig: the speakers or the room. A
  room dimension of about 2.8 m (a typical ceiling height) has axial modes at 61.7 and
  123.4 Hz, which are exactly B1 and B2. Neither the PC nor PipeWire adds any EQ between the
  rig and the Scarlett's outputs. No preset changed. The owner tests it in
  `~/Music/fcb-rig/d23/`:
  `maiden-heavy-render-of-di-palm-b.wav` (their own take through Maiden Heavy, limiter on) on
  headphones vs the speakers, and `sine-bursts-A1-to-D3.wav` (equal-level sine bursts, one per
  semitone 55-147 Hz; the 3rd and 15th are B1 and B2). A burst that jumps out on the speakers
  but not on headphones is the room or the speakers. The remedy then goes on the monitor path
  (speaker placement, or a notch on the master output), not in the presets. Van Halen 1984 and
  Satan 50 Lead do have a real B2 bump in the rig, which a notch column would fix (numbers above).
- **Not measured:** the room and speakers (that needs a mic at the playing position).
  Not done live: the owner was playing. The synthetic palm mute is a model (additive partials).
  Its absolute spread across the sweep (low notes quieter at equal peak) is a property of the
  model, so only neighbour-relative bumps and the owner's DI are read as outliers.

## D24 — Maiden Clean → Hallowed Be Thy Name, Maiden Acoustic → Dance of Death / Dream of Mirrors

*Data:* `maiden-clean-acoustic.csv` (every candidate chain, rigsim engine, bench DI, 4.0-14.5 s).

- **Symptom (owner):** "The Iron Maiden clean doesn't sound quite like Hallowed Be Thy Name
  intro"; "the acoustic doesn't sound quite like Dance of Death or Dream of Mirrors". Crackles
  heard on the acoustic, suspected long reverb IRs.
- **Question:** what do the two bank-0 presets measure like against the records' documented
  rigs, and which catalog chains get closer?
- **Hypothesis:** the clean is the wrong era (2000s JMP-1/JCM2000 on V30s, 3.5 s halls) and
  too bassy for a 1982 Marshall turned down; the acoustic is a muffled electric, not a steel string.
- **Method:** offline only (the owner was playing). Candidate presets rendered in rigsim's
  engine (`simulate()` on in-memory JSONs with the `*` row), bands as energy shares of
  40 Hz-10 kHz. The raw DI was measured as a reference (centroid 720 Hz, 2-5 kHz −20 dB).
  Reverb IRs measured by energy-decay curve (−60 dB): EMT140-style plate 3.75 s, 480L Large
  Wood Room 1.38 s, 480L Small Wood Room 0.77 s, Sunset Sound Studio 3 room 0.54 s.
- **Result:** the old acoustic was *darker than the dry DI* (2-5 kHz −27.2 dB, centroid 686 Hz):
  the AC-3 capture alone takes 2-5 kHz to −34 dB and the 36381 body IRs add boom (low<250 up
  to −0.1 dB). A piezo→condenser NAM fed with a piezo pre-EQ, into Taylor 816 M251 IRs with a
  low cut and top lift, measures 2-5 kHz −8.9 dB, centroid 1177 Hz, crest 14.7 dB with the
  Diamond compressor in front (18.1 dB and limiter hits without it). The old clean had
  low<250 at −2.4 dB (boom); two 1982-style Marshalls (JMP 1987 vol 2, JMP 2203 gain 1) on
  G12-65s measure −7.1 dB, centroid 895 Hz. `rigsim.py "Maiden Clean" "Maiden Acoustic"
  --exact` vs HEAD: Clean −14.9→−15.1 LUFS, peak −1.0→−4.3, low −2.4→−7.1, 2-5k −12.7→−8.5,
  centroid 531→895; Acoustic −15.0→−15.0 LUFS, peak −1.6→−4.0, 250-800 −4.6→−12.9,
  2-5k −27.2→−8.9, centroid 686→1177. Longest IR tail: clean 2.9 s→1.6 s, acoustic 2.0 s→1.0 s.
- **Conclusion:** both presets rebuilt (rigs/01, rigs/02 notes carry the research). Band
  targets were read from the documented gear and the other clean presets (centroid ~1.1 kHz,
  2-5k −10 to −12), not from the records' audio, which the bench doesn't have.
- **Not measured:** on the live rig (levels are offline, rigsim matches the bench within
  ~0.1 dB per D19); whether the crackles came from tails or from the limiter catching the
  old acoustic's peaks (it now peaks at −4 dBFS); by ear against the records.

## D25 — "Clips, but the CPU isn't busy": one realtime thread, and TONE3000's reverb bursts

*Data:* `callback-cost.csv` (offline, per callback), `xrun-bench.csv` (live bench, per preset).
*Tools:* `experiments/callback_cost.py`, `experiments/xrun_bench.py`.

- **Symptom (owner):** the acoustic preset crackles, "because of those reverbs I think", and the
  rig feels sluggish without using all the CPU. Are we not spreading the work across cores?
- **Hypothesis:** yes. All of the realtime work runs in one thread. Long IRs in TONE3000 make
  that thread's load bursty, and the bursts, not the average, miss the 5.33 ms deadline.
- **Where the realtime work runs (sources):**
  - **Qtractor 1.6.4:** one JACK client and one process callback.
    - Tracks, buses and plugin chains run one after another (`qtractorAudioEngine::process`,
      `qtractorSession::process`, `qtractorPluginList::process`: "in order, of course").
    - Its CLAP thread-pool host call is a stub that returns false, so a plugin's pool jobs
      run serially.
    - The LV2 worker is one non-RT thread, used only for non-DSP jobs.
  - **TONE3000 0.0.12 (MIT, tag v0.0.12, ab5e5ae):** NAM and IR convolution run in the
    host's callback.
    - "Multi-core" (`multiCore` in `~/.config/TONE3000/preferences.settings`, default on)
      only forks a split rig's right lane, oversampled NAM phases and dual-mono voices to
      its `RtWorkerPool`. A mono, 1× rig gets no parallelism from it.
    - Every IR over 1.0 s (`kShortIrMaxSeconds`) uses JUCE `Convolution::NonUniform{8192}`.
      Its 8192-frame tail partition (FFT 16384) is computed inside one callback every 8192
      frames, which is every 32nd quantum at 256. JUCE's background thread only installs IRs.
    - A bypassed block is skipped. An enabled block with mix 0 still convolves.
  - **PipeWire 1.6.8:** `context.num-data-loops` is the default 1 in the daemon. Each JACK
    client has its own RT thread, and the driver wakes independent clients through their own
    eventfds, so separate clients would run on separate cores in the same cycle. But the rig
    is one client.
- **Live, before (thread evidence):** the bench rig at quantum 256 with the DI
  `di-palm-b.wav` injected and the speakers unlinked. The owner wasn't playing (no Qtractor,
  no GuitarMood running). 14 runs of 20 s.
  - Qtractor's JACK thread (`data-loop.0`, SCHED_FIFO 83) used 34–57 % of one core:
    **1.8–3.1 ms of each 5.33 ms quantum on average**, with B/Q peaks of 0.71–0.85.
  - Only 2–3 Qtractor threads ever passed 5 % (the RT thread and one TONE3000 DSP worker).
    The whole process used 53–73 % of one core, so about 11 of 12 cores idled.
  - Xruns: 108 in 280 s, spread across the 80s cleans (This Charming Man 15/min, Hysteria
    Clean 72/min with its delay toggled) and 3/min on the Maiden scenes.
- **Offline, per callback (the realtime proxy):** the real VST3 hosted as in rigsim, the DI fed
  one 256-frame block per `process()` call, 8 s per preset, every call timed.

| Preset (rigs at) | as-is p50 / p99 / max ms | worst bursts | DAW tails p50 / p99 / max ms |
|---|---|---|---|
| Maiden Acoustic (main) | 1.23 / **3.80** / **4.70** (88 % of 5.33) | 3.9 ms every 32 blocks | 0.62 / 1.29 / 1.43 |
| Maiden Clean (main) | 0.60 / 2.67 / 4.03 | 2.1 ms every 32 | 0.43 / 0.59 / 0.99 |
| Maiden Heavy (main) | 0.75 / 2.33 / 2.71 | 2.4 ms every 32 | 0.45 / 0.64 / 2.13 (one) |
| Every Breath You Take | 0.44 / 1.24 / 1.53 | | 0.30 / 0.69 / 0.98 |
| This Charming Man | 0.40 / 1.36 / 1.90 | 1.3 ms every 32 | 0.34 / 0.48 / 2.08 (one) |
| Is This Love / Rule the World / Hysteria Clean | 0.33–0.49 / 1.18–1.38 / 1.28–1.87 | 1.2–1.6 ms every 32 | unchanged (their delay is footswitched, so it stays) |
| Maiden Harmony | 0.32 / 0.50 / 0.72 | none | same |
| Maiden Acoustic (PR #7) | 0.82 / 1.36 / 1.53 | **none** (every IR ≤ 1.0 s) | 0.80 / 1.19 / 1.49 |
| Maiden Clean (PR #7) | 0.53 / **2.06** / **3.47** | 2.1 ms every 32 | 0.31 / 0.45 / 0.79 |

  The three TONE3000s run in series in Qtractor's one thread. In the acoustic scene the p99s
  add up to 2.33 + 3.80 + 0.50 = **6.6 ms** whenever their bursts land in the same cycle. A
  scene's PCs load all three instances in the same burst, so their 8192-frame phases start
  together. With DAW tails the same sum is 0.64 + 1.29 + 0.62 = 2.6 ms.
  - With the echo off, the acoustic's long hall IR is bypassed. The no-long-IR variant
    reads p99 1.17 / max 1.91 ms (first table run).
- **Fix: DAW tails** (`tone3000.daw_tail_plan`, `qtractor_rig.build_tails`; the rules are in
  rigs/README.md).
  - A qualifying long echo/reverb/ambience block leaves the TONE3000 preset; its slot becomes
    an empty insert. The block qualifies when it comes after the lane's last amp, has a kernel
    over 1.0 s after TONE3000's trim, has no EQ or gain, and no footswitch toggles it.
  - It is convolved right after that TONE3000 by x42 zeroconvolv (zita-convolver). Only the
    first 64-sample partitions run in Qtractor's thread; the later partitions run on
    zeroconvolv's own SCHED_FIFO threads (4 per convolver, prio 43–49, seen in `ps -L`).
  - The kernel is what TONE3000 would convolve: JUCE's −80 dB trim, then unit-energy
    normalisation (attenuation only), times the mix. The dry level is 1 − mix.
  - Each preset's PC brings absolute CCs on MIDI ch 9/10/11 that switch its instance's
    convolvers (`rig.py layout`).
  - Moved today: 9 convolvers.
    - Heavy instance: Maiden Heavy's room; the Pyromania/Hysteria plates; the
      Comfortably Numb / Purple Rain EMT plates; Every Breath; This Charming Man's spring.
    - Clean instance: Maiden Clean's delay+reverb and hall; the Acoustic's hall.
- **Offline equivalence (rigsim, which now renders the DAW stages):**
  - Presets with no wobble null against the old render at **−117 / −119 dB** (Every Breath,
    This Charming Man). The sim's own run-to-run floor is −123 / −129 dB.
  - Presets with spread/align wobble can't null because the wobble is random per run. As-is
    against as-is gives −8 … +0.8 dB, and as-is against DAW tails is the same size (−9 … +0.9).
  - LUFS within 0.1 dB, bands within 0.2 dB and centroid within 6 Hz on all 9 changed presets
    (exact window, di-ref).
- **Live, after (same bench and order, with the tails in the DAW):**
  - **First try:** convolvers always running and switched by their Enable port.
    **2271 xruns/min**, B/Q 0.99. Nine zeroconvolvs each do their 64-sample head partitions
    in the RT thread on every callback, even when disabled. That's worse than TONE3000's
    bursts.
  - **Second try:** the same with `buffered` = 1. 44 and 12 xruns/min on the acoustic.
  - **Kept:** the CC *bypasses* the convolver (Qtractor skips it), so only the loaded preset's
    1–2 convolvers run. Result: **3 xruns in 280 s** (one run: Every Breath, delay off),
    against 108 before.
    - The RT thread used 34–51 % of a core (1.8–2.7 ms), against 34–57 % before.
    - B/Q max fell to 0.43–0.69, from 0.45–0.85; the median rose 0.0–0.1 on the Maiden
      scenes (the zita head is steady work).
- **Caveats:**
  - The before run drifted: its RT share rose over the 6 minutes. Presets whose DSP didn't
    change (Is This Love, Rule the World, Hysteria Clean) also improved. So part of
    108 → 3 is run order or thermal, not the fix. Needed: an interleaved A/B repeat.
  - The bench's "delay off" for the clean instance flips TONE3000 slot 5, which is now an
    empty insert. The moved acoustic hall stays on, as no footswitch reaches it.
  - A bypassed zeroconvolv keeps its last state. On re-enable, up to one tail (≤2.5 s) of
    the old input can ring out once. Not heard yet. A PC itself mutes TONE3000 for 60–170 ms
    (D5), which hides most of it.
- **Conclusions:**
  - The owner's diagnosis is right. One thread (Qtractor's JACK callback) does all the DSP,
    and TONE3000's long IRs make it burst every 8192 frames. Over 11 cores idle.
  - PR #7's shorter acoustic tails alone remove the acoustic's bursts (offline).
  - PR #7's clean (1.6 s plate + 1.4 s room) still bursts: p99 2.1, max 3.5 ms on its own.
    DAW tails take it to p99 0.45 ms.
  - Not yet moved: the footswitched song delays (80s SW9, Maiden SW8/SW9). Moving them needs
    the router to hold each preset's echo on/off state, or their IRs kept at ≤ 1.0 s.
- **Side finding (sound, not engine):** JUCE's `Trim::yes` drops leading samples under
  −80 dBFS. A generated echo IR *without* a reverb starts with one delay time of exact zeros
  (375 ms → 18000 samples). So in TONE3000 its first repeat lands on the dry note, not 375 ms
  later. Echoes with a summed reverb start at 0 and are unaffected. Handed to whoever owns
  the presets.

- **Interleaved A/B (2026-10-11, coordinator).** Data: `experiments/xrun-bench-ab.csv`. Each case ran 15 s on the owner's palm-mute DI (after-5 used the bench DI), with the rig otherwise idle. Run order: after-1, after-2, before-1, after-3, before-2, after-4, after-5. Xruns summed over all 14 cases of each run:

  | before-1 | before-2 | after-1 | after-2 | after-3 | after-4 | after-5 |
  |---|---|---|---|---|---|---|
  | 0 | 41 (37 of them on Maiden Acoustic, delay on) | 0 | 0 | 1407 | 0 | 2 |

  - **The after-3 outlier.** It overran (B/Q > 1) on five consecutive presets that read 0 in every other after-run. It did not come back in after-4 or after-5 (load average about 2, 22 graph nodes), so I treat it as an outside event rather than a fault in the fix.
  - **Live xruns are bursty at this run length.** Maiden Acoustic went from 0 to 37 between the two before-runs. The offline callback timing above remains the deterministic evidence.

## D26 — TONE3000 trims leading silence: delay-only echoes played their first repeat on the dry note

*Data:* `echo-trim.csv` (every echo block, before/after), `echo-trim-rest.csv` (presets as loaded).
*Tool:* `experiments/echo_onset.py`.

- **Question:** D25's side finding. Does TONE3000 really drop a generated echo's delay, which
  echoes, and can the IR itself survive the loader without changing the sound?
- **The trim rule (sources):**
  - TONE3000 v0.0.12 loads every IR with `Convolution::Trim::yes, Normalise::no`
    (`plugin/src/ProcessorModelLoader.cpp:1039-1051`).
  - JUCE 9.0.3 `juce_dsp/frequency/juce_Convolution.cpp`, `trimImpulseResponse` (l. 571-619):
    the threshold is **absolute**, `Decibels::decibelsToGain (-80.0f)` = 1e-4 (l. 573), not
    relative to the peak. A sample counts when `std::abs (sample) >= thresholdTrim` (l. 587);
    leading and trailing runs are cut at the earliest crossing over all channels.
  - It runs in `ConvolutionEngineFactory::setImpulseResponse` (l. 771) on the file's samples,
    before resampling and before any normalisation.
  - TONE3000's unit-energy gain (`computeIrNormalizationGain`, l. 324) reads the whole,
    untrimmed file. The short/long verdict (−18 dB wet pad at ≤ 1.0 s) uses the trimmed length.
- **Hypothesis:** `analog_echo` without a `reverb` writes its first repeat at sample
  `delay_ms`, after exact zeros, so the trim removes the whole delay. One sample at index 0 just
  over −80 dBFS keeps the lead-in and can't be heard.
- **Which echoes:** 24 of the 38 echo blocks have no reverb. They span 16 presets: Van Halen I and
  1984, Pyromania, Hysteria, Comfortably Numb, Radiohead (3), Nirvana, Djent, Purple Rain, the four
  Satan presets, Stormblade, Every Breath and This Charming Man.
  - All are footswitched (the variety LEAD and 80s SW9 DELAY), so they stay in TONE3000 under
    D25, except Radiohead's always-on R3 wash. D25 didn't move that one either.
  - The other 14 sum a reverb from sample 0, and the trim takes only 2 samples (0.04 ms). That
    includes **Maiden Heavy's "Evil" (375 ms) and "Madness" (415 ms)** on SW8/SW9, so they were
    never affected.
- **Method (offline, rigsim, real TONE3000 VST3):**
  - The DI is one synthetic muted pluck (A, 110 Hz, −3 dBFS) at 1.0 s.
  - Each echo block is rendered in its lane alone, at mix 1, with the other echoes off and the
    DAW tails off, so the IR goes through TONE3000's own loader. The same lane is also rendered
    with the echo off.
  - The **first repeat** is the peak of the kernel that maps the echo-off render onto the wet
    one (regularised deconvolution). That peak is the first repeat because it has unit gain,
    feedback is under 1, and any reverb sits at least 6 dB under it.
  - Loudness: each preset with that echo's footswitch on (real mix, DAW tails as built), and
    each preset as loaded, both on the bench DI (`di-ref.wav`, exact window).
- **Result, first repeat (ms after the dry note):**

| Echo | delay_ms | before | after |
|---|---|---|---|
| 24 delay-only blocks (16 presets) | 300-550 | **0.02-0.29** | delay_ms **+0.02 … +0.50** |
| Maiden Heavy "Evil" L/R | 375 | 375.00 | 375.00 |
| Maiden Heavy "Madness" L/R | 415 | 415.00 | 415.00 |
| U2 Streets / Is This Love / Rule the World / Hysteria Clean | 531, 357 / 489 / 357 / 421 | on time | on time, IR byte-identical |

  The small positive offset is the BBD low-pass's group delay. Every block is inside ±2 ms (the
  largest is Purple Rain's 300.31, 300.50 on a repeat run, with its 2.8 kHz cutoff). A second
  full after-run matched the first within 0.3 ms and 0.03 LUFS. Maiden Clean's and the
  Acoustic's hall is louder than its repeat, so their kernel peak is the reverb (142.6 /
  131-144 ms). Their IRs are byte-identical too.
- **Fix:** `analog_echo` sets sample 0 of a delay-only IR to `ECHO_TRIM_GUARD` = −79 dBFS.
  - In 24-bit that's code 941, which reads back as 1.1218e-4 (≥ 1e-4).
  - It's **78.1 dB under the first repeat's peak** (−0.9 dBFS) and adds 1.3e-8 to the file's
    energy, so TONE3000's normalisation gain is unchanged.
  - Echoes with a reverb are untouched: their sha1s match.
  - Trimmed lengths were already 1.28-3.85 s, so no echo crosses TONE3000's 1.0 s cab/reverb
    line: no pad change.
  - `tone3000_ir`, the DAW-tail kernel, applies the same trim, so a delay-only echo moved to
    the DAW later keeps its delay too (`daw_first_ms` in the CSV).
  - rigsim's block and result caches now key on the guard.
- **Result, loudness:**
  - **As loaded**, 22 of 23 presets with an echo are within 0.03 dB (IRs identical or the
    echo off at rest). Radiohead lost 1.62 dB (R −2.1, L −0.3). Its always-on 440 ms wash had
    summed its first repeat onto every note.
    - Re-levelled in tone.csv: `r_amp_db` −10.3 → −8.2. Now −14.03 LUFS against −13.97, with L
      and R within 0.08 dB of before.
  - **With a delay footswitched on**, the 16 presets now read 1.6-2.5 dB quieter (for example,
    Van Halen I −12.81 → −14.84, This Charming Man −14.02 → −15.74).
    - The old number included the first repeat landing coherently on the dry note, which the
      BBD pulse's low-frequency gain made loud.
    - The delay-on states now sit 0.5-0.9 dB under the −14 LUFS rest level. That's the intended
      balance, so they're not re-levelled.
- **Not measured:** the live rig (the owner's instrument; offline only). Rendering CC moves after
  a preset loads isn't simulated, so the footswitched states were built by enabling the blocks.
- **Conclusion:** the trim is absolute at −80 dBFS on raw file samples. One −79 dBFS sample at
  the start of a delay-only echo IR restores every delay to within 0.5 ms of `delay_ms`, with
  nothing audible added.

## D27 — Bank 5 (80s Leads) levels, and an amp for an undocumented solo

*Data:* `80s-leads-levels.csv` (rigsim `--exact`, after the trims).

- **Question:** what `out_db` puts the five lead presets (PC 23-27) at the heavies' -14 LUFS, does
  SW8 BOOST jump the level, and which Fender Twin capture stands in for Neal Schon's undocumented
  Escape amp on the Who's Crying Now outro solo?
- **Hypothesis:** captures carry loudness metadata, so trims stay under ~6 dB; a TS9 clean push
  (D0 L10) changes level by about 1 dB but lowers the crest (more compression).
- **Method:** `uv run rigsim.py @80s-leads --exact --before none` (D19's DI bench, offline),
  untrimmed, then with tone.csv `out_db` trims. The same with a `--sheet` that flips every
  preset's `boost_on`. For Who's Crying Now, six 1971 Twin captures and mics rendered side by side
  (temporary rigs/9x files, deleted).
- **Result, untrimmed:** -15.5 (Puppets) to -20.3 LUFS (Crazy Train). Trims +3.9, +3.2, +6.3,
  +1.5, +2.5 dB. **Trimmed:** -13.95 to -14.02 LUFS, peaks -2.7 to -6.5 dBFS.
- **SW8:** toggling the boost moves the level -1.4 (Who's Crying Now, on at load, so pressing it
  turns it off) to +0.9 dB (Crazy Train). No jumps. Who's Crying Now's crest falls from 15.0 to
  13.0 dB with the push, which is why the boost is on at load for that solo.
- **Twin pick:** the 1971 Twin `6106` captures all sit dark into the Twin's own Oxford 12T6
  speakers (2-5 kHz -11 to -17 dB of band energy, vs -4 to -8 for the Marshall presets): the
  cap-edge SM57 (`55642`) is the brightest of three SM57 positions and the C414 cone is darkest.
  A JBL D120 Twin IR (`33532`) changed the 2-5 kHz band by under 3 dB, so the darkness is the
  cranked amp's (V10, Treble 7), not the IR. Cranked Norm (`419003`, V10) + TS9 was kept: the
  plain amp turned all the way up, with a pedal in front. "Driven" (V8, crest 12.5 dB) and
  "V1 pulled" (crest 12.2 dB) saturate about as much, but V1-pulled is a mod nobody ties to
  Schon, and the source says only "a Fender Twin". Not compared by ear.
- **Not measured:** live, on the rig (the owner may be playing; the coordinator builds after
  merge), and by ear. The DAW chorus (SW7) isn't simulated. The dual presets (Puppets, Eruption)
  read about 3 dB louder on the right, as every dual preset in the rig does on this bench.

## D28 — Bank 6 (Legends) levels, its stereo balance, and a phaser as the Uni-Vibe

*Data:* `legends-levels.csv` (rigsim `--exact`, after the trims).

- **Question:** what `out_db` (and right-chain trims) puts the five Legends presets (PC 28-32) at
  the heavies' -14 LUFS with both sides of the two dual rigs level? Does SW8 jump the level? And
  with no Uni-Vibe LV2 installed, what can SW7 VIBE be?
- **Hypothesis:** captures from different capturers differ by up to ~10 dB, so the dual rigs need
  a right-chain trim before the fader; boosts move the level about 1 dB (D27).
- **Method:** `uv run rigsim.py @legends --exact --before none` (D19's DI bench, offline),
  untrimmed, then with tone.csv `out_db`, `r_amp_db` / `r_cab_db` trims, in three passes. The same
  with a `--sheet` that flips every preset's `boost_on`. The plugin scan: the LV2 manifests in
  ~/.lv2, /usr/lib/lv2 and /usr/lib64/lv2 (lv2ls isn't installed).
- **Result, untrimmed:** -14.0 (Bohemian Rhapsody) to -4.3 LUFS (Whole Lotta Love). The dual
  rigs were lopsided: Pride and Joy's Dumble (right) played 8.9 dB over the Vibroverb (left), and
  Back in Black's Angus DI chain (right) 13.3 dB under Malcolm's full-rig capture (left).
- **Trims:** Pride and Joy `r_amp_db` -11.5, `out_db` +1.5; Voodoo Child `out_db` -1.2 with
  `eq_3k5` -2 / `eq_8k` -3 (the JTM45/100 + germanium fuzz read 1874 Hz centroid, the brightest of
  the bank); Bohemian Rhapsody +0.1; Whole Lotta Love -14.5; Back in Black `r_cab_db` +10.5,
  `out_db` -9.3. **Trimmed:** -13.9 to -14.0 LUFS, peaks -3.5 to -5.9 dBFS, L/R within 0.9 LU
  (Pride and Joy, panned 20/80) and 0.1 LU (Back in Black, hard panned).
- **SW8:** flipping `boost_on` moves the level -0.1 (Pride and Joy: the TS9 on at load, so
  pressing it takes it off) to +0.7 dB (Voodoo Child). Bohemian Rhapsody's treble booster (on at
  load) is the biggest tone move: off, the centroid falls from 1077 to 675 Hz and 2-5 kHz by 3.8 dB.
- **VIBE:** no gx_univibe or gx_vibe is installed. The candidates were LSP Phaser Stereo, GxPhaser
  (one speed knob, no depth or stage count) and GxTubeVibrato (pitch vibrato only). LSP Phaser was
  picked: four all-pass stages like the Uni-Vibe's four photocells, sine LFO, all stages in phase
  with staggered sweeps (150 Hz-2 kHz, overlap 60 %), no feedback, and its `Depth` port blends
  dry and all-pass inside the plugin (1 = deepest notches, the Uni-Vibe's Chorus mode). It sits
  before the heavy TONE3000 (Uni-Vibe -> Marshall), bypassed, on CC 92, with per-song rate / depth
  / mix on CC 93-95 after the PC (`qtractor_rig.vibe_ccs`).
- **Not measured:** live, on the rig (the coordinator builds after merge), by ear, and the vibe
  at all: pedalboard can't host LV2, so rigsim doesn't render it (as for the chorus). The vibe
  port mapping (CC -> port, linear over each port's range) is the chorus's, tested in
  `test_router.py`, not heard. The out-of-phase Tri-Sonic pre-EQ (Bohemian Rhapsody) is an
  estimate. Whole Lotta Love's Super Beatle and Pride and Joy's Dumbleland have no captures:
  stand-ins, noted in the presets.

## D29 — Voicing the rig for the owner's JP70: pickup voicings, low B, Eb opt-in

*Data:* `pickup-model.csv` (`pickup_voicing.py`: the LCR pickup model and its band fits),
`voicing-check.csv` (`voicing_check.py`: each voicing through four presets, relative to no
pre-EQ), `jp70-low-b.csv` (`palm_lowb.py` over `palm_boom.py` runs: the owner's palm take at
tight_db 0/−3/−6/−9 on 24 gain presets, the synthetic equal-input sweep at 0/−6 and a post-EQ
what-if on seven), `jp70-levels-voiced.csv` (rigsim `--exact` after the level loop,
`level_loop.py`).

- **Question:** every preset is played on one guitar, the owner's Sterling by Music Man JP70
  (seven strings, B E A D G B E, 25.5"). Nine presets had a hand-placed `eq_pre`, each placed a
  little differently. What should each preset's pre-model EQ be for the pickup on its record?
  Does the low B need tightening into the gain amps? And how do Eb songs get their record pitch?
- **The guitar** (cited in `rigs/README.md`):
  - Pickups: "HH", 3-way toggle, one volume and one tone, no coil split and no piezo (Sterling's
    spec page and control diagram:
    <https://sterlingbymusicman.com/products/john-petrucci-jp70-stealth-black-guitar>,
    <https://sterlingbymusicman.com/cdn/shop/files/JP70-cfd-0326.pdf>).
  - Sterling names no pickup model. Retailers list "Sterling by Music Man humbuckers"
    (Andertons) with ceramic magnets (Greentoe, zZounds).
  - DC resistance, measured on two used JP70s by Chicago Music Exchange: bridge 17.97 / 18.39 kΩ,
    neck 10.17 / 10.33 kΩ. That is a hot bridge and a moderate neck.
  - The plain JP70 has no DiMarzios. Those are on the JP70D and the JP157DFM.
- **Hypothesis:**
  - A pickup is a resonant low-pass (coil inductance against cable capacitance), so the gap
    between the JP70 and a record's pickup is mostly above 1.5 kHz, and the old curve's
    −3 dB at 100 Hz was a stand-in for that.
  - A pre-amp low shelf tightens B1 into a gain amp.
- **Method:**
  - **Voicing curves:** the lumped model in `pickup_voicing.py`, with published inductances:
    Strat 1.8–2.5 H (Planet Z), about 2 H (Blackstone Appliances), P-90 about 6 H (Blackstone),
    PAF 3.2–4.6 H (Planet Z), Filter'Tron 1.4–1.8 H (TV Jones, per a forum post), and the
    JP70 bridge at about 8 H, estimated from its 18 kΩ. The model fits the gap to the six
    bands, caps each band at ±6 dB, and offsets the curve so it is loudness-neutral.
  - **Voicing check:** `voicing_check.py` renders `di-ref.wav` with each voicing on Rule the
    World (clean), Comfortably Numb (fuzz, full rig), Satan 50 Modern (high gain) and Maiden
    Acoustic.
  - **Low B:** `palm_boom.py` over the owner's take (`di-palm-b.wav`, 76 events; low notes
    B1/C#2 against E2/F#2/G#2/A2, palm events over −25 dBFS input) and the synthetic
    equal-input sweep. The tone.csv `tight_db` column cuts the amp's pre-model 100 Hz shelf.
  - **Eb:** `pitch_st` −1 rendered on Pride and Joy through the palm take, and the notes
    re-detected.
- **Result, model:**
  - The JP70 bridge resonates at 2.0 kHz, the neck at 2.8 kHz, a Strat at 4.1 kHz, a P-90 at
    2.4 kHz and a Filter'Tron at 5.1 kHz.
  - Against the bridge, a single coil is +8.9 dB at 3.5 kHz and +13.7 dB at 8 kHz, and within
    0.4 dB below 650 Hz. Against the neck, it is +0.7 and +7.8 dB.
  - Uncapped fits reach +30 dB at 8 kHz, so the cap is necessary.
  - The model leaves out eddy-current damping and the humbucker's two-coil comb (about −2 dB at
    1.6 kHz and −3 to −6 dB at 3.5 kHz on the wound strings, by the coil spacing). Both widen
    the gap, so the capped curves are conservative.
- **Result, voicings** (`tone3000.VOICINGS`, dB at 100/250/650/1.6k/3.5k/8k; the rendered
  numbers are relative to no pre-EQ, on Rule the World through `di-ref.wav`):

  | voicing | curve | LUFS | low<250 | 2–5k | centroid |
  |---|---|---|---|---|---|
  | single-coil | −2 −2 −1.5 0 +4 +4 | −0.47 | −0.7 | +3.2 | +271 Hz |
  | p90 | −1.5 −1 0 +1 +1.5 −0.5 | +0.21 | −0.8 | +1.2 | +134 Hz |
  | filtertron | −2 −2 −1 +0.5 +4 +5 | −0.14 | −1.0 | +3.1 | +281 Hz |
  | piezo (on Maiden Acoustic) | −6 −4 −1 +3 +6 +6 | +0.36 | −2.4 | +2.0 | +338 Hz |
  | old single-coil | −3 −2.5 0 +1.5 +3 +2 | +0.28 | −1.8 | +2.5 | +280 Hz |

  - **Satan 50 Modern** moves under 0.2 dB with any voicing: the amp compresses it.
  - **Comfortably Numb** with the voicing on the Hiwatt, after the Big Muff: +2.0 dB and +790 Hz
    of centroid. Moved in front of the fuzz (`voicing_block` drive): −13.9 LUFS, +70 Hz.
  - **Piezo** keeps the acoustic's own curve, so Maiden Acoustic is unchanged (−15.0 LUFS).
- **Audit** (the record's guitar, then the voicing): every preset now names its `voicing`.
  - **humbucker:** Maiden ×3 (Murray's Strat with Hot Rails or DiMarzio humbuckers, Smith and
    Gers on humbuckers), the Van Halen presets, Hysteria, Nirvana (Super Distortion), Djent,
    Satan ×4, Stormblade, Sweet Child, Crazy Train, Master of Puppets, Eruption and Whole Lotta
    Love.
  - **single-coil:** U2 (the Edge's '73 Strat), Comfortably Numb (the Black Strat, on the Big
    Muff), Purple Rain (MadCat), Is This Love (Sykes' '61 Strat), Rule the World (Fender
    "The Strat"), Hysteria Clean (Tele), This Charming Man ('54 Tele), Pride and Joy (both
    amps), Voodoo Child (on the Fuzz Face) and Bohemian Rhapsody.
  - Bohemian Rhapsody keeps its explicit out-of-phase Tri-Sonic `eq_pre`.
  - **Split by side:** Pyromania (left humbucker, right single-coil for Clark's Tele layer),
    Radiohead (left humbucker, Jonny's Tele Plus bridge is a Lace Dually in series; right
    single-coil, Ed's Rickenbacker 360) and Back in Black (left filtertron, Malcolm's Jet
    Firebird bridge Filter'Tron; right humbucker, Angus's SG).
  - **p90:** Who's Crying Now. The Les Paul Pro Deluxe shipped with P-90s, and a bridge
    humbucker by 1981 rests on one forum post.
  - **Every Breath You Take stays humbucker:** Summers' Tele had a neck humbucker and a bridge
    single coil, and which one is on the record is undocumented.
  - **Hysteria Clean** moved its tone.csv post-EQ curve into the pre-model voicing.
- **Result, low B** (B1/C#2 minus E2–A2, in LU, then the fundamental's share in dB):
  - **Equal input (synthetic):** B1/C#2 come out under E2–A2 on all seven named presets: Maiden
    Heavy −2.5, Djent −3.4, Satan Full Rig −5.8, Satan 50 Modern −5.5, Satan 50 Low Tuned −1.7,
    Stormblade −4.0, Master of Puppets −3.4.
  - **The owner's take:** the low notes were picked 4.6 dB harder, and come out +2.0 / +3.0 /
    +2.2 / +3.3 / −0.2 / +1.9 / +0.6 LU over E2–A2 (Maiden Heavy, Low Tuned, Modern,
    Stormblade, Djent, Puppets, Full Rig). The amps compress the picking, and nothing in the
    rig adds boom.
  - **tight_db −6:** the fundamental's share falls up to 4 dB (Djent −4.0, Maiden −1.4), but
    the low notes' relative loudness rises on five of the seven (Satan 50 Modern +2.2 → +3.3,
    Puppets +1.9 → +3.1, Full Rig +0.6 → +1.8). The exceptions are Maiden Heavy (+2.0 → +1.7)
    and Djent (−0.2 → +0.1). Open low notes keep their body (60–200 Hz within ±1.3 dB).
  - **tight_db −9** goes further the same way. A post-model eq_100 of −3 moves the equal-input
    gap by at most 0.7 LU.
- **Result, Eb:** Pride and Joy with `pitch_st` −1 plays every note a semitone down (A2 110 →
  G#2 104 Hz, B1 61.5 → A#1 58 Hz) at −0.3 LU.
- **Levels:** the voiced presets were re-levelled in two passes (`level_loop.py`), all within
  0.15 LU of their D22 targets.
  - Heavies and leads at −14: Pyromania, Numb, Radiohead, Who's Crying Now, Pride and Joy,
    Voodoo Child, Back in Black and Maiden Heavy (−14.0 with tight_db −6).
  - Cleans at −15: U2, Purple Rain, Is This Love, Rule the World, Hysteria Clean and This
    Charming Man. The new single-coil curve played these 0.7–0.9 dB under the old one.
- **Conclusion:**
  - **Voicing:** a preset names its record's pickup, and the builder voices the amp's input.
    Explicit `eq_pre` overrides stay possible (rigs/README.md "Voicing, low B and tuning").
  - **Low B:** the gain presets don't need tightening at equal input. The pre-amp shelf is a
    weak lever on high-gain captures, because their low end comes from the capture and the cab
    after the amp (D23). So only Maiden Heavy, the D23 complaint, gets tight_db −6, where it
    helped on both measures. The rest stay at 0, and the column is there for tuning by ear.
  - **Eb:** opt-in per preset (`pitch_st` −1) or for all six `eb` songs (the `@eb` row), off by
    default. This Charming Man's opt-in is +2.
- **Not measured:**
  - Anything live or by ear: no build ran, the coordinator builds after merge.
  - The pitch shifter's latency (the plugin's documented 11–31 ms).
  - The JP70's inductance, which is estimated from DCR. The other pickups' figures are
    published typicals, not the record guitars.
  - Which JP70 pickup the DI WAVs used.
  - The voicings model pickup EQ but not output level: a single coil would also drive an amp
    about 6 dB less than the 18 kΩ bridge, and no preset's `in_db` was changed for that.
  - Every Breath's tuning (the record is in Ab; how Summers got there is disputed), Photograph
    (about 50 cents flat per one analysis, left alone), and Murray's and Smith's exact 1982
    guitars.

## D30 — "Everything is so over the top reverb wise": the house wet ratio, and DAW tails without their mix

*Data:* `verb-before.csv` (as on main: the designed wet ratio, and the live rig's before this
fix), `verb-after.csv` (this branch), `verb-levels.csv` (rigsim `--exact` after the level loop).
Script: `verb_ratio.py`.

- **Question:** the owner hears too much room on everything except Back in Black ("it eats up a
  lot of the sound"). How much always-on reverb does each preset play, and how do we bring all of
  them to Back in Black's level without touching the rest of each tone?
- **Hypothesis:** the presets' mixes (0.1–0.4 of long 480L/EMT plates and chambers) are wetter
  than Back in Black's 0.1 Small Wood Room. One dB knob per preset, calibrated by measurement,
  brings them to its level.
- **Method:**
  - **Wet ratio:** 10·log10(E(as loaded − dry) / E(dry)), energies summed over L and R over the
    whole render. Each preset renders in rigsim's engine (TONE3000, then the DAW tail stages, no
    limiter) through `di-ref.wav` plus 3 s of silence.
  - **Dry:** every always-on reverb is bypassed. Ambience IRs are off. An echo on at load loses
    its summed `reverb`, and a reverb-only echo is switched off.
  - **Echo + reverb blocks:** TONE3000 normalises each IR to unit energy, so the echo-only block
    plays its repeats 12–16 dB louder than they sit in the as-loaded block. A third render with
    the echo off ("thru") lets the dry be rebuilt with the repeats at their as-loaded level
    (linear chain after the block; per lane on split rigs). So the ratio counts the reverb alone.
  - **Wobble:** spread and align wobble are switched off for both renders, for the measurement
    only. Run-to-run spread is ±0.3 dB on most presets and up to ±0.5 dB on Hysteria Clean and
    This Charming Man. Back in Black read −12.54 to −12.68 dB.
  - **Tail:** `tail30_s` is the time from the DI's end (it stops mid-note) until the 50 ms level
    falls 30 dB under the program's mean. `rt60_s` is a Schroeder T20 × 3 of the same decay.
  - **Live before:** the same render with each DAW tail stage as the live rig played it (see
    the finding below).
- **Finding, the cause:** the DAW tail kernels never carried their mix.
  - D25 moved every long always-on reverb to x42 zeroconvolv: 13 convolvers, 16 presets. The
    design was kernel × mix, Dry = 1 − mix, Wet = 0 dB. `qtractor_rig.build_tails` wrote
    TONE3000's unit-energy kernel without the mix.
  - The files in `~/Music/fcb-rig/tails/` read 0.00 dB energy on every kernel, with Wet
    Signal Level 0.0 in `rig.qtr`. So every moved reverb played 1/mix too loud: +20 dB at mix
    0.1, +16.5 dB at 0.15, +12 dB at 0.25.
  - rigsim applied the mix itself, so D25's offline equivalence passed and no level run saw it.
  - Back in Black's Small Wood Room is under 1.0 s after the trim. It never moved to the DAW,
    so it was the one room that played as designed.
  - **Fix:** `qtractor_rig.tail_wav` scales each kernel by its mix.
- **Finding, the knob:** an echo's `reverb.level_db` is a weak reverb control. The summed reverb
  carries most of the IR's energy (file energy +16 to +22 dB, the echo alone +2 to +6 dB). After
  TONE3000's normalisation, `level_db` moves the echo repeats more than the reverb.
  - `verb_db` (tone.csv, add, dB) therefore scales:
    - an ambience IR or a reverb-only echo by its mix, as a wet:dry ratio;
    - an echo on at load by `level_db` plus a mix rescale that holds the repeats
      (`tone3000.apply_verb`).
  - The DAW tails take the scaled mix.
- **Result:** wet ratio in dB. Back in Black, the house level, is **−12.68 dB**: its room plays
  12.7 dB under the dry sound.
  - *live before* is what the rig played on main.
  - *designed before* is main's presets with the kernel fix.
  - *after* is this branch, re-levelled.
  - The table skips seven presets with no always-on reverb (Nirvana, Djent, the four Satans,
    Stormblade).

| PC | preset | live before | designed before | after | after − BiB | verb_db | out_db | tail30 s before → after |
|---|---|---|---|---|---|---|---|---|
| 0 | maiden-heavy | 5.81 | -13.51 | -13.51 | -0.83 | 0 | 0.8 | 0.65 → 0.4 |
| 1 | maiden-clean | 12.47 | -8.57 | -11.31 | +1.37 | -3 | 0 → -0.3 | 1.55 → 0.8 |
| 2 | maiden-acoustic | -8.76 | -8.76 | -11.54 | +1.14 | -3.5 | 0 → -0.5 | 0.2 → 0.15 |
| 3 | van-halen-1 | -2.17 | -2.17 | -12.04 | +0.64 | -13 | 3.8 → 4 | 0.45 → 0.35 |
| 4 | van-halen-1984 | -12.95 | -12.95 | -12.95 | -0.27 | 0 | 1.7 | 0.2 → 0.2 |
| 5 | def-leppard-pyromania | 2.25 | -12.36 | -12.36 | +0.32 | 0 | 1.1 | 1.4 → 0.75 |
| 6 | def-leppard-hysteria | 2.44 | -12.24 | -12.24 | +0.44 | 0 | -14 | 1.5 → 0.85 |
| 7 | u2-streets | 6.67 | 6.67 | -11.71 | +0.97 | -15 | -4.2 → -0.7 | 1.55 → 0.95 |
| 8 | comfortably-numb | 3.16 | -7.19 | -12.03 | +0.65 | -6 | -2 → -2.7 | 1.6 → 0.95 |
| 9 | radiohead | -3.49 | -3.49 | -11.92 | +0.76 | -10 | -2.9 → -2.4 | 1.35 → 1.35 |
| 12 | purple-rain | 3.08 | -5.73 | -11.58 | +1.10 | -7.5 | -0.8 → -1.7 | 1.8 → 1.2 |
| 18 | is-this-love | -4.68 | -4.68 | -12.05 | +0.63 | -6.5 | 8.9 → 8.7 | 1.45 → 1.15 |
| 19 | rule-the-world | -12.58 | -13.03 | -13.03 | -0.35 | 0 | 11.7 | 0.9 → 0.9 |
| 20 | every-breath | 2.43 | -14.08 | -13.8 | -1.12 | 0 | -0.3 | 1.55 → 0.8 |
| 21 | hysteria-clean | -10.81 | -10.98 | -12.17 | +0.51 | -1 | -9.3 → -9.5 | 0.95 → 0.95 |
| 22 | this-charming-man | 9.82 | -6.2 | -12.09 | +0.59 | -7 | 13.1 | 1.35 → 1.1 |
| 23 | whos-crying-now | 2.59 | -7.78 | -12.2 | +0.48 | -5.5 | 6.1 → 5.6 | 2.0 → 1.55 |
| 24 | sweet-child | 2.32 | -15.71 | -13.06 | -0.38 | 3 | 3.2 → 3.4 | 1.4 → 0.75 |
| 25 | crazy-train | 5.99 | -9.84 | -12.45 | +0.23 | -3 | 6.3 → 6.1 | 0.65 → 0.5 |
| 26 | master-of-puppets | -15.58 | -15.58 | -12.86 | -0.18 | 3 | 1.5 → 1.7 | 0.2 → 0.25 |
| 27 | eruption | -2.01 | -2.01 | -11.81 | +0.87 | -13 | 4.4 → 4.8 | 1.0 → 0.9 |
| 28 | pride-and-joy | 2.96 | -13.58 | -13.58 | -0.90 | 0 | 1.5 | 1.7 → 0.85 |
| 29 | voodoo-child | 2.86 | -13.68 | -13.68 | -1.00 | 0 | -1.4 | 1.65 → 0.9 |
| 30 | bohemian-rhapsody | 3.13 | -11.63 | -11.63 | +1.05 | 0 | 0.1 | 1.6 → 1.0 |
| 31 | whole-lotta-love | 5.82 | -9.89 | -12.49 | +0.19 | -3 | -14.5 → -14.7 | 0.65 → 0.45 |
| 32 | back-in-black | -12.68 | -12.68 | -12.68 | +0.00 | 0 | -9.3 | 0.2 → 0.2 |

  - **Live before:** 16 presets ran at +2 to +12.5 dB, that is 15–25 dB over Back in Black.
  - **Designed before:** U2, Van Halen I, Eruption, Radiohead and Is This Love were 8–19 dB over
    the house level. Sweet Child and Master of Puppets were 3 dB under it.
  - **After:** every preset is within −1.1 … +1.4 dB of the house level.
    - Seven presets needed only the kernel fix (verb_db 0): Maiden Heavy, Pyromania,
      Hysteria, Every Breath, Pride and Joy, Voodoo Child and Bohemian Rhapsody.
    - Sweet Child and Puppets got +3 dB.
    - Cleans and the acoustic sit at +0.5 … +1.4, inside ±1.5, so none needed the +2 dB clean
      allowance or a note.
  - **Tails:** `tail30_s` is 0.15–1.55 s, against 0.2 s for Back in Black. The long tails are the
    EMT and 480L plates (RT60 about 2.8–3.3 s). At the house ratio they decay under −30 dB within
    1.2 s, except Who's Crying Now (1.55 s, its always-on 500 ms echo) and Radiohead (1.35 s).
    No `trim_seconds` was shortened.
- **Levels:** every changed preset was re-levelled to its D22 target with `level_loop.py`, within
  0.15 LU.
  - Less reverb made most presets louder: mix down means dry (1 − mix) up.
  - U2 needed +3.5 dB of fader, because its echo's reverb had been most of its loudness.
- **Conclusion:**
  - The owner's "over the top" was a D25 build bug: the DAW tails ran 12–20 dB hot. Back in
    Black, the one preset that kept its room inside TONE3000, was the only one that sounded right.
  - With the kernel fix and `verb_db`, every preset now plays its room at Back in Black's wet
    ratio ±1.5 dB, measured one way.
  - `verb_db` with `drier`, `wetter` and `roomier` moves every always-on reverb of a preset
    together.
- **Not measured, or simulated:**
  - Nothing was built or heard live: the coordinator builds after merge. The fix changes the
    kernel files' names, so `qtractor_rig.py build` writes new ones.
  - The "live before" column models zeroconvolv as a plain convolution with the documented
    Dry/Wet. It is not a capture of the rig.
  - The audition files: `~/Music/fcb-rig/audition/verb-<maiden-clean|maiden-acoustic|whos-crying-now|is-this-love|pride-and-joy|back-in-black>-<old|new>.wav`.
    `old` is the live rig before this fix. Both are the DI plus a 3 s tail, wobble off, through
    rigsim's −1 dBFS limiter stand-in.
  - The split-lane echo correction treats U2's hard-panned lanes as separate channels. Its
    spread, enabled in the preset, cross-feeds a little.
  - Footswitched echoes (80s SW9, Maiden SW8/SW9) keep their reverb as written, by design.

## D31 — Maiden Clean and Acoustic rebuilt: a capture that distorted, and a clean that wasn't

- **Question:** the owner: "bank 0 preset 4 sounds a bit distorted … 3 isn't that nice of a clean", then "they both sound awful so start over", "I really like fender strat clean sounds". SW3 should sound like the Revelations / Infinite Dreams cleans, SW4 like the 2 A.M. acoustic. Where does the distortion come from, and which free captures stay clean under a hot JP70?
- **Hypothesis:** both presets break up inside TONE3000 at the guitar's real level. Loudness can't show that (both rendered -15 LUFS with the limiter idle), so measure harmonics.
- **Method:** `thd_bench.py`: stepped sines at 110 and 330 Hz, -36 to -3 dBFS, through the real engine, with one stage removed at a time; THD = harmonics 2-8 over the fundamental. The DI peaks at -1.3 dBFS, RMS -22. `clean_screen.py` screened 15 clean chains, 12 Strat-voiced Fender chains and 17 acoustic chains. `comp_screen.py` tried 14 compressor captures in slot 1. Records: a research agent's source list and ToneMirror's pages, both in the preset JSONs. No recording was analysed or heard by the agent, and the catalog has no capture of these rigs, so "sounds like the record" stays the owner's call: `maiden_candidates.py` renders the alternatives to `~/Music/fcb-rig/audition/d31-*.wav`. `clean_live.py` proves the chorus on the live session. `clean_cost.py`, `callback_cost.py` and `slim_null.py` cover CPU and A2 size.
- **Result (distortion, THD dB at -12 dBFS input, 110 / 330 Hz):**

| Preset | Before | After |
|---|---|---|
| Maiden Clean | -11.8 / -11.9 | -39 / -33 |
| Maiden Acoustic | -6.1 / -3.2 | -41 / -32 |

  - Removing the old acoustic's "piezo to Rode" NAM capture took it from -6.1 / -3.2 to -38.4 / -21.6 (`d31-thd-before.csv`): that capture was the distortion. Its replacement is two linear body IRs behind the compressor.
  - The old clean's two 1970s Marshalls were at -11 from -12 dBFS up: breakup, not clean. Padded 12-18 dB they still measured -20 to -27 at 330 Hz (`d31-clean-screen.csv`), and a JCM800 clean setting padded 10 dB under a Strat neck voicing -27 (audition C), so a rolled-back Marshall is an audition option only.
  - Strat-voiced Fender Twins, before any compressor: -40 to -49 (`d31-strat-screen.csv`). The new clean, compressor included, is the table's figure: 1971 Twin normal left, bright right, with the Diamond compressor and the DAW's new Clean Chorus.
- **Result (loudness and reverb, rigsim --exact):** Clean -15.1 LUFS, L/R -17.9/-17.8; Acoustic -15.0, -17.9/-17.8. Wet ratio against Back in Black's -12.68: Clean -12.29, Acoustic -13.81.
- **Result (limiter):** a clean Twin passes pick attacks that a driven Marshall flattens. Clean's pre-limiter peak is +6.7 dBFS, 2.47 % of the time over 0.5 dB of reduction, 7.7 dB at most, against This Charming Man's +6.6 and 7.6 dB and Rule the World's +4.7 and 5.7. No compressor capture moved that peak (`d31-comp-screen.csv`: +7.76 to +7.87 with or without one), so the limit is still catching hard picks. The DI is hard-picked and the DAW chorus isn't in that figure; with a numpy stand-in of the chorus the audition measures 1.11 % and 3.9 dB.
- **Result (live, Qtractor, speakers unlinked, `d31-live.csv`):** a steady 220 Hz tone's envelope swing was 7.46 dB on SW3, 2.67 on SW4, 6.29 back on SW3. SW4's take stays within ±0.3 dB in 200 ms windows, so its chorus is off and the 2.67 is the metric's short window. Rig Print peaks at -1.0 dBFS on both. The takes came out short (2.8 s of the 8 s asked, 6 s of 16), reason unknown; the swing and peak figures are from what was recorded.
- **Result (xruns, not a verdict):** Dota 2 was running at 167 % CPU, so this run says nothing about the presets on an idle machine: Maiden Clean/Acoustic 3632-6908 xruns/min, and the unchanged 80s cleans up to 7380, nine of ten rows at 2925 or more, under the same load (`xrun-bench-d31.csv`). The same 80s cleans measured 0 xruns on an idle machine in D25.
- **Result (CPU, alternating old and new, same load, `d31-callback-ab.csv`, 3 rounds, median of each column):** Clean median 2.29 ms new, 2.10 old; p99 4.63 new, 6.78 old. Acoustic median 1.01 new, 3.36 old; p99 2.03 new, 4.65 old. Timing swings about 2x under this load.
- **Result (A2 size, `d31-slim-null.csv`):** slimSize 0.5 is sample-identical to 1.0 (null -150 dB), so 0.5 selects FULL. LITE (0) cost a median 0.24 ms in one noisy run, against 2.2 for FULL, but nulls at only -16 dB and raises THD at 330 Hz from -33 to -24. A block's `slim` field now sets this; no preset uses it.
- **Updates:** nothing to apply on 2026-11-06. TONE3000 v0.0.12 is the latest release and main's 11 newer commits are iOS only; `checkupdates` lists no pending package, and qtractor 1.6.4, lsp-plugins-lv2 1.2.35 and x42-plugins-lv2 20260908 match the repos.
- **Conclusion:** *hypothesis confirmed.* Both presets distorted inside the chain, and neither loudness nor the limiter showed it, so a clean preset now gets a THD check.
- **Not measured:** xruns with the machine idle; whether these match the records, which is the owner's ear; a real Strat DI, so the 12 dB pad and the Strat voicing are estimates. Chorus settings are estimates, because none are documented.

## D32 — Bank 7 (Dream Theater): Images and Words and Train of Thought, and songs on the clean instance

- **Question:** the owner: "a proper dream theater bank please with cleans and distortion... As I Am and Images and Words era". Which free captures match Petrucci's documented 1992 and 2003 rigs and stay clean under the JP70 where they should? And how does a song preset get the chorus switched on at load, when SW7's song chorus is a toggle that starts off?
- **Hypothesis:** as in D31, most captures named "clean" break up under the hot JP70, so each clean needs a THD check. The Clean Chorus (D31) can serve a song if that song plays on the clean instance.
- **Method:** a research agent gathered the rigs, with sources in the preset JSONs. Images and Words is all six-string, standard E. In the studio the rig was a Mesa Quad Preamp into a 2:90, live a TriAxis, with a TC 2290 and a PCM70. As I Am used a Road King chosen for "a more saturated sound", one Rectifier 4x12 of V30s, "mostly dry". `screen.py` (new: a JSON list of candidate chains in, then THD, tone and limiter load, plus optional auditions) screened four rounds in `d32/`: I&W rhythm, I&W clean, ToT rhythm, and Road King cleans plus the TriAxis. `level_loop.py`, `verb_ratio.py`, `thd_bench.py` and `callback_cost.py` as in D29-D31; `audition.py` (new) renders the real presets.
- **Result (cleans, THD dB at -12 dBFS input, 110 / 330 Hz, `d32/dt-iw-clean.csv`, `d32/dt-round2.csv`):**
  - The IIC+ captures named "Clean", "80s Clean" and "Compressed Clean" measure -11 / -10, -11 / -10 and -15 / -15: breakup.
  - Road King Red Low measures -25 / -21 and Orange Low -26 / -17.
  - Clean ones: IIC+ "Yummy Clean" -50 / -41, JC-120 Ch1 Low -45 / -45.
  - The presets as built (`d32/thd-cleans.csv`): I&W Clean -35 / -38 with a `single-coil` voicing for the Ibanez's split inner coils; ToT Clean -48 / -41 after a 4 dB pad, because hard low notes broke it up at -6 dBFS input (-21 dB THD).
- **Result (captures that can't be used):** four catalog models return HTTP 400 on download: the Petrucci 90s IIC+ full rig, two Mark IV 1991 models, and the Road King II Ch1 Clean. The documented Road King's clean couldn't be used, so ToT Clean runs on a IIC+ clean, noted in its JSON.
- **Result (levels, rigsim --exact, `d32/levels.csv`):** I&W Clean -15.0, I&W Rhythm -14.0, I&W Lead -14.0, ToT Clean -15.1, As I Am -14.1 LUFS. I&W Rhythm's sides first came out 9.6 dB apart, because its TriAxis full rig runs hot; balanced with amp_db -4.8 / r_amp_db +4.8 to -17.0 / -17.0. Wet ratios against Back in Black's -12.68: -11.94, -14.12, -12.10, -13.52, -14.35. All are within 1.7 dB, after verb_db -6.5 and -5.2 on the two 2 s halls, which were 5-6.5 dB over. Limiter at 0 dB: I&W Clean 0.68 % of the time over 0.5 dB, 4.7 dB at most; ToT Clean 0.23 %, 1.6 dB; the three gain presets never.
- **Result (CPU, medians, a busy desktop, no game):** I&W Clean 0.88 ms, I&W Rhythm 1.05, As I Am 0.74, against Rule the World 0.74 in the same run.
- **Songs on the clean instance:** a song preset with `"instance": "clean"` (rig.CLEAN_SONGS) sends its PC on channel 1 and channel 2, CC 80 63, CC 81 127. GuitarMood keeps knowing the song by its channel-1 PC. `clean_chorus_ccs` switches the Clean Chorus on with the preset's settings, and `build_tails` builds its DAW tails for both instances. SW8/SW9 don't reach the clean instance, so GuitarMood shows them as empty slots there. The next heavy song's CC 81 0 brings the heavy rig back. Tests: `test_clean_songs_play_on_the_clean_instance`, and the screen-lighting test's empty-slot case.
- **Conclusion:** *hypothesis confirmed.* Six of the eight clean candidates that rendered broke up at the JP70's level, Mark IV clean (-24 / -13) included. The clean instance gives a song an always-on chorus without a new footswitch mode.
- **PC numbering (found at install):** the files first took PCs 34-38, leaving 33 to the generated Maiden Harmony, but load_rigs numbers generated presets after the last file (39), so `tone3000.py build` refused the gap at 33. The files moved to 33-37 (harmony 38), and `test_pcs_run_without_gaps` now catches a gap before build does; `tone3000.py check` doesn't.
- **Not measured:** the live rig. GuitarMood was running throughout, so nothing was installed or benched live, and the xrun bench on an idle machine (owed since D31) is still open. Whether these sound like the records is the owner's call; the auditions are `~/Music/fcb-rig/audition/d32-*.wav`. Chorus rates, delay times and EQ are estimates, because none are documented.

## D33 — The tuning buttons: TONE3000's pitch shifter is global, and only a rig start sets it

- **Question:** GuitarMood's TUNING buttons (PR #16) rewrote every preset's `pitchEnabled` / `pitchSemitones` and then reloaded each TONE3000 instance by hopping to another preset and back (a repeated PC doesn't reload, D5). Does that retune a running rig?
- **Hypothesis:** TONE3000 rereads the preset file on a Program Change (the claim in `tone3000.py tune --apply`), so the reload applies the new pitch.
- **Method:** live, by the owner: C (+1), then a rig restart, then C# (+2), then B (0). Each press saved the session before and after (SIGUSR1) and read every instance's state (`retune.instances`). Offline: the TONE3000 VST3 in pedalboard (`pitch_quantize.py`), a 220 Hz sine at `pitchSemitones` raw values a 7-bit CC can reach, the output pitch from an FFT peak (`pitch-quantize.csv`).
- **Result, live:** the presets on disk read +2 (all 39), and all six reload PCs ran, logged as `Loaded preset:` in order. After them every instance still read +1, the value it started with. On the B press the instances read +2 (the start value) with every preset at 0. The value moved only across a rig start, which builds each instance's state from its start preset (`qtractor_rig.tone3000_state`). TONE3000.md agrees: the shifter is global, an input stage before both chains. In the B run TONE3000 logged nothing after 11:02:30, so the log wait timed out (the owner's "timeout errors").
- **Result, offline:** the shifter rounds to the nearest semitone. A CC lands exactly: 58 / 61 / 63-64 / 66 / 69 = -2 / -1 / 0 / +1 / +2. The parameter is normalised (-24…24 st over 0…1).
- **Conclusion:** *hypothesis rejected.* No Program Change moves the pitch, so a retune restarts the rig (GuitarMood's `Engine._retune`: tone.csv + presets, `qtractor_rig.down` / `up`, the FCB router reconnects by itself, the playing switch is pressed again) and checks every instance in the saved session. A live CC path (`pitchSemitones` in each instance's MIDI map) would avoid the restart, and the CC values above would land. It still needs live answers: does a mapped bool (`pitchEnabled`) take CC 0 as off, or toggle on every 127? Does a PC re-apply its start values over it?
- **Not measured:** the restart path on the rig itself (tests fake it: `test_retune_restarts_the_rig_and_checks_it`), and the restart time. DAW toggles (wah, chorus, harmony, vibe) come back off, as on any start.

## D34 — Startup time: 26 s before Qtractor, nearly all of it building presets twice

- **Question:** GuitarMood took 26 s from launch to Qtractor starting (journal: launch 11:02:02, Qtractor 11:02:28; again 11:10:59 → 11:11:25), and a retune restart pays it again. Where does it go?
- **Method:** every pre-Qtractor step timed in-process, read-only, at nice 19 with the rig live (`startup-time.csv`), then cProfile of one build pass and of the imports.
- **Result:** 24 of 28 s were two full builds of all 39 presets: `qtractor_rig.build_tails` builds each to find its DAW tails, then `check_presets_match_tails` builds each again to compare. A build is pure-Python audio: `wav_read` one sample at a time (51 M `int.from_bytes` calls), `analog_echo`, `wav_write`, `reverb_tail`. Another 2.8 s was `load_rigs` at import: `_echo_scale` renders ten echo + reverb IRs per process (its lru_cache dies with the process).
- **Change:** `build_preset_and_tails` is cached on disk (`~/.cache/tone3000-rig/builds`), keyed by the rig as resolved (JSON + tone.csv), tone3000.py's source, `T3K_IR_TAIL_MAX_S` and local files' size + mtime; catalog captures are immutable by id. The preset is stored as T3KB bytes (tone3000.py runs as `__main__` and as a module). `_echo_scale` results persist in `echo-scale.json`, keyed the same way. `T3K_BUILD_CACHE=0` turns both off.
- **Result, after:** a hit is byte-identical to the build it stored (39/39 presets and tail stages); all 39 load in 0.11 s against 12.1 s to build; `load_rigs` resolves every preset identically with and without the cache. Before Qtractor: 27.9 s → 1.9 s warm, 17.3 s cold (the first start after editing tone3000.py; a tone.csv or JSON edit rebuilds only the presets it touches). The cache is ~72 MB, newest 400 files kept.
- **Not measured:** a full launch on the rig (Qtractor's own start and TONE3000's model loads, ~2 s in the journal and log). `tone3000.py build`, `tune` and rigsim share the cache, so their warm runs are faster too, but they weren't timed.

## D35 — As I Am on point, and its solo: measured against the record's guitar

- **Question:** the owner: As I Am "doesn't sound quite right", and they want the solo sound too. How far is the preset from the record, and what closes the gap?
- **References:** an AI-separated guitar stem of the album track (riff and verse 0:40-1:40; the uploader calls it "muddy", so only 250 Hz-6.3 kHz is scored) and a 50 s isolated solo, which lines up at 5:22 in the stem. The riff's lowest note is C2, so C standard, as the Songsterr track tunings say. Research (BOSS Users Group 2004, Music Player 2007): one Road King and one Rectifier 4x12 for everything, "mostly dry", effects added in the mix; tempo about 130 BPM; no settings, mics or delay times documented.
- **Method:** 1/3-octave long-term spectra, each normalised to its 100 Hz-8 kHz energy; error = RMS deviation over 250 Hz-6.3 kHz after removing the mean offset. Candidates go through `screen.py` on the owner's DI: 25 Road King mode × cab IR pairs (5 modes, 5 Rectifier/V30 IRs, a 2002 Rectifier SM57 pack among them), then an EQ grid on the best, then boosts in front of it against the solo. `as-i-am-match.csv`.
- **Result, rhythm:** the old left side (Orange High) was the honky one: +6.2 dB at 800 Hz, -4.0 at 2.5-4 kHz, error 3.65. The Red channel was closest of all 25 (2.62 into the same V30 SM57 IR); every candidate kept +2-6 dB at 800 Hz, so that part is the guitar and the mix, not the gear. +4 dB at 3.5 kHz on the cab (tone.csv eq_3k5) took it to 2.14 and closed the 2.5-4 kHz gap; a 650 Hz cut made it worse (it also cut the 500-630 Hz the record has). Now: Red High left, Red Hot-In right (a double, -2.8 dB on the right to balance), out_db 3.0: -14.0 LUFS.
- **Result, solo:** the TS9 D0 T6 L10 already on SW8 was the closest boost (1.92 alone; TS9 D3, an OD808 boost and no boost behind it; five newer captures wouldn't download, HTTP 400). The Road King Vintage Lead mode was far off (4.19). But the old SW8 + SW9 played -15.0 LUFS, quieter than the rhythm, while the record's solo sits ~3.5 dB over the riff in the stem.
- **Two builder findings:** (1) `build_block` returned an echo before applying `out_db`, so an echo's level trim was silently ignored; fixed. (2) A footswitched echo at mix 0.15 is no level stage: its out_db +3 did nothing and +7 jumped 6.9 dB. New `wet_db` echo option: dry + echoes in one IR (a unit impulse, the first echo `wet_db` under it) at mix 1, which scales like a cab. SW9 is now the solo delay *and* the lift: 462 ms (a quarter at 130 BPM), feedback 0.25, dark repeats (4.5 kHz), wet -14 dB, out_db +2. SW8 + SW9 = -11.0 LUFS, rhythm + 3 dB; error vs the solo 4.18 → 2.49. Also: rigsim's render cache key now includes tone3000.py's source, since a builder fix served the pre-fix render.
- **Not measured:** the live rig, the delay time (estimated from the tempo; the solo's echoes don't show in the onset autocorrelation, its fast lines mask them), and the stem's own colouring. Whether it sounds right is the owner's call.

## D36 — Recording the rig with OBS: a distorting desktop capture, and xrun bursts at 256

*Data:* `d36-obs-xruns.csv` (pw-top ERR deltas, live rig at quantum 256).

- **Question:** with OBS recording a webcam (Logitech BRIO, 720p60 MJPEG) and the desktop audio, the owner heard "a lot of clipping" on everything through the Scarlett (YouTube, mpv, the rig). Why, and what keeps a recording clean?
- **Method:** owner's ears for A/B, with pw-top ERR counts and float captures of the Scarlett sink monitor (overs, flat-tops, sample jumps). Ruled out in turn: digital level (no sample over 0 dBFS, flat factor 0 in the takes), the monitors (Output knob at half: still distorted), USB bandwidth (the BRIO shares the Scarlett's USB 2.0 hub chain, but streaming it at 720p60 with `ffmpeg -c copy`, the same alt setting 11, was clean).
- **Result, the distortion:** OBS open with the camera and no audio capture: clean. OBS's PulseAudio "Audio Output Capture" on the sink monitor: distorted. It runs as a 1200-frame stream against the rig's 256-frame graph; the sink's ERR rose while it ran (483 → 516). OBS's JACK Input Client linked from the sink monitor (pw-link; OBS never connects JACK ports itself) was clean, and its meter moves.
- **Result, the clicks:** what remained were bursts of Qtractor xruns at 256 while OBS ran: +32 in about 3 minutes, then 0 in the next 20 s (CSV). Qtractor's B/Q was 0.51 (2.7 ms of the 5.33 ms deadline) and the package reached 88 °C with OBS and Chromium alongside. As in L1, the bursts don't follow average load.
- **Conclusion:** record the rig through OBS's JACK source, never its PulseAudio capture. The owner chose quantum 512 (`qtractor_rig.QUANTUM`, about 5 ms more latency) over the bursts. The standalone and the benches stay at 256.
- **Result, 512 live:** before the restart, the running rig was forced to 512 with `pw-metadata -n settings 0 clock.force-quantum 512`, after +144 Qtractor xruns in about 5 minutes at 256 with OBS up. The next 20 s had 0 new ERR on Qtractor, the sink and the driver (`alsa_input.hw_USB_0`). Qtractor's B/Q was 0.44-0.46 (4.6-4.9 ms of the 10.67 ms deadline).
- **Not measured yet:** a long take at 512 with OBS recording; the round-trip latency at 512.

## D37 — A second guitar: profiles, a Guitar Match stage, and calibrating from live playing

*Data:* `d37-guitar-calibration.csv` (`guitar_calibration.py`: 4 simulated guitars × 7 reference/take pairings, the match found against the ideal one, and the level and tone left over after it).

- **Question:** the owner bought a Strandberg Boden Original N2.7: a seven-string with active Fishman POWR:D pickups (Ceramic VIII), Voice 1 "Dynamic" and Voice 2 "Precision" (higher output, tighter, more compressed) on a push/pull knob, and a 5-way switch whose positions 2 and 4 are single coils (Strandberg's POWR:D article; Thomann; Peach Guitars, cited in `rigs/guitars/`). Every preset was voiced and levelled on the JP70 (D29). How does another guitar get the rig's intended sound without 40 copies of the presets? And can it be calibrated from live playing instead of a static config?
- **Design:** one stage in front of the whole rig makes the plugged-in guitar hit the amps the way the JP70 does: **Guitar Match**, x42 fil4 (IIR, no latency) first on the Heavy track, so the heavy, clean and harmony rigs all hear it. It holds a level trim and six bands on TONE3000's EQ bands, ±6 dB each like the voicings. A guitar is a JSON profile (`guitars.py`): the repo ships the JP70 (flat) and the Boden with each voice. GuitarMood saves calibrated copies in `~/.config`, picks the active one, and moves the stage live through CC 108–114 (free on every map; 0.28 dB steps). `qtractor_rig.build` starts the session on the active guitar.
- **Hypothesis:** both differences can be measured from ordinary playing against a fingerprint of the JP70's DI takes. The level comes from how hard notes hit. The tone comes from the pickups' response, sampled at the harmonics of the notes both guitars played. (A first version compared 1/3-octave cells per register and was 4–6 dB off on the JP70 against itself, so it was rebuilt note for note.)
- **Method (`guitar_match.py`):** 171 ms frames, YIN pitch. For each note, the median level of each harmonic relative to its frame. Each harmonic search follows the last two harmonics' spacing, because the low B's 40th harmonic runs about 3 f0 sharp. Tone = a fit over the note pairs (same note, or a semitone off at half weight): difference = a per-note level + the six bands' response, so how hard each note was picked drops out. Level = the weighted median over shared notes of the per-note median attack (10 ms RMS, a rise of 9 dB in 60 ms), after the EQ's own level change. Only the JP70's DI exists, so other "guitars" are JP70 takes through a known response: an active pickup with no resonance and a Strat single coil (`pickup_voicing.py`'s LCR model, each against the JP70 bridge), and a six-band curve the stage can play exactly, each at a level offset. Ground truth is the untransformed take. "Level after" is its attack offset after the found match. "Tone after" is the 1/3-octave RMS difference, 100 Hz–6.3 kHz.
- **Result, level** (|attack offset| after the match, max over the 3 transformed guitars):
  - Against the shipped fingerprint (`ref+palm` = di-ref + di-palm-b, which is what GuitarMood uses), with a take like those: 0.5 dB, from 5.6–5.8 before.
  - The same take on both sides: 0.5 dB.
  - Different content: half B of di-ref against half A, 3.9 dB. Palm mutes against open playing, 7.7 dB, and open playing against palm mutes, 5.4 dB.
  - The attack level depends on technique, so a calibration is only as good as its likeness to the reference takes. GuitarMood asks for open strings, palm mutes and riffs, as in those takes.
- **Result, tone** (RMS dB left, mean over the transformed guitars):
  - Same phrase (di-ref on both sides): 3.13 → 1.57. The exactly playable six-band curve is recovered to 0.75 dB per band, and the LCR pickups to 2.2–2.4 dB, with the bands at the ±6 dB cap.
  - Palm on both sides: 3.15 → 3.13. Palm mutes have no harmonics above ~2 kHz to compare.
  - Different content makes it worse: half B against half A, 2.36 → 3.91, and palm against open, 2.35 → 4.46. The JP70 against itself got bands up to ±6 dB. Picking and muting move the harmonics more than the pickups do.
- **Conclusion:** *hypothesis half confirmed.*
  - The **level** is measured from playing and is the default calibration: GuitarMood's **Use level match**. Within 0.5 dB when the take resembles the reference takes.
  - The **tone** match needs the same phrase on both guitars, so it's opt-in. Calibrate the JP70 once and **Save as tone reference**; then a calibration of another guitar offers **Use level + tone**. Without a tone reference, the guitar keeps its own tone, so the Boden still sounds like a Boden.
  - Calibrating the JP70 itself measures today's input gain against the takes the presets were levelled on.
  - Not a continuous auto-gain: a stage that kept adapting would follow the picking and pump.
- **App:** `guitarmood/src/guitarmood/calibrate.py` records the guitar source with `pw-record` at the rig's quantum (512 frames; D36's distortion came from a 1200-frame stream). It reads the dry input, so the match on now doesn't skew it. It reports the level, the held peak (clip warning over −1 dBFS) and the note heard ten times a second, and stops after 30 s of playing, 120 s at most, or when you press **Done**. The GuitarMood panel (`GuitarPanel.qml`, key **G**) lists, picks, resets and deletes guitars, calibrates, and saves a result into the guitar or as a new one (another switch position or voice). Tests: `guitarmood/tests/test_guitars.py`, with synthetic plucks for pitch, same-phrase recovery and a full listen → measure → save run fed by a raw file.
- **Not measured:**
  - The real Boden: no take of it exists yet. Its shipped profiles are flat until the owner calibrates.
  - fil4's response against the model the fit uses (RBJ biquads at TONE3000's Q). The bells' bandwidth is set from that Q in octaves; the shelves keep fil4's default. Nothing was built or run live, because the owner's rig was up the whole time, so the stage's first run is the next GuitarMood start.
  - The CPU cost of fil4 (one IIR stage) and the capture on the live graph.
  - Whether `pw-record` at 512 frames stays clean alongside the rig.
  - The level's accuracy on independent content with enough notes. The halves were ~7 s of playing each, with few shared notes.

## D38 — Train of Thought gets its own rhythm and lead presets, and its own bank

*Data:* `d38/` — screen specs (`tot-rhythm*.json`, `tot-lead*.json`), screen.py's THD/tone rows
(`*-screen.csv`), spectral scores against the record (`*-score.csv`, `final-score.csv`,
`tot_score.py`), palm-mute rows (`palm-mono.csv`, `palm-rhythm.csv`, `palm-final.csv`,
`palm_screen.py` / `palm_boom.py`), levels (`levels.csv`), wet ratios (`verb-before.csv`,
`verb-after.csv`) and CPU (`callback-cost.csv`).

- **Question:** the owner: "I'm not happy with the Train of Thought patch. I need a better rhythm
  and a better lead sound." The ToT heavy patch was As I Am (D35): the Road King's Red channel,
  double-tracked, no boost, with the solo as SW8 + SW9 on the same amp. What rhythm is closest to
  the record and tighter on the owner's low B, and what dedicated lead is closer to the solo?
- **Research** (sources in the preset JSONs): one Road King Series I and a Rectifier 4x12 of V30s
  for everything, "mostly dry" (BOSS Users Group 2004, Music Player 2007). His tech names channels
  one and three with two clean, two rhythm and two lead presets (Equipboard; a later tour). Forum
  lore only: channel 4 Modern for rhythm, a lead mode for solos, "occasionally" a Tube Screamer-type
  pedal in front. No settings, mics or delay times are documented. This Dying Soul is a
  seven-string in standard B; As I Am, Honor Thy Father and In the Name of God are six-strings in
  C standard (unofficial).
- **Hypothesis:** a TS-style push in front of the Road King tightens the low B without moving the
  riff's spectrum away from the record, and a Road King lead mode with a boost scores closer to
  the solo than the rhythm amp with SW8 + SW9.
- **Method:** D35's references (the AI guitar stem's riff, 0:40-1:40, and the isolated solo) and
  scoring (1/3-octave LTAS, 250 Hz-6.3 kHz, mean offset removed), now `tot_score.py`, plus the
  5-10 kHz share ("fizz") and the 80-200 Hz share. Candidates through `screen.py` on `di-ref.wav`
  (mono chains). Low B: `palm_screen.py` (new: palm_boom.py's per-event measurement over screen.py
  candidates) and `palm_boom.py run` on the owner's palm take, summarised by `palm_lowb.py`.
  `level_loop.py`, `verb_ratio.py` and `callback_cost.py` as in D29-D32. Every render ran at nice
  19 with 2 jobs, because the owner's rig was live (`screen.py`, `level_loop.py` and
  `audition.py` gained `--jobs`; `audition.py` also `--sheet`).
- **Result, what could be screened:** the catalog's storage now answers HTTP 403 to model
  downloads, so only captures already in the local cache could render: of the Road King's 32
  modes, Red High, Red Hot-In, Red Vintage Lead, Orange High, Orange Recto-Tube, Orange Modern Lead
  and the two Low modes. The Zalt and Medium modes, the EL34 modes and the TS808 pack
  (106500) were skipped.
- **Result, rhythm** (riff error dB; fizz and low shares dB; `tot-rhythm-*.csv`):
  - 36 amp x boost pairs (Road King Red High / Hot-In / Orange High / Recto-Tube, three Dual
    Rectifiers; no boost, TS9 D0 T6 L10, Maxon OD808, Fortin 33, TS808 boost) and 9 other high-gain
    amps with the TS9 (Mark IV, Mark V, IIC+ x3, Mark VII, 5150, Dual Rectifier Rev G): the Road
    King Red channel stays closest (2.59 with any TS, 2.65 without, the next family 2.59 for the
    IIC+ Tight Rhythm and 3.0+ for the rest). With As I Am's +4 dB at 3.5 kHz on the cab, the
    TS9 versions tie As I Am (2.15-2.16): the score has a floor here, because the bench DI isn't
    the record's riff.
  - Palm-muted low notes (B1/C#2 against E2-A2): the fundamental's share falls with the TS9 and
    with tight_db, mono and as stereo builds (`palm-rhythm.csv`): no boost -22.2 dB, TS9 -22.9,
    + tight_db -3 -23.7, + tight_db -6 -24.7. in_db ±2 moved it 0.2 dB or less.
  - A 32-point EQ grid on the boosted Red channel: -2 dB at 650 Hz and 1.6 kHz with +4 at 3.5 kHz
    tied the best error (2.15) and had the least 800 Hz excess of the TS9 renders (+3.3 dB over
    the record against +4.2 flat; the TS9's mid hump), at +1 dB of fizz.
  - **ToT Rhythm as built** (TS9 always on, Red High left, Red Hot-In right at r_cab_db -3, V30
    SM57 with the grid's EQ, tight_db -3, `final-score.csv`, sides scored separately because a
    mono sum of the align wobble comb-filters): riff error 2.12 / 2.21 against As I Am's
    2.14 / 2.15; the low notes' fundamental share -23.5 against -21.8 dB (1.7 dB less boom) and
    their loudness against E2-A2 -0.4 against -1.5 LU (more even); fizz -23.5 / -24.0 against
    -25.0 / -24.9 dB, under the record riff's -22.9.
- **Result, lead** (solo error dB; `tot-lead-*.csv`):
  - 31 amp x boost pairs: the Mark IIC+ Creamy Lead was closest (1.42 with the OD808, 1.52 with
    no boost), then the Road King Orange Modern Lead (1.76 with the hot TS808, 1.77 with the TS9),
    then As I Am's solo chain (TS9 + Red High + 4 dB at 3.5 kHz, 1.92). The Red Vintage Lead mode
    was the farthest (4.1-5.0), as in D35.
  - A 48-point EQ grid on the Modern Lead: +2 dB at 3.5 kHz took it to 1.58 (hot TS808) and 1.61
    (OD808); trimming 8 kHz or adding 650 Hz / 1.6 kHz made it worse.
  - THD at 330 Hz, -12 dBFS input: Modern Lead + TS808 -7.2 dB against As I Am's solo chain -7.6
    (more saturated); Creamy Lead + OD808 -8.6.
  - **ToT Lead as built** (hot TS808 always on, Orange Modern Lead, V30 SM57 +2 dB at 3.5 kHz,
    462 ms solo delay on at load, Small Plate): solo error 2.01 against 2.49 for As I Am with
    SW8 + SW9 (both with their delay and reverb, so above the dry screen numbers); fizz -24.0
    against -26.0 dB, the record's solo -19.5.
  - The IIC+ was not chosen: it is the Images and Words lead amp (I&W Lead), and the record is all
    Road King.
- **Levels and room** (rigsim --exact): ToT Rhythm -14.0 LUFS (sides -17.04 / -17.01; Red Hot-In
  came out 3 dB hot, as in D35), ToT Lead -11.1 (rhythm + 3 dB, as the record's solo sits),
  As I Am unchanged at -14.0. Wet ratio against Back in Black: the boosted rhythm played 4.7 dB
  under (the TS9 compresses the room), so verb_db +4.5 → -1.2 dB; the lead -0.8 to -1.4 dB across
  two runs. (Back in Black itself read -12.43 and -11.79 in two runs.)
- **CPU** (callback_cost, daw-tails, nice 19 on a busy machine): ToT Rhythm median 0.62 ms, p99
  1.09; ToT Lead 0.62 / 1.55; As I Am 0.49 / 0.68; I&W Rhythm 0.49 / 0.67. The third capture
  (the TS9 in front of two amps) costs about 0.13 ms; the deadline at quantum 512 is 10.67 ms.
- **The bank:** Dream Theater splits in two (`rig.py`): bank 0 Images and Words (I&W Clean,
  Rhythm, Lead; SW4/SW5 empty), bank 1 Train of Thought (ToT Clean, ToT Rhythm, ToT Lead, and
  As I Am on SW4 for A/B). Every other bank moves up one, as in PR #17 (Maiden to 2, Legends to
  8), and GuitarMood still starts on Maiden. PCs keep their files: the new presets are 38 and 39,
  so the generated Maiden Harmony moves from 38 to 40. No flash: the router maps the pedal's
  universal addresses to the new layout.
- **Conclusion:** *hypothesis confirmed, with small margins on the rhythm.* Against the record,
  ToT Rhythm ties As I Am, and its gain is on the owner's own instrument: 1.7 dB less fundamental
  on palm-muted low notes, from the TS9 and tight_db -3. ToT Lead is a dedicated preset that is
  closer to the solo (2.01 vs 2.49), more saturated and level with the record's +3 dB, with no
  footswitch dance.
- **Not measured:** the live rig (it was in use, so nothing was built or installed), anything by
  ear (auditions: `~/Music/fcb-rig/audition/d38-*.wav`, with `d38-solo-37-as-i-am.wav` for As I
  Am's SW8 + SW9), the Road King modes whose downloads are refused, and the new guitar: every
  number is the JP70 DI, as in D29.

## D39 — A whammy on EXP A for the hardtail: which shifter, and how to switch it in cleanly

*Data:* `d39-whammy-candidates.csv` (`whammy_bench.py`: every installed shifter, offline), `d39-whammy-gain.csv` (gx_detune's shifted-path gain against shift, on both DI takes), `d39-whammy-path.csv` (`whammy_bench.py OUT path`: the chosen stage driven the way the router drives it), `d39-whammy-rigsim.csv` (dived DI through ToT Lead and Rule the World).

- **Question:** the owner: "I no longer have a whammy with that guitar [the hardtail Boden], so suddenly I need the pedal to help with dive bombs during distorted leads or wiggles during clean playing." Can EXP A be a pitch pedal, with low enough latency to play through, a dive that glides instead of stepping, and nothing changed at rest?
- **Hypothesis:** one of the installed LV2 shifters is good enough when it's only in the path while the pedal is off the toe. A 14-bit pitch bend fixes the 7-bit CC's 9.4-cent steps over −12 st.
- **Method:**
  - `experiments/lv2host.py` is a minimal offline LV2 host (ctypes, no lilv). It offers urid:map, worker:schedule (requests run after `run()`, as a host worker thread would) and boundedBlockLength. It runs each plugin's installed `.so` in 512-frame blocks at 48 kHz.
  - `whammy_bench.py` measures latency (output onset minus input onset), pitch (YIN on every pitched frame of di-ref + di-palm-b, against the input × ratio), a B1 F#2 B2 power chord (spectral correlation with the input scaled by the ratio), warble and excess AM on a held note, a 0 → −12 st glide in 1.5 s, and CPU per block.
  - Qtractor's controller handling was read from its v1.6.4 source, not guessed. A plugin `<controller type="PITCHBEND">` scales 0..0x3FFF linearly over the port (`qtractorMidiControlObserver::midiScale`), and pitch bend on the control bus reaches plugin observers as `0x2000 + value` (`qtractorMidiEngine.cpp` capture). `CONTROL14` and `NRPN` are 14-bit too.
- **Result, candidates** (latency at −2 / −12 st; pitch median |cents|; chord match; CPU per 512 frames):

  | candidate | latency ms | pitch ¢ (−2 / −12) | chord | CPU µs | note |
  |---|---|---|---|---|---|
  | gx_detune realtime | 11.2 / 10.1 | 3.3 / 1.8 | 0.79 / 0.78 | 27 | chosen |
  | gx_detune high quality | 62.7 / 69.8 | 2.3 / 4.9 | 0.91 / 0.85 | 4 (p99 106) | too late to play |
  | Rubber Band Live | 56.3 / 73.2 | 0.7 / 2.9 | 0.85 / 0.90 | 250 | too late; whole semitones + cents only |
  | Rubber Band R2 | 174 / 182 | 1.2 / 3.6 | 0.84 / 0.89 | 130 | too late |
  | x42 fat1 (offset) | 22.3 | 0.7 / — | 0.50 | 20 | ±2 st at most, one note at a time |

  - Rubber Band's LV2 ports are integers: semitones and cents can't glide on one controller.
  - gx_detune realtime warbles 0.6 cents on a held note, and its glide follows the sweep within 6 cents (median).
- **Findings that shaped the stage:**
  - **gx_detune only applies a LATENCY mode set after it starts running.** It re-plans when the port changes, but the plan reads the value its DSP last saw. That DSP doesn't run until the first re-plan, so a value set at load is never applied: after load it reports 1536 samples (high quality), and after a change of the port it reports 0 (realtime). This is `run_dsp_` → `mem_alloc` in the guitarix source. So the router moves CC 118 0 → 127 once Qtractor is up. The bench replays that sequence: 1536 after load, 0 after the move.
  - **The shifted path is not transparent at 0 st.** It's 13.5 ms late, +3.1 dB, nulls only to −9.6 dB, and loses everything above 6 kHz, because gx_detune shifts at a quarter of the sample rate. The dry path (WET 0, DRY 100) nulls to −240 dB with no delay. So at rest the stage is dry.
  - **Its gain moves with the shift:** −2.5 dB near 0 st, about 0 around −3…−5, and +1.5…+3.3 dB at −12, with the two takes within about 1.5 dB of each other (`d39-whammy-gain.csv`). WET trims it toward −0.5 dB, from the mean curve (`whammy.wet_level`). It can only cut, so near 0 st the shifted path stays about 2 dB under the dry one. The trimmed −2 / −5 / −12 st takes measure −0.34 / −0.21 / +0.39 dB against the dry take.
  - **Switching dry ↔ shifted in one block clicks.** gx_detune steps WET/DRY once a block, and the dry and shifted paths are 13 ms apart. The largest sample step was 30× the dry note's p99.9. A crossfade took it to 5× at 50 ms, 3–4× at 100 ms and 2–3× at 200 ms. 100 ms (`whammy.FADE`) keeps quick dives responsive. Steady, the shifted path is as smooth as the dry note (0.0025 against 0.0029).
- **Result, the path** (`d39-whammy-path.csv`, the router's state machine driving the plugin block by block): a slow 4 s dive to −12 st with the raw 7-bit CC stepped up to 19 cents in a block, every change over 5 cents. With the router's glide (14-bit, each 7-bit step ramped over the gap since the last), the largest step was 5 cents and no change was over 5.
- **Result, through the amps** (rigsim `--exact` on the dived DI, `d39-whammy-rigsim.csv`): ToT Lead held its level within 0.33 LU of the dry DI at −2, −5 and −12 st. Rule the World (clean) came out 1.1 / 1.6 / 0.3 LU quieter: no amp compression, and the K-weighting scores lower notes lower anyway.
- **Conclusion:** *hypothesis confirmed, with gx_detune in its realtime mode and three fixes around it.* `whammy.py` + `qtractor_rig.WHAMMY`:
  - The guitar profile's `exp_a` decides it: `whammy` on both Boden profiles, `wah` on the JP70 and by default.
  - **Placement:** the Whammy runs right after Guitar Match, so the heavy, clean and harmony rigs all get the dive and the amp distorts it. The DI track stays raw.
  - **Toe:** rest, dry and bit-exact. Leaving the toe fades in the shifted path over 100 ms while the pitch glides.
  - **Heel:** −12 st on gain and lead presets, −2 st on cleans (a clean preset, a clean scene, a clean-instance song), or the preset's own `whammy_st`.
  - **Back at the toe:** the pitch glides home, holds 250 ms (wiggles through the toe stay engaged), then fades to dry.
  - **SW6** arms and disarms it in every bank (armed when the mode comes on). The pitch is a 14-bit pitch bend with the router's glide.
- **Not measured:**
  - Anything live: the owner's rig was up the whole time.
  - The stage on Qtractor itself: the PITCHBEND controller in the session, the LATENCY move landing on both of the mono plugin's per-channel instances, and the worker thread there.
  - The round-trip latency with the stage engaged, and xruns.
  - How the 6 kHz ceiling and the ~2 dB dip near 0 st sound on cleans. On distorted presets the cab rolls off above 5 kHz anyway.
  - The FCB's own EXP A resolution and rest value. `REST_RAW` 123 assumes the toe reads 123–127.
  - The level trim is the mean of two takes, so other material may differ by about ±1 dB.

## D40 — GuitarMood's own tuner: a tenth of a cent, and why the period alone isn't enough

*Data:* `d40-tuner-accuracy.csv`: the 7 open strings B1–E4, each in tune, −7.3 and +12 cents off, with ideal strings and with wound-string stiffness (inharmonicity B = 2×10⁻⁴). For each: the median and worst |error| in cents of YIN alone and of the refined reading, after the window fills.

- **Question:** the owner asked for a "world class" tuner. SW10 opened the Fretwise bar panel. Can GuitarMood read the dry input itself, accurately enough for a seven-string's low B, and show it better?
- **Hypothesis:** YIN's period on a 171 ms window (8192 samples, about 10 periods of B1) is accurate on ideal strings. Real wound strings are stiff, so their partials run sharp and pull a period estimate sharp. Measuring the phase advance of one low harmonic over a 1024-sample hop (a phase vocoder) gives the frequency of that partial alone.
- **Method:** `guitarmood/src/guitarmood/tuner.py`. Every 1024 samples (21 ms), YIN on the last 8192 samples (Hann-windowed spectra for the refinement), then the strongest of harmonics 1–3 is refined by its phase advance and divided by its number. A refined reading more than 30 cents from YIN's falls back to YIN. Synthetic plucked strings (`tests/test_tuner.py` `string_tone`): 29 decaying partials with a pick-position comb, with noise at −80 dB.
- **Result (median over the 21 string × detune cases, then the worst case):**
  - **Ideal strings:** YIN alone 0.018 / 0.041 cents median error (worst reading 0.21). Refined 0.003 / 0.037 (worst reading 0.07).
  - **Stiff strings:** YIN alone **1.93 / 2.00** cents median error, worst reading **7.4**. Refined **0.17 / 0.17**, worst reading 0.25.
- **Conclusion:** *hypothesis confirmed.* On ideal strings the period is already good to a few hundredths of a cent. On stiff strings it reads about 2 cents sharp and swings up to 7, which is the difference between in tune and not. The phase-vocoder step keeps it under a quarter of a cent. The display takes the median of five readings (about 100 ms), holds the last note for 1.2 s after the string stops, counts ±2 cents as in tune, and marks a string tuned after 0.4 s held there.
- **The rest of the UI pass (no numbers):** a top bar (bank, guitar, tuning, rig status), a "now playing" card with the sound's record and its signal path (`RigState.chain`), switch tiles that flash on every press, and song tiles showing artist and year (`board.song_detail`) instead of repeating the name. Rendered offscreen at 1600×900, 1180×760 and 560×380.
- **Not measured:** a real guitar into the tuner. Nothing ran live, because the owner's rig was up. Also not measured: how long the tuner takes to settle on a real pluck, and the `pw-record` stream's effect on the live graph (it opens only while SW10 is on, at the rig's quantum).

## D41 — One preset per album: Dream Theater's lead and solo delay become pedals

*Data:* `d41/` — screen specs and rows for the ToT rhythm (`tot-rhythm.json`, `tot-rhythm-screen.csv`,
`tot-rhythm-score.csv`), the lead pedals into the rhythm amp (`tot-lead*.json/csv`), the I&W lead
(`iw-lead.json`, `iw-lead-screen.csv`, `iw-lead-score.csv` from `d41_vsref.py`), the final album
preset against the record (`final-score.csv`, sides), levels (`levels-rhythm.csv`, `levels-lead.csv`),
the palm bench (`palm.csv`) and CPU (`callback-cost.csv`).

- **Question:** the owner: "As I Am is just ToT rhythm or lead. We don't need all three… one preset
  per album. Different pedals for lead vs rhythm." Can one TONE3000 preset per album give the
  record's rhythm at load and its lead on a stomp, without a Program Change and without losing what
  D38 gained? And which of the new research items (the interviews below) move the sound closer?
- **Research** (cited in `36-train-of-thought.json`): Petrucci's 2006 Road King settings for "the
  last few albums" (6L6, Pentode, Bold, presence low, mids "backed off a bunch… nine and ten
  o'clock", the Vintage lead mode); his studio method (closed-back Rectifier Traditional 4x12 V30,
  SM57 + MD421 summed, Neve pre, "no compression, no EQ"; the mix used "EQ and placement"; "doesn't
  really use reverb"; quad-tracking only on Awake); no boost documented on ToT; per-song tunings.
- **Design:** the slots let one preset hold both. Slot 1 = the album's lead pedal (off), slot 2 = the
  TS9 tight push (ToT, on), slot 5 / R3 = a *lift* (an `echo` with only its dry impulse, `wet_db`
  -90, at mix 1, `out_db`), slot 6 / R4 = the solo delay (`echo2`). SW8 LEAD is the existing CC 26
  (slot 1 + slot 5 / R3), SW9 DELAY the existing CC 30 (slot 6 / R4): no new MIDI map.
- **Result, the rhythm** (riff error dB, mono left chain, `tot-rhythm-score.csv`): the D38 chain
  (TS9 + Road King Red High + V30 SM57, -2 dB 650 Hz / 1.6 kHz, +4 dB 3.5 kHz, small room) stays
  best at 2.15. The research's suggestions all scored worse against the record: dry (no room) 2.24;
  no TS9 2.42 (and boomier: D38); a broad 650 Hz cut with an 8 kHz trim 2.33-2.40, though it brings
  the 800 Hz excess from +3.3 to +1.7 dB (the record has the 500-630 Hz the cut removes, as in D35);
  two-mic Rectifier IRs (SM57 + PG27, SM57 + M160, Mesa Rectifier) 3.41-4.21 and 4-7 dB fizzier.
  No MD421 IR and no Road King 6L6/Pentode/Bold-labelled capture is cached; the catalog refuses
  downloads (HTTP 403, D38), so those weren't tried.
- **Result, the lead** (solo error dB, `tot-lead-score.csv`): the lead pedals *into the rhythm amp*.
  A hot TS808 with a pre-model mid push (-2 / 0 / +3 / +2 / 0 / -2 dB at 100 / 250 / 650 / 1.6k /
  3.5k / 8k: Petrucci's "more gain and more mids") scores 1.43; a TS9 D0 or D2 T7 with the push
  1.42-1.43; no pedal 2.00; the same pedals without the push 1.62-1.77. That beats the dedicated ToT
  Lead preset (Orange Modern Lead, 2.01) and As I Am's SW8 + SW9 (2.49), and ties D38's best (IIC+
  Creamy Lead + OD808, 1.42), on the album's own amp. The TS808 is the LEAD pedal (steady THD across
  input levels; the TS9 D0 + push jumped to -1.3 dB THD at -3 dBFS).
- **Result, Images and Words** (no record reference exists: the job's video.wav is a Mark V tutorial,
  so the target is the old I&W Lead render, `d41_vsref.py`): the TS9 push with the same mid push
  into the IIC+ Tight Rhythm lands 0.72 dB from the old I&W Lead (flat 0.79, the bare rhythm 1.35);
  into the TriAxis full rig 1.73. LEAD = the TS9 push with the mid push on both sides.
- **The lift:** TONE3000 plays a single-impulse IR 18.9 dB down at `out_db` 0 (JUCE's fixed IR
  normalisation; a lift at +2.5 first played 16.4 dB *under* the rhythm), so the lift's `out_db` is
  +21.9, measured with a what-if sheet that sets `boost_on` and `echo_on`.
- **Result, as built** (rigsim --exact; `final-score.csv` scores each side): rhythm -14.0 LUFS for
  both albums (ToT out_db 4.4 -> 4.6); LEAD on -11.1 (I&W, +2.9 dB) and -11.2 (ToT, +2.8 dB). Train of
  Thought's rhythm scores 2.12 / 2.12 against the riff (ToT Rhythm 2.12 / 2.21, As I Am 2.14 / 2.15)
  and its LEAD 1.42 / 1.46 against the solo. Fizz (5-10 kHz share) rhythm -23.5 / -23.4 dB (record
  riff -22.9), lead -22.7 (record solo -19.5). Low B (`palm.csv`, the owner's palm take): the
  fundamental's share -24.5 dB (ToT Rhythm -23.5, As I Am -21.8), low notes +0.5 LU against E2-A2
  (ToT Rhythm -0.4). CPU at load: median 0.69 / p99 0.98 ms (ToT), 0.39 / 0.68 ms (I&W), worst block
  26 % of the 5.33 ms deadline.
- **Conclusion:** *one preset per album works and measures better.* The bank is again one Dream Theater
  bank (0): SW1 Images and Words, SW2 I&W Clean, SW3 Train of Thought, SW4 ToT Clean; SW8 LEAD, SW9
  DELAY; the other banks shift back down one (Maiden 1 … Legends 7), PCs 33-36, harmony 37. I&W Rhythm,
  I&W Lead, As I Am, ToT Rhythm and ToT Lead are in `rigs/archive`. GuitarMood draws the LEAD pedal and
  the lift (as "Lift +3.0 dB") with the SW8 badge and the delay with SW9.
- **Not measured:** anything live or by ear; the delay's level with LEAD (DELAY adds its wet share on
  top); CPU with the pedals on (the toggled 2.1-2.3 s delay IR stays inside TONE3000, as D38's did);
  I&W against its record; the Road King modes and IRs the catalog won't serve.
- **Maiden, the same model** (the owner: "the same thing for the Iron Maiden bank"; data
  `maiden-levels-rhythm.csv`, `maiden-levels-lead.csv`, `callback-cost.csv`): the Maiden bank stops
  being a scene bank. SW1 MAIDEN HEAVY loads the heavy preset (rhythm) and its generated harmony
  partner on ch 3 (`rig.HARMONY_PARTNERS`); SW2 MAIDEN CLEAN and SW3 MAIDEN ACOUSTIC play on the clean
  instance like the Dream Theater cleans (their `scene` kinds still pick the instance and generate
  the harmony partner); SW7 HARMONY stays; SW8 LEAD = Gers' GE-7 mid boost (slot 1, the old SW8 lead
  boost) + the lift (slot 5 / R3); SW9 DELAY = The Evil That Men Do delay moved to slot 6 / R4. The
  switch budget has no room for the Can I Play with Madness delay (retired, its settings kept in the
  preset's notes) or CRUNCH (the old CC 80 = 48 input cut is what the guitar's volume knob does).
  GuitarMood sends the song's harmony key and solo echo time on the Maiden song's PC, as the helper
  already did. Levels: rhythm -14.0 LUFS, LEAD -11.5 (+2.5 dB; the old SOLO scene's +2 dB DAW block
  and input push can't be rendered, so they weren't compared). CPU at load: median 0.35 / p99 0.62 ms,
  worst block 13 % of the deadline. The scene machinery stays in the code (`rig.SCENE_BANK_NUMBERS`).
  Not measured: the GE-7 lead against the old SOLO scene by ear; PC gaps when switching between the
  Maiden songs (scenes switched with no PC, D5: a PC leaves a 60-170 ms hole).

## D42 — Octavarium: the third album preset, Road King with the Mark IV it "reintroduced"

*Data:* `d42/` — the spec generator (`oct_spec.py`), the stereo rhythm screen (`oct-rhythm.json`,
`oct-rhythm-screen.csv`), each amp alone, rhythm and with the LEAD pedal (`oct-mono.json`,
`oct-mono-screen.csv`), levels (`levels-rhythm.csv`, `levels-lead.csv`, the LEAD what-if sheet from
`lead_sheet.py`), wet ratios (`verb.csv`), the palm bench (`palm.csv`) and CPU (`callback-cost.csv`).

- **Question:** the owner (GuitarMood VIBE): "Dream Theater - Octavarium (2005): Petrucci rhythm at
  load, his Octavarium lead as the LEAD pedal and the solo delay as DELAY. Put it on the Dream Theater
  bank, SW5." What does the record document, and which cached captures can play it?
- **Research** (cited in `37-octavarium.json`): Petrucci, Music Player 2007: "Octavarium was also
  mostly Road King, but I reintroduced the Mark 4 and [added] the Lone Star", at the Hit Factory, and
  the first album with the DiMarzio D Sonic in the bridge. His 2006 Road King settings for "the last
  few albums" (D41). Forum only: Lone Star for the cleans, the title track's ending solo "sounds pretty
  mark-ish". Undocumented: which parts were Mark IV, cab, mics, pedals, delay times, tunings. Tempo:
  about 125 BPM for the title track (an automated estimate).
- **Hypothesis:** Train of Thought's album chain (D41) is the right base for "mostly Road King", and a
  Mark IV capture on the other side of the double can stand for the Mark IV without breaking the pair:
  the same gain, its own mids.
- **Method:** TONE3000 downloads were not signed in, so only cached captures: four right-side
  candidates against the Road King Red High left (the ToT pair as control; Mark V Ch3 MK-IV mode HG
  bal into the V30 SM57; Mark IV High Gain full rig; Mark IV "Petrucci IIC+ Crunch" full rig), each with
  and without the TS9 push, through `screen.py` on `di-ref.wav`, then every amp alone (mono) for its
  own THD and tone, with and without D41's TS808 + mid push LEAD pedal. Then `level_loop.py`, a LEAD
  what-if sheet, `verb_ratio.py`, `palm_boom.py` on the owner's palm take and `callback_cost.py`. All at
  nice 19 with 2 jobs; the owner's rig was live.
- **Result, the amps** (mono, with the TS9; THD dB at -12 dBFS, 110 / 330 Hz; band shares dB):
  - Road King Red High: -19.5 / -8.8, mid -8.3, presence -4.3, centroid 1585 Hz.
  - Mark IV High Gain full rig: -22.2 / -8.6, mid -5.3, presence -6.3, centroid 1360 Hz: the same
    gain, 3 dB more mids and darker. It plays 12 dB hotter than the Road King at the same input.
  - Mark V MK-IV mode: -5.0 dB THD at 110 Hz (the low notes break up hard) and a -13.4 dB low band.
  - Mark IV Petrucci IIC+ Crunch: -10.6 dB THD at 330 Hz and centroid 2239 Hz: a brighter crunch.
  - Chosen: Road King left, Mark IV High Gain right (the TS9 in front of both, as on ToT).
- **Result, as built** (rigsim --exact): rhythm -14.0 LUFS (out_db 4.4; sides -17.02 / -17.00 after
  r_amp_db -17), LEAD -11.2 (+2.8 dB; sides -14.2 / -14.2). Wet ratio -12.87 dB against Back in Black's
  -12.68 (-0.19; ToT -13.06 in the same run). Palm bench (owner's take): the low notes' fundamental share
  -26.8 dB against ToT's -24.5 (less boom), low notes +0.9 LU against E2-A2 (ToT +0.5), palm-note span
  13.1 against 15.4 LU. CPU at load (daw-tails, the live rig running beside it, so absolute times are
  2x D41's): median 1.51 / p99 4.13 ms against ToT 1.60 / 4.04 in the same run.
- **Board:** bank 0 SW5 = PC 37; the generated Maiden Harmony moves from 37 to 38. No bank or preset
  moved.
- **Conclusion:** *partly tested.* The pair holds together (same gain, balanced sides, the house room,
  less low-B boom than ToT), and it gives the album the Mark IV the interview documents. Whether it is
  closer to the record than Train of Thought's chain is not measured: no Octavarium reference was scored.
- **Not measured:** the record (no stem or isolated solo of Octavarium was available); anything live
  or by ear (auditions: `~/Music/fcb-rig/audition/oct-rhythm-*.wav`); the delay time (480 ms is a
  quarter at the estimated 125 BPM); DELAY's level with LEAD on; the Lone Star, Road King
  6L6/Pentode/Bold and Mark IV lead-channel captures, which aren't in the cache.

## D43 — Python, Bun or Rust for the control plane: what each costs the player

*Code and raw data:* `lang_bench/` (python/, bun/, rust/, ui/, data/). Summaries: `data/summary-router.csv`, `data/replay-timing.csv`, `data/offline-*.csv`, `data/summary-tuner-match.csv`, `data/echo-match.csv`, `data/ui-summary.jsonl`, `data/live-guitarmood*.csv`; background load: `data/err-log.csv`, `data/load-log.csv`.

- **Question:** the owner suspects Python is the wrong language and asked for data on switching to Bun (latest, AOT) or Rust. Where does Python's cost reach the player?
- **Hypothesis:** nowhere audible. Python never runs in the audio thread; the deadline is 10.67 ms per 512-frame block, and a control message costs tens to hundreds of µs whatever the language. Python's real costs are offline (pure-Python sample loops) and memory.
- **Assumptions:** "blaze" matches no Rust UI toolkit as of Dec 2026 (closest names: GlazeUI 0.1, an early iced-like toy; Halcyon, announced Nov 2026). Benchmarked instead: **Slint 1.19** (native Rust, declarative like QML) and Qt's C++ `qml` runner as the stand-in for **cxx-qt / Qt Bridge for Rust** (those keep the QML; their UI cost is Qt's). Bun: **1.4.5** `--compile` (bundles JavaScriptCore with its JIT), `--compile --bytecode`, and **1.4.6-canary.1 `--compile --aot`** (experimental real AOT: machine code, no JIT; bun:ffi works). Rust 1.100.1. Python 3.13.16, alsa-midi 1.0.4, numpy 2.5.5, PySide6 6.11.2.
- **Method:**
  - *Ports, verified:* `fcb_router.Translator` + `whammy.Whammy` ported line for line (Python's round-half-even kept), driven by one deterministic 20 807-action trace (every address, stray ch 16, EXP B taper, EXP A wah and whammy glides, fades, holds, arming, dive changes): **Rust and all three Bun builds print byte-identical MIDI to Python.** The router loop: Rust `alsa` crate; Bun via bun:ffi to libasound + libc `poll`. Tuner (YIN + phase refinement, own FFT in TS, realfft in Rust) on di-ref.wav + 7 synthetic stiff strings, 1358 hops: **0 gate/pitch-decision mismatches, max 7×10⁻¹² cents** vs Python. `analog_echo` + `wav_write`: **5/5 IRs byte-identical** in every port.
  - *Router latency:* one Rust probe with its own two ALSA clients (never the FCB/Qtractor ports): 10 000 presses round robin over the 87 mapped switches (1 ms apart; each whole burst checked), 10 000 EXP B CCs at 100 Hz (each value checked), 6 000 EXP A CCs at 100 Hz in whammy mode. Router CPU from `/proc/PID/task/*/schedstat`. Routers and probe at normal priority (brief latency runs); everything CPU-heavy at nice 19. Python = the real `fcb_router.Router`, unchanged, on the probe's ports.
  - *Live GuitarMood:* 90 s passive `/proc` + `pw-top` sampling of the owner's running instance. *UI:* a second GuitarMood (display only, offscreen QPA, EXP A replayed at 100 Hz) and the same minimal window (title, EXP meter, value; 800×480) in PySide6+QML, Qt C++ `qml`, Slint (software renderer), WebKitGTK 4.1 (GTK broadway, the engine webview-bun/Electrobun use) and Bun.WebView (headless Chrome over CDP: Bun's only built-in webview on Linux). 15 s idle, 15 s at 100 Hz, process tree summed.
- **Result — router (µs; startup = exec → its port exists, layout loaded from JSON):**

  | | startup | PSS | press p50 / p99 / max | EXP B p50 / p99 / max | idle CPU, wakeups/s | CPU per press / per EXP B CC |
  |---|---|---|---|---|---|---|
  | direct link (no router) | — | — | 3 / 30 / 108 | — | — | — |
  | Rust | 1.8 ms | 0.8 MB | 29 / 253 / 620 | 95 / 293 / 2 122 | 0.011 %, 19 | 22 / 19 |
  | Bun AOT (canary) | 5.1 ms | 25 MB | 32 / 252 / 952 | 91 / 379 / 8 833 | 0.020 %, 19 | 29 / 46 |
  | Bun bytecode | 8.9 ms | 45 MB | 32 / 254 / 5 416 | 82 / 363 / 5 888 | 0.041 %, 22 | 31 / 42 |
  | Bun JIT | 11.8 ms | 46 MB | 25 / 199 / 7 034 | 84 / 390 / 3 645 | 0.029 %, 21 | 27 / 46 |
  | Python (as shipped) | 126 ms (479 ms with `rig.py layout`) | 14 MB (RSS 24) | 172 / 1 198 / 9 006 | 187 / 1 325 / 19 453 | **1.85 %, 971** | 218 / 363 |
  | Python, poll fixed | 154 ms | 14 MB | 242 / 1 728 / 16 334 | 231 / 1 160 / 13 491 | 0.08 %, 35 | 279 / 212 |

  Whammy (EXP A at 100 Hz): pedal → first pitch bend p50 4.1–4.5 ms and pitch-bend spacing p99 6.0–6.3 ms in **every** language: that is the design's 4 ms glide tick, not the language. Pure translation (no ALSA, `replay-timing.csv`): Python 1.0–1.8 µs/action, Bun 73–163 ns, Rust 21–40 ns.
- **Result — a bug, not the language:** alsa-midi 1.0.4 (the latest) passes `event_input`'s timeout in *seconds* to `select.poll`, which takes *milliseconds*: the router's 0.25 s wait is a 1 ms busy poll. The live GuitarMood's router thread woke **958×/s** and used 1.65 % of a core of its 2.29 % total. Patched (`py_router.py --fix-poll`): 35 wakeups/s, 0.08 %.
- **Result — DSP and build kernels (best/median ms; the second pass ran all languages under the same load):**
  - Tuner, per 1024-sample hop (21.3 ms of audio): Python 0.78 median, p99 2.0 (0.35 on the quieter first pass); Bun 0.62–0.65, p99 1.2–1.3 (my TS radix-2 FFT is slower than numpy's pocketfft); Rust 0.11, p99 0.21. Even Python's p99 is under 10 % of the hop.
  - `analog_echo`, five rig echoes: Python 55–110 ms each (343 ms total); Bun JIT 33 ms total; Bun AOT 8.8 ms; Rust 6.4 ms.
  - Python only: `wav_read` (24-bit, pure Python) 40 ms vs guitar_match's numpy `read_wav` 1.5 ms on the same file (26×); `reverb_tail` 85 ms; a cold build 113 ms median per preset, 14.6 s for all 41 (the D34 cache makes warm builds 0.11 s); `load_rigs` cold 5.6 s (10 echo-scale renders); `fingerprint` 209 ms for 15 s of DI.
- **Result — UI (CPU % of one core, process tree; first frame = spawn → first frame swapped/loaded):**

  | | idle CPU | 100 Hz stream CPU | PSS (RSS) | first frame | size on disk |
  |---|---|---|---|---|---|
  | Live GuitarMood (on screen, router inside) | 2.29 % (0.6 % without the poll bug) | — | 186 MB (269), 31 threads | — | CPython 115 MB + venv 299 MB (PySide6 232) |
  | GuitarMood, display only, offscreen | 0.35 % | 22.9 % | 131 MB (172) | 0.43–0.64 s | same |
  | Minimal QML, PySide6 | 0.0 % | 4.1 % | 62 MB (94) | 0.18–0.37 s | same |
  | Minimal QML, Qt C++ runner (≈ cxx-qt) | 0.0 % | 4.0 % | 30 MB (74) | not captured | Qt libs (system) |
  | Minimal Slint (Rust) | 0.0 % | 1.1 % | 6.6 MB (11) | 0.03 s | 6.6 MB binary |
  | Minimal WebKitGTK (≈ webview-bun) | 0.0 % | 11.5 % | 161 MB (348), 6 procs | 0.6–0.9 s | + Bun 72–109 MB |
  | Minimal Bun.WebView (headless Chrome) | 0.4 % | 18.8 % | 231 MB (1160), 13 procs | 0.3–0.4 s | + Chromium 389 MB |

  The router alone: Rust binary 0.37 MB, Bun 72 MB (AOT) / 109 MB (JIT).
- **What it means for the player:**
  - *Stomp to sound:* a press reaches Qtractor 0.17 ms after the FCB's message with Python, 0.03 ms with Rust or Bun. Qtractor applies MIDI once per 10.67 ms block, so the press lands in the same block or the next one either way: the 0.14 ms difference moves 1.3 % of presses by one block. Python's p99 (1.2–1.7 ms) and max (9–19 ms, under the background load below) still fit inside one block; the worst case costs one block, as Bun's 5–9 ms maxima would. The FCB's own 31.25 kbaud DIN and USB-MIDI path is ~1–3 ms per message, larger than any router difference.
  - *Whammy:* identical in all three (4 ms glide tick, applied per 10.67 ms block).
  - *CPU and heat:* the shipped Python router costs ~1.6 % of a core in busy-polling and ~1 000 wakeups/s (which keep a core out of deep idle on a laptop that throttles at ~100 °C). That is a one-line fix in the library call, not a rewrite. The UI's own cost while an EXP pedal streams (23 % of a core for the full board, offscreen software rendering) is the biggest control-plane number; a minimal QML window costs 4 % from Python and from C++ alike, so it is the board's QML work, not Python. Slint did the minimal window for 1 %.
  - *Startup:* the router's own start is 0.13 s (Python) vs 2–12 ms; the 0.5 s Python spends on `rig.py layout` and the D34 build are the startup, and they run before Qtractor, not while playing.
- **Conclusion:** *hypothesis confirmed for the live path.* No measured Python cost adds audible latency: every router difference is a fraction of one 10.67 ms block, below the pedal's own MIDI wire time. Python measurably costs (1) ~1.6 % CPU and 1 000 wakeups/s from an alsa-midi timeout bug, fixable in one line; (2) memory: 186 MB PSS for the live app vs ~7 MB for a Slint window; (3) offline time: pure-Python sample loops are 10–50× slower than numpy or Rust (echo 343 ms vs 6 ms; cold build 14.6 s), already hidden by the D34 cache and fixable with numpy where it matters. A rewrite buys: router 0.14 ms faster at p50 (not audible), ~1.8 % of a core and ~160 MB of RAM back, a 14 s cold build down to well under a second, and a smaller install. Bun AOT is close to Rust on the router and the echo kernel but pays 25–46 MB per process, and its Linux UI options (WebKitGTK, headless Chrome) cost 3–4× more CPU and 2–4× more memory than QML. Rust + Slint is the lean option; Rust + cxx-qt keeps the QML for the same UI cost as now. Recommended first: fix the alsa-midi poll timeout (or a 10-line ctypes/cffi loop), vectorise `wav_read`/`analog_echo`/`reverb_tail` with numpy, and keep Python.
- **Confounds and xruns, honestly:**
  - The machine was not quiet. From ~17:15 a Plex transcode ran at 100–157 % CPU on this laptop, another agent ran two nice-19 screen jobs at 100 % each, and the package sat at 92–100 °C. Qtractor's ERR climbed from 26 to ~8 800 (driver 1 163 → 3 235) by 17:41, and Qtractor was restarted twice by other sessions (17:10 and before 17:45). Only the Rust router run (17:12–17:16) predates the transcode, so **the router tails (p99/max) and the per-run ERR deltas are not a language effect**. The p50s and CPU-per-event are the comparable numbers; the tuner and echo kernels were re-run back to back under the same load.
  - My own: the first full `cargo build` (all cores, nice 19) coincided with ERR 0 → 9, and the Slint build's fat-LTO link (nice 19, -j2) with a 115-xrun burst at 17:08:34–17:09:05 (B/Q 0.45 → ~1.0, package 96–97 °C). Plex Media Server restarted a minute later, so I can't separate the causes, but builds at nice 19 do not protect the rig: they heat the package and Qtractor's DSP slows. I stopped building after that.
  - The ERR log stopped updating at 17:41:15 (the UI runs after that aren't covered); `errcheck` at 17:45 read Qtractor ERR 1 070 on a restarted Qtractor.
- **Not measured:** an interleaved rerun under identical load (`bench_interleaved.py` is written, not run), and closed-loop throughput (the open-loop flood overran every router's input FIFO: ENOSPC — the Python router would raise and restart there too; the fixed probe isn't rebuilt). On-screen (GPU, Wayland) UI CPU: all UI numbers are offscreen software rendering, and Bun.WebView is headless only. cxx-qt itself (the Qt runner stands in). The Qt runner's first frame. Rig impact per language: confounded, above. Nothing was sent to the live FCB/Qtractor ports; `~/.config/TONE3000` and `rig.qtr` were not touched.

## D44 — The three fixes D43 pointed at: the board while a pedal streams, preset builds, rig start

- **Question:** D43 found Python's control-plane cost was not audible. The real costs were the full board at 23 % of a core while an EXP pedal streams, a 14.6 s cold preset build, and a slow start. Can targeted fixes close them, before considering Rust or Bun?
- **Method:**
  - **UI:** GuitarMood display-only, offscreen, fed `ui/exp_stream.py` (3 s idle, then CC 27 at 100 Hz). Per-thread CPU over 10 s, from /proc by PID. main (89bcfd4) against this branch, same machine, back to back. Frames counted with `frameSwapped`.
  - **Build:** cProfile of `tone3000.build` with the cache off.
  - **Gate:** every preset and DAW tail built with the old and the new code, block UUIDs made deterministic, compared byte for byte. A control built the old code twice.
  - **Start:** each pre-Qtractor step timed on a scratch copy of the presets folder.
- **Result, UI:**
  - **Pedal streaming:** 14.5 % → **6.7 %** of a core.
  - **Idle:** 1.77 % → 0.42 %, and zero frames after startup, where it drew about 9 a second before.
  - **Causes:**
    - Every EXP CC and every whammy glide step (250 Hz) rebuilt the whole board snapshot: banks, switches, gear, covers. QML then re-created every tile and pedal. The pedals now ride their own small `pedals` property.
    - The pedal meter animated each value, which kept it drawing every frame.
    - The VIBE poll republished every second even when nothing had changed. It now republishes on change only, and polls every 15 s unless a job runs or the panel is open.
- **Result, build** (cProfile): `wav_read` 20 s and `wav_write` 11 s of a 48 s profiled build, then the max/abs and normalise sums in `analog_echo` and the `resample` loop.
  - numpy versions keep the same operations in the same order: `rint` is round-half-even like `round()`, and the BBD recursion stays a loop.
  - All 54 presets and tails were **byte-identical** to the old code (the control: 54/54).
  - A cold build of everything went **16.7 s → 3.9 s**.
  - `tone3000.py` and `qtractor_rig.py` now declare numpy (GuitarMood already ships it). It's imported inside the functions, so the CLI's other commands don't load it.
- **Result, start:**
  - `juce_b64decode`, a per-character loop over the 3.7 M-character TONE3000 state, ran once per instance (3 × ~0.7 s). It's now numpy (70 ms) and cached, so the session is written in 0.34 s instead of about 1 s.
  - The 2.8 s numpy import in D43 was a cold disk cache: warm, `import guitarmood.app` is 0.2 s with numpy at 46 ms. Lazy imports would save nothing, since a rig start needs numpy anyway.
  - The first start after this merge rebuilds every preset once, because the build cache is keyed on tone3000.py's source: about 4 s cold, 28 s with the old code.
- **Conclusion:**
  - The streaming cost halved, idle redraws stopped, and builds are 4× faster, all without a new language.
  - What remains while streaming (about 6 %) is mostly QML redrawing on the main thread at the pedal's rate. Rust/Slint measured about 1 % for a minimal window in D43. Revisit only if the live number on the real GPU path stays high.
- **Not measured:** the live rig. The offscreen QPA renders in software, while the real screen uses the GPU (scene-graph thread), so the live figures will differ.

## D45 — A noise gate for the Boden: in front of the amps, set from each guitar's own noise

- **Question:** the Strandberg Boden (Fishman POWR:D, Voice 2) plays "a lot of noise by default" through the gain presets. TONE3000's own gate is on at −60 dB in every preset. Why doesn't it catch the noise, and what gate does?
- **Hypothesis:** the gate is set for the JP70's level. Voice 2's calibrated match adds +8.7 dB (D37), so the Boden's idle noise reaches TONE3000 at the gate's threshold and holds it open. A gate on the raw guitar, before Guitar Match, with its threshold measured from each guitar's idle noise, would close on the noise and leave the notes alone.
- **Method:**
  - **Captures:** the dry input (`pw-record` of the Scarlett's guitar source) while the owner played, 12 s. The idle noise is the quiet windows of that take, 3.5 s (`~/Music/fcb-rig/audition/d45-boden-voice2-*.wav`).
  - **Levels:** 50 ms RMS windows, the units of GuitarMood's input meter.
  - **Plugins:** each candidate run offline through the installed `.so` with `experiments/lv2host.py`, using the session's own port values (`qtractor_rig.gate_params`).
  - **Bench:** `experiments/gate_bench.py`.
  - **Controller mapping:** read from Qtractor 1.6.4's source (`qtractorMidiControlObserver::valueFromScale`).
- **Result, the noise:**
  - **Floor:** the idle input sits at −70 to −64 dBFS (loud end −64.3; −61.5 when measured from gaps between notes, decays included). Playing sits around −30 and peaks at −10.
  - **Spectrum:** mostly hum and buzz. 20–200 Hz holds half the power, with lines at 180, 60 and 120 Hz. 4–20 kHz is −20 dB.
  - **TONE3000's gate:** +8.7 dB puts the noise at about −59 dBFS at TONE3000's input, at the −60 dB threshold.
- **Result, the plugin:**
  - **guitarix `gx_expander`** has a dB threshold, but it took 0.4–0.6 s to close after a note, even at its fastest release. On the played take it never closed in a gap. Rejected.
  - **LSP Gate Stereo** (RMS sidechain at 10 ms reactivity, 1 ms attack, 40 ms hold, 100 ms release, −80 dB reduction, no lookahead) closes within about 300 ms of a phrase ending. It reports 0 latency and costs 5.8 µs a block (p99 8.8 µs).
  - **Threshold port:** linear gain, so a linear CC is useless near −60 dB. With `logarithmic=1`, Qtractor maps a CC to (cc/127)³ of the range, 2–3 dB a step around −60 dB.
  - **Hysteresis:** its threshold and zone sizes are relative to the open threshold. An absolute value (−64 dB) read as about −120 dB and kept the gate open after the first note.
- **Result, threshold vs reduction** (played take, [d45_gate_sweep.csv](d45_gate_sweep.csv)): the noise windows start to drop at −57 dB, are down 26 dB at −54 and 72 dB at −51. Decays (−54 to −45 dBFS) are untouched down to −48, and lose 9 dB at −45. Playing changes by less than 0.3 dB.
- **Result, margin over the idle noise's loud end** (a phrase, then idle; [d45_gate_margin.csv](d45_gate_margin.csv)):

  | margin | threshold | idle median | worst window |
  |---|---|---|---|
  | +4 dB | −59.3 | −55.7 dB | −0.3 dB (open) |
  | +6 dB | −57.4 | −72 dB | −6.2 dB (reopens) |
  | +8 dB | −55.6 | −72 dB | −25.4 dB |
  | **+10 dB** | **−53.9** | **−72 dB** | **−54.2 dB** |
  | +12 dB | −52.3 | −72 dB | −71.1 dB |

  A sidechain high-pass (100 or 200 Hz) didn't help: it lowered the low notes' decays along with the hum, and cut decays sooner.
- **Conclusion:**
  - **The stage:** a **Guitar Gate** is first on the Heavy track, before Guitar Match, so every rig hears the gated guitar and its threshold is in input-meter units.
  - **The threshold:** each guitar, each voice, keeps a `gate` with the threshold set **10 dB over its idle noise's loud end** (p90 of 50 ms windows, strings muted). GuitarMood's **Measure noise** listens 3 s, refuses a take where a string rang, saves the gate and sends CC 119 live.
  - **Defaults:** an unmeasured guitar plays at −66 dB. The Boden's Voice 2 from this take: −54.3 dB.
  - **TONE3000's gate** stays as it was.
- **Not measured yet:**
  - The gate in the live rig. Qtractor's controller mapping is read from source, not seen moving the port.
  - The Boden's Voice 1, and the JP70's own idle noise (its DI files have no long silences).
  - How the gate's close sounds on long sustained leads through a high-gain preset. The decay numbers are on the dry input.

## D46 — Calibrating a guitar that isn't in B standard

- **Question:** the owner has six of the Boden's seven strings in C standard. Can GuitarMood's calibration (D37) still match the level?
- **Hypothesis:** the level comes from attacks of the *same note* on both guitars. Tuned off B standard, the open strings share almost no exact notes with the JP70's take, so the level falls back to "all attacks". That fallback depends on what was played: it gave the Boden's first calibration its "no note was picked on both guitars" warning and its "low" rating.
- **Method:** synthetic plucked strings (the test suite's `plucks`). The "JP70" plays B standard 6 dB harder; the new guitar plays B standard, C standard on six strings, or those six plus a low B. Each runs through `guitar_match.compare` / `calibrate` before and after the change.
- **Result:**

  | new guitar's tuning | before: level (want −6.0) / notes paired | after: level / notes paired |
  |---|---|---|
  | B standard | −6.25 / 7 | −6.25 / 7 |
  | C standard, six strings | −5.92 / **1** (fallback, warning) | −6.69 / 6, good |
  | C standard + low B | −6.88 / 2 | −5.64 / 7, good |

- **Change:** `note_level` pairs each note with the same note on the reference first. Failing that, it pairs with the reference notes a semitone away (half weight), then two (quarter weight). The tone pairing (`pairs`) already allowed a semitone. The calibration instructions no longer say "low B to high E".
- **Not measured:** a real take in C standard against the JP70 reference.

## D47 — The whammy's glide was rebuilding the whole board

- **Question:** live after D44, GuitarMood took 11 % of a core on average (19 % at peak) while the owner rocked EXP A as a whammy (60 s sample, 400 EXP A CCs). It was 0.5 % idle. Where does that go, and is it Python?
- **Method:**
  - **Bench:** `experiments/pedal_bench.py` runs the real app offscreen with no rig, on the Boden (EXP A = whammy).
  - **Simulated router:** a thread plays the router's part. It holds `whammy.Whammy`, armed, sweeps EXP A heel to toe at 100 Hz and ticks the glide every 4 ms (`whammy.TICK`). Each burst goes to `Engine._routed`, as `fcb_router` sends it.
  - **Measured:** process CPU and CPU per thread, calls into the UI thread, and context switches over 10 s, three runs each, alternating ([d47_pedal_stream.csv](d47_pedal_stream.csv)).
  - **Isolating the cost:** two variants. One has no pedal at all. The other streams the pedal with its readouts frozen, so no redraws.
- **Result:**
  - **The UI thread's work:** every router event was its own queued call into the UI thread. The glide sends a pitch bend, WET/DRY CCs and a status every 4 ms, about **525 calls a second**.
  - **The board rebuilds:** `_on_event` counted only EXP A/B as pedals. So the whammy's WET/DRY CCs (116/117) marked the *whole board* dirty: a full snapshot and every tile re-created, 30 times a second while it glided. D44 had removed that same path for EXP alone.
  - **Before:** 12.8 % (12.3–13.2).
  - **Calls coalesced only:** pedal-only bursts keep just their newest value per pedal, and the board's 30 Hz timer takes them. 525 → 114 calls a second and half the context switches, but still 10.6 %.
  - **With frozen readouts:** the UI thread still used 6.7 %. That was the WET/DRY rebuild.
  - **Both fixes:** **5.9 %** (5.7–6.1). The UI thread is at 4.7 %, which is the pedal readouts redrawing at 30 Hz in software. The router thread is at 1.2 %.
  - **Idle:** unchanged at 0.4 %.
- **Conclusion:**
  - The cost was two avoidable paths in the app, not the language.
  - Any burst that isn't only pedal values (a press, arming the whammy) first sends the held values in order, so a press never overtakes a pedal move.
  - The audio path is untouched: the router still sends every glide step to Qtractor at 250 Hz.
- **Not measured yet:** the live number on the real GPU path with the owner's pedal.

## D48 — Does the whammy cause the xruns?

- **Question:** after D45's restart, Qtractor logged 6 xruns in about 15 minutes. Qtractor's CPU jumps from about 30 % to 70 % while the whammy shifts. Is the whammy behind the xruns?
- **Method:**
  - **Logger:** `experiments/xrun_watch.py`, 15 minutes of normal playing on the live rig, read only. Per second it records:
    - Qtractor's and the interface's ERR counters, and Qtractor's peak B/Q (`pw-top -b`);
    - the MIDI the router sent to Qtractor (`aseqdump` on the router's output port: pitch bends = the whammy gliding);
    - the CPU of Qtractor, GuitarMood and Plex (observed, never touched);
    - the load average.
  - **Temperature:** the CPU package temperature and the mean clock, logged beside it.
  - **Data:** [d48_xrun_watch.csv](d48_xrun_watch.csv), [d48_temp.csv](d48_temp.csv).
- **Result:**
  - **Xruns:** **3 in 883 s** (0.2 a minute), in two events (t = 461 s: +2, t = 486 s: +1). The interface sink logged none.
  - **Whammy:** it glided for 22 seconds (t = 268–296) with **0 xruns**. Neither event had any MIDI going to the rig: no glide, no switch.
  - **B/Q:** median 0.33, p95 0.56. The first event was the maximum, 0.72.
  - **Heat:** both events fall inside the one hot stretch of the run, t = 446–481 s. There the package spiked to 95–100 °C on 10 of its 12 seconds at or above 95 °C, against a median of 78 °C. 100 °C is where this laptop throttles. The clock was turbo bursts of 3.4–3.9 GHz. Load average 2.0–2.5.
  - **Plex:** at most 2 % for the whole run.
- **Conclusion:**
  - **Not the whammy:** its glide adds Qtractor GUI and MIDI work, but no xrun fell in or near a glide.
  - **Heat, as in D36/D43:** the few xruns there were came with heat spikes to the throttling point, while nothing on the rig changed.
  - **Headroom:** the DSP is busy about half of every 10.7 ms cycle with three TONE3000 instances (heavy, clean, harmony), and all three process even when silent.
  - **Next lever:** less DSP, which is also less heat. Deactivating the instance that isn't playing is the candidate. Not built yet, because switching to the clean rig must stay instant.
- **Not measured yet:**
  - A longer run with more whammy use. 22 s of glide is a small sample.
  - What caused the heat spike: nothing on the rig changed, and the logger shows no single process.

## D49 — A whammy that sounds like a bar: TONE3000's splice shifter, on a Floyd Rose curve

*Data:* `d49-whammy-candidates.csv` (`whammy_bench.py`, the D39 bench plus a 6–12 kHz measure), `d49-whammy-gestures.csv` (`whammy_audition.py`: the pitch each path played, per block). The audition renders are in `~/Music/fcb-rig/audition/d49/`, not in the repo.

- **Question:** the owner: "the whammy sounds really bad and unrealistic… I want a dive bomb effect… and moving the entire bar should be like a floyd rose range and no more and no less." Is there a better low-latency shifter than gx_detune (D39), and what should the pedal's travel do?
- **Search:**
  - **mod-splice-shifter:** an LV2 port of TONE3000's own MIT pitch shifter (`PitchShift.cpp`) for MOD devices. It has a continuous whammy mode, −24…+24 st, and a 20/30/40/60 ms buffer.
  - **Ruled out:** MOD's older SuperWhammy is about 40 ms (a forum report). LithiumLowChug only shifts down for drop tunings, and reTuner is ±3 st.
  - **Build and audit:** read before building: only audio code, no file, network or system calls. The owner built it into `~/.lv2`.
- **A Floyd Rose's range:** it dives until the strings are slack and pulls up 1–3 st, which depends on the setup (forum reports; no standard figure).
  - **No pull-up:** a treadle's rest has to be one of its hard stops for a foot to find it, so toe = rest and heel = slack.
  - **The curve:** bridge travel takes tension off the strings in proportion, and pitch goes as √tension. So the treadle follows 6·log₂(1 − k·travel), with k putting the heel at −24 st: a tenth of the travel is −0.9 st, half is −5.5 st, three quarters −10.5 st.
  - **One range on every preset:** the per-preset depths (−12 leads, −2 cleans, `whammy_st`) are gone.
- **Result, the shifters** (offline, the owner's DI):

  | | splice 20 ms | splice 30 ms | gx_detune realtime |
  |---|---|---|---|
  | 6–12 kHz kept at −2 st | −2.5 dB | −2.4 dB | **−77.8 dB** |
  | chord match −2 / −12 st | 0.96 / 0.87 | 0.97 / 0.88 | 0.79 / 0.78 |
  | pitch within 20 ¢, −2 / −12 st | 99 % / 97 % | 97 % / 91 % | 93 % / 84 % |
  | warble on a held note | 0.06 ¢ | 0.10 ¢ | 0.59 ¢ |
  | glide: median error / largest step | 1.8 / 8.2 ¢ | 7.8 / 7.8 ¢ | 6.1 / 21.4 ¢ |
  | CPU per 512 frames | 17 µs | 14 µs | 26 µs |

  - **At 0 st** the splice shifter's output is the input 2 ms late, bit for bit (null −300 dB). It reports 528 samples (11 ms) while shifting, and pick attacks re-sync early.
  - **Latency compensation:** Qtractor only applies a plugin's reported latency to a track that sets `plugin-list-latency` (qtractorTrack.cpp), and the session doesn't. So it doesn't delay the live path.
  - **−24 st:** the level holds (0.0 dB). YIN can't track that low, as expected.
- **The stage** (`qtractor_rig.whammy_stage`, `whammy.py`):
  - **Always in the path in whammy mode:** the splice shifter at 20 ms, Step 0, Mix 100. With no dry/shifted crossfade, gx_detune's WET/DRY fades, level trims and LATENCY nudge are gone, and with them the phasing of every fade.
  - **Off for the wah:** CC 118 (Activate) bypasses it in wah mode (the JP70). The router sends it with every rest.
  - **Disarming** glides home in 30 ms, like a bar let go, never a jump.
- **Audition:** `whammy_audition.py` drives both paths with the router's own state machine and the same gestures:
  - a held Boden chord dived to the heel;
  - B4 bar vibrato;
  - a JP70 D2 dived to slack.
  "Before" is what played until now (gx_detune, the straight −12 line, the fades); "after" is the new stage.
  - **Render:** `rigsim.py "Train of Thought" --exact` played both through the real preset (loudness −14.7 / −14.4 LUFS).
  - **A/B file:** `ToT-whammy-AB.wav`, each phrase old then new.
- **Not measured yet:**
  - **The owner's ear.**
  - **Live:** the stage in Qtractor and the round trip while shifting.
  - **Pick attacks after a deep dive:** how the tap's re-sync sounds.

## D50 — Small movements: a gentle wiggle, not autotune

- **Question:** the owner, on D49 live: "way better… doing smaller movements near the original note feels too much like autotune and less like a gentle whammy… it needs to be logarithmic or something."
- **Hypothesis:** two causes.
  - **Too deep near the note:** D49's curve follows the bar's physics from the first millimetre, so 10 % of the treadle was already −0.83 st. A bar wiggle is a sliver of a bar's travel, and a foot can't move that finely.
  - **Steps:** the router ramped each 7-bit pedal value over the gap since the last one, then held. A slow foot made a ramp–hold staircase, and stepped pitch is what pitch correction sounds like.
- **Method:** `experiments/whammy_feel.py` runs the router's state machine with no audio, sampled once per 10.7 ms block as Qtractor applies it. The gesture is a vibrato near the toe at 5 / 10 / 20 % of the travel, at 2 and 5 Hz, with the FCB sending a value whenever it changes (at most every 10 ms). Measured: vibrato depth, blocks where the pitch stood still while the foot moved, the largest jump between blocks, and pitch moves per second. Data: [d50-whammy-feel.csv](d50-whammy-feel.csv).
- **Result, before (D49):**
  - **Depth:** 40 / 83 / 180 cents at 5 / 10 / 20 % of the travel.
  - **Staircase:** pitch stood still in 11–22 % of the moving blocks at 5–10 %.
  - **Jumps:** the largest were 5.6–17.6 cents (35 at 20 %, 5 Hz).
- **Change:**
  - **The curve:** the treadle's travel is raised to `FEEL` = 1.7 before the bar's curve (`pedal_st`). 5 % is now about 5 cents, 10 % 16, 20 % 54, half −3 st, and the heel is still −24 (slack).
  - **Inertia:** the pitch follows the gliding goal through a one-pole lag, `TAU` = 20 ms, like a bar on its springs. So it keeps moving while the foot moves.
- **Result, after:**
  - **Depth:** 4.8 / 15.7 / 53 cents.
  - **Jumps:** the largest are 0.7 / 2.0 / 4.9 cents at 2 Hz, and 9.4 at 20 % / 5 Hz.
  - **Holds:** 0.4–7 % of the moving blocks from 10 % of the travel up. At 5 %, the 20 % of "holds" are moves under 0.05 cents inside a 5-cent wiggle.
  - **Heel slam:** −12 st after 48 ms (was 32), full depth after 116 ms (was 60).
  - A longer glide ceiling (120 ms) changed nothing: the pedal's messages already come within 60 ms.
- **Not measured yet:** the owner's ear on the live rig.

## D51 — The volume pedal: 14 bits and the same glide

- **Question:** after D50 the owner asked for "the same for the volume one too". EXP B is a volume stage on the Rig bus (D22), set through a 7-bit CC.
- **Finding:**
  - **The curve was right:** an audio taper, dB-linear from −40 dB just off the heel to 0 dB at the toe.
  - **Coarse steps:** Qtractor maps CC 7 *linearly* over the stage's gain, so the quiet end has only a handful of values. 5 % and 10 % of the travel both landed on CC 2 (−36.1 dB), and each step near the heel was 2.5–3.5 dB (`uv run fcb_router.py volume` prints both columns).
  - **Instant changes:** each value changed the gain at once, so a slow swell was a staircase, like the whammy before D50.
- **Change:**
  - **14 bits:** the router sends the volume as a 14-bit controller (CC 7 + 39, ALSA's CONTROL14, which Qtractor 1.6.4 captures as one 0–16383 value, `qtractorMidiEngine.cpp`). A step is 0.05 dB at −40 dB.
  - **Glide:** `fcb_router.Volume` glides between the pedal's 7-bit values over the gap since the last (5–60 ms), and the gain follows through a 15 ms one-pole lag in dB, so swells stay even. Silence is −90 dB inside the glide, which reaches 14-bit 0.
  - **The board** reads a `("volume", raw, dB)` status, coalesced with the other pedals (D47).
  - **No collisions:** CC 7 and CC 39 are on no TONE3000 MIDI map.
- **Result** (`test_a_volume_swell_slides_in_fine_steps`): a 4 s swell from the heel, one pedal step every 31 ms, sampled once per 10.7 ms block. From the −40 dB floor up, no block rises more than 0.6 dB and none falls, against 2.5–3.5 dB jumps for the 7-bit CC. It ends at 0.00 dB.
- **Not measured yet:** the owner's ear, and the stage's gain on the live rig.

## D52 — Silences that weren't: the gate's slow close, and ToT's boom

- **Question:** the owner: "TOT electric still sucks… I can't hear notes well at all… a weird low end eating all the sound… across the board", then, on the auditions: "a lot of noise… turning silences into just a wall of sound".
- **Method:**
  - **Live recording:** 60 s on Octavarium, the owner playing phrases and stopping. Recorded read-only through `pw-record` links: the dry input and the Rig bus out.
  - **Gate:** that dry input run through `qtractor_rig.gate_params` offline (`gate_bench.run`).
  - **ToT:** rigsim renders of the three album presets on the Boden's take (+8.7 dB, its Guitar Match) and the JP70 DI. 1/3-octave shares are compared with I&W and Octavarium, which the owner says sound right. A coordinate search over ToT's tone.csv row ran on what-if sheets, and three loudness-matched auditions (`~/Music/fcb-rig/audition/d52-*`).
- **Result, the "wall":**
  - **The gate stays open after the strings stop:** in the pauses, the dry input fell to −71 dBFS, but the rig's output held at playing level (−20 dBFS) for 250–300 ms. Then it dropped 11 dB at once and the room reverb decayed at about 60 dB/s. About 12 s of the 60 had a loud output over silent strings.
  - **The cause:** with D45's 6 dB zones and 100 ms release, a string's ring-down sat half-open in the gate's zone, and the high-gain amps turned it into full-level sound. The simulation reproduced it: shut after 255 ms median.
  - **Release is what matters** (`d52/gate_release.py`): 100 / 60 / 30 / 15 ms shut in 225 / 120 / 50 / 30 ms. The zones and hold barely matter, and playing is unchanged (0.00 dB) in every case.
  - **The fix:** 1 dB zones, 20 ms hold, 30 ms release (15 ms risks clicks on B1, whose period is 16 ms).
  - **Re-test on D45's bench:** at −54 dB the idle noise is now fully cut (−72 dB, was −26 with the 6 dB zones). No reopening at margins of 6 dB and up. Decays and playing are untouched.
- **Result, ToT** (Boden take, ToT minus the mean of I&W and Octavarium): +6.6 / +8.0 / +4.3 dB at 63 / 80 / 100 Hz, and −4.5 / −10.1 / −8.5 dB at 250 / 315 / 400 Hz.
  - **Why it went unchecked:** two Road Kings, no Mark on either side. D38 scored against the record only from 250 Hz up (the stem was muddy below), so the boom was never constrained.
  - **The search:** eq_100 −6 (a low shelf on both cabs) and eq_250 +4 were the only moves beyond the render noise (±0.15 dB RMS over three repeats). They took the RMS distance from 4.2 to 3.2.
  - **Shipped:** **eq_100 −6 only.** −0.1 LUFS, the low share −0.7 dB, centroid +72 Hz. The 250 Hz fill is in the classic mud region and made the preset darker (centroid −300 Hz); that is the owner's call by ear.
- **Result, the guitar:** through all three presets the Boden is +1.5 to +5.8 dB at 100–500 Hz and −1 to −2.5 dB above 1 kHz against the JP70. This is confounded by the take (C standard, other notes). Its calibration matched level only. A tone match needs the same phrase on both guitars (D37).
- **Not measured yet:**
  - The new gate live.
  - The room reverb on ToT and Octavarium (verb_db 4.5, I&W 0.5): after the gate shuts it rings about 13 dB under the playing. It is unchanged here.

## D53 — Reverb, gate placement, input level, presence and hum: what the owner heard

*Scripts:* `d53/` (as run; they read the live takes in /tmp and the owner's captures, which aren't in the repo). The auditions are in `~/Music/fcb-rig/audition/d53-*.wav`.

- **Question:** after D52 the owner said ToT was "way better… but i think i still hate this reverb", then: "there's still this electric hot sound during silences… it feels like everything is super abrupt from extreme silence to extreme loudness."
- **Method:** the owner's 60 s live take (D52, after the fix: 44.5 s of playing on ToT with pauses), gated as the rig does. It was rendered through ToT with rigsim, with offline changes after it, and the auditions loudness-matched and played on the rig's interface.
- **Reverbs** (four versions: the current Lexicon 480L Small Wood Room IR; dry; Zita-Rev1, a small room 1.2 / 1.0 s with 300 Hz −8 dB and 4 kHz −4 dB in the tail; Zita dark hall 2.2 / 1.8 s): "they all sound similar… zita is fine." The reverb isn't the problem. **Not changed.**
- **Gate after the amp, keyed by the dry guitar** (Decimator G-String style, simulated with a 120 ms fade): the tail fell 20 dB in 320 ms, against 130 ms with the gate before the amp. The owner: "first has original hot sound… second has a new extra robotic sound in addition." **Rejected.** Qtractor could not host it anyway: its LV2 host connects only as many inputs as the track has channels (`qtractorLv2Plugin.cpp`), so a sidechain stays unconnected. LSP's stand-alone JACK apps are not installed.
- **The Boden's input level:** the stored Voice 2 calibration (+8.7 dB) came from 11 s with 1 paired note, rated low. With D46's pairing:

  | take | played | paired notes | quality | match gain |
  |---|---|---|---|---|
  | live, after D52 | 50 s, 219 attacks | 15 | good | +3.1 dB |
  | live, earlier | 28 s, 70 attacks | 10 | good | +6.1 dB |
  | D45 take | 9 s, 7 attacks | 0 | low | +3.7 dB |

  - **Measured:** through ToT, +8.7 → +3.1 dB moved the output 0.3 dB, with the same fizz (−26.1 / −26.2 dB) and the same dynamics. The amps are saturated either way, while the noise reaching them falls with the input.
  - **The owner** (on +3.1): "made the problem less bad, but also killed the guitar tone a bit."
  - **Proposed: +5 dB**, between the two good takes. **Not applied:** the profile is the owner's.
- **ToT's presence:** ToT is the only album preset with +4 dB at 3.5 kHz (D38's match to the record). It has the most 2–5 kHz (−5.8 dB against −7.4 for I&W and Octavarium) and the most fizz (−25.2 against −28.5 / −26.8 dB). With it removed, ToT measures like the other two (2–5 kHz −7.8 dB, centroid 881 Hz). The owner: "second was actually worse." **Kept.** eq_8k −2 / −4 changed nothing beyond the render noise.
- **Hum:** mains harmonics carry 28–58 % of the Boden's idle noise power (two live takes, about −71 dBFS idle), mostly 180 Hz (−3.5 to −7.3 dB of it), then 60 Hz.
  - **Notches** (Q 25) at 60–360 Hz before the amp cost the notes 0.6 dB and did not lower the mains-harmonic energy in ToT's output (−13.3 → −10.8 dB). Notes in C standard sit near those harmonics, so the measure can't separate hum from music.
  - **Not shipped.** A hum source on the interface's ground (the laptop charger, a ground loop) is untested.
- **Conclusion:** nothing here changes the rig.
  - **Kept:** the reverb, the gate's place before the amp, and ToT's presence.
  - **Open:** the Boden's input level (+5 dB proposed), whether the charger is the hum, and which sound "hot electric" means (fizz on the notes, buzz under them, or hiss between them).

## D54 — Practice: a Section looped slowed down, pitch unchanged (the Shorts bank)

*Scripts:* `d54/speed_pitch.py` (offline, nothing plays) → `d54/speed_pitch.csv`. The tests are in `guitarmood/tests/test_practice.py`.

- **Question:** the owner asked for "a practice mode that would allow me to also auto speed up hard parts. start at say 50% speed and slowly build up… No video recording at all until I choose so". Can the rig loop a song's Section at 50–100 % with the pitch unchanged, from the FCB, without touching the rig's audio graph?
- **Design (the owner's choices):**
  - Bank 9 is the **Shorts bank**. The owner: "pick say a preset from bank 0 and then turn on practice mode by going to bank 9… entire bottom switches change but preset stays and top switches stay too, expression pedals etc still work".
  - SW1 is Practice on/off, SW2 and SW3 change the speed by −5 / +5 % (a footswitch nudges it; no automatic ramp), and SW4 and SW5 are reserved for Takes.
  - The whole Section loops. Practice records nothing.
- **Method:**
  - `fcb_router.Translator` turns bank 9's SW1–5 into `("shorts", "press", action)`. Its SW6–10 replay the layout of the bank of the last preset switch pressed (or of the playing PC).
  - `practice.Practice` runs **mpv** on JACK. mpv loops the Section with `--ab-loop-a/b`, changes the speed live over its IPC socket, and stretches time with Rubber Band.
  - It joins Qtractor's quantum (512) and connects to the interface Qtractor plays through. Checked silently with digital silence: `Practice:out_0/1 → Scarlett playback_FL/FR`.
  - The Record is levelled over the Section to −16 LUFS (ffmpeg ebur128), capped so its true peak stays at −1 dBFS or below.
- **Result** (a 440 Hz tone, cue 1 s, end 3 s, one extra pass):

  | speed | Rubber Band: s (expected) | peak | scaletempo2: s | peak |
  |---|---|---|---|---|
  | 50 % | 14.09 (14.00) | 440.0 Hz | 13.99 | 440.0 Hz |
  | 75 % | 9.42 (9.33) | 440.0 Hz | 9.32 | 440.0 Hz |
  | 100 % | 7.09 (7.00) | 440.0 Hz | 7.00 | 440.0 Hz |

  - **Pitch** is exact at every speed.
  - **Timing:** Rubber Band adds a constant 0.09 s (its latency), which doesn't matter for practice.
  - **Live:** at 55 %, the player wraps from about 3 s back to the cue (test). The speed and gain are remembered per Section across restarts.
- **Conclusion:** Practice uses Rubber Band, the higher-quality stretcher for music at 50 %. A tone can't tell it apart from scaletempo2 here.
- **Not measured yet:**
  - How a real Record sounds at 50 % (transients and reverb tails), by the owner's ear.
  - Xruns on the rig with the player running (a JACK client at the same quantum; expected none).
  - The click at the loop seam.

## D55 — Takes: SW4 records the rig, the song and every Angle at once (the Shorts bank)

*Scripts:* `d55/angles_bench.py` (a fake phone on localhost; nothing plays, no camera is opened) → `d55/angles_bench.csv`. The tests are in `guitarmood/tests/test_practice.py` and `guitarmood/tests/test_angles.py`.

- **Question:** the owner: "fcb switch starts the song, the video recordings, and everything else at the same time. Then I press stop and it handles the pausing/stopping of all that." Can one footswitch start the rig's recording, the song from the Cue Point and every camera, with no encoding beside the rig, and notice a camera that drops?
- **Design (the owner's choices, ~/Projects/shorts docs/plan.md):**
  - **SW4** starts a Take. Practice stops, and the Section plays once at 100 % from the Cue Point. It ends by itself at the Section's end; then SW4 keeps the Take and SW5 discards it. Mid-Take, SW4 = stop + keep and SW5 = stop + discard.
  - The rig records three things: Rig Print, DI and a new **Record Print** track. That track is a muted, armed bus fed by the player's JACK ports (`Practice:out_0/1`, linked with `pw-link` when the player starts), so the song lands sample-aligned with the guitar.
  - **Angles** are copied, never re-encoded (docs/adr/0001). An iPhone runs Moblin and sends SRT to a listener that relays to local UDP and writes nothing; a Take's recorder copies the UDP stream to `<angle>.ts`. The BRIO's MJPEG and its ALSA mic go to `wide.mkv`.
  - A Take is `~/Music/fcb-rig/shorts/takes/<section>/<time>/`. It holds the session's new WAVs hard-linked (no extra disk), the Angle files and `take.json`; `keeper` links to the Section's last kept Take.
- **Method:**
  - A controller test with fakes (player, transport, Angles) for every SW4/SW5 path, a dropped Angle and no rig.
  - A real SRT round trip (test, and the bench below).
  - A real mpv held paused at the cue, then played once to `--end`.
  - The BRIO's modes, read with `v4l2-ctl --list-formats-ext`.
- **Result** (`d55/angles_bench.csv`, 5 trials, 1080x1920 H.264 at 30 fps and 12 Mbit/s):

  | | median | range |
  |---|---|---|
  | recorder's first bytes after SW4 | 0.95 s | 0.95–0.96 |
  | a vanished phone counted as dropped | 1.51 s | 1.50–1.51 |
  | CPU, relay + recorder (one core = 100 %) | 3.5 % | 3.3–4.0 |
  | disk | 1.25 MB/s | |

  - The file is as long as the Take (12.7 s over 12.7 s of wall time): the recorder's ~1 s of probing is buffered and written, not lost. The stream comes out untouched (`h264,1080,1920`).
  - **The BRIO gives 1920x1080 MJPEG at 30 fps at most** on this laptop; its 4K modes are YUYV only, and too slow over USB 2.0. The plan assumed 4K30 cropped to 1215x2160. Mounted on its side, the Wide Angle is a full 1080x1920 instead.
  - A paused mpv holds at the cue (within 0.05 s) until `play()`, then ends on its own at `--end`.
  - All 232 GuitarMood tests pass.
- **Conclusion:** a Take costs the laptop about 3.5 % of a core per phone, and about 4.5 MB/s of disk for three Angles. A dropped camera is said within 1.5 s, while the Take keeps going.
- **Not measured yet:**
  - **A real Take on the rig:** xruns with the player and three recorders running, and whether the Record Print WAV lines up sample-for-sample with the Rig Print.
  - **Real iPhones over Wi-Fi:** Moblin's HEVC bitrate, SRT loss and reconnects. The bench is localhost only.
  - **Sync of video to audio:** each Angle's clock against the rig's. The render step will align them from a sound both share: the BRIO mic, and each phone's own audio track, against the Record Print.
  - The BRIO through the recorder (not opened here: it may be in use).

## D56 — "Slowed down it goes slightly out of tune": Rubber Band out, WSOLA (YouTube's) in

*Scripts:* `d56/tune_bench.py` (renders through mpv offline: nothing plays), `d56/tune_shift.py`, `d56/flutter.py`, `d56/record_tuning.py` → `d56/results.csv`.

- **Question:** the owner: Practice at 50 % sounds "slightly out of tune", and "YouTube does a better job when slowing down". Is the slowdown detuning?
- **Method:**
  - 20 s of the In the Name of God Backing (8:36.6), rendered through mpv at 100 / 75 / 50 %: Practice's chain (Rubber Band `finer`), its other settings (`faster`, `pitch=quality`, smoothing + long window), and `scaletempo2`.
  - Each render's pitch shift: the lag that best aligns its long-term spectrum (CQT, 10 cents per bin) with a plain decode's.
  - The records' own tuning against A440, over whole songs.
  - Flutter on held notes of the Demucs bass stem (pyin).
- **Result:**
  - **No detune:** Rubber Band shifts by −0.5 c at 50 % (0.0 c at 100 %), whatever its settings; scaletempo2 −0.6 c.
  - **No flat record:** In the Name of God is +3 c, As I Am +1 c. A single 20 s excerpt read −10 c, which a whole-song measure doesn't support.
  - **Flutter** on the bass stays under the detector's 10-cent steps (90th percentile 2.4–4.8 c at 50 %).
  - The owner, asked by ear: only when slowed, and YouTube sounds better. In the browser, YouTube slows with Chromium's WSOLA, and mpv's `scaletempo2` is a port of it.
- **Conclusion:** the pitch was never off; Rubber Band's phase vocoder smears attacks and chords at 50 %, and that reads as "out of tune". Practice now stretches with **scaletempo2** (`practice.STRETCH`; `SHORTS_STRETCH=rubberband` brings D54's back). D54's bench already showed scaletempo2 keeps 440.0 Hz and the right lengths at 50–100 %.
- **Not measured yet:** the owner's ear on scaletempo2 at 50 % (the deciding test), and transients, where WSOLA can stutter on drums.

## D57 — The song studio: Backings and Sections without an agent at the keyboard

*Code:* `studio.py` (songs, the Backing queue, Sections), `studio_analysis.py` (what's where in a song), `guitarmood/.../suggest.py` (Ask Claude), `StudioView.qml`. *Data:* `d57/results.csv`.

- **Question:** the owner wants everything in the UI. Can GuitarMood add a song, make its Backing and find a named part with no agent doing it by hand, and without Demucs ever running while the rig plays?
- **Design** (the owner's choices):
  - **Adding a song:** a file picker or drag-and-drop.
  - **Backings:** queued, never run while the rig is live.
  - **Finding a Section:** "auto-suggest, then adjust", by a Claude job built like VIBE's.
- **Method:**
  1. **The Backing worker (As I Am):**
     - The worker is detached (`systemd-run`, nice 19, idle I/O). It holds a job while `pgrep -x qtractor` finds the rig, and freezes a running Demucs with SIGSTOP the moment the rig starts.
     - As I Am's Demucs stems ran through `studio.adopt`, the worker's last step.
  2. **The pause:** a fake Demucs that prints Demucs' progress bar, stopped while a fake rig was "live".
  3. **Ask Claude, blind:** "the unison, part 1" of In the Name of God, with an empty Section library, so the owner's answer (7:50.6–8:36.6) wasn't in its prompt.
- **Result:**
  - **The As I Am Backing:** its length matches the song's (467.93 s vs 467.92 s). The solo drops from −7.6 to −11.7 LUFS without the guitar. Demucs took 2.3 min for the 7:48 song; the adopt step took 2.4 s.
  - **The pause:** progress froze for exactly as long as the rig was live.
  - **The analysis:** `studio_analysis.py overview` reads a 14-minute song in 15 s. Its segment boundaries fall at 7:36, 8:09, 8:36, 9:14 and 9:22, where the owner hears the unisons and the solo at 7:50, 8:37, 9:15 and 9:22.
  - **Ask Claude:**
    - The proposal: **8:08.3–8:36.6**, in 1.2 min, for $0.52.
    - **The end is exact** (516.6 s, the owner's own).
    - **The start is 17.7 s late:** it took the 8:08 boundary, where the tempo and mix change, for the unison's start.
    - It said "low" confidence and named 8:36 as the alternative.
  - **The job couldn't write its `result.json`** in this test: the test job folder sat under `~/.claude/`, which Claude Code protects. `suggest.result` now also reads the proposal from the job's last message.
- **Conclusion:**
  - **Backings work with the rig safe.** They need no agent and never compete with it for the CPU.
  - **Claude is a placement aid, not an oracle.** It lands the markers within a phrase, and the studio is built for the second step: listen, drag, save.
  - **The waveform helps the eye do the rest.** It shows the song's loudness (RMS over the loudest 30 dB; a mastered song is a brick in peaks), with the guitar stem's loudness on top.
- **Not measured yet:**
  - The owner using the studio.
  - The native file picker on Hyprland and drag-and-drop from the file manager.
  - The preview through the interface (the tests play to `--ao=null`).
  - A real Demucs paused mid-run by a real rig start.
  - More blind parts, enough for a hit rate.

## D58 — The render: a kept Take becomes a finished Short with no editing

*Code:* `render.py`, plus a "render" job kind in `studio.py`'s queue. *Scripts:* `d58/synth_take.py` (a synthetic Take) and `d58/bench.py` → `d58/results.csv`, `d58/encode_speed.csv`. *Tests:* `guitarmood/tests/test_render.py`.

- **Question:** the plan says "the owner presses record, plays well, and is done; Claude does every edit". Can a kept Take (several cameras + the rig's WAVs) become a 1080x1920, 60 fps, mastered Short, in sync and cut on phrases, with nobody editing and never while the rig plays?
- **Design** (the plan's choices, `~/Projects/shorts/docs/plan.md`):
  - **Sound:**
    - The Short mixes the Backing, the stereo Rig Print, and a Dry Blend of the DI at −18 dB under the Rig Print (`DRY_BLEND_DB`).
    - The guitar sits at the Record's guitar-vs-Backing ratio + 3 dB. The ratio is measured in LUFS over the Section, from the Demucs guitar stem against the Backing; with no stem it falls back to −3 dB.
    - Mastering is a gain to −14 LUFS, then `alimiter` at 4x the rate to −1.5 dBFS, with one correction pass.
    - The mix alone is cached as `preview.wav`.
  - **Timing:**
    - The Record Print, cross-correlated with the Record, places song time in the Take.
    - The Short runs from `first_note` to `end`, in whole frames at 60 fps. Over 59.5 s is refused; outside 25–55 s gets a warning.
  - **Sync:**
    - Each Angle's own audio is cross-correlated (GCC, PHAT-0.8, 16 kHz, ±10 s) against the Take's Record Print, Rig Print and DI, and the most confident wins.
    - An Angle with no usable audio is placed by its recorder's clock (file mtime minus length), and the render flags it.
  - **The edit (`cut_list`, a pure function):**
    - Phrases are a power-of-two number of bars that lasts 3–6 s, cut on downbeats. The bars come from `studio_analysis`, with bar 1 put on the first note; else from the Section's bpm.
    - Each phrase gets an Angle from the DI's onsets:
      - **Wide** for the first and last phrase, and for fewer than 2 onsets/s.
      - **Fretboard** for 6 or more onsets/s, or for 2–6 when they're uneven.
      - **Picking** for 2–6 steady onsets/s.
    - The cut list falls back to another Angle that covers the phrase, never uses a dropped Angle, and cuts away from any shot longer than 9 s. With one Angle there are no cuts.
  - **Picture:**
    - Each shot is framed by `angles.vertical_filter`, exactly what the CAMERAS panel previews, then `fps=60`. The BRIO's 30 fps frames are doubled.
    - Encoding is libx264 medium, crf 18, yuv420p (the BRIO's full range brought to TV range), AAC 320k at 48 kHz, `+faststart`.
    - `thumb.jpg` is taken at the loudest 0.4 s, from the Wide or Fretboard Angle.
  - **When:**
    - `queue_render` puts a "render" job in the Backing queue. Old job files read as "backing".
    - The worker waits while `qtractor` runs, and the encode's process group is SIGSTOPped whenever the rig goes live (`studio.pausable`, now shared with Demucs). Every ffmpeg runs at nice 19.
- **Method (everything here is synthetic; no real Take exists yet):**
  - `synth_take.py` writes a fake Record: drums and bass, plus a guitar part playing, per two bars, chords, fast 16ths, steady picked 8ths, then chords. It also writes the Record's Backing and guitar stem, a Section at 120 bpm with a 4 s run-in, and a Take:
    - Qtractor's real file names (`rig-Rig_Print-1.wav`, `rig-DI-1.wav`, `rig-Record_Print-1.wav`).
    - The Record Print starts `lat` s late.
    - Two "phones": H.264 + AAC, MPEG-TS, 1080x1920 at 60 fps.
    - A "BRIO": MJPEG + FLAC, Matroska, 1920x1080 at 30 fps.
  - Each camera starts at a known offset. Its audio is a fake room mic: Record Print bleed, the strings (the DI, brightened) and noise. Its picture is a solid colour that flashes white for one frame at Short times 0.5, 1.5, 2.5 s and so on.
  - `bench.py` renders four Takes at full size with the real settings (offsets −1.33 to +0.50 s, `lat` 0 to 0.31 s, 32 and 48 s Shorts, one with the room noise only 14 dB under). It then reads back the offsets, loudness, ffprobe and every flash in the output.
  - The bench uses the Section's bpm. Separately, one `uv run render.py now` ran with librosa (`studio_analysis`).
- **Result** (`d58/results.csv`):

  | | result |
  |---|---|
  | Record Print offset error | 0.0 ms (every trial) |
  | Angle sync error | −0.2 to +0.1 ms (12 of 12 camera-trials); confidence 313–333 σ, 46–48 σ in the noisy room |
  | flashes in the output | 32/32, 32/32, 48/48, 32/32; phones on the exact frame, the BRIO 0 or 2 frames later (its 30 fps grid) |
  | the edit | 0–4 wide, 4–8 fretboard, 8–12 picking, then wide; a 12 s wide run is cut at 9 s to fretboard |
  | loudness | master −14.0/−14.1 LUFS, true peak −1.4 dBTP; the mp4 (AAC) −14.1 to −14.2 LUFS, −1.1 to −1.2 dBTP |
  | guitar vs Backing | the Record −2.3 dB → the Short +0.7 dB |
  | phones (mono sum) | 0.5 dB quieter; the low end (< 100 Hz) is 45 % of the energy (the fake kick and bass are pure lows) |
  | shape | h264 1080x1920 60/1 yuv420p + AAC 48 kHz 315 kbit/s; length = end − first note to 0 frames (1920 and 2880 frames) |
  | render time | 14–21 s wall for a 32 s Short, 30 s for 48 s (58–135 s of CPU); solid colours encode fast |
  | x264 on a busy picture | 13.3 s per 10 s of 1080x1920 at 60 fps (`d58/encode_speed.csv`): about 1.3x the Short's length |

  Found and fixed on the way:
  - **Seeking in an MPEG-TS lands seconds off.** Its demuxer seeks by a byte estimate: `-ss 8.51` gave frames from 12.5 s, and a whole shot showed the wrong moment while the flashes didn't move. Each Angle is now stream-copied into Matroska first (no re-encode), and probed, synced and cut from that copy, which seeks through its index.
  - **AAC priming:** a phone's audio starts 21.3 ms (1024 samples) before its first frame. Sync measures in file time, so it comes out right: offset + the video's start = the camera's true offset, within 0.2 ms.
  - **librosa's bar 1 was two beats off** on the synthetic song: its kick plays on both 1 and 3, so the phase is ambiguous. The cuts fell at 3/7/11 s instead of 4/8/12. The studio snaps a Section's first note to a bar, so when the first note sits on one of the song's beats, that beat is bar 1. With that, the cuts fall within librosa's 23 ms beat step of the phrase starts (4.017/8.033/12.033 s).
  - The BRIO's MJPEG is full-range (`yuvj420p`) and was carried into the output; now it is converted to TV range.
  - GuitarMood's suite: 291 tests pass, 18 of them the render's. `test_practice.py::test_mpv_loops_the_section_at_speed_silently` failed once at nice 19 under load, then passed alone.
- **Conclusion:**
  - The render does what the plan asks on synthetic media. Every camera is in sync within a fraction of a millisecond, and a bar-cut edit follows the playing.
  - The sound lands at −14 LUFS with its peaks under −1 dBTP, and the guitar sits at the record's ratio + 3 dB.
  - It is length-exact and runs only while the rig is closed.
  - A real 50 s Short should take a minute or two at nice 19.
- **Not measured yet:**
  - **A real Take:** the iPhones' HEVC over SRT, the BRIO's mic, and how much of the Record (headphone bleed) and the strings each really picks up. The real sync confidence is unknown; the noisy-room trial is the only stand-in.
  - **Clock drift** between the cameras and the interface over 60 s: the synthetic clocks don't drift.
  - The cut rules' **taste** (the thresholds of 6 and 2 onsets/s, steadiness 0.6, 9 s shots), and whether real DI onsets separate runs from riffs as cleanly.
  - The Record-guitar-ratio + 3 dB and the −18 dB Dry Blend **by ear**, on a phone and in a car.
  - Harmonics for phones and the car/subwoofer curve: still TODO (the report says so).
  - A real Qtractor start pausing a real encode: the pause is Demucs' code, already tested.
  - The clock fallback's accuracy.
  - VAAPI encoding: not used.
  - GuitarMood's UI for Takes and Shorts: the interface is here, not wired.

## D59 — "How close am I": scoring a slowed-down practice pass against the record's own guitar

*Code:* `coach.py` (`score()` and `uv run coach.py score DI.wav SECTION.json SPEED`), `studio_analysis.cached_features`. *Scripts:* `d59/synth.py` (the synthetic performances), `d59/bench.py` → `d59/results.csv` (the grid) and `d59/bias.csv`, `d59/pitch.py` → `d59/pitch.csv`, `d59/variants.py` → `d59/variants.csv`, `d59/sanity.py` → `d59/sanity.csv`, `d59/runtime.csv`. *Tests:* `guitarmood/tests/test_coach.py`.

- **Question:** after each Practice pass, can the laptop say how close the owner's playing (their DI) was to the record's guitar part (the Demucs guitar stem), per bar, in a few seconds, and say when a pass is clean enough for a speed trainer to move on?
- **Design:**
  - **Time:** a DI moment `di_t` is song time `cue + di_t × speed + latency`. The latency (song time, ±400 ms) is the peak of the cross-correlation of the DI's and the stem's onset-strength envelopes on a 1 ms grid; then the matched notes' median offset moves it by at most 30 ms.
  - **The stem's own clock (D60):** Demucs stems of an mp3 run 25.06 ms late against the mp3 as mpv plays it, so stem times are read as `song_t = stem_t − stem_lag`: `studio.stem_lag(song)` once it lands on main, else 25.06 ms for an mp3 Record (`--stem-lag-ms` overrides). The bench below scores on the stem's own clock (`stem_lag = 0`), because its truth is the stem.
  - **Notes:** the stem's onsets between `first_note` and `end` are expected, the DI's are played (librosa onset strength, 46 ms spectra, 5.8 ms frames). Each note's pitch is the harmonic-sum peak of its CQT in the 100 ms after the attack.
  - **Matching:** one-to-one and in order, within ±60 ms of song time, by dynamic programming (fewest unmatched, then the least total timing error).
  - **Score** `100 × N × (0.7 + 0.3 T)`: N = (right-pitch hits + ¼ wrong-pitch hits) / (expected + extra / 2); T = mean of max(0, 1 − |dt| / 60 ms) over hits.
  - **Clean:** ≥ 93 % of the notes hit, ≤ 10 % extra, ≥ 75 % of hits within ±25 ms, ≥ 90 % right pitch class, latency confidence ≥ 0.05.
  - **Bars:** from the song's cached downbeat grid (`studio_analysis`), else 2 s windows. A bar is weak under 80 % hits or past ±25 ms mean.
- **Method (all synthetic: nothing here is the owner playing):**
  - **Two kinds of truth:**
    - **"synth":** a made-up 16-bar line at 130 bpm (16th runs, chugs, power chords, held notes, rests). Its stem is bright plucks through tanh distortion and a cab low-pass, with a saw "keyboard" doubling the unison bars. Both sides' notes are known.
    - **Three real stems** (In the Name of God unison 1 and main riff, As I Am solo): the truth is coach's own transcription of the stem. So these test the DI side, the latency and the matching on a real record's envelope, not the stem transcription.
  - **The passes:** a clean pluck DI (additive harmonics + a pick burst), re-synthesised at `(song_t + jitter − cue − latency) / speed` with latency +137 ms, at 50/75/100 %, σ = 0/10/30/60 ms (song time). Errors on/off: 10 % of notes dropped, 5 % moved 1–2 semitones, about 1 extra note in 40 in the gaps.
  - **"owner-di":** the same passes built from 81 notes cut from the owner's own palm-muted DI (`di-palm-b.wav`, read-only), resampled to pitch. pyin agrees with the grains' pitch labels on 71 of 76 voiced grains.
  - **Sanity on the real records:** each Section's stem as the "DI" (at 100 %, and at 50 % through ffmpeg's WSOLA `atempo`), and another part of the same song in its place.
- **Result** (`d59/results.csv`, 112 passes; latency error = estimate − 137 ms; counts = scorer − truth):

  | pass (pluck DI) | latency error, max | hit − truth, max | extra − truth, max | mean timing error, max | score: σ 0 / 10 / 30 / 60 ms | clean |
  |---|---|---|---|---|---|---|
  | σ ≤ 10 ms, no errors | 10.5 ms | 5 | 0 | 1.5 ms | 96–100 / 94–96 | 24/24 |
  | σ ≤ 10 ms, errors | 10.5 ms | 4 | 0 | 1.5 ms | 83–87 / 81–84 | 0/24 |
  | σ = 30 ms | 10.0 ms | 60 (the As I Am solo) | 14 | 4.5 ms | — / — / 62–82 | 0/24 |
  | σ = 60 ms | 426 ms | 59 | 157 | 3.9 ms | 19–53 | 0/24 |

  - **Latency within ±10.5 ms** wherever σ ≤ 30 ms: up to +10 ms on the synth stem, −10.5 to +5 ms on the real ones. It's the gap between where the onset detector lands on a clean DI and on a distorted mix. At σ = 60 ms it can lock onto the neighbouring 16th (−400 ms on unison 1), and its confidence doesn't always say so.
  - **Notes:**
    - At σ ≤ 10 ms, with or without errors: extras exact, hits within 5 of the truth (out of 164–524 notes).
    - At σ = 30 ms: within 9 notes on synth and unison 1. The main riff reads 22–30 fewer hits, and the As I Am solo 41–60 fewer. The solo's runs are 52–64 ms apart, so a ±60 ms window can't tell a sloppy note from its neighbour.
    - Fast notes resolve: the solo's 52 ms runs at σ = 10 ms come out 0–5 hits short.
  - **Mean timing:**
    - Within ±4.5 ms of the truth on every pass at σ ≤ 30 ms; abs_ms within 2.6 ms of the truth on average.
    - A constant lean can't be measured (`d59/bias.csv`). A player 20 ms late on every note reads −2 to +2 ms with the latency estimated, and +12 to +29 ms when the true latency is passed in (the ±7–10 ms detector gap again).
  - **Score:**
    - Falls monotonically with jitter on every source (e.g. unison 1: 99.6 → 95.6 → 80.7 → 19.7).
    - Errors cost 7–13 points at σ ≤ 30 ms. The one exception is synth at σ = 60, where a locked-wrong latency scored the clean pass lower (39.9 vs 42.1).
    - Clean fires on 24/24 passes at σ ≤ 10 ms with no errors, and on none with errors or at σ ≥ 30 ms.
  - **Pitch** (`d59/pitch.csv`, σ = 10 ms):
    - The first rule ("the played class has ≥ 50 % of the stem's chroma") caught only 78 of 150 wrong notes, because the previous note still rings in the stem's window.
    - The rule kept ("the stem note's class, or ≥ 80 % of its chroma") catches 139 of 150. It flags 80 of 2,983 right notes, 74 of them in the As I Am solo.
    - A shorter CQT (filter scale 0.5) caught fewer (76 of 152).
    - This run predates the final onset settings (below), so its note counts differ slightly from the grid's.
  - **The owner's DI grains, a warning:**
    - Timing and counts hold: latency within 10 ms, hits within 9, extras within 12.
    - But pitch_ok reads only 0.63–0.82 with no wrong notes, so clean never fired (0/16). The grains are palm-muted B1–C#3 notes resampled up to three octaves, a 50 ms chirp by the top of the range. Either that makes them unrealistic, or the pitch reading fails on a real DI; this bench can't tell which.
  - **Sanity on the real records** (`d59/sanity.csv`):
    - **Each stem against itself at 100 %:** 98–100 % hits, latency within 1.2 ms, abs 0.9–3.9 ms, scores 82.5–90.8. Not 100, because the DI-tuned detector (30 ms minimum gap, 45 dB gate) finds 49–91 extra onsets in a distorted, Demucs-made signal.
    - **Against another part of the same song:** 18.5–24.3. The hits alone would have said 59–89 %, since any onset in a dense riff lands within 60 ms of some note; pitch_ok (0.13–0.26) is what separates them. That is why a wrong-pitch hit counts ¼.
    - **The stem at 50 % through atempo:** reads +19 to +23 ms of latency (WSOLA's own delay), with hundreds of extra onsets from its splices. The owner's live DI is never stretched, so this doesn't apply to real passes. It does say a time-stretcher's delay shows up as latency.
  - **Speed of the scorer** (`d59/runtime.csv`): `nice -n 19 uv run coach.py score` takes 1.6–2.3 s of wall time for a 67 s pass (the As I Am solo at 75 %), import included. In process it's 0.2–1.2 s a pass.
  - **The FFT size** (`d59/variants.csv`): 2048-point spectra lost 19–64 notes of the As I Am solo, and 512 split plucks into extras on synth, so 1024 it is. That run predates two later fixes: the DI's minimum onset gap of 30 ms, and pre-max at half the gap. In a check run, those took the solo's misses from 36–43 to 2.
  - All 330 GuitarMood tests pass.
- **Conclusion:**
  - On synthetic passes the scorer does what the speed trainer needs: latency within ~10 ms, notes within a few, timing within 5 ms, and a score that falls with jitter and errors.
  - A clean pass means "≥ 93 % of the notes, on pitch, mostly within ±25 ms". At σ = 10 ms it fires on every clean pass and never with 10 % of notes missed.
  - Mean timing is relative to the player's own average unless the system latency is measured once and passed as `latency_ms`. Per-bar `mean_ms` still shows where he rushes or drags.
- **Not measured yet:**
  - **The owner's real playing:** every pass here is synthetic. On a real pass, a perfect take may score under 100: stem transcription errors, Demucs artefacts, the ¼-weighted pitch.
  - **The pitch reading on a real DI** (above): whether clean ever fires for them. If it doesn't, the first fix is to loosen `CLEAN["pitch_ok"]`, or to read pitch with pyin on the DI side.
  - **Unisons with keyboards:** Demucs leaves keys in the guitar stem, and a keys-only note there counts as expected. The synth stem's saw doubling only tests unison notes that land together.
  - **The real capture's latency** (its sign and size), and mpv scaletempo2's own delay at each speed.
  - **The As I Am bar grid:** its downbeats aren't cached until `studio_analysis.py overview as-i-am` runs, so it falls back to 2 s bars.
  - **Legato** (hammer-ons, slides): the synthetic DI only picks.

## D60 — Coaching in Practice: a click on the drummer, bar loops, every pass scored
- **Question:** Can Practice click on the record's own beat at any speed, loop a few bars, hear
  each pass from the guitar input and score it (D59) without the owner touching anything?
- **Hypothesis:** studio_analysis's beat grid is good enough for a click. mpv can mix a click
  track in before scaletempo2 (D56), so it stretches and loops with the song. A pass can be cut
  out of a continuous capture by watching mpv's position wrap.
- **Method:**
  - `d60/grid_check.py` (`results.csv`): for each of the six Sections, every beat of the grid
    against the nearest onset of the Demucs drum stem (hop 128). First the raw grid from
    `features()`, then `studio_analysis.grid()`, which moves each beat onto the nearest strong
    drum hit within ±50 ms and smooths over 7 beats (a metronome, not the drummer's every push).
  - `d60/click_through_mpv.py` (`click_results.csv`): Practice's real mix, nothing aloud. mpv plays
    the drum stem (left) and the click track (right) through `--audio-files` + `--lavfi-complex`,
    then scaletempo2 and the A-B loop. The Section plays twice into a capped file (300 MB, 300 s).
    Each click is compared with the nearest drum onset in the output, per pass.
  - `d60/timeline_check.py` (`timeline_results.csv`): GCC-PHAT lag of the drum stem, the guitar
    stem and the Backing against the mp3 as ffmpeg/mpv decode it. Five 30 s windows per song.
  - `d60/live_loop.py` (`live_results.csv`): Practice end to end. The real mpv loops bars 5–6 of
    Unison 2 at 75 % (click on) into `--ao=null`; the real pass watcher, capture cut and
    `coach.py` score each pass. A stand-in plays the record's guitar stem as the "guitar".
- **Result:**
  - **The raw grid can't carry a click:** it runs 15–20 ms behind the drum hits, with 34–47 % of
    beats within 20 ms and a median miss of 21–31 ms (23 ms frames). The phase of bar 1 is fixed
    for the whole song, so one dropped beat moves every bar after it (3.92–4.16 beats a bar).
  - **Snapped and smoothed:**
    - The median offset is −2 to −9 ms and the beat-to-beat spread 0.9–3.9 % on As I Am solo, ITNOG
      solo and Unison 2 ("steady": spread ≤ 4 % and ≥ 60 % of beats snapped).
    - Unison 1 (5.0 %) and the Main Riff (4.9 %, 51 % snapped: the tracker breaks on its shifts)
      aren't steady, and the Intro has no drums. Those three get no click: Practice says so, and the
      Section's own run-in counts the owner in.
    - Bar 1 is now picked per Section, from the kick.
  - **Through mpv**, the click lands a median 9–14 ms before the detected drum onset at 50 %, 70 %
    and 100 %. Pass 1 and pass 2 agree within 0.6 ms, and the click spacing is exact (478.0 vs
    478.1 ms; 951 vs 955 ms at 50 %). The same files measured without mpv read −10 to −16 ms, so the
    ~10 ms is mostly where the onset detector marks a hit, after its attack.
  - **Two traps, found and fixed:**
    - mpv mixes a track at another sample rate ~30 ms off (44.1 kHz stem with a 48 kHz click: +51 ms
      on one Section, −45 ms on another). `--hr-seek=yes` and a WAV click changed nothing; a click
      at the played file's own rate fixed it (`practice.sample_rate`).
    - **The stems and Backings run 25.06 ms late against the mp3** on both songs, in every window,
      for every track (1105 samples at 44.1 kHz: LAME's encoder delay, which Demucs keeps).
      `studio.stem_lag(song)` measures it once per song (0.6 s, cached in the stems folder). The
      grid is now on the Record's timeline. The click is moved back onto the Backing's when that's
      what plays. coach.py reads stem times through it, and render.py cuts the Backing with it:
      before, every Short's band sat 25 ms behind the owner's guitar.
  - **A runaway, recorded so it isn't repeated:** the first `click_through_mpv.py` used `--length`
    with an infinite A-B loop and `--untimed`. It never ended and wrote 13 GB into /tmp until the
    quota stopped it (deleted). The script now loops a set number of times, and `--ao=pcm` renders
    run under RLIMIT_FSIZE.
  - **The live loop** (`live_results.csv`):
    - Passes come round exactly every loop: 5.644 s ÷ 0.75, one every 7.5 s.
    - The stand-in players don't validate scores. A free-running ffmpeg loop drifts against mpv's
      loop (latency −78 to +351 ms, scores 27–87). One that follows mpv's reported position stutters,
      most likely at each step of `time-pos` (not checked), and doubles every onset (46 extras on 46
      notes, scores 16–22).
    - What both show: on a riff that repeats every 16th, coach.py's free ±400 ms latency search
      locks onto a different 16th almost every pass, while still "hitting" every note.
    - `--ao=pcm` has no clock: a loop into it races, and its `time-pos` jumps between two values.
      Real-time checks use `--ao=null`.
  - **The latency is now learned once:** the rig's capture latency is one PipeWire graph at one
    quantum, so it doesn't change between passes. Practice pins it after 3 confident passes
    (confidence ≥ 0.1) agree within 15 ms, keeps it in practice-state.json, and gives it to every
    later score (`coach.py --latency-ms`). The `("latency", "")` action learns it again.
  - **`clean` no longer needs pitch_ok ≥ 0.90:** D59's real-DI bench read 0.63–0.82 with no
    wrong notes, so the trainer could never have moved. Wrong notes still cost score (98 → 83 for
    20 % wrong).
  - **In GuitarMood** (SHORTS): CLICK off / count-in / on; the TRAINER (3 clean passes in a row:
    +5 %); the Section's bars (tap two to loop them, ALL for the whole Section), each coloured by
    the last pass (green ≥ 85 % hit, amber ≥ 60 %, red under); the last score; the scores and speed
    over time. Each pass shows as a toast while the panel is closed.
  - **Theme colours were black:** GuitarMood's theme colours are hex strings, so `Qt.rgba(c.x.r, …)`
    got undefined, which is black at that alpha (checked on Qt 6.11: `#80000000`). 21 tints in 9
    files did this, among them the tuner's in-tune glow, the Studio's highlights and the current
    Section's row. They're now `Qt.alpha(c.x, a)`.
- **Conclusion:**
  - Three of the six Sections get a click that sits on the drummer at every speed and on every
    pass. The other three get an honest "no steady beat", and every Section gets bar loops.
  - The Demucs encoder delay was a real 25 ms error in the render (now fixed) and would have been
    one in the click and the score.
  - Scoring a live pass works mechanically. Whether the score means anything on the owner's playing
    waits for the owner's first real passes, and so does the learned latency.
- **Not measured yet:**
  - The owner's real passes: the learned latency's value and spread, their scores, and whether
    `clean` fires at the right moments (and so whether pitch should gate it again).
  - The click's level against the song in the headphones (−9 dBFS peak, its own gain), by ear.
  - The pass cut's own precision. Neither stand-in could isolate it; the capture's arrival stamps
    are unit-tested to ±50 samples.
  - Count-in on Sections with no steady beat.

## D61 — The NOTES view: the record's guitar part as seven-string tab, from its Demucs stem
- **Question:** can GuitarMood show what the record's guitar plays in a Section, as tab for the
  owner's seven-string (B E A D G B E), from the guitar stem the Backings already make?
- **Hypothesis:** basic-pitch (Spotify's polyphonic note model) gives usable notes from a Demucs
  guitar stem, about as well as the onsets coach.py already scores against. A fingering that keeps
  the hand in one position turns them into tab worth reading.
- **Method:**
  - **Install:** basic-pitch 0.4.0 runs only on Python 3.11, with NumPy below 2 (TensorFlow's
    bfloat16 breaks on NumPy 2) and setuptools below 81 (resampy imports `pkg_resources`). On Linux
    it pulls in TensorFlow and prefers it over ONNX. So notes.py is its own uv script, like Demucs.
  - **Real records, agreement rather than truth** (`d61/transcribe_bench.py`, `results.csv`). No
    tab exists for these records, so each of the 6 Sections' stem spans was measured against what
    coach.py hears in it:
    - onset precision, recall and F1 against coach.notes_of's stem onsets (±50 ms);
    - whether coach's pitch class is among basic-pitch's notes at each matched onset;
    - the transcription drawn as a chroma roll against the stem's chroma_cqt (cosine per 46 ms
      frame where the stem plays). Coach's one pitch per onset was drawn the same way, and
      basic-pitch's roll shifted by 0.9 s gives the floor for one key by chance.
    - Five threshold settings were compared.
  - **Known notes** (`d61/ghost_bench.py`, `ghosts.csv`). Karplus-Strong plucked strings play
    passages I wrote as MIDI, distorted (gain, tanh, a 5 kHz low-pass) or clean:
    - a low riff, power chords, open chords, arpeggios and a high solo line.
    - basic-pitch transcribed them, and its notes were scored by note F1 (exact pitch, start
      within 50 ms) with and without a filter for distortion's harmonics at several ratios.
  - **Fingering, by eye on the real tab:** a Viterbi path over each attack's possible shapes.
- **Result:**
  - **Speed:** about 0.4 s for a 40 s Section, and 17–24 s for a whole song with the model load.
  - **Settings:** the "loose" setting is best: onset 0.45, frame 0.3, notes ≥ 40 ms, 58–1400 Hz.
    Averaged over the 6 Sections:

    | Setting | Precision | Recall | F1 | Pitch class | Chroma cosine |
    |---|---|---|---|---|---|
    | default | 0.86 | 0.42 | 0.55 | | |
    | loose | 0.78 | 0.79 | 0.78 | 0.81 | 0.615 |
    | looser | 0.73 | 0.86 | 0.79 | | |

    For the chroma cosine, coach's one pitch per onset gets 0.536 and the shifted floor 0.39.
    basic-pitch's roll beats coach's on all 6 Sections. The clean intro matches the stem at 0.88.
  - **Harmonics:** on distorted Sections, most extra notes in an attack sit at +12, +19, +24 or
    +28 over the loudest one, at a median of 0.64–0.73 of its level. Those are its 2nd to 5th
    partials. Dropping a note at those intervals while it is under `ratio` × a louder ringing note:

    | Passage | F1 with no filter | ratio 0.5 | ratio 0.75 |
    |---|---|---|---|
    | distorted riff | 0.805 | 0.838 | 0.861 |
    | power chords | 0.690 | 0.667 | 0.679 |
    | open chords | 0.692 | 0.714 | 0.613 |
    | arpeggios | 0.451 | 0.489 | 0.483 |
    | solo line | 0.750 | 0.750 | 0.750 |

    The mean is 0.678 with no filter and 0.692 at 0.5. Ratios of 0.6 and up take real notes out of
    open chords, whose strings ring at similar levels.
  - **Under the solos:** the stem holds every guitar. In the As I Am solo, the rhythm part under the
    lead pulled the fingering between frets 11–16 on high e and the low B. The TOP LINE part fixes
    this. It uses a skyline: a note is dropped while one more than 2 semitones higher rings. Then it
    drops what sits an octave or more under the line's 3 s median, where the lead rests. The solo then
    reads as one line on e, B, G and D.
  - **Fingering:** the first model set the hand at each note's own fret, so frets 5–8 counted as
    constant moving. An open string also reset the hand for free. That put the main riff's C3s at
    the 13th fret of the low B, and a pentatonic scale jumped to fret 14. The model now has an index
    finger at fret p covering p to p+3, moving only as far as a shape needs, with open strings
    leaving it where it was. With that, the riff's C3s are at A string fret 3, the low C2s at low B
    fret 1, and the scale stays in one 7–10 box. Unit tests check a scale, chords and the low B.
- **Conclusion:**
  - basic-pitch at the loose setting, with the 0.5 harmonic filter, is the NOTES view's source.
  - GuitarMood's NOTES view (`N`, or SHORTS → NOTES) shows the current Section as seven-string tab:
    - its bars and loop;
    - a playhead that follows Practice's player at any speed;
    - ALL or TOP LINE, with TOP LINE the default for a Section named solo or lead.
  - The first open of a song runs `notes.py transcribe` and caches `stems/<id>/notes.json` on the
    Record's clock (the stem lag, D60, taken off).
- **Not measured yet:**
  - **Truth:** no record here has a tab to check against. The real-record numbers are agreement
    with coach.py, which has its own errors.
  - **The synthetic strings are crude:** the clean arpeggio's 110 notes for 32 written are mostly
    ringing notes detected again, which these Karplus-Strong partials may exaggerate.
  - **Keyboards:** a note Demucs left in the stem (In the Name of God has keyboards) shows as a note
    to play, as in D59.
  - **The fingering is a suggestion,** judged by eye on two records, not by the owner's hands.

## D62 — Drops and cuts: what the system already logs, read as incidents
- **Question:** when the rig clicks or goes silent, can GuitarMood say when, what happened and why,
  without adding anything to the audio graph?
- **Hypothesis:** the evidence is already being written. `pw-top` counts each node's dropouts, the
  kernel's journal records every USB disconnect and reset, and PipeWire logs when it loses an ALSA
  device. Read together, with the moment's context, they explain most drops and cuts.
- **Method:**
  - **Passive only.** An always-on silence detector would tap the Scarlett's output, and a capture
    stream on that monitor is what distorted every sound on 2026-11-29 (the OBS PulseAudio capture
    at its own quantum). So nothing records audio here.
  - **The USB layout from sysfs:** each USB sound card that isn't a camera (no video interface), its
    port, and every hub above it.
  - **Journal lines** (`journalctl _TRANSPORT=kernel` and the PipeWire and WirePlumber units, as
    JSON) classified by `drops.py`. Raw: `d62/journal-usb-audio.csv` (33 lines since Dec 8).
  - **Grouping:** trouble within 6 s is one incident, headed by the topmost hub that dropped. A
    device coming back closes the cut and gives its length.
- **Result:**
  - **This rig's chain:** laptop → Genesys USB2.1 hub (3-1.1) → VIA USB2.0 hub (3-1.1.4) → Genesys
    USB2.0 hub (3-1.1.4.1) → the Scarlett 2i2 (3-1.1.4.1.2). The FCB's USB-MIDI (3-1.1.4.4) and the
    keyboard are on the VIA hub. The BRIO camera is on the first hub.
  - **Four incidents in the 33 lines:**

    | When | What | Length |
    |---|---|---|
    | Dec 8 16:35 | PipeWire lost `hw:USBp` (no kernel lines kept from that boot) | ? |
    | Dec 9 10:39:48 | the VIA hub dropped, taking the Scarlett and the USB-MIDI | back after 3 s |
    | Dec 9 11:19 | the whole chain from 3-1 dropped | back after 6 h 55 min (likely unplugged) |
    | Dec 9 18:14 | a device on the Scarlett's hub (port 3-1.1.4.1.3) failed to connect, 6 tries | (no cut) |

  - **Port 3-1.1.4.1.3**, right next to the Scarlett, fails to enumerate (error -32, then -71) every
    time the hub comes up: a bad cable or device there. It failed again 4 s after the 10:39 cut.
  - **No PipeWire xrun lines:** PipeWire doesn't log an xrun as a line, so drops come only from
    pw-top's ERR, and only while GuitarMood watches.
  - **Cost:** one CPU sample of /proc for a drop's busiest processes takes 6.5 ms, every 3 s, on
    GuitarMood's UI thread (not the audio thread).
- **Conclusion:**
  - GuitarMood logs every **drop** (pw-top ERR, with the preset, Qtractor's load, the quantum, the
    CPU temperature, the busiest processes and what joined the graph in the last 5 s), every **cut**
    (the Scarlett or its hub leaving USB, or PipeWire losing it, with its length), USB trouble, and the
    graph's quantum leaving the rig's. Each entry gets a likely cause.
  - Where to see it: the footer's **USB** dot (red for 10 minutes after a cut), **LOG n**, and the
    DROPS & CUTS panel (**D**). The log is `~/.local/state/guitarmood/drops.jsonl`. On start it
    catches up from the journals since its last entry (a day on the first run).
  - The 10:39 cut points at the hub chain. Port 3-1.1.4.1.3 is worth a look (unplug whatever's
    there), and so is a shorter chain for the Scarlett (one hub, or straight into the laptop).
- **Not measured yet:**
  - **Silence that isn't USB:** a cut with the interface still up (a plugin, a preset load, a mute)
    isn't seen. That needs an output tap, which has to be measured on the rig first for its own cost
    and for the OBS-style distortion.
  - **Live drops:** the drop path is tested with a stand-in pw-top, not yet on a playing rig.
  - **The likely cause is a ranking of clues,** not a proof: a clue is what was true at the time.
  - **Whether the hub chain or the failing port 1.3 device caused the 10:39 drop** is open: the log
    only shows the order (the hub first, port 1.3 failing 4 s later).

## D63 — The count-in and the score, on the owner's first real practice (In the Name of God's unison)
- **Question:** the owner's first real practice round (18 passes of the unison, Dec 10) left two
  complaints: "the count-in is totally off from the track, like it has its own bpm", and "I don't
  really understand the scores". Are both real, and what causes them?
- **Hypothesis:** the count-in clicks the beat tracker's beats in the run-in, and a run-in is often the
  end of the part before, in another tempo. The scores are hard to read because one number mixes four
  things, and they swing with an alignment that isn't stable.
- **Method:**
  - **Count-in:** each grid's clicks against the drum stem's hits (`librosa` onset peaks, the stem lag
    taken off), in the run-in and in the played part (`d63/countin-offsets.csv`).
  - **A per-Section beat tracker** (the run-in and the played part tracked apart, each at its own
    tempo) was tried against the song-wide D60 grid on the same measure.
  - **Scores:** the 12 kept pass DIs of unison part 1 re-scored by the D60 coach.py and by a new one
    (`d63/rescore-unison-1.csv`), and the new one again in order with the latency hint
    (`d63/rescore-unison-1-hint.csv`).
- **Result:**
  - **The count-in was off.** Part 2's run-in (510.8–516.6 s) plays the part before at ~138 bpm. The
    grid's clicks there were 140–370 ms off the drums, at a tempo (125.5) that was neither. Part 2's
    own grid is right from the first note (±12 ms at 126 bpm). In part 1 the drums change from 0.505 s
    to ~0.38 s hits in the last second before the unison, and the clicks slide across both, 36–73 ms off.
  - **Per-Section tracking is not better:** 26 % and 41 % of clicks within 25 ms of a drum hit, against
    39 % and 66 % for the song-wide grid. Part 1's unison is syncopated enough that neither finds a
    pulse; its grid is marked unsteady and gets no click, as before.
  - **The scores were a coin flip on alignment.** Each pass's latency came out anywhere from −390 to
    +231 ms. The riff repeats so fast that a lag a note or two off still lines up 85–90 % of onsets,
    but compares each note with its neighbour, so pitch_ok fell from ~0.65 to ~0.15 and the score from
    ~45 to ~22. The learned latency never pinned, because no three passes agreed within 15 ms.
  - **Trying the 5 strongest cross-correlation peaks and keeping the one with the best pitch-weighted
    notes:** 10 of 12 passes score 40.7–50.8 (the D60 scorer: 19.9–50.8 in two clusters), all at
    pitch_ok 0.56–0.73 and latencies −204 to −274 ms. With the **hint** (the median latency of the
    last well-aligned passes, pitch_ok ≥ 0.5, tried as one more candidate), the last outlier (+231 ms)
    lines up too (−239 ms, 31.6 at pitch_ok 0.38): every pass at −204 to −274 ms.
  - **What holds the score down after that:** ~190 extra notes a pass (55 % of the 342 expected),
    each costing half a missed note. Whether they're played or the stem's transcription missing notes
    under the keyboards is open.
- **Conclusion:**
  - The count-in is now four beats at the played part's tempo, counted back from the beat the first
    note lands on, with "one" high (`practice.count_in`). Click "on" uses it for the run-in too. The
    grid stays the song-wide D60 one. Old click files are rebuilt (`CLICK_VERSION`).
  - coach.py tries the candidates and the hint; Practice keeps the hint (`latency_hints` in
    practice-state.json, cleared with the learned latency).
  - The SHORTS panel shows the last pass in parts: NOTES (hit of expected), TIMING (within 25 ms),
    EXTRAS, PITCH, a ✓ on each clean rule met, and "Next:" naming the furthest-off rule first.
- **Not measured yet:**
  - **The new count-in, by ear on the rig:** checked against the drums and in unit tests only.
  - **The extras:** which of the ~190 are the owner's notes and which are the stem transcription's
    misses. That decides whether extras should cost what they do on dense records.
  - **Logged passes keep the scores they got:** the log isn't rewritten; the 12 kept passes' new
    scores are in the CSVs.
  - **Other songs:** the candidate alignment is checked on one dense riff; a sparse one gives one
    strong peak and nothing changes.

## D64 — An output tap for silences: its cost on the live rig, and whether it catches a cut
- **Question:** D62 sees a cut only when the Scarlett leaves USB. A silence with the interface still up
  (a plugin, a preset load, a mute nobody meant) needs ears on the sound, but a capture stream on the
  Scarlett's monitor is what distorted every sound on 2026-11-29. Can GuitarMood listen to the rig's
  input and output all the time without costing the rig anything, and does that catch a cut?
- **Hypothesis:** the OBS capture hurt because it ran at its own, smaller quantum and pulled the graph
  down to it. A `pw-record` node with autoconnect off and a latency of 1024/48000 (above the rig's 512)
  can't do that, and two of them cost nothing measurable.
- **Method:**
  - **The rig:** `qtractor_rig.py up` (quantum 512), with the Scarlett muted in software (`wpctl
    set-mute`) and every Qtractor → playback link cut and kept cut for the run (Qtractor re-patches,
    D13). The DI (`di-ref.wav`) looped through one persistent `pw-play` node into Guitar/in_1+2 (D10).
  - **`d64/tap_bench.py`:** three 120 s phases from one persistent `pw-top`, A (no taps), B (two taps),
    A2 (no taps again). The taps are on the DI feeding the Guitar insert (the guitar) and on
    Qtractor:Rig/out_1+2 (the sound; Master carries the backing). Each keeps a 50 ms RMS level.
  - **The rule, tested inside B:** the sound tap unlinked for 2 s at the phase's middle. A cut is the
    guitar ≥ −45 dBFS while the sound is < −70 dBFS (or sends no blocks) for 300 ms.
  - **`d64/watch_check.py`:** GuitarMood's own `silence.Watch`, as the app runs it, on a second rig run.
    After 20 s the DI is unlinked from Qtractor's Guitar input for 2 s: the rig goes quiet, while the
    watch's guitar tap (on the DI) still hears it.
  - **Raw:** `d64/phases.csv`, `d64/levels.csv` (phase B, both taps), `d64/cuts.csv`, `d64/watch-check.csv`.
- **Result:**

  | Phase | Qtractor ERR | Driver ERR | Driver quantum | Qtractor B/Q mean / p95 | Taps' CPU |
  |---|---|---|---|---|---|
  | A, no taps | 0 | 0 | 512 | 0.463 / 0.52 | — |
  | B, two taps | 0 | 0 | 512 | 0.419 / 0.50 | 0.51 % |
  | A2, no taps | 0 | 0 | 512 | 0.453 / 0.50 | — |

  - **No cost found:** no xrun in 360 s, the quantum held at 512 throughout, and the taps used half a
    percent of one core between them. Their own B/Q read 0.0.
  - **The rule found the cut it was given, and only it:** 60.32–62.33 s, for one made at 60.3–62.3 s.
    The guitar tap's median was −24.1 dBFS (≥ −45 for 92 % of blocks) and the sound's −16.9 dBFS.
  - **The live watch logged exactly one silence:** starting 0.94 s after the input went (the preset's
    tail fading below −70 dBFS) and ending when the sound was back (1.15 s), logged 0.6 s after that.
    There was no false one in the 35 s of playing around it.
  - **Load during the runs:** another job's offscreen GuitarMood renders ran during 35 %, 99 % and 99 %
    of the samples of A, B and A2 (`render_share`). If anything, the taps were measured under more
    load than the rig usually has.
- **Conclusion:**
  - GuitarMood runs the **silence watch** (`guitarmood/silence.py`) while the rig is up, on by default.
    `GUITARMOOD_SILENCE=0` turns it off, and tests never start it.
  - A silence is logged in DROPS & CUTS as a **SILENCE** (magenta), with the usual clues: a preset
    loading, a node joining the graph, the load.
  - **The live thresholds are stricter than the bench's:** the guitar ≥ −40 dBFS (the gates sit at
    −60 dB) and the sound < −70 dBFS for 0.5 s.
  - **Silences the owner makes are excused:** SW10's tuner mute, and EXP B below −40 dB or at the heel.
  - A silence still going after 60 s is logged without waiting for it to end.
- **Not measured yet:**
  - **An hour of real playing,** for false alarms. These checks used one DI and two made cuts. Long
    clean fades and the whammy's silent dive are the likely edge cases.
  - **The Scarlett's real input:** in both runs the guitar tap was on the DI player, not the Scarlett's
    capture port, which is what the watch links from in normal use.
  - **The watch's first seconds:** whether a tap joining the graph makes its own xrun (D10's churn).
    Neither run saw one, but each counted only from its first look.

## D65 — The ~190 "extra" notes a pass: what the DI's onset detector hears that isn't a note
- **Question:** after D63 aligned the passes, the owner's takes of the unison still carried ~190 extra
  notes each, 55 % of the 342 expected, and those held the score down. Are they notes the owner plays,
  notes the stem's transcription misses, or the detector?
- **Hypothesis:** the stem's transcription misses notes in the dense mix.
- **Method:**
  - **Probes** on the best-aligned pass (20261210-201022), with `pairs_probe.py`, `pairs_plot.py` and
    `peak_offset.py` here:
    - the gaps between consecutive notes, in the stem and in the DI;
    - for each extra, how far it sits from a hit, and how its onset strength and level rise compare;
    - six close pairs plotted as waveform plus onset envelope (`di-onset-pairs.png`);
    - where the waveform's sharpest level jump sits relative to each onset, for hits and for extras.
  - **Filters** in `coach.attacks`, run by `eval.py` over three kinds of take:
    - the owner's 13 kept passes;
    - D59's bench with the truth known: synth, As I Am solo, main riff and unison 1, each as a
      synthetic pluck and as grains of the owner's palm-muted DI, at 50 % and 100 %, with jitter and
      errors.
    - **Round 1**, on a peak envelope of 3 ms blocks:
      - an onset whose level falls ≥ 3 dB across it is a note ending (also tried at 0 and 6 dB);
      - an onset followed within 65 ms by an attack ≥ 8 dB louder is the pick touching the string.
    - **Round 2:** an onset is an attack if, within −25 to +5 ms of it, the level jumps ≥ 6 dB over the
      9 ms before (also tried at 3 and 9 dB), with and without the pick rule.
  - **Raw:** `passes-round1.csv`, `bench-round1.csv`, `passes-round2.csv`, `bench-round2.csv`,
    `rescore-final.csv`. Round 1's rule was replaced in the code by round 2's; its numbers stay in the
    CSVs.
- **Result:**
  - **Not the stem.** The stem's notes are 16ths about 140 ms apart (median gap 139 ms, at ~107 bpm),
    with only 16 gaps under 60 ms. The DI has 203 gaps under 60 ms, mostly 40–60 ms apart. Extras sit
    35–64 ms from a hit, 130 before it and 84 after.
  - **Mostly the detector** (`di-onset-pairs.png`). It fires where a note stops (a palm mute or
    staccato release changes the spectrum as the string goes quiet), inside a ringing note, and on a
    small blip ~35 ms before an attack (the pick touching the string).
  - **D59's level-rise check can't see it:** 46 ms RMS frames span both sides of a pair. On 3 ms
    peaks, the owner's real attacks jump a median 12.6 ms *before* the detector's onset time, because
    the detector's 46 ms spectra land it late. A window after the onset misreads real notes.
  - **No filter is safe:**

    | Variant | Owner's passes: hit % / extras (median) | Bench: sum \|hit − truth\| / sum \|extra − truth\| (16 cases) |
    |---|---|---|
    | off | 87 % / 191 | 39 / 30 |
    | round 1: fall 3 dB + pick | 73 % / 87 | 737 / 11 |
    | round 1: pick only | 83 % / 128 | 50 / 29 |
    | round 2: attack 3 dB | 66 % / 38 | 659 / 16 |
    | round 2: attack 6 dB | 61 % / 28 | 1927 / 7 |
    | round 2: attack 6 dB + pick | 60 % / 25 | 1938 / 7 |

    - Every rule that removes most extras also removes a quarter or more of the owner's hits.
    - On the bench, the synthetic pluck's soft attack loses up to 415 notes. The owner's DI grains
      lose 12–38.
    - With the filter off, the bench already gets extras nearly right (30 too many across 16 cases).
      Its synthetic takes have no note endings or pick touches, so it can't reproduce the problem.
- **Conclusion:**
  - No filter ships: `DI_CLEAN = False`. `attacks()` and `eval.py` stay for the next try.
  - **Extras aren't scored until they can be measured:** `EXTRA_COST = 0` (D59 had half a missed note)
    and `CLEAN["extra_share"] = None`. The score is notes hit (a wrong pitch counts a quarter) scaled by
    timing, and "clean" is NOTES and TIMING ✓.
  - SHORTS shows extras as "~N beyond the record's · rough: pick and mute noise counts too, not scored",
    and "Next:" never asks to cut them.
  - **The owner's 13 passes under the new rule** (`rescore-final.csv`): the 11 well-aligned ones score
    50.6–66.8, against 40.7–50.8 before. The 2 aligned a note off read pitch_ok 0.18–0.23 and stay
    low (27.5, 30.0).
  - **Cost:** a pass that plays wrong extra notes no longer loses for them. Pitch checking still
    counts a wrong-pitch hit as a quarter.
- **Not measured yet:**
  - **Ground truth on a real DI:** which onsets of a real pass are notes. The way to it is a take with
    a known note count (a slow, counted phrase), or onsets hand-labelled from the waveform.
  - **Legato, hammer-ons and slides,** the cases an attack rule would hurt most.
  - **The 2 passes aligned a note off** were scored here without Practice's latency hint (D63), which
    fixes 20261210-200930 in Practice. Unison part 2's one pass wasn't checked with it.
- **Seen on the way:**
  - `test_tuner.py::test_the_live_tuner_reads_a_capture` fails about 1 run in 6 at idle priority. Its
    last reading can come from the note's decay (C# at 1116 Hz), which is timing, not this change. It
    always passes at normal priority.

## D66 — Practice's background work slowed the laptop: one thread, idle priority, nothing during a Take
- **Question:** the owner noticed that scoring slows the computer down while they practise. What does
  one score cost, does that reach the rig, and what can go?
- **Hypothesis:** `nice 19` only changes who waits for a core. numpy's and librosa's math libraries
  start a thread per core, so one score still fills several cores, heats the laptop and lowers its
  clock, and the audio thread then has less headroom.
- **Method:**
  - **`d66/cost.py`** runs one command and reads its children's CPU time, wall time, peak threads and
    peak memory. It measured Practice's score of a real pass (unison part 1, 46 s) and the Section's beat
    grid, as Practice ran them (`nice -n 19 uv run …`) and as background work: one math thread
    (`OMP/OPENBLAS/MKL/NUMBA/… _NUM_THREADS=1`) in the idle scheduling class (`chrt -i 0`). Raw:
    `d66/cost.csv`.
  - **`d66/rig_bench.py`** ran on the live rig (quantum 512, the DI looping into the Guitar insert,
    speakers cut and the Scarlett muted for the run), 90 s per phase: idle, scores back to back the old
    way, a cool-down, the quiet way, a cool-down, the old way again. Back to back is far harsher than
    practice (one score per pass), and it shows the difference. Qtractor's dropouts and B/Q came from one
    persistent `pw-top`. Raw: `d66/rig.csv`.
- **Result:**
  - **One score:** the old way took 5.7–8.2 s of CPU on 2–4.5 cores; the quiet way took 1.1–1.3 s on
    one, and finished as fast or faster (1.2–1.3 s against 1.3–4.2 s). The beat grid (features cached)
    went from 5.0–7.6 s of CPU to 1.0–1.1 s. About 0.5 s of each is starting Python and librosa.
  - **The live rig:**

    | Phase (90 s) | Scores done | Qtractor dropouts | Qtractor B/Q p95 / max | Mean clock |
    |---|---|---|---|---|
    | idle | 0 | 5 | 0.64 / 0.78 | 3281 MHz |
    | old: nice 19 | 56 | 28 | 0.84 / 1.01 | 3064 MHz |
    | quiet: 1 thread, idle class | 62 | 1 | 0.73 / 0.74 | 3138 MHz |
    | old again | 54 | 307 | 0.96 / 1.00 | 2976 MHz |

  - The old way pushed Qtractor's cycle to its deadline (B/Q 1.0) and dropped out 28 and 307 times. The
    quiet way did more scores in the same time with 1 dropout, fewer than the idle phase's 5.
  - **The laptop was already hot:** 88–100 °C in every phase, idle included, with a load average of 2–4
    from other work (two agents' tests and offscreen renders, and this entry's own evaluation). Every
    phase saw the same conditions, so the comparison holds, but the idle phase's 5 dropouts are that
    load's.
  - **Already quiet:** Demucs and video renders pause whenever the rig is live (`studio.pausable`), and
    camera recording copies the cameras' MJPEG without encoding (`angles.py`).
- **Conclusion:**
  - Practice runs its scorer and the beat grid as background work (`practice_coach.quiet` and
    `quiet_env`: one math thread, nice 19, the idle scheduling class).
  - While a Take records, nothing else runs: a pass that went round just before is saved straight away
    (the capture keeps only a rolling window) and scored once the Take is done.
- **Not measured yet:**
  - **A cool laptop:** every phase ran at 88–100 °C under outside load. On a quiet machine both ways
    drop out less, and by how much is open.
  - **GuitarMood's own UI** (QML repaints, the health strip) while practising.
  - **VIBE jobs** the owner starts run as they are; they don't pause for the rig.

## D67 — A phone remote for Practice: what it costs GuitarMood, and how fast a tap lands
- **Question:** the owner practises at the pedalboard, away from the laptop. Can a phone drive
  Practice (start and stop, speed, Section, click, trainer, the last pass's score, the Takes)
  through GuitarMood, without a second Practice, a build step or a cost the rig would notice?
- **Hypothesis:** a stdlib HTTP server on its own threads that only queues jobs onto the Qt thread
  answers a tap in a few milliseconds on the LAN, and with nothing changing it costs nothing measurable.
  PySide6-Essentials has no QtHttpServer, and an event stream per phone wants a thread anyway.
- **Method:**
  - **The remote** (`guitarmood/remote.py`): off until SHORTS → PHONE → ON. It binds the LAN address
    behind a random token, and the window shows the URL as a QR code. It serves one page
    (`remote.html`, no CDN, no build), `/api/state`, `/api/action`, Server-Sent Events and the Takes
    (with Range requests, because Safari needs them). An action is a job a queued signal runs on the
    Qt thread, through the Bridge's `shortsAction` (so the router's one Practice) and the TAKES
    view's `keep` and `remove`. The phone's state is a snapshot built on the Qt thread whenever
    SHORTS changes, and once a second for what no signal tells (Practice on, a Take's state).
  - **`d67/remote_bench.py`:** the Remote on localhost, on a made-up Shorts folder (`d67/fixture.py`:
    3 Sections, a beat grid, 12 scored passes, three 30 s Takes in Qtractor's float WAV). The Bridge
    is stood in for by its `_refresh_shorts` and the no-router select/hear, on the real practice.py
    files. It measures 300 GET /api/state, 300 POST /api/action (hear song/backing: a file
    written and re-read on the Qt thread), 100 taps until the open event stream shows them, the
    snapshot's build, each Take's AAC copy (cold and cached), and the process's CPU over 60 s:
    first on with one phone connected and idle, then off. It ran at `chrt -i 0 nice -n 19` with the rig down.
  - **End to end** (`d67/checks.csv`): the real GuitarMood offscreen (`GUITARMOOD_NO_RIG`) on the
    fixture, driven with curl. Then `d67/shots.sh` takes headless Chrome screenshots at 390x844 and a
    window grab of the card, and the QR code is decoded from that PNG with zbarimg and OpenCV.
  - **Raw:** `d67/latency.csv` (every request), `d67/bench.csv` (the summary), `d67/checks.csv`.
- **Result:**

  | | median | p95 | max |
  |---|---|---|---|
  | GET /api/state (a new TCP connection each) | 0.52 ms | 0.69 ms | 0.94 ms |
  | POST /api/action, round trip through the Qt thread | 2.03 ms | 3.00 ms | 3.60 ms |
  | tap → the new state on the phone's open event stream | 3.09 ms | 4.06 ms | 4.56 ms |
  | snapshot build + JSON, on the Qt thread | 0.046 ms | 0.051 ms | 0.11 ms |
  | Takes list refresh, on the Qt thread (3 Takes) | 0.35 ms | 0.70 ms | 0.92 ms |

  - **Idle costs nothing measurable:** with one phone connected and nothing changing, the whole
    process used 0.042 % of a core over 60 s (the 1 s poll and a ping every 15 s). The server's
    threads didn't use one 10 ms tick in those 60 s, so under 0.02 %. Off, it used 0.0 %.
  - **Page weight:** 25.2 KB for the whole page, styles and script included (8.4 KB gzipped, but
    it's served as is on the LAN). A state message is 4.0 KB for 3 Sections, 12 passes and 3 Takes.
  - **A Take on the phone:** the first PLAY makes a 160 kb/s AAC copy as D66's quiet work (idle
    class, nice 19, `-threads 1`) in 301–314 ms for 30 s (8.6–23 MB of WAV → 0.6 MB). After that
    it's served from the cache in 1.1–1.3 ms.
  - **End to end, through the real Bridge:** a request without the token got a 403. SELECT unison
    wrote section.json, and the next state said so. HEAR song took. A Take came back as 30.0 s of
    AAC. PRACTICE with no router answered ok and did nothing, so the remote now refuses Practice's
    presses with "the rig isn't running", and the page greys them out. Both decoders read the QR code
    in the window's PNG.
- **Conclusion:**
  - GuitarMood has a **phone remote** (README "Phone remote"). It's off by default, and each ON makes
    a new token. It listens on the LAN address only, at port 8079 (or a free one).
  - A tap lands in ~2–4 ms plus the Wi-Fi's own round trip, and the remote costs nothing at idle.
    The one real cost is a Take's first PLAY, about 0.3 s of one core, at idle priority, for 30 s of audio.
- **Not measured yet:**
  - **A real phone on the Wi-Fi:** every number here is localhost. The page was checked in headless
    Chrome at a phone's size, not on mobile Safari. Safari's Range requests and EventSource are
    standard, but the first real scan is the test.
  - **With the rig live:** the bench ran with the rig down, so its xruns weren't counted. Idle is
    0.04 % of a core. A Take's AAC copy is one ffmpeg thread at idle priority, as D66 runs the
    scoring, but its first PLAY during a practice is still worth watching in `pw-top`.
  - **Many phones, or a phone left open for hours:** each open phone is one thread blocked on a condition.

## D68 — Section markers in STUDIO: snap them to bars, or to beats?
- **Question:** dragged Section markers land anywhere, and Claude's proposals often land off the part.
  Can STUDIO snap the cue, first note and end onto the song's bar lines, falling back gracefully
  where the grid isn't trustworthy (D63: syncopated parts, tempo changes)?
- **Hypothesis:** D60's grid (beats moved onto the drum stem's hits) holds for a whole song if bar 1
  is picked locally from the kick and only steady stretches are trusted. The saved Sections' markers
  then sit near bar lines, and snapping moves them a little.
- **Method:**
  - `studio_analysis.song_grid(song)`: D60's snapped and smoothed beats over the whole song. A beat
    is steady when it lands within 25 ms of a drum hit and the 8 beats before or after it are even
    (spread ≤ 4 %). Bar 1 is picked from the kick over ±16 beats, with a 3-, 5- or 6-beat bar
    where the kick's phase clearly moves for three bars running.
  - `d68/snap_check.py`, read-only on the 6 saved Sections (18 markers):
    - each marker against the nearest beat and the kick's nearest bar 1;
    - what a snap onto the nearest steady beat (within half a beat, at most 0.3 s) moves;
    - what the first plan would have moved: a snap onto the kick's bar 1 within a quarter bar;
    - bar 1 from the song-wide kick against Practice's per-Section grid (D60, one phase per
      Section, 111 downbeats);
    - the share of steady beats inside each Section.
  - **Raw:** `d68/markers.csv`, `d68/phase.csv`, `d68/song_grid.csv` (every beat, steady or not, and
    whether a bar line is drawn there).
- **Result:**
  - **The beats hold, but bar 1 doesn't.** The song-wide kick and the per-Section grid agree on bar 1
    for 60 of 111 bars (54 %). Of the other 51 they are a beat apart on 34 and two beats apart on 17.
    No Section agrees throughout (42–65 %). These are Dream Theater records: the kick often lands on
    beats 1 and 3, and the meter changes.
  - **The saved markers sit on beats, not bars.** Of the 15 markers inside the grid, 12 are within
    100 ms of a beat (median 53 ms), and they land on every beat of the bar, 168–995 ms from the
    kick's bar 1. The other 3 are before the first tracked beat: the intro's cue and first note at
    0:00 and the main riff's cue, where there are no drums before 0:30.2.
  - **A snap onto bar 1 would undo the owner's choices.** It would move 5 of 18 markers. Three of
    those moves are by most of a beat (411–429 ms): Unison 1's first note and end, and Unison 2's
    first note.
  - **A snap onto steady beats moves 8 markers, by 22–168 ms (median 49 ms), and leaves 10 alone.**
    Seven of those sit on beats that aren't steady, and 3 are before the grid. The two 168 ms moves
    are 0:30.0 → 0:30.17: the intro's end and the main riff's first note, on the song's first beat
    where the drums come in.
  - **Steady beats inside each Section** match D60/D63's verdicts:
    - steady Sections: As I Am solo 73 %, Unison 2 69 %, ITNOG solo 62 %;
    - unsteady ones: Unison 1 43 % (D63: no pulse), main riff 23 %;
    - the intro: no beats at all (no drums).
    - Song-wide: As I Am 69 %, ITNOG 60 %.
  - **Cost:** from nothing cached (`--cold`, nice 19), each song took 16–18 s: 8–11 s for the
    features and 5–10 s for the grid. With the features already cached (any Practice grid or Claude
    job makes them), the grid alone took 3–11 s across four runs, some under another job's load.
    The result is 16–32 KiB of JSON, cached per song and drum-stem version.
- **Conclusion:**
  - **STUDIO's markers snap onto steady beats, not bars.** A drag, ◉ HERE and Claude's proposal
    all move to the nearest steady beat within half a beat (at most 0.3 s). Elsewhere a marker stays
    where it is put.
  - **The owner's controls:** Shift while dragging places a marker freely, and − / + nudge 0.1 s
    without snapping. A marker on the grid reads "on the beat" under its time.
  - **Bar lines are drawn, never enforced.** Steady beats are short ticks at the waveform's top and
    bottom edges. A tall tick and a faint line mark a likely bar 1: a steady beat that the kick picks
    clearly, with 4-beat bars on both sides. The status line says "bar 1?", because the owner's ear
    decides that.
  - **The grid loads in the background:** cached in `~/.cache/guitarmood/analysis`, else
    `studio_analysis.py song-grid` as quiet background work (D66: one thread, idle priority). Until
    it's in, or if it fails, nothing snaps and the ruler says so.
  - **Claude's proposals** land on the beat, and the proposal line says how far each marker moved.
    Snapping can't fix a proposal that is a phrase off. That stays Claude's job (and the owner's
    ears).
- **Not measured yet:**
  - **Where bar 1 really is:** no ground truth was listened to. The 54 % agreement only says the two
    estimates can't both be right.
  - **The owner dragging:** whether snapping within half a beat feels right, or should leave a dead
    zone between beats.
  - **Claude's proposals:** none were saved (the suggest cache was empty), so how far real proposals
    sit from beats is unknown.
  - **Songs with steadier meters, and songs without a Backing** (the grid then comes from the mix's
    onsets).

## D69 — Undo for every change: Sections, guitars, and VIBE installs
- **Question:** GuitarMood now changes things the owner cares about: Sections saved in STUDIO, guitar
  profiles from calibration, and presets installed from VIBE. How can any one of them be taken back,
  without git and without asking an agent?
- **Design:** every change is already a file or a merged PR, so undo is the inverse of each.
  - **Files** (`history.py`): just before `studio.save_section` / `delete_section` and `guitars.save` /
    `delete` write, the file as it was is copied into an entry, or the entry notes it didn't exist. A
    guitar delete also keeps `active`, because deleting the active guitar switches to the JP70.
    - Undo records the files as they are now, as an entry of its own, then puts the copies back. So an
      undo is itself undoable, which is redo.
    - Ctrl+Z walks back over edits. Ctrl+Shift+Z (or Ctrl+Y) walks forward over undos. A fresh edit
      after an undo ends redo, as in any editor.
  - **Installs** (`vibe.install_steps`): after the squash merge, the merge commit is kept (`gh pr view
    --json mergeCommit`). Undo (`vibe.revert_install`) works like this:
    - `git revert` of that commit, in a throwaway worktree off origin/main;
    - a PR "Undo: …", merged;
    - the same restart as an install (`update_launcher`, re-exec), which rebuilds presets and session.
    - If a later change touched the same lines, the revert stops and nothing changes: undo that one first.
  - **Store:** `~/.local/state/guitarmood/history` (`GUITARMOOD_HISTORY`), one folder per entry. Names
    sort by time to the nanosecond. The newest 300 are kept. A store that can't be written never
    fails the edit.
  - **UI:** the HISTORY panel (H) lists entries newest first, with a coloured kind, when, the PR, and
    Undo / Redo. An undone entry is struck through. Ctrl+Z / Ctrl+Shift+Z work anywhere, and with the
    panel closed a toast says what came back.
- **Method:** `tests/test_history.py`, 8 tests:
  - the store's undo / redo walk, and a fresh edit ending redo;
  - pruning, and a store that can't be written;
  - real `studio.save_section` / `delete_section` and `guitars.save` / `delete` with the active guitar;
  - the panel bridge's refresh callbacks, and the restart after a tone undo;
  - a real revert against a local bare origin with a fake `gh`: merged, worktree and branch cleaned up,
    and a later change on the same line refusing with origin untouched.
- **Result:** all pass, and the suite passes. The panel renders offscreen with section, guitar and tone
  entries and an undone pair.
- **Found on the way:** `vibe._git`'s default `cwd=REPO` was bound when the module loaded, so patching
  `vibe.REPO` didn't move it. The first run of the revert test fetched into the real repository and
  failed before its revert (nothing pushed; no worktree or branch left, checked). `_git` now reads
  `REPO` at call time, and the test asserts `main_repo()` is its own clone before it runs.
- **Not covered yet:**
  - Takes, cameras and Practice's speed and loop aren't in the history. They're practice state, not
    edits.
  - A tone undo needs `gh` signed in and the network, like an install. It hasn't been run against
    GitHub, only against the fake.
  - Undo restores the saved Section. Markers dragged in STUDIO but not yet saved stay as they are.

## D70 — GET STARTED: from nothing to a scored pass and a kept Take, ticked from disk
- **Question:** GuitarMood has grown a dozen panels: the pedal setup, GUITARS, STUDIO, SHORTS, TAKES,
  the phone remote. A new user (or the owner after a reinstall) has no path through them. Can a guide
  show where they are, from what is on disk alone, so it never asks "did you do this?" and never lies?
- **Design:** `onboarding.py` turns the rig's own files into eight steps, each with a title, a one-line
  why, a detail, and the panel that does it. Seven are required, and the phone remote is optional:
  - pedal: `fcb-setup.json` exists (the guide's press test, ALREADY DONE, or the router decoding the
    universal map);
  - guitar: `guitars/active` is written, and it's the JP70 reference or its profile (its selected
    voice) has a calibration. With no `active`, the JP70 plays by default, which isn't a choice;
  - song, Backing, Section: audio in RECORDS, a `backing/<song>.*.flac` for a song still there (queued
    jobs shown), and `sections/*.json`;
  - pass: `practice-log.jsonl` has an entry with a numeric score;
  - Take: a Section folder under `takes/` has a `keeper` link. A Take recorded but not kept sends the
    button to TAKES instead of SHORTS;
  - phone: a phone connected now, or a phone copy of a Take in the remote cache.
  - Only globs, stats and small JSON reads. The pass log is re-read only when its size or mtime changes.
  - **UI:** the GET STARTED panel (`?` or F1, `GUITARMOOD_PANEL=getstarted`) has a tick or number per
    step, highlights the next required one, and each button opens that step's panel and closes the
    guide. Below the steps, GOOD TO KNOW lists HISTORY, VIBE and CAMERAS. A footer chip "GET STARTED
    3/7" shows until every required step is done. When they are, the panel says so and offers to hide
    the chip for good, so it stays gone if a step un-ticks later. That choice is the only flag
    stored, as `onboarding.json` beside `fcb-setup.json` (`GUITARMOOD_ONBOARDING`).
- **Method:** `tests/test_onboarding.py`, 13 tests over a tmp tree:
  - empty means nothing done and the pedal next;
  - adding each artefact in turn ticks exactly its step and moves "next" on;
  - the edge cases: an uncalibrated guitar, a Backing for a deleted song, an unscored pass, a Take
    not kept, a live phone, an unreadable folder;
  - the flag's path, env override and a broken file;
  - the bridge (redraws only on change, the chip rule), and a QML component reading the steps.
  - `conftest.py` now also points `SHORTS_SECTION`, `SHORTS_RECORDS`, `practice.SECTION` and
    `studio.RECORDS` at tmp, so no test reads the owner's songs, Sections or Takes.
  - Offscreen renders at 900x600 and 1920x1080 over tmp trees: empty, partial (3 done, a Backing
    queued) and complete. Then `steps()` on the owner's real tree, read only, timed over 200 runs.
- **Result:** all pass, and the suite passes (475). The renders fit at both sizes: the buttons sit
  inside the modal and the list scrolls when it's longer than the window. On the owner's tree it
  reads 6 of 7, with "no Takes yet" next, which matches what they've done. `steps()` takes 0.15 ms
  (median) with the pass log cached and 0.54 ms re-reading it. The first call takes 37 ms, imports
  included. `d70-get-started.csv` has each step, its source and the owner's reading.
- **Not covered yet:**
  - A 10,000-pass log (synthetic) takes 21 ms to re-read on the UI thread, once per new pass. That's
    fine today (18 passes) but worth a tail-only read if logs grow that big.
  - The `?` and F1 keys and the button routing haven't been driven by real key presses offscreen.
    Only the renders and the QML property read were checked.
  - "Picked" means `active` was written. A user who keeps the JP70 never writes it until they click
    the JP70 in GUITARS.

## D71 — Weak spots: the bars the owner keeps missing, and a drill for them
- **Question:** across a Section's passes, can Practice find the exact bars (or notes) the owner keeps
  missing, show them, and drill them with one button? That's only honest if the weak spots repeat: the
  same bars come out worst in one half of the passes and in the other.
- **Hypothesis:** what D65 left reliable (expected notes missed, the timing of hits, the pitch class of
  hits; never extras) repeats per bar across the owner's real passes, and needs only a few passes to
  find the worst bars. Single notes are too noisy to rank.
- **Code:**
  - `coach.py --notes` adds each expected note's pitch verdict (`ok`) to the per-note detail it already
    had. Practice now scores with it (`practice_coach.default_scorer`) and keeps each pass's notes beside
    its DI as `<stamp>.notes.json`: song time, bar and beat on the Section's grid, the stem's pitch, the
    timing error (null = missed) and the pitch verdict. That's about 10 KB for 340 notes, and the newest
    200 are kept (the DIs stop at 12). The log line only gains `"pass"`, the file's stamp.
  - `weak_spots.py` folds the newest passes per note (16 at most, so a drilled loop doesn't push the
    other bars' history out), weights each pass by its age (a half-life of 8 passes), and gives each bar
    its miss share, mean |timing error|, wrong-pitch share, and the scorer's own per-note credit. It
    leaves out a pass under pitch_ok 0.5, one aligned a note off (D63).
- **Method** (the owner's kept passes of In the Name of God, unison part 1; read only, quiet, rig down):
  - `d71/rescore.py` scored the 12 kept pass DIs with today's coach.py and the Section's practice grid
    (`passes.csv`, `notes.csv`: one row per expected note per pass). Two controls:
    - `--pinned` scored every pass at one latency, the usable passes' median (−238.7 ms), as Practice
      does once it has learned the rig's latency (`*-pinned.csv`);
    - the record's guitar stem played as the DI, the scorer's floor (`pass = stem-self`).
  - `d71/repeat.py` worked from the CSVs only, with weak_spots.aggregate at equal weights:
    - **split-half:** odd against even passes in order, plus 300 random halves. Spearman's rho over the
      26 bars and the 340 notes, for each measure, with a permutation p, and how many of the worst 3
      bars the halves share (chance: 9/26 = 0.35).
    - **passes needed:** two disjoint random sets of n passes (n = 1–5, 300 draws each): is the worst
      bar of one set among the other set's worst three (chance 3/26 = 0.12)? Also: of the notes missed
      in at least half of one set, how many are missed in at least half of the other?
    - **pitch by register:** does the wrong-pitch share follow the note's pitch?
  - `d71/cost.py` (`cost.csv`): `coach.py score` with and without `--notes`, alternating, 3 runs each,
    run the quiet way (D66).
- **Result:**
  - **Usable passes:** 11 of 12 free, 10 of 12 pinned. 20261210-200930 reads pitch_ok 0.18 free and
    0.37 pinned. 20261210-200230 reads 0.62 at its own −76 ms but 0.20 at the pinned −238.7 ms, so one
    of those two alignments is a note off, and nothing here says which. Part 2's single pass (0.23) is
    out, so everything below is part 1 only. Latency confidence is under 0.05 on 9 of the 11 usable
    passes, so it can't be the filter.
  - **Per bar, the halves agree** (`repeat-summary*.csv`; free / pinned):

    | measure | odd vs even rho (p) | random halves rho, median (10th pct) | worst 3 shared, random halves |
    |---|---|---|---|
    | notes missed | 0.71 / 0.73 (< 0.001) | 0.65 (0.55) / 0.67 (0.61) | **2.27 / 2.15** of 3 |
    | scorer's credit (trouble) | 0.83 / 0.80 | 0.81 (0.68) / 0.74 (0.56) | 1.63 / 1.59 |
    | wrong pitch | 0.83 / 0.75 | 0.81 (0.70) / 0.71 (0.57) | 1.69 / 1.29 |
    | mean \|timing\| | 0.64 / 0.42 (0.012) | 0.72 (0.63) / 0.38 (0.21) | 1.60 / **0.59** |

  - **Which bars:** missed notes rank bars 1, 2 and 4 worst under both alignments: 47 %, 29 % and 25 % of
    their notes missed. The Section's other 23 bars run 1–20 %. The stem as the DI misses no note in any
    bar, so these bars aren't hard for the scorer on the record itself. Bar 1 is the entry, a run with
    notes a median 81 ms apart (the Section's median is 139 ms, D65). That's close to D59's ±60 ms
    window, so part of its misses may be the scorer splitting a fast run. Only 2 of 340 notes were
    missed in every pass, so the misses aren't phantom notes in the stem.
  - **Passes needed** (`repeat-passes-needed*.csv`, missed notes, free / pinned):

    | n passes each side | 1 | 2 | 3 | 4 | 5 |
    |---|---|---|---|---|---|
    | worst bar in the other side's worst 3 | 52 / 49 % | 72 / 81 % | 89 / 94 % | **98 / 98 %** | 100 / 100 % |
    | notes missed in ≥ half, also so on the other side | 37 / 36 % | 44 / 45 % | 52 / 49 % | 55 / 55 % | 65 / 61 % |

    The first 1–2 passes in order already name the same worst three bars as all 11. On the odd/even
    split, a note missed in at least half of one side is missed in at least half of the other 57–80 % of
    the time, against a base rate of 6–8 %.
  - **Per note:** missed rho 0.43 / 0.36, wrong pitch 0.63 / 0.54, timing 0.21 / 0.08. Single-note
    timing doesn't repeat at all.
  - **The pitch reading:** right notes reading wrong can't be told from wrong notes here. Wrong-pitch
    shares are 32–42 % of hits in every register (rho with the note's pitch: −0.01; the stem as the DI:
    2–8 %). The per-note wrong flags repeat (59–79 % against 29–39 %), but a bias in reading a real DI
    (D59: the owner's grains read 0.63–0.82 with none wrong) would repeat the same way.
  - **Cost:** 1.22–1.28 s with `--notes`, 1.17–1.28 s without (`cost.csv`). The output grows from
    4.7 to 43 KB, most of it the extras' times, which aren't kept.
- **Conclusion:**
  - **Weak spots repeat per bar, so they ship per bar, ranked by notes missed.** Misses are the measure
    D65 trusts, they share the most of the worst three (2.2 of 3), and they hold under both alignments.
    The scorer's credit and the pitch reading repeat as much but carry the unverified pitch reading.
    Timing per bar only repeats under the alignment it was scored with. So those two are shown for the
    worst bar ("±26 ms, pitch off 84 % (rough)"), not ranked.
  - **A bar is ranked once 4 usable passes cover it** (`MIN_PASSES`): by then its worst bar is in the
    other passes' worst three 98 % of the time.
  - **Single notes aren't ranked.** A note missed in at least half of 4 or more passes is marked on the
    NOTES tab (▲ and a thick ring): 55–65 % of those marks come back.
  - **SHORTS:** each BARS tile is coloured and filled by its missed share in four steps (Okabe-Ito blue,
    sky, orange and vermillion; a quarter more fill each step, so it reads without colour too). That's
    across the last passes once ranked, else the last pass, and the old red/green is gone. The worst
    three carry 1-2-3, with a legend beside the tiles.
  - **DRILL WEAK SPOTS** (`("drill",)` on Practice): loops the worst bar, plus the bar beside it if that
    one is in the worst three too, with Practice's usual one-bar run-in. Its speed is the fastest one
    those bars came out clean at (coach's clean rule on their notes alone), else 10 % under the slowest
    they were played at. It turns the speed trainer on, so the trainer's own rule (3 clean in a row,
    +5 %) ramps it. On the owner's passes it picks bars 1–2 at 85 %. The phone remote has the button too.
  - **No FCB switch for it:** bank 9's SW1–5 are practice, slower, faster, record and discard, and SW6–10
    keep the playing preset's top row (`rig.py show`). No switch is free, so none was added.
  - The SHORTS modal gets 16 u more of the window's height: at 1920x1080 its last line was cut by a few
    pixels before this change too. Renders (`d71/shots.sh`) at 900x600 and 1920x1080, ready and not
    ready, show nothing clipped (with D72's PROGRESS button). The suite passes (503, 13 of them new here).
- **Simulated / not measured:**
  - **One Section, one evening, 11 passes, all at 95–100 %.** "At any speed" and weak spots that move as
    the owner improves are untested. The newest passes weigh most (half-life 8) to follow improvement,
    but that isn't measured.
  - **Whether the bars that repeat are the owner's or the scorer's.** Repeating rules out noise, not a
    systematic scorer error. Bar 1's fast run sits near the matching window, and the stem-as-DI control
    can't test the DI's own detector. The way to it, as in D65, is a pass with known errors (a counted
    phrase with notes left out on purpose).
  - **Whether drilling helps:** no drill has been played yet. Its speed rule and the trainer hand-off
    are unit-tested against fakes (`tests/test_weak_spots.py`), not heard.
  - The per-note output's correctness on audio is checked on a synthetic pass (3 notes dropped, 2 late
    by 30 ms, 2 a fourth off), not on a labelled real DI.

## D72 — PROGRESS: is practice paying off, per Section and overall, under one score rule
- **Question:** Practice logs every scored pass (`practice-log.jsonl`), but nothing shows the owner
  whether they're getting better. Can GuitarMood show it per Section (best clean speed, score, timing and
  pitch over days, passes and minutes) and overall (minutes a day, a streak, personal bests), and say so
  the moment a pass sets a best? The catch: the score rule changed twice on the owner's first day (D63's
  alignment, D65's free extras), the log lines don't say which rule scored them, and old and new scores
  aren't comparable.
- **Design:**
  - **The rule is recorded from now on.** `coach.RULE = 3` (1 = D59/D60, 2 = D63, 3 = D65) is in every
    score, and Practice logs it with the pass's length (`"rule"`, `"seconds"`), and `"best"` when the
    pass set one. All three are additive. `progress.RULE` must equal `coach.RULE` (a test parses coach.py).
  - **Old-rule passes are scored again from their kept DI, not shown as "old rule" and dropped.** The
    owner's whole history so far is old-rule, and it's the baseline every later day is compared with.
    Dropping it would leave the trends empty and make the first pass under the new rule a "best" against
    nothing. The DI of the last 12 passes per Section is kept, so most of it can be scored again for
    about 1.2 s of quiet CPU a pass. `progress.rescore` does it with Practice's own background scorer
    (`practice_coach.default_scorer`: one math thread, idle class, D66) and Practice's latency hint
    (D63), oldest first, one pass at a time. It writes `practice-rescore.jsonl` beside the log, and the
    log is never rewritten. It runs only while GuitarMood runs the rig and Practice is idle: not while
    the loop plays, a pass is being scored or a Take records, checked before each pass. With no router
    (an offscreen render, `GUITARMOOD_NO_RIG`) it never runs. A pass whose DI is gone stays old-rule:
    it counts in passes, minutes and the streak, never in a trend or a best. A pass that can't be scored
    again (its Section deleted or marked again, a bar loop with no cached grid) is noted and not retried.
  - **Which DI is which pass:** Practice writes a pass's DI just before scoring it and scores one pass
    at a time, so a line's DI is the newest WAV of its Section stamped after the line before it.
  - **Personal bests** (`progress.best_news`), only against passes of the same Section and bar loop
    under the same rule: clean at a speed no clean pass reached ("New best: clean at 85 %"), or the top
    score at a speed played before ("New best at 85 %: 62 (was 58)"). The toast's border turns green, SHORTS'
    verdict shows it, and the phone shows the Section's best and the streak.
  - **Days** are the local date of each line's `t` (Practice writes local time), so a session over
    midnight counts on both days. The streak runs up to today, or up to yesterday until today has a pass.
  - **A trend point** is a day's median at the speed most of that day's passes were played at (a tie
    goes to the faster one), labelled with that speed. A median over mixed speeds would show moving up
    a speed as getting worse. Whole-Section passes only: a bar loop counts in passes and minutes.
  - **Reading is incremental:** `progress.JsonLines` re-reads a file only when its size or mtime moved,
    and then only the bytes it hasn't read (a half-written line waits). A replaced or shrunk file is read
    from the top. The merge with the rescores converts only new passes.
  - **UI:** the PROGRESS panel (`P`, SHORTS → PROGRESS, `GUITARMOOD_PANEL=progress`). Three tiles (day
    streak, last 7 days, all time), minutes a day over four weeks as columns, a PERSONAL BESTS line per
    Section, then per Section its tiles and three small line charts (score, timing within 25 ms, pitch),
    each one series on a 0–100 axis with hairline gridlines and a hover readout. The rescoring status and
    which passes are left out are said in words at the top.
- **Method:**
  - **The owner's real log, read only:** `progress.summary` and `progress.pending` on
    `~/Music/fcb-rig/shorts/practice-log.jsonl`.
  - **Rescoring the owner's passes** as GuitarMood would (`d72/rescore_bench.py`), on a copy of the
    shorts folder in /tmp, with the rig down, at idle priority on one thread. Raw: `d72/rescore.csv`.
  - **The cost of reading** (`d72/read_cost.py`): the real log, and its lines repeated to 1,000 and
    10,000 passes (simulated sizes). Raw: `d72/read-cost.csv`.
  - **Tests:** `tests/test_progress.py`, 15 tests on synthetic logs in tmp: incremental reading (a
    half-written line, a replaced file), days and streaks over midnight in local time, mixed speeds, bests
    per rule version and scope, the best-news wording, rescoring (matching DI to lines, the hint,
    stopping while busy, errors not retried), Practice logging the rule and saying a best, `coach_status`
    and the bridge as QML reads it, and the bridge rescoring only with a rig and Practice idle.
    `conftest.py` sets `GUITARMOOD_RESCORE=0`.
  - **Offscreen renders** at 900x600 and 1920x1080: the real log as it is, the real log with the
    13 rescores applied (a copy in /tmp), and a simulated 150-pass, 14-day log (`d72/demo_log.py`).
- **Result:**
  - **The owner's log:** 18 passes, all on Dec 10 between 19:51 and 20:13, all scored under rule 1
    (D63 merged at 20:30). 17 are unison part 1 (4 at 85 %, 1 at 95 %, 12 at 100 %) and 1 is unison part 2
    at 80 %. 16.2 minutes of scored passes, a 1-day streak. 13 of the 18 still have their DI; the 5 oldest
    (19:55–20:00) were pruned when the 12-per-Section limit was reached. The matching paired all 13
    correctly (each WAV stamped 2–4 s before its line).
  - **Rescored:** 13 passes, 14.9 s of CPU in all (1.12–1.27 s each), 15.1 s wall. Unison part 1 under
    rule 1 scored 19.9–50.8 (median 23.2 at 100 %); under rule 3 it scores 38.3–66.8 (median 58.0 at 100 %).
    The two clusters of the old scores were alignment, not playing (D63). Part 2's one pass: 26.6 → 30.0.
    The scores match D65's `rescore-final.csv` within 0.5 except 20261210-200930, which D65 scored without the hint
    (27.5) and the hint lifts to 38.3 (pitch_ok 0.18 → 0.38).
  - **What the trend shows:** one day only, so no trend across days yet. Within the evening the score was
    flat: a median of 58.1 over the first five passes at 100 % and 57.8 over the last six. No pass was
    clean. The nearest was 20:10:24 (hit 91.8 % against 93 %, 74.7 % within 25 ms against 75 %), and the
    best hit share was 92.9 %. So the first clean pass at 100 % is close, and when it comes it will be
    announced as a best.
  - **The cost of reading:**

    | Passes | Log | First read + summary | Refresh, nothing changed | Refresh after one more pass | Full json parse |
    |---|---|---|---|---|---|
    | 18 (real) | 77 kB | 0.7–1.0 ms | 0.014 ms (a stat) | 0.16 ms | 0.5 ms |
    | 1,000 (simulated) | 3.9 MB | 33–41 ms | 0.014 ms | 0.46 ms | 28 ms |
    | 10,000 (simulated) | 39 MB | 351–367 ms | 0.014 ms | 3.8 ms | 307 ms |

    Before the merge was made incremental, a refresh after one more pass took 56 ms at 10,000 passes.
    Practice's best check runs on its scoring thread, not the UI's.
  - **Renders:** at both sizes nothing is clipped, and the Close button sits inside the modal. At
    900x600 the content scrolls and the three trend charts stay side by side. The real log reads "18
    passes from an older rule … 13 are waiting to be scored again, 5 no longer have their recording".
    With the rescores applied it reads part 1's best score 67 at 100 % and a single day's point per chart.
  - Tests: 15 new, and the suite passes (490). One of three full runs at idle priority failed only
    `test_tuner.py::test_the_live_tuner_reads_a_capture`, the flake D65 noted.
- **Conclusion:**
  - PROGRESS ships, with old-rule passes scored again from their kept DI. The owner's first evening
    becomes the baseline: 58 at 100 %, not clean yet. The 5 passes with no DI are only minutes.
  - Bump `coach.RULE` and `progress.RULE` together whenever the score or "clean" changes. The kept DI of
    the last passes is then rescored the same way, and the rest drop out of the trends.
  - The log stays append-only. New fields are additive (`rule`, `seconds`, `best`).
- **Not measured yet:**
  - **Rescoring on the live rig:** the bench ran with the rig down. D66 measured the same scorer, one
    pass at a time, as costing the rig nothing measurable. It starts 30 s after GuitarMood does and looks
    again every 2 minutes.
  - **A trend across days:** the owner has practised on one day. The charts were checked on simulated
    data only (`demo_log.py`: drawn scores, not playing).
  - **Is the median at the day's main speed the right summary?** A day split evenly between two speeds
    shows only the faster. Days with too few passes (1–2) give a noisy point. Each point says how many
    passes it is.
  - **Minutes** are scored passes only. A pass listened to, skipped while the last one was still being
    scored, or played during a Take isn't counted, so practice time reads low.
  - **SHORTS still shows the logged score** of an old-rule pass (its last pass reads 22 while PROGRESS
    reads the same pass's rescore). It's right from the next pass on.
  - **A 10,000-pass log** takes ~0.35 s on the UI thread when GuitarMood starts. That's years away at
    today's pace, but `practice.coach_status` already parses the whole log on each SHORTS refresh
    (307 ms at that size) and would need the same incremental reader.
  - **The `P` key** was checked by the renders and the shortcut list, not by a key pressed offscreen.

## D73 — A third of the owner's hits read as the wrong pitch: the scorer, or the playing?
- **Question:** on the owner's kept passes of In the Name of God (unison part 1), coach.py reads 32–42 %
  of the hit notes as the wrong pitch class in every register (D71), while the record's own guitar stem
  played as the DI reads 2–8 %. A wrong-pitch hit counts a quarter in the score and feeds pitch_ok. Is
  that the scorer misreading a real DI, or what the owner played?
- **Hypotheses**, cheapest first:
  1. a tuning or reference offset (the record off A440 or a semitone, the owner in standard);
  2. octave and harmonic reads (a fifth or a fourth off) on low, palm-muted or distorted notes;
  3. the pitch window: read too early (the pick) or too late (the next note), since real attacks sit
     ~12.6 ms before the detected onset (D65);
  4. the expected side: the stem's transcription has the wrong note (keys in the stem, D61), or the
     matching pairs the expected note with the wrong DI onset (a real DI has ~190 extra onsets, D65);
  5. polyphony: a ringing note under the new one, read as one pitch.
- **Method** (11 usable passes of unison part 1, 3,287 hits; the owner's DIs and the stem read only; rig
  down, one thread, idle priority, D66). Scripts and raw data in `d73/`:
  - `hits.py` → `hits.csv`: every hit with today's coach.py (`--notes` detail, its free alignment):
    expected note, the DI's read, the verdict, the DI time. Plus the stem played as the DI.
  - `analyze.py` (CSVs only) → `confusion.csv` (expected × read class), `intervals.csv`, and the tables
    below.
  - `pyin_check.py` → `pyin.csv`: a second, independent reader (librosa pyin, a time-domain f0) in
    the same window on both sides, for every hit, and the stem's tuning.
  - `windows.py` → `windows.csv`, `windows-extra.csv`: each pass re-scored at the latency coach gave it
    (the same hits), with the DI's pitch read in 10 other windows and CQT lengths, and 4 "new energy"
    reads (the CQT after the onset less the CQT before it, for a note ringing underneath).
  - `neighbours.py` → `neighbours.csv`: for each hit, other DI onsets within ±60 ms that read the right
    class (the matching's choice), and how loud the expected class is in the DI's own chroma (polyphony).
  - `grains_check.py` → `grains.csv`: D59's "owner-di" grain pass of unison 1 (no wrong note) read by
    coach and pyin, to see why D59 read pitch_ok 0.63–0.82 there.
- **Result:**
  - **1, tuning: no.** The read minus the expected class is 0 on 58.8 % of hits, then −1 on 7.5 %, +1 on
    5.4 %, ±3 on 3.6–4.2 %: no constant offset. pyin puts the owner's DI at +0 cents and the stem at
    +10 cents (pyin's grid is 10 cents), far inside a CQT semitone bin. The record is C standard
    (Train of Thought preset notes), which the B-standard seven-string plays at pitch; no `eb` retune.
  - **2, harmonics: no.** Of 1,128 wrong hits, 81 read a fifth off and 87 a fourth, against 320 a
    semitone and 214 a minor third. Whole octaves (214 hits) already count as right. Notes under G3 read
    wrong a little more (43.6 % of 346) than the rest (33.2 % of 2,941).
  - **3, the window: no.** At the same hits, every other window reads the same or worse (pitch_ok
    median over the 11 passes; `windows*.csv`):

    | DI pitch read | pitch_ok, median (range) |
    |---|---|
    | coach: 20–120 ms after the onset, cut at the next | **0.660** (0.560–0.734) |
    | 0–60 / 20–60 ms, cut | 0.660 / 0.660 |
    | −10–50 ms, cut | 0.646 |
    | 40–120 ms, cut | 0.640 |
    | 20–120 ms, not cut | 0.645 |
    | 20–200 ms, not cut | 0.505 |
    | CQT filter scale 0.5 (3 windows) | 0.623–0.635 |
    | new energy (after less before, 4 variants) | 0.424–0.559 |

  - **4, the expected side and the matching: a small part.**
    - **Two readers agree on the DI.** Where coach reads a hit wrong, pyin reads the same wrong class
      65 % of the time (689 of 1,062 voiced). Both sides read alike by both readers on 2,323 hits, and
      of those the DI's class differs from the stem's on **25.7 %**. pyin on both sides, coach not used
      at all, calls 35.5 % of voiced hits a different class; coach calls 34.3 %.
    - **The reader's own share is at most ~5 %:** coach says wrong while pyin says the DI and the stem
      agree on 172 hits (5.2 %). pyin disagrees the other way on 260 (coach right, pyin different), so
      it isn't the better reader, only a second one.
    - **The stem's read:** coach and pyin agree on 288 of 327 stem notes. Two notes (497.40 and
      497.98 s) are a clear misread: coach hears D, pyin hears C, and the owner plays C every pass
      (20 hits).
    - **The matching's choice:** 127 wrong hits (3.9 % of hits) have another, unmatched DI onset within
      ±60 ms that reads the right class.
    - **Notes the owner plays another way every pass:** 31 of 319 notes read the same wrong class in
      ≥ 60 % of passes (153 wrong hits). Those are the stem misreads above, or the owner's own version
      of the line; nothing here says which.
  - **5, polyphony: no.** On wrong hits the expected class is at ≥ 0.8 of the DI chroma's loudest class
    13.8 % of the time, the same as a class a fourth away (14.1 %) and less than a semitone away (19.2 %).
    A right note hidden under a ringing one would stand out; it doesn't.
  - **What the wrong reads look like** (`confusion.csv`): neighbours in the line and in the scale.
    449 of 1,128 wrong reads are the previous or the next expected note's class (216 when the reads are
    shuffled among the wrong hits), and the reads are other notes of the riff's C–Db–E–F–G–Ab–Bb.
    - **Scattered, not systematic:** 607 wrong hits fall on 105 notes where no class comes back in 60 %
      of passes. pyin reads the same wrong class as coach on 61 % of those, as often as on the notes that
      read alike every pass (61 %).
    - **Harder where the playing is harder:** wrong on 48.2 % of hits less than 100 ms after the last
      note, 29.3 % at 100–160 ms (the riff's 16ths), and 39.0 % after a gap over 160 ms (phrase entries).
    - **It improved through the evening:** the right share per pass in order runs 0.63 0.62 0.56 0.66
      0.66 0.71 0.61 0.73 0.64 0.66 0.73 (Spearman rho with the order +0.55).
  - **D59's grain warning was the bench, not the reader** (`grains.csv`): on its grain pass (no wrong
    note) coach reads 111 of 343 hits wrong, and pyin reads coach's wrong class on only 17. 83 reads
    land 20 or more semitones low, on high notes (median G#4/72, the pass's median is F4/65) that pyin
    finds nearly unpitched (voicing probability 0.02, against 0.34 on right hits): palm-muted low notes
    resampled up two to three octaves. Notes from G#4 up read wrong 47 % of the time, the rest 25 %.
    Two readers that fail on a bad signal fail differently. On the owner's passes they agree.
- **Conclusion:**
  - **Mostly the playing, not the scorer.** No hypothesis explains the 32–42 %. Two unrelated pitch
    readers agree the DI sounds another class at about a quarter of the hits. The wrong reads are
    neighbouring notes of the riff, vary from pass to pass, rise on fast notes and fall over the evening.
    The scorer's own errors (reader, stem misreads, matching) add at most ~10 of the 34 points between
    them, and no one fix takes back more than ~5.
  - **Nothing ships in coach.py,** and RULE stays 3. Each candidate fix (a second reader that can say
    "right", octave or neighbour leniency, a pitch-aware matching) would give back at most ~4–5 points
    of pitch_ok and make some wrong notes free. pyin would also cost more than the 1.2 s a pass D66
    allows.
  - **The pitch numbers in SHORTS and weak spots can be taken as read**, with D71's "(rough)" label kept
    until a labelled take exists.
- **Not measured** (what would settle it):
  - **Ground truth on a real DI.** There is no label of what the owner played. The take that settles
    it: the unison at 50–70 % read off the NOTES tab, or a counted phrase with a few wrong notes played
    on purpose. If the wrong share drops a lot at the slow speed, it's the playing at tempo.
  - **The guitar-only line:** a tab of the unison would say whether the 31 notes the owner plays
    another way every pass are stem misreads, keys in the stem, or the owner's version.
  - **One Section, one evening, all passes at 95–100 %.** Other songs, slower passes and the Boden
    (active pickups) aren't checked.
  - pyin's 10-cent grid is coarser than a cents-level tuning check needs. It's enough to rule out a
    semitone-scale offset.

## D74 — TODAY'S PLAN: one button for ~20 minutes of practice, built from the owner's own data
- **Question:** the pieces exist (Sections, the trainer, weak spots D71, PROGRESS D72, Takes D55), but
  each session starts with "what now?". Can one button lay out about 20 minutes from the owner's own log,
  run it hands-free from the pedal without cutting a pass, survive a GuitarMood restart, and end by
  saying honestly what moved?
- **Design** (`plan.py`, pure: data + date in, the same plan out; `practice.py` runs it):
  - **The main Section** is the library Section practised last (else the current one). The steps, in order:
    1. **WARM-UP** (3 min): a Section that already came out clean, another one first, 10 % under its best
       clean speed. Else the best-scoring one, 10 % under its slowest played speed.
    2. **WEAK SPOTS** (6 min): D71's drill exactly (its loop, speed and trainer on). Until 4 scored passes
       cover a bar, **FIND WEAK SPOTS**: whole passes at a speed already played, trainer off, so they rank
       and compare (6–10 min, the 4 passes it needs).
    3. **SPEED LADDER** (the rest of ~20 min, at least 5): the whole Section, trainer on, from the best
       clean speed (never clean: 10 % under the slowest played). Resolved when it starts, so a faster
       clean pass earlier today raises it.
    4. **PERFORM** (one pass): the whole Section at today's best clean speed, else where the ladder
       left it. At 100 % it's a Take (SW4 semantics: it waits for SW4 keep or SW5 discard, never kept for
       the owner); under 100 % it's one scored pass, because Takes always play at full speed (D55).
    5. **REVIEW** (optional, 3 min): the Section played longest ago (≥ 3 days), else one never played, at 50 %.
  - **No data:** no Section → GET STARTED (D70). Sections but no pass → FIRST PASSES at 50 % (≥ 4 passes,
    ≥ 8 min), a LADDER from 50 %, PERFORM.
  - **Running it:** each step sets the Section, loop, speed and trainer. Time counts only while Practice
    plays or a Take records. A step moves on when its time is up **and** the loop wraps (the pass watcher's
    wrap, tokenised by step so a stale watcher can't move the next one), after its passes (PERFORM), when
    its Take is settled, or on NEXT. **Pedal:** no new switch and no flash. SW5 with no Take waiting is
    NEXT STEP while a plan runs (the next Section otherwise), SW1 pauses and resumes. **Phone:** a TODAY'S
    PLAN card with the steps, the current step's why, a ticking "m:ss left" (each message carries the
    laptop's clock), NEXT STEP / STOP / RESUME / START.
  - **Resume:** `practice-plan.json` beside `section.json` (the run: plan, step, seconds per step, wraps,
    log), saved on change and every 15 s. Same day only: on a restart it's "paused" until SW1 or RESUME.
    Another day's file is ignored and today's plan is built fresh.
  - **The summary:** minutes played, passes scored in the run's window, best clean speed before → after
    (PROGRESS's rule-3 passes), the drilled bars' share of notes missed before today vs today (D71's
    aggregate: the usual half-life before, equal weights today; "too few to compare" under 4 passes;
    "about the same" within 5 points; "timing and pitch are rough"), new bests, and "one session is one
    point".
- **Method:** offscreen, no rig, one thread, idle priority. Nothing touched the FCB or a running rig.
  - `today.py` → `plan-real.csv`: the plan from the owner's real Shorts folder for 2026-12-10, read only.
    `plan-rescored.csv`: the same on a copy with D72's `rescore.csv` as `practice-rescore.jsonl` and
    D71's notes (`render_fixture.py rescored`), so the weak-spot step has data to rank.
  - `cost.py` → `cost.csv`: `plan_status()` (run on every SHORTS refresh) timed 200× per fixture.
  - `shots.sh`: SHORTS and the plan card at 900x600 and 1920x1080 for five fixtures (real, rescored,
    new user, paused by a restart, done with **simulated** passes). `phone_shots.sh`: the phone page at
    390 px, running and done.
  - `guitarmood/tests/test_plan.py` (19 tests): plan building on synthetic logs (setup, new user, typical,
    400 shuffled passes → the same plan, never clean, old-rule only), the run functions, the summary's
    wording, and Practice end to end with fake players: a 1 s Section at half speed whose step is up after
    3 s moves on within 0.3 s of a pass's start; SW5 skips; a 100 % PERFORM Take waits for SW4; a restart
    resumes with its time; yesterday's run is ignored; STOP restores the trainer; the weak step is the
    drill. Plus the SHORTS map and a QML binding on it, the phone's brief, and the remote's `plan` action.
- **Result:**
  - **The owner's plan today** (18 passes, all scored under rule 1, so none count as clean or best, D72):

    | # | Step | What | Min | Why |
    |---|---|---|---|---|
    | 1 | WARM-UP | unison part 1, whole, 75 % | 3 | 10 % under the slowest played (85 %) |
    | 2 | FIND WEAK SPOTS | unison part 1, whole, 85 % | 6 | weak spots need 4 scored passes, 0 so far |
    | 3 | SPEED LADDER | unison part 1, whole, from 75 %, trainer | 6.5 | never clean yet |
    | 4 | PERFORM | unison part 1, whole, where the ladder ends | one pass | not a Take unless at 100 % |
    | 5 | REVIEW (optional) | As I Am solo, whole, 50 % | 3 | never played |

    With the note "Your passes so far were scored under an older rule…". Total 20.0 min.
  - **After the rescore with D71's notes** (`plan-rescored.csv`): step 2 becomes **WEAK SPOTS, bars 1–2 at
    85 % with the trainer** ("most-missed bars 1–2 across your last 11 passes, 10 % under your slowest
    there (95 %)"), the warm-up says "best score 67 at 100 %", the rest is the same.
  - **Cost:** building a plan from the files is 1.8 ms (real) and 10.4 ms (rescored, with weak spots);
    the summary 8.2 ms. Cached on the files' stats, a SHORTS refresh then costs 0.05–0.08 ms.
  - **Renders:** the plan lives in a one-line chip in the SHORTS header (TODAY'S PLAN · ~20 MIN ▸ START,
    then PLAN 2/5 · WEAK SPOTS 3:42 ▸ NEXT STEP), so SHORTS fits at both sizes as before. A first version
    as a strip above the list pushed the bottom buttons off the 1920x1080 modal; the chip doesn't. The
    card (ready, paused, done) and the phone card fit with nothing clipped.
  - **Tests:** 19 new (and the plan action in `test_remote.py`), the full suite 527 passed.
- **Conclusion:** TODAY'S PLAN ships in SHORTS and on the phone. The plan is deterministic and each step
  says why it's there. The pedal needs no new switch: SW5 is NEXT STEP while a plan runs. A step never
  cuts a pass, and PERFORM never keeps a Take for the owner. For the owner today, the useful parts are
  FIND WEAK SPOTS and the summary's before/after. Their old-rule passes give no clean speed yet, so the
  ladder starts 10 % under the slowest played.
- **Not measured:**
  - **No plan has been played.** Whether 20 minutes in this order helps, whether step times feel right,
    and whether the ladder's start is too slow are open until the owner runs a few.
  - **The drill's effect over one session** is what the summary reports, but a day's misses move with the
    day (D71/D72): the summary says so. Only a week of plans would say if WEAK SPOTS pays off.
  - **The PERFORM Take on the rig** (recording, cameras) is tested with fake players only, as D55's are.
  - The done fixture's passes are **simulated** log lines, for the render only.
  - The phone shots run under Chrome's virtual time, which stalls the event stream, so their badge reads
    OFFLINE. The page is live in use.

## D75 — TRACK PIPELINE: every song a card on its way to a public Short, with one next action
- **Question:** a song now goes through ten things before it's a public Short (Backing, Sections,
  practice, filming, render, check, upload, public), spread over STUDIO, SHORTS, TAKES and the YouTube
  app. Can one board read where every song is from the files alone, give each song exactly one obvious
  next action, and say exactly what blocks filming?
- **Design** (`pipeline.py`, pure reads; `pipeline_bridge.py`; `PipelinePanel.qml`):
  - **Stages, each from a file:** IMPORTED (audio in RECORDS) · BACKING READY (both
    `backing/<id>.*.flac`; the `backing-queue/<id>.json` job says queued, rendering or failed, and a
    running job whose worker died reads as queued, as `studio.job` does) · SECTIONS MARKED (a
    `sections/*.json` whose `record` is the song) · PRACTISING (a pass of one of them in the log) ·
    **READY TO FILM** (the gate) · FILMED (a kept Take of one of its Sections: `take.json` keeper or the
    `keeper` link) · RENDERED (`<take>/short.mp4`; its `render--…` job) · CHECKED (`<take>/qc.json`
    `{"ok": true}`, D77's; a missing one, or one older than `short.mp4`, is "not checked yet") ·
    UPLOADED (`youtube.json`, always private) · PUBLIC (only if `youtube.json` says `"privacy":
    "public"`). A card sits in the furthest stage it reached. The song's Short is its Take furthest along.
  - **The gate:** every Section of the song has **3 clean whole passes at 100 %** under the current score
    rule (`progress.passes`' `current`: rule 3, or an old-rule pass scored again from its DI, D72). Bar loops
    and old-rule passes don't count. Until it's met, each Section says what it needs: "unison, part 1: 1 of 3
    clean at 100 %; best clean 85 %", "not played yet", or "no pass scored under today's rule yet".
  - **One next action** (`next_action`, one function): MAKE THE BACKING (again) · MARK SECTIONS (also while
    the Backing renders) · START/RESUME TODAY'S PLAN when the plan's main Section is this song's, else
    PRACTISE <the Section furthest from the gate> AT <its best clean speed, else 10 % under its slowest,
    else 50 %> · FILM IT · RENDER THE SHORT (again) · CHECK THE SHORT · FIX: <the first QC problem> ·
    UPLOAD (PRIVATE) · MAKE IT PUBLIC IN THE YOUTUBE APP · WATCH IT. While a Backing or a Short renders the
    button is disabled and says so; filming and rendering wait for the Backing (the Short is mixed over it).
  - **Order and NEXT UP:** actionable cards first, then the furthest along, then the closest to the gate.
    A card whose step is in the YouTube app sorts after those, because nothing in code ever records that
    it went public, so it would hold NEXT UP for good. NEXT UP is the first card's action.
  - **Seams for the parallel work:** FILM IT calls `pipeline.filmIt(song)`: D76 sets `Pipeline.film`; until
    then it selects the song's first Section, opens SHORTS and says "SW4 records a Take". CHECK, FIX and
    UPLOAD call `pipeline.openShort(take)`: D77 sets `Pipeline.preview`; until then TAKES opens on that
    Section.
  - **TODAY'S PLAN** (small change to `plan.pick_main` and the REVIEW step, D74): with the pipeline's hints,
    among the Sections played on the last day the song closest to the gate is the main one, and a filmed
    song's Sections are never the main one but come back as the REVIEW once a day (not played today).
    Without hints the plan is D74's exactly.
  - **UI:** PIPELINE (`I`, free in Main.qml; SHORTS → PIPELINE; GET STARTED's good to know). A lane strip
    counts the songs at each stage (click one to show only those), NEXT UP, then the cards: cover art (the
    picture embedded in the song file, pulled out once by ffmpeg on a worker thread into
    `covers/songs/`), title and artist (ffprobe, also on that thread), the ten-stage track, the action's
    why, the gate per Section as three dots, and the button. The phone's TAKES tab lists song, stage, next.
- **Method:** offscreen, no rig, one thread, idle priority, nothing near the FCB or a running rig.
  - `guitarmood/tests/test_pipeline.py` (19 tests): one song walked through every stage on a tmp tree
    (including a dead worker, a failed Backing, a failed render, a failing and a stale QC); the gate (old
    rule, loops, under 100 %, not clean, a rescore that makes it); the action choice (the plan, the
    bottleneck Section, Sections while the Backing renders, filming waiting for it); the order; the cache
    (`pipeline.takes` re-read only when a stat moves; 50 cached reads under 10 ms each); the plan's hints
    (`pick_main`, the REVIEW rotation, `practice.today_plan` from disk); the bridge to QML (FILM IT through
    both the fallback and a wired-in `film`); the phone's snapshot; the cover extractor (a fake ffmpeg);
    the key `I` unique among Main.qml's shortcuts.
  - `experiments/d75/measure.py` → `real.csv` (the owner's songs, read only), `plan.csv` (TODAY'S PLAN today
    with and without hints), `cost.csv`, `twelve.csv` (the fixture's board).
  - `experiments/d75/fixture.py`: 13 songs, one per stage, as one-second silent mp3s with tags and cover
    pictures, and **simulated** passes, Takes, QC and youtube.json files. `shots.sh`: PIPELINE at 900x600
    and 1920x1080 over the owner's tree, the fixture and an empty tree, plus SHORTS and GET STARTED.
- **Result:**
  - **The owner's songs today:**

    | Song | Stage | Gate | Next |
    |---|---|---|---|
    | In the Name of God | PRACTISING | 0 of 5 Sections | START TODAY'S PLAN (it centres on unison, part 1) |
    | As I Am | SECTIONS MARKED | 0 of 1 | PRACTISE SOLO AT 50 % |

    Unison, part 1 has 17 passes, 12 of them at 100 %, and unison, part 2 has 1. All 18 were scored under
    rule 1 and none has been scored again yet, so none counts: "0 of 3 clean at 100 %; no pass scored
    under today's rule yet". Intro, main riff, the solo and As I Am's solo were never played. Both songs
    have their Backings, no Takes, and nothing is queued. Both records carry the same embedded picture
    (the YouTube Music download), which the cards show.
  - **TODAY'S PLAN** is unchanged for the owner today (`plan.csv`): every song's gate progress is 0, and
    nothing is filmed.
  - **Cost** (`cost.csv`): a cached board (a stat walk) is 0.22 ms for the owner's 2 songs and 1.0 ms for 13;
    the first read 1.4 ms and 8.9 ms; a new pass line then a board 3.5 ms. The panel re-reads every 3 s
    while open and every 20 s closed (for the phone).
  - **Renders:** the board fits at both sizes. Buttons sit inside the modal, long FIX labels elide, the
    13-song list scrolls under the lane strip and NEXT UP, and the empty tree shows ADD A SONG IN STUDIO.
    SHORTS still fits at 1920x1080 with the extra PIPELINE button (two rows of buttons).
  - **Tests:** 19 new; the full suite passes (546).
- **Conclusion:** the PIPELINE ships as a panel and a list on the phone. Every stage is read from a file
  another part already writes, except `qc.json`, which D77 will write. For the owner today it says one
  thing: In the Name of God is the song to play, through today's plan. Its first clean passes at 100 %
  under today's rule will start the gate.
- **Not measured:**
  - **FILM IT and the Short's preview are stubs here.** The buttons reach `filmIt` and `openShort`. What
    they do once D76 and D77 plug in is theirs to test. The fallbacks (SHORTS for SW4, TAKES on the
    Section) have only been rendered and unit-tested, not clicked by a person.
  - **`qc.json`'s shape is assumed** (`{"ok", "problems"}`, problems as strings or `{"text"}`). If D77
    writes something else, CHECKED stays "not checked yet".
  - **PUBLIC never shows for a real upload:** `youtube.py` never records a Short going public (the owner
    does it in the app), so a real card stops at UPLOADED with "make it public in the YouTube app". Reading
    the privacy back from YouTube would need an API call, and none is made here.
  - **The plan's tie-break hasn't changed a real plan yet:** with every gate at 0 it can't. It acts once
    two songs are played on the same day and one is closer to its gate.
  - The fixture's passes, Takes, QC results and uploads are **simulated** files, used only for the
    renders and `twelve.csv`. The phone list is checked through its snapshot and the page's source, not
    rendered in a browser.

## D76 — FILM IT: a pre-flight, 3 Takes back to back, the best kept and rendered by itself
- **Question:** filming a Short takes a dozen steps: cameras up and framed, disk, rig, tuning, Practice at
  100 % with the trainer off, a Take, SW4 keep, again, pick the best, render, clean up. Each step can ruin
  the session and none of them says so in advance. Can one button check everything that can be checked
  cheaply before a note is played, record the Takes, keep the best by itself, and never lose a Take
  before its Short exists?
- **Design** (`filming.py`, pure where possible; `practice.py` runs the session; `filming_bridge.py` and
  `FilmItPanel.qml` are the panel; `remote.py` and `remote.html` are the phone):
  - **The pre-flight.** Each check is `{id, label, level ok/warn/fail, detail, fix}`. All of them are
    passive and run before the session, never during a Take (D66). One background thread takes every
    camera's snapshot in parallel, under the same camera lock a Take holds.

    | Check | Blocks START (fail) | Warns |
    |---|---|---|
    | Section | missing, or longer than 59.5 s (`render.LONGEST_S`) | outside 25–55 s |
    | Rig | not live, or a Take recording or waiting for SW4/SW5 | TODAY'S PLAN running (FILM IT stops it) |
    | Camera, one per Angle | no picture (with the fix for SRT phones or USB, and for busy or unplugged) | dim (mean luma < 55 of 255); framing moved since the last keeper (> 18 %) |
    | Disk | free < 3 Takes + the render + 2 GB reserve | under 5 GB to spare after that |
    | Dropouts | (never) | a drop, silence or USB cut in the last 10 min, or Qtractor ≥ 70 % of its cycle |
    | Tuning | any string off by more than ±10 cents (median of its last 8 readings, ≥ 3 needed) | a string over ±5 cents, only some strings heard, or none yet |
    | Guitar input | (never) | ≥ 3 samples at full scale, p95 50 ms RMS under −35 dBFS, or strums under −40 dBFS |
    | Phone remote | (never: information only) | |

    - **Disk estimate:** (Section + 3 s) × (DI, Rig Print and Record Print at 0.96 MB/s, + 1.6 MB/s per
      SRT phone and 4.0 MB/s per USB camera) × 3 Takes, plus the keeper's video again and 300 MB for the
      render, plus 2 GB reserve.
    - **Framing** compares an 18×32 grey thumbnail with the one saved in `<keeper>/framing/<angle>.jpg`
      when a FILM IT keeper was chosen. It takes the mean absolute difference after levelling the means,
      so a lamp switched on isn't counted as a move. The **input level** comes from the newest pass DI
      Practice kept (`shorts/passes/`, under 3 h old). Without one, it comes from the panel's tuner
      strums, and "not measured" passes. The **tuning** check listens on GuitarMood's own tuner, only while
      the panel is open and the rig is live, and stops once every string is heard or after 90 s. SW10's
      tuner feeds it too.
  - **Arming.** While the panel is open and nothing fails, Practice is armed: **SW4** (bank 9's RECORD)
    starts the session, and every other switch keeps its meaning. No new switch, no flash. The phone's START
    and the panel's START do the same.
  - **The session** (`filming.Session`, its own thread): it stops a running plan and Practice, selects
    the Section, and sets 100 %, trainer off and click COUNT-IN. Takes 1..3 then run back to back, each
    a normal Practice Take (D55) that plays to the Section's end. It's scored between Takes by the same
    scorer as a pass, with the latency and hint pinned (never during a Take, D66), and logged as a 100 %
    pass, so PROGRESS and the pipeline (D75) see it. Takes are 8 s apart ("Take 2 of 3 in 7 s · SW4 now
    · SW1 stops"). While filming: **SW1** stops the session, **SW4** stops a Take mid-way (kept on disk,
    never the keeper) or starts the next one now, and **SW5** discards a Take (mid-Take, or the one
    just recorded during the pause), which then goes again with the same number. Every other switch says
    "FILM IT is filming X: SW1 stops it". The studio's preview "stop" doesn't end the session. The trainer
    and click are restored afterwards.
  - **The keeper:** only whole Takes (played to the end, not stopped) count. They rank by **every
    Angle present** (none dropped), then **clean**, then **score**, then share **within ±25 ms**, then
    lower mean |offset|, then the later Take. The "every Angle" tier is an addition to the brief: a Take
    whose camera dropped can't make the Short it was filmed for. `render.keep()` then
    `render.queue_render()`, "Kept take 2 (score 71, clean) · rendering". After 5 s, the panel emits
    `keeperReady(dir, section)` and Main.qml opens TAKES. That is the seam where render QC, preview and
    UPLOAD (D77) take over. With no whole Take (stopped early, all discarded), nothing is kept and
    nothing is deleted.
  - **Nothing lost before the render.** The session is written to `shorts/film/<started>.json`
    (keeper, others, each Take's score). `filming.settle()` runs at GuitarMood start, every 30 s, and as
    `uv run filming.py settle`. It deletes the others (through `render.delete`) only when the keeper's
    `short.mp4` exists **and** its render job is no longer active. It skips a Take kept by hand in the
    meantime. If the keeper itself was deleted, the record is "abandoned" and the rest stay.
  - **Entry points:** the Bridge's `filmIt(song_id)` slot (D75's pipeline board: a song id opens its
    first Section without a keeper, and a library Section id works too), SHORTS → ● FILM IT,
    `GUITARMOOD_PANEL=film`, and the phone: a FILM IT card with the checks and fixes, START / CHECK AGAIN /
    STOP / NEXT TAKE NOW, the takes' scores and the keeper. `("film", "open[:ID]|check|start|stop|next|close")`.
- **Method:** everything is **simulated**. Offscreen, no rig, idle priority, no camera or audio device
  opened, nothing sent to the FCB.
  - `fixture.py`: a made-up Shorts folder with two Sections, three Angles (two SRT phones, one USB),
    their "snapshots" as ffmpeg test-pattern JPEGs (`GUITARMOOD_FILM_SHOTS` stands in for the cameras),
    an older keeper with saved framing, and a synthetic pass DI. `ready`: every camera answers, and the
    fretboard frame is moved. `mixed`: also, the picking phone is dim and the USB camera isn't plugged in.
  - `cameras.py` → `camera-checks.csv`: the camera checks on both fixtures.
  - `bench.py` → `preflight-bench.csv`: every step of the pre-flight thread timed, 10 runs, 3 Angles.
  - `di_levels.py` → `owner-di-levels.csv`: the input level of the owner's 13 kept pass DIs, read only.
    These set the input check's limits.
  - `shots.py`: the real `FilmItPanel.qml` with a fake `filming`, in the states ready, recording,
    between and done, at 900x600 and 1920x1080. Also, the whole app offscreen on the `mixed` fixture
    (`GUITARMOOD_NO_RIG=1 GUITARMOOD_PANEL=film`) at both sizes. `phone.py`: the phone card in headless
    Chrome at 420 px (pre-flight, recording, done).
  - `guitarmood/tests/test_filming.py` (26 tests):
    - each check with fakes, and the block/warn rules
    - tuning folds and medians, the DI on synthetic WAVs (normal, clipping, quiet), framing vs light,
      and the disk estimate
    - the ranking
    - Practice end to end with fake players, transport, Angles and scorer: 3 Takes back to back
      (scored never while recording, keeper chosen by clean over score, render job queued, nothing
      deleted, the log, settings restored); SW1 mid-session; STOP with no whole Take; SW5 mid-Take and
      between Takes, then SW4 "now"; a Take that can't record; a Section that doesn't exist
    - `settle()` through running, failed, re-rendering and done jobs, a Take kept by hand, and a keeper
      deleted by hand
    - the bridge: a song's Sections, arming, a flat low B blocking and disarming, then a retune
      unblocking, with the tuner stopped once all strings are heard; a missing camera and no rig; the
      `filmIt` slot; the hand-off once, with framing saved; QML bindings on the live object
    - the phone's snapshot and action
- **Result:**
  - **Pre-flight cost** (3 Angles, fake devices): **0.19–0.26 s** in all (median 0.20 s). The snapshot
    reads take 56–62 ms in parallel, and the last keeper's framing 115–139 ms (three ffmpeg decodes, the
    largest share). The DI stats take 11–60 ms (the first cold), and every check plus the verdict
    under 0.3 ms. It re-runs every 15 s while the panel is open and idle, never while filming.
  - **Camera checks** (`camera-checks.csv`): the moved fretboard frame reads 0.555 (warn, threshold
    0.18). A frame identical to the keeper's reads 0.0. The dimmed picking frame reads luma 37.8 (warn)
    with a framing difference of 0.144, so the levelling keeps a light change under the move threshold.
    The unplugged USB camera fails with "Plug it in (and its USB hub), then CHECK AGAIN".
  - **The owner's input level** (13 passes, Sterling JP70 DI): peak −8.3 to −1.6 dBFS, p95 50 ms RMS
    −23.0 to −18.8 dBFS, **0 clipped samples**. The limits sit well outside that: clipping at ≥ 3
    full-scale samples, quiet under −35 dBFS (12 dB below their quietest pass). None of the owner's
    passes would warn.
  - **Renders:** at 900x600 and 1920x1080, the modal keeps the header, Section chips, thumbnails, every
    check with its fix, and the footer's CHECK AGAIN / START inside its border. The check list scrolls
    if a window is shorter. The session view shows TAKE N OF 3, the three take cards with their scores,
    and STOP / NEXT TAKE NOW / OPEN IN TAKES ▸ inside the modal. Two fixes came from reading the PNGs:
    - The take cards had stretched to the modal's full height (a nested layout fills by default).
    - "FRETBOARD CAMERA" was elided at 130 u. It now has 165 u.
    The phone card fits at 420 px.
  - **Tests:** 26 new. Two races they found are fixed:
    - The session file is now written before the state reads "done", so `settle()` and the hand-off
      never see a stale record.
    - A discarded Take's folder name can come back within the same second, so a Take's result now goes
      to the newest record with that folder.
- **Conclusion:** FILM IT ships: SHORTS → ● FILM IT, the phone, and `filmIt(song_id)` for the pipeline.
  The hard fails are the four in the brief, plus a Section too long for a Short and a Take already
  waiting. The soft warnings are the brief's three, plus a disk with little to spare and a level that
  clips or is quiet. The pedal keeps its meanings: SW4 starts, SW1 stops, and SW4/SW5 act on Takes as in
  D55. The keeper is chosen by itself, and the other Takes outlive it until its Short exists.
- **Not measured:**
  - **No session has been filmed.** Everything above ran on fakes: players, transport, cameras (JPEGs),
    tuner readings, scorer, and render jobs written by hand. The rig, Moblin/SRT phones and the BRIO
    never ran under it.
  - **A real camera's snapshot time** (SRT connect, USB open) isn't in the bench. `angles.snapshot`'s own
    timeout bounds it, and the pre-flight runs them in parallel.
  - **The count-in clicks** may land in each Take's Record Print run-in, before the first note, if the
    click is in what the Record Print captures. Render's audio sync (xcorr of the Record Print with the
    record) might then see them. That's untested on a real render, though the run-in is before the
    Short's start.
  - **The thresholds** (dim 55, framing 18 %, tuning ±5/±10 cents, quiet −35 dBFS) are first guesses
    set on the fixtures and the owner's 13 passes. Real lighting and a re-framed phone may need them
    moved.
  - **8 s between Takes** is a guess. SW4 skips it, and the owner may want it longer.

## D77 — SHORT QC: check the Short before it can leave the laptop, then one UPLOAD · PRIVATE
- **Question:** a rendered Short (D58) went straight to PUBLISH. What in a Short would embarrass the owner
  on YouTube, can a machine find it in seconds right after the render, and can the preview say each
  problem in plain words with its fix, so nothing uploads until the owner presses one button?
- **Hypothesis:** every embarrassing defect leaves a number: loudness and peaks, clips on the DI, the
  guitar against the song, holes in the sound, the length, the format, and per camera on screen its sync
  (measured again per shot), frozen or black pictures and holes in its frame timestamps. One decode of
  the Short plus reads of files the render already wrote cost about a quarter of the render.
- **Method** (`qc.py`, run by `render.render` right after the encode in the same quiet "render" job of
  studio.py, so it waits while Qtractor runs and its ffmpeg is SIGSTOPped if the rig starts):
  - Writes `<take>/qc.json`: `{"ok", "rule", "checks": [{id, label, level ok|warn|fail, value, limit,
    detail, fix, fix_kind}], "problems": [labels of fails], "warnings", "cost", "shots", "rendered"}`.
    `ok` is false only on a fail; D75's pipeline reads `ok` and `problems`. A QC that crashes writes a
    not-ok "The Short couldn't be checked" and never fails the render. A verdict older than `short.json`'s
    `rendered`, or of an older `RULE`, reads as stale (the preview asks to check again).
  - **Thresholds and where each comes from** (no real Take exists yet: `~/Music/fcb-rig/shorts/` has no
    `takes/`, so every number is from D58's figures, the render's own targets or this entry's synthetic
    bench; none is fitted to the owner's footage):

    | Check | Warn | Fail | Source |
    |---|---|---|---|
    | Loudness | ±1 LU from −14 LUFS | ±2 LU | render lands within 0.2 LU (D58) |
    | True peak | over −0.8 dBTP | over 0 dBTP | ceiling −1 dBTP, AAC adds ~0.3 (D58) |
    | Sound clips (AAC) | | ≥1 sample at full scale | |
    | DI clipping | 1 event (≥3 samples ≥0.998 in a row) | 10 events | an interface overload, not a peak |
    | Guitar vs Backing | 1.5 dB off the render's intent (+3 dB over the record) | 3 dB, or under −4 / over +9 dB | measured by a least-squares fit of the Backing stem out of `preview.wav` |
    | Silence | 0.1 s under −60 dBFS (10 ms blocks) | 0.3 s | |
    | Dropout | | 1–200 ms of exact zeros between audio over −40 dBFS (Rig Print, DI) | an xrun's signature |
    | Ends | the DI within 10 dB of its loud level in the last 0.1 s, or the first note late | | |
    | Length | 0.1 s off first note → Section end | 0.5 s short (Take stopped early), over 60 s | render cuts whole frames; YouTube Shorts |
    | Format | | not 1080x1920, 60 fps, H.264 + AAC | render's SIZE/FPS |
    | Sync per Angle | under 20σ | under 8σ, a shot off by 2 frames (33 ms), placed by clock | D58: noisy room 46–48σ, clean 313–333σ, render needs 8σ |
    | Drift per shot | 1 frame (17 ms) | 2 frames | xcorr of the Angle's sound per shot, ±0.25 s, 6 s windows |
    | Black | a flash | 0.1 s of frames 98 % under luma 24 | TV black is 16; a solid blue reads 31.8 |
    | Frozen | 0.5 s | 1.0 s of mean abs luma diff < 0.08 (270x480 scan) | `freeze_calib.csv` |
    | Dropped frames | longest timestamp hole 0.1 s or 1 % missing | 0.25 s | a visible stutter |

    Unshown Angles only warn ("Camera left out" with the render's reason); only Angles on screen get sync,
    black, frozen and dropped checks.
  - **Freeze calibration** (`d77/freeze_calib.py` → `freeze_calib.csv`): testsrc2 at 1080x1920 with
    noise 0–8, still or drifting a pixel a frame, through render's x264 settings, with 1 s of one frame
    repeated. Frozen frames read at most 0.058 (noise 8) and ≤0.007 otherwise; the slowest moving picture
    reads at least 0.90. 0.08 sits between them, all frozen frames flagged and no moving one.
  - **Bench** (`d77/qc_bench.py` → `qc_bench.csv`): D58's synthetic Take (three Angles, 32 s Section),
    full size, the pictures moving test patterns with noise. Each case plants one defect and renders
    the Take with QC; three more alter the clean Short and check again.
  - **Preview** (`ShortPreview.qml`, `takes_bridge.short_view`): SHORT ▸ CHECK & UPLOAD in a TAKES row,
    or `takes.openShort(take_dir)` (the seam FILM IT, D76, calls after keeping a take; it emits
    `openRequested` and GuitarMood opens TAKES with the preview). The thumbnail with ▶ (the mpv window
    TAKES already uses: PySide6-Essentials has no QtMultimedia), the verdict, each fail and warning with
    its fix, RENDER AGAIN where a render setting fixes it and RENDER WITHOUT <ANGLE> for a bad camera
    (take.json `skip`, honored by `render._angles`), a filmstrip of the shots, the title, description and
    tags filled from the song and editable (`<take>/upload.json`, what `youtube.publish` sends), and
    UPLOAD · PRIVATE. A Short that failed, wasn't checked or is stale asks UPLOAD ANYWAY · PRIVATE first.
    After the upload: the link and "make it public in the YouTube app". The phone's TAKES rows show the
    verdict and UPLOAD · PRIVATE, with the same confirm.
- **Result:**
  - **Bench verdicts** (rule 1): clean passes all 21 checks. Each planted defect is caught by its own
    check and nothing else fails: quiet → Sound too quiet; hot → too loud + peaks clip + the sound clips;
    fps30 → Wrong picture format; freeze → Fretboard froze 2.0 s at 0:05; black → Picking black 0.50 s at
    0:09; drops → Picking 18 frames, a 300 ms hole at 0:09; drift (0.2 %) → Fretboard 32 ms off at 0:22,
    a warning; clip → 1864 DI clips; early → 28.0 s of 32.0 s; dropout → one 20 ms cut in the Rig Print at
    0:10. desync is ok with a warning: the render already left the clock-placed Wide out of the Short
    (its clock put it outside), so QC warns "Camera left out" instead of failing a camera nobody sees.
  - **A bug the bench found:** a 30 fps Angle doubled to 60 repeats every other frame, and the first freeze
    mask merged those repeats into a whole-shot freeze (every clean Wide "froze"). Runs are now counted
    alone, a run +1 frame, black frames excluded; the clean case went from a false fail to 0 frozen.
  - **Cost per Short** (32 s Short, 3 Angles, this laptop, idle priority, `qc_bench.csv`): QC took 7.1–14.6 s
    wall and 9.9–19.3 s CPU (the clean case 14.6 s / 19.3 s on the first, cold run, 8.2 s / 11.3 s checked
    again). The whole render job, QC included, took 33.5–47.9 s. The one video decode (the scan plus the
    shot frames) is most of QC's cost.
  - **Real renders:** none exist yet, so there are no real-footage results.
  - **Renders of GuitarMood** (offscreen, `d77/snapshots.sh`, fake YouTube status): the preview with one
    fail and the UPLOAD ANYWAY confirm, and a clean one, at 900x600 and 1920x1080, fit inside the modal
    with nothing clipped; the TAKES row shows the QC line and SHORT ▸ CHECK & UPLOAD.
  - **Tests:** `test_qc.py`, 26 (each check on lavfi media with a planted defect, keys, auto-run after a
    fake render and through studio's render job, a QC crash, waiting while the rig is live, openShort,
    edits are what uploads, private only, confirm on fail, renderWithout, the phone). Full suite 553 passed.
- **Conclusion:** QC ships in the render job, and nothing uploads without the owner pressing UPLOAD ·
  PRIVATE in the preview (or the phone), a failed Short only after UPLOAD ANYWAY. The bench catches
  every planted defect with no false fail, for about a quarter of the render job's time.
- **Not measured:**
  - **Every threshold is synthetic.** The first real Takes (iPhones over SRT in HEVC, the BRIO at 30 fps)
    should be checked by hand against `qc.json`, and the rule bumped if a threshold is wrong.
  - **A still scene reads as frozen:** with noise ≤4 a still picture through x264 reads 0 difference, the
    same as a repeated frame (`freeze_calib.csv`, every still frame flagged). A playing guitarist is never
    still, and real sensor noise reads higher, but a locked-off camera on an empty corner of the frame
    could fail.
  - Real clock drift and real dropped frames (Moblin, Wi-Fi) are planted, not recorded.
  - Limiter distortion short of clipping, a bad mix choice, and picture content (framing, focus, the
    owner in shot) aren't checked.
  - The upload path is tested with a fake YouTube only; nothing was sent to Google.

## D78 — The live tab: every note marked after each pass, the tab corrected by hand, and free notes on what to fix
- **Question:** the GuitarMood spec "Live Tab and Practice Coach" (Phase 1) asks for marks on the NOTES tab
  after each pass (hit, early, late, wrong, missed), a way to correct the transcribed tab, and plain
  feedback with no AI call. Can those come from what each scored pass already keeps (D71's notes files),
  and what do they show on the owner's real passes?
- **Design:**
  - **Marks** (`pass_marks.py`, pure): each note coach.py expected gets one mark from its timing and pitch
    read: missed (no hit within ±60 ms), wrong (a hit on the wrong pitch class), early or late (past
    ±25 ms, coach.CLEAN's on-time line), else hit. A tab note (notes.py's own transcription of the same
    stem, D61) takes the mark of the scorer's note within 50 ms, else none. The tab shows the newest
    pass on each note, the two before it as fading dots, each mark with a letter as well as an Okabe-Ito
    colour. Each pass's notes file now also keeps what the DI read (`played`), for the wrong-note line.
  - **Bars:** each bar's head carries a bar as long as the share of its notes missed, early or late in the
    last pass, and their counts. Wrong isn't in the share: it's rough (D73). Tapping a bar's number loops
    it in Practice; tapping a bar already in the loop widens it a bar each side.
  - **Free notes** (`pass_marks.feedback`): at most three lines, from the marks alone. The bar with the
    most misses ("Bar 12: you missed three of 8 notes, from beat 2"), the bar whose hits average 25 ms or
    more late or early over 3+ hits ("four notes late, about 40 ms: you drag here"), and the first wrong
    note with what the DI read and what the tab has, labelled rough. Extras are never mentioned (D65).
  - **Corrections** (`notes.py`): `stems/<id>/notes.corrections.json` holds edits keyed by the model note's
    time and pitch (string and fret, technique, delete), added notes, and the bars checked by ear. They win
    over the model and survive a re-transcription: an edit finds its note again at the same pitch within
    20 ms. A pinned note keeps its string and fret, and the Viterbi fingering (D61) places the notes around
    it to fit, rather than overwriting it afterwards. Every edit is a HISTORY entry (kind TAB, D69), so
    Ctrl+Z undoes it. The listen check renders a bar's notes as a plucked string (Karplus-Strong), then
    plays the record's stem over the same bar, both levelled to one peak, at the Practice speed.
- **Method:** the owner's last six passes of In the Name of God's unison, part 1 (Dec 10, 100 %, whole
  Section) re-scored with today's coach.py `--notes` into a scratch copy of the shorts folder (the owner's
  own files untouched), then marked against the song's cached transcription (520 tab notes). Raw per-pass
  numbers in `d78/marks.csv`.
- **Result:**
  - Five of the six passes are usable; one aligned a note off (pitch read 18 %) and is left out, as D71 does.
  - Of 340 expected notes per usable pass: 119–183 hit, 16–34 late, 18–33 early, 28–71 missed, and 82–107
    wrong, which is 27–39 % of hits (D73's third). 462 of the 520 tab notes (89 %) get a mark; the rest sit
    over no note the scorer expected (mostly the second guitar's notes in the stem, D61).
  - On this dense unison riff nearly every bar has something not right in every pass (25–26 of 27 bars), so
    the bar's length, not its presence, is what reads. Leaving wrong out of the share changed which bars
    show any red in 0–1 of 27 bars here; it matters on a sparser part.
  - The last pass's lines: "Bar 1: you missed seven of 14 notes, from beat 2" and "Bar 1, beat 2: it sounded
    like G#, the tab has G (pitch reads are rough)". No bar averaged 25 ms or more late or early in any of
    the five, so no drag line.
  - Renders of GuitarMood (offscreen, 1400x800, the scratch passes): the marks, the bar heads with their red
    bars, LAST PASS and its lines fit the NOTES modal.
  - **Tests:** `test_pass_marks.py` (6) and `test_notes.py` (+6: pinned fingering, corrections that win and
    survive a re-transcription, the synth, the view's marks, an edit-undo round trip through HISTORY, bar
    loops). Full suite 610 passed.
- **Conclusion:** Phase 1's marks and corrections ship on data the passes already keep; the free lines come
  from the marks, with no AI call. The marks are only as true as the scorer. Missed and early/late follow
  coach.py's matching. Wrong stays labelled rough until labelled takes measure the pitch read.
- **Not measured:**
  - Whether the marks agree with what the owner actually played: the spec's Phase 0 (labelled DI takes,
    exercises with known notes) is the gate for that, and it needs the owner to record them.
  - How long correcting a 16-bar solo takes (the spec's gate: under 10 minutes).
  - The listen check's audio wasn't heard (no rig was running). Keyboard editing was checked offscreen
    with real key presses: with a note selected, 1, 2, ↑, T and Del reached the editor and no pedal or
    bank shortcut fired; with none selected, 1 pressed the pedal as before.

## D79 — The guide guitar and HEAR, THEN PLAY: the record's guitar under the Backing, at a level, live
- **Question:** the "Live Tab and Practice Coach" spec asks for a level for the record's own guitar
  instead of Song or Backing only, and for a loop that plays the part once and then leaves it to the
  owner. Can Practice's single mpv do both without restarting the loop, and does the guitar stem line up
  with the Backing it plays under?
- **Design** (`practice.py`): under the Section's Backing, the song's Demucs guitar stem is one more
  input of mpv's `lavfi-complex` (beside the click, D60), at the GUIDE level (0, 25, 50, 100 % of its
  own level in the record), mixed before the time-stretch and the Section's gain. A level change sets
  `lavfi-complex` again over mpv's IPC. HEAR, THEN PLAY starts each loop on a heard pass (guide at full)
  and flips at every wrap the pass watcher sees (D60): heard passes aren't scored, played ones are, at
  the owner's level. The stem is only added when it's wanted (a level above 0, or HEAR, THEN PLAY on),
  so a plain Backing plays exactly as before. GuitarMood's SHORTS panel and the phone remote (D67) both
  have the controls.
- **Method and result:**
  - **A live mix change:** mpv 0.42 playing two sines at 0.8×, `lavfi-complex` set six times over IPC
    while playing. Song time lost against the wall clock per change: −4 to 4 ms in five changes and 42 ms
    in one (`time-pos` read before and 0.4 s after). At the loop's wrap, where HEAR, THEN PLAY makes it,
    the loop's own jump back hides it.
  - **Alignment:** cross-correlating 12 s of In the Name of God (8 kHz) put the Backing on its drum
    stem at 0 ms and the stems 25 ms behind the mp3 (D60's 25.06 ms encoder delay). The Backing and the
    guitar stem share their clock, so the guide needs no shift of its own.
  - **The real files:** mpv played the song's Backing (FLAC), a click and the guitar stem together
    (`[aid2]…[c];[aid3]volume=0.250[g];[aid1][c][g]amix=inputs=3`) into `--ao=null` and took a live change
    to full while time-pos kept moving.
  - **Renders of GuitarMood** (offscreen, 1400x800): the SHORTS panel's coaching row fits GUIDE and
    HEAR, THEN PLAY on a second line.
  - **Tests:** `test_guide.py` (5: the mix graph, mpv taking a live change, the guide only under the
    Backing and changed with no restart, HEAR, THEN PLAY alternating 0.25/1.0 and scoring only played
    passes, the note without a Backing). Full suite 615 passed.
- **Conclusion:** the guide guitar and HEAR, THEN PLAY ship in Practice's own player, with no second
  player and no restart when the level changes.
- **Not measured:** nothing was heard in the headphones (no rig running). Whether a live change clicks
  audibly mid-pass on the rig's JACK output isn't known; a change from the panel mid-pass may, a change at
  the wrap is masked. Drums, bass and vocals levels (the spec's other faders) aren't built: each would be
  one more stem in the same mix.

## D80 — The drops log's nonstop "dropouts": the Omarchy bar's peak meter, and "throttled" was a guess
- **Question:** with the rig live, the drops log showed one dropout event merging every second
  ("4 dropouts on quickshell", count 1 146 in about 20 min), each with the clue "the CPU was hot (91 °C)
  and may have throttled". Were these heard dropouts, real thermal throttling, or the log miscounting?
- **Hypothesis:** health.py counts an ERR rise on *any* pw-top node as a rig dropout, and names heat from
  the temperature alone.
- **Method:** the live rig (quantum 512, Qtractor + the Scarlett 2i2), read passively: `pw-cli info` of
  the node, `pw-top -b` for 16 s and for 90 s, and once a second the package temperature, cpu0's
  `thermal_throttle/package_throttle_count` and its clock (raw: `d80/pwtop-90s.csv`,
  `d80/thermal-90s.csv`).
- **Result:**
  - `quickshell` is the Omarchy bar's "Quickshell Peak Detect": a monitor stream on the Scarlett's Mic1
    (the guitar input), an *async* follower (`=` in pw-top) in the rig's cycle. The driver doesn't wait
    for an async node, so its late cycles are its own. Its ERR rose 779 in 16 s and 1 349 in 90 s
    (about 15 a second). In the same 16 s, Qtractor rose 0 and the Scarlett driver 0–1. The log took the
    largest rise on any node, so every log entry was the bar's meter.
  - The heat clue was `temp ≥ 90 °C`, and this laptop throttles at 100 °C. The kernel counts every real
    throttle: in the 16 s at 82 °C the counter didn't move. In the 90 s it rose by 24 within one second
    (reading 75 °C at 4.1 GHz: a turbo spike on the `performance` profile, faster than a 1 s reading).
  - Qtractor's own dropouts in the 90 s: 3, all in its 2nd second, as the sampling pw-top and the reader
    loop started (graph churn, as in D10), with B/Q peaking at 0.55. They were 7 s away from the throttle
    burst. Qtractor B/Q otherwise sat around 0.34.
- **Fix** (`health.py`, `drops.py`): a dropout is an ERR rise on Qtractor, the driver its cycle runs in,
  or an audio device (`alsa_*`) in that cycle (`rig_nodes`). Any other stream's ERR is ignored, and
  pw-top's `=` rows now parse as (async) followers. Heat is named a cause only when the kernel's throttle
  counter rose in the last 5 s ("the CPU throttled for heat (95 °C)"). Where there is no counter (not
  Intel, a VM), the temperature guess stays. Tests: `test_health.py` (+3), `test_drops.py` (+1).
- **Conclusion:** the nonstop entries were a counting bug, not heard dropouts: the rig played clean
  while the bar's meter lagged. Real throttling happens in short turbo spikes on the `performance`
  power profile (this boot's counter: about 800 events in 5 h). A drop that coincides with one now says
  so, from the kernel's count.
- **Not measured:** whether the throttle spikes ever cause a heard dropout (none lined up here), or how
  `balanced` or a capped turbo changes Qtractor's B/Q and the throttle count. That needs a bench run
  with the owner off the rig.

## D81 — Power profile for the rig: `performance` stays, `balanced` misses the deadline
- **Question:** D80 saw the CPU throttle in turbo spikes on the `performance` profile. Would `balanced`
  (15 W, 62–68 °C in games) give the rig zero dropouts by keeping it cool?
- **Method:** the rig alone (`qtractor_rig.py up`: Qtractor and the helper, no GuitarMood, no input
  played), quantum 512. One `pw-top -b` with a timestamp per row, and once a second the package
  temperature, the sum of the kernel's `thermal_throttle` counters and the mean clock. 15 s settle,
  60 s on `performance`, switch, 15 s settle, 60 s on `balanced`, then back. The throttle column of that
  run was lost (no `bc`), so a second 60 s on `performance` after a 10 s settle reads it (raw:
  `d81/pwtop.csv`, `d81/thermal.csv`).
- **Result:**

  | 60 s | Qtractor dropouts | B/Q mean / max | temp mean / max | mean clock | throttle events |
  |---|---|---|---|---|---|
  | performance | 0 | 0.46 / 0.58 | 86.7 / 97 °C | 3 361 MHz | (not read) |
  | balanced | 370 | 0.72 / 1.28 | 68.2 / 72 °C | 2 210 MHz | (not read) |
  | performance, again | 1 | 0.51 / 0.58 | 83.5 / 90 °C | ~3 300 MHz | 224, in 10 of 59 s |

  The one dropout of the second `performance` run fell 3 s before one throttle burst and 11 s after the
  last, with Qtractor at 0.57: it doesn't line up with a throttle.
- **Conclusion:** keep `performance`. On `balanced` the clock drops to about 2.2 GHz and Qtractor needs
  more than its whole cycle (B/Q above 1), so it drops out constantly. The rig's real margin is clock:
  Qtractor uses about half of each 10.7 ms cycle at about 3.4 GHz, so anything that holds the clock
  near 2.2 GHz breaks it. Short throttle bursts on `performance` happen every few seconds without lining
  up with a dropout.
- **Not measured:** a turbo cap between the two (say 3.0 GHz through `scaling_max_freq`, which needs
  root), a lighter NAM capture, external cooling, and a run with the guitar played (NAM's cost doesn't
  depend on the signal, but GuitarMood's UI adds load). Each would add headroom against the rare
  dropout that remains.

## D82 — The three TONE3000s in parallel: one client each nearly halves the cycle's worst case
- **Question:** D25 found every TONE3000 instance runs one after another in Qtractor's one realtime
  thread, with 11 cores idle. If each instance is its own audio client, PipeWire runs them on separate
  cores in the same cycle. How much of the cycle does that give back?
- **Method:** Carla 2.5.10 driven headless from its Python API (`d82/host.py`). Carla 2.5 has no CLAP,
  so TONE3000 runs as VST3. Its state is the rig's own: `qtractor_rig.tone3000_state` for heavy (Maiden
  Heavy), clean (Maiden Clean) and harmony (Maiden Harmony) (`d82/states.py`), wrapped as JUCE's VST3
  chunk (`VC2!`, `<VST3PluginState><IComponent>`, JUCE base64: `d82/wrap.py`, checked by a round
  trip). The plugin returns a state of the size it was given (the default is 5.5 kB). Quantum 512,
  `performance` profile, no GuitarMood, no Qtractor. The Scarlett input is linked to each instance's
  input, the outputs are left unlinked, and nothing is played. Two runs: 10 s settle, then 60 s (`d82/bench.sh`).
  Carla mode 0 is one client, so the instances run in series like Qtractor. Mode 1 is one client per
  plugin. "Finish" is W/Q + B/Q, when a client is done within the cycle (raw: `d82/pwtop.csv`,
  `d82/thermal.csv`).
- **Result:**

  | 60 s | dropouts | B/Q mean / max (per client) | worst finish | temp mean / max | throttle events |
  |---|---|---|---|---|---|
  | one client (series) | 0 | 0.26 / 0.42 | **0.42** | 78.0 / 84 °C | 350 |
  | one client each (parallel) | 0 | heavy 0.10 / 0.14, clean 0.17 / 0.22, harmony 0.09 / 0.12 | **0.23** | 77.7 / 84 °C | 280 |

- **Conclusion:** in parallel the cycle is done when the slowest instance (the clean one) is done: the
  worst case falls from 0.42 to 0.23 of the cycle, and the mean from 0.26 to about 0.17. That is
  roughly twice the headroom against a clock dip, the failure D81 found on `balanced`. The parallel
  clients' means add up to 0.36, more than the series 0.26, so the total work grows (more cores awake,
  colder caches). The temperature didn't change in 60 s.
- **Not measured:** the rig's other DSP (DAW tails, EQ, gate, the whammy) in either layout. Qtractor
  with only these three instances, so Qtractor's own overhead against Carla's series 0.26 is unknown
  (the full rig reads 0.46–0.51 in D81). A guitar played through it. A longer run for rare dropouts.

## D83 — rigd, a Rust host for the three TONE3000s: 0.20 of the cycle against Qtractor's 0.47
- **Question:** D82 showed the three TONE3000 instances in parallel nearly halve the cycle's worst
  case, but through Carla (VST3) and without the rig's tails, volume or limiter. Can a small native
  host, `rig-host/` (`rigd`), carry the rig's audio path that way, sound the same, and beat Qtractor live?
- **Method:**
  - **rigd** (Rust) loads `~/.clap/TONE3000.clap`, with each instance's state built by
    `qtractor_rig.tone3000_state` (`rig-host/export.py`). Each instance is its own JACK client,
    `rigd-heavy`, `rigd-clean` and `rigd-harmony`, carrying the DAW tails (uniform 512-frame FFT
    convolution).
  - The FCB router's CCs drive the scene select, tuner mute, harmony toggle and tails. A `rigd-bus`
    client after the instances applies the EXP volume and rigsim's −1 dBFS limiter.
  - **Offline:** `rigd render` against rigsim on `di-ref.wav`.
  - **Live:** `d83/ab.sh` runs hosts one after another, on `performance` at quantum 512, with nobody playing.
    Each run first cools the CPU to under 65 °C (3 minutes at most), settles 10 s, then records
    60 s of `pw-top -b` and, every second, the temperature, the kernel's throttle counters and the
    mean clock.
    - Qtractor is the full rig, `qtractor_rig.py up` with the helper.
    - rigd runs `--silent`, its outputs unlinked.
    - Carla is D82's harness, one client per VST3 instance.
  - **Critical path:** the work that must finish within the cycle. For Qtractor it's its W/Q + B/Q.
    For Carla it's its slowest client's. For rigd it's the slowest instance's plus the bus's, because
    the bus waits for the instances. pw-top's WAIT counts from when a node is woken, so the chain is summed.
  - `d83/summ.py` turns the logs into `d83/pwtop.csv` and `d83/thermal.csv`. A run is named
    `set/n-host`; host `q` is Qtractor, `r` rigd, `c` Carla.
- **Result:**
  - **Offline:** heavy and harmony null against rigsim at −126 dB. Clean matches rigsim's RMS and
    three bands to 0.0 dB. Its null is only −49 dB, and two renders from the same binary differ by
    −51 dB too, so something in the clean preset varies run to run.
  - **Qtractor against rigd, alternating**, the first rigd build, which activated TONE3000 with an
    8192-frame maximum block:

    | 60 s (set `ab`) | dropouts | critical path mean / max | temp mean / max | throttle events |
    |---|---|---|---|---|
    | 1 Qtractor | 0 | 0.48 / 0.58 | 82 / 97 °C | 364 |
    | 2 rigd | 0 | 0.40 / 0.46 | 80 / 93 °C | 210 |
    | 3 Qtractor | 0 | 0.47 / 0.53 | 78 / 88 °C | 14 |
    | 4 rigd | 0 | 0.32 / 0.46 | 83 / 92 °C | 280 |
    | 5 rigd (started at 73 °C) | 14 | 0.38 / 0.84 | 86 / 95 °C | 2514 |
    | 6 Qtractor (started at 70 °C) | 1 | 0.46 / 0.56 | 85 / 99 °C | 2558 |

    - Run 5's 14 dropouts all came at 55–56 s. The mean clock fell from about 3.8 GHz to
      1.3–1.6 GHz for four seconds (53–56 s), and all three instances slowed together, heavy and clean
      from 0.25–0.30 to 0.81.
    - The kernel's throttle counters didn't move during that dip, so it was most likely a power
      limit, not a thermal throttle. The drops log (D80) reads only those counters, so it wouldn't
      name this cause.
    - Run 6's one Qtractor dropout, at 54 s, has no clock dip around it. pw-top samples one cycle a
      second, so it can't show the cycle that dropped.
  - **Carla against rigd, alternating** (set `abc`): Carla's critical path was 0.12 and 0.17, and
    rigd's 0.39 and 0.28. Per instance, rigd took about twice Carla's B/Q: clean 0.36 and 0.26 against
    0.11 and 0.16.
  - **What it isn't:**
    - **The input:** Carla's script links the Scarlett's input 1, the rig input 2. rigd on input 1
      read the same as on input 2 (sets `in1`, `in2`: clean 0.36 and 0.29).
    - **TONE3000's `multiCore` worker pool:** off, in a sandboxed copy of its preferences, rigd got
      worse (set `multicore-off`).
      - The critical path was 0.61 mean, and there were 78 dropouts.
      - Two cells read `+++`, B/Q over 1.
      - Each instance thread ran at about 60 % CPU.
      - The sound is the same: a harmony render with `multiCore` off nulls at −182 dB.
      - So the pool stays on.
    - **The tails:** set `tails-off` read heavier than `tails-on` (0.48 against 0.33), but it ran
      straight after it, at 84 °C mean against 75 °C. The tails' cost is lost in the heat.
  - **It is the maximum block:** rigd activated TONE3000 with `max_frames_count` 8192, while Carla
    passes the real 512. With the client's buffer size instead (sets `max8192-n` against `maxq-n`,
    alternating, both pairs alike):

    | 60 s | critical path mean / max | heavy | clean | harmony |
    |---|---|---|---|---|
    | activated at 8192 | 0.36–0.37 / 0.42–0.43 | 0.22 | 0.33–0.35 | 0.14–0.18 |
    | activated at 512 | **0.20 / 0.22** | 0.15 | 0.18 | 0.08–0.10 |

    The heavy, clean and harmony columns are the B/Q means. Renders at 8192 and at 512 null at
    −128 dB (heavy) and −182 dB (harmony). Clean differs at −52 dB, inside its own run-to-run spread.
- **Conclusion:**
  - rigd now carries the three TONE3000s, their tails, the volume pedal and the limiter in 0.20 of the
    cycle (max 0.22), where Qtractor's full rig takes 0.46–0.48 (max 0.53–0.58). That's about 2.4× the
    headroom, at Carla's per-instance cost.
  - **TONE3000 sizes its work by the host's maximum block,** so a host must activate it with the real
    cycle. Carla does that, and Qtractor's activation is unknown.
  - The dropouts that remain on this laptop come from the clock, not from any host. A dip to 1.3 GHz
    took every instance past 0.8. At 0.20 rigd has room for a dip about twice as deep as at 0.40, but
    a long enough collapse would still drop.
- **Not measured:**
  - rigd's 0.20 against Qtractor in alternating runs: the 512 build ran only against the 8192 build,
    whose Qtractor comparison was set `ab`.
  - The rig's other DSP in rigd: the heavy track's gate, guitar-match EQ, whammy, wah, vibe, octaver,
    chorus and solo echo; the clean chorus; the harmony pitch stages; the bus compressor.
  - A guitar played through it, so NAM working on signal. Every run here is the input's noise floor.
  - Whether Qtractor gives TONE3000 an oversized maximum block, which would be an easy win for the
    current rig.
  - What caused run 5's clock collapse (PL1/PL2 power limits, read through RAPL), and whether a turbo
    cap stops it.
  - Recording, MMC, GuitarMood with rigd, and a longer run for rare dropouts.

## D84 — rigd runs the whole chain: the session's LV2 plugins, sounding like Qtractor, on a third less of the cycle than Qtractor
- **Questions:**
  1. Does Qtractor give TONE3000 an oversized maximum block, as rigd did in D83?
  2. What pulled the clock to 1.3 GHz in D83's run 5?
  3. Can rigd run the rest of the chain (gate, guitar match, whammy, wah, vibe, octaver, choruses,
     solo echo, the harmony's pitch stages, the bus), sound like the rig, and stay ahead of Qtractor?
- **Method:**
  - **1, the block size:**
    - Qtractor's source (`qtractorAudioEngine.cpp`, `qtractorClapPlugin.cpp`, git `c34136b`) activates a
      CLAP plugin with the buffer as the minimum and `bufferSizeEx` as the maximum: max(1024, 2 × buffer).
      At quantum 512 that maximum is 1024.
    - rigd with `RIGD_MAX_FRAMES=1024` against 512, two alternating pairs (`d83/ab.sh`, 60 s each).
      Raw: `d84/block-pwtop.csv`, `d84/block-thermal.csv`.
  - **2, the clock:** `d84/clocklog.sh` reads, four times a second, everything a user can read about
    why the CPU is slow:
    - the busiest core's clock and the mean clock;
    - the package temperature;
    - the kernel's thermal throttle counts and throttled milliseconds;
    - the battery's power and status (does the adapter run short on AC?);
    - the MMIO RAPL long- and short-term limits (the embedded controller can move them);
    - the fan.

    `d84/sustain.sh` ran the rig (`qtractor_rig.py up`) for 5 minutes with it, plus `pw-top`
    (raw: `d84/sustain-clock.csv`, `d84/sustain-pwtop.csv`). The RAPL energy counters and the MSR's perf-limit reasons need root.
  - **3, the chain:**
    - **Config:** `rig-host/export.py` reads `qtractor_rig.session_xml` and splits it into stages:
      - the Heavy track's plugins before its Tuner Mute insert become `rigd-front`, run once for every
        instance, as the session's inserts send them;
      - each track's plugins between its last insert and TONE3000, and after its tails, run in that
        instance's client;
      - the Rig bus's chain runs in `rigd-bus`.
    - **Hosting:** `rig-host/src/lv2.rs` runs each through lilv (livi 0.9) with the session's port
      values and MIDI bindings, following Qtractor's `qtractorMidiControlObserver::setMidiValue` and
      `qtractorSubject::safeValue`:
      - linear or cubic-log over the lilv range;
      - latch or toggle (Activate is index 1001, matched by name);
      - hook or soft takeover;
      - integer truncation;
      - 14-bit CC pairs as `qtractorMidiRpn` assembles them;
      - pitch bend;
      - a mono plugin runs as two instances on the stereo track, as Qtractor does;
      - a plugin switched back on is re-activated, which clears its buffers.
    - **Parity** (`d84/parity.py`):
      - The owner's DI goes through live Qtractor (`up(helper=False)`, speakers and guitar unlinked),
        played by one `pw-play` node and recorded from `Qtractor:Rig/out_*` by one `pw-record` node.
      - It is compared with rigd's offline render of the same DI under the same switches.
      - Scenes:
        - heavy and clean;
        - "-dry" variants with the whammy and the clean chorus off, the two effects whose output depends
          on when they started.
      - A control: rigd live (`rigd run`, recorded the same way) against its own render.
      - The session's own recorder isn't used: it stopped its take at about 9 s here.
      - Raw: `d84/parity.csv`.
    - **Performance:** `d83/ab.sh`, Qtractor (the full rig) and rigd (the full chain, `--silent`)
      alternating, six 60 s runs. rigd's critical path is `rigd-front` + the slowest instance +
      `rigd-bus`. Raw: `d84/pwtop.csv`, `d84/thermal.csv`.
- **Result:**
  - **1, the block size:** 1024 costs the same as 512. Critical path 0.21 and 0.27 at 1024, against
    0.29 and 0.28 at 512. Clean B/Q 0.19–0.25 against 0.27. Qtractor's maximum isn't what makes it slow.
    These runs also show rigd's run-to-run spread, about 0.20–0.29 for the TONE3000-only build, wider
    than D83's two 0.20s.
  - **2, the clock:** no collapse in 5 minutes.

    | | Result |
    |---|---|
    | Qtractor dropouts | 0 |
    | Qtractor B/Q (mean / max) | 0.46 / 0.59 |
    | Busiest core below 2.5 GHz | never |
    | Temperature max | 87 °C |
    | Throttle events | 0 |
    | RAPL limits | steady at 42 / 55 W |
    | Battery on AC | never discharged |

    D83's collapse came in a run that started at 73 °C after back-to-back runs; this one started cooler.
  - **3, the sound:** against rigd's render (RMS in dB; bands < 250 Hz, 250 Hz–2.5 kHz, > 2.5 kHz):

    | take | RMS diff | worst band diff | correlation |
    |---|---|---|---|
    | rigd live, heavy (control) | 0.01 | 0.06 | 0.93 |
    | Qtractor heavy | 0.08 | 0.23 | 0.92 |
    | Qtractor heavy-dry | 0.08 | 0.22 | 0.93 |
    | Qtractor clean | 0.04 | 0.17 | 0.47 |
    | Qtractor clean-dry | 0.14 | 0.31 | 0.78 |

    - Nothing nulls deeper than −8.7 dB, the control included.
    - Aligned to 1/16 sample, the residual is −24 dB below 250 Hz but as loud as the signal above 1 kHz.
    - The best lag wanders by about 5 samples across a take (16606–16612 for Qtractor, 16090–16105 for
      rigd live): the `pw-play`/`pw-record` streams resample adaptively.
    - With the chorus on, clean's correlation falls to 0.47 (its LFO starts at a different phase).
  - **3, the performance:** six alternating runs, no dropouts in any.

    | run | host | critical path mean / max | temp mean / max | throttle count rise |
    |---|---|---|---|---|
    | 1 | Qtractor | 0.48 / 0.51 | 67 / 74 °C | 0 |
    | 2 | rigd | 0.30 / 0.33 | 69 / 73 °C | 0 |
    | 3 | Qtractor | 0.46 / 0.50 | 70 / 79 °C | 0 |
    | 4 | rigd | 0.32 / 0.33 | 70 / 78 °C | 0 |
    | 5 | rigd | 0.30 / 0.35 | 83 / 100 °C | 16586 |
    | 6 | Qtractor | 0.46 / 0.51 | 76 / 83 °C | 14 |

    - rigd's stages (B/Q mean / max):
      - front 0.01 / 0.04 and bus 0.01 / 0.01;
      - heavy 0.13–0.16 / 0.24, clean 0.27 / 0.33 and harmony 0.09–0.13 / 0.16.

      The clean instance is still the critical path, and the LV2 chain adds about 0.03–0.10 to D83's
      TONE3000-only figure.
    - Run 5 is a stress test nobody planned. Some load outside the rig held every core near 3.9 GHz. The package
      reached 100 °C, and the kernel's throttle count rose by 16586. The mean clock dipped to 1.8 GHz for
      a second. rigd held a 0.35 worst cycle and dropped nothing.
- **Conclusion:**
  - Qtractor's 1024 maximum isn't an easy win.
  - The clock collapse didn't come back in 5 calm minutes, nor in performance run 5's
    100 °C burst, so its cause is still open. The logger is
    ready for a hot run.
  - rigd now runs the whole audio path from the session itself, and sounds like the rig within what
    this capture resolves. Against Qtractor it lands at the same distance as against its own render.
  - It does so on 0.30–0.32 of the cycle (worst 0.35) against Qtractor's 0.46–0.48 (worst 0.51).
    That leaves about 0.65 of the cycle as headroom against Qtractor's 0.5, and it held through a 100 °C
    throttling burst.
  - Next: record and MMC in rigd, then GuitarMood driving it, so rigd can replace Qtractor on stage.
- **Not measured:**
  - **Parity:**
    - a sample-exact null: that needs a capture that doesn't resample, such as a JACK file player
      and recorder;
    - harmony, which plays mixed with heavy behind a non-linear limiter;
    - the switches' behaviour live (rigd's live MIDI from the FCB router; only `render`'s messages and
      unit tests cover it);
    - the LSP plugins' saved UI state (`configs`), which rigd doesn't restore.
  - **Performance:** a played guitar, every effect switched on, and a run long or hot enough to catch
    a clock collapse.

## D85 — rigd as the rig: GuitarMood, the FCB and takes work with it, chosen by one switch
- **Question:** can rigd stand in for Qtractor everywhere the rig talks to its host? That means
  starting and stopping it, the FCB router, GuitarMood's switches, joining a running rig, MMC takes
  for practice.py and render.py, the health strip, and the job queue that pauses while the rig plays.
- **Hypothesis:** the rig reaches Qtractor through a few names: an ALSA sequencer client, MMC on that
  port, a recorder writing three named WAVs, a saved session to read its switches from, and audio port
  names. If rigd offers the same names, everything above works unchanged except where the names are written.
- **Method:**
  - **rigd's side:**
    - **MIDI (`src/midi.rs`):** an ALSA sequencer client, `rigd`, with a port `FCB`. A lock-free
      broadcast takes its messages to every audio client. `rigd-front` runs first in each cycle and
      marks the cycle's messages, so a switch lands in the same cycle on every client.
    - **Takes (`src/recorder.rs`):** MMC record, play, stop and record exit. The bus hands its five
      channels (Rig Print L/R, DI, Record Print L/R) to a lock-free ring, and a writer thread writes them
      as `rig-Rig_Print-N.wav`, `rig-DI-N.wav` and `rig-Record_Print-N.wav`.
    - **State (`state.json`):** which plugins and inserts are on, and the recorder's state.
  - **The repo's side:**
    - `rig_host.py` holds the host and its names. The choice is `RIG_HOST`, else
      `~/Music/fcb-rig/host` (`qtractor_rig.py host rigd`), else Qtractor.
    - `qtractor_rig.py` up/down/mmc/pid/port, the FCB router's destination, practice.py's Record Print
      links, and GuitarMood's engine, health strip, silence watch and FCB setup read the names from it.
    - The engine's join reads `state.json`. Its retune check reads the session rigd started from.
    - `studio.rig_live` pauses jobs for either host. Its load figure for rigd is the critical path:
      front + the slowest instance + bus.
  - **The bench:** `experiments/d85/e2e.py`, with `RIG_HOST=rigd` and nobody playing. Raw:
    `d85/e2e.csv` and `d85/pwtop.txt`.
    1. `qtractor_rig.up(helper=False)`; the guitar and speakers are then unlinked.
    2. A take by MMC: the DI into `rigd-front:in` and `rigd-bus:di`, and a −20 dBFS sine into the Record
       Print. Both live and in the render, the whammy is off: its splices depend on when it started (D84).
    3. Every Activate binding and insert, switched with `aseqsend`.
    4. The FCB router (`fcb_router.Router`, its default destination) fed one pedal address from a stand-in port.
    5. `down`.
    6. GuitarMood's engine without a window: a fresh start, a switch from the board, a stop, then a join
       of a running rigd and a stop.
- **Result:** all 51 checks pass.

  | | Result |
  |---|---|
  | Up, through `qtractor_rig.py` (build, export, cargo, unit) | 3.0 s |
  | Switches (11 plugins and inserts, both ways) | state.json follows each |
  | Take: files, frames lost | three of one length, 0 |
  | Take: rigd dropouts, critical path max | 0, 0.34 |
  | DI file against the DI played | null −218 dB (bit for bit) |
  | Rig Print against `rigd render` of the same DI: lag | 36064 samples, as the DI's |
  | Rig Print against the render: RMS | +0.05 dB |
  | Rig Print against the render: null, left channel | −50 dB |
  | Record Print | the sine at −23.0 dB RMS |
  | FCB router → rigd | bank 0 SW6 switched the wah |
  | GuitarMood engine | starts, switches, joins (adopts the wah), stops |

  - **Right channel:** heavy's TONE3000 sets its right channel differently on every run. Two offline
    renders of the same DI null at −129 dB on the left and only −4 dB on the right. The same holds for
    TONE3000 alone, with no LV2 plugins and no tails (−4.3 dB), so it's the plugin or its preset, not
    rigd, and Qtractor plays the same plugin.
  - **Left channel:** the take's left nulls to −126 dB for most seconds, but to about −40 dB in a few.
    Those seconds pull the whole-take figure down to −50 dB. The likely cause is state the live rig
    carries into the take that the render starts without, such as tails ringing from the guitar input
    linked before the bench unlinked it. This is a guess, not measured.
- **Conclusion:**
  - rigd can be the rig. Every path the rig uses to reach Qtractor reaches rigd, and its takes are what
    the render says they should be, sample-aligned with the DI.
  - It's opt-in (`uv run qtractor_rig.py host rigd`). Qtractor stays the default until the owner has
    played a session on rigd.
- **Not measured:**
  - a played guitar and a real FCB;
  - a Shorts-bank Take with the practice player and the cameras;
  - the SW10 tuner and a retune on rigd (both go through the paths checked here);
  - a long session.

## D86 — A long session on each host: rigd plays the pedal's presets clean; Qtractor drops thousands
- **Question:** does rigd hold up over a session's worth of pedal presses, preset loads and takes,
  and how does Qtractor do under the same load?
- **Found on the way:** a Program Change did nothing in rigd. A render with PC 5 nulled at −129 dB
  against one without, and the soak's first run logged no "Loaded preset:" line.
  - The cause: TONE3000 is a JUCE plugin. On Linux, its message loop runs on the host's
    `clap.timer-support` and `clap.posix-fd-support`, and a preset load goes through that loop.
    rigd offered neither; Qtractor offers both.
  - The fix: rigd now offers both, and its main loop runs the plugin's due timers and ready file
    descriptors. With it, PC 5 changes the render from its first second, and the log names the preset.
  - D84 and D85 only played the start-up preset, so neither could catch this.
- **Method:** `experiments/d86/soak.py`, 10 minutes per host, one after the other, nobody playing,
  starting below 66 °C.
  - **Input:** the owner's DI on a loop into the host's guitar inputs; speakers unlinked.
  - **Pedal:** a press every 2 s through the real `fcb_router.Router` (its default destination), from a
    stand-in FCB port. The presses are every address of rig.py's layout except the Shorts bank, in a
    seeded order, so both hosts get the same 297 presses: 158 Program Changes and 2,524 CCs.
  - **Takes:** an MMC take (30 s) every 3 minutes.
  - **Measured:**
    - `pw-top -b`: the biggest ERR rise of one host node, and the load per table (Qtractor's node,
      or rigd's front + slowest instance + bus);
    - resident memory every 10 s;
    - TONE3000's "Loaded preset:" lines (only those are read).
  - Raw: `d86/{rigd,qtractor}.json` (summaries), `.csv` (load and ERR per table) and `-rss.csv`.
- **Result:**

  | 10 min, the same presses | rigd | Qtractor |
  |---|---|---|
  | Dropouts | **0** | **2,898** |
  | Load: mean / p99 / max | 0.20 / 0.39 / 0.43 | 0.46 / 1.32 / 1.50 |
  | Presets loaded (of 158 PCs) | 158 | 158 |
  | Takes, asked for 30 s | 30.1, 30.1, 30.1 s | 15.1, 22.4, 21.9 s |
  | Memory: first / peak / last | 307 / 360 / 332 MB | 340 / 430 / 417 MB |

  - **Qtractor's dropouts and short takes:** its p99 above 1.0 means whole cycles missed. The likely
    cause, not measured here: whatever a preset load costs the audio thread lands in Qtractor's one
    thread, where the three instances already run in series (D25). Its takes stop early, as its
    recorder did in D84.
  - **rigd:** its worst cycle stays under half the cycle, with the same presses, because each instance
    runs on its own client (D82). Which press made the 0.43 isn't measured.
- **Conclusion:**
  - With Program Changes working, rigd plays a long, busy session clean. Qtractor, under the same
    presses, drops out every few cycles and cuts its takes short.
  - The press rate here is far above a player's, so these are stress figures, not a gig's.
- **Not measured:** a played guitar; a session longer than 10 minutes.

## D87 — Cutover: rigd is the rig's host, Qtractor the fallback
- **Question:** with D83–D86 behind it, can rigd be the default host?
- **Method:**
  - **The default:** `rig_host.DEFAULT` is now rigd, and `qtractor_rig.py host qtractor` brings
    Qtractor back. `up` refuses while the other host is running, since both would take the guitar
    and play at once.
  - **Setup:** `bootstrap.sh` builds the session, then rigd with cargo (it needs `rustup` and `lilv`).
    Qtractor becomes optional.
  - **Checks:**
    - GuitarMood's tests now run on rigd, the default. Their node names are rigd's, and the engine
      reads the session rigd started from (`engine.running_session`).
    - D85's end-to-end bench, rerun with D86's fix. Raw: `d87/e2e.csv`.
- **Result:**
  - The tests pass: 625 in GuitarMood and 13 in Rust.
  - The bench passes all 51 checks:
    - up in 3.0 s;
    - every switch reaches rigd;
    - the take has no dropouts and a worst cycle of 0.38;
    - its DI is bit for bit the DI played, and its Rig Print sits at the DI's lag against the render,
      within 0.05 dB;
    - the FCB router and GuitarMood's engine both drive rigd.
- **Conclusion:** rigd is the rig. Qtractor stays installed as the fallback, one command away.
- **Not measured:**
  - a played guitar and a real FCB on rigd;
  - a Shorts-bank Take with the practice player and the cameras (`practice.QtractorTransport`'s
    MMC and Record Print links are checked in D85, the player and cameras are not).

## D88 — rigd read integer port ranges as 0..1: the Whammy sat a quarter tone sharp

**Question.** With the Boden plugged in, the owner said the rig sounded off in every tuning,
even after retuning the strings to B and picking B in GuitarMood. Is the rig shifting the pitch?

**Hypothesis.** TONE3000's pitch shifter was off in all 97 presets, so the shift, if any, comes
from somewhere before the amps: the front stage (Guitar Gate, Guitar Match, Whammy).

**Method.**
- Live, without touching the rig: 20 s of the Scarlett input, `rigd-front`'s output and the rig
  output, recorded side by side with three `pw-record` nodes linked by hand (removed after). The
  pitch of each 512-sample hop came from GuitarMood's tuner estimator, front against input
  (`d88/pitchcmp.py`).
- Offline, `rigd render` of `di-ref.wav` through the live config, clean instance: the Whammy on
  and off with no MIDI; the Pitch port set to fixed values; the router's rest messages
  (pitch bend centre `E0 00 40`, CC 118 127, CC 115 127); a half-way pitch bend (4096).
- Every MIDI-bound port's range as rigd reads it (`rigd render … -v` now prints them), with the
  old reading built from the same commit, and diffed.

**Result** (`d88/pitch.csv`, `d88/ranges.csv`).
- Live, the front raised the input by **+50.0 cents** (p10 +49.8, p90 +50.5, 609 hops): a steady
  quarter tone sharp.
- The splice shifter is clean and linear: on and off match to 0.0 cents with no MIDI; Pitch
  ±0.003 st gives ±0.2 cents, 0.25 st gives +25.6, 1.0 st gives +100.3.
- The router's rest messages gave **+50.8 cents** offline: reproduced.
- The cause: lilv 0.3's `Node::as_float` returns None for an integer literal, so a port whose
  range is written `lv2:minimum -24; lv2:maximum 24` fell back to 0..1. The centre pitch bend
  (8192 of 16383) then set the Pitch port to 0.5 st instead of 0. Qtractor reads either kind of
  literal, which is why the Qtractor rig never did this.
- The same fallback hit the harmony: x42 fat1's Scale port (0..24) read as 0..1 on all three
  harmony stages, so the song's scale CC could only pick scale 0 or 1 and the harmony played in
  the wrong key. The Wah's 0..1 range reads the same either way. Every other bound port has
  decimal literals and was right.
- Fixed (an integer bound reads as its number): rest is **+0.1 cents**, and a half-way pitch
  bend dives **−11.9 st** (−12 expected). The Rust test `an_integer_range_is_read_as_its_numbers`
  loads the splice shifter and checks both.

**Conclusion.** The rig was a quarter tone sharp whenever the Whammy stage was on (a guitar
whose EXP A is a whammy, like the Boden) on rigd, so since rigd became the host (D87). The D85 end-to-end ran with
the whammy off and never sent a harmony scale CC, so it couldn't see this. It also made the
TUNING retune look stuck on: every button sounded a quarter tone off, B included. The retune
itself works on rigd: the clean instance started from a state with the shifter at +1 st (as a
retune's rebuild makes it) renders **+100.1 cents** against the same state at 0 (p10 +91.1,
p90 +107.7). PR #102 had turned the buttons into a "guitar is tuned to" setting on a misreading
of the complaint; it is reverted, and the buttons shift the rig again (B = off).
- Then, live after the fix, with the C button pressed: the front matched the input (−0.1 cents)
  and the output sat **+102.2 cents** above it (p10 +97.4, p90 +113.3): the button did exactly
  what it was built to. But the owner meant C standard *for a six-string*, 4 semitones below the
  seven-string's top six strings (E standard), where the button moved the low B up to C (+1).
  The note names were the trouble, so the buttons are now **TUNING − n st +**: a semitone per
  press, −12..+12 from whatever the guitar is in, 0 = off, presses added up and applied once they
  settle (four quick presses sent one −4 to the rig, offscreen). The shifter at −4 renders
  **−401.7 cents** (p10 −416.4, p90 −385.2) offline.

**Not measured.** The harmony's key after the fix, played (only the range it reads now);
a played session on the fixed rigd; a retune pressed in GuitarMood on the live rig (the restart
and preset rewrite run on the owner's files, so only the offline half was measured).

## D89 — rigd retunes live: TONE3000's pitch shifter set as parameters, no restart

**Question.** A TUNING press took 5–7 s, because it restarted the rig (D33: no Program Change
moves TONE3000's global pitch shifter, so under Qtractor only a fresh start set it). rigd hosts
TONE3000 itself: can it set the shifter while running?

**Hypothesis.** TONE3000 exposes the shifter as CLAP parameters, and a parameter-value event
moves it within a cycle, as host automation does.

**Method.**
- `rigd params CONFIG INSTANCE` (new) lists the plugin's CLAP parameters: `d89/t3k_pitch_params.tsv`.
- The restart path is a stop, a full rig start (TONE3000 loading three instances), the router
  and the scene pressed again: 5–7 s a press, plus GuitarMood's 0.9 s press window.
- rigd: a retune SysEx `F0 7D 01 <st + 64> F7` (7D = non-commercial) goes on the MIDI broadcast
  as `[F4, st + 64]`, and every instance turns it into `pitchSemitones` = (st + 24) / 48 and
  `pitchEnabled` = st ≠ 0, at frame 0 of the same cycle. The state file reports `pitch`.
- Offline renders of the clean instance (`d89/offline.csv`): the retune sent with no restart,
  against the same state started at that pitch; then a Program Change after the retune.
- Live: rigd from this branch, `--silent`, on a scratch copy of the config with no guitar input,
  `di-ref.wav` played into `rigd-front:in`. One two-channel recorder took `rigd-front:out_l`
  (unshifted) and `rigd-bus:out_l` on the same clock. The retune went out with `aseqsend` at
  +5.0 s (to 0) and +10.05 s (to +2), from a start at −4; the state file was polled for the value.

**Result.**
- TONE3000 has `pitchEnabled` and `pitchSemitones`, normalised 0..1 over −24..+24 st (the
  owner's −4 start read 0.4167).
- Offline, a live retune matches a start at that pitch: −401.7 cents both ways; back to 0 is
  +0.0. A Program Change after it loads the preset (`Loaded preset: I&W Clean`) and the shift
  holds (−401.5).
- Live (`d89/live_retune.csv`): −394 / −383 cents, then +6.8 / −1.7 after the switch to 0, then
  +201 / +199 / +197 after the switch to +2: each switch in the 2-second window holding its send.
  The state file confirmed each in **33 and 55 ms** (it is rewritten about every 100 ms).
- Writing tone.csv and the presets for the next start takes 0.07–0.08 s (39 presets carry a
  pitch). GuitarMood sends the retune first and writes them after.

**Conclusion.** On rigd a TUNING press is live: no restart, no lost scene, no DAW toggles
reset. GuitarMood waits 200 ms for more presses instead of 900, then the sound moves within a
cycle or two. A rigd whose state file has no `pitch` (older than this) and Qtractor still
restart, as before.

**Not measured.** A press on the owner's live rig with the guitar (the bench used the DI);
the shifter's glide when the value jumps mid-note (TONE3000's own behaviour).

## D90 — Delays played 50/50: every delay to Back in Black's level, and live MIX knobs

**Question.** The owner: "Why are all the effects super wet… should be a bit blended instead of
what feels 100% wet delays", and "expose these settings on each pedal for live debugging". How
loud does each delay really play against the dry, and can a mix move while the rig runs?

**Hypothesis.** A delay block's `mix` isn't its wet:dry. `analog_echo` peak-normalises low-passed
repeats (two one-pole BBD stages at 2.8–7 kHz), so in the guitar's range the wet runs several dB over
unity, and TONE3000's unit-energy normalisation only ever turns an IR down (`min(1, …)`). Nobody
measured the footswitched solo delays; the always-on clean delays were voiced against the D30 reverb
bench and should be fine.

**Method.**
- `experiments/echo_ratio.py` (new): every delay block (an `echo` with a delay, not the D41 level
  lift) renders through rigsim's engine (the real TONE3000, then the DAW tails) over `di-ref.wav`
  plus 3 s of silence, no limiter and no spread/align wobble, with that delay on and off.
  **Repeats** = 10 log10 E(on − (1 − m)·off) / E((1 − m)·off): the repeats against the dry that
  plays beside them. Everything after the block is linear, so it scales exactly with m / (1 − m).
  `on_off` (verb_ratio.py's measure) is kept for comparison. `d90/echo-ratio-before.csv`, `-after.csv`.
- Target: Back in Black's delay (the owner's house reverb reference since D30), −9.19 dB. Each
  delay over target + 0.5 dB got `mix = tone3000.scale_mix(m, target − repeats)` in its tone.csv
  cell. The Maiden and album banks' `echo2` (the DELAY pedal) had no column, so tone.csv gained
  `echo2_mix`.
- Live mix: TONE3000's MIDI map and its CLAP parameters (`rigd params`) reach a block's power, never
  its mix. `d90/pc_reload.py`: `rigd render` of the heavy instance with Maiden Heavy's live preset
  patched (echo2 on, mix 0.9), with and without its own Program Change (C0:00). Then put back byte
  for byte. `d90/tail_mix.py`: the new rigd tail-mix CC (CC 64 + n on the tail channel) on Maiden
  Heavy's moved room (tail 0, built at mix 0.1), measured as the energy 0.1–2 s after the DI ends,
  where the output is the kernel's wet alone (the wobble makes nulls useless: −9 dB floor, D83).

**Result.**
- Before: 29 of 38 delays played over target. Purple Rain's repeats were **+2.9 dB over the dry**
  (mix 0.35), Radiohead's +1.3 (0.30), Sweet Child's −0.2 (0.33), every Satan / Djent / Stormblade
  solo delay −1.4 to −3.1 (0.25), Comfortably Numb −1.6 (0.28). A "25 %" mix played like ~60 %
  (+7.7 dB over a unit-gain wet). The always-on clean delays sat at −9.8 to −12.4, as expected.
- After: every rescaled delay at −9.19 ± 0.45 dB (`-after.csv`; the spread is the renders' own). The mixes went down, for example
  Purple Rain 0.35 → 0.118, Comfortably Numb 0.28 → 0.14, the heavy solo delays 0.25 → 0.12–0.14,
  Maiden's Evil That Men Do 0.25 → 0.164 (its 480L plate, summed in the same block, scaled with it).
- The four rescaled delays that are on at load kept their level (`rigsim.py --exact --before HEAD`:
  Who's Crying Now, Eruption, I&W Clean, ToT Clean all 0.0 LU), a little clearer: less of the dark
  repeats under 250 Hz (Eruption −0.8 dB), the centroid up 10–135 Hz.
- A Program Change to the preset already loaded re-reads its file: the patched render differs by
  +4.8 dB of difference energy, where the unpatched floor is −10.2 dB (`d90/pc-reload.csv`).
- The tail-mix CC: double the mix played the tail +5.89 dB (ideal +5.88), the CC at the built mix
  +0.21 (ideal +0.20, its 1/127 step), and 0 the same as the tail switched off (`d90/tail-mix.csv`).

**Conclusion.**
- Delays: every one now sits at or under Back in Black's repeats (rigs/README.md "Delay level"),
  and new presets get checked with `echo_ratio.py` (the Vibe builder's step 5 says so). Reverbs keep
  their D30 house level, and the DAW chorus (CE-2-style 50/50) and Vibe (a phaser whose processed
  path carries its own dry) are as designed.
- GuitarMood's pedalboard: the Delay's and Room's MIX knobs turn (drag, scroll, Shift = fine,
  `guitarmood/mixes.py`). Once a turn settles (350 ms), the knob writes the preset's tone.csv cell
  (solved through `verb_db` where that rescales the block), patches only that block's mix in the
  live preset and sends the preset's own Program Change. After TONE3000 logs "Loaded preset:", it
  presses again the TONE3000 switches flipped since the load. A reverb the build moved to the DAW
  (D25) takes rigd's tail-mix CC instead, with no reload; under Qtractor it waits for the next
  start. Clicking the rest of the pedal still stomps it.

**Not measured.** The knob on the owner's live rig with the guitar: how long the reload's load
mute is heard with each preset's models (the renders load from a cold start), and the owner's ear
on −9.2 dB for the lead delays. The MIX knob is there to move a song off the house level by taste.

## D91 — A High Cut on every pedalboard, and one set of knobs for the owner and Vibe

**Question.** The owner: "I think everything needs some low pass filter btw. Like every pedal board
needs one", and "the knobs are just extras… good for the vibe feature to use the same knobs so a
human or an agent basically do the same things". Where should a rig-wide low-pass sit so it takes
the fizz off without dulling any preset, and how do the owner and an agent turn the same knob?

**Hypothesis.** The harsh part of a high-gain capture through a cab IR is 8–12 kHz, an octave
above the guitar's presence (2–5 kHz). A steep low-pass between them cuts the first and leaves the
second; a gentle one can't do both. Cleans and the acoustic keep more top, which is their sound.

**Method.**
- `rigsim.py --exact --wav` renders of all 39 presets (before the High Cut existed), 4–14.5 s of
  `di-ref.wav`. `d91/hicut_bench.py`: each preset's 2–5k / 5–8k / 8–12k / 12–20k energy against its
  100 Hz–8 kHz (`d91/bands.csv`), then a digital Butterworth grid, 12 and 24 dB/oct at 6–12 kHz:
  presence (2–5 kHz) lost by the median and worst preset, 8–12 kHz cut on the five fizziest
  (`d91/grid.csv`); and each preset at its chosen cutoff: BS.1770 loudness and band changes
  (`d91/loudness.csv`).
- The stage: LSP Filter Stereo (IIR, no latency), low-pass, Butterworth (BWC), slope ×2, last on
  each TONE3000 track (heavy, clean, harmony), after the DAW tails. `d91/response.py`: `rigd render`
  of the heavy instance from a config exported with this branch, the stage opened (its CC = 127)
  against its CC at 37 (7 kHz) and 53 (10 kHz), next to 2nd- and 4th-order digital Butterworths
  (`d91/response.csv`).
- `rigsim.py "*" --exact --before HEAD` with the stage modelled (rigsim's `high_cut`: the
  bilinear 4th-order Butterworth applied as its exact response; it matches scipy's `sosfilt` to
  −285 dB): `d91/rigsim-before-after.txt` (the table), `d91/rigsim-after.csv`.

**Result.**
- Fizz spans 53 dB: 8–12 kHz sits at −21 dB of the body on Satan 50 Modern, −30 to −35 on Satan
  50 Low Tuned, the Van Halens and Eruption, and under −60 on the cleans.
- Grid: 24 dB/oct at 7 kHz takes **10.3 dB** off the fizziest five's 8–12 kHz for **0.02 dB**
  (worst 0.03) of any preset's presence. 12 dB/oct at 7 kHz: 6.4 dB for 0.17 (worst 0.26). 24 at
  6 kHz: 15.9 dB for 0.06 (worst 0.12). 24 at 10 kHz: 1.7 dB, no presence change.
- Chosen: 24 dB/oct, house 7 kHz, `@clean` 10 kHz, `@acoustic` 16 kHz (28 / 10 / 1 presets).
  Loudness moves 0.16 LU at most (Satan 50 Modern), 0.05 or less on every other preset: no
  re-level. Satan 50 Modern's 8–12 kHz −9.9 dB, 12–20 kHz −28 dB.
- The real stage: −3.2 dB at fc and −33.5 dB at 2·fc for 7 kHz (4th order: −3.0 / −33.8; 2nd:
  −17.0), −3.3 / −55.5 for 10 kHz (−3.0 / −55.3). 2–5 kHz within ±0.16 dB, the renders' own wobble.
  So LSP's slope ×2 with BWC is 24 dB/oct with −3 dB at the cutoff.
- rigsim, the whole rig before → after: loudness unchanged (0.0 LU) on 38 presets, −0.2 on Satan
  50 Modern; 2–5 kHz within ±0.1 dB everywhere. The centroid drops where the fizz was: Satan 50
  Modern −102 Hz (crest +0.4 dB: the rasp on top of the pick was filling the peaks in), Comfortably
  Numb and Satan 50 Low Tuned −28, the Van Halens and Eruption −18 to −23; cleans and the acoustic
  move under 10 Hz.

**Conclusion.**
- Every pedalboard ends with a High Cut (rigs/README.md "High Cut"). Each preset's cutoff is tone.csv
  `hicut_hz`, the first column of a DAW stage rather than a TONE3000 param (`rig["daw"]`), sent as an
  absolute CC after its Program Change: CC 102 heavy, 103 clean, 104 harmony (which follows its
  heavy), all in MIDI's undefined range, clear of the (N)RPN selectors 98–101. `less fizz` now
  takes it 1 kHz lower (+5.6 dB more off 8–12 kHz for 0.04 dB of presence); `more air` opens it 2 kHz.
- One set of knobs: the repo's `knobs.py` names each pedalboard knob over its tone.csv column
  (`delay.mix`, `delay.time`, `delay.feedback`, `delay2.mix`, `room.mix`, `hicut.freq`) with the
  D90 verb_db solve. GuitarMood's turnable knobs are those (`guitarmood/turns.py`, which makes a turn
  heard: a reload for a MIX, the CC for the High Cut), and the Vibe tuner is told to turn them with
  `uv run knobs.py STEM knob=value`. So what an agent changes is a knob the owner can see and turn back.

**Not measured.** The stage under Qtractor (rigd only; the session XML is the same plugin and port
the export reads). The owner's ear on 7 kHz, especially on the dual-amp and lead presets, where
some of the record's top may be in that 8–12 kHz; FREQ is there to move it by taste.

## D92 — Knobs go back as shipped, and the pedalboard fits every window

**Question.** The owner: "the knobs should reset somehow", and the knobs and pedals "look super
ugly and misplaced when the screen size changes". What is a knob's default, how does a reset reach
the sound and HISTORY, and what goes wrong with the pedalboard's layout at which window sizes?

**Design.**
- A knob's default is the preset as shipped: what it reads with its own tone.csv cell as committed
  at HEAD of the checkout GuitarMood runs from, every other cell as it is now. Not the JSON, because
  tone.csv carries deliberate voicing (D90 took Purple Rain's delay from the JSON's 0.35 to 0.118).
  This was checked against how turns are written: `knobs.turn` writes the working tree only, nothing
  commits it, and a VIBE install pulls with `--autostash`, so the owner's turns stay uncommitted and
  anything an agent ships through a PR becomes HEAD, the new default. A reset writes HEAD's cell
  text back as it was (byte for byte, so a `verb_db`-solved mix reads exactly what it shipped at),
  empties the cell where HEAD has none, and drops a preset row it leaves all empty. Outside a git
  checkout there's no default: `NoHead`, no marker and no reset, rather than a guess.
- Heard like a turn (turns.py): one Program Change reloads the preset for every MIX knob reset, the
  High Cut takes its CC, a DAW tail its rigd mix CC.
- HISTORY: a "knob" entry is written before tone.csv, holding the cells it will change as text, not
  the file (tone.csv is shared: other presets' turns, a pulled install). Undo puts back those cells
  only and plays them live if that preset is playing; another preset gets its live file patched.
- Layout: everything in the board's own unit `s` (Main's u × 1.2, never under a readable 0.85, or
  whatever height a container gives it). One knob column per knob (30 s for 1–2 knobs, 25 s for
  3–4, 22 s for 5–6), the same cap and label line on every pedal, a wider pedal or amp for more
  knobs, long names shortened as panels do (PRESENCE → PRES, TREBLE → TREB) and one label size per
  pedal. Switch tags sit on the top edge, clear of the knobs. A value readout under the knob, kept
  inside the board, replaces the label swap.

**Method.** `d92/board_sizes.py` renders Pedalboard.qml offscreen with no rig at 640×400, 800×500,
960×1080, 1280×800, 1920×540, 1920×1080, 2560×1440 and 1920×1080 at QT_SCALE_FACTOR=2, at the u and
card width Main.qml gives at each size, with three chains: short (5 pieces), knobs (stompboxes with
1–6 knobs, long names, live knobs off their default) and long (14 pieces, a 6-knob amp). It measures
the rendered items: knobs drawn past their pedal's edge, overlapping neighbour labels, the smallest
knob label, and on how many lines the stompboxes' labels sit (`d92/audit-before.csv`,
`-after.csv`). Contact sheets: `board-knobs-*.jpg`, `board-long-*.jpg`; the whole window
(GUITARMOOD_SNAPSHOT, I&W playing) `app-*.jpg`; the readout and the pedal menu `states-*.png`.

**Result.**
- Before, at every size: on the stress chains 6–11 of 27–34 knobs sat past their pedal's edge (a 4+
  knob stompbox's row spilled its labels over the next pedal; the amp's 6th knob was clipped under
  its LED), the labels sat on 2 different lines, and a pointer flew off the cap for any knob whose
  label was wider than the cap (its Rotation took the knob's width for its origin). The switch tag
  covered the middle knob. At 800×500 the whole board was 75 px tall with 4 px knob labels, and
  5 px at 1920×540.
- After, at all 24 renders: 0 knobs outside their pedal, 0 overlapping labels, one label line, and
  the board at least 119 px tall with knob labels at 6 px or more at that minimum (7 px at 1280×800
  on pedals with up to 4 knobs, 9–13 px from 1920×1080 up). The 800×500 window's switches give up the 44 px. Crisp at ×2 (text is drawn
  at size, not scaled). The readout and the menu stay inside the board at its scrolled right edge.
- Reset: 15 tests (`guitarmood/tests/test_knob_reset.py`): the HEAD cell back and other presets'
  turns untouched, every knob of a preset back byte for byte, the verb_db mixes back to their HEAD
  text, no HEAD cell → no cell (and an added row taken out), no checkout → NoHead and tone.csv
  unchanged, the CLI's `*` and `--reset`, one reload plus the flipped switch and the High Cut's CC on
  a fake rig, HISTORY entries for each turn and reset (and none for a reset of knobs already as
  shipped), undo and redo of a turn and of a reset that keep another preset's later turn and
  re-play the cells, and the QML gestures.

**Conclusion.**
- `knobs.py STEM` marks a knob off its default with `*`; `knobs.py STEM --reset [KNOB ...]` resets
  them (rigs/README.md "Knobs"). GuitarMood: a dot on the knob's ring (the pedal's ink, outlined in
  its body colour) means turned; double-click turns it back with a short animation; Backspace or
  Delete over it does the same (0 is SW10's key); right-click or hold a pedal for "Reset this
  pedal's knobs" and "Reset all knobs on this preset"; a toast says what changed; HISTORY lists
  every turn and reset as KNOB, and Ctrl+Z puts the cells back and plays them.
- The pedalboard fills whatever height its container gives it (Main.qml's rebuild can size it
  directly), never drawing below the readable minimum on its own, and scrolls sideways beyond that.

**Not measured.** No turn or reset on the owner's live rig: the reload, the CCs and the undo's
re-play ran against a fake rig (recorded aseqsend calls, a fake TONE3000 log). The compact window
(640×400) doesn't show the pedalboard at all (Main.qml's layout), and the board's size inside Main's
rebuilt layout is that work's to check. Long-press was wired but only right-click was driven in tests.

## D93 — GuitarMood's layout, measured: an audit, responsive primitives, and the board on them

**Question.** The owner: things "look super ugly and misplaced when the screen size changes", and
earlier, buttons extending beyond modals and menu items hidden and unreachable. They tile the window
in Hyprland, so it lives at half, third and odd tiles. How bad is it, where exactly, and what
foundation lets every panel be fixed the same way and stay fixed?

**Hypothesis.** One factor `u = min(1.6, f(width, height))` sizes everything, so every tile but a big
full screen shrinks everything together. Text falls under legibility and hit targets under a finger,
and panels hand-sized in `n * u` push their buttons past the card or the window. If the type and
targets have a floor, and the layout reflows by breakpoint (stack, hide, elide) instead of shrinking,
those findings go to zero without a tile looking emptier.

**Design.**
- *The audit* (`guitarmood/src/guitarmood/audit/`, run by `guitarmood/tools/layout_audit.py`).
  `probe.py` sits inside the real app (`GUITARMOOD_AUDIT`), resizes the window through the sizes,
  and at each one dumps every visible QML item's scene geometry, walked in QML's own JS, which reads
  every property. `lint.py` judges the dump, not pixels. Only the top layer counts: what's under a
  full-window opaque panel is skipped. The rules: off-window, clipped (cut by a clip that doesn't
  scroll to it), escapes-box (out of a drawn button, card or modal), text-overflow (glyphs past an
  un-elided Text), overlap (texts' glyphs, or two partly overlapping targets), small-target (< 24 px
  hard, < 28 soft), font-small (< 11 px), font-large (> 160), action-hidden (a modal's
  Close/Save/Upload… not on screen without scrolling), no-close. score = 100 − 5·hard − soft.
  `fixtures.py` builds realistic data with long names for every panel, all paths redirected.
  `run.py` writes findings.csv, summary.csv, scores.csv and a contact sheet per panel with the hard
  findings boxed.
- *The primitives* (`qml/README-UI.md`). `Ui` is a singleton (`qmldir`) that Main.qml binds to the
  window. It has breakpoints from width and height (xs/s/m/l/xl, narrow, short, portrait, wide), a
  scale of 1 at 1440x900 with a 0.9 floor and a 1.6 cap, and a type scale (caption 12 … display 46,
  never under 11 px). It also has spacing, radii, a touch minimum of 28, the theme (theme.py, live),
  and `Ui.u`, the old factor kept for unmigrated panels. The components: UiText, UiButton, UiChip,
  UiModal (header and actions always on screen, scrolling body, full-window on xs/narrow/short),
  UiScroll, UiList, UiGrid, UiRow, UiFitRow and UiKeyHints.
- *The board* (Main.qml) is one layout for every size:
  - The tiny layout (xs, or short and under 1100 wide) shows the sound in big type, the effect
    switches as chips, SW1-5 and UP/DOWN. It deliberately has no Pedalboard: at 640x400 even its
    120 px readable minimum would leave the footswitches no room, and on a tile that small the owner
    needs what's on and the next switch, which the chips and tiles show (each chip toggles its effect).
  - The setlist sits beside on a wide window (≥ 1150), below the switches on a tall narrow one
    (960x1080), else behind SETLIST (L) as a new sheet.
  - EXP A/B sit beside the switches with room, in a row under them on 960x1080, else left out.
  - SwitchTile, BankStep and Pedal adapt to their own size (sleeve, detail and one-line forms).
  - The footer's key hints drop whole, least useful first.
  - The Pedalboard gets a slot, `pedalboardH` tall (25% of the board, 120 to 210 px), and D92's
    Pedalboard draws in `s = slot height / 140`, so s stays between 0.85 and 1.5.
- *The reference panel*: HistoryPanel on UiModal + UiList.

**Method.** I recorded the baseline from `git archive` of 7cacf6e (main) with only the probe added
(`--src`). I ran 22 panels (23 after: the new setlist sheet) at 640x400, 800x500, 960x1080, 1024x640,
1280x800, 1920x540, 1440x900, 1920x1080 and 2560x1440, plus 1920x1080 at QT_SCALE_FACTOR=2. Each
panel ran in one offscreen, no-rig process per scale at idle priority (`chrt -i 0 nice -n 19`), on
the fixture tree, with the FCB replay at bank 6 "Guitar Heroes" on Eruption.
`tests/test_layout_audit.py` runs the rules on hand-made trees and renders the panels in
`audit/run.py MIGRATED` at 4 sizes (23 s). It fails on any hard finding. `d93/tables.py` makes the tables.

**Result.**
- Baseline, hard findings per panel per size (`d93/baseline-summary.csv`; every finding in
  `d93/baseline-findings.csv`, by rule in `d93/baseline-rules.csv`):

| panel | 640x400 | 800x500 | 960x1080 | 1024x640 | 1280x800 | 1920x540 | 1440x900 | 1920x1080 | 2560x1440 | 1920x1080@2x | hard | soft | score |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| notes | 784 | 855 | 866 | 877 | 876 | 904 | 494 | 109 | 68 | 109 | 5942 | 32 | 0 |
| board | 0 | 144 | 90 | 125 | 99 | 118 | 72 | 44 | 14 | 44 | 750 | 15 | 13 |
| studio | 82 | 128 | 110 | 126 | 109 | 121 | 49 | 7 | 2 | 7 | 741 | 30 | 22 |
| takes | 15 | 109 | 104 | 108 | 104 | 106 | 96 | 0 | 0 | 0 | 642 | 38 | 30 |
| pipeline | 21 | 114 | 96 | 113 | 96 | 98 | 51 | 0 | 0 | 0 | 589 | 38 | 28 |
| shorts | 10 | 199 | 58 | 141 | 58 | 82 | 10 | 2 | 0 | 2 | 562 | 131 | 36 |
| progress | 12 | 93 | 92 | 92 | 92 | 92 | 13 | 0 | 0 | 0 | 486 | 15 | 36 |
| history | 7 | 101 | 88 | 92 | 70 | 72 | 34 | 0 | 0 | 0 | 464 | 17 | 36 |
| drops | 15 | 93 | 92 | 79 | 71 | 64 | 27 | 0 | 0 | 0 | 441 | 2 | 32 |
| cameras | 7 | 69 | 68 | 68 | 68 | 68 | 59 | 3 | 3 | 3 | 416 | 37 | 29 |
| short-confirm | 20 | 56 | 53 | 54 | 53 | 53 | 36 | 3 | 1 | 3 | 332 | 17 | 26 |
| getstarted | 1 | 74 | 55 | 72 | 55 | 64 | 10 | 0 | 0 | 0 | 331 | 14 | 43 |
| short | 20 | 54 | 51 | 52 | 51 | 51 | 34 | 3 | 1 | 3 | 320 | 16 | 26 |
| film | 0 | 52 | 48 | 51 | 48 | 48 | 17 | 0 | 10 | 0 | 274 | 8 | 36 |
| vibe | 3 | 54 | 33 | 52 | 33 | 35 | 14 | 0 | 0 | 0 | 224 | 34 | 40 |
| search | 1 | 75 | 16 | 51 | 16 | 45 | 0 | 0 | 0 | 0 | 204 | 12 | 53 |
| tuner | 0 | 38 | 28 | 33 | 28 | 33 | 19 | 0 | 1 | 0 | 180 | 32 | 38 |
| fcb | 9 | 35 | 21 | 23 | 21 | 23 | 5 | 0 | 0 | 0 | 137 | 8 | 42 |
| guitars | 10 | 33 | 10 | 26 | 10 | 17 | 5 | 3 | 0 | 3 | 117 | 12 | 50 |
| plan | 0 | 31 | 16 | 29 | 16 | 22 | 0 | 0 | 0 | 0 | 114 | 4 | 54 |
| search-query | 0 | 19 | 5 | 15 | 5 | 15 | 0 | 0 | 0 | 0 | 59 | 12 | 69 |
| phone | 1 | 6 | 1 | 4 | 1 | 2 | 0 | 0 | 0 | 0 | 15 | 2 | 92 |

- Of the baseline's 13,340 hard findings, 63% are font-small and 32% small-target (77% and 21%
  without NOTES' per-glyph tab). The board's smallest and
  median text, in px, outside the Pedalboard:

| run | 640x400 | 800x500 | 960x1080 | 1024x640 | 1280x800 | 1920x540 | 1440x900 | 1920x1080 | 2560x1440 | 1920x1080@2x |
|---|---|---|---|---|---|---|---|---|---|---|
| before | 15 / 16.5 | 5 / 7 | 8 / 11 | 6 / 9 | 8 / 11 | 7 / 10 | 9 / 12 | 12 / 16 | 16 / 22 | 12 / 16 |
| after | 11 / 12 | 11 / 12 | 11 / 12 | 11 / 12 | 11 / 12 | 11 / 12 | 11 / 13 | 11 / 16 | 11 / 21 | 11 / 16 |

- The owner's "buttons beyond modals", found by the rules:
  - STUDIO's SAVE and SAVE & PRACTICE are off the window at 640x400.
  - FCB SETUP's ✕ is clipped at 640x400.
  - CAMERAS' ✕ and SAVE, VIBE's Install & play it and Discard, and PIPELINE's UPLOAD (PRIVATE) need
    scrolling at 640x400; so do TAKES' KEEP and DELETE at 1920x540.
  - STUDIO has 62 items off the window at 640x400.
- After, the migrated panels (`d93/after-summary.csv`, `d93/after-findings-migrated.csv`; rendered on main
  after D92's Pedalboard rework, so the board's in-Pedalboard count is D92's):

| panel | 640x400 | 800x500 | 960x1080 | 1024x640 | 1280x800 | 1920x540 | 1440x900 | 1920x1080 | 2560x1440 | 1920x1080@2x | hard | soft | score |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| board | 0 | 0 | 14 | 33 | 16 | 36 | 16 | 15 | 0 | 15 | 145 | 3 | 42 |
| history | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |
| setlist | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 100 |

- The board's hard findings split as outside + inside the Pedalboard (`d93/board-split.csv`). Every
  one left is inside D92's Pedalboard (mostly its knob labels and switch tags under 11 px).

| run | 640x400 | 800x500 | 960x1080 | 1024x640 | 1280x800 | 1920x540 | 1440x900 | 1920x1080 | 2560x1440 | 1920x1080@2x |
|---|---|---|---|---|---|---|---|---|---|---|
| before | 0 + 0 | 86 + 58 | 35 + 55 | 69 + 56 | 43 + 56 | 58 + 60 | 19 + 53 | 7 + 37 | 7 + 7 | 7 + 37 |
| after | 0 + 0 | 0 + 0 | 0 + 14 | 0 + 33 | 0 + 16 | 0 + 36 | 0 + 16 | 0 + 15 | 0 + 0 | 0 + 15 |

- No QML warnings (binding loops, type errors) from the three migrated screens at 640x400,
  960x1080, 1920x540 and 2560x1440. Unmigrated panels score as before (their `u` is unchanged),
  within the live pw-top data's noise in DROPS and the tuner's footer.

**Conclusion.**
- The yardstick works: the rules found the owner's complaints by name, and the contact sheets match
  what the numbers say. Every panel can now be judged at every size in about ten minutes, with no rig
  and no display.
- Floors plus reflow fix it. The board went from 331 hard and 13 soft findings outside its Pedalboard
  to 0 and 0 at every size, and HISTORY from 464 to 0, with no text under 11 px. The board shows
  more on a 640x400 tile than before (SW1-5 and UP/DOWN, which the old compact view hid), and the
  setlist is never hidden: it's beside, below, or one key away.
- Migration is a recipe now (`qml/README-UI.md`): a panel moves onto UiModal and the tokens, is
  added to MIGRATED, and the test keeps it there. In order of hard findings: notes (mostly per-glyph
  tab text and note targets), studio, takes, pipeline, shorts, progress, drops, cameras, short and
  short-confirm, getstarted, film, vibe, search, tuner, fcb, guitars, plan, phone. Then the
  Pedalboard's internals, when its rework lands.

**Not measured.** I simulated real Hyprland tiles and real HiDPI with offscreen window sizes and
QT_SCALE_FACTOR=2: no compositor, no fractional scale (1.25, 1.5), no real 4K panel. The owner's
eye, and touch on a real screen. Live machine state leaks into the renders (the health strip,
footer warnings and DROPS' newest rows come from pw-top and the journal), so those rows differ
between runs. The rules are geometry only: no contrast check, and a deliberately overlapped
decoration would need `audit: "exempt"`. The Pedalboard's internals are left to its own rework.

## D94 — SHORTS, TAKES, the Short's check, FILM IT, TODAY'S PLAN and the phone card, at every window size

**Question.** D93 measured the practice and filming panels as some of the worst at any tile size.
SHORTS had 562 hard findings, TAKES 642, the Short's check 320 (332 asking "upload anyway?"),
FILM IT 274 and TODAY'S PLAN 114. TAKES' KEEP and DELETE were off screen at 1920x540. Can these
panels move onto D93's primitives and reach zero at all 10 sizes, with nothing lost? Can the
smaller windows get a layout designed for them, rather than the big one shrunk?

**Hypothesis.** The findings come from two habits. Everything is drawn in `n * u` (63% font-small
and 32% small-target in D93's baseline), and fixed rows assume a wide card, so a smaller window
pushes buttons past the card. If text and targets have a floor (UiText, UiButton, UiChip), the
header and actions are always on screen (UiModal), and each panel picks its layout by breakpoint,
the findings go to zero. The cost is more scrolling on the smallest tiles.

**Design, by breakpoint** (`guitarmood/src/guitarmood/qml/`):
- *SHORTS* (ShortsPanel.qml) is now a plain Item. It holds the UiModal and two sibling sheets,
  TODAY'S PLAN and the phone card, because a UiModal's children go into its body.
  - Under the title, a toolbar holds the plan chip and its START / NEXT STEP / RESUME button. The
    other sheets' buttons follow it: STUDIO ⇧S, NOTES N, TAKES, ● FILM IT, PROGRESS P, PIPELINE I,
    CAMERAS, PHONE. Each key is now the button's hint, not part of its label.
  - The footer holds ▶ PRACTICE (SW1) and NEXT (SW5), with the bank-9 hint beside them
    (`footerInline`).
  - Split, the default: the Section list on the left, the coach on the right.
  - Stacked, on portrait windows like 960x1080: the list above the coach.
  - Tabs, on narrow windows or a card under 960 px (640x400, 800x500): SECTIONS | PRACTICE |
    MORE. MORE is a grid of the other sheets' buttons. Choosing a Section opens PRACTICE.
  - The coach puts its switches in labelled groups that wrap: PLAYS, CLICK, TRAINER, GUIDE, HEAR
    THEN PLAY. Bar tiles are at least 30 px, with the weak-spot rank in each tile's corner. The
    verdict sits beside the sparkline, or above it under 640 px.
  - The list switches to two-line rows under 470 px.
- *TODAY'S PLAN* (PlanCard.qml) hugs its content. Its steps sit in a UiGrid: one column, or two
  at level ≥ 3 in a 1200 px card. `equalHeights: false` because a wrapped "why" line made the
  uniform cells too short. The actions are NEXT STEP, ▶ RESUME, START and ■ STOP.
- *TAKES* (TakesPanel.qml):
  - The filter row always shows ALL and the selected Section. That chip elides, so it never
    disappears. As many other Sections follow as fit (UiFitRow), then `+N ▾`, which opens a
    picker with every Section in place of the list.
  - Each row has its thumbnail and facts. The buttons sit under the facts, or in a right-hand
    column on rows at least 980 px wide (1920x1080 and up, 1920x540). Thumbnails are 100 px
    tall on short windows, 128 px normally and 150 px at level ≥ 3.
  - Row buttons are exempt from `action-hidden`, with the reason in the code: they belong to
    one row in a scrolling list, and every row fits the list. KEEP and DELETE are reachable at
    1920x540 now.
- *The Short's check* (ShortPreview.qml) is a UiModal whose actions are always on screen. UPLOAD
  · PRIVATE, SIGN IN, UPLOAD ANYWAY, CANCEL and OPEN ON YOUTUBE are all `action: true`.
  - The video takes the left third, sized to the body's height. The verdict and checks take the
    right side and scroll on their own, with the fixes, SHOTS and the TITLE / DESCRIPTION / TAGS
    fields.
  - When it asks "upload anyway?", the question becomes the footer line in body type, across the
    full width, above CANCEL and UPLOAD ANYWAY.
- *FILM IT* (FilmItPanel.qml): the pre-flight puts the camera thumbnails beside the checks on
  wide or short windows. On a tall, narrow window they go above the checks, in one or two rows,
  whichever is bigger. Each check's label goes over its words under 520 px. In the session
  view, the Take cards are 110–400 px tall and the score scales with them (46–150 px). The
  verdict line and START / CHECK AGAIN / STOP / NEXT TAKE NOW / OPEN IN TAKES / FILM AGAIN are
  in the footer.
- *The phone card* (RemoteCard.qml) is D96's, which merged first. Over the new SHORTS it scores 0
  everywhere. The c/u/fontFamily properties it kept for the old SHORTS are gone.
- *Primitives*, backward-compatible and documented in README-UI.md:
  - UiModal: `footerRole` sets the footer line's type role, and `footerInline` puts the status
    beside the actions when they take under 60% of the width. The tools row takes no space when
    it is empty. These panels use D96's `dismissOnScrim` and `cardClicked()`.
  - `Ui.tone()` accepts a `#rrggbb` (DRILL WEAK SPOTS' orange).

**Method.**
- Before: main at b14568d (D93), in `/tmp/gm-abbd/before`.
- After: this branch rebased on 633ece7 (D96), in `/tmp/gm-abbd/final`.
- Both runs used `guitarmood/tools/layout_audit.py shorts plan phone takes short short-confirm
  film` at D93's 10 sizes, offscreen with no rig, at idle priority, on one fixture tree.
- I read every contact sheet. I also rendered the SHORTS tabs (SECTIONS, MORE) and the TAKES
  picker separately, because the audit only shows the default state.
- `experiments/d76/shots.py` rendered FILM IT's session states at 640x400, 1920x540, 1440x900
  and 2560x1440.
- None of these renders printed a QML warning.
- `audit/run.py MIGRATED` now lists all seven panels, so `tests/test_layout_audit.py` keeps them
  at zero hard findings at its 4 sizes.
- `d94/tables.py` makes the tables and CSVs.

**Result.**
- Before, hard (soft) findings per size (`d94/before-summary.csv`; by rule in `d94/before-rules.csv`:
  font-small 1,723, small-target 517 hard and 216 soft, action-hidden 7 (TAKES), escapes-box 10
  (FILM IT at 2560x1440), off-window 2):

| panel | 640x400 | 800x500 | 960x1080 | 1024x640 | 1280x800 | 1920x540 | 1440x900 | 1920x1080 | 2560x1440 | 1920x1080@2x | hard | soft | score |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| shorts | 10 (1) | 199 (0) | 58 (23) | 141 (40) | 58 (23) | 82 (22) | 10 (22) | 2 (0) | 0 (0) | 2 (0) | 562 | 131 | 36 |
| plan | 0 (0) | 31 (0) | 16 (0) | 29 (2) | 16 (0) | 22 (2) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 114 | 4 | 54 |
| phone | 1 (0) | 6 (0) | 1 (0) | 4 (2) | 1 (0) | 2 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 15 | 2 | 92 |
| takes | 15 (36) | 109 (0) | 104 (0) | 108 (0) | 104 (0) | 106 (0) | 96 (2) | 0 (0) | 0 (0) | 0 (0) | 642 | 38 | 30 |
| short | 20 (7) | 54 (0) | 51 (0) | 52 (1) | 51 (0) | 51 (0) | 34 (6) | 3 (0) | 1 (2) | 3 (0) | 320 | 16 | 26 |
| short-confirm | 20 (8) | 56 (0) | 53 (0) | 54 (1) | 53 (0) | 53 (0) | 36 (6) | 3 (0) | 1 (2) | 3 (0) | 332 | 17 | 26 |
| film | 0 (0) | 52 (0) | 48 (1) | 51 (0) | 48 (1) | 48 (1) | 17 (5) | 0 (0) | 10 (0) | 0 (0) | 274 | 8 | 36 |

- After (`d94/after-summary.csv`):

| panel | 640x400 | 800x500 | 960x1080 | 1024x640 | 1280x800 | 1920x540 | 1440x900 | 1920x1080 | 2560x1440 | 1920x1080@2x | hard | soft | score |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| shorts | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 | 0 | 100 |
| plan | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 | 0 | 100 |
| phone | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 | 0 | 100 |
| takes | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 | 0 | 100 |
| short | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 | 0 | 100 |
| short-confirm | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 | 0 | 100 |
| film | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 (0) | 0 | 0 | 100 |

- The smallest and median text, in px, over all 10 sizes (`d94/text-sizes.csv`):

| panel | smallest text before | median before | smallest after | median after |
|---|---|---|---|---|
| shorts | 4 | 12 | 11 | 13 |
| plan | 6 | 12 | 11 | 13 |
| phone | 6 | 13.5 | 11 | 13 |
| takes | 5 | 10 | 11 | 12 |
| short | 5 | 9 | 11 | 13 |
| short-confirm | 5 | 9 | 11 | 13 |
| film | 5 | 10 | 11 | 13 |

**Conclusion.**
- All seven panels go from 2,259 hard and 216 soft findings to 0 and 0, with no exemptions apart
  from the TAKES row buttons' `action-hidden`, which has its reason in the code. No text is under
  11 px. Every modal's actions stay on screen at every size, including KEEP and DELETE at 1920x540.
- Layout by breakpoint is what made the small sizes work. SHORTS at 640x400 is a tabbed panel,
  not the split view squeezed. That costs one tap between the list and the coach, and it's
  why the bars and switches stay finger-sized. The large sizes changed too: two-column plan steps,
  TAKES' buttons beside the facts, and bigger thumbnails.
- Every feature, objectName, shortcut and signal is kept. The one test edit is
  `test_pipeline.py`, which now finds PIPELINE's key `I` as the button's hint.

**Not measured.**
- Real Hyprland tiles and real HiDPI are simulated with offscreen window sizes and
  QT_SCALE_FACTOR=2. Fractional scales (1.25, 1.5) and a real 4K panel are not tested.
- The audit sees each panel in its fixture state. The tabs, the TAKES picker and FILM IT's
  session were rendered and read, but not linted at every size. A live upload, a running render
  and a filming session with real cameras are untested; the fixture's thumbnails stand in.
- The owner's eye and touch on a real screen.
- D96's phone card was audited only as it sits over SHORTS.

## D95 — The studio and tracking panels on the responsive primitives: STUDIO, PIPELINE, PROGRESS, GET STARTED, DROPS, CAMERAS

**Question.** D93 measured the owner's "buttons beyond modals" and built the primitives, then moved only
the board and HISTORY onto them. The studio and tracking panels still sized everything in `n * u`:
STUDIO had 62 items off a 640x400 window, SAVE and SAVE & PRACTICE among them, PIPELINE's UPLOAD
(PRIVATE) and CAMERAS' ✕ and SAVE needed scrolling, and every one of them set most text under 11 px on a
half tile. Can the D93 recipe take all six to zero hard findings at every size, and look deliberate at
each, not just pass?

**Hypothesis.** The same floors (type, targets) plus a layout chosen per breakpoint (stack, pin, slide
sideways, scroll) take every panel to 0 hard findings at all 10 sizes with no text under 11 px, and keep
every feature, shortcut and objectName as it was.

**Method.** I recorded the before on this branch's base (b14568d, main after D93) with
`tools/layout_audit.py studio pipeline progress getstarted drops cameras` (the full matrix: 9 sizes and
1920x1080 at QT_SCALE_FACTOR=2, offscreen, no rig, idle priority), then migrated the six and ran the same
command on the result. `d95/tables.py BEFORE AFTER` writes `d95/{before,after}-summary.csv`,
`d95/rules.csv` (findings by rule) and `d95/type.csv` (the smallest and median text on top, per panel and
size, from the renders). I read every contact sheet, and rendered STUDIO with a Section loaded
(`GUITARMOOD_STUDIO_SECTION`, so the markers and their tags show) and PROGRESS in two very tall windows
(1440x2000, 760x1700) to see the whole scroll, which the matrix only sees the top of. No QML warnings
(binding loops, type errors) from any of the six at 640x400, 960x1080, 1920x540 and 2560x1440. The
GuitarMood suite passes (679 tests), with the six now in `audit/run.py MIGRATED`.

**What changed, by breakpoint.**
- *STUDIO* (a full-window view): with 1100 px or more, the songs are a column on the left (a UiList);
  narrower, they're a strip of chips along the top that slides sideways, each with its Backing's state
  as a dot and Demucs' progress as a line, beside + ADD SONG and Close. The song's title stays at the top,
  and the name box, BACKING REMOVES and SAVE / SAVE & PRACTICE / DELETE stay pinned at the foot: one line
  with room, else the name with the SAVE buttons and BACKING REMOVES under them, so SAVE is on screen at
  every size. Between them, the Sections, waveform, ruler, transport, exact markers and Ask Claude take
  the spare height with the waveform growing into it when they fit, and scroll with the waveform at its
  minimum (110 to 200 px) when they don't. The waveform grows only to 35 % of the window or 320 px
  (scaled), whichever is less: uncapped it was ~700 px tall on a 960x1080 tile, which made nothing easier
  to mark. Past the cap, the spare height is calm space under the status line, with the controls kept
  right below the waveform. 1920x540 fits without scrolling; 640x400 and 800x500 scroll.
  HEAR goes beside the transport with room and under it without; the marker cards are a UiGrid (3, 2
  or 1 across), each with its caption over its time and buttons. On the waveform, FIRST NOTE's tag
  reaches right into the Section and END's left, kept inside the waveform (END's drops a row when the
  Section is too short in view for both); the other Sections' names sit a row lower, as solid pills with
  a touch-tall grip; the legend moved into the ruler, off the wave.
- *PIPELINE*: a UiModal. The lane chips wrap under the title with room; on a short or narrow window they
  are one line that slides sideways and shows only the lanes with songs. NEXT UP is pinned over the
  list, so its button never scrolls away. The cards are a UiGrid (one across on a half tile, two from
  about 1,050 px of card), each card's button at its foot, right-aligned and level across a row. A card narrower than
  460 px shows a smaller cover and puts its stage under the title.
- *PROGRESS*: a UiModal with a scrolling body. Tiles in UiGrids (three or four across, fewer when
  narrow). The personal bests are a table that puts each Section's two facts under its name on a card
  under 860 px. The three charts sit in a row on a card over 900 px and one under the other below.
  ProgressChart is on the tokens: axis text in Ui.caption (it was 10·u px, 7 px on a half tile), a left
  gutter as wide as the widest y label, day labels thinned to what fits, the newest day's label kept whole,
  and the plot 130 to 220 px tall with the window (it was 150·u).
- *GET STARTED*: a UiModal with the count in the subtitle and the progress bar under the title. The steps
  are a UiGrid (two across with room), each step's button beside its text, or under it on a card under
  440 px. HIDE THE CHIP (FOR GOOD) / SHOW THE CHIP moved to the footer with its explanation, so it never
  scrolls away (same calls, same cases). A short window drops the long paragraphs.
- *DROPS*: a UiModal with a UiList, like HISTORY. Right now's four states are chips in the tools row
  (one line on a short window, each eliding its detail). A row keeps its kind and time in a left column,
  and puts them on one line over the text on a narrow window. Clear log is a footer action.
- *CAMERAS*: a UiModal that hugs its content (fitContent). + PHONE and the USB cameras are in the tools
  row, SAVE in the footer (always on screen), and the cards are a UiGrid (up to four across). A preview is
  never taller than 0.42 of the window; a wide, short card (1920x540) puts it beside the controls instead,
  at 0.6 of the window.
- *Shared*: PIPELINE, PROGRESS and CAMERAS set UiModal's `dismissOnScrim` (D96), so a click on the dimmed
  board closes them, as before. No new UiModal property: D95's own `closeOnScrim` did the same thing and
  was folded into it when rebasing onto D96.
- *Exemptions*: two, both `audit: ["action-hidden"]` with the reason in the code: a pipeline card's own
  button (UPLOAD (PRIVATE), …) and a camera card's ✕. Each scrolls with its card; the panel's own actions
  (NEXT UP, SAVE, Close) are pinned.

**Result.** Hard findings per size, before → after (`d95/before-summary.csv`, `d95/after-summary.csv`):

| panel | 640x400 | 800x500 | 960x1080 | 1024x640 | 1280x800 | 1920x540 | 1440x900 | 1920x1080 | 2560x1440 | 1920x1080@2x | hard | soft | score |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| studio | 83 → 0 | 128 → 0 | 110 → 0 | 126 → 0 | 109 → 0 | 121 → 0 | 49 → 0 | 7 → 0 | 2 → 0 | 7 → 0 | 742 → 0 | 30 → 0 | 22 → 100 |
| pipeline | 21 → 0 | 114 → 0 | 96 → 0 | 113 → 0 | 96 → 0 | 98 → 0 | 51 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 589 → 0 | 38 → 0 | 28 → 100 |
| progress | 12 → 0 | 93 → 0 | 92 → 0 | 92 → 0 | 92 → 0 | 92 → 0 | 13 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 486 → 0 | 15 → 0 | 36 → 100 |
| drops | 15 → 0 | 92 → 0 | 97 → 0 | 84 → 0 | 75 → 0 | 63 → 0 | 12 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 438 → 0 | 2 → 0 | 36 → 100 |
| cameras | 7 → 0 | 69 → 0 | 68 → 0 | 68 → 0 | 68 → 0 | 68 → 0 | 59 → 0 | 3 → 0 | 3 → 0 | 3 → 0 | 416 → 0 | 37 → 0 | 29 → 100 |
| getstarted | 1 → 0 | 74 → 0 | 55 → 0 | 72 → 0 | 55 → 0 | 64 → 0 | 10 → 0 | 0 → 0 | 0 → 0 | 0 → 0 | 331 → 0 | 14 → 0 | 43 → 100 |

- Before, 2,216 of the 3,002 hard findings were font-small and 683 small-target (`d95/rules.csv`); the
  rest were STUDIO's 62 off-window, 28 clipped (22 in STUDIO), 7 text-overflow, 5 action-hidden and
  1 overlap. After: none of any rule, hard or soft, at any size. 116 info findings remain: names cut short with "…"
  (long Section names in chips and buttons, long song titles), which is what elide is for.
- The smallest / median text on top, px, before → after (`d95/type.csv`; the same in every panel because
  every panel now draws from the one type scale, and before from the one `u`):

| panel | 640x400 | 960x1080 | 1920x540 | 1440x900 | 2560x1440 |
|---|---|---|---|---|---|
| studio | 10 / 12 → 11 / 12 | 8 / 9 → 11 / 12 | 7 / 9 → 11 / 12 | 9 / 11 → 12 / 13 | 16 / 19 → 19 / 21 |
| pipeline | 10 / 12 → 11 / 12 | 8 / 9 → 11 / 12 | 7 / 9 → 11 / 12 | 9 / 11 → 12 / 13 | 16 / 19 → 19 / 21 |
| progress | 10 / 12 → 11 / 13 | 8 / 9 → 11 / 13 | 7 / 9 → 11 / 13 | 9 / 11 → 12 / 14 | 16 / 19 → 19 / 22 |
| drops | 10 / 12 → 11 / 12 | 8 / 9 → 11 / 12 | 7 / 9 → 11 / 12 | 9 / 11 → 12 / 13 | 16 / 19 → 19 / 21 |
| cameras | 11 / 11 → 11 / 12 | 9 / 9 → 11 / 12 | 8 / 8 → 11 / 12 | 10 / 10 → 12 / 13 | 17 / 17 → 19 / 21 |
| getstarted | 10 / 12 → 11 / 12 | 8 / 9 → 11 / 12 | 7 / 9 → 11 / 12 | 9 / 11 → 12 / 13 | 16 / 19 → 19 / 21 |

- Two layout traps, found by eye and by the warnings, now noted in the code where they bite: a
  GridLayout whose children don't stretch is only as wide as they are even with `Layout.fillWidth`, so a
  "does it fit on one line" test must read a width from outside it (STUDIO's transport); and a card that
  decides its own form from its own width flips while its grid is still laying out, which left a
  two-line wrap outside its card at 1440x900, so the form is decided from the grid's width (GET STARTED,
  PIPELINE). STUDIO's "does the middle fit" is checked after layout (`Qt.callLater`), because as a binding
  it looped through the scroll area's implicit height.

**Conclusion.** The recipe holds for big panels as well as small: 3,002 hard and 136 soft findings to 0
and 0, every panel 100 at every size, nothing under 11 px, and SAVE, NEXT UP and Close always on screen.
What made STUDIO work at 640x400 isn't shrinking: it's pinning what you act with (title, SAVE) and letting
what you look at (the waveform and its controls) scroll, then letting the waveform grow on a big screen,
but only to about a third of the window. Next in D93's order: takes, shorts, short and short-confirm, film, then the others' share.

**Not measured.** As D93: offscreen sizes and QT_SCALE_FACTOR=2 stand in for Hyprland tiles and a 4K
panel (no fractional scale), and the owner's eye and touch are still to come. The matrix renders each
panel at the top of its scroll, so below the fold only the rules' geometry and my two tall renders saw
it. The fixture has one Section loaded in STUDIO only on request, no guitar envelope (so the legend wasn't
rendered in the matrix), no running Claude ask, and no Backing in progress (the strip's progress line and
CANCEL BACKING weren't rendered). DROPS' rows and the status chips come from this machine's live pw-top
and journal, so their text differs between the two runs; the counts compare like for like in rules,
not in rows. Hover (the charts' tooltips) and drag (the markers) weren't
exercised; their code paths only changed in sizes.

## D96 — the rest of GuitarMood's panels and the Pedalboard's insides, on D93's primitives

**Question.** D93 built the yardstick and the primitives, and moved the board, HISTORY and the setlist.
It left the panels with the most findings and the Pedalboard's internals for later. Do NOTES, VIBE,
SEARCH, the tuner, FCB SETUP, GUITARS and the phone card, plus the Pedalboard's knobs and pedals,
also reach 0 hard findings at all 10 sizes? Can they do it without exemptions, without losing a
feature, and without a tile looking crammed? (Another session takes SHORTS, STUDIO and the rest.)

**Hypothesis.** D93's recipe holds: UiModal for the frame, Ui tokens for type and targets, and reflow
by breakpoint instead of shrinking. Two places need more than the recipe:
- NOTES' tab. 5,942 findings come from per-glyph fret digits and their own MouseAreas, so a size floor
  alone would overlap neighbouring notes.
- The Pedalboard. Its unit `s` drops to 0.77 in a 108 px slot, and floored labels need room that
  its knob columns don't have.

**Design.**
- *NOTES* (NotesPanel.qml) is a UiModal (Esc, Close, click outside closes; a click on the card drops
  the selection).
  - A note has no MouseArea of its own. One lane MouseArea picks the nearest note on the string under
    the pointer, within `Ui.minTouch / 2 + Ui.gapXs` (18 px). So the target is 36 px wide however small
    the digit, and two close notes still split the space between them.
  - The digit is `max(11, min(13·√zoom px, string gap · 0.45))`.
  - The bar head row holds the number (loop), ♪ (listen) and ✓ (verify) at `Ui.minTouch`, then
    WEAK n and the share bar, with the share label shown only where it fits.
  - A mark letter shows only where there's room before the next note on that string.
  - Typing keys, the drag read-ahead and the double-click to add a note are unchanged.
  - The one exemption: the tape's `clipped` rule. The tape is scrolled by code, so its edge notes are
    half in view by design.
- *The Pedalboard* (Pedalboard.qml) keeps D92's gestures, off-default marker, readout bubble and
  sideways scroll. Its text never goes under 11 px: `fpx(n) = max(Ui.minFont, n·s)`.
  - A knob's label no longer shrinks to fit (it was `Text.Fit` with a 0.75 minimum). Its column widens
    to the pedal's longest label, measured with a FontMetrics, and to `Ui.minTouch`.
  - A stompbox's LED, name and brand stack under however tall its knob block is. The brand gives way
    when it would reach the footswitch.
  - `c`, `u` and `fontFamily` default to Ui's, so Main.qml no longer passes them.
  - The one exemption: the "›" more-to-the-right hint's `overlap`, since it is drawn over the faded
    last pedal on purpose.
- *VIBE*: a UiModal with Install & play it, A/B, Stop and Discard as footer actions, on screen at
  every size. It has two columns (ask 42% | builds), each scrolling, and stacks to one scrolling page
  on narrow and tall portrait windows.
- *SEARCH*: a UiModal pinned near the top, so it grows down as results arrive and doesn't jump while
  you type. Results are a UiList that keeps the picked row in view. On narrow windows the bank and
  switch fold into each row's second line.
- *Tuner*: full-window in Ui tokens. The letter is capped at dp(230), or dp(320) in portrait. Narrow
  and short windows drop the redundant labels ("A4 = ", "string N", the ♭/♯ words, every other cent
  label, the Hz unit on string cards). Exemptions: `no-close` (SW10, T or ▶ PLAY take it back, as
  on the pedal) and the letter's `font-large`.
- *FCB SETUP*: a UiModal that hugs its step. The steps are chips (only the current one named when
  narrow), every step's buttons are footer actions, and the drawing's labels are ≥ 11 px.
- *GUITARS*: a UiModal with the list and calibration side by side, stacked under dp(860) of card.
  While it listens, Close is hidden and a click outside does nothing, instead of a disabled Close.
  The exemption: a row's own delete/reset button, which scrolls with its row (`action-hidden`).
- *Phone card* (RemoteCard.qml): a UiModal that hugs the QR code, with the URL beside it on short
  wide windows. ON/OFF is a footer action ("ON · turn off").
- *UiModal* gained four backward-compatible options (README-UI.md): `dismissOnScrim`,
  `cardClicked()`, `alignTop`, and `fitContent` with `scrollBody: false` for a list body.
  HISTORY and the setlist re-audit at 0/0.

**Method.** Same as D93:
- Each panel was rendered at the 10 sizes (1920x1080@2x via QT_SCALE_FACTOR=2), offscreen, no rig,
  at idle priority, on the fixture tree with the FCB replay at bank 6 "Guitar Heroes" on Eruption.
- The baseline is the merged D93 (b14568d).
- `d96/tables.py` makes the tables from `d96/before-sizes.csv` and `d96/after-sizes.csv`. Per-panel
  scores are in `d96/{before,after}-panels.csv`. Every finding is in
  `d96/{before,after}-findings.csv`; after, they are only `elided` info rows.
- The Pedalboard's own bench is `d96/board_slots.py`. It draws D92's three stress chains (short:
  7 knobs, knobs: 27, long: 34) in a 1000 px wide slot at 108, 123, 154, 189, 210 and 252 px, then
  measures the smallest text, the texts under 11 px, anything outside or overlapping, and the
  chain's width (`d96/board-slots-{before,after}.csv`). The before run used `--qml` on a
  `git archive` of b14568d.
- The tab's picking is a test: `tests/qml_notes.py` drives the panel with clicks and keys.

**Result.**
- Hard findings per panel per size, before and after:

| panel | 640x400 | 800x500 | 960x1080 | 1024x640 | 1280x800 | 1920x540 | 1440x900 | 1920x1080 | 2560x1440 | 1920x1080@2x | hard | soft |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| board before | 0 | 0 | 14 | 33 | 16 | 36 | 16 | 15 | 0 | 15 | 145 | 3 |
| board after | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| notes before | 784 | 855 | 866 | 877 | 876 | 904 | 494 | 109 | 68 | 109 | 5942 | 32 |
| notes after | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| vibe before | 3 | 54 | 33 | 52 | 33 | 35 | 14 | 0 | 0 | 0 | 224 | 34 |
| vibe after | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| search before | 1 | 75 | 16 | 51 | 16 | 45 | 0 | 0 | 0 | 0 | 204 | 12 |
| search after | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| search-query before | 0 | 19 | 5 | 15 | 5 | 15 | 0 | 0 | 0 | 0 | 59 | 12 |
| search-query after | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| tuner before | 1 | 38 | 28 | 33 | 28 | 33 | 19 | 1 | 1 | 1 | 183 | 32 |
| tuner after | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| fcb before | 9 | 35 | 21 | 23 | 21 | 23 | 5 | 0 | 0 | 0 | 137 | 8 |
| fcb after | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| guitars before | 10 | 33 | 10 | 26 | 10 | 17 | 5 | 3 | 0 | 3 | 117 | 12 |
| guitars after | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| phone before | 1 | 6 | 1 | 4 | 1 | 2 | 0 | 0 | 0 | 0 | 15 | 2 |
| phone after | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

- 7,026 hard and 147 soft findings went to 0 and 0, with every score 100. HISTORY and the setlist
  stay at 0/0 on the changed UiModal. D93's reachability findings are gone: VIBE's Install & play it
  and Discard are on screen without scrolling at 640x400, and FCB SETUP's Close is in the header at
  every size.
- The Pedalboard in its slot, before → after (long chain; the short and knobs chains follow the
  same pattern):

| slot px | s | smallest text px | texts under 11 px | chain width px |
|---|---|---|---|---|
| 108 | 0.77 | 5 → 11 | 72 of 74 → 0 of 64 | 1406 → 1814 |
| 123 | 0.88 | 6 → 11 | 59 of 74 → 0 of 64 | 1601 → 1943 |
| 154 | 1.10 | 8 → 11 | 57 of 74 → 0 of 64 | 2004 → 2222 |
| 189 | 1.35 | 9 → 11 | 34 of 74 → 0 of 74 | 2460 → 2543 |
| 210 | 1.50 | 10 → 11 | 11 of 74 → 0 of 74 | 2733 → 2766 |
| 252 | 1.80 | 12 → 12 | 0 of 74 → 0 of 74 | 3280 → 3295 |

  - Nothing is outside its pedal or overlapping at any height, before or after, and knob labels stay
    on one row.
  - Under 189 px the brand line under a stompbox's name gives way (74 → 64 texts) rather than
    reaching the footswitch.
  - The chain is up to 29% wider at the smallest slot, which the sideways scroll absorbs. The board's
    real slot is 120 to 210 px (D93).
- The tab's picking (`tests/qml_notes.py`, in `test_notes.py`) behaves as specified:
  - A click on a digit picks it, a click 10 px off it still does, and a second click drops it.
  - Between two notes 0.1 s apart, the nearer one wins.
  - A click far from any note clears the selection.
  - A double-click adds a note on an empty string but not on a note.
  - A typed fret lands on the picked note.
  - A bar's number, ♪ and ✓ call tapBar, listen and toggleVerified.
  - QML prints no warnings during the run.
- D92's knob tests (`test_knob_reset.py`, `test_turns.py`) pass unchanged, and the full GuitarMood
  suite passes (680 tests, including `test_layout_audit.py` on every panel above).

**Conclusion.**
- D93's recipe carried every panel here to 0/0 with five written exemptions. Each one covers a
  deliberate design choice (a scrolled tape's edge, a hint drawn over a pedal, a tuner closed by its
  switch, a huge note letter, a row's own button), not a layout bug.
- A floor on type needs room made somewhere. On the Pedalboard that room comes from length, which
  sideways scrolling makes cheap, rather than from height, which the slot doesn't have.
- Touch size and glyph size are separate problems. NOTES keeps its small digits where notes are dense
  and gets 36 px targets from nearest-note picking, which a per-glyph MouseArea at 28 px could never
  give without overlapping its neighbours.
- Every panel in this entry is in `audit/run.py MIGRATED`, including the board with its Pedalboard,
  so `test_layout_audit.py` keeps them at 0 hard.

**Not measured.**
- Offscreen sizes and QT_SCALE_FACTOR=2 stand in for Hyprland tiles and HiDPI. There is no fractional
  scale and no real touch screen.
- The owner's eye and hand: whether 36 px nearest-note picking feels right on a dense run, and
  whether a longer chain at small slots is a fair trade.
- States the fixture can't produce: GUITARS while listening, analysing or done; VIBE mid-build and its
  A/B; FCB SETUP's later steps with a pedal answering; the tuner with a live signal.
- The live rig: everything ran with no rig and no display, and none of it touched the owner's running
  GuitarMood or rigd.

## D99 — GuitarMood follows the pedal: the practice stage on bank 9, type read from 2 m, plain words and the foot strip

**Question.** The owner plays standing about 2 m from a laptop, with both hands on a seven-string, and
drives everything with the FCB1010. Can GuitarMood be read and followed from there with no mouse?
D93–D96 made every panel fit every window, but four things were still built for someone at the desk:
- Pressing into bank 9 (practice) left the board on the preset's pedalboard. The speed, score and
  clean count showed only inside the SHORTS panel, or in a 4 s toast.
- Mid-song values were desk-sized: the sound name was 41 px at 1280x800, the panel's speed 18 px and
  its score 27 px, and the switch badges 12 px.
- SW6–10's states lived on the pedalboard, which scrolls sideways. At most window sizes only 3 of the
  5 were on screen.
- Some words were the code's: DISPLAY ONLY, Section slugs, YouTube's "- Topic", and a pitch shifter in
  the header shown as "-1 st".

**Hypothesis.** One screen that follows the pedal fixes all four:
- The board takes the pedal's mode from the router's address. Bank 9 shows a practice stage, and any
  preset bank brings the board back.
- Two type tokens tied to the window (Ui.hero, Ui.stage) and a text that fits its box can put the
  speed and score at 100+ px on a laptop without breaking D93's 0-hard rule.
- A strip laid out like the FCB itself (SW6–10 above SW1–5, UP/DOWN, EXP A/B), labelled from the
  state rather than hard-coded, can show every switch's job and light on every main view.

**Design.**
- *State* (state.py): `RigState.feed` keeps the pedal's bank apart from the preset's. `mode` is play,
  learn (practice_mod.SHORTS_BANK) or film (a `FILM_BANK` once the router has one).
  - `foot()` gives the 10 cells, with each job's words from `pedal_jobs()`, which reads practice.py's
    SWITCHES, so a changed job changes the label. A job's words follow the run: ▶ ■ becomes ■ STOP
    while looping and PAUSE / RESUME / NEXT STEP during TODAY'S PLAN; TAKE / NEXT become KEEP / DISCARD
    while a take waits.
  - `learn_view()` packs the stage's numbers. `clean_run()` counts clean passes in a row at this speed
    and loop, the trainer's x/3.
  - A sound picked on screen also goes back to play.
- *LearnStage.qml* replaces the hero card, pedalboard and setlist area while the pedal is in bank 9:
  - the Section, a ▶ TODAY'S PLAN button and PRACTICE OPTIONS (the LEARN panel), then the sound
    playing and the plan's step and time left;
  - SPEED and SCORE / CLEAN in Ui.hero, CLEAN IN A ROW n/3 with dots and LOOP in Ui.stage;
  - each bar's missed notes as a strip (Okabe-Ito colours, the loop outlined), and the last thing
    Practice said.
  - No toasts while it shows: the stage is the message.
- *FootStrip.qml* is on every main view. Each switch's job is in Ui.stage type, fitted to its cell
  and kept on two lines for long song names, with an LED, the switch number, and a caption where
  there's room. The UP/DOWN column names the next banks. EXP A/B show their value and bar. A click
  does what the press would.
  - It replaces the SW1–5 tiles and moves SW6–10 off the pedalboard. The pedalboard stays, and keeps
    its sideways scroll for knobs.
- *Type*: Ui.hero = clamp(56, 200, min(16% height, 12% width)) and Ui.stage = clamp(28, 96, min(7.5%
  height, 5% width)). UiStageText measures its ink once at 100 px and scales to the width (and the
  height with `fitHeight`), with no binding loop. It's exempt from `font-large` on purpose.
- *Plain words*: SHORTS → LEARN in the header and panel title; DISPLAY ONLY → VIEW ONLY · RIG OFF;
  PROGRESS shows Section names, not slugs; STUDIO drops "- Topic". The pitch shifter moves to a
  PITCH SHIFT chip next to the sound name, which opens a sheet that says "down 1 semitone (E flat)".
  `[` and `]` still work.
- *Latency slot*: the footer shows LATENCY n ms (orange over 20 ms) when the bridge reports
  `status.latencyMs`, `status.roundTripMs` or a health `latency_ms`. Hidden until then.

**Method.**
- Offscreen, no rig, idle priority, on the layout audit's fixture tree. Load average was 8–31 during
  the runs from other sessions' builds; layout doesn't depend on timing.
- New audit panel `learn`: the fixture replays fcb-live.log's head (bank 6, Eruption), then
  `tests/fixtures/fcb-learn.log`, two Program Changes from bank 9 (SW1 practice, SW3 faster), through
  the router's Translator. New panel `pitch` opens the sheet.
- Before is a `git archive` of c88cd1c (main with D94–D96) run through `layout_audit.py --src`.
  After is this branch. Both runs cover board, learn, shorts (and after: pitch, progress, studio) at
  the 10 sizes.
- `d99/measure.py` reads the probe trees. It takes the font px of each mid-song value that is on
  screen (inside the window, not cut by a clipping parent, not under a panel), and counts SW6–10
  states on screen. Output: `d99/glance.csv`, `d99/states.csv`. Audit summaries:
  `d99/{before,after}-summary.csv`.
- Presses for "daily practice" (ux-audit §4 job (d)) are counted by walking the UI, in
  `d99/presses.csv`.

**Result.**
- Font px of the mid-song values (before → after, 0 = not on screen):

| value | 640x400 | 800x500 | 960x1080 | 1024x640 | 1280x800 | 1920x540 | 1440x900 | 1920x1080 | 2560x1440 | 1920x1080@2x |
|---|---|---|---|---|---|---|---|---|---|---|
| board: sound name | 27 → 30 | 27 → 38 | 41 → 86 | 41 → 64 | 41 → 96 | 33 → 54 | 46 → 108 | 55 → 130 | 74 → 150 | 55 → 130 |
| bank 9: speed % | 0 → 39 | 0 → 80 | 0 → 97 | 0 → 102 | 0 → 110 | 0 → 81 | 0 → 128 | 0 → 158 | 0 → 200 | 0 → 158 |
| bank 9: last score | 0 → 39 | 0 → 80 | 0 → 97 | 0 → 102 | 0 → 110 | 0 → 81 | 0 → 128 | 0 → 158 | 0 → 200 | 0 → 158 |
| bank 9: clean x/3 | 0 → 14 | 0 → 14 | 0 → 48 | 0 → 14 | 0 → 60 | 0 → 14 | 0 → 68 | 0 → 81 | 0 → 96 | 0 → 81 |
| board: SW6–10 words (smallest) | 0 → 17 | 0 → 29 | 12 → 38 | 11 → 24 | 12 → 43 | 11 → 18 | 14 → 48 | 16 → 52 | 22 → 70 | 16 → 53 |
| LEARN panel: speed % | 18 → 24 | 18 → 30 | 18 → 38 | 18 → 38 | 18 → 48 | 18 → 33 | 20 → 54 | 24 → 65 | 32 → 77 | 24 → 65 |

  (Small and short windows show clean x/3 as a 14 px caption under the score, "clean 1/3", because
  the n/3 row needs the room. Before, the SW6–10 "words" were the 11–16 px badges; at 640x400 and
  800x500 the tiny board's chips "6 Wah" etc. counted as states but carried no SWn label.)
- SW6–10 states on screen: 3 → 5 at 8 of the 10 sizes, and 5 → 5 at 640x400, 800x500 and 1920x540,
  where the tiny board or the short wide pedalboard already showed them. Same in bank 9.
- Daily practice: screen clicks 3 → 1. Before: S, START, then Close. After: ▶ TODAY'S PLAN on the
  stage; 0 once SW1 starts the plan. Pedal presses are unchanged (1–3 to bank 9). The numbers are
  readable mid-song with 0 clicks, instead of only while a modal is open.
- Layout audit: board, learn, pitch, shorts, progress, studio all 0 hard / 0 soft at all 10 sizes,
  read by eye on the contact sheets. One new exemption: PROGRESS's Section buttons (`action-hidden`),
  because "Back in Black" starts with an action word ("back") and is a name, not an action.
- Full GuitarMood suite: 687 passed and 1 failed. The failure was `test_coaching.py::test_the_capture_cuts_out_a_pass`,
  a real-time capture whose first sample landed 11 ms late at load 12–31; it passes 3/3 alone and is untouched
  here. (test_foot.py is new: fixture replay into learn and back, labels
  from monkeypatched SWITCHES and a monkeypatched film bank, job words, clean run, the stage's
  numbers, plain strings).

**Conclusion.**
- Following the pedal's bank, not the preset's, is what lets the screen change with the feet.
  The router already sent the address, so this needed no mapping change and no flash.
- Window-tied type plus measure-once fitting gives 100–200 px values on laptop and desktop windows,
  and stays at 0 hard findings. The ceiling is the window, not the token: at 640x400 the stage still
  fits speed and score at 39 px.
- A strip shaped like the pedal shows all five SW6–10 states everywhere. It works because it's
  rebuilt from the state each time, so agent D's new bank 9 or film jobs relabel it without a QML
  change.

**Simulated / not measured.**
- The fixture's practice data and offscreen renders stand in for a live session. `practice_ctx`
  (looping, plan running, a take waiting) is unit-tested, not rendered.
- Readability at 2 m is inferred from px. There's no photo at distance and no owner's eye on it.
- The latency chip renders only when a bridge field is present. Agent A's measured round trip isn't
  wired in here, so the chip is hidden in every render.
- The FILM bank's strip is tested with monkeypatched `FILM_BANK` / `FILM_SWITCHES`. The real names
  come from agent D.
- No rig, no display, and nothing of the owner's touched: no GuitarMood or rig was running (pgrep at
  start).

## D97 — the rig's latency: the guitar from the raw capture port, and knobs heard while they turn (quantum 256 and an event-driven rigd loop measured, not shipped)

*Data:* `d97/`. Benches: `bench.py` (rigd at a quantum, the guitar check, a recording load),
`pc_bench.py` (Program Change → preset load, loop A/B), `knob_bench.py` (a knob turn's path to the
rig's port). Tables (`summarise.py`): `guitar-port.csv`, `xruns.csv`, `preset-switch.csv`,
`knob-path-summary.csv`, `round-trip.csv`. Raw: `runs.jsonl`, `pc-ab-1.csv`, `pc-abc-2.csv`,
`knob-path.csv`, `thermal-*.csv`, `sibling-load.log`.

**Question.** The owner asked for every latency 10× lower. The perf baseline (this session's,
2026-12-18, rigd at quantum 512) put guitar in → speakers out at ~45 ms (JP70) / ~47 ms (Boden),
a knob → heard at 0.37 s (CC) / 0.45 s (reload) and a preset switch at 85–120 ms. Four changes
might cut what the owner hears:
1. Take the guitar from the Scarlett's raw capture channel. The "Input 2" source PipeWire shows is a
   UCM split, which the baseline measured one quantum behind it.
2. Run rigd at quantum 256. D36 kept 512 because Qtractor burst xruns at 256 while OBS recorded.
3. Make knobs heard while they turn, not 350 ms after they settle.
4. Have rigd's main loop wait on the plugins' fds and timers instead of sleeping a fixed 10 ms.

**Hypothesis.**
1. The raw port carries the same signal at the same level one quantum earlier, so the round trip
   drops by 10.7 ms at 512.
2. rigd's critical path at 256 (0.30 mean / 0.46 max in the baseline) leaves room for an OBS-like
   recording load with 0 xruns.
3. A CC knob can be heard within one throttle period (30 ms). A reload knob can be heard within
   ~0.2 s of its release.
4. JUCE's message loop rides the main loop's 10 ms tick, so an event-driven loop cuts a preset
   switch by 10–30 ms.

**Method.** rigd ran from this branch as the user unit `rigd-d97`, `--silent`, on a copy of the
live config (the live `~/Music/fcb-rig/rigd/config.json` was only read) with the guitar ports that
`export.py` writes now. Nothing of the owner's was running at any start (`pgrep` checked each
time), and MIDI went only to `rigd:FCB`.
- *Guitar* (`bench.py`, each run): which port rigd linked (`pw-link -l`) and what it logged. Also
  PipeWire's reported latency at `rigd-front:in`, and 20 s of the raw port and the split recorded
  side by side in one node: their lag by cross-correlation, their level, nobody playing. One run
  named a missing raw port first (`--fallback`).
- *Quantum*: one persistent `pw-play` node played click bursts (stage lags), then the DI looped,
  into `rigd-front:in` + `rigd-bus:di`.
  - The recording load ran alongside: a second persistent `pw-record` of `rigd-bus:out_l/r` to a
    WAV (OBS's JACK source, D36), and `ffmpeg` encoding a synthetic 720p60 picture with x264
    veryfast in real time (OBS's default encoder; the owner's camera was not used).
  - `pw-top -b` gave ERR deltas and B/Q per node; temperature, clock and load came every 5 s.
  - 600 s at 256, then 300 s at 512 under the same load as a control.
- *Preset switch* (`pc_bench.py`): one binary (commit 00bedfe) with `RIGD_WAIT=sleep|event` and
  `RIGD_TIMER_MS`, modes alternating round by round.
  - Each run sent 16 Program Changes from an in-process ALSA client (no `aseqsend` spawn in the
    timing), with the DI looped.
  - TONE3000.log was polled every 0.5 ms; its lines were classified, never printed.
  - Then 20 s idle: the process CPU, and the main thread's CPU and wakeups from /proc.
- *Knobs* (`knob_bench.py`): no rig. `aseqdump` stands in for rigd's port, and GuitarMood's engine
  sends to it from temp copies of tone.csv, HISTORY and a preset. Each message's arrival was timed
  from the bridge call. The QML side (`tests/qml_knob_live.py`) times the throttle and the release.
- **Machine load: sibling agents ran test suites, offscreen GuitarMoods and video encodes the whole
  time.** Load average 10–34 on 12 threads, 77–83 °C mean and 98–100 °C peaks
  (`sibling-load.log`, `thermal-*.csv`). Every xrun number below carries that load.

**Result.**
- *The raw port* (`guitar-port.csv`):
  - rigd links `Scarlett 2i2 3rd Gen 0:capture_AUX1` into `rigd-front:in` and `rigd-bus:di`, and
    nothing else. It logs `rigd: guitar from Scarlett 2i2 3rd Gen 0:capture_AUX1`.
  - The split runs exactly 1 quantum behind the raw port: 512 samples at 512, 256 at 256.
    Correlation is 0.998–0.9995, and the level difference is 0.000–0.004 dB.
  - PipeWire's reported capture latency at `rigd-front:in` is 1 Q + Q/2 with the raw port. A
    recorder on the split reports 2 Q + Q/2, so PipeWire's own figure shows the saved quantum.
  - With the raw port named but missing, rigd logged `didn't link, trying the next`, then
    `guitar from … Input 2 … (fallback)`, and linked the split alone.
  - The in-graph stages match the baseline: front with the whammy at rest 110 samples, limiter
    64 samples.
- *Round trip* (`round-trip.csv`, computed: 1.5 Q each way as PipeWire reports, plus the measured
  stages, plus 1 ms assumed for the converters):

| quantum | guitar | before (split) | D97 (raw port) |
|---|---|---|---|
| 512 | JP70 | 45.3 ms | **34.6 ms** |
| 512 | Boden, whammy at rest | 47.3 ms | **36.6 ms** |
| 256 | JP70 | 24.0 ms | 18.6 ms |
| 256 | Boden | 26.0 ms | 20.6 ms |

- *Quantum 256 under a recording load* (`xruns.csv`). Not clean, and neither was 512 on this
  machine tonight:

| run | load avg | temp mean / max | xruns (worst rigd node) | per min | clean B/Q mean / p99 / max | OBS take |
|---|---|---|---|---|---|---|
| 256, 600 s, recording | 25.4 | 77.7 / 98 °C | 25,006 (clean) | 2,510 | 0.77 / 1.54 / 2.14 | 327 of 600 s written |
| 512, 300 s, recording | 10.9 | 81.9 / 100 °C | 670 (clean) | 135 | 0.51 / 1.05 / 1.56 | 300 of 300 s |

  - The baseline's quiet machine had 0 at both quanta over 43 s. Sibling agents' load sends the
    clean instance's B/Q over 1.0 even at 512.
  - So this run can't answer D36's question for rigd on a quiet laptop. It only shows that 256 has
    far less margin: 18× the xruns at 2.3× the load.
- *Preset switch* (`preset-switch.csv`, two A/B rounds, 24 switches per mode):
  - TONE3000 registers no fds and one 20 ms timer per instance (rigd's journal).
  - Its first log line comes 55–65 ms (median) after the Program Change in every mode. `Loaded
    preset:` comes at a median of 79.8 / 80.4 ms (sleep) against 79.2 / 82.8 ms (event).
  - Serving the timers every 5 ms: 78.2 ms, at twice the main-thread wakeups (200/s) and CPU
    (0.85 % against 0.3–0.4 %).
  - A same-preset reload (a MIX knob): 57–68 ms median in every mode.
  - The time is spent inside TONE3000, not waiting for rigd's loop.
- *Knobs* (`knob-path-summary.csv`, `tests/qml_knob_live.py`). The QML throttle lets one preview
  through every 30–31 ms while a knob moves. The release's setKnob follows the release by < 1 ms.

| path, High Cut drag of 1 s | first change at the rig's port | release → kept value at the port |
|---|---|---|
| before (350 ms settle) | 1,398 ms after the drag starts (median) | 415 ms |
| D97 (previews, kept at release) | **1.7 ms** after the first move (max 11.6) | 49 ms (max 94: tone.csv + HISTORY + the CC) |

  - 26–30 of 30 previews reach the port: newest wins, so none queue behind a slow one.
  - A MIX that reloads: tone.csv, HISTORY and the preset patch take 26 ms (median), and its Program
    Change leaves 50 ms after the release.

**Conclusion.**
1. *Hypothesis 1 confirmed.* rigd and Qtractor now take the guitar from the raw capture channel,
   found by its PipeWire properties, with the split as a logged fallback. **Guitar → speakers:
   ~45 → ~35 ms (JP70), ~47 → ~37 ms (Boden)** at 512, with no other change.
2. *Hypothesis 2 not shown.* Tonight's machine couldn't keep even 512 clean, so 256 stays off.
   The quantum is now a per-host setting (`qtractor_rig.QUANTUMS`, rigd 512, Qtractor 512), and
   `RIG_QUANTUM=256` tries it. A 10-minute 256 run with recording on a quiet laptop is the test that
   could make it the default: about −16 ms more (~19 ms).
3. *Hypothesis 3 confirmed.*
   - A High Cut drag, or a moved reverb's MIX on rigd, is heard while it turns. The previews go out
     at 30 ms intervals and are never written. **Knob → heard: ~0.37 s → ~0.03–0.05 s**: one
     throttle period at most, ~2–12 ms to the port, plus a cycle and the output buffer.
   - The release keeps the value exactly as before: one tone.csv cell, one HISTORY entry, and reset
     and undo unchanged (D92).
   - A MIX inside TONE3000 gets one reload: at the release of a drag, or 100 ms after the wheel's
     last notch (was 350 ms). **Release → heard ≈ 50 ms + ~60 ms load + output ≈ 0.12–0.14 s for a
     drag, ~0.22–0.24 s for the wheel** (was 0.40–0.45 s).
4. *Hypothesis 4 rejected.* An event-driven loop doesn't make a preset switch faster, so rigd keeps
   its 10 ms sleep. The A/B build is 00bedfe, and its code was reverted (6bcac0e).
   - The ~60 ms before TONE3000's first log line is TONE3000's own.
   - Two paths could cut it: fewer hops inside the plugin, or a warm second instance (the
     baseline's #8).
- *For the owner*:
  - Every note reaches the speakers ~10 ms sooner.
  - The High Cut and a moved reverb's MIX change under the hand as they turn.
  - A delay's MIX is heard about three times sooner after letting go.
  - `up` writes rigd's config with the new `guitar_ports` (the normal path, no flash). The next
    rig start uses the raw port, and its journal says so.
- *Round trip on the health strip*: `health.state.latency_ms` (the footer's latency chip, D99), with
  the parts in `health.state.audio.roundTrip` = `{ms, capture_ms, dsp_ms, playback_ms, converters_ms,
  quantum}`. It is read every 10 s from PipeWire's reported latency at
  the rig's own ports (`rig_host.round_trip`), plus the measured stages. The footer can show it
  (QML: agent C).

**Not measured / simulated.**
- No loopback cable, so the analogue round trip is still computed. The converters' 1 ms is assumed,
  and the device buffers are PipeWire's model (1.5 Q each way, read from the ports).
- The OBS load was simulated: a synthetic x264 encode plus a JACK-style recorder, with no camera
  and no OBS.
- Quantum 256 on a quiet machine with a recording load: not run, because sibling agents loaded the
  laptop for the whole session.
- Knobs: the rig's side after its MIDI port (the next cycle, TONE3000's reload) comes from the
  baseline and `pc_bench.py`, not from one end-to-end capture. The QML timings are offscreen.
- The raw port bypasses the "Input 2" source's software volume and mute (100 %, unmuted here). A
  volume set on that source in the desktop's mixer would no longer reach the rig.
- The smoke run used the build from before rigd's guitar change (no journal line). Its links come
  from the config's first port.

## D100 — Pedal modes and songs: LEARN and FILM banks, a Section's own sound, song-first Find, headphone cues, the CHAIN drill

**Question.** The UX audit found five things the owner has to do at the laptop or from memory:
- Bank 9 did two jobs: SW4/SW5 were TAKE/DISCARD as well as NEXT, so drilling had no switch (audit #8).
- A Section had no sound, so before practising the owner had to remember and stomp its preset (#7).
- Find found presets but not songs ("The Trooper" found nothing), and browsing the setlist or ↑/↓
  pressed that bank's SW1, which changed the sound (#4).
- What the pedal did was shown only on screen, not heard (#5).
- And market idea 6: learn a hard Section from its last bar backward (CHAIN).

Can all five be done in software (no flash, no new hardware), with fewer presses and walks, and with
cues that cost no more than playing a short file?

**Hypothesis.**
- Bank 8 was the one bank with nothing on it, so the router can map it to FILM next to LEARN, with no flash.
- A Section can carry {bank, switch, pc, name} plus an opt-in pitch, switched once at the start the
  same way a pedal press is.
- `rigs/songs.csv` (the README's song recipes as data) can feed both Find and the default sound.
- `pw-play` of a pre-rendered file should cost tens of ms of CPU, against mpv's hundreds.

**Design.**
- *Banks* (fcb_router.PRACTICE_BANKS = {9: LEARN, 8: FILM}; practice.SWITCHES, FILM_SWITCHES):
  - LEARN: SW1 play/stop (the day's first SW1 starts TODAY'S PLAN, resumes a paused one), SW2 −5 %,
    SW3 +5 %, SW4 weak spots → chain → whole, SW5 next (plan step or Section).
  - FILM: SW1 arm, then roll (stop while filming), SW2 retake, SW3 hear last, SW4 keep, SW5 next Section.
  - SW6–10 in both are the preset bank's top row, as before. `rig.verify()` asserts that 8 and 9 hold no
    preset, so no Program Change rule changes. The old action names ("practice", "record", "discard",
    "drill") still work for GuitarMood and the phone.
- *A Section's sound*: section JSON `sound` {bank, switch, pc, name} and `pitch_st`.
  - Practice calls `on_sound` once on start, on a new Section, and on each plan step, never on a
    speed, loop or hear change. The router then sends the translated press, found by PC first so a
    moved preset is still found.
  - If that preset plays already, nothing is sent: a reload would reset LEAD and DELAY.
  - GuitarMood applies the pitch live on rigd (D89). On Qtractor it only says it, because a retune
    restarts the rig.
  - STUDIO has a SOUND row: USE WHAT'S PLAYING, SUGGESTED, NO PRESET, PITCH −/+, AS TUNING.
  - `rig.suggest_sound` defaults a new Section's sound from songs.csv, then the album
    (albums/index.json), then an artist that has a single preset.
- *Find and look* (board.py, SearchPanel.qml, app.py):
  - Find indexes the 41 songs.csv rows as "recipe" hits, each with its one-line tip.
  - `loadBank` only sets a peek. `board.peek()` swaps the bank's switches into the snapshot and keeps
    what plays. Any press, or any pedal address, ends the peek.
- *Cues* (cues.py, sounds/cues/, 26 files, 664 KB):
  - The words are spoken by Piper TTS with the public-domain LJSpeech voice, and two chimes come from
    ffmpeg. They are rendered once and committed, so nothing is synthesised live.
  - Every file peaks at −20 dBFS. One `pw-play --target <the interface>` plays each, on a sequential
    queue thread.
  - Chimes from a scored pass (clean, new best) are held if the playhead is past the run-in, and
    played at the next loop wrap.
  - Only the real player sends cues: tests and the null audio output send none. `practice.py cues off`
    (or ("cues","off")) silences them.
- *CHAIN* (practice._chain_start/_chain_passed):
  - Loop bars [n−1, n−1]. Each clean pass moves the start one bar earlier and plays a rising chime.
    A pass that isn't clean waits.
  - After bar 0 comes out clean, it says "chain done" and plays the whole Section.
  - The speed trainer pauses while a chain runs. A loop set by hand ends the chain.

**Method.**
- *Behaviour*: 15 tests in `guitarmood/tests/test_pedal_modes.py` cover:
  - both banks' maps and the FILM top row;
  - SW1's plan-first start, SW4's cycle, and the chain from 24 bars to done;
  - cue gating, the off switch, and the cue files' length and level;
  - FILM arm/roll/stop, retake, keep, hear last, and next;
  - the sound asked for only once, and the router's send-unless-playing and PC lookup;
  - STUDIO's suggested and kept sound and pitch, songs.csv against the board, and peek.

  Existing tests were updated where texts and maps changed. Peek, pressSwitch and `playing_sound` were
  also driven on the real `Bridge` offscreen, with the engine's send stubbed: looking at bank 6 sent 0
  messages, and SW3 then sent 1.
- *Cue cost* (`d100/bench_cues.py`, raw rows in `d100/cues-bench.csv`):
  - Five cues ×5 runs went to a PipeWire null sink (never the interface, so nobody heard them), once
    with `pw-play` and once with mpv for comparison.
  - CPU is `getrusage(RUSAGE_CHILDREN)` per call. Latency is from the call to the first sample over
    −40 dBFS in a persistent `pw-record` of the sink's monitor (± one quantum).
  - Load average was 12–20, from four other agents' renders and benches.
- *Steps* (`d100/steps.csv`): presses, clicks and trips before and after, counted with ux-audit.md's
  method from the code paths each test drives.
- *Layout*: `tools/layout_audit.py board search search-song studio studio-section` at all 10 sizes
  (`d100/layout-summary.csv`), with the contact sheets read by eye. Two new fixtures were added:
  search-song ("trooper") and studio-section (editing a Section with a sound).

**Result.**

| cue player | n | CPU per cue, median / p90 / max | start latency, median / p90 / max | wall time over the file's length |
|---|---|---|---|---|
| pw-play (shipped) | 25 | 11.4 / 19.3 / 30.6 ms | 102 / 140 / 168 ms | 98 ms |
| mpv (for comparison) | 25 | 336 / 372 / 434 ms | 325 / 378 / 510 ms | 350 ms |

| task (pedal part) | before | after |
|---|---|---|
| learn a new song, from SAVE & PRACTICE to drilling | 11–17 presses, 1 click, 1 walk to the laptop | 10–12 presses, 0–1 click, 0 walks |
| daily practice, one song | 1–3 presses, 2 clicks, 1 walk | 2–4 presses, 0 clicks, 0 walks |
| film a Short | 1 press, 2 clicks, 1 walk | 3 presses, 0 clicks, 0 walks |
| play "The Trooper" from Find | not found by song | `/ trooper ⏎` plus its tip |
| look at bank 6 from bank 1 with ↑ | 5 sound changes | 0 sound changes |

- Layout: board, search, search-song and studio have 0 hard and 0 soft findings at all 10 sizes, and
  so do D99's learn panel and a new film-bank fixture (`tests/fixtures/fcb-film.log`, bank 8 SW1).
  D99's foot strip reads the new jobs from the router's tables, plus words added to
  `state.JOB_WORDS`:
  - LEARN reads ▶ TODAY (then ▶ ■ / PAUSE / RESUME), − 5 %, + 5 %, DRILL (then CHAIN, then WHOLE),
    and NEXT (NEXT STEP during a plan).
  - FILM reads START (● ROLL when armed, ■ STOP while filming), RETAKE, HEAR LAST, KEEP and NEXT.

  studio-section has 1 hard finding at 640x400: the CUE and FIRST NOTE grips (2 s apart) overlap on the
  whole-song waveform. That is D95's Marker, which no fixture edited before. It is listed as not
  migrated for that fixture and left to its owner. The SOUND row itself has none.
- The full suite passes (`cd guitarmood && uv run pytest -q`), and so does the layout test.

**Conclusion.**
- The bank split, the Section sound, Find, peek and the CHAIN drill are all software. `rig.py syx`
  still verifies, and no flash is needed.
- One cue costs about 11 ms of CPU in a short-lived `pw-play`, 30× less than mpv. It starts about
  0.1 s after it's asked for. That is fine for a spoken speed after a stomp, and a chime from a
  scored pass waits for the run-in anyway.
- Learning and daily practice now need no walk to the laptop. The plan, the drill and the chain are
  all on LEARN, and filming is all on FILM.

**Not measured or simulated.**
- No cue went into the owner's headphones. Its level (−20 dBFS peak against a loop at
  GUITARMOOD's mix) and whether a spoken cue masks a note are judged on paper only.
- The xruns a cue causes on a playing rig were not measured: the null sink sat outside the rig's
  graph, and another agent's rigd bench was running.
- The sound switch went through the router's `_sound` with a stub client, not a real FCB or rigd.
  The preset and the live pitch are not yet checked by ear.
- Step counts come from the code paths, not a timed session with the owner.
- The voice is LJSpeech (Piper, public domain). Re-render with `uv run cues.py render VOICE`.

## D101 — the Short opens on its hook and loops, QC checks the hook, the tab on screen, and the GPU encodes it

**Question.** D58's Short starts on the Section's first note and plays it straight, with no text on
screen. D77's QC checks sound and picture but not the first seconds, where a viewer decides to stay or
swipe. The market notes (ux/market-gaps.md, section 4 "Shorts craft", ideas 1, 2, 4 and 15) say four
things matter that GuitarMood can automate from data no editor has:
- a hook in the first seconds ([vidIQ](https://vidiq.com/blog/post/viral-video-hooks-youtube-shorts/));
- an end that loops into the start, since every replay counts as a view from 31 Mar 2025
  ([TechCrunch](https://techcrunch.com/2025/03/26/youtube-is-changing-how-youtube-shorts-views-are-counted));
- a tab strip for viewers watching without sound;
- three cuts per keeper, for title tests now and Shorts A/B tests of 3 cuts in 2027
  ([TechCrunch, Sep 2026](https://techcrunch.com/2026/09/23/youtube-adds-new-creator-tools-like-video-a-b-testing-dynamic-thumbnails-and-live-dubbing/)).

Can the render do these from the Take alone? Can QC flag a weak opening with a one-tap fix? And does
the laptop's GPU encode (perf-baseline #6) hold quality per bit, so the render gets faster for free?

**Hypothesis.**
- The DI's onsets against the Record's guitar stem pick a dense, clean 1–2 s.
- The bar grid gives a downbeat to end on, so that cutting back to the hook's own downbeat, with a
  short crossfade, jumps less in level than the Short's other downbeats.
- libass burns a legible tab inside the area YouTube's buttons leave free.
- VAAPI H.264 matches x264 per bit, several times faster.

**Method.**
- *Hook* (`render.hook_windows`, `rate_hooks`, `hook_plan`).
  - Candidate windows are whole beats closest to 1.5 s (1–2 s), starting on beat 1 or 3.
  - Score = DI onsets per second × (share of the guitar stem's onsets the DI hit within 60 ms, after
    the Take's median offset)². A window where the DI clipped scores half.
  - Windows in the Short's own first 2 s rank last, and non-overlapping ones rank first, so
    `hook_rank` 1, 2 give real alternatives.
  - The cut is the hook, then the Section. The Section starts at the bar the guitar comes in on, so a
    count-in bar is skipped. A pickup more than 2 beats into its bar starts from its own beat instead.
  - It ends on the latest downbeat that keeps the whole ≤ 59.5 s.
  - The hook is shown on the closest Angle (fretboard > picking > wide). The thumbnail is the hook's
    middle.
- *Loop* (`render.splice`). An equal-power crossfade of 50 ms sits on each join. The loop seam's is
  split: the end fades into the hook's lead-in. The splice is mastered again to −14 LUFS.
  - `loop_jump` is the level change across the seam (one beat each side), minus the median change at
    the Short's own downbeats, so a riff's natural accents don't read as a bump.
  - QC's beat check is a spectral-flux comb phase before and after the seam.
- *Hook QC* (`qc.py`, RULE 2). Each check comes with a one-tap fix: a new `render_with` fix kind, which
  merges take.json `short` options and renders again (`takes.renderWith`).

  | Check | Warn | Fail | Fix |
  |---|---|---|---|
  | First sound (within −20 dB of loud) | after 0.25 s | after 0.5 s | RENDER HOOK-FIRST |
  | Guitar heard (DI within −18 dB) | | after 2 s | RENDER HOOK-FIRST |
  | Close camera on screen | after 2 s | | RENDER HOOK-FIRST |
  | Count-in (≥2 evenly spaced clicks before the guitar, 0.2–1.5 s apart, CV < 0.15, a floor 30 dB under them) | | yes | RENDER HOOK-FIRST |
  | Loop seam (hook cuts) | level excess 3 dB, beat 30 ms | 6 dB, 60 ms | TRY ANOTHER HOOK |
  | Tab with bars not checked by ear | yes | | RENDER WITHOUT THE TAB |

  Clipping, dropouts, sync and frame checks map through the cut's segments.
- *Tab* (`render.tab_ass`). An ASS script burnt in with ffmpeg's `ass` filter.
  - Seven strings, Noto Sans Mono digits 44 px high at 1080 wide.
  - A now-line at 24 %. A note turns gold as it crosses and grey after.
  - Speed is 170–460 px/s, so a string's close notes never touch.
  - Above it, "Song · Artist" and the part. Under it, a 10 px progress bar.
  - The notes are NOTES' transcription with its corrections. Every note is drawn, and QC warns about
    bars not yet VERIFIED.
  - Safe area at 1080x1920: left 48, top 288, right 192, bottom 480 px. Measured layouts put the
    buttons ~178 px from the right and the caption ~470 px from the bottom (guides from Kapwing,
    faceless.so, nerdzap, aicarousels, revid.ai, socialync, found by web search). Google's ad template
    reserves 288 top, 48 left, 192 right
    ([universalsafezones](https://services.google.com/fh/files/misc/universalsafezones-youtube.pdf)).
  - Option `tab`: `auto` (on when NOTES has the song), `on`, `off`.
- *Encode* (`render.encoder`, `video_args`).
  - `h264_vaapi` VBR at 24 Mbps (scaled by area), maxrate 1.5x, GOP 120, on `/dev/dri/renderD128`.
  - If a VAAPI encode fails, the same render retries on x264 (`SHORTS_ENCODER=auto|vaapi|x264`,
    `SHORTS_CODEC=h264|hevc`).
  - Quality per bit (`d101/encode_quality.py` → `encode_quality.csv`) compares 20 s clips against a
    lossless reference: SSIM and VMAF (libvmaf, `vmaf_v0.6.1`), x264 medium crf18 against VAAPI at the
    same bitrate and other modes. There were two sources:
    - a real 720p60 phone clip from the owner's ~/Videos, cropped to 9:16 and scaled to 1080x1920,
      used locally only, not committed;
    - testsrc2 with noise.
- *Three cuts* (`render.py cuts TAKE_DIR`, THREE CUTS in the SHORT preview).
  - `cuts/straight.mp4`, `hook.mp4` and `tab.mp4`, with their thumbnails and three titles in
    `cuts/cuts.json`.
  - A cut equal to short.mp4 is hardlinked, not encoded again.
- *Preview.* SHORT ▸ CHECK & UPLOAD has a THE CUT row: HOOK FIRST / STRAIGHT / TAB · ON|OFF / THREE
  CUTS. It also shows a line saying what the cut is, the test cuts as tiles (▶ plays one in mpv), the
  titles, and the `render_with` buttons on QC rows.
- *Bench* (`d101/bench.py` → `bench.csv`, `checks.csv`, `frames/`).
  - D77's synthetic Take at full size: three Angles, a 32 s Section at 120 bpm, moving test patterns.
  - A made-up transcription: 111 notes, all bars VERIFIED but the last two.
  - Each case renders and checks the Take. `before` is the D58 cut on x264 (what main does).
  - Planted cases: `countin` (the first bar's guitar muted, four stick clicks in it) and `silent`
    (1.5 s of exact zeros), each rendered straight and then with QC's fix (`-fixed`).
  - Contact frames are 390 px wide (a phone's width in CSS px) with YouTube's buttons and caption
    shaded.
  - Idle priority, other agents' jobs running: load1 is in each row.

**Result.**
- *Hook and loop* (after, after#2). The hook is 4.00–5.50 s: the 16ths bars, 8 onsets/s, 0 missed.
  - The Short is 33.5 s: the hook, then the Section 0–32 s.
  - It loops at the Section's end. The seam jumps 4.8 dB, which is 2.3 dB *less* than its other
    downbeats. The beat stays within 0 ms.
  - −14.0 LUFS, −1.0 dBTP. QC is ok.
- *Planted defects.* Each is caught by its own check, and its one-tap fix clears it:

  | Case | Straight cut (D58) | With the fix (RENDER HOOK-FIRST) |
  |---|---|---|
  | countin | fail: count-in "3 clicks before the guitar", silence 0.5 s, hands at 4.0 s | ok: Section from 2.00 s (count-in bar skipped), sound and guitar at 0.00 s |
  | silent | fail: "1.50 s of near-silence before the first sound", silence 1.5 s | ok: Section from 1.50 s (the pickup's beat) |

  The bench found two bugs, both fixed and tested:
  - The count-in skip compared the downbeat against the first onset minus 50 ms, so a guitar coming
    in right on a downbeat kept the count-in bar.
  - An onset detector can't see a note struck at sample 0. `first_sound` now also takes the DI's
    first loud block.
  - The straight `countin`'s silence fail is the plant's exact digital zeros, which D77 already fails.
- *Wall time, render + QC* (s, synthetic 32 s Section; render alone in brackets):

  | Case | Run 1 | Run 2 | load1 |
  |---|---|---|---|
  | before: straight, x264 (main) | 48.6 (39.2) | 71.6 (57.2) | 10.8 / 17.0 |
  | after: hook + tab, VAAPI | 37.2 (18.3) | 32.9 (21.7) | 15.7 / 14.4 |
  | hook + tab on x264 | 53.1 (44.7) | | 14.8 |
  | straight on VAAPI | 27.6 (16.4) | | 11.2 |

  - The encoder is the whole difference. The hook search, splice, second master and tab add a few
    seconds, lost in the load's noise.
  - QC stayed 8–19 s across all cases, dominated by the load.
  - THREE CUTS (load1 8.6): 54.1 s with QC. On top of the main Short, the straight cut took 10.9 s and the
    hook cut 10.7 s. The tab cut is short.mp4 itself, hardlinked in 0.2 s.
- *Encode quality per bit* (`encode_quality.csv`, 20 s, load ~20):

  | Source | Encoder | Mbps | SSIM | VMAF | Encode s |
  |---|---|---|---|---|---|
  | phone clip | x264 medium crf18 (main) | 17.2 | 0.98496 | 81.92 | 63.3 |
  | phone clip | x264 medium, same bitrate | 17.2 | 0.98497 | 81.94 | 52.8 |
  | phone clip | h264_vaapi VBR, same bitrate | 17.7 | 0.98555 | 82.56 | 19.4 |
  | phone clip | h264_vaapi VBR 1.5x | 26.5 | 0.98669 | 84.00 | 20.0 |
  | phone clip | hevc_vaapi VBR, same bitrate | 18.1 | 0.98656 | 84.50 | 8.6 |
  | pattern | x264 medium crf18 | 24.1 | 0.91492 | 74.91 | 56.1 |
  | pattern | h264_vaapi VBR, same bitrate | 24.9 | 0.91700 | 75.17 | 16.4 |

  - VAAPI H.264 matches or beats x264 medium at the same bitrate (+0.6 VMAF on the phone clip, +0.3
    on the pattern), and encodes 3–4x faster.
  - VAAPI's ICQ mode follows the picture's bitrate like crf does, but spent 55 Mbps on the noisy
    pattern. QVBR with a 24M cap is no better than VBR.
  - VMAF min is ~13 for every encoder alike (the clip's first frame).
  - The cost is size. At its fixed 24 Mbps target, the VAAPI Short is 94–99 MB against x264 crf18's
    45–49 MB on the bench's noisy patterns.
- *Tab on a phone* (`frames/after.jpg`, 390 px wide). The strip sits above the shaded caption area
  and clear of the button column. The fret digits read at phone scale, the gold now-line notes stand
  out, and the hook's notes scroll in before the loop. The caption here is "Synth riff", the synthetic
  Record having no tags. `frames/before.jpg` is D58's straight cut for comparison.
- *GuitarMood.* The layout audit for `short` and `short-confirm` gives 0 hard and 0 soft findings at
  all 10 sizes, with the audit fixture's keeper carrying a hook cut, the three test cuts and the two
  new `render_with` warnings. I Read the contact sheets by eye.
- *Tests.* 12 new in test_render.py: defaults, hook windows and rating, the plan (count-in bar,
  pickup, 59.5 s, mid-bar end), the splice and loop, the tab layout and ASS, tab_for, a hook-cut
  render with its sync, the tab burnt in and the three cuts, the VAAPI fallback, the GPU encode.
  5 new in test_qc.py: hook levels, count-in against a drum intro, the beat jump, a silent start
  failing with RENDER HOOK-FIRST, renderWith and short_view.
  The full suite on origin/main + this: 741 passed and 1 failed. The failure was test_turns' dragged-knob
  timing, which failed under load (load1 ~15) and passed 3/3 alone.

**Conclusion.**
- The Short now opens on the Take's best 1–2 s and loops at a downbeat. Its seam jumps less than its
  own downbeats.
- QC catches a silent opening and a count-in, and RENDER HOOK-FIRST fixes both.
- When NOTES has the song, the tab rides inside YouTube's safe area.
- VAAPI is the default encoder: equal or better per bit, and the render runs about half as long.
  x264 stays as the fallback, and `cut: plain` (STRAIGHT) keeps D58's cut.

**Simulated or not measured.**
- No real Take exists yet (`~/Music/fcb-rig/shorts/` has no takes), so every render number comes from
  D77's synthetic Take and a made-up transcription.
- The hook's "most impressive" is onset density times accuracy. No viewer retention backs it yet.
  YouTube's viewed-vs-swiped numbers would, once Shorts are up (nothing was uploaded).
- The safe area comes from third-party measurements and Google's ad template, not from our own
  screenshots of the YouTube app.
- Phone legibility was judged from 390 px contact frames on the laptop, not on a phone.
- VMAF uses the 1080p TV model on portrait video. The camera source is a webcam-class 720p clip
  scaled up, not the owner's phones.
- Wall times ran at idle priority under other agents' load (load1 9–17). Pairs were interleaved, and
  the spread between runs is as large as some differences.
- The loop's level jump is measured. Whether it *sounds* seamless was not judged by ear.

## D98 — GuitarMood idles cold: a refresh only on change, a tuner that reads in half the time, a warm scorer between passes, tests in parallel

**Question.** GuitarMood ran a 33 ms refresh timer whether anything changed or not. With the rig
silent it cost 1.7 % of a core and 66 wakeups a second (perf baseline). Its tuner showed a
plucked string 0.16–0.25 s late, a pass waited 2 s for its score, and the test suite took 249 s.
Can the board sleep until something changes, and can each of these get at least twice as fast
without changing what they show?

**Hypothesis.**
- An idle board needs no timer. A press, a pedal value or a status change can wake it at once.
- The tuner waits for a whole 8192-sample window, but only B1–B2 need that much. A 4096 window
  gives every string from E2 up its first reading in half the time.
- About two thirds of a pass's score is starting Python and importing librosa, the same every pass.
- The suite is mostly waiting on offscreen QML and subprocesses, so it runs in parallel.

**Method.**
- *Idle and press* (`d98/probe.py`, `d98/run.sh`, `d98/analyze.py`, `d98/stages.py`).
  - GuitarMood ran with `GUITARMOOD_NO_RIG=1` and its state in a scratch root: `main` at #116
    against this branch, interleaved.
  - CPU and wakeups come from each thread's `/proc/.../schedstat` (CPU time and the number of
    times it was scheduled) over 20 s idle.
  - Press timing: 30 FCB presses written into the MIDI source's fifo 0.4 s apart, timed in-process
    by trace points. *write → event* is the line reaching the Bridge. *event → flush* is the
    refresh loop. *flush* is the snapshot plus QML re-binding. *flush → frame* is the render.
    *press → frame* is the first frame after the flush that drew the press.
  - Two windows. The first is `offscreen`, as the tests run. The second is a real window: Wayland
    with GPU rendering in a private headless sway (`d98/sway-headless.sh`, no outputs on the
    owner's screen), measured after a 5 s settle.
- *Tuner* (`d98/tuner_bench.py`, `d98/tuner_di.py`).
  - Synthetic plucks: 42 cases of the 7 strings, in tune and 7 c off, with and without
    inharmonicity, fed hop by hop through the real `Tuner` thread's code.
  - The JP70 DI WAVs `di-ref.wav` and `di-palm-b.wav` (the low B), compared hop by hop between the
    old and new estimators.
- *Scorer* (`d98/score_bench.py`): the owner's last 5 real passes of In the Name of God unison
  part 1 (50 s each), one-shot (`coach.py` per pass, D66) against the warm worker, 2 rounds. Both
  ran as Practice runs them: idle class, nice 19, one math thread. Batch CPU is the children's
  rusage. The worker's CPU and RSS while it waits were read from `/proc` over 10 s.
- *Tests*: the whole suite at idle class and nice 19, serial (`-n 0`) against the new default
  (`-n auto --dist loadgroup`), alternated, with load before and after each run.

**What changed.**
- `app.py` has no 33 ms tick. Setting `_dirty` or `_pedal_dirty` (any thread) emits a signal that
  arms a single-shot flush: 2 ms after a quiet spell, and at most every 33 ms in a stream.
  - The engine wakes it on the first held pedal value of a batch.
  - A flush that changed nothing on the board emits nothing, and a status patch that changes no
    value emits nothing.
  - SIGTERM/SIGINT reach Qt through a wakeup fd rather than a poll.
- Other idle wakers found by the probe:
  - FCB SETUP's switch pulse bound `running` to `parent.parent.mark`, where `parent` is the
    drawing. So all 12 switches pulsed forever, hidden too, and Qt's animation driver ticked at
    60 Hz on an idle board. Now only the switches a step marks pulse, and only while shown.
  - FILM IT's poll runs every 2 s when nothing is open, filming or handing off (was 0.5 s).
  - Health's "is the host running" scanned all of `/proc` through pathlib every second: 2.6 % of
    a core in the idle profile. It now reads one file (the pid it found) while the host runs, and
    rescans every 3 s when it doesn't. A host that stops shows at once, and one that starts
    within 3 s.
- `tuner.py`:
  - YIN runs on the last 4096 samples. Only a reading under 125 Hz (or none) uses the full 8192,
    so B1–B2 still get the long window.
  - The phase-vocoder refinement uses the window that read.
  - A new note, octave or pitched/unpitched state is sent at once. Only the same note's cents wait
    for the 1/30 s rate (they used to wait twice: the tuner's rate, then the board's tick).
- `practice_coach.py` + `coach_worker.py`: a scorer process that stays up between passes
  (JSON lines on stdin/stdout, `coach.score` in a loop).
  - It runs at idle class and nice 19 like the one-shot, blocks on its stdin while the owner plays,
    and exits after 3 idle minutes.
  - It restarts once if it died. `PRACTICE_SCORER=oneshot` brings back the old path.
- Tests:
  - pytest-xdist is a dev dependency, and `-n auto --dist loadgroup` is the default. `auto` is
    half the cores (2–8), `PYTEST_WORKERS` overrides it, and naming one test file runs in-process.
  - The render and QC tests share an xdist group. SRT ports come from a free-port fixture.
  - The 81.5 s layout-audit test is one test per migrated panel on a fixture built once per worker.
  - Four timing tests now wait on what they check rather than on fixed sleeps or spin counts:
    the capture cut, the tone-undo restart, the knob drag (order against timers, not wall time)
    and the new refresh tests.

**Result.**

Idle, 20 s, the board in PLAY (`d98/gm-idle.csv`):

| window | build | CPU, % of a core | wakeups/s, main thread | wakeups/s, all threads | frames/s | load |
|---|---|---|---|---|---|---|
| offscreen | main | 1.57–2.95 | 96–104 | 97–104 | 0.1 | 1.8–9.8 |
| offscreen | D98 | **0.20–0.35** | **4.7–5.4** | 4.8–5.5 | 0.1 | 1.8–9.8 |
| Wayland, GPU | main | 8.35–9.6 | 199–201 | 865–902 | **62** | 1.2–3.6 |
| Wayland, GPU | D98 | **0.19–0.20** | **2.1** | **3.1–4.1** | 0.1 | 1.2–3.6 |

- In a real window, `main` draws 62 frames a second at rest: FCB SETUP's hidden pulse.
- D98's offscreen wakeups left are health 1/s, the theme check 0.5/s, FILM IT 0.5/s, the vibe
  poll, and Qt's own.

Press → frame, ms, 30 presses per run, offscreen (`d98/gm-press.csv`):

| build | runs | event → flush med / p90 | flush med / p90 | press → frame med / p90 | load |
|---|---|---|---|---|---|
| main | 4 (120 presses) | 13.0 / 28.8 | 33.5 / 80.9 | 70.1 / 136.7 | 7.5 → 1.8 |
| D98 | 4 (120 presses) | **2.5 / 2.7** | 31.1 / 79.6 | 50.3 / 117.4 | 7.5 → 1.8 |
| main | last 2 (load < 4) | 16.0 / 29.3 | 26.2 / 35.4 | 58.4 / 76.5 | 3.6 → 1.8 |
| D98 | last 2 (load < 4) | **2.4 / 2.7** | 27.9 / 40.8 | **45.2 / 59.7** | 3.6 → 1.8 |

Tuner, first reading after a pluck (`d98/tuner-latency.csv`, 42 synthetic cases; `d98/tuner-di.csv`):

| | before (8192) | D98 (4096, 8192 under 125 Hz) |
|---|---|---|
| first reading, median / max | 118.7 / 161.3 ms | **76.0 / 97.3 ms** |
| B1 and E2, max | 161 ms | 76 ms |
| within 1 c, median | 204 ms | 118.7 ms |
| error, median of medians / worst median | 0.106 / 0.33 c | 0.107 / 0.42 c |
| wrong-string readings | 0 | 0 |
| hop compute, median | 0.35 ms | 0.25 ms |

- JP70 DI, `di-ref.wav`: where both read, they agree (median 0 c). D98 pitches 154 more hops and
  reads 64 ms earlier per onset (median of 37 onsets). Of the 35 hops more than 50 c apart, 31
  are D98 already on the next note and 7 are an octave apart.
- `di-palm-b.wav`, the low B: p95 difference 0.93 c, 1 hop over 50 c, read 85 ms earlier.

Scorer, real passes, load 1.7 (`d98/score-warm.csv`):

| way | pass 1 | passes 2–5 | CPU for 5 passes | scores |
|---|---|---|---|---|
| one-shot (`coach.py` per pass) | 1.14–1.16 s | 1.10–1.15 s | 5.58–5.61 s | 27.5, 66.8, 57.5, 58.0, 63.7 |
| warm worker | 1.00–1.03 s | **0.35–0.36 s** | **2.54–2.57 s** | identical |

- While it waited between passes, the worker used 0.0 s of CPU in 10 s and held 272 MB RSS, at
  SCHED_IDLE.

Tests (`d98/tests.csv`; 12 cores, other agents' renders and benches running):

| pair (alternated) | serial (`-n 0`) | parallel (default, 6 workers) | speed-up | load | result |
|---|---|---|---|---|---|
| e/f, 769 tests | 403.5 s | 77.3 s, 90.6 s | **4.5–5.2×** | 1.4–8.4 | parallel all pass; serial 1 mpv timing flake |
| b/c, 718 tests | 687.5 s | 173.0 s | 4.0× | 11.6–23.7 | all pass |
| c/d, 718 tests | 528.2 s | 124.6 s | 4.2× | 10.8–23.7 | all pass |
| a, 717 tests | 539.0 s | 274.6 s | 2.0× | 26–31 | parallel: 2 layout-audit renders at 960x1080, since re-rendered once before failing; serial: the mpv flake |

- All runs were at idle class and nice 19, so they are slower than the baseline's 249 s at normal
  priority. Even against that, the parallel suite is 3.2× faster (77 s).
- The slowest single tests are now 8–12 s (a phone stream relay, a scored practice run, a render),
  where the layout audit alone was 81.5 s.
- `test_practice.py::test_mpv_loops_the_section_at_speed_silently` failed twice, serially, under
  load. One mpv `time-pos` fell outside the A-B loop's 0.95–3.05 s. It isn't D98's and was left as
  it was.

**Conclusion.**
- An idle GuitarMood is under the 0.2 % target in a real window (0.19–0.20 %, 2 main-thread
  wakeups a second) and 0.2–0.35 % offscreen, from 1.6–9.6 %.
- The 62 fps at rest in a real window was the FCB SETUP pulse's wrong `parent`, not the refresh
  loop. It went unseen because offscreen renders only on request.
- A press reaches the flush in 2.5 ms instead of 0–33 ms. Press → frame is about 13 ms faster at
  the median and p90 in the quiet runs, but not under 20 ms: the flush itself (~28 ms of
  `rig.snapshot()` and QML re-binding the whole state) and the render (~15 ms) are what is left.
  That is the next cut, and it belongs to how the state reaches QML (one big `state` map), not to
  the loop.
- A plucked string reads in 76 ms median and 97 ms worst, from 119/161, with the same accuracy.
  The low B keeps the long window and reads the same.
- From the second pass on, a score is 0.35 s instead of 1.1 s. A session's batch uses half the
  CPU, and none while the owner plays.
- The suite is 4–5× faster in wall time than serial on the same machine (77–91 s quiet), and every flaky timing test found under load now waits
  on its condition.

**Not measured or simulated.**
- Nothing ran on the owner's rig or display. The real window was a private headless sway (GPU,
  Wayland, 60 Hz output), not Hyprland on the laptop's panel. Press timing in it was not measured.
- Presses came from a fifo in place of the FCB, and `GUITARMOOD_NO_RIG=1` means no rigd, no
  pw-top and no TONE3000 log. Health's 1/s tick and its `pw-top` reader run lighter here than on
  a live rig.
- The tuner's time on screen was not measured end to end. The table is the estimator, from the
  first sample of the pluck to the reading the thread sends. The board shows it one queued signal
  and one frame later (~16–20 ms).
- The first pass of each practice session still pays the cold start (1.0 s), and the worker holds
  ~0.27 GB while practice is on. That memory is freed after 3 idle minutes.
- Loads of 2–30 from other agents spread every number. Runs were interleaved and each table gives
  its load. The offscreen idle CPU under load (up to 3 %) is mostly scheduler noise at 20 s.
- `notes_bridge` still writes a fixed `/tmp/guitarmood-listen.wav`, which two parallel tests could
  share. No test has collided on it yet.

## D102 — TONE words heard in a fifth of a second, the stem mixer, and PLAY and TONE on the phone

**Question.** Job (f) of the UX audit, "less fizz on the Eruption lead", took V → Tune this sound →
typing → 10–25 min of Claude → A/B → Install & play (the rig restarts): 4 clicks, typing and 10–25 min.
rigs/vocab.csv already says what each tone word moves (`tone3000.py tune`), and D90/D97 showed a
preset's own Program Change re-reads its file in about 60 ms. Can a word be a button that is heard
in well under a second, with A/B, undo and reset to shipped? Can practice give the record's parts their
own levels (market gap 8) from the stems already on disk, at no cost while playing? And can the phone
do both, plus the board's switches (audit #14)?

**Hypothesis.**
- A word is a tone.csv cell write (the same cells as the CLI), a rebuild of the playing preset and its
  followers, the live file rewritten and the preset's own PC: under 250 ms, tap to heard.
- The kept stems are the Backings' own Demucs parts, so Backing − stem cancels exactly, and mixing
  is a few more `volume` inputs into mpv's `amix`.

**Method.**
- *Words* (`tone_bridge.py`, `ToneView.qml`).
  - `tone3000.tune_cells` is the CLI's tune as a pure function. `tune` now calls it, and it is
    byte-identical to the old tune over 216 cases (6 presets × 18 words × 1 and 2 steps).
  - A word: plan (cells and their plain-words diff), write the cells, HISTORY entry `tone` with its
    cells, build the affected presets, rewrite only the live files that differ, then one aseqsend
    burst (the PC and the High Cut's DAW CCs). After TONE3000 logs "Loaded preset:", the flipped toggles
    get CC 127 again.
  - The IR trim is memoised by content digest, which takes an uncached build from 18–334 ms to 19–44 ms.
  - A/B: A is the sitting's tone.csv before its first word, built in memory. tone.csv always holds B,
    and a marker file puts B back after a crash.
  - Undo through HISTORY, which writes the cells back and replays them. Reset is HEAD's cells, in one
    undoable step.
  - Each word says what it changes and why it can't ("this sound has no reverb to change").
- *Bench* (`d102/word_bench.py` → `word-latency.csv`).
  - Every word that changes something on 27-eruption (a heavy with an IR and a follower),
    12-purple-rain and 01-maiden-clean, in turn, then A/B twice each.
  - Everything ran on a temp git checkout of tone.csv and a temp live-preset folder.
  - The real aseqsend went to an aseqdump port, a stand-in for the rig's FCB port. A stand-in TONE3000
    logs "Loaded preset:" when aseqdump shows the PC.
- *Stem mixer* (`practice.py` `mix_levels`, `mix_coefs`, `mix_graph`, `StemMixer.qml`).
  - Faders: guitar (the guide's level), drums, "bass & keys" (the rest) and vocals, 0–100 % in 5 %
    steps, kept per Section in practice-state `mixes`.
  - Only guitar, drums and vocals stems are kept (studio KEEP_STEMS). So the Backing plays at the
    rest's level r, and each kept stem adds the difference (drums d − r, vocals v − r, or v over a
    no-vocals Backing).
  - A stem is an mpv input only once its coefficient is non-zero. A level change on existing inputs
    is live (`set_mix`), and a new input restarts the loop, as GUIDE does.
  - Null test (`d102/stem_null.py` → `stem-null.csv`, 60 s of each song with stems): no-guitar −
    no-guitar-no-vocals − vocals.flac.
  - CPU (`d102/mixer_cpu.py` → `mixer-cpu.csv`): practice.Mpv into --ao=null for 20 s per case, from /proc.
- *Phone* (`remote.py`, `remote.html`).
  - PLAY: the playing sound, and each bank's switches as 84 px targets, browsed with ◀ ▶. A tap is
    the Bridge's `pressAt`, the pedal's own messages.
  - TONE: the same ToneBridge, with words, A/B, undo and as-shipped.
  - MIX: the faders in the practice tab.
  - Actions are validated like the others ("press" BANK:SW, "mix" part=0–100|reset, tone_*).
  - Screenshots (`d102/phone.py`, headless Chrome at 360, 390 and 430 CSS px, 2x) come from a snapshot
    `Remote` builds from the real board and the real words for 27-eruption.
- Layout audit: new panels `tone` (the sheet) and `tone-page` (agent F's TONE mode), and `shorts`
  with the mixer, at the 10 sizes.

**Result.**
- Word → heard, our side (54 words, load average 9.3–9.6 from other agents' work):
  - planned 47 ms, built 131 ms (the build itself 65 ms), sent 157 ms, loaded 162 ms (median); range
    86–210 ms.
  - TONE3000's own re-read is D97's 57–68 ms, so tap → heard is about **0.22 s** (0.15–0.28 s).
  - A/B with both builds cached: loaded 57 ms median (40–77). One aseqsend costs 32 ms of that.
  - Every word took the reload path. No word is CC-only: every vocab word moves a TONE3000 block
    parameter, and TONE3000's CCs only switch blocks (D8). The High Cut's DAW CCs ride in the PC's
    burst.
  - The first run, before taps went ahead of the word lists, had words 2–18 waiting 450–2250 ms behind
    the re-resolve of all 18 words; the first word on each preset was heard in 173–320 ms. Now a tap goes ahead of the
    queued lists, and a running list gives way between words (that run's CSV was overwritten; its
    figures come from the console).
- Job (f):
  - Before: 4 clicks + typing + 10–25 min, and a rig restart.
  - After, in the window today: V → Tune this sound → "Faster: say it in words" → **less fizz**, 4 taps
    and about 0.22 s, with no typing and no restart. A/B is 1 more tap, and Ctrl+Z undoes it.
  - Once agent F's TONE mode mounts the page, or on the phone's TONE tab: **2 taps**, about 0.22 s.
- Stem null: residual −156.7 and −157.2 dB, i.e. −128 dB under the vocals on in-the-name-of-god. The
  stems are sample-exact. Shifted by one sample, the residual rises to −39 dB, so the stems must share
  the Backing's clock, which they do.
- Mixer CPU (mpv, load 2.5–7):

  | Case | 100 % speed | 70 % speed |
  |---|---|---|
  | Backing alone | 0.70 % | 0.75 % |
  | + guide | 0.75 % | 0.80 % |
  | + guide + drums + vocals | 1.05 % | 1.15 % |

  That is +0.35 % of one core, while playing. A live level change takes 1.2–1.3 ms over IPC.
- Layout audit: `tone` and `tone-page` 0 hard / 0 soft at all 10 sizes (score 100). `shorts` with the
  mixer is 0/0 at all 10. Every contact sheet was read by eye. The phone page fits 360–430 px: the nav
  and A/B labels shrink with the width (`clamp`), and every target is at least 60 px tall.

**Conclusion.**
- A tone word is now a button, heard in about a fifth of a second, through the same cells as
  `tone3000.py tune`. HISTORY and Ctrl+Z take it back, and A/B compares it with the sound before.
- The mixer costs a third of a percent of a core, and only while a fader is off the Backing's own mix.
- The phone plays the board and says the words.
- Agent F mounts `ToneView { page: true }` as the TONE mode (README-UI "TONE"), which makes job (f)
  2 taps in the window too.

**Simulated or not measured.**
- TONE3000's reload was not run here (D97's figure). No word was played through the owner's rig, and
  the owner's tone.csv and ~/.config/TONE3000 were never written.
- The "loaded" log line came from a stand-in. How a word sounds to the owner is not measured.
- The mixer's sound on real speakers, the phone on a real phone and Safari, and CPU on the owner's
  idle machine (load was 2.5–10 from other agents) were not measured.
- The "bass & keys" fader is the Backing minus drums (and vocals), because bass and other stems aren't
  kept.
- The phone screenshots use a stand-in snapshot (the real board and words, a made-up Section, mix and
  history).

## D103 — DOCTOR: one cause and one fix for whatever stops the sound, and one SETUP checklist

**Question.** When the sound stops or crackles, GuitarMood's evidence is scattered: 11–12 px health dots,
a footer warning, a DROPS log that explains the past with no buttons, "Close the window to quit" on a
failed start, and README's "When something's off" table for the rest (UX audit #11, F13). Setup lives in
six places (audit #13, F14). Can everything health.py, silence.py, drops.py, the engine, the router and
the rig's journal know become at most one headline cause and one fix, with a button where software can
do it, named fast enough to matter mid-song? And can setup become one ordered list that ticks itself?

**Hypothesis.** A pure rule list over one dict of facts, ordered like README's no-sound checklist (rig
down → interface gone → guitar not linked → input muted → tuner mute → EXP B → stuck silence → pedal →
crackles and their causes → the rest), names the right cause for every fault it has a fact for, with no
false alarm when nothing is wrong. Fast facts (engine, board, health) are named within one 1 s tick;
facts that need a subprocess (pw-link, pw-dump, sysfs, journalctl) within their read interval.

**Method.**
- `guitarmood/src/guitarmood/doctor.py`: `diagnose(facts)` → level (ok / warn / stop), cause, headline, fix,
  action, every finding, "what I checked" and the signal chain (GUITAR → INPUT → RIG → TUNER → VOLUME → OUT).
  Readers turn `pw-link -l`, `pw-dump` and the rig's journal into facts (`link_state`, `capture_state`,
  `journal_clue`: "rigd found no guitar port to link", "rigd crashed", …).
- `doctor_bridge.py` (QML `doctor`): fast facts every second from the engine status, the board (tuner, EXP B)
  and `Health.state` + the new `Health.vitals()` (CPU, quantum, the silence taps' levels, which `silence.Tap`
  now keeps for 10 s); slow facts in a thread every 5 s (2 s while the doctor is open, at once on CHECK AGAIN).
  Fixes: restart the rig (the vibe-install restart, back on the playing sound, without the git pull), re-link
  the ports (the links rigd makes at start, made again, nothing unlinked), open the guitar input (`wpctl`
  unmute + 100 %), tuner off, reconnect the pedal (the engine's router loop makes a fresh router), put the
  buffer back / raise it (`pw-metadata clock.force-quantum`), load the preset again.
- QML: `DoctorView` (page or sheet), `DoctorSheet`, `DoctorBanner` (stage-size, over every page, ✕ hides it
  until the cause changes), `DoctorLight` (the status light for agent F's stage bar), `HelpLayer` (one line in
  Main.qml, above the start/stop overlay, so a failed start gets RESTART THE RIG). DROPS & CUTS opens with the
  doctor's verdict. README-UI.md documents the root APIs.
- SETUP: `onboarding.py` grows to 14 steps in four groups (TO PLAY: real-time audio from `RLIMIT_RTPRIO`, the
  interface from sysfs, the pedal, the guitar, a sound check the doctor ticks when it hears the guitar in and
  the rig out; TO LEARN; TO FILM: cameras from angles.json, the kept Take, YouTube from its saved sign-in, the
  phone; MORE: TONE3000, whose file is only asked whether it holds a token). `SetupView` shows one step per
  screen (why, live status, how, its button, SKIP / BACK / NEXT) beside the checklist with room;
  `GetStartedPanel` is it as the SETUP sheet. A new install (never saw SETUP, no pedal, guitar or song) lands
  there once.
- Confusion bench (`experiments/d103/bench.py`): 32 SIMULATED scenarios
  (`guitarmood/tests/fixtures/doctor_scenarios.json`): 29 faults, 3 with nothing wrong (playing, a quiet room,
  a silent input nobody asked about), each with the cause and fix it should get and what the old screen said
  (code reading of Main.qml's footer, the health strip and DROPS: named / a symptom only / nothing). Then
  time to diagnosis: a live `Doctor` on its real timers with stub health, board and slow facts; 7 faults
  injected at a random phase, 4 reps each, the doctor closed and open (56 runs).
- The real machine, read only (no rig running): `gather_slow` on this laptop.
- Machine: load average 2.6–4.8 (other agents' tests and renders running); the bench under `nice -n 19`.

**Result.**

| | before | after |
|---|---|---|
| faults whose cause was named on screen | 11 of 29 (6 more as a symptom only: "5 dropouts in the last minute") | 29 of 29 right cause (`confusion.csv`, `matrix.csv`: diagonal) |
| faults with a one-tap fix | 0 | 16 of 29, every one the expected fix (32 of 32 right incl. "no button") |
| false alarms on the 3 healthy scenarios | – | 0 |
| a stage banner (stop level) | – | 13 scenarios: rig failed/stopped, interface gone, ports unlinked, input muted or down, EXP B at the heel while playing, a stuck silence |
| time to name, fast facts (engine, board, health) | the footer's 1 s tick | median 515 ms, max 996 ms closed; 468 / 998 ms open (32 runs) |
| time to name, slow facts (pw-link, sysfs, pw-dump) | not named | median 2.9 s, max 5.2 s closed; median 1.2 s, max 2.3 s open (24 runs) |
| `diagnose()` cost | – | 7 µs a call; a slow read 11 ms (rig off) to 24 ms (rig path) on this laptop |

The real laptop, read only: the Scarlett 2i2 found on USB, its Input 2 in PipeWire unmuted at 100 %, the rig's
ports unlinked (no rig running: the doctor reads links only while the rig runs), no journal telltale.

First run (`firstrun.csv`, code reading, the audit's method): setup was in 6 places, with 8 steps known in
the app (7 ticked from disk). It is 1 list of 14 steps, all 14 ticked from the machine, 12 with a button to
the panel that does it, and real-time audio, the interface and the sound check are in the app for the first
time. The clicks to reach one item from the board don't fall (cameras: S → CAMERAS = 2 before; ? → the row →
CAMERAS = 3 after): the gain is one ordered place, live ticks, skipping, and the first launch landing there.

Layout audit (all 10 sizes): doctor, doctor-stop (the board under the banner), getstarted (SETUP), drops and
board: 0 hard, 0 soft. The lint learnt that an opaque strip drawn across a subject's full width or height
hides what's under it (the banner over the board), which only removes findings.

**Conclusion.** The doctor names every simulated fault with its fix and stays quiet when nothing's wrong;
anything on the board, the engine or the health strip is named within a second, the rest within the slow
read (2 s while the doctor is open). It ships. SETUP is one list that ticks itself and opens on a new install.

**Simulated / not measured.** Every fault here is simulated facts, not a broken rig: no cable was pulled, no
port unlinked, and no fix ran on the real rig (the fixes are tested against stubs; restart, re-link, wpctl and
pw-metadata are unmeasured live). The scenarios were written by the same agent that wrote the rules, so 32 of
32 shows the rules do what they say, not how often real faults look like these; the owner's next real
no-sound or crackle is the real test (the doctor's headline and `journalctl --user -u rigd` side by side).
The silence taps' levels (the GUITAR and OUT meters, "playing", the sound check) need GUITARMOOD_SILENCE on and
the rig running: unmeasured live. The "before" column is code reading, not the owner. Time to read the banner
at 2 m is not measured (the audit's photo test). DROPS and SETUP close as they open the doctor, but the banner's WHAT I
CHECKED over another open panel leaves two Escape shortcuts enabled (neither fires): Close still works.

## D104 — DONE FOR TODAY: the rig stops, GuitarMood stays, the queue finishes, a recap; mock takes, practice guards, a tab a phone can read

**Question.** Four things from the GuitarMood rethink (ux-audit.md item 10, market-gaps.md ideas 3 and 16, D101's follow-up):
- Renders, Backings and QC run only while the rig is closed (D57, D58), and closing the rig meant
  quitting GuitarMood (ux-audit F12). Filming and uploading a Short took 9–10 clicks and a restart. The
  owner's rule is no heavy compute while they practise or record, so the jobs have to wait. Can one
  action stop the rig, keep the app, finish the queue with its progress shown, and end on a recap?
- Practice scores and camera scores differ (the "red light" effect). Can TODAY'S PLAN rehearse it with
  a mock take scored under the take rule, and can PROGRESS chart the gap per Section?
- Can the plan warn on sudden jumps in practice minutes, and ease back in after days off, without
  getting in the way?
- D101's tab drew 7 strings of 44 px digits at 1080 wide. Do they read on a phone?

**Hypothesis.**
- A pedal gesture that can't happen by accident is the tuner (SW10) tapped 3 times within 2 s. The FCB
  sends on press only, so there's no hold to use. It ends muted, where a session ends anyway.
- If GuitarMood tells the waiting worker the rig closed, the queue starts at once instead of at its next
  5 s poll.
- Drawing only the strings a passage uses, with bigger digits, an opaque plate and fewer bars at a
  time, at least doubles the digit height at 390 px while staying inside YouTube's safe area.

**Method.**
- *DONE FOR TODAY* (session.py, pure; session_bridge.py, Qt; SessionRecap.qml).
  - Three ways in:
    - a DONE FOR TODAY button where a session ends: TODAY'S PLAN done or stopped, FILM IT's
      keeper kept, a SHORT whose render waits;
    - the tuner tapped 3x within 2 s, which arms a 5 s countdown that any press, KEEP PLAYING or Esc
      cancels;
    - `session.done()` from the shell.
  - Steps:
    - The UI's part runs first: the tuner off, a calibration cancelled, a Short's playback stopped.
    - `Engine.stop()` runs off the UI thread.
    - The engine is now `down` and can `restart()`. A second stop when the window closes is a no-op.
    - `studio.wake()` touches `backing-queue/.wake`, and `studio.nap()` (the worker's rig wait and
      `pausable`'s frozen-job check) returns at once on it. A running job's end is seen at once too:
      `proc.wait`, not the 2 s check.
    - The sheet shows the queue (one bar for all jobs, one per job) and today's practice. Once the queue
      is empty, the recap shows:
      - minutes, passes, clean passes, speed gains (best clean before today → today);
      - Sections practised, takes kept, the camera gap;
      - the load guard;
      - each keeper with a rendered Short not yet uploaded, with its QC in a word, OPEN and
        UPLOAD (PRIVATE) (UPLOAD ANYWAY when QC asks first: takes_bridge's own rule);
      - tomorrow's plan, `plan.build` for tomorrow.
  - PLAY AGAIN or any FCB press (an `aseqdump` on the FCB port while the rig is off) restarts the
    rig. A preset press is replayed once it's live. The queue pauses by itself (D57).
- *Mock take.* TODAY'S PLAN's take step is now MOCK TAKE: one pass at the best clean speed, trainer
  off, the REC light on LEARN's stage. Its first whole pass is logged with `take: "mock"`, and FILM
  IT's Takes with `take: "film"`. `progress.take_gap` works per day with takes: the takes' median at
  their usual speed against the median of practice passes at that speed over 14 days. PROGRESS
  charts it per Section as a CAMERA GAP tile and chart.
- *Guards* (`plan.py`).
  - EASE BACK IN: after 3+ days off, an optional step (NEXT skips it) before the warm-up, 10 %
    slower, 3 min.
  - `load_guard` warns in the plan card, PROGRESS and the recap, never blocking:
    - the week: last 7 days against the 21 before, once there's 3 weeks of history, ≥60 min and ≥1.5x;
    - the day: today against the median played day of the last 28, ≥45 min and ≥2x.
- *Tab* (`render.tab_strings`, `tab_layout`, `tab_speed`, `tab_ass`).
  - Lines only for the string span the notes use, at least 4.
  - Digits 92 px (was 44) with a 2 px outline on an opaque box.
  - 3 px string lines, a 93 % opaque plate.
  - The now-line under the digits, at 22 %.
  - About 1.25 bars on the strip, at 220–760 px/s (D101's no-touch rule still holds).
  - Caption 64 px.
- *Benches.*
  - `d104/tab_legibility.py` → `tab_legibility.csv`. It renders D101's tab (render.py at 4e7c883)
    and this one on a 4-string riff and a 7-string run, at 1080 and scaled to 390 px. It measures the
    ink height of a probe "8" 0.6 s ahead of the now-line (pixels over 75 % of the box's max).
  - `d104/tab_bench.py` re-runs D101's bench with this tab → `bench.csv`, `checks.csv`,
    `frames/after.jpg`, 390 px wide.
  - `d104/done_timing.py` → `done_timing.csv`, 8 trials per case. The real `studio.worker` works a
    temp queue of two synthetic 3 s jobs ("Demucs" = `sleep 3` through `pausable`) while the rig flag
    is live. "Done" comes at a random phase of the 5 s poll.
    - before: D101's studio.py (`git show 4e7c883`), with no recap.
    - after: the Session bridge with real Qt timers.
  - `job_e.csv`: ux-audit.md's job (e), "film and upload", counted step by step.
  - The layout audit adds two panels: `done-finishing` (a simulated queue, `GUITARMOOD_SESSION_JOBS`)
    and `done-recap`. The fixture log gains today's passes and four takes (VERSION 7).

**Result.**
- *Done → queue finished → recap* (`done_timing.csv`; 6 s of compute):

  | Case | Overhead over compute, median (max) | Recap shown after "done", median (max) |
  |---|---|---|
  | before (D101 worker; owner had quit GuitarMood) | 4.6 s (6.6) | none: GuitarMood was closed |
  | after (wake, `proc.wait`, the bridge) | 0.18 s (0.23) | 6.9 s (7.2), 0.7 s after the last job |

  The recap's 0.7 s is the bridge's 1 s poll plus building the recap off the UI thread. Before, the
  owner also had to reopen GuitarMood to see the result.
- *Job (e) film and upload* (`job_e.csv`):
  - before: 9–10 clicks, 1 restart, 1 external app;
  - after: 2–3 clicks (1–2 with the tuner gesture), 3 pedal presses, 0 restarts, 1 external app
    (going public is still YouTube's: uploads stay private, D58).
- *Tab digits* (`tab_legibility.csv`, ink height of the probe "8"; all strips inside the safe area):

  | Case | Font at 1080 | Digit at 1080 | Digit at 390 | Strings | Strip top at 1080 | Strip shows |
  |---|---|---|---|---|---|---|
  | before (D101) | 44 px | 19 px | 7 px | 7 | 1098 | 4.9 s |
  | after, 4-string riff | 92 px | 41 px | 15 px | 4 | 1040 | 2.9 s |
  | after, 7-string run | 92 px | 41 px | 15 px | 7 | 746 | 2.9 s |

  - Digits are 2.2x taller at both sizes.
  - A 7-string passage costs height: its strip reaches 746 px, still under the 288 px top margin.
  - By eye at native 390 px, the digits read on the plate over D101's moving colour bars.
- *D101's checks again* (`checks.csv`, `frames/after.jpg`). All 26 checks have the same levels as
  D101's `after`: QC ok, only the expected "tab isn't all checked" warning, hook 4.02–5.52 s, 0
  missed, −14.1 LUFS, −1.0 dBTP, seam 2.5 dB under its downbeats.
  - Cost: the bench's dense synthetic 16ths scroll at the 760 px/s cap (D101: 460), because bigger
    digits need more room not to touch. A dense run shows about 1 s ahead of the now-line at full
    speed.
  - Render 38.6 s and QC 13.2 s at load1 4.6, the same range as D101.
- *Layout audit.* 0 hard and 0 soft findings for done-finishing, done-recap, progress and plan at all
  10 sizes, and for learn, film, short and takes at the 4 quick sizes. I Read every contact sheet, plus a
  1200x3000 PROGRESS render for the CAMERA GAP chart.
- *Tests.* 16 new in test_session.py:
  - the mock step and its log tag;
  - take_gap and the take tag read back;
  - ease-in after 3+ days off but not 2 or after playing today;
  - load_guard's week and day warnings, quiet on steady practice and short histories;
  - the gesture's window;
  - jobs_view and the recap (gains, gap, Shorts that ask before upload, tomorrow);
  - the bridge's phases with a fake rig (done → finishing → recap → PLAY AGAIN → idle) and the
    countdown a press cancels;
  - nap() woken early;
  - the engine's single stop and its restart;
  - tab_strings, tab_layout inside the safe area, and tab_speed.

  The full suite on D101 + this: 757 passed and 1 failed. The failure was test_layout_audit's learn and
  film-bank at 640x400: the owner's rigd and GuitarMood started mid-run, and the board's live health chips
  (AUDIO, USB, PRESET, LATENCY) overflowed the status bar. The same panels gave 0/0 before the rig came
  up. After rebasing on D103, the affected files (session, plan, studio, progress, filming, state, the tab
  tests: 130) pass and the new views still audit 0/0.
  test_plan's three "yesterday" fixtures had passes dated 2026-12-09. Against the real date, those now
  read as days off and inserted EASE BACK IN, so they're dated yesterday now.

**Conclusion.**
- DONE FOR TODAY makes "stop practising" one action. It's a button where a session ends, or the tuner
  tapped three times. Nothing heavy runs while the owner plays.
- The queue starts within a fraction of a second of the rig closing and shows its progress. The recap
  lands about 0.7 s after the last job, with each Short's UPLOAD (PRIVATE) one click away.
- Filming and uploading goes from 9–10 clicks and a restart to 2–3 clicks and none.
- Mock takes give the camera gap a number per Section, and the guards are words, never blocks.
- The tab's digits are 2.2x taller and stay inside the safe area. Dense passages scroll faster.

**Simulated or not measured.**
- Done timing is synthetic: `sleep` jobs and a rig flag. rigd's own shutdown (Engine.stop: save,
  `qr.down`) and its restart time are not in the numbers. No rig was started: the owner's could have
  been in use.
- The tuner gesture and the pedal's wake-up press were tested with fake events, not on the FCB.
- No real Take, upload or QC verdict exists. The recap's Shorts are the audit fixture's.
- A mock take is a pass scored under the take rule with the trainer off. Whether the REC light and the
  "it counts" framing stress the owner like filming does is not measured yet. Its first data will be
  the owner's own camera gap.
- No new headphone cue for the countdown or the mock take: there is no TTS on this machine.
- The guards' thresholds (3 days, 1.5x a week, 2x a day) come from general load-management practice,
  not from the owner's data. Pass seconds undercount time played (only scored passes count).
- Tab legibility was judged on 390 px frames on the laptop, not on a phone. The 760 px/s cap's reading
  speed was not tried on a viewer.

## D105 — GuitarMood's shell: four modes on one bar (PLAY · LEARN · FILM · TONE), pages instead of stacked panels

**Question.** GuitarMood had grown ~20 overlays, each with its own open flag and its own Esc: any number could
be up at once over the board, and the pedal's LEARN and FILM banks (D99, D100) changed only part of the screen
(UX audit, items 12 and 15: "modal soup", "where am I?"). Can one structure replace them: a mode bar that is
always on screen, the pedal's bank picking the mode, each mode's places as pages that replace each other, a few
sheets over the page, and one Esc that goes back one level, while every panel still fits every window size
and a mode switch shows within a frame or two?

**Hypothesis.** Four modes cover every job in the audit's walk-throughs (§4: a–h): PLAY (the board), LEARN (a
home at the laptop, the practice stage while the pedal is in LEARN's bank or a loop plays), FILM (FILM IT's
pre-flight, then the Takes and the Short), TONE (the sound's tools). Everything a mode owns becomes a page in a
slot between the bar and the foot strip; only the quick things stay sheets (search, history, guitars, pitch,
setlist, plan, phone, recap, the doctor). The stack an owner can build falls from ~20 to one page plus a sheet
or two, and Esc needs one rule. The pages cost no more than the overlays to show.

**Method.**
- `ModeBar.qml`: the status light (D103's `DoctorLight` and the rig's word), four tabs (the one on screen filled
  in its mode's colour with a bar under it; "● PEDAL · bank N" on the tab the pedal is in when the screen is
  elsewhere), FIND, the guitar, SETUP (with D103's checklist count). The mode follows `rig.state.mode`
  (state.py, from the router's LEARN and FILM banks, now also `rig.state.modeBanks`), so nothing in QML names a
  bank. A tab click changes the screen only.
- `Main.qml` rewritten around `win.mode`, `win.trail` (the page stack) and `win.open(name)`; `win.homeOf` says
  which mode owns a page. `UiModal { page: true }` fills the slot, with no scrim, and its Close reads Back.
  One Esc (`win.back()`: the top sheet, else one page, else LEARN's stage back to its home), standing down while
  D103's DOCTOR sheet is up so HelpLayer's own Esc closes it (two enabled Escapes cancel out in Qt).
- `LearnHome.qml`: today's plan with START, the next step from the PIPELINE, the current Section with ▶ PRACTISE,
  the Sections, the songs with their next action, PROGRESS's streak and week. The stage takes over by itself
  while practising; the tab sits beside it on a page 1500 dp wide or more. A **highway slot** (wave 4) loads
  `HighwayView.qml` over the stage while a loop plays, when the file is there.
- FILM: the pedal into bank 8 (or the FILM tab) opens FILM IT's pre-flight; a step bar leads to TAKES & THE SHORT.
  TONE: ToneView (D102, wip) when its file is there, else the pedalboard over VIBE. SETUP: a page whose body is
  D103's `SetupView`, with HISTORY, PITCH SHIFT and DOCTOR in its footer and every key listed.
- app.py: `views()` (which optional views exist), `GUITARMOOD_PANEL=name` routed through `win.open`.
- Layout audit: four new fixtures (learn-home, tone, setup, board-chips); the lint treats the last visible page
  as the panel for its action/close rules. The audit is now hermetic: `GUITARMOOD_HEALTH_STATE` gives health
  (and so the doctor) a fixed state, so a rig running on the laptop can't change a render. `board-chips` has
  every health part warning at once with the longest words (the bug that made test_layout_audit fail on main
  while the owner played).
- Mode tests (`tests/qml_modes.py`): the real app offscreen on the fixture tree; the pedal's bank changes from
  the FCB fixture logs (gated, so nothing depends on timing) and clicks on the tabs, the status light and SETUP,
  and keys (Esc, Ctrl+2, Ctrl+4, S).
- Measures: `overlays.py` (code reading: what can be up at once, before and after); `jobs.csv` (the audit's §4
  method, clicks/keys · presses · trips, for the steps this change touches); `bench_switch.py` (time from setting
  the place to the first whole frame, `grabWindow`, 1280x800, before = main at 4e7c883 run from a `git archive`,
  after = this branch, interleaved runs, N per switch below).
- Machine: load average 5–9 (other agents' renders and tests); everything at `nice -n 19`, `chrt -i 0`.

**Result.**

| | before (main) | after |
|---|---|---|
| overlays that open on their own flag (can stack) | 17 (16 flags + FILM IT), 18 with D103's doctor | 9 (7 sheet flags, the doctor, D104's DONE FOR TODAY) |
| pages (one at a time) | 0 | 15 (4 mode roots + 11 pages) |
| the most that can be up at once | 22 (`overlays.csv`) | 12 (one page + those 9 + the Short and its confirm) |
| Escape shortcuts | 16 | 3 (Main's, the doctor's, DONE FOR TODAY's; never two enabled at once) |
| FILM bank: the pre-flight on screen | 2 clicks at the laptop (S, FILM IT) + a trip | 0: bank 8 brings it up |
| tab and score together while practising | N (the score hidden) + a trip | 0 on a page ≥ 1500 dp wide |
| the plan, started at the laptop, on screen | SHORTS kept open, else toasts | the stage takes over by itself |
| other §4 steps (a, b, d, f, g, h) | | same counts (`jobs.csv`): one place each, a bar target instead of a footer chip |

Time to the first whole frame of a switch (`switch.csv`, ms, median / p90, 12 each, interleaved runs at load
average ~6; before = main at 4e7c883, after = this branch before the D103 rebase):

| switch | before (an overlay over the board) | after (a page) |
|---|---|---|
| PLAY → LEARN | 12.8 / 23.2 | 7.6 / 12.7 |
| LEARN → PLAY | 9.4 / 14.9 | 13.1 / 19.3 |
| PLAY → FILM | 12.8 / 22.4 | 16.2 / 22.8 |
| FILM → PLAY | 7.9 / 12.4 | 14.3 / 22.6 |
| PLAY → TONE | 14.7 / 26.8 | 26.9 / 43.5 |
| TONE → PLAY | 8.5 / 10.8 | 15.5 / 23.0 |
| nothing changed (the floor) | 1.1 / 4.7 | 1.0 / 4.5 |

The first version was much slower (`switch-resized-strip.csv`: PLAY → LEARN 69 ms, → TONE 121 ms median): the foot
strip shrank to three quarters on the hand pages, and re-fitting its stage-size words (Text `Fit`) cost 50–100 ms
a switch. FILM, the one mode that kept the full strip, cost the same as before, which pointed at it. The strip now
keeps one height everywhere it shows (hidden on a short window's hand pages), LEARN's home re-reads the songs and
progress after its first frame, and TONE's pedalboard stays loaded after the first visit. Every switch is now
within two 60 Hz frames at the median; going back to PLAY costs ~5 ms more than closing an overlay did (the
board is laid out again, where an overlay left it untouched), and TONE ~12 ms more (a second pedalboard).

Layout audit, all 10 sizes, every panel (33 panels incl. learn-home, tone, setup): 0 hard, 0 soft, after two fixes the full run found: the
banner line was 26 px tall (a soft small target, on screen only while the laptop's live health warned: why the
audit is hermetic now), and SetupView's checklist rows needed the list-row opt-out (`action-hidden`) inside the
shorter SETUP page at 1920x540. Those panels re-run at all 10 sizes: 0 / 0. FILM's pre-flight at 640x400 needed
the room of a short window: there the foot strip gives way to it (its footer names SW4 START). The contact sheets
(read by eye): the tab on screen is filled in its colour with a bar under it, the pedal's tab carries "● PEDAL"
when the screen is elsewhere, and LEARN's home shows today's plan and START above the fold at every size.

**Conclusion.** One bar and one stack replace the overlays: what can be up at once falls from 22 to 12 (one
page and the quick sheets), Esc has one rule, the pedal's LEARN and FILM banks bring their whole screen with them
(the FILM bank's pre-flight needs no trip to the laptop), and a switch shows within two frames. It ships. The
real gains in clicks are where the pedal now drives the screen (FILM's pre-flight, the stage while a plan runs,
the tab beside the score); the other jobs keep their counts and gain one obvious place on the bar.

**Simulated / not measured.** The click counts are code reading (the audit's method), not the owner at the rig.
The switch bench is offscreen (software rendering, `grabWindow`), not the laptop's GPU on a real window; under
other agents' load, so the medians matter more than the tails. The FILM bank and LEARN bank flips are tested
with the FCB fixture logs, not the pedal. ToneView (D102), SessionRecap and HighwayView aren't on main yet: their
mounts are tested only by `views()` and the fallbacks render; each mounts when its file lands. Readability from
2 m (the tab's fill, the "● PEDAL" caption) was judged from contact sheets, not a photo at the pedal.
The switch bench's "after" is this branch before its rebase onto D103 (the doctor's light and sheet added since);
the full audit matrix on the hermetic fixtures (with board-chips) and the full suite after that rebase waited
while the owner played (AGENTS.md: no heavy runs then): the targeted tests (modes, foot, pipeline, doctor,
onboarding: 102) passed.

## D107 — Real tabs in NOTES: Guitar Pro and MusicXML laid on the record, the song's tuning, a Guitar Pro-style staff

**Question.** The owner on NOTES: "the tab/notes are totally wrong for In the Name of God part 2 … the string
tunings are totally wrong … really hard to read … make it look more like a regular tab, similar to Guitar Pro".
NOTES only ever drew basic-pitch's guess at the guitar stem (D61: ~78 % precise, on the right pitch class at
81 % of matches), fingered on B E A D G B E whatever the record was tuned to; rigs/songs.csv's own tips say
In the Name of God, As I Am and Honor Thy Father are C standard. Can a real tab file the owner supplies be
read faithfully, laid on the record bar by bar with an error we can state, shown in the record's tuning with
an honest way to play it on the owner's seven-string, and drawn so it reads like Guitar Pro from 2 m?

**Hypothesis.** (1) The tab's onsets correlate with the stem's transcribed onsets by pitch class strongly
enough that a global fit (offset, tempo scale) plus a per-bar correction lands bars within ~30 ms of the record
even with D61's misses, octave errors and stray notes. (2) For a standard-shaped tuning the owner's strings
1–6 plus a whole-Section pitch shift reproduce the record's pitches exactly ("as recorded"), and refingering
the same pitches on B E A D G B E ("my tuning") gives the same pitches with no shift. (3) Fret digits sized
from `Ui.stage` instead of D61's 13 px chips read from 2 m.

**Method.**
- `tabs.py` (repo root, its own uv env: PyGuitarPro 0.11, numpy): reads .gp3/.gp4/.gp5 (PyGuitarPro), .gpx
  (GP6: BCFZ-decompressed BCFS holding score.gpif), .gp (GP7/8: a zip holding Content/score.gpif) and MusicXML
  (partwise, tab or plain notation, which it fingers). It keeps the tuning, capo, strings and frets, durations
  (dots, tuplets, rests, grace notes), ties, techniques (h/p, slides, bends in semitones, vibrato, P.M., let
  ring, dead notes, harmonics, tapping, accents), tempo changes, time signatures, markers, repeats and
  alternate endings. Each song keeps its tab beside the stems (`tab.json`, the file as `tab-source.<ext>`,
  `tab.settings.json`: mode, nudge, tuning, track). Never fetched from the web.
- Alignment (`tabs.align`): the repeats unrolled; an FFT cross-correlation of the tab's onsets with the stem's
  notes per pitch class over tempo scales 0.90–1.10; a per-bar offset by Viterbi (±0.6 s, 10 ms states, a
  drift penalty); then each bar moved to the median miss of its notes that found their pitch class within
  80 ms (4 rounds); bar lines snapped to a beat of the record's grid within 40 ms. Reported per bar: the
  median distance of its notes to the stem's same-pitch-class onsets (ms) and the share found.
- The bench riff (`experiments/d107/make_tab.py` → `guitarmood/tests/fixtures/d107-riff.gp5`, original, C
  standard, two tracks): a 2/4 pickup, bars 2–5 repeated, a tempo change 120 → 132, a 3/4 bar, h/p, slides,
  a full bend tied over with vibrato, P.M., a harmonic, tapping, triplets and dotted notes; 16 played bars.
- `experiments/d107/bench.py`: SIMULATED transcriptions. The riff "played" with a known warp (a 3–12 s
  lead-in, a tempo scale, a sine drift) and "heard" as basic-pitch hears a stem: attacks missed, some an
  octave out, onset jitter, stray notes, and in the +grid runs a beat grid with 10 ms jitter. Five
  conditions × 20 seeds (100–119). The drift penalty and refine rounds were chosen by a sweep on seeds 0–11
  (`sweep.csv`), so the reported runs are held out. Then the riff's frets re-read in ten named tunings and
  fingered both ways (`tuning.csv`), and the fret digit size at the audit's ten window sizes from the QML
  formulas (`digits.csv`).
- `rigs/songs.csv` gets a `tuning` column from the repo's own notes: rigs/36-train-of-thought.json and the
  songs' tips (This Dying Soul B standard (7); Honor Thy Father, As I Am and In the Name of God C standard;
  Endless Sacrifice D standard), and `record_st` −1 as Eb standard (the 7 Van Halen, Guns N' Roses, SRV and Hendrix
  rows). A song's tuning: the tab's, else the owner's choice in NOTES, else songs.csv, else E standard
  ("assumed", said so).
- NotesPanel.qml redrawn: a tab staff with the tuning's string names, fret digits knocked out of the lines,
  rhythm under the staff (stems, beams, flags, rests, dots, tuplets), bar lines and numbers, repeats and
  endings, time signatures, tempo marks, technique marks (P.M. and let-ring runs, h/p arcs, slide lines,
  bend arrows with their amount, vibrato, harmonics, tapping, accents), systems of up to 4 bars, a playback
  cursor that keeps the current bar centred, the loop shaded. AUTO is drawn on the same staff, quantised to
  the beat grid (16ths and triplets), and labelled "AUTO · guessed from the record, not a real tab", with a
  confidence per bar. D78 corrections, marks and verification keep working on both.

**Result.**

Alignment, bar starts against the known warp (`align_summary.csv`, 20 held-out runs × 16 bars each):

| condition (missed, octave, stray/10 s, tempo, drift) | median | p90 | max | ≤ 30 ms | found |
|---|---|---|---|---|---|
| clean (0, 0, 0, ×1.00, 0) | 1.6 ms | 4.0 | 9.5 | 100 % | 100 % |
| D61-like (21 %, 10 %, 6, ×1.03, ±80 ms) | 9.7 ms | 33.4 | 76.1 | 87.2 % | 78.5 % |
| D61-like + beat grid | 7.0 ms | 21.8 | 76.1 | 93.1 % | 78.5 % |
| hard (40 %, 20 %, 15, ×0.95, ±150 ms) | 25.5 ms | 105.8 | 301.6 | 56.2 % | 61.7 % |
| hard + beat grid | 13.3 ms | 105.8 | 301.6 | 64.4 % | 61.7 % |

The sweep (`sweep.csv`, seeds 0–11, D61-like): Viterbi alone with the first drift penalty (0.5) put 63 % of
bars within 30 ms (median 23.9 ms); the per-bar refine and a lighter penalty (0.06) put 93 % there (median
8.9 ms). Stronger penalties were worse, because a band's drift is real. Each bar's reported error tracks
its true error at r = 0.48 (D61-like) and 0.5 (hard), so it flags bad bars but is not a measurement of
them.

Tuning (`tuning.csv`): for all ten tunings, all 107 of the riff's notes sound the same pitch both ways:
(a) as recorded, plus the plan's shift and retune, and (b) my tuning, with no shift. The plans are:
- E standard: 0;
- Eb, D, C#, C and B standard: −1, −2, −3, −4 and −5 st on strings 1–6, the low B resting;
- Drop D: string 6 retuned to D;
- Drop C: −2 st and string 6 to D;
- B standard (7): 0;
- A standard (7): −2.

"My tuning" reaches at most fret 17. The plan picks the fewest retunes first. So C standard is −4 st on
strings 1–6, not +1 st on strings 2–7: +1 would need the G string tuned down a semitone. Tests:
`guitarmood/tests/test_tabs.py`, 19 tests: parsing all formats, repeats, the tempo map, tunings, the pitch
identity, alignment, import, the bridge's slots, a tab dropped on STUDIO, and `di`.

Fret digits (`digits.csv`, zoom 1). "Before" is from D61's formula. "After" is measured off the layout
audit's renders of the real-tab fixture. The size starts as big as `Ui.stage` asks, then:
- shrinks until one whole system fits the view;
- with vertical room to spare, the staff grows up to 1.6× taller and the digits up to 1.25×, while bars
  keep their width so each line keeps its bars.

| window | before | after (sheet) | after (LEARN page) |
|---|---|---|---|
| 640x400 | 12 px | 11 px | 11 px |
| 800x500 | 12 px | 20 px | 16 px |
| 960x1080 | 12 px | 25 px | 22 px |
| 1024x640 | 12 px | 11 px | 21 px |
| 1280x800 | 12 px | 26 px | 17 px |
| 1920x540 | 12 px | 21 px | 20 px |
| 1440x900 | 13 px | 32 px | 22 px |
| 1920x1080 | 16 px | 40 px | 28 px |
| 2560x1440 | 21 px | 50 px | 38 px |

"Sheet" is NOTES as a full-window sheet, before D105. "LEARN page" is NOTES as D105 mounts it: a page
between the mode bar and the pedal strip, so it has about a quarter less height. On that page, a page under
760 px goes compact: the banner fits on one line, the help line is hidden and the last pass shows one line.
That is how 1024x640 went from 11 to 21 px. AUTO's seven strings come out 0–3 px larger than the real tab
(the `after_px_page_auto` column), because AUTO has no banner text.

On the owner's two records (`real_records.py`, which reads their stems' notes.json read-only; only derived
numbers are kept):

- **Recorded tuning** (`records_low.csv`). Neither record has a single B1 note. As I Am's lowest note is
  C2, its most-played low note, and nothing sounds under it. In the Name of God's floor is C2 too, apart
  from 13 faint Bb1 notes (octave errors or the bass). E2 is nearly absent from both (4 and 7 notes),
  where an E-standard song would sit on it. So both records are C, as songs.csv says. This can't tell
  C standard from drop C.
- **A wrong tab** (the bench riff, which isn't in either song) still "finds" 41–47 % of its notes in
  these dense transcriptions, at a 11–21 ms reported error. Planted runs of the right tab found 80–88 %,
  so the share found is the tell. NOTES now asks "the right song and track?" under 60 %.
- **Planted** (the riff played into each record's own notes, D61-like misses and octaves, five places
  per song, the record's guitar as the clutter): all 10 were placed right, at a median bar error of
  6–16 ms and a p90 of 22–59 ms. One In the Name of God bar slipped 298 ms.

**Conclusion.** A real tab replaces the guess wherever the owner has one. It is laid on the record with a
median bar error under 10 ms against D61-like transcriptions (7 ms with the beat grid), and each bar shows
its own error so the owner can nudge by ear. The record's tuning is named on the strings. "As recorded"
(the default for a real tab) gives the record's shapes and the Section's pitch shift, and "my tuning"
gives the same pitches on B E A D G B E; both give identical pitches. On LEARN's page, fret digits are
1.7× larger at 1440x900 (22 px against 13) and 1.8× at 2560x1440. On a full-window sheet they were 2.5×.

For the live judge and the note highway, each note keeps `midi` as the record's pitch and adds `di`, what
the owner's guitar sounds at that string and fret. `di` is `midi − shift` as recorded, so the judge is
right even when no pitch shift is set (guitarmood/src/guitarmood/qml/README-UI.md). The highway (D106) draws
a real tab on the strings it is fingered on (`shown`, from string `first`). As recorded, C standard gets six
lanes c G Eb Bb F C and no AUTO TAB chip. In my tuning it gets the owner's seven
(`test_the_highway_draws_a_real_tab_on_its_own_strings_and_calls_it_no_guess`).

**Simulated / not measured.**
- The alignment numbers are simulated transcriptions of a synthetic riff, not basic-pitch on a real record:
  no Guitar Pro file of the owner's songs was on this machine, and none was fetched.
- Real records breathe differently. Long identical riffs can alias by a beat, and that would show as a large
  error on every bar.
- The "hard" runs show what a bad stem does: errors of 100–300 ms that the per-bar error flags only weakly.
- The −4 st pitch stage's latency (11–31 ms, per the experiments that measured it) and its tone on the low
  strings were not re-measured here.
- Layout audit (D93), the full hermetic run of every panel after rebasing on D105: 0 hard and 0 soft
  everywhere except `notes`, `notes-auto` and `learn`, which had 5, 4 and 6 hard. The causes were the
  page's lower height, a 4/4 sign that touched the bar's digits, and ▲ marks on the bottom string's digits.
  All three were fixed and re-run at all ten sizes, 0 hard and 0 soft, and their contact sheets were read.
  Readability at 2 m is inferred from the digit size, not tested with the owner.
- The tunings of In the Name of God and As I Am are confirmed as C from their stems' lowest notes. The
  other songs' songs.csv tunings are the repo's notes, not a listen.
- There is no real tab of the owner's songs, so no real-tab-on-real-record alignment was measured. The
  planted runs put a synthetic riff over the real clutter.

## D108 — LEARN judges every note as it's played: hit, early, late, wrong or missed within a beat

**Question.** The after-pass score (coach.py, D59/D63/D65) only speaks when a pass ends. Can each tab note of a
LEARN loop be marked hit / early / late / wrong / miss about a beat after it's played, from the guitar DI,
by the same rules, without costing the rig an xrun? Can a level choose which notes to ask for, and can wait
mode hold the record on a note until it's played right?

**Hypothesis.** coach.py's onset detector (mel spectral flux and peak picking, 22 kHz, hop 128) can run causally
block by block if its peak picker waits for its post-window (50 ms + 2 frames) and the pitch read waits
for 70 ms of the note. That decides an onset about 75 ms after it, at a few percent of one core. With
earliest-deadline matching against the tab and coach's tolerances (±60 ms to count, ±25 ms to be on time),
the live verdicts agree with the after-pass marks about as well as the after-pass marks agree with the truth.

**Method.**
- `live_judge.py` (repo root): `Detector` repeats coach's analysis causally at 48 kHz (N_FFT 2048, hop 256,
  the same mel, flux, gate (45 dB), delta, pre/post windows, and minimum gap ÷ speed). Pitch comes from its
  own YIN copy, 10–70 ms after the onset, threshold 0.25. guitar_match's YIN is left alone for the tuner.
  - `Judge` matches each onset to the earliest open note whose ±60 ms window holds it. An on-time hit
    (≤25 ms) is judged at once. Early or late is held until the window closes, and a closer onset replaces it.
  - Notes within 30 ms form one attack: any pitch class of a chord counts. An unread pitch gets the
    benefit of the doubt, as coach's pitch-unknown does.
  - A note no onset claimed is a miss when its window closes. Each note gets exactly one verdict per pass.
  - `serve` is the worker process: binary blocks on stdin, JSON onsets and a heartbeat (every 2 blocks,
    ~21 ms) on stdout. It runs at idle class (`practice_coach.quiet`).
  - `estimate_latency` cross-correlates onset trains, fits 5 candidates and centres the hits (±30 ms):
    the pass's own latency.
- Pitch and tunings (owner feedback, wave 4; D107's notes model):
  - Each note is judged against its `di`, the pitch the owner's guitar makes at its string and fret before
    the rig's pitch stage. A note without one is judged against `midi − pitch_st`.
  - A tab whose `source` isn't `"file"` (an AUTO guess) is judged on onsets only and never called wrong.
  - Heard notes guess their string on B standard with `plan.retune` applied.
- `live_levels.py`: `notes_for(tab, level)` ranks each attack. 1 = a phrase's first note (after a ≥ 1-beat
  rest) and downbeats; 2 = a bar's highest and lowest, and beat 3; 3 = on a beat; 4 = on an eighth; 5 = the rest.
  The beat grid (practice_coach.cached_grid) is used, or a grid guessed from the tab. A chord is never split.
  `next_level`: two passes ≥ 90 % move up a level, two < 60 % move down.
- `guitarmood/src/guitarmood/live_bridge.py` is the `live` context property.
  - Signals: `noteJudged(e)`, `heard(h)` and `passEnded(s)`, plus one notify signal per property
    (`runningChanged`, `passStatsChanged`, `latencyMsChanged`, `songTimeChanged`) for agent K's highway.
  - Slots: `start`, `stop`, `setWait`, `setLevel` and `setAuto`.
  - It listens through practice_coach.Capture's new listener hook. There's never a second recorder:
    without a capture it starts its own.
  - One writer thread feeds the worker. The clock thread polls mpv's time-pos every 25 ms into a robust
    song clock (pauses, loop wraps, speed).
  - `songTime` = position + capture delay × speed + latency. Until a pass calibrates, the latency is
    −(1.5 Q out + 2.5 Q capture − health's round trip, D97) × speed. After each full pass, the pass's own
    estimate (fit ≥ 0.45, ≥ 8 attacks; median of 3) is kept in `live-state.json`.
  - Wait mode pauses mpv only once a note's window has closed and the DI past it is decided. Only plucks
    after the pause count. Notes are taken in order, and the after-pass score of a paused pass is marked dirty.
  - A loop, level or Section change ends the pass as partial.
- Evaluations, at idle priority. The owner's rig was running, so nothing was benched against it.
  - `onset_agree.py`: onsets and pitch against coach.notes_of on the two JP70 DI WAVs, with the CPU per
    second of audio and the decision delay on the sample clock.
  - `planted.py`: the owner's NOTES tabs of ITNOG unison 1 and As I Am solo, synthesised (notes.synth).
    8 % of attacks each moved 40 ms early, 40 ms late, re-pitched 1–2 semitones, or left out, 3 seeds.
    Each take was judged live, and by coach (that synthesis as its stem, free latency search, marks via
    pass_marks.tab_marks) → `planted.csv`.
  - `agree_passes.py`: the owner's kept passes, live against coach on the same DI → `passes-today.csv`. The
    run before the matcher fix, on the 11 usable passes of Dec 10–18 (since rotated out of shorts/passes/),
    is `passes-1210-1218-old-matcher.csv`.
  - `tests/test_live.py` (28 tests); the `live-pass.jsonl` fixture (2 passes judged by the real judge) for FakeLive.

**Result.**
- Onsets (`onsets.csv`), live against coach.notes_of within 20 ms:

  | DI | precision | recall | median offset | pitch class agrees | read |
  |---|---|---|---|---|---|
  | di-ref | 0.929 | 0.897 | 0.5 ms | 0.887 | 68 % |
  | di-palm-b | 0.941 | 0.960 | 1.0 ms | 0.853 | 47 % (palm-muted low B reads worst) |

- Cost: 4.0–6.2 % of one core per second of audio (12 cores, load average 4.5, offline). An onset is
  decided 73–78 ms after its sample (the 70 ms pitch window plus a block).
- Planted errors (`planted.csv`, 2,859 notes): live verdicts agree with the after-pass marks on 76.8 %
  (got it or not: 80.6 %).

  | | right against the truth (ITNOG) | (As I Am) | all |
  |---|---|---|---|
  | live | 0.821 | 0.842 | 0.831 |
  | after-pass | 0.742 | 0.804 | 0.770 |
  | live, onsets only (excluding planted wrong notes) | | | 0.867 |

  - Live recall by truth (ITNOG / As I Am): hit .885/.907, early .667/.505, late .895/.856,
    wrong .642/.853, missed .500/.598.
  - A missed note is often claimed by its neighbour's onset ("wrong": 44/118 and 37/102).
  - An early note is missed when its onset merges into the previous attack (25/120 and 29/103).
  - Clean notes the synthesis leaves without an onset become misses (68 and 51).
  - The after-pass scorer calls 145 and 93 clean notes wrong (its CQT pitch).
- The owner's passes today (`passes-today.csv`, 24 passes × 4 modes): every one is unusable for pitch
  (coach pitch_ok 0.08–0.17). These are tabs drawn in B standard for records that aren't, the owner's own
  complaint that D107 answers.
  - At coach's latency, the median agreement with coach's marks is 0.686 exact, 0.795 got-it-or-not and
    0.882 played-or-missed. The live score runs 5.4 points above coach's.
  - At one fixed latency per session, or the judge's own estimate, agreement is 0.583/0.567 exact and
    0.796/0.801 played.
  - Judged on onsets only, played-or-missed agreement stays at 0.882, and exact agreement falls to 0.168
    because coach calls most notes wrong.
  - The old matcher on the 11 usable passes of Dec 10–18 agreed 0.487 exact, 0.729 got-it and 0.909
    played, with the live score at a median +0.0 against coach's (range about ±4).
- Levels (notes asked, levels 1–5): ITNOG unison 41 / 145 / 204 / 308 / 520; As I Am solo 19 / 88 / 128 / 221 / 433.

**Conclusion.**
- The live judge is shipped behind `live`: LEARN can mark every note a tenth of a second after it's played.
  It costs about 5 % of one core in an idle-class process that never touches the audio graph.
- On planted errors it is closer to the truth than the after-pass scorer (0.83 against 0.77), mostly
  because it doesn't call clean notes wrong. The two agree on 77 % of notes.
- The after-pass score stays the source of truth for PROGRESS and FILM. The match on the owner's own
  usable passes (median score difference +0.0, played agreement 0.91) is the old matcher's. The new one
  could only be checked on today's unusable passes, so no match is claimed.
- AUTO tabs are judged on timing alone until a real tab (D107) is imported: on today's passes that keeps
  played-or-missed agreement at 0.88 and stops a wrong tuning from calling every note wrong.

**Simulated / not measured.**
- **Measured in D109:** the live-rig budget. `experiments/d108/bench.py` ran twice on rigd at 512 (4 × 120 s,
  judge off/on): 0 xruns with the judge on or off, B/Q unchanged, the judge ≈ 6.5 % of one core (worker 3.7–4.5 %,
  GuitarMood's side +2.1 %). The run found two bugs in `live_bridge`, fixed there: every pass after a loop wrap
  was all misses, and a restart mid-loop missed every note before it.
- Pluck → noteJudged, measured in D109: an on-time hit 123–124 ms (median; p90 130–132, max 134), early or late
  210–220 ms. That is the bridge's own figure, whose 2.5 Q capture and 12.6 ms onset bias are modelled; the
  measured rest is ≈ 84 ms. The estimate here was ≈ 12.6 ms attack → onset (D65) + 73–78 ms decision + ≤ 10.7 ms
  capture block + ≤ 21 ms heartbeat ≈ 95–120 ms.
- mpv's output delay, measured in D109 only as far as a recorder in the graph: clicks reach it 18–23 ms *before*
  mpv's time-pos says they play. The default's +1.5 Q (+16 ms) is then ~30 ms off at the speakers (modelled). The
  first pass calibrates it away, and `LIVE_OUT_MS` overrides it.
- Wait mode's overshoot (≈ 0.15–0.2 s past the missed note before mpv pauses) comes from tests with a fake
  player, not from mpv.
- Pitch read share is 47–68 %, and an unread note is judged right, so "wrong" is under-called on palm mutes.
- Judging against `di` and the retune are unit-tested only: no DI of an imported, retuned tab exists yet.
- Planted errors are Karplus-Strong synthesis, not the guitar. Today's real passes had no usable pitch.

## D106 — LEARN's note highway: the Section's notes coming toward a line, judged live, and a card after each pass

**Question.** Agent J's live listener (wave 4) judges every tab note as it's played (hit, early, late, wrong,
miss). Can LEARN show that as a note highway a seven-string player reads from 2 m while playing (which string,
which fret, when, and how the last note went), with a results card that names the next step, at 60 fps and
with almost no CPU, while the rig plays on the same laptop?

**Hypothesis.** Yes, if nothing runs per frame in Python: the song clock moves one strip (a FrameAnimation
between `live.songTime` updates), only the gems near the line exist (a windowed ListModel slid twice a second
of song time), and Python runs once per judged note (a dict) and once per pass (the card).

**Method.**
- `guitarmood/src/guitarmood/highway.py` (pure: gems, chords, quick repeats, hand spans, bar grid, the pass's
  card and its next step), `highway_bridge.py` (the `highway` context property: the view, the levels, the
  bests per Section × speed × level in `highway.json` next to the practice state, pass boundaries from
  `live.noteJudged`), `qml/HighwayView.qml`, `qml/ResultsCard.qml`.
- The song's own tuning: a lane per string of the tab's `tuning` (6 or 7, agent L's notes model), B standard
  only when none is given; an AUTO tab says "AUTO TAB · GUESSED" in the view and on the card.
- `tests/fixtures/fake_live.py`: FakeLive, the `live` contract (noteJudged, heard, songTime, passStats,
  setWait, setLevel) replaying a judged pass log at real speed. `tests/fixtures/live-pass.json`: a SIMULATED
  dense pass (seed 104; 328 notes of 16ths at 120 bpm over 63–103 s, 85 %: 208 hit, 68 late, 3 early,
  16 wrong, 33 missed; weak bars 5, 6 and 14).
- Layout audit: fixtures `highway` (mid-pass, 9.3 s in, level 2 of 3) and `highway-results` (the card),
  in LEARN's stage through D105's `highwaySlot`, which also loads it while `highway.pinned`
  (`GUITARMOOD_HIGHWAY=1`), so a fixture shows it with no loop playing.
- Readability: font px of every fret digit on screen and the heads-up values, from the audit's probe dumps
  (in LEARN's stage today) and from the view alone filling the window (a LEARN page that gives it the stage):
  `d106/measure.py` → `readability.csv`.
- Frame times and CPU: `d106/bench_highway.py` → `perf.csv` (one process per row; FakeLive replaying the dense
  pass at real speed; frame intervals from `frameSwapped`, CPU from getrusage over the run).

**Result.**

| | before | after |
|---|---|---|
| a live view of the notes while playing | NOTES' tab (static, no judgement) and the after-pass score | the highway: a lane per string of the song's tuning, gems with the fret and technique, tails, chords, bars and beats, hand boxes, the last note in words, streak, live accuracy |
| after a pass | the score in PROGRESS | a card: accuracy, right/judged, best streak, early/late tendency, vs this Section's best at this speed and level, the 2–3 costliest bars (tap: drill), one NEXT step wired to LEARN's actions; what doesn't fit drops out, the next step never |
| Python per frame | – | none: 6.4 calls a second on the dense pass (one per judged note), one per pass (`pass_result` 0.42 ms, `lane_notes` 0.34 ms for 328 notes) |
| frames on the GPU (headless sway, OpenGL), dense replay at 30 Hz | – | 1280x800: 62.2 fps, p99 16.9 ms, max 18.9 ms, 0 over 20 ms, 25.5 % of one core; 1920x1080: 62.3 fps, p99 17.0 ms, 0 over 20 ms, 31 %; 2560x1440: 62.0 fps, p99 17.0 ms, 0 over 20 ms, 21 % |
| 10 Hz feed / reduced motion (1920x1080) | – | 62.1 fps, 1 frame over 20 ms (22.1), 22 % / 62.3 fps, 0 over 20 ms, 18 % |
| software renderer (no GPU), 1280x800 / 1920x1080 | – | 62.6 / 62.5 fps, 0 over 20 ms, 19 % of one core |
| held still (paused, waiting) | – | 0.7 % (GPU) / 0.3 % (software) of one core: Qt draws only on change |
| fret digit px in LEARN's highway slot (D105), 1280x800 / 1920x1080 / 2560x1440 | – | notes to play 24 / 33 / 45, faint ones 19 / 25 / 35; heads-up 40 / 53 / 62 |
| fret digit px, the view filling the window | – | notes to play 47 / 64 / 87, median 42 / 50 / 78 |
| the level chip (live_levels, 5 levels; FakeLive's stand-in 3) | "164 NOTES (164 GHOSTED)" | "LEVEL 2 OF 5 · PLAY 62 OF 328 NOTES" in the fixture; tested at each level |
| J's recorded judge output (`live-pass.jsonl`, 2 passes) through FakeLive | – | both passes replayed with J's own passEnded; the card shows J's 84 % (right ÷ judged), 89 of 89 judged; with no bar grid it offers no drill |
| layout audit, every panel, 10 sizes | – | 0 hard, 0 soft everywhere (`highway`, `highway-results`, `learn` included) |

`perf.csv` (the first GPU 1280x800 row ran while other agents' audits held the load at 11.6: 57 fps, 116
frames over 20 ms; the same row at load 2.2 is the one above), `readability.csv`, `audit-summary.csv`. The
full suite: 957 passed (`pytest -n 6`). 31 tests in `tests/test_highway.py`, among them: the model, pass
boundaries and bests, levels and wait, the next-step actions, tunings 6/7 and AUTO, FakeLive at real speed on a
fake clock, J's recording replayed, the highway following J's level and passEnded, the audit hook, the level
chip at levels 1–3, and the QML view driven by FakeLive (a hit, a late note, a wrong note with the pitch played,
the card and its NEXT button).

**Conclusion.** The highway holds the display's 60 fps at 1280x800, 1920x1080 and 2560x1440 on the GPU with no
frame over 20 ms on a quiet machine, uses a fifth to a third of one core while moving and under 1 % held still,
and runs no Python per frame. It ships in LEARN through D105's slot on J's live judge (D108) and its five levels.
Read from 2 m, the digits are the weak point inside the slot: 24–45 px for the notes to play, against 47–87 px
when the view fills the window, because LEARN keeps the foot strip and the tab beside it. Giving the highway
more of the page while a loop plays is the next lever.

**Simulated / not measured.** The judgements in the audit fixtures and the bench are SIMULATED (FakeLive
replaying `live-pass.json` from `fake_live.make_log`). J's recorded output replays through the same path, but
the highway hasn't been driven by J's live judge on the rig: the real cadence of songTime, real latency, and the
CPU of the judge and the highway together while the rig plays are not measured. The GPU frames are a private
headless sway on the laptop's GPU at 60 Hz, not the owner's Hyprland session or panel; the machine was shared
with other agents (load 2–12, `load1` in `perf.csv`). No sound plays from the card (practice's after-pass
score already plays the clean and new-best cues). Readability at 2 m is px only, not a photo test or the
owner's eyes.

**Follow-up (after #125).** Two things the D106 run showed, fixed in one PR.
- *One bare % on the card.* Its header read "PASS 1 · 85 % · LEVEL 2" beside the big "84 %": two scores at a
  glance (in the fixture the speed is 85 % and a pass can score 85 % too). Now the speed says so
  ("PASS 1 · AT 85 % SPEED · LEVEL 2"), the best and its difference are accuracy points ("VS YOUR BEST OF 80",
  "+5", was "(80 %)", "+5 %"), and a next step's % is the speed's ("FASTER · +5 % SPEED", "SLOWER · −5 % SPEED";
  a drill's reason "4 in 10 of what went wrong is there"). The only bare % left is the accuracy (right ÷
  judged); coach's after-pass score isn't on the card, and if it ever is it reads "AFTER-PASS SCORE n". Tests:
  every % in the rendered card's text but the big number sits in a phrase with SPEED, the heads-up row's
  accuracy is the card's, and every next step's label and reason passes the same rule.
- *Bigger gems while a loop plays.* LEARN's stage column now has the page's width while the highway is up
  (a loop plays, or pinned): NOTES' pane steps aside (TAB, N and the view's own TAB, which went nowhere before,
  open NOTES' page). Measured, that alone changed no digit: notes to play 24 / 33 / 45 px at 1280x800 /
  1920x1080 / 2560x1440 (`readability.csv` rows `highway-wide`), because a gem is sized by its lane's height
  (`gemH = 0.8 × laneH`), and the width only spreads the time axis. So the LEARN HOME row folds into the view's
  controls too (◂ HOME, Esc, where that row showed before), and the lanes take its height: **24 / 33 / 45 →
  27 / 36 / 50 px** (faint notes 19 / 25 / 35 → 21 / 28 / 39; 1024x640 17 → 20, 1440x900 27 → 30; rows
  `highway-full`). The heads-up hand grows 45 → 53 px at 1920x1080 with the wider row. The rest of the gap to
  the view alone (47 / 64 / 87) is the mode bar and the foot strip, which stay. At 1024x640 the card now fits
  in the road (the heads-up row stays on screen beside it), so its number is 67 px, was 80 as a whole-view card;
  at 1280x800 / 1920x1080 / 2560x1440 it grows 80 / 109 / 150 → 88 / 119 / 163.
- Also, since #126 (D107) the highway names a real tab's strings: it spelled them with sharps ("c G D# A# F C")
  while NOTES writes flats; it now uses NOTES' spelling (C standard "c G Eb Bb F C", chip "C F Bb Eb G C"),
  tested against `tabs.labels` through the bridge.
- Layout audit, `learn`, `learn-home`, `highway`, `highway-results` at 10 sizes: 0 hard, 0 soft (info: the foot
  strip's elisions, as before). `learn` and `learn-home` render byte-identical to main: nothing changes when
  no loop plays. Full suite: 990 passed (`pytest -n 6`).
- Not measured: the fixtures are pinned (SIMULATED pass); the layout while a real loop plays follows the same
  `win.highwayWide` but wasn't rendered with the router practising. Readability is still px, not 2 m by eye.

**Follow-up 2: the foot strip steps back while a loop plays.** With the highway up, the foot strip still took
~25 % of the window, and its labels (43 px "Wah", "TODAY" at 1280x800) were bigger than the notes to play.
That is the wrong priority while playing. Now, while the highway is up (`win.highwayWide`: a loop plays, or the
highway is pinned), `FootStrip.compact` shows one row: SW1–SW5, the switches the feet press in LEARN, plus
EXP B's readout. Each switch's number and light sit in a narrow column so its job gets the cell's height. The top
row (SW6–10's effects) becomes a line of names in the strip's head, with a lit one marked ● ("TOP ROW: Wah ·
Chorus · Boost · ● Delay · Tuner"). The strip gets half its height and the lanes get the rest.
- Measured on a freshly built audit fixture (D107's real tab, 6 strings in C standard, named "c G Eb Bb F C"),
  main → compact (`readability.csv` rows `highway-main`, `highway-compact`; `footstrip.csv`):

  | | 1280x800 | 1920x1080 | 2560x1440 |
  |---|---|---|---|
  | foot strip height px | 198 → 99 | 267 → 134 | 356 → 178 |
  | fret digits, notes to play (max) | **31 → 40** | **42 → 55** | **58 → 74** |
  | SW1–5 labels px | 43 → 37–43 | 59 → 58–62 | 81 → 77–84 |

  The switches' labels now read about as big as the gems, no longer bigger. On small windows: 1024x640 digits
  23 → 29 (labels 27–31), 800x500 14 → 21 (labels 22–31), 640x400 12 → 14 (labels 15–27).
- Correction to follow-up 1: its 27 / 36 / 50 px were measured on a stale shared fixture tree
  (`/tmp/guitarmood-audit-fixture`, built before D107: the 7-string AUTO guess). On a fresh tree, main
  measures 31 / 42 / 58. This run builds its own tree (`--root /tmp/k3-root`).
- Layout audit on `learn`, `learn-home`, `highway`, `highway-results`, `board`, `film-bank` at 10 sizes: 0 hard,
  0 soft. Info-level only: "+ 5 %" (and "− 5 %" at 640x400) are reported as elided at 640x400 and 960x1080,
  but the renders show them whole. `learn`, `learn-home` and `board` render byte-identical to main. `film-bank`'s item
  tree matches main except two live texts (free disk space and "a pass N s ago"). Test: at 1920x1080 the strip
  is under 15 % of the window, has no SW6–10 cells but has their names line, and SW1–5's labels are at least
  0.9 × the largest fret digit. Full suite: 990 passed (`pytest -n 6`).
- Not measured: a real loop playing (the fixtures pin the highway), whether the owner's feet miss the top row's
  cells while practising (the effects stay on the pedal and as names), and any reading at 2 m by eye.

## D109 — The live judge on the rig, and quantum 256 on a quiet laptop: the judge costs no xrun; 256 still does

*Data:* `d109/`. Benches: `../d108/bench.py` (the live judge on rigd, fixed and extended here) and `soak.py` (rigd at
`RIG_QUANTUM` with preset switches). Tables: `live-phases.csv`, `live-passes.csv`, `mpv-out-delay.csv`,
`soak-xruns.csv`. Raw: `live-summary.json`, `live-judged-*.csv`, `live-smoke-judged.csv`,
`live-journal-rigd-dlive.txt`, `soak-runs.jsonl`, `soak-pwtop-*.csv`, `soak-thermal-*.csv`, `soak-journal-*.txt`.

**Question.**
1. D108 owed the live judge's budget on the rig: does judging every note cost rigd an xrun or B/Q at quantum 512?
   What do the judge's CPU, pluck → judged and mpv's output delay come to?
2. D97 chose 512 (~35 ms guitar → speakers) and said 256 (~19 ms) could be the default if it ran xrun-clean, untested
   because sibling agents loaded the laptop. On a quiet laptop, with preset switches, is 256 clean?

**Hypothesis.**
1. The judge runs in an idle-class process that never touches the graph, so rigd's xruns and B/Q don't move. It costs
   about 5 % of one core (D108 offline), and an on-time hit is judged 95–120 ms after the pluck.
2. rigd's critical path at 256 (0.30 mean / 0.46 max of the cycle in D97's baseline) leaves room for 0 xruns.

**Method.** Nothing of the owner's was running at any start (`pgrep` each time); the launcher worktree, `rigs/tone.csv`,
`~/.config/TONE3000` and `~/Music/fcb-rig` were only read. MIDI went only to `rigd:FCB`, never to the pedal.
- rigd: the launcher's binary (commit 4fcbd3f = main, read only), started as `up` starts it (`systemd-run --user`,
  `PIPEWIRE_QUANTUM=Q/48000`, `rigd run CONFIG`), but `--silent` and on a copy of the live config, as D97 did. `up`
  itself wasn't used, because its `build()` would have rewritten `~/Music/fcb-rig` from this worktree, without the
  owner's uncommitted tone.csv.
- The DI: one persistent `pw-play` node played di-ref + di-palm-b (45 s) looped into `rigd-front:in` and `rigd-bus:di`.
  The guitar was unlinked. Speakers were never linked.
- The clock: with `--silent` and the guitar unlinked, nothing ties rigd to the Scarlett. A first 256 attempt ran on
  PipeWire's Dummy-Driver, so it was stopped after 30 s and not counted. Both benches now add a recorder to nowhere
  that takes the Scarlett's input 1 and `rigd-bus:out_l`. `pw-top` confirmed `alsa_input.hw_USB_0` drove rigd in
  every counted run (run 1 of the live bench by its smoke run only).
- *Live judge* (`d108/bench.py OUT 120 4`, twice): 4 × 120 s phases, the judge off, on, off, on. The real
  `live_bridge.Live` and worker listened through a `practice_coach.Capture` on the DI. A stand-in player follows the
  loop, and the DI's own onsets are the tab (263 notes).
  - Per phase: pw-top ERR deltas and B/Q for every rigd node and the driver, rigd's CPU, the worker's CPU, and this
    process's CPU (the bridge's side of GuitarMood).
  - Every noteJudged's `at − pluck_at`.
  - mpv's output delay: mpv (`--ao=jack`, as practice.py plays) clicked every 0.5 s into a recorder node only. A guard
    thread unlinked anything else. time-pos was polled every 10 ms. The probe returns click arrival (the capture's
    earliest-arrival line) − time-pos's line.
- *Bench fixes* (`d108/bench.py`):
  - The owner check no longer counts the bench itself (it runs from `guitarmood/`'s venv).
  - mpv opens its ports when it unpauses. The link guard now runs after that, for the whole probe; before, it checked
    while nothing was linked yet.
  - rigd's CPU per phase, the Scarlett clock, and the driver are added.
- *Quantum soak* (`soak.py`): `RIG_QUANTUM=256`, then 512 as control, 600 s each. A Program Change every 10 s cycled
  ten of the rig's presets (banks 0–3, `rig.py show`). Halfway between each pair, a delay or chorus CC was sent alone,
  all by `aseqsend` into `qtractor_rig.qtractor_port()`. pw-top gave ERR per minute and B/Q. Also recorded: rigd's
  CPU, temperature, clock and load every 5 s, and `Loaded preset:` lines counted in TONE3000.log (never printed).
  There was no recording load: D97's OBS stand-in was not run.
- The machine: the owner's desktop (quickshell, Steam, a browser) and no sibling test suites. Load average 1.1–2.7 on
  12 threads, 70–93 °C.

**Result.**
- *The judge on the rig at 512* (`live-phases.csv`; run 1 before the bridge fixes below, run 2 after):

  | | judge off (4 phases) | judge on (4 phases) |
  |---|---|---|
  | xruns: rigd nodes + driver | 0 | 0 |
  | B/Q mean: clean / heavy / harmony | 0.215–0.248 / 0.129–0.174 / 0.122–0.168 | 0.237–0.258 / 0.132–0.170 / 0.129–0.174 |
  | rigd CPU (% of one core) | 72.5–80.3 | 74.2–83.7 (+1.7 on its neighbours) |
  | judge worker | — | 3.66–4.48 % |
  | GuitarMood's side (run 2) | 0.88–1.01 % | 3.02–3.16 % (+2.1) |
  | chunks dropped | 0 | 0 |

  - Pluck → judged, the bridge's own `at − pluck_at`. On-time hits: median 122.6 / 124.0 ms, p90 131.6 / 130.0,
    max 133.5 / 131.8 (n = 1,320 / 1,122). Early or late, held to their window's close: median 210 / 220 ms, p90
    285 / 247.
    - `pluck_at` is the capture's arrival line less a modelled 2.5 Q (26.7 ms) and the 12.6 ms onset bias. The
      measured part, chunk arrival → judged, is ≈ 84 ms.
  - mpv (`mpv-out-delay.csv`, 4 probes at 512): clicks reached the in-graph recorder 18.3, 18.5, 22.3 and 23.0 ms
    *before* time-pos's line. time-pos jitters by 11.4 ms SD per poll; the line is the median of ~1,100 polls.
    mpv linked only `dlive-mpv:out_0 → dlive-mpvout:input_MONO`.
  - Run 1's process CPU grew from 3.5 % to 8–12 % over the run. `practice_coach.Capture` summed the lengths of every
    kept chunk on each chunk (up to ~22,500 of them at 240 s). With a running total (run 2), the judge-off phases
    cost 0.9–1.0 %. That cost was there whenever Practice scored, judge or not.
- *Two bridge bugs* (`live-smoke-judged.csv`, `live-passes.csv`):
  - **Every pass after a wrap was all misses.** A heartbeat's decided sample lags the clock poll by ≥ DECIDE_S. For
    ~0.15 s after a wrap it predates the new pass, but advanced that pass with the old stretch's position (≈ b).
    In the smoke run pass 2's 263 notes were all "miss" within 0.10 s of the wrap. Fixed: only a sample at or after a
    pass's start advances it, the same rule `_onset` uses. After the fix, passes after wraps: 95.4–98.5 %.
  - **A restart mid-loop was taken for a wrap.** `_last_pos` survived `stop()`, so a restart at an earlier position
    started a whole pass, and every note before the restart missed. Run 1's pass 5: 95 misses, all at t < 12.2 s,
    63.9 %. Fixed: `_detach` forgets the position. Run 2's pass 5 is partial at 100 %.
  - Both have tests in `tests/test_live.py` that fail before the fix. Suite: 992 passed (`pytest -n 6`).
  - Run 2's first two passes (38.8 %, then calibrated to +230 ms) are the bench's, not the judge's. The Scarlett-clock
    setup started the stand-in player's clock ~0.23 s late. It now runs first. A 2 × 60 s check of the final
    script ran on the Scarlett with 0 xruns; its one partial pass, on the −30 ms guess, scored 82.6 %.
- *Quantum soak* (`soak-xruns.csv`; both runs: 60 PCs, 59 CCs, 60 `Loaded preset:` lines, driver `alsa_input.hw_USB_0`):

  | 600 s | driver ERR | rigd nodes ERR (heavy / bus / clean) | xruns/min (driver) | critical path B/Q mean / p99 / max | B/Q max clean / heavy | rigd CPU |
  |---|---|---|---|---|---|---|
  | **256** | **19** | 15 (6 / 5 / 4) | **1.9** | 0.391 / 0.65 / 0.74 | 0.67 / 0.71 | 111.7 % |
  | 512 | 0 | 0 | 0.0 | 0.26 / 0.39 / 0.41 | 0.40 / 0.35 | 80.3 % |

  - At 256 the driver's ERR per minute ran 1, 0, 1, 1, 1, 0, 1, 13, 1: one isolated xrun in most minutes, and a burst
    of 13 in minute 8 (with rigd-heavy 6 and rigd-bus 4). pw-top's 1 s rows can't tie them to a switch, which came
    every 5 s.
  - rigd's journal logged no error at either quantum (`soak-journal-*.txt`).
  - 256 ran cooler (mean 77.3 °C, max 87) than the 512 control (77.9, max 93), so heat doesn't explain it.

**Conclusion.**
1. *Hypothesis 1 confirmed, after two fixes.* The live judge costs the rig nothing measurable at 512: 0 xruns in
   16 min, the same B/Q, rigd's CPU within its phase-to-phase spread. The judge itself costs ≈ 6.5 % of one core
   (worker ≈ 4 %, GuitarMood's side ≈ 2 %). An on-time note is judged ≈ 124 ms after the pluck, just over D108's
   estimate. Early and late notes take ≈ 0.2 s, since they wait for their window.
   - Before the fixes, the highway would have shown every pass after the first as all misses, and a pass resumed
     mid-loop as mostly misses. The bridge and Capture fixes ship with this entry.
   - mpv's time-pos runs ~20 ms *behind* what reaches the graph. The bridge's default +1.5 Q output delay therefore
     probably makes an uncalibrated first pass ~30 ms off. Calibration after the first whole pass is what absorbs
     it (on the rig it moved run 1 from the −30 ms guess to −5 ms). No default was changed.
2. *Hypothesis 2 rejected.* Quantum 256 is not clean even on a quiet laptop with no recording load: 1.9 driver
   xruns/min, isolated ones most minutes plus a burst. The 512 control was clean (0 in 10 min). rigd's worst cycle at
   256 reached 0.74 of the deadline, against D97's 0.46 baseline, and the clean instance alone peaks at 0.67. The
   default stays 512 (`qtractor_rig.QUANTUMS`), and the owner decides. The ~16 ms 256 would save needs rigd's
   per-cycle peaks cut first (TONE3000's clean instance, preset-load spikes), then a re-test with D97's recording load.

**Simulated / not measured.**
- No guitar was played. The DI entered the graph from `pw-play`, so the Scarlett's 1.5 Q capture latency in
  pluck → judged is the bridge's model. So is the 12.6 ms onset bias.
- The judge's stand-in player isn't mpv, and wait mode didn't run on the rig.
- mpv's delay was measured to an in-graph recorder, not the speakers. The ~30 ms figure at the speakers adds PipeWire's
  1.5 Q playback model and takes off ~1 Q for the recorder's own delay. A loopback cable would measure it.
- rigd ran `--silent`. The Scarlett clocked the graph, but the rig's output never went to the Scarlett sink, so the
  playback side's xruns weren't exercised.
- One 10-minute run per quantum on one afternoon. The 256 burst's cause (a preset load, the desktop, the USB) is not
  isolated. No OBS load: 256 failed without it.
- The live bench's run 1 driver comes from its smoke run's pw-top, not its own record.

## D111 — Mini-games: NOTE HUNT, POCKET and SHAPE SHIFTER, judged from the DI and played from the pedal

*Data:* `d111/`. Benches: `labels.py` (the labelled DI notes) and `bench.py` (offline detection, negatives, the
SHAPE SHIFTER and POCKET rules, and real-time rounds through the real bridge and worker). Tables: `di-labels.csv`,
`accuracy.csv`, `negatives.csv`, `shapes.csv`, `pocket.csv`, `realtime.csv`, `idle.csv`, `readability.csv`
(`measure.py`); `bench-meta.json` (times, load). Code: `guitarmood/src/guitarmood/minigames.py` (the rules, no Qt), `minigames_bridge.py` (the ear, the click,
the `games` property), `qml/MiniGamesView.qml`, `qml/MiniGameCard.qml`; sounds `sounds/cues/game-*.flac`.

**Question.** Can GuitarMood's live detection carry three short original guitar games, 60–90 s rounds with a score
and a personal best, played from the pedal and judged from the DI, with no new always-on CPU?
1. Per game: how often is a played note judged right on the owner's JP70 DI, and how often does silence, hiss, a
   string scrape or a muted tap make a verdict?
2. How long from a pluck to its verdict, what does a round cost in CPU, and does anything keep running after it?
3. Is chord detection good enough for a chord game, or should it be an arpeggio game?

**Hypothesis.**
1. The live judge's onsets (D108) and its YIN pitch (10–70 ms into the note) read single notes well enough for a note
   game, ~85 % of labelled notes in the right class. Pitch reads nothing from noise.
2. A verdict lands ~90 ms after the chunk arrives (D108/D109's 84 ms plus one heartbeat), ~120 ms after the pluck
   with the modelled capture delay. A round costs what LEARN's live judge costs (~5 % worker, a few % bridge), and
   idle after a round is back to ~0.2 % (D98).
3. One YIN period per onset can't read a chord: the game has to ask for the chord's notes one at a time.

**Method.** No rig, no FCB and no PipeWire graph was touched, and every run used `chrt -i 0 nice -n 19`. Nothing of
the owner's was running at the offline runs; the owner's rigd was up during the final real-time run, which shared the
laptop with it (and only that).
- *The games.* All three share one round: a clock, a score, a combo (×2 after 4 in a row, up to ×4), an end card, and
  a best per game in `~/.config/guitarmood/minigames.json`.
  - **NOTE HUNT** (60 s): a note name; play it in any octave before its timer runs out (6 s, 0.35 s less per hit in a
    row, never under 2 s). ON A STRING asks for it on one string of the active guitar profile's tuning, open to the
    24th fret (a best of its own). A hit scores 100 plus up to 100 for time left.
  - **POCKET** (75 s): a click from 80 BPM, 6 BPM faster every 8 beats up to 150, after a 4-beat count-in. An onset
    within 25 ms of a beat is TIGHT (300), within 60 ms OK (100). A beat nobody played is a miss, and a stroke
    between beats is OFF. Both break the combo. The click is a WAV written per round (numpy) played by mpv, the
    clock is mpv's time-pos through `live_judge.SongClock` (as LEARN's), and an onset's beat time is
    `pos(arrival) + default_latency − ONSET_BIAS`. A learned sync (the median offset of the last 3 rounds with
    ≥ 8 beats, clamped to ±80 ms) takes the player's own lean and the mpv offset (D109: ~20 ms) off.
  - **SHAPE SHIFTER** (75 s): a chord name and its notes; play them one at a time, root first, any octave.
    3 chords at each level open the next (triads, then minor and sevenths, then sharps and flats).
- *Pedal.* While the games' page is up, LEARN's bank 9 SW1–5 are START/AGAIN, PREV GAME, NEXT GAME, STOP and QUIT,
  live: `Engine.set_games(table)` puts the table into the router (`Translator.games`), and the foot strip reads the
  same table. Nothing is flashed; hiding the page gives the row back to Practice.
- *Detection.* The ear (`minigames_bridge.Ear`) uses only the live judge's seams, as `live_bridge.Live` does: the
  capture's public `listen`/`unlisten` (Practice's, or a `practice_coach.Capture`) and `live_bridge.spawn_worker()`
  with live_judge's frames. On top of the worker's onsets:
  - a second look: YIN over 20–150 ms after an onset the worker left unread (cut 5 ms before the next onset);
  - a third look, SHAPE SHIFTER only (`new_pitch`): the spectrum 10–80 ms after the onset less the 60 ms before it,
    scored over six harmonics for A1–F6. The note before often rings on in an arpeggio, and YIN on the mix finds no
    period. A third-look read can take a chord on but never gives WRONG;
  - a ring rule for the pitched games: an onset of the class still sounding, no louder (+2 dB) than the last, is that
    string ringing, not a new pick;
  - POCKET wants every stroke, so it gets each onset at once with no pitch wait. It ignores onsets under −45 dBFS,
    off-beat onsets with env < 0.20, and off-beat onsets within 0.4 s of the last one and ≥ 2 dB under it.
- *Labelled DI notes* (`labels.py`): the owner's JP70 DI, `di-ref.wav` and `di-palm-b.wav`. A note is labelled only
  where two independent reads agree on its pitch class: coach.py's whole-file CQT (D59) and a settled YIN read
  (60–300 ms in, threshold 0.15), with ≥ 120 ms to the next onset. 101 of 267 coach notes agree (39 + 62). The rest
  are dense or palm-muted notes where the two disagree or the gap is short: an easy set, says nothing of those.
- *Synthetic sets* (Karplus-Strong plucks, `bench.py`): every fret 0–12 on all seven strings at 1 s and at 0.25 s
  apart, levels −24 to −6 dBFS; and every SHAPE SHIFTER chord (33) as an arpeggio, 0.4 s apart, each note ringing on.
- *Negatives* (30 s each): silence; a noise floor (−66 dBFS hiss + 50/100 Hz hum at −60); hot hiss at −48 dBFS;
  20 string scrapes (a noise band falling 2.5 kHz → 400 Hz in 300 ms, −20 dBFS); 20 muted pick taps (a click and a
  damped 70–140 Hz thump, −18 dBFS). Each through the detector and each game's rules.
- *POCKET's rule* (`pocket.csv`): a 60 s round's beats played N(0, 20 ms) off, 5 % skipped, through the detector, and
  each verdict against the planted offset.
- *Real time* (`realtime.csv`, `idle.csv`): the real `Games` bridge, `Ear` and worker subprocess in a Qt event loop. A
  stand-in capture thread clocks 512-sample chunks in real time and mixes in plucks a robot asks for: NOTE HUNT the
  target (10 % first a wrong note), SHAPE SHIFTER the next note, POCKET every beat N(0, 15 ms) off a fake click.
  Measured: pluck → verdict (the verdict's `at − pluck_at`, the stand-in's real pluck time), this process's CPU less
  the stand-in's own synthesis, the worker's CPU, and 10 s after each round: CPU, threads left, the worker's exit.

**Result.**
- *Detection on the owner's DI* (`accuracy.csv`, pitch class right / wrong of the labelled notes):

  | set | notes | NOTE HUNT's read (YIN, then the second look) | SHAPE SHIFTER's (and the third look) | worker's first read only | onset within 20 ms |
  |---|---|---|---|---|---|
  | DI di-ref | 39 | 84.6 / 5.1 % | 87.2 / 10.3 % | 82.1 / 2.6 % | 97.4 % (median error 2.2 ms) |
  | DI di-palm-b | 62 | 88.7 / 9.7 % | 88.7 / 9.7 % | 87.1 / 6.5 % | 96.8 % (2.3 ms) |
  | synth, 1 s apart | 91 | 100 / 0 % | 100 / 0 % | 100 / 0 % | 100 % |
  | synth, 0.25 s apart | 91 | 62.6 / 14.3 % | 82.4 / 17.6 % | 61.5 / 12.1 % | 98.9 % |
  | arpeggios, ringing on | 111 | 67.6 / 6.3 % | 89.2 / 10.8 % | 63.1 / 6.3 % | 100 % |

  - The third look turns YIN's unread notes into reads where notes ring into each other (arpeggios 67.6 → 89.2 %
    right, unread 29 → 0), at the cost of more wrong reads. NOTE HUNT keeps YIN's word only.
- *False verdicts* (`negatives.csv`, per minute of each):

  | set | onsets | NOTE HUNT verdicts | SHAPE SHIFTER WRONG | SHAPE SHIFTER third-look guesses | POCKET OFF | POCKET beats taken |
  |---|---|---|---|---|---|---|
  | silence, noise floor | 0 | 0 | 0 | 0 | 0 | 0 |
  | hot hiss, −48 dBFS | 944 | 0 | 0 | 0 | 0 | 0 |
  | string scrape, 40/min | 60 | 0 | 0 | 52 | 20 | 18 |
  | muted taps, 40/min | 42 | 0 | 0 | 42 | 20 | 16 |

  - Hot hiss makes 944 onsets a minute, all under −45 dBFS: POCKET's floor drops them (before the floor, 416 OFF a
    minute). A third-look guess only counts when it names the note the chord wants, 1 in 12 by chance.
  - POCKET judges strokes, not notes: a muted strum on the beat is a real stroke in rhythm playing, so a scrape or a
    tap is a stroke like any other, on a beat or OFF.
- *SHAPE SHIFTER's rule* (`shapes.csv`): 28 of the 33 chords completed from one pass of their notes, 4 WRONG verdicts
  (5 completed and 27 WRONG before the third look, the ring rule and "a WRONG keeps the chord's progress"). The 5 left had a note the
  third look read wrong (Dm, G7, Cmaj7) or two notes merged (Am7, F#m7). A player picks again; the bench doesn't.
- *POCKET's rule* (`pocket.csv`): 112 of 115 verdicts agree with the planted offset (3 straddle the 25 ms line by
  ≤ 3 ms), 1 extra OFF from a ringing string. Detected onsets sit 0.0 ms (median) from the planted ones, p90 3.1 ms,
  once coach's 12.6 ms onset bias is taken off (before that, 85 of 115: the bias moved TIGHT hits to OK).
- *Real time* (`realtime.csv`, `idle.csv`; 40 s rounds, load 6.1 → 3.2 on 12 threads):

  | game | plucks | verdicts | pluck → verdict median / p90 / max | + modelled capture (2.5 Q) | bridge CPU | worker CPU | 10 s after: CPU, threads, worker |
  |---|---|---|---|---|---|---|---|
  | NOTE HUNT | 42 | 42 (38 hit, 3 wrong, 1 timed out) | 88.7 / 91.4 / 204.7 ms | 115.3 ms | 4.3 % | 5.9 % | 0.13 %, none, exited 0 |
  | SHAPE SHIFTER | 46 | 31 (21 notes, 10 chords) | 90.1 / 91.7 / 92.4 ms | 116.8 ms | 5.3 % | 8.2 % | 0.14 %, none, exited 0 |
  | POCKET | 71 (4 count-in) | 67 (58 tight, 9 ok) | 89.8 / 91.3 / 92.0 ms | 116.4 ms | 4.9 % | 5.4 % | 0.24 %, none, exited 0 |

  - CPU is % of one core; the bridge's excludes the stand-in's own synthesis. 0 chunks dropped.
  - NOTE HUNT's 204.7 ms max is a note YIN left unread, read by the second look (it waits 150 ms of audio).
  - SHAPE SHIFTER: 15 of 46 plucks gave no verdict and the robot picked again after 1.5 s (a note left unread, or a
    third-look guess that named another note, which is dropped rather than called WRONG).
  - An earlier run at load 5–16 (other agents' suites) cost 9–12 % bridge and 18–21 % worker for the same rounds:
    the same work costs more CPU time on a contended laptop. That run's CSVs were overwritten by this one.
- *Readability follow-up* (`measure.py`, `readability.csv`: font px of each text from the layout audit's probe dumps,
  before → after). Review found the round's foot strip took a quarter of the window, and the hub's cards were mostly empty
  with a small rule and a small BEST. During a countdown or a round the foot strip is now its compact row (SW1–5 and EXP
  B, D106 follow-up), and the target fills the height that frees. The hub's cards fill their cells: the short rule fitted
  to the card's width, BEST as a big number, the round's length and the switch that starts it ("SW1 STARTS IT").

  | window | strip height px | strip's largest label px | target px (hunt / pocket / shapes) | target ÷ largest label (min) | HUD px |
  |---|---|---|---|---|---|
  | 1280x800 | 198 → 99 | 43 → 43 | 102→186/95→178/126→182 | 2.21 → 4.14 | 60 |
  | 1440x900 | 223 → 112 | 50 → 52 | 117→211/109→203/144→207 | 2.18 → 3.9 | 68 |
  | 1920x1080 | 267 → 134 | 60 → 62 | 142→255/133→244/174→250 | 2.22 → 3.94 | 81 |
  | 2560x1440 | 356 → 178 | 81 → 84 | 207→362/197→351/249→365 | 2.43 → 4.18 | 96 |

  - The target grows on every size: 460 px at 960x1080 (was 115–173) and 83–86 px at 640x400 (was 64–83), where the
    strip doesn't show. HUD values (60–96 px) stay at or over the strip's labels (43–84 px) wherever it shows.

  | window | card rule px | card BEST px | smallest card text px | strip's smallest text px |
  |---|---|---|---|---|
  | 960x1080 | 14 → 22 | 18 → 92 | 11 → 12 | (no strip) |
  | 1280x800 | 14 → 29 | 18 → 109 | 11 → 12 | 11 |
  | 1440x900 | 16 → 33 | 20 → 127 | 12 → 13 | 12 |
  | 1920x1080 | 19 → 39 | 24 → 153 | 14 → 16 | 14 |
  | 2560x1440 | 26 → 47 | 32 → 200 | 19 → 21 | 19 |

  - A card under 170 dp high is a row (name, best, PLAY): at 640x400, best 16 px, nothing under 12 px. At 800x500 the
    cards are full now (rule 17 px, best 75 px), where before the short window made them rows.
  - The layout audit after: the 10 game fixtures, `learn` and `board` at 10 sizes and HiDPI, 0 hard / 0 soft.
- *Screens* (the layout audit, `tools/layout_audit.py`): 10 fixtures (the picker; each game's card, round and end;
  NOTE HUNT ON A STRING) plus `learn` and `board`, at all 10 sizes with HiDPI: 0 hard, 0 soft, score 100 each.
- *Tests*: `tests/test_minigames.py`, 24 hermetic tests: every game's judging and scoring, the store, the pitch
  reads, the ear through the real worker loop on synthesised audio, the router's table, the foot strip, the bridge
  from START to NEW BEST, POCKET through the bridge, `practice.py cues off`, and the demo states. The full suite
  (`OMP_NUM_THREADS=1 uv run pytest -q -n 6`): 1026 passed (with the follow-up's test).

**Conclusion.**
- Single notes read well enough for NOTE HUNT: 85–89 % of the labelled DI notes in the right class, 0 false verdicts
  on any negative. ~5–10 % of notes read wrong (an octave slip or a fifth lands in another class); a WRONG costs the
  combo, not the round.
- Chords are an arpeggio game. The live judge reads one YIN period per onset, so a strummed chord is one note, the
  lowest or the loudest. SHAPE SHIFTER asks for the notes one at a time, and the third look reads a new note over the
  ones still ringing.
- POCKET's timing is as good as the onset detector: 0.0 ms median error, 3.1 ms p90 offline. Its judgement depends on
  the click's clock, which is mpv's time-pos (~20 ms early, D109): the learned sync absorbs that and the player's
  lean over the first rounds.
- Nothing polls: a round runs on one single-shot deadline and the ear's notes; the view's 4 Hz clock runs only while
  a round is on screen. After a round the worker exits, its threads are gone, and the process is back to idle.
- D112 (the judge in rigd) keeps `live_bridge`'s seams: the games consume detection only through them, so the Rust
  path drops in under the games. Their second and third looks read the audio the tap hands them; if a port sends
  onsets without audio, those looks read nothing and the worker's own pitch stands.

**Simulated or not measured.**
- No rig and no guitar played live: the DI is the owner's recorded JP70, through the detector offline and through a
  stand-in capture in real time. The real capture's delay is modelled (2.5 Q, D109), not measured here.
- The labelled set is the easy part of the DI (two reads agreeing, ≥ 120 ms gaps). Fast or dense playing is the
  synthetic 0.25 s set only. The arpeggios, scrapes, taps and hum are synthesised; a real scrape on the JP70 isn't.
- POCKET's click through mpv and PipeWire wasn't played: the real-time bench used a fake click clock, and the sync's
  learning over rounds is tested, not measured on the owner's playing.
- The Boden (POWR:D) and other profiles weren't tried; NOTE HUNT ON A STRING reads the active profile's tuning.
- CPU was measured on a busy laptop: other agents' test suites and the owner's desktop (load in `bench-meta.json`).

## D110 — GIG: a whole song for fun, on the live judge, with a big score at the end

*Data:* `d110/`. Bench: `bench_gig.py` (`all OUT SECONDS`). Tables: `start.csv` (press → count-in → record),
`perf.csv` (frames and CPU over a run, and idle), `scores.csv` (score and stars from recorded and replayed verdicts),
`run.csv` (a simulated whole song end to end). Code: `guitarmood/src/guitarmood/gig.py` (the rules, pure),
`gig_bridge.py` (the `gig` context property), `qml/GigView.qml`, `qml/GigEnd.qml`; tests `tests/test_gig.py`.

**Question.** LEARN drills a Section. Can GuitarMood also let the owner play a *whole* song, start to finish, just for
fun, and score it, without a second scorer, any new always-on CPU or a lower highway frame rate? How long does a run
take to start, what do the highway's frames and CPU come to over a whole song, and do the scores and stars say
something true about a run?

**Hypothesis.** The live judge (D108, `live_bridge`) already calls every note. A game is then only arithmetic on its
verdicts (points × a streak multiplier) plus a page. D106's highway holds 60 fps over a whole song as it does over a
loop, because its strip only holds the gems near the line. A run starts in well under a second, once the
whole-song work (ranking the level's notes, building the gems) stays off the UI thread.

**What was built.**
- *GIG*, a fifth mode (tab GIG, orange, Ctrl+5). It's a mode, not a LEARN page, because a whole song is its own
  activity: its own page, end screen and records. While GIG is on screen or a song plays it borrows LEARN's bank 9.
  The router asks GIG first (`Router.gig`, a hook in `_pedal`) and falls back to Practice when GIG answers None.
  There is no flash and no new bank: banks 0–7 stay presets and 8 stays FILM, so `rig.verify()` is unchanged.
  - The list: SW1 PLAY, SW2 EASIER, SW3 HARDER, SW4 SPEED, SW5 NEXT SONG.
  - A run: SW1 PAUSE/RESUME, SW4 RESTART, SW5 QUIT.
  - The end: AGAIN, EASIER, HARDER, PRACTISE, NEXT SONG.
  - The foot strip shows these in its compact row (`shell.footCompact`, as under LEARN's highway and D111's rounds).
- *The song list*: every song with stems, as cards showing title, artist, length, REAL TAB / AUTO · GUESSED /
  NO TAB YET, the tuning, and L1–L5 stars and best at the chosen speed. Under them sit the D111 mini-games as their
  own `MiniGameCard`s; a card opens the one mini-games page on that game.
- *A run*: the record from 0 to the last note + 2 s (its Backing when STUDIO has made one) at 100–50 %, through mpv
  like a Section, with the song's sound and pitch shift (D100). Before it, a 4-beat count-in at the song's tempo,
  on screen and as one synthesised click file.
  - The highway (D106) runs over the whole tab, its own instance, at a level chosen before the run and fixed during
    it (live_levels 1–5; the judge's auto-level skips when `practice().fixed_level`).
  - The judge is held at 0 during the count-in through `live.hold(True)`. At the end `live.finishPass()` closes the
    pass.
  - GIG reads verdicts only through `live_bridge`: the signals `noteJudged`/`passEnded` and the new slots
    `hold`/`finishPass`/`listening`, so D112's rigd judge drops in. The one file it shares is the beat grid, which
    it writes where `live_bridge` reads it (`practice_coach._grid_file`).
- *Points*:
  - Per verdict: hit 100, early/late 50, wrong and missed 0.
  - A streak multiplier: ×2 from the 10th right note in a row, ×3 from the 25th, ×4 from the 50th. A wrong or
    missed note resets it.
  - Shown big on the highway's top row: SCORE, ×N and "×3 IN 7".
  - There is no failing out.
- *Stars*: from the judge's accuracy (right ÷ judged): ★★★★★ ≥ 95 %, ★★★★ ≥ 85, ★★★ ≥ 70, ★★ ≥ 50, else ★.
- *The end screen*:
  - the score in hero type, the stars, NEW RECORD (or FIRST RECORD) with the record it beat
  - accuracy, best streak, and hit/early/late/wrong/missed
  - the hardest stretch: up to 4 bars in a row costing the most (miss/wrong 1, early/late 0.5), with PRACTISE IT
    IN LEARN, which opens LEARN's stage on it
  - AGAIN, NEXT SONG and SONGS
- *Records*: one per song × level × speed × tab source (`~/.config/guitarmood/gig/records.json`). AUTO runs are
  kept apart and labelled "judged on timing only" (D108). A quit or restarted run is never a record.
- *Feel*: hit flashes and a multiplier pop, which reduced motion turns off. Three sounds, synthesised here at
  −20 dBFS: `sounds/cues/gig-streak.flac` once per multiplier step and per 50 after, `gig-record.flac` on a new
  record, and the count-in. Nothing plays per note, and `practice.py cues off` silences all three.

**Method.** Offscreen, never the rig or the FCB. `bench_gig.py` runs one process per row: `GigView.qml` in a window
on the real `gig_bridge.Gig` and GIG's highway bridge, at idle priority (`chrt -i 0 nice -n 19`). Before each run
`pgrep` showed no rig of the owner's (a sibling agent's rigd from another worktree ran during the audit; it wasn't
touched).
- *Start* (`start.csv`): press → `phase countin` → the first frame with the count on screen → the record playing.
  - The song is a SIMULATED 240 s riff (16ths at 120 bpm, 1,920 notes), loaded with a stand-in player or with
    a real mpv (`--ao=null`) on a sine of the song's length.
  - The owner's two longest real AUTO tabs, `as-i-am` (467 s, 4,875 notes) and `in-the-name-of-god` (849 s,
    10,521 notes), were read through `gig.song_view`, read only.
  - 5 runs each (3 for the real songs), at load ≈ 3–4.
- *Frames and CPU* (`perf.csv`):
  - FakeLive replays a judged whole song at real speed (`fake_live.gig_log`, skill 0.9, bars 21–23 played badly).
  - Frame intervals come from `frameSwapped`, CPU from getrusage, as D106 did.
  - GPU: a private headless sway (D106's `sway()`), OpenGL with vsync. Software: `QT_QPA_PLATFORM=offscreen`.
  - 120 s per row, plus one row over the whole 243 s song, level 5, reduced motion, and 10 s idle on the list and on
    the end screen.
- *Scores* (`scores.csv`): the game's arithmetic on the judge's real calls (`tests/fixtures/live-pass.jsonl`, two
  passes recorded on the D108 bench) and on FakeLive replays of the 240 s song at skills 0.99–0.45 (3 seeds each).
- *End to end* (`run.csv`): a SIMULATED 60 s song, press → count-in → song → the watcher's end → the end screen,
  at levels 3 and 5.

**Result.**

| | before | after |
|---|---|---|
| press → count-in on screen, SIMULATED 240 s (median of 5) | 1.58 s (one run, load ≈ 8: the gems built twice on the UI thread) | **97 ms** (90–103); with a real mpv 159 ms |
| press → count-in, as-i-am (467 s, 4,875 notes) | 1.57–1.86 s (load ≈ 8) | **231 ms** (224–241) |
| press → count-in, in-the-name-of-god (849 s, 10,521 notes) | 1.30–3.83 s (load ≈ 8) | **581 ms** (575–609) |
| press → record playing (includes the 4-beat count-in, 1.8–2.0 s) | – | 2.10 s / 2.10 s / 2.36 s |
| GPU frames over the whole 243 s song, 1920x1080 | – | **62.2 fps**, p50 16.1 ms, p99 20.3 ms, 1.2 % of frames over 20 ms (load ≈ 10), **12.0 %** of one core |
| GPU 120 s, 1280x800 / 1920x1080 / level 5 / reduced motion | – | 62.1 / 62.3 / 62.2 / 62.2 fps; p99 22.1 / 19.0 / 19.1 / 17.8 ms; 13.7 / 11.9 / 13.5 / 8.4 % of one core |
| software renderer, 1280x800 / 1920x1080 | – | 63.0 / 92.2 fps (no vsync offscreen), 19.0 / 22.9 % |
| idle: the list, the end screen (GPU and software) | – | 0 frames, 0.0 % CPU, 1 thread (no watcher left) |

- *What fixed the start*: the level's ranking and the whole song's gems (`Highway.compute`, split out of `_build`)
  now run on the loading thread. The UI thread only adopts the result, and builds once, not twice. The song list
  became its own property, so a judged note no longer rebuilds the cards. Before that, the 240 s ranking alone cost
  ~0.25 s (`live_levels.ranks`) and each gem build ~0.18 s, twice on the UI thread.
- *Under load*: the first start runs used the old code at load ≈ 8, the before column. With load ≈ 19 from sibling
  agents, the same bench gave 0.4–1.5 s (SIMULATED) and 3.4–4.4 s (in-the-name-of-god). Those rows are not kept. At
  load ≈ 3 the long song took 0.58 s.
- *Scores from the real judge* (live-pass.jsonl): pass 1 scored 9,350 of 27,400, ★★★ (84 %, streak 24). Pass 2
  scored 11,050, ★★★★ (89 %, streak 25).
- *Replays* (`scores.csv`, SIMULATED):

  | skill | accuracy | stars |
  |---|---|---|
  | 0.99 | 99 % | ★★★★★ |
  | 0.95 | 96 % | ★★★★★ |
  | 0.90 | 91–92 % | ★★★★ |
  | 0.86 | 88–89 % | ★★★★ |
  | 0.75 | 80–81 % | ★★★ |
  | 0.60 | 66–70 % | ★★ or ★★★ |
  | 0.45 | 58 % | ★★ |

  The stars separate the skills in steps, and a clean player needs ≥ 95 % for five. The multiplier makes a long
  clean run worth far more than its notes: at 0.99, 571k–607k of the 760k maximum; at 0.90, 247k–254k.
- *The hardest stretch* overlapped the planted bad bars 21–23 in 20 of 21 replays. The miss was a 0.95 run with
  few slips anywhere, where it named bars 1–4.
- *End to end* (SIMULATED 60 s song): the end screen came up 66.2 s after the press (song 64.0 s: the first note
  at 2 s, the 2 s tail).
  - Level 3: 11,700 ★★★★ (87 %, streak 22, bars 22–25 hardest), a first record.
  - Level 5: 62,550 ★★★★ (90 %, streak 56).
- *Layout audit*: `gig`, `gig-run` and `gig-end` score 100 with 0 hard and 0 soft findings at all 10 sizes. D111's
  `games` and `games-hunt` are still 100 after the merge.

**Conclusion.** The hypothesis is confirmed after one fix.
- A whole song plays at the display's 60 fps on the GPU for about 12 % of one core, less than D106's dense loop
  (31 % at 1920x1080), because GIG's levels ask for fewer notes. Reduced motion takes it to 8 %.
- GIG adds no always-on CPU: the list and the end screen draw nothing. The only thread, a 0.25 s watcher for the
  song's end, lives only while a song plays.
- The start needed the whole-song work moved off the UI thread. After that, the count-in is on screen in
  0.1–0.6 s even for a 14-minute song on a quiet laptop.
- Scores come only from the judge's verdicts. The stars track accuracy, and the hardest stretch finds the bars
  that were really played worst.

**Follow-up: GIG read from 2 m** (`d110/measure.py` → `readability.csv`, D106's method on the audit's probe dumps).
- *Question.* In review, the run's gems looked ~20–30 px and SCORE small, under LEARN's highway after #130 (40 / 55 / 74 px at
  1280x800 / 1920x1080 / 2560x1440). The song list's cards were small print on a mostly empty page.
- *Hypothesis.* GIG's own title row and progress bar sat above the highway's heads-up row and chips line, so the lanes got
  ~40 px less height than LEARN's. Fold them into the chips line and the gems match LEARN's.
- *Method.* Each change was rendered by the audit and measured from the probe dumps.
  - The run:
    - HighwayView's new `gameBar` slot puts the song (elided caption), LEVEL, speed, a 3 px progress line and
      PAUSE/RESTART/QUIT (on windows ≥ 700 px tall) into the chips line, so GigView's own row is gone.
    - SCORE drops its caption and takes the whole heads-up height.
    - In GIG the heads-up row is 1.17 × stage (LEARN: 1.15), paid for by a 1.85 × label ribbon (LEARN: 2.1).
  - The list:
    - The cards fill the page: up to 5 columns of ≥ 290 dp, each at least 250 dp and up to the height left over.
    - Each card shows the title as stage text, the chosen level's stars and best big, and L1–L5 as three lines.
    - The chosen card has a 4 dp orange border and a ▶ SW1 tag.
    - A length of 0 is hidden (the fixture's Eruption and Hysteria records carry no duration).
  - The before renders are commit c6cd744 (audit `--src`).
- *Result* (`readability.csv`; px):

  | | 1280x800 | 1440x900 | 1920x1080 | 2560x1440 |
  |---|---|---|---|---|
  | run: fret digits on the gems | 36 → **41** | 42 → **46** | 50 → **55** | 68 → **76** |
  | run: SCORE (foot strip's labels) | 40 → **53** (43) | 45 → **60** (52) | 53 → **71** (62) | 62 → **84** (84) |
  | run: ×N / LAST NOTE / STREAK | 40 | 45 → 46 | 53 → 55 | 62 → 63 |
  | list: a card's title | 18 → **42** | 20 → **48** | 24 → **57** | 32 → **67** |
  | list: the chosen level's stars / best | 11 / 11 → **54 / 66** | 12 → **61 / 75** | 14 → **73 / 89** | 19 → **86 / 106** |
  | list: L1–L5 cells (smallest) | 11 → **19** | 12 → **22** | 14 → **26** | 19 → **31** |

  - Before, the stars and best sat inside the 11–19 px level cells.
  - The mini-games row's three cards show at every size from 960x1080 up.
  - At 640x400, 800x500, 1024x640 and 1920x540 the row sits below the fold, in the song list's scroll.
  - The audit scores 100 with 0 hard and 0 soft findings for `gig`, `gig-run`, `gig-end`, `learn`, `highway` and
    `games` at all 10 sizes.
  - The fixture restore now copies GIG's records atomically per thread. Parallel audit renders had raced on them.
- *Conclusion.* The hypothesis is confirmed. GIG's gems now match or beat LEARN's at every size. SCORE is the biggest
  number on the row and at least the foot strip's labels. A card reads from 2 m.

**Simulated / not measured.**
- No guitar was played into a GIG run. The frames, CPU and end-to-end rows replay SIMULATED verdicts (FakeLive)
  on a SIMULATED riff. Only `live-pass.jsonl`'s two passes are the real judge, and they are short loops, not a
  whole song.
- The judge's own CPU during a whole song (D109: ≈ 6.5 % of one core) wasn't re-measured with GIG on. Neither were
  the rig's xruns with GIG running; GIG adds no audio path beyond LEARN's mpv.
- mpv played to `--ao=null` on a sine. The real record's start through PipeWire, and its gain measurement
  (`ffmpeg ebur128`, ≈ 1 s per new record, then cached in `gig/gains.json`), aren't in `start.csv`.
- The count-in click and the streak/record sounds weren't listened to on the speakers.
- The before column of the start table comes from single runs at a higher load, so it isn't a like-for-like pair.
- The star thresholds are a design choice, checked against the SIMULATED skills and two real passes, not against
  the owner's play. Their own first runs will tell whether 95 % for five stars is right.

## D113 — Production and live streaming, phase 1: mockups of the stream, and OBS recording beside the rig at 512 costs it no xrun

*Data:* `d113/`. Mockups: `mockups/*.png` (drawn by `mockups.py`). The bench: `bench.py` (D109's soak with a real OBS),
`summarise.py` → `obs-soak.csv`. Raw: `soak-runs.jsonl`, `soak-pwtop-*.csv`, `soak-thermal-*.csv`, `soak-obsstats-*.csv`
(OBS's own GetStats every 5 s), `soak-journal-*.txt`, `soak-obs-log-*.txt`. `obs-scenes/*.png`: OBS's own render of the
scene collection the bench generated. `overlay.html`: the overlay page OBS loaded.

**Question.** The owner wants to "see what production would look like, and live streaming and all that".
1. What would a stream of the rig look like in GuitarMood's own look: playing a song, a performance, talking between
   songs, the Short, a vertical stream?
2. Is streaming safe beside the rig? With rigd at 512 as D109 ran it, does an OBS recording (two cameras, an overlay,
   the rig's audio, a GPU encode) cost the rig xruns, and what does it cost the laptop?
3. How would GuitarMood drive it without anyone clicking in OBS?

**Hypothesis.**
1. GuitarMood's own components (the note highway, the pedalboard) carry most of a stream's overlay already.
2. The encode on the iGPU's video engine (D101) and OBS's compositing on its render engine leave the CPU to rigd:
   0 xruns at 512, as D109's control, and OBS around half a core.
3. obs-websocket (shipped with OBS) and a browser source let GuitarMood drive OBS and draw the overlay with no portal
   prompt and no OBS plugin.

**Method.**
- *Mockups* (`mockups.py`, offscreen, no rig, no camera): a QML scene in GuitarMood's QML folder, so the Ui tokens
  and components resolve as in the app. Real: `HighwayView` on the highway test's riff replayed by FakeLive (D106; its
  HUD shows the judge's last note, streak and accuracy), `Pedalboard` with the chain `state.RigState.chain()` builds
  for Train of Thought (PC 36) on the JP70 (gear.py's looks), `GuitarArt` drawing the JP70 in each camera placeholder.
  The 9:16 Short is `render.tab_ass` burnt by ffmpeg's `ass` filter over the placeholder, as `render.py` makes it today.
  Not built, drawn for the mockup: the now-playing card, the LIVE bug, the PiP frame, the lower third, the setlist,
  up next and today's card. Each PNG has a legend strip under the frame that says which is which. The cameras are
  neutral gradients labelled CAMERA: ... and PLACEHOLDER: there is no kept Take under `~/Music/fcb-rig/shorts/` and
  no camera was opened, so the PNGs hold no owner video and are committed.
- *The bench* (`bench.py`). Nothing of the owner's ran at any start (`pgrep` each time; a sibling agent's rigd bench
  ran first, and this bench waited for it to end). `rigs/tone.csv`, `~/.config/TONE3000`, `~/Music/fcb-rig` and the
  owner's `~/.config/obs-studio` were only read. MIDI went only to `rigd:FCB`.
  - The rig as D109 ran it: the launcher's rigd binary (read only), the user unit `rigd-d113`, `--silent`, a copy of
    the live config, `PIPEWIRE_QUANTUM=512/48000`. One persistent `pw-play` loops di-ref + di-palm-b into `rigd-front:in`
    and `rigd-bus:di`; a recorder to nowhere takes the Scarlett's input 1 so the Scarlett clocks the graph
    (`alsa_input.hw_USB_0` drove rigd in every run). A Program Change every 10 s through ten of the rig's presets, an
    effect CC alone between (60 PCs, 59 CCs and 60 `Loaded preset:` lines per run).
  - OBS 33.0.3 with obs-websocket 5.7.6, in a headless sway on the iGPU (its own Wayland socket: nothing showed on
    the owner's screen) and its own config dir (`XDG_CONFIG_HOME` under the run). The profile and the scene
    collection are written by `bench.py` (`scenes()`): PLAYING (the wide camera, the second angle as a PiP, the
    overlay, the rig's audio) and PERFORMANCE (the wide camera, a lower third). The cameras are files, not cameras:
    the BRIO as a 1080p30 MJPEG file (OBS decodes its V4L2 MJPEG on the CPU, so the file costs that decode) and the
    iPhone as a 1080p30 H.264 file decoded on the GPU (what Moblin's SRT stream costs). The overlay is a browser
    source on `overlay.html` (a card and a note strip redrawn every frame). The audio is OBS's JACK source, linked from
    `rigd-bus:out_l/r` with pw-link (D36). Recording: `ffmpeg_vaapi_tex` H.264 CBR 7 Mbps, 2 s keyframes, hybrid MP4.
  - Driven as GuitarMood would: over obs-websocket on 127.0.0.1 with a one-run random password, StartRecord, each PC
    also SetCurrentProgramScene (PLAYING ↔ PERFORMANCE), each CC a CreateRecordChapter (a highlight marker),
    GetStats every 5 s, StopRecord. OBS was stopped with SIGINT, and the recording was probed and deleted.
  - Four runs of 600 s, back to back: control (no OBS), 1080p30, 720p60, control again.
  - Measured: pw-top ERR per minute and B/Q for each rigd node, the driver and OBS's JACK node; CPU from /proc for
    rigd, OBS with its CEF helpers, sway, PipeWire + WirePlumber; the iGPU's busy share per engine summed over every
    DRM client's fdinfo (what intel_gpu_top reads); OBS's skipped frames (GetStats, its log); temperature, clock,
    load every 5 s.

**Result.**
- *Mockups* (`d113/mockups/`): `a-playing.png` (16:9: the wide camera, the fretboard angle in a PiP, now playing with
  the tuning, speed and Section, the rig as GuitarMood's pedalboard, the highway with the hand position, the last
  note, the streak and the accuracy), `b-performance.png` (the camera and a lower third), `c-talking.png` (the camera,
  up next with its tuning and best, tonight's setlist, the last song's rig, today's numbers), `d1-short-today.png`
  (what render.py burns today) and `d2-vertical-live.png` (9:16 live: the camera on top, the highway under it, the
  band the phone app's chat and buttons cover left empty); `contact-sheet.png` has all five.
  - At 1920x1080 the highway's digits and HUD read as they do in LEARN, and the pedalboard needs ~760 px for a
    stompbox, two amps, a cab and a room: a badge, not a strip, at 16:9.
- *The rig beside OBS* (`obs-soak.csv`; 600 s each, quantum 512 seen on every rigd node):

  | run | driver xruns (/min) | rigd nodes ERR | critical path B/Q mean / p99 / max | rigd CPU | OBS CPU (main + CEF) | sway | GPU render / video | °C mean / max | MHz | load |
  |---|---|---|---|---|---|---|---|---|---|---|
  | control 1 | 30 (3.0) | 83 | 0.319 / 0.76 / 0.91 | 94.7 % | — | — | 2.2 / 0 % | 78.1 / 101 | 3186 | 3.34 |
  | **1080p30** | **0 (0)** | **0** | 0.232 / 0.34 / 0.43 | 79.3 % | **40.1 %** (33.1 + 7.0) | 3.0 % | **33.7 / 12.1 %** | 83.2 / 96 | 3518 | 2.19 |
  | **720p60** | **0 (0)** | **0** | 0.291 / 0.46 / 0.73 | 84.2 % | **52.8 %** (39.4 + 13.4) | 3.2 % | **39.6 / 11.7 %** | 81.6 / 100 | 3340 | 2.44 |
  | control 2 | 0 (0) | 0 | 0.257 / 0.33 / 0.44 | 76.4 % | — | — | 2.6 / 0 % | 73.0 / 90 | 3373 | 1.51 |

  - Control 1's xruns all fell in one minute (26 of 30 in minute 5, then 3 and 1). In that minute the package sat at
    99-101 °C and the cores' mean clock fell from ~3.5 GHz to 0.9-1.9 GHz for ~50 s while the load rose to 7: a
    thermal/power throttle with something else busy on the laptop, not the rig's own load (`soak-thermal-*none.csv`).
    The second control, cooler and quieter, was clean. OBS's runs sat between the two.
  - OBS's JACK node: 0 ERR, B/Q under 0.01. PipeWire + WirePlumber ~2 % in every run.
  - OBS's frames: 0 output frames skipped of 18,240 (1080p30) and 36,479 (720p60). Render skipped 6 and 13, all
    at OBS's start before the first GetStats sample and before the recording began; none during the 10 minutes. Frame
    render time 0.9-1.6 ms (1080p30) and 0.6-1.3 ms (720p60) against 33.3 and 16.7 ms. The encoder thread: median
    0.69 / 0.83 ms, max 9.6 / 8.3 ms, 100 % under the frame time (OBS's profiler, `soak-obs-log-*.txt`).
  - The recordings: 608 s, 18,242 frames at 30/1 and 36,481 at 60/1 (no frame lost to the counts), 7.17 Mbps
    (the 7 Mbps CBR target), 545 MB per 10 minutes. Deleted after probing.
  - Every scene cut (60) and chapter marker (59 of 59) was accepted; the log has each chapter at its time.
  - obs-websocket listened on `*:4466`, every interface: it has no bind-address setting. Its password is the only
    thing between it and the LAN.
- *Scenes as code:* OBS loaded the generated collection as written (`obs-scenes/`: OBS's own screenshots of PLAYING
  and PERFORMANCE through GetSourceScreenshot), and GetSceneItemList returned the four sources in order.

**Conclusion.**
1. *Hypothesis 1 confirmed for the playing scene.* The highway with its HUD and the pedalboard are the stream's
   overlay, as they are; what's missing is small: a now-playing card, a lower third, the LIVE bug, a setlist. The
   mockups are for the owner to pick from (see below).
2. *Hypothesis 2 confirmed.* OBS recording 1080p30 or 720p60 beside the rig at 512 cost it 0 xruns in 20 minutes with
   scene cuts and markers on every switch, and rigd's critical path stayed where the clean control had it (max 0.43 at
   1080p30, 0.73 at 720p60, against 1.0 for an xrun). OBS took 0.40 of a core at 1080p30 and 0.53 at 720p60 (its
   browser page 0.07 and 0.13 of that) and a third of the iGPU's render engine; the encode used an eighth of its
   video engine. The only xruns came with no OBS, in a minute the laptop throttled: heat and other load are the risk,
   not OBS. 1080p30 is the cheaper of the two and matches the BRIO's 30 fps.
3. *Hypothesis 3 confirmed* for recording: start, stop, scene cuts, chapter markers, stats and screenshots all worked
   over obs-websocket, with the overlay as a browser source and nothing to approve. Streaming itself (an RTMP/SRT
   output to a platform) was not run.

**Proposal (phase 2: nothing of it is built).**
- *OBS stays the engine; GuitarMood drives it.* OBS 33 here ships obs-websocket 5 (`obs-websocket.so`, protocol 5,
  rpcVersion 1) and the browser source (`obs-browser.so`, CEF). GuitarMood talks to it on 127.0.0.1 with a password
  GuitarMood generates and keeps in `~/.config/guitarmood/` (0600): start/stop the stream and the recording,
  cut scenes, drop chapter markers, read GetStats for a health light. No new Google or Twitch scope: OBS holds the
  stream key the owner pastes once into OBS itself, and GuitarMood never sees it.
- *Scenes are code.* `stream.py` (new) writes OBS's scene collection and profile from `angles.json` (the cameras
  the CAMERAS panel already finds and saves) and a short `rigs/scenes.json` spec (PLAYING, PERFORMANCE,
  BETWEEN SONGS, VERTICAL; each a list of slots: camera role, PiP, overlay page, lower third), the same way
  `qtractor_rig.py` writes the session. The bench's `scenes()` is the first cut of it, and OBS loaded what it wrote
  (the screenshots). A change to a scene is a change to the spec and a rebuild, never a click in OBS.
- *Audio: OBS's JACK source, linked from `rigd-bus:out_l/r`* by GuitarMood (OBS never links its JACK ports, D36),
  named per rig_host so both hosts keep working. Never PulseAudio capture (D36's distortion). The mix the stream
  hears is the rig print plus the song (the backing GuitarMood already plays through mpv's JACK node), both linked
  into the one JACK source, so the stream hears what the owner hears.
- *Encode on the iGPU.* VAAPI H.264 (`ffmpeg_vaapi_tex`, CBR, 2 s keyframes), as the Shorts render does (D101).
  The bitrate is the platform's to set (Twitch has long asked for 6 Mbps or less; check both in phase 2). Recording while streaming:
  OBS's own local recording of the same encode (no second encoder) as the archive.
- *The pedal.* While OBS streams, FILM (bank 8) gets a LIVE table in the router (practice.FILM_SWITCHES' sibling,
  chosen live, nothing to flash): SW1 GO LIVE / END (two presses within 2 s, so a stray stomp can't end a show),
  SW2 SCENE (next scene in the spec), SW3 MARK (a chapter marker, and a line in the session's log for the Shorts
  pipeline to cut from), SW4 CLIP (OBS's replay buffer: the last 60 s saved), SW5 NEXT SONG (the setlist: loads its
  preset and section, cuts to BETWEEN SONGS). The top row keeps its effects. A PC from the preset banks can also cut
  PLAYING <-> PERFORMANCE when the spec asks for it.
- *Overlays: GuitarMood's own HTTP server, as a browser source.* `remote.py` already serves a page and a
  Server-Sent Events stream of GuitarMood's state behind a token (the phone remote, D67). An `/overlay/<scene>` page on
  127.0.0.1 reads the same events (now playing, the rig chain, the judge's accuracy and streak, the setlist) and
  draws them; OBS loads it as a browser source with a transparent background. Nothing to approve on Wayland, nothing
  to install, and the overlay shows the same state the window does.
  - Rejected: *v4l2loopback* (a kernel module through DKMS and root, and no alpha: every overlay would need a chroma
    key); *a GuitarMood window captured through the screencast portal* (xdg-desktop-portal-hyprland asks on the first
    capture and keeps a restore token, but the window has to stay mapped on a visible workspace, and a screencast
    has no alpha either); *QML rendered offscreen into a pipe* (a GPU-to-CPU readback of every 1080p frame, about
    250 MB/s of RGBA at 30 fps, for OBS's media source to upload again).
  - The cost: the highway exists twice, once in QML (the app) and once on a canvas (the stream). The page reads
    `highway.view` and the judge's events, the same model, so only the drawing is repeated.
- *Why not our own compositor (GStreamer / ffmpeg).* It would save OBS's process but we would rebuild scene
  switching, transitions, the RTMP/SRT reconnects with backoff, the encoder fallbacks, audio sync and drift, the
  replay buffer, chapter markers and a preview the owner can trust, each with its own bugs, for a laptop that
  already runs OBS. An ffmpeg graph is the right tool for the Short (render.py: offline, nice 19, paused while
  the rig plays); live, OBS is the tested part, and the bench says what it costs.

**Phase 2 plan (each step its own entry, measured like this one).**
1. `stream.py`: the scene collection and profile from `angles.json` + `rigs/scenes.json`, written to OBS's config,
   and GuitarMood's obs-websocket client (connect, start/stop, scene, marker, stats into the health strip).
2. The overlay pages on `remote.py`'s server (127.0.0.1 only, its token), fed by the same events as the phone remote:
   now playing, the rig badge, the judge's streak and accuracy, the setlist; the highway as a canvas on `highway.view`.
3. The LIVE table in FILM (router, live) and a GO LIVE panel in FILM mode with a pre-flight like FILM IT's: cameras,
   audio linked and moving, disk, temperature, the key present in OBS.
4. A private test stream to the chosen platform (unlisted / private), 30 minutes, with the same bench beside it:
   xruns, dropped frames on the network output, the upload's headroom.
5. A cooling check before any long show: this laptop reached 100-101 °C in three of four runs and throttled once.

**Decisions only the owner can make.**
- The platform: YouTube Live (the Shorts already go to the guitar channel, private), Twitch, or both (both means a
  relay service or two encodes: the iGPU has room for a second encode, not measured).
- Going public, and when: everything so far can stay private or unlisted on YouTube.
- Which cameras: the BRIO alone (simplest, 30 fps), or the BRIO plus the iPhone over Moblin as the PiP (Moblin can
  stream SRT to the laptop as it does for Takes).
- 16:9, 9:16, or both (two canvases in one OBS took a plugin, Aitum Vertical, in the versions I know; not checked on 33. Else a second OBS instance).
- Which of the mockups' pieces: the highway on stream (it shows the judge's misses live), the rig badge, the setlist.
- The song's audio on stream: the record's backing under the rig is copyrighted; a stream of covers over the
  original backing can be muted or blocked by the platform. The Shorts face the same question with Content ID.

**Simulated / not measured.**
- No camera was opened: the BRIO and the iPhone were files of the same format and size (MJPEG decoded on the CPU,
  H.264 on the GPU). The BRIO's USB 2.0 hub shared with the Scarlett (D36) was not exercised; D36 found it clean at
  720p60 with `-c copy`.
- Nothing was streamed: no RTMP/SRT output, no network, no stream key. A streaming output adds a socket thread and
  shares the recording's encoder when both run; its cost and the upload's stability are phase 2's test.
- OBS ran in a headless sway, not in Hyprland: the owner's compositor drawing OBS's preview on a real screen was not
  measured (sway itself cost 3 % of a core).
- rigd ran `--silent`: the Scarlett clocked the graph, but the rig's output to the speakers wasn't exercised (as D109).
- The overlay was a stand-in page; GuitarMood's real overlay (and the highway on a canvas) isn't built. The QML
  alternative (GuitarMood rendering frames into a pipe) was not built or measured: its cost is reasoned, a readback of
  every frame.
- One run per setting on one evening, with sibling agents' work on the laptop between runs (load 1.5-3.3).

## D112 — rigd's ears: the live judge's detector and the tuner in Rust, bit-identical, a verdict 20 ms sooner at half the CPU

*Data:* `d112/`. Code: `rig-host/src/{detect,pitch,ears}.rs`, `rig_ears.py`, `rig_host.ears()`, `live_bridge.py`,
`tuner.py`. Scripts: `equivalence.py` (Rust against Python on the same inputs), `bench.py` (the rig), `pitch_window.py`
and `judge_cost.py` (offline probes). Tables: `eq-onsets.csv`, `eq-verdicts.csv`, `eq-tuner-di.csv`,
`eq-tuner-first.csv`, `rig-phases.csv`, `rig-ab.csv`, `rig-ab-warm.csv`, `rig-tuner-first.csv`, `rig-soak2.csv`,
`rig-soak1.csv`, `pitch-window.csv`. Raw: `equivalence-summary.json`, `rig-phases-summary.json`,
`rig-soak{1,2}-summary.json`, `rig-judged-*.csv`, `rig-soak{1,2}-judged-rust.csv`, `rig-*-pwtop.csv`, `rig-*-journal-rigd.txt`, `judge-cost.json`.

**Question.** GuitarMood hears the guitar through a `pw-record` capture piped into a Python worker (D108/D109): an
on-time note is judged ≈ 124 ms after the pluck, for ≈ 6.5 % of a core. The tuner does the same with its own capture.
1. Can the onset detector and the tuner's estimator run inside rigd, in Rust, with the same output to the sample,
   without rigd's audio thread allocating, locking or blocking, and with 0 xruns at 512?
2. What does that save in pluck → verdict, the tuner's first reading and CPU?
3. Where should tab matching (the Judge) run?

**Hypothesis.**
1. A tap that copies each cycle's input into a lock-free ring, plus a detection thread at `SCHED_IDLE`, costs the graph
   nothing. A port that mirrors numpy's summation order, rounding and per-feed batching reproduces every onset.
2. The capture's own buffering (its 2.5 Q model against rigd's 1.5 Q), the pipe and numpy's overhead add up to about
   1–2 quanta, so ≈ 10–20 ms sooner. CPU falls several-fold.
3. Most of the wait is the detector's look-ahead, not the matching, so the Judge stays in Python.

**Method.**
- *The port.* `detect.rs` is live_judge's Detector: causal mel spectral flux (N_FFT 2048, hop 256, 128 mels), librosa's
  peak picking, the 45 dB gate and −60 dBFS floor, and YIN 10–70 ms after the onset. `pitch.rs` is the YIN both share
  (FFT autocorrelation, `realfft`) and the tuner's Estimator (4096/8192 windows, hop 1024, phase-vocoder refine). To be
  bit-identical, they mirror numpy's pairwise summation, ties-to-even rounding, np.percentile's interpolation and the
  per-feed batching of the envelope's `top` clip.
- *The ears* (`ears.rs`). `rigd-front`'s process() hands its input to a `Tap` first. The Tap counts samples always and
  writes only while someone listens: it checks both ring slots, then writes samples and a stamp (end index, count,
  CLOCK_MONOTONIC via vDSO). Otherwise it counts a drop. It never allocates, locks, logs or blocks.
  - A `rigd-ears` thread (`SCHED_IDLE`) drains the rings every 2 ms while listened to and sleeps on a channel otherwise.
  - A Unix socket `ears.sock` beside the config, announced as `"ears"` in state.json, speaks lines:
    - `judge [SPEED]` streams the worker's JSON (onsets, heartbeats every 1024 samples, CPU) plus `"c": [end, t]`, the
      sample clock's stamp, and takes `speed X` and `quit`.
    - `tuner` streams `{hz, db}` per hop.
- *GuitarMood.* `rig_host.ears()` returns the socket only on rigd, with the feature present, the file there and
  `RIG_EARS` ≠ 0. Otherwise `live_bridge` and `tuner` use the Python path, unchanged (Qtractor, an older rigd).
  - `rig_ears.JudgeWorker` is a Popen-like stand-in for the worker, so the bridge's read loop, SampleClock, SongClock,
    Judge and every signal stay as they were (qml/README-UI.md's contract).
  - rigd's stamp is taken in the cycle that holds the samples: its capture basis is 1.5 Q, not 2.5 Q (`capture_s`).
    The saved latency stays in the capture's basis, so a calibration on one path holds on the other.
  - `Tuner(...)` keeps its signature and readings, and adds `.source` ("rigd" / "capture").
- *Equivalence* (`equivalence.py`, `rigd ears onsets|tuner WAV`). Twelve inputs: di-ref and di-palm-b at speeds 1.0 and
  0.5, D108's planted set (2 Sections × 3 seeds) and the live-pass fixture. Block size 512 as on the rig. Per onset:
  sample index, decided-at sample, pitch, dB and env. Then each onset stream goes through the same Python Judge, and
  D98's 42 tuner cases and every DI hop go through both tuners. D111's −45 dBFS onset floor (PR #132) is applied to
  both streams.
- *The rig* (`bench.py`). Nothing of the owner's ran at any start (`pgrep`, and the bench refuses otherwise). The
  launcher worktree, `rigs/tone.csv`, `~/.config/TONE3000` and `~/Music/fcb-rig` were only read.
  - rigd ran as D109 ran it: this checkout's build as user unit `rigd-d112`, `--silent`, on a copy of the live config
    at quantum 512, clocked by the Scarlett (a recorder to nowhere on its input 1). The driver was
    `alsa_input.hw_USB_0` in every run.
  - One persistent `pw-play` node looped di-ref + di-palm-b (45 s) and a tuner stretch (the seven strings, 2.5 s
    apart) into `rigd-front:in`, `rigd-bus:di` and Practice's capture, which stayed on in every phase as in D109.
  - A Program Change every 10 s, and an effect CC alone halfway between, went by `aseqsend` into `rigd:FCB` only.
  - Phases, 120 s each: warm, off, py, rust, off, rust, py, ab (both judges at once on the same notes), tuner-py,
    tuner-rust, tuner-ab (both tuners and a truth judge). Per phase: pw-top ERR and B/Q, the CPU of rigd, its ears
    thread, the Python worker, the bench process (GuitarMood's side) and the pw-records; and each `noteJudged`'s
    `at − pluck_at` from the real `live_bridge.Live`.
  - Soak: 10 × 60 s blocks with the ears judging and a tuner listening, interleaved with 10 × 60 s with nothing
    listening (600 s a side), the DI and the switches throughout. Run twice: soak 1 in a busy hour, soak 2 once the rig
    had been free and the load under 3 for 150 s. Load average and CPU MHz were sampled every second, so a sibling agent's
    burst lands on both sides.
- *Probes* (offline). `pitch_window.py` reruns the detector with a 35–70 ms pitch window on the DI and the planted set.
  `judge_cost.py` times the Judge alone on the planted set's onsets.

**Result.**
- *Equivalence: identical* (`equivalence-summary.json`, `eq-*.csv`).
  - Onsets: 2,983 / 2,983 on the 12 inputs, with the same sample index and decided-at sample. All 2,382 pitch reads
    have the same class, and pitch, dB and env differ by at most 0.0. Above D111's −45 dBFS floor, 2,927 / 2,927 at
    the same index. Bias removal is a constant on `t`, so D111's games get the same onsets on either path.
  - Against the coach's onsets (D108: 0.93 / 0.90–0.96), the same on both. di-ref P/R 0.929 / 0.897, pitch class
    0.887. di-palm-b 0.941 / 0.960, pitch class 0.853. Decided 72.8 / 78.1 ms after the onset (median).
  - Verdicts through the same Judge: planted 2,859 / 2,859 agree (right against the truth 0.8307 on both, D108's
    0.831), and onsets-only 2,859 / 2,859. The live-pass fixture 178 / 178 (0.8708), and its recorded verdicts
    reproduce.
  - Tuner: 2,107 DI hops, the same note in 1,686 / 1,686 pitched hops, at 0.0 cents. D98's 42 cases: the first reading
    at 76.0 ms median, 97.3 max on both, the same ms and note in 42 / 42.
  - Offline CPU per audio second (two runs): detector 0.103 → 0.0136 and 0.029 → 0.0055 (5–7.5×), tuner 0.155–0.191 →
    0.040–0.058 (3.3–3.9×).
- *Before → after on the rig* (`rig-phases.csv`, `rig-ab.csv`, `rig-tuner-first.csv`, quantum 512, 2026-12-19
  20:01–20:24, 133 PCs and 133 CCs):

  | | Python path (before) | rigd's ears (after) |
  |---|---|---|
  | pluck → judged, on-time hit, median / p90 | 123.5–124.2 / 129.8–131.5 ms | 104.4–107.3 / 108.9–109.6 ms (phases and soak) |
  | the same note on both (ab, warm: 493 / 505 pairs) | — | judged **19.6–20.1 ms sooner** (median), p90 22–24 |
  | the same verdict on the same note | — | 487 / 493, 503 / 505 (the rest are at loop wraps, and 1 on the 25 ms border) |
  | tuner: onset → first right note on the rig (14 strings) | 89.9 median / 101.9 p90 / 106.8 max | 77.2 / 91.3 / 95.8 |
  | judge CPU: worker or ears thread + GuitarMood's side over idle | 3.89–4.32 + 1.9–2.1 ≈ 6 % | 1.66 + 1.6 ≈ 3.3 % |
  | tuner CPU over idle (its capture included) | ≈ 6.2 % (6.69 + 0.37 − 0.9) | ≈ 2.7 % (ears +1.6–1.8, side +1.0) |
  | xruns at 512, quiet phases (load < 3.2) | 0 (py: 120 s) | 0 (rust: 120 s, ab: 120 s) |

  - `pluck_at` on both paths of the same note differs by 0.1 ms (median), which confirms rigd's 1 Q earlier basis.
    Saved latencies, in the capture's basis: 7.14 ms (Python) and 7.19 ms (Rust).
  - Xruns came only in phases where sibling agents loaded the machine (load 4.7–10 at the phase's end, or 2.7 just
    after 8.7; up to 98 °C), on **both** paths: warm 607, rust2 368, py2 36, tuner-rust 1,076, tuner-ab 46 (`rig-phases.csv`;
    0 xrun lines in rigd's journal). The phases alone can't separate the ears from the load, so the soak interleaves.
- *Soak 2: clean* (`rig-soak2.csv`, 21:37–21:58, 122 PCs and 121 CCs, 122 `Loaded preset:` lines, the DI playing in
  20 / 20 blocks, load max 1.4–2.5, 70–77 °C):

  | 10 × 60 s each (580 s measured) | ears on (judge + tuner) | nothing listening |
  |---|---|---|
  | xruns/min: driver / every rigd node | **0 / 0** | **0 / 0** |
  | blocks with xruns | 0 / 10 | 0 / 10 |
  | B/Q mean clean / heavy / harmony / bus | 0.233 / 0.159 / 0.127 / 0.004 | 0.226 / 0.158 / 0.123 / 0.003 |
  | B/Q per block, clean / heavy | 0.196–0.274 / 0.132–0.178 | 0.191–0.252 / 0.141–0.170 |
  | rigd CPU, median (range) | 76.9 % (72.0–78.4) | 73.6 % (68.1–74.2) |
  | ears thread (inside rigd's figure) | 3.14–3.40 % | 0 |
  | GuitarMood's side | 3.36–3.57 % | 0.83–1.02 % |
  | chunks dropped by the tap | 0 | — |

  - rigd's CPU rose by 3.4 points (median), which is its ears thread (3.24 median). TONE3000's threads didn't move.
  - Across the whole run, B/Q peaked at 0.44 (heavy), 0.37 (clean) and 0.19 (harmony), shared by both sides.
  - The ears judged 2,534 notes, 2,386 of them hits, at 104.3–107.4 ms median and 109.1–109.2 p90 per block.
    The tuner read 1,505–1,514 hops a block. rigd's journal logged no xrun or error.
- *Soak 1* (`rig-soak1.csv`, 20:25–20:46, 122 PCs and 121 CCs, 122 `Loaded preset:` lines, sibling agents busy):

  | 10 × 60 s each | ears on (judge + tuner) | nothing listening |
  |---|---|---|
  | blocks with xruns | 2 (blocks 4–5: load max 5.4–8.8) | 2 (blocks 4–5: load max 8.1–9.0) |
  | quiet blocks with xruns | **0 / 8** | **0 / 8** |
  | xruns, all blocks: driver / rigd nodes | 22 / 103 | 10 / 69 |
  | B/Q clean / heavy / harmony, quiet blocks | 0.195–0.251 / 0.161–0.206 / 0.124–0.163 | 0.201–0.270 / 0.141–0.197 / 0.121–0.170 |
  | rigd CPU, quiet blocks | 77.2–85.4 % (ears thread 1.98–3.45 within it) | 72.9–86.1 % |
  | GuitarMood's side | 2.84–3.62 % | 0.84–1.05 % |
  | chunks dropped by the tap | 0 | — |

  - The bench's loop ran dry 11 min in (its WAV was sized for 660 s, not 1,200). So the ears heard the DI in on-blocks
    0–4 and part of 5, and silence in 6–9 (ears 2.0 % there, against 3.2–3.5 % on the DI). The on-blocks with the DI
    judged 1,557 notes, with hits at 104.4–107.2 ms median. `bench.py` now sizes the loop at 1.2 × the run.
  - Both sides' bursts fall in the same 4 minutes, with load 3.5–7.6 mean and rigd itself at 134–160 % CPU. The on
    side counted more in its burst (22 driver xruns against 10) though the off side's load ran higher (block 4: 7.6
    mean against 3.5). Two bursts can't say whether the ears add to xruns under load.
- *Where the remaining ≈ 105 ms goes* (`pitch-window.csv`, `judge-cost.json`).
  - The detector decides an onset 72.8–78.1 ms after it (median). The rest is the 12.6 ms onset bias, rigd's 1.5 Q and
    the heartbeat and socket hop.
  - Shortening the pitch window helps only down to 55 ms, where the decision floor becomes the picker's own look-ahead
    (the gate's 60 ms `AFTER` level read): 72.8 → 62.1 ms on di-ref. Pitch class against the coach costs 0.887 → 0.868
    and 0.853 → 0.826. At 35 ms the palm-muted low B reads only 0.333 of its onsets. Planted verdicts stay
    0.831–0.838.
  - The Judge costs 14.3 µs per onset and 0.8 µs per advance: 0.02 % of a core.

**Conclusion.**
1. *Hypothesis 1 confirmed.* The Rust detector and tuner are bit-identical to Python on every input (2,983 onsets,
   5,896 verdicts, 2,107 tuner hops, 42 first readings), so D108's accuracy and D111's floor carry over unchanged. The
   tap costs the graph nothing measurable. In soak 2, 600 s with the judge and tuner on the DI against 600 s with
   nothing listening, interleaved, with a preset switch every 10 s: 0 xruns/min on both sides, B/Q within 0.01, and
   rigd's CPU up only by its ears thread (3.2 %). Soak 1's xruns all fell in a load burst that hit both sides. Under
   that load the on side counted more, which one burst a side can't attribute, and a loaded laptop wasn't re-tested.
2. *Hypothesis 2 confirmed.* A note is judged ≈ 20 ms sooner (124 → 105 ms median, p90 130 → 109, and the spread
   tightens). The tuner's first right reading comes 13 ms sooner (90 → 77 ms). The judge costs about half the CPU,
   and the tuner under half. GuitarMood now hears through rigd's ears whenever it can, and the Python path stays as
   the fallback (Qtractor, an older rigd, `RIG_EARS=0`).
3. *Tab matching stays in Python.* It costs 0.02 % of a core and microseconds per note, and moving it would save no
   measurable latency. It also keeps the bridge's contract and the Judge D106/D110/D111 rely on in one place. The rest
   of the wait is the detector's look-ahead.
   - A 55 ms pitch window would save ≈ 10 ms for 2–3 points of pitch-class agreement. Below that, the gate's 60 ms
     level read is the floor. Not shipped; the owner's call after a played test.
- *D111 compatibility.* PR #132's games keep their own Ear (`Capture.listen` + `spawn_worker()` + `frame_audio`),
  whose seams this entry leaves as they were (`capture_s()` still defaults to 2.5 Q). Moving them to the ears later
  gives the same onsets, and so the same floor and bias.

**Simulated / not measured.**
- No guitar was played. The DI entered from `pw-play`, so the Scarlett's capture latency in pluck → judged is the
  bridge's model on both paths (2.5 Q and 1.5 Q). The 1 Q difference between them was checked on the same notes
  (0.1 ms), but not at the jack.
- The machine was shared with sibling agents. Soak 2 ran on a quiet laptop (load < 2.5). Whether the ears add xruns
  under heavy load (soak 1's burst: 22 against 10 driver xruns) is not settled.
- rigd ran `--silent`, so the playback side's xruns weren't exercised, as in D109.
- The highway, wait mode and D111's games weren't run on the rig through the ears. Wait mode, wrap and restart (D109)
  run on both paths in `tests/test_live.py`.
- The Qtractor fallback is tested hermetically (no ears → capture), not on a running Qtractor rig.
- The tuner stretch is synthetic tones from silence. Both paths first flash a spurious C#6 5–38 ms after each onset,
  which predates this port (the D98 estimator on a step from digital silence). A real string's attack wasn't tested.

**Tests.** `cd rig-host && cargo test`: 23 passed (detector: plucks, low B, silence, block-size invariance, mel
filters; ears: the tap only while listened, the tuner at 110 Hz, the judge's onsets, heartbeats and clock).
GuitarMood: the four bridge tests of D108/D109 (every note once, wrap, restart, wait mode) run on both paths. Further
tests cover the fallback, a latency held across paths, rigd's onsets equal to Python's over the socket, and the tuner
through the ears, per hop, and falling back. GIG (D110) on the real Live: hold/finishPass and a whole song, count-in to result, on
both paths. `pytest -n 6`: 1,064 passed on main with D110, D111 and D113.

## D114 — "The guitar comes in but nothing comes out" on a healthy rig: the banner compared two different moments

**Question.** The owner kept seeing the doctor's stop banner in LEARN while the rig sounded, and restarted the rig for
it. Is the rig going silent, or is the banner wrong?

**Hypothesis.** The banner is wrong. It read the loudest guitar block of the last 10 s against the output block right
now, so each stop between passes (the gate closes, the output goes quiet) looks like a dead rig.

**Method.** Read the live rig without touching it: `pw-link -l`, the drop log, rigd's journal. Then replay 15 s of the
owner's DI (`di-ref.wav`) plus 15 s of stopped guitar through both rules, every half second (`d114/replay.py`).

**Result.** On the live rig every port was linked, and the strict watch (D64, block against block) had logged no silence
that day. The replay (`d114/replay.csv`):

| rig | old banner | new banner | first shown, old / new |
|---|---|---|---|
| healthy | 10.0 s, all after the stop | 0 s | 15.0 s / never |
| dead | 24.0 s | 23.5 s | 1.0 s / 1.0 s |

**Conclusion.** `silence.dead_now()` now decides: the newest 0.5 s of blocks the guitar played had no sound beside them.
Playing with gaps still counts, sound coming back clears it, and what was played under the tuner's mute or with EXP B at
the heel is left out. The user-facing spelling is "practice" throughout (job keys in the code keep the old one).

**Simulated / not measured.** The rig's output in the replay is simulated (sound while the DI is over the gate's -60 dBFS).
The new rule has not yet run on the live rig.

**Tests.** `pytest -n 6`: 1,059 passed, 9 skipped.

## D115 — GIG's frets fit the rig's pitch shift; the shift on the tuner and in the top bar; a real tab from GIG

**Question.** The owner on GIG: "the tab is hilariously wrong for As I Am and probably In the Name of God too … I'm
using standard tuning with a tune shift 4 semitones off … which I can't find anymore". Is it the fingering or the notes?

**Hypothesis.** AUTO tabs default to B E A D G B E at the record's pitch, whatever the rig is shifted to, so at -4 the
frets are 4 semitones out. E standard shifted -4 is C standard, both records' tuning.

**Method.** `d115/fit.py`: each GIG note's string and fret on the owner's guitar, minus 4, against the pitch the tab
holds. Reads the owner's stems and settings, changes nothing.

**Result** (`d115/fit.csv`), notes at the tab's pitch with the rig at -4:

| song | before | after |
|---|---|---|
| In the Name of God | 0 % of 10,521 | 100 % of 10,488 |
| As I Am (NOTES set to AS RECORDED at 12:53 that day) | 100 % of 4,873 | 100 % of 4,873 |

**Conclusion.**
- In the Name of God was our bug. `notes.fitting_mode` now picks the record's shapes when the rig's shift is the one they
  need, and the guitar's own tuning at no shift. GIG always follows it; NOTES and LEARN follow it for an AUTO tab with no
  choice saved, live, as the shift changes.
- As I Am's frets were already right for its notes. What's wrong there is basic-pitch's guess (D61: ~78 % of its notes
  match). Only a real tab fixes that, so GIG has ADD REAL TAB (Guitar Pro / MusicXML, with a track picker).
- The pitch shift was only on PLAY and in SETUP. It's now on the tuner (− / +, the owner's idea), a top-bar chip on every
  screen while it's on, and one press on GIG when a record needs another shift.

**Simulated / not measured.** This checks frets against the tab's own notes, not that those notes are what the record
plays. Not played on the live rig yet. No real tab of either song was available to import.

**Tests.** `pytest -n 6`: 1,062 passed, 9 skipped. Layout audit with the shift at -4: 7 panels × 10 sizes, 0 hard, 0 soft.

## D116 — The note grid redrawn with a zoom in bars, speed while it plays, a metronome beside the record; and test runs caused the dropouts

**Question.** The owner: "the notes on the grid are hard to read and follow", "zoom in and out to show more or less of the
bars", "slow down or speed up as needed", "a bpm metronome that has a world class sound", "I saw audio dropouts last
practice".

**Dropouts.** My own test suite and layout audit ran beside the live rig at idle class and nice 19: 12:55:42–12:59:15 and
13:05:55–13:09:59. The drops ran 12:56:12–12:59:15 and 13:06:35–13:09:57, about 1,900 of them. Outside those windows there
were about 6 single drops, two of them as a browser joined the audio graph; their cause isn't proven and isn't fixed.
`quiet.py` now makes the suite and the audit refuse to start on a live rig, and wait if one comes up on the way.

**Metronome, hypothesis.** The click was mixed into the record before mpv's time stretch, so slowing it smeared it.
**Method.** `d116/stretch.py` (one click through the stretch), `d116/sync.py` (rigd's clicks against the record's own, both
captured on virtual outputs). **Result.**

| | mixed in, at 50 % | struck beside the record |
|---|---|---|
| hits heard twice | 7 of 8 | 0 |
| tail of a hit | 18 -> 55 ms | 18 ms |
| the metronome's own timing error | — | <= 0.6 ms (one hit 1.08) |
| median offset to the record, 0.6-1.2x | — | -0.5 to +2 ms |
| at 0.5x | — | about +8 ms |
| beats missed, loops included | — | 0 |

`rigd metronome` plays four synthesized sounds (`metronome.py`) at equal A-weighted energy, beat 1 3 dB louder and higher.
The scatter of +-10-27 ms at slow speeds is the stretched record's own wobble; at 100 % it is +-0.5 ms.

**The grid.** Solid gems in the string's color with a dark number, all one size; a quick repeat keeps its number, smaller;
the next note is ringed and what's played fades; every beat has a line and every other bar is shaded. The scale is in bars
(1/2 to 8), so a slower record moves slower instead of closing up. Speed (50-120 %), zoom and the metronome sit under the
lanes in LEARN and GIG. A GIG run slowed on the way scores at its slowest speed. Captions are lifted to 4.6:1 contrast on
any theme (they were 2.8:1 on the owner's).

**Simulated / not measured.** The sync was measured on virtual outputs, not the interface, and its table at 0.5x is a
middle value between two materials (28 and 50 ms). Nobody has played it on the live rig yet.

## D119 — The app as a video game: one effect kit, every screen redrawn, reviewed against deslop-ui and impeccable

**Question.** The owner: "make the layout feel like a video game, with animations and effects", then a review of the final
UI with their deslop-ui skill. Can that be done without costing the audio anything?

**Method.** One contract (`docs/arcade.md`, the `Fx*` files), then five parts built side by side on it: shell and kit, note
lanes and LEARN, GIG and mini-games, pedalboard / tone / tuner / guitars, FILM and STUDIO. Then every screen's render read
against both skills. Frame costs offscreen, old against new, on a busy laptop.

**Result.**

| | before | after |
|---|---|---|
| a still screen repaints (PLAY, the lanes; 3 s) | 0 frames | 0 frames |
| TAKES at rest | 50-63 repaints a second | 0.5 |
| lanes moving with sparks, 1080p, GPU path, CPU per frame | 1.35-2.31 ms | 1.74-2.62 ms |
| the same on the software renderer | 6.6-11.5 ms | 8.7-16.7 ms |
| GIG mid-song, everything animating, GPU path, median | 0.63 ms | 0.81 ms |
| a knob or pedal change on the board | 27-60 ms | 1.5-4 ms |
| layout audit, 53 panels x 10 sizes | | 0 hard, 0 soft |

**The review found what the audit can't see:** page names in capitals beside others in sentence case, FILM's tab and heading
saying the same thing, one action under two names ("UPLOAD · PRIVATE", "Upload (private)"), "QC" and labels that no longer
exist in hints, "default" on a pedal. All fixed. The skill's "no glows" gives way to the owner's own ask where light says
something (pressed, chosen, hit, won); nothing glows or moves as decoration at rest.

**A second pass** fixed what the first left: the callout's hit green lit up against the dark stage, STUDIO as a page like the
others (Back, no box of its own), a tip that says what a tab's mark means, thousands separators in the mini-games, "samples"
for "quantum", and no green tick beside "the rig is off". Left as they are: the empty lower half of FILM's ready page and
LEARN's stage page, and the names cut short at 640x400 (the audit doesn't flag those).

**The audit had a hole.** TONE scored 100 while it failed to load and drew nothing. A QML load error is now a hard finding.

**Simulated / not measured.** All offscreen: not seen on the owner's screen, no real pedal press, no real camera, no upload,
and no dropout count with the animations running beside the live rig.

**Tests.** `pytest`: 1,145 passed, 9 skipped.

## D117 — "Something is not right in our chain": the two sides of a double are one performance 1.4 ms apart

*Data:* `d117/pairs.csv` (left against right, and their mono sum, per variant), `d117/bands.csv` (third octaves of the renders
and the records). Bench: `d117/chain.py`, `d117/measure.py`.

**Question.** The owner: "I want this to sound literally like Petrucci for the dream theater bank on those albums.
Something is not right in our chain." Which stage is it?

**Hypothesis.** The amps, cabs and EQ are near enough; something after them spoils the sum.

**Method.** The owner's DI through each Dream Theater preset, offline, one stage changed at a time: TONE3000's align and
wobble off, `outputBalance` 0.5 instead of 0.56. Lag and correlation of left and right, third octaves of the mono sum.

**Result.**

| preset | lag, corr | mono dip as it was | align and wobble off |
|---|---|---|---|
| 34 Images and Words | 1.60 ms, −0.51 | −11.3 dB at 565 Hz | −13.2: the two amps are out of polarity |
| 36 Train of Thought | 1.42 ms, +0.66 | −17.8 dB at 317 Hz | −0.3 dB |
| 37 Octavarium | 2.17 ms, −0.37 | −12.3 dB at 448 Hz | −4.1 |
| 33, 35 (one amp) | 0, 1.0 | 0 | 0 |

- A double is one performance delayed about 1.4 ms, so it combs: whole bands of the guitar cancel wherever the two sides
  meet, and it isn't two takes either.
- Train of Thought's lead against the record: 4.06 dB of third-octave error, 1.73 with the align off. Its amp and cab
  need no EQ for this.
- `outputBalance` 0.56 makes the right side about 2.9 dB louder than its trim says.

**Conclusion.** The fault is the doubling, not the amps. Per preset: align off, polarity checked, balance 0.5 with the trims
re-measured (D121). Train of Thought must not be inverted.

**Simulated / not measured.** All offline. Only Train of Thought has a record to compare with here.

## D120 — One effects section in rigd: tails that survive a change, a double that vanishes in mono, 1 % of the cycle

*Data:* `d120/bench.txt` (`rigd fx bench`), `d120/tests.txt` (`cargo test`, the numbers each test prints).
Code: `rig-host/src/fx.rs`, `rig-host/src/fx/`. Design: `docs/board-redesign.md`.

**Question.** Can delay, modulation, double and reverb run once, in stereo, after the amps, with no latency on the guitar,
no tail cut by a sound change, and all of it in series under 0.05 of a 512-frame cycle?

**Hypothesis.** Yes for the delay lines and filters. The reverb decides it: the tails' convolver (uniform 512-frame
partitions) costs the same work each cycle, but a lot of it.

**Method.** All offline.
- Impulses, sines and noise bursts through the section (`fx/tests.rs`). Clicks: a 220 Hz sine while each parameter jumps
  across its range and back, measured as the largest second difference against the sine's level (a step of size s makes s).
- Cost: thread CPU time per cycle, 3 passes of 4,688 cycles, nice 19, with other agents' renders on the machine (load 9).
  "Own max" takes each cycle at its cheapest pass, which leaves out interrupts and neighbors.
- `rigd render` of the heavy instance: the shipped binary against this one, without `fx`.

**Result.**
- Reverb with the tails' convolver, 2 s stereo: 0.047 mean, 0.058 p99 (one pass, 9,375 cycles). That is the whole budget.
  With the response after 8,192 samples in 4,096-frame partitions, their work spread over eight cycles: 0.0042 / 0.0070.

| of the cycle | mean | p99 | own max | max |
|---|---|---|---|---|
| level + double + `tri` + tape delay + 2 s stereo reverb | 0.0080 | 0.0100 | 0.0096 | 0.0781 |
| the same, a new preset every second (3 delays, 3 rooms ringing) | 0.0189 | 0.0250 | 0.0250 | 0.0652 |

- Repeats land on the sample (350 ms, and a dotted eighth at 120) and fall by the feedback to 1e-5.
- Side double: mono sum minus dry −152 dB. Wide: −6 dB.
- A tail across a preset change, or with its block switched off, against one left alone: −198 dB.
- Sharpest corner of any change: −41 dB (`level.db` over its whole 36 dB range). The sine's own is −62.
- EXP B before the tails: heel down, the dry is silent and the tail matches one whose playing stopped (−208 dB). The LSP
  volume plugin steps its gain once per block: a 0.3 s sweep has a corner of −29 dB. With the section rigd draws the line
  itself: −61 dB, at the plugin's own gain within 1e-5.
- No allocation in 2,000 cycles of random CCs, Program Changes and tuner presses.
- Without `fx`, old binary against new: left −130 dB. The right differs by −6.5 dB, but so do two renders by the new
  binary (−5.0): TONE3000's right side varies from run to run (D83). The section's own tests are bit-exact.

**Conclusion.** The section fits in a fifth of its budget, half with changes every second. The single-pass maxima over
0.05 aren't its own work, but only a live run can say what they do beside the rig.

**Simulated / not measured.** Nothing ran live, so there is no xrun count, and nobody has listened to it. The modulation
voicings are estimates, not measured from the pedals they are named after.

**Tests.** `cargo test`: 50 passed.

## D121 — Every preset rebuilt: two sides that add up, effects in rigd, a lead on SW8, and footswitches that hit the right block

*Data:* `d121/image-now.csv` and `image-after.csv` (every preset at load and with SW8), `polarity.csv`, `monofix.csv`,
`fx-bench.txt`. Scripts beside them: `bench.py` (a preset as the pedal plays it, through `rigd render`), `now.py`,
`after.py`, `level.py`, `migrate.py`, `whole.py`. Per-song reasons: each preset's `fx.note`, printed in rigs/RIGS.md.

**Question.** The owner: "Rethink the entire pedal board. The chains... rhythm... lead... clean... delays... choruses...
reverbs... gates... filters." Can every preset keep both sides in mono, carry its song's effects and nobody else's, and
have a lead that is one?

**Hypothesis.** Yes with the effects in rigd (D120): the amps go to 0 ms, doubles become side-only, SW8 a scene.

**Method.** The owner's DI, 15.7 s, through the real TONE3000 in `rigd render`, with the footswitch's own MIDI. `dip` is the
deepest third octave of the mono sum against the two sides' power; `mono_loss` the loudness lost in mono. Three rounds of
leveling with the effects on: −14 LUFS, −15 for cleans and the acoustic, SW8 +3 dB.

**Result.**
- **The footswitches hit the wrong blocks.** TONE3000 counts the blocks a chain has, not its slots, so an empty slot moves every
  later one. On Images and Words SW8 toggled the room; on Octavarium's right side the second delay; on Sweet Child and
  Pride and Joy SW9 did nothing (−120 dB null). Hence "leads" of −1.5 to +1.1 dB in most banks. The builder pads the empty
  slots now, and SW7–SW9 mostly left TONE3000.
- **Polarity.** Maiden Heavy (dip −13.5 → −3.6), Maiden Clean (−27.1 → −1.1), Radiohead (−6.3 → −4.6) and Nirvana (low mids
  −8.7 → −0.7) have two captures out of polarity, so the right is inverted. Radiohead and Nirvana also needed 0.24 ms
  (→ −1.8, −2.1). Djent, Stormblade, Back in Black and the Dream Theater pairs must not be inverted.
- **Effects.** Each song's `fx` object replaces its tails, spread and chorus. A song's PC also turns wah, vibe, octaver and
  harmony off, so nothing leaks from the last one.
- **Images and Words** is built on the Mesa Quad + 2:90 captures (TONE3000 1036), the record's documented preamp and power
  amp, into the same Mesa V30 cab. Raw they are 16 dB lighter than the old pair at 80–100 Hz. With EQ they stay 7–10 dB
  lighter at 50–125 Hz and within about 1.5 dB from 250 Hz to 4 kHz. The old TriAxis pair, polarity fixed, is in
  `rigs/archive/34-images-and-words-triaxis.json`.
- **Cost.** The busiest preset, Purple Rain's lead with everything on: 0.0126 of a cycle, 0.0181 at p99, budget 0.05.

| preset | LUFS | right − left | mono dip | mono loss | SW8 lift |
|---|---|---|---|---|---|
| 00-maiden-heavy | -13.6 → -14.1 | +0.4 → -0.2 | -8.2 → -3.6 | -1.9 → -1.1 | +2.5 → +3.0 |
| 01-maiden-clean | -16.3 → -15.1 | -0.1 → +0.1 | -5.3 → -2.3 | -3.2 → -1.5 | -1.2 → +3.0 |
| 02-maiden-acoustic | -15.4 → -15.0 | +0.2 → +0.3 | -10.3 → -8.2 | -3.4 → -2.5 | -1.3 → +3.0 |
| 03-van-halen-1 | -14.1 → -14.0 | +1.9 → +0.1 | -4.2 → -0.2 | -0.9 → -0.1 | -0.2 → +3.0 |
| 04-van-halen-1984 | -14.1 → -14.0 | +4.2 → +0.0 | -6.6 → -1.1 | -2.7 → -1.0 | -0.1 → +3.0 |
| 05-def-leppard-pyromania | -13.4 → -14.0 | +2.7 → -0.5 | -14.0 → -1.6 | -4.0 → -1.3 | -0.1 → +3.0 |
| 06-def-leppard-hysteria | -13.4 → -14.0 | +4.3 → -0.3 | -8.9 → -1.6 | -3.1 → -1.5 | +0.2 → +3.0 |
| 07-u2-streets | -15.1 → -15.0 | +2.9 → +0.2 | -13.2 → -0.8 | -4.5 → -0.6 | -0.1 → +3.0 |
| 08-comfortably-numb | -14.5 → -14.0 | +4.1 → -0.1 | -7.5 → -0.7 | -3.0 → -0.4 | -0.2 → +3.0 |
| 09-radiohead | -13.8 → -14.0 | +2.7 → +0.1 | -3.0 → -1.8 | -1.2 → -0.7 | +1.8 → +3.0 |
| 10-nirvana | -14.0 → -13.9 | +0.7 → +0.0 | -12.5 → -2.1 | -2.5 → -0.6 | -0.1 → +3.0 |
| 11-djent | -14.0 → -14.0 | +0.6 → -0.0 | -12.4 → -7.8 | -3.2 → -2.5 | -0.5 → +3.0 |
| 12-purple-rain | -15.8 → -15.0 | +4.2 → -0.1 | -7.3 → -0.3 | -2.6 → -0.1 | -0.9 → +3.0 |
| 13-satan-full-rig | -13.2 → -13.9 | +0.0 → +0.0 | +0.0 → +0.0 | +0.0 → +0.0 | -0.3 → +3.0 |
| 14-satan-50-modern | -14.0 → -14.0 | +0.0 → +0.0 | +0.0 → +0.0 | +0.0 → +0.0 | -0.3 → +3.0 |
| 15-satan-50-low-tuned | -14.0 → -14.0 | +0.0 → +0.0 | +0.0 → +0.0 | +0.0 → +0.0 | -1.0 → +3.0 |
| 16-satan-50-lead | -13.7 → -14.0 | +0.0 → +0.0 | +0.0 → +0.0 | +0.0 → +0.0 | -1.5 → +3.0 |
| 17-stormblade | -13.8 → -14.0 | +0.2 → +0.0 | -18.1 → -1.1 | -3.9 → -0.2 | -1.1 → +3.0 |
| 18-is-this-love | -15.7 → -15.1 | +2.9 → -0.2 | -12.9 → -2.5 | -3.1 → -1.2 | +0.1 → +3.0 |
| 19-rule-the-world | -15.3 → -15.0 | +3.6 → +0.1 | -8.1 → -2.6 | -2.6 → -1.2 | -0.6 → +2.9 |
| 20-every-breath | -15.3 → -14.9 | +2.9 → -0.0 | -14.6 → -13.0 | -3.4 → -3.2 | -0.1 → +2.9 |
| 21-hysteria-clean | -15.5 → -15.0 | +4.3 → +0.1 | -7.9 → -1.5 | -2.8 → -0.9 | +1.1 → +3.0 |
| 22-this-charming-man | -15.5 → -15.1 | +3.9 → +0.1 | -7.1 → -1.2 | -2.5 → -0.6 | -0.5 → +3.0 |
| 23-whos-crying-now | -14.5 → -14.0 | +0.0 → +0.1 | +0.0 → -0.4 | +0.0 → -0.2 | -1.4 → +3.1 |
| 24-sweet-child | -14.0 → -14.0 | +0.0 → +0.1 | +0.0 → -0.1 | +0.0 → -0.1 | -0.3 → +3.0 |
| 25-crazy-train | -14.3 → -14.1 | +0.0 → -0.4 | +0.0 → -1.7 | +0.0 → -1.4 | +1.0 → +3.0 |
| 26-master-of-puppets | -14.0 → -14.0 | +2.9 → +0.2 | -14.7 → -1.7 | -2.8 → -1.4 | -0.0 → +3.0 |
| 27-eruption | -14.0 → -14.0 | +2.0 → +0.1 | -4.3 → -0.2 | -0.9 → -0.1 | -0.2 → +3.0 |
| 28-pride-and-joy | -14.0 → -14.0 | +1.1 → -0.1 | -1.9 → -3.2 | -0.7 → -0.6 | -0.2 → +3.0 |
| 29-voodoo-child | -14.4 → -14.0 | +0.0 → -0.0 | +0.0 → -0.1 | +0.0 → -0.1 | +0.7 → +3.0 |
| 30-bohemian-rhapsody | -13.8 → -14.0 | +0.0 → -0.1 | +0.0 → -0.2 | +0.0 → -0.1 | +0.3 → +3.0 |
| 31-whole-lotta-love | -13.7 → -14.0 | +0.0 → -0.1 | +0.0 → -0.2 | +0.0 → -0.1 | +0.2 → +3.0 |
| 32-back-in-black | -13.9 → -14.0 | -0.1 → +0.2 | -8.5 → -5.3 | -3.3 → -2.9 | +0.5 → +3.0 |
| 33-iw-clean | -16.2 → -15.0 | +0.3 → +0.0 | -9.6 → -3.9 | -1.7 → -0.9 | +4.6 → +3.1 |
| 34-images-and-words | -13.8 → -14.0 | -0.0 → +0.2 | -12.1 → -4.0 | -2.4 → -1.6 | +1.9 → +3.0 |
| 35-tot-clean | -16.7 → -15.0 | +0.2 → -0.4 | -5.9 → -1.1 | -1.1 → -0.5 | +6.5 → +3.1 |
| 36-train-of-thought | -13.9 → -14.1 | -0.3 → +0.4 | -19.8 → -1.2 | -3.2 → -1.0 | +2.6 → +3.0 |
| 37-octavarium | -13.8 → -14.0 | +0.0 → +0.2 | -12.5 → -4.0 | -2.6 → -1.6 | +1.1 → +3.0 |

Six one-amp presets were exactly mono and now have a little stereo from the room or the double (Crazy Train loses 1.4 dB
in mono, the others up to 0.24). Pride and Joy's deepest third is 1.3 dB deeper, though it loses less overall. Every Breath
keeps `jc120`, dry left and chorused right, because the record is documented so; it costs 13 dB at 100 Hz in mono.

**Conclusion.** The chain's faults were the doubled delay, two amps in opposite polarity, and switches on the wrong blocks.
All three are measured and gone offline. Whether the effects are right for each song is for the owner's ears.

**Simulated / not measured.** Nothing ran live. How close Images and Words is to the album is unmeasured: there is no copy of
the record here, and its shipped EQ is a step past the variant whose spectrum was measured. The cleans and several leads
touch the −1 dBFS limiter on this DI. Not modeled: the rotary, Radiohead's two separate delays, the dry guitar panned away
from its chamber, a second amp for a lead. Qtractor, the fallback, plays the dry amps: no delay, double, modulation, reverb
or lead scene.

**Tests.** `cargo test`: 55 passed. the whole suite with the layout audit: 1088 passed, 9 skipped.

## D122 — A downshift whose attacks aren't late: rigd's own shifter, off until asked for

*Data:* `d122/bench.csv` (every engine, -4/-1/-2/-5), `d122/render.csv` (through the rig), `d122/arp.csv`, `d122/cpu.csv`.
*Code:* `rig-host/src/shift.rs`; `d122/bench.py`, `cand.cpp` (the open-source engines), `render.py`, `arp.py`, `cpu.py`.

**Question.** The owner plays C-standard songs with the rig at -4 and asked for "a better plugin that has near zero
latency". Is there a free, native one? If not, what can be built?

**What physics allows.** A shifted note can *start* at once: its first instant is the same pick noise. What can't be had at
once is the pitch. A low B repeats every 16.2 ms and a low B power chord every 32 ms, and nothing can tell partials that
close apart, or repeat a whole period of them, sooner than that. A spectral shifter pays it as delay on everything (its
window). A time-domain one pays it as splices in the sustain: read slower, fall behind, jump forward by a whole period. So
"near zero" can be true of the attack; the ringing part of the note runs up to 45 ms behind and is spliced.

**Survey.** Windows and delays are the makers' or the source code's; "bench" is ours below.

| | License | How | Delay |
|---|---|---|---|
| TONE3000 v0.0.14 `PitchShift.cpp` (today; also the MOD SpliceShifter LV2 and RicocheT3K) | MIT | splices, H949 style, re-sync on attacks | 2 ms floor, 30 ms window |
| gx_detune (guitarix 0.47.0; the whammy, D39) | GPL | phase vocoder | bench 12 ms, nothing over 6 kHz |
| x42 fat1 | GPL | monophonic autotune, ±2 st | bench 23 ms |
| Rubber Band 4.0.0 Live / R3 / R2 | GPL or paid | phase vocoder | its docs: Live is "50ms or more" |
| Signalsmith Stretch 1.4.0 | MIT | phase vocoder, any window | its window |
| SoundTouch 2.4.1 | LGPL 2.1 | WSOLA | bench 35-48 ms |
| Faust `ef.transpose` | open library | two crossfaded taps, no search | bench 15 ms on average, up to the window |
| ERB filter bank: Thuillier (Aalto thesis), terrarium-poly-octave v1.0.0 | MIT (code) | phase scaled per band; exact for octaves only | bench 1.5 ms, body 19 ms |
| MOD Drop, Capo, Super Whammy | GPL | phase vocoder over several blocks | not built (needs Armadillo) |
| Rakarrack (rkrlv2) | GPL | Bernsee's STFT | not run |
| ZynAddSubFX | GPL | no pitch-shift effect in its effects source | — |
| Pedals: DigiTech Drop, for one | closed | probably splices (TONE3000's docs) | 12-17 ms as quoted by guitarpedalx.com, method not given |

Mertens (HAW Hamburg thesis) reaches the same limits: 43-85 ms for a phase vocoder on polyphonic guitar, over 50 ms in the
low bands of a filter bank, and 7 to over 20 ms measured on a Kemper.

**Hypothesis.** TONE3000's late attacks are its detector's, not the method's: it ignores attacks while a splice fades
(30-120 ms), so a pick that lands there waits for the next splice. A splice shifter that always lets an attack through will
have it on time and keep today's sustain.

**Method.** `shift.rs` keeps TONE3000's splice search and changes three things. An attack overrides any fade (1.5 ms). The
detector (5 kHz energy, or what a linear predictor can't foresee) hears the whole cycle before the cycle's output is made
and goes back to where the attack began. The delay line may be 45 ms deep, so a low B power chord's 32 ms period fits.
Bench: 294 synthetic picks (30 plucks, 60 re-picked, 60 soft and loud, 64 palm mutes, 80 of a fast run) and 327 picks of
the owner's own playing (two DIs, the As I Am solo, the In the Name of God unison); delay = pick noise out minus in; chords
measured off the shifted partials. "Today" is the MOD build of TONE3000's engine; the real plugin agrees (below).

**Result, at -4.**

| ms: median / p90 / worst | synthetic picks | over 8 ms, missed | played picks | over 8 ms, missed | off E5 | off low B5 | off E9 | CPU per cycle |
|---|---|---|---|---|---|---|---|---|
| **rigd shift.rs** | 0.09 / 0.15 / 0.4 | 0, 0 of 294 | 0.09 / 0.59 / 7.0 | 0, 0 of 327 | -43 dB | -40 | -28 | 45 µs |
| today, 30 ms | 6.5 / 29.8 / 44.1 | 121, 23 | 20.3 / 33.8 / 43.4 | 214, 5 | -42 | -17 | -17 | 14 |
| its 20 ms window | 11.5 / 20.3 / 26.1 | 179, 17 | 17.0 / 24.6 / 43.2 | 252, 5 | -10 | -7 | -13 | 14 |
| ERB filter bank | 1.5 / 2.4 / 5.0 | 0, 122 | 3.2 / 5.2 / 10.4 | 1, 0 (43 doubled) | -19 | -15 | -21 | 3335 |
| gx_detune | 12.2 / 14.4 / 15.3 | 42, 236 | 11.8 / 13.7 / 43.5 | 315, 4 | -4 | -2 | -3 | 26 |
| Faust | 15.3 / 24.8 / 27.3 | 212, 30 | 15.5 / 24.8 / 46.9 | 256, 10 | -7 | -10 | -11 | 5 |
| Signalsmith 30 ms | 30 | all | 30 | 295, 2 | -3 | -2 | -2 | 36 |
| SoundTouch short | 36 | 273, 17 | 35 | 275, 16 | -3 | -2 | -2 | 25 |
| Rubber Band Live | 51 (body) | | | | -3 | -3 | -10 | 237 |
| Signalsmith 60 / 120 ms | 60 / 120 (body) | | | | -7 / -9 | -6 / -12 | -5 / -12 | 64 / 1 |
| Rubber Band R3 | 119 (body) | | | | -45 | -31 | -19 | 333 |

- Low B held at -4: level spread 0.36 dB, pitch 0.9 cents, both the same as today's. Tone against an ideal shift: 0.26-0.46 dB
  rms by third octave (today 0.22-0.33), and 0.7-1.2 dB louder (today 0.1-0.6).
- At -1, -2 and -5 every synthetic pick is within 0.4 ms. Of the 327 played, one per shift is past 8 ms: 8.3, 17.1 and
  9.0 ms, picks too soft for the detector. A pick it doesn't hear is as late as the ringing note is.
- The metric flags one double at -4, and a wider version of it flagged 8. Each was plotted: the next real pick, 27-49 ms on.
- With 256-frame cycles the numbers are the same. CPU p99 is 165 µs of the 10,667 µs cycle (a splice search).
- **Through the rig** (`rigd render`, the real TONE3000 plugin, no amp): added to the 30 plucks 0.06 ms median, 0.7 worst;
  today 2.65 and 37.9. Re-picked: 0.13 and 0.7; today 15.4 and 31.3, 1 of 60 missed.
- **Through Train of Thought's amp:** E5 off the grid -49.7 dB (today -48.5, unshifted -59.9), low B5 -48.0 (today -12.6,
  unshifted -59.6). Tone within 0.64 dB of today's in every third, level within 0.32.
- **Worse than today:** a let-ring arpeggio at -4 is 1.0 dB (E9) and 3.8 dB (low B) dirtier, because every new pick
  re-syncs the notes still ringing under it. Landing 3-5 ms after the attack won back 1.2 dB; the attack was kept.
- **Off** (`downshift` absent or `tone3000`): no code of it runs. Against the binary before this change the left channel
  nulls to -128 dBFS peak, as the old binary does against itself. (The right one is TONE3000's own random doubler.)
- `cargo test`: 33 pass, 6 new. 0 st is bit-exact; pitch within 1 cent at -1 to -12; 40 picks once and within 3 ms at three
  spacings, five cycle lengths and three shifts; no step on a live change, even one that turns back inside its fade.

**Where it sits.** Per instance, right before TONE3000, where TONE3000's own shifter is, and not once in the shared front
end: the harmony's voices are tuned to the played scale and must hear the unshifted guitar, and the wah keeps its place.
The instances run side by side, so a cycle pays it once.

**Using it.** The word `rigd` in `~/Music/fcb-rig/downshift`, then one rig start (`export.py` writes it to rigd's config).
TUNING -4 then works as before, live. A shift up stays TONE3000's.

**Conclusion.** Hypothesis confirmed: nothing free beats today's, and today's lateness was its detector. rigd's shifter puts
the attack on time and cleans up low power chords, for a slightly dirtier let-ring arpeggio.

**Simulated / not measured.** All offline: nobody has played or heard it, and it hasn't run on the live rig. "On time" is
relative to the cycle the rig already has. The detector looks ahead inside the cycle, so much shorter cycles than 256 were only
unit tested (64). Synthetic chords stand in for played ones in the off-partial numbers. CPU was measured alone at nice 19, not
beside TONE3000. The ERB bank is our reading of the thesis for ratios it wasn't meant for.

## D124 — TUNING stacked to -8 on a preset change; a real tab for As I Am

- **Question:** the owner heard the pitch shift stack when switching presets, a day after rigd took the downshift over (D122). And GIG's As I Am tab was a guess, full of the keyboards: they asked for a real one.
- **Hypothesis:** GuitarMood writes the tuning into every preset file, so a Program Change turns TONE3000's own shifter on under rigd's. D33 said no Program Change moves that shifter, so this had to be shown.
- **Method, pitch:** `rigd render` with the real TONE3000 in a scratch HOME, every preset file at -4, a 220 Hz pluck twice a second, two clean presets (PC 33 and 35) loaded in turn at 4, 8, 12, 16 and 20 s; the output's pitch each second (`d124/pitch.py`, `d124/stack.csv`). Two starts: at 0 and retuned to -4 by GuitarMood's message, and started at -4.
- **Result, pitch:** the installed rigd plays -4, then -8 from the first changes on to the end, in both runs. *D33's rule doesn't hold here: a Program Change does set TONE3000's shifter*, to what the preset's file says, and to 0 when the file says nothing (files with the two params removed: +2 fell to 0).
- **Fix, pitch:** TUNING is the rig's, never a preset's (the owner). A preset file now carries no shift while rigd plays the downshift, so there is nothing to add up. A shift up is still TONE3000's, so there the file carries the same shift it's already playing. The rig's start takes the whole tuning from tone.csv, and rigd compares TONE3000's shifter with the one it set every 10 ms and puts it back if a stale file moved it.
- **Result, fixed:** presets and start states written by the real code, two distorted and two clean presets in turn (PC 34, 36, 33, 35): -4 at TUNING -4 and +2 at TUNING +2, ±0.3, in every window with sound. The windows left empty in the CSV are the silence while a distorted preset loads, longer offline than live because a render runs faster than the loader.
- **Method and result, tab:** a Guitar Pro file from Ultimate Guitar, kept out of the repo. Three things in our reader were wrong for it. The tempo change was written on the drum track (first fit: 34 % of the notes found near the record's, now 73 %). The solo is on the second guitar's track, so a silent bar of the kept guitar now takes the bar another guitar on the same strings plays. And bending every bar to the transcription chased wrong notes, up to 0.19 s off: a record on a click now gets the file's own clock with a slow lean, laid on the drum stem. Bar lines within 25 ms of a drum hit: 44 % bent, 66 % even, 72 % on the drums; the average attack at a bar line went from 38 ms before it to 4 ms.
- **Also:** GIG re-fingered a real tab for B E A D G B E when a song started at TUNING 0 (D115's rule for guesses). A real tab now keeps the record's strings at any TUNING.
- **Not measured:** the live rig (all renders are offline); whether the fan-made tab is right note for note.

## D125 — Blood 0.0.23 on this laptop: the first module matches, builds are fast, the realtime trial fails its limits and so does Rust

*Data:* `d125/`: `compile.csv`, `realtime.csv`, `side-by-side.txt`, and the trial's sources and limits in `realtime/`. The plan is `docs/blood-port.md`.

- **Question:** can Blood replace this repo's Python and Rust? First: does it run here, does a ported module give the same answers, how fast does it build, and can its code be an audio callback?
- **Hypothesis:** pure logic ports exactly. A callback that allocates nothing keeps up with Rust, because both compile through LLVM.
- **Method, module:** `live_levels.py` ported to `blood/live_levels/` and run against golden data written from the Python, then against 5,000 more made-up riffs. Then the same 19 mistakes put in one at a time.
- **Result, module:** 6,060 golden checks and 420,973 more, 0 wrong. 17 of the 19 mistakes are caught, the same ones as in Python. The other two remove rounding margins that no case reaches.
- **Method, builds:** each build called directly at nice 19, three clean runs with an empty cache and five with one line changed; every change was checked to alter the binary. The large project is `live_levels` 38 times with every function made different, because Blood may compile identical ones once.
- **Result, builds:** 9,812 lines: one-line check 0.03 s, one-line optimized build 0.49-0.53 s, clean optimized build 2.25-2.28 s. rigd (7,971 lines of Rust): 0.32-0.39 s, 8.7-17.2 s and 14.5 s. rigd is heavier code with about a hundred crates, so this isn't a like-for-like race. A first set of Blood times was thrown away: the script that watched for a live rig rounded them up to 0.3 s steps.
- **Method, callback:** a C program's SCHED_FIFO thread calls eight stereo two-pole cuts (rigd's `Filter::pole`) once per block at 64, 128 and 1024 frames, 40 s each, Blood and Rust in turn, three times, counting every malloc. Limits written down first (`realtime/limits.txt`).
- **Result, callback:** the samples are bit-identical and nothing is allocated after the first call. The median of the 99.9th percentiles is 1.34, 0.85 and 1.11 times Rust's (limit 1.5). *The worst-case limit fails*: 10 % of the period allowed, 21-36 % reached at 64 frames and up to 16 % at 128, with one late block. Rust fails it too: up to 19 % and 11 %, four late blocks. Both in one thread, one picked at random per block (180 s a size): over 10 % at 64 frames for 9 of 67,423 Blood calls and 7 of 67,577 Rust calls.
- **Conclusion:** *the module and build speed hold up; the realtime trial is a fail as specified.* The long calls look like the laptop's, since Rust has them too, but the side-by-side run came after the verdict and doesn't change it.
- **Not measured:** JACK, PipeWire or TONE3000 beside the callback, runs longer than 3 minutes, and how fast real audio code builds in Blood. What interrupted the thread wasn't traced.

## D126 — rigd's cut filter in Blood gives the same bits, costs 19 % more CPU in the effects, and rebuilds no faster inside rigd

*Data:* `d126/`: `realtime.csv`, `slow-64.csv`, `parity.csv`, `cpu.csv`, `compile.csv`. *Code:* `blood/cut/`, `rig-host/build.rs`, `rig-host/src/fx/blood.rs`; `d126/realtime/host3.c`, `parity.py`, `compile/`. Limits, written first: `realtime/limits.txt`, `parity-limits.txt`.

- **Question:** does Blood get interrupted more than Rust on this laptop, and by what? Can one real rigd stage move to Blood with the same sound, and does that make rebuilds faster?
- **Hypothesis:** the slow calls are the laptop's, the filter ports exactly, and a one-line change rebuilds faster.
- **Method, realtime:** D125's callback in one SCHED_FIFO 83 thread, Blood or Rust at random per block, with cycle counters around each call. 83 is PipeWire's default, which the rig's config leaves alone; it wasn't read off a running rigd. "No worse" = the 95 % interval of Blood's rate minus Rust's ends at or under 0.03 % of calls. D125's fail stands.
- **Result, realtime:** *64 frames pass* (10 min): over 10 % of the period in 6 of 225,381 Blood calls and 4 of 224,619 Rust calls (difference -0.002 to +0.004 %), late blocks also 6 and 4, p99.9 74.2 and 69.8 µs, worst 310 and 302 µs. *128 frames pass* (10 min): none slow or late in 112,896 and 112,104, p99.9 120.5 and 115.2 µs, worst 211 and 217. *1024 frames aren't judged:* the 20-minute run was stopped at the owner's request, because the test took too long. A 45 s smoke check had none slow or late in 1,093 and 1,016. So the test as written has no overall verdict.
- **Cause:** seven of the ten slow calls sat on an efficiency core idling at 0.4 GHz and spent most of their time outside the program, in the kernel or an interrupt. The other three took 300 µs on CPU 3 at 5 GHz, with the usual instructions but about 1.55 million cycles: the core stalled, reason unknown. No call was switched out. The ten late blocks were all short calls (1-4 µs) whose thread woke late, so the language didn't cause them. Which interrupt it was is unknown: that diagnostic was dropped with the long run.
- **Method, filter:** `Filter` from `fx/dsp.rs`, the smallest stage with state and a test, built by `cargo build --features blood` into a static library and linked in. Off by default, and then no Blood compiler is needed. Tolerance: none, every sample's 32 bits.
- **Result, filter:** *pass.* 25 effect renders (`rigd fx render`, 20 s of synthetic guitar, knobs moving and presets changing) and `rigd render` through TONE3000, heavy and clean: 0 samples differ of 52 million. The control, a cut 0.1 % off, differs in 1.9 million. `cargo test`: 62 pass by default and 63 with Blood; the extra one holds both filters bit for bit through 400 random runs. Five Blood tests pass.
- **Result, CPU:** *worse.* `rigd fx bench`, two runs each: all effects in series 1.19 times Rust's (0.0087 of a cycle against 0.0073), single blocks up to 1.45 times. Probably the crossing: Blood is called once per sample, where Rust inlines. Not isolated. The plan asks for no more CPU, so this doesn't replace the Rust filter yet.
- **Result, rebuilds:** one line of the same filter, median of three. Alone, optimized: Rust 0.09 s, Blood 0.17 s. rigd rebuilt and linked: Rust 14.4 s (9.9-20.0), Blood 15.9 s (8.9-17.5), because cargo recompiles all of rigd when a linked library changes. Check only: Blood's filter 0.03 s, all of rigd 0.53 s, which isn't like for like.
- **Conclusion:** Blood is safe to try for audio math, and exact. Moving rigd one linked filter at a time won't bring faster rebuilds: that takes whole stages called per block, in a library rigd loads instead of links, so a change rebuilds only that library (0.19 s for this one).
- **Not measured:** the live rig, JACK or PipeWire around the callback, 1024 frames for long enough to judge, and the loaded-library route inside rigd.

## D127 — A tab whose sections are each a little off the record's tempo: In the Name of God

(D125 and D126 are the Blood port's, on its branch.)

- **Question:** the reader that laid As I Am on its record (D124) put In the Name of God's tab up to 2.6 s off in the first half. Why, and what fixes it?
- **Hypothesis:** the file's tempos (72 to 218 BPM over 14 minutes) are each a little off the record's, and one offset and one scale for the whole song can't hold them.
- **Method:** a Guitar Pro file from Ultimate Guitar, kept out of the repo. Each stretch of up to 16 bars was scored against the transcribed guitar over ±3 s and ±3 % of tempo. Then `_section_clocks`: pieces of up to 8 bars, each at its own steady tempo and starting where the last one ended (Viterbi over start and tempo, 95-105 %), used only when it finds more notes within 40 ms than bending every bar does.
- **Result:** the best fits sat 1-3 % and up to 2.6 s away from the first placement. Notes found within 120 ms: 63 % before, 81 % after. Bars of one tempo now come out even (2.24-2.25 s through the verse). The bars ran a median 17 ms after the drums, by a different amount in each part, so the drums are read in stretches of 48 bars: bar lines within 25 ms of a drum hit went from 43 % to 51 %. As I Am comes out as before (73 %, offset -5.595 s).
- **Not measured:** by ear or by playing; whether the fan-made tab is right note for note. The weakest stretches (around 1:04, 1:58, 2:24, 3:32 to 4:16, 5:15 and 11:06, 12 bars each) find 53-66 % of the notes, which can be the tab, the transcription or both.

## D128 — Why D126's Blood filter was slow: one guarded call per sample. Called per block, it beats the Rust the rig ships

*Data:* `d128/`: `filter.csv` (the filter alone), `cpu.csv` (rigd's effects), `parity-blood.csv`, `parity-rust.csv`. *Code:* `blood/cut/`, `rig-host/src/fx/`, `d128/bench.c`, `d128/cut.rs` (the Rust partners).

- **Question:** what costs D126's extra CPU, and can the Blood filter beat the Rust one with the same bits?
- **Method:** each variant alone on one pinned core, 200 rounds in random order, outputs compared bit for bit, machine code read with `objdump`. Then all of rigd's effects, two runs a build in random order on one fast core.
- **Cause:** every `@export` first looks up the thread's state and calls `_setjmp`, so that a trap returns to C instead of ending the program. We entered it once per sample and filter. A two-pole cut took 60 cycles per sample that way, 20 through the same kind of call in Rust, and 14 inlined in Rust. With one call per block the two languages were level before any tuning (2.50 and 2.46 ns for one pole, 2.78 and 2.78 for two). Flags weren't it: Blood already built optimized for x86-64-v3, and Rust gained nothing from v3 with overflow checks.
- **Fix:** the effects hand over a block of left/right pairs, both sides run in one SIMD register, and a low cut and the high cut after it share one pass. The state stays in registers, and the loops hold no bounds or overflow checks. Wrapping index math is allowed only where the length is checked to be under 2^48 on entry.
- **Result, against today's shipped Rust** (ns per sample, 32 at a time, fast core / efficiency core): two-pole low cut 2.50 for 2.78 / 3.78 for 4.68; low and high cut 2.85 for 4.08 / 4.05 for 8.88; with a two-pole high cut 3.07 for 4.94 / 4.41 for 10.97. The 10th to 90th percentiles are within about 7 % of these. *This win is the algorithm's, not the language's.*
- **Result, against Rust with the same algorithm and flags:** Blood is *behind* on the pairs, by 15-19 %, and level on the single filter (-4 to +2 %). Part is the call: at 512 frames a call the pairs are 6-7 % behind and the single filter 3 % ahead. The rest is about one cycle per sample that we haven't explained; the loop holds no checks.
- **Result, all of rigd's effects:** all in series 0.94 of shipped Rust's CPU (D126: 1.19), tape delay 0.76, BBD delay 0.70, `ce1` chorus 0.74. The level block costs *more*, 0.0005 for 0.0004 of a cycle, in Rust too: the samples are now copied into pairs and back. Against the same algorithm in Rust: 1.02.
- **Parity:** `rigd` with Blood, and the default build with its new block loops, against the shipped one: 0 samples differ in 29 effect renders each, and Blood also in the heavy and clean renders through TONE3000. The control fails as it should. `cargo test` 62 and 63 pass, five Blood tests pass, lint is clean.
- **Where we weren't following Blood's docs:** an export per sample, speed judged against a Rust build with other flags, no `blood lint` on the filter, literal suffixes and bare names the style guide advises against, and no SIMD.
- **Changed outside the switch:** the default Rust build calls its filter per block too. Same bits; its own CPU wasn't timed.
- **Not tried:** `--pgo`, `blood profile`, a form with other rounding. `--opt 3`, `--lto full` and `BLOOD_CPU=native` changed nothing. Nothing ran on the live rig.

## D129 — rigd's effects in one Blood library, loaded at start: an edit plays after 0.6 s instead of 8

*Data:* `d129/`: `edit.csv`, `cpu.csv`, `parity-blood.csv`, `parity-rust.csv`. *Code:* `blood/rigfx/`, `rig-host/src/fx/library.rs`, `d129/edit.py`, `d126/parity.py`. It replaces D126's static library, `blood/cut` and the `blood` feature, which are in the history at `6d1bd2d`.

- **Question:** D126 left cargo rebuilding all of rigd for each Blood change. Does a library that rigd opens at start fix that, with the same bits, no more CPU and a safe way out of a trap?
- **Hypothesis:** yes, if rigd makes one call per block for a whole chain, since each entry costs about 40 cycles (D128).
- **Method:** `RIGD_FX_LIB=/path/librigfx.so` turns it on, and without it rigd is all Rust. Two calls per block: `fx_front` (level, double, modulation) and `fx_delay`. They are two because the compressor and EXP B sit between them. Synthetic input, all offline.
- **Result, edit to sound:** one line of the delay changed, built, rigd started and half a second rendered, four rounds each way in turn: Rust median 8.17 s (8.01-8.31), Blood 0.60 s (0.58-0.61). A round counts only if the sound changed. Starting the live rig with its TONE3000s comes on top, the same both ways, and isn't in these numbers.
- **Done:** level and mids, double, all seven modulations, delay. **Still Rust:** the reverb. Its convolver runs on the RustFFT crates, so the same bits would need their exact order of AVX operations. A Blood FFT can be right to about -120 dBFS instead, which is a different promise.
- **Parity:** main's rigd against the library, and against this branch's default build: 0 samples differ in 29 renders each. The control (low cut 0.1 % off) differs. So does a library with one wrong constant, in the double, in the `ce2` chorus and in the tape's wow, each only in the renders that use it. That also shows the library was really the one playing.
- **CPU, share of a cycle against main's Rust** (three runs in shuffled order, one pinned fast core, steps of 0.0001): all in series 0.89 (0.0064 for 0.0072), a new preset every second 0.87, delay 0.58-0.73, double 0.83-0.88, chorus 0.78-0.92, level and flanger the same. The phaser is one step dearer (0.0009 for 0.0008).
- **The default Rust build,** which D128 had changed without timing: same bits as main, all in series 0.97, tape delay 0.82. **The level block is dearer, 0.0006 for 0.0004.**
- **A trap half way through a block,** forced in `fx_front` and in `fx_delay`: that block and all later ones play in Rust, from the dry input. rigd never calls the library again and logs one line. At the seam the largest step between samples was 0.19, where Rust alone has 0.18 to 0.19 and up to 0.39 elsewhere. The repeats that were sounding are let down over one block, and Rust's delay starts empty. The block took 43-49 us (24-28 before it) of 10,667, with no allocation by rigd.
- **A library that is missing, has no `fx_abi`, or has another version:** rigd says so in its log and plays all in Rust.
- **Not covered:** a loop that never ends isn't a trap, so nothing catches it. The allocation count sees rigd's allocator, not Blood's or the C library's. Nothing ran on the live rig, and no realtime test was run with the library.
- **Careful:** the double and the modulation went in as one commit.

## D130 — The reverb in Blood too, -138.5 dBFS from Rust's at worst, and the whole library in a paced realtime run

*Data:* `d130/`: `reverb.csv`, `parity-blood.csv`, `parity-rust.csv`, `pace.csv`, `cpu.csv`. *Code:* `blood/rigfx/{fft,reverb}.blood`, `rigd fx pace` (`rig-host/src/fx/bench.rs`), `d130/{reverb.py,pace.py,heap.c}`. Limits, written before the paced runs: `d130/limits.txt`.

- **Question:** does a Blood reverb with its own Fourier transform stay within the plan's -120 dBFS of Rust's, and is the whole library fit for a trial on the live rig?
- **Method:** the same convolver plan as Rust (512-frame parts for the first 8192 samples, 4096-frame parts spread over the cycles). Left and right go through one complex transform instead of two real ones. Predelay, cuts, send and room changes keep Rust's arithmetic.
- **Result, the reverb:** 31 of the owner's presets with their own impulse responses, and six runs with another preset every 0.31 or 0.7 s in mid-tail: at worst -144.5 dBFS (peak), in both. On D126's synthetic cases at worst -138.5, with every effect on. The control, Rust with the reverb 0.00007 dB louder, ends at -119.0 and fails.
- **Everything else** is still bit for bit: 0 samples differ in the 24 renders without reverb. This branch's default Rust build: 0 in all 29.
- **Result, realtime** (SCHED_FIFO 83, 60 s each, all effects, Blood and Rust in random order every period, with preset, lead, knob and tuner changes), in microseconds:

| frames (period) | language | calls | median | p99 | p99.9 | worst | over 10 % of the period | late |
|---|---|---|---|---|---|---|---|---|
| 1024 (21,333) | Blood | 2,718 | 401 | 702 | 838 | 1,139 | 0 | 0 |
| | Rust | 2,718 | 467 | 799 | 948 | 1,181 | 0 | 0 |
| 128 (2,667) | Blood | 21,750 | 63 | 314 | 381 | 543 | 641 | 0 |
| | Rust | 21,750 | 77 | 331 | 420 | 1,329 | 742 | 0 |

  Both sizes pass all four limits. At 1024 the slow-call limit could only be "no more than Rust", as `limits.txt` says.
- **Heap:** 0 calls on the audio thread after warm-up. The library makes one on its first call from a new thread, for its per-thread state, so one per start. The count covers malloc and its family, mmap, munmap, madvise and mprotect.
- **CPU:** other jobs were using the machine, and one build's runs differed up to fivefold, so only the fastest of three runs a build is worth reading: all in series 0.0060 of a cycle for main's 0.0076, true-stereo reverb 0.0039 for 0.0063. `cpu.csv` has every run.
- **The level block** in the default Rust build: main's single loop is back, and the fastest run is main's 0.0004 again (D129: 0.0006). In Blood it was level with main already.
- **The phaser,** one try: its feedback limiter now stays in one register. It still takes 0.0009 for main's 0.0008, one step of the table. Each sample waits for four filters in a row on the sample before it, so there is little to run side by side. That is our reading, not a measurement. Left there.
- **A trap** with a reverb sounding: as in D129, Rust's effects play on, no click, one log line. The block took 102-246 us.
- **If audio code never returns** (read from the config and rigd's source, not tried): in any language, the effects, a plugin or a TONE3000 alike, that thread spins at FIFO 83 and rigd's sound stops until rigd is killed. Nothing ends it: `rt.time` has no limit, `sched_rt_runtime_us` equals the period (so the kernel's realtime cap is off), and rigd's unit has neither a watchdog nor `Restart`. rigd's main loop goes on and logs nothing. Closing the rig probably hangs too, until systemd kills it.
- **Smallest guard, proposed and not built:** each of rigd's three audio callbacks stores the time when it starts and 0 when it ends. The main loop, which wakes every 10 ms anyway, logs the callback's name and calls `abort()` when one has been inside for over 1 s. With `Restart=on-failure` on the unit, the rig is back after its normal loading time. About 20 lines, but they change the live app for every build, and `Restart` needs a check against how GuitarMood closes the rig.
- **Not covered:** the live rig, PipeWire's own thread, TONE3000 beside it, the owner's ears, runs over 60 s.

## D131 — A stuck audio callback ends rigd after a second, and it comes back with the Rust effects

*Data:* `d131/runs.csv`. *Code:* `rig-host/src/watch.rs`, `RIGD_RESTART` in `qtractor_rig.py`.

- **Question:** D130 found that audio code which never returns silences the rig until someone kills rigd. Can rigd notice, restart once and not walk into it again, without ever firing on a healthy rig?
- **How it works:** each callback adds 1 to an atomic when it starts and 1 when it ends, with no lock, allocation or clock. A thread outside the audio looks every 100 ms. After ten looks in a row that find the same call still running, it logs which callback and aborts, without a core dump. It counts looks, not time, so a night's sleep is one look. It covers TONE3000 and the other plugins too, not only Blood. Only `rigd run` has it, never the offline commands.
- **Coming back:** `up` now starts the unit with `Restart=on-abnormal`, at most three starts in five minutes. A config error or a missing audio server is no reason to restart. Before rigd uses a Blood library it leaves a note, `fx-lib-in-use`, beside its config, and removes it when it's told to stop. A start that finds the note plays Rust, and says so. So a crash or a power cut with the library on also means Rust next time. A library built anew, or a deleted note, gives it another try.
- **Method:** the real rigd with its three TONE3000s in a private PipeWire (own runtime folder, scratch HOME, dummy clock, silent input), under a throwaway unit with the generated settings.
- **Result, a deliberately endless Blood effect:** abort about 1.0 s after the hang (the hang's moment is worked out from its call count). rigd was up again, in Rust, 4.9 s after the abort: about 6 s without sound.
- **Result, false alarms: none** in 180 preset changes in 12 s, 4 s of a graph standing still, and 12 freezes of 1.5 s as a sleeping laptop makes them. The unit test covers a callback that is running at every look, but a different one each time, and one just under the limit.
- **Restart limit:** after two more kills it stayed down.
- **Not simulated:** a real suspend and wake with the audio interface, unplugging the interface, a machine so short of memory that a callback waits over 1 s for the disk (that would fire), GuitarMood open during a restart. From its code the pedal's router finds the new rigd by itself, but the song has to be picked again. A take being recorded at that moment isn't closed.

## D132 — After a hang, both Blood libraries go; and an xrun callback in Blood, called for real

*Code:* `rig-host/src/watch.rs`, `blood/dsp/parity/hang.sh`, `blood/audio/late.c` and `private.sh`.

- **Question:** D131's guard dropped only the effects library (`RIGD_FX_LIB`). Does rigd also come back when the shifter, tuner and onsets library (`RIGD_DSP_LIB`) hangs? And does Blood's xrun callback work?
- **How it works now:** the note is `blood-libs-in-use` and names every Blood library of the run. A start that finds the same ones drops them all, because nothing says which one hung. Building one anew, or deleting the note, gives them another try. A library file that isn't there costs only itself.
- **Method:** the real `rigd run` with both libraries, the shifter built to never return, and a made-up CLAP plugin in place of TONE3000, on an audio server without devices.
- **Result, the hang:** rigd said the callback was stuck for 1 s and aborted. The second start loaded neither library, was still up 4 s after it was ready, and stopped with code 0. No third start. The machine was busy (load 33), so the start times mean nothing.
- **Result, the xrun callback:** three 60 ms naps in a player gave 2 calls, and none before the naps. PipeWire's libjack keeps the first xrun to itself. PipeWire's null sink never reports a late cycle, so `late.c` adds the report a sound card's driver makes.
- **Not measured:** a sound card's own xrun, TONE3000 beside a hanging shifter, anything on the live rig, the sound by ear.

## D133 — rigd in Blood: the ears and the metronome give what the Rust ones give, and an audio thread can own Blood values

*Code:* `blood/rigd/`, its checks in `blood/rigd/check/`.

- **Question:** can a Blood program take over rigd's commands one by one without GuitarMood noticing? And how does an audio thread get at a plugin chain made of vectors?
- **Method:** the Rust and the Blood program got the same input. Ears: 12 s of made-up notes on stdin, with three judges and a tuner on the socket. Metronome: both on an audio server without devices, struck by the same lines, and recorded side by side by the Rust rigd's bus.
- **Result, ears:** 0 of 1,768 judge lines and 0 of 562 tuner lines differ, clocks aside. A tuner's Hz may be 1e-6 off.
- **Result, metronome:** 0 of 207,360 stereo frames differ, 62,072 of them with sound: overlapping hits, too many at once, late ones, sounds changed while they ring. The same five error lines, the same exit code.
- **Result, the audio thread:** as libjack's process thread, one Blood function played 66 silent blocks while a task made its state, then 170 blocks with it. `jack_deactivate` hung until the function left its loop first.
- **Not done:** `run` (the sequencer, state.json, the watchdog and the shutdown), `render`, `params`, `fx`, `shift`, `ears onsets` and `ears tuner`.
- **Not measured:** either command from GuitarMood itself, a real sound card, heap calls in the process-thread way.

## D134 — The Octaver's first switch-on can be a +122 dBFS burst, and the limiter lets +39 dBFS of it out; rigd now plays it in on silence, and mutes such a block

*Data:* `octaver-spike.csv`. *Code:* `run_in` and `mute_if_wild` in `rig-host/src/lv2.rs`, and `bus_process`.

- **Question:** one offline render with the Octaver peaked at +122 dBFS. Is it real, where does it come from, and would it reach the speakers?
- **Method:** `rigd render` of the heavy instance (48 kHz, 512-frame blocks, made-up guitar), Octaver switched on by CC 106 at 0.5 s, many times. Then the plugin (guitarix 0.47.0's gx_detune) alone in a small C host, and rigd again with only the plugin's own object (421,840 bytes) filled with a chosen byte.
- **Result, the cause:** 3 plain renders of 20 spiked. Alone, with no rigd around it, the plugin does the same: one value in its object, within bytes 291,968-291,984, is never set. With the object zeroed 0 of 10 spiked, with 0x7E or 0xFF 5 of 5. It lasts 511 samples, only at the first switch-on after a start; 19 more switch-ons in the same run were clean.
- **Result, the speakers:** through the high cut, the effects, the volume and the limiter, 39.4 dBFS came out for about 1 ms, although the limiter's ceiling is -1 dBFS. A sound card clips that to a full-scale click. The plugin alone also gave NaN (fill 0xFF); after the high cut nothing was NaN.
- **The fix, a run-in:** the bad value is only in the first 511 samples ever played. So rigd plays the Octaver 8192 samples of silence when it loads, for nobody, off the audio thread, then puts it back as configured. That takes under 1 ms a side. Only gx_detune gets this: no other plugin was checked for it.
- **The guard behind it, for any plugin:** a block that holds NaN, infinity or 16 (+24 dBFS) or more is silenced after each plugin, before the effects and at the rig's output. Alone it isn't enough: memory of 0x44 makes a peak of 4, which it lets through.
- **Result, the run-in:** the limit, set first, was -100 dBFS between the first block and a zeroed plugin's. Nine byte patterns, blocks of 64, 128, 512 and 1024, on by MIDI or from the start, three switch-ons with a song change between: 0.0 in every one. Silence in gives silence out. Without the run-in the test fails, with the guard still there.
- **What "zeroed" had to mean:** a zeroed plugin fades in from 0 the first time, and keeps its phases from one switch-on to the next. So the reference is a zeroed one that was switched on once before, on silence.
- **After the first block** two instances can be -78 dBFS apart. gx_detune lets FFTW choose its FFT by a stopwatch (`FFTW_MEASURE`): with that choice pinned, all 36 cases are 0.0. The test allows -60 there, a limit set after seeing this.
- **Result, the whole rig** (peak dBFS, 0.498 to 0.512 s, memory of 0x00, 0x44, 0x45, 0x7E, 0xFF): before -8.8, -5.7, -1.0, 39.4, 39.4; now -10.3, -10.3, -10.3, -10.3, -10.3. Six presets with changes and the Octaver off: 0 of 2,064,000 samples different.
- **The whammy** doesn't use gx_detune any more: it is SpliceShifter (commit 225874c), so this never touched it. The Octaver is the rig's only gx_detune.
- **Not measured:** the live rig, a real sound card, the owner's actual quantum, how often it happened live.

## D135 — `rigd run` in Blood: one amp and three amps play as in Rust, where Rust repeats itself

*Code:* `blood/rigd/{run,player,sequencer,watch,state}.blood`; the check is `blood/rigd/check/{box.sh,live.sh,live.py,live_ears.py,guitar.c,heap.c,stall.c,quiet.sh,quiet.py,fallback.sh,endure.sh,endure.py,all.sh,instr.c,instr.py}`.

- **Question:** does the whole live rig work with every audio thread owning its Blood chain, and is it the same rig?
- **Method:** in a sandbox with an empty home, no sign-in files, no network and no audio device, both programs hosted the real TONE3000 with cached captures. The same guitar file and MIDI, both counted in cycles of 1,024 frames, on a clock that waits for late clients (`FREEWHEEL`), because on the busy laptop both rigds missed cycles in real time.
- **Result, one amp:** 0 of 409,600 samples differ with the effects section on. The same state.json, log, exit code and files left.
- **Result, three amps with MIDI:** all samples equal for the first 120 cycles, through the harmony switch and the Selector. From the retune on they differ. They do in two Rust runs as well: with one amp and two retunes, Rust against Rust was up to 0.22 apart in one pair, and Blood against one of those two Rust runs 0.00016. state.json at the end is the same but for paths. Its steps in between were compared with one amp only, and were equal.
- **Result, three amps with a take, the ears and two preset changes** (`live.py`, counted in cycles): up to the first preset change 0 samples differ, with the harmony, the Selector, the tuner, an effects knob, the whammy and a take in between. The same over the whole run: all 12 states of state.json on the way, the log, the take's DI and record-print files byte for byte, the judge's 24 onsets with every number, and the tuner's 306 readings.
- **Result, preset changes:** TONE3000 loads a preset beside the sound, so no two runs switch alike: right after a change Rust against Rust was up to 0.38 apart, Blood against Rust 0.06. Both then come together. 60 cycles after the second change Rust and Rust were equal, Blood and Rust at most 1.3e-7 apart (-138 dBFS). The take's rig print differs with the sound.
- **Result, heap calls:** 0 in a cycle are ours, from the second cycle on (8,204 cycles, three amps, preset changes). 58 are TONE3000's: 56 around its first block, 2 at a preset change. None come from libjack or Blood's runtime. Blood's 53 come after the last cycle, when each audio thread puts its things away. The first count of 39 couldn't tell these apart. Nothing had to be removed.
- **Result, the watchdog's stop at load 36:** not settled. The old log says only that clean's cycle lasted over 1 s, not whether its thread waited for a core. The log now has what the thread did in that second. With `stall.c` it was right three times: a loop ("ran 897 of 901 ms"), a sleep ("slept 901, in __do_sys_pause") and a thread without a core ("waited for a core 821"). The limit is as strict as before.
- **Result, Rust's two crashes while stopping:** both core dumps say the same. rigd's jack crate (0.14) deactivates a client and then sets its callbacks to null. PipeWire's libjack has a second thread that tells clients about ports and clients that come and go. It checks the callback, lets go of its lock, and calls it: null by then. Several rigd clients leaving one after the other make such news. It isn't TONE3000's teardown or the test setup, though the busy machine makes it likelier.
  - *What the owner would notice:* the sound had stopped and a take was closed already. A crash notice may show, and state.json and ears.sock stay behind. `systemctl stop` doesn't start it again.
  - *Blood can't do it:* it sets no such callbacks, and never sets one to null.
  - *Proposed fix, not tried:* at the end of `run`, call libjack's `jack_deactivate` directly and `std::mem::forget` the clients, so their callbacks stay valid until the process ends.
- **Result, real time at 1,024 frames** (`quiet.sh`, a quiet laptop, no sound card): Rust, Blood, Blood, Rust, 18 s each, at the rig's realtime priority. Limits written before: 0 late cycles, worst callback 10 ms of the 21.3, CPU at most 1.10 of Rust's, 0 heap calls of ours. Got 0 late in all four, 5.31 ms, 1.08 and 0.
- **Result, where the 8 % is:** mostly which processor got the slowest amp. This laptop has fast and slow cores, and the same Rust rigd's clean amp took 2.7 ms in one run and 4.2 in the next. With both held to the slow cores (`CPUS=4-11`): one pair at 80.3 % of a core in Rust and 80.6 in Blood on a busy laptop, and in a quieter set Rust 72.6 and 76.8, Blood 82.0, so what's left is somewhere between nothing and 1.10. That set as a whole missed its limits (71 late cycles in the last Blood run) because other compiles began during it: it isn't a verdict on either. Two real savings: state.json's text is made only when something changed, and the helpers of the front and the bus wake once a second, not 100 times.
- **Result, after those changes** (with D134's guard in both): 0 of 655,360 samples differ from a Rust run through the harmony, the Selector, the tuner, an effects knob, the whammy and a take, and all 11 states and the three take files are equal. Another Rust run in the same set differed from both by up to 0.5 from the harmony's first note, so Rust doesn't always repeat itself there.
- **Result, `host blood` when Blood dies** (`fallback.sh`, both real programs, one config folder): after a clean stop Blood plays again. After a cycle that never ended its watchdog stopped it, and the next start was the Rust rigd. The same after a config it couldn't read. systemd itself was a stand-in in the tests.
- **Result, five minutes in real time at 1,024 frames** (`endure.sh`, load 2.9 falling to 1.5, limits written before): 14,061 cycles, 719 messages with 99 preset changes, every effect on and off, a retune and back, two takes. 0 late cycles, the worst callback 7.78 ms and the worst whole cycle 8.12 of 21.33, 0 heap calls of ours in a cycle, and what rigd itself holds grew by 104 bytes from the second minute to the last (limit 4,096). It ended when asked.
- **At the rig's own 512 frames** (a cycle of 10.67 ms), the sound: 0 of 819,200 samples differ with one amp, and 0 of 573,440 with three amps, the harmony, the Selector, the tuner, an effects knob, the whammy and a take, with the 11 states and the take files equal. A second Rust run was up to 0.03 from both, from the harmony's first note.
- **At 512 frames, the timing** (`all.sh`, a quiet laptop, *data:* `d135/realtime-512.csv`): the limits, written before the first run, were 0 late cycles, no callback over 7 ms, no whole cycle over 9, 0 heap calls of ours, and Rust held to the same. In 18 s runs neither was ever late, and the worst whole cycle was 4.27 ms in Rust and 4.06 in Blood. Five minutes of Blood with 99 preset changes: 0 late of 28,123, worst callback 4.39 ms, worst whole cycle 4.77 of 10.67, 0 heap calls of ours, and what rigd holds grew by 104 bytes. Five minutes of Rust were not run.
- **The CPU, counted in instructions** (`instr.c`, `instr.py`, both programs on processors 4-11, *data:* `d135/instructions.csv`), because by the clock Blood took 1.08 of Rust's. A cycle is about 75 million instructions, 94 % of them TONE3000's own, and those alone differ by 6 % between two runs of one program. So most of a difference by the clock is chance. Blood itself did about 1.3 million more than Rust, 1.7 %, in two places:
  - *Samples copied one by one* into the plugins' memory and back. Now one `memcpy`.
  - *TONE3000's whole parameter list read by name every 10 ms*, to look at its pitch: 593,000 a cycle in the main thread, where Rust has 29,000. Now looked up once, as in Rust.
  - *After it*, rigd's own code is 0.80 million a cycle in Blood and 1.11 in Rust. The sound is the same: 0 of 819,200 samples differ with one amp and 0 of 573,440 with three.
- **Not proven:** a sound card, the live rig with the pedal and GuitarMood, the real systemd unit, any of it by ear.

## D136 — A slowed practice pass: Blood is inside Python's own spread

*Code:* `blood/golden/learning/check_session.py` (`spread`; its rule was committed before the run). *Data:* `blood-slowed-pass.csv`.

- **Question:** one live pass at 50 % came out 2 of 145 checks apart (65 and 63 extra sounds, one note 35 ms apart). Is that Blood, or two performances?
- **Method:** six passes each of a made-up riff, Python and Blood in turn, on an audio server without devices. For each of five numbers, the gap between the two groups against all 924 ways to split the twelve; outside is p < 0.01.
- **Result:** inside. Start of the recording p = 0.65, extra sounds 0.84, latency 0.74, score 0.27, the notes' lateness 0.35. Python's own passes differ by up to 21 ms in start, 6 extra sounds and 276 ms in latency.
- **The note that was 35 ms apart** goes both ways on both sides (20.3 or -14.7 ms in Python, 20.3 or -14.5 in Blood). In both, it reads late when the recording starts at most 1956 ms before the first note, and early from 1961 ms: the 50 ms poll decides the cut, and the scorer then probably picks another onset.
- **Lost sound:** 11 ms was missing or added in one Blood pass, about 53 ms in one of each. The machine's load was 3.6, 6.7 (Python) and 9.7: other builds were running.
- **Not measured:** a real guitar, a quiet machine throughout, and a small difference. Six passes each show only a large one.

## D137 — Loop, click, trainer and the chain while Practice plays: Blood does what Python does, except at a recording's first sound

*Code:* `blood/learning/practicing.blood`, `blood/golden/learning/check_session.py` (`controls`, `edge`; both rules were committed before they ran).

- **Question:** do presses during practice lead to the same session in Blood as in Python?
- **Method:** a player who misses nothing, on an audio server without devices. Trainer on and bars 1 and 2 looped, three clean passes, the step from 90 to 95 %, the whole Section again with the click on. Then the chain from the last bar to the first.
- **Result:** in two runs, 1 and then 2 of 82 checks failed, each on where the sounds sit in a recording. All the words, the saved state, and each pass's loop, speed, notes hit and clean are the same.
- **The failures:** in the one looked at, Python's recording of the chain's first pass began 95 ms into the run-in's first note. The comparison counts from the first sound, so everything after it moved.
- **Why, probably:** the test links each new player to the "guitar" after the player starts. Five starts each: 11, 32, 21, 7 and 21 ms of silence in Python, 0, 22, 22, 11 and 0 in Blood, so it happens on both sides. None came near 95 ms; the load was about 14 in that run and 5 here. The other two failures (load 5) weren't looked into.
- **Deliberate break:** saving a press without starting the loop again fails 31 of 82.
- **Not measured:** the drill, a speed change by hand during a pass, a real guitar, the click by ear, the rig itself.

## D138 — A Section or a GIG song with a saved pitch moved the whole rig's tuning, for good. Now it's only said

- **Question:** the pitch shift is the owner's one setting for the whole rig (D124). Does anything else still move it?
- **Method:** every caller of `setTuning`, `engine.retune` and `retune.write_star` read. Then the real Practice, router and bridge on a scratch tone.csv at -4 st, with a stand-in for the engine's retune that writes that sheet (`guitarmood/tests/test_record_pitch.py`). No rig, no MIDI.
- **Result, before:** two D100 paths did. Practice or filming on a Section with a `pitch_st` of -1 took the rig from -4 to -1 and wrote the `*` row, and so did a GIG song. Nothing put it back, so the next start came up at -1 too. 7 of the 10 tests failed, with the Python router's event and with the Blood router's `pitch` line.
- **The change:** the saved number is what the record is at. When the rig is elsewhere, a note says "The record is 1 semitone down: set it with the pitch buttons". The preset part of the sound loads as before. STUDIO's and NOTES' buttons, which only ever saved the number, now call it the record's tuning.
- **What still moves the pitch:** the owner's own presses: `[` and `]`, the pitch sheet, the tuner page's pitch buttons, and GIG's "Set pitch … for this record". Besides those, `tone3000.py tune --undo` puts a whole older tone.csv back, its `*` pitch included; it's a command nobody runs by itself, and it isn't changed here.
- **Not changed:** a guessed tab's frets still fit the Section's saved number and not the rig's pitch when they differ (`notes.py`, D115).
- **Not measured:** the live rig. The note was read as text, not on the screen.

## D139 — D137's failures were the test's own, and hear first, the mixer, beats, the drill and speed by hand match too

*Code:* `blood/golden/learning/check_session.py` (`late`, `edges`, `speeds`, `drill`, `mixing`, `beat`; each rule was committed before its first run).

- **Question:** what put a sound at one recording's start and not the other's (D137)? And do the rest of Practice's controls match, live?
- **The late link, proven:** with the player linked 0, 100 or 200 ms late on purpose, the silence at a recording's start follows: 9, 81, 192, 11, 85, 192 ms in Blood and 0, 75, 181, 11, 95, 187 in Python. With an ear that's there first, and which the player links to itself, it's 0 ms in all four starts.
- **The poll, proven:** in eight passes of one loop on each side, a recording holds the end of the note before when it starts early enough, 3 of 8 in Python and 5 of 8 in Blood wherever the cut was more than about 140 ms early. One cut time splits all 16. The sides' starts don't differ (p = 0.78).
- **D137 again,** with that ear and places counted from the first note due: 82 checks, 0 wrong.
- **Speed by hand:** 32 changes in one pass (100 % to 50, to 120, to 90, with both ends pressed once too often) and ten at once in the next: 22 checks, 0 wrong. The changed pass took 7,360 and 7,358 ms, nothing was scored for it, and no note was lost.
- **Hear first, the guide and the mixer:** each part a steady tone, so its level can be read in what was played. 12 mixes in the same order, each part within 0.5 dB: 44 checks, 0 wrong.
- **Finding the beat** on made-up drums (Blood's `listen grid` beside `studio_analysis.py`): 12 checks, 0 wrong. **The drill:** 52 checks, 0 wrong.
- **Repairs to the test on the way, its rules unchanged:** the test's Blood driver waited for the old step's place after a restart, so its presses came a second late (in D137 too, where it didn't show). The tones were read without a window, so the notes leaked in. Presses waited for the scorer, whose speed differs. And `beat` didn't notice a loop that never started again, until it was broken on purpose.
- **Deliberate breaks:** the guide's level not sent 8 of 44 wrong, the speed not sent 11 of 22, the drill not looping 6 of 52, no new start once the beat is found 1 of 12.
- **Not measured:** a real guitar or record, the sound by ear, the rig itself, and more than one or two runs of each. Other builds ran at the same time (load 5 to 13).

## D140 — The other Takes were really deleted, without a look at the Short's check. Now they go to the trash, after it passed

*Data:* `d140/kill.csv`. *Code:* `trash.py`, `filming.settle`, `render.delete`, `experiments/d140/kill.py`.

- **Question:** FILM IT keeps the best Take and `settle` clears the others. Can that lose one the owner still needs?
- **Before:** yes. It called `shutil.rmtree` as soon as `short.mp4` was there and the render's job was done. A Short that its check refused (`qc.json`) still cost the other Takes, for good.
- **Now:** the others move to the desktop's trash (`gio trash`, or the freedesktop.org rules without gio), and only if the check passed for this very render. Otherwise they stay, the panel says why once, and `settle` looks again every 30 s. One brought back from the trash stays. DELETE in TAKES and on the phone, pressed twice, goes to the trash too, and never further.
- **Method:** made-up Takes, with a scratch trash (`GUITARMOOD_TRASH`). The new tests ran on the old code first: 11 failed. Then no check, a failed, stale or unreadable one, a gio that refuses, one that says yes and does nothing, no gio, and a real 4 MB disk filled to the last byte. `kill.py` sends SIGKILL to `settle` and its gio at a random moment, 40 times each way, with 30 Takes.
- **Result:** no Take lost or doubled in 80 kills, 69 of them halfway through. On the full disk both stayed whole, and went once there was room. A move is a rename on the same disk, so it copies nothing.
- **Known limits:** the trash frees no disk space until it is emptied. Sessions whose Short was never checked keep their Takes until it is.
- **Not measured:** the owner's own Takes and trash, a power cut, Takes on a second disk (that way of the no-gio code has no test).

## D141 — The metronome in Blood strikes every beat once through loops and new speeds, where the Python's rule doubles, delays or drops some

- **Question.** Are the clicks the same sound, and does the click stay on the beat for five minutes, round a loop and at a new speed?
- **Said before it ran.** Clicks: the same length, every 16-bit sample equal but for one step of rounding. Beats: each struck once and none without a
  beat, the accent on beat 1 only, within 10 ms and 3 ms on average, under 1 ms of drift between the first and last minute, gaps within 15 ms.
- **Method.** `golden/listen/check_clicks.py` compares the eight files with `metronome.py`'s. `learning.bench.main clicks` lets `learning.metronome`
  follow a made-up player (a poll every 25 ms, up to 4 ms off, D116's lag) and gives its lines to `host.Clicker`, in blocks of 128 samples.
- **Result.** 64,320 samples, 0 different. The port as it was kept to the limits only while nothing changed (d141/clicks.csv, `python`): with 59
  changes of speed 12 beats were struck twice, 13 ms apart, and one came 27 ms late; a beat right on a loop's start was never struck (18 of 599, 23 of 435).
  The follower didn't know that a hit is sent earlier than its beat by mpv's lag. Now that it does (`blood`): 2,685 beats, 0 lost, 0 double, 0 wrong accents, at most
  3.6 ms off, drift at most 0.13 ms.
- **The Section in the middle of a pass.** On an audio server of its own, against practice.py: the same words, state and logged passes (38 checks, 0
  wrong), the next one plays 0.2 and 0.4 s after the press. It found that Blood kept a learned latency without saying so: fixed.
- **Conclusion.** Blood's follower is on purpose not the Python's here. `State.as_python` keeps the old rule for the golden cases (43,582 checks, 0
  wrong), and that rule fails this bench.
- **Later (D142).** d141/clicks.csv is from a truer player: like mpv it stands at a loop's start for the last 0.2 s of a round, and one case has dropouts. The Python's
  rule then loses 18 and 27 at the loops' starts; Blood's rule was repaired for it.
- **Later (D144).** Today's Python has the loops and the speeds right too. The golden cases were made again from it, with six more in which the player stands still at a
  loop's start: 64,508 checks, 0 wrong. `State.as_python` now leaves out only what Blood alone does: it follows a player that slipped anew, and skips a click that can only
  come late. With those two on, 5 checks differ. On this bench the Python's rule now fails the dropouts alone: 183 clicks over 10 ms off, 8 in Blood.
- **Not measured.** The player is made up: a sound card and any of it by ear.

## D142 — Beside a real mpv the metronome lost a click each round, as today's app does; now none

- **Question.** D141's player was made up. Does the click stay on the record beside the real mpv, round a loop, for five minutes?
- **Said before it ran.** Every tick has its click and no click is alone, the accents agree, each click is under 5 ms from its tick, and the last minute's mean
  is under 1 ms from the first's.
- **Method.** `check_session.sh ... seam`: `practice serve` plays a record with a tick on each beat (every 0.4137 s, a loop of 41 s), `learning.bench follow` does the
  window's part, and `rigd metronome` strikes. Both go into two channels of one recording, on an audio server of its own without devices, 512 samples a block.
- **Result** (d142/seam.csv). D141's rule lost one click a round. For the last 0.2 s of a round mpv says it's back at the start and stands there; the follower took that
  for a pause. The next long run met dropouts (load to 14.8): after one the clicks were 41 ms off and took seconds to come back, a median over 10 s of polls.
  With both repaired, two runs of 304 s at a load of 1.3 to 17.7: 733 and 735 ticks, 0 lost, 0 alone, 0 wrong accents, +0.31 and +0.27 ms on average, 95 % within
  0.69 and 0.56 ms, drift +0.25 and +0.13 ms. **The 5 ms limit was missed by one click in each**: in one the record itself skipped 32 ms there (-9.4 ms); in the other the record was
  even and the click came 10.4 ms early, about one block of 512 (see "Later").
- **The Python's rule** on the same bench loses 3 clicks in 4 rounds, strikes the fourth 23 ms late, and starts up to 10 ms early (docs/blood-old-bugs.md).
- **Wait mode.** Against live_bridge.py on made-up playing: right and wrong notes, an octave, a chord, a pitch that isn't heard, 4 s of silence, leaving, a new speed, 41 stops
  over 3 cases, 0 of 59,042 golden checks wrong. In the window with made-up ears the record goes on 0.04 to 0.09 s after the right note.
- **Later: whose fault a far click is** (d142/far.csv). A third run, 304 s at a load of 3.6 to 15.6, had 6 clicks 5 ms or more off, 0 lost. Each was asked for within 0.82 ms of
  even, so mpv's position didn't mislead the follower. Each was heard 1, 1, 2, 2, 3 and 3.76 cycles of 512 samples from its time: the busy laptop's audio server missed cycles. The follower
  has no reading to ignore, and stays as it is. The 10.4 ms click above has the same shape, but its log is gone. The server's own count of missed cycles wasn't read.
- **Not measured.** A sound card, the rig, a slower speed beside mpv (D116's stretch wobbles by 10 ms and more there), and any of it by ear.

## D143 — A metronome without a record: every gap within one sample for ten minutes, and it hands over to a record and back

- **Question.** The click only came with a record. Can it stand alone at 30 to 300 BPM, paced by the interface's own clock, change while it runs, and hand over?
- **Said before it ran.** Ten minutes each: every strike within one sample of its place (so no drift), every gap within one sample of the ideal, none lost or twice, the
  accent on beat 1 only; the same with a new tempo, bar and split every 1.7 s; the trainer goes up on a bar's first beat. On a real audio server: the same gaps, recorded.
- **Method.** `host.Beat` counts samples inside the audio callback; the app only sends settings and asks which beat was the last. `learning.bench alone` strikes it in blocks of 128
  and 512 and compares with places worked out in whole numbers. `check_session.sh ... alone` records `rigd metronome` for 40 s on an audio server without devices.
- **Result** (d143/alone.csv). 28 settings, 92,600 strikes: at most 0.50 samples from their place, a gap at most 0.95 off. 1,632 beats through a new setting every 1.7 s: 0 lost, 0 twice.
  The trainer: 0 wrong. Recorded: 242 gaps at 97 and then 211 in triplets, at most 0.76 samples off. Rounding each gap to whole samples drifts 2,480 samples, and starting
  anew at a new tempo doubles 1,815 beats: both fail. The Blood clicker, which now plays the record's clicks too, equals the Rust one in 207,360 samples.
- **In the window**, on its own display with a stand-in for the audio client: M starts it 0.1 s after the key; typing, arrows and tapping set it; the pedal's Play gives the beat to the record (its
  own stops first), and stopping the record gives it back at beat 1, once.
- **The pedal.** SW1 to SW4 choose the owner's sounds, so the open page alone takes nothing. Its button "Tap with the pedal", off each time the page opens, gives SW4 to tapping and SW1 to start
  and stop, in every bank; the strip and the page say so. The router then sends the rig nothing for those two (`taps on`), and no address changes. In the window, by the pedal's own messages:
  off, SW1 and SW4 change the sound and not the click; on, the other way round; the page closed, SW1 is a sound again, and the button is off when it opens anew. A build that
  doesn't give them back fails.
- **Not measured.** The owner's interface, any of it by ear, and a tap from the real pedal, whose own delay is unknown but the same each time.

## D144 — The metronome left out the first beat of most rounds of a loop, and struck some beats twice at a new speed

- **Question.** Does every beat click once, round a loop and at a new speed?
- **Hypothesis.** No. mpv stands at a loop's start for the last 0.2 s of a round, which the metronome takes for a pause, so it takes the first click back. And it
  forgets that a hit is struck earlier than its beat by mpv's lag, so at a new speed it asks again for one that was just struck.
- **Method.** `test_metronome.py`'s MadeUpRig: `Metronome._click` itself for five minutes on a clock of its own, with a made-up mpv that lags and stands still as the real one.
- **Result** (d144/clicks.csv). Before: 14 of 599 and 27 of 434 beats lost, all at a loop's start; with 59 new speeds 15 clicks too many, up to 22 ms off. After: 0 lost, 0 too
  many, at most 3.8 ms off. A song without loops or new speeds clicks as before.
- **Conclusion.** The next round's first beats are asked for before the player is back at the start, and standing there isn't a pause.
- **Not measured.** This Python beside a real mpv, a sound card, and any of it by ear.

## D145 — The click that the Tone check lost went to an empty display, before the window's first picture

- **Question.** `golden/app/tone_window.py` lost its first click in 1 of 4 runs. Would the owner press a button that does nothing?
- **Hypothesis.** The app drops a click while something in it changes.
- **Method.** One step many times, each with a live made-up rig: a fresh window, a click on Tone once its log says "rig live". Then the display's own messages to the window
  (`WAYLAND_DEBUG`), and its picture just before each click.
- **Result** (d145/clicks.csv). The hypothesis was wrong. 0 lost of 460 with a pedal pressed every 10 to 90 ms, 0 of 192 with the window stopped for part of the click, 0 of 112 as a new
  window's first. Starved on two cores by four busy programs: 8 of 17, always the first click. The window then got no button at all; the pointer entered it later. Of 46 windows clicked by the
  old wait with the display looked at first, 7 lost the click, all 7 while the display was still blank, and none of those that were drawn.
- **What the owner gets.** There's no button to see or press yet: a click that early goes to whatever is under the window. Once the window is drawn, no click was lost.
- **Conclusion.** The window checks now wait for the picture; neither the log nor sway's tree says when it's there. Window by window in one run: 3 lost of 18 before, 0 of 17 after, and 0 of 42 in
  a run of its own. The rate moves with the laptop's other work (0 of 31 in one run with the old wait), so only the runs side by side compare.
- **Not measured.** The owner's own display, Hyprland, and a real mouse.

## D146 — A Take recorded by Blood is the Python's, sample for sample, and stays whole whatever dies, and makes no cycle late

- **Question.** Can Blood record a Take as `practice.py` does, so each app opens the other's? What is left when something dies? Does recording make the audio late?
- **Said before it ran.** The same names, format and folders; the DI bit for bit, the song's samples the same. No player or recorder left, and no Take lost or without its sound. With three
  amps at 512: 0 late cycles, no client over 7 ms, and under 0.5 ms more in the slowest hundredth of the cycles than without a Take.
- **Method.** `blood/golden/app/take.sh`: a box without network, devices or the owner's home, PipeWire on its own, the Blood rigd, a made-up guitar and song, and the real `practice.Practice`
  beside `guitarmood take` (`blood/app/take.blood`). `take.sh ... late CONFIG_FOLDER` counts cycles with `pw-profiler`.
- **Result: files.** 61 checks, 0 wrong. The song is 143,999 samples in both, 0 apart; it begins 107 to 128 ms after the recording in both. A press after 0 to 0.5 s, two presses, kill -9 of the
  app's program, of the recorder and of both, the rig killed, a disk almost full and full: the Take is whole up to there, or there is none and it's said. Builds without the lock, the
  player's death signal, the mending or the disk watch each fail.
- **Result: late cycles** (d146/late.csv), at a load of 2.1 to 2.8: 0 of 3,746 cycles with a Take and 0 of 3,746 without, no client over 5.2 ms, and 3.73 ms against 3.79 for the slowest hundredth.
  **The first run missed the limit**: one cycle was late as the player was wired in, before the host recorded. The made-up interface had a clock of its own, so the wiring joined two; the
  owner's player and rig share one interface, and now the bench's do. That run also had another program's busy loops beside it, at a load of 4 to 6.
- **A very busy laptop.** With the word that keeps a Take going (D149), at a load of 6.6 from other programs' builds: 359 of 1,873 cycles late in one of two runs with a Take, and that Take 2.4 s short of its 25 s.
  At a load of 2.8 the other had 0 late and was whole. Again on a quiet laptop, with the engine as merged in #162: 0 late of 3,746 with a Take, 0 without, both Takes whole. So it was the load.
  But a Take can come out short, and then the app has to say so: rigd now counts what the sound server leaves out, by the server's own clock, and the recorder compares the files with its own.
  With rigd frozen for 1.0 s in a Section of 6 s, the Take says "Lost 1.0 s of sound" (0.992 s measured), when it's kept too, and with both programs dead when the app opens again. It has failed among the Takes, in the
  Short's check and on the phone, and FILM never picks it. `take.sh ... lost`: 16 checks (103 with all the others), 0 wrong. Without either count: 11 wrong of the first 14. With the recorder's clock alone, all it has beside the Rust rigd: still said, but up to 0.3 s too low,
  not at all under 0.25 s, and not when both programs died. Qtractor as the host counts nothing.
- **Not measured.** A real interface, the cameras beside it, Qtractor as the host.

## D147 — The doctor's two taps make no cycle late, alone or beside a Take

- **Question.** GuitarMood in Blood listens to the guitar and to the rig all the while (`app/silence.blood`). Does that cost the rig a cycle, also while a Take is recorded?
- **Said before it ran.** With three amps at 512: 0 late cycles, no client over 7 ms, under 0.5 ms more in the slowest hundredth than the rig alone, the cycle stays at 512, and both taps
  take under 2 % of a core.
- **Method.** `blood/golden/app/take.sh ... taps CONFIG_FOLDER`: D146's box, an audio server of its own without devices, the Blood rigd, and the real `guitarmood doctor tap in|out`, each
  with its `pw-record`. 20 s a run, 1,873 cycles.
- **Result** (d147/taps.csv). **The first bench missed the limit**: one cycle was late in one of its two runs with a Take. It was 32 ms into the look, as the Take's player joined, and the
  taps only began 2 s in. The order was also the wrong way round: on the owner's rig the taps run first. In the owner's order, with both beginnings counted: 0 late in all seven runs, no
  client over 3.3 ms, at most 1.2 % of a core for the taps, and no more time in the slowest hundredth than alone (2.87 to 3.45 ms against 3.46).
- **Conclusion.** The taps stay on. A Take's beginning can cost a cycle now and then: 1 of 6 beginnings here, and one in D146, where the made-up interface's second clock was held to be the
  reason. This one had one clock, so that isn't all of it. It comes before the host records.
- **Not measured.** A real interface, the desktop's session manager, a load over 3, the Rust rigd.

## D148 — The recorder that outlived GuitarMood: one that nothing is linked to never notices that its reader is gone

- **Question.** The window check failed now and then on "never: nothing is left", also on a quiet laptop. What was left, and would it be left on the owner's laptop too?
- **Hypotheses.** A program of ours that outlives the window; one that ends late; the check's own stand-in.
- **Method.** The check now names the scene and each program left, with its parent and age (`life.Case.gone`). That scene alone was looped on the build before and after the fix, 20 times each
  (d148/loop.csv). Then the same with the real `pw-record` on an audio server of its own (`blood/audio/private.sh`), nothing linked: `guitarmood doctor tap in` ended by TERM and by KILL.
- **Result.** The scene is `taken-back`, where the rig starts again and the window closes about a second later. 5 of 20 runs failed before (and 5 of 14 in the look for it), 0 of 20 after. One to
  four programs were left each time, all of them the taps' `pw-record`, up to 7 s old.
- **Cause.** Ours. When the window closes, each of the doctor's two taps gets a SIGTERM and dies. Its `pw-record` had a process group of its own and only ended when it wrote to the closed pipe, and it
  writes only once it's linked. A window closed in the moment before that, just after the rig's start, left both running, and so did a restart of the rig. The stand-in did as the real one
  does: the real `pw-record` still ran 5 s after its tap's end, by TERM and by KILL. Nothing was linked to it, so it heard and kept nothing.
- **Fix.** `ear.record`: a recorder is killed when the program that started it ends, however that ends (`setpriv --pdeathsig`), and stays in its group, so the runner's last kill reaches it too.
  The mini-games' ear and the guitar's calibration start theirs the same way, and Practice its recorder and its beat finder. All had the same fault. The 5 s stayed as they were.
- **Checks.** `blood/golden/app/recorders.py`: the tap, the ear and the calibration, by TERM and by KILL: 6 of 6 wrong before, 0 after. `golden/app/learn.py` closes Practice while it plays, its recorder silent.
- **Not measured.** The owner's own sound server; `practice.py` and the Python GuitarMood, which weren't looked at.

## D149 — A Take whose programs all died ends by itself, and the app says so when it opens

- **Question.** When GuitarMood and its recorder both die, rigd recorded until the app opened again (D146), for hours and until the disk was full. Can the recording side end it, without cutting what others record?
- **Said before it ran.** `guitarmood take` tells rigd every 5 s to go on (`F0 7D 02 F7`, which the Rust rigd and Qtractor pass over). A take that has heard it ends 30 s after the last one, after
  15 minutes (`practice.py` has no limit), or with under 2 GB free. One that never has goes on as before.
- **Method.** `blood/golden/app/take.sh` as in D146, both programs killed with -9 each time, on a disk of 2.7 GB. The 15 minutes are 2 s there (`RIGD_TAKE_MOST`); the 30 s and the 2 GB are the real ones.
- **Result.** 87 checks, 0 wrong. Nobody there: it ended after 30.6 s and was still recording at 20 s. At the longest Take and on a full disk it ended too. Each Take was whole, with the guitar's own samples to
  its end, and the app said once what happened. A Section of 33 s with the recorder there ran to its end, and a recording started by plain MMC was still going after 33 s.
- **Late cycles.** The numbers after this change are in D146.
- **Not measured.** 15 real minutes, a real interface. The Rust rigd and Qtractor as the host still record until the app opens.

## D150 — A camera that hangs would stay on after GuitarMood closed: ffmpeg can't hear one SIGINT while it's stuck in a read

- **Question.** Do the cameras' recorders and the phones' relays end with the program that started them, as the audio recorders do since D148?
- **Method.** The real ffmpeg, a SIGINT each, in a network namespace of its own with made-up streams, and on a pipe that gives a little and then nothing, as a stuck camera would. Then
  `blood/golden/app/recorders.py`, now also with the relays, a Take's camera, a phone's recorder and a camera's picture. The camera is a stand-in that ignores SIGINT.
- **Result.** A relay that waits for its phone, one with its phone and one whose phone went quiet end in 1.0 to 1.6 s, and a phone's recorder with nothing coming in 0.1 s. On the stuck pipe ffmpeg
  still ran after 8 s. In `recorders.py` 6 of 14 were left, by TERM and by KILL alike: both recorders and the relays. A picture's ffmpeg wasn't.
- **Cause.** They got a SIGINT when their starter died, so that ffmpeg can close its file. The SIGKILL 3 s later came from the starter, which was gone.
- **Fix.** `filming.child.beside` starts them through `timeout --signal=INT --kill-after=3 0`, which has no time limit, passes the SIGINT on and gives the SIGKILL itself. 0 of 14 are left, and on
  the stuck pipe the real ffmpeg ended after 3.0 s.
- **Not measured.** A real camera or phone. Whether a real camera's driver ever gets stuck like that isn't known. A starter killed in the millisecond before `setpriv` has run would still leave its recorder.

## D151 — Blood's rigd didn't end when GuitarMood closed: its audio threads left, and each then took a core in the realtime class

- **Question.** After 9 minutes on the owner's rig, "sound is great", Blood's rigd didn't end on SIGTERM, and systemd killed it after 8 s. The stand-in checks had never shown that. What waits, and for whom?
- **What the real stop left.** The note was gone 3 ms after the signal, so rigd had heard it. No line in the log, and `ears.sock` and `state.json` were still there.
- **Method.** `blood/rigd/check/stops.sh`: a private PipeWire with WirePlumber, three amps with SpliceShifter at 512, the doctor's two taps, two at the ears, preset changes by MIDI, and a SIGTERM at a
  random moment, the taps ended before it or not. On all 12 cores the old build ended 80 of 80 times, in 0.10 to 0.24 s. Then with two cores, as if other programs had the rest: either for the sound
  server, rigd and the guitar, or for everything in the box. A stop over 8 s counts as a hang, and gdb takes its threads' stacks.
- **Cause.** libjack's process thread has to leave `jack_cycle_wait` before `jack_deactivate`, which would wait for it for ever. But once it has left, libjack still wakes its loop for every cycle, and
  nobody takes the wake-up away, so the loop never sleeps: 100 % of a core each, in the realtime class (measured per thread). `jack_deactivate` waits without a limit for the sound server's answer,
  through threads that then don't get a core. The stacks of a hang show the main thread there. Rust's rigd has no such threads.
- **A second one, found on the way.** Each of the five clients had its own time limit for its last answers. With the sound's clock gone none answers, and that came to 8.0 s.
- **Fix.** The thread gives up the realtime class before it leaves, and all clients share one limit (0.5 s, then 1 s).
- **Last resort.** A stop that isn't done 3 s after the bus was told to go silent logs where it stood, removes its socket and state file, and ends with 0. The next start is Blood's again, because the note
  is gone. A take that's still being written gets its 3 s before that.
- **Result.** `rigd-stop-d151.csv`, stops over 8 s:

  | cores | before | after |
  |---|---|---|
  | two, for the sound | 3 of 33 | 0 of 33, slowest 0.24 s |
  | two, for everything | 7 of 31 (12 more took over 1 s) | 0 of 33, slowest 0.87 s |
  | all 12 | 0 of 80 | 0 of 28, slowest 0.35 s |

  With the clock gone it ends after 1.7 s (8.1 before), and with a server that never answers (`nostop.c`) after 3.0 s, by the last resort. The sound is still Rust's: 0 of 819,200 samples differ with one amp
  and 0 of 573,440 with three. `take.sh`: 103 checks, 0 wrong.
- **Counted by hand.** Two of the 7 passed 8 s and ended just before the check would have killed them, which stopped the check. They have no time in the CSV.
- **Not measured.** The owner's stop itself: nobody had its stacks, so that this was its cause is likely, not proven. A real interface, the real unit, and why a core was short there.

## D152 — Two checks of check-all that failed once and passed when run again: a wait for somebody else's made-up rig, and late cycles

- **Question.** In one full `check-all`, filming's comparison failed without a word and the audio check failed on all three tries. By themselves both passed. Ours, or the checks'?
- **Method.** Each in a loop, 20 runs, beside busy loops or beside a made-up `rigd run` (a sleeping program with that name, in a scratch home). Filming takes 2 s, so 10 s was its limit. `check-flakes-d152.csv`.
- **Filming: the check.** Its ffmpeg runs pause while a rig plays, and it took other checks' made-up rigs for the owner's. It waited, silent, until `check-all`'s 100 s ran out. Beside busy loops 0 of 20 failed,
  beside a made-up rig 20 of 20, with no output each time. That a made-up rig was up during the first failure is likely, not proven.
- **Fix.** A rig whose HOME is no user's of this computer isn't waited for: 0 of 20. Beside one in the owner's home the check ends at once and says why, and `check-all` names an exit code when a check said nothing.
- **Audio: the check's timing.** At nice 19 beside 12 busy loops, 6 of 13 failed. Four had late cycles during the takes (1 to 6), and the 7 that passed had none: the source's sound never came, so the recording was
  short of it. Two said "not connected": `jack_activate` returns before the other client has heard of the ports.
- **Fix.** The check tries for 3 s to connect. It makes its own first late cycles, because libjack keeps the first one to itself, and runs again only after a late cycle in the takes. Wrong samples without one fail at once.
- **After it, beside 11 busy loops, 20 runs each.** A single run fails as often as before: 10 of 20, old 8 of 20. All 10 had late cycles in the takes (1 to 12), and every run with wrong samples, old or new, had one
  too. So the machine makes them, not the recorder, and the check now says so. "Not connected" came in 1 of 20 before and 0 of 20 after, which is too few to prove that part.
- **Does it hold? Only in part.** What passes is the five tries. In the order they ran, the 20 runs make 12 whole checks that all pass, one of them on its fifth try. At 10 of 20 about 3 in 100 would still fail
  under that load (three tries at the old 8 of 20: about 6). `check-all` runs this check last and alone, where the load is far lower. A failure that says "late cycles" is the machine's; any other is ours.

## D153 — A recorder cut off in the millisecond it starts ran on alone: the kernel is only asked for the signal after the parent may have died

- **Question.** D150 left one gap: GuitarMood killed before `setpriv` has run. Does its recorder stay, and can that be closed?
- **Hypothesis.** `PR_SET_PDEATHSIG` tells of deaths that come after it, never of an earlier one, so the recorder stays. A look at the parent after asking closes the gap.
- **Method.** `blood/golden/app/recorders.py`, `early`: a stand-in for `setpriv` waits 0.3 s before the real one, and the starter is killed in that time. All seven programs that listen or film, before and
  after, beside the checks by TERM and by KILL.
- **Result.** Before: 7 of 7 left theirs running (7 of 21 checks wrong). After: 0 of 21. Raw: `d153/recorders.csv`.
- **Fix.** `blood/lifeline`, now the one place that ties a program to its starter: `setpriv --pdeathsig SIG -- sh -c '[ "$PPID" = "$0" ] || exit 0; exec "$@"' OUR_PID PROGRAM...`. The shell looks after the kernel has
  been asked. If the parent isn't the one that started it, the program never runs; a later death brings the signal. mpv, the click and GuitarMood's other programs start through it too.
- **Not measured.** How often it happened without the slowed `setpriv`: the gap is about a millisecond. A real camera.

## D154 — With the old programs gone nothing falls back: does a rig that can't start say so, and does the next start work?

- **Question.** The Python router and the Rust rigd stood in when Blood's failed. They're deleted. What does the owner see when rigd or the router keeps ending, and can what one run leaves behind block the next?
- **Hypothesis.** systemd's three tries in five minutes and GuitarMood's own restart of the router are enough, if the board says in red which of them gave up. Without the note file there's nothing left to block a start.
- **Method.** `blood/golden/app/window.py`, `gives_up`: the real window on a display of its own, with stand-ins for systemd and rigd. rigd is killed and then ends at every start; the router is killed each time it comes
  up; the config can't be made. The home has the laptop's old `host` and `router` files, and `RIGD_DSP_LIB` and `RIGD_FX_LIB` name nothing that loads. Then a unit of our own with the same limits under the real systemd.
- **Result.** `d154-switch.csv`. Each case has its own red line with what to do, and the next start worked. The real systemd tried three times, gave up, and took a new start with the same name at once.
- **Conclusion.** No fallback, and no step for the owner. The old files and variables are never read.
- **Not measured.** A real crash of rigd on the owner's rig, a real pedal, and how long the silence lasts there.

## D155 — Is the tab what the record plays? The tab says which notes are likely, and the stem's sound decides

- **Question.** A plain transcription of the stem was a bad tab (D61: F1 0.78), and a real tab has mistakes nobody wants to look for by ear. Can the two together find a tab's wrong notes, and mend the sure ones?
- **Hypothesis.** Asked "is it this pitch, or another one?" at a place the tab names, the sound answers far better than when it's asked "what's here?".
- **Method.** `guitarmood listen tab-check` (`blood/listen/check.blood`). Around each written note the stem's spectrum, leveled so the amp's tone doesn't count, is built from the harmonics of the notes that should sound there,
  once with each of 68 pitches in the note's place. What builds it best is what was played. Listeners vote: basic-pitch now, and any other transcription as a file (`--voice`). The truth is `blood/listen/tabbench`: six kinds of
  riff (low, power chords, open chords, arpeggios, a fast line, thirds) made from plucked strings, with gain, a delay, a room, a double and other instruments' bleed in turn. About 4 % of the tab's pitches are changed, 3 % of its
  attacks come 60 to 140 ms late, 3 % of its notes aren't played and 3 % of the played ones aren't written.
- **Limits, written before the test riffs were made.** The rules were set on two sets of riffs, seeds 1 and 2 (2,694 written notes). The test is seeds 11, 12 and 13, never looked at before.
  - A kind of change (another pitch, another time, taken out, added; and each technique) is made by itself only if it's wrong on under 1 % of the right notes, and right at least 9 times in 10 that it's made. Else it's a mark.
  - Aim: at least 80 % of wrong pitches and late notes get any mark but "right", at most 10 % of right notes are "can't tell".
  - For the songs: the corrected tab, played by plucked strings, must be nearer the stem in its twelve notes' levels than the tab as it was, over the changed notes. Agreement with basic-pitch alone proves nothing: it voted.
- **First test, seeds 11 to 13: one limit missed.** Of 4,536 right notes 8 were changed (0.18 %), but of 91 changed pitches only 67 were right (74 %): a note nobody plays, or a double's fifth in a power chord, was given the
  pitch of an echo. So a new pitch now needs a sound that starts there, a stronger one if that pitch was written just before, and in a chord it goes at most 3 semitones. Those seeds are used up; the test below is 21, 22 and 23.
  Taking out a note nobody plays counts as right there, also where another pitch was played.
- **Techniques.** A bent note may be heard at any pitch up to its bend, a harmonic at its harmonics, a note hammered, pulled, tapped or slid to needs no attack, and a dead note isn't asked. For what the tab leaves out, the pitch
  is followed every 10 ms through each note that sounds alone. Rules set on lead lines of seeds 1 and 2, tested on 21 to 23, with bends, let-down bends, vibrato, slides, harmonics and dead notes, half of them not in the tab.
- **Second test, seeds 21 to 23.** 3 of 4,519 right notes changed, but 16 of 40 harmonics the tab leaves out were changed, 14 of them taken out as "not there". A note is now never called gone where a sound starts. Third test: 31 to 33.
- **Third test.** 4,603 right notes: 10 changed (0.22 %). By kind, a new pitch was right 53 of 57 times and a new time 70 of 75, but "taken out" only 34 of 45, under the limit: it's a mark now, and so are added notes (30 of 74 were
  played). Two rules got stricter after the songs, below, and the same seeds again give what the check does today (`d155/riffs.csv`, `third`):

  | In the tab | Notes | Not called right | Mended |
  |---|---|---|---|
  | a wrong pitch | 135 | 132 | 46 |
  | a late note | 138 | 110 | 70 |
  | a note nobody plays | 113 | 91 | none, a mark |
  | a right note | 4,603 | 343 (333 "can't tell") | 4 changed wrongly (0.09 %) |

- **Techniques on lead lines** (`d155/leads.csv`). Left out of the tab, heard: bends 47 of 49, all at the right height; vibrato 60 of 61; slides 18 of 30; harmonics 11 of 31, and those only as "a harmonic or an octave", which sound the
  same. False alarms on 579 plain notes: no bend, 2 vibratos, 2 slides. Of 38 harmonics the tab writes 27 were called right, the rest "can't tell", none changed. One left-out harmonic was changed, and one bend heard on a note with vibrato.
- **But not in real stems.** With the two songs' own bends and vibrato hidden from the check, it heard 1 of 8 and 5 of 25 bends, and 2 of 28 and 5 of 22 vibratos. So every technique is a mark, never written in.
- **The songs** (`d155/songs.csv`). As I Am: 959 of 1,789 notes right, 707 "can't tell". In the Name of God: 2,079 of 3,256 right, 1,035 "can't tell". Mistakes planted in them: 75 of 76 wrong pitches were marked, 36 mended and none
  mended wrongly; of 11 late notes 6 were marked, 4 mended.
- **Nearer the record?** Over the 26 notes changed in As I Am the likeness of the twelve notes' levels goes from 0.737 to 0.798, better at 17. In the Name of God's 42 changes fail the limit: 0.743 to 0.739. `tab-check` now takes this
  limit itself, so that song gets marks and no change. Before that, changes of 5 to 12 semitones did pass there. They came in the choruses, the same one again and again, which looks like a second guitar in the stem and not the tab's
  slip, so only changes of up to 3 semitones are made.
- **MIDI.** `guitarmood tabs midi SONG_ID OUT.mid` (`--heard`, `--checked`) puts the record's tempo map, a channel per string and pitch bends in a format 1 file, and what MIDI has no event for as text at the note. Read back, both tabs, as
  written and as checked, keep every note, string, fret and technique, with starts at most 0.3 ms off.
- **Hands.** Notes with a new pitch are placed together on the hand's cheapest path, and a change that breaks a rule the tab kept is taken back (`tabs/playable.blood`). The tabs break the rules 1 and 3 times, each a shift that's too
  fast, and the checked ones the same.
- **A second listener? The rule, written before its first run.** Harmonica's notes of both songs (through `--voice`) are tried beside basic-pitch, each song with and without it, with planted mistakes of seeds 1 and 2. Alone it hears
  fewer of the tab's notes (43 and 53 %, basic-pitch 70 and 77 %), so its silence never counts against a note. Its vote stays only if all of this holds: "can't tell" falls by at least a fifth in each song; over both seeds no more planted
  mistakes are mended wrongly, and no fewer are marked, in each song; and each song's changes are as near the stem as without it, or there are none in both.
- **It isn't worth it** (`d155/voice.csv`). "Can't tell" falls from 707 to 662 notes in As I Am (6 %) and from 1,035 to 881 in the other (15 %), under the fifth asked for. Nothing was mended wrongly either way, but with Harmonica 11 of 159 planted
  wrong pitches passed as right, and without it 3 of 139: one more voice is one more that can hear a wrong note as there. The planted places differ, because they're picked among the notes called right. As I Am's changes end
  at 0.792 with it (18 notes) and 0.798 without (26). basic-pitch stays the only voice; `--voice` stays for trying another.
- **In the app.** `tabs.tab_notes` puts the check's changes under the owner's edits, and Notes, Learn, Gig and their scores all read it. A changed note has a small dot under its number, and picked it says what the tab has. An edit of the
  note's place gives the written note back, at its written time. A check of another tab.json changes nothing; moving the whole tab takes the check along. "Can't tell" isn't dimmed any more: only a note the record speaks against is, 97 of
  As I Am's 1,794 notes (804 before) and 142 of In the Name of God's 3,335 (1,177 before). `golden/app/checked.py`, on a made-up song without a window: 16 checks, 0 wrong.
- **Not measured.** What the notes really are: nobody has checked either song by ear. The likeness comes from the same stem the check listened to. basic-pitch votes on every pitch change, so what it can't hear is never mended.
  Made-up strings are cleaner than a record, and "can't tell" is 7 % there and 31 to 39 % in the songs.

## D156 — How far down does the worst cycle go? Cores decide it, and the obvious last step froze an amp

- **Question.** Blood's worst cycle was 4.66 ms and Rust's 4.36 in one run each (three amps, 512 frames, 10.67 ms a cycle). Can it go below Rust's, with the pitch shifter on too?
- **Method.** `blood/rigd/check/worst.sh`: the real rigd with three TONE3000s in real time on an audio server of its own, 12 s (1,123 cycles) a run, versions taking turns, the machine otherwise a quiet desktop. ST -4 sends the rig's own retune message, which
  runs rigd's shifter in all three amps. `BUSY=6` plays endure.sh's presets, pedals, effects and takes at six times the pace, with a copy of the owner's preset folder, so presets really load (they never did in this box before). The worst of a run is one cycle and jumps about, so the table has the middle and the highest of the runs' worsts. `d156/cycles.csv` has every run.

  | ms | shift | runs | half | 99 % | 99.9 % | a run's worst: middle / highest | cycles over 3.5 ms |
  |---|---|---|---|---|---|---|---|
  | Rust 137b513 | off | 6 | 3.09 | 3.95 | 4.33 | 4.42 / 5.31 | 10.0 % |
  | Blood 14c8078 | off | 7 | 3.07 | 3.98 | 4.43 | 4.54 / 5.30 | 11.0 % |
  | **as merged** | off | 5 | 2.28 | 2.84 | 3.56 | **3.66 / 5.11** | 0.12 % |
  | Rust 137b513 | -4 | 7 | 3.02 | 4.06 | 4.44 | 4.57 / 7.96 | 11.4 % |
  | Blood 14c8078 | -4 | 6 | 3.15 | 3.98 | 4.37 | 4.39 / 4.89 | 12.0 % |
  | **as merged** | -4 | 5 | 2.27 | 2.84 | 3.28 | **3.53 / 4.62** | 0.05 % |

- **What did it** (`blood/rigd/cores.blood`). The clean amp ends the cycle, and it often ran on a slow core or shared a fast one with the heavy amp. Now each has a fast core of its own, the front and the bus go with the clean one, and the harmony has the slow
  cores. rigd also holds `/dev/cpu_dma_latency` at 1 us while it plays: a sleeping core needed up to 1 ms, and the three wake-ups of a cycle went from 0.2 to 0.05 ms at the middle.
- **Keeping an amp to its core is not safe, giving it the whole core still less.** With core scheduling (nothing else on the core's other half) the timing was the best of all, worst 3.0 to 3.2 with the shift on. Then endure.sh had the heavy amp stand still for a second, 98 late cycles, in its first 96 s. It didn't come back in some 270 real preset loads after that.
  `d156/hold.c` shows how that can happen: an ordinary thread that holds a lock is the one kept off the core, and the audio thread spins for it. Longest wait there: 477 ms with core scheduling, 25 to 63 ms when only kept to two or four processors, 7 to 14 ms free, 6 to 15 ms when it may also go to a slow core. So an amp may leave, and goes home between two cycles. That is the model's explanation, not a trace of the stall itself.
- **Never sent home, it doesn't work:** the kernel leaves a thread where it last ran, amps that began on a slow core stayed there, and half the gain was gone (middle 3.1 ms).
- **The shifter** plays the same samples to the bit (six shifts, five block sizes). The splice search guesses all jumps eight at a time and measures only those that could win, and the prediction sums eight lags at once. A block of 512, on a fast core, at -4: 28 us on average, was 37; the dearest 47, was 74. Its delay is as it was (D122: picks 0.09 ms at the middle).
- **What is left** is mostly the machine. `d156/gap.c`, which only looks at the clock at rigd's priority, lost 1.29 ms on two cores at once in 25 s. One run in five still had a cycle over 4.36 ms.
- **Safe?** No late cycle in 28,125 of endure.sh with presets loading, nor in 16,869 of the busy runs (at least 238 loads; the log starts over, so more).
- **Not measured.** The owner's rig with the audio interface, GuitarMood's window and a real guitar beside it. Battery and heat with cores that sleep lightly. After the laptop has slept. Without the group `realtime`, or with one kind of core, rigd plays as before.

## D157 — The record's guitar under the Backing, turned while the song plays

- **Question.** The owner wants some of the record's guitar in Gig, by percent. Can mpv turn it in the middle of a song without a gap or a click, and is 100 % the record?
- **Hypothesis.** Yes, if the two files go through mpv side by side and only a volume filter changes. Practice's way, a new `lavfi-complex`, loses up to 42 ms each time (D79).
- **Method.** `d157/mix.py`, on a made-up Backing, guitar and their sum: mpv 0.42 plays into files, with the graph Gig uses, and the files are compared. `d157/mix.csv` has every number. In the app: `blood/golden/app/gig_skip.py`, with mpv into nothing.
- **Result.** At 0 % it's today's sound to -128 dB. At 100 % it's the record to -82 dB, which is the rounding of the 16-bit files. Both hold at 100 and 80 % speed, from the start and from second 7.3.
  - Turned from 0 to 100 % in steps of 1 % while it plays: not one sample more or less, and no step in the guitar larger than its own wave has (0.3999 and 0.4000). In the app the song's place stayed with the clock to under 0.1 ms.
  - Peaks: the Backing and the record both sit at the ceiling, and nothing between them goes over (0.64 to 0.70 for a ceiling of 0.70). `practice.with_guitar` is the gain that promises it.
  - **A seek makes mpv's filters anew, and the turned level is gone** (-40.6 dB: no guitar). Written into `af` again right before the seek, it stays (0.0 dB).
- **Conclusion.** Gig starts every song that has a Backing and a guitar stem this way, the guitar silent until the owner turns it. The live judge can't hear it: rigd's ears take rigd-front's guitar input (`blood/rigd/player.blood`), and mpv plays into the outputs.
- **Not measured.** A real song: a stem and a Backing from Demucs add up to the record only as well as Demucs splits it. How it sounds on the rig, and mpv into JACK while it turns.

## D158 — Gig looks faster than the record

- **Question.** The owner: "i seem to go faster than the real track", and they can't tell when a song is at its normal speed. Does the record play fast, does the tab run ahead of it, or does it only look so?
- **Hypothesis.** The road. Since #174 it was spread out before a fast part and closed again after it, so the notes changed speed while the music didn't.
- **Method.** `d158/sync.sh`: mpv with Gig's own arguments into JACK at 512 frames, on an audio server of its own, playing a click every second. A JACK client notes when each click comes out, and the place mpv says (what the road is drawn from) is compared. From the start, after a jump back, at 90 % and at 100 % again, with one file and with the guitar's stem under it. `d158/road.py` works out the seconds of road in the owner's window from the two real tabs.
- **Result.** The record isn't fast and the tab isn't ahead (`d158/sync.csv`).
  - 1.0000 s between clicks at 100 %, and 1.1107 s at 90 %. The owner's saved speed was 100 %.
  - The road is 11 to 21 ms behind the sound at 100 %, and 1 to 30 ms behind at 90 %. A jump and the guitar's filters (D157) don't change it.
  - The road of As I Am showed 4.9 s in calm parts and could go down to 1.4 s in fast ones: the notes moved up to 3.5 times as fast. In the Name of God: 4.5 and 1.4 s, 3.2 times.
- **Conclusion.** The road has one length for the whole song now, the longest at which all but 1 % of its notes have room for a 29-point number: 2.2 s for As I Am, 1.5 s for In the Name of God. Calm parts move faster than they did, and nothing changes speed. Show still sets it by hand. While a song plays the foot says its speed, in yellow when it isn't 100 %, and Normal speed (N) goes back.
- **Not measured.** Whether this is what the owner felt: it's the only thing found that changes speed. The interface's own delay after JACK, which is the same for every player, and the tab's own timing errors, note by note.
