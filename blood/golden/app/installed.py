"""`guitarmood install`, `uninstall` and `covers`, and the old scripts' names, beside today's Python, in made-up homes.

    python blood/golden/app/installed.py APP SCRATCH     APP: the built `guitarmood`; SCRATCH: an empty folder

The owner's own launcher, icon and hyprland.lua are never read or written: HOME is inside SCRATCH for both sides.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

REPO = Path(__file__).resolve().parents[3]
APP, SCRATCH = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
BIN = SCRATCH / "bin"
BIN.mkdir(parents=True)
(BIN / "update-desktop-database").write_text('#!/bin/sh\necho "refresh ${1#$HOME}" >> "$HOME/asked"\n')
(BIN / "update-desktop-database").chmod(0o755)
# the program with its guard beside it, as build-app leaves them
OWN = SCRATCH / "made/guitarmood"
OWN.parent.mkdir()
shutil.copy(APP, OWN)
Path(f"{OWN}-guard").write_text("")
checks = wrong = 0
HYPR = ".config/hypr/hyprland.lua"
ENTRY = ".local/share/applications/guitarmood.desktop"


def ok(what, good, more=""):
    global checks, wrong
    checks += 1
    wrong += not good
    if not good:
        print("WRONG", what, str(more)[:900], flush=True)


def env(home):
    return {"HOME": str(home), "PATH": f"{BIN}:/usr/bin", "LANG": "C.UTF-8", "RIG_REPO": str(REPO), "PYTHONPATH": os.environ.get("PYTHONPATH", ""), "PYTHONDONTWRITEBYTECODE": "1"}


def blood(home, *a, app=OWN):
    r = subprocess.run([app, *a], env=env(home), cwd=SCRATCH, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def python(home, what):
    code = f"import sys; sys.path[:0] = [{str(REPO)!r}, {str(REPO / 'guitarmood/src')!r}]; from guitarmood import covers, install; {what}"
    r = subprocess.run([sys.executable, "-c", code], env=env(home), cwd=SCRATCH, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def files(home):
    out = {}
    for f in sorted(home.rglob("*")):
        if f.is_file():
            t = f.read_text()
            if f.name == "guitarmood.desktop":
                line = next(x for x in t.splitlines() if x.startswith("Exec="))
                t = t.replace(line, "Exec=")
            out[str(f.relative_to(home))] = t
    return out


OURS = "-- GuitarMood (begin): managed by `uv run guitarmood install`\nold rules\n-- GuitarMood (end)\n"
for name, text in {"no Hyprland": None, "rules of their own": "-- mine\no.bind(1)\n\n\n", "our old rules in the middle": f"a = 1\n\n{OURS}b = 2\n", "a half block": OURS.split("old")[0], "empty": "", "é ▸": "-- é ▸"}.items():
    homes = [SCRATCH / f"{side}-{name.replace(' ', '-')}" for side in ("python", "blood")]
    for h in homes:
        h.mkdir()
        if text is not None:
            (h / HYPR).parent.mkdir(parents=True)
            (h / HYPR).write_text(text)
    for step in ("install", "install", "uninstall", "uninstall"):
        p, b = python(homes[0], f"install.{step}()"), blood(homes[1], step)
        ok(f"{name}: {step} ends the same", p[0] == b[0] == 0 and p[1].replace(str(homes[0]), "~") == b[1].replace(str(homes[1]), "~"), (p, b))
        ok(f"{name}: {step} leaves the same files", files(homes[0]) == files(homes[1]), (files(homes[0]), files(homes[1])))
        if step == "install":
            line = next(x for x in (homes[1] / ENTRY).read_text().splitlines() if x.startswith("Exec="))
            ok(f"{name}: the launcher starts this program", line == f'Exec=omarchy-launch-or-focus "^guitarmood$" "{OWN} window rig=1 repo={REPO} guard={OWN}-guard"', line)

# the way back to the Python program is today's own entry, word for word
(BIN / "uv").write_text("#!/bin/sh\n")
(BIN / "uv").chmod(0o755)
back = [SCRATCH / "back-python", SCRATCH / "back-blood"]
for h in back:
    h.mkdir()
python(back[0], "install.install()")
blood(back[1], "install")
new = (back[1] / ENTRY).read_text()
r = blood(back[1], "install", "--python")
ok("back to the Python launcher with one command", r[0] == 0 and (back[1] / ENTRY).read_text() == (back[0] / ENTRY).read_text() and "uv run --project" in (back[1] / ENTRY).read_text(), r)
ok("and to this one again", blood(back[1], "install")[0] == 0 and (back[1] / ENTRY).read_text() == new)

# what the installed window shows of the board: the same as Python's board.py on the same rigs/
said = """
import json
from guitarmood import board, covers
from guitarmood.board import fx
import fcb_router as pm
b = board.Board()
row = lambda sws: [{"sw": s.sw, "kind": s.kind, "key": s.key, "label": s.label, "detail": s.detail} for _, s in sorted(sws.items())]
known, out = covers.albums(), []
for pc, rig in b.rigs.items():
    f = b.fx[pc]
    out.append({"pc": pc, "acoustic": rig.get("scene") == "acoustic", "boost": b.block_default(pc, "boost"), "drive": b.block_default(pc, "drive"),
        "rhythm": f["scenes"][0], "lead": f["scenes"][1], "lead_pedal": bool(f.get("boost")), "legacy": f.get("legacy"), "boost_label": b.block_label(pc, "boost"),
        "drive_label": b.block_label(pc, "drive"), "cover": f"cover:{rig['name']}" if rig["name"] in known else "", "reference": rig.get("reference", ""), "vibe": b.vibe.get(pc)})
