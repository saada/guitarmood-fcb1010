//! rigd: the rig's audio host. Each TONE3000 instance is its own audio client, so PipeWire runs the
//! three on separate cores in the same cycle (experiments D82), where Qtractor runs them one after
//! another in one thread (D25). The session's LV2 plugins run in rigd too, in the session's order:
//!
//!   guitar → rigd-front (the Heavy track's gate, guitar match, whammy: once, for every instance)
//!          → rigd-heavy | rigd-clean | rigd-harmony, in parallel
//!              (the track's plugins after its last insert, TONE3000, its tails, the plugins after)
//!          → rigd-bus (the effects section, if the config has one (fx.rs), then the Rig bus:
//!              compressor, volume, limiter) → the outputs
//!
//!   rigd run CONFIG [-v] [--silent]
//!       the live rig. MIDI comes in on the ALSA sequencer port `rigd:FCB` (midi.rs), where the FCB
//!       router connects, as it did to Qtractor's FCB bus. MMC there records takes (recorder.rs).
//!       state.json beside CONFIG says what's on, for GuitarMood. Ctrl+C or SIGTERM stops it.
//!       --silent: the bus isn't linked to the outputs (a bench with nobody playing).
//!       ears.sock beside CONFIG: GuitarMood's live judge and tuner hear the guitar there (ears.rs, D112).
//!   rigd render CONFIG INSTANCE DI.wav OUT.wav [MIDI...]
//!       offline, one instance: the DI (after 0.75 s of silence, as rigsim) through the front, the
//!       instance and the bus, 512 frames at a time. MIDI: messages sent first, each as hex bytes
//!       joined by ':' (C1:05 a Program Change on channel 2, B0:76:00 the whammy off). 2.5@C1:05 sends
//!       it 2.5 s into the DI (the effects section and the plugins take it then; TONE3000's own preset
//!       loads run in real time, so offline they land late). delay.db=-12 sets an effects parameter.
//!   rigd fx render CONFIG IN.wav OUT.wav [--key DI.wav] [MIDI...]
//!       the effects section alone on an amp's sound that's already a WAV. MIDI as above.
//!   rigd fx params | check CONFIG | midi NAME=VALUE... | bench [CONFIG] | pace CONFIG FRAMES SECONDS OUT.csv
//!       the section's parameter table (JSON), a config's `fx` checked, the CC bytes that set a
//!       parameter (for aseqsend), and each block's cost per 512-frame cycle.
//!
//!   rigd shift DI.wav OUT.wav SEMITONES [BLOCK]
//!       offline, rigd's own downshift alone (shift.rs, D122), and its CPU per block.
//!
//!   rigd ears onsets DI.wav [SPEED] [BLOCK] | rigd ears tuner DI.wav
//!       offline, the ears' onset detector (JSON lines: i, midi, db, env, fed = the sample index fed
//!       when it came out) or the tuner's readings (hz, db) on a 48 kHz WAV: experiments/d112 holds
//!       them against live_judge.py and tuner.py.
//!   rigd ears stdin SOCKET
//!       the ears with the guitar from stdin (live_judge.frame_audio's frames), no audio server: tests.
//!
//! CONFIG comes from export.py (the rig's own states, tails and session, from qtractor_rig.py).

mod blood;
mod clap;
mod detect;
mod ears;
mod fx;
mod lv2;
mod metronome;
mod midi;
mod pitch;
mod recorder;
mod rig;
mod shift;
mod watch;

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicI32, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};

use anyhow::{bail, Context, Result};
use lv2::{Slot, SlotCfg};
use rig::{Ccs, Config, Controls, InstanceCfg, Ramp, Tail};

const MAX_FRAMES: usize = 8192;
const RENDER_BLOCK: usize = 512; // the rig's quantum
const TAIL_BLOCK: usize = 512; // uniform partitions: the same work every cycle, no bursts (D25)
const RATE: u32 = 48000;

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let verbose = args.iter().any(|a| a == "-v");
    let silent = args.iter().any(|a| a == "--silent");
    let args: Vec<&str> = args.iter().map(String::as_str).filter(|a| *a != "-v" && *a != "--silent").collect();
    match args.as_slice() {
        ["run", cfg] => run(Path::new(cfg), &Config::load(Path::new(cfg))?, verbose, silent),
        ["render", cfg, inst, di, out, midi @ ..] => {
            let midi = events(midi)?;
            render(&Config::load(Path::new(cfg))?, inst, di, out, &midi, verbose)
        }
        ["ears", "onsets", wav, rest @ ..] => {
            let x = mono_48k(wav)?;
            let speed = rest.first().map(|s| s.parse()).transpose()?.unwrap_or(1.0);
            let block = rest.get(1).map(|s| s.parse()).transpose()?.unwrap_or(RENDER_BLOCK);
            let t0 = cpu_s();
            let got = blood::onsets(&x, RATE as f64, speed, block);
            let cpu = cpu_s() - t0;
            for (o, fed) in got {
                let mut v = o.json();
                v["fed"] = fed.into();
                println!("{v}");
            }
            eprintln!("{{\"cpu_s\": {cpu:.4}, \"audio_s\": {:.3}}}", x.len() as f64 / RATE as f64);
            Ok(())
        }
        ["shift", di, out, st, rest @ ..] => {
            let block = rest.first().map(|s| s.parse()).transpose()?.unwrap_or(RENDER_BLOCK);
            shift_wav(di, out, st.parse()?, block)
        }
        ["ears", "tuner", wav] => {
            let x = mono_48k(wav)?;
            let mut est = blood::Tuner::new(RATE as f64);
            let mut out = vec![];
            let t0 = cpu_s();
            for b in x.chunks(RENDER_BLOCK) {
                est.feed(b, &mut out);
            }
            let cpu = cpu_s() - t0;
            for (hz, db) in out {
                println!("{}", serde_json::json!({"hz": hz, "db": db}));
            }
            eprintln!("{{\"cpu_s\": {cpu:.4}, \"audio_s\": {:.3}}}", x.len() as f64 / RATE as f64);
            Ok(())
        }
        ["metronome", l, r] => metronome::run([l, r]),
        ["fx", "params"] => {
            println!("{}", serde_json::to_string_pretty(&fx::table())?);
            Ok(())
        }
        ["fx", "check", cfg] => {
            match fx::Fx::new(&Config::load(Path::new(cfg))?, RENDER_BLOCK)? {
                Some(_) => println!("rigd: the effects section is good"),
                None => println!("rigd: no fx in {cfg}: no effects section"),
            }
            Ok(())
        }
        ["fx", "midi", set @ ..] => {
            let channel = fx::table()["channel"].as_u64().unwrap_or(0) as u8;
            for a in set {
                let (id, v) = fx::assignment(a)?;
                let bytes: Vec<String> = fx::wire(id, v, channel).iter().flatten().map(|b| format!("{b:02X}")).collect();
                println!("{}", bytes.join(" "));
            }
            Ok(())
        }
        ["fx", "pace", cfg, frames, seconds, out] => fx::bench::pace(Path::new(cfg), frames.parse()?, seconds.parse()?, Path::new(out)),
        ["fx", "bench", rest @ ..] => fx::bench::run(rest.first().map(Path::new)),
        ["fx", "render", cfg, input, out, rest @ ..] => {
            let (key, midi) = match rest {
                ["--key", key, midi @ ..] => (Some(*key), midi),
                midi => (None, midi),
            };
            fx_render(&Config::load(Path::new(cfg))?, input, out, key, events(midi)?)
        }
        ["ears", "stdin", socket] => ears::from_stdin(Path::new(socket), RATE as f64),
        ["params", cfg, inst] => {
            let cfg = Config::load(Path::new(cfg))?;
            let inst = cfg.instances.iter().find(|i| i.name == *inst).with_context(|| format!("no instance {inst}"))?;
            let plugin = load_plugin(&cfg, inst, verbose)?;
            for (id, name, min, max, v) in plugin.params() {
                println!("{id}\t{name}\t{min}..{max}\t{v}");
            }
            Ok(())
        }
        _ => {
            eprintln!("usage: rigd run CONFIG [-v] [--silent] | rigd render CONFIG INSTANCE DI.wav OUT.wav [MIDI...] | rigd params CONFIG INSTANCE \
                       | rigd fx params|check|midi|bench|render ... | rigd ears onsets DI.wav [SPEED] [BLOCK] | rigd ears tuner DI.wav | rigd ears stdin SOCKET \
                       | rigd metronome OUT_L OUT_R");
            std::process::exit(2)
        }
    }
}

