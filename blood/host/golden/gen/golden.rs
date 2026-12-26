//! blood/host/golden/cases.json, from rigd's own code. Every input is made up.
use std::sync::mpsc::channel;
use std::sync::{atomic::Ordering, Arc};
use std::time::Duration;

use serde_json::{json, Value};

use crate::metronome::{Clicker, Cmd};
use crate::rig::*;
use crate::{ears, lv2, metronome, midi, pitch, recorder};

/// xorshift: the same cases every run.
struct Rng(u64);
impl Rng {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        self.0 >> 8
    }
    fn below(&mut self, n: u64) -> u64 { self.next() % n }
    fn unit(&mut self) -> f64 { self.below(1 << 24) as f64 / (1u64 << 24) as f64 }
}

fn q(s: &str) -> String { Value::from(s).to_string() }
fn bits(x: &[f32]) -> Vec<u32> { x.iter().map(|v| v.to_bits()).collect() }

fn slots(v: &[lv2::SlotCfg]) -> String {
    v.iter().map(|s| {
        let p: Vec<String> = s.params.iter().map(|(k, v)| format!("{}={}", q(k), v.to_bits())).collect();
        let b: Vec<String> = s.bindings.iter().map(|b| {
            format!("({} {} {} {} {} {} {} {})", b.port, q(&b.kind), b.channel, b.cc, b.log, b.invert, b.hook, b.latch)
        }).collect();
        format!("<{} {} {} {{{}}} [{}]>", q(&s.uri), q(&s.label), s.activated, p.join(","), b.join(","))
    }).collect()
}

/// Every field, in one line both sides write the same way. Floats as their bits.
fn dump(c: &Config) -> String {
    let mut o = format!("{} {} [{}] {} {} {} ", q(&c.plugin), q(&c.guitar_port),
        c.guitar_ports.iter().map(|p| q(p)).collect::<Vec<_>>().join(","), q(&c.out_ports[0]), q(&c.out_ports[1]), q(&c.seq_client));
    o += &c.record_dir.as_ref().map_or("none".into(), |d| q(d));
    let k = &c.ccs;
    o += &format!(" {} {} {} {} {}", k.control_channel, k.select, k.tuner_mute, k.harmony, k.harmony_state.map_or("none".into(), |v| v.to_string()));
    o += &format!(" front{}", slots(&c.front));
    for i in &c.instances {
        o += &format!(" inst {} {:?} {} {} {}", q(&i.name), i.role, i.channel, i.tail_channel, q(&i.state));
        for t in &i.tails {
            o += &format!(" tail {} {} {}", q(&t.file), t.mix.to_bits(), t.enabled);
        }
        o += &format!(" pre{} post{}", slots(&i.pre), slots(&i.post));
    }
    o += &format!(" {:?} bus{} fx {}", c.downshift, slots(&c.bus), c.fx.as_ref().map_or("none".into(), |v| v.to_string()));
    o + &format!(" guitar {}", c.guitar_candidates().iter().map(|p| q(p)).collect::<Vec<_>>().join(","))
}

const FULL: &str = r#"{
  "plugin": "/tmp/made up/x.clap", "guitar_port": "raw:capture_AUX1",
  "guitar_ports": ["raw:capture_AUX1", "", "split:capture_MONO", "raw:capture_AUX1"],
  "out_ports": ["out:L", "out:R"], "seq_client": "rig\u00e9\n\ud83c\udfb8", "record_dir": "/tmp/takes",
  "ccs": {"control_channel": 0, "select": 81, "tuner_mute": 29, "harmony": 25, "harmony_state": 116, "later": [1, {"a": null}]},
  "front": [{"uri": "urn:a", "label": "Gate", "activated": true, "params": {"9": -1.5, "10": 3, "2": 0.1, "9": 1e-3},
    "bindings": [{"port": 4, "kind": "cc", "channel": 0, "cc": 7, "log": true}, {"port": "activate", "kind": "cc14", "channel": 15, "cc": 255, "latch": true, "hook": false, "invert": true}]}],
  "instances": [
    {"name": "Heavy", "role": "heavy", "channel": 0, "tail_channel": 8, "state": "a.state", "tails": [{"file": "t.wav", "mix": 0.35, "enabled": true}, {"file": "u.wav", "mix": 1, "enabled": false}]},
    {"name": "Clean", "role": "clean", "channel": 1, "tail_channel": 9, "state": "b.state", "pre": [{"uri": "urn:b", "label": "", "activated": false}], "post": []},
    {"name": "Harmony", "role": "harmony", "channel": 2, "tail_channel": 10, "state": "c.state"}],
  "downshift": "rigd", "bus": [{"uri": "urn:c", "label": "Limiter", "activated": true, "params": {}}],
  "fx": {"z": [1, -2, 3.5, 1e20, 1.5e-7, -0, 0.00001, 123456789012345678901], "a": {"on": true, "s": "q\"\\\u0007\u007f"}, "m": null}
}"#;
const SMALL: &str = r#"{"plugin": "x", "guitar_port": "g", "out_ports": ["a", "b"], "ccs": {"control_channel": 0, "select": 81, "tuner_mute": 29, "harmony": 25}, "instances": []}"#;

