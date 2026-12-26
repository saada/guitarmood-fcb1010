"""FILM IT with cameras, by the Python and by the Blood program, and what happens when a camera, the disk or the program goes away.

    python cameras.py FILM-PROGRAM WORK [same|wrong|full]      (about two minutes for both)

Everything outside is made up: the cameras, their sound and the phones are made_up_ffmpeg.py behind the real command, the list of cameras is
a folder, and the rig is a folder of WAVs. Each camera hears the guitar late by a time that's known here, so the angles' sync is checked
against the truth and against the Python, to a picture.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path[:0] = [str(HERE), str(REPO)]
import clips  # noqa: E402

FILM, WORK = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
CLIPS, BIN = WORK / "clips", WORK / "bin"
LATE = {"fretboard": 0.35, "picking": 0.80, "wide": 1.15}  # s
LEAD = 0.25  # the rig's own WAVs begin this long before the song (clips.py)
SECONDS = 3.9  # a Take: ten seconds of music at three times life's speed
FRAME = 1 / 60  # one picture of the Short
SECTION = "lanterns-solo"
SIZES = """ioctl: VIDIOC_ENUM_FMT
	Type: Video Capture

	[0]: 'MJPG' (Motion-JPEG, compressed)
		Size: Discrete 1280x720
			Interval: Discrete 0.017s (60.000 fps)
			Interval: Discrete 0.033s (30.000 fps)
		Size: Discrete 1920x1080
			Interval: Discrete 0.033s (30.000 fps)
	[1]: 'YUYV' (YUYV 4:2:2)
		Size: Discrete 3840x2160
			Interval: Discrete 1.000s (1.000 fps)
"""
CARDS = """ 0 [Interface      ]: USB-Audio - Some Interface
                      Some Interface at usb-0000:00:00.0-1, high speed
 1 [Made           ]: USB-Audio - Vesper Cam 4
                      Vesper Cam 4 at usb-0000:00:00.0-2, high speed
"""
ADDRESSES = "2: made0    inet 192.0.2.7/24 brd 192.0.2.255 scope global made0\\\\       valid_lft forever\n"
checks = wrong = 0


def ok(what, good, more=""):
    global checks, wrong
    checks += 1
    wrong += not good
    if not good:
        print("  WRONG", what, str(more)[:900], flush=True)
    return good


def script(name, text):
    f = BIN / name
    f.write_text(text)
    f.chmod(0o755)


def sounds():
    clips.clips(CLIPS)
    with wave.open(str(CLIPS / "work/room.wav")) as w:
        heard = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2)[int(0.4 * clips.RATE):]
    r = np.random.default_rng(5)
    for name, late in LATE.items():
        x = np.concatenate([np.zeros((round((late + LEAD) * clips.RATE), 2)), heard[int(LEAD * clips.RATE):], np.zeros((60 * clips.RATE, 2))])
        with wave.open(str(CLIPS / f"room-{name}.wav"), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(clips.RATE)
            w.writeframes((x + r.normal(0, 20, x.shape)).clip(-32767, 32767).astype("<i2").tobytes())


def world():
    if not (CLIPS / "room-wide.wav").exists():
        shutil.rmtree(WORK, ignore_errors=True)
        sounds()
    shutil.rmtree(BIN, ignore_errors=True)
    BIN.mkdir(parents=True)
    script("ffmpeg", f'#!/bin/sh\nFILM_CLIPS="{CLIPS}" exec {sys.executable} "{HERE}/made_up_ffmpeg.py" "$@"\n')
    script("v4l2-ctl", f'#!/bin/sh\ncase "$2" in *Vesper*) cat "{BIN}/sizes";; esac\n')
    script("ip", f'#!/bin/sh\ncat "{BIN}/addresses"\n')
    script("rig", f'#!/bin/sh\ntrap \'kill $p; cp "{CLIPS}"/rig-*.wav "$1"/; exit 4\' INT TERM\nsleep {SECONDS} & p=$!\nwait $p\ncp "{CLIPS}"/rig-*.wav "$1"/ || {{ echo "The disk is full: this Take ends there" >&2; exit 4; }}\n')
    (BIN / "sizes").write_text(SIZES)
    (BIN / "cards").write_text(CARDS)
    (BIN / "addresses").write_text(ADDRESSES)
    (BIN / "by-id").mkdir()
    for n in ("usb-Vesper_Cam_4_0A1B2C3D-video-index0", "usb-Vesper_Cam_4_0A1B2C3D-video-index1", "usb-046d_Plain_1.02.3-video-index0"):
        (BIN / "by-id" / n).touch()


def home(name, at=None):
    """A scratch home. One given as `at` isn't ours alone: nothing in it is removed."""
    mine, at = at is None, at or WORK / name
    for x in at.iterdir() if mine and at.is_dir() else ():  # it may be a disk of its own
        shutil.rmtree(x) if x.is_dir() and not x.is_symlink() else x.unlink()
    shorts = clips.home(CLIPS, at, pause=1.0)
    section = shorts / f"sections/{SECTION}.json"
    section.write_text(json.dumps(json.loads(section.read_text()) | {"sound": {"bank": 3, "switch": 2, "pc": 32, "name": "Lead"}}, indent=1) + "\n")
    specs = json.loads((shorts / "angles.json").read_text())
    specs[2]["audio"] = "hw:CARD=Made"
    (shorts / "angles.json").write_text(json.dumps(specs, indent=1) + "\n")
    f = at / ".config/guitarmood/film-place.json"
    f.write_text(json.dumps({k: v for k, v in json.loads(f.read_text()).items() if k not in ("found", "clips")} | {
        "camera": str(BIN / "ffmpeg"), "rig": [str(BIN / "rig")], "by_id": str(BIN / "by-id"), "sizes": str(BIN / "v4l2-ctl"), "cards": str(BIN / "cards"), "addresses": str(BIN / "ip")}, indent=1))
    for x in [*CLIPS.glob("*.does"), CLIPS / "relays", CLIPS / "refused"]:
        x.unlink(missing_ok=True)
    return at, shorts


