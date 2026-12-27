"""The record's guitar under the Backing in Gig: is mpv's sum of the two the record, does turning it while it plays cut or click, and does a jump keep it?
Made-up songs only, into files (--ao=pcm), no sound device.

    python experiments/d157/mix.py SCRATCH        (needs numpy, ffmpeg and mpv; about a minute) -> mix.csv on stdout
"""

import json
import os
import socket
import subprocess
import sys
import time

import numpy as np

os.makedirs(sys.argv[1], exist_ok=True)
os.chdir(sys.argv[1])
os.environ["PWD"] = os.getcwd()  # mpv goes by it
R, S = 48000, 20
STRETCH = "scaletempo2"
# as learning/player.blood writes them
COMPLEX = "[aid1]aformat=channel_layouts=stereo,pan=4.0|c0=c0|c1=c1[b];[aid2]aformat=channel_layouts=stereo,pan=4.0|c2=c0|c3=c1[g];[b][g]amix=inputs=2:normalize=0[ao]"
FILTERS = "@mix:lavfi=[asplit[a][b];[a]pan=stereo|c0=c0|c1=c1[x];[b]pan=stereo|c0=c2|c1=c3,volume@guitar={:.4f}[y];[x][y]amix=inputs=2:normalize=0,volume@all={:.5f}]"
CEILING = 0.7


def song():
    t, rng = np.arange(R * S) / R, np.random.default_rng(1)
    b = np.stack([0.25 * np.sin(2 * np.pi * hz * t) + 0.05 * rng.standard_normal(len(t)) for hz in (110, 113)], 1)
    ring = np.exp(-((t * 4) % 1) * 4)
    g = np.stack([k * ring * np.sign(np.sin(2 * np.pi * hz * t)) for k, hz in ((0.3, 330), (0.2, 331))], 1)
    for name, x in (("b", b), ("g", g), ("r", b + g)):
        raw = np.round(x * 32767).astype("<i2").tobytes()
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(R), "-ac", "2", "-i", "-", f"{name}.flac"], input=raw, check=True)
    return np.abs(b).max(), np.abs(b + g).max()


def read(name):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", name, "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<f4").reshape(-1, 2)


BASE = ["mpv", "--no-config", "--no-video", "--no-terminal", "--ao=pcm", "--audio-format=float"]


def play(*args):
    subprocess.run([*BASE, "--ao-pcm-file=x.wav", *args], check=True)
    return read("x.wav")


def mixed(guitar, gain, *more):
    return play("--audio-files-append=g.flac", f"--lavfi-complex={COMPLEX}", f"--af={FILTERS.format(guitar, gain)},{STRETCH}", *more, "b.flac")


def alone(name, gain, *more):
    return play(f"--af={STRETCH},lavfi=[volume={20 * np.log10(gain)}dB]", *more, f"{name}.flac")


def off_db(x, y):
    """How far x is from y, against y, at the best of three whole-sample shifts."""
    best = 1e9
    for d in (-1, 0, 1):
        a, b = x[1 + d:], y[1:]
        n = min(len(a), len(b)) - 2
        best = min(best, np.sqrt(((a[:n] - b[:n]) ** 2).mean()) / np.sqrt((b[:n] ** 2).mean()))
    return f"{20 * np.log10(max(best, 1e-9)):.1f}"


def tone(x, hz=330, w=12000):
    k = np.arange(w)
    return np.array([2 * abs((x[i:i + w, 0] * np.exp(-2j * np.pi * hz * k / R)).mean()) for i in range(0, len(x) - w, w)])


def live(speed, jump, rewrite):
    """Real time: the guitar from 0 to 100 % in 1 % steps from second 3, and a jump back to second 2 from second 6."""
    if os.path.exists("s.sock"):
        os.remove("s.sock")
    af = FILTERS.format(0, 1) + f",{STRETCH},lavfi=[arealtime]"
    p = subprocess.Popen([*BASE, "--ao-pcm-file=l.wav", "--input-ipc-server=s.sock", "--audio-files-append=g.flac", f"--lavfi-complex={COMPLEX}", f"--af={af}", f"--speed={speed}", "--end=9", "b.flac"])
    while not os.path.exists("s.sock"):
        time.sleep(0.02)
    time.sleep(0.1)
    s = socket.socket(socket.AF_UNIX)
    s.connect("s.sock")
    f = s.makefile("rwb")

    def ask(*c):
        f.write((json.dumps({"command": list(c)}) + "\n").encode())
        f.flush()
        while True:
            r = json.loads(f.readline())
            if "event" not in r:
                return r.get("data")

    def reach(t):
        while (ask("get_property", "time-pos") or 0) < t:
            time.sleep(0.02)

    reach(3)
    for k in range(1, 101):
        f.write((json.dumps({"command": ["af-command", "mix", "volume", f"{k / 100:.5f}", "volume@guitar"]}) + "\n").encode())
        f.flush()
        time.sleep(0.012)
    for _ in range(100):  # their answers, before the next question's
        while "event" in json.loads(f.readline()):
            pass
    if jump:
        reach(6)
        ask("set_property", "pause", True)
        if rewrite:
            ask("set_property", "af", FILTERS.format(1, 1) + f",{STRETCH},lavfi=[arealtime]")
        ask("seek", 2.0, "absolute+exact")
        time.sleep(0.3)
        ask("set_property", "pause", False)
    p.wait()
    return read("l.wav")


def main():
    pb, pr = song()
    g0, g1 = CEILING / pb, CEILING / pr
    print("what,speed,from_s,value,unit")
    for speed in (1.0, 0.8):
        for at in (0, 7.3):
            more = (f"--speed={speed}", f"--start={at}")
            print(f"0 % against the Backing alone,{speed},{at},{off_db(mixed(0, g0, *more), alone('b', g0, *more))},dB", flush=True)
            print(f"100 % against the record,{speed},{at},{off_db(mixed(1, g1, *more), alone('r', g1, *more))},dB", flush=True)
    for pct in range(0, 101, 20):
        p = pct / 100
        x = mixed(p, 1 / ((1 - p) / g0 + p / g1))
        print(f"peak at {pct} % (ceiling {CEILING}),1.0,0,{np.abs(x).max():.4f},of full scale", flush=True)
    r = {v: alone("r", 1.0, f"--speed={v}", "--end=9") for v in (1.0, 0.8)}
    for speed in (1.0, 0.8):
        x, y = live(speed, False, False), r[speed]
        print(f"samples more than without turning,{speed},0,{len(x) - len(y)},samples")
        print(f"guitar after turning it to 100 % against the record,{speed},0,{20 * np.log10(tone(x)[-9:-1].mean() / tone(y)[-9:-1].mean()):.2f},dB", flush=True)
        if speed == 1.0:
            b = alone("b", 1.0, "--end=9")
            d = np.abs(np.diff((x[:len(b)] - b)[:, 1] / 1.0)).max()
            print(f"largest step of the guitar while it turns,{speed},0,{d:.4f},of full scale")
            print(f"largest step of the guitar itself at 100 %,{speed},0,{np.abs(np.diff((y[:len(b)] - b)[:, 1])).max():.4f},of full scale")
    for rewrite in (False, True):
        x = live(1.0, True, rewrite)
        n = 3 * R
        print(f"guitar after a jump ({'filters written again first' if rewrite else 'as it was'}) against the record,1.0,2,{20 * np.log10(tone(x[-n:]).mean() / tone(r[1.0][-n:]).mean()):.1f},dB", flush=True)


main()
