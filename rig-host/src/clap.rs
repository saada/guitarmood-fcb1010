//! A minimal CLAP host: load one plugin from a .clap file, give it a state, and run it.
//!
//! The main thread owns a [`Plugin`] (load, state, activate, `on_main_thread`, destroy). The audio
//! thread owns its [`Processor`] (`start_processing`, `process`, `stop_processing`). The CLAP spec
//! allows those two to run at the same time.

use std::ffi::{c_char, c_void, CStr, CString};
use std::path::Path;
use std::ptr;
use std::sync::atomic::{AtomicBool, AtomicU32, Ordering};
use std::sync::{Arc, Mutex};
use std::thread::ThreadId;
use std::time::{Duration, Instant};

use anyhow::{anyhow, bail, Context, Result};
use clap_sys::audio_buffer::clap_audio_buffer;
use clap_sys::entry::clap_plugin_entry;
use clap_sys::events::{
    clap_event_header, clap_event_midi, clap_event_param_value, clap_input_events, clap_output_events, CLAP_CORE_EVENT_SPACE_ID,
    CLAP_EVENT_MIDI, CLAP_EVENT_PARAM_VALUE,
};
use clap_sys::ext::audio_ports::{clap_audio_port_info, clap_host_audio_ports, clap_plugin_audio_ports, CLAP_EXT_AUDIO_PORTS};
use clap_sys::ext::latency::{clap_host_latency, CLAP_EXT_LATENCY};
use clap_sys::ext::log::{clap_host_log, clap_log_severity, CLAP_EXT_LOG, CLAP_LOG_DEBUG};
use clap_sys::ext::note_ports::{clap_host_note_ports, clap_note_dialect, CLAP_EXT_NOTE_PORTS, CLAP_NOTE_DIALECT_MIDI};
use clap_sys::ext::posix_fd_support::{
    clap_host_posix_fd_support, clap_plugin_posix_fd_support, clap_posix_fd_flags, CLAP_EXT_POSIX_FD_SUPPORT,
    CLAP_POSIX_FD_ERROR, CLAP_POSIX_FD_READ, CLAP_POSIX_FD_WRITE,
};
use clap_sys::ext::params::{clap_host_params, clap_param_clear_flags, clap_param_rescan_flags, CLAP_EXT_PARAMS};
use clap_sys::ext::state::{clap_host_state, clap_plugin_state, CLAP_EXT_STATE};
use clap_sys::ext::tail::{clap_host_tail, CLAP_EXT_TAIL};
use clap_sys::ext::thread_check::{clap_host_thread_check, CLAP_EXT_THREAD_CHECK};
use clap_sys::ext::timer_support::{clap_host_timer_support, clap_plugin_timer_support, CLAP_EXT_TIMER_SUPPORT};
use clap_sys::factory::plugin_factory::{clap_plugin_factory, CLAP_PLUGIN_FACTORY_ID};
use clap_sys::host::clap_host;
use clap_sys::id::clap_id;
use clap_sys::plugin::clap_plugin;
use clap_sys::process::{clap_process, CLAP_PROCESS_ERROR};
use clap_sys::stream::clap_istream;
use clap_sys::version::CLAP_VERSION;

/// What the plugin asked of its host, read by the main loop.
pub struct HostShared {
    pub callback_requested: AtomicBool,
    pub restart_requested: AtomicBool,
    /// The plugin's timers and file descriptors: a JUCE plugin runs its message loop on them (a Program
    /// Change's preset load goes through it). The main loop services them in `Plugin::idle`.
    timers: Mutex<Vec<Timer>>,
    next_timer: AtomicU32,
    fds: Mutex<Vec<(i32, clap_posix_fd_flags)>>,
    /// An eventfd `request_callback` writes to, so the main loop's wait wakes for it (D97).
    wake: i32,
    main_thread: ThreadId,
    pub name: String,
    pub verbose: bool,
}

impl Drop for HostShared {
    fn drop(&mut self) {
        if self.wake >= 0 {
            unsafe { libc::close(self.wake) };
        }
    }
}

// ---------------------------------------------------------------- the host side (callbacks)

struct Timer {
    id: clap_id,
    period: Duration,
    due: Instant,
}

unsafe fn shared<'a>(host: *const clap_host) -> &'a HostShared {
    &*((*host).host_data as *const HostShared)
}

