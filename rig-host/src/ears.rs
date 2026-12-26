//! rigd's ears (experiments D112): GuitarMood's live note judge and tuner hear the guitar inside the
//! host, from the samples rigd-front already has, instead of through a recorder process of their own.
//!
//! - The tap (`Tap::write`, on rigd-front's audio thread): while anyone listens, each cycle's guitar
//!   samples go into a lock-free ring, with a stamp (the stream index of its last sample and the
//!   monotonic time the cycle reached rigd). Nothing there allocates, locks, logs or blocks; with
//!   nobody listening it only counts samples. A full ring drops the cycle and counts it.
//! - The ears thread (`rigd-ears`, idle scheduling class like every background job, D66, so it never
//!   takes a core from the realtime audio threads): drains the ring and runs, per listener, the
//!   onset detector (detect.rs, live_judge.Detector) or the tuner's estimator (pitch.rs, tuner.py).
//!   Asleep, blocked on a channel, while nobody listens.
//! - The socket (`ears.sock` beside the config, named in state.json as "ears"): a listener connects,
//!   sends one line, and reads JSON lines back.
//!     judge [SPEED]   onsets as live_judge.py serve sends them, plus the clock:
//!                     {"o": [{"i", "midi", "db", "env"}...]?, "p": samples processed, "cpu": this
//!                     thread's CPU s, "t": monotonic s, "c": [end index, monotonic s it arrived],
//!                     "drop": samples the ring dropped} on every onset and at least every 1024 samples.
//!                     Later lines: `speed X` (the song's speed), `quit`.
//!     tuner           {"hz": Hz or 0, "db": level, "c": [...]} for every hop of 1024 samples (tuner.py's).
//!   live_bridge.py and tuner.py use it when rigd offers it (rig_host.ears), else their Python path.

use std::io::{BufRead, BufReader, Write};
use std::os::unix::io::AsRawFd;
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::mpsc::{channel, Receiver, Sender, TryRecvError};
use std::sync::Arc;
use std::time::Duration;

use anyhow::{Context, Result};

use crate::blood::{Detector, Tuner};
use crate::detect::Onset;
use crate::pitch;

const RING_S: usize = 2; // seconds of guitar the ring holds while the ears thread catches up
const STAMPS: usize = 4096;
const BEAT: usize = 1024; // samples between heartbeats (~21 ms), as live_judge.serve
const MAX_BLOCK: usize = 8192;
const POLL: Duration = Duration::from_millis(2);

/// A cycle's samples in the ring: the stream index just past its last sample, its length, and the
/// monotonic time (ns) the cycle reached rigd.
#[derive(Clone, Copy, Default, Debug)]
pub struct Stamp {
    pub end: u64,
    pub n: u32,
    pub t_ns: u64,
}

/// CLOCK_MONOTONIC in ns (vDSO: no syscall, safe on an audio thread). Python's time.monotonic().
pub fn monotonic_ns() -> u64 {
    let mut ts = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    unsafe { libc::clock_gettime(libc::CLOCK_MONOTONIC, &mut ts) };
    ts.tv_sec as u64 * 1_000_000_000 + ts.tv_nsec as u64
}

fn thread_cpu_s() -> f64 {
    let mut ts = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    unsafe { libc::clock_gettime(libc::CLOCK_THREAD_CPUTIME_ID, &mut ts) };
    ts.tv_sec as f64 + ts.tv_nsec as f64 * 1e-9
}

/// The audio thread's end.
pub struct Tap {
    on: Arc<AtomicBool>,
    samples: rtrb::Producer<f32>,
    stamps: rtrb::Producer<Stamp>,
    next: u64,
    dropped: Arc<AtomicU64>,
}

impl Tap {
    /// One cycle of the guitar. Realtime-safe: atomics, a clock read and copies into preallocated rings.
    pub fn write(&mut self, x: &[f32]) {
        let n = x.len();
        self.next += n as u64;
        if !self.on.load(Ordering::Acquire) {
            return;
        }
        if self.samples.slots() < n || self.stamps.slots() < 1 {
            self.dropped.fetch_add(n as u64, Ordering::Relaxed);
            return;
        }
        let t_ns = monotonic_ns();
        let Ok(chunk) = self.samples.write_chunk_uninit(n) else { return };
        chunk.fill_from_iter(x.iter().copied());
        let _ = self.stamps.push(Stamp { end: self.next, n: n as u32, t_ns });
    }
}

