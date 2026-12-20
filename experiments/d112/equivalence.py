"""D112: rigd's ears (Rust) against the Python live judge's detector and GuitarMood's tuner, on the same
inputs. Run from guitarmood/ (the tuner's package), with librosa for coach's reference onsets:

  cd guitarmood && uv run --with librosa --with soundfile python ../experiments/d112/equivalence.py OUT_DIR

Inputs, all fed in 512-sample blocks to both:
  - the owner's JP70 DI WAVs (di-ref, di-palm-b): onsets and pitch against each other and against coach.notes_of
    (D108's precision/recall within 20 ms), and the tuner's per-hop readings;
  - D108's planted-error set (planted.py: the owner's NOTES tabs of ITNOG unison 1 and As I Am solo, synthesised,
    8 % of attacks each early/late/re-pitched/left out, seeds 1-3): every note's verdict from the Python Judge fed
    Python onsets against the same Judge fed Rust onsets, and both against the truth;
  - the live-pass.jsonl fixture's inputs (make_fixture.py's two planted passes, rng 104);
  - D98's 42 synthetic tuner cases (tuner_bench.py): the first reading after a pluck, both estimators.
Writes eq-onsets.csv, eq-verdicts.csv, eq-tuner-di.csv, eq-tuner-first.csv and equivalence-summary.json to OUT_DIR."""
import csv
import json
import math
import struct
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "guitarmood/tests"))
import live_judge as lj  # noqa: E402
import live_levels  # noqa: E402
import notes  # noqa: E402

RIGD = ROOT / "rig-host/target/release/rigd"
SR = lj.SR
DIS = [Path.home() / "Music/fcb-rig/di-ref.wav", Path.home() / "Music/fcb-rig/di-palm-b.wav"]
SHORTS = Path.home() / "Music/fcb-rig/shorts"
TMP = Path(tempfile.mkdtemp(prefix="d112-eq-"))


def write_f32(path, x):
    x = np.asarray(x, "<f4")
    data = x.tobytes()
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE")
        f.write(b"fmt " + struct.pack("<IHHIIHH", 16, 3, 1, SR, SR * 4, 4, 32))
        f.write(b"data" + struct.pack("<I", len(data)) + data)


def rust(mode, x, *args):
    """rigd ears MODE on x. -> (JSON rows, CPU s)."""
    wav = TMP / f"in-{time.monotonic_ns()}.wav"
    write_f32(wav, x)
    r = subprocess.run([str(RIGD), "ears", mode, str(wav), *map(str, args)], capture_output=True, text=True, check=True)
    wav.unlink()
    return [json.loads(line) for line in r.stdout.splitlines()], json.loads(r.stderr.strip().splitlines()[-1])["cpu_s"]


def py_onsets(x, speed=1.0):
    t0 = time.process_time()
    ons, when = lj.onsets(x, speed)
    return [dict(o, fed=w) for o, w in zip(ons, when)], time.process_time() - t0


def rs_onsets(x, speed=1.0):
    return rust("onsets", x, speed, 512)


