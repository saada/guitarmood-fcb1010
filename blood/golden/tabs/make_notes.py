"""Golden answers for blood/tabs/notes.blood: ghosts, the top line, corrections, pinned frets, and whole Sections of the
AUTO guess and of a tab with the owner's edits on them. All made up.

    PYTHONPATH=<repo>:<repo>/guitarmood/src python make_notes.py
"""

import copy
import json
import random
from pathlib import Path

import make
import notes
import tabs

HERE = Path(__file__).resolve().parent
rng = random.Random(41)
CUT = ("id", "t", "d", "midi", "amp", "string", "fret", "tech", "techs", "edited", "added", "di")


def heard(n, end=8.0):
    """Notes with some an octave and more over others, some at the same time."""
    out = []
    while len(out) < n:
        t, m, a = round(rng.uniform(0, end), 4), rng.randrange(33, 80), round(rng.uniform(0.3, 0.95), 3)
        out.append([t, round(rng.uniform(0.05, 1.2), 4), m, a])
        for up in rng.sample([3, 7, 12, 19, 24, 28], rng.choice([0, 0, 1, 2])):
            out.append([round(t + rng.uniform(-0.02, 0.05), 4), round(rng.uniform(0.05, 0.6), 4), m + up, round(a * rng.uniform(0.2, 1.1), 3)])
    return sorted(out)


def change():
    e = {}
    if rng.random() < 0.7:
        e.update(string=rng.randrange(1, 8), fret=rng.randrange(0, 20))
        if rng.random() < 0.3:
            e["midi"] = notes.midi_at(e["string"], e["fret"]) + rng.choice([0, 1, -1])
    if rng.random() < 0.5 or not e:
        e["tech"] = rng.choice(notes.TECHS)
    return e


def corrected(ids, end):
    """Corrections made by the owner's own steps, each kept with what it leaves."""
    c = {"v": 1, "edits": {}, "added": [], "verified": []}
    steps = []
    for _ in range(14):
        what = rng.choice(["edit", "edit", "edit", "del", "add", "add", "bar", "change added", "drop added"])
        step = {"what": what, "id": "", "change": {}, "t": 0.0, "d": None, "on": True}
        if what in ("edit", "del"):
            step["id"] = rng.choice(ids)
            step["change"] = {"del": True} if what == "del" else change()
            notes.edit(c, step["id"], **({"delete": True} if what == "del" else step["change"]))
        elif what == "add":
            e = {"string": rng.randrange(1, 8), "fret": rng.randrange(0, 20), "tech": rng.choice(["", "h", "pm"])}
            if rng.random() < 0.3:
                e["midi"] = notes.midi_at(e["string"], e["fret"]) + 2
            step.update(change=e, t=rng.choice([rng.uniform(0, end), 1.0625, 2.0]), d=round(rng.uniform(0.1, 0.5), 3))
            step["id"] = notes.add(c, step["t"], e["string"], e["fret"], step["d"], e["tech"], e.get("midi"))
        elif what == "bar":
            step.update(t=rng.choice([1.234, 2.005, 4.0]), on=rng.random() < 0.7)
            notes.set_verified(c, step["t"], step["on"])
        elif c["added"]:
            step["id"] = rng.choice(c["added"])["id"]
            if what == "drop added":
                step["change"] = {"del": True}
                notes.edit(c, step["id"], delete=True)
            else:
                step["change"], step["d"] = change(), rng.choice([None, 0.75])
                notes.edit(c, step["id"], **step["change"], **({} if step["d"] is None else {"d": step["d"]}))
        else:
            continue
        steps.append(step)
    return c, steps


def shown(sn):
    out = {k: sn[k] for k in ("from", "to", "source", "mode", "tuning", "shown", "first")}
    out["notes"] = [{k: x[k] for k in CUT} for x in sn["notes"]]
    out["plan"] = {**sn["plan"], "retune": [{"string": s, "from_midi": x, "to_midi": y} for s, x, y in sn["plan"]["retune"]]}
    out["bars"] = sn["score"]["bars"] if sn["score"] else None
    return out


def view(song, a, b, c, mode, part="all"):
    """section_notes with the song's files swapped for made-up ones."""
    tab, tun, model = song
    keep = tabs.load, tabs.settings, tabs.song_tuning, notes.cached
    tabs.load, tabs.settings, tabs.song_tuning = lambda s: copy.deepcopy(tab), lambda s: {}, lambda s, t=None: tun
    notes.cached = lambda s: {"notes": model}
    try:
        sn = notes.section_notes({"song_id": "x", "cue": a, "end": b, "pitch_st": 0}, corrections=copy.deepcopy(c), mode=mode, part=part)
    finally:
        tabs.load, tabs.settings, tabs.song_tuning, notes.cached = keep
    return {"want": shown(sn), "ascii": notes.ascii_tab(sn)}