/// One listener.
enum Kind {
    Judge { det: Detector, since: usize },
    Tuner { est: Tuner },
}

struct Client {
    stream: UnixStream,
    kind: Kind,
    inbuf: Vec<u8>,
    dead: bool,
    out: Vec<Onset>,
    readings: Vec<(f64, f64)>,
}

impl Client {
    fn new(stream: UnixStream, first: &str, sr: f64) -> Option<Client> {
        let mut words = first.split_whitespace();
        let kind = match words.next()? {
            "judge" => {
                let speed = words.next().and_then(|s| s.parse().ok()).unwrap_or(1.0);
                Kind::Judge { det: Detector::new(sr, speed), since: 0 }
            }
            "tuner" => Kind::Tuner { est: Tuner::new(sr) },
            _ => return None,
        };
        let _ = stream.set_write_timeout(Some(Duration::from_secs(1)));
        Some(Client { stream, kind, inbuf: vec![], dead: false, out: vec![], readings: vec![] })
    }

    fn send(&mut self, v: serde_json::Value) {
        let mut line = v.to_string();
        line.push('\n');
        if self.stream.write_all(line.as_bytes()).is_err() {
            self.dead = true; // gone, or not reading: it can connect again
        }
    }

    /// Commands waiting on the socket, without blocking.
    fn commands(&mut self) {
        let mut buf = [0u8; 256];
        loop {
            let got = unsafe {
                libc::recv(self.stream.as_raw_fd(), buf.as_mut_ptr() as *mut libc::c_void, buf.len(), libc::MSG_DONTWAIT)
            };
            if got == 0 {
                self.dead = true; // the listener closed
                return;
            }
            if got < 0 {
                let e = std::io::Error::last_os_error();
                if e.kind() != std::io::ErrorKind::WouldBlock && e.kind() != std::io::ErrorKind::Interrupted {
                    self.dead = true;
                }
                break;
            }
            self.inbuf.extend_from_slice(&buf[..got as usize]);
        }
        while let Some(k) = self.inbuf.iter().position(|&b| b == b'\n') {
            let line: Vec<u8> = self.inbuf.drain(..=k).collect();
            let line = String::from_utf8_lossy(&line);
            let mut w = line.split_whitespace();
            match (w.next(), w.next().and_then(|s| s.parse::<f64>().ok())) {
                (Some("speed"), Some(s)) => {
                    if let Kind::Judge { det, .. } = &mut self.kind {
                        det.set_speed(s);
                    }
                }
                (Some("quit"), _) => self.dead = true,
                _ => {}
            }
        }
    }

    fn feed(&mut self, st: Stamp, x: &[f32], dropped: u64) {
        let clock = serde_json::json!([st.end, st.t_ns as f64 * 1e-9]);
        match &mut self.kind {
            Kind::Judge { det, since } => {
                self.out.clear();
                det.feed(st.end as i64 - x.len() as i64, x, &mut self.out);
                *since += x.len();
                if self.out.is_empty() && *since < BEAT {
                    return;
                }
                *since = 0;
                let mut m = serde_json::json!({"p": det.processed(), "cpu": pitch::round_to(thread_cpu_s(), 4),
                                               "t": pitch::round_to(monotonic_ns() as f64 * 1e-9, 4), "c": clock, "drop": dropped});
                if !self.out.is_empty() {
                    m["o"] = self.out.iter().map(Onset::json).collect();
                }
                self.send(m);
            }
            Kind::Tuner { est } => {
                self.readings.clear();
                est.feed(x, &mut self.readings);
                let readings = std::mem::take(&mut self.readings);
                for &(hz, db) in &readings {
                    self.send(serde_json::json!({"hz": hz, "db": db, "c": clock}));
                }
                self.readings = readings;
            }
        }
    }
}

/// The running ears: where they listen, and the flag the audio thread reads.
pub struct Ears {
    pub socket: PathBuf,
    #[allow(dead_code)] // read by the tests
    on: Arc<AtomicBool>,
}

impl Ears {
    #[allow(dead_code)]
    pub fn listening(&self) -> bool {
        self.on.load(Ordering::Acquire)
    }
}

impl Drop for Ears {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.socket);
    }
}

fn idle_class() {
    let p = libc::sched_param { sched_priority: 0 };
    unsafe {
        libc::sched_setscheduler(0, libc::SCHED_IDLE, &p); // this thread only (Linux: 0 = the caller)
    }
}

