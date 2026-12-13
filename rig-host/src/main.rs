//! rigd: the rig's audio host. Each TONE3000 instance is its own audio client, so PipeWire runs the
//! three on separate cores in the same cycle (experiments D82), where Qtractor runs them one after
//! another in one thread (D25). The session's LV2 plugins run in rigd too, in the session's order:
//!
//!   guitar → rigd-front (the Heavy track's gate, guitar match, whammy: once, for every instance)
//!          → rigd-heavy | rigd-clean | rigd-harmony, in parallel
//!              (the track's plugins after its last insert, TONE3000, its tails, the plugins after)
//!          → rigd-bus (the Rig bus: compressor, volume, limiter) → the outputs
//!
//!   rigd run CONFIG [-v] [--silent]
//!       the live rig. Every client listens to the FCB router. Ctrl+C or SIGTERM stops it.
//!       --silent: the bus isn't linked to the outputs (a bench with nobody playing).
//!   rigd render CONFIG INSTANCE DI.wav OUT.wav [MIDI...]
//!       offline, one instance: the DI (after 0.75 s of silence, as rigsim) through the front, the
//!       instance and the bus, 512 frames at a time. MIDI: messages sent first, each as hex bytes
//!       joined by ':' (C1:05 a Program Change on channel 2, B0:76:00 the whammy off).
//!
//! CONFIG comes from export.py (the rig's own states, tails and session, from qtractor_rig.py).

mod clap;
mod lv2;
mod rig;

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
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
        ["run", cfg] => run(&Config::load(Path::new(cfg))?, verbose, silent),
        ["render", cfg, inst, di, out, midi @ ..] => {
            let midi = midi.iter().map(|m| {
                m.split(':').map(|b| u8::from_str_radix(b, 16)).collect::<Result<Vec<u8>, _>>()
                    .with_context(|| format!("MIDI message {m:?}: hex bytes joined by ':'"))
            }).collect::<Result<Vec<_>>>()?;
            render(&Config::load(Path::new(cfg))?, inst, di, out, &midi, verbose)
        }
        _ => {
            eprintln!("usage: rigd run CONFIG [-v] [--silent] | rigd render CONFIG INSTANCE DI.wav OUT.wav [MIDI...]");
            std::process::exit(2)
        }
    }
}

/// A run of session plugins, in order, in place on a stereo pair.
struct Stage(Vec<Slot>);

impl Stage {
    fn new(host: &lv2::Host, cfgs: &[SlotCfg], verbose: bool) -> Result<Self> {
        let slots = cfgs.iter().map(|c| host.slot(c, RATE as f64)).collect::<Result<Vec<_>>>()?;
        if verbose {
            for s in &slots {
                println!("rigd:   {} ({})", s.label, if s.active { "on" } else { "off" });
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

    fn errors(&self) -> u64 {
        self.0.iter().map(|s| s.errors).sum()
    }
}

/// One instance on its audio thread: its input switch, its plugins, TONE3000, its tails.
struct Chain {
    cfg: InstanceCfg,
    ccs: Ccs,
    pre: Stage,
    proc: clap::Processor,
    tails: Vec<Tail>,
    post: Stage,
    controls: Controls,
    gate: Ramp,
    in_l: Vec<f32>,
    in_r: Vec<f32>,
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
            proc: plugin.processor(MAX_FRAMES),
            tails,
            post: Stage::new(host, &cfg.post, verbose)?,
            controls,
            gate: Ramp { value: open },
            in_l: vec![0.0; MAX_FRAMES],
            in_r: vec![0.0; MAX_FRAMES],
        })
    }

