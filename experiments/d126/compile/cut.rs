//! dsp.rs's cut filter alone, with blood/cut's C entry points: the like-for-like unit for compile times (D126).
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
/// # Safety
/// `l` and `r` are `n` samples each.
#[no_mangle]
pub unsafe extern "C" fn cut_block(c: &mut Cut, l: *mut f32, n: usize, r: *mut f32, m: usize) { let (l, r) = (std::slice::from_raw_parts_mut(l, n), std::slice::from_raw_parts_mut(r, m)); for (l, r) in l.iter_mut().zip(r) { let [a, b] = c.sample([*l, *r]); (*l, *r) = (a, b); } }
