"""How far a Short's pictures are from its sound: made-up sessions whose truth is known to the millisecond, made into Shorts by the Python and by
Blood, and read back off the finished Shorts.

    python sync.py FILM-PROGRAM WORK [short|long [FROM:TO]]      (short: ten Takes of 10 s; long: four of 59 s, as long as a Short can be, half a minute each)

Every camera's picture is the time itself: sixteen bars, the Take's milliseconds in Gray code. A camera has a clock of its own (up to 100 ppm
off), a frame rate, a moment it starts at, and a sound that begins before or after its picture, as a stream joined in the middle does.

An error is how long after its moment a picture first shows: over zero the picture is late (the sound early), under zero the sound is late. The
Short has 60 pictures a second, so half of one, 8.3 ms, can't be avoided for any camera. A picture of a 30 fps camera then stays for 33.3 ms, so
at a moment between two it's up to that much older: half its own frame, 16.7 ms, either side of the middle.
"""
import json
import os
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path[:0] = [str(HERE), str(REPO)]
import clips  # noqa: E402

FILM, WORK = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
RATE, FPS, BITS, LIMIT = 48000, 60, 16, 1000 / 60
CUE, LEAD = 2.0, 0.25
R = np.random.default_rng(20)
ENV = {"PATH": "/usr/bin", "SHORTS_NO_WORKER": "1", "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8", "PYTHONPATH": os.environ.get("PYTHONPATH", "")}
CAMERAS = {"fretboard": ("ts", "fretboard"), "picking": ("ts", "picking"), "wide": ("mkv", "wide")}