def env(at):
    return {"PATH": f"{BIN}:/usr/bin", "HOME": str(at), "SHORTS_RECORDS": str(at / "Projects/shorts/records"), "SHORTS_NO_WORKER": "1", "PYTHONDONTWRITEBYTECODE": "1", "LANG": "C.UTF-8",
            "PYTHONPATH": os.environ.get("PYTHONPATH", ""), "TONE3000_NO_LIVE": "1"}


def film(at, *args, before=(), wait=True, **how):
    p = subprocess.Popen(["nice", "-n", "19", *before, str(FILM), f"home:{at}", *map(str, args)], env=env(at), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **how)
    if not wait:
        return p
    out, err = p.communicate(timeout=110)
    return [json.loads(x) for x in out.splitlines()]


def left():
    """What still runs of the cameras, the relays and the rig: each has this folder in its command."""
    time.sleep(0.5)
    out = []
    for p in Path("/proc").glob("[0-9]*"):
        try:
            c = (p / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            continue
        if str(WORK) in c and int(p.name) != os.getpid() and "cameras.py" not in c:
            out.append((int(p.name), c[:160]))
    return out


def nothing_left(what):
    x = left()
    ok(f"{what}: nothing goes on by itself", not x, x)
    for pid, _ in x:
        os.kill(pid, signal.SIGKILL)
    ok(f"{what}: nothing but made-up cameras was asked for", not (CLIPS / "refused").exists(), (CLIPS / "refused").read_text() if (CLIPS / "refused").exists() else "")


def takes(shorts):
    return sorted(d for d in shorts.glob("takes/*/2*") if d.is_dir() and not d.is_symlink())


def probe(f):
    r = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(f)], capture_output=True, text=True).stdout or "{}")
    return sorted(s["codec_name"] for s in r.get("streams", [])), float(r.get("format", {}).get("duration") or 0)


def pictures(f):
    """How many play."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(f)], capture_output=True, text=True)
    return int((re.findall(r"\d+", r.stdout) or [0])[0])


def plain(text, at, shorts):
    """A file's words without the home it's in, and its Takes by number instead of by time."""
    text = text.replace(str(at), "HOME")
    for i, d in enumerate(takes(shorts)):
        text = text.replace(d.name, f"TAKE{i + 1}")
    return re.sub(r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d", "WHEN", text)


def tree(at, shorts):
    out = {}
    for f in sorted([*shorts.glob("takes/**/*"), *shorts.glob("film/*.json")]):
        if f.is_dir() and not f.is_symlink() or f.name.startswith("."):
            continue
        out[re.sub(r"film/\d+T\d+", "film/WHEN", plain(str(f.relative_to(shorts)), at, shorts))] = f
    return out


SCORED = ("score", "clean", "timing")


def bare(v):
    """Without what the judge says: its own checks compare it (golden/ear, golden/coach), and the Python's session has none here."""
    if isinstance(v, dict):
        return {k: bare(x) for k, x in v.items() if k not in SCORED and k != "film"}
    return [bare(x) for x in v] if isinstance(v, list) else v


