"""The same actions by the Python and by the Blood program, each on its own copy of the same made-up Takes at the same path, and every
file they leave compared byte by byte: compare.py FILM-PROGRAM HOME WORK [break]   (HOME from run.sh; under a minute)

Times of day are masked. A deleted Take differs by design: Blood's goes to the trash. `break` gives Blood another Take to act on, and
must find differences.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

FILM, HOME, WORK = (Path(p).resolve() for p in sys.argv[1:4])
BROKEN = sys.argv[4:] == ["break"]
REPO = Path(__file__).resolve().parents[4]
AT = WORK / "home"
SHORTS = AT / "Music/fcb-rig/shorts"
SPECS = [{"name": "Fretboard", "kind": "srt", "port": 9001, "role": "fretboard", "rotate": 90}, {"name": "picking", "kind": "srt", "port": 9002, "role": "picking", "crop": "left"},
         {"name": "wide", "kind": "v4l2", "device": "/made/up/two", "size": "1920x1080", "fps": 30, "role": "wide"}]
TIME = re.compile(rb'("(?:queued|updated)": )[0-9.e+]+')


def fresh():
    if AT.exists():
        shutil.rmtree(AT)
    shutil.copytree(HOME, AT, symlinks=True)
    # what was filmed says where it was filmed
    for f in AT.rglob("*.json"):
        f.write_text(f.read_text().replace(str(HOME), str(AT)))
    shutil.rmtree(AT / ".local/share/Trash", ignore_errors=True)
    for f in (SHORTS / "backing-queue").glob("render--*"):
        f.unlink()
    for f in SHORTS.glob("takes/*/*/framing"):
        shutil.rmtree(f)
    for n in ("fretboard", "picking", "wide"):  # what a preflight leaves
        f = AT / f".cache/guitarmood/film/{n}.jpg"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"made up " + n.encode())
    return sorted(d for d in (SHORTS / "takes/paper-lanterns-solo").iterdir() if not d.is_symlink())


def files():
    out = {}
    for f in sorted(AT.rglob("*")):
        rel = str(f.relative_to(AT))
        if "Trash" in rel or f.name == ".worker.lock" or rel.startswith(".cache") or f.is_dir() and not f.is_symlink():
            continue
        out[rel] = os.readlink(f).encode() if f.is_symlink() else TIME.sub(rb"\1T", f.read_bytes())
    return out


def python(steps):
    code = "import sys, json\nsys.path.insert(0, %r)\nimport render, angles, filming\n" % str(REPO) + "\n".join(steps)
    env = {"PATH": "/usr/bin", "HOME": str(AT), "SHORTS_RECORDS": str(AT / "Projects/shorts/records"), "SHORTS_NO_WORKER": "1", "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8"}
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=100)
    if r.returncode:
        sys.exit(r.stderr[-1500:])


def blood(*args):
    r = subprocess.run([FILM, f"home:{AT}", *map(str, args)], env={"PATH": "/usr/bin", "HOME": str(AT), "LANG": "C.UTF-8"}, capture_output=True, text=True, timeout=100)
    if r.returncode:
        sys.exit(f"{args}: {r.stdout[-300:]} {r.stderr[-300:]}")


def cases(d):
    x = d[1] if BROKEN else d[2]  # broken: the wrong Take
    thumbs = {n: str(AT / f".cache/guitarmood/film/{n}.jpg") for n in ("fretboard", "picking", "wide")}
    names = list(thumbs)
    yield "keep", [f"render.keep({str(d[2])!r})"], [("keep", x)]
    yield "delete a Take", [f"render.delete({str(d[2])!r})"], [("delete", x)]
    yield "delete the keeper", [f"render.keep({str(d[0])!r}); render.keep({str(d[2])!r}); render.delete({str(d[2])!r})"], [("keep", d[0]), ("keep", d[2]), ("delete", x)]
    yield "queue", [f"render.queue_render({str(d[2])!r})"], [("queue", x)]
    yield "framing", [f"filming.save_framing({str(d[2])!r}, {thumbs!r})"], [("framing", x, *names)]
    yield "cameras", [f"from pathlib import Path; angles.save(Path({str(SHORTS / 'angles.json')!r}), {SPECS!r})"], [("save-angles", json.dumps(SPECS[:2] if BROKEN else SPECS))]
    # the screen's own function, on a stand-in for the screen
    meta = f"sys.path.insert(0, {str(REPO / 'guitarmood/src')!r})\nfrom types import SimpleNamespace as N\nfrom guitarmood.takes_bridge import Takes as B\n"
    meta += f"s = N(_short_dir={str(d[2])!r}, _state={{'short': {{}}}}, _refresh_short=lambda: None)\nB.setMeta(s, 'title', 'Café – “Lanterns”'); B.setMeta(s, 'tags', 'a, b')"
    yield "title and tags", [meta], [("meta", x, "title", "Café – “Lanterns”"), ("meta", x, "tags", "a, b")]


FILMED = """
import time, threading, contextlib
from pathlib import Path
from types import SimpleNamespace as N
import practice
shorts, out = Path(SHORTS), Path(OUT)
practice.select("lanterns-solo", shorts / "section.json")  # as FILM IT does before it films
for f in sorted(shorts.glob("takes/*/*/take.json")):
    if f.parent.is_symlink():
        continue
    was = json.loads(f.read_text())
    to = out / f.parent.name
    to.mkdir(parents=True)
    # what the cameras and the rig left, by looking in the folder; the rest is the Python's
    cams = [N(name=a["name"], stop=lambda a=a: next((x for x in f.parent.glob(a["name"] + ".*") if x.suffix in (".ts", ".mkv")), None)) for a in json.loads((shorts / "angles.json").read_text())]
    me = N(_stop=lambda: None, transport=N(stop=lambda: None), _collect=lambda t: sorted(f.parent.glob("rig-*.wav")), _take_lock=contextlib.nullcontext(), take=None, notify=print)
    t = {"n": was["take"], "section": practice.load_section(shorts / "section.json"), "since": time.mktime(time.strptime(was["recorded"], "%Y-%m-%d %H:%M:%S")),
         "angles": cams, "dropped": list(was["dropped"]), "dir": to, "film": N(take_done=lambda *a: None)}
    practice.Practice._finish(me, t, None)
    # then its score goes in: the judge's own answer (blood/listen is compared with coach.py elsewhere), written by the Python
    of = was.get("film")
    if of:
        rec = {"n": of["n"], "dir": str(to)}
        (to / "rig-DI-1.wav").touch()
        p = N(_state=dict, scorer=lambda *a, **k: of, _passed=lambda *a, **k: "")
        filming.Session._score(N(p=p, pm=practice, _lock=contextlib.nullcontext(), started=of["session"], section=t["section"], n_takes=3, say=print), rec)
