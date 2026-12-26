# Moving the rig to Blood

**Done.** The app, the pedal's router, the presets and rigd are one program in [Blood](https://github.com/anomalyco/blood) 0.0.23, in `blood/`.
The Python, the QML and the Rust are out of the tree, and nothing falls back to them. Git's history has them: commit `137b513` is the last with all of it
(`git worktree add ../old 137b513` to run an old experiment).

This page has what isn't Blood, what's still open, which proofs went with the old code, and the compiler. "The record" below is the port as it was
written down on the way: it says "today's" for the Python and the Rust, and names files that are gone.

## What isn't Blood

| What | Where | Why |
|---|---|---|
| Demucs (a song's six stems) | `blood/listen/separate.blood` starts it with `uv` | A PyTorch model; nothing in Blood runs it |
| Basic Pitch (a stem's notes) | `blood/listen/transcribe.blood` starts it with `uv` | An ONNX model with its own pre- and post-processing |
| The checks that drive the real window, a private audio server, or stand-ins | `blood/golden`, `blood/*/side`, `blood/rigd/check` | Python scripts outside the program. Nothing the owner runs asks for them. They need `alsa-midi` and `numpy` |
| `experiments/` | the notebook's scripts | History. Those that import `tone3000`, `qtractor_rig` and the like need commit `137b513` |
| A few lines of C | `blood/rigd/check`, `blood/host/plugin/golden` | Made-up plugins and guitarists for the checks |

**What a new song needs on disk:** `uv` on the PATH. Demucs 4.1.0 runs on Python 3.12 with its packages in `~/.cache/uv` and the model `htdemucs_6s` in
`~/.cache/huggingface`; Basic Pitch 0.4.0 on Python 3.11 with its packages in `~/.cache/uv`. Each runs offline first and downloads only what's missing.
Neither ever used `guitarmood/.venv`.

## Which proofs went with the old code

The answers that the old code gave are kept in `blood/golden` and `blood/*/golden`, and `blood/check-all` still compares this code with them. What went is
every check that ran the old code beside the new:

| What ran side by side | What's left in its place |
|---|---|
| The golden files' makers (`make*.py`, `host/golden/gen`) | The files. A meant change is written into them by hand |
| The Rust rigd and Blood's on the same guitar, sample by sample; the metronome; the start of the Rust one after a crash (`rigd/check/{all,quiet,metronome,fallback}.sh`) | D135, D146 and D151 in the notebook. `rigd/check/{live,stops,endure}.sh` play Blood's alone |
| Both effect sections over the whole table (`golden/effects/full.sh`), and the DSP library against Rust's (`dsp/parity`) | Three renders kept bit for bit (`golden/effects/kept.json`) |
| The CLAP and LV2 hosts with real plugins and three real amps (`host/plugin/golden/compare.sh`, `tone3000/`) | Nothing. `box.sh`, `endure.sh` and `take.sh late` or `taps` need a folder that `tone3000/rig.py` made, so they need commit `137b513` first |
| Every preset, the command line, the downloads and the sign-in, and rigsim with the real TONE3000 (`golden/presets/{real,cli,web,sim,play}.py`) | The kept answers (`golden/presets/*.json`); all 39 presets gave rigsim.py's numbers three times before it went |
| The router against `fcb_router.py` on a live sequencer | The recorded trace, and `runner/side/life.py` |
| The rig's commands, pedal MIDI, tones, guitars, phone, covers, publishing, recorders, Studio and listening against the Python's | The kept answers, and `golden/app/window.py`, which presses the same things in the real window with stand-ins |
| The screens against the QML, picture by picture | The kept drawings (`golden/window`) and each screen's own tests |
| Qtractor's session, and the way back (`rehearse-switch`, `evenings.py`) | Nothing: both are gone |
| `rigs/board.csv` against `rig.py`'s tables | It's the only board now. `guitarmood rig verify` checks it |

## What's still open

Gathered on 26 December 2026. "Shows" is what the owner would notice.

**Only stand-ins so far.** It passed on made-up things and has never met the real one:

- The host on the real interface, by ear. Shows: a click, a hole between two sounds, the doctor's dropouts higher than before.
- The router with the real pedal, and writing the setup to a pedal. Shows: a press that does nothing or comes late; after setup, a switch that does the wrong thing.
- The guitar itself: the tuner, Practice's scores, a guitar's match. Shows: a needle that jumps, notes you played counted as missed.
- The metronome and the click by ear. Shows: a click that drags against the record.
- Cameras and phones. Shows: an Angle without a picture, a clap that's seen and heard apart. Made-up ones are within 14 ms.
- YouTube, TONE3000's sign-in and GitHub. Shows: a sign-in or an upload that ends in an error.
- The album covers' real sites. Shows: a preset without its cover.
- The phone page over Wi-Fi. Shows: a page that doesn't open, or a board that lags.
- The doctor's journals, its silence watch and a real USB cut. Shows: a dropout without a cause, or "nothing comes out" while you hear yourself.
- The laptop's sleep, or the interface pulled out, while the rig plays. Shows: no sound after waking or plugging in.
- The window on the owner's own display, with a real mouse, and how smoothly the highway moves there. Shows: a highway that stutters, a click that misses.
- `bootstrap.sh` on a fresh laptop. Shows: the setup stops halfway.

**Known to be so:**

- A part of the host that hangs costs the sound for about 6 s. Shows: silence, then the rig is back.
- A mistake in an audio block (a trap) makes the rest of that block silent. Shows: one click or a short hole.
- A Take's beginning can make one cycle late: seen twice in the benches (D146, D147), cause unknown. Shows: a click just as a Take starts.
- Knobs turned on a preset other than the one playing reach the rig at its next start, when the rig came back by itself. Shows: after a crash, a turned sound is back as it was.
- With the rig closed, Studio's "Save and practice" opens an empty practice stage (`golden/songwork/see.py … jobs`). Shows: the Section is saved, but has to be picked again.
- `ui` can't take a file dropped on the window. Shows: a tab or a song has to be pasted as a path or picked with the button.
- `ui` has no input methods on Wayland. Shows: accents and other scripts typed through one don't arrive.
- The phone page is plain HTTP. Shows: nothing, and that's the risk: on a venue's Wi-Fi someone listening can press switches. Turn it off there.
- The window has its own two looks and doesn't follow the desktop's theme. Shows: other colors than the desktop's.
- Splitting a song (Demucs) and reading its notes (Basic Pitch) stay Python programs outside, which `uv` runs. Shows: without uv, or without internet the first time, no Backing and no notes for a new song. The app says which.
- A changed `blood/router` or app plays only after it's built again (`blood/update`); only rigd is built at each start. Shows: a fix that seems to do nothing.
- Blood is pre-1.0: its compiler can be wrong and its language changes. Shows: nothing until an upgrade, which is why the version is pinned and every build compared.

**Fixed since it was written down:**

- ~~Practice plays on when Studio or Takes plays~~: one thing plays at a time, and what starts last is heard; only a Take that records isn't cut (`app/one_plays.blood`).
- ~~Nothing in the app says that rigd died~~: the doctor's banner says in red when rigd or the router stopped, whether it's coming back, and what to do (D154).
- ~~A camera's recorder that's cut off in the millisecond it starts can stay~~: D153, `lifeline/`.
- ~~No JACK or CLAP host in Blood~~: `rigd run` (D135).
- ~~The `libjack` client beside TONE3000 never tried~~: three amps at 512, 0 late cycles (D146, D147).
- ~~FILM IT opens no camera~~: `filming/devices.blood`, `golden/filming/live/cameras.py`.
- ~~Recorders and cameras that go on after the app has closed~~: D148, D150.
- ~~With the Blood host, a Take records on for hours when both programs die~~: it ends by itself (D149).
- ~~A Take that lost sound could be the best one~~: it says so and is never picked (D146).
- ~~History can't undo a knob or an installed tone~~: `golden/app/window.py taken_back`.
- ~~Practice can't switch Sections, change the click or play the plan while it runs~~: `golden/app/learn.py`.
- ~~A window takes 2.5 s because the NVIDIA card wakes up~~: the processor's own chip draws, 0.3 to 0.7 s (`app/gpu.blood`).
- ~~Screens that aren't drawn or say "isn't connected"~~: only on made-up screens now.
- ~~A rig that crashed comes back without its song~~: the router tells it everything again (`Translator.again`).

## The compiler

It's public, MIT licensed and released almost daily, five times between 22 and 25 December. It calls itself early
pre-alpha, with no backward compatibility before 1.0
([README](https://github.com/anomalyco/blood/blob/dev/README.md)).

| | |
|---|---|
| File | `blood-0.0.23-linux-x86_64.tar.gz` |
| Source | <https://github.com/anomalyco/blood/releases/download/v0.0.23/blood-0.0.23-linux-x86_64.tar.gz> |
| Size | 134,322,005 bytes (128 MiB); 246 MB unpacked |
| SHA-256 | `22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a` |
| Checksum list | [`SHA256SUMS.txt`](https://github.com/anomalyco/blood/releases/download/v0.0.23/SHA256SUMS.txt), 631 bytes |
| Installer | [`tools/install/install.sh`](https://github.com/anomalyco/blood/blob/dev/tools/install/install.sh), 28,821 bytes |

It lives in `~/.local/opt/blood-0.0.23`, unpacked from the archive without the installer, and is called by its full path.
`PATH` and the shell files are unchanged. The installer is
a shell script that needs no root. It downloads the two release files over HTTPS and refuses the
archive if its SHA-256 or its file list looks wrong. It runs `blood --version` once, installs to
`~/.blood/toolchains/v0.0.23`, and links `~/.blood/bin/blood`. It prints the `PATH` line and leaves shell files alone.
The checksum list comes from the same release as the archive, so it catches a damaged download, not a hacked
release. We found no signature.

This laptop meets the [requirements](https://github.com/anomalyco/blood/blob/dev/README.md#get-started): glibc 2.44
(2.27 needed), Clang 23.1.5 (16 needed, 19 to build a window), and a CPU with AVX2.

Two settings to start with:
- **Pin the version.** `toolchain: "0.0.23"` in `workspace.blood`. Each upgrade is its own commit that reruns all
  golden data.
- **Limit the cache.** Blood's cache may grow to 10 GiB
  ([source](https://github.com/anomalyco/blood/blob/dev/docs/compiler-workflow.md#the-cache)) and the laptop's `/home` had
  9.1 GB free. Set `BLOOD_CACHE_MAX_GB=2`.

# The record

Written during the port. What it says against the page above is out of date.

## What Blood has for us

| We need | What the sources say | Verdict |
|---|---|---|
| Call C | `extern service` declares C functions, and `package.blood` lists the symbols, libraries and C files ([ffi](https://github.com/anomalyco/blood/blob/dev/docs/guide/ffi.md)) | yes |
| C structs | `@repr(C)` structs, unions and tagged enums cross by pointer or by value (same page). A `CStr` inside a struct has the wrong size today ([#3068](https://github.com/anomalyco/blood/issues/3068)); use a raw pointer | yes, with care |
| Variadic C calls | The parser takes `...` in a C declaration ([source](https://github.com/anomalyco/blood/blob/dev/compiler/syntax/parse/item.blood)), but the guide doesn't mention it. Calls through a pointer can't be variadic | probably |
| Tables of C function pointers (CLAP, LV2) | `std.ffi.CFn` holds one in a struct ([source](https://github.com/anomalyco/blood/blob/dev/std/ffi/cfn.blood)), and `@indirect` calls one ([example](https://github.com/anomalyco/blood/blob/dev/examples/c-host/words.blood)) | yes |
| `dlopen` | No library for it yet ([#3223](https://github.com/anomalyco/blood/issues/3223)). Declare `dlopen` and `dlsym` as C functions, or use a few lines of C | workaround |
| Be called from C, on a thread C made | An `@export` function can be called on any thread, several at once, with no setup call ([c-host](https://github.com/anomalyco/blood/blob/dev/examples/c-host/README.md)) | yes |
| Shared and static libraries | `--emit cdylib` and `--emit staticlib` on Linux x86-64, with a generated C header ([targets](https://github.com/anomalyco/blood/blob/dev/docs/targets.md)). A Rust build can link the static one (c-host). Never unload a shared one: the host crashes when a thread ends ([#2472](https://github.com/anomalyco/blood/issues/2472)) | yes |
| Threads and atomics | `std.sys.Threads` starts named OS threads ([source](https://github.com/anomalyco/blood/blob/dev/std/sys/thread.blood)). `std.sync.Atomic` has the usual memory orders, but only for integers and booleans ([concurrency](https://github.com/anomalyco/blood/blob/dev/docs/guide/concurrency.md)) | yes |
| No allocation in the audio callback | No garbage collector. `heap_allocs()` counts allocations per thread, and `@budget(max_heap_allocs: 0)` traps on one ([perf](https://github.com/anomalyco/blood/blob/dev/docs/guide/perf.md)) | yes: none after the first call (D125) |
| Floats and SIMD | `f32`, `f64`, `fma`, the usual math functions and `std.simd`; builds use AVX2 by default (perf). We found nothing that turns denormals off, which rigd does on every audio thread, so that takes a line of C | yes |
| Files, sockets, processes | `std.sys` has files, TCP, Unix sockets, `epoll`, signals and child processes ([list](https://github.com/anomalyco/blood/blob/dev/std/sys/README.md)) | yes |
| JSON, regex, zip, CSV | `std.json`, [`regex`](https://github.com/anomalyco/blood/blob/dev/pkg/regex/README.md), [`zip`](https://github.com/anomalyco/blood/blob/dev/pkg/zip/README.md), [`csv`](https://github.com/anomalyco/blood/blob/dev/pkg/csv/README.md) | yes |
| XML | [`xml`](https://github.com/anomalyco/blood/blob/dev/pkg/xml/README.md) scans tokens. We'd write the tree and the writer | partly |
| HTTPS | Exists, but its TLS is unaudited and marked not for production ([security](https://github.com/anomalyco/blood/blob/dev/.github/SECURITY.md)) | not for sign-ins: run `curl` |
| Tests | `blood test`: seeded and property tests, fake files and clocks, sanitizers ([testing](https://github.com/anomalyco/blood/blob/dev/docs/guide/testing.md)) | yes |
| Audio blocks | [`audio`](https://github.com/anomalyco/blood/blob/dev/pkg/audio/README.md): FFT, partitioned convolution, resampling, WAV, YIN, loudness | useful, unproven |
| A window | [`ui`](https://github.com/anomalyco/blood/blob/dev/pkg/ui/README.md) draws native Wayland and X11 windows on the GPU, with layout, text, animation and PNG rendering without a display | yes, see below |
| Qt or C++ | No Qt binding in the repository. C++ has to sit behind a C interface | our own shim |

### Blockers and risks

1. **Realtime audio isn't proven on a sound card.** ~~Nobody shows a JACK or CLAP host in Blood, and we haven't run one.~~ `rigd run` is one, and
   it kept time with three amps on an audio server of its own (D146). A trap (an index out of range, an integer overflow)
   returns zero and skips the rest of the call. The program goes on, but that block is silent or cut short.
2. **The compiler can be wrong.** v0.0.23 fixes a miscompile that v0.0.21 and v0.0.22 had
   ([release notes](https://github.com/anomalyco/blood/releases/tag/v0.0.23)), and the ownership checker still accepts some
   unsafe programs (security page). So every step compares old and new output, and keeps the old build at hand.
3. **The window is the largest job.** GuitarMood is 72 QML files, 15,745 lines, plus its Python bridges. Blood's `ui` has
   no QML, no file dialogs on Linux, no Wayland input methods, and at most 256 strokes and 128 triangles in a canvas
   (`v.tris` takes more). It also needs `wgpu-native` v29, a second download to approve later:
   `wgpu-linux-x86_64-release.zip`, 15,962,605 bytes, from
   [gfx-rs/wgpu-native v29.0.1.1](https://github.com/gfx-rs/wgpu-native/releases/tag/v29.0.1.1).
4. **The language changes under us.** No compatibility is promised before 1.0, hence the pinned version.

### Compile times

On the owner's laptop, at `nice 19`, in seconds:

| Build | Blood, 9,812 lines | rigd in Rust, 7,971 lines |
|---|---|---|
| check, clean | 0.37 to 0.40 | 4.6 |
| check, one line changed | 0.03 | 0.32 to 0.39 |
| unoptimized build, clean | 1.14 to 1.21 | not measured |
| unoptimized build, one line changed | 0.30 to 0.32 | not measured |
| optimized build, clean | 2.25 to 2.28 | 14.5 |
| optimized build, one line changed | 0.49 to 0.53 | 8.7, 8.8 and 17.2 |

Load was 2.7 to 3.1 for Blood and 4 to 8 for Rust. **The two programs aren't alike.** The Blood one is `live_levels` 38
times over with every function made different, and it has no dependencies. rigd is real audio code with about a hundred
crates, which a clean build compiles too. So this shows that Blood is fast at this size, not how fast rigd itself would
build. Our real module with its golden runner (351 lines) takes 1.5 s clean and 0.36 s after a one-line change, optimized.
Data: `experiments/d125/compile.csv`.

The Rust numbers again, with the first runs on a busier machine:

| Build | Quiet machine (load 4 to 8) | Busy machine (load 10 to 18) |
|---|---|---|
| `cargo check`, clean | 4.6 s | 21.8 s |
| `cargo check`, one line changed | 0.32 to 0.39 s | 0.49 to 0.68 s |
| `cargo build --release`, clean | 14.5 s | 38.1 s |
| `cargo build --release`, one line changed | 8.7, 8.8 and 17.2 s | 20.4, 24.4 and 37.0 s |

Crates were already downloaded. "Clean" is one run, "one line" is three: a new constant in `pitch.rs`. Other programs
were running both times, so these are upper bounds.

## What we have

Counted at `791a3e7`.

| Part | Files | Lines |
|---|---|---|
| Python tools at the top level, `lib/` and `rig-host/export.py` | 40 | 24,281 |
| GuitarMood's Python | 49 | 19,529 |
| GuitarMood's QML | 72 | 15,745 |
| Tests (Python) | 79 | 20,032 |
| rigd (Rust, one crate) | 20 | 7,971 |
| Experiments: benches behind the lab notebook | 213 Python files | 23,447 |

The live judge's onset detector and the tuner are modules of the rigd crate, not crates of their own. The only other Rust is
the old language benchmark in `experiments/lang_bench/` (1,342 lines).

### Python, by job

Lines are in parentheses. "Used by" leaves out tests.

| Job | Modules | Used by |
|---|---|---|
| Rig files | `tone3000` (2411), `qtractor_rig` (1234), `rig` (729), `lib/fcb1010` (487), `knobs` (366), `fx` (349), `guitars` (318), `history` (190), `whammy` (189), `rig-host/export` (181), `rig_host` (106) | the command line, the router, GuitarMood. `tone3000`, `rig` and `fx` import each other |
| Pedal | `fcb_router` (819): its own process, ALSA MIDI in and out | `qtractor_rig`, `rig`, `export`; started by GuitarMood |
| Learning | `practice` (2320), `live_judge` (821), `plan` (574), `progress` (462), `practice_coach` (391), `weak_spots` (300), `pass_marks` (175), `live_levels` (159), `rig_ears` (132), `metronome` (123) | GuitarMood; the router talks to `practice` |
| Songs | `tabs` (1614), `studio` (752), `notes` (650), `pipeline` (627), `coach` (530), `studio_analysis` (382), `coach_worker` (58) | GuitarMood, `practice`, `render` |
| Filming | `render` (1641), `qc` (1175), `filming` (938), `youtube` (591), `angles` (330), `cues` (209) | GuitarMood, `practice` |
| Sound benches | `rigsim` (723), `guitar_match` (615), `rigsim_validate` (146), `quiet` (61) | the command line; GuitarMood's calibration uses `guitar_match` |
| Retired | `biasfx2` (403) | nobody |

GuitarMood's Python: `app` (1397) starts everything. Twenty-one modules import PySide6; most are the `*_bridge` files that
give QML its data. The rest is plain logic: `state` (689), `minigames` (677), `gig` (636), `engine` (606), `vibe` (484),
`doctor` (475), `drops` (407), `onboarding` (380), `board` (306), `highway` (300), `gear` (293), `tuner` (282),
`turns` (261), `silence` (242), `calibrate` (206), `covers` (203), `session` (178), `suggest` (174), `retune` (154),
`install` (80), `theme` (75), and the layout audit (1,752).

### rigd, by job

| Job | Files |
|---|---|
| Pure audio math | `detect` (559), `shift` (529), `fx` (435), `fx/delay` (396), `fx/params` (347), `fx/convolver` (323), `pitch` (307), `fx/dsp` (292), `fx/reverb` (256), `fx/modulation` (252) |
| Hosting and the outside world | `main` (1033), `clap` (623), `lv2` (478), `rig` (448), `ears` (426), `metronome` (236), `midi` (207), `recorder` (187) |
| Tests and benches | `fx/tests` (458), `fx/bench` (179) |

## Every dependency, and what replaces it

| Today | In Blood |
|---|---|
| `numpy` | Our own loops, with `audio` for FFT and resampling. Results can differ in the last digits, so golden data for these has a tolerance |
| `librosa`, `soundfile` | No equivalent. Port only what we call: beat tracking, onset strength, CQT and chroma, MFCC, RMS, peak picking, clustering. `ffmpeg` decodes |
| `PyGuitarPro` (.gp3 to .gp5) | No equivalent. Write our own reader. `.gp`, `.gpx` and MusicXML already have ours, over `zip` and `xml` |
| `basic-pitch` | The model stays. ONNX Runtime has a C interface, so Blood can run the same model file. ONNX Runtime isn't Python, and it's another download to approve |
| `demucs` (PyTorch) | **Stays for now.** It's a separate program that `studio.py` starts, and it is Python. Replacing it needs a converted model that matches it by ear and by number, and we haven't found one we trust |
| `pedalboard` (rigsim) | rigd itself, rendering a file through the same CLAP plugin |
| `alsa-midi`, `python-rtmidi`, Rust `alsa` | `libasound` through C |
| `google-api-python-client`, `google-auth-oauthlib` | Plain HTTPS requests sent by `curl`, because they carry the owner's sign-in |
| `segno` (QR code) | Our own, small |
| `PySide6` | Step 9 |
| `jack`, `livi`, `clap-sys` | `libjack`, `lilv` and CLAP's own C headers |
| `realfft`, `fft-convolver`, `rtrb`, `hound` | `audio`'s FFT, convolver and WAV code, and a small lock-free ring of ours, each measured against the Rust one |
| `serde`, `libloading`, `signal-hook`, `anyhow`, `libc` | `std.json`, `dlopen` through C, `std.sys` and the language itself |
| `pytest` | `blood test`. Each module's tests move with it |
| `ffmpeg`, Piper, `pw-*`, `aseqsend`, `systemctl`, `claude` | No change: we start them as programs already |

## Where each file stands

As it stood at commit `137b513`. **Ported**: the modules are there. **Proven**: they were compared with the old code's own answers. **Partly**: the last column
names a part that has none. **Wired in**: the app or rigd could run them behind a switch.

| State | Files | Lines |
|---|---|---|
| not started | 8 | 2036 |
| partly ported | 17 | 9507 |
| partly proven | 39 | 23117 |
| partly wired in | 2 | 1328 |
| ported | 18 | 1734 |
| proven | 50 | 22541 |
| wired in | 6 | 1772 |
| QML, not started | 38 | 5096 |

| File | Lines | State | In `blood/` | Missing |
|---|---|---|---|---|
| `angles.py` | 330 | partly proven | filming/angles.blood | starting the recorders |
| `bootstrap.sh` | 109 | not started |  | stays a script |
| `cues.py` | 209 | partly proven | filming/cues.blood | running its ffmpeg commands |
| `coach.py` | 530 | proven | listen/coach.blood, listen/cqt.blood, listen/spectral.blood, listen/cli/main.blood |  |
| `coach_worker.py` | 58 | proven | listen/cli/main.blood |  |
| `fcb_router.py` | 827 | partly wired in | router/translator.blood, router/volume.blood, router/alsa/client.blood, router/app/main.blood | taking its layout from `guitarmood rig layout` and not rig.py |
| `blood_router.py` | 315 | not started |  | goes when GuitarMood is Blood |
| `filming.py` | 968 | partly proven | filming/session.blood, filming/preflight.blood | running ffmpeg, the cameras and the player |
| `fx.py` | 349 | proven | presets/fx.blood, router/fx.blood |  |
| `guitar_match.py` | 615 | partly proven | rigapp/match.blood, rigapp/spectrum.blood, presets/bench/match.blood, presets/bench/main.blood | reading WAV files and its command line |
| `guitars.py` | 318 | proven | pedal/guitar.blood, pedal/store.blood |  |
| `history.py` | 190 | proven | pedal/undo.blood, pedal/store.blood, window/history.blood |  |
| `knobs.py` | 366 | proven | presets/knobs.blood, presets/cli/knobs.blood |  |
| `lib/fcb1010.py` | 487 | partly proven | pedal/sysex.blood, pedal/config_text.blood | sending and receiving a dump |
| `live_judge.py` | 821 | partly proven | learning/live_judge.blood, learning/worker.blood | the Python onset detector, not needed: rigd's ears hear |
| `live_levels.py` | 159 | proven | live_levels/live_levels.blood |  |
| `metronome.py` | 123 | proven | listen/metronome.blood, listen/random.blood |  |
| `notes.py` | 650 | partly proven | tabs/hand.blood, tabs/notes.blood, listen/transcribe.blood | the note detector stays an outside program |
| `pass_marks.py` | 175 | proven | learning/pass_marks.blood |  |
| `pipeline.py` | 627 | partly proven | filming/pipeline.blood, filming/board.blood | running its jobs |
| `plan.py` | 574 | proven | learning/plan.blood, learning/plan_file.blood |  |
| `practice_coach.py` | 391 | partly proven | learning/practice_state.blood, learning/capture.blood, learning/grid.blood, listen/scorer.blood | recording a pass |
| `practice.py` | 2321 | proven | learning/practice.blood, learning/click.blood, learning/panel.blood, learning/player.blood, learning/mpv.blood |  |
| `progress.py` | 462 | proven | learning/progress.blood, learning/pass_log.blood |  |
| `qc.py` | 1175 | partly proven | filming/qc.blood, filming/measure.blood, filming/media.blood | reading the picture; running ffmpeg |
| `qtractor_rig.py` | 1328 | partly proven | pedal/session.blood, pedal/state.blood, pedal/tails.blood, pedal/chains.blood, pedal/updown.blood, app/session.blood, app/rig_commands.blood, app/helper.blood | `record` and `stop`, the audio links |
| `quiet.py` | 64 | proven | quiet/quiet.blood, quiet/cli/main.blood |  |
| `render.py` | 1646 | partly proven | filming/render.blood, filming/tab.blood, filming/measure.blood, filming/media.blood | running ffmpeg |
| `rig.py` | 729 | proven | pedal/board.blood, pedal/tables.blood, pedal/titles.blood, pedal/cli.blood, app/layout.blood, app/pedal_midi.blood |  |
| `rig_ears.py` | 132 | partly proven | learning/ears.blood | the socket |
| `rig_host.py` | 133 | proven | pedal/host.blood |  |
| `rig-host/export.py` | 174 | proven | pedal/export.blood, app/session.blood |  |
| `rigsim.py` | 723 | partly proven | presets/sim/main.blood, presets/sim/render.blood, presets/sim/choose.blood, presets/sim/riff.blood, presets/bench/loud.blood | a host that runs TONE3000 |
| `rigsim_validate.py` | 146 | not started |  | all of it, until there is a host that runs TONE3000 |
| `studio.py` | 752 | partly proven | filming/studio.blood, filming/files.blood, filming/songs.blood, listen/jobs.blood, listen/separate.blood, listen/studio/main.blood, listen/waveform.blood | Demucs stays an outside program |
| `studio_analysis.py` | 382 | proven | listen/song.blood, listen/beat.blood, listen/spectral.blood, listen/cqt.blood, listen/cli/main.blood |  |
| `tabs.py` | 1891 | proven | tabs/model.blood, tabs/align.blood, tabs/gp5.blood, tabs/gpif.blood, tabs/musicxml.blood, tabs/song.blood, tabs/cli/main.blood |  |
| `trash.py` | 75 | proven | filming/hands/hands.blood |  |
| `tone3000.py` | 2427 | proven | presets/build.blood, presets/sheet.blood, presets/t3kb.blood, presets/tails.blood, presets/tune.blood, presets/cli/main.blood, presets/cli/configure.blood |  |
| `weak_spots.py` | 300 | proven | learning/weak_spots.blood |  |
| `whammy.py` | 189 | wired in | router/whammy.blood, pedal/whammy.blood |  |
| `youtube.py` | 591 | partly proven | filming/youtube.blood | the requests themselves, and the sign-in |
| `guitarmood/src/guitarmood/app.py` | 1394 | partly proven | app/main.blood, app/work.blood, app/screen.blood, app/shot.blood, shell/nav.blood, shell/rig.blood, shell/listen.blood, shell/vibes.blood, runner/service.blood | opening the window; most screens; the rig's side of the shell |
| `guitarmood/src/guitarmood/board.py` | 307 | proven | applogic/state.blood, applogic/snapshot.blood, rigapp/board.blood, rigapp/peek.blood |  |
| `guitarmood/src/guitarmood/calibrate.py` | 206 | proven | rigapp/calibrate.blood, rigapp/match.blood, rigapp/record.blood |  |
| `guitarmood/src/guitarmood/cameras_bridge.py` | 193 | partly proven | filming/cameras.blood | its drawing, and doing what it asks |
| `guitarmood/src/guitarmood/covers.py` | 203 | partly proven | rigapp/covers.blood | the downloads |
| `guitarmood/src/guitarmood/doctor.py` | 504 | partly proven | applogic/doctor.blood | reading the system |
| `guitarmood/src/guitarmood/doctor_bridge.py` | 442 | partly proven | learning/doctor_screen.blood | a real laptop's faults |
| `guitarmood/src/guitarmood/drops.py` | 407 | partly proven | applogic/drops.blood | a real cut on USB: the journals only had stand-ins |
| `guitarmood/src/guitarmood/engine.py` | 606 | proven | rigapp/engine.blood, rigapp/work.blood, rigapp/listen.blood, runner/runner.blood |  |
| `guitarmood/src/guitarmood/fcb_setup.py` | 242 | partly proven | rigapp/setup.blood | the MIDI port |
| `guitarmood/src/guitarmood/filming_bridge.py` | 527 | partly proven | filming/filmdesk.blood | its drawing, and doing what it asks |
| `guitarmood/src/guitarmood/gear.py` | 293 | proven | applogic/gear.blood |  |
| `guitarmood/src/guitarmood/gig.py` | 637 | proven | applogic/gig.blood |  |
| `guitarmood/src/guitarmood/gig_bridge.py` | 907 | partly proven | applogic/gig_screen.blood | its drawing, and doing what it asks |
| `guitarmood/src/guitarmood/health.py` | 552 | proven | rigapp/health.blood |  |
| `guitarmood/src/guitarmood/highway.py` | 300 | proven | applogic/highway.blood |  |
| `guitarmood/src/guitarmood/highway_bridge.py` | 467 | proven | playing/road.blood, applogic/highway.blood, app/learn.blood |  |
| `guitarmood/src/guitarmood/history_bridge.py` | 141 | partly proven | window/history.blood, screens/pages/history.blood | undoing a tone.csv edit and an installed tone |
| `guitarmood/src/guitarmood/install.py` | 80 | proven | shell/install.blood, app/install.blood |  |
| `guitarmood/src/guitarmood/live_bridge.py` | 823 | partly proven | learning/live_screen.blood | its drawing, and doing what it asks |
| `guitarmood/src/guitarmood/metronome_bridge.py` | 404 | partly proven | learning/metronome.blood | its drawing, and doing what it asks |
| `guitarmood/src/guitarmood/minigames.py` | 677 | proven | applogic/arcade.blood |  |
| `guitarmood/src/guitarmood/minigames_bridge.py` | 824 | partly proven | applogic/games_screen.blood | its drawing, and doing what it asks |
| `guitarmood/src/guitarmood/notes_bridge.py` | 641 | not started |  | its drawing and state |
| `guitarmood/src/guitarmood/onboarding.py` | 380 | proven | applogic/onboarding.blood |  |
| `guitarmood/src/guitarmood/onboarding_bridge.py` | 95 | proven | window/onboarding.blood |  |
| `guitarmood/src/guitarmood/pipeline_bridge.py` | 148 | partly proven | filming/songboard.blood | its drawing, and doing what it asks |
| `guitarmood/src/guitarmood/progress_bridge.py` | 122 | partly proven | learning/progress_screen.blood | its drawing, and doing what it asks |
| `guitarmood/src/guitarmood/remote.py` | 700 | partly proven | remote/request.blood, remote/pairing.blood, remote/app/main.blood | the endpoints and the phone's copies of Takes, which use GuitarMood's objects |
| `guitarmood/src/guitarmood/retune.py` | 165 | proven | applogic/retune.blood |  |
| `guitarmood/src/guitarmood/session.py` | 178 | proven | applogic/session.blood |  |
| `guitarmood/src/guitarmood/session_bridge.py` | 250 | partly proven | learning/session_screen.blood | its drawing, and doing what it asks |
| `guitarmood/src/guitarmood/silence.py` | 242 | partly proven | rigapp/silence.blood | the two recorders on the running rig: only stand-ins so far |
| `guitarmood/src/guitarmood/state.py` | 689 | proven | applogic/state.blood, applogic/rig.blood, applogic/snapshot.blood, applogic/chain.blood, applogic/pedals.blood |  |
| `guitarmood/src/guitarmood/studio_bridge.py` | 509 | partly proven | filming/desk.blood | its drawing, and doing what it asks |
| `guitarmood/src/guitarmood/suggest.py` | 174 | proven | applogic/suggest.blood |  |
| `guitarmood/src/guitarmood/takes_bridge.py` | 590 | partly ported | filming/takes.blood | its drawing, and doing what it asks |
| `guitarmood/src/guitarmood/theme.py` | 75 | not started |  | all of it |
| `guitarmood/src/guitarmood/tone_bridge.py` | 741 | partly proven | applogic/tone_screen.blood, rigapp/tone.blood | its drawing, and the files and messages it asks for |
| `guitarmood/src/guitarmood/tuner.py` | 282 | proven | rigapp/tuner.blood |  |
| `guitarmood/src/guitarmood/turns.py` | 261 | proven | applogic/turns.blood |  |
| `guitarmood/src/guitarmood/vibe.py` | 484 | partly proven | rigapp/vibe.blood | running the agent |
| `rig-host/src/blood.rs` | 356 | not started |  | goes with the last of the Rust |
| `rig-host/src/clap.rs` | 645 | proven | host/plugin/clap.blood, host/plugin/callbacks.blood |  |
| `rig-host/src/detect.rs` | 559 | proven | dsp/detect.blood |  |
| `rig-host/src/ears.rs` | 427 | proven | host/ears.blood, rigd/ears.blood |  |
| `rig-host/src/lv2.rs` | 652 | proven | host/plugin/lv2.blood |  |
| `rig-host/src/main.rs` | 1118 | partly proven | rigd/main.blood, rigd/run.blood, rigd/player.blood, rigd/state.blood, audio/jack.blood, host/plugin/section.blood | `rigd shift` and the benches |
| `rig-host/src/metronome.rs` | 236 | proven | host/metronome.blood, rigd/metronome.blood |  |
| `rig-host/src/midi.rs` | 207 | proven | host/midi.blood, rigd/sequencer.blood |  |
| `rig-host/src/pitch.rs` | 307 | proven | dsp/pitch.blood |  |
| `rig-host/src/recorder.rs` | 187 | proven | host/recorder.blood, audio/recorder.blood |  |
| `rig-host/src/rig.rs` | 448 | proven | host/config.blood, host/controls.blood, host/tail.blood |  |
| `rig-host/src/shift.rs` | 529 | proven | dsp/shift.blood |  |
| `rig-host/src/watch.rs` | 195 | proven | rigd/watch.blood |  |
| `rig-host/src/fx.rs` | 501 | partly wired in | rigfx/rigfx.blood, rigfx/level.blood, rigfx/double.blood, rigfx/cut.blood | choosing each scene's settings |
| `rig-host/src/fx/bench.rs` | 250 | not started |  | a test tool |
| `rig-host/src/fx/convolver.rs` | 323 | wired in | rigfx/reverb.blood, rigfx/fft.blood |  |
| `rig-host/src/fx/delay.rs` | 400 | wired in | rigfx/delay.blood |  |
| `rig-host/src/fx/dsp.rs` | 321 | wired in | rigfx/dsp.blood |  |
| `rig-host/src/fx/library.rs` | 144 | not started |  | goes with the last of the Rust |
| `rig-host/src/fx/modulation.rs` | 274 | wired in | rigfx/modulation.blood |  |
| `rig-host/src/fx/params.rs` | 347 | partly proven | presets/fx.blood | reading a preset inside rigd |
| `rig-host/src/fx/reverb.rs` | 265 | wired in | rigfx/reverb.blood |  |
| `guitarmood/src/guitarmood/qml/Main.qml` | 1275 | partly ported | app/screen.blood, app/window.blood, shell/nav.blood | the pages that aren't drawn yet, and doing what most screens ask |
| `guitarmood/src/guitarmood/qml/ModeBar.qml` | 269 | partly ported | app/screen.blood | the bank and the rig's buttons |
| `guitarmood/src/guitarmood/qml/HighwayView.qml` | 1213 | partly ported | screens/highway/state.blood, screens/highway/today.blood, screens/highway/forge.blood | the live judge |
| `guitarmood/src/guitarmood/qml/NotesPanel.qml` | 1102 | partly ported | screens/songs/notes.blood, screens/songs/score.blood | its file picker, and doing what it asks |
| `guitarmood/src/guitarmood/qml/StudioView.qml` | 761 | partly ported | screens/songs/studio.blood, screens/play/ask.blood | its file picker, and doing what it asks |
| `guitarmood/src/guitarmood/qml/Pedalboard.qml` | 1007 | partly ported | screens/play/gear.blood | the pictures of the gear, and turning a knob for real |
| `guitarmood/src/guitarmood/qml/FootStrip.qml` | 355 | partly ported | screens/pages/board.blood | pressing a switch on the screen |
| `guitarmood/src/guitarmood/qml/GigView.qml` | 576 | partly ported | screens/play/gig.blood | playing the song |
| `guitarmood/src/guitarmood/qml/GigEnd.qml` | 241 | ported | screens/play/gig.blood |  |
| `guitarmood/src/guitarmood/qml/GigSongRow.qml` | 49 | ported | screens/play/gig.blood |  |
| `guitarmood/src/guitarmood/qml/GigButton.qml` | 53 | ported | screens/play/gig.blood |  |
| `guitarmood/src/guitarmood/qml/GigStars.qml` | 42 | ported | screens/play/gig.blood |  |
| `guitarmood/src/guitarmood/qml/MiniGamesView.qml` | 413 | partly ported | screens/play/games.blood | hearing the guitar |
| `guitarmood/src/guitarmood/qml/MiniGameCard.qml` | 103 | ported | screens/play/games.blood |  |
| `guitarmood/src/guitarmood/qml/FilmItPanel.qml` | 425 | partly ported | screens/film/filming.blood | the cameras and the recorder |
| `guitarmood/src/guitarmood/qml/TakesPanel.qml` | 297 | partly ported | screens/film/takes.blood | doing what it asks |
| `guitarmood/src/guitarmood/qml/ShortPreview.qml` | 351 | partly ported | screens/film/short.blood | playing it, and the upload |
| `guitarmood/src/guitarmood/qml/CamerasPanel.qml` | 180 | partly ported | screens/film/cameras.blood | finding cameras |
| `guitarmood/src/guitarmood/qml/PipelinePanel.qml` | 211 | partly ported | screens/film/songs.blood | doing what it asks |
| `guitarmood/src/guitarmood/qml/SetupView.qml` | 258 | ported | screens/pages/start.blood |  |
| `guitarmood/src/guitarmood/qml/GetStartedPanel.qml` | 59 | ported | screens/pages/start.blood |  |
| `guitarmood/src/guitarmood/qml/DoctorView.qml` | 244 | partly ported | screens/pages/doctor.blood | reading the facts, and running the fixes |
| `guitarmood/src/guitarmood/qml/DoctorSheet.qml` | 24 | ported | screens/pages/doctor.blood |  |
| `guitarmood/src/guitarmood/qml/ProgressPanel.qml` | 238 | partly ported | screens/pages/progress.blood | reading the owner's passes |
| `guitarmood/src/guitarmood/qml/ProgressChart.qml` | 174 | ported | screens/kit/controls.blood |  |
| `guitarmood/src/guitarmood/qml/HistoryPanel.qml` | 108 | ported | screens/pages/history.blood |  |
| `guitarmood/src/guitarmood/qml/UiButton.qml` | 127 | ported | screens/kit/controls.blood |  |
| `guitarmood/src/guitarmood/qml/UiModal.qml` | 194 | ported | screens/kit/controls.blood |  |
| `guitarmood/src/guitarmood/qml/UiScroll.qml` | 55 | ported | screens/kit/controls.blood |  |
| `guitarmood/src/guitarmood/qml/UiList.qml` | 38 | ported | screens/kit/controls.blood |  |
| `guitarmood/src/guitarmood/qml/UiGrid.qml` | 32 | ported | screens/kit/controls.blood |  |
| `guitarmood/src/guitarmood/qml/UiRow.qml` | 26 | ported | screens/kit/controls.blood |  |
| `guitarmood/src/guitarmood/qml/UiText.qml` | 29 | ported | screens/kit/controls.blood |  |
| `guitarmood/src/guitarmood/qml/Ui.qml` | 122 | ported | screens/drawing/theme.blood |  |

### The window
`blood/app/screen.blood` is the window's state: `shell.nav` says which screen is up, `on` returns `Work`, and the loop (`work.blood`) does it on
other threads and sends the answer back as a message. `Screen.skin` (plain or forge) is the only place that picks the look; every size and
color comes from `drawing.Theme`. Drawn so far: the highway and History. No window opens yet; this makes a picture from the same state and loop:
```
guitarmood shot OUT.png look=forge song=VIEW.json at=10.5 history=FOLDER keys="H Ctrl+Z"
```
~~History can't undo tone.csv's cells and installed tones.~~ It does both.

`blood/check-all` compares the effects, the shifter, the tuner and the onsets with Rust's on four seconds of sound, and the libjack client on
a private server. `blood/check-all --full rigfx` runs the long comparisons (every effect, preset and tuning): minutes, and never beside the rig.

### The window, opened

`guitarmood window` is the real window: `app/screen.blood` has every screen's state and `on`, `app/window.blood` the loop, with
`blood/runner` for the rig's life. It's for trying out only: the launcher still starts Python.

- **Real in it:** the shell's keys and places, the board from the layout and the presets, following the pedal through the Blood router,
  History with undo and redo, Setup's checklist, and the rig's start, join, close and stop.
- **Made up in it** (`made-up=1`; without it these pages say they aren't connected): Gig, the mini-games, Gear, Studio, Notes, Progress,
  Doctor, Film it, Takes, Songs and Cameras. Their own logic answers clicks. What they ask of the app (a song, a camera, an upload, a
  knob) does nothing, and a line on the screen says so.
- ~~**Not drawn, and says so:** Learn's home, the practice stage and its options, Vibe, Guitars, Search, Tuning, the setlist, today's plan, the phone page,
  Pedal setup and Dropouts.~~ All drawn and connected.
- `golden/app/window.py` drives it by keys and clicks on a headless sway of its own, with stand-ins for rigd and TONE3000.
- ~~**Start-up is the NVIDIA card waking up:** 2.5 s to a window.~~ `app/gpu.blood` leaves that driver out, unless `~/.config/guitarmood/gpu` says "any".

### Copies still to merge

Whammy and the pedal's addresses are the router's now, and `presets` owns TONE3000's file format. Left, because their parts are being changed:

- JSON as Python writes it: `pyjson` has it for the rig's side (presets, pedal, rigapp, app). `learning/json` and `filming/py` still have their own.
- Python's rounding and number formats: `applogic/num`, `learning/num`, `pedal/numbers`, `filming/py`, `presets/text`, `router`'s `round2`.
- History's store: `window/history` (the app's) and `pedal/store` (the command line's).
- FFTs: `rigfx/fft` (f32), `dsp/math`, `tabs/fft`.
- `pedal.cli layout REPO FACTS` is the stand-in; `guitarmood rig layout` makes the same from rigs/.

### Waiting: TONE3000 inside rigsim

- `rigsim_validate.py` stays unported for now: it compares real renders with the live bench, and Blood can't run TONE3000 offline yet.
- The small route is a command around the CLAP host that plays a state file. It waits until `rigd run` works in Blood. rigsim's port already calls such a program (`presets/sim/render.blood`).

## The order

Every step is its own PR, and the owner can play after each one. A step is done when old and new give the same output on
the same input, the callers use the new one, and the old file is deleted. Nothing heavy runs beside a live rig.

While GuitarMood is still Python, it calls ported modules in one shared library, `librig.so`, through one small Python file.
That file is the only new Python this plan adds, and it goes in step 9.

| Step | Moves | Old against new |
|---|---|---|
| **0. Compiler** | The pinned toolchain, `workspace.blood`, and an empty package with a test | **Done** (D125) |
| **1. `live_levels`** | The first module, and the bridge from Python to Blood | **The port is done:** 6,060 checks, 0 wrong. The bridge isn't started |
| **2. Realtime trial** | A small Blood audio client on `libjack`. Nothing ships | Same samples as rigd's cut filter. Zero allocations after warm-up, no dropouts in 10 minutes, and the callback's worst time beside Rust's. **If it fails, steps 3 and 6 wait** and the rest goes on. **Offline half:** failed its first limits (D125); against Rust, passes at 64 and 128 frames, 1024 not judged (D126) |
| **3. rigd's audio math** | `fx/dsp`, `pitch`, `detect`, `shift`, then the effects, one per PR, in one library that today's rigd loads at start | A made-up guitar signal through both: same onsets and pitches, samples within -120 dBFS, and no more CPU. **Started:** all effects are ported, bit-exact but for the reverb (-138.5 dBFS), and cost less CPU (D129, D130) |
| **4. Rig files** | `knobs`, `guitars`, `history`, `whammy`, then `fx`, `rig` and `tone3000` together, then `qtractor_rig` and `export` | Every generated file (presets, `RIGS.md`, `rig.qtr`, rigd's config, the pedal's SysEx), byte for byte, built in a scratch folder |
| **5. Pedal router** | `fcb_router`, as its own program | The 20,807 recorded lines in `experiments/lang_bench/data/router.trace`: same messages, and no slower. First check that the trace still matches today's layout |
| **6. The rest of rigd** | `midi`, `recorder`, `metronome`, `ears`, then `lv2`, `clap`, `rig` and `main`. **Rust is gone** | Both hosts render the same guitar file through every preset; then a long soak. The last Rust build stays selectable in `rig_host` until the owner has played a week without trouble |
| **7. Plain logic** | `pass_marks`, `highway`, `plan`, `weak_spots`, `drops`, `doctor`, `progress`, `gear`, `turns`, `state`, `live_judge`, `gig`, `minigames`, then `practice` and `engine` | Recorded inputs and answers for each, like step 1 |
| **8. Songs and filming** | `tabs`, `metronome`, `cues`, `angles`, `render`, `qc`, `filming`, `youtube`, `studio`, `coach`, `notes`, `rigsim` | Same notes, sections and scores. The same `ffmpeg` commands, compared as text |
| **9. The window** | Every screen in Blood's `ui`, in a window of its own, beside today's app until the owner switches. No C++ and no Qt | The offscreen screenshots and the layout audit, before and after |
| **10. The end** | Demucs, the leftover tests, `AGENTS.md` and the READMEs | No `.py` or `.rs` outside `experiments/` |

**How the live judge hears, once Python goes:** only through rigd's ears (`rig-host/src/ears.rs`). `live_judge.py serve`, the
detector GuitarMood falls back to when the host has no ears, isn't ported and goes with Python. So with Qtractor as the host,
LEARN's live mode and its note highway can't hear the guitar. Scoring after a pass doesn't use the ears. In Blood,
`learning.live_screen` takes the ears' lines as messages and says so when they're gone. With Qtractor as the host it says
"live scoring needs rigd" in the highway's place, and starts by itself once rigd hosts the rig.

`learning.coach` gives Practice's panel what `coach_status` gives (`golden/learning/check_coach.py`: 902 checks, 0 wrong; the stem mixer
isn't in it). `learning.practicing.play` takes every press while it plays: loop, click, trainer, drill, slower and
faster, song or Backing, hear first, the guide and the stem mixer. It starts the chain's next bar itself, and finds a Section's beat with
`listen grid` (D137, D139). ~~Not there: the metronome's sound and level, switching Sections while it plays, and the plan's steps.~~

The plan's words leave out the notebook's numbers ("(D71)"), which the Python shows; the golden files are cleaned the same way.

**Deliberate differences in `blood/learning`:**
- "can't read" messages for a Section's file say what to do (fix line 3, give read permission, mark it again in STUDIO)
  instead of the system's own words.
- A JSON file with `NaN` or `Infinity` in it is refused.
- When rigd's ears go away, live mode says why and tries again each second. The Python stays silent.
- With Qtractor as the host, live mode says "live scoring needs rigd".
- Correcting a tab note that's gone says so. The Python shows the note's id.
- "Done for today" waits while a file in the queue can't be read, and names it. The Python takes that job for finished.
- The listen check plays a bar whose note starts a hair early, and one after the stem's end. The Python shows an error.

Step 7 can run beside 3 to 6, because it touches other files. Step 9 keeps QML first because that removes Python without
redrawing 72 files, and because it leaves time for Blood's `ui` to grow. The C++ in between is small and temporary.

### For the owner to decide, later

- **`experiments/`** (213 Python files) is the record of how each number was measured. Suggestion: keep it as history and
  write new benches in Blood.
- **`biasfx2.py`** belongs to the retired Wine rig. Suggestion: delete it instead of porting it.

## Realtime trial

An offline half of step 2, with no audio client (D125). A C program calls Blood's callback from its own realtime thread,
once per block, at 48 kHz. The callback runs eight stereo copies of rigd's two-pole cut filter. The same filter in Rust
runs in the same program. The limits were written down first, in `experiments/d125/realtime/limits.txt`.

| Limit | Result | |
|---|---|---|
| No allocation after the first call | None in 140,625 blocks. The first call makes one | pass |
| Worst call within 10 % of the block's period, no block late | 64 frames: 21 to 36 %, 1 block late. 128: 6.5 to 16 %. 1024: 2.3 % | **fail** |
| 99.9th percentile within 1.5 times Rust's | 1.34 times at 64 frames, 0.85 at 128, 1.11 at 1024 | pass |
| Samples within -120 dBFS of Rust's | Bit for bit the same | pass |

**Verdict: fail.** Rust failed the same limit, though: 6 to 19 % at 64 frames, 9 to 11 % at 128, and 4 late blocks. So we
ran both in one thread for 9 minutes, picking one at random each block. At 64 frames, 9 of 67,423 Blood calls went over
10 % and 7 of 67,577 Rust calls did. The long calls seem to come from the laptop, not from Blood, but this second run
was planned after seeing the first, so it doesn't turn the fail into a pass.

**A second test, with its own limits** (D126, `experiments/d126/realtime/limits.txt`): at the priority PipeWire gives
audio threads, Blood may be slow or late no more often than Rust in the same thread. That fail stays a fail; this asks
another question.

| Block | Calls over 10 % of the period, Blood and Rust | 99.9th percentile | |
|---|---|---|---|
| 64 frames, 10 min | 6 of 225,381 and 4 of 224,619 | 74.2 and 69.8 µs | pass |
| 128 frames, 10 min | 0 of 112,896 and 0 of 112,104 | 120.5 and 115.2 µs | pass |
| 1024 frames | stopped at the owner's request | | not judged |

Most slow calls were kernel or interrupt work on an efficiency core idling at 0.4 GHz. The late blocks were late wake-ups
around short calls. Both hit Rust too. ~~Still to run: a real `libjack` client with TONE3000 beside it.~~ Run in D146.

## rigd's effects

[`blood/rigfx/`](../blood/rigfx/rigfx.blood) holds the level and mids, the double, the seven modulations, the delay and the reverb. rigd opens it
at start when `RIGD_FX_LIB` names it, and otherwise plays its own Rust effects, as it does today. Off by default.

```
cd blood && $BLOOD build rigfx --release --emit cdylib -o /tmp/librigfx.so
RIGD_FX_LIB=/tmp/librigfx.so rigd fx render CONFIG IN.wav OUT.wav
```

- An edit plays after 0.6 s, against 8.2 s for the same edit in Rust (D129).
- Same bits as main's rigd without the reverb, and within -138.5 dBFS with it. Less CPU for all effects together.
- Passes a paced realtime run at 1024 and 128 frames, with no heap calls after warm-up (D130).
- rigd calls it twice per block, never per sample or per effect: each call costs about 40 cycles (D128).
- After a trap, a missing library or a wrong version, rigd plays its Rust effects and logs it. So the Rust effects stay until we
  trust the library without them.
- Change `ABI` in both `rigfx.blood` and `rig-host/src/fx/library.rs` when an entry or the parameter order changes.
- Rebuilding is safe while rigd runs: the compiler writes a new file, and rigd keeps the one it opened.

**A trial on the live rig.** This needs the branch in the checkout that GuitarMood runs from. Close GuitarMood first, so the rig is
down. rigd's unit takes its environment from the user's systemd, so nothing in the app changes (read from the code, not tried).

On:
```
cd blood && ~/.local/opt/blood-0.0.23/blood build rigfx --release --emit cdylib -o ~/.local/lib/librigfx.so
systemctl --user set-environment RIGD_FX_LIB=$HOME/.local/lib/librigfx.so
```
Start GuitarMood as always. `journalctl --user -u rigd` says "effects: all from Blood", or why not.

If an effect hangs, rigd ends itself after 1 s and comes back with its Rust effects, about 6 s in all (D131). It then stays with
Rust, without `RIGD_DSP_LIB` too, until a library is built anew or `~/Music/fcb-rig/rigd/blood-libs-in-use` is deleted.

Off: close GuitarMood, `systemctl --user unset-environment RIGD_FX_LIB`, start it again. A reboot turns it off too.

## rigd's shifter, tuner and onsets

[`blood/dsp/`](../blood/dsp/dsp.blood) holds rigd's own downshift, the tuner and the onset detector. rigd opens it when `RIGD_DSP_LIB` names it. Off by default.

```
cd blood && $BLOOD build dsp --release --emit cdylib -o /tmp/libdsp.so
```

- Same samples, readings and onsets as Rust on made-up notes and on the owner's guitar, for less CPU. No heap calls on the audio path.
- On and off, the fallback to Rust and the restart after a hang work as for the effects, with `RIGD_DSP_LIB`. After a hang neither
  library plays (D132).
- `blood/dsp/parity/` holds the comparisons, and `hang.sh` tries a library that never returns. They refuse while the rig runs.

## rigd as one Blood program

[`blood/rigd/`](../blood/rigd/main.blood) will replace the Rust rigd, with the same commands. So far it has `rigd run CONFIG`
(D135), `rigd ears stdin SOCKET` and `rigd metronome OUT_L OUT_R` (D133). The other commands print the usage and end with 2.
It's off. `uv run qtractor_rig.py host blood` makes `up` and GuitarMood start it, `host rigd` goes back (rig-host/README.md). It hasn't
played on a sound card yet.

An audio thread can't be handed Blood values, because only flat records cross to C. There are two ways round it:

- **A flat record** in `calloc` memory, with ports, rings and buffers as addresses: `rigd/metronome.blood`.
- **libjack's process thread** as one Blood function that owns its vectors: `rigd/check/main.blood`. It plays silence while a task of
  its own makes them, so loading a plugin doesn't hold up the server. It has to leave its loop before `jack_deactivate`, which
  otherwise never returned. `rigd run` plays this way (`rigd/player.blood`):
  the main thread makes only TONE3000 itself, and hands it over as a flat `Voice`. No C shim was needed.

When a run of it hangs, crashes or can't start, the next start is the Rust rigd (`rig-host/blood-host.sh`, checked with both
programs by `rigd/check/fallback.sh`).

`rigd/check/` compares all three commands with the Rust rigd's.

## The first module: `live_levels`

`live_levels.py` decides which notes of a tab each difficulty level asks for. It suits the first step: 159 lines, only
the standard library, no files or clocks, four functions, tests already there, and three callers in GuitarMood.
A mistake would show in a practice level, never in the sound.

The golden data is in [`blood/golden/live_levels/`](../blood/golden/live_levels/):
- `cases.json`: 88 made-up tabs with their ranks, counts and notes per level, 7 guessed beat grids, and 275 level
  changes.
- [`FORMAT.md`](../blood/golden/live_levels/FORMAT.md): the format, and the rules a port could easily lose.
- `make.py`: wrote the file from today's `live_levels.py`. `--check` says whether the two still agree. It goes when
  `live_levels.py` goes.

To test the data, we put 19 single mistakes into a copy of `live_levels.py`. It catches 17. The other two remove
rounding margins of a billionth and a millionth of a second. In 5,000 random tabs built to hit those margins, neither
changed an answer, but a port should keep both as written.

The port is [`blood/live_levels/`](../blood/live_levels/live_levels.blood), with three tests of its own. To run it:

```sh
cd blood
BLOOD=~/.local/opt/blood-0.0.23/blood
export BLOOD_CACHE_MAX_GB=2
$BLOOD check && $BLOOD test
$BLOOD build live_levels.golden.main -o /tmp/golden && /tmp/golden golden/live_levels/cases.json
```

It gives all 6,060 golden answers, and all 420,973 answers for 5,000 more made-up riffs. With the same 19 mistakes put into
the Blood code one at a time, it fails on the same 17.

## Heavy work in one systemd slice (an idea, nothing built or tried)

Today each heavy job looks for the rig itself. `studio.pausable`, `qc.py` and the Blood runner see that it's live and send SIGSTOP to
their own process group, so a job stops a moment after the rig starts, or never if it forgot to look or a child left the group.

The other way round: every heavy job starts in one slice, and the rig freezes that slice.

- **Start:** renders, checks, Backings, benches, test suites and builds run as `systemd-run --user --slice=rig-heavy.slice ...`.
  `studio.py`'s worker already starts through `systemd-run`, so there it's one more option. A bench or a build needs a small wrapper.
- **Stop:** the rigd unit runs `systemctl --user freeze rig-heavy.slice` before it starts (`ExecStartPre`), and `thaw` after it ends
  (`ExecStopPost`, which also runs after a crash). The kernel then stops every process in the slice, with all its children, and
  nobody polls. Qtractor's unit gets the same two lines.
- **What could go:** the pausing in `pausable`, `qc.py` and `child.blood`. The look before starting stays, because it tells the owner why
  a job waits.

What it doesn't solve:
- Work started outside the slice, like `cargo` typed in a terminal, runs on. `quiet.py` still has to refuse it.
- Frozen work keeps its memory, its open files and its place on the graphics chip. Its timeouts run on, so one of 60 s can end a job right
  after a thaw. Jobs would have to count the time they ran.
- Cameras, the recorder, rigd, GuitarMood and the pedal's router must never be in the slice.
- If the thaw is missed, work stands still without a word. The app should say "paused while the rig plays" from the slice's
  `FreezerState`, and thaw it when no rig is live.

This laptop has what it needs (systemd 262, and `cgroup.freeze` in the user's slice). To try before building it: how long the freeze takes with
a render running, whether ffmpeg on the graphics chip survives an hour of it, what a job started into a frozen slice does, and
whether rigd's start waits for the freeze. For comparison, the look every 100 ms stops a job in 43 to 118 ms.

## Works on this laptop

Tried with small programs outside the repository, all on the first try: hello world, `blood test` (a failing test names the
line and both values), reading a file, decoding JSON into a struct, calling `cos` from the C math library, 1,000 calls into
Blood from a thread that C made, and a shared library loaded from C and from Python's `ctypes`. An index past the end returns
0 and sets a trap code, and the next call works.

One rough edge: a program that can't open its file says only `blood failure: std.sys.IoError`, without the file's name.

## Not confirmed

- How fast a whole effect, rather than one filter, builds.
- ~~A Blood callback inside JACK or PipeWire, beside TONE3000.~~ D135, D146.
- Variadic C calls, beyond the parser accepting them.
- That `ui` can draw the note highway smoothly on this laptop's Intel GPU.
- That `basic-pitch`'s model gives the same notes through ONNX Runtime's C interface.
- A Demucs replacement.
