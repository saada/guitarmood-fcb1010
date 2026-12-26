"""Stand-ins for everything a filming session reaches outside: a camera (given ffmpeg's arguments), the rig (a folder and the
Section's seconds) and a player. All they give is made up. FILM_CLIPS is the folder of made-up clips; no device is opened.

    stand_ins.py camera ARGS... | rig DIR SECONDS | player FILE
"""
import os
import shutil
import sys
import time
from pathlib import Path

CLIPS = Path(os.environ.get("FILM_CLIPS") or Path(__file__).resolve().parent)


def camera(args):
    out = Path(args[-1])
    # which camera: the USB one's device, or the phone's port
    said = " ".join(args)
    name = "wide" if "/made/up/" in said else "picking" if "19002" in said or ":9002" in said else "fretboard"
    if "-frames:v" in args:
        if (CLIPS / f"{name}.gone").exists():
            print("No such file or directory", file=sys.stderr)
            return 1
        shutil.copyfile(CLIPS / f"{name}.jpg", out)
        return 0
    data = (CLIPS / f"{name}{out.suffix}").read_bytes()
    lose = (CLIPS / "lose").read_text().split() if (CLIPS / "lose").exists() else []
    takes = len([d for d in out.parent.parent.iterdir() if d.is_dir() and not d.is_symlink()])
    ends = 0.4 if f"{name}:{takes}" in lose else 1.0
    with out.open("wb") as f:  # it grows as a recording does, faster than life
        for i in range(36):
            if i / 36 >= ends:
                time.sleep(60)  # the phone went: nothing more comes
            f.write(data[len(data) * i // 36:len(data) * (i + 1) // 36])
            f.flush()
            time.sleep(0.1)
    time.sleep(60)
    return 0


def rig(folder, _seconds, *_count_in):
    long = float((CLIPS / "seconds").read_text())
    time.sleep(long)
    for f in sorted(CLIPS.glob("*.wav")):
        shutil.copyfile(f, Path(folder) / f.name)
    return 0


if __name__ == "__main__":
    what, rest = sys.argv[1], sys.argv[2:]
    if what == "player":
        (CLIPS / "played").open("a").write(rest[0] + "\n")
        time.sleep(1.5)
        sys.exit(0)
    sys.exit(camera(rest) if what == "camera" else rig(*rest))
