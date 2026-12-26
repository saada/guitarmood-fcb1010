"""What turns, TONE's worker and "Ask Claude" write, send and run, on made-up presets, and GIG played from the count-in to the end
screen. No rig, no player, no processes: every way out is a list. make.py calls each function here."""
import json
import tempfile
import threading
import types
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from guitarmood import doctor, gear, gig, gig_bridge, highway_bridge, tone_bridge, turns
from guitarmood.board import fx, qr, t3k

kb = turns.kb
VOCAB = t3k.VOCAB_CSV.read_text().rstrip("\n") + "\nwide open,hicut_hz +20000,made up: said twice it changes nothing\n"


def nam(role, label, **k):
    return {"role": role, "type": "nam", "tone_id": 1, "model_id": 2, "enabled": True, "label": label, **k}


def cab(**k):
    return {"role": "cab", "type": "ir", "tone_id": 3, "model_id": 4, "enabled": True, "label": "Made 4x12", **k}


SLOT = [{"role": "boost", "type": "insert"}, {"role": "drive", "type": "insert"}]
FX = {"delay": {"on": False, "time": 480, "feedback": 0.3, "db": -14.0, "type": "tape"}, "reverb": {"on": True, "db": -20.0}, "double": {"on": False, "db": -9.0, "ms": 18},
      "mod": {"on": False, "mode": "phaser", "rate_hz": 0.8, "depth": 0.5, "mix": 0.4}, "lead": {"level": {"db": -0.0, "mid_db": -0.0}}}


def rigs():
    a = {"pc": 1, "name": "Alpha Heavy", "scene": "heavy", "bank": 1, "left": [nam("boost", "Ibanez TS9, drive 3, tone 5"), SLOT[1], nam("amp", "Marshall JCM800, gain 7", in_db=1.5), cab(eq=[0, 0, 1, 0, 0, -1])],
         "right": [nam("amp", "Mesa Mark IV"), cab()], "split_after": 2, "params": {"gateHold": 40}, "fx": FX, "daw": {"hicut_hz": 8000}}
    b = {"pc": 2, "name": "Beta Room", "left": [*SLOT, nam("amp", "Fender Twin, V4 T6 M7 B5"), cab(), {"role": "echo", "type": "echo", "delay_ms": 380, "feedback": 0.35, "mix": 0.2, "enabled": True, "label": "Echo"},
                                                {"role": "echo2", "type": "echo", "delay_ms": 500, "feedback": 0.25, "mix": 0.15, "enabled": False}, {"role": "ambience", "type": "ir", "tone_id": 5, "model_id": 6, "mix": 0.12, "trim_seconds": 1.5, "enabled": True, "label": "Hall"}],
         "right": [nam("amp", "Vox AC30"), cab(), {"role": "echo", "type": "echo", "delay_ms": 380, "feedback": 0.35, "mix": 0.3, "enabled": True}], "params": {}}
    c = {"pc": 3, "name": "Gamma Lift", "left": [*SLOT, nam("amp", "Hiwatt"), cab(), {"role": "echo", "type": "echo", "delay_ms": 20, "feedback": 0.0, "mix": 1.0, "wet_db": -60, "out_db": 24.0, "enabled": False},
                                                 {"role": "echo2", "type": "echo", "delay_ms": 400, "feedback": 0.4, "mix": 1.0, "wet_db": -12, "enabled": True}], "params": {}, "tone_params": {"toneBass": 4}}
    plain = {**FX, "lead": {"level": {"db": 3.5, "mid_db": 1.0}, "delay": {"db": -10.0}}}
    d = {"pc": 4, "name": "Delta Clean", "scene": "clean", "bank": 1, "left": [*SLOT, nam("amp", "Roland JC-120"), cab()], "params": {}, "fx": plain}
    return {"01-alpha": a, "02-beta": b, "03-gamma": c, "04-delta": d}


HEADER = "preset,tags," + ",".join(t3k.TONE_COLUMNS)


def sheet(cells):
    cols = HEADER.split(",")
    return "\n".join([HEADER, *[",".join(str(row.get(c, "")) if c != "preset" else key for c in cols) for key, row in cells.items()]]) + "\n"


