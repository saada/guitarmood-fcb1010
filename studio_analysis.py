# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""What's where in a song, for finding a Section (the studio's Claude job runs this; so can anyone).

  uv run studio_analysis.py overview ID          tempo, bar grid, and the song's segments with
                                                 the level of the song and of its guitar, vocals
                                                 and drums stems in each (dB, 0 = the song's loudest)
  uv run studio_analysis.py bars ID FROM TO      bar by bar between two times (m:ss or seconds)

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


def main(argv):
    if len(argv) >= 3 and argv[1] == "overview":
        overview(argv[2])
    elif len(argv) >= 5 and argv[1] == "bars":
        bars(argv[2], secs(argv[3]), secs(argv[4]))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except studio.StudioError as e:
        sys.exit(f"studio_analysis: {e}")
