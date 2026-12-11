# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""How close am I: score one slowed-down Practice pass of a Section against the record's own
guitar part (the Demucs guitar stem), experiments D59.

  uv run coach.py score DI.wav SECTION.json SPEED [--stem guitar.flac] [--song-id ID]
                        [--latency-ms MS] [--stem-lag-ms MS] [--notes]

DI.wav is the owner's dry guitar for one pass: it starts when the player reached the Section's cue
(give or take the capture/output latency) and runs at SPEED (0.50-1.00). WAV/FLAC, or raw float32
mono 48 kHz (.f32/.raw, calibrate.capture_command's format). Prints the score as JSON.

How it works:
  0. The stem's clock. Demucs stems of an mp3 run 25.06 ms late against the mp3 as Practice plays
     it (the encoder delay, D60), so stem times are read as song_t = stem_t - stem_lag
     (studio.stem_lag when it exists, else 25.06 ms for an mp3 Record; --stem-lag-ms overrides).
  1. Time. A DI moment di_t is song time  cue + di_t * speed + latency.  The latency (song-time
     seconds) is the lag, within +-400 ms, that best lines up the DI's onset-strength envelope with
     the stem's (cross-correlation on a 1 ms grid). latency_confidence = 1 - (the best other peak,
     >= 40 ms away) / (the peak): ~0 when a strictly periodic riff can't tell its alignments apart.
     Then the matched notes' median offset moves it by up to 30 ms, because the onset detectors
     lag differently on a clean DI and a distorted mix. So a player who is late on every note
     looks like latency: mean_ms is timing against the player's own average (per-bar mean_ms
     shows rushing and dragging), unless the caller passes a measured latency_ms.
  2. Notes. The stem's onsets between first_note and end are the expected notes; the DI's are the
     played ones. Each note's pitch is the strongest harmonic-sum peak of its CQT in the 100 ms
     after the attack. A played note's pitch class is right if it is the stem's note's class, or
     if it sounds nearly as loud in the record there: the stem's chroma at that onset has it at
     >= PITCH_SHARE (0.8) of its loudest class (a power chord's root or fifth; keys in the stem
     only make this more lenient). D59: catches 139/150 notes played 1-2 semitones off.
  3. Matching. Played to expected, one-to-one and in order, within +-TOL (60 ms song time), by
     dynamic programming (fewest unmatched notes, then the least total timing error).
  4. Score, 0-100:   100 * N * (0.70 + 0.30 * T)
       N = (right-pitch hits + wrong-pitch hits / 4) / (expected + EXTRA_COST * extra)
           the notes: a hit on the wrong pitch class counts a quarter, because in a dense riff any
           onset lands within 60 ms of some note (D59: another part of the same song still "hits"
           60-90 % of the notes, at pitch_ok 0.13-0.26). Extras cost nothing for now (D65): on the
           owner's real DI most of them are the detector firing on note endings, ringing and the
           pick touching the string, and no filter yet removes those without losing real notes.
       T = mean over hits of max(0, 1 - |dt| / 60 ms)     timing tightness, song time
     clean (counts for the speed trainer) = hit >= 93 % of expected (extras aren't judged: D65),
     >= 75 % of hits within +-25 ms and latency_confidence >= 0.05 (CLEAN). Pitch doesn't gate it
     yet: notes cut from the owner's real DI read pitch_ok 0.63-0.82 with none wrong (D59), so a
     0.90 gate would never let the trainer move. Wrong notes still cost score. Re-set CLEAN
     ["pitch_ok"] once a real pass shows what the owner's right notes read (D60 "not measured").
     D59 has the numbers behind both (synthetic passes: the owner's real playing isn't measured).
Bars: per bar of the song's downbeat grid (studio_analysis, when that song's analysis is cached),
else 2 s windows from first_note. "weak" marks a bar with under 80 % hits or |mean_ms| > 25.
"""

import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent
SR = 22050             # analysis rate
HOP = 128              # onset frames: 5.8 ms
N_FFT = 1024           # onset spectra (46 ms; D59: 2048 merges fast notes, 512 splits plucks)
CQT_HOP = 256          # pitch frames: 11.6 ms
CQT_SCALE = 1.0        # CQT filter length (1 = a semitone's resolution: 300 ms windows at A1)
FMIN_MIDI = 33         # A1, the CQT's lowest bin (a 7-string's low B is 35)
N_BINS = 72            # six octaves
MIDI_LO, MIDI_HI = 34, 90  # where a guitar note's fundamental may be
TOL = 0.060            # s of song time: a played note within this of an expected one is a hit
SEARCH = 0.400         # s of song time: the latency search, either way
CANDIDATES = 5         # cross-correlation peaks tried as the latency; pitch picks among them (D63)
CANDIDATE_GAP = 0.030  # s: peaks closer than this are one candidate
MP3_STEM_LAG = 0.02506 # s: Demucs stems of an mp3 run this late against the mp3 as mpv plays it (D60)
REFINE = 0.030         # s: the most the matched notes may move the cross-correlation's latency
MIN_GAP = 0.045        # s of song time between two onsets in the stem (a 32nd at 166 bpm)
DI_MIN_GAP = 0.030     # and in the DI, where a sloppy fast run brings two notes closer (D59)
PITCH_SHARE = 0.8      # or a played pitch class is right at >= this share of the stem's loudest class (D59)
DELTA = 0.10           # onset peak picking: a peak this far over its local mean (envelope / its 98th percentile)
RISE_DB = None         # (off: D59) a played onset must rise this many dB over the 30 ms before it
DI_CLEAN = False       # attacks() on the DI's onsets: tried in D65, off (it lost the owner's real notes too)
ATTACK_DB = 6.0        # an attack: the 3 ms peak level jumps this much over the 9 ms before it ...
ATTACK_WINDOW = (-0.025, 0.005)  # ... within this of the onset (the detector's 46 ms spectra land it after the jump)
PICK_GAP, PICK_DB = 0.065, 8.0   # an onset with an attack this much louder this soon after it is the pick touching
GATE_DB = 45.0         # DI onsets this far under the pass's loudest moment are noise
STEM_GATE_DB = 30.0    # and in the stem, where Demucs leaves bleed in the gaps
BAR_SECONDS = 2.0      # bars when the song has no downbeat grid
WRONG_PITCH_HIT = 0.25  # a hit on the wrong pitch class counts this much of a note (D59: dense riffs)
TIMING_WEIGHT = 0.30    # the share of the score that timing tightness can take away
CLEAN = {"hit_share": 0.93, "extra_share": None, "within_25ms": 0.75, "pitch_ok": 0.0, "latency_confidence": 0.05}
EXTRA_COST = 0.0       # missed notes an extra costs (D59: 0.5). 0 until extras are measured reliably (D65)
# The score rule's version, in every score and so in every logged pass (D72). PROGRESS compares scores
# only under one rule. Bump it whenever a change here moves the score or "clean" of the same pass, and
# keep progress.RULE equal (a test checks).
#   1  D59/D60: one cross-correlation peak; an extra cost half a missed note; clean judged extras
#   2  D63: five candidate alignments, pitch-checked, and the latency hint
#   3  D65: extras cost nothing, and clean no longer judges them
RULE = 3


class CoachError(Exception):
    pass


# ------------------------------------------------------------------ pure numpy (the tests import these)
def match(ref, play, tol=TOL):
    """Ordered one-to-one matching of played to expected onset times (both sorted, seconds).
    Cost = unmatched notes + sum |dt| / tol over pairs, minimised by DP: a pair is always worth
    more than leaving both notes unmatched. -> [(i_ref, j_play), ...]"""
    ref, play = np.asarray(ref, float), np.asarray(play, float)
    n, m = len(ref), len(play)
    if not n or not m:
        return []
    ar = np.arange(m + 1, dtype=float)
    D = np.empty((n + 1, m + 1))
    D[0] = ar
    for i in range(1, n + 1):
        d = np.abs(play - ref[i - 1])
        mc = np.where(d <= tol, d / tol, np.inf)
        E = np.empty(m + 1)
        E[0] = D[i - 1, 0] + 1
        E[1:] = np.minimum(D[i - 1, 1:] + 1, D[i - 1, :-1] + mc)
        D[i] = np.minimum.accumulate(E - ar) + ar  # D[i,j] = min_k<=j E[k] + (j - k)
    pairs, i, j = [], n, m
    while i > 0 and j > 0:
        d = abs(play[j - 1] - ref[i - 1])
        if d <= tol and np.isclose(D[i, j], D[i - 1, j - 1] + d / tol):
            pairs.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif np.isclose(D[i, j], D[i - 1, j] + 1):
            i -= 1
        else:
            j -= 1
    return pairs[::-1]


def gaussian_smooth(x, sigma):
    if sigma <= 0:
        return x
    r = int(4 * sigma)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    return np.convolve(x, k / k.sum(), mode="same")


def latency_candidates(ref_t, ref_env, di_song_t, di_env, lo, hi, n=CANDIDATES, search=SEARCH, step=0.001, smooth=0.008):
    """The n strongest local peaks of the onset cross-correlation (|L| <= search), strongest first,
    as (L s, strength relative to the best). In a fast, repeating riff a lag one or two notes off
    lines up nearly as many onsets as the true one (In the Name of God's unison: -390 to +231 ms
    from pass to pass, D63), so the caller checks each against the notes' pitches."""
    t = np.arange(lo, hi, step)
    if len(t) < 10:
        return [(0.0, 0.0)]
    r = np.interp(t, ref_t, ref_env, left=0, right=0)
    k = int(round(search / step))
    td = np.arange(lo - search, hi + search, step)
    d = np.interp(td, di_song_t, di_env, left=0, right=0)
    sm = smooth / step
    r = gaussian_smooth(r - r.mean(), sm)
    d = gaussian_smooth(d - d.mean(), sm)
    nn = len(td) + len(r)
    nfft = 1 << (nn - 1).bit_length()
    full = np.fft.irfft(np.fft.rfft(d, nfft) * np.conj(np.fft.rfft(r, nfft)), nfft)
    xc = full[k - np.arange(-k, k + 1)]
    lags = np.arange(-k, k + 1) * step
    peaks = [i for i in range(1, len(xc) - 1) if xc[i] >= xc[i - 1] and xc[i] >= xc[i + 1] and xc[i] > 0]
    peaks.sort(key=lambda i: -xc[i])
    out = []
    for i in peaks:
        if all(abs(lags[i] - L) >= CANDIDATE_GAP for L, _ in out):
            out.append((float(lags[i]), float(xc[i] / xc[peaks[0]])))
        if len(out) >= n:
            break
    return out or [(0.0, 0.0)]


