//! D128's Rust side. `shipped_*`: the filter as rigd inlines it today (dsp.rs), sample by sample, low cut then high cut.
//! `cut_one` and `cut_two`: blood/cut's algorithm in Rust, one pass over a chunk with both sides in SSE lanes.
//! `cut_run`: one sample across a call that isn't inlined, as Blood was called in D126.
#[repr(C)]
pub struct Lin { v: f32, to: f32, step: f32, left: u32 }
#[repr(C)]
pub struct Cut { high: u32, two: u32, f: f32, to: f32, g: f32, amt: Lin, z: [f32; 4] }
#[repr(C)]
pub struct Pair { l: f32, r: f32 }
impl Lin {
    fn set(&mut self, to: f32) { if to != self.to { self.to = to; self.left = 960; self.step = (to - self.v) / 960.0; } }
    fn is(&self, v: f32) -> bool { self.left == 0 && self.v == v }
}
impl Cut {
    fn off(&self, hz: f32) -> bool { if self.high != 0 { hz >= 20000.0 } else { hz <= 20.0 } }
    fn tune(&mut self, hz: f32) { self.f = hz; let g = (std::f32::consts::PI * hz.min(48000.0 * 0.45) / 48000.0).tan(); self.g = g / (1.0 + g); }
    #[inline(always)]
    fn pole(&mut self, x: f32, at: usize) -> f32 { let v = (x - self.z[at]) * self.g; let lp = v + self.z[at]; self.z[at] = lp + v; if self.high != 0 { lp } else { x - lp } }
    #[inline(always)]
    fn sample(&mut self, x: [f32; 2]) -> [f32; 2] {
        if self.amt.is(0.0) { return x; }
        if self.amt.left > 0 { self.amt.left -= 1; self.amt.v = if self.amt.left == 0 { self.amt.to } else { self.amt.v + self.amt.step }; }
        let (a, mut y) = (self.amt.v, x);
        for (ch, s) in y.iter_mut().enumerate() { let mut v = self.pole(*s, ch); if self.two != 0 { v = self.pole(v, 2 + ch); } *s += a * (v - *s); }
        y
    }
}
#[no_mangle]
pub extern "C" fn cut_set(c: &mut Cut, hz: f32) { if c.off(hz) { return c.amt.set(0.0); } if c.amt.is(0.0) { c.z = [0.0; 4]; c.tune(hz); } c.to = hz; c.amt.set(1.0); }
#[no_mangle]
pub extern "C" fn cut_start(c: &mut Cut, hz: f32, two: u32) { c.two = two; c.z = [0.0; 4]; let on = !c.off(hz); if on { c.tune(hz); c.to = hz; } let v = on as u8 as f32; c.amt = Lin { v, to: v, step: 0.0, left: 0 }; }
#[no_mangle]
pub extern "C" fn cut_tick(c: &mut Cut) { for v in &mut c.z { if v.abs() < 1e-12 { *v = 0.0; } } if c.f != c.to { let next = c.f + 0.08 * (c.to - c.f); c.tune(if (next / c.to - 1.0).abs() < 1e-3 { c.to } else { next }); } }
#[no_mangle]
pub extern "C" fn cut_run(c: &mut Cut, l: f32, r: f32) -> Pair { let [l, r] = c.sample([l, r]); Pair { l, r } }

use std::arch::x86_64::*;
#[inline(always)]
fn shipped(a: &mut Cut, b: Option<&mut Cut>, x: &mut [f32]) {
    cut_tick_(a);
    if let Some(b) = b {
        cut_tick_(b);
        for f in x.chunks_exact_mut(2) { let y = b.sample(a.sample([f[0], f[1]])); f.copy_from_slice(&y); }
    } else {
        for f in x.chunks_exact_mut(2) { let y = a.sample([f[0], f[1]]); f.copy_from_slice(&y); }
    }
}
#[inline(always)]
fn cut_tick_(c: &mut Cut) { for v in &mut c.z { if v.abs() < 1e-12 { *v = 0.0; } } if c.f != c.to { let next = c.f + 0.08 * (c.to - c.f); c.tune(if (next / c.to - 1.0).abs() < 1e-3 { c.to } else { next }); } }
#[no_mangle]
pub unsafe extern "C" fn shipped_one(c: &mut Cut, x: *mut f32, n: usize) { shipped(c, None, std::slice::from_raw_parts_mut(x, n)) }
#[no_mangle]
pub unsafe extern "C" fn shipped_two(a: &mut Cut, b: &mut Cut, x: *mut f32, n: usize) { shipped(a, Some(b), std::slice::from_raw_parts_mut(x, n)) }

