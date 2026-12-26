"""Golden data for the pedal's part of the Blood port: cases.json, today's answers from lib/fcb1010.py, rig.py, whammy.py,
guitars.py, history.py and rig_host.py. FORMAT is what golden.blood decodes. Every input is made up here except the board
itself, which is the repo's. Run it with HOME set to an empty folder, so no file of the owner's is read:

    HOME=/tmp/empty python blood/pedal/golden/make.py [--check]
"""
import copy
import io
import json
import os
import random
import sys
import types
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
os.environ.pop("RIG_HOST", None)
os.environ.pop("RIG_DOWNSHIFT", None)
import guitars  # noqa: E402
import history  # noqa: E402
import qtractor_rig  # noqa: E402
import tone3000  # noqa: E402
import whammy  # noqa: E402
from fcb_router import address, decode  # noqa: E402

R = random.Random(20251225)
PCS = ("pc1", "pc2", "pc3", "pc4", "pc5")
CHANNELS = (*PCS, "cc1", "cc2", "expA", "expB", "note")


RIGS = tone3000.load_rigs()  # read once: it takes a while, and the checks ask for it for every song
tone3000.load_rigs = lambda *_: RIGS


def rig_module(edits=()):
    src = (REPO / "rig.py").read_text()
    for old, new in edits:
        assert old in src, old
        src = src.replace(old, new)
    m = types.ModuleType("rig_case")
    m.__file__ = str(REPO / "rig.py")
    exec(compile(src, "rig.py", "exec"), m.__dict__)
    return m


# ---- the pedal's configuration as bytes: 28 a preset, then 19
FIELDS = [f"{pc}_{k}" for pc in PCS for k in ("enabled", "program")] + \
    [f"{cc}_{k}" for cc in ("cc1", "cc2") for k in ("enabled", "controller", "value")] + ["switch1_enabled", "switch2_enabled"] + \
    [f"{e}_{k}" for e in ("expA", "expB") for k in ("enabled", "controller", "min", "max")] + ["note_enabled", "note_value"]
GLOBALS = [f"{c}_midi_channel" for c in CHANNELS] + ["direct_select", "running_status", "merge", "switch1", "switch2",
                                                      "expA_calibration_min", "expA_calibration_max",
                                                      "expB_calibration_min", "expB_calibration_max"]
BOOLS = {"direct_select", "running_status", "merge", "switch1", "switch2"}


def slots(f):
    return [(p, k) for p in f.preset for k in FIELDS] + [(f, k) for k in GLOBALS]


def flat(f):
    return bytes(int(getattr(o, k)) for o, k in slots(f)).hex()


def put(f, at, value):
    o, k = slots(f)[at]
    setattr(o, k, bool(value) if k.endswith("_enabled") or k in BOOLS else value)


def sysex(lib):
    encode, read = [], []
    for case in range(12):
        f = lib()
        for at in range(len(slots(f))) if case else ():
            put(f, at, R.randrange(128))
        for at, (o, k) in enumerate(slots(f)) if case else ():
            if isinstance(getattr(o, k), bool):
                setattr(o, k, R.random() < 0.5)
        encode.append({"config": flat(f), "dump": bytes(f.get_raw_sysex()).hex()})
    head = [240, 0, 32, 50, 1, 12, 15]
    for case in range(12):
        data = head + [R.randrange(128 if case % 2 else 256) for _ in range(2344)] + [247]
        if case >= 6:  # not a dump: a wrong header byte, a wrong end, a wrong length
            [lambda: data.__setitem__(case - 6, 1 if data[case - 6] != 1 else 2), lambda: data.__setitem__(-1, 0), lambda: data.pop(9)][
                0 if case < 10 else case - 9]()
        f = lib()
        ok = f.parse_sysex(data)
        read.append({"dump": bytes(data).hex(), "config": flat(f) if ok else None})
    return {"encode": encode, "read": read}


# ---- the board
def facts(rigs):
    return [{"pc": r["pc"], "bank": r.get("bank"), "name": r["name"], "scene": r.get("scene"), "instance": r.get("instance"),
             "vibe": "vibe" in r} for r in rigs]


