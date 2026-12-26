//! The effects from ../../../blood/rigfx, a shared library loaded at start when `RIGD_FX_LIB` names one (experiments D129).
//! Without it, or when it doesn't fit, rigd plays its own effects. An effect that changes there rebuilds only the library.

use std::path::Path;

use anyhow::{ensure, Context, Result};

use super::params::{Scene, N};

/// blood/rigfx/rigfx.blood's `ABI`.
const ABI: u32 = 3;

type Block = unsafe extern "C" fn(*mut u64, *const f32, usize, *mut f32, usize, *mut f32, usize) -> u32;
type Delay = unsafe extern "C" fn(*mut u64, *const f32, usize, *const f32, usize, *const f32, usize, *const f32, usize, *mut f32, usize, *mut f32, usize) -> u32;
type Apply = unsafe extern "C" fn(*mut u64, *const f32, usize, u32) -> u32;

pub struct Library {
    /// The library's own state. Only it looks inside.
    state: Vec<u64>,
    front: Block,
    apply: Apply,
    delay: Delay,
    kill: unsafe extern "C" fn(*mut u64) -> u32,
    #[cfg(test)]
    trip: unsafe extern "C" fn(*mut u64, u32) -> u32,
    /// The block as it came, for a trap half way through.
    dry: [Vec<f32>; 2],
    /// It trapped: its state is anyone's guess, so it's never called again.
    dead: bool,
    told: bool,
    /// Where its repeats stopped.
    last: [f32; 2],
}

impl Library {
    /// `max_frames`: the longest block.
    pub fn load(path: &Path, max_frames: usize) -> Result<Self> {
        // Never unloaded: its runtime keeps per-thread state.
        let lib = Box::leak(Box::new(unsafe { libloading::Library::new(path) }.with_context(|| format!("loading {}", path.display()))?));
        unsafe {
            let abi: unsafe extern "C" fn() -> u32 = *lib.get(b"fx_abi\0")?;
            ensure!(abi() == ABI, "{}: version {}, this rigd wants {ABI}", path.display(), abi());
            let params: unsafe extern "C" fn() -> u64 = *lib.get(b"fx_params\0")?;
            ensure!(params() == N as u64, "{}: {} parameters, this rigd has {N}", path.display(), params());
            let size: unsafe extern "C" fn() -> u64 = *lib.get(b"fx_size\0")?;
            let init: unsafe extern "C" fn(*mut u64, *const f32, usize) -> u32 = *lib.get(b"fx_init\0")?;
            let mut state = vec![0u64; size().div_ceil(8) as usize];
            ensure!(!state.is_empty() && init(state.as_mut_ptr(), super::params::defaults().as_ptr(), N) == 1, "{}: it didn't start", path.display());
            Ok(Library {
                state, front: *lib.get(b"fx_front\0")?, apply: *lib.get(b"fx_apply\0")?,
                delay: *lib.get(b"fx_delay\0")?, kill: *lib.get(b"fx_kill\0")?,
                #[cfg(test)]
                trip: *lib.get(b"fx_trip\0")?,
                dry: [vec![0.0; max_frames], vec![0.0; max_frames]], dead: false, told: false, last: [0.0; 2],
            })
        }
    }

    pub fn apply(&mut self, s: &Scene, fresh: bool) {
        if !self.dead {
            self.dead = unsafe { (self.apply)(self.state.as_mut_ptr(), s.as_ptr(), N, fresh as u32) } != 1;
        }
    }

    /// The front of the chain, in place. -> whether it played; if not, `l` and `r` are as they came.
    pub fn front(&mut self, s: &Scene, l: &mut [f32], r: &mut [f32]) -> bool {
        if self.dead {
            return false;
        }
        let n = l.len();
        self.dry[0][..n].copy_from_slice(l);
        self.dry[1][..n].copy_from_slice(r);
        if unsafe { (self.front)(self.state.as_mut_ptr(), s.as_ptr(), N, l.as_mut_ptr(), n, r.as_mut_ptr(), r.len()) } == 1 {
            return true;
        }
        self.dead = true;
        l.copy_from_slice(&self.dry[0][..n]);
        r.copy_from_slice(&self.dry[1][..n]);
        false
    }

    /// The delay's repeats alone, over what `dl` and `dr` held. -> whether it played.
    pub fn delay(&mut self, s: &Scene, l: &[f32], r: &[f32], key: &[f32], dl: &mut [f32], dr: &mut [f32]) -> bool {
        if !self.dead {
            let n = l.len();
            self.dead = unsafe {
                (self.delay)(self.state.as_mut_ptr(), s.as_ptr(), N, l.as_ptr(), n, r.as_ptr(), r.len(), key.as_ptr(), key.len(), dl.as_mut_ptr(), dl.len(), dr.as_mut_ptr(), dr.len())
            } != 1;
            if !self.dead && n > 0 {
                self.last = [dl[n - 1], dr[n - 1]];
            }
        }
        !self.dead
    }

    /// After a trap: Rust's delay starts empty, so the repeats that were sounding would end in a click. This block lets
    /// their last sample down to 0.
    pub fn let_down(&mut self, dl: &mut [f32], dr: &mut [f32]) {
        let n = dl.len() as f32;
        for (d, last) in [dl, dr].into_iter().zip(std::mem::take(&mut self.last)) {
            if last != 0.0 {
                d.iter_mut().enumerate().for_each(|(i, d)| *d += last * (1.0 - (i + 1) as f32 / n));
            }
        }
    }

    /// Once, after a trap.
    pub fn just_died(&mut self) -> bool {
        self.dead && !std::mem::replace(&mut self.told, true)
    }

    /// Empty the delay, for a muted section.
    pub fn kill(&mut self) {
        if !self.dead {
            self.dead = unsafe { (self.kill)(self.state.as_mut_ptr()) } != 1;
        }
    }

    #[cfg(test)]
    pub fn dead(&self) -> bool {
        self.dead
    }

    /// The next front (1) or delay (2) traps half way.
    #[cfg(test)]
    pub fn trip(&mut self, which: u32) {
        unsafe { (self.trip)(self.state.as_mut_ptr(), which) };
    }
}
