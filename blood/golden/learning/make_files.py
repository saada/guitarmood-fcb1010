"""Golden data for blood/learning's files: what practice.py, progress.py and live_judge.py's worker read, write and say
on made-up files in a scratch folder. Text and bytes compare exactly. The scratch folder is written ROOT.

    PYTHONPATH=. python blood/golden/learning/make_files.py [--check]
"""
import io
import json
import queue
import random
import shutil
import sys
import tempfile
import threading
import types
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]), str(HERE)]
import live_judge as lj  # noqa: E402
import make  # noqa: E402
import plan  # noqa: E402
import practice as pr  # noqa: E402
import practice_coach as pc  # noqa: E402
import progress as pg  # noqa: E402
from make_progress import loop_bars, passes_of  # noqa: E402

NOW = "2026-03-02T12:00:00"
clock = types.SimpleNamespace(strftime=lambda *_: NOW, time=lambda: 1000.5)


def section(r, root, k, **more):
    s = {"name": f"Song {k} – é😀\x7f", "record": f"{root}/music/song.{k}.flac", "cue": r.choice((10, 10.5, "0:12.25", "11")), "end": r.choice((40, "1:05", 61.125)), **more}
    if r.random() < 0.5:
        s["first_note"] = r.choice((13, "0:13.5", None))
    if r.random() < 0.5:
        s["backing_record"] = r.choice((f"{root}/music/song (no-guitar-no-vocals).flac", f"{root}/music/no-guitar.flac", f"{root}/gone.flac", ""))
    if r.random() < 0.5:
        s["sound"] = r.choice(({"bank": 2, "switch": 1, "pc": 10, "name": "Lead", "x": 1}, {"pc": 3, "bank": 0}, {"bank": None}, 7))
    if r.random() < 0.5:
        s["pitch_st"] = r.choice((-1, "-2", 1.9, "", "x", None, True))
    if r.random() < 0.6:
        s["order"] = r.choice((1, 2, 2.5, 3))
    if r.random() < 0.4:
        s["bpm"] = r.choice((120, 98.5, 0))
        s["backing"] = r.choice(({"remove": ["guitar"]}, {}))
    return s


BAD = [lambda s: s.pop("cue"), lambda s: s.pop("record"), lambda s: s.update(cue="1:2:3"), lambda s: s.update(end=5), lambda s: s.update(cue=-3),
       lambda s: s.update(end="it's"), lambda s: s.update(record="/nowhere/a.b.flac"), lambda s: s.pop("name"), lambda s: s.update(cue=None),
       lambda s: s.update(name=5, id=7), lambda s: s.update(end=True), lambda s: s.update(cue="0", end="1e3")]


def snapshot(root):
    return {str(f.relative_to(root)): f.read_bytes().decode() for f in sorted(root.rglob("*")) if f.is_file()}


def said(f, *a, **k):
    try:
        return json.dumps(f(*a, **k))
    except (pr.SectionError, pg.RescoreError) as e:
        return f"error: {e}"


class Run:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.root = Path(tempfile.mkdtemp(prefix="learning"))
        self.steps, self.last = [], None

    def write(self, name, text):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def step(self, op, out, *args):
        now = snapshot(self.root)
        changed = {k: v for k, v in now.items() if self.last.get(k) != v}
        self.steps.append({"op": op, "args": [str(a) for a in args], "out": out, "changed": changed, "files": len(now)})
        self.last = now

    def done(self, before):
        shutil.rmtree(self.root)
        return json.loads(json.dumps({"files": before, "steps": self.steps}).replace(str(self.root), "ROOT"))


def practice_on(path, notes):
    p = object.__new__(pr.Practice)
    p.section_path, p.state_path, p.log_path, p._lock = path, path.with_name("practice-state.json"), path.with_name("practice-log.jsonl"), threading.RLock()
    p.notify, p.cues, p._restart_or_play = notes.append, lambda *a: None, lambda *a: None
    p.on, p.section, p.speed, p._jobs, p._lat, p._clean_run, p._clean_at = False, None, 1.0, queue.Queue(), [], 0, None
    p.gaps = []
    p._cue_gap = lambda *a: p.gaps.append(list(a))
    p.grids_dir = path.with_name("grids")
    return p


