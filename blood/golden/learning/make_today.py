"""Golden data for blood/learning's plan of the day, weak-spot files, beat grids, click and panel words: what practice.py,
weak_spots.py and practice_coach.py read, write and say on made-up files. Everything compares exactly.

    PYTHONPATH=. python blood/golden/learning/make_today.py [--check]
"""
import hashlib
import json
import re
import sys
import types
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]), str(HERE)]
import plan  # noqa: E402
import practice as pr  # noqa: E402
import practice_coach as pc  # noqa: E402
import progress as pg  # noqa: E402
import weak_spots as ws  # noqa: E402
from make_files import Run, practice_on, snapshot  # noqa: E402

DAY = date(2026, 3, 2)
# files every Linux has at the same path: a grid's name is a hash of its Record's path
RECORDS = ("/proc/version", "/proc/uptime", "/proc/stat")
STEMS = ("guitar", "drums", "vocals")


def fresh():
    pg._readers.clear(), pg._merged.clear(), pr._plan_cache.clear(), ws._parsed.clear()


def result_of(r, times, speed, skill):
    """What the scorer gives for a pass: some notes missed, some late, some read as another pitch."""
    notes = []
    for t in times:
        ms = None if r.random() > skill else round(r.gauss(0, 15), 1)
        notes.append({"t": t, "midi": r.choice((40, 52, None)), "ms": ms, "ok": None if ms is None else r.choice((True, True, True, False, None)),
                      "played_midi": r.choice((None, 40, 41))})
    return {"speed": speed, "score": r.choice((61.5, 88, 90.25)), "clean": skill > 0.9, "pitch_ok": r.choice((0.7, 0.9, 0.2, None)), "latency_ms": 41.5,
            **({"latency_confidence": 0.5} if r.random() < 0.7 else {}), "notes": notes}


def weak_out(st):
    return json.dumps([st["passes"], st["need"], st["skipped"], st["bars"], st["top"], st["marks"], st["drill"]])


def status_out(path, now, practice, day):
    fresh()
    st = pr.plan_status(path, practice, now, day)
    recap = st.pop("recap")
    keys = ("state", "plan", "step", "states", "left_s", "ends_at", "counting", "up", "take", "played", "started")
    return json.dumps({k: st.get(k, False if k == "up" else None) for k in keys}), json.dumps(recap)


