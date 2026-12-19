"""D102: do the kept stems line up with the Backings sample for sample, so the stem mixer's subtraction
(the Backing less its drums or vocals) takes a part out cleanly? Read only: the owner's songs and stems.

For each song: no-guitar - no-guitar-no-vocals - vocals.flac (should be silence, if the kept vocals stem is
the one the Backings were mixed from), and as a control the vocals stem's own level, and the residual
with the vocals stem shifted 1 sample (how much alignment matters). 60 s from 30 s in.
  uv run --with numpy --with soundfile experiments/d102/stem_null.py > experiments/d102/stem-null.csv
"""
import subprocess
import sys
from pathlib import Path

import numpy as np

REC = Path.home() / "Projects/shorts/records"


def load(path, start=30, dur=60):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(dur), "-i", str(path), "-ac", "2",
                          "-ar", "48000", "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<f4").reshape(-1, 2).astype(np.float64)


def db(x):
    return 10 * np.log10(np.mean(x ** 2) + 1e-20)


print("song,vocals_db,residual_db,residual_vs_vocals_db,shift1_residual_db,drums_db,band_minus_drums_db")
for d in sorted((REC / "stems").iterdir()):
    song = d.name
    ng, ngnv = load(REC / "backing" / f"{song}.no-guitar.flac"), load(REC / "backing" / f"{song}.no-guitar-no-vocals.flac")
    voc, drums = load(d / "vocals.flac"), load(d / "drums.flac")
    n = min(len(ng), len(ngnv), len(voc), len(drums))
    ng, ngnv, voc, drums = ng[:n], ngnv[:n], voc[:n], drums[:n]
    res = ng - ngnv - voc
    shifted = ng[1:] - ngnv[1:] - voc[:-1]
    rest = ngnv - drums  # what the "bass & keys" fader plays alone (drums at 0)
    print(f"{song},{db(voc):.1f},{db(res):.1f},{db(res) - db(voc):.1f},{db(shifted):.1f},{db(drums):.1f},{db(rest):.1f}")
    sys.stdout.flush()
