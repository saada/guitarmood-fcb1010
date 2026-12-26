"""The pitch shift on the disk: `guitarmood rigwork ... tuning ST` beside GuitarMood's own retune.py, on copies in a scratch folder.

    python golden/app/pitch.py APP SCRATCH     (from blood/, GuitarMood's Python; about 20 s)

Both get the same tone.csv and the same made-up presets, and every file must end up the same, byte for byte. Then it reads the
sources: one place in the app may tell the rig another pitch.
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

if __name__ == "__main__":  # window.py reads this file too, and has its own
    leave.nothing()

BLOOD = Path(__file__).resolve().parents[2]
REPO = BLOOD.parent
PYTHON = """
import json, sys
from guitarmood import retune
from guitarmood.board import t3k
if sys.argv[1] == "make":
    t3k.PRESETS.mkdir(parents=True, exist_ok=True)
    for i, r in enumerate(t3k.load_rigs()):
        if i % 5 == 4:
            continue  # not built yet
        ps = [("outputLevel", 0.75), *([("pitchEnabled", 0.0), ("pitchSemitones", 0.0)] if i % 3 else []), ("made up", 1.0)]
        node = t3k.Node("PRESET").set("name", r["name"])
        params = t3k.Node("Params")
        for k, v in ps:
            params.children.append(t3k.Node("Param").set("id", k).set("value", v))
        node.children += [t3k.Node("Other").set("value", 3), params]
        (t3k.PRESETS / f"{t3k.preset_id(r['name'])}.t3kpreset").write_bytes(t3k.dump_preset(node))
else:
    for x in sys.argv[2:]:
        try:
            print(json.dumps({"st": int(x), "presets": retune.set_tuning(int(x))}))
        except (Exception, SystemExit) as e:
            print(json.dumps({"error": type(e).__name__}))
"""


def copy(to):
    """Our scripts, the presets' sources and an empty home."""
    (to / "home").mkdir(parents=True)
    repo = to / "repo"
    shutil.copytree(REPO / "rigs", repo / "rigs")
    shutil.copytree(REPO / "guitarmood/src", repo / "guitarmood/src", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(REPO / "lib", repo / "lib", ignore=shutil.ignore_patterns("__pycache__"))
    for f in REPO.glob("*.py"):
        shutil.copy(f, repo)
    return repo


def env(at, **more):
    return {"PATH": "/usr/bin", "LANG": "C.UTF-8", "HOME": str(at / "home"), "PYTHONPATH": str(at / "repo/guitarmood/src"), "PYTHONDONTWRITEBYTECODE": "1", **more}


def python(at, *args, **more):
    p = subprocess.run([sys.executable, "-c", PYTHON, *map(str, args)], env=env(at, **more), cwd=at, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr[-2000:]
    return [json.loads(x) for x in p.stdout.splitlines() if x.startswith("{")]


def files(at):
    return {str(f.relative_to(at)): f.read_bytes() for d in ("home/.config", "repo/rigs") for f in sorted((at / d).rglob("*")) if f.is_file()}


def main():
    app, scratch = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    a, b = scratch / "blood", scratch / "python"
    copy(a)
    copy(b)
    python(a, "make")
    shutil.copytree(a / "home", b / "home", dirs_exist_ok=True)
    checks, wrong = 0, []

    def ok(what, good, more=""):
        nonlocal checks
        checks += 1
        if not good:
            wrong.append(what)
            print("  wrong:", what, more)

    def both(st, name, **more):
        p = subprocess.run([str(app), "rigwork", str(a / "home"), str(a / "repo"), "tuning", str(st)], env=env(a, **more), capture_output=True, text=True)
        mine, theirs = json.loads(p.stdout), python(b, "set", st, **more)[0]
        ok(f"{name}: the same answer", mine == theirs if "error" not in theirs else "error" in mine, f"{mine} {theirs}")
        x, y = files(a), files(b)
        ok(f"{name}: the same files", x == y, [k for k in x if x.get(k) != y.get(k)][:4])
        return mine

    made = len(list((a / "home").rglob("*.t3kpreset")))
    ok("there are presets to change", made > 10, made)
    for st in (-1, -2, -12, 0, 3, 12):
        both(st, f"{st}")
    ok("a pitch that is there already changes no preset", both(12, "12 again") == {"st": 12, "presets": 0})
    # rigd plays the downshift: a file carries none of it, and all of a shift up
    for st in (-3, 2, 0):
        both(st, f"{st}, rigd's own downshift", RIG_DOWNSHIFT="rigd")
    for d in (a, b):
        f = d / "repo/rigs/tone.csv"
        f.write_bytes(f.read_bytes().replace(b"\n", b"\r\n"))
    both(-4, "a sheet with other line ends")
    before = files(a)
    ok("13 is refused", "error" in both(13, "13") and files(a) == before)
    # a preset that can't be read: the sheet goes back
    for d in (a, b):
        f = sorted((d / "home").rglob("*.t3kpreset"))[-1]
        f.write_bytes(b"not a preset")
    before = files(a)
    p = subprocess.run([str(app), "rigwork", str(a / "home"), str(a / "repo"), "tuning", "5"], env=env(a), capture_output=True, text=True)
    ok("a broken preset says so", "error" in json.loads(p.stdout), p.stdout)
    ok("and the sheet is as it was", files(a)["repo/rigs/tone.csv"] == before["repo/rigs/tone.csv"])

    # who may move it
    where = {}
    for f in BLOOD.rglob("*.blood"):
        rel = str(f.relative_to(BLOOD))
        if rel.startswith(("vendor/", "golden/")) or "test" in f.name or "/golden" in rel or "golden.blood" in rel or "/bench/" in rel:
            continue
        for line in f.read_text().splitlines():
            code = line.split("//")[0]
            for name, look in (("asks", r'\.Router\("pitch '), ("sends", r"send_sysex\(.*0x7D"), ("others", r"work\.Retune\b|retune\.sysex\("), ("star", r"retune\.star_text\("), ("verb", r'"tuning", \['), ("set", r"\.pitch\.set\("), ("by hand", r'"F0", *"7D", *"01"')):
                if re.search(look, code):
                    where.setdefault(name, []).append(rel)
    ok("one place tells the rig, one writes the sheet, and one call leads to both", where == {
        "asks": ["app/pitch.blood"], "sends": ["router/alsa/seq.blood"], "star": ["rigwork/tuning.blood"], "verb": ["app/pitch.blood"], "set": ["app/screen.blood"], "by hand": ["applogic/retune.blood"]}, where)
    print(f"{checks} checks, {len(wrong)} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
