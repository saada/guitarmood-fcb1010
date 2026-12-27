"""What Gig needs around it, all made up: a HOME with three songs, mpv without a sound device, and rigd's ears with a player who
reads the tab. Used by gig.py for the window."""

import json
import socket
import subprocess
import threading
import time
from pathlib import Path

SR = 48000


def tone(path, s, hz, *tags):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"sine=f={hz}:d={s}:r=48000", "-af", "volume=0.3", *tags, str(path)], check=True)


def make(home, app, repo):
    """A real tab (alpha), a guessed one (beta) and a song without one (gamma)."""
    home = Path(home)
    rec = home / "Projects/shorts/records"
    tone(rec / "made-alpha.flac", 20, 220, "-metadata", "title=Alpha Song", "-metadata", "artist=The Makers - Topic")
    tone(rec / "made-beta.flac", 12, 330, "-metadata", "title=Beta Song", "-metadata", "artist=Nobody")
    tone(rec / "made-gamma.flac", 8, 440)
    tone(rec / "stems/made-alpha/guitar.flac", 20, 220)
    tone(rec / "backing/made-alpha.no-guitar.flac", 20, 110)
    tone(rec / "stems/made-gamma/guitar.flac", 8, 440)
    d = rec / "stems/made-beta"
    d.mkdir(parents=True)
    notes = [[round(1 + 0.25 * i, 3), 0.2, [40, 45, 47, 52, 55, 57][i % 6], 0.7] for i in range(36)]
    (d / "notes.json").write_text(json.dumps({"version": 1, "notes": notes}))
    (home / "Music/fcb-rig/shorts/sections").mkdir(parents=True)
    # the owner's own keys in records.json must stay
    (home / ".config/guitarmood/gig").mkdir(parents=True)
    (home / ".config/guitarmood/gig/records.json").write_text(json.dumps({"version": 1, "records": {}, "runs": [], "prefs": {"level": 5, "speed": 100}, "other": 1}, indent=1))
    subprocess.run([app, "tabs", "import", "made-alpha", f"{Path(__file__).with_name('files')}/riff.gp5"], env={"HOME": str(home), "PATH": "/usr/bin"}, check=True, capture_output=True)


def quiet_mpv(folder):
    """mpv and pw-play as they are, but into nothing. What pw-play was asked for is in `sounds`."""
    m = Path(folder) / "mpv"
    m.write_text('#!/bin/bash\nout=()\nfor a in "$@"; do case "$a" in --ao=*) out+=(--ao=null);; --jack-*) ;; *) out+=("$a");; esac; done\nexec /usr/bin/mpv "${out[@]}"\n')
    p = Path(folder) / "pw-play"
    p.write_text(f'#!/bin/sh\necho "$@" >> "{folder}/sounds"\n')
    for f in (m, p):
        f.chmod(0o755)


def song(app, repo, home, name):
    r = subprocess.run([app, "play", str(repo), "song", name, "0"], env={"HOME": str(home), "PATH": "/usr/bin"}, capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def plan(packet):
    """How the made-up player plays it: [(song second, pitch)]. Every 6th attack is left out, every 11th is late, and one in 13 is wrong."""
    at = {}
    for x in packet["notes"]:
        at.setdefault(round(x["t"], 3), []).append(x)
    out = []
    for i, t in enumerate(sorted(at)):
        if i % 6 == 5:
            continue
        pitch = max(at[t], key=lambda x: x["midi"])["di"]
        out.append((t + (0.066 if i % 11 == 10 else 0.014), pitch + (1 if i % 13 == 12 else 0)))
    return out


def strokes(beats):
    """How the made-up player picks Pocket's beats: every 7th left out, every 5th 40 ms later than the rest, none near a limit. The ears hear what the player heard
    LEAD late already, so they're given the pick itself."""
    out = []
    for k, t in enumerate(beats):
        if k % 7 != 3:
            out.append((t + (0.065 if k % 5 == 4 else 0.025), 40))
    return out


class Mpv:
    """A second ear on the player's own socket: where is it?"""

    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.connect(str(path))
        self.s.settimeout(0.5)
        self.f = self.s.makefile("rwb")

    def get(self, what):
        self.f.write((json.dumps({"command": ["get_property", what]}) + "\n").encode())
        self.f.flush()
        while True:
            r = json.loads(self.f.readline() or b"{}")
            if "event" not in r:
                return r.get("data")


class Ears:
    """rigd's ears on `path`: a line every 10 ms, and an onset where the player plays `notes`. `find` gives the player's socket."""

    LEAD = 0.027  # what the judge takes for the way from the speakers to the guitar, at 128 samples

    def __init__(self, path, notes, find, sweep=False):
        """`sweep`: with nothing playing, every pitch in turn, one each 0.3 s."""
        self.notes, self.find, self.sweep, self.said, self.on = notes, find, sweep, [], True
        self.by_hand = []  # pitches to pluck now, whatever the player does
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(str(path))
        self.server.listen(4)
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while self.on:
            try:
                c, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(c,), daemon=True).start()

    def serve(self, c):
        c.settimeout(5)
        first = c.recv(200).decode()
        self.said.append(first.strip())
        if not first.startswith("judge"):
            return c.close()
        c.settimeout(0.001)
        player, left, swept, k, was = None, list(self.notes), time.monotonic(), 0, 0.0
        while self.on:
            now = time.monotonic()
            try:
                got = c.recv(200).decode()
                if not got or "quit" in got:
                    self.said.append("quit" if got else "gone")
                    break
                self.said.append(got.strip())
            except TimeoutError:
                pass
            except ConnectionResetError:
                self.said.append("gone")  # it closed with a line of ours unread
                break
            line = {"c": [int(now * SR), now], "p": int(now * SR)}
            try:
                player = player or Mpv(self.find())
                pos, paused, speed = player.get("time-pos"), player.get("pause"), player.get("speed")
                if pos is not None and abs(pos - was) > 0.5:  # it was sent elsewhere: they play from there
                    left = [x for x in self.notes if x[0] > pos]
                was = pos or 0.0
                if pos is not None and not paused:
                    onsets = []
                    while left and left[0][0] - self.LEAD * speed <= pos:
                        t, midi = left.pop(0)
                        when = now - (pos - (t - self.LEAD * speed)) / speed
                        onsets.append({"i": int(when * SR), "midi": midi, "db": -20.0})
                    if onsets:
                        line["o"] = onsets
            except (OSError, StopIteration, ValueError):
                player = None
            if self.sweep and player is None and now - swept > 0.3:
                swept, k = now, k + 1
                line["o"] = [{"i": int((now - 0.07) * SR), "midi": 48 + k % 12, "db": -20.0}]
            if self.by_hand:
                line["o"] = [{"i": int((now - 0.07) * SR), "midi": self.by_hand.pop(0), "db": -20.0}]
            try:
                c.sendall((json.dumps(line) + "\n").encode())
            except OSError:
                self.said.append("gone")  # it closed just before this line
                break
            time.sleep(0.008)
        c.close()

    def close(self):
        self.on = False
        self.server.close()
