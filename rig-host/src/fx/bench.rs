//! `rigd fx bench [CONFIG]`: what each block costs of one 512-frame cycle at 48 kHz (10.67 ms).
//! The rig's budget for the whole section, in series, is 0.05 of a cycle (docs/board-redesign.md).
//! Each figure is the thread's own CPU time, and the wall clock beside it (other work on the
//! machine shows there). Every row plays the same thing three times: `own max` is the dearest cycle
//! when each cycle counts at its cheapest pass, so what's left is the section's own worst, without
//! the interrupts and neighbors that a single pass's max catches. With a CONFIG, its
//! reverbs are used and its dearest presets follow; without, a 2.0 s stereo room of noise.

use std::path::Path;
use std::time::Instant;

use anyhow::Result;
use serde_json::{json, Value};

use super::params::CC_LEAD;
use super::Fx;
use crate::rig::Config;

const BLOCK: usize = 512;
const CYCLE_US: f64 = 1e6 * BLOCK as f64 / 48000.0;
const CYCLES: usize = 4688; // 50 s
const PASSES: usize = 3;
const WARM: usize = 400;

fn thread_us() -> f64 {
    let mut ts = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    unsafe { libc::clock_gettime(libc::CLOCK_THREAD_CPUTIME_ID, &mut ts) };
    ts.tv_sec as f64 * 1e6 + ts.tv_nsec as f64 * 1e-3
}

/// A picked-guitar stand-in: decaying bursts of soft noise, so every envelope and filter works.
pub fn guitar(n: usize) -> Vec<f32> {
    let (mut seed, mut soft) = (1u32, 0.0f32);
    (0..n).map(|i| {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        let env = (-((i % 12000) as f32) / 5000.0).exp();
        soft += 0.2 * (seed as i32 as f32 / i32::MAX as f32 - soft); // 6 dB/oct over 1.7 kHz
        0.8 * env * soft
    }).collect()
}

/// A room of noise falling 60 dB over `seconds`.
pub fn room(channels: usize, seconds: f32) -> Vec<Vec<f32>> {
    let n = (seconds * 48000.0) as usize;
    let mut seed = 7u32;
    (0..channels).map(|_| (0..n).map(|i| {
        seed = seed.wrapping_mul(1664525).wrapping_add(1013904223);
        (seed as i32 as f32 / i32::MAX as f32) * 10f32.powf(-3.0 * i as f32 / n as f32)
    }).collect()).collect()
}

/// A config with only an effects section, for the bench and the tests.
pub fn config(fx: Value) -> Config {
    serde_json::from_value(json!({
        "plugin": "", "guitar_port": "", "out_ports": ["", ""], "instances": [],
        "ccs": {"control_channel": 0, "select": 81, "tuner_mute": 29, "harmony": 25}, "fx": fx,
    })).expect("a config")
}

/// Per cycle, by CPU time: mean, p99, max, and the worst of the per-cycle minimums; by the wall
/// clock: p99, max.
fn cost(build: &dyn Fn() -> Result<Fx>, each: impl Fn(&mut Fx, usize)) -> Result<[f64; 6]> {
    let x = guitar(BLOCK * 200);
    let (mut l, mut r) = (vec![0.0; BLOCK], vec![0.0; BLOCK]);
    let (mut cpu, mut wall, mut own) = (vec![], vec![], vec![f64::MAX; CYCLES]);
    for _ in 0..PASSES {
        let mut fx = build()?;
        for i in 0..CYCLES + WARM {
            let src = &x[(i % 200) * BLOCK..][..BLOCK];
            l.copy_from_slice(src);
            r.copy_from_slice(src);
            each(&mut fx, i);
            let (t, c) = (Instant::now(), thread_us());
            fx.front(&mut l, &mut r);
            fx.tails(&mut l, &mut r, src);
            let (c, t) = (thread_us() - c, t.elapsed().as_secs_f64() * 1e6);
            if i >= WARM {
                cpu.push(c);
                wall.push(t);
                own[i - WARM] = own[i - WARM].min(c);
            }
            std::hint::black_box((&l, &r));
        }
    }
    let stat = |v: &mut Vec<f64>| {
        v.sort_by(f64::total_cmp);
        [v.iter().sum::<f64>() / v.len() as f64, v[v.len() * 99 / 100], v[v.len() - 1]]
    };
    let ([mean, p99, max], [_, w99, wmax]) = (stat(&mut cpu), stat(&mut wall));
    Ok([mean, p99, max, own.into_iter().fold(0.0, f64::max), w99, wmax])
}

