//! `--features blood`: the cut filter in Blood (../blood/cut) in the place of dsp.rs's own (experiments D126).

use super::dsp::Cut;

/// blood/cut/cut.blood's `Cut`, field for field.
#[repr(C)]
#[derive(Debug, Clone)]
pub struct Filter {
    high: u32,
    two: u32,
    f: f32,
    to: f32,
    g: f32,
    v: f32,
    amt_to: f32,
    step: f32,
    left: u32,
    z: [f32; 4],
}

extern "C" {
    fn cut_set(c: *mut Filter, hz: f32);
    fn cut_start(c: *mut Filter, hz: f32, two: u32);
    fn cut_tick(c: *mut Filter);
    fn cut_one(c: *mut Filter, x: *mut f32, n: usize);
    fn cut_two(a: *mut Filter, b: *mut Filter, x: *mut f32, n: usize);
}

// Each call gets a live, exclusive pointer, and the Blood side keeps nothing.
impl Filter {
    pub fn new(cut: Cut, two: bool) -> Self {
        Filter {
            high: (cut == Cut::High) as u32, two: two as u32, f: 1000.0, to: 1000.0, g: 0.0,
            v: 0.0, amt_to: 0.0, step: 0.0, left: 0, z: [0.0; 4],
        }
    }

    pub fn set(&mut self, hz: f32) {
        unsafe { cut_set(self, hz) }
    }

    pub fn start(&mut self, hz: f32, two: bool) {
        unsafe { cut_start(self, hz, two as u32) }
    }

    pub fn tick(&mut self) {
        unsafe { cut_tick(self) }
    }

    pub fn idle(&self) -> bool {
        self.left == 0 && self.v == 0.0
    }

    pub fn forget(&mut self) {
        self.z = [0.0; 4];
    }

    /// See `RustFilter::block`. One call for the whole block: each costs about 40 cycles to enter (D128).
    pub fn block(&mut self, x: &mut [[f32; 2]]) {
        if !self.idle() {
            unsafe { cut_one(self, x.as_mut_ptr().cast(), 2 * x.len()) }
        }
    }

    pub fn block_then(&mut self, next: &mut Self, x: &mut [[f32; 2]]) {
        match (self.idle(), next.idle()) {
            (true, _) => next.block(x),
            (_, true) => self.block(x),
            _ => unsafe { cut_two(self, next, x.as_mut_ptr().cast(), 2 * x.len()) },
        }
    }
}

#[cfg(test)]
mod tests {
    use super::super::dsp::RustFilter;
    use super::*;

    #[test]
    fn it_is_the_rust_filter_bit_for_bit() {
        let mut seed = 1u32;
        let mut rnd = move || {
            seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
            seed as f32 / u32::MAX as f32
        };
        for case in 0..400 {
            if case == 200 {
                crate::no_denormals();
            }
            // A low cut and a high cut of one or two poles, alone or one after the other, in blocks of any length.
            let twos = [case % 4 == 1, case % 4 > 1];
            let mut a = [RustFilter::new(Cut::Low, twos[0]), RustFilter::new(Cut::High, twos[1])];
            let mut b = [Filter::new(Cut::Low, twos[0]), Filter::new(Cut::High, twos[1])];
            for i in 0..60 {
                let k = (rnd() * 1.99) as usize;
                if i % 4 == 0 {
                    let hz = 10.0 * 2200f32.powf(rnd()); // 10 Hz to 22 kHz: past both off points
                    match (rnd() * 4.0) as u32 {
                        0 => (a[k].start(hz, twos[k]), b[k].start(hz, twos[k])),
                        1 => (a[k].forget(), b[k].forget()),
                        _ => (a[k].set(hz), b[k].set(hz)),
                    };
                }
                let n = 1 + (rnd() * 299.0) as usize;
                let loud = if i % 5 == 4 { 0.0 } else { 1.0 };
                let mut x: Vec<_> = (0..n).map(|_| [loud * (rnd() - 0.5), loud * (rnd() - 0.5)]).collect();
                let mut y = x.clone();
                let ([a0, a1], [b0, b1]) = (&mut a, &mut b);
                match i % 3 {
                    0 => (a0.block(&mut x), b0.block(&mut y)),
                    1 => (a1.block(&mut x), b1.block(&mut y)),
                    _ => (a0.block_then(a1, &mut x), b0.block_then(b1, &mut y)),
                };
                let bits = |x: &[[f32; 2]]| x.iter().flatten().map(|v| v.to_bits()).collect::<Vec<_>>();
                assert!(bits(&x) == bits(&y), "case {case}, block {i}");
                assert_eq!((a0.idle(), a1.idle()), (b0.idle(), b1.idle()));
            }
        }
    }
}
