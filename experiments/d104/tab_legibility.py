# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""The tab overlay's digits, measured (D104): D101's strip (render.py at 4e7c883) against this one.

Each version's tab_ass draws the same notes (a riff on four strings and a run over all seven, frets
"8" and "18" so the digit's full height shows) over a black 1080x1920 frame; ffmpeg's libass burns one
frame in at full size, and the same frame is scaled to 390 px wide (a phone's width in CSS px, the
area filter a phone's downscale would use). The digit height is the bounding box of the bright pixels
of the note on the now-line; the strip is checked against render.SAFE.

  uv run experiments/d104/tab_legibility.py [OUT]   -> tab_legibility.csv beside this file, PNGs in OUT
Nothing touches the rig, ~/Music or ~/.config.
"""

import csv
import importlib.util
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))
import render as after  # noqa: E402


def load_before():
    src = Path("/tmp/d104_render_before.py")
    if not src.is_file():
        src.write_text(subprocess.run(["git", "-C", str(REPO), "show", "4e7c883:render.py"], capture_output=True, text=True,
                                      check=True).stdout)
    spec = importlib.util.spec_from_file_location("render_before", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T = 3.0  # the frame
PROBE = 0.6  # the probe note "8" on string 3 is PROBE s ahead of the now-line at T, nothing near it on its string


def notes_for(case):
    if case == "riff-4-strings":  # strings 3-6, 8ths at 120 bpm
        out = [{"t": 0.5 + 0.25 * i, "string": 3 + i % 4, "fret": 18 if i % 3 else 5, "tech": ""} for i in range(40)]
    else:  # a run over all seven strings, 16ths
        out = [{"t": 0.5 + 0.125 * i, "string": 1 + i % 7, "fret": 18 if i % 2 else 7, "tech": ""} for i in range(80)]
    out = [n for n in out if not (n["string"] == 3 and abs(n["t"] - T - PROBE) < 0.5)]
    out.append({"t": T + PROBE, "string": 3, "fret": 8, "tech": ""})
    return sorted(out, key=lambda n: n["t"])


def frame(mod, notes, out_png, bar_s=None):
    kw = {"bar_s": bar_s} if "bar_s" in mod.tab_ass.__code__.co_varnames else {}
    text, rep = mod.tab_ass(notes, [{"out": 0.0, "src": 0.0, "len": 12.0}], 12.0, "Song · Artist", "Solo", (1080, 1920), **kw)
    ass = out_png.with_suffix(".ass")
    ass.write_text(text)
    for w, png in ((1080, out_png), (390, out_png.with_name(out_png.stem + "@390.png"))):
        vf = f"ass={ass.name}" + (f",scale={w}:-2:flags=area" if w != 1080 else "")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x3a6ea5:s=1080x1920:d=4:r=60",
                        "-ss", f"{T:.3f}", "-frames:v", "1", "-vf", vf, png.name], cwd=out_png.parent, check=True)
    return rep


def digit_height(png, w):
    """The bright pixels of the note on the now-line (its fret, "8"): their bounding box height in px."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(png), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    h = len(raw) // w
    img = np.frombuffer(raw, np.uint8).reshape(h, w).astype(float)
    return img


def measure(mod, img, w, notes, pps):
    k = w / 1080
    lay = mod.tab_layout((w, round(1920 * k)), *([after.tab_strings(notes)] if mod is after else []))
    strings = lay.get("strings") or list(range(1, 8))
    y = lay["rows"][strings.index(3)]
    x = lay["x_now"] + PROBE * pps * k
    half_w, half_h = 0.5 * lay["font"], 0.5 * lay["gap"]
    y0, y1, x0, x1 = int(y - half_h), int(y + half_h) + 1, int(x - half_w), int(x + half_w) + 1
    box = img[y0:y1, x0:x1]
    bright = box > 0.75 * box.max()  # the digit's white, not the grey string line through it
    rows = np.where(bright.any(axis=1))[0]
    return {"digit_px": int(rows[-1] - rows[0] + 1) if len(rows) else 0, "font_px": round(lay["font"], 1),
            "strings": len(strings), "strip_top": round(lay["y0"], 1), "strip_bottom": round(lay["y1"], 1),
            "strip_left": round(lay["x0"], 1), "strip_right": round(lay["x1"], 1)}


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    before = load_before()
    rows = []
    for case in ("riff-4-strings", "run-7-strings"):
        notes = notes_for(case)
        for name, mod in (("before", before), ("after", after)):
            png = out / f"{name}-{case}.png"
            rep = frame(mod, notes, png, bar_s=2.0)
            for w, p in ((1080, png), (390, png.with_name(png.stem + "@390.png"))):
                img = digit_height(p, w)
                m = measure(mod, img, w, notes, rep["px_per_s"])
                safe = after.SAFE
                k = w / 1080
                inside = (m["strip_left"] >= safe["left"] * k - 0.5 and m["strip_right"] <= w - safe["right"] * k + 0.5
                          and m["strip_top"] >= safe["top"] * k - 0.5 and m["strip_bottom"] <= 1920 * k - safe["bottom"] * k + 0.5)
                rows.append({"version": name, "case": case, "width": w, **m, "px_per_s": rep["px_per_s"],
                             "seconds_on_strip": round((m["strip_right"] - m["strip_left"]) / (rep["px_per_s"] * k), 2),
                             "inside_safe": inside, "png": p.name})
                print(rows[-1], flush=True)
    with (HERE / "tab_legibility.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/d104-tab")
