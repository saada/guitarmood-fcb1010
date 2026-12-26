"""tabs.py (experiments D107): a real tab read from Guitar Pro 6/7 (score.gpif), GP3-5 (PyGuitarPro, in
tabs.py's own uv environment) and MusicXML, its repeats unrolled, laid on the record's clock, the song's
tuning and the two ways to play a record tuned off the owner's B E A D G B E, and NOTES on top of it."""

import io
import json
import math
import random
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from guitarmood.board import qr  # noqa: F401 - puts the rig repo on sys.path

import notes  # noqa: E402
import studio  # noqa: E402
import tabs  # noqa: E402

FIX = Path(__file__).with_name("fixtures")
C_STD = [60, 55, 51, 46, 41, 36]


# ---------------------------------------------------------------- a Guitar Pro 7 file, written here
def gpif(bars, tuning_low_high=(36, 41, 46, 51, 55, 60), tempo=100, title="Bench", masters=None):
    """A minimal score.gpif: one track; bars = [[beat]] with beat = (NoteValue, dots, tuplet, [(string 1 = high, fret,
    {prop: value} | flags)]) or (value, dots, tuplet, None) for a rest. masters: per bar {time, repeat, alt, section}."""
    n_str = len(tuning_low_high)
    rh, nb, bt, vc, br, mb = [], [], [], [], [], []
    rid = {}
    for k, bar in enumerate(bars):
        bids = []
        for value, dots, tup, ns in bar:
            key = (value, dots, tup)
            if key not in rid:
                rid[key] = len(rh)
                rh.append(f'<Rhythm id="{rid[key]}"><NoteValue>{value}</NoteValue>'
                          + (f'<AugmentationDot count="{dots}"/>' if dots else "")
                          + (f'<PrimaryTuplet num="{tup}" den="2"/>' if tup else "") + "</Rhythm>")
            nids = []
            for s, f, extra in ns or []:
                props = [f'<Property name="String"><String>{n_str - s}</String></Property>',
                         f'<Property name="Fret"><Fret>{f}</Fret></Property>']
                inner = ""
                for kk, vv in (extra or {}).items():
                    if kk == "tie":
                        inner += '<Tie origin="false" destination="true"/>'
                    elif kk == "vibrato":
                        inner += "<Vibrato>Slight</Vibrato>"
                    elif kk == "Slide":
                        props.append(f'<Property name="Slide"><Flags>{vv}</Flags></Property>')
                    elif kk == "bend":
                        props += ['<Property name="Bended"><Enable/></Property>',
                                  '<Property name="BendOriginValue"><Float>0</Float></Property>',
                                  f'<Property name="BendDestinationValue"><Float>{vv}</Float></Property>']
                    elif kk == "HarmonicType":
                        props.append(f'<Property name="HarmonicType"><HType>{vv}</HType></Property>')
                    else:
                        props.append(f'<Property name="{kk}"><Enable/></Property>')
                nids.append(str(len(nb)))
                nb.append(f'<Note id="{len(nb)}">{inner}<Properties>{"".join(props)}</Properties></Note>')
            bids.append(str(len(bt)))
            bt.append(f'<Beat id="{len(bt)}"><Rhythm ref="{rid[key]}"/>' + (f"<Notes>{' '.join(nids)}</Notes>" if nids else "") + "</Beat>")
        vc.append(f'<Voice id="{k}"><Beats>{" ".join(bids)}</Beats></Voice>')
        br.append(f'<Bar id="{k}"><Voices>{k} -1 -1 -1</Voices></Bar>')
        m = (masters or {}).get(k, {})
        rep = m.get("repeat")
        mb.append("<MasterBar>" + f"<Time>{m.get('time', '4/4')}</Time>"
                  + (f'<Repeat start="{str(rep[0]).lower()}" end="{str(rep[1]).lower()}" count="{rep[2]}"/>' if rep else "")
                  + (f"<AlternateEndings>{m['alt']}</AlternateEndings>" if m.get("alt") else "")
                  + (f"<Section><Text>{m['section']}</Text></Section>" if m.get("section") else "")
                  + f"<Bars>{k}</Bars></MasterBar>")
    return (f"<GPIF><Score><Title>{title}</Title><Artist>Test</Artist></Score>"
            "<MasterTrack><Tracks>0</Tracks><Automations><Automation><Type>Tempo</Type><Linear>false</Linear><Bar>0</Bar>"
            f"<Position>0</Position><Value>{tempo} 2</Value></Automation></Automations></MasterTrack>"
            '<Tracks><Track id="0"><Name>Guitar</Name><Properties><Property name="Tuning"><Pitches>'
            + " ".join(map(str, tuning_low_high)) + "</Pitches></Property></Properties></Track></Tracks>"
            f"<MasterBars>{''.join(mb)}</MasterBars><Bars>{''.join(br)}</Bars><Voices>{''.join(vc)}</Voices>"
            f"<Beats>{''.join(bt)}</Beats><Notes>{''.join(nb)}</Notes><Rhythms>{''.join(rh)}</Rhythms></GPIF>").encode()


RIFF = [  # C standard: palm-muted eighths, a hammer, a slide, a dotted eighth, a full bend tied over, a triplet
    [("Eighth", 0, 0, [(6, 0, {"PalmMuted": 1})]), ("Eighth", 0, 0, [(6, 0, {"PalmMuted": 1})]),
     ("Eighth", 0, 0, [(6, 3, None), (5, 5, None)]), ("Eighth", 0, 0, [(6, 0, {"PalmMuted": 1})]),
     ("16th", 0, 0, [(5, 3, {"HopoOrigin": 1})]), ("16th", 0, 0, [(5, 5, None)]), ("Eighth", 0, 0, [(4, 5, {"Slide": 2})]),
     ("Eighth", 1, 0, [(4, 7, None)]), ("16th", 0, 0, None)],
    [("Half", 0, 0, [(3, 9, {"bend": 100, "vibrato": 1})]), ("Quarter", 0, 0, [(3, 9, {"tie": 1})]),
     ("Eighth", 0, 3, [(2, 8, None)]), ("Eighth", 0, 3, [(2, 10, None)]), ("Eighth", 0, 3, [(1, 12, {"HarmonicType": "Natural"})])],
]


