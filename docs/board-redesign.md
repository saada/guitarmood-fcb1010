# Board redesign: every bank, every effect

**History.** Written when the rig was Python, QML and Rust; the files it names are at commit `137b513`. What's true now: AGENTS.md, README.md, docs/rigd.md.

Design only. Nothing here is built, and nothing was rendered or heard for it: rigd was live during the
whole study, so no bench ran. The Dream Theater bank and the core chain (input level, NAM/IR pairing,
the double cab, gate damage, Guitar Match, spectrum against the records) belong to the parallel d117 study.
This document covers the rest and shows only where the two meet.

**Evidence marks**
- **[M]** measured in the lab notebook (`experiments/README.md`, entry given).
- **[C]** read from code, plugin source or a file header.
- **[A]** arithmetic from [C].
- **[S]** a public source (section 6, "Sources").
- **[J]** judgment. It needs a bench or the owner's ear.

## 1. The short version

1. **The double-tracked presets aren't doubled.** Both sides are one performance, with the right side
   1.44 ms late and 2.88 dB louder. That is too short to sound like a second guitarist, and it combs
   when the sides meet in mono or in the air. Both numbers came from an old factory preset. [C][A]
2. **Every reverb is mono**, although most of the reverb IRs on disk are stereo. [C]
3. **Every delay is the same delay:** one darkening analog model, the same time on both sides (except U2 and
   Radiohead), about the same level in every song, fixed until the next build. [C][M D90]
4. **A sound change cuts the tails and leaves a hole** of 60–170 ms. [M D5]
5. **Leads are not leads.** Outside the Dream Theater and Maiden banks, SW8 moves the level by −1.4 to
   +0.9 dB. [M D27, D28]
6. **Modulation is off, leaking or in the wrong bank.** Songs whose identity is chorus load without it, and
   Van Halen, whose records have the Phase 90, has no phaser. [C][S]

**The design in one sentence:** let TONE3000 do what it does best (pedal, amp, cab), and move everything
with a tail, a tempo or a stereo image into one permanent stereo effects section in rigd, whose settings are
absolute per song and which never stops when the amp changes.

## 2. The board today

```
guitar (mono)
 └ rigd-front:  LSP gate → Guitar Match EQ (fil4) → whammy (splice shifter)
    ├ rigd-heavy:   wah → phaser → [TONE3000] → reverb/echo tail → octaver → chorus → solo level → High Cut ┐
    ├ rigd-clean:                  [TONE3000] → reverb/echo tail → chorus → High Cut                         ┤
    └ rigd-harmony: 3 × fat1 →     [TONE3000] → High Cut                                                     ┤
 ┌───────────────────────────────────────────────────────────────────────────────────────────────────────────┘
 └ rigd-bus: compressor (bypassed) → EXP B volume → limiter → out

 [TONE3000] = gate → pitch shift → 1 boost → 2 drive → 3 amp → 4 cab → 5 echo → 6 echo2 → 7 ambience
              (a stereo preset splits after 1 or 2) → align/spread → tone stack → +12 dB
```

### 2.1 Function by function

| Function | Block and place | Image | Settings today | Latency / CPU | What a good engineer would change |
|---|---|---|---|---|---|
| Gate 1 | LSP Gate Stereo, first on the guitar | mono | 10 ms RMS, attack 1, hold 20, release 30 ms; threshold = idle + 10 dB (−66 default) | 0 ms added; 5.8 µs/block [M] | Two gates in series, both before the gain. Neither removes the amp's own hiss. |
| Gate 2 | TONE3000 input gate | mono | −60 dB, hold 50, release 100 ms; Puppets 10/15 | not measured alone | As above. Keep one as the player's gate. |
| Wah | guitarix autowah, manual wah, before the amp | mono | one voicing; EXP A | not measured | The place is right. One voicing serves Hendrix, Page and Slash. No envelope filter preset. |
| Phaser ("Vibe") | LSP phaser before the amp, heavy only | mono in practice | Legends bank only | not measured | The place is right, the bank is wrong (section 6). |
| Whammy / pitch | splice shifter; TONE3000's shifter for retunes | mono | on demand | 2 ms at rest, ~11 ms shifting [M D49]; retune 11–31 ms [M] | Fine. Keep. |
| Boost / drive | slots 1–2, NAM | mono | 15 presets share one TS9 (D0/T6/L10), labeled "not on the record" | extra capture ≈ 0.13 ms [M D41] | One pedal can't be everyone's lead. |
| Amp | slot 3, plus right lane | mono or L/R | 38 authored presets, 19 split | 0.35–0.69 ms median per callback [M] | Five pairs (05, 07, 18, 20, 26) run the *same* capture and cab on both sides. |
| Cab | slot 4 IR, or baked into a full-rig capture | mono per side | 13 presets use a full-rig (or direct-out Rockman) capture on at least one side | 0 ms added | One Mesa V30/SM57 IR serves the DT leads, DT cleans and Whitesnake cleans. |
| Tone stack | TONE3000, after the image | stereo | 5/5/5 nearly everywhere | not measured | A post-cab EQ, so it is a mix EQ, not an amp's tone stack. Fine if used as one. |
| Chorus | LSP, **after** the delay and reverb | stereo, sides in antiphase | off at load on the heavy instance | not measured [D20] | It wobbles the reverb and the repeats as well. One type for JC-120, CE-2, Rockman and TriStereo parts. |
| Doubling | TONE3000 align (19 split presets, plus 06, 21, 22) or spread | R late | 1.44 ms or 14.9 ms | no added latency on L | Section 3.1. |
| Delay | IR inside TONE3000, or a rigd tail | **dual mono** | 320–550 ms, at most 8 repeats, two-pole darkening | an IR over 1 s bursts 1.2–2.4 ms [M D25] | No ping-pong, ducking, modulation or tape wear. No live time or tap. |
| Reverb | IR inside TONE3000, or a rigd tail | **mono IR** | one house level: −12.7 dB ± 1.5 [M D30] | as above | First channel only is read; the level is Back in Black's for every record. |
| Octaver | gx_detune, **after** amp, cab and tails | mono | toggle | not measured | An octave of a finished, distorted, reverberated mix is mud. It belongs first in the chain. |
| High Cut | IIR, last on each track | stereo | 7 / 10 / 16 kHz by tag | 0 ms; −10.3 dB at 8–12 kHz, 0.02 dB in presence [M D91] | One static top for every heavy sound, and no matching low cut anywhere. It darkens the reverb and delay too. |
| Bus | compressor bypassed (D16), EXP B, limiter −1 dBTP | stereo | — | limiter 64 samples (1.3 ms) | EXP B is after the reverbs, so a volume swell can't ring into a delay. |

