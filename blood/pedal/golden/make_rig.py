"""Golden data for what the rig starts from: rig.json, today's DAW tails, TONE3000 states, song settings, rigd config and
the steps of `up` and `down`, for made-up presets. No command runs: each is written down instead.

    HOME=/tmp/empty python blood/pedal/golden/make_rig.py [--check]
"""
import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import sys
import types
from pathlib import Path

import make_session as ms
from make_session import R, make, q

t3k, host = q.t3k, q.rig_host
Node, HOME = t3k.Node, Path.home()
SCENES = ("heavy", "clean", "acoustic", "harmony", None)
REAL = {k: getattr(t3k, k) for k in ("load_t3kb", "dump_t3kb", "PRESETS", "SETTINGS", "juce_b64decode")}
QCOMPRESS = importlib.util.spec_from_file_location("fresh", make.HERE.parents[2] / "qtractor_rig.py")


def x_paths(text):
    return text.replace(str(HOME), "/x")


def tail_case(k):
    kernels = [[[R.uniform(-1, 1) * 10 ** R.randrange(-9, 1) for _ in range(R.randrange(1, 9))] for _ in range(2)] for _ in range(3)]
    mixes = (0.0771, 1.0, 0.0, 0.01171875, 1e-05, 0.000012345678, 0.99999951, R.random())
    stages = [{"mix": R.choice(mixes), "irs": R.choice(kernels), "labels": R.choice((["Hall"], ["Écho", "R"]))} for _ in range(4)]
    if k == 0:
        stages[0]["irs"] = [[0.001] * 1200, [0.5]]
    rigs = [{"pc": R.randrange(9), "name": f"R{n}", "scene": R.choice(SCENES), "instance": R.choice((None, None, "clean")),
             "stages": [R.choice(stages) for _ in range(R.randrange(4))]} for n in range(R.randrange(1, 9))]
    if k == 1:
        rigs = [{"pc": n, "name": "", "scene": "heavy", "instance": None, "stages": [{"mix": n / 100, "irs": [[0.5], [1.0]], "labels": ["L"]}]} for n in range(65)]
    t3k.load_rigs = lambda *_: rigs
    t3k.build_preset_and_tails = lambda rig: (None, rig["stages"])
    q.TAILS_DIR = HOME / "tails"
    q.TAILS_MAP = q.TAILS_DIR / "tails.json"
    shutil.rmtree(q.TAILS_DIR, ignore_errors=True)
    says, files = "", {}
    try:
        q.build_tails()
        files = {p.name: base64.b64encode(p.read_bytes()).decode() if p.suffix == ".wav" and p.stat().st_size < 200 else
                 hashlib.sha1(p.read_bytes()).hexdigest() if p.suffix == ".wav" else x_paths(p.read_text()) for p in sorted(q.TAILS_DIR.iterdir())}
    except SystemExit as e:
        says = str(e)
    return {"rigs": [{key: r[key] for key in ("pc", "scene", "instance", "stages")} for r in rigs], "says": says, "files": files,
            "instances": [q.instances(r) for r in rigs]}


def var(k):
    return ("int", R.randrange(-2**31, 2**31)), ("bool", R.random() < 0.5), ("double", R.uniform(-9, 9)), ("str", R.choice(("", "é\"", "x" * 200))), \
        ("int64", R.randrange(-2**62, 2**62)), ("bin", R.randbytes(R.choice((0, 5, 300)))), ("undef", None), ("void", None)


def tree(kind, ps, any_value=False):
    out = Node(kind)
    for name, value in ps:
        p = Node("PARAM").set("id", name).set("value", value)
        if any_value:
            p.props["extra"] = R.choice(var(0))
        out.children.append(p)
    return out