def files_case(seed):
    c = Run(seed)
    r, root = c.r, c.root
    for f in ("song.0", "song.1", "song.2", "song.3", "song (no-guitar-no-vocals)", "no-guitar", "a."):
        c.write(f"music/{f}.flac", "x")
    path = root / "section.json"
    for k in range(4):
        s = section(r, root, k)
        if k == 3:
            BAD[seed % len(BAD)](s)
        c.write(f"sections/s{k}.json", json.dumps(s))
    c.write("sections/broken.json", "{")
    if seed % 4:
        c.write("section.json", (root / f"sections/s{r.randrange(3)}.json").read_text())
    if seed % 5 == 1:
        c.write("practice-state.json", r.choice(("{", '{"hear": "backing", "speeds": {"k": 0.85, "j": 1}, "guide": 25, "x": [], "y": {}, "z": [[1, 2.0], 1e-07, 1e22, -0, 1.5E3, "\\u00e9\\ud83d\\ude00\\/"], "a": 1, "a": 2}')))
    before = c.last = snapshot(root)
    before = json.loads(json.dumps(before))
    for f in ("section.json", *(f"sections/s{k}.json" for k in range(4)), "sections/none.json"):
        c.step("load", said(pr.load_section, root / f), f)
    c.step("library", said(pr.library, path))
    c.step("current", said(pr.current_id, section_path=path))
    c.step("select", said(pr.select, "s1", path), "s1")
    c.step("select", said(pr.select, "no'pe", path), "no'pe")
    c.step("current", said(pr.current_id, section_path=path))
    s = pr.load_section(path)
    key = pr.section_key(s)
    c.step("sound", said(pr.section_sound, s, path))
    notes = []
    p = practice_on(path, notes)
    p.on, p.section = True, s
    speed, loop = r.choice((0.85, 0.95, 1.0)), None
    for _ in range(26):
        op = r.choice(("speed", "loop", "guide", "mix", "mix", "whole", "chain", "drill", "trainer", "hear", "latency", "hint", "pass", "pass", "pass", "pass"))
        if op == "speed":
            v = r.choice((0.5, 0.85, 1.0))
            p._remember("speeds", key, v)
            c.step("speed", "", key, v)
        elif op == "loop":
            loop = [1, r.choice((1, 3))]
            p._remember("loops", key, loop)
            c.step("loop", "", key, json.dumps(loop))
        elif op == "guide":
            v = r.choice((0, 50, 100))
            p._remember_value("guide", v)
            c.step("value", "", "guide", v)
        elif op == "mix":
            part, v = r.choice(pr.MIX_PARTS), r.choice((0, 100, 37))
            p._remember_mix(s, {part: v})
            c.step("mix", json.dumps(pr.mix_levels(p._state(), s)), part, v)
        elif op == "whole":
            p._whole(s)
            loop = None
            c.step("whole", "", key)
        elif op == "chain":
            n = r.choice((2, 3))
            pc_bars, pc_grid = pc.bars, pc.cached_grid
            pc.bars, pc.cached_grid = lambda *a: [0] * n, lambda *a: {}
            p._chain_start(s)
            pc.bars, pc.cached_grid = pc_bars, pc_grid
            loop = [n - 1, n - 1]
            c.step("chain", pr.drill_mode(p._state(), key), key, n)
            p._clean_run = 0
        elif op == "drill":
            d = {"loop": [0, r.choice((0, 1))], "speed": 0.7, "clean_at": None, "played_at": 0.8}
            weak, grid = pr.weak_status, pc.cached_grid
            pr.weak_status, pc.cached_grid = lambda *a: {"drill": d}, lambda *a: {}
            p._drill()
            pr.weak_status, pc.cached_grid = weak, grid
            loop = d["loop"]
            c.step("drill", pr.drill_mode(p._state(), key), key, *d["loop"])
        elif op == "trainer":
            p._remember_value("trainer", True)
            c.step("value", "", "trainer", "true")
        elif op == "hear":
            pr.save_hearing("backing", path)
            c.step("value", pr.hearing(path), "hear", '"backing"')
        elif op in ("latency", "hint"):
            for _ in range(3 if op == "latency" else 1):
                res = {"latency_ms": r.choice((None, 41.26, 43.0, 47.5, 90)), "latency_confidence": r.choice((0.5, 0.5, 0.5, 0.05)), "pitch_ok": r.choice((0.7, 0.2, None))}
                n = len(notes)
                (p._learn_latency if op == "latency" else p._learn_hint)(res)
                c.step(op, json.dumps(len(notes) > n) if op == "latency" else "", json.dumps(res))
        else:
            if (ch := (p._state().get("chain") or {}).get(key)):
                loop = r.choice((loop, [ch["from"], ch["bars"] - 1], [ch["from"], ch["bars"] - 1]))
            clean = r.random() < 0.75
            res = {"score": r.choice((61.5, 88, 90.25)), "clean": clean, "expected": 40, "hit": 38, "missed": 2, "extra": 1, "timing": {"within_25ms": 0.8, "abs_ms": 11.0},
                   "pitch_ok": 0.75, "latency_ms": 44.5, "rule": 3, "seconds": 31.4, **({"bars": [{"start": 1.0, "end": 2.5}]} if r.random() < 0.3 else {})}
            if r.random() < 0.1:
                res.pop("score")
            take, wav = r.choice((None, None, "mock")), r.choice((None, "/x/20260302-115959.wav"))
            n = len(notes)
            p.speed = speed
            best = p._passed({"section": s, "key": key, "loop": loop}, speed, res, wav, take=take)
            c.step("pass", json.dumps([notes[n], best, p.gaps[-1], p.speed]), key, json.dumps(loop), speed, json.dumps(res), take or "", wav or "")
            if p.speed != speed:
                speed = p.speed
    c.step("pedal", json.dumps([pr.drill_mode(p._state(), key), pr.hearing(path)]), key)
    return c.done(before)


