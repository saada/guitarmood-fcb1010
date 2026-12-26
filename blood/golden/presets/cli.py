"""The command line next to the old programs: the same commands in two scratch repos, and everything they say and write compared.

    HOME=SCRATCH/home python blood/golden/presets/cli.py SCRATCH PROGRAM CACHE PACKS [build|words|live|configure|crash|time ...]

PROGRAM is `blood build presets.cli.main -o PROGRAM`; CACHE is the folder of captures already downloaded and PACKS the local
packs, both only read, through links. Nothing is downloaded. "live" and "configure" write the live folders of
two made-up homes; "configure" finds only made-up aconnect, pw-dump, wpctl, amixer and pgrep on its PATH. SCRATCH holds the owner's captures afterwards, so it stays out of the
repo. Block ids, random in the app, are counted on both sides.
"""
import csv
import difflib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

DRIVER = '''
import sys
from types import SimpleNamespace
sys.path.insert(0, sys.argv.pop(1))
import tone3000 as t
import knobs
def offline(*a, **k):
    raise SystemExit("not in the cache, and this run downloads nothing")
t.urllib.request.urlopen = t.access_token = offline
count, build = [0], t.build_preset
def uuid4():
    count[0] += 1
    return SimpleNamespace(hex=f"id{count[0] - 1}")
def counted(rig):
    count[0] = 0
    return build(rig)
t.uuid = SimpleNamespace(uuid4=uuid4, uuid5=t.uuid.uuid5, NAMESPACE_URL=t.uuid.NAMESPACE_URL)
t.build_preset = counted
cmd, args = sys.argv[1], [a for a in sys.argv[2:] if a != "--count-ids"]
if cmd == "build" and not args:
    t.refuse_live("build")
    t.build()
elif cmd == "build":
    t.write_midi_map = lambda: None
    t.refuse_live("build")
    t.PRESETS = t.Path(args[1])
    t.PRESETS.mkdir(parents=True, exist_ok=True)
    t.build()
elif cmd == "configure":
    t.refuse_live("configure")
    t.configure()
elif cmd == "knobs":
    sys.argv[1:] = args
    sys.exit(knobs.main(args) if knobs.main.__code__.co_argcount else knobs.main())
else:
    {"check": lambda: t.cli_check(args), "docs": lambda: t.cli_docs(args), "csv": lambda: t.cli_csv(args),
     "map": t.show_map, "tune": lambda: t.cli_tune(args)}.get(cmd, lambda: sys.exit(t.__doc__))()
'''
scratch, program, cache, packs = (Path(p).resolve() for p in sys.argv[1:5])
parts = sys.argv[5:] or ["build", "words", "live", "configure", "crash", "time"]
home, top = Path.home(), Path(__file__).resolve().parents[3]
assert home.is_relative_to(scratch), "HOME must be inside SCRATCH"
wrong = checks = 0


def git(repo, *args):
    subprocess.run(["git", "-C", repo, "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false", *args],
                   check=True, capture_output=True)


def fresh():
    """Two repos with this one's programs and presets, committed."""
    for side in ("old", "new"):
        repo = scratch / "repos" / side
        shutil.rmtree(repo, ignore_errors=True)
        repo.mkdir(parents=True)
        for f in top.glob("*.py"):
            shutil.copy(f, repo)
        shutil.copytree(top / "lib", repo / "lib", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(top / "rigs", repo / "rigs", ignore=shutil.ignore_patterns(".tune-history"))
        (repo / "rig-host/src/fx").mkdir(parents=True)
        shutil.copy(top / "rig-host/src/fx/params.rs", repo / "rig-host/src/fx")  # fx.py reads its table
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "x")


def go(side, args, env=(), limit=None):
    repo = scratch / "repos" / side
    if side == "old":
        cmd = [sys.executable, scratch / "driver.py", repo, *args]
    else:
        cmd = [program, *args]
    if limit:
        cmd = ["prlimit", f"--fsize={limit}", *cmd]
    r = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, env=os.environ | {"RIG_REPO": str(repo), "T3K_BUILD_CACHE": "0"} | dict(env))
    return r.returncode, r.stdout.replace(str(repo), "REPO"), r.stderr.replace(str(repo), "REPO")


