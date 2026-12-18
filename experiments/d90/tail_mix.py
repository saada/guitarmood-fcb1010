# /// script
# dependencies = ["numpy"]
# ///
"""D90 (run from the repo root): rigd's live tail mix (CC 64 + n on the tail channel, D90), offline: Maiden Heavy (PC 0) plays its
room as heavy tail 0 at its built mix. Renders: as built, the CC at the built mix, at double, at 0."""
import json, subprocess, sys
from pathlib import Path
import numpy as np
RIGD = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "rig-host/target/release/rigd"
Path("/tmp/d90").mkdir(exist_ok=True)
CFG = Path.home() / "Music/fcb-rig/rigd/config.json"
SRC = Path.home() / "Music/fcb-rig/di-ref.wav"
DI = Path("/tmp/d90/di-plus-silence.wav")
raw = SRC.read_bytes(); i = raw.index(b"data") + 8
x = np.frombuffer(raw[i:], "<f4")
N = len(x)
y = np.concatenate([x, np.zeros(3 * 48000, np.float32)]).astype("<f4").tobytes()
import struct
DI.write_bytes(struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(y), b"WAVE", b"fmt ", 16, 3, 1, 48000, 48000 * 4, 4, 32, b"data", len(y)) + y)
tails = json.loads((Path.home() / "Music/fcb-rig/tails/tails.json").read_text())["0"]
m0 = tails["convolvers"][0]["mix"]
print("tail 0:", tails["convolvers"][0]["labels"][0], "built mix", m0)

def render(name, *midi):
    out = f"/tmp/d90/{name}.wav"
    subprocess.run([str(RIGD), "render", str(CFG), "heavy", str(DI), out, *midi], capture_output=True, check=True)
    raw = Path(out).read_bytes(); i = raw.index(b"data") + 8
    return np.frombuffer(raw[i:], "<f4").reshape(-1, 2).astype(np.float64)

cc = lambda v: f"B8:40:{v:02X}"
off = render("tail-off", "B8:00:00")           # tail 0 switched off: the dry it was given, untouched
base = render("tail-built", "B8:00:7F")
same = render("tail-cc-built", "B8:00:7F", cc(round(m0 * 127)))
dbl = render("tail-cc-double", "B8:00:7F", cc(round(2 * m0 * 127)))
zero = render("tail-cc-zero", "B8:00:7F", cc(0))

a, b = 36000 + N + 4800, 36000 + N + 96000  # 0.1-2 s after the DI ends (rigd plays 0.75 s of silence first)
tail = lambda y: float((y[a:b] ** 2).sum())
for name, y, m in (("cc at built", same, round(m0 * 127) / 127), ("cc double", dbl, round(2 * m0 * 127) / 127), ("cc zero", zero, 0.0)):
    got = 10 * np.log10(tail(y) / tail(base))
    ideal = 20 * np.log10(m / m0) if m else float("-inf")
    print(f"{name:12} tail energy vs built: {got:+6.2f} dB  (ideal {ideal:+.2f})")
print(f"tail switched off vs built: {10 * np.log10(tail(off) / tail(base)):+.2f} dB")
