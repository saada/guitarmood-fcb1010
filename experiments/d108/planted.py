# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""Planted errors with a known truth: the owner's NOTES tab of a Section played by a synthetic guitar
(notes.synth, Karplus-Strong) with notes moved 40 ms early or late, re-pitched (1 or 2 semitones),
or left out. Judged by the live judge (live_judge.replay) and by the after-pass scorer (coach.py,
with the clean synthesis as its "stem", its free latency search, marks onto the tab by
pass_marks.tab_marks as the NOTES view does). -> truth.csv (truth x live x after per note) and a
summary on stdout."""
import csv, json, re, sys, tempfile
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import coach, live_judge as lj, notes, pass_marks, weak_spots

SHORTS = Path.home() / "Music/fcb-rig/shorts"
SHARE = 0.08
L2M = {"miss": "missed"}


def tab_for(sec):
    part = "top" if re.search(r"\b(solo|lead)", sec["name"], re.I) else "all"
    return [n for n in notes.section_notes(sec, part=part)["notes"] if n["string"]]


def write(path, x):
    import soundfile as sf
    sf.write(str(path), x, lj.SR, subtype="FLOAT")


def main(out_csv, seeds=(1, 2, 3)):
    rows = []
    tmp = Path(tempfile.mkdtemp(prefix="d108-planted-"))
    for sid in ("itnog-unison-1", "as-i-am-solo"):
        sec = json.loads((SHORTS / "sections" / f"{sid}.json").read_text())
        cue, first, end = float(sec["cue"]), float(sec["first_note"]), float(sec["end"])
        tab = tab_for(sec)
        # one attack per chord for the truth: errors move whole attacks
        atk = lj.attacks_of(tab)
        clean = notes.synth(tab, 0.0, end + 0.5)  # a stem is the whole song: coach seeks into it by song time
        stem = tmp / f"{sid}-stem.wav"
        write(stem, clean)
        for seed in seeds:
            rng = np.random.default_rng(seed)
            k = len(atk)
            idx = rng.permutation(k)
            m = int(SHARE * k)
            kind = {}
            for i in idx[:m]: kind[i] = "early"
            for i in idx[m:2 * m]: kind[i] = "late"
            for i in idx[2 * m:3 * m]: kind[i] = "wrong"
            for i in idx[3 * m:4 * m]: kind[i] = "missed"
            play = []
            truth = {}
            for i, a in enumerate(atk):
                kd = kind.get(i, "hit")
                for n in a["notes"]:
                    truth[n["id"]] = kd
                    if kd == "missed":
                        continue
                    dt = -0.040 if kd == "early" else 0.040 if kd == "late" else 0.0
                    dm = int(rng.choice([1, 2])) if kd == "wrong" else 0
                    play.append({**n, "t": n["t"] + dt, "midi": n["midi"] + dm})
            x = notes.synth(play, cue, end + 0.5)
            di = tmp / f"{sid}-{seed}.wav"
            write(di, x)
            ev, j = lj.replay(x, tab, first, end, cue, 1.0, -0.010)
            live = {e["id"]: L2M.get(e["verdict"], e["verdict"]) for kk, e in ev if kk == "noteJudged"}
            ev, _ = lj.replay(x, tab, first, end, cue, 1.0, -0.010, pitch="off")
            onsets_only = {e["id"]: L2M.get(e["verdict"], e["verdict"]) for kk, e in ev if kk == "noteJudged"}
            r = coach.score(di, sec, 1.0, stem_path=stem, stem_lag=0.0, detail=True)
            after = pass_marks.tab_marks(tab, weak_spots.pass_notes(r, None, sec))
            for n, a in zip(tab, after):
                rows.append({"section": sid, "seed": seed, "id": n["id"], "t": n["t"], "midi": n["midi"],
                             "truth": truth[n["id"]], "live": live.get(n["id"], ""),
                             "live_onsets": onsets_only.get(n["id"], ""), "after": a or ""})
            print(sid, seed, "coach", r["score"], r["latency_ms"], "live", j.stats()["score"], file=sys.stderr)
    with open(out_csv, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    labs = ["hit", "early", "late", "wrong", "missed", ""]
    for who in ("live", "live_onsets", "after"):
        for sid in ("itnog-unison-1", "as-i-am-solo"):
            rs = [r for r in rows if r["section"] == sid]
            print(f"\n{who} {sid}: truth \\ {who} {labs}")
            for t in labs[:-1]:
                c = [sum(1 for r in rs if r["truth"] == t and r[who] == l) for l in labs]
                print(f"  {t:7} {c}  recall {c[labs.index(t)] / max(1, sum(c)):.3f}")
            acc = np.mean([r["truth"] == r[who] for r in rs])
            print(f"  exact {acc:.3f}")


if __name__ == "__main__":
    main(sys.argv[1])
