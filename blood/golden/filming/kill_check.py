"""Kills the Blood program in the middle of an encode, as hard as it goes, and looks at what's left: no ffmpeg may live on,
and short.mp4 may not exist. Run it from blood/: python3 golden/filming/kill_check.py PATH_OF_BLOOD"""
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("/tmp/blood-filming-golden")
D = ROOT / "take"
clip = ["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-y", "-threads", "1", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=30:d=4", "-f", "lavfi", "-i", "sine=d=4", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "pcm_s16le", f"{D}/wide.mkv"]
shots = [{"start": k * 3.0, "end": k * 3.0 + 3.0, "src": 0.0, "path": f"{D}/wide.mkv", "offset": 0.0, "spec": {"name": "wide"}} for k in range(12)]
case = {"f": "run.encode", "in": {"make": [clip], "encode": {"shots": shots, "take_start": 0.0, "duration": 36.0, "master": f"{D}/wide.mkv", "work": f"{D}/.render", "out_name": "short.mp4", "kind": "x264", "width": 270, "height": 480}}, "want": ""}
Path("/tmp/bf-kill.jsonl").write_text(json.dumps(case) + "\n")


def encoders():
    out = subprocess.run(["pgrep", "-f", "ffmpeg.*blood-filming-golden.*part-short"], capture_output=True, text=True).stdout.split()
    return [int(p) for p in out]


for sig in (signal.SIGKILL, signal.SIGTERM):
    p = subprocess.Popen([sys.argv[1], "run", "filming.golden.main", "--", "/tmp/bf-kill.jsonl"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.monotonic() + 40
    while not (encoders() and (D / ".render/.part-short.mp4").exists()) and time.monotonic() < end and p.poll() is None:
        time.sleep(0.05)
    started = encoders()
    parents = {int(Path(f"/proc/{e}/stat").read_text().rsplit(")", 1)[1].split()[1]) for e in started}
    for parent in parents:  # the Blood program itself, not the compiler that started it
        os.kill(parent, sig)
    time.sleep(1.0)
    left = encoders()
    for e in left:
        os.kill(e, signal.SIGKILL)
    p.wait(20)
    print(f"{sig.name}: {len(started)} encoding, {len(left)} left after, short.mp4 {'exists' if (D / '.render/short.mp4').exists() else 'absent'}")
