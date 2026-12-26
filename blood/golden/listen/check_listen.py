"""Runs coach.py, studio_analysis.py and metronome.py and the Blood `listen` command on the same made-up sounds and
compares what they say. Needs ffmpeg (with soxr) and librosa.

    blood build --release listen.cli.main -o LISTEN_BINARY
    PYTHONPATH=<repo> python check_listen.py LISTEN_BINARY NEW_FOLDER

Tolerances, set before the first run (librosa works in 32-bit floats and through soxr, we don't):
  a pass     score within 1 point, latency within 1 ms, 98 % of the expected notes at the same time (5.9 ms, a frame),
             with the same pitch and the same verdict
  a song     tempo and the number of beats the same, 98 % of the beats and downbeats within a frame (23 ms), levels within 0.1 dB,
             80 % of the stretches starting at the same beat
  its grid   98 % of the beats within 6 ms and as steady, 90 % of the bar lines
  a click    each 16-bit sample within 1
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

import numpy as np

import metronome
import studio

REPO = Path(studio.__file__).resolve().parent
SR = 44100
rng = np.random.default_rng(5)
checked = wrong = 0


def check(ok, what, *more):
    global checked, wrong
    checked += 1
    if not ok:
        wrong += 1
        print("MISMATCH", what, *[str(m)[:300] for m in more])


def pluck(midi, long, gain=0.3, bright=0.55):
    f = 440 * 2 ** ((midi - 69) / 12)
    t = np.arange(int(long * SR)) / SR
    y = sum(bright**h * np.sin(2 * np.pi * f * (h + 1) * t + h) * np.exp(-t * (2.5 + 1.5 * h)) for h in range(8) if f * (h + 1) < 16000)
    y[:60] *= np.linspace(0, 1, 60)
    y[-200:] *= np.linspace(1, 0, 200)
    return gain * y


def flac(path, x, rate=SR, *more):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", str(1 if x.ndim == 1 else 2), "-i", "-", "-ar", str(rate), *more, str(path)], input=x.astype("f4").tobytes(), check=True)


def add(y, t, x):
    i = int(t * SR)
    y[i:i + len(x)] += x[:max(0, len(y) - i)]


def song(root):
    """90 s: drums at 128, 96 and 150 beats a minute, a riff that changes with them, a voice."""
    n = 90 * SR
    drums, guitar, voice = np.zeros(n), np.zeros(n), np.zeros(n)
    t, k, notes = 0.7, 0, []
    kick = np.sin(2 * np.pi * 70 * np.arange(6000) / SR) * np.exp(-np.arange(6000) / 1500)
    while t < 88:
        part = 0 if t < 30 else 1 if t < 58 else 2
        beat = 60 / (128, 96, 150)[part]
        if k % 4 == 0 or (part == 2 and k % 4 == 2):
            add(drums, t, 0.7 * kick * (1 if k % 4 == 0 else 0.5))
        hiss = rng.normal(0, 1, 5000) * np.exp(-np.arange(5000) / (900 if k % 2 else 200))
        add(drums, t, hiss * (0.35 if k % 2 else 0.12))
        add(drums, t + beat / 2, 0.08 * rng.normal(0, 1, 1200) * np.exp(-np.arange(1200) / 200))
        for h in range((2, 1, 4)[part]):
            m = int(rng.choice(((40, 43, 45, 47), (52, 55, 59, 64), (57, 60, 64, 69))[part]))
            add(guitar, t + h * beat / (2, 1, 4)[part], pluck(m, 1.2 * beat / (2, 1, 4)[part] + 0.1))
            notes.append((t + h * beat / (2, 1, 4)[part], m))
        if part == 1:
            add(voice, t, pluck(67 + k % 5, beat, 0.2, 0.3))
        t += beat + rng.normal(0, 0.002)
        k += 1
    mix = drums + guitar + voice
    late = np.zeros(1105)
    flac(root / "records/made-up.flac", np.stack([mix, 0.9 * mix], 1).reshape(-1, 2) * 0.7, SR, "-metadata", "title=Made Up", "-metadata", "artist=Nobody")
    for name, x in (("drums", drums), ("guitar", guitar), ("vocals", voice)):
        flac(root / f"records/stems/made-up/{name}.flac", np.concatenate([late, x]) * 0.7)
    return notes


def di(path, notes, section, speed, late, miss, off, extra):
    """The owner's dry guitar over a Section, as they might play it."""
    cue, end = section["cue"], section["end"]
    y = np.zeros(int((end - cue) / speed * SR) + SR)
    for t, m in notes:
        if cue <= t < end and rng.random() > miss:
            m = m + (0 if rng.random() > off else int(rng.choice([-2, 1, 5])))
            add(y, max(0, (t - cue) / speed + late + rng.normal(0, 0.006)), pluck(m, 0.35, 0.5, 0.35))
            if rng.random() < extra:
                add(y, max(0, (t - cue) / speed + late + 0.07), pluck(m + 2, 0.1, 0.4))
    y += rng.normal(0, 1e-4, len(y))
    if path.suffix == ".f32":
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-ar", "48000", "-f", "f32le", str(path)], input=y.astype("f4").tobytes(), check=True)
    else:
        flac(path, y, 48000)


