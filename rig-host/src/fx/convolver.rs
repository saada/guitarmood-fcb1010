//! A long stereo convolution with an even, small load. The first 8192 samples of the response run
//! in the convolver the rig's tails use (fft-convolver, 512-frame partitions, no latency). Run that
//! way, 2 s of stereo room takes 0.047 of a cycle, all of the section's budget. The rest therefore
//! runs in 4096-frame partitions, whose result isn't due until 4096 samples after their input is
//! in: that time is used to spread the work over the cycles, so there is no burst (D25's lesson).

use std::sync::Arc;

use anyhow::{anyhow, Result};
use fft_convolver::FFTConvolver;
use realfft::num_complex::Complex;
use realfft::{ComplexToReal, RealFftPlanner, RealToComplex};

const T: usize = 4096;
const BINS: usize = T + 1;
/// Samples of the response the head plays.
const HEAD: usize = 2 * T;
/// A transform's cost in partition products (measured, about).
const FFT_UNITS: usize = 6;

/// (input, output) of each response.
type Routes = &'static [(usize, usize)];

pub struct Convolver {
    routes: Routes,
    heads: Vec<FFTConvolver<f32>>,
    tail: Option<Tail>,
    wet: Vec<f32>,
}

impl Convolver {
    /// 1 response: the same on each side. 2: left, right. 4: true stereo, LL LR RL RR.
    pub fn new(ir: &[Vec<f32>], block: usize, max_frames: usize) -> Result<Self> {
        let routes: Routes = if ir.len() == 4 { &[(0, 0), (0, 1), (1, 0), (1, 1)] } else { &[(0, 0), (1, 1)] };
        let irs: Vec<&[f32]> = (0..routes.len()).map(|k| &ir[k.min(ir.len() - 1)][..]).collect();
        let mut heads = vec![];
        for h in &irs {
            let mut c = FFTConvolver::default();
            c.init(block, &h[..h.len().min(HEAD)]).map_err(|e| anyhow!("{e:?}"))?;
            heads.push(c);
        }
        let tail = (irs[0].len() > HEAD).then(|| Tail::new(&irs, routes));
        Ok(Convolver { routes, heads, tail, wet: vec![0.0; max_frames] })
    }

    /// Everything that went in is out after this many samples more than the response's length.
    pub const DRAIN: usize = 3 * T;

    /// `out` is overwritten.
    pub fn process(&mut self, input: [&[f32]; 2], out: [&mut [f32]; 2]) {
        let [l, r] = out;
        l.fill(0.0);
        r.fill(0.0);
        let wet = &mut self.wet[..l.len()];
        for (c, (i, o)) in self.heads.iter_mut().zip(self.routes) {
            if c.process(input[*i], wet).is_ok() {
                let out = if *o == 0 { &mut *l } else { &mut *r };
                out.iter_mut().zip(wet.iter()).for_each(|(a, w)| *a += w);
            }
        }
        if let Some(t) = &mut self.tail {
            t.process(input, [l, r]);
        }
    }

    pub fn clear(&mut self) {
        self.heads.iter_mut().for_each(FFTConvolver::reset);
        if let Some(t) = &mut self.tail {
            t.clear();
        }
    }
}

/// Spectra as separate real and imaginary parts, so the products run eight at a time.
#[derive(Clone)]
struct Spectrum {
    re: Vec<f32>,
    im: Vec<f32>,
}

impl Spectrum {
    fn new() -> Self {
        Spectrum { re: vec![0.0; BINS], im: vec![0.0; BINS] }
    }

    fn take(&mut self, c: &[Complex<f32>]) {
        for ((re, im), c) in self.re.iter_mut().zip(&mut self.im).zip(c) {
            (*re, *im) = (c.re, c.im);
        }
    }
}

struct Tail {
    routes: Routes,
    fwd: Arc<dyn RealToComplex<f32>>,
    inv: Arc<dyn ComplexToReal<f32>>,
    /// Per route, per partition.
    h: Vec<Vec<Spectrum>>,
    /// Per input, the last partitions' spectra (a ring; `at` is the newest).
    x: [Vec<Spectrum>; 2],
    at: usize,
    /// How many of them hold something since the last clear.
    valid: usize,
    fill: usize,
    /// Per input: the block coming in.
    coming: [Vec<f32>; 2],
    /// Per output: playing now, being made, and the half that waits for the next one.
    ready: [Vec<f32>; 2],
    made: [Vec<f32>; 2],
    over: [Vec<f32>; 2],
    sum: [Spectrum; 2],
    time: Vec<f32>,
    freq: Vec<Complex<f32>>,
    scratch: Vec<Complex<f32>>,
    /// The next step of this block's work.
    step: usize,
    fused: bool,
}

