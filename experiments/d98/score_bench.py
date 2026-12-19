"""D98: a pass's score, the one-shot way (coach.py per pass, D66) against the warm worker, on the owner's
real passes (In the Name of God unison part 1, 50 s each), run as Practice runs them: quiet (idle class,
nice 19, one math thread). Per pass: wall seconds and the score; per batch: the CPU seconds of every
process it started (children's rusage, the worker's included once it's closed and reaped).
  cd <checkout> && guitarmood/.venv/bin/python experiments/d98/score_bench.py OUT.csv N ROUNDS"""
import csv, glob, json, os, sys, time
sys.path.insert(0, os.getcwd())
import practice_coach as pc


def cpu_children():
    r = os.times()
    return r.children_user + r.children_system


sec = json.load(open(os.path.expanduser("~/Music/fcb-rig/shorts/sections/itnog-unison-1.json")))
passes = sorted(glob.glob(os.path.expanduser("~/Music/fcb-rig/shorts/passes/in-the-name-of-god-unison-part-1/*.wav")))[-int(sys.argv[2]):]
rows = []
for rnd in range(int(sys.argv[3])):
    for way in ("oneshot", "warm"):
        w = pc.ScoreWorker() if way == "warm" else None
        c0 = cpu_children()
        for i, wav in enumerate(passes):
            t = time.perf_counter()
            r = w.score(wav, sec, 1.0) if w else pc.oneshot_scorer(wav, sec, 1.0)
            rows.append({"round": rnd, "way": way, "pass": i, "wav": os.path.basename(wav), "wall_s": round(time.perf_counter() - t, 3),
                         "score": r["score"], "latency_ms": r["latency_ms"], "batch_cpu_s": "", "load1": round(os.getloadavg()[0], 2)})
            print(rows[-1], flush=True)
        if w:
            w.close()
        rows[-1]["batch_cpu_s"] = round(cpu_children() - c0, 2)
w = csv.DictWriter(open(sys.argv[1], "w", newline=""), fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
