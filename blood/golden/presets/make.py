"""Golden data for the presets part of the Blood port (docs/blood-port.md): what tone3000.py, fx.py and knobs.py
answer today. FORMAT.md describes the files without Python.

    PYTHONPATH=. python blood/golden/presets/make.py [t3kb|sheet|fx|knobs|build ...]

Trees, captures and sheets with mistakes are made up here; the presets are rigs/*.json and rigs/tone.csv as committed.
Nothing here reads ~/.config/TONE3000, the catalog or its cache.
"""
import json
import os
import random
import shutil
import struct
import sys
import zlib
from pathlib import Path

os.environ["T3K_BUILD_CACHE"] = "0"
os.environ["RIG_DOWNSHIFT"] = "tone3000"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
import fx  # noqa: E402
import knobs  # noqa: E402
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


def t3kb():
    rnd = random.Random(1)
    trees = [t3k.Node("Empty")] + [made_up(rnd, k % 4) for k in range(32)]
    for n in trees[1::3]:
        n.set("id", "abc123").set("name", "Made Up")
    wide = t3k.Node("Wide")
    wide.children = [t3k.Node("C").set("i", k) for k in range(300)]
    trees.append(wide)
    cases = [{"tree": tree(n), "t3kb": t3k.dump_t3kb(n).hex(), "preset": t3k.dump_preset(n).hex()} for n in trees]
    whole = t3k.dump_preset(t3k.Node("T").set("id", "a").set("x", 1.5).set("s", "hey"))
    broken = [whole[:k] for k in range(len(whole))] + [whole + b"\0", b"T3KX" + whole[4:]]
    assert all(bad(b) for b in broken)
    nums = [0.0, -0.0, 0.1, 1.0, 100.0, 1e15, 1e16, 1.5e16, 123456789012345678.0, 1e-4, 1e-5, 1.5e-7, 1e22, 1e100, 1e-100, 5e-324,
            2.675, 0.5, 1.5, 2.5, 1.0005, 999999.5, 999999.4, 1e6, 1234567.0, 0.000123456789, 0.00001234565, 99999.95, 7000.0]
    nums += [rnd.uniform(-60, 60) for _ in range(300)] + [round(rnd.uniform(-60, 60), 4) + .00005 for _ in range(300)]
    nums += [rnd.uniform(1, 10) * 10.0 ** rnd.randrange(-12, 15) for _ in range(300)]
    write("t3kb", {"format": 1, "trees": cases, "broken": [b.hex() for b in broken],
                   "floats": [[x.hex(), struct.pack(">d", x).hex(), repr(x), f"{x:g}"] + [repr(round(x, p)) for p in (0, 1, 2, 3, 4, 6)] for x in nums]})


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
    write("sheet", {"format": 1, "tone_csv": base, "file_sets": sets, "sheets": cases})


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


PARTS = {"t3kb": t3kb, "sheet": sheet, "fx": fx_cases}

if __name__ == "__main__":
    REAL = t3k.RIGS, t3k.TONE_CSV
    for part in sys.argv[1:] or PARTS:
        t3k.RIGS, t3k.TONE_CSV = REAL
        PARTS[part]()
