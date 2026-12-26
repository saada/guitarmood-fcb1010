"""Golden data for the presets part of the Blood port (docs/blood-port.md): what tone3000.py, fx.py and knobs.py
answer today. FORMAT.md describes the files without Python.

    PYTHONPATH=. python blood/golden/presets/make.py [t3kb|sheet|fx|build ...]

Trees, captures and sheets with mistakes are made up here; the presets are rigs/*.json and rigs/tone.csv as committed.
Nothing here reads ~/.config/TONE3000, the catalog or its cache.
"""
import contextlib
import io
import json
import math
import os
import random
import shutil
import struct
import sys
import uuid
import zlib
from pathlib import Path
from types import SimpleNamespace

os.environ["T3K_BUILD_CACHE"] = "0"
os.environ["RIG_DOWNSHIFT"] = "tone3000"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
import fx  # noqa: E402
import knobs  # noqa: E402
import rig as layout  # noqa: E402
import tone3000 as t3k  # noqa: E402


def write(name, data):
    """One case a line, so a diff names the case."""
    parts = []
    for k, v in data.items():
        rows = ",\n".join(json.dumps(x) for x in v) if isinstance(v, list) else json.dumps(v)
        parts.append(f"{json.dumps(k)}: " + (f"[\n{rows}\n]" if isinstance(v, list) else rows))
    text = "{" + ",\n".join(parts) + "}\n"
    (HERE / f"{name}.json").write_text(text)
    print(f"{name}.json: {len(text)} bytes, " + ", ".join(f"{len(v)} {k}" for k, v in data.items() if isinstance(v, (list, dict))))


# ---------------------------------------------------------------- t3kb
def tree(n):
    val = lambda t, v: v.hex() if t == "bin" else v  # noqa: E731
    return [n.type, [[k, t, val(t, v)] for k, (t, v) in n.props.items()], [tree(c) for c in n.children]]


def made_up(rnd, depth):
    n = t3k.Node(rnd.choice(["Block", "Eq", "Params", "", "Größe"]))
    for k in range(rnd.randrange(6)):
        t = rnd.choice(["void", "undef", "int", "int64", "bool", "double", "str", "bin"])
        n.props[f"p{k}é" if rnd.random() < .2 else f"p{k}"] = (t, {
            "void": lambda: None, "undef": lambda: None, "int": lambda: rnd.choice([0, 1, -1, 2**31 - 1, -2**31, rnd.randrange(10**6)]),
            "int64": lambda: rnd.choice([0, -1, 2**63 - 1, -2**63, rnd.randrange(10**15)]), "bool": lambda: rnd.random() < .5,
            "double": lambda: rnd.choice([0.0, -0.0, 0.1, 1e-300, 1e22, 5e-324, 1e16, 1.5e-7, rnd.uniform(-100, 100)]),
            "str": lambda: rnd.choice(["", "amp", "naïve \"q\" \\ \n", "🎸 riff", "x" * rnd.randrange(400)]),
            "bin": lambda: rnd.randbytes(rnd.choice([0, 1, 126, 127, 255, 256, 700]))}[t]())
    if depth:
        n.children = [made_up(rnd, depth - 1) for _ in range(rnd.randrange(4))]
    return n


def bad(data):
    try:
        t3k.load_t3kb(data)
        return False
    except Exception:  # noqa: BLE001 - any refusal counts
        return True


def headers(trees):
    out = []
    for n in trees[:14] + [t3k.Node("T").set("name", "only a name"), t3k.Node("T").set("id", "x")]:
        for dump in (t3k.dump_t3kb, t3k.dump_preset):
            class File:
                stem = "the-file"
                read_bytes = staticmethod(lambda: dump(n))
            out.append([dump(n).hex(), *t3k.preset_header(File)])
    return out


