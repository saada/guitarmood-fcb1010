//! rigd's own downshift (experiments D122): the guitar retuned -1..-12 semitones once, before the amps,
//! with every pick attack passed at once.
//!
//! A pitch shifter in the time domain is a delay line read slower than it is written. The read tap
//! falls behind and has to splice forward again, and an attack that comes while it's far behind is
//! late. TONE3000's shifter (MIT, github.com/tone-3000/tone3000-plugin, PitchShift.cpp) is one of
//! these, and its splice search (score = mismatch over the time a jump buys), its fade that stretches
//! as the match worsens and its level-keeping gains are used here. What's new:
//! - An attack always wins. TONE3000's detector is deaf while a splice fades (30-120 ms), so attacks
//!   landing there came 14-37 ms late. Here the tap goes to the attack at once, whatever is fading.
//! - The detector hears the whole cycle's input before the cycle's output is made, and finds where the
//!   attack began. An attack that starts and is heard inside one cycle comes out with no added delay;
//!   one heard only in the next cycle is late by the part of it that had already gone by.
//! - The tap may read right up to the newest sample: a slower tap only falls back from there.
//!
//! At 0 semitones the output is the input, bit for bit. Going to a shift starts at the live edge, and
//! both ways fade over 10 ms; between two shifts the pitch glides.

const RATE: f64 = 48000.0;
const RING: usize = 1 << 14;
const MASK: i64 = RING as i64 - 1;

/// The shifts it plays, in semitones: LOWEST..=-1.
pub const LOWEST: i32 = -12;

/// A retune split between the two shifters: (this one's, TONE3000's). Up, or deeper than an octave, is
/// TONE3000's.
pub fn split(st: i32) -> (i32, i32) {
    if (LOWEST..0).contains(&st) { (st, 0) } else { (0, st) }
}

const fn ms(x: f64) -> usize {
    (x * RATE / 1000.0) as usize
}

/// How far the tap may fall behind before it splices.
const DEEPEST: usize = ms(45.0);
/// The waveform compared when it looks for a splice.
const WINDOW: usize = ms(25.0);
const COARSE: usize = 4;
/// Closer than the deepest: past CLOSE it looks every LOOK for a jump that matches this well, so an
/// attack nothing heard finds the tap near.
const CLOSE: usize = ms(8.0);
const LOOK: usize = ms(10.0);
const SAME: f64 = 0.9995;
/// A splice's fade: short when the two taps match (ncc >= .95), long when they don't (<= .6).
const FADE: (f64, f64) = (50.0, 200.0);
/// The fade into an attack, done as the attack begins.
const ATTACK_FADE: usize = ms(1.5);
/// The nearest the tap reads to the newest sample: the interpolator's reach.
const EDGE: f64 = 3.0;
/// The glide of a new shift, and the fade back to the untouched guitar.
const GLIDE: usize = ms(10.0);

// The detector: 0.25 ms cells of two things a pick does and a ringing string doesn't. One is energy over
// 5 kHz. The other is what linear prediction can't foresee: a sum of ringing partials, a chord's
// too, predicts its own next sample, and a new excitation breaks that.
const CELL: usize = ms(0.25);
const CELLS: usize = 128;
/// An attack stands this far over the loudest cell of the ms before (power).
const RISE: f64 = 3.0;
const LOOKBACK: (usize, usize) = (8, 100); // cells: 2-25 ms, longer than the low B's period (16 ms)
/// It began where the level last sat under this much of that loudest cell.
const BEGAN: f64 = 1.5;
const ORDER: usize = 32;
const LEARN: usize = 2048; // samples the prediction is learned from
const RELEARN: usize = 512;
const REFRACTORY: usize = ms(12.0);
const FLOOR: [f64; 2] = [1e-9, 1e-9]; // -90 dBFS

#[derive(Clone, Copy)]
struct Fade {
    /// The tap fading in.
    to: f64,
    at: f64,
    step: f64,
    ncc: f32,
}

