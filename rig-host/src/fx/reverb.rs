//! The reverb: a send into real rooms and plates. Each impulse response of the config has its own
//! convolver, loaded at the start, so a sound change only moves the send: the old room rings out
//! by itself while the new one takes over.

use anyhow::{ensure, Context, Result};
use serde::Deserialize;

use super::convolver::Convolver;
use super::dsp::*;
use super::params::*;

/// Rooms still ringing beside the current one. An older one fades out.
const RINGING: usize = 2;
const PRE_XFADE: u32 = 960;

#[derive(Debug, Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct IrCfg {
    pub name: String,
    pub file: String,
    /// Cut to this long, the last tenth faded out.
    #[serde(default = "seconds")]
    pub seconds: f32,
}

fn seconds() -> f32 {
    2.5
}

/// A sinc resampler for loading (Hann, 32 zero crossings a side): the rig runs at 48 kHz.
fn resample(x: &[f32], rate: u32) -> Vec<f32> {
    if rate == SR as u32 {
        return x.to_vec();
    }
    let ratio = rate as f64 / SR as f64;
    let cut = (1.0 / ratio).min(1.0);
    let half = 32.0 / cut;
    (0..(x.len() as f64 / ratio) as usize).map(|i| {
        let at = i as f64 * ratio;
        let (from, to) = ((at - half).ceil().max(0.0) as usize, ((at + half) as usize).min(x.len() - 1));
        (from..=to).map(|k| {
            let d = at - k as f64;
            let s = std::f64::consts::PI * d * cut;
            let sinc = if s.abs() < 1e-9 { 1.0 } else { s.sin() / s };
            x[k] as f64 * cut * sinc * (0.5 + 0.5 * (std::f64::consts::PI * d / half).cos())
        }).sum::<f64>() as f32
    }).collect()
}

/// An impulse response ready to play: 48 kHz, its silent start dropped, cut to length, and at unit
/// level: `reverb.db` is the reverb's energy against the dry guitar's. The level is taken over a
/// guitar's spectrum (100 Hz - 2 kHz, falling), not the IR's full band.
pub fn prepare(mut ch: Vec<Vec<f32>>, rate: u32, seconds: f32) -> Result<Vec<Vec<f32>>> {
    ensure!(matches!(ch.len(), 1 | 2 | 4), "{} channels: an impulse response has 1, 2 or 4 (LL LR RL RR)", ch.len());
    ch.iter_mut().for_each(|c| *c = resample(c, rate));
    let peak = ch.iter().flatten().fold(0.0f32, |m, x| m.max(x.abs()));
    ensure!(peak > 0.0, "it is silent");
    let first = ch.iter().filter_map(|c| c.iter().position(|x| x.abs() > peak * 0.01)).min().unwrap_or(0);
    let len = ch[0].len().min(first + (seconds * SR) as usize) - first;
    for c in &mut ch {
        *c = c[first..first + len].to_vec();
        let fade = (len / 10).max(1);
        for i in 0..fade {
            c[len - fade + i] *= 0.5 * (1.0 + (std::f32::consts::PI * (i + 1) as f32 / fade as f32).cos());
        }
    }
    let weigh = |c: &[f32]| -> f32 {
        let (mut hp, mut lp) = (RustFilter::new(Cut::Low, false), RustFilter::new(Cut::High, true));
        hp.start(100.0, false);
        lp.start(2000.0, true);
        c.iter().map(|x| lp.run(hp.run([*x; 2]))[0].powi(2)).sum()
    };
    let mut click = vec![0.0; 4800];
    click[0] = 1.0;
    let outs = if ch.len() == 1 { 1.0 } else { 2.0 };
    let g = (weigh(&click) * outs / ch.iter().map(|c| weigh(c)).sum::<f32>()).sqrt();
    ch.iter_mut().flatten().for_each(|x| *x *= g);
    Ok(ch)
}

struct Room {
    conv: Convolver,
    pre: [Line; 2],
    pre_at: usize,
    pre_old: usize,
    pre_fade: u32,
    lc: Filter,
    hc: Filter,
    send: Lin,
    out: Lin,
    /// Samples until everything that went in has come out (0 = nothing inside).
    left: usize,
    len: usize,
    /// Counts up while it isn't the current room.
    age: u32,
    /// Asked for while it was fading out.
    again: f32,
}

pub struct Reverb {
    rooms: Vec<Room>,
    cur: usize,
    frames: Vec<[f32; 2]>,
    send_l: Vec<f32>,
    send_r: Vec<f32>,
    wet_l: Vec<f32>,
    wet_r: Vec<f32>,
}

impl Reverb {
    /// `irs`: prepared impulse responses. `block`: the convolvers' partition.
    pub fn new(irs: &[Vec<Vec<f32>>], block: usize, max_frames: usize) -> Result<Self> {
        let mut rooms = vec![];
        for ir in irs {
            let conv = Convolver::new(ir, block, max_frames).context("convolver")?;
            rooms.push(Room {
                conv, pre: [Line::new(16384), Line::new(16384)], pre_at: 0, pre_old: 0, pre_fade: 0,
                lc: Filter::new(Cut::Low, false), hc: Filter::new(Cut::High, false), send: Lin::new(0.0), out: Lin::new(1.0),
                left: 0, len: ir[0].len(), age: 0, again: 0.0,
            });
        }
        Ok(Reverb { rooms, cur: 0, frames: vec![[0.0; 2]; max_frames], send_l: vec![0.0; max_frames], send_r: vec![0.0; max_frames], wet_l: vec![0.0; max_frames], wet_r: vec![0.0; max_frames] })
    }