def estimate_latency(ref_t, ref_env, di_song_t, di_env, lo, hi, search=SEARCH, step=0.001, smooth=0.008):
    """The lag L (s, |L| <= search) maximising sum_t ref(t) * di(t - L) over [lo, hi] of song time,
    with both envelopes on a `step` grid, mean-removed and smoothed. -> (L, confidence 0-1)."""
    t = np.arange(lo, hi, step)
    if len(t) < 10:
        return 0.0, 0.0
    r = np.interp(t, ref_t, ref_env, left=0, right=0)
    k = int(round(search / step))
    td = np.arange(lo - search, hi + search, step)  # the DI over the window plus the search either side
    d = np.interp(td, di_song_t, di_env, left=0, right=0)
    s = smooth / step
    r = gaussian_smooth(r - r.mean(), s)
    d = gaussian_smooth(d - d.mean(), s)
    # xc[L] = sum_i r[i] * d[i + k - L] for L in -k..k  (d's index k is song time lo)
    n = len(td) + len(r)
    nfft = 1 << (n - 1).bit_length()
    full = np.fft.irfft(np.fft.rfft(d, nfft) * np.conj(np.fft.rfft(r, nfft)), nfft)  # full[s] = sum r[i] d[i+s]
    shifts = k - np.arange(-k, k + 1)
    xc = full[shifts]
    best = int(np.argmax(xc))
    peak = float(xc[best])
    if not np.isfinite(peak) or peak <= 0:
        return 0.0, 0.0
    if 0 < best < len(xc) - 1:  # parabolic refinement between grid points
        a, b, c = xc[best - 1], xc[best], xc[best + 1]
        den = a - 2 * b + c
        off = 0.5 * (a - c) / den if den else 0.0
    else:
        off = 0.0
    lag = (best - k + off) * step
    away = int(round(0.040 / step))
    loc = (xc[1:-1] > xc[:-2]) & (xc[1:-1] >= xc[2:])  # local maxima
    idx = np.flatnonzero(loc) + 1
    idx = idx[np.abs(idx - best) > away]
    second = float(xc[idx].max()) if len(idx) else 0.0
    return float(lag), float(np.clip(1 - max(second, 0.0) / peak, 0, 1))


