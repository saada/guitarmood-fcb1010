"""No Take may be lost: a Short that fails, one that its check refuses, a program killed anywhere, and a full disk.

    python lose.py FILM-PROGRAM HOME WORK        (HOME from run.sh, its last Take rendered and passed; about a minute)

After each: every Take is whole, byte for byte, in Takes or in the trash with its way back. The full disk is a small tmpfs in a
namespace of its own.
"""
import hashlib
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

FILM, HOME, WORK = (Path(p).resolve() for p in sys.argv[1:4])
AT = WORK / "home"
SHORTS, TRASH = AT / "Music/fcb-rig/shorts", AT / ".local/share/Trash"
TAKES = SHORTS / "takes/paper-lanterns-solo"
wrong = checks = 0


def ok(what, good, more=""):
    global wrong, checks
    checks += 1
    wrong += not good
    if not good:
        print("  wrong:", what, more)


def digest(d):
    h = hashlib.sha256()
    for f in sorted(d.iterdir()):
        if f.is_file():
            h.update(f.name.encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


def fresh(many=0):
    """A session whose keeper has rendered and passed, with its other Takes still there. -> {name: digest}"""
    shutil.rmtree(AT, ignore_errors=True)
    shutil.copytree(HOME, AT, symlinks=True)
    shutil.rmtree(TRASH, ignore_errors=True)
    for f in AT.rglob("*.json"):
        f.write_text(f.read_text().replace(str(HOME), str(AT)))
    file = max((SHORTS / "film").glob("2*.json"))
    rec = json.loads(file.read_text())
    keeper = Path(rec["keeper"])
    first = next(d for d in sorted(TAKES.iterdir()) if not d.is_symlink() and d != keeper)
    for d in TAKES.iterdir():
        if not d.is_symlink() and d != keeper:
            t = json.loads((d / "take.json").read_text())
            (d / "take.json").write_text(json.dumps(t | {"keeper": False}, indent=1) + "\n")
    for i in range(many):
        shutil.copytree(first, TAKES / f"20260101-0000{i:02}")
    others = [str(d) for d in sorted(TAKES.iterdir()) if not d.is_symlink() and d != keeper]
    rec = {k: v for k, v in rec.items() if k not in ("trashed", "settled")} | {"state": "rendering", "others": others}
    file.write_text(json.dumps(rec, indent=1) + "\n")
    return file, keeper, {Path(d).name: digest(Path(d)) for d in others}


def film(*args, before=()):
    return subprocess.run([*before, FILM, f"home:{AT}", *map(str, args)], env={"PATH": "/usr/bin", "HOME": str(AT), "LANG": "C.UTF-8"}, capture_output=True, text=True, timeout=100)


def where(had):
    """-> (how many in Takes, how many in the trash), each whole; anything else is wrong."""
    here = there = 0
    for name, want in had.items():
        a, b = TAKES / name, TRASH / "files" / f"paper-lanterns-solo-{name}"
        if a.is_dir() and not b.exists():
            here += 1
            ok(f"{name} is whole in Takes", digest(a) == want)
        elif b.is_dir() and not a.exists():
            there += 1
            ok(f"{name} is whole in the trash", digest(b) == want)
            ok(f"{name} has its way back", (TRASH / "info" / f"{b.name}.trashinfo").is_file())
        else:
            ok(f"{name} is in one place", False, (a.exists(), b.exists()))
    return here, there


def failed():
    file, keeper, had = fresh()
    for f in (AT / "Projects/shorts/records/backing").iterdir():
        f.unlink()
    film("queue", keeper)
    film("renders")
    job = json.loads(next((SHORTS / "backing-queue").glob("render--*.json")).read_text())
    ok("the render failed", job["state"] == "failed", job)
    ok("a failed render moves nothing", where(had) == (len(had), 0))
    file, keeper, had = fresh()
    q = json.loads((keeper / "qc.json").read_text())
    (keeper / "qc.json").write_text(json.dumps(q | {"ok": False, "problems": ["The loop bumps"]}))
    film("settle")
    ok("a Short its check refuses moves nothing", where(had) == (len(had), 0))
    rec = json.loads(file.read_text())
    ok("the session says why, and is looked at again", rec["state"] == "rendering" and rec["stays"] == "the Short hasn't passed its check", rec)
    (keeper / "qc.json").write_text(json.dumps(q))
    film("settle")
    ok("and they go once it passes", where(had) == (0, len(had)) and "stays" not in json.loads(file.read_text()))
    file, keeper, had = fresh()
    (keeper / "qc.json").unlink()
    film("settle")
    ok("one that wasn't checked moves nothing", where(had) == (len(had), 0))


def killed(times=40):
    random.seed(7)
    began = time.monotonic()
    file, keeper, had = fresh(10)
    film("settle")
    long = time.monotonic() - began
    ok("a good one moves them all", where(had) == (0, len(had)))
    # how long it takes by itself
    file, keeper, had = fresh(10)
    began = time.monotonic()
    film("settle")
    long = time.monotonic() - began
    halfway = 0
    for i in range(times):
        file, keeper, had = fresh(10)
        p = subprocess.Popen([FILM, f"home:{AT}", "settle"], env={"PATH": "/usr/bin", "HOME": str(AT)}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        if i % 2:  # as soon as some have moved
            end = time.monotonic() + 2
            while time.monotonic() < end and len(os.listdir(TRASH / "files") if (TRASH / "files").is_dir() else []) < 1 + i % 9:
                pass
        else:
            time.sleep(random.uniform(0, long))
        os.killpg(p.pid, signal.SIGKILL)
        p.wait()
        here, there = where(had)
        halfway += here > 0 and there > 0
        film("unsettle")
        ok("undo brings back what had moved", where(had) == (len(had), 0))
    print(f"  killed {times} times, {halfway} of them halfway")
    ok("many were halfway", halfway >= 10, halfway)
    moved = set(json.loads(file.read_text()).get("trashed", []))
    film("settle")
    here, there = where(had)
    ok("afterward it finishes, but what was brought back stays", here == len(moved) and there == len(had) - here and moved, (here, there, len(moved)))


def inside():
    """In the namespace, on the small disk: fills it, and lets the program try."""
    file, keeper, had = fresh(3)
    for left in (0, 4096, 8192, 16384, 40960):
        fill = AT / "fill"
        with fill.open("wb") as f:
            free = shutil.disk_usage(AT).free - left
            try:
                f.write(b"\0" * max(0, free))
                f.flush()
            except OSError:
                pass
        r = film("settle")
        where(had)
        print("  bytes free", shutil.disk_usage(AT).free, "answer", r.stdout.strip()[:90])
    (AT / "fill").unlink()
    film("settle")
    ok("with room again it finishes", where(had) == (0, len(had)))
    film("unsettle")
    ok("and undo brings them back", where(had) == (len(had), 0))
    # a render with no room for it
    film("queue", keeper)
    with (AT / "fill").open("wb") as f:
        try:
            f.write(b"\0" * (shutil.disk_usage(AT).free - 300_000))
        except OSError:
            pass
    film("renders")
    print("  a render on a full disk:", *[json.loads(f.read_text()).get("state") for f in (SHORTS / "backing-queue").glob("render--*.json")])
    ok("a render on a full disk moves nothing", where(had) == (len(had), 0))


def midway():
    """The session killed in the middle of a Take: what the cameras got is a Take in Takes."""
    fresh()
    n = len(json.loads(film("list", "").stdout)["takes"])
    p = subprocess.Popen([FILM, f"home:{AT}", "session", "lanterns-solo"], env={"PATH": "/usr/bin", "HOME": str(AT)}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    time.sleep(2.0)
    p.kill()
    p.wait()
    time.sleep(1.0)
    takes = json.loads(film("list", "").stdout)["takes"]
    ok("a Take cut off by a kill is in Takes", len(takes) == n + 1 and takes[0]["angles"], (len(takes), n))
    left = subprocess.run(["pgrep", "-f", f"{HOME.parent}/clips/camera.sh|filming/live/stand_ins.py camera"], capture_output=True, text=True).stdout.split()
    ok("no camera goes on by itself", not left, left)


if __name__ == "__main__":
    if sys.argv[4:] == ["inside"]:
        inside()
    else:
        for what in (failed, killed, midway):
            print(what.__name__)
            what()
        print("full disk")
        shutil.rmtree(WORK, ignore_errors=True)
        WORK.mkdir(parents=True)
        me = [sys.executable, str(Path(__file__).resolve()), str(FILM), str(HOME), str(WORK), "inside"]
        r = subprocess.run(["unshare", "-rm", "sh", "-c", 'mount -t tmpfs -o size=160m none "$0" && exec "$@"', str(WORK), *me])
        ok("the full disk's checks passed", r.returncode == 0)
    print(f"{checks} checks, {wrong} wrong")
    sys.exit(1 if wrong else 0)
