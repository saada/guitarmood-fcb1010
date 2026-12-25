//! The effects section's parameters: one table that the config, the live MIDI and the docs share.
//! A scene is one value per parameter; a preset is a rhythm scene and a lead scene (the rhythm's
//! values with the `lead` object's laid over them), so a switch is always absolute.

use anyhow::{bail, ensure, Context, Result};
use serde_json::{Map, Value};

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Kind {
    /// A linear range.
    Lin,
    /// A range the controller sweeps by ratio (times, frequencies).
    Log,
    /// On from 64 up.
    Switch,
    /// One of these names; the controller's value is its index.
    Choice(&'static [&'static str]),
    /// One of the config's `irs`, in order; the controller's value is its index.
    Ir,
}

#[derive(Debug, Clone, Copy)]
pub struct Param {
    pub name: &'static str,
    pub cc: u8,
    pub kind: Kind,
    pub min: f32,
    pub max: f32,
    pub default: f32,
}

macro_rules! params {
    ($($id:ident $name:literal $cc:literal $kind:expr, $min:literal, $max:literal, $def:literal;)*) => {
        #[allow(non_camel_case_types, clippy::upper_case_acronyms)]
        #[repr(usize)]
        enum Ix { $($id),* }
        $(pub const $id: usize = Ix::$id as usize;)*
        pub const PARAMS: &[Param] = &[$(Param { name: $name, cc: $cc, kind: $kind, min: $min, max: $max, default: $def }),*];
    };
}

pub const DOUBLES: &[&str] = &["side", "wide"];
pub const MODES: &[&str] = &["ce2", "ce1", "jc120", "tri", "dimension", "flanger", "phaser"];
pub const TYPES: &[&str] = &["digital", "tape", "bbd"];
pub const PATTERNS: &[&str] = &["stereo", "pingpong"];
/// Note values and their length in quarter notes. "ms" = the time in ms counts.
pub const DIVS: &[&str] = &["ms", "1/32", "1/16t", "1/16", "1/8t", "1/16.", "1/8", "1/4t", "1/8.", "1/4", "1/2t", "1/4.", "1/2", "1/2.", "1/1"];
const BEATS: [f64; 15] = [0.0, 0.125, 1.0 / 6.0, 0.25, 1.0 / 3.0, 0.375, 0.5, 2.0 / 3.0, 0.75, 1.0, 4.0 / 3.0, 1.5, 2.0, 3.0, 4.0];

/// A low cut at or under this, or a high cut at or over `HC_OFF`, is off (the filter isn't there).
pub const LC_OFF: f32 = 20.0;
pub const HC_OFF: f32 = 20000.0;
/// A level at the bottom of its range is silence.
pub const SILENT_DB: f32 = -60.0;
/// The delay lines' length.
pub const MAX_MS: f64 = 2700.0;

