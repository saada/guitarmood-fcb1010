"""D64 bench: what two level taps cost the live rig, and whether they catch a cut.

  uv run --project guitarmood python experiments/d64/tap_bench.py [--secs 120] [--wav ~/Music/fcb-rig/di-ref.wav]

Against a Qtractor that `qtractor_rig.py up` started (refuses if GuitarMood is driving the rig):
  - Silent: every Qtractor -> playback link is cut for the whole run (and re-cut if Qtractor re-patches,
    D13), the Scarlett is unlinked from the Guitar insert, and all of it is put back at the end.
  - The DI loops through ONE persistent pw-play node into Qtractor:Guitar/in_1+2 (D10).
  - Phases A (no taps), B (taps), A2 (no taps again), --secs each, measured from one persistent pw-top:
    Qtractor's and its driver's ERR delta, Qtractor's B/Q, the driver's quantum, each tap's B/Q, and the
    taps' CPU from /proc.
  - The taps: two `pw-record` nodes (autoconnect off, latency 1024/48000 so they never pull the graph's
    quantum below the rig's), one linked from what feeds the Guitar insert (the guitar), one from
    Qtractor's outputs (the sound). A reader per tap keeps 50 ms RMS levels.
  - In B, at its middle, the output tap is unlinked for 2 s: a cut the detector must flag. The detector:
    the guitar above IN_DB while the sound is below OUT_DB for CUT_MS.
Writes experiments/d64/phases.csv, levels.csv and cuts.csv.
"""

import argparse
import csv
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import xrun_bench as xb  # noqa: E402
from guitarmood.health import PwTop  # noqa: E402

SR, BLOCK = 48000, 2400          # 50 ms blocks
IN_DB, OUT_DB, CUT_MS = -45.0, -70.0, 300
TAP_LATENCY = "1024/48000"