def bar_index(times, first_note, downbeats=None, bar_seconds=BAR_SECONDS):
    """-> (bar number per time, {bar: (start, end)}). Song-wide bar numbers (1 = the first
    downbeat) on a downbeat grid, else 1.. from first_note in bar_seconds windows."""
    times = np.asarray(times, float)
    if downbeats is not None and len(downbeats) >= 2:
        db = np.asarray(downbeats, float)
        k = np.searchsorted(db, times, side="right") - 1  # -1: before the first downbeat
        last = float(np.median(np.diff(db)))
        span = {}
        for b in np.unique(k):
            start = db[b] if b >= 0 else db[0] - last
            end = db[b + 1] if b + 1 < len(db) else start + last
            span[int(b) + 1] = (float(start), float(end))
        return k + 1, span
    k = np.floor((times - first_note) / bar_seconds).astype(int)
    return k + 1, {int(b) + 1: (first_note + b * bar_seconds, first_note + (b + 1) * bar_seconds) for b in np.unique(k)}


def summarize(ref_t, play_t, pairs, pitch_ok=None, tol=TOL, first_note=None, end=None, downbeats=None):
    """The scorer's numbers from expected/played song times and the matching. pitch_ok: bool per
    pair (None = not judged). -> dict (the score's keys, less latency/speed/seconds)."""
    ref_t, play_t = np.asarray(ref_t, float), np.asarray(play_t, float)
    n, m, h = len(ref_t), len(play_t), len(pairs)
    dt = np.array([play_t[j] - ref_t[i] for i, j in pairs]) if h else np.zeros(0)
    pok = np.asarray(pitch_ok if pitch_ok is not None else [True] * h, bool)
    extra = m - h
    P = float(pok.mean()) if h else 0.0
    right = int(pok.sum()) if h else 0
    N = (right + WRONG_PITCH_HIT * (h - right)) / (n + EXTRA_COST * extra) if n + EXTRA_COST * extra else 0.0
    T = float(np.mean(np.maximum(0, 1 - np.abs(dt) / tol))) if h else 0.0
    score = 100 * N * (1 - TIMING_WEIGHT + TIMING_WEIGHT * T)
    timing = {"mean_ms": round(float(dt.mean()) * 1000, 1) if h else None,
              "abs_ms": round(float(np.abs(dt).mean()) * 1000, 1) if h else None,
              "sd_ms": round(float(dt.std()) * 1000, 1) if h else None,
              "within_25ms": round(float(np.mean(np.abs(dt) <= 0.025)), 3) if h else 0.0}
    out = {"score": round(float(score), 1), "expected": n, "played": m, "hit": h, "missed": n - h, "extra": extra,
           "timing": timing, "pitch_ok": round(P, 3) if h else None, "parts": {"N": round(N, 3), "T": round(T, 3), "P": round(P, 3)}}
    out["clean"] = bool(n and h >= CLEAN["hit_share"] * n
                        and (CLEAN["extra_share"] is None or extra <= CLEAN["extra_share"] * n)
                        and timing["within_25ms"] >= CLEAN["within_25ms"] and P >= CLEAN["pitch_ok"])
    # bars
    bars = []
    if n:
        fn = first_note if first_note is not None else float(ref_t.min())
        bar_of, span = bar_index(ref_t, fn, downbeats)
        hit_of = np.full(n, np.nan)
        for (i, _), d in zip(pairs, dt):
            hit_of[i] = d
        for b in sorted(span):
            sel = bar_of == b
            if not sel.any():
                continue
            d = hit_of[sel]
            d = d[np.isfinite(d)]
            share = len(d) / int(sel.sum())
            mean = float(d.mean() * 1000) if len(d) else None
            a, z = span[b]
            if first_note is not None:
                a = max(a, first_note)
            if end is not None:
                z = min(z, end)
            bars.append({"bar": b, "start": round(a, 3), "end": round(z, 3), "hit": round(share, 3),
                         "mean_ms": None if mean is None else round(mean, 1),
                         "abs_ms": round(float(np.abs(d).mean() * 1000), 1) if len(d) else None,
                         "notes": int(sel.sum()), "hits": len(d),
                         "weak": bool(share < 0.8 or (mean is not None and abs(mean) > 25))})
    out["bars"] = bars
    return out


