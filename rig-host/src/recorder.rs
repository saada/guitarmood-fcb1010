//! The rig's recorder: what Qtractor's armed tracks recorded, driven by the same MMC.
//! - Rig Print: the bus's output, stereo (what the speakers get);
//! - DI: the guitar input, mono, for re-amping;
//! - Record Print: what practice.py's player sends in, stereo (the song as heard).
//!
//! `rigd-bus` hands all five channels of each cycle, interleaved, to a lock-free ring, so the files
//! stay sample-aligned. A writer thread drains it into 32-bit float WAVs named the way Qtractor
//! named its takes (`rig-Rig_Print-N.wav`), where render.py and practice.py look for them.
//! MMC: record (06) arms, play (02) starts the take if armed, stop (01) ends it, record exit (07) disarms.

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::mpsc::{Receiver, RecvTimeoutError};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use anyhow::Result;

pub const CHANNELS: usize = 5; // rig L, rig R, DI, print L, print R
const PARTS: [(&str, usize); 3] = [("Rig_Print", 2), ("DI", 1), ("Record_Print", 2)];
pub const STOP: u8 = 0x01;
pub const PLAY: u8 = 0x02;
pub const RECORD: u8 = 0x06;
pub const RECORD_EXIT: u8 = 0x07;

/// The recorder's state, shared with the audio thread and the state file.
#[derive(Default)]
pub struct Shared {
    /// The audio thread writes frames while this is set.
    pub rolling: AtomicBool,
    pub armed: AtomicBool,
    /// A take's files are open (until the writer has closed them).
    pub writing: AtomicBool,
    /// Frames the ring had no room for (the writer fell behind): a take with gaps.
    pub lost: AtomicU64,
    /// The last take's files.
    pub files: Mutex<Vec<PathBuf>>,
}

/// The audio thread's end.
pub struct Tap {
    ring: rtrb::Producer<f32>,
    shared: Arc<Shared>,
}

impl Tap {
    /// One cycle: the five channels, frame by frame. Realtime-safe.
    pub fn write(&mut self, chans: [&[f32]; CHANNELS]) {
        if !self.shared.rolling.load(Ordering::Acquire) {
            return;
        }
        let n = chans[0].len();
        let Ok(mut chunk) = self.ring.write_chunk_uninit(n * CHANNELS) else {
            self.shared.lost.fetch_add(n as u64, Ordering::Relaxed);
            return;
        };
        let (a, b) = chunk.as_mut_slices();
        for (k, slot) in a.iter_mut().chain(b.iter_mut()).enumerate() {
            slot.write(chans[k % CHANNELS][k / CHANNELS]);
        }
        unsafe { chunk.commit_all() };
    }
}

/// The next take's file names: one number for the three parts, past any take already there.
pub fn take_paths(dir: &Path) -> Vec<PathBuf> {
    let mut n = 1;
    loop {
        let paths: Vec<PathBuf> = PARTS.iter().map(|(p, _)| dir.join(format!("rig-{p}-{n}.wav"))).collect();
        if paths.iter().all(|p| !p.exists()) {
            return paths;
        }
        n += 1;
    }
}

type Writer = hound::WavWriter<std::io::BufWriter<std::fs::File>>;

