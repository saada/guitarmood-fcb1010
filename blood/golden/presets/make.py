"""Golden data for the presets part of the Blood port (docs/blood-port.md): what tone3000.py, fx.py and knobs.py
answer today. FORMAT.md describes the files without Python.

    PYTHONPATH=. python blood/golden/presets/make.py [t3kb|sheet|fx|knobs|build ...]

Trees, captures and sheets with mistakes are made up here; the presets are rigs/*.json and rigs/tone.csv as committed.
Nothing here reads ~/.config/TONE3000, the catalog or its cache.
"""
import json
import os
import random
import struct
import sys
from pathlib import Path

os.environ["T3K_BUILD_CACHE"] = "0"
os.environ["RIG_DOWNSHIFT"] = "tone3000"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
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


PARTS = {"t3kb": t3kb}

if __name__ == "__main__":
    for part in sys.argv[1:] or PARTS:
        PARTS[part]()