class Tap(threading.Thread):
    def __init__(self, name, channels):
        super().__init__(daemon=True, name=name)
        self.name_, self.ch = name, channels
        self.proc = subprocess.Popen(
            ["pw-record", "-P", f"{{ node.name = {name} node.autoconnect = false }}", "--latency", TAP_LATENCY,
             "--rate", str(SR), "--channels", str(channels), "--format", "f32", "--raw", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.levels = []  # (monotonic t, dBFS)

    def run(self):
        n = BLOCK * self.ch * 4
        while True:
            raw = self.proc.stdout.read(n)
            if not raw:
                return
            x = np.frombuffer(raw[: len(raw) // 4 * 4], dtype="<f4")
            rms = float(np.sqrt(np.mean(x.astype(np.float64) ** 2))) if len(x) else 0.0
            self.levels.append((time.monotonic(), 20 * np.log10(rms + 1e-9)))

    def ports(self):
        for _ in range(50):
            ins = [p for p in xb.sh("pw-link", "-i").split() if p.startswith(self.name_ + ":")]
            if len(ins) >= self.ch:
                return ins
            time.sleep(0.1)
        raise RuntimeError(f"{self.name_}: no input ports")

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def cpu_ticks(pid):
    try:
        f = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return int(f[11]) + int(f[12])
    except (OSError, IndexError, ValueError):
        return 0


def renders():
    """GuitarMood processes running offscreen with no rig (another job's snapshots): not the owner, but load."""
    out = []
    for pid in xb.sh("pgrep", "-f", "[g]uitarmood/.venv/bin/guitarmood").split():
        try:
            env = Path(f"/proc/{pid}/environ").read_bytes().split(b"\0")
        except OSError:
            continue
        if b"GUITARMOOD_NO_RIG=1" in env and b"QT_QPA_PLATFORM=offscreen" in env:
            out.append(pid)
    return out


def owner_driving():
    mine = set(renders())
    return [l for l in xb.sh("pgrep", "-af", "[g]uitarmood/.venv/bin/guitarmood").splitlines() if l.split()[0] not in mine]


def cuts(tin, tout, t0, t1):
    """Stretches in [t0, t1] where the guitar plays (>= IN_DB) and the sound is gone (< OUT_DB) for CUT_MS."""
    lin = [(t, d) for t, d in tin.levels if t0 <= t <= t1]
    lout = {round(t, 2): d for t, d in tout.levels if t0 <= t <= t1}
    outs = sorted(tout.levels)
    found, start = [], None
    for t, d_in in lin:
        near = [d for tt, d in outs if abs(tt - t) <= 0.05]
        d_out = min(near) if near else -200.0  # no block from the output tap at all = silence
        bad = d_in >= IN_DB and d_out < OUT_DB
        if bad and start is None:
            start = t
        if not bad and start is not None:
            if (t - start) * 1000 >= CUT_MS:
                found.append((start, t))
            start = None
    if start is not None and (t1 - start) * 1000 >= CUT_MS:
        found.append((start, t1))
    del lout
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=float, default=120.0)
    ap.add_argument("--wav", default=str(Path.home() / "Music/fcb-rig/di-ref.wav"))
    a = ap.parse_args()
    if owner_driving():
        sys.exit("GuitarMood is driving the rig: not now.")
    qpid = xb.qtractor_pid()
    if not qpid:
        sys.exit("Qtractor is not running: `uv run qtractor_rig.py up` first.")
    loop = Path("/tmp/d64-tap-bench-di.wav")
    xb.looped_wav(a.wav, 3 * a.secs + 60, loop)
    speakers, guitar = xb.speaker_links(), xb.guitar_links()
    print("speaker links cut for the run:", speakers)
    outs_q = ["Qtractor:Rig/out_1", "Qtractor:Rig/out_2"]  # the guitar's sound (Master carries the backing)
    player = top = tin = tout = None
    stop_guard = threading.Event()
    rows, all_cuts = [], []

    def guard():  # Qtractor re-patches its saved links (D13): keep the speakers silent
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
            p_outs = [p for p in xb.sh("pw-link", "-o").split() if p.startswith("d64-di:")]
            if p_outs:
                break
            time.sleep(0.1)
        else:
            sys.exit("pw-play node did not appear")
        for i, dst in enumerate(("Qtractor:Guitar/in_1", "Qtractor:Guitar/in_2")):
            xb.sh("pw-link", p_outs[min(i, len(p_outs) - 1)], dst)
        top = PwTop()
        top.start()
        time.sleep(3.0)

        def phase(name, with_taps):
            nonlocal tin, tout
            if with_taps:
                tin, tout = Tap("d64-tap-in", 1), Tap("d64-tap-out", 2)
                tin.start()
                tout.start()
                xb.sh("pw-link", p_outs[0], tin.ports()[0])
                for src, dst in zip(outs_q, tout.ports()):
                    xb.sh("pw-link", src, dst)
                time.sleep(2.0)  # the taps joining is its own graph change: settle before measuring
            snap0 = top.snapshot()
            t0 = time.monotonic()
            c0 = {p.proc.pid: cpu_ticks(p.proc.pid) for p in (tin, tout) if with_taps and p}
            bq, quanta, tap_bq = [], set(), {"d64-tap-in": [], "d64-tap-out": []}
            cut_at, busy, samples = None, 0, 0
            while time.monotonic() - t0 < a.secs:
                time.sleep(0.5)
                samples += 1
                busy += bool(renders())
                snap = top.snapshot()
                q = snap.get("Qtractor")
                if q and q["bq"] is not None:
                    bq.append(q["bq"])
                if q and q.get("driver") in snap:
                    quanta.add(snap[q["driver"]]["quant"])
                for k in tap_bq:
                    if k in snap and snap[k]["bq"] is not None:
                        tap_bq[k].append(snap[k]["bq"])
                if with_taps and cut_at is None and time.monotonic() - t0 >= a.secs / 2:
                    cut_at = time.monotonic()
                    for src, dst in zip(outs_q, tout.ports()):
                        xb.sh("pw-link", "-d", src, dst)
                    time.sleep(2.0)
                    for src, dst in zip(outs_q, tout.ports()):
                        xb.sh("pw-link", src, dst)
                    cut_end = time.monotonic()
            t1 = time.monotonic()
            snap1 = top.snapshot()
            q0, q1 = snap0.get("Qtractor", {}), snap1.get("Qtractor", {})
            drv = q1.get("driver", "")
            d0, d1 = snap0.get(drv, {}), snap1.get(drv, {})
            row = {"phase": name, "secs": round(t1 - t0, 1), "qtractor_err": q1.get("err", 0) - q0.get("err", 0),
                   "driver": drv, "driver_err": d1.get("err", 0) - d0.get("err", 0),
                   "bq_mean": round(statistics.mean(bq), 3) if bq else None,
                   "bq_p95": round(float(np.percentile(bq, 95)), 3) if bq else None,
                   "driver_quanta": "/".join(str(x) for x in sorted(quanta)),
                   "tap_in_bq": round(statistics.mean(tap_bq["d64-tap-in"]), 3) if tap_bq["d64-tap-in"] else None,
                   "tap_out_bq": round(statistics.mean(tap_bq["d64-tap-out"]), 3) if tap_bq["d64-tap-out"] else None,
                   "render_share": round(busy / max(1, samples), 2), "taps_cpu_pct": None, "cuts_found": None, "cut_made": None}
            if with_taps:
                hz = 100
                row["taps_cpu_pct"] = round(sum(cpu_ticks(pid) - c for pid, c in c0.items()) / hz / (t1 - t0) * 100, 2)
                found = cuts(tin, tout, t0, t1)
                all_cuts.extend((name, s - t0, e - t0) for s, e in found)
                row["cuts_found"] = len(found)
                row["cut_made"] = f"{cut_at - t0:.1f}-{cut_end - t0:.1f}" if cut_at else ""
                with open(HERE / "levels.csv", "w", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(["tap", "t_s", "dbfs"])
                    for tap in (tin, tout):
                        for t, d in tap.levels:
                            if t0 <= t <= t1:
                                w.writerow([tap.name_, round(t - t0, 3), round(d, 1)])
                tin.stop()
                tout.stop()
                tin = tout = None
                time.sleep(2.0)
            rows.append(row)
            print(row, flush=True)

        phase("A", False)
        phase("B", True)
        phase("A2", False)
    finally:
        stop_guard.set()
        for t in (tin, tout):
            if t:
                t.stop()
        if player and player.poll() is None:
            player.terminate()
            player.wait(5)
        if top:
            top.stop()
        xb.relink(guitar)
        xb.relink(speakers)
        loop.unlink(missing_ok=True)
        print("speakers and guitar relinked")
    with open(HERE / "phases.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with open(HERE / "cuts.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["phase", "start_s", "end_s"])
        w.writerows([(p, round(s, 2), round(e, 2)) for p, s, e in all_cuts])


if __name__ == "__main__":
    main()