def log_case(seed):
    """The pass log read, and its old passes scored again by a made-up scorer."""
    c = Run(1000 + seed)
    r, root = c.r, c.root
    path, log = root / "section.json", root / "practice-log.jsonl"
    secs = {}
    for k in range(3):
        s = {"name": f"Song {k}!", "record": "/music/a|b.flac", "cue": 10.0 + k, "end": 40, "order": k, **({"first_note": 12.5} if k else {})}
        secs[k] = s
        c.write(f"sections/s{k}.json", json.dumps(s))
    key = {k: pr.section_key({**s, "end": 40.0}) for k, s in secs.items()}
    grid = {"beats": [], "downbeats": [10 + 2.0 * i for i in range(12)]}
    at = pc._grid_file({"record": secs[0]["record"], "cue": 10.0, "end": 40.0}, "g").name
    if seed % 3:
        c.write(f"grids/{at}", json.dumps(grid))
    lines, day = [], 1
    for i, p in enumerate(passes_of(r, 14, date(2026, 1, 5))):
        k = i % 3
        e = {"t": f"2026-01-{10 + i:02}T10:00:{r.randint(10, 50)}", "section": f"s{k}", "name": secs[k]["name"], "key": key[k], "speed": p["speed"],
             "loop": r.choice((None, None, [1, 2], [3, 40])), "score": p["score"], "clean": p["clean"], "timing": {"within_25ms": p["timing"]}, "pitch_ok": p["pitch"],
             **({"rule": p["rule"]} if p["rule"] else {}), **({"seconds": p["seconds"]} if r.random() < 0.4 else {}),
             **({"bars": [{"start": 1.0, "end": 3.0}, {"start": 3.0}, {"start": 5.0, "end": 7.5}]} if r.random() < 0.5 else {}), **({"take": p["take"]} if p["take"] else {})}
        if r.random() < 0.15:
            e["section"] = "gone"
        if r.random() < 0.1:
            e["key"] = e["key"].replace("40.000", "41.000")
        lines.append(json.dumps(e))
        if r.random() < 0.7:
            c.write(f"passes/{pr.slug(e['name'])}/{e['t'][:10].replace('-', '')}-1000{r.randint(5, 55):02}.wav", "x")
    c.write("passes/song-0/20261399-100000.wav", "x")
    lines[5:5] = ["{broken", "[1]", '{"t": 5}', '{"t": "short"}', '{"t": "2026-01-14T00:00:00", "key": "nope", "speed": 0}']
    c.write("practice-log.jsonl", "\n".join(lines) + "\n" + '{"half": ')
    before = c.last = json.loads(json.dumps(snapshot(root)))

    def rows():
        return json.dumps([{**{k: v for k, v in p.items() if k not in ("loop", "key")}, "loop_bars": loop_bars(p["loop"])} for p in pg.passes(log)])
    pg._readers.clear(), pg._merged.clear()
    c.step("passes", rows())
    c.step("pending", json.dumps([str(w) for _, w in pg.pending(log)]))
    calls = []

    def scorer(wav, s, speed, hint_ms=None):
        calls.append(json.dumps([str(wav), s, speed, hint_ms]))
        n = len(calls)
        if n % 4 == 0:
            raise RuntimeError(f"no score {n}")
        return {"rule": 3, "score": 50.5 + n, "clean": n % 2 == 0, "expected": 9, "hit": 8, "timing": {"within_25ms": 0.5}, "pitch_ok": 0.45 + 0.1 * (n % 3), "latency_ms": 40.0 + n * 1.25}
    for stop in (2, 99):
        calls.clear()
        polls = []
        n = pg.rescore(log, scorer, busy=lambda: polls.append(1) or len(polls) > stop, section_path=path)
        c.step("rescore", json.dumps([n, *map(json.loads, calls)]), stop)
        c.step("passes", rows())
    with log.open("a") as f:
        f.write('1}\n{"t": "2026-02-20T09:00:00", "key": "' + key[1] + '", "speed": 0.7, "score": 71, "rule": 3}\r\n')
    c.step("grow", "", '1}\n{"t": "2026-02-20T09:00:00", "key": "' + key[1] + '", "speed": 0.7, "score": 71, "rule": 3}\r\n')
    c.step("passes", rows())
    log.unlink()
    c.last.pop("practice-log.jsonl")
    c.step("unlink", "")
    c.step("passes", rows())
    return c.done(before)


