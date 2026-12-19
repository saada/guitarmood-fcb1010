"""D102: the phone page's PLAY and TONE tabs and the MIX card, rendered by headless Chrome at a phone's
widths (360, 390, 430 CSS px, 2x) from a snapshot remote.Remote builds itself: the real board (bank 6,
Eruption playing, as the pedal's own messages leave it), the real tone words for 27-eruption (ToneCore on
a temp copy of rigs/tone.csv: nothing is written), and a Section's stem mixer (drums 40 %, vocals out).
No GuitarMood, no server: EventSource is stubbed to deliver the one snapshot (as D76).

  uv run --project guitarmood experiments/d102/phone.py OUTDIR
writes OUTDIR/phone-<tab>-<width>.png
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, Signal

from guitarmood import remote, theme
from guitarmood.board import Board, qr  # noqa: F401 - the rig repo on sys.path
from guitarmood.state import RigState
from guitarmood.tone_bridge import ToneCore, word_columns  # noqa: F401

import practice  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "guitarmood/src/guitarmood/remote.html"
STEM = "27-eruption"


class Bridge(QObject):
    shortsChanged = Signal()
    themeChanged = Signal()
    stateChanged = Signal()

    def __init__(self):
        super().__init__()
        self.colors, self.status = theme.palette(), {"engine": "live"}
        self.board = Board()
        rig = RigState(self.board)
        for ev in self.board.messages(6, 5):  # Eruption, as the pedal sends it
            rig.feed(ev)
        rig.went_to(6)
        self.state = rig.snapshot()
        s = {"record": "/r/eruption.mp3", "cue": 10.0, "end": 52.0, "backing_record": "/r/eruption.no-guitar.flac"}
        state = {"hear": "backing", "guide": 50,
                 "mixes": {practice.section_key(s): {"guitar": 50, "drums": 40, "bass": 100, "vocals": 0}}}
        practice.mix_stems = lambda s: {p: Path(f"/r/{p}.flac") for p in practice.MIX_STEMS}  # stand-in stems
        self.shorts = {"sections": [{"id": "eruption-tapping", "name": "Eruption: the tapping run", "seconds": 42.0, "backing": True}],
                       "current": "eruption-tapping", "name": "Eruption: the tapping run", "hear": "backing",
                       "text": "Practice 85 % · Eruption: the tapping run",
                       "coach": {"click": "count-in", "trainer": True, "speed": 0.85, "guide": 50, "guide_ok": True,
                                 "bars": [10.0 + 2 * i for i in range(12)], "grid": True,
                                 "mix": practice.mix_brief(state, s, "backing")}}


class Tone(QObject):
    """The ToneBridge's state for the phone, its words computed by the real ToneCore (read only)."""
    changed = Signal()

    def __init__(self, tmp):
        super().__init__()
        csv = tmp / "tone.csv"
        shutil.copy(REPO / "rigs/tone.csv", csv)
        core = ToneCore(path=csv, presets=tmp / "presets")
        words = core.words(STEM)
        self.st = {"stem": STEM, "name": "Eruption", "live": True, "why": "", "busy": "", "error": "", "shipped": False,
                   "canUndo": True, "ab": {"ok": True, "on": "b"}, "words": words,
                   "last": {"word": "less fizz", "say": "less fizz", "heardS": 0.08,
                            "diff": [{"text": "High Cut 7 kHz → 6 kHz"}, {"text": "8 kHz shelf -1.5 dB → -3 dB"}]},
                   "changes": [{"title": "less fizz (High Cut 7 kHz → 6 kHz, 8 kHz shelf -1.5 dB → -3 dB)", "ago": "just now", "undone": False},
                               {"title": "more gain (drive into the amp +0 dB → +3 dB, level +0 dB → -1 dB)", "ago": "4 min ago", "undone": False},
                               {"title": "brighter (3.5 kHz presence -0.5 dB → +0.5 dB)", "ago": "6 min ago", "undone": True}]}

    def brief(self):
        return self.st

    def follow(self):
        pass


class Router:
    practice = type("P", (), {"on": True, "take": None})()


def main():
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    app = QCoreApplication.instance() or QCoreApplication([])  # noqa: F841
    tmp = Path(tempfile.mkdtemp(prefix="d102-phone-"))
    try:
        r = remote.Remote(Bridge(), QObject(), router=lambda: Router(), list_takes=lambda: [])
        r.set_tone(Tone(tmp))
        snap = {**r.snapshot(), "v": 1}
        (out / "phone-snapshot.json").write_text(json.dumps(snap, indent=1, default=str))
        stub = ("<script>class EventSource { constructor() { setTimeout(() => this.onmessage && this.onmessage({data: "
                + json.dumps(json.dumps(snap, default=str)) + "}), 0); } addEventListener() {} close() {} }"
                "window.fetch = () => new Promise(() => {});</script>")
        html = tmp / "page.html"
        html.write_text(PAGE.read_text().replace("<script>", stub + "<script>", 1))
        for tab, h in (("play", 1500), ("tone", 2000), ("practice", 1700)):
            for w in (360, 390, 430):
                png = out / f"phone-{tab}-{w}.png"
                subprocess.run(["google-chrome-stable", "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars",
                                f"--user-data-dir={tmp / f'profile-{tab}-{w}'}", f"--window-size={w},{h}",
                                "--force-device-scale-factor=2", "--virtual-time-budget=1500",
                                f"--screenshot={png}", f"file://{html}?t=x#{tab}"],
                               check=True, capture_output=True, timeout=60)
                print(png)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
