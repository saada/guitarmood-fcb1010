"""One rehearsal of the switch, and of the way back. The old Python writes a week of made-up state, the window opens on it, shows it and adds to it,
and then the Python opens it again. After each step every file is compared with how it was: nothing may be lost, and each file that differs is listed.

    python golden/app/rehearse.py APP GUARD SCRATCH OLD      (as window.py; blood/rehearse-switch runs it. Under three minutes)

OLD is a checkout of the tag old-python: the way back goes through it, as docs/blood-trial.md says.

It works in a home of its own in /dev/shm with copies of both checkouts' committed files and made-up songs, guitars and presets. The rig, the pedal and
systemd are window.py's stand-ins, the display is private, the sound goes nowhere, and the Python has no network.
"""

import json
import shlex
import subprocess
import sys
import time
from pathlib import Path

OLD_SOURCE = Path(sys.argv.pop(4)).resolve()
import window
from window import BLOOD, SCRATCH, Desk, Mood, ok
import gig_world
import life  # window.py found it
from alsa_midi import ProgramChangeEvent

APP = str(window.APP)
PLACES = (".config/guitarmood", ".local/state/guitarmood", "Music/fcb-rig/shorts", "Projects/shorts/records")
# worked out from the other files, and made again when it's gone
MADE = ("/grids/", "/clicks/", "covers/songs/", "/peaks/", "/stems/", "/backing/", "highway.json", "/.lock", "/backing-queue/")
REPO = OLD = None


def files(home):
    out = {}
    for place in PLACES:
        for f in sorted((home / place).rglob("*")):
            name = str(f.relative_to(home))
            if any(x in f"/{name}" for x in MADE):
                continue
            if f.is_symlink():
                out[name] = f"-> {f.readlink()}".encode()
            elif f.is_file():
                out[name] = f.read_bytes()
    return out


def lost(old, new, at=""):
    """Where `new` hasn't everything that `old` had: a value that changed, a key or an entry that's gone."""
    if isinstance(old, dict) and isinstance(new, dict):
        return [x for k, v in old.items() for x in (lost(v, new[k], f"{at}.{k}") if k in new else [f"{at}.{k} is gone"])]
    if isinstance(old, list) and isinstance(new, list):
        left = iter(new)
        if all(any(x == y for y in left) for x in old):
            return []
        return lost(dict(enumerate(old)), dict(enumerate(new)), at) or [f"{at} has another order"]
    return [] if old == new and type(old) is type(new) else [f"{at}: {str(old)[:60]} -> {str(new)[:60]}"]


def compare(step, before, after, meant):
    """`meant`: file name's end -> which places in it this step was asked to change ("" is the whole file)."""
    print(f"\n{step}")
    for name in sorted(before.keys() | after.keys()):
        old, new = before.get(name), after.get(name)
        if old == new:
            continue
        if old is None:
            print(f"  new      {name}")
            continue
        allowed = next((v for k, v in meant.items() if name.endswith(k)), ())
        if new is None:
            ok(f"{step}: {name} is still there", "" in allowed)
            continue
        if name.endswith(".jsonl"):
            what = [] if new.startswith(old) else ["a line changed"]
        else:
            try:
                what = lost(json.loads(old), json.loads(new))
            except ValueError:
                what = [f"{old[:60]} -> {new[:60]}"]
        bad = [x for x in what if not any(x.startswith(a) for a in allowed)]
        print(f"  {'CHANGED ' if bad else 'differs '} {name}: {'; '.join(what) or 'only more in it, or written another way'}")
        ok(f"{step}: nothing is lost in {name}", not bad, bad)


def python(c, *args, env=None):
    r = subprocess.run(["unshare", "--map-current-user", "--net", sys.executable, *map(str, args)], env=c.env | {"SHORTS_NO_WORKER": "1"} | (env or {}), cwd=c.dir, capture_output=True, text=True, timeout=120)
    if r.returncode:
        sys.exit(f"{args[:2]}: {r.stderr[-3000:]}")
    return r.stdout


def half(c, what):
    out = python(c, BLOOD / "golden/app/rehearse_python.py", what, OLD)
    return json.loads(out.splitlines()[-1]) if what == "read" else None


