"""D97: a knob turn's path from GuitarMood's bridge to the rig's MIDI port, before (a 350 ms settle,
then the turn) and after (a preview every 30 ms while it turns, the turn kept at the release).

  cd guitarmood && uv run python ../experiments/d97/knob_bench.py OUT.csv

No rig: `aseqdump` stands in for rigd's FCB port, and each message's arrival there is timed against
the moment the bridge was called. tone.csv, HISTORY and the presets are copies in a temp folder
(nothing of the owner's is written). The rig's own part after its port (the next cycle, the output
buffer, a reload's TONE3000 load) is the perf baseline's and pc_bench.py's.
  - drag:  a High Cut drag of 1 s, the bridge called at the pointer's rate (60 Hz) the way
           Pedalboard.qml's 30 ms throttle lets through (~32 Hz), then the release's setKnob.
  - before: the same drag on the old path: nothing until 350 ms after the release, then setKnob.
  - reload: a delay MIX turn's setKnob (tone.csv + HISTORY + the preset file patched + its Program
           Change), the write timed apart from the send.
"""
import csv
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="d97-knob-"))
os.environ["GUITARMOOD_HISTORY"] = str(TMP / "history")

from guitarmood import engine as engine_mod  # noqa: E402
from guitarmood import turns  # noqa: E402
from guitarmood.board import qr, t3k  # noqa: E402


def fake_preset(folder, r):
    """A live preset file shaped like the build's (tests/test_turns.py's): one ChainBlock per block."""
    kinds = {"nam": "nam", "ir": "ir", "echo": "ir", "insert": "insert"}
    snap = t3k.Node("ChainSnapshot")
    for side, name in turns.SIDES:
        if r.get(side):
            snap.children.append(t3k.Node(name, children=[t3k.Node("ChainBlock").set("type", kinds[b.get("type")])
                                                          .set("mix", float(b.get("mix", 1.0))) for b in r[side]]))
    node = t3k.Node("T3KPreset").set("id", t3k.preset_id(r["name"])).set("name", r["name"])
    node.children = [snap, t3k.Node("Params")]
    t3k.atomic_write(Path(folder) / f"{t3k.preset_id(r['name'])}.t3kpreset", t3k.dump_preset(node))


class Dump:
    """aseqdump on its own port: each line's arrival time."""

    def __init__(self):
        self.proc = subprocess.Popen(["aseqdump"], stdout=subprocess.PIPE, text=True, bufsize=1)
        self.lines = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        for _ in range(50):
            out = subprocess.run(["aconnect", "-l"], capture_output=True, text=True).stdout
            hit = [l for l in out.splitlines() if "'aseqdump'" in l and f"pid={self.proc.pid}" in l]
            if hit:
                self.port = hit[0].split()[1].rstrip(":") + ":0"
                return
            time.sleep(0.05)
        raise RuntimeError("aseqdump didn't come up")

    def _read(self):
        for line in self.proc.stdout:
            if "Control change" in line or "Program change" in line:
                self.lines.put((time.monotonic(), line.strip()))

    def drain(self, wait=0.3):
        out, end = [], time.monotonic() + wait
        while time.monotonic() < end:
            try:
                out.append(self.lines.get(timeout=0.02))
                end = time.monotonic() + wait
            except queue.Empty:
                pass
        return out

    def stop(self):
        self.proc.terminate()
        self.proc.wait()


def main():
    out = Path(sys.argv[1])
    sheet = TMP / "tone.csv"
    shutil.copy(t3k.TONE_CSV, sheet)
    t3k.TONE_CSV = sheet
    t3k.PRESETS = TMP / "presets"
    t3k.PRESETS.mkdir()
    dump = Dump()
    engine_mod.qr.qtractor_port = lambda: dump.port
    engine_mod.qr.pid = lambda: 1
    eng = engine_mod.Engine(lambda s: None, lambda e: None, lambda d: None)
    threading.Thread(target=eng._act_loop, daemon=True).start()
    rigs = {t3k.rig_stem(r): r for r in t3k.load_rigs()}
    heavy = rigs["00-maiden-heavy"]
    rows = []
    try:
        # ---- after: previews while it turns, kept at the release
        for rep in range(5):
            dump.drain(0.1)
            t0 = time.monotonic()
            calls = []
            hz = 6000.0
            for i in range(60):  # 1 s of pointer moves at 60 Hz, the QML throttle passes one per >= 30 ms
                now = time.monotonic()
                hz += 50
                if not calls or now - calls[-1][0] >= 0.030:
                    calls.append((now, hz))
                    eng.preview_knob("hicut.freq", turns.preview_messages(heavy, "hicut.freq", hz, 0))
                time.sleep(1 / 60)
            t_release = time.monotonic()
            eng.set_knob("00-maiden-heavy", "hicut.freq", hz, heavy["pc"], 0, [], "Maiden")
            got = dump.drain(0.5)
            first = got[0][0]
            last_preview = [t for t, l in got if t < t_release + 0.001]
            kept = [t for t, l in got if t >= t_release]
            rows.append({"path": "after", "rep": rep, "drag_s": round(t_release - t0, 3), "bridge_calls": len(calls),
                         "messages": len(got), "first_heard_after_first_move_ms": round((first - t0) * 1000, 1),
                         "release_to_kept_ms": round((kept[-1] - t_release) * 1000, 1) if kept else None,
                         "previews_heard": len(last_preview) // 2})
            print(rows[-1], flush=True)
        # ---- before: nothing while it turns, the turn 350 ms after the release
        for rep in range(5):
            dump.drain(0.1)
            t0 = time.monotonic()
            time.sleep(1.0)
            t_release = time.monotonic()
            time.sleep(0.350)  # Pedalboard.qml's old settle timer
            eng.set_knob("00-maiden-heavy", "hicut.freq", 7000 + rep * 100, heavy["pc"], 0, [], "Maiden")
            got = dump.drain(0.5)
            rows.append({"path": "before", "rep": rep, "drag_s": round(t_release - t0, 3), "bridge_calls": 1,
                         "messages": len(got), "first_heard_after_first_move_ms": round((got[0][0] - t0) * 1000, 1),
                         "release_to_kept_ms": round((got[-1][0] - t_release) * 1000, 1), "previews_heard": 0})
            print(rows[-1], flush=True)
        # ---- a MIX that reloads: its setKnob's write, then its Program Change
        r = rigs["12-purple-rain"]
        fake_preset(t3k.PRESETS, r)
        engine_mod.TONE3000_LOG = TMP / "TONE3000.log"
        (TMP / "TONE3000.log").write_text("")
        orig = turns.set_knob
        timing = {}

        def timed(stem, knob, v):
            t = time.monotonic()
            res = orig(stem, knob, v)
            timing["write_ms"] = (time.monotonic() - t) * 1000
            return res
        turns.set_knob = timed
        for rep in range(5):
            dump.drain(0.1)
            t0 = time.monotonic()
            eng.set_knob("12-purple-rain", "delay.mix", 0.15 + rep * 0.01, r["pc"], 0, [], "Purple Rain")
            got = dump.drain(3.2)  # no TONE3000 here: the engine waits its 2.5 s for a log line, then the toggles
            pc = next(t for t, l in got if "Program change" in l)
            rows.append({"path": "reload", "rep": rep, "messages": len(got), "release_to_kept_ms": round((pc - t0) * 1000, 1),
                         "write_ms": round(timing["write_ms"], 1)})
            print(rows[-1], flush=True)
    finally:
        dump.stop()
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with open(out, "w", newline="") as fo:
            w = csv.DictWriter(fo, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