Total latency is 34.6 ms with the JP70 (36.6 ms with the Boden) at 512 samples [M D97, computed]. **Nothing
in this design adds to the direct sound's latency.** Every new effect is a parallel wet path or a
sample-by-sample filter.

### 2.2 The faults, by how much you should hear them

| # | Fault | Evidence |
|---|---|---|
| F1 | **The fake double.** `BASE_PARAMS` freezes `alignOffset 0.53`, which TONE3000 maps to (0.53·2−1)·24 = **1.44 ms on the right**. The wobble bends it by at most about ±0.4 ms and under 2 cents, so it is almost static. In mono, two equal sides lose about 15 dB in the 315 Hz third-octave band, 11.5 dB at 400 Hz and 9.5 dB at 1 kHz. Under about 2 ms, listeners hear one sound pulled between the two speakers, not two guitars. D38 already saw the mono sum comb. | [C][A][S][M D38] |
| F2 | **The right side is 2.88 dB louder** (`outputBalance 0.56`, ±24 dB per unit per side). The bench shows exactly that on identical pairs: Puppets, Is This Love and Every Breath +2.9 dB, Pyromania +2.7. It also tilts one-amp "spread" presets: VH 1984, Hysteria, Comfortably Numb and Purple Rain are +4.2 to +4.3. Dream Theater, Maiden, Stormblade and Back in Black were trimmed by hand and are level. | [C][M D91 `rigsim-after.csv`] |
| F3 | **Mono reverb.** `trimmed_ir` and `reverb_tail` keep channel 1. The Lexicon 480L halls, plates, rooms and chamber and the Twin spring have 2 channels, the EMT 140 has 4. The MIT ballroom really is mono, and only 0.58 s long. | [C] |
| F4 | **One house delay and one house reverb level.** Repeats sit near −9.2 dB in every song (D90) and reverb near −12.7 dB (D30). In U2's Streets the delay *is* the part, and it plays at the level of a rock solo's. The owner's own unsaved edits point the same way: I&W Clean `echo_mix` 0.131 → **0.896**, Maiden ambience 0.1 → 0.19. | [M][C] |
| F5 | **Tails die on every sound change**, and there is silence for 60–170 ms (D5; about 80 ms on rigd, D97). A program change silences TONE3000 with its delays inside, and `Tail::set(false)` stops without a fade. | [M][C] |
| F6 | **Leads are louder rhythms, or not even louder.** SW8 is −1.4…+0.9 dB (D27) and −0.1…+0.7 dB (D28). Only DT and Maiden get +2.5…+3 dB (D41), through a one-impulse IR with +21.9 dB of makeup. | [M] |
| F7 | **Chorus songs load dry.** PCs 18–22 sit on the heavy instance, where chorus is an SW7 toggle that starts off. Wah, octaver, chorus, phaser and harmony toggles aren't reset by a song change (`SONG_RESET` sends only CC 80 and 81), so an effect leaks into the next song. | [C] |
| F8 | **Leads and delays don't exist on the clean instance.** SW8 and SW9 don't reach it. | [M D32] |
| F9 | **Chorus after reverb, octaver after everything, volume pedal after everything.** | [C] |
| F10 | **Stacked modulation.** Hysteria Clean runs align wobble, spread wobble and the DAW chorus together. | [C] |

## 3. Each function: the better way, and what else was considered

### 3.1 Doubled rhythm
On most of these records the width is two *performances* (Crazy Train is two real takes hard left and right;
Rasmussen says Puppets never had fewer than four). No effect can invent the second take. The aim is a wide
image that doesn't pretend, and doesn't comb.