/// Start the ears on `socket` (an old one there is replaced). -> the audio thread's tap.
pub fn spawn(socket: &Path, sr: f64) -> Result<(Tap, Ears)> {
    let _ = std::fs::remove_file(socket);
    let listener = UnixListener::bind(socket).with_context(|| format!("listening on {}", socket.display()))?;
    let (samples, samples_out) = rtrb::RingBuffer::<f32>::new(RING_S * sr as usize);
    let (stamps, stamps_out) = rtrb::RingBuffer::<Stamp>::new(STAMPS);
    let on = Arc::new(AtomicBool::new(false));
    let dropped = Arc::new(AtomicU64::new(0));
    let (tx, rx) = channel::<(UnixStream, String)>();
    std::thread::Builder::new().name("rigd-ears-in".into()).spawn(move || accept(listener, tx))?;
    let (on2, dropped2) = (on.clone(), dropped.clone());
    std::thread::Builder::new().name("rigd-ears".into())
        .spawn(move || run(rx, samples_out, stamps_out, on2, dropped2, sr))?;
    Ok((Tap { on: on.clone(), samples, stamps, next: 0, dropped }, Ears { socket: socket.to_path_buf(), on }))
}

/// Each listener's first line, then it's the ears thread's.
fn accept(listener: UnixListener, tx: Sender<(UnixStream, String)>) {
    for stream in listener.incoming() {
        let Ok(stream) = stream else { continue };
        let _ = stream.set_read_timeout(Some(Duration::from_secs(2)));
        let Ok(reader) = stream.try_clone() else { continue };
        let mut first = String::new();
        if BufReader::new(reader).read_line(&mut first).is_err() {
            continue;
        }
        let _ = stream.set_read_timeout(None);
        if tx.send((stream, first)).is_err() {
            return;
        }
    }
}

fn run(rx: Receiver<(UnixStream, String)>, mut samples: rtrb::Consumer<f32>, mut stamps: rtrb::Consumer<Stamp>,
       on: Arc<AtomicBool>, dropped: Arc<AtomicU64>, sr: f64) {
    idle_class();
    let mut clients: Vec<Client> = vec![];
    let mut x = vec![0f32; MAX_BLOCK];
    let take = |samples: &mut rtrb::Consumer<f32>, st: &Stamp, x: &mut Vec<f32>| -> bool {
        let n = st.n as usize;
        if x.len() < n {
            x.resize(n, 0.0);
        }
        let Ok(chunk) = samples.read_chunk(n) else { return false };
        let (a, b) = chunk.as_slices();
        x[..a.len()].copy_from_slice(a);
        x[a.len()..n].copy_from_slice(b);
        chunk.commit_all();
        true
    };
    loop {
        if clients.is_empty() {
            on.store(false, Ordering::Release);
            let Ok((stream, first)) = rx.recv() else { return };
            while let Ok(st) = stamps.pop() {
                take(&mut samples, &st, &mut x); // what was left from the last listener
            }
            if let Some(c) = Client::new(stream, &first, sr) {
                clients.push(c);
                on.store(true, Ordering::Release);
            }
            continue;
        }
        loop {
            match rx.try_recv() {
                Ok((stream, first)) => clients.extend(Client::new(stream, &first, sr)),
                Err(TryRecvError::Empty) => break,
                Err(TryRecvError::Disconnected) => return,
            }
        }
        for c in &mut clients {
            c.commands();
        }
        let mut got = false;
        while let Ok(st) = stamps.pop() {
            if !take(&mut samples, &st, &mut x) {
                break;
            }
            got = true;
            let d = dropped.load(Ordering::Relaxed);
            for c in clients.iter_mut().filter(|c| !c.dead) {
                c.feed(st, &x[..st.n as usize], d);
            }
        }
        clients.retain(|c| !c.dead);
        if !got {
            std::thread::sleep(POLL);
        }
    }
}

