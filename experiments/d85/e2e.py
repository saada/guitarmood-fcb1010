# /// script
# requires-python = ">=3.10"
# dependencies = ["alsa-midi>=1.0.4", "numpy", "soundfile"]
# ///
"""rigd as the rig, end to end (experiments D85): started, switched, recorded and stopped the way
Qtractor is, through qtractor_rig.py and GuitarMood's engine, with RIG_HOST=rigd.

  uv run experiments/d85/e2e.py OUT_DIR

1. `qtractor_rig.up(helper=False)`: the session, rigd's config, the binary, the rigd unit. Timed.
   The speakers and the guitar are unlinked once it's up: only this script's players sound in it.
2. A take by MMC (`qtractor_rig.mmc("record", "play")`): the DI (padded, a second of silence first)
   into rigd-front:in and rigd-bus:di, a -20 dBFS 440 Hz sine into rigd-bus:print_l/r (practice.py's
   player). pw-top runs meanwhile, for rigd's dropouts and its critical path.
   The take must hold three WAVs, of one length. Sample alignment: the take's Rig Print against
   rigd's offline render of the same DI, and the take's DI against the render's input, must sit at
   the same lag. The Rig Print's RMS is compared with the render's, the Record Print's with the sine.
   It runs on the session's start state with the whammy off, as the render does (the whammy's pitch
   splices depend on when it started, D84): so the Rig Print's left channel should also null against the
   render. Its right can't: heavy's TONE3000 varies its right channel between runs, offline too (the
   control: two renders of the same DI).
3. Every session plugin with an Activate binding, and the three inserts, switched through rigd's
   sequencer port with aseqsend (as GuitarMood and the router send): state.json must follow.
   A latched switch gets 127 then 0; an unlatched one 127 twice (it flips, then flips back).
   Then the FCB router (fcb_router.Router, its default destination) from a stand-in FCB port: the
   pedal address of a wah switch must switch rigd's wah.
4. `qtractor_rig.down()`: rigd gone, its state file gone.
5. GuitarMood's engine (no window): a fresh start brings rigd up and a switch from the board
   reaches it; then a join of a running rigd adopts its switches from state.json; stop brings it down.
Writes OUT_DIR/e2e.csv (check, expected, got, pass), pwtop.txt and the take's WAVs (moved out of the session folder).
"""

import csv
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

os.environ["RIG_HOST"] = "rigd"  # before the rig's modules read it

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments"))
sys.path.insert(0, str(REPO / "guitarmood/src"))
import qtractor_rig as qr  # noqa: E402
import xrun_bench as xb  # noqa: E402

RATE = 48000
DI = Path.home() / "Music/fcb-rig/di-ref.wav"
ROWS = []


def check(name, expected, got, ok=None):
    ok = (expected == got) if ok is None else ok
    ROWS.append({"check": name, "expected": expected, "got": got, "pass": bool(ok)})
    print(f"{'PASS' if ok else 'FAIL'}  {name}: expected {expected}, got {got}", flush=True)


def state():
    return qr.rigd_state() or {}


