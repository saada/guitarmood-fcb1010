"""rigsim.py next to the port: the same commands with a made-up plugin in both, and everything they say, keep and write compared.

    HOME=SCRATCH/home python blood/golden/presets/sim.py SCRATCH PROGRAM CACHE PACKS [match|jobs ...]

PROGRAM is `blood build presets.sim.main -o PROGRAM`; CACHE and PACKS as cli.py. TONE3000 never runs: the stand-in's sound depends on
every byte of the state it is given, so a wrong state sounds wrong. The guitar is noise. Set before the first run: every word,
file name and rounded result must be equal; only the times (t_*, wall) are left out, and a WAV's samples may differ by one
32-bit float step at full scale (1.2e-7), because both FFTs round differently before the last cut to 32 bits.
"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

scratch, program, cache, packs = (Path(p).resolve() for p in sys.argv[1:5])
parts = sys.argv[5:] or ["match", "jobs"]
home, top = Path.home(), Path(__file__).resolve().parents[3]
assert home.is_relative_to(scratch), "HOME must be inside SCRATCH"
work = scratch / "sim"
shutil.rmtree(work, ignore_errors=True)
work.mkdir(parents=True)

PLUGIN = '''
import sys, zlib
import numpy as np
def sound(state, x):
    """The stand-in amp: its gain, bend and delay come from the state's bytes. x is float32."""
    c = zlib.crc32(state)
    g, bend, late = 0.2 + (c & 1023) / 700, 1 + (c >> 10 & 255) / 64, (c >> 18) % 90
    l = np.tanh(x.astype(np.float64) * g * bend) * 0.8
    r = np.concatenate([np.zeros(late), l])[:len(l)] * (0.5 + (c >> 25) / 200)
    return np.stack([l, r]).astype(np.float32)
'''
(work / "standin.py").write_text(PLUGIN)
(work / "host.py").write_text(f"#!{sys.executable}\n" + '''
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from standin import np, sound
state, src, out, blocks, settle, wait = sys.argv[1:]
data = open(state, "rb").read()
if b"Fails" in data:
    sys.exit("no such plugin")
sound(data, np.fromfile(src, "<f4")).T.astype("<f4").tofile(out)
print(json.dumps({"loaded": True, "load_errors": []}))
''')
(work / "host.py").chmod(0o755)
(work / "driver.py").write_text('''
import os, struct, sys
from pathlib import Path
from types import SimpleNamespace
sys.path[:0] = [sys.argv.pop(1), os.path.dirname(os.path.abspath(__file__))]
import rigsim as rs
from standin import np, sound
t = rs.t3k
t.build_block = rs._build_block  # its block cache names a block twice, which a count of names would show
count, build = [0], t.build_preset_and_tails
def uuid4():
    count[0] += 1
    return SimpleNamespace(hex=f"id{count[0] - 1}")
def counted(rig):
    count[0] = 0
    return build(rig)
t.uuid = SimpleNamespace(uuid4=uuid4, uuid5=t.uuid.uuid5, NAMESPACE_URL=t.uuid.NAMESPACE_URL)
t.build_preset_and_tails = counted
def offline(*a, **k):
    raise SystemExit("not in the cache, and this run downloads nothing")
t.urllib.request.urlopen = t.access_token = offline
TRAILER = b"JUCEPrivateData" + bytes(9)
class Plugin:
    state = b""
    def __init__(self):
        xml = "<VST3PluginState><IComponent>" + t.juce_b64encode(b"VC2x"[:0] + t.dump_t3kb(t.Node("empty")) + TRAILER) + "</IComponent></VST3PluginState>"
        self.raw = b"VC2!" + struct.pack("<I", len(xml)) + xml.encode()
    @property
    def raw_state(self):
        return self.raw
    @raw_state.setter
    def raw_state(self, b):
        assert b[:4] == b"VC2!" and struct.unpack("<I", b[4:8])[0] == len(b) - 8
        comp = t.juce_b64decode(b[8:].decode().split("<IComponent>")[1].split("</IComponent>")[0])
        assert comp.endswith(TRAILER)
        self.state = comp[:-len(TRAILER)]
        log = Path(os.environ["HOME"]) / ".config/TONE3000/TONE3000.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a") as f:
            f.write("[x] NAM model prepared\\\\n" * 40)
    def process(self, x, rate, buffer_size, reset):
        return sound(self.state, x[0])