#[inline(always)]
unsafe fn load(p: &[f32]) -> __m128 { _mm_castpd_ps(_mm_load_sd(p[..2].as_ptr().cast())) }
#[inline(always)]
unsafe fn store(p: &mut [f32], v: __m128) { _mm_store_sd(p[..2].as_mut_ptr().cast(), _mm_castps_pd(v)) }
#[inline(always)]
unsafe fn lanes<const HIGH: bool>(x: __m128, z: &mut __m128, g: __m128) -> __m128 {
    let v = _mm_mul_ps(_mm_sub_ps(x, *z), g);
    let lp = _mm_add_ps(v, *z);
    *z = _mm_add_ps(lp, v);
    if HIGH { lp } else { _mm_sub_ps(x, lp) }
}
#[inline(always)]
unsafe fn one<const HIGH: bool, const TWICE: bool>(c: &mut Cut, x: &mut [f32]) {
    let (g, mut z, mut y) = (_mm_set1_ps(c.g), load(&c.z), load(&c.z[2..]));
    let mut frames = x.chunks_exact_mut(2);
    while c.amt.left > 0 {
        let Some(f) = frames.next() else { break };
        c.amt.left -= 1;
        c.amt.v = if c.amt.left == 0 { c.amt.to } else { c.amt.v + c.amt.step };
        let dry = load(f);
        let mut wet = lanes::<HIGH>(dry, &mut z, g);
        if TWICE { wet = lanes::<HIGH>(wet, &mut y, g); }
        store(f, _mm_add_ps(dry, _mm_mul_ps(_mm_set1_ps(c.amt.v), _mm_sub_ps(wet, dry))));
    }
    if c.amt.v != 0.0 {
        for f in frames {
            let dry = load(f);
            let mut wet = lanes::<HIGH>(dry, &mut z, g);
            if TWICE { wet = lanes::<HIGH>(wet, &mut y, g); }
            store(f, _mm_add_ps(dry, _mm_sub_ps(wet, dry)));
        }
    }
    store(&mut c.z, z);
    if TWICE { store(&mut c.z[2..], y); }
}
unsafe fn filter(c: &mut Cut, x: &mut [f32]) {
    if c.amt.is(0.0) { return; }
    match (c.high != 0, c.two != 0) {
        (true, true) => one::<true, true>(c, x), (true, false) => one::<true, false>(c, x),
        (false, true) => one::<false, true>(c, x), (false, false) => one::<false, false>(c, x),
    }
}
#[inline(always)]
unsafe fn cascade<const TWICE: bool>(a: &mut Cut, b: &mut Cut, x: &mut [f32]) {
    let (ga, gb, mut za, mut zb, mut zc) = (_mm_set1_ps(a.g), _mm_set1_ps(b.g), load(&a.z), load(&b.z), load(&b.z[2..]));
    for f in x.chunks_exact_mut(2) {
        let dry = load(f);
        let low = _mm_add_ps(dry, _mm_sub_ps(lanes::<false>(dry, &mut za, ga), dry));
        let mut wet = lanes::<true>(low, &mut zb, gb);
        if TWICE { wet = lanes::<true>(wet, &mut zc, gb); }
        store(f, _mm_add_ps(low, _mm_sub_ps(wet, low)));
    }
    store(&mut a.z, za);
    store(&mut b.z, zb);
    if TWICE { store(&mut b.z[2..], zc); }
}
#[no_mangle]
pub unsafe extern "C" fn cut_one(c: &mut Cut, x: *mut f32, n: usize) {
    for x in std::slice::from_raw_parts_mut(x, n).chunks_mut(64) { cut_tick_(c); filter(c, x); }
}
#[no_mangle]
pub unsafe extern "C" fn cut_two(a: &mut Cut, b: &mut Cut, x: *mut f32, n: usize) {
    for x in std::slice::from_raw_parts_mut(x, n).chunks_mut(64) {
        cut_tick_(a);
        cut_tick_(b);
        if a.high == 0 && a.two == 0 && b.high != 0 && a.amt.left == 0 && b.amt.left == 0 && !a.amt.is(0.0) && !b.amt.is(0.0) {
            if b.two != 0 { cascade::<true>(a, b, x) } else { cascade::<false>(a, b, x) }
        } else {
            filter(a, x);
            filter(b, x);
        }
    }
}