def wav(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes((np.clip(np.stack([x, x], 1), -1, 1) * 32767).astype("<i2").tobytes())


def frames(times, wide):
    """The Take's time in each picture (s), as bars."""
    ms = np.clip(np.round(times * 1000), 0, (1 << BITS) - 1).astype(np.int64)
    gray = ms ^ (ms >> 1)
    h, w = (180, 320) if wide else (320, 180)
    row = np.arange(h) * BITS // h
    return ((gray[:, None] >> (BITS - 1 - row)[None, :]) & 1).astype(np.uint8)[:, :, None].repeat(w, 2) * 255


def camera(path, heard, seconds, late, ppm, fps, sound_after, picture_after):
    """`late`: s the camera ran before the Take's sound began. Its clock is `ppm` fast. Its file begins with whichever stream is first."""
    k = 1 + ppm * 1e-6
    wide = path.suffix == ".mkv"
    n = int((seconds + late + 0.3 - picture_after) * fps)
    at = picture_after + np.arange(n) / fps  # on its own clock
    truth = at / k - late
    first = int(np.argmax(truth >= 0)) if truth[0] < 0 else 0
    shown = frames(np.maximum(truth, 0), wide)
    t = sound_after + np.arange(int((seconds + late + 0.3 - sound_after) * RATE)) / RATE
    x = np.interp(t / k - late, np.arange(len(heard)) / RATE, heard, left=0, right=0) + R.normal(0, 0.001, len(t))
    wav(path.with_suffix(".wav"), x)
    size = f"{shown.shape[2]}x{shown.shape[1]}"
    codec = ["-c:v", "mjpeg", "-q:v", "4", "-pix_fmt", "yuvj420p", "-c:a", "flac"] if wide else ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-g", str(int(fps)), "-pix_fmt", "yuv420p", "-c:a", "aac", "-f", "mpegts"]
    p = subprocess.Popen(["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", size, "-r", str(fps), "-i", "pipe:0",
                          "-itsoffset", str(sound_after), "-i", str(path.with_suffix(".wav")), "-map", "0:v", "-map", "1:a", "-threads", "2", "-fps_mode", "passthrough", "-vf", f"settb=1/90000,setpts=PTS+{picture_after}/TB", "-enc_time_base", "1/90000", *codec, str(path)], stdin=subprocess.PIPE)
    p.communicate(shown.tobytes())
    if p.returncode:
        sys.exit("a made-up camera failed")
    path.with_suffix(".wav").unlink()
    return first


def session(k, seconds, cams):
    """One Take in a HOME: its rig's sound, its Record and its cameras. -> (HOME, Take)"""
    at = WORK / f"python-{k}"
    shutil.rmtree(at, ignore_errors=True)
    shorts, records = at / "Music/fcb-rig/shorts", at / "Projects/shorts/records"
    d = shorts / f"takes/time-{k}/20260101-000000"
    for x in (d, records, shorts / "sections", at / ".config/guitarmood", at / ".local/share"):
        x.mkdir(parents=True, exist_ok=True)
    r = np.random.default_rng(100 + k)
    part = [(t, r.choice([110.0, 146.83, 196.0, 246.94, 329.6])) for t in np.cumsum(r.choice([0.17, 0.25, 0.31], int((seconds + 4) / 0.16))) if t < seconds + 3.5]
    song = clips.plucks(seconds + 4, part, 0.4, seed=k)
    lead = np.zeros(int(LEAD * RATE))
    record = np.concatenate([lead, song[int(CUE * RATE):int((CUE + seconds) * RATE)]])
    guitar = np.concatenate([lead, clips.plucks(seconds, [(t - CUE, f) for t, f in part], 0.35, late=0.01, seed=50 + k)])
    for name, x in (("Rig_Print", guitar), ("DI", guitar * 0.6), ("Record_Print", record)):
        wav(d / f"rig-{name}-1.wav", x)
    (records / "backing").mkdir()
    for x, to in ((song, "lanterns.flac"), (clips.plucks(seconds + 4, [(t, 82.41) for t, _ in part], 0.25, seed=70 + k), "backing/lanterns.no-guitar.flac")):
        wav(records / "x.wav", x)
        subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(records / "x.wav"), str(records / to)], check=True)
        (records / "x.wav").unlink()
    section = {"id": f"time-{k}", "name": f"Time {k}", "record": str(records / "lanterns.flac"), "cue": CUE, "first_note": CUE + 0.2, "end": CUE + seconds, "bpm": 120}
    (shorts / f"sections/time-{k}.json").write_text(json.dumps(section))
    (shorts / "section.json").write_text(json.dumps(section))
    specs = []
    for name, how in cams.items():
        end, role = CAMERAS[name]
        camera(d / f"{name}.{end}", guitar * 0.5 + record * 0.2, seconds + LEAD, **how)
        specs.append({"name": name, "role": role, **({"kind": "v4l2", "device": "/made/up", "fps": 30} if end == "mkv" else {"kind": "srt", "port": 9001 + len(specs)})})
    (shorts / "angles.json").write_text(json.dumps(specs))
    (d / "take.json").write_text(json.dumps({"take": 1, "section": section, "recorded": "2026-01-01 00:00:00", "audio": sorted(x.name for x in d.glob("*.wav")),
                                             "angles": {n: f"{n}.{CAMERAS[n][0]}" for n in cams}, "dropped": [], "keeper": True, "short": {"tab": "off"}}, indent=1))
    bl = WORK / f"blood-{k}"
    shutil.rmtree(bl, ignore_errors=True)
    shutil.copytree(at, bl)
    for f in bl.rglob("*.json"):
        f.write_text(f.read_text().replace(str(at), str(bl)))
    b = bl / "Music/fcb-rig/shorts"
    (bl / ".config/guitarmood/film-place.json").write_text(json.dumps({"shorts": str(b), "records": str(bl / "Projects/shorts/records"), "cache": str(bl / ".cache"), "trash": str(bl / ".local/share/Trash"),
                                                                       "wide": 108, "high": 192, "kind": "x264", "silent_ok": True}))
    return (at, d), (bl, b / d.relative_to(shorts))


PYTHON = "import sys, json\nfrom pathlib import Path\nsys.path.insert(0, %r)\nimport render\nrender.SIZE, render.ENCODER, render.check_short = (108, 192), 'x264', lambda *a, **k: {}\nrender.render(Path(sys.argv[1]), rig_live=lambda: False)\n" % str(REPO)


def python(home, d):
    r = subprocess.run(["nice", "-n", "19", sys.executable, "-c", PYTHON, str(d)], env=ENV | {"HOME": str(home), "SHORTS_RECORDS": str(home / "Projects/shorts/records")}, capture_output=True, text=True, timeout=100)
    if r.returncode:
        sys.exit(r.stderr[-1500:])


def blood(home, d):
    for a in (("queue", str(d)), ("renders",)):
        r = subprocess.run(["nice", "-n", "19", str(FILM), f"home:{home}", *a], env=ENV | {"HOME": str(home)}, capture_output=True, text=True, timeout=100)
        if r.returncode or "failed" in r.stdout:
            sys.exit(r.stdout[-500:] + r.stderr[-500:])


def told(path, vf=""):
    """-> the time each picture of a file says (s)."""
    out = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", "0:v:0", "-fps_mode", "passthrough", "-vf", f"{vf}scale=8:{BITS * 8}:flags=area,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    x = np.frombuffer(out, np.uint8).reshape(-1, BITS, 8, 8)[:, :, 3:5, 2:6].mean((2, 3)) > 127
    v = np.zeros(len(x), np.int64)
    last = np.zeros(len(x), np.int64)
    for i in range(BITS):
        last = last ^ x[:, i]
        v = v * 2 + last
    return v / 1000


