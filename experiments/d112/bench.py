"""D112 on the rig: the live judge and the tuner through rigd's ears (Rust) against their Python path, on rigd at
quantum 512 with the JP70 DI looped into it and preset switches into rigd's FCB port. Run from guitarmood/:

  cd guitarmood && uv run python ../experiments/d112/bench.py OUT_DIR [PHASE_S]          the phases
  cd guitarmood && uv run python ../experiments/d112/bench.py OUT_DIR --soak SECONDS      rigd's ears on SECONDS, off SECONDS

1. Refuses if anything of the owner's runs (D97's owner_busy). rigd is THIS checkout's build (it has the ears),
   `--silent`, as the user unit `rigd-d112`, on a copy of the live config (~/Music/fcb-rig/rigd/config.json is
   only read; the copy's state.json and ears.sock live in OUT_DIR/rigd). The guitar is unlinked from it. A recorder
   to nowhere takes the Scarlett's input 1 and the bus, so the Scarlett clocks the graph (D109).
2. One persistent pw-play node (`d112-play`) loops di-ref + di-palm-b (45 s) and a tuner stretch (each string of the
   JP70's B standard, 2.5 s apart: D98's stiff-string tone) into rigd-front:in, rigd-bus:di and a persistent
   pw-record (`d112-cap`): practice_coach.Capture's stand-in (Practice's own capture, always on, as in D109).
3. Every 10 s a Program Change from the rig's presets, and halfway between an effect CC alone (D109's soak), by
   aseqsend into rigd's FCB port only (never the pedal).
4. Phases (PHASE_S each, default 120): warm (both judges at once: each path calibrates its latency on its own
   state file), off, py, rust, off, rust, py, ab (both at once), tuner-py, tuner-rust, tuner-ab. Per phase: pw-top
   ERR deltas and B/Q for every rigd node and the driver, rigd's CPU and its ears thread's, the Python worker's,
   this process's (GuitarMood's side), the capture's pw-record; notes judged, pluck -> judged.
   - ab: the same note judged on both paths: when each verdict came (Python at - Rust at), and both verdicts.
   - tuner-ab: both tuners and a truth listener (a judge on rigd's ears, whose onsets in the tuner stretch mark
     when each string reached rigd): onset -> the first reading of the string's note on each path (and the first
     reading of any note: a string from silence first flashes a wrong one on both paths).
5. --soak: 60 s blocks alternate rigd's judge (a Live on the ears) and a tuner on the ears listening, and nothing
   listening, SECONDS of each, with the switches throughout; the machine's load is sampled every second per block,
   so a sibling's burst (D109's caveat) shows up on both sides.
Everything started is stopped at the end; the summary goes to OUT_DIR/summary[-soak].json."""
import json
import os
import shlex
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
sys.path.insert(0, str(ROOT / "guitarmood/tests"))
import bench as d97  # noqa: E402  (owner_busy, Top, wait_port, links, sh, read_wav, write_wav, temp, mhz)

d97.UNIT = "rigd-d112"
RATE = 48000
Q = 512
DIS = [Path.home() / "Music/fcb-rig/di-ref.wav", Path.home() / "Music/fcb-rig/di-palm-b.wav"]
LOG = Path.home() / ".config/TONE3000/TONE3000.log"
PCS = [34, 33, 36, 35, 37, 0, 1, 3, 5, 18]  # rig.py show: banks 0-3's presets (D109)
CCS = [(30, 127), (30, 0), (31, 127), (31, 0)]  # delay / chorus on and off, CCs alone
STRINGS = [35, 40, 45, 50, 55, 59, 64]  # B E A D G B E
TONE_GAP, TONE_LEN = 1.3, 1.2  # s of silence (past the tuner's 1.2 s hold) then the string
RIGD = ROOT / "rig-host/target/release/rigd"


def cpu_of(pid):
    try:
        f = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, IndexError, ValueError, TypeError):
        return None


