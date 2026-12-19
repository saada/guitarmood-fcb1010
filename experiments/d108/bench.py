"""The live judge's budget on the rig: rigd at quantum 512 on the bench ports, the JP70 DI looped into
it, the judge off and on in alternating phases. Run from guitarmood/ (it needs PySide6):

  cd guitarmood && uv run python ../experiments/d108/bench.py OUT_DIR [PHASE_S] [PHASES]

1. Refuses if anything of the owner's runs (D97's owner_busy). rigd from this checkout's build (else
   the launcher's binary, read only) runs --silent as the user unit `rigd-dlive`, on a copy of the
   live config; the guitar is unlinked from it.
2. One persistent pw-play node (`dlive-play`) plays di-ref.wav + di-palm-b.wav looped into
   rigd-front:in and rigd-bus:di, and into one persistent pw-record node (`dlive-cap`): the stand-in
   for the guitar source that practice_coach.Capture records (same format, same quantum).
3. The `live` bridge (live_bridge.Live, its real worker process at idle class) listens through that
   capture, with a stand-in player whose position follows the loop (the WAV's own onsets as the tab).
   Phases of PHASE_S s alternate off/on (off first). Per phase: xruns (pw-top ERR deltas, every rigd
   node and the driver), B/Q, this process's CPU, the worker's CPU, notes judged, pluck -> judged.
4. mpv's output delay against its time-pos (the songTime compensation): mpv plays clicks into a
   recorder node only (never the speakers), time-pos polled; the clicks' arrival against it.
Everything started is stopped at the end. Nothing goes to the FCB; ~/.config and ~/Music/fcb-rig are
only read."""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/d97"))
import bench as d97  # noqa: E402  (owner_busy, Top, wait_port, links, sh, read_wav, write_wav, temp, mhz)

d97.UNIT = "rigd-dlive"
RATE = 48000
Q = 512
DIS = [Path.home() / "Music/fcb-rig/di-ref.wav", Path.home() / "Music/fcb-rig/di-palm-b.wav"]


def cpu_of(pid):
    try:
        f = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError, ValueError):
        return None


def self_cpu():
    t = os.times()
    return t.user + t.system


def driver_of(node="rigd-front"):
    """Which driver node runs `node`, from pw-top -b (followers are printed after their driver)."""
    try:
        out = subprocess.run(["pw-top", "-b", "-n", "2"], capture_output=True, text=True, timeout=8).stdout
    except subprocess.TimeoutExpired:
        return None
    drv, found = None, None
    for line in out.splitlines():
        p = line.split()
        if len(p) < 10 or not p[1].isdigit():
            continue
        if p[-2] not in ("+", "="):
            drv = p[-1]
        elif p[-1] == node:
            found = drv
    return found


class LoopPlayer:
    """The record's position: the DI loop's, from when the player node was linked."""

    def __init__(self, length):
        self.length, self.t0 = length, None
        self.paused = None

    def position(self):
        return None if self.t0 is None else (time.monotonic() - self.t0) % self.length

    def command(self, *cmd):
        pass

    def play(self):
        pass

    def alive(self):
        return True


