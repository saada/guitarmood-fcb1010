"""`guitarmood covers` beside covers.py, on made-up sites on 127.0.0.1: the same requests, the same files, nearly the same words. Whatever isn't the
installed app fetches nothing.

    python blood/golden/app/covers_fetch.py APP SCRATCH
"""

import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path[:0] = [str(HERE)]
from covers_fake import Sites  # noqa: E402

APP, SCRATCH = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
checks = wrong = 0


def ok(what, good, more=""):
    global checks, wrong
    checks += 1
    wrong += not good
    if not good:
        print("WRONG", what, str(more)[:1500], flush=True)


HOWS = {"Night": b"\x89PNG" + b"p" * 40000, "Dày é": b"\xff\xd8" + b"j" * 9000, "None": "no match", "Artless": "no art", "Page": "a page", "Tiny": "tiny", "Busy Twice": "busy twice", "Busy": "busy", "Broken": "search breaks", "Cut": "cut off"}
repo = SCRATCH / "repo"
(repo / "rigs/albums").mkdir(parents=True)
index = {"_note": "x"} | {f"Preset {i}": {"artist": "Nobody & Co", "album": a, "year": 1984 if i % 2 else "1984", "type": "single" if i % 3 else "album"} for i, a in enumerate(HOWS)}
index["Preset again"] = index["Preset 0"]
(repo / "rigs/albums/index.json").write_text(json.dumps(index))
PYTHON = f"""import sys, urllib.request; sys.path[:0] = [{str(REPO)!r}, {str(REPO / 'guitarmood/src')!r}]
from pathlib import Path
from guitarmood import covers
real = urllib.request.urlopen
def near(req, timeout):
    for site in ("https://musicbrainz.org", "https://coverartarchive.org"):
        if req.full_url.startswith(site): req.full_url = sys.argv[1] + req.full_url[len(site):]
    assert req.full_url.startswith("http://127.0.0.1:")
    return real(req, timeout=timeout)
urllib.request.urlopen = near
covers.time.sleep = lambda _s: None
covers.ALBUMS = Path({str(repo / 'rigs/albums/index.json')!r})
sys.exit(covers.main())"""


def run(side, home, base, **more):
    env = {"HOME": str(home), "PATH": "/usr/bin", "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": ":".join(sys.path), **({"GUITARMOOD_COVERS_STAND_IN": base} if base else {}), **more}
    argv = [sys.executable, "-c", PYTHON, base] if side == "python" else [APP, "covers", "fetch", str(repo)]
    r = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout.replace(str(home), "~").splitlines(), r.stderr


def short(line):
    """Its reasons are its own words."""
    return re.sub(r"(HTTP Error \d+).*?(\)?)$", r"\1\2", line)


files = lambda home: {p.name: p.read_bytes() for p in sorted((home / ".config/guitarmood/covers").glob("*"))} if (home / ".config/guitarmood/covers").exists() else {}  # noqa: E731
out = {}
for side in ("python", "blood"):
    home = SCRATCH / side
    home.mkdir()
    s = Sites(dict(HOWS))
    first = run(side, home, s.base)
    asked = [(re.sub(r"/\d+", "/N", a), b, c) for a, b, c in s.asked]
    s.asked.clear()
    s.script["Artless"] = b"\xff\xd8" + b"k" * 5000
    second = run(side, home, s.base)
    again = [a[0] for a in s.asked if "Night" in a[0]]
    out[side] = first, asked, files(home), second, again
    s.close()
a, b = out["python"], out["blood"]
ok("the same requests, by the same name, in the same order", a[1] == b[1], (a[1][:3], b[1][:3], len(a[1]), len(b[1])))
ok("the same files, whole ones only", {k: v for k, v in a[2].items() if "cut" not in k} == b[2] and len(b[2]) == 4, (list(a[2]), list(b[2])))
cut = lambda xs: [short(x) for x in xs if "Cut" not in x]  # noqa: E731
# Python stops there: http.client.IncompleteRead isn't an OSError (docs/blood-old-bugs.md), so Cut is the last record
ok("the same words", b[0][0] == 1 and cut(a[0][1]) == cut(b[0][1])[:-1] and "IncompleteRead" in a[0][2], (a[0], b[0]))
ok("a picture that breaks off isn't kept", any("no cover art for Nobody & Co – Cut" in x for x in b[0][1]), b[0][1])
ok("the next time fetches what's new, and none twice", b[4] == [] and b[3][1][-1] == "1 fetched, 6 still missing", (b[3], b[4]))

# not the installed app, or nobody there: nothing is asked and nothing changes
trap = SCRATCH / "trap"
trap.mkdir()
(trap / "curl").write_text(f'#!/bin/sh\necho x >> "{SCRATCH}/reached"\nexit 7\n')
(trap / "curl").chmod(0o755)
home, before = SCRATCH / "blood", files(SCRATCH / "blood")
r = run("blood", home, "", PATH=f"{trap}:/usr/bin")
ok("not the installed app: nobody is asked", r[0] == 1 and "Nothing was fetched: this isn't the home" in r[2] and not (SCRATCH / "reached").exists(), r)
ok("nor with covers switched off", run("blood", home, "http://127.0.0.1:9", GUITARMOOD_NO_COVERS="1")[1] == [])
r = run("blood", home, "http://127.0.0.1:9")
ok("offline: said for each, and the covers stay", r[0] == 1 and r[1][-1] == "0 fetched, 6 still missing" and "connection refused" in r[1][1] and files(home) == before, r)
print(f"{checks} checks, {wrong} wrong")
sys.exit(1 if wrong else 0)
