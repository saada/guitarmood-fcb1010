# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "scipy", "soundfile"]
# ///
"""D122's bench: every pitch shifter on the same material, offline, 512-frame blocks at 48 kHz.

  D122=SCRATCH uv run experiments/d122/bench.py [ENGINE...]     -> SCRATCH/results.csv (or part-ENGINE.csv), printed too

SCRATCH/bench/cand (cand.cpp: the open-source engines), SCRATCH/target/release/rigd (`rigd shift`: shift.rs alone)
and the installed LV2s through experiments/lv2host.py. The DI WAVs in ~/Music/fcb-rig are only read.
Refuses to run while the rig is live.

attacks: when the pick noise (over 2.5 kHz) passes half its peak, out minus in, per pluck. Missed: under
a third of the pick noise came within 50 ms. Doubled: a second peak at least half as high, over 5 ms after the first,
where the input has none. off: energy away from the shifted partials (+-5 Hz) over the whole, 2 s of a
held chord. tone: rms error by third octave (80 Hz-8 kHz) against the DI resampled by the same ratio.
wobble: spread of the held low B's level (20 ms, detrended) and pitch (cents, YIN)."""
import csv
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfiltfilt

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import lv2host  # noqa: E402

S = Path(os.environ["D122"])
DI = Path.home() / "Music/fcb-rig"
R, B = 48000, 512
SPLICE = (str(Path.home() / ".lv2/mod-spliceshifter.lv2/mod-spliceshifter.so"), "http://moddevices.com/plugins/mod-devel/SpliceShifter")
GX = ("/usr/lib/lv2/gx_detune.lv2/gx_detune.so", "http://guitarix.sourceforge.net/plugins/gx_detune_#_detune_")
FAT1 = ("/usr/lib/lv2/fat1.lv2/fat1.so", "http://gareus.org/oss/lv2/fat1")


def live():
    out = subprocess.run(["pgrep", "-ax", "rigd|qtractor"], capture_output=True, text=True).stdout.splitlines()
    return [l for l in out if " render " not in l and "defunct" not in l and " shift " not in l and " metronome " not in l]


# ---------------------------------------------------------------- engines: (x, st) -> (y, cpu us median, p99)
def lv2(plugin, x):
    for _ in range(100):
        plugin.run_block([np.zeros(B, np.float32)])
    plugin.block_us.clear()
    y = plugin.process(x, B)
    us = np.array(plugin.block_us)
    plugin.close()
    return y, np.median(us), np.percentile(us, 99)


def splice(buffer):
    def go(x, st):
        return lv2(lv2host.Plugin(*SPLICE, audio_in=[0], audio_out=[1], control_out=[7],
                                  controls={2: st, 3: 0, 4: buffer, 5: 20000.0, 6: 100.0, 8: 1}), x)
    return go


def gx(x, st):
    p = lv2host.Plugin(*GX, audio_in=[1], audio_out=[0], control_out=[12],
                       controls={2: st, 3: 0, 4: 0, 5: 0, 6: 100.0, 7: 0.0, 8: 1, 9: 1, 10: 1, 11: 1, 13: 1})
    for k in range(12):
        if k == 4:
            p.set(5, 2)  # realtime mode only takes when it changes while running (D39)
        p.run_block([np.zeros(B, np.float32)])
    return lv2(p, x)


def fat1(x, st):
    if st < -2:
        return None
    ctl = {3: 0, 4: 0, 5: 440.0, 6: 0.5, 7: 0.1, 8: 0.0, 9: st, 10: 2.0, 11: 0} | {i: 1 for i in range(12, 24)}
    return lv2(lv2host.Plugin(*FAT1, audio_in=[1], audio_out=[2], atom_in=[0], controls=ctl, control_out=list(range(24, 29))), x)


