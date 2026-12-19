//! The live judge's onset detector in rigd (experiments D112): `live_judge.Detector` (D108) ported
//! line for line. coach.py's mel spectral flux made causal (N_FFT 2048, hop 256 at 48 kHz, 128 mel
//! bands to 11025 Hz, librosa's peak picking with its pre/post windows and wait, the 45 dB gate and
//! the -60 dBFS floor), and a YIN pitch on 10-70 ms after each onset. The same blocks in give the
//! same onsets out as the Python one; the tests in this file and experiments/d112 hold it to that.
//!
//! It runs on rigd's ears thread, never on an audio thread: it allocates as it likes.

use std::collections::VecDeque;
use std::sync::Arc;

use realfft::num_complex::Complex;
use realfft::{RealFftPlanner, RealToComplex};

use crate::pitch::{mean, round_to, Order, Yin};

const N_FFT: usize = 2048; // 42.7 ms (coach: 46.4 ms)
const HOP: i64 = 256; // 5.33 ms (coach: 5.80 ms)
const N_MELS: usize = 128;
const FMAX: f64 = 11025.0;
const ENV_SHIFT: f64 = 4.0 * 128.0 / 22050.0;
const TOP_DB: f64 = 80.0;
const DELTA: f64 = 0.10;
const PRE_AVG: f64 = 0.10;
const POST_AVG: f64 = 0.05;
const POST_MAX: i64 = 2;
const MIN_GAP: f64 = 0.030;
const GATE_DB: f64 = 45.0;
const FLOOR_DBFS: f64 = -60.0;
const NORM_S: f64 = 20.0;
const LOUD_S: f64 = 30.0;
const AFTER: f64 = 0.06;
pub const PITCH_A: f64 = 0.010;
pub const PITCH_Z: f64 = 0.070;
const YIN_THRESHOLD: f64 = 0.25;
const PITCH_MIN: f64 = 0.035;

const RING: usize = 1 << 18; // samples kept (5.5 s): the detector needs ~0.3 s behind the newest
const MASK: i64 = RING as i64 - 1;

/// One onset, as live_judge's: its sample index (coach's onset time), its pitch (midi, or None
/// unread), its level over the next 60 ms (dBFS) and its strength over the local mean.
#[derive(Clone, Debug, PartialEq)]
pub struct Onset {
    pub i: i64,
    pub midi: Option<f64>,
    pub db: f64,
    pub env: f64,
}

impl Onset {
    pub fn json(&self) -> serde_json::Value {
        serde_json::json!({"i": self.i, "midi": self.midi, "db": self.db, "env": self.env})
    }
}

fn hz_to_mel(f: f64) -> f64 {
    if f >= 1000.0 {
        15.0 + (f.max(1e-10) / 1000.0).ln() / (6.4f64.ln() / 27.0)
    } else {
        f / (200.0 / 3.0)
    }
}

fn mel_to_hz(m: f64) -> f64 {
    if m >= 15.0 {
        1000.0 * ((6.4f64.ln() / 27.0) * (m - 15.0)).exp()
    } else {
        m * (200.0 / 3.0)
    }
}

/// np.linspace(a, b, n): a + k * step, its last point exactly b.
fn linspace(a: f64, b: f64, n: usize) -> Vec<f64> {
    let step = (b - a) / (n - 1) as f64;
    let mut v: Vec<f64> = (0..n).map(|k| k as f64 * step + a).collect();
    v[n - 1] = b;
    v
}

/// librosa's default (Slaney) mel filterbank, kept sparse: per band, its first bin and weights.
fn mel_filters(sr: f64) -> Vec<(usize, Vec<f64>)> {
    let freqs = linspace(0.0, sr / 2.0, 1 + N_FFT / 2);
    let mel_f: Vec<f64> = linspace(hz_to_mel(0.0), hz_to_mel(FMAX), N_MELS + 2).into_iter().map(mel_to_hz).collect();
    let fdiff: Vec<f64> = mel_f.windows(2).map(|w| w[1] - w[0]).collect();
    (0..N_MELS).map(|m| {
        let enorm = 2.0 / (mel_f[m + 2] - mel_f[m]);
        let w: Vec<f64> = freqs.iter().map(|&f| {
            let lower = -(mel_f[m] - f) / fdiff[m];
            let upper = (mel_f[m + 2] - f) / fdiff[m + 1];
            0f64.max(lower.min(upper)) * enorm
        }).collect();
        let first = w.iter().position(|&v| v > 0.0).unwrap_or(0);
        let last = w.iter().rposition(|&v| v > 0.0).map(|k| k + 1).unwrap_or(first);
        (first, w[first..last].to_vec())
    }).collect()
}