def share(pairs):
    pairs = list(pairs)
    return sum(pairs) / max(1, len(pairs))


def near(a, b, within):
    b = np.asarray(b, float)
    return share(bool(len(b)) and np.abs(b - x).min() <= within for x in a)


def compare_pass(name, a, b):
    check(abs(a["score"] - b["score"]) <= 1, f"{name}: score", a["score"], b["score"])
    check(abs(a["latency_ms"] - b["latency_ms"]) <= 1, f"{name}: latency", a["latency_ms"], b["latency_ms"])
    for k in ("rule", "speed", "seconds", "section", "bar_grid", "stem_lag_ms"):
        check(a[k] == b[k], f"{name}: {k}", a[k], b[k])
    at = {round(n["t"], 3): n for n in b["notes"]}
    match = [next((at[t] for t in at if abs(t - n["t"]) <= 0.0061), None) for n in a["notes"]]
    ok = share(m is not None and m["midi"] == n["midi"] and m["ok"] == n["ok"] for n, m in zip(a["notes"], match))
    check(ok >= 0.98 and abs(len(a["notes"]) - len(b["notes"])) <= 0.02 * len(a["notes"]), f"{name}: notes", ok, len(a["notes"]), len(b["notes"]))
    print(f"{name}: score {a['score']} and {b['score']}, latency {a['latency_ms']} and {b['latency_ms']} ms, sure {a['latency_confidence']} and {b['latency_confidence']}, "
          f"{len(a['notes'])} and {len(b['notes'])} notes, {100 * ok:.1f} % alike, extras {len(a['extras'])} and {len(b['extras'])}, clean {a['clean']} {b['clean']}")