CSV = {"*": {"eq_8k": 0.5}, "@loud": {"out_db": -1}, "01-alpha": {"tags": "loud", "in_db": 2, "hicut_hz": 7000, "gate_hold": 60}, "02-beta": {"echo_mix": 0.25, "verb_db": 1.5}}
HEAD = {"*": {"eq_8k": 0.5}, "@loud": {"out_db": -1}, "01-alpha": {"tags": "loud", "in_db": 1.5, "eq_250": 1, "delay_db": -12}, "02-beta": {"echo_mix": 0.2, "amb_mix": 0.3}, "04-delta": {"lead_db": 2}}
TAILS = {"0": {"convolvers": [{"labels": ["Hall"]}, {"labels": ["Echo", "Hall"]}, {"labels": ["other"]}], "pcs": {"2": [1, 0], "3": [2], "1": []}}, "1": {"convolvers": [{"labels": ["echo2"]}] * 70, "pcs": {"2": [69, 3], "3": [66]}}}


class Files:
    """The repo's files, somewhere else. Nothing outside this folder is written."""

    def __init__(self):
        self.dir = Path(tempfile.mkdtemp(prefix="work-golden-"))
        (self.dir / "rigs").mkdir()
        (self.dir / "live").mkdir()
        self.csv = self.dir / "rigs/tone.csv"
        for stem, rig in rigs().items():
            (self.dir / f"rigs/{stem}.json").write_text(json.dumps(rig))
        (self.dir / "rigs/vocab.csv").write_text(VOCAB)
        t3k.RIGS, t3k.TONE_CSV, t3k.PRESETS, t3k.VOCAB_CSV = self.dir / "rigs", self.csv, self.dir / "live", self.dir / "rigs/vocab.csv"
        self.csv.write_text(sheet(CSV))
        kb.head_text = lambda path=None: sheet(HEAD)


def live_file(name, wrong=False):
    """A preset file with each block's kind and mix. An always-on hall is a tail, so its slot is empty."""
    rig = next(r for r in t3k.load_rigs() if r["name"] == name)
    root = t3k.Node("Preset").set("id", "x1").set("name", name)
    snap = t3k.Node("ChainSnapshot")
    for side, kind in turns.SIDES:
        chain = t3k.Node(kind)
        for b in rig.get(side, []):
            t = {"echo": "ir", "ir": "ir"}.get(b["type"], b["type"])
            if b.get("role") == "ambience":
                t = "insert"
            if wrong and b.get("role") == "echo":
                t = "nam"
            chain.children.append(t3k.Node("ChainBlock").set("type", t).set("mix", 0.5 if b.get("role") == "echo2" else float(b.get("mix", 1.0))))
        snap.children.append(chain)
    root.children = [t3k.Node("Other"), snap]
    return t3k.dump_preset(root)


def face(d):
    out = {{"fullRig": "full_rig", "type": "kind"}.get(q, q): v for q, v in {"body": "", "ink": "", **d}.items() if q not in ("look", "image")}
    return json.loads(json.dumps(out))


def ccs(ms):
    return [list(m[1:]) for m in ms]