def t3kb():
    rnd = random.Random(1)
    trees = [t3k.Node("Empty")] + [made_up(rnd, k % 4) for k in range(32)]
    for n in trees[1::3]:
        n.set("id", "abc123").set("name", "Made Up")
    wide = t3k.Node("Wide")
    wide.children = [t3k.Node("C").set("i", k) for k in range(300)]
    trees.append(wide)
    cases = [{"tree": tree(n), "t3kb": t3k.dump_t3kb(n).hex(), "preset": t3k.dump_preset(n).hex()} for n in trees]
    # a negative compressed int: only its own bytes, or a count or a size, which then reads as none
    ints = [0, 1, -1, 127, 128, -128, 255, -255, 256, -256, 65535, -65536, 2**31, -(2**31), 2**40 + 3, -(2**55) - 1] + [rnd.randrange(-10**9, 10**9) for _ in range(40)]
    neg = lambda v: t3k.write_cint(-v)  # noqa: E731
    odd = [b"T3KBN\0" + neg(3) + neg(1), b"T3KBN\0" + neg(300) + t3k.write_cint(1) + b"K\0" + neg(2) + b"\0",
           b"T3KBN\0" + t3k.write_cint(2) + b"a\0" + neg(5) + b"b\0" + t3k.write_var(("int", -7)) + b"\0"]
    blobs = [b"", b"\0", b"abc", b"\xff" * 7] + [rnd.randbytes(k) for k in (1, 2, 3, 4, 5, 64, 1000)]
    cut = [t3k.juce_b64encode(b"hello world")[:k] for k in range(3, 19)] + ["5.", "0.", "40.ab", "3.zz!z", "2.abcdefgh"]
    whole = t3k.dump_preset(t3k.Node("T").set("id", "a").set("x", 1.5).set("s", "hey"))
    broken = [whole[:k] for k in range(len(whole))] + [whole + b"\0", b"T3KX" + whole[4:]]
    assert all(bad(b) for b in broken)
    nums = [0.0, -0.0, 0.1, 1.0, 100.0, 1e15, 1e16, 1.5e16, 123456789012345678.0, 1e-4, 1e-5, 1.5e-7, 1e22, 1e100, 1e-100, 5e-324,
            2.675, 0.5, 1.5, 2.5, 1.0005, 999999.5, 999999.4, 1e6, 1234567.0, 0.000123456789, 0.00001234565, 99999.95, 7000.0]
    nums += [rnd.uniform(-60, 60) for _ in range(300)] + [round(rnd.uniform(-60, 60), 4) + .00005 for _ in range(300)]
    nums += [rnd.uniform(1, 10) * 10.0 ** rnd.randrange(-12, 15) for _ in range(300)]
    write("t3kb", {"format": 1, "trees": cases, "broken": [b.hex() for b in broken],
                   "cints": [[v, t3k.write_cint(v).hex()] for v in ints], "odd": [[b.hex(), tree(t3k.load_t3kb(b))] for b in odd],
                   "base64": [[b.hex(), t3k.juce_b64encode(b)] for b in blobs], "decoded": [[c, t3k.juce_b64decode(c).hex()] for c in cut],
                   "headers": headers(trees),
                   "floats": [[x.hex(), struct.pack(">d", x).hex(), repr(x), f"{x:g}"] + [repr(round(x, p)) for p in (0, 1, 2, 3, 4, 6)] + [t3k.format_number(x)] for x in nums]})


# ---------------------------------------------------------------- the sheet
SCRATCH = Path(os.environ.get("GOLDEN_SCRATCH", "/tmp")) / "golden-rigs"
KEEP = {"record", "sources", "notes"}  # prose a build never reads


def crc(text):
    return zlib.crc32(text.encode())


def use(files, csv):
    """tone3000.py and knobs.py on these files instead of rigs/."""
    shutil.rmtree(SCRATCH, ignore_errors=True)
    SCRATCH.mkdir(parents=True)
    for f in files:
        (SCRATCH / f["name"]).write_text(f["text"])
    (SCRATCH / "tone.csv").write_bytes(csv.encode())
    t3k.RIGS, t3k.TONE_CSV = SCRATCH, SCRATCH / "tone.csv"


def board():
    return {"banks": [[b, [cc for _, cc, _ in layout.toggles(b)]] for b in range(10)], "songs": [[b, pc] for b, _, pc, _ in layout.SONGS], "delay_cc": layout.DELAY_CC}


def pitches(params):
    out = []
    for host in ("tone3000", "rigd"):
        os.environ["RIG_DOWNSHIFT"] = host
        p = t3k.file_pitch(params)
        out += [repr(p["pitchEnabled"]), repr(p["pitchSemitones"])]
    os.environ["RIG_DOWNSHIFT"] = "tone3000"
    return " ".join(out)