def main():
    binary, root = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    root.mkdir(parents=True)
    notes = song(root)

    def run(new, *args, stdin=None):
        script = {"score": "coach.py", "worker": "coach_worker.py"}.get(args[0], "studio_analysis.py")
        old = [sys.executable, str(REPO / script), *(args[1:] if args[0] == "worker" else args)]
        env = {**os.environ, "SHORTS_RECORDS": str(root / "records"), "HOME": str(root), "XDG_CACHE_HOME": str(root / ("new" if new else "old"))}
        p = subprocess.run([str(binary), *args] if new else old, capture_output=True, text=True, env=env, input=stdin)
        if p.returncode:
            print("exit", p.returncode, args, p.stderr[-600:])
        return p.stdout

    both = [run(new, "overview", "made-up") for new in (False, True)]
    print(both[1])
    def lines(s):
        head, _, rows = s.partition("gtr-song\n")
        return head, [re.findall(r"[-+]?\d+\.\d|-(?= |$)|\d+:\d\d\.\d", r) for r in rows.splitlines()]
    (ha, ra), (hb, rb) = map(lines, both)
    check(ha == hb, "overview: head", ha, hb)
    alike = share(r[0] in [x[0] for x in rb] for r in ra)
    check(alike >= 0.8 and len(ra) == len(rb), "overview: stretches", alike, len(ra), len(rb))
    levels = [abs(float(x) - float(y)) for r in ra for q in rb if r[:2] == q[:2] for x, y in zip(r[2:], q[2:]) if x != "-" and y != "-"]
    check(max(levels) <= 0.1001, "overview: levels", max(levels))
    a, b = (run(new, "bars", "made-up", "0:10", "0:25") for new in (False, True))
    check(a == b, "bars", a, b)
    a, b = (json.loads(run(new, "grid", "made-up", "8", "50")) for new in (False, True))
    check(len(a["beats"]) == len(b["beats"]) and near(a["beats"], b["beats"], 0.006) >= 0.98 and near(a["downbeats"], b["downbeats"], 0.006) >= 0.98, "grid", a, b)
    check([a[k] for k in ("steady", "source", "stem_lag")] == [b[k] for k in ("steady", "source", "stem_lag")], "grid: facts", a, b)
    a, b = (json.loads(run(new, "song-grid", "made-up")) for new in (False, True))
    same = share(any(abs(x[0] - y[0]) <= 0.006 and x[1] == y[1] for y in b["beats"]) for x in a["beats"])
    check(len(a["beats"]) == len(b["beats"]) and same >= 0.98, "song grid: beats", same, len(a["beats"]), len(b["beats"]))
    check(near(a["bars"], b["bars"], 0.006) >= 0.9 and abs(len(a["bars"]) - len(b["bars"])) <= 0.1 * len(a["bars"]), "song grid: bars", len(a["bars"]), len(b["bars"]))
    print(f"song grid: {len(a['beats'])} beats, {100 * same:.1f} % alike, {len(a['bars'])} and {len(b['bars'])} bar lines, steady {a['steady_share']} and {b['steady_share']}")
    # each reads the features the other kept
    old_key, new_key = (next((root / d / "guitarmood/analysis").glob("*.npz")) for d in ("old", "new"))
    x, y = np.load(old_key), np.load(new_key)
    check(sorted(x.files) == sorted(y.files), "features: names", x.files, y.files)
    for k in ("song", "guitar", "vocals", "drums"):
        loud = x[k] > -70
        check(len(x[k]) == len(y[k]) and np.abs(x[k] - y[k])[loud].max() <= 0.1, f"features: {k}", np.abs(x[k] - y[k])[loud].max())
    print("tempo", float(x["tempo"][0]), float(y["tempo"][0]), "beats", len(x["beats"]), len(y["beats"]), "same", near(x["beats"], y["beats"], 0.001))
    first = run(True, "overview", "made-up")
    shutil.copy(old_key, new_key)
    check(run(True, "overview", "made-up") == both[0], "the old features read by the new", first)

    cases = [("riff", {"cue": 8.0, "first_note": 8.2, "end": 22.0}, 1.0, 0.12, 0.05, 0.05, 0.05, "wav", []),
             ("slow", {"cue": 32.0, "end": 46.0}, 0.75, -0.0, 0.0, 0.0, 0.0, "f32", ["--hint-ms", "20"]),
             ("fast", {"cue": 60.0, "first_note": 60.5, "end": 72.0}, 1.0, 0.2, 0.15, 0.15, 0.1, "flac", []),
             ("fixed", {"cue": 8.0, "end": 20.0}, 0.9, 0.05, 0.1, 0.0, 0.0, "wav", ["--latency-ms", "-50", "--stem-lag-ms", "25"])]
    requests, singles = [], []
    for name, sec, speed, late, miss, off, extra, ext, more in cases:
        sec["record"] = "records/made-up.flac"
        path = root / f"{name}.{ext}"
        di(path, notes, sec, speed, late, miss, off, extra)
        (root / f"{name}.json").write_text(json.dumps(sec))
        a, b = (json.loads(run(new, "score", str(path), str(root / f"{name}.json"), str(speed), "--notes", *more)) for new in (False, True))
        compare_pass(name, a, b)
        if not more:
            requests.append(json.dumps({"di": str(path), "section": sec, "speed": speed, "latency_ms": None, "hint_ms": None, "detail": True}))
            singles.append(b)
    out = [json.loads(x) for x in run(True, "worker", stdin="\n".join([*requests, "not json", json.dumps({"di": "/none.wav", "section": cases[0][1], "speed": 1.0})]) + "\n").splitlines()]
    check([x.get("result") for x in out[:len(singles)]] == singles, "worker: passes")
    check([x["ok"] for x in out] == [True] * len(singles) + [False, False], "worker: answers", out[-2:])

    metronome.demo(root / "old.wav", 110.0)
    subprocess.run([str(binary), "metronome", str(root / "new.wav"), "110"], check=True, capture_output=True)
    x, y = (np.frombuffer(wave.open(str(root / f)).readframes(10**9), "<i2").astype(int) for f in ("old.wav", "new.wav"))
    check(len(x) == len(y) and np.abs(x - y).max() <= 1, "metronome", len(x), len(y))

    # basic-pitch, played by a stand-in for uv that gives fixed notes
    events = [[0.525, 0.9, 40, 0.61234], [0.3, 0.52, 52, 0.5], [0.0, 0.01, 60, 0.4], [0.3, 0.6, 47, 0.7]]
    fake = root / "bin"
    fake.mkdir()
    (fake / "uv").write_text(f"#!/bin/sh\nfor a in \"$@\"; do case \"$a\" in *.wav) test -s \"$a\" || exit 3;; esac; done\necho '{json.dumps(events)}'\n")
    (fake / "uv").chmod(0o755)
    env = {**os.environ, "SHORTS_RECORDS": str(root / "records"), "HOME": str(root), "PATH": f"{fake}:{os.environ['PATH']}"}
    p = subprocess.run([str(binary), "transcribe", "made-up"], capture_output=True, text=True, env=env)
    n = json.loads((root / "records/stems/made-up/notes.json").read_text())
    lag = studio_lag(root)
    want = sorted([round(s - lag, 4), round(e - s, 4), m, round(a, 3)] for s, e, m, a in events)
    check(p.returncode == 0 and n["notes"] == [w for w in want if w[0] + w[1] > 0] and n["version"] == 1 and n["stem_lag"] == lag, "transcribe", p.stderr, n["notes"])
    check(not list((root / "records/stems/made-up").glob(".*")), "transcribe: nothing left over")

    # Demucs, played by a stand-in for uv; pgrep, by one that says the rig is live while a file is there
    work = root / "work"
    work.mkdir()
    live = root / "live"
    live.touch()
    (fake / "pgrep").write_text(f"#!/bin/sh\ntest -e {live} && echo '7 rigd run config.json'\n")
    (fake / "uv").write_text("""#!/bin/sh
printf ' 25%%|##  | 11.7/46.8 [00:10<00:30]' >&2
echo $$ > "$COUNT.pid"
for i in 1 2 3 4 5 6 7 8 9 10 11 12; do sleep 0.5; echo $i >> "$COUNT"; done
[ -n "$BREAK" ] && { echo 'no memory left' >&2; exit 4; }
while [ "$1" != -o ]; do shift; done
d="$2/htdemucs_6s/$(basename "$3" .flac)"; mkdir -p "$d"
for s in drums bass other vocals guitar piano; do echo x > "$d/$s.wav"; done
""")
    (fake / "pgrep").chmod(0o755)
    env["COUNT"] = str(root / "count")
    p = subprocess.Popen([str(binary), "separate", "made-up", str(work)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    count = root / "count"
    frozen = False  # it looks every two seconds: wait until the program really stands still (state T), then see that it stays so
    for _ in range(50):
        time.sleep(0.1)
        pid = Path(f"{count}.pid").read_text().strip() if Path(f"{count}.pid").exists() else ""
        if pid and Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "T":
            frozen = True
            break
    a = count.read_text() if count.exists() else ""
    time.sleep(1.5)
    b = count.read_text() if count.exists() else ""
    live.unlink()
    out, err = p.communicate(timeout=30)
    check(frozen and a == b and "12" not in a, "demucs: frozen while the rig is live", frozen, a, b)
    check(p.returncode == 0 and out.strip() == str(work / "htdemucs_6s/made-up"), "demucs: its stems", p.returncode, out, err)
    check("25 %, paused: the rig is live" in err and "25 %\n" in err, "demucs: how far", err)
    p = subprocess.run([str(binary), "separate", "made-up", str(work)], capture_output=True, text=True, env={**env, "BREAK": "1"}, timeout=30)
    check(p.returncode == 1 and "Demucs failed (4): " in p.stderr and "no memory left" in p.stderr, "demucs: a failure", p.stderr)
    print(f"{checked} checks, {wrong} wrong")
    return 1 if wrong else 0


def studio_lag(root):
    return json.loads((root / "records/stems/made-up/timeline.json").read_text())["lag_s"]


if __name__ == "__main__":
    sys.exit(main())
