//! What stands between the amp and the tails: the double and the modulation.

use super::dsp::*;
use super::params::*;

/// The double: a copy of the guitar 5-40 ms late, its pitch wandering a few cents, irregularly.
/// `side`: added left and taken from the right, so left + right is the dry guitar.
/// `wide`: a copy of its own on each side. Wider, but the mono sum combs.
pub struct Double {
    line: Line,
    lc: Filter,
    hc: Filter,
    wet: Lin,
    mode: usize,
    ms: f64,
    pos: [Slide; 2],
    phase: [f32; 3],
    cents: f32,
    live: bool,
    /// Samples until the line holds enough to be heard: before that its start would be a step.
    warm: usize,
}

const DRIFT_HZ: [f32; 3] = [0.17, 0.43, 0.71]; // no common period under 100 s
const DRIFT: [f32; 3] = [0.5, 0.3, 0.2];

impl Double {
    pub fn new() -> Self {
        Double {
            line: Line::new(8192), lc: Filter::new(Cut::Low, false), hc: Filter::new(Cut::High, false),
            wet: Lin::new(0.0), mode: 0, ms: 17.0, pos: [Slide::default(); 2], phase: [0.0, 0.31, 0.67], cents: 0.0, live: false, warm: 0,
        }
    }

    fn place(&self, side: usize) -> f64 {
        // The deepest bend of the drift is `cents`: a delay moving by v samples/sample detunes by v.
        let rate: f32 = DRIFT_HZ.iter().zip(DRIFT).map(|(f, a)| f * a).sum::<f32>() * std::f32::consts::TAU;
        let depth = (2f32.powf(self.cents / 1200.0) - 1.0) / rate * SR;
        let n: f32 = (0..3).map(|k| DRIFT[k] * sine(self.phase[k] + side as f32 * (0.37 + 0.2 * k as f32))).sum();
        let ms = if side == 0 { self.ms } else { self.ms * 1.37 }; // two copies never line up
        (ms * SR as f64 / 1000.0 + (depth * n) as f64).clamp(2.0, 8000.0)
    }

    pub fn run(&mut self, l: &mut [f32], r: &mut [f32], s: &Scene) {
        let mode = s[DBL_MODE] as usize;
        let want = if s[DBL_ON] > 0.5 && (mode == self.mode || !self.live) { gain(s[DBL_DB]) } else { 0.0 };
        // A mode change fades out, switches, and fades back in.
        self.wet.set(if self.live && self.warm == 0 { want } else { 0.0 });
        if want == 0.0 && self.wet.is(0.0) {
            self.live = false;
            return;
        }
        let n = l.len();
        for (p, f) in self.phase.iter_mut().zip(DRIFT_HZ) {
            *p = (*p + f * n as f32 / SR).fract();
        }
        if !self.live {
            self.live = true;
            self.mode = mode;
            self.line.clear();
            self.lc.start(s[DBL_LC], false);
            self.hc.start(s[DBL_HC], false);
            self.ms = s[DBL_MS] as f64;
            self.cents = s[DBL_CENTS];
            self.warm = 4000; // 83 ms, past the longest copy
            self.pos = [0, 1].map(|k| Slide { at: self.place(k), step: 0.0 });
        }
        self.lc.set(s[DBL_LC]);
        self.hc.set(s[DBL_HC]);
        self.ms += 0.01 * (s[DBL_MS] as f64 - self.ms);
        self.cents += 0.01 * (s[DBL_CENTS] - self.cents);
        self.warm = self.warm.saturating_sub(n);
        for k in 0..2 {
            let to = self.place(k);
            self.pos[k].to(to, n);
        }
        let side = self.mode == 0;
        let x = &mut [[0.0; 2]; CTRL][..n];
        for (x, (l, r)) in x.iter_mut().zip(l.iter().zip(r.iter())) {
            self.line.push(0.5 * (*l + *r));
            let a = self.line.read(self.pos[0].next() + 1.0);
            *x = [a, if side { a } else { self.line.read(self.pos[1].next() + 1.0) }];
        }
        self.lc.block_then(&mut self.hc, x);
        for ([a, b], (l, r)) in x.iter().zip(l.iter_mut().zip(r.iter_mut())) {
            let g = self.wet.next();
            if side {
                *l += g * a;
                *r -= g * a;
            } else {
                *l += g * a;
                *r += g * b;
            }
        }
    }
}