def harmonic_pitch(spec):
    """MIDI note of the strongest harmonic-sum peak of a CQT magnitude column (bins = semitones
    from FMIN_MIDI). Harmonics 1-5, weights 1, .5, .33, .25, .2."""
    s = np.asarray(spec, float)
    sal = np.zeros_like(s)
    for h, w in ((1, 1.0), (2, 0.5), (3, 1 / 3), (4, 0.25), (5, 0.2)):
        off = int(round(12 * np.log2(h)))
        sal[: len(s) - off] += w * s[off:]
    lo, hi = MIDI_LO - FMIN_MIDI, MIDI_HI - FMIN_MIDI
    return int(np.argmax(sal[lo:hi]) + MIDI_LO)


def chroma_of(spec):
    c = np.zeros(12)
    np.add.at(c, (np.arange(len(spec)) + FMIN_MIDI) % 12, spec)
    return c / c.max() if c.max() > 0 else c


# ------------------------------------------------------------------ audio (librosa)
def load_audio(path, offset=0.0, duration=None):
    """Mono at SR. Raw .f32/.raw = float32 mono 48 kHz."""
    import librosa
    p = Path(path)
    if p.suffix.lower() in (".f32", ".raw"):
        y = np.fromfile(p, dtype="<f4")
        a = int(offset * 48000)
        y = y[a: a + int(duration * 48000) if duration else None]
        return librosa.resample(y, orig_sr=48000, target_sr=SR, res_type="soxr_hq")
    y, _ = librosa.load(p, sr=SR, mono=True, offset=offset, duration=duration, res_type="soxr_hq")
    return y