for f in sorted((shorts / "film").glob("2*.json")):
    r = json.loads(f.read_text())
    keeper = next((t for t in r["takes"] if t["dir"] == r["keeper"]), None)
    me = N(p=N(section_path=out / "x/section.json", notify=print), _lock=contextlib.nullcontext(), started=r["started"], decided=r["decided"], state={"rendering": "done"}.get(r["state"], r["state"]),
           section_id=r["section"], name=r["name"], n_takes=r["of"], keeper=keeper, takes=r["takes"])
    filming.Session._save_now(me, None)
"""


def filmed():
    """take.json and the session's file as Blood filmed them, and as the Python's own functions write them of the same Takes."""
    fresh()
    out = WORK / "python"
    python([FILMED.replace("SHORTS)", f"{str(SHORTS)!r})").replace("OUT)", f"{str(out)!r})")])
    pairs = [(f, SHORTS / "takes/paper-lanterns-solo" / f.parent.name / "take.json") for f in sorted(out.glob("*/take.json"))]
    pairs += [(f, next(iter((SHORTS / "film").glob(f.name)), Path("/nowhere"))) for f in sorted(out.rglob("2*.json"))]
    bad = 0
    for a, b in pairs:
        # which Take was kept later isn't filming's
        x, y = a.read_bytes(), b.read_bytes().replace(b'"keeper": true', b'"keeper": false')
        if a.parent.name == "film" and b"trashed" in y:  # settling wrote these later: Blood's list of the Takes it moved to the trash, and when
            whole = json.loads(y)
            whole.pop("trashed")
            whole.pop("settled", None)
            y = json.dumps(whole, indent=1).encode() + b"\n"
        if x != y:
            bad += 1
            print("  python", x, "\n  blood ", y)
    print(f"filmed: {len(pairs)} files, {bad} different")
    return len(pairs), bad


def main():
    wrong = total = 0
    if WORK.exists():
        shutil.rmtree(WORK)
    WORK.mkdir(parents=True)
    # the other Take may have gone to the trash by itself: all three are needed here
    subprocess.run([FILM, f"home:{HOME}", "unsettle"], env={"PATH": "/usr/bin", "HOME": str(HOME)}, capture_output=True, timeout=30)
    d = fresh()
    for name, py, bl in cases(d):
        fresh()
        python(py)
        want = files()
        fresh()
        for a in bl:
            blood(*a)
        got = files()
        bad = [k for k in sorted(want.keys() | got.keys()) if want.get(k) != got.get(k)]
        total += len(want.keys() | got.keys())
        wrong += len(bad)
        print(f"{name}: {len(want)} files, {len(bad)} different", *bad[:4])
        for k in bad[:1] if not BROKEN else []:
            print("  python", want.get(k, b"none")[:700], "\n  blood ", got.get(k, b"none")[:700])
    if not BROKEN:
        n, bad = filmed()
        total, wrong = total + n, wrong + bad
    print(f"{total} files compared, {wrong} different")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