def same():
    py, py_shorts = home("python")
    (CLIPS / "picking.does").write_text("stops 4 2")  # it vanishes in the second Take
    r = subprocess.run(["nice", "-n", "19", sys.executable, str(HERE / "python_films.py"), str(REPO), SECTION, "3", str(SECONDS), str(CLIPS)], env=env(py), capture_output=True, text=True, timeout=110)
    if r.returncode:
        sys.exit(r.stderr[-2500:])
    p = json.loads(r.stdout.splitlines()[-1])
    nothing_left("the Python's session")
    bl, bl_shorts = home("blood")
    (CLIPS / "picking.does").write_text("stops 4 2")
    ready = film(bl, "preflight", SECTION)[-1]
    pics = {s["name"]: [s["ok"], s["why"], s["gray"] or None] for s in ready["shots"]}
    ok("the pictures before filming are the same", pics == {k: v for k, v in p["pictures"].items()}, ([x[:2] for x in pics.values()], [x[:2] for x in p["pictures"].values()]))
    ok("and quick: all at once", ready["ms"] < 5000, ready["ms"])
    lines = film(bl, "session", SECTION)
    nothing_left("a session")
    s = [x["session"] for x in lines if "session" in x][-1]
    ok("both kept a Take", s["state"] == p["state"] == "done", (s["message"], p["state"], p["said"][-3:]))
    cues = [n for x in lines for n in x.get("cues", [])]
    ok("the same cues", cues == p["cues"] == ["take-1", "take-2", "take-3", "kept"], (cues, p["cues"]))
    ok("the Section's preset, once", [x["sound"] for x in lines if "sound" in x] == p["sounds"], p["sounds"])
    ok("the drop is heard too", len([x for x in lines if "beep" in x]) == 1)
    films = lambda xs: [x for x in xs if "dropped (" in x]  # noqa: E731
    ok("and said the same", films(p["said"]) == films(dict.fromkeys(x["session"]["message"] for x in lines if "session" in x)), p["said"])
    listed = [x.split()[0] for x in (CLIPS / "relays").read_text().splitlines()]
    ok("one relay a phone", sorted(listed) == ["fretboard", "picking"], listed)
    # the Short, by each one's own render and check
    film(bl, "renders")
    ok("the Takes that lost went to the trash once the Short passed", len(takes(bl_shorts)) == 1, takes(bl_shorts))
    film(bl, "unsettle")  # the Python's go when its window next looks, which isn't running here
    a, b = tree(py, py_shorts), tree(bl, bl_shorts)
    skip = {k for k in a.keys() | b.keys() if "/.render/" in k or k.endswith(("/framing", "/work"))}
    # the Python keeps the numbers of its sound beside it, to not make it twice (render.py's `preview`); Blood makes it anew
    skip |= {k for k in a if k.endswith("/preview.json")}
    ok("the same files", a.keys() - skip == b.keys() - skip, (sorted(a.keys() - b.keys() - skip), sorted(b.keys() - a.keys() - skip)))
    n = 0
    for k in sorted(a.keys() & b.keys()):
        if k.endswith("take.json") or k.startswith("film/"):
            x, y = (bare(json.loads(plain(f.read_text(), at, sh))) for f, at, sh in ((a[k], py, py_shorts), (b[k], bl, bl_shorts)))
            for z in (x, y):  # the Python's render worker isn't running here, so its session waits for it
                for w in ("state", "trashed", "settled", "stays"):
                    if k.startswith("film/"):
                        z.pop(w, None)
            ok(k, x == y, (x, y))
        elif k.endswith((".ts", ".mkv")):
            x, y = probe(a[k]), probe(b[k])
            # ffmpeg gives a made-up camera's pictures out twice a second, 1.5 s of them at three times life's speed, so every file is a whole number of
            # those long (12.5, 14.0, 15.5 s). When each program stops its cameras decides between two neighbours, and two steps apart is wrong
            ok(f"{k}: the same streams, and as long to one step of the made-up camera", x[0] == y[0] and abs(x[1] - y[1]) < 2.0, (x, y))
            n += 1
    ok("every camera's file", n == 9, n)
    x, y = (json.loads(next(v for k, v in t.items() if k.endswith("/short.json") and "keeper/" not in k).read_text()) for t in (a, b))
    for name, late in LATE.items():
        # `offset` is where the file begins, and a phone's file begins with its sound's padding (1,024 samples of AAC, 21.3 ms): the picture starts
        # `video_start` after that. How far a finished Short's pictures are from its sound is sync.py's
        at = [r["angles"][name]["offset"] + r["angles"][name]["video_start"] for r in (x, y)]
        ok(f"{name} is in sync to a picture, and as the Python has it", all(abs(o + late) < FRAME for o in at) and abs(at[0] - at[1]) < 0.0002, (at, late))
        print(f"  {name}: the picture is {1000 * (at[1] + late):+.1f} ms off by Blood, {1000 * (at[0] + late):+.1f} ms by the Python")
    q = json.loads(next(v for k, v in b.items() if k.endswith("/qc.json") and "keeper/" not in k).read_text())
    ok("the same verdict on the Short", {"ok": q["ok"], "problems": q["problems"]} == p["qc"], (q["ok"], q["problems"], p["qc"]))
    print("  the check:", p["qc"])


