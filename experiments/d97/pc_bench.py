# /// script
# requires-python = ">=3.10"
# dependencies = ["alsa-midi>=1.0.4"]
# ///
"""D97: a Program Change -> TONE3000's preset load, rigd's fixed 10 ms sleep against its event-driven
main loop (RIGD_WAIT=sleep | event, the same binary), on the bench port only.

  uv run experiments/d97/pc_bench.py OUT.csv RIGD [ROUNDS] [Q] [MODES]   (MODES: sleep,event,event+t5)

Per round and mode: rigd --silent at Q (default 512) as the user unit `rigd-d97`, with no guitar
linked and the DI looped into rigd-front:in by one pw-play node (a real load). 16 Program Changes
are sent from this process through the ALSA sequencer (no aseqsend spawn in the timing), each 1 s
apart: two presets alternating, then the same one again (a MIX knob's reload). TONE3000.log is
polled every 0.5 ms; its lines are only classified ('Loaded preset:', '[ModelLoader] ... prepared'),
never printed or stored, since the file sits beside the owner's tokens. Then 20 s with no MIDI:
rigd's CPU (utime+stime from /proc) and its main thread's wakeups (voluntary context switches).
Modes alternate round by round so drift in the machine's load hits both.
"""
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

LOG = Path.home() / ".config/TONE3000/TONE3000.log"
LIVE_CFG = Path.home() / "Music/fcb-rig/rigd/config.json"
UNIT = "rigd-d97"
TICK = os.sysconf("SC_CLK_TCK")


def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def owner_busy():
    return any(sh("pgrep", "-a", n).strip() for n in ("qtractor", "rigd", "TONE3000"))


def wait_port(name, timeout=40):
    for _ in range(int(timeout / 0.1)):
        if name in sh("pw-link", "-o").split("\n"):
            return True
        time.sleep(0.1)
    return False


def cpu(pid):
    """(process utime+stime s, main thread voluntary ctx switches)."""
    st = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    ctx = next(int(l.split()[1]) for l in Path(f"/proc/{pid}/task/{pid}/status").read_text().splitlines()
               if l.startswith("voluntary_ctxt_switches"))
    return (int(st[11]) + int(st[12])) / TICK, ctx


