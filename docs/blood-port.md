# Moving the rig to Blood

The owner wants the rig in [Blood](https://github.com/anomalyco/blood), with no Python and, soon after, no Rust,
because fast compiles matter to them. This file has the facts, the gaps, and the order of work.

**Status, 25 December 2026:** nothing is ported. The v0.0.23 compiler archive is downloaded and its checksum matches,
but it hasn't been unpacked or run: Claude Code's auto mode blocked that step. Everything about Blood below was read
in its repository (branch `dev` at `d20adcf9`) and its v0.0.23 release, not tried. The golden data for the first
module is ready.

**Waiting for the owner:** permission to unpack the archive into `~/.local/opt/blood-0.0.23` and run it from there.

## The compiler

It's public, MIT licensed and released almost daily, five times between 22 and 25 December. It calls itself early
pre-alpha, with no backward compatibility before 1.0
([README](https://github.com/anomalyco/blood/blob/dev/README.md)).

| | |
|---|---|
| File | `blood-0.0.23-linux-x86_64.tar.gz` |
| Source | <https://github.com/anomalyco/blood/releases/download/v0.0.23/blood-0.0.23-linux-x86_64.tar.gz> |
| Size | 134,322,005 bytes (128 MiB); the unpacked size isn't known yet |
| SHA-256 | `22bc7b4896607dfc0d69dab91db54416b94367b81646e77d12054f682866ec9a` |
| Checksum list | [`SHA256SUMS.txt`](https://github.com/anomalyco/blood/releases/download/v0.0.23/SHA256SUMS.txt), 631 bytes |
| Installer | [`tools/install/install.sh`](https://github.com/anomalyco/blood/blob/dev/tools/install/install.sh), 28,821 bytes |

We skip the installer and unpack the archive ourselves, so `PATH` and the shell files stay as they are. The installer is
a shell script that needs no root. It downloads the two release files over HTTPS and refuses the
archive if its SHA-256 or its file list looks wrong. It runs `blood --version` once, installs to
`~/.blood/toolchains/v0.0.23`, and links `~/.blood/bin/blood`. It prints the `PATH` line and leaves shell files alone.
The checksum list comes from the same release as the archive, so it catches a damaged download, not a hacked
release. We found no signature.

This laptop meets the [requirements](https://github.com/anomalyco/blood/blob/dev/README.md#get-started): glibc 2.44
(2.27 needed), Clang 23.1.5 (16 needed, 19 for windows), and a CPU with AVX2.

Two settings to start with:
- **Pin the version.** `toolchain: "0.0.23"` in `workspace.blood`. Each upgrade is its own commit that reruns all
  golden data.
- **Limit the cache.** Blood's cache may grow to 10 GiB
  ([source](https://github.com/anomalyco/blood/blob/dev/docs/compiler-workflow.md#the-cache)) and the laptop's `/home` had
  9.1 GB free. Set `BLOOD_CACHE_MAX_GB=2`.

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
| No allocation in the audio callback | No garbage collector. `heap_allocs()` counts allocations per thread, and `@budget(max_heap_allocs: 0)` traps on one ([perf](https://github.com/anomalyco/blood/blob/dev/docs/guide/perf.md)) | measurable, unproven |
| Floats and SIMD | `f32`, `f64`, `fma`, the usual math functions and `std.simd`; builds use AVX2 by default (perf). We found nothing that turns denormals off, which rigd does on every audio thread, so that takes a line of C | yes |
| Files, sockets, processes | `std.sys` has files, TCP, Unix sockets, `epoll`, signals and child processes ([list](https://github.com/anomalyco/blood/blob/dev/std/sys/README.md)) | yes |
| JSON, regex, zip, CSV | `std.json`, [`regex`](https://github.com/anomalyco/blood/blob/dev/pkg/regex/README.md), [`zip`](https://github.com/anomalyco/blood/blob/dev/pkg/zip/README.md), [`csv`](https://github.com/anomalyco/blood/blob/dev/pkg/csv/README.md) | yes |
| XML | [`xml`](https://github.com/anomalyco/blood/blob/dev/pkg/xml/README.md) scans tokens. We'd write the tree and the writer | partly |
| HTTPS | Exists, but its TLS is unaudited and marked not for production ([security](https://github.com/anomalyco/blood/blob/dev/.github/SECURITY.md)) | not for sign-ins: run `curl` |
| Tests | `blood test`: seeded and property tests, fake files and clocks, sanitizers ([testing](https://github.com/anomalyco/blood/blob/dev/docs/guide/testing.md)) | yes |
| Audio blocks | [`audio`](https://github.com/anomalyco/blood/blob/dev/pkg/audio/README.md): FFT, partitioned convolution, resampling, WAV, YIN, loudness | useful, unproven |
| Windows | [`ui`](https://github.com/anomalyco/blood/blob/dev/pkg/ui/README.md) draws native Wayland and X11 windows on the GPU, with layout, text, animation and PNG rendering without a display | yes, see below |
| Qt or C++ | No Qt binding in the repository. C++ has to sit behind a C interface | our own shim |

### Blockers and risks

1. **Realtime audio is unproven.** The pieces are documented, but nobody shows a JACK or CLAP host in Blood. A thread
   keeps memory the first time it calls in, and a trap (an index out of range, an integer overflow) returns a zero
   result and leaks what the call held. In a callback that's a dropout or silence, so step 2 measures this before any of
   rigd's audio moves.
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

Blood says that checking a one-line change to a function in its own 3.6 million lines takes about 0.2 s (README). That
is a check, not a build, and we haven't measured either. A release build still goes through LLVM.

Our numbers to beat, for rigd (7,971 lines of Rust, `cargo` 1.100.1) on the owner's laptop, at `nice 19`:

| Build | Quiet machine (load 4 to 8) | Busy machine (load 10 to 18) |
|---|---|---|
| `cargo check`, clean | 4.6 s | 21.8 s |
| `cargo check`, one line changed | 0.32 to 0.39 s | 0.49 to 0.68 s |
| `cargo build --release`, clean | 14.5 s | 38.1 s |
| `cargo build --release`, one line changed | 8.7, 8.8 and 17.2 s | 20.4, 24.4 and 37.0 s |

Crates were already downloaded. "Clean" is one run, "one line" is three: a new constant in `pitch.rs`. Other programs
were running both times, so these are upper bounds.

A Blood check has little left to win over `cargo check`. The one to beat is the release build after a small change.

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

## The order

Every step is its own PR, and the owner can play after each one. A step is done when old and new give the same output on
the same input, the callers use the new one, and the old file is deleted. Nothing heavy runs beside a live rig.

While GuitarMood is still Python, it calls ported modules in one shared library, `librig.so`, through one small Python file.
That file is the only new Python this plan adds, and it goes in step 9.

| Step | Moves | Old against new |
|---|---|---|
| **0. Compiler** | The pinned toolchain, `workspace.blood`, and an empty package with a test | It builds. Check, build and one-line rebuild times go in the notebook |
| **1. `live_levels`** | The first module, and the bridge from Python to Blood | `blood/golden/live_levels/cases.json`, exactly |
| **2. Realtime trial** | A small Blood audio client on `libjack`. Nothing ships | Same samples as rigd's cut filter. Zero allocations after warm-up, no dropouts in 10 minutes, and the callback's worst time beside Rust's. **If it fails, steps 3 and 6 wait** and the rest goes on |
| **3. rigd's audio math** | `fx/dsp`, `pitch`, `detect`, `shift`, then the effects, one per PR, linked into today's rigd as a static library | A made-up guitar signal through both: same onsets and pitches, samples within -120 dBFS, and no more CPU |
| **4. Rig files** | `knobs`, `guitars`, `history`, `whammy`, then `fx`, `rig` and `tone3000` together, then `qtractor_rig` and `export` | Every generated file (presets, `RIGS.md`, `rig.qtr`, rigd's config, the pedal's SysEx), byte for byte, built in a scratch folder |
| **5. Pedal router** | `fcb_router`, as its own program | The 20,807 recorded lines in `experiments/lang_bench/data/router.trace`: same messages, and no slower. First check that the trace still matches today's layout |
| **6. The rest of rigd** | `midi`, `recorder`, `metronome`, `ears`, then `lv2`, `clap`, `rig` and `main`. **Rust is gone** | Both hosts render the same guitar file through every preset; then a long soak. The last Rust build stays selectable in `rig_host` until the owner has played a week without trouble |
| **7. Plain logic** | `pass_marks`, `highway`, `plan`, `weak_spots`, `drops`, `doctor`, `progress`, `gear`, `turns`, `state`, `live_judge`, `gig`, `minigames`, then `practice` and `engine` | Recorded inputs and answers for each, like step 1 |
| **8. Songs and filming** | `tabs`, `metronome`, `cues`, `angles`, `render`, `qc`, `filming`, `youtube`, `studio`, `coach`, `notes`, `rigsim` | Same notes, sections and scores. The same `ffmpeg` commands, compared as text |
| **9. The window** | First the PySide6 bridges become Blood behind a thin C++ Qt program that shows the same QML. **GuitarMood's Python is gone.** Then, panel by panel, QML becomes Blood `ui` | The offscreen screenshots and the layout audit, before and after |
| **10. The end** | Demucs, the leftover tests, `AGENTS.md` and the READMEs | No `.py` or `.rs` outside `experiments/` |

Step 7 can run beside 3 to 6, because it touches other files. Step 9 keeps QML first because that removes Python without
redrawing 72 files, and because it leaves time for Blood's `ui` to grow. The C++ in between is small and temporary.

### For the owner to decide, later

- **`experiments/`** (213 Python files) is the record of how each number was measured. Suggestion: keep it as history and
  write new benches in Blood.
- **`biasfx2.py`** belongs to the retired Wine rig. Suggestion: delete it instead of porting it.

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

## Not confirmed

- Anything that takes running Blood: that our kind of code compiles, how fast, and how fast the result runs.
- How a Blood callback behaves on a realtime thread, including the memory a thread takes on its first call.
- Variadic C calls, beyond the parser accepting them.
- That `ui` can draw the note highway smoothly on this laptop's Intel GPU.
- That `basic-pitch`'s model gives the same notes through ONNX Runtime's C interface.
- A Demucs replacement.
