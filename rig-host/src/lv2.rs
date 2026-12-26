//! The session's LV2 plugins, run as Qtractor runs them: the same plugin binaries (through lilv),
//! the session's port values, and its MIDI bindings with Qtractor's own rules
//! (qtractorMidiControlObserver::setMidiValue, qtractorSubject::safeValue):
//! - a CC 0–127 (or a 14-bit CC pair, or pitch bend, 0–16383) spans the port's lilv range linearly,
//!   or with Qtractor's cubic curve when the binding is logarithmic, inverted when asked;
//! - a toggled port, or the plugin's Activate (bypass), with `latch` follows the value (≥ the middle
//!   is on), and without it flips on every non-zero value;
//! - an integer port truncates;
//! - without `hook`, a decimal port waits until the controller meets its value (soft takeover).
//! A deactivated plugin isn't run (its audio passes through), and switching it back on re-activates
//! it, which clears its buffers, as Qtractor does. A mono plugin on the stereo track runs as two
//! instances, one per channel, as Qtractor does.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;

use anyhow::{bail, Context, Result};
use livi::event::LV2AtomSequence;
use livi::{PortIndex, PortType};
use serde::Deserialize;

#[derive(Debug, Clone, Deserialize)]
pub struct SlotCfg {
    pub uri: String,
    pub label: String,
    pub activated: bool,
    /// Port index (as a string, JSON keys) → value.
    #[serde(default)]
    pub params: std::collections::BTreeMap<String, f32>,
    #[serde(default)]
    pub bindings: Vec<BindingCfg>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct BindingCfg {
    /// A port index, or "activate".
    pub port: serde_json::Value,
    /// "cc", "cc14" or "pitchbend".
    pub kind: String,
    pub channel: u8,
    pub cc: u8,
    #[serde(default)]
    pub log: bool,
    #[serde(default)]
    pub invert: bool,
    #[serde(default)]
    pub hook: bool,
    #[serde(default)]
    pub latch: bool,
}

const ATOM_CAPACITY: usize = 8192;
const TOGGLED: &str = "http://lv2plug.in/ns/lv2core#toggled";
const INTEGER: &str = "http://lv2plug.in/ns/lv2core#integer";

/// The lilv world and the features every instance shares.
pub struct Host {
    world: livi::World,
    features: Arc<livi::Features>,
}

impl Host {
    pub fn new(max_block: usize) -> Result<Self> {
        let world = livi::World::new();
        let features = world
            .try_build_features(livi::FeaturesBuilder { min_block_length: 1, max_block_length: max_block })
            .map_err(|e| anyhow::anyhow!("LV2 features: {e:?}"))?;
        Ok(Host { world, features })
    }

    /// Run the plugins' scheduled non-realtime work (the LV2 worker). Call from the main loop.
    pub fn run_workers(&self) {
        self.features.worker_manager().run_workers();
    }

    /// A plugin, ready to play. Call from the main loop: it may take a few milliseconds.
    pub fn slot(&self, cfg: &SlotCfg, rate: f64) -> Result<Slot> {
        let mut slot = self.load(cfg, rate)?;
        if cfg.uri == OCTAVER {
            self.run_in(&mut slot);
        }
        Ok(slot)
    }

    /// gx_detune never sets one of its values, and until it has played 511 samples that value is in its sound: whatever the
    /// memory held (D134). So it plays silence first, for nobody, and goes back to how the config wants it.
    fn run_in(&self, slot: &mut Slot) {
        let n = self.features.max_block_length();
        let on = std::mem::replace(&mut slot.active, true);
        let (mut l, mut r) = (vec![0.0; n], vec![0.0; n]);
        for _ in 0..RUN_IN.div_ceil(n) {
            l.fill(0.0);
            r.fill(0.0);
            slot.process(&mut l, &mut r);
            self.run_workers();
        }
        (slot.active, slot.reset, slot.errors) = (on, true, 0);
    }