def program(*cmd, leads=(None,)):
    def go(x, st):
        for lead in leads:  # the smallest buffer that never runs dry
            args = [str(S / cmd[0]), *cmd[1:], str(st)] + ([str(lead)] if lead is not None else [])
            p = subprocess.run(["nice", "-n19", *args], input=x.astype(np.float32).tobytes(), capture_output=True)
            if p.returncode == 0:
                us = p.stderr.split()
                return np.frombuffer(p.stdout, np.float32), float(us[0]), float(us[1])
        raise RuntimeError(p.stderr)
    return go


def cand(name, fifo=False):
    return program("bench/cand", name, leads=(0, 512, 1024, 1536, 2048, 3072, 4096, 5120, 6144, 8192) if fifo else (None,))


def rigd(x, st, block=B):
    a, b = S / f"in-{os.getpid()}.wav", S / f"out-{os.getpid()}.wav"
    sf.write(a, x, R, subtype="FLOAT")
    p = subprocess.run(["nice", "-n19", str(S / "target/release/rigd"), "shift", str(a), str(b), str(st), str(block)], capture_output=True, text=True, check=True)
    y = sf.read(b, dtype="float32")[0]
    a.unlink(), b.unlink()
    return y, *map(float, p.stdout.split()[:2])


ENGINES = {
    "none": lambda x, st: (x, 0.0, 0.0),
    "today: TONE3000 splice 30 ms": splice(1),
    "TONE3000 splice 20 ms": splice(0),
    "gx_detune realtime": gx,
    "x42 fat1": fat1,
    "Rubber Band Live": cand("rblive"),
    "Rubber Band R3": cand("rb3", True),
    "Rubber Band R2 short": cand("rb2", True),
    "Signalsmith 120 ms": cand("stretch120"),
    "Signalsmith 60 ms": cand("stretch60"),
    "Signalsmith 30 ms": cand("stretch30"),
    "SoundTouch 40/15/8": cand("soundtouch", True),
    "SoundTouch 20/10/5": cand("soundtouch-short", True),
    "Faust transpose 21 ms": cand("faust"),
    "ERB filter bank": cand("erb"),
    "ERB filter bank, 2x wide": cand("erb2"),
    "rigd shift.rs": rigd,
    "rigd shift.rs, 256-frame cycle": lambda x, st: rigd(x, st, 256),
}

# ---------------------------------------------------------------- material
rng = np.random.default_rng(122)
STRINGS = [61.74, 82.41, 110.0, 146.83, 196.0, 246.94, 329.63]


def pluck(f, seconds, decay=1.2, inharm=6e-5, pick=0.35, seed=0):
    """A string's stiff partials and 2 ms of pick noise."""
    g = np.random.default_rng(seed)
    t = np.arange(int(R * seconds)) / R
    x = np.zeros_like(t)
    for k in range(1, 40):
        fk = f * k * np.sqrt(1 + inharm * k * k)
        if fk > 9000:
            break
        x += abs(np.sin(np.pi * k * 0.13)) / k * np.exp(-t * (decay + 0.35 * k)) * np.sin(2 * np.pi * fk * t + g.uniform(0, 6))
    x /= abs(x).max()
    x[:96] += pick * g.normal(size=96) * np.linspace(1, 0.3, 96)
    return x


def line(notes, gap=None):
    """[(start s, f, level, decay)]: each note damps the one before in 3 ms, or rings `gap` s then stops."""
    end = notes[-1][0] + 1.0
    x = np.zeros(int(end * R))
    at = []
    for i, (t, f, lev, dec) in enumerate(notes):
        a = int(t * R)
        n = (int(notes[i + 1][0] * R) if i + 1 < len(notes) else len(x)) - a
        y = pluck(f, n / R + 0.01, dec, seed=i)[:n + 144]
        if gap:
            y = y[:int(gap * R)] * np.linspace(1, 0, int(gap * R))
        else:
            y[-144:] *= np.linspace(1, 0, 144)
        m = min(len(y), len(x) - a)
        x[a:a + m] += lev * y[:m]
        at.append(a)
    return x, at