/// One feature's cells, and whether the newest stand out.
struct Cells {
    sum: f64,
    cells: [f64; CELLS],
    n: usize,
}

impl Cells {
    fn new() -> Self {
        Cells { sum: 0.0, cells: [0.0; CELLS], n: 0 }
    }

    /// The cell just filled. -> how many cells ago an attack began, when one stands out.
    fn close(&mut self, floor: f64) -> Option<usize> {
        self.cells[self.n % CELLS] = self.sum / CELL as f64;
        self.sum = 0.0;
        self.n += 1;
        let back = |k: usize| if k < self.n { self.cells[(self.n - 1 - k) % CELLS] } else { 0.0 };
        let now = 0.5 * (back(0) + back(1));
        let before = (LOOKBACK.0..LOOKBACK.1).fold(floor, |m, k| m.max(back(k)));
        (now >= RISE * before).then(|| (0..LOOKBACK.0).find(|&k| back(k) < BEGAN * before).unwrap_or(LOOKBACK.0))
    }
}

struct Detector {
    /// Two high-pass biquads (4th-order Butterworth, 5 kHz).
    z: [[f64; 2]; 2],
    bright: Cells,
    new: Cells,
    coef: [f32; ORDER],
    learned: i64,
    fill: usize,
    last: i64,
    hann: Vec<f32>,
    seg: Vec<f32>,
}

impl Detector {
    fn new() -> Self {
        let hann = (0..LEARN).map(|i| (0.5 - 0.5 * (2.0 * std::f64::consts::PI * i as f64 / LEARN as f64).cos()) as f32).collect();
        Detector { z: [[0.0; 2]; 2], bright: Cells::new(), new: Cells::new(), coef: [0.0; ORDER], learned: -(1 << 40), fill: 0,
                   last: -(1 << 40), hann, seg: vec![0.0; LEARN] }
    }

    /// Learn the prediction from the `LEARN` samples in `x` (Levinson-Durbin on their autocorrelation).
    fn learn(&mut self, x: &[f32]) {
        for ((s, v), w) in self.seg.iter_mut().zip(x).zip(&self.hann) {
            *s = v * w;
        }
        let mut r = [0f64; ORDER + 1];
        for (k, r) in r.iter_mut().enumerate() {
            let mut acc = [0f32; 8];
            for (a, b) in self.seg[k..].chunks_exact(8).zip(self.seg.chunks_exact(8)) {
                for j in 0..8 {
                    acc[j] += a[j] * b[j];
                }
            }
            *r = acc.iter().map(|&v| v as f64).sum();
        }
        r[0] = r[0] * 1.0001 + 1e-9;
        let (mut a, mut e) = ([0f64; ORDER], r[0]);
        for i in 0..ORDER {
            let k = (r[i + 1] - (0..i).map(|j| a[j] * r[i - j]).sum::<f64>()) / e;
            let b = a;
            for j in 0..i {
                a[j] -= k * b[i - 1 - j];
            }
            a[i] = k;
            e *= 1.0 - k * k;
        }
        for (c, a) in self.coef.iter_mut().zip(a.iter().rev()) {
            *c = *a as f32; // oldest sample first
        }
    }

    /// One sample, the `t`th, and the ORDER before it. -> where an attack began, when one is heard.
    fn step(&mut self, x: f32, past: &[f32], t: i64) -> Option<i64> {
        // (b, a1, a2) of each section
        const HP: [(f64, f64, f64); 2] = [(0.417_372, -1.015_542_8, 0.280_063_7), (1.0, -1.286_905_4, 0.622_108_8)];
        let mut y = x as f64;
        for ((b, a1, a2), z) in HP.iter().zip(&mut self.z) {
            let o = b * y + z[0];
            *z = [-2.0 * b * y - a1 * o + z[1], b * y - a2 * o];
            y = o;
        }
        if !y.is_finite() {
            (self.z, y) = ([[0.0; 2]; 2], 0.0); // a bad sample must not deafen it for good
        }
        self.bright.sum += y * y;
        let mut acc = [0f32; 8];
        for (a, b) in self.coef.chunks_exact(8).zip(past.chunks_exact(8)) {
            for j in 0..8 {
                acc[j] += a[j] * b[j];
            }
        }
        let e = (x - acc.iter().sum::<f32>()) as f64;
        self.new.sum += e * e;
        self.fill += 1;
        if self.fill < CELL {
            return None;
        }
        self.fill = 0;
        let (a, b) = (self.bright.close(FLOOR[0]), self.new.close(FLOOR[1]));
        let k = a.max(b)?;
        if t - self.last < REFRACTORY as i64 {
            return None;
        }
        self.last = t;
        Some(t + 1 - (k * CELL) as i64)
    }
}

