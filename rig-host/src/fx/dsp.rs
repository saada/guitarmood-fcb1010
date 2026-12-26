//! The small parts the effects share: a click-free value, a delay line, one cut filter, an LFO.

pub const SR: f32 = 48000.0;
/// Coefficients, LFOs and glides move once per this many samples, and are interpolated between.
pub const CTRL: usize = 32;
/// A switch or a level step takes this long (20 ms).
pub const FADE: u32 = 960;
/// Smaller than this is written as 0, so a tail ends in exact silence.
pub const TINY: f32 = 1e-9;

/// A value that goes to its target in a straight line, and is then exactly its target.
#[derive(Debug, Clone, Copy)]
pub struct Lin {
    pub v: f32,
    pub to: f32,
    step: f32,
    left: u32,
}

impl Lin {
    pub fn new(v: f32) -> Self {
        Lin { v, to: v, step: 0.0, left: 0 }
    }

    pub fn set(&mut self, to: f32) {
        self.set_in(to, FADE);
    }

    pub fn set_in(&mut self, to: f32, samples: u32) {
        if to != self.to {
            self.to = to;
            self.left = samples;
            self.step = (to - self.v) / samples as f32;
        }
    }

    pub fn snap(&mut self, v: f32) {
        *self = Lin::new(v);
    }

    #[inline(always)]
    pub fn next(&mut self) -> f32 {
        if self.left > 0 {
            self.left -= 1;
            self.v = if self.left == 0 { self.to } else { self.v + self.step };
        }
        self.v
    }

    pub fn is(&self, v: f32) -> bool {
        self.left == 0 && self.v == v
    }
}

/// A delay line. `clear` is O(1): what was written before it reads as silence.
pub struct Line {
    buf: Box<[f32]>,
    w: usize,
    filled: usize,
}

impl Line {
    /// `len`: a power of two.
    pub fn new(len: usize) -> Self {
        assert!(len.is_power_of_two());
        Line { buf: vec![0.0; len].into(), w: 0, filled: 0 }
    }

    pub fn clear(&mut self) {
        self.filled = 0;
    }

    #[inline(always)]
    pub fn push(&mut self, x: f32) {
        let mask = self.buf.len() - 1;
        self.buf[self.w & mask] = x;
        self.w = (self.w + 1) & mask;
        self.filled = (self.filled + 1).min(mask);
    }

    /// The sample written `d` pushes ago (1 = the last one).
    #[inline(always)]
    pub fn at(&self, d: usize) -> f32 {
        if d > self.filled { 0.0 } else { self.buf[self.w.wrapping_sub(d) & (self.buf.len() - 1)] }
    }

    /// Between samples: a 4-point cubic (Hermite), exact at whole samples. `d` >= 2.
    #[inline(always)]
    pub fn read(&self, d: f64) -> f32 {
        self.read_after(d, 0)
    }

    /// What `read(d)` will be once `k` more samples are in. They aren't needed for it: `d` >= `k` + 2.
    #[inline(always)]
    pub fn read_after(&self, d: f64, k: usize) -> f32 {
        let i = d as usize;
        let f = (d - i as f64) as f32;
        let i = i - k;
        let y1 = self.at(i);
        if f == 0.0 {
            return y1;
        }
        let (y0, y2, y3) = (self.at(i - 1), self.at(i + 1), self.at(i + 2));
        let c1 = 0.5 * (y2 - y0);
        let c2 = y0 - 2.5 * y1 + 2.0 * y2 - 0.5 * y3;
        let c3 = 0.5 * (y3 - y0) + 1.5 * (y1 - y2);
        ((c3 * f + c2) * f + c1) * f + y1
    }
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Cut {
    Low,
    High,
}

/// The cut the effects use: this file's, or the same one in Blood with `--features blood` (fx/blood.rs, D126).
#[cfg(not(feature = "blood"))]
pub type Filter = RustFilter;
#[cfg(feature = "blood")]
pub type Filter = super::blood::Filter;

/// A stereo low or high cut, 6 or 12 dB/oct (TPT, so its frequency can move), that fades in and
/// out: off is the signal itself, bit for bit.
#[derive(Debug, Clone)]
#[cfg_attr(all(feature = "blood", not(test)), allow(dead_code))]
pub struct RustFilter {
    cut: Cut,
    two: bool,
    f: f32,
    to: f32,
    g: f32,
    amt: Lin,
    z: [[f32; 2]; 2],
}

#[cfg_attr(feature = "blood", allow(dead_code))]
impl RustFilter {
    pub fn new(cut: Cut, two: bool) -> Self {
        RustFilter { cut, two, f: 1000.0, to: 1000.0, g: 0.0, amt: Lin::new(0.0), z: [[0.0; 2]; 2] }
    }

    fn off(&self, hz: f32) -> bool {
        match self.cut {
            Cut::Low => hz <= super::params::LC_OFF,
            Cut::High => hz >= super::params::HC_OFF,
        }
    }

    pub fn set(&mut self, hz: f32) {
        if self.off(hz) {
            self.amt.set(0.0);
            return;
        }
        if self.amt.is(0.0) {
            self.z = [[0.0; 2]; 2];
            self.tune(hz); // nothing to glide from
        }
        self.to = hz;
        self.amt.set(1.0);
    }

    /// Set at once, history cleared (a voice that starts).
    pub fn start(&mut self, hz: f32, two: bool) {
        self.two = two;
        self.z = [[0.0; 2]; 2];
        let off = self.off(hz);
        if !off {
            self.tune(hz);
            self.to = hz;
        }
        self.amt.snap(!off as u8 as f32);
    }

