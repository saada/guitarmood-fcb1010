"""Runs studio.py and the Blood `studio` on the same made-up songs, with stand-ins for every other program but ffmpeg: uv
(Demucs, render.py), pgrep, notify-send and systemd-run. Compares what they say, the files they leave, the queue and the
command lines they start. Also the scorer kept between passes.

    blood build --release listen.studio.main -o STUDIO; blood build --release listen.golden.main -o GOLDEN
    PYTHONPATH=<repo> python check_studio.py STUDIO GOLDEN NEW_FOLDER      (needs numpy; NEW_FOLDER must not exist)
"""

import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import studio

REPO = Path(studio.__file__).resolve().parent
STUDIO, GOLDEN, ROOT = (Path(a).resolve() for a in sys.argv[1:])
STEMS = studio.STEMS
checked = wrong = 0


def check(ok, what, *more):
    global checked, wrong
    checked += 1
    if not ok:
        wrong += 1
        print("MISMATCH", what, *[str(m)[:700] for m in more], sep="\n    ")


def tone(path, hz, seconds=2, *more):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=f={hz}:d={seconds}:r=44100", "-ac", "2", *more, str(path)], check=True)


UV = """#!/bin/bash
echo "uv $*" >> "$LOG"
case " $* " in
*" -m demucs "*)
    while [ "$1" != -o ]; do shift; done
    printf ' 25%%|##  | 11.7/46.8 [00:10<00:30]' >&2
    for i in $(seq "${TICKS:-1}"); do sleep 0.3; echo . >> "$LOG.ticks"; done
    [ -n "$BREAK" ] && { echo 'no memory left' >&2; exit 4; }
    d="$2/htdemucs_6s/$(basename "${3%.*}")"; mkdir -p "$d"
    for s in drums bass other vocals guitar piano; do [ "$s" = "$LOSE" ] || cp "$STEMS/$s.wav" "$d"; done
    exit 0;;
*"render.py now "*)
    printf '\\r  2 %% mixing    \\r 40 %% encoding  '; sleep 0.3
    [ -n "$BREAK" ] && { echo 'render: no camera file' >&2; exit 1; }
    printf '\\n%s/short.mp4\\n%s\\n' "${@: -1}" "$MADE"; exit 0;;
esac
exit 9
"""
PGREP = '#!/bin/bash\ntest -s "$RIG" && cat "$RIG"\n'
NOTIFY = '#!/bin/bash\nprintf "%s|" "$@" >> "$LOG.notes"; echo >> "$LOG.notes"\n'
SYSTEMD = '#!/bin/bash\nprintf "%s\\n" "$@" > "$LOG.unit"\nexit ${NO_SYSTEMD:-0}\n'


