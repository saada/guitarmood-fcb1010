// The same work in Rust, behind the same C interface. Built with overflow checks, as Blood's is.
#[repr(C)] pub struct State { g: [f32; 8], z: [f32; 32] }
#[inline(always)] fn pole(st: &mut State, x: f32, at: usize, g: f32, high: bool) -> f32 {
    let v = (x - st.z[at]) * g; let lp = v + st.z[at]; st.z[at] = lp + v; if high { lp } else { x - lp } }
#[no_mangle] pub unsafe extern "C" fn rt_process(st: *mut State, input: *const f32, n: usize, l: *mut f32, ln: usize, r: *mut f32, rn: usize) -> u32 {
    let st = &mut *st; let input = std::slice::from_raw_parts(input, n);
    let left = std::slice::from_raw_parts_mut(l, ln); let right = std::slice::from_raw_parts_mut(r, rn);
    for i in 0..input.len() {
        let mut l = input[i]; let mut r = input[i] * 0.5;
        for s in 0..8 { let g = st.g[s]; let high = s % 2 == 1;
            l = pole(st, l, s * 4, g, high); l = pole(st, l, s * 4 + 1, g, high);
            r = pole(st, r, s * 4 + 2, g, high); r = pole(st, r, s * 4 + 3, g, high); }
        left[i] = l; right[i] = r;
    }
    1
}
