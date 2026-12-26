//! blood/dsp against rigd's own pitch.rs, shift.rs and detect.rs, on made-up plucks, chords and noise.
//!
//!     cd blood && $BLOOD build dsp --release --emit cdylib -o /tmp/libdsp.so
//!     cd dsp/parity && cargo run --release --offline -- /tmp/libdsp.so
//!
//! The limits, written before the first comparison:
//! - Shifter: every sample the same bits. No FFT is involved.
//! - Tuner: the level the same bits. Hz is 0 on both or on neither, and within 1e-6 Hz: the FFT is Blood's own, so the
//!   last bits differ from RustFFT's, and 1e-6 Hz is 1/30,000 of a cent at the low B.
//! - Onsets: the same ones out of the same block, with the same sample number, level, strength and pitch, exactly. The
//!   last three are rounded (0.1 dB, 0.001, 0.01 semitones), so FFT noise shows only when it crosses a rounding edge,
//!   and that would count as a mismatch.
#![allow(dead_code)]

#[path = "../../../../rig-host/src/pitch.rs"]
mod pitch;
#[path = "../../../../rig-host/src/shift.rs"]
mod shift;
#[path = "../../../../rig-host/src/detect.rs"]
mod detect;

use std::ffi::{c_char, c_int, c_void, CString};
use std::time::Instant;

extern "C" {
    fn dlopen(name: *const c_char, flags: c_int) -> *mut c_void;
    fn dlsym(lib: *mut c_void, name: *const c_char) -> *mut c_void;
}

struct Lib(*mut c_void);

impl Lib {
    fn get<F: Copy>(&self, name: &str) -> F {
        let p = unsafe { dlsym(self.0, CString::new(name).unwrap().as_ptr()) };
        assert!(!p.is_null(), "{name} is missing");
        unsafe { std::mem::transmute_copy(&p) }
    }
}

type St = *mut u64;
type Size = extern "C" fn() -> u64;

#[repr(C)]
#[derive(Clone, Copy, Default)]
struct Onset { i: i64, read: u64, midi: f64, db: f64, env: f64 }

const SR: f64 = 48000.0;

struct Rng(u64);
impl Rng {
    fn next(&mut self) -> f64 {
        self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        (self.0 >> 33) as f64 / (1u64 << 31) as f64
    }
}

/// A Karplus-Strong string added to `x` from sample `at`.
fn pluck(x: &mut [f32], at: usize, midi: f64, amp: f32, len: usize, rng: &mut Rng) {
    let p = (SR / (440.0 * 2f64.powf((midi - 69.0) / 12.0))).round() as usize;
    let mut line: Vec<f32> = (0..p).map(|_| (rng.next() as f32 - 0.5) * 2.0 * amp).collect();
    for (k, out) in x.iter_mut().skip(at).take(len).enumerate() {
        let (v, nx) = (line[k % p], line[(k + 1) % p]);
        line[k % p] = 0.498 * (v + nx);
        *out += v;
    }
}

/// Every made-up take: plucks, chords, a fast run, a low B, hum with noise, silence and a bad sample.
fn takes() -> Vec<(&'static str, Vec<f32>)> {
    let mut rng = Rng(7);
    let mut all = vec![];
    let mut x = vec![0f32; 8 * 48000];
    for k in 0..30 {
        pluck(&mut x, 12000 + 12000 * k + 37 * k, [35., 40., 45., 50., 55., 59., 64., 76.][k % 8], 0.4, 24000, &mut rng);
    }
    all.push(("plucks", x));
    let mut x = vec![0f32; 8 * 48000];
    for k in 0..14 {
        let root = [35., 40., 43., 45., 38.][k % 5];
        for (s, step) in [0., 7., 12., 16., 19.].iter().enumerate() {
            pluck(&mut x, 9000 + 25000 * k + 400 * s, root + step, 0.15, 60000, &mut rng);
        }
    }
    all.push(("chords", x));
    let mut x = vec![0f32; 6 * 48000];
    for k in 0..60 {
        let amp = 0.05 + 0.4 * rng.next() as f32;
        pluck(&mut x, 5000 + 4500 * k, 52. + (k * 5 % 17) as f64, amp, 4400, &mut rng);
    }
    all.push(("fast run", x));
    let x = (0..4 * 48000).map(|i| {
        let t = i as f64 / SR;
        (0.02 * (377.0 * t).sin() + 0.01 * (1131.0 * t).sin() + 0.002 * (rng.next() - 0.5) + 0.3 * (691.15 * t).sin() * (-t).exp()) as f32
    }).collect();
    all.push(("hum and a sine", x));
    let mut x = vec![0f32; 3 * 48000];
    pluck(&mut x, 48000, 47., 0.3, 48000, &mut rng);
    all.push(("silence around a note", x));
    all
}