def python_app(c, panel):
    """The real Python GuitarMood, offscreen and without a rig, opened on a page and closed."""
    shot = SCRATCH / f"python-{panel or 'board'}-{int(time.time())}.png"
    python(c, "-c", "import sys; from guitarmood.app import main; sys.exit(main())", env={
        "PYTHONPATH": f"{OLD}/guitarmood/src:{OLD}", "QT_QPA_PLATFORM": "offscreen", "GUITARMOOD_NO_RIG": "1", "GUITARMOOD_MIDI_SOURCE": f"cat {OLD}/guitarmood/tests/fixtures/fcb-live.log",
        "GUITARMOOD_PANEL": panel, "GUITARMOOD_SNAPSHOT": f"{shot},1200x700", "GUITARMOOD_SILENCE": "0", "XDG_RUNTIME_DIR": str(window.RUN)})
    ok(f"the Python GuitarMood opens on {panel or 'the board'}", shot.exists())


def blood(c, *args, part=""):
    r = subprocess.run([APP + part, *map(str, args)], env=c.env | {"SHORTS_NO_WORKER": "1"}, cwd=c.dir, capture_output=True, text=True, timeout=60)
    out = json.loads(r.stdout.splitlines()[-1]) if r.stdout.lstrip()[:1] == "{" else {}
    ok(f"guitarmood {' '.join(map(str, args[:1]))} {str(args[-1])[:40]}", r.returncode == 0 and not (isinstance(out, dict) and out.get("error")), r.stderr[-300:] + r.stdout[:300])
    return out


def songwork(c, do, **more):
    return blood(c, "songs", "one", REPO, json.dumps({"do": do, **more}))


def music(home):
    """A made-up song of plucked notes, two a second, and the same as its guitar."""
    import numpy as np
    t = np.arange(24000) / 48000
    out = np.concatenate([0.4 * np.exp(-5 * t) * sum(np.sin(2 * np.pi * 440 * 2 ** ((m - 69) / 12) * h * t) / h for h in (1, 2, 3)) for m in (45, 48, 52, 50, 45, 55, 52, 48, 47, 50) * 6])
    raw = (out * 30000).clip(-32767, 32767).astype("<i2").tobytes()
    stem = home / "Projects/shorts/records/stems/made-up/guitar.flac"
    stem.parent.mkdir(parents=True)
    for f in (home / "made up.flac", stem):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "48000", "-ac", "1", "-i", "-", "-metadata", "title=Made up", "-metadata", "artist=Nobody", str(f)], input=raw, check=True)


def practiced(c, sees):
    """Practice's own program plays a Section with a made-up guitar, scores a pass, and the plan goes on."""
    c_dir = c.dir
    (c_dir / "audio.json").write_text(json.dumps({"guitar": ["ffmpeg", "-loglevel", "error", "-re", "-stream_loop", "-1", "-i", str(c_dir / "made up.flac"), "-ar", "48000", "-ac", "1", "-f", "f32le", "-"],
                                                  "args": ["--ao=null"], "env": []}))
    log = c_dir / "Music/fcb-rig/shorts/practice-log.jsonl"
    had = log.read_bytes()
    p = subprocess.Popen([APP, "practice", str(REPO), "serve", "512", str(c_dir / "p.sock"), str(c_dir / "audio.json")], env=c.env, cwd=c_dir, stdin=subprocess.PIPE, stdout=open(SCRATCH / "practice.txt", "w"), stderr=subprocess.STDOUT, text=True)

    def tell(line):
        p.stdin.write(line + "\n")
        p.stdin.flush()

    try:
        tell("plan next")
        time.sleep(1.5)
        tell("stop")
        time.sleep(0.5)
        tell(f"practice {sees['current']}")
        ok("Blood scores and logs a pass", c.wait("a pass in the log", lambda: len(log.read_bytes()) > len(had), 60))
        time.sleep(0.5)
        tell("stop")
    finally:
        p.stdin.close()
        try:
            p.wait(8)
        except subprocess.TimeoutExpired:
            p.kill()