def compare_onsets(name, a, b, rows):
    """Python onsets a, Rust onsets b: pairs by nearest index within 1 hop."""
    bi = np.array([o["i"] for o in b]) if b else np.zeros(0, int)
    used, pairs = set(), []
    for o in a:
        if not len(bi):
            break
        k = int(np.argmin(np.abs(bi - o["i"])))
        if abs(bi[k] - o["i"]) <= 256 and k not in used:
            used.add(k)
            pairs.append((o, b[k]))
    same_i = sum(1 for p, r in pairs if p["i"] == r["i"])
    same_fed = sum(1 for p, r in pairs if p["fed"] == r["fed"])
    both = [(p["midi"], r["midi"]) for p, r in pairs if p["midi"] is not None and r["midi"] is not None]
    read_same = sum(1 for p, r in pairs if (p["midi"] is None) == (r["midi"] is None))
    pc = sum(1 for p, r in both if round(p) % 12 == round(r) % 12)
    dm = [abs(p - r) for p, r in both]
    row = {"input": name, "python": len(a), "rust": len(b), "paired": len(pairs), "same_index": same_i, "same_decided_at": same_fed,
           "read_agrees": read_same, "both_read": len(both), "pitch_class_agrees": pc,
           "max_abs_midi_diff": round(max(dm), 4) if dm else None,
           "max_abs_db_diff": round(max((abs(p["db"] - r["db"]) for p, r in pairs), default=0), 3),
           "max_abs_env_diff": round(max((abs(p["env"] - r["env"]) for p, r in pairs), default=0), 3),
           # D111's games keep only onsets at or over -45 dBFS (POCKET_MIN_DB, NEW_FLOOR_DB): the same ones on both?
           "over_45dbfs_python": sum(1 for o in a if o["db"] >= -45.0), "over_45dbfs_rust": sum(1 for o in b if o["db"] >= -45.0),
           "over_45dbfs_same_index": len({o["i"] for o in a if o["db"] >= -45.0} & {o["i"] for o in b if o["db"] >= -45.0})}
    rows.append(row)
    print(json.dumps(row), flush=True)
    return row


def replay_with(ons, n, tab, lo, hi, cue, speed, lat, pitch="tab", block=512):
    """live_judge.replay with the onsets given ({i, midi, db, fed}): the Judge alone, so the detector is the only difference."""
    j = lj.Judge(tab, lo, hi, pitch=pitch)
    by = defaultdict(list)
    for o in ons:
        by[o["fed"]].append(o)
    ev = []
    for s in range(0, n, block):
        e = min(n, s + block)
        for o in by.get(e, ()):
            ev += j.onset(cue + o["i"] / SR * speed + lat, o["midi"], e / SR, o["db"], o["i"] / SR)
        ev += j.advance(cue + (e - int((lj.PITCH_Z + 0.08) * SR)) / SR * speed + lat, e / SR)
    ev += j.finish(n / SR)
    return {e["id"]: e for k, e in ev if k == "noteJudged"}, j


def verdict_rows(set_name, x, tab, lo, hi, cue, speed, lat, truth, out, pitch="tab"):
    po, pcpu = py_onsets(x, speed)
    ro, rcpu = rs_onsets(x, speed)
    vp, jp = replay_with(po, len(x), tab, lo, hi, cue, speed, lat, pitch)
    vr, jr = replay_with(ro, len(x), tab, lo, hi, cue, speed, lat, pitch)
    ref, _ = lj.replay(x, tab, lo, hi, cue, speed, lat, pitch=pitch)  # the shipped replay: replay_with must equal it
    ref = {e["id"]: e for k, e in ref if k == "noteJudged"}
    assert {k: e["verdict"] for k, e in ref.items()} == {k: e["verdict"] for k, e in vp.items()}, set_name
    for n in tab:
        a, b = vp.get(n["id"]), vr.get(n["id"])
        out.append({"set": set_name, "id": n["id"], "t": n["t"], "truth": truth.get(n["id"], ""),
                    "python": a["verdict"] if a else "", "rust": b["verdict"] if b else "",
                    "python_dt_ms": a["dt_ms"] if a else "", "rust_dt_ms": b["dt_ms"] if b else ""})
    return po, ro, pcpu, rcpu, jp.stats(), jr.stats()


