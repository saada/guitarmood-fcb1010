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

(Those places count from the first note that's due, and the player links itself to the ear: `late` and `edges` found that the
test's own late link and the 50 ms poll put a sound at a recording's start on either side.)

    python check_session.py song|old|new|again|compare|spread|controls|edge|late|edges|speeds|drill|mixing|beat|switching|seam|alone   (see check_session.sh)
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


def fresh(side, record="made-up-song", more=None, plain=None, beat=True, **state):
    """A folder with the Section, open and in the library, and its beat."""
    import practice_coach as pc
    home = DIR / side
    s = {"name": "The riff", "record": str(DIR / f"records/{record}.wav"), "cue": CUE, "end": END, "first_note": FIRST, **(more or {})}
    (home / "sections").mkdir(parents=True)
    (home / "section.json").write_text(json.dumps(s, indent=1) + "\n")
    (home / "sections/riff.json").write_text(json.dumps({**s, "id": "riff"}, indent=1) + "\n")
    beats = [round(.5 * k, 3) for k in range(18)]
    grid = pc._grid_file(s, home / "grids")
    grid.parent.mkdir()
    if beat:
        grid.write_text(json.dumps({"beats": beats, "downbeats": beats[::4], "first_note": FIRST, "steady": True}))
    if state or plain:
        import practice
        key = practice.section_key(s)
        (home / "practice-state.json").write_text(json.dumps({**(plain or {}), **{k: {key: v} for k, v in state.items()}}, indent=1))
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


def placed(home, p, due=None):
    """Where each played note sits in a recording against the first, in ms off its place: a jump is sound the graph dropped."""
    with wave.open(str(home / "passes/the-riff" / f"{p['pass']}.wav")) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float)
    loud = np.sqrt(np.convolve(x ** 2, np.ones(240) / 240, "same"))
    at = [i for i in range(480, len(loud)) if loud[i] > 1500 and loud[i - 480] < 700]
    starts = [i for k, i in enumerate(at) if k == 0 or i - at[k - 1] > 4800]
    if due is not None:  # what the cut caught before the first note isn't counted: it comes and goes on both sides (D139)
        starts = [i for i in starts if i > (due / p["speed"] - .3) * SR]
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


def runner(cmd, **kw):
    """Python's beat finder, with coach.py's libraries in place of `uv run`."""
    cmd = [str(c) for c in cmd]
    i = cmd.index("uv")
    return subprocess.run(cmd[:i] + [os.environ["COACH_PYTHON"]] + cmd[i + 3:], **kw)


def pressed_old(name, steps, record="clean", ao=None, more=None, plain=None, beat=True, **state):
    """-> the words said. A step's "again" says its presses start the player again."""
    import practice
    import practice_coach as pc
    home, said = DIR / name, []
    if not home.exists():
        fresh(name, record, more, plain, beat, **state)
    worker = pc.ScoreWorker(cmd=[os.environ["COACH_PYTHON"], str(Path(practice.__file__).with_name("coach_worker.py"))])
    p = practice.Practice(section=home / "section.json", notify=said.append, ao=ao or AO, scorer=worker.score, angles=[], cues=lambda *n: None, grid_runner=runner)
    had = len(lines(home))
    p.press("practice")
    until = time.monotonic() + 100
    for step in steps:
        while time.monotonic() < until:
            at = p.player.position() if p.player is not None and p.passes is not None else None
            if step.get("beat") and not list((home / "grids").glob("*.json")):
                at = None
            if len(lines(home)) - had >= step["scored"] and p._scoring.acquire(blocking=False):
                p._scoring.release()
                if at is not None and at >= step["past"]:
                    break
            time.sleep(.05)
        else:
            print(f"{name}: gave up waiting")
        was = p.player
        for w in step.get("presses", []):
            said.append(p.press(*(w.split(" ") + [""])[:2]))
        while step.get("again") and (p.player is was or p.player is None or p.passes is None) and time.monotonic() < until:
            time.sleep(.01)
    p.press("practice")
    time.sleep(1)
    p.close()
    worker.close()
    return said


def pressed_new(name, steps, record="clean", ao=None, more=None, plain=None, beat=True, **state):
    home = DIR / name
    if not home.exists():
        fresh(name, record, more, plain, beat, **state)
    steps = [{k: v for k, v in x.items() if k != "again"} for x in steps]
    extra = {"stems": str(DIR / "records/stems"), "beats": [os.environ["LISTEN"]], **({"args": ao[0]} if ao else {})}
    run = subprocess.run([os.environ["BENCH"], "practice", case(home, "it", steps=steps, **extra)], check=False, stderr=subprocess.PIPE, text=True, timeout=110)
    return run.stderr.splitlines()


