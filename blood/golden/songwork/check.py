"""Does the same things in Studio and Notes through the Python and through `songs`, each in a scratch HOME of its own, and
compares every file they leave.

    cd blood && blood build songwork --release -o SONGS_BINARY
    PYTHONPATH=<repo>:<repo>/guitarmood/src python check.py SONGS_BINARY NEW_FOLDER

(Python needs pyguitarpro: `uv run --with pyguitarpro --project ../guitarmood python ...`. Without it the import fails and 107 checks with it.)

Demucs, basic-pitch, Claude and `pgrep` are stand-ins, and no sound is played. Times, ids made from times and process ids are left out.
"""

import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SONG = "made-up-song"
checked = wrong = 0


def check(ok, what, *more):
    global checked, wrong
    checked += 1
    if not ok:
        wrong += 1
        print("MISMATCH", what, *[str(m)[:900] for m in more])


FAKES = {
    "pgrep": "#!/bin/sh\ntest -e \"$HOME/live\" && echo '7 rigd run config.json'\n",
    "notify-send": "#!/bin/sh\n",
    "systemd-run": "#!/bin/sh\nexit 1\n",  # so a worker is a plain process of its own
    "claude": "#!/bin/sh\necho '{\"type\":\"system\",\"subtype\":\"init\"}'\nsleep 1\necho '{\"name\": \"Solo\", \"first_note\": 12.5, \"end\": 20, \"bpm\": 120}' > result.json\n",
    "uv": """#!/bin/sh
[ -e "$HOME/break" ] && { echo 'no memory left' >&2; exit 4; }
i=0; while [ $i -lt 16 ]; do printf ' 25%%|##  | 11.7/46.8 [00:10<00:30]' >&2; sleep 0.5; i=$((i + 1)); done
while [ "$1" != -o ]; do shift; done
d="$2/htdemucs_6s/$(basename "$3" .flac)"; mkdir -p "$d"
for s in drums bass other vocals guitar piano; do cp "$HOME/stem.wav" "$d/$s.wav"; done
""",
}


def home(root):
    root.mkdir()
    (root / "bin").mkdir()
    (root / "tmp").mkdir()
    for name, text in FAKES.items():
        (root / "bin" / name).write_text(text)
        (root / "bin" / name).chmod(0o755)
    run = lambda *a: subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", *a], check=True)
    run("sine=frequency=196:duration=30", "-metadata", "title=Made-up Song", "-metadata", "artist=Nobody", str(root / "in.flac"))
    run("sine=frequency=220:duration=30:sample_rate=44100", "-ac", "2", str(root / "stem.wav"))
    return {**os.environ, "HOME": str(root), "PATH": f"{root}/bin:{os.environ['PATH']}", "SHORTS_RECORDS": str(root / "records"), "TMPDIR": str(root / "tmp"),
            "SHORTS_SECTION": str(root / "shorts/section.json"), "XDG_CACHE_HOME": str(root / "cache"), "GUITARMOOD_HISTORY": str(root / "history"),
            "GUITARMOOD_SUGGEST_DIR": str(root / "suggest"), "PYTHONDONTWRITEBYTECODE": "1", "SHORTS_NO_WORKER": "1"}


STEPS = ["add", "save", "edit", "sound", "pitch", "practice", "import", "correct", "undo", "loop", "move", "ask", "remove", "delete"]


def python(step, root):
    """One step, the way the app's Python does it."""
    import history
    import notes
    import practice
    import studio
    import tabs
    one = lambda: next(iter(sorted((root / "shorts/sections").glob("*.json"))))
    if step == "add":
        studio.add_song(root / "in.flac")
    elif step == "save":
        studio.save_section(SONG, "The riff", 4.0, 12.0, cue=2.0, remove="guitar", bpm=120.0)
        studio.save_section(SONG, "The end", 20.0, 26.0, remove="guitar+vocals")
    elif step == "edit":
        studio.save_section(SONG, "The riff, louder", 4.25, 12.5, cue=2.5, remove="guitar", section_id=one().stem, bpm=121.0)
    elif step == "sound":
        studio.set_section_sound(one().stem, sound={"bank": 1, "switch": 2})
    elif step == "pitch":
        studio.set_section_sound(one().stem, pitch_st=-2)
    elif step == "practice":
        practice.select(one().stem)
    elif step == "import":
        tabs.import_file(SONG, root / "tab.gp5", 0)
        history.record("tab", f"Tab · {SONG}: imported", [tabs.tab_path(SONG), tabs.settings_path(SONG)])
    elif step == "correct":
        def change(title, fn):
            c = notes.load_corrections(SONG)
            fn(c)
            history.record("tab", f"Tab · The riff: {title}", [notes.corrections_path(SONG)])
            notes.save_corrections(SONG, c)
        change("one", lambda c: notes.edit(c, "f3", string=2, fret=5, midi=64))
        change("two", lambda c: notes.add(c, 5.1234, 3, 7, midi=62))
        change("three", lambda c: notes.edit(c, "f4", delete=True))
        change("four", lambda c: notes.edit(c, "a5.123:3", tech="h"))
        change("five", lambda c: notes.set_verified(c, 4.251, True))
    elif step == "undo":
        history.undo_files(next(e["id"] for e in history.entries() if e["kind"] == "tab"))
    elif step == "loop":
        s = practice.load_section()
        (root / "shorts/practice-state.json").write_text(json.dumps({"loops": {practice.section_key(s): [1, 2]}}, indent=1))
    elif step == "move":
        tabs.nudge(SONG, 0.030)
        tabs.save_settings(SONG, mode="mine")
        tabs.save_settings(SONG, tuning="Drop D")
    elif step == "ask":
        from guitarmood import suggest
        suggest.start(SONG, "the solo")
        time.sleep(1.6)
    elif step == "remove":
        history.record("tab", f"Tab · {SONG}: back to the AUTO guess", [tabs.tab_path(SONG)])
        tabs.remove(SONG)
    elif step == "delete":
        studio.delete_section(one().stem)