| Option | Mono sum | Latency | Verdict |
|---|---|---|---|
| Today: 1.44 ms, same rig | −15 dB hole at 315 Hz [A] | 0 on L | Stop. |
| Different amp and cab each side, **0 ms** | no delay comb; phase between captures must be checked | 0 | **Default for the pairs that already differ** (DT, Maiden, Djent, Radiohead, Back in Black). |
| Haas, 12–15 ms on one side | ripple −1…−6 dB per third-octave [A] | 0 on the early side | Wide but leans to the early side. Good as an interim: `alignOffset 0.75` = 12 ms. |
| **Side-only double:** a 12–25 ms copy with slow, irregular drift (±3–5 cents), added to L and subtracted from R | **exactly the dry guitar** [A] | 0; the direct sound stays centered | **Default for one-amp and same-rig presets.** |
| ADT: independent drifting copies left and right, different IR per side | shallow, moving comb | 0 on the center | Second mode, closest to a real double. Prototype against side-only. |
| Micro-detune ±6–9 cents, no delay (Eventide style) | slow beating | 10–20 ms on the wet only | Only for VH 1984, where the record has a harmonizer. |
| A looper or a second player | real | — | Practice idea, not the board. |

Acceptance test [J, to be fixed on the bench]: no third-octave band of the mono sum more than 4 dB under the
one-sided spectrum from 100 Hz to 5 kHz, sides within 0.5 dB.

### 3.2 Delay
Build one stereo delay in rigd: two delay lines, each with its own time, feedback and tone, plus cross-feedback.

| Type | How it differs | Used for |
|---|---|---|
| Digital (2290, SDD-3000, SRV-2000, DD-5) | repeats keep their top; slight modulation optional | DT, U2, Jungle intro, Hysteria, Comfortably Numb |
| Tape (EC-80, RE-201) | high and low loss each pass, slow wow, soft saturation | Eruption, Who's Crying Now, Jonny Greenwood |
| BBD (DM-2) | what we have today: dark, up to 300 ms | Purple Rain |

- **Patterns:** straight, dotted, ping-pong, two times (U2), one side only (Crazy Train).
- **Tempo:** the time is stored as a note value plus `tempo_bpm`; a time in ms stays possible where a record's
  ms are documented. `rigs/songs.csv` has no tempo column yet.
- **Ducking:** wet drops 4–8 dB while the guitar plays and rises in the gaps. It is keyed from the clean
  input, so distortion doesn't confuse it. Solos only [J].
- **Alternatives:** installed guitarix `gx_digital_delay_st`, `gx_duck_delay_st` and `gxtape_st` are good for
  auditions but each covers one type, and switching types would mean switching plugins. LSP's slap delay has
  no musical feedback model we need. TONE3000 has no delay block; ours is an IR. **Own DSP wins** because
  spillover, tempo and absolute per-song state are the point, and a delay line is small, testable code [J].

### 3.3 Reverb
- **Use the IRs already on disk, in stereo.** Hall, plate, chamber, wood room and spring are real machines.
  rigd's `Tail::load` already takes two channels and runs both, so for tails it hosts this is a builder change. It needs
  headroom work: some reverbs share an IR with the delay.
- **Then feed them as a send,** not an insert: dry stays untouched, reverb gets its own low and high cut and a
  pre-delay, and delay repeats can feed it.
- **Set the level by song,** not to the house number.
- **Alternatives:** Zita-Rev1 (installed) was heard in D53: "fine", and the four reverbs in that test sounded
  "similar" to the owner. So *swapping the algorithm* is low value, and stereo and level are the real levers.
  Dragonfly, `sg-323`, Aether and others are packaged for Arch but not installed; no need shown.
- **Spring** is right only for the Twin (This Charming Man). A real *room* is best for DT, Puppets, Crazy
  Train and AC/DC, and short.

### 3.4 Chorus, phaser, flanger, rotary
One stereo modulation block in rigd **before** the delay and reverb, with these modes:

| Mode | Behavior | Used for | Confidence |
|---|---|---|---|
| `jc120` | one side dry, the other modulated | Every Breath, Rule the World, I&W Clean | [S] for Every Breath |
| `ce2` | mono triangle LFO, dry + wet | Purple Rain, Is This Love | [J]; the CE-2 details weren't verified |
| `ce1` | richer, slower, with a vibrato setting | This Charming Man | likely, not documented |
| `small-clone` | deep single voice | Nirvana | [S] pedal, [J] voicing |
| `rockman` | stereo BBD chorus tied to a short echo | Hysteria Clean | [S] |
| `tri` | three voices, 120° apart, panned L/C/R | Petrucci wide cleans | [J] for these records |
| `dimension` | two opposed voices, very shallow | gentle width | [J] |
| `rotary` | two rotors, slow | Comfortably Numb (RA-200), Cold Shot | [S] |