def shown(desk, c):
    """Every page of the window on that home, and a round of Note Hunt."""
    find = lambda: next(iter(list(c.dir.glob("fcb-games-*.sock")) + list(window.RUN.glob("fcb-games-*.sock"))))
    ears = gig_world.Ears(c.dir / "judge.sock", [(0.5 * k, 45) for k in range(200)], find, sweep=True)
    pages = {"learn": "at learn |", "progress": "/progress |", "plan": "at plan |", "studio": "/studio |", "takes": "/takes |", "pipeline": "/pipeline |", "gig": "at gig |", "games": "/games |",
             "guitars": "at guitars |", "drops": "/drops |", "history": "at history |", "setup": "/setup |"}
    seen = set()
    before = files(c.dir)
    try:
        for name, where in pages.items():
            m = Mood(desk, f"rehearse-{name}", f"open={name}", f"history={c.dir}/.local/state/guitarmood/history", case=c, made_up=False, repo=REPO)
            ok(f"Blood opens {name}", m.until("rig live", 15) and m.until(where, 4), m.at())
            time.sleep(1.5)
            ok(f"and {name} has something to show", "| empty  |" in m.at(), m.at())
            desk.picture(f"rehearse-{name}")
            seen.add((SCRATCH / f"rehearse-{name}.png").read_bytes())
            if name == "history":
                compare("Blood looks at every page", before, files(c.dir), {})
                was = files(c.dir)
                desk.key("ctrl", "z")
                time.sleep(0.8)
                compare("Ctrl+Z in Blood takes the guitar's last change back", was, files(c.dir), {"guitars/made-up-guitar.json": (".match.gain_db", ".saved_at")})
            if name == "games":
                state = json.loads((c.dir / "state.json").read_text())
                (c.dir / "state.json").write_text(json.dumps(state | {"ears": str(c.dir / "judge.sock")}))
                was, scores = files(c.dir), c.dir / ".config/guitarmood/minigames.json"
                rounds = lambda: len(json.loads(scores.read_text())["rounds"])
                n = rounds()
                for sw, wait in ((1, 8), (4, 0)):  # the pedal starts Note Hunt and stops it
                    c.client.event_output(ProgramChangeEvent(channel=15, value=90 + sw - 1), port=c.port)
                    c.client.drain_output()
                    time.sleep(wait)
                ok("Blood keeps a round of Note Hunt", c.wait("a round", lambda: rounds() == n + 1, 4))
                compare("a round of Note Hunt in Blood", was, files(c.dir), {})
            m.p.terminate()
            ok(f"{name} closes", m.ends(15) != "killed")
        ok("each page is its own", len(seen) == len(pages))
    finally:
        ears.close()


LAUNCHER = [".local/share/applications/guitarmood.desktop", ".local/share/icons/hicolor/scalable/apps/guitarmood.svg", ".config/hypr/hyprland.lua"]


def launcher(c):
    return {f: (c.dir / f).read_bytes() if (c.dir / f).exists() else None for f in LAUNCHER}


def switched(desk, c, python_entry):
    """`install`, and the window opened by the launcher's own entry on the made-up home."""
    blood(c, "install")
    now = launcher(c)
    line = shlex.split(next(x[5:] for x in now[LAUNCHER[0]].decode().splitlines() if x.startswith("Exec=")))
    ok("install: the launcher starts Blood", APP in line[-1] and now != python_entry, line)
    m = Mood.__new__(Mood)
    m.desk, m.log, m.began = desk, SCRATCH / "rehearse-installed.log", time.monotonic()
    env = window.clean(WAYLAND_DISPLAY=str(window.DISPLAY)) | c.env | {"XDG_RUNTIME_DIR": str(window.RUN), "GUITARMOOD_SYS": f"{c.dir}/sys"}
    # the words after the entry's are our own ports: the real names are the owner's pedal and rig
    m.p = subprocess.Popen([*shlex.split(line[-1]), f"own={c.own}", f"pedal={c.pedal}", f"client={c.rig}", "log=1"], env=env, cwd=c.dir, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=open(m.log, "w"), start_new_session=True)
    ok("the launcher's entry opens the board, with the rig", m.until("at play | bank ", 8) and m.until("rig live", 25), m.at())
    desk.picture("rehearse-installed")
    trap = (c.dir / "trap").read_text() if (c.dir / "trap").exists() else ""
    ok("and no Python runs for it", "python" not in trap and "uv" not in trap, trap)
    desk.tell("[app_id=guitarmood] kill")
    ok("and it closes", m.ends(15) == 0)


