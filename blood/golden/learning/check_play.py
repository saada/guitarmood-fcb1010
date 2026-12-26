"""Plays the same made-up files through practice.py's player and Blood's (learning.play), into a file and not a sound
card, and compares what comes out. Both start mpv, so with the same arguments every byte must be the same: the tolerance
is zero, wherever the old player gives the same bytes twice.

    PYTHONPATH=. python blood/golden/learning/check_play.py PLAY_PROGRAM SCRATCH_FOLDER
"""
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

import practice

PLAY, DIR = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
SR = 48000
CUE, END = 1.25, 4.75
BEATS = [round(0.5 * k + 0.013, 3) for k in range(12)]
GRID = {"beats": BEATS, "downbeats": BEATS[::4], "first_note": 2.013, "steady": True}
bad = 0


def ok(good, what):
    global bad
    bad += not good
    print("ok  " if good else "BAD ", what)


def wav(name, y):
    with wave.open(str(DIR / name), "wb") as w:
        w.setparams((1, 2, SR, 0, "NONE", ""))
        w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    return str(DIR / name)


def samples(path):
    raw = Path(path).read_bytes()
    return np.frombuffer(raw[raw.index(b"data") + 8:], "<i2")


def heard(path):
    """What the player wrote: 16-bit samples of the first channel."""
    raw = Path(path).read_bytes()
    channels = int.from_bytes(raw[22:24], "little")
    return np.frombuffer(raw[raw.index(b"data") + 8:], "<i2").reshape(-1, channels)[:, 0]


def pcm(path):
    return ["--ao=pcm", f"--ao-pcm-file={path}", "--audio-format=s16"]


def old(out, p, extra=()):
    m = practice.Mpv(p["record"], p["cue"], p["end"], p["speed"], p["gain_db"], ao=([*pcm(out), *extra], {}), sock=DIR / "old.sock", loop=p["looped"],
                     click=p.get("click"), guide=p.get("guide") and (p["guide"]["path"], p["guide"]["level"]),
                     stems=[(s["path"], s["level"]) for s in p.get("stems", [])], main=p.get("main", 1.0))
    m.proc.wait(20)
    m.close()
    return Path(out).read_bytes()


def new(case):
    (DIR / "case.json").write_text(json.dumps(case))
    r = subprocess.run([str(PLAY), str(DIR / "case.json"), str(DIR / "new.sock")], capture_output=True, text=True, timeout=30)
    if r.returncode:
        print(r.stdout, r.stderr)
    return r


n = 6 * SR
t = np.arange(n) / SR
r = np.random.default_rng(7)
song = wav("song.wav", 0.2 * np.sin(2 * np.pi * 220 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 1.7 * t)) + 0.05 * r.standard_normal(n))
drums = wav("drums.wav", 0.3 * r.standard_normal(n) * np.exp(-(t % 0.5) / 0.03))
vocals = wav("vocals.wav", 0.15 * np.sin(2 * np.pi * 440 * t + 3 * np.sin(2 * np.pi * 5 * t)))
guitar = wav("guitar.wav", 0.2 * np.sign(np.sin(2 * np.pi * 110 * t)))
silence = wav("silence.wav", np.zeros(n))

