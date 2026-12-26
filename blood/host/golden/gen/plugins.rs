//! The same script blood/host/plugin/main.blood runs, on rigd's own hosts. Floats are printed as their bits.
use std::path::Path;
use std::time::Duration;

use crate::{clap::Plugin, lv2};

/// A made-up signal: two slow triangles with a step in them.
fn tone(at: usize, side: usize) -> f32 {
    let p = ((at * (3 + side)) % 200) as f32 / 100.0;
    (if p < 1.0 { p } else { 2.0 - p }) - 0.5 + if at % 97 == 0 { 0.25 } else { 0.0 }
}

fn show(l: &[f32], r: &[f32]) {
    for (a, b) in l.iter().zip(r) {
        println!("{} {}", a.to_bits(), b.to_bits());
    }
}

pub fn clap(path: &str) -> anyhow::Result<()> {
    let mut p = Plugin::load(Path::new(path), "Test", false)?;
    println!("ports {:?} {:?} pitch {:?} {:?}", p.inputs, p.outputs, p.pitch_st(), p.pitch_now());
    println!("refused {}", p.load_state(b"nonsense").is_err());
    p.load_state(b"gain 1.5")?;
    for (id, name, lo, hi, v) in p.params() {
        println!("param {id} {name} {} {} {}", lo.to_bits(), hi.to_bits(), v.to_bits());
    }
    p.activate(48000.0, 64)?;
    std::thread::sleep(Duration::from_millis(5));
    p.idle();
    p.idle();
    let mut a = p.processor(64);
    let mut at = 0;
    for (k, n) in [64usize, 17, 1, 64, 7, 64, 33].into_iter().enumerate() {
        match k {
            0 => { a.midi(0, &[0xC0, 5]); a.midi(3, &[0xB0, 7, 99]); a.pitch(-4); a.midi(3, &[]); a.midi(63, &[0xF8]) }
            1 => (0..520).for_each(|i| a.midi(i / 40, &[0x90, (i % 128) as u8, (i / 128) as u8, 9])),
            2 => (0..5).for_each(|i| a.pitch(i * 9)),
            4 => a.pitch(0),
            _ => {}
        }
        let l: Vec<f32> = (0..n).map(|i| tone(at + i, 0)).collect();
        let r: Vec<f32> = (0..n).map(|i| tone(at + i, 1)).collect();
        let (mut ol, mut or) = (vec![0.0; n], vec![0.0; n]);
        a.process(&l, &r, &mut ol, &mut or);
        show(&ol, &or);
        at += n;
    }
    a.stop();
    println!("errors {} pitch {:?} restart {}", a.errors, p.pitch_now(), p.shared.restart_requested.load(std::sync::atomic::Ordering::Acquire));
    let (latency, state) = p.golden_save();
    print!("latency {latency}\n{}", String::from_utf8_lossy(&state));
    Ok(())
}

/// `cfg` is a SlotCfg; the MIDI comes one message before each block.
pub fn lv2(cfg: &str) -> anyhow::Result<()> {
    let host = lv2::Host::new(256)?;
    let mut s = host.slot(&serde_json::from_str(cfg)?, 48000.0)?;
    println!("{:?}", s.bindings());
    let mut at = 0;
    for k in 0..40usize {
        s.midi(&[0xB0, 20, (k * 13 % 128) as u8]);
        if k % 9 == 8 { s.midi(&[0xB0, 21, 127]) }
        s.midi(&[0xE0, (k * 31 % 128) as u8, (k * 7 % 128) as u8]);
        let n = [256, 64, 1, 100][k % 4];
        let mut l: Vec<f32> = (0..n).map(|i| tone(at + i, 0)).collect();
        let mut r: Vec<f32> = (0..n).map(|i| tone(at + i, 1)).collect();
        s.process(&mut l, &mut r);
        host.run_workers();
        println!("block {k} active {}", s.active);
        show(&l, &r);
        at += n;
    }
    println!("errors {}", s.errors);
    Ok(())
}
