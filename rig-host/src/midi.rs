//! MIDI into rigd: an ALSA sequencer client, `rigd`, with one input port, `FCB`, where Qtractor had its
//! FCB bus. The FCB router connects its output there, and GuitarMood and `qtractor_rig.py` send to it
//! with `aseqsend`, as they did to Qtractor.
//!
//! The sequencer thread splits what arrives into short messages and publishes them on a `Broadcast`.
//! Every audio client reads them from it without locks. `rigd-front` runs first in each cycle
//! (every instance hears its output), so it fixes the cycle's messages with `Broadcast::mark`, and
//! every client takes them up to that mark: a switch lands in the same cycle everywhere.
//! MIDI Machine Control (SysEx `F0 7F <dev> 06 <cmd> F7`) goes to the recorder instead.
//! GuitarMood's retune (SysEx `F0 7D 01 <semitones + 64> F7`, 7D = non-commercial) goes on the
//! broadcast as `[PITCH, semitones + 64]`, so every TONE3000 instance takes it in the same cycle.

use std::ffi::CString;
use std::sync::atomic::{AtomicU32, AtomicU64, Ordering};
use std::sync::mpsc::Sender;
use std::sync::Arc;

use alsa::seq::{EventType, MidiEvent, PortCap, PortType, Seq};
use anyhow::{Context, Result};

const SLOTS: usize = 1024;

/// One producer (the sequencer thread), any number of realtime readers. A message is up to three
/// bytes, packed in one atomic word with its length.
pub struct Broadcast {
    slots: Box<[AtomicU32]>,
    head: AtomicU64,
    mark: AtomicU64,
}

impl Broadcast {
    pub fn new() -> Arc<Self> {
        Arc::new(Broadcast { slots: (0..SLOTS).map(|_| AtomicU32::new(0)).collect(), head: AtomicU64::new(0), mark: AtomicU64::new(0) })
    }

    /// Publish one channel message (1–3 bytes).
    pub fn push(&self, msg: &[u8]) {
        let n = msg.len().min(3);
        let mut w = (n as u32) << 24;
        for (i, b) in msg[..n].iter().enumerate() {
            w |= (*b as u32) << (16 - 8 * i);
        }
        let h = self.head.load(Ordering::Relaxed);
        self.slots[h as usize % SLOTS].store(w, Ordering::Relaxed);
        self.head.store(h + 1, Ordering::Release);
    }

    /// The cycle's messages are those published before this call (rigd-front, at its cycle's start).
    pub fn mark(&self) {
        self.mark.store(self.head.load(Ordering::Acquire), Ordering::Release);
    }

    pub fn reader(self: &Arc<Self>) -> Reader {
        Reader { bus: self.clone(), pos: self.head.load(Ordering::Acquire) }
    }
}

pub struct Reader {
    bus: Arc<Broadcast>,
    pos: u64,
}

impl Reader {
    /// Every message up to the cycle's mark (`live`: up to the newest, for rigd-front itself).
    pub fn each(&mut self, live: bool, mut f: impl FnMut(&[u8])) {
        let end = if live { self.bus.head.load(Ordering::Acquire) } else { self.bus.mark.load(Ordering::Acquire) };
        if end.saturating_sub(self.pos) > SLOTS as u64 {
            self.pos = end - SLOTS as u64; // a reader this far behind lost the oldest
        }
        while self.pos < end {
            let w = self.bus.slots[self.pos as usize % SLOTS].load(Ordering::Relaxed);
            self.pos += 1;
            let n = (w >> 24) as usize;
            let bytes = [(w >> 16) as u8, (w >> 8) as u8, w as u8];
            f(&bytes[..n.min(3)]);
        }
    }
}

/// Split decoded MIDI bytes into channel messages (no running status: the decoder is told so).
/// A 14-bit controller decodes as two CCs, MSB then LSB, as Qtractor's `qtractorMidiRpn` sees them.
pub fn split(bytes: &[u8]) -> Vec<&[u8]> {
    let mut out = vec![];
    let mut i = 0;
    while i < bytes.len() {
        let s = bytes[i];
        let len = match s & 0xF0 {
            0x80 | 0x90 | 0xA0 | 0xB0 | 0xE0 => 3,
            0xC0 | 0xD0 => 2,
            _ => {
                i += 1; // SysEx and realtime bytes aren't channel messages
                continue;
            }
        };
        if i + len <= bytes.len() {
            out.push(&bytes[i..i + len]);
        }
        i += len;
    }
    out
}

/// The broadcast's retune message: `[PITCH, semitones + 64]`. 0xF4 is an undefined System Common
/// status, so nothing from the sequencer (`split` keeps channel messages only) can look like it.
pub const PITCH: u8 = 0xF4;
/// The pitch shifter's range, in semitones (TONE3000's `pitchSemitones`).
pub const PITCH_RANGE: i32 = 24;

