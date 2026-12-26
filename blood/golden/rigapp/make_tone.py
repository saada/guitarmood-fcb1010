"""Golden data for blood/rigapp/tone.blood: what tone_bridge.py's worker does with made-up jobs, on scratch copies of a small
rigs/ folder. The presets' builds are stand-ins (the resolved settings as text), and so are the rig's port and its log.

    PYTHONPATH=.:guitarmood/src QT_QPA_PLATFORM=offscreen python blood/golden/rigapp/make_tone.py [--check]
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SCRATCH = Path(tempfile.mkdtemp(prefix="tone-golden-"))
os.environ["HOME"] = str(SCRATCH)
os.environ["GUITARMOOD_HISTORY"] = str(SCRATCH / "state/history")
os.environ["TONE3000_LOG"] = str(SCRATCH / "tone.log")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from guitarmood import tone_bridge as tb  # noqa: E402

t3k, qr, kb, history = tb.t3k, tb.qr, tb.kb, tb.history
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
FILES = ["00-maiden-heavy.json", "01-maiden-clean.json", "02-maiden-acoustic.json", "26-master-of-puppets.json", "28-pride-and-joy.json"]
HEAVY, CLEAN, ACOUSTIC, PUPPETS, PRIDE = (f[:-5] for f in FILES)
app = QCoreApplication([])


def small_sheet():
    """The committed sheet's shared rows, and the rows of these presets."""
    lines = (REPO / "rigs/tone.csv").read_text().splitlines(keepends=True)
    stems = {f[:-5] for f in FILES}
    tags = {t for x in lines if x.split(",")[0] in stems for t in x.split(",")[1].split()}
    keep = lambda k: k in stems or k in ("preset", "*") or k.startswith("#") or k[1:] in tags and k[0] == "@"  # noqa: E731
    return "".join(x for x in lines if keep(x.split(",")[0]))


class Boom(Exception):
    pass


def stand_in(rig):
    s = {k: v for k, v in t3k.tone_settings(rig).items() if k != "hicut_hz"}
    return (rig["name"] + "\n" + json.dumps(s, sort_keys=True)).encode()


class Desk:
    """One worker with its scratch files."""

    def __init__(self, n, rigd=True, head=True):
        self.top = SCRATCH / f"d{n}"
        self.rigs, self.live = self.top / "rigs", self.top / "Presets"
        self.rigs.mkdir(parents=True)
        self.live.mkdir()
        self.log, self.boom, self.loads, self.port, self.meanwhile = [], {}, True, "28:0", None
        for f in FILES:
            (self.rigs / f).write_bytes((REPO / "rigs" / f).read_bytes())
        self.sheet = self.rigs / "tone.csv"
        self.sheet.write_text(small_sheet())
        (self.rigs / "vocab.csv").write_bytes((REPO / "rigs/vocab.csv").read_bytes())
        t3k.RIGS, t3k.TONE_CSV, t3k.VOCAB_CSV, t3k.PRESETS = self.rigs, self.sheet, self.rigs / "vocab.csv", self.live
        qr.rig_host.RIGD = rigd
        shipped = self.sheet.read_text()

        def head_text(path=None):
            if not head:
                raise kb.NoHead("no head")
            return shipped
        kb.head_text = head_text
        self.shipped = shipped
        for r in t3k.load_rigs(t3k.tone_sheet(self.sheet)):
            if r["name"] != self.absent():
                (self.live / f"{t3k.preset_id(r['name'])}.t3kpreset").write_bytes(stand_in(r))
        self.names = {t3k.preset_id(r["name"]): r["name"] for r in t3k.load_rigs(t3k.tone_sheet(self.sheet))}
        t3k.build_preset_and_tails = self.build
        t3k.dump_preset = lambda node: node
        self.real_write = getattr(t3k, "_real_write", None) or t3k.atomic_write
        t3k._real_write = self.real_write
        t3k.atomic_write = self.write
        tb.history.record = self.record
        self.bridge = b = tb.ToneBridge.__new__(tb.ToneBridge)
        b.core, b.log_path = tb.ToneCore(), SCRATCH / "tone.log"
        b._base, b._built, b.timings, b._jobs = {}, {}, [], []
        b._lock = tb.threading.Lock()
        b._ab, b._stem = "b", None
        b.port, b.on_rig = lambda: self.port, lambda rig: self.log.append(["board", rig["name"]])
        b._tail_events = lambda rig, p: [("tails",)] if qr.rig_host.RIGD else []
        b._send = self.send
        b._wait_loaded = lambda mark: self.loads

    def absent(self):
        return "nobody"

    def fail(self, what):
        left = self.boom.get(what)
        if left is not None:
            self.boom[what] = left - 1
            if left == 0:
                self.log.append(["fails", what])
                raise subprocess.CalledProcessError(1, "x") if what == "send" else Boom(f"{what} broke")

    def build(self, rig):
        self.fail("build")
        return stand_in(rig), []

    def write(self, path, data):
        path = Path(path)
        what = "sheet" if path == self.sheet else "put"
        self.fail(what)
        self.log.append([what] + ([self.names[path.stem]] if what == "put" else []))
        self.real_write(path, data)

    def record(self, kind, title, paths, **x):
        cells = [[c["col"], c["text"] or ""] for c in x["cells"]]
        self.log.append(["record", title, x["stem"], x["word"], str(x["pc"]), json.dumps(cells), json.dumps(x["diff"], ensure_ascii=False)])
        if self.meanwhile:  # someone else writes the sheet here
            self.sheet.write_text(self.meanwhile)
        return "entry"

    def send(self, port, events):
        self.fail("send")
        self.log.append(["send", " ".join("tails" if e[0] == "tails" else ":".join(map(str, e)) for e in events)])

    def run(self, kind, *args):
        self.log = []
        try:
            r = getattr(self.bridge, f"_do_{kind}")(*args)
        except Exception as e:  # noqa: BLE001 - as the worker does
            r = {"error": tb.plain_error(e)}
        return {"error": r.get("error"), "word": r.get("word", ""), "diff": [d["text"] for d in r.get("diff") or []],
                "how": r.get("how", ""), "notes": r.get("notes") or [] if kind != "words" else [], "say": r.get("say", ""),
                "shape": r.get("shape") or [], "words": [{**w, "to": [{"col": c, "at": a} for c, a in w["to"].items()]} for w in r.get("words") or []],
                "shipped": r.get("shipped"), **self.after()}

    def after(self):
        live = dict(sorted((self.names[p.stem], p.read_text()) for p in self.live.iterdir()))
        marker = tb.ab_marker()
        stem = json.loads(marker.read_text())["stem"] if marker.exists() else ""
        return {"log": self.log, "sheet": self.sheet.read_text(), "live": live, "marker": stem}


