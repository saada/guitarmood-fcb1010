"""Golden data for blood/filming: inputs and answers of today's cues.py, angles.py, render.py, qc.py, filming.py,
pipeline.py and studio.py. One case a line: {"f": function, "in": its input, "want": its answer as compact JSON text}.

    PYTHONPATH=.:guitarmood/src python blood/golden/filming/make.py [--check]

Everything here is made up. No command runs: subprocess is replaced by a recorder.
"""
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
os.environ["HOME"] = tempfile.mkdtemp()
os.environ["SHORTS_ENCODER"], os.environ["SHORTS_CODEC"] = "x264", "h264"
sys.path.insert(0, str(HERE.parents[2]))
import numpy as np  # noqa: E402

import angles  # noqa: E402
import cues  # noqa: E402
import filming  # noqa: E402
import pipeline  # noqa: E402
import qc  # noqa: E402
import render  # noqa: E402
import studio  # noqa: E402

R = random.Random(131)
CASES = []
RAN = []


def record(cmd, **_):
    RAN.append([str(c) for c in cmd])
    return SimpleNamespace(returncode=1, stdout=b"", stderr="", args=cmd)


def dumps(x):
    return json.dumps(x, separators=(",", ":"), ensure_ascii=False)


def case(f, inp, want):
    CASES.append(json.dumps({"f": f, "in": inp, "want": dumps(want)}, separators=(",", ":"), ensure_ascii=False))


def ran(fn, *a, **k):
    """The commands `fn` would have run."""
    RAN.clear()
    try:
        fn(*a, **k)
    except Exception:  # noqa: BLE001 - nothing ran, so nothing was made
        pass
    return [list(c) for c in RAN]


def u(a, b, d=4):
    return round(R.uniform(a, b), d)


def make_cues():
    case("cues.names", {}, cues.names())
    case("cues.words", {}, [[k, v] for k, v in cues.WORDS.items()])
    for s in [x / 100 for x in range(40, 111)]:
        case("cues.speed", {"x": s}, cues.speed_cue(s))
    peaks = iter([-3.0, -0.13, -7.255, -20.0, -31.4])
    old, cues.peak_db = cues.peak_db, lambda p: next(peaks)
    cmds = ran(cues.render, None, "/tmp/cues")
    cues.peak_db = old
    n = len(cues.CHIMES)
    for i, c in enumerate(cmds[:n]):
        case("cues.chime", {"i": i, "out": c[-1]}, c)
    for c, p in zip(cmds[n:], [-3.0, -0.13, -7.255, -20.0, -31.4]):
        case("cues.flac", {"src": c[5], "dst": c[-1], "x": p}, c)
    for t in ("a.sink", None):
        case("cues.play", {"target": t, "file": "/c/kept.flac"}, ["pw-play", *(["--target", t] if t else []), "/c/kept.flac"])


SPECS = [{"name": n, "kind": "srt", "port": p, **x} for n, p, x in [
    ("fretboard", 9001, {}), ("picking", 9002, {"rotate": 90, "crop": "left"}), ("neck-2", 12345, {"latency_ms": 80, "rotate": 180}), ("Pick", 65535, {"crop": "top"})]] + [
    {"name": "wide", "kind": "v4l2", "device": "/dev/v4l/by-id/cam-video-index0", "size": "1920x1080", "fps": 30, "audio": "hw:CARD=CAM"},
    {"name": "side", "kind": "v4l2", "device": "/dev/video0", "rotate": 270, "crop": "bottom", "role": "picking"},
    {"name": "desk", "kind": "v4l2", "device": "/dev/video1", "crop": "right", "role": "nonsense", "size": "1280x720", "fps": 60},
    {"name": "odd", "kind": "v4l2", "device": "/dev/video1", "crop": "middle"}]


