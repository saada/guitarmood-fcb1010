"""Golden data for blood/learning's NOTES screen: notes_bridge.py's helpers, and the view message by message. The songs,
tabs and files are made up, the threads end when a step says so, and what would be written is only noted.

    PYTHONPATH=.:guitarmood/src python blood/golden/learning/make_notes.py [--check]
"""
import copy
import json
import random
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
from make_bridges import NoTimer  # noqa: E402
from guitarmood import notes_bridge as nb  # noqa: E402

FILES = ("file:///tmp/My%20Song%C3%A9.gp5", "/tmp/a.GPX", "file:///tmp/notes.txt", "file:/x/b.mxl?y=1#z", "/tmp/plain%20name.gp", "file://host/share/100%.gp4")


def note(r, k, t, shown):
    s = r.randrange(0, len(shown) + 1)
    fret = r.randrange(0, 25)
    midi = shown[s - 1] + fret if s else r.randrange(30, 90)
    added = r.random() < .2
    return {"id": f"a{t:.3f}:{max(1, s)}" if added else f"{t:.3f}:{midi}", "t": t, "d": .25, "midi": midi, "amp": .5, "string": s, "fret": fret if s else -1, "tech": "", "techs": [], "edited": False, "added": added}


def case(seed):
    r = random.Random(1300 + seed)
    steps, waiting, songs = [], [], {}
    now = {"section": None, "view": None, "stem": True, "heard": True, "tab": None, "keep": None, "bad": "", "words": "", "pos": None}
    calm = seed % 2 == 0

    def effect(kind, *words):
        steps[-1]["effects"].append([kind, *map(str, words)])

    class Later:
        def __init__(self, target=None, name="", **k):
            self.target, self.name = target, name

        def start(self):
            waiting.append(self)

    def store(song):
        return songs.setdefault(song, {"v": 1, "edits": {}, "added": [], "verified": []})

    def fresh():
        """Another look at the files: what a refresh finds."""
        if r.random() < .05:
            now["section"] = None
            return
        k = r.randrange(3)
        now["section"] = {"id": ("s0", "s1", "")[k], "name": ("Riff", "Lead break", "Solo-ish")[k], "record": f"/r/song{k}.flac", "cue": 1.0, "end": 20.0}
        now["stem"], now["heard"] = r.random() < .85, r.random() < .85
        shown = r.choice(([64, 59, 55, 50, 45, 40, 35], [62, 57, 53, 48, 43, 38]))
        bars = [round(1.5 + 2.1 * i, 3) for i in range(r.choice((0, 4, 8)))]
        i = r.randrange(max(1, len(bars)))
        loop = [i, min(len(bars) - 1, i + r.randrange(3))] if bars and r.random() < .6 else None
        real = r.random() < .5
        now["tab"] = {"align": {"method": r.choice(("tempo", "notes"))}} if real or r.random() < .1 else None
        song = f"song{k}"
        c = store(song)
        notes = None if r.random() < .12 else [note(r, j, round(1.2 + .37 * j, 3), shown) for j in range(5)]
        for x in notes or []:
            if x["added"] and all(a["id"] != x["id"] for a in c["added"]):
                c["added"].append({"id": x["id"], "t": x["t"], "d": .25, "string": max(1, x["string"]), "fret": max(0, x["fret"]), "tech": ""})
        c["added"].sort(key=lambda a: a["t"])
        now["view"] = {"id": now["section"]["id"], "name": now["section"]["name"], "to": 20.0, "speed": r.choice((0, .8, 1.0)), "bars": bars, "loop_bars": loop,
                       "verified": [nb.notes.is_verified(c, b) for b in bars], "notes": notes, "source": "file" if real else "auto", "score": {"tuning": shown, "first": 1 if len(shown) == 7 else r.choice((1, 2))}}

    def before(song):
        steps[-1]["before"] = copy.deepcopy(store(song))
        return copy.deepcopy(store(song))

    def load(path):
        effect("load")
        if len(steps) > 1 and r.random() < .3:
            fresh()
        if now["section"] is None:
            raise nb.practice.SectionError("none")
        v, s = now["view"], now["section"]
        song = nb.Path(s["record"]).stem
        steps[-1].setdefault("loads", []).append(copy.deepcopy({
            "song": song, "id": v["id"], "name": v["name"], "to": v["to"], "speed": v["speed"], "bars": v["bars"], "loop_bars": v["loop_bars"] and dict(zip(("first", "last"), v["loop_bars"])),
            "verified": v["verified"], "notes": v["notes"], "shown": v["score"]["tuning"], "first": v["score"]["first"], "has_tab": now["tab"] is not None,
            "from_tab": v["source"] == "file", "stem": now["stem"], "transcribed": now["heard"]}))
        return dict(s)

    class Stems:
        def __truediv__(self, name):
            return types.SimpleNamespace(is_file=lambda: now["stem"])

    def saved(song, c):
        effect("save", song, history[-1], json.dumps(c, ensure_ascii=False, separators=(",", ":")))
        if now["bad"]:
            raise OSError(now["bad"])
        songs[song] = c
    history = []

    def record(kind, title, paths):
        history.append(title)
        if ": imported" in title or "AUTO" in title:
            effect("history", title)

    def act(action, arg):
        effect("practice", action, arg)
        return now["words"]

    def pitch(sid, pitch_st=None):
        effect("pitch", sid, pitch_st)
        if now["bad"]:
            raise nb.studio.StudioError(now["bad"])

    def nudge(song, s):
        effect("nudge", song, round(s * 1000))
        now["moved"] = now.get("moved", 0) + s
        return {"nudge": now["moved"]}

    def realign(song):
        if now["bad"]:
            raise ValueError(now["bad"])
    fakes = {
        "practice": {"load_section": load, "current_id": lambda s: s["id"], "coach_status": lambda: {}, "section_sound": lambda s: {}},
        "practice_coach": {"cached_grid": lambda s, d: None},
        "notes": {"song_of": lambda s: nb.Path(s["record"]).stem, "cached": lambda song: now["heard"] or None, "load_corrections": before, "save_corrections": saved,
                  "corrections_path": lambda song: song, "studio": types.SimpleNamespace(stems_dir=lambda song: Stems())},
        "tabs": {"load": lambda song: now["tab"], "settings": lambda song: {"track_name": now["keep"]}, "save_settings": lambda song, **k: effect("setting", song, *next(iter(k.items()))), "realign": realign,
                 "nudge": nudge, "remove": lambda song: effect("remove", song), "tab_path": lambda s: s, "settings_path": lambda s: s},
        "studio": {"set_section_sound": pitch}, "history": {"record": record},
    }
    kept = {m: {k: getattr(getattr(nb, m), k) for k in v} for m, v in fakes.items()}, nb.QTimer, nb.threading, nb.section_view, nb.passes_of
    for m, v in fakes.items():
        for k, f in v.items():
            setattr(getattr(nb, m), k, f)
    nb.QTimer, nb.threading = NoTimer, types.SimpleNamespace(Thread=Later)
    nb.section_view, nb.passes_of = (lambda *a, **k: copy.deepcopy(now["view"])), (lambda s: [])
    NoTimer.isActive = lambda self: self.live
    n = nb.Notes(position=lambda: now["pos"], act=act)
    run_job, transcribe = n._run_job, n._transcribe

    def job(kind, song, *args):
        effect(kind, *([song, args[1]] if kind == "tracks" else [args[1], args[2], args[4]]))
        run_job(kind, song, *args)
        waiting[-1].what = (kind, song)

    def hear(song):
        if song not in n._running:
            effect("transcribe", song)
        k = len(waiting)
        transcribe(song)
        if len(waiting) > k:
            waiting[-1].what = ("transcribe", song)
    n._run_job, n._transcribe = job, hear

    class Playing:
        def close(self):
            effect("quiet")
    picked = lambda: r.choice([x["id"] for x in (n.state["section"] or {}).get("notes") or []] or ["1.200:40"]) if r.random() < .95 else "9.000:1"  # noqa: E731

    def step(op, do, **k):
        steps.append({"op": op, "effects": [], "words": now["words"], "bad": now["bad"], **k})
        got = do()
        s = n.state
        sec = s["section"]
        steps[-1]["view"] = {"section": sec["id"] + "|" + sec["name"] if sec else None, "status": s["status"], "message": s["message"], "part": s["part"], "busy": s["busy"], "importing": s["importing"], "listening": s["listening"],
                             "picker": s["picker"], "pos": n.pos}
        if op == "add":
            steps[-1]["added"] = got
    fresh()
    step("open", n.open)
    for _ in range(140):
        now["bad"] = "the disk is full" if r.random() < .08 else ""
        now["words"] = "Loop: Practice is busy" if r.random() < .15 else ""
        x = r.random()
        bars = (n.state["section"] or {}).get("bars") or []
        if waiting and x < .2:
            t = waiting.pop(0)
            kind, song = t.what
            if kind == "transcribe":
                why = "no model" if r.random() < .2 else ""
                n_bad = now["bad"] if (now["tab"] or {}).get("align", {}).get("method") == "tempo" else ""
                step("transcribed", lambda: n._transcribed(song, why), song=song, why=why, realign=f"Tab: couldn't align it ({n_bad})" if n_bad else "")
            elif kind == "listen":
                why = "no stem" if r.random() < .3 else ""
                step("listened", lambda: n._transcribed("", why and f"listen: {why}"), why=why)
            elif r.random() < .15:
                step("failed", lambda: n._job_done(kind, song, "!it isn't a tab"), song=song, why="it isn't a tab")
            elif kind == "tracks":
                ts = [{"index": i, "name": r.choice(("Gtr 1", "Gtr 2", "Bass")), "notes": r.choice((0, 0, 40, 90))} for i in range(r.randrange(1, 5))]
                now["keep"] = r.choice((None, None, "Gtr 2"))
                got = {"tracks": ts, "pick": r.randrange(len(ts)), "title": r.choice(("", "The song"))}
                step("tracks", lambda: n._job_done(kind, song, json.dumps(got)), song=song, tracks=ts, pick=got["pick"], title=got["title"], keep=now["keep"])
            else:
                res = {"track_name": r.choice(("", "Gtr 1")), "track": 1, "tuning": "Drop D", "played": 64, "error_ms": r.choice((None, 12.5, 13.5, 4.2)), "found": r.choice((.875, .5, None))}
                step("imported", lambda: n._job_done(kind, song, json.dumps(res)), song=song, result=res)
        elif x < .25:
            step("follow", n.follow)
        elif x < .29:
            v = r.choice(("all", "top", "both"))
            step("part", lambda: n.setPart(v), text=v)
        elif x < .37:
            k = r.randrange(-1, len(bars) + 1)
            step("bar", lambda: n.tapBar(k), k=k)
        elif x < .39:
            step("all", n.loopAll)
        elif x < .46:
            i, a, b = picked(), r.randrange(0, 9), r.randrange(-1, 26)
            step("set", lambda: n.setNote(i, a, b), text=i, k=a, fret=b)
        elif x < .54:
            i, a = picked(), r.choice((-12, -1, 1, 1, 5, 30))
            step("move", lambda: n.movePitch(i, a), text=i, k=a)
        elif x < .6:
            i, a = picked(), r.choice((-1, 1))
            step("string", lambda: n.moveString(i, a), text=i, k=a)
        elif x < .64:
            i, a = picked(), r.choice(("", "b½", "pm", "x"))
            step("tech", lambda: n.setTech(i, a), text=i, tech=a)
        elif x < .67:
            i = picked()
            step("delete", lambda: n.deleteNote(i), text=i)
        elif x < .71:
            t, a, b = round(r.uniform(1, 15), 4), r.randrange(0, 9), r.randrange(-1, 26)
            step("add", lambda: n.addNote(t, a, b), t=t, k=a, fret=b)
        elif x < .76:
            k = r.randrange(-1, len(bars) + 1)
            step("verify", lambda: n.toggleVerified(k), k=k)
        elif x < .81:
            v = r.choice(FILES)
            step("file", lambda: n.importTab(v), text=v)
        elif x < .82:
            v = r.choice(FILES)
            step("known", lambda: n.importTrack(v, 2), text=v, k=2)
        elif x < .85 or n.state["picker"] and x < .9:
            k = r.randrange(-1, 3)
            step("pick", lambda: n.chooseTrack(k), k=k) if calm or r.random() < .7 else step("cancel", n.cancelImport)
        elif x < .87:
            v = r.choice(("recorded", "mine", "yours"))
            step("mode", lambda: n.setMode(v), text=v)
        elif x < .89:
            k = r.randrange(-3, 3)
            step("pitch", lambda: n.setPitch(k), k=k)
        elif x < .91:
            k = r.choice((-15, 5, 20))
            total = now.get("moved", 0) + k / 1000.0
            step("nudge", lambda: n.nudge(k), k=k, t=total)
        elif x < .92:
            step("remove", n.removeTab)
        elif x < .94:
            v = r.choice(("Drop D", "C standard", "nothing"))
            step("tuning", lambda: n.setTuning(v), text=v)
        elif x < .97:
            k = r.randrange(-1, len(bars) + 1)

            def listen():
                m = len(waiting)
                n.listen(k)
                if len(waiting) > m:
                    waiting[-1].what = ("listen", "")
                    v = n.state["section"]
                    effect("listen", nb.notes.song_of(n._raw), bars[k], bars[k + 1] if k + 1 < len(bars) else v["to"], float(v["speed"] or 1.0) or 1.0)
                    n._player = Playing()
            step("listen", listen, k=k)
        elif x < .98:
            step("quiet", n.stopListening)
        elif x < .985:
            step("close", n.close)
            step("open", n.open)
        else:
            now["pos"] = r.choice((None, round(r.uniform(0, 20), 5)))
            step("pos", n._tick, pos=now["pos"])
    for m, v in kept[0].items():
        for k, f in v.items():
            setattr(getattr(nb, m), k, f)
    nb.QTimer, nb.threading, nb.section_view, nb.passes_of = kept[1:]
    last = None
    for s in steps:
        if s["view"] == last:
            s.pop("view")
        else:
            last = s["view"]
        for k in ("words", "bad"):
            if not s[k]:
                s.pop(k)
    return {"steps": steps}


