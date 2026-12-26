//! What the section does, in numbers. `cargo test fx:: -- --nocapture` prints them.

use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;
use std::f32::consts::TAU;

use serde_json::json;

use super::bench::{config, guitar, room};
use super::*;

/// Counts this thread's allocations, so a test can say the audio path makes none.
struct Counting;

thread_local!(static ALLOCS: Cell<u64> = const { Cell::new(0) });

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        let _ = ALLOCS.try_with(|a| a.set(a.get() + 1));
        System.alloc(l)
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        let _ = ALLOCS.try_with(|a| a.set(a.get() + 1)); // freeing is no better there
        System.dealloc(p, l)
    }
}

#[global_allocator]
static COUNTING: Counting = Counting;

const B: usize = 512;

/// A section with these presets; `rooms`: noise rooms of these lengths (s), named room0, room1...
pub(crate) fn section(presets: Value, rooms: &[f32]) -> Fx {
    let names: Vec<Value> = (0..rooms.len()).map(|i| json!({"name": format!("room{i}"), "file": ""})).collect();
    let c = config(json!({"start": 0, "presets": presets, "irs": names}));
    let irs = rooms.iter().map(|s| reverb::prepare(room(2, *s), 48000, *s).unwrap()).collect();
    Fx::build(&c, serde_json::from_value(c.fx.clone().unwrap()).unwrap(), irs, 8192).unwrap()
}

type Pair = [Vec<f32>; 2];

/// Play `x` (both sides) through it, 512 at a time; `at(fx, block)` runs before each block.
fn play_with(fx: &mut Fx, x: &[f32], block: usize, mut at: impl FnMut(&mut Fx, usize)) -> Pair {
    crate::no_denormals();
    let (mut l, mut r) = (x.to_vec(), x.to_vec());
    for (i, ((l, r), k)) in l.chunks_mut(block).zip(r.chunks_mut(block)).zip(x.chunks(block)).enumerate() {
        at(fx, i);
        fx.process(l, r, k);
    }
    [l, r]
}

fn play(fx: &mut Fx, x: &[f32]) -> Pair {
    play_with(fx, x, B, |_, _| {})
}

fn click(n: usize) -> Vec<f32> {
    let mut x = vec![0.0; n];
    x[0] = 1.0;
    x
}

fn sine(hz: f32, amp: f32, n: usize) -> Vec<f32> {
    (0..n).map(|i| amp * ((i as f64 * hz as f64 / 48000.0).fract() as f32 * TAU).sin()).collect()
}

fn db(x: f32) -> f32 {
    20.0 * x.max(1e-12).log10()
}

fn rms(x: &[f32]) -> f32 {
    (x.iter().map(|v| (*v as f64).powi(2)).sum::<f64>() / x.len().max(1) as f64).sqrt() as f32
}

fn minus(a: &[f32], b: &[f32]) -> Vec<f32> {
    a.iter().zip(b).map(|(a, b)| a - b).collect()
}

/// The sharpest corner in a signal: its largest second difference. A step of size s makes s.
fn corner(x: &[f32]) -> f32 {
    x.windows(3).fold(0.0, |m, w| m.max((w[0] - 2.0 * w[1] + w[2]).abs()))
}

fn peaks(x: &[f32], over: f32) -> Vec<(usize, f32)> {
    x.iter().enumerate().filter(|(_, v)| v.abs() > over).map(|(i, v)| (i, *v)).collect()
}

#[test]
fn without_fx_there_is_no_section_and_with_everything_off_it_is_bit_identical() {
    let mut c = config(json!(null));
    c.fx = None;
    assert!(Fx::new(&c, B).unwrap().is_none());
    let x = guitar(48000);
    // a preset with nothing in it, and one the config doesn't have
    for start in [0u8, 77] {
        let mut fx = section(json!([{"pc": 0}]), &[1.0]);
        fx.midi(&[0xC0, start]);
        let [l, r] = play(&mut fx, &x);
        assert!(l.iter().chain(&r).zip(x.iter().chain(&x)).all(|(a, b)| a.to_bits() == b.to_bits()));
    }
}

