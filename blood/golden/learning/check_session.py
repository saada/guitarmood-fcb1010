"""One whole practice session, with practice.py and with Blood (learning.practicing), each in its own folder: a made-up song
opened, a slowed pass played and scored, the next one stopped halfway, everything saved; then opened again, sped up, one
more pass, stopped halfway again; then read back for Progress. check_session.sh starts it on an audio server of its own.

The guitar is the song's right channel, recorded off the audio graph: a player who misses a note, plays one 60 ms late and
one wrong. So the sound goes the real way round, but nobody hears it.

What must be the same, written down before the first comparison:
  exactly      the saved state's keys, speeds and gain; the log's lines and their keys; section, name, key, speed, loop,
               expected, hit, missed, extra, clean, rule; which notes were hit, missed or read wrong; the bars; no trace of the
               passes stopped halfway; Progress's numbers but scores and minutes
  roughly      the two sessions are two performances: each polls the player every 50 ms and hears the guitar in chunks, so a
               pass is cut at another moment. Latency within 100 ms, a note's lateness within 15 ms, score within 3 points,
               a recording's length within 0.15 s
Then Blood scores and saves Python's own recordings, which takes the timing out: every byte of the notes, the log and the
state must be the same, but for what the scorer itself differs in (check_listen.py: score 1 point, latency 1 ms, a note 6 ms).

`spread` asks whether Blood's slowed pass differs from Python's more than Python's do from each other. Said before it ran:
  - Six slowed passes each, one of Python's then one of Blood's in turn, on one server, with nothing else building.
  - Five numbers a pass: where the first note sits in the recording, the extra notes, the latency, the score, and each note's
    lateness. For each, the energy statistic (the mean gap between the two groups' passes, less the mean gaps inside them)
    against all 924 ways to call six of the twelve Blood's. Blood is outside if p < 0.01 for any (0.05 over five numbers).
  - A dropped or doubled block moves every later note: a note over 3 ms from its usual place after the first one, in any pass,
    is a fault of that side, whatever the statistic says.

`controls` presses them while it plays, on a player who misses nothing: the trainer on, bars 1 and 2 looped, three clean
passes, the step up, a pass there, the whole Section again with the click on, one pass, stopped halfway. Then the chain, from
the last bar until it's done. Said before it ran:
  exactly      the words of every press and pass but the scores; the saved state but the latency's hints; each logged pass's speed,
               loop, notes expected and hit, and clean; the sounds the graph gave to each recording, clicks too, within 60 ms of
               their places (5 blocks: D136 found that much lost on both sides)
  not compared a note's lateness, the extra sounds, scores past 5 points: two performances (D136)

    python check_session.py song|old|new|again|compare|spread|controls|edge   (see check_session.sh)
"""
import json
import os
import subprocess
import sys
import time
import wave
from datetime import date
from pathlib import Path

import numpy as np

DIR = Path(os.environ["SESSION_DIR"])
SR, CUE, FIRST, END, HALF = 48000, 1.0, 2.0, 7.0, 4.0
SPEEDS = [round(.5 + .05 * k, 2) for k in range(1, 11)]
AO = (["--ao=jack", "--jack-name=Practice", "--jack-port=Nowhere", "--jack-autostart=no"], {"PIPEWIRE_QUANTUM": "512/48000"})
KEYS = [52, 55, 57, 59, 62, 59, 57, 55, 52, 64]
bad = checked = 0


def ok(good, what):
    global bad, checked
    checked, bad = checked + 1, bad + (not good)
    if not good:
        print("BAD ", what)


def plucked(notes, seconds):
    out = np.zeros(int(seconds * SR))
    for t, m in notes:
        n = int(.42 * SR)
        x, f = np.arange(n) / SR, 440 * 2 ** ((m - 69) / 12)
        y = sum(np.sin(2 * np.pi * f * k * x) / k ** 1.5 for k in range(1, 7)) * np.exp(-6 * x) * np.minimum(1, x * 400) * np.minimum(1, (x[-1] - x) * 8) * .3  # it dies away: a sound cut short is heard as one more note
        i = int(t * SR)
        out[i:i + n] += y
    return out


