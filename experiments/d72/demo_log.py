"""D72: a SIMULATED practice log for rendering PROGRESS with weeks of data (the owner's real log has one
evening). Not the owner's playing: scores are drawn to rise slowly with noise. Writes a shorts tree:

  python3 experiments/d72/demo_log.py DIR      -> DIR/section.json, DIR/sections/*.json, DIR/practice-log.jsonl
then render with SHORTS_SECTION=DIR/section.json GUITARMOOD_PANEL=progress (AGENTS.md "GuitarMood offscreen").
"""

import json
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

out = Path(sys.argv[1])
(out / "sections").mkdir(parents=True, exist_ok=True)
rnd = random.Random(72)
SECTIONS = [("itnog-unison-1", "In the Name of God unison, part 1", 464.8, 516.6),
            ("itnog-unison-2", "In the Name of God unison, part 2", 510.8, 554.75),
            ("as-i-am-solo", "As I Am solo", 321.0, 368.0)]
rec = "/records/demo.mp3"
for i, (sid, name, cue, end) in enumerate(SECTIONS):
    (out / "sections" / f"{sid}.json").write_text(json.dumps({"name": name, "record": rec, "cue": cue, "end": end, "order": i}))
(out / "section.json").write_text(json.dumps({"name": SECTIONS[0][1], "record": rec, "cue": SECTIONS[0][2],
                                              "end": SECTIONS[0][3], "id": SECTIONS[0][0]}))
today = date.today()
days = sorted({today - timedelta(days=d) for d in (0, 1, 2, 3, 5, 6, 8, 9, 10, 13, 14, 15, 17, 20)})
lines = []
for n, d in enumerate(days):
    t = datetime.combine(d, datetime.min.time()).replace(hour=19, minute=30)
    for sid, name, cue, end in SECTIONS[: 1 + (n % 3 == 0) + (n > 8)]:
        speed = min(1.0, 0.8 + 0.05 * (n // 3))
        for k in range(rnd.randint(4, 9)):
            base = 45 + 1.6 * n - 30 * (speed - 0.8) + rnd.gauss(0, 5)
            hit = min(1.0, 0.8 + 0.01 * n + rnd.gauss(0, 0.03))
            within = min(1.0, 0.55 + 0.015 * n + rnd.gauss(0, 0.04))
            score = round(max(0, min(100, base)), 1)
            clean = hit >= 0.93 and within >= 0.75
            rule = None if n < 2 else 3  # the first days: an older rule, with no recording left
            lines.append({"t": t.strftime("%Y-%m-%dT%H:%M:%S"), "section": sid, "name": name,
                          "key": f"{rec}|{cue:.3f}|{end:.3f}", "speed": speed, "loop": None, "score": score,
                          "clean": clean, "expected": 340, "hit": round(340 * hit), "extra": 150,
                          "timing": {"within_25ms": round(within, 3)}, "pitch_ok": round(min(1, 0.55 + 0.01 * n + rnd.gauss(0, 0.05)), 3),
                          "rule": rule, "seconds": round((end - cue) / speed, 1)})
            t += timedelta(seconds=(end - cue) / speed + 8)
(out / "practice-log.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
print(len(lines), "passes over", len(days), "days")
