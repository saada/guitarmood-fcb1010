# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D59 bench: score synthetic passes (synth.py) with coach.py and compare with the truth.

  nice -n 19 uv run experiments/d59/bench.py grid OUTDIR      -> results.csv (the accuracy grid)
  nice -n 19 uv run experiments/d59/bench.py one OUTDIR SOURCE SPEED JITTER_MS ERRORS [TIMBRE]

Reads the owner's stems and Sections read-only; writes WAVs only under OUTDIR (not the repo).
"""

import csv
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import synth  # noqa: E402
import coach  # noqa: E402  (synth put the repo on sys.path)

SECTIONS = Path("~/Music/fcb-rig/shorts/sections").expanduser()
STEMS = Path("~/Projects/shorts/records/stems").expanduser()
LATENCY = 0.137
SOURCES = {  # name -> section id (real) or None (synth)
    "synth": None,
    "itnog-unison-1": "itnog-unison-1",
    "as-i-am-solo": "as-i-am-solo",
    "itnog-main-riff": "itnog-main-riff",
}
FIELDS = ["source", "timbre", "speed", "jitter_ms", "errors", "seed", "true_latency_ms", "latency_ms", "latency_err_ms",
          "latency_conf", "expected_true", "expected", "played_true", "played", "hit_true", "hit", "missed_true", "missed",
          "extra_true", "extra", "mean_true_ms", "mean_ms", "mean_err_ms", "abs_true_ms", "abs_ms", "wrong_hits_true",
          "pitch_ok", "T", "score", "clean", "runtime_s"]

_cache = {}


def source(name, out):
    """-> (notes, section dict, stem path)."""
    if name in _cache:
        return _cache[name]
    if SOURCES[name] is None:
        notes, length = synth.synth_song(seed=0)
        stem = out / "synth-stem.wav"
        if not stem.exists():
            import soundfile as sf
            sf.write(stem, synth.render_stem(notes, length), 44100, subtype="FLOAT")
        sec = {"cue": 2.0, "first_note": 4.0, "end": length - 2.0, "record": str(out / "synth.wav")}
    else:
        sec = json.loads((SECTIONS / f"{SOURCES[name]}.json").read_text())
        stem = STEMS / Path(sec["record"]).stem / "guitar.flac"
        notes = synth.real_notes(stem, sec["first_note"], sec["end"])
    _cache[name] = (notes, sec, stem)
    return _cache[name]


def run(out, name, speed, jitter_ms, errors, seed=0, timbre="pluck", grains=None, latency=LATENCY, bias_ms=0.0, give_latency=False):
    notes, sec, stem = source(name, out)
    y, truth = synth.perform(notes, sec, speed, latency, jitter_ms / 1000, errors, seed=seed, timbre=timbre,
                             grains=grains, bias=bias_ms / 1000)
    di = out / f"di-{name}-{speed}-{jitter_ms}-{int(errors)}-{seed}-{timbre}.wav"
    synth.write(di, y)
    t0 = time.perf_counter()
    r = coach.score(di, sec, speed, stem_path=stem, latency_ms=latency * 1000 if give_latency else None,
                    stem_lag=0.0)  # the truth is in the stem's own time (its transcription), not the mp3's
    dt = time.perf_counter() - t0
    di.unlink()
    me = r["timing"]["mean_ms"]
    return {"source": name, "timbre": timbre, "speed": speed, "jitter_ms": jitter_ms, "errors": int(errors), "seed": seed,
            "true_latency_ms": round(latency * 1000, 1), "latency_ms": r["latency_ms"],
            "latency_err_ms": round(r["latency_ms"] - latency * 1000, 1), "latency_conf": r["latency_confidence"],
            "expected_true": truth["expected"], "expected": r["expected"], "played_true": truth["played"], "played": r["played"],
            "hit_true": truth["hit"], "hit": r["hit"], "missed_true": truth["missed"], "missed": r["missed"],
            "extra_true": truth["extra"], "extra": r["extra"],
            "mean_true_ms": None if truth["mean_ms"] is None else round(truth["mean_ms"], 1), "mean_ms": me,
            "mean_err_ms": None if me is None or truth["mean_ms"] is None else round(me - truth["mean_ms"], 1),
            "abs_true_ms": None if truth["abs_ms"] is None else round(truth["abs_ms"], 1), "abs_ms": r["timing"]["abs_ms"],
            "wrong_hits_true": truth["wrong_hits"], "pitch_ok": r["pitch_ok"], "T": r["parts"]["T"], "score": r["score"], "clean": r["clean"],
            "runtime_s": round(dt, 2)}


def grid(out):
    rows = []
    grains = synth.di_grains()
    plan = []
    for name in SOURCES:
        for speed in (0.5, 0.75, 1.0):
            for jit in (0, 10, 30, 60):
                for err in (False, True):
                    plan.append((name, speed, jit, err, 0, "pluck"))
    for name in ("synth", "itnog-unison-1"):
        for speed in (0.5, 1.0):
            for jit in (10, 30):
                for err in (False, True):
                    plan.append((name, speed, jit, err, 1, "owner-di"))
    with open(out / "results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        for name, speed, jit, err, seed, timbre in plan:
            row = run(out, name, speed, jit, err, seed=seed, timbre=timbre, grains=grains)
            rows.append(row)
            w.writerow(row)
            f.flush()
            print(" ".join(f"{k}={row[k]}" for k in ("source", "timbre", "speed", "jitter_ms", "errors", "latency_err_ms",
                                                     "hit_true", "hit", "extra_true", "extra", "mean_err_ms", "score", "clean")), flush=True)
    return rows


def summary(path):
    """The notebook's tables from a results.csv."""
    rows = list(csv.DictReader(open(path)))
    f = lambda r, k: float(r[k]) if r[k] not in ("", "None") else np.nan  # noqa: E731
    print("source timbre jitter errors | n | lat err mean/max |  hit-true  extra-true (mean, max |d|) | mean_ms err max | abs_ms - true | wrong pitch flagged/true | score | clean")
    keys = sorted({(r["source"], r["timbre"], int(float(r["jitter_ms"])), int(r["errors"])) for r in rows},
                  key=lambda k: (k[1], list(SOURCES).index(k[0]), k[2], k[3]))
    for key in keys:
        g = [r for r in rows if (r["source"], r["timbre"], int(float(r["jitter_ms"])), int(r["errors"])) == key]
        le = np.array([f(r, "latency_err_ms") for r in g])
        dh = np.array([f(r, "hit") - f(r, "hit_true") for r in g])
        de = np.array([f(r, "extra") - f(r, "extra_true") for r in g])
        me = np.array([f(r, "mean_err_ms") for r in g])
        da = np.array([f(r, "abs_ms") - f(r, "abs_true_ms") for r in g])
        sc = np.array([f(r, "score") for r in g])
        cl = sum(r["clean"] == "True" for r in g)
        flagged = sum(round((1 - f(r, "pitch_ok")) * f(r, "hit")) for r in g if r["pitch_ok"] not in ("", "None"))
        wrong = sum(int(r["wrong_hits_true"]) for r in g)
        print(f"{key[0]:15s} {key[1]:8s} {key[2]:3d} {key[3]} | {len(g)} | {np.mean(le):+6.1f} {np.max(np.abs(le)):5.1f} | "
              f"{np.mean(dh):+5.1f} {np.max(np.abs(dh)):4.0f}  {np.mean(de):+5.1f} {np.max(np.abs(de)):4.0f} | "
              f"{np.nanmax(np.abs(me)):5.1f} | {np.nanmean(da):+5.1f} | {flagged:3d}/{wrong:3d} | {np.mean(sc):5.1f} | {cl}/{len(g)}")


def main(argv):
    if argv[1] == "summary":
        summary(argv[2])
        return 0
    out = Path(argv[2])
    out.mkdir(parents=True, exist_ok=True)
    if argv[1] == "grid":
        grid(out)
    elif argv[1] == "bias":  # a player 20 ms late on every note: invisible unless the latency is given
        rows = []
        for name in ("synth", "itnog-unison-1"):
            for speed in (0.5, 1.0):
                for given in (False, True):
                    r = run(out, name, speed, 10, False, bias_ms=20.0, give_latency=given)
                    r["latency_given"] = given
                    rows.append(r)
                    print(name, speed, "given" if given else "estimated", r["latency_ms"], r["mean_true_ms"], r["mean_ms"], flush=True)
        with open(out / "bias.csv", "w", newline="") as f:
            w = csv.DictWriter(f, FIELDS + ["latency_given"])
            w.writeheader()
            w.writerows(rows)
    elif argv[1] == "one":
        timbre = argv[7] if len(argv) > 7 else "pluck"
        grains = synth.di_grains() if timbre == "owner-di" else None
        print(json.dumps(run(out, argv[3], float(argv[4]), float(argv[5]), argv[6] == "1", timbre=timbre, grains=grains), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