/// Something to send during a render, and when (samples into the DI; None = before it).
struct Event {
    at: Option<usize>,
    what: What,
}

enum What {
    Midi(Vec<u8>),
    Set(usize, f32),
}

/// `HEX:HEX...` or `NAME=VALUE`, each with an optional `SECONDS@` before it.
fn events(args: &[&str]) -> Result<Vec<Event>> {
    let mut out = args.iter().map(|m| {
        let (at, what) = match m.split_once('@') {
            Some((t, w)) => (Some((t.parse::<f64>().with_context(|| format!("{m:?}: the time"))? * RATE as f64) as usize), w),
            None => (None, *m),
        };
        let what = if what.contains('=') {
            let (id, v) = fx::assignment(what)?;
            What::Set(id, v)
        } else {
            What::Midi(what.split(':').map(|b| u8::from_str_radix(b, 16)).collect::<Result<Vec<u8>, _>>()
                .with_context(|| format!("MIDI message {m:?}: hex bytes joined by ':'"))?)
        };
        Ok(Event { at, what })
    }).collect::<Result<Vec<_>>>()?;
    out.sort_by_key(|e| e.at);
    Ok(out)
}

/// A mono 48 kHz WAV (the first channel), as the ears' offline modes read it.
fn mono_48k(path: &str) -> Result<Vec<f32>> {
    let (chans, rate) = rig::read_wav(Path::new(path))?;
    anyhow::ensure!(rate == RATE, "{path}: {rate} Hz, the ears run at 48 kHz");
    Ok(chans.into_iter().next().unwrap_or_default())
}

/// The downshift alone on a mono WAV: what `experiments/d122/bench.py` measures.
fn shift_wav(di: &str, out: &str, st: i32, block: usize) -> Result<()> {
    anyhow::ensure!((shift::LOWEST..=0).contains(&st), "{st}: rigd's own shifter plays {}..0 semitones", shift::LOWEST);
    anyhow::ensure!((1..=MAX_FRAMES).contains(&block), "block {block}: 1..{MAX_FRAMES} frames");
    let mut x = mono_48k(di)?;
    let (mut s, mut us) = (blood::Shift::new(), vec![]);
    s.set(st);
    no_denormals();
    for l in x.chunks_mut(block) {
        let mut r = l.to_vec();
        let t0 = Instant::now();
        s.process(l, &mut r);
        us.push(t0.elapsed().as_secs_f64() * 1e6);
    }
    us.sort_by(f64::total_cmp);
    let spec = hound::WavSpec { channels: 1, sample_rate: RATE, bits_per_sample: 32, sample_format: hound::SampleFormat::Float };
    let mut w = hound::WavWriter::create(out, spec)?;
    x.iter().try_for_each(|v| w.write_sample(*v))?;
    w.finalize()?;
    let at = |q: usize| us.get((us.len() * q / 100).min(us.len().saturating_sub(1))).copied().unwrap_or(0.0);
    println!("{:.1} {:.1} {:.1} us per block: median, p99, worst", at(50), at(99), at(100));
    Ok(())
}

fn cpu_s() -> f64 {
    let mut ts = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    unsafe { libc::clock_gettime(libc::CLOCK_PROCESS_CPUTIME_ID, &mut ts) };
    ts.tv_sec as f64 + ts.tv_nsec as f64 * 1e-9
}

/// A run of session plugins, in order, in place on a stereo pair.
struct Stage(Vec<Slot>);

impl Stage {
    fn new(host: &lv2::Host, cfgs: &[SlotCfg], verbose: bool) -> Result<Self> {
        let slots = cfgs.iter().map(|c| host.slot(c, RATE as f64)).collect::<Result<Vec<_>>>()?;
        if verbose {
            for s in &slots {
                println!("rigd:   {} ({})", s.label, if s.active { "on" } else { "off" });
                for b in s.bindings() {
                    println!("rigd:     {b}");
                }
            }
        }
        Ok(Stage(slots))
    }

    fn midi(&mut self, bytes: &[u8]) {
        self.0.iter_mut().for_each(|s| s.midi(bytes));
    }

    fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        self.0.iter_mut().for_each(|s| s.process(l, r));
    }

    /// Where the volume pedal is (EXP B), or None: a bus without one.
    fn volume(&self) -> Option<usize> {
        self.0.iter().position(|s| s.label == "Volume")
    }

    /// The bus's plugins up to the volume pedal, then the pedal itself. Its plugin still takes the
    /// MIDI, so the law is the session's own (dry amount × output gain), but its gain is applied
    /// here, in a straight line over the block: the plugin steps it once per block, which zips.
    fn process_to_volume(&mut self, ramp: &mut Option<Ramp>, l: &mut [f32], r: &mut [f32]) {
        let Some(at) = self.volume() else { return };
        self.0[..at].iter_mut().for_each(|s| s.process(l, r));
        let v = &self.0[at];
        let gain = if v.active { v.control(VOLUME_DRY).unwrap_or(1.0) * v.control(VOLUME_OUT).unwrap_or(1.0) } else { 1.0 };
        let ramp = ramp.get_or_insert(Ramp { value: gain });
        let mut right = *ramp;
        ramp.apply(gain, l);
        right.apply(gain, r);
    }

    fn process_after_volume(&mut self, l: &mut [f32], r: &mut [f32]) {
        let from = self.volume().map_or(0, |i| i + 1);
        self.0[from..].iter_mut().for_each(|s| s.process(l, r));
    }

    fn errors(&self) -> u64 {
        self.0.iter().map(|s| s.errors).sum()
    }
}

