"""Golden data for blood/rigapp: what GuitarMood's rig modules answer today, on made-up inputs only.

    HOME=/tmp/empty PYTHONPATH=.:guitarmood/src python blood/golden/rigapp/make.py [--check]

Nothing here starts a process, opens a port or reads the rig: commands are written down, and clocks are numbers.
"""
import contextlib
import copy
import io
import json
import os
import random
import sys
import time
import types
from pathlib import Path

os.environ["TZ"] = "UTC"
time.tzset()

from guitarmood import covers, drops, fcb_setup, health, silence, tuner, vibe

HERE = Path(__file__).resolve().parent
HOME = Path.home()
R = random.Random(26)


# ---------------------------------------------------------------- silence
def levels(t0, n, quiet, gaps=0.05):
    out, t = [], t0
    for _ in range(n):
        t += silence.BLOCK / silence.SR + (R.choice((0.1, 0.4, 0.8)) if R.random() < gaps else 0)
        out.append((t, R.choice(quiet)))
    return out


def silence_cases():
    pl = lambda xs: [{"t": t, "db": d} for t, d in xs]
    finds, watches, texts = [], [], []
    for k in range(60):
        g = levels(R.uniform(0, 1), R.randrange(60), (-30.0,) * 9 + (-40.0, -45.0, -80.0))
        s = levels(R.uniform(0, 1), R.randrange(60), R.choice(((-90.0,) * 12 + (-20.0,), (-90.0, -70.0, -30.0), (-90.0,))))
        t0, t1, cut = R.uniform(0, 1), R.uniform(1, 4), R.choice((0.0, 0.5, 0.2))
        ex, now = [R.uniform(0, 4) for _ in range(R.choice((0, 0, 2)))], R.uniform(1, 5)
        finds.append({"guitar": pl(g), "sound": pl(s), "from": t0, "to": t1, "cut": cut, "found": [{"start": a, "end": b} for a, b in silence.find_silences(g, s, t0, t1, cut)],
                      "now": now, "excused": ex, "dead": bool(silence.dead_now(g, s, now, ex))})
    for k in range(12):
        clock = [0.0]
        got = []
        flag = [False]
        w = silence.Watch(got.append, lambda: flag[0], clock=lambda: clock[0], wall=lambda: 1000.0 + clock[0])
        tap = lambda xs: types.SimpleNamespace(levels=xs)

        def take(tp):
            def f(before):
                i = next((i for i, (t, _) in enumerate(tp.levels) if t >= before), len(tp.levels))
                out, tp.levels = tp.levels[:i], tp.levels[i:]
                return out
            return f
        g = levels(0.0, 1500 if k == 0 else 240, (-30.0,) if k == 0 else (-30.0,) * 60 + (-80.0,), 0.0)
        cut = R.uniform(1, 6)
        s = [(t, -90.0 if k == 0 or cut < t < cut + R.choice((0.3, 0.8, 2.0)) else -20.0) for t, _ in g]
        w.tin, w.tout = tap(g), tap(s)
        w.tin.take, w.tout.take = take(w.tin), take(w.tout)
        looks = []
        for i in range(140 if k == 0 else 26):
            clock[0] += 0.5
            now, n = clock[0], len(got)
            flag[0] = R.random() < (0.0 if k % 3 == 0 else 0.08)
            if flag[0]:
                w.excused_at = [t for t in w.excused_at if now - t < 10] + [now]
            before = len(w.tin.levels), len(w.tout.levels)
            tl = [list(w.tin.levels), list(w.tout.levels)]
            w.check(now)
            looks.append({"now": now, "excused": flag[0], "guitar": pl(tl[0][:before[0] - len(w.tin.levels)]), "sound": pl(tl[1][:before[1] - len(w.tout.levels)]),
                          "events": [{"t": e["t"], "title": e["title"]} for e in got[n:]]})
        watches.append(looks)
    for text in ("", "a:out\n  |-> b:in\n  |-> c:in x\nb:in\n  |<- a:out\n", "  |-> lost\nQ:o_1  \n   |-> z\n"):
        texts.append({"text": text, "links": [{"from": a, "to": b} for a, b in silence.links(text)]})
    return {"finds": finds, "watches": watches, "links": texts}