unsafe extern "C" fn get_extension(host: *const clap_host, id: *const c_char) -> *const c_void {
    if id.is_null() {
        return ptr::null();
    }
    let id = CStr::from_ptr(id);
    if id == CLAP_EXT_THREAD_CHECK {
        &THREAD_CHECK as *const _ as *const c_void
    } else if id == CLAP_EXT_LOG {
        &LOG as *const _ as *const c_void
    } else if id == CLAP_EXT_PARAMS {
        &PARAMS as *const _ as *const c_void
    } else if id == CLAP_EXT_STATE {
        &STATE as *const _ as *const c_void
    } else if id == CLAP_EXT_LATENCY {
        &LATENCY as *const _ as *const c_void
    } else if id == CLAP_EXT_AUDIO_PORTS {
        &AUDIO_PORTS as *const _ as *const c_void
    } else if id == CLAP_EXT_NOTE_PORTS {
        &NOTE_PORTS as *const _ as *const c_void
    } else if id == CLAP_EXT_TAIL {
        &TAIL as *const _ as *const c_void
    } else if id == CLAP_EXT_TIMER_SUPPORT {
        &TIMER_SUPPORT as *const _ as *const c_void
    } else if id == CLAP_EXT_POSIX_FD_SUPPORT {
        &POSIX_FD_SUPPORT as *const _ as *const c_void
    } else {
        if shared(host).verbose {
            eprintln!("[{}] host extension not offered: {}", shared(host).name, id.to_string_lossy());
        }
        ptr::null()
    }
}

/// RIGD_TIMER_MS: serve the plugin's timers at least this often (D97's bench: JUCE runs its message
/// loop, which a Program Change's preset load hops through, on TONE3000's one 20 ms timer).
fn timer_cap_ms() -> u32 {
    static CAP: std::sync::OnceLock<u32> = std::sync::OnceLock::new();
    *CAP.get_or_init(|| std::env::var("RIGD_TIMER_MS").ok().and_then(|v| v.parse().ok()).unwrap_or(u32::MAX))
}

unsafe extern "C" fn register_timer(host: *const clap_host, period_ms: u32, timer_id: *mut clap_id) -> bool {
    let s = shared(host);
    let id = s.next_timer.fetch_add(1, Ordering::Relaxed);
    let period = Duration::from_millis(period_ms.min(timer_cap_ms()).max(1) as u64);
    s.timers.lock().unwrap().push(Timer { id, period, due: Instant::now() + period });
    *timer_id = id;
    true
}
unsafe extern "C" fn unregister_timer(host: *const clap_host, timer_id: clap_id) -> bool {
    let mut t = shared(host).timers.lock().unwrap();
    let n = t.len();
    t.retain(|x| x.id != timer_id);
    t.len() != n
}
static TIMER_SUPPORT: clap_host_timer_support =
    clap_host_timer_support { register_timer: Some(register_timer), unregister_timer: Some(unregister_timer) };

unsafe extern "C" fn register_fd(host: *const clap_host, fd: i32, flags: clap_posix_fd_flags) -> bool {
    let mut f = shared(host).fds.lock().unwrap();
    f.retain(|x| x.0 != fd);
    f.push((fd, flags));
    true
}
unsafe extern "C" fn modify_fd(host: *const clap_host, fd: i32, flags: clap_posix_fd_flags) -> bool {
    let mut f = shared(host).fds.lock().unwrap();
    match f.iter_mut().find(|x| x.0 == fd) {
        Some(x) => {
            x.1 = flags;
            true
        }
        None => false,
    }
}
unsafe extern "C" fn unregister_fd(host: *const clap_host, fd: i32) -> bool {
    let mut f = shared(host).fds.lock().unwrap();
    let n = f.len();
    f.retain(|x| x.0 != fd);
    f.len() != n
}
static POSIX_FD_SUPPORT: clap_host_posix_fd_support = clap_host_posix_fd_support {
    register_fd: Some(register_fd),
    modify_fd: Some(modify_fd),
    unregister_fd: Some(unregister_fd),
};

unsafe extern "C" fn request_restart(host: *const clap_host) {
    shared(host).restart_requested.store(true, Ordering::Release);
}
unsafe extern "C" fn request_process(_host: *const clap_host) {}
unsafe extern "C" fn request_callback(host: *const clap_host) {
    let s = shared(host);
    s.callback_requested.store(true, Ordering::Release);
    if s.wake >= 0 {
        let one: u64 = 1;
        libc::write(s.wake, &one as *const u64 as *const c_void, 8); // non-blocking: full just means awake already
    }
}