params! {
    BPM         "bpm"                 1 Kind::Lin, 30.0, 300.0, 120.0;
    LEVEL_DB    "level.db"            2 Kind::Lin, -24.0, 12.0, 0.0;
    LEVEL_LC    "level.low_cut_hz"    3 Kind::Log, 20.0, 500.0, 20.0;
    MID_DB      "level.mid_db"        4 Kind::Lin, -12.0, 12.0, 0.0;
    MID_HZ      "level.mid_hz"        5 Kind::Log, 200.0, 5000.0, 900.0;
    MID_Q       "level.mid_q"         7 Kind::Log, 0.3, 4.0, 0.7;
    DBL_ON      "double.on"          10 Kind::Switch, 0.0, 1.0, 0.0;
    DBL_MODE    "double.mode"        11 Kind::Choice(DOUBLES), 0.0, 1.0, 0.0;
    DBL_MS      "double.ms"          12 Kind::Lin, 5.0, 40.0, 17.0;
    DBL_CENTS   "double.cents"       13 Kind::Lin, 0.0, 20.0, 4.0;
    DBL_DB      "double.db"          14 Kind::Lin, -60.0, 6.0, -3.0;
    DBL_LC      "double.low_cut_hz"  15 Kind::Log, 20.0, 1000.0, 120.0;
    DBL_HC      "double.high_cut_hz" 16 Kind::Log, 1000.0, 20000.0, 20000.0;
    MOD_ON      "mod.on"             20 Kind::Switch, 0.0, 1.0, 0.0;
    MOD_MODE    "mod.mode"           21 Kind::Choice(MODES), 0.0, 6.0, 0.0;
    MOD_RATE    "mod.rate_hz"        22 Kind::Log, 0.05, 10.0, 0.8;
    MOD_DEPTH   "mod.depth"          23 Kind::Lin, 0.0, 1.0, 0.5;
    MOD_MIX     "mod.mix"            24 Kind::Lin, 0.0, 1.0, 0.5;
    MOD_FB      "mod.feedback"       25 Kind::Lin, -0.95, 0.95, 0.0;
    MOD_WIDTH   "mod.width"          26 Kind::Lin, 0.0, 1.0, 0.0;
    DLY_ON      "delay.on"           40 Kind::Switch, 0.0, 1.0, 0.0;
    DLY_TYPE    "delay.type"         41 Kind::Choice(TYPES), 0.0, 2.0, 0.0;
    DLY_PATTERN "delay.pattern"      42 Kind::Choice(PATTERNS), 0.0, 1.0, 0.0;
    DLY_MS_L    "delay.ms_l"         43 Kind::Log, 20.0, 2700.0, 400.0;
    DLY_MS_R    "delay.ms_r"         44 Kind::Log, 20.0, 2700.0, 400.0;
    DLY_DIV_L   "delay.div_l"        45 Kind::Choice(DIVS), 0.0, 14.0, 0.0;
    DLY_DIV_R   "delay.div_r"        46 Kind::Choice(DIVS), 0.0, 14.0, 0.0;
    DLY_FB      "delay.feedback"     47 Kind::Lin, 0.0, 0.95, 0.35;
    DLY_DB      "delay.db"           48 Kind::Lin, -60.0, 6.0, -12.0;
    DLY_LC      "delay.low_cut_hz"   49 Kind::Log, 20.0, 1000.0, 20.0;
    DLY_HC      "delay.high_cut_hz"  50 Kind::Log, 500.0, 20000.0, 20000.0;
    DLY_DUCK    "delay.duck_db"      51 Kind::Lin, 0.0, 24.0, 0.0;
    DLY_DUCK_AT "delay.duck_at_db"   52 Kind::Lin, -70.0, 0.0, -30.0;
    DLY_DUCK_MS "delay.duck_ms"      53 Kind::Log, 20.0, 2000.0, 300.0;
    DLY_MOD_MS  "delay.mod_ms"       54 Kind::Lin, 0.0, 10.0, 0.0;
    DLY_MOD_HZ  "delay.mod_hz"       55 Kind::Log, 0.05, 10.0, 0.7;
    DLY_DRIVE   "delay.drive"        56 Kind::Lin, 0.0, 1.0, 0.0;
    DLY_BAL     "delay.balance"      57 Kind::Lin, -1.0, 1.0, 0.0;
    REV_ON      "reverb.on"          70 Kind::Switch, 0.0, 1.0, 0.0;
    REV_IR      "reverb.ir"          71 Kind::Ir, 0.0, 127.0, 0.0;
    REV_DB      "reverb.db"          72 Kind::Lin, -60.0, 6.0, -15.0;
    REV_PRE     "reverb.predelay_ms" 73 Kind::Lin, 0.0, 250.0, 0.0;
    REV_LC      "reverb.low_cut_hz"  74 Kind::Log, 20.0, 1000.0, 180.0;
    REV_HC      "reverb.high_cut_hz" 75 Kind::Log, 1000.0, 20000.0, 20000.0;
    REV_DLY     "reverb.from_delay"  76 Kind::Lin, 0.0, 1.0, 0.3;
}

