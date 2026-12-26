//! The delay: a few whole delays ("voices"), of which one hears the guitar. When a preset brings
//! other settings, the voice that was playing loses its input and rings on with its own settings,
//! and another one starts. So a sound change never cuts, retunes or re-colours a tail.

use super::dsp::*;
use super::params::*;

/// A voice for the sound now, and two still ringing. A fourth takes the quietest one's place.
pub const VOICES: usize = 3;
const LINE: usize = 1 << 17; // 2.73 s
const XFADE: u32 = 1920; // a digital time change: 40 ms from the old tap to the new
const RELEASED: f32 = 1e-5; // a tail nobody feeds ends at -100 dBFS
const SILENT: f32 = 1e-7;

/// What a voice plays, resolved from a scene.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Settings {
    ty: u8,
    pingpong: bool,
    time: [f64; 2], // samples, whole
    fb: f32,
    lc: f32,
    hc: f32,
    mod_ms: f32,
    mod_hz: f32,
    drive: f32,
    bal: f32,
}

impl Settings {
    pub fn of(s: &Scene) -> Self {
        // Every parameter keeps a repeat 20 ms or more away, and the wow moves it by 10 at most, so a chunk (0.7 ms) never
        // needs a sample of its own.
        let time = |side| (delay_ms(s, side).clamp(20.0, MAX_MS) * SR as f64 / 1000.0).round();
        Settings {
            ty: s[DLY_TYPE] as u8,
            pingpong: s[DLY_PATTERN] > 0.5,
            time: [time(0), time(1)],
            fb: s[DLY_FB],
            lc: s[DLY_LC],
            hc: s[DLY_HC],
            mod_ms: s[DLY_MOD_MS],
            mod_hz: s[DLY_MOD_HZ],
            drive: s[DLY_DRIVE],
            bal: s[DLY_BAL],
        }
    }
}

/// Where one line is read. Digital: a jump is a crossfade between two taps, with no change of
/// pitch. Tape and BBD: the head moves, and the repeats bend on the way, as the machines do.
#[derive(Debug, Clone, Copy)]
struct Tap {
    at: Slide,
    to: f64,
    old: f64,
    fade: u32,
}

impl Tap {
    fn new(d: f64) -> Self {
        Tap { at: Slide { at: d, step: 0.0 }, to: d, old: d, fade: 0 }
    }

    fn tick(&mut self, glide: bool, n: usize) {
        self.at.step = 0.0;
        if self.fade > 0 || self.at.at == self.to {
            return; // a jump asked for during a crossfade waits for its end
        }
        if glide {
            let d = self.to - self.at.at;
            if d.abs() < 0.002 {
                self.at.at = self.to;
            } else {
                let most = 0.4 * n as f64; // the pitch bends by a fifth at most
                self.at.to(self.at.at + (d * 0.005 * n as f64 / CTRL as f64).clamp(-most, most), n);
            }
        } else {
            self.old = self.at.at;
            self.at.at = self.to;
            self.fade = XFADE;
        }
    }

    #[inline(always)]
    fn read(&mut self, line: &Line, wobble: f64, k: usize) -> f32 {
        let y = line.read_after(self.at.next() + wobble, k);
        if self.fade == 0 {
            return y;
        }
        self.fade -= 1;
        let f = self.fade as f32 / XFADE as f32;
        let g = f * f * (3.0 - 2.0 * f);
        y + g * (line.read_after(self.old + wobble, k) - y)
    }
}

struct Voice {
    set: Settings,
    lines: [Line; 2],
    taps: [Tap; 2],
    lc: Filter,
    hc: Filter,
    /// The input: the delay's level, or 0 once the sound has moved on.
    send: Lin,
    /// The level it plays at, or played at when its input closed.
    level: f32,
    fb: Lin,
    bal: [Lin; 2],
    /// 1, or on its way to 0 to free the voice.
    out: Lin,
    drive: f32,
    knee: Slide,
    mod_ms: f32,
    wow: [Slide; 2],
    phase: [f32; 3],
    /// Samples since anything over the floor was written or heard.
    quiet: usize,
    peak: f32,
    idle: bool,
}

/// Where the tape or the BBD starts to round the peaks: far over the delay's level (10 times) at
/// no drive, so the drive knob starts from a clean repeat, down to a tenth of it at full drive.
fn knee(level: f32, drive: f32) -> f64 {
    (level.max(0.03) * 10f32.powf(1.0 - 2.0 * drive.sqrt())) as f64
}

fn balance(b: f32) -> [f32; 2] {
    [(1.0 - b).min(1.0), (1.0 + b).min(1.0)]
}