fn state(size: u64) -> Vec<u64> {
    vec![0; size as usize / 8 + 1]
}

fn same(a: &[f32], b: &[f32]) -> usize {
    a.iter().zip(b).filter(|(a, b)| a.to_bits() != b.to_bits()).count()
}

/// The numbers in blood/dsp/dsp_tests.blood, from the Rust: `dsp-parity golden`.
fn golden() {
    let mut rng = Rng(7);
    let mut x = vec![0f32; 60_000];
    for (k, p) in [400usize, 583, 292, 218].into_iter().enumerate() {
        let mut line: Vec<f32> = (0..p).map(|_| (rng.next() as f32 - 0.5) * 0.8).collect();
        for i in 0..12_000 {
            let (v, nx) = (line[i % p], line[(i + 1) % p]);
            line[i % p] = 0.498 * (v + nx);
            x[6000 + 12_000 * k + i] += v;
        }
    }
    let (mut s, mut y, mut hash) = (shift::Shift::new(), x.clone(), 0xcbf29ce484222325u64);
    s.set(-4);
    for l in y.chunks_mut(512) {
        s.process(l, &mut l.to_vec());
        for v in l {
            hash = (hash ^ v.to_bits() as u64).wrapping_mul(0x100000001b3);
        }
    }
    println!("shift -4: {hash:#x}");
    let (mut t, mut out) = (pitch::Tuner::new(SR), vec![]);
    t.feed(&x, &mut out);
    println!("tuner: {:?}", [10, 16, 28, 40, 50].map(|k: usize| (k, out[k])));
    println!("onsets: {:?}", detect::onsets(&x, SR, 1.0, 512));
}