/// np.percentile(v, q) (linear), sorting `v` in place.
fn percentile(v: &mut [f64], q: f64) -> f64 {
    v.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let idx = q / 100.0 * (v.len() - 1) as f64;
    let lo = idx.floor() as usize;
    let hi = (lo + 1).min(v.len() - 1);
    let t = idx - lo as f64;
    let (a, b) = (v[lo], v[hi]);
    let d = b - a;
    if t >= 0.5 { b - d * (1.0 - t) } else { a + d * t } // numpy's _lerp
}

pub struct Detector {
    sr: f64,
    mel: Vec<(usize, Vec<f64>)>,
    win: Vec<f64>,
    fft: Arc<dyn RealToComplex<f64>>,
    frame: Vec<f64>,
    windowed: Vec<f64>,
    spec: Vec<Complex<f64>>,
    power: Vec<f64>,
    batch: Vec<f64>,
    batch_rms: Vec<f64>,
    prev_db: Vec<f64>,
    has_prev: bool,
    diff: Vec<f64>,
    yin: Yin,
    ywin: Vec<f64>,
    pre_avg: i64,
    post_avg: i64,
    after: i64,
    norm_n: usize,
    loud_n: i64,
    speed: f64,
    wait: i64,
    pre_max: i64,
    ring: Vec<f32>,
    base: i64,
    processed: i64,
    k: i64,
    origin: i64,
    env: VecDeque<(i64, f64)>,
    rms: VecDeque<(i64, f64)>,
    hist: VecDeque<f64>,
    loud: VecDeque<(i64, f64)>,
    scale: f64,
    scale_at: i64,
    top: f64,
    last_peak: i64,
    next_pick: i64,
    pending: Vec<(i64, i64, f64, f64)>,
    sorted: Vec<f64>,
    vals: Vec<f64>,
    lvl: Vec<f64>,
}

impl Detector {
    pub fn new(sr: f64, speed: f64) -> Self {
        let fps = sr / HOP as f64;
        let mut planner = RealFftPlanner::<f64>::new();
        let mut d = Detector {
            sr,
            mel: mel_filters(sr),
            win: (0..N_FFT).map(|k| 0.5 - 0.5 * (2.0 * std::f64::consts::PI * k as f64 / N_FFT as f64).cos()).collect(),
            fft: planner.plan_fft_forward(N_FFT),
            frame: vec![0.0; N_FFT],
            windowed: vec![0.0; N_FFT],
            spec: vec![Complex::default(); N_FFT / 2 + 1],
            power: vec![0.0; N_FFT / 2 + 1],
            batch: vec![],
            batch_rms: vec![],
            prev_db: vec![0.0; N_MELS],
            has_prev: false,
            diff: vec![0.0; N_MELS],
            yin: Yin::default(),
            ywin: vec![],
            pre_avg: (PRE_AVG * fps) as i64,
            post_avg: (POST_AVG * fps) as i64 + 1,
            after: (AFTER * fps) as i64 + 1,
            norm_n: (NORM_S * fps) as usize,
            loud_n: (LOUD_S * fps) as i64,
            speed: 1.0,
            wait: 1,
            pre_max: 1,
            ring: vec![0.0; RING],
            base: 0,
            processed: 0,
            k: 0,
            origin: 0,
            env: VecDeque::new(),
            rms: VecDeque::new(),
            hist: VecDeque::new(),
            loud: VecDeque::new(),
            scale: 0.0,
            scale_at: -1_000_000_000,
            top: -200.0,
            last_peak: -1_000_000_000,
            next_pick: 1,
            pending: vec![],
            sorted: vec![],
            vals: vec![],
            lvl: vec![],
        };
        d.set_speed(speed);
        d.reset(0);
        d
    }

    /// The song's speed: the minimum gap between onsets is in song time (coach.DI_MIN_GAP).
    pub fn set_speed(&mut self, speed: f64) {
        self.speed = speed.max(0.25);
        self.wait = ((MIN_GAP / self.speed * self.sr / HOP as f64).round_ties_even() as i64).max(1);
        self.pre_max = (self.wait / 2).max(1);
    }

    /// Start again at sample `start` (a gap in the stream).
    pub fn reset(&mut self, start: i64) {
        self.base = start - (N_FFT / 2) as i64; // the centring pad, as librosa's stft
        for i in self.base..start {
            self.ring[(i & MASK) as usize] = 0.0;
        }
        self.processed = start;
        self.k = 0;
        self.origin = start;
        self.has_prev = false;
        self.env.clear();
        self.rms.clear();
        self.hist.clear();
        self.loud.clear();
        self.scale = 0.0;
        self.scale_at = -1_000_000_000;
        self.top = -200.0;
        self.last_peak = -1_000_000_000;
        self.next_pick = 1;
        self.pending.clear();
    }

