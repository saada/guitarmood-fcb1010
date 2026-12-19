# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""The live judge against the after-pass scorer on the owner's real passes (DI WAVs kept in
shorts/passes/, read only). For each pass: coach.py scores it as Practice does (free latency search,
today's rule), its marks go onto the NOTES tab (pass_marks.tab_marks, D78), and the same DI is
judged live, block by block (live_judge.replay) at three latencies:
  coach  = the latency coach.py found for this pass (isolates detection + matching)
  fixed  = one latency for the whole session (the median of the usable passes'): what live mode has
           before it has calibrated
  self   = the live judge's own estimate from the pass (live_judge.estimate_latency)
  coach-onsets = coach's latency, judged on onsets only (how an auto-transcribed tab is judged)
Writes per-pass rows (passes.csv) and per-note pairs (notes.csv) into the folder given."""
import csv, json, re, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import coach, live_judge as lj, notes, pass_marks, weak_spots

SHORTS = Path.home() / "Music/fcb-rig/shorts"
MAP = {"in-the-name-of-god-unison-part-1": "itnog-unison-1", "as-i-am-solo": "as-i-am-solo"}
LIVE2MARK = {"hit": "hit", "early": "early", "late": "late", "wrong": "wrong", "miss": "missed"}


def passes():
    log = [json.loads(l) for l in (SHORTS / "practice-log.jsonl").open()]
    out = []
    for folder, sid in MAP.items():
        sec = json.loads((SHORTS / "sections" / f"{sid}.json").read_text())
        for wav in sorted((SHORTS / "passes" / folder).glob("*.wav")):
            st = wav.stem
            stamp = f"{st[:4]}-{st[4:6]}-{st[6:8]}T{st[9:11]}:{st[11:13]}:{st[13:15]}"
            e = next((e for e in log if e.get("pass") == st), None) or \
                next((e for e in log if e["key"].endswith(f"{sec['cue']:.3f}|{sec['end']:.3f}") and stamp <= e["t"] <= stamp[:-2] + "59" and e["t"][:16] in (stamp[:16], ) ), None) or \
                min((e for e in log if e["key"].endswith(f"{sec['cue']:.3f}|{sec['end']:.3f}") and e["t"] >= stamp), key=lambda e: e["t"], default=None)
            if e is None:
                continue
            out.append((wav, sec, float(e["speed"])))
    return out


def tab_for(sec):
    part = "top" if re.search(r"\b(solo|lead)", sec.get("name", ""), re.I) else "all"
    sn = notes.section_notes(sec, part=part)
    return [n for n in sn["notes"] if n["string"]]


def live_marks(x, tab, sec, speed, lat, pitch="tab"):
    t0 = time.process_time()
    ev, j = lj.replay(x, tab, float(sec["first_note"]), float(sec["end"]), float(sec["cue"]), speed, lat, pitch=pitch)
    cpu = time.process_time() - t0
    v = {e["id"]: e["verdict"] for k, e in ev if k == "noteJudged"}
    n_j = sum(1 for k, _ in ev if k == "noteJudged")
    return v, j.stats(), cpu, n_j


def main(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows, pairs, done = [], [], []
    for wav, sec, speed in passes():
        r = coach.score(wav, sec, speed, detail=True)
        x = lj.read_wav(wav)
        tab = tab_for(sec)
        rec = weak_spots.pass_notes(r, None, sec)
        after = pass_marks.tab_marks(tab, rec)
        ons, _ = lj.onsets(x, speed)
        song = [(float(sec["cue"]) + o["i"] / lj.SR * speed, o["midi"]) for o in ons]
        atk = lj.attacks_of([n for n in tab if float(sec["first_note"]) <= n["t"] < float(sec["end"])])
        self_lat, self_fit = lj.estimate_latency(atk, song)
        done.append(dict(wav=wav, sec=sec, speed=speed, r=r, x=x, tab=tab, after=after, self_lat=self_lat))
        print(wav.name, r["score"], r["latency_ms"], r["pitch_ok"], self_lat, file=sys.stderr)
    usable = [d for d in done if (d["r"].get("pitch_ok") or 0) >= weak_spots.MIN_PITCH_OK]
    fixed = {}
    for sid in {d["sec"]["id"] for d in done}:
        lats = [d["r"]["latency_ms"] for d in usable if d["sec"]["id"] == sid] or \
               [d["r"]["latency_ms"] for d in done if d["sec"]["id"] == sid]
        fixed[sid] = float(np.median(lats)) / 1000
    for d in done:
        r, sec = d["r"], d["sec"]
        lats = {"coach": r["latency_ms"] / 1000, "fixed": fixed[sec["id"]],
                "self": d["self_lat"] if d["self_lat"] is not None else fixed[sec["id"]]}
        lats["coach-onsets"] = lats["coach"]  # the same, judged on onsets only (an auto tab: never "wrong")
        for mode, lat in lats.items():
            v, st, cpu, n_j = live_marks(d["x"], d["tab"], sec, d["speed"], lat, "off" if mode.endswith("onsets") else "tab")
            marked = [(a, LIVE2MARK[v[n["id"]]]) for n, a in zip(d["tab"], d["after"]) if a and n["id"] in v]
            agree = np.mean([a == b for a, b in marked]) if marked else float("nan")
            got = lambda m: m in ("hit", "early", "late")
            agree2 = np.mean([got(a) == got(b) for a, b in marked]) if marked else float("nan")
            heard = lambda m: m != "missed"
            agree_play = np.mean([heard(a) == heard(b) for a, b in marked]) if marked else float("nan")
            rows.append({"pass": d["wav"].stem, "section": sec["id"], "speed": d["speed"], "usable": int(d in usable),
                         "coach_score": r["score"], "coach_pitch_ok": r["pitch_ok"], "coach_latency_ms": r["latency_ms"],
                         "mode": mode, "latency_ms": round(lat * 1000, 1), "tab_notes": len(d["tab"]), "judged": n_j,
                         "marked": len(marked), "agree_exact": round(agree, 3), "agree_got_it": round(agree2, 3),
                         "agree_played": round(agree_play, 3),
                         "live_score": st["score"], "live_accuracy": st["accuracy_pct"],
                         **{f"live_{k}": st[k] for k in ("hit", "early", "late", "wrong", "miss")},
                         "cpu_s_per_audio_s": round(cpu / (len(d["x"]) / lj.SR), 4)})
            for n, a in zip(d["tab"], d["after"]):
                pairs.append({"pass": d["wav"].stem, "mode": mode, "id": n["id"], "t": n["t"], "midi": n["midi"],
                              "after": a or "", "live": LIVE2MARK.get(v.get(n["id"]), "")})
            print(d["wav"].name, mode, rows[-1]["agree_exact"], rows[-1]["agree_got_it"], rows[-1]["live_score"], file=sys.stderr)
    for name, data in (("passes.csv", rows), ("notes.csv", pairs)):
        with (out / name).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)


if __name__ == "__main__":
    main(sys.argv[1])