    pub fn set(&mut self, s: &Scene) {
        if self.rooms.is_empty() {
            return;
        }
        if s[REV_ON] < 0.5 {
            // Off: the room rings out as it was, whatever this scene says about it.
            self.rooms[self.cur].send.set(0.0);
            self.rooms[self.cur].again = 0.0;
            return;
        }
        let cur = (s[REV_IR] as usize).min(self.rooms.len() - 1);
        let level = gain(s[REV_DB]);
        if cur != self.cur {
            for r in &mut self.rooms {
                r.age = r.age.saturating_add(1);
            }
            self.rooms[self.cur].send.set(0.0);
            self.rooms[self.cur].age = 0;
            self.rooms[self.cur].again = 0.0;
            self.cur = cur;
        }
        let r = &mut self.rooms[cur];
        let pre = (s[REV_PRE] * SR / 1000.0).round() as usize;
        if r.left == 0 && r.send.is(0.0) {
            r.lc.start(s[REV_LC], false);
            r.hc.start(s[REV_HC], false);
            (r.pre_at, r.pre_fade) = (pre, 0);
            r.pre.iter_mut().for_each(Line::clear);
        }
        r.lc.set(s[REV_LC]);
        r.hc.set(s[REV_HC]);
        if pre != r.pre_at {
            (r.pre_old, r.pre_at, r.pre_fade) = (r.pre_at, pre, PRE_XFADE);
        }
        if r.out.to == 0.0 {
            r.again = level; // still fading out for another room: it starts clean after that
        } else {
            r.send.set(level);
        }
    }

    /// The whole block: the dry guitar and the delay's part of it in, the room added to `out`.
    #[allow(clippy::too_many_arguments)]
    pub fn run(&mut self, l: &[f32], r: &[f32], dly_l: &[f32], dly_r: &[f32], from_delay: (f32, f32), out_l: &mut [f32], out_r: &mut [f32]) {
        let n = l.len();
        // Too many rooms at once: the one left longest ago fades out.
        let ringing = |r: &Room| r.left > 0 && r.out.to == 1.0;
        let cur = self.cur;
        if self.rooms.iter().enumerate().filter(|(i, r)| *i != cur && ringing(r)).count() > RINGING {
            if let Some((_, r)) = self.rooms.iter_mut().enumerate().filter(|(i, r)| *i != cur && ringing(r)).max_by_key(|(_, r)| r.age) {
                r.out.set(0.0);
            }
        }
        for room in &mut self.rooms {
            let fed = !room.send.is(0.0);
            if !fed && room.left == 0 {
                continue;
            }
            let (sl, sr) = (&mut self.send_l[..n], &mut self.send_r[..n]);
            let mut loud = false;
            let dd = (from_delay.1 - from_delay.0) / n as f32;
            let frames = &mut self.frames[..n];
            if fed {
                for (i, x) in frames.iter_mut().enumerate() {
                    let d = from_delay.0 + dd * i as f32;
                    *x = [l[i] + d * dly_l[i], r[i] + d * dly_r[i]];
                }
                room.lc.block_then(&mut room.hc, frames);
                frames.iter_mut().for_each(|x| {
                    let g = room.send.next();
                    *x = x.map(|v| v * g);
                });
            } else {
                frames.fill([0.0; 2]);
                for _ in (0..n).step_by(CTRL) {
                    room.lc.tick();
                    room.hc.tick();
                }
            }
            for (i, x) in frames.iter().enumerate() {
                let f = room.pre_fade as f32 / PRE_XFADE as f32;
                room.pre_fade = room.pre_fade.saturating_sub(1);
                for (line, (x, y)) in room.pre.iter_mut().zip(x.iter().zip([&mut sl[i], &mut sr[i]])) {
                    line.push(if x.abs() < TINY { 0.0 } else { *x });
                    *y = line.at(room.pre_at + 1);
                    if f > 0.0 {
                        *y += f * (line.at(room.pre_old + 1) - *y);
                    }
                    loud |= x.abs() >= TINY;
                }
            }
            if loud {
                room.left = room.len + room.pre_at.max(room.pre_old) + PRE_XFADE as usize + Convolver::DRAIN + n;
            }
            if room.left > 0 {
                let (wl, wr) = (&mut self.wet_l[..n], &mut self.wet_r[..n]);
                room.conv.process([sl, sr], [&mut *wl, &mut *wr]);
                for i in 0..n {
                    let o = room.out.next();
                    out_l[i] += o * wl[i];
                    out_r[i] += o * wr[i];
                }
                room.left = room.left.saturating_sub(n);
            }
            if room.out.is(0.0) {
                room.clear();
                room.send.set(room.again);
            }
        }
    }

    /// Empty one room (a little clearing), for a muted section. -> whether there was one.
    pub fn kill_one(&mut self) -> bool {
        for r in &mut self.rooms {
            if r.left > 0 {
                r.clear();
                return true;
            }
        }
        false
    }

    #[cfg(test)]
    pub fn ringing(&self) -> usize {
        self.rooms.iter().filter(|r| r.left > 0).count()
    }
}

impl Room {
    fn clear(&mut self) {
        self.conv.clear();
        self.pre.iter_mut().for_each(Line::clear);
        self.lc.forget();
        self.hc.forget();
        self.left = 0;
        self.out.snap(1.0);
        let to = self.send.to; // what comes next fades in
        self.send.snap(0.0);
        self.send.set(to);
    }
}