    fn load(&self, cfg: &SlotCfg, rate: f64) -> Result<Slot> {
        let plugin = self.world.plugin_by_uri(&cfg.uri).with_context(|| format!("{}: LV2 plugin {} not installed", cfg.label, cfg.uri))?;
        let counts = plugin.port_counts().clone();
        let (ins, outs) = (counts.audio_inputs, counts.audio_outputs);
        let n = match (ins, outs) {
            (2, 2) => 1,
            (1, 1) => 2, // one per channel of the stereo track
            _ => bail!("{}: {ins} audio in, {outs} out: rigd runs 2→2 or 1→1 (as two)", cfg.label),
        };
        if counts.cv_inputs + counts.cv_outputs > 0 {
            bail!("{}: CV ports aren't supported", cfg.label);
        }
        // Port ranges and kinds, as Qtractor reads them (qtractorLv2PluginParam): no range is 0..1.
        let raw = plugin.raw();
        let world = self.world.raw();
        let (toggled, integer) = (world.new_uri(TOGGLED), world.new_uri(INTEGER));
        let mut ports = vec![PortMeta::default(); plugin.ports().map(|p| p.index.0 + 1).max().unwrap_or(0)];
        for p in plugin.ports_with_type(PortType::ControlInput) {
            let lp = raw.port_by_index(p.index.0).context("port")?;
            let m = &mut ports[p.index.0];
            m.control = true;
            m.toggled = lp.has_property(&toggled);
            m.integer = lp.has_property(&integer);
            let r = lp.range();
            // A bound may be an integer literal (`lv2:minimum -24`), which lilv 0.3's `as_float`
            // reads as None: that left such a port at 0..1, and the Whammy's centre pitch bend set
            // +0.5 st, a quarter tone sharp (experiments D88). lilv's C API reads both, as Qtractor does.
            let number = |n: &livi::lilv::node::Node| n.as_float().or_else(|| n.as_int().map(|i| i as f32));
            m.min = r.minimum.as_ref().and_then(number).unwrap_or(0.0);
            m.max = r.maximum.as_ref().and_then(number).unwrap_or(1.0);
        }
        let mut insts = Vec::new();
        for _ in 0..n {
            let mut i = unsafe { plugin.instantiate(self.features.clone(), rate) }
                .map_err(|e| anyhow::anyhow!("{}: instantiate: {e:?}", cfg.label))?;
            for (k, v) in &cfg.params {
                let idx: usize = k.parse().with_context(|| format!("{}: port {k}", cfg.label))?;
                if ports.get(idx).is_some_and(|m| m.control) {
                    i.set_control_input(PortIndex(idx), *v);
                }
            }
            insts.push(i);
        }
        let atoms = |count: usize| (0..count).map(|_| LV2AtomSequence::new(&self.features, ATOM_CAPACITY)).collect::<Vec<_>>();
        let mut binds = Vec::new();
        for b in &cfg.bindings {
            let target = match &b.port {
                serde_json::Value::String(s) if s == "activate" => Target::Activate,
                v => Target::Port(v.as_u64().with_context(|| format!("{}: binding port {v}", cfg.label))? as usize),
            };
            if let Target::Port(i) = target {
                anyhow::ensure!(ports.get(i).is_some_and(|m| m.control), "{}: binding to port {i}, not a control input", cfg.label);
            }
            let kind = match b.kind.as_str() {
                "cc" => Kind::Cc,
                "cc14" => Kind::Cc14,
                "pitchbend" => Kind::PitchBend,
                k => bail!("{}: binding kind {k}", cfg.label),
            };
            binds.push(Bind {
                target, kind, channel: b.channel, cc: b.cc, log: b.log, invert: b.invert, hook: b.hook, latch: b.latch,
                midi_value: 0.0, synced: false, msb: None, lsb: None,
            });
        }
        Ok(Slot {
            label: cfg.label.clone(),
            atoms_in: insts.iter().map(|_| atoms(counts.atom_sequence_inputs)).collect(),
            atoms_out: insts.iter().map(|_| atoms(counts.atom_sequence_outputs)).collect(),
            insts,
            ports,
            active: cfg.activated,
            mirror: None,
            reset: false,
            binds,
            scratch: [vec![0.0; self.features.max_block_length()], vec![0.0; self.features.max_block_length()]],
            errors: 0,
        })
    }
}

#[derive(Debug, Clone, Copy, Default)]
struct PortMeta {
    control: bool,
    toggled: bool,
    integer: bool,
    min: f32,
    max: f32,
}

#[derive(Debug, Clone, Copy, PartialEq)]
enum Target {
    Port(usize),
    Activate,
}

#[derive(Debug, Clone, Copy, PartialEq)]
enum Kind {
    Cc,
    Cc14,
    PitchBend,
}

#[derive(Debug, Clone)]
struct Bind {
    target: Target,
    kind: Kind,
    channel: u8,
    cc: u8,
    log: bool,
    invert: bool,
    hook: bool,
    latch: bool,
    /// Qtractor's m_fMidiValue: the last value this binding set (0 until it sets one).
    midi_value: f32,
    /// Qtractor's m_bMidiSync: soft takeover has met the port's value.
    synced: bool,
    msb: Option<u8>,
    lsb: Option<u8>,
}

impl Bind {
    /// The raw value and its scale if this message drives this binding.
    fn value(&mut self, msg: &[u8]) -> Option<(u16, u16)> {
        let (&status, ch) = (msg.first()?, msg.first()? & 0x0F);
        if ch != self.channel || msg.len() < 3 {
            return None;
        }
        match (self.kind, status & 0xF0) {
            (Kind::Cc, 0xB0) if msg[1] == self.cc => Some((msg[2] as u16, 0x7F)),
            (Kind::PitchBend, 0xE0) => Some(((msg[2] as u16) << 7 | msg[1] as u16, 0x3FFF)),
            (Kind::Cc14, 0xB0) if msg[1] == self.cc || msg[1] == self.cc + 32 => {
                // qtractorMidiRpn: a CC14 is ready once both halves of the pair have arrived.
                if msg[1] == self.cc {
                    self.msb = Some(msg[2]);
                } else {
                    self.lsb = Some(msg[2]);
                }
                let (Some(m), Some(l)) = (self.msb, self.lsb) else { return None };
                self.msb = None;
                self.lsb = None;
                Some(((m as u16) << 7 | l as u16, 0x3FFF))
            }
            _ => None,
        }
    }
}

/// Qtractor's logarithmic controller curve (qtractorMidiControlObserver::valueFromScale).
fn curve(scale: f32, min: f32, max: f32) -> f32 {
    if min < 0.0 && max > 0.0 {
        let mid = min / (min - max);
        if scale > mid {
            let top = 1.0 - mid;
            mid + top * ((scale - mid) / top).powi(3)
        } else {
            mid - mid * ((mid - scale) / mid).powi(3)
        }
    } else {
        scale.powi(3)
    }
}

/// What a binding sets its target to, from a raw MIDI value (setMidiValue, then safeValue).
/// `current` is the target's value now; None when soft takeover hasn't met it yet.
#[allow(clippy::too_many_arguments)]
fn apply(b: &mut Bind, raw: u16, scale: u16, min: f32, max: f32, toggled: bool, integer: bool, current: f32) -> Option<f32> {
    let raw = raw.min(scale);
    let mut s = (if b.invert { scale - raw } else { raw }) as f32 / scale as f32;
    if b.log {
        s = curve(s, min, max);
    }
    let mut v = min + s * (max - min);
    if toggled {
        let mid = 0.5 * (min + max);
        v = if b.latch {
            if v > mid { max } else { min }
        } else if v > mid {
            if b.midi_value > mid { min } else { max }
        } else if v > min {
            if b.midi_value < mid { max } else { min }
        } else {
            b.midi_value
        };
    }
    let mut sync = b.hook || toggled || integer || b.synced;
    if !sync {
        let d1 = (current - v).abs();
        sync = (current - b.midi_value).abs() * d1 < 0.001;
        b.synced = sync;
    }
    if !sync {
        return None;
    }
    b.midi_value = v;
    Some(if toggled {
        if v > 0.5 * (min + max) { max } else { min }
    } else if integer {
        v.clamp(min, max).trunc()
    } else {
        v.clamp(min, max)
    })
}

/// One session plugin on a stereo track.
pub struct Slot {
    pub label: String,
    insts: Vec<livi::Instance>,
    atoms_in: Vec<Vec<LV2AtomSequence>>,
    atoms_out: Vec<Vec<LV2AtomSequence>>,
    ports: Vec<PortMeta>,
    pub active: bool,
    /// Where the state file reads `active` from (main thread), when somebody asked.
    pub mirror: Option<Arc<AtomicBool>>,
    /// Re-activate before the next run (switched back on).
    reset: bool,
    binds: Vec<Bind>,
    scratch: [Vec<f32>; 2],
    pub errors: u64,
}

impl Slot {
    /// "port 2 (pitchbend) -24..24" for each MIDI-bound port: what a controller spans (`-v`).
    pub fn bindings(&self) -> Vec<String> {
        self.binds
            .iter()
            .filter_map(|b| match b.target {
                Target::Port(i) => Some(format!("port {i} ({:?}) {}..{}", b.kind, self.ports[i].min, self.ports[i].max)),
                Target::Activate => None,
            })
            .collect()
    }

