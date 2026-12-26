"""Gear's knobs and Tone's words done by Blood (`guitarmood tone`) and by today's GuitarMood, each in a repo and a home of its own: the
same tone.csv, preset files, History, MIDI and words, byte for byte.

    uv run --project ../guitarmood python golden/app/tone.py APP SCRATCH CACHE     (from blood/; under a minute)

CACHE is the folder of captures already downloaded. It's only read, through links, and nothing is downloaded. `aconnect` and `aseqsend`
are stand-ins that write down what they're asked, so nothing reaches a rig. Block ids, random in the app, are counted on both sides.
No preset has a knob that needs a reload today (a room or a delay inside TONE3000), so the reload is here through the words only.
SCRATCH holds captures afterwards: keep it out of the repo.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "runner/side"))
import leave  # noqa: E402

leave.nothing()

TOP = Path(__file__).resolve().parents[3]

# What's asked, in order: (what, preset, more). "undo" takes the newest entry back as History does, and plays it.
HERE = {"channel": 0, "flipped": [22], "fx": {"lead": False, "delay": True, "mod": False}}
STEPS = [
    ("turn", 0, ("delay.db", -9.5)), ("turn", 0, ("delay.time", 412.0)), ("turn", 0, ("hicut.freq", 5230.0)), ("turn", 0, ("delay.db", -30.0)),
    ("undo", 0, None), ("undo", 0, None), ("reset", 0, ["delay.db", "delay.time", "hicut.freq"]), ("undo", 0, None),
    ("turn", 1, ("mod.mix", 0.21)), ("undo", 1, None), ("turn", 1, ("lead.delay", -7.0)), ("reset", 1, ["lead.delay"]), ("reset", 1, ["lead.delay"]),
    ("word", 0, "brighter"), ("word", 0, "tighter"), ("ab", 0, "a"), ("ab", 0, "b"), ("undo", 0, None), ("shipped", 0, None), ("shipped", 0, None),
    ("word", 1, "drier"), ("turn", 0, ("delay.db", 999.0)),
]


def stand_ins(folder):
    folder.mkdir(parents=True)
    (folder / "aconnect").write_text("#!/bin/sh\necho \"client 130: 'rigd' [type=user,pid=1]\"\n")
    (folder / "aseqsend").write_text('#!/bin/sh\nshift 2\necho "$*" >> "$MIDI_LOG"\ncase "$1" in C?) echo "Loaded preset: x" >> "$HOME/.config/TONE3000/TONE3000.log";; esac\n')
    for f in folder.iterdir():
        f.chmod(0o755)


def python_side():
    """Today's code, in this process: HOME and the repo are already the scratch ones."""
    from types import SimpleNamespace
    repo = Path(os.environ["RIG_REPO"])
    sys.path[:0] = [str(repo), str(repo / "guitarmood/src")]
    import tone3000 as t
    count, build = [0], t._build_preset_and_tails

    def uuid4():
        count[0] += 1
        return SimpleNamespace(hex=f"id{count[0] - 1}")

    def counted(rig):
        count[0] = 0
        return build(rig)

    def offline(*_a, **_k):
        raise SystemExit("not in the cache, and this run downloads nothing")
    t.urllib.request.urlopen = t.access_token = offline
    t.uuid = SimpleNamespace(uuid4=uuid4, uuid5=t.uuid.uuid5, NAMESPACE_URL=t.uuid.NAMESPACE_URL)
    t._build_preset_and_tails = counted
    rigs = {t.rig_stem(r): r for r in t.load_rigs() if t.rig_stem(r)}
    if sys.argv[2] == "pick":
        import knobs
        has = lambda r, *ks: all(knobs.value(r, k) is not None for k in ks)
        a = next(s for s, r in sorted(rigs.items()) if has(r, "delay.db", "delay.time", "hicut.freq"))
        b = next(s for s, r in sorted(rigs.items()) if s != a and has(r, "mod.mix", "lead.delay") and r.get("scene") != "clean")
        out = {}
        for s in (a, b):
            for r in t.load_rigs():
                if r["name"] == rigs[s]["name"]:
                    out[s] = {"pc": r["pc"], "name": r["name"], "file": f"{t.preset_id(r['name'])}.t3kpreset"}
                    t.PRESETS.mkdir(parents=True, exist_ok=True)
                    (t.PRESETS / out[s]["file"]).write_bytes(t.dump_preset(t.build_preset(r)))
        print(json.dumps(out))
        return
    import threading
    import history
    from guitarmood import engine, tone_bridge
    e = engine.Engine.__new__(engine.Engine)
    said = []
    e.on_status, e._preview, e._preview_lock = said.append, {}, threading.Lock()
    b = tone_bridge.ToneBridge(port=lambda: "130:0", live=lambda: (True, ""))
    picked, results = json.loads(sys.argv[3]), []
    names = list(picked)
    for what, which, more in STEPS:
        stem = names[which]
        p = {"stem": stem, "name": picked[stem]["name"], "pc": picked[stem]["pc"], "channel": 0, "toggles": HERE["flipped"], "fx": HERE["fx"]}
        said.clear()
        arg = {"stem": stem, "pc": p["pc"], "channel": 0, "toggles": p["toggles"], "fx": p["fx"], "name": p["name"], "seq": 1}
        try:
            if what == "turn":
                e._set_knob(arg | {"knob": more[0], "knobs": [more[0]], "value": more[1], "mode": "turn"}, "130:0")
            elif what == "reset":
                e._set_knob(arg | {"knob": more[0], "knobs": more, "value": None, "mode": "reset"}, "130:0")
            elif what == "undo":
                m = next(m for m in history.entries() if not m.get("undone_by") and not m.get("is_undo"))
                history.undo_files(m["id"])
                if m["kind"] == "knob":
                    e._set_knob(arg | {"knob": m["knobs"][0], "knobs": m["knobs"], "value": None, "mode": "apply"}, "130:0")
                else:
                    results.append(words(b._do_replay(p, time.monotonic())))
                    continue
            elif what == "word":
                results.append(words(b._do_word(p, more, time.monotonic())))
                continue
            elif what == "ab":
                results.append(words(b._do_ab(stem, more, p)))
                continue
            elif what == "shipped":
                results.append(words(b._do_reset(p, time.monotonic())))
                continue
            last = [x["knob"] for x in said if "knob" in x][-1]
            results.append([last["phase"], last["detail"]])
        except Exception as x:  # noqa: BLE001
            results.append(["error", str(x)])
    print(json.dumps(results))