def write_gp(path, xml):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Content/score.gpif", xml)
    return path


def bcfz(data):
    """GP6's container, written with literal runs only (what tabs.bcfz reads back)."""
    bits = []
    for i in range(0, len(data), 3):
        chunk = data[i:i + 3]
        bits += [0] + [(len(chunk) >> k) & 1 for k in range(2)]
        for byte in chunk:
            bits += [(byte >> (7 - k)) & 1 for k in range(8)]
    bits += [0] * (-len(bits) % 8)
    out = bytes(int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))
    return b"BCFZ" + len(data).to_bytes(4, "little") + out


def bcfs(name, payload, sector=0x1000):
    n = -(-len(payload) // sector)
    d = bytearray(sector * (2 + n))
    d[sector:sector + 4] = (2).to_bytes(4, "little")
    d[sector + 4:sector + 4 + len(name)] = name.encode()
    d[sector + 0x8C:sector + 0x90] = len(payload).to_bytes(4, "little")
    for k in range(n):
        d[sector + 0x94 + 4 * k:sector + 0x98 + 4 * k] = (2 + k).to_bytes(4, "little")
        d[(2 + k) * sector:(2 + k) * sector + min(sector, len(payload) - k * sector)] = payload[k * sector:(k + 1) * sector]
    return b"BCFS" + bytes(d)


@pytest.fixture
def gp_file(tmp_path):
    return write_gp(tmp_path / "riff.gp", gpif(RIFF, masters={0: {"repeat": (True, True, 2), "section": "Riff"}}))


def test_a_guitar_pro_7_file_keeps_its_tuning_notes_durations_and_techniques(gp_file):
    sc = tabs.read(gp_file)
    assert sc["title"] == "Bench" and sc["tempo"] == 100
    tab = tabs.keep(sc, 0, gp_file)
    assert tab["tuning"] == C_STD and tabs.tuning_name(tab["tuning"]) == "C standard"
    b0, b1 = tab["bars"][0]["beats"], tab["bars"][1]["beats"]
    assert [b["q"] for b in b0] == [0, 0.5, 1.0, 1.5, 2.0, 2.25, 2.5, 3.0, 3.75]
    assert b0[0]["notes"][0] == {"s": 6, "f": 0, "tie": False, "techs": ["pm"], "bend": 0.0, "midi": 36}
    assert b0[4]["notes"][0]["techs"] == ["h"] and b0[6]["notes"][0]["techs"] == ["/"]  # hammer up to 5; a slide up to 7
    assert b0[7]["dots"] == 1 and b0[7]["dur"] == 0.75 and b0[8]["rest"]
    bend = b1[0]["notes"][0]
    assert bend["bend"] == 2.0 and "~" in bend["techs"]  # a full bend: two semitones
    assert b1[1]["notes"][0]["tie"] and b1[1]["notes"][0]["midi"] == 51 + 9
    assert [b["tup"] for b in b1[2:]] == [[3, 2]] * 3 and abs(sum(b["dur"] for b in b1[2:]) - 1.0) < 1e-5
    assert "NH" in b1[4]["notes"][0]["techs"]
    assert tab["bars"][0]["marker"] == "Riff" and tab["bars"][0]["open"] and tab["bars"][0]["close"] == 2


def test_a_guitar_pro_6_file_is_read_from_its_compressed_file_system(tmp_path):
    xml = gpif(RIFF)
    p = tmp_path / "riff.gpx"
    p.write_bytes(bcfz(bcfs("score.gpif", xml)))
    assert tabs.gpx_file(p.read_bytes(), "score.gpif") == xml
    sc = tabs.read(p)
    assert tabs.keep(sc, 0)["bars"][1]["beats"][0]["notes"][0]["bend"] == 2.0


def test_a_track_that_names_no_capo_has_none():
    """The capo of one track of a .gp file never moves the next track's pitches."""
    xml = gpif(RIFF).decode()
    a, b = xml.index("<Track "), xml.rindex("</Tracks>")
    track = xml[a:b]
    with_capo = track.replace('<Property name="Tuning">', '<Property name="CapoFret"><Fret>3</Fret></Property><Property name="Tuning">', 1)
    assert with_capo != track
    assert [t["capo"] for t in tabs.read_gpif(xml[:a] + with_capo + track + xml[b:])["tracks"]] == [3, 0]


def test_a_guitar_pro_5_file_through_pyguitarpro():
    """The bench riff (experiments/d107/make_tab.py) through tabs.py's own environment: two tracks, the
    rhythm one picked (most notes), C standard, the repeat and the tempo change kept."""
    if not shutil.which("uv"):
        pytest.skip("no uv")
    out = subprocess.run(["uv", "run", "--quiet", str(Path(tabs.__file__)), "tracks", str(FIX / "d107-riff.gp5")],
                         capture_output=True, text=True, timeout=300, check=False)
    if out.returncode != 0 and "tabs:" not in out.stderr:
        pytest.skip(f"PyGuitarPro not installable here: {out.stderr.strip()[-200:]}")
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert [t["name"] for t in r["tracks"]] == ["Lead guitar", "Rhythm guitar"] and r["pick"] == 1
    assert r["tracks"][1]["tuning_name"] == "C standard" and r["tracks"][1]["notes"] > 60

# Writes made-up Guitar Pro files with PyGuitarPro and reads them with tabs.py. A song = bars of voices of beats of
# {string: fret, or "t" for a tied note}; None is an empty beat, which takes no time. Prints every fret read.
TIES = r"""
import json, sys
import guitarpro as gp
sys.path.insert(0, sys.argv[1])
import tabs
read = {}
for name, (ext, bars) in json.loads(sys.argv[3]).items():
    song = gp.Song(title=name, tracks=[], measureHeaders=[])
    track = gp.Track(song, name="Guitar", strings=[gp.GuitarString(i + 1, m) for i, m in enumerate([64, 59, 55, 50, 45, 40])], measures=[])
    track.channel = gp.MidiChannel(channel=0, effectChannel=1)
    song.tracks.append(track)
    for k, voices in enumerate(bars):
        head = gp.MeasureHeader(number=k + 1, start=960 + 3840 * k)
        song.addMeasureHeader(head)
        m = gp.Measure(track, head)
        track.measures.append(m)
        for v, beats in enumerate(voices):
            at = head.start
            for notes in beats:
                b = gp.Beat(m.voices[v], duration=gp.Duration(value=4), start=at,
                            status=gp.BeatStatus.empty if notes is None else gp.BeatStatus.normal if notes else gp.BeatStatus.rest)
                m.voices[v].beats.append(b)
                at += 0 if notes is None else 960
                for s, f in (notes or {}).items():
                    b.notes.append(gp.Note(b, value=0 if f == "t" else f, string=int(s),
                                           type=gp.NoteType.tie if f == "t" else gp.NoteType.normal))
    path = f"{sys.argv[2]}/{name}.{ext}"
    gp.write(song, path)
    # one voice at a time: _voices joins the two for drawing
    tabs._voices = lambda beats: beats
    read[name] = [[[{n["s"]: [n["f"], n["tie"]] for n in b["notes"]} for b in bar if b["voice"] == v + 1] for v in range(2)]
                  for bar in tabs.read(path)["tracks"][0]["bars"]]
print(json.dumps(read))
"""

T = "t"
TIED = {  # name: (written, the frets its ties hold in order: by bar, voice, beat, string)
    # each last beat looks like an earlier one while it is read: PyGuitarPro gave these the older fret
    "one_string": ([[[{1: 0}, {1: T}, {1: 5}, {1: T}]]], [0, 5]),
    "three_strings": ([[[{1: 3, 2: 5, 3: 5}, {1: T, 2: T, 3: T}, {1: 7, 2: 8, 3: 9}, {1: T, 2: T, 3: T}]]], [3, 5, 5, 7, 8, 9]),
    "one_held_of_two": ([[[{1: 2, 2: 3}, {1: 9, 2: T}, {1: 4, 2: 6}, {1: 9, 2: T}]]], [3, 6]),
    "tie_after_tie": ([[[{2: 7}, {2: T}, {2: T}, {2: T}]]], [7, 7, 7]),
    "over_a_rest": ([[[{1: 4}, {}, {2: 6}, {1: T}]]], [4]),
    "over_the_bar_line": ([[[{1: 0}, {1: 2}, {1: 3}, {1: 12}]], [[{1: T}, {1: 5}, {1: T}, {1: 8}]], [[{1: T}, {1: T}, {2: 1}, {1: T}]]],
                          [12, 5, 8, 8, 8]),
    "over_an_empty_bar": ([[[{3: 9}, {}, {}, {}]], [[{}, {}, {}, {}]], [[{3: T}, {3: 2}, {3: T}, {}]]], [9, 2]),
    "an_empty_beat_at_the_same_time": ([[[{1: 0}, {1: T}, None, {1: 5}, None, {1: T}]]], [0, 5]),
}
TIED_BY_VOICE = {
    "both_voices": ([[[{1: 0}, {1: T}, {1: 5}, {1: T}], [{6: 0}, {6: T}, {6: 3}, {6: T}]]], [0, 5, 0, 3]),
    # the same string at the same time in both voices: each voice holds its own note
    "voices_apart": ([[[{1: 5}, {1: T}, {1: 7}, {1: T}], [{1: 8}, {1: T}, {1: 10}, {1: T}]],
                      [[{1: T}, {}, {}, {}], [{1: T}, {}, {}, {}]]], [5, 7, 8, 10, 7, 10]),
}


def test_a_tied_note_keeps_the_fret_it_holds(tmp_path):
    """A GP3-5 file doesn't store a tied note's fret, and PyGuitarPro can give it an older one (or 0)."""
    if not shutil.which("uv"):
        pytest.skip("no uv")
    want = {f"{n}_{ext}": (ext, *w) for ext in ("gp3", "gp4", "gp5") for n, w in (TIED | (TIED_BY_VOICE if ext == "gp5" else {})).items()}
    out = subprocess.run(["uv", "run", "--quiet", "--no-project", "--with-requirements", tabs.__file__, "python", "-c", TIES,
                          str(Path(tabs.__file__).parent), str(tmp_path), json.dumps({n: w[:2] for n, w in want.items()})],
                         capture_output=True, text=True, timeout=300, check=False)
    if out.returncode != 0 and "Traceback" not in out.stderr:
        pytest.skip(f"PyGuitarPro not installable here: {out.stderr.strip()[-200:]}")
    assert out.returncode == 0, out.stderr
    got = json.loads(out.stdout.strip().splitlines()[-1])
    held = {n: [b[s][0] for bar in got[n] for v in bar for b in v for s in sorted(b) if b[s][1]] for n in want}
    assert held == {n: w[2] for n, w in want.items()}


MXL = """<?xml version="1.0"?>
<score-partwise version="4.0"><work><work-title>Mx</work-title></work>
<part-list><score-part id="P1"><part-name>Guitar</part-name></score-part><score-part id="P2"><part-name>Melody</part-name></score-part></part-list>
<part id="P1">
 <measure number="1"><attributes><divisions>4</divisions><time><beats>4</beats><beat-type>4</beat-type></time>
  <staff-details><staff-lines>6</staff-lines>
   <staff-tuning line="1"><tuning-step>D</tuning-step><tuning-octave>2</tuning-octave></staff-tuning>
   <staff-tuning line="2"><tuning-step>A</tuning-step><tuning-octave>2</tuning-octave></staff-tuning>
   <staff-tuning line="3"><tuning-step>D</tuning-step><tuning-octave>3</tuning-octave></staff-tuning>
   <staff-tuning line="4"><tuning-step>G</tuning-step><tuning-octave>3</tuning-octave></staff-tuning>
   <staff-tuning line="5"><tuning-step>B</tuning-step><tuning-octave>3</tuning-octave></staff-tuning>
   <staff-tuning line="6"><tuning-step>E</tuning-step><tuning-octave>4</tuning-octave></staff-tuning></staff-details></attributes>
  <barline location="left"><repeat direction="forward"/></barline>
  <direction><sound tempo="90"/></direction>
  <note><pitch><step>D</step><octave>2</octave></pitch><duration>2</duration><type>eighth</type>
   <notations><technical><string>6</string><fret>0</fret></technical></notations></note>
  <note><pitch><step>F</step><octave>2</octave></pitch><duration>2</duration><type>eighth</type>
   <notations><technical><string>6</string><fret>3</fret><hammer-on type="start">H</hammer-on></technical></notations></note>
  <note><pitch><step>G</step><octave>2</octave></pitch><duration>2</duration><type>eighth</type>
   <notations><technical><string>6</string><fret>5</fret></technical></notations></note>
  <note><chord/><pitch><step>D</step><octave>3</octave></pitch><duration>2</duration><type>eighth</type>
   <notations><technical><string>5</string><fret>5</fret></technical></notations></note>
  <note><rest/><duration>2</duration><type>eighth</type></note>
  <note><pitch><step>A</step><octave>3</octave></pitch><duration>6</duration><type>quarter</type><dot/>
   <notations><technical><string>4</string><fret>2</fret><bend><bend-alter>1</bend-alter></bend></technical></notations></note>
  <note><pitch><step>A</step><octave>3</octave></pitch><duration>2</duration><tie type="stop"/><type>eighth</type>
   <notations><technical><string>4</string><fret>2</fret></technical></notations></note>
  <barline location="right"><repeat direction="backward" times="2"/></barline>
 </measure>
 <measure number="2">
  <note><pitch><step>E</step><octave>4</octave></pitch><duration>16</duration><type>whole</type></note>
 </measure>
</part>
<part id="P2"><measure number="1"><attributes><divisions>1</divisions></attributes>
 <note><pitch><step>C</step><octave>5</octave></pitch><duration>4</duration><type>whole</type></note></measure>
 <measure number="2"><note><rest/><duration>4</duration><type>whole</type></note></measure></part>
</score-partwise>"""


def test_musicxml_keeps_tab_and_fingers_plain_notes(tmp_path):
    p = tmp_path / "mx.musicxml"
    p.write_text(MXL)
    sc = tabs.read(p)
    assert [t["name"] for t in sc["tracks"]] == ["Guitar", "Melody"]
    assert tabs.pick_track(sc) == 0
    tab = tabs.keep(sc, 0, p)
    assert tabs.tuning_name(tab["tuning"]) == "Drop D" and tab["tempo"] == 90
    b = tab["bars"][0]["beats"]
    assert [x["q"] for x in b] == [0, 0.5, 1.0, 1.5, 2.0, 3.5]
    assert b[1]["notes"][0]["techs"] == ["h"] and len(b[2]["notes"]) == 2 and b[3]["rest"]
    assert b[4]["dots"] == 1 and b[4]["notes"][0]["bend"] == 1.0 and b[5]["notes"][0]["tie"]
    assert tab["bars"][1]["beats"][0]["notes"][0] == {"s": 1, "f": 0, "tie": False, "techs": [], "bend": 0.0, "midi": 64}  # no tab: fingered
    assert tabs.play_order(tab["bars"]) == [0, 0, 1]


def test_repeats_and_alternate_endings_unroll():
    bars = [{"open": False}, {"open": True}, {}, {"alt": [1], "close": 2}, {"alt": [2]}, {"close": 3, "open": True}, {}]
    assert tabs.play_order(bars) == [0, 1, 2, 3, 1, 2, 4, 5, 5, 5, 6]


def test_the_timeline_follows_time_signatures_and_tempo_changes():
    bar = {"ts": [3, 4], "beats": [{"q": 0, "tempo": 60.0, "notes": []}, {"q": 1.0, "tempo": 120.0, "notes": []}]}
    tl = tabs.timeline({"tempo": 100, "bars": [{"ts": [4, 4], "beats": []}, bar, {"ts": [4, 4], "beats": []}]})
    assert [round(t["s0"], 3) for t in tl] == [0, 2.4, 2.4 + 1.0 + 1.0]
    assert tl[2]["tempo"] == 120.0


# ---------------------------------------------------------------- tunings and the two ways to play them
def test_tunings_by_name_and_back():
    for name, t in (("E standard", (64, 59, 55, 50, 45, 40)), ("C standard", tuple(C_STD)), ("Eb standard", (63, 58, 54, 49, 44, 39)),
                    ("B standard (7)", tabs.OWNER), ("Drop D", (64, 59, 55, 50, 45, 38)), ("Drop C", (62, 57, 53, 48, 43, 36))):
        assert tabs.named(name) == t, name
        assert tabs.tuning_name(t) == name
    assert tabs.named("D A D G B E") == (64, 59, 55, 50, 45, 38)
    assert tabs.labels(tabs.OWNER) == ["e", "B", "G", "D", "A", "E", "B"]
    assert tabs.labels(C_STD) == ["c", "G", "Eb", "Bb", "F", "C"]


def test_as_recorded_puts_the_shapes_on_the_matching_strings_and_shifts_the_rest():
    assert tabs.as_recorded(C_STD) == {"offset": 0, "shift": -4, "retune": [], "unused": [7]}  # strings 1-6, the low B rests
    assert tabs.as_recorded(tabs.named("Eb standard"))["shift"] == -1
    assert tabs.as_recorded(tabs.named("D standard"))["shift"] == -2
    assert tabs.as_recorded(tabs.OWNER) == {"offset": 0, "shift": 0, "retune": [], "unused": []}
    assert tabs.as_recorded(tabs.named("A standard (7)") or (62, 57, 53, 48, 43, 38, 33))["shift"] == -2
    drop = tabs.as_recorded(tabs.named("Drop D"))
    assert drop["shift"] == 0 and drop["retune"] == [(6, 40, 38)]  # tune the low E down to D
    assert tabs.as_recorded([64] * 8) is None  # more strings than the owner has


def test_both_ways_sound_the_same_pitches(gp_file):
    """(a) the record's shapes on the owner's strings plus the Section's pitch shift and (b) the shapes
    refingered on B E A D G B E sound every note at the record's pitch."""
    tab = tabs.keep(tabs.read(gp_file), 0, gp_file)
    tab["align"] = tabs.align(tab, [], None, nudge=10.0)
    a = tabs.section_score(0, 1e9, tab, mode="recorded", fingering=notes._finger_high_first)
    b = tabs.section_score(0, 1e9, tab, mode="mine", fingering=notes._finger_high_first)
    assert a["mode"] == "recorded" and b["mode"] == "mine" and a["labels"] == tabs.labels(C_STD)
    shift = a["plan"]["shift"]
    assert shift == -4
    assert [x["id"] for x in a["notes"]] == [x["id"] for x in b["notes"]] and len(a["notes"]) > 20
    for x, y in zip(a["notes"], b["notes"]):
        assert tabs.OWNER[x["string"] - 1] + x["fret"] + shift == x["midi"]  # (a): the owner's string, the rig's shift
        assert tabs.OWNER[y["string"] - 1] + y["fret"] == y["midi"] == x["midi"]  # (b): the same pitch, no shift
        assert 0 <= y["fret"] <= tabs.FRETS
    # (b) keeps the riff's shape: a C2 root goes to the low B string, its power chord stays on neighbouring strings
    chord = [y for y in b["notes"] if y["midi"] in (39, 46) and abs(y["t"] - b["notes"][2]["t"]) < 1e-6]
    assert sorted(y["string"] for y in chord) == [6, 7]
    assert all(y["string"] == 7 for y in b["notes"] if y["midi"] == 36)


# ---------------------------------------------------------------- laying it on the record
def fake_record(tab, lead=6.0, k=1.04, drift=0.06, seed=1, drop=0.2):
    """What basic-pitch would hear: the tab's notes at a record's time (a lead-in, its own tempo, a slow drift),
    a fifth of them missed, some an octave out, and a few stray notes."""
    tl = tabs.timeline(tab)
    rng = random.Random(seed)

    def warp(s):
        return lead + k * s + drift * math.sin(2 * math.pi * s / 9)
    rec = []
    for a in tabs.attacks(tab, tl):
        if rng.random() < drop:
            continue
        rec.append([round(warp(a["ts"]) + rng.gauss(0, 0.008), 4), 0.2, a["midi"] + (12 if rng.random() < 0.1 else 0), 0.6])
    rec += [[rng.uniform(lead, lead + 20), 0.1, rng.randint(40, 70), 0.3] for _ in range(15)]
    return sorted(rec), [warp(t["s0"]) for t in tl]


def test_the_tab_is_laid_on_the_record_bar_by_bar(gp_file):
    tab = tabs.keep(tabs.read(gp_file), 0, gp_file)
    rec, truth = fake_record(tab)
    al = tabs.align(tab, rec)
    assert abs(al["offset"] - 6.0) < 0.1 and abs(al["scale"] - 1.04) < 0.02  # the global fit; the bars follow the drift
    errs = [abs(b["t0"] - t) * 1000 for b, t in zip(al["bars"], truth)]
    assert max(errs) < 40, errs  # every bar within 40 ms of where the record plays it
    assert al["error_ms"] < 25 and al["found"] > 0.6
    moved = tabs.shift_alignment(al, 0.05)  # the owner's nudge by ear
    assert moved["bars"][0]["t0"] == round(al["bars"][0]["t0"] + 0.05, 4)


def _track(name, bars, tuning=(60, 55, 51, 46, 41, 36), percussion=False):
    return {"name": name, "tuning": list(tuning), "capo": 0, "percussion": percussion, "bars": bars}


def _riff(*frets, tempo=None):
    n = len(frets)
    return [tabs._beat(4 * k / n, 4 / n, n, notes=[{"s": 6, "f": f, "tie": False, "techs": [], "bend": 0.0}], tempo=tempo if k == 0 else None)
            for k, f in enumerate(frets)]


def _score(tracks, n):
    bar = {"ts": [4, 4], "open": False, "close": 0, "alt": [], "marker": ""}
    return {"title": "Bench", "artist": "", "tempo": 98.0, "bars": [dict(bar) for _ in range(n)], "tracks": tracks}


def test_the_tempo_is_the_band_s_and_a_solo_on_its_own_track_comes_in():
    """As I Am's file (D124): 98 to 130 is written on the drums, the solo on Guitar II, and Keys play all along."""
    solo = [[], [], _riff(5, 7, 9, 12), [], []]
    score = _score([_track("Guitar I", [_riff(0, 1, 3, 1), _riff(0, 1, 3, 1), [], _riff(0, 0, 0, 0), []]),
                    _track("Guitar II", solo),
                    _track("Keys I", [_riff(1, 2, 3, 4)] * 5),
                    _track("Drums", [[], _riff(1, 1, 1, 1, tempo=130.0), [], [], []], percussion=True)], 5)
    tab = tabs.keep(score, 0)
    assert [tb["tempo"] for tb in tabs.timeline(tab)] == [98.0, 130.0, 130.0, 130.0, 130.0]
    assert [n["f"] for b in tab["bars"][2]["beats"] for n in b["notes"]] == [5, 7, 9, 12] and tab["filled"] == ["Guitar II"]
    assert tab["bars"][4]["beats"] == []  # nobody but the keyboard plays: the guitar rests
    assert tabs.fills(score, 2) == {}  # a keyboard's part is never filled from a guitar


def test_a_record_on_a_click_gets_even_bars_and_a_breathing_one_is_followed():
    rng = random.Random(4)
    tab = tabs.keep(_score([_track("Guitar", [_riff(*[rng.choice((0, 1, 3, 5, 6, 8)) for _ in range(8)]) for _ in range(40)])], 40), 0)
    tl = tabs.timeline(tab)
    rec = [[5 + a["ts"] + rng.gauss(0, 0.02), 0.2, a["midi"], 0.6] for a in tabs.attacks(tab, tl) if rng.random() < 0.7]
    rec += [[rng.uniform(5, 5 + tl[-1]["s1"]), 0.1, rng.randint(36, 70), 0.3] for _ in range(300)]  # wrong notes to chase
    al = tabs.align(tab, sorted(rec))
    assert al["method"] == "notes+clock"
    assert max(abs(b["t0"] - 5 - t["s0"]) for b, t in zip(al["bars"], tl)) < 0.02
    slow = [[5 + a["ts"] + 0.1 * math.sin(a["ts"] / 5), 0.2, a["midi"], 0.6] for a in tabs.attacks(tab, tl)]
    al = tabs.align(tab, slow)
    assert al["method"] == "notes"
    assert max(abs(b["t0"] - 5 - t["s0"] - 0.1 * math.sin(t["s0"] / 5)) for b, t in zip(al["bars"], tl)) < 0.05


def test_the_drums_say_how_late_the_bars_are():
    np = pytest.importorskip("numpy")
    sr, r = 16000, np.random.default_rng(1)
    hits = [3 + 1.3 * k for k in range(40)]
    x = 1e-4 * r.normal(0, 1, sr * 60)
    for t in hits:
        i = int(t * sr)
        x[i:i + 800] += r.normal(0, 1, 800) * np.exp(-np.arange(800) / 150)
    assert abs(tabs.drum_lag(x, sr, [t + 0.038 for t in hits]) + 0.038) < 0.005
    assert tabs.drum_lag(x, sr, [t + r.uniform(-0.6, 0.6) for t in hits]) is None  # bar lines anywhere: no claim


def test_without_the_record_s_notes_the_tab_keeps_its_own_tempo(gp_file):
    tab = tabs.keep(tabs.read(gp_file), 0, gp_file)
    al = tabs.align(tab, [], nudge=3.0)
    assert al["method"] == "tempo" and al["bars"][0]["t0"] == 3.0 and abs(al["bars"][1]["t0"] - 3.0 - 2.4) < 1e-6  # 4/4 at 100


# ---------------------------------------------------------------- the AUTO guess drawn as a tab
def test_the_auto_guess_is_quantized_onto_the_grid_and_says_how_sure_it_is():
    tab = [{"id": f"n{k}", "t": 10.0 + k * 0.125 + (0.01 if k % 2 else 0), "d": 0.1, "midi": 40 + k, "string": 6, "fret": k,
            "tech": "", "amp": 0.6} for k in range(8)]
    bars = tabs.layout(tabs.auto_score(tab, [10.0, 12.0], 14.0))
    b = bars[0]
    assert [x["q"] for x in b["beats"] if not x["rest"]] == [0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75]
    assert all(x["value"] == 16 and x["nb"] == 2 for x in b["beats"] if not x["rest"])
    assert b["beats"][0]["br"] == 2 and b["beats"][3]["br"] == 0  # beamed by the beat
    assert sum(tabs._dur(x["value"], x["dots"]) for x in b["beats"]) == 4.0  # rests fill the bar
    assert 0 < b["conf"] <= 1 and bars[1]["conf"] is None  # an empty bar has no confidence


# ---------------------------------------------------------------- kept per song, and NOTES on it
@pytest.fixture
def records(tmp_path, monkeypatch, gp_file):
    monkeypatch.setattr(studio, "RECORDS", tmp_path / "records")
    d = tmp_path / "records" / "stems" / "riff"
    d.mkdir(parents=True)
    (tmp_path / "records" / "riff.mp3").write_bytes(b"x")
    tab = tabs.keep(tabs.read(gp_file), 0, gp_file)
    rec, _ = fake_record(tab)
    (d / "notes.json").write_text(json.dumps({"version": notes.VERSION, "song": "riff", "notes": rec}))
    return tmp_path / "records"


def test_import_keeps_the_file_and_lays_it_on_the_record(records, gp_file):
    tab = tabs.import_file("riff", gp_file)
    d = records / "stems" / "riff"
    assert (d / "tab-source.gp").is_file() and tabs.load("riff")["track_name"] == "Guitar"
    assert tab["align"]["method"] == "notes" and tab["align"]["error_ms"] < 25
    assert tabs.song_tuning("riff")["source"] == "file"
    tabs.nudge("riff", 0.02)
    assert tabs.settings("riff")["nudge"] == 0.02 and tabs.load("riff")["align"]["offset"] == round(tab["align"]["offset"] + 0.02, 4)
    tabs.remove("riff")
    assert tabs.load("riff") is None and not (d / "tab-source.gp").exists()


def test_the_song_s_tuning_comes_from_songs_csv_else_the_owner(records):
    assert tabs.song_tuning("in-the-name-of-god")["name"] == "C standard"
    assert tabs.song_tuning("dream-theater-this-dying-soul-remastered")["name"] == "B standard (7)"
    assert tabs.song_tuning("runnin-with-the-devil")["name"] == "Eb standard"  # record_st -1
    assert tabs.song_tuning("riff")["source"] == "assumed"
    tabs.save_settings("riff", tuning="D standard")
    assert tabs.song_tuning("riff")["name"] == "D standard" and tabs.song_tuning("riff")["source"] == "owner"


def test_section_notes_serve_the_real_tab_to_the_highway_and_the_judge(records, gp_file):
    """The contract agents J and K read (README-UI.md): source, tuning, mode, the record's pitch as midi,
    the owner's strings 1..7, ties merged into their note, techniques and durations."""
    tabs.import_file("riff", gp_file)
    s = {"name": "Riff", "record": str(records / "riff.mp3"), "cue": 5.0, "first_note": 6.0, "end": 30.0}
    sn = notes.section_notes(s, lead=0.0)
    assert sn["source"] == "file" and sn["mode"] == "recorded" and sn["tuning"]["name"] == "C standard"
    assert sn["plan"]["shift"] == -4 and sn["score"]["strings"] == 6
    xs = sn["notes"]
    assert all(1 <= x["string"] <= 6 and x["midi"] == tabs.OWNER[x["string"] - 1] + x["fret"] - 4 for x in xs)
    bend = next(x for x in xs if x["bend"])
    assert bend["tech"] == "b" and bend["d"] > 0.9  # a half note tied to a quarter: 3 beats at 100 bpm, ~1.8 s
    assert not any(x["id"] == bend["id"].replace(".0.", ".1.") for x in xs)  # the tied note is no attack of its own
    assert {"h", "/", "pm"} <= {x["tech"] for x in xs}
    sm = notes.section_notes(s, lead=0.0, mode="mine")
    assert sm["mode"] == "mine" and [x["midi"] for x in sm["notes"]] == [x["midi"] for x in xs]


@pytest.fixture
def qapp():
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.instance() or QCoreApplication([])


@pytest.fixture
def view(qapp, records, gp_file, tmp_path, monkeypatch):
    import practice
    from guitarmood import notes_bridge
    path = tmp_path / "shorts" / "section.json"
    path.parent.mkdir()
    lib = tmp_path / "shorts" / "sections"
    lib.mkdir()
    s = {"name": "Riff", "record": str(records / "riff.mp3"), "cue": 5.0, "first_note": 6.0, "end": 30.0, "order": 1}
    (lib / "riff-riff.json").write_text(json.dumps(s))
    path.write_text(json.dumps({**s, "id": "riff-riff"}))
    monkeypatch.setattr(practice, "SECTION", path)
    monkeypatch.setattr(practice, "current_id", lambda *a, **k: "riff-riff")
    monkeypatch.setattr(practice, "library_dir", lambda *a, **k: lib)
    monkeypatch.setattr(practice, "coach_status", lambda *a, **k: {"bars": [6.0 + 2.4 * 1.04 * k for k in range(8)]})
    nv = notes_bridge.Notes()
    calls = []

    def fake_tabs(*args, timeout=300):  # tabs.py's own environment, stood in for
        calls.append(args)
        if args[0] == "tracks":
            sc = tabs.read(args[1])
            return {"title": sc["title"], "tracks": tabs.summary(sc) * 2, "pick": 0}  # two tracks: the owner picks
        t = tabs.import_file(args[1], args[2], int(args[4]))
        return {"track": t["track"], "track_name": t["track_name"], "tuning": "C standard", "played": len(t["align"]["bars"]),
                "error_ms": t["align"]["error_ms"], "found": t["align"]["found"]}
    monkeypatch.setattr(nv, "_tabs", fake_tabs)
    nv.calls = calls
    nv.open()
    yield nv
    nv.close()


def wait_for(qapp, cond, timeout=10):
    import time
    t = time.monotonic()
    while not cond():
        assert time.monotonic() - t < timeout, "timed out"
        qapp.processEvents()
        time.sleep(0.02)


def test_dropping_a_tab_on_notes_asks_for_the_track_then_draws_it(qapp, view, gp_file, records):
    assert view.state["section"]["source"] == "auto"
    view.importTab(gp_file.as_uri())
    wait_for(qapp, lambda: view.state.get("picker"))
    assert [t["name"] for t in view.state["picker"]["tracks"]] == ["Guitar", "Guitar"]
    view.chooseTrack(0)
    wait_for(qapp, lambda: view.state["section"]["source"] == "file")
    sec = view.state["section"]
    assert sec["score"]["labels"] == tabs.labels(C_STD) and sec["mode"] == "recorded"
    assert "aligned ±" in view.state["message"]
    bars = sec["score"]["bars"]
    assert bars[0]["cb"] == 0 and all("x" in b and "w" in b for bar in bars for b in bar["beats"])
    # the two ways, the Section's pitch shift, the nudge, and back to AUTO
    view.setMode("mine")
    assert view.state["section"]["mode"] == "mine" and view.state["section"]["score"]["strings"] == 7
    view.setMode("recorded")
    view.setPitch(-4)
    assert json.loads((Path(studio.practice.library_dir()) / "riff-riff.json").read_text())["pitch_st"] == -4
    assert view.state["section"]["pitch_st"] == -4
    t0 = view.state["section"]["score"]["bars"][0]["t0"]
    view.nudge(20)
    assert abs(view.state["section"]["score"]["bars"][0]["t0"] - t0 - 0.02) < 1e-6
    view.removeTab()
    assert view.state["section"]["source"] == "auto"


def test_correcting_a_real_tab_keeps_the_pitch_on_the_tuning_shown(qapp, view, gp_file):
    view.importTrack(gp_file.as_uri(), 0)
    wait_for(qapp, lambda: view.state["section"]["source"] == "file")
    x = next(n for n in view.state["section"]["notes"] if n["string"] == 6 and n["fret"] == 0)
    view.setNote(x["id"], 6, 2)  # C standard's low C string, fret 2: a D
    y = next(n for n in view.state["section"]["notes"] if n["id"] == x["id"])
    assert (y["string"], y["fret"], y["midi"], y["edited"]) == (6, 2, 38, True)
    drawn = [n for bar in view.state["section"]["score"]["bars"] for b in bar["beats"] for n in b["notes"] if n["id"] == x["id"]]
    assert drawn[0]["f"] == 2 and drawn[0]["edited"]
    view.setMode("mine")  # on the seven-string the same D sits on the low B string
    z = next(n for n in view.state["section"]["notes"] if n["id"] == x["id"])
    assert z["midi"] == 38 and tabs.OWNER[z["string"] - 1] + z["fret"] == 38


def test_a_tab_dropped_on_studio_is_the_selected_song_s(qapp, monkeypatch, gp_file):
    from guitarmood import studio_bridge
    st = studio_bridge.Studio.__new__(studio_bridge.Studio)
    studio_bridge.QObject.__init__(st)
    st._message, st._song = "", {}
    st._said.connect(st._say)
    ran = []

    def run(cmd, **kw):
        ran.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"track_name": "Guitar", "tuning": "C standard", "error_ms": 7.0}), "")
    monkeypatch.setattr(studio_bridge.subprocess, "run", run)
    st.addSong(gp_file.as_uri())
    assert "pick its song first" in st._message and not ran
    st._song = {"id": "riff", "title": "Riff"}
    st.addSong(gp_file.as_uri())
    wait_for(qapp, lambda: st._message.startswith("Tab kept"))
    assert ran[0][-3:] == ["import", "riff", str(gp_file)] and "C standard, on the record ±7 ms" in st._message