p = fx.params()
print(json.dumps({"start_bank": b.start_bank, "start_pc": b.start_pc, "cc_delay": p["delay.on"]["cc"], "cc_mod": p["mod.on"]["cc"],
    "volume_db": [pm.volume_db(v) for v in range(128)], "travel": [pm.volume_travel(v) for v in range(128)], "presets": out,
    "banks": [{"number": n, "title": x.title, "scenes": x.kind == "scenes", **{k: x.presets.get(k) for k in ("heavy", "clean", "harmony", "acoustic")},
               "switches": row(x.switches), "subtitle": x.subtitle, "name": x.name, "tagline": x.tagline, "tempo": str(x.song.get("tempo_bpm") or ""),
               "scale_note": x.song.get("harmony_scale_note", ""), "scale": x.song.get("harmony_scale", "")} for n, x in b.banks.items()],
    "songs": [{"pc": pc, "bank": bk, "sw": sw, "switches": row(b.switches(bk, pc)), "settings": pc in b.settings} for pc, (bk, sw) in b.song_pc.items()]}))
"""
(SCRATCH / "board.py").write_text(f"import sys; sys.path[:0] = [{str(REPO)!r}, {str(REPO / 'guitarmood/src')!r}]\n" + said)
home = SCRATCH / "board"
(home / ".cache").mkdir(parents=True)
if os.environ.get("HOME_REAL"):
    shutil.copytree(Path(os.environ["HOME_REAL"]) / ".cache/tone3000-rig", home / ".cache/tone3000-rig", copy_function=os.symlink)  # captures, only read
r = subprocess.run([sys.executable, SCRATCH / "board.py"], env=env(home), capture_output=True, text=True)
p, b = json.loads(r.stdout or "{}"), blood(home, "rig", "board")
b = json.loads(b[1]) if b[0] == 0 else {"said": b[2]}
bare = lambda x: {k: bare(v) for k, v in x.items() if v is not None} if isinstance(x, dict) else [bare(v) for v in x] if isinstance(x, list) else round(x, 9) if isinstance(x, float) else x
for k in p or ["board"]:
    a, c = bare(p.get(k)), bare(b.get(k))
    if isinstance(a, list) and isinstance(c, list) and len(a) == len(c) and a and isinstance(a[0], dict):
        key = "pc" if "pc" in a[0] else "number"
        a, c = ({x[key]: x for x in y} for y in (a, c))
        a, c = ({i: x for i, x in a.items() if c.get(i) != x}, {i: x for i, x in c.items() if a.get(i) != x})
    ok(f"the board's {k}", p and a == c, (a, c, b.get("said"), r.stderr[-300:]))

home = SCRATCH / "refused"
home.mkdir()
Path(f"{OWN}-guard").unlink()
r = blood(home, "install")
ok("without its guard it installs nothing", r[0] == 1 and "guard" in r[2] and not files(home), r)
r = blood(home, "install", "now")
ok("nor with a word it doesn't know", r[0] == 2 and not files(home), r)

# covers: which are missing, by what's in the folder
folder = home / ".config/guitarmood/covers"
folder.mkdir(parents=True)
left = "import json; print(json.dumps([len(covers.albums()), [f\"  {r['artist']} – {r['album']}\" for r in covers.missing()], [covers.slug(r) for r in covers.missing()]]))"
for have in (0, 5):
    n, names, slugs = json.loads(python(home, left)[1])
    r = blood(home, "covers", "missing")
    ok(f"covers: the same are missing with {have} there", r[0] == 1 and r[1].splitlines() == [f"{n} presets, {len(names)} covers missing in {folder}", *names], (r[1][:300], names[:3]))
    for i, s in enumerate(slugs[:5]):
        (folder / f"{s}{'.png' if i % 2 else '.jpg'}").write_text("a picture")
for s in json.loads(python(home, left)[1])[2]:
    (folder / f"{s}.jpg").write_text("a picture")
r = blood(home, "covers", "missing")
ok("and none with all there", r[0] == 0 and " 0 covers missing" in r[1], r)

# the old names
same = [(["tone3000", "check"], ["tone3000.py", "check"]), (["rig", "show"], ["rig.py", "show"]), (["rig", "host"], ["qtractor_rig.py", "host"]), (["rig", "host"], ["qtractor_rig", "host"]),
        (["router", "table", "--repo", str(REPO), "--program", str(OWN)], ["fcb_router.py", "table", "--repo", str(REPO), "--program", str(OWN)]), (["listen"], ["coach.py"]), (["tabs"], ["tabs.py"])]
for new, old in same:
    a, b = blood(home, *new), blood(home, *old)
    ok(f"{' '.join(old[:2])} is {' '.join(new[:2])}", a == b and (a[1] or a[2]) and "guitarmood shot OUT" not in a[2], (a, b))
stem = next(p.stem for p in sorted((REPO / "rigs").glob("*.json")))
py = subprocess.run([sys.executable, str(REPO / "knobs.py"), stem], env=env(home), capture_output=True, text=True)
for w in ("knobs", "knobs.py"):
    r = blood(home, w, stem)
    ok(f"{w} answers as knobs.py", r[:2] == (py.returncode, py.stdout) and r[1], (r, py.stdout[:200], py.stderr[-300:]))
for w in ("guitar_match", "guitar_match.py", "studio", "rigsim.py"):
    r = blood(home, w, *(["--nothing"] if w == "rigsim.py" else []))
    ok(f"{w} is in it", "guitarmood shot OUT" not in r[2] and (r[1] or r[2] or w == "studio"), r)
# studio_analysis's words, and nothing else's
a, b = blood(home, "studio_analysis.py", "overview", "nosuch"), blood(home, "listen", "overview", "nosuch")
ok("studio_analysis.py overview is listen's", a == b and a[0] == 1 and a[2].startswith("listen: "), (a, b))
for w in ([], ["bars", "x"], ["score", "x", "y", "1"], ["separate", "x", "y"]):
    r = blood(home, "studio_analysis", *w)
    ok(f"studio_analysis {w} says its four words", r[0] == 2 and r[1].count("\n  studio_analysis ") == 4 and "listen" not in r[1], r)

# tune with no uv anywhere: the sheet is changed, and what didn't run is said
copy = SCRATCH / "tuned"
shutil.copytree(REPO / "rigs", copy / "rigs", ignore=shutil.ignore_patterns(".tune-history"))
sheet = (copy / "rigs/tone.csv").read_text()
NONE = SCRATCH / "no-programs"
NONE.mkdir()
bare = env(home) | {"RIG_REPO": str(copy), "PATH": str(NONE)}
for words, after in ((["@clean", "fatter"], "has the change"), (["--undo"], "is back as it was")):
    r = subprocess.run([OWN, "tone3000", "tune", *words], env=bare, cwd=SCRATCH, capture_output=True, text=True)
    ok(f"tune {words[0]} without uv says the render didn't run", r.returncode == 0 and r.stdout.count("Not run: the render") == 1 and after in r.stdout and "preset(s) changed" in r.stdout, r)
    ok("and the sheet is what it says", ((copy / "rigs/tone.csv").read_text() == sheet) == (words[0] == "--undo"))
(NONE / "uv").write_text("#!/bin/sh\nexit 3\n")
(NONE / "uv").chmod(0o755)
r = subprocess.run([OWN, "tone3000", "tune", "@clean", "fatter"], env=bare, cwd=SCRATCH, capture_output=True, text=True)
ok("a render that fails is said too", r.returncode == 0 and "Not finished: the render" in r.stdout, r)
print(f"{checks} checks, {wrong} wrong")
sys.exit(1 if wrong else 0)
