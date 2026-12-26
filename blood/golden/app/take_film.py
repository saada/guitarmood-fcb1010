"""`guitarmood take` and Film's program around it: what one Take asks of the host, the links and mpv, and in which order, with stand-ins for
all three. What it records is take.sh's. Nothing here opens a sound device, a camera or the owner's folders.

    python golden/app/take_film.py APP SCRATCH      (APP-film beside it; SCRATCH is new; about 25 s)
"""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()
from gig_world import quiet_mpv  # noqa: E402

APP, AT = (Path(x).resolve() for x in sys.argv[1:3])
HOME, BIN, RUN, LOG = AT / "home", AT / "bin", AT / "run", AT / "log"
RIG, SHORTS = HOME / "Music/fcb-rig", HOME / "Music/fcb-rig/shorts"
checks = wrong = 0


def ok(name, good, detail=""):
    global checks, wrong
    checks += 1
    if not good:
        wrong += 1
        print(f"  wrong: {name} {detail}", flush=True)


def stand_in(name, text):
    (BIN / name).write_text("#!/bin/bash\n" + text)
    (BIN / name).chmod(0o755)


def log():
    return LOG.read_text().splitlines() if LOG.exists() else []


def fresh():
    LOG.unlink(missing_ok=True)
    for f in RIG.glob("*.wav"):
        f.unlink()


for d in (BIN, RUN, SHORTS / "sections"):
    d.mkdir(parents=True)
quiet_mpv(BIN)
(BIN / "mpv").write_text((BIN / "mpv").read_text().replace("out=()\n", f'out=()\necho "mpv $*" >>{LOG}\n', 1))
# the host: its MIDI port is there while `up` is, and it writes what it records from 06 02 (record, play) to 07. F0 7D 02 F7 is the word that
# the recorder is still there (D149): a host that has heard it ends a Take that nobody finishes
stand_in("aconnect", f"[ -e {AT}/up ] && echo \"client 200: 'rigd' [type=user]\"\nexit 0\n")
stand_in("aseqsend", f"""[ "$*" = "-p 200:0 F0 7D 02 F7" ] && {{ echo "midi go-on" >>{LOG}; exit 0; }}
echo "midi $7" >>{LOG}
[ "$7" = 02 ] && for n in "Rig Print" DI "Record Print"; do cp {AT}/tone.wav "{RIG}/$n-1.wav"; done
exit 0
""")
stand_in("pw-link", f'echo "link $1 $2" >>{LOG}\n')
stand_in("pw-dump", "echo []\n")
subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i", "sine=440:d=6", "-ar", "48000", str(AT / "tone.wav")], check=True)
SECTION = {"id": "made-up", "name": "Made Up", "record": str(AT / "tone.wav"), "cue": 1.0, "first_note": 1.2, "end": 3.0}
(SHORTS / "sections/made-up.json").write_text(json.dumps(SECTION))
env = {"HOME": str(HOME), "PATH": f"{BIN}:/usr/bin", "XDG_RUNTIME_DIR": str(RUN), "RIG_REPO": str(Path(__file__).resolve().parents[3]), "LANG": "C.UTF-8"}
old = RIG / "older.wav"


def take_dir(name):
    d = SHORTS / "takes/made-up" / name
    d.mkdir(parents=True)
    (d / "take.json").write_text(json.dumps({"take": 1, "section": SECTION}))
    return d


def rig_take(d, *more):
    return subprocess.Popen([str(APP), "take", str(d), "2.0", *more], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


fresh()
p = rig_take(take_dir("no-host"))
out = p.communicate(timeout=20)
ok("without a host nothing is linked, recorded or played", p.returncode == 1 and log() == [] and "The rig is off" in out[1], (p.returncode, out, log()))

(AT / "up").touch()
fresh()
old.write_bytes(b"RIFF")
os.utime(old, (time.time() - 60,) * 2)
d, t = take_dir("whole"), time.monotonic()
p = rig_take(d)
out = p.communicate(timeout=30)
took, said = time.monotonic() - t, log()
ok("a whole Take", p.returncode == 0, (p.returncode, out))
ok("mpv waits, is linked to the Record Print, and only then the host records", [x.split()[0] for x in said] == ["mpv", "link", "link", "midi", "midi", "midi", "midi", "midi"] and "--pause" in said[0], said)
ok("both links are the player's", said[1:3] == ["link Practice:out_0 rigd-bus:print_l", "link Practice:out_1 rigd-bus:print_r"], said[1:3])
ok("record, that it's still there, play, then stop and end", [x.split()[1] for x in said if x.startswith("midi")] == ["06", "go-on", "02", "01", "07"], said)
ok("the song itself, once, from the cue to the end, in the headphones", all(x in said[0] for x in ("--start=1.0", "--end=3.0", "--ao=jack", str(AT / "tone.wav"))) and "ab-loop" not in said[0], said[0])
ok("it takes the Section's length", 2.0 <= took < 7, took)
files = sorted(f.name for f in d.glob("*.wav"))
ok("the host's files are in the Take, and an older one isn't", files == ["DI-1.wav", "Record Print-1.wav", "Rig Print-1.wav"], files)
ok("as links", all((d / f).stat().st_ino == (RIG / f).stat().st_ino for f in files))
ok("nothing else is left in it", sorted(x.name for x in d.iterdir()) == sorted([*files, "take.json"]), list(d.iterdir()))

fresh()
d = take_dir("early")
p, t = rig_take(d), time.monotonic()
while sum(x.startswith("midi") for x in log()) < 3 and time.monotonic() - t < 15:
    time.sleep(0.02)
time.sleep(0.3)
p.send_signal(signal.SIGINT)
out = p.communicate(timeout=15)
ok("a word ends it early, with what there is", [x.split()[1] for x in log() if x.startswith("midi")] == ["06", "go-on", "02", "01", "07"] and len(list(d.glob("*.wav"))) == 3, (log(), out))

FILM = [f"{APP}-film", f"home:{HOME}"]
film = lambda *a: subprocess.run([*FILM, *a], env=env, capture_output=True, text=True, timeout=40)  # noqa: E731
ok("Film knows it can record", json.loads(film("sections").stdout)["rig"] is True)
fresh()
p = subprocess.Popen([*FILM, "one", "made-up"], env=env, stdout=subprocess.PIPE, text=True)
lines, t = [], time.monotonic()
for line in p.stdout:
    lines.append(json.loads(line))
    if lines[-1].get("one", {}).get("state") == "pending":
        (SHORTS / "film/.word").write_text("stop")
p.wait(10)
made = [x.parent for x in SHORTS.glob("takes/*/*/take.json") if not x.parent.is_symlink() and x.parent.name not in ("no-host", "whole", "early")]
info = json.loads((made[0] / "take.json").read_text()) if made else {}
ok("Practice's own Take, through Film's program: recorded, waits, kept", len(made) == 1 and lines[-1].get("one", {}).get("state") == "kept" and len(info.get("audio", [])) == 3 and info["keeper"], (lines, info))
ok("without a camera", info.get("angles") == {} and info.get("dropped") == [], info)
fresh()
r = film("hear-last", "env", "mpv", "--no-config", "--no-video", "--no-terminal", "--ao=jack")
said = log()
ok("SW3's last Take: the guitar with the song", json.loads(r.stdout)["hearing"] == "Made Up" and len(said) == 1 and "Rig Print-1.wav" in said[0] and "--external-file=" in said[0], (r, said))
ok("no player is left", subprocess.run(["pgrep", "-f", f"mpv.*{AT}"], capture_output=True).returncode == 1)
print(f"{checks} checks, {wrong} wrong")
sys.exit(wrong > 0)