    /// A control input's value now.
    pub fn control(&self, port: usize) -> Option<f32> {
        self.insts[0].control_input(PortIndex(port))
    }

    /// One MIDI message: whatever bindings it drives. Realtime-safe.
    pub fn midi(&mut self, msg: &[u8]) {
        for k in 0..self.binds.len() {
            let Some((raw, scale)) = self.binds[k].value(msg) else { continue };
            let target = self.binds[k].target;
            let (min, max, toggled, integer, current) = match target {
                Target::Activate => (0.0, 1.0, true, false, self.active as u8 as f32),
                Target::Port(i) => {
                    let m = self.ports[i];
                    (m.min, m.max, m.toggled, m.integer, self.insts[0].control_input(PortIndex(i)).unwrap_or(0.0))
                }
            };
            let Some(v) = apply(&mut self.binds[k], raw, scale, min, max, toggled, integer, current) else { continue };
            match target {
                Target::Activate => {
                    let on = v > 0.5;
                    if on && !self.active {
                        self.reset = true;
                    }
                    self.active = on;
                    if let Some(m) = &self.mirror {
                        m.store(on, Ordering::Relaxed);
                    }
                }
                Target::Port(i) => {
                    for inst in &mut self.insts {
                        inst.set_control_input(PortIndex(i), v);
                    }
                }
            }
        }
    }