sys.modules["pedalboard"] = SimpleNamespace(load_plugin=lambda path: Plugin())
rs.main(sys.argv[1:])
'''.replace("\\\\n", "\\n"))

repo = work / "repo"
repo.mkdir()
for f in top.glob("*.py"):
    shutil.copy(f, repo)
shutil.copytree(top / "lib", repo / "lib", ignore=shutil.ignore_patterns("__pycache__"))
shutil.copytree(top / "rigs", repo / "rigs", ignore=shutil.ignore_patterns(".tune-history"))
(repo / "rig-host/src/fx").mkdir(parents=True)
shutil.copy(top / "rig-host/src/fx/params.rs", repo / "rig-host/src/fx")


def git(*args):
    subprocess.run(["git", "-C", repo, "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false", *args], check=True, capture_output=True)


git("init", "-q")
git("add", "-A")
git("commit", "-qm", "x")

sys.path.insert(0, str(top))
import tone3000 as t  # noqa: E402

at = work / "home"
(at / ".cache").mkdir(parents=True)
(at / ".cache/tone3000-rig").symlink_to(cache)
(at / "Music/fcb-rig").mkdir(parents=True)
(at / "Music/fcb-rig/packs").symlink_to(packs)
(at / ".config/TONE3000").mkdir(parents=True)
state = t.Node("TONE3000").set("inputMode", "left")
state.children = [t.Node("ChainSnapshot"), t.Node("PARAMETERS", children=[t.Node("PARAM").set("id", k).set("value", 0.125)
                  for k in ("inputCalibrationLevel", "gateThreshold", "toneMid", "outputLevel")]), t.Node("MidiMappings")]
(at / ".config/TONE3000/TONE3000.settings").write_text('<PROPERTIES>\n  <VALUE name="session" val="made-up"/>\n  <VALUE name="filterState" val="'
                                                       + html.escape(t.juce_b64encode(t.dump_t3kb(state)), quote=True) + '"/>\n</PROPERTIES>\n')
so = at / ".vst3/TONE3000.vst3/Contents/x86_64-linux/TONE3000.so"
so.parent.mkdir(parents=True)
so.write_text("made up")
rng = np.random.default_rng(5)
n = 48000 * 15
x = rng.standard_normal(n) * np.exp(-(np.arange(n) % 14400) / 5000) * 0.2
data = np.stack([x, -x], 1).astype("<f4").tobytes()  # two channels: only the first is the guitar
hdr = b"RIFF" + (36 + len(data)).to_bytes(4, "little") + b"WAVEfmt " + b"".join(v.to_bytes(w, "little") for v, w in ((16, 4), (3, 2), (2, 2), (48000, 4), (384000, 4), (8, 2), (32, 2)))
(at / "Music/fcb-rig/di-ref.wav").write_bytes(hdr + b"data" + len(data).to_bytes(4, "little") + data)

wrong = checks = 0
jobs = 3  # the port's; the last comparison is with 1


def same(what, a, b):
    global wrong, checks
    checks += 1
    if a != b:
        wrong += 1
        print("DIFFERENT", what, "\n  old:", str(a)[:900], "\n  new:", str(b)[:900])


def go(side, args, env=()):
    e = os.environ | {"HOME": str(at), "RIG_REPO": str(repo), "RIGSIM_CACHE": str(work / side), "T3K_BUILD_CACHE": "0", "RIG_DOWNSHIFT": "rigd",
                      "RIGSIM_HOST": str(work / "host.py")} | dict(env)
    cmd = [sys.executable, work / "driver.py", repo, *args, "--jobs", "2"] if side == "old" else [program, *args, "--jobs", str(jobs), "--count-ids"]
    r = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, env=e)
    clean = lambda s: re.sub(r"sheet(-\d+)?\.csv", "SHEET", re.sub(r"in [\d.]+ s wall.*", "in TIME", s))
    return r.returncode, clean(r.stdout), clean(r.stderr)


def kept(side):
    """Every result by its name, without the times."""
    out = {f"results/{f.name}": json.loads(f.read_text()) for f in (work / side / "results").glob("*.json")}
    out |= {f.name: json.loads(f.read_text()) for f in (work / side).glob("last-*.json")}
    bare = lambda d: [(k, bare(v) if isinstance(v, dict) else v) for k, v in d.items() if not k.startswith("t_")]
    return {k: bare(v) for k, v in out.items()}


def both(what, args, env=(), crash=False):
    a, b = go("old", args, env), go("new", args, env)
    if "Traceback" in a[2]:
        print("the old one crashes on", what, "|", a[2].strip().splitlines()[-1][:160], "| new:", b[2].strip()[:160])
        same((what, "crash"), True, crash)
        a, b = a[:2], b[:2]
    same(what, a, b)
    x, y = kept("old"), kept("new")
    same((what, "cache"), sorted(x), sorted(y))
    for k in x.keys() & y.keys():
        same((what, k), x[k], y[k])
    return b


waves, far = {}, 0.0
if "match" in parts:
    sheet = repo / "rigs/tone.csv"
    print(both("one of each kind", ["0", "1", "harmony", "acoustic", "--volume"])[1])
    both("from the cache", ["0", "1", "harmony", "acoustic"])
    both("a tag, a stem, a part of a name", ["@clean", "10-nirvana", "Rain", "--before", "none"])
    both("a file, a kind with an s", ["rigs/11-djent.json", "@acoustics", "--before", "worktree"])
    both("nothing matches", ["nobody"])
    both("no tune to undo", ["0", "--before", "undo"])
    both("no such revision", ["0", "--before", "nowhere"])
    was = sheet.read_text()
    rows = was.splitlines()
    head = rows[0].split(",")
    star = next(i for i, r in enumerate(rows) if r.startswith("*,"))
    cells = rows[star].split(",")
    cells[head.index("mid")], cells[head.index("eq_3k5")], cells[head.index("gate_db")], cells[head.index("pitch_st")] = "7", "2.5", "-41", "-2"
    rows[star] = ",".join(cells)
    (work / "other.csv").write_text("\n".join(rows) + "\n")
    both("a sheet to try", ["0", "djent", "--sheet", str(work / "other.csv")])
    (work / "bad.csv").write_text(was.replace("\n*,", "\nnobody,,x\n*,", 1))
    both("a sheet with a mistake", ["0", "--sheet", str(work / "bad.csv")])
    sheet.write_text("\n".join(rows) + "\n")
    print(both("after a change, against HEAD", ["@80s", "0", "--before", "auto"])[1])
    (repo / "rigs/.tune-history").write_text(json.dumps([{"target": "@x", "word": "warmer", "times": 2, "csv": was.replace("\n*,", "\n*,", 1)}]))
    both("against the last tune", ["0", "1"])
    both("against the last run", ["0", "1", "12", "--before", "last"])
    both("the whole take", ["0", "--exact", "--before", "none", "--volume", "--csv", str(work / "out.csv")])
    a, b = [], []
    for side, into in (("old", a), ("new", b)):
        go(side, ["0", "1", "--before", "none", "--volume", "--csv", str(work / f"{side}.csv"), "--wav", str(work / f"{side}-wav")])
        lines = [r.split(",") for r in (work / f"{side}.csv").read_text().splitlines()]
        drop = [i for i, h in enumerate(lines[0]) if h.startswith("t_")]
        into += [[c for i, c in enumerate(r) if i not in drop] for r in lines]
    same("--csv", a, b)
    waves = {side: {f.name: f.read_bytes() for f in (work / f"{side}-wav").iterdir()} for side in ("old", "new")}
    same("--wav names and headers", {k: (len(v), v[:44]) for k, v in sorted(waves["old"].items())}, {k: (len(v), v[:44]) for k, v in sorted(waves["new"].items())})
    far = max(float(np.abs(np.frombuffer(v[44:], "<f4") - np.frombuffer(waves["new"].get(k, v[:44] + bytes(len(v) - 44))[44:], "<f4")).max()) for k, v in waves["old"].items())
    same("--wav samples", True, far <= 1.2e-7)
    both("other builds, other sounds", ["0", "comfortably-numb"], {"T3K_DAW_TAILS": "0", "RIG_DOWNSHIFT": "tone3000"})
    sheet.write_text(was.replace("\n*,", "\nnobody,,x\n*,", 1))
    both("a bad cell", ["0"])
    sheet.write_text(was)
if "jobs" in parts:
    # how many at once changes nothing
    for jobs, side in ((1, "one"), (4, "four")):
        said = go("new", ["@clean", "0", "10", "11", "38", "--before", "none", "--volume"], {"RIGSIM_CACHE": str(work / side)})
        same(("jobs", jobs), said[0], 0)
        waves[side] = said[1]
    same("four at once, words", waves["one"], waves["four"])
    same("four at once, results", kept("one"), kept("four"))
    jobs = 3
    # no DI: the made-up riff, sample for sample
    both("no DI", ["0", "--before", "none", "--di", str(work / "none.wav")])
    riff = [(work / s / "synth-di-v1.f32").read_bytes() for s in ("old", "new")]
    same("the riff's bytes", (len(riff[0]), riff[0] == riff[1]), (2880000, True))
    both("the riff, kept", ["1", "--before", "none", "--di", str(work / "none.wav")])
    go("new", ["0", "--before", "none"])  # kept from before they play
    # the owner is playing: nothing new is rendered, and what is kept still shows
    tools = work / "tools"
    tools.mkdir()
    (tools / "pgrep").write_text("#!/bin/sh\necho 12 rigd run /x/config.json\n")
    (tools / "pgrep").chmod(0o755)
    busy = {"PATH": f"{tools}:{os.environ['PATH']}", "RIG_BUSY_OK": ""}
    said = go("new", ["0", "--no-cache", "--before", "none"], busy)
    same("refused beside the rig", (said[0], "the rig is running" in said[2]), (1, True))
    said = go("new", ["0", "--before", "none"], busy)
    same("the cache beside the rig", (said[0], " 0 rendered" in said[1]), (0, True))
    go("old", ["0", "1", "@clean", "--before", "none"])
    # what one program rendered, the other finds
    shutil.rmtree(work / "new")
    shutil.copytree(work / "old", work / "new")
    said = go("new", ["0", "1", "@clean", "--before", "none"], {"RIGSIM_HOST": ""})
    same("rigsim.py's renders found, with no host", (said[0], " 0 rendered" in said[1]), (0, True))
    said = go("new", ["0", "--no-cache"], {"RIGSIM_HOST": ""})
    same("no host", (said[0], "RIGSIM_HOST" in said[2]), (2, True))
    said = go("new", ["0", "--no-cache", "--before", "none"], {"RIGSIM_HOST": "/bin/false"})
    same("a host that fails", (said[0], "ERROR the host gave no sound" in said[1]), (0, True))
    same("no files left behind", [f.name for f in (work / "new").glob("host-*")], [])
print(f"largest difference between WAV samples: {far:.2g}")
print(f"{checks} checks, {wrong} wrong; {len(kept('old'))} files in the cache")
sys.exit(1 if wrong else 0)