/// The volume stage's ports (qtractor_rig.VOLUME, the LSP slap delay used dry): both linear.
const VOLUME_DRY: usize = 15;
const VOLUME_OUT: usize = 21;

/// The effects section and the volume pedal's gain, when the config has a section.
struct Effects {
    fx: fx::Fx,
    volume: Option<Ramp>,
}

impl Effects {
    fn new(cfg: &Config) -> Result<Option<Self>> {
        Ok(fx::Fx::new(cfg, MAX_FRAMES)?.map(|fx| Effects { fx, volume: None }))
    }
}

/// The Rig bus's plugins. With an effects section, EXP B sits before its delay and reverb (the
/// owner's choice), so what rang before the pedal came back rings on: amps, double and modulation →
/// compressor, volume → delay, reverb → limiter. `key`: the clean guitar, for the ducking.
fn bus_process(fx: &mut Option<Effects>, stage: &mut Stage, l: &mut [f32], r: &mut [f32], key: &[f32]) {
    // What TONE3000 and the tails made, before it can ring in the echoes.
    lv2::mute_if_wild(l, r);
    if let Some(Effects { fx, volume }) = fx {
        fx.front(l, r);
        stage.process_to_volume(volume, l, r);
        fx.tails(l, r, key);
        stage.process_after_volume(l, r);
    } else {
        stage.process(l, r);
    }
    lv2::mute_if_wild(l, r); // the last thing before the speakers
}

/// One instance on its audio thread: its input switch, its plugins, TONE3000, its tails.
struct Chain {
    cfg: InstanceCfg,
    ccs: Ccs,
    pre: Stage,
    /// rigd's own downshift, right before TONE3000 where TONE3000's shifter is (config `downshift`).
    shift: Option<blood::Shift>,
    /// What TONE3000's own shifter must be at while rigd plays the downshifts, and whether to say so again.
    theirs: Arc<Theirs>,
    proc: clap::Processor,
    tails: Vec<Tail>,
    post: Stage,
    controls: Controls,
    gate: Ramp,
    in_l: Vec<f32>,
    in_r: Vec<f32>,
    /// The state file's view of the inserts (Selector, Tuner Mute, Harmony In), on one instance.
    inserts: Option<[Arc<AtomicBool>; 3]>,
    /// The state file's view of the pitch shifter (semitones, 0 = off), on one instance.
    pitch: Option<Arc<AtomicI32>>,
}

/// Where TONE3000's shifter belongs (D124). TUNING is the rig's, never a preset's: but a preset loading sets
/// TONE3000's shifter to what its file says (nothing said: 0). A stale -4 would turn it on under rigd's, and the two
/// add up. The main thread compares (`check`), and the audio thread sets it again.
#[derive(Default)]
struct Theirs {
    /// A tuning was given: without one the plugin's state has the say.
    owned: AtomicBool,
    want: AtomicI32,
    again: AtomicBool,
}

impl Theirs {
    /// Main thread: is TONE3000's shifter where rigd put it? `have` is None for a plugin without one.
    fn check(&self, have: Option<i32>) {
        if self.owned.load(Ordering::Acquire) && have.is_some_and(|st| st != self.want.load(Ordering::Acquire)) {
            self.again.store(true, Ordering::Release);
        }
    }
}

impl Chain {
    fn new(cfg: &InstanceCfg, ccs: &Ccs, plugin: &clap::Plugin, host: &lv2::Host, verbose: bool) -> Result<Self> {
        let tails = cfg.tails.iter().map(|t| Tail::load(t, TAIL_BLOCK, MAX_FRAMES)).collect::<Result<_>>()?;
        let controls = Controls::default();
        let open = controls.input_open(cfg.role) as u8 as f32;
        Ok(Chain {
            cfg: cfg.clone(),
            ccs: ccs.clone(),
            pre: Stage::new(host, &cfg.pre, verbose)?,
            shift: None,
            theirs: Arc::default(),
            proc: plugin.processor(MAX_FRAMES),
            tails,
            post: Stage::new(host, &cfg.post, verbose)?,
            controls,
            gate: Ramp { value: open },
            in_l: vec![0.0; MAX_FRAMES],
            in_r: vec![0.0; MAX_FRAMES],
            inserts: None,
            pitch: None,
        })
    }

    /// Take the downshifts over from TONE3000, starting at the shift its state came with.
    fn own_downshift(&mut self, st: i32) {
        self.shift = Some(blood::Shift::new());
        self.midi(0, &[midi::PITCH, (st + 64) as u8]);
    }

    fn midi(&mut self, time: u32, bytes: &[u8]) {
        if let [midi::PITCH, v] = bytes {
            let st = *v as i32 - 64;
            let mut theirs = st;
            if let Some(s) = &mut self.shift {
                let ours;
                (ours, theirs) = shift::split(st);
                s.set(ours);
            }
            self.theirs.want.store(theirs, Ordering::Release);
            self.theirs.owned.store(true, Ordering::Release);
            self.proc.pitch(theirs); // GuitarMood's retune: TONE3000's shifter, live, no restart
            if let Some(p) = &self.pitch {
                p.store(st, Ordering::Relaxed);
            }
            return;
        }
        let fx = self.controls.handle(bytes, &self.ccs, self.cfg.channel, self.cfg.tail_channel);
        if fx.forward {
            self.proc.midi(time, bytes);
        }
        if let Some((i, on)) = fx.tail {
            if let Some(t) = self.tails.get_mut(i) {
                t.set(on);
            }
        }
        if let Some((i, mix)) = fx.tail_mix {
            if let Some(t) = self.tails.get_mut(i) {
                t.set_mix(mix); // GuitarMood's MIX knob on a moved reverb (D90)
            }
        }
        self.pre.midi(bytes);
        self.post.midi(bytes);
        if let Some([sel, tuner, harmony]) = &self.inserts {
            sel.store(self.controls.selector, Ordering::Relaxed);
            tuner.store(self.controls.tuner, Ordering::Relaxed);
            harmony.store(self.controls.harmony, Ordering::Relaxed);
        }
    }

