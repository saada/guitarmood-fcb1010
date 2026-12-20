# /// script
# requires-python = ">=3.10"
# ///
"""Headphone cues: short spoken words and chimes for the foot-only practice and filming loop.

The owner wears headphones and the screen is across the room, so the pedal's answers are heard:
the speed on SW2/SW3 ("eighty five"), a chime on a clean pass, a rising chime when the trainer or
the CHAIN drill steps up, "take two of three", "weak spots" / "chain" / "whole section" on SW4.

Every cue is a file made once, ahead of time, in sounds/cues/ (FLAC, mono, quiet): playing one is
all that happens while the owner plays, one `pw-play` of a second or less into the interface the
rig plays through. No speech is synthesised live. `uv run cues.py render` makes them again: the
words with Piper (free software, the public-domain LJSpeech voice; `uvx --from piper-tts`), the
chimes with ffmpeg, each peaking at LEVEL_DBFS, well under the -16 LUFS Record.

practice-state.json's "cues" (default on) turns them all off: GuitarMood's SHORTS panel, the phone
(("cues", "off")) or `uv run practice.py cues off`.

  uv run cues.py list               the cues and their words
  uv run cues.py play NAME          play one (where the rig plays)
  uv run cues.py render [VOICE]     make sounds/cues/ again (Piper voice .onnx; chimes need only ffmpeg)
"""

import os
import queue
import shutil
import subprocess
import sys
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parent
CUES_DIR = Path(os.environ.get("GUITARMOOD_CUES_DIR") or REPO / "sounds" / "cues")
LEVEL_DBFS = -20.0   # every cue's peak: quiet beside the Record (levelled to -16 LUFS, peaks near -1 dBFS)
RATE = 22050

NUMBERS = {50: "fifty", 55: "fifty five", 60: "sixty", 65: "sixty five", 70: "seventy", 75: "seventy five",
           80: "eighty", 85: "eighty five", 90: "ninety", 95: "ninety five", 100: "full speed"}
WORDS = {f"speed-{n}": w for n, w in NUMBERS.items()} | {
    "take-1": "take one of three", "take-2": "take two of three", "take-3": "take three of three",
    "drill": "weak spots", "chain": "chain, from the last bar", "whole": "whole section",
    "chain-done": "chain done", "new-best": "new best", "next-step": "next step",
    "kept": "kept", "again": "again", "film": "film, press again to roll", "stopped": "stopped",
}
# chimes: ffmpeg's aevalsrc, short sine blips with a fast decay
CHIMES = {
    "clean": "0.8*sin(2*PI*1568*t)*exp(-9*t)",                                         # one soft G6
    "step-up": "0.8*(sin(2*PI*1047*t)*lt(t,0.12)+sin(2*PI*1568*t)*gte(t,0.12))*exp(-6*mod(t,0.12))",  # C6 then G6: up
    # the mini-games (D111): a wood-block count, a bright go, a falling close
    "game-count": "0.8*sin(2*PI*880*t)*exp(-30*t)",                                    # one short A5 tick
    "game-go": "0.7*(sin(2*PI*1319*t)+0.5*sin(2*PI*1976*t))*exp(-7*t)",                # E6 with its fifth
    "game-over": "0.8*(sin(2*PI*784*t)*lt(t,0.16)+sin(2*PI*523*t)*gte(t,0.16))*exp(-5*mod(t,0.16))",  # G5 then C5: down
}
CHIME_S = {"clean": 0.35, "step-up": 0.45, "game-count": 0.25, "game-go": 0.4, "game-over": 0.5}


def path(name):
    return CUES_DIR / f"{name}.flac"


def names():
    return sorted(set(WORDS) | set(CHIMES))


def speed_cue(speed):
    """0.85 -> "speed-85" (the nearest 5 %)."""
    return f"speed-{int(round(speed * 20)) * 5}"


def sink_target():
    """The PipeWire node the rig plays through (its description is TONE3000's output device), or
    None for the default sink. GUITARMOOD_CUES_TARGET overrides (the bench's null sink)."""
    if t := os.environ.get("GUITARMOOD_CUES_TARGET"):
        return t
    try:
        import json
        import tone3000
        want = tone3000.AUDIO["audioOutputDeviceName"]
        nodes = json.loads(subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=5).stdout or "[]")
    except Exception:  # noqa: BLE001 - the default sink, then
        return None
    for o in nodes:
        p = (o.get("info") or {}).get("props") or {}
        if p.get("media.class") == "Audio/Sink" and p.get("node.description") == want:
            return p.get("node.name")
    return None


