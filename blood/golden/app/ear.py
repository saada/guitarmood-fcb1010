"""The mini-games' ear against today's: made-up plucked strings, some ringing into each other, heard by `guitarmood ear` and by
GuitarMood's own Ear. Every onset must be the same: when, which pitch, how loud, and which look read it. Then whole rounds of Note
Hunt and Shape Shifter are played on what each heard.

    python golden/app/ear.py APP SCRATCH ROUNDS   (about a minute; SCRATCH is new, and is its HOME; ROUNDS is app.rounds.main)
"""

import collections
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
APP, HOME = (Path(x).resolve() for x in sys.argv[1:3])
HOME.mkdir(parents=True)
os.environ |= {"HOME": str(HOME), "RIG_QUANTUM": "128"}
sys.path[:0] = [str(REPO), str(REPO / "guitarmood/src")]
import numpy as np  # noqa: E402

from guitarmood import minigames_bridge  # noqa: E402

SR = 48000


def pluck(rng, midi, s, bright, scrape=False):
    """Karplus and Strong's string. A `scrape` covers its first 40 ms, so only a second look can read it."""
    n = SR / (440 * 2 ** ((midi - 69) / 12))
    line = rng.uniform(-1, 1, int(round(n)))
    for _ in range(bright):
        line = (line + np.roll(line, 1)) / 2
    out = np.empty(int(s * SR))
    for i in range(0, len(out), len(line)):
        k = min(len(line), len(out) - i)
        out[i:i + k] = line[:k]
        line = 0.4985 * (line + np.roll(line, -1))
    if scrape:
        out[:1900] += rng.normal(0, 0.35, 1900) * np.linspace(1, 0.2, 1900)
    return out


def sound():
    rng = np.random.default_rng(5)
    x = np.zeros(SR * 62)
    x += rng.normal(0, 2e-5, len(x))
    at, k = 0.5, 0
    while at < 60:
        # single notes, then chords' notes one after the other over the ones before, then the same note again
        kind = k % 9
        midi = int(rng.integers(35, 76)) if kind < 8 else midi
        y = pluck(rng, midi, 1.9 if 3 <= kind < 8 else 0.55, int(rng.integers(0, 6)), kind in (1, 5)) * rng.uniform(0.08, 0.5)
        i = int(at * SR)
        y[-480:] *= np.linspace(1, 0, 480)
        x[i:i + len(y)] += y[:len(x) - i]
        at += 0.24 if 3 <= kind < 7 else 0.6
        k += 1
    return (x * 0.5).astype("<f4")


class Recorder:
    def __init__(self, x):
        self.x = x

    def alive(self):
        return True

    def listen(self, fn):
        self.fn = fn

    def unlisten(self, fn):
        pass

    def close(self):
        pass


def python(x, looks):
    got, seen = [], threading.Semaphore(0)
    rec = Recorder(x)
    e = minigames_bridge.Ear(lambda ev: got.append(ev), {"sure": "yin", "new": "new", "off": False}[looks], capture=lambda: rec)
    old = e._second_looks
    e._second_looks = lambda p: (old(p), seen.release())
    e.start()
    for i in range(0, len(x) - 1023, 1024):
        rec.fn(i / SR, x[i:i + 1024], i + 1024)
        assert seen.acquire(timeout=20)
    e.stop()
    return [(o["i"], o["midi"], o["db"], o["read"] or "none") for o in got], e.rings


class Dice:
    """The same number for Python and for Blood, from which block it is."""

    k = 0

    def choice(self, all):
        return all[(self.k * 7919 + 3) % len(all)]