#[test]
fn nothing_delays_the_guitar() {
    let mut fx = section(json!([{"pc": 0, "double": {}, "mod": {"mode": "tri"}, "delay": {"time": 300}, "reverb": {"ir": "room0", "predelay_ms": 5}}]), &[0.5]);
    play(&mut fx, &vec![0.0; 4 * B]);
    let [l, r] = play(&mut fx, &click(B));
    let want = (0.5f32 * std::f32::consts::FRAC_PI_2).cos(); // the chorus's dry half, at sample 0
    assert!((l[0] - want).abs() < 1e-4 && (r[0] - want).abs() < 1e-4, "{} {}", l[0], r[0]);
}

#[test]
fn repeats_land_on_the_sample_and_fall_by_the_feedback() {
    let mut fx = section(json!([{"pc": 0, "bpm": 120, "delay": {"time": [350, "1/8."], "feedback": 0.5, "db": -6}}]), &[]);
    play(&mut fx, &vec![0.0; 4 * B]);
    let [l, r] = play(&mut fx, &click(96000));
    let g = gain(-6.0);
    let (l, r) = (peaks(&l[1..], 1e-3), peaks(&r[1..], 1e-3));
    println!("left {:?}\nright {:?}", &l[..4], &r[..3]);
    for (k, (at, v)) in l.iter().enumerate() {
        assert_eq!(at + 1, 16800 * (k + 1));
        assert!((v - g * 0.5f32.powi(k as i32)).abs() < 1e-5);
    }
    for (k, (at, v)) in r.iter().enumerate() {
        assert_eq!(at + 1, 18000 * (k + 1)); // a dotted eighth at 120
        assert!((v - g * 0.5f32.powi(k as i32)).abs() < 1e-5);
    }
    assert!(l.len() >= 5 && r.len() >= 5);
}

#[test]
fn ping_pong_goes_left_right_left() {
    let mut fx = section(json!([{"pc": 0, "delay": {"pattern": "pingpong", "time": [200, 300], "feedback": 0.6, "db": 0}}]), &[]);
    play(&mut fx, &vec![0.0; 4 * B]);
    let [l, r] = play(&mut fx, &click(96000));
    let (l, r) = (peaks(&l[1..], 1e-2), peaks(&r[1..], 1e-2));
    println!("left {:?}\nright {:?}", &l[..3], &r[..3]);
    assert_eq!((l[0].0 + 1, r[0].0 + 1, l[1].0 + 1, r[1].0 + 1), (9600, 24000, 33600, 48000));
    for (got, want) in [(l[0].1, 1.0), (r[0].1, 0.6), (l[1].1, 0.36), (r[1].1, 0.216)] {
        assert!((got - want).abs() < 1e-4);
    }
}

#[test]
fn tape_and_bbd_repeats_darken_and_digital_ones_do_not() {
    for (ty, darker) in [("digital", false), ("tape", true), ("bbd", true)] {
        let mut fx = section(json!([{"pc": 0, "delay": {"type": ty, "time": 200, "feedback": 0.7, "db": 0, "mod_ms": 0}}]), &[]);
        play(&mut fx, &vec![0.0; 4 * B]);
        let mut x: Vec<f32> = guitar(4800).iter().map(|v| v * 0.3).collect();
        x.resize(72000, 0.0);
        let [l, _] = play(&mut fx, &x);
        // over 5 kHz against the whole, per repeat
        let bright = |k: usize| {
            let part = &l[9600 * k..9600 * k + 4800];
            let mut f = Filter::new(Cut::Low, true);
            f.start(5000.0, true);
            let hi: Vec<f32> = part.iter().map(|v| f.run([*v; 2])[0]).collect();
            db(rms(&hi)) - db(rms(part))
        };
        let (first, fourth) = (bright(1), bright(4));
        println!("{ty}: over 5 kHz, dB of the whole: repeat 1 {first:.1}, repeat 4 {fourth:.1}");
        if darker { assert!(fourth < first - 6.0) } else { assert!((fourth - first).abs() < 0.1) }
    }
}