fn main() {
    if std::env::args().nth(1).as_deref() == Some("golden") {
        return golden();
    }
    let path = CString::new(std::env::args().nth(1).expect("the library's path")).unwrap();
    let lib = Lib(unsafe { dlopen(path.as_ptr(), 2) });
    assert!(!lib.0.is_null(), "can't open the library");
    let takes = takes();
    let mut wrong = 0;

    // the shifter
    let (size, init): (Size, extern "C" fn(St) -> u32) = (lib.get("dsp_shift_size"), lib.get("dsp_shift_init"));
    let set: extern "C" fn(St, i32) -> u32 = lib.get("dsp_shift_set");
    let run: extern "C" fn(St, *mut f32, usize, *mut f32, usize) -> u32 = lib.get("dsp_shift_process");
    let (mut samples, mut bad, mut times) = (0usize, 0usize, [0f64; 2]);
    let mut shift_one = |x: &[f32], block: usize, at: &dyn Fn(usize) -> i32| {
        let mut st = state(size());
        assert_eq!(init(st.as_mut_ptr()), 1);
        let mut ours = shift::Shift::new();
        for (i, c) in x.chunks(block).enumerate() {
            let semis = at(i * block);
            let (mut l, mut r) = (c.to_vec(), c.iter().map(|v| 0.7 * v).collect::<Vec<_>>());
            let (mut bl, mut br) = (l.clone(), r.clone());
            let t = Instant::now();
            ours.set(semis);
            ours.process(&mut l, &mut r);
            let t2 = Instant::now();
            assert_eq!(set(st.as_mut_ptr(), semis), 1);
            assert_eq!(run(st.as_mut_ptr(), bl.as_mut_ptr(), bl.len(), br.as_mut_ptr(), br.len()), 1, "trap");
            times[0] += (t2 - t).as_secs_f64();
            times[1] += t2.elapsed().as_secs_f64();
            samples += 2 * l.len();
            bad += same(&l, &bl) + same(&r, &br);
        }
    };
    for (_, x) in &takes {
        for st in -13..=1 {
            shift_one(x, 512, &|_| st);
        }
        for block in [64, 128, 1024, 4096] {
            shift_one(x, block, &|_| -4);
        }
        shift_one(x, 256, &|i| [0, -4, -12, -1, 0, -7, 0, 0][i / 24_000 % 8]);
        shift_one(x, 128, &|i| if i / 700 % 2 == 0 { -5 } else { 0 });
    }
    let mut spoiled = takes[0].1.clone();
    spoiled[30_000] = f32::NAN;
    spoiled[90_000] = f32::INFINITY;
    shift_one(&spoiled, 512, &|_| -4);
    println!("shift: {bad} of {samples} samples differ; Rust {:.0} ms, Blood {:.0} ms", 1e3 * times[0], 1e3 * times[1]);
    wrong += bad;

    // the tuner
    let (size, init): (Size, extern "C" fn(St, f64) -> u32) = (lib.get("dsp_tuner_size"), lib.get("dsp_tuner_init"));
    let feed: extern "C" fn(St, *const f32, usize, *mut [f64; 2], usize) -> u64 = lib.get("dsp_tuner_feed");
    let (mut readings, mut heard, mut bad, mut furthest, mut times) = (0, 0, 0, 0f64, [0f64; 2]);
    for (_, x) in &takes {
        for (sr, block) in [(48000.0, 512), (48000.0, 700), (44100.0, 1024), (48000.0, 4096)] {
            let mut st = state(size());
            assert_eq!(init(st.as_mut_ptr(), sr), 1);
            let mut ours = pitch::Tuner::new(sr);
            for c in x.chunks(block) {
                let (mut a, mut b) = (vec![], [[0f64; 2]; 16]);
                let t = Instant::now();
                ours.feed(c, &mut a);
                let t2 = Instant::now();
                let n = feed(st.as_mut_ptr(), c.as_ptr(), c.len(), b.as_mut_ptr(), b.len());
                times[0] += (t2 - t).as_secs_f64();
                times[1] += t2.elapsed().as_secs_f64();
                assert!(n > 0, "trap");
                bad += (n as usize - 1).abs_diff(a.len());
                for (a, b) in a.iter().zip(&b) {
                    readings += 1;
                    heard += (a.0 != 0.0) as usize;
                    let off = (a.0 - b[0]).abs();
                    furthest = furthest.max(off);
                    bad += (a.1.to_bits() != b[1].to_bits() || (a.0 == 0.0) != (b[0] == 0.0) || !(off <= 1e-6)) as usize;
                }
            }
        }
    }
    println!("tuner: {bad} of {readings} readings differ ({heard} with a pitch, furthest {furthest:.1e} Hz); Rust {:.0} ms, Blood {:.0} ms",
             1e3 * times[0], 1e3 * times[1]);
    wrong += bad;

    // the onset detector
    let (size, init): (Size, extern "C" fn(St, f64, f64) -> u32) = (lib.get("dsp_detect_size"), lib.get("dsp_detect_init"));
    let feed: extern "C" fn(St, i64, *const f32, usize, *mut Onset, usize) -> u64 = lib.get("dsp_detect_feed");
    let (mut onsets, mut read, mut bad, mut times) = (0, 0, 0, [0f64; 2]);
    for (name, x) in &takes {
        for (sr, speed, block, start) in [(48000.0, 1.0, 512, 0i64), (48000.0, 0.5, 256, 0), (44100.0, 1.0, 1024, 0), (48000.0, 1.0, 8192, 5_000_003), (48000.0, 1.0, 777, -90_000)] {
            let mut st = state(size());
            assert_eq!(init(st.as_mut_ptr(), sr, speed), 1);
            let mut ours = detect::Detector::new(sr, speed);
            let mut at = start;
            for (k, c) in x.chunks(block).enumerate() {
                if k == 200 {
                    at += 4321; // a gap in the stream
                }
                let (mut a, mut b) = (vec![], [Onset::default(); 256]);
                let t = Instant::now();
                ours.feed(at, c, &mut a);
                let t2 = Instant::now();
                let n = feed(st.as_mut_ptr(), at, c.as_ptr(), c.len(), b.as_mut_ptr(), b.len());
                times[0] += (t2 - t).as_secs_f64();
                times[1] += t2.elapsed().as_secs_f64();
                assert!(n > 0, "trap");
                at += c.len() as i64;
                bad += (n as usize - 1).abs_diff(a.len());
                for (a, b) in a.iter().zip(&b) {
                    onsets += 1;
                    read += a.midi.is_some() as usize;
                    let midi = (b.read == 1).then_some(b.midi);
                    if (a.i, a.midi, a.db, a.env) != (b.i, midi, b.db, b.env) {
                        bad += 1;
                        println!("  {name}, block {block}: {a:?}, Blood {} {midi:?} {} {}", b.i, b.db, b.env);
                    }
                }
            }
        }
    }
    println!("onsets: {bad} of {onsets} differ ({read} with a pitch); Rust {:.0} ms, Blood {:.0} ms", 1e3 * times[0], 1e3 * times[1]);
    wrong += bad;
    std::process::exit((wrong > 0) as i32);
}
