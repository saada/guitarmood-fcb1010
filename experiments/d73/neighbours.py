# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D73: the matching's choice. On a real DI ~190 onsets a pass are not attacks (note endings, ringing, the
pick touching the string: D65), and the matching pairs each expected note with the nearest DI onset in
+-60 ms whatever its pitch. For every hit, at the latency coach gave the pass (hits.csv): the matched onset's
pitch verdict, and whether another DI onset within +-60 ms of the expected note reads the right class (and
is free, or matched elsewhere). Reads the owner's DIs read-only.

  OMP_NUM_THREADS=1 chrt -i 0 nice -n 19 uv run experiments/d73/neighbours.py -> experiments/d73/neighbours.csv
"""
import csv
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
sys.path.insert(0, str(HERE))
import coach  # noqa: E402
import hits as H  # noqa: E402
import practice  # noqa: E402


def notes_both(s, wav, speed):
    a = max(0.0, s["first_note"] - 1.0)
    stem = coach.load_audio(H.STEMS / H.SONG / "guitar.flac", offset=a + coach.MP3_STEM_LAG,
                            duration=s["end"] + 1.0 - a)
    ref = coach.notes_of(stem, coach.MIN_GAP, gate_db=coach.STEM_GATE_DB)
    play = coach.notes_of(coach.load_audio(wav), coach.DI_MIN_GAP / speed)
    return ref, ref["times"] + a, play


def main():
    s = practice.load_section(H.SHORTS / "sections" / f"{H.SEC}.json")
    lat = {r["pass"]: float(r["latency_ms"]) / 1000 for r in csv.DictReader(open(HERE / "hits.csv"))}
    rows = []
    for pid, wav, speed in H.passes():
        ref, ref_t, play = notes_both(s, wav, speed)
        play_t = s["cue"] + play["times"] * speed + lat[pid]
        rsel = (ref_t >= s["first_note"]) & (ref_t <= s["end"])
        psel = (play_t >= s["first_note"] - coach.TOL) & (play_t <= s["end"] + coach.TOL)
        rt, pt = ref_t[rsel], play_t[psel]
        rm, rc, pm, pc_ = ref["midi"][rsel], ref["chroma"][rsel], play["midi"][psel], play["chroma"][psel]
        pairs = coach.match(rt, pt)
        used = {j: i for i, j in pairs}

        def ok(i, j):
            return bool(pm[j] % 12 == rm[i] % 12 or rc[i][pm[j] % 12] >= coach.PITCH_SHARE)
        for i, j in pairs:
            near = [k for k in np.flatnonzero(np.abs(pt - rt[i]) <= coach.TOL) if k != j]
            right_free = [k for k in near if k not in used and ok(i, k)]
            right_taken = [k for k in near if k in used and ok(i, k)]
            rows.append({"pass": pid, "t": round(float(rt[i]), 3), "midi": int(rm[i]), "ok": int(ok(i, j)),
                         "ms": round(float(pt[j] - rt[i]) * 1000, 1), "near_onsets": len(near),
                         "right_free": len(right_free), "right_taken": len(right_taken),
                         "right_free_ms": round(float(pt[right_free[0]] - rt[i]) * 1000, 1) if right_free else "",
                         # polyphony: how loud the expected class is in the DI's own chroma (1 = its loudest class),
                         # and, as chance, a class 1, 2 or 5 semitones off it
                         "di_share_expected": round(float(pc_[j][rm[i] % 12]), 2),
                         "di_share_off1": round(float(pc_[j][(rm[i] + 1) % 12]), 2),
                         "di_share_off2": round(float(pc_[j][(rm[i] + 2) % 12]), 2),
                         "di_share_off5": round(float(pc_[j][(rm[i] + 5) % 12]), 2)})
        print(pid, len(pairs), flush=True)
    with open(HERE / "neighbours.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    wrong = [r for r in rows if not r["ok"]]
    print(f"hits {len(rows)}, wrong {len(wrong)} ({len(wrong) / len(rows):.3f})")
    print(f"  wrong with another onset in +-60 ms: {sum(r['near_onsets'] > 0 for r in wrong)}")
    print(f"  ... one that reads right and is unmatched: {sum(r['right_free'] > 0 for r in wrong)}")
    print(f"  ... one that reads right but is another note's hit: {sum(r['right_taken'] > 0 and not r['right_free'] for r in wrong)}")
    right = [r for r in rows if r["ok"]]
    for k in ("di_share_expected", "di_share_off1", "di_share_off2", "di_share_off5"):
        print(f"  wrong hits whose DI chroma has {k[9:]} at >= 0.8 of its loudest class: "
              f"{sum(r[k] >= 0.8 for r in wrong)} ({sum(r[k] >= 0.8 for r in wrong) / len(wrong):.3f}),"
              f" >= 0.5: {sum(r[k] >= 0.5 for r in wrong) / len(wrong):.3f}")
    print(f"  (right hits with another onset in +-60 ms: {sum(r['near_onsets'] > 0 for r in right)} of {len(right)})")


if __name__ == "__main__":
    main()