fn configs(r: &mut Rng) -> Vec<Value> {
    let mut texts: Vec<String> = vec![FULL.into(), SMALL.into(), "".into(), "  \n ".into(), "null".into(), "[]".into(), "7".into(), "\"x\"".into(), "{}".into(),
        format!("{SMALL} x"), format!("{SMALL}\n\n]"), format!("\n{SMALL}\n")];
    // one change each to the small config: what a wrong export could write
    for (a, b) in [
        (r#""plugin": "x""#, r#""plugin": 5"#), (r#""plugin": "x""#, r#""plugin": null"#), (r#""plugin": "x""#, r#""plugin": true"#),
        (r#""plugin": "x""#, r#""plugin": -2.50"#), (r#""plugin": "x""#, r#""plugin": ["x"]"#), (r#""plugin": "x""#, r#""plugin": {"x": 1}"#),
        (r#""plugin": "x", "#, ""), (r#""plugin": "x""#, r#""plugin": "x", "plugin": "y""#), (r#""plugin": "x""#, r#""plugin": "\x""#),
        (r#""plugin": "x""#, "\"plugin\": \"a\tb\""), (r#""plugin": "x""#, r#""plugin": "\ud800""#), (r#""plugin": "x""#, r#""plugin": "\udc00""#),
        (r#""plugin": "x""#, r#""plugin": "\u12G4""#), (r#""plugin": "x""#, r#""plugin" "x""#), (r#""plugin": "x""#, r#"plugin: "x""#),
        (r#"["a", "b"]"#, r#"["a"]"#), (r#"["a", "b"]"#, r#"[]"#), (r#"["a", "b"]"#, r#"["a", "b", "c"]"#), (r#"["a", "b"]"#, r#"["a", "b",]"#),
        (r#"["a", "b"]"#, r#"["a",]"#), (r#"["a", "b"]"#, r#"["a" "b"]"#), (r#"["a", "b"]"#, r#""a""#), (r#"["a", "b"]"#, r#"["a", 2]"#),
        ("81", "256"), ("81", "-1"), ("81", "81.0"), ("81", "081"), ("81", "\"81\""), ("81", "8.1e1"), ("81", "null"), ("81", "18446744073709551616"), ("81", "- 1"), ("81", "1."), ("81", "1e"), ("81", "-0"),
        (r#""harmony": 25"#, r#""harmony": 25, "harmony_state": null"#), (r#""harmony": 25"#, r#""harmony": 25, "harmony_state": 300"#),
        (r#""harmony": 25"#, r#""harmony": 25, "harmony": 26"#), (r#", "harmony": 25"#, ""), (r#""harmony": 25"#, r#""harmony": 25,"#),
        (r#""instances": []"#, r#""instances": {}"#), (r#""instances": []"#, r#""instances": [{}]"#), (r#", "instances": []"#, ""),
        (r#""instances": []"#, r#""instances": [{"name": "H", "role": "loud"}]"#), (r#""instances": []"#, r#""instances": [{"name": "H", "role": 3}]"#),
        (r#""instances": []"#, "\"instances\": [\n  {\"name\": \"H\",\n   \"role\": \"heavy\", \"channel\": 0}\n]"),
        (r#""instances": []"#, r#""instances": [], "downshift": "both""#), (r#""instances": []"#, r#""instances": [], "downshift": null"#),
        (r#""instances": []"#, r#""instances": [], "record_dir": 4"#), (r#""instances": []"#, r#""instances": [], "record_dir": null, "fx": null"#),
        (r#""instances": []"#, r#""instances": [], "guitar_ports": null"#), (r#""instances": []"#, r#""instances": [], "guitar_ports": "a""#),
        (r#""instances": []"#, r#""instances": [], "later": [1,]"#), (r#""instances": []"#, r#""instances": [], "later": {"a" 1}"#), (r#""instances": []"#, r#""instances": [], "later": {"a": tru}"#),
        (r#""instances": []"#, r#""instances": [], "later": {"a": 1,}"#), (r#""instances": []"#, r#""instances": [], "later": [1 2]"#), (r#""instances": []"#, r#""instances": [], "later": 1.x"#),
        (r#""instances": []"#, r#""instances": [], "fx": {"a": 1,}"#), (r#""instances": []"#, r#""instances": [], "fx": [1,]"#), (r#""instances": []"#, r#""instances": [], "fx": 1e400"#),
        (r#""instances": []"#, r#""instances": [], "fx": nul"#), (r#""instances": []"#, r#""instances": [], "fx": 0.30000000000000004441"#), (r#""instances": []"#, r#""instances": [], "fx": 1e-400"#),
        (r#""instances": []"#, r#""instances": [], "bus": [{"uri": "u", "label": "l", "activated": 1}]"#), (r#""instances": []"#, r#""instances": [], "bus": [{"uri": "u", "label": "l", "activated": true, "params": {"1": "2"}}]"#),
        (r#""instances": []"#, r#""instances": [], "bus": [{"uri": "u", "label": "l", "activated": true, "params": []}]"#), (r#""instances": []"#, r#""instances": [], "bus": [{"uri": "u", "label": "l", "activated": true, "bindings": [{"kind": "cc"}]}]"#),
    ] {
        assert!(SMALL.contains(a));
        texts.push(SMALL.replacen(a, b, 1));
    }
    for d in [126, 127, 128, 129] {
        texts.push(SMALL.replacen("[]", &format!("[], \"fx\": {}{}", "[".repeat(d), "]".repeat(d)), 1));
    }
    // where a printed number turns to an exponent
    texts.push(SMALL.replacen("[]", "[], \"fx\": [1.25e-4, 1e-4, 9.99e-5, -1.234e-5, 1e-5, 9.9e-6, 1e15, 1.5e15, 1e16, 9007199254740993.0, 12345678901234567.0, 1e17, 1.25e17, 5e-324, 1.7976931348623157e308]", 1));
    for k in 0..40 {
        texts.push(FULL.char_indices().map(|(i, _)| i).nth(20 + k * 53).map(|i| FULL[..i].to_string()).unwrap_or(SMALL.into())); // cut short
    }
    for _ in 0..80 {
        // one byte of the full config changed
        let mut b: Vec<u8> = FULL.bytes().collect();
        let at = r.below(b.len() as u64) as usize;
        b[at] = b"\"{}[]:, 0-e.x\n"[r.below(14) as usize];
        texts.push(String::from_utf8(b).unwrap());
    }
    for _ in 0..60 {
        let e = r.below(60) as i64 - 30;
        texts.push(SMALL.replacen("[]", &format!("[], \"fx\": [{}{}.{}e{e}, {}]", if r.below(2) == 0 { "-" } else { "" }, r.below(1000), r.next(), r.unit()), 1));
    }
    texts.into_iter().map(|t| {
        let got: Result<Config, _> = serde_json::from_str(&t);
        json!({"text": t, "want": match &got { Ok(c) => dump(c), Err(e) => format!("error: {e}") }})
    }).collect()
}

fn controls(r: &mut Rng) -> Vec<Value> {
    (0..6).map(|k| {
        let ccs = Ccs { control_channel: 0, select: 81, tuner_mute: 29, harmony: 25, harmony_state: if k % 3 == 2 { None } else { Some(116) } };
        let (ch, tail) = [(0u8, 8u8), (1, 9), (2, 10)][k % 3];
        let mut c = Controls::default();
        let steps: Vec<Value> = (0..150).map(|_| {
            let status = [0xB0, 0xB0, 0xB0, 0xB0 + tail, 0xB0 + tail, 0xC0 + ch, 0x90, 0xE0 + ch, 0xF8, 0x40][r.below(10) as usize];
            let cc = [81, 29, 25, 116, r.below(128) as u8][r.below(5) as usize];
            let v = [0, 127, 63, 64, r.below(128) as u8][r.below(5) as usize];
            let msg = &[status, cc, v][..[3, 3, 3, 3, 3, 2, 1, 0][r.below(8) as usize]];
            let e = c.handle(msg, &ccs, ch, tail);
            let open: Vec<bool> = [Role::Heavy, Role::Clean, Role::Harmony].iter().map(|&x| c.input_open(x)).collect();
            json!({"msg": msg, "forward": e.forward, "tail": e.tail.map(|t| json!([t.0, t.1 as u8])).unwrap_or(json!([])),
                   "mix": e.tail_mix.map(|t| json!([t.0, t.1.to_bits()])).unwrap_or(json!([])), "state": [c.selector, c.tuner, c.harmony], "open": open})
        }).collect();
        json!({"state_cc": ccs.harmony_state, "channel": ch, "tail_channel": tail, "steps": steps})
    }).collect()
}

fn ramps(r: &mut Rng) -> Vec<Value> {
    (0..40).map(|k| {
        let start = [1.0, 0.0, r.unit() as f32][k % 3];
        let mut ramp = Ramp { value: start };
        let steps: Vec<Value> = (0..4).map(|_| {
            let target = [0.0, 1.0, r.unit() as f32, ramp.value, ramp.value + 5e-7][r.below(5) as usize];
            let x: Vec<f32> = (0..r.below(9)).map(|_| r.unit() as f32 * 2.0 - 1.0).collect();
            let mut y = x.clone();
            ramp.apply(target, &mut y);
            json!({"target": target.to_bits(), "x": bits(&x), "y": bits(&y), "value": ramp.value.to_bits()})
        }).collect();
        json!({"start": start.to_bits(), "steps": steps})
    }).collect()
}

fn tails(r: &mut Rng) -> Vec<Value> {
    (0..12).map(|k| {
        let mix = [0.0, 1.0, 1.5, r.unit() as f32][k % 4];
        let on = k % 2 == 0;
        let mut t = Tail::new([&[0.5], &[0.5]], mix, on, 4, 8).unwrap();
        let start = t.golden();
        let steps: Vec<Value> = (0..16).map(|_| {
            let (op, v) = (r.below(3), [r.unit() as f32, -0.5, 2.0][r.below(3) as usize]);
            match op {
                0 => t.set_mix(v),
                1 => t.set(v > 0.5),
                _ => t.process(&mut [0.0; 4], &mut [0.0; 4]),
            }
            json!({"op": op, "v": v.to_bits(), "on": t.golden().0, "gains": t.golden().1})
        }).collect();
        json!({"mix": mix.to_bits(), "start_on": on, "gains": start.1, "steps": steps})
    }).collect()
}

fn splits(r: &mut Rng) -> Vec<Value> {
    (0..60).map(|_| {
        let b: Vec<u8> = (0..r.below(14)).map(|_| if r.below(2) == 0 { 128 + r.below(128) as u8 } else { r.below(128) as u8 }).collect();
        json!({"bytes": b, "want": midi::split(&b)})
    }).collect()
}

fn sysex() -> Vec<Value> {
    let mut v: Vec<Vec<u8>> = (0..=255).step_by(3).map(|s| vec![0xF0, 0x7D, 1, s, 0xF7]).collect();
    v.extend((0..=255).step_by(17).map(|c| vec![0xF0, 0x7F, c, 6, c, 0xF7]));
    v.extend([vec![], vec![0xF0], vec![0xF0, 0x7D, 2, 60, 0xF7], vec![0xF0, 0x7D, 1, 60], vec![0xF0, 0x7E, 1, 6, 6, 0xF7], vec![0xF0, 0x7F, 1, 5, 6, 0xF7], vec![0xF0, 0x7F, 1, 6, 6, 0], vec![0xF0, 0x7D, 1, 60, 0xF7, 0]]);
    v.iter().map(|b| json!({"bytes": b, "pitch": midi::pitch(b), "mmc": midi::mmc(b)})).collect()
}

/// A reader exactly as far behind as the ring is long, and one more.
fn far_behind() -> Value {
    let bus = midi::Broadcast::new();
    let mut reader = bus.reader();
    let mut ops = vec![];
    for n in [1023u64, 1024, 1025, 1026] {
        for i in 0..n { bus.push(&[0xB0, 7, i as u8]) }
        ops.push(json!({"op": "push", "n": n, "msg": [0xB0, 7, 0], "seen": 0, "sum": 0}));
        let (mut seen, mut sum) = (0u64, 7u64);
        reader.each(true, |m| { seen += 1; sum = (sum * 31 + m.len() as u64) % 1_000_000_007; for b in m { sum = (sum * 257 + *b as u64) % 1_000_000_007 } });
        ops.push(json!({"op": "live", "n": 0, "msg": [], "seen": seen, "sum": sum}));
    }
    json!({"ops": ops})
}

/// One hit a cycle, around the latest that still strikes (1440 samples) and the cycle's own end.
fn edges() -> Value {
    let mut c = Clicker::new();
    let two = [vec![1.0f32, 0.5], vec![0.25f32]];
    let mut steps = vec![json!({"cmds": [{"op": "sounds", "plain": bits(&two[0]), "accent": bits(&two[1]), "t": 0, "kind": 0, "gain": 0, "old": 0}], "t0": 0, "out": []})];
    c.command(Cmd::Sounds(Box::new(two)));
    for (k, late) in [-1439.0, -1440.0, -1440.4, -1441.0, -1465.0, -0.5, 0.0, 0.5, 2.5, 3.0, 3.49, 3.5, 4.0].into_iter().enumerate() {
        let (t0, gain) = (10.0 + k as f64, 1.5f32);
        let t = t0 + late / 48000.0;
        c.command(Cmd::Hit { t, kind: 0, gain });
        let mut out = [0.0f32; 4];
        c.process(t0, 48000.0, &mut out);
        steps.push(json!({"cmds": [{"op": "hit", "plain": [], "accent": [], "t": t.to_bits(), "kind": 0, "gain": gain.to_bits(), "old": 0}], "t0": t0.to_bits(), "out": bits(&out)}));
    }
    json!({"sr": 48000.0, "steps": steps})
}

fn broadcasts(r: &mut Rng) -> Vec<Value> {
    (0..5).map(|k| {
        let bus = midi::Broadcast::new();
        let mut readers = vec![bus.reader()];
        let ops: Vec<Value> = (0..60).map(|_| match r.below(6) {
            0 | 1 => {
                let n = if k == 4 { 300 } else { 1 + r.below(3) };
                let msg: Vec<u8> = (0..r.below(5)).map(|_| r.below(256) as u8).collect();
                for i in 0..n {
                    let mut m = msg.clone();
                    if let Some(x) = m.last_mut() { *x = x.wrapping_add(i as u8) }
                    bus.push(&m);
                }
                json!({"op": "push", "n": n, "msg": msg, "seen": 0, "sum": 0})
            }
            2 => { bus.mark(); json!({"op": "mark", "n": 0, "msg": [], "seen": 0, "sum": 0}) }
            3 if readers.len() < 4 => { readers.push(bus.reader()); json!({"op": "reader", "n": 0, "msg": [], "seen": 0, "sum": 0}) }
            _ => {
                let i = r.below(readers.len() as u64) as usize;
                let live = r.below(2) == 0;
                let (mut seen, mut sum) = (0u64, 7u64);
                // every byte and length, in order, folded into one number
                readers[i].each(live, |m| { seen += 1; sum = (sum * 31 + m.len() as u64) % 1_000_000_007; for b in m { sum = (sum * 257 + *b as u64) % 1_000_000_007 } });
                json!({"op": if live { "live" } else { "each" }, "n": i, "msg": [], "seen": seen, "sum": sum})
            }
        }).collect();
        json!({"ops": ops})
    }).collect()
}

fn lines() -> Vec<Value> {
    let nums = ["12.5", "0", "-1", "+3.25", ".5", "5.", ".", "", "e5", "1e5", "1E-3", "1e", "inf", "-Infinity", "nan", "NaN", "1e999", "1_0", " 1", "0x10", "3.4028236e38", "16777217", "0.1", "123456789.123456789", "1.e2", "+", "infin"];
    let kinds = ["0", "1", "255", "256", "+1", "-1", "", "1.0", "007", "-0", "a", "+"];
    let mut v: Vec<String> = nums.iter().flat_map(|n| [format!("hit\t{n}\t1\t0.7"), format!("hit\t1.5\t0\t{n}")]).collect();
    v.extend(kinds.iter().map(|k| format!("hit\t1\t{k}\t1")));
    v.extend(["clear", "quit", "clear \t", "quit\r", " clear", "", "hit x", "hit\t1\t1", "stop\t\"now\"\\\u{1}é\0'", "hit\t1\t1\t1\t1", "sound\ta.wav", "Clear", "quit\u{a0}", "hit\t1\t1\t1 \t "].map(String::from));
    v.into_iter().map(|line| {
        let want = match metronome::parse(&line) {
            Ok(Some(Cmd::Hit { t, kind, gain })) => format!("hit {} {kind} {}", if t.is_nan() { 0 } else { t.to_bits() }, if gain.is_nan() { 0 } else { gain.to_bits() }),
            Ok(Some(Cmd::Clear)) => "clear".into(),
            Ok(Some(Cmd::Sounds(_))) => unreachable!(),
            Ok(None) => "quit".into(),
            Err(e) => format!("error: {e:#}"),
        };
        json!({"line": line, "want": want})
    }).collect()
}

fn clicks(r: &mut Rng) -> Vec<Value> {
    (0..12).map(|k| {
        let mut c = Clicker::new();
        let sr = [1000.0, 48000.0, 44100.0][k % 3];
        let mut t0 = 10.0 + r.unit();
        let steps: Vec<Value> = (0..24).map(|i| {
            let mut cmds = vec![];
            if i == 1 || r.below(12) == 0 {
                let two: [Vec<f32>; 2] = [0, 1].map(|_| (0..r.below(24)).map(|_| r.unit() as f32 * 2.0 - 1.0).collect());
                cmds.push(json!({"op": "sounds", "plain": bits(&two[0]), "accent": bits(&two[1]), "t": 0, "kind": 0, "gain": 0, "old": 0}));
                let old = c.command(Cmd::Sounds(Box::new(two))).is_some();
                cmds.last_mut().unwrap()["old"] = json!(old as u8);
            }
            for _ in 0..(if k == 5 { 9 } else { r.below(3) }) {
                let (t, kind, gain) = (t0 + (r.unit() * 60.0 - 40.0 * (r.below(4) == 0) as u8 as f64) / sr * [1.0, 40.0][(r.below(5) == 0) as usize], r.below(3) as u8, r.unit() as f32 * 2.8);
                cmds.push(json!({"op": "hit", "plain": [], "accent": [], "t": t.to_bits(), "kind": kind, "gain": gain.to_bits(), "old": 0}));
                c.command(Cmd::Hit { t, kind, gain });
            }
            if r.below(15) == 0 {
                cmds.push(json!({"op": "clear", "plain": [], "accent": [], "t": 0, "kind": 0, "gain": 0, "old": 0}));
                c.command(Cmd::Clear);
            }
            let mut out = vec![9.0f32; [16, 16, 7, 0][r.below(4) as usize]];
            c.process(t0, sr, &mut out);
            let at = t0;
            t0 += out.len() as f64 / sr;
            json!({"cmds": cmds, "t0": at.to_bits(), "out": bits(&out)})
        }).collect();
        json!({"sr": sr, "steps": steps})
    }).collect()
}

fn takes(scratch: &std::path::Path) -> Vec<Value> {
    use recorder::{PLAY, RECORD, RECORD_EXIT, STOP};
    // a number is an MMC command, a list a block of that many frames
    let scripts: Vec<(u32, Vec<&str>, Vec<Value>)> = vec![
        (48000, vec![], vec![json!(PLAY), json!([4]), json!(RECORD), json!(PLAY), json!([16]), json!([0]), json!([3]), json!(STOP), json!([5]), json!(RECORD_EXIT)]),
        (44100, vec!["rig-DI-1.wav", "rig-Rig_Print-3.wav", "rig-Record_Print-2.wav"], vec![json!(RECORD), json!(PLAY), json!([2]), json!(PLAY), json!(RECORD_EXIT), json!([2]), json!(STOP), json!(PLAY), json!([2])]),
        (100, vec!["rig-DI-2.wav"], vec![json!(RECORD), json!(PLAY), json!([401]), json!([8]), json!(STOP), json!(99), json!(PLAY), json!(STOP)]),
    ];
    scripts.into_iter().enumerate().map(|(k, (rate, exist, script))| {
        let dir = scratch.join(format!("takes-{k}"));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        for f in &exist { std::fs::write(dir.join(f), b"").unwrap() }
        let (tx, rx) = channel();
        let s = Arc::new(recorder::Shared::default());
        let mut tap = recorder::spawn(dir.clone(), rate, rx, s.clone()).unwrap();
        let mut n0 = 0;
        let steps: Vec<Value> = script.iter().map(|op| {
            let (cmd, frames) = if let Some(c) = op.as_u64() { tx.send(c as u8).unwrap(); (c, 0) } else {
                let n = op[0].as_u64().unwrap() as usize;
                // frame f, channel c: f + c / 8
                let ch: Vec<Vec<f32>> = (0..5).map(|c| (0..n).map(|f| (n0 + f) as f32 + c as f32 / 8.0).collect()).collect();
                tap.write([&ch[0], &ch[1], &ch[2], &ch[3], &ch[4]]);
                n0 += n;
                (0, n)
            };
            std::thread::sleep(Duration::from_millis(260));
            json!({"cmd": cmd, "frames": frames, "block": op.is_array(), "armed": s.armed.load(Ordering::Acquire), "rolling": s.rolling.load(Ordering::Acquire), "writing": s.writing.load(Ordering::Acquire), "lost": s.lost.load(Ordering::Acquire)})
        }).collect();
        drop(tx);
        std::thread::sleep(Duration::from_millis(120));
        let mut files: Vec<(String, Vec<u8>)> = std::fs::read_dir(&dir).unwrap().map(|e| e.unwrap()).map(|e| (e.file_name().into_string().unwrap(), std::fs::read(e.path()).unwrap())).filter(|f| !exist.contains(&f.0.as_str())).collect();
        files.sort();
        let files: Vec<Value> = files.into_iter().map(|(n, b)| json!({"name": n, "bytes": b})).collect();
        json!({"rate": rate, "exist": exist, "steps": steps, "files": files})
    }).collect()
}

fn wavs(scratch: &std::path::Path) -> Vec<Value> {
    use hound::SampleFormat::{Float, Int};
    [(1u16, 8u16, Int), (2, 16, Int), (1, 24, Int), (2, 32, Int), (3, 32, Float), (1, 32, Float)].iter().map(|&(channels, bits_per_sample, sample_format)| {
        let p = scratch.join("one.wav");
        let mut w = hound::WavWriter::create(&p, hound::WavSpec { channels, sample_rate: 48000, bits_per_sample, sample_format }).unwrap();
        for i in 0..channels as i64 * 5 {
            let top = (1i64 << (bits_per_sample - 1)) - 1;
            if sample_format == Float { w.write_sample(i as f32 / 7.0 - 0.6).unwrap() } else { w.write_sample([0, 1, -1, top, -top - 1, top / 3][i as usize % 6] as i32).unwrap() }
        }
        w.finalize().unwrap();
        let (chans, rate) = read_wav(&p).unwrap();
        json!({"bytes": std::fs::read(&p).unwrap(), "rate": rate, "chans": chans.iter().map(|c| bits(c)).collect::<Vec<_>>()})
    }).collect()
}

fn listeners() -> Vec<Value> {
    let firsts = ["judge 0.5\n", "judge\n", "judge x\n", "judge 0.1\n", "judge .75 9\r\n", "tuner\n", "\n", "", "Judge 1\n", "  judge\t2 \n", "judge inf", "tuner 4\n"];
    let mut out: Vec<Value> = firsts.iter().map(|f| json!({"first": f, "chunks": [], "hang_up": false, "want": ears::golden_client(f, &[], false)})).collect();
    let chunks: [&[&[u8]]; 6] = [&[b"speed 0.5\n", b"spe", b"ed 2\nspeed 1", b".5\n"], &[b"speed\nspeed x\nspeed 1 2\n", b"quit"], &[b"quit now\nspeed 3\n"], &[b"\xff\xfe speed 1\nspeed 0.7\xff\nspeed 0.8 \xff\n"], &[b"SPEED 2\n\n  speed   2  \n"], &[b"speed 4"]];
    for f in ["judge 1\n", "tuner\n"] {
        for c in chunks {
            out.push(json!({"first": f, "chunks": c, "hang_up": true, "want": ears::golden_client(f, c, true)}));
        }
    }
    out
}

fn feeds() -> Vec<Value> {
    let sr = 48000.0;
    // three plucks, made up
    let x: Vec<f32> = (0..60000).map(|i| {
        let (p, f) = ((i / 20000) as f64, (i % 20000) as f64);
        if f < 6000.0 { 0.0 } else { (0.3 * (-(f - 6000.0) / 6000.0).exp() * (2.0 * std::f64::consts::PI * (110.0 * (1.0 + p / 4.0)) * f / sr).sin()) as f32 }
    }).collect();
    let mut out = vec![];
    for (first, blocks, dropped) in [("judge 1\n", vec![512; 117], 0u64), ("judge 1\n", vec![128; 300], 640), ("judge 1\n", [300, 1024, 1500, 7, 1017].repeat(12), 0), ("tuner\n", vec![512; 60], 0), ("tuner\n", vec![2048; 20], 3)] {
        out.push(json!({"judge": first.starts_with('j'), "dropped": dropped, "cycles": ears::golden_feed(first, &x, &blocks, 98_765_432_109_876, dropped)}));
    }
    out
}

pub fn run() -> anyhow::Result<()> {
    let out = std::env::args().nth(1).expect("the file to write");
    if out == "render" {
        return crate::rigd_main(); // rigd itself: render CONFIG INSTANCE DI.wav OUT.wav
    }
    if let Some(what) = std::env::args().nth(2) {
        return if out == "clap" { crate::plugins::clap(&what) } else { crate::plugins::lv2(&what) };
    }
    let scratch = std::env::current_dir()?.join("scratch");
    std::fs::create_dir_all(&scratch)?;
    let mut r = Rng(0x9E37_79B9_7F4A_7C15);
    let rounds: Vec<Value> = (0..60).map(|i| { let x = if i < 8 { (i as f64 + 0.5) / 10000.0 } else { r.unit() * 1e5 }; json!({"x": x.to_bits(), "want": pitch::round_to(x, 4).to_bits()}) }).collect();
    let all = json!({"configs": configs(&mut r), "controls": controls(&mut r), "ramps": ramps(&mut r), "tails": tails(&mut r), "splits": splits(&mut r),
        "sysex": sysex(), "broadcasts": ([broadcasts(&mut r), vec![far_behind()]].concat()), "lines": lines(), "clicks": ([clicks(&mut r), vec![edges()]].concat()), "takes": takes(&scratch), "wavs": wavs(&scratch),
        "listeners": listeners(), "feeds": feeds(), "rounds": rounds});
    let mut text = String::from("{");
    for (i, (k, v)) in all.as_object().unwrap().iter().enumerate() {
        text += &format!("{}\n{}: [\n{}\n]", if i > 0 { "," } else { "" }, q(k), v.as_array().unwrap().iter().map(|c| c.to_string()).collect::<Vec<_>>().join(",\n"));
    }
    std::fs::write(out, text + "\n}\n")?;
    Ok(())
}
