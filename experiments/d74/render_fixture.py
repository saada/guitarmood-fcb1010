# /// script
# requires-python = ">=3.10"
# ///
"""D74: copies of the Shorts folder for offscreen renders of TODAY'S PLAN. Reads the owner's Sections,
grids, log and state; writes only under OUT, never into ~/Music/fcb-rig.

  python3 experiments/d74/render_fixture.py OUT VARIANT
VARIANT:
  real      the owner's files as they are (every pass under an older rule, no notes files yet)
  rescored  + D72's rescores of the 13 kept DIs (practice-rescore.jsonl) and D71's notes of the 11 usable
            passes: what GuitarMood will read once it has rescored and once 4 new passes have notes
  new       the library only: no passes (a brand-new user)
  empty     nothing: no Section (GET STARTED)
  paused    rescored + a plan run saved mid-step 2 (GuitarMood restarted: RESUME)
  done      rescored + a finished plan and SIMULATED passes during it (drawn, not played: the
            summary's wording only)
"""
import csv
import json
import shutil
import sys
import time
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE.parent / "d71"))
import plan as plans  # noqa: E402
import weak_spots as ws  # noqa: E402

SHORTS = Path("~/Music/fcb-rig/shorts").expanduser()
TODAY = date(2026, 12, 10)


def copy_real(out):
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in ("sections", "grids"):
        shutil.copytree(SHORTS / name, out / name)
    shutil.copy(SHORTS / "section.json", out / "section.json")
    shutil.copy(SHORTS / "practice-log.jsonl", out / "practice-log.jsonl")
    state = json.loads((SHORTS / "practice-state.json").read_text())
    state.update(trainer=False, click="off")
    (out / "practice-state.json").write_text(json.dumps(state))


def add_rescores(out):
    keys = {json.loads(line)["t"]: json.loads(line)["key"] for line in (out / "practice-log.jsonl").read_text().splitlines()}
    rows = []
    for r in csv.DictReader(open(HERE.parent / "d72" / "rescore.csv")):
        rows.append({"t": r["t"], "key": keys[r["t"]], "for": 3, "rule": 3, "wav": r["wav"], "score": float(r["new_score"]),
                     "clean": r["new_clean"] == "True", "expected": int(r["expected"]), "hit": int(r["new_hit"]),
                     "timing": {"within_25ms": float(r["new_within_25ms"])}, "pitch_ok": float(r["new_pitch_ok"]),
                     "latency_ms": float(r["new_latency_ms"])})
    (out / "practice-rescore.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    import render_fixture as d71  # D71's: the 11 usable passes' notes files
    tmp = out.with_name(out.name + "-d71")
    d71.main(tmp)
    shutil.copytree(tmp / "passes", out / "passes", dirs_exist_ok=True)
    shutil.rmtree(tmp)


def built_plan(out):
    import practice
    return practice.today_plan(out / "section.json", TODAY)


def add_run(out, state):
    p = built_plan(out)
    t0 = datetime(2026, 12, 10, 21, 0, 0).timestamp()
    run = plans.new_run(p, t0, trainer_before=False)
    if state == "paused":
        plans.count(run, True, t0)
        plans.advance(run, t0 + 190, "time")  # the warm-up
        plans.count(run, True, t0 + 200)
        run["saved_at"] = t0 + 340  # 2:20 into the weak spots, then GuitarMood closed
        run["drilled"] = (p["steps"][1].get("loop") or None)
    else:  # done: every step played through; SIMULATED passes during it
        plans.count(run, True, t0)
        t, lines = t0, []
        speeds = {"warmup": [0.75] * 3, "weak": [0.85, 0.85, 0.85, 0.9, 0.9, 0.9, 0.95], "find": [0.85] * 5,
                  "ladder": [0.75, 0.75, 0.75, 0.8, 0.8, 0.8, 0.85], "perform": [0.85], "review": [0.5, 0.5, 0.5]}
        log = [json.loads(line) for line in (out / "practice-log.jsonl").read_text().splitlines()]
        key_of = {e["section"]: e["key"] for e in log}
        lib = {s.stem: json.loads(s.read_text()) for s in (out / "sections").glob("*.json")}
        for k, step in enumerate(p["steps"]):
            sec = lib[step["section"]]
            key = key_of.get(step["section"]) or f"{sec['record']}|{float(sec['cue']):.3f}|{float(sec['end']):.3f}"
            run["drilled"] = run["drilled"] or (step.get("loop") if step["kind"] == "weak" else None)
            for j, sp in enumerate(speeds[step["kind"]]):
                secs = (sec["end"] - sec["cue"]) / sp if step["kind"] != "weak" else 8.0 / sp
                t += secs
                clean = step["kind"] in ("ladder", "perform") and sp >= 0.8 or step["kind"] == "warmup"
                lines.append({"t": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t)), "section": step["section"],
                              "name": sec["name"], "key": key, "speed": sp, "loop": step.get("loop") if step["kind"] == "weak" else None,
                              "score": 70.0 + 10 * clean + j, "clean": clean, "expected": 340, "hit": 320 if clean else 300,
                              "timing": {"within_25ms": 0.8 if clean else 0.7}, "pitch_ok": 0.6, "rule": 3, "seconds": round(secs, 1),
                              **({"best": f"New best: clean at {round(sp * 100)} %"} if clean and step["kind"] == "ladder" and sp == 0.85 else {})})
            plans.advance(run, t + 1, "passes" if step.get("passes") else "time")
        with open(out / "practice-log.jsonl", "a") as f:
            f.write("".join(json.dumps(e) + "\n" for e in lines))
    run["saved_at"] = run.get("saved_at") or time.time()
    (out / "practice-plan.json").write_text(json.dumps(run, indent=1))


def main(out, variant):
    out = Path(out)
    if variant == "empty":
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        return
    copy_real(out)
    if variant == "new":
        (out / "practice-log.jsonl").unlink()
        return
    if variant in ("rescored", "paused", "done"):
        add_rescores(out)
    if variant in ("paused", "done"):
        add_run(out, variant)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
