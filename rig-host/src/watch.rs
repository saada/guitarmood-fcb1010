//! What happens when an audio callback never returns (experiments D131). Its thread is realtime and nothing else would ever
//! end it: the sound is gone, and rigd looks alive. So a thread of its own looks ten times a second, and after a second in
//! one callback it ends the process. systemd starts rigd again (qtractor_rig.up_rigd), without the Blood library.
//!
//! The audio side is two additions to an atomic per cycle: no lock, no allocation, no clock.

use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU32, Ordering};
use std::sync::Arc;
use std::time::Duration;

const LOOK: Duration = Duration::from_millis(100);
/// Looks in a row that find the same call still running. Looks, not a clock: after the laptop sleeps, or a stopped process
/// goes on, many seconds have passed but only one look.
const LOOKS: u32 = 10;

/// Goes up by one when a callback starts and by one when it ends: odd while it runs.
#[derive(Clone, Default)]
pub struct Beat(Arc<AtomicU32>);

pub struct Inside<'a>(&'a AtomicU32);

impl Beat {
    /// Hold the result for as long as the callback runs.
    #[must_use]
    pub fn enter(&self) -> Inside<'_> {
        self.0.fetch_add(1, Ordering::Release);
        Inside(&self.0)
    }
}

impl Drop for Inside<'_> {
    fn drop(&mut self) {
        self.0.fetch_add(1, Ordering::Release);
    }
}

/// One callback as the watching thread sees it.
#[derive(Default)]
struct Look {
    last: u32,
    same: u32,
}

impl Look {
    /// -> whether it's stuck.
    fn at(&mut self, now: u32) -> bool {
        self.same = if now % 2 == 1 && now == self.last { self.same + 1 } else { 0 };
        self.last = now;
        self.same >= LOOKS
    }
}

/// Watch these callbacks until rigd ends.
pub fn spawn(beats: Vec<(String, Beat)>) -> std::io::Result<()> {
    std::thread::Builder::new().name("rigd-watch".into()).spawn(move || {
        let mut looks: Vec<Look> = beats.iter().map(|_| Look::default()).collect();
        loop {
            std::thread::sleep(LOOK);
            for ((name, beat), look) in beats.iter().zip(&mut looks) {
                if look.at(beat.0.load(Ordering::Acquire)) {
                    eprintln!("rigd: {name}'s audio callback has been stuck for {:.0} s: ending rigd, so it can start again", (LOOK * LOOKS).as_secs_f32());
                    // No core dump: it takes seconds, and TONE3000's memory holds the owner's sign-in.
                    unsafe { libc::prctl(libc::PR_SET_DUMPABLE, 0) };
                    std::process::abort();
                }
            }
        }
    })?;
    Ok(())
}

/// The note that a run uses the Blood library. It's gone after a run that ended well, so if it's there at the start, the
/// last run died with that library.
pub struct Trial(PathBuf);

impl Trial {
    /// Before any thread starts, because it may change the environment. `beside`: rigd's config.
    pub fn begin(beside: &Path) -> Option<Trial> {
        let lib = std::env::var_os("RIGD_FX_LIB").filter(|p| !p.is_empty())?;
        let note = beside.with_file_name("fx-lib-in-use");
        match Self::try_begin(Path::new(&lib), &note) {
            Ok(()) => Some(Trial(note)),
            Err(why) => {
                eprintln!("rigd: effects: all in Rust: {why}");
                std::env::remove_var("RIGD_FX_LIB");
                None
            }
        }
    }

    fn try_begin(lib: &Path, note: &Path) -> Result<(), String> {
        let m = std::fs::metadata(lib).map_err(|e| format!("{}: {e}", lib.display()))?;
        // A library built anew gets a new chance.
        let me = format!("{} {} {:?}\n", lib.display(), m.len(), m.modified().ok());
        if std::fs::read_to_string(note).is_ok_and(|t| t == me) {
            return Err(format!("the last run died with {}. To try it again, build it anew or delete {}", lib.display(), note.display()));
        }
        std::fs::write(note, me).map_err(|e| format!("{}: {e}", note.display()))
    }

    /// rigd was asked to stop, and could.
    pub fn end(self) {
        let _ = std::fs::remove_file(self.0);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_a_callback_that_stays_inside_is_stuck() {
        let beat = Beat::default();
        let now = || beat.0.load(Ordering::Acquire);
        let mut look = Look::default();
        // no callbacks at all: an idle or suspended graph
        assert!((0..1000).all(|_| !look.at(now())));
        // inside at every look, but another call each time: a heavily loaded rig
        for _ in 0..1000 {
            let inside = beat.enter();
            assert!(!look.at(now()));
            drop(inside);
        }
        // a slow call, just under the limit; the laptop slept in it, and a sleep is no look
        let inside = beat.enter();
        assert!((0..LOOKS).all(|_| !look.at(now())));
        drop(inside);
        assert!(!look.at(now()));
        // and one that never ends
        let _inside = beat.enter();
        assert_eq!((0..100).find(|_| look.at(now())), Some(LOOKS));
    }

    #[test]
    fn a_library_that_took_rigd_down_gets_no_second_run() {
        let dir = std::env::temp_dir().join(format!("rigd-watch-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let (lib, note) = (dir.join("lib.so"), dir.join("note"));
        std::fs::write(&lib, "one").unwrap();
        assert!(Trial::try_begin(&lib, &note).is_ok());
        assert!(Trial::try_begin(&lib, &note).is_err(), "the last run never ended");
        assert!(Trial::try_begin(&lib, &note).is_err(), "nor may a third start try it");
        std::fs::write(&lib, "another").unwrap();
        assert!(Trial::try_begin(&lib, &note).is_ok(), "a new build");
        Trial(note.clone()).end();
        assert!(Trial::try_begin(&lib, &note).is_ok(), "a run that ended well");
        assert!(Trial::try_begin(&dir.join("none"), &note).is_err());
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
