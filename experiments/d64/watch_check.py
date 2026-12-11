"""D64 live check of GuitarMood's own silence watch (guitarmood.silence.Watch) on the running rig.

  uv run --project guitarmood python experiments/d64/watch_check.py

The DI loops through one pw-play node into Qtractor:Guitar/in_1+2 (the Scarlett unlinked, the speakers
cut and kept cut, all put back at the end). The Watch runs as GuitarMood runs it; after 20 s the sound
DI is unlinked from Qtractor's Guitar input for 2 s (the rig goes quiet, the guitar tap still hears it), then 15 s more. Expect exactly one silence of
about 2 s. Writes experiments/d64/watch-check.csv.
"""

import csv
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import xrun_bench as xb  # noqa: E402
from guitarmood import silence  # noqa: E402


def main():
    if not xb.qtractor_pid():
        sys.exit("Qtractor is not running")
    loop = Path("/tmp/d64-watch-di.wav")
    xb.looped_wav(str(Path.home() / "Music/fcb-rig/di-ref.wav"), 120, loop)
    speakers, guitar = xb.speaker_links(), xb.guitar_links()
    stop_guard = threading.Event()
    player = w = None
    got = []

    def guard():
        while not stop_guard.is_set():
            if s := xb.speaker_links():
                xb.unlink(s)
            stop_guard.wait(0.5)

    try:
        xb.unlink(speakers)
        xb.unlink(guitar)
        threading.Thread(target=guard, daemon=True).start()
        player = subprocess.Popen(["pw-play", "-P", "{ node.name = d64-di node.autoconnect = false }", str(loop)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            outs = [p for p in xb.sh("pw-link", "-o").split() if p.startswith("d64-di:")]
            if outs:
                break
            time.sleep(0.1)
        for i, dst in enumerate(("Qtractor:Guitar/in_1", "Qtractor:Guitar/in_2")):
            xb.sh("pw-link", outs[min(i, len(outs) - 1)], dst)
        t0, wall0 = time.monotonic(), time.time()
        w = silence.Watch(lambda ev: got.append((time.monotonic() - t0, ev)))
        w.start()
        time.sleep(20)
        # the cut: the rig stops getting the guitar, while the watch's guitar tap (on the DI) still hears it
        feed = [(outs[min(i, len(outs) - 1)], dst) for i, dst in enumerate(("Qtractor:Guitar/in_1", "Qtractor:Guitar/in_2"))]
        cut = time.monotonic() - t0
        xb.unlink(feed)
        time.sleep(2.0)
        xb.relink(feed)
        back = time.monotonic() - t0
        time.sleep(15)
        print(f"cut made {cut:.2f}-{back:.2f} s; logged: {[(round(t, 1), e['title']) for t, e in got]}")
        with open(HERE / "watch-check.csv", "w", newline="") as f:
            wr = csv.writer(f)
            wr.writerow(["cut_made_s", "cut_back_s", "logged_at_s", "length_s", "start_s"])
            for t, e in got:
                wr.writerow([round(cut, 2), round(back, 2), round(t, 2), e["length_s"],
                             round(e["t"] - wall0, 2)])
            if not got:
                wr.writerow([round(cut, 2), round(back, 2), "", "", ""])
    finally:
        stop_guard.set()
        if w:
            w.stop()
        if player and player.poll() is None:
            player.terminate()
            player.wait(5)
        xb.relink(guitar)
        xb.relink(speakers)
        loop.unlink(missing_ok=True)
        print("relinked")


if __name__ == "__main__":
    main()
