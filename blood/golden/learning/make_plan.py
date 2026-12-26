"""Golden data for blood/learning's plan: the answers of plan.py on made-up passes. Every number compares exactly.

    PYTHONPATH=. python blood/golden/learning/make_plan.py [--check]
"""
import json
import re
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]), str(HERE)]
import plan  # noqa: E402
from make_progress import loop_bars, passes_of, plain  # noqa: E402

plan.iso = lambda t: (datetime(2026, 3, 1) + timedelta(seconds=t)).strftime("%Y-%m-%dT%H:%M:%S")  # no time zone in the data


def step_out(s):
    return {**{k: v for k, v in s.items() if k != "loop"}, "loop_bars": loop_bars(s["loop"])}


def plan_out(p):
    return {**{k: v for k, v in p.items() if k != "v"}, "steps": [step_out(s) for s in p["steps"]]}


def run_out(run):
    return {k: run[k] for k in ("step", "acc", "since", "saved_at", "wraps", "started", "ended", "state", "log")}


def case(seed):
    r = random.Random(seed)
    n = r.choice((0, 1, 4, 4, 4, 4))
    sections = [{"id": f"s{k}", "name": f"Song {k}", "seconds": r.choice((None, round(r.uniform(8, 300), 2)))} for k in r.sample(range(4), n)]
    ps = passes_of(r, r.choice((0, 2, 8, 30, 90)), date(2026, 1, 5))
    if r.random() < 0.35:
        for p in ps:
            p["clean"] = False
    if r.random() < 0.3:
        for p in ps:
            p["seconds"] *= r.choice((1, 20))
    if r.random() < 0.1:
        for p in ps:
            p["rule"], p["current"] = 2, False
    for p in ps:
        p["best"] = r.choice(("", "", "New best: clean at 85 %", "New best at 60 %: 62 (was 58)", "a", "b"))
    today = (date.fromisoformat(ps[-1]["day"]) if ps else date(2026, 3, 1)) + timedelta(days=r.choice((0, 0, 1, 2, 3, 9)))
    weak = r.choice((None, {"need": r.randint(0, 4), "passes": 3, "drill": None},
                     {"need": 0, "passes": 9, "drill": {"loop": [2, r.choice((2, 3))], "speed": r.choice((0.55, 0.7)),
                                                       "clean_at": r.choice((None, 0.7)), "played_at": r.choice((None, 0.65))}}))
    current = r.choice((None, "s1", "s3", "gone"))
    priority = r.choice((None, {"s0": 0.5, "s2": 0.5, "s1": 0.2}, {"s3": 0.9}))
    filmed = r.choice(((), (), ("s0",), ("s1", "s2"), ("s0", "s1", "s2", "s3")))
    p = plan.build(today, sections, ps, current, weak, priority=priority, filmed=filmed)
    w = weak and {"need": weak["need"], "passes": weak["passes"], "drill": weak["drill"] and {
        "loop_bars": loop_bars(weak["drill"]["loop"]), **{k: weak["drill"][k] for k in ("speed", "clean_at", "played_at")}}}
    speeds = [{"step": s["i"], "best_clean": b, "saved": v, "speed": plan.resolve_speed(s, b, v)[0], "take": plan.resolve_speed(s, b, v)[1]}
              for s in p["steps"] for b, v in ((None, None), (0.85, 0.6), (1.0, None), (None, 0.65))]
    now, ops = float((datetime.combine(today, datetime.min.time()) - datetime(2026, 3, 1)).total_seconds() + 1000), []
    run = plan.new_run(p, now)
    start = now
    for _ in range(r.choice((0, 10, 24))):
        now += r.choice((0.5, 30.25, 200.0, 500.125))
        op = r.choice(("play", "pause", "wrap", "next", "time", "resume", "due", "due") + (("stop",) if r.random() < 0.2 else ()))
        said = None
        if op in ("play", "pause"):
            said = plan.count(run, op == "play", now)
        elif op == "wrap":
            run["wraps"] += 1
        elif op in ("next", "time"):
            plan.advance(run, now, op)
        elif op == "stop":
            plan.finish(run, now)
        elif op == "resume":
            run["saved_at"] = now - 0.25
            plan.resumed(run, now)
        ops.append({"op": op, "now": now, "stamp": plan.iso(now), "said": said, "due": plan.due(run, now), "elapsed": plan.elapsed(run, now),
                    "left": plan.left(run, now), "run": json.loads(json.dumps(run_out(run))), "states": plan.step_states(run)})
    d = r.choice((None, {"bars": [1, r.choice((1, 2))], "before": {"miss": r.choice((0.31, 0.5)), "passes": r.choice((2, 6))},
                        "today": {"miss": r.choice((0.3, 0.75, 0.1)), "passes": r.choice((0, 1, 5))}}))
    if r.random() < 0.5:  # the passes around the plan's start count too
        run["started"] = f"{today - timedelta(days=r.choice((0, 3, 9)))}T00:00:30"
    rc = plan.recap(run, ps, d)
    return {"day": today.isoformat(), "sections": sections, "passes": [plain(x) for x in ps], "current": current, "weak": w,
            "hints": {"priority": priority or {}, "filmed": list(filmed)}, "plan": plan_out(p), "speeds": speeds,
            "start": start, "start_stamp": plan.iso(start), "ops": ops, "recap_started": run["started"],
            "drilled": d and {"loop_bars": loop_bars(d["bars"]), "before": d["before"], "today": d["today"]}, "recap": rc}


if __name__ == "__main__":
    out = HERE / "plan.json"
    new = '{"cases":[\n' + ",\n".join(json.dumps(case(k), separators=(",", ":"), allow_nan=False) for k in range(44)) + "\n]}\n"
    new = re.sub(r" \(D\d+\)", "", new)  # the notebook's numbers: Blood leaves them out of what the owner reads
    if "--check" in sys.argv:
        same = out.read_text() == new
        print("plan.json matches plan.py" if same else "plan.json differs from plan.py")
        sys.exit(0 if same else 1)
    out.write_text(new)
    print(f"{out}: {len(new)} bytes")