def turn_cases(r):
    f = Files()
    tails = {int(k): v for k, v in TAILS.items()}
    old = (qr.load_tail_map, qr.rig_host.RIGD)
    qr.load_tail_map, qr.rig_host.RIGD = (lambda: tails), True
    out = {"rigs": [{"name": f"{s}.json", "text": json.dumps(x)} for s, x in rigs().items()], "csv": sheet(CSV), "head": sheet(HEAD), "tails": json.dumps(TAILS), "faces": [], "messages": [], "absent": [], "turns": [], "defaults": []}
    for rig in t3k.load_rigs():
        pc, raw = rig["pc"], json.loads(json.dumps(rig))
        for side in ("left", "right"):
            for i, b in enumerate(raw.get(side, [])):
                out["faces"].append({"pc": pc, "right": side == "right", "at": i, "want": face(gear.describe({"role": b["role"], "label": "Nameless", "_block": b}, raw))})
        for scene in (0, 1):
            if "fx" in raw:
                for role in ("lead", "double", "mod", "delay", "reverb"):
                    out["faces"].append({"pc": pc, "role": role, "lead": bool(scene), "want": face(gear.fx_pedal(role, {"scene": fx.scenes(raw["fx"])[scene], "lead": bool(scene)}, raw))})
        for knob in kb.KNOBS:
            if kb.value(raw, knob) is None:
                out["absent"] += [{"pc": pc, "knob": knob, "channel": ch, "tail": ccs(turns.tail_messages(raw, knob, ch))} for ch in (0, 1)]
                continue
            for ch in (0, 1, 2, 3):
                on = {q: r.random() < .5 for q in ("lead", "delay", "mod")}
                v = r.choice((-9.0, .4, .05, 300.0, 5000.0))
                out["messages"].append({"pc": pc, "knob": knob, "v": v, "channel": ch, "lead": on["lead"], "delay": on["delay"], "mod": on["mod"], "cc": ccs(turns.cc_messages(raw, knob, ch if ch < 3 else 0, on)),
                                        "preview": ccs(turns.preview_messages(raw, knob, v, ch if ch < 3 else 0, state=on)), "tail": ccs(turns.tail_messages(raw, knob, ch)), "all": ccs(turns.fx_messages(raw, on))})
    for k in range(110):
        f.csv.write_text(sheet(CSV))
        stem = r.choice(("01-alpha", "02-beta", "02-beta", "03-gamma", "04-delta", "nope"))
        if stem == "nope" and k % 3:
            stem = "02-beta"
        if k % 13 == 5:
            stem = "02-beta"
        name = {"nope": "Beta Room"}.get(stem) or rigs()[stem]["name"]
        path = t3k.PRESETS / f"{t3k.preset_id(name)}.t3kpreset"
        path.write_bytes(live_file(name, wrong=k % 13 == 5))
        have = [q for q in kb.KNOBS if kb.value(next((x for x in t3k.load_rigs() if t3k.rig_stem(x) == stem), {"left": []}), q) is not None] if stem != "nope" else ["delay.mix"]
        op = r.choice(("set", "set", "reset", "apply"))
        names = r.sample(have, r.randint(1, min(3, len(have)))) if op != "set" else [r.choice(have if r.random() < .9 else list(kb.KNOBS))]
        if op == "reset" and r.random() < .1:
            names.append("room.mix" if "room.mix" not in have else "delay.db")
        if k % 13 == 5:  # the file has another kind of block where the echo should be
            op, names = r.choice(("set", "apply")), ["delay.mix"]
        v = r.choice((.1, .31, 0, 1.0, -12.0, 450, 6500.0, 99999))
        case = {"op": op, "stem": stem, "names": names, "v": v, "live": path.read_bytes().hex(), "cells": [{"col": kb.column(q), "text": kb.read_cell(stem, kb.column(q))} for q in names]}
        try:
            if op == "set":
                _, moved = turns.set_knob(stem, names[0], v)
                moved = {names[0]: moved}
            else:
                _, moved = turns.reset_knobs(stem, names) if op == "reset" else turns.apply_knobs(stem, names)
            case["moved"] = [{"knob": q, "at": [[int(s == "right"), i] for s, i in m]} for q, m in moved.items()]
        except StopIteration:
            case["error"] = f"no preset {stem}"
        except FileNotFoundError:
            case["error"] = f"no preset {stem}"
        except ValueError as e:
            case["error"] = str(e).removeprefix(f"{path.name}: ")
        case["csv"] = "" if f.csv.read_text() == sheet(CSV) else f.csv.read_text()
        case["after"] = "" if path.read_bytes().hex() == case["live"] else path.read_bytes().hex()
        out["turns"].append(case)
    f.csv.write_text(sheet(CSV))
    for stem in rigs():
        out["defaults"].append({"stem": stem, "want": [{"knob": q, "v": v} for q, v in kb.defaults(stem, head=kb.rows(sheet(HEAD))).items()]})
    qr.load_tail_map, qr.rig_host.RIGD = old
    return out


class Marker:
    """The file that says A plays."""

    def __init__(self, log):
        self.log, self.parent = log, types.SimpleNamespace(mkdir=lambda **k: None)

    def write_text(self, text):
        self.log.append(f"mark {json.loads(text)['stem']}")

    def unlink(self, missing_ok=False):
        self.log.append("clear")