# ---------------------------------------------------------------- the FCB setup guide
def setup_cases():
    import rig
    bytes_ = bytes(rig.universal().get_raw_sysex())
    f = fcb_setup
    out = []
    names = ["USB Midi:USB Midi MIDI 1 24:0", "Midi Through:Midi Through Port-0 14:0", "FCB cable", "Qtractor:in", "Keys:out 1", "USB Midi 2"]
    os.environ["GUITARMOOD_FCB_SETUP"] = str(HOME / "fcb-setup.json")
    for k in range(40):
        (HOME / "fcb-setup.json").unlink(missing_ok=True)
        log, live = [], [False]
        g = f.FcbSetup(lambda: live[0])
        g._stop_monitor = lambda: log.append(["stop"])
        g.scanPorts = lambda: (g._set(busy="Looking for the pedal…"), log.append(["ports"]))[0]
        f.save_done = lambda how, port="": log.append(["save", how, port])
        fail = [False]

        def popen(cmd, **_):
            if fail[0]:
                raise OSError("no uv")
            log.append(["listen", cmd[cmd.index("--port") + 1]])
            return types.SimpleNamespace(stdout=[], poll=lambda: 0)

        class Thread:
            def __init__(self, target, name="", **_):
                self.name = name

            def start(self):
                if self.name == "fcb-send":
                    log.append(["send", f.port_arg(g._state["port"]), list(bytes_).__len__()])
        f.subprocess = types.SimpleNamespace(Popen=popen, PIPE=0, DEVNULL=0)
        f.threading = types.SimpleNamespace(Thread=Thread)
        steps = []
        whole = k % 4 == 0  # one that passes the test
        script = [("goto", "test")] + [("heard", {"bank": b, "sw": s}) for b, s in f.TEST_SWITCHES] + \
            [("heard", {"kind": "cc", "ch": 1, "num": n, "val": v}) for n in (27, 7) for v in (60, 3, 124)] if whole else None
        if whole:
            script = [("ports", names[:3], "")] + script
        for i in range(len(script) if whole else 25):
            m = script[i] if whole else R.choice([
                ("open",), ("close",), ("goto", R.choice((*f.STEPS, "nowhere"))), ("scan",), ("ports", R.sample(names, R.randrange(5)), R.choice(("", "", "it broke"))),
                ("port", R.choice(names)), ("send",), ("sent", R.choice(("", "no port"))), ("noflash",), ("done",), ("live", R.random() < 0.5),
                ("heard", {"bank": R.randrange(2), "sw": R.randrange(1, 11)}), ("heard", {"kind": "cc", "ch": R.choice((1, 1, 2)), "num": R.choice((27, 7, 80)), "val": R.randrange(128)}),
                ("heard", {"kind": "pc", "ch": 1, "num": 5}), ("goto", "test")])
            n = len(log)
            fail[0] = False
            {"open": lambda: g.open(), "close": lambda: g.close(), "goto": lambda: g.goto(m[1]), "scan": lambda: g.scanPorts(), "ports": lambda: g._got_ports(m[1], m[2]),
             "port": lambda: g.setPort(m[1]), "send": lambda: g.send(), "sent": lambda: g._got_sent(m[1]), "noflash": lambda: g.noFlash(), "done": lambda: g.markDone(),
             "live": lambda: (live.__setitem__(0, m[1]), g.pressed_live()), "heard": lambda: g._got_message(m[1])}[m[0]]()
            h = m[1] if m[0] == "heard" else {}
            steps.append({"op": m[0], "text": m[1] if m[0] in ("goto", "port", "sent") else m[2] if m[0] == "ports" else "", "ports": m[1] if m[0] == "ports" else [],
                          "live": m[1] if m[0] == "live" else False, "kind": h.get("kind", "sw" if h else ""),
                          "nums": [h["bank"], h["sw"]] if "sw" in h else [h["ch"], h["num"], h.get("val", 0)] if h else [],
                          "effects": [" ".join(map(str, e)) for e in log[n:]], "state": copy.deepcopy(g._state)})
        out.append(steps)
    return {"runs": out, "bytes": bytes_.hex()}


# ---------------------------------------------------------------- covers
def cover_cases():
    recs = [{"artist": a, "album": b, "year": y, "type": t} for a, b, y, t in (
        ("AC/DC", "Back in Black", "1980", "album"), ("Mötley Crüe", "Dr. Feelgood", "1989", "album"), ("Ghost", "Square Hammer!", "", "single"), ("  ", "É", "2001", "album"),
        ("AC DC", "Back  in   black", "1980", "album"), ("Queensrÿche", "Operation: \"Mindcrime\" ~1_a", "1988", "single"))]
    out = []
    for k in range(30):
        some = [R.choice(recs) for _ in range(R.randrange(6))]
        d = HOME / f"covers{k}"
        d.mkdir(exist_ok=True)
        os.environ["GUITARMOOD_COVERS"] = str(d)
        for p in d.iterdir():
            p.unlink()
        files = [covers.slug(r) + R.choice((".jpg", ".png", ".gif")) for r in recs if R.random() < 0.4]
        for f in files:
            (d / f).write_text("")
        covers.albums = lambda: dict(enumerate(some))
        out.append({"records": some, "files": files, "missing": [covers.slug(r) for r in covers.missing()]})
    fetches = []
    for k in range(40):
        rec = R.choice(recs)
        groups = [{"id": f"g{n}", **R.choice(({}, {"first-release-date": R.choice(("1980-07-25", "1989", "2001-01"))}))} for n in range(R.randrange(4))]
        kind, size, asked = R.choice(("image/jpeg", "image/png", "text/html")), R.choice((999, 1000, 5000)), []

        def get(url, **_):
            asked.append(url)
            return (json.dumps({"release-groups": groups}).encode(), "application/json") if "musicbrainz" in url else (b"x" * size, kind)
        covers._get = get
        d = HOME / "covers"
        os.environ["GUITARMOOD_COVERS"] = str(d)
        got = covers.fetch(rec, log=lambda *_: None)
        fetches.append({"record": rec, "answer": {"release-groups": groups}, "kind": kind, "size": size, "urls": asked, "file": got.name if got else None})
    return {"missing": out, "fetches": fetches, "uris": [[p, Path(p).as_uri()] for p in ("/a b/ü~1_x-y.jpg", "/c%/d+e,f.png")]}