Pre-amp modulation stays pre-amp: wah, Phase 90, Uni-Vibe, flanger. The LSP phaser can serve VH now, and
guitarix's phaser and flanger are the alternatives. **LSP chorus** can cover `ce2` and an approximate `tri`,
but not "one side dry", and it can't change state atomically with a song.

### 3.5 Gate
- Keep **one** gate before the amp, driven by the clean input. That is already the best detector there is: it
  sees the pick, not the compressed amp. Set TONE3000's own to a safety floor, preset by preset, once the
  d117 results are in.
- **A key from the clean guitar acting after the amp** would remove amp hiss that no input gate can. But D53
  tried a dry-keyed post-amp gate and the owner rejected it as "robotic". If tried again, make it a gentle
  downward expander (ratio about 1.5:1, 6–12 dB at most, release over 200 ms), placed **before** delay and
  reverb so it never touches a tail. Alternatives: LSP's sidechain gate and expander (installed), or own DSP.
  Low rank.

### 3.6 Rhythm and lead as two voices
- **Lead scene (first).** SW8 sets, absolutely: the song's own boost with its mid push, +2.5 to +3 dB, a mid
  EQ, delay on, more reverb, the double narrowed. No program change, so no gap. Level, EQ, delay and reverb
  live in rigd; only the pedal stays a TONE3000 toggle.
- **Lead rig (where the record used another amp or pedal).** A second warm TONE3000 holds the lead preset and
  SW8 crossfades in 20–30 ms. Candidates: Purple Rain (clean to distorted), Hysteria (Rockman solo), Satan
  (its own Lead preset is a separate PC), Nirvana clean to dirty, Radiohead.
- **Where the second instance comes from:** `rigd-harmony` is only used in the Maiden bank. Elsewhere it could
  be the spare: load the next sound there, then crossfade, making *every* change gapless. This needs its
  pitch shifters bypassed and its input opened. A fourth instance is the simpler, dearer alternative. D97
  already suggested a warm instance. Neither has been benched.

### 3.7 Wah and filters
Keep position and pedal. Give each song a range and Q (Hendrix V846, Page parked, Slash), as data. An envelope
filter (`gxautowah` in auto mode, installed) has no song today, so leave it out until one asks.
Expose per-preset **low cut** beside High Cut (70–100 Hz for heavy, lower for cleans) [J]. Low cut goes on
delay and reverb returns at 150–250 Hz in every song [J].

### 3.8 Amp, cab, and full-rig captures
| | Amp capture + IR | Full-rig capture |
|---|---|---|
| Truth to one real rig | depends on the pair | usually best |
| Change mic, cab, speaker | yes | no |
| Stereo from one amp | two mics on one cab at 0 ms | no |
| CPU | capture + short convolution | one capture |

**Rule:** amp capture + IR by default. A full rig stays where it *is* the documented rig or the only good
capture (Hiwatt + Fane, Satan, JTM45/100). Never put a second cab after one. Cleans get their own cab: the
Mesa V30/SM57 IR on Is This Love's clean is a choice, not a documented fact, while ToT Clean's Rectifier 4x12
is documented. Leads may use a second mic (U87 or R121 blend) for body [J].

### 3.9 EQ match to the record
Static six-band moves hide what the record's mix did. Better: a per-preset minimum-phase match filter, from
the long-term spectrum of a guitar-only passage against the preset playing the same part, smoothed to a third
of an octave, limited to ±6 dB, and only 80 Hz–8 kHz. It adds no latency.
- **Limits:** separated stems have artifacts, panned doubles and bleed. Match timbre, never the last dB.
- D91 shows the static top is one thing to revisit; the owner has since opened ToT to about 15 kHz.
- d117 is building this comparison for Dream Theater. Reuse its tool for the other banks; don't build another.

## 4. Target signal flow

```
guitar (mono)
 │                                        key (clean) ───────────────┐
 ├ GATE → Guitar Match → whammy → octaver → wah → phaser/vibe/flanger │        rigd-front
 │                                                                    │
 ├──► TONE3000 A   boost → drive → amp → cab      (rhythm / this sound)│
 ├──► TONE3000 B   boost → drive → amp → cab      (lead / next sound)  │        amps only,
 └──► TONE3000 clean                              (harmony in Maiden)  │        no tails inside
          │ crossfade 20–30 ms, never a gap                            │
          ▼                                                            │
   LEVEL + EQ      lead lift · lead mids · low cut · record match · High Cut
          ▼                                                            │
   (gentle expander, optional) ◄───────────────────────────────────────┤
          ▼                                                            │
   DOUBLE          side-only · ADT · off                               │
          ▼                                                            │        rigd FX section:
   MODULATION      jc120 · ce2 · ce1 · rockman · tri · dimension · rotary       always running,
          ▼                                                            │        absolute per song,
   EXP B volume    (before the tails: swells ring on)                  │        stereo
          ├───────────────── dry ─────────────────┐                    │
          ├► DELAY  L/R times · ping-pong · digital/tape/BBD · duck ◄──┘
          │      └──► (part of it) ─┐             │
          ├► REVERB send: stereo IR ┘ ────────────┤
          ▼                                       ▼
        (both returns: own low and high cut) → SUM → limiter → out
```

