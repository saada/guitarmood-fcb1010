"""The Python films a session by itself, in a scratch HOME from cameras.py: python_films.py REPO SECTION TAKES SECONDS CLIPS

Its own Practice and FILM IT (practice.py, filming.py), its own cameras (angles.py) on the made-up ffmpeg that is first on PATH, its own
render and check. Only the player and the host are stand-ins: a song that ends after SECONDS, and three WAVs. Answers in JSON.
"""
import json
import shutil
import sys
import time
from pathlib import Path

REPO, SECTION, TAKES, SECONDS, CLIPS = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), Path(sys.argv[5])
sys.path[:0] = [str(REPO)]
import angles  # noqa: E402
import filming  # noqa: E402
import practice  # noqa: E402
import qc  # noqa: E402
import render  # noqa: E402

SHORTS = Path.home() / "Music/fcb-rig/shorts"
SESSION = Path.home() / "Music/fcb-rig"
render.SIZE, render.ENCODER = (108, 192), "x264"
filming.CUE_LEAD_S = 0.2
# render.py's rate_hooks gives numpy's own bool for a Section without a beat grid, and then its report can't be written. The value is right,
# so only its type is changed here; the Python itself is left as it is.
rated = render.rate_hooks
render.rate_hooks = lambda *a, **k: [{**r, "early": bool(r["early"])} for r in rated(*a, **k)]


class Player:
    def __init__(self, *a, **k):
        self.until = None

    def play(self):
        self.until = time.monotonic() + SECONDS

    def alive(self):
        return self.until is None or time.monotonic() < self.until

    def close(self):
        pass


class Host:
    session_dir = SESSION

    def record(self):
        pass

    def stop(self):
        for f in SESSION.glob("rig-*.wav"):
            f.unlink()
        for f in sorted(CLIPS.glob("rig-*.wav")):
            shutil.copyfile(f, SESSION / f.name)


def checks():
    specs = json.loads((SHORTS / "angles.json").read_text())
    out = {}
    for a in specs:
        r = filming.snapshot(a, Path.home() / f".cache/pictures/{a['name']}.jpg")
        out[a["name"]] = [r["ok"], r["why"], r["gray"]]
    return out


def main():
    said, cues, sounds = [], [], []
    before = checks()
    p = practice.Practice(SHORTS / "section.json", notify=said.append, player=Player, transport=Host(), link=lambda: True, cues=lambda *n: cues.extend(n),
                          on_sound=lambda sound, pitch, name: sounds.append(sound))
    s = filming.Session(p, SECTION, pause_s=1.0, takes=TAKES)
    p.film = s
    said.append(s.press("record"))
    end = time.monotonic() + 100
    while s.state not in ("done", "stopped", "failed") and time.monotonic() < end:
        time.sleep(0.05)
    p.close()
    out = {"state": s.state, "said": [str(x) for x in said], "cues": cues, "sounds": sounds, "pictures": before}
    if s.keeper:
        d = Path(s.keeper["dir"])
        render.render(d)
        q = qc.check(d)
        out["qc"] = {"ok": q["ok"], "problems": q["problems"]}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