def plan_case(seed):
    c = Run(2000 + seed)
    r, path = c.r, c.root / "section.json"
    sections = [{"id": f"s{k}", "name": f"Song {k} é", "seconds": 31.5} for k in range(3)]
    ps = passes_of(r, (0, 6, 40)[seed % 3], date(2026, 1, 5))
    for p in ps:
        p.setdefault("best", "")
    run = plan.new_run(plan.build(date(2026, 3, 1), sections, ps, None, None), 100.5, seed % 2 == 0)
    run["drilled"], run["take"], run["up"] = [None, [1, 2]][seed % 2], [None, "started"][seed % 2], seed % 2 == 0
    before = c.last = {}
    pr.save_run(run, path)
    c.step("save_run", "", json.dumps(run))
    plan.count(run, True, 200.25)
    plan.advance(run, 300.125, "next")
    pr.save_run(run, path)
    c.step("advance", "", "2026-03-01", 200.25, 300.125, run["log"][0]["at"])
    c.step("load_run", json.dumps(pr.load_run(path, date(2026, 3, 1))), "2026-03-01")
    c.step("load_run", json.dumps(pr.load_run(path, date(2026, 3, 2))), "2026-03-02")
    return c.done(before)


def latency_case(seed):
    r = random.Random(3000 + seed)
    tab, shift = make.tab_of(r, r.choice((3, 6, 20, 60))), r.choice((0, 2))
    lat = r.uniform(-0.2, 0.3)
    ons = [(t - lat, m) for t, m in make.onsets_of(r, tab, shift)][:r.choice((2, 400, 400, 400))]
    att = lj.attacks_of(tab, shift=shift)
    got, fit = lj.estimate_latency(att, ons, shift=shift)
    return {"tab": tab, "shift": shift, "onsets": [{"t": t, "midi": m} for t, m in ons], "latency": got, "fit": fit}