def thread_cpu(pid, name):
    """CPU s of the threads of pid named `name` (Rust's thread names: /proc/PID/task/TID/comm)."""
    tot, found = 0.0, False
    for t in Path(f"/proc/{pid}/task").glob("*"):
        try:
            if (t / "comm").read_text().strip() == name:
                f = (t / "stat").read_text().rsplit(")", 1)[1].split()
                tot += (int(f[11]) + int(f[12])) / os.sysconf("SC_CLK_TCK")
                found = True
        except (OSError, IndexError, ValueError):
            pass
    return tot if found else None


def self_cpu():
    t = os.times()
    return t.user + t.system


def driver_of(node="rigd-front"):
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
    """The record's position: the loop's, from when the player node was linked."""

    def __init__(self, length):
        self.length, self.t0 = length, None

    def position(self):
        return None if self.t0 is None else (time.monotonic() - self.t0) % self.length

    def command(self, *cmd):
        pass

    def play(self):
        pass

    def alive(self):
        return True


def pct(v, q):
    v = sorted(v)
    return round(v[int(q * (len(v) - 1))], 1) if v else None


def stats(v):
    v = sorted(v)
    return {"n": len(v), "median": round(float(np.median(v)), 1) if v else None, "p90": pct(v, 0.9), "max": round(v[-1], 1) if v else None}


