# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""D76's made-up Shorts folder: a Section, three Angles whose "snapshots" are JPEGs on disk (no camera
is ever opened: GUITARMOOD_FILM_SHOTS), a recent pass DI and an older keeper whose framing the
fretboard frame has moved away from. Everything here is simulated.

  uv run experiments/d76/fixture.py OUT [ready|mixed]
    ready  every Angle answers, all bright, framed as the keeper but the fretboard (moved)
    mixed  the picking phone is dim, the wide BRIO isn't plugged in (no JPEG)
Then point GuitarMood at it: SHORTS_SECTION=OUT/shorts/section.json SHORTS_RECORDS=OUT/records
GUITARMOOD_FILM_SHOTS=OUT/shots.
"""

import json
import os
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

SR = 48000


def jpg(path, vf, src="testsrc2=s=1080x1920:d=1"):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src, "-frames:v", "1",
                    "-vf", f"{vf},scale=270:480", "-q:v", "5", str(path)], check=True)


def di(path, seconds=40.0, level=0.45, seed=1):
    """Plucked notes, 4 a second, decaying: a DI at about the owner's level (peak ~-7 dBFS)."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * SR)) / SR
    x = np.zeros_like(t)
    for k, t0 in enumerate(np.arange(0.5, seconds - 0.5, 0.25)):
        f = 82.4 * 2 ** (rng.integers(0, 24) / 12)
        tt = t[int(t0 * SR):int((t0 + 0.6) * SR)] - t0
        x[int(t0 * SR):int(t0 * SR) + len(tt)] += level * rng.uniform(0.5, 1.0) * np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.15)
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def build(out, mode="ready"):
    out = Path(out)
    shorts, records, shots = out / "shorts", out / "records", out / "shots"
    for d in (shorts / "sections", records, shots):
        d.mkdir(parents=True, exist_ok=True)
    record = records / "metropolis-pt-1.flac"
    record.write_bytes(b"made up: only its name and existence matter here")
    sections = {"metropolis-pt-1-the-solo": {"name": "Metropolis solo", "cue": 300.0, "first_note": 304.0, "end": 346.0},
                "metropolis-pt-1-unison": {"name": "Metropolis unison", "cue": 410.0, "first_note": 414.0, "end": 452.0}}
    for k, (sid, s) in enumerate(sections.items()):
        (shorts / "sections" / f"{sid}.json").write_text(json.dumps({**s, "record": str(record), "order": k + 1}, indent=1))
    first = next(iter(sections))
    (shorts / "section.json").write_text(json.dumps({**sections[first], "record": str(record), "id": first}, indent=1))
    (shorts / "angles.json").write_text(json.dumps([
        {"name": "fretboard", "kind": "srt", "port": 9001, "role": "fretboard"},
        {"name": "picking", "kind": "srt", "port": 9002, "role": "picking"},
        {"name": "wide", "kind": "v4l2", "device": "/dev/v4l/by-id/usb-made-up-video-index0", "size": "1920x1080", "fps": 30,
         "role": "wide", "rotate": 90}], indent=1))
    # the cameras' frames (what GUITARMOOD_FILM_SHOTS hands the pre-flight instead of a camera)
    jpg(shots / "fretboard.jpg", "crop=iw/2:ih/2:iw/4:0")                 # moved: the keeper saw the middle
    jpg(shots / "picking.jpg", "eq=brightness=-0.42" if mode == "mixed" else "eq=brightness=0.02",
        "testsrc=s=1080x1920:d=1")
    if mode != "mixed":
        jpg(shots / "wide.jpg", "hue=h=40", "smptehdbars=s=1080x1920:d=1")
    # an older keeper, with the framing FILM IT saved when it kept it
    old = shorts / "takes" / "metropolis-solo" / "20261209-201502"
    old.mkdir(parents=True, exist_ok=True)
    (old / "take.json").write_text(json.dumps({"take": 1, "section": {**sections[first], "record": str(record), "id": first},
                                               "recorded": "2026-12-09 20:15:02", "audio": [], "angles": {}, "dropped": [],
                                               "keeper": True}, indent=1))
    jpg(old / "framing" / "fretboard.jpg", "crop=iw/2:ih/2:iw/4:ih/4,hflip")
    jpg(old / "framing" / "picking.jpg", "eq=brightness=0.02", "testsrc=s=1080x1920:d=1")
    jpg(old / "framing" / "wide.jpg", "hue=h=40", "smptehdbars=s=1080x1920:d=1")
    os.symlink(old.name, old.parent / "keeper") if not (old.parent / "keeper").exists() else None
    # a pass Practice kept 20 minutes ago (its DI: the input level)
    p = shorts / "passes" / "metropolis-solo" / time.strftime("%Y%m%d-%H%M%S", time.localtime(time.time() - 1200))
    di(p.with_suffix(".wav"))
    t = time.time() - 1200
    os.utime(p.with_suffix(".wav"), (t, t))
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print(build(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "ready"))
