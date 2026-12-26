//! The downshifter, the tuner and the onset detector from ../../blood/dsp, a shared library loaded at start when
//! `RIGD_DSP_LIB` names one. Without it, or when it doesn't fit, each of these is its Rust twin (shift.rs, pitch.rs,
//! detect.rs). After a trap the Rust one takes over until the next start. Each block is one call (experiments D128).

use std::path::Path;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::OnceLock;

use anyhow::{ensure, Context, Result};

use crate::{detect, pitch, shift};

/// blood/dsp/dsp.blood's `ABI`.
const ABI: u32 = 2;
/// The longest block the shifter and the detector take.
const LONGEST: usize = 8192;
/// The most onsets one block can decide.
const ONSETS: usize = 256;

type Size = unsafe extern "C" fn() -> u64;
#[cfg(test)]
type Trip = unsafe extern "C" fn(*mut u64) -> u32;

/// detect.blood's `Onset`.
#[repr(C)]
#[derive(Clone, Copy, Default)]
struct Heard {
    i: i64,
    read: u64,
    midi: f64,
    db: f64,
    env: f64,
}

struct Api {
    abi: unsafe extern "C" fn() -> u32,
    shift_size: Size,
    shift_init: unsafe extern "C" fn(*mut u64) -> u32,
    shift_set: unsafe extern "C" fn(*mut u64, i32) -> u32,
    shift: unsafe extern "C" fn(*mut u64, *mut f32, usize, *mut f32, usize) -> u32,
    tuner_size: Size,
    tuner_init: unsafe extern "C" fn(*mut u64, f64) -> u32,
    tuner: unsafe extern "C" fn(*mut u64, *const f32, usize, *mut [f64; 2], usize) -> u64,
    detect_size: Size,
    detect_init: unsafe extern "C" fn(*mut u64, f64, f64) -> u32,
    detect_speed: unsafe extern "C" fn(*mut u64, f64) -> u32,
    detect: unsafe extern "C" fn(*mut u64, i64, *const f32, usize, *mut Heard, usize) -> u64,
    /// Shifter, tuner, detector: the next call traps.
    #[cfg(test)]
    trip: [Trip; 3],
}

impl Api {
    fn load(path: &Path) -> Result<Self> {
        // Never unloaded: its runtime keeps per-thread state.
        let lib = Box::leak(Box::new(unsafe { libloading::Library::new(path) }.with_context(|| format!("loading {}", path.display()))?));
        unsafe {
            let abi: unsafe extern "C" fn() -> u32 = *lib.get(b"dsp_abi\0")?;
            ensure!(abi() == ABI, "{}: version {}, this rigd wants {ABI}", path.display(), abi());
            Ok(Api {
                abi,
                shift_size: *lib.get(b"dsp_shift_size\0")?, shift_init: *lib.get(b"dsp_shift_init\0")?,
                shift_set: *lib.get(b"dsp_shift_set\0")?, shift: *lib.get(b"dsp_shift_process\0")?,
                tuner_size: *lib.get(b"dsp_tuner_size\0")?, tuner_init: *lib.get(b"dsp_tuner_init\0")?, tuner: *lib.get(b"dsp_tuner_feed\0")?,
                detect_size: *lib.get(b"dsp_detect_size\0")?, detect_init: *lib.get(b"dsp_detect_init\0")?,
                detect_speed: *lib.get(b"dsp_detect_speed\0")?, detect: *lib.get(b"dsp_detect_feed\0")?,
                #[cfg(test)]
                trip: [*lib.get(b"dsp_shift_trip\0")?, *lib.get(b"dsp_tuner_trip\0")?, *lib.get(b"dsp_detect_trip\0")?],
            })
        }
    }
}

static API: OnceLock<Option<Api>> = OnceLock::new();

/// The library, if there is one. The first call loads it, so that one must not come from an audio thread.
fn api() -> Option<&'static Api> {
    API.get_or_init(|| {
        let path = std::env::var_os("RIGD_DSP_LIB").filter(|p| !p.is_empty())?;
        match Api::load(Path::new(&path)) {
            Ok(a) => {
                eprintln!("rigd: shifter, tuner and onsets from Blood ({})", Path::new(&path).display());
                Some(a)
            }
            Err(e) => {
                eprintln!("rigd: shifter, tuner and onsets in Rust: {e:#}");
                None
            }
        }
    }).as_ref()
}

/// The first call into the library from a thread allocates that thread's record. Make it here, before the thread plays.
pub fn warm_up() {
    if let Some(Some(a)) = API.get() {
        unsafe { (a.abi)() };
    }
}

/// JACK calls this on a client's audio thread before that thread's first block.
pub struct Warm;

impl jack::NotificationHandler for Warm {
    fn thread_init(&self, _: &jack::Client) {
        warm_up();
    }
}

/// One of the library's states, started. Only the library looks inside. None: play the Rust one.
struct State {
    api: &'static Api,
    mem: Vec<u64>,
}

