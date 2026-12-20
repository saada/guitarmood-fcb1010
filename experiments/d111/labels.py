# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D111: a labelled note set from the owner's JP70 DI (~/Music/fcb-rig/di-ref.wav, di-palm-b.wav), for the mini-games'
detection numbers. A note is labelled only where two independent reads agree on its pitch class: coach.py's whole-file
CQT pitch (D59, the after-pass scorer's) and a settled YIN read (60 ms to 300 ms into the note, the tuner's 0.15
threshold, D98), with at least 120 ms to the next onset. -> di-labels.csv (file, t, midi, pc, gap_s, kept)."""
import csv
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import coach  # noqa: E402
import live_judge as lj  # noqa: E402

DIS = [Path.home() / "Music/fcb-rig/di-ref.wav", Path.home() / "Music/fcb-rig/di-palm-b.wav"]


def main(out):
    rows = []
    for p in DIS:
        x = lj.read_wav(p)
        ref = coach.notes_of(coach.load_audio(p), coach.DI_MIN_GAP)
        ts = list(ref["times"])
        for k, (t, m) in enumerate(zip(ts, ref["midi"])):
            nxt = ts[k + 1] if k + 1 < len(ts) else len(x) / lj.SR
            gap = nxt - t
            a, b = int((t + 0.06) * lj.SR), int((t + min(gap - 0.005, 0.30)) * lj.SR)
            settled = lj.yin_midi(x[a:b], threshold=0.15) if gap >= 0.12 and b - a > int(0.04 * lj.SR) else None
            kept = settled is not None and int(round(settled)) % 12 == int(m) % 12
            rows.append({"file": p.name, "t": round(float(t), 4), "midi": int(m), "pc": int(m) % 12, "gap_s": round(gap, 3),
                         "settled": None if settled is None else round(settled, 2), "kept": int(kept)})
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for name in sorted({r["file"] for r in rows}):
        rr = [r for r in rows if r["file"] == name]
        print(name, "coach notes", len(rr), "labelled", sum(r["kept"] for r in rr))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("di-labels.csv"))
