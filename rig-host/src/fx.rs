//! The effects section: everything with a tail, a tempo or a stereo image, once, after the amps
//! (docs/board-redesign.md, section 4). It runs in rigd-bus, around the volume pedal: pulled back,
//! EXP B silences the guitar and the tails ring on.
//!
//!   amps → level, low cut, mids → double → modulation → EXP B ─┬────────────── dry ─────────────┬→ limiter
//!                                                              ├→ delay ────────────────────────┤
//!                                                              └→ (+ some delay) → reverb send ─┘
//!
//! The guitar's own path is sample by sample: no added latency, and with a block off its samples
//! pass untouched, bit for bit. The section never stops when an amp changes its preset. It follows
//! the same Program Changes and Selector the amps do, and every change is absolute: a preset is a
//! whole scene (params.rs), and what rang before rings on with its own settings (delay.rs, reverb.rs).
//!
//! Without an `fx` object in the config there is no section at all. On the audio thread it never
//! allocates, locks or calls the system.

pub mod bench;
mod convolver;
mod delay;
mod dsp;
mod library;
mod modulation;
pub mod params;
mod reverb;

use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::Arc;

use anyhow::{ensure, Context, Result};
use serde::Deserialize;
use serde_json::{Map, Value};

use crate::rig::{read_wav, Ccs, Config, Role};
use dsp::*;
use params::*;

/// MIDI channel 12: nothing else in the rig listens there.
const CHANNEL: u8 = 11;
const PARTITION: usize = 512; // the rig's cycle: every cycle does the same work (D25)

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
struct FxCfg {
    /// The section's MIDI channel, 0-based.
    #[serde(default = "channel")]
    channel: u8,
    /// The impulse responses presets name in `reverb.ir`.
    #[serde(default)]
    irs: Vec<reverb::IrCfg>,
    presets: Vec<Map<String, Value>>,
    /// The Program Change the rig starts on (0-based), if it starts on one.
    #[serde(default)]
    start: Option<u8>,
}

fn channel() -> u8 {
    CHANNEL
}

/// What state.json says about the section, written by the audio thread, read by the main one.
pub struct Mirror {
    preset: AtomicU32,
    lead: AtomicBool,
    values: [AtomicU32; N],
    /// The Blood library trapped, and rigd plays its own effects since.
    pub fell_back: AtomicBool,
}

const NO_PRESET: u32 = u32::MAX;

pub struct Fx {
    channel: u8,
    ccs: Ccs,
    /// The heavy and the clean instance's MIDI channels.
    amps: [u8; 2],
    bank: Vec<[Scene; 2]>,
    /// Program number → its place in the bank.
    by_pc: [Option<u8>; 128],
    cc: [i8; 128],
    irs: usize,

    pcs: [Option<u8>; 2],
    selector: bool,
    tuner: bool,
    lead: bool,
    /// A preset, lead or rig change that the next block (or the next knob) takes.
    reload: bool,
    /// The low 7 bits for the next CC, when it said some.
    fine: Option<u8>,
    s: Scene,
    dirty: bool,
    pub mirror: Arc<Mirror>,
    /// The Blood effects, in the place of the ones below while they play.
    blood: Option<library::Library>,

    level: Lin,
    low_cut: Filter,
    /// Room for one block, left and right side by side.
    frames: Vec<[f32; 2]>,
    mid: Mid,
    double: modulation::Double,
    modulation: modulation::Mod,
    delay: delay::Delay,
    reverb: reverb::Reverb,
    from_delay: f32,
    /// 1, or 0 under the tuner: the returns are muted and emptied.
    ret: Lin,
    env: f32,
    wet: [Vec<f32>; 2],
    dly: [Vec<f32>; 2],
}

/// A bell for the lead's mids (TPT state-variable). At 0 dB it is the signal itself.
#[derive(Default)]
struct Mid {
    db: f32,
    hz: f32,
    q: f32,
    c: [Slide; 4],
    z: [[f32; 2]; 2],
}