def round_of(game, looks):
    """A whole round of today's game with a player who looks at what it asks for, block by block. -> the sound, and the counts after
    each block that changed them."""
    from guitarmood import minigames
    rng, dice = np.random.default_rng(9), Dice()
    r = minigames.make_round(game, rng=dice)
    x = np.zeros(SR * 80)
    x += rng.normal(0, 2e-5, len(x))
    seen, notes, rec = threading.Semaphore(0), [], Recorder(x)
    e = minigames_bridge.Ear(notes.append, {"sure": "yin", "new": "new"}[looks], capture=lambda: rec)
    old = e._second_looks
    e._second_looks = lambda p: (old(p), seen.release())
    e.start()
    r.begin(0.0)
    steps, was, acts, k = [], None, 0.5, 0
    while not r.over:
        now = k * 1024 / SR
        if now >= acts:
            t = r.target if game == "hunt" else r.shape
            want = t["pc"] if game == "hunt" else t["classes"][r.got]
            if rng.random() < 0.12:
                want = (want + int(rng.integers(1, 12))) % 12
            midi = 36 + want + 12 * int(rng.integers(0, 3))
            y = pluck(rng, midi, 0.55 if game == "hunt" else 1.9, int(rng.integers(0, 6)), rng.random() < 0.2) * rng.uniform(0.04, 0.25)
            y[-480:] *= np.linspace(1, 0, 480)
            i = k * 1024 + int(rng.integers(0, 1024))
            x[i:i + len(y)] += y[:len(x) - i]
            acts = now + (rng.uniform(0.3, 1.0) if game == "hunt" else rng.uniform(0.2, 0.5))
        k += 1
        dice.k, now = k, k * 1024 / SR
        rec.fn(now, x[(k - 1) * 1024:k * 1024].astype("<f4"), k * 1024)
        assert seen.acquire(timeout=20)
        for ev in notes:
            r.onset(ev, now)
        notes.clear()
        r.tick(now)
        c = [r.score, r.hits, r.misses, r.wrong, r.combo]
        if c != was:
            steps.append([k, *c])
            was = c
    e.stop()
    (HOME / f"{game}.raw").write_bytes(x[:k * 1024].astype("<f4").tobytes())
    return steps, r.result()


def blood(looks):
    r = subprocess.run([str(APP), "ear", looks, "128"], env=os.environ | {"SHORTS_CAPTURE": f"cat {HOME / 'guitar.raw'}"}, capture_output=True, text=True)
    return [(o["i"], o["midi"], o["db"], o["read"]) for l in r.stdout.splitlines() for o in json.loads(l).get("o", ())]


def main():
    x = sound()
    (HOME / "guitar.raw").write_bytes(x[:len(x) // 1024 * 1024].tobytes())
    wrong = 0
    for looks in ("off", "sure", "new"):
        (a, rings), b = python(x, looks), blood(looks)
        off = [(p, q) for p, q in zip(a, b) if p[0] != q[0] or p[3] != q[3] or p[2] != q[2] or (p[1] is None) != (q[1] is None) or (p[1] is not None and abs(p[1] - q[1]) > 0.0101)]
        wrong += len(off) + abs(len(a) - len(b))
        print(looks, len(a), "notes in Python,", len(b), "in Blood,", dict(collections.Counter(o[3] for o in a)), rings, "still ringing,", len(off), "differ", off[:4])
        (HOME / f"python-{looks}.json").write_text(json.dumps(a))
        (HOME / f"blood-{looks}.json").write_text(json.dumps(b))
    for game, looks in (("hunt", "sure"), ("shapes", "new")):
        steps, result = round_of(game, looks)
        got = json.loads(subprocess.run([sys.argv[3], game, str(HOME / f"{game}.raw")], capture_output=True, text=True, check=True).stdout)
        off = {k: (v, got["result"].get(k)) for k, v in result.items() if got["result"].get(k) != v}
        first = next((i for i, (a, b) in enumerate(zip(steps, got["steps"])) if a != b), None)
        same = steps == got["steps"] and not off
        wrong += not same
        print(game, len(steps), "changes of the score,", "the same in Blood, each in the same block" if same else f"first differs at {first}: {steps[first or 0]} / {got['steps'][first or 0]}, {off}", json.dumps(result))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
