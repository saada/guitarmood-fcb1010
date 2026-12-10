# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""What's where in a song, for finding a Section (the studio's Claude job runs this; so can anyone).

  uv run studio_analysis.py overview ID          tempo, bar grid, and the song's segments with
                                                 the level of the song and of its guitar, vocals
                                                 and drums stems in each (dB, 0 = the song's loudest)
  uv run studio_analysis.py bars ID FROM TO      bar by bar between two times (m:ss or seconds)
  uv run studio_analysis.py grid ID FROM TO      JSON: the beats and bar starts there, each beat moved
                                                 onto the drummer's hit (Practice's click, bar loops)

ID is a studio song (studio.py songs). The stems come from its Backing (RECORDS/stems/ID/); a song
without them gets the song's own level only. Features are cached per song version, so the second
call is quick. "gtr-song" is how far the guitar stem sits under the song: near 0 = the guitar
carries the mix (a solo, a riff on its own), very negative = no guitar.
"""

import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio  # noqa: E402

SR, HOP = 22050, 512
FPS = SR / HOP
STEM_NAMES = ("guitar", "vocals", "drums")


def mmss(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def secs(x):
    parts = str(x).split(":")
    return float(parts[0]) * 60 + float(parts[1]) if len(parts) == 2 else float(parts[0])


def cache_path(song_id):
    st = studio.record_path(song_id).stat()
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "guitarmood/analysis"
    return cache / f"{song_id}-{st.st_size}-{st.st_mtime_ns}.npz"


def cached_features(song_id):
    """features() if they're cached for this version of the song, else None (never computes)."""
    key = cache_path(song_id)
    if not key.exists():
        return None
    d = np.load(key)
    return {k: d[k] for k in d.files}


def features(song_id):
    import librosa
    rec = studio.record_path(song_id)
    key = cache_path(song_id)
    cache = key.parent
    if (f := cached_features(song_id)) is not None:
        return f
    y, _ = librosa.load(rec, sr=SR, mono=True)
    out = {"song": librosa.amplitude_to_db(librosa.feature.rms(y=y, hop_length=HOP)[0], ref=1.0)}
    stems = studio.stems_dir(song_id)
    drums = None
    for name in STEM_NAMES:
        f = stems / f"{name}.flac"
        if f.is_file():
            s, _ = librosa.load(f, sr=SR, mono=True)
            out[name] = librosa.amplitude_to_db(librosa.feature.rms(y=s, hop_length=HOP)[0], ref=1.0)
            if name == "drums":
                drums = s
    src = drums if drums is not None else y
    onset = librosa.onset.onset_strength(y=src, sr=SR, hop_length=HOP)
    tempo, beats = librosa.beat.beat_track(onset_envelope=onset, sr=SR, hop_length=HOP)
    beat_t = librosa.frames_to_time(beats, sr=SR, hop_length=HOP)
    low = librosa.onset.onset_strength(y=src, sr=SR, hop_length=HOP, fmax=150)  # kick: where bar 1 lands
    phase = int(np.argmax([low[beats[p::4]].mean() if len(beats[p::4]) else 0 for p in range(4)]))
    out["beats"] = beat_t
    out["downbeats"] = beat_t[phase::4]
    out["tempo"] = np.atleast_1d(tempo).astype(float)
    chroma = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=HOP)
    mfcc = librosa.feature.mfcc(y=y, sr=SR, hop_length=HOP, n_mfcc=13)
    feat = librosa.util.sync(np.vstack([librosa.util.normalize(chroma), librosa.util.normalize(mfcc)]), beats)
    k = max(4, min(40, int(len(y) / SR / 15)))
    bounds = librosa.segment.agglomerative(feat, k)
    out["segments"] = np.unique(np.concatenate([[0.0], beat_t[np.clip(bounds, 0, len(beat_t) - 1)], [len(y) / SR]]))
    n = min(len(v) for k_, v in out.items() if k_ in ("song", *STEM_NAMES))
    for k_ in ("song", *STEM_NAMES):
        if k_ in out:
            out[k_] = out[k_][:n]
    top = out["song"].max()
    for k_ in ("song", *STEM_NAMES):
        if k_ in out:
            out[k_] = out[k_] - top
    cache.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(key, **out)
    return out


def level(curve, a, b):
    i, j = int(a * FPS), max(int(a * FPS) + 1, int(b * FPS))
    seg = curve[i:j]
    return float(10 * np.log10(np.mean(10 ** (seg / 10)) + 1e-12)) if len(seg) else float("nan")


def row(f, a, b):
    vals = {k: level(f[k], a, b) for k in ("song", *STEM_NAMES) if k in f}
    cells = [f"{vals['song']:6.1f}"] + [f"{vals[k]:6.1f}" if k in vals else "     -" for k in STEM_NAMES]
    gtr = f"{vals['guitar'] - vals['song']:+6.1f}" if "guitar" in vals else "     -"
    return "  ".join(cells) + "  " + gtr


HEAD = "  song  guitar  vocals   drums  gtr-song"


def overview(song_id):
    f = features(song_id)
    s = studio.song(song_id)
    db = f["downbeats"]
    bar = float(np.median(np.diff(db))) if len(db) > 2 else 0
    print(f"{s['title']} ({s['artist'] or 'artist unknown'}), {mmss(s['duration'])}")
    print(f"tempo ~{float(f['tempo'][0]):.1f} bpm; bar ~{bar:.2f} s; first downbeat {mmss(db[0]) if len(db) else '-'}"
          f"; stems: {', '.join(k for k in STEM_NAMES if k in f) or 'none (no Backing yet)'}")
    print(f"\nsegments (dB, 0 = the song's loudest)\n  from     to      {HEAD}")
    seg = f["segments"]
    for a, b in zip(seg[:-1], seg[1:]):
        if b - a >= 1:
            print(f"  {mmss(a):>7s} {mmss(b):>7s}  {row(f, a, b)}")


