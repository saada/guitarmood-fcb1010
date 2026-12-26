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

/// What names a Blood library: the effects (fx/library.rs), and the shifter, the tuner and the onsets (blood.rs).
const LIBS: [&str; 2] = ["RIGD_FX_LIB", "RIGD_DSP_LIB"];

/// The note that a run uses Blood libraries, and which. It's gone after a run that ended well, so if it's there at the start,
/// the last run died with them. Nothing says which one hung, so none of them gets another run.
pub struct Trial(PathBuf);

impl Trial {
    /// Before any thread starts, because it may change the environment. `beside`: rigd's config.
    pub fn begin(beside: &Path) -> Option<Trial> {
        let mut libs = Vec::new();
        for var in LIBS {
            let Some(lib) = std::env::var_os(var).filter(|p| !p.is_empty()) else { continue };
            match std::fs::metadata(&lib) {
                // A library built anew gets a new chance.
                Ok(m) => libs.push(format!("{} {} {:?}\n", Path::new(&lib).display(), m.len(), m.modified().ok())),
                Err(e) => {
                    eprintln!("rigd: Rust in place of {var}: {}: {e}", Path::new(&lib).display());
                    std::env::remove_var(var);
                }
            }
        }
        if libs.is_empty() {
            return None;
        }
        let note = beside.with_file_name("blood-libs-in-use");
        match Self::try_begin(&libs.concat(), &note) {
            Ok(()) => Some(Trial(note)),
            Err(why) => {
                eprintln!("rigd: effects, shifter, tuner and onsets: all in Rust: {why}");
                for var in LIBS {
                    std::env::remove_var(var);
                }
                None
            }
        }
    }

    fn try_begin(libs: &str, note: &Path) -> Result<(), String> {
        if std::fs::read_to_string(note).is_ok_and(|t| t == libs) {
            return Err(format!("the last run died with these Blood libraries. To try them again, build one anew or delete {}", note.display()));
        }
        std::fs::write(note, libs).map_err(|e| format!("{}: {e}", note.display()))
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

    /// The only test that changes these variables, and no other test may read them meanwhile: it runs in a process of its own.
    #[test]
    fn libraries_that_took_rigd_down_get_no_second_run() {
        const CHILD: &str = "RIGD_TRIAL_TEST";
        if std::env::var_os(CHILD).is_none() {
            let me = std::process::Command::new(std::env::current_exe().unwrap())
                .args(["--exact", "watch::tests::libraries_that_took_rigd_down_get_no_second_run"]).env(CHILD, "1").output().unwrap();
            assert!(me.status.success(), "{}", String::from_utf8_lossy(&me.stdout));
            return;
        }
        let dir = std::env::temp_dir().join(format!("rigd-watch-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let (fx, dsp, cfg) = (dir.join("fx.so"), dir.join("dsp.so"), dir.join("rigd.json"));
        std::fs::write(&fx, "one").unwrap();
        std::fs::write(&dsp, "one").unwrap();
        // -> which libraries the run gets, and the run
        let start = |vars: &[(&str, &Path)]| {
            LIBS.iter().for_each(|v| std::env::remove_var(v));
            vars.iter().for_each(|(v, p)| std::env::set_var(v, p));
            let run = Trial::begin(&cfg);
            (LIBS.map(|v| std::env::var_os(v).is_some()), run)
        };
        let both: &[(&str, &Path)] = &[("RIGD_FX_LIB", &fx), ("RIGD_DSP_LIB", &dsp)];
        assert_eq!(start(both).0, [true, true]);
        assert_eq!(start(both).0, [false, false], "the last run never ended");
        assert_eq!(start(both).0, [false, false], "nor may a third start try them");
        std::fs::write(&dsp, "another").unwrap();
        let (got, run) = start(both);
        assert_eq!(got, [true, true], "one of them built anew");
        run.unwrap().end();
        assert_eq!(start(both).0, [true, true], "a run that ended well");
        // Each library alone, and a library that isn't there doesn't cost the other one.
        for (i, one) in both.iter().enumerate() {
            let want = [i == 0, i == 1];
            assert_eq!(start(&[*one]).0, want);
            assert_eq!(start(&[*one]).0, [false, false]);
            let _ = std::fs::remove_file(cfg.with_file_name("blood-libs-in-use"));
            let none = dir.join("none");
            assert_eq!(start(&[*one, (LIBS[1 - i], &none)]).0, want);
            let _ = std::fs::remove_file(cfg.with_file_name("blood-libs-in-use"));
        }
        assert!(start(&[]).1.is_none());
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