pub const N: usize = PARAMS.len();
pub type Scene = [f32; N];

/// CCs on the section's channel that aren't parameters.
pub const CC_LEAD: u8 = 110;
pub const CC_STORE: u8 = 118;
pub const CC_FINE: u8 = 119;

pub fn defaults() -> Scene {
    std::array::from_fn(|i| PARAMS[i].default)
}

pub fn find(name: &str) -> Option<usize> {
    PARAMS.iter().position(|p| p.name == name)
}

/// The parameter each CC moves (-1 = none).
pub fn cc_table() -> [i8; 128] {
    let mut t = [-1; 128];
    for (i, p) in PARAMS.iter().enumerate() {
        t[p.cc as usize] = i as i8;
    }
    t
}

impl Param {
    /// What a controller sets: `raw` out of `scale` (127, or 16383 with the fine half).
    pub fn from_midi(&self, raw: u16, scale: u16, irs: usize) -> f32 {
        let coarse = if scale > 127 { raw >> 7 } else { raw };
        let x = raw as f32 / scale as f32;
        match self.kind {
            Kind::Lin => self.min + x * (self.max - self.min),
            Kind::Log => self.min * (self.max / self.min).powf(x),
            Kind::Switch => (coarse >= 64) as u8 as f32,
            Kind::Choice(names) => (coarse as usize).min(names.len() - 1) as f32,
            Kind::Ir => (coarse as usize).min(irs.saturating_sub(1)) as f32,
        }
    }

    /// The controller value (0..=16383, or the index << 7) that sets `v`.
    pub fn to_midi(&self, v: f32) -> u16 {
        let x = match self.kind {
            Kind::Lin => (v - self.min) / (self.max - self.min),
            Kind::Log => (v / self.min).ln() / (self.max / self.min).ln(),
            Kind::Switch => return if v > 0.5 { 127 << 7 } else { 0 },
            Kind::Choice(_) | Kind::Ir => return (v as u16).min(127) << 7,
        };
        (x.clamp(0.0, 1.0) * 16383.0).round() as u16
    }
}

pub fn gain(db: f32) -> f32 {
    if db <= SILENT_DB { 0.0 } else { 10f32.powf(db / 20.0) }
}

/// A delay side's time in ms: its note value at the scene's tempo, else its ms.
pub fn delay_ms(s: &Scene, side: usize) -> f64 {
    let div = s[[DLY_DIV_L, DLY_DIV_R][side]] as usize;
    if div == 0 { s[[DLY_MS_L, DLY_MS_R][side]] as f64 } else { BEATS[div] * 60000.0 / s[BPM] as f64 }
}

// ---------------------------------------------------------------- config

/// Each type's and mode's own starting point, where a preset doesn't say otherwise.
fn character(s: &mut Scene, id: usize) {
    let set: &[(usize, f32)] = match (id, s[id] as usize) {
        (DLY_TYPE, 1) => &[(DLY_LC, 120.0), (DLY_HC, 4500.0), (DLY_MOD_MS, 0.5), (DLY_MOD_HZ, 0.6), (DLY_DRIVE, 0.35)],
        (DLY_TYPE, 2) => &[(DLY_LC, 60.0), (DLY_HC, 2800.0), (DLY_DRIVE, 0.2)],
        (DLY_TYPE, _) => &[(DLY_LC, LC_OFF), (DLY_HC, HC_OFF), (DLY_MOD_MS, 0.0), (DLY_DRIVE, 0.0)],
        (_, 1) => &[(MOD_RATE, 0.5), (MOD_DEPTH, 0.5), (MOD_MIX, 0.5)],
        (_, 2) => &[(MOD_RATE, 0.7), (MOD_DEPTH, 0.5), (MOD_MIX, 1.0)],
        (_, 3) => &[(MOD_RATE, 0.45), (MOD_DEPTH, 0.5), (MOD_MIX, 0.5)],
        (_, 4) => &[(MOD_RATE, 0.3), (MOD_DEPTH, 0.5), (MOD_MIX, 0.4)],
        (_, 5) => &[(MOD_RATE, 0.25), (MOD_DEPTH, 0.6), (MOD_MIX, 0.5), (MOD_FB, 0.5)],
        (_, 6) => &[(MOD_RATE, 0.5), (MOD_DEPTH, 0.8), (MOD_MIX, 0.5)],
        _ => &[(MOD_RATE, 0.8), (MOD_DEPTH, 0.5), (MOD_MIX, 0.5)],
    };
    for (i, v) in set {
        s[*i] = *v;
    }
}

