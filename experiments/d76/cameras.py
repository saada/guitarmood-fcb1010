"""D76: the camera checks on fixture.py's two folders (fake devices: JPEGs on disk).

  uv run --project guitarmood experiments/d76/cameras.py FIXTURES > experiments/d76/camera-checks.csv
FIXTURES holds ready/ and mixed/ (fixture.py OUT/ready ready; fixture.py OUT/mixed mixed).
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path
from guitarmood.filming_bridge import fixture_shoot

import filming  # noqa: E402


def main():
    root = Path(sys.argv[1])
    tmp = Path(tempfile.mkdtemp(prefix="d76-cams-"))
    print("fixture,check,level,luma,moved,detail")
    for mode in ("ready", "mixed"):
        fx = root / mode
        specs = json.loads((fx / "shorts/angles.json").read_text())
        refs = filming.framing_refs(fx / "shorts/takes")
        for s in specs:
            shot = filming.snapshot(s, tmp / f"{mode}-{s['name']}.jpg", fixture_shoot(fx / "shots"))
            c = filming.check_camera(s, shot, refs.get(s["name"]))
            print(mode, c["id"], c["level"], c.get("luma") if c.get("luma") is not None else "",
                  c.get("moved") if c.get("moved") is not None else "", '"' + c["detail"] + '"', sep=",")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
