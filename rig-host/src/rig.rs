//! The rig around each TONE3000 instance, as qtractor_rig.py builds it in Qtractor, minus Qtractor:
//! which instance hears the guitar (the Selector, the tuner mute, the harmony switch), the instance's
//! DAW tails (experiments D25), and the shared volume pedal (EXP B, D51).
//!
//! Every instance runs in its own audio client and keeps its own copy of these controls, fed by the
//! same MIDI stream, so no two clients share state and the three run in parallel (experiments D82).

use std::path::Path;

use anyhow::{Context, Result};
use fft_convolver::FFTConvolver;
use serde::Deserialize;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Role {
    /// The guitar unless the Selector sends it to the clean rig.
    Heavy,
    /// The guitar only through the Selector.
    Clean,
    /// The guitar while SW7 has the harmony on (and the Selector doesn't take it).
    Harmony,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Ccs {
    pub control_channel: u8,
    pub select: u8,
    pub tuner_mute: u8,
    pub harmony: u8,
    pub volume_msb: u8,
    pub volume_lsb: u8,
}

#[derive(Debug, Clone, Deserialize)]
pub struct TailCfg {
    pub file: String,
    pub mix: f32,
    pub enabled: bool,
}

#[derive(Debug, Clone, Deserialize)]
pub struct InstanceCfg {
    pub name: String,
    pub role: Role,
    pub channel: u8,
    pub tail_channel: u8,
    pub state: String,
    #[serde(default)]
    pub tails: Vec<TailCfg>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Config {
    pub plugin: String,
    pub guitar_port: String,
    pub out_ports: [String; 2],
    #[serde(default)]
    pub midi_source: Option<String>,
    pub ccs: Ccs,
    pub instances: Vec<InstanceCfg>,
}

impl Config {
    pub fn load(path: &Path) -> Result<Self> {
        let text = std::fs::read_to_string(path).with_context(|| format!("reading {}", path.display()))?;
        serde_json::from_str(&text).with_context(|| format!("parsing {}", path.display()))
    }
}

// ---------------------------------------------------------------- MIDI -> controls

#[derive(Debug, Clone, PartialEq)]
pub struct Controls {
    pub selector: bool,
    pub tuner: bool,
    pub harmony: bool,
    vol_msb: u8,
    vol_lsb: u8,
}

impl Default for Controls {
    fn default() -> Self {
        // The session's start: Selector off, tuner off, harmony off, volume at the toe (0 dB).
        Controls { selector: false, tuner: false, harmony: false, vol_msb: 127, vol_lsb: 127 }
    }
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Effect {
    /// Pass the message on to this instance's TONE3000.
    pub forward: bool,
    /// Switch one of this instance's tails: (index, on).
    pub tail: Option<(usize, bool)>,
}

impl Controls {
    /// One MIDI message as this instance sees it.
    pub fn handle(&mut self, msg: &[u8], ccs: &Ccs, channel: u8, tail_channel: u8) -> Effect {
        let mut fx = Effect { forward: false, tail: None };
        let Some(&status) = msg.first() else { return fx };
        if status < 0x80 || status >= 0xF0 {
            return fx;
        }
        let (kind, ch) = (status & 0xF0, status & 0x0F);
        // Qtractor gives a track's plugins its channel's messages: TONE3000 has its own MIDI map.
        fx.forward = ch == channel;
        if kind == 0xB0 && msg.len() >= 3 {
            let (cc, v) = (msg[1], msg[2]);
            if ch == ccs.control_channel {
                if cc == ccs.select {
                    self.selector = v >= 64; // absolute (latch), like the Selector insert
                } else if cc == ccs.tuner_mute {
                    self.tuner = v >= 64;
                } else if cc == ccs.harmony && v >= 64 {
                    self.harmony = !self.harmony; // SW7 toggles the harmony's input
                } else if cc == ccs.volume_msb {
                    self.vol_msb = v.min(127);
                    self.vol_lsb = 0; // a 14-bit pair sends its LSB after the MSB
                } else if cc == ccs.volume_lsb {
                    self.vol_lsb = v.min(127);
                }
            }
            if ch == tail_channel {
                fx.tail = Some((cc as usize, v >= 64));
            }
        }
        fx
    }

    /// The volume pedal's gain: 14-bit (CC 7 + 39) linear, toe = 1.0 (the Volume stage, D51).
    pub fn volume(&self) -> f32 {
        if self.vol_msb >= 127 && self.vol_lsb >= 127 {
            return 1.0;
        }
        ((self.vol_msb as f32) * 128.0 + self.vol_lsb as f32) / 16383.0
    }

    /// Does this instance hear the guitar now?
    pub fn input_open(&self, role: Role) -> bool {
        !self.tuner
            && match role {
                Role::Heavy => !self.selector,
                Role::Clean => self.selector,
                Role::Harmony => self.harmony && !self.selector,
            }
    }
}

/// A gain that glides to its target over one block (no clicks on a switch or a pedal step).
#[derive(Debug, Clone, Copy)]
pub struct Ramp {
    pub value: f32,
}

impl Ramp {
    pub fn apply(&mut self, target: f32, buf: &mut [f32]) {
        let n = buf.len();
        if n == 0 {
            return;
        }
        if (target - self.value).abs() < 1e-6 {
            if (self.value - 1.0).abs() > 1e-6 {
                buf.iter_mut().for_each(|s| *s *= self.value);
            }
            return;
        }
        let step = (target - self.value) / n as f32;
        for (i, s) in buf.iter_mut().enumerate() {
            *s *= self.value + step * (i + 1) as f32;
        }
        self.value = target;
    }
}

// ---------------------------------------------------------------- DAW tails

/// One moved reverb or echo (zeroconvolv in Qtractor): out = (1 - mix) * dry + kernel * dry, where
/// the kernel file already carries the mix (qtractor_rig.tail_wav). Off = passed through untouched
/// (Qtractor bypasses it), and nothing is computed.
pub struct Tail {
    l: FFTConvolver<f32>,
    r: FFTConvolver<f32>,
    dry: f32,
    pub on: bool,
    wet: Vec<f32>,
}

impl Tail {
    pub fn new(kernels: [&[f32]; 2], mix: f32, on: bool, block: usize, max_frames: usize) -> Result<Self> {
        let mut l = FFTConvolver::default();
        let mut r = FFTConvolver::default();
        l.init(block, kernels[0]).map_err(|e| anyhow::anyhow!("{e:?}"))?;
        r.init(block, kernels[1]).map_err(|e| anyhow::anyhow!("{e:?}"))?;
        Ok(Tail { l, r, dry: (1.0 - mix).max(0.0), on, wet: vec![0.0; max_frames] })
    }

    pub fn load(cfg: &TailCfg, block: usize, max_frames: usize) -> Result<Self> {
        let (chans, rate) = read_wav(Path::new(&cfg.file))?;
        anyhow::ensure!(rate == 48000, "{}: {} Hz, the rig runs at 48 kHz", cfg.file, rate);
        let k = [&chans[0][..], &chans[chans.len().min(2) - 1][..]];
        Self::new(k, cfg.mix, cfg.enabled, block, max_frames)
    }

    /// Switch on (with its history cleared, so no stale tail rings out) or off.
    pub fn set(&mut self, on: bool) {
        if on && !self.on {
            self.l.reset();
            self.r.reset();
        }
        self.on = on;
    }

    pub fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        if !self.on {
            return;
        }
        let n = l.len();
        for (conv, buf) in [(&mut self.l, &mut *l), (&mut self.r, &mut *r)] {
            let wet = &mut self.wet[..n];
            if conv.process(buf, wet).is_err() {
                continue;
            }
            for (s, w) in buf.iter_mut().zip(wet.iter()) {
                *s = *s * self.dry + *w;
            }
        }
    }
}

// ---------------------------------------------------------------- the Rig bus's limiter

/// A linked-stereo lookahead brickwall: each sample's gain is the smallest the next `lookahead`
/// samples need to stay under `limit_db`, released exponentially. The same as rigsim.limiter_gain
/// (the offline stand-in for x42 dpl at -1 dBTP on the Rig bus), streamed: the output is the input
/// `lookahead` samples late.
pub struct Limiter {
    thr: f32,
    rel: f32,
    cur: f32,
    l: Vec<f32>,
    r: Vec<f32>,
    need: Vec<f32>,
    pos: usize,
}

impl Limiter {
    pub fn new(limit_db: f32, release_s: f32, lookahead_s: f32, rate: f32) -> Self {
        let len = (lookahead_s * rate) as usize + 1;
        Limiter {
            thr: 10f32.powf(limit_db / 20.0),
            rel: (-1.0 / (release_s * rate)).exp(),
            cur: 1.0,
            l: vec![0.0; len],
            r: vec![0.0; len],
            need: vec![1.0; len],
            pos: 0,
        }
    }

    pub fn latency(&self) -> usize {
        self.need.len() - 1
    }

    pub fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let len = self.need.len();
        for (a, b) in l.iter_mut().zip(r.iter_mut()) {
            let pk = a.abs().max(b.abs());
            self.l[self.pos] = *a;
            self.r[self.pos] = *b;
            self.need[self.pos] = if pk > self.thr { self.thr / pk } else { 1.0 };
            self.pos = (self.pos + 1) % len;
            let g = self.need.iter().fold(1.0f32, |m, v| m.min(*v)); // the window: now and the lookahead
            self.cur = if g < self.cur { g } else { g + (self.cur - g) * self.rel };
            *a = self.l[self.pos] * self.cur; // the oldest sample, `lookahead` late
            *b = self.r[self.pos] * self.cur;
        }
    }
}

/// A WAV file as float channels, and its rate.
pub fn read_wav(path: &Path) -> Result<(Vec<Vec<f32>>, u32)> {
    let mut r = hound::WavReader::open(path).with_context(|| format!("reading {}", path.display()))?;
    let spec = r.spec();
    let n = spec.channels as usize;
    let samples: Vec<f32> = match spec.sample_format {
        hound::SampleFormat::Float => r.samples::<f32>().collect::<Result<_, _>>()?,
        hound::SampleFormat::Int => {
            let scale = (1i64 << (spec.bits_per_sample - 1)) as f32;
            r.samples::<i32>().map(|s| s.map(|v| v as f32 / scale)).collect::<Result<_, _>>()?
        }
    };
    let mut chans = vec![Vec::with_capacity(samples.len() / n); n];
    for (i, s) in samples.into_iter().enumerate() {
        chans[i % n].push(s);
    }
    Ok((chans, spec.sample_rate))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ccs() -> Ccs {
        Ccs { control_channel: 0, select: 81, tuner_mute: 29, harmony: 25, volume_msb: 7, volume_lsb: 39 }
    }

    #[test]
    fn the_selector_moves_the_guitar_from_heavy_to_clean() {
        let mut c = Controls::default();
        assert!(c.input_open(Role::Heavy) && !c.input_open(Role::Clean) && !c.input_open(Role::Harmony));
        c.handle(&[0xB0, 81, 127], &ccs(), 0, 8);
        assert!(!c.input_open(Role::Heavy) && c.input_open(Role::Clean));
        c.handle(&[0xB0, 81, 0], &ccs(), 0, 8);
        assert!(c.input_open(Role::Heavy) && !c.input_open(Role::Clean));
    }

    #[test]
    fn sw7_toggles_the_harmony_and_the_tuner_mutes_everything() {
        let mut c = Controls::default();
        c.handle(&[0xB0, 25, 127], &ccs(), 2, 10);
        c.handle(&[0xB0, 25, 0], &ccs(), 2, 10); // the release doesn't toggle back
        assert!(c.input_open(Role::Harmony));
        c.handle(&[0xB0, 29, 127], &ccs(), 2, 10);
        assert!(!c.input_open(Role::Harmony) && !c.input_open(Role::Heavy) && !c.input_open(Role::Clean));
        c.handle(&[0xB0, 29, 0], &ccs(), 2, 10);
        c.handle(&[0xB0, 25, 127], &ccs(), 2, 10);
        assert!(!c.input_open(Role::Harmony));
    }

    #[test]
    fn an_instance_gets_its_own_channel_and_its_tail_switches() {
        let mut c = Controls::default();
        let fx = c.handle(&[0xC1, 5], &ccs(), 1, 9);
        assert!(fx.forward && fx.tail.is_none());
        assert!(!c.handle(&[0xC0, 5], &ccs(), 1, 9).forward); // the heavy's PC isn't the clean's
        assert_eq!(c.handle(&[0xB9, 3, 127], &ccs(), 1, 9).tail, Some((3, true)));
        assert_eq!(c.handle(&[0xB9, 3, 0], &ccs(), 1, 9).tail, Some((3, false)));
        assert_eq!(c.handle(&[0xB8, 3, 127], &ccs(), 1, 9).tail, None); // the heavy's tail channel
        assert!(!c.handle(&[0xF8], &ccs(), 1, 9).forward); // clock and sysex aren't passed on
    }

    #[test]
    fn the_volume_pedal_is_14_bit_and_starts_at_the_toe() {
        let mut c = Controls::default();
        assert_eq!(c.volume(), 1.0);
        c.handle(&[0xB0, 7, 64], &ccs(), 0, 8);
        assert!((c.volume() - 64.0 * 128.0 / 16383.0).abs() < 1e-6);
        c.handle(&[0xB0, 39, 100], &ccs(), 0, 8);
        assert!((c.volume() - (64.0 * 128.0 + 100.0) / 16383.0).abs() < 1e-6);
        c.handle(&[0xB0, 7, 0], &ccs(), 0, 8);
        assert_eq!(c.volume(), 0.0);
    }

    #[test]
    fn a_ramp_glides_over_one_block() {
        let mut r = Ramp { value: 1.0 };
        let mut buf = vec![1.0; 4];
        r.apply(0.0, &mut buf);
        assert_eq!(buf, vec![0.75, 0.5, 0.25, 0.0]);
        let mut buf = vec![1.0; 4];
        r.apply(0.0, &mut buf);
        assert_eq!(buf, vec![0.0; 4]);
    }

    #[test]
    fn a_tail_adds_the_kernel_to_the_scaled_dry_and_off_passes_through() {
        let k = [0.0f32, 0.5, 0.0, 0.25];
        let mut t = Tail::new([&k, &k], 0.2, true, 4, 8).unwrap();
        let (mut l, mut r) = (vec![1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], vec![0.0; 8]);
        t.process(&mut l[..4], &mut r[..4]);
        t.process(&mut l[4..], &mut r[4..]);
        let want = [0.8, 0.5, 0.0, 0.25, 0.0, 0.0, 0.0, 0.0];
        assert!(l.iter().zip(want).all(|(a, b)| (a - b).abs() < 1e-5), "{l:?}");
        assert!(r.iter().all(|s| s.abs() < 1e-6));
        t.set(false);
        let mut l = vec![0.3; 4];
        t.process(&mut l, &mut vec![0.0; 4]);
        assert_eq!(l, vec![0.3; 4]);
    }

    #[test]
    fn the_limiter_is_rigsims_limiter_streamed() {
        // rigsim.limiter_gain, written out: g[i] = min(need[i..=i+la]) then the release, on y[i].
        let (rate, la) = (48000.0f32, 72usize);
        let x: Vec<f32> = (0..4000).map(|i| ((i as f32 * 0.07).sin() * if (1000..1100).contains(&i) { 3.0 } else { 0.5 })).collect();
        let thr = 10f32.powf(-1.0 / 20.0);
        let need: Vec<f32> = x.iter().map(|v| if v.abs() > thr { thr / v.abs() } else { 1.0 }).collect();
        let a = (-1.0 / (0.01 * rate)).exp();
        let (mut cur, mut want) = (1.0f32, vec![]);
        for i in 0..x.len() {
            let g = need[i..(i + la + 1).min(x.len())].iter().fold(1.0f32, |m, v| m.min(*v));
            cur = if g < cur { g } else { g + (cur - g) * a };
            want.push(x[i] * cur);
        }
        let mut lim = Limiter::new(-1.0, 0.01, 0.0015, rate);
        assert_eq!(lim.latency(), la);
        let (mut l, mut r) = (x.clone(), x.clone());
        for (bl, br) in l.chunks_mut(512).zip(r.chunks_mut(512)) {
            lim.process(bl, br);
        }
        for i in 0..x.len() - la {
            assert!((l[i + la] - want[i]).abs() < 1e-5, "sample {i}: {} vs {}", l[i + la], want[i]);
        }
        assert!(l.iter().all(|v| v.abs() <= thr + 1e-6));
    }
}