def state_case(k):
    names = ["inputLevel", "pitchEnabled", "pitchSemitones", "outputLevel", "gateEnabled", "bass", "new1", "new2", *t3k.GLOBAL_PARAMS]
    names = list(dict.fromkeys(names))
    some = lambda values: [(n, R.choice(values)()) for n in R.sample(names, 6)]
    chain = lambda: Node("ChainSnapshot", children=[Node("Chain", children=[Node("Block").set("type", R.choice(("ir", "nam", "insert"))) for _ in range(R.randrange(5))]) for _ in range(2)])
    parts = [Node("MidiMappings").set("x", 1), chain(), tree("PARAMETERS", some((R.random, lambda: 1, lambda: True)), True), Node("Other", props=dict(zip("abcdefgh", var(k))))]
    parts[0].children = [Node("Mapping")]
    R.shuffle(parts)
    saved = Node("STATE", children=parts).set("activePresetName", "old")
    preset = Node("T3KPreset", children=[chain(), tree("Params", some((R.random, lambda: 1, lambda: False)))]).set("id", "p").set("name", "P")
    tuned = {n: R.choice((1.0, -2.0)) for n in R.sample(["pitchEnabled", "pitchSemitones", "bass"], R.randrange(4))}
    rig = {"name": f"Rig {k}", "pc": 1, "scene": "heavy"}
    settings, folder = HOME / "settings", HOME / "presets"
    settings.write_text(f'<x name="filterState" val="{t3k.juce_b64encode(REAL["dump_t3kb"](saved))}"/>')
    folder.mkdir(exist_ok=True)
    for name, f in REAL.items():
        setattr(t3k, name, f)
    t3k.SETTINGS, t3k.PRESETS = settings, folder
    t3k.load_rigs, t3k.preset_params = lambda *_: [rig], lambda _: tuned
    path = folder / f"{t3k.preset_id(rig['name'])}.t3kpreset"
    file, has, heavy = (t3k.dump_preset if k % 2 else REAL["dump_t3kb"])(preset), k % 5 > 0, k % 3 > 0
    path.unlink(missing_ok=True)
    if has:
        path.write_bytes(file)
    got = ms.REAL_STATE(q.HEAVY_MIDI_MAP if heavy else q.TONE3000_MIDI_MAP, "heavy")
    b64 = lambda b: base64.b64encode(b).decode()
    as_list = lambda d: [{"id": n, "value": v} for n, v in d.items()]
    blocks = sum(b.get("type") == "ir" for c in preset.child("ChainSnapshot").children for b in c.children)
    return {"saved": b64(REAL["dump_t3kb"](saved)), "heavy": heavy, "preset": b64(file) if has else None, "id": t3k.preset_id(rig["name"]), "name": rig["name"],
            "tuned": as_list(tuned), "globals": as_list(t3k.GLOBAL_PARAMS), "state": b64(got), "packed": REAL_QCOMPRESS(got), "blocks": blocks}


def stale_cases():
    """check_presets_match_tails with `bad` presets that still hold one more block than the build gives them."""
    out = []
    for bad in range(7):
        rigs = [{"name": f"Rig {n}", "n": n} for n in range(8)]
        node = lambda n: Node("P", children=[Node("ChainSnapshot", children=[Node("Chain", children=[Node("B").set("type", "ir")] * n)])])
        t3k.load_rigs, t3k.build_preset, t3k.PRESETS = lambda *_: rigs, lambda r: node(1), HOME / "stale"
        shutil.rmtree(t3k.PRESETS, ignore_errors=True)
        t3k.PRESETS.mkdir()
        for r in rigs[:7]:  # the last has no file
            (t3k.PRESETS / f"{t3k.preset_id(r['name'])}.t3kpreset").write_bytes(REAL["dump_t3kb"](node(2 if r["n"] < bad else 1)))
        try:
            q.check_presets_match_tails()
            says = None
        except SystemExit as e:
            says = str(e)
        out.append({"stale": [r["name"] for r in rigs[:bad]], "says": says})
    return out


def song_case():
    rigs = []
    for n in range(6):
        r = {"pc": n, "scene": R.choice(("heavy", "heavy", "clean", None)), "left": [{"role": R.choice(("echo", "amp")), **R.choice(({}, {"delay_ms": 0}, {"delay_ms": 412.5}, {"delay_ms": 300}))}
                                                                                      for _ in range(3)]}
        if R.random() < 0.6:
            r["song"] = R.choice(({}, {"solo_delay_ms": 250}, {"solo_delay_ms": 0, "harmony_scale": "E Major"}, {"harmony_scale": "A Major"}))
        rigs.append(r)
    t3k.load_rigs = lambda *_: rigs
    return {"rigs": rigs, "settings": [[str(pc), str(ms_), scale] for pc, (ms_, scale) in q.song_settings().items()]}


