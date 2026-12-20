//! Pitch for rigd's ears (experiments D112): YIN as `guitar_match.yin` and `live_judge.yin_midi`
//! compute it, and GuitarMood's tuner estimator (`guitarmood/tuner.py` Estimator, D98), ported line
//! for line so the readings match the Python ones. Sums use numpy's pairwise order, so a mean here
//! is the same double numpy gets; only the FFTs (pocketfft against rustfft) differ, in the last bits.

use std::sync::Arc;

use realfft::num_complex::Complex;
use realfft::{ComplexToReal, RealFftPlanner, RealToComplex};

pub const F0_MIN: f64 = 55.0; // A1 (guitar_match)
pub const F0_MAX: f64 = 1100.0; // C#6

/// numpy's pairwise summation (np.sum / np.mean of a contiguous float64 array).
pub fn pairwise_sum(a: &[f64]) -> f64 {
    let n = a.len();
    if n < 8 {
        let mut res = 0.0;
        for &x in a {
            res += x;
        }
        res
    } else if n <= 128 {
        let mut r = [0.0f64; 8];
        r.copy_from_slice(&a[..8]);
        let mut i = 8;
        while i < n - n % 8 {
            for j in 0..8 {
                r[j] += a[i + j];
            }
            i += 8;
        }
        let mut res = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]));
        while i < n {
            res += a[i];
            i += 1;
        }
        res
    } else {
        let mut n2 = n / 2;
        n2 -= n2 % 8;
        pairwise_sum(&a[..n2]) + pairwise_sum(&a[n2..])
    }
}

pub fn mean(a: &[f64]) -> f64 {
    pairwise_sum(a) / a.len() as f64
}

/// Python's round(x, digits) for the values we print (ties to even, as Python rounds).
pub fn round_to(x: f64, digits: i32) -> f64 {
    let p = 10f64.powi(digits);
    (x * p).round_ties_even() / p
}

/// Which of the two Python YINs' operation order to follow (they differ only in rounding).
#[derive(Clone, Copy, PartialEq)]
pub enum Order {
    /// live_judge.yin_midi: d = sq[W] + sq[t + W] - sq[t] - 2 r
    Judge,
    /// guitar_match.yin (the tuner's): d = e0 + (sq[t + W] - sq[t]) - 2 r
    Tuner,
}

/// YIN's cumulative-mean-normalised difference on one window, with its scratch kept between calls.
pub struct Yin {
    planner: RealFftPlanner<f64>,
    a: Vec<f64>,
    b: Vec<f64>,
    fa: Vec<Complex<f64>>,
    fb: Vec<Complex<f64>>,
    r: Vec<f64>,
    sq: Vec<f64>,
    dn: Vec<f64>,
}

impl Default for Yin {
    fn default() -> Self {
        Yin { planner: RealFftPlanner::new(), a: vec![], b: vec![], fa: vec![], fb: vec![], r: vec![], sq: vec![], dn: vec![] }
    }
}

