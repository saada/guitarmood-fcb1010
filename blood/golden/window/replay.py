"""Runs history.json through the built library, in the same /tmp folder, and counts every mismatch.

    TZ=America/New_York python3 blood/golden/window/replay.py /path/to/libgmblood.so
"""
import ctypes
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path("/tmp/gm-window-golden")
lib = ctypes.CDLL(sys.argv[1])
lib.gm_call.restype = ctypes.c_int64
lib.gm_call.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
out = ctypes.create_string_buffer(1 << 22)


def call(q):
    b = json.dumps(q, ensure_ascii=False).encode()
    n = lib.gm_call(b, len(b), out, len(out))
    return json.loads(out.raw[:n]) if n > 0 else {"error": f"returned {n}"}


def tree():
    r = {}
    for p in sorted(ROOT.rglob("*")):
        if p.is_file():
            st = p.stat()
            keep = p.suffix == ".bak" or p.parent.name == "edit"
            r[str(p.relative_to(ROOT))] = [p.read_text(), st.st_mode & 0o777, st.st_mtime_ns if keep else 0]
    return r


checks = wrong = 0
for c, steps in enumerate(json.loads(Path(__file__).with_name("history.json").read_text())["cases"]):
    shutil.rmtree(ROOT, ignore_errors=True)
    (ROOT / "edit").mkdir(parents=True)
    want = {}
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
        q = {"bridge": "history", "store": str(ROOT / "store"), **s["at"]}
        r = call({**q, "slot": s["slot"], "args": s["args"], "state": s["state"]})
        signals, effects = list(r.get("signals", [])), list(r.get("effects", []))
        if any(e[0] == "revert_install" for e in effects):  # the host's part: the revert, then its answer
            r = call({**q, "slot": "done", "state": r["props"],
                      "args": [{"error": "the PR has conflicts"} if c % 2 == 0 else {"restart": True}]})
            signals += r["signals"]
            effects += r["effects"]
        want = {k: v for k, v in {**want, **s["tree"]}.items() if k not in s["removed"]}
        for what, got, exp in [("props." + k, r.get("props", {}).get(k), v) for k, v in s["props"].items()] + [
                ("signals", signals, s["signals"]), ("effects", effects, s["effects"]), ("files", tree(), want)]:
            checks += 1
            if got != exp:
                wrong += 1
                if wrong <= 12:
                    if what == "files":
                        k = next(k for k in {**got, **exp} if got.get(k) != exp.get(k))
                        got, exp = (k, got.get(k)), exp.get(k)
                    print(f"MISMATCH case {c} step {i} {s['slot']} {what}:\n  got  {str(got)[:400]}\n  want {str(exp)[:400]}", r.get("error", ""))
shutil.rmtree(ROOT, ignore_errors=True)
print(f"{checks} checks, {wrong} wrong")
sys.exit(1 if wrong else 0)