    fn midi(&mut self, time: u32, bytes: &[u8]) {
        let fx = self.controls.handle(bytes, &self.ccs, self.cfg.channel, self.cfg.tail_channel);
        if fx.forward {
            self.proc.midi(time, bytes);
        }
        if let Some((i, on)) = fx.tail {
            if let Some(t) = self.tails.get_mut(i) {
                t.set(on);
            }
        }
        self.pre.midi(bytes);
        self.post.midi(bytes);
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
struct FrontHandler {
    stage: Stage,
    input: jack::Port<jack::AudioIn>,
    out_l: jack::Port<jack::AudioOut>,
    out_r: jack::Port<jack::AudioOut>,
    midi: jack::Port<jack::MidiIn>,
    block: usize,
}

impl jack::ProcessHandler for FrontHandler {
    fn process(&mut self, _: &jack::Client, ps: &jack::ProcessScope) -> jack::Control {
        no_denormals();
        for ev in self.midi.iter(ps) {
            self.stage.midi(ev.bytes);
        }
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
    midi: jack::Port<jack::MidiIn>,
    quit: Arc<AtomicBool>,
    stopped: Arc<AtomicBool>,
    /// A longer cycle is processed in blocks of this size (no plugin allows more than its maximum).
    block: usize,
}

impl jack::ProcessHandler for InstanceHandler {
    fn process(&mut self, _: &jack::Client, ps: &jack::ProcessScope) -> jack::Control {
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
        for ev in self.midi.iter(ps) {
            self.chain.midi(ev.time.min(self.block as u32 - 1), ev.bytes); // events go with the first block
        }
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

struct BusHandler {
    stage: Stage,
    in_l: jack::Port<jack::AudioIn>,
    in_r: jack::Port<jack::AudioIn>,
    out_l: jack::Port<jack::AudioOut>,
    out_r: jack::Port<jack::AudioOut>,
    midi: jack::Port<jack::MidiIn>,
    block: usize,
}

impl jack::ProcessHandler for BusHandler {
    fn process(&mut self, _: &jack::Client, ps: &jack::ProcessScope) -> jack::Control {
        no_denormals();
        for ev in self.midi.iter(ps) {
            self.stage.midi(ev.bytes);
        }
        let l = self.out_l.as_mut_slice(ps);
        l.copy_from_slice(self.in_l.as_slice(ps));
        let r = self.out_r.as_mut_slice(ps);
        r.copy_from_slice(self.in_r.as_slice(ps));
        for (l, r) in l.chunks_mut(self.block).zip(r.chunks_mut(self.block)) {
            self.stage.process(l, r);
        }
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

fn link_midi(c: &jack::Client, cfg: &Config, to: &str) {
    let Some(src) = &cfg.midi_source else { return };
    let found: Vec<_> =
        c.ports(None, Some("midi"), jack::PortFlags::IS_OUTPUT).into_iter().filter(|p| p.contains(src.as_str())).collect();
    if found.is_empty() {
        eprintln!("rigd: no MIDI port matching {src:?} for {to} (is the FCB router running?)");
    }
    for p in found {
        link(c, &p, to);
    }
}

fn run(cfg: &Config, verbose: bool, silent: bool) -> Result<()> {
    let stop = Arc::new(AtomicBool::new(false));
    signal_hook::flag::register(signal_hook::consts::SIGINT, stop.clone())?;
    signal_hook::flag::register(signal_hook::consts::SIGTERM, stop.clone())?;
    let quit = Arc::new(AtomicBool::new(false)); // asks the audio threads to stop processing

    let front_client = client("rigd-front")?;
    let block = block_for(&front_client);
    let host = lv2::Host::new(block)?;

    let bus_client = client("rigd-bus")?;
    if verbose {
        println!("rigd: rigd-bus");
    }
    let handler = BusHandler {
        stage: Stage::new(&host, &cfg.bus, verbose)?,
        in_l: bus_client.register_port("in_l", jack::AudioIn::default())?,
        in_r: bus_client.register_port("in_r", jack::AudioIn::default())?,
        out_l: bus_client.register_port("out_l", jack::AudioOut::default())?,
        out_r: bus_client.register_port("out_r", jack::AudioOut::default())?,
        midi: bus_client.register_port("midi_in", jack::MidiIn::default())?,
        block,
    };
    let bus = bus_client.activate_async((), handler)?;
    if !silent {
        link(bus.as_client(), "rigd-bus:out_l", &cfg.out_ports[0]);
        link(bus.as_client(), "rigd-bus:out_r", &cfg.out_ports[1]);
    }
    link_midi(bus.as_client(), cfg, "rigd-bus:midi_in");

    if verbose {
        println!("rigd: rigd-front");
    }
    let handler = FrontHandler {
        stage: Stage::new(&host, &cfg.front, verbose)?,
        input: front_client.register_port("in", jack::AudioIn::default())?,
        out_l: front_client.register_port("out_l", jack::AudioOut::default())?,
        out_r: front_client.register_port("out_r", jack::AudioOut::default())?,
        midi: front_client.register_port("midi_in", jack::MidiIn::default())?,
        block,
    };
    let front = front_client.activate_async((), handler)?;
    link(front.as_client(), &cfg.guitar_port, "rigd-front:in");
    link_midi(front.as_client(), cfg, "rigd-front:midi_in");

    let mut plugins = vec![];
    let mut clients = vec![];
    let mut stopped_flags = vec![];
    for inst in &cfg.instances {
        let me = format!("rigd-{}", inst.name);
        let c = client(&me)?;
        let mut plugin = load_plugin(cfg, inst, verbose)?;
        plugin.activate(RATE as f64, block as u32)?;
        if verbose {
            println!("rigd: {me}");
        }
        let stopped = Arc::new(AtomicBool::new(false));
        let handler = InstanceHandler {
            chain: Chain::new(inst, &cfg.ccs, &plugin, &host, verbose)?,
            in_l: c.register_port("in_l", jack::AudioIn::default())?,
            in_r: c.register_port("in_r", jack::AudioIn::default())?,
            out_l: c.register_port("out_l", jack::AudioOut::default())?,
            out_r: c.register_port("out_r", jack::AudioOut::default())?,
            midi: c.register_port("midi_in", jack::MidiIn::default())?,
            quit: quit.clone(),
            stopped: stopped.clone(),
            block,
        };
        let active = c.activate_async((), handler)?;
        let c = active.as_client();
        link(c, "rigd-front:out_l", &format!("{me}:in_l"));
        link(c, "rigd-front:out_r", &format!("{me}:in_r"));
        link(c, &format!("{me}:out_l"), "rigd-bus:in_l");
        link(c, &format!("{me}:out_r"), "rigd-bus:in_r");
        link_midi(c, cfg, &format!("{me}:midi_in"));
        println!("rigd: {me} up ({} plugins before TONE3000, {} tails, {} after)", inst.pre.len(), inst.tails.len(), inst.post.len());
        plugins.push(plugin);
        clients.push(active);
        stopped_flags.push(stopped);
    }
    println!("rigd: front ({} plugins) → {} instances in parallel → bus ({} plugins); Ctrl+C stops",
             cfg.front.len(), plugins.len(), cfg.bus.len());
    while !stop.load(Ordering::Acquire) {
        for p in &plugins {
            p.idle();
        }
        host.run_workers();
        std::thread::sleep(Duration::from_millis(10));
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
    println!("rigd: stopped");
    Ok(())
}

// ---------------------------------------------------------------- offline

fn render(cfg: &Config, name: &str, di: &str, out: &str, midi: &[Vec<u8>], verbose: bool) -> Result<()> {
    let inst = cfg.instances.iter().find(|i| i.name == name).with_context(|| format!("no instance {name}"))?;
    let host = lv2::Host::new(RENDER_BLOCK)?;
    let mut plugin = load_plugin(cfg, inst, verbose)?;
    plugin.activate(RATE as f64, RENDER_BLOCK as u32)?; // the live rig's cycle, as `run` does
    let mut front = Stage::new(&host, &cfg.front, verbose)?;
    let mut chain = Chain::new(inst, &cfg.ccs, &plugin, &host, verbose)?;
    let mut bus = Stage::new(&host, &cfg.bus, verbose)?;
    let (chans, rate) = rig::read_wav(Path::new(di))?;
    anyhow::ensure!(rate == RATE, "{di}: {rate} Hz, the rig runs at 48 kHz");
    let mut input = vec![0.0f32; 36000]; // 0.75 s of silence first, as rigsim
    input.extend_from_slice(&chans[0]);
    let t0 = Instant::now();
    while t0.elapsed() < Duration::from_millis(1500) {
        plugin.idle(); // let the plugin finish loading its state
        std::thread::sleep(Duration::from_millis(10));
    }
    for m in midi {
        front.midi(m);
        chain.midi(0, m);
        bus.midi(m);
    }
    // The audio thread renders; this (main) thread services the plugins meanwhile, as live.
    let done = AtomicBool::new(false);
    let (l, r, errors) = std::thread::scope(|s| {
        let worker = s.spawn(|| {
            no_denormals();
            let (mut l, mut r) = (vec![0.0f32; input.len()], vec![0.0f32; input.len()]);
            let (mut fl, mut fr) = (vec![0.0f32; RENDER_BLOCK], vec![0.0f32; RENDER_BLOCK]);
            for (i, src) in input.chunks(RENDER_BLOCK).enumerate() {
                let (at, n) = (i * RENDER_BLOCK, src.len());
                let (fl, fr) = (&mut fl[..n], &mut fr[..n]);
                fl.copy_from_slice(src);
                fr.copy_from_slice(src);
                front.process(fl, fr);
                let (bl, br) = (&mut l[at..at + n], &mut r[at..at + n]);
                chain.process(fl, fr, bl, br, Some(true)); // offline it always hears the DI, whatever its role
                bus.process(bl, br);
            }
            chain.proc.stop();
            done.store(true, Ordering::Release);
            (l, r, chain.proc.errors + front.errors() + chain.pre.errors() + chain.post.errors() + bus.errors())
        });
        while !done.load(Ordering::Acquire) {
            plugin.idle();
            host.run_workers();
            std::thread::sleep(Duration::from_millis(1));
        }
        worker.join().expect("render thread")
    });
    let spec = hound::WavSpec { channels: 2, sample_rate: RATE, bits_per_sample: 32, sample_format: hound::SampleFormat::Float };
    let mut w = hound::WavWriter::create(PathBuf::from(out), spec)?;
    for (a, b) in l.iter().zip(&r) {
        w.write_sample(*a)?;
        w.write_sample(*b)?;
    }
    w.finalize()?;
    let peak = l.iter().chain(&r).fold(0.0f32, |m, s| m.max(s.abs()));
    println!("rendered {} ({:.2} s, peak {:.1} dBFS, {} process errors)", out, l.len() as f32 / RATE as f32,
             20.0 * peak.max(1e-9).log10(), errors);
    Ok(())
}
