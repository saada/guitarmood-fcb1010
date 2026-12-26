//! The rig around each TONE3000 instance, as qtractor_rig.py builds it in Qtractor, minus Qtractor:
//! which instance hears the guitar (the Selector, the tuner mute, the harmony switch) and the
//! instance's DAW tails (experiments D25). The session's LV2 plugins, the volume pedal and the
//! limiter among them, are lv2.rs.
//!
//! Every instance runs in its own audio client and keeps its own copy of these controls, fed by the
//! same MIDI stream, so no two clients share state and the three run in parallel (experiments D82).

use std::path::Path;

use anyhow::{Context, Result};
use fft_convolver::FFTConvolver;
use serde::Deserialize;

use crate::lv2::SlotCfg;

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

#[derive(Debug, Clone, Copy, Default, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Downshift {
    #[default]
    Tone3000,
    Rigd,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Ccs {
    pub control_channel: u8,
    pub select: u8,
    pub tuner_mute: u8,
    pub harmony: u8,
    /// Sets the harmony on (64 and up) or off: a song change's own state (D121). Older configs have none.
    #[serde(default)]
    pub harmony_state: Option<u8>,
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
    /// The session's plugins between the track's last insert and TONE3000, and after its tails.
    #[serde(default)]
    pub pre: Vec<SlotCfg>,
    #[serde(default)]
    pub post: Vec<SlotCfg>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct Config {
    pub plugin: String,
    pub guitar_port: String,
    /// The guitar's ports, best first (export.py, D97): the interface's raw capture channel, then
    /// the split source a quantum behind it. rigd links the first it can, and only that one.
    #[serde(default)]
    pub guitar_ports: Vec<String>,
    pub out_ports: [String; 2],
    /// The ALSA sequencer client's name (its port is `FCB`).
    #[serde(default = "seq_client")]
    pub seq_client: String,
    /// Where takes are recorded: the session folder (default: the config folder's parent).
    #[serde(default)]
    pub record_dir: Option<String>,
    pub ccs: Ccs,
    /// The Heavy track's plugins before its Tuner Mute: once, for every instance.
    #[serde(default)]
    pub front: Vec<SlotCfg>,
    pub instances: Vec<InstanceCfg>,
    /// Who plays a retune below 0: TONE3000's shifter, or rigd's own (shift.rs, D122).
    #[serde(default)]
    pub downshift: Downshift,
    /// The Rig bus: compressor, volume, limiter.
    #[serde(default)]
    pub bus: Vec<SlotCfg>,
    /// The effects section after the amps (fx.rs). Absent: there is none.
    #[serde(default)]
    pub fx: Option<serde_json::Value>,
}

fn seq_client() -> String {
    "rigd".into()
}

impl Config {
    pub fn load(path: &Path) -> Result<Self> {
        let text = std::fs::read_to_string(path).with_context(|| format!("reading {}", path.display()))?;
        serde_json::from_str(&text).with_context(|| format!("parsing {}", path.display()))
    }

    /// The guitar ports to try, in order: `guitar_ports`, else the one `guitar_port` (older configs).
    pub fn guitar_candidates(&self) -> Vec<&str> {
        let mut out: Vec<&str> = vec![];
        for p in self.guitar_ports.iter().chain(std::iter::once(&self.guitar_port)) {
            if !p.is_empty() && !out.contains(&p.as_str()) {
                out.push(p);
            }
        }
        out
    }
}

// ---------------------------------------------------------------- MIDI -> controls

#[derive(Debug, Clone, PartialEq)]
pub struct Controls {
    pub selector: bool,
    pub tuner: bool,
    pub harmony: bool,
}

impl Default for Controls {
    fn default() -> Self {
        // The session's start: Selector off, tuner off, harmony off.
        Controls { selector: false, tuner: false, harmony: false }
    }
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Effect {
    /// Pass the message on to this instance's TONE3000.
    pub forward: bool,
    /// Switch one of this instance's tails: (index, on).
    pub tail: Option<(usize, bool)>,
    /// Set one of this instance's tails' wet/dry mix: (index, mix 0..1). GuitarMood's MIX knob (D90).
    pub tail_mix: Option<(usize, f32)>,
}

/// On an instance's tail channel, CC n (n < TAIL_MIX_CC) switches tail n and CC TAIL_MIX_CC + n sets its
/// mix, value / 127 (D90).
pub const TAIL_MIX_CC: u8 = 64;

impl Controls {
    /// One MIDI message as this instance sees it.
    pub fn handle(&mut self, msg: &[u8], ccs: &Ccs, channel: u8, tail_channel: u8) -> Effect {
        let mut fx = Effect { forward: false, tail: None, tail_mix: None };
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
                } else if cc == ccs.harmony && v > 0 {
                    self.harmony = !self.harmony; // SW7: Harmony In unlatched, any non-zero value flips it
                } else if Some(cc) == ccs.harmony_state {
                    self.harmony = v >= 64;
                }
            }
            if ch == tail_channel && cc < TAIL_MIX_CC {
                fx.tail = Some((cc as usize, v >= 64));
            } else if ch == tail_channel {
                fx.tail_mix = Some(((cc - TAIL_MIX_CC) as usize, v as f32 / 127.0));
            }
        }
        fx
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
/// (Qtractor bypasses it), and nothing is computed. A live mix (set_mix, D90) scales the kernel by
/// mix / its built mix and the dry by 1 - mix, gliding over one block.
pub struct Tail {
    l: FFTConvolver<f32>,
    r: FFTConvolver<f32>,
    /// The mix the kernel carries.
    built: f32,
    /// (dry, wet gain) now, and where they glide to.
    gains: (f32, f32),
    target: (f32, f32),
    pub on: bool,
    wet: Vec<f32>,
}

impl Tail {
    pub fn new(kernels: [&[f32]; 2], mix: f32, on: bool, block: usize, max_frames: usize) -> Result<Self> {
        let mut l = FFTConvolver::default();
        let mut r = FFTConvolver::default();
        l.init(block, kernels[0]).map_err(|e| anyhow::anyhow!("{e:?}"))?;
        r.init(block, kernels[1]).map_err(|e| anyhow::anyhow!("{e:?}"))?;
        let gains = ((1.0 - mix).max(0.0), 1.0);
        Ok(Tail { l, r, built: mix, gains, target: gains, on, wet: vec![0.0; max_frames] })
    }

    pub fn load(cfg: &TailCfg, block: usize, max_frames: usize) -> Result<Self> {
        let (chans, rate) = read_wav(Path::new(&cfg.file))?;
        anyhow::ensure!(rate == 48000, "{}: {} Hz, the rig runs at 48 kHz", cfg.file, rate);
        let k = [&chans[0][..], &chans[chans.len().min(2) - 1][..]];
        Self::new(k, cfg.mix, cfg.enabled, block, max_frames)
    }

    /// The wet/dry mix it plays now.
    #[cfg(test)]
    pub fn mix(&self) -> f32 {
        1.0 - self.target.0
    }

    /// A new wet/dry mix (0..1), live. A kernel built at mix 0 has nothing to scale: it stays dry.
    pub fn set_mix(&mut self, mix: f32) {
        let mix = mix.clamp(0.0, 1.0);
        if self.built <= 0.0 {
            return;
        }
        self.target = (1.0 - mix, mix / self.built);
        if !self.on {
            self.gains = self.target; // nothing to glide from
        }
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
        if n == 0 {
            return;
        }
        let ((d0, g0), (d1, g1)) = (self.gains, self.target);
        let (dd, dg) = ((d1 - d0) / n as f32, (g1 - g0) / n as f32);
        for (conv, buf) in [(&mut self.l, &mut *l), (&mut self.r, &mut *r)] {
            let wet = &mut self.wet[..n];
            if conv.process(buf, wet).is_err() {
                continue;
            }
            for (i, (s, w)) in buf.iter_mut().zip(wet.iter()).enumerate() {
                let k = (i + 1) as f32;
                *s = *s * (d0 + dd * k) + *w * (g0 + dg * k);
            }
        }
        self.gains = self.target;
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
        Ccs { control_channel: 0, select: 81, tuner_mute: 29, harmony: 25, harmony_state: Some(116) }
    }

    fn config(guitar: &str) -> Config {
        let text = format!(r#"{{"plugin": "x.clap", {guitar} "out_ports": ["a", "b"],
            "ccs": {{"control_channel": 0, "select": 81, "tuner_mute": 29, "harmony": 25}}, "instances": []}}"#);
        serde_json::from_str(&text).unwrap()
    }

    #[test]
    fn the_guitar_is_tried_raw_port_first_then_the_split() {
        let c = config(r#""guitar_port": "raw:capture_AUX1", "guitar_ports": ["raw:capture_AUX1", "split:capture_MONO"],"#);
        assert_eq!(c.guitar_candidates(), vec!["raw:capture_AUX1", "split:capture_MONO"]);
        let old = config(r#""guitar_port": "split:capture_MONO","#); // a config from before D97
        assert_eq!(old.guitar_candidates(), vec!["split:capture_MONO"]);
        assert_eq!(old.downshift, Downshift::Tone3000); // and before D122: nothing changes unasked
        assert_eq!(config(r#""guitar_port": "a", "downshift": "rigd","#).downshift, Downshift::Rigd);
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
        c.handle(&[0xB0, 25, 30], &ccs(), 2, 10); // unlatched: any non-zero value flips it
        assert!(c.input_open(Role::Harmony));
    }

    #[test]
    fn a_song_change_sets_the_harmony_whatever_it_was() {
        let mut c = Controls::default();
        c.handle(&[0xB0, 116, 0], &ccs(), 2, 10); // off already: stays off, never flips
        assert!(!c.input_open(Role::Harmony));
        c.handle(&[0xB0, 25, 127], &ccs(), 2, 10);
        c.handle(&[0xB0, 116, 0], &ccs(), 2, 10);
        assert!(!c.input_open(Role::Harmony));
        c.handle(&[0xB0, 116, 127], &ccs(), 2, 10);
        assert!(c.input_open(Role::Harmony));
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
        let fx = c.handle(&[0xB9, TAIL_MIX_CC + 3, 127], &ccs(), 1, 9);
        assert_eq!((fx.tail, fx.tail_mix), (None, Some((3, 1.0)))); // CC 64 + n: tail n's mix
        assert!(!c.handle(&[0xF8], &ccs(), 1, 9).forward); // clock and sysex aren't passed on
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
    fn a_tail_takes_a_live_mix_over_one_block() {
        let k = [0.5f32, 0.0, 0.0, 0.0]; // a kernel built at mix 0.25: wet = 0.5 * input
        let mut t = Tail::new([&k, &k], 0.25, true, 4, 8).unwrap();
        t.set_mix(0.5); // dry 0.75 -> 0.5, wet x1 -> x2
        assert!((t.mix() - 0.5).abs() < 1e-6);
        let mut l = vec![1.0f32; 4];
        t.process(&mut l, &mut vec![0.0; 4]);
        // sample i: dry glides 0.75 -> 0.5 and the wet gain 1 -> 2 across the block; the wet is 0.5 * input
        let want: Vec<f32> = (1..=4).map(|i| {
            let f = i as f32 / 4.0;
            (0.75 - 0.25 * f) + 0.5 * (1.0 + f)
        }).collect();
        assert!(l.iter().zip(&want).all(|(a, b)| (a - b).abs() < 1e-5), "{l:?} vs {want:?}");
        let mut l = vec![1.0f32; 4];
        t.process(&mut l, &mut vec![0.0; 4]);
        assert!(l.iter().all(|s| (s - 1.5).abs() < 1e-5), "{l:?}"); // settled: 0.5 dry + 2 * 0.5 wet
    }
}
