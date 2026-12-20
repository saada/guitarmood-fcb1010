"""D112: what tab matching costs. The Judge alone, timed on the onsets of D108's planted set (pitch_window.planted):
per onset and per advance. Run from guitarmood/:

  uv run --with librosa --with soundfile python ../experiments/d112/judge_cost.py .. > ../experiments/d112/judge-cost.json"""
import sys, time, json
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[1] + "/experiments/d112")
import numpy as np
import live_judge as lj
import pitch_window as pw
on_t = adv_t = 0.0; n_on = n_adv = 0
for x, tab, first, end, cue, truth in pw.planted():
    ons = []
    det = lj.Detector()
    for s in range(0, len(x), lj.BLOCK):
        e = min(len(x), s + lj.BLOCK)
        ons.append((e, det.feed(s, x[s:e])))
    j = lj.Judge(tab, first, end)
    for e, os_ in ons:
        for o in os_:
            t0 = time.perf_counter(); j.onset(cue + o["i"] / lj.SR - 0.010, o["midi"], e / lj.SR, o["db"], o["i"] / lj.SR); on_t += time.perf_counter() - t0; n_on += 1
        t0 = time.perf_counter(); j.advance(cue + (e - int((lj.PITCH_Z + 0.08) * lj.SR)) / lj.SR - 0.010, e / lj.SR); adv_t += time.perf_counter() - t0; n_adv += 1
print(json.dumps({"onsets": n_on, "us_per_onset": round(on_t / n_on * 1e6, 1), "advances": n_adv, "us_per_advance": round(adv_t / n_adv * 1e6, 1),
                  "judge_cpu_s_per_audio_s": round((on_t + adv_t) / (n_adv * lj.BLOCK / lj.SR), 6)}))
