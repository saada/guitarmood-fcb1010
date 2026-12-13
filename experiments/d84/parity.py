# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "soundfile"]
# ///
"""Does rigd sound like the rig? The owner's DI through live Qtractor against rigd's offline render of
the same DI, both after the Rig bus's limiter (experiments D84).

  uv run experiments/d84/parity.py OUT_DIR RIGD CONFIG

Qtractor comes up without the per-song helper (`qtractor_rig.up(helper=False)`), so nothing but this
script moves a control. The speakers and the guitar are unlinked for the run and relinked after. The
DI (a second of silence first) plays through one pw-play node into Qtractor:Guitar/in_1+2, and one
pw-record node records Qtractor:Rig/out_1+2. The session's own recorder stops its take at about 9 s
here, so it isn't used. rigd is recorded live the same way (rigd-front:in, rigd-bus:out_*) for heavy,
its start state; its clean is the offline render only (switching it live needs the FCB router). Scenes:
  heavy, heavy-dry  the Selector off (harmony off): heavy alone on the bus.
  clean, clean-dry  the Selector on: clean alone.
  -dry: the whammy and the clean chorus off (see SCENES).
Harmony isn't compared: it only plays mixed with heavy, and the bus limiter isn't linear.
Each take is aligned to rigd's render by cross-correlation, then compared: RMS, three bands
(< 250 Hz, 250 Hz–2.5 kHz, > 2.5 kHz), and the null (the difference's level against the take's).
Writes OUT_DIR/{scene}-qtractor.wav, {scene}-rigd.wav (render), heavy-rigd-live.wav and parity.csv.
"""

import csv
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments"))
import qtractor_rig as qr  # noqa: E402
import xrun_bench as xb  # noqa: E402

RATE = 48000
DI = Path.home() / "Music/fcb-rig/di-ref.wav"
# Each scene sends its whole switch state (all three are latched, absolute): the Selector (CC 81), the
# whammy (CC 118) and the clean chorus (CC 96). "-dry" turns off the two effects whose sound depends on
# when they started (the whammy's splices, the chorus's LFO), so what's left should null.
SCENES = {
    "heavy": [("cc", 0, 81, 0), ("cc", 0, 118, 127), ("cc", 0, 96, 127)],
    "heavy-dry": [("cc", 0, 81, 0), ("cc", 0, 118, 0), ("cc", 0, 96, 127)],
    "clean": [("cc", 0, 81, 127), ("cc", 0, 118, 127), ("cc", 0, 96, 127)],
    "clean-dry": [("cc", 0, 81, 127), ("cc", 0, 118, 0), ("cc", 0, 96, 0)],
}


def hexmsg(e):
    return f"{0xB0 | e[1]:02X}:{e[2]:02X}:{e[3]:02X}"


def mono(path):
    y, sr = sf.read(path, dtype="float32", always_2d=True)
    assert sr == RATE, (path, sr)
    return y.mean(axis=1)


def db(x):
    return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)


def bands(y):
    f = np.fft.rfftfreq(len(y), 1 / RATE)
    p = np.abs(np.fft.rfft(y)) ** 2
    tot = p.sum() + 1e-20
    return [10 * np.log10(p[m].sum() / tot + 1e-20) for m in (f < 250, (f >= 250) & (f < 2500), f >= 2500)]


def compare(ref, got):
    """ref: rigd's render; got: Qtractor's take. Align got to ref, compare the overlap."""
    n = 1 << int(np.ceil(np.log2(len(ref) + len(got))))
    c = np.fft.irfft(np.fft.rfft(got, n) * np.conj(np.fft.rfft(ref, n)), n)
    lag = int(np.argmax(np.abs(c)))
    lag = lag - n if lag > n // 2 else lag
    a, b = (ref, got[lag:]) if lag >= 0 else (ref[-lag:], got)
    m = min(len(a), len(b))
    a, b = a[:m], b[:m]
    loud = np.abs(a) > 10 ** (-60 / 20)  # where the DI plays, not the silences
    a, b = a[np.argmax(loud):m - np.argmax(loud[::-1])], b[np.argmax(loud):m - np.argmax(loud[::-1])]
    g = float(np.dot(a, b) / (np.dot(b, b) + 1e-20))
    return dict(lag=lag, seconds=round(len(a) / RATE, 2), rms_rigd=round(db(a), 2), rms_qtractor=round(db(b), 2),
                **{f"band{i}_rigd": round(v, 2) for i, v in enumerate(bands(a))},
                **{f"band{i}_qtractor": round(v, 2) for i, v in enumerate(bands(b))},
                null_db=round(db(a - b) - db(b), 1), null_best_gain_db=round(db(a - g * b) - db(b), 1),
                corr=round(float(np.corrcoef(a, b)[0, 1]), 4))