def make_angles():
    for s in SPECS:
        a = angles.make(s)
        case("angles.role", s, angles.role_of(s))
        case("angles.record", {"spec": s, "file": "/t/a.mkv"}, a.record_args(Path("/t/a.mkv")))
        if s["kind"] == "srt":
            case("angles.relay", s, a.relay_args())
        for w, h in ((1080, 1920), (270, 480)):
            case("angles.filter", {"spec": s, "w": w, "h": h}, angles.vertical_filter(s, w, h))
        for t in (5.0, 2.5):
            with tempfile.TemporaryDirectory() as d:
                got = ran(angles.snapshot, s, Path(d) / "x.jpg", t)
            tmp = got[0][-1]
            case("angles.snapshot", {"spec": s, "tmp": "/t/.x.part.jpg", "timeout": t}, [["/t/.x.part.jpg" if c == tmp else c for c in g] for g in got])
    for err in ("", "x\nDevice or resource BUSY", "Connection timed out\n", "a timeout", "No such file or directory", "first\nSecond Line " + "z" * 200):
        old = subprocess.run
        subprocess.run = lambda *a, **k: SimpleNamespace(returncode=1, stderr=err)
        with tempfile.TemporaryDirectory() as d:
            why = angles.snapshot(SPECS[-1], Path(d) / "x.jpg")[1]
        subprocess.run = old
        case("angles.why", {"text": err}, why)
    a, b = SPECS[0], SPECS[4]
    for specs in ([], SPECS[:3], [a, a], [a, {**a, "name": "other"}], [{**a, "port": 80}], [{**a, "port": None}], [{**a, "name": "two words"}], [{**a, "name": "-x"}],
                  [{**a, "name": None}], [{**b, "rotate": 45}], [{**b, "kind": "ndi"}], [{**a, "name": " Wide "}, b], [{**a, "port": 1024}], [{**a, "port": 1025}],
                  [{**a, "port": 65536}], [{**a, "rotate": 0}]):
        with tempfile.TemporaryDirectory() as d:
            try:
                angles.save(Path(d) / "angles.json", specs)
                want = None
            except ValueError as e:
                want = str(e)
        case("angles.problem", {"specs": specs}, want)


def grids():
    yield [], 0.0, 30.0
    yield [], 1.5, 3.0
    yield [1.0, 3.0], 0.0, 9.5
    for _ in range(40):
        bar, t0, n = R.uniform(0.7, 7.5), R.uniform(-4, 1), R.randint(3, 40)
        g = [t0 + bar * k + R.gauss(0, 0.004) for k in range(n)]
        if R.random() < 0.2:
            R.shuffle(g)
        yield g, R.choice([0.0, 0.0, u(0, 6)]), R.uniform(8, 60)