def sheet_case(name, sets, k, csv, base, edits=(), full=False, turns=(), reach=()):
    text = csv if csv is not None else base
    for key, col, cell in edits:
        text = knobs.cells_text(text, key, {col: cell})
    use(sets[k], text)
    out = {"name": name, "files": k}
    if csv is not None:
        out["csv"] = csv
    if edits:
        out |= {"edits": edits, "edited": crc(text)}
    try:
        sheet = t3k.tone_sheet()
        rigs = t3k.load_rigs(sheet)
    except t3k.ToneError as e:
        return out | {"errors": "ERRORS " + "\n".join(e.errors)}
    keep = (lambda x: x) if full else crc
    out["rigs"] = []
    for r in rigs:
        # dumped before tone_settings, which adds nothing but would show if it did
        dumped = json.dumps(r)
        params = t3k.preset_params(r)
        out["rigs"].append([keep(dumped), keep(json.dumps(t3k.tone_settings(r))), crc(json.dumps(params)), pitches(params), keep(json.dumps(knobs.knobs(r)))])
    if full:
        out["pedal"] = [[pc, [[s["delay"], s["mod"]] for s in p["scenes"]], p.get("boost", False), list(p.get("legacy", {}).values())]
                        for pc, p in fx.pedal_presets(rigs).items()]
    if reach:
        out["reach"] = [[q, "|".join(t3k.affected(q, sheet))] for q in reach]
    if turns:
        out["turns"] = []
        head = knobs.rows(base)
        for stem, knob, v in turns:
            try:
                c = knobs.cell_for(stem, knob, v, sheet)
                cell = f"{c!r} {knobs._text(c)}"
            except (ValueError, t3k.ToneError):
                cell = "none"
            try:
                d = repr(knobs.default(stem, knob, sheet, head))
            except t3k.ToneError:
                d = "None"
            out["turns"].append([stem, knob, v, cell, d])
    return out


def made_rigs():
    """Presets with what rigs/ hardly has now: effects inside TONE3000, voicings, two chains, mistakes waiting to happen."""
    nam = lambda role, **k: {"role": role, "type": "nam", "tone_id": 1, "model_id": 2, "label": f"Made {role}"} | k  # noqa: E731
    ir = lambda role, **k: {"role": role, "type": "ir", "tone_id": 3, "model_id": 4} | k  # noqa: E731
    echo = lambda role="echo", **k: {"role": role, "type": "echo", "delay_ms": 375, "feedback": 0.4, "mix": 0.3} | k  # noqa: E731
    ins = lambda role: {"role": role, "type": "insert"}  # noqa: E731
    rigs = {
        "00-heavy": {"pc": 0, "name": "Made Heavy", "scene": "heavy", "bank": 1, "split_after": 2, "voicing": "single-coil", "song": {"harmony_trim_db": -3.0},
                     "left": [nam("boost", enabled=False), nam("drive"), nam("amp", in_db=2), ir("cab", out_db=1.5), echo(enabled=False), ir("ambience", mix=0.2)],
                     "right": [nam("amp"), ir("cab", eq=[1, 0, 0, 0, 0, 0]), echo(enabled=False), ir("ambience", mix=0.25)],
                     "params": {"chainPanLeft": 0.1, "gateHold": 20}, "levels": {"lufs": -14.5}},
        "01-full": {"pc": 3, "name": "Made Full Rig", "voicing": {"left": "p90"}, "left": [ins("boost"), ins("drive"), nam("amp", out_db=-2.25)]},
        "02-verb": {"pc": 2, "name": "Made Verb", "left": [ins("boost"), ins("drive"), nam("amp"), ir("cab"), {"role": "echo", "type": "echo", "reverb": {"tone_id": 5, "model_id": 6}, "mix": 0.35},
                                                          echo("echo2", wet_db=-90.0, mix=1.0), ir("ambience", mix=0.15)]},
        "03-fx": {"pc": 5, "name": "Made Fx", "instance": "clean", "voicing": "humbucker", "left": [nam("boost"), nam("drive", eq_pre=True, eq=[1.0, 2.0, 0, 0, 0, 0]), nam("amp"), ir("cab")],
                  "fx": {"bpm": 96, "delay": {"type": "tape", "time": ["1/8.", 500], "db": -10}, "reverb": {"db": -14}, "mod": {"mode": "flanger"},
                         "lead": {"level": {"db": 2}, "delay": {"db": -7.5, "type": "bbd"}, "reverb": {"db": 3}}}},
        "04-pair": {"pc": 4, "name": "Made Pair", "left": [ins("boost"), ins("drive"), nam("amp"), ir("cab")],
                    "fx": {"delay": {"time": [420, 560]}, "double": {"mode": "wide"}, "lead": {"mod": {}, "delay": {"feedback": 0.5}}}},
    }
    return [{"name": f"{k}.json", "text": json.dumps(v)} for k, v in rigs.items()]


