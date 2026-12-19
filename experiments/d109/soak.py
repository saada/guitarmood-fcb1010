# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""D109 soak: rigd at the quantum RIG_QUANTUM picks (qtractor_rig.QUANTUM), the JP70 DI looped into it,
preset switches into rigd's FCB port, on the bench ports only.

  RIG_QUANTUM=256 uv run experiments/d109/soak.py OUT_DIR SECONDS [--pc-every S] [--load] [--tag NAME]

1. Refuses if anything of the owner's runs. rigd (this checkout's build, else the launcher's binary, read
   only) runs --silent as the user unit `rigd-d109` with PIPEWIRE_QUANTUM=Q/48000, exactly as `up` starts
   it, on a copy of the live config (~/Music/fcb-rig/rigd/config.json is only read); the guitar is unlinked.
2. One persistent pw-play node (`d109-play`) plays di-ref.wav + di-palm-b.wav looped into rigd-front:in
   and rigd-bus:di. Every S s (default 10) a Program Change from the rig's own presets goes into rigd's FCB
   port (qtractor_rig.qtractor_port(), aseqsend, as D10/D97); halfway between, an effect CC alone (the
   switch that changes a param). --load adds D97's OBS stand-in: a pw-record of rigd-bus:out_l/r and an
   x264 veryfast 720p60 encode of a synthetic picture. A recorder node (`d109-clock`, to nowhere) takes the
   Scarlett's input 1 and the bus, so the Scarlett clocks the rig as when the owner plays.
3. pw-top -b: ERR deltas per minute and B/Q per rigd node and the driver; which driver runs the rig;
   rigd's CPU; temperature, clock and load every 5 s; `Loaded preset:` lines counted in TONE3000.log
   (counted only, never printed). Everything started is stopped at the end.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments/d97"))
import bench as d97  # noqa: E402
import qtractor_rig as qr  # noqa: E402

d97.UNIT = "rigd-d109"
RATE = 48000
DIS = [Path.home() / "Music/fcb-rig/di-ref.wav", Path.home() / "Music/fcb-rig/di-palm-b.wav"]
LOG = Path.home() / ".config/TONE3000/TONE3000.log"
PCS = [34, 33, 36, 35, 37, 0, 1, 3, 5, 18]  # rig.py show: banks 0-3's presets
CCS = [(30, 127), (30, 0), (31, 127), (31, 0)]  # delay / chorus on and off, CCs alone


def cpu_of(pid):
    try:
        f = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError, ValueError):
        return None


def driver_of(node="rigd-front"):
    """Which driver node runs `node`, from one pw-top -b table (followers are printed after their driver)."""
    try:
        out = subprocess.run(["pw-top", "-b", "-n", "2"], capture_output=True, text=True, timeout=8).stdout
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
    drv, found = None, None
    for line in out.splitlines():
        p = line.split()
        if len(p) < 10 or not p[1].isdigit():
            continue
        follower = p[-2] in ("+", "=")
        if not follower:
            drv = p[-1]
        elif p[-1] == node:
            found = drv
    return found