impl Voice {
    fn new() -> Self {
        let set = Settings::of(&defaults());
        Voice {
            set,
            lines: [Line::new(LINE), Line::new(LINE)],
            taps: set.time.map(Tap::new),
            lc: Filter::new(Cut::Low, false),
            hc: Filter::new(Cut::High, false),
            send: Lin::new(0.0),
            level: 0.0,
            fb: Lin::new(0.0),
            bal: [Lin::new(1.0); 2],
            out: Lin::new(1.0),
            drive: 0.0,
            knee: Slide { at: 1.0, step: 0.0 },
            mod_ms: 0.0,
            wow: [Slide::default(); 2],
            phase: [0.0; 3],
            quiet: 0,
            peak: 0.0,
            idle: true,
        }
    }

    fn start(&mut self, s: Settings, level: f32) {
        self.stop();
        self.set = s;
        self.taps = s.time.map(Tap::new);
        self.lc.start(s.lc, false);
        self.hc.start(s.hc, s.ty == 2);
        self.fb.snap(s.fb);
        for (l, b) in self.bal.iter_mut().zip(balance(s.bal)) {
            l.snap(b);
        }
        self.drive = s.drive;
        self.knee.at = knee(level, s.drive);
        self.mod_ms = s.mod_ms;
        self.wow = [Slide::default(); 2];
        self.feed(level); // fades in from 0, so the first repeat has no edge
    }

    fn feed(&mut self, level: f32) {
        self.level = level;
        self.send.set(level);
    }

    fn stop(&mut self) {
        self.lines.iter_mut().for_each(Line::clear);
        self.send.snap(0.0);
        self.out.snap(1.0);
        self.quiet = 0;
        self.peak = 0.0;
        self.idle = true;
    }

    /// New settings for the voice that plays: a knob.
    fn turn(&mut self, s: Settings) {
        self.set = s;
        for (t, d) in self.taps.iter_mut().zip(s.time) {
            t.to = d;
        }
        self.lc.set(s.lc);
        self.hc.set(s.hc);
        self.fb.set(s.fb);
        for (l, b) in self.bal.iter_mut().zip(balance(s.bal)) {
            l.set(b);
        }
    }

    /// One chunk: the input's part goes in, the repeats are added to `out`.
    fn run(&mut self, l: &[f32], r: &[f32], out_l: &mut [f32], out_r: &mut [f32]) {
        let n = l.len();
        if self.idle {
            if self.send.to == 0.0 && self.send.v == 0.0 || l.iter().chain(r).all(|x| x.abs() < TINY) {
                self.send.snap(self.send.to);
                return;
            }
            self.idle = false;
            self.quiet = 0;
        }
        let s = self.set;
        for t in &mut self.taps {
            t.tick(s.ty != 0, n);
        }
        self.drive += 0.03 * (s.drive - self.drive);
        self.mod_ms += 0.01 * (s.mod_ms - self.mod_ms);
        let soften = self.drive > 1e-4; // a drive of 0 is exactly linear
        let to = self.knee.at + 0.05 * (knee(self.level, self.drive) - self.knee.at);
        self.knee.to(to, n);
        // Wow: one sine for digital and BBD, three that don't line up (and flutter) for tape.
        let dt = n as f32 / SR;
        for (p, k) in self.phase.iter_mut().zip([1.0, 2.7, 11.3]) {
            *p = (*p + s.mod_hz * k * dt).fract();
        }
        let ms = SR as f64 / 1000.0;
        for (side, w) in self.wow.iter_mut().enumerate() {
            let q = side as f32 * 0.25; // the sides a quarter turn apart
            let mut v = sine(self.phase[0] + q);
            if s.ty == 1 {
                v = 0.7 * v + 0.27 * sine(self.phase[1] + 1.7 * q) + 0.03 * sine(self.phase[2]);
            }
            w.to((self.mod_ms * v) as f64 * ms, n);
        }
        let mut peak = 0.0f32;
        // The chunk's repeats first: all of them are in the lines already (`Settings::of`).
        let ys = &mut [[0.0; 2]; CTRL][..n];
        for (k, y) in ys.iter_mut().enumerate() {
            *y = [
                self.taps[0].read(&self.lines[0], self.wow[0].next(), k),
                self.taps[1].read(&self.lines[1], self.wow[1].next(), k),
            ];
        }
        self.lc.block_then(&mut self.hc, ys);
        for (i, y) in ys.iter().enumerate() {
            let g = self.send.next();
            let fb = self.fb.next();
            let mut w = if s.pingpong {
                [0.5 * (l[i] + r[i]) * g + fb * y[1], fb * y[0]]
            } else {
                [l[i] * g + fb * y[0], r[i] * g + fb * y[1]]
            };
            let knee = self.knee.next() as f32;
            for (k, v) in w.iter_mut().enumerate() {
                if soften {
                    *v = soft(*v, knee);
                }
                if v.abs() < TINY {
                    *v = 0.0;
                }
                peak = peak.max(v.abs()).max(y[k].abs());
                self.lines[k].push(*v);
            }
            let o = self.out.next();
            out_l[i] += y[0] * self.bal[0].next() * o;
            out_r[i] += y[1] * self.bal[1].next() * o;
        }
        self.peak = peak.max(self.peak * 0.995);
        // Free it once a whole trip through both lines was under the floor.
        let released = self.send.to == 0.0;
        self.quiet = if peak < if released { RELEASED } else { SILENT } { self.quiet + n } else { 0 };
        if self.quiet as f64 > s.time[0].max(s.time[1]) + 2.0 * XFADE as f64 {
            if released && self.out.to != 0.0 {
                self.out.set(0.0);
            } else if !released || self.out.is(0.0) {
                let level = self.send.to;
                self.stop();
                self.send.snap(level);
            }
        } else if self.out.is(0.0) {
            self.stop(); // its place was asked for
        }
    }
}