def after_pcs():
    out = []
    vibe, clean, tails, hicut = (qtractor_rig.vibe_settings(), qtractor_rig.clean_chorus_settings(), qtractor_rig.load_tail_map(),
                                 qtractor_rig.hicut_settings())
    ccs = lambda pairs: [{"cc": c, "value": v} for c, v in pairs]
    for pc in range(40):
        for ch in range(3):
            tail = qtractor_rig.tail_ccs(ch, pc, tails)
            row = {"ch": ch, "pc": pc, "song": ccs(qtractor_rig.vibe_ccs(pc, vibe)) if ch == 0 else [],
                   "tail_ch": tail[0][1] if tail else 0, "tails": ccs(e[2:] for e in tail),
                   "high_cut": ccs(qtractor_rig.hicut_ccs(ch, pc, hicut)),
                   "clean_chorus": ccs(qtractor_rig.clean_chorus_ccs(pc, clean)) if ch == 1 else []}
            out.append(row)
    return out


def attempt(f):
    try:
        f()
        return "ok"
    except AssertionError as e:
        return str(e)


def shown(m):
    out = io.StringIO()
    with redirect_stdout(out):
        m.show()
    return out.getvalue()


def board_case(name, m, scene_banks, drop, rigs):
    f = m.build()
    checks = []
    for base in ("build", "universal"):
        for k in range(160):
            g = getattr(m, base)()
            n = len(slots(g))
            # half of them on a switch of a random bank, some on the globals, all but a few a real change
            at = R.randrange(2800, n) if k % 8 == 0 else R.randrange(80 if k % 2 else 10) * 28 + R.randrange(28)
            value = 1 - int(getattr(*slots(g)[at])) if isinstance(getattr(*slots(g)[at]), bool) else R.randrange(128)
            put(g, at, value)
            checks.append({"universal": base == "universal", "at": at, "value": value,
                           "says": attempt(lambda: m.verify(g, universal=base == "universal"))})
    rows = [{"bank": b, "pc": pc, "row": [f"{s} {cc} {t}" for s, cc, t in m.song_toggles(b, pc)]} for b in range(10) for pc in (0, 3, 4, 10, 12, 27)]
    return {"name": name, "scene_banks": scene_banks, "without_songs_of": drop, "rigs": facts(rigs), "show": shown(m),
            "config": flat(f), "dump": bytes(f.get_raw_sysex()).hex(), "verify": attempt(lambda: m.verify(f)),
            "layout": json.dumps(m.layout()), "checks": checks, "song_rows": rows}


def boards():
    real = RIGS
    out = [board_case("the board", rig_module(), [], None, real)]
    maiden = [(f'    (1, {k}, {k - 1}, "{n}"),\n', "") for k, n in ((1, "Maiden Heavy"), (2, "Maiden Clean"), (3, "Maiden Acoustic"))]
    out.append(board_case("Maiden as a scene bank", rig_module([("SCENE_BANK_NUMBERS = set()", "SCENE_BANK_NUMBERS = {1}"), *maiden]), [1], 1, real))
    m = rig_module()
    bare = [{k: v for k, v in r.items() if k != "vibe"} if r["pc"] == 27 else r for r in real]
    m.load_rigs = lambda: bare
    out.append(board_case("a song without its vibe", m, [], None, bare))
    return out


# ---- the whammy
def whammy_cases():
    out = []
    ev = lambda es: [[e[2], e[3]] if e[0] == "cc" else [e[2]] for e in es]
    for case in range(13):
        w = whammy.Whammy(R.random() < 0.8, R.choice((-24.0, -24.0, -12.0, -5.0)))
        ops, now = [], R.uniform(0, 100)
        start = {"mode": w.mode, "dive": w.dive}
        raw = 127
        for _ in range(80):
            now += R.choice((0.004, 0.004, 0.004, 0.0107, R.uniform(0, 0.2)))
            kind = R.choices(("tick", "pedal", "arm", "mode", "dive", "rest"), (60, 34, 2, 1, 2, 1))[0]
            x = 0.0
            if kind == "tick":
                got = w.tick(now)
            elif kind == "pedal":
                raw = max(0, min(127, raw + R.randint(-25, 22)))
                x, got = float(raw), w.pedal(raw, now)
            elif kind == "arm":
                got = w.toggle_arm(now)
            elif kind == "mode":
                x = float(R.random() < 0.8)
                got = w.set_mode(x)
            elif kind == "dive":
                x = R.choice((-24.0, -12.0, -7.0))
                got = w.set_dive(x, now)
            else:
                got = w.rest()
            ops.append({"op": kind, "x": x, "now": now, "events": ev(got), "cur": w.cur, "target": w.target, "gliding": w.gliding})
        out.append({**start, "ops": ops})
    return {"runs": out, "shift": [{"dive": d, "st": [whammy.shift_for(r, d) for r in range(128)]} for d in (-24.0, -12.0, -5.0)],
            "bend": [{"st": s, "bend": whammy.pitchbend(s), "back": whammy.st_from_pitchbend(whammy.pitchbend(s))}
                     for s in [-30.0, -24.0, 0.0, 24.0, 31.0] + [R.uniform(-25, 25) for _ in range(200)]]}


