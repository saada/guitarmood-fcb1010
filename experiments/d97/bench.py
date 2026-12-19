# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""D97 bench: rigd at a quantum with a recording load, on the bench ports only.

  uv run experiments/d97/bench.py OUT_DIR Q SECONDS [--load] [--fallback] [--rigd PATH] [--tag NAME]

1. Copies the live rigd config (~/Music/fcb-rig/rigd/config.json, read only) to OUT_DIR with the
   guitar ports export.py writes now (qtractor_rig.guitar_ports: raw capture channel, then the split)
   and takes recorded under OUT_DIR, and starts rigd --silent as the user unit `rigd-d97` at Q.
2. The guitar check: which port rigd linked into rigd-front:in / rigd-bus:di (pw-link -l), its
   journal line, PipeWire's reported latency on those ports, and 20 s of the raw and the split port
   recorded side by side in one node (their lag by cross-correlation, and their level).
3. The guitar is unlinked; one persistent pw-play node plays click bursts (10 s, stage lags) then
   the DI looped for SECONDS into rigd-front:in + rigd-bus:di, and one persistent pw-record node
   records the reference and the rig's taps. With --load, a second pw-record node records
   rigd-bus:out_l/r to a WAV the whole time (OBS's JACK source, D36), and ffmpeg encodes a
   synthetic 720p60 camera picture with x264 veryfast in real time (OBS's default encoder): the
   CPU an OBS take adds, without the owner's camera.
4. pw-top -b: ERR deltas and B/Q for every rigd node and the driver; temperature, clock and load
   every 5 s. Everything it started is stopped at the end.
Nothing goes to the real FCB; nothing in ~/.config or ~/Music/fcb-rig is written (TONE3000 logs
its own preset loads to its log, as in every bench).
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import qtractor_rig as qr  # noqa: E402

RATE = 48000
UNIT = "rigd-d97"
LIVE_CFG = Path.home() / "Music/fcb-rig/rigd/config.json"
DI = Path.home() / "Music/fcb-rig/di-ref.wav"
RIGD_NODES = ("rigd-front", "rigd-heavy", "rigd-clean", "rigd-harmony", "rigd-bus")


def sh(*cmd, timeout=20):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout


def temp():
    return max(int(p.read_text()) for p in Path("/sys/class/thermal").glob("thermal_zone*/temp")) / 1000


def mhz():
    v = [int(p.read_text()) for p in Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq")]
    return sum(v) / len(v) / 1000


def owner_busy():
    """The owner's rig or GuitarMood. Sibling agents' offscreen GuitarMoods and tests run from their
    own .claude/worktrees/agent-* checkouts: those aren't the owner's."""
    gm = [l for l in sh("pgrep", "-af", "[g]uitarmood").splitlines()
          if "/.claude/worktrees/agent-" not in l and not l.split(maxsplit=1)[-1].startswith("/usr/bin/bash")]
    return {n: sh("pgrep", "-a", n).strip() for n in ("qtractor", "rigd", "TONE3000")} | {"guitarmood": "\n".join(gm)}


def read_wav(path):
    raw = Path(path).read_bytes()
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(raw):
        cid, size = raw[pos:pos + 4], struct.unpack("<I", raw[pos + 4:pos + 8])[0]
        if cid == b"fmt ":
            fmt = raw[pos + 8:pos + 8 + size]
        elif cid == b"data":
            data = raw[pos + 8:pos + 8 + size] if size != 0xFFFFFFFF and size else raw[pos + 8:]
        pos += 8 + size + (size & 1)
        if cid == b"data":
            break
    tag, ch, rate, _, _, bits = struct.unpack("<HHIIHH", fmt[:16])
    if bits == 24:
        b = np.frombuffer(data[: len(data) // 3 * 3], np.uint8).reshape(-1, 3)
        x = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        x = np.where(x >= 1 << 23, x - (1 << 24), x) / float(1 << 23)
    elif bits == 16:
        x = np.frombuffer(data[: len(data) // 2 * 2], "<i2") / 32768.0
    elif bits == 32 and tag in (3, 0xFFFE):
        x = np.frombuffer(data[: len(data) // 4 * 4], "<f4").astype(np.float64)
    else:
        x = np.frombuffer(data[: len(data) // 4 * 4], "<i4") / 2.0 ** 31
    return x[: len(x) // ch * ch].reshape(-1, ch), rate


def write_wav(path, x):
    d = np.clip(x, -1, 1).astype("<f4").tobytes()
    fmt = struct.pack("<HHIIHH", 3, 1, RATE, RATE * 4, 4, 32)
    body = b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", len(d)) + d
    Path(path).write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)


def make_wav(path, seconds):
    """0-10 s: 3 ms 1.5 kHz bursts every 0.5 s (stage lags); then the DI looped for `seconds`."""
    n = int((10 + seconds) * RATE)
    x = np.zeros(n, np.float32)
    t = np.arange(int(0.003 * RATE)) / RATE
    burst = (0.25 * np.sin(2 * np.pi * 1500 * t) * np.hanning(len(t))).astype(np.float32)
    for k in range(1, 20):
        s = int(k * 0.5 * RATE)
        x[s:s + len(burst)] += burst
    di = read_wav(DI)[0][:, 0].astype(np.float32)
    rest = n - 10 * RATE
    x[10 * RATE:] = np.tile(di, rest // len(di) + 1)[:rest]
    write_wav(path, x)


def wait_port(name, direction="-o", timeout=40):
    for _ in range(int(timeout / 0.2)):
        if name in sh("pw-link", direction).split("\n"):
            return True
        time.sleep(0.2)
    return False


def links():
    pairs, cur = [], None
    for line in sh("pw-link", "-l").splitlines():
        if not line.startswith(" "):
            cur = line.strip()
        elif "|->" in line and cur:
            pairs.append((cur, line.split("|->", 1)[1].strip()))
    return pairs


def port_latency(dump, node_name, port_name):
    """PipeWire's Latency params on a port: [(direction, min_quantum, max_quantum, min_rate, max_rate, min_ns, max_ns)]."""
    nodes = {o["id"]: (o.get("info") or {}).get("props", {}).get("node.name") for o in dump
             if o.get("type") == "PipeWire:Interface:Node"}
    for o in dump:
        p = (o.get("info") or {}).get("props") or {}
        if o.get("type") == "PipeWire:Interface:Port" and nodes.get(p.get("node.id")) == node_name \
                and p.get("port.name") == port_name:
            out = []
            for lat in ((o.get("info") or {}).get("params") or {}).get("Latency", []):
                out.append({k: lat.get(k) for k in ("direction", "minQuantum", "maxQuantum", "minRate", "maxRate", "minNs", "maxNs")})
            return out
    return None


class Top(threading.Thread):
    """pw-top -b, every table: {node: {err, bq, wq, q}} with the time it was read."""

    def __init__(self):
        super().__init__(daemon=True)
        self.proc = subprocess.Popen(["pw-top", "-b"], stdout=subprocess.PIPE, text=True)
        self.rows, self.table, self.lock, self.t0 = [], {}, threading.Lock(), time.monotonic()

    def run(self):
        for line in self.proc.stdout:
            p = line.split()
            if p[:2] == ["S", "ID"]:
                with self.lock:
                    if self.table:
                        self.rows.append((time.monotonic() - self.t0, self.table))
                    self.table = {}
                continue
            if len(p) < 10 or not p[1].isdigit():
                continue
            name = p[-1]
            if not (name.startswith(("rigd", "d97-")) or name.startswith("alsa_input.hw_USB")
                    or name.startswith("alsa_output.usb-Focusrite")):
                continue

            def num(s, f=float):
                try:
                    return f(s)
                except ValueError:
                    return float("nan") if f is float else 0
            with self.lock:
                self.table[name] = {"err": num(p[8], int), "bq": num(p[7]), "wq": num(p[6]), "q": num(p[2], int)}

    def since(self, t0, t1=1e18):
        with self.lock:
            return [r for r in self.rows if t0 <= r[0] <= t1]

    def now(self):
        return time.monotonic() - self.t0


def onsets(x, thr, gap):
    idx, last = [], -10 ** 9
    for i in np.flatnonzero(np.abs(x) > thr):
        if i - last > gap:
            idx.append(i)
        last = i
    return np.array(idx)


def stage_lags(rec, taps, t0, t1):
    """Per tap, the median lag (samples) of each click's onset after the reference's."""
    a, b = int(t0 * RATE), int(t1 * RATE)
    ref_on = onsets(rec[a:b, 0], 0.02, RATE // 4) + a
    out = {}
    for k, name in enumerate(taps[1:], start=1):
        ls = []
        for i in ref_on:
            w = rec[i: i + int(0.2 * RATE), k]
            pre = rec[max(0, i - int(0.1 * RATE)): i - 8, k]
            peak, noise = (np.max(np.abs(w)) if len(w) else 0), (np.max(np.abs(pre)) if len(pre) else 0)
            if peak < 1e-4 or peak < 3 * noise:
                continue
            j = np.flatnonzero(np.abs(w) > max(0.05 * peak, 1.5 * noise))
            if len(j):
                ls.append(int(j[0]))
        out[name] = {"median": float(np.median(ls)) if ls else None, "n": len(ls),
                     "min": min(ls) if ls else None, "max": max(ls) if ls else None}
    return out, len(ref_on)


def xcorr_lag(x, y, span=4096):
    """Lag of y behind x (samples) and the normalised correlation at it."""
    if np.std(x) == 0 or np.std(y) == 0:
        return None, 0.0
    n = 1 << int(np.ceil(np.log2(len(x) * 2)))
    c = np.fft.irfft(np.fft.rfft(y, n) * np.conj(np.fft.rfft(x, n)), n)
    c = np.concatenate([c[-span:], c[:span + 1]])
    k = int(np.argmax(np.abs(c)))
    return k - span, float(np.abs(c[k]) / (np.linalg.norm(x) * np.linalg.norm(y)))


def stop_unit():
    subprocess.run(["systemctl", "--user", "stop", UNIT], capture_output=True)
    for _ in range(60):
        if not any(UNIT in l for l in sh("systemctl", "--user", "list-units", "--no-legend", UNIT).splitlines()
                   if "running" in l):
            break
        time.sleep(0.25)


def main():
    args = [a for a in sys.argv[1:]]
    load = "--load" in args
    rigd = args[args.index("--rigd") + 1] if "--rigd" in args else str(ROOT / "rig-host/target/release/rigd")
    tag = args[args.index("--tag") + 1] if "--tag" in args else ""
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--rigd", "--tag"))]
    out, q, seconds = Path(pos[0]), int(pos[1]), int(pos[2])
    out.mkdir(parents=True, exist_ok=True)
    busy = {k: v for k, v in owner_busy().items() if v}
    if busy:
        sys.exit(f"something of the owner's is running, not starting: {busy}")
    run = f"q{q}-{seconds}s" + ("-load" if load else "") + ("-fallback" if "--fallback" in args else "") + (f"-{tag}" if tag else "")
    cfg = json.loads(LIVE_CFG.read_text())
    guitar = qr.guitar_ports()
    cfg["guitar_ports"] = [":".join(g) for g in guitar]
    if "--fallback" in args:  # the raw port gone (renamed, unplugged): rigd must take the next, and only it
        cfg["guitar_ports"] = ["Nonexistent Scarlett 0:capture_AUX1"] + cfg["guitar_ports"][1:]
    cfg["guitar_port"] = cfg["guitar_ports"][0]
    cfg["record_dir"] = str(out / "takes")
    (out / "rigd").mkdir(exist_ok=True)
    cfg_path = out / "rigd/config.json"
    cfg_path.write_text(json.dumps(cfg, indent=1))
    wav = out / f"test-{seconds}.wav"
    if not wav.exists():
        make_wav(wav, seconds)
    summary = {"run": run, "q": q, "seconds": seconds, "load": load, "rigd": rigd, "guitar_ports": cfg["guitar_ports"],
               "temp_start": temp(), "load1_start": os.getloadavg()[0], "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    procs = []
    top = Top()
    top.start()
    samples = []
    stop_sampling = threading.Event()

    def sampler():
        t0 = time.monotonic()
        while not stop_sampling.wait(5):
            samples.append((round(time.monotonic() - t0, 1), temp(), round(mhz()), os.getloadavg()[0]))
    threading.Thread(target=sampler, daemon=True).start()
    try:
        t_start = time.monotonic()
        subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={UNIT}",
                        f"--setenv=PIPEWIRE_QUANTUM={q}/48000", rigd, "run", str(cfg_path), "--silent"], check=True)
        wait_port("rigd-bus:out_l")
        wait_port("rigd-harmony:out_l")
        summary["ports_s"] = round(time.monotonic() - t_start, 2)
        time.sleep(6)  # TONE3000 loads its models
        # ---- 2. the guitar check
        pairs = links()
        summary["guitar_links"] = sorted(f"{a} -> {b}" for a, b in pairs if b in ("rigd-front:in", "rigd-bus:di"))
        pid = sh("systemctl", "--user", "show", "-p", "MainPID", "--value", UNIT).strip()
        summary["journal"] = [l for l in sh("journalctl", "--user", f"_PID={pid}", "--no-pager", "-o", "cat").splitlines()
                              if "guitar" in l]
        dump = json.loads(sh("pw-dump") or "[]")
        summary["latency_reported"] = {f"{n}:{p}": port_latency(dump, n, p) for n, p in
                                       (("rigd-front", "in"), ("rigd-bus", "out_l"), ("rigd-bus", "di"))}
        raw_pw = "alsa_input.hw_USB_0:capture_AUX1"
        split_pw = sh("pw-link", "-o")
        split_pw = next((l for l in split_pw.splitlines() if "Mic2__source:capture_MONO" in l), None)
        rec = subprocess.Popen(["pw-record", "--channels", "2", "--channel-map", "AUX0,AUX1", "--format", "f32",
                                "--latency", f"{q}/48000", "-P", "{ node.name = d97-gcheck node.autoconnect = false }",
                                str(out / f"gcheck-{run}.wav")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(rec)
        wait_port("d97-gcheck:input_AUX0", "-i")
        sh("pw-link", raw_pw, "d97-gcheck:input_AUX0")
        if split_pw:
            sh("pw-link", split_pw, "d97-gcheck:input_AUX1")
        time.sleep(20)
        rec.terminate()
        rec.wait()
        x, _ = read_wav(out / f"gcheck-{run}.wav")
        x = x[RATE:]
        lag, corr = xcorr_lag(x[:, 0], x[:, 1])
        rms = [float(np.sqrt(np.mean(x[:, i] ** 2))) for i in range(2)]
        summary["split_behind_raw"] = {"samples": lag, "corr": round(corr, 4),
                                       "rms_dbfs": [round(20 * np.log10(r + 1e-12), 2) for r in rms],
                                       "level_diff_db": round(20 * np.log10((rms[1] + 1e-12) / (rms[0] + 1e-12)), 3)}
        (out / f"gcheck-{run}.wav").unlink()
        print(json.dumps({k: summary[k] for k in ("guitar_links", "journal", "split_behind_raw")}), flush=True)
        # ---- 3. the load
        for a, b in pairs:
            if b in ("rigd-front:in", "rigd-bus:di"):
                sh("pw-link", "-d", a, b)
        lat = f"{q}/48000"
        taps = ["ref", "rigd-front:out_l", "rigd-heavy:out_l", "rigd-bus:out_l"]
        rec = subprocess.Popen(["pw-record", "--channels", str(len(taps)), "--channel-map",
                                ",".join(f"AUX{i}" for i in range(len(taps))), "--format", "f32", "--latency", lat, "-P",
                                "{ node.name = d97-rec node.autoconnect = false }", str(out / f"rec-{run}.wav")],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(rec)
        wait_port("d97-rec:input_AUX0", "-i")
        for i, s in enumerate(taps[1:], start=1):
            sh("pw-link", s, f"d97-rec:input_AUX{i}")
        if load:
            obs = subprocess.Popen(["pw-record", "--channels", "2", "--format", "f32", "--latency", lat, "-P",
                                    "{ node.name = d97-obs node.autoconnect = false }", str(out / f"obs-{run}.wav")],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            procs.append(obs)
            wait_port("d97-obs:input_FL", "-i")
            sh("pw-link", "rigd-bus:out_l", "d97-obs:input_FL")
            sh("pw-link", "rigd-bus:out_r", "d97-obs:input_FR")
            enc = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-re", "-f", "lavfi", "-i",
                                    f"testsrc2=size=1280x720:rate=60:duration={seconds + 15}", "-c:v", "libx264",
                                    "-preset", "veryfast", "-b:v", "6M", "-f", "null", "-"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            procs.append(enc)
        time.sleep(1)
        T0 = top.now()
        play = subprocess.Popen(["pw-play", "--latency", lat, "-P", "{ node.name = d97-play node.autoconnect = false }",
                                 str(wav)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(play)
        wait_port("d97-play:output_MONO")
        for dst in ("rigd-front:in", "rigd-bus:di", "d97-rec:input_AUX0"):
            sh("pw-link", "d97-play:output_MONO", dst)
        t_play = time.monotonic()
        steady_from = T0 + 12
        play.wait(timeout=seconds + 120)
        steady_to = top.now() - 1
        if any(owner_busy()[k] for k in ("qtractor", "TONE3000", "guitarmood")):
            summary["owner_started_something"] = True
        time.sleep(0.5)
        # ---- 4. numbers
        rows = top.since(steady_from, steady_to)
        names = sorted({n for _, t in rows for n in t})

        def err_delta(n):
            v = [t[n]["err"] for _, t in rows if n in t]
            return (v[-1] - v[0]) if len(v) > 1 else None

        def bq(n):
            v = [t[n]["bq"] for _, t in rows if n in t and t[n]["bq"] == t[n]["bq"]]
            return (round(float(np.mean(v)), 3), round(float(np.percentile(v, 99)), 3), round(float(np.max(v)), 3)) if v else None
        crit = []
        for _, t in rows:
            try:
                c = t["rigd-front"]["bq"] + max(t[i]["bq"] for i in ("rigd-heavy", "rigd-clean", "rigd-harmony")) \
                    + t["rigd-bus"]["bq"]
            except KeyError:
                continue
            if c == c:  # pw-top prints no B/Q for a node that missed the cycle
                crit.append(c)
        with open(out / f"pwtop-{run}.csv", "w") as f:  # every second of the window, per node: ERR and B/Q
            f.write("t_s,node,err,bq\n" + "".join(f"{tt - steady_from:.1f},{n},{v['err']},{v['bq']}\n"
                                                  for tt, t in rows for n, v in sorted(t.items())))
        summary["steady_s"] = round(steady_to - steady_from, 1)
        summary["err"] = {n: err_delta(n) for n in names}
        summary["bq"] = {n: bq(n) for n in names if n.startswith("rigd")}
        summary["critical_path"] = {"mean": round(float(np.mean(crit)), 3), "p99": round(float(np.percentile(crit, 99)), 3),
                                    "max": round(float(np.max(crit)), 3), "n": len(crit)} if crit else None
        summary["quant_seen"] = sorted({t[n]["q"] for _, t in rows for n in t if n.startswith("rigd")})
        # per-minute ERR on the worst node (bursts)
        per_min = {}
        for n in names:
            v = [(tt, t[n]["err"]) for tt, t in rows if n in t]
            if len(v) > 1:
                per_min[n] = [int(b[1] - a[1]) for a, b in zip(v[::60], v[60::60])]
        summary["err_per_minute"] = {n: m for n, m in per_min.items() if any(m)}
        x, _ = read_wav(out / f"rec-{run}.wav")
        on = onsets(x[:, 0], 0.02, RATE // 4)
        off = (on[0] - int(0.5 * RATE)) / RATE if len(on) else 0
        summary["stage_lags"], summary["clicks"] = stage_lags(x, taps, off + 0.3, off + 9.8)
        if load:
            o, _ = read_wav(out / f"obs-{run}.wav")
            summary["obs_take_s"] = round(len(o) / RATE, 1)
            summary["obs_take_peak_dbfs"] = round(float(20 * np.log10(np.max(np.abs(o)) + 1e-12)), 2)
            (out / f"obs-{run}.wav").unlink()
        (out / f"rec-{run}.wav").unlink()
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(5)
                except subprocess.TimeoutExpired:
                    p.kill()
        stop_unit()
        stop_sampling.set()
        top.proc.terminate()
        shutil.rmtree(out / "takes", ignore_errors=True)
    summary["temp_end"] = temp()
    summary["thermal"] = {"max_c": max((s[1] for s in samples), default=None),
                          "mean_c": round(float(np.mean([s[1] for s in samples])), 1) if samples else None,
                          "mean_mhz": round(float(np.mean([s[2] for s in samples]))) if samples else None,
                          "load1_mean": round(float(np.mean([s[3] for s in samples])), 2) if samples else None}
    with open(out / f"thermal-{run}.csv", "w") as f:
        f.write("t_s,temp_c,mean_mhz,load1\n" + "".join(f"{a},{b},{c},{d}\n" for a, b, c, d in samples))
    with open(out / "runs.jsonl", "a") as f:
        f.write(json.dumps(summary) + "\n")
    print(json.dumps(summary, indent=1), flush=True)


if __name__ == "__main__":
    main()