def song():
    """The record: the song's guitar on the left, the owner's playing on the right. And the song's stem, tab-free."""
    notes = [(FIRST + .5 * k, m) for k, m in enumerate(KEYS)]
    played = [(t + (.06 if k == 6 else 0), m + (3 if k == 3 else 0)) for k, (t, m) in enumerate(notes) if k != 4]
    records = DIR / "records"
    for name, x in ((records / "clean.wav", np.stack([plucked(notes, 9)] * 2, 1)), (records / "made-up-song.wav", np.stack([plucked(notes, 9), plucked(played, 9)], 1)), (records / "stems/made-up-song/guitar.wav", plucked(notes, 9)[:, None])):
        name.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(name), "wb") as w:
            w.setparams((x.shape[1], 2, SR, 0, "NONE", ""))
            w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    stem = records / "stems/made-up-song/guitar.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(stem), str(stem.with_suffix(".flac"))], check=True)
    (records / "stems/clean").mkdir()
    (records / "stems/clean/guitar.flac").write_bytes(stem.with_suffix(".flac").read_bytes())
    stem.unlink()


def fresh(side, record="made-up-song", **state):
    """A folder with the Section, open and in the library, and its beat."""
    import practice_coach as pc
    home = DIR / side
    s = {"name": "The riff", "record": str(DIR / f"records/{record}.wav"), "cue": CUE, "end": END, "first_note": FIRST}
    (home / "sections").mkdir(parents=True)
    (home / "section.json").write_text(json.dumps(s, indent=1) + "\n")
    (home / "sections/riff.json").write_text(json.dumps({**s, "id": "riff"}, indent=1) + "\n")
    beats = [round(.5 * k, 3) for k in range(18)]
    grid = pc._grid_file(s, home / "grids")
    grid.parent.mkdir()
    grid.write_text(json.dumps({"beats": beats, "downbeats": beats[::4], "first_note": FIRST, "steady": True}))
    if state:
        import practice
        key = practice.section_key(s)
        (home / "practice-state.json").write_text(json.dumps({k: {key: v} for k, v in state.items()}, indent=1))
    return home


def lines(home):
    log = home / "practice-log.jsonl"
    return [json.loads(x) for x in log.read_text().splitlines()] if log.is_file() else []


def old(name="old", sessions=2):
    import practice
    import practice_coach as pc
    home = fresh(name)
    worker = pc.ScoreWorker(cmd=[os.environ["COACH_PYTHON"], str(Path(practice.__file__).with_name("coach_worker.py"))])
    for session, speeds in enumerate(([], SPEEDS)[:sessions]):
        p = practice.Practice(section=home / "section.json", notify=lambda w: print("old:", w), ao=AO, scorer=worker.score, angles=[], cues=lambda *n: None)
        print("old:", p.press("practice"))
        until = time.monotonic() + 45

        def reach(scored, past):
            while time.monotonic() < until:
                at = p.player.position() if p.player is not None and p.passes is not None else None
                if len(lines(home)) >= scored and at is not None and at >= past:
                    return
                time.sleep(.05)
            print("old: gave up waiting")
        if speeds:
            reach(session, CUE)
            for _ in speeds:
                p.press("faster")
        reach(session + 1, HALF)
        p.press("practice")
        time.sleep(1)
        p.close()
    worker.close()


def case(home, name, **more):
    path = home / f"{name}.case"
    path.write_text(json.dumps({"section": str(home / "section.json"), "guitar": os.environ["SHORTS_CAPTURE"].split(), "scorer": [os.environ["LISTEN"]], "args": AO[0],
                                "env": [f"{k}={v}" for k, v in AO[1].items()], "socket": str(DIR / "new.sock"), **more}))
    return str(path)