class Player:
    """Plays cues one after another on its own thread: a cue asked for while another plays waits
    for it, never overlaps. Each is one pw-play (a short-lived stream, like the camera-drop beep's
    mpv). The target is found once, on the first cue."""

    def __init__(self, run=subprocess.run, cues_dir=None):
        self.run, self.dir = run, Path(cues_dir) if cues_dir else CUES_DIR
        self._q = queue.Queue()
        self._thread = None
        self._lock = threading.Lock()
        self._target = False  # not looked up yet
        self.played = []      # names, for tests and the bench
        self.idle_s = 5.0

    def __call__(self, *cue_names):
        with self._lock:
            for n in cue_names:
                if n and (self.dir / f"{n}.flac").is_file():
                    self._q.put(n)
            if self._thread is None and not self._q.empty():
                self._thread = threading.Thread(target=self._loop, daemon=True, name="cues")
                self._thread.start()

    def _loop(self):
        while True:
            try:
                n = self._q.get(timeout=self.idle_s)
            except queue.Empty:
                with self._lock:  # idle: the thread ends (the next cue starts another), unless one just came
                    if self._q.empty():
                        self._thread = None
                        return
                continue
            if self._target is False:
                self._target = sink_target()
            cmd = ["pw-play", *(["--target", self._target] if self._target else []), str(self.dir / f"{n}.flac")]
            try:
                self.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
                self.played.append(n)
            except (OSError, subprocess.SubprocessError):
                pass  # a cue is a nicety: the screen says it too

    def wait(self, timeout=10):
        """Tests and the bench: until every queued cue has played (or the timeout)."""
        t = self._thread
        if t is not None:
            t.join(timeout)


_player = None


def play(*cue_names):
    """The shared player (Practice's default)."""
    global _player
    if _player is None:
        _player = Player()
    _player(*cue_names)


# ---------------------------------------------------------------- making them (never while playing)
def peak_db(path):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True, timeout=30).stderr
    return float(next(line.split()[-2] for line in out.splitlines() if "max_volume" in line))


def _flac(src, dst, af):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(src), "-af", af, "-ar", str(RATE), "-ac", "1",
                    "-sample_fmt", "s16", "-c:a", "flac", str(dst)], check=True, timeout=60)


def render(voice=None, out=None):
    """Write every cue into `out` (sounds/cues/), each peaking at LEVEL_DBFS. Words need a Piper
    voice (.onnx), chimes only ffmpeg."""
    import tempfile
    out = Path(out or CUES_DIR)
    out.mkdir(parents=True, exist_ok=True)
    made = []
    with tempfile.TemporaryDirectory() as tmp:
        raw = {}
        for n, expr in CHIMES.items():
            raw[n] = Path(tmp) / f"{n}.wav"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                            f"aevalsrc='{expr}':d={CHIME_S[n]}:s={RATE}", str(raw[n])], check=True, timeout=30)
        for n, text in (WORDS.items() if voice else ()):
            said = Path(tmp) / f"{n}.said.wav"
            cmd = (["piper"] if shutil.which("piper") else ["uvx", "--from", "piper-tts", "piper"]) + \
                ["-m", str(voice), "-f", str(said), "--length-scale", "0.9"]
            subprocess.run(cmd, input=text, text=True, check=True, timeout=120,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            raw[n] = Path(tmp) / f"{n}.wav"  # the silence around the word trimmed
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(said), "-af",
                            "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
                            "silenceremove=start_periods=1:start_threshold=-50dB,areverse", str(raw[n])],
                           check=True, timeout=60)
        for n, src in raw.items():
            _flac(src, out / f"{n}.flac", f"volume={LEVEL_DBFS - peak_db(src):.2f}dB")
            made.append(n)
    return made


def main(argv):
    cmd = argv[0] if argv else "list"
    if cmd == "list":
        for n in names():
            mark = "" if path(n).is_file() else "  (missing: uv run cues.py render)"
            print(f"  {n:12s} {WORDS.get(n, 'chime')}{mark}")
    elif cmd == "play" and len(argv) == 2:
        p = Player()
        p(argv[1])
        p._thread and p._thread.join(12)
    elif cmd == "render":
        made = render(argv[1] if len(argv) > 1 else None)
        print(f"{len(made)} cues in {CUES_DIR}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