# ---------------------------------------------------------------- the tuner
def tuner_cases():
    os.environ["GUITARMOOD_CAPTURE_SOURCE"] = "true"
    tuner.save_a4 = lambda _: None
    out = []
    for tuning in ("B E A D G B E", "E A D G B E", "Eb Ab Db Gb Bb Eb", "F# B E A D G B E", "D A D G A D"):
        for a4 in (440.0, R.uniform(425, 455)):
            shown = []
            t = tuner.Tuner(None, tuning, a4)
            hz, now, reads = 110.0, R.choice((0.0, 5.0)), []
            strings = tuner.string_targets(tuning, a4)
            for i in range(45):
                if R.random() < 0.12:
                    hz = R.choice(strings)["hz"] * 2 ** (R.choice((0, 0, 0.001, -0.004, 1, 3)) / 12)
                pitch = 0.0 if R.random() < 0.15 else hz * 2 ** (R.uniform(-0.02, 0.02) / 12)
                now += R.choice((0.0213, 0.0213, 0.1, 1.3))
                level = R.uniform(-90, 0)
                reads.append({"hz": pitch, "level": level, "now": now, "shows": copy.deepcopy(t.reading(pitch, level, now))})
            out.append({"tuning": tuning, "a4": a4, "reads": reads})
    # the pace: what _run draws of a stream of hops
    paces = []
    for k in range(6):
        t = tuner.Tuner(None, "E A D G B E", 440.0)
        hops, drawn, clock = [], [], [1.0]
        for _ in range(60):
            hops.append([R.choice((110.0, 110.0, 110.1, 0.0, 146.8)), -20.0, R.choice((0.001, 0.0213))])

        def stream():
            for hz, level, dt in hops:
                clock[0] += dt
                yield hz, level
        t._hops = stream
        t.on_reading = lambda r: drawn.append(copy.deepcopy(r))
        t.stop = lambda: None
        tuner.time = types.SimpleNamespace(monotonic=lambda: clock[0])
        t._run()
        paces.append({"hops": hops, "drawn": drawn[:-1]})  # the last says that the input ended
    return {"runs": out, "paces": paces, "a4": [[x, max(425.0, min(455.0, x))] for x in (1.0, 440.5, 999.0)]}