def tone_jobs(r):
    """ToneBridge's worker, one job at a time. The build is faked (golden/presets has it): a file is the resolved preset's JSON."""
    import screens
    screens.app()
    f = Files()
    log = []
    tails = {int(k): v for k, v in TAILS.items()}
    keep = (tone_bridge.threading, tone_bridge.ab_marker, tone_bridge.history.record, qr.load_tail_map, qr.rig_host.RIGD, t3k.atomic_write)
    tone_bridge.threading = types.SimpleNamespace(Lock=threading.Lock, Condition=threading.Condition, Thread=lambda **k: types.SimpleNamespace(start=lambda: None, join=lambda s: None))
    tone_bridge.ab_marker = lambda: Marker(log)
    tone_bridge.history.record = lambda kind, title, paths, **k: log.append("keep " + json.dumps({"title": title, "stem": k["stem"], "word": k["word"], "pc": k["pc"], "cells": [{q: c[q] for q in ("col", "text")} for c in k["cells"]], "diff": k["diff"]})) or "e1"
    qr.load_tail_map = lambda: tails

    def write(path, data):
        path = Path(path)
        path.write_bytes(data)
        log.append("write" if path == f.csv else f"live {names.get(path.name, path.name)}")
    t3k.atomic_write = write
    names = {f"{t3k.preset_id(x['name'])}.t3kpreset": x["name"] for x in t3k.load_rigs()}

    def build(stem, text=None):
        text = f.csv.read_text() if text is None else text
        s = t3k.tone_sheet(text=text)
        by = {x["name"]: x for x in t3k.load_rigs(s)}
        return {n: {"bytes": json.dumps(by[n], sort_keys=True).encode(), "stages": [], "rig": by[n]} for n in t3k.affected(stem, s)}
    core = tone_bridge.ToneCore()
    core.build = build
    seen = {}
    put = core.put_live

    def put_live(built):
        seen["built"] = [{"name": n, "there": (t3k.PRESETS / f"{t3k.preset_id(n)}.t3kpreset").exists(), "changed": not (q := t3k.PRESETS / f"{t3k.preset_id(n)}.t3kpreset").exists() or q.read_bytes() != b["bytes"]} for n, b in built.items()]
        return put(built)
    core.put_live = put_live
    words = [w for w, _, _ in tone_bridge.vocab()]
    out = {"rigs": [{"name": f"{s}.json", "text": json.dumps(x)} for s, x in rigs().items()], "csv": sheet(CSV), "head": sheet(HEAD), "vocab": VOCAB, "tails": json.dumps(TAILS), "jobs": [], "lists": []}
    g = tone_bridge.ToneBridge(core=core, on_rig=lambda rig: log.append(f"show {t3k.rig_stem(rig)}"))
    port, loaded = [None], [True]
    g.port = lambda: port[0]
    g._send = lambda p, ev: log.append("send " + json.dumps([[e[0], *e[1:]] for e in ev], separators=(",", ":")))
    g._wait_loaded = lambda mark: log.append("wait") or loaded[0]
    for n in ("Alpha Heavy", "Beta Room", "Delta Clean"):  # the harmony voice and Gamma aren't built yet
        (t3k.PRESETS / f"{t3k.preset_id(n)}.t3kpreset").write_bytes(json.dumps(next(x for x in t3k.load_rigs() if x["name"] == n), sort_keys=True).encode())
    kinds = ("word",) * 9 + ("ab",) * 4 + ("reset",) * 2 + ("replay",) * 2
    for k in range(150):
        kind, stem = r.choice(kinds), r.choice([*rigs(), "01-alpha", "02-beta"])
        rig = rigs()[stem]
        port[0], loaded[0], qr.rig_host.RIGD = r.choice(("p", "p", "p", None)), r.random() < .85, r.random() < .8
        log.clear()
        seen.clear()
        case = {"kind": kind, "stem": stem, "port": bool(port[0]), "loaded": loaded[0], "rigd": qr.rig_host.RIGD, "name": r.choice((rig["name"], "")), "channel": r.choice((0, 1)), "toggles": r.choice(([], [22], [28, 26]))}
        p = {"stem": stem, "name": case["name"], "channel": case["channel"], "toggles": case["toggles"], "pc": rig["pc"] if r.random() < .92 else None}
        on = {q: r.random() < .5 for q in ("lead", "delay", "mod")} if r.random() < .8 else None
        if on:
            p["fx"] = on
            case["fx"] = on
        case["pc"] = p["pc"]
        if kind == "word":
            case["word"] = r.choice([*words, *["wide open"] * 4] if r.random() < .95 else ["louder please"])
            do = lambda: g._do_word(p, case["word"], 0.0)  # noqa: E731, B023
        elif kind == "ab":
            case["word"] = r.choice("ab") if stem in g._base else "b"
            do = lambda: g._do_ab(stem, case["word"], p, 0.0)  # noqa: E731, B023
        elif kind == "reset":
            do = lambda: g._do_reset(p, 0.0)  # noqa: E731, B023
        else:
            do = lambda: g._do_replay(p, 0.0)  # noqa: E731, B023
        try:
            res = do()
            case["want"] = {"word": res["word"], "how": res.get("how", ""), "notes": res.get("notes", []), "say": res.get("say", ""), "diff": [x["text"] for x in res.get("diff", [])], "shape": res.get("shape", []), "error": ""}
        except Exception as e:  # noqa: BLE001 - as _work does
            case["want"] = {"word": "", "how": "", "notes": [], "say": "", "diff": [], "shape": [], "error": tone_bridge.plain_error(e)}
        case["built"], case["did"], case["csv"], case["base"] = seen.get("built", []), list(log), f.csv.read_text() if "write" in log else "", stem in g._base
        out["jobs"].append(case)
        if k % 25 == 7:
            base = g._base.get(stem)
            rows = core.words(stem)
            out["lists"].append({"stem": stem, "csv": f.csv.read_text(), "base": [{"col": c, "text": t or ""} for c, t in base.items()] if base else None, "shipped": core.current(stem) == core.shipped(stem), "shape": core.shape(stem, base),
                                 "words": [{**w, "to": [{"col": c, "at": a} for c, a in w["to"].items()]} for w in rows]})
    tone_bridge.threading, tone_bridge.ab_marker, tone_bridge.history.record, qr.load_tail_map, qr.rig_host.RIGD, t3k.atomic_write = keep
    return out