def sheet():
    rnd = random.Random(2)
    base = (t3k.RIGS / "tone.csv").read_text()
    real = [{"name": f.name, "text": json.dumps({k: v for k, v in json.loads(f.read_text()).items() if k not in KEEP})}
            for f in sorted(t3k.RIGS.glob("*.json"))]
    made = made_rigs()
    sets = [real, made]
    stems = [f["name"][:-5] for f in real]
    tags = [k for k in knobs.rows(base) if k.startswith("@")]
    cols = list(t3k.TONE_COLUMNS)

    def cell(col):
        _, unit, lo, hi = t3k.TONE_COLUMNS[col][:4]
        if unit == "0/1":
            return rnd.choice(["0", "1", "1.0"])
        if rnd.random() < .03:
            return rnd.choice([str(hi + 1), "x", "nan", " "])
        v = rnd.uniform(lo, hi) if hi - lo < 10 or rnd.random() < .3 else rnd.uniform(max(lo, -4), min(hi, max(lo, -4) + 9))
        return rnd.choice([f"{v:.2f}", f"{v:g}", str(round(v))])

    def turns(ss, n):
        return [(rnd.choice(ss), k, round(rnd.uniform(lo - 1, hi + 1), 5)) for _ in range(n) for k in [rnd.choice(list(knobs.KNOBS))]
                for lo, hi in [t3k.TONE_COLUMNS[knobs.column(k)][2:4]]]

    cases = [sheet_case("as committed", sets, 0, None, base, full=True, turns=turns(stems, 60), reach=["*", *tags, stems[0], "3", "nobody"])]
    for k in range(25):
        rows = ["*", rnd.choice(tags), *rnd.sample(stems, 4)]
        edits = [[rnd.choice(rows), c, cell(c)] for c in rnd.sample([c for c in cols if not c.startswith("echo") and c not in ("amb_mix",)], 6)]
        cases.append(sheet_case(f"rigs, edits {k}", sets, 0, None, base, edits=edits))
    head = "preset,tags," + ",".join(cols) + "\n"
    blank = head + "*,\n@one,\n@two,\n00-heavy,one two\n01-full,one\n02-verb,two\n03-fx,one\n04-pair,\n"
    mstems = [f["name"][:-5] for f in made]
    cases.append(sheet_case("made up, plain", sets, 1, blank, base, full=True, turns=turns(mstems, 40), reach=["*", "@one", "@two", "Made Heavy", "4"]))
    fixed = [("*", "verb_db", "-2"), ("@one", "out_db", "1.5"), ("00-heavy", "out_db", "0.25")]
    cases.append(sheet_case("made up, reverb lowered", sets, 1, blank, base, edits=[list(e) for e in fixed], full=True, turns=turns(mstems, 60)))
    for k in range(150):
        rows = ["*", "@one", "@two", *mstems]
        edits = [[rnd.choice(rows), c, cell(c)] for c in rnd.sample(cols, rnd.randrange(1, 9))]
        cases.append(sheet_case(f"made up, edits {k}", sets, 1, blank, base, edits=edits, turns=turns(mstems, 2)))
    bad = {
        "no preset column": "name,tags\n", "empty": "\n", "unknown and doubled columns": "preset,tags,loud,out_db,out_db\n*,,1,2,3\n",
        "rows": "preset,tags,out_db\n*,x,1\n@Bad,,1\n@one,,1\n99-none,,1\n00-heavy,Bad ok,1\n00-heavy,,2\n01-full,,1,2,3\n# note,,x\n\n02-verb,,abc\n03-fx,,25\n",
        "numbers": "preset,tags,out_db,boost_on,echo_fb\n*,,1_0,2,.9\n00-heavy,,1e1,0.5,0.\n01-full,,--1,,\n02-verb,,inf,,\n03-fx,,.5e+1,,\n04-pair,, +3 ,,1.e\n",
        "quotes": 'preset,"tags",out_db\r\n"00-heavy","a b","1.5"\r\n"01-full",a"b,2\r\n"02-""verb",,1\r\n"03-\nfx",,1\r\n04-pair,"b""",1',
        "voicing": "preset,tags,eq_100,tight_db\n00-heavy,,2,-3\n01-full,,1,\n03-fx,,4,-2\n",
        "wet": "preset,tags,amb_mix,verb_db\n02-verb,,1,3\n", "no block": "preset,tags,r_amp_db,echo_ms,lead_db\n04-pair,,1,300,2\n",
    }
    cases += [sheet_case(f"mistakes: {k}", sets, 1, v, base) for k, v in bad.items()]
    tunes = []
    words = list(t3k.read_vocab()[0])
    asks = [(0, None, rnd.choice(["*", *tags, *stems, "3"]), w, rnd.choice([1, 1, 2, -1])) for w in words]
    asks += [(1, blank, rnd.choice(["*", "@one", "@two", *mstems]), w, rnd.choice([1, 1, 3, -2])) for w in words for _ in range(3)]
    asks += [(1, blank, *a, 1) for a in (("@none", words[0]), ("nobody", words[0]), ("*", "it's odd"), ("*", words[0].upper().replace("-", "_")), ("5", words[-1]))]
    nowhere = blank.replace("@two,\n", "").replace("04-pair,\n", "")
    asks += [(1, nowhere, t, rnd.choice(words), 1) for t in ("@two", "04-pair", "04-pair", "@two", "00-heavy")]
    for k, csv, target, word, times in asks:
        use(sets[k], csv or base)
        row = {"files": k, "target": target, "word": word, "times": times} | ({"csv": csv} if csv else {})
        try:
            key, cells, names, notes = t3k.tune_cells(target, word, times)
            row |= {"key": key, "cells": cells, "names": names, "notes": notes}
            with contextlib.redirect_stdout(io.StringIO()):
                t3k.tune(target, word, times)
            row["after"] = crc(t3k.TONE_CSV.read_text())
        except (t3k.TuneError, SystemExit) as e:
            row["refused"] = str(e)
        tunes.append(row)
    vocabs = ["", "word,moves,why\nup,out_db +1; eq_250 -.5,louder\n\n#x,y,z\nup,nope 3,\nodd,out_db; mid x,why\n,,\nshort\n"]
    said = []
    for v in vocabs:
        (SCRATCH / "vocab.csv").write_text(v)
        got, errs = t3k.read_vocab(SCRATCH / "vocab.csv")
        said.append([v, [[w, [list(m) for m in moves], why] for w, (moves, why) in got.items()], errs])
    write("sheet", {"board": board(), "vocab_csv": t3k.VOCAB_CSV.read_text(), "tunes": tunes, "vocabs": said, "format": 1, "tone_csv": base, "file_sets": sets, "sheets": cases})