- All of it runs inside the existing output client after the amps. The dry path gains no block of latency.
- Kill switch: the tuner mute and "stop" must also mute the returns, or a tail keeps ringing into the tuner.
- EXP B before the tails changes its feel: heel down no longer silences a ringing delay at once. Decision D4.

## 5. Ranked changes

Effect: ●●● obvious to anyone, ●● clear to the player, ● subtle. Latency is on the dry sound.
CPU in the table is an estimate [J] unless marked: **no new block has been timed.**

| Rank | Change | Hear | Work | Latency | CPU | Evidence |
|---|---|---|---|---|---|---|
| 1 | Fix the image: balance 0.50, no 1.44 ms offset, then re-level | ●●● on stereo presets | small, data | 0 | 0 | [C][A][M] |
| 2 | Per-song delay and reverb levels | ●●● U2, Purple Rain, Numb, DT cleans | small, data + ear | 0 | 0 | [M][S]; owner's edits |
| 3 | Absolute effect state per song; chorus on at load for chorus songs | ●●● 80s Clean | small | 0 | 0 | [C][S] |
| 4 | Stereo reverb | ●●● on headphones | small to medium | 0 | ≈ 0 in rigd's tails, which already run two convolvers on the same mono IR [C] | [C] |
| 5 | rigd delay with types, two times, tempo and **spillover** | ●●● leads and every change | large | 0 | small | [C][M D5] |
| 6 | Real lead scenes in every bank | ●●● | medium | 0 | ≈ 0 | [M D27, D28, D41] |
| 7 | Modulation block before the tails | ●● to ●●● on cleans | medium to large | 0 | small | [S][C] |
| 8 | Side-only double / ADT | ●●● one-amp and same-rig presets | medium | 0 | small | [A][J] |
| 9 | Pre-amp phaser for Van Halen; octaver moved first | ●● | small | 0 for the phaser; octaver adds delay only when on | unmeasured | [S][C] |
| 10 | Gapless changes with a warm second TONE3000 | ●● between songs, ●●● for lead rigs | large | 0 | one more active amp; **bench first** | [M D5, D97][J] |
| 11 | Different cabs for cleans; second mics for leads | ●● | medium, ear | 0 | ≈ 0 | [J] |
| 12 | Record match EQ for all banks | ●● to ●●● | medium, needs d117's tool | 0 | small | [J] until d117 reports |
| 13 | EXP B before the tails | ● to ●● | small | 0 | 0 | [J] |
| 14 | Keyed gentle expander after the amp | ● | medium | 0 | small | D53 is evidence *against* a strong one |

### CPU headroom
At 512 samples the critical path uses 0.26 of the cycle on average, 0.39 p99 and 0.41 max, with 0 xruns
[M D109]. At 256 it was 0.39 / 0.65 / 0.74 with 1.9 xruns a minute, so the rig stays at 512. The amps run in
parallel; the effects section is **in series** after them, so its cost adds directly to that path. Budget:
0.05 of the cycle (0.5 ms) for the whole section, checked by p99 and max, not the mean. Moving echo IRs out
of TONE3000 pays some back, because IRs over 1 s burst 1.2–2.4 ms there [M D25]. Reverbs longer than a block must
use a partitioned convolver with an even load, or the bursts only move.

### Fixed constraints: do any stand in the way?
- **Fixed slots:** no. Moving echo and ambience out of slots 5–7 empties them, and rigd's settings aren't
  re-applied by a program change (the D8 trap). Slots 1–4 stay fixed.
- **No flashing:** no. New meanings go through `fcb_router.py`.
- **Presets as code:** helped. One `fx` object per preset replaces effect settings spread over JSON, tone.csv,
  IR builds and MIDI toggles.
- **Free native software:** no limit felt.
- **Qtractor as fallback host: yes, this one.** It can't host the rigd effects section. See decision D1.

## 6. Bank by bank, song by song

**Doc** = documented in a public source, **rep** = reported or second-hand, **inf** = inferred, **?** = nothing
found. "Ours" is the preset at 764d9eb. Full gear notes and links are in each preset's `rig` and `sources`
(`rigs/NN-*.json`); extra links are below the tables. Tempos are the presets' own.

### Dream Theater (d117 owns the amp sound; only effects here)
| Preset | Record | Ours | Change |
|---|---|---|---|
| 33 I&W Clean | "Crystalline", chorus and delay (doc, Thomann). For Metropolis: cleans multitracked at changed tape speeds for a natural chorus, maybe doubled with acoustic; source guitar a small Zoom unit (doc, Loudwire) | JC-120, LSP chorus after the hall, 350 ms at house level, all mono tails | `tri` or `jc120` chorus before a stereo delay; delay level per the owner's 0.896 edit, to be confirmed; stereo hall |
| 34 Images and Words | Rhythm dry; lead "drenched in delay"; TC 2290 (doc, Thomann) | dry rhythm, right idea; 1.44 ms double; lead +3 dB and 420 ms at house level | 0 ms pair; lead scene with a clearly louder, ducked, stereo digital delay |
| 35 ToT Clean | Record mostly dry (doc, Boss); amp clean through a Rectifier 4x12 (rep) | chorus, 380 ms, plate | short stereo room or plate, light chorus; the owner has already set echo to 0 |
| 36 Train of Thought | One head, one 4x12, mostly dry (doc, Boss) | near-identical amps each side, 1.44 ms | the offset is wrong here twice over; side-only double. Lead 462 ms, moderate |
| 37 Octavarium | Amps by album (doc, Music Players); effects ? | as above, 480 ms | same treatment |