impl Yin {
    /// The period (samples, parabolic-interpolated) of the first dip under `threshold`, walked down to
    /// its floor, or None when no lag in A1..C#6 is that clear.
    pub fn tau(&mut self, x: &[f64], sr: f64, threshold: f64, order: Order) -> Option<f64> {
        let width = x.len();
        let w = width / 2;
        let tmax = ((sr / F0_MIN) as usize + 2).min(w);
        let tmin = (sr / F0_MAX) as usize;
        if (tmax as i64) - (tmin as i64) < 4 {
            return None;
        }
        let size = 2 * width;
        let fwd: Arc<dyn RealToComplex<f64>> = self.planner.plan_fft_forward(size);
        let inv: Arc<dyn ComplexToReal<f64>> = self.planner.plan_fft_inverse(size);
        self.a.clear();
        self.a.extend_from_slice(x);
        self.a.resize(size, 0.0);
        self.b.clear();
        self.b.extend_from_slice(&x[..w]);
        self.b.resize(size, 0.0);
        self.fa.resize(size / 2 + 1, Complex::default());
        self.fb.resize(size / 2 + 1, Complex::default());
        fwd.process(&mut self.a, &mut self.fa).ok()?;
        fwd.process(&mut self.b, &mut self.fb).ok()?;
        for (p, q) in self.fa.iter_mut().zip(&self.fb) {
            *p *= q.conj();
        }
        self.fa[0].im = 0.0;
        let last = self.fa.len() - 1;
        self.fa[last].im = 0.0;
        self.r.resize(size, 0.0);
        inv.process(&mut self.fa, &mut self.r).ok()?;
        let scale = 1.0 / size as f64; // numpy's irfft normalises
        self.sq.clear();
        self.sq.push(0.0);
        let mut acc = 0.0;
        for &v in x {
            acc += v * v; // np.cumsum: in order
            self.sq.push(acc);
        }
        let sq = &self.sq;
        self.dn.clear();
        self.dn.resize(tmax, 1.0);
        let mut cum = 0.0;
        for t in 1..tmax {
            let r = self.r[t] * scale;
            let d = match order {
                Order::Judge => sq[w] + sq[t + w] - sq[t] - 2.0 * r,
                Order::Tuner => sq[w] + (sq[t + w] - sq[t]) - 2.0 * r,
            }
            .max(0.0);
            cum += d;
            self.dn[t] = d / (cum / t as f64).max(1e-20);
        }
        let dn = &self.dn;
        let seg = &dn[tmin..tmax - 1];
        let mut t = seg.iter().position(|&v| v < threshold)?;
        while t + 1 < seg.len() && seg[t + 1] < seg[t] {
            t += 1; // down to the dip's floor
        }
        let tau = t + tmin;
        let (y0, y1, y2) = (dn[tau - 1], dn[tau], dn[tau + 1]);
        let den = y0 - 2.0 * y1 + y2;
        Some(tau as f64 + if den.abs() > 1e-12 { 0.5 * (y0 - y2) / den } else { 0.0 })
    }
}

// ---------------------------------------------------------------- the tuner (tuner.py's Estimator)

pub const TUNER_WINDOW: usize = 8192;
pub const TUNER_HOP: usize = 1024;
pub const TUNER_SHORT: usize = 4096;
const LONG_BELOW_HZ: f64 = 125.0;
const TUNER_GATE_DB: f64 = -60.0;
const TUNER_YIN_THRESHOLD: f64 = 0.15; // guitar_match.YIN_THRESHOLD

fn princarg(x: f64) -> f64 {
    let tau = 2.0 * std::f64::consts::PI;
    (x + std::f64::consts::PI).rem_euclid(tau) - std::f64::consts::PI
}

/// np.hanning(n): the symmetric Hann window.
fn hanning(n: usize) -> Vec<f64> {
    (0..n).map(|k| {
        let m = 1.0 - n as f64 + 2.0 * k as f64; // numpy: n in range(1 - M, M, 2)
        0.5 + 0.5 * (std::f64::consts::PI * m / (n as f64 - 1.0)).cos()
    }).collect()
}

/// One window size's spectrum, this hop's and the last.
struct Spectra {
    n: usize,
    win: Vec<f64>,
    fft: Arc<dyn RealToComplex<f64>>,
    input: Vec<f64>,
    spec: Vec<Complex<f64>>,
    prev: Vec<Complex<f64>>,
    /// No spectrum before this one yet (tuner.py's prev is None on the first hop).
    first: bool,
    started: bool,
}

impl Spectra {
    fn new(n: usize, planner: &mut RealFftPlanner<f64>) -> Self {
        Spectra { n, win: hanning(n), fft: planner.plan_fft_forward(n), input: vec![0.0; n], spec: vec![Complex::default(); n / 2 + 1],
                  prev: vec![Complex::default(); n / 2 + 1], first: true, started: false }
    }

    /// The new spectrum of the last n samples; the one before it moves to `prev`.
    fn step(&mut self, buf: &[f64]) {
        std::mem::swap(&mut self.spec, &mut self.prev);
        self.first = !self.started;
        self.started = true;
        let tail = &buf[buf.len() - self.n..];
        for ((o, x), w) in self.input.iter_mut().zip(tail).zip(&self.win) {
            *o = x * w;
        }
        let _ = self.fft.process(&mut self.input, &mut self.spec);
    }
}