# the click's file
practice.click_track(GRID, CUE, END, DIR / "old-click.wav", "on", SR)
click = str(DIR / "clicks/click.flac")
ask = {"path": click, "cue": CUE, "first": 2.013, "end": END, "count_in_only": False, "rate": SR, "shift": 0.0, "beats": BEATS, "downbeats": BEATS[::4]}
base = {"record": song, "cue": CUE, "end": END, "speed": 1.0, "gain_db": -3.2, "looped": False}
mixed = {**base, "click": click, "guide": {"path": guitar, "level": 0.5}, "stems": [{"path": drums, "level": -0.4}, {"path": vocals, "level": 0.25}], "main": 0.8}
cases = {
    "once": base, "85 %": {**base, "speed": 0.85}, "50 %": {**base, "speed": 0.5}, "mixed": mixed, "mixed at 70 %": {**mixed, "speed": 0.7},
    "click alone": {**base, "record": silence, "gain_db": -6.0, "click": click},
}
for k, p in cases.items():
    out = DIR / "new.wav"
    out.unlink(missing_ok=True)
    run = new({"playback": p, "args": pcm(out), "click": ask, "to_end": True})
    got, want = out.read_bytes(), old(DIR / "old.wav", p)
    again = old(DIR / "old.wav", p)
    x = heard(out)
    ok(got == want and len(x) > SR, f"{k}: {len(x)} samples, {'the same bytes' if got == want else 'DIFFERENT'}; the old one twice: {'same' if want == again else 'different'}")
    if k == "once":
        lufs, peak = practice.measure(song, CUE, END)
        ok(run.stdout.split("\n")[0] == f"rate {practice.sample_rate(song)} gain {practice.gain_for(lufs, peak)}", f"the level and rate: {run.stdout.split(chr(10))[0]}")
        ok(len(x) == round((END - CUE) * SR), f"exactly {END - CUE} s")
    if k == "click alone":
        flac = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", click, "-f", "s16le", "-"], capture_output=True).stdout
        ok(np.array_equal(np.frombuffer(flac, "<i2"), samples(DIR / "old-click.wav")), "the click's file, sample for sample")
        loud = np.flatnonzero(np.abs(x) > 60)
        starts = [int(loud[0]), *(int(b) for a, b in zip(loud, loud[1:]) if b - a > SR // 10)]
        want_at = [round((b - CUE) * SR) for b in BEATS if CUE <= b <= END]
        ok(len(starts) == len(want_at) and all(0 <= a - b <= 2 for a, b in zip(starts, want_at)), f"clicks at {starts}, beats at {want_at}")

# twice round: mpv goes on to the file's end after the last time
for speed in (1.0, 0.8):
    p = {**mixed, "looped": True, "speed": speed}
    out, extra = DIR / "new.wav", ["--ab-loop-count=1"]
    out.unlink(missing_ok=True)
    new({"playback": p, "args": [*pcm(out), *extra], "click": ask, "to_end": True})
    got, want = out.read_bytes(), old(DIR / "old.wav", p, extra)
    again = old(DIR / "old.wav", p, extra)
    x = heard(out)
    whole = round((n / SR - CUE + END - CUE) * SR / speed)
    ok(got == want, f"the loop at {speed}: {len(x)} samples, {'the same bytes' if got == want else 'DIFFERENT'}; the old one twice: {'same' if want == again else 'different'}; {len(x) - whole:+d} samples from exact")

# changed while it plays, with nothing heard
steps = [{"wait_ms": 300, "speed": 0.85}, {"guide": 1.0}, {"mix": {"guide": 0.25, "stems": [{"path": drums, "level": 0.1}, {"path": vocals, "level": 0.0}], "main": 0.6}},
         {"mix": {"guide": None, "stems": [{"path": drums, "level": 0.1}, {"path": vocals, "level": 0.0}], "main": 0.6}}, {"mix": {"guide": 0.25, "stems": [], "main": 1.0}}, {"pause": True}, {"pause": False}]
run = new({"playback": {**mixed, "looped": True}, "args": ["--ao=null"], "click": ask, "steps": steps})
lines = run.stdout.strip().split("\n")[1:]
m = practice.Mpv(song, CUE, END, 1.0, -3.2, ao=(["--ao=null"], {}), sock=DIR / "old.sock", click=click, guide=(guitar, 0.5), stems=[(drums, -0.4), (vocals, 0.25)], main=0.8)
for k, s in enumerate(steps):
    took = True
    if "speed" in s:
        m.set_speed(s["speed"])
    if "guide" in s:
        took = m.set_guide(s["guide"])
    if "mix" in s:
        took = m.set_mix(s["mix"]["guide"], [(x["path"], x["level"]) for x in s["mix"]["stems"]], s["mix"]["main"])
    graph = m.command("get_property", "lavfi-complex")
    at, rest = lines[k].split(" ", 2)[1:] if k < len(lines) else ("-1", "")
    ok(CUE <= float(at) <= END and rest == f"took {str(took).lower()} graph {graph}", f"live change {k}: at {at}, {rest[:60]}")
m.close()
r = new({"playback": base, "args": ["--no-such-thing"]})
try:
    practice.Mpv(song, CUE, END, 1.0, -3.2, ao=(["--no-such-thing"], {}), sock=DIR / "old.sock", loop=False)
    why = ""
except RuntimeError as e:
    why = str(e)
ok(r.returncode == 1 and r.stderr.strip() == why, f"an mpv that won't start: {why}")
ok(not (DIR / "new.sock").exists(), "no socket left")
print(f"{bad} wrong")
sys.exit(bad > 0)
