# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""D101's bench (experiments/d101/bench.py) again with D104's tab: the same synthetic Take, made-up
transcription and QC, rendered by this checkout's render.py; its rows, QC checks and 390 px contact
frames go beside this file (bench.csv, checks.csv, frames/after.jpg), D101's own files untouched.

  uv run experiments/d104/tab_bench.py WORK [CASE ...]   (default: after)
"""

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("d101_bench", HERE.parent / "d101" / "bench.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)
bench.HERE = HERE  # its CSVs and frames go here

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    bench.main(sys.argv[1], sys.argv[2:] or ["after"])