/// Chorus (five kinds), flanger and phaser, one at a time.
pub struct Mod {
    lines: [Line; 2],
    amt: Lin,
    mode: usize,
    live: bool,
    warm: usize,
    phase: f32,
    fast: f32,
    /// rate, depth, mix, feedback, width, on their way to the scene's.
    now: [f32; 5],
    voices: [Slide; 3],
    dry: Slide,
    wet: Slide,
    hc: Filter,
    ap: [[f32; 4]; 2],
    last: [f32; 2],
}

const PHASER: usize = 6;
const IDS: [usize; 5] = [MOD_RATE, MOD_DEPTH, MOD_MIX, MOD_FB, MOD_WIDTH];

impl Mod {
    pub fn new() -> Self {
        Mod {
            lines: [Line::new(2048), Line::new(2048)], amt: Lin::new(0.0), mode: 0, live: false, warm: 0, phase: 0.0, fast: 0.0,
            now: [0.0; 5], voices: [Slide::default(); 3], dry: Slide::default(), wet: Slide::default(),
            hc: Filter::new(Cut::High, false), ap: [[0.0; 4]; 2], last: [0.0; 2],
        }
    }

    /// Where the chunk ends: each voice's delay in samples (the phaser: its two coefficients).
    fn targets(&self) -> [f64; 3] {
        let [_, depth, _, _, width] = self.now;
        let p = self.phase;
        let ms = |base: f32, swing: f32| (((base + swing * depth) * SR / 1000.0) as f64).max(2.0);
        let q = p + 0.5 * width; // the right side's LFO, up to half a turn away
        match self.mode {
            0 => [ms(6.0, 3.0 * triangle(p)), ms(6.0, 3.0 * triangle(q)), 2.0],
            1 => [ms(8.0, 4.5 * sine(p)), ms(8.0, 4.5 * sine(q)), 2.0],
            2 => [2.0, ms(5.0, 2.5 * triangle(p)), 2.0],
            3 => [0.0, 1.0 / 3.0, 2.0 / 3.0].map(|o| ms(9.0, 3.0 * sine(p + o) + 0.35 * sine(self.fast + o))),
            4 => [ms(7.0, 1.5 * triangle(p)), ms(7.0, -1.5 * triangle(p)), 2.0],
            5 => {
                let sweep = |p: f32| ms(0.3, 6.0 * (0.5 + 0.5 * sine(p)).powi(2));
                [sweep(p), sweep(q), 2.0]
            }
            _ => {
                let g = |p: f32| {
                    let f = 700.0 * 2f32.powf(1.9 * depth * triangle(p)); // 190 Hz - 2.6 kHz at full depth
                    let t = (std::f32::consts::PI * f / SR).tan();
                    ((t - 1.0) / (t + 1.0)) as f64
                };
                [g(p), g(q), 0.0]
            }
        }
    }