    /// In place, on the stereo pair. A bypassed plugin leaves it as it is.
    pub fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        if self.reset {
            self.reset = false;
            for inst in &self.insts {
                let i = inst.raw().instance();
                if let Some(d) = i.descriptor() {
                    if let Some(f) = d.deactivate {
                        f(i.handle());
                    }
                    if let Some(f) = d.activate {
                        f(i.handle());
                    }
                }
            }
        }
        if !self.active {
            return;
        }
        let n = l.len();
        let [s0, s1] = &mut self.scratch;
        s0[..n].copy_from_slice(l);
        s1[..n].copy_from_slice(r);
        for a in self.atoms_out.iter_mut().flatten() {
            a.clear_as_chunk();
        }
        let ok = if self.insts.len() == 1 {
            let ports = livi::EmptyPortConnections::new()
                .with_audio_inputs([&s0[..n], &s1[..n]].into_iter())
                .with_audio_outputs([&mut *l, &mut *r].into_iter())
                .with_atom_sequence_inputs(self.atoms_in[0].iter())
                .with_atom_sequence_outputs(self.atoms_out[0].iter_mut());
            unsafe { self.insts[0].run(n, ports) }.is_ok()
        } else {
            let (a, b) = self.insts.split_at_mut(1);
            let (ai, bi) = self.atoms_in.split_at(1);
            let (ao, bo) = self.atoms_out.split_at_mut(1);
            let p0 = livi::EmptyPortConnections::new()
                .with_audio_inputs(std::iter::once(&s0[..n]))
                .with_audio_outputs(std::iter::once(&mut *l))
                .with_atom_sequence_inputs(ai[0].iter())
                .with_atom_sequence_outputs(ao[0].iter_mut());
            let p1 = livi::EmptyPortConnections::new()
                .with_audio_inputs(std::iter::once(&s1[..n]))
                .with_audio_outputs(std::iter::once(&mut *r))
                .with_atom_sequence_inputs(bi[0].iter())
                .with_atom_sequence_outputs(bo[0].iter_mut());
            unsafe { a[0].run(n, p0).is_ok() & b[0].run(n, p1).is_ok() }
        };
        if !ok | mute_if_wild(l, r) {
            self.errors += 1;
        }
    }
}