def wait_state(label, want, timeout=2.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if state().get("plugins", {}).get(label) == want:
            return round((time.monotonic() - t0) * 1000)
        time.sleep(0.02)
    return None


def cc(port, ch, num, val):
    xb.sh("aseqsend", "-p", port, f"{0xB0 | ch:02X}", f"{num:02X}", f"{val:02X}")


def mono(path):
    y, sr = sf.read(path, dtype="float32", always_2d=True)
    return y.mean(axis=1)


def db(x):
    return 20 * np.log10(np.sqrt(np.mean(np.square(x))) + 1e-12)


def lag(ref, got):
    """Samples `got` is late against `ref` (cross-correlation peak)."""
    n = 1 << int(np.ceil(np.log2(len(ref) + len(got))))
    c = np.fft.irfft(np.fft.rfft(got, n) * np.conj(np.fft.rfft(ref, n)), n)
    k = int(np.argmax(np.abs(c)))
    return k - n if k > n // 2 else k


def wait_ports(prefix, direction):
    for _ in range(100):
        ports = [p for p in xb.sh("pw-link", direction).split() if p.startswith(prefix)]
        if ports:
            return ports
        time.sleep(0.05)
    sys.exit(f"no {prefix} ports")


def player(name, wav, sinks):
    p = subprocess.Popen(["pw-play", "-P", f"{{ node.name = {name} node.autoconnect = false }}", str(wav)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    outs = sorted(wait_ports(f"{name}:", "-o"))
    for i, dst in enumerate(sinks):
        xb.sh("pw-link", outs[min(i, len(outs) - 1)] if len(sinks) > 1 else outs[0], dst)
    return p


def pwtop_rigd(path):
    """{node: (ERR first, ERR last, B/Q max)} for rigd's nodes in a `pw-top -b` log."""
    out = {}
    for line in Path(path).read_text().splitlines():
        p = line.split()
        if len(p) >= 10 and p[-1].startswith("rigd-") and p[8].isdigit():
            try:
                bq = float(p[7])
            except ValueError:
                bq = None
            first, _, top = out.get(p[-1], (int(p[8]), 0, 0.0))
            out[p[-1]] = (first, int(p[8]), max(top, bq or 0.0))
    return out


def rig_part(out, port):
    # ---- 1. up
    t0 = time.monotonic()
    qr.up(helper=False)
    check("up: seconds to ready", "< 30", round(time.monotonic() - t0, 1), ok=time.monotonic() - t0 < 30)
    port = qr.qtractor_port()
    check("up: sequencer port rigd:FCB", True, bool(port))
    st = state()
    check("up: state.json names rigd's pid", qr.pid(), st.get("pid"))
    links = xb.links()  # pw-link names nodes by node.name (alsa_input...), not JACK's description
    for want, test in [("guitar -> rigd-front:in", lambda a, b: b == "rigd-front:in" and "capture" in a),
                       ("guitar -> rigd-bus:di", lambda a, b: b == "rigd-bus:di" and "capture" in a),
                       ("rigd-bus:out_l -> the interface", lambda a, b: a == "rigd-bus:out_l" and "playback_FL" in b),
                       ("rigd-bus:out_r -> the interface", lambda a, b: a == "rigd-bus:out_r" and "playback_FR" in b)]:
        check(f"up: linked {want}", True, any(test(a, b) for a, b in links))
    xb.unlink([(a, b) for a, b in links if b in ("rigd-front:in", "rigd-bus:di") or
               (a.startswith("rigd-bus:out") and "playback" in b)])

    # ---- 2. a take, on the session's start state (what the render plays)
    y, sr = sf.read(DI, dtype="float32", always_2d=True)
    di = y.mean(axis=1)
    padded = np.concatenate([np.zeros(RATE, np.float32), di, np.zeros(RATE, np.float32)])
    sf.write(out / "di-padded.wav", padded, RATE, subtype="FLOAT")
    t = np.arange(len(padded)) / RATE
    sine = (0.1 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
    sf.write(out / "print-sine.wav", np.stack([sine, sine], 1), RATE, subtype="FLOAT")
    render = out / "render-heavy.wav"
    # the whammy off, live and in the render: its pitch splices depend on when it started (D84), and
    # everything else on heavy is deterministic, so the take can null against the render
    subprocess.run([str(qr.RIGD_BIN), "render", str(qr.RIGD_DIR / "config.json"), "heavy", str(DI), str(render),
                    "B0:76:00"], check=True, capture_output=True)
    cc(port, 0, 0x76, 0)
    time.sleep(1.0)
    top = open(out / "pwtop.txt", "w")
    pwtop = subprocess.Popen(["pw-top", "-b"], stdout=top, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    before = {f.name for f in qr.SESSION_DIR.glob("*.wav")}
    qr.mmc("record", "play")
    time.sleep(0.3)
    st = state()
    check("record: state says recording", True, st.get("recording"))
    players = [player("d85-di", out / "di-padded.wav", ["rigd-front:in", "rigd-bus:di"]),
               player("d85-print", out / "print-sine.wav", ["rigd-bus:print_l", "rigd-bus:print_r"])]
    time.sleep(len(padded) / RATE + 0.5)
    qr.mmc("stop", "record-exit")
    for p in players:
        p.terminate()
        p.wait()
    time.sleep(1.0)
    pwtop.terminate()
    pwtop.wait()
    top.close()
    st = state()
    check("record: stopped and disarmed", (False, False), (st.get("recording"), st.get("armed")))
    check("record: frames lost", 0, st.get("lost"))
    take = [Path(f) for f in st.get("take", [])]
    check("record: three new files", 3, len([f for f in take if f.name not in before and f.exists()]))
    parts = {k: v for k, v in zip(("rig", "di", "print"), take)}
    lens = {k: sf.info(v).frames for k, v in parts.items()}
    check("record: one length", 1, len(set(lens.values())))
    check("record: channels rig/di/print", (2, 1, 2), tuple(sf.info(parts[k]).channels for k in ("rig", "di", "print")))
    for k, v in list(parts.items()):  # the bench's take doesn't stay in the owner's session folder
        parts[k] = Path(shutil.move(v, out / v.name))
    take_rig, take_di = mono(parts["rig"]), mono(parts["di"])
    ref_out = mono(render)
    ref_in = np.concatenate([np.zeros(36000, np.float32), di])  # render's input: 0.75 s of silence first
    lag_rig, lag_di = lag(ref_out, take_rig), lag(ref_in, take_di)
    check("align: Rig Print and DI at one lag against the render (samples)", lag_di, lag_rig)
    a = ref_in[max(0, -lag_di):]
    b = take_di[max(0, lag_di):][:len(a)]
    a = a[:len(b)]
    check("align: the DI file is the DI played (null, dB)", "< -60", round(float(db(a - b) - db(a)), 1), ok=db(a - b) - db(a) < -60)
    r = ref_out[max(0, -lag_rig):]
    g = take_rig[max(0, lag_rig):][:len(r)]
    r = r[:len(g)]
    loud = np.abs(r) > 1e-3
    s, e = int(np.argmax(loud)), len(r) - int(np.argmax(loud[::-1]))
    d = round(float(db(g[s:e]) - db(r[s:e])), 2)
    check("sound: Rig Print RMS against the render (dB)", "within 0.5", d, ok=abs(d) < 0.5)
    # the left channel only: heavy's TONE3000 varies its right channel from run to run, even between two
    # offline renders (the control below), so only the left can null
    rl, gl = sf.read(render, dtype="float32")[0][:, 0], sf.read(parts["rig"], dtype="float32")[0][:, 0]
    gl = gl[lag_rig:] if lag_rig >= 0 else np.concatenate([np.zeros(-lag_rig, np.float32), gl])
    m = min(len(rl), len(gl))
    null = round(float(db(gl[:m] - rl[:m]) - db(rl[:m])), 1)
    check("sound: Rig Print (left) nulls against the render (dB)", "< -40", null, ok=null < -40)
    render2 = out / "render-heavy-2.wav"
    subprocess.run([str(qr.RIGD_BIN), "render", str(qr.RIGD_DIR / "config.json"), "heavy", str(DI), str(render2),
                    "B0:76:00"], check=True, capture_output=True)
    r1, r2 = sf.read(render, dtype="float32")[0], sf.read(render2, dtype="float32")[0]
    ctl = [round(float(db(r1[:, c] - r2[:, c]) - db(r1[:, c])), 1) for c in (0, 1)]
    check("control: two offline renders null (left, right dB)", "left < -100", tuple(ctl), ok=ctl[0] < -100)
    pr = mono(parts["print"])
    pr = pr[np.abs(pr) > 1e-4]
    check("record: Record Print is the sine (RMS dB)", round(db(sine), 1), round(db(pr), 1), ok=abs(db(pr) - db(sine)) < 0.2)
    nodes = pwtop_rigd(out / "pwtop.txt")
    errs = {n: last - first for n, (first, last, _) in nodes.items()}
    check("record: rigd dropouts while recording", 0, sum(errs.values()))
    crit = max(v[2] for k, v in nodes.items() if k not in ("rigd-front", "rigd-bus")) + \
        nodes.get("rigd-front", (0, 0, 0))[2] + nodes.get("rigd-bus", (0, 0, 0))[2]
    check("record: critical path max (B/Q)", "< 0.5", round(crit, 2), ok=crit < 0.5)

    # ---- 3. switches (after the take: a switch turned back on re-activates its plugin)
    cfg = json.loads((qr.RIGD_DIR / "config.json").read_text())
    slots = cfg["front"] + cfg["bus"] + [s for i in cfg["instances"] for s in i["pre"] + i["post"]]
    switches = {}
    for s in slots:
        for b in s.get("bindings", []):
            if b.get("port") == "activate":
                switches[s["label"]] = (b["channel"], b["cc"], b.get("latch", False), s["activated"])
    ccs = cfg["ccs"]
    switches["Selector"] = (0, ccs["select"], True, False)
    switches["Tuner Mute"] = (0, ccs["tuner_mute"], True, False)
    switches["Harmony In"] = (0, ccs["harmony"], False, False)
    for label, (ch, num, latch, start) in sorted(switches.items()):
        seq = [(127, True), (0, False)] if latch else [(127, not start), (127, start)]
        for val, want in seq:
            cc(port, ch, num, val)
            ms = wait_state(label, want)
            check(f"switch: {label} (ch {ch + 1} CC {num} = {val})", want, want if ms is not None else "unchanged")
        if latch and start:  # back to where the session starts
            cc(port, ch, num, 127)
            wait_state(label, True)

    # ---- 3b. the FCB router (its default destination, a stand-in FCB port): a pedal address -> rigd
    import fcb_router as fr
    from alsa_midi import ControlChangeEvent, PortCaps, ProgramChangeEvent, SequencerClient
    check("router: its destination is rigd's port", ("rigd", "FCB"), tuple(fr.DEST))
    cli = SequencerClient("d85 FCB")
    tx = cli.create_port("tx", PortCaps.READ | PortCaps.SUBS_READ)
    table = fr.Translator().table
    addr, evs = next(((a, e) for a, e in sorted(table.items())
                      if any(x[0] == "cc" and x[2] == qr.CC_WAH for x in e)), (None, None))
    router = fr.Router(source=("d85 FCB", "tx"), name="FCB Router (d85)", table=table, watch=False, restore_direct=False)
    threading.Thread(target=router.run, daemon=True).start()
    router.ready.wait(5)
    time.sleep(2.0)  # past the router's start-up sends to a (re)appearing destination
    want = next(x[3] for x in evs if x[0] == "cc" and x[2] == qr.CC_WAH) >= 64
    a = fr.address(*addr)
    cli.event_output(ProgramChangeEvent(channel=a[1], value=a[2]) if a[0] == "pc" else
                     ControlChangeEvent(channel=a[1], param=a[2], value=a[3]), port=tx)
    cli.drain_output()
    check(f"router: bank {addr[0]} SW{addr[1]} switches rigd's wah", want, want if wait_state("Wah", want, 3.0) is not None
          else "unchanged")
    router.stop()
    router.closed.wait(2)
    cli.close()

    # ---- 4. down
    qr.down()
    check("down: rigd gone", None, qr.pid())
    check("down: state.json gone", False, qr.RIGD_STATE.exists())


def engine_part():
    from guitarmood import engine as eng  # noqa: E402
    statuses, adopted = [], []

    def run_engine(source):
        e = eng.Engine(on_status=statuses.append, on_event=lambda ev: None, on_adopt=adopted.append, source=source)
        e.start()
        t0 = time.monotonic()
        while time.monotonic() - t0 < 40 and not any(s.get("engine") in ("live", "error") for s in statuses):
            time.sleep(0.2)
        return e

    os.environ["GUITARMOOD_NO_BUILD"] = "1"  # the presets are installed already: don't rebuild them in a bench
    # a fresh start: the engine brings rigd up (a replayed, empty FCB log: no router, no pedal)
    e = run_engine("true")
    live = next((s for s in statuses if s.get("engine") in ("live", "error")), {})
    check("engine: a fresh start brings rigd up", "rigd up", live.get("detail", "")[:7], ok=live.get("engine") == "live" and "rigd" in live.get("detail", ""))
    e.send([("cc", 0, qr.CC_WAH, 127)])
    check("engine: the board's switch reaches rigd (Wah on)", True, wait_state("Wah", True, 3.0) is not None)
    e.stop()
    check("engine: stop brings rigd down", None, qr.pid())
    # a join: rigd already up with the wah on; the engine adopts it
    qr.up(helper=False)
    cc(qr.qtractor_port(), 0, qr.CC_WAH, 127)
    wait_state("Wah", True)
    statuses.clear()
    e = run_engine("true")
    check("engine: joins the running rigd", "Joined the running rig",
          next((s.get("detail") for s in statuses if s.get("engine") == "live"), None))
    check("engine: adopts its switches (wah on)", True, (adopted[-1] if adopted else {}).get("wah"))
    e.stop()
    check("engine: stop after a join brings rigd down", None, qr.pid())


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    busy = [l for l in xb.sh("pgrep", "-a", "qtractor").splitlines() + xb.sh("pgrep", "-a", "rigd").splitlines()
            + xb.sh("pgrep", "-a", "TONE3000").splitlines() if l]
    if busy or xb.owner_driving():
        sys.exit(f"the rig is in use ({busy or 'GuitarMood'}): this bench starts its own")
    try:
        rig_part(out, None)
        engine_part()
    finally:
        if qr.pid():
            qr.down()
        with open(out / "e2e.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["check", "expected", "got", "pass"])
            w.writeheader()
            w.writerows(ROWS)
        print(f"{sum(r['pass'] for r in ROWS)}/{len(ROWS)} checks pass -> {out / 'e2e.csv'}")


if __name__ == "__main__":
    main(sys.argv[1])