unsafe extern "C" fn is_main_thread(host: *const clap_host) -> bool {
    std::thread::current().id() == shared(host).main_thread
}
unsafe extern "C" fn is_audio_thread(host: *const clap_host) -> bool {
    std::thread::current().id() != shared(host).main_thread
}
static THREAD_CHECK: clap_host_thread_check =
    clap_host_thread_check { is_main_thread: Some(is_main_thread), is_audio_thread: Some(is_audio_thread) };

unsafe extern "C" fn log(host: *const clap_host, severity: clap_log_severity, msg: *const c_char) {
    let s = shared(host);
    if (s.verbose || severity > CLAP_LOG_DEBUG + 1) && !msg.is_null() {
        // Not on the audio thread in practice: TONE3000 logs from its own threads.
        eprintln!("[{}] plugin log {}: {}", s.name, severity, CStr::from_ptr(msg).to_string_lossy());
    }
}
static LOG: clap_host_log = clap_host_log { log: Some(log) };

unsafe extern "C" fn params_rescan(_h: *const clap_host, _f: clap_param_rescan_flags) {}
unsafe extern "C" fn params_clear(_h: *const clap_host, _p: clap_id, _f: clap_param_clear_flags) {}
unsafe extern "C" fn params_request_flush(_h: *const clap_host) {}
static PARAMS: clap_host_params = clap_host_params {
    rescan: Some(params_rescan),
    clear: Some(params_clear),
    request_flush: Some(params_request_flush),
};

unsafe extern "C" fn mark_dirty(_h: *const clap_host) {}
static STATE: clap_host_state = clap_host_state { mark_dirty: Some(mark_dirty) };

unsafe extern "C" fn latency_changed(_h: *const clap_host) {}
static LATENCY: clap_host_latency = clap_host_latency { changed: Some(latency_changed) };

unsafe extern "C" fn ports_flag_supported(_h: *const clap_host, _f: u32) -> bool {
    false
}
unsafe extern "C" fn ports_rescan(_h: *const clap_host, _f: u32) {}
static AUDIO_PORTS: clap_host_audio_ports =
    clap_host_audio_ports { is_rescan_flag_supported: Some(ports_flag_supported), rescan: Some(ports_rescan) };

unsafe extern "C" fn note_dialects(_h: *const clap_host) -> clap_note_dialect {
    CLAP_NOTE_DIALECT_MIDI
}
static NOTE_PORTS: clap_host_note_ports =
    clap_host_note_ports { supported_dialects: Some(note_dialects), rescan: Some(ports_rescan) };

unsafe extern "C" fn tail_changed(_h: *const clap_host) {}
static TAIL: clap_host_tail = clap_host_tail { changed: Some(tail_changed) };

// ---------------------------------------------------------------- the plugin (main thread)

pub struct Plugin {
    plugin: *const clap_plugin,
    entry: *const clap_plugin_entry,
    _host: Box<clap_host>,
    pub shared: Arc<HostShared>,
    /// Channel counts of the plugin's audio ports.
    pub inputs: Vec<u32>,
    pub outputs: Vec<u32>,
    active: bool,
    _lib: libloading::Library, // last: unloaded after everything above is dropped
}

// The plugin pointer is used from the main thread only (Processor carries its own copy).
unsafe impl Send for Plugin {}

static NAME: &CStr = c"rigd";
static VENDOR: &CStr = c"guitarmood-fcb1010";
static URL: &CStr = c"https://github.com/saada/guitarmood-fcb1010";
static VERSION: &CStr = c"0.1.0";