#[test]
fn a_tail_keeps_ringing_unchanged_when_the_sound_changes_or_the_block_goes_off() {
    let a = json!({"pc": 0, "delay": {"type": "tape", "time": 380, "feedback": 0.7, "db": -4}, "reverb": {"ir": "room0", "db": -6, "from_delay": 0}});
    let b = json!({"pc": 1, "delay": {"time": 210, "feedback": 0.2, "db": -20}, "reverb": {"ir": "room1", "db": -20, "from_delay": 0}});
    let mut x = guitar(12000);
    x.resize(5 * 48000, 0.0);
    let run = |msg: Option<Vec<Vec<u8>>>| {
        let mut fx = section(json!([a, b, {"pc": 2}]), &[1.8, 0.6]);
        play_with(&mut fx, &x, B, |fx, i| if i == 40 { msg.iter().flatten().for_each(|m| fx.midi(m)) })
    };
    let still = run(None);
    let from = 40 * B;
    let ch = 0xB0 | CHANNEL;
    for (name, msgs) in [
        ("another preset", vec![vec![0xC0, 1]]),
        ("a preset without effects", vec![vec![0xC0, 2]]),
        ("both switched off", vec![vec![ch, 40, 0], vec![ch, 70, 0]]),
    ] {
        let got = run(Some(msgs));
        for side in 0..2 {
            let null = db(rms(&minus(&got[side][from..], &still[side][from..]))) - db(rms(&still[side][from..]));
            println!("{name}, side {side}: the tail against an unswitched one: {null:.1} dB");
            assert!(null < -80.0, "{name}: {null}");
        }
    }
}

#[test]
fn it_ends_in_exact_silence_and_stops_working() {
    let mut fx = section(json!([{"pc": 0, "double": {}, "mod": {"mode": "ce1"}, "delay": {"type": "tape", "time": 100, "feedback": 0.3}, "reverb": {"ir": "room0"}}]), &[0.5]);
    let mut x = guitar(4800);
    x.resize(6 * 48000, 0.0);
    let [l, r] = play(&mut fx, &x);
    let last = l.iter().zip(&r).rposition(|(a, b)| *a != 0.0 || *b != 0.0).unwrap();
    println!("the last non-zero sample: {:.2} s ({:e}), {} delays and {} rooms still at work", last as f32 / 48000.0, l[last], fx.delay.ringing(), fx.reverb.ringing());
    assert!(last < 4 * 48000);
    assert_eq!((fx.delay.ringing(), fx.reverb.ringing()), (0, 0));
}

#[test]
fn the_side_double_vanishes_in_mono_and_the_wide_one_does_not() {
    let x = guitar(96000);
    for (mode, mono_safe) in [("side", true), ("wide", false)] {
        let mut fx = section(json!([{"pc": 0, "double": {"mode": mode, "db": -3, "ms": 17}}]), &[]);
        let [l, r] = play(&mut fx, &x);
        let from = 9600;
        let mono: Vec<f32> = l.iter().zip(&r).map(|(l, r)| 0.5 * (l + r)).collect();
        let side: Vec<f32> = l.iter().zip(&r).map(|(l, r)| 0.5 * (l - r)).collect();
        let null = db(rms(&minus(&mono[from..], &x[from..]))) - db(rms(&x[from..]));
        let width = db(rms(&side[from..])) - db(rms(&x[from..]));
        let tilt = db(rms(&l[from..])) - db(rms(&r[from..]));
        println!("double {mode}: mono sum minus dry {null:.1} dB, side {width:.1} dB, left over right {tilt:.2} dB");
        assert!(tilt.abs() < 0.5 && width > -8.0);
        assert!(if mono_safe { null < -120.0 } else { null > -20.0 });
    }
}

#[test]
fn the_double_wanders_by_the_cents_it_says() {
    // the copy alone, from a sine: count its cycles' length against the dry's
    let mut fx = section(json!([{"pc": 0, "double": {"db": 0, "cents": 5, "low_cut_hz": 20}}]), &[]);
    let x = sine(1000.0, 0.5, 20 * 48000);
    let [l, r] = play(&mut fx, &x);
    let copy: Vec<f32> = l.iter().zip(&r).map(|(l, r)| 0.5 * (l - r)).collect();
    let mut ups = vec![];
    for i in 9600..copy.len() - 1 {
        if copy[i] < 0.0 && copy[i + 1] >= 0.0 {
            ups.push(i as f64 + (-copy[i] / (copy[i + 1] - copy[i])) as f64);
        }
    }
    let cents = ups.windows(101).map(|w| 1200.0 * (4800.0 / (w[100] - w[0])).log2()).fold((0.0f64, 0.0f64), |(a, b), c| (a.min(c), b.max(c)));
    println!("double at 5 cents: {:.2} to {:+.2} cents over 20 s", cents.0, cents.1);
    assert!(cents.0 > -5.3 && cents.1 < 5.3 && cents.1 - cents.0 > 4.0);
}