### Iron Maiden
| Preset | Record | Ours | Change |
|---|---|---|---|
| 00 Maiden Heavy | Brave New World: three guitarists, band recorded live in the studio (doc, Wikipedia); panning of each guitar ? ; Murray JMP-1/1960BV, Smith DSL (rep) | the right idea: two different rigs L/R; 1.44 ms; 375 ms delay | 0 ms; keep the lead lift; stereo room; delay digital |
| 01 Maiden Clean | 80s cleans: light chorus (rep) | Twin pair, chorus, 380 ms + plate | keep; chorus before tails, stereo plate |
| 02 Maiden Acoustic | dry (rep) | two body IRs, small room, 1.44 ms | 0 ms or a wide pair; stereo room |
| 38 Maiden Harmony | twin leads, one player per side (common practice, inf) | generated: the partner's rig | pan it opposite the lead; same delay as the lead |

### 80s
| Preset | Record | Ours | Change |
|---|---|---|---|
| 03 Van Halen I | One guitar on one side, echo chamber opposite (doc). Phase 90 on Ain't Talkin' (doc, vhnd) | same amp both sides, two cabs, chamber louder on the right; phaser not available | **one** amp, left; stereo chamber thrown right; Phase 90 on SW7. The 320 ms solo delay is inf |
| 04 VH 1984 | Single-tracked; subtle Eventide on every song, split to both sides (doc) | mono amp with a static 14.9 ms spread, +4.2 dB right | micro-detune double (a few cents, short), level sides; Phase 90 on Drop Dead Legs only |
| 05 Pyromania | Marshall, layered (rep); mostly dry (rep) | **identical** amp and cab twice, 1.44 ms | side-only or ADT double, or a second mic; plate at half level |
| 06 Hysteria | Rockman, about eight parts on the chorus (doc, steveclarkguitar); distorted parts with chorus off (doc) | mono Rockman with 14.9 ms spread, wobble | ADT double; 529 ms stereo for the solo; wobble off |
| 07 U2 Streets | Two delays, about 350 and 530 ms, are the riff (doc, amnesta; not re-read). Delay unit on the take uncertain | right times per side, repeats ≈ −9.8 dB, 1.44 ms at 0.53 | the biggest delay fix: repeats close to the dry level, digital, slight modulation; hall quieter than the delay |

### 80s Clean
| Preset | Record | Ours | Change |
|---|---|---|---|
| 18 Is This Love | Split stacks, one with a PCM41 (rep) | identical stacks; dotted 489 ms; chorus **off** | dry stack left, modulated short delay right; chorus on at load |
| 19 Rule the World | Boss chorus and delay (inf) | JC-120, triplet delay, chorus **off** | `jc120` on at load; clean cab stays |
| 20 Every Breath | JC-120, one speaker straight, one chorused, panned each side, "really wide" (doc, Mix); no guitar delay. Some sources name an Electric Mistress | both sides the same, 1.44 ms, chorus **off** | **exactly `jc120`:** left dry, right chorused. The best single match of a mode to a record |
| 21 Hysteria Clean | Rockman-type chorus tied to echo (doc for the unit), layered; many jangle parts by Rick Savage (doc, MusicRadar) | three modulators stacked, 421 ms | `rockman` alone; stereo plate |
| 22 This Charming Man | Twin; CE-1 likely (inf); many layers (rep) | Twin, spring, spread, chorus **off** | double on, `ce1` very light, stereo spring |

### Variety
| Preset | Record | Ours | Change |
|---|---|---|---|
| 08 Comfortably Numb | Dyna Comp and Big Muff, Hiwatt **in parallel with** a Yamaha RA-200, a subtle long delay added in the mix (doc, Guitar World); solo a composite (doc, Guitar Player); 440–500 ms (rep) | Muff into Hiwatt, delay **off** at load, spread wobble as a fake rotary | `rotary` mixed under the dry; 460 ms on at load, low; big stereo plate; add the compressor |
| 09 Radiohead | Jonny RE-201, Ed DD-5 (doc, King of Gear) | two different rigs and delays, L/R | the best effect design we have. `tape` left, `digital` right, mostly a port |
| 10 Nirvana | Small Clone on the clean verses, and *with* the DS-1 on pre-chorus and solo; distorted tracks overdubbed, layered, panned (doc, Guitar World) | DS-1 both sides, no chorus pedal | clean scene (drive off, `small-clone`) and dirty scene; SW7 = Small Clone, not octaver |
| 11 Djent | Periphery usually double-track and pan hard (doc, Guitar World lesson; not this album) | two rigs, good | 0 ms; a real lead scene with a ducked stereo delay |
| 12 Purple Rain | "Chorus" (doc, Guitar World list); Boss DM-2 (rep); CE-2 not confirmed | chorus unavailable, delay off, house-level tails | the opening: `ce2` on, DM-2 low, large plate. Lead rig: drive + lift + longer delay |

