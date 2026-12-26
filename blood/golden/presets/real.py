"""Every preset of rigs/, built by tone3000.py and by the port, compared byte for byte.

    PYTHONPATH=. python blood/golden/presets/real.py SCRATCH BLOOD

Reads the captures in ~/.cache/tone3000-rig and the packs in ~/Music/fcb-rig/packs, and nothing in ~/.config/TONE3000. Nothing is
downloaded: a capture that isn't in the cache stops the run. Everything is written under SCRATCH, which holds the owner's
captures afterwards, so it stays out of the repo. Block ids, random in the app, are counted in both.
"""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

scratch, blood = Path(sys.argv[1]).resolve(), sys.argv[2]
home = Path.home()
old, new, cache = (scratch / n for n in ("old", "new", "cache"))
for d in (old, new, cache):
    d.mkdir(parents=True, exist_ok=True)
    for f in d.iterdir():
        f.unlink()
for f in (home / ".cache/tone3000-rig").iterdir():  # links, so a write would land here and not in the cache
    if f.is_file():
        (cache / f.name).symlink_to(f)
os.environ |= {"T3K_BUILD_CACHE": "0", "RIG_DOWNSHIFT": "tone3000"}
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import make  # noqa: E402
import tone3000 as t3k  # noqa: E402

t3k.CACHE, t3k.ECHO_SCALE_CACHE = cache, cache / "echo-scale.json"


def offline(*_a, **_k):
    raise SystemExit("a capture isn't in the cache, and this run downloads nothing")


t3k.urllib.request.urlopen = t3k.access_token = offline
count = [0]


def uuid4():
    count[0] += 1
    return SimpleNamespace(hex=f"id{count[0] - 1}")


t3k.uuid = SimpleNamespace(uuid4=uuid4, uuid5=t3k.uuid.uuid5, NAMESPACE_URL=t3k.uuid.NAMESPACE_URL)
names = {}
for rig in t3k.load_rigs():
    count[0] = 0
    path = old / f"{t3k.preset_id(rig['name'])}.t3kpreset"
    path.write_bytes(t3k.dump_preset(t3k.build_preset(rig)))
    names[path.name] = rig["name"]
(scratch / "board.json").write_text(json.dumps({"board": make.board()}))
run = subprocess.run([blood, "run", "presets.golden.main", "--", "--real", str(t3k.RIGS), str(cache), str(home), str(scratch / "board.json"), str(new)],
                     cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True)
print((run.stdout + run.stderr).strip()[-1500:])
same = [n for n in names if (new / n).exists() and (new / n).read_bytes() == (old / n).read_bytes()]
size = sum((old / n).stat().st_size for n in names)
print(f"{len(same)} of {len(names)} presets the same, {size} bytes; extra files: {len({f.name for f in new.iterdir()} - set(names))}")
for n in names:
    if n not in same:
        print("DIFFERENT", names[n])
sys.exit(len(same) != len(names))