def found():
    """The list of cameras and addresses, from the same made-up answers."""
    import angles
    at, _ = home("found")
    b = film(at, "found")[-1]
    os.environ["PATH"] = f"{BIN}:{os.environ['PATH']}"
    angles.Path = lambda p: Path(BIN / "cards" if str(p) == "/proc/asound/cards" else p)
    ok("the same cameras", b["devices"] == angles.devices(BIN / "by-id") and len(b["devices"]) == 1 and b["devices"][0]["audio"] == "hw:CARD=Made", (b["devices"], angles.devices(BIN / "by-id")))
    ok("the same addresses", b["lan"] == angles.lan_addresses() == ["192.0.2.7"], b["lan"])
    # a home that isn't the owner's has no cameras, whatever is plugged in
    (at / ".config/guitarmood/film-place.json").unlink()
    ok("a scratch home looks for none", film(at, "found")[-1] == {"devices": [], "lan": []})
    ok("and opens none", {s["why"] for s in film(at, "preflight", SECTION)[-1]["shots"]} == {"the cameras aren't connected"})
    nothing_left("looking")


def one_take(at, shorts):
    return json.loads((takes(shorts)[-1] / "take.json").read_text())


def session_of(at, seconds=2.2):
    """A session stopped in its first Take."""
    p = film(at, "session", SECTION, wait=False)
    time.sleep(1.5 + seconds)
    (at / "Music/fcb-rig/shorts/film/.word").write_text("stop")
    out, _ = p.communicate(timeout=30)
    return [json.loads(x) for x in out.splitlines()]