    /// The next sample index the detector expects.
    pub fn processed(&self) -> i64 {
        self.processed
    }

    fn frame_time_index(&self, k: i64) -> i64 {
        self.origin + k * HOP + (ENV_SHIFT * self.sr).round_ties_even() as i64
    }

    /// Samples from `start`; the onsets decided by them go to `out`.
    pub fn feed(&mut self, start: i64, x: &[f32], out: &mut Vec<Onset>) {
        if start != self.processed {
            self.reset(start);
        }
        assert!(x.len() + 32768 < RING, "a block of {} samples is more than the detector keeps", x.len());
        for (j, &v) in x.iter().enumerate() {
            self.ring[((self.processed + j as i64) & MASK) as usize] = v;
        }
        self.processed += x.len() as i64;
        self.frames();
        self.pick();
        self.pitch(out);
        // keep what later frames and pitch windows still need
        let keep_from = (self.origin + self.k * HOP - (N_FFT / 2) as i64)
            .min(self.pending.iter().map(|p| p.1).min().unwrap_or(i64::MAX / 4) - (0.02 * self.sr) as i64)
            .min(self.processed - (0.25 * self.sr) as i64);
        if keep_from > self.base {
            self.base = keep_from;
        }
    }

    fn sample(&self, i: i64) -> f32 {
        self.ring[(i & MASK) as usize]
    }

    /// Every frame whose window is in: its mel flux and level.
    fn frames(&mut self) {
        let first = self.k;
        let last = (self.processed - (N_FFT / 2) as i64 - self.origin).div_euclid(HOP);
        if last < first {
            return;
        }
        let count = (last - first + 1) as usize;
        self.batch.clear();
        self.batch_rms.clear();
        let mut top = self.top;
        for kk in first..=last {
            let off = self.origin + kk * HOP - (N_FFT / 2) as i64;
            for t in 0..N_FFT {
                self.frame[t] = self.sample(off + t as i64) as f64;
            }
            for t in 0..N_FFT {
                self.windowed[t] = self.frame[t] * self.frame[t];
            }
            self.batch_rms.push(10.0 * (mean(&self.windowed) + 1e-18).log10());
            for t in 0..N_FFT {
                self.windowed[t] = self.frame[t] * self.win[t];
            }
            let _ = self.fft.process(&mut self.windowed, &mut self.spec);
            for (p, c) in self.power.iter_mut().zip(&self.spec) {
                let a = c.norm();
                *p = a * a; // np.abs(...) ** 2
            }
            for (start, w) in &self.mel {
                let s: f64 = w.iter().zip(&self.power[*start..]).map(|(a, b)| a * b).sum();
                let db = 10.0 * 1e-10f64.max(s).log10(); // power_to_db (ref 1)
                top = top.max(db);
                self.batch.push(db);
            }
        }
        self.top = top;
        let floor = self.top - TOP_DB;
        for v in &mut self.batch {
            *v = v.max(floor);
        }
        for j in 0..count {
            let kk = first + j as i64;
            let row = &self.batch[j * N_MELS..(j + 1) * N_MELS];
            let flux = if self.has_prev {
                for b in 0..N_MELS {
                    self.diff[b] = 0f64.max(row[b] - self.prev_db[b]);
                }
                mean(&self.diff)
            } else {
                0.0
            };
            self.prev_db.copy_from_slice(row);
            self.has_prev = true;
            let rms_db = self.batch_rms[j];
            self.env.push_back((kk, flux));
            self.hist.push_back(flux);
            if self.hist.len() > self.norm_n {
                self.hist.pop_front();
            }
            self.rms.push_back((kk, rms_db));
            while self.loud.back().is_some_and(|l| l.1 <= rms_db) {
                self.loud.pop_back();
            }
            self.loud.push_back((kk, rms_db));
            while self.loud.front().is_some_and(|l| l.0 < kk - self.loud_n) {
                self.loud.pop_front();
            }
        }
        self.k = last + 1;
        let horizon = self.k - self.pre_avg - self.post_avg - self.after - 8;
        while self.env.front().is_some_and(|e| e.0 < horizon) {
            self.env.pop_front();
        }
        while self.rms.front().is_some_and(|e| e.0 < horizon) {
            self.rms.pop_front();
        }
    }