impl State {
    fn new(size: impl Fn(&Api) -> Size, init: impl Fn(&Api, *mut u64) -> u32) -> Option<State> {
        let api = api()?;
        let mut mem = vec![0u64; unsafe { size(api)() }.div_ceil(8) as usize];
        if mem.is_empty() || init(api, mem.as_mut_ptr()) != 1 {
            eprintln!("rigd: a part of the Blood library didn't start: the Rust one plays");
            return None;
        }
        Some(State { api, mem })
    }
}

/// A shifter trapped since the last look: the audio thread can't log, so the main one does.
static SHIFTER_FELL: AtomicBool = AtomicBool::new(false);

/// Main thread: the one line about a shifter that trapped.
pub fn report() {
    if SHIFTER_FELL.swap(false, Ordering::Relaxed) {
        println!("rigd: the Blood shifter trapped; the Rust one plays until the next start");
    }
}

/// shift::Shift, or Blood's.
pub struct Shift {
    /// None without the library, and after a trap: its state is anyone's guess then, so it's never called again.
    blood: Option<State>,
    rust: shift::Shift,
    semitones: i32,
    /// The block as it came, for a trap half way through.
    dry: [Vec<f32>; 2],
    /// Where its sound was.
    last: [f32; 2],
    dead: bool,
}

impl Shift {
    pub fn new() -> Self {
        let blood = State::new(|a| a.shift_size, |a, m| unsafe { (a.shift_init)(m) });
        let keep = if blood.is_some() { LONGEST } else { 0 };
        Shift { blood, rust: shift::Shift::new(), semitones: 0, dry: [vec![0.0; keep], vec![0.0; keep]], last: [0.0; 2], dead: false }
    }

    pub fn set(&mut self, st: i32) {
        self.semitones = st;
        match &mut self.blood {
            Some(b) if !self.dead => {
                if unsafe { (b.api.shift_set)(b.mem.as_mut_ptr(), st) } != 1 {
                    self.fall();
                }
            }
            _ => self.rust.set(st),
        }
    }

    /// The Rust shifter from here on. It frees nothing: this is the audio thread.
    fn fall(&mut self) {
        self.dead = true;
        self.rust.set(self.semitones);
        SHIFTER_FELL.store(true, Ordering::Relaxed);
    }

    /// In place, up to LONGEST frames.
    pub fn process(&mut self, l: &mut [f32], r: &mut [f32]) {
        let n = l.len().min(r.len());
        let (l, r) = (&mut l[..n], &mut r[..n]);
        let Some(b) = self.blood.as_mut().filter(|_| !self.dead && n > 0) else { return self.rust.process(l, r) };
        self.dry[0][..n].copy_from_slice(l);
        self.dry[1][..n].copy_from_slice(r);
        if unsafe { (b.api.shift)(b.mem.as_mut_ptr(), l.as_mut_ptr(), n, r.as_mut_ptr(), n) } == 1 {
            self.last = [l[n - 1], r[n - 1]];
            return;
        }
        self.fall();
        l.copy_from_slice(&self.dry[0][..n]);
        r.copy_from_slice(&self.dry[1][..n]);
        self.rust.process(l, r);
        for (x, last) in [l, r].into_iter().zip(self.last) {
            let step = last - x[0]; // the Rust one starts at the live guitar: slide there instead of clicking
            x.iter_mut().enumerate().for_each(|(i, x)| *x += step * (1.0 - (i + 1) as f32 / n as f32));
        }
    }

    #[cfg(test)]
    fn trip(&mut self) {
        let b = self.blood.as_mut().expect("the library");
        unsafe { (b.api.trip[0])(b.mem.as_mut_ptr()) };
    }
}

/// pitch::Tuner, or Blood's.
pub struct Tuner {
    sr: f64,
    blood: Option<State>,
    rust: Option<pitch::Tuner>,
}

impl Tuner {
    pub fn new(sr: f64) -> Self {
        let blood = State::new(|a| a.tuner_size, |a, m| unsafe { (a.tuner_init)(m, sr) });
        Tuner { sr, rust: blood.is_none().then(|| pitch::Tuner::new(sr)), blood }
    }

    pub fn feed(&mut self, x: &[f32], out: &mut Vec<(f64, f64)>) {
        if let Some(b) = &mut self.blood {
            let mut got = vec![[0.0; 2]; x.len() / pitch::TUNER_HOP + 1];
            let n = unsafe { (b.api.tuner)(b.mem.as_mut_ptr(), x.as_ptr(), x.len(), got.as_mut_ptr(), got.len()) };
            if n > 0 {
                out.extend(got[..n as usize - 1].iter().map(|r| (r[0], r[1])));
                return;
            }
            eprintln!("rigd: the Blood tuner trapped; the Rust one goes on");
            self.blood = None;
        }
        self.rust.get_or_insert_with(|| pitch::Tuner::new(self.sr)).feed(x, out);
    }
}

/// detect::Detector, or Blood's.
pub struct Detector {
    sr: f64,
    speed: f64,
    processed: i64,
    blood: Option<State>,
    rust: Option<detect::Detector>,
}