/// Lay one config object over a scene. Blocks named here are on unless they say `"on": false`.
/// `inherit`: a lead scene keeps the rhythm's character when it doesn't change the type or mode.
fn overlay(s: &mut Scene, obj: &Map<String, Value>, irs: &[String], inherit: bool) -> Result<()> {
    const SKIP: &[&str] = &["pc", "name", "note", "lead"];
    let number = |id: usize, v: &Value| -> Result<f32> {
        let p = &PARAMS[id];
        let x = match (p.kind, v) {
            (Kind::Switch, Value::Bool(b)) => *b as u8 as f32,
            (Kind::Choice(names), Value::String(t)) => {
                names.iter().position(|n| n == t).with_context(|| format!("{}: {t:?} isn't one of {}", p.name, names.join(", ")))? as f32
            }
            (Kind::Ir, Value::String(t)) => irs.iter().position(|n| n == t)
                .with_context(|| format!("{}: {t:?} isn't in fx.irs ({})", p.name, irs.join(", ")))? as f32,
            (Kind::Lin | Kind::Log, Value::Number(n)) => n.as_f64().unwrap_or(f64::NAN) as f32,
            _ => bail!("{}: {v} isn't a value it takes", p.name),
        };
        ensure!(x >= p.min && x <= p.max, "{}: {x} is outside {}..{}", p.name, p.min, p.max);
        Ok(x)
    };
    for (key, v) in obj {
        if SKIP.contains(&key.as_str()) {
            continue;
        }
        if key == "bpm" {
            s[BPM] = number(BPM, v)?;
            continue;
        }
        let block = v.as_object().with_context(|| format!("{key}: expected an object"))?;
        ensure!(["level", "double", "mod", "delay", "reverb"].contains(&key.as_str()), "{key}: no such block (level, double, mod, delay, reverb)");
        if let Some(on) = find(&format!("{key}.on")) {
            s[on] = 1.0;
        }
        for (tag, id) in [("mode", MOD_MODE), ("type", DLY_TYPE)] {
            if PARAMS[id].name != format!("{key}.{tag}") {
                continue;
            }
            match block.get(tag) {
                Some(v) => {
                    let new = number(id, v)?;
                    if !inherit || new != s[id] {
                        s[id] = new;
                        character(s, id);
                    }
                }
                None if !inherit => character(s, id),
                None => {}
            }
        }
        for (k, v) in block {
            // "time": 380 (ms), "1/8." (at the tempo), or a pair for the two sides
            if key == "delay" && k == "time" {
                let sides = match v {
                    Value::Array(a) => {
                        ensure!(a.len() == 2, "delay.time: a pair is [left, right]");
                        [&a[0], &a[1]]
                    }
                    v => [v, v],
                };
                for (side, v) in sides.into_iter().enumerate() {
                    let (div, ms) = ([DLY_DIV_L, DLY_DIV_R][side], [DLY_MS_L, DLY_MS_R][side]);
                    if v.is_string() {
                        s[div] = number(div, v)?;
                    } else {
                        s[div] = 0.0;
                        s[ms] = number(ms, v)?;
                    }
                }
                continue;
            }
            let name = format!("{key}.{k}");
            let id = find(&name).with_context(|| format!("{name}: no such parameter"))?;
            s[id] = number(id, v)?;
        }
    }
    ensure!(s[REV_ON] < 0.5 || !irs.is_empty(), "reverb: the config has no fx.irs");
    for side in 0..2 {
        let ms = delay_ms(s, side);
        ensure!(s[DLY_ON] < 0.5 || (1.0..=MAX_MS).contains(&ms), "delay.time: {ms:.0} ms is outside 1..{MAX_MS}");
    }
    Ok(())
}