def planted_sets(onset_rows, vrows, cpu):
    import re
    for sid in ("itnog-unison-1", "as-i-am-solo"):
        sec = json.loads((SHORTS / "sections" / f"{sid}.json").read_text())
        cue, first, end = float(sec["cue"]), float(sec["first_note"]), float(sec["end"])
        part = "top" if re.search(r"\b(solo|lead)", sec["name"], re.I) else "all"
        tab = [n for n in notes.section_notes(sec, part=part)["notes"] if n["string"]]
        atk = lj.attacks_of(tab)
        for seed in (1, 2, 3):  # planted.py, verbatim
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
            x = notes.synth(play, cue, end + 0.5)
            name = f"planted:{sid}:{seed}"
            po, ro, pc, rc, _, _ = verdict_rows(name, x, tab, first, end, cue, 1.0, -0.010, truth, vrows)
            compare_onsets(name, po, ro, onset_rows)
            cpu.append((name, len(x) / SR, pc, rc))
            # onsets only (an AUTO tab), as planted.py's second judge
            verdict_rows(name + ":onsets-only", x, tab, first, end, cue, 1.0, -0.010, truth, vrows, pitch="off")


def fixture_sets(onset_rows, vrows, cpu):
    """make_fixture.py's two passes (the live-pass.jsonl highway fixture), regenerated with its rng."""
    sec = json.loads((SHORTS / "sections/itnog-unison-1.json").read_text())
    first = float(sec["first_note"])
    tab = [n for n in notes.section_notes(sec)["notes"] if n["string"] and first <= n["t"] < first + 7.0]
    lo, hi = first, first + 7.0
    a = lo - 1.0
    rng = np.random.default_rng(104)
    recorded = [json.loads(line) for line in (ROOT / "guitarmood/tests/fixtures/live-pass.jsonl").read_text().splitlines()]
    for p, n_err in ((1, 3), (2, 1)):
        ids = [n["id"] for n in tab]
        pick = rng.choice(len(ids), size=4 * n_err, replace=False)
        early, late, wrong, drop = (set(ids[i] for i in pick[k * n_err:(k + 1) * n_err]) for k in range(4))
        play = [{**n, "t": n["t"] - a + (-0.045 if n["id"] in early else 0.045 if n["id"] in late else 0.0),
                 "midi": n["midi"] + (2 if n["id"] in wrong else 0)} for n in tab if n["id"] not in drop]
        truth = {n["id"]: "miss" if n["id"] in drop else "early" if n["id"] in early else "late" if n["id"] in late
                 else "wrong" if n["id"] in wrong else "hit" for n in tab}
        x = notes.synth(play, 0.0, hi - a)
        name = f"fixture:pass{p}"
        po, ro, pc, rc, _, _ = verdict_rows(name, x, tab, lo, hi, a, 1.0, -0.010, truth, vrows)
        compare_onsets(name, po, ro, onset_rows)
        cpu.append((name, len(x) / SR, pc, rc))
        rec = {e["data"]["id"]: e["data"]["verdict"] for e in recorded if e["kind"] == "noteJudged" and e["data"]["pass"] == p}
        mine = {r["id"]: r["python"] for r in vrows if r["set"] == name}
        print(f"{name}: the fixture's recorded verdicts reproduced by Python: {sum(rec[k] == mine.get(k) for k in rec)}/{len(rec)}")


def di_sets(onset_rows, cpu, summary):
    import coach
    pr = []
    for p in DIS:
        x = lj.read_wav(p)
        for speed in (1.0, 0.5):
            po, pc = py_onsets(x, speed)
            ro, rc = rs_onsets(x, speed)
            compare_onsets(f"{p.name}@{speed}", po, ro, onset_rows)
            if speed == 1.0:
                cpu.append((p.name, len(x) / SR, pc, rc))
                y = coach.load_audio(str(p))
                ref = coach.notes_of(y, coach.DI_MIN_GAP)
                ct = ref["times"]
                for who, ons in (("python", po), ("rust", ro)):
                    lt = np.array([o["i"] / SR for o in ons])
                    pairs = coach.match(ct, lt, tol=0.02)
                    dt = np.array([lt[j] - ct[i] for i, j in pairs])
                    cls = [(ref["midi"][i], ons[j]["midi"]) for i, j in pairs]
                    read = [(a, b) for a, b in cls if b is not None]
                    dec = [(o["fed"] - o["i"]) / SR * 1000 for o in ons]
                    pr.append({"file": p.name, "detector": who, "coach_onsets": len(ct), "onsets": len(lt), "matched": len(pairs),
                               "precision": round(len(pairs) / max(1, len(lt)), 3), "recall": round(len(pairs) / max(1, len(ct)), 3),
                               "median_dt_ms": round(float(np.median(dt)) * 1000, 2) if len(dt) else None,
                               "pitch_class_agrees_with_coach": round(float(np.mean([a % 12 == round(b) % 12 for a, b in read])), 3) if read else None,
                               "read_share": round(len(read) / max(1, len(cls)), 3),
                               "decide_ms_median": round(float(np.median(dec)), 1), "decide_ms_p95": round(float(np.percentile(dec, 95)), 1)})
                    print(json.dumps(pr[-1]), flush=True)
    summary["onsets_vs_coach"] = pr
    return pr