def errors(d):
    """-> {camera: [ms, one a picture that first shows]} of a finished Short, and how far its sound is from the Take's (ms)."""
    rep = json.loads((d / "short.json").read_text())
    says, out, start = told(d / "short.mp4"), {}, rep["timeline"]["start"] if "start" in rep["timeline"] else rep["timeline"]["take_start"]
    for c in rep["cuts"]:
        a, b = round(c["start"] * FPS), round(c["end"] * FPS)
        for n in range(a + 1, min(b, len(says))):
            if says[n] != says[n - 1] and says[n] > 0:
                out.setdefault(c["angle"], []).append((start + c["src"] + (n - a) / FPS - says[n]) * 1000)
    import render
    got = render.decode(d / "short.mp4", 0, None, 1)[:, 0]
    c = max(rep["cuts"], key=lambda c: c["end"] - c["start"])
    i, n = round(c["start"] * RATE), round(min(c["end"] - c["start"], 6) * RATE)
    rig = render.decode(d / "rig-Rig_Print-1.wav", start + c["src"], n / RATE, 1)[:, 0]
    return out, render.xcorr(got[i:i + n], rig, RATE, 0.2)[0] * 1000, rep


def cases(what):
    clock = {"short": [0, 100, -100, 50, -50, 0, 100, -100, 30, 0], "long": [100, -100, 0, 60]}[what]
    for k, ppm in enumerate(clock):
        u = lambda a, b: round(float(R.uniform(a, b)), 4)  # noqa: B023,E731
        yield k + (100 if what == "long" else 0), 59.0 if what == "long" else 10.0, {
            "fretboard": {"late": u(0.3, 3), "ppm": ppm, "fps": 60 if k % 3 else 30, "sound_after": 0.0, "picture_after": u(0, 0.25) if k % 2 else 0.0},
            "picking": {"late": u(0.3, 3), "ppm": -ppm, "fps": 60 if k % 2 else 59.94, "sound_after": u(0, 0.2) if k % 2 else 0.0, "picture_after": 0.0},
            "wide": {"late": u(0.3, 3), "ppm": ppm, "fps": 30, "sound_after": u(0, 0.2), "picture_after": 0.0}}


def main():
    from concurrent.futures import ThreadPoolExecutor
    WORK.mkdir(parents=True, exist_ok=True)
    wrong = 0
    worst = {}
    some = slice(*map(int, sys.argv[4].split(":"))) if len(sys.argv) > 4 else slice(None)
    for k, seconds, cams in list(cases(sys.argv[3] if len(sys.argv) > 3 else "short"))[some]:
        py, bl = session(k, seconds, cams)
        with ThreadPoolExecutor(2) as two:
            list(two.map(lambda f: f[0](*f[1]), ((python, py), (blood, bl))))
        for who, (_, d) in (("Python", py), ("Blood", bl)):
            err, sound, rep = errors(d)
            line = []
            for name, how in cams.items():
                a = rep["angles"][name]
                # the first picture of the very file says when it was taken, whichever of them the Short shows
                file = told(d / f"{name}.{CAMERAS[name][0]}")
                i = int(np.argmax(file > 0))
                placed = (a["offset"] + a["video_start"] + np.array([i, len(file) - 1]) / how["fps"] - file[[i, -1]]) * 1000
                e = np.array(err.get(name, [])) - sound  # against what is heard
                most = max(np.abs(placed).max(), np.abs(e).max() if len(e) else 0)
                worst[who, name] = max(worst.get((who, name), 0), most)
                bad = most > LIMIT or a["method"] != "audio"
                wrong += bad and who == "Blood"
                line.append(f"{name} {how['fps']} fps {how['ppm']:+} ppm: placed {placed[0]:+.1f}..{placed[1]:+.1f}" + (f", shown {e.min():+.1f}..{e.max():+.1f} (mean {e.mean():+.1f}) of {len(e)}" if len(e) else ", not shown")
                            + f", padding {a['video_start'] * 1000:.1f}, sure {a['confidence']}" + (" WRONG" if bad else ""))
            wrong += abs(sound) > 3 and who == "Blood"
            print(f"{k} {who}: sound {sound:+.2f} ms\n   " + "\n   ".join(line), flush=True)
        for h, _ in (py, bl):
            shutil.rmtree(h)
    print("the worst, ms:", {f"{a} {b}": round(float(v), 1) for (a, b), v in worst.items()})
    print(f"{wrong} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
