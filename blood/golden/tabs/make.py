"""Golden answers for blood/tabs, from tabs.py itself. Everything here is made up: no real song, no real tab.

    PYTHONPATH=<repo>:<repo>/guitarmood/src python make.py       (needs numpy)
"""

import json
import random
from pathlib import Path

import numpy as np

import tabs

HERE = Path(__file__).resolve().parent
rng = random.Random(11)
E = list(tabs.STANDARD)
TECHS = ["hp", "sl", "pm", "lr", "~", "x", "NH", "r", "pb"]


def note(s, f, tie=False, techs=(), bend=0.0):
    return {"s": s, "f": f, "tie": tie, "techs": list(techs), "bend": bend}


def beat(q, dur, notes=(), **kw):
    return tabs._beat(q, dur, kw.pop("value", 8), notes=notes, **kw)


def master(ts=(4, 4), open_=False, close=0, alt=(), marker=""):
    return {"ts": list(ts), "open": open_, "close": close, "alt": list(alt), "marker": marker}


def score(bars, tracks, tempo=120.0, title="Bench"):
    return {"title": title, "artist": "Nobody \"at all\" é", "tempo": float(tempo), "bars": bars, "tracks": tracks}


def track(name, bars, tuning=E, capo=0, percussion=False):
    return {"name": name, "tuning": list(tuning), "capo": capo, "percussion": percussion, "bars": bars}


def random_bar(ts, strings, rest=0.1, tempo=0.05):
    out, q, full = [], 0.0, ts[0] * 4.0 / ts[1]
    while q < full - 1e-6:
        value, dots, tup = rng.choice([(4, 0, None), (8, 0, None), (8, 1, None), (16, 0, None), (8, 0, [3, 2]), (16, 0, [5, 4])])
        d = tabs._dur(value, dots, tup)
        ns = [] if rng.random() < rest else [
            note(s, rng.randrange(0, 20), rng.random() < 0.15, rng.sample(TECHS, rng.choice([0, 0, 1, 2])), rng.choice([0.0, 0.0, 0.0, 1.0, 1.5]))
            for s in rng.sample(range(1, strings + 1), rng.choice([1, 1, 2, 3]))]
        out.append(tabs._beat(q, d, value, dots, tup, not ns, False, rng.sample(["T", "tp"], rng.choice([0, 0, 1])), ns,
                              rng.choice([90, 132.5, 171]) if rng.random() < tempo else None))
        q += d
    return out


def random_score(n):
    masters = [master(rng.choice([(4, 4), (7, 8), (3, 4), (5, 4)]), rng.random() < 0.2, rng.choice([0, 0, 0, 0, 2, 3]),
                      rng.choice([[], [], [], [1], [2], [1, 3]]), rng.choice(["", "", "Solo"])) for _ in range(n)]
    drop = [62, 57, 53, 48, 43, 36]
    tun = rng.choice([E, drop, list(tabs.OWNER)])
    ts = []
    for name, t, perc in [("Gtr. 1", tun, False), ("Lead", tun, False), ("Guitar solo", tun, False), ("Bass", [43, 38, 33, 28], False),
                          ("Lap Steel", tun, False), ("Drums", E, True)][:rng.randrange(2, 7)]:
        ts.append(track(name, [random_bar(m["ts"], len(t)) if rng.random() < 0.55 else [] for m in masters][:n - rng.randrange(2)], t,
                        rng.choice([0, 0, 2]) if name == "Gtr. 1" else 0, perc))
    return score(masters, ts, rng.choice([120.0, 97.3, 0.0]))