def tuner_sets(summary, out):
    from guitarmood import tuner as T
    rows, first = [], []
    for p in DIS:
        x = lj.read_wav(p)
        t0 = time.process_time()
        py = T.Estimator().feed(np.asarray(x, np.float64))
        pcpu = time.process_time() - t0
        rs, rcpu = rust("tuner", x)
        n = min(len(py), len(rs))
        both = [(a[0], b["hz"]) for a, b in zip(py[:n], rs[:n]) if a[0] and b["hz"]]
        d = [abs(1200 * math.log2(b / a)) for a, b in both]
        pitched_same = sum(1 for a, b in zip(py[:n], rs[:n]) if bool(a[0]) == bool(b["hz"]))
        notes_same = sum(1 for a, b in both if round(69 + 12 * math.log2(a / 440)) == round(69 + 12 * math.log2(b / 440)))
        rows.append({"input": p.name, "hops_python": len(py), "hops_rust": len(rs), "pitched_agrees": pitched_same,
                     "both_pitched": len(both), "same_note": notes_same,
                     "abs_cents_median": round(float(np.median(d)), 6) if d else None,
                     "abs_cents_max": round(float(max(d)), 4) if d else None,
                     "abs_db_max": round(max(abs(a[1] - b["db"]) for a, b in zip(py[:n], rs[:n])), 6),
                     "cpu_s_per_audio_s_python": round(pcpu / (len(x) / SR), 4), "cpu_s_per_audio_s_rust": round(rcpu / (len(x) / SR), 4)})
        print(json.dumps(rows[-1]), flush=True)
    sys.path.insert(0, str(ROOT / "guitarmood/tests"))
    from test_tuner import string_tone
    for name, hz in [("B1", 61.735), ("E2", 82.407), ("A2", 110.0), ("D3", 146.83), ("G3", 196.0), ("B3", 246.94), ("E4", 329.63)]:
        for detune in (0.0, -7.3, 12.0):
            for inh in (0.0, 2e-4):
                f = hz * 2 ** (detune / 1200)
                x = np.concatenate([np.random.default_rng(1).normal(0, 1e-4, SR // 2), string_tone(f, seconds=2.5, inharmonic=inh)])
                onset = SR // 2
                py = T.Estimator().feed(x)
                rs, _ = rust("tuner", x.astype(np.float32))
                res = {}
                for who, seq in (("python", [(h, lv) for h, lv in py]), ("rust", [(r["hz"], r["db"]) for r in rs])):
                    tu = T.Tuner(lambda r: None, a4=440.0)
                    fr = None
                    for k, (h, lv) in enumerate(seq):
                        te = (k + 1) * T.HOP
                        r = tu.reading(h, lv, te / SR)
                        if te > onset and r.get("pitched"):
                            fr = (round((te - onset) / SR * 1000, 1), r.get("note"))
                            break
                    res[who] = fr
                first.append({"string": name, "detune": detune, "inharmonic": inh,
                              "python_first_ms": res["python"][0], "rust_first_ms": res["rust"][0],
                              "python_note": res["python"][1], "rust_note": res["rust"][1]})
    with open(out / "eq-tuner-first.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(first[0]))
        w.writeheader()
        w.writerows(first)
    with open(out / "eq-tuner-di.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    pf, rf = [r["python_first_ms"] for r in first], [r["rust_first_ms"] for r in first]
    summary["tuner_first_reading_ms"] = {"python_median": float(np.median(pf)), "python_max": max(pf), "rust_median": float(np.median(rf)),
                                         "rust_max": max(rf), "cases": len(first), "same_ms": sum(a == b for a, b in zip(pf, rf)),
                                         "same_note": sum(r["python_note"] == r["rust_note"] for r in first)}
    summary["tuner_di"] = rows
    print(json.dumps(summary["tuner_first_reading_ms"]), flush=True)


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    onset_rows, vrows, cpu, summary = [], [], [], {"rigd": str(RIGD)}
    di_sets(onset_rows, cpu, summary)
    planted_sets(onset_rows, vrows, cpu)
    fixture_sets(onset_rows, vrows, cpu)
    tuner_sets(summary, out)
    with open(out / "eq-onsets.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(onset_rows[0]))
        w.writeheader()
        w.writerows(onset_rows)
    with open(out / "eq-verdicts.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(vrows[0]))
        w.writeheader()
        w.writerows(vrows)
    agg = {}
    for group, sel in (("planted", lambda r: r["set"].startswith("planted") and not r["set"].endswith("onsets-only")),
                       ("planted_onsets_only", lambda r: r["set"].endswith("onsets-only")),
                       ("fixture", lambda r: r["set"].startswith("fixture"))):
        rs = [r for r in vrows if sel(r)]
        tr = [r for r in rs if r["truth"]]
        agg[group] = {"notes": len(rs), "verdict_agrees": sum(r["python"] == r["rust"] for r in rs),
                      "agree_share": round(sum(r["python"] == r["rust"] for r in rs) / max(1, len(rs)), 4),
                      "dt_equal": sum(r["python_dt_ms"] == r["rust_dt_ms"] for r in rs),
                      "python_right_vs_truth": round(sum(r["python"] == r["truth"] for r in tr) / max(1, len(tr)), 4),
                      "rust_right_vs_truth": round(sum(r["rust"] == r["truth"] for r in tr) / max(1, len(tr)), 4),
                      "disagreements": Counter(f"{r['python']}->{r['rust']}" for r in rs if r["python"] != r["rust"])}
    summary["verdicts"] = agg
    summary["onsets"] = {"inputs": len(onset_rows), "python": sum(r["python"] for r in onset_rows), "rust": sum(r["rust"] for r in onset_rows),
                         "paired": sum(r["paired"] for r in onset_rows), "same_index": sum(r["same_index"] for r in onset_rows),
                         "same_decided_at": sum(r["same_decided_at"] for r in onset_rows),
                         "both_read": sum(r["both_read"] for r in onset_rows), "pitch_class_agrees": sum(r["pitch_class_agrees"] for r in onset_rows),
                         "read_agrees": sum(r["read_agrees"] for r in onset_rows),
                         "over_45dbfs_python": sum(r["over_45dbfs_python"] for r in onset_rows),
                         "over_45dbfs_rust": sum(r["over_45dbfs_rust"] for r in onset_rows),
                         "over_45dbfs_same_index": sum(r["over_45dbfs_same_index"] for r in onset_rows)}
    summary["cpu_s_per_audio_s"] = {"python": round(sum(c[2] for c in cpu) / sum(c[1] for c in cpu), 4),
                                    "rust": round(sum(c[3] for c in cpu) / sum(c[1] for c in cpu), 4), "audio_s": round(sum(c[1] for c in cpu), 1)}
    (out / "equivalence-summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k not in ("tuner_di", "onsets_vs_coach")}, indent=1))


if __name__ == "__main__":
    main()
