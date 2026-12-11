"""Coaching in Practice (experiments D60): a Section's beat grid, its click and bar loops, and each
pass of the loop heard from the guitar input and scored against the record (coach.py, D59).

- The grid is studio_analysis.grid (beats moved onto the drummer's hits, on the Record's timeline),
  fetched once per Section in the background (nice 19) and kept in shorts/grids/.
- A bar loop is bars [i, j] of the Section (bar 0 = the one with the first note): it plays from one
  bar before bar i (the Section's run-in for bar 0) to the end of bar j.
- A pass is one time round the loop. The watcher reads the player's position and sees the wrap; the
  guitar's dry input (pw-record on the guitar's source, the rig's quantum) is kept for the last few
  minutes, so the pass's samples are cut out afterwards and scored off the router's thread.
"""

import collections
import hashlib
import json
import os
import shlex
import subprocess
import threading
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SR = 48000
GRID_VERSION = 2  # bump when studio_analysis.grid changes what it returns
QUIET_DBFS = -45.0  # a pass quieter than this on the DI was listened to, not played: not scored


# ---------------------------------------------------------------- the grid
def _grid_file(s, cache_dir):
    key = hashlib.sha1(f"{s['record']}|{s['cue']:.3f}|{s['end']:.3f}|{GRID_VERSION}".encode()).hexdigest()[:16]
    return Path(cache_dir) / f"{key}.json"


def cached_grid(s, cache_dir):
    try:
        return json.loads(_grid_file(s, cache_dir).read_text())
    except (OSError, ValueError):
        return None


# Background analysis while the owner plays (D66): numpy's and librosa's math libraries start a thread
# per core, so one score at nice 19 still ran 2-4 cores flat out (5.7-8.2 s of CPU) and heated the
# laptop; on one thread it takes 1.3 s of CPU and no longer. SCHED_IDLE runs it only when nothing else
# wants the CPU (the audio threads always do first), and an unprivileged process may ask for it.
QUIET_ENV = {k: "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMBA_NUM_THREADS",
                               "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS")}


def quiet(cmd):
    """cmd as background analysis: idle scheduling class (if chrt is there) and nice 19. Run it with
    env=quiet_env()."""
    import shutil
    return (["chrt", "-i", "0"] if shutil.which("chrt") else []) + ["nice", "-n", "19", *cmd]


def quiet_env():
    return {**os.environ, **QUIET_ENV}


def fetch_grid(s, cache_dir, run=subprocess.run):
    """studio_analysis.py grid for the Section (its first run per song analyses the whole song: up
    to a minute or two, as quiet background work). -> the grid, kept for next time. Raises RuntimeError."""
    song = Path(s["record"]).stem
    out = run(quiet(["uv", "run", "--quiet", str(ROOT / "studio_analysis.py"), "grid", song,
                     str(s["cue"]), str(s["end"])]), capture_output=True, text=True, timeout=900, env=quiet_env())
    if out.returncode != 0:
        lines = (out.stderr or "").strip().splitlines()
        raise RuntimeError(lines[-1] if lines else f"studio_analysis exited {out.returncode}")
    g = json.loads(out.stdout.strip().splitlines()[-1])
    g["first_note"] = s.get("first_note", s["cue"])
    f = _grid_file(s, cache_dir)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(g))
    tmp.replace(f)
    return g


def bars(grid, s):
    """The bar starts from the first note on (bar 0 holds it)."""
    first = s.get("first_note", s["cue"])
    downs = [b for b in (grid or {}).get("downbeats", []) if b <= s["end"]]
    before = [b for b in downs if b <= first + 0.05]
    start = before[-1] if before else None
    return [b for b in downs if (start is None and b >= first - 0.05) or (start is not None and b >= start - 0.001)]


def loop_range(grid, s, loop):
    """Bars [i, j] -> (a, first, b): play from a, the bar played starts at first, loop back at b."""
    bs = bars(grid, s)
    i, j = int(loop[0]), int(loop[1])
    if not bs or not 0 <= i <= j < len(bs):
        raise ValueError(f"bars {i + 1}-{j + 1}? this Section has {len(bs)}")
    bar = (bs[1] - bs[0]) if len(bs) > 1 else 2.0
    a = s["cue"] if i == 0 else max(s["cue"], bs[i] - bar)
    b = bs[j + 1] if j + 1 < len(bs) else s["end"]
    return round(a, 3), round(bs[i], 3), round(b, 3)


# ---------------------------------------------------------------- the guitar, heard
def capture_command():
    """The guitar's dry input as raw float32 mono 48 kHz on stdout (calibration's capture, D36/D37).
    SHORTS_CAPTURE runs another command that writes the same (tests)."""
    if src := os.environ.get("SHORTS_CAPTURE"):
        return shlex.split(src)
    import qtractor_rig as qr
    return ["pw-record", "--target", qr.guitar_source(), "--rate", str(SR), "--channels", "1", "--format", "f32",
            "--latency", str(qr.QUANTUM), "--raw", "-"]