def suggest_jobs(r):
    """suggest.start's command and files, status, latest and cancel, with no process started."""
    import studio
    from guitarmood import suggest
    suggest.ROOT = Path(tempfile.mkdtemp(prefix="suggest-golden-")) / "jobs"
    suggest.REPO, suggest.MODEL = "/repo", "some-model"
    clock, there, alive, ran, killed = [1000.25], [True], [False], [], []
    suggest.time = types.SimpleNamespace(strftime=lambda f: f"20260131-{len(ran):06d}-", time=lambda: clock[0])
    suggest.shutil = types.SimpleNamespace(which=lambda n: there[0])
    suggest.subprocess = types.SimpleNamespace(DEVNULL=None, Popen=lambda cmd, **k: ran.append(cmd) or types.SimpleNamespace(pid=4000 + len(ran)))
    suggest.os = types.SimpleNamespace(killpg=lambda pid, s: killed.append(pid))
    suggest.vibe._alive = lambda pid: alive[0]
    songs = [{"id": "alpha-song", "title": "Alpha Song", "artist": "The Makers", "seconds": 245.04, "record": "/songs/alpha.flac", "sections": [{"name": "Alpha solo", "first_note": 61.55, "end": 92.0}, {"name": "Alpha riff", "first_note": 0.0, "end": 9.96}]},
             {"id": "x", "title": "Größe {1}", "artist": "", "seconds": 59.97, "record": "/songs/x.flac", "sections": []}]
    studio.song = lambda i: next({**s, "duration": s["seconds"]} for s in songs if s["id"] == i)
    studio.sections_of = lambda i: [{**x, "cue": 0.0} for s in songs if s["id"] == i for x in s["sections"]]
    out = {"songs": songs, "places": {"jobs": str(suggest.ROOT), "repo": "/repo", "model": "some-model"}, "starts": [], "folders": [], "listed": [], "latest": []}
    parts = ("the solo", '  the "unison",\n part 1 ', "", "  ", "Größe É 12", "a very long name for a part that goes on and on and on", "***")
    for i, (s, part) in enumerate([(s, p) for s in songs for p in parts] + [(songs[0], "no claude")]):
        there[0] = part != "no claude"
        case = {"song": s["id"], "part": part, "at": f"20260131-{len(ran):06d}", "there": there[0], "pid": 4001 + len(ran), "created": clock[0]}
        try:
            alive[0] = True
            st = suggest.start(s["id"], part)
            d = suggest.ROOT / st["id"]
            case.update(id=st["id"], args=ran[-1], job=(d / "job.json").read_text())
            body = r.choice(bodies := (None, '{"first_note": 1, "end": 2}', "not json", '{"first_note": 5, "end": 2}'))
            events = r.choice(logs := ("", '{"type": "result", "result": "see {\\"first_note\\": 3, \\"end\\": 4}"}\n', '{"type":"assistant"}\n{"type":"result"}\n', '{"type":"result","result":"{\\"first_note\\": 3, \\"end\\": 4}"}\n{"type":"result", broken\n'))
            err = r.choice((None, "", "boom\n"))
            for name, text in (("result.json", body), ("events.jsonl", events), ("stderr.log", err)):
                (d / name).unlink(missing_ok=True)
                if text is not None:
                    (d / name).write_text(text)
            for alive[0] in (True, False):
                clock[0] += r.choice((.25, 1.5, 61.5))
                st = suggest.status(d.name)
                job = (d / "job.json").read_text()
                killed.clear()
                if r.random() < .5:
                    suggest.cancel(d.name)
                    cancel = {"stop": killed[0] if killed else None, "job": (d / "job.json").read_text()}
                else:
                    cancel = None
                out["folders"].append({"folder": {"job": job, "result": body, "events": events, "stderr": err, "alive": alive[0]}, "now": clock[0], "cancel": cancel, "want": {k: st[k] for k in ("id", "song", "part", "state", "result", "error", "elapsed")}})
        except (ValueError, RuntimeError) as e:
            case["error"] = str(e)
        out["starts"].append(case)
    d, alive[0] = max(suggest.ROOT.iterdir()), False
    for body in bodies:
        for events in (None, *logs):
            for err in (None, "", "boom\n"):
                for name, text in (("result.json", body), ("events.jsonl", events), ("stderr.log", err)):
                    (d / name).unlink(missing_ok=True)
                    if text is not None:
                        (d / name).write_text(text)
                st = suggest.status(d.name)
                out["folders"].append({"folder": {"job": (d / "job.json").read_text(), "result": body, "events": events, "stderr": err, "alive": False}, "now": clock[0], "cancel": None, "want": {k: st[k] for k in ("id", "song", "part", "state", "result", "error", "elapsed")}})
    for d in sorted(suggest.ROOT.iterdir()):
        out["listed"].append({"id": d.name, "job": (d / "job.json").read_text()})
    r.shuffle(out["listed"])
    out["latest"] = [{"name": s, "want": (suggest.latest(s) or {}).get("id")} for s in ("alpha-song", "x", "nope")]
    return json.loads(json.dumps(out).replace(str(suggest.ROOT), "/jobs"))


