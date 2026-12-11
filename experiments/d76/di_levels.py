"""D76: the input level of the owner's kept passes (read only), which set the DI check's limits.

  uv run --project guitarmood experiments/d76/di_levels.py [SHORTS] > experiments/d76/owner-di-levels.csv
SHORTS defaults to ~/Music/fcb-rig/shorts. One row per pass DI: section, stamp, the levels di_stats reads.
"""

import sys
from pathlib import Path

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import filming  # noqa: E402


def main():
    shorts = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "Music/fcb-rig/shorts"
    print("section,pass,seconds,peak_db,p95_db,clipped")
    for wav in sorted((shorts / "passes").glob("*/*.wav")):
        st = filming.di_stats(wav)
        if st:
            print(wav.parent.name, wav.stem, st["seconds"], st["peak_db"], st["p95_db"], st["clipped"], sep=",")


if __name__ == "__main__":
    main()
