"""`guitarmood youtube publish` and `finish` beside youtube.py's, on made-up Takes: the same calls in the same order to a made-up YouTube on
127.0.0.1, the same youtube.json, the same words. And whatever isn't the installed app asks nobody: `curl` is a trap there.

    python blood/golden/app/youtube_publish.py APP SCRATCH
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO), str(REPO / "blood/golden/filming")]
import youtube  # noqa: E402
import youtube_fake as fake  # noqa: E402

APP, SCRATCH = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
TOKEN = "made-up-token-0123"
checks = wrong = 0


def ok(what, good, more=""):
    global checks, wrong
    checks += 1
    wrong += not good
    if not good:
        print("WRONG", what, str(more)[:1800], flush=True)


BIN = SCRATCH / "bin"
BIN.mkdir(parents=True)
(BIN / "notify-send").write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" >> "{SCRATCH}/notes"\n')
(BIN / "notify-send").chmod(0o755)
TRAP = SCRATCH / "trap"
TRAP.mkdir()
for name in ("curl", "xdg-open", "wget"):
    (TRAP / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{SCRATCH}/reached"; cat >> "{SCRATCH}/reached"\nexit 7\n')
    (TRAP / name).chmod(0o755)

ff = lambda out, *a: subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", *a, str(out)], check=True)  # noqa: E731
RECORD, BARE = SCRATCH / "record.flac", SCRATCH / "bare.flac"
ff(RECORD, "anullsrc=r=8000:cl=mono:d=1", "-metadata", "title=Night Söng", "-metadata", "artist=Nobody - Topic")
ff(BARE, "anullsrc=r=8000:cl=mono:d=1")
ff(SCRATCH / "short.mp4", "color=c=red:s=64x64:r=5:d=2")
ff(SCRATCH / "long.mp4", "color=c=red:s=16x16:r=1:d=61")
SHORT, LONG = (SCRATCH / "short.mp4").read_bytes(), (SCRATCH / "long.mp4").read_bytes()
BIG = SHORT + bytes(2 * youtube.CHUNK)  # three pieces

(SCRATCH / "token").write_text(TOKEN)
server = subprocess.Popen([sys.executable, str(REPO / "blood/golden/filming/youtube_fake.py"), str(SCRATCH / "port"), str(SCRATCH / "token"), "https://youtube.googleapis.com"])
while not (SCRATCH / "port").exists():
    time.sleep(0.05)
BASE = f"http://127.0.0.1:{(SCRATCH / 'port').read_text()}"
ask = lambda path, body=None: json.loads(urllib.request.urlopen(BASE + path, json.dumps(body).encode() if body is not None else None).read())  # noqa: E731
ACCOUNT = SCRATCH / "account"
ACCOUNT.mkdir()
(ACCOUNT / "token.json").write_text(json.dumps({"token": TOKEN, "refresh_token": "made-up-refresh", "token_uri": "https://oauth2.googleapis.com/token", "client_id": "x", "client_secret": "y", "expiry": "2099-01-01T00:00:00Z"}))


def env(**more):
    return {"HOME": str(SCRATCH), "PATH": f"{BIN}:/usr/bin", "LANG": "C.UTF-8", "GUITARMOOD_YOUTUBE": str(ACCOUNT), "GUITARMOOD_YOUTUBE_STAND_IN": BASE, **more}


def run(*args, **more):
    r = subprocess.run([APP, "youtube", *map(str, args)], env={k: v for k, v in env(**more).items() if v is not None}, capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout, r.stderr


def take(d, c):
    d.mkdir(parents=True)
    for name, v in (("take.json", c["take"]), ("upload.json", c["edits"]), ("youtube.json", c["before"])):
        if v is not None:
            (d / name).write_text(json.dumps(v, ensure_ascii=False))
    if c["video"]:
        (d / "short.mp4").write_bytes(c["video"])
    if c["thumb"]:
        (d / "thumb.jpg").write_bytes(b"made-up picture")


busy, quota = fake.refused(503, "backendError"), fake.refused(403, "quotaExceeded", "The request cannot be completed")
up = lambda *steps, **more: {"script": {"upload": list(steps), **more}}  # noqa: E731
section = {"name": "Night Söng solo", "id": "n1", "record": str(RECORD)}
T = {"take": 3, "section": section, "dropped": [], "keeper": True}
done = {"video_id": "VID0", "url": "https://youtube.com/shorts/VID0", "privacy": "private", "title": "T é", "playlist": "Nobody playthroughs", "playlist_id": None, "comment_id": None, "playlist_error": "503 backendError", "dropped": ["neck"]}
waits = [[200, {"items": []}], [200, {"items": [{"processingDetails": {"processingStatus": "processing"}}]}], [200, {"items": [{"status": {"uploadStatus": "processed"}}]}]]
two = [[200, {"items": [{"id": "PL7", "snippet": {"title": "Other"}}], "nextPageToken": "p&2 é"}], [200, {"items": [{"id": "PL9", "snippet": {"title": "Nobody playthroughs"}}]}]]
CASES = {
    "plain": {}, "three pieces": {"video": BIG}, "a bad line": {"video": BIG, **up("go", busy, "go", "drop", "go", "half", "lost")}, "busy for good": up(*[busy] * 9), "gone for good": up(*["drop"] * 9), "over quota": up(quota), "the token comes back": up(fake.refused(400, "", "ECHO")),
    "two pages of playlists": up(**{"playlists.list": two}), "no playlist": up(**{"playlists.insert": [quota]}), "no comments": up(**{"commentThreads.insert": [fake.refused(403, "commentsDisabled")]}), "no picture allowed": up(**{"thumbnails.set": [fake.refused(403, "forbidden")]}), "slow": up(**{"videos.list": waits}),
    "it came out public": up(privacy="public"), "no thumb": {"thumb": False}, "not rendered": {"video": None}, "too long": {"video": LONG}, "own words": {"edits": {"title": "Mine é \"x\" \\ $y", "tags": "a, b"}}, "bad words": {"edits": {"title": "<"}}, "no tags": {"take": {**T, "section": {**section, "record": str(BARE)}}},
    "up already": {"before": done}, "again": {"before": done, "again": True}, "no take": {"take": None}, "no Section": {"take": {"take": 1}}, "an angle dropped": {"take": {**T, "dropped": ["neck", "wide"]}},
    "a dry run": {"send": False}, "a dry run, up already": {"send": False, "before": done},
    "finish": {"finish": True, "before": done}, "finish, nothing left": {"finish": True, "before": {**done, "playlist_item_id": "x", "comment_id": "y", "thumbnail": "set"}}, "finish, not up": {"finish": True},
}
words = lambda s: s.replace("uv run youtube.py", "guitarmood youtube")  # noqa: E731
same_time = lambda s: re.sub(r'"uploaded_at": "[0-9T:+-]{25}"', '"uploaded_at": "NOW"', s)  # noqa: E731
try:
    for name, c in CASES.items():
        c = {"send": True, "again": False, "finish": False, "thumb": True, "video": SHORT, "take": T, "edits": None, "before": None, "script": {}, **c}
        slug = re.sub(r"\W+", "-", name)
        a, b = SCRATCH / "python" / slug, SCRATCH / "blood" / slug
        take(a, c)
        take(b, c)
        yt, notes, stages = fake.Fake(json.loads(json.dumps(c["script"])), youtube.CHUNK), [], []
        youtube._media = lambda path, mimetype, resumable=True: path
        kw = {"progress": lambda s, f: stages.append(f"{s} {round(100 * f)} %" if f is not None else f"{s} …"), "youtube": yt, "send": lambda *x: notes.append(x), "sleep": lambda _s: None}  # noqa: B023
        out, why = {}, ""
        try:
            out = youtube.finish(a, **kw) if c["finish"] else youtube.publish(a, dry_run=not c["send"], again=c["again"], **kw)
        except youtube.YouTubeError as e:
            why = str(e)
        except Exception as e:  # noqa: BLE001
            why = "connection lost" if isinstance(e, OSError) else youtube._reason(e)
        ask("/script", c["script"])
        (SCRATCH / "notes").unlink(missing_ok=True)
        code, said, err = run("finish" if c["finish"] else "publish", b, *(["--send"] if c["send"] and not c["finish"] else []), *(["--again"] if c["again"] else []))
        log = ask("/log")
        ok(f"{name}: the same calls", log["log"] == json.loads(json.dumps(yt.s.log)), f"{log['log']}\n{yt.s.log}")
        ok(f"{name}: the token only in its header, each piece in its place", log["wrong"] == [], log["wrong"])
        files = [(d / "youtube.json").read_text() if (d / "youtube.json").exists() else "" for d in (a, b)]
        ok(f"{name}: the same youtube.json", same_time(files[0]) == same_time(files[1]), "\n".join(files))
        if why:
            ok(f"{name}: the same refusal", code == 1 and err == f"youtube: {words(why)}\n".replace(str(a), str(b)), (code, err, why))
        elif out.get("dry_run"):
            ok(f"{name}: what would go up", code == 0 and json.loads(said) == json.loads(json.dumps(out).replace(str(a), str(b))) and not log["log"], said)
        else:
            want = stages + ([f"Uploaded (private): {out['title']}", out["url"]] if not c["finish"] else []) + words(youtube.notification(out)[1]).split("\n")
            ok(f"{name}: the same lines", code == 0 and said.splitlines() == want, (said, want, err))
            told = (SCRATCH / "notes").read_text() if (SCRATCH / "notes").exists() else ""
            ok(f"{name}: one notification", told == "\n".join(["-a", "GuitarMood", notes[0][0], words(notes[0][1])]) + "\n", told)
        ok(f"{name}: private, whatever happens", '"privacy": "public"' not in files[1] and all(x[2]["status"]["privacyStatus"] == "private" for x in log["log"] if x[0] in ("videos.insert", "playlists.insert", "videos.update")))
        ok(f"{name}: no token is said", TOKEN not in said + err + files[1])

    d = SCRATCH / "blood" / "sealed"
    take(d, {"take": T, "edits": None, "before": None, "video": SHORT, "thumb": True})
    before = {p.name: p.read_bytes() for p in d.iterdir()}
    code, _, err = run("publish", d)
    ok("without --send nothing goes up", code == 0 and "Nothing was sent" in err)
    ok("--send and --dry-run don't go together", run("publish", d, "--send", "--dry-run")[0] == 2 and run("publish")[0] == 2 and run("publish", d, "--now")[0] == 2)

    # Who isn't the installed app of this user reaches nobody. The trap stands where curl would be.
    entry = SCRATCH / ".local/share/applications/guitarmood.desktop"
    entry.parent.mkdir(parents=True)
    line = 'Exec=omarchy-launch-or-focus "^guitarmood$" "{} window rig=1 repo=/x guard=/y"\n'
    path = f"{TRAP}:{BIN}:/usr/bin"
    from_account = {"PATH": path, "GUITARMOOD_YOUTUBE_STAND_IN": None}
    own = {**from_account, "GUITARMOOD_YOUTUBE": None}
    (SCRATCH / ".config/guitarmood").mkdir(parents=True)
    (SCRATCH / ".config/guitarmood/youtube").symlink_to(ACCOUNT)
    for name, text, more in (("no stand-in, not installed", None, own), ("installed, in a home that's only a test's", line.format(APP), own), ("another sign-in's folder", line.format(APP), from_account), ("an agent's build", line.format(APP), {**own, "TONE3000_NO_LIVE": "1"}),
                             ("another GuitarMood is installed", line.format("/elsewhere/guitarmood"), own), ("no HOME", None, {**from_account, "HOME": None}), ("a stand-in elsewhere", None, {**from_account, "GUITARMOOD_YOUTUBE_STAND_IN": "http://example.com:80"}),
                             ("a stand-in that looks near", None, {**from_account, "GUITARMOOD_YOUTUBE_STAND_IN": "http://127.0.0.1:80@example.com"})):
        entry.write_text(text) if text else entry.unlink(missing_ok=True)
        ask("/script", {})
        for args in (("status",), ("publish", d, "--send"), ("finish", SCRATCH / "blood/no-playlist")):
            code, out, err = run(*args, **more)
            ok(f"{name}: {args[0]} asks nobody", code == 1 and not (SCRATCH / "reached").exists() and ask("/log")["log"] == [], (code, out, err))
    ok("and the Take is as it was", {p.name: p.read_bytes() for p in d.iterdir()} == before)
    r = subprocess.run(["curl"], env={"PATH": path}, stdin=subprocess.DEVNULL)
    ok("the trap works", r.returncode == 7 and (SCRATCH / "reached").exists())
finally:
    server.terminate()
    server.wait()
print(f"{checks} checks, {wrong} wrong")
sys.exit(1 if wrong else 0)