pub struct Delay {
    voices: Vec<Voice>,
    cur: usize,
    /// A voice that must fade out before the new sound can start in it.
    waiting: Option<usize>,
    set: Settings,
    level: f32,
    on: bool,
    duck: Slide,
}

impl Delay {
    pub fn new() -> Self {
        let set = Settings::of(&defaults());
        Delay {
            voices: (0..VOICES).map(|_| Voice::new()).collect(),
            cur: 0,
            waiting: None,
            set,
            level: 0.0,
            on: false,
            duck: Slide { at: 1.0, step: 0.0 },
        }
    }

    /// Take a scene. `fresh`: a preset or lead change, where a tail keeps its own settings;
    /// otherwise a knob, which the ringing repeats follow.
    pub fn set(&mut self, s: &Scene, fresh: bool) {
        let set = Settings::of(s);
        let was_on = self.on;
        self.on = s[DLY_ON] > 0.5;
        self.set = set;
        self.level = gain(s[DLY_DB]);
        if !self.on {
            self.voices[self.cur].send.set(0.0);
            self.waiting = None;
            return;
        }
        let v = &mut self.voices[self.cur];
        if self.waiting.is_none() {
            if v.set == set && v.out.to == 1.0 {
                v.feed(self.level);
                return;
            }
            if v.idle {
                v.start(set, self.level);
                return;
            }
            if !fresh && was_on && v.set.ty == set.ty && v.set.pingpong == set.pingpong {
                v.turn(set);
                v.feed(self.level);
                return;
            }
        }
        v.send.set(0.0);
        let others = (0..VOICES).filter(|i| *i != self.cur);
        if let Some(k) = others.clone().find(|i| self.voices[*i].idle) {
            self.voices[k].start(set, self.level);
            self.cur = k;
            self.waiting = None;
        } else if self.waiting.is_none() {
            let quietest = others.min_by(|a, b| self.voices[*a].peak.total_cmp(&self.voices[*b].peak));
            if let Some(k) = quietest {
                self.voices[k].out.set_in(0.0, FADE / 4);
                self.waiting = Some(k);
            }
        }
    }

    /// One chunk of at most CTRL samples; the repeats are added to `out`. `key_db`: how loud the
    /// clean guitar is now. -> whether anything sounds.
    pub fn run(&mut self, l: &[f32], r: &[f32], out_l: &mut [f32], out_r: &mut [f32], s: &Scene, key_db: f32) -> bool {
        if let Some(k) = self.waiting {
            if self.voices[k].idle {
                self.voices[k].start(self.set, self.level);
                self.cur = k;
                self.waiting = None;
            }
        }
        let mut any = false;
        for v in &mut self.voices {
            v.run(l, r, out_l, out_r);
            any |= !v.idle;
        }
        // Ducking: full `duck_db` at the threshold, none 12 dB under it.
        let x = ((key_db - s[DLY_DUCK_AT] + 12.0) / 12.0).clamp(0.0, 1.0);
        let to = if s[DLY_DUCK] > 0.0 { 10f32.powf(-s[DLY_DUCK] * x * x * (3.0 - 2.0 * x) / 20.0) } else { 1.0 };
        let next = if (to as f64 - self.duck.at).abs() < 1e-4 { to as f64 } else { self.duck.at + 0.3 * (to as f64 - self.duck.at) };
        self.duck.to(next, l.len());
        if any && (self.duck.at != 1.0 || self.duck.step != 0.0) {
            for (a, b) in out_l.iter_mut().zip(out_r.iter_mut()) {
                let g = self.duck.next() as f32;
                *a *= g;
                *b *= g;
            }
        }
        self.duck.at = next;
        any
    }

    pub fn kill(&mut self) {
        self.voices.iter_mut().for_each(Voice::stop);
        self.waiting = None;
        if self.on {
            self.voices[self.cur].start(self.set, self.level);
        }
    }

    #[cfg(test)]
    pub fn ringing(&self) -> usize {
        self.voices.iter().filter(|v| !v.idle).count()
    }
}
