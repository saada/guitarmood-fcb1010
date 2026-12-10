# /// script
# requires-python = ">=3.10,<3.12"
# dependencies = ["basic-pitch[onnx]==0.4.0", "numpy<2", "setuptools<81", "librosa>=0.10", "soundfile"]
# ///
"""D61: can basic-pitch give the note view a Section's notes from its Demucs guitar stem?

No tab exists for these records, so the bench measures agreement, not truth:
  - onsets: basic-pitch note starts (clustered within 30 ms) against coach.notes_of's stem onsets,
    the notes Practice already scores against: precision, recall, F1 within +-50 ms;
  - pitch: at each matched onset, is coach's pitch class among basic-pitch's notes starting there;
  - chroma: each transcription drawn as a chroma roll (a note sounds from its start to its end)
    against the stem's own chroma_cqt, cosine per 46 ms frame where the stem plays, and the same
    for coach's notes (each held to the next onset), and for basic-pitch's roll shifted by half a
    bar's worth of 0.9 s (a wrong-alignment floor: how high the cosine is by chance in one key);
  - seconds to transcribe.

  uv run experiments/d61/transcribe_bench.py OUT.csv
Each Section's stem span is cut to a WAV in $BENCH_TMP (default /tmp) and read by both.
"""
import csv
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
import coach  # noqa: E402

SECTIONS = Path("~/Music/fcb-rig/shorts/sections").expanduser()
STEMS = Path("~/Projects/shorts/records/stems").expanduser()
TMP = Path(os.environ.get("BENCH_TMP", "/tmp"))
SR = 22050
HOP = 1024  # chroma frames: 46 ms
SETTINGS = {  # name: predict() kwargs
    "default": {},
    "guitar": {"onset_threshold": 0.6, "frame_threshold": 0.4, "minimum_note_length": 58,
               "minimum_frequency": 58.0, "maximum_frequency": 1400.0},
    "loose": {"onset_threshold": 0.45, "frame_threshold": 0.3, "minimum_note_length": 40,
              "minimum_frequency": 58.0, "maximum_frequency": 1400.0},
    "looser": {"onset_threshold": 0.35, "frame_threshold": 0.25, "minimum_note_length": 35,
               "minimum_frequency": 58.0, "maximum_frequency": 1400.0},
    "strict": {"onset_threshold": 0.7, "frame_threshold": 0.5, "minimum_note_length": 58,
               "minimum_frequency": 58.0, "maximum_frequency": 1400.0},
}


def clusters(starts, gap=0.03):
    out = []
    for t in sorted(starts):
        if not out or t - out[-1][-1] > gap:
            out.append([t])
        else:
            out[-1].append(t)
    return np.array([c[0] for c in out])


def match(ref, est, tol=0.05):
    used, pairs = set(), []
    for i, r in enumerate(ref):
        d = np.abs(est - r)
        for j in np.argsort(d):
            if d[j] > tol:
                break
            if j not in used:
                used.add(j)
                pairs.append((i, j))
                break
    return pairs


def roll(notes, n_frames):
    """notes: (start, end, midi, weight) -> chroma (12, n_frames)."""
    c = np.zeros((12, n_frames))
    for s, e, m, w in notes:
        a, z = int(s * SR / HOP), max(int(s * SR / HOP) + 1, int(e * SR / HOP))
        c[int(m) % 12, a:min(z, n_frames)] += w
    return c


def cosine(a, b, mask):
    num = (a * b).sum(0)
    den = np.linalg.norm(a, axis=0) * np.linalg.norm(b, axis=0)
    ok = mask & (den > 0)
    return float((num[ok] / den[ok]).mean()) if ok.any() else 0.0, float(ok.sum() / max(1, mask.sum()))


def main(out_csv):
    import librosa
    import soundfile as sf
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import Model, predict
    model = Model(ICASSP_2022_MODEL_PATH)
    rows = []
    for f in sorted(SECTIONS.glob("*.json")):
        s = json.loads(f.read_text())
        song = Path(s["record"]).stem
        stem = STEMS / song / "guitar.flac"
        a = float(s.get("first_note", s["cue"])) + coach.MP3_STEM_LAG
        dur = float(s["end"]) - float(s.get("first_note", s["cue"]))
        y = coach.load_audio(stem, a, dur)
        clip = TMP / f"d61-{f.stem}.wav"
        sf.write(clip, y, coach.SR)
        ref = coach.notes_of(y, coach.MIN_GAP, gate_db=coach.STEM_GATE_DB)
        ch = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=HOP)
        rms = librosa.feature.rms(y=y, frame_length=2048, hop_length=HOP)[0]
        n = min(ch.shape[1], len(rms))
        ch, rms = ch[:, :n], rms[:n]
        playing = 20 * np.log10(rms + 1e-9) > 20 * np.log10(rms.max() + 1e-9) - 30
        coach_notes = [(t, ref["times"][k + 1] if k + 1 < len(ref["times"]) else dur, m, 1.0)
                       for k, (t, m) in enumerate(zip(ref["times"], ref["midi"]))]
        coach_cos, _ = cosine(roll(coach_notes, n), ch, playing)
        for name, kw in SETTINGS.items():
            t0 = time.monotonic()
            _, _, events = predict(str(clip), model, **kw)
            secs = time.monotonic() - t0
            notes = [(float(e[0]), float(e[1]), int(e[2]), float(e[3])) for e in events]
            starts = clusters([x[0] for x in notes])
            pairs = match(ref["times"], starts)
            prec = len(pairs) / max(1, len(starts))
            rec = len(pairs) / max(1, len(ref["times"]))
            f1 = 2 * prec * rec / max(1e-9, prec + rec)
            pitch_ok = []
            for i, j in pairs:
                pcs = {m % 12 for (st, _, m, _) in notes if abs(st - starts[j]) <= 0.03}
                pitch_ok.append(int(ref["midi"][i]) % 12 in pcs)
            r = roll(notes, n)
            bp_cos, cover = cosine(r, ch, playing)
            shift = int(0.9 * SR / HOP)
            floor_cos, _ = cosine(np.roll(r, shift, axis=1), ch, playing)
            poly = float(np.mean([sum(1 for x in notes if abs(x[0] - t) <= 0.03) for t in starts])) if len(starts) else 0
            rows.append({"section": f.stem, "setting": name, "seconds": round(dur, 1), "transcribe_s": round(secs, 1),
                         "coach_onsets": len(ref["times"]), "bp_notes": len(notes), "bp_onsets": len(starts),
                         "notes_per_onset": round(poly, 2), "precision": round(prec, 3), "recall": round(rec, 3),
                         "f1": round(f1, 3), "pitch_class_agree": round(float(np.mean(pitch_ok)) if pitch_ok else 0, 3),
                         "chroma_cos_bp": round(bp_cos, 3), "chroma_cos_coach": round(coach_cos, 3),
                         "chroma_cos_shifted": round(floor_cos, 3), "frames_covered": round(cover, 3)})
            print(json.dumps(rows[-1]), flush=True)
        clip.unlink()
    with open(out_csv, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1])
