# /// script
# requires-python = ">=3.10"
# dependencies = ["pedalboard>=0.9.26", "numpy"]
# ///
"""Echo ratio (experiments D90): how loud each preset's delay plays against its dry sound.

  uv run experiments/echo_ratio.py [STEM ...] [--sheet tone.csv] [--csv OUT.csv] [--jobs N]

Each delay block (an `echo` with delay_ms > 0) renders through rigsim's engine (the real
TONE3000, then the DAW tail stages) over ~/Music/fcb-rig/di-ref.wav plus TAIL_S of silence,
with no limiter and no spread/align wobble:
  on   the preset with that delay switched on (as its footswitch plays it)
  off  the same preset with that delay off
repeats (dB) = 10 log10(E(on - (1-m) off) / E((1-m) off)), energies over L and R, whole render:
the repeats against the dry that plays beside them (a block at mix m plays (1-m) dry + m wet,
and everything after it in the chain is linear). It scales exactly with the mix's wet:dry
ratio m/(1-m), so tone3000.scale_mix(m, target - repeats) lands a delay on the target.
on_off (dB) = 10 log10(E(on - off) / E(off)), verb_ratio.py's measure, for comparison.
Level lifts (an echo with wet_db <= -60, a dry impulse) are no delay and are skipped.
Nothing in rigs/ is written; --sheet renders a what-if tone.csv.
"""

import argparse
import json
import math
import multiprocessing as mp
import os
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments"))
import rigsim  # noqa: E402
import tone3000 as t3k  # noqa: E402
import verb_ratio as vr  # noqa: E402  (its rigsim patches: no limiter, linear tails)

TAIL_S = 3.0


def delays(rig):
    """[(side, index, spec)] of the preset's delay blocks."""
    return [(side, i, s) for side in ("left", "right") for i, s in enumerate(rig.get(side, []))
            if s.get("type") == "echo" and float(s.get("delay_ms", 0) or 0) > 0
            and not (s.get("wet_db") is not None and s["wet_db"] <= -60)]


def with_echo(rig, role, on):
    """The preset with every delay block of this role (both lanes) on or off."""
    rig = json.loads(json.dumps(rig))
    for side in ("left", "right"):
        for s in rig.get(side, []):
            if s.get("type") == "echo" and s.get("role") == role and float(s.get("delay_ms", 0) or 0) > 0:
                s["enabled"] = on
    return rig


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("select", nargs="*")
    ap.add_argument("--sheet")
    ap.add_argument("--csv")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--di", default=str(rigsim.DI_DEFAULT))
    args = ap.parse_args(argv)
    jsons = [json.loads(f.read_text()) | {"_file": f.name} for f in sorted(t3k.RIGS.glob("*.json"))]
    sheet = Path(args.sheet).read_text() if args.sheet else (t3k.TONE_CSV.read_text() if t3k.TONE_CSV.exists() else None)
    rigs = [r for r in rigsim.rigs_from(jsons, sheet) if r["_file"].endswith(".json")]
    if args.select:
        rigs = [r for r in rigs if any(s in (Path(r["_file"]).stem, r["name"], str(r["pc"])) or s in r["_file"] for s in args.select)]
    di, _ = rigsim.load_di(args.di)
    rigsim._DI = np.concatenate([di, np.zeros(int(TAIL_S * RATE), np.float32)])
    base = rigsim.base_state()
    out = Path(f"/tmp/echo-ratio-{os.getpid()}")
    out.mkdir(parents=True, exist_ok=True)
    work, plan = [], []
    for r in rigs:
        stem = Path(r["_file"]).stem
        r = rigsim.absolute_files(vr.no_wobble(r))
        roles = sorted({s.get("role") for _, _, s in delays(r)})
        for role in roles:
            spec = next(s for _, _, s in delays(r) if s.get("role") == role)
            plan.append((stem, r, role, spec))
            for v, on in (("on", True), ("off", False)):
                work.append(dict(id=f"{stem}:{role}:{v}", rig=with_echo(r, role, on), base=base, mode="exact",
                                 load_timeout=30.0, live=False, wav=str(out / f"{stem}-{role}-{v}.wav")))
    rigsim.SANDBOX.mkdir(parents=True, exist_ok=True)
    with mp.get_context("fork").Pool(min(args.jobs, len(work)), initializer=rigsim._worker_init) as pool:
        for k, res in pool.imap_unordered(vr.job_render, work):
            if "error" in res or not res.get("loaded", True):
                print(f"{k}: {res.get('error') or res.get('load_errors') or 'models never landed'}", file=sys.stderr)
    cols = ["pc", "preset", "role", "delay_ms", "feedback", "mix", "reverb", "on_at_load", "on_off_db", "repeats_db"]
    rows = []
    for stem, r, role, spec in plan:
        on, off = (vr.read_f32_wav(out / f"{stem}-{role}-{v}.wav") for v in ("on", "off"))
        m = float(spec.get("mix", 1.0))
        on_off = 10 * math.log10(((on - off) ** 2).sum() / (off ** 2).sum())
        repeats = 10 * math.log10(((on - (1 - m) * off) ** 2).sum() / (((1 - m) * off) ** 2).sum())
        rows.append(dict(pc=r["pc"], preset=stem, role=role, delay_ms=spec.get("delay_ms"), feedback=spec.get("feedback"),
                         mix=m, reverb="y" if spec.get("reverb") else "", on_at_load=int(bool(spec.get("enabled", True))),
                         on_off_db=round(on_off, 2), repeats_db=round(repeats, 2)))
    print("  ".join(f"{c:>12}" for c in cols))
    for x in sorted(rows, key=lambda x: (x["pc"], x["role"])):
        print("  ".join(f"{str(x.get(c, '')):>12}" for c in cols))
    if args.csv:
        with open(args.csv, "w") as fh:
            fh.write(",".join(cols) + "\n")
            for x in sorted(rows, key=lambda x: (x["pc"], x["role"])):
                fh.write(",".join(str(x.get(c, "")) for c in cols) + "\n")
    for f in out.glob("*.wav"):
        f.unlink()
    out.rmdir()


RATE = rigsim.RATE

if __name__ == "__main__":
    main()