#[test]
fn each_modulation_has_its_own_image() {
    let x = guitar(8 * 48000);
    let from = 48000;
    for mode in MODES {
        let mut fx = section(json!([{"pc": 0, "mod": {"mode": mode}}]), &[]);
        let [l, r] = play(&mut fx, &x);
        let (l, r, x) = (&l[from..], &r[from..], &x[from..]);
        let corr = l.iter().zip(r).map(|(a, b)| (a * b) as f64).sum::<f64>() as f32 / (rms(l) * rms(r) * l.len() as f32);
        let (dl, dr) = (db(rms(l)) - db(rms(x)), db(rms(r)) - db(rms(x)));
        let mono: Vec<f32> = l.iter().zip(r).map(|(l, r)| 0.5 * (l + r)).collect();
        println!("{mode:<10} left {dl:+.2} dB, right {dr:+.2} dB, L/R correlation {corr:+.2}, mono {:+.2} dB", db(rms(&mono)) - db(rms(x)));
        assert!(dl.abs() < 3.5 && dr.abs() < 3.5, "{mode}");
        match *mode {
            "jc120" => {
                assert!(l.iter().zip(x).all(|(a, b)| a.to_bits() == b.to_bits()), "the left speaker is the guitar");
                assert!(corr < 0.3);
            }
            "tri" | "dimension" => assert!(corr < 0.9),
            _ => assert!(corr > 0.999), // mono in, mono out at width 0
        }
    }
}

#[test]
fn the_phaser_and_the_flanger_sweep_notches() {
    for mode in ["phaser", "flanger"] {
        let mut fx = section(json!([{"pc": 0, "mod": {"mode": mode, "rate_hz": 1.0, "depth": 1.0}}]), &[]);
        let [l, _] = play(&mut fx, &sine(800.0, 0.5, 4 * 48000));
        let level: Vec<f32> = l[48000..].chunks(240).map(|c| db(rms(c))).collect();
        let (lo, hi) = level.iter().fold((0.0f32, -99.0f32), |(a, b), v| (a.min(*v), b.max(*v)));
        println!("{mode}: an 800 Hz sine moves {:.1} dB in a sweep", hi - lo);
        assert!(hi - lo > 12.0);
    }
}

#[test]
fn the_reverb_is_as_loud_as_it_says_stereo_and_late_by_its_pre_delay() {
    // a guitar-shaped noise: 100 Hz - 2 kHz
    let mut lp = Filter::new(Cut::High, true);
    let mut hp = Filter::new(Cut::Low, false);
    lp.start(2000.0, true);
    hp.start(100.0, false);
    let mut seed = 3u32;
    let x: Vec<f32> = (0..10 * 48000).map(|_| {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        lp.run(hp.run([0.3 * seed as i32 as f32 / i32::MAX as f32; 2]))[0]
    }).collect();
    let mut fx = section(json!([{"pc": 0, "reverb": {"ir": "room0", "db": -12, "low_cut_hz": 20}}]), &[1.5]);
    let [l, r] = play(&mut fx, &x);
    let (wl, wr) = (minus(&l, &x), minus(&r, &x));
    let from = 2 * 48000;
    let level = db(rms(&wl[from..])) - db(rms(&x[from..]));
    let corr = wl[from..].iter().zip(&wr[from..]).map(|(a, b)| (a * b) as f64).sum::<f64>() as f32 / (rms(&wl[from..]) * rms(&wr[from..]) * (wl.len() - from) as f32);
    println!("reverb at -12 dB: {level:.2} dB against the dry, L/R correlation {corr:+.2}");
    assert!((level + 12.0).abs() < 0.7 && corr.abs() < 0.2);

    let mut fx = section(json!([{"pc": 0, "reverb": {"ir": "room0", "db": 0, "low_cut_hz": 20, "predelay_ms": 40}}]), &[0.5]);
    play(&mut fx, &vec![0.0; 4 * B]);
    let [l, _] = play(&mut fx, &click(9600));
    let first = l.iter().enumerate().skip(1).find(|(_, v)| v.abs() > 1e-5).unwrap().0;
    println!("a 40 ms pre-delay: the room starts at sample {first}");
    assert_eq!(first, 1920);
}