class Songs:
    """The program the window keeps beside it."""

    def __init__(self, binary, env):
        self.p = subprocess.Popen([binary, "serve", str(REPO)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)

    def __call__(self, do, **more):
        self.p.stdin.write(json.dumps({"do": do, **more}) + "\n")
        self.p.stdin.flush()
        r = json.loads(self.p.stdout.readline())
        check(r["do"] == do and not r["error"], do, r)
        return r

    def close(self):
        self.p.stdin.close()
        return self.p.wait(5)


def blood(step, root, songs):
    one = lambda: next(iter(sorted((root / "shorts/sections").glob("*.json")))).stem
    if step == "add":
        songs("add", path=str(root / "in.flac"))
    elif step == "save":
        songs("save", song=SONG, edit={"name": "The riff", "first_note": 4.0, "end": 12.0, "cue": 2.0, "remove": "guitar", "bpm": 120.0})
        songs("save", song=SONG, edit={"name": "The end", "first_note": 20.0, "end": 26.0, "remove": "guitar+vocals"})
    elif step == "edit":
        songs("save", song=SONG, edit={"id": one(), "name": "The riff, louder", "first_note": 4.25, "end": 12.5, "cue": 2.5, "remove": "guitar", "bpm": 121.0})
    elif step == "sound":
        songs("sound", section=one(), sound={"bank": 1, "switch": 2})
    elif step == "pitch":
        songs("pitch", section=one(), semitones=-2)
    elif step == "practice":
        songs("practice", section=one())
    elif step == "import":
        tracks = songs("tab-tracks", song=SONG, path=str(root / "tab.gp5"))
        check(any(t["notes"] for t in tracks["tracks"]), "tracks", tracks)
        songs("tab-import", song=SONG, path=str(root / "tab.gp5"), track=0)
        songs("notes-history", song=SONG, title=f"Tab · {SONG}: imported", settings=True)
    elif step == "correct":
        for n, e in (("one", {"id": "f3", "string": 2, "fret": 5, "midi": 64}), ("two", {"t": 5.1234, "string": 3, "fret": 7, "midi": 62}), ("three", {"id": "f4", "del": True}),
                     ("four", {"id": "a5.123:3", "tech": "h"}), ("five", {"bar": 4.251, "yes": True})):
            songs("notes-correct", song=SONG, title=f"Tab · The riff: {n}", edit=e)
        r = songs("notes", part="all")
        check(r["view"]["has_tab"] and r["view"]["notes"], "Notes has the tab", r["view"])
    elif step == "undo":
        songs("notes-undo", song=SONG)
    elif step == "loop":
        songs("notes-loop", word="1-2")
    elif step == "move":
        songs("notes-move", song=SONG, by=30)
        songs("notes-set", song=SONG, name="mode", word="mine")
        songs("notes-set", song=SONG, name="tuning", word="Drop D")
    elif step == "ask":
        songs("ask", song=SONG, part="the solo")
        time.sleep(1.6)
        r = songs("read-ask", song=SONG)
        check(r["ask"] and r["ask"]["state"] == "done", "Ask Claude is done", r)
    elif step == "remove":
        songs("notes-history", song=SONG, title=f"Tab · {SONG}: back to the AUTO guess")
        songs("notes-remove", song=SONG)
    elif step == "delete":
        songs("delete", section=one())


TIMES = {"updated", "queued", "started", "finished", "created", "pid", "t", "saved", "id", "imported", "made"}


def plain(v, root, top=True):
    """A JSON value without its folder and, at the top, its times and ids."""
    if isinstance(v, dict):
        return {k.replace(str(root), "HOME"): plain(x, root, False) for k, x in v.items() if not (top and k in TIMES)}
    if isinstance(v, list):
        return [plain(x, root, False) for x in v]
    return re.sub(r"\d{8}-\d{6}[-\w]*", "WHEN", v.replace(str(root), "HOME")) if isinstance(v, str) else v


def left(root):
    """Every file under the folder: its name without times, and what it holds."""
    out = {}
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        name = str(f.relative_to(root))
        if name.split("/")[0] in ("bin", "tmp", "cache") or name.endswith((".lock", ".pyc", ".wake")):
            continue
        name = re.sub(r"\d{8}-\d{6}(-\d{9})?(-[0-9a-f]{4}(?=/))?", "WHEN", name)
        data = f.read_bytes()
        if f.suffix == ".json" or f.suffix == ".bak":
            data = json.dumps(plain(json.loads(data), root), sort_keys=True)
        n = name
        while n in out:
            n += "'"
        out[n] = data
    return out


def same(a, b, step):
    x, y = left(a), left(b)
    check(set(x) == set(y), f"{step}: the files", sorted(set(x) - set(y)), sorted(set(y) - set(x)))
    for k in set(x) & set(y):
        check(x[k] == y[k], f"{step}: {k}", x[k], y[k])
    return len(x)


def queue(root, env, again):
    """A Backing that waits while the rig is live, pauses when it comes back, is made; one that fails; one that's cancelled.
    `again` queues it and starts a worker. -> what the queue's file said each time."""
    path = root / f"shorts/backing-queue/{SONG}.json"
    live = root / "live"

    def now():
        try:
            return json.loads(path.read_text())
        except FileNotFoundError:
            return {"state": "gone"}

    def until(want):
        end = time.time() + 25
        while time.time() < end:
            j = now()
            if want(j):
                return [j["state"], j.get("note", ""), j.get("error", "")]
            time.sleep(0.05)
        return ["never", now()]
    seen = []
    live.touch()
    again()
    seen.append(until(lambda j: "waits" in j.get("note", "")))
    live.unlink()
    seen.append(until(lambda j: j["state"] == "running" and j["progress"] > 0))
    live.touch()
    seen.append(until(lambda j: j["state"] == "paused"))
    live.unlink()
    seen.append(until(lambda j: j["state"] == "done"))
    for f in (root / "records/backing").glob("*.flac"):
        f.unlink()
    time.sleep(1)
    (root / "break").touch()
    again()
    seen.append(until(lambda j: j["state"] == "failed"))
    (root / "break").unlink()
    time.sleep(1)
    again()
    seen.append(until(lambda j: j["state"] == "running" and j["progress"] > 0))
    path.unlink()  # what Cancel does
    time.sleep(4)
    seen.append([now()["state"], str(list((root / "shorts/backing-queue").glob("*.work"))), ""])
    return seen


def main():
    binary, top = sys.argv[1], Path(sys.argv[2]).resolve()
    top.mkdir()
    a, b = top / "old", top / "new"
    envs = home(a), home(b)
    for r in (a, b):
        (r / "tab.gp5").write_bytes((HERE.parent / "tabs/files/v510-0.gp5").read_bytes())
    songs = Songs(binary, envs[1])
    for step in STEPS:
        if step == "import":
            # the song's notes, as basic-pitch would have heard them
            n = {"version": 1, "song": SONG, "notes": [[round(0.5 + 0.25 * i, 4), 0.2, 40 + i * 7 % 24, 0.6] for i in range(100)]}
            for r in (a, b):
                (r / f"records/stems/{SONG}").mkdir(parents=True, exist_ok=True)
                (r / f"records/stems/{SONG}/notes.json").write_text(json.dumps(n))
        p = subprocess.run([sys.executable, __file__, "--python", step, str(a)], env=envs[0], capture_output=True, text=True)
        check(p.returncode == 0, f"{step}: the Python", p.stderr[-900:])
        blood(step, b, songs)
        print(step, same(a, b, step), "files")
    for r in (a, b):
        for f in (r / "records/stems" / SONG).glob("*"):
            f.unlink()
    busy = [{k: v for k, v in e.items() if k != "SHORTS_NO_WORKER"} for e in envs]
    asks = Songs(binary, busy[1])
    started = []

    def old():
        subprocess.run([sys.executable, "-c", f"import studio; studio.queue_backing('{SONG}', spawn=lambda: None)"], env=busy[0], check=True)
        started.append(subprocess.Popen([sys.executable, str(REPO / "studio.py"), "worker"], env=busy[0], stdout=subprocess.DEVNULL))
    with ThreadPoolExecutor(2) as both:
        x, y = both.submit(queue, a, busy[0], old), both.submit(queue, b, busy[1], lambda: asks("queue", song=SONG))
        x, y = x.result(), y.result()
    for p in started:
        p.wait(20)
    check("never" not in str(x), "the Python's own Backing", x)
    check(x == y, "a Backing through its worker", *zip(x, y))
    print("\n".join(str(s) for s in y))
    print("backing", same(a, b, "backing"), "files")
    asks.close()
    check(songs.close() == 0, "the program ends when its input does")
    print(f"{checked} checks, {wrong} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    if sys.argv[1] == "--python":
        python(sys.argv[2], Path(sys.argv[3]))
    else:
        sys.exit(main())