def controls():
    import re
    plain = lambda words: [re.sub(r"^Pass · [0-9.]+", "Pass", re.sub(r" · New best at.*", "", w)) for w in words]
    for what, steps, state in (("controls", PRESSED, {"speeds": .9}), ("chain", CHAINED, {"speeds": 1.0, "chain": {"from": 2, "bars": 3}, "loops": [2, 2]})):
        always_heard()
        a, b = pressed_old(f"{what}-old", steps, ao=OPEN, **state), pressed_new(f"{what}-new", steps, ao=OPEN, **state)
        ok(plain(a) == plain(b), f"{what}: the words {a} NOT {b}")
        print(f"{what}: {b}")
        x, y = lines(DIR / f"{what}-old"), lines(DIR / f"{what}-new")
        ok(len(x) == len(y) == steps[-1]["scored"], f"{what}: {len(x)} and {len(y)} passes")
        for k, (p, q) in enumerate(zip(x, y)):
            for key in ("speed", "loop", "expected", "hit", "missed", "clean", "rule"):
                ok(p[key] == q[key], f"{what}, pass {k + 1}: {key} {p[key]} NOT {q[key]}")
            ok(near(p["score"], q["score"], 5) and near(p["seconds"], q["seconds"], .15), f"{what}, pass {k + 1}: score {p['score']} {q['score']}, seconds {p['seconds']} {q['seconds']}")
            due = 1.0 if (p["loop"] or [0])[0] == 0 else 2.0  # the run-in: a second from the cue, else a bar
            m, n = placed(DIR / f"{what}-old", p, due), placed(DIR / f"{what}-new", q, due)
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


# ---- the ear that's always there: players link to it by themselves
OPEN = ([a.replace("Nowhere", "(Nowhere:playback_FL|Always:input_1)") for a in AO[0]], AO[1])