#[test]
fn it_ducks_under_the_playing_and_comes_back() {
    let run = |duck: f32| {
        let mut fx = section(json!([{"pc": 0, "delay": {"time": 250, "feedback": 0.9, "db": -6, "duck_db": duck, "duck_at_db": -30, "duck_ms": 200}}]), &[]);
        let mut x = sine(300.0, 0.3, 96000);
        x.resize(3 * 48000, 0.0);
        let [l, _] = play(&mut fx, &x);
        minus(&l, &x)
    };
    let (a, b) = (run(8.0), run(0.0));
    let change = |from: usize, to: usize| db(rms(&a[from..to])) - db(rms(&b[from..to]));
    let (under, after) = (change(48000, 90000), change(96000 + 43200, 3 * 48000));
    println!("ducking 8 dB: {under:.2} dB while playing, {after:.2} dB 0.9 s after");
    assert!((under + 8.0).abs() < 0.1 && after.abs() < 0.1);
}

#[test]
fn no_change_clicks() {
    // A 220 Hz sine through everything, and every parameter thrown across its range and back. The
    // measure is the sharpest corner against the same sine's own with nothing moving: a click is a
    // step, and a step of 1 % of the sine makes a corner twelve times the sine's.
    let base = json!([{"pc": 0, "double": {}, "mod": {"mode": "tri"}, "delay": {"time": 300, "feedback": 0.4, "db": -6},
                       "reverb": {"ir": "room0", "db": -10}, "level": {"mid_db": 2, "low_cut_hz": 60}},
                      {"pc": 1, "delay": {"type": "bbd", "time": 180}, "mod": {"mode": "ce1"}, "reverb": {"ir": "room1"},
                       "lead": {"level": {"db": 3, "mid_db": 4}, "delay": {"type": "tape", "time": 420}}}]);
    let x = sine(220.0, 0.25, 3 * 48000);
    let own = corner(&x);
    let mut worst: Vec<(f32, String)> = vec![];
    let mut test = |name: &str, change: &dyn Fn(&mut Fx, usize)| {
        let mut fx = section(base.clone(), &[0.6, 0.4]);
        let y = play_with(&mut fx, &x, B, |fx, i| change(fx, i));
        let c = y.iter().map(|y| corner(&y[96 * B..])).fold(0.0, f32::max) / 0.25;
        worst.push((db(c), name.to_string()));
    };
    test("nothing", &|_, _| {});
    for (id, p) in PARAMS.iter().enumerate() {
        // Jump there and back, twice. The width and the feedbacks stay in their musical range.
        test(p.name, &|fx, i| match i {
            100 | 180 => fx.set(id, p.max.min(if p.kind == Kind::Ir { 1.0 } else { f32::MAX })),
            140 | 220 => fx.set(id, p.min),
            _ => {}
        });
    }
    let ch = 0xB0 | CHANNEL;
    test("preset changes", &|fx, i| if i >= 100 && i % 20 == 0 { fx.midi(&[0xC0, (i / 20 % 3) as u8]) });
    test("the lead switch", &|fx, i| match i {
        90 => fx.midi(&[0xC0, 1]),
        _ if i >= 120 && i % 20 == 0 => fx.midi(&[ch, CC_LEAD, if i % 40 == 0 { 127 } else { 0 }]),
        _ => {}
    });
    test("the tuner", &|fx, i| if i >= 100 && i % 30 == 0 { fx.midi(&[0xB0, 29, if i % 60 == 0 { 0 } else { 127 }]) });
    worst.sort_by(|a, b| b.0.total_cmp(&a.0));
    println!("the sine's own corner {:.1} dB; the sharpest: ", db(own / 0.25));
    worst.iter().take(12).for_each(|(d, n)| println!("  {d:.1} dB  {n}"));
    for (d, n) in &worst {
        assert!(*d < -40.0, "{n}: a corner of {d:.1} dB: it clicks");
    }
}

#[test]
fn the_tuner_mutes_the_tails_and_they_do_not_come_back() {
    let mut fx = section(json!([{"pc": 0, "delay": {"time": 400, "feedback": 0.9, "db": 0}, "reverb": {"ir": "room0", "db": 0}}]), &[2.0]);
    let mut x = guitar(24000);
    x.resize(4 * 48000, 0.0);
    let [l, _] = play_with(&mut fx, &x, B, |fx, i| match i {
        60 => fx.midi(&[0xB0, 29, 127]),
        120 => fx.midi(&[0xB0, 29, 0]),
        _ => {}
    });
    assert!(rms(&l[55 * B..60 * B]) > 1e-3, "it rang before");
    let late = l[62 * B..].iter().position(|v| *v != 0.0);
    assert!(late.is_none(), "silent under the tuner, and after it: {late:?} {:e}", rms(&l[62 * B..]));
}

