"""What the old code says for the launcher entry, the theme, the start's switches and the order of the parts: shell.json.
Everything runs in a folder of its own, on made-up data.

    HOME=/tmp/x PYTHONPATH=<repo>:<repo>/guitarmood/src python blood/golden/shell/make_shell.py [--check]
"""

import json
import os
import random
import re
import sys
import tempfile
import textwrap
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from guitarmood import app, install, theme  # noqa: E402

HERE = Path(__file__).resolve().parent
APP = Path(app.__file__).read_text()
rnd = random.Random(3)


def themes(folder):
    names = [*theme.FALLBACK, "surface"]
    hexes = lambda: "#" + "".join(rnd.choice("0123456789abcdefABCDEF") for _ in range(6))
    theme.COLORS = folder / "colors.toml"
    files = ["", "not toml at all\n", 'mode = "dark"\nn = 5\nb = true\n', "# only a remark\n", 'foreground = "white"\n', "a = '#112233' # why\n[t]\nred = \"x\"\n",
             'red = "#111111"\nred = "#222222"\n', 'red = "#11\n', 'background = "#1a1b2"\n', '"red" = "#ff0000"\n', "red=\n",
             'dark_foreground = "#ffffff"\nbackground = "#ffffff"\nlighter_background = "#ffffff"\nforeground = "#eeeeee"\n']
    for _ in range(110):
        files.append("".join(f'{n} = "{hexes()}"\n' for n in rnd.sample(names, rnd.randrange(1, len(names)))))
    for _ in range(110):  # close pairs, as real themes have: the caption color is moved part of the way
        g = lambda lo, hi: "#" + "".join(f"{rnd.randrange(lo, hi):02x}" for _ in range(3))
        files.append(f'background = "{g(10, 40)}"\nlighter_background = "{g(20, 60)}"\ndark_foreground = "{g(60, 140)}"\nforeground = "{g(150, 230)}"\n')
    for f in files:
        theme.COLORS.write_text(f)
        yield {"file": f, "want": theme.palette()}


def hypr(folder):
    install.HYPR, install.APPS, install.ICONS = folder / "hyprland.lua", folder / "apps", folder / "icons"
    install.subprocess = SimpleNamespace(run=lambda *a, **k: None)
    install.print = lambda *a: None
    ours = f"{install.BEGIN}{install.HYPR_RULES}{install.END}"
    bits = ["o.bind(1)\n", "\n", "\n\n", "-- é ▸\n", ours + "\n", ours, install.BEGIN + " old rules " + install.END + "\n", install.BEGIN, install.END, " "]
    for i in range(80):
        text = "".join(rnd.choice(bits) for _ in range(i % 7))
        out = {"text": text}
        for k, f in (("on", install.install), ("off", install.uninstall)):
            install.HYPR.write_text(text)
            f()
            out[k] = install.HYPR.read_text()
        yield out


