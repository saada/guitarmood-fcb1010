"""Golden data for blood/window (the History panel): made-up edits run through history_bridge.py, its answers kept.

    PYTHONPATH=.:guitarmood/src python blood/golden/window/make_history.py > blood/golden/window/history.json

Run from the repo root with TZ=America/New_York. The store and the edited files are in /tmp/gm-window-golden, so the paths are
the same when replay_history.py runs the library. Steps: "files" writes files as they were before the panel is asked, "call" is one
slot. After each call: the properties, the signals, the effects, and every file with its text (mode and mtime for the restored).
"""
import json
import os
import random
import shutil
import sys
import time
import uuid
from pathlib import Path

ROOT = Path("/tmp/gm-window-golden")
STORE = ROOT / "store"


def tree():
    out = {}
    for p in sorted(ROOT.rglob("*")):
        if p.is_file():
            st = p.stat()
            keep = p.suffix == ".bak" or p.parent.name == "edit"
            out[str(p.relative_to(ROOT))] = [p.read_text(), st.st_mode & 0o777, st.st_mtime_ns if keep else 0]
    return out


def main():
    os.environ["GUITARMOOD_HISTORY"] = str(STORE)
    from guitarmood import history_bridge as hb
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication([])
    history = hb.history
    rnd = random.Random(129)
    clock = [1_766_600_000_123_456_789]
    hexes = [0]
    time.time_ns = lambda: clock[0]
    time.time = lambda: clock[0] / 1e9

    class Id:
        hex = "0000"
    uuid.uuid4 = lambda: Id
    cases = []
    for case in range(24):
        shutil.rmtree(ROOT, ignore_errors=True)
        (ROOT / "edit").mkdir(parents=True)
        signals, effects = [], []
        fail_install = case % 2 == 0

        def revert(entry_id):
            effects.append(["revert_install", entry_id])
            if fail_install:
                raise RuntimeError("the PR has conflicts")
        hb.vibe.revert_install = revert
        b = hb.History(after_sections=lambda: effects.append(["after", "section"]),
                       after_guitars=lambda: effects.append(["after", "guitar"]),
                       restart=lambda: effects.append(["restart", ""]))
        b.said.connect(lambda s: signals.append(["said", s]))
        steps = []

        def tick(most):
            clock[0] += rnd.randrange(1, most) * 10**9 + rnd.randrange(10**9)
            Id.hex = f"{rnd.randrange(65536):04x}"
            return {"now": clock[0] / 1e9, "ns": str(clock[0]), "hex": Id.hex}

        def setup():
            """The whole folder, as the replay must find it before the next call."""
            steps.append({"files": tree()})

        def call(slot, *args):
            at = tick(rnd.choice([30, 4000, 200000]))
            signals.clear(), effects.clear()
            state = {"busy": b._busy, "message": b._message}
            getattr(b, slot)(*args)
            for _ in range(200):  # the install's thread answers through the event loop
                if ["revert_install", args[0] if args else ""] not in effects or b._busy != "undoing the install: a revert PR, merged…":
                    break
                time.sleep(0.005)
                app.processEvents()
            steps.append({"slot": slot, "args": list(args), "at": at, "state": state,
                          "props": {k: getattr(b, k) for k in ("entries", "busy", "message", "undoTitle", "redoTitle")},
                          "signals": list(signals), "effects": list(effects), "tree": tree()})
            if b._busy == "restarting…":
                b._busy = ""

        for n in range(rnd.randrange(1, 6)):
            tick(90000)
            kind = rnd.choice(["section", "guitar", "tab", "section", "tone"])
            if kind == "tone":
                history.record_install(f"Install “warm” {n}", rnd.choice([142, "https://example.com/pull/7", None]), "abc123")
                continue
            files = [ROOT / "edit" / f"{rnd.randrange(3)}.json" for _ in range(rnd.choice([1, 1, 2]))]
            history.record(kind, rnd.choice([f"Edited {n}", f"Naïve ♯ \"{n}\"", f"Undo: odd {n}"]), files)
            for f in files:
                f.write_text(f"case {case} edit {n} é\n")
                os.chmod(f, rnd.choice([0o644, 0o600, 0o664]))
                t = clock[0] - rnd.randrange(10**15)
                os.utime(f, ns=(t, t))
        if case == 3:
            (STORE / "not-an-entry").mkdir()
            (STORE / "zz-bad").mkdir()
            (STORE / "zz-bad" / "meta.json").write_text("{broken")
            (STORE / "a-file").write_text("x")
        if case == 5:  # a saved copy has gone missing
            for p in STORE.rglob("*.bak"):
                p.unlink()
        if case == 7:  # over the limit of 300: the oldest go
            for n in range(299):
                tick(3)
                history.record("section", f"many {n}", [])
        setup()
        call("refresh")
        for _ in range(9 if case != 7 else 2):
            slot = rnd.choice(["undoLast", "undoLast", "redoLast", "redoLast", "refresh", "undo", "undo"])
            ids = [r["id"] for r in b._rows]
            if slot == "undo":
                call("undo", rnd.choice(ids + ["gone"]))
            else:
                call(slot)
        cases.append(steps)
    # A folder is written once, then only what changed in it.
    for steps in cases:
        last = {}
        for s in steps:
            key = "files" if "files" in s else "tree"
            now = s[key]
            if key == "tree":
                s["tree"] = {k: v for k, v in now.items() if last.get(k) != v}
                s["removed"] = sorted(set(last) - set(now))
            last = now
    json.dump({"format": 1, "cases": cases}, sys.stdout, ensure_ascii=False, separators=(",", ":"))
    shutil.rmtree(ROOT, ignore_errors=True)


main()
