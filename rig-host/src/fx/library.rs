//! The effects from ../../../blood/rigfx, a shared library loaded at start when `RIGD_FX_LIB` names one (experiments D129).
//! Without it, or when it doesn't fit, rigd plays its own effects. An effect that changes there rebuilds only the library.

use std::path::Path;

use anyhow::{ensure, Context, Result};

use super::params::{Scene, N};

/// blood/rigfx/rigfx.blood's `ABI`.
const ABI: u32 = 2;

type Block = unsafe extern "C" fn(*mut u64, *const f32, usize, *mut f32, usize, *mut f32, usize) -> u32;
type Apply = unsafe extern "C" fn(*mut u64, *const f32, usize, u32) -> u32;

pub struct Library {
    /// The library's own state. Only it looks inside.
    state: Vec<u64>,
    front: Block,
    apply: Apply,
    #[cfg(test)]
    trip: unsafe extern "C" fn(*mut u64) -> u32,
    /// The block as it came, for a trap half way through.
    dry: [Vec<f32>; 2],
    /// It trapped: its state is anyone's guess, so it's never called again.
    dead: bool,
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
            let init: unsafe extern "C" fn(*mut u64) -> u32 = *lib.get(b"fx_init\0")?;
            let mut state = vec![0u64; size().div_ceil(8) as usize];
            ensure!(!state.is_empty() && init(state.as_mut_ptr()) == 1, "{}: it didn't start", path.display());
            Ok(Library {
                state, front: *lib.get(b"fx_front\0")?, apply: *lib.get(b"fx_apply\0")?,
                #[cfg(test)]
                trip: *lib.get(b"fx_trip\0")?,
                dry: [vec![0.0; max_frames], vec![0.0; max_frames]], dead: false,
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

    pub fn dead(&self) -> bool {
        self.dead
    }

    /// The next block traps half way.
    #[cfg(test)]
    pub fn trip(&mut self) {
        unsafe { (self.trip)(self.state.as_mut_ptr()) };
    }
}
