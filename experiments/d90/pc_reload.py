# /// script
# dependencies = ["numpy"]
# ///
"""D90 (run from the repo root, the rig down): does a Program Change to the loaded preset re-read its file? rigd render, heavy instance."""
import shutil, subprocess, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, '.')
import tone3000 as t3k
RIGD = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "rig-host/target/release/rigd"
CFG = Path.home() / "Music/fcb-rig/rigd/config.json"
DI = Path.home() / "Music/fcb-rig/di-ref.wav"
P = t3k.PRESETS / "de64e214fee0524b8e5dd446141f9c52.t3kpreset"
BAK = Path("/tmp/d90/maiden-heavy.backup")  # the live preset, put back byte for byte after the bench
BAK.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(P, BAK)

def render(name, *midi):
    out = f"/tmp/d90/{name}.wav"
    r = subprocess.run([str(RIGD), "render", str(CFG), "heavy", str(DI), out, *midi], capture_output=True, text=True)
    print(name, r.stdout.strip(), r.stderr.strip()[-300:])
    raw = Path(out).read_bytes()
    i = raw.index(b"data") + 8
    return np.frombuffer(raw[i:], "<f4").reshape(-1, 2).astype(np.float64)

def patch(mix):
    n = t3k.load_t3kb(P.read_bytes())
    for ch in n.child("ChainSnapshot").children:
        blocks = ch.children
        idx = 5 if ch.type == "ChainBlocks" else 3
        blocks[idx].set("enabled", True).set("mix", mix)
    t3k.atomic_write(P, t3k.dump_preset(n))

try:
    a = render("orig-pc", "C0:00")
    patch(0.9)
    b = render("patched-pc", "C0:00")
    c = render("patched-nopc")
    db = lambda x, y: 10 * np.log10(((x - y) ** 2).sum() / (y ** 2).sum() + 1e-30)
    print(f"patched+PC vs orig: {db(b, a):.1f} dB   patched no PC vs orig: {db(c, a):.1f} dB")
finally:
    shutil.copy2(BAK, P)
    print("restored", P.read_bytes() == BAK.read_bytes())