    /// `open`: None = as the controls say (live); Some = forced (offline).
    fn process(&mut self, in_l: &[f32], in_r: &[f32], l: &mut [f32], r: &mut [f32], open: Option<bool>) {
        let n = in_l.len();
        let (bl, br) = (&mut self.in_l[..n], &mut self.in_r[..n]);
        bl.copy_from_slice(in_l);
        br.copy_from_slice(in_r);
        let open = open.unwrap_or_else(|| self.controls.input_open(self.cfg.role)) as u8 as f32;
        let mut right = self.gate; // the same glide on both channels
        self.gate.apply(open, bl);
        right.apply(open, br);
        self.pre.process(bl, br);
        if let Some(s) = &mut self.shift {
            s.process(bl, br);
        }
        if self.theirs.again.swap(false, Ordering::AcqRel) {
            self.proc.pitch(self.theirs.want.load(Ordering::Acquire));
        }
        self.proc.process(bl, br, l, r);
        for t in &mut self.tails {
            t.process(l, r);
        }
        self.post.process(l, r);
    }
}

/// Flush denormals to zero on this thread (SSE FTZ + DAZ): a decaying reverb tail must not fall into
/// the slow subnormal range while nobody plays. Every audio callback sets it first.
#[inline]
fn no_denormals() {
    #[cfg(target_arch = "x86_64")]
    #[allow(deprecated)]
    unsafe {
        use std::arch::x86_64::{_mm_getcsr, _mm_setcsr};
        _mm_setcsr(_mm_getcsr() | 0x8040);
    }
}

fn load_plugin(cfg: &Config, inst: &InstanceCfg, verbose: bool) -> Result<clap::Plugin> {
    let mut plugin = clap::Plugin::load(Path::new(&cfg.plugin), &inst.name, verbose)?;
    let state = std::fs::read(&inst.state).with_context(|| format!("reading {}", inst.state))?;
    plugin.load_state(&state).with_context(|| format!("{}: loading its state", inst.name))?;
    Ok(plugin)
}

/// The block TONE3000 and the LV2 plugins are activated with: the client's buffer size, not
/// MAX_FRAMES, because TONE3000 sizes its work by the maximum (an 8192 maximum cost twice, D83).
/// RIGD_MAX_FRAMES overrides it for a bench (Qtractor uses max(1024, 2 × buffer): D84).
fn block_for(c: &jack::Client) -> usize {
    std::env::var("RIGD_MAX_FRAMES").ok().and_then(|v| v.parse().ok()).unwrap_or(c.buffer_size() as usize).clamp(32, MAX_FRAMES)
}

// ---------------------------------------------------------------- live

/// rigd-front: the guitar (mono, on both channels as on the Heavy track) through the shared plugins.
/// It runs first in each cycle (every instance hears it), so it marks the cycle's MIDI.
struct FrontHandler {
    stage: Stage,
    input: jack::Port<jack::AudioIn>,
    out_l: jack::Port<jack::AudioOut>,
    out_r: jack::Port<jack::AudioOut>,
    bus: Arc<midi::Broadcast>,
    midi: midi::Reader,
    block: usize,
    beat: watch::Beat,
    /// The guitar, for GuitarMood's judge and tuner (D112): written only while someone listens.
    ears: Option<ears::Tap>,
}

impl jack::ProcessHandler for FrontHandler {
    fn process(&mut self, _: &jack::Client, ps: &jack::ProcessScope) -> jack::Control {
        let _inside = self.beat.enter();
        no_denormals();
        if let Some(t) = &mut self.ears {
            t.write(self.input.as_slice(ps));
        }
        self.bus.mark();
        let stage = &mut self.stage;
        self.midi.each(false, |m| stage.midi(m));
        let l = self.out_l.as_mut_slice(ps);
        l.copy_from_slice(self.input.as_slice(ps));
        let r = self.out_r.as_mut_slice(ps);
        r.copy_from_slice(l);
        for (l, r) in l.chunks_mut(self.block).zip(r.chunks_mut(self.block)) {
            self.stage.process(l, r);
        }
        jack::Control::Continue
    }
}

struct InstanceHandler {
    chain: Chain,
    in_l: jack::Port<jack::AudioIn>,
    in_r: jack::Port<jack::AudioIn>,
    out_l: jack::Port<jack::AudioOut>,
    out_r: jack::Port<jack::AudioOut>,
    midi: midi::Reader,
    quit: Arc<AtomicBool>,
    stopped: Arc<AtomicBool>,
    /// A longer cycle is processed in blocks of this size (no plugin allows more than its maximum).
    block: usize,
    beat: watch::Beat,
}

impl jack::ProcessHandler for InstanceHandler {
    fn process(&mut self, _: &jack::Client, ps: &jack::ProcessScope) -> jack::Control {
        let _inside = self.beat.enter();
        no_denormals();
        if self.quit.load(Ordering::Acquire) {
            if !self.stopped.load(Ordering::Acquire) {
                self.chain.proc.stop();
                self.stopped.store(true, Ordering::Release);
            }
            self.out_l.as_mut_slice(ps).fill(0.0);
            self.out_r.as_mut_slice(ps).fill(0.0);
            return jack::Control::Continue;
        }
        let chain = &mut self.chain;
        self.midi.each(false, |m| chain.midi(0, m)); // the cycle's events go with its first block
        let (il, ir) = (self.in_l.as_slice(ps), self.in_r.as_slice(ps));
        let l = self.out_l.as_mut_slice(ps);
        let r = self.out_r.as_mut_slice(ps);
        let b = self.block;
        for (((il, ir), l), r) in il.chunks(b).zip(ir.chunks(b)).zip(l.chunks_mut(b)).zip(r.chunks_mut(b)) {
            self.chain.process(il, ir, l, r, None);
        }
        jack::Control::Continue
    }
}

/// rigd-bus: the Rig bus's plugins, then the recorder's tap (Rig Print, DI, Record Print).
struct BusHandler {
    fx: Option<Effects>,
    stage: Stage,
    in_l: jack::Port<jack::AudioIn>,
    in_r: jack::Port<jack::AudioIn>,
    di: jack::Port<jack::AudioIn>,
    print_l: jack::Port<jack::AudioIn>,
    print_r: jack::Port<jack::AudioIn>,
    out_l: jack::Port<jack::AudioOut>,
    out_r: jack::Port<jack::AudioOut>,
    midi: midi::Reader,
    tap: recorder::Tap,
    block: usize,
    beat: watch::Beat,
}