def new(name="new", sessions=2):
    home = fresh(name)
    subprocess.run([os.environ["BENCH"], "practice", case(home, "one", steps=[{"scored": 1, "past": HALF}])], check=False)
    if sessions == 2:
        subprocess.run([os.environ["BENCH"], "practice", case(home, "two", steps=[{"scored": 0, "past": CUE, "speeds": SPEEDS}, {"scored": 1, "past": HALF}])], check=False)


def again():
    """Blood on Python's own recordings."""
    import shutil
    home = fresh("again")
    shutil.copytree(DIR / "old/passes", home / "passes", ignore=shutil.ignore_patterns("*.json"))
    state = json.loads((DIR / "old/practice-state.json").read_text())
    (home / "practice-state.json").write_text(json.dumps({"gains": state["gains"]}, indent=1))
    played = [{"wav": str(home / "passes/the-riff" / f"{x['pass']}.wav"), "speed": x["speed"], "at": x["t"]} for x in lines(DIR / "old")]
    subprocess.run([os.environ["BENCH"], "replay", case(home, "again", passes=played)], check=False)


def near(a, b, most):
    return a is None and b is None or a is not None and b is not None and abs(a - b) <= most


def placed(home, p):
    """Where each played note sits in a recording against the first, in ms off its place: a jump is sound the graph dropped."""
    with wave.open(str(home / "passes/the-riff" / f"{p['pass']}.wav")) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float)
    loud = np.sqrt(np.convolve(x ** 2, np.ones(240) / 240, "same"))
    at = [i for i in range(480, len(loud)) if loud[i] > 1500 and loud[i - 480] < 700]
    starts = [i for k, i in enumerate(at) if k == 0 or i - at[k - 1] > 4800]
    return [round((i - starts[0]) / SR * 1000) for i in starts]


def sides(a, b, lag, late, points, what):
    """Two homes' logs and notes."""
    x, y = lines(a), lines(b)
    ok(len(x) == len(y) == 2, f"{what}: {len(x)} and {len(y)} passes logged, NOT 2")
    for k, (p, q) in enumerate(zip(x, y)):
        w = f"{what}, pass {k + 1}"
        ok(list(p) == list(q), f"{w}: the line's keys {list(p)} NOT {list(q)}")
        for key in ("section", "name", "key", "speed", "loop", "expected", "hit", "missed", "extra", "clean", "rule", "pitch_ok"):
            ok(p[key] == q[key], f"{w}: {key} {p[key]} NOT {q[key]}")
        ok(near(p["score"], q["score"], points) and near(p["latency_ms"], q["latency_ms"], lag) and near(p["seconds"], q["seconds"], .15), f"{w}: score, latency or length")
        ok([(i["bar"], i["notes"], i["hits"], i["start"], i["end"]) for i in p["bars"]] == [(i["bar"], i["notes"], i["hits"], i["start"], i["end"]) for i in q["bars"]], f"{w}: bars")
        m, n = (json.loads((home / "passes/the-riff" / f"{e['pass']}.notes.json").read_text()) for home, e in ((a, p), (b, q)))
        ok(list(m) == list(n), f"{w}: the notes' keys")
        for key in ("t", "bar", "beat", "midi", "ok", "played"):
            ok(m[key] == n[key], f"{w}: the notes' {key} {m[key]} NOT {n[key]}")
        ok(len(m["ms"]) == len(n["ms"]) and all(near(i, j, late) for i, j in zip(m["ms"], n["ms"])), f"{w}: lateness {m['ms']} NOT {n['ms']}")
        print(f"{w}: speed {p['speed']} {q['speed']}, score {p['score']} {q['score']}, latency {p['latency_ms']} {q['latency_ms']} ms, {p['hit']} of {p['expected']} hit, {p['seconds']} {q['seconds']} s")
        print("    lateness", m["ms"], n["ms"])
        print("    attacks in the recordings, ms:", placed(a, p), placed(b, q))
    return x, y