def kept_case(sc, ask=None, prefer=""):
    given = json.loads(json.dumps(sc))
    empty = {"score": given, "ask": ask, "prefer": prefer, "track": None, "tab": None, "order": [], "timeline": [], "attacks": [], "seconds": []}
    try:
        k = tabs.pick_track(sc, ask, prefer)
    except tabs.TabError:
        return empty
    tab = tabs.keep(sc, k, "x.gp")
    tl = tabs.timeline(tab)
    at = tabs.attacks(tab, tl)
    ask_q = [(rng.randrange(len(tl)), rng.choice([0.0, 0.3, 1.0, 2.7, 4.0, 6.5])) for _ in range(20)] if tl else []
    shown = json.loads(json.dumps(tab))
    for b in shown["bars"]:
        b["tempos"] = [{"q": q, "bpm": bpm} for q, bpm in b["tempos"]]
    return {**empty, "track": k, "tab": shown, "order": tabs.play_order(tab["bars"]),
            "timeline": [{**t, "pts": [{"q": q, "bpm": b} for q, b in t["pts"]]} for t in tl], "attacks": at,
            "seconds": [{"p": p, "q": q, "want": tabs.tab_seconds(tl[p], q)} for p, q in ask_q]}


def model():
    rounds = [(x, d) for d in (1, 3, 4, 6) for x in
              [0.0, 0.5, 2.5, 0.05, 0.15, 0.25, 0.35, 1.005, 2.675, 0.00005, 0.00015, 0.12345, -0.12345, -0.00001, 300.00005, 0.0625, 0.8125, 0.0000005]
              + [rng.uniform(-400, 400) for _ in range(60)] + [rng.randrange(10 ** 7) / 10 ** (d + 1) for _ in range(60)]]
    names = ["", " ", "E standard", "e STANDARD", "C standard", "C# standard", "C#", "Eb", "EB standard", "Db", "B standard (7)", "B (7)", "Drop D",
             "drop  c#", "Drop Db", "Drop A (7)", "Drop", "Drop H", "Dropped D", "D A D G B E", "D,A,D,G,B,E", "E A D G B", "B E A D G B E",
             "C G D G B E A D G", "DADGBE", "E standardized", "Eb tuning", "Eb tuning down a half", "standard", "seven string A", "A 7", "E7", "F standard",
             "F# standard", "G standard", "Bb standard", "a", "b", "Ab standard", "D A D F# A D", "D a d f A D", "7", "Drop B seven", "Open G", "E\tstandard",
             "C# F# B E G# C#", "Fb", "B#", "D  standard ", "E A D G", "E A D X"]
    tunings = [[m + k for m in b] for b in (E, list(tabs.OWNER)) for k in range(-6, 3)]
    tunings += [[m + k for m in b[:-1]] + [b[-1] + k - 2] for b in (E, list(tabs.OWNER)) for k in range(-4, 2)]
    tunings += [[43, 38, 33, 28], [64, 59, 55, 50, 45], [62, 57, 54, 50, 45, 38], [64, 59, 55, 50, 45, 39], [66, 61, 57, 52, 47, 42, 37, 32]]
    planned = []
    for _ in range(400):
        mine = rng.choice([list(tabs.OWNER), E])
        n = rng.choice([4, 5, 6, 6, 7])
        k = rng.randrange(0, max(1, len(mine) - n + 1))
        record = [m + rng.choice([-5, -2, -1, 0, 1, 2]) for m in mine[k:k + n]]
        plan = tabs.as_recorded(record, mine)
        if plan:
            plan = {**plan, "retune": [{"string": s, "from_midi": a, "to_midi": b} for s, a, b in plan["retune"]]}
        planned.append({"record": record, "mine": mine, "plan": plan, "nearest": [tabs._nearest_string(m, mine) for m in record]})
    songs = []
    keep_settings, keep_row = tabs.settings, tabs._songs_row
    for tab, owner_says, row in [(None, "", None), ([62, 57, 53, 48, 43, 38], "Eb", None), (None, "Drop D", ("x", "Eb", 0)), (None, "nonsense", ("x", "Eb", -2)),
                                 (None, "", ("x", "", -2)), (None, "", ("x", "?", 0)), (None, "", ("x", "B standard (7)", 0))]:
        tabs.settings = lambda _: {"tuning": owner_says}
        tabs._songs_row = lambda _: row and {"song": row[0], "tuning": row[1], "record_st": str(row[2])}
        songs.append({"tab": tab, "by_owner": owner_says, "row": row and {"song": row[0], "tuning": row[1], "record_st": row[2]},
                      "want": tabs.song_tuning("x", {"tuning": tab} if tab else {})})
    tabs.settings, tabs._songs_row = keep_settings, keep_row
    others = ["Keys", "Key", "Keysmith", "Monkeys", "Synth pad", "synthesizer", "my synth", "Vocals", "VOX", "Bass", "Bassoon", "Contrabass", "Lap Steel",
              "lapsteel", "lap  steel", "Drums", "Drum kit", "Drumline", "Strings", "String", "Guitar", "Lead Gtr", "Choir_1", "Choir 1", "Voice", "Voices", ""]
    kept = [kept_case(random_score(rng.randrange(2, 4))) for _ in range(4)]
    kept.append(kept_case(random_score(3), 1))
    kept.append(kept_case(random_score(3), 9))
    kept.append(kept_case(random_score(4), -1))
    kept.append(kept_case(random_score(4), None, "Lead"))
    kept.append(kept_case(score([master()], [track("Guitar", [[]])])))
    solo = [[beat(0, 1, [note(1, 5)])]]
    kept.append(kept_case(score([master() for _ in range(6)], [track("Guitar", solo * 2 + [[]] * 3 + solo), track("Lead", [[]] * 2 + solo + [[]] * 3),
                                                              track("Fills", [[]] * 2 + solo * 2 + [[]] * 2), track("Synth", solo * 6)]), 0))
    return {"round": [{"x": x, "digits": d, "want": round(x, d)} for x, d in rounds],
            "named": [{"name": n, "want": (lambda t: list(t) if t else None)(tabs.named(n))} for n in names],
            "spelled": [{"tuning": t, "name": tabs.tuning_name(t), "labels": tabs.labels(t)} for t in tunings],
            "planned": planned, "songs": songs, "others": [{"name": n, "want": bool(tabs.re.search(tabs.OTHER, n))} for n in others], "kept": kept}