# ---------------------------------------------------------------- vibe
def vibe_cases():
    starts = []
    root, repo = HOME / "jobs", HOME / "repo"
    vibe.ROOT, vibe.REPO = root, repo
    vibe.main_repo = lambda: repo
    vibe.shutil = types.SimpleNamespace(which=lambda _: vibe.there, rmtree=lambda *_, **__: None)
    real_status, real_jobs = vibe.status, vibe.jobs
    x = lambda s: s.replace(str(HOME), "/x")
    import shutil
    for k in range(30):
        shutil.rmtree(root, ignore_errors=True)
        kind = R.choice((*vibe.KINDS, "tune", "pedal"))
        prompt = R.choice(("Add \"Fade to Black\" {please}", "less fizz", "É ü !!!", "a very long request about a song that goes on and on for ever", "  "))
        current, where = R.choice(("", "Satan 50 (PC 9, bank 3)", "Clean")), R.choice((None, (3, 4)))
        busy, vibe.there = R.random() < 0.1, R.random() > 0.1 and "/bin/claude"
        git, agent = [], []
        vibe.jobs = lambda: [{"state": "running"}] if busy else []
        vibe._git = lambda *a, **_: (git.append(["git", *a]), types.SimpleNamespace(returncode=0))[1]
        vibe.subprocess = types.SimpleNamespace(DEVNULL=0, Popen=lambda cmd, **_: (agent.extend(cmd), types.SimpleNamespace(pid=42))[1])
        vibe.time = types.SimpleNamespace(strftime=lambda _: "20261226-001500-", time=lambda: 1000.25)
        vibe.status = lambda i: i
        says = ""
        try:
            job = vibe.start(prompt, kind, current, where)
        except (ValueError, RuntimeError) as e:
            says, job = str(e), ""
        starts.append({"prompt": prompt, "kind": kind, "current": current, "where": where, "busy": busy, "claude": bool(vibe.there), "says": says, "id": job,
                       "git": [[x(a) for a in g] for g in git], "agent": [x(a) for a in agent], "job": x((root / job / "job.json").read_text()) if job else ""})
    vibe.status, vibe.jobs = real_status, real_jobs
    # logs and status
    blocks = [{"type": "text", "text": " Hello \n  world " * 30}, {"type": "text", "text": "  "}, {"type": "tool_use", "name": "Bash", "input": {"command": "uv  run\nx " * 40}},
              {"type": "tool_use", "name": "WebSearch", "input": {"query": "é" * 200}}, {"type": "tool_use", "name": "WebFetch", "input": {"url": "https://example.com"}},
              {"type": "tool_use", "name": "Edit", "input": {"file_path": "/a/worktrees/vibe-1/rigs/x.json"}}, {"type": "tool_use", "name": "Read", "input": {"file_path": "/etc/worktrees/x"}},
              {"type": "tool_use", "name": "Glob", "input": {"pattern": "*.py"}}, {"type": "tool_use", "name": "TodoWrite", "input": {"todos": 3}}, {"type": "tool_use", "name": "Odd", "input": None}]
    logs = []
    for k in range(40):
        evs = [{"type": "assistant", "message": {"content": R.sample(blocks, R.randrange(4))}} for _ in range(R.randrange(6))]
        if R.random() < 0.7:
            evs.append({"type": "result", **R.choice(({}, {"is_error": True}, {"is_error": False})), **R.choice(({}, {"duration_ms": 95000, "total_cost_usd": 1.255, "result": "é" * 500}))})
        text = "".join(json.dumps(e, separators=R.choice(((",", ":"), (", ", ": ")))) + "\n" for e in evs) + R.choice(("", "not json\n"))
        d = root / "j"
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        (d / "events.jsonl").write_text(text)
        job = {"id": "j", "created": 900.5, "pid": 1, "branch": "b", **R.choice(({}, {"installed": True}, {"discarded": True}, {"cancelled": True}, {}))}
        if k % 3:
            job["worktree"] = str(HOME)
        (d / "job.json").write_text(json.dumps(job))
        result = R.choice((None, "{oops", '{"pr_url": "u", "pr_number": 7}', '{"summary": "none"}'))
        errors = R.choice((None, "bad " * 200))
        for name, body in (("result.json", result), ("stderr.log", errors)):
            if body is not None:
                (d / name).write_text(body)
        alive = R.random() < 0.15
        vibe._alive = lambda _: alive
        vibe.time = types.SimpleNamespace(time=lambda: 1000.25)
        st = vibe.status("j")
        ran = []
        vibe._git = lambda *a, **_: ran.append(["git", *a])
        vibe.subprocess = types.SimpleNamespace(run=lambda cmd, **_: (ran.append(cmd), types.SimpleNamespace(returncode=0, stdout="", stderr=""))[1])
        vibe._update, vibe._remember_install, vibe.cancel = lambda *_, **__: None, lambda *_: None, lambda _: None
        try:
            vibe.install_steps("j")
            install, says = ran[0], ""
        except RuntimeError as e:
            install, says = [], str(e)
        ran.clear()
        vibe.discard("j")
        logs.append({"events": text, "job": job, "result": result, "errors": errors, "running": alive, "status": st, "lines": vibe.event_lines(d / "events.jsonl", 5),
                     "install": install, "says": says, "discard": list(ran)})
    return {"starts": starts, "logs": logs}