def material():
    m = {}
    m["plucks"] = line([(0.5 + 0.35 * i, STRINGS[1 + i % 5], 0.3, 4.0) for i in range(30)], gap=0.3)
    m["re-picked"] = line([(0.5 + rng.uniform(0.18, 0.4) * 0 + 0.29 * i + rng.uniform(0, 0.05), STRINGS[rng.integers(7)] * 2 ** (rng.integers(0, 8) / 12), 0.3, 1.5) for i in range(60)])
    m["soft and loud"] = line([(0.5 + 0.24 * i, STRINGS[rng.integers(7)] * 2 ** (rng.integers(0, 5) / 12), 0.3 * 10 ** (rng.uniform(-14, 0) / 20), 1.5) for i in range(60)])
    m["palm mutes"] = line([(0.5 + 0.115 * i, [61.74, 82.41, 65.41][(i // 8) % 3], 0.3 * 10 ** (rng.uniform(-4, 0) / 20), 14.0) for i in range(64)])
    m["fast run"] = line([(0.5 + 0.075 * i, 110 * 2 ** ((i * 5 % 24) / 12), 0.3 * 10 ** (rng.uniform(-3, 0) / 20), 2.0) for i in range(80)])
    return m


def played():
    """The owner's own playing (read only): {name: (DI, where its picks peak less 1 ms)}. A pick: pick noise over
    -56 dBFS, the most within 25 ms, 8 dB over the 2-22 ms before it."""
    P = DI / "shorts/passes"
    cuts = {"di-ref": (DI / "di-ref.wav", 0, 60), "di-palm-b": (DI / "di-palm-b.wav", 0, 60),
            "As I Am solo": (P / "as-i-am-solo/20261219-125316.wav", 3.7, 40),
            "ITNOG unison": (P / "in-the-name-of-god-unison-part-1/20261219-115302.wav", 5.8, 45)}
    out = {}
    for k, (p, a, b) in cuts.items():
        x = sf.read(p, always_2d=True)[0][int(a * R):int(b * R), 0]
        e = pick(x)
        c = e[:len(e) // 24 * 24].reshape(-1, 24).max(1)
        out[k] = x, [i * 24 - 48 for i in range(60, len(c) - 210) if c[i] > 10 ** (-56 / 20) and c[i] >= c[i - 50:i + 50].max() and c[i] > 2.5 * c[i - 44:i - 4].max()]
    return out


CHORDS = {"E5": [82.41, 123.47, 164.81], "B5 low": [61.74, 92.5, 123.47], "E major": [82.41, 123.47, 164.81, 207.65, 246.94, 329.63],
          "E9 clean": [82.41, 146.83, 207.65, 246.94, 369.99]}


def chord(fs):
    x = sum(pluck(f, 4.0, 0.8, pick=0.1, seed=i) for i, f in enumerate(fs))
    return np.r_[np.zeros(R // 2), 0.3 * x / abs(x).max()]


# ---------------------------------------------------------------- measures
HP = butter(4, 2500, "high", fs=R, output="sos")


def pick(x):
    y = sosfiltfilt(HP, x) ** 2
    return np.sqrt(np.convolve(y, np.ones(24) / 24, "same"))


def crossing(e, a, b, top=np.inf):
    """When e[a:b] first passes half its peak (or half of `top`, when that's lower), and the peak."""
    seg = e[a:b]
    half = min(seg.max(), top) / 2
    j = int(np.argmax(seg >= half))
    frac = (seg[j] - half) / (seg[j] - seg[j - 1]) if j and seg[j] > seg[j - 1] else 0
    return a + j - frac, seg.max()


HP2 = butter(4, 2000, "high", fs=R, output="sos")


def copies(y, tmpl, a, b):
    """How many times the attack `tmpl` sounds in y[a:b]: matched at 0.6 or better, at 0.4 of its size or more, 4 ms apart."""
    seg = y[a:b]
    if len(seg) <= len(tmpl):
        return 1
    c = np.correlate(seg, tmpl, "valid")
    e = np.convolve(seg ** 2, np.ones(len(tmpl)), "valid")
    ok = (c / np.sqrt(e * (tmpl ** 2).sum() + 1e-18) > 0.6) & (c / (tmpl ** 2).sum() > 0.4)
    k = np.nonzero(ok)[0]
    return 1 + int((np.diff(k) > 0.004 * R).sum()) if len(k) else 0


def attacks(x, y, at, ratio):
    ey = pick(y)
    y2 = sosfiltfilt(HP2, y)
    d, missed, doubled = [], 0, 0
    for i, a in enumerate(at):
        nxt = at[i + 1] if i + 1 < len(at) else a + R // 4
        w = min(a + int(0.05 * R), nxt - int(0.003 * R))
        # an ideal shifter: the attack on time, everything after it slowed by the ratio
        raw = resampled(x[a - 960:a + 4800], ratio)
        a0 = int(960 / ratio)
        cx, px = crossing(pick(raw), a0 - 96, a0 + 480)
        cx += a - 960 / ratio
        cy, py = crossing(ey, a - 96, min(w, len(ey)), px)
        if py < px / 3:
            missed += 1
            continue
        d.append((cy - cx) / R * 1e3)
        # the attack's own waveform, and how often the ideal shift would repeat it
        ideal = sosfiltfilt(HP2, raw)
        tmpl = ideal[a0 - 24:a0 + 144]
        z = min(w, a + int(0.035 * R), len(y2))  # past 35 ms it can be the next attack
        doubled += copies(y2, tmpl, a - 96, z) > max(1, copies(ideal, tmpl, a0 - 96, a0 + int((z - a) / ratio)))  # the next pick may be due on time
    return np.array(d), missed, doubled


def stat(d, f, digits=2):
    return round(float(f(d)), digits) if len(d) else None


def bodies(x, y, at):
    """A note out of silence: when its whole sound (1 ms RMS) passes half its peak, out minus in, up to 300 ms."""
    rms = lambda v: np.sqrt(np.convolve(v ** 2, np.ones(48) / 48, "same"))
    ex, ey = rms(x), rms(y)
    return np.array([(crossing(ey, a - 96, a + int(0.33 * R))[0] - crossing(ex, a - 96, a + int(0.33 * R))[0]) / R * 1e3 for a in at])


def off_db(y, fs, ratio):
    seg = y[int(1.2 * R):int(3.2 * R)]
    N = 1 << 18
    P = np.abs(np.fft.rfft(seg * np.blackman(len(seg)), N)) ** 2
    f = np.fft.rfftfreq(N, 1 / R)
    near = np.zeros(len(f), bool)
    for f0 in fs:
        for k in range(1, 40):
            c = ratio * f0 * k * np.sqrt(1 + 6e-5 * k * k)
            near |= np.abs(f - c) < 5
    s = (f > 30) & (f < 6000)
    return 10 * np.log10(P[s & ~near].sum() / P[s].sum())


def thirds(x):
    n = 16384
    w = np.hanning(n)
    P = np.mean([np.abs(np.fft.rfft(x[i:i + n] * w)) ** 2 for i in range(0, len(x) - n, n // 2)], 0)
    f = np.fft.rfftfreq(n, 1 / R)
    c = 80 * 2 ** (np.arange(21) / 3)
    return np.array([10 * np.log10(P[(f >= a / 2 ** (1 / 6)) & (f < a * 2 ** (1 / 6))].sum() + 1e-20) for a in c])


def resampled(x, ratio):
    q = int(round(1000 * ratio))
    return resample_poly(x, 1000, q)


def tone_err(x, y, ratio):
    # per-second densities: the resampled DI is longer, its spectrum per frame is the same
    d = thirds(y) - thirds(resampled(x, ratio))
    return float(np.sqrt(np.mean((d - d.mean()) ** 2))), float(d.mean())


def wobble(y, f):
    seg = y[int(0.9 * R):int(3.4 * R)].astype(float)
    e = np.sqrt(np.convolve(seg ** 2, np.ones(2400) / 2400, "valid"))[::240]
    db = 20 * np.log10(e + 1e-9)
    t = np.arange(len(db))
    am = float(np.std(db - np.polyval(np.polyfit(t, db, 3), t)))
    # pitch: the phase of the second harmonic, heterodyned (cents, 50 ms)
    n = np.arange(len(seg))
    z = seg * np.exp(-2j * np.pi * 2 * f * n / R)
    h = np.hanning(4800)
    z = np.convolve(z, h / h.sum(), "valid")[::240]
    df = np.diff(np.unwrap(np.angle(z))) / (2 * np.pi) * R / 240
    c = 1200 * np.log2(np.maximum(1 + df / (2 * f), 1e-3))
    return am, float(np.std(c))


def main(names):
    if live():
        sys.exit("the rig is live: waiting is the owner's rule")
    engines = {k: v for k, v in ENGINES.items() if not names or k in names}
    mat, rows = material(), []
    real = played()
    for name, run in engines.items():
        for st in (-4, -1, -2, -5):
            if name == "none" and st != -4:
                continue
            ratio = 1.0 if name == "none" else 2 ** (st / 12)
            if run(np.zeros(B, np.float32), st) is None:
                continue
            row = {"engine": name, "st": 0 if name == "none" else st}
            every, miss, dbl, cpu = [], 0, 0, []
            for m, (x, at) in mat.items():
                y, us, p99 = run(x.astype(np.float32), st)
                d, a, b = attacks(x, y, at, ratio)
                if m == "plucks":
                    body = bodies(x, y, at)
                    row["body med"], row["body max"] = stat(body, np.median, 1), stat(body, np.max, 1)
                    late = np.median(body) > 45
                if late:  # past the 50 ms the picks are looked for in: only the body's delay means anything
                    d, a, b = d[:0], 0, 0
                every += list(d)
                miss, dbl = miss + a, dbl + b
                cpu.append((us, p99))
                row[f"{m} med"], row[f"{m} max"] = stat(d, np.median), stat(d, np.max, 1)

            every = np.array(every)
            row |= {"median": stat(every, np.median), "p90": stat(every, lambda v: np.percentile(v, 90)),
                    "worst": stat(every, np.max, 1), "over 8 ms": int((every > 8).sum()), "missed": miss, "doubled": dbl, "of": sum(len(a) for _, a in mat.values())}
            rd, rmiss, rdbl = [], 0, 0
            for k, (x, at) in real.items():
                y = run(x.astype(np.float32), st)[0]
                d, a, b = attacks(x, y, at, ratio)
                if late:
                    d, a, b = d[:0], 0, 0
                rd += list(d)
                rmiss, rdbl = rmiss + a, rdbl + b
                e, lev = tone_err(x, y, ratio)
                row[f"tone {k}"], row[f"level {k}"] = round(e, 2), round(lev, 2)
            rd = np.array(rd)
            row |= {"played median": stat(rd, np.median), "played p90": stat(rd, lambda v: np.percentile(v, 90)), "played worst": stat(rd, np.max, 1),
                    "played over 8 ms": int((rd > 8).sum()), "played missed": rmiss, "played doubled": rdbl, "played of": sum(len(a) for _, a in real.values())}
            for c, fs in CHORDS.items():
                x = chord(fs)
                y = run(x.astype(np.float32), st)[0]
                row[f"off {c}"] = round(float(off_db(y, fs, ratio)), 1)
            x = chord([61.74])
            y = run(x.astype(np.float32), st)[0]
            row["off B1"] = round(float(off_db(y, [61.74], ratio)), 1)
            am, ct = wobble(y, 61.74 * ratio)
            row["B1 level sd dB"], row["B1 cents sd"] = round(am, 2), round(ct, 2)
            row["cpu us"], row["cpu p99"] = round(float(np.median([c[0] for c in cpu])), 1), round(float(max(c[1] for c in cpu)), 1)
            rows.append(row)
            print({k: v for k, v in row.items() if " med" not in k and " max" not in k}, flush=True)
    part = "-".join(names).replace(" ", "_").replace("/", "-")
    out = S / (f"part-{part}.csv" if names else "results.csv")
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1:])