impl Tail {
    fn new(irs: &[&[f32]], routes: Routes) -> Self {
        let mut plan = RealFftPlanner::<f32>::new();
        let (fwd, inv) = (plan.plan_fft_forward(2 * T), plan.plan_fft_inverse(2 * T));
        let mut scratch = vec![Complex::default(); fwd.get_scratch_len().max(inv.get_scratch_len())];
        let (mut time, mut freq) = (vec![0.0; 2 * T], vec![Complex::default(); BINS]);
        let parts = (irs[0].len() - HEAD).div_ceil(T);
        let h = irs.iter().map(|ir| (0..parts).map(|p| {
            let from = &ir[HEAD + p * T..ir.len().min(HEAD + (p + 1) * T)];
            time.fill(0.0);
            time[..from.len()].copy_from_slice(from);
            time.iter_mut().for_each(|v| *v /= (2 * T) as f32); // the transforms' gain
            let _ = fwd.process_with_scratch(&mut time, &mut freq, &mut scratch);
            let mut s = Spectrum::new();
            s.take(&freq);
            s
        }).collect()).collect();
        let block = || [vec![0.0; T], vec![0.0; T]];
        #[cfg(target_arch = "x86_64")]
        let fused = is_x86_feature_detected!("avx2") && is_x86_feature_detected!("fma");
        #[cfg(not(target_arch = "x86_64"))]
        let fused = false;
        let mut t = Tail {
            routes, fwd, inv, h, x: std::array::from_fn(|_| vec![Spectrum::new(); parts]), at: 0, valid: 0, fill: 0,
            coming: block(), ready: block(), made: block(), over: block(), sum: [Spectrum::new(), Spectrum::new()],
            time, freq, scratch, step: 0, fused,
        };
        t.step = t.steps(); // nothing to do yet
        t
    }

    fn clear(&mut self) {
        for b in [&mut self.coming, &mut self.ready, &mut self.made, &mut self.over] {
            b.iter_mut().for_each(|b| b.fill(0.0));
        }
        for s in &mut self.sum {
            s.re.fill(0.0);
            s.im.fill(0.0);
        }
        (self.valid, self.fill, self.step) = (0, 0, self.steps());
    }

    fn products(&self) -> usize {
        self.routes.len() * self.h[0].len()
    }

    fn steps(&self) -> usize {
        self.products() + 2
    }

    fn process(&mut self, input: [&[f32]; 2], out: [&mut [f32]; 2]) {
        let [l, r] = out;
        let mut i = 0;
        while i < l.len() {
            let n = (l.len() - i).min(T - self.fill);
            let f = self.fill;
            for ch in 0..2 {
                self.coming[ch][f..f + n].copy_from_slice(&input[ch][i..i + n]);
            }
            for (o, ready) in [&mut l[i..i + n], &mut r[i..i + n]].into_iter().zip(&self.ready) {
                o.iter_mut().zip(&ready[f..f + n]).for_each(|(a, w)| *a += w);
            }
            self.fill += n;
            i += n;
            // Evenly: by the time the block is full, the last one's work is done.
            let total = self.products() + 2 * FFT_UNITS;
            self.work(total * self.fill / T);
            if self.fill == T {
                self.turn();
            }
        }
    }

    /// Do this block's steps until `units` of its work are done.
    fn work(&mut self, units: usize) {
        while self.step < self.steps() && self.done() < units {
            self.run_step();
            self.step += 1;
        }
    }

    fn done(&self) -> usize {
        // the products first, then each output's transform back
        self.step.min(self.products()) + self.step.saturating_sub(self.products()) * FFT_UNITS
    }

    fn run_step(&mut self) {
        let parts = self.h[0].len();
        if self.step < self.products() {
            let (p, k) = (self.step / self.routes.len(), self.step % self.routes.len());
            if p >= self.valid {
                return;
            }
            let (i, o) = self.routes[k];
            let x = &self.x[i][(self.at + parts - p) % parts];
            multiply_add(&mut self.sum[o], x, &self.h[k][p], self.fused);
        } else {
            let o = self.step - self.products();
            let s = &mut self.sum[o];
            for (c, (re, im)) in self.freq.iter_mut().zip(s.re.iter().zip(&s.im)) {
                *c = Complex::new(*re, *im);
            }
            s.re.fill(0.0);
            s.im.fill(0.0);
            self.freq[0].im = 0.0;
            self.freq[T].im = 0.0;
            let _ = self.inv.process_with_scratch(&mut self.freq, &mut self.time, &mut self.scratch);
            for (i, m) in self.made[o].iter_mut().enumerate() {
                *m = self.time[i] + self.over[o][i];
            }
            self.over[o].copy_from_slice(&self.time[T..]);
        }
    }