# ---------------------------------------------------------------- health
def health_cases():
    from guitarmood.board import qr
    host = qr.rig_host
    spans = [[s, health.span(s)] for s in (-3, 0.5, 1.5, 89.4, 89.6, 5399, 5400, 9000.0)]
    logs = [{"text": t, "at": 0} for t in ("", "half Loaded preset: X", "x\nLoaded preset: A B \nfoo Loaded preset:C\ntail", "Loaded preset: É\n")]
    for c in logs:
        p = HOME / "t.log"
        p.write_text("")
        fl = health.LogFollower(p)
        p.write_text(c["text"])
        c["presets"], c["at"] = fl.new_presets(), fl.pos
    rows = ["S   ID  QUANT   RATE    WAIT    BUSY   W/Q   B/Q  ERR FORMAT           NAME", "R   55    512  48000  90us  80us  0.01  0.02    0   S32LE 2 48000 alsa_input.x",
            "R   60      0      0 1.0us 2.0us  0.01  0.31    2                  + rigd-heavy", "S   61      0      0   ---   ---   ---   ---    0                  = bar", "", "R 1 2 3"]
    parsed = [{"line": r, "row": health.parse_pwtop(r)} for r in rows]
    runs = []
    for k in range(14):
        rigd = k % 3 > 0
        for name, value in {"RIGD": rigd, "HOST": "rigd" if rigd else "qtractor", "NODE_PREFIX": "rigd-" if rigd else "Qtractor", "NAME": "rigd" if rigd else "Qtractor"}.items():
            setattr(host, name, value)
        own = ["rigd-front", "rigd-heavy", "rigd-clean", "rigd-bus"] if rigd else ["Qtractor"]
        clock, table, world = [100.0], {}, {"on": True, "throttle": None, "temp": None, "top": [], "free": 50.0, "loaded": []}

        class Top:
            def start(self): pass
            def stop(self): pass
            def alive(self): return True
            def snapshot(self): return copy.deepcopy(table)
        log = HOME / f"drops{k}.jsonl"
        log.unlink(missing_ok=True)
        h = health.Health(pwtop=Top, log=HOME / "none.log", running=lambda: world["on"], clock=lambda: clock[0], wall=lambda: 1e9 + clock[0], drop_log=drops.DropLog(log),
                          journals=False, temp=lambda: world["temp"], sampler=types.SimpleNamespace(sample=lambda _: world["top"]), throttle=lambda: world["throttle"], watch=False)
        h._watch_cls, h._watch_usb = None, lambda: None
        h.rig_quantum = 512
        h._read_round_trip = lambda *_: None
        h.follower = types.SimpleNamespace(new_presets=lambda: world["loaded"])
        health.shutil = types.SimpleNamespace(disk_usage=lambda _: types.SimpleNamespace(free=world["free"] * 1e9))
        h.watched = R.choice(({}, {"3-1": "Scarlett", "3-2": "FCB"}))
        nodes = [("alsa_card", None), *((n, "alsa_card") for n in own), ("bar", "alsa_card"), ("alsa_other", None)]
        for n, d in nodes[:-2]:
            table[n] = {"status": "R", "name": n, "err": 0, "bq": 0.1, "quant": 512 if d is None else 0, "rate": 48000 if d is None else 0, "follower": d is not None, "async": False, "driver": d or n}
        ticks = []
        for i in range(30):
            clock[0] += R.choice((1.0, 1.0, 3.0, 20.0))
            world["on"] = R.random() > 0.06
            world["loaded"] = R.choice(([], [], [], ["Song A"], ["Song A", "Song B"]))
            world["temp"], world["free"] = R.choice((None, 60.0, 95.5)), R.choice((50.0, 50.0, 3.2, 0.4))
            world["throttle"] = None if k % 4 == 0 else (world["throttle"] or 0) + (R.random() < 0.1)
            world["top"] = R.choice(([], [["firefox", 80], ["rigd", 90], ["obs", 55], ["x", 51]]))
            h.sampled = None
            for n, d in nodes:
                if n not in table and R.random() < 0.05:
                    table[n] = {"status": "R", "name": n, "err": 3, "bq": None, "quant": 0, "rate": 0, "follower": d is not None, "async": False, "driver": d or n}
                if n in table:
                    r = table[n]
                    r["err"] += R.choice((1, 2, 7)) if R.random() < 0.04 else 0
                    r["bq"] = R.choice((None, R.uniform(0, 0.5), 0.2, 0.2))
                    r["status"] = "R" if R.random() < 0.95 else "S"
            if R.random() < 0.05:
                table["alsa_card"]["quant"] = R.choice((256, 512, 1024))
            events = []
            if R.random() < 0.2:
                kind = R.choice(("cut", "back", "usb", "silence"))
                events.append({"kind": kind, "title": f"{kind} thing", "detail": R.choice(("", "port 3-1")), "key": kind + ":3-1", "rank": R.randrange(60), "ports": ["3-1"],
                               "t": 1e9 + clock[0] - R.choice((0.5, 30.0))})
            sent = R.choice((None, None, None, "", "Song A", "Song C"))
            if sent is not None:
                h.preset_sent(sent)
            h.incoming.extend(copy.deepcopy(events))
            h.tick()
            st = copy.deepcopy(h._state)
            ticks.append({"now": clock[0], "wall": 1e9 + clock[0], "host_runs": world["on"], "rows": [{("async_" if a == "async" else a): b for a, b in r.items()} for r in table.values()],
                          "loaded": world["loaded"], "events": events, "temp": world["temp"], "top": [{"name": n, "pct": p} for n, p in world["top"]], "throttles": world["throttle"],
                          "free_gb": world["free"], "sent": sent,
                          "lights": [[st[p].get("level"), st[p].get("detail") or ""] for p in ("audio", "usb", "preset", "disk", "rig")],
                          "numbers": [st["audio"].get(n) for n in ("xruns", "load", "quantum", "rate")], "name": st["preset"].get("name", ""), "warning": st["warning"], "level": st["level"],
                          "logged": st["logged"], "log": [[e["title"], str(e.get("count", 1)), *e.get("clues", [])] for e in h.log.events]})
        runs.append({"rigd": rigd, "watched": [{"port": p, "name": n} for p, n in h.watched.items()], "ticks": ticks})
    return {"spans": spans, "logs": logs, "rows": parsed, "runs": runs}