def always_heard():
    """Practice's guitar is what the open ear hears from now on. -> a function that gives what it heard since."""
    raw = DIR / "always.raw"
    os.environ["SHORTS_CAPTURE"] = f"tail -c 0 -f {raw}"
    start = raw.stat().st_size

    def since():
        time.sleep(.3)
        with raw.open("rb") as f:
            f.seek(start)
            b = f.read()
        return np.frombuffer(b[:len(b) // 4 * 4], "<f4").astype(float)
    return since


def sound_of(home, p):
    with wave.open(str(home / "passes/the-riff" / f"{p['pass']}.wav")) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float)


def late():
    """Is the silence at the start of a recording the test's own late link? Said before it ran, 14 first passes of the chain:
      A  the test links the player 0, 100 or 200 ms after its port shows, twice each on each side; the link's real delay is logged.
      B  the ear is there first and the player links to it as it starts, twice on each side: no late link is possible.
    It's the link if every start in B has at most 22 ms of silence (two blocks) and in A the silence grows with the logged delay
    on both sides: Spearman's rank correlation at least 0.8 over each side's six. It's ruled out if B has 30 ms or more anywhere."""
    capture = os.environ["SHORTS_CAPTURE"]
    steps, state = [{"scored": 1, "past": 0}], dict(speeds=1.0, chain={"from": 2, "bars": 3}, loops=[2, 2])
    got = {}
    for k in range(8):
        for side, play in (("old", pressed_old), ("new", pressed_new)):
            open_ear = k >= 6
            if open_ear:
                always_heard()
            else:
                os.environ["SHORTS_CAPTURE"], os.environ["LINK_LATE"] = capture, str((0, .1, .2)[k % 3])
            name = f"late-{side}-{k}"
            play(name, steps, ao=OPEN if open_ear else None, **state)
            quiet = round(int(np.argmax(np.abs(sound_of(DIR / name, lines(DIR / name)[0])) > 200)) / SR * 1000)
            lag = None if open_ear else round(1000 * -np.subtract(*map(float, (DIR / "links").read_text().splitlines()[-1].split())))
            got.setdefault((side, "B" if open_ear else "A"), []).append((lag, quiet))
    rank = lambda x: np.argsort(np.argsort(x)).astype(float)
    for (side, kind), v in sorted(got.items()):
        r = "" if kind == "B" else f", rank correlation {np.corrcoef(rank([a for a, _ in v]), rank([b for _, b in v]))[0, 1]:.2f}"
        print(f"late: {side} {kind}: link delay and silence, ms: {v}{r}")
    return 0


def edges():
    """`controls` found a sound at the very start of one side's recording and not the other's, twice. A recording is cut where a 50 ms
    poll puts the loop's start (D136), so it can catch the end of the note before. Said before it ran: eight passes of the same loop on
    each side with the open ear. How early each recording starts (its first expected note's place, off its true one), and whether
    there's sound in its first 60 ms. It's the poll if both sides' starts overlap (p at least 0.01 over 5,000 shuffles, as D136) and,
    over both sides together, one start time splits the recordings with a sound from those without, at most 1 of 16 on the wrong side."""
    rng, rows = np.random.default_rng(7), {}
    for side, play in (("old", pressed_old), ("new", pressed_new)):
        always_heard()
        play(f"edges-{side}", [{"scored": 8, "past": 0}], ao=OPEN, speeds=.95, loops=[0, 1])
        for p in lines(DIR / f"edges-{side}")[:8]:
            x = np.abs(sound_of(DIR / f"edges-{side}", p))
            due = int((FIRST - CUE) / .95 * SR)
            first = due - 9600 + int(np.argmax(x[due - 9600:due + 9600] > 700))
            rows.setdefault(side, []).append((round((first - due) / SR * 1000, 1), bool((x[:2880] > 700).any())))
        print(f"edges: {side}: start and edge sound: {rows[side]}")
    a, b = ([v for v, _ in rows[k]] for k in ("old", "new"))
    both, gap = np.array(a + b), abs(np.mean(a) - np.mean(b))
    p = np.mean([abs(np.mean((q := rng.permutation(both))[:len(a)]) - np.mean(q[len(a):])) >= gap - 1e-9 for _ in range(5000)])
    rest = sorted(rows["old"] + rows["new"])
    wrong = min(min(sum(e for _, e in rest[:i]) + sum(not e for _, e in rest[i:]), sum(not e for _, e in rest[:i]) + sum(e for _, e in rest[i:])) for i in range(len(rest) + 1))
    print(f"edges: p = {p:.3f}, {wrong} of {len(rest)} on the wrong side, {sum(e for _, e in rest)} with a sound")
    return 0


def same(what, a, b, home_a, home_b, plain):
    """The words, the state and the log of two sessions."""
    ok(plain(a) == plain(b), f"{what}: the words {plain(a)} NOT {plain(b)}")
    print(f"{what}: {b}")
    x, y = lines(home_a), lines(home_b)
    ok(len(x) == len(y), f"{what}: {len(x)} and {len(y)} passes")
    for k, (p, q) in enumerate(zip(x, y)):
        for key in ("speed", "loop", "expected", "hit", "missed", "clean", "rule"):
            ok(p[key] == q[key], f"{what}, pass {k + 1}: {key} {p[key]} NOT {q[key]}")
        ok(near(p["score"], q["score"], 5) and near(p["seconds"], q["seconds"], .15), f"{what}, pass {k + 1}: score {p['score']} {q['score']}, seconds {p['seconds']} {q['seconds']}")
        print(f"{what}, pass {k + 1}: speed {p['speed']} {q['speed']}, loop {p['loop']} {q['loop']}, {p['hit']} {q['hit']} of {p['expected']}, score {p['score']} {q['score']}")
    s, t = (json.loads((h / "practice-state.json").read_text()) for h in (home_a, home_b))
    for h in (s, t):
        h.pop("latency_hints", None), h.pop("latency_ms", None)
    ok(s == t, f"{what}: the state {s} NOT {t}")


def words(all_):
    import re
    return [re.sub(r"^Pass · [0-9.]+", "Pass", re.sub(r" · New best.*", "", w)) for w in all_]


def onsets(x):
    r = np.sqrt(np.convolve(x ** 2, np.ones(240) / 240, "same"))[::48]
    up = [i for i in range(10, len(r)) if r[i] > .05 and r[i - 10] < .02]
    return [i for k, i in enumerate(up) if k == 0 or i - up[k - 1] > 100]


CHANGES = ["slower"] * 11 + ["faster"] * 15 + ["slower"] * 6  # 100 % down to 50, once more, up to 120, once more, back to 90
MANY = [{"scored": 0, "past": round(1.1 + .16 * k, 2), "presses": [w]} for k, w in enumerate(CHANGES)] + [
    {"scored": 1, "past": 3.0, "presses": ["faster", "faster", "slower", "faster", "slower", "slower", "faster", "slower", "slower", "slower"]}, {"scored": 2, "past": HALF}]


def speeds():
    """32 speed changes by hand during one pass, both ends of the range pressed once too often, then a whole pass; ten at once in the
    next, then a whole pass. Said before it ran: the words, the state and the log as in `controls`, with nothing scored for a pass
    whose speed changed; the first pass's length within 300 ms; as many notes heard in the session, give or take one at its end; and
    no silence inside it longer than the longest between two of Python's notes, plus 100 ms."""
    heard = {}
    for side, play in (("old", pressed_old), ("new", pressed_new)):
        since = always_heard()
        said = play(f"speeds-{side}", MANY, ao=OPEN, speeds=1.0)
        x = since()
        heard[side] = (said, onsets(x))
    (a, m), (b, n) = heard["old"], heard["new"]
    same("speeds", a, b, DIR / "speeds-old", DIR / "speeds-new", words)
    ok(abs(len(m) - len(n)) <= 1, f"speeds: {len(m)} and {len(n)} notes heard")
    ok(near(m[10] - m[0], n[10] - n[0], 300), f"speeds: the changed pass took {m[10] - m[0]} and {n[10] - n[0]} ms")
    ok(max(np.diff(n)) <= max(np.diff(m)) + 100, f"speeds: the longest gap {max(np.diff(m))} and {max(np.diff(n))} ms")
    print(f"speeds: {len(CHANGES)} changes in one pass; {len(m)} {len(n)} notes, {m[10] - m[0]} {n[10] - n[0]} ms, longest gap {max(np.diff(m))} {max(np.diff(n))} ms")
    print(f"{checked} checks, {bad} wrong")
    return 1 if bad else 0


def drill():
    """The drill, live: five passes with a note missed in bar 1 and one wrong in bar 2 are on disk, the whole Section plays, and "drill"
    is pressed. Said before it ran: the words, the state and the log as in `controls`, after one pass of the drill's loop."""
    always_heard()
    pressed_old("drill-made", [{"scored": 1, "past": 0}], record="made-up-song", ao=OPEN, speeds=1.0)
    made = DIR / "drill-made"
    one = lines(made)[0]
    said = {}
    for side, play in (("old", pressed_old), ("new", pressed_new)):
        home = fresh(f"drill-{side}", speeds=1.0, record="made-up-song")
        (home / "passes/the-riff").mkdir(parents=True)
        for k in range(5):
            stamp = f"20261201-10000{k}"
            notes = json.loads((made / "passes/the-riff" / f"{one['pass']}.notes.json").read_text())
            (home / "passes/the-riff" / f"{stamp}.notes.json").write_text(json.dumps({**notes, "pass": stamp}))
            with (home / "practice-log.jsonl").open("a") as f:
                f.write(json.dumps({**one, "pass": stamp, "t": f"2026-12-01T10:00:0{k}"}) + "\n")
        said[side] = play(f"drill-{side}", [{"scored": 0, "past": 1.5, "presses": ["drill"], "again": True}, {"scored": 1 if side == "old" else 1, "past": 0}], ao=OPEN)
    same("drill", said["old"], said["new"], DIR / "drill-old", DIR / "drill-new", words)
    ok(any("Drill: bar" in w for w in said["new"]), "drill: it never looped")
    print(f"{checked} checks, {bad} wrong")
    return 1 if bad else 0


TONES = {"backing": 3000, "guitar": 5000, "drums": 6000, "vocals": 7000}
MIXED = [{"scored": 2, "past": 3.0, "presses": ["hearfirst off"], "again": True}, {"scored": 2, "past": 2.0, "presses": ["mix drums=50"], "again": True}, {"scored": 2, "past": 2.0, "presses": ["mix drums=20"]},
         {"scored": 2, "past": 3.0, "presses": ["mix bass=60"], "again": True}, {"scored": 2, "past": 2.0, "presses": ["guide 60"]}, {"scored": 2, "past": 3.0, "presses": ["mix vocals=0"]}, {"scored": 2, "past": 4.0, "presses": ["mix reset"], "again": True},
         {"scored": 2, "past": 2.0, "presses": ["mix flute=3", "mix drums=x"]}, {"scored": 2, "past": 2.5, "presses": ["hear song"], "again": True}, {"scored": 2, "past": 2.0}]


def levels(x):
    """What each part's tone does in what was heard: its level (dB) over every 50 ms, then the stretches of 0.4 s or more at one mix."""
    n = 2400
    t = np.arange(n) / SR
    k = np.stack([np.exp(-2j * np.pi * f * t) * np.hanning(n) * 2 for f in TONES.values()])  # Hann: the notes leaked into the tones without it
    r = 20 * np.log10(np.abs(k @ x[:len(x) // n * n].reshape(-1, n).T).T / n * 2 + 1e-4)
    out, i = [], 0
    while i < len(r):
        j = i + 1
        while j < len(r) and np.all(np.abs(r[j] - r[i]) < 1.0):
            j += 1
        if j - i >= 8:
            m = np.median(r[i:j], 0)
            if m.max() > -70 and not (out and np.all(np.abs(out[-1][0] - m) < 1.0)):
                out.append([m, i])
        i = j
    ends = [i for _, i in out[1:]] + [len(r)]
    return [[m, e - i] for (m, i), e in zip(out, ends)]  # a mix lasts until the next one


def mixing():
    """Hear it first, the guide and the stem mixer, on a Backing and stems that are each a steady tone, so each part's level can be read
    in what the graph played. Two heard passes and two played, in turn, then the presses in a heard one. Said before it ran: the words, the state and the log as in
    `controls`; the same mixes in the same order, each part within 0.5 dB (inaudible parts under -60 dB count as the same), and each
    mix as long within 350 ms, but for the last."""
    t = np.arange(9 * SR) / SR
    tone = lambda f: .03 * np.sin(2 * np.pi * f * t)
    notes = [(FIRST + .5 * k, m) for k, m in enumerate(KEYS)]
    records = DIR / "records"
    for path, x in ((records / "tones.wav", plucked(notes, 9)), (records / "tones-no-guitar.wav", plucked(notes, 9) + tone(3000)),
                    *((records / f"stems/tones/{p}.wav", tone(TONES[p]) + (plucked(notes, 9) if p == "guitar" else 0)) for p in ("guitar", "drums", "vocals"))):
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as w:
            w.setparams((2, 2, SR, 0, "NONE", ""))
            w.writeframes((np.stack([x, x], 1) * 32767).astype("<i2").tobytes())
        if "stems" in str(path):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(path), str(path.with_suffix(".flac"))], check=True)
            path.unlink()
    heard = {}
    for side, play in (("old", pressed_old), ("new", pressed_new)):
        since = always_heard()
        said = play(f"mixing-{side}", MIXED, record="tones", ao=OPEN, more={"backing_record": str(records / "tones-no-guitar.wav")}, plain={"hear": "backing", "guide": 25, "hear_first": True}, speeds=1.0)
        heard[side] = (said, levels(since()))
    (a, m), (b, n) = heard["old"], heard["new"]
    same("mixing", a, b, DIR / "mixing-old", DIR / "mixing-new", words)
    ok(len(m) == len(n), f"mixing: {len(m)} and {len(n)} mixes heard")
    for k in range(max(len(m), len(n))):
        row = [f"{np.round(v[k][0], 1).tolist()} {v[k][1] * 50} ms" if k < len(v) else "nothing" for v in (m, n)]
        good = k < min(len(m), len(n)) and all(abs(p - q) <= .5 or max(p, q) < -60 for p, q in zip(m[k][0], n[k][0]))
        ok(good, f"mixing, mix {k + 1}: {row}")
        ok(k >= min(len(m), len(n)) - 1 or abs(m[k][1] - n[k][1]) * 50 <= 350, f"mixing, mix {k + 1}: how long, {row}")
        print(f"mixing, mix {k + 1} ({', '.join(TONES)}; dB): {row[0]} | {row[1]}")
    print(f"{checked} checks, {bad} wrong")
    return 1 if bad else 0


def beat():
    """Beat finding from Practice: no beat is known, the click is turned on, and the loop starts again once the beat is found. The song
    is 24 s of made-up drums at 118 BPM, each hit up to 8 ms off. Said before it ran: the words and the state as in `controls`; the kept
    beats and bar lines within 1 ms, steady and the rest the same."""
    r = np.random.default_rng(5)
    x, noise = np.zeros(24 * SR), r.standard_normal(SR)
    gap = 60 / 118
    for k in range(int(23 / gap)):
        i, n = int((.5 + k * gap + r.uniform(-.008, .008)) * SR), int(.18 * SR)
        s = np.arange(n) / SR
        hit = .8 * np.sin(2 * np.pi * 55 * s) * np.exp(-18 * s) if k % 4 == 0 else .35 * noise[:n] * np.exp(-30 * s) if k % 2 else .3 * np.sin(2 * np.pi * 70 * s) * np.exp(-20 * s)
        x[i:i + n] += hit
    records = DIR / "records"
    (records / "stems/drummed").mkdir(parents=True)
    full = x + plucked([(FIRST + gap * k, m) for k, m in enumerate(KEYS)], 24) * .5
    for path, y in ((records / "drummed.wav", full), (records / "stems/drummed/drums.wav", x), (records / "stems/drummed/guitar.wav", full - x)):
        with wave.open(str(path), "wb") as w:
            w.setparams((2, 2, SR, 0, "NONE", ""))
            w.writeframes((np.clip(np.stack([y, y], 1), -1, 1) * 32767).astype("<i2").tobytes())
    for d in (records / "stems/drummed").glob("*.wav"):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(d), str(d.with_suffix(".flac"))], check=True)
        d.unlink()
    said, grids = {}, {}
    for side, play in (("old", pressed_old), ("new", pressed_new)):
        os.environ["XDG_CACHE_HOME"] = str(DIR / f"cache-{side}")
        always_heard()
        said[side] = play(f"beat-{side}", [{"scored": 0, "past": 1.2, "presses": ["click on"], "again": True}, {"scored": 4, "past": 2.0}], record="drummed", ao=OPEN, more={"end": 6.0}, beat=False, speeds=1.0)
        files = list((DIR / f"beat-{side}/grids").glob("*.json"))
        grids[side] = json.loads(files[0].read_text()) if files else {}
    tell = lambda all_: [w for w in words(all_) if not w.startswith("Pass")]
    ok(tell(said["old"]) == tell(said["new"]), f"beat: the words {tell(said['old'])} NOT {tell(said['new'])}")
    a, b = grids["old"], grids["new"]
    ok(bool(a) and a.keys() == b.keys(), f"beat: {sorted(a)} NOT {sorted(b)}")
    for k in a:
        if isinstance(a[k], list):
            ok(len(a[k]) == len(b.get(k, [])) and all(near(p, q, .001) for p, q in zip(a[k], b[k])), f"beat: {k} {a[k]} NOT {b.get(k)}")
        else:
            ok(a[k] == b.get(k) or isinstance(a[k], float) and near(a[k], b.get(k), .001), f"beat: {k} {a[k]} NOT {b.get(k)}")
    s, t = (json.loads((DIR / f"beat-{h}/practice-state.json").read_text()) for h in ("old", "new"))
    ok(s.get("click") == t.get("click") == "on", "beat: the click")
    made = [sorted(f.name for f in (DIR / f"beat-{h}/clicks").glob("*.flac")) for h in ("old", "new")]
    ok(made[0] == made[1] != [], f"beat: the loop didn't start again with the click: {made}")
    print(f"beat: {tell(said['new'])}; {len(b.get('beats', []))} beats, bars {a.get('downbeats')} {b.get('downbeats')}, steady {a.get('steady')} {b.get('steady')}, first pass after it: {len(lines(DIR / 'beat-old'))} {len(lines(DIR / 'beat-new'))}")
    print(f"{checked} checks, {bad} wrong")
    return 1 if bad else 0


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