def fx_rigs():
    ir = lambda: R.choice(({"tone_id": 7, "model_id": 9, "seconds": 2.0}, {"tone_id": 7, "model_id": 8}, {"file": "~/irs/My Hall.v2.wav", "seconds": 1}, {"file": "/y/plate.wav"}, "Room@2"))
    out = []
    for n in range(R.randrange(4)):
        r = {"pc": n, "name": f"É {n}", "left": []}
        if R.random() < 0.8:
            fx = {"delay": {"on": False, "time": 375, "db": -9.6}, "reverb": {"ir": ir(), "db": -13.5}, "note": "a \"b\""}
            if R.random() < 0.6:
                fx["lead"] = R.choice(({"level": {"db": 3.0}}, {"reverb": {"ir": ir(), "db": -1.0}}, {"reverb": {"db": 1}}))
            r["fx"] = fx
        out.append(r)
    return out


def config_case(export, k):
    case = ms.session_case(k)["input"]
    case["states"], case["tails_by_port"], q.TAIL_SWITCH = {}, False, "activate"
    rigs, out = fx_rigs(), HOME / "out"
    models = {8: "8.wav", 9: "deep/9.wav"}
    t3k.load_rigs, t3k.CACHE, t3k.model_file = lambda *_: rigs, HOME / "cache", lambda _: None
    t3k.model_of = lambda tone, model: {"storage_name": models[model]} if model == 8 else {"model_url": f"https://example.com/{models[model]}"}
    q.build_tails = lambda write=True: {c: {"convolvers": [{**t, "labels": [t["label"]]} for t in ts]} for c, ts in enumerate(case["tails"]) if ts}
    q.tone3000_state = lambda *_: b""
    host.downshift = lambda: ("rigd", "tone3000")[k % 2]
    ports = [("Card & <co>", "capture_2"), q.GUITAR][k % 2:]
    text = json.dumps(export.config(out, ports), indent=1) + "\n"
    q.tone3000_state = lambda *_: None
    port = lambda p: {"client": p[0], "port": p[1]}
    return {"input": {"session": case, "out": "/x/out", "guitar_ports": [port(p) for p in ports], "home": "/x", "downshift": host.downshift(),
                      "ir_files": [{"tone_id": 7, "model_id": 8, "path": "/x/cache/8.wav"}, {"tone_id": 7, "model_id": 9, "path": "/x/cache/9.wav"}]},
            "rigs": rigs, "config": x_paths(text)}


def chain_case(export):
    """The export's split of a session no generator writes: inserts and plugins in any order."""
    kinds = [("Insert", "Guitar", ""), ("Insert", "Tuner Mute", ""), ("Insert", "Selector", ""), ("CLAP", "TONE3000", ""), ("LV2", "", "urn:x"), ("LV2", "", "urn:x"),
             ("LV2", "Tail 1", export.TAIL_URI)]
    tracks, root = [], export.ET.Element("session")
    for name in export.TRACKS.values():
        plugins = [(kind, label or f"P{n}", uri) for n, (kind, label, uri) in enumerate(R.choices(kinds, k=9))]
        tracks.append({"name": name, "plugins": [{"kind": k, "label": label, "uri": uri} for k, label, uri in plugins]})
        ps = q.el(q.el(root, "track", name=name), "plugins")
        for kind, label, uri in plugins:
            q.fields(q.el(ps, "plugin", type=kind), filename=uri, label=label, activated=1)
    q.el(q.el(root, "audio-bus", name="Rig"), "output-plugins")
    got, labels = export.chains(export.ET.tostring(root, "unicode")), lambda ps: [p["label"] for p in ps]
    return {"tracks": tracks, "front": labels(got["front"]), "split": [[labels(i["pre"]), labels(i["post"])] for i in got["instances"].values()]}