def words(r):
    return [r.get("how", ""), [x["text"] for x in r.get("diff", [])], r.get("notes", []), r.get("say", "")]


def sent(env, events):
    out = []
    for e in events.split(";"):
        kind, *n = e.split()
        n = [int(x) for x in n]
        out += [f"{'%02X' % ((0xC0 if kind == 'pc' else 0xB0) | n[0])}", *("%02X" % x for x in n[1:])]
        if kind == "pc":
            with open(Path(env["HOME"]) / ".config/TONE3000/TONE3000.log", "a") as f:
                f.write("Loaded preset: x\n")
    with open(env["MIDI_LOG"], "a") as f:
        f.write(" ".join(out) + "\n")


def blood_side(app, env, repo, picked):
    results, names = [], list(picked)
    p = subprocess.Popen([app, "tone", "serve", str(repo), "1", "rigd", env["GUITARMOOD_HISTORY"]], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def ask(**a):
        p.stdin.write(json.dumps(a) + "\n")
        p.stdin.flush()
        while True:
            line = p.stdout.readline()
            assert line, "the helper stopped"
            r = json.loads(line)
            if r["said"] == "midi":  # for the window's router, which sends it: here as Python's aseqsend has it
                sent(env, r["send"])
                continue
            if r["said"] != "rig" and r.get("phase") != "applying":
                return r
    slowest = 0
    for what, which, more in STEPS:
        stem = names[which]
        fx = HERE["fx"]
        a = {"stem": stem, "name": picked[stem]["name"], "pc": picked[stem]["pc"], "channel": 0, "flipped": HERE["flipped"], "lead": fx["lead"], "delay": fx["delay"], "modulation": fx["mod"]}
        t0 = time.monotonic()
        if what == "turn":
            r = ask(what="turn", knobs=[more[0]], v=more[1], **a)
        elif what == "reset":
            r = ask(what="reset", knobs=more, **a)
        elif what == "undo":
            store = Path(env["GUITARMOOD_HISTORY"])
            m = next(m for d in sorted(store.iterdir(), reverse=True) if (m := json.loads((d / "meta.json").read_text())) and not m.get("undone_by") and not m.get("is_undo"))
            subprocess.run([app, "tone", "undo", m["id"]], env=env, check=True, capture_output=True)
            r = ask(what="apply", knobs=m["knobs"], **a) if m["kind"] == "knob" else ask(what="replay", **a)
        else:
            r = ask(what=what, word=more or "", **a)
        slowest = max(slowest, time.monotonic() - t0)
        if r["said"] == "knob":
            results.append([r["phase"], r["detail"]])
        elif r["said"] == "done":
            h = r["heard"]
            results.append([h["how"], h["diff"], h["notes"], h["say"]])
        else:
            results.append(["error", r["detail"]])
    p.stdin.close()
    p.wait(5)
    return results, slowest


def snapshot(side, picked):
    home, repo = side / "home", side / "repo"
    out = {"tone.csv": (repo / "rigs/tone.csv").read_bytes(), "midi": (side / "midi").read_text() if (side / "midi").exists() else ""}
    for s, x in picked.items():
        out[x["file"]] = (home / ".config/TONE3000/Presets" / x["file"]).read_bytes()
    for i, d in enumerate(sorted((side / "history").iterdir())):
        m = json.loads((d / "meta.json").read_text())
        ids = sorted(x.name for x in (side / "history").iterdir())
        for k in ("undoes", "undone_by"):
            if m.get(k):
                m[k] = ids.index(m[k])
        m["id"] = i
        m["t"] = 0
        out[f"history {i}"] = json.dumps(m, indent=1).replace(str(side), "")  # the keys' order counts too
    out["marker"] = (side / "tone-ab.json").exists()
    return out


def main():
    app, scratch, cache = (Path(p).resolve() for p in sys.argv[1:4])
    stand_ins(scratch / "bin")
    git = lambda repo, *a: subprocess.run(["git", "-C", repo, "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
    env = {}
    for side in ("old", "new"):
        repo, home = scratch / side / "repo", scratch / side / "home"
        repo.mkdir(parents=True)
        for f in TOP.glob("*.py"):
            shutil.copy(f, repo)
        for d in ("lib", "rigs"):
            shutil.copytree(TOP / d, repo / d, ignore=shutil.ignore_patterns("__pycache__", ".tune-history"))
        shutil.copytree(TOP / "guitarmood/src", repo / "guitarmood/src", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(TOP / "rig-host/src/fx", repo / "rig-host/src/fx")
        (home / ".cache/tone3000-rig").mkdir(parents=True)
        (home / ".config").mkdir()
        for f in cache.iterdir():
            if not f.name.startswith("builds"):
                (home / ".cache/tone3000-rig" / f.name).symlink_to(f)
        git(repo, "init", "-q")
        git(repo, "add", "rigs")
        git(repo, "commit", "-qm", "x")
        env[side] = {"PATH": f"{scratch / 'bin'}:/usr/bin", "HOME": str(home), "RIG_REPO": str(repo), "GUITARMOOD_HISTORY": str(scratch / side / "history"), "MIDI_LOG": str(scratch / side / "midi"),
                     "T3K_BUILD_CACHE": "0", "T3K_COUNTED_IDS": "1", "RIG_HOST": "rigd", "QT_QPA_PLATFORM": "offscreen", "LANG": "C.UTF-8"}
    run = lambda side, *a: subprocess.run([sys.executable, __file__, "--python", *a], env=env[side], check=True, stdout=subprocess.PIPE, text=True).stdout.strip().splitlines()[-1]
    picked = json.loads(run("old", "pick"))
    shutil.copytree(scratch / "old/home/.config", scratch / "new/home/.config", dirs_exist_ok=True)
    shipped = (scratch / "new/repo/rigs/tone.csv").read_bytes()
    old = json.loads(run("old", "steps", json.dumps(picked)))
    new, slowest = blood_side(app, env["new"], scratch / "new/repo", picked)
    checks = wrong = 0

    def ok(what, a, b):
        nonlocal checks, wrong
        checks += 1
        if a != b:
            wrong += 1
            print(f"  wrong: {what}\n    python {str(a)[:400]}\n    blood  {str(b)[:400]}")
    for s, a, b in zip(STEPS, old, new):
        ok(f"{s}: what's said", a, b)
    a, b = snapshot(scratch / "old", picked), snapshot(scratch / "new", picked)
    for k in sorted(a.keys() | b.keys()):
        ok(k, a.get(k), b.get(k))
    ok("something was changed", True, a["tone.csv"] != shipped and len(a["midi"].splitlines()) > 20)
    print(f"{len(STEPS)} steps on {len(picked)} presets, the slowest {slowest:.2f} s in Blood: {checks} checks, {wrong} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(python_side() if sys.argv[1] == "--python" else main())
