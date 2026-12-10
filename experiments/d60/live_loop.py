"""D60 end to end: Practice's real loop, pass watcher, capture and scorer, with nothing aloud.

mpv (practice.Mpv, the click mixed in) loops two bars of a Section at SPEED into --ao=null
(real time, nothing kept; --ao=pcm has no clock and races). The "guitar" is the record's own guitar stem over the same bars,
played by a steady "player" that follows mpv's position (loop wraps included), as a guitarist follows
what they hear, kept the way practice_coach.Capture keeps pw-record's chunks.
Every pass the watcher sees is cut out and scored by coach.py. A perfect player here is the stem
itself, so the scores should match D59's stem-against-itself (82-91), and the latency coach.py
finds should stay put from pass to pass: its spread is how precisely a pass is cut out.
Appends to live_results.csv beside it.

  uv run --project guitarmood python experiments/d60/live_loop.py SECTION_ID SPEED FROM_BAR TO_BAR SECONDS"""

import csv
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import practice  # noqa: E402
import practice_coach as pc  # noqa: E402
import studio  # noqa: E402

sid, speed, i, j, seconds = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
src = json.loads((Path.home() / f"Music/fcb-rig/shorts/sections/{sid}.json").read_text())
work = Path(tempfile.mkdtemp(prefix="d60-live-", dir="/home/saada/.claude/jobs/c21cc344/tmp"))
try:
    (work / "section.json").write_text(json.dumps(src))
    s = practice.load_section(work / "section.json")
    grid = pc.fetch_grid(s, work / "grids")
    a, first, b = pc.loop_range(grid, s, [i, j])
    song = Path(s["record"]).stem
    lag = studio.stem_lag(song)
    seg = work / "seg.wav"  # the stem over the loop, on the Record's timeline
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(a + lag), "-to", str(b + lag), "-i",
                    str(studio.stems_dir(song) / "guitar.flac"), "-ac", "1", "-ar", "48000", str(seg)], check=True)
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(seg), "-f", "f32le", "-ac", "1", "-ar", "48000", "-"],
                         capture_output=True, check=True).stdout
    stem = np.frombuffer(raw, dtype=np.float32)

    class Follower:
        """A steady player: every 10 ms it plays the stem from where mpv says the song was to where
        it is now (squeezed or stretched to the wall time between), so it follows what it hears,
        loop wraps included. Captured exactly as practice_coach.Capture keeps its chunks."""
        def __init__(self):
            import collections
            import threading
            self._np, self._chunks, self._lock, self.keep = np, collections.deque(), threading.Lock(), 240.0
            self._stop = threading.Event()
            threading.Thread(target=self._run, daemon=True).start()

        def _at(self, t0, t1, n):  # the stem from song time t0 to t1 as n samples
            i0, i1 = (t0 - a) * 48000, (t1 - a) * 48000
            return np.interp(np.linspace(i0, i1, n, endpoint=False), np.arange(len(stem)), stem).astype(np.float32)

        def _run(self):
            last_t = last_p = None
            while not self._stop.wait(0.01):
                pl = p.player
                pos = pl.position() if pl is not None else None
                now = time.monotonic()
                if pos is None:
                    continue
                if last_t is not None:
                    n = int(round((now - last_t) * 48000))
                    if pos >= last_p:
                        x = self._at(last_p, pos, n)
                    else:  # wrapped: the end of the loop, then its start
                        lp, ps = min(last_p, b), max(pos, a)  # mpv may say a hair past the end
                        k = max(0, min(n, int(n * (b - lp) / max(1e-6, (b - lp) + (ps - a)))))
                        x = np.concatenate([self._at(lp, b, k), self._at(a, ps, n - k)])
                    with self._lock:
                        self._chunks.append((now, x))
                last_t, last_p = now, pos

        between = pc.Capture.between

        def alive(self):
            return not self._stop.is_set()

        def close(self):
            self._stop.set()
    state = {"click": "on", "loops": {practice.section_key(s): [i, j]}, "speeds": {practice.section_key(s): speed}}
    (work / "practice-state.json").write_text(json.dumps(state))
    notes = []
    p = practice.Practice(work / "section.json", notify=lambda t: notes.append((round(time.monotonic(), 2), t)),
                          ao=(["--ao=null"], {}), angles=[],  # null runs in real time; pcm has no clock
                          capture=Follower, scorer=pc.default_scorer)
    p.press("practice")
    time.sleep(seconds)
    p.close()
    log = [json.loads(line) for line in (work / "practice-log.jsonl").read_text().splitlines()] \
        if (work / "practice-log.jsonl").exists() else []
finally:
    shutil.rmtree(work, ignore_errors=True)

for t, n in notes:
    print(t, n)
lat = [e["latency_ms"] for e in log]
rows = [{"section": sid, "speed": speed, "bars": f"{i + 1}-{j + 1}", "pass": k + 1, "loop_s": round(b - a, 3),
         "score": e["score"], "clean": e["clean"], "expected": e["expected"], "hit": e["hit"], "extra": e["extra"],
         "latency_ms": e["latency_ms"], "timing_abs_ms": (e.get("timing") or {}).get("abs_ms")} for k, e in enumerate(log)]
for r in rows:
    print(r)
if lat:
    print({"passes": len(lat), "latency_spread_ms": round(max(lat) - min(lat), 1)})
rows = [{"player": "follower", **r} for r in rows]
res = Path(__file__).with_name("live_results.csv")
new = not res.exists()
if rows:
    with res.open("a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        if new:
            w.writeheader()
        w.writerows(rows)