/// `rigd ears stdin SOCKET`: the ears with the guitar from stdin instead of the graph, for tests and
/// benches with no audio server. Frames as live_judge.frame_audio writes them (b"A", i64 start, u32 n,
/// n float32), each as one cycle into the tap; b"Q" or the end of stdin stops.
pub fn from_stdin(socket: &Path, sr: f64) -> Result<()> {
    use std::io::Read;
    let (mut tap, ears) = spawn(socket, sr)?;
    println!("ears on {}", ears.socket.display());
    std::io::stdout().flush()?;
    let mut input = std::io::stdin().lock();
    let mut head = [0u8; 13];
    let mut kind = [0u8; 1];
    let mut buf = vec![];
    loop {
        if input.read_exact(&mut kind).is_err() || kind[0] != b'A' {
            return Ok(());
        }
        input.read_exact(&mut head[..12])?;
        let n = u32::from_le_bytes(head[8..12].try_into().unwrap()) as usize;
        buf.resize(4 * n, 0);
        input.read_exact(&mut buf)?;
        let x: Vec<f32> = buf.chunks_exact(4).map(|b| f32::from_le_bytes(b.try_into().unwrap())).collect();
        tap.write(&x);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tone(n: usize, hz: f64, at: usize) -> Vec<f32> {
        (0..n).map(|i| if i < at { 0.0 } else { (0.3 * (2.0 * std::f64::consts::PI * hz * (i - at) as f64 / 48000.0).sin()) as f32 }).collect()
    }

    fn connect(path: &Path, first: &str) -> BufReader<UnixStream> {
        let mut s = UnixStream::connect(path).unwrap();
        s.write_all(first.as_bytes()).unwrap();
        s.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
        BufReader::new(s)
    }

    #[test]
    fn the_tap_only_writes_while_someone_listens_and_the_tuner_reads_a_string() {
        let path = std::env::temp_dir().join(format!("rigd-ears-{}.sock", std::process::id()));
        let (mut tap, ears) = spawn(&path, 48000.0).unwrap();
        let x = tone(48000, 110.0, 4800);
        tap.write(&x[..512]);
        assert!(!ears.listening());
        let mut r = connect(&path, "tuner\n");
        let t0 = std::time::Instant::now();
        while !ears.listening() && t0.elapsed() < Duration::from_secs(3) {
            std::thread::sleep(Duration::from_millis(5));
        }
        assert!(ears.listening());
        for b in x.chunks(512) {
            tap.write(b);
        }
        let mut hz = vec![];
        let mut line = String::new();
        while hz.len() < 46 {
            line.clear();
            r.read_line(&mut line).unwrap();
            let v: serde_json::Value = serde_json::from_str(&line).unwrap();
            hz.push(v["hz"].as_f64().unwrap());
            assert!(v["c"][0].as_u64().unwrap() % 512 == 0);
        }
        let last = hz.last().unwrap();
        assert!((last - 110.0).abs() < 0.1, "{last}");
        drop(r);
        let t0 = std::time::Instant::now();
        while ears.listening() && t0.elapsed() < Duration::from_secs(3) {
            std::thread::sleep(Duration::from_millis(5));
        }
        assert!(!ears.listening(), "nobody listens: the tap stops writing");
        drop(ears);
        assert!(!path.exists());
    }

    #[test]
    fn the_judge_gets_onsets_heartbeats_and_the_clock() {
        let path = std::env::temp_dir().join(format!("rigd-ears-j-{}.sock", std::process::id()));
        let (mut tap, ears) = spawn(&path, 48000.0).unwrap();
        let mut r = connect(&path, "judge 1.0\n");
        while !ears.listening() {
            std::thread::sleep(Duration::from_millis(5));
        }
        let mut x = tone(48000, 220.0, 24000);
        for (i, v) in x.iter_mut().enumerate().skip(24000) {
            *v *= (-((i - 24000) as f32) / 9600.0).exp(); // a plucked decay
        }
        for b in x.chunks(512) {
            tap.write(b);
            std::thread::sleep(Duration::from_micros(200));
        }
        let mut onsets = vec![];
        let mut beats = 0;
        let mut line = String::new();
        while beats < 40 {
            line.clear();
            r.read_line(&mut line).unwrap();
            let v: serde_json::Value = serde_json::from_str(&line).unwrap();
            assert!(v["c"][1].as_f64().unwrap() > 0.0 && v["p"].is_i64());
            beats += 1;
            if let Some(o) = v["o"].as_array() {
                onsets.extend(o.iter().cloned());
            }
        }
        assert_eq!(onsets.len(), 1, "{onsets:?}");
        let i = onsets[0]["i"].as_i64().unwrap();
        assert!((i - 24000).abs() < 48 * 30, "{i}");
        assert_eq!((onsets[0]["midi"].as_f64().unwrap().round() as i64) % 12, 9); // A
    }
}