def bars(song_id, start, end):
    f = features(song_id)
    db = [t for t in f["downbeats"] if start - 0.01 <= t <= end]
    if len(db) < 2:
        raise SystemExit("no bars there (check the times)")
    print(f"bar starts between {mmss(start)} and {mmss(end)}\n  bar  start     {HEAD}")
    allbars = list(f["downbeats"])
    for a, b in zip(db, db[1:] + [min(end, db[-1] + (db[-1] - db[-2]))]):
        print(f"  {allbars.index(a) + 1:4d} {mmss(a):>7s}  {row(f, a, b)}")


SNAP_MS = 50      # a beat moves onto a drum hit at most this far away (a 16th at 130 bpm is 115 ms)
FINE_HOP = 128    # 5.8 ms at 22050 Hz


STEADY = 0.04     # beat-to-beat spread (std / median) under which a click is worth hearing


def smooth(beats, snapped, half=3):
    """A metronome, not the drummer's every push and pull: each beat on the straight line fitted to
    the snapped beats within `half` beats either side (unsnapped ones count a quarter)."""
    out = beats.copy()
    w_all = np.where(snapped, 1.0, 0.25)
    for i in range(len(beats)):
        j0, j1 = max(0, i - half), min(len(beats), i + half + 1)
        k = np.arange(j0, j1)
        if len(k) >= 3:
            a, b = np.polyfit(k, beats[k], 1, w=w_all[k])
            out[i] = a * i + b
    return out


def grid(song_id, start, end):
    """The beats between start and end (s), each moved onto the drum stem's nearest strong hit
    (the grid from features() runs ~20 ms late and in 23 ms steps, experiments D60), and the bar
    starts: every 4th beat from the phase where the kick is strongest in this stretch (one phase
    for the whole song drifts across a dropped or added beat). Beats with no hit near (a break,
    no drum stem) stay where the tracker put them, less its median lag. Times are the Record's (as
    mpv plays it): the stems run studio.stem_lag late. No beats: empty lists, steady False."""
    import librosa
    f = features(song_id)
    beats = f["beats"][(f["beats"] >= start - 0.5) & (f["beats"] <= end + 0.5)].astype(float)
    if len(beats) < 4:
        return {"beats": [], "downbeats": [], "snapped": 0.0, "steady": False, "spread": 1.0, "source": "none", "stem_lag": 0.0}
    drums_file = studio.stems_dir(song_id) / "drums.flac"
    src = drums_file if drums_file.is_file() else studio.record_path(song_id)
    off = max(0.0, beats[0] - 0.2)
    y, sr = librosa.load(src, sr=SR, mono=True, offset=off, duration=beats[-1] - off + 0.4)
    env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=FINE_HOP)
    t_env = librosa.frames_to_time(np.arange(len(env)), sr=sr, hop_length=FINE_HOP) + off
    peaks = librosa.util.peak_pick(env, pre_max=3, post_max=3, pre_avg=10, post_avg=10, delta=0.1 * env.max(), wait=5)
    pt, ps = t_env[peaks], env[peaks]
    snapped, moved = [], []
    for b in beats:
        near = np.abs(pt - b) <= SNAP_MS / 1000
        if near.any():
            w = ps[near] * np.exp(-0.5 * ((pt[near] - b) / 0.025) ** 2)  # strong and close
            t = float(pt[near][np.argmax(w)])
            moved.append(t - b)
            snapped.append(True)
        else:
            t = float(b)
            snapped.append(False)
        beats[len(snapped) - 1] = t
    lag = float(np.median(moved)) if moved else 0.0
    beats = np.array([b if s else b + lag for b, s in zip(beats, snapped)])
    beats = smooth(beats, np.array(snapped))
    low = librosa.onset.onset_strength(y=y, sr=sr, hop_length=FINE_HOP, fmax=150)
    at = np.clip(((beats - off) * sr / FINE_HOP).round().astype(int), 0, len(low) - 1)
    inside = (beats >= start - 0.01) & (beats <= end)
    idx = np.flatnonzero(inside)
    phase = int(np.argmax([low[at[idx[p::4]]].mean() if len(idx[p::4]) else 0 for p in range(4)])) if len(idx) >= 4 else 0
    ibi = np.diff(beats[inside])
    spread = float(np.std(ibi) / np.median(ibi)) if len(ibi) > 2 else 1.0
    shift = studio.stem_lag(song_id) if src == drums_file else 0.0  # on the Record's own timeline (D60)
    beats = beats - shift
    return {"beats": [round(float(b), 4) for b in beats[inside]],
            "steady": bool(spread <= STEADY and np.mean(np.array(snapped)[inside]) >= 0.6),
            "spread": round(spread, 3),
            "downbeats": [round(float(b), 4) for b in beats[idx[phase::4]]],
            "snapped": round(float(np.mean(np.array(snapped)[inside])), 3),
            "source": "drums" if src == drums_file else "song", "stem_lag": shift}


def main(argv):
    if len(argv) >= 3 and argv[1] == "overview":
        overview(argv[2])
    elif len(argv) >= 5 and argv[1] == "bars":
        bars(argv[2], secs(argv[3]), secs(argv[4]))
    elif len(argv) >= 5 and argv[1] == "grid":
        print(json.dumps(grid(argv[2], secs(argv[3]), secs(argv[4]))))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except studio.StudioError as e:
        sys.exit(f"studio_analysis: {e}")
