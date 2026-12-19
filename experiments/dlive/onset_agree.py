# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""Live onsets and pitch against coach.py's on the same DI (whole-file analysis): precision/recall
within 20 ms, the median offset, and pitch-class agreement on the pairs. -> CSV rows on stdout."""
import sys, json, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import coach, live_judge as lj

def main(paths, speed=1.0):
    print("file,seconds,coach_onsets,live_onsets,matched,precision,recall,median_dt_ms,p90_abs_dt_ms,pitch_pairs,class_agree,octave_agree,live_unread,cpu_s_per_audio_s,decide_ms_median,decide_ms_p95")
    for p in paths:
        x48 = lj.read_wav(p)
        y = coach.load_audio(p)
        ref = coach.notes_of(y, coach.DI_MIN_GAP / speed)
        t0 = time.process_time()
        ons, when = lj.onsets(x48, speed)
        cpu = time.process_time() - t0
        lt = np.array([o["i"] / lj.SR for o in ons])
        dec = np.array([(w - o["i"]) / lj.SR * 1000 for o, w in zip(ons, when)])
        ct = ref["times"]
        pairs = coach.match(ct, lt, tol=0.02)
        dt = np.array([lt[j] - ct[i] for i, j in pairs])
        cls = [(ref["midi"][i], ons[j]["midi"]) for i, j in pairs]
        read = [(a, b) for a, b in cls if b is not None]
        agree = np.mean([a % 12 == round(b) % 12 for a, b in read]) if read else float("nan")
        octv = np.mean([a == round(b) for a, b in read]) if read else float("nan")
        unread = 1 - len(read) / max(1, len(cls))
        dur = len(x48) / lj.SR
        print(f"{Path(p).name},{dur:.1f},{len(ct)},{len(lt)},{len(pairs)},{len(pairs)/max(1,len(lt)):.3f},{len(pairs)/max(1,len(ct)):.3f},"
              f"{np.median(dt)*1000 if len(dt) else float('nan'):.1f},{np.percentile(np.abs(dt),90)*1000 if len(dt) else float('nan'):.1f},"
              f"{len(cls)},{agree:.3f},{octv:.3f},{unread:.3f},{cpu/dur:.4f},{np.median(dec):.1f},{np.percentile(dec,95):.1f}")

if __name__ == "__main__":
    args = sys.argv[1:]
    sp = 1.0
    if args and args[0].startswith("--speed="):
        sp = float(args.pop(0).split("=")[1])
    main(args, sp)