def clicks(g, cue, end, mode, sr, shift):
    kept = []
    run, pr.subprocess.run = pr.subprocess.run, lambda cmd, input, **k: (kept.append(input), Path(cmd[-1]).write_bytes(b""))
    path = Path(__import__("tempfile").mkdtemp()) / "c.wav"
    pr.click_track(g, cue, end, path, mode, sr, shift)
    pr.subprocess.run = run
    path.unlink(), path.parent.rmdir()
    return json.dumps([len(kept[0]) // 2, hashlib.sha1(kept[0]).hexdigest()])


def today_case(seed):
    c = Run(5000 + seed)
    r, root, path = c.r, c.root, c.root / "section.json"
    sys.modules["pipeline"] = types.SimpleNamespace(plan_hints=lambda *a: hints)
    secs, grids = [], []
    for k in range(3):
        s = {"name": f"Song {k} – é", "record": RECORDS[k], "cue": 10.0 + k, "end": 40.5, "order": k}
        if k:
            s["first_note"] = 12.0 + k + 0.1
        if k == 1:
            s["backing_record"] = RECORDS[0]
        c.write(f"sections/s{k}.json", json.dumps(s))
        secs.append({**pr.load_section(root / f"sections/s{k}.json"), "id": f"s{k}"})
        beat = r.choice((0.5, 0.46875, 0.61))
        beats = [round(9.0 + beat * i, 3) for i in range(80)]
        g = {"beats": beats, "downbeats": beats[k::4], "tempo": 120, "first_note": secs[k].get("first_note", secs[k]["cue"])}
        grids.append(g)
    if seed % 4:
        c.write("section.json", (root / f"sections/s{r.randrange(3)}.json").read_text())
    if seed % 3:
        c.write("practice-state.json", json.dumps({"guide": 40, "cues": seed % 2 == 0}))
    lines = []
    d0 = DAY - timedelta(days=20)
    for i in range((0, 4, 30, 60)[seed % 4]):
        k, d = r.choice((0, 0, 1, 2)), d0 + timedelta(days=i * 20 // 60 if seed % 5 else 0)
        lines.append({"t": f"{d}T{10 + i // 6:02}:{r.randint(0, 59):02}:00", "section": f"s{k}", "name": secs[k]["name"], "key": pr.section_key(secs[k]),
                      "speed": r.choice((0.5, 0.6, 0.85)), "loop": r.choice((None, None, None, [1, 2])), "score": r.choice((61.5, 88, 90.25)), "clean": r.random() < 0.3,
                      "rule": r.choice((3, 3, 3, 2)), "timing": {"within_25ms": 0.5}, "pitch_ok": 0.7, "seconds": 31.5})
    lines.sort(key=lambda e: e["t"])
    c.write("practice-log.jsonl", "".join(json.dumps(e) + "\n" for e in lines))
    c.write(f"passes/{pr.slug(secs[0]['name'])}/20250101-000000.notes.json", r.choice(("{", '{"v": 2, "t": [1.0]}', '{"v": 1}')))
    before = c.last = json.loads(json.dumps(snapshot(root)))

    def grid(k, code, out, err):
        try:
            got = pc.fetch_grid(secs[k], path.with_name("grids"), run=lambda cmd, **kw: types.SimpleNamespace(returncode=code, stdout=out, stderr=err))
            said = json.dumps([got["beats"], got["downbeats"], got["first_note"]])
        except RuntimeError as e:
            said = f"error: {e}"
        c.step("grid", said, f"s{k}", code, out, err)

    def weak(k, known):
        fresh()
        c.step("weak", weak_out(pr.weak_status(secs[k], pc.cached_grid(secs[k], path.with_name("grids")) if known else None, path)), f"s{k}", json.dumps(known))

    def status(now, practice=None, day=DAY, live=None):
        out, recap = status_out(path, now, practice, day)
        c.step("status", out, day, now, json.dumps(hints), live or "")
        c.step("recap", recap, day, now, json.dumps(hints), live or "")
    hints = r.choice(({}, {}, {"priority": {"s1": 0.5, "s0": 0.5}, "filmed": ["s2"]}, {"priority": {"s2": 0.9}, "filmed": []}))
    grid(2, 1, "", r.choice(("", "Traceback\nValueError: no beats\n")))
    status(1000.0)
    for k in range(2 + seed % 2):
        grid(k, 0, "finding\n" + json.dumps({x: v for x, v in grids[k].items() if x != "first_note"}) + "\n", "")
    skill = r.choice((0.6, 0.8, 0.95))
    for i in range((2, 9, 14)[seed % 3]):
        k = 0 if i % 5 else 1
        starts = pc.bars(grids[k], secs[k])
        times = [round(t + r.choice((0, 0.004)), 3) for t in (starts[0] + 0.5 * j for j in range(30)) if r.random() < 0.97 and t < 40]
        res, known, meta = result_of(r, times, r.choice((0.5, 0.7, 0.85)), skill), r.random() < 0.85, {"section": f"s{k}", "loop": None}
        wav = root / "passes" / pr.slug(secs[k]["name"]) / f"202602{10 + i}-100000.wav"
        rec = ws.pass_notes(res, grids[k] if known else None, secs[k] if known else None, meta)
        c.step("notes", str(ws.save(wav, rec)), wav, json.dumps(res), f"s{k}" if known else "", json.dumps(meta))
    weak(0, True), weak(0, False), weak(1, True)
    status(1000.25)
    run = plan.new_run(pr.today_plan(path, DAY), 1000.0, True)
    run["started"], run["drilled"] = "2026-03-02T12:00:00", [None, [0, 1], [1, 1]][seed % 3]
    if plan.current(run) is not None:
        k = 0 if run["plan"]["main"] == "s0" else 1
        folder, starts = root / "passes" / pr.slug(secs[k]["name"]), pc.bars(grids[k], secs[k])
        for i in range(6):
            times = [round(starts[0] + 0.5 * j, 3) for j in range(14)]
            wav, res = folder / f"20260302-12{8 + i:02}00.wav", {**result_of(r, times, 0.7, 0.75), "pitch_ok": 0.9}
            c.step("notes", str(ws.save(wav, ws.pass_notes(res, grids[k], secs[k], {}))), wav, json.dumps(res), f"s{k}", "{}")
        plan.count(run, True, 1001.5)
        for k in range(3):
            live = types.SimpleNamespace(plan_live=lambda: plan.current(run) is not None, plan_snapshot=lambda: json.loads(json.dumps(run)), playing_now=lambda: k != 1)
            status(1100.125 + 200 * k, live, live=json.dumps({"run": run, "live": live.plan_live(), "playing": k != 1}))
            if k == 1:
                plan.advance(run, 1290.0, "next")
        run["saved_at"] = 1500.0
        pr.save_run(run, path)
        c.step("put_run", "", json.dumps(run))
        status(1700.0)
        plan.finish(run, 1700.0, r.choice(("stopped", "done")))
        run["ended"] = r.choice(("2026-03-02T12:12:45", "2026-03-02T23:59:50"))
        run["log"][-1]["at"] = run["ended"]
        pr.save_run(run, path)
        c.step("put_run", "", json.dumps(run))
        status(1800.0)
        status(1800.0, day=DAY + timedelta(days=1))
    for s in secs[:2]:
        for _ in range(8):
            have, hearing = r.choice((STEMS, STEMS, STEMS, ("guitar", "drums"), ())), r.choice(("song", "backing"))
            ask = r.choice(("reset", "guitar=30", "bass=101", "vocals=-2", "drums=62.9", "bass=x", "it's=5", "drums", "vocals= 0 ", "guitar=40"))
            pr.mix_stems = lambda _: dict.fromkeys(have, "x")
            p = practice_on(path, [])
            p.section, p.hearing = s, lambda: hearing
            c.step("press", p._mix_press(ask), s["id"], ",".join(have), hearing, ask)
            c.step("mixer", json.dumps(pr.mix_brief(p._state(), s, hearing)), s["id"], ",".join(have), hearing)
        c.step("rows", json.dumps(pr.pedal_status(path)))
        p = practice_on(path, [])
        p._fetch_grid = lambda s: None
        p._toggle = lambda: None
        p.section = s
        fresh()
        c.step("drill_words", p._drill(), s["id"])
        c.step("rows", json.dumps(pr.pedal_status(path)))
    for k in range(3):
        g = {**grids[k], "downbeats": grids[k]["downbeats"][:r.choice((3, 99))], "beats": grids[k]["beats"][:r.choice((2, 14, 99))]}
        if r.random() < 0.3:
            g.pop("first_note")
        cue, end, mode, sr, shift = secs[k]["cue"], r.choice((16.0, 20.25)), r.choice(("on", "count-in")), r.choice((8000, 44100)), r.choice((0.0, 0.0213))
        c.step("click", clicks(g, cue, end, mode, sr, shift), json.dumps(g), cue, end, mode, sr, shift)
    return c.done(before)


def many_case():
    """More notes files than are kept, and more than are read."""
    c = Run(6000)
    c.write("music/a.flac", "x")
    c.write("sections/s0.json", json.dumps({"name": "A", "record": f"{c.root}/music/a.flac", "cue": 1.0, "end": 9.0}))
    for i in range(203):
        c.write(f"passes/a/2026{i:04}-000000.notes.json", json.dumps({"v": 1, "t": [2.0], "bar": [0], "beat": [1.0], "midi": [40], "ms": [None if i % 2 else 3.0], "ok": [None], "played": [None]}))
    before = c.last = json.loads(json.dumps(snapshot(c.root)))
    res = {"speed": 0.5, "notes": [{"t": 2.0}, {"t": 3.0, "ms": 1.5}]}
    c.step("notes", str(ws.save(c.root / "passes/a/20270101-000000.wav", ws.pass_notes(res))), c.root / "passes/a/20270101-000000.wav", json.dumps(res), "", "{}")
    fresh()
    c.step("weak", weak_out(ws.status(c.root / "passes/a", None, 9.0, None, clamp=pr.clamp_speed, start=pr.SPEED_START)), "s0", "false")
    return c.done(before)


def build():
    return json.dumps({"files": [*(today_case(k) for k in range(7)), many_case()]}, separators=(",", ":")) + "\n"


if __name__ == "__main__":
    out, made = HERE / "today.json", build()
    made = re.sub(r" \(D\d+\)", "", made)  # the notebook's numbers: Blood leaves them out of what the owner reads
    if "--check" in sys.argv:
        sys.exit(0 if out.read_text() == made else "today.json differs from what the Python gives now")
    out.write_text(made)
    print(f"{out}: {len(made)} bytes")