# ---- guitars
def match_in():
    if R.random() < 0.1:
        return None
    m = {}
    if R.random() < 0.9:
        m["gain_db"] = R.choice((R.uniform(-22, 22), R.randint(-400, 400) / 20, 0.0))
    if R.random() < 0.9:
        m["eq_db"] = [R.choice((R.uniform(-8, 8), R.randint(-130, 130) / 20, 0.04, 0.0)) for _ in range(6 if R.random() < 0.95 else 5)]
    return m


def gate_in():
    return R.choice((None, {}, {"floor_db": -70.0}, {"threshold_db": R.uniform(-100, -20), "floor_db": -80.0, "at": "2026-01-01"},
                     {"threshold_db": R.randint(-1900, -700) / 20}))


def strip_none(d):
    return {k: v for k, v in d.items() if v is not None}


def guitar_in(k):
    voices = [strip_none({"id": f"v{n}", "name": f"Voice {n}", "setting": R.choice((None, "", "bridge")), "match": match_in(),
                          "gate": gate_in(), "calibration": R.choice((None, "", "take 1"))}) for n in range(R.choice((0, 0, 2, 3)))]
    return strip_none({"id": f"g{k}", "name": f"Guitar {k}", "voice": R.choice((None, "v0", "v1", "gone")), "voices": voices,
                       "match": match_in(), "setting": R.choice((None, "neck")), "gate": gate_in(),
                       "calibration": R.choice((None, "take 0")), "exp_a": R.choice((None, "wah", "whammy", "other")),
                       "aliases": {f"old{k}": "v1"} if k % 5 == 0 else {}})


def guitar_cases():
    out = []
    for k in range(150):
        g = guitar_in(k)
        case = {"guitar": copy.deepcopy(g), "bands": None}
        try:
            r = guitars.resolve(copy.deepcopy(g))
            case |= {"resolved": strip_none({x: r.get(x) for x in ("id", "voice", "match", "setting", "gate", "calibration")}),
                     "ccs": [list(c) for c in guitars.input_ccs(r)], "threshold": guitars.gate_threshold(r),
                     "quantized": guitars.quantized(r["match"]), "whammy": guitars.exp_a(r) == "whammy", "summary": guitars.summary(r)}
        except ValueError as e:
            case["bands"] = int(str(e).split()[-1])
        out.append(case)
    names = ["Boden N2.7", "  JP70!! ", "", "---", "Émile's Kelvin \u212a \u0130x", "x" * 60, "a" * 47 + " bc", "ギター", "Two  -- words_3"]
    all_ = [guitar_in(k) for k in range(12)]
    guitars.load_all = lambda: [{"id": i} for i in ("jp70", "jp70-2", "guitar")]
    ids = [{"name": n, "slug": guitars.slug(n), "new_id": guitars.new_id(n)} for n in names + ["JP70", "guitar"]]
    guitars.load_all = lambda: all_
    return {"cases": out, "names": ids, "taken": ["jp70", "jp70-2", "guitar"], "all": all_,
            "aliases": [{"id": i, "hit": list(guitars.alias(i) or [])} for i in ("old0", "old5", "old10", "old1", "g0")],
            "gate_from_cc": [guitars.gate_from_cc(c) for c in range(128)],
            "gates": [{"db": d, "for": guitars.gate_for(d), "cc": guitars.gate_cc(d)} for d in [R.uniform(-110, 5) for _ in range(200)] + [-90.25, -66.0, -46.0]]}