/// In samples: 16 times what the bad value needs.
const RUN_IN: usize = 8192;
const OCTAVER: &str = "http://guitarix.sourceforge.net/plugins/gx_detune_#_detune_";

/// +24 dBFS. The rig's sound stays far below it, between its plugins too.
const WILD: f32 = 16.0;

/// Silences a block that holds NaN, infinity or a level no guitar makes, and says whether it did; any other block keeps
/// every bit. A plugin's fault (D134) must not reach the speakers, or ring on in the echoes after it.
pub fn mute_if_wild(l: &mut [f32], r: &mut [f32]) -> bool {
    let wild = !l.iter().chain(r.iter()).all(|v| v.abs() < WILD); // NaN is never below
    if wild {
        l.fill(0.0);
        r.fill(0.0);
    }
    wild
}

#[cfg(test)]
mod tests {
    use super::*;

    fn bind(latch: bool, hook: bool) -> Bind {
        Bind {
            target: Target::Activate, kind: Kind::Cc, channel: 0, cc: 20, log: false, invert: false, hook, latch,
            midi_value: 0.0, synced: false, msb: None, lsb: None,
        }
    }

    /// D88: a range written as integers (`lv2:minimum -24`) is that range, not 0..1. The Whammy
    /// read 0..1 and sat a quarter tone sharp at its centre pitch bend. Needs the plugin installed.
    #[test]
    fn an_integer_range_is_read_as_its_numbers() {
        let host = Host::new(512).unwrap();
        let cfg: SlotCfg = serde_json::from_value(serde_json::json!({
            "uri": "http://moddevices.com/plugins/mod-devel/SpliceShifter", "label": "Whammy", "activated": true,
            "bindings": [{"port": 2, "kind": "pitchbend", "channel": 0, "cc": 0, "hook": true}]
        }))
        .unwrap();
        let Ok(mut slot) = host.slot(&cfg, 48000.0) else {
            eprintln!("SpliceShifter isn't installed: skipped");
            return;
        };
        assert_eq!(slot.bindings(), ["port 2 (PitchBend) -24..24"]);
        slot.midi(&[0xE0, 0x00, 0x40]); // the router's rest: the centre
        let pitch = slot.insts[0].control_input(PortIndex(2)).unwrap();
        assert!(pitch.abs() < 0.01, "centre pitch bend set {pitch} st");
    }

    #[test]
    fn a_latched_switch_follows_the_value_and_an_unlatched_one_flips() {
        let mut b = bind(true, false);
        assert_eq!(apply(&mut b, 127, 127, 0.0, 1.0, true, false, 0.0), Some(1.0));
        assert_eq!(apply(&mut b, 0, 127, 0.0, 1.0, true, false, 1.0), Some(0.0));
        let mut b = bind(false, false);
        assert_eq!(apply(&mut b, 127, 127, 0.0, 1.0, true, false, 0.0), Some(1.0)); // press: on
        assert_eq!(apply(&mut b, 0, 127, 0.0, 1.0, true, false, 1.0), Some(1.0)); // release: stays
        assert_eq!(apply(&mut b, 127, 127, 0.0, 1.0, true, false, 1.0), Some(0.0)); // press: off
        assert_eq!(apply(&mut b, 30, 127, 0.0, 1.0, true, false, 0.0), Some(1.0)); // any non-zero flips
    }

    #[test]
    fn a_cc_spans_the_range_linearly_or_on_qtractors_curve() {
        let mut b = bind(false, true);
        b.target = Target::Port(3);
        assert_eq!(apply(&mut b, 127, 127, -12.0, 12.0, false, false, 0.0), Some(12.0));
        assert!((apply(&mut b, 0, 127, 20.0, 20000.0, false, false, 0.0).unwrap() - 20.0).abs() < 1e-3);
        b.log = true;
        let half = apply(&mut b, 8192, 0x3FFF, 0.0, 1.0, false, false, 0.0).unwrap();
        assert!((half - 0.125).abs() < 1e-3, "{half}"); // cubic: 0.5³
        b.log = false;
        assert_eq!(apply(&mut b, 64, 127, 0.0, 10.0, false, true, 0.0), Some(5.0)); // integer truncates
    }

