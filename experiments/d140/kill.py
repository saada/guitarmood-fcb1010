"""D140: `filming.settle` killed at a random moment, many times, on made-up Takes in a scratch folder. Is every Take whole, in one place?

    python experiments/d140/kill.py SCRATCH [TIMES]        -> kill.csv lines on stdout
"""
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
at, times = Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else 40
os.environ.update(GUITARMOOD_TRASH=str(at / "data"), SHORTS_SECTION=str(at / "shorts/section.json"), SHORTS_NO_WORKER="1")
sys.path.insert(0, str(ROOT))
import filming  # noqa: E402
import qc  # noqa: E402

RUN = [sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import filming; filming.settle()", str(ROOT)]
trash = at / "data/Trash"
random.seed(140)
print("way,run,in takes,in trash,lost or doubled")
for way in ("gio", "own rules"):
    env = {**os.environ, "PATH": os.environ["PATH"] if way == "gio" else "/nowhere"}
    for i in range(times):
        shutil.rmtree(at, ignore_errors=True)
        takes = at / "shorts/takes/solo"
        names = [f"take-{n:02}" for n in range(31)]
        for n in names:
            (takes / n).mkdir(parents=True)
            (takes / n / "take.json").write_text(json.dumps({"keeper": n == names[0]}))
            (takes / n / "rig.wav").write_bytes(b"x" * 50_000)
        k = takes / names[0]
        (k / "short.mp4").write_bytes(b"mp4")
        qc.write(k, {"ok": True, "rule": qc.RULE, "problems": []})
        filming.sessions_dir().mkdir(parents=True)
        (filming.sessions_dir() / "s.json").write_text(json.dumps({"state": "rendering", "keeper": str(k), "others": [str(takes / n) for n in names[1:]]}))
        p = subprocess.Popen(RUN, env=env, stderr=subprocess.DEVNULL, start_new_session=True)
        goal = random.randint(1, 25)
        while p.poll() is None and (len(os.listdir(trash / "files")) if (trash / "files").is_dir() else 0) < goal:
            pass
        time.sleep(random.uniform(0, 0.01))
        try:
            os.killpg(p.pid, signal.SIGKILL)  # gio in the middle of its work too
        except ProcessLookupError:
            pass
        p.wait()
        here = there = bad = 0
        for n in names[1:]:
            a, b = takes / n, trash / "files" / n
            if a.is_dir() == b.is_dir() or (a if a.is_dir() else b).joinpath("rig.wav").stat().st_size != 50_000 or (b.is_dir() and not (trash / f"info/{n}.trashinfo").is_file()):
                bad += 1
            here, there = here + a.is_dir(), there + b.is_dir()
        print(f"{way},{i},{here},{there},{bad}", flush=True)
shutil.rmtree(at, ignore_errors=True)