/// GuitarMood's retune (`F0 7D 01 <semitones + 64> F7`) -> semitones, clamped to the shifter's range.
pub fn pitch(sysex: &[u8]) -> Option<i32> {
    match sysex {
        [0xF0, 0x7D, 0x01, v, 0xF7] => Some((*v as i32 - 64).clamp(-PITCH_RANGE, PITCH_RANGE)),
        _ => None,
    }
}

/// An MMC command (`F0 7F <device> 06 <command> F7`), any device id.
pub fn mmc(sysex: &[u8]) -> Option<u8> {
    match sysex {
        [0xF0, 0x7F, _, 0x06, cmd, 0xF7] => Some(*cmd),
        _ => None,
    }
}

/// The sequencer client, on its own thread. It runs until the process exits.
pub fn spawn(client: &str, port: &str, bus: Arc<Broadcast>, mmc_to: Sender<u8>) -> Result<()> {
    let seq = Seq::open(None, Some(alsa::Direction::Capture), false).context("no ALSA sequencer")?;
    seq.set_client_name(&CString::new(client)?)?;
    seq.create_simple_port(&CString::new(port)?, PortCap::WRITE | PortCap::SUBS_WRITE, PortType::MIDI_GENERIC | PortType::APPLICATION)
        .context("creating the sequencer port")?;
    std::thread::Builder::new().name("rigd-seq".into()).spawn(move || {
        let dec = MidiEvent::new(256).expect("ALSA MIDI decoder");
        dec.enable_running_status(false);
        let mut buf = [0u8; 256];
        let mut input = seq.input();
        loop {
            let Ok(mut ev) = input.event_input() else { continue };
            if ev.get_type() == EventType::Sysex {
                let ext = ev.get_ext();
                if let Some(cmd) = ext.and_then(mmc) {
                    let _ = mmc_to.send(cmd);
                } else if let Some(st) = ext.and_then(pitch) {
                    bus.push(&[PITCH, (st + 64) as u8]);
                }
                continue;
            }
            if let Ok(n) = dec.decode(&mut buf, &mut ev) {
                for m in split(&buf[..n]) {
                    bus.push(m);
                }
            }
            dec.reset_decode();
        }
    })?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn readers_take_the_cycle_up_to_the_mark() {
        let bus = Broadcast::new();
        let (mut front, mut heavy) = (bus.reader(), bus.reader());
        bus.push(&[0xB0, 81, 127]);
        bus.push(&[0xC1, 5]);
        let mut seen = vec![];
        heavy.each(false, |m| seen.push(m.to_vec()));
        assert!(seen.is_empty(), "nothing before the front marks the cycle");
        bus.mark();
        bus.push(&[0xE0, 0, 64]); // arrives mid-cycle: next cycle for everyone
        front.each(false, |m| seen.push(m.to_vec()));
        assert_eq!(seen, vec![vec![0xB0, 81, 127], vec![0xC1, 5]]);
        seen.clear();
        heavy.each(false, |m| seen.push(m.to_vec()));
        assert_eq!(seen.len(), 2);
        bus.mark();
        seen.clear();
        heavy.each(false, |m| seen.push(m.to_vec()));
        assert_eq!(seen, vec![vec![0xE0, 0, 64]]);
    }

    #[test]
    fn a_reader_far_behind_keeps_the_newest() {
        let bus = Broadcast::new();
        let mut r = bus.reader();
        for i in 0..(SLOTS + 10) {
            bus.push(&[0xB0, 1, (i % 128) as u8]);
        }
        let mut n = 0;
        r.each(true, |_| n += 1);
        assert_eq!(n, SLOTS);
    }

    #[test]
    fn splits_control14_and_reads_mmc() {
        let msgs = split(&[0xB0, 7, 100, 0xB0, 39, 5, 0xC2, 3, 0xF8]);
        assert_eq!(msgs, vec![&[0xB0, 7, 100][..], &[0xB0, 39, 5], &[0xC2, 3]]);
        assert_eq!(mmc(&[0xF0, 0x7F, 0x7F, 0x06, 0x06, 0xF7]), Some(6));
        assert_eq!(mmc(&[0xF0, 0x7E, 0x7F, 0x06, 0x06, 0xF7]), None);
        assert_eq!(pitch(&[0xF0, 0x7D, 0x01, 60, 0xF7]), Some(-4));
        assert_eq!(pitch(&[0xF0, 0x7D, 0x01, 127, 0xF7]), Some(24)); // clamped to the shifter
        assert_eq!(pitch(&[0xF0, 0x7D, 0x02, 60, 0xF7]), None);
        assert_eq!(mmc(&[0xF0, 0x7D, 0x01, 60, 0xF7]), None);
    }
}