### Modern
| Preset | Reference | Ours | Change |
|---|---|---|---|
| 13–15 Satan | captures, not records | mono, dry | side-only double as an option; low cut; a small room ● |
| 16 Satan Lead | — | a separate PC; 450 ms off at load | becomes the *lead rig* behind 14's SW8 |
| 17 Stormblade | — | same amp, SM57 left, MD 440 right, 1.44 ms | 0 ms: two mics on one cab is already right |

### 80s Leads
| Preset | Record | Ours | Change |
|---|---|---|---|
| 23 Who's Crying Now | Amp and pedal undocumented; EMT and tape (rep) | Twin, TS9, 500 ms, plate | `tape`, ducked, stereo plate a little louder |
| 24 Sweet Child | Verse rhythm goes from clean and dry to chorused, wah in the solo's second half (rep, isolated-track notes, excerpt only); SRV-2000 318 ms is *Jungle's* intro (doc) | mono, dry, plate | a verse scene with light chorus; 318 ms only for Jungle; solo lift |
| 25 Crazy Train | Two real performances hard L/R; solo a little left with a short AMS delay on the right; light flange; mostly room (rep, Owsinski) | **mono**; solo delay 380 ms | ADT double for the riff; solo: short delay, right only, light flange, room. **Our 380 ms is wrong** |
| 26 Master of Puppets | Two cabs, several mics, at least four rhythm parts, short room (doc, Tape Op and preset notes) | identical pair, 1.44 ms, +2.9 dB right | side-only or ADT double; level sides; Kirk's solo as a scene |
| 27 Eruption | Live chamber; EC-80 for the ending; Phase 90 (doc, vhnd) | same amp both sides, 300 ms echo on throughout | one amp, chamber opposite; Phase 90; echo on for the ending only |

### Legends
| Preset | Record | Ours | Change |
|---|---|---|---|
| 28 Pride and Joy | Vibroverbs and a Dumble, EMT (rep); no modulation | two amps, +0.9 dB, phaser on SW7 | 0 ms; phaser → rotary, labeled "Cold Shot" |
| 29 Voodoo Child | Wah, Fuzz Face, Marshall; no delay or modulation on the studio take (rep) | correct and dry | leave alone. Keep the Vibe for live versions |
| 30 Bohemian Rhapsody | Treble booster, AC30; solo without echo (rep) | correct | ADT double as an option; SW7 empty, not phaser |
| 31 Whole Lotta Love | Super Beatle (doc, Page); backward echo in the middle (doc) | Plexi stand-in, eighth echo | stereo room; long `tape` for the middle section |
| 32 Back in Black | Two players screened L/R; dead room; "very careful with reverbs, delays" (doc, Sound on Sound) | Malcolm left, Angus right, small room | 0 ms and nothing else. **This is the house reverb level's source, and the reason it is wrong elsewhere** |

FILM and LEARN hold no authored tones of their own, so they inherit these changes.

### Sources
- Precedence effect: <https://en.wikipedia.org/wiki/Precedence_effect>
- TONE3000 v0.0.12 source: <https://github.com/tone-3000/tone3000-plugin/tree/v0.0.12>
- Every Breath: <https://www.mixonline.com/recording/polices-every-breath-you-take-365310>
- Hysteria: <https://steveclarkguitar.com/articles-interviews/the-hysteria-album-sound/>
- Back in Black: <https://www.soundonsound.com/techniques/classic-tracks-acdc-back-black>
- Puppets: <https://tapeop.com/interviews/172/flemming-rasmussen-riding-the-sweet-silence>
- Crazy Train: <https://bobbyowsinskiblog.com/ozzy-osbourne-crazy-train-isolated-guitar/>
- Dream Theater: <https://www.thomannmusic.com/blog/?p=10096799>,
  <https://www.boss.info/us/community/boss_users_group/820/>,
  <https://musicplayers.com/2007/06/john-petrucci-too-many-guitars/>,
  <https://loudwire.com/dream-theater-john-petrucci-metropolis-part-i/>
- Comfortably Numb: <https://www.guitarworld.com/features/the-secrets-behind-david-gilmours-tone-on-pink-floyds-comfortably-numb>,
  <https://guitarplayer.com/news/bob-ezrin-on-david-gilmour-comfortably-numb-solo> (search excerpt)
- Nirvana: <https://www.guitarworld.com/features/the-secrets-behind-kurt-cobains-guitar-tone-on-nirvanas-smells-like-teen-spirit>
- Purple Rain: <https://guitarworld.com/features/greatest-guitar-effects-moments/5> (search excerpt)
- Van Halen: <https://www.vhnd.com/2014/09/29/eddie-van-halen-signature-sound-mxrs-phase-90-flanger-pedals/>,
  <https://www.eventideaudio.com/blog/blog-takeover-brev-sullivan/> (search excerpt)