class Capture:
    """Keeps the last `keep` seconds of the guitar input, each chunk stamped when it arrived."""

    def __init__(self, cmd=None, keep=240.0):
        import numpy as np
        self._np = np
        self.keep = keep
        self.proc = subprocess.Popen(cmd or capture_command(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     stdin=subprocess.DEVNULL)
        self._chunks = collections.deque()  # (arrived, samples)
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._read, daemon=True, name="practice-capture")
        self._thread.start()

    def _read(self):
        np = self._np
        rest = b""
        while True:
            data = self.proc.stdout.read1(16384) if hasattr(self.proc.stdout, "read1") else self.proc.stdout.read(16384)
            if not data:
                return
            data = rest + data
            n = len(data) // 4 * 4
            rest = data[n:]
            x = np.frombuffer(data[:n], dtype=np.float32).copy()
            now = time.monotonic()
            with self._lock:
                self._chunks.append((now, x))
                total = sum(len(c) for _, c in self._chunks)
                while self._chunks and total - len(self._chunks[0][1]) > self.keep * SR:
                    total -= len(self._chunks.popleft()[1])

    def between(self, t0, t1):
        """The samples heard between monotonic times t0 and t1 (the newest chunk's arrival marks
        its last sample). Empty when that's no longer (or not yet) kept."""
        np = self._np
        with self._lock:
            if not self._chunks:
                return np.zeros(0, dtype=np.float32)
            last_t = self._chunks[-1][0]
            x = np.concatenate([c for _, c in self._chunks])
        end = len(x)
        i0 = int(round(end - (last_t - t0) * SR))
        i1 = int(round(end - (last_t - t1) * SR))
        if i1 <= 0 or i0 >= end:
            return np.zeros(0, dtype=np.float32)
        return x[max(0, i0):min(end, i1)]

    def alive(self):
        return self.proc.poll() is None

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(2)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(2)
        self._thread.join(2)


def write_wav(path, x):
    import numpy as np
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path


def level_dbfs(x):
    import numpy as np
    return float(10 * np.log10(np.mean(np.square(x, dtype=np.float64)) + 1e-20)) if len(x) else -200.0


# ---------------------------------------------------------------- the passes
class Passes:
    """Watches a looping player: on each wrap, on_pass(t0, t1, speed) with the monotonic times the
    pass began and ended. A pass the speed changed during, or one heard only in part, isn't one.
    on_wrap(): every wrap, whole pass or not (TODAY'S PLAN moves on only there, D74)."""

    def __init__(self, player, a, speed, on_pass, poll=0.05, on_wrap=None):
        self.player, self.a, self.speed, self.on_pass, self.poll = player, a, speed, on_pass, poll
        self.on_wrap = on_wrap
        self._stop = threading.Event()
        self._dirty = False
        self._thread = threading.Thread(target=self._run, daemon=True, name="practice-passes")
        self._thread.start()

    def speed_changed(self, speed):
        self.speed, self._dirty = speed, True

    def _run(self):
        start = last = None
        while not self._stop.wait(self.poll):
            pos = self.player.position()
            now = time.monotonic()
            if pos is None:
                continue
            began = now - max(0.0, pos - self.a) / self.speed
            if last is not None and pos < last - 0.5:  # it looped back
                if start is not None and not self._dirty:
                    self.on_pass(start, began, self.speed)
                start, self._dirty = began, False
                if self.on_wrap is not None:
                    self.on_wrap()
            elif start is None and pos - self.a < 1.0:  # the first pass, from its start
                start, self._dirty = began, False
            last = pos

    def close(self):
        self._stop.set()
        self._thread.join(2)


def default_scorer(di_wav, section, speed, latency_ms=None, hint_ms=None):
    """coach.py (D59) on one pass; latency_ms: the rig's, once learned (else coach.py finds it). -> its JSON,
    with each expected note's result (--notes: the pairing it already made, for the weak spots, D71)."""
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(section, f)
    try:
        out = subprocess.run(quiet(["uv", "run", "--quiet", str(ROOT / "coach.py"), "score", str(di_wav),
                                    f.name, str(speed), "--notes", *([] if latency_ms is None else ["--latency-ms", str(latency_ms)]),
                                    *([] if hint_ms is None else ["--hint-ms", str(hint_ms)])]),
                             capture_output=True, text=True, timeout=120, env=quiet_env())
    finally:
        os.unlink(f.name)
    if out.returncode != 0:
        lines = (out.stderr or "").strip().splitlines()
        raise RuntimeError(lines[-1] if lines else f"coach.py exited {out.returncode}")
    return json.loads(out.stdout)  # one JSON document (indented)


def scorer_available():
    return (ROOT / "coach.py").is_file()