# ---------------------------------------------------------------- fx
def midi(events):
    return " ".join("/".join(map(str, e)) for e in events)


def fx_cases():
    rnd = random.Random(3)
    params = fx.params()

    def value(name, wrong=0.0):
        p = params[name]
        if rnd.random() < wrong:
            return rnd.choice(["no", 9999, None, [1, "it's"], True, {"file": ""}])
        if p["kind"] == "choice":
            return rnd.choice(p["names"])
        if p["kind"] == "switch":
            return rnd.random() < .5
        if p["kind"] == "ir":
            return {"tone_id": 1, "model_id": 2}
        return rnd.choice([round(rnd.uniform(p["min"], p["max"]), 3), int(p["max"]), p["default"]])

    def time():
        one = lambda: rnd.choice([*fx.BEATS, 375, 420, 560.5, 2000, 2700])  # noqa: E731
        return one() if rnd.random() < .5 else [one(), one()]

    def blocks(wrong):
        out = {}
        for b in rnd.sample(fx.BLOCKS, rnd.randrange(1, 5)):
            names = [n for n in params if n.startswith(b + ".") and ".div_" not in n]
            out[b] = {n.split(".")[1]: value(n, wrong) for n in rnd.sample(names, rnd.randrange(4))}
            if b == "delay" and rnd.random() < .7:
                out[b]["time"] = time()
        if rnd.random() < .5:
            out["bpm"] = rnd.choice([96, 120.5, 60])
        return out

    out = []
    objs = [r["fx"] for r in t3k.load_rigs() if r.get("fx")]
    for k in range(160):
        o = blocks(0)
        if rnd.random() < .7:
            o["lead"] = blocks(0)
        objs.append(o)
    for o in objs:
        a, b = fx.scenes(o)
        row = {"fx": o, "rhythm": crc(json.dumps(a)), "lead": crc(json.dumps(b)), "words": [fx.describe(a), fx.describe(b)],
               "lamps": [[s["delay"], s["mod"]] for s in fx.switch_state(o)], "errors": fx.validate(o), "set": [], "turning": []}
        fields = [f"{x}.{y}" for x, v in o.items() if x in fx.BLOCKS for y in v] + [f"lead.{x}.{y}" for x, v in o.get("lead", {}).items() if x in fx.BLOCKS for y in v]
        for f in rnd.sample(fields, min(3, len(fields))):
            if f.endswith("reverb.ir"):
                continue
            state = {w: rnd.random() < .5 for w in ("lead", "delay", "mod")}
            row["set"].append([f, *state.values(), midi(fx.set_messages(o, f, state))])
            kind = params.get(f.removeprefix("lead."), {"kind": "time"})["kind"]
            if kind in ("lin", "log", "time"):
                v = rnd.choice([400, 612.5]) if kind == "time" else round(rnd.uniform(*[params[f.removeprefix("lead.")][m] for m in ("min", "max")]), 3)
                row["turning"].append([f, v, *state.values(), midi(fx.preview_messages(o, f, v, state))])
        out.append(row)
    wrong = []
    for k in range(80):
        o = blocks(.4) | rnd.choice([{}, {"lead": blocks(.4)}, {"echo": {}}, {"level": 3}, {"bpm": 10}, {"delay": {"time": [10, "1/5"], "nope": 1}}, {"note": "text"}])
        wrong.append([o, fx.validate(o)])
    table = [[n, p["cc"], p["kind"], p["min"], p["max"], p["default"], ",".join(p["names"])] for n, p in params.items()]
    write("fx", {"format": 1, "params": table, "fx": out, "wrong": wrong})