impl Mid {
    /// Once per chunk of `n`. -> whether it does anything.
    fn tick(&mut self, s: &Scene, n: usize) -> bool {
        let (db, hz, q) = (s[MID_DB], s[MID_HZ], s[MID_Q]);
        let start = self.db == 0.0;
        if start {
            if db == 0.0 {
                return false;
            }
            (self.hz, self.q, self.z) = (hz, q, [[0.0; 2]; 2]);
        }
        self.c.iter_mut().for_each(|c| c.step = 0.0);
        self.z.iter_mut().for_each(settle);
        if (self.db, self.hz, self.q) != (db, hz, q) {
            let go = |v: f32, to: f32, tol: f32| if (to - v).abs() < tol { to } else { v + 0.04 * (to - v) };
            (self.db, self.hz, self.q) = (go(self.db, db, 0.01), go(self.hz, hz, 0.5), go(self.q, q, 0.002));
            let a = 10f32.powf(self.db / 40.0);
            let g = (std::f32::consts::PI * self.hz / SR).tan();
            let k = 1.0 / (self.q * a);
            let a1 = 1.0 / (1.0 + g * (g + k));
            for (c, to) in self.c.iter_mut().zip([a1, g * a1, g, k * (a * a - 1.0)]) {
                if start {
                    c.at = to as f64;
                }
                c.to(to as f64, n);
            }
            if start {
                self.c[3] = Slide::default();
                self.c[3].to((k * (a * a - 1.0)) as f64, n);
            }
        }
        self.db != 0.0
    }

    #[inline(always)]
    fn run(&mut self, mut x: [f32; 2]) -> [f32; 2] {
        let [a1, a2, g, m] = std::array::from_fn(|i| self.c[i].next() as f32);
        for (x, z) in x.iter_mut().zip(&mut self.z) {
            let v1 = a1 * z[0] + a2 * (*x - z[1]);
            let v2 = z[1] + g * v1;
            z[0] = 2.0 * v1 - z[0];
            z[1] = 2.0 * v2 - z[1];
            *x += m * v1;
        }
        x
    }
}

impl Fx {
    /// The section the config asks for; None without an `fx` object.
    pub fn new(cfg: &Config, max_frames: usize) -> Result<Option<Self>> {
        let Some(v) = &cfg.fx else { return Ok(None) };
        let fx: FxCfg = serde_json::from_value(v.clone()).context("fx")?;
        let mut irs = vec![];
        for i in &fx.irs {
            let what = || format!("fx.irs {}: {}", i.name, i.file);
            let (ch, rate) = read_wav(std::path::Path::new(&i.file)).with_context(what)?;
            irs.push(reverb::prepare(ch, rate, i.seconds).with_context(what)?);
        }
        Self::build(cfg, fx, irs, max_frames).map(Some)
    }

    fn build(cfg: &Config, fx: FxCfg, irs: Vec<Vec<Vec<f32>>>, max_frames: usize) -> Result<Self> {
        let names: Vec<String> = fx.irs.iter().map(|i| i.name.clone()).collect();
        let mut by_pc = [None; 128];
        let mut bank = vec![];
        for p in &fx.presets {
            let pc = p.get("pc").and_then(Value::as_u64).filter(|n| *n < 128).context("fx.presets: each has a \"pc\", 0..127")? as usize;
            ensure!(by_pc[pc].is_none(), "fx.presets: pc {pc} twice");
            by_pc[pc] = Some(bank.len() as u8);
            bank.push(scenes(p, &names).with_context(|| format!("fx preset {pc}"))?);
        }
        let ch = |role| cfg.instances.iter().find(|i| i.role == role).map(|i| i.channel);
        ensure!(fx.channel < 16 && !cfg.instances.iter().any(|i| i.channel == fx.channel || i.tail_channel == fx.channel)
                && fx.channel != cfg.ccs.control_channel, "fx.channel {} is taken", fx.channel);
        let mirror = Mirror { preset: AtomicU32::new(NO_PRESET), lead: AtomicBool::new(false), values: std::array::from_fn(|_| AtomicU32::new(0)), fell_back: AtomicBool::new(false) };
        let blood = std::env::var_os("RIGD_FX_LIB").filter(|p| !p.is_empty()).and_then(|p| Self::library(std::path::Path::new(&p), &irs, max_frames));
        Ok(Fx {
            channel: fx.channel, ccs: cfg.ccs.clone(), amps: [ch(Role::Heavy).unwrap_or(0), ch(Role::Clean).unwrap_or(1)],
            bank, by_pc, cc: cc_table(), irs: irs.len(),
            pcs: [fx.start; 2], selector: false, tuner: false, lead: false, reload: true, fine: None, s: defaults(), dirty: true,
            mirror: Arc::new(mirror), blood,
            level: Lin::new(1.0), low_cut: Filter::new(Cut::Low, true), frames: vec![[0.0; 2]; max_frames], mid: Mid::default(),
            double: modulation::Double::new(), modulation: modulation::Mod::new(), delay: delay::Delay::new(),
            reverb: reverb::Reverb::new(&irs, PARTITION, max_frames)?, from_delay: 0.0, ret: Lin::new(1.0), env: 0.0,
            wet: [vec![0.0; max_frames], vec![0.0; max_frames]], dly: [vec![0.0; max_frames], vec![0.0; max_frames]],
        })
    }