    /// A block is in: what was made plays next, and the new block becomes the work.
    fn turn(&mut self) {
        std::mem::swap(&mut self.ready, &mut self.made);
        let parts = self.h[0].len();
        self.at = (self.at + 1) % parts;
        self.valid = (self.valid + 1).min(parts);
        for ch in 0..2 {
            self.time[..T].copy_from_slice(&self.coming[ch]);
            self.time[T..].fill(0.0);
            let _ = self.fwd.process_with_scratch(&mut self.time, &mut self.freq, &mut self.scratch);
            self.x[ch][self.at].take(&self.freq);
        }
        (self.fill, self.step) = (0, 0);
    }
}

fn multiply_add(sum: &mut Spectrum, a: &Spectrum, b: &Spectrum, fused: bool) {
    #[cfg(target_arch = "x86_64")]
    if fused {
        // SAFETY: `fused` says this CPU has AVX2 and FMA.
        return unsafe { multiply_add_fused(sum, a, b) };
    }
    let _ = fused;
    for i in 0..BINS {
        sum.re[i] += a.re[i] * b.re[i] - a.im[i] * b.im[i];
        sum.im[i] += a.re[i] * b.im[i] + a.im[i] * b.re[i];
    }
}

#[cfg(target_arch = "x86_64")]
#[target_feature(enable = "avx2,fma")]
unsafe fn multiply_add_fused(sum: &mut Spectrum, a: &Spectrum, b: &Spectrum) {
    use std::arch::x86_64::*;
    let n = BINS / 8 * 8;
    for s in [&sum.re, &sum.im, &a.re, &a.im, &b.re, &b.im] {
        assert!(s.len() == BINS);
    }
    let (sr, si) = (sum.re.as_mut_ptr(), sum.im.as_mut_ptr());
    let (ar, ai, br, bi) = (a.re.as_ptr(), a.im.as_ptr(), b.re.as_ptr(), b.im.as_ptr());
    let mut i = 0;
    while i < n {
        let (xr, xi) = (_mm256_loadu_ps(ar.add(i)), _mm256_loadu_ps(ai.add(i)));
        let (hr, hi) = (_mm256_loadu_ps(br.add(i)), _mm256_loadu_ps(bi.add(i)));
        let re = _mm256_fnmadd_ps(xi, hi, _mm256_fmadd_ps(xr, hr, _mm256_loadu_ps(sr.add(i))));
        let im = _mm256_fmadd_ps(xi, hr, _mm256_fmadd_ps(xr, hi, _mm256_loadu_ps(si.add(i))));
        _mm256_storeu_ps(sr.add(i), re);
        _mm256_storeu_ps(si.add(i), im);
        i += 8;
    }
    for i in n..BINS {
        sum.re[i] += a.re[i] * b.re[i] - a.im[i] * b.im[i];
        sum.im[i] += a.re[i] * b.im[i] + a.im[i] * b.re[i];
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn it_is_the_convolution_at_any_block_size_with_any_routing() {
        let n = 30000;
        for ch in [1usize, 2, 4] {
            let ir = crate::fx::bench::room(ch, 0.4); // 19200: a head and three partitions
            for block in [512usize, 256, 700] {
                let mut c = Convolver::new(&ir, 512, 1024).unwrap();
                // two clicks a side, far apart: the answer is the responses, moved
                let mut x = [vec![0.0f32; n], vec![0.0f32; n]];
                x[0][100] = 1.0;
                x[0][5000] = -0.5;
                x[1][9001] = 0.8;
                let mut y = [vec![0.0f32; n], vec![0.0f32; n]];
                for at in (0..n).step_by(block) {
                    let to = (at + block).min(n);
                    let [a, b] = &mut y;
                    c.process([&x[0][at..to], &x[1][at..to]], [&mut a[at..to], &mut b[at..to]]);
                }
                let mut worst = 0.0f32;
                for i in 0..n {
                    let h = |k: usize, d: usize| if i >= d && i - d < 19200 { ir[k.min(ch - 1)][i - d] } else { 0.0 };
                    let l_in = |k| h(k, 100) - 0.5 * h(k, 5000);
                    let r_in = |k| 0.8 * h(k, 9001);
                    let want = if ch == 4 { [l_in(0) + r_in(2), l_in(1) + r_in(3)] } else { [l_in(0), r_in(1)] };
                    worst = worst.max((y[0][i] - want[0]).abs()).max((y[1][i] - want[1]).abs());
                }
                assert!(worst < 3e-6, "{ch} channels, block {block}: off by {worst}");
            }
        }
    }
}
