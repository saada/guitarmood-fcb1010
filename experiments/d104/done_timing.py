# /// script
# requires-python = ">=3.10"
# ///
"""D104: from DONE FOR TODAY to every queued job finished and the recap on screen, with synthetic jobs.

The real studio.worker (its loop, its rig-live wait, pausable's SIGSTOP/SIGCONT) works a temp queue of
two jobs whose "Demucs" is `sleep JOB_S`: one already running (frozen while the rig is live), one
waiting. The rig is a flag (SIMULATED: no rigd stops, so its own shutdown time isn't in here).

  before  D101's studio.py (git 4e7c883, loaded from `git show`): the worker notices the rig closed at its next poll (5 s) and a frozen job at its next
          2 s check; no recap exists (the owner had to quit GuitarMood for the rig to close at all).
  after   D104: GuitarMood's Session bridge (real Qt timers, POLL_MS) calls studio.wake() when the rig
          is down, the worker's nap() returns at once, and the recap shows when the queue is empty.

Run from the repo: uv run --project guitarmood python experiments/d104/done_timing.py [trials]
-> experiments/d104/done_timing.csv
"""

import csv
import importlib.util
import os
import subprocess
import random
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(REPO), str(REPO / "guitarmood" / "src")]
os.environ["SHORTS_NO_WORKER"] = "1"  # the bench runs its own worker thread
os.environ["GUITARMOOD_SESSION_NO_WATCH"] = "1"

from PySide6.QtCore import QCoreApplication  # noqa: E402

import practice  # noqa: E402
import render  # noqa: E402
import studio  # noqa: E402
from guitarmood import session_bridge as sb  # noqa: E402

JOB_S = 3.0


def d101_studio():
    """studio.py as D101 left it: the same queue, its plain sleeps."""
    src = subprocess.run(["git", "-C", str(REPO), "show", "4e7c883:studio.py"], capture_output=True, text=True,
                         check=True).stdout
    path = Path(tempfile.mkdtemp(prefix="d104-studio-")) / "studio_d101.py"
    path.write_text(src)
    spec = importlib.util.spec_from_file_location("studio_d101", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


STUDIOS = {"before": d101_studio(), "after": studio}
POLL = 5.0  # studio.worker's default poll


def trial(case, app, n):
    studio = STUDIOS[case]
    tmp = Path(tempfile.mkdtemp(prefix="d104-done-"))
    practice.SECTION = tmp / "shorts" / "section.json"
    practice.SECTION.parent.mkdir(parents=True)
    live = threading.Event()
    live.set()

    def separate(record, work, progress, rig_live, poll):
        log = (work / "sleep.log").open("w+b")
        try:
            studio.pausable(["sleep", str(JOB_S)], log, work, lambda paused: progress(0.5, "paused: the rig is live" if paused else ""),
                            rig_live=rig_live, poll=poll)
        finally:
            log.close()
        return {}

    studio.record_path = lambda sid: tmp / "record.flac"
    studio.adopt = lambda sid, stems: {"backing": "synthetic"}
    studio.song = lambda sid: {"title": sid}
    studio.notify = lambda *a, **k: None
    for i, sid in enumerate(("synthetic-a", "synthetic-b")):
        studio._write_job(sid, id=sid, kind="backing", state="waiting", progress=0.0, queued=time.time() + i)
    done_ev = threading.Event()
    err = []

    def work():
        try:
            studio.worker(rig_live=live.is_set, separate=separate, poll=POLL, notify=lambda *a: None)
        except BaseException as e:  # noqa: BLE001 - the bench says so
            err.append(e)
            raise
        finally:
            done_ev.set()
    w = threading.Thread(target=work, daemon=True)
    w.start()
    # the owner plays a while: the first job is frozen mid-run, the second waits; "done" comes at a random phase
    time.sleep(1.0 + random.uniform(0, POLL))
    row = {"case": case, "trial": n, "job_s": JOB_S, "jobs": 2, "compute_s": 2 * JOB_S}
    t0 = time.monotonic()
    if case == "before":
        live.clear()  # the owner quit GuitarMood; the worker finds out by itself
        while not done_ev.is_set():
            app.processEvents()
            time.sleep(0.01)
        row["jobs_done_s"] = round(time.monotonic() - t0, 2)
        row["recap_s"] = ""
    else:
        render.takes = lambda *a, **k: []
        s = sb.Session(stop_rig=live.clear, start_rig=lambda press: None, no_rig=True,
                       log_path=tmp / "shorts" / "practice-log.jsonl")
        s.done("button")
        while s.state["phase"] != "recap":
            app.processEvents()
            if done_ev.is_set() and "jobs_done_s" not in row:
                row["jobs_done_s"] = round(time.monotonic() - t0, 2)
            time.sleep(0.01)
        row["recap_s"] = round(time.monotonic() - t0, 2)
        row["finished_s_shown"] = s.state["finished_s"]
        s.shutdown()
    if err:
        raise SystemExit(f"worker failed: {err[0]!r}")
    states = [j["state"] for j in studio.jobs()]
    assert states == ["done", "done"], states
    row["overhead_s"] = round(row["jobs_done_s"] - row["compute_s"], 2)
    w.join(5)
    return row


def main():
    trials = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    app = QCoreApplication.instance() or QCoreApplication([])
    random.seed(102)
    rows = [trial(case, app, n) for n in range(trials) for case in ("before", "after")]
    out = HERE / "done_timing.csv"
    keys = ["case", "trial", "jobs", "job_s", "compute_s", "jobs_done_s", "overhead_s", "recap_s", "finished_s_shown"]
    with out.open("w", newline="") as f:
        wr = csv.DictWriter(f, keys)
        wr.writeheader()
        wr.writerows(rows)
    for case in ("before", "after"):
        rs = [r for r in rows if r["case"] == case]
        ov = sorted(r["overhead_s"] for r in rs)
        rc = sorted(r["recap_s"] for r in rs if r["recap_s"] != "")
        print(case, "overhead median", ov[len(ov) // 2], "max", ov[-1],
              *(["recap median", rc[len(rc) // 2], "max", rc[-1]] if rc else []))
    print(out)


if __name__ == "__main__":
    main()