def worker_case(seed):
    """Frames as live_judge packs them, cut anywhere, and what serve writes for a detector that hears what we say."""
    r = random.Random(4000 + seed)
    data, heard, blocks, start = b"", [], [], r.choice((0, -5, 2 ** 40))
    for k in range(10):
        if r.random() < 0.2:
            v = r.choice((1.0, 0.85))
            data += lj.frame_speed(v)
            blocks.append({"speed": v})
        n = 512 if k < 2 else r.choice((0, 3, 512, 700))  # two blocks of the rig's are a heartbeat exactly
        x = [r.randint(-8, 8) / 16 for _ in range(min(n, 3))] * (n // 3 + 1) if n else []
        x = x[:n]
        data += lj.frame_audio(start, x)
        ons = [{"i": start + 7, "midi": r.choice((None, 40.12)), "db": -20.5, "env": 0.314}] if k > 1 and r.random() < 0.3 else []
        heard.append(ons)
        blocks.append({"start": start, "samples": len(x), "sum": sum(x), "onsets": ons})
        start += len(x)
    data += r.choice((b"Q", b"Z", b"", b"A123"))

    class Fake:
        def __init__(self):
            self.processed, self.k = 0, 0

        def feed(self, at, x):
            self.processed, self.k = at + len(x), self.k + 1
            return heard[self.k - 1]

        def set_speed(self, v):
            pass
    real, lj.Detector, times = lj.Detector, Fake, lj.time
    lj.time = types.SimpleNamespace(process_time=lambda: 1.23456, monotonic=lambda: 99.87654321)
    out = io.StringIO()
    code = lj.serve(io.BytesIO(data), out)
    lj.Detector, lj.time = real, times
    return {"hex": data.hex(), "blocks": blocks, "out": out.getvalue(), "code": code}


def capture_case(seed):
    """What practice_coach keeps of the guitar, and the passes it sees in a player's positions."""
    import numpy as np
    r = random.Random(5000 + seed)
    x = np.array([r.choice((0.0, 1.0, -1.0, 1.5, -2.0, r.uniform(-1, 1))) for _ in range(r.choice((0, 5, 9, 300)))], dtype=np.float32)
    cap = object.__new__(pc.Capture)
    cap._np, cap._lock, cap._chunks = np, threading.Lock(), [(50.0, x[:4]), (50.25, x[4:])] if len(x) else []
    cuts = []
    for _ in range(12):
        a, b = sorted(50.25 - r.uniform(-0.002, 0.008) for _ in range(2))
        cuts.append({"from": a, "to": b, "got": [float(v) for v in cap.between(a, b)]})
    wav = Path(tempfile.mkdtemp(prefix="learning")) / "a.wav"
    data = pc.write_wav(wav, x).read_bytes().hex()
    shutil.rmtree(wav.parent)
    seen, polls, state = [], [], {"now": 10.0, "pos": r.choice((5.0, 9.0))}
    watch = object.__new__(pc.Passes)
    watch.a, watch.speed, watch.poll, watch._dirty = 5.0, 0.75, 0.05, False
    watch.on_pass, watch.on_wrap = lambda *a: seen.append(list(a)), lambda: seen.append("wrap")

    def wait(_):
        if polls:
            polls[-1]["seen"] = seen[:]
            seen.clear()
        if len(polls) == 60:
            return True
        change = r.choice((0.5, 1.0)) if r.random() < 0.06 else None
        if change:
            watch.speed_changed(change)
        state["now"] += 0.4
        state["pos"] += 0.4 * watch.speed
        if state["pos"] > 9.5 or r.random() < 0.03:
            state["pos"] = 5.0 + r.uniform(0, 0.1)
        polls.append({"now": state["now"], "pos": None if r.random() < 0.1 else state["pos"], "speed": change})
        return False
    watch._stop, watch.player = types.SimpleNamespace(wait=wait), types.SimpleNamespace(position=lambda: polls[-1]["pos"])
    times, pc.time = pc.time, types.SimpleNamespace(monotonic=lambda: polls[-1]["now"])
    watch._run()
    pc.time = times
    return {"x": [float(v) for v in x], "cuts": cuts, "wav": data, "level": pc.level_dbfs(x),
            "polls": [{**{k: p[k] for k in ("now", "pos", "speed")}, "wrapped": "wrap" in p["seen"], "passed": next((s for s in p["seen"] if s != "wrap"), None)} for p in polls]}


def build():
    pr.time = pg.time = clock
    plan.iso = lambda t: NOW
    return {"files": [files_case(k) for k in range(14)] + [log_case(k) for k in range(6)] + [plan_case(k) for k in range(6)],
            "latency": [latency_case(k) for k in range(24)], "worker": [worker_case(k) for k in range(3)],
            "capture": [capture_case(k) for k in range(6)]}


if __name__ == "__main__":
    out = HERE / "files.json"
    new = "{" + ",\n".join(f"{json.dumps(k)}:[\n" + ",\n".join(json.dumps(x, separators=(",", ":"), allow_nan=False) for x in v) + "\n]"
                           for k, v in build().items()) + "}\n"
    if "--check" in sys.argv:
        same = out.read_text() == new
        print("files.json matches the Python" if same else "files.json differs from the Python")
        sys.exit(0 if same else 1)
    out.write_text(new)
    print(f"{out}: {len(new)} bytes")