    fn norm(&mut self) -> f64 {
        if self.k - self.scale_at >= 32 || self.scale <= 0.0 {
            self.sorted.clear();
            self.sorted.extend(self.hist.iter().copied());
            if self.sorted.is_empty() {
                self.sorted.push(0.0);
            }
            self.scale = percentile(&mut self.sorted, 98.0);
            self.scale_at = self.k;
        }
        self.scale
    }

    /// librosa.util.peak_pick on the normalised flux, as coach.notes_of calls it, for every frame
    /// whose look-ahead (post_avg, post_max, the gate's 60 ms) is in.
    fn pick(&mut self) {
        let Some(&(k0, _)) = self.env.front() else { return };
        self.vals.clear();
        self.vals.extend(self.env.iter().map(|e| e.1));
        self.lvl.clear();
        self.lvl.extend(self.rms.iter().map(|e| e.1));
        let r0 = self.rms.front().map(|e| e.0).unwrap_or(k0);
        let upto = self.k - 1 - self.post_avg.max(POST_MAX).max(self.after);
        let scale = self.norm();
        if scale <= 0.0 {
            self.next_pick = self.next_pick.max(upto + 1);
            return;
        }
        let loud = self.loud.front().map(|l| l.1).unwrap_or(-200.0);
        let len = self.vals.len() as i64;
        let slice = |v: &Vec<f64>, a: i64, b: i64| -> (usize, usize) { (a.max(0).min(len) as usize, b.max(0).min(v.len() as i64) as usize) };
        let mut n = self.next_pick.max(k0 + 1);
        while n <= upto {
            let j = n - k0;
            let v = self.vals[j as usize];
            n += 1;
            if v <= 0.0 {
                continue;
            }
            let (a, b) = slice(&self.vals, j - self.pre_max, j + POST_MAX);
            let mx = self.vals[a..b].iter().copied().fold(f64::NEG_INFINITY, f64::max);
            if v < mx {
                continue;
            }
            let (a, b) = slice(&self.vals, j - self.pre_avg, j + self.post_avg);
            let m = mean(&self.vals[a..b]);
            if v / scale < m / scale + DELTA {
                continue;
            }
            let peak = n - 1;
            if peak - self.last_peak <= self.wait {
                continue;
            }
            self.last_peak = peak; // librosa's wait counts every peak, gated or not
            let ai = peak - r0;
            let (la, lb) = if ai >= 0 { (ai, ai + self.after) } else { (0, self.after) };
            let lb = lb.min(self.lvl.len() as i64) as usize;
            let after = self.lvl[la as usize..lb].iter().copied().fold(f64::NEG_INFINITY, f64::max);
            if after <= loud - GATE_DB || after <= FLOOR_DBFS {
                continue;
            }
            let i = self.frame_time_index(peak);
            self.pending.push((peak, i, round_to((v - m) / scale, 3), round_to(after, 1)));
        }
        self.next_pick = self.next_pick.max(upto + 1);
    }

    /// Each pending onset once its pitch window is in.
    fn pitch(&mut self, out: &mut Vec<Onset>) {
        let a = (PITCH_A * self.sr) as i64;
        let z = (PITCH_Z * self.sr) as i64;
        let min = (PITCH_MIN * self.sr) as i64;
        let cut = (0.005 * self.sr) as i64;
        let pending = std::mem::take(&mut self.pending);
        let mut still = Vec::with_capacity(pending.len());
        for (k, &(n, i, env, db)) in pending.iter().enumerate() {
            let end = match pending.get(k + 1) {
                None => i + z,
                Some(nx) => (i + z).min((i + min).max(nx.1 - cut)),
            };
            if end > self.processed {
                still.push((n, i, env, db));
                continue;
            }
            let lo = (i + a).max(self.base);
            let hi = end;
            let midi = if hi > i + a - 0 && hi > lo {
                self.ywin.clear();
                for s in lo..hi {
                    let v = self.sample(s) as f64;
                    self.ywin.push(v);
                }
                let mut w = std::mem::take(&mut self.ywin);
                let tau = self.yin.tau(&w, self.sr, YIN_THRESHOLD, Order::Judge);
                w.clear();
                self.ywin = w;
                tau.map(|t| round_to(69.0 + 12.0 * (self.sr / t / 440.0).log2(), 2))
            } else {
                None
            };
            out.push(Onset { i, midi, db, env });
        }
        self.pending = still;
    }
}