/// The shifter for the front's stereo pair (the same taps on both).
pub struct Shift {
    rings: [Vec<f32>; 2],
    /// The guitar's mean, written twice so any window of it is contiguous.
    control: Vec<f32>,
    /// The next sample's number.
    now: i64,
    det: Detector,
    /// Attacks heard in this block: where each began.
    attacks: Vec<i64>,
    semitones: i32,
    ratio: f64,
    target: f64,
    tap: f64,
    fade: Option<Fade>,
    /// The attack's own fade: the tap it goes to, over whatever played before.
    attack: Option<Fade>,
    /// How much of the shifter is heard: below 1 only on the way from and to the untouched guitar.
    wet: f64,
    /// When to look for a close jump next.
    look: i64,
    on: bool,
}

impl Default for Shift {
    fn default() -> Self {
        Self::new()
    }
}

impl Shift {
    pub fn new() -> Self {
        Shift {
            rings: [vec![0.0; RING], vec![0.0; RING]], control: vec![0.0; 2 * RING], now: RING as i64, det: Detector::new(),
            attacks: Vec::with_capacity(64), semitones: 0, ratio: 1.0, target: 1.0, tap: 0.0, fade: None, attack: None,
            wet: 1.0, look: 0, on: false,
        }
    }

    /// Shift by `st` from the next block: LOWEST..=-1, or 0 for the guitar as it is.
    pub fn set(&mut self, st: i32) {
        let st = st.clamp(LOWEST, 0);
        if st == self.semitones {
            return;
        }
        self.semitones = st;
        if st == 0 {
            return; // process fades back to the guitar
        }
        self.target = 2f64.powf(st as f64 / 12.0);
        if !self.on {
            (self.on, self.tap, self.ratio) = (true, self.now as f64 - EDGE, 1.0); // at the live edge
            (self.fade, self.attack, self.wet) = (None, None, 0.0);
        }
    }

    #[inline]
    fn read(ring: &[f32], pos: f64) -> f32 {
        let i = pos.floor();
        let t = (pos - i) as f32;
        let i = i as i64;
        let at = |k: i64| ring[((i + k) & MASK) as usize];
        let (xm, x0, x1, x2) = (at(-1), at(0), at(1), at(2));
        let c = 0.5 * (x1 - xm);
        let v = x0 - x1;
        let w = c + v;
        let a = w + v + 0.5 * (x2 - x0);
        ((a * t - (w + a)) * t + c) * t + x0
    }

    /// `len` control samples ending with sample `end`.
    fn window(&self, end: i64, len: usize) -> &[f32] {
        let e = (end & MASK) as usize + RING + 1;
        &self.control[e - len..e]
    }

    fn ncc(x: &[f32], y: &[f32]) -> f64 {
        let (mut xy, mut xx, mut yy) = ([0f32; 8], [0f32; 8], [0f32; 8]);
        for (a, b) in x.chunks_exact(8).zip(y.chunks_exact(8)) {
            for k in 0..8 {
                xy[k] += a[k] * b[k];
                xx[k] += a[k] * a[k];
                yy[k] += b[k] * b[k];
            }
        }
        let s = |v: [f32; 8]| v.iter().map(|&q| q as f64).sum::<f64>();
        s(xy) / ((s(xx) * s(yy)).sqrt() + 1e-9)
    }