def playing(stem, name="A Sound", pc=0, channel=0, toggles=(), fx=None):
    return {"stem": stem, "name": name, "pc": pc, "channel": channel, "toggles": list(toggles), "fx": fx}


LAMPS = {"lead": True, "delay": False, "mod": True}


def edit(text, stem, cells):
    return kb.cells_text(text, stem, cells)


def stories():
    """(what it is, desk's options, [steps]). A step: (op, playing, arg, options)."""
    p, clean, acoustic = playing(HEAVY, "Heavy", 0, 0, (20, 24), LAMPS), playing(CLEAN, "Clean", 1, 1), playing(ACOUSTIC, "", 2, 1, (), LAMPS)
    puppets, pride = playing(PUPPETS, "Puppets", 26, 0, (21,)), playing(PRIDE, "Pride", 28, 0, (), LAMPS)
    away = {"stem": HEAVY}
    say = lambda w, on=p, **o: ("word", on, w, o)  # noqa: E731
    yield "words heard, A/B, undone", {}, [say("brighter"), say("less fizz"), ("ab", p, "a", {}), ("ab", p, "b", {}), ("replay", p, None, {}), ("reset", p, None, {}), ("reset", p, None, {})]
    yield "each preset", {}, [say("fatter", clean), say("drier", acoustic), say("more gain", puppets), say("tighter", pride), say("wetter", pride), ("ab", pride, "a", {}), ("ab", pride, "b", {})]
    yield "a word that can't be done", {}, [say("nonsense"), say("drier", clean), say("drier", puppets), say("brighter", playing("99-none"))]
    yield "Qtractor", {"rigd": False}, [say("darker"), say("less fizz"), ("ab", p, "a", {})]
    yield "no checkout", {"head": False}, [say("darker"), ("reset", p, None, {}), ("words", p, None, {})]
    yield "no port, no load", {}, [say("darker", port=None), say("darker", loads=False), ("ab", p, "a", {"loads": False})]
    yield "another sound now", {}, [say("scooped"), ("ab", p, "a", {}), ("ab", away, "b", {}), ("replay", away, None, {})]
    yield "a preset with no file yet", {}, [say("brighter", gone=True)]
    yield "the list", {}, [("words", p, None, {}), say("roomier"), ("words", p, None, {}), ("words", clean, None, {}), ("words", acoustic, None, {})]
    # what fails
    for what, n in (("build", 0), ("build", 1), ("put", 0), ("put", 1), ("sheet", 0), ("send", 0), ("send", 1)):
        yield f"a word whose {what} {n} fails", {}, [say("fatter", boom={what: n}), ("words", clean, None, {}), say("brighter")]
        yield f"a reset whose {what} {n} fails", {}, [say("fatter"), ("reset", p, None, {"boom": {what: n}})]
        if what != "sheet":
            yield f"A whose {what} {n} fails", {}, [say("fatter"), ("ab", p, "a", {"boom": {what: n}}), ("recover", None, None, {})]
            yield f"B whose {what} {n} fails", {}, [say("fatter"), ("ab", p, "a", {}), ("ab", p, "b", {"boom": {what: n}}), ("recover", None, None, {})]
    # someone else's edit between the plan and the write
    yield "another row changed meanwhile", {}, [say("fatter", other=(CLEAN, {"eq_100": 3})), ("reset", p, None, {"other": (PRIDE, {"out_db": -2})})]
    yield "another cell of the row changed meanwhile", {}, [say("fatter", other=(HEAVY, {"eq_8k": 2.5}))]
    yield "the same cell changed meanwhile", {}, [say("fatter", other=(HEAVY, {"eq_250": 7}))]
    yield "a sheet broken meanwhile", {}, [say("fatter", other=(CLEAN, {"eq_100": "x"}))]


