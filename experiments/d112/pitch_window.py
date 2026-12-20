"""D112 probe: what's left of pluck -> verdict is the detector's own wait for its pitch window (YIN on 10-70 ms after
the onset, D108). How much would a shorter window cost? live_judge's detector with PITCH_Z = 35..70 ms on the JP70 DI
(pitch class against coach.notes_of and against the 70 ms read; how many onsets read at all; decision delay) and on
D108's planted set (verdicts right against the truth). Offline, nothing shipped changes.

  cd guitarmood && uv run --with librosa --with soundfile python ../experiments/d112/pitch_window.py OUT.csv"""
import csv
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import coach  # noqa: E402
import live_judge as lj  # noqa: E402
import notes  # noqa: E402

DIS = [Path.home() / "Music/fcb-rig/di-ref.wav", Path.home() / "Music/fcb-rig/di-palm-b.wav"]
SHORTS = Path.home() / "Music/fcb-rig/shorts"
WINDOWS = (0.035, 0.045, 0.055, 0.070)


def planted():
    """D108's planted set (planted.py, seeds 1-3): (x, tab, first, end, cue, truth)."""
    for sid in ("itnog-unison-1", "as-i-am-solo"):
        sec = json.loads((SHORTS / "sections" / f"{sid}.json").read_text())
        cue, first, end = float(sec["cue"]), float(sec["first_note"]), float(sec["end"])
        part = "top" if re.search(r"\b(solo|lead)", sec["name"], re.I) else "all"
        tab = [n for n in notes.section_notes(sec, part=part)["notes"] if n["string"]]
        atk = lj.attacks_of(tab)
        for seed in (1, 2, 3):
            rng = np.random.default_rng(seed)
            k = len(atk)
            idx = rng.permutation(k)
            m = int(0.08 * k)
            kind = {}
            for i in idx[:m]: kind[i] = "early"  # noqa: E701
            for i in idx[m:2 * m]: kind[i] = "late"  # noqa: E701
            for i in idx[2 * m:3 * m]: kind[i] = "wrong"  # noqa: E701
            for i in idx[3 * m:4 * m]: kind[i] = "miss"  # noqa: E701
            play, truth = [], {}
            for i, a in enumerate(atk):
                kd = kind.get(i, "hit")
                for n in a["notes"]:
                    truth[n["id"]] = kd
                    if kd == "miss":
                        continue
                    dt = -0.040 if kd == "early" else 0.040 if kd == "late" else 0.0
                    dm = int(rng.choice([1, 2])) if kd == "wrong" else 0
                    play.append({**n, "t": n["t"] + dt, "midi": n["midi"] + dm})
            yield notes.synth(play, cue, end + 0.5), tab, first, end, cue, truth


def main(out):
    sets = list(planted())
    di = [(p, lj.read_wav(p), coach.notes_of(coach.load_audio(str(p)), coach.DI_MIN_GAP)) for p in DIS]
    base = {}
    rows = []
    for z in sorted(WINDOWS, reverse=True):  # 70 ms first: the reference read
        lj.PITCH_Z = z
        row = {"pitch_window_ms": round(z * 1000)}
        for p, x, ref in di:
            ons, when = lj.onsets(x)
            if z == 0.070:
                base[p.name] = {o["i"]: o["midi"] for o in ons}
            lt = np.array([o["i"] / lj.SR for o in ons])
            pairs = coach.match(ref["times"], lt, tol=0.02)
            read = [(ref["midi"][i], ons[j]["midi"]) for i, j in pairs if ons[j]["midi"] is not None]
            same = [(base[p.name].get(o["i"]), o["midi"]) for o in ons if base[p.name].get(o["i"]) is not None and o["midi"] is not None]
            k = p.stem
            row[f"{k}_read_share"] = round(sum(o["midi"] is not None for o in ons) / max(1, len(ons)), 3)
            row[f"{k}_class_vs_coach"] = round(float(np.mean([a % 12 == round(b) % 12 for a, b in read])), 3) if read else None
            row[f"{k}_class_vs_70ms"] = round(float(np.mean([round(a) % 12 == round(b) % 12 for a, b in same])), 3) if same else None
            row[f"{k}_decide_ms_median"] = round(float(np.median([(w - o["i"]) / lj.SR * 1000 for o, w in zip(ons, when)])), 1)
        right = n = 0
        for x, tab, first, end, cue, truth in sets:
            ev, _ = lj.replay(x, tab, first, end, cue, 1.0, -0.010)
            v = {e["id"]: e["verdict"] for k, e in ev if k == "noteJudged"}
            right += sum(v.get(i) == t for i, t in truth.items())
            n += len(truth)
        row["planted_right_vs_truth"] = round(right / n, 4)
        row["planted_notes"] = n
        rows.append(row)
        print(json.dumps(row), flush=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1])
