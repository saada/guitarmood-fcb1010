"""Everything the rig starts from, made twice from the real rigs/: by tone3000.py, qtractor_rig.py and rig-host/export.py, and
by `guitarmood rig session`. Compares every file byte for byte.

    uv run --with numpy --with alsa-midi python blood/golden/app/end_to_end.py APP SCRATCH [GUITAR]

Reads the captures in ~/.cache/tone3000-rig (through links, so nothing is written there) and the packs. It never opens
~/.config/TONE3000: TONE3000's saved state is a made-up one from pedal/golden/rig.json. Nothing is downloaded. SCRATCH holds
the owner's captures afterwards, so it stays out of the repo. In rig.qtr the three states are compared unpacked, because two
deflaters pick different matches.
"""
import base64
import json
import os
import re
import subprocess
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()
from types import SimpleNamespace

app, scratch = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
repo, real = Path(__file__).resolve().parents[3], Path.home()
if scratch.exists() and any(scratch.iterdir()):
    sys.exit(f"{scratch} isn't empty")
home, old, new = scratch / "home", scratch / "home/Music/fcb-rig", scratch / "new"
for d in (home / ".config/TONE3000/Presets", home / ".config/guitarmood/guitars", home / ".cache/tone3000-rig", old, new):
    d.mkdir(parents=True)
for f in (real / ".cache/tone3000-rig").iterdir():
    if f.is_file():
        (home / ".cache/tone3000-rig" / f.name).symlink_to(f)
if (real / "Music/fcb-rig/packs").exists():
    (old / "packs").symlink_to(real / "Music/fcb-rig/packs")
if len(sys.argv) > 3:
    (home / ".config/guitarmood/guitars/active").write_text(sys.argv[3] + "\n")
os.environ |= {"HOME": str(home), "T3K_BUILD_CACHE": "0", "RIG_REPO": str(repo), "RIG_GUITAR": "split"}
for k in ("GUITARMOOD_GUITARS", "RIG_HOST", "RIG_DOWNSHIFT", "T3K_ZC_BUFFERED", "T3K_TAIL_SWITCH"):
    os.environ.pop(k, None)
sys.path[:0] = [str(repo), str(repo / "rig-host")]
import tone3000 as t3k  # noqa: E402


def offline(*_a, **_k):
    raise SystemExit("a capture isn't in the cache, and this run downloads nothing")


t3k.urllib.request.urlopen = t3k.access_token = offline
state = base64.b64decode(next(c["saved"] for c in json.loads((repo / "blood/pedal/golden/rig.json").read_text())["states"]))
t3k.SETTINGS.write_text(f'<PROPERTIES><VALUE name="filterState" val="{t3k.juce_b64encode(state)}"/></PROPERTIES>')
import export  # noqa: E402
import qtractor_rig as q  # noqa: E402

count = [0]


def uuid4():
    count[0] += 1
    return SimpleNamespace(hex=f"id{count[0] - 1}")


t3k.uuid = SimpleNamespace(uuid4=uuid4, uuid5=t3k.uuid.uuid5, NAMESPACE_URL=t3k.uuid.NAMESPACE_URL)
assert str(q.SESSION_DIR).startswith(str(scratch)) and str(t3k.PRESETS).startswith(str(scratch))
for rig in t3k.load_rigs():
    count[0] = 0
    (t3k.PRESETS / f"{t3k.preset_id(rig['name'])}.t3kpreset").write_bytes(t3k.dump_preset(t3k.build_preset(rig)))
tails = q.build_tails()
q.SESSION.write_text(q.session_xml(tails, q.guitar_ports()[0]))
export.main([])

run = subprocess.run([app, "rig", "session", "--settings", t3k.SETTINGS, "--guitars", home / ".config/guitarmood/guitars", "--dir", q.SESSION_DIR, "--out", new],
                     capture_output=True, text=True)
print((run.stdout + run.stderr).strip()[-1500:])


def files(root, skip=()):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file() and not p.is_symlink() and p.relative_to(root).parts[0] not in skip}


def unpacked(xml):
    """A session's text with each packed state as what's in it."""
    big = re.compile(rb">([A-Za-z0-9+/=\s]{2000,})<")
    return big.sub(lambda m: b">" + zlib.decompress(base64.b64decode(m[1])[4:]).hex().encode() + b"<", xml)


want = files(old, ("packs",)) | {f"Presets/{p.name}": p.read_bytes() for p in t3k.PRESETS.glob("*.t3kpreset")}
got = files(new)
for d in (want, got):
    if "rig.qtr" in d:
        d["rig.qtr"] = unpacked(d["rig.qtr"])
bad = sorted(k for k in want.keys() | got.keys() if want.get(k) != got.get(k))
for k in bad[:12]:
    a, b = want.get(k), got.get(k)
    if a is None or b is None:
        print(k, "only in", "Blood" if a is None else "Python")
        continue
    at = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    print(f"{k} differs at byte {at} of {len(a)}/{len(b)}\n  python {a[max(0, at - 60):at + 80]}\n  blood  {b[max(0, at - 60):at + 80]}")
said = subprocess.run([app, "rig", "layout"], capture_output=True, text=True)
rows = subprocess.run([sys.executable, repo / "rig.py", "layout"], capture_output=True, text=True)
if not rows.stdout or said.stdout != rows.stdout:
    bad.append("layout")
    at = next((i for i, (x, y) in enumerate(zip(rows.stdout, said.stdout)) if x != y), 0)
    print(f"rig layout differs at {at}\n  python {rows.stdout[max(0, at - 80):at + 120]}\n  blood  {said.stdout[max(0, at - 80):at + 120]}\n{said.stderr[-400:]}{rows.stderr[-400:]}")
print(f"rig layout: {len(rows.stdout)} characters")
print(f"{len(want)} files, {sum(map(len, want.values()))} bytes, {len(bad)} wrong")
sys.exit(1 if bad else 0)
