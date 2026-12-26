"""Starts a stand-in rig in the middle of a real encode and counts what the encoder still does, by its threads' CPU time
(/proc schedstat, ns), so a busy laptop can't blur it. Run it from blood/: python3 golden/filming/pause_check.py PATH_OF_BLOOD [TIMES]
Each line: ms from the rig's start to the last program started to look (0: none was), to the stop, and to the last thread's stop; CPU ms used from the
rig's start to the stop, and from there while the rig lived; CPU ms after it left (the work went on)."""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("/tmp/blood-filming-golden")
D = ROOT / "take"
RIG = Path("/tmp/bf-pause-check/bfrig")
clip = ["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-y", "-threads", "1", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=30:d=4", "-f", "lavfi", "-i", "sine=d=4", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "pcm_s16le", f"{D}/wide.mkv"]
shots = [{"start": k * 3.0, "end": k * 3.0 + 3.0, "src": 0.0, "path": f"{D}/wide.mkv", "offset": 0.0, "spec": {"name": "wide"}} for k in range(16)]
case = {"f": "run.encode", "in": {"make": [clip], "encode": {"shots": shots, "take_start": 0.0, "duration": 48.0, "master": f"{D}/wide.mkv", "work": f"{D}/.render", "out_name": "short.mp4", "kind": "x264", "width": 270, "height": 480}}, "want": ""}


def threads(pid):
    """The CPU ns of all its threads together, and their states."""
    ns, states = 0, ""
    for t in os.listdir(f"/proc/{pid}/task"):
        try:
            ns += int(Path(f"/proc/{pid}/task/{t}/schedstat").read_text().split()[0])
            states += Path(f"/proc/{pid}/task/{t}/stat").read_text().rsplit(")", 1)[1].split()[0]
        except OSError:
            pass
    return ns, states


def encoder():
    for p in subprocess.run(["pgrep", "-f", "^ffmpeg.*blood-filming-golden.*part-short"], capture_output=True, text=True).stdout.split():
        return int(p)
    return None


def once():
    p = subprocess.Popen([sys.argv[1], "run", "filming.golden.main", "--", str(RIG.parent / "case.jsonl")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    rig = None
    try:
        end, pid = time.monotonic() + 60, None
        while time.monotonic() < end and p.poll() is None:
            pid = encoder()
            if pid and threads(pid)[0] > 100e6:
                break
            time.sleep(0.02)
        if not pid:
            sys.exit("no encoder")
        parent = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        rig = subprocess.Popen([str(RIG), "30"])
        t0 = time.monotonic()
        ns0, look, first, seen = threads(pid)[0], None, None, set()
        while time.monotonic() - t0 < 5:
            ns, st = threads(pid)
            now = 1000 * (time.monotonic() - t0)
            kids = set(Path(f"/proc/{parent}/task/{parent}/children").read_text().split()) - {str(pid)}
            if kids - seen and first is None:
                look = now
            seen |= kids
            if "T" in st and first is None:
                first = now
            if st and set(st) == {"T"}:
                break
            time.sleep(0.001)
        else:
            sys.exit(f"never stopped: {len(st)} threads")
        time.sleep(1.5)
        after = threads(pid)[0]
        rig.kill()
        rig.wait()
        time.sleep(1.5)
        on = threads(pid)[0] if Path(f"/proc/{pid}").exists() else after
        global wrong
        wrong += (after - ns) > 5e6 or on == after
        print(f"look {look or 0:.0f}, stop {first:.0f}, all threads {now:.0f} ms; CPU {(ns - ns0) / 1e6:.1f} ms before the stop, {(after - ns) / 1e6:.3f} ms in 1.5 s stopped, {(on - after) / 1e6:.0f} ms after the rig left", flush=True)
    finally:
        if rig and rig.poll() is None:
            rig.kill()
            rig.wait()
        os.killpg(p.pid, 9) if p.poll() is None else None
        p.wait()


wrong = 0
RIG.parent.mkdir(exist_ok=True)
shutil.copy("/usr/bin/sleep", RIG)
(RIG.parent / "case.jsonl").write_text(json.dumps(case) + "\n")
for _ in range(int((sys.argv[2:] or ["3"])[0])):
    once()
shutil.rmtree(RIG.parent)
sys.exit(bool(wrong))
