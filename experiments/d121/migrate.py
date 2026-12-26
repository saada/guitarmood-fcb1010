"""D121, once: each preset's tails, chorus and image out of TONE3000 and into an `fx` object for rigd.
The dB start from what the old preset measured (D30's verb-after.csv, D90's echo-ratio-after.csv); the
table's numbers move only where the comment says why: doc / rep / inf (docs/board-redesign.md), J = judgment.
  python experiments/d121/migrate.py BANK...    (rig.py's bank numbers; a migrated preset is left alone)"""
import csv, json, math, re, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
L = lambda m, s: {"tone_id": 88464, "model_id": m, "seconds": s}  # noqa: E731 - Lexicon 480L
HALL, LPLATE, SPLATE, CHAMBER = L(745818, 2.0), L(745821, 2.0), L(745826, 1.5), L(745820, 2.0)
SROOM, LROOM = L(745823, 1.0), L(745824, 2.0)
EMT = lambda s: {"tone_id": 84558, "model_id": 719211, "seconds": s}  # noqa: E731
SPRING = {"tone_id": 1732, "model_id": 80864, "seconds": 1.5}
BALLROOM = {"tone_id": 41442, "model_id": 207276, "seconds": 2.5}
R = {r["preset"]: float(r["wet_ratio_db"]) for r in csv.DictReader(open(REPO / "experiments/verb-after.csv")) if r["wet_ratio_db"]}
D = {(r["preset"], r["role"]): float(r["repeats_db"]) for r in csv.DictReader(open(REPO / "experiments/d90/echo-ratio-after.csv"))}


def first(stem, fb, role="echo"):
    """D90 measured every repeat together; rigd's delay.db is the first one."""
    return round(D[stem, role] - 10 * math.log10(1 / (1 - fb ** 2)), 1)


def verb(stem, ir, **kw):
    return {"ir": ir, "db": round(R.get(stem, -12.7), 1), **kw}


def side(db, ms=17, cents=4):
    return {"mode": "side", "ms": ms, "cents": cents, "db": db}


LEAD = {"level": {"db": 3.0, "mid_db": 1.5, "mid_hz": 900}}  # SW8's lift is levelled by measurement (level.py)


def lead(delay=None, double=True, **level):
    """The lead scene: louder, a mid push, the double off (centered), and its delay."""
    out = {"level": {**LEAD["level"], **level}}
    if double:
        out["double"] = {"on": False}
    if delay is not None:
        out["delay"] = delay
    return out