    #[test]
    fn without_hook_a_knob_waits_until_it_meets_the_value() {
        let mut b = bind(false, false);
        b.target = Target::Port(3);
        let at = 64.0 / 127.0; // the port's value now
        assert_eq!(apply(&mut b, 127, 127, 0.0, 1.0, false, false, at), None); // far from it: ignored
        assert!(apply(&mut b, 64, 127, 0.0, 1.0, false, false, at).is_some()); // meets it
        assert_eq!(apply(&mut b, 127, 127, 0.0, 1.0, false, false, at), Some(1.0)); // then follows
    }

    #[test]
    fn a_14_bit_pair_and_pitch_bend_read_as_qtractor_reads_them() {
        let mut b = bind(false, true);
        b.kind = Kind::Cc14;
        b.cc = 7;
        assert_eq!(b.value(&[0xB0, 7, 100]), None); // the MSB alone waits for its LSB
        assert_eq!(b.value(&[0xB0, 39, 5]), Some((100 << 7 | 5, 0x3FFF)));
        b.kind = Kind::PitchBend;
        assert_eq!(b.value(&[0xE0, 0, 64]), Some((8192, 0x3FFF)));
        assert_eq!(b.value(&[0xE1, 0, 64]), None); // another channel
    }

    #[test]
    fn a_wild_block_is_silent_and_any_other_keeps_its_bits() {
        for bad in [f32::NAN, f32::INFINITY, f32::NEG_INFINITY, 16.0, -1e6] {
            for side in 0..2 {
                let mut x = [vec![0.5f32; 64], vec![-0.5f32; 64]];
                x[side][63] = bad;
                let [l, r] = &mut x;
                assert!(mute_if_wild(l, r));
                assert!(l.iter().chain(r.iter()).all(|v| *v == 0.0), "{bad}");
            }
        }
        let sound = [0.0, -0.0, 1.0e-42, 0.7, -1.0, 3.9, -15.99];
        let (mut l, mut r) = (sound, sound);
        assert!(!mute_if_wild(&mut l, &mut r));
        assert!(l.iter().chain(&r).zip(sound.iter().chain(&sound)).all(|(a, b)| a.to_bits() == b.to_bits()));
    }

    /// D134: gx_detune never clears one value of its own, so what the Octaver's first block holds is whatever the memory
    /// held: +122 dBFS in 2 renders of 14. `mallopt` fills new memory with such bytes, so here it happens every time.
    /// Without the run-in, so this is the guard alone.
    #[test]
    fn the_guard_mutes_the_octavers_spike() {
        extern "C" {
            fn mallopt(param: i32, value: i32) -> i32;
        }
        const M_PERTURB: i32 = -6;
        let host = Host::new(512).unwrap();
        let cfg: SlotCfg = serde_json::from_value(serde_json::json!({
            "uri": OCTAVER, "label": "Octaver", "activated": true,
            "params": {"2": -12.0, "6": 45.0, "7": 80.0}, "bindings": []
        }))
        .unwrap();
        for fill in [1, 129, 128] {
            unsafe { mallopt(M_PERTURB, fill) };
            let slot = host.load(&cfg, 48000.0);
            unsafe { mallopt(M_PERTURB, 0) };
            let Ok(mut slot) = slot else {
                eprintln!("gx_detune isn't installed: skipped");
                return;
            };
            let mut heard = 0.0f32;
            for _ in 0..40 {
                let mut l: Vec<f32> = (0..512).map(|i| 0.5 * (i as f32 * std::f32::consts::TAU / 64.0).sin()).collect();
                let mut r = l.clone();
                slot.process(&mut l, &mut r);
                let peak = l.iter().chain(&r).fold(0.0f32, |m, v| if v.is_finite() { m.max(v.abs()) } else { f32::INFINITY });
                assert!(peak < 2.0, "fill {fill}: a peak of {peak}");
                heard = heard.max(peak);
            }
            assert!(heard > 0.1, "fill {fill}: the Octaver is silent for good");
        }
    }

