"""Runs highway.json through the built library and counts every mismatch.

    TZ=America/New_York python3 blood/golden/window/replay_highway.py /path/to/libgmblood.so
"""
import json
import os
import sys
import tempfile
from pathlib import Path

from lib import Bridge, Tally

os.environ.pop("GUITARMOOD_REDUCED_MOTION", None)
tally = Tally()
for c, case in enumerate(json.loads(Path(__file__).with_name("highway.json").read_text())["cases"]):
    with tempfile.TemporaryDirectory() as d:
        os.environ["SHORTS_SECTION"] = d + "/section.json"
        store = Path(d) / "highway.json"
        if case["file"]:
            store.write_text(case["file"])
        b, props, want, read = Bridge(sys.argv[1], "highway"), {"pinned": False, "results": {}}, {}, {}
        for i, s in enumerate(case["steps"]):
            read |= s["read"]
            r = b.call(s["slot"], s["args"], {"now": s["now"], "ns": "0", "hex": "0", "mono": s["mono"]}, read)
            got = r.get("props", {"error": r.get("error")})
            props |= got
            want |= s["props"]
            at = f"case {c} step {i} {s['slot']}"
            first = s["slot"] == "start"  # Python's view before a Section is the property's default in the host
            tally.check(at + " props", {k: v for k, v in props.items() if not first or k not in ("view", "speed")},
                        {k: v for k, v in want.items() if not first or k not in ("view", "speed")})
            tally.check(at + " view set", ("view" in got, "results" in got), (s["built"] > 0, s["cards"] > 0))
            tally.check(at + " signals", r.get("signals"), [["optionsChanged"]] * s["options"])
            if not first:  # Python's went out as it was made
                tally.check(at + " effects", r.get("effects"), s["effects"])
            tally.check(at + " file", store.read_text() if store.exists() else None, s["file"])
tally.end()
