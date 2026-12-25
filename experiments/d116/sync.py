"""D116: does the metronome land on the record? A made-up record (a sharp tick on every beat, left channel) plays
through practice.Mpv, as Practice plays it, into a virtual output nobody hears; the metronome (rigd metronome, driven
by metronome_bridge) strikes into its right channel. The output is recorded and each strike is held against its tick,
at three speeds and over a loop's wrap. Needs PipeWire; stops if the rig runs.

  RIGD=path uv run --project guitarmood python experiments/d116/sync.py [SECONDS] -> sync.csv beside it"""

import csv
import multiprocessing as mp
import os
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "guitarmood/src")]
import metronome  # noqa: E402
import practice  # noqa: E402
import quiet  # noqa: E402
from guitarmood import metronome_bridge as mb  # noqa: E402

SR = 48000


def record(path, beats, end):
    y = np.zeros((int(end * SR), 2), np.int16)
    x = (metronome.hit("click", True) * 32767 * 2).astype(np.int16)
    # a quiet bed under the ticks, so the stretch picks its splices by the music as it does in a song
    t = np.arange(len(y)) / SR
    y[:, 0] = (sum(np.sin(2 * np.pi * f * t + f) for f in (82.4, 123.5, 164.8, 247.1, 311.1)) * 120
               + np.random.default_rng(3).standard_normal(len(y)) * 120)
    for b in beats:
        i = int(b * SR)
        y[i:i + len(x), 0] += x[:len(y) - i]
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes(y.tobytes())


def onsets(y):
    e = np.abs(y)
    hot = np.flatnonzero(e > .4 * np.quantile(e[e > .01], .99)) if (e > .01).any() else np.array([], int)
    return hot[np.insert(np.diff(hot) > .12 * SR, 0, True)] / SR if len(hot) else hot


def one(job):
    SINK, speed, loop, seconds = job
    tmp = Path(tempfile.mkdtemp(prefix="d116-"))
    # uneven beats, so the ticks meet the stretch's splices at every phase
    beats = [round(float(x), 4) for x in .6 + np.cumsum(np.random.default_rng(int(speed * 100)).uniform(.4, .6, 130))]
    rec = tmp / "rec.wav"
    end = 5.1 if loop else 60.0
    record(rec, beats, 70)
    ao = (["--ao=jack", f"--jack-name={SINK}-mpv", f"--jack-port={SINK}", "--jack-autostart=no"], {"PIPEWIRE_QUANTUM": "512/48000"})
    pl = practice.Mpv(str(rec), 0.1, end, speed, 0.0, ao=ao, sock=tmp / "s.sock", loop=loop)
    pm = SimpleNamespace(player=pl, speed=speed, now={"key": "x", "a": .1, "first": .6, "b": end, "loop": None})
    mb.beats_of = lambda pm, mode: (beats, set(beats[::4]), (.1, end) if loop else None)
    m = mb.Metronome(practice=lambda: pm, state=lambda: {"click": "on", "click_sound": "click"},
                     player=lambda: mb.Player([f"{SINK}:playback_FR"] * 2, os.environ["RIGD"]))
    m.start()
    time.sleep(1.0)
    cap = tmp / "cap.wav"
    r = subprocess.Popen(["pw-record", "-P", "{stream.capture.sink=true}", "--target", SINK, "--channels", "2", "--rate", str(SR), str(cap)])
    time.sleep(seconds)
    r.terminate(), r.wait(3)
    m.shutdown()
    pl.close()
    raw = cap.read_bytes()
    y = np.frombuffer(raw[raw.index(b"data") + 8:][:len(raw) // 4 * 4 - 48], np.int16).reshape(-1, 2) / 32768
    tick, click = onsets(y[:, 0]), onsets(y[:, 1])
    off = np.array([1000 * (click[np.argmin(np.abs(click - t))] - t) for t in tick[1:-1]]) if len(click) else np.array([999.])
    extra = sum(np.min(np.abs(tick - c)) > .06 for c in click[1:-1]) if len(tick) else -1
    # the metronome alone: each gap between its strikes against the beats' own gap at this speed
    want, g = np.diff(beats) / speed, np.diff(click)
    fits = [np.abs(g - want[k:k + len(g)]).max() for k in range(len(want) - len(g))]
    own = round(1000 * float(min(fits)), 2) if fits and not loop else ""
    shutil.rmtree(tmp)
    return {"speed": speed, "loop": loop, "ticks": len(tick), "clicks": len(click), "extra": int(extra), "clicks_own_error_ms": own,
            "median_ms": round(float(np.median(off)), 2), "worst_from_median_ms": round(float(np.max(np.abs(off - np.median(off)))), 2),
            "missed": int(np.sum(np.abs(off) > 60)), "p95_from_median_ms": round(float(np.quantile(np.abs(off - np.median(off)), .95)), 2)}


def main(seconds, jobs):
    quiet.refuse("The metronome's bench")
    jobs = [(f"d116-{i}", s, lp, seconds) for i, (s, lp) in enumerate(jobs)]
    mods = [subprocess.run(["pactl", "load-module", "module-null-sink", f"sink_name={j[0]}", f"sink_properties=device.description={j[0]}",
                            "rate=48000"], capture_output=True, text=True, check=True).stdout.strip() for j in jobs]
    try:
        time.sleep(.5)
        with mp.get_context("spawn").Pool(len(jobs)) as pool:
            return pool.map(one, jobs, 1)
    finally:
        for m in mods:
            subprocess.run(["pactl", "unload-module", m])


if __name__ == "__main__":
    speeds = (1.0, .95, .85, .7, .6, .5, 1.1, 1.2)
    rows = []
    for _ in range(2):  # eight at a time: each its own virtual output
        rows += main(float(sys.argv[1]) if len(sys.argv) > 1 else 12, [(s, False) for s in speeds])
    rows += main(16, [(s, True) for s in (1.0, .85, .7, .6, .5, 1.2)])
    with open(HERE / "sync.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(*(f"{k}={v}" for k, v in r.items()))