def test_each_note_says_what_the_owner_s_guitar_sounds(records, gp_file):
    """J's contract: di = the DI pitch of the shown shape, whether or not the Section's pitch stage is set."""
    tabs.import_file("riff", gp_file)
    s = {"name": "Riff", "record": str(records / "riff.mp3"), "cue": 5.0, "first_note": 6.0, "end": 30.0}
    a = notes.section_notes(s, lead=0.0, mode="recorded")
    b = notes.section_notes(s, lead=0.0, mode="mine")
    assert all(x["di"] == x["midi"] + 4 for x in a["notes"])  # C standard shapes on E-standard strings: 4 st up
    assert all(x["di"] == x["midi"] for x in b["notes"])


def test_the_highway_draws_a_real_tab_on_its_own_strings_and_calls_it_no_guess(view, gp_file):
    """K's highway (D106) reads the strings the tab is fingered on: as recorded, the record's six strings
    (c G Eb Bb F C) and no AUTO TAB chip; in my tuning, the owner's seven."""
    import practice
    from guitarmood import highway as hw
    from guitarmood import highway_bridge as hb
    tabs.import_file("riff", gp_file)
    r = hb.load_current(practice.SECTION)
    t = hw.tuning(r["tuning"])
    assert r["source"] == "file" and t["n"] == 6 and t["midi"] == [60, 55, 51, 46, 41, 36]
    assert t["names"][0] == "c" and all(1 <= n["string"] <= 6 for n in r["tab"])
    view.setMode("mine")
    r = hb.load_current(practice.SECTION)
    t = hw.tuning(r["tuning"])
    assert t["n"] == 7 and t["midi"] == list(tabs.OWNER)


