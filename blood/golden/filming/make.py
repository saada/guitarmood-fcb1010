"""Golden data for blood/filming: inputs and answers of today's cues.py, angles.py, render.py, qc.py, filming.py,
pipeline.py and studio.py. One case a line: {"f": function, "in": its input, "want": its answer as compact JSON text}.

    PYTHONPATH=.:guitarmood/src python blood/golden/filming/make.py [--check]

Everything here is made up. No command runs: subprocess is replaced by a recorder.
"""
import json
import os
import random
import shutil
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
CASES, SPLIT = [], []  # SPLIT: where the second file starts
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
    n, tmp = len(cues.CHIMES), str(Path(cmds[0][-1]).parent)  # a new folder every run
    cmds = [[a.replace(tmp, "/tmp/raw") for a in c] for c in cmds]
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
    for _ in range(20):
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
    for _ in range(60):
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
    for _ in range(3):
        rate, di, on, t = 200, a_mix(2400), [], 0.0
        while t < 12:
            t += R.choice([0.11, 0.125, 0.4]) + u(0, 0.02)
            on.append(t)
        bounds = [(0.0, 3.25), (3.25, 6.0), (6.0, 6.2), (6.2, 13.0), (13.0, 14.0)]
        render.onsets = lambda x, r: np.array(on)
        case("render.features", {"bounds": bounds, "onsets": on, "di": di, "rate": rate}, render.phrase_features(bounds, np.array(di), rate))
    render.onsets = old
    for k in range(10):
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
    for k in range(10):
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


def make_openings():
    """The openings of a Section with no beats, from the windows to what short.json gets: numpy's own numbers can't be written there."""
    r = random.Random(11)
    for end, stem in ((30.0, True), (30.0, False), (8.3, True), (2.0, True), (1.4, True), (59.5, True)):
        on = sorted(round(r.uniform(0, end), 3) for _ in range(int(end * 3)))
        exp = [round(t - 0.01, 3) for t in on if r.random() < 0.8] if stem else None
        got = render.rate_hooks(render.hook_windows([], 0.0, end), on, exp, [end / 2])
        case("render.openings", {"grid": [], "a": 0.0, "b": end, "onsets": on, "expected": exp, "clips": [end / 2]},
             json.loads(json.dumps([{k: h[k] for k in ("start", "end", "density", "expected", "hits", "missed", "share", "clipped", "score", "early")} for h in got[:12]])))


def make_reach():
    """Inputs the first round's cases didn't reach."""
    make_openings()
    for k in range(12):
        n = R.randint(3, 9)
        wins = [(2.0 + 2 * i, 3.5 + 2 * i) for i in range(n)]
        lv = [R.choice([-3.04, -3.06, 0.0, -9.5]) for _ in wins]  # the same playing in every window: only the level tells them apart
        on = [a + d for a, _ in wins for d in (0.1, 0.4, 0.9)]
        exp = None if k % 3 else [x - 0.01 for x in on]
        got = render.rate_hooks(wins, on, exp, (), lambda a, b: lv[wins.index((a, b))])
        case("render.levels", {"windows": wins, "onsets": on, "expected": exp, "levels": lv, "a": 0.0}, [[h["start"], h["level_db"], h["score"]] for h in got])
    for name in ("küche", "éCRAN", "ça va-2", "ÜBER ñu", "камера", "カメラ", "o'neil", "a1b"):
        cam = {"name": name, "shown": 3.0, "others": 1}
        case("qc.black", {"cam": cam, "spans": [{"t": 1.0, "s": 0.2}]}, qc.check_black(name, [(1.0, 0.2)], 3.0, 1))
        s = {"name": name, "kind": "srt", "port": 9001}
        for ok in (True, False):
            shot = {"ok": ok, "why": "", "thumb": "", "luma": 20.0, "gray": []}
            case("pre.camera", {"spec": s, "shot": shot, "before": []}, filming.check_camera(s, shot, None))
        case("angles.problem", {"specs": [s]}, f"an Angle's name is lowercase letters, digits and dashes, not {name!r}" if name != "a1b" else None)
        case("angles.role", s, angles.role_of(s))
    for err in ("é" * 200, "x" * 100 + "ü" * 90, "first\rlast one", "a\r\nLAST", "one\u2028two"):
        old = subprocess.run
        subprocess.run = lambda *a, **k: SimpleNamespace(returncode=1, stderr=err)  # noqa: B023
        with tempfile.TemporaryDirectory() as d:
            why = angles.snapshot(SPECS[-1], Path(d) / "x.jpg")[1]
        subprocess.run = old
        case("angles.why", {"text": err}, why)
    for m in (-0.04, 0.04):
        case("qc.balance", {"x": m, "intent": None, "source": ""}, qc.check_balance(m, None))
        case("qc.peak", {"x": m}, qc.check_true_peak(m))


def make_qc():
    def st(xs):
        return [{"t": t, "s": s} for t, s in xs]
    inf = float("-inf")
    for v in (None, {"width": 1080, "height": 1920, "fps": 60.0, "codec": "h264"}, {"width": 1920, "height": 1080, "rotation": 90, "fps": 60.04, "codec": "h264"},
              {"width": 1920, "height": 1080, "fps": 29.97, "codec": "hevc"}, {"width": 720, "height": 1280, "rotation": 180, "fps": 59.94, "codec": "h264"}):
        for a in ("aac", "opus", None):
            case("qc.format", {"video": v, "sound": a}, qc.check_format({"video": v, "audio": {"codec": a} if a else None}))
    for s in (None, 4.0, 24.999, 25.0, 30.0, 30.09, 30.105, 29.4, 29.5, 55.0, 55.1, 60.0, 60.01, u(20, 60)):
        for e in (0.0, 30.0, 55.05, u(20, 60)):
            case("qc.duration", {"x": s, "expected": e}, qc.check_duration(s, e))
    for x in (None, -14.0, -13.0, -15.0, -14.99, -16.0, -12.0, -11.25, -30.05, u(-20, -8), u(-20, -8)):
        case("qc.loudness", {"x": x}, qc.check_loudness(inf if x is None else x))
    for x in (None, -3.2, -1.0, -0.8, -0.79, -0.04, 0.0, 0.01, 1.25, u(-2, 1)):
        case("qc.peak", {"x": x}, qc.check_true_peak(inf if x is None else x))
    for n in (None, 0, 1, 2, 9, 10, 33):
        for hot in (0, 1, 7):
            f = u(0, 130)
            case("qc.clipping", {"events": n, "first": f, "hot": hot}, qc.check_clipping(None if n is None else [(0, 3)] * n, hot, first_at=f))
    for m in (None, -4.0, -4.1, 0.0, 2.95, 4.5, 9.0, 9.3, u(-6, 12), u(-6, 12)):
        for i in (None, 3.0, u(-3, 6), m):
            for src in ("", "no guitar stem"):
                case("qc.balance", {"x": m, "intent": i, "source": src}, qc.check_balance(m, i, src))
    for _ in range(40):
        gaps = [(u(0, 70), R.choice([0.05, 0.1, 0.15, 0.3, 0.45, 1.25])) for _ in range(R.randint(0, 3))]
        cuts = {p: [(u(0, 70), u(0.001, 0.2)) for _ in range(R.choice([0, 0, 1, 2]))] for p in ("Rig Print", "DI")}
        case("qc.silence", {"gaps": st(gaps), "parts": [{"name": k, "spans": st(v)} for k, v in cuts.items()]}, qc.check_silence(gaps, cuts))
        e = [R.choice([None, -9.99, -10.0, -3.25, u(-40, 0)]) for _ in range(3)]
        case("qc.edges", {"tail": e[0], "after": e[1], "head": e[2]}, qc.check_edges(*e))
    for _ in range(60):
        name, shown, others = R.choice(["fretboard", "wide", "cam-2b x", "NECK"]), R.choice([0.0, 3.5, 9.0]), R.choice([0, 1, 2])
        cam = {"name": name, "shown": shown, "others": others}
        dr = [(u(0, 60), R.choice([0.0, 0.004, -0.0166, 0.0167, -0.02, 0.0334, -0.05]), R.choice([7.9, 8.0, 40.0])) for _ in range(R.randint(0, 3))]
        conf, method = R.choice([None, 0.0, 8.2, 19.9, 20.0, 46.5]), R.choice(["audio", "audio", "audio", "clock"])
        case("qc.sync", {"cam": cam, "method": method, "confidence": conf, "drifts": [{"t": a, "lag": b, "conf": c} for a, b, c in dr]},
             qc.check_sync(name, {"method": method, "confidence": conf}, shown, dr, others))
        sp = [(u(0, 60), R.choice([0.05, 0.1, 0.49, 0.5, 0.75, 1.0, 2.25])) for _ in range(R.randint(0, 3))]
        case("qc.frozen", {"cam": cam, "spans": st(sp)}, qc.check_frozen(name, sp, shown, others))
        case("qc.black", {"cam": cam, "spans": st(sp)}, qc.check_black(name, sp, shown, others))
        holes = R.choice([None, [], [(u(0, 60), R.choice([0.02, 0.0999, 0.1, 0.2, 0.25, 0.4]), R.randint(1, 20)) for _ in range(R.randint(1, 3))]])
        n = R.choice([0, 100, 1000, 3000])
        case("qc.dropped", {"cam": cam, "holes": None if holes is None else [{"t": a, "s": b, "missing": c} for a, b, c in holes], "frames": n},
             qc.check_dropped(name, holes, n, shown, others))
    for m in ({"kind": "plain", "rank": 0}, {"kind": "hook", "rank": 0}, {"kind": "hook", "rank": 3}):
        for x in (None, 0.0, 0.24, 0.25, 0.4999, 0.5, 2.0, 2.04, 7.5):
            case("qc.hook_sound", {"x": x, "made": m}, qc.check_hook_sound(x, **m))
            for c in (None, 0.0, 2.0, 2.5):
                for has in (True, False):
                    case("qc.hook_guitar", {"x": x, "close": c, "has_close": has, "made": m}, qc.check_hook_guitar(x, c, has, **m))
        for clicks in ([], [0.5, 1.0], [0.25, 0.75, 1.25, 61.5]):
            case("qc.count_in", {"clicks": clicks, "made": m}, qc.check_count_in(clicks, **m))
        for ex in (None, 0.4, -2.99, 3.0, -5.5, 6.0, 9.25):
            for ms, conf in ((None, 0.0), (12.0, 1.0), (29.9, 1.5), (30.0, 2.0), (60.0, 1.49), (75.5, 3.0)):
                j = None if ex is None else {"seam_db": u(-8, 8), "excess_db": ex}
                case("qc.seam", {"jump": j, "beat_ms": ms, "beat_conf": conf, "made": m}, qc.check_loop_seam(j, ms, m["kind"], m["rank"], conf))
    for t in (None, {"bars": 8, "verified": 8, "events": 91}, {"bars": 8, "verified": 3}, {"bars": 0, "verified": 0, "events": 4}):
        case("qc.tab", {"tab": t}, qc.check_tab(t))
    for t in (-1, 0.0, 9.99, 59.999, 60, 125.5, 3600):
        case("qc.clock", {"x": float(t)}, qc.clock(t))
    for ok, w, p in ((True, 0, []), (True, 2, []), (False, 1, ["Peaks clip"]), (False, 0, ["No sound", "Tab"]), (False, 0, [])):
        case("qc.summary", {"ok": ok, "warnings": w, "problems": p}, qc.summary({"ok": ok, "warnings": ["x"] * w, "problems": p}))
    for _ in range(12):
        n = R.randint(20, 150)
        cuts, t = [], 0.0
        while t < n / 60 + 0.5:
            e = t + u(0.2, 2)
            cuts.append((t, e, R.choice(["wide", "fretboard"])))
            t = e
        mask = [R.random() < 0.9 for _ in range(n)]
        shown = [{"a": a, "b": b, "angle": c} for a, b, c in cuts]
        k = R.choice([1, 2, 5])
        case("qc.spans", {"mask": mask, "cuts": shown, "fps": 60.0, "k": k}, {a: [list(x) for x in v] for a, v in qc.per_angle_spans(np.array(mask), cuts, 60, k).items()})
        diff = [0.01 if R.random() < 0.96 else 0.5 for _ in range(n)]
        black = [R.random() < 0.02 for _ in range(n)]
        s = R.choice([0.05, 0.1, 0.5])
        case("qc.freezes", {"diff": diff, "black": black, "cuts": shown, "fps": 60.0, "x": s},
             {a: [list(x) for x in v] for a, v in qc.frozen_spans(diff, cuts, 60, s, black).items()})
        ts, t = [], u(0, 1)
        for _ in range(R.choice([0, 1, 2, 60])):
            ts.append(t)
            t += R.choice([1, 1, 1, 1, 2, 3.4]) / 30 + u(0, 0.001)
        ws = [(u(0, 1), u(1, 3), u(0, 9)) for _ in range(2)]
        g, shown_n = qc.frame_gaps(np.array(ts), ws)
        case("qc.gaps", {"times": ts, "windows": [{"from": a, "to": b, "at": c} for a, b, c in ws]}, [[[float(a), b, c] for a, b, c in g], shown_n])


def make_filming():
    for e in (30.0, 24.99, 25.0, 55.0, 55.5, 59.5, 59.51, 12.0):
        for fn in (None, 2.0):
            s = {"name": "Riff A", "cue": 1.0, "end": 1.0 + e, **({"first_note": fn} if fn else {})}
            case("pre.section", {"name": s["name"], "seconds": filming.short_seconds(s)}, filming.check_section(s))
    for live in (True, False):
        for st in ("", "recording", "stopping", "pending", "done"):
            for plan in (True, False):
                case("pre.rig", {"live": live, "state": st, "n": 2, "plan": plan}, filming.check_rig(live, {"state": st, "n": 2} if st else None, plan))
    for _ in range(40):
        now = 5000.0
        ev = [{"t": now - R.choice([3.4, 89.5, 90.0, 400.0, 600.0, 601.0]), "kind": R.choice(["drop", "silence", "cut", "load"]), "count": R.choice([0, 1, 1, 4])} for _ in range(R.randint(0, 4))]
        load = R.choice([None, 30, 69, 70, 93])
        case("pre.drops", {"events": ev, "now": now, "load": load}, filming.check_drops(ev, now, load))
    for specs in ([], SPECS[:2], SPECS[3:6]):
        for secs in (20.0, 47.35):
            for free in (3e9, 5.5e9, 8.1e9, 5e10):
                case("pre.disk", {"free": free, "seconds": secs, "kinds": [s["kind"] for s in specs]}, filming.check_disk(free, secs, specs))
    for _ in range(50):
        s = R.choice(SPECS)
        ga, gb = [R.randint(0, 255) for _ in range(24)], None
        if R.random() < 0.7:
            gb = [min(255, max(0, g + R.randint(-90, 90))) for g in ga] if R.random() < 0.6 else [g for g in ga]
        shot = {"ok": R.random() < 0.8, "why": R.choice(["", "busy (recording a Take?)", "not plugged in"]), "thumb": "/t/a.jpg", "luma": R.choice([None, 20.4, 54.96, 55.0, 130.25]), "gray": ga}
        case("pre.camera", {"spec": s, "shot": shot, "before": gb or []}, filming.check_camera(s, shot, gb))
    case("pre.no_cameras", {}, filming.check_no_cameras())
    names = list("BEADGBE")
    for _ in range(70):
        top = R.choice([4.0, 6.0, 12.0])
        rd = {i: R.choice([u(-top, top, 2), 5.0, -10.0, 10.5]) for i in R.sample(range(7), R.choice([0, 1, 6, 7, 7]))}
        lis = R.random() < 0.5
        case("pre.tuning", {"readings": [{"i": i, "cents": c} for i, c in rd.items()], "names": names, "listening": lis}, filming.check_tuning(rd, names, lis))
    for st in (None, {"clipped": 3, "peak_db": 0.0, "p95_db": -12.0, "age_s": 30}, {"clipped": 2, "peak_db": -0.05, "p95_db": -35.1, "age_s": 300}, {"clipped": 0, "peak_db": -6.25, "p95_db": -35.0, "age_s": 90}):
        for db in (None, -40.5, -40.0, -18.5):
            case("pre.di", {"stats": st, "strum": db}, filming.check_di(st, db))
    for st in ({}, {"on": True}, {"on": True, "clients": 1}, {"on": True, "clients": 3}):
        case("pre.remote", {"on": bool(st.get("on")), "clients": st.get("clients", 0)}, filming.check_remote(st))
    for f in range(3):
        for w in range(3):
            case("pre.verdict", {"levels": ["fail"] * f + ["warn"] * w + ["ok"]}, filming.verdict([{"level": x} for x in ["fail"] * f + ["warn"] * w + ["ok"]]))
    for _ in range(60):
        ts = [{"n": k + 1, "state": R.choice(["done", "done", "stopped"]), "dropped": R.choice([[], [], ["wide"]]), "clean": R.random() < 0.5, "score": R.choice([None, 71.0, 71.5, 88.0]),
               "timing": R.choice([None, {"within_25ms": 0.5, "abs_ms": 12.0}, {"within_25ms": 0.5}, {"within_25ms": None, "abs_ms": 9.0}])} for k in range(R.randint(0, 4))]
        b = filming.best_take(ts)
        case("pre.best", {"takes": ts}, filming.take_words(b) if b else None)