/// Start the writer thread. -> the audio thread's tap.
pub fn spawn(dir: PathBuf, rate: u32, commands: Receiver<u8>, shared: Arc<Shared>) -> Result<Tap> {
    let (ring, mut out) = rtrb::RingBuffer::<f32>::new(rate as usize * 4 * CHANNELS); // 4 s of slack
    let s = shared.clone();
    std::thread::Builder::new().name("rigd-rec".into()).spawn(move || {
        let mut writers: Vec<Writer> = vec![];
        let mut frame = [0f32; CHANNELS];
        loop {
            let cmd = match commands.recv_timeout(Duration::from_millis(50)) {
                Ok(c) => Some(c),
                Err(RecvTimeoutError::Timeout) => None,
                Err(RecvTimeoutError::Disconnected) => return,
            };
            match cmd {
                Some(RECORD) => s.armed.store(true, Ordering::Release),
                Some(RECORD_EXIT) => s.armed.store(false, Ordering::Release),
                Some(PLAY) if s.armed.load(Ordering::Acquire) && writers.is_empty() => {
                    let paths = take_paths(&dir);
                    let opened: Result<Vec<Writer>, _> = paths.iter().zip(PARTS).map(|(p, (_, ch))| {
                        hound::WavWriter::create(p, hound::WavSpec {
                            channels: ch as u16, sample_rate: rate, bits_per_sample: 32, sample_format: hound::SampleFormat::Float,
                        })
                    }).collect();
                    match opened {
                        Ok(w) => {
                            writers = w;
                            s.writing.store(true, Ordering::Release);
                            *s.files.lock().unwrap() = paths;
                            s.lost.store(0, Ordering::Relaxed);
                            s.rolling.store(true, Ordering::Release);
                            println!("rigd: recording {}", dir.display());
                        }
                        Err(e) => eprintln!("rigd: can't record into {}: {e}", dir.display()),
                    }
                }
                Some(STOP) if !writers.is_empty() => {
                    s.rolling.store(false, Ordering::Release);
                    std::thread::sleep(Duration::from_millis(100)); // the cycle that was writing has ended
                }
                _ => {}
            }
            // drain whole frames
            while out.slots() >= CHANNELS && !writers.is_empty() {
                let Ok(chunk) = out.read_chunk(CHANNELS) else { break };
                for (f, v) in frame.iter_mut().zip(chunk) {
                    *f = v;
                }
                let _ = writers[0].write_sample(frame[0]);
                let _ = writers[0].write_sample(frame[1]);
                let _ = writers[1].write_sample(frame[2]);
                let _ = writers[2].write_sample(frame[3]);
                let _ = writers[2].write_sample(frame[4]);
            }
            if !s.rolling.load(Ordering::Acquire) && !writers.is_empty() && out.slots() < CHANNELS {
                for w in writers.drain(..) {
                    if let Err(e) = w.finalize() {
                        eprintln!("rigd: closing a take: {e}");
                    }
                }
                s.writing.store(false, Ordering::Release);
                let lost = s.lost.load(Ordering::Relaxed);
                println!("rigd: take saved{}", if lost > 0 { format!(" ({lost} frames lost)") } else { String::new() });
            }
        }
    })?;
    Ok(Tap { ring, shared })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::mpsc::channel;

    #[test]
    fn a_take_writes_three_aligned_files() {
        let dir = std::env::temp_dir().join(format!("rigd-rec-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("rig-DI-1.wav"), b"taken").unwrap(); // take 1 exists: the next is 2
        let (tx, rx) = channel();
        let shared = Arc::new(Shared::default());
        let mut tap = spawn(dir.clone(), 48000, rx, shared.clone()).unwrap();
        tap.write([&[1.0; 4], &[2.0; 4], &[3.0; 4], &[4.0; 4], &[5.0; 4]]); // not rolling: dropped
        tx.send(PLAY).unwrap(); // not armed: nothing
        tx.send(RECORD).unwrap();
        tx.send(PLAY).unwrap();
        while !shared.rolling.load(Ordering::Acquire) {
            std::thread::sleep(Duration::from_millis(5));
        }
        let ramp: Vec<f32> = (0..512).map(|i| i as f32).collect();
        let di: Vec<f32> = ramp.iter().map(|v| -v).collect();
        tap.write([&ramp, &ramp, &di, &[0.5; 512], &[0.25; 512]]);
        tx.send(STOP).unwrap();
        tx.send(RECORD_EXIT).unwrap();
        std::thread::sleep(Duration::from_millis(400));
        let read = |p: &str| -> (u16, Vec<f32>) {
            let mut r = hound::WavReader::open(dir.join(p)).unwrap();
            (r.spec().channels, r.samples::<f32>().map(|s| s.unwrap()).collect())
        };
        let (ch, rig) = read("rig-Rig_Print-2.wav");
        assert_eq!((ch, rig.len()), (2, 1024));
        assert_eq!(&rig[..4], &[0.0, 0.0, 1.0, 1.0]);
        let (ch, di) = read("rig-DI-2.wav");
        assert_eq!((ch, di.len(), di[511]), (1, 512, -511.0));
        let (_, print) = read("rig-Record_Print-2.wav");
        assert_eq!(&print[..2], &[0.5, 0.25]);
        assert!(!shared.armed.load(Ordering::Acquire));
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
