//! rigd: the rig's audio host. Each TONE3000 instance is its own audio client, so PipeWire runs the
//! three on separate cores in the same cycle (experiments D82), where Qtractor runs them one after
//! another in one thread (D25). A light bus client after them is the Rig bus: the volume pedal and
//! the -1 dBFS limiter.
//!
//!   rigd run CONFIG [-v] [--silent]
//!       the live rig: rigd-heavy, rigd-clean and rigd-harmony on the guitar input, all into rigd-bus,
//!       which plays to the outputs; every client listens to the FCB router. Ctrl+C or SIGTERM stops it.
//!       --silent: the bus isn't linked to the outputs (a bench with nobody playing: no gate yet).
//!   rigd render CONFIG INSTANCE DI.wav OUT.wav [PC]
//!       offline, one instance: the DI (after 0.75 s of silence, as rigsim) through TONE3000, its
//!       enabled tails and the bus, 512 frames at a time. PC: a Program Change sent first.
//!
//! CONFIG comes from export.py (the rig's own states and tails, from qtractor_rig.py).

mod clap;
mod rig;

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};

use anyhow::{bail, Context, Result};
use rig::{Ccs, Config, Controls, InstanceCfg, Limiter, Ramp, Tail};

const MAX_FRAMES: usize = 8192;
const RENDER_BLOCK: usize = 512; // the rig's quantum
const TAIL_BLOCK: usize = 512; // uniform partitions: the same work every cycle, no bursts (D25)
const RATE: u32 = 48000;
// The Rig bus's limiter: x42 dpl at -1 dBTP, 10 ms release in the session; rigsim's stand-in looks
// 1.5 ms ahead (rigsim.LIMIT_*), and so does this one.
const LIMIT_DB: f32 = -1.0;
const LIMIT_RELEASE_S: f32 = 0.01;
const LIMIT_LOOKAHEAD_S: f32 = 0.0015;

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let verbose = args.iter().any(|a| a == "-v");
    let silent = args.iter().any(|a| a == "--silent");
    let args: Vec<&str> = args.iter().map(String::as_str).filter(|a| *a != "-v" && *a != "--silent").collect();
    match args.as_slice() {
        ["run", cfg] => run(&Config::load(Path::new(cfg))?, verbose, silent),
        ["render", cfg, inst, di, out] => render(&Config::load(Path::new(cfg))?, inst, di, out, None, verbose),
        ["render", cfg, inst, di, out, pc] => {
            render(&Config::load(Path::new(cfg))?, inst, di, out, Some(pc.parse()?), verbose)
        }
        _ => {
            eprintln!("usage: rigd run CONFIG [-v] [--silent] | rigd render CONFIG INSTANCE DI.wav OUT.wav [PC]");
            std::process::exit(2)
        }
    }
}

/// One instance on its audio thread: input gate, TONE3000, its tails.
struct Chain {
    cfg: InstanceCfg,
    ccs: Ccs,
    proc: clap::Processor,
    tails: Vec<Tail>,
    controls: Controls,
    gate: Ramp,
    input: Vec<f32>,
}