def files(side):
    rigs = scratch / "repos" / side / "rigs"
    return {f.name: f.read_bytes() for f in rigs.iterdir() if f.is_file()}


def same(what, a, b):
    global wrong, checks
    checks += 1
    if a != b:
        wrong += 1
        print("DIFFERENT", what)
        if isinstance(a, tuple):
            for x, y in zip(a, b):
                if x != y:
                    lines = list(difflib.unified_diff(str(x).splitlines(), str(y).splitlines(), "old", "new", lineterm="", n=0))
                    print("\n".join("  " + line[:300] for line in lines[:12]))


def both(args, env=()):
    a, b = go("old", args, env), go("new", args, env)
    if "Traceback" in a[2]:  # Python's own crash text isn't the program's: the code still has to match
        print("the old one crashes on", args, a[2].strip().splitlines()[-1], "| new:", b[2].strip()[-200:])
        a, b = (a[0], a[1], ""), (b[0], b[1], "")
    same(args, a, b)
    x, y = files("old"), files("new")
    same((args, "files"), {n for n in x if x[n] != y.get(n)} | (set(y) - set(x)), set())
    return b


def tuning(st):
    for side in ("old", "new"):
        path = scratch / "repos" / side / "rigs/tone.csv"
        rows = list(csv.reader(path.read_text().splitlines()))
        row = next(r for r in rows if r[0] == "*")
        row[rows[0].index("pitch_st")] = str(st)
        with path.open("w") as f:
            csv.writer(f, lineterminator="\n").writerows(rows)


def folder(d):
    return {f.name: f.read_bytes() for f in d.iterdir()}


def build(name, env):
    out = {}
    for side in ("old", "new"):
        d = scratch / "built" / side
        shutil.rmtree(d, ignore_errors=True)
        said = go(side, ["build", "--to", str(d), "--count-ids"], env)
        out[side] = said, folder(d)
    (a, x), (b, y) = out["old"], out["new"]
    same((name, "output"), a, b)
    equal = [n for n in x if x[n] == y.get(n)]
    same((name, "files"), sorted(x), sorted(equal))
    print(f"{name}: {sum(n != 'order.json' for n in equal)} of {len(x) - 1} presets the same, {sum(map(len, x.values()))} bytes, exit {a[0]}/{b[0]}", flush=True)
    return x, y


scratch.mkdir(exist_ok=True)
(scratch / "driver.py").write_text(DRIVER)
(home / ".cache/tone3000-rig").mkdir(parents=True, exist_ok=True)
for f in cache.iterdir():
    at = home / ".cache/tone3000-rig" / f.name
    if f.is_file() and not at.is_symlink() and not at.exists():
        at.symlink_to(f)
(home / "Music/fcb-rig").mkdir(parents=True, exist_ok=True)
if not (home / "Music/fcb-rig/packs").exists():
    (home / "Music/fcb-rig/packs").symlink_to(packs)

if "build" in parts:
    fresh()
    built = {}
    for st in (-4, 0, 2):
        tuning(st)
        built[st] = build(f"rigd, TUNING {st}", {"RIG_DOWNSHIFT": "rigd"})
    for i, side in enumerate(("old", "new")):
        same(f"{side}: -4 and 0", built[-4][i], built[0][i])
        print(f"{side}: TUNING -4 and 0 the same files: {built[-4][i] == built[0][i]}; 0 and 2 the same: {built[0][i] == built[2][i]}")

