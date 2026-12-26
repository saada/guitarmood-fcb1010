"""Runs onboarding.json through the built library, in the same /tmp folder, and counts every mismatch.

    python3 blood/golden/window/replay_onboarding.py /path/to/libgmblood.so
"""
import json
import os
import resource
import sys
from pathlib import Path

import folder
from lib import Bridge, Tally

os.environ |= folder.ENV
tally = Tally()
flags = folder.ROOT / "onboarding.json"
golden = json.loads(Path(__file__).with_name("onboarding.json").read_text())
for c, steps in enumerate(golden["cases"]):
    if c in (10, 20):
        resource.setrlimit(resource.RLIMIT_RTPRIO, (0, 40 if c == 10 else 0))
    folder.fresh()
    b = Bridge(sys.argv[1], "onboarding")
    props, want, timer = b.about("getStarted")["props"], {}, 0
    for i, s in enumerate(steps):
        folder.put(s["files"])
        r = b.call(s["slot"], s["args"], None, {"remote.state": {"clients": s["phones"]}} if s["phones"] else {})
        folder.unlock()
        got = r.get("props", {"error": r.get("error")})
        props |= got
        want |= s["props"]
        if "steps" in s["props"]:
            want["steps"] = [{**w, **r} for w, r in zip(golden["words"], s["props"]["steps"])]
        timer = r.get("timers", {}).get("refresh", timer)
        at = f"case {c} step {i} {s['slot']}"
        tally.check(at + " props", props, want)
        if i:
            tally.check(at + " told", bool(got), s["sent"] > 0)
        tally.check(at + " timer", timer, s["timer"])
        tally.check(at + " flags", flags.read_text() if flags.exists() else None, s["flags"])
folder.fresh()
folder.ROOT.rmdir()
tally.end()
