"""Made-up files as the app itself keeps them, for the checks in this folder: TONE3000's base64, presets on a made-up laptop, a Section's beats,
Pocket's clicks and a take of plucked strings."""

import base64
import hashlib
import json
import os
import random
import shutil
import subprocess
import uuid as ids
from pathlib import Path

RIGS = Path(__file__).resolve().parents[3] / "rigs"
REAL = Path(os.environ.get("HOME_REAL") or Path.home())


def juce(b):
    """TONE3000's own base64: a length, then six bits at a time from the low end."""
    bits = "".join(f"{x:08b}"[::-1] for x in b)
    return f"{len(b)}." + "".join(".ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+"[int(bits[i:i + 6][::-1], 2)] for i in range(0, len(bits), 6))


def uuid(name):
    """A preset's own id, which names its file."""
    return ids.uuid5(ids.NAMESPACE_URL, f"fcb1010-rig/{name}").hex


def presets(repo):
    """How many presets rigs/ makes: one a file, and a harmony for each heavy one of a scene."""
    all_ = [json.loads(f.read_text()) for f in (Path(repo) / "rigs").glob("*.json")]
    return len(all_) + sum(r.get("scene") == "heavy" for r in all_)


def captures(home):
    """The captures already downloaded, as links: they're only read."""
    (home / ".cache/tone3000-rig").mkdir(parents=True, exist_ok=True)
    for f in (REAL / ".cache/tone3000-rig").iterdir():
        if f.is_file():
            (home / ".cache/tone3000-rig" / f.name).symlink_to(f)
    if (REAL / "Music/fcb-rig/packs").exists():
        (home / "Music/fcb-rig").mkdir(parents=True, exist_ok=True)
        (home / "Music/fcb-rig/packs").symlink_to(REAL / "Music/fcb-rig/packs")


def settings(home):
    """TONE3000's settings as its first run writes them."""
    saved = next(x["saved"] for x in json.loads((RIGS.parent / "blood/pedal/golden/rig.json").read_text())["states"])
    (home / ".config/TONE3000/Presets").mkdir(parents=True, exist_ok=True)
    (home / ".config/TONE3000/TONE3000.settings").write_text(f'<PROPERTIES><VALUE name="filterState" val="{juce(base64.b64decode(saved))}"/></PROPERTIES>')


def repo(to):
    """A copy of rigs/ in a folder of its own."""
    shutil.copytree(RIGS, to / "repo/rigs", ignore=shutil.ignore_patterns(".tune-history"))
    return to / "repo"


def build(app, home, repo):
    """Every preset of rigs/ in a home of its own, as `tone3000 build` writes them."""
    captures(home)
    settings(home)
    r = subprocess.run([app, "tone3000", "build"], env={"HOME": str(home), "RIG_REPO": str(repo), "PATH": "/usr/bin", "LANG": "C.UTF-8", "T3K_BUILD_CACHE": "0"}, cwd=repo, capture_output=True, text=True, timeout=100)
    assert r.returncode == 0, r.stderr[-600:]


def tune(app, home, repo, st):
    """The pitch shift on the disk, as the app sets it with the rig closed."""
    r = subprocess.run([app, "rigwork", str(home), str(repo), "tuning", str(st)], env={"HOME": str(home), "PATH": "/usr/bin", "LANG": "C.UTF-8"}, cwd=repo, capture_output=True, text=True, timeout=100)
    assert r.returncode == 0, r.stderr[-600:]


def grid_file(section, folder):
    key = hashlib.sha1(f"{section['record']}|{section['cue']:.3f}|{section['end']:.3f}|2".encode()).hexdigest()[:16]
    return Path(folder) / f"{key}.json"


def pocket(seconds):
    """When Pocket's beats are, after its count-in of four."""
    out, t, n = [], 0.5 + 4 * 60 / 80, 0
    end = t + seconds
    while t < end:
        out.append(round(t, 6))
        t += 60 / min(150, 80 + 6 * (n // 8))
        n += 1
    return out


def take(notes, amp, dull, rng=random.Random(37)):
    """Plucked strings, one every 0.75 s, as f32 bytes."""
    import numpy as np
    sr = 48000
    x = np.random.default_rng(1).uniform(-1, 1, int((len(notes) * 0.75 + 1) * sr)) * 0.0005
    for i, midi in enumerate(notes):
        at, f0 = int((0.2 + 0.75 * i) * sr), 440 * 2 ** ((midi - 69) / 12)
        s = np.arange(min(len(x) - at, 72000)) / sr
        a, decay = amp * rng.uniform(0.7, 1.2), rng.uniform(1.5, 4)
        for k in range(1, 13):
            x[at:at + len(s)] += a * k ** -dull * np.sin(2 * np.pi * f0 * k * s) * np.exp(-decay * k ** 0.5 * s)
    return x.clip(-1, 1).astype("<f4").tobytes()