/// The tuner's estimator: feed samples, get one (Hz or 0, level dBFS) per completed hop of 1024.
pub struct Tuner {
    sr: f64,
    buf: Vec<f64>,
    pending: Vec<f64>,
    short: Spectra,
    long: Spectra,
    yin: Yin,
    sq: Vec<f64>,
}

impl Tuner {
    pub fn new(sr: f64) -> Self {
        let mut planner = RealFftPlanner::new();
        Tuner {
            sr,
            buf: vec![0.0; TUNER_WINDOW],
            pending: Vec::with_capacity(4 * TUNER_HOP),
            short: Spectra::new(TUNER_SHORT, &mut planner),
            long: Spectra::new(TUNER_WINDOW, &mut planner),
            yin: Yin::default(),
            sq: vec![0.0; 2048],
        }
    }

    pub fn feed(&mut self, x: &[f32], out: &mut Vec<(f64, f64)>) {
        self.pending.extend(x.iter().map(|&v| v as f64));
        let mut used = 0;
        while self.pending.len() - used >= TUNER_HOP {
            self.buf.copy_within(TUNER_HOP.., 0);
            let n = self.buf.len();
            self.buf[n - TUNER_HOP..].copy_from_slice(&self.pending[used..used + TUNER_HOP]);
            used += TUNER_HOP;
            out.push(self.estimate());
        }
        self.pending.drain(..used);
    }

    fn yin_hz(&mut self, n: usize) -> f64 {
        let x = &self.buf[self.buf.len() - n..];
        match self.yin.tau(x, self.sr, TUNER_YIN_THRESHOLD, Order::Tuner) {
            Some(tau) => self.sr / tau,
            None => 0.0,
        }
    }

    fn estimate(&mut self) -> (f64, f64) {
        let tail = &self.buf[self.buf.len() - 2048..];
        for (s, v) in self.sq.iter_mut().zip(tail) {
            *s = v * v;
        }
        let level = 10.0 * (mean(&self.sq) + 1e-12).log10();
        self.short.step(&self.buf); // every hop: the next one's phase step needs them
        self.long.step(&self.buf);
        if level < TUNER_GATE_DB {
            return (0.0, level);
        }
        let mut f0 = self.yin_hz(TUNER_SHORT);
        let mut long = false;
        if f0 == 0.0 || f0 < LONG_BELOW_HZ {
            let f_long = self.yin_hz(TUNER_WINDOW);
            if f_long != 0.0 {
                f0 = f_long;
                long = true;
            }
        }
        let sp = if long { &self.long } else { &self.short };
        if f0 == 0.0 || sp.first {
            return (f0, level);
        }
        let (spec, prev, n) = (&sp.spec, &sp.prev, sp.n);
        let df = self.sr / n as f64;
        let mut best: Option<(usize, usize)> = None;
        let mut best_mag = 0.0;
        for k in 1..=3usize {
            let b = (k as f64 * f0 / df).round_ties_even() as i64;
            if b <= 1 || b >= spec.len() as i64 - 1 {
                continue;
            }
            let b = b as usize;
            let mut am = 0;
            for j in 1..3 {
                if spec[b - 1 + j].norm() > spec[b - 1 + am].norm() {
                    am = j; // np.argmax: the first of equal maxima
                }
            }
            let b = b - 1 + am;
            let mag = spec[b].norm();
            if mag > best_mag * if k == 1 { 1.0 } else { 1.6 } {
                best = Some((k, b));
                best_mag = mag;
            }
        }
        let Some((k, b)) = best else { return (f0, level) };
        let omega = 2.0 * std::f64::consts::PI * b as f64 / n as f64;
        let dphi = princarg(spec[b].arg() - prev[b].arg() - omega * TUNER_HOP as f64);
        let fk = (omega + dphi / TUNER_HOP as f64) * self.sr / (2.0 * std::f64::consts::PI);
        let refined = fk / k as f64;
        if (1200.0 * (refined / f0).log2()).abs() > 30.0 {
            return (f0, level); // the phase step wrapped or the note changed: keep YIN's
        }
        (refined, level)
    }
}