impl Plugin {
    /// Load the first plugin of a .clap file and init it.
    pub fn load(path: &Path, name: &str, verbose: bool) -> Result<Self> {
        let shared = Arc::new(HostShared {
            callback_requested: AtomicBool::new(false),
            restart_requested: AtomicBool::new(false),
            timers: Mutex::new(vec![]),
            next_timer: AtomicU32::new(1),
            fds: Mutex::new(vec![]),
            wake: unsafe { libc::eventfd(0, libc::EFD_NONBLOCK | libc::EFD_CLOEXEC) },
            main_thread: std::thread::current().id(),
            name: name.to_string(),
            verbose,
        });
        let host = Box::new(clap_host {
            clap_version: CLAP_VERSION,
            host_data: Arc::as_ptr(&shared) as *mut c_void,
            name: NAME.as_ptr(),
            vendor: VENDOR.as_ptr(),
            url: URL.as_ptr(),
            version: VERSION.as_ptr(),
            get_extension: Some(get_extension),
            request_restart: Some(request_restart),
            request_process: Some(request_process),
            request_callback: Some(request_callback),
        });
        unsafe {
            let lib = libloading::Library::new(path).with_context(|| format!("loading {}", path.display()))?;
            let entry: libloading::Symbol<*const clap_plugin_entry> =
                lib.get(b"clap_entry").context("no clap_entry symbol")?;
            let entry = *entry;
            let cpath = CString::new(path.to_string_lossy().as_bytes())?;
            if !((*entry).init.ok_or_else(|| anyhow!("entry.init missing"))?)(cpath.as_ptr()) {
                bail!("clap_entry.init failed");
            }
            let factory = ((*entry).get_factory.unwrap())(CLAP_PLUGIN_FACTORY_ID.as_ptr()) as *const clap_plugin_factory;
            if factory.is_null() || ((*factory).get_plugin_count.unwrap())(factory) == 0 {
                bail!("no plugin factory, or no plugin in it");
            }
            let desc = ((*factory).get_plugin_descriptor.unwrap())(factory, 0);
            let plugin = ((*factory).create_plugin.unwrap())(factory, &*host, (*desc).id);
            if plugin.is_null() {
                bail!("create_plugin returned null");
            }
            if !((*plugin).init.unwrap())(plugin) {
                ((*plugin).destroy.unwrap())(plugin);
                bail!("plugin init failed");
            }
            let mut p = Plugin { plugin, entry, _host: host, shared, inputs: vec![], outputs: vec![], active: false, _lib: lib };
            p.inputs = p.port_channels(true);
            p.outputs = p.port_channels(false);
            Ok(p)
        }
    }

    /// The plugin's parameters: (id, name, min, max, value now).
    pub fn params(&self) -> Vec<(u32, String, f64, f64, f64)> {
        use clap_sys::ext::params::{clap_param_info, clap_plugin_params};
        unsafe {
            let params = self.ext::<clap_plugin_params>(CLAP_EXT_PARAMS);
            if params.is_null() {
                return vec![];
            }
            (0..((*params).count.unwrap())(self.plugin))
                .filter_map(|i| {
                    let mut info: clap_param_info = std::mem::zeroed();
                    if !((*params).get_info.unwrap())(self.plugin, i, &mut info) {
                        return None;
                    }
                    let mut v = 0.0;
                    ((*params).get_value.unwrap())(self.plugin, info.id, &mut v);
                    let name = CStr::from_ptr(info.name.as_ptr()).to_string_lossy().into_owned();
                    Some((info.id, name, info.min_value, info.max_value, v))
                })
                .collect()
        }
    }

    /// The pitch shifter as the plugin has it now, in semitones (0 = off), if it has one.
    pub fn pitch_st(&self) -> Option<i32> {
        let params = self.params();
        let get = |name: &str| params.iter().find(|q| q.1 == name).map(|q| q.4);
        let (on, v) = (get("pitchEnabled")?, get("pitchSemitones")?);
        Some(if on > 0.5 { (v * 48.0 - 24.0).round() as i32 } else { 0 })
    }

    unsafe fn ext<T>(&self, id: &CStr) -> *const T {
        ((*self.plugin).get_extension.unwrap())(self.plugin, id.as_ptr()) as *const T
    }

    fn port_channels(&self, input: bool) -> Vec<u32> {
        unsafe {
            let ports = self.ext::<clap_plugin_audio_ports>(CLAP_EXT_AUDIO_PORTS);
            if ports.is_null() {
                return vec![2];
            }
            let n = ((*ports).count.unwrap())(self.plugin, input);
            (0..n)
                .map(|i| {
                    let mut info: clap_audio_port_info = std::mem::zeroed();
                    if ((*ports).get.unwrap())(self.plugin, i, input, &mut info) {
                        info.channel_count
                    } else {
                        0
                    }
                })
                .collect()
        }
    }