def capture_cases(r):
    out = []
    for k in range(70):
        dump = []
        for i in range(r.randint(0, 4)):
            props = {"node.description": r.choice(("Mic", "Mic", "Other")), "media.class": r.choice(("Audio/Source", "Audio/Source", "Audio/Sink"))}
            ps = [{q: v for q, v in {"mute": r.choice((True, False)), "volume": r.choice((1.0, .3)), "channelVolumes": [r.choice((.05, .5, 1.0, 0)) for _ in range(r.randint(0, 3))]}.items() if r.random() < .6} for _ in range(r.randint(0, 3))]
            info = {"props": props, "params": {"Props": ps}} if r.random() < .8 else {"props": props} if r.random() < .5 else None if r.random() < .5 else {"props": None}
            dump.append({"id": 30 + i, "type": r.choice(("PipeWire:Interface:Node",) * 4 + ("PipeWire:Interface:Port",)), "info": info})
        out.append({"dump": json.dumps(dump), "want": doctor.capture_state(dump, "Mic")})
    return out


# ---------------------------------------------------------------- GIG, end to end
class Judge(QObject):
    """The live judge's side: verdicts made up beforehand, each sent once its note is 0.15 s past, and the rest missed at the end."""
    noteJudged = Signal("QVariantMap")
    passEnded = Signal("QVariantMap")
    listening = True

    def __init__(self, sim):
        super().__init__()
        self.sim, self.left = sim, []

    def hold(self, on):
        pass

    def due(self, pos):
        while self.left and self.left[0]["t"] + .15 <= pos:
            self.say(self.left.pop(0))

    def say(self, e, miss=False):
        e = dict(e, verdict="miss") if miss else e
        self.got.append(e["verdict"])
        self.noteJudged.emit(e)

    def finishPass(self):
        while self.left:
            self.say(self.left.pop(0), True)
        n = {v: self.got.count(v) for v in ("hit", "early", "late", "wrong", "miss")}
        self.passEnded.emit({**n, "accuracy_pct": round(100 * (len(self.got) - n["miss"] - n["wrong"]) / max(1, len(self.got)), 1), "notes": len(self.got)})