def helpers():
    r = random.Random(77)
    names = ["Solo", "The solos", "Lead 2", "Mislead", "Riff (lead)", "misleading solo", "", "Intro_lead", "LEADING"]
    guesses = []
    for _ in range(25):
        tab = [{"t": round(r.uniform(1, 12), 4), "string": r.randrange(0, 4)} for _ in range(r.randrange(0, 14))]
        end = round(r.uniform(5, 40), 3)
        guesses.append({"times": [x["t"] for x in tab if x["string"]], "end": end, "want": nb.guess_bars(tab, 0, end)})
    strips = []
    for k in range(20):
        m = r.randrange(1, 14)
        rec = {"pass": r.choice(("20260131-184502", "20260131-18450", "x", "20260131-1845a2")), "t": [round(.5 * i, 3) for i in range(m)], "bar": [r.randrange(0, 6) for _ in range(m)], "beat": [1.0] * m,
               "midi": [50] * m, "ms": [r.choice((None, 0.0, -60.0, 70.0, 5.0)) for _ in range(m)], "ok": [r.choice((None, True, True, False)) for _ in range(m)], "played": [50] * m}
        n = r.randrange(0, 7)
        v = nb.pass_view([rec], [], [0.0] * n)
        strips.append({"record": json.dumps(rec), "bars": n, "when": v["when"], "want": v["bars"]})
    return {"names": [[n, nb.default_part({"name": n})] for n in names], "locals": [[u, nb._local(u)] for u in FILES], "guesses": guesses, "strips": strips}


def build():
    return json.dumps({"helpers": helpers(), "notes": [case(k) for k in range(4)]}, ensure_ascii=False, separators=(",", ":")) + "\n"


if __name__ == "__main__":
    out, made = HERE / "notes_screen.json", build()
    if "--check" in sys.argv:
        sys.exit(0 if out.read_text() == made else "notes_screen.json differs from what the Python gives now")
    out.write_text(made)
    print(f"{out}: {len(made.encode())} bytes")
    from collections import Counter
    g = json.loads(made)
    print(Counter(s["op"] for c in g["notes"] for s in c["steps"]))
    print(Counter(e[0] for c in g["notes"] for s in c["steps"] for e in s["effects"]))