if "words" in parts:
    fresh()
    env = {"RIG_DOWNSHIFT": "rigd"}
    stem = sorted(p.stem for p in (top / "rigs").glob("*.json"))
    a, b = stem[0], stem[7]
    for args in (["docs"], ["csv"], ["map"], ["check"], ["nonsense"], ["check", f"rigs/{a}.json"],
                 ["tune"], ["tune", "@clean"], ["tune", "@clean", "sparkly-nonsense"], ["tune", "nobody", "fatter"], ["tune", "--undo"],
                 ["tune", "@clean", "fatter", "--no-sim"], ["tune", a, "brighter", "x2", "--no-sim"], ["tune", "*", "warmer", "--no-sim"],
                 ["tune", "@clean", "drier", "--no-sim"], ["tune", b, "more", "gain", "--no-sim"],
                 ["knobs", a], ["tune", "--undo", "--no-sim"], ["tune", "--undo", "--no-sim"],
                 ["knobs"], ["knobs", "--list"], ["knobs", "nobody"], ["knobs", a, "nonsense=2"], ["knobs", a, "delay.time=x"], ["knobs", a, "delay.time"],
                 ["knobs", a, "delay.db=-12.34", "hicut.freq=99999"], ["knobs", a], ["knobs", a, "lead.db=4", "lead.db=5"], ["knobs", b, "delay.db=-12", "hicut.freq=6000"],
                 ["knobs", b], ["knobs", b, "--reset", "nonsense"], ["knobs", a, "--reset", "delay.db"], ["knobs", a, "--reset", "delay.db"],
                 ["knobs", a, "--reset"], ["knobs", b, "--reset"]):
        both(args, env)
    for args in (["build", "--to", str(scratch / "no")], ["tune", "@clean", "fatter", "--apply"]):
        both(args, env | {"TONE3000_NO_LIVE": "1"})
    for side in ("old", "new"):  # a sheet with mistakes, then no git
        path = scratch / "repos" / side / "rigs/tone.csv"
        path.write_text(path.read_text() + "nobody,,abc\n")
    both(["check"], env)
    both(["knobs", a, "delay.db=-3"], env)
    for side in ("old", "new"):
        path = scratch / "repos" / side / "rigs/tone.csv"
        path.write_text(path.read_text().replace("nobody,,abc\n", ""))
        shutil.rmtree(scratch / "repos" / side / ".git")
    both(["knobs", a], env)
    both(["knobs", a, "--reset"], env)
    print("commands done", flush=True)

def made_up_home(side):
    """A home with a TONE3000 that has run once: its settings, two factory presets, and a rig preset saved again in the app."""
    sys.path.insert(0, str(top))
    import html
    import tone3000 as t
    at = scratch / "homes" / side
    shutil.rmtree(at, ignore_errors=True)
    (at / ".cache").mkdir(parents=True)
    (at / ".cache/tone3000-rig").symlink_to(home / ".cache/tone3000-rig")
    (at / "Music").symlink_to(home / "Music")
    folder = at / ".config/TONE3000"
    (folder / "Presets/Factory").mkdir(parents=True)
    state = t.Node("TONE3000").set("inputMode", "left").set("gain", 0.5).set("blob", bytes(range(200)))
    state.children = [t.Node("PARAMETERS", children=[t.Node("PARAM").set("id", "osEnabled").set("value", 1.0)]),
                      t.Node("MidiMappings", children=[t.Node("Mapping").set("targetId", "old").set("number", 9)]).set("channel", 3)]
    saved = html.escape(t.juce_b64encode(t.dump_t3kb(state)), quote=True)
    (folder / "TONE3000.settings").write_text(f'<?xml version="1.0"?>\n<PROPERTIES>\n  <VALUE name="session" val="made-up &amp; private é"/>\n'
                                              f'  <VALUE name="filterState" val="{saved}"/>\n  <VALUE name="last" val="1"/>\n</PROPERTIES>\n')
    for name, id_ in (("Factory/b", "fb"), ("Factory/a", "fa")):
        (folder / f"Presets/{name}.t3kpreset").write_bytes(t.dump_preset(t.Node("T3KPreset").set("id", id_).set("name", name)))
    twin = t.preset_id(t.load_rigs()[3]["name"])
    (folder / "Presets/My copy.t3kpreset").write_bytes(t.dump_preset(t.Node("T3KPreset").set("id", twin).set("name", "x")))
    (folder / "Presets/mine.t3kpreset").write_bytes(t.dump_preset(t.Node("T3KPreset").set("id", "mine").set("name", "Mine")))
    (folder / "Presets/order.json").write_text('["user:mine", "factory:fb", "user:mine", "user:gone"]')
    return at


