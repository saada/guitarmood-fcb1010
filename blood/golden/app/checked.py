"""A song whose tab was checked against its record (`listen tab-check`), as Notes, Learn and Gig get it, without a window: the mended notes, the
owner's edit over one, a check of an older tab, and no check. All made up, in a home of its own.

    python golden/app/checked.py APP SCRATCH     (from blood/; SCRATCH is made anew)
"""

import json
import subprocess
import sys
from pathlib import Path

import gig_world

APP, SCRATCH = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
REPO, SONG = Path(__file__).resolve().parents[3], "made-alpha"
wrong = checks = 0


def ok(what, good, more=""):
    global wrong, checks
    checks += 1
    wrong += not good
    if not good:
        print("WRONG", what, more)


def check_file(stems, notes, stale=False):
    """tab.checked.json as the check writes it: the first note a semitone up, the second 90 ms late, the third in doubt, the fourth not sure."""
    at = (stems / "tab.json").stat()
    out = []
    for k, n in enumerate(notes[:4]):
        s = {"t": n["t"], "d": n["d"], "midi": n["midi"], "string": n["string"], "level": 0.8, "bend": [], "id": n["id"], "fret": n["fret"], "techs": [], "height": 0.0, "held": []}
        x = {"note": s, "says": ("pitch", "moved", "gone", "unsure")[k], "fixed": k < 2, "hints": []}
        if k == 0:
            s["midi"], s["fret"], x["was"] = n["midi"] + 1, n["fret"] + 1, n["midi"]
        if k == 1:
            s["t"], x["by_ms"] = round(n["t"] + 0.09, 4), 90.0
        out.append(x)
    (stems / "tab.checked.json").write_text(json.dumps({"version": 1, "stamp": [at.st_size, at.st_mtime_ns + stale], "voices": ["basic-pitch"], "notes": out}))


def main():
    home = SCRATCH
    home.mkdir(parents=True)
    gig_world.make(home, str(APP), REPO)
    shorts, stems = home / "Music/fcb-rig/shorts", home / "Projects/shorts/records/stems" / SONG
    s = {"name": "Alpha", "record": str(home / f"Projects/shorts/records/{SONG}.flac"), "cue": 0.0, "first_note": 0.5, "end": 18.0, "id": "alpha"}
    (shorts / "sections/alpha.json").write_text(json.dumps(s))
    (shorts / "section.json").write_text(json.dumps(s))

    def notes(do="notes", **more):
        r = subprocess.run([str(APP), "songs", "one", str(REPO), json.dumps({"do": do, "song": SONG, **more})], env={"HOME": str(home), "PATH": "/usr/bin", "SHORTS_NO_WORKER": "1"},
                           capture_output=True, text=True, check=True)
        r = json.loads(r.stdout)
        assert not r["error"], r
        return r

    gig = lambda: gig_world.song(str(APP), REPO, home, SONG)
    drawn = lambda r: {n["id"]: (n, b["t"]) for bar in r["notes"]["bars"] for b in bar["beats"] for n in b["notes"]}
    was, was_gig = notes(), gig()
    ns = was["notes"]["notes"]
    ok("the made-up tab has notes", len(ns) > 6, len(ns))
    a, b, c, d = (n["id"] for n in ns[:4])
    of = lambda packet, i: next(x for x in packet["notes"] if x["id"] == i)
    tab = (stems / "tab.json").read_bytes()
    check_file(stems, ns)
    r, g = notes(), gig()
    for name, x in (("Notes", of(r["notes"], a)), ("what Learn plays", of(r["view"], a)), ("Gig", of(g, a))):
        ok(f"{name}: the mended pitch", (x["midi"], x["fret"]) == (ns[0]["midi"] + 1, ns[0]["fret"] + 1) and x["di"] == ns[0]["di"] + 1, x)
    for name, x in (("Notes", of(r["notes"], b)), ("what Learn plays", of(r["view"], b)), ("Gig", of(g, b))):
        ok(f"{name}: the mended time", abs(x["t"] - ns[1]["t"] - 0.09) < 1e-6, x)
    way = {x["id"]: x for x in g["view"]["tab"]}
    ok("Gig's highway has both", way[a]["fret"] == ns[0]["fret"] + 1 and abs(way[b]["t"] - ns[1]["t"] - 0.09) < 1e-6, (way[a], way[b]))
    dr = drawn(r)
    ok("it's drawn there", dr[a][0]["f"] == ns[0]["fret"] + 1 and abs(dr[b][1] - ns[1]["t"] - 0.09) < 1e-6 and dr[a][0].get("mended") and dr[b][0].get("mended"), (dr[a], dr[b]))
    ok("only the note the record speaks against is dim", [i for i, (n, _) in dr.items() if n.get("doubt")] == [c], [i for i, (n, _) in dr.items() if n.get("doubt")])
    ok("tab.json is as it was", (stems / "tab.json").read_bytes() == tab)
    # moving the whole tab keeps the check
    notes("notes-move", by=20)
    x = of(notes()["notes"], b)
    ok("a tab moved 20 ms keeps its mends", abs(x["t"] - ns[1]["t"] - 0.11) < 1e-6, x)
    notes("notes-move", by=-20)
    # the owner's edit, as Notes sends it
    notes("notes-correct", title="a", edit={"id": a, "string": ns[0]["string"], "fret": ns[0]["fret"], "midi": ns[0]["midi"]})
    r, g = notes(), gig()
    x = of(r["notes"], a)
    ok("the owner's edit puts the written note back", x["midi"] == ns[0]["midi"] and x["edited"] and "mended" not in x and of(g, a)["midi"] == ns[0]["midi"], x)
    ok("and only that one", of(r["notes"], b).get("mended"), of(r["notes"], b))
    (stems / "notes.corrections.json").unlink()
    check_file(stems, ns, stale=True)
    ok("a check of another tab.json says nothing", json.dumps(notes()["notes"]) == json.dumps(was["notes"]) and gig() == was_gig)
    (stems / "tab.checked.json").unlink()
    ok("without the check all is as before", json.dumps(notes()["notes"]) == json.dumps(was["notes"]) and gig() == was_gig)
    print(f"{checks} checks, {wrong} wrong")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