    /// Any trouble with it costs the library, never the effects.
    fn library(path: &std::path::Path, irs: &[Vec<Vec<f32>>], max_frames: usize) -> Option<library::Library> {
        match library::Library::load(path, irs, max_frames) {
            Ok(l) => {
                eprintln!("rigd: effects: all from Blood ({})", path.display());
                Some(l)
            }
            Err(e) => {
                eprintln!("rigd: effects: all in Rust: {e:#}");
                None
            }
        }
    }

    fn preset(&self) -> Option<u8> {
        self.pcs[self.selector as usize].filter(|pc| self.by_pc[*pc as usize].is_some())
    }

    /// One MIDI message. A Program Change, the Selector and the lead switch load a scene; a CC on
    /// the section's channel moves one parameter of what plays now.
    pub fn midi(&mut self, msg: &[u8]) {
        let (Some(&status), Some(&d1)) = (msg.first(), msg.get(1)) else { return };
        let (kind, ch) = (status & 0xF0, status & 0x0F);
        if status >= 0xF0 {
            return;
        }
        if kind == 0xC0 {
            for k in 0..2 {
                if ch == self.amps[k] {
                    self.pcs[k] = Some(d1 & 0x7F);
                    if k == self.selector as usize {
                        self.lead = false;
                        self.reload = true;
                    }
                }
            }
            return;
        }
        let (0xB0, Some(&v)) = (kind, msg.get(2)) else { return };
        if ch == self.ccs.control_channel {
            if d1 == self.ccs.select && self.selector != (v >= 64) {
                self.selector = v >= 64;
                self.lead = false;
                self.reload = true;
            } else if d1 == self.ccs.tuner_mute {
                self.tuner = v >= 64;
            }
        } else if ch == self.channel {
            match d1 {
                CC_FINE => self.fine = Some(v & 0x7F),
                CC_LEAD => {
                    self.take_scene();
                    if self.lead != (v >= 64) {
                        self.lead = v >= 64;
                        self.reload = true;
                    }
                }
                CC_STORE if v >= 64 => {
                    self.take_scene();
                    if let Some(i) = self.preset().and_then(|pc| self.by_pc[pc as usize]) {
                        self.bank[i as usize][self.lead as usize] = self.s;
                    }
                }
                _ if self.cc[d1 as usize & 0x7F] >= 0 => {
                    let id = self.cc[d1 as usize & 0x7F] as usize;
                    let (raw, scale) = match self.fine.take() {
                        Some(lo) => ((v as u16) << 7 | lo as u16, 16383),
                        None => (v as u16, 127),
                    };
                    let x = PARAMS[id].from_midi(raw, scale, self.irs);
                    self.set(id, x);
                }
                _ => {}
            }
        }
    }

    /// One parameter, now (a knob).
    pub fn set(&mut self, id: usize, v: f32) {
        self.take_scene();
        self.s[id] = v.clamp(PARAMS[id].min, PARAMS[id].max);
        self.apply(false);
    }

    fn take_scene(&mut self) {
        if self.reload {
            self.reload = false;
            self.s = match self.preset().and_then(|pc| self.by_pc[pc as usize]) {
                Some(i) => self.bank[i as usize][self.lead as usize],
                None => defaults(), // a preset without fx: its own sound, and what rang rings out
            };
            self.apply(true);
        }
    }

    fn apply(&mut self, fresh: bool) {
        self.level.set(gain(self.s[LEVEL_DB]));
        self.low_cut.set(self.s[LEVEL_LC]);
        self.delay.set(&self.s, fresh);
        self.reverb.set(&self.s);
        if let Some(b) = &mut self.blood {
            b.apply(&self.s, fresh);
        }
        self.dirty = true;
    }