class Steps:
    """The world `up` and `down` see: every command and message goes into `log`, and time is the number of waits."""

    def __init__(self, facts, up):
        self.f, self.up, self.log, self.looks, self.started, self.termed = facts, up, [], 0, False, False

    def say(self, *words, **_):
        self.log.append("say " + " ".join(map(str, words)))

    def sleep(self, seconds):
        self.looks += 1
        last = self.log[-1].split()
        if last[:3] == ["wait", str(seconds), "s,"]:
            self.log[-1] = f"wait {seconds} s, {int(last[3]) + 1} times"
        else:
            self.log.append(f"wait {seconds} s, 1 times")

    def alive(self):
        f = self.f
        if self.up:
            return f["rise"]["seen_at"] <= self.looks < f["rise"]["gone_at"] if self.started else f["own_running"]
        return f["pid"] is not None and not (self.termed and self.looks >= f["gone_at"])

    def run(self, cmd, **_):
        done = lambda out="", code=0, err="": types.SimpleNamespace(stdout=out, stderr=err, returncode=code)
        f, own = self.f, host.PROCESS
        if cmd[0] == "pgrep":
            on = f["standalone_running"] if cmd[2] == "TONE3000" else self.alive() if cmd[2] == own else f["other_running"]
            return done(f"{f['rise']['pid'] if self.up else f['pid']}\n99999\n" if on else "")
        if cmd[0] == "aconnect":
            return done(f"client 128: '{host.CLIENT}'\n" if self.looks >= f["rise"]["ready_at"] else "")
        self.log.append("run " + " ".join(cmd))
        if "build" in cmd and f["cargo_error"] is not None:
            return done(code=1, err=f["cargo_error"])
        if {"--unit=rigd", "--unit=qtractor-rig"} & set(cmd):
            self.started, self.looks = True, 0
        if cmd == ["systemctl", "--user", "stop", "rigd"] and f["stops_with_unit"]:
            self.termed, f["gone_at"] = True, 0
        return done()

    def kill(self, pid, sig):
        self.log.append(f"send {sig.name} to {pid}")
        if sig.name == "SIGTERM":
            self.termed, self.looks = True, 0

    def do(self, what, value=None):
        def f(*_):
            self.log.append(f"do {what}")
            return value
        return f


class FakeFile:
    """rig.qtr or state.json: there, and saved once the world has waited long enough."""

    def __init__(self, world, at=lambda: True):
        self.w, self.at = world, at

    def __str__(self):
        return "/x/rig.qtr"

    def exists(self):
        return self.at()

    def stat(self):
        return types.SimpleNamespace(st_mtime=2 if self.w.looks >= self.w.f.get("saved_at", 0) else 1, st_size=5)

    def read_bytes(self):
        return b"</session>\n"

    def write_text(self, _):
        self.w.log.append("do write the session")


def plan(facts, up):
    """What `up` or `down` does in a world with these facts."""
    f = json.loads(json.dumps(facts))
    w, rigd = Steps(f, up), f["rigd"]
    for name, value in {"RIGD": rigd, "HOST": "rigd" if rigd else "qtractor", "PROCESS": "rigd" if rigd else "qtractor", "NAME": "rigd" if rigd else "Qtractor",
                        "CLIENT": "rigd" if rigd else "Qtractor"}.items():
        setattr(host, name, value)
    q.subprocess = types.SimpleNamespace(run=w.run)
    q.time = types.SimpleNamespace(sleep=w.sleep)
    q.os = types.SimpleNamespace(kill=w.kill, environ={"RIG_GUITAR": "split"} if f.get("split_asked") else {})
    q.print = w.say
    q.SESSION = FakeFile(w)
    if up:
        q.QUANTUM = f["quantum"]
        q.SESSION_DIR = q.RIGD_DIR = HOME / "fcb"
        q.QTRACTOR_CONF = Path("/x/Qtractor.conf")
        q.RIGD_BIN = HOME / "rigd-binary"
        q.RIGD_BIN.unlink(missing_ok=True)
        if f["binary_there"]:
            q.RIGD_BIN.write_text("")
        cargo = HOME / "cargo"
        cargo.write_text("")
        q.shutil = types.SimpleNamespace(which=lambda _: str(cargo) if f["cargo"] else str(HOME / "none"))
        q.RIGD_STATE = FakeFile(w, lambda: w.looks >= f["rise"]["ready_at"])
        q.rigd_state = lambda: {"pid": f["rise"]["pid"]}
        q.build_tails, q.check_presets_match_tails, q.patch_conf = w.do("build the tails"), w.do("check the presets"), w.do("patch Qtractor.conf")
        q.guitar_ports = lambda: [(p["client"], p["port"]) for p in f["guitar"]]
        q.session_xml = lambda *_: ""
        q.sys = types.SimpleNamespace(exit=sys.exit, executable="/x/python")
        q.__file__ = "/x/qtractor_rig.py"
        exports = types.SimpleNamespace(config=w.do("write rigd's config", {}))
        real = importlib.util.spec_from_file_location, importlib.util.module_from_spec
        importlib.util.spec_from_file_location = lambda *_: types.SimpleNamespace(loader=types.SimpleNamespace(exec_module=lambda _: None))
        importlib.util.module_from_spec = lambda _: exports
    try:
        q.up(f["helper"]) if up else q.down()
    except SystemExit as e:
        w.log.append(f"exit {e}")
    finally:
        if up:
            importlib.util.spec_from_file_location, importlib.util.module_from_spec = real
    return x_paths("\n".join(w.log)).splitlines()


