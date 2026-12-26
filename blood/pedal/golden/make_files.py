"""Golden data for the pedal port's files: files.json. Each case is a list of steps on a scratch folder and every file they
leave, from today's guitars.py, history.py and lib/fcb1010.py. Made-up guitars only.

    HOME=/tmp/empty python blood/pedal/golden/make_files.py [--check]
"""
import copy
import io
import json
import os
import shutil
import sys
import types
from contextlib import redirect_stdout
from pathlib import Path

import make
from make import R, flat, guitar_in, put, rig_module, slots

import guitars
import history

ROOT = Path(os.environ["HOME"]) / "golden-store"


class Clock:
    """A clock both ports are told: one local time, nanoseconds and token for each step."""
    n = 0

    def time_ns(self):
        return 1_700_000_000_000_000_000 + self.n * 1_234_567_891

    def time(self):
        return self.time_ns() / 1e9

    localtime = staticmethod(lambda t: t)

    def strftime(self, fmt, _=None):
        d = f"20260102{100000 + self.n}"
        for code, part in (("%Y", d[:4]), ("%m", d[4:6]), ("%d", d[6:8]), ("%H", d[8:10]), ("%M", d[10:12]), ("%S", d[12:14])):
            fmt = fmt.replace(code, part)
        return fmt

    def moment(self):
        return {"local": self.strftime("%Y%m%d-%H%M%S"), "ns": self.time_ns(), "token": f"{self.n:04x}"}


CLOCK = Clock()
guitars.time = history.time = CLOCK
history.uuid = types.SimpleNamespace(uuid4=lambda: types.SimpleNamespace(hex=f"{CLOCK.n:04x}ffff"))
LOAD_ALL, ENTRIES = guitars.load_all, history.entries  # make.py's cases replace them
TEXTS = {"JSONDecodeError": "the file isn't JSON"}  # Python's own words for a broken file aren't ported


def tree():
    out = {}
    for p in sorted(ROOT.rglob("*")):
        out[str(p.relative_to(ROOT))] = p.read_text().replace(str(ROOT), "ROOT") if p.is_file() else None
    return out


def guitars_seen():
    out = guitars.load_all()
    for g in out:
        if g.get("error", "").split(":")[0] in TEXTS:
            g["error"] = TEXTS[g["error"].split(":")[0]]
    return json.dumps(out)