    /// The guitar's own path, in place: level and mids, the double, the modulation.
    pub fn front(&mut self, l: &mut [f32], r: &mut [f32]) {
        self.take_scene();
        if self.dirty {
            self.dirty = false;
            self.mirror.preset.store(self.preset().map_or(NO_PRESET, |p| p as u32), Ordering::Relaxed);
            self.mirror.lead.store(self.lead, Ordering::Relaxed);
            for (a, v) in self.mirror.values.iter().zip(self.s) {
                a.store(v.to_bits(), Ordering::Relaxed);
            }
        }
        if self.blood.as_mut().is_some_and(|b| b.just_died()) {
            self.mirror.fell_back.store(true, Ordering::Relaxed);
        }
        let blood = self.blood.as_mut().is_some_and(|b| b.front(&self.s, l, r));
        if !blood {
            self.level(l, r);
            for (l, r) in l.chunks_mut(CTRL).zip(r.chunks_mut(CTRL)) {
                self.double.run(l, r, &self.s);
                self.modulation.run(l, r, &self.s);
            }
        }
    }

    fn level(&mut self, l: &mut [f32], r: &mut [f32]) {
        if !self.low_cut.idle() {
            let x = &mut self.frames[..l.len()];
            x.iter_mut().zip(l.iter().zip(r.iter())).for_each(|(x, (l, r))| *x = [*l, *r]);
            self.low_cut.block(x);
            x.iter().zip(l.iter_mut().zip(r.iter_mut())).for_each(|(x, (l, r))| (*l, *r) = (x[0], x[1]));
        }
        for (l, r) in l.chunks_mut(CTRL).zip(r.chunks_mut(CTRL)) {
            let mid = self.mid.tick(&self.s, l.len());
            if mid || !self.level.is(1.0) {
                for (l, r) in l.iter_mut().zip(r.iter_mut()) {
                    let g = self.level.next();
                    let mut x = [*l, *r];
                    if mid {
                        x = self.mid.run(x);
                    }
                    (*l, *r) = (x[0] * g, x[1] * g);
                }
            }
        }
    }

    /// The delay and the reverb, added to the signal. `key`: the clean guitar, for the ducking.
    pub fn tails(&mut self, l: &mut [f32], r: &mut [f32], key: &[f32]) {
        let n = l.len();
        self.ret.set_in(if self.tuner { 0.0 } else { 1.0 }, FADE / 2);
        if self.ret.is(0.0) {
            // The tuner: silence, and nothing left to come back when it closes.
            self.delay.kill();
            if let Some(b) = &mut self.blood {
                b.kill(false);
            }
            self.reverb.kill_one();
            return;
        }
        if !self.tuner && self.ret.v == 0.0 {
            while self.reverb.kill_one() {}
            if let Some(b) = &mut self.blood {
                b.kill(true);
            }
        }
        let [wl, wr] = &mut self.wet;
        if !self.blood.as_mut().is_some_and(|b| b.tails(&self.s, l, r, key, &mut wl[..n], &mut wr[..n])) {
            self.rust_tails(l, r, key);
        }
        let [wl, wr] = &mut self.wet;
        let open = self.ret.is(1.0);
        for i in 0..n {
            let g = if open { 1.0 } else { self.ret.next() };
            l[i] += g * wl[i];
            r[i] += g * wr[i];
        }
    }

    /// The delay and the reverb, without the guitar, into `wet`.
    fn rust_tails(&mut self, l: &[f32], r: &[f32], key: &[f32]) {
        let n = l.len();
        self.repeats(l, r, key);
        let [dl, dr] = &self.dly;
        let (dl, dr) = (&dl[..n], &dr[..n]);
        let [wl, wr] = &mut self.wet;
        let (wl, wr) = (&mut wl[..n], &mut wr[..n]);
        wl.copy_from_slice(dl);
        wr.copy_from_slice(dr);
        let from = (self.from_delay, if self.s[REV_ON] > 0.5 { self.s[REV_DLY] } else { self.from_delay });
        self.from_delay = from.1;
        self.reverb.run(l, r, dl, dr, from, wl, wr);
        if let Some(b) = &mut self.blood {
            b.let_down(wl, wr);
        }
    }