    /// The plugin's own state blob (what `clap_plugin_state.save` wrote, e.g. TONE3000's T3KB).
    pub fn load_state(&mut self, data: &[u8]) -> Result<()> {
        struct Reader<'a> {
            data: &'a [u8],
            pos: usize,
        }
        unsafe extern "C" fn read(stream: *const clap_istream, buffer: *mut c_void, size: u64) -> i64 {
            let r = &mut *((*stream).ctx as *mut Reader);
            let n = (size as usize).min(r.data.len() - r.pos);
            ptr::copy_nonoverlapping(r.data.as_ptr().add(r.pos), buffer as *mut u8, n);
            r.pos += n;
            n as i64
        }
        unsafe {
            let state = self.ext::<clap_plugin_state>(CLAP_EXT_STATE);
            if state.is_null() {
                bail!("the plugin has no state extension");
            }
            let mut reader = Reader { data, pos: 0 };
            let stream = clap_istream { ctx: &mut reader as *mut Reader as *mut c_void, read: Some(read) };
            if !((*state).load.unwrap())(self.plugin, &stream) {
                bail!("the plugin refused the state ({} bytes)", data.len());
            }
        }
        Ok(())
    }

    pub fn activate(&mut self, sample_rate: f64, max_frames: u32) -> Result<()> {
        unsafe {
            if !((*self.plugin).activate.unwrap())(self.plugin, sample_rate, 1, max_frames) {
                bail!("activate failed");
            }
        }
        self.active = true;
        Ok(())
    }

    /// Run what the plugin asked for on the main thread (call this often from the main loop): its
    /// callback, its due timers, and its file descriptors that are ready (never blocks).
    pub fn idle(&self) {
        if self.shared.wake >= 0 {
            let mut n: u64 = 0;
            unsafe { libc::read(self.shared.wake, &mut n as *mut u64 as *mut c_void, 8) };
        }
        if self.shared.callback_requested.swap(false, Ordering::AcqRel) {
            unsafe { ((*self.plugin).on_main_thread.unwrap())(self.plugin) }
        }
        let now = Instant::now();
        let due: Vec<clap_id> = {
            let mut timers = self.shared.timers.lock().unwrap();
            timers.iter_mut().filter(|t| t.due <= now).map(|t| {
                t.due = (t.due + t.period).max(now); // a late loop doesn't fire a burst
                t.id
            }).collect()
        };
        if !due.is_empty() {
            let ext = unsafe { self.ext::<clap_plugin_timer_support>(CLAP_EXT_TIMER_SUPPORT) };
            if let Some(on_timer) = unsafe { ext.as_ref() }.and_then(|e| e.on_timer) {
                for id in due {
                    unsafe { on_timer(self.plugin, id) };
                }
            }
        }
        let fds = self.shared.fds.lock().unwrap().clone();
        if fds.is_empty() {
            return;
        }
        let mut polls: Vec<libc::pollfd> = fds.iter().map(|&(fd, f)| libc::pollfd {
            fd,
            events: (if f & CLAP_POSIX_FD_READ != 0 { libc::POLLIN } else { 0 })
                | (if f & CLAP_POSIX_FD_WRITE != 0 { libc::POLLOUT } else { 0 }),
            revents: 0,
        }).collect();
        if unsafe { libc::poll(polls.as_mut_ptr(), polls.len() as libc::nfds_t, 0) } <= 0 {
            return;
        }
        let ext = unsafe { self.ext::<clap_plugin_posix_fd_support>(CLAP_EXT_POSIX_FD_SUPPORT) };
        let Some(on_fd) = (unsafe { ext.as_ref() }).and_then(|e| e.on_fd) else { return };
        for p in polls.iter().filter(|p| p.revents != 0) {
            let mut flags = 0;
            if p.revents & libc::POLLIN != 0 {
                flags |= CLAP_POSIX_FD_READ;
            }
            if p.revents & libc::POLLOUT != 0 {
                flags |= CLAP_POSIX_FD_WRITE;
            }
            if p.revents & (libc::POLLERR | libc::POLLHUP | libc::POLLNVAL) != 0 {
                flags |= CLAP_POSIX_FD_ERROR;
            }
            unsafe { on_fd(self.plugin, p.fd, flags) };
        }
    }

    /// What the main loop waits on for this plugin (D97): its callback's eventfd and the file
    /// descriptors it registered for reading. Write interest isn't waited on: a socket is nearly
    /// always writable, so `idle` serves those each turn without blocking, as before.
    pub fn wait_set(&self, polls: &mut Vec<libc::pollfd>) {
        if self.shared.wake >= 0 {
            polls.push(libc::pollfd { fd: self.shared.wake, events: libc::POLLIN, revents: 0 });
        }
        for &(fd, f) in self.shared.fds.lock().unwrap().iter() {
            if f & CLAP_POSIX_FD_READ != 0 {
                polls.push(libc::pollfd { fd, events: libc::POLLIN, revents: 0 });
            }
        }
    }

    /// When this plugin's next timer is due (None: it has none).
    pub fn next_due(&self) -> Option<Instant> {
        self.shared.timers.lock().unwrap().iter().map(|t| t.due).min()
    }

    /// (fds registered, timers and their periods in ms): what the main loop serves.
    pub fn loop_load(&self) -> (usize, Vec<u128>) {
        (self.shared.fds.lock().unwrap().len(), self.shared.timers.lock().unwrap().iter().map(|t| t.period.as_millis()).collect())
    }

    pub fn processor(&self, max_frames: usize) -> Processor {
        let mut p = Processor::new(self.plugin, &self.inputs, &self.outputs, max_frames);
        let params = self.params();
        let id = |name: &str| params.iter().find(|q| q.1 == name).map(|q| q.0);
        p.pitch_ids = id("pitchEnabled").zip(id("pitchSemitones"));
        p
    }
}