impl jack::ProcessHandler for BusHandler {
    fn process(&mut self, _: &jack::Client, ps: &jack::ProcessScope) -> jack::Control {
        let _inside = self.beat.enter();
        no_denormals();
        let (stage, fx) = (&mut self.stage, &mut self.fx);
        self.midi.each(false, |m| {
            stage.midi(m);
            if let Some(Effects { fx, .. }) = fx {
                fx.midi(m);
            }
        });
        let l = self.out_l.as_mut_slice(ps);
        l.copy_from_slice(self.in_l.as_slice(ps));
        let r = self.out_r.as_mut_slice(ps);
        r.copy_from_slice(self.in_r.as_slice(ps));
        let di = self.di.as_slice(ps).chunks(self.block);
        for ((l, r), di) in l.chunks_mut(self.block).zip(r.chunks_mut(self.block)).zip(di) {
            bus_process(&mut self.fx, &mut self.stage, l, r, di);
        }
        self.tap.write([l, r, self.di.as_slice(ps), self.print_l.as_slice(ps), self.print_r.as_slice(ps)]);
        jack::Control::Continue
    }
}

fn client(name: &str) -> Result<jack::Client> {
    let (c, _) = jack::Client::new(name, jack::ClientOptions::NO_START_SERVER).context("no audio server (PipeWire's JACK)")?;
    if c.sample_rate() != RATE {
        bail!("the graph runs at {} Hz; the rig's tails are 48 kHz", c.sample_rate());
    }
    Ok(c)
}

fn link(c: &jack::Client, a: &str, b: &str) {
    if let Err(e) = c.connect_ports_by_name(a, b) {
        eprintln!("rigd: can't link {a} -> {b}: {e}");
    }
}

/// The guitar into `dests` from the first candidate port that links (D97: the interface's raw
/// capture channel, else the split source a quantum behind it). Only one is ever linked: two
/// would sum the guitar with itself a quantum late. -> the port used.
fn link_guitar<'a>(c: &jack::Client, candidates: &[&'a str], dests: &[&str]) -> Option<&'a str> {
    for (i, port) in candidates.iter().enumerate() {
        if c.connect_ports_by_name(port, dests[0]).is_err() {
            eprintln!("rigd: guitar port {port} didn't link{}", if i + 1 < candidates.len() { ", trying the next" } else { "" });
            continue;
        }
        for d in &dests[1..] {
            link(c, port, d);
        }
        println!("rigd: guitar from {port}{}", if i == 0 { "" } else { " (fallback)" });
        return Some(port);
    }
    eprintln!("rigd: no guitar port linked ({})", candidates.join(", "));
    None
}

/// What GuitarMood reads when it joins a running rig: which session plugins are on, the inserts'
/// switches, and the recorder. Each a flag the audio threads keep up to date.
struct Status {
    path: PathBuf,
    plugins: Vec<(String, Arc<AtomicBool>)>,
    inserts: [Arc<AtomicBool>; 3], // Selector, Tuner Mute, Harmony In
    /// TONE3000's pitch shifter, in semitones (0 = off): what a retune confirms against.
    pitch: Arc<AtomicI32>,
    rec: Arc<recorder::Shared>,
    /// The ears' socket (D112), when they started.
    ears: Option<PathBuf>,
    /// The effects section's preset and values (fx.rs), when there is one.
    fx: Option<Arc<fx::Mirror>>,
    last: String,
}

impl Status {
    fn watch(&mut self, stage: &mut Stage) {
        for s in &mut stage.0 {
            let f = Arc::new(AtomicBool::new(s.active));
            s.mirror = Some(f.clone());
            self.plugins.push((s.label.clone(), f));
        }
    }

    /// Write the state file when something changed (atomically: a reader never sees half of it).
    fn write(&mut self) {
        let mut plugins = serde_json::Map::new();
        for (label, f) in &self.plugins {
            plugins.insert(label.clone(), f.load(Ordering::Relaxed).into());
        }
        for (label, f) in ["Selector", "Tuner Mute", "Harmony In"].iter().zip(&self.inserts) {
            plugins.insert(label.to_string(), f.load(Ordering::Relaxed).into());
        }
        let files: Vec<String> = self.rec.files.lock().unwrap().iter().map(|p| p.display().to_string()).collect();
        let v = serde_json::json!({
            "pid": std::process::id(),
            "plugins": plugins,
            "pitch": self.pitch.load(Ordering::Relaxed),
            "armed": self.rec.armed.load(Ordering::Relaxed),
            "recording": self.rec.writing.load(Ordering::Relaxed),
            "take": files,
            "lost": self.rec.lost.load(Ordering::Relaxed),
        });
        let mut v = v;
        if let Some(p) = &self.ears {
            v["ears"] = p.display().to_string().into();
        }
        if let Some(m) = &self.fx {
            v["fx"] = m.json();
        }
        let text = serde_json::to_string_pretty(&v).unwrap() + "\n";
        if text != self.last {
            let tmp = self.path.with_extension("json.tmp");
            if std::fs::write(&tmp, &text).and_then(|_| std::fs::rename(&tmp, &self.path)).is_ok() {
                self.last = text;
            }
        }
    }
}