def up_case():
    rare = lambda p: R.random() < p
    raw = [{"client": "Raw card", "port": "capture_2"}] if rare(0.5) else []
    seen = R.choice((0, 1, 3, 5, 200))
    facts = {"rigd": rare(0.6), "other_running": rare(0.1), "own_running": rare(0.1), "standalone_running": rare(0.4), "helper": rare(0.6), "quantum": R.choice((256, 512)),
             "guitar": [*raw, {"client": q.GUITAR[0], "port": q.GUITAR[1]}], "split": q.GUITAR[0], "split_asked": rare(0.4) and not raw, "cargo": "/x/cargo" if rare(0.8) else None,
             "cargo_error": R.choice((None, None, "", "a\nerror: b\n")), "binary_there": rare(0.85),
             "paths": {"binary": "/x/rigd-binary", "rigd_dir": "/x/fcb", "session": "/x/rig.qtr", "conf": "/x/Qtractor.conf", "python": "/x/python", "script": "/x/qtractor_rig.py"},
             "rise": {"pid": 4321, "seen_at": seen, "gone_at": R.choice((999, 999, seen + 2, 59, 60, 119, 120)), "ready_at": R.choice((0, 2, 7, 58, 59, 60, 118, 119, 120))}}
    return {"facts": facts, "steps": plan(facts, True)}


def down_case():
    facts = {"rigd": R.random() < 0.5, "pid": R.choice((None, 77, 77, 77)), "stops_with_unit": R.random() < 0.4, "saved_at": R.choice((1, 2, 4, 59, 60, 61)), "gone_at": R.choice((0, 3, 38, 39, 40, 41))}
    return {"facts": facts, "steps": plan(facts, False)}


def ears_cases():
    here = str(make.HERE)
    out = []
    for rigd in (True, False):
        for env in (None, "0", "1"):
            for state in (None, {}, {"ears": None}, {"ears": "/"}, {"ears": "/no/such"}):
                host.RIGD = rigd
                out.append({"rigd": rigd, "env": env or "", "state": state, "ears": host.ears(state, {} if env is None else {"RIG_EARS": env})})
    return out


def build():
    global REAL_QCOMPRESS
    fresh = importlib.util.module_from_spec(QCOMPRESS)
    QCOMPRESS.loader.exec_module(fresh)
    REAL_QCOMPRESS = fresh.qcompress
    out = {"ears": ears_cases()}
    host.RIGD = True
    spec = importlib.util.spec_from_file_location("rigd_export", make.HERE.parents[2] / "rig-host/export.py")
    export = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(export)
    out["tails"] = [tail_case(k) for k in range(25)]
    out["songs"] = [song_case() for _ in range(40)]
    out["states"] = [state_case(k) for k in range(30)]
    out["stale"] = stale_cases()
    out["configs"] = [config_case(export, k) for k in range(8)]
    out["chains"] = [chain_case(export) for _ in range(40)]
    out["ups"] = [up_case() for _ in range(250)]
    out["downs"] = [down_case() for _ in range(80)]
    return out


if __name__ == "__main__":
    with contextlib.redirect_stdout(io.StringIO()):
        text = json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + "\n"
    path = make.HERE / "rig.json"
    if "--check" in sys.argv:
        sys.exit(0 if path.read_text() == text else "rig.json isn't what the Python gives today")
    path.write_text(text)
    print(f"wrote {path} ({len(text.encode())} bytes)")