impl Drop for Plugin {
    fn drop(&mut self) {
        unsafe {
            if self.active {
                ((*self.plugin).deactivate.unwrap())(self.plugin);
            }
            ((*self.plugin).destroy.unwrap())(self.plugin);
            if let Some(deinit) = (*self.entry).deinit {
                deinit();
            }
        }
    }
}

// ---------------------------------------------------------------- the audio side

/// Events for one process call, as CLAP sees them: parameter values (at frame 0, so first), then
/// MIDI. Preallocated: pushing never allocates.
struct EventList {
    params: Vec<clap_event_param_value>,
    events: Vec<clap_event_midi>,
}

unsafe extern "C" fn events_size(list: *const clap_input_events) -> u32 {
    let l = &*((*list).ctx as *const EventList);
    (l.params.len() + l.events.len()) as u32
}
unsafe extern "C" fn events_get(list: *const clap_input_events, index: u32) -> *const clap_event_header {
    let l = &*((*list).ctx as *const EventList);
    let i = index as usize;
    match (l.params.get(i), l.events.get(i.wrapping_sub(l.params.len()))) {
        (Some(p), _) => &p.header,
        (None, Some(e)) => &e.header,
        _ => ptr::null(),
    }
}
unsafe extern "C" fn events_push(_list: *const clap_output_events, _e: *const clap_event_header) -> bool {
    true // nothing reads the plugin's output events
}

pub const MAX_EVENTS: usize = 512;

pub struct Processor {
    plugin: *const clap_plugin,
    bufs: Vec<Vec<Vec<f32>>>, // [port][channel][frame], inputs then outputs
    ptrs: Vec<Vec<*mut f32>>,
    n_in: usize,
    events: Box<EventList>,
    /// TONE3000's `pitchEnabled` and `pitchSemitones` parameter ids, when the plugin has them.
    pitch_ids: Option<(u32, u32)>,
    started: bool,
    steady: i64,
    pub errors: u64,
}

// Used only from the audio thread once created.
unsafe impl Send for Processor {}

impl Processor {
    fn new(plugin: *const clap_plugin, inputs: &[u32], outputs: &[u32], max_frames: usize) -> Self {
        let bufs: Vec<Vec<Vec<f32>>> =
            inputs.iter().chain(outputs).map(|&c| (0..c.max(1)).map(|_| vec![0.0; max_frames]).collect()).collect();
        let mut p = Processor {
            plugin,
            bufs,
            ptrs: vec![],
            n_in: inputs.len(),
            events: Box::new(EventList { params: Vec::with_capacity(8), events: Vec::with_capacity(MAX_EVENTS) }),
            pitch_ids: None,
            started: false,
            steady: 0,
            errors: 0,
        };
        p.ptrs = p.bufs.iter_mut().map(|port| port.iter_mut().map(|ch| ch.as_mut_ptr()).collect()).collect();
        p
    }

