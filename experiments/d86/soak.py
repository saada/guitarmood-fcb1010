# /// script
# requires-python = ">=3.10"
# dependencies = ["alsa-midi>=1.0.4", "numpy"]
# ///
"""A long session on one rig host, nobody playing (experiments D86): the DI on a loop, the pedal pressed
every 2 s through the real FCB router, and a take every 3 minutes.

  uv run experiments/d86/soak.py OUT_DIR HOST MINUTES     HOST: rigd or qtractor

- The host comes up through `qtractor_rig.up(helper=False)` once the CPU is under 65 °C. Its speakers
  and the guitar are unlinked; one pw-play node loops the owner's DI into the host's guitar inputs.
- Presses: every (bank, switch) of rig.py's layout with messages, in a seeded random order, from a
  stand-in FCB port into fcb_router.Router (its default destination: the host). The Shorts bank is left
  out (it starts practice.py's player). Program Changes load presets.
- Takes: MMC record + play, 30 s, stop + record exit; the take's files move to OUT_DIR/takes.
- Measured: `pw-top -b` (the host's dropouts, its share of each cycle: Qtractor's node, or rigd's front
  + slowest instance + bus), the host's resident memory every 10 s, and TONE3000's "Loaded preset:"
  lines against the Program Changes sent (only those lines of the log are read).
Writes OUT_DIR/{HOST}.csv (a row per pw-top table) and OUT_DIR/{HOST}.json (the summary).
"""

import json
import os
import random
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

HOST = sys.argv[2] if len(sys.argv) > 2 else "rigd"
os.environ["RIG_HOST"] = HOST  # before the rig's modules read it

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments"))
import fcb_router as fr  # noqa: E402
import qtractor_rig as qr  # noqa: E402
import rig_host  # noqa: E402
import xrun_bench as xb  # noqa: E402

DI = Path.home() / "Music/fcb-rig/di-ref.wav"
T3K_LOG = Path.home() / ".config/TONE3000/TONE3000.log"
PRESS_S, TAKE_EVERY_S, TAKE_S = 2.0, 180.0, 30.0


def temp():
    return max(int(Path(p).read_text()) for p in map(str, Path("/sys/class/thermal").glob("thermal_zone*/temp"))) / 1000


def guitar_inputs():
    return ["rigd-front:in", "rigd-bus:di"] if rig_host.RIGD else \
        ["Qtractor:Guitar/in_1", "Qtractor:Guitar/in_2", "Qtractor:Guitar In/in_1"]


class Top(threading.Thread):
    """`pw-top -b`, a table at a time: the host's load and its nodes' ERR."""

    def __init__(self):
        super().__init__(daemon=True)
        self.proc = subprocess.Popen(["pw-top", "-b"], stdout=subprocess.PIPE, text=True)
        self.rows, self.table, self.t0 = [], {}, time.monotonic()
        self.first, self.last = {}, {}  # each node's ERR

    def run(self):
        for line in self.proc.stdout:
            p = line.split()
            if p[:2] == ["S", "ID"]:
                self.flush()
                continue
            if len(p) < 10 or not p[1].isdigit() or not p[-1].startswith(rig_host.NODE_PREFIX):
                continue
            if not p[8].isdigit():
                continue
            err = int(p[8])
            self.first.setdefault(p[-1], err)
            self.last[p[-1]] = err
            try:
                self.table[p[-1]] = {"bq": float(p[7]), "err": err}
            except ValueError:
                self.table[p[-1]] = {"bq": None, "err": err}

    def flush(self):
        if self.table:
            self.rows.append({"t": round(time.monotonic() - self.t0, 1), "load": rig_host.load(self.table),
                              "err": sum(r["err"] for r in self.table.values())})
        self.table = {}

    def stop(self):
        self.proc.terminate()


def wav_seconds(path):
    """A WAV's length from its header chunks (float or PCM)."""
    raw = Path(path).read_bytes()
    pos, align, n = 12, None, None
    while pos + 8 <= len(raw):
        cid, size = raw[pos:pos + 4], int.from_bytes(raw[pos + 4:pos + 8], "little")
        if cid == b"fmt ":
            align = int.from_bytes(raw[pos + 20:pos + 22], "little")
        elif cid == b"data":
            n = size
        pos += 8 + size + (size & 1)
    return round(n / align / 48000, 2) if align and n is not None else None


def rss_mb(pid):
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return None