PRESSED = [{"scored": 0, "past": CUE, "presses": ["trainer on", "loop 0-1"]}, {"scored": 4, "past": CUE, "presses": ["loop", "click on"]}, {"scored": 5, "past": HALF}]
CHAINED = [{"scored": 3, "past": HALF}]


def pressed_old(name, steps, **state):
    """-> the words said."""
    import practice
    import practice_coach as pc
    home, said = fresh(name, "clean", **state), []
    worker = pc.ScoreWorker(cmd=[os.environ["COACH_PYTHON"], str(Path(practice.__file__).with_name("coach_worker.py"))])
    p = practice.Practice(section=home / "section.json", notify=said.append, ao=AO, scorer=worker.score, angles=[], cues=lambda *n: None)
    p.press("practice")
    until = time.monotonic() + 100
    for step in steps:
        while time.monotonic() < until:
            at = p.player.position() if p.player is not None and p.passes is not None else None
            if len(lines(home)) >= step["scored"] and p._scoring.acquire(blocking=False):
                p._scoring.release()
                if at is not None and at >= step["past"]:
                    break
            time.sleep(.05)
        else:
            print(f"{name}: gave up waiting")
        for w in step.get("presses", []):
            said.append(p.press(*(w.split(" ") + [""])[:2]))
    p.press("practice")
    time.sleep(1)
    p.close()
    worker.close()
    return said


def pressed_new(name, steps, **state):
    home = fresh(name, "clean", **state)
    run = subprocess.run([os.environ["BENCH"], "practice", case(home, "it", steps=steps)], check=False, stderr=subprocess.PIPE, text=True, timeout=100)
    return run.stderr.splitlines()


def controls():
    import re
    plain = lambda words: [re.sub(r"^Pass · [0-9.]+", "Pass", re.sub(r" · New best at.*", "", w)) for w in words]
    for what, steps, state in (("controls", PRESSED, {"speeds": .9}), ("chain", CHAINED, {"speeds": 1.0, "chain": {"from": 2, "bars": 3}, "loops": [2, 2]})):
        a, b = pressed_old(f"{what}-old", steps, **state), pressed_new(f"{what}-new", steps, **state)
        ok(plain(a) == plain(b), f"{what}: the words {a} NOT {b}")
        print(f"{what}: {b}")
        x, y = lines(DIR / f"{what}-old"), lines(DIR / f"{what}-new")
        ok(len(x) == len(y) == steps[-1]["scored"], f"{what}: {len(x)} and {len(y)} passes")
        for k, (p, q) in enumerate(zip(x, y)):
            for key in ("speed", "loop", "expected", "hit", "missed", "clean", "rule"):
                ok(p[key] == q[key], f"{what}, pass {k + 1}: {key} {p[key]} NOT {q[key]}")
            ok(near(p["score"], q["score"], 5) and near(p["seconds"], q["seconds"], .15), f"{what}, pass {k + 1}: score {p['score']} {q['score']}, seconds {p['seconds']} {q['seconds']}")
            m, n = placed(DIR / f"{what}-old", p), placed(DIR / f"{what}-new", q)
            ok(len(m) == len(n) and all(near(i, j, 60) for i, j in zip(m, n)), f"{what}, pass {k + 1}: sounds at {m} NOT {n}")
            print(f"{what}, pass {k + 1}: speed {p['speed']} {q['speed']}, loop {p['loop']} {q['loop']}, {p['hit']} {q['hit']} of {p['expected']}, clean {p['clean']} {q['clean']}, score {p['score']} {q['score']}, {len(m)} {len(n)} sounds")
        s, t = (json.loads((DIR / f"{what}-{h}/practice-state.json").read_text()) for h in ("old", "new"))
        for h in (s, t):
            ok(len(h.pop("latency_hints", [])) <= 7 and (h.pop("latency_ms", 0) is not None), f"{what}: the hints")
        ok(s == t, f"{what}: the state {s} NOT {t}")
        print(f"{what}: the state {t}")
    print(f"{checked} checks, {bad} wrong")
    return 1 if bad else 0