    /// Set the pitch shifter for the next `process`, live: on and at `st` semitones, or off at 0.
    /// TONE3000's parameters are normalised: -24..24 st is 0..1. Realtime-safe.
    pub fn pitch(&mut self, st: i32) {
        let Some((enabled, semitones)) = self.pitch_ids else { return };
        for (id, value) in [(semitones, (st as f64 + 24.0) / 48.0), (enabled, if st != 0 { 1.0 } else { 0.0 })] {
            if self.events.params.len() < self.events.params.capacity() {
                self.events.params.push(clap_event_param_value {
                    header: clap_event_header {
                        size: std::mem::size_of::<clap_event_param_value>() as u32,
                        time: 0,
                        space_id: CLAP_CORE_EVENT_SPACE_ID,
                        type_: CLAP_EVENT_PARAM_VALUE,
                        flags: 0,
                    },
                    param_id: id,
                    cookie: ptr::null_mut(),
                    note_id: -1,
                    port_index: -1,
                    channel: -1,
                    key: -1,
                    value: value.clamp(0.0, 1.0),
                });
            }
        }
    }

    /// Queue one MIDI message (status, data1, data2) at a frame offset for the next `process`.
    pub fn midi(&mut self, time: u32, bytes: &[u8]) {
        if self.events.events.len() < MAX_EVENTS && !bytes.is_empty() {
            let mut data = [0u8; 3];
            for (d, b) in data.iter_mut().zip(bytes) {
                *d = *b;
            }
            self.events.events.push(clap_event_midi {
                header: clap_event_header {
                    size: std::mem::size_of::<clap_event_midi>() as u32,
                    time,
                    space_id: CLAP_CORE_EVENT_SPACE_ID,
                    type_: CLAP_EVENT_MIDI,
                    flags: 0,
                },
                port_index: 0,
                data,
            });
        }
    }

    /// Process one block: the stereo pair goes to the main input (its first two channels; any more
    /// get the left), the main output's first two channels come back in `out_l` / `out_r`. Events
    /// must be queued in time order.
    pub fn process(&mut self, in_l: &[f32], in_r: &[f32], out_l: &mut [f32], out_r: &mut [f32]) {
        let n = in_l.len();
        unsafe {
            if !self.started {
                self.started = ((*self.plugin).start_processing.unwrap())(self.plugin);
            }
            for (i, port) in self.bufs.iter_mut().enumerate() {
                for (c, ch) in port.iter_mut().enumerate() {
                    if i == 0 {
                        ch[..n].copy_from_slice(if c == 1 { in_r } else { in_l });
                    } else if i < self.n_in {
                        ch[..n].fill(0.0);
                    }
                }
            }
            let mut ins = [std::mem::zeroed::<clap_audio_buffer>(); 4];
            let mut outs = [std::mem::zeroed::<clap_audio_buffer>(); 4];
            let n_in = self.n_in.min(4);
            let n_out = (self.bufs.len() - self.n_in).min(4);
            for i in 0..n_in {
                ins[i].data32 = self.ptrs[i].as_mut_ptr();
                ins[i].channel_count = self.ptrs[i].len() as u32;
            }
            for i in 0..n_out {
                outs[i].data32 = self.ptrs[self.n_in + i].as_mut_ptr();
                outs[i].channel_count = self.ptrs[self.n_in + i].len() as u32;
            }
            let in_events = clap_input_events {
                ctx: &*self.events as *const EventList as *mut c_void,
                size: Some(events_size),
                get: Some(events_get),
            };
            let out_events = clap_output_events { ctx: ptr::null_mut(), try_push: Some(events_push) };
            let process = clap_process {
                steady_time: self.steady,
                frames_count: n as u32,
                transport: ptr::null(),
                audio_inputs: ins.as_ptr(),
                audio_outputs: outs.as_mut_ptr(),
                audio_inputs_count: n_in as u32,
                audio_outputs_count: n_out as u32,
                in_events: &in_events,
                out_events: &out_events,
            };
            if ((*self.plugin).process.unwrap())(self.plugin, &process) == CLAP_PROCESS_ERROR {
                self.errors += 1;
            }
        }
        self.events.events.clear();
        self.events.params.clear();
        self.steady += n as i64;
        let out = &self.bufs[self.n_in];
        out_l[..n].copy_from_slice(&out[0][..n]);
        out_r[..n].copy_from_slice(&out[out.len().min(2) - 1][..n]);
    }

    /// Call on the audio thread before the plugin is deactivated.
    pub fn stop(&mut self) {
        if self.started {
            unsafe { ((*self.plugin).stop_processing.unwrap())(self.plugin) }
            self.started = false;
        }
    }
}