# ---- titles
def title_cases(m):
    def quoted(x):
        return '"' + x.replace('"', '""') + '"' if any(c in x for c in ',"\n') or R.random() < 0.2 else x
    names = [s[3] for s in m.SONGS]
    rows = [["song", "artist", "preset", "record_st", "tip"]]
    for k in range(70):
        rows.append([f"Song {k % 60}" + R.choice(("", " (Live)", ", Part 2", ' "Loud"')), R.choice(("", f"Band {k % 7}", f"The Band {k % 7}")),
                     R.choice(("", " ")) + R.choice(names + ["Not on the board"]).upper() if k % 9 == 0 else R.choice(names),
                     R.choice(("", "0", "-1", " +2 ", "-12")), R.choice(("", "Palm mute, then let it ring", "Line one\nline two"))])
    csv_text = "\n".join(",".join(quoted(c) for c in r) for r in rows) + "\n\n" + "Short,Band 1\n"
    folder = Path(os.environ["HOME"]) / "golden-rigs"
    (folder / "rigs" / "albums").mkdir(parents=True, exist_ok=True)
    (folder / "rigs" / "songs.csv").write_text(csv_text)
    albums = {n: {"artist": f"Band {20 + k // 3}", "album": f"Album {k // 2}"} for k, n in enumerate(names + ["Elsewhere"])}
    (folder / "rigs" / "albums" / "index.json").write_text(json.dumps(albums))
    m.__file__, m.SONGS_CSV = str(folder / "rig.py"), folder / "rigs" / "songs.csv"
    asks = [(R.choice((f"Song {R.randrange(64)}", f"the SONG {R.randrange(60)} - Remastered", f"Song {R.randrange(60)} [Live] (x)", "New")),
             R.choice(("", f"Band {R.randrange(8)}", f"Band {R.randrange(18, 34)} - Topic", f"Band {R.randrange(18, 34)}")),
             R.choice(("", f"Album {R.randrange(20)}", f"The Album {R.randrange(20)} (Deluxe)"))) for _ in range(400)]
    keys = ["The Song - Live", "A (b) c [d", "(a)(b) x", "Song (unclosed\n) y", "Rock-n-Roll", "a -b", "a - b - c", " the  the x", "The", "the ",
            "Ünder\u00a0-\u00a0x", "\u212aelvin \u0130", "[x] y", "- x", " - x", "a \t(b\u2003c)", "AC/DC: T.N.T.", "((a) b)"]
    return {"csv": csv_text, "albums": [{"name": n, **a} for n, a in albums.items()], "recipes": m.recipes(),
            "keys": [{"text": k, "key": m._norm(k)} for k in keys],
            "asks": [{"title": t, "artist": a, "album": b, "sound": m.suggest_sound(t, a, b)} for t, a, b in asks]}


# ---- history and host
def undo_cases():
    out = []
    for _ in range(200):
        es = []
        for k in range(R.randrange(9)):
            kind = R.choice(("section", "guitar", "tab", "knob", "tone", "tone", "other"))
            e = {"id": f"e{k}", "kind": kind, "title": "t"}
            if kind in ("knob", "tone") and R.random() < 0.6:
                e["cells"] = [{}] * R.randrange(3)
            if R.random() < 0.4:
                e["undone_by"] = "x"
            if R.random() < 0.5:
                e |= {"undoes": "y", "is_undo": R.random() < 0.6}
            es.append(e)
        history.entries = lambda: es
        at = lambda m: None if m is None else next(i for i, e in enumerate(es) if e is m)
        out.append({"entries": [{**e, "cells": len(e.get("cells", []))} for e in es], "undo": at(history.last_undoable()),
                    "redo": at(history.last_redoable())})
    return out


