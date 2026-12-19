# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""coach.py kept warm for Practice (experiments D98): one process scores pass after pass.

  uv run coach_worker.py        then one JSON request per line on stdin, one JSON answer per line out

A one-shot `coach.py score` spends most of each pass starting Python and librosa's first calls
(D66: ~0.5 s of each 1.2 s; on a warm process the score itself is ~0.5 s). This keeps that
process between passes. Waiting, it sleeps on stdin and costs no CPU; Practice runs it as the same
quiet background work (practice_coach.quiet: idle class, nice 19, one math thread), closes it
after a few idle minutes, and it exits when its stdin closes (GuitarMood gone).

Request:  {"di": PATH, "section": {...}, "speed": 1.0, "latency_ms": null, "hint_ms": null, "detail": true}
          (and coach.py score's other options: "stem", "song_id", "stem_lag_ms")
Answer:   {"ok": true, "result": {...coach.score...}}  or  {"ok": false, "error": "coach: ..."}
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import coach  # noqa: E402


def answer(req):
    try:
        lag = req.get("stem_lag_ms")
        out = coach.score(req["di"], req["section"], float(req["speed"]), stem_path=req.get("stem"),
                          song_id=req.get("song_id"), latency_ms=req.get("latency_ms"), detail=bool(req.get("detail")),
                          stem_lag=None if lag is None else float(lag) / 1000, hint_ms=req.get("hint_ms"))
        return {"ok": True, "result": out}
    except (coach.CoachError, OSError, ValueError, KeyError) as e:  # what coach.py score says and exits 1 on
        return {"ok": False, "error": f"coach: {e}"}
    except Exception as e:  # noqa: BLE001 - one bad pass never takes the worker down
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def main(stdin=sys.stdin, stdout=sys.stdout):
    for line in stdin:
        if not line.strip():
            continue
        try:
            req = json.loads(line)
        except ValueError as e:
            out = {"ok": False, "error": f"bad request: {e}"}
        else:
            out = answer(req)
        stdout.write(json.dumps(out) + "\n")
        stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