# ---------------------------------------------------------------- the board
def board_cases():
    """Today's board, and one whose bank 1 plays one song's scenes."""
    from guitarmood import board
    fcb = board.fcb
    today = one_board(())
    # board.py stops on a scene bank today: it has no name for CC 30, its echo switch. The stand-in calls it by the layout's name.
    plain = board.Board._toggle
    names = {cc: name for _, cc, name in fcb.SCENE_TOGGLES}
    board.Board._toggle = lambda b, sw, cc, song=None, name=None: board.Switch(sw, "toggle", "echo", board.short(names[cc])) if cc not in board.TOGGLES else plain(b, sw, cc, song, name)
    keep = fcb.SONGS, fcb.SCENE_BANKS
    fcb.SCENE_BANK_NUMBERS = {1}
    fcb.SCENE_BANKS = fcb.scene_banks()
    fcb.SONGS = [x for x in fcb.SONGS if x[0] != 1]
    scenes = one_board((1,))
    fcb.SONGS, fcb.SCENE_BANKS = keep
    return [today, scenes]


def one_board(scene_banks):
    """The layout and presets are the repo's own; the odd songs and references are made up."""
    import rig as fcb
    from guitarmood import board
    b = board.Board()
    for pc, db, mode in ((3, 0, "flanger"), (4, -1.5, "tri"), (5, 0.0, "jc120")):  # settings no song has today
        b.rigs[pc] = {**b.rigs[pc], "fx": {"mod": {"mode": mode, "rate_hz": 0.25}, "delay": {"on": True, "time": 333.5}, "lead": {"level": {"db": db}}}}
    row = lambda x: [vars(x[sw]) for sw in sorted(x)]
    keep = ("pc", "name", "reference", "song", "fx", "scene", "instance")
    rigs = [{**{k: r[k] for k in keep if k in r}, "left": [{k: x[k] for k in ("type", "label", "enabled") if k in x} for x in r.get("left", [])[:2]]} for r in b.rigs.values()]
    refs = ["", "Crazy Train (138 BPM): Someone, An Album (1980, take 2)", "The tone of Things (A Band, 1992, x)", "Thing: Who / What (1949)", "~120 BPM", "E minor (A minor): X", "Sonata majority (x): 2050",
            "A Band (F# major, 1999)", "Thing (1984): 1984", "Thing in 19845 and 1977", "A very long band name that goes on for much more than forty letters, 2001", "thing one: (a) b", "é1980 (ü, 1980)", "Thing: "]
    notes = ["E natural minor (x)", "f# Dorian", "Bb  major", "Bb MIXOLYDIAN y", "H minor", "b phrygian", "bb minor", "", "É minor"]
    infos = [{"pc": r["pc"], "bank": r.get("bank"), "name": r["name"], "scene": r.get("scene"), "instance": r.get("instance"), "vibe": r["pc"] in b.vibe} for r in b.rigs.values()]
    sys.path.insert(0, str(HERE.parents[1] / "pedal/golden"))
    import importlib.util
    spec = importlib.util.spec_from_file_location("pedal_make", HERE.parents[1] / "pedal/golden/make.py")
    pedal_make = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pedal_make)
    covers.uri_for = lambda name: f"file:///c/{len(name)}.jpg" if len(name) % 4 else ""
    covers.albums = lambda: {r["name"]: {"artist": f"Artist {r['pc'] % 7}", "album": f"The Álbum {r['pc']}", "year": str(1970 + r["pc"])} for r in b.rigs.values() if r["pc"] % 5}
    pcs = [None, *b.song_pc]
    more = {"scene_banks": list(scene_banks), "after": pedal_make.after_pcs(), "csv": fcb.SONGS_CSV.read_text(),
            "records": [{"preset": n, **r, "cover": covers.uri_for(n)} for n, r in covers.albums().items()] + [{"preset": r["name"], "artist": "", "album": "", "year": "", "cover": covers.uri_for(r["name"])} for r in b.rigs.values() if not r["pc"] % 5],
            "messages": [{"bank": n, "sw": sw, "pc": pc, "says": " ".join(",".join(map(str, m)) for m in b.messages(n, sw, pc))} for n in (*b.banks, 9) for sw in range(1, 11) for pc in (pcs if sw == 7 else R.sample(pcs, 2))],
            "index": [{k: v for k, v in x.items()} for x in b.index()]}
    return more | {"songs": [{"bank": n, "switch": sw, "pc": pc, "name": name} for n, sw, pc, name in fcb.SONGS], "infos": infos, "rigs": rigs, "titles": [fcb.BANK_NAMES.get(n, f"Songs {n}") for n in range(10)],
            "names": json.loads(board.NAMES.read_text()),
            "banks": [{"number": n, "title": x.title, "name": x.name, "tagline": x.tagline, "switches": row(x.switches)} for n, x in sorted(b.banks.items())],
            "playing": [{"bank": n, "pc": pc, "boost": bool(b.fx.get(pc, {}).get("boost")), "switches": row(b.switches(n, pc))} for pc, (at, _) in b.song_pc.items() for n in (at, (at + 1) % 4) if n in b.banks],
            "blocks": [{"pc": pc, "drive": t == "drive", "on": b.block_default(pc, t), "label": b.block_label(pc, t)} for pc in (*b.rigs, 126) for t in ("boost", "drive")],
            "details": [{"name": n, "reference": x, "says": board.song_detail(n, x)} for n in ("Thing One", "Crazy") for x in refs],
            "keys": [{"song": x, "says": board.key_name(x)} for x in [{"harmony_scale_note": n, "harmony_scale": "C Major"} for n in notes] + [{}, {"harmony_scale": "A Minor"}]]}