def test_a_file_whose_sections_are_each_a_little_off_tempo_is_laid_section_by_section():
    """In the Name of God (D127): one tempo correction for the whole song left stretches 2 s off."""
    rng = random.Random(7)
    parts = [(0, 100.0, 1.02), (16, 120.0, 0.98), (32, 90.0, 1.015), (48, 110.0, 0.99)]
    bars = [_riff(*[rng.choice((0, 1, 3, 5, 6, 8)) for _ in range(8)], tempo=next((t for a, t, _ in parts if a == i), None)) for i in range(64)]
    tab = tabs.keep(_score([_track("Guitar", bars)], 64), 0)
    tl = tabs.timeline(tab)
    truth, t = [], 4.0
    for i, b in enumerate(tl):
        truth.append(t)
        t += (b["s1"] - b["s0"]) * next(k for a, _, k in reversed(parts) if i >= a)
    rec = [[truth[a["p"]] + (a["ts"] - tl[a["p"]]["s0"]) * next(k for s, _, k in reversed(parts) if a["p"] >= s) + rng.gauss(0, 0.01),
            0.2, a["midi"], 0.6] for a in tabs.attacks(tab, tl) if rng.random() < 0.8]
    rec += [[rng.uniform(4, t), 0.1, rng.randint(36, 70), 0.3] for _ in range(150)]
    al = tabs.align(tab, sorted(rec))
    assert al["method"] == "notes+sections"
    assert max(abs(b["t0"] - x) for b, x in zip(al["bars"], truth)) < 0.06