# ---- the alignment
def song(n, tempo=120.0, tempos=None):
    """A guitar part no two bars of which are alike, its tempo changing where `tempos` {bar: bpm} says."""
    bars = []
    for k in range(n):
        q, out = 0.0, []
        while q < 4.0:
            d = rng.choice([0.5, 0.5, 1.0, 0.25])
            d = min(d, 4.0 - q)
            ns = [] if rng.random() < 0.12 else [note(rng.randrange(1, 7), rng.randrange(0, 13))]
            out.append(tabs._beat(q, d, int(4 / d) if d in (0.25, 0.5, 1.0) else 4, notes=ns, tempo=(tempos or {}).get(k) if q == 0 else None))
            q += d
        bars.append(out)
    return score([master() for _ in range(n)], [track("Guitar", bars)], tempo)


def record(tab, warp, drop=0.2, junk=0.15, late=0.0, jitter=0.012):
    out = []
    for a in tabs.attacks(tab):
        if rng.random() > drop:
            t = warp(a["ts"]) + late + rng.gauss(0, jitter)
            out.append([round(t, 4), 0.2, a["midi"] + rng.choice([0, 0, 0, 12]), round(rng.uniform(0.3, 0.9), 3)])
    end = max(x[0] for x in out)
    out += [[round(rng.uniform(0, end), 4), 0.1, rng.randrange(36, 84), round(rng.uniform(0.2, 0.6), 3)] for _ in range(int(len(out) * junk))]
    return sorted(out)