# ---------------------------------------------------------------- calibrating
def calibrate_cases():
    from guitarmood import calibrate as c
    import numpy as np
    c.guitars.save = lambda g: g
    runs = []
    for k in range(8):
        clock, says, blocks = [0.0], [], []
        cal = c.Calibration("x", lambda r: says.append(r), *((1.5, 4.0) if k % 2 else (30, 2.0)))
        real = c.gm.yin
        chunks = []
        for _ in range(R.choice((5, 45))):
            amp, n = R.choice((0.0, 0.001, 0.2, 0.9)), R.choice((4800, 4800, 4800, 1200))
            pattern = [round(amp * R.uniform(-1, 1), 6) for _ in range(3)]
            chunks.append((n, pattern, R.choice((0.1, 0.1, 0.02))))
        todo = list(chunks)

        def read(_):
            if not todo:
                return b""
            n, pattern, dt = todo.pop(0)
            clock[0] += dt
            return np.resize(np.array(pattern, "<f4"), n).tobytes()
        c.capture_command = lambda: []
        c.subprocess = types.SimpleNamespace(PIPE=0, DEVNULL=0, Popen=lambda *_, **__: types.SimpleNamespace(stdout=types.SimpleNamespace(read=read), poll=lambda: 0))
        c.time = types.SimpleNamespace(monotonic=lambda: clock[0])
        heard = []
        c.gm.yin = lambda _: (heard.append(R.choice((0.0, 110.0, 82.4))), [heard[-1]])[1]
        cal._listen()
        c.gm.yin = real
        notes = [c.gm.note_name(c.gm.midi(f)) if f > 0 else "" for f in heard]
        runs.append({"target": float(cal.play_seconds), "longest": float(cal.max_seconds), "blocks": [{"n": n, "pattern": [float(np.float32(v)) for v in p], "dt": dt} for n, p, dt in chunks], "notes": notes, "says": says})
    guitar = {"id": "a", "name": "A", "strings": 6, "tuning": "E A D G B E", "scale": 25.5, "match": {"trim_db": 1.0}, "notes": "n"}
    base = {"at": "now", "level_db": -1.25, "level_notes": 5, "quality": "good", "seconds": 30.1, "attacks": 9, "peak_dbfs": -3.5, "warnings": ["w"]}
    applies = []
    for matches in ({"level": {"trim_db": 2.0}}, {"level": {"trim_db": 2.0}, "tone": {"trim_db": 3.0}}, {"level": {"trim_db": 2.0}, "tone": {}}):
        for mode in ("level", "tone"):
            for name in (None, "My New Guitar"):
                for tone in (None, {"quality": "good"}):
                    r = {**base, "matches": matches, "tone": tone}
                    if tone:
                        r.pop("quality")
                    applies.append({"result": r, "mode": mode, "name": name or "", "guitar": c.apply(r, guitar, mode, name)})
    gates = []
    for r in ({"ok": True, "threshold_db": -60.5, "floor_db": -72.0, "at": "t", "x": 1}, {"ok": False, "warning": "a string rang"}, {"ok": False, "warning": ""}):
        try:
            gates.append({"result": r, "guitar": c.apply_gate(r, guitar), "says": ""})
        except ValueError as e:
            gates.append({"result": r, "guitar": None, "says": str(e)})
    return {"runs": runs, "guitar": guitar, "taken": [g["id"] for g in c.guitars.load_all()], "applies": applies, "gates": gates}