def tree(at):
    return {str(f.relative_to(at)): f.read_bytes() for f in sorted((at / ".config").rglob("*")) if f.is_file()}


if "live" in parts:
    fresh()
    homes = {side: made_up_home(side) for side in ("old", "new")}
    start = tree(homes["new"])
    stem = min(p.stem for p in (top / "rigs").glob("*.json"))
    (homes["new"] / ".config/TONE3000/Presets/.x.t3kpreset.blood-tmp-999999999-1").write_text("left by a crash")

    def pair(what, args, env=()):
        got = [go(side, args, {"HOME": str(homes[side]), "RIG_DOWNSHIFT": "rigd"} | dict(env)) for side in ("old", "new")]
        if "Traceback" in got[0][2]:
            print("the old one crashes on", what, "|", got[0][2].strip().splitlines()[-1][:200], "| new:", got[1][2].strip()[:200])
            same((what, "last words"), got[1][2].strip()[-300:], got[0][2].strip()[-len(got[1][2].strip()):][-300:])
            got = [(*r[:2], "") for r in got]
        same(what, *got)
        a, b = tree(homes["old"]), tree(homes["new"])
        same((what, "live files"), {n for n in a.keys() | b.keys() if a.get(n) != b.get(n)}, set())
        a, b = files("old"), files("new")
        same((what, "rigs"), {n for n in a.keys() | b.keys() if a.get(n) != b.get(n)}, set())
        return got[1]

    pair("tune --apply before a build", ["tune", "@clean", "warmer", "--apply", "--no-sim", "--count-ids"])
    print(pair("build", ["build", "--count-ids"])[1].strip()[-140:])
    end = tree(homes["new"])
    print("live files:", len(start), "then", len(end), "| the settings changed:", start[".config/TONE3000/TONE3000.settings"] != end[".config/TONE3000/TONE3000.settings"])
    pair("build again", ["build", "--count-ids"])
    was = tree(homes["new"])
    print(pair("tune --apply", ["tune", "@clean", "fatter", "--apply", "--no-sim", "--count-ids"])[1].strip()[-120:])
    now = tree(homes["new"])
    print("presets that tune --apply changed:", sum(was[n] != now[n] for n in now))
    pair("undo --apply", ["tune", "--undo", "--apply", "--no-sim", "--count-ids"])
    same("undo puts them back", tree(homes["new"]), was)
    for args in (["build", "--count-ids"], ["tune", "@clean", "fatter", "--apply", "--no-sim"]):
        pair((args, "refused"), args, {"TONE3000_NO_LIVE": "1"})
    pair("csv --init refused", ["csv", "--init"])
    pair("csv --init --force", ["csv", "--init", "--force"])
    for side in ("old", "new"):
        (scratch / "repos" / side / "rigs/tone.csv").unlink()
    print(pair("csv --init", ["csv", "--init"])[1].strip()[-100:])
    print("what csv --init writes loads:", pair("csv of the new sheet", ["csv"])[0] == 0)
    for side in ("old", "new"):
        shutil.copy(top / "rigs/tone.csv", scratch / "repos" / side / "rigs")
    for side in ("old", "new"):  # a home where TONE3000 never ran
        shutil.rmtree(homes[side] / ".config/TONE3000/Presets/Factory")
        (homes[side] / ".config/TONE3000/TONE3000.settings").write_text("<PROPERTIES/>")
    pair("build with no saved state", ["build", "--count-ids"])
    shutil.rmtree(scratch / "homes")