fn run(cfg_path: &Path, cfg: &Config, verbose: bool, silent: bool) -> Result<()> {
    let trial = watch::Trial::begin(cfg_path);
    let stop = Arc::new(AtomicBool::new(false));
    signal_hook::flag::register(signal_hook::consts::SIGINT, stop.clone())?;
    signal_hook::flag::register(signal_hook::consts::SIGTERM, stop.clone())?;
    let quit = Arc::new(AtomicBool::new(false)); // asks the audio threads to stop processing

    let bus_midi = midi::Broadcast::new();
    let (mmc_tx, mmc_rx) = std::sync::mpsc::channel();
    midi::spawn(&cfg.seq_client, "FCB", bus_midi.clone(), mmc_tx.clone())?;
    let rec = Arc::new(recorder::Shared::default());
    let record_dir = cfg.record_dir.as_ref().map(PathBuf::from)
        .unwrap_or_else(|| cfg_path.parent().and_then(Path::parent).unwrap_or(Path::new(".")).to_path_buf());
    let tap = recorder::spawn(record_dir, RATE, mmc_rx, rec.clone())?;
    let inserts = [(); 3].map(|_| Arc::new(AtomicBool::new(false)));
    let mut status = Status {
        path: cfg_path.with_file_name("state.json"), plugins: vec![], inserts: inserts.clone(),
        pitch: Arc::new(AtomicI32::new(0)), rec: rec.clone(), ears: None, fx: None, last: String::new(),
    };
    let (ears_tap, ears) = match ears::spawn(&cfg_path.with_file_name("ears.sock"), RATE as f64) {
        Ok((tap, ears)) => (Some(tap), Some(ears)),
        Err(e) => {
            eprintln!("rigd: no ears for GuitarMood's judge and tuner ({e:#}): it hears the guitar itself");
            (None, None)
        }
    };
    status.ears = ears.as_ref().map(|e| e.socket.clone());

    let front_client = client("rigd-front")?;
    let block = block_for(&front_client);
    let host = lv2::Host::new(block)?;

    let bus_client = client("rigd-bus")?;
    let beats: Vec<(String, watch::Beat)> = ["rigd-front".into(), "rigd-bus".into()].into_iter()
        .chain(cfg.instances.iter().map(|i| format!("rigd-{}", i.name))).map(|n| (n, watch::Beat::default())).collect();
    watch::spawn(beats.clone())?;
    if verbose {
        println!("rigd: rigd-bus");
    }
    let mut stage = Stage::new(&host, &cfg.bus, verbose)?;
    status.watch(&mut stage);
    // A mistake in the config's `fx` costs the effects, never the rig.
    let fx = Effects::new(cfg).unwrap_or_else(|e| {
        eprintln!("rigd: no effects section: {e:#}");
        None
    });
    status.fx = fx.as_ref().map(|f| f.fx.mirror.clone());
    let handler = BusHandler {
        fx,
        stage,
        in_l: bus_client.register_port("in_l", jack::AudioIn::default())?,
        in_r: bus_client.register_port("in_r", jack::AudioIn::default())?,
        di: bus_client.register_port("di", jack::AudioIn::default())?,
        print_l: bus_client.register_port("print_l", jack::AudioIn::default())?,
        print_r: bus_client.register_port("print_r", jack::AudioIn::default())?,
        out_l: bus_client.register_port("out_l", jack::AudioOut::default())?,
        out_r: bus_client.register_port("out_r", jack::AudioOut::default())?,
        midi: bus_midi.reader(),
        tap,
        block,
        beat: beats[1].1.clone(),
    };
    let bus = bus_client.activate_async((), handler)?;
    if !silent {
        link(bus.as_client(), "rigd-bus:out_l", &cfg.out_ports[0]);
        link(bus.as_client(), "rigd-bus:out_r", &cfg.out_ports[1]);
    }

    if verbose {
        println!("rigd: rigd-front");
    }
    let mut stage = Stage::new(&host, &cfg.front, verbose)?;
    status.watch(&mut stage);
    let handler = FrontHandler {
        stage,
        input: front_client.register_port("in", jack::AudioIn::default())?,
        out_l: front_client.register_port("out_l", jack::AudioOut::default())?,
        out_r: front_client.register_port("out_r", jack::AudioOut::default())?,
        bus: bus_midi.clone(),
        midi: bus_midi.reader(),
        block,
        beat: beats[0].1.clone(),
        ears: ears_tap,
    };
    let front = front_client.activate_async((), handler)?;
    link_guitar(front.as_client(), &cfg.guitar_candidates(), &["rigd-front:in", "rigd-bus:di"]);

    let mut plugins = vec![];
    let mut theirs = vec![];
    let mut clients = vec![];
    let mut stopped_flags = vec![];
    for (k, inst) in cfg.instances.iter().enumerate() {
        let me = format!("rigd-{}", inst.name);
        let c = client(&me)?;
        let mut plugin = load_plugin(cfg, inst, verbose)?;
        plugin.activate(RATE as f64, block as u32)?;
        if verbose {
            println!("rigd: {me}");
        }
        let stopped = Arc::new(AtomicBool::new(false));
        let mut chain = Chain::new(inst, &cfg.ccs, &plugin, &host, verbose)?;
        status.watch(&mut chain.pre);
        status.watch(&mut chain.post);
        if k == 0 {
            chain.inserts = Some(inserts.clone()); // every instance follows the same switches
            status.pitch.store(plugin.pitch_st().unwrap_or(0), Ordering::Relaxed); // as its state starts it
            chain.pitch = Some(status.pitch.clone());
        }
        if cfg.downshift == rig::Downshift::Rigd {
            chain.own_downshift(plugin.pitch_st().unwrap_or(0));
        } else if let Some(st) = plugin.pitch_st() {
            chain.midi(0, &[midi::PITCH, (st + 64) as u8]);
        }
        let own = chain.theirs.clone();
        let handler = InstanceHandler {
            chain,
            in_l: c.register_port("in_l", jack::AudioIn::default())?,
            in_r: c.register_port("in_r", jack::AudioIn::default())?,
            out_l: c.register_port("out_l", jack::AudioOut::default())?,
            out_r: c.register_port("out_r", jack::AudioOut::default())?,
            midi: bus_midi.reader(),
            quit: quit.clone(),
            stopped: stopped.clone(),
            block,
            beat: beats[2 + k].1.clone(),
        };
        let active = c.activate_async(blood::Warm, handler)?;
        let c = active.as_client();
        link(c, "rigd-front:out_l", &format!("{me}:in_l"));
        link(c, "rigd-front:out_r", &format!("{me}:in_r"));
        link(c, &format!("{me}:out_l"), "rigd-bus:in_l");
        link(c, &format!("{me}:out_r"), "rigd-bus:in_r");
        println!("rigd: {me} up ({} plugins before TONE3000, {} tails, {} after)", inst.pre.len(), inst.tails.len(), inst.post.len());
        plugins.push(plugin);
        theirs.push(own);
        clients.push(active);
        stopped_flags.push(stopped);
    }
    status.write();
    println!("rigd: front ({} plugins) → {} instances in parallel → bus ({} plugins); MIDI on {}:FCB; Ctrl+C stops",
             cfg.front.len(), plugins.len(), cfg.bus.len(), cfg.seq_client);
    // A fixed 10 ms sleep. D97 tried waiting on the plugins' fds and timers instead (TONE3000 has no
    // fds and one 20 ms timer per instance, JUCE's message loop): a Program Change's preset load took
    // as long (median ~80 ms to "Loaded preset:", ~60 ms to its first log line), so the time is spent
    // inside TONE3000, not waiting for this loop.
    let mut tick = 0u32;
    while !stop.load(Ordering::Acquire) {
        for (p, theirs) in plugins.iter().zip(&theirs) {
            p.idle();
            theirs.check(p.pitch_now());
        }
        host.run_workers();
        blood::report();
        if status.fx.as_ref().is_some_and(|f| f.fell_back.swap(false, Ordering::Relaxed)) {
            println!("rigd: effects: the Blood library trapped; the Rust effects play until the next start");
        }
        tick += 1;
        if tick % 10 == 0 {
            status.write();
        }
        std::thread::sleep(Duration::from_millis(10));
    }
    if let Some(t) = trial {
        t.end();
    }
    if rec.writing.load(Ordering::Acquire) {
        let _ = mmc_tx.send(recorder::STOP); // close the take's files before the audio stops
        let t0 = Instant::now();
        while rec.writing.load(Ordering::Acquire) && t0.elapsed() < Duration::from_secs(3) {
            std::thread::sleep(Duration::from_millis(10));
        }
    }
    quit.store(true, Ordering::Release);
    let t0 = Instant::now();
    while stopped_flags.iter().any(|s| !s.load(Ordering::Acquire)) && t0.elapsed() < Duration::from_millis(500) {
        std::thread::sleep(Duration::from_millis(5));
    }
    for c in clients {
        let _ = c.deactivate();
    }
    let _ = front.deactivate();
    let _ = bus.deactivate();
    drop(plugins);
    drop(ears); // its socket goes with it
    let _ = std::fs::remove_file(&status.path);
    println!("rigd: stopped");
    Ok(())
}