def faults():
    for does, what in (("stops 3", "one that vanishes"), ("stays 3", "one that goes quiet"), ("never", "one that never starts"), ("silent", "one that starts and gives nothing")):
        at, shorts = home("fault")
        (CLIPS / "fretboard.does").write_text(does)
        (CLIPS / "wide.does").write_text(does if does == "stays 3" else "")
        lines = film(at, "one", SECTION, wait=False)
        time.sleep(SECONDS + 1.5)
        (shorts / "film/.word").write_text("stop")
        lines = [json.loads(x) for x in lines.communicate(timeout=30)[0].splitlines()]
        t = one_take(at, shorts)
        bad = ["fretboard", "wide"] if does == "stays 3" else ["fretboard"]
        ok(f"{what}: the Take is kept, and says which", t["keeper"] and t["dropped"] == bad and len(t["audio"]) == 3, t)
        got = {k: probe(takes(shorts)[-1] / v)[1] if v else 0 for k, v in t["angles"].items()}
        ok(f"{what}: the other cameras' files are whole", got["picking"] > 9 and (got["fretboard"] > 1.5) == does.startswith("st"), got)
        said = [x["session"]["message"] for x in lines if "session" in x]
        ok(f"{what}: it's said", any("the fretboard Angle" in x for x in said), said)
        nothing_left(what)
    # pictures wait for a Take, and a Take for them
    at, shorts = home("fault")
    p = film(at, "session", SECTION, wait=False)
    time.sleep(3.0)
    shots = film(at, "preflight", SECTION)[-1]["shots"]
    ok("no picture is taken while a Take records", {s["why"] for s in shots} == {"busy (recording a Take?)"}, [s["why"] for s in shots])
    t = time.monotonic()
    second = film(at, "one", SECTION)
    ok("a second one is refused at once, and the first films on", second[-1].get("error") == "A Take is recording already" and time.monotonic() - t < 3 and p.poll() is None and len(takes(shorts)) == 1, second)
    # killed in the middle of it
    p.kill()
    p.wait()
    nothing_left("a kill in the middle of a Take")
    t = one_take(at, shorts)
    ok("the Take cut off by a kill is there, and every camera's file plays", all(probe(takes(shorts)[-1] / v)[1] > 1 for v in t["angles"].values()), t)
    ok("and it's in the list", len(film(at, "list", "")[-1]["takes"]) == 1)
    # the phones' relays: a second one waits, and takes over when the first goes; one that ends comes back
    a = film(at, "relays", wait=False)
    b = film(at, "relays", wait=False)
    time.sleep(1.5)
    up = lambda: [c for _, c in left() if "/relay-" in c]  # noqa: E731
    ok("two that want the phones share one relay each", len(up()) == 2, up())
    a.send_signal(signal.SIGINT)
    a.wait(5)
    time.sleep(1.0)
    ok("the other takes over", len(up()) == 2, up())
    victim = next(pid for pid, c in left() if "/relay-picking" in c)
    os.kill(victim, signal.SIGKILL)
    time.sleep(2.2)
    ok("a relay that ended is back", len(up()) == 2 and victim not in [p for p, _ in left()], up())
    (shorts / "angles.json").write_text(json.dumps([x for x in json.loads((shorts / "angles.json").read_text()) if x["name"] != "picking"]))
    time.sleep(1.2)
    ok("a phone that was taken out is let go", len(up()) == 1, up())
    b.kill()
    b.wait()
    nothing_left("relays that were killed")


def full():
    """In a namespace of its own, on a small disk that fills up in the middle of a Take."""
    at, shorts = home("small")
    p = film(at, "session", SECTION, wait=False)
    time.sleep(3.2)
    with (at / "fill").open("wb") as f:
        try:
            while True:
                f.write(b"\0" * 65536)
        except OSError:
            pass
    out, _ = p.communicate(timeout=60)
    said = [json.loads(x) for x in out.splitlines()]
    (at / "fill").unlink()
    t = takes(shorts)
    ok("a full disk loses no Take", len(t) >= 1 and all((d / "take.json").exists() for d in t), [x.get("session", {}).get("message", x.get("error")) for x in said][-3:])
    first = json.loads((t[0] / "take.json").read_text())
    got = {k: pictures(t[0] / v) if v else 0 for k, v in first["angles"].items()}
    ok("what the cameras had by then plays", all(x > 15 for x in got.values()), (got, first))
    print("  pictures each camera kept:", got)
    ok("and it says so, in words", any("disk is full" in (x.get("session", {}).get("message") or "") for x in said), said[-2:])
    print("  it says:", [x.get("session", {}).get("message") or x.get("error") for x in said][-1])
    nothing_left("a full disk")


def main():
    what = sys.argv[3:]
    world()
    if what == ["full-inside"]:
        full()
    else:
        if what in ([], ["same"]):
            print("the same made-up session")
            found()
            same()
        if what in ([], ["wrong"]):
            print("what goes wrong")
            faults()
        if what in ([], ["full"]):
            print("a full disk")
            small = WORK / "small"
            shutil.rmtree(small, ignore_errors=True)
            small.mkdir()
            r = subprocess.run(["unshare", "-rm", "sh", "-c", 'mount -t tmpfs -o size=40m none "$0" && exec "$@"', str(small), sys.executable, __file__, str(FILM), str(WORK), "full-inside"])
            ok("the full disk's checks passed", r.returncode == 0)
    print(f"{checks} checks, {wrong} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