    /// The delay's repeats alone, into `dly`.
    fn repeats(&mut self, l: &[f32], r: &[f32], key: &[f32]) {
        let n = l.len();
        let release = 1.0 - (-1000.0 / (self.s[DLY_DUCK_MS] * SR)).exp();
        let [dl, dr] = &mut self.dly;
        let (dl, dr) = (&mut dl[..n], &mut dr[..n]);
        dl.fill(0.0);
        dr.fill(0.0);
        let ducks = self.s[DLY_DUCK] > 0.0;
        for at in (0..n).step_by(CTRL) {
            let to = (at + CTRL).min(n);
            if ducks {
                for x in key.get(at..to).unwrap_or(&[]) {
                    let d = x.abs() - self.env;
                    self.env += d * if d > 0.0 { 0.01 } else { release }; // 2 ms up
                }
            }
            let db = 20.0 * self.env.max(1e-6).log10();
            self.delay.run(&l[at..to], &r[at..to], &mut dl[at..to], &mut dr[at..to], &self.s, db);
        }
    }

    #[cfg(test)]
    fn process(&mut self, l: &mut [f32], r: &mut [f32], key: &[f32]) {
        self.front(l, r);
        self.tails(l, r, key);
    }
}

impl Mirror {
    pub fn json(&self) -> Value {
        let mut params = Map::new();
        for (p, v) in PARAMS.iter().zip(&self.values) {
            let v = f32::from_bits(v.load(Ordering::Relaxed));
            let v = match p.kind {
                Kind::Switch => (v > 0.5).into(),
                Kind::Choice(names) => names[(v as usize).min(names.len() - 1)].into(),
                Kind::Ir => (v as u64).into(),
                _ => ((v as f64 * 1e4).round() / 1e4).into(),
            };
            params.insert(p.name.into(), v);
        }
        let preset = Some(self.preset.load(Ordering::Relaxed)).filter(|p| *p != NO_PRESET);
        serde_json::json!({"preset": preset, "lead": self.lead.load(Ordering::Relaxed), "params": params})
    }
}

// ---------------------------------------------------------------- the command line

/// "delay.db=-12", "delay.type=tape" → (parameter, value).
pub fn assignment(text: &str) -> Result<(usize, f32)> {
    let (name, v) = text.split_once('=').with_context(|| format!("{text:?}: expected NAME=VALUE"))?;
    let id = find(name).with_context(|| format!("{name}: no such parameter (rigd fx params lists them)"))?;
    let p = &PARAMS[id];
    let x = match (p.kind, v) {
        (Kind::Switch, "on" | "true") => 1.0,
        (Kind::Switch, "off" | "false") => 0.0,
        (Kind::Choice(names), v) if names.contains(&v) => names.iter().position(|n| *n == v).unwrap_or(0) as f32,
        (_, v) => v.parse().with_context(|| format!("{name}: {v:?}"))?,
    };
    ensure!(x >= p.min && x <= p.max, "{name}: {x} is outside {}..{}", p.min, p.max);
    Ok((id, x))
}

/// The two CCs that set a parameter to a value, on the section's channel.
pub fn wire(id: usize, v: f32, channel: u8) -> [[u8; 3]; 2] {
    let raw = PARAMS[id].to_midi(v);
    [[0xB0 | channel, CC_FINE, (raw & 0x7F) as u8], [0xB0 | channel, PARAMS[id].cc, (raw >> 7) as u8]]
}

/// The parameter table, as JSON: names, CCs, ranges, choices.
pub fn table() -> Value {
    let rows: Vec<Value> = PARAMS.iter().map(|p| {
        let (kind, choices) = match p.kind {
            Kind::Lin => ("lin", None),
            Kind::Log => ("log", None),
            Kind::Switch => ("switch", None),
            Kind::Choice(names) => ("choice", Some(names)),
            Kind::Ir => ("ir", None),
        };
        let mut v = serde_json::json!({"name": p.name, "cc": p.cc, "kind": kind, "min": p.min, "max": p.max, "default": p.default});
        if let Some(names) = choices {
            v["choices"] = names.into();
        }
        v
    }).collect();
    serde_json::json!({"channel": CHANNEL, "lead_cc": CC_LEAD, "store_cc": CC_STORE, "fine_cc": CC_FINE, "params": rows})
}

#[cfg(test)]
pub(crate) mod tests;