class Side:
    def __init__(self, name, cmd):
        self.name, self.cmd, self.root = name, cmd, ROOT / name
        self.queue = self.root / "shorts/backing-queue"
        self.rig = self.root / "rig"
        self.env = {**{k: v for k, v in os.environ.items() if k not in ("SHORTS_NO_WORKER", "RIG_BUSY_OK", "XDG_CACHE_HOME")},
                    "PATH": f"{ROOT}/bin:{os.environ['PATH']}", "HOME": str(self.root), "SHORTS_RECORDS": str(self.root / "records"),
                    "SHORTS_SECTION": str(self.root / "shorts/section.json"), "LOG": str(self.root / "log"), "RIG": str(self.rig),
                    "STEMS": str(ROOT / "stems"), "GUITARMOOD_REPO": str(ROOT / "repo")}

    def start(self, *args, cmd=None, **env):
        return subprocess.Popen([*(cmd or self.cmd), *args], env={**self.env, **env}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def run(self, *args, **env):
        p = self.start(*args, **env)
        out, err = p.communicate(timeout=60)
        return p.returncode, self.plain(out), self.plain(err)

    def plain(self, s):
        return s.replace(str(self.root), "ROOT")

    def job(self, i):
        f = self.queue / f"{i}.json"
        j = json.loads(self.plain(f.read_text())) if f.exists() else None
        return j and {k: ("time" if k in ("queued", "updated", "started", "finished") else v) for k, v in j.items()}

    def said(self, end):
        """What a stand-in wrote down since the last time."""
        f = self.root / f"log{end}"
        s = self.plain(f.read_text()) if f.exists() else ""
        f.write_text("")
        return s

    def files(self):
        return {str(f.relative_to(self.root)): hashlib.md5(f.read_bytes()).hexdigest() for f in sorted((self.root / "records").rglob("*")) if f.is_file()}


def until(what, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.05)
    return False


def main():
    (ROOT / "bin").mkdir(parents=True)  # a new folder: this script removes nothing but its own job file
    for name, text in (("uv", UV), ("pgrep", PGREP), ("notify-send", NOTIFY), ("systemd-run", SYSTEMD)):
        (ROOT / "bin" / name).write_text(text)
        (ROOT / "bin" / name).chmod(0o755)
    for i, s in enumerate(STEMS):
        tone(ROOT / "stems" / f"{s}.wav", 110 * (i + 1), 2, "-c:a", "pcm_f32le")
    tone(ROOT / "in/First.flac", 330, 2, "-metadata", "title=Made Up: Part 2", "-metadata", "artist=Nobody")
    tone(ROOT / "in/Plain Name.WAV", 440, 3)
    tone(ROOT / "in/other/First.flac", 550, 4, "-metadata", "title=Made Up: Part 2")
    (ROOT / "repo").mkdir()
    (ROOT / "in/words.txt").write_text("no")
    old, new = Side("old", [sys.executable, str(REPO / "studio.py")]), Side("new", [str(STUDIO)])
    both = (old, new)
    for s in both:
        (s.root / "shorts").mkdir(parents=True)

    def same(what, f):
        a, b = f(old), f(new)
        check(a == b, what, a, b)
        return a

    # the command line, and the worker's own unit
    same("songs: none", lambda s: s.run("songs"))
    for args in (["add", str(ROOT / "in/First.flac")], ["add", str(ROOT / "in/First.flac")], ["add", str(ROOT / "in/Plain Name.WAV")], ["add", str(ROOT / "in/other/First.flac")],
                 ["add", str(ROOT / "in/words.txt")], ["add", "/none.wav"], ["queue", "plain-name"], ["queue", "never"], ["songs"], []):
        same(" ".join(args), lambda s: s.run(*args))

        def unit(s):
            words = [re.sub(r"backing-\d+$", "backing-N", w) for w in s.said(".unit").splitlines() if not w.startswith("--working-directory=")]
            return words[: words.index("--")] if words else []
        same("unit: " + " ".join(args), unit)
    same("jobs", lambda s: [s.job(i) for i in ("made-up-part-2", "made-up-part-2-2", "plain-name")])
    check(new.run("what")[0] == old.run("what")[0] == 2, "an unknown word")
    new.run("queue", "plain-name")
    words = new.said(".unit").splitlines()
    check(words[words.index("--") + 1:] == [str(STUDIO), "worker"] and f"--working-directory={ROOT}/repo" in words, "what the unit runs", words)

    # the queue, worked through: three songs, their Backings byte for byte
    print("worker:", same("worker", lambda s: s.run("worker"))[1].strip())
    files = same("files", Side.files)
    check(sum("backing/" in f for f in files) == 6 and sum("stems/" in f for f in files) == 9, "every Backing and stem", files)
    same("jobs done", lambda s: [s.job(i) for i in ("made-up-part-2", "made-up-part-2-2", "plain-name")])
    same("notes", lambda s: s.said(".notes"))
    same("Demucs' command lines", lambda s: s.said(""))
    same("nothing left over", lambda s: sorted(f.name for f in s.queue.iterdir()))
    same("songs", lambda s: s.run("songs"))

    # failures
    for env in ({"BREAK": "1"}, {"LOSE": "piano"}):
        same("queue again", lambda s: s.run("queue", "plain-name"))
        same("a worker with a failure", lambda s: s.run("worker", **env))
        same(f"failed: {env}", lambda s: s.job("plain-name"))
        same("notes", lambda s: s.said(".notes"))

    # adopt
    (ROOT / "few").mkdir()
    for s in STEMS:
        if s not in ("bass", "vocals"):
            shutil.copy(ROOT / f"stems/{s}.wav", ROOT / "few")
    for args in (["adopt", "made-up-part-2", str(ROOT / "stems")], ["adopt", "made-up-part-2", str(ROOT / "few")]):
        same(" ".join(args), lambda s: s.run(*args))
    same("files", Side.files)

    # the rig: a job waits for it, starts when woken, and a test copy of it doesn't count
    new.said("")
    new.run("queue", "plain-name")
    new.rig.write_text("7 /x/rigd run /x/config.json\n")
    p = new.start("worker")
    check(until(lambda: (new.job("plain-name") or {}).get("note") == "waits for the rig to close"), "waits for the rig", new.job("plain-name"))
    check(not new.said(""), "Demucs waits too")
    new.rig.write_text("7 /x/rigd run /x/config.json --silent\n")
    t0 = time.monotonic()
    subprocess.run([str(GOLDEN), "wake"], env=new.env, check=True)
    p.communicate(timeout=30)
    took = time.monotonic() - t0
    print(f"woken, it was done {took:.1f} s later beside a silent copy")
    check(new.job("plain-name")["state"] == "done" and took < 4.5, "woken", new.job("plain-name"))
    new.rig.write_text("")

    # frozen while the rig is live, and taken off the queue
    new.run("queue", "plain-name")
    ticks = new.root / "log.ticks"
    ticks.write_text("")
    p = new.start("worker", TICKS="16")
    until(ticks.read_text)
    new.rig.write_text("7 qtractor rig.qtr\n")
    check(until(lambda: new.job("plain-name")["state"] == "paused"), "paused", new.job("plain-name"))
    a = ticks.read_text()
    time.sleep(1.2)
    check(a and ticks.read_text() == a, "frozen")
    other = new.run("worker")
    old_way = old.start("worker", SHORTS_SECTION=new.env["SHORTS_SECTION"]).communicate(timeout=20)[0]
    check(other[1].strip() == old_way.strip() == "another worker is running", "one worker at a time", other, old_way)
    check("Backing paused 25 % paused: the rig is live" in new.run("songs")[1], "songs: paused", new.run("songs")[1])
    new.rig.write_text("")
    (new.queue / "plain-name.json").unlink()
    out = p.communicate(timeout=20)[0]
    a = ticks.read_text()
    time.sleep(0.8)
    check(out.strip() == "queue empty (0 done)" and ticks.read_text() == a and new.job("plain-name") is None and not (new.queue / "plain-name.work").exists(), "taken off the queue", out)
    with (new.queue / ".worker.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        check(new.run("worker")[1].strip() == "another worker is running", "Python's lock")

    # no systemd: the worker starts by itself and outlives the command
    code, _, _ = new.run("queue", "plain-name", NO_SYSTEMD="1")
    check(code == 0 and until(lambda: new.job("plain-name")["state"] == "done"), "a worker of its own", new.job("plain-name"))
    check(until(lambda: new.run("worker")[1].startswith("queue empty")), "and it ends")

    # a render, started for real by the Blood worker; studio.py's own part of it is given the same answer
    for s in both:
        s.said(".notes")
    fake = ("import json, os, sys, studio; made = json.loads(os.environ['MADE']); t = sys.argv[1]; studio._render_job = lambda j, **k: "
            "{'short': t + '/short.mp4', 'report': t + '/short.json', 'warnings': made['warnings'], 'qc': made.get('qc')}; print(studio.worker())")
    for qc, warnings in ((None, []), ({"ok": True, "problems": []}, ["the DI is old"]), ({"ok": False, "problems": ["too quiet", "é out of focus"]}, ["a", "b"]),
                         ({"ok": False, "problems": []}, []), ({"note": "half"}, [])):
        made = json.dumps({"duration": 30.0, "warnings": warnings, "qc": qc}, indent=1)
        for s in both:
            job = {"id": "take-one", "kind": "render", "take": f"{s.root}/shorts/takes/one", "name": "Riff · take 1", "queued": 1.5, "state": "waiting", "progress": 0.0, "error": "", "note": ""}
            (s.queue / "take-one.json").write_text(json.dumps(job, indent=1))
        a = old.start(f"{old.root}/shorts/takes/one", cmd=[sys.executable, "-c", fake], MADE=made).communicate(timeout=30)
        b = new.start("worker", MADE=made).communicate(timeout=30)
        check(a == b, "render: worker", a, b)
        same("render: job", lambda s: s.job("take-one"))
        same("render: note", lambda s: s.said(".notes"))
    check(f"uv run --quiet {ROOT}/repo/render.py now ROOT/shorts/takes/one" in new.said(""), "render: its command line")
    j = json.loads((new.queue / "take-one.json").read_text())
    (new.queue / "take-one.json").write_text(json.dumps({**j, "state": "waiting"}))
    new.run("worker", BREAK="1", MADE="")
    check((new.job("take-one")["state"], new.job("take-one")["error"]) == ("failed", "render: no camera file"), "render: failed", new.job("take-one"))

    # the scorer kept between passes: it dies before its first answer, starts again, and answers the next from the same one
    score = {"score": 81.5, "expected": 2, "played": 2, "hit": 2, "missed": 0, "extra": 0, "timing": {"mean_ms": 1.0, "abs_ms": 1.0, "sd_ms": 0.5, "within_25ms": 1.0},
             "pitch_ok": 1.0, "parts": {"N": 1.0, "T": 0.9, "P": 1.0}, "clean": True, "bars": []}
    fake = ROOT / "scorer"
    fake.write_text(f"""#!{sys.executable}
import sys
open({str(ROOT / "starts")!r}, "a").write("start\\n")
if len(open({str(ROOT / "starts")!r}).readlines()) == 1:
    sys.stdin.readline()
    sys.exit(1)
for n, line in enumerate(iter(sys.stdin.readline, "")):
    print({json.dumps({"ok": True, "result": score})!r} if n < 2 else '{{"ok": false, "error": "coach: no guitar stem"}}', flush=True)
""")
    fake.chmod(0o755)
    p = subprocess.run([str(GOLDEN), "scorer", str(fake)], capture_output=True, text=True, timeout=30)
    check(p.stdout.split("\n") == ["81.5", "81.5", "coach: no guitar stem", "closed", ""] and (ROOT / "starts").read_text() == "start\n" * 2, "the scorer", p.stdout, p.stderr)
    print(f"{checked} checks, {wrong} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