/// A preset's two scenes: [rhythm, lead].
pub fn scenes(obj: &Map<String, Value>, irs: &[String]) -> Result<[Scene; 2]> {
    let mut rhythm = defaults();
    overlay(&mut rhythm, obj, irs, false)?;
    let mut lead = rhythm;
    if let Some(l) = obj.get("lead") {
        let l = l.as_object().context("lead: expected an object")?;
        // A block only the lead has starts from its type's own character, as in the rhythm.
        for (key, id) in [("mod", MOD_MODE), ("delay", DLY_TYPE)] {
            if l.contains_key(key) && !obj.contains_key(key) {
                character(&mut lead, id);
            }
        }
        overlay(&mut lead, l, irs, true).context("lead")?;
    }
    Ok([rhythm, lead])
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn parse(v: Value) -> Result<[Scene; 2]> {
        scenes(v.as_object().unwrap(), &["hall".into(), "plate".into()])
    }

    #[test]
    fn a_preset_and_its_lead_are_absolute_scenes() {
        let [r, l] = parse(json!({
            "pc": 34, "bpm": 100, "delay": {"type": "tape", "time": ["1/8.", 500], "db": -14, "on": false},
            "reverb": {"ir": "plate", "db": -16}, "lead": {"level": {"db": 3}, "delay": {"db": -8}}
        })).unwrap();
        assert_eq!((r[DLY_ON], l[DLY_ON]), (0.0, 1.0));
        assert_eq!((delay_ms(&r, 0), delay_ms(&r, 1)), (450.0, 500.0));
        assert_eq!((r[DLY_HC], l[DLY_HC], l[DLY_DB], l[LEVEL_DB], r[LEVEL_DB]), (4500.0, 4500.0, -8.0, 3.0, 0.0));
        assert_eq!((r[REV_IR], l[REV_IR], l[REV_ON]), (1.0, 1.0, 1.0));
        // a delay only the lead has still gets its type's character
        let [_, l] = parse(json!({"lead": {"delay": {"type": "bbd", "time": 250}}})).unwrap();
        assert_eq!(l[DLY_HC], 2800.0);
    }

    #[test]
    fn a_config_mistake_is_an_error_that_names_it() {
        for (v, want) in [
            (json!({"delay": {"tyme": 3}}), "delay.tyme"),
            (json!({"delay": {"feedback": 1.2}}), "delay.feedback"),
            (json!({"mod": {"mode": "univibe"}}), "univibe"),
            (json!({"reverb": {"ir": "cave"}}), "cave"),
            (json!({"bpm": 40, "delay": {"time": "1/1"}}), "6000 ms"),
            (json!({"chorus": {}}), "chorus"),
        ] {
            let e = format!("{:#}", parse(v).unwrap_err());
            assert!(e.contains(want), "{e}");
        }
    }

    #[test]
    fn every_cc_is_its_own_and_values_survive_the_wire() {
        let mut seen = std::collections::BTreeSet::new();
        for p in PARAMS {
            assert!(seen.insert(p.cc), "CC {} twice", p.cc);
            assert!(![0, 6, 32, 38, CC_LEAD, CC_STORE, CC_FINE].contains(&p.cc) && !(96..102).contains(&p.cc) && p.cc < 120, "{}", p.name);
            for x in [p.min, p.default, p.max] {
                if p.kind == Kind::Ir {
                    continue;
                }
                let back = p.from_midi(p.to_midi(x), 16383, 1);
                let tol = match p.kind {
                    Kind::Lin => (p.max - p.min) * 1e-4,
                    Kind::Log => x * 1e-3,
                    _ => 0.0,
                };
                assert!((back - x).abs() <= tol, "{} {x} -> {back}", p.name);
            }
        }
    }
}