T = {  # stem: (fx, one amp instead of the same amp twice, why)
    "33-iw-clean": lambda s: ({
        "mod": {"mode": "tri", "rate_hz": 0.8}, "delay": {"on": True, "time": [350, 525], "feedback": 0.2, "db": first(s, .2), "low_cut_hz": 150},
        "reverb": verb(s, HALL, predelay_ms=20), "lead": lead({"db": first(s, .2) + 2}, False)}, False,
        "Chorus and delay on the cleans are documented (Thomann, the TC 2290); three-voice chorus and the 350/525 ms pair are judgment."),
    "34-images-and-words": lambda s: ({
        "delay": {"on": False, "time": [420, 560], "feedback": 0.35, "db": first(s, .3, "echo2"), "low_cut_hz": 150, "high_cut_hz": 7000},
        "reverb": verb(s, SROOM), "lead": lead({"db": -6, "duck_db": 4}, False)}, False,
        "Rhythm dry and the lead 'drenched in delay' (documented, Thomann): the lead's repeats are 3 dB up on before, stereo and ducked while playing (amount: judgment)."),
    "35-tot-clean": lambda s: ({
        "mod": {"mode": "tri", "rate_hz": 0.6, "mix": 0.35}, "delay": {"on": False, "time": 380, "feedback": 0.2, "db": first(s, .2), "low_cut_hz": 150},
        "reverb": verb(s, SPLATE), "lead": lead(None, False)}, False,
        "The record is mostly dry (documented, Boss): the delay loads off and SW9 brings it in; a light chorus and a short stereo plate."),
    "36-train-of-thought": lambda s: ({
        "double": side(-6, 19), "delay": {"on": False, "time": 462, "feedback": 0.3, "db": first(s, .3, "echo2"), "low_cut_hz": 150, "high_cut_hz": 6000},
        "reverb": verb(s, SROOM), "lead": lead({"db": -12, "duck_db": 4})}, False,
        "One head, one 4x12, mostly dry (documented, Boss): no offset, a side-only double, and a lead delay 2 dB lower than before."),
    "37-octavarium": lambda s: ({
        "delay": {"on": False, "time": 480, "feedback": 0.3, "db": first(s, .3, "echo2"), "low_cut_hz": 150, "high_cut_hz": 7000},
        "reverb": verb(s, SROOM), "lead": lead({"db": first(s, .3, "echo2"), "duck_db": 4}, False)}, False,
        "Two amps at the same instant; the lead's delay stays at its old level (the album's effects aren't documented)."),
    "00-maiden-heavy": lambda s: ({
        "delay": {"on": False, "time": 375, "feedback": 0.3, "db": first(s, .3, "echo2"), "low_cut_hz": 150, "high_cut_hz": 8000},
        "reverb": verb(s, LROOM), "lead": lead(None, False)}, False,
        "Two guitarists' rigs left and right at the same instant; the room in stereo; SW9 the Evil That Men Do delay."),
    "01-maiden-clean": lambda s: ({
        "mod": {"mode": "ce2", "rate_hz": 0.6, "width": 1.0}, "delay": {"time": 380, "feedback": 0.18, "db": first(s, .18), "low_cut_hz": 150, "high_cut_hz": 5000},
        "reverb": verb(s, EMT(1.6)), "lead": lead(None, False)}, False, "A light chorus (reported) now before the delay and a stereo plate; levels as before."),
    "02-maiden-acoustic": lambda s: ({
        "reverb": verb(s, SROOM), "delay": {"on": False, "time": 380, "feedback": 0.2, "db": -14, "low_cut_hz": 150}, "lead": lead(None, False)}, False,
        "The two body IRs at the same instant, a stereo room. SW9 has a quiet delay (not on the record)."),
    "03-van-halen-1": lambda s: ({
        "delay": {"on": False, "type": "tape", "time": 320, "feedback": 0.25, "db": first(s, .25)}, "reverb": verb(s, CHAMBER, predelay_ms=15), "lead": lead()}, True,
        "One guitar and the live chamber around it (documented, Landee): one amp now, not two cabs. rigd can't pan the dry guitar away from the chamber."),
    "04-van-halen-1984": lambda s: ({
        "double": side(-6, 14, 6), "delay": {"on": False, "time": 319, "feedback": 0.25, "db": first(s, .25), "low_cut_hz": 150, "high_cut_hz": 7000},
        "reverb": verb(s, SROOM), "lead": lead({})}, False,
        "A subtle Eventide out of both sides on every song (documented): a side-only double detuned a few cents replaces the 14.9 ms spread."),
    "05-def-leppard-pyromania": lambda s: ({
        "double": side(-4, 21), "delay": {"on": False, "time": 363, "feedback": 0.3, "db": first(s, .3), "low_cut_hz": 150, "high_cut_hz": 7000},
        "reverb": verb(s, LPLATE) | {"db": -18}, "lead": lead({})}, True,
        "Layered and mostly dry (reported): one amp and a side-only double instead of the same amp twice; the plate at half level."),
    "06-def-leppard-hysteria": lambda s: ({
        "double": side(-4, 19, 5), "delay": {"on": False, "time": [529, 706], "feedback": 0.25, "db": first(s, .25), "low_cut_hz": 150, "high_cut_hz": 7000},
        "reverb": verb(s, LPLATE), "lead": lead({})}, False,
        "About eight parts on the chorus, the Rockman's chorus off (documented): the double replaces spread and wobble."),
    "07-u2-streets": lambda s: ({
        "delay": {"time": [531, 357], "feedback": 0.2, "db": -4, "mod_ms": 0.3, "low_cut_hz": 120, "high_cut_hz": 9000},
        "reverb": verb(s, HALL) | {"db": -16}, "lead": lead(None, False)}, True,
        "The two delays are the riff (documented, amnesta): 6 dB up, close to the dry guitar, with the hall 4 dB down under them. The guitar itself is mono, as on the record."),
    "18-is-this-love": lambda s: ({
        "mod": {"mode": "ce1", "rate_hz": 0.6, "width": 0.5}, "delay": {"time": 489, "feedback": 0.25, "db": first(s, .25), "low_cut_hz": 150, "high_cut_hz": 6000},
        "reverb": verb(s, HALL), "lead": lead(None, False)}, True,
        "The split stacks, one dry and one through a short modulated delay (reported): one amp with a stereo chorus (`ce1`) for that, on at load. `jc120`, dry left and modulated right, cancels 12 dB at 100 Hz in mono (D121)."),
    "19-rule-the-world": lambda s: ({
        "mod": {"mode": "ce1", "rate_hz": 1.0, "width": 0.5}, "delay": {"time": 357, "feedback": 0.2, "db": first(s, .2), "low_cut_hz": 150, "high_cut_hz": 6000},
        "reverb": verb(s, LPLATE | {"seconds": 1.8}), "lead": lead(None, False)}, False, "A Boss chorus (inferred: `ce1`) on at load, no spread. The JC-120's own mode cancels 13 dB at 100 Hz in mono (D121)."),
    "20-every-breath": lambda s: ({
        "mod": {"mode": "jc120", "rate_hz": 0.5}, "delay": {"on": False, "time": 385, "feedback": 0.25, "db": first(s, .25), "low_cut_hz": 150},
        "reverb": verb(s, LPLATE), "lead": lead(None, False)}, True,
        "One JC-120 speaker straight, one chorused, hard left and right (documented, Mix): exactly this mode, on at load. No guitar delay on the record."),
    "21-hysteria-clean": lambda s: ({
        "mod": {"mode": "ce2", "rate_hz": 0.8, "mix": 0.4, "width": 1.0}, "delay": {"time": 421, "feedback": 0.25, "db": first(s, .25), "low_cut_hz": 150, "high_cut_hz": 7000},
        "reverb": verb(s, LPLATE), "lead": lead(None, False)}, False, "The Rockman's stereo chorus with its echo (documented for the unit): one modulator instead of three."),
    "22-this-charming-man": lambda s: ({
        "double": side(-8, 21), "mod": {"mode": "ce1", "rate_hz": 0.7, "depth": 0.3, "mix": 0.25},
        "delay": {"on": False, "time": 433, "feedback": 0.15, "db": first(s, .15), "low_cut_hz": 150}, "reverb": verb(s, SPRING), "lead": lead()}, False,
        "Many layers (reported) and a CE-1 (inferred): a quiet double, a very light chorus, the Twin's spring in stereo."),
    "08-comfortably-numb": lambda s: ({
        "mod": {"mode": "ce1", "rate_hz": 0.8, "depth": 0.5, "mix": 0.25, "width": 0.5}, "delay": {"time": [460, 460], "feedback": 0.45, "db": -15, "low_cut_hz": 150, "high_cut_hz": 7000},
        "reverb": verb(s, EMT(4.0), predelay_ms=30), "lead": lead({"db": first(s, .45), "duck_db": 3}, False)}, False,
        "A subtle long delay added in the mix (documented) is on at load, the lead's at the old level. The rotary beside the Hiwatt (documented) isn't in rigd; a slow light chorus stands in (judgment)."),
    "09-radiohead": lambda s: ({
        "delay": {"on": False, "type": "tape", "time": [360, 550], "feedback": 0.45, "db": first(s, .45), "high_cut_hz": 5000},
        "reverb": verb(s, BALLROOM), "lead": lead({}, False)}, False,
        "Jonny's tape echo left and Ed's DD-5 right (documented). rigd has one delay, so both are tape-voiced and Ed's always-on 440 ms wash is gone."),
    "10-nirvana": lambda s: ({
        "mod": {"on": False, "mode": "ce2", "rate_hz": 0.9, "depth": 0.9, "width": 0.5}, "delay": {"on": False, "time": 320, "feedback": 0.3, "db": first(s, .3), "low_cut_hz": 150, "high_cut_hz": 4000},
        "lead": lead({}, False)}, False, "The Small Clone (documented) is on SW7, deep, in place of the octaver; dry otherwise."),
    "11-djent": lambda s: ({
        "delay": {"on": False, "time": [400, 533], "feedback": 0.35, "db": first(s, .35), "low_cut_hz": 200, "high_cut_hz": 6000},
        "lead": lead({"duck_db": 5}, False)}, False, "Two rigs at the same instant; the lead has a ducked stereo delay."),
    "12-purple-rain": lambda s: ({
        "mod": {"mode": "ce2", "rate_hz": 0.6}, "delay": {"type": "bbd", "time": 300, "feedback": 0.45, "db": -15},
        "reverb": verb(s, EMT(5.0), predelay_ms=20) | {"db": -9}, "lead": lead({"db": first(s, .6) + 1, "duck_db": 3}, False)}, False,
        "Chorus (documented) and the DM-2 low (reported) are on for the opening, the plate 2.5 dB up (judgment); the lead's delay is at the old level."),
    "13-satan-full-rig": lambda s: ({"delay": {"on": False, "time": 400, "feedback": 0.35, "db": first(s, .35), "low_cut_hz": 200, "high_cut_hz": 6000}, "lead": lead({"duck_db": 4}, False)}, False, "Dry, as before; the delay comes with the lead."),
    "14-satan-50-modern": lambda s: ({"delay": {"on": False, "time": 400, "feedback": 0.35, "db": first(s, .35), "low_cut_hz": 200, "high_cut_hz": 6000}, "lead": lead({"duck_db": 4}, False)}, False, "Dry, as before; the delay comes with the lead."),
    "15-satan-50-low-tuned": lambda s: ({"delay": {"on": False, "time": 400, "feedback": 0.35, "db": first(s, .35), "low_cut_hz": 200, "high_cut_hz": 6000}, "lead": lead({"duck_db": 4}, False)}, False, "Dry, as before; the delay comes with the lead."),
    "16-satan-50-lead": lambda s: ({"delay": {"on": False, "time": 450, "feedback": 0.35, "db": first(s, .35), "low_cut_hz": 200, "high_cut_hz": 6000}, "lead": lead({"duck_db": 4}, False)}, False, "Dry at load, as before; the delay comes with the lead."),
    "17-stormblade": lambda s: ({"delay": {"on": False, "time": 400, "feedback": 0.35, "db": first(s, .35), "low_cut_hz": 200, "high_cut_hz": 6000}, "lead": lead({"duck_db": 4}, False)}, False, "Two mics on one cab at the same instant; the delay comes with the lead."),
    "23-whos-crying-now": lambda s: ({
        "delay": {"type": "tape", "time": 500, "feedback": 0.3, "db": first(s, .3), "duck_db": 3}, "reverb": verb(s, LPLATE) | {"db": -10.5}, "lead": lead(None, False)}, False,
        "Tape and an EMT (reported): ducked tape repeats, the plate a little louder (judgment). SW8 lifts it over the band."),
    "24-sweet-child": lambda s: ({
        "mod": {"on": False, "mode": "ce2", "rate_hz": 0.7, "mix": 0.35, "width": 0.5}, "delay": {"on": False, "time": 318, "feedback": 0.3, "db": first(s, .3), "low_cut_hz": 120, "high_cut_hz": 9000},
        "reverb": verb(s, LPLATE), "lead": lead(None, False)}, False, "SW7 is the verse's light chorus (reported); the 318 ms delay is Jungle's intro only (documented), so the lead leaves it off."),
    "25-crazy-train": lambda s: ({
        "double": side(-4, 20, 5), "mod": {"on": False, "mode": "flanger", "mix": 0.25, "feedback": 0.2, "width": 0.5},
        "delay": {"on": False, "time": 120, "feedback": 0.0, "db": -10, "balance": 1.0, "high_cut_hz": 8000}, "reverb": verb(s, LROOM), "lead": lead({})}, False,
        "Two takes left and right, a short AMS delay on the solo's right, a light flange (reported): the 380 ms delay was wrong. 120 ms is judgment; the source says only 'short'."),
    "26-master-of-puppets": lambda s: ({
        "double": side(-4, 18), "delay": {"on": False, "time": 400, "feedback": 0.25, "db": first(s, .25), "low_cut_hz": 150, "high_cut_hz": 7000},
        "reverb": verb(s, SROOM), "lead": lead({"duck_db": 3})}, True, "At least four rhythm parts and a short room (documented): one amp and a side-only double instead of the same amp twice."),
    "27-eruption": lambda s: ({
        "delay": {"on": False, "type": "tape", "time": 300, "feedback": 0.35, "db": first(s, .35)}, "reverb": verb(s, CHAMBER, predelay_ms=15), "lead": lead(None, False)}, True,
        "One amp and the live chamber; the EC-80 is for the ending only (documented), so it loads off and SW9 brings it in."),
    "28-pride-and-joy": lambda s: ({
        "delay": {"on": False, "type": "tape", "time": 476, "feedback": 0.2, "db": first(s, .2)}, "reverb": verb(s, EMT(2.0)), "lead": lead(None, False)}, False, "Two amps at the same instant, the EMT in stereo, no modulation (reported)."),
    "29-voodoo-child": lambda s: ({
        "delay": {"on": False, "type": "tape", "time": 341, "feedback": 0.2, "db": first(s, .2)}, "reverb": verb(s, EMT(2.0)), "lead": lead(None, False)}, False, "As before (no delay or modulation on the studio take, reported); the plate in stereo."),
    "30-bohemian-rhapsody": lambda s: ({
        "delay": {"on": False, "time": 417, "feedback": 0.25, "db": first(s, .25), "low_cut_hz": 150}, "reverb": verb(s, EMT(2.0)), "lead": lead(None, False)}, False, "The solo has no echo (reported): the lead leaves it off; the plate in stereo."),
    "31-whole-lotta-love": lambda s: ({
        "delay": {"on": False, "type": "tape", "time": 326, "feedback": 0.3, "db": first(s, .3)}, "reverb": verb(s, LROOM), "lead": lead(None, False)}, False, "The live room in stereo; the tape echo is the middle section's (documented)."),
    "32-back-in-black": lambda s: ({
        "delay": {"on": False, "time": 319, "feedback": 0.15, "db": first(s, .15), "low_cut_hz": 150}, "reverb": verb(s, SROOM | {"seconds": 2.0}), "lead": lead(None, False)}, False,
        "Two players left and right in a dead room, 'very careful with reverbs, delays' (documented): the image and nothing else."),
}
PHASE90 = {"rate_hz": 0.5, "depth": 1.0, "mix": 0.5, "note": "The MXR Phase 90, documented on the record (vhnd); rate, depth and mix are estimates."}
RETIRED = ("boost_on", "echo_on", "echo_ms", "echo_fb", "echo_mix", "echo_cutoff", "amb_mix", "echo2_mix", "verb_db")