def attacks(y, times, attack_db=None, pick_gap=None, pick_db=None):
    """Which onsets of a clean DI are attacks (D65). The spectral-flux detector also fires where a note
    stops (a palm mute, a staccato release), inside a ringing note, and on the pick touching the string
    30-50 ms before the note. A real attack is a jump in the waveform's 3 ms peak level, ATTACK_DB over
    the 9 ms before it, within ATTACK_WINDOW of the onset; a pick touch is followed within pick_gap by an
    attack pick_db louder. -> bool mask over times."""
    attack_db = ATTACK_DB if attack_db is None else attack_db
    pick_gap = PICK_GAP if pick_gap is None else pick_gap
    pick_db = PICK_DB if pick_db is None else pick_db
    times = np.asarray(times, float)
    if not len(times):
        return np.zeros(0, bool)
    blk = max(1, int(0.003 * SR))
    nb = len(y) // blk
    if nb < 8:
        return np.ones(len(times), bool)
    pk = np.abs(np.asarray(y[: nb * blk], float)).reshape(nb, blk).max(axis=1)
    db = 20 * np.log10(pk + 1e-6)
    jump = np.full(nb, -99.0)
    jump[3:] = db[3:] - np.maximum.reduce([db[2:-1], db[1:-2], db[:-3]])

    def span(t, a, b):
        return max(0, int((t + a) * SR / blk)), min(nb, int((t + b) * SR / blk) + 1)

    keep = np.ones(len(times), bool)
    level = np.zeros(len(times))
    for k, t in enumerate(times):
        i, j = span(t, *ATTACK_WINDOW)
        keep[k] = j > i and jump[i:j].max() >= attack_db
        i, j = span(t, -0.005, 0.015)
        level[k] = db[i:j].max() if j > i else -120.0
    for k in range(len(times) - 1):
        if times[k + 1] - times[k] <= pick_gap and level[k + 1] - level[k] >= pick_db:
            keep[k] = False
    return keep