class Switcher(threading.Thread):
    """A Program Change every `every` s, an effect CC alone halfway between (D109), into rigd's FCB port."""

    def __init__(self, port, every=10.0):
        super().__init__(daemon=True)
        self.port, self.every, self.sent, self.stop = port, every, [], threading.Event()

    def run(self):
        k = 0
        while not self.stop.wait(self.every / 2):
            if k % 2 == 0:
                pc = PCS[(k // 2) % len(PCS)]
                subprocess.run(["aseqsend", "-p", self.port, "C0", f"{pc:02X}"], check=False)
                self.sent.append((time.monotonic(), "pc", pc))
            else:
                cc, v = CCS[(k // 2) % len(CCS)]
                subprocess.run(["aseqsend", "-p", self.port, "B0", f"{cc:02X}", f"{v:02X}"], check=False)
                self.sent.append((time.monotonic(), "cc", f"{cc}={v}"))
            k += 1


def main():
    args = sys.argv[1:]
    out = Path(args[0])
    soak = int(args[args.index("--soak") + 1]) if "--soak" in args else None
    phase_s = int(args[1]) if len(args) > 1 and not args[1].startswith("--") else 120
    out.mkdir(parents=True, exist_ok=True)
    me = {str(os.getpid()), str(os.getppid())}
    busy = {k: "\n".join(l for l in v.splitlines() if l.split(maxsplit=1)[0] not in me)
            for k, v in d97.owner_busy().items()}
    busy = {k: v for k, v in busy.items() if v}
    if busy:
        sys.exit(f"something of the owner's is running, not starting: {busy}")
    assert RIGD.exists(), "build rigd: cd rig-host && cargo build --release"
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication([])
    import live_judge as lj
    import practice_coach as pc
    import qtractor_rig as qr
    import rig_ears
    from guitarmood import live_bridge, tuner
    from test_tuner import string_tone

    # the loop: the DI, then the tuner stretch; the tab is the DI's own onsets (its pitch, its likeliest string)
    di = np.concatenate([lj.read_wav(p) for p in DIS])
    di_len = len(di) / RATE
    tones = []
    for m in STRINGS:
        tones += [np.zeros(int(TONE_GAP * RATE), np.float32),
                  (0.5 * string_tone(440 * 2 ** ((m - 69) / 12), seconds=TONE_LEN)).astype(np.float32)]
    loop = np.concatenate([di] + tones)
    length = len(loop) / RATE
    tone_at = [di_len + TONE_GAP + k * (TONE_GAP + TONE_LEN) for k in range(len(STRINGS))]  # loop s of each string
    total = 1.2 * (2 * soak if soak else phase_s * 11) + 120  # every phase's stop and start costs a few s: never run dry
    wav = out / "loop.wav"
    d97.write_wav(wav, np.tile(loop, int(total / length) + 1)[: int(total * RATE)])
    ons, _ = lj.onsets(di)
    tab = [{"id": f"o{k}", "t": round(o["i"] / RATE, 4), "d": 0.1, "midi": int(round(o["midi"])) if o["midi"] else 52,
            "string": lj.string_guess(o["midi"]) or 3, "fret": 0} for k, o in enumerate(ons)]
    cfg = json.loads(d97.LIVE_CFG.read_text())
    cfg["record_dir"] = str(out / "takes")
    (out / "rigd").mkdir(exist_ok=True)
    cfg_path = out / "rigd/config.json"
    cfg_path.write_text(json.dumps(cfg, indent=1))
    sock = out / "rigd/ears.sock"
    summary = {"q": Q, "phase_s": phase_s, "soak_s": soak, "rigd": str(RIGD), "tab_notes": len(tab), "loop_s": round(length, 2),
               "di_s": round(di_len, 2), "temp_start": d97.temp(), "load1_start": os.getloadavg()[0],
               "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    procs, cap, lives, tuners = [], None, [], []
    top = d97.Top()
    top.start()
    samples, stop_s = [], threading.Event()

    def sampler():
        while not stop_s.wait(5):
            samples.append((round(top.now(), 1), d97.temp(), round(d97.mhz()), os.getloadavg()[0]))
    threading.Thread(target=sampler, daemon=True).start()
    sw = None
    try:
        subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={d97.UNIT}",
                        f"--setenv=PIPEWIRE_QUANTUM={Q}/48000", str(RIGD), "run", str(cfg_path), "--silent"], check=True)
        d97.wait_port("rigd-bus:out_l")
        d97.wait_port("rigd-harmony:out_l")
        time.sleep(6)
        state = json.loads((out / "rigd/state.json").read_text())
        assert state.get("ears") == str(sock) and sock.exists(), state
        for a, b in d97.links():
            if b in ("rigd-front:in", "rigd-bus:di"):
                d97.sh("pw-link", "-d", a, b)
        port = None
        for _ in range(40):
            if port := qr.qtractor_port():
                break
            time.sleep(0.25)
        summary["fcb_port"] = port
        cap = pc.Capture(cmd=["pw-record", "-P", "{ node.name = d112-cap node.autoconnect = false }", "--rate", "48000",
                              "--channels", "1", "--format", "f32", "--latency", str(Q), "--raw", "-"])
        d97.wait_port("d112-cap:input_MONO", "-i")
        clock = subprocess.Popen(["pw-record", "--channels", "2", "--channel-map", "AUX0,AUX1", "--format", "f32",
                                  "--latency", f"{Q}/48000", "--raw", "-P",
                                  "{ node.name = d112-clock node.autoconnect = false }", "-"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(clock)
        d97.wait_port("d112-clock:input_AUX0", "-i")
        d97.sh("pw-link", "alsa_input.hw_USB_0:capture_AUX0", "d112-clock:input_AUX0")
        d97.sh("pw-link", "rigd-bus:out_l", "d112-clock:input_AUX1")
        player = LoopPlayer(length)
        pm = type("PM", (), {})()
        pm.player, pm.capture, pm.speed, pm.passes = player, cap, 1.0, None
        pm.now = {"key": "bench", "section": {"name": "bench", "record": "loop.wav", "cue": 0.0, "end": length},
                  "a": 0.0, "first": 0.0, "b": length, "loop": None}
        pm.notify = lambda text: print("notify:", text, flush=True)
        live_bridge.notes.section_notes = lambda s, lead=0.0, part="all": {"notes": tab}
        t_play = time.monotonic()
        play = subprocess.Popen(["pw-play", "--latency", f"{Q}/48000", "-P",
                                 "{ node.name = d112-play node.autoconnect = false }", str(wav)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(play)
        d97.wait_port("d112-play:output_MONO")
        for dst in ("rigd-front:in", "rigd-bus:di", "d112-cap:input_MONO"):
            d97.sh("pw-link", "d112-play:output_MONO", dst)
        player.t0 = time.monotonic()
        summary["driver"] = driver_of()
        sw = Switcher(port) if port else None
        if sw:
            sw.start()
        rpid = d97.sh("systemctl", "--user", "show", "-p", "MainPID", "--value", d97.UNIT).strip()
        log = open(LOG, errors="replace")
        log.seek(0, 2)
        judged = {"py": [], "rust": []}

        def make_live(path):
            lv = live_bridge.Live(practice=lambda: pm, round_trip=lambda: 35.0, state_path=out / f"live-state-{path}.json",
                                  ears=(lambda: str(sock)) if path == "rust" else (lambda: None))
            if "latency_s_per_speed" not in lv._saved:
                lv._saved["latency_s_per_speed"] = -0.005  # D109's calibrated value: the first pass recalibrates
            lv.noteJudged.connect(lambda e, p=path: judged[p].append((time.monotonic(), e)))
            lives.append(lv)
            return lv

        loads = []

        def spin(seconds, during=None):
            end = time.monotonic() + seconds
            nxt = 0.0
            while time.monotonic() < end:
                app.processEvents()
                if during:
                    during()
                if time.monotonic() >= nxt:
                    loads.append((os.getloadavg()[0], d97.mhz()))
                    nxt = time.monotonic() + 1.0
                time.sleep(0.02)

        def phase(name, paths=(), tuner_paths=(), truth=False):
            row = {"phase": name}
            lv = {p: make_live(p) for p in paths}
            for p in paths:
                lv[p].start()
            readings = {p: [] for p in tuner_paths}
            tus = {}
            for p in tuner_paths:
                if p == "py":
                    os.environ["GUITARMOOD_CAPTURE_SOURCE"] = shlex.join(
                        ["pw-record", "-P", "{ node.name = d112-tcap node.autoconnect = false }", "--rate", "48000",
                         "--channels", "1", "--format", "f32", "--latency", str(Q), "--raw", "-"])
                    tus[p] = tuner.Tuner(lambda r, p=p: readings[p].append((time.monotonic(), r)), ears=lambda: None).start()
                    d97.wait_port("d112-tcap:input_MONO", "-i")
                    d97.sh("pw-link", "d112-play:output_MONO", "d112-tcap:input_MONO")
                    os.environ.pop("GUITARMOOD_CAPTURE_SOURCE", None)
                else:
                    tus[p] = tuner.Tuner(lambda r, p=p: readings[p].append((time.monotonic(), r)), ears=lambda: str(sock)).start()
            tuners.extend(tus.values())
            tw, truth_on, tlines = None, [], []
            if truth:
                tw = rig_ears.JudgeWorker(str(sock))
                clk = lj.SampleClock(span=1e9)

                def rd():
                    try:
                        for line in tw.stdout:
                            m = json.loads(line)
                            clk.add(m["c"][1], m["c"][0])
                            for o in m.get("o", ()):
                                truth_on.append((clk.time_of(o["i"]), o))
                    except (OSError, ValueError):
                        pass
                threading.Thread(target=rd, daemon=True).start()
            spin(2)  # attach, start the worker / connect
            t0, c0, r0, e0 = top.now(), self_cpu(), cpu_of(rpid), thread_cpu(rpid, "rigd-ears")
            cap0 = cpu_of(cap.proc.pid)
            w0 = {p: cpu_of(getattr(lv[p]._worker, "pid", None)) if p == "py" else None for p in paths}
            tc0 = {p: cpu_of(tus[p].proc.pid) if p == "py" and tus[p].proc else None for p in tuner_paths}
            j0 = {p: len(judged[p]) for p in judged}
            m0 = time.monotonic()
            loads.clear()
            spin(phase_s - 2)
            row["load1_mean"] = round(float(np.mean([a for a, _ in loads])), 2) if loads else None
            row["load1_max"] = round(max(a for a, _ in loads), 2) if loads else None
            row["mhz_mean"] = round(float(np.mean([b for _, b in loads]))) if loads else None
            m1 = time.monotonic()
            t1, c1, r1, e1 = top.now(), self_cpu(), cpu_of(rpid), thread_cpu(rpid, "rigd-ears")
            cap1 = cpu_of(cap.proc.pid)
            dur = m1 - m0
            for p in paths:
                if p == "py" and lv[p]._worker is not None and w0[p] is not None:
                    row["worker_cpu_pct"] = round(100 * (cpu_of(lv[p]._worker.pid) - w0[p]) / dur, 2)
            for p in tuner_paths:
                if p == "py" and tus[p].proc and tc0[p] is not None:
                    row["tuner_pwrecord_cpu_pct"] = round(100 * ((cpu_of(tus[p].proc.pid) or 0) - tc0[p]) / dur, 2)
            for p in paths:
                lv[p].stop()
            for t in tus.values():
                t.stop()
            if tw is not None:
                tw.stdin.write(b"Q")
                tw.terminate()
            win = top.since(t0 + 2, t1)
            names = sorted({n for _, t in win for n in t})

            def err(n):
                v = [t[n]["err"] for _, t in win if n in t]
                return (v[-1] - v[0]) if len(v) > 1 else None

            def bq(n):
                v = [t[n]["bq"] for _, t in win if n in t and t[n]["bq"] == t[n]["bq"]]
                return round(float(np.mean(v)), 3) if v else None
            row.update({"seconds": round(dur, 1), "self_cpu_pct": round(100 * (c1 - c0) / dur, 2),
                        "rigd_cpu_pct": None if None in (r0, r1) else round(100 * (r1 - r0) / dur, 1),
                        "ears_thread_cpu_pct": None if None in (e0, e1) else round(100 * (e1 - e0) / dur, 2),
                        "capture_pwrecord_cpu_pct": None if None in (cap0, cap1) else round(100 * (cap1 - cap0) / dur, 2),
                        "err": {n: err(n) for n in names}, "bq": {n: bq(n) for n in names if n.startswith("rigd")},
                        "dropped_chunks": sum(x._dropped for x in lv.values()), "temp": d97.temp(), "load1": os.getloadavg()[0]})
            for p in paths:
                seg = [e for _, e in judged[p][j0[p]:]]
                dec = [(e["verdict"], 1000 * (e["at"] - e["pluck_at"])) for e in seg if e.get("pluck_at") is not None]
                row[f"judged_{p}"] = len(seg)
                row[f"verdicts_{p}"] = {v: sum(1 for e in seg if e["verdict"] == v) for v in lj.VERDICTS}
                row[f"pluck_to_judged_ms_hit_{p}"] = stats([d for v, d in dec if v == "hit"])
                row[f"pluck_to_judged_ms_early_late_{p}"] = stats([d for v, d in dec if v in ("early", "late")])
                row[f"latency_ms_{p}"] = None if lv[p]._lat is None else round(1000 * lv[p]._lat, 1)
                row[f"calibrated_{p}"] = lv[p]._calibrated
            if "py" in paths and "rust" in paths:
                py = [e for _, e in judged["py"][j0["py"]:]]
                rs = [e for _, e in judged["rust"][j0["rust"]:]]
                byid = {}
                for e in py:
                    byid.setdefault(e["id"], []).append(e)
                pairs = []
                for e in rs:
                    c = [x for x in byid.get(e["id"], []) if abs(x["at"] - e["at"]) < 1.0]
                    if c:
                        x = min(c, key=lambda x: abs(x["at"] - e["at"]))
                        pairs.append((x, e))
                row["ab_pairs"] = len(pairs)
                row["ab_same_verdict"] = sum(1 for a, b in pairs if a["verdict"] == b["verdict"])
                row["ab_rust_earlier_ms_hits"] = stats([1000 * (a["at"] - b["at"]) for a, b in pairs
                                                        if a["verdict"] == b["verdict"] == "hit"])
                row["ab_pluck_at_py_minus_rust_ms"] = stats([1000 * (a["pluck_at"] - b["pluck_at"]) for a, b in pairs
                                                             if a.get("pluck_at") is not None and b.get("pluck_at") is not None
                                                             and a["verdict"] == b["verdict"] == "hit"])
                row["ab_dt_diff_ms"] = stats([a["dt_ms"] - b["dt_ms"] for a, b in pairs if a["dt_ms"] is not None and b["dt_ms"] is not None])
                with open(out / f"ab-{name}.csv", "w") as f:
                    f.write("id,t,verdict_py,verdict_rust,at_py_minus_rust_ms,dt_py,dt_rust,pluck_py_minus_rust_ms\n")
                    for a, b in pairs:
                        pd = "" if a.get("pluck_at") is None or b.get("pluck_at") is None else round(1000 * (a["pluck_at"] - b["pluck_at"]), 2)
                        f.write(f"{a['id']},{a['t']},{a['verdict']},{b['verdict']},{round(1000 * (a['at'] - b['at']), 2)},"
                                f"{a['dt_ms']},{b['dt_ms']},{pd}\n")
            for p in tuner_paths:
                rr = readings[p]
                row[f"tuner_readings_{p}"] = len(rr)
                row[f"tuner_source_{p}"] = tus[p].source
            if truth:
                firsts = []
                for T, o in truth_on:
                    pos = player.position() if T is None else (T - player.t0) % length
                    k = next((k for k, a in enumerate(tone_at) if -0.05 <= pos - a <= 0.15), None)
                    if k is None:
                        continue
                    want = STRINGS[k]
                    r = {"string": tuner.NOTES[want % 12] + str(want // 12 - 1), "onset_monotonic": round(T, 4)}
                    for p in tuner_paths:
                        live = [(t, x) for t, x in readings[p] if T <= t <= T + 0.6 and x.get("pitched") and x.get("live")]
                        fr = next(iter(live), None)  # the first reading shown, right or not
                        ok = next(((t, x) for t, x in live if f"{x['note']}{x['octave']}" == r["string"]), None)
                        r[f"{p}_ms"] = None if ok is None else round(1000 * (ok[0] - T), 1)
                        r[f"{p}_any_ms"] = None if fr is None else round(1000 * (fr[0] - T), 1)
                        r[f"{p}_any_note"] = None if fr is None else f"{fr[1]['note']}{fr[1]['octave']}"
                    firsts.append(r)
                row["tuner_first"] = {p: stats([r[f"{p}_ms"] for r in firsts if r[f"{p}_ms"] is not None]) for p in tuner_paths}
                row["tuner_first_any"] = {p: stats([r[f"{p}_any_ms"] for r in firsts if r[f"{p}_any_ms"] is not None]) for p in tuner_paths}
                row["tuner_first_right_note"] = {p: sum(1 for r in firsts if r[f"{p}_ms"] is not None) for p in tuner_paths}
                row["tuner_plucks"] = len(firsts)
                with open(out / f"tuner-first-{name}.csv", "w") as f:
                    cols = list(firsts[0]) if firsts else []
                    f.write(",".join(cols) + "\n" + "".join(",".join(str(r[c]) for c in cols) + "\n" for r in firsts))
            row["di_playing"] = play.poll() is None and (time.monotonic() - t_play) < total  # the loop still sounds at the block's end
            print(json.dumps(row), flush=True)
            return row

        rows = []
        if soak:  # 60 s blocks (the first soak, 2026-12-19 20:25, ran the loop dry after 11 min: this length is why), rigd's judge and tuner on, then nothing listening: a load burst lands on both
            phase_s = 60
            for k in range(int(soak // 60)):
                rows.append(phase(f"soak-on-{k}", paths=("rust",), tuner_paths=("rust",)))
                rows.append(phase(f"soak-off-{k}"))
            on = [r for r in rows if r["phase"].startswith("soak-on")]
            off = [r for r in rows if r["phase"].startswith("soak-off")]
            for name, rs in (("on", on), ("off", off)):
                err = {}
                for r in rs:
                    for n, v in r["err"].items():
                        err[n] = err.get(n, 0) + (v or 0)
                quiet = [r for r in rs if (r["load1_max"] or 0) < 4]
                secs = sum(r["seconds"] for r in rs)
                summary[f"soak_{name}"] = {"blocks": len(rs), "seconds": round(secs, 1), "err": err,
                                           "xruns_per_min": {n: round(v / secs * 60, 3) for n, v in err.items()},
                                           "di_playing_blocks": sum(1 for r in rs if r.get("di_playing")),
                                           "blocks_with_xruns": sum(1 for r in rs if any(v for v in r["err"].values())),
                                           "quiet_blocks": len(quiet), "quiet_blocks_with_xruns": sum(1 for r in quiet if any(v for v in r["err"].values())),
                                           "rigd_cpu_pct_median": float(np.median([r["rigd_cpu_pct"] for r in rs if r["rigd_cpu_pct"] is not None])),
                                           "ears_cpu_pct_median": float(np.median([r["ears_thread_cpu_pct"] or 0 for r in rs])),
                                           "self_cpu_pct_median": float(np.median([r["self_cpu_pct"] for r in rs])),
                                           "bq_mean": {n: round(float(np.mean([r["bq"][n] for r in rs if r["bq"].get(n) is not None])), 3)
                                                       for n in rs[0]["bq"]}}
        else:
            for name, paths, tps, truth in (("warm", ("py", "rust"), (), False), ("off", (), (), False), ("py", ("py",), (), False),
                                            ("rust", ("rust",), (), False), ("off2", (), (), False), ("rust2", ("rust",), (), False),
                                            ("py2", ("py",), (), False), ("ab", ("py", "rust"), (), False),
                                            ("tuner-py", (), ("py",), False), ("tuner-rust", (), ("rust",), False),
                                            ("tuner-ab", (), ("py", "rust"), True)):
                rows.append(phase(name, paths, tps, truth))
        loaded = sum("Loaded preset:" in line for line in iter(log.readline, ""))
        log.close()
        summary["preset_loads_logged"] = loaded
        summary["switches"] = {"pc": sum(1 for s in sw.sent if s[1] == "pc"), "cc": sum(1 for s in sw.sent if s[1] == "cc")} if sw else None
        summary["phases"] = rows
        summary["judged_csv"] = {}
        for p, js in judged.items():
            with open(out / f"judged-{p}{'-soak' if soak else ''}.csv", "w") as f:
                f.write("monotonic,pass,id,t,verdict,dt_ms,cents,pluck_to_judged_ms\n")
                for at, e in js:
                    f.write(f"{at:.4f},{e['pass']},{e['id']},{e['t']},{e['verdict']},{e['dt_ms']},{e['cents']},"
                            f"{'' if e.get('pluck_at') is None else round(1000 * (e['at'] - e['pluck_at']), 1)}\n")
        if any(d97.owner_busy()[n] for n in ("qtractor", "TONE3000")):
            summary["owner_started_something"] = True
        with open(out / f"pwtop{'-soak' if soak else ''}.csv", "w") as f:
            f.write("t_s,node,err,bq\n" + "".join(f"{tt:.1f},{n},{v['err']},{v['bq']}\n"
                                                  for tt, t in top.since(0) for n, v in sorted(t.items())))
    finally:
        if sw:
            sw.stop.set()
        for lv in lives:
            lv.stop()
        for t in tuners:
            t.stop()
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
        shutil.rmtree(out / "takes", ignore_errors=True)
        wav.unlink(missing_ok=True)
    journal = d97.sh("journalctl", "--user", "-u", d97.UNIT, "--since", summary["started"], "--no-pager", "-o", "cat")
    (out / f"journal{'-soak' if soak else ''}.txt").write_text(journal)
    summary["journal_xrun_lines"] = sum(1 for l in journal.splitlines() if "xrun" in l.lower())
    summary["thermal"] = samples
    summary["temp_end"] = d97.temp()
    (out / f"summary{'-soak' if soak else ''}.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k not in ("phases", "thermal")}, indent=1))


if __name__ == "__main__":
    main()
