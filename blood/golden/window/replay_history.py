"""Runs history.json through the built library, in the same /tmp folder, and counts every mismatch.

    TZ=America/New_York python3 blood/golden/window/replay_history.py /path/to/libgmblood.so
"""
import json
import os
import shutil
import sys
from pathlib import Path

from lib import Bridge, Tally, tree

ROOT = Path("/tmp/gm-window-golden")
os.environ["GUITARMOOD_HISTORY"] = str(ROOT / "store")
dated = lambda p: p.suffix == ".bak" or p.parent.name == "edit"  # noqa: E731
tally = Tally()
for c, steps in enumerate(json.loads(Path(__file__).with_name("history.json").read_text())["cases"]):
    shutil.rmtree(ROOT, ignore_errors=True)
    (ROOT / "edit").mkdir(parents=True)
    want, b = {}, Bridge(sys.argv[1], "history")
    for i, s in enumerate(steps):
        if "files" in s:
            want = dict(s["files"])
            for name, (text, mode, mtime) in want.items():
                p = ROOT / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text)
                p.chmod(mode)
                if mtime:
                    os.utime(p, ns=(mtime, mtime))
            continue
        b.state = json.dumps(s["state"]).encode()
        r = b.call(s["slot"], s["args"], s["at"])
        signals, effects = list(r.get("signals", [])), list(r.get("effects", []))
        if any(e[0] == "app.revert_install" for e in effects):  # the app's part: the revert, then its answer
            r = b.call("done", [{"error": "the PR has conflicts"} if c % 2 == 0 else {"restart": True}], s["at"])
            signals += r["signals"]
            effects += r["effects"]
        want = {k: v for k, v in {**want, **s["tree"]}.items() if k not in s["removed"]}
        at = f"case {c} step {i} {s['slot']}"
        for k, v in s["props"].items():
            tally.check(f"{at} props.{k}", r.get("props", {}).get(k), v)
        tally.check(f"{at} signals", signals, s["signals"])
        tally.check(f"{at} effects", effects, [["app." + e[0], *e[1:]] for e in s["effects"]])
        tally.check(f"{at} files", tree(ROOT, dated), want)
shutil.rmtree(ROOT, ignore_errors=True)
tally.end()