// ---------------------------------------------------------------- offline

fn render(cfg: &Config, name: &str, di: &str, out: &str, midi: &[Event], verbose: bool) -> Result<()> {
    let inst = cfg.instances.iter().find(|i| i.name == name).with_context(|| format!("no instance {name}"))?;
    let host = lv2::Host::new(RENDER_BLOCK)?;
    let mut plugin = load_plugin(cfg, inst, verbose)?;
    plugin.activate(RATE as f64, RENDER_BLOCK as u32)?; // the live rig's cycle, as `run` does
    let mut front = Stage::new(&host, &cfg.front, verbose)?;
    let mut chain = Chain::new(inst, &cfg.ccs, &plugin, &host, verbose)?;
    if cfg.downshift == rig::Downshift::Rigd {
        chain.own_downshift(plugin.pitch_st().unwrap_or(0));
    } else if let Some(st) = plugin.pitch_st() {
        chain.midi(0, &[midi::PITCH, (st + 64) as u8]);
    }
    let mut bus = Stage::new(&host, &cfg.bus, verbose)?;
    let mut fx = Effects::new(cfg)?;
    let (chans, rate) = rig::read_wav(Path::new(di))?;
    anyhow::ensure!(rate == RATE, "{di}: {rate} Hz, the rig runs at 48 kHz");
    const LEAD_IN: usize = 36000;
    let mut input = vec![0.0f32; LEAD_IN]; // 0.75 s of silence first, as rigsim
    input.extend_from_slice(&chans[0]);
    let t0 = Instant::now();
    while t0.elapsed() < Duration::from_millis(1500) {
        plugin.idle(); // let the plugin finish loading its state
        std::thread::sleep(Duration::from_millis(10));
    }
    let send = |e: &Event, front: &mut Stage, chain: &mut Chain, bus: &mut Stage, fx: &mut Option<Effects>| match &e.what {
        What::Midi(m) => {
            front.midi(m);
            chain.midi(0, m);
            bus.midi(m);
            if let Some(Effects { fx, .. }) = fx {
                fx.midi(m);
            }
        }
        What::Set(id, v) => {
            if let Some(Effects { fx, .. }) = fx {
                fx.set(*id, *v);
            }
        }
    };
    let now = midi.iter().take_while(|e| e.at.is_none()).count();
    for e in &midi[..now] {
        send(e, &mut front, &mut chain, &mut bus, &mut fx);
    }
    // The audio thread renders; this (main) thread services the plugins meanwhile, as live.
    let done = AtomicBool::new(false);
    let theirs = chain.theirs.clone();
    let (l, r, errors) = std::thread::scope(|s| {
        let worker = s.spawn(|| {
            blood::warm_up();
            no_denormals();
            let (mut l, mut r) = (vec![0.0f32; input.len()], vec![0.0f32; input.len()]);
            let (mut fl, mut fr) = (vec![0.0f32; RENDER_BLOCK], vec![0.0f32; RENDER_BLOCK]);
            let mut later = midi[now..].iter().peekable();
            for (i, src) in input.chunks(RENDER_BLOCK).enumerate() {
                let (at, n) = (i * RENDER_BLOCK, src.len());
                while let Some(e) = later.next_if(|e| e.at.unwrap_or(0) + LEAD_IN < at + n) {
                    send(e, &mut front, &mut chain, &mut bus, &mut fx);
                }
                let (fl, fr) = (&mut fl[..n], &mut fr[..n]);
                fl.copy_from_slice(src);
                fr.copy_from_slice(src);
                front.process(fl, fr);
                let (bl, br) = (&mut l[at..at + n], &mut r[at..at + n]);
                chain.process(fl, fr, bl, br, Some(true)); // offline it always hears the DI, whatever its role
                bus_process(&mut fx, &mut bus, bl, br, src);
            }
            chain.proc.stop();
            done.store(true, Ordering::Release);
            (l, r, chain.proc.errors + front.errors() + chain.pre.errors() + chain.post.errors() + bus.errors())
        });
        while !done.load(Ordering::Acquire) {
            plugin.idle();
            theirs.check(plugin.pitch_now());
            host.run_workers();
            std::thread::sleep(Duration::from_millis(1));
        }
        worker.join().expect("render thread")
    });
    blood::report();
    let peak = write_wav(out, &l, &r)?;
    println!("rendered {} ({:.2} s, peak {:.1} dBFS, {} process errors)", out, l.len() as f32 / RATE as f32, peak, errors);
    Ok(())
}

/// A stereo float WAV. -> its peak in dBFS.
fn write_wav(path: &str, l: &[f32], r: &[f32]) -> Result<f32> {
    let spec = hound::WavSpec { channels: 2, sample_rate: RATE, bits_per_sample: 32, sample_format: hound::SampleFormat::Float };
    let mut w = hound::WavWriter::create(PathBuf::from(path), spec)?;
    for (a, b) in l.iter().zip(r) {
        w.write_sample(*a)?;
        w.write_sample(*b)?;
    }
    w.finalize()?;
    let peak = l.iter().chain(r).fold(0.0f32, |m, s| m.max(s.abs()));
    Ok(20.0 * peak.max(1e-9).log10())
}