impl Detector {
    pub fn new(sr: f64, speed: f64) -> Self {
        let blood = State::new(|a| a.detect_size, |a, m| unsafe { (a.detect_init)(m, sr, speed) });
        Detector { sr, speed, processed: 0, rust: blood.is_none().then(|| detect::Detector::new(sr, speed)), blood }
    }

    pub fn set_speed(&mut self, speed: f64) {
        self.speed = speed;
        if let Some(b) = &mut self.blood {
            if unsafe { (b.api.detect_speed)(b.mem.as_mut_ptr(), speed) } != 1 {
                self.fall();
            }
        }
        if let Some(d) = &mut self.rust {
            d.set_speed(speed);
        }
    }

    pub fn processed(&self) -> i64 {
        self.rust.as_ref().map_or(self.processed, |d| d.processed())
    }

    fn fall(&mut self) {
        eprintln!("rigd: the Blood onset detector trapped; the Rust one goes on");
        self.blood = None;
        self.rust = Some(detect::Detector::new(self.sr, self.speed));
    }

    pub fn feed(&mut self, start: i64, x: &[f32], out: &mut Vec<detect::Onset>) {
        self.processed = start + x.len() as i64;
        let mut at = 0;
        while let Some(b) = self.blood.as_mut().filter(|_| at < x.len()) {
            let part = &x[at..(at + LONGEST).min(x.len())];
            let mut got = [Heard::default(); ONSETS];
            let n = unsafe { (b.api.detect)(b.mem.as_mut_ptr(), start + at as i64, part.as_ptr(), part.len(), got.as_mut_ptr(), ONSETS) };
            if n == 0 {
                self.fall();
                break;
            }
            out.extend(got[..n as usize - 1].iter().map(|o| detect::Onset { i: o.i, midi: (o.read == 1).then_some(o.midi), db: o.db, env: o.env }));
            at += part.len();
        }
        if let Some(d) = &mut self.rust {
            d.feed(start + at as i64, &x[at..], out);
        }
    }
}

/// detect::onsets, with whichever detector plays.
pub fn onsets(x: &[f32], sr: f64, speed: f64, block: usize) -> Vec<(detect::Onset, usize)> {
    if api().is_none() {
        return detect::onsets(x, sr, speed, block);
    }
    let mut det = Detector::new(sr, speed);
    let (mut out, mut got, mut at) = (vec![], vec![], 0);
    for c in x.chunks(block) {
        det.feed(at as i64, c, &mut got);
        at += c.len();
        out.extend(got.drain(..).map(|o| (o, at)));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn notes() -> Vec<f32> {
        (0..96_000).map(|i| {
            let t = (i % 16_000) as f64 / 48_000.0;
            (0.3 * (691.15 * t).sin() * (-6.0 * t).exp()) as f32
        }).collect()
    }

    /// Needs `RIGD_DSP_LIB`, as fx's own trap test needs `RIGD_FX_LIB`.
    #[test]
    fn after_a_trap_the_rust_ones_go_on() {
        if api().is_none() {
            eprintln!("no RIGD_DSP_LIB: skipped");
            return;
        }
        let x = notes();
        let (mut s, mut y) = (Shift::new(), x.clone());
        s.set(-4);
        for (k, l) in y.chunks_mut(512).enumerate() {
            if k == 50 {
                s.trip();
            }
            let mut r = l.to_vec();
            s.process(l, &mut r);
            assert_eq!(*l, r);
        }
        assert!(s.dead && SHIFTER_FELL.swap(false, Ordering::Relaxed));
        let jump = |v: &[f32]| v.windows(2).map(|w| (w[1] - w[0]).abs()).fold(0.0, f32::max);
        assert!(jump(&y[50 * 512 - 8..51 * 512]) < 0.03, "no click: {}", jump(&y[50 * 512 - 8..51 * 512]));
        let mut fresh = shift::Shift::new();
        fresh.set(-4);
        let mut z = x[50 * 512..].to_vec();
        z.chunks_mut(512).for_each(|l| fresh.process(l, &mut l.to_vec()));
        assert_eq!(y[51 * 512..], z[512..], "the Rust shifter, from the trapped block on");

        let (mut t, mut d, mut readings, mut heard) = (Tuner::new(48_000.0), Detector::new(48_000.0, 1.0), vec![], vec![]);
        for (k, c) in x.chunks(512).enumerate() {
            if k == 90 {
                let (t, d) = (t.blood.as_mut().unwrap(), d.blood.as_mut().unwrap());
                unsafe { ((t.api.trip[1])(t.mem.as_mut_ptr()), (d.api.trip[2])(d.mem.as_mut_ptr())) };
            }
            t.feed(c, &mut readings);
            d.feed(512 * k as i64, c, &mut heard);
        }
        assert!(t.blood.is_none() && d.blood.is_none());
        assert_eq!(d.processed(), 96_000);
        assert!((readings.last().unwrap().0 - 110.0).abs() < 1.0);
        assert!(heard.iter().any(|o| o.i < 40_000) && heard.iter().any(|o| o.i > 60_000));
    }
}