    /// D134: from its first switch-on the Octaver plays what a zeroed one plays, whatever byte the memory was full of. The
    /// guard can't see to that: 0x44 makes the bad value a peak of 4, which it lets through. The zeroed one was switched
    /// on once before, on silence: its very first time it fades in from the zero, and it keeps its phases ever after.
    /// The first block, where the bad value is, has to match within -100 dBFS. After it the octave comes in, and gx_detune
    /// lets FFTW choose its FFT by a stopwatch, so two of them can be -78 dBFS apart: -60 there, set after seeing that.
    #[test]
    fn the_octaver_starts_clean_whatever_the_memory_held() {
        extern "C" {
            fn mallopt(param: i32, value: i32) -> i32;
        }
        const M_PERTURB: i32 = -6;
        const PART: usize = RUN_IN;
        let tone = |hz: f32, k: usize| (k as f32 * hz * std::f32::consts::TAU / 48000.0 + hz).sin();
        let guitar = |k: usize| 0.2 * (tone(97.3, k) + tone(196.1, k) + tone(331.7, k));
        let silence = |_: usize| 0.0f32;
        for block in [64, 128, 512, 1024] {
            let host = Host::new(block).unwrap();
            let slot = |byte: u8, run_in: bool, on: bool| {
                let cfg: SlotCfg = serde_json::from_value(serde_json::json!({
                    "uri": OCTAVER, "label": "Octaver", "activated": on, "params": {"2": -12.0, "6": 45.0, "7": 80.0},
                    "bindings": [{"port": "activate", "kind": "cc", "channel": 0, "cc": 21, "latch": true}]
                }))
                .unwrap();
                unsafe { mallopt(M_PERTURB, (byte ^ 0xFF) as i32) }; // 0xFF can't be asked for: that is "off"
                let slot = if run_in { host.slot(&cfg, 48000.0) } else { host.load(&cfg, 48000.0) }.ok()?;
                assert_eq!((slot.active, slot.errors), (on, 0));
                Some(slot)
            };
            let play = |slot: &mut Slot, x: &dyn Fn(usize) -> f32| -> Vec<f32> {
                let mut out = Vec::new();
                for at in (0..PART).step_by(block) {
                    let mut l: Vec<f32> = (at..at + block).map(x).collect();
                    let mut r = l.clone();
                    slot.process(&mut l, &mut r);
                    host.run_workers();
                    assert_eq!(l, r);
                    out.extend(l);
                }
                out
            };
            let press = |slot: &mut Slot| {
                slot.midi(&[0xB0, 21, 0]);
                slot.midi(&[0xC0, 3]); // a song change
                slot.midi(&[0xB0, 21, 127]);
            };
            let Some(mut old) = slot(0, false, false) else {
                eprintln!("gx_detune isn't installed: skipped");
                return;
            };
            press(&mut old);
            play(&mut old, &silence);
            let want: Vec<Vec<f32>> = (0..3).map(|_| { press(&mut old); play(&mut old, &guitar) }).collect();
            assert!(want.iter().flatten().all(|v| v.abs() < 1.0));
            let away = |a: &[f32], b: &[f32]| a.iter().zip(b).fold(0.0f32, |m, (a, b)| if (a - b).is_finite() { m.max((a - b).abs()) } else { f32::INFINITY });
            let first = block.max(512);
            let mut worst = 0.0f32;
            for byte in [0x00, 0x3F, 0x43, 0x44, 0x45, 0x7E, 0x7F, 0xC4, 0xFE] {
                for on in [false, true] {
                    let mut new = slot(byte, true, on).unwrap();
                    for (time, want) in want.iter().enumerate() {
                        if time > 0 || !on {
                            press(&mut new);
                        }
                        let got = play(&mut new, &guitar);
                        let (far, later) = (away(&got[..first], &want[..first]), away(&got[first..], &want[first..]));
                        assert!(far < 1e-5, "memory of {byte:#x}, blocks of {block}, on from the start {on}, switch-on {time}: {far} away");
                        assert!(later < 1e-3, "memory of {byte:#x}, blocks of {block}, switch-on {time}, after the first block: {later} away");
                        worst = worst.max(far);
                    }
                    let mut new = slot(byte, true, on).unwrap();
                    press(&mut new);
                    assert!(play(&mut new, &silence).iter().all(|v| v.abs() < 1e-5), "silence in, a burst out");
                }
            }
            println!("blocks of {block}: the first block at most {:.1} dBFS from the zeroed one", 20.0 * worst.max(1e-12).log10());
        }
        unsafe { mallopt(M_PERTURB, 0) };
    }
}