#[test]
fn it_follows_the_amps_program_changes_the_selector_and_the_lead_switch() {
    let mut fx = section(json!([
        {"pc": 0, "delay": {"time": 100, "db": -10}, "lead": {"level": {"db": 3}, "delay": {"db": -3}}},
        {"pc": 33, "mod": {"mode": "jc120"}},
    ]), &[]);
    let ch = 0xB0 | CHANNEL;
    let q = |fx: &mut Fx, msgs: &[&[u8]]| {
        msgs.iter().for_each(|m| fx.midi(m));
        play(fx, &[0.0; B]);
        let j = fx.mirror.json();
        (j["preset"].as_u64(), j["lead"] == true, j["params"]["delay.on"] == true, j["params"]["delay.db"].as_f64().unwrap() as f32)
    };
    assert_eq!(q(&mut fx, &[&[0xC0, 0]]), (Some(0), false, true, -10.0));
    assert_eq!(q(&mut fx, &[&[ch, CC_LEAD, 127]]), (Some(0), true, true, -3.0));
    // the clean amp's preset waits for the Selector
    assert_eq!(q(&mut fx, &[&[0xC1, 33]]).0, Some(0));
    assert_eq!(q(&mut fx, &[&[0xB0, 81, 127]]), (Some(33), false, false, -12.0));
    assert_eq!(fx.mirror.json()["params"]["mod.mode"], "jc120");
    assert_eq!(q(&mut fx, &[&[0xB0, 81, 0]]), (Some(0), false, true, -10.0)); // back, and not on the lead
    // a preset the config doesn't know: no effects
    assert_eq!(q(&mut fx, &[&[0xC0, 5]]), (None, false, false, -12.0));
    // a knob after the Program Change in one burst wins; the next Program Change resets it
    let [fine, coarse] = wire(DLY_DB, -7.5, CHANNEL);
    let got = q(&mut fx, &[&[0xC0, 0], &fine, &coarse]).3;
    assert!((got + 7.5).abs() < 0.01, "{got}");
    assert_eq!(q(&mut fx, &[&[0xC0, 0]]).3, -10.0);
    // unless it was stored
    q(&mut fx, &[&fine, &coarse, &[ch, CC_STORE, 127]]);
    assert!((q(&mut fx, &[&[0xC0, 5], &[0xC0, 0]]).3 + 7.5).abs() < 0.01);
    // one plain CC spans the range by itself
    assert_eq!(q(&mut fx, &[&[ch, 48, 127]]).3, 6.0);
}

#[test]
fn the_audio_path_never_allocates() {
    let rooms = [2.0, 1.0, 0.5, 1.5];
    let presets: Vec<Value> = (0..4).map(|k| json!({
        "pc": k, "level": {"db": 1, "mid_db": 2, "low_cut_hz": 80}, "double": {"mode": DOUBLES[k % 2]}, "mod": {"mode": MODES[k + 3]},
        "delay": {"type": TYPES[k % 3], "time": 100 + 90 * k, "feedback": 0.8, "duck_db": 6}, "reverb": {"ir": format!("room{k}")},
        "lead": {"level": {"db": 3}, "delay": {"time": 333}},
    })).collect();
    let mut fx = section(presets.into(), &rooms);
    let x = guitar(B);
    let (mut l, mut r) = (x.clone(), x.clone());
    crate::no_denormals();
    let before = ALLOCS.with(Cell::get);
    for i in 0..2000usize {
        if i % 9 == 0 {
            fx.midi(&[0xC0, (i / 9 % 5) as u8]);
        }
        if i % 7 == 0 {
            fx.midi(&[0xB0 | CHANNEL, CC_LEAD, (i % 128) as u8]);
        }
        fx.midi(&[0xB0 | CHANNEL, (i % 118) as u8, (i * 37 % 128) as u8]);
        fx.midi(&[0xB0, 29, if i % 50 > 45 { 127 } else { 0 }]);
        l.copy_from_slice(&x);
        r.copy_from_slice(&x);
        fx.process(&mut l, &mut r, &x);
        if !l.iter().chain(&r).all(|v| v.is_finite() && v.abs() < 50.0) {
            panic!("block {i}: it blew up");
        }
    }
    assert_eq!(ALLOCS.with(Cell::get) - before, 0);
}