def tuning(strings, source):
    return {"strings": strings, "name": tabs.tuning_name(strings), "labels": tabs.labels(strings), "source": source}


def auto_case(i):
    strings, source = [([62, 57, 53, 48, 43, 38], "you"), ([63, 58, 54, 49, 44, 39], "songs.csv"), (list(tabs.STANDARD), "assumed"), ([64, 59, 55, 50, 45, 38], "you")][i % 4]
    model = heard(40)
    if i % 2 == 0:  # inside the record's strings, so its shapes can be shown
        model = [[t, d, max(m, 41), a] for t, d, m, a in model]
    tun, a, b = tuning(strings, source), 0.5, 7.0
    ids = [notes.note_id(x[0] + rng.choice([0, 0, 0.012, 0.03]), x[2]) for x in model]
    c, steps = corrected(ids, 8.0)
    if i % 4 == 0:  # an edit on the record's own tuning
        x = next(x for x in model if a < x[0] < b and strings[1] <= x[2] <= strings[1] + 20)
        c["edits"][notes.note_id(x[0], x[2])] = {"string": 2, "fret": x[2] - strings[1], "midi": x[2]}
    mode, part = ["recorded", "mine"][i // 4 % 2], ["all", "top"][i // 2 % 2]
    return {"heard": model, "tuning": tun, "corrections": c, "steps": steps, "from": a, "to": b, "mode": mode, "top": part == "top", **view((None, tun, model), a, b, c, mode, part)}


def tab_case(i):
    make.rng.seed(rng.random())
    while True:
        sc = make.random_score(3)
        try:
            k = tabs.pick_track(sc)
        except tabs.TabError:
            continue
        given = json.loads(json.dumps(sc))
        tab = tabs.keep(sc, k)
        tab["align"] = al = tabs.align(tab, [], None, nudge=0.5)
        if len(al["bars"]) <= 5 and len(tabs.section_score(0, 99, tab)["notes"]) > 8:
            break
    end = al["bars"][-1]["t1"]
    a, b = [(0.0, end + 1), (end * 0.2, end * 0.8)][i % 2]
    drawn = [n["id"] for bar in tabs.section_score(0, end + 1, tab)["bars"] for beat in bar["beats"] for n in beat["notes"]]
    c, steps = corrected(drawn, end)
    mode = ["recorded", "mine"][i // 2 % 2]
    tun = tuning(tab["tuning"], "file")
    return {"score": given, "align": al, "tuning": tun, "corrections": c, "steps": steps, "from": a, "to": b, "mine": mode == "mine", **view((tab, tun, None), a, b, c, mode)}


def finger_case():
    rows, pins, t = [], {}, 0.0
    for _ in range(16):
        for _ in range(rng.choice([1, 2, 3, 5])):
            m = rng.randrange(36, 86)
            if rng.random() < 0.3:
                s, f = rng.choice(notes.positions(m) or [(0, 1)])
                pins[len(rows)] = (7 - s, f)
            rows.append([round(t + rng.uniform(0, 0.025), 4), 0.3, m, rng.choice([0.6, 0.6, 0.4, 0.9])])
        t += rng.choice([0.1, 0.25])
    got = notes.fingering(rows, pins)
    placed = [None if x is None else {"string": x[0], "fret": x[1]} for x in (pins.get(i) for i in range(len(rows)))]
    return {"notes": rows, "pins": placed, "want": [x and {"string": x[0], "fret": x[1]} for x in got]}


def main():
    lists = []
    for _ in range(4):
        h = heard(60)
        lists.append({"heard": h, "ghosts": sorted(notes.ghosts(h)), "top": notes.top_line(h), "attacks": notes.attacks(h)})
    fits = []
    for st in (None, 0, -1, -2, 3):
        for strings in (tabs.OWNER, [62, 57, 53, 48, 43, 36], [63, 58, 54, 49, 44, 39]):
            plan = tabs.as_recorded(list(strings))
            fits.append({"strings": list(strings), "shift": st, "want": notes.fitting_mode(plan, st) or ""})
    data = {"lists": lists, "fits": fits, "fingers": [finger_case() for _ in range(4)], "autos": [auto_case(i) for i in range(8)], "tabs": [tab_case(i) for i in range(4)],
            "ids": [{"t": t, "midi": m, "want": notes.note_id(t, m)} for t, m in ((0, 40), (0.0005, 40), (1.0625, 64), (2.0015, 35), (59.9996, 50), (123.4565, 52), (0.05, 41))]}
    text = json.dumps(data, separators=(",", ":"))
    (HERE / "notes.json").write_text(text + "\n")
    print("notes", len(text), [(c["want"]["mode"], len(c["want"]["notes"]), sum(x["edited"] for x in c["want"]["notes"])) for c in data["autos"] + data["tabs"]])


if __name__ == "__main__":
    main()
