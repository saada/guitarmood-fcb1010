//! `rigd metronome OUT_L OUT_R` (experiments D116): GuitarMood's metronome, a small audio client of its own beside
//! the rig, so its clicks are never time-stretched with the record (mpv's stretch strikes them twice at 50 %) and
//! the rig's own audio path isn't touched.
//!
//! GuitarMood runs it as a child and talks on stdin, one line each; the end of stdin stops it, so it can't outlive
//! the app:
//!     sound PLAIN.wav ACCENT.wav     the two hits (mono, 48 kHz)
//!     hit T KIND GAIN                strike KIND (0 plain, 1 beat 1) so it's heard at monotonic time T (s)
//!     clear                          forget the hits not yet struck (a pause, a jump, a new speed)
//!     quit
//! The audio thread takes commands from a lock-free ring and allocates nothing: a replaced sound goes back
//! through a second ring to be freed.

use std::io::BufRead;
use std::path::Path;

use anyhow::{Context, Result};

use crate::ears::monotonic_ns;

const HITS: usize = 64;
const VOICES: usize = 8;
const LATE_S: f64 = 0.030; // a hit this late is dropped: a click off the beat is worse than none

type Sounds = Box<[Vec<f32>; 2]>;

pub enum Cmd {
    Sounds(Sounds),
    Hit { t: f64, kind: u8, gain: f32 },
    Clear,
}

#[derive(Clone, Copy)]
struct Hit {
    t: f64,
    kind: u8,
    gain: f32,
}

#[derive(Clone, Copy)]
struct Voice {
    at: usize, // the next sample of its sound
    kind: u8,
    gain: f32,
}

/// What strikes: pure of the audio server, so it's tested on plain buffers.
pub struct Clicker {
    sounds: Option<Sounds>,
    hits: [Option<Hit>; HITS],
    voices: [Option<Voice>; VOICES],
}

impl Clicker {
    pub fn new() -> Self {
        Clicker { sounds: None, hits: [None; HITS], voices: [None; VOICES] }
    }

    /// -> the sounds this replaces, to be freed elsewhere.
    pub fn command(&mut self, c: Cmd) -> Option<Sounds> {
        match c {
            Cmd::Sounds(s) => {
                self.voices = [None; VOICES]; // a ring-out of the old sound would read the new one's samples
                return self.sounds.replace(s);
            }
            Cmd::Hit { t, kind, gain } => {
                if let Some(slot) = self.hits.iter_mut().find(|h| h.is_none()) {
                    *slot = Some(Hit { t, kind: kind.min(1), gain });
                }
            }
            Cmd::Clear => self.hits = [None; HITS],
        }
        None
    }

    /// One cycle whose first sample is heard at monotonic `t0` (s), at `sr`. Realtime-safe.
    pub fn process(&mut self, t0: f64, sr: f64, out: &mut [f32]) {
        out.fill(0.0);
        let Some(sounds) = &self.sounds else { return };
        for v in self.voices.iter_mut() {
            strike(v, sounds, 0, out);
        }
        for slot in self.hits.iter_mut() {
            let Some(h) = *slot else { continue };
            let i = ((h.t - t0) * sr).round();
            if i >= out.len() as f64 {
                continue;
            }
            *slot = None;
            if i < -LATE_S * sr {
                continue;
            }
            let mut v = Some(Voice { at: 0, kind: h.kind, gain: h.gain });
            strike(&mut v, sounds, i.max(0.0) as usize, out);
            if let (Some(_), Some(free)) = (v, self.voices.iter_mut().find(|x| x.is_none())) {
                *free = v;
            }
        }
    }
}

fn strike(slot: &mut Option<Voice>, sounds: &Sounds, from: usize, out: &mut [f32]) {
    let Some(v) = slot else { return };
    let x = &sounds[v.kind as usize];
    let n = (x.len() - v.at.min(x.len())).min(out.len() - from);
    for (o, s) in out[from..from + n].iter_mut().zip(&x[v.at..v.at + n]) {
        *o += s * v.gain;
    }
    v.at += n;
    if v.at >= x.len() {
        *slot = None;
    }
}

struct Handler {
    clicker: Clicker,
    commands: rtrb::Consumer<Cmd>,
    freed: rtrb::Producer<Sounds>,
    out: [jack::Port<jack::AudioOut>; 2],
}

impl jack::ProcessHandler for Handler {
    fn process(&mut self, c: &jack::Client, ps: &jack::ProcessScope) -> jack::Control {
        while let Ok(cmd) = self.commands.pop() {
            if let Some(old) = self.clicker.command(cmd) {
                let _ = self.freed.push(old);
            }
        }
        // the cycle's start on the monotonic clock, plus the way to the interface's output
        let start = match ps.cycle_times() {
            Ok(t) if t.current_usecs > 0 => t.current_usecs as f64 * 1e-6,
            _ => monotonic_ns() as f64 * 1e-9,
        };
        let way = self.out[0].get_latency_range(jack::LatencyType::Playback).map_or(0, |r| r.1) as f64;
        let sr = c.sample_rate() as f64;
        let [l, r] = &mut self.out;
        let l = l.as_mut_slice(ps);
        self.clicker.process(start + way / sr, sr, l);
        r.as_mut_slice(ps).copy_from_slice(l);
        jack::Control::Continue
    }
}