class Served:
    """`guitarmood practice REPO serve` as the window keeps it."""

    def __init__(self, home, ao):
        import threading
        self.home, self.said, self.at, self.got = home, [], None, []
        audio = home / "audio.json"
        audio.write_text(json.dumps({"guitar": os.environ["SHORTS_CAPTURE"].split(), "args": ao[0], "env": [f"{k}={v}" for k, v in ao[1].items()]}))
        env = {**os.environ, "SHORTS_SECTION": str(home / "section.json")}
        self.p = subprocess.Popen([os.environ["APP"], "practice", str(Path(__file__).resolve().parents[3]), "serve", "512", str(DIR / "served.sock"), str(audio)],
                                  env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for x in self.p.stdout:
            d = json.loads(x)
            if "at" in d:
                self.at = d["at"]
                continue
            self.got.append(d)
            if "say" in d:
                self.said.append(d["say"])
            if "playing" in d:
                self.at = None

    def tell(self, words):
        self.p.stdin.write(words + "\n")
        self.p.stdin.flush()

    def reach(self, scored, past, limit=60):
        until = time.monotonic() + limit
        while time.monotonic() < until:
            if len(lines(self.home)) >= scored and self.at and (self.at.get("pos") or -1) >= past:
                return
            time.sleep(.02)
        print("served: gave up waiting")

    def close(self):
        self.p.stdin.close()
        self.p.wait(8)


def two(name):
    """A folder with a second Section, which has a preset and a pitch."""
    import practice_coach as pc
    home = fresh(name, "clean", speeds=1.0)
    s = {"name": "The verse", "record": str(DIR / "records/clean.wav"), "cue": 2.5, "end": 6.0, "first_note": 3.5, "sound": {"pc": 7, "bank": 1, "switch": 2, "name": "Made Up"}, "pitch_st": -3}
    (home / "sections/verse.json").write_text(json.dumps({**s, "id": "verse"}, indent=1) + "\n")
    beats = [round(.5 * k, 3) for k in range(18)]
    pc._grid_file(s, home / "grids").write_text(json.dumps({"beats": beats, "downbeats": beats[::4], "first_note": 3.5, "steady": True}))
    return home


def switching():
    """Another Section in the middle of a pass, as the pedal's SW5 asks for it, and back again.
    Said before it ran, against practice.py doing the same: exactly the words but the scores, the saved state but the latency's hints, and
    each logged pass's Section, speed, loop, notes expected and hit, clean and best. The pass that was cut isn't logged. Blood's program
    names the preset once for each Section and never a pitch."""
    import re
    import practice
    plain = lambda ws: [re.sub(r"^Pass · [0-9.]+", "Pass", re.sub(r" · New best at.*", "", w)) for w in ws]
    always_heard()
    two("switch-old")
    steps = [{"scored": 1, "past": HALF, "presses": ["next"], "again": True}, {"scored": 2, "past": HALF, "presses": ["next"], "again": True}, {"scored": 3, "past": HALF}]
    a = pressed_old("switch-old", steps, ao=OPEN)
    home = two("switch-new")
    s = Served(home, OPEN)
    s.tell("go")
    for k in (1, 2):
        s.reach(k, HALF)
        s.at = None
        t0 = time.monotonic()
        s.tell("next")
        while len([d for d in s.got if "playing" in d]) <= k or not s.at:
            time.sleep(.005)
        print(f"switch {k}: the other Section plays after {time.monotonic() - t0:.2f} s")
    s.reach(3, HALF)
    s.tell("stop")
    time.sleep(1)
    s.close()
    b = s.said
    ok(b[0].startswith("Practice 100 %") and b[-1] == "Practice off", f"switch: the first and last words {b}")
    taught = lambda w: w.startswith("Latency learned")
    ok(plain([w for w in a if not taught(w)]) == plain([w for w in b[1:-1] if not taught(w)]), f"switch: the words {a} NOT {b[1:-1]}")
    # what a run measured decides if it learns the latency: each side by practice.py's rule on its own three passes
    for side, said, folder in (("Python", a, DIR / "switch-old"), ("Blood", b, home)):
        ms = [q["latency_ms"] for q in lines(folder)]
        kept = json.loads((folder / "practice-state.json").read_text()).get("latency_ms")
        due = f"Latency learned: {sorted(ms)[1]:+.0f} ms (every score uses it from now on)" if len(ms) == 3 and max(ms) - min(ms) <= practice.LATENCY_SPREAD_MS else None
        ok([w for w in said if taught(w)] == ([due] if due else []) and (kept is not None) == (due is not None), f"switch: {side} learned {[w for w in said if taught(w)]}, kept {kept}, from {ms}")
    x, y = lines(DIR / "switch-old"), lines(home)
    ok(len(x) == len(y) == 3, f"switch: {len(x)} and {len(y)} passes")
    for p, q in zip(x, y):
        for key in ("section", "name", "key", "speed", "loop", "expected", "hit", "missed", "clean", "rule"):
            ok(p[key] == q[key], f"switch: {key} {p[key]} NOT {q[key]}")
    m, n = (json.loads((h / "practice-state.json").read_text()) for h in (DIR / "switch-old", home))
    for h in (m, n):
        h.pop("latency_hints", None), h.pop("latency_ms", None)
    ok(m == n, f"switch: the state {m} NOT {n}")
    sounds = [d["sound"] for d in s.got if "sound" in d]
    ok(sounds == ["7 1 2 - Made Up"], f"switch: the presets {sounds}")
    ok(not any("-3" in json.dumps(d) for d in s.got if "at" not in d), "switch: a pitch is named")
    print(f"switch: {b}; sections {[q['section'] for q in y]}")
    print(f"{checked} checks, {bad} wrong")
    return 1 if bad else 0


def alone():
    """The metronome without a record, as `rigd metronome` (CLICK) plays it on a real audio server, recorded beside its clock.
    Said before it ran, ALONE_S seconds: every gap within one sample of the ideal, none lost or twice, at 97 and then, live, at 211 in triplets;
    the first strike within 0.3 s of the start; what it says of its last beat is within 1 ms of the recording's grid."""
    import metronome
    seconds = float(os.environ.get("ALONE_S", 60))
    home = DIR / "alone"
    home.mkdir(parents=True)
    for k in (0, 1):  # one sample long, so its place is exact
        x = np.zeros(8, "<i2")
        x[0] = 12000 * (1 + k)
        with wave.open(str(home / f"{k}.wav"), "wb") as w:
            w.setparams((1, 2, SR, 0, "NONE", ""))
            w.writeframes(x.tobytes())
    raw = home / "both.raw"
    env = {**os.environ, "PIPEWIRE_QUANTUM": "512/48000"}
    both = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "jack", "-channels", "2", "-i", "Both", "-f", "f32le", str(raw)], env=env)
    time.sleep(1)
    click = subprocess.Popen([os.environ["CLICK"], "metronome", "Both:input_1", "Both:input_2"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
    tell = lambda x: (click.stdin.write(x + "\n"), click.stdin.flush())
    click.stdout.readline()
    tell(f"sound\t{home}/0.wav\t{home}/1.wav")
    tell("beat\t97\t4\t1\t0\t4\t1")
    time.sleep(seconds / 2)
    tell("where"), time.sleep(.1), tell("where")
    where = click.stdout.readline().split("\t")
    late = time.monotonic() - float(where[1])
    tell("beat\t211\t7\t3\t0\t4\t1")
    time.sleep(seconds / 2)
    tell("stop"), time.sleep(.3), tell("quit")
    click.wait(5), both.terminate(), both.wait(5)
    z = np.fromfile(raw, "<f4")
    z = z[:len(z) // 2 * 2].reshape(-1, 2)[:, 0]
    at = np.flatnonzero(z > .05)
    level = z[at]
    gap = np.diff(at)
    slow, fast = 60 * SR / 97, 60 * SR / 211 / 3
    turn = int(np.argmax(gap < slow - 2))  # the gap in which the tempo changed
    a, b = gap[:turn], gap[turn + 1:]
    print(f"alone: {len(at)} strikes, {len(a)} gaps at 97 at most {np.abs(a - slow).max():.2f} samples off, {len(b)} at 211 in triplets at most {np.abs(b - fast).max():.2f} off")
    ok(len(a) > 20 and np.abs(a - slow).max() <= 1 and np.abs(b - fast).max() <= 1, "alone: a gap is more than a sample off")
    ok(abs((at[turn] - at[0]) - turn * slow) <= 1 and abs((at[-1] - at[turn + 1]) - (len(b)) * fast) <= 1, "alone: it drifts")
    ok(0 < gap[turn] < slow, f"alone: the gap at the change is {gap[turn]}")
    beats = level > .3
    ok(((level[:turn + 1] > .6) == (np.arange(turn + 1) % 4 == 0)).all(), "alone: the accents")
    ok(len(set(np.flatnonzero(beats[turn + 1:]) % 3)) == 1, "alone: a beat is every third strike")
    ok(where[0] == "beat" and 0 <= int(where[2]) < 4 and where[3].strip() == "97.0" and -.1 < late < .9, f"alone: it says {where}, {late:.3f} s ago")
    print(f"{checked} checks, {bad} wrong")
    return 1 if bad else 0


def seam():
    """The metronome beside the real mpv, as the window has them: `practice serve`'s news into `learning.bench follow`, its lines into `rigd metronome`.
    The record's own ticks and the clicks go into two channels of one recording, so their distance doesn't depend on any clock.
    Said before it ran: a loop of 40 s at 100 % for five minutes (SEAM_S); every tick has one click and none is alone; the clicks are the ticks' accents;
    each is less than 5 ms from its tick; the last minute's mean is less than 1 ms from the first's."""
    import metronome
    import practice_coach as pc
    # SEAM_RULE=python follows as metronome_bridge.py does. SEAM_BEATS: a shorter loop has more seams.
    seconds, speed = float(os.environ.get("SEAM_S", 300)), float(os.environ.get("SEAM_SPEED", 1.0))
    beat, first, end = .4137, 4, int(os.environ.get("SEAM_BEATS", 100))
    beats = [round(beat * k, 4) for k in range(end + 9)]
    y = np.zeros((int((beats[-1] + 1) * SR), 2))
    t = np.arange(len(y)) / SR
    y[:, 1] = sum(np.sin(2 * np.pi * f * t + f) for f in (82.4, 123.5, 164.8, 247.1)) * .002  # a bed, so the player has music between them
    for k, b in enumerate(beats):
        x = metronome.hit("click", k % 4 == 0, SR) * 1.5
        i = int(round(b * SR))
        y[i:i + len(x), 1] += x[:len(y) - i]
    home = DIR / "seam"
    (home / "sections").mkdir(parents=True)
    (home / "grids").mkdir()
    rec = home / "ticks.wav"
    with wave.open(str(rec), "wb") as w:
        w.setparams((2, 2, SR, 0, "NONE", ""))
        w.writeframes((y * 32767).astype("<i2").tobytes())
    s = {"name": "Ticks", "record": str(rec), "cue": beats[first - 4], "first_note": beats[first], "end": beats[end]}
    (home / "section.json").write_text(json.dumps(s))
    pc._grid_file(s, home / "grids").write_text(json.dumps({"beats": beats, "downbeats": beats[::4], "first_note": s["first_note"], "steady": True}))
    (home / "practice-state.json").write_text(json.dumps({"click": "on", "click_sound": "click", "speeds": {f"{rec}|{s['cue']:.3f}|{s['end']:.3f}": speed}}))
    (home / "audio.json").write_text(json.dumps({"guitar": ["sleep", "9999"], "args": [a.replace("Nowhere", "(Nowhere:playback_FL|Both:input_1)") for a in AO[0]], "env": [f"{k}={v}" for k, v in AO[1].items()]}))
    env = {**os.environ, "SHORTS_SECTION": str(home / "section.json")}
    sounds = subprocess.run([os.environ["APP"], "practice", ".", "click", "click"], env=env, capture_output=True, text=True, check=True).stdout.strip().split("\t")
    raw = home / "both.raw"
    both = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "jack", "-channels", "2", "-i", "Both", "-f", "f32le", str(raw)], env={**os.environ, "PIPEWIRE_QUANTUM": "512/48000"})
    time.sleep(1)
    serve = subprocess.Popen([os.environ["APP"], "practice", str(Path(__file__).resolve().parents[3]), "serve", "512", str(DIR / "seam.sock"), str(home / "audio.json")],
                             env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    follow = subprocess.Popen([os.environ["BENCH"], "follow", sounds[1], sounds[2], *os.environ.get("SEAM_RULE", "").split()], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    click = subprocess.Popen([os.environ["RIGD"], "metronome", "Both:input_2", "Nowhere:playback_FR"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, env={**os.environ, "PIPEWIRE_QUANTUM": "512/48000"})
    def pass_on(a, b, name):
        with (home / name).open("wb") as f:
            for line in a:
                f.write(b"%.6f " % time.monotonic() + line)
                b.write(line), b.flush()
        b.close()
    import threading
    for a, b, name in ((serve.stdout, follow.stdin, "news.txt"), (follow.stdout, click.stdin, "lines.txt")):
        threading.Thread(target=pass_on, args=(a, b, name), daemon=True).start()
    serve.stdin.write(b"go\n"), serve.stdin.flush()
    load = []
    until = time.monotonic() + seconds + 4
    while time.monotonic() < until:
        time.sleep(5)
        load.append(os.getloadavg()[0])
    both.terminate(), both.wait(5)
    serve.stdin.close()
    for p in (serve, follow, click):
        p.wait(8)
    z = np.fromfile(raw, "<f4")
    z = np.abs(z[:len(z) // 2 * 2].reshape(-1, 2))

    def hits(x):
        """Each hit: when it passes 30 % of its own peak, and that peak."""
        out, i = [], 0
        hot = np.flatnonzero(x > .04)
        while len(hot):
            i = hot[0]
            peak = x[i:i + 1400].max()
            out.append(((i + int(np.argmax(x[i:i + 1400] > .3 * peak))) / SR, peak))
            hot = hot[hot > i + int(.15 * SR)]
        return out
    ticks, clicks = hits(z[:, 0]), hits(z[:, 1])
    a, c = np.array([x[0] for x in ticks]), np.array([x[0] for x in clicks])
    if not len(a) or not len(c):
        print(f"seam: {len(a)} ticks and {len(c)} clicks recorded")
        return 1
    keep = (a > c[0] - .05) & (a < min(a[-1], c[-1]) - .01)
    near_ = np.abs(a[:, None] - c[None, :]).argmin(1)
    off = 1000 * (c[near_] - a)
    lost, alone = int((np.abs(off[keep]) > 100).sum()), int((np.abs(c[:, None] - a[None, :]).min(1) > .1).sum())
    pairs = keep & (np.abs(off) <= 100)
    d, at = off[pairs], a[pairs] - a[pairs][0]
    strong = lambda v: np.array(v) > (np.quantile(v, .1) + np.quantile(v, .95)) / 2  # not of the extremes: a dropout cuts a tick short
    accents = int((strong([x[1] for x in ticks])[pairs] != strong([x[1] for x in clicks])[near_[pairs]]).sum())
    drift = d[at > at[-1] - 60].mean() - d[at < 60].mean()
    gaps = np.flatnonzero(np.abs(np.diff(a) * speed - beat) > .003)
    print(f"seam: {len(d)} ticks over {at[-1]:.0f} s at {speed}, {len(gaps)} places where the record's own gap is over 3 ms off, load {min(load):.1f} to {max(load):.1f}")
    print(f"seam: off {d.mean():+.2f} ms on average, {np.abs(d).max():.2f} at most, 95 % within {np.quantile(np.abs(d), .95):.2f}; drift {drift:+.3f} ms; {lost} lost, {alone} alone, {accents} accents wrong")
    print("seam: without a click, s:", [round(float(x - a[pairs][0]), 2) for x in a[keep & (np.abs(off) > 100)]][:12])
    print("seam: the farthest, s and ms:", [(round(float(at[i]), 1), round(float(d[i]), 2)) for i in np.argsort(-np.abs(d))[:8]])
    # Whose fault a far click is. Asks even with the one before: the player's position didn't mislead. Then the sound moved: by whole cycles of 512
    # samples (10.67 ms) when the server missed some, which holds up the record and not the click that was already asked for.
    asked = [float(x.split()[2]) for x in (home / "lines.txt").read_text().splitlines() if x.split()[1] == "hit"]
    if len(asked) == len(c):
        asked = np.array(asked)
        for i in np.flatnonzero(pairs & (np.abs(off) >= 5)):
            k = near_[i]
            if k:
                even, heard = 1000 * (asked[k] - asked[k - 1] - beat / speed), 1000 * ((c[k] - c[k - 1]) - (asked[k] - asked[k - 1]))
                print(f"seam: {a[i] - a[pairs][0]:.1f} s, {off[i]:+.2f} ms: asked for {even:+.2f} ms from even, heard {heard:+.2f} ms from that, {heard / 512 * 48:.2f} cycles")
    ok(at[-1] > seconds - 15, f"seam: only {at[-1]:.0f} s")
    ok(lost == alone == 0, "seam: a tick without its click, or a click without a tick")
    ok(accents == 0, "seam: the accents")
    ok(np.abs(d).max() < 5, f"seam: {(np.abs(d) >= 5).sum()} clicks are 5 ms or more off")
    ok(abs(drift) < 1, "seam: drift")
    print(f"{checked} checks, {bad} wrong")
    return 1 if bad else 0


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
    sys.stdout.reconfigure(line_buffering=True)
    sys.exit(globals()[sys.argv[1]]())