def make_pipeline():
    songs = [("riff-a", "Riff A"), ("night-song", "Night Song"), ("x", "")]
    for _ in range(45):
        sid, title = R.choice(songs)
        secs = [{"id": f"s{k}", "name": R.choice([f"{title} intro", f"{title} – solo {k}", f"{title}: · part {k}", "bridge", title or "one", f"{title} -"])} for k in range(R.choice([0, 1, 1, 2, 3]))]
        ps = []
        for s in secs:
            for _ in range(R.choice([0, 1, 3, 6])):
                ps.append({"section": s["id"], "loop": R.choice([None, None, None, "bars 1-2"]), "current": R.random() < 0.8, "clean": R.random() < 0.6,
                           "speed": R.choice([0.5, 0.55, 0.85, 1.0, 1.0, 1.0]), "score": R.choice([71.0, 64.25, 98.5, 100.0, 7.123456789])})
        job = lambda: R.choice([None, {"state": R.choice(["waiting", "paused", "running", "failed", "done"]), "note": R.choice(["", "after the rig"]), "progress": u(0, 1), "error": R.choice(["", "no space"])}])  # noqa: E731
        ts = [{"name": f"t{k}", "dir": f"/takes/{k}", "folder": "f", "section": "s0", "section_name": "Intro", "recorded": R.choice(["2026-01-01", "2026-02-01"]), "kept": R.random() < 0.6,
               "short": R.choice(["", "", "/t/short.mp4"]), "qc": R.choice([None, {"ok": True, "problems": []}, {"ok": False, "problems": ["The guitar input clipped", "The sound drops out"]}, {"ok": False, "problems": []}]),
               "youtube": R.choice([None, None, None, {"privacy": "private", "url": "https://x/1"}, {"privacy": "public", "url": "https://x/2"}]), "job": job()} for k in range(R.choice([0, 0, 0, 1, 3]))]
        plan = R.choice([None, {"main": "s0", "state": R.choice(["ready", "running", "paused", "done"])}, {"main": "gone", "state": "ready"}])
        ready, bj = R.random() < 0.6, job()
        c = pipeline.song_card(sid, "/r.flac", title, "", secs, ps, ts, ready, bj, plan)
        case("pipeline.card", {"id": sid, "title": title, "sections": secs, "passes": [{("part" if k == "loop" else k): v for k, v in p.items()} for p in ps], "takes": ts, "ready": ready, "job": bj, "plan": plan or {}},
             {k: c[k] for k in ("gate", "stages", "lane", "next")})


def make_studio():
    for t in ("Night Song", "  --A/B (live) [2]  ", "***", "", "Ünder 9", "a__b"):
        case("studio.slug", {"text": t}, studio.slug(t))
        case("studio.glob", {"text": t + "a*b?[c]"}, studio.glob_escape(t + "a*b?[c]"))
    for t in (0.0, 9.95, 59.94, 59.96, 60.0, 65.55, 754.25, u(0, 600)):
        case("studio.fmt", {"x": t}, studio.fmt(t))


def make_tab():
    for k in range(8):
        lo = R.randint(1, 7)
        ns = [{"t": u(0, 9), "string": min(7, lo + R.randint(0, 3)), "fret": R.randint(-1 if k == 3 else 0, 19), "tech": R.choice(["", "", "h", "~", "{x}"])} for _ in range(0 if k == 0 else 14)]
        segs = [{"out": 0.0, "src": 4.0, "len": 1.5}, {"out": 1.5, "src": 0.0, "len": 7.25}]
        size, loop, bar = R.choice([(1080, 1920), (270, 480)]), k % 2 == 1, R.choice([0.0, 2.0, 1.1])
        cap, sub = R.choice([("Night Song", "Nobody"), ("A {b}", ""), ("", "")])
        case("tab.script", {"notes": ns, "segments": segs, "duration": 8.75, "caption": cap, "sub": sub, "w": size[0], "h": size[1], "looping": loop, "bar": bar},
             render.tab_ass(ns, segs, 8.75, cap, sub, size, loop, bar or None)[0])


