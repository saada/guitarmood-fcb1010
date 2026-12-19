"""D102: a tone word, tap to heard, through ToneBridge's own path, on temp copies only.

Each word that changes something on three presets (a heavy with an IR and a follower, a reverb clean,
a clean) is said once, in order, on a temp git checkout of rigs/tone.csv and a temp live-preset folder
built from it, so nothing of the owner's is read for writing: not their tone.csv, not ~/.config/TONE3000.
The MIDI goes out with the real aseqsend to an aseqdump port (a stand-in for the rig's FCB port: no rig
listens), and a stand-in TONE3000 appends "Loaded preset:" to a temp log the moment aseqdump shows the
Program Change, so "loaded" is our side of the reload: planned, written, built, file, sent, loaded, done
(ms from the tap). TONE3000's own re-read of the preset is D97's same-preset reload (57-68 ms median),
not run here. Then A/B on each preset (its builds cached). Prints CSV.
  uv run --project guitarmood experiments/d102/word_bench.py > experiments/d102/word-latency.csv
"""

import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="d102-words-"))
os.environ["GUITARMOOD_HISTORY"] = str(TMP / "state" / "history")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from guitarmood import tone_bridge as tb  # noqa: E402
from guitarmood.board import t3k  # noqa: E402

STEMS = ("27-eruption", "12-purple-rain", "01-maiden-clean")


def checkout():
    top = TMP / "checkout"
    (top / "rigs").mkdir(parents=True)
    path = top / "rigs" / "tone.csv"
    path.write_bytes(t3k.TONE_CSV.read_bytes())
    for a in (["init", "-q"], ["add", "rigs/tone.csv"], ["commit", "-qm", "shipped"]):
        subprocess.run(["git", "-C", str(top), "-c", "user.name=b", "-c", "user.email=b@example.invalid",
                        "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
    t3k.TONE_CSV = path
    t3k.PRESETS = TMP / "Presets"
    t3k.PRESETS.mkdir()
    t3k.BUILD_CACHE = TMP / "builds"
    return path


def stand_in(log):
    """aseqdump as the rig's port; a Program Change seen -> "Loaded preset:" in the temp log."""
    p = subprocess.Popen(["stdbuf", "-oL", "aseqdump"], stdout=subprocess.PIPE, text=True, bufsize=1)
    port = None
    for line in p.stdout:
        if "Waiting for data at port" in line:
            port = line.split("port")[1].split(".")[0].strip()
            break

    def watch():
        for line in p.stdout:
            if "Program change" in line:
                with open(log, "a") as fh:
                    fh.write("Loaded preset: bench\n")
    threading.Thread(target=watch, daemon=True).start()
    return p, port


def main():
    app = QCoreApplication([])  # noqa: F841
    checkout()
    log = TMP / "TONE3000.log"
    log.write_text("start\n")
    dump, port = stand_in(log)
    print("stem,word,how,planned,written,built,file,sent,loaded,done,load1")
    try:
        for stem in STEMS:
            rig = next(r for r in t3k.load_rigs() if t3k.rig_stem(r) == stem)
            t3k.build_presets(t3k.affected(stem), t3k.PRESETS)  # the live files, as `build` leaves them
            playing = {"stem": stem, "name": rig["name"], "pc": rig["pc"], "channel": 0, "toggles": []}
            b = tb.ToneBridge(playing=lambda p=playing: p, live=lambda: (True, ""), port=lambda: port)
            b.log_path = log

            def wait(cond, timeout=20):
                end = time.monotonic() + timeout
                while time.monotonic() < end:
                    QCoreApplication.processEvents()
                    if cond():
                        return True
                    time.sleep(0.002)
                return False
            b.follow()
            wait(lambda: b.state.get("words"))
            for w in [x["word"] for x in b.state["words"] if x["ok"]]:
                n = len(b.timings)
                b.say(w)
                if not wait(lambda: len(b.timings) > n and not b.state.get("busy")):
                    print(f"{stem},{w},timeout,,,,,,,,", flush=True)
                    continue
                t = b.timings[-1]
                print(",".join([stem, w, t["how"], *(str(t.get(k, "")) for k in ("planned", "written", "built", "file", "sent", "loaded", "done")),
                                f"{os.getloadavg()[0]:.1f}"]), flush=True)
                wait(lambda: b.state.get("words") and not b.state.get("busy"), 5)
            for which in ("a", "b", "a", "b"):
                n = len(b.timings)
                b.ab(which)
                wait(lambda: len(b.timings) > n)
                t = b.timings[-1]
                print(",".join([stem, f"A/B -> {which}", t["how"], *(str(t.get(k, "")) for k in ("planned", "written", "built", "file", "sent", "loaded", "done")),
                                f"{os.getloadavg()[0]:.1f}"]), flush=True)
            b.shutdown()
    finally:
        dump.terminate()
        dump.wait(5)


if __name__ == "__main__":
    main()