    pub fn run(&mut self, l: &mut [f32], r: &mut [f32], s: &Scene) {
        let mode = s[MOD_MODE] as usize;
        let on = s[MOD_ON] > 0.5 && (mode == self.mode || !self.live);
        self.amt.set((on && self.live && self.warm == 0) as u8 as f32);
        if !on && self.amt.is(0.0) {
            self.live = false;
            return;
        }
        let n = l.len();
        let start = !self.live;
        for (v, id) in self.now.iter_mut().zip(IDS) {
            *v = if start { s[id] } else { *v + 0.05 * (s[id] - *v) };
        }
        self.warm = self.warm.saturating_sub(n);
        let dt = n as f32 / SR;
        self.phase = (self.phase + self.now[0] * dt).fract();
        self.fast = (self.fast + (self.now[0] * 7.3).min(7.0) * dt).fract();
        if start {
            self.live = true;
            self.mode = mode;
            self.warm = 1000; // 21 ms, past the longest voice
            self.lines.iter_mut().for_each(Line::clear);
            self.ap = [[0.0; 4]; 2];
            self.last = [0.0; 2];
            self.hc.start([7000.0, 5500.0, 8000.0, 9000.0, 8000.0, HC_OFF, HC_OFF][mode], false);
        }
        // Chorus: equal power, so the level holds as the mix turns. Flanger, phaser: equal voltage,
        // so their peaks stay at the dry level.
        let m = self.now[2];
        let (dry, wet) = if self.mode >= 5 { (1.0 - m, m) } else { ((m * std::f32::consts::FRAC_PI_2).cos(), (m * std::f32::consts::FRAC_PI_2).sin()) };
        let t = self.targets();
        if start {
            self.voices = t.map(|at| Slide { at, step: 0.0 });
            self.dry.at = dry as f64;
            self.wet.at = wet as f64;
        }
        for (v, t) in self.voices.iter_mut().zip(t) {
            v.to(t, n);
        }
        self.dry.to(dry as f64, n);
        self.wet.to(wet as f64, n);
        self.ap.iter_mut().for_each(settle);
        settle(&mut self.last);
        if self.mode < 5 {
            return self.chorus(l, r);
        }
        let fb = self.now[3];
        for (l, r) in l.iter_mut().zip(r.iter_mut()) {
            let x = [*l, *r];
            let [a, b] = [self.voices[0].next(), self.voices[1].next()];
            let (d, g) = (self.dry.next() as f32, self.wet.next() as f32);
            let y = if self.mode == PHASER {
                let k = [a as f32, b as f32];
                let mut y = [0.0; 2];
                for ch in 0..2 {
                    let mut v = x[ch] + fb * soft(self.last[ch], 2.0);
                    for z in &mut self.ap[ch] {
                        let o = k[ch] * v + *z;
                        *z = v - k[ch] * o;
                        v = o;
                    }
                    self.last[ch] = v;
                    y[ch] = d * x[ch] + g * v;
                }
                y
            } else {
                for ch in 0..2 {
                    self.lines[ch].push(x[ch] + fb * soft(self.last[ch], 2.0));
                }
                let [ll, lr] = &self.lines;
                let w = [ll.read(a), lr.read(b)]; // no high cut: it's off here
                self.last = w;
                [d * x[0] + g * w[0], d * x[1] + g * w[1]]
            };
            let k = self.amt.next();
            *l += k * (y[0] - x[0]);
            *r += k * (y[1] - x[1]);
        }
    }

    /// The five without feedback: the voices are read, cut and mixed a chunk at a time.
    fn chorus(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len();
        let (w, mids) = (&mut [[0.0; 2]; CTRL][..n], &mut [0.0; CTRL][..n]);
        for (i, (l, r)) in l.iter().zip(r.iter()).enumerate() {
            let [a, b, c] = [self.voices[0].next(), self.voices[1].next(), self.voices[2].next()];
            self.lines[0].push(*l);
            self.lines[1].push(*r);
            let [ll, lr] = &self.lines;
            w[i] = match self.mode {
                2 => [0.0, lr.read(b)],
                3 => {
                    mids[i] = 0.5 * (ll.read(b) + lr.read(b)) * 0.707;
                    [ll.read(a), lr.read(c)]
                }
                _ => [ll.read(a), lr.read(b)],
            };
        }
        self.hc.block(w);
        if self.mode < 2 {
            self.last = w[n - 1];
        }
        for (i, (l, r)) in l.iter_mut().zip(r.iter_mut()).enumerate() {
            let (x, w, mid) = ([*l, *r], w[i], mids[i]);
            let (d, g) = (self.dry.next() as f32, self.wet.next() as f32);
            let y = match self.mode {
                2 => [x[0], d * x[1] + g * w[1]], // the left speaker is the guitar itself
                // three voices left, centre and right; the centre 3 dB down in each
                3 => [d * x[0] + g * 0.816 * (w[0] + mid), d * x[1] + g * 0.816 * (w[1] + mid)],
                // each side hears its own voice and a little of the other's, inverted
                4 => [d * x[0] + g * (w[0] - 0.4 * w[1]), d * x[1] + g * (w[1] - 0.4 * w[0])],
                _ => [d * x[0] + g * w[0], d * x[1] + g * w[1]],
            };
            let k = self.amt.next();
            *l += k * (y[0] - x[0]);
            *r += k * (y[1] - x[1]);
        }
    }
}