def migrate(stem, knobs):
    f = REPO / f"rigs/{stem}.json"
    rig = json.loads(f.read_text())
    if "fx" in rig: return
    fx, one, why = T[stem](stem)
    for s in ("left", "right"):
        if s in rig:
            rig[s] = [b for b in rig[s] if b["role"] not in ("echo", "echo2", "ambience")]
            while rig[s][-1]["type"] == "insert": rig[s].pop()
    if one:
        for k in ("right", "split_after"): rig.pop(k)
        if isinstance(rig.get("voicing"), dict): rig["voicing"] = rig["voicing"]["left"]
    row = knobs.rows((REPO / "rigs/tone.csv").read_text()).get(stem, {})
    if stem[:2] in ("28", "30"):  # on at load = the sound's own pedal: SW8's slot 1 is for the lead alone
        rig["left"][0], rig["left"][1] = {"role": "boost", "type": "insert"}, rig["left"][0] | {"role": "drive", "enabled": True}
    keep = {} if one or stem[:2] in ("28", "30") or "boost_on" not in row else {"boost_on": row["boost_on"]}
    if one and "boost_on" in row: keep = {"boost_on": row["boost_on"]}
    params = {k: v for k, v in rig.get("params", {}).items() if not re.match("align|spread", k) and not (one and k.startswith("chainPan"))}
    rig.pop("params", None)
    if params: rig["params"] = params
    rig.pop("chorus", None)
    if stem[:2] in ("03", "04", "27"): rig["vibe"] = PHASE90
    rig["fx"] = {**fx, "note": why}
    rig["notes"] = rig.get("notes", "").rstrip() + (" Since D121 the effects are rigd's (`fx` below): this replaces any align, spread, chorus, "
                                                    "echo or room block and any SW7, SW8 or SW9 job named above.")
    f.write_text(json.dumps(rig, indent=2, ensure_ascii=False) + "\n")
    knobs.write_cells(stem, {c: keep.get(c) for c in RETIRED if c in row and c not in keep}
                      | ({c: None for c in ("r_amp_db", "r_cab_db") if c in row} if one else {}), REPO / "rigs/tone.csv")
    print(stem, fx)


if __name__ == "__main__":
    import knobs, rig as board
    banks = {int(a) for a in sys.argv[1:]}
    csvf = REPO / "rigs/tone.csv"
    lines = csvf.read_text().splitlines(keepends=True)
    new = [("delay_ms", "set ms"), ("delay_fb", "set 0-0.95"), ("delay_db", "set dB"), ("reverb_db", "set dB"), ("double_db", "set dB"),
           ("mod_mix", "set 0-1"), ("lead_db", "set dB"), ("lead_delay_db", "set dB")]
    if "delay_ms" not in lines[0]:
        lines[0] = lines[0].rstrip("\n") + "".join("," + c for c, _ in new) + "\n"
        lines[1] = lines[1].rstrip("\n") + "".join("," + u for _, u in new) + "\n"
        csvf.write_text("".join(lines))
    pcs = {pc for b, _, pc, _ in board.SONGS if b in banks}
    for stem in T:
        if int(stem[:2]) in pcs: migrate(stem, knobs)
