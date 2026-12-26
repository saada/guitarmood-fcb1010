
impl Plugin {
    /// The plugin's latency and saved state, which rigd itself never asks for.
    pub fn golden_save(&self) -> (u32, Vec<u8>) {
        unsafe extern "C" fn write(s: *const clap_sys::stream::clap_ostream, b: *const c_void, n: u64) -> i64 {
            (*((*s).ctx as *mut Vec<u8>)).extend_from_slice(std::slice::from_raw_parts(b as *const u8, n as usize));
            n as i64
        }
        unsafe {
            let l = self.ext::<clap_sys::ext::latency::clap_plugin_latency>(CLAP_EXT_LATENCY);
            let mut out: Vec<u8> = vec![];
            let stream = clap_sys::stream::clap_ostream { ctx: &mut out as *mut _ as *mut c_void, write: Some(write) };
            let s = self.ext::<clap_plugin_state>(CLAP_EXT_STATE);
            assert!(((*s).save.unwrap())(self.plugin, &stream));
            (((*l).get.unwrap())(self.plugin), out)
        }
    }
}