/// Every onset of a signal fed `block` samples at a time, as the capture would: (onset, the sample
/// index fed when it came out). live_judge.onsets.
pub fn onsets(x: &[f32], sr: f64, speed: f64, block: usize) -> Vec<(Onset, usize)> {
    let mut det = Detector::new(sr, speed);
    let mut out = vec![];
    let mut got = vec![];
    for s in (0..x.len()).step_by(block) {
        let e = (s + block).min(x.len());
        got.clear();
        det.feed(s as i64, &x[s..e], &mut got);
        out.extend(got.drain(..).map(|o| (o, e)));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    const SR: f64 = 48000.0;

    /// A Karplus-Strong pluck (notes.synth's model, roughly): midi note at sample `at`.
    fn pluck(x: &mut [f32], at: usize, midi: f64, amp: f32, seed: &mut u64) {
        let f = 440.0 * 2f64.powf((midi - 69.0) / 12.0);
        let p = (SR / f).round() as usize;
        let mut line: Vec<f32> = (0..p).map(|_| {
            *seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((*seed >> 33) as f32 / (1u64 << 31) as f32 - 0.5) * 2.0 * amp
        }).collect();
        let mut k = 0;
        for i in at..(at + (SR * 0.6) as usize).min(x.len()) {
            let v = line[k % p];
            let nx = line[(k + 1) % p];
            line[k % p] = 0.996 * 0.5 * (v + nx);
            x[i] += v;
            k += 1;
        }
    }

    fn take(notes: &[(f64, f64)], len_s: f64) -> Vec<f32> {
        let mut x = vec![0f32; (len_s * SR) as usize];
        let mut seed = 7;
        for &(t, m) in notes {
            pluck(&mut x, (t * SR) as usize, m, 0.4, &mut seed);
        }
        x
    }

    #[test]
    fn every_pluck_is_found_with_its_pitch_class() {
        let notes: Vec<(f64, f64)> = (0..12).map(|k| (0.5 + 0.25 * k as f64, [40.0, 45.0, 50.0, 55.0, 59.0, 64.0][k % 6])).collect();
        let got = onsets(&take(&notes, 4.0), SR, 1.0, 512);
        for &(t, m) in &notes {
            let (o, fed) = got.iter().min_by(|a, b| ((a.0.i as f64 / SR - t).abs()).partial_cmp(&(b.0.i as f64 / SR - t).abs()).unwrap()).unwrap();
            assert!((o.i as f64 / SR - t).abs() < 0.03, "note at {t}: nearest onset {}", o.i as f64 / SR);
            if let Some(p) = o.midi {
                assert_eq!((p.round() as i64).rem_euclid(12), (m as i64).rem_euclid(12), "note at {t}");
            }
            assert!((*fed as i64 - o.i) as f64 / SR < 0.085, "decided within the pitch window and a block");
        }
    }

    #[test]
    fn the_low_b_reads_as_b() {
        let got = onsets(&take(&[(0.5, 35.0)], 2.0), SR, 1.0, 512);
        assert!(!got.is_empty());
        assert_eq!(got[0].0.midi.map(|m| (m.round() as i64).rem_euclid(12)), Some(11));
    }

    #[test]
    fn silence_and_a_noise_floor_give_no_onsets() {
        let mut seed = 1u64;
        let x: Vec<f32> = (0..(3.0 * SR) as usize).map(|_| {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((seed >> 33) as f32 / (1u64 << 31) as f32 - 0.5) * 2.0 * 10f32.powf(-75.0 / 20.0)
        }).collect();
        assert!(onsets(&x, SR, 1.0, 512).is_empty());
        assert!(onsets(&vec![0.0; 48000], SR, 1.0, 512).is_empty());
    }

    #[test]
    fn a_gap_in_the_stream_starts_again_and_block_size_does_not_move_an_onset() {
        let x = take(&[(0.5, 52.0), (1.0, 57.0)], 1.6);
        let a: Vec<i64> = onsets(&x, SR, 1.0, 512).iter().map(|o| o.0.i).collect();
        let b: Vec<i64> = onsets(&x, SR, 1.0, 256).iter().map(|o| o.0.i).collect();
        assert_eq!(a, b);
        let mut det = Detector::new(SR, 1.0);
        let mut out = vec![];
        for s in (0..x.len()).step_by(512) {
            det.feed(1_000_000 + s as i64, &x[s..(s + 512).min(x.len())], &mut out); // a later stream: one reset
        }
        assert_eq!(out.iter().map(|o| o.i - 1_000_000).collect::<Vec<_>>(), a);
    }

    #[test]
    fn mel_filters_are_librosas() {
        // librosa.filters.mel(sr=48000, n_fft=2048, n_mels=128, fmax=11025): band 0 is bins 1..2,
        // band 127 ends below 11025 Hz (bin 470)
        let m = mel_filters(SR);
        assert_eq!(m.len(), 128);
        assert_eq!(m[0].0, 1);
        let (s, w) = &m[127];
        assert!(s + w.len() <= 471);
    }
}