def pw_objects(host):
    """A made-up pw-dump: the rig's nodes and ports among others."""
    out = []
    for n, port in enumerate((host.GUITAR_IN, host.RIG_OUT[0], "other:in")):
        node, _, name = port.partition(":")
        lat = [{"direction": d, "maxQuantum": R.choice((0, 1, 1.5, 2)), "maxRate": R.randrange(300), "maxNs": R.choice((0, R.randrange(3000000)))}
               for d in ("Input", "Output")]
        if R.random() < 0.9:
            out.append({"id": 30 + n, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": node}}})
        params = R.choice(({"Latency": lat},) * 5 + ({}, {"Latency": lat[:1]}))
        out.append({"id": 60 + n, "type": "PipeWire:Interface:Port", "info": {"props": {"node.id": 30 + n, "port.name": name}, "params": params}})
    out.append({"id": 1, "type": "PipeWire:Interface:Core"})
    R.shuffle(out)
    return out


def host_cases():
    out = {"chosen": [], "hosts": [], "shift": []}
    path = Path.home() / "Music/fcb-rig"
    path.mkdir(parents=True, exist_ok=True)
    for env in ("", "rigd", "qtractor", "other"):
        for word in ("", "qtractor\n", " rigd ", "other"):
            if env:
                os.environ["RIG_HOST"] = env
            (path / "host").write_text(word)
            m = types.ModuleType("rig_host_case")
            exec(compile((REPO / "rig_host.py").read_text(), "rig_host.py", "exec"), m.__dict__)
            os.environ.pop("RIG_HOST", None)
            downs = []
            for denv in ("", "rigd", "tone3000"):
                for dword in ("", "rigd\n", "x"):
                    if denv:
                        os.environ["RIG_DOWNSHIFT"] = denv
                    (path / "downshift").write_text(dword)
                    downs.append({"env": denv, "file": dword, "rigd": m.downshift() == "rigd", "shifts": [m.preset_shift(s) for s in range(-14, 3)]})
                    os.environ.pop("RIG_DOWNSHIFT", None)
            out["chosen"].append({"env": env, "file": word, "process": m.PROCESS, "name": m.NAME, "prefix": m.NODE_PREFIX, "guitar_in": m.GUITAR_IN,
                                  "ports": [*m.RIG_OUT, *m.RECORD_PRINT_IN], "downshift": downs})
            if env in ("rigd", "qtractor") and not word:
                loads, trips = [], []
                for _ in range(40):
                    nodes = R.sample(["rigd-front", "rigd-bus", "rigd-heavy", "rigd-clean", "rigd-harmony", "Qtractor", "Qtractor-2", "x"], R.randrange(8))
                    rows = [{"node": n, "bq": R.choice((None, R.random(), R.random()))} for n in nodes]
                    loads.append({"rows": rows, "load": m.load({r["node"]: r for r in rows})})
                    objects, q, rate, on = pw_objects(m), R.choice((0, 64, 128, 256, 512)), R.choice((48000, 48000, 44100)), R.random() < 0.5
                    trip = m.round_trip(objects, q, rate, on)
                    trips.append({"objects": objects, "quantum": q, "rate": rate, "whammy": on,
                                  "trip": trip and [trip[k] for k in ("ms", "capture_ms", "dsp_ms", "playback_ms", "converters_ms")]})
                out["hosts"].append({"host": env, "loads": loads, "trips": trips})
    return out


def rounding():
    xs = [R.randint(-4000, 4000) / 40 for _ in range(300)] + [R.uniform(-30, 30) for _ in range(300)] + [0.05, 0.15, 0.25, 0.35, 2.675, 1.005, -0.05, 0.0]
    return [{"x": x, "one": round(x, 1), "two": round(x, 2), "text": f"{x:+.1f}"} for x in xs]


def build():
    qtractor_rig.load_tail_map = lambda: {0: {"pcs": {pc: [pc % 3] for pc in range(0, 40, 2)}, "convolvers": [0, 1, 2]},
                                          1: {"pcs": {pc: [0, 1] for pc in range(1, 40, 3)}, "convolvers": [0, 1]}}
    m = rig_module()
    addresses = [{"m": list(address(b, s)), "at": [b, s]} for b in range(10) for s in range(1, 11)]
    for ev in [("pc", 15, 100), ("pc", 15, 5), ("pc", 0, 1), ("cc", 15, 101, 1), ("cc", 15, 107, 1), ("cc", 15, 102, 10), ("cc", 0, 102, 1)]:
        addresses.append({"m": list(ev), "at": list(decode(ev) or [])})
    return {"sysex": sysex(m.fcb1010), "boards": boards(), "after": after_pcs(), "universal": flat(m.universal()),
            "universal_dump": bytes(m.verify(m.universal(), universal=True)).hex(), "addresses": addresses,
            "song_toggles": json.dumps([(pc, sw, m.press_messages(cc)) for (pc, sw), (cc, _) in m.SONG_TOGGLES.items()]),
            "whammy": whammy_cases(), "guitars": guitar_cases(), "titles": title_cases(m), "undo": undo_cases(), "host": host_cases(),
            "rounding": rounding()}


if __name__ == "__main__":
    text = json.dumps(build(), ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    path = HERE / "cases.json"
    if "--check" in sys.argv:
        sys.exit(0 if path.read_text() == text else "cases.json isn't what the Python gives today")
    path.write_text(text)
    print(f"wrote {path} ({len(text.encode())} bytes)")