/// The effects section alone, on an amp's sound from a WAV. No plugins, no limiter.
fn fx_render(cfg: &Config, input: &str, out: &str, key: Option<&str>, midi: Vec<Event>) -> Result<()> {
    let mut fx = fx::Fx::new(cfg, MAX_FRAMES)?.context("the config has no fx")?;
    let (chans, rate) = rig::read_wav(Path::new(input))?;
    anyhow::ensure!(rate == RATE, "{input}: {rate} Hz, the rig runs at 48 kHz");
    let (mut l, mut r) = (chans[0].clone(), chans[chans.len().min(2) - 1].clone());
    let key = key.map(mono_48k).transpose()?.unwrap_or_else(|| l.clone());
    no_denormals();
    let mut midi = midi.into_iter().peekable();
    for at in (0..l.len()).step_by(RENDER_BLOCK) {
        let to = (at + RENDER_BLOCK).min(l.len());
        while let Some(e) = midi.next_if(|e| e.at.unwrap_or(0) < to) {
            match e.what {
                What::Midi(m) => fx.midi(&m),
                What::Set(id, v) => fx.set(id, v),
            }
        }
        fx.front(&mut l[at..to], &mut r[at..to]);
        fx.tails(&mut l[at..to], &mut r[at..to], &key[at.min(key.len())..to.min(key.len())]);
    }
    let peak = write_wav(out, &l, &r)?;
    println!("rendered {out} ({:.2} s, peak {peak:.1} dBFS)", l.len() as f32 / RATE as f32);
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn a_preset_that_turns_tone3000s_shifter_on_is_put_back() {
        let t = Theirs::default();
        t.check(Some(-4));
        assert!(!t.again.load(Ordering::Acquire), "TONE3000 plays its own shifts: hands off");
        t.owned.store(true, Ordering::Release);
        t.check(Some(0));
        t.check(None);
        assert!(!t.again.load(Ordering::Acquire));
        t.check(Some(-4)); // a preset file carries the tuning: with rigd's own -4 that would sound -8
        assert!(t.again.swap(false, Ordering::AcqRel));
        t.want.store(3, Ordering::Release); // a shift up is TONE3000's: it must stay on
        t.check(Some(3));
        assert!(!t.again.load(Ordering::Acquire));
    }

    /// The session's volume stage (qtractor_rig.VOLUME), driven by EXP B's 14-bit CC 7.
    fn volume() -> Option<Stage> {
        let host = lv2::Host::new(RENDER_BLOCK).unwrap();
        let cfg: SlotCfg = serde_json::from_value(json!({
            "uri": "http://lsp-plug.in/plugins/lv2/slap_delay_stereo", "label": "Volume", "activated": true,
            "params": {"15": 10.0, "16": 0.0, "17": 0.0, "18": 1.0, "19": 100.0, "20": 0.0, "21": 0.1},
            "bindings": [{"port": 15, "kind": "cc14", "channel": 0, "cc": 7, "hook": true}],
        })).unwrap();
        let stage = Stage::new(&host, &[cfg], false).ok();
        if stage.is_none() {
            eprintln!("the LSP slap delay isn't installed: skipped");
        }
        stage
    }

    fn pedal(stage: &mut Stage, v: u16) {
        stage.midi(&[0xB0, 7, (v >> 7) as u8]);
        stage.midi(&[0xB0, 39, (v & 0x7F) as u8]);
    }

    fn rms_db(x: &[f32]) -> f32 {
        (x.iter().map(|v| v * v).sum::<f32>() / x.len() as f32).max(1e-24).log10() * 10.0
    }

    /// The bus over `x`, `at(stage, block)` before each block. -> the left side.
    fn bus(fx: Option<fx::Fx>, x: &[f32], at: impl Fn(&mut Stage, usize)) -> Option<Vec<f32>> {
        no_denormals();
        let (mut fx, mut stage) = (fx.map(|fx| Effects { fx, volume: None }), volume()?);
        let (mut l, mut r) = (x.to_vec(), x.to_vec());
        for (i, (l, r)) in l.chunks_mut(RENDER_BLOCK).zip(r.chunks_mut(RENDER_BLOCK)).enumerate() {
            at(&mut stage, i);
            bus_process(&mut fx, &mut stage, l, r, &[]);
        }
        Some(l)
    }

    #[test]
    fn heel_down_silences_the_guitar_and_the_tails_ring_on() {
        let section = || fx::tests::section(json!([{"pc": 0, "delay": {"time": 400, "feedback": 0.6, "db": -6}, "reverb": {"ir": "room0", "db": -10}}]), &[1.5]);
        let x = fx::bench::guitar(3 * RATE as usize);
        let heel = 100; // the block the pedal comes back in, while the playing goes on
        let after = (heel + 2) * RENDER_BLOCK;
        let back = |s: &mut Stage, i: usize| if i == heel { pedal(s, 0) };
        let Some(dry) = bus(None, &x, back) else { return };
        println!("no section, heel down: {:.1} dB", rms_db(&dry[after..]));
        assert!(dry[after..].iter().all(|v| v.abs() < 1e-6), "no section: the guitar is silent, as today");

        // With the section: what's left is the tail, the same tail as if the playing had stopped.
        let with = bus(Some(section()), &x, back).unwrap();
        let mut stopped = x.clone();
        stopped[heel * RENDER_BLOCK..].fill(0.0);
        for i in 0..RENDER_BLOCK {
            let at = heel * RENDER_BLOCK + i;
            stopped[at] = x[at] * (1.0 - (i + 1) as f32 / RENDER_BLOCK as f32); // as the pedal's own line
        }
        let want = bus(Some(section()), &stopped, |_, _| {}).unwrap();
        let half = RATE as usize / 2;
        let levels: Vec<f32> = (0..3).map(|k| rms_db(&with[after + k * half..after + (k + 1) * half])).collect();
        let diff: Vec<f32> = with[after..].iter().zip(&want[after..]).map(|(a, b)| a - b).collect();
        println!("tails after the heel, each 0.5 s: {levels:.1?} dB; against the playing stopped: {:.1} dB", rms_db(&diff) - rms_db(&want[after..]));
        assert!(levels[0] > -50.0 && levels[0] > levels[1] && levels[1] > levels[2]);
        assert!(rms_db(&diff) < rms_db(&want[after..]) - 80.0);
    }

    #[test]
    fn the_pedal_has_no_zipper() {
        let x: Vec<f32> = (0..RATE as usize * 2).map(|i| 0.5 * (i as f32 * 220.0 * std::f32::consts::TAU / RATE as f32 % std::f32::consts::TAU).sin()).collect();
        let corner = |y: &[f32]| y.windows(3).fold(0.0f32, |m, w| m.max((w[0] - 2.0 * w[1] + w[2]).abs())) / 0.5;
        for (name, step) in [("still", 0i32), ("a sweep in 0.3 s", 570), ("heel to toe at once", 16383)] {
            let Some(y) = bus(Some(fx::tests::section(json!([{"pc": 0}]), &[])), &x, |s, i| {
                let v = if step == 0 { 16383 } else { (16383 - step * (i as i32 - 60)).clamp(0, 16383) };
                pedal(s, v as u16);
            }) else { return };
            let c = 20.0 * corner(&y[20 * RENDER_BLOCK..]).log10();
            println!("{name}: the sharpest corner {c:.1} dB");
            assert!(c < -45.0, "{name}: it zips");
        }
    }

    #[test]
    fn the_pedal_keeps_the_sessions_law() {
        let x = vec![0.25; RENDER_BLOCK * 8];
        for v in [0u16, 1000, 5000, 8192, 12000, 16383] {
            let set = |s: &mut Stage, i: usize| if i == 0 { pedal(s, v) };
            let Some(plugin) = bus(None, &x, set) else { return };
            let ours = bus(Some(fx::tests::section(json!([{"pc": 0}]), &[])), &x, set).unwrap();
            let (a, b) = (plugin[x.len() - 1], ours[x.len() - 1]);
            println!("pedal {v}: the plugin {a:.6}, with the section {b:.6}");
            assert!((a - b).abs() < 1e-5);
        }
    }
}