def main():
    global REPO, OLD
    was = window.session()
    with Desk() as desk:
        c = life.Case("rehearse")
        window.plug(c)
        try:
            REPO, OLD = c.dir / "repo", c.dir / "old-python"
            for source, to, leave in ((BLOOD.parent, REPO, []), (OLD_SOURCE, OLD, [":!blood"])):
                to.mkdir()
                tar = subprocess.run(["git", "-C", str(source), "archive", "HEAD", "--", ".", ":!experiments", ":!docs", *leave], capture_output=True, check=True).stdout
                subprocess.run(["tar", "-x", "-C", str(to)], input=tar, check=True)
            window.laptop(c)
            c.env |= {"RIG_REPO": str(REPO), "RIG_QUANTUM": "128", "SHORTS_CAPTURE": f"{sys.executable} {window.HERE}/recorder.py {c.dir}/recorded"}
            gig_world.quiet_mpv(c.dir / "bin")
            music(c.dir)
            (c.dir / ".config/hypr").mkdir(parents=True)
            (c.dir / LAUNCHER[2]).write_text("-- made up\no.bind(1)\n")
            half(c, "install")
            python_entry = launcher(c)
            ok("the Python's own launcher is there to start with", all(python_entry.values()))
            half(c, "write")
            python_app(c, "progress")
            zero, sees = files(c.dir), half(c, "read")
            print(f"a week of made-up state: {len(zero)} files, {sees['passes']} passes on {sees['days']} days, {len(sees['history'])} history entries, {len(sees['takes'])} Takes")

            # Blood reads the same as Python
            told = blood(c, "practice", REPO, "progress")["summary"]
            ok("Blood counts the same passes, minutes and days", [told["totals"][k] for k in ("passes", "minutes", "days")] == [sees[k] for k in ("passes", "minutes", "days")], told["totals"])
            ok("and the same bests", {s["id"]: [s["best_clean"], s["best_score"]] for s in told["sections"]} == sees["bests"], sees["bests"])
            hers = blood(c, "rigwork", c.dir, REPO, "guitars")
            ok("it has the guitar and its level", "made-up-guitar" in json.dumps(hers) and "-1.5" in json.dumps(hers), str(hers)[:300])
            switched(desk, c, python_entry)
            compare("install, and Blood opened from the launcher", zero, files(c.dir), {})
            shown(desk, c)

            # Blood adds: a Section, another guitar, a kept Take, a pass and a step of the plan
            one = files(c.dir)
            sid = Path(json.loads((c.dir / f"Music/fcb-rig/shorts/sections/{sees['current']}.json").read_text())["record"]).stem
            songwork(c, "save", song=sid, edit={"id": "", "name": "From Blood", "cue": 4.0, "first_note": 5.0, "end": 9.0, "remove": "guitar", "bpm": 120})
            blood(c, "rigwork", c.dir, REPO, "guitar", next(g for g in sees["guitars"] if g != sees["guitar"]))
            practiced(c, sees)
            kept = next(n for n, k in sees["takes"] if not k)
            blood(c, f"home:{c.dir}", "keep", c.dir / f"Music/fcb-rig/shorts/takes/{sees['current']}/{kept}", part="-film")
            two = files(c.dir)
            compare("Blood adds", one, two, {f"{kept}/take.json": (".keeper",), "/keeper": ("",), "guitars/active": ("",), "practice-state.json": (".speeds", ".latency", ".trainer"), "practice-plan.json": (".step", ".acc", ".since", ".saved_at", ".log", ".up", ".wraps", ".take", ".drilled", ".state", ".ended"), "shorts/section.json": ("",)})

            # the way back
            half(c, "install")
            ok("the old install: the launcher's files are the Python's again, byte for byte", launcher(c) == python_entry, launcher(c))
            for panel in ("", "progress", "history"):
                python_app(c, panel)
            compare("the Python opens it again", two, files(c.dir), {})
            again = half(c, "read")
            ok("Python has every pass, and Blood's too", again["passes"] == sees["passes"] + 1, (sees["passes"], again["passes"]))
            ok("every Section, and Blood's too", not lost(sees["sections"], again["sections"]) and any(v[0] == "From Blood" for v in again["sections"].values()), again["sections"])
            for k in ("guitars", "games", "gigs", "flags", "a4", "drops"):
                ok(f"Python reads the same {k}", not lost(sees[k], again[k]), lost(sees[k], again[k]))
            ok("both Takes, and the keeper that Blood chose", [n for n, _ in again["takes"]] == [n for n, _ in sees["takes"]] and dict(again["takes"])[kept], again["takes"])
            ok("the guitar's level is the one before the change that Blood took back", [sees["level"], again["level"]] == [-1.5, -2.5], (sees["level"], again["level"]))
            ok("the history has every entry, and Blood's", all(x in again["history"] for x in sees["history"]) and len(again["history"]) > len(sees["history"]), again["history"][:3])
            ok("the plan is where Blood left it", again["plan"] and again["plan"][1] >= sees["plan"][1], (sees["plan"], again["plan"]))
            three = files(c.dir)
            half(c, "more")
            compare("the Python adds", three, files(c.dir), {"practice-plan.json": (".saved_at",), "practice-state.json": (".speeds", ".trainer", ".click"), "minigames.json": (".best.hunt",)})
            ok("Blood reads that too", blood(c, "practice", REPO, "progress")["summary"]["totals"]["passes"] == again["passes"] + 4)
            for w in c.wrong:
                ok(w, False)
            c.wait("nothing is left", lambda: not window.left(c), 5)
        finally:
            c.close()
    ok("the user session's environment is as it was", window.session() == was)
    print(f"\n{window.checks} checks, {len(window.wrong)} wrong")
    return 1 if window.wrong else 0


if __name__ == "__main__":
    sys.exit(main())