def a_mix(n):
    return [round(R.gauss(0, 0.2) * (0.1 if (i // 97) % 3 else 1), 4) for i in range(n)]


def make_render():
    for g, a, b in grids():
        ps = render.phrases(np.array(g), a, b)
        case("render.phrases", {"grid": g, "a": a, "b": b}, [[float(x), float(y)] for x, y in ps])
        case("render.windows", {"grid": g, "a": a, "b": b}, [[float(x), float(y)] for x, y in render.hook_windows(np.array(g), a, b)])
        for fg in (0.0, u(0, 1), u(0, 9)):
            h = {"start": u(0, 20), "end": 0}
            h["end"] = h["start"] + u(1, 2)
            p = render.hook_plan(h, np.array(g), b, fg)
            case("render.plan", {"hook": [h["start"], h["end"]], "grid": g, "duration": b, "first": fg}, p)
        segs = p["segments"]
        case("render.out", {"segments": segs, "grid": g}, [float(x) for x in render.out_downbeats(segs, np.array(g))])
        us = [u(-1, 60) for _ in range(6)]
        case("render.src", {"segments": segs, "us": us}, [render.src_of(segs, x) for x in us])
    roles = ["fretboard", "picking", "wide"]
    for _ in range(110):
        t, ps = 0.0, []
        for i in range(R.randint(1, 14)):
            e = t + u(2, 7)
            ps.append({"start": t, "end": e, "density": R.choice([0.5, 1.99, 2.0, 4.0, 5.99, 6.0, 9.0]), "steady": R.choice([0.0, 0.59, 0.6, 0.9])})
            if R.random() < 0.3:
                ps[-1]["role"] = R.choice(roles)
            t = e
        an = [{"name": f"cam{R.randint(0, 9)}{k}", "role": R.choice(roles + ["roof"]), "start": R.choice([-1.0, 0.0, u(0, t)]), "end": R.choice([t, t + 1, u(0, t)])}
              for k in range(R.randint(1, 4))]
        case("render.roles", {"phrases": ps}, [render.role_for(p, i, len(ps)) for i, p in enumerate(ps)])
        case("render.cuts", {"phrases": ps, "angles": an}, [list(c) for c in render.cut_list(ps, an)])
    case("render.cuts", {"phrases": [], "angles": []}, [])
    old = render.onsets
    for _ in range(6):
        rate, di, on, t = 200, a_mix(2400), [], 0.0
        while t < 12:
            t += R.choice([0.11, 0.125, 0.4]) + u(0, 0.02)
            on.append(t)
        bounds = [(0.0, 3.25), (3.25, 6.0), (6.0, 6.2), (6.2, 13.0), (13.0, 14.0)]
        render.onsets = lambda x, r: np.array(on)
        case("render.features", {"bounds": bounds, "onsets": on, "di": di, "rate": rate}, render.phrase_features(bounds, np.array(di), rate))
    render.onsets = old
    for k in range(60):
        wins = [(round(a, 4), round(a + 1.5, 4)) for a in np.arange(0, 20, R.choice([0.5, 1.0, 2.0])).tolist()]
        exp = None if k % 4 == 0 else [u(0, 21) for _ in range(R.randint(0, 60))]
        off = u(-0.1, 0.1)
        on = [x + off + R.gauss(0, 0.03) for x in exp if R.random() < 0.8] if exp else [u(0, 21) for _ in range(R.randint(0, 50))]
        clips = [u(0, 21) for _ in range(R.randint(0, 3))]
        got = render.rate_hooks(wins, on, exp, clips)
        case("render.hooks", {"windows": wins, "onsets": on, "expected": exp, "clips": clips, "a": 0.0},
             [{k_: h[k_] for k_ in ("start", "end", "density", "expected", "hits", "missed", "share", "clipped", "score", "early")} for h in got])
    for n in ("rig-Rig_Print-1", "Rig Print-1", "rig-DI-2", "Record Print", "rig-Record_Print-1", "DI", "audition", "Guitar DIY", "  x  ", "di.di", "Rig-Print DI"):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / f"{n}.wav").touch()
            got = render.audio_files(d)
        case("render.part", {"text": n}, next((k for k, v in got.items() if v), ""))
    old, subprocess.run = subprocess.run, record
    for a, d, ch, sr in ((0.0, None, 1, 16000), (12.3456789, 23.0, 2, 48000), (0, 1 / 3, 1, 48000)):
        case("render.decode", {"path": "/t/x.wav", "start": a, "duration": d, "channels": ch, "rate": sr}, ran(render.decode, "/t/x.wav", a, d, ch, sr)[0])
    case("render.index", {"path": "/t/wide.ts", "out": "/w/wide.mkv"}, ran(render._indexed, Path("/t/wide.ts"), "/w")[0])
    lufs, wav = render.loudness, render.write_wav
    render.write_wav = lambda p, *a, **k: p
    for x in (-23.4, -14.0, -9.87654, -31.0005):
        render.loudness = lambda *a, **k: (x, -1.0)
        chain = ran(render._master, None, Path("/w"))[0]
        case("render.master", {"x": -14.0 - x, "rate": 48000}, chain[chain.index("-af") + 1])
    render.loudness, render.write_wav = lufs, wav
    old_p, old_v = studio.pausable, render._VAAPI
    studio.pausable = lambda cmd, *a, **k: (record(cmd), SimpleNamespace(returncode=0))[1]
    for k in range(24):
        kind, size = R.choice(["x264", "vaapi"]), R.choice([(1080, 1920), (270, 480)])
        render.SIZE = size
        an = {s["name"]: {"path": f"/w/{s['name']}.mkv", "offset": u(-3, 3), "spec": s} for s in SPECS}
        shots, t = [], 0.0
        for _ in range(R.randint(1, 7)):
            e = t + round(R.uniform(1, 6) * 60) / 60
            shots.append((t, e, R.choice(SPECS)["name"], u(0, 50)))
            t = e
        with tempfile.TemporaryDirectory() as d:
            over = R.choice([None, "work/tab.ass", "work/it's: a.ass"])
            tl = {"take_start": u(0, 4), "duration": t}
            cmd = ran(render._encode, Path(d), tl, shots, an, Path("/w/master.wav"), Path(d) / "work" if False else Path(d), lambda *a: None, lambda: False, 1.0,
                      overlay=f"{d}/{over}" if over else None, kind=kind)[0]
            cmd = [c.replace(d, "/w") for c in cmd]
        case("render.encode", {"shots": [{"start": a, "end": b, "src": s, "path": an[n]["path"], "offset": an[n]["offset"], "spec": an[n]["spec"]} for a, b, n, s in shots],
                               "take_start": tl["take_start"], "duration": t, "master": "/w/master.wav", "work": "/w", "out_name": "short.mp4", "overlay": over, "kind": kind,
                               "width": size[0], "height": size[1]}, cmd)
    render.SIZE = (1080, 1920)
    studio.pausable, subprocess.run = old_p, old


def build():
    old, subprocess.run = subprocess.run, record
    make_cues()
    make_angles()
    subprocess.run = old
    make_render()
    for name in ("make_qc", "make_filming", "make_pipeline", "make_studio", "make_tab"):
        if name in globals():
            globals()[name]()


if __name__ == "__main__":
    build()
    out, new = HERE / "cases.jsonl", "\n".join(CASES) + "\n"
    if "--check" in sys.argv:
        same = out.read_text() == new
        print("cases.jsonl matches the Python" if same else "cases.jsonl differs from the Python")
        sys.exit(0 if same else 1)
    out.write_text(new)
    print(f"{len(CASES)} cases, {len(new.encode())} bytes")