- Sweet Child: <https://onstagemagazine.com/?p=17971> (search excerpt)
- Periphery: <https://www.guitarworld.com/lessons/jake-bowen-drop-tunings-octave-effects> (search excerpt)
- Brave New World: <https://en.wikipedia.org/wiki/Brave_New_World_(Iron_Maiden_album)>
- Not reachable, so taken from the preset's own notes: amnesta.net, gilmourish.com.

## 7. Migration: small steps, playable after each

Each step gets its own notebook entry and PR, with a before/after audition the owner can switch between.
Keep the old value in the entry so it can be put back.

| Step | What | Touches | Done when |
|---|---|---|---|
| 0 | **Bench for the image:** mono-sum dip, side balance, L/R delay and wet/dry level per preset | `rigsim.py` or a new script, tests | today's faults show up as numbers |
| 1 | **Image fix.** `outputBalance` 0.5 for all. `alignOffset` 0.5 for pairs that differ; interim 0.75 (12 ms) for the identical pairs (05, 07, 18, 20, 26), or their dry sound would collapse to mono. Undo the hand trims that compensated (`r_cab_db`, `r_amp_db`). Re-level | `tone3000.py` `BASE_PARAMS`, `rigs/*.json` params, `rigs/tone.csv` | sides within 0.5 dB, −14 LUFS kept |
| 2 | **Per-song wet levels**, starting with 07, 08, 12, 33, 23 | `tone.csv`; `verb_ratio.py`'s single target becomes a per-song one | the owner picks by ear |
| 3 | **Absolute state:** a song change sends every toggle its value; chorus on at load for 18–22; phaser in the VH songs | `rig.py`, `fcb_router.py`, `qtractor_rig.py`, GuitarMood's lamps | no effect survives a song change unasked |
| 4 | **Stereo reverb** in the rigd tails; then move reverbs still inside TONE3000 out to tails | `tone3000.py` `trimmed_ir`/`reverb_tail`, `qtractor_rig.py` `build_tails` | L/R of the tail differ; D86-style 10 min with 0 xruns |
| 5 | **rigd FX section, delay first,** with an `fx` object per preset. Old echo IRs stay until each preset is moved, so half-migrated is fine | `rig-host/src/fx.rs` (new), `main.rs`, `midi.rs`, `knobs.py`, `rigs/*.json` | offline tests: times to the sample, spillover across a PC, tempo; p99 inside budget |
| 6 | **Reverb send, returns' EQ, spillover** in the same section | as 5 | a ringing tail survives every switch |
| 7 | **Lead scenes** for every bank; the +21.9 dB impulse IR retired | `rigs/*.json`, `rig.py`, router, GuitarMood | SW8 lifts 2.5–3 dB everywhere, on cleans too |
| 8 | **Modulation and double** in the section; LSP chorus and TONE3000 align/spread off | `fx.rs`, `rigs/*.json` | mono-sum test passes |
| 9 | Octaver first; EXP B before the tails (if chosen); low cuts | `qtractor_rig.py`, `rig-host/` | — |
| 10 | **Gapless A/B** on the harmony instance, benched before it is built in full | `rig-host/`, `fcb_router.py`, `rig_host.py` | a change with no gap; 0 xruns in 10 min |
| 11 | Cabs for cleans, second mics, record match, optional expander | `rigs/`, d117's tool | per song, by ear and by spectrum |

Steps 1–3 are data and MIDI and give the most for the least. **Start step 1 only after d117 lands,** because both
want to change the DT pairs' balance and offset.

## 8. Decisions only the owner can make

- **D1. The Qtractor fallback.** The new effects can't run there. *Recommended:* let the fallback play amps with
  the old tails, frozen at today's sound, and stop asking it to match.
- **D2. Wide or honest?** A same-rig double can be mono-safe (side-only) or wider and closer to two takes (ADT).
  *Recommended:* side-only by default, ADT per song.
- **D3. Wet like the record or wet like the band room?** Per-song levels will make U2, Purple Rain and the DT
  cleans much wetter, and AC/DC no wetter. Is 0.896 on I&W Clean what was wanted, or a test? It is far above
  every other song.
- **D4. EXP B:** before the tails (swells, tails ring on) or after (heel down is silence)? *Recommended:* before.
- **D5. Switch meanings.** Proposed everywhere: SW7 = the song's own modulation, SW8 = the lead scene,
  SW9 = delay. The octaver would leave SW7 in Variety.
- **D6. Gapless changes** may use the CPU margin that keeps the rig free of xruns. Worth a bench?

## 9. Not known

- Nothing here has been heard or rendered. The CPU of the chorus, phaser, wah and octaver has never been
  measured (D20), and neither has any proposed block.
- The mono-sum numbers in F1 are for two equal, identical sides. Pairs with different amps comb less.
- rigsim can't render LV2 plugins, so today's chorus, phaser and High Cut need a live or stand-alone bench.
- Whether the harmony instance can stand in as a spare rests on reading the code, not on a trial.
- The records' delay and reverb *levels* are nowhere documented in the sources found. They must come from the
  records themselves or the owner's ear.