if "configure" in parts:
    import html
    fresh()
    sys.path.insert(0, str(top))
    import tone3000 as t
    homes = {side: made_up_home(side) for side in ("old", "new")}
    CABLE = "client 0: 'System' [type=kernel]\n    0 'Timer           '\nclient 24: 'USB Midi' [type=kernel,card=2]\n    0 'USB Midi MIDI 10'\n    1 'USB Midi MIDI 1 '\n\tConnecting To: 128:0\n"
    node = lambda i, kind, name: {"id": i, "info": {"props": {"media.class": kind, "node.name": name}}}
    SINK = [{"id": 1}, {"id": 2, "info": None}, {"id": 3, "info": {}}, node(4, "Audio/Source", "alsa.Scarlett_2i2_USB"), node(5, "Audio/Sink", None),
            node(61, "Audio/Sink", "alsa_output.usb-Scarlett_2i2_USB-00"), node(62, "Audio/Sink", "Scarlett_2i2 again")]
    ids = ("calibrateInput", "inputCalibrationLevel", "osEnabled", "osFactor", "gateHold")
    state = t.Node("TONE3000").set("inputMode", "stereo").set("blob", bytes(range(256)))
    state.children = [t.Node("PARAMETERS", children=[t.Node("PARAM").set("id", k).set("value", 0.25) for k in ids]), t.Node("MidiMappings")]
    saved = f'  <VALUE name="filterState" val="{html.escape(t.juce_b64encode(t.dump_t3kb(state)), quote=True)}"/>\n'
    secret = '  <VALUE name="session" val="made-up &amp; private é"/>\n'
    short, long = '  <VALUE name="audioSetup" val="&lt;OLD/&gt;"/>\n', '  <VALUE name="audioSetup">\n    <DEVICESETUP deviceType="ALSA"/>\n  </VALUE>\n'
    app = "[Desktop Entry]\nName=TONE3000\nExec={}/opt/TONE3000 %u\nTryExec=/opt/TONE3000\n"
    cases = {
        "everything there": (short + secret + saved, CABLE, SINK, app.format("env PIPEWIRE_QUANTUM=128/48000 "), 0),
        "nothing plugged in": (secret + saved, "", [], None, 0),
        "JUCE's long form, twice": (long + saved + short, CABLE.replace(" MIDI 1 '", " MIDI 1'"), SINK[:5], app.format(""), 1),
        "half an entry": ('  <VALUE name="audioSetup" />\n  <VALUE name="audioSetup" val="x" />\n' + saved, CABLE, SINK[-1:], app.format("env  A=1 ") + "Exec=env\nExec=env A=1\nExec=", 0),
        "no saved state": (short + secret, CABLE, SINK, app.format(""), 0),
        "TONE3000 running": (short + saved, CABLE, SINK, app.format(""), 0),
        "refused": (short + saved, CABLE, SINK, app.format(""), 0),
    }
    for what, (body, midi, dump, desktop, code) in cases.items():
        said = {}
        for side, at in homes.items():
            tools = at / "tools"
            shutil.rmtree(tools, ignore_errors=True)
            shutil.rmtree(at / ".local", ignore_errors=True)
            tools.mkdir()
            (at / "midi").write_text(midi)
            (at / "dump").write_text(json.dumps(dump))
            for name, does in (("aconnect", f'cat "{at}/midi"'), ("pw-dump", f'cat "{at}/dump"'), ("wpctl", "echo wpctl speaks"), ("amixer", f"exit {code}"),
                               ("pgrep", "echo 123" if what == "TONE3000 running" else "exit 1")):
                (tools / name).write_text(f'#!/bin/sh\necho {name} "$@" >> "{at}/asked"\n{does}\n')
                (tools / name).chmod(0o755)
            (at / "asked").write_text("")
            folder = at / ".config/TONE3000"
            (folder / "preferences.settings").unlink(missing_ok=True)
            (folder / "TONE3000.settings").write_text(f'<?xml version="1.0"?>\n<PROPERTIES>\n{body}</PROPERTIES>\n')
            (folder / "TONE3000.settings").chmod(0o600)
            if desktop is not None:
                (at / ".local/share/applications").mkdir(parents=True)
                (at / ".local/share/applications/tone3000.desktop").write_text(desktop)
            env = {"HOME": str(at), "PATH": f"{tools}:/usr/bin:/bin"} | ({"TONE3000_NO_LIVE": "1"} if what == "refused" else {})
            said[side] = go(side, ["configure"], env)
            # wpctl's own words come before Python's, which wait in a buffer
            said[side] = (said[side][0], sorted(said[side][1].splitlines()), said[side][2], (at / "asked").read_text(), tree(at),
                          desktop and (at / ".local/share/applications/tone3000.desktop").read_text(), oct((folder / "TONE3000.settings").stat().st_mode))
        same(("configure", what), said["old"], said["new"])
        assert (said["old"][0] == 0) == (what not in ("no saved state", "TONE3000 running", "refused")), said["old"][:3]
    print("configure:", len(cases), "cases")