class Stop:
    """The watcher's event: each call of its loop goes round once."""

    def __init__(self):
        self.on, self.turn = False, False

    def set(self):
        self.on = True

    def clear(self):
        self.on = False

    def wait(self, s):
        go, self.turn = self.turn and not self.on, False
        return not go


TICK = 0.05


def gig_songs(r):
    """The real GIG and highway over a made-up song, tick by tick: a fake clock, a player that only keeps time, and a made-up player."""
    import screens
    screens.app()
    notes, t = [], 1.5
    for i in range(110):
        t += r.choice((.125, .25, .25, .5))
        notes.append({"id": f"n{i}", "t": round(t, 3), "d": .1, "string": r.randint(1, 6), "fret": r.randint(0, 12), "midi": r.randint(40, 76)})
    score = [{"t0": 2.0 * i, "t1": 2.0 * (i + 1), "beats": 4} for i in range(20)]
    files = {"seconds": 60.0, "notes": notes, "score": score, "shown": [40, 45, 50, 55, 59, 64], "first": 0, "grid_beats": [], "grid_lines": []}
    sn = {"notes": notes, "shown": files["shown"], "first": 0, "source": "file", "score": {"bars": [{"t0": b["t0"], "t1": b["t1"], "ts": [4, 4]} for b in score]}}
    fake = types.SimpleNamespace
    gig._repo = lambda: (fake(fitting_mode=lambda *a: None, section_notes=lambda *a, **k: json.loads(json.dumps(sn))), None, fake(record_path=lambda s: Path("x.flac"), meta=lambda p: {"duration": 60.0}, backing_path=lambda *a: fake(is_file=lambda: True)),
                         fake(_songs_row=lambda s: {"song": "Made Up", "artist": "Nobody"}, as_recorded=lambda s: {}, song_tuning=lambda s: {"strings": []}, load=lambda s: None))
    gig.song_sound = lambda s: {}
    now = [0.0]
    timers = []

    class Thread:
        def __init__(self, target, args=(), daemon=True, name=""):
            self.target, self.args, self.name = target, args, name

        def start(self):
            if self.name != "gig-watch":
                self.target(*self.args)
            else:
                timers.append({"at": now[0] + .25, "every": .25, "do": self.look})

        def look(self):
            stop.turn = True
            self.target()
            return not stop.on

        def join(self, s=None):
            pass
    stop = Stop()

    class Timer:
        def __init__(self, *a, **k):
            self.ms, self.job, self.fn = 0, None, k.get("timeout")

        def setInterval(self, ms):
            self.ms = ms

        def start(self):
            self.stop()
            self.job = {"at": now[0] + self.ms / 1000, "every": self.ms / 1000, "do": lambda: self.fn() or True}
            timers.append(self.job)

        def stop(self):
            if self.job in timers:
                timers.remove(self.job)

        @staticmethod
        def singleShot(ms, fn):
            timers.append({"at": now[0] + ms / 1000, "every": 0, "do": lambda: fn() and False})
    gig_bridge.threading = fake(Thread=Thread, Lock=threading.Lock, Event=lambda: stop, current_thread=threading.current_thread)
    gig_bridge.QTimer, gig_bridge.cues_on = Timer, lambda: True
    gig_bridge.write_grid = lambda view, d: None
    gig.count_in_file = lambda period, d, **k: "count"
    out = {"files": files, "runs": []}
    plans = [{"level": 5, "speed": 100, "good": .93, "acts": {}},
             {"level": 2, "speed": 80, "good": .7, "acts": {150: "pause", 171: "resume", 400: "slower", 460: "slower", 700: "faster"}},
             {"level": 4, "speed": 100, "good": .98, "acts": {30: "pause", 50: "resume", 250: "restart", 505: "pause", 520: "resume"}},
             {"level": 5, "speed": 100, "good": 1.0, "acts": {}, "same": 0}]
    store = None
    for plan in plans:
        now[0] = 100.0
        timers.clear()
        stop.__init__()
        if "same" not in plan:
            store = Path(tempfile.mkdtemp(prefix="gig-golden-"))
            (store / "records.json").write_text(json.dumps({"version": 1, "records": {}, "runs": [], "prefs": {}}))
        else:
            store = first  # the first run's records: a second time through the same song
        first = store if plan is plans[0] else first if plan is not plans[0] else None
        log, judge = [], Judge(None)
        hw = highway_bridge.Highway(load=lambda: {}, store=store / "highway.json")
        g = gig_bridge.Gig(live=judge, highway=hw, store=store, songs_loader=lambda rec, pct: [{"id": "made-up", "title": "Made Up", "artist": "Nobody", "tab": "file"}], clock=lambda: now[0], play_sound=lambda n: log.append(f"cue {n}"),
                           count_sound=lambda d, n: log.append("count"), player_factory=lambda view, speed: gig_bridge.ClockPlayer(view["section"]["end"], speed, clock=lambda: now[0]))
        g._level, g._speed = plan["level"], plan["speed"]
        verdicts = [r.choice(("early", "late")) if r.random() < .15 else "hit" if r.random() < plan["good"] else r.choice(("wrong", "miss")) for _ in notes]

        def arm():
            judge.left = [{"id": q["id"], "t": q["t"], "verdict": v} for q, v in zip(hw.view["notes"], verdicts, strict=False) if q["req"]]  # noqa: B023
            judge.got = []  # noqa: B023
        g.setShown(True)
        g.start()
        screens.app().processEvents()
        arm()
        seen, ticks = None, []
        for i in range(2000):
            act = plan["acts"].get(i)
            if act:
                {"pause": g.pause, "resume": g.resume, "slower": lambda: g.nudgeSpeed(-1), "faster": lambda: g.nudgeSpeed(1), "restart": g.restart}[act]()
                screens.app().processEvents()
                if act == "restart":
                    arm()
            now[0] = round(100.0 + (i + 1) * TICK, 6)
            for job in [j for j in timers if j["at"] <= now[0] + 1e-9]:
                if job not in timers:
                    continue
                again = job["do"]()
                if again and job["every"] and job in timers:
                    job["at"] += job["every"]
                elif job in timers:
                    timers.remove(job)
            pos = g._player.position() if g._player is not None else None
            if g._phase == "playing" and pos is not None:
                judge.due(pos)
            screens.app().processEvents()
            s = g._state()
            u, res = s["run"], s["result"]
            state = {"phase": s["phase"], "status": s["status"], "speed": s["speed"], "slowest": s["slowest"], "count": u["count"] if s["phase"] == "countin" else 0, "score": u["score"], "score_text": u["scoreText"], "streak": u["streak"], "mult": u["mult"], "best": u["bestStreak"], "next_at": u["nextAt"], "to_next": u["toNext"],
                     "judged": u["judged"], "total": u["total"], "step": u["step"] or None, "run": u["runNo"], "stars": res.get("stars"), "accuracy": res.get("accuracy"), "lines": s["lines"], "new_record": bool(res.get("newRecord")), "first_record": bool(res.get("firstRecord")), "record": (s["record"] or {}).get("score"),
                     "jobs": [s["jobs"].get(str(k), "") for k in range(1, 6)], "did": list(log)}
            log.clear()
            if state != seen:
                changed = {k: v for k, v in state.items() if seen is None or v != seen[k]}
                ticks.append({"i": i, "pos": pos, "now": changed})
                seen = state
            if s["phase"] == "done" and i > max(plan["acts"], default=0):
                break
        out["runs"].append({"level": plan["level"], "speed": plan["speed"], "again": "same" in plan, "verdicts": verdicts, "acts": [{"at": k, "act": v} for k, v in plan["acts"].items()], "ticks": i + 1, "seen": ticks})
    return out