impl Chain {
    fn new(cfg: &InstanceCfg, ccs: &Ccs, plugin: &clap::Plugin) -> Result<Self> {
        let tails = cfg.tails.iter().map(|t| Tail::load(t, TAIL_BLOCK, MAX_FRAMES)).collect::<Result<_>>()?;
        let controls = Controls::default();
        let open = controls.input_open(cfg.role) as u8 as f32;
        Ok(Chain {
            cfg: cfg.clone(),
            ccs: ccs.clone(),
            proc: plugin.processor(MAX_FRAMES),
            tails,
            controls,
            gate: Ramp { value: open },
            input: vec![0.0; MAX_FRAMES],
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
    }

    /// `open`: None = as the controls say (live); Some = forced (offline).
    fn process(&mut self, input: &[f32], l: &mut [f32], r: &mut [f32], open: Option<bool>) {
        let n = input.len();
        let buf = &mut self.input[..n];
        buf.copy_from_slice(input);
        let open = open.unwrap_or_else(|| self.controls.input_open(self.cfg.role));
        self.gate.apply(open as u8 as f32, buf);
        self.proc.process(buf, l, r);
        for t in &mut self.tails {
            t.process(l, r);
        }
    }
}

/// The Rig bus: what every instance plays into. The volume pedal, then the limiter.
struct Bus {
    ccs: Ccs,
    controls: Controls,
    volume: Ramp,
    limiter: Limiter,
}

impl Bus {
    fn new(ccs: &Ccs) -> Self {
        Bus {
            ccs: ccs.clone(),
            controls: Controls::default(),
            volume: Ramp { value: 1.0 },
            limiter: Limiter::new(LIMIT_DB, LIMIT_RELEASE_S, LIMIT_LOOKAHEAD_S, RATE as f32),
        }
    }

    fn midi(&mut self, bytes: &[u8]) {
        self.controls.handle(bytes, &self.ccs, 255, 255); // controls only: no instance, no tails
    }

    fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let v = self.controls.volume();
        let mut right = self.volume; // the same glide on both channels
        self.volume.apply(v, l);
        right.apply(v, r);
        self.limiter.process(l, r);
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

// ---------------------------------------------------------------- live

struct InstanceHandler {
    chain: Chain,
    input: jack::Port<jack::AudioIn>,
    out_l: jack::Port<jack::AudioOut>,
    out_r: jack::Port<jack::AudioOut>,
    midi: jack::Port<jack::MidiIn>,
    quit: Arc<AtomicBool>,
    stopped: Arc<AtomicBool>,
    /// The block TONE3000 was activated with: the client's buffer size. A longer cycle is processed
    /// in blocks of this size (CLAP allows no more than the activated maximum).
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
        let input = self.input.as_slice(ps);
        let l = self.out_l.as_mut_slice(ps);
        let r = self.out_r.as_mut_slice(ps);
        for ((i, l), r) in input.chunks(self.block).zip(l.chunks_mut(self.block)).zip(r.chunks_mut(self.block)) {
            self.chain.process(i, l, r, None);
        }
        jack::Control::Continue
    }
}

struct BusHandler {
    bus: Bus,
    in_l: jack::Port<jack::AudioIn>,
    in_r: jack::Port<jack::AudioIn>,
    out_l: jack::Port<jack::AudioOut>,
    out_r: jack::Port<jack::AudioOut>,
    midi: jack::Port<jack::MidiIn>,
}

impl jack::ProcessHandler for BusHandler {
    fn process(&mut self, _: &jack::Client, ps: &jack::ProcessScope) -> jack::Control {
        no_denormals();
        for ev in self.midi.iter(ps) {
            self.bus.midi(ev.bytes);
        }
        let l = self.out_l.as_mut_slice(ps);
        l.copy_from_slice(self.in_l.as_slice(ps));
        let r = self.out_r.as_mut_slice(ps);
        r.copy_from_slice(self.in_r.as_slice(ps));
        self.bus.process(l, r);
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

    let bus_client = client("rigd-bus")?;
    let handler = BusHandler {
        bus: Bus::new(&cfg.ccs),
        in_l: bus_client.register_port("in_l", jack::AudioIn::default())?,
        in_r: bus_client.register_port("in_r", jack::AudioIn::default())?,
        out_l: bus_client.register_port("out_l", jack::AudioOut::default())?,
        out_r: bus_client.register_port("out_r", jack::AudioOut::default())?,
        midi: bus_client.register_port("midi_in", jack::MidiIn::default())?,
    };
    let bus = bus_client.activate_async((), handler)?;
    if !silent {
        link(bus.as_client(), "rigd-bus:out_l", &cfg.out_ports[0]);
        link(bus.as_client(), "rigd-bus:out_r", &cfg.out_ports[1]);
    }
    link_midi(bus.as_client(), cfg, "rigd-bus:midi_in");

    let mut plugins = vec![];
    let mut clients = vec![];
    let mut stopped_flags = vec![];
    for inst in &cfg.instances {
        let me = format!("rigd-{}", inst.name);
        let c = client(&me)?;
        let mut plugin = load_plugin(cfg, inst, verbose)?;
        // Activate with the real cycle, not MAX_FRAMES: TONE3000 sizes its work by the maximum block,
        // and 8192 cost the clean instance about twice its B/Q (experiments D83).
        let block = (c.buffer_size() as usize).clamp(32, MAX_FRAMES);
        plugin.activate(RATE as f64, block as u32)?;
        let stopped = Arc::new(AtomicBool::new(false));
        let handler = InstanceHandler {
            chain: Chain::new(inst, &cfg.ccs, &plugin)?,
            input: c.register_port("in", jack::AudioIn::default())?,
            out_l: c.register_port("out_l", jack::AudioOut::default())?,
            out_r: c.register_port("out_r", jack::AudioOut::default())?,
            midi: c.register_port("midi_in", jack::MidiIn::default())?,
            quit: quit.clone(),
            stopped: stopped.clone(),
            block,
        };
        let active = c.activate_async((), handler)?;
        let c = active.as_client();
        link(c, &cfg.guitar_port, &format!("{me}:in"));
        link(c, &format!("{me}:out_l"), "rigd-bus:in_l");
        link(c, &format!("{me}:out_r"), "rigd-bus:in_r");
        link_midi(c, cfg, &format!("{me}:midi_in"));
        println!("rigd: {me} up ({} tails)", inst.tails.len());
        plugins.push(plugin);
        clients.push(active);
        stopped_flags.push(stopped);
    }
    println!("rigd: {} instances in parallel into rigd-bus; Ctrl+C stops", plugins.len());
    while !stop.load(Ordering::Acquire) {
        for p in &plugins {
            p.idle();
        }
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
    let _ = bus.deactivate();
    drop(plugins);
    println!("rigd: stopped");
    Ok(())
}

// ---------------------------------------------------------------- offline

fn render(cfg: &Config, name: &str, di: &str, out: &str, pc: Option<u8>, verbose: bool) -> Result<()> {
    let inst = cfg.instances.iter().find(|i| i.name == name).with_context(|| format!("no instance {name}"))?;
    let mut plugin = load_plugin(cfg, inst, verbose)?;
    plugin.activate(RATE as f64, RENDER_BLOCK as u32)?; // the live rig's cycle, as `run` does
    let mut chain = Chain::new(inst, &cfg.ccs, &plugin)?;
    let mut bus = Bus::new(&cfg.ccs);
    let (chans, rate) = rig::read_wav(Path::new(di))?;
    anyhow::ensure!(rate == RATE, "{di}: {rate} Hz, the rig runs at 48 kHz");
    let delay = bus.limiter.latency();
    let mut input = vec![0.0f32; 36000]; // 0.75 s of silence first, as rigsim
    input.extend_from_slice(&chans[0]);
    input.extend(std::iter::repeat(0.0).take(delay)); // the limiter's lookahead, to drain it
    let t0 = Instant::now();
    while t0.elapsed() < Duration::from_millis(1500) {
        plugin.idle(); // let the plugin finish loading its state
        std::thread::sleep(Duration::from_millis(10));
    }
    if let Some(pc) = pc {
        chain.midi(0, &[0xC0 | inst.channel, pc]);
    }
    // The audio thread renders; this (main) thread services the plugin meanwhile, as live.
    let done = AtomicBool::new(false);
    let (l, r, errors) = std::thread::scope(|s| {
        let worker = s.spawn(|| {
            no_denormals();
            let (mut l, mut r) = (vec![0.0f32; input.len()], vec![0.0f32; input.len()]);
            for (i, src) in input.chunks(RENDER_BLOCK).enumerate() {
                let at = i * RENDER_BLOCK;
                let (bl, br) = (&mut l[at..at + src.len()], &mut r[at..at + src.len()]);
                chain.process(src, bl, br, Some(true)); // offline it always hears the DI, whatever its role
                bus.process(bl, br);
            }
            chain.proc.stop();
            done.store(true, Ordering::Release);
            (l, r, chain.proc.errors)
        });
        while !done.load(Ordering::Acquire) {
            plugin.idle();
            std::thread::sleep(Duration::from_millis(1));
        }
        worker.join().expect("render thread")
    });
    let spec = hound::WavSpec { channels: 2, sample_rate: RATE, bits_per_sample: 32, sample_format: hound::SampleFormat::Float };
    let mut w = hound::WavWriter::create(PathBuf::from(out), spec)?;
    for (a, b) in l[delay..].iter().zip(&r[delay..]) {
        w.write_sample(*a)?;
        w.write_sample(*b)?;
    }
    w.finalize()?;
    let peak = l.iter().chain(&r).fold(0.0f32, |m, s| m.max(s.abs()));
    println!("rendered {} ({:.2} s, peak {:.1} dBFS, {} process errors)", out, (l.len() - delay) as f32 / RATE as f32,
             20.0 * peak.max(1e-9).log10(), errors);
    Ok(())
}