# ---------------------------------------------------------------- build
def wav(rnd, rate, chans, bits, n, fmt=1):
    body = b""
    for i in range(n * chans):
        v = rnd.uniform(-1, 1) * math.exp(-4 * i / (n * chans))
        body += struct.pack("<f", v) if fmt == 3 else int(v * (2 ** (bits - 1) - 1)).to_bytes(bits // 8, "little", signed=True)
    head = struct.pack("<HHIIHH", fmt, chans, rate, rate * chans * bits // 8, chans * bits // 8, bits)
    junk = b"JUNK" + struct.pack("<I", 3) + b"abc\0"
    return b"RIFF" + struct.pack("<I", 0) + b"WAVE" + junk + b"fmt " + struct.pack("<I", 16) + head + b"data" + struct.pack("<I", len(body)) + body


def build():
    rnd = random.Random(4)
    data = {(1, 2): b"made-up capture", (3, 4): wav(rnd, 48000, 1, 24, 600), (3, 5): wav(rnd, 44100, 2, 16, 900), (5, 6): wav(rnd, 48000, 1, 16, 6000),
            (5, 7): wav(rnd, 96000, 1, 32, 3000, 3), (5, 8): wav(rnd, 48000, 1, 24, 601), (5, 9): wav(rnd, 48000, 1, 32, 500), (5, 10): wav(rnd, 12000, 1, 16, 13200)}
    use([], "preset\n")
    files = {"Made A2.x.nam": b'{"metadata": {"architecture": "no"}, "architecture": "SlimmableContainer"}', "a1.nam": b'{"architecture": "WaveNet"}',
             "cab [57].wav": wav(rnd, 48000, 1, 24, 400), "cab44.wav": wav(rnd, 44100, 1, 24, 400)}
    for name, blob in files.items():
        (SCRATCH / name).write_bytes(blob)
    t3k.local_path = lambda spec: SCRATCH / spec["file"].removeprefix("~/")
    tones = {}
    for (tone, model) in data:
        rec = tones.setdefault(tone, {"id": tone, "title": f"Made tone {tone} – “é”", "gear": "amp", "images": [], "license": None, "is_public": True, "gain": 0.5, "models": []})
        rec["models"].append({"id": model, "name": f"m{model}", "storage_name": f"{model}.bin", "size": 1e-05})
    t3k.tone_record = lambda i: tones[i]
    t3k.model_file = lambda m: next(v for (_, k), v in data.items() if k == m["id"])
    count = [0]

    class Uuid:
        def __init__(self):
            self.hex = f"id{count[0]}"
            count[0] += 1

    t3k.uuid = SimpleNamespace(uuid4=Uuid, uuid5=uuid.uuid5, NAMESPACE_URL=uuid.NAMESPACE_URL)
    rigs = [json.loads(f["text"]) | {"_file": f["name"]} for f in made_rigs()]
    nam = {"role": "amp", "type": "nam", "tone_id": 1, "model_id": 2}
    ins = {"role": "boost", "type": "insert"}
    rev = {"tone_id": 5, "model_id": 6, "level_db": -9.0}
    pool = [nam, nam | {"slim": 0, "out_db": 3.5, "in_db": -30}, nam | {"eq": [1, -2.5, 0, 0, 0, 3], "eq_pre": True}, nam | {"tight_db": -3, "eq": [-23, 0, 0, 0, 0, 0]},
            *[{"role": "cab", "type": "ir", "tone_id": t, "model_id": m} | x for t, m in list(data)[1:] for x in ({}, {"trim_seconds": 0.008}, {"mix": 0.5, "out_db": -1})],
            {"role": "ambience", "type": "ir", "tone_id": 5, "model_id": 6, "trim_seconds": 9.0},
            *[{"role": "cab" if "cab" in f else "amp", "type": "nam" if ".nam" in f else "ir", "file": "~/" + f} | x for f in files for x in ({}, {"label": "My own", "out_db": 1})],
            *[{"role": "echo", "type": "echo", "delay_ms": ms, "feedback": fb, "cutoff_hz": hz, "enabled": ms > 90} | x for ms, fb, hz in ((60, 0.5, 3500.0), (95, 0.33, 2800), (5, 0.0, 6100.5))
              for x in ({}, {"reverb": rev}, {"wet_db": -7.5, "out_db": 2}, {"label": "Größe", "mix": 0.4}, {"reverb": rev | {"model_id": 7, "trim_seconds": 0.02}})],
            {"role": "echo", "type": "echo", "reverb": rev, "mix": 0.35}, ins, ins]
    for k, b in enumerate(pool):
        rigs.append({"name": f"One {k}", "pc": k, "_file": f"one-{k}.json", "left": [b], "tone_params": {"pitchEnabled": 1.0, "pitchSemitones": k % 5 - 2.0}})
    for k in range(20):
        r = {"name": f"Mixed {k}", "pc": k, "_file": f"mixed-{k}.json", "left": [rnd.choice(pool) for _ in range(rnd.randrange(1, 7))]}
        if rnd.random() < .5:
            r |= {"split_after": rnd.randrange(1, len(r["left"]) + 1), "right": [rnd.choice(pool) for _ in range(rnd.randrange(1, 4))]}
        rigs.append(r)
    # long echoes and rooms at a chain's end, which move out of the preset unless a footswitch works them
    room = {"role": "ambience", "type": "ir", "tone_id": 5, "model_id": 10, "mix": 0.2}
    long = {"role": "echo", "type": "echo", "delay_ms": 375, "feedback": 0.4, "mix": 0.3}
    cab = {"role": "cab", "type": "ir", "tone_id": 3, "model_id": 4}
    enders = [room, room, room | {"label": "Hall"}, room | {"mix": 0.3}, long, long | {"delay_ms": 300, "feedback": 0.6}, long | {"enabled": False}, room | {"out_db": 1}, ins, cab, nam, room | {"trim_seconds": 0.5}]
    for k in range(40):
        r = {"name": f"Tail {k}", "pc": rnd.choice([0, 1, 5, 9, 20, 30, 34, 90]), "_file": f"tail-{k}.json", "left": [ins, nam, nam, cab] + rnd.choices(enders, k=rnd.randrange(1, 4))}
        if k % 2:
            same = rnd.random() < .5
            r |= {"split_after": rnd.randrange(1, 4), "right": [nam, cab] + (r["left"][4:] if same else rnd.choices(enders, k=rnd.randrange(1, 4)))}
            r["params"] = rnd.choice([{}, {"chainPanLeft": 0.2}, {"spreadEnabled": 1.0}])
        if k % 5 == 0:
            r |= {"scene": rnd.choice(["heavy", "clean", "acoustic"]), "bank": rnd.choice([0, 1])}
        rigs.append(r)
    out = []

    def case(made, **more):
        count[0] = 0
        t3k.DAW_TAILS = len(out) % 9 != 8
        more["tails"] = t3k.DAW_TAILS
        blob = t3k.dump_preset(t3k.build_preset(made)).hex()
        count[0] = 0
        more["stages"] = [[repr(s["mix"]), "|".join(s["labels"]), *[f"{len(x)} {zlib.crc32(struct.pack(f'<{len(x)}d', *x))}" for x in s["irs"]]]
                          for s in t3k.build_preset_and_tails(made)[1]]
        out.append({"name": made["name"], **more, "preset": f"{len(blob)} {crc(blob)}"} | ({"bytes": blob} if len(blob) < 12000 else {}))

    for r in rigs:
        case(r, rig=json.dumps(r))
    # the reverb inside an echo block, lowered or raised by the sheet: the echo's own level is worked out from the rendered IR
    t3k._echo_scale.cache_clear()
    for k, (ms, db, mix) in enumerate([(60, -3, 0.3), (95, 2, 0.2), (120, -6.5, 0.4), (75, 4, 0.99)]):
        r = {"name": f"Verb {k}", "pc": k, "_file": f"verb-{k}.json",
             "left": [{"role": "echo", "type": "echo", "delay_ms": ms, "feedback": 0.4, "mix": mix, "reverb": rev | ({"trim_seconds": 0.05} if k % 2 else {})}]}
        raw, csv = json.dumps(r), f"preset,tags,verb_db\nverb-{k},,{db}\n"
        s = t3k.empty_sheet() | {"rows": {f"verb-{k}": {"verb_db": db}}, "line": {f"verb-{k}": 2}}
        try:
            t3k.apply_tone(r, s)
            case(r, rig=raw, verb_csv=csv, resolved=json.dumps(r))
        except t3k.ToneError as e:
            case(r, rig=raw, verb_csv=csv, resolved=str(e))
    write("build", {"format": 1, "board": board(), "files": [["~/" + k, v.hex()] for k, v in files.items()], "captures": [{"tone": t, "model": m, "record": json.dumps(tones[t]), "data": d.hex()} for (t, m), d in data.items()], "builds": out})


# ---------------------------------------------------------------- check
def checks():
    rnd = random.Random(5)
    names = ["", " ", "Amp", "x" * 33, "é" * 32, "it's", None, 3]

    def item():
        out = {"kind": rnd.choice([*t3k.RECORD_KINDS, "Amp", None]), "name": rnd.choice(names), "detail": rnd.choice(["", "gain 7", "y" * 29, None]), "sure": rnd.choice([*t3k.RECORD_SURE, "sure", 1]), "more": 1, "also": 2}
        return rnd.choice([{k: v for k, v in out.items() if rnd.random() < .8}, {"kind": "amp", "name": "Good", "sure": "reported"}, {"kind": "cab", "name": "Good", "detail": "4x12", "sure": "documented"}, 5])

    def lane():
        return {k: v for k, v in {"guitar": rnd.choice(["", "A guitar", None]), "chain": rnd.choice([[], "x", [item() for _ in range(3)], [item()]])}.items() if rnd.random() < .9}

    made = [json.loads(f["text"]) for f in made_rigs()]
    rigs = [dict(r) for r in made]
    for _ in range(150):
        r = json.loads(json.dumps(rnd.choice(made)))
        for change in rnd.sample([
                {"record": lane() | {"note": rnd.choice(["", "a note", 4])}}, {"record": lane() | {"note": "", "right": lane(), "odd": 1}}, {"record": lane() | {"right": 1}}, {"record": []},
                {"scene": "loud"}, {"scene": "clean", "bank": "1"}, {"instance": "clean"}, {"instance": "other"}, {"split_after": 0}, {"right": [{"role": "cab", "type": "ir"}]},
                {"chorus": {"rate_hz": 0.5, "mix": 2, "note": "x", "deep": 1}}, {"vibe": {"depth": "x", "rate_hz": 0.001, "mix": 1}}, {"params": {"nope": 1, "gateHold": 2, "also": 3}},
                {"left": [{"role": "echo", "type": "echo"}, {"role": "amp", "type": "tube"}, {"type": None}, {}]}, {"left": [{"role": "x", "type": "insert"}] * 13},
                {"left": [{"role": "boost", "type": "nam", "file": "~/packs/missing.nam"}, {"role": "drive", "type": "ir", "file": "~/packs/here.wav"}, {"role": "amp", "type": "nam", "tone_id": 4}]}], rnd.randrange(1, 4)):
            r |= change
        rigs.append(r)

    class Path_:
        def __init__(self, spec):
            self.text = spec["file"]

        def is_file(self):
            return self.text.endswith("here.wav")

        def __str__(self):
            return "/home/me" + self.text[1:]

    t3k.local_path = Path_
    lines = [r["record"] for r in rigs if "record" in r and not t3k.validate_record(r["record"])]
    lines += [{"guitar": "G", "chain": [{"kind": "amp", "name": "A", "detail": "d", "sure": "inferred"}], "right": {"guitar": "", "chain": [{"kind": "cab", "name": "B", "sure": "documented"}]}, "note": "Why"}]
    seen = [None, {}, {"preset": None}, {"preset": 0}, {"preset": 7, "lead": True, "params": {"delay.on": True}}, {"preset": 3, "params": {"mod.on": True, "delay.on": False}}]
    write("check", {"format": 1, "rigs": [[r, t3k.validate(r)] for r in rigs], "lines": [[r, t3k.record_line(r)] for r in lines], "adopted": [[s or {}, midi(fx.adopted(s))] for s in seen]})


PARTS = {"t3kb": t3kb, "sheet": sheet, "fx": fx_cases, "build": build, "check": checks}

if __name__ == "__main__":
    REAL = t3k.RIGS, t3k.TONE_CSV
    for part in sys.argv[1:] or PARTS:
        t3k.RIGS, t3k.TONE_CSV = REAL
        PARTS[part]()