    /// The best jump forward from `tap`, which must land between `near` and `far` samples behind `head`.
    fn splice(&self, tap: f64, head: i64, near: usize, far: usize) -> (f64, f64) {
        let from = tap.floor() as i64;
        let x = self.window(from, WINDOW);
        let score = |d: usize| {
            let to = head - d as i64;
            let n = Self::ncc(x, self.window(to, WINDOW));
            ((1.0 - n) / (to - from).max(1) as f64, n, d)
        };
        let best = |a: (f64, f64, usize), b: (f64, f64, usize)| if b.0 < a.0 { b } else { a };
        let c = (near..=far).step_by(COARSE).map(score).fold((f64::MAX, 0.0, near), best);
        let c = (c.2.saturating_sub(COARSE - 1).max(near)..=(c.2 + COARSE - 1).min(far)).map(score).fold(c, best);
        (tap + ((head - c.2 as i64) - from) as f64, c.1)
    }

    /// In place, a block of up to RING / 4 frames.
    pub fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len().min(r.len());
        let start = self.now;
        self.attacks.clear();
        for i in 0..n {
            let t = start + i as i64;
            let at = (t & MASK) as usize;
            (self.rings[0][at], self.rings[1][at]) = (l[i], r[i]);
            let m = 0.5 * (l[i] + r[i]);
            (self.control[at], self.control[at + RING]) = (m, m);
            if t - self.det.learned >= RELEARN as i64 {
                self.det.learned = t;
                let e = ((t - 1) & MASK) as usize + RING + 1;
                self.det.learn(&self.control[e - LEARN..e]);
            }
            let e = ((t - 1) & MASK) as usize + RING + 1;
            if let Some(s) = self.det.step(m, &self.control[e - ORDER..e], t) {
                if self.attacks.len() < self.attacks.capacity() {
                    self.attacks.push(s);
                }
            }
        }
        self.now = start + n as i64;
        if !self.on {
            return;
        }
        let newest = self.now as f64 - EDGE; // no tap reads past here
        let mut next = 0;
        for i in 0..n {
            let t = start + i as i64;
            let left = self.target - self.ratio;
            self.ratio = if left.abs() < 1e-6 { self.target } else { self.ratio + left * 4.0 / GLIDE as f64 };
            // An attack: be there as it begins, the fade done.
            if let Some(&s) = self.attacks.get(next) {
                if t >= s - ATTACK_FADE as i64 {
                    next += 1;
                    // read sample s at time s when that's still ahead, else as soon as the fade is done
                    let lead = (s - t).max(0) as f64;
                    let to = s as f64 - EDGE - self.ratio * lead;
                    let len = lead.max(ATTACK_FADE as f64 / 3.0);
                    if to > self.tap + 4.0 {
                        self.attack = Some(Fade { to, at: 0.0, step: 1.0 / len, ncc: 0.0 });
                    }
                }
            }
            let behind = t as f64 - self.tap;
            let due = behind >= DEEPEST as f64;
            if self.fade.is_none() && self.attack.is_none() && (due || t >= self.look && behind >= CLOSE as f64) {
                self.look = t + LOOK as i64;
                let far = if due { DEEPEST - ms(2.0) } else { behind as usize - ms(2.0) };
                let (to, ncc) = self.splice(self.tap, t, EDGE as usize + 1, far);
                if due || ncc >= SAME {
                    let q = ((0.95 - ncc) / 0.35).clamp(0.0, 1.0);
                    let room = (DEEPEST as f64 - (t as f64 - to)) / (1.0 - self.ratio).max(1e-3);
                    let len = ((FADE.0 + q * (FADE.1 - FADE.0)) * RATE / 1000.0).min(room).max(ms(2.0) as f64);
                    self.fade = Some(Fade { to, at: 0.0, step: 1.0 / len, ncc: ncc.clamp(0.0, 1.0) as f32 });
                }
            }
            let gains = |f: &Fade| {
                let b = 0.5 - 0.5 * (std::f64::consts::PI * f.at.min(1.0)).cos() as f32;
                let a = 1.0 - b;
                let k = 1.0 / (a * a + b * b + 2.0 * a * b * f.ncc).sqrt();
                (a * k, b * k)
            };
            let (fade, attack) = (self.fade.map(|f| (f.to, gains(&f))), self.attack.map(|f| (f.to, gains(&f))));
            for (ring, out) in self.rings.iter().zip([&mut *l, &mut *r]) {
                let mut y = Self::read(ring, self.tap.min(newest));
                if let Some((to, (a, b))) = fade {
                    y = y * a + b * Self::read(ring, to.min(newest));
                }
                if let Some((to, (a, b))) = attack {
                    y = y * a + b * Self::read(ring, to.min(newest));
                }
                if self.wet < 1.0 {
                    y = out[i] + (y - out[i]) * (0.5 - 0.5 * (std::f64::consts::PI * self.wet).cos() as f32);
                }
                out[i] = y;
            }
            self.tap += self.ratio;
            if let Some(f) = &mut self.fade {
                f.to += self.ratio;
                f.at += f.step;
                if f.at >= 1.0 {
                    self.tap = f.to;
                    self.fade = None;
                }
            }
            if let Some(f) = &mut self.attack {
                f.to += self.ratio;
                f.at += f.step;
                if f.at >= 1.0 {
                    self.tap = f.to;
                    (self.attack, self.fade) = (None, None);
                }
            }
            let to = if self.semitones == 0 { -1.0 } else { 1.0 };
            self.wet = (self.wet + to / GLIDE as f64).min(1.0);
            if self.wet <= 0.0 && self.semitones == 0 {
                self.on = false;
                break; // the rest of the block is the guitar already
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::f64::consts::PI;

    fn run(x: &[f32], block: usize, mut at: impl FnMut(usize, &mut Shift)) -> Vec<f32> {
        let (mut s, mut y) = (Shift::new(), x.to_vec());
        for (i, l) in y.chunks_mut(block).enumerate() {
            at(i * block, &mut s);
            let mut r = l.to_vec();
            s.process(l, &mut r);
            assert!(l.iter().zip(&r).all(|(a, b)| a.to_bits() == b.to_bits()), "both channels alike");
        }
        y
    }

    fn sine(hz: f64, n: usize) -> Vec<f32> {
        (0..n).map(|i| (0.3 * (2.0 * PI * hz * i as f64 / RATE).sin()) as f32).collect()
    }

    /// Frequency from the upward zero crossings.
    fn hz(x: &[f32]) -> f64 {
        let up: Vec<f64> = (1..x.len()).filter(|&i| x[i - 1] < 0.0 && x[i] >= 0.0)
            .map(|i| i as f64 - (x[i] / (x[i] - x[i - 1])) as f64).collect();
        (up.len() - 1) as f64 * RATE / (up[up.len() - 1] - up[0])
    }

    /// Notes every `every` samples, each a few partials and 2 ms of pick noise. -> (sound, where they start)
    fn plucks(count: usize, every: usize) -> (Vec<f32>, Vec<usize>) {
        let (mut x, mut at, mut seed) = (vec![0.0f32; (count + 1) * every], vec![], 1u32);
        for k in 0..count {
            let (a, f) = ((k + 1) * every - every / 2 + 37 * k, [61.74, 82.41, 110.0, 146.83, 196.0][k % 5]);
            at.push(a);
            let end = (a + every + 37).min(x.len());
            for (i, s) in x[a..end].iter_mut().enumerate() {
                let t = i as f64 / RATE;
                *s = (1..12).map(|h| (2.0 * PI * f * h as f64 * t).sin() * (-t * (2.0 + h as f64)).exp() * 0.1 / h as f64).sum::<f64>() as f32;
                if i < 96 {
                    seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
                    *s += 0.1 * ((seed >> 8) as f32 / (1 << 23) as f32 - 1.0);
                }
            }
        }
        (x, at)
    }

    /// Where the pick noise (second difference, 0.25 ms) stands up in y[a..b], every burst 5 ms apart.
    fn picks(y: &[f32], a: usize, b: usize) -> Vec<usize> {
        let mut out: Vec<usize> = vec![];
        for i in (a.max(2)..b.min(y.len() - 12)).step_by(3) {
            let e = (i..i + 12).map(|j| (y[j] - 2.0 * y[j - 1] + y[j - 2]).powi(2)).sum::<f32>() / 12.0;
            if e > 0.001 {
                if out.last().is_none_or(|&l| i - l > 240) {
                    out.push(i);
                } else {
                    *out.last_mut().unwrap() = out[out.len() - 1].min(i);
                }
            }
        }
        out
    }

    #[test]
    fn no_shift_is_the_guitar_bit_for_bit() {
        let (x, _) = plucks(6, 9000);
        assert_eq!(run(&x, 512, |_, _| ()), x);
    }

    #[test]
    fn it_plays_the_pitch_asked_for() {
        for st in [-1, -2, -4, -5, -12] {
            let y = run(&sine(220.0, 96_000), 512, |_, s| s.set(st));
            let cents = 1200.0 * (hz(&y[24_000..]) / (220.0 * 2f64.powf(st as f64 / 12.0))).log2();
            assert!(cents.abs() < 1.0, "{st} st: {cents:.2} cents off");
        }
    }

    #[test]
    fn every_attack_comes_out_once_and_on_time() {
        for (every, block) in [(14_000, 512), (5_500, 512), (3_600, 512), (5_500, 256), (5_500, 1024), (5_500, 64)] {
            let (x, at) = plucks(40, every);
            for st in [-1, -4, -7] {
                let y = run(&x, block, |_, s| s.set(st));
                for &a in &at {
                    let got = picks(&y, a - 200, a + every - 400);
                    assert_eq!(got.len(), 1, "{st} st, every {every}, block {block}: note at {a} came out at {got:?}");
                    let late = (got[0] as f64 - a as f64) / 48.0;
                    assert!((-1.0..3.0).contains(&late), "{st} st, every {every}, block {block}: {late:.1} ms late");
                }
            }
        }
    }

    #[test]
    fn a_new_shift_never_clicks_and_off_is_the_guitar_again() {
        let x = sine(196.0, 144_000);
        let steepest = |v: &[f32]| v.windows(3).map(|w| (w[2] - 2.0 * w[1] + w[0]).abs()).fold(0.0, f32::max);
        for block in [512, 128] {
            let y = run(&x, block, |i, s| match i / 24_000 {
                0 => s.set(0),
                1 => s.set(-4),
                2 => s.set(-12),
                3 => s.set(-1),
                4 if i % 24_000 > 200 => s.set(-4), // back on inside the fade out
                _ => s.set(0),
            });
            // turning round inside a fade bends the wave (0.0013); a cut between two taps would be up to 0.3
            assert!(steepest(&y) < 0.002, "block {block}: {}", steepest(&y));
            assert_eq!(y[125_000..], x[125_000..]);
        }
    }

    #[test]
    fn a_bad_sample_passes_and_the_shift_goes_on() {
        let (mut x, at) = plucks(12, 9000);
        x[at[2] + 3000] = f32::NAN;
        let y = run(&x, 512, |_, s| s.set(-4));
        assert!(y[at[5]..].iter().all(|v| v.is_finite()));
        for &a in &at[5..] {
            assert_eq!(picks(&y, a - 200, a + 8000).len(), 1);
        }
    }

    #[test]
    fn downshifts_are_ours_and_the_rest_tone3000s() {
        assert_eq!([-13, -12, -4, -1, 0, 1, 12].map(split), [(0, -13), (-12, 0), (-4, 0), (-1, 0), (0, 0), (0, 1), (0, 12)]);
    }
}
