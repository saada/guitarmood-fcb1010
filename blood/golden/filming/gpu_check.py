"""A GPU whose encoder fails: a stand-in `ffmpeg` first on PATH says no to any VAAPI encode, after writing half a file, and
passes everything else on. Render's encode must come out by x264, the same frames in Python and Blood, with nothing left over.
Run it from blood/: PYTHON golden/filming/gpu_check.py PATH_OF_BLOOD (PYTHONPATH as for make.py)"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import make  # noqa: E402
import render

HERE = Path("/tmp/bf-gpu")
real = shutil.which("ffmpeg")
shutil.rmtree(HERE, ignore_errors=True)
(HERE / "bin").mkdir(parents=True)
tool = HERE / "bin/ffmpeg"
tool.write_text(f"""#!/bin/sh
for a in "$@"; do last="$a"; case "$a" in h264_vaapi) gpu=1;; esac; done
if [ "$gpu" ]; then echo asked >> {HERE}/asked; printf half > "$last"; echo "Failed to encode: the GPU said no" >&2; exit 171; fi
exec {real} "$@"
""")
tool.chmod(0o755)
os.environ["PATH"] = f"{HERE}/bin:{os.environ['PATH']}"
d = Path(make.ROOT) / "take"
clip = ["nice", "-n", "19", "ffmpeg", "-v", "error", "-nostdin", "-y", "-threads", "1", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=30:d=2", "-f", "lavfi", "-i", "sine=d=2", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", f"{d}/wide.mkv"]
shutil.rmtree(make.ROOT, ignore_errors=True)
(d / ".render").mkdir(parents=True)
subprocess.run(clip, check=True)
render.SIZE = (108, 192)
out, used = render._encode(d, {"take_start": 0.2, "duration": 1.0}, [(0.0, 1.0, "wide", 0.0)], {"wide": {"path": f"{d}/wide.mkv", "offset": 0.0, "spec": {"name": "wide"}}}, d / "wide.mkv", d / ".render", lambda *a: None, lambda: False, 0.05, 1.0, None, "short.mp4", "vaapi")
want = [used, render.probe(out)["duration"], make.md5_of(out, "v"), make.md5_of(out, "a")]
shutil.rmtree(make.ROOT)
python_asked = len((HERE / "asked").read_text().split())
case = {"f": "run.encode", "in": {"make": [clip], "encode": {"shots": [{"start": 0.0, "end": 1.0, "src": 0.0, "path": f"{d}/wide.mkv", "offset": 0.0, "spec": {"name": "wide"}}], "take_start": 0.2, "duration": 1.0, "master": f"{d}/wide.mkv", "work": f"{d}/.render", "out_name": "short.mp4", "kind": "vaapi", "width": 108, "height": 192}}, "want": make.dumps(want)}
(HERE / "case.jsonl").write_text(json.dumps(case) + "\n")
r = subprocess.run([sys.argv[1], "run", "filming.golden.main", "--", str(HERE / "case.jsonl")], capture_output=True, text=True)
asked = len((HERE / "asked").read_text().split()) - python_asked
print(f"Python: {want[0]} after {python_asked} refused; Blood: {asked} refused, {r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-400:]}")
if "0 wrong" not in r.stdout:
    print(r.stdout[-1500:])
shutil.rmtree(HERE)
sys.exit(not (used == "x264" and asked == python_asked == 1 and "1 checks, 0 wrong" in r.stdout))