def notes_of(y, min_gap, rise_db=None, gate_db=GATE_DB, clean=False):
    """Onsets and pitch of a signal, in its own time. -> dict: times (s), env_t, env (onset
    strength), midi per onset, chroma per onset (12, max 1), strength per onset."""
    import librosa
    if len(y) < SR // 10:
        return {"times": np.zeros(0), "env_t": np.zeros(1), "env": np.zeros(1), "midi": np.zeros(0, int),
                "chroma": np.zeros((0, 12)), "strength": np.zeros(0)}
    env = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP, n_fft=N_FFT)
    env[: int(0.05 * SR / HOP)] = 0  # the signal's first frames (padding) read as an attack
    env_t = librosa.frames_to_time(np.arange(len(env)), sr=SR, hop_length=HOP)
    scale = np.percentile(env, 98)
    env = env / scale if scale > 0 else env
    wait = max(1, int(round(min_gap * SR / HOP)))
    frames = librosa.onset.onset_detect(onset_envelope=env, sr=SR, hop_length=HOP, units="frames", normalize=False,
                                        wait=wait, delta=DELTA, pre_max=max(1, wait // 2), post_max=2,
                                        pre_avg=int(0.1 * SR / HOP), post_avg=int(0.05 * SR / HOP) + 1)
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=HOP)[0]
    rms_db = 20 * np.log10(rms + 1e-9)
    after = np.array([rms_db[f: f + int(0.06 * SR / HOP) + 1].max() for f in frames]) if len(frames) else np.zeros(0)
    keep = after > rms_db.max() - gate_db
    if rise_db is not None and len(frames):  # a clean DI's attacks rise; a chord's beating doesn't
        b = int(0.03 * SR / HOP)
        before = np.array([rms_db[max(0, f - b): max(1, f - 1)].mean() for f in frames])
        keep &= after - before >= rise_db
    frames = frames[keep] if len(frames) else frames
    if clean and len(frames):
        frames = frames[attacks(y, env_t[frames])]
    times = env_t[frames] if len(frames) else np.zeros(0)
    C = np.abs(librosa.cqt(y, sr=SR, hop_length=CQT_HOP, fmin=librosa.midi_to_hz(FMIN_MIDI), n_bins=N_BINS,
                           bins_per_octave=12, filter_scale=CQT_SCALE))
    ct = librosa.frames_to_time(np.arange(C.shape[1]), sr=SR, hop_length=CQT_HOP)
    midi, chroma = [], []
    for k, t in enumerate(times):
        nxt = times[k + 1] if k + 1 < len(times) else t + 1.0
        a, z = t + 0.02, max(t + 0.035, min(t + 0.12, nxt - 0.005))
        sel = (ct >= a) & (ct <= z)
        if not sel.any():
            sel = np.argmin(np.abs(ct - a)) == np.arange(len(ct))
        spec = C[:, sel].mean(axis=1)
        midi.append(harmonic_pitch(spec))
        chroma.append(chroma_of(spec))
    return {"times": times, "env_t": env_t, "env": env, "midi": np.array(midi, int),
            "chroma": np.array(chroma).reshape(-1, 12), "strength": env[frames] if len(frames) else np.zeros(0)}