def make_measure():
    # exact, splice too: its double-precision fades land in single precision, far coarser than two sin()s differ
    def snd(n, ch, loud=0.3):
        x = np.array([[round(R.gauss(0, loud) * 4096) / 4096 for _ in range(ch)] for _ in range(n)], np.float32).reshape(n, ch)
        for _ in range(R.randint(0, 3)):
            a, k = R.randrange(max(1, n)), R.choice([2, 3, 8, 60])
            x[a:a + k] = R.choice([0.0, 0.0, 1.0, 2 ** -12])
        return x

    def inp(x, rate, **kw):
        return {"x": [float(v) for v in x.reshape(-1)], "channels": x.shape[1], "rate": rate, **kw}
    for k in range(12):
        ch, rate, n = R.choice([1, 2]), 400, R.choice([0, 3, 200, 250])
        x = snd(n, ch, R.choice([0.3, 0.3, 0.0001]))
        if k == 5:
            x[:] = 0
        case("sound.clips", inp(x, rate), [list(v) for v in qc.clip_events(x)])
        case("sound.silences", inp(x, rate), [list(v) for v in qc.silent_spans(x, rate)])
        case("sound.dropouts", inp(x, rate), [list(v) for v in qc.dropouts(x, rate)])
        case("sound.first_loud", inp(x, rate), qc.first_loud(x, rate))
        on = R.choice([[], [u(0, 1)]])
        case("sound.first_sound", inp(x[:, :1], rate, onsets=on), render.first_sound(x[:, 0], np.array(on), rate))
        if n >= 200:
            db_ = [u(0, n / rate) for _ in range(R.randint(0, 5))]
            case("sound.seam", inp(x, rate, window=0.1), render.seam_level_db(x, rate, 0.1))
            case("sound.jump", inp(x, rate, window=0.1, onsets=db_), render.loop_jump(x, db_, 0.1, rate))
            segs = [{"out": 0.0, "src": 0.25, "len": 0.2}, {"out": 0.2, "src": R.choice([0.0, -0.05]), "len": R.choice([0.3, 0.6])}][k % 2 and 1 or 0:] if k % 5 else [{"out": 0.0, "src": 0.0, "len": 0.4}]
            if segs[0]["out"]:
                segs = [{**segs[0], "out": 0.0}]
            for loop in (True, False):
                for xf in (0.05, 0.0, 0.3):
                    y = render.splice(x, segs, 0.1, rate, xf, loop)
                    case("sound.splice", inp(x, rate, segments=segs, pad=0.1, xfade=xf, looping=loop), [float(v) for v in y.reshape(-1)])
    import studio_analysis
    old = studio_analysis.features
    for k in range(40):
        t0, beat = u(0, 2), u(0.3, 0.8)
        beats = [t0 + beat * i for i in range(R.choice([3, 8, 9, 120]))]
        an = R.choice([None, {"beats": beats, "downbeats": beats[1::4]}, {"beats": beats, "downbeats": beats[1::4]}])
        sec = {"record": "/r/x.flac", "cue": 1.0, "first_note": R.choice([beats[-1] / 2, beats[len(beats) // 2] + u(-0.1, 0.1)]), "bpm": R.choice([None, 0, 120, 97.5])}
        start, dur = R.choice([sec["first_note"], sec["first_note"] - 0.5]), u(5, 50)
        studio_analysis.features = lambda _: an if an else {}["none"]  # noqa: B023
        t, src = render.bar_grid(sec, start, dur)
        case("sound.bars", {"first": sec["first_note"], "start": start, "duration": dur, "analysis": an, "bpm": float(sec["bpm"] or 0)}, [[float(v) for v in t], src])
    studio_analysis.features = old
    old = subprocess.run
    for rep in ("  Integrated loudness:\n    I:         -14.2 LUFS\n    Threshold: -24.4 LUFS\n\n  True peak:\n    Peak:       -1.1 dBFS\n",
                "I: -70.0 LUFS\n    I:   -inf LUFS\n Peak:  -inf dBFS\n", "    I:         nan LUFS\n    Peak:   0.3 dBFS", "nothing", "I:  -3.0 LUFS\n"):
        subprocess.run = lambda cmd, **_: (record(cmd), SimpleNamespace(stderr=rep.encode(), returncode=0))[1]  # noqa: B023
        try:
            got = [None if v == float("-inf") else v for v in render.loudness(path="/t/m.wav")]
        except render.RenderError:
            got = "nothing"
        case("sound.loudness", {"text": rep}, got)
    case("sound.loudness_args", {"text": "/t/m.wav"}, RAN[-1])
    subprocess.run = record
    for ch in (1, 2):
        case("sound.wav_args", {"text": "/t/m.wav", "rate": 48000, "channels": ch}, ran(render.write_wav, "/t/m.wav", np.zeros((4, ch)), 48000)[0])
    subprocess.run = old
    for _ in range(20):
        ev = [{"live": R.random() < 0.9, "pitched": R.random() < 0.9, "string": R.choice([None, -1, 0, 1, 1, 2]), "cents": R.choice([None, u(-20, 20, 1), u(-20, 20, 1)])} for _ in range(R.randint(0, 45))]
        acc = {}
        for e in ev:
            filming.fold_tuning(acc, {"live": e["live"], "pitched": e["pitched"], "string": e["string"], "stringCents": e["cents"]})
        case("pre.fold", {"events": ev}, [[[i, xs] for i, xs in acc.items()], [[i, c] for i, c in filming.tuning_readings(acc).items()]])
    for _ in range(12):
        xs = [R.choice([-30.0, -14.0, -12.5, None]) for _ in range(R.randint(0, 5))]
        case("qc.verdict", {"xs": xs}, qc.verdict([qc.check_loudness(x) for x in xs]))


ROOT = "/tmp/blood-filming-golden"  # both sides work in this scratch folder


def tree():
    return {str(p.relative_to(ROOT)): p.read_text() for p in sorted(Path(ROOT).rglob("*")) if p.is_file()}


def make_files():
    import shutil as sh

    import history
    import practice
    st = {}
    keep = (studio.RECORDS, practice.SECTION, studio.meta, studio.suggest_sound, studio.worker_alive, studio.ensure_worker, history.record, studio.time)
    studio.RECORDS, practice.SECTION = Path(ROOT) / "records", Path(ROOT) / "shorts/section.json"
    studio.meta, studio.suggest_sound = lambda p: {"duration": st["duration"]}, lambda s: st["suggested"]
    studio.worker_alive, studio.ensure_worker = lambda: st["worker"], lambda s=None: False
    studio.time = SimpleNamespace(time=lambda: st["now"])
    history.record = lambda kind, title, paths, **k: st.update(history=title)
    snd = [None, {"bank": 2, "switch": 3, "pc": 12, "name": "Glass “Clean” é🎸"}, {"bank": 1, "switch": 4, "pc": None, "name": ""}, {"bank": None, "switch": 1}, {"bank": 0, "switch": 5, "why": "tags"}]
    for _ in range(10):
        sh.rmtree(ROOT, ignore_errors=True)
        Path(ROOT, "records").mkdir(parents=True)
        for f in ("riff-a.flac", "night.MP3", "notes.txt"):
            Path(ROOT, "records", f).touch()
        ops, seen, jobs = [], [], ["riff-a", "render--x--1", "night"]
        now = 1790000000.25
        for _ in range(26):
            now += u(0, 90, 3)
            st.update(duration=R.choice([0, 200.0, 200.0, 61.5]), suggested=R.choice(snd), worker=R.random() < 0.5, now=now, history="")
            op = R.choice(["save"] * 5 + ["sound", "sound", "delete", "queue", "queue", "write", "progress", "job", "jobs", "cancel", "remove"])
            o = {"op": op, "now": now, "worker": st["worker"], "duration": st["duration"], "suggested": st["suggested"], "id": R.choice(jobs)}
            sg, pg, sv, pv = R.random() < 0.5, R.random() < 0.5, R.choice(snd), R.choice([None, 0, -3, 20])
            if op in ("save", "sound", "delete", "remove"):
                o.update(id=R.choice(seen + ["gone"]) if R.random() < 0.6 else "", sound_given=sg, pitch_given=pg, sound=sv, pitch=pv)
            kw = {**({"sound": sv} if sg else {}), **({"pitch_st": pv} if pg else {})}
            try:
                if op == "save":
                    fn = u(0, 60)
                    o.update(song=R.choice(["riff-a", "riff-a", "night", "night", "nope"]), name=R.choice(["Intro", "  Solo\t part 2 ", "Riff A end", "Été “fin”", "Intro", " "] if R.random() < 0.9 else ["***"]),
                             first=fn, end=fn + R.choice([-1.0, 20.123, 30.0]), cue=R.choice([None, None, 0.0, fn - 0.505]), remove=R.choice(["guitar", "guitar+vocals", "guitar", "drums"]), bpm=R.choice([0, 0, 97.46, 120]))
                    got = studio.save_section(o["song"], o["name"], fn, o["end"], o["cue"], o["remove"], o["id"] or None, o["bpm"] or None, **kw)
                    seen.append(got["id"])
                elif op == "sound":
                    got = studio.set_section_sound(o["id"], **kw)
                elif op == "delete":
                    got = studio.delete_section(o["id"])
                elif op == "remove":
                    f = Path(ROOT, "shorts/sections", o["id"] + ".json")
                    raw = R.choice([{}, {"backing_record": "/b/x.no-guitar-no-vocals.flac"}, {"backing": {"remove": ["vocals"]}}] + ([json.loads(f.read_text())] if f.is_file() else []))
                    o["raw"] = raw
                    got = studio.section_remove(raw)
                elif op == "queue":
                    o["kind"], o["fields"] = R.choice([("backing", {"record": "/r/é.flac"}), ("render", {"take": "/t/1", "name": "Riff · 1"})])
                    got = studio.queue_job(o["id"], o["kind"], **o["fields"])
                elif op == "write":
                    o["fields"] = R.choice([{"state": "failed", "error": "no \"space\"\n"}, {"state": "done", "progress": 1.0, "made": {"a": [], "b": {}, "c": [1, 2.5, None, True]}}, {"state": "running", "started": 5}])
                    got = studio._write_job(o["id"], **o["fields"])
                elif op == "progress":
                    o["x"], o["note"] = u(0, 1, 6), R.choice(["", "paused: the rig is live", "encoding"])
                    studio._progress(o["id"], o["x"], o["note"])
                    got = True
                elif op == "job":
                    got = studio.job(o["id"])
                elif op == "jobs":
                    got = studio.jobs()
                else:
                    got = studio.cancel_backing(o["id"])
            except studio.StudioError as e:
                got = {"refused": str(e)}
            except studio.Cancelled:
                got = False
            ops.append({k: v for k, v in o.items() if v is not None})
            ops[-1]["_got"] = [got, st["history"]]
        want = [o.pop("_got") for o in ops]
        case("files.studio", {"ops": ops}, [want, tree()])
    sh.rmtree(ROOT)
    studio.RECORDS, practice.SECTION, studio.meta, studio.suggest_sound, studio.worker_alive, studio.ensure_worker, history.record, studio.time = keep


def make_board():
    import shutil as sh
    shorts, recs = f"{ROOT}/shorts", f"{ROOT}/records"
    old = pipeline.progress.passes
    for k in range(9):
        sh.rmtree(ROOT, ignore_errors=True)
        files, links, tick = [], [], [1700000000]

        def put(path, text="", same=False):
            tick[0] += 0 if same else R.choice([1, 5])
            files.append({"path": path, "text": text if isinstance(text, str) else json.dumps(text), "mtime": tick[0]})
        songs = R.sample(["night-song.flac", "riff-a.MP3", "x9.wav", ".hidden.flac", "notes.txt", "été.ogg", "dots.v2.flac"], R.choice([0, 4, 7, 7]))
        for f in songs:
            put(f"{recs}/{f}")
            stem = f.rsplit(".", 1)[0]
            for b in ("no-guitar", "no-guitar-no-vocals"):
                if R.random() < 0.7:
                    put(f"{recs}/backing/{stem}.{b}.flac")
            if R.random() < 0.4:
                put(f"{shorts}/backing-queue/{stem}.json", R.choice(["{broken", "[1]", {"state": R.choice(["waiting", "running", "paused", "failed", "done"]), "progress": R.choice([None, 0.255, 1]), "error": "é" * 150 + "z" * 90, "note": None}]))
        if songs:
            links.append({"link": f"{ROOT}/alias.flac", "target": f"{recs}/{songs[0]}"})
        ids, ps = [], []
        for i in range(R.choice([0, 5, 8]) if songs else 0):
            f = R.choice(songs)
            rec = f"{ROOT}/alias.flac" if f == songs[0] and i % 2 else f"{recs}/{f}"
            stem = f.rsplit(".", 1)[0].replace("-", " ")
            ids.append(f"s{i}")
            put(f"{shorts}/sections/s{i}.json", R.choice([{"name": f"{stem.title()} part {i}", "record": rec, "order": R.randint(1, 4)}] * 6 + [{"name": f"{stem}s", "record": rec}, {"record": rec}, "nope", {"name": "é", "record": "/gone/../x.flac"}]))
            for _ in range(R.choice([0, 2, 3, 5])):
                ps.append({"section": f"s{i}", "loop": None, "current": True, "clean": R.random() < 0.8, "speed": R.choice([0.7, 1.0, 1.0]), "score": 80.5})
            for t in range(R.choice([0, 0, 1, 2])):
                d = f"{shorts}/takes/s{i}/2026-0{t + 1}"
                put(f"{d}/take.json", R.choice([{"section": {"id": f"s{i}", "name": f"Sec {i}", "record": rec}, "recorded": f"2026-0{R.randint(1, 3)}-01", "keeper": R.random() < 0.6}] * 5 + [{"section": {"record": rec}}, "bad", {}]))
                qc_ = {"ok": R.random() < 0.6, "problems": R.choice([[], ["Peaks clip"], [{"text": "", "message": "It froze"}, "b"], "one", None])}
                if R.random() < 0.2:
                    put(f"{d}/qc.json", qc_)
                if R.random() < 0.7:
                    put(f"{d}/short.mp4")
                    if R.random() < 0.7 and files[-2]["path"] != f"{d}/qc.json":
                        put(f"{d}/qc.json", R.choice([qc_, qc_, {"no": 1}, "x"]), R.random() < 0.3)
                if R.random() < 0.3:
                    put(f"{d}/youtube.json", R.choice([{"url": "https://x/1", "privacy": "public"}, {"url": "https://x/2"}, {}, "bad", [1]]))
                if R.random() < 0.3:
                    put(f"{shorts}/backing-queue/render--s{i}--2026-0{t + 1}.json", {"state": R.choice(["waiting", "running", "failed"]), "progress": 0.5, "note": "after you"})
                if R.random() < 0.3 and not any(x["link"] == f"{shorts}/takes/s{i}/keeper" for x in links):
                    links.append({"link": f"{shorts}/takes/s{i}/keeper", "target": f"2026-0{t + 1}"})
        for f in files:
            p = Path(f["path"])
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(f["text"])
            os.utime(p, (f["mtime"], f["mtime"]))
        for x in links:
            Path(x["link"]).parent.mkdir(parents=True, exist_ok=True)
            os.symlink(x["target"], x["link"])
        pipeline.progress.passes = lambda p, ps=ps: ps
        tags = {f.rsplit(".", 1)[0]: {"title": R.choice(["", "", "Zed", "alpha"]), "artist": R.choice(["", "Nobody"])} for f in songs}
        plan, alive = R.choice([{}, {"main": "s0", "state": "ready"}]), R.random() < 0.5
        paths = pipeline.Paths(Path(recs), Path(shorts) / "section.json")
        pipeline._cache.clear(), pipeline._lib_cache.clear(), pipeline._take_cache.clear()
        snap = pipeline.snapshot(paths, lambda f: tags[f.stem], plan, alive)
        lib = pipeline.library(paths)
        kept = [t["record"] for t in pipeline.takes(paths) if t["kept"]]
        case("board.snapshot", {"files": files, "links": links, "tags": [{"id": i, **t} for i, t in tags.items()], "passes": [{("part" if a == "loop" else a): v for a, v in p.items()} for p in ps], "plan": plan, "alive": alive},
             [snap, pipeline.hints(lib, ps, kept)])
    for later in (-1, 0, 1):  # the check made just before, with, and just after its render
        for name in ("Night Song live", "Night Songs", "Night Song", "Night Song2", "Night Songé", "Night Song’s end"):
            sh.rmtree(ROOT, ignore_errors=True)
            rec, d = f"{recs}/night-song.flac", f"{shorts}/takes/s0/t1"
            files = [{"path": rec, "text": "", "mtime": 100}, {"path": f"{shorts}/sections/s0.json", "text": json.dumps({"name": name, "record": rec}), "mtime": 100},
                     {"path": f"{d}/take.json", "text": json.dumps({"section": {"id": "s0", "record": rec}, "keeper": True}), "mtime": 100}, {"path": f"{d}/short.mp4", "text": "", "mtime": 100},
                     {"path": f"{d}/qc.json", "text": '{"ok": true}', "mtime": 100 + later}]
            for f in files:
                Path(f["path"]).parent.mkdir(parents=True, exist_ok=True)
                Path(f["path"]).write_text(f["text"])
                os.utime(f["path"], (f["mtime"], f["mtime"]))
            pipeline.progress.passes = lambda p: []
            pipeline._cache.clear(), pipeline._lib_cache.clear(), pipeline._take_cache.clear()
            paths = pipeline.Paths(Path(recs), Path(shorts) / "section.json")
            snap = pipeline.snapshot(paths, None, {}, False)
            case("board.snapshot", {"files": files, "links": [], "tags": [], "passes": [], "plan": {}, "alive": False}, [snap, pipeline.hints(pipeline.library(paths), [], [rec])])
    pipeline.progress.passes = old
    sh.rmtree(ROOT, ignore_errors=True)


def make_session():
    import practice as pm
    import threading
    old = (filming.time, filming.CUE_LEAD_S, render.keep, render.queue_render, render.audio_files, filming.Session._setup, filming.Session._restore_settings, filming.render_job, pm.load_section, threading.Thread, pm.section_key)
    filming.time = SimpleNamespace(time=lambda: 1000.0, strftime=lambda f: "2026-01-02T03:04:05", sleep=lambda s: None)
    filming.CUE_LEAD_S = 0
    filming.Session._setup = lambda self: {"cue": 0.0}
    filming.Session._restore_settings = lambda self: None
    filming.render_job = lambda d: None
    pm.load_section = lambda p: {"name": "Night Song “solo”"}
    pm.section_key = lambda s: "k"
    render.keep = lambda d: None
    threading.Thread = lambda **k: SimpleNamespace(start=lambda: None)
    for _ in range(26):
        n_takes = R.choice([3, 3, 3, 1, 2])
        script = [{"end": R.choice(["done"] * 6 + ["keep", "discard", "stop", "fail", "bad"]), "dropped": R.choice([[], [], ["wide", "neck", "wide"]]),
                   "score": R.choice([None, 71.0, 64.5, 88.2, 88.2]), "clean": R.random() < 0.5, "timing": R.choice([{}, {"within_25ms": 0.75, "abs_ms": 11.5}, {"within_25ms": 0.75}]),
                   "best": R.choice(["", "", "new best"]), "trouble": R.choice(["", "", "", "", "scorer", "di", "no onsets"]), "between": R.choice([[]] * 4 + [["discard"], ["record"], ["discard", "discard"], ["practice"], ["next"]]),
                   "during": R.choice([[], [], [], ["next"], ["record"], ["discard"]] )} for _ in range(14)]
        trouble = R.choice(["", "", "", "disk full"])
        log, k = [], [0]

        class P:
            section_path, take, on, scorer = Path(ROOT) / "shorts/section.json", None, False, None
            waiting = True

            def cues(self, name):
                log.append(["cue", name])

            def _state(self):
                return {}

            def _passed(self, *a, **kw):
                return script[k[0]]["best"]

            def _record_press(self, film=None):
                if film is None:
                    log.append(["ask", "stop"])
                    return "kept"
                e = script[k[0]]
                if e["end"] == "bad":
                    self.take = None
                    return "no rig"
                self.take = {"film": film, "dir": f"/t/{k[0]}", "n": 40 + k[0], "state": "recording"}
                return "recording"

            def _discard_press(self):
                log.append(["ask", "discard"])
                return "dropped"

            def notify(self, text):
                log.append(["say", text, s.status(1002.5)])
                e = script[k[0]]
                if text.endswith("· recording"):
                    if e["end"] == "fail":
                        self.take = None
                        return
                    for a in e["during"]:
                        log.append(["press", s.press(a)]) if a == "next" else s.press(a)
                    then = {"keep": "keep", "discard": "discard", "stop": "keep"}.get(e["end"])
                    if e["end"] == "stop":
                        log.append(["press", None if s.press("practice") is None else s.message and "FILM IT stopping: the best whole Take so far is kept"])
                    t = self.take
                    self.take = None if False else t
                    t["state"] = "ended"
                    s.take_done({"dir": t["dir"], "dropped": e["dropped"], "reached_end": e["end"] == "done"}, then)
                elif "· SW1 stops · SW2 redoes" in text:
                    for a in e["between"]:
                        log.append(["press", s.press(a)])
                    k[0] += 1

        p = P()
        s = filming.Session(p, "s1", n_takes, 0.0)
        real_save = filming.Session._save_now

        def save_now(self, state, real_save=real_save, log=log):
            real_save(self, state)
            log.append(["file", self.record.read_text()])
        filming.Session._save_now = save_now

        def scorer(*a, **kw):
            e = script[k[0]]
            if e["trouble"]:
                raise ValueError(e["trouble"])
            return {"score": e["score"], "clean": e["clean"], "timing": e["timing"]}
        real_score = filming.Session._score

        def score(self, rec, real_score=real_score):
            t = script[k[0]]["trouble"]
            self.p.scorer = None if t == "scorer" else scorer
            render.audio_files = lambda d: {"di": None if t == "di" else "/x"}
            real_score(self, rec)
        filming.Session._score = score

        def queue(d):
            if trouble:
                raise ValueError(trouble)
        render.queue_render = queue
        log.append(["press", s.press("discard")])
        log.append(["press", s.press("record")])
        s._run()
        log.append(["press", s.press("record")])
        log.append(["end", s.status(1002.5)])
        filming.Session._save_now, filming.Session._score = real_save, real_score
        for row in log:
            if len(row) == 3 or row[0] == "end":
                row[-1].pop("job")
        case("session.run", {"takes": n_takes, "script": script, "trouble": trouble}, log)
    (filming.time, filming.CUE_LEAD_S, render.keep, render.queue_render, render.audio_files, filming.Session._setup, filming.Session._restore_settings, filming.render_job, pm.load_section, threading.Thread, pm.section_key) = old
    import shutil as sh
    sh.rmtree(ROOT, ignore_errors=True)


# The media math's tolerances, set before the first comparison (blood/filming/golden/media.blood applies them):
#   times, lags, confidences   1e-5 of the value, or 1e-7: numpy transforms and adds float32 frames in float32, the
#                              port in float64, so a sum of 1025 bins differs in the seventh digit
#   the guitar over the Backing   0.11 dB: ebur128 prints one decimal, and two loudnesses are subtracted
#   text, counts, frames, names and every ffmpeg command   exact
def synth(spec):
    """The same made-up sound both sides make, in whole numbers: triangle waves that die away, over noise."""
    n, out, seed = spec["n"], np.zeros(spec["n"], np.int64), spec["seed"]
    for at, long, period, amp in spec["notes"]:
        k = np.arange(min(long, n - at), dtype=np.int64)
        q = amp * np.abs(2 * (k % period) - period) // period
        out[at:at + len(k)] += 2 * q * (long - k) // long - amp * (long - k) // long
    for i in range(n if spec["noise"] else 0):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        out[i] += (seed >> 16) % (2 * spec["noise"] + 1) - spec["noise"]
    return (out / 32768.0).astype(np.float32)


def notes(n, rate, every=None, count=6):
    at = [int(k * every * rate) for k in range(int(n / rate / every) + 1)] if every else [R.randrange(n) for _ in range(count)]
    return [[a, R.randint(rate // 20, rate // 2), R.choice([37, 53, 91, 160]) * rate // 16000, R.randint(2000, 9000)] for a in at if a < n]


def sound(n, rate, noise=60, **kw):
    return {"n": n, "seed": R.randrange(1 << 30), "noise": noise, "notes": notes(n, rate, **kw)}


def make_media():
    for rate, n in ((48000, 96000), (48000, 70000), (16000, 32000), (16000, 24000), (48000, 48000), (48000, 2000), (48000, 5000)):
        a = sound(n, rate, noise=R.choice([0, 60, 400]))
        case("media.onsets", {"a": a, "rate": rate}, list(render.onsets(synth(a), rate)))
    quiet_ = {"n": 9000, "seed": 1, "noise": 0, "notes": []}
    case("media.onsets", {"a": quiet_, "rate": 48000}, list(render.onsets(synth(quiet_))))
    for k in range(8):
        a, rate = sound(24000, 16000), 16000
        shift = R.choice([0, 1600, 4000, -2400])
        b = {**a, "seed": 5, "n": R.choice([24000, 20000]), "notes": [[x[0] - shift, *x[1:]] for x in a["notes"] if 0 <= x[0] - shift < 20000]}
        case("media.xcorr", {"a": a, "b": b, "rate": rate, "lag": R.choice([0.25, 1.0, 10.0])}, None)
        d = json.loads(CASES.pop())
        d["want"] = dumps(list(render.xcorr(synth(a), synth(b), rate, d["in"]["lag"])))
        CASES.append(json.dumps(d, separators=(",", ":"), ensure_ascii=False))
    for beat in (0.5, 0.41, 0.6667):
        for n in (48000 * 3, 48000 * 2):
            a = sound(n, 48000, every=beat)
            case("media.beat", {"a": a, "rate": 48000, "beat": beat, "window": 1.0}, [list(qc.beat_phase(synth(a), 48000, beat)), list(qc.seam_beat_jump_ms(synth(a), 48000, beat, 1.0))])
    case("media.beat", {"a": sound(1500, 48000), "rate": 48000, "beat": 0.5, "window": 1.0}, [None, None])
    for shift in (0, 700, -900):
        g, b = sound(48000, 48000), sound(48000, 48000, every=0.25)
        master = np.zeros((48000, 2), np.float32)
        back = np.stack([synth(b), synth(b) / 2], 1)
        master[max(0, shift):48000 + min(0, shift)] = back[max(0, -shift):48000 - max(0, shift)] * np.float32(0.5)
        master += synth(g)[:, None]
        case("media.balance", {"a": g, "b": b, "shift": shift}, list(qc.measure_balance(master, back)))
    make_clips()
    make_thumbs()
    make_songs()


def make_clips():
    """Tiny clips made by one ffmpeg command, the same on both sides, then read back."""
    import shutil as sh
    ff = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-threads", "1"]
    enc = ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-pix_fmt", "yuv420p"]
    clips = [
        [*ff, "-f", "lavfi", "-i", "testsrc=s=90x160:r=60:d=0.7", "-f", "lavfi", "-i", "sine=f=440:r=48000:d=0.8", "-c:a", "pcm_s16le", *enc, f"{ROOT}/clip.mkv"],
        [*ff, "-f", "lavfi", "-i", "testsrc=s=90x160:r=30:d=0.3[a];color=0x141414:s=90x160:r=30:d=0.4[b];color=gray:s=90x160:r=30:d=0.3[c];[a][b][c]concat=n=3", *enc, "-r", "60", f"{ROOT}/clip.mp4"],
        [*ff, "-f", "lavfi", "-i", "sine=f=330:r=44100:d=0.5", "-metadata", "title=Été “x”", "-metadata", "ARTIST=Nobody", f"{ROOT}/clip.flac"],
    ]
    for clip in clips:
        sh.rmtree(ROOT, ignore_errors=True)
        Path(ROOT).mkdir()
        subprocess.run(clip, check=True)
        path = clip[-1]
        p = render.probe(path)
        got = {"probe": p, "tags": studio.meta(path)}
        if p["audio"]:
            for start, dur, ch, rate in ((0, None, 1, 16000), (0.21, 0.4, 2, 48000), (0.4, 1.0, 1, 48000)):
                x = render.decode(path, start, dur, ch, rate).astype(np.float64).reshape(-1)
                got[f"decode{rate}{ch}"] = [len(x), float(np.abs(x * 32768).astype(np.int64).sum()), float(x[len(x) // 3])]
        if p["video"]:
            cuts = [(0.0, 0.3, "wide"), (0.3, 0.6, "neck")]
            v = qc.scan_video(path, cuts, Path(ROOT) / "shots", size=(54, 96), poll=0.05)
            got["scan"] = [v["frames"], [bool(b) for b in v["black"]], [float(d) for d in v["diff"][1:]], v["shots"]]
            got["times"] = [float(t) for t in qc.frame_times(path)]
        else:
            got["times"] = None
        case("media.clip", {"make": clip}, got)
    sh.rmtree(ROOT, ignore_errors=True)
    old = subprocess.run
    subprocess.run = record
    case("media.args", {"path": "/t/é x.mp4"}, [ran(render.probe, "/t/é x.mp4")[0], ran(qc.frame_times, "/t/é x.mp4")[0]])
    subprocess.run = old
    real = subprocess.Popen

    def popen(cmd, **_):
        RAN.append([str(c) for c in cmd])
        raise OSError
    subprocess.Popen = popen
    for cuts, shots in (([(0, 1.5, "a"), (1.5, 2.9, "b")], ROOT + "/s"), ([], ROOT + "/s"), ([(0, 1.5, "a")], "")):
        case("media.scan_args", {"path": "/t/a.mp4", "cuts": [{"a": a, "b": b, "angle": c} for a, b, c in cuts], "shots": shots}, ran(qc.scan_video, "/t/a.mp4", cuts, shots or None)[0])
    subprocess.Popen = real
    sh.rmtree(ROOT, ignore_errors=True)


def make_songs():
    """angles.json, songs added to the library, a song's preset, and words whose capitals change length."""
    import shutil as sh

    import rig
    f = Path(ROOT) / "shorts/angles.json"
    bases = [{"name": "Wide ", "kind": "srt", "port": 9000}, {"name": "neck", "kind": "v4l2", "device": "/dev/video0"}, {"kind": "srt", "name": "é"}]
    for round_ in range(70):
        specs = []
        for b in R.sample(bases, R.choice([1, 2, 2, 2])):
            s = dict(b)
            for _ in range(R.choice([0, 1, 2, 3])):
                key, vals = R.choice([("rotate", ["90", 90, 90.0, "x", 45, None, "", " 180 ", 0, True, []]), ("port", ["9001", 80, None, "abc", 9002.5, 70000, True]), ("fps", [60, "30", "fast"]), ("latency_ms", ["100", 80, "slow", ""]),
                                      ("name", ["wide", "a b", 5, None, "-x", "NECK", "o'neil"]), ("kind", ["usb", None]), ("audio", ["hw:é", ""]), ("role", ["wide", 3]), ("extra", [{"a": [1, "ß"]}])])
                s[key] = R.choice(vals)
            specs.append(s)
        if round_ < 3:
            specs = [{"name": "a", "kind": "srt", "port": 9000}, {"name": "b" if round_ else "a", "kind": "srt", "port": [9001, "9000", 9002][round_]}]
        try:
            got = [angles.save(f, specs), f.read_text()]
        except (ValueError, TypeError) as e:
            got = str(e)
        case("angles.save", {"specs": specs}, got)
    for v in ("90", 90, " 270", 0, "", None, "0", 180.0):
        spec = {"name": "a", "kind": "srt", "rotate": v}
        case("angles.rotate", {"specs": [spec]}, angles.vertical_filter(spec))
    for t in ("ß", "straße ßig", "ŉ", "ﬁne ﬁsh", "İzmir gece", "ΐ", "aİb"):
        case("py.title", {"text": t}, [t.title(), t.capitalize()])
    # a name that is only "İzmir" makes title_from raise IndexError (its lowercase is longer): not a case
    for name, title in (("İzmir gece intro", "İzmir gece"), ("Straße solo", "straße"), ("iİ – x", "iİ")):
        case("pipe.short", {"text": name, "title": title}, [pipeline.short_name(name, title), pipeline.title_from(title.lower().replace(" ", "-"), [name])])
    # songs added: the same file again, another song with the same name, a file that isn't sound
    recs, seen, ops = Path(ROOT) / "records", {}, []
    sh.rmtree(ROOT, ignore_errors=True)
    old = studio.RECORDS, studio.meta, studio.queue_backing, studio.song
    studio.RECORDS, studio.meta, studio.song = recs, lambda p: {"title": seen["title"]}, lambda i: {"id": i}
    studio.queue_backing = lambda i, spawn=None: seen.update(queued=True)
    want = []
    for name, size, title in (("a.FLAC", 10, "Night Song"), ("a.FLAC", 10, "Night Song"), ("b.flac", 11, "Night song!"), ("c.flac", 12, "Night Song"), ("b.flac", 11, "Night Song"), ("d.txt", 3, "x"), ("***.mp3", 4, "***"), ("ready.mp3", 5, "ready")):
        src = Path(ROOT) / "in" / name
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text("x" * size)
        if name.startswith("ready"):
            (recs / "backing").mkdir()
            for k in ("no-guitar", "no-guitar-no-vocals"):
                (recs / f"backing/ready.{k}.flac").touch()
        seen.update(title=title, queued=False)
        ops.append({"name": name, "size": size, "title": title})
        try:
            want.append([studio.add_song(src)["id"], seen["queued"]])
        except studio.StudioError as e:
            want.append(str(e))
    case("songs.add", {"songs": ops}, [want, tree()])
    studio.RECORDS, studio.meta, studio.queue_backing, studio.song = old
    sh.rmtree(ROOT, ignore_errors=True)
    board = [{"bank": b, "switch": s, "pc": p, "name": n, "clean": p in rig.CLEAN_SONGS} for b, s, p, n in rig.SONGS]
    index = json.loads((HERE.parents[2] / "rigs/albums/index.json").read_text())
    albums = [{"name": k, "artist": v.get("artist") or "", "album": v.get("album") or ""} for k, v in index.items() if isinstance(v, dict)]
    rows = [{k: r[k] for k in ("song", "artist", "preset", "bank", "switch", "pc", "record_st")} for r in rig.recipes()]
    asks = [("nothing", "nobody", "")]
    for r in R.sample(rows, 8):
        asks += [(R.choice(["The ", ""]) + r["song"].upper() + R.choice([" (Remastered 2015)", " - Live", " [x]", ""]), R.choice(["", r["artist"], "Someone"]), "")]
    for a in R.sample(albums, 12):
        asks += [("zz top secret", a["artist"] + R.choice(["", " - Topic"]), R.choice([a["album"], a["album"] + " (Deluxe)", "no such", ""]))]
    case("songs.suggest", {"recipes": rows, "albums": albums, "board": board, "asks": [list(a) for a in asks]}, [rig.suggest_sound(*a) for a in asks])
    odd = ["The The", "a - b - c", "x-y", "x -y", "(a) b (c", "[q] The  end", "a ( b\n) c", "- a", "a -", "Ünder (x) [y] - z", "the"]
    case("songs.plain", {"texts": odd}, [rig._norm(t) for t in odd])


def make_thumbs():
    import shutil as sh
    old = subprocess.run, render.decode
    Path(ROOT).mkdir(exist_ok=True)
    subprocess.run = record
    for k in range(60):
        a = sound(48000, 48000, noise=0, count=3)
        render.decode = lambda *_a, a=a, **_k: synth(a)[:, None]
        at = R.choice([None, None, u(0, 3)])
        names = R.sample(["wide", "neck", "pick", "odd"], R.choice([1, 2, 3, 4]))
        roles = {"wide": "wide", "neck": "fretboard", "pick": "picking", "odd": "other"}
        angs = {n: {"name": n, "role": roles[n], "used": R.random() < 0.9, "start": u(0, 0.5), "end": u(2, 9), "offset": u(-1, 1), "path": f"/a/{n}.mkv", "spec": {"name": n, "kind": "srt", "crop": R.choice(["left", "center"]), "rotate": R.choice([0, 90])}} for n in names}
        shots = [(0.0, 0.6, R.choice(names), u(0, 3)), (0.6, 1.4, R.choice(names), u(0, 3))]
        (Path(ROOT) / "thumb.jpg").touch()
        RAN.clear()
        got = render._thumb(Path(ROOT) / "out", {"take_start": 0.5}, shots, angs, "m", Path(ROOT), at=at, out=Path(ROOT) / "o.jpg")
        case("media.thumb", {"a": a, "at": at, "take_start": 0.5, "shots": [{"start": s[0], "end": s[1], "angle": s[2], "src": s[3]} for s in shots], "angles": list(angs.values())}, [got["time"], got["angle"], RAN[-1]])
    subprocess.run, render.decode = old
    sh.rmtree(ROOT, ignore_errors=True)


def play_script(make, press, shown, answers, rounds, presses):
    """Random presses on a screen's old bridge: -> what each did outside, and what it shows after."""
    out = []
    for _ in range(rounds):
        log, ans, ops, want = [], {}, [], []
        it = make(log, ans)
        for _ in range(presses):
            ans.clear()
            ans.update(answers())
            op, args = press(it)
            getattr(it, op)(*args)
            ops.append({"op": op, "args": args, **ans})
            want.append(json.loads(json.dumps([log, shown(it)])))
            log.clear()
        out.append((ops, want))
    return out


def make_screens():
    import shutil as sh
    import threading

    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication.instance() or QCoreApplication([])
    from guitarmood import cameras_bridge as cb, pipeline_bridge as pb, studio_bridge as sb
    was = []

    def patch(mod, name, value):
        was.append((mod, name, getattr(mod, name)))
        setattr(mod, name, value)
    bad = lambda p=0.12: R.choice(["disk full", "no é"]) if R.random() < p else ""  # noqa: E731
    patch(threading, "Thread", lambda target=None, args=(), **k: SimpleNamespace(start=lambda: target(*args), is_alive=lambda: False, join=lambda *a: None))
    try:
        # STUDIO
        song = lambda i, t: {"id": i, "title": t, "artist": "Nobody", "duration": R.choice([200.5, 0, 90.0]), "record": f"/r/{i}.flac", "backings": R.choice([{"guitar": "/b", "guitar+vocals": "/c"}, {"guitar": "/b", "guitar+vocals": None}, {"guitar": None, "guitar+vocals": None}]),  # noqa: E731
                             "job": R.choice([None, None, {"state": "waiting"}, {"state": "waiting", "note": "after you"}, {"state": "running", "progress": 0.125}, {"state": "paused", "progress": 0.5}, {"state": "failed", "error": "no disk"}, {"state": "done", "progress": 1.0}])}
        suggested = {"a": {"bank": 1, "switch": 2, "pc": 5, "name": "Glass"}, "b": None, "c": {"bank": 0, "switch": 1, "pc": 3, "name": "Ünder"}}

        def answers():
            songs = [song("a", "Night"), song("b", "Été"), song("c", "")][:R.choice([0, 2, 3, 3, 3, 3])]
            beats = [[round(0.5 * k + 0.01 * (k % 3), 3), k % 5 != 0] for k in range(R.choice([0, 1, 12]))]
            return {"songs": songs, "list_error": bad(0.05), "pick_error": bad(0.08), "sections": R.choice([[], [{"id": "s1", "name": "Solo", "cue": 1.0, "first_note": 3.0, "end": 30, "backing": {"remove": ["guitar", "vocals"]}, "bpm": 120, "sound": {"name": "X"}, "pitch_st": -2}, {"id": "s2", "name": "é", "cue": 0.5, "end": 9.5}]]),
                    "ask": R.choice([None, None, {"id": "k1", "part": "solo", "state": "done", "error": "", "elapsed": None, "result": None}, {"id": "k2", "part": "x", "state": "running", "error": "", "elapsed": 4.5, "result": {"a": 1}}]), "wave_fail": R.choice([0, 0, 0, 1, 2]),
                    "gain": R.choice([None, -3.5, -7.25]), "grid_error": bad(0.2), "grid": {"beats": beats, "bars": [b[0] for b in beats[::4]], "beat": 0.5, "steady_share": 0.9}, "add_error": bad(), "added": R.choice(["a", "b", "c"]), "code": R.choice([0, 0, 1]),
                    "out": "x\n" + json.dumps({"track_name": "Gtr é", "tuning": "E A D", "error_ms": R.choice([None, 12.5, 3.2])}) + "\n", "err": R.choice(["", "a\ntabs: no guitar track\n\n", "boom"]), "queue_error": bad(), "play_error": bad(), "ask_error": bad(), "save_error": bad(), "sound_error": bad(),
                    "playing": R.choice([None, {"bank": 3, "switch": 1, "pc": 8, "name": "Now"}]), "saved": {"id": "s9", "name": "Solo", "first_note": 3.25, "end": 70.75}, "set": R.choice([{"name": "Solo", "sound": {"name": "Glass"}, "pitch_st": 0}, {"sound": {"name": ""}}, {"name": "Q", "pitch_st": -3}])}
        cur = [None, None]
        told = lambda key, err=OSError: (_ for _ in ()).throw(err(cur[1][key])) if cur[1][key] else None  # noqa: E731

        def did(what, *a, fail="", back=None):
            cur[0].append([what, *a])
            if fail:
                told(fail)
            return back

        def the_song(i):
            told("pick_error", studio.StudioError)
            return next((json.loads(json.dumps(s)) for s in cur[1]["songs"] if s["id"] == i), None) or json.loads(json.dumps({**song(i, "gone"), "job": None, "duration": 10.0, "backings": {"guitar": None, "guitar+vocals": None}}))

        def peaks(record, guitar=None):
            if cur[1]["wave_fail"] == 2 or cur[1]["wave_fail"] == 1 and guitar is None:
                raise ValueError("ffmpeg")
            return {"rate": 20, "duration": 5.0, "peaks": [0.5], "guitar": []}
        patch(studio, "songs", lambda: told("list_error") or json.loads(json.dumps(cur[1]["songs"])))
        patch(studio, "song", the_song)
        patch(studio, "sections_of", lambda i: cur[1]["sections"])
        patch(studio, "suggest_sound", lambda i: suggested.get(i))
        patch(studio, "peaks", peaks)
        patch(studio, "add_song", lambda p: did("add", str(p), fail="add_error") or the_added())
        the_added = lambda: {**song(cur[1]["added"], "New é"), "job": {"state": "waiting"} if cur[1]["code"] else None}  # noqa: E731
        patch(studio, "queue_backing", lambda i: did("queue", i, fail="queue_error"))
        patch(studio, "cancel_backing", lambda i: did("cancel", i))
        patch(studio, "backing_path", lambda i, r: f"/b/{i}/{r}")
        patch(studio, "meta", lambda r: {"duration": 9})
        patch(studio, "save_section", lambda sid, name, a, b, **k: did("save", sid, name, fail="save_error") or cur[1]["saved"])
        patch(studio, "set_section_sound", lambda i, **k: did("sound", i, k, fail="sound_error") or cur[1]["set"])
        patch(studio, "delete_section", lambda i: did("delete", i))
        patch(sb.practice, "measure", lambda *a: (_ for _ in ()).throw(ValueError()) if cur[1]["gain"] is None else (0, 0))
        patch(sb.practice, "gain_for", lambda a, b: cur[1]["gain"])
        patch(sb.practice, "Mpv", lambda rec, a, b, sp, gain, **k: did("play", rec, a, b, gain, fail="play_error") or SimpleNamespace(close=lambda: None, alive=lambda: True))
        patch(sb, "ao", lambda: ([], {}))
        patch(sb, "song_grid", lambda i: told("grid_error", RuntimeError) or cur[1]["grid"])
        patch(sb, "suggest", SimpleNamespace(latest=lambda i: cur[1]["ask"], log=lambda i, n: [{"text": "one"}, {"text": "é"}], start=lambda i, p: did("ask", i, p, fail="ask_error"), cancel=lambda i: did("cancel_ask", i)))
        patch(subprocess, "run", lambda cmd, **k: did("tab", *cmd[-2:]) or SimpleNamespace(returncode=cur[1]["code"], stdout=cur[1]["out"], stderr=cur[1]["err"]))

        def desk(log, ans):
            cur[:] = [log, ans]
            ans.update({**answers(), "songs": [], "list_error": ""})
            return sb.Studio(stop_practice=lambda: log.append(["stop_practice"]), after_save=lambda: log.append(["tell"]), playing=lambda: ans["playing"])

        def press(it):
            op = R.choice(["open", "open", "close", "_refresh", "selectSong", "selectSong", "selectSong", "selectSong", "addSong", "addSong", "addSong", "queueBacking", "cancelBacking", "playRange", "playRange", "playFrom", "toggle", "toggle", "stop", "setSource", "setSource", "askClaude", "cancelAsk", "saveSection", "setSectionSound", "setSectionSound", "setSectionPitch", "clearSectionPitch", "deleteSection"])
            who = R.choice(["a", "a", "b", "c"])
            return op, {"selectSong": [who], "addSong": [R.choice(["file:///x/My%20Song%C3%A9.flac", "~/a b.mp3", "/t/T.GP5", "file:///t/y%2.musicxml#z", "/t/.gp5"])], "queueBacking": [who], "cancelBacking": [who], "playRange": [R.choice([-1.0, 5.5, 500.0]), R.choice([0.0, 20.25])], "playFrom": [3.5], "setSource": [R.choice(["song", "guitar", "guitar+vocals", "bass"])],
                        "askClaude": ["the  solo"], "saveSection": [{"name": "Solo", "first_note": 3.0, "end": 9.0}], "setSectionSound": ["s1", R.choice(["playing", "suggested", "none"])], "setSectionPitch": ["s1", R.choice([-20, 3])], "clearSectionPitch": ["s1"], "deleteSection": ["s1"]}.get(op, [])
        real = os.environ["HOME"]
        os.environ["HOME"] = "/home/me"
        marks = [0.0, 0.2, 0.26, 0.5, 1.02, 2.8, 5.5, 9.0, 0.503]
        for ops, want in play_script(desk, press, lambda it: [it._songs, it._song, it._peaksv, it._play, it._ask, it._gridv, it._message, it._poll.isActive(), [[it.snap(t), it.place(t)] for t in marks]], answers, 8, 18):
            case("desk.presses", {"ops": [{**o, "marks": marks} for o in ops]}, want)
        os.environ["HOME"] = real

        # CAMERAS
        base = [{"name": "wide", "kind": "v4l2", "device": "/dev/v0", "audio": "hw:1"}, {"name": "neck", "kind": "srt", "port": 9001, "rotate": 90, "crop": "left"}, {"name": "x", "kind": "srt", "port": 9002, "role": "picking"}]
        patch(angles, "lan_addresses", lambda: [])
        patch(cb.Cameras, "_thumbs", lambda self: self_log.append(["pictures"]))
        self_log = []
        found = [{"device": "/dev/v0", "label": "Cam", "modes": ["640x480@30"], "audio": "hw:1"}, {"device": "/dev/v1", "label": "Big é", "modes": ["1280x720@60", "1920x1080@50"], "audio": None}, {"device": "/dev/v2", "label": "Odd", "modes": ["800x600"], "audio": "hw:2"}]
        patch(cb.Cameras, "_discover", lambda self: self._on_found(cur[1]["found"], cur[1]["lan"]))
        patch(cb.Cameras, "_load", staticmethod(lambda: json.loads(json.dumps(cur[1].get("disk", [])))))

        def save(path, specs):
            told("save_error", ValueError)
            return [{**s, "name": str(s.get("name")).lower()} for s in specs]
        patch(angles, "save", save)
        patch(cb.time, "time", lambda: 5.0) if False else None

        def cams(log, ans):
            cur[:] = [log, ans]
            ans.update(disk=[])
            return cb.Cameras(reload_practice=lambda: log.append(["reload"]))

        def press_cam(it):
            op = R.choice(["open", "open", "open", "close", "addPhone", "addPhone", "addUsb", "addUsb", "setField", "setField", "setField", "turn", "turn", "remove", "save", "save", "shot", "shot"])
            i = R.choice([-1, 0, 0, 1, 2, 9])
            return ("_shot_" if op == "shot" else op), {"addUsb": [R.choice(["/dev/v0", "/dev/v1", "/dev/v2", "/gone"])], "turn": [i], "remove": [i], "shot": [R.choice(["wide", "neck", "fretboard"]), R.random() < 0.5, R.choice(["", "busy", "address already in use", "i/o error", "could not find"])],
                                                          "setField": [i, *R.choice([("name", "Neck"), ("name", "wide"), ("role", "fretboard"), ("rotate", 270), ("rotate", "90"), ("crop", "top"), ("port", 9001), ("kind", "x")])]}.get(op, [])
        patch(cb.Cameras, "close", cb.Cameras.close)
        cb.Cameras._shot_ = lambda self, n, ok, why: self._on_thumb(n, ok, cb.plain_why(why)) if self._open.is_set() else None
        patch(cb, "THUMBS", Path("/nowhere"))
        for ops, want in play_script(cams, press_cam, lambda it: it.state, lambda: {"disk": base[:R.choice([0, 1, 2, 3])], "found": found, "lan": R.choice([[], ["host.local"]]), "save_error": bad()}, 14, 20):
            case("cameras.presses", {"ops": ops}, want)
        del cb.Cameras._shot_

        # PIPELINE
        patch(pipeline, "snapshot", lambda *a, **k: told("board_error") or {"songs": cur[1]["board"], "lanes": [], "next": None, "counts": {"songs": 1}})
        patch(pb.covers, "song_cover", lambda r: Path("/c/" + r) if cur[1]["art"][r][0] else None)
        patch(pb, "cached_meta", lambda r: {} if cur[1]["art"][r][1] else None)
        patch(pb, "read_meta", lambda r: cur[0].append(["look", r]))
        patch(pb.covers, "song_cover_tried", lambda r: True)

        def board(log, ans):
            cur[:] = [log, ans]
            it = pb.Pipeline(film=lambda i: log.append(["film", i]), preview=lambda d: log.append(["short", d]))
            it.said.connect(lambda t: setattr(it, "msg", t))
            it.msg = ""
            return it
        cards = [{"id": i, "record": i, "title": i.upper(), "stage_title": "FILMED", "lane": n, "next": {"label": "GO", "why": "é", "enabled": n % 2 == 0}} for n, i in enumerate("abc")]
        for ops, want in play_script(board, lambda it: R.choice([("refresh", []), ("refresh", []), ("setOpen", [True]), ("setOpen", [False]), ("filmIt", ["a"]), ("openShort", ["/t/1"])]), lambda it: [it._data, pipeline.brief(it._data, 2), it.msg, it._timer.interval() // 1000, sorted(it._tried)],
                                     lambda: {"board": cards[:R.randint(0, 3)], "board_error": bad(), "art": {i: [R.random() < 0.5, R.random() < 0.6] for i in "abc"}}, 12, 12):
            case("songboard.presses", {"ops": ops}, want)
    finally:
        for m, n, v in reversed(was):
            setattr(m, n, v)
        sh.rmtree(ROOT, ignore_errors=True)
    del app


def make_film_screen():
    """The FILM IT screen: checks, arming, the tuner, a session's states and the hand-off, on a clock from the script."""
    import threading

    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication.instance() or QCoreApplication([])
    from guitarmood import filming_bridge as fb
    names = "B E A".split()
    lib = [{"id": "s1", "name": "Night solo", "record": "/r/a", "cue": 0.0, "first_note": 4.0, "end": 44.0, "keeper": True}, {"id": "s2", "name": "Night é", "record": "/r/a", "cue": 0.0, "first_note": 2.0, "end": 90.0, "keeper": False},
           {"id": "s3", "name": "Odd", "record": "/r/b", "cue": 1.0, "first_note": 1.0, "end": 31.0, "keeper": False}]
    cur = [None, None]
    pending = []
    was = []

    def patch(mod, name, value):
        was.append((mod, name, getattr(mod, name)))
        setattr(mod, name, value)

    def thread(target=None, args=(), name="", **_):
        t = SimpleNamespace(alive=False, join=lambda *a: None)
        t.is_alive = lambda: t.alive

        def go():
            if name != "film-preflight":
                return
            t.alive = True
            pending.append((t, target, args))
        t.start = go
        return t

    def specs():
        return R.choice([[], [{"name": "wide", "kind": "v4l2", "device": "/dev/v"}], [{"name": "wide", "kind": "v4l2", "device": "/dev/v"}, {"name": "neck", "kind": "srt", "port": 9001}]])

    def answers():
        cur_clock[0] += R.choice([0.05, 0.5, 0.5, 2.5, 6.0, 40.0])
        state = R.choice([None, None, None, "armed", "recording", "between", "done", "stopped", "failed"])
        keeper = {"n": 2, "dir": R.choice(["/t/1", "/t/2"]), "score": 80.5, "clean": True, "dropped": [], "take": 4}
        st = lambda state, live: {"state": state, "section": R.choice(["s1", "s2", "s3"]), "name": "N", "of": 3, "n": 1, "takes": [{"n": 1, "state": "done", "score": 70.0, "clean": False, "dropped": ["wide"], "dir": "/t/1", "take": 3}], "left_s": None,  # noqa: E731
                                  "keeper": keeper if state == "done" and R.random() < 0.8 else None, "message": "m", "job": R.choice([None, {"state": "waiting", "progress": 0.0, "note": "", "error": "x"}]), "live": live}
        return {"clock": round(cur_clock[0], 3), "wall": 5000.0, "rig": R.random() < 0.8, "take_state": R.choice(["", "", "", "", "recording"]), "take_n": 3, "plan_running": R.random() < 0.2, "session": st(state, True) if state else None, "last": R.choice([None, st("done", False), st("stopped", False)]),
                "library": R.choice([lib, lib, lib, lib, lib, lib[:2], []]), "current": R.choice(["s1", "s3", "gone"]), "song_record": R.choice(["/r/a", "/r/b", ""]), "drops": R.choice([[], [{"t": 4990.0, "kind": "drop", "count": 2}]]), "load": R.choice([None, 20, 90]), "remote": R.random() < 0.5, "phones": R.choice([0, 1, 2]), "tuning": names,
                "tuner_error": R.choice(["", "", "", "", "no input"]),
                "read": {"section": R.choice([True, True, True, False]), "section_error": R.choice(["", "gone"]), "specs": specs(), "specs_error": R.choice(["", "", "", "", "bad é"]), "ok": R.random() < 0.8, "luma": R.choice([20.0, 120.0]), "free": R.choice([None, 1e9, 5e11, 5e11]),
                         "di": R.choice([None, {"clipped": 0, "peak_db": -6.0, "p95_db": -20.0, "age_s": 60.0}]), "ms": 12}}
    cur_clock = [100.0]

    def film(log, ans):
        cur[:] = [log, ans]
        pending.clear()
        ans.update(answers())
        box = SimpleNamespace(film=None, take=None, _plan_running=lambda: cur[1]["plan_running"])

        class Router:
            @property
            def practice(self):
                a = cur[1]
                box.film = SimpleNamespace(state=a["session"]["state"], status=lambda: a["session"]) if a["session"] else None
                box.take = {"state": a["take_state"], "n": a["take_n"]} if a["take_state"] else None
                return box if a["rig"] or a["session"] else None

            def inject(self, msg):
                cur[0].append(["tell", msg[2]])

        class Tuner:
            def __init__(self, *_a, **_k):
                pass

            def start(self):
                cur[0].append(["tuner on"])
                if cur[1]["tuner_error"]:
                    raise RuntimeError(cur[1]["tuner_error"])
                return self

            def stop(self):
                cur[0].append(["tuner off"])

        class Health:
            log = property(lambda self: SimpleNamespace(events=cur[1]["drops"]))
            state = property(lambda self: {"audio": {"load": cur[1]["load"]}})
        rt = Router()
        it = fb.FilmIt(router=lambda: rt if cur[1]["rig"] else None, health=Health(), remote=type('Remote', (), {})(), tuning=lambda: names, tuner_cls=Tuner)
        it._practice = lambda: rt.practice  # a session can outlive the rig for a moment
        type(it.remote).state = property(lambda self: {"on": cur[1]["remote"], "clients": cur[1]["phones"]})
        it.keeperReady.connect(lambda d, s: cur[0].append(["ready", d, s]))
        for t in (it._poll, it._settler, it._first_settle):
            t.stop()
        it._save_framing = lambda d: cur[0].append(["framing", d])
        it._recheck.start = lambda: setattr(it, "rechecking", True)
        it._recheck.stop = lambda: setattr(it, "rechecking", False)
        it.rechecking = False
        return it

    def preflight(self, sid, where):
        r = cur[1]["read"]
        s = next((x for x in lib if x["id"] == sid), None) if r["section"] else None
        shots = {x["name"]: {"ok": r["ok"], "why": "" if r["ok"] else "busy", "thumb": "", "luma": r["luma"], "gray": None} for x in r["specs"][:1]}
        self._done.emit({"section_id": sid, "section": s, "section_error": r["section_error"], "specs": r["specs"], "specs_error": r["specs_error"], "shots": shots, "refs": {}, "free": r["free"], "di": r["di"], "ms": r["ms"]})

    def finish(self):
        if pending:
            t, target, args = pending.pop(0)
            t.alive = False
            target(*args)

    def record_path(song):
        if not cur[1]["song_record"]:
            raise studio.StudioError("none")
        return cur[1]["song_record"]
    try:
        patch(threading, "Thread", thread)
        patch(fb, "time", SimpleNamespace(monotonic=lambda: cur[1]["clock"], time=lambda: cur[1]["wall"]))
        patch(fb.FilmIt, "_library", staticmethod(lambda: cur[1]["library"]))
        patch(fb.FilmIt, "_has_keeper", staticmethod(lambda s: s["keeper"]))
        patch(fb.FilmIt, "_preflight", preflight)
        patch(fb.practice, "current_id", lambda: cur[1]["current"])
        patch(fb.practice, "library", lambda: cur[1]["library"])
        patch(filming, "last_status", lambda: cur[1]["last"])
        patch(studio, "record_path", record_path)
        fb.FilmIt._finish_ = finish

        def press(it):
            op = R.choice(["filmIt", "filmSection", "filmSection", "choose", "close", "check", "_tick_check", "_finish_", "_finish_", "_finish_", "_finish_", "_finish_", "tuner_reading", "tuner_reading", "tuner_reading", "tuner_reading", "start", "start", "stop", "next", "_tick", "_tick", "_tick", "_tick", "handoff", "act", "act"])
            who = R.choice(["s1", "s2", "s3", "song"])
            return op, {"filmIt": [who], "filmSection": [who], "choose": [who], "act": [R.choice(["open:s1", "open", "check", "start", "start", "stop", "next", "close", "zap:é"])],
                        "tuner_reading": [R.choice([{"error": "gone"}] + [{"live": True, "pitched": True, "string": k % 3, "stringCents": u(-12, 12, 1), "level_db": u(-50, -5, 1)} for k in range(9)])]}.get(op, [])
        said = []
        real_act = fb.FilmIt.act
        patch(fb.FilmIt, "act", lambda self, a: said.append(real_act(self, a)))

        def shown(it):
            st = it._state
            out = [{k: st[k] for k in ("open", "song", "section", "name", "checking", "message", "handoff_in", "checked_ms", "view", "verdict", "session")}, [dict(c) for c in st["checks"]], it.brief(), it.rechecking, it._poll.interval(), it._armed, it._tuner is not None, said[-1] if said else None]
            said.clear()
            return out
        for ops, want in play_script(film, press, shown, answers, 13, 24):
            case("film.presses", {"ops": ops}, want)
        del fb.FilmIt._finish_
    finally:
        for m, n, v in reversed(was):
            setattr(m, n, v)
    del app


def make_youtube():
    """youtube.py against a made-up YouTube: words, bodies, order, retries, refusals, youtube.json. No sign-in, no network."""
    import youtube
    import youtube_fake as fake
    long, tag = "é" * 101, {"title": "Night Song", "artist": "Nobody - Topic"}
    sections = [{"name": "Night Song solo, part 1", "id": "n1"}, {"name": " night song ", "id": "n2"}, {"name": "The bit", "part": "Outro", "guitarist": "Al Örn", "id": 3}, {"name": "x", "part": "", "guitarist": None}, {"name": "x", "artist": "Dream Theater", "song": "Nothing"},
                {"name": "x", "artist": "Dream Theater", "song": "Nothing", "guitarist": ""}, {"name": "y", "song": "a <b>"}, {"name": long}, {"name": "Night Song – ünison: ", "artist": "Guitar"}]
    tagses = [tag, {"TITLE": " Night Song ", "Album_Artist": "Some–Topic"}, {"title": "Only"}, {"artist": "Only"}, {}, {"title": "İzmir", "artist": "Topic"}]
    edits = [{}, {"title": " Mine "}, {"title": long}, {"title": "", "tags": "a, b ,,c d"}, {"title": "T", "description": "<", "tags": "a,b"}, {"description": "x" * 5001}, {"tags": ["one", " two words ", ""]}, {"title": None, "tags": None}, {"tags": ",".join(["w" * 50] * 10)}, {"tags": ["w y" + "z" * 100] * 5, "title": "it's"}, {"tags": ",".join(["w" * 49] * 10)}]

    def meta_or(f):
        try:
            return f()
        except youtube.YouTubeError as e:
            return str(e)
    for sec in sections:
        for t in tagses:
            case("yt.metadata", {"section": sec, "tags": t}, json.loads(json.dumps(meta_or(lambda: youtube.metadata(sec, t)))))  # noqa: B023
    real = youtube.load_take, youtube.record_tags, youtube.duration, youtube._media, youtube.time, youtube.datetime
    d = Path(ROOT) / "yt" / "n1" / "1"
    try:
        youtube.load_take = lambda _d: (Path("/nowhere"), {"section": cur["section"]})
        youtube.record_tags = lambda _p: cur["tags"]
        load_edits = youtube.load_edits
        youtube.load_edits = lambda _d: cur["edits"]
        for sec in (sections[0], sections[6]):
            for t in tagses[:3]:
                for e in edits:
                    cur = {"section": sec, "tags": t, "edits": e}
                    case("yt.fill", cur, list(youtube.fill("x")))
        youtube.load_take, youtube.load_edits = real[0], load_edits
        busy, quota = fake.refused(503, "backendError"), fake.refused(403, "quotaExceeded", "The request cannot be completed")
        take = {"take": 3, "section": sections[0], "dropped": [], "keeper": True}
        two = [[200, {"items": [{"id": "PL7", "snippet": {"title": "Other"}}], "nextPageToken": "p&2 é"}], [200, {"items": [{"id": "PL9", "snippet": {"title": "Nobody playthroughs"}}]}]]
        waits = [[200, {"items": []}], [200, {"items": [{"processingDetails": {"processingStatus": "processing"}}]}], [200, {"items": [{"status": {"uploadStatus": "processed"}}]}]]
        done = {"video_id": "VID0", "url": "https://youtube.com/shorts/VID0", "privacy": "private", "title": "T é", "playlist": "Nobody playthroughs", "playlist_id": None, "comment_id": None, "playlist_error": "503 backendError", "dropped": ["neck"]}
        up = lambda *steps, **more: {"script": {"upload": list(steps), **more}}  # noqa: E731
        runs = [{}, {"send": False}, up(busy), up("go", busy, "go", "drop", "go", "half", "lost"), up("drop", "go", "lost", "go", "lost"), up(*[busy] * 8), up(*[busy] * 9), up(*["drop"] * 9), up("go", *[busy] * 8, "go", *[busy] * 8), up(quota), up("go", quota), up("go", fake.refused(400, "", "bad é")), up(fake.refused(400, "", "ECHO")), up(**{"commentThreads.insert": [fake.refused(400, "", "no: ECHO")]}),
                up(**{"playlists.list": two}), up(**{"playlists.insert": [quota]}), up(**{"playlistItems.insert": [quota]}), up(**{"commentThreads.insert": [fake.refused(403, "commentsDisabled")]}), up(**{"thumbnails.set": [fake.refused(403, "forbidden")]}), up(**{"thumbnails.set": [quota, busy]}), up(**{"thumbnails.set": [busy]}),
                up(**{"videos.list": waits}), up(**{"videos.list": [[200, {"items": [{"processingDetails": {"processingStatus": "failed"}}]}]]}), up(**{"videos.list": [[200, {"items": []}]]}), up(privacy="public"), {"thumb": False}, {"video": False}, {"seconds": 60.04}, {"seconds": 74.96}, {"seconds": None, "send": False},
                {"edits": {"title": "Mine é", "tags": "a, b"}}, {"edits": {"title": "<"}}, {"tags": {}}, {"before": done}, {"before": done, "again": True}, {"before": done, "send": False}, {"take": None}, {"take": {"take": 1}}, {"take": {**take, "dropped": ["neck", "wide"]}}, {"take": {"section": {"name": "Night Song"}}},
                {"finish": True, "before": done}, {"finish": True, "before": {**done, "playlist_item_id": "x", "comment_id": "y", "thumbnail": "set"}}, {"finish": True, "before": {**done, "comment_id": "y", "thumbnail": "not set"}, **up(**{"playlists.list": [quota]})}, {"finish": True}]
        for r in runs:
            c = {"send": True, "again": False, "finish": False, "thumb": True, "video": True, "seconds": 30.5, "tags": tag, "take": take, "edits": None, "before": None, "script": {}, **r}
            shutil.rmtree(Path(ROOT) / "yt", ignore_errors=True)
            d.mkdir(parents=True)
            for name, v in (("take.json", c["take"]), ("upload.json", c["edits"]), ("youtube.json", c["before"])):
                if v is not None:
                    (d / name).write_text(json.dumps(v, ensure_ascii=False, separators=(",", ":")))
            if c["video"]:
                (d / "short.mp4").write_bytes(bytes(k % 251 for k in range(2500)))
            if c["thumb"]:
                (d / "thumb.jpg").write_bytes(b"made-up picture")
            yt, told, clock = fake.Fake(json.loads(json.dumps(c["script"])), 1000), [], [0.0]

            def wait(s):
                told.append(["wait", float(s)])
                clock[0] += s
            youtube.record_tags = lambda _p: c["tags"]  # noqa: B023
            youtube.duration = lambda _p: c["seconds"]  # noqa: B023
            youtube._media = lambda path, mimetype, resumable=True: path
            youtube.time = SimpleNamespace(monotonic=lambda: clock[0])
            youtube.datetime = SimpleNamespace(now=lambda _tz: SimpleNamespace(isoformat=lambda timespec: "2026-12-26T00:00:00+00:00"))
            kw = {"progress": lambda s, f: told.append(["stage", s, f]), "youtube": yt, "send": lambda a, b: told.append(["note", a, b]), "sleep": wait}
            try:
                out = youtube.finish(d, **kw) if c["finish"] else youtube.publish(d, dry_run=not c["send"], again=c["again"], **kw)
            except youtube.YouTubeError as e:
                out = str(e)
            except Exception as e:  # noqa: BLE001 - what the app shows of it
                out = "connection lost" if isinstance(e, OSError) else youtube._reason(e)
            f = d / "youtube.json"
            case("yt.publish", c, {"out": out, "told": told, "log": yt.s.log, "file": f.read_text() if f.exists() else ""})
    finally:
        youtube.load_take, youtube.record_tags, youtube.duration, youtube._media, youtube.time, youtube.datetime = real
        youtube.load_edits = load_edits
        shutil.rmtree(Path(ROOT) / "yt", ignore_errors=True)


def make_short_view():
    """A Take's row and its SHORT preview, from made-up folders."""
    from guitarmood import takes_bridge as tb
    import youtube
    real = youtube.record_tags, studio.job
    root = Path(ROOT) / "yt"
    d = root / "n1" / "20261226-1"
    pick = lambda *xs: R.choice(xs)  # noqa: E731
    try:
        for _ in range(60):
            shutil.rmtree(root, ignore_errors=True)
            (d / "cuts").mkdir(parents=True)
            check_ = lambda: {"id": "sync:x", "label": "é", "level": pick("ok", "warn", "fail"), "detail": "d", "value": pick(None, 1, 2.5, "x", True), "at": pick(None, 1.5), **pick({}, {"button": "FIX", "set": {"cut": "plain", "é": [1, None, 2.5]}}, {"set": {}, "fix": "f", "fix_kind": "k", "angle": "neck"})}  # noqa: E731
            section = pick({"name": "Night Song solo", "id": "n1", "record": "/r/a"}, {"name": "Night Song solo", "artist": "Me", "song": "Night Song"}, {"id": "n1"}, None)
            files = {"take.json": {"take": pick(3, 0, None), "section": section, "angles": pick({"neck": "a.mkv", "wide": None}, {}, None), "skip": pick([], ["neck"], None), "short": pick(None, {}, {"cut": "plain", "tab": "off"}, {"cut": "?", "tab": False, "hook_rank": 2, "cuts": True}, {"tab": 0}, {"tab": None, "hook_rank": None})},
                     "qc.json": pick(None, {"rule": pick(1, 2, 2, 2), "ok": R.random() < 0.6, "rendered": pick("a", "b", ""), "checked": "now", "problems": pick([], ["p é"], ["p", "q"]), "warnings": pick([], ["w"]), "checks": [check_() for _ in range(3)], "shots": [{"start": 0.0, "end": 1.5, "angle": "neck", "frame": "thumb.jpg"}, {"start": 1.5, "end": 2, "angle": "wide", "frame": pick(None, "gone.jpg")}]}),
                     "short.json": pick(None, {}, {"rendered": "a", "warnings": list("abcd"), "tab": {"x": 1}, "encoder": {"kind": "cpu"}, "cut": {"kind": "hook", "hook": {"start": 8.25, "end": 9.75}}}, {"rendered": "b", "cut": {"kind": "plain", "hook": None}}),
                     "youtube.json": pick(None, {}, {"url": "u", "privacy": "public", "comment_id": "c", "thumbnail": "set"}, {"video_id": "x"}), "upload.json": pick(None, {"title": "Mine"}, {"title": "<", "tags": "a, b"}),
                     "cuts/cuts.json": pick(None, {"cuts": [{"name": "hook", "file": str(d / "short.mp4"), "thumb": str(d / "thumb.jpg"), "duration": 30.5}, {"name": "gone", "file": "/nowhere/x.mp4"}], "titles": ["a", "b"]}, {"cuts": None})}
            texts = {k: json.dumps(v, ensure_ascii=False) for k, v in files.items() if v is not None}
            for k in pick([], [], ["short.mp4"], ["short.mp4", "thumb.jpg"], ["short.mp4", "thumb.jpg", "preview.wav"]):
                texts[k] = "x"
            for k in ("qc.json", "short.json", "youtube.json", "upload.json"):
                if R.random() < 0.06:
                    texts[k] = "{oops"
            for k, v in texts.items():
                (d / k).write_text(v)
                os.utime(d / k, (1700000000, 1700000000))
            tags = pick({"title": "Night Song", "artist": "Nobody"}, {})
            job = pick(None, {"state": "running", "progress": 0.5, "note": None, "error": "é" * 400}, {"state": "failed", "error": None}, {"id": "x"})
            youtube.record_tags = lambda _p: tags  # noqa: B023
            studio.job = lambda _i: job  # noqa: B023
            case("short.view", {"files": texts, "tags": tags, "job": job}, tb.short_view(d))
            has = lambda n: str(d / n) if n in texts else None  # noqa: E731,B023
            t = {"section": "n1", "name": "Night", "dir": str(d), "take": pick(None, 4), "recorded": pick("", "2026"), "keeper": pick(True, False), "is_current_keeper": pick(True, False), "angles": pick({}, {"wide": "/w", "neck": None}, {"b": "/b", "é": "/e", "a": "/a"}), "dropped": pick([], ["neck"]), "short": has("short.mp4"), "thumb": has("thumb.jpg"),
                 "report": files["short.json"], "job": job, "seconds": pick(None, 31.25)}
            case("short.row", {"files": texts, "take": t}, tb.describe(t))
    finally:
        youtube.record_tags, studio.job = real
        shutil.rmtree(root, ignore_errors=True)


def md5_of(path, which):
    return subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-threads", "1", "-i", str(path), "-map", f"0:{which}:0", "-f", "md5", "-"], capture_output=True, text=True).stdout.strip()


def make_runs():
    """The real ffmpeg on test patterns and tones, small and short: what the render makes, decoded; and qc's verdicts on
    good and broken Shorts. One ffmpeg at a time."""
    from fractions import Fraction  # noqa: F401
    d = Path(ROOT) / "take"
    work = d / ".render"
    ff = ["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-y", "-threads", "1"]
    enc = ["-c:v", "libx264", "-preset", "ultrafast", "-threads", "1", "-pix_fmt", "yuv420p", "-g", "15"]
    lav = lambda spec: ["-f", "lavfi", "-i", spec]  # noqa: E731
    wide = [*ff, *lav("testsrc2=s=160x90:r=30:d=3"), *lav("sine=f=440:r=48000:d=3"), *enc, "-c:a", "pcm_s16le", f"{d}/wide.mkv"]
    neck = [*ff, *lav("testsrc=s=90x160:r=30:d=2.5"), *enc, f"{d}/neck.mkv"]
    phone = [*ff, *lav("testsrc2=s=160x90:r=30:d=2"), *lav("sine=f=330:r=48000:d=2"), *enc, "-c:a", "aac", "-f", "mpegts", f"{d}/phone.ts"]
    tone = lambda name, expr, s=3: [*ff, *lav(f"aevalsrc='{expr}|{expr}':s=48000:d={s}"), "-c:a", "pcm_f32le", f"{d}/{name}"]  # noqa: E731
    master = tone("master.wav", "0.3*sin(2*PI*220*t)")
    old = render.SIZE, render.vaapi_ok
    render.SIZE = (108, 192)

    def fresh(make, files=()):
        shutil.rmtree(ROOT, ignore_errors=True)
        work.mkdir(parents=True)
        for m in make:
            subprocess.run(m, check=False, capture_output=True)
        for n, text in dict(files).items():
            (d / n).write_text(text if isinstance(text, str) else json.dumps(text))

    def or_why(f):
        try:
            return f()
        except (render.RenderError, qc.QCError) as e:
            return str(e)
    never = lambda: False  # noqa: E731
    try:
        spec = {"wide": {"name": "wide", "kind": "v4l2", "crop": "left"}, "neck": {"name": "neck", "kind": "srt", "rotate": 180}}
        offs = {"wide": 0.0, "neck": 0.25}
        ass = "[Script Info]\nScriptType: v4.00+\nPlayResX: 108\nPlayResY: 192\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, Bold, Alignment\nStyle: A,Sans,40,&H00FFFFFF,-1,5\n\n[Events]\nFormat: Layer, Start, End, Style, Text\nDialogue: 0,0:00:00.10,0:00:00.40,A,7 é\n"
        encodes = [([(0.0, 0.7, "wide", 0.0), (0.7, 1.5, "neck", 0.7)], 1.5, 0.5, "x264", [wide, neck, master]), ([(0.0, 1.0, "neck", 0.0)], 1.0, 0.1, "x264", [neck, master]), ([(0.0, 0.5, "wide", 0.0)], 0.5, 0.5, "x264", [master]), ([(0.0, 0.5, "wide", 0.0)], 0.5, 0.5, "x264", [wide]), ([(0.0, 0.5, "wide", 0.0)], 0.5, 0.5, "x264", [wide, master], "tab.ass"), ([(0.0, 0.5, "wide", 0.0)], 0.5, 0.5, "vaapi", [wide, master])]
        for shots, dur, t0, kind, make, *over in encodes:
            texts = {".render/tab.ass": ass} if over else {}
            fresh(make, texts)
            angles_ = {n: {"path": str(d / f"{n}.mkv"), "offset": offs[n], "spec": spec[n]} for n in spec}

            def go(shots=shots, dur=dur, t0=t0, kind=kind, angles_=angles_, over=over):
                out, used = render._encode(d, {"take_start": t0, "duration": dur}, shots, angles_, d / "master.wav", work, lambda *a: None, never, 0.05, dur, work / "tab.ass" if over else None, "short.mp4", kind)
                return [used, render.probe(out)["duration"], md5_of(out, "v"), md5_of(out, "a")]
            case("run.encode", {"make": make, "files": texts, "encode": {"overlay": ".render/tab.ass" if over else None, "shots": [{"start": a, "end": b, "src": s, "path": str(d / f"{n}.mkv"), "offset": offs[n], "spec": spec[n]} for a, b, n, s in shots], "take_start": t0, "duration": dur, "master": str(d / "master.wav"), "work": str(work),
                                                                                  "out_name": "short.mp4", "kind": kind, "width": 108, "height": 192}}, or_why(go))
        for expr in ("0.05*sin(2*PI*220*t)+0.02*sin(2*PI*3000*t)", "0.9*sin(2*PI*110*t)*gt(mod(t,0.5),0.4)", "0"):
            make = [tone("mix.wav", expr)]
            fresh(make)

            def go():
                out, i, tp, gain = render._master(render.decode(d / "mix.wav"), work, name="master.wav")  # noqa: B023
                subprocess.run([*render.NICE, "ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(out), "-c:a", "pcm_s24le", str(work / "preview.wav")], check=True)
                return [i, max(tp, -999.0), round(gain, 6), md5_of(out, "a"), md5_of(work / "preview.wav", "a")]
            case("run.master", {"make": make, "path": str(d / "mix.wav")}, or_why(go))
        fresh([phone])
        out = render._indexed(d / "phone.ts", work)
        case("run.index", {"make": [phone], "path": str(d / "phone.ts")}, [str(out), render.probe(out)["duration"], md5_of(out, "v")])
        fresh([wide])
        args = ["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", "1.2000", "-i", f"{d}/wide.mkv", "-frames:v", "1", "-vf", render.picture(spec["wide"]), "-q:v", "3", str(work / "thumb.jpg")]
        subprocess.run(args, check=True)
        case("run.thumb", {"make": [wide], "args": args}, md5_of(work / "thumb.jpg", "v"))
        fresh([])
        made = cues.render(out=Path(ROOT) / "cues")
        case("run.chimes", {"make": []}, [[n, cues.peak_db(Path(ROOT) / "cues" / f"{n}.flac"), md5_of(Path(ROOT) / "cues" / f"{n}.flac", "a")] for n in made])

        render.SIZE = old[0]
        # qc on made-up Shorts: 3 s, two cameras (wide to 1.5 s, neck after)
        good = "testsrc2=s=108x192:r=60:d=3"
        snd = "aevalsrc='0.215*sin(2*PI*220*t)|0.215*sin(2*PI*220*t)':s=48000:d=3"
        short = lambda pic, sound=snd, extra=(): [*ff, *lav(pic), *(lav(sound) if sound else []), *enc, "-r", "60", *(["-c:a", "aac", "-b:a", "128k"] if sound else []), *extra, f"{d}/short.mp4"]  # noqa: E731
        join = lambda *parts: ";".join(f"{p}[p{i}]" for i, p in enumerate(parts)) + ";" + "".join(f"[p{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}"  # noqa: E731
        pat, still, dark = (lambda s: f"testsrc2=s=108x192:r=60:d={s}"), (lambda s: f"color=gray:s=108x192:r=60:d={s}"), (lambda s: f"color=black:s=108x192:r=60:d={s}")
        shorts = {"good": short(good), "froze a little": short(join(pat(0.5), still(0.7), pat(1.8))), "froze": short(join(pat(1.6), still(1.2), pat(0.2))), "froze under the limit": short(join(pat(1), still(0.4), pat(1.6))), "froze over the cut": short(join(pat(1.1), still(0.8), pat(1.1))),
                  "one black frame": short(join(pat(1), dark("0.016667"), pat(2))), "black": short(join(pat(0.3), dark(0.5), pat(1), dark(0.05), pat(1.15))), "all black": short(dark(3)), "nearly black": short("color=0x101010:s=108x192:r=60:d=3"), "30 fps doubled": short("testsrc2=s=108x192:r=30:d=3"),
                  "no sound": short(good, None), "silent": short(good, "anullsrc=r=48000:cl=stereo:d=3"), "loud": short(good, snd.replace("0.215*", "1.4*")), "landscape": short(good.replace("108x192", "192x108")), "half as long": short(good.replace("d=3", "d=1.5"), snd.replace("d=3", "d=1.5")),
                  "not a video": ["sh", "-c", f"printf broken > {d}/short.mp4"], "cut short": ["sh", "-c", " ".join(__import__("shlex").quote(a) for a in short(good)) + f"; head -c 60000 {d}/short.mp4 > {d}/x; mv {d}/x {d}/short.mp4"], "turned": ["true"]}
        cam = lambda keep: [*ff, *lav("testsrc=s=64x36:r=30:d=3.2"), "-vf", f"select='{keep}'", "-fps_mode", "passthrough", *enc, f"{d}/neck.mkv"]  # noqa: E731
        holes = {"": "1", "one": "not(eq(n,60))", "long": "not(between(n,60,71))", "some": "not(between(n,60,63))", "every tenth": "mod(n,10)"}
        ids = ("format", "duration", "loudness", "true_peak", "picture")
        real = {k: getattr(qc, k) for k in ("scan_video",)}
        runs = [(k, "") for k in shorts if k != "turned"] + [("good", h) for h in holes if h]
        for which, hole in runs:
            make = [shorts[which], [*ff, *lav("testsrc=s=64x36:r=30:d=3.2"), *enc, f"{d}/wide.mkv"], cam(holes[hole])]
            files = {"take.json": {"take": 1, "section": {"name": "N", "cue": 1.0, "first_note": 2.0, "end": 5.0}, "angles": {"wide": "wide.mkv", "neck": "neck.mkv", "extra": None}},
                     "short.json": {"rendered": "now", "duration": 3.0, "timeline": {"take_start": 0.1}, "cut": {"kind": "plain"}, "cuts": [{"start": 0.0, "end": 1.5, "angle": "wide", "src": 0.0}, {"start": 1.5, "end": 3.0, "angle": "neck", "src": 1.5}],
                                    "angles": {"wide": {"used": True, "role": "wide", "offset": 0.0, "method": "clock"}, "neck": {"used": True, "role": "fretboard", "offset": 0.05, "method": "clock"}, "extra": {"used": False}}}}
            fresh(make, files)

            def go():
                q = qc.check(d, rig_live=never, poll=0.05)
                return [[c for c in q["checks"] if c["id"] in ids or c["id"].split(":")[0] in ("dropped", "frozen", "black")], q["shots"]]
            got = or_why(go)
            print("qc", which, hole, [(c["id"], c["level"]) for c in got[0] if c["level"] != "ok"] if isinstance(got, list) else got, file=sys.stderr)
            case("run.look", {"make": make, "files": files}, json.loads(json.dumps(got, default=float)))
        del real
    finally:
        render.SIZE, render.vaapi_ok = old
        shutil.rmtree(ROOT, ignore_errors=True)


def make_shorts():
    """render.render and qc.check end to end on made-up Takes: a song of pulsed noise and plucked tones, two test-pattern
    cameras that heard it, one of them out of sync in two of the Takes. 108x192, x264, one ffmpeg at a time."""
    import practice
    d = Path(ROOT) / "take"
    recs = Path(ROOT) / "records"
    ff = ["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-y", "-threads", "1"]
    back = "0.25*(random(0)*2-1)*exp(-8*mod(t,0.5))+0.08*sin(2*PI*55*t)"
    pluck = "(0.3*sin(2*PI*(196+49*floor(mod(t*2,5)))*t)+0.08*(random(1)*2-1))*exp(-5*mod(t,0.25*(1+gt(mod(t,4),2))))"
    song = lambda expr, to: [*ff, "-f", "lavfi", "-i", f"aevalsrc='{expr}|{expr}':s=48000:d=14", str(recs / to)]  # noqa: E731
    late = lambda src, start, out, more="", ch="2", s="8.5": [*ff, "-ss", start, "-t", s, "-i", str(recs / src), "-af", f"adelay=30:all=1{more}", "-ac", ch, "-c:a", "pcm_f32le", str(d / out)]  # noqa: E731
    video = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "15", "-c:a", "pcm_s16le"]
    cam = lambda pic, src, start, out, more="anull": [*ff, "-f", "lavfi", "-i", f"{pic}=s=160x90:r=30:d=8", "-ss", start, "-t", "8", "-i", str(recs / src), "-af", more, *video, "-shortest", str(d / out)]  # noqa: E731
    stems = "stems/s1/guitar.flac"
    base = [["mkdir", "-p", str(recs / "backing"), str(recs / "stems/s1")], song(back, "backing/s1.no-guitar.flac"), song(pluck, stems), song(f"{back}+{pluck}", "s1.flac"),
            late(stems, "2", "rig-Rig_Print-1.wav"), late(stems, "2", "rig-DI-1.wav", ",volume=0.5", "1"), late("s1.flac", "2", "rig-Record_Print-1.wav"),
            cam("testsrc2", "s1.flac", "2.2", "wide.mkv")]
    neck = cam("testsrc", "s1.flac", "2.1", "neck.mkv", "volume=0.6")
    noise = [*ff, "-f", "lavfi", "-i", "testsrc=s=160x90:r=30:d=8", "-f", "lavfi", "-i", "anoisesrc=r=48000:d=8:a=0.2:seed=7", *video, str(d / "neck.mkv")]
    # the neck camera's sound slips 150 ms after its shot: it's placed by the longer part, so the shot itself is off
    slips = cam("testsrc", "s1.flac", "4", "neck.mkv", "asplit[a][b];[a]atrim=0:2.7,asetpts=PTS-STARTPTS[c];[b]atrim=2.85,asetpts=PTS-STARTPTS[e];[c][e]concat=v=0:a=1")
    clock = [["touch", "-d", "2026-01-01 10:00:08.6", str(d / "rig-Rig_Print-1.wav")], ["touch", "-d", "2026-01-01 10:00:08.65", str(d / "wide.mkv"), str(d / "neck.mkv")]]
    buried = [[*ff, "-ss", "3", "-t", "7", "-i", str(recs / "s1.flac"), "-c:a", "pcm_s24le", str(d / "preview.wav")]]
    mute = [*ff, "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=8.5", "-c:a", "pcm_f32le", str(d / "rig-Rig_Print-1.wav")]
    takes = {"hook": ([neck], "hook", []), "plain": ([neck], "plain", []), "another song's sound on a camera": ([noise], "hook", []), "a camera's sound slips": ([slips], "hook", []),
             "the master isn't the render's": ([neck], "plain", buried), "no DI, no Record Print": ([neck, ["rm", str(d / "rig-DI-1.wav"), str(d / "rig-Record_Print-1.wav")]], "plain", []), "a silent Rig Print": ([neck, mute], "hook", [])}
    old = render.SIZE, render.ENCODER, render.check_short, studio.RECORDS, practice.SECTION
    sys.modules["studio_analysis"] = None  # no librosa: the bars are the bpm's
    render.SIZE, render.ENCODER, render.check_short = (108, 192), "x264", lambda *a, **k: {}
    studio.RECORDS, practice.SECTION = recs, Path(ROOT) / "section.json"
    never = lambda: False  # noqa: E731
    try:
        for name, (more, cut, after) in takes.items():
            shutil.rmtree(ROOT, ignore_errors=True)
            d.mkdir(parents=True)
            info = {"take": 1, "section": {"id": "s1", "name": "Night solo", "record": str(recs / "s1.flac"), "cue": 2.0, "first_note": 3.0, "end": 10.0, "bpm": 120}, "short": {"cut": cut, "tab": "off"},
                    "angles": {"wide": "wide.mkv", "neck": "neck.mkv", "gone": None}}
            specs = [{"name": "wide", "crop": "left"}, {"name": "neck", "rotate": 180, "role": "fretboard"}]
            (d / "take.json").write_text(json.dumps(info))
            (Path(ROOT) / "angles.json").write_text(json.dumps(specs))
            make = [*base, *more, *clock]
            for m in make:
                subprocess.run(m, check=True)
            try:
                r = render.render(d, rig_live=never, poll=0.05)
                for m in after:
                    subprocess.run(m, check=True)
                q = qc.check(d, rig_live=never, poll=0.05)
                got = [{k: v for k, v in r.items() if k not in ("rendered", "qc")}, md5_of(d / "short.mp4", "v"), md5_of(d / "short.mp4", "a"), md5_of(d / "preview.wav", "a"), md5_of(d / "thumb.jpg", "v"),
                       q["ok"], q["problems"], q["warnings"], q["checks"], q["shots"]]
            except (render.RenderError, qc.QCError) as e:
                got = str(e)
            print("short", name, got[5:8] if isinstance(got, list) else got, file=sys.stderr)
            case("short.whole", {"name": name, "make": make, "files": {"take.json": info}, "specs": specs, "after": after}, json.loads(json.dumps(got, default=float)))
    finally:
        render.SIZE, render.ENCODER, render.check_short, studio.RECORDS, practice.SECTION = old
        shutil.rmtree(ROOT, ignore_errors=True)


def make_desk():
    """The TAKES screen: random presses on today's bridge, its files and programs answered from a script."""
    import shutil as sh
    import threading
    os.environ["QT_QPA_PLATFORM"], os.environ["GUITARMOOD_YOUTUBE"] = "offscreen", f"{ROOT}/yt"
    os.environ.pop("GUITARMOOD_YOUTUBE_STATUS", None)
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication.instance() or QCoreApplication([])
    from guitarmood import takes_bridge as tb
    ans, log = {}, []

    def told(key, err=OSError):
        if ans.get(key):
            raise err(ans[key])

    def act(what, *a, fail=""):
        log.append([what, *a])
        told(fail)

    class Proc:
        def __init__(self, cmd, **_):
            if cmd[0] == "mpv":
                log.append(["film", next(c for c in cmd if c.startswith("--title="))[8:], cmd[-1]])
                told("play_error")
                self.poll = lambda: 0
                return
            log.append(["publish", cmd[-1]])
            self.stdout, self.stderr, self.returncode = iter(x + "\n" for x in ans["lines"]), SimpleNamespace(read=lambda: ans["err"]), ans["code"]

        def wait(self, *_):
            return 0

    def run(cmd, **_):
        what = next((c for c in cmd if c in ("preview", "check", "status", "auth")), "?")
        if what != "status":
            log.append([what] if what == "auth" else [what, cmd[-1]])
        return SimpleNamespace(returncode=0 if what == "status" else ans["code"], stdout=ans["status"] if what == "status" else ans["out"], stderr=ans["err"])

    def view(d):
        told("view_error")
        return {"dir": str(d), **json.loads(json.dumps(ans["view"]))}
    held = [False]
    mods = [(render, "takes", lambda sec: told("list_error") or [{"section": sec}]), (render, "keep", lambda d: act("keep", d, fail="keep_error")), (render, "delete", lambda d: act("delete", d, fail="delete_error")),
            (render, "queue_render", lambda d, spawn=None: act("queue", str(d), fail="queue_error")), (render, "_take_dir", Path), (render, "_info", lambda d: told("read_error") or json.loads(json.dumps(ans["info"]))),
            (render, "_write_info", lambda d, info: act("write", str(d), info, fail="write_error")), (render, "wav_seconds", lambda w: 1.0),
            (tb.practice, "Mpv", lambda w, *a, **k: act("play", w, fail="play_error") or SimpleNamespace(close=lambda: None, alive=lambda: True)),
            (tb, "describe", lambda t: t), (tb, "short_view", view), (tb, "ao", lambda: ([], {})), (subprocess, "Popen", Proc), (subprocess, "run", run),
            (threading, "Thread", lambda target=None, **k: SimpleNamespace(start=(lambda: log.append(["held"])) if ans["held"] else target)), (os, "killpg", lambda *a: None)]
    was = [(m, n, getattr(m, n)) for m, n, _ in mods]
    sh.rmtree(ROOT, ignore_errors=True)
    for d in ("t1", "t2/cuts", "t3"):
        Path(ROOT, d).mkdir(parents=True)
    for d in ("t1", "t2"):
        for f in ("take.json", "short.mp4", "preview.wav"):
            Path(ROOT, d, f).touch()
    Path(ROOT, "t2/cuts/hook.mp4").touch(), Path(ROOT, "t2/cuts/hook.txt").touch()
    for m, n, v in mods:
        setattr(m, n, v)
    try:
        for round_ in range(44):
            log.clear()
            ans.update(held=False)
            desk, ops, want = tb.Takes(stop_practice=lambda: log.append(["stop_practice"])), [], []
            desk.openRequested.connect(lambda: log.append(["show"]))
            for press in range(22):
                d = f"{ROOT}/" + R.choice(["t1", "t1", "t2", "t3"])
                bad = lambda p=0.15: R.choice(["disk full", "no é"]) if R.random() < p else ""  # noqa: E731
                ans.clear()
                ans.update(list_error=bad(0.05), keep_error=bad(), delete_error=bad(), queue_error=bad(), read_error=bad(0.1), write_error=bad(0.1), play_error=bad(), view_error=bad(0.05), code=R.choice([0, 0, 1]),
                           err=R.choice(["", "one\ntwo é\n", "  \n"]), out=R.choice(["", "x\nOK ready\nmore", "NOT OK 2\n", "fine"]), status=R.choice(["Signed in: Nobody \n", "Signed in: A", "", "not signed in"]),
                           lines=R.choice([[], ["upload 10 %", "", "uploads x", "playlist"], ["  thumbnail set ", "odd"]]),
                           info=R.choice([{"angles": {"wide": "w", "neck": "n", "pick": None}, "short": {"cut": "hook"}}, {"angles": {"wide": "w"}, "skip": ["neck"]}, {"angles": {"wide": "w", "neck": "n"}, "dropped": ["wide"], "skip": None, "z": 1}]),
                           view={"short": R.choice(["/s.mp4", "/s.mp4", "/s.mp4", ""]), "youtube": R.choice([None, None, None, None, {"url": "https://x/1"}]), "meta_error": R.choice(["", "", "", "too long"]), "meta": {"title": "T", "description": "D"},
                                 "qc": R.choice([None, {"ok": True, "stale": False, "problems": []}, {"ok": True, "stale": False, "problems": []}, {"ok": False, "stale": False, "problems": ["Peaks"]}, {"ok": False, "stale": False, "problems": ["Peaks", "Black"]}, {"ok": True, "stale": True, "problems": []}])})
                op = R.choice(["open", "open", "close", "show", "refresh", "hear", "watch", "watchFile", "stop", "keep", "remove", "remove", "remove", "cancelConfirm", "renderShort", "openShort", "openShort", "openShort", "closeShort", "setMeta", "resetMeta", "upload", "upload", "upload", "upload", "cancelUpload", "recheck", "recheck", "renderWith", "renderWithout", "signIn", "publish"])
                if round_ == 0 and press < 9:  # a Take deleted while it plays, and while another does
                    op, d = [("watch", "t1"), ("remove", "t1"), ("remove", "t1"), ("watch", "t2"), ("remove", "t1"), ("remove", "t1"), ("hear", "t1"), ("remove", "t1"), ("remove", "t1")][press]
                    d = f"{ROOT}/{d}"
                    ans.update(play_error="", delete_error="", code=0)
                ans["held"] = op == "recheck" and R.random() < 0.4
                arg = {"open": [R.choice(["", "s1"])], "show": ["s2"], "watchFile": [R.choice([f"{ROOT}/t2/cuts/{x}" for x in ("hook.mp4", "hook.txt", "no.mp4")] + [f"{ROOT}/t1/short.mp4"])], "setMeta": [R.choice(["title", "tags", "other"]), R.choice(["T", "Né"])],
                       "upload": [d, R.random() < 0.4], "renderWith": [d, json.dumps(R.choice([{"cut": "plain"}, {"cut": "hook", "hook_rank": 1}, {"tab": "off"}, {"tab": "auto", "cuts": True}, {"cuts": False, "odd": 1}, {"tab": False}]))],
                       "renderWithout": [d, R.choice(["wide", "neck", ""]), R.random() < 0.7]}.get(op, [d] if op in ("hear", "watch", "keep", "remove", "renderShort", "openShort", "recheck", "publish") else [])
                notes_ = Path(desk._short_dir or f"{ROOT}/t3") / "upload.json"
                notes_.write_text("{}") if op == "resetMeta" else notes_.unlink(missing_ok=True)
                there = {"wav": Path(d, "preview.wav").is_file(), "take": Path(d, "take.json").is_file(), "file": Path(arg[0]).is_file() if op == "watchFile" else Path(d, "short.mp4").is_file()}
                if op == "publish":
                    ans["was_signed"] = True
                getattr(desk, op)(*arg)
                if op == "setMeta" and notes_.exists():
                    log.append(["meta", *json.loads(notes_.read_text()).popitem()])
                if op == "resetMeta" and not notes_.exists():
                    log.append(["forget"])
                st = desk._state
                ops.append({"op": op, "args": arg, "dir": d, **{k: v for k, v in ans.items() if k != "was_signed"}, **there})
                want.append([list(map(list, log)), {k: st[k] for k in ("takes", "section", "playing", "busy", "message", "youtube", "confirm", "upload_confirm")}, [st["short"].get("dir", ""), st["short"].get("checking", False), st["short"].get("uploading", "")], desk._poll.isActive()])
                log.clear()
            desk._poll.stop(), desk._clock.stop()
            case("takes.presses", {"ops": ops}, want)
    finally:
        for m, n, v in was:
            setattr(m, n, v)
        sh.rmtree(ROOT, ignore_errors=True)
    del app, held


def build():
    old, subprocess.run = subprocess.run, record
    make_cues()
    make_angles()
    subprocess.run = old
    make_render()
    for name in ("make_qc", "make_filming", "make_pipeline", "make_studio", "make_tab", "make_reach", "make_measure", "make_board", "make_files", "make_session", "make_media", "make_desk", "make_screens", "make_film_screen", "make_youtube", "make_short_view", "make_runs"):
        if name in globals():
            if name in ("make_reach", "make_media", "make_desk", "make_screens", "make_film_screen", "make_youtube", "make_runs"):
                SPLIT.append(len(CASES))
            globals()[name]()


if __name__ == "__main__":
    if "--short" in sys.argv:  # only the whole Shorts
        make_shorts()
        (HERE / "short.jsonl").write_text("\n".join(CASES) + "\n")
        print(f"short.jsonl: {len(CASES)} cases")
        sys.exit(0)
    if "--run" in sys.argv:  # only the cases that run ffmpeg
        make_runs()
        (HERE / "run.jsonl").write_text("\n".join(CASES) + "\n")
        print(f"run.jsonl: {len(CASES)} cases")
        sys.exit(0)
    build()
    half = {"cases.jsonl": CASES[:SPLIT[0]], "more.jsonl": CASES[SPLIT[0]:SPLIT[1]], "media.jsonl": CASES[SPLIT[1]:SPLIT[2]], "screens.jsonl": CASES[SPLIT[2]:SPLIT[3]], "desk.jsonl": CASES[SPLIT[3]:SPLIT[4]], "film.jsonl": CASES[SPLIT[4]:SPLIT[5]], "youtube.jsonl": CASES[SPLIT[5]:SPLIT[6]], "run.jsonl": CASES[SPLIT[6]:]}
    if "--check" in sys.argv:
        same = all((HERE / f).read_text() == "\n".join(c) + "\n" for f, c in half.items())
        print("the cases match the Python" if same else "the cases differ from the Python")
        sys.exit(0 if same else 1)
    for f, c in half.items():
        (HERE / f).write_text("\n".join(c) + "\n")
        print(f"{f}: {len(c)} cases, {(HERE / f).stat().st_size} bytes")