#[test]
fn the_cycle_length_does_not_change_the_sound() {
    let p = json!([{"pc": 0, "double": {}, "mod": {"mode": "tri"}, "delay": {"type": "tape", "time": 200, "db": -6}, "reverb": {"ir": "room0"}}]);
    let x = guitar(96000);
    let [a, _] = play_with(&mut section(p.clone(), &[1.0]), &x, 512, |_, _| {});
    for block in [256, 1024] {
        let [b, _] = play_with(&mut section(p.clone(), &[1.0]), &x, block, |_, _| {});
        let null = db(rms(&minus(&a, &b))) - db(rms(&a));
        println!("512 against {block}: {null:.1} dB");
        assert!(null < -90.0);
    }
}

/// With `RIGD_FX_LIB` set, every test here plays the Blood effects. This one makes them trap half way through a block.
#[test]
fn a_trap_in_the_blood_effects_leaves_the_rust_ones_playing() {
    let preset = json!([{"pc": 0, "level": {"db": 3, "low_cut_hz": 90, "mid_db": 4}, "double": {"mode": "wide"}, "mod": {"mode": "ce1"},
                         "delay": {"type": "tape", "time": 220, "feedback": 0.4}, "reverb": {"ir": "room0", "db": -14}}]);
    let x = guitar(48000 * 3);
    let k = 100; // the block that traps
    let step = |x: &[f32]| x.windows(2).fold(0.0f32, |m, w| m.max((w[1] - w[0]).abs()));
    for which in [1, 2] {
        let (mut fx, mut rust) = (section(preset.clone(), &[1.0]), section(preset.clone(), &[1.0]));
        rust.blood = None;
        if fx.blood.is_none() {
            eprintln!("no RIGD_FX_LIB: skipped");
            return;
        }
        let mut told = 0;
        let got = play_with(&mut fx, &x, B, |fx, i| {
            told += fx.mirror.fell_back.swap(false, Ordering::Relaxed) as u32;
            if i == k {
                fx.blood.as_mut().unwrap().trip(which);
            }
        });
        // the block that traps, on its own: no allocation, and no more time than a few blocks
        let mut again = section(preset.clone(), &[1.0]);
        play(&mut again, &x[..B * 20]);
        let (mut l, mut r) = (x[..B].to_vec(), x[..B].to_vec());
        let mut cost = |fx: &mut Fx| {
            let (t, a) = (std::time::Instant::now(), ALLOCS.with(Cell::get));
            fx.process(&mut l, &mut r, &x[..B]);
            (t.elapsed().as_secs_f64() * 1e6, ALLOCS.with(Cell::get) - a)
        };
        let (plain, _) = cost(&mut again);
        again.blood.as_mut().unwrap().trip(which);
        let (trap, allocs) = cost(&mut again);
        println!("trap block: {trap:.0} us (the one before it {plain:.0} us, a cycle {:.0} us), {allocs} allocations", B as f64 / 0.048);
        assert_eq!(allocs, 0);
        let want = play(&mut rust, &x);
        assert!(fx.blood.as_ref().unwrap().dead() && told == 1, "one line in the log");
        for side in 0..2 {
            let (got, want) = (&got[side], &want[side]);
            assert!(got.iter().all(|v| v.is_finite()));
            assert!(got[..k * B] == want[..k * B] || got[..k * B].iter().zip(&want[..k * B]).all(|(a, b)| (a - b).abs() <= 1e-6), "before the trap it's the Rust effects within -120 dBFS");
            // the first 2 ms, where the two paths meet, and the whole rest
            let (seam, there, all) = (step(&got[k * B - 1..k * B + 96]), step(&want[k * B - 1..k * B + 96]), step(want));
            let late = got.len() - 24000;
            println!("trap in {}, side {side}: worst step at the seam {seam:.4} (Rust alone {there:.4}, its worst anywhere {all:.4}), peak after {:.3} (Rust {:.3}), level at the end {:+.2} dB",
                     ["the front", "the tails"][which as usize - 1], got[k * B..].iter().fold(0.0f32, |m, v| m.max(v.abs())), want[k * B..].iter().fold(0.0f32, |m, v| m.max(v.abs())), db(rms(&got[late..]) / rms(&want[late..])));
            assert!(step(&got[k * B - 1..]) <= 1.5 * all, "a click");
            assert!((db(rms(&got[late..]) / rms(&want[late..]))).abs() < 1.0, "the effects are gone");
        }
    }
}