pub fn run(cfg: Option<&Path>) -> Result<()> {
    crate::no_denormals();
    let user = cfg.map(Config::load).transpose()?;
    let irs = user.as_ref().and_then(|c| c.fx.as_ref()).and_then(|f| f.get("irs")).cloned();
    let build = |presets: Value, channels: usize, rooms: usize| -> Result<Fx> {
        if let (Some(irs), true) = (&irs, channels == 2 && rooms == 1) {
            let c = config(json!({"start": 0, "presets": presets, "irs": irs}));
            return Ok(Fx::new(&c, BLOCK)?.expect("it has an fx"));
        }
        let names: Vec<Value> = (0..rooms).map(|i| json!({"name": format!("room{i}"), "file": ""})).collect();
        let c = config(json!({"start": 0, "presets": presets, "irs": names}));
        let fx = serde_json::from_value(c.fx.clone().unwrap_or_default())?;
        let ir = super::reverb::prepare(room(channels, 2.0), 48000, 2.0)?;
        Fx::build(&c, fx, vec![ir; rooms], BLOCK)
    };
    let name = irs.as_ref().and_then(|i| i[0]["name"].as_str()).unwrap_or("room0").to_string();
    let wide = json!({"mode": "wide", "db": -6});
    let duck = json!({"time": ["1/8.", "1/4"], "feedback": 0.4, "low_cut_hz": 150, "high_cut_hz": 6000, "duck_db": 6});
    let tape = json!({"type": "tape", "time": ["1/8.", "1/4"], "feedback": 0.4, "duck_db": 6});
    let rev = json!({"ir": name, "db": -14, "predelay_ms": 30, "high_cut_hz": 8000, "from_delay": 0.4});
    let lvl = json!({"db": 2.5, "low_cut_hz": 80, "mid_db": 3});
    let rows: Vec<(&str, Value, usize)> = vec![
        ("nothing on", json!({}), 2),
        ("level, low cut, mids", json!({"level": lvl}), 2),
        ("double side", json!({"double": {}}), 2),
        ("double wide", json!({"double": wide}), 2),
        ("mod ce2", json!({"mod": {"mode": "ce2"}}), 2),
        ("mod ce1", json!({"mod": {"mode": "ce1"}}), 2),
        ("mod jc120", json!({"mod": {"mode": "jc120"}}), 2),
        ("mod tri", json!({"mod": {"mode": "tri"}}), 2),
        ("mod dimension", json!({"mod": {"mode": "dimension"}}), 2),
        ("mod flanger", json!({"mod": {"mode": "flanger"}}), 2),
        ("mod phaser", json!({"mod": {"mode": "phaser"}}), 2),
        ("delay digital", json!({"delay": duck}), 2),
        ("delay tape", json!({"delay": tape}), 2),
        ("delay bbd", json!({"delay": {"type": "bbd", "time": 300}}), 2),
        ("reverb stereo", json!({"reverb": rev}), 2),
        ("reverb true stereo", json!({"reverb": {"ir": "room0", "db": -14}}), 4),
        ("all, in series", json!({"level": lvl, "double": {}, "mod": {"mode": "tri"}, "delay": tape, "reverb": rev}), 2),
    ];
    println!("of one {BLOCK}-frame cycle ({CYCLE_US:.0} us), {PASSES} x {CYCLES} cycles each; the budget for all of it is 0.0500");
    println!("{:<34} {:>8} {:>8} {:>8} {:>8}   {:>8} {:>8}", "", "cpu mean", "p99", "max", "own max", "wall p99", "max");
    let print = |name: &str, c: [f64; 6]| {
        let c = c.map(|x| format!("{:>8.4}", x / CYCLE_US));
        println!("{name:<34} {} {} {} {}   {} {}", c[0], c[1], c[2], c[3], c[4], c[5]);
    };
    for (name, mut p, channels) in rows {
        p["pc"] = 0.into();
        let p = json!([p]);
        print(name, cost(&|| build(p.clone(), channels, 1), |_, _| {})?);
    }
    // A sound change every second between four full presets, each with its own delay and room:
    // three delays and three rooms sounding at once.
    let presets: Vec<Value> = (0..4).map(|k| json!({
        "pc": k, "level": lvl, "double": {}, "mod": {"mode": "tri"},
        "delay": {"type": "tape", "time": 400 + 50 * k, "feedback": 0.6, "duck_db": 6},
        "reverb": {"ir": format!("room{k}"), "db": -14, "predelay_ms": 30, "high_cut_hz": 8000, "from_delay": 0.4},
    })).collect();
    let presets = Value::from(presets);
    let change = |fx: &mut Fx, i: usize| if i % 94 == 0 { fx.midi(&[0xC0, (i / 94 % 4) as u8]) };
    print("all, a new preset every second", cost(&|| build(presets.clone(), 2, 4), change)?);
    // The config's own presets, both scenes with their delay and modulation on: the three dearest.
    if let Some(mut c) = user {
        let list = c.fx.as_ref().and_then(|f| f["presets"].as_array()).cloned().unwrap_or_default();
        let every = irs.as_ref().and_then(|i| i.as_array()).cloned().unwrap_or_default();
        let mut got = vec![];
        for p in &list {
            for lead in [0u8, 127] {
                let f = c.fx.as_mut().expect("it has presets");
                f["start"] = p["pc"].clone();
                f["presets"] = json!([p]); // and only its own room, or each pass loads them all
                f["irs"] = every.iter().filter(|r| r["name"] == p["reverb"]["ir"]).cloned().collect();
                let on = |fx: &mut Fx, i: usize| if i == 0 {
                    for m in [[CC_LEAD, lead], [40, 127], [20, if p.get("mod").is_some() { 127 } else { 0 }]] {
                        fx.midi(&[0xB0 | super::CHANNEL, m[0], m[1]]);
                    }
                };
                got.push((format!("{} {}", p["name"].as_str().unwrap_or("?"), if lead > 0 { "(lead)" } else { "" }),
                          cost(&|| Ok(Fx::new(&c, BLOCK)?.expect("it has an fx")), on)?));
            }
        }
        got.sort_by(|a, b| b.1[0].total_cmp(&a.1[0]));
        println!("the dearest of this config's {} presets, delay and modulation switched on:", list.len());
        got.into_iter().take(3).for_each(|(name, c)| print(&name, c));
    }
    Ok(())
}