def stem_for(section, stem_path=None, song_id=None):
    if stem_path:
        return Path(stem_path)
    import studio
    return studio.stems_dir(song_id or Path(section["record"]).stem) / "guitar.flac"


def downbeats_for(section, song_id=None):
    """The song's downbeat grid if studio_analysis has it cached (never computed here: 15 s)."""
    try:
        import studio_analysis
        f = studio_analysis.cached_features(song_id or Path(section["record"]).stem)
    except Exception:  # no song, no cache: 2 s bars
        return None
    return None if f is None else np.asarray(f["downbeats"], float)


def default_stem_lag(section, song_id=None):
    """How late the Demucs stems run against the Record as Practice plays it (s): studio.stem_lag
    when it exists, else the mp3 encoder delay Demucs keeps (D60: 25.06 ms on both songs)."""
    try:
        import studio
        if hasattr(studio, "stem_lag"):
            return float(studio.stem_lag(song_id or Path(section["record"]).stem))
    except Exception:  # no studio song: fall back on the file type
        pass
    return MP3_STEM_LAG if Path(section["record"]).suffix.lower() == ".mp3" else 0.0


def score(di_path, section, speed, stem_path=None, song_id=None, latency_ms=None, detail=False, stem_lag=None,
          hint_ms=None):
    """Score one pass. section: a Section dict or its JSON path. stem_lag: s the stem runs late
    against the Record (None = default_stem_lag). hint_ms: where recent well-aligned passes put the
    latency (Practice keeps it): tried as one more candidate, never forced. -> dict (see the module doc)."""
    if not isinstance(section, dict):
        section = json.loads(Path(section).read_text())
    speed = float(speed)
    cue, end = float(section["cue"]), float(section["end"])
    first = float(section.get("first_note", cue))
    di = load_audio(di_path)
    seconds = len(di) / SR
    a = max(0.0, first - 1.0)
    stem_file = stem_for(section, stem_path, song_id)
    if not Path(stem_file).is_file():
        raise CoachError(f"no guitar stem at {stem_file} (the song's Backing hasn't been made yet?)")
    if stem_lag is None:
        stem_lag = default_stem_lag(section, song_id)
    stem = load_audio(stem_file, offset=a + stem_lag, duration=end + 1.0 - a)  # song time a = stem time a + lag
    ref = notes_of(stem, MIN_GAP, gate_db=STEM_GATE_DB)
    play = notes_of(di, DI_MIN_GAP / speed, rise_db=RISE_DB, clean=DI_CLEAN)
    ref_t = ref["times"] + a
    def align(lat, refine):
        lat0 = lat
        for it in range(3 if refine else 1):
            play_t = cue + play["times"] * speed + lat
            covered = cue + seconds * speed + lat
            rsel = (ref_t >= first) & (ref_t <= min(end, covered))
            psel = (play_t >= first - TOL) & (play_t <= end + TOL)
            rt, pt = ref_t[rsel], play_t[psel]
            pairs = match(rt, pt)
            if it == 2 or not refine or len(pairs) < 3:
                break
            shift = float(np.median([pt[j] - rt[i] for i, j in pairs]))  # centre the hits: the onset detectors'
            new = float(np.clip(lat - shift, lat0 - REFINE, lat0 + REFINE))  # lag differs on a clean DI and a mix
            if abs(new - lat) < 0.0005:
                break
            lat = new
        rc, pm, rm = ref["chroma"][rsel], play["midi"][psel], ref["midi"][rsel]
        pok = [bool(pm[j] % 12 == rm[i] % 12 or rc[i][pm[j] % 12] >= PITCH_SHARE) for i, j in pairs]
        right = sum(pok)
        fit = (right + WRONG_PITCH_HIT * (len(pairs) - right)) / max(1, len(rt) + 0.5 * (len(pt) - len(pairs)))
        return fit, lat, rsel, psel, rt, pt, pairs, rc, pm, pok

    if latency_ms is None:  # each candidate lag, matched and pitch-checked: the best notes win (D63)
        env_args = (ref["env_t"] + a, ref["env"], cue + play["env_t"] * speed, play["env"], max(first - 0.2, a), end)
        _, conf = estimate_latency(*env_args)
        cands = [L for L, _ in latency_candidates(*env_args)]
        if hint_ms is not None and all(abs(hint_ms / 1000 - L) >= CANDIDATE_GAP for L in cands):
            cands.append(hint_ms / 1000)
        tries = [align(L, True) for L in cands]
        fit, lat, rsel, psel, rt, pt, pairs, rc, pm, pok = max(tries, key=lambda x: x[0])
    else:
        conf = None
        fit, lat, rsel, psel, rt, pt, pairs, rc, pm, pok = align(latency_ms / 1000, False)
    grid = downbeats_for(section, song_id)
    out = summarize(rt, pt, pairs, pok, first_note=first, end=end, downbeats=grid)
    if conf is not None and conf < CLEAN["latency_confidence"]:
        out["clean"] = False
    out.update({"rule": RULE, "stem_lag_ms": round(stem_lag * 1000, 2), "latency_ms": round(lat * 1000, 1), "latency_confidence": None if conf is None else round(conf, 3),
                "speed": speed, "seconds": round(seconds, 2), "section": [first, end],
                "bar_grid": "downbeats" if grid is not None and len(grid) >= 2 else f"{BAR_SECONDS:g}s"})
    if detail:
        hit = {i: j for i, j in pairs}
        ok = {i: o for (i, _), o in zip(pairs, pok)}
        out["notes"] = [{"t": round(float(t), 3), "midi": int(ref["midi"][rsel][i]),
                         "ms": round(float(pt[hit[i]] - t) * 1000, 1) if i in hit else None,
                         "ok": bool(ok[i]) if i in hit else None,  # the pitch class judged right (step 2)
                         "played_midi": int(pm[hit[i]]) if i in hit else None,
                         "share": round(float(rc[i][pm[hit[i]] % 12]), 2) if i in hit else None} for i, t in enumerate(rt)]
        used = {j for _, j in pairs}
        out["extras"] = [round(float(t), 3) for j, t in enumerate(pt) if j not in used]
    return out


def main(argv):
    args = argv[1:]
    if len(args) < 4 or args[0] != "score":
        print(__doc__)
        return 2
    opts = {"--stem": None, "--song-id": None, "--latency-ms": None, "--stem-lag-ms": None, "--hint-ms": None}
    detail = "--notes" in args
    args = [x for x in args if x != "--notes"]
    rest = []
    it = iter(args[1:])
    for x in it:
        if x in opts:
            opts[x] = next(it, None)
        else:
            rest.append(x)
    di, sec, speed = rest[:3]
    try:
        out = score(di, sec, float(speed), stem_path=opts["--stem"], song_id=opts["--song-id"],
                    latency_ms=None if opts["--latency-ms"] is None else float(opts["--latency-ms"]), detail=detail,
                    stem_lag=None if opts["--stem-lag-ms"] is None else float(opts["--stem-lag-ms"]) / 1000,
                    hint_ms=None if opts["--hint-ms"] is None else float(opts["--hint-ms"]))
    except (CoachError, OSError, ValueError, KeyError) as e:
        print(f"coach: {e}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(REPO))
    sys.exit(main(sys.argv))