def main_cpu(pid):
    """The main thread's (the loop's) utime+stime, s."""
    st = Path(f"/proc/{pid}/task/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(st[11]) + int(st[12])) / TICK


def watch(f, t_send, quiet=0.5, limit=4.0):
    first = loaded = prep = None
    t_last = time.monotonic()
    while True:
        line = f.readline()
        now = time.monotonic()
        if line:
            t_last = now
            first = first if first is not None else now - t_send
            if "Loaded preset:" in line:
                loaded = now - t_send
            if "[ModelLoader]" in line and "prepared" in line:
                prep = now - t_send
            continue
        if now - t_send > limit or (first is not None and now - t_last > quiet):
            return first, loaded, prep
        time.sleep(0.0005)


def one(mode, rigd, cfg, q, rows, rnd):
    from alsa_midi import ProgramChangeEvent, SequencerClient
    subprocess.run(["systemctl", "--user", "stop", UNIT], capture_output=True)
    wait, _, timer = mode.partition("+t")  # "event+t5": the event loop, the plugin's timers served every 5 ms
    subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={UNIT}", f"--setenv=RIGD_WAIT={wait}",
                    f"--setenv=RIGD_TIMER_MS={timer or 1000000}",
                    f"--setenv=PIPEWIRE_QUANTUM={q}/48000", rigd, "run", str(cfg), "--silent"], check=True)
    play = None
    client = None
    try:
        wait_port("rigd-harmony:out_l")
        time.sleep(6)
        pid = int(sh("systemctl", "--user", "show", "-p", "MainPID", "--value", UNIT).strip())
        play = subprocess.Popen(["pw-play", "--latency", f"{q}/48000", "-P",
                                 "{ node.name = d97-pcplay node.autoconnect = false }", str(cfg.parent.parent / "test-600.wav")],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        wait_port("d97-pcplay:output_MONO")
        sh("pw-link", "d97-pcplay:output_MONO", "rigd-front:in")
        client = SequencerClient("d97 pc bench")
        port = client.create_port("out")
        dest = next(p for p in client.list_ports(output=True) if p.client_name == "rigd" and p.name == "FCB")
        port.connect_to(dest)
        f = open(LOG, errors="replace")
        f.seek(0, 2)
        plan = [(5, "switch"), (6, "switch")] * 6 + [(6, "same")] * 4
        for pc, kind in plan:
            time.sleep(1.0)
            while f.readline():
                pass
            t = time.monotonic()
            client.event_output(ProgramChangeEvent(channel=0, value=pc), port=port)
            client.drain_output()
            first, loaded, prep = watch(f, t)
            rows.append({"round": rnd, "mode": mode, "q": q, "pc": pc, "kind": kind,
                         "first_log_ms": round(first * 1000, 1) if first else None,
                         "loaded_ms": round(loaded * 1000, 1) if loaded else None,
                         "last_model_prepared_ms": round(prep * 1000, 1) if prep else None})
            print(rows[-1], flush=True)
        time.sleep(2)
        c0, x0, t0 = *cpu(pid), time.monotonic()
        m0 = main_cpu(pid)
        time.sleep(20)
        c1, x1, t1 = *cpu(pid), time.monotonic()
        m1 = main_cpu(pid)
        rows.append({"round": rnd, "mode": mode, "q": q, "pc": None, "kind": "idle-cpu",
                     "cpu_pct": round(100 * (c1 - c0) / (t1 - t0), 1), "main_wakeups_per_s": round((x1 - x0) / (t1 - t0), 1),
                     "main_cpu_pct": round(100 * (m1 - m0) / (t1 - t0), 2),
                     "load1": os.getloadavg()[0]})
        print(rows[-1], flush=True)
        journal = sh("journalctl", "--user", f"_PID={pid}", "--no-pager", "-o", "cat")
        rows[-1]["loop"] = next((l for l in journal.splitlines() if "main loop" in l), "")[:200]
    finally:
        if play:
            play.terminate()
            play.wait()
        if client:
            client.close()
        subprocess.run(["systemctl", "--user", "stop", UNIT], capture_output=True)


def main():
    out, rigd = Path(sys.argv[1]), sys.argv[2]
    rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    q = int(sys.argv[4]) if len(sys.argv) > 4 else 512
    modes = sys.argv[5].split(",") if len(sys.argv) > 5 else ["sleep", "event"]
    if owner_busy():
        sys.exit("a rig host or TONE3000 is running: not touching it")
    d = out.parent / "pcrig"
    d.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(LIVE_CFG.read_text())
    cfg["guitar_port"], cfg["guitar_ports"] = "none:none", ["none:none"]  # no guitar: the DI is the input
    cfg["record_dir"] = str(d / "takes")
    (d / "rigd").mkdir(exist_ok=True)
    path = d / "rigd/config.json"
    path.write_text(json.dumps(cfg))
    if not (d / "test-600.wav").exists():
        os.symlink(out.parent / "test-600.wav", d / "test-600.wav")
    rows = []
    try:
        for r in range(rounds):
            for mode in (modes if r % 2 == 0 else modes[::-1]):
                if owner_busy() and sh("systemctl", "--user", "is-active", UNIT).strip() != "active":
                    sys.exit("the owner started something: stopping")
                one(mode, rigd, path, q, rows, r)
    finally:
        subprocess.run(["systemctl", "--user", "stop", UNIT], capture_output=True)
        keys = sorted({k for r in rows for k in r}, key=lambda k: list(rows[0]).index(k) if k in rows[0] else 99)
        with open(out, "w", newline="") as fo:
            w = csv.DictWriter(fo, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