/// `rigd fx pace CONFIG FRAMES SECONDS OUT.csv`: the Blood effects (`RIGD_FX_LIB`) and the Rust ones on one realtime thread
/// (SCHED_FIFO 83), each once per period in random order, with a new preset every 0.5 s, a knob every 0.1 s and the tuner
/// now and then (experiments D130, `limits.txt`). With `heap.c` preloaded it counts the thread's heap calls too.
pub fn pace(cfg: &Path, frames: usize, seconds: f64, out: &Path) -> Result<()> {
    let c = Config::load(cfg)?;
    let mut both = [Fx::new(&c, frames)?.expect("an fx section"), Fx::new(&c, frames)?.expect("an fx section")];
    anyhow::ensure!(both[0].blood.is_some(), "RIGD_FX_LIB names no library that fits");
    both[1].blood = None;
    let heap: Option<unsafe extern "C" fn() -> libc::c_ulong> = unsafe { std::mem::transmute(libc::dlsym(libc::RTLD_DEFAULT, c"heap_calls".as_ptr())) };
    let heap = move || heap.map_or(0, |f| unsafe { f() });
    let blocks = (seconds * 48000.0 / frames as f64) as usize;
    let per = move |s: f64| ((s * 48000.0 / frames as f64) as usize).max(1);
    let x = guitar(48000);
    let rows = std::thread::spawn(move || -> Result<Vec<[u64; 5]>> {
        crate::no_denormals();
        let p = libc::sched_param { sched_priority: 83 };
        anyhow::ensure!(unsafe { libc::sched_setscheduler(0, libc::SCHED_FIFO, &p) } == 0, "no realtime priority");
        let mut rows = vec![[1u64; 5]; blocks * 2];
        let (mut l, mut r, mut key) = (vec![0.0f32; frames], vec![0.0f32; frames], vec![0.0f32; frames]);
        let mut seed = 130u32;
        let mut dice = move || { seed = seed.wrapping_mul(1664525).wrapping_add(1013904223); seed >> 16 };
        let period = std::time::Duration::from_nanos((frames as u64 * 1_000_000_000) / 48000);
        let mut due = Instant::now();
        let presets = both[0].bank.len().max(1) as u32;
        let pcs: Vec<u8> = (0..128u8).filter(|p| both[0].by_pc[*p as usize].is_some()).collect();
        for b in 0..blocks {
            for (i, k) in key.iter_mut().enumerate() {
                *k = x[(b * frames + i) % x.len()];
            }
            let mut midi = [[0u8; 3]; 4];
            let mut n = 0;
            let mut say = |m| { midi[n] = m; n += 1 };
            if b % per(0.5) == 0 {
                say([0xC0 | both[0].amps[0], pcs[(dice() % presets) as usize], 0]);
                say([0xB0 | super::CHANNEL, CC_LEAD, if b / per(0.5) % 2 == 1 { 127 } else { 0 }]);
            }
            if b % per(0.1) == per(0.1) / 2 {
                say([0xB0 | super::CHANNEL, super::PARAMS[dice() as usize % super::params::N].cc, (dice() % 128) as u8]);
            }
            let t = b % per(7.0);
            if t == per(6.0) || t == per(6.3) {
                say([0xB0 | both[0].ccs.control_channel, both[0].ccs.tuner_mute, if t == per(6.0) { 127 } else { 0 }]);
            }
            let first = (dice() & 1) as usize;
            for (turn, k) in [first, 1 - first].into_iter().enumerate() {
                l.copy_from_slice(&key);
                r.copy_from_slice(&key);
                let (h, t) = (heap(), Instant::now());
                midi[..n].iter().for_each(|m| both[k].midi(m));
                both[k].front(&mut l, &mut r);
                both[k].tails(&mut l, &mut r, &key);
                let ns = t.elapsed().as_nanos() as u64;
                rows[b * 2 + turn] = [k as u64, b as u64, ns, heap() - h, turn as u64];
                anyhow::ensure!(l.iter().chain(&r).all(|v| v.is_finite()), "block {b}: not a number");
            }
            due += period;
            match due.checked_duration_since(Instant::now()) {
                Some(d) => std::thread::sleep(d),
                None => due = Instant::now(),
            }
        }
        anyhow::ensure!(!both[0].blood.as_ref().is_some_and(|b| b.dead()), "the library trapped");
        Ok(rows)
    }).join().map_err(|_| anyhow::anyhow!("the thread panicked"))??;
    let mut text = String::from("language,frames,block,us,heap_calls,turn\n");
    for [k, b, ns, h, turn] in rows {
        text += &format!("{},{frames},{b},{:.2},{h},{turn}\n", ["blood", "rust"][k as usize], ns as f64 / 1e3);
    }
    Ok(std::fs::write(out, text)?)
}