def main(out, minutes):
    out = Path(out)
    (out / "takes").mkdir(parents=True, exist_ok=True)
    busy = [l for p in ("qtractor", "rigd", "TONE3000") for l in xb.sh("pgrep", "-a", p).splitlines() if l]
    if busy or xb.owner_driving():
        sys.exit(f"the rig is in use ({busy or 'GuitarMood'}): this bench starts its own")
    t0 = time.monotonic()
    while temp() > 65 and time.monotonic() - t0 < 180:
        time.sleep(5)
    start_temp = temp()
    qr.up(helper=False)
    pid = qr.pid()
    time.sleep(3)
    links = xb.links()
    xb.unlink([(a, b) for a, b in links if b in guitar_inputs()
               or (a.startswith(("rigd-", "Qtractor:")) and "playback" in b)])
    loop = out / "di-loop.wav"
    xb.looped_wav(DI, minutes * 60 + 60, loop)
    player = subprocess.Popen(["pw-play", "-P", "{ node.name = d86-di node.autoconnect = false }", str(loop)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        src = [p for p in xb.sh("pw-link", "-o").split() if p.startswith("d86-di:")]
        if src:
            break
        time.sleep(0.05)
    for dst in guitar_inputs():
        xb.sh("pw-link", src[0], dst)

    from alsa_midi import ControlChangeEvent, PortCaps, ProgramChangeEvent, SequencerClient
    cli = SequencerClient("d86 FCB")
    tx = cli.create_port("tx", PortCaps.READ | PortCaps.SUBS_READ)
    table = fr.Translator().table
    presses = [a for a, ev in sorted(table.items()) if ev and a[0] != fr.SHORTS_BANK]
    random.Random(86).shuffle(presses)
    sent = {"pc": 0, "cc": 0, "other": 0}

    def on_events(addr, events):
        for e in events:
            sent[e[0] if e[0] in sent else "other"] += 1
    router = fr.Router(on_events=on_events, source=("d86 FCB", "tx"), name="FCB Router (d86)", table=table,
                       watch=False, restore_direct=False)
    threading.Thread(target=router.run, daemon=True).start()
    router.ready.wait(5)
    log_at = T3K_LOG.stat().st_size if T3K_LOG.exists() else 0
    top = Top()
    top.start()
    time.sleep(3)
    rss, takes, n = [], [], 0
    t_start = time.monotonic()
    next_take, next_rss = t_start + 60, t_start
    end = t_start + minutes * 60
    while time.monotonic() < end:
        now = time.monotonic()
        if now >= next_rss:
            rss.append((round(now - t_start), rss_mb(pid)))
            next_rss += 10
        if now >= next_take:
            before = {f.name for f in qr.SESSION_DIR.glob("*.wav")}
            qr.mmc("record", "play")
            take_t0 = time.monotonic()
        a = fr.address(*presses[n % len(presses)])
        cli.event_output(ProgramChangeEvent(channel=a[1], value=a[2]) if a[0] == "pc" else
                         ControlChangeEvent(channel=a[1], param=a[2], value=a[3]), port=tx)
        cli.drain_output()
        n += 1
        time.sleep(PRESS_S)
        if now >= next_take:
            while time.monotonic() - take_t0 < TAKE_S:
                a = fr.address(*presses[n % len(presses)])
                cli.event_output(ProgramChangeEvent(channel=a[1], value=a[2]) if a[0] == "pc" else
                                 ControlChangeEvent(channel=a[1], param=a[2], value=a[3]), port=tx)
                cli.drain_output()
                n += 1
                time.sleep(PRESS_S)
            qr.mmc("stop", "record-exit")
            time.sleep(1.5)
            new = sorted(f for f in qr.SESSION_DIR.glob("*.wav") if f.name not in before)
            secs = []
            for f in new:
                dst = out / "takes" / f"{len(takes) + 1}-{f.name}"
                shutil.move(f, dst)
                secs.append(wav_seconds(dst))
            takes.append({"files": len(new), "seconds": secs})
            next_take = time.monotonic() + TAKE_EVERY_S
    top.flush()
    top.stop()
    router.stop()
    router.closed.wait(2)
    cli.close()
    player.terminate()
    player.wait()
    rss.append((round(time.monotonic() - t_start), rss_mb(pid)))
    peak_temp = temp()
    qr.down()
    loaded = 0
    if T3K_LOG.exists():
        with T3K_LOG.open("rb") as fh:
            fh.seek(log_at)
            loaded = sum(1 for line in fh if b"Loaded preset:" in line)  # only these lines: the folder holds tokens
    rows = top.rows
    loads = sorted(r["load"] for r in rows if r["load"] is not None)
    summary = {
        "host": HOST, "minutes": minutes, "start_temp": start_temp, "end_temp": peak_temp,
        "presses": n, "sent": sent, "loaded_preset_lines": loaded,
        # the biggest ERR rise of one node (health.py's count: a driver and its followers count one xrun each)
        "dropouts": max((top.last[k] - top.first[k] for k in top.last), default=None),
        "dropouts_by_node": {k: top.last[k] - top.first[k] for k in sorted(top.last)},
        "load_mean": round(sum(loads) / len(loads), 3) if loads else None,
        "load_p99": loads[int(len(loads) * 0.99)] if loads else None, "load_max": loads[-1] if loads else None,
        "rss_mb_first": rss[0][1], "rss_mb_last": rss[-1][1], "rss_mb_max": max(r for _, r in rss),
        "takes": takes,
    }
    with open(out / f"{HOST}.csv", "w") as fh:
        fh.write("t,load,err\n" + "".join(f"{r['t']},{r['load']},{r['err']}\n" for r in rows))
    (out / f"{HOST}.json").write_text(json.dumps(summary, indent=1) + "\n")
    (out / f"{HOST}-rss.csv").write_text("t,rss_mb\n" + "".join(f"{t},{m:.1f}\n" for t, m in rss))
    loop.unlink()
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[3]) if len(sys.argv) > 3 else 10)