def mpv_out_delay(out, seconds=12):
    """mpv (jack ao, the rig's quantum) plays a click every 0.5 s into a recorder node; time-pos is
    polled. -> the median of (when a click reached the recorder) - (when time-pos said it played)."""
    import practice_coach as pc
    clicks = np.zeros(int(seconds * RATE), np.float32)
    burst = (0.5 * np.sin(2 * np.pi * 1500 * np.arange(144) / RATE) * np.hanning(144)).astype(np.float32)
    marks = np.arange(1.0, seconds - 1, 0.5)
    for m in marks:
        clicks[int(m * RATE):int(m * RATE) + 144] = burst
    wav = out / "clicks.wav"
    d97.write_wav(wav, clicks)
    cap = pc.Capture(cmd=["pw-record", "-P", "{ node.name = dlive-mpvout node.autoconnect = false }", "--rate", "48000",
                          "--channels", "1", "--format", "f32", "--latency", str(Q), "--raw", "-"])
    d97.wait_port("dlive-mpvout:input_MONO", "-i")
    got = []  # (arrival, end index, chunk)
    cap.listen(lambda at, x, end: got.append((at, end, x.copy())))
    sock = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "dlive-mpv.sock"
    mpv = subprocess.Popen(["mpv", "--no-config", "--no-video", "--no-terminal", f"--input-ipc-server={sock}",
                            "--ao=jack", "--jack-name=dlive-mpv", "--jack-port=dlive-mpvout", "--jack-autostart=no",
                            "--pause", str(wav)], env={**os.environ, "PIPEWIRE_QUANTUM": f"{Q}/48000"},
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    import socket as so
    s = None
    for _ in range(100):
        try:
            s = so.socket(so.AF_UNIX)
            s.connect(str(sock))
            break
        except OSError:
            time.sleep(0.05)
    f = s.makefile("rwb")

    def cmd(*c):
        f.write((json.dumps({"command": list(c)}) + "\n").encode())
        f.flush()
        while True:
            r = json.loads(f.readline())
            if "event" not in r:
                return r.get("data")
    time.sleep(1.0)
    seen, police = set(), threading.Event()

    def guard():  # mpv opens its ports when it unpauses: only ever into the recorder, never the speakers
        while not police.is_set():
            for a, b in d97.links():
                if a.startswith("dlive-mpv:") or b.startswith("dlive-mpv:"):
                    seen.add(f"{a} -> {b}")
                    if not (b.startswith("dlive-mpvout:") or a.startswith("dlive-mpvout:")):
                        d97.sh("pw-link", "-d", a, b)
            police.wait(0.05)
    threading.Thread(target=guard, daemon=True).start()
    polls = []
    cmd("set_property", "pause", False)
    end = time.monotonic() + seconds - 0.5
    while time.monotonic() < end:
        p = cmd("get_property", "time-pos")
        polls.append((time.monotonic(), p))
        time.sleep(0.01)
    try:
        cmd("quit")
    except (OSError, ValueError):
        pass
    mpv.wait(5)
    police.set()
    cap.close()
    sock.unlink(missing_ok=True)
    wav.unlink()
    # the recorder's sample clock (earliest-arrival line) and the clicks in it
    import live_judge as lj
    sc = lj.SampleClock(span=1e9)
    for at, e, _ in got:
        sc.add(at, e)
    x = np.concatenate([c for _, _, c in got]) if got else np.zeros(0)
    base = got[0][1] - len(got[0][2]) if got else 0
    idx, last = [], -10 ** 9
    for i in np.flatnonzero(np.abs(x) > 0.05):
        if i - last > RATE // 4:
            idx.append(i)
        last = i
    pp = [(t, p) for t, p in polls if p is not None]
    T = np.array([t for t, _ in pp])
    P = np.array([p for _, p in pp])
    began = np.median(T - P)  # time-pos's own line: position p "plays" at began + p
    arr = np.array([sc.time_of(base + i) for i in idx])
    k = np.round((arr - began - 1.0) / 0.5)  # which click (mark 1.0 + 0.5 k)
    expect = began + 1.0 + 0.5 * k
    d = (arr - expect) * 1000
    return {"clicks": len(idx), "polls": len(pp), "out_delay_ms_median": round(float(np.median(d)), 1) if len(d) else None,
            "out_delay_ms_p10_p90": [round(float(v), 1) for v in np.percentile(d, [10, 90])] if len(d) else None,
            "timepos_jitter_ms_sd": round(float(np.std(T - P - began) * 1000), 2),
            "mpv_links": sorted(seen)}


def main():
    args = sys.argv[1:]
    out = Path(args[0])
    phase_s = int(args[1]) if len(args) > 1 else 60
    phases = int(args[2]) if len(args) > 2 else 4
    out.mkdir(parents=True, exist_ok=True)
    me = {str(os.getpid()), str(os.getppid())}  # this bench runs from guitarmood/'s venv: not the owner's
    busy = {k: "\n".join(l for l in v.splitlines() if l.split(maxsplit=1)[0] not in me)
            for k, v in d97.owner_busy().items()}
    busy = {k: v for k, v in busy.items() if v}
    if busy:
        sys.exit(f"something of the owner's is running, not starting: {busy}")
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication([])
    import live_judge as lj
    import practice_coach as pc
    from guitarmood import live_bridge
    # the DI loop, and its own onsets as the tab (each read's pitch, its likeliest string)
    di = np.concatenate([lj.read_wav(p) for p in DIS])
    length = len(di) / RATE
    total = phase_s * phases + 40
    wav = out / "loop.wav"
    d97.write_wav(wav, np.tile(di, int(total / length) + 1)[: int(total * RATE)])
    ons, _ = lj.onsets(di)
    tab = [{"id": f"o{k}", "t": round(o["i"] / RATE, 4), "d": 0.1, "midi": int(round(o["midi"])) if o["midi"] else 52,
            "string": lj.string_guess(o["midi"]) or 3, "fret": 0} for k, o in enumerate(ons)]
    rigd = ROOT / "rig-host/target/release/rigd"
    if not rigd.exists():
        rigd = Path.home() / "Projects/fcb1010-biasfx2/.claude/worktrees/linux-wine-support/rig-host/target/release/rigd"
    cfg = json.loads(d97.LIVE_CFG.read_text())
    cfg["record_dir"] = str(out / "takes")
    (out / "rigd").mkdir(exist_ok=True)
    cfg_path = out / "rigd/config.json"
    cfg_path.write_text(json.dumps(cfg, indent=1))
    summary = {"q": Q, "phase_s": phase_s, "phases": phases, "rigd": str(rigd), "tab_notes": len(tab),
               "loop_s": round(length, 2), "temp_start": d97.temp(), "load1_start": os.getloadavg()[0],
               "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    procs, cap, lv = [], None, None
    top = d97.Top()
    top.start()
    samples, stop_s = [], threading.Event()

    def sampler():
        while not stop_s.wait(5):
            samples.append((round(top.now(), 1), d97.temp(), round(d97.mhz()), os.getloadavg()[0]))
    threading.Thread(target=sampler, daemon=True).start()
    try:
        subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={d97.UNIT}",
                        f"--setenv=PIPEWIRE_QUANTUM={Q}/48000", str(rigd), "run", str(cfg_path), "--silent"], check=True)
        d97.wait_port("rigd-bus:out_l")
        d97.wait_port("rigd-harmony:out_l")
        time.sleep(6)
        for a, b in d97.links():
            if b in ("rigd-front:in", "rigd-bus:di"):
                d97.sh("pw-link", "-d", a, b)
        cap = pc.Capture(cmd=["pw-record", "-P", "{ node.name = dlive-cap node.autoconnect = false }", "--rate", "48000",
                              "--channels", "1", "--format", "f32", "--latency", str(Q), "--raw", "-"])
        d97.wait_port("dlive-cap:input_MONO", "-i")
        # the Scarlett clocks the graph, as when the owner plays (D109): one recorder to nowhere takes its
        # input 1 and the bus; without it PipeWire's Dummy-Driver may run the rig
        clock = subprocess.Popen(["pw-record", "--channels", "2", "--channel-map", "AUX0,AUX1", "--format", "f32",
                                  "--latency", f"{Q}/48000", "--raw", "-P",
                                  "{ node.name = dlive-clock node.autoconnect = false }", "-"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(clock)
        d97.wait_port("dlive-clock:input_AUX0", "-i")
        d97.sh("pw-link", "alsa_input.hw_USB_0:capture_AUX0", "dlive-clock:input_AUX0")
        d97.sh("pw-link", "rigd-bus:out_l", "dlive-clock:input_AUX1")
        summary["driver"] = driver_of()
        player = LoopPlayer(length)
        pm = type("PM", (), {})()
        pm.player, pm.capture, pm.speed, pm.passes = player, cap, 1.0, None
        pm.now = {"key": "bench", "section": {"name": "bench", "record": "loop.wav", "cue": 0.0, "end": length},
                  "a": 0.0, "first": 0.0, "b": length, "loop": None}
        pm.notify = lambda text: print("notify:", text, flush=True)
        live_bridge.notes.section_notes = lambda s, lead=0.0, part="all": {"notes": tab}
        lv = live_bridge.Live(practice=lambda: pm, round_trip=lambda: 35.0, state_path=out / "live-state.json")
        lv._saved["latency_s_per_speed"] = -0.03  # a guess: calibration replaces it after the first whole pass
        judged, passes = [], []
        lv.noteJudged.connect(lambda e: judged.append((time.monotonic(), e)))
        lv.passEnded.connect(lambda s: passes.append((time.monotonic(), s)))
        play = subprocess.Popen(["pw-play", "--latency", f"{Q}/48000", "-P",
                                 "{ node.name = dlive-play node.autoconnect = false }", str(wav)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(play)
        d97.wait_port("dlive-play:output_MONO")
        for dst in ("rigd-front:in", "rigd-bus:di", "dlive-cap:input_MONO"):
            d97.sh("pw-link", "dlive-play:output_MONO", dst)
        player.t0 = time.monotonic()
        end = time.monotonic() + 10
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.02)
        rows = []
        for k in range(phases):
            on = k % 2 == 1
            if on:
                lv.start()
            rpid = d97.sh("systemctl", "--user", "show", "-p", "MainPID", "--value", d97.UNIT).strip()
            t0, c0, j0, r0 = top.now(), self_cpu(), len(judged), cpu_of(rpid)
            w0 = None
            end = time.monotonic() + phase_s
            while time.monotonic() < end:
                app.processEvents()
                if on and w0 is None and lv._worker is not None:
                    w0 = (cpu_of(lv._worker.pid), time.monotonic())
                time.sleep(0.02)
            t1, c1, r1 = top.now(), self_cpu(), cpu_of(rpid)
            wcpu = None
            if on and w0 is not None and lv._worker is not None:
                wcpu = (cpu_of(lv._worker.pid) - w0[0]) / (time.monotonic() - w0[1])
            lat = sorted(lv._decide)
            seg = [e for _, e in judged[j0:]]
            if on:
                lv.stop()
            win = top.since(t0 + 2, t1)
            names = sorted({n for _, t in win for n in t})

            def err(n):
                v = [t[n]["err"] for _, t in win if n in t]
                return (v[-1] - v[0]) if len(v) > 1 else None

            def bq(n):
                v = [t[n]["bq"] for _, t in win if n in t and t[n]["bq"] == t[n]["bq"]]
                return round(float(np.mean(v)), 3) if v else None
            rows.append({"phase": k, "judge": "on" if on else "off", "seconds": round(t1 - t0, 1),
                         "self_cpu_pct": round(100 * (c1 - c0) / (t1 - t0), 2),
                         "worker_cpu_pct": None if wcpu is None else round(100 * wcpu, 2),
                         "rigd_cpu_pct": None if None in (r0, r1) else round(100 * (r1 - r0) / (t1 - t0), 1),
                         "err": {n: err(n) for n in names}, "bq": {n: bq(n) for n in names if n.startswith("rigd")},
                         "judged": len(seg), "verdicts": {v: sum(1 for e in seg if e["verdict"] == v) for v in lj.VERDICTS},
                         "decide_ms_median": round(1000 * lat[len(lat) // 2], 1) if lat else None,
                         "decide_ms_p90": round(1000 * lat[int(0.9 * (len(lat) - 1))], 1) if lat else None,
                         "dropped_chunks": lv._dropped, "temp": d97.temp(), "load1": os.getloadavg()[0]})
            print(json.dumps(rows[-1]), flush=True)
        summary["phases_rows"] = rows
        summary["passes"] = [s for _, s in passes]
        # every judgement's pluck -> judged, and on-time hits apart from held (early/late) ones
        dec = [(e["verdict"], 1000 * (e["at"] - e["pluck_at"])) for _, e in judged if e.get("pluck_at") is not None]
        for name, sel in (("all", dec), ("hit", [d for d in dec if d[0] == "hit"]),
                          ("early_late", [d for d in dec if d[0] in ("early", "late")]),
                          ("wrong", [d for d in dec if d[0] == "wrong"])):
            v = sorted(x for _, x in sel)
            summary[f"decide_ms_{name}"] = {"n": len(v), "median": round(v[len(v) // 2], 1) if v else None,
                                             "p90": round(v[int(0.9 * (len(v) - 1))], 1) if v else None,
                                             "max": round(v[-1], 1) if v else None}
        with open(out / "judged.csv", "w") as f:
            f.write("monotonic,pass,id,t,verdict,dt_ms,cents,pluck_to_judged_ms\n")
            for at, e in judged:
                f.write(f"{at:.4f},{e['pass']},{e['id']},{e['t']},{e['verdict']},{e['dt_ms']},{e['cents']},"
                        f"{'' if e.get('pluck_at') is None else round(1000 * (e['at'] - e['pluck_at']), 1)}\n")
    finally:
        if lv is not None:
            lv.stop()
        if cap is not None:
            cap.close()
        for p in procs:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
        d97.stop_unit()
        stop_s.set()
        top.proc.terminate()
        import shutil
        shutil.rmtree(out / "takes", ignore_errors=True)
        wav.unlink(missing_ok=True)
    try:
        summary["mpv"] = mpv_out_delay(out)
    except Exception as e:  # noqa: BLE001 - reported
        summary["mpv"] = {"error": str(e)}
    summary["thermal"] = samples
    summary["temp_end"] = d97.temp()
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k not in ("phases_rows", "passes", "thermal")}, indent=1))


if __name__ == "__main__":
    main()