fn load(path: &str) -> Result<Vec<f32>> {
    let (mut chans, rate) = crate::rig::read_wav(Path::new(path))?;
    anyhow::ensure!(rate == crate::RATE && !chans.is_empty(), "{path}: want 48 kHz, got {rate}");
    Ok(chans.swap_remove(0))
}

pub fn parse(line: &str) -> Result<Option<Cmd>> {
    let w: Vec<&str> = line.trim_end().split('\t').collect();
    Ok(Some(match w.as_slice() {
        ["sound", plain, accent] => Cmd::Sounds(Box::new([load(plain)?, load(accent)?])),
        ["hit", t, kind, gain] => Cmd::Hit { t: t.parse()?, kind: kind.parse()?, gain: gain.parse::<f32>()?.clamp(0.0, 2.8) },
        ["clear"] => Cmd::Clear,
        ["quit"] => return Ok(None),
        _ => anyhow::bail!("metronome: {line:?}?"),
    }))
}

pub fn run(outs: [&str; 2]) -> Result<()> {
    let c = crate::client("GuitarMood-Metronome")?;
    let (mut tx, commands) = rtrb::RingBuffer::<Cmd>::new(256);
    let (freed, mut old) = rtrb::RingBuffer::<Sounds>::new(16);
    let out = [c.register_port("out_l", jack::AudioOut::default())?, c.register_port("out_r", jack::AudioOut::default())?];
    let active = c.activate_async((), Handler { clicker: Clicker::new(), commands, freed, out }).context("the metronome's client")?;
    let me = active.as_client().name().to_string(); // the server may have changed it: another one runs
    crate::link(active.as_client(), &format!("{me}:out_l"), outs[0]);
    crate::link(active.as_client(), &format!("{me}:out_r"), outs[1]);
    println!("ready");
    for line in std::io::stdin().lock().lines() {
        match parse(&line?) {
            Ok(Some(cmd)) => {
                let _ = tx.push(cmd); // a full ring drops a click, never blocks
            }
            Ok(None) => break,
            Err(e) => eprintln!("{e:#}"),
        }
        while old.pop().is_ok() {}
    }
    let _ = active.deactivate();
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ready() -> Clicker {
        let mut c = Clicker::new();
        c.command(Cmd::Sounds(Box::new([vec![1.0, 0.5, 0.25], vec![2.0; 6]])));
        c
    }

    #[test]
    fn a_hit_lands_on_its_sample_and_rings_into_the_next_cycle() {
        let mut c = ready();
        c.command(Cmd::Hit { t: 10.0 + 6.0 / 1000.0, kind: 0, gain: 0.5 });
        let mut out = [9.0; 4];
        c.process(10.0, 1000.0, &mut out);
        assert_eq!(out, [0.0; 4]); // two samples into the next cycle
        c.process(10.004, 1000.0, &mut out);
        assert_eq!(out, [0.0, 0.0, 0.5, 0.25]);
        c.process(10.008, 1000.0, &mut out);
        assert_eq!(out, [0.125, 0.0, 0.0, 0.0]);
    }

    #[test]
    fn a_hit_long_past_is_dropped_and_a_hair_late_strikes_at_once() {
        let mut c = ready();
        c.command(Cmd::Hit { t: 9.9, kind: 0, gain: 1.0 });
        c.command(Cmd::Hit { t: 9.99, kind: 1, gain: 1.0 });
        let mut out = [0.0; 4];
        c.process(10.0, 1000.0, &mut out);
        assert_eq!(out, [2.0; 4]);
    }

    #[test]
    fn clear_forgets_what_has_not_struck_and_a_new_sound_hands_back_the_old() {
        let mut c = ready();
        c.command(Cmd::Hit { t: 10.0, kind: 0, gain: 1.0 });
        c.command(Cmd::Clear);
        let mut out = [0.0; 4];
        c.process(10.0, 1000.0, &mut out);
        assert_eq!(out, [0.0; 4]);
        assert!(c.command(Cmd::Sounds(Box::new([vec![1.0], vec![1.0]]))).is_some());
    }

    #[test]
    fn lines_parse_and_nonsense_is_an_error() {
        assert!(matches!(parse("hit\t12.5\t1\t0.7"), Ok(Some(Cmd::Hit { kind: 1, .. }))));
        assert!(matches!(parse("clear"), Ok(Some(Cmd::Clear))));
        assert!(matches!(parse("quit"), Ok(None)));
        assert!(parse("hit x").is_err());
    }
}