def build():
    out = []
    for n, (what, options, steps) in enumerate(stories()):
        tb.ab_marker().unlink(missing_ok=True)
        d = Desk(n, **options)
        rows, seen = [], {}
        start = d.after()

        def shrink(state):
            """Only what changed since the last step."""
            r = {k: v for k, v in state.items() if k not in ("sheet", "live")}
            r["sheet"] = None if state["sheet"] == seen["sheet"] else state["sheet"]
            r["live"] = [[k, v] for k, v in state["live"].items() if seen["live"].get(k) != v]
            seen.update(sheet=state["sheet"], live=state["live"])
            return r
        seen.update(sheet=start["sheet"], live=start["live"])
        for op, p, arg, o in steps:
            d.boom, d.loads, d.port = dict(o.get("boom", {})), o.get("loads", True), o.get("port", "28:0")
            gone = []
            if o.get("gone"):
                f = sorted(d.live.iterdir(), key=lambda x: d.names[x.stem] != "Hallowed Harmony" and "armony" not in d.names[x.stem])[0]
                gone = [d.names[f.stem]]
                f.unlink()
                seen["live"] = {k: v for k, v in seen["live"].items() if k not in gone}
            d.meanwhile = edit(d.sheet.read_text(), *o["other"]) if o.get("other") else None
            t = time.monotonic()
            if op == "recover":
                d.log = []
                d.bridge.recover()
                r = {"error": None, "word": "", "diff": [], "how": "", "notes": [], "say": "", "shape": [], "words": [], "shipped": None, **d.after()}
            else:
                args = {"word": (p, arg, t), "reset": (p, t), "replay": (p, t), "ab": (p["stem"], arg, p, t), "words": (p["stem"],)}[op] if p else ()
                r = d.run(op, *args)
            rows.append({"op": op, "arg": arg or "", "stem": (p or {}).get("stem", ""), "name": (p or {}).get("name", ""), "pc": (p or {}).get("pc", -1),
                         "channel": (p or {}).get("channel", 0), "flipped": (p or {}).get("toggles", []), "lamps": (p or {}).get("fx"),
                         "boom": [[k, str(v)] for k, v in o.get("boom", {}).items()], "loads": d.loads, "port": d.port or "", "gone": gone,
                         "meanwhile": d.meanwhile, "want": shrink(r)})
            d.meanwhile = None
        out.append({"what": what, "rigd": options.get("rigd", True), "head": options.get("head", True), "steps": rows})
    d = Desk(999)
    first = d.after()
    return {"files": [[f, (REPO / "rigs" / f).read_text()] for f in FILES], "vocab": (REPO / "rigs/vocab.csv").read_text(),
            "sheet": first["sheet"], "live": [[k, v] for k, v in first["live"].items()], "stories": out}


if __name__ == "__main__":
    import shutil
    data = build()
    text = json.dumps(data, ensure_ascii=False, indent=None, separators=(",", ":")) + "\n"
    shutil.rmtree(SCRATCH)
    at = HERE / "tone.json"
    if "--check" in sys.argv:
        sys.exit(0 if at.read_text() == text else "tone.json is not what today's code gives")
    at.write_text(text)
    print(len(text), "bytes,", len(data["stories"]), "stories,", sum(len(s["steps"]) for s in data["stories"]), "steps")
    for s in data["stories"]:
        for x in s["steps"]:
            print(s["what"][:44].ljust(45), x["op"], x["arg"], "|", x["want"]["error"], x["want"]["how"], x["want"]["marker"], len(x["want"]["live"]), x["want"]["sheet"] is not None)
