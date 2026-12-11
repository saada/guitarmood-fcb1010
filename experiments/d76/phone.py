"""D76: the phone page's FILM IT card, rendered by headless Chrome from a made-up state (no
GuitarMood, no server: EventSource is stubbed to deliver one snapshot).

  uv run --project guitarmood experiments/d76/phone.py OUTDIR
writes OUTDIR/phone-<state>.png for preflight, recording and done.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PAGE = Path(__file__).resolve().parents[2] / "guitarmood/src/guitarmood/remote.html"


def checks():
    c = lambda i, lv, d, f="": {"id": i, "label": i.replace("camera:", "").title() + (" camera" if ":" in i else ""),  # noqa: E731
                                 "level": lv, "detail": d, "fix": f}
    return [c("section", "ok", "Metropolis solo: a 42 s Short, from the first note"), c("rig", "ok", "Live · no Take waiting"),
            c("camera:fretboard", "warn", "Picture · framing changed since the last keeper (56 %)",
              "Check the phone's framing against the last Short (or go on, if it moved on purpose)"),
            c("camera:wide", "fail", "No picture: not plugged in", "Plug it in (and its USB hub), then CHECK AGAIN"),
            c("disk", "ok", "212.4 GB free · 3 Takes and the render need ~3.9 GB"),
            c("tuning", "ok", "All 7 strings within ±5 cents"), c("remote", "ok", "On · 1 phone connected")]


def states():
    base = {"v": 3, "live": True, "text": "Ready.", "name": "Metropolis solo", "current": "metropolis-solo",
            "sections": [{"id": "metropolis-solo", "name": "Metropolis solo", "seconds": 42}], "coach": {}, "takes": [],
            "colors": {}, "plan": {}}
    film = {"open": True, "section": "metropolis-solo", "name": "Metropolis solo", "sections": [], "checks": checks(),
            "checking": False, "message": "", "view": "preflight",
            "verdict": {"can_start": False, "worst": "fail", "line": "1 to fix before filming"}}
    take = lambda n, st, sc=None, cl=False: {"n": n, "state": st, "score": sc, "clean": cl, "dropped": []}  # noqa: E731
    sess = {"live": True, "of": 3, "section": "metropolis-solo", "name": "Metropolis solo", "keeper": None, "job": None}
    return {
        "preflight": {**base, "film": film},
        "recording": {**base, "film": {**film, "view": "session", "session": {**sess, "state": "recording", "n": 2,
                      "takes": [take(1, "done", 64), take(2, "recording")], "message": "FILM IT · take 2 of 3 · recording"}}},
        "done": {**base, "film": {**film, "view": "session", "session": {**sess, "state": "done", "n": 3,
                 "takes": [take(1, "done", 64), take(2, "done", 71, True), take(3, "done", 80)],
                 "keeper": {"n": 2, "score": 71, "clean": True}, "job": {"state": "waiting"},
                 "message": "Kept take 2 (score 71, clean) · rendering"}}},
    }


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="d76-phone-"))
    page = PAGE.read_text()
    try:
        for name, st in states().items():
            stub = ("<script>class EventSource { constructor() { setTimeout(() => this.onmessage && this.onmessage({data: "
                    + json.dumps(json.dumps(st)) + "}), 0); } addEventListener() {} close() {} }"
                    "window.fetch = () => new Promise(() => {});</script>")
            html = tmp / f"{name}.html"
            html.write_text(page.replace("<script>", stub + "<script>", 1))
            subprocess.run(["google-chrome-stable", "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars",
                            f"--user-data-dir={tmp / 'profile'}", "--window-size=420,1500", "--virtual-time-budget=1500",
                            f"--screenshot={out / f'phone-{name}.png'}", f"file://{html}?t=x"],
                           check=True, capture_output=True, timeout=60)
            print(out / f"phone-{name}.png")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