def main():
    args = sys.argv[1:]
    load = "--load" in args
    every = float(args[args.index("--pc-every") + 1]) if "--pc-every" in args else 10.0
    tag = args[args.index("--tag") + 1] if "--tag" in args else ""
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--pc-every", "--tag"))]
    out, seconds = Path(pos[0]), int(pos[1])
    q = qr.QUANTUM
    out.mkdir(parents=True, exist_ok=True)
    me = {str(os.getpid()), str(os.getppid())}
    busy = {k: "\n".join(l for l in v.splitlines() if l.split(maxsplit=1)[0] not in me)
            for k, v in d97.owner_busy().items()}
    busy = {k: v for k, v in busy.items() if v}
    if busy:
        sys.exit(f"something of the owner's is running, not starting: {busy}")
    run = f"q{q}-{seconds}s" + ("-load" if load else "") + (f"-{tag}" if tag else "")
    di = np.concatenate([d97.read_wav(p)[0][:, 0] for p in DIS]).astype(np.float32)
    wav = out / f"loop-{run}.wav"
    total = seconds + 30
    d97.write_wav(wav, np.tile(di, int(total * RATE / len(di)) + 1)[: int(total * RATE)])
    rigd = ROOT / "rig-host/target/release/rigd"
    if not rigd.exists():
        rigd = Path.home() / "Projects/fcb1010-biasfx2/.claude/worktrees/linux-wine-support/rig-host/target/release/rigd"
    cfg = json.loads(d97.LIVE_CFG.read_text())
    cfg["record_dir"] = str(out / "takes")
    (out / "rigd").mkdir(exist_ok=True)
    cfg_path = out / "rigd/config.json"
    cfg_path.write_text(json.dumps(cfg, indent=1))
    summary = {"run": run, "q": q, "seconds": seconds, "load": load, "pc_every_s": every, "rigd": str(rigd),
               "temp_start": d97.temp(), "load1_start": os.getloadavg()[0], "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    procs = []
    top = d97.Top()
    top.start()
    samples, stop_s = [], threading.Event()

    def sampler():
        t0 = time.monotonic()
        while not stop_s.wait(5):
            samples.append((round(time.monotonic() - t0, 1), d97.temp(), round(d97.mhz()), os.getloadavg()[0]))
    threading.Thread(target=sampler, daemon=True).start()
    sent = []
    try:
        subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={d97.UNIT}",
                        f"--setenv=PIPEWIRE_QUANTUM={q}/48000", str(rigd), "run", str(cfg_path), "--silent"], check=True)
        d97.wait_port("rigd-bus:out_l")
        d97.wait_port("rigd-harmony:out_l")
        time.sleep(6)
        for a, b in d97.links():
            if b in ("rigd-front:in", "rigd-bus:di"):
                d97.sh("pw-link", "-d", a, b)
        port = None
        for _ in range(40):
            if port := qr.qtractor_port():
                break
            time.sleep(0.25)
        summary["fcb_port"] = port
        lat = f"{q}/48000"
        # the Scarlett runs the rig's graph as when the owner plays (guitar in, speakers out): with --silent and
        # the guitar unlinked nothing ties rigd to it, and PipeWire's Dummy-Driver would clock it instead.
        # One recorder takes its input 1 and the bus into nowhere: no sound, the device's clock.
        clock = subprocess.Popen(["pw-record", "--channels", "2", "--channel-map", "AUX0,AUX1", "--format", "f32",
                                  "--latency", lat, "--raw", "-P", "{ node.name = d109-clock node.autoconnect = false }", "-"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(clock)
        d97.wait_port("d109-clock:input_AUX0", "-i")
        d97.sh("pw-link", "alsa_input.hw_USB_0:capture_AUX0", "d109-clock:input_AUX0")
        d97.sh("pw-link", "rigd-bus:out_l", "d109-clock:input_AUX1")
        if load:
            obs = subprocess.Popen(["pw-record", "--channels", "2", "--format", "f32", "--latency", lat, "-P",
                                    "{ node.name = d109-obs node.autoconnect = false }", str(out / f"obs-{run}.wav")],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            procs.append(obs)
            d97.wait_port("d109-obs:input_FL", "-i")
            d97.sh("pw-link", "rigd-bus:out_l", "d109-obs:input_FL")
            d97.sh("pw-link", "rigd-bus:out_r", "d109-obs:input_FR")
            enc = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-re", "-f", "lavfi", "-i",
                                    f"testsrc2=size=1280x720:rate=60:duration={seconds + 20}", "-c:v", "libx264",
                                    "-preset", "veryfast", "-b:v", "6M", "-f", "null", "-"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            procs.append(enc)
        play = subprocess.Popen(["pw-play", "--latency", lat, "-P", "{ node.name = d109-play node.autoconnect = false }",
                                 str(wav)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(play)
        d97.wait_port("d109-play:output_MONO")
        for dst in ("rigd-front:in", "rigd-bus:di"):
            d97.sh("pw-link", "d109-play:output_MONO", dst)
        time.sleep(4)
        summary["driver"] = driver_of()
        log = open(LOG, errors="replace")
        log.seek(0, 2)
        loaded = 0
        pid = d97.sh("systemctl", "--user", "show", "-p", "MainPID", "--value", d97.UNIT).strip()
        T0, c0, m0 = top.now(), cpu_of(pid), time.monotonic()
        k = 0
        nxt = time.monotonic() + every / 2
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if time.monotonic() >= nxt and port:
                if k % 2 == 0:
                    pc = PCS[(k // 2) % len(PCS)]
                    subprocess.run(["aseqsend", "-p", port, "C0", f"{pc:02X}"], check=True)
                    sent.append((round(top.now() - T0, 2), "pc", pc))
                else:
                    cc, v = CCS[(k // 2) % len(CCS)]
                    subprocess.run(["aseqsend", "-p", port, "B0", f"{cc:02X}", f"{v:02X}"], check=True)
                    sent.append((round(top.now() - T0, 2), "cc", f"{cc}={v}"))
                k += 1
                nxt += every / 2
            for line in iter(log.readline, ""):
                loaded += "Loaded preset:" in line
            if play.poll() is not None:
                summary["player_ended_early"] = True
                break
            time.sleep(0.05)
        T1, c1, m1 = top.now(), cpu_of(pid), time.monotonic()
        time.sleep(0.5)
        for line in iter(log.readline, ""):
            loaded += "Loaded preset:" in line
        log.close()
        summary["preset_loads_logged"] = loaded
        summary["rigd_cpu_pct"] = None if None in (c0, c1) else round(100 * (c1 - c0) / (m1 - m0), 1)
        if any(d97.owner_busy()[n] for n in ("qtractor", "TONE3000")):
            summary["owner_started_something"] = True
        rows = top.since(T0, T1)
        names = sorted({n for _, t in rows for n in t})

        def err_delta(n):
            v = [t[n]["err"] for _, t in rows if n in t]
            return (v[-1] - v[0]) if len(v) > 1 else None

        def bq(n):
            v = [t[n]["bq"] for _, t in rows if n in t and t[n]["bq"] == t[n]["bq"]]
            return {"mean": round(float(np.mean(v)), 3), "p99": round(float(np.percentile(v, 99)), 3),
                    "max": round(float(np.max(v)), 3)} if v else None
        crit = []
        for _, t in rows:
            try:
                c = t["rigd-front"]["bq"] + max(t[i]["bq"] for i in ("rigd-heavy", "rigd-clean", "rigd-harmony")) \
                    + t["rigd-bus"]["bq"]
            except KeyError:
                continue
            if c == c:
                crit.append(c)
        with open(out / f"pwtop-{run}.csv", "w") as f:
            f.write("t_s,node,err,bq\n" + "".join(f"{tt - T0:.1f},{n},{v['err']},{v['bq']}\n"
                                                  for tt, t in rows for n, v in sorted(t.items())))
        minutes = (T1 - T0) / 60
        summary["window_s"] = round(T1 - T0, 1)
        summary["err"] = {n: err_delta(n) for n in names}
        summary["xruns_per_min"] = {n: round(v / minutes, 3) for n, v in summary["err"].items() if v is not None}
        summary["bq"] = {n: bq(n) for n in names if n.startswith("rigd")}
        summary["critical_path"] = {"mean": round(float(np.mean(crit)), 3), "p99": round(float(np.percentile(crit, 99)), 3),
                                    "max": round(float(np.max(crit)), 3), "n": len(crit)} if crit else None
        summary["quant_seen"] = sorted({t[n]["q"] for _, t in rows for n in t if n.startswith("rigd")})
        per_min = {}
        for n in names:
            v = [(tt, t[n]["err"]) for tt, t in rows if n in t]
            if len(v) > 1:
                per_min[n] = [int(b[1] - a[1]) for a, b in zip(v[::60], v[60::60])]
        summary["err_per_minute"] = per_min
        summary["switches"] = {"pc": sum(1 for s in sent if s[1] == "pc"), "cc": sum(1 for s in sent if s[1] == "cc")}
        if load and (out / f"obs-{run}.wav").exists():
            summary["obs_take_mb"] = round((out / f"obs-{run}.wav").stat().st_size / 1e6, 1)
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
        jpid = d97.sh("systemctl", "--user", "show", "-p", "MainPID", "--value", d97.UNIT).strip()
        d97.stop_unit()
        stop_s.set()
        top.proc.terminate()
        shutil.rmtree(out / "takes", ignore_errors=True)
        wav.unlink(missing_ok=True)
        (out / f"obs-{run}.wav").unlink(missing_ok=True)
    journal = d97.sh("journalctl", "--user", "-u", d97.UNIT, "--since", summary["started"], "--no-pager", "-o", "cat")
    (out / f"journal-{run}.txt").write_text(journal)
    summary["journal_lines"] = len(journal.splitlines())
    summary["journal_xrun_lines"] = sum(1 for l in journal.splitlines() if "xrun" in l.lower())
    summary["sent"] = sent
    summary["temp_end"] = d97.temp()
    summary["thermal"] = {"max_c": max((s[1] for s in samples), default=None),
                          "mean_c": round(float(np.mean([s[1] for s in samples])), 1) if samples else None,
                          "mean_mhz": round(float(np.mean([s[2] for s in samples]))) if samples else None,
                          "load1_mean": round(float(np.mean([s[3] for s in samples])), 2) if samples else None}
    with open(out / f"thermal-{run}.csv", "w") as f:
        f.write("t_s,temp_c,mean_mhz,load1\n" + "".join(f"{a},{b},{c},{d}\n" for a, b, c, d in samples))
    with open(out / "runs.jsonl", "a") as f:
        f.write(json.dumps(summary) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "sent"}, indent=1), flush=True)


if __name__ == "__main__":
    main()
