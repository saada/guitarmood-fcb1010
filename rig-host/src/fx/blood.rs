//! `--features blood`: the cut filter in Blood (../blood/cut) in the place of dsp.rs's own (experiments D126).

use super::dsp::Cut;

/// blood/cut/cut.blood's `Cut` and `Pair`, field for field.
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

#[repr(C)]
struct Pair {
    l: f32,
    r: f32,
}

extern "C" {
    fn cut_set(c: *mut Filter, hz: f32);
    fn cut_start(c: *mut Filter, hz: f32, two: u32);
    fn cut_tick(c: *mut Filter);
    fn cut_run(c: *mut Filter, l: f32, r: f32) -> Pair;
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

    #[inline(always)]
    pub fn run(&mut self, x: [f32; 2]) -> [f32; 2] {
        if self.idle() {
            return x;
        }
        let y = unsafe { cut_run(self, x[0], x[1]) };
        [y.l, y.r]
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
            let cut = if case % 2 == 0 { Cut::Low } else { Cut::High };
            let (mut a, mut b) = (RustFilter::new(cut, case % 4 > 1), Filter::new(cut, case % 4 > 1));
            for i in 0..9600 {
                if i % 32 == 0 {
                    a.tick();
                    b.tick();
                }
                if i % 700 == 0 {
                    let hz = 10.0 * 2200f32.powf(rnd()); // 10 Hz to 22 kHz: past both off points
                    match (rnd() * 4.0) as u32 {
                        0 => (a.start(hz, case % 3 == 0), b.start(hz, case % 3 == 0)),
                        1 => (a.forget(), b.forget()),
                        _ => (a.set(hz), b.set(hz)),
                    };
                }
                let x = if i % 2400 > 1200 { [0.0; 2] } else { [rnd() - 0.5, rnd() - 0.5] };
                assert_eq!(a.run(x).map(f32::to_bits), b.run(x).map(f32::to_bits), "case {case}, sample {i}");
                assert_eq!(a.idle(), b.idle());
            }
        }
    }
}