# ---------------------------------------------------------------- the engine
def engine_cases():
    import threading
    from guitarmood import engine as e
    words = lambda ev: [str(x) for x in ev]
    pool = [("pc", 0, 5), ("cc", 0, 27, 3), ("cc", 0, 27, 90), ("cc", 0, 7, 100), ("cc", 1, 7, 9), ("cc", 0, 20, 127), ("cc", 11, 110, 127), ("pb", 0, 8192), ("pb", 0, 100), ("pb", 2, 5),
            ("whammy", "on"), ("whammy", "off"), ("volume", "-3"), ("c14", 0, 12, 700), ("c14", 0, 12, 800), ("c14", 0, 13, 1)]
    routes = []
    for k in range(20):
        g = object.__new__(e.Engine)
        g._pedal_lock, g._pedal_latest = threading.Lock(), {}
        out, woke, steps = [], [], []
        g.on_event, g.on_pedals = out.append, lambda: woke.append(1)
        for _ in range(12):
            evs = [R.choice(pool if R.random() < 0.3 else pool[7:] + pool[1:5]) for _ in range(R.randrange(4))]
            addr = (R.randrange(8), R.randrange(1, 11)) if R.random() < 0.2 else None
            out.clear(), woke.clear()
            g._routed(addr, evs)
            steps.append({"address": addr, "events": [words(x) for x in evs], "out": [words(x) for x in out if x[0] != "addr"], "says": [x[1:] for x in out if x[0] == "addr"], "wake": bool(woke)})
        routes.append({"steps": steps, "left": [words(x) for x in g.take_pedals()]})
    acts = []
    shipped = [g for g in e.qr.guitars.load_all()]

    class Stop(BaseException):
        pass
    for only in (False, True):
        for port in ("9:0", ""):
            for runs in (True, False):
                asks = [("preview", [("cc", 0, 85, 3), ("cc", 0, 86, 4)]), ("preview", []), ("send", [pool[0], pool[5]]), ("song", 1), ("song", 2), ("tuner", True), ("tuner", False), ("retune", -1), ("knob", "k"),
                        *(("guitar", x) for x in shipped)]
                for kind, arg in asks:
                    log, turn = [], [(kind, arg)]

                    def get():
                        if not turn:
                            raise Stop
                        return turn.pop()
                    g = object.__new__(e.Engine)
                    g.actions, g._take_preview, g.no_rig, g.port, g.in_app_tuner = types.SimpleNamespace(get=get), lambda a: a, only, "", True
                    g.settings = {1: (430.0, "E Minor"), 2: (333.3, "C Major")}
                    g.on_status = lambda s: log.append(["status", str(s)])
                    g.pitch_status = lambda st, phase, detail="": log.append(["pitch", detail])
                    g.knob_status = lambda a, phase, detail="": log.append(["knob", str(a), detail])
                    g._retune, g._set_knob, g._newest_turn = lambda st, p: log.append(["retune", str(st)]), lambda a, p: log.append(["turn", a]), lambda a: True
                    fake = types.SimpleNamespace(run=lambda cmd, **_: log.append(["midi", "".join(cmd[3:])]))
                    e.subprocess, e.qr.subprocess = fake, fake
                    e.qr.qtractor_port, e.qr.pid = lambda: port, lambda: 1 if runs else None
                    e.retune.current = lambda: 0
                    with contextlib.suppress(Stop):
                        g._act_loop()
                    acts.append({"kind": kind, "events": [words(x) for x in arg] if isinstance(arg, list) else [], "echo": g.settings.get(arg, (0.0,))[0] if kind == "song" else 0.0,
                                 "scale": g.settings[arg][1] if kind == "song" else "", "on": arg is True, "guitar": arg["id"] if kind == "guitar" else "",
                                 "display_only": only, "port": bool(port), "runs": runs, "log": log})
    sends = []
    for mode in (False, True):
        for evs in ([pool[5]], [pool[0], pool[5], pool[1]], [pool[0]], []):
            queued, injected = [], []
            g = object.__new__(e.Engine)
            g.router = types.SimpleNamespace(translator=types.SimpleNamespace(whammy=types.SimpleNamespace(mode=mode)), inject=injected.append)
            g.actions = types.SimpleNamespace(put=lambda x: queued.extend(x[1]))
            g.send(evs)
            sends.append({"whammy": mode, "events": [words(x) for x in evs], "left": [words(x) for x in queued], "arm": ("arm",) in injected})
    return {"routes": routes, "guitars": shipped, "acts": acts, "sends": sends}


def build():
    return {"silence": silence_cases(), "setup": setup_cases(), "covers": cover_cases(), "tuner": tuner_cases(), "vibe": vibe_cases(), "health": health_cases(), "board": board_cases(), "calibrate": calibrate_cases(), "engine": engine_cases()}


if __name__ == "__main__":
    ok = True
    for name, data in build().items():
        path, text = HERE / f"{name}.json", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(str(HOME), "/x") + "\n"
        if "--check" in sys.argv:
            same = path.is_file() and path.read_text() == text
            ok = ok and same
            print(f"{name}: {'same' if same else 'the Python answers differently now'}")
        else:
            path.write_text(text)
            print(f"{name}: {len(text.encode())} bytes")
    sys.exit(0 if ok else 1)
