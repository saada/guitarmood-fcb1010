# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D59's synthetic performances: DI passes with a known latency, timing jitter and errors, for
scoring with coach.py. Nothing here plays aloud; everything is rendered to files.

Two kinds of "record":
  synth  a made-up guitar line (16th runs at 130 bpm, palm-muted chugs, power chords, held notes,
         rests) rendered twice: as the "stem" (bright plucks through a tanh distortion and a cab
         low-pass, with a saw "keyboard" doubling the unison bars, like Demucs leaves them) and as
         the truth note list. Both sides' truth is known.
  real   a real Demucs guitar stem; its notes are coach.py's own transcription of it (onsets +
         harmonic-sum pitch), so the truth is "the notes coach hears in the record". This checks
         the DI side, the latency search and the matching against a real record's envelope, not
         the stem transcription itself.
A pass re-synthesises the notes as a clean pluck DI (additive harmonics + a pick-noise burst, or
grains of the owner's own palm-muted DI, resampled to pitch), at
  di_t = (song_t + jitter - cue - latency) / speed      (coach: song_t = cue + di_t*speed + latency)
with each note held for its song length / speed (cut at the next note), then 10 % of notes
dropped, 5 % shifted by 1-2 semitones, and a few extra notes in the gaps.
"""

import sys
from pathlib import Path

import numpy as np
import soundfile as sf

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
import coach  # noqa: E402

OUT_SR = 48000
TEMPO = 130.0


def hz(midi):
    return 440.0 * 2 ** ((np.asarray(midi, float) - 69) / 12)


# ---------------------------------------------------------------- the made-up record
def synth_song(seed=0, bars=16):
    """-> notes [(song_t, [midi...], dur, unison)], song length. 4/4 at TEMPO, starting at 4.0 s."""
    rng = np.random.default_rng(seed)
    beat = 60 / TEMPO
    scale = np.array([0, 1, 3, 5, 7, 8, 10])  # C phrygian
    notes, t = [], 4.0
    pats = ["run", "chug", "chords", "held", "run", "rest+run", "chug", "run"]
    for b in range(bars):
        pat = pats[b % len(pats)]
        unison = pat == "run" and b % 3 == 0
        if pat in ("run", "rest+run"):
            deg = rng.integers(7, 15)
            for k in range(16):
                if pat == "rest+run" and k < 6:
                    continue
                deg = int(np.clip(deg + rng.choice([-2, -1, 1, 1, 2]), 0, 20))
                m = 48 + 12 * (deg // 7) + scale[deg % 7]
                notes.append((t + k * beat / 4, [int(m)], beat / 4, unison))
        elif pat == "chug":
            for k in range(8):
                if k in (3, 7):
                    notes.append((t + k * beat / 2, [36, 43, 48], beat / 2, False))
                else:
                    notes.append((t + k * beat / 2, [36], beat / 4, False))
        elif pat == "chords":
            for k, root in enumerate((36, 39, 41, 38)):
                notes.append((t + k * beat, [root, root + 7, root + 12], beat * 0.9, False))
        elif pat == "held":
            for k, m in enumerate((60, 63, 62, 58)):
                notes.append((t + k * beat, [m], beat * 0.95, False))
        t += 4 * beat
    return notes, t + 2.0


def pluck(f0, dur, sr, rng, bright=1.0, decay=3.0):
    n = max(1, int(dur * sr))
    t = np.arange(n) / sr
    y = np.zeros(n)
    for h in range(1, 25):
        f = f0 * h * (1 + 0.0004 * h * h)
        if f > sr / 2.2:
            break
        a = h ** -(1.6 - 0.5 * bright) * rng.uniform(0.7, 1.0)
        y += a * np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi)) * np.exp(-t * decay * (1 + 0.15 * h))
    k = min(n, int(0.004 * sr))
    y[:k] += 0.5 * rng.standard_normal(k) * np.linspace(1, 0, k)  # the pick
    y *= np.minimum(1, t / 0.002)  # 2 ms attack
    y[n - fade_len(n, sr):] *= fade(fade_len(n, sr))  # damped at the next note
    return y / (np.abs(y).max() + 1e-9)


def fade_len(n, sr):
    return min(n, int(0.03 * sr))


def fade(r):
    return 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, r))


def one_pole_lp(x, fc, sr):
    a = np.exp(-2 * np.pi * fc / sr)
    from scipy.signal import lfilter
    return lfilter([1 - a], [1, -a], x)


def render_stem(notes, length, sr=44100, seed=0, keys=True):
    rng = np.random.default_rng(seed + 100)
    y = np.zeros(int(length * sr))
    k = np.zeros_like(y)
    for idx, (t, ms, dur, unison) in enumerate(notes):
        nxt = notes[idx + 1][0] if idx + 1 < len(notes) else t + dur
        d = min(dur, nxt - t) + 0.03
        i = int(t * sr)
        for m in ms:
            p = pluck(hz(m), d, sr, rng, bright=1.0, decay=1.5)
            y[i: i + len(p)] += p[: len(y) - i] * rng.uniform(0.8, 1.0)
            if keys and unison:
                tt = np.arange(int(d * sr)) / sr
                saw = 2 * ((tt * hz(m)) % 1) - 1
                env = np.minimum(1, tt / 0.01) * np.minimum(1, (d - tt) / 0.01)
                k[i: i + len(tt)] += 0.25 * saw[: len(k) - i] * env[: len(k) - i]
    y = np.tanh(6 * y)  # distortion
    y = one_pole_lp(one_pole_lp(y, 4000, sr), 6000, sr)  # a cab, roughly
    y = y + one_pole_lp(k, 3000, sr) + 0.003 * rng.standard_normal(len(y))
    return (0.5 * y / np.abs(y).max()).astype(np.float32)


# ---------------------------------------------------------------- the real record, as coach hears it
def real_notes(stem_path, first, end):
    """coach's transcription of a real stem between first and end -> notes like synth_song's."""
    a = max(0.0, first - 1.0)
    y = coach.load_audio(stem_path, offset=a, duration=end + 1.0 - a)
    n = coach.notes_of(y, coach.MIN_GAP, gate_db=coach.STEM_GATE_DB)
    t = n["times"] + a
    sel = (t >= first) & (t <= end)
    t, midi = t[sel], n["midi"][sel]
    gaps = np.diff(np.append(t, end))
    return [(float(ti), [int(m)], float(min(g, 0.6)), False) for ti, m, g in zip(t, midi, gaps)]


# ---------------------------------------------------------------- the owner's DI as grains
def di_grains(path=Path("~/Music/fcb-rig/di-palm-b.wav").expanduser(), sr=OUT_SR):
    """Single notes cut from a real DI (read-only), each with its own pitch."""
    import warnings
    import librosa
    warnings.filterwarnings("ignore", message="n_fft=")  # short grains: the CQT's lowest bins are coarse
    y, s = sf.read(path, dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    if s != sr:
        y = librosa.resample(y, orig_sr=s, target_sr=sr)
    on = librosa.onset.onset_detect(y=y, sr=sr, units="samples", backtrack=True)
    grains = []
    for a, z in zip(on, list(on[1:]) + [len(y)]):
        g = y[a: min(z, a + int(0.5 * sr))]
        if len(g) < int(0.08 * sr) or np.abs(g).max() < 0.02:
            continue
        g = g.copy()
        g[len(g) - fade_len(len(g), sr):] *= fade(fade_len(len(g), sr))
        g22 = librosa.resample(g[: int(0.15 * sr)], orig_sr=sr, target_sr=coach.SR)
        C = np.abs(librosa.cqt(g22, sr=coach.SR, hop_length=256, fmin=librosa.midi_to_hz(coach.FMIN_MIDI),
                               n_bins=coach.N_BINS))
        grains.append((g / np.abs(g).max(), coach.harmonic_pitch(C[:, 2:].mean(axis=1))))
    return grains


def grain_note(grains, midi, dur, sr, rng):
    g, src = grains[rng.integers(len(grains))]
    ratio = 2 ** ((midi - src) / 12)  # resample: pitch up = shorter
    n = max(1, int(dur * sr))
    pos = np.arange(n) * ratio
    pos = pos[pos < len(g) - 1]
    out = np.zeros(n)
    out[: len(pos)] = np.interp(pos, np.arange(len(g)), g)
    out[n - fade_len(n, sr):] *= fade(fade_len(n, sr))
    return out


# ---------------------------------------------------------------- a pass
def perform(notes, section, speed, latency, jitter, errors, seed=0, timbre="pluck", grains=None, bias=0.0):
    """-> (DI samples at OUT_SR, truth dict). jitter, latency, bias in s of song time."""
    rng = np.random.default_rng(seed)
    cue, first, end = section["cue"], section["first_note"], section["end"]
    exp = [n for n in notes if first <= n[0] <= end]
    j = rng.normal(0, jitter, len(exp)) + bias if jitter else np.full(len(exp), bias)
    miss = rng.random(len(exp)) < (0.10 if errors else 0)
    wrong = (rng.random(len(exp)) < (0.05 if errors else 0)) & ~miss
    played = []  # (song_t as played, midi list, dur, kind)
    for (t, ms, dur, _), jj, mi, w in zip(exp, j, miss, wrong):
        if mi:
            continue
        shift = int(rng.choice([-2, -1, 1, 2])) if w else 0
        played.append((t + jj, [m + shift for m in ms], dur, "wrong" if w else "note"))
    n_extra = 0
    if errors:
        times = np.array([n[0] for n in exp])
        for _ in range(200):
            if n_extra >= max(3, len(exp) // 40):
                break
            x = rng.uniform(first + 0.2, end - 0.2)
            if np.min(np.abs(times - x)) > 0.12 and all(abs(p[0] - x) > 0.12 for p in played):
                played.append((x, [int(rng.integers(40, 70))], 0.1, "extra"))
                n_extra += 1
    played.sort(key=lambda p: p[0])
    length = (end - cue) / speed + 0.5
    y = np.zeros(int(length * OUT_SR))
    for k, (t, ms, dur, _) in enumerate(played):
        w = (t - cue - latency) / speed
        nxt = (played[k + 1][0] - cue - latency) / speed if k + 1 < len(played) else w + dur / speed
        d = max(0.05, min(3.0, nxt - w + 0.03))  # rings until the next note (through a missed one)
        i = int(round(w * OUT_SR))
        if i < 0 or i >= len(y):
            continue
        for m in ms:
            if timbre == "pluck":
                p = pluck(hz(m), d, OUT_SR, rng, bright=0.6, decay=2.0)
            else:
                p = grain_note(grains, m, d, OUT_SR, rng)
            seg = p[: len(y) - i] * rng.uniform(0.6, 1.0) / len(ms) ** 0.5
            y[i: i + len(seg)] += seg
    y += 10 ** (-70 / 20) * rng.standard_normal(len(y))  # the interface's noise floor
    y = (0.3 * y / np.abs(y).max()).astype(np.float32)
    hits = (~miss) & (np.abs(j) <= coach.TOL)
    truth = {"expected": len(exp), "played": len(played), "hit": int(hits.sum()), "missed": int(len(exp) - hits.sum()),
             "extra": int(len(played) - hits.sum()), "mean_ms": float(j[hits].mean() * 1000) if hits.any() else None,
             "abs_ms": float(np.abs(j[hits]).mean() * 1000) if hits.any() else None,
             "wrong_hits": int((wrong & hits).sum()),
             "notes": [(t[0], "miss" if mi else "wrong" if w else "ok") for t, mi, w in zip(exp, miss, wrong)]}
    return y, truth


def write(path, y, sr=OUT_SR):
    sf.write(path, y, sr, subtype="FLOAT")