def edge():
    """`controls` found one recording of the chain's first pass whose run-in starts 95 ms into its first note, Python's, and none
    of Blood's. The test's own link to the "guitar" is made after each player starts, so that should happen on both sides.
    Said before it ran: five each in turn; the gap at the start of each recording. If Blood has none over 20 ms and Python
    three or more, or the other way round, the cause is in the player and not in the test."""
    late = {"old": [], "new": []}
    for k in range(5):
        for side, play in (("old", pressed_old), ("new", pressed_new)):
            play(f"edge-{side}-{k}", [{"scored": 1, "past": 0}], speeds=1.0, chain={"from": 2, "bars": 3}, loops=[2, 2])
            p = lines(DIR / f"edge-{side}-{k}")[0]
            with wave.open(str(DIR / f"edge-{side}-{k}/passes/the-riff/{p['pass']}.wav")) as w:
                x = np.abs(np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float))
            late[side].append(round(int(np.argmax(x > 200)) / SR * 1000))
    print("silence at the start, ms:", late)
    return 0


def first_note(home, p):
    """Milliseconds from the recording's start to its first loud note, to the sample."""
    with wave.open(str(home / "passes/the-riff" / f"{p['pass']}.wav")) as w:
        x = np.abs(np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float))
    return float(np.argmax(x > 1500)) / SR * 1000


def gaps(v):
    """How far apart every two passes are in one number; for lists, the mean over the notes both hit."""
    def gap(a, b):
        if not isinstance(a, list):
            return abs(a - b)
        both = [abs(x - y) for x, y in zip(a, b, strict=True) if x is not None and y is not None]
        return sum(both) / len(both) + 100 * sum((x is None) != (y is None) for x, y in zip(a, b))
    return np.array([[gap(a, b) for b in v] for a in v])


def apart(d, mine):
    other = [k for k in range(len(d)) if k not in mine]
    return 2 * d[np.ix_(mine, other)].mean() - d[np.ix_(mine, mine)].mean() - d[np.ix_(other, other)].mean()


def spread(n=6):
    from itertools import combinations
    rows = []
    for k in range(n):
        for side, play in (("old", old), ("new", new)):
            name = f"{side}{k}"
            play(name, 1)
            home = DIR / name
            got = lines(home)
            if len(got) != 1:
                print(f"{name}: {len(got)} passes logged, NOT 1")
                return 1
            p = got[0]
            ms = json.loads((home / "passes/the-riff" / f"{p['pass']}.notes.json").read_text())["ms"]
            rows.append({"run": name, "first_note": round(first_note(home, p), 2), "extra": p["extra"], "latency_ms": p["latency_ms"], "score": p["score"], "ms": ms, "hit": p["hit"],
                         "clean": p["clean"], "seconds": p["seconds"], "attacks": placed(home, p), "load": os.getloadavg()[0]})
    for r in sorted(rows, key=lambda r: r["run"][:3], reverse=True):
        print(json.dumps(r))
    outside = False
    blood = [k for k, r in enumerate(rows) if r["run"].startswith("new")]
    for key in ("first_note", "extra", "latency_ms", "score", "ms"):
        d = gaps([r[key] for r in rows])
        here = apart(d, blood)
        every = [apart(d, list(c)) for c in combinations(range(len(rows)), n)]
        p = sum(x >= here - 1e-9 for x in every) / len(every)
        old_ = [k for k in range(len(rows)) if k not in blood]
        outside |= p < .01
        print(f"{key}: Python to Python at most {d[np.ix_(old_, old_)].max():.2f}, Blood to Python at most {d[np.ix_(blood, old_)].max():.2f}, p = {p:.3f}")
    usual = np.median([r["attacks"] for r in rows], 0) if len({len(r["attacks"]) for r in rows}) == 1 else None
    jumps = [r["run"] for r in rows if usual is None or np.abs(np.array(r["attacks"]) - usual).max() > 3]
    print("Blood is", "OUTSIDE" if outside else "inside", "Python's own spread; dropped or doubled sound in:", jumps or "none")
    return 1 if outside or jumps else 0