def openings():
    """run()'s own lines, from the scripted start to the covers, with everything they press writing itself down."""
    a = APP.index('    panel = os.environ.get("GUITARMOOD_PANEL", "")\n')
    b = APP.index("    code = app.exec()\n")
    code = compile(textwrap.dedent(APP[a:b]), "run()", "exec")
    values = {"PANEL": ["film", "doctor", "done", "recap", "studio", "setup", "tone", ""], "VIBE_INSTALL": ["job1", ""], "REMOTE": ["1", ""],
              "FIRST_RUN": ["1", "0", ""], "SHORT": ["/t/a", ""], "SHORT_CONFIRM": ["1", ""], "DONE_MS": ["50"], "STUDIO_SONG": ["s1", ""], "SEARCH": ["", "gilmour"],
              "TUNER": ["1", ""], "NOISE": ["1"], "CALIBRATE": ["1"], "AUDIT": ["/t/audit"], "SNAPSHOT": ["/t/a.png", "/t/a.png,1200x700", "/t/a.png,800X600"],
              "SNAPSHOT_MS": ["99"], "NO_COVERS": ["1", ""]}
    for _ in range(400):
        env = {f"GUITARMOOD_{k}": rnd.choice(v) for k, v in values.items() if rnd.random() < .3}
        done, first, covers = [], rnd.random() < .5, rnd.random() < .5
        say = lambda ms, what: done.append(f"{ms} {what}")
        now = [0]

        def later(ms, f):
            now[0] = ms
            f()
            now[0] = 0

        class Win:
            def setProperty(self, k, v):
                say(now[0], f"open {v}")

            def openSearch(self):
                pass

            def findChild(self, *_):
                return SimpleNamespace(setProperty=lambda k, v: say(now[0], f"search {v}"))

            def setWidth(self, w):
                self.w = w

            def setHeight(self, h):
                self.h = h

            w = h = 0

            def grabWindow(self):
                return SimpleNamespace(save=lambda p: say(now[0], f"picture {p} {self.w} {self.h}"))
        win = Win()
        short = {}
        space = {
            "os": SimpleNamespace(environ=dict(env)), "QTimer": SimpleNamespace(singleShot=later), "QObject": None, "sys": sys,
            "bridge": SimpleNamespace(status={"engine": "live"}, vibeInstall=lambda j: say(now[0], f"vibe {j}"), toggleTuner=lambda: say(now[0], "tuner"),
                                      measureNoise=lambda g: say(now[0], "noise"), startCalibration=lambda g: say(now[0], "calibrate"),
                                      engine=SimpleNamespace(start=lambda: say(0, "rig"))),
            "rm": SimpleNamespace(setOn=lambda on: say(0, "remote")), "film": SimpleNamespace(filmSection=lambda x: say(0, "film")),
            "doc": SimpleNamespace(setOpen=lambda x: say(0, "doctor")), "gs": SimpleNamespace(firstRun=first),
            "engine": SimpleNamespace(rootObjects=lambda: [win]), "needs_confirm": lambda s: True,
            "tk": SimpleNamespace(openShort=lambda d: (short.update(d=d), say(0, f"short {d}")), upload=lambda d, anyway: say(0, f"ask {d} {anyway}"),
                                  state={"short": True}),
            "sess": SimpleNamespace(done=lambda how: say(now[0], "done")), "studio": SimpleNamespace(selectSong=lambda s: say(now[0], f"song {s}")),
            "covers": SimpleNamespace(missing=lambda: covers, fetch_missing=lambda log: None),
            "threading": SimpleNamespace(Thread=lambda **k: SimpleNamespace(start=lambda: say(0, "covers"))),
            "app": SimpleNamespace(exit=lambda c: None)}
        source = SimpleNamespace(attach=lambda app, e, w, out: say(0, f"audit {out}"))
        sys.modules["shell_probe"] = SimpleNamespace(probe=source)
        text = textwrap.dedent(APP[a:b]).replace("from .audit import probe", "from shell_probe import probe")
        exec(compile(text, "run()", "exec"), space)
        yield {"env": [[k, v] for k, v in env.items()], "first": first, "covers": covers, "want": done}
    del code


def order():
    run = APP[APP.index("def run():"):]
    names = [n for n in re.findall(r'setContextProperty\("(\w+)"', run) if n not in ("still", "views")]
    own = {"tone": "tone", "studio": "studio", "cams": "cameras", "tk": "takes", "rm": "remote", "nv": "notesView", "fs": "fcbSetup", "bridge": "rig.ab",
           "pg": "progressView", "pl": "pipeline", "hs": "health", "lv": "live", "gms": "games", "gig": "gig", "met": "metronome", "film": "filming", "sess": "session"}
    return {"names": names, "closes": [own[x] for x in re.findall(r"aboutToQuit\.connect\((\w+)\.", run)]}


def main():
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        out = {"themes": list(themes(folder)), "hypr": list(hypr(folder)), "openings": list(openings()), "order": order()}
    install.uv_path, install.PROJECT = lambda: "/u/uv", Path("/p/guitarmood")
    out["entry"] = install.desktop_entry()
    text = json.dumps(out, separators=(",", ":")) + "\n"
    if "--check" in sys.argv:
        sys.exit(0 if text == (HERE / "shell.json").read_text() else "shell.json isn't what the old code says now: run this without --check")
    (HERE / "shell.json").write_text(text)
    print({k: len(v) for k, v in out.items()}, len(text), "bytes")


if __name__ == "__main__":
    main()