    fn tune(&mut self, hz: f32) {
        self.f = hz;
        let g = (std::f32::consts::PI * hz.min(SR * 0.45) / SR).tan();
        self.g = g / (1.0 + g);
    }

    pub fn idle(&self) -> bool {
        self.amt.is(0.0)
    }

    pub fn forget(&mut self) {
        self.z = [[0.0; 2]; 2];
    }

    /// Once per CTRL samples: glide towards the frequency asked for.
    pub fn tick(&mut self) {
        self.z.iter_mut().for_each(settle);
        if self.f != self.to {
            let next = self.f + 0.08 * (self.to - self.f);
            self.tune(if (next / self.to - 1.0).abs() < 1e-3 { self.to } else { next });
        }
    }

    #[inline(always)]
    fn pole(&mut self, x: f32, k: usize, ch: usize) -> f32 {
        let v = (x - self.z[k][ch]) * self.g;
        let lp = v + self.z[k][ch];
        self.z[k][ch] = lp + v;
        if self.cut == Cut::High { lp } else { x - lp }
    }

    /// One stereo sample.
    #[inline(always)]
    pub fn run(&mut self, x: [f32; 2]) -> [f32; 2] {
        if self.amt.is(0.0) {
            return x;
        }
        let a = self.amt.next();
        let mut y = x;
        for (ch, s) in y.iter_mut().enumerate() {
            let mut v = self.pole(*s, 0, ch);
            if self.two {
                v = self.pole(v, 1, ch);
            }
            *s += a * (v - *s);
        }
        y
    }
}

/// A block of frames, with a tick before every CTRL of them. A filter that's off costs nothing: its frequency and its
/// memory are set again when it comes on.
#[cfg_attr(feature = "blood", allow(dead_code))]
impl RustFilter {
    pub fn block(&mut self, x: &mut [[f32; 2]]) {
        for x in x.chunks_mut(CTRL) {
            if !self.idle() {
                self.tick();
                x.iter_mut().for_each(|f| *f = self.run(*f));
            }
        }
    }

    /// Through this filter, then `next`.
    pub fn block_then(&mut self, next: &mut Self, x: &mut [[f32; 2]]) {
        for x in x.chunks_mut(CTRL) {
            if !(self.idle() && next.idle()) {
                self.tick();
                next.tick();
                x.iter_mut().for_each(|f| *f = next.run(self.run(*f)));
            }
        }
    }
}

/// End a decay: with denormals flushed to zero, a filter's memory stops falling near 1e-36 and
/// would hold that for ever.
pub fn settle<const K: usize>(z: &mut [f32; K]) {
    for v in z {
        if v.abs() < 1e-12 {
            *v = 0.0;
        }
    }
}

pub fn sine(p: f32) -> f32 {
    (std::f32::consts::TAU * p).sin()
}

pub fn triangle(p: f32) -> f32 {
    let p = p.rem_euclid(1.0);
    if p < 0.25 { 4.0 * p } else if p < 0.75 { 2.0 - 4.0 * p } else { 4.0 * p - 4.0 }
}

/// A soft limit at `r`: linear for small signals, never over about `r`.
#[inline(always)]
pub fn soft(x: f32, r: f32) -> f32 {
    let u = (x / r).clamp(-3.0, 3.0);
    r * u * (27.0 + u * u) / (27.0 + 9.0 * u * u)
}

/// How one CTRL chunk's values run: from here, by this much per sample.
#[derive(Debug, Clone, Copy, Default)]
pub struct Slide {
    pub at: f64,
    pub step: f64,
}

impl Slide {
    pub fn to(&mut self, next: f64, n: usize) {
        self.step = (next - self.at) / n as f64;
    }

    #[inline(always)]
    pub fn next(&mut self) -> f64 {
        self.at += self.step;
        self.at
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_line_reads_whole_samples_exactly_and_forgets_on_clear() {
        let mut l = Line::new(16);
        for i in 1..=10 {
            l.push(i as f32);
        }
        assert_eq!((l.at(1), l.read(3.0), l.at(11)), (10.0, 8.0, 0.0));
        assert!((l.read(3.5) - 7.5).abs() < 1e-6);
        l.clear();
        assert_eq!(l.at(1), 0.0);
        l.push(5.0);
        assert_eq!((l.at(1), l.at(2)), (5.0, 0.0));
    }

    #[test]
    fn a_cut_is_3_db_at_its_frequency_and_nothing_when_off() {
        for (cut, two, want) in [(Cut::Low, false, -3.01), (Cut::High, false, -3.01), (Cut::High, true, -6.02)] {
            let mut f = Filter::new(cut, two);
            f.start(1000.0, two);
            let mut x: Vec<_> = (0..48000).map(|i| [(i as f32 * 1000.0 * std::f32::consts::TAU / SR).sin(); 2]).collect();
            f.block(&mut x);
            let e: f32 = x[24000..].iter().map(|y| y[0] * y[0]).sum();
            let db = 10.0 * (e / 12000.0).log10();
            assert!((db - want).abs() < 0.1, "{cut:?} {two}: {db}");
        }
        let mut f = Filter::new(Cut::Low, true);
        f.set(20.0);
        let mut x = [[0.123, -0.4]];
        f.block(&mut x);
        assert_eq!(x, [[0.123, -0.4]]);
    }
}