def run(op):
    kind, a = op["op"], op
    if kind == "write":
        path = ROOT / a["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(a["text"])
    elif kind == "save":
        guitars.save(copy.deepcopy(a["value"]))
    elif kind == "delete":
        guitars.delete(a["id"])
    elif kind == "voice":
        guitars.set_voice(a["id"], a["text"])
    elif kind == "active":
        guitars.set_active(a["id"])
    elif kind == "active_id":
        return guitars.active_id()
    elif kind == "image":
        hit = guitars.image_for(a["value"])
        return str(hit).replace(str(ROOT), "ROOT") if hit else "none"
    elif kind == "record":
        history.record(a["id"], a["text"], [ROOT / p for p in a["paths"]], **a["value"])
    elif kind == "install":
        history.record_install(a["text"], 7, "abc123", "job é")
    elif kind == "undo":
        es = history.entries()
        m = history.last_redoable() if a["id"] == "redo" else history.last_undoable()
        if m is None:
            return "nothing"
        if "cells" in m:
            import knobs
            writes = []
            knobs.read_cell = lambda row, col, path: a["text"] + row + col
            knobs.write_cells = lambda row, values, path: writes.append([path, row, values])
            history.undo_files(m["id"])
            return json.dumps(writes)
        history.undo_files(m["id"])
        return f"{len(es)}"
    elif kind == "undo_id":
        history.undo_files(a["id"])
    return ""


def step(ops, **op):
    CLOCK.n += 1
    op = {"id": "", "text": "", "path": "", "paths": [], "value": {}, **op, "at": CLOCK.moment()}
    try:
        op["says"] = run(op)
    except (KeyError, ValueError) as e:
        op["says"] = "refused: " + str(e.args[0])
    op["guitars"] = guitars_seen() if op["op"] in ("write", "save", "delete", "voice", "undo") else ""
    ops.append(op)


def store_case(k):
    shutil.rmtree(ROOT, ignore_errors=True)
    ROOT.mkdir(parents=True)
    guitars.SHIPPED = ROOT / "shipped"
    os.environ["GUITARMOOD_GUITARS"], os.environ["GUITARMOOD_HISTORY"] = str(ROOT / "saved"), str(ROOT / "history")
    guitars.load_all, history.entries = LOAD_ALL, ENTRIES
    ops = []
    for n, gid in enumerate(("jp70", "g0", "g1")):
        g = {**guitar_in(n), "id": gid, "name": ("Référence", "beta", "Alpha")[n], "tone": [1, 2.50, 1e-7, 1e22, {}, [], True, None, "tab\t\"q\" \U0001f3b8"]}
        step(ops, op="write", path=f"shipped/{gid}.json", text=json.dumps(g))
    step(ops, op="write", path="shipped/jp70.take.json", text="{}")
    step(ops, op="active_id")
    for n in range(26):
        gid = R.choice(("jp70", "g0", "g1", "g2", "new"))
        what = R.choice(("save", "save", "save", "delete", "voice", "active", "active_id", "undo", "undo", "redo", "record", "install", "cells", "write", "image", "old"))
        if what == "save":
            g = {**guitar_in(n), "id": gid, "name": R.choice(("Boden", "Ibanez “X”", gid)), "origin": "saved"}
            if R.random() < 0.2:
                del g["id"]
            if "match" in g and len(g["match"].get("eq_db", [])) == 5:
                del g["match"]
            step(ops, op="save", value=g)
        elif what == "voice":
            step(ops, op="voice", id=gid, text=R.choice(("v0", "v1", "v9")))
        elif what in ("undo", "redo"):
            step(ops, op="undo", id=what, text="now ")
        elif what == "record":
            step(ops, op="record", id="section", text="Trimmed a Section", paths=["notes/a.json", "notes/gone.json"], value={"n": 1.0})
        elif what == "cells":
            cells = [{"path": "t.csv", "row": r, "col": c, "text": t} for r, c, t in (("a", "x", "1"), ("a", "y", None), ("b", "x", "-3.5"))]
            step(ops, op="record", id="knob", text="Turned a knob", value={"cells": cells, "stem": "a", "pc": 3, "other": 1})
        elif what == "write":
            step(ops, op="write", path=R.choice(("notes/a.json", "saved/bad.json", "saved/g0.png", "saved/g2.webp")), text=R.choice(("{", "[1,", "")))
        elif what == "image":
            step(ops, op="image", value={"id": gid, "aliases": {"g0": "v0"}, **R.choice(({}, {"image": "g0.png"}, {"image": "gone.png"}))})
        elif what == "old":
            step(ops, op="write", path="saved/active", text="old0\n")
            step(ops, op="active_id")
        else:
            step(ops, op=what, id=gid, text="VIBE: a tone")
    step(ops, op="undo_id", id="gone")
    return {"ops": ops, "files": tree()}


def prune_case():
    shutil.rmtree(ROOT, ignore_errors=True)
    for n in range(302):
        (ROOT / "history" / f"19990101-000000-{n:09d}-0000").mkdir(parents=True)
    CLOCK.n += 1
    at = CLOCK.moment()
    history.record("tab", "One more", [])
    return {"at": at, "left": sorted(p.name for p in (ROOT / "history").iterdir())[:2], "count": len(list((ROOT / "history").iterdir()))}


def csv_cases(lib):
    out, path = [], ROOT / "x.csv"
    ROOT.mkdir(parents=True, exist_ok=True)
    first, third = None, None
    src = (make.REPO / "lib/fcb1010.py").read_text()
    first = src.split('if csv[0] != "')[1].split('"')[0]
    third = src.split('if csv[2] != "')[1].split('"')[0]
    for case in range(9):
        f = lib()
        for at in range(len(slots(f))):
            put(f, at, R.randrange(128) if not isinstance(getattr(*slots(f)[at]), bool) else R.random() < 0.5)
        f.save(str(path))
        saved, shown = path.read_text(), io.StringIO()
        with redirect_stdout(shown):
            f.show_config()
        rows = [f"{b},{s}," + ",".join(str(R.randrange(2) if R.random() < 0.6 else R.randrange(128)) for _ in range(28)) for b in range(12) for s in (0, 1, 7, 10, 11)]
        lines = [first, "MIDI Channel,,1,,2,,3,,4,,5,,6,,,7,,,N/A,N/A,8,,,,9,,,,10,", third, *rows, "short,1", ""]
        if case == 1:
            lines = lines[:2]
        if case == 2:
            lines[2] = "x"
        if case == 3:
            lines[1] = "a,b"
        if case == 4:
            lines[6] = lines[6].replace(",", ",x", 3)
        text = saved if case == 5 else "\n".join(lines)
        path.write_text(text)
        g, said = lib(), io.StringIO()
        try:
            with redirect_stdout(said):
                g.load(str(path))
            says = said.getvalue()
        except ValueError:
            says = "ValueError"
        out.append({"config": flat(f), "saved": saved if case < 3 else "", "shown": shown.getvalue() if case < 2 else "", "text": text, "says": says, "loaded": flat(g)})
    return out


def build():
    make.build()  # the same random numbers every time, and the folders it sets up
    return {"stores": [store_case(k) for k in range(10)], "prune": prune_case(), "csv": csv_cases(rig_module().fcb1010)}


if __name__ == "__main__":
    text = json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + "\n"
    path = make.HERE / "files.json"
    if "--check" in sys.argv:
        sys.exit(0 if path.read_text() == text else "files.json isn't what the Python gives today")
    path.write_text(text)
    print(f"wrote {path} ({len(text.encode())} bytes)")
