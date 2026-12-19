"""guitarmood/tests/fixtures/live-pass.jsonl: two passes of a LEARN loop judged by the real live judge,
for the note highway's FakeLive (replays it at real speed). The tab is the first bars of In the Name
of God's unison (the owner's NOTES tab); the DI is that tab synthesised (notes.synth), with errors
planted in pass 1 (early, late, wrong, missed) and fewer in pass 2.

Format, one JSON object a line, in time order:
  {"at": s since the start, "kind": "start", "data": {notes, loop, level, levels, speed, wait, latencyMs}}
  {"at": ..., "kind": "songTime", "data": {"songTime": s}}          every 0.1 s
  {"at": ..., "kind": "noteJudged", "data": <the live.noteJudged event>}
  {"at": ..., "kind": "heard", "data": <the live.heard event>}
  {"at": ..., "kind": "passEnded", "data": <the live.passEnded event>}
Run: cd guitarmood && uv run python ../experiments/d108/make_fixture.py"""
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import live_judge as lj, live_levels, notes

sec = json.loads((Path.home() / "Music/fcb-rig/shorts/sections/itnog-unison-1.json").read_text())
first = float(sec["first_note"])
tab = [n for n in notes.section_notes(sec)["notes"] if n["string"] and first <= n["t"] < first + 7.0]
lo, hi = first, first + 7.0
a = lo - 1.0  # a bar of run-in
speed, lat = 1.0, -0.010
req = {n["id"] for n in live_levels.notes_for(tab, live_levels.LEVELS)}
rng = np.random.default_rng(104)


def planted(n_err):
    ids = [n["id"] for n in tab]
    pick = rng.choice(len(ids), size=4 * n_err, replace=False)
    early, late, wrong, drop = (set(ids[i] for i in pick[k * n_err:(k + 1) * n_err]) for k in range(4))
    out = []
    for n in tab:
        if n["id"] in drop:
            continue
        out.append({**n, "t": n["t"] - a + (-0.045 if n["id"] in early else 0.045 if n["id"] in late else 0.0),
                    "midi": n["midi"] + (2 if n["id"] in wrong else 0)})
    return out


lines = [{"at": 0.0, "kind": "start", "data": {
    "notes": [{**{k: n[k] for k in ("id", "t", "d", "midi", "string", "fret", "tech")}, "required": n["id"] in req} for n in tab],
    "loop": [lo, hi], "level": live_levels.LEVELS, "levels": live_levels.LEVELS, "speed": speed, "wait": False,
    "latencyMs": 95.0, "pitch": "tab", "shift": 0}}]
span = (hi - a) / speed
for p, n_err in ((1, 3), (2, 1)):
    x = notes.synth(planted(n_err), 0.0, hi - a)
    ev, j = lj.replay(x, tab, lo, hi, a, speed, lat)
    base = (p - 1) * span
    for k, e in ev:
        lines.append({"at": round(base + e["at"], 4), "kind": k, "data": {**e, "at": round(base + e["at"], 4), "pass": p}})
    lines.append({"at": round(base + span, 4), "kind": "passEnded",
                  "data": {**j.stats(), "pass": p, "partial": False, "level": live_levels.LEVELS, "latency_ms": lat * 1000, "wait": False}})
    for t in np.arange(0.0, span, 0.1):
        lines.append({"at": round(base + t, 4), "kind": "songTime", "data": {"songTime": round(a + t * speed + lat, 4)}})
lines.sort(key=lambda x: (x["at"], x["kind"] != "start"))
out = ROOT / "guitarmood/tests/fixtures/live-pass.jsonl"
out.write_text("\n".join(json.dumps(x, separators=(",", ":")) for x in lines) + "\n")
from collections import Counter
print(len(lines), Counter(x["kind"] for x in lines), Counter(x["data"]["verdict"] for x in lines if x["kind"] == "noteJudged"))