if "crash" in parts:
    a = min(p.stem for p in (top / "rigs").glob("*.json"))
    for args, name, limit in ((["tune", "@clean", "fatter", "--no-sim"], "tone.csv", 2048), (["knobs", a, "delay.db=-12"], "tone.csv", 2048), (["docs"], "RIGS.md", 65536)):
        for side in ("old", "new"):
            fresh()
            if name == "RIGS.md":
                (scratch / "repos" / side / "rigs/RIGS.md").write_text("as it was\n")
            before = files(side)[name]
            code = go(side, args, limit=limit)[0]
            whole = files(side)[name] == before
            print(f"stopped at byte {limit} of {name} ({args[0]}), {side}: exit {code}, the file is {'whole' if whole else 'BROKEN'}")
            left = sorted(set(files(side)) - set(files("old" if side == "new" else "new")) - {".tune-history"})
            if left:
                print("  left behind:", left)
            if side == "new":
                same((args, "crash"), (code != 0, whole), (True, True))
                go(side, ["csv"])
                same((args, "the next start clears up"), [n for n in files(side) if "blood-tmp" in n], [])
    live = home / ".config/TONE3000/Presets"
    shutil.rmtree(live.parent, ignore_errors=True)
    said = go("new", ["build", "--to", str(live)])
    same("the live folder refused", (said[0], "refused" in said[2], live.parent.exists()), (1, True, False))
    fake = scratch / "bin"  # a pgrep that finds a running TONE3000
    fake.mkdir(exist_ok=True)
    (fake / "pgrep").write_text("#!/bin/sh\necho 1234\n")
    (fake / "pgrep").chmod(0o755)
    shutil.rmtree(scratch / "no", ignore_errors=True)
    a, b = (go(s, ["build", "--to", str(scratch / "no")], {"PATH": f"{fake}:{os.environ['PATH']}"}) for s in ("old", "new"))
    same("refused while TONE3000 runs", a, b)
    print("while TONE3000 runs, both say:", b[0], b[2].strip(), "| files written:", len(list((scratch / "no").glob("*"))) if (scratch / "no").exists() else 0)

if "time" in parts:
    fresh()
    for side, kept in (("old", "builds"), ("new", "builds-blood")):
        shutil.rmtree(home / ".cache/tone3000-rig" / kept, ignore_errors=True)
        got = []
        for turn in ("cold", "cached", "cached"):
            d = scratch / "built" / side
            shutil.rmtree(d, ignore_errors=True)
            start = time.perf_counter()
            code = go(side, ["build", "--to", str(d), "--count-ids"], {"T3K_BUILD_CACHE": "1", "RIG_DOWNSHIFT": "rigd"})[0]
            got.append((folder(d), code))
            print(f"{side} {turn}: {time.perf_counter() - start:.2f} s, exit {code}, {len(got[-1][0]) - 1} presets", flush=True)
        same(f"{side}: cached and cold", got[0], got[2])
    kept = sorted((home / ".cache/tone3000-rig/builds-blood").iterdir())
    kept[0].write_bytes(kept[0].read_bytes()[:-1000])  # torn
    kept[1].write_bytes(b"x" + kept[1].read_bytes()[1:])  # rotten
    kept[2].write_bytes(b"")
    go("new", ["build", "--to", str(d), "--count-ids"], {"T3K_BUILD_CACHE": "1", "RIG_DOWNSHIFT": "rigd"})
    same("three bad cache files are built again", folder(d), got[0][0])
    tuning(2)
    go("new", ["build", "--to", str(d), "--count-ids"], {"T3K_BUILD_CACHE": "1", "RIG_DOWNSHIFT": "rigd"})
    build("TUNING 2 after a cached 0", {"RIG_DOWNSHIFT": "rigd"})
    same("the cache knows the tuning", folder(d), folder(scratch / "built/new"))

print(f"{checks} checks, {wrong} wrong")
sys.exit(wrong != 0)
