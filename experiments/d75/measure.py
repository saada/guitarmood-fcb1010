"""D75: the PIPELINE on the owner's real songs (read only) and what it costs.

  uv run --project guitarmood python experiments/d75/measure.py
-> experiments/d75/real.csv   each song and Section: stage, gate, next action (with TODAY'S PLAN's hint)
   experiments/d75/cost.csv   snapshot() timings: first read, cached (a stat walk), after a new pass line
   experiments/d75/plan.csv   TODAY'S PLAN today, with the pipeline's hints and without (D74's)
Nothing is written to the owner's folders: the 13-song timings run on a fresh fixture.py tree in a tmp folder.
"""

import csv
import json
import statistics
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

import pipeline  # noqa: E402
import plan as plans  # noqa: E402
import practice  # noqa: E402
import progress  # noqa: E402


def timed(fn, n=200):
    out = []
    for _ in range(n):
        t = time.perf_counter()
        fn()
        out.append((time.perf_counter() - t) * 1000)
    return round(statistics.median(out), 3), round(max(out), 3)


def main():
    real = pipeline.Paths.default()
    today = date.today()
    st = practice.plan_status(today=today)
    hint = {"main": (st.get("plan") or {}).get("main"), "state": st.get("state")}

    t0 = time.perf_counter()
    snap = pipeline.snapshot(real, plan=hint)
    first = round((time.perf_counter() - t0) * 1000, 2)
    rows = []
    for c in snap["songs"]:
        rows.append({"song": c["id"], "section": "", "stage": c["stage_title"], "gate": f"{c['gate']['done']}/{c['gate']['total']}",
                     "progress": c["gate"]["progress"], "next": c["next"]["label"], "why": c["next"]["why"]})
        for r in c["gate"]["sections"]:
            rows.append({"song": c["id"], "section": r["id"], "stage": "", "gate": f"{r['clean_full']}/{pipeline.GATE_CLEAN}",
                         "progress": r["progress"], "next": "",
                         "why": f"{r['words']} · {r['passes']} passes, {r['old_full']} at 100 % under an older rule"})
    with (HERE / "real.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    cost = [{"what": "real: first snapshot (imports warm)", "median_ms": first, "max_ms": first, "n": 1}]
    m, x = timed(lambda: pipeline.snapshot(real, plan=hint))
    cost.append({"what": "real: cached snapshot (stat walk)", "median_ms": m, "max_ms": x, "n": 200})
    with tempfile.TemporaryDirectory() as tmp:
        sys.path.insert(0, str(HERE))
        import fixture  # a fresh copy: the fixture's files name their own folder
        fixture.main(Path(tmp) / "t")
        p = pipeline.Paths(records=Path(tmp) / "t/records", section=Path(tmp) / "t/shorts/section.json")
        t0 = time.perf_counter()
        s12 = pipeline.snapshot(p)
        first12 = round((time.perf_counter() - t0) * 1000, 2)
        with (HERE / "twelve.csv").open("w", newline="") as f:  # the SIMULATED fixture, one song per stage, in order
            w = csv.writer(f)
            w.writerow(["song", "stage", "next", "enabled", "why"])
            for c in s12["songs"]:
                w.writerow([c["id"], c["stage_title"], c["next"]["label"], c["next"]["enabled"], c["next"]["why"]])
        cost.append({"what": "13 songs: first snapshot", "median_ms": first12, "max_ms": first12, "n": 1})
        m, x = timed(lambda: pipeline.snapshot(p))
        cost.append({"what": "13 songs: cached snapshot (stat walk)", "median_ms": m, "max_ms": x, "n": 200})
        k = [0]

        def new_pass():
            k[0] += 1
            with p.log.open("a") as f:
                f.write(json.dumps({"t": f"2026-12-12T10:{k[0] // 60 % 60:02d}:{k[0] % 60:02d}", "section": "as-i-am-solo",
                                    "speed": 0.8, "loop": None, "rule": progress.RULE, "score": 70, "clean": False}) + "\n")
            pipeline.snapshot(p)
        m, x = timed(new_pass, 100)
        cost.append({"what": "13 songs: a new pass line, then snapshot", "median_ms": m, "max_ms": x, "n": 100})
    with (HERE / "cost.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(cost[0]))
        w.writeheader()
        w.writerows(cost)

    # TODAY'S PLAN with and without the hints
    lib = practice.library()
    sections = [{"id": x["id"], "name": x["name"], "seconds": round(x["end"] - x["cue"], 2)} for x in lib]
    ps = progress.passes(practice.SECTION.with_name("practice-log.jsonl"))
    h = pipeline.plan_hints(practice.SECTION, lib, ps)
    cur = practice.current_id()
    out = []
    for label, kw in (("D74 (no hints)", {}), ("D75 (pipeline hints)", {"priority": h["priority"], "filmed": h["filmed"]})):
        p = plans.build(today, sections, ps, current=cur, **kw)
        for s in p["steps"]:
            out.append({"plan": label, "main": p["main"], "step": s["title"], "section": s["section"], "speed": s["speed"],
                        "minutes": s["minutes"], "why": s["why"]})
    with (HERE / "plan.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(json.dumps({"hints": h, "cost": cost}, indent=1))
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