def capture(out, sources, sinks, seconds, padded):
    """Play the padded DI into `sinks` and record `sources` (L, R) with one pw-record each run."""
    rec = subprocess.Popen(["pw-record", "-P", "{ node.name = d84-rec node.autoconnect = false }", "--channels", "2",
                            "--format", "f32", str(out)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    player = None
    try:
        wait_ports("d84-rec:", "-i")
        for src, dst in zip(sources, ("d84-rec:input_FL", "d84-rec:input_FR")):
            xb.sh("pw-link", src, dst)
        player = subprocess.Popen(["pw-play", "-P", "{ node.name = d84-player node.autoconnect = false }", str(padded)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        src = wait_ports("d84-player:", "-o")[0]
        for dst in sinks:
            xb.sh("pw-link", src, dst)
        time.sleep(seconds)
    finally:
        for p in (player, rec):
            if p:
                p.terminate()
                p.wait()


def wait_ports(prefix, direction):
    for _ in range(100):
        ports = [p for p in xb.sh("pw-link", direction).split() if p.startswith(prefix)]
        if ports:
            return ports
        time.sleep(0.05)
    sys.exit(f"no {prefix} ports")


def main(out, rigd, config):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if qr.pid() or xb.owner_driving():
        sys.exit("Qtractor or GuitarMood is running: this bench starts its own rig")
    # pw-play starts before it is linked: a second of silence first, so the phrase plays whole
    y, sr = sf.read(DI, dtype="float32", always_2d=True)
    padded = out / "di-padded.wav"
    sf.write(padded, np.vstack([np.zeros((RATE, y.shape[1]), np.float32), y]), sr, subtype="FLOAT")
    seconds = len(y) / sr + 2.5
    takes = {}
    for scene, events in SCENES.items():
        subprocess.run([rigd, "render", config, scene.split("-")[0], str(DI), str(out / f"{scene}-rigd.wav"),
                        *map(hexmsg, events)], check=True, capture_output=True)
    # rigd live, heavy (its start state; switching it to clean needs the FCB router's MIDI)
    env = dict(__import__("os").environ, PIPEWIRE_QUANTUM="512/48000")
    log = open(out / "rigd-live.log", "w")
    proc = subprocess.Popen([rigd, "run", config, "--silent"], stdout=log, stderr=subprocess.STDOUT, env=env)
    try:
        for _ in range(60):
            if "in parallel" in (out / "rigd-live.log").read_text():
                break
            time.sleep(0.5)
        xb.unlink([(a, b) for a, b in xb.links() if b == "rigd-front:in"])  # the guitar: only the DI plays
        time.sleep(3.0)
        capture(out / "heavy-rigd-live.wav", ["rigd-bus:out_l", "rigd-bus:out_r"], ["rigd-front:in"], seconds, padded)
        takes["heavy-rigd-live"] = ("heavy", out / "heavy-rigd-live.wav")
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    qr.up(helper=False)
    port = xb.qtractor_seq_port()
    speakers, guitar = xb.speaker_links(), xb.guitar_links()
    try:
        xb.unlink(speakers)
        xb.unlink(guitar)
        for scene, events in SCENES.items():
            xb.send(port, events)
            time.sleep(3.0)
            if s := xb.speaker_links():
                xb.unlink(s)
            path = out / f"{scene}-qtractor.wav"
            capture(path, ["Qtractor:Rig/out_1", "Qtractor:Rig/out_2"], ["Qtractor:Guitar/in_1", "Qtractor:Guitar/in_2"],
                    seconds, padded)
            takes[f"{scene}-qtractor"] = (scene, path)
    finally:
        xb.relink(guitar)
        xb.relink(speakers)
        qr.down()
    rows = []
    for name, (scene, path) in takes.items():
        row = dict(take=name, **compare(mono(out / f"{scene}-rigd.wav"), mono(path)))
        rows.append(row)
        print(row, flush=True)
    with open(out / "parity.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(*sys.argv[1:4])