def crossed():
    """coach.py on Blood's recordings: its notes against those Blood saved. The same means that whatever differs between the
    two sessions is in the recordings, not in the scorer or what's saved."""
    import practice
    import practice_coach as pc
    worker = pc.ScoreWorker(cmd=[os.environ["COACH_PYTHON"], str(Path(practice.__file__).with_name("coach_worker.py"))])
    s, hint = json.loads((DIR / "new/section.json").read_text()), None
    for k, p in enumerate(lines(DIR / "new")):
        wav = DIR / "new/passes/the-riff" / f"{p['pass']}.wav"
        r = worker.score(wav, s, p["speed"], hint_ms=hint)
        hint = r["latency_ms"]
        kept = json.loads(wav.with_suffix(".notes.json").read_text())
        ok([[n[x] for n in r["notes"]] for x in ("t", "midi", "ms", "ok", "played_midi")] == [kept[x] for x in ("t", "midi", "ms", "ok", "played")]
           and all(r[x] == p[x] for x in ("score", "extra", "hit", "latency_ms", "timing", "bars")), f"Blood's recording {k + 1}, scored by coach.py")
    worker.close()


def compare():
    import progress
    a, b, c = DIR / "old", DIR / "new", DIR / "again"
    x, y = sides(a, b, 100, 15, 3, "played by each")
    s, t = (json.loads((h / "practice-state.json").read_text()) for h in (a, b))
    ok(list(s) == list(t) and s["speeds"] == t["speeds"] and s["gains"] == t["gains"], f"the state {s} NOT {t}")
    for h in (a, b):
        made = sorted(f.suffix if f.suffix != ".json" else ".notes.json" for f in (h / "passes/the-riff").iterdir())
        ok(made == [".notes.json", ".notes.json", ".wav", ".wav"], f"{h.name}: a pass stopped halfway left something: {made}")
    ok([p.get("best") for p in x] == [q.get("best") for q in y] or all(near(p["score"], q["score"], 3) for p, q in zip(x, y)), "the bests")
    for h in (a, b):
        out = subprocess.run([os.environ["BENCH"], "progress", str(h / "practice-log.jsonl"), date.today().isoformat()], capture_output=True, text=True)
        got, want = json.loads(out.stdout), progress.summary(progress.passes(h / "practice-log.jsonl"))
        for key in got:
            if key != "sections":
                ok(got[key] == want[key], f"{h.name}: Progress's {key} {got[key]} NOT {want[key]}")
        for g, w in zip(got["sections"], want["sections"], strict=True):
            for key in g:
                ok(json.dumps(g[key]) == json.dumps(w[key]), f"{h.name}: Progress's {key} {g[key]} NOT {w[key]}")
        print(f"{h.name}: Progress shows {got['totals']['passes']} passes, best {got['sections'][0]['best_score']}")
    sides(a, c, 1, 6, 1, "Python's recordings, scored by each")
    same = sum((a / f).read_bytes() == (c / f).read_bytes() for f in [f"passes/the-riff/{p['pass']}.notes.json" for p in x] + ["practice-log.jsonl"])
    u = json.loads((c / "practice-state.json").read_text())
    s.pop("speeds")
    ok(list(s) == list(u) and s["gains"] == u["gains"], f"the state after them {s} NOT {u}")
    print(f"{same} of 3 files byte for byte the same; the state's hints {s.get('latency_hints')} {u.get('latency_hints')}")
    crossed()
    print(f"{checked} checks, {bad} wrong")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(globals()[sys.argv[1]]())