def stem(length, hits):
    x = np.zeros(length, dtype=np.float32)
    for h in hits:
        for j in range(400):
            if h["at"] + j >= length:
                break
            x[h["at"] + j] = h["amp"] * (1.0 - j / 400.0) * (1.0 if j // 8 % 2 == 0 else -1.0)
    return x


def drums(want, sr, when, lag=0.0):
    """Drums on every beat of the aligned bars, `when(bar)` s away from them, and tabs.py's answer."""
    hits = []
    for b in want["bars"]:
        for h in range(4):
            t = b["t0"] + (b["t1"] - b["t0"]) * h / 4 + when(b["p"]) + lag
            if t > 0:
                hits.append({"at": int(t * sr), "amp": rng.choice([0.5, 0.75, 1.0])})
    length = int((want["bars"][-1]["t1"] + 1) * sr)
    x = stem(length, hits)
    lines = [b["t0"] + lag for b in want["bars"] if b["n"]]
    got = tabs.drum_lag(x, sr, lines)
    if want["method"] == "notes+sections":
        al = tabs._sections_onto_drums(want, x, sr, lag)
    elif want["method"] == "notes+clock" and got is not None:
        al = {**tabs.shift_alignment(want, got), "method": want["method"] + "+drums", "drums_ms": round(got * 1000, 1)}
    else:
        al = want
    return {"sr": sr, "length": length, "hits": hits, "lag": lag, "bars": lines, "want_lag": got, "want": al}


def align_case(name, sc, warp, beats=False, nudge=0.0, song_len=None, hit=None, silent=False, **kw):
    given = json.loads(json.dumps(sc))
    tab = tabs.keep(sc, tabs.pick_track(sc))
    heard = [] if silent else record(tab, warp, **kw)
    bt = [round(warp(tb["s0"] + (tb["s1"] - tb["s0"]) * j / 4) + rng.gauss(0, 0.01), 4) for tb in tabs.timeline(tab) for j in range(4)] if beats else []
    want = tabs.align(tab, heard, bt, song_len, nudge)
    out = {"name": name, "score": given, "heard": [[float(v) for v in h] for h in heard], "beats": bt, "song_len": song_len, "nudge": nudge, "want": want,
           "drums": drums(want, 4000, *hit) if hit else None}
    print(name, want["method"], want["offset"], want["scale"], want["error_ms"], want["found"], out["drums"] and out["drums"]["want"].get("drums_ms"))
    return out


def breathing(lead, k, amount):
    import math
    return lambda s: lead + k * s + amount * math.sin(s / 7.0)


def sections(parts, lead):
    """Tab seconds -> record seconds where each stretch (until, factor) runs at its own rate."""
    def warp(s):
        t, a = lead, 0.0
        for until, f in parts:
            if s <= until:
                return t + (s - a) * f
            t += (until - a) * f
            a = until
        return t + (s - a) * parts[-1][1]
    return warp


def main():
    aligned = [
        align_case("click", song(28), lambda s: 5.3 + s, late=0.03, hit=(lambda p: 0.0,)),
        align_case("click, drums at random", song(20), lambda s: 2.0 + 1.02 * s, hit=(lambda p: rng.uniform(-0.12, 0.12),)),
        align_case("breathing, on a grid", song(30, 104.0, {12: 126.0}), breathing(6.0, 1.04, 0.12), beats=True, nudge=0.015),
        align_case("breathing", song(14), breathing(1.0, 0.95, 0.1), song_len=80.0),
        align_case("sections", song(96, 120.0, {0: 120.0, 24: 140.0, 48: 110.0, 72: 131.0}), sections([(48.0, 1.03), (89.0, 0.975), (141.0, 1.025), (999.0, 0.98)], 4.0),
                   drop=0.1, hit=(lambda p: -0.02 - 0.0002 * p, 0.05)),
        align_case("the tab starts before the record", song(14), lambda s: s - 3.0),
        align_case("eight bars, too few to judge", song(4), lambda s: 1.5 + s),
        align_case("no notes heard", song(3), lambda s: s, silent=True, nudge=1.25),
    ]
    for name, data in (("model", model()), ("align", {"cases": aligned})):
        text = json.dumps(data, separators=(",", ":"))
        (HERE / f"{name}.json").write_text(text + "\n")
        print(name, len(text))


if __name__ == "__main__":
    main()
