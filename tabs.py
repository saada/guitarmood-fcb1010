# /// script
# requires-python = ">=3.10"
# dependencies = ["pyguitarpro==0.11", "numpy"]
# ///
"""Real tabs: a Guitar Pro or MusicXML file the owner drops in, laid on the record's clock (experiments D107).

notes.py's NOTES tab was only ever a guess: basic-pitch on the Demucs guitar stem (D61, ~78 % precise),
fingered on the owner's seven-string whatever the record was tuned to. A real tab is the truth: its
tuning, strings and frets, durations, ties, techniques, tempo map and time signatures. This module
reads one, keeps it per song beside the stems (tab.json, the file itself as tab-source.<ext>), unrolls
its repeats, and maps its bars onto the record's time:

  - a global fit (offset and tempo scale) of the tab's onsets to the stem's transcribed notes,
    by pitch class, over the whole song (an FFT correlation per scale);
  - then a per-bar offset (Viterbi over bars, a drift penalty between neighbours), so a band that
    breathes is followed bar by bar, snapped onto the record's beat grid where a beat is close;
  - and per bar, how far its notes sit from the stem's same-pitch-class onsets (ms) and the share
    found: the alignment error the view shows.

Tuning: each song has one (the tab's, else rigs/songs.csv's `tuning`, else E standard assumed, and
the owner can set it). When the record's tuning isn't the owner's B E A D G B E there are two honest
ways to play it: "recorded" (the record's shapes on the matching strings, the Section's pitch shift
making the owner's guitar sound like the record) or "mine" (the same pitches fingered on the owner's
tuning). as_recorded() works out the strings and the shift; section_score(mode="mine") refingers.

Formats: .gp3/.gp4/.gp5 (PyGuitarPro, LGPL), .gpx (GP6: BCFZ-compressed BCFS holding score.gpif),
.gp (GP7/8: a zip holding Content/score.gpif), .musicxml/.xml/.mxl (MusicXML partwise, tab or
standard notation). Never fetched from the web: the owner supplies the file.

  uv run tabs.py tracks FILE                   the file's tracks (index, name, strings, tuning, notes)
  uv run tabs.py import SONG_ID FILE [--track N]
  uv run tabs.py align SONG_ID                 again, against the stem's notes and the beat grid
  uv run tabs.py show SONG_ID [BAR [BARS]]     the aligned tab as ASCII, with each bar's error
"""

import json
import math
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))

VERSION = 1
OWNER = (64, 59, 55, 50, 45, 40, 35)  # the owner's seven-string, string 1 (high E) .. string 7 (low B): notes.TUNING reversed
STANDARD = (64, 59, 55, 50, 45, 40)
SEVEN = OWNER
FRETS = 24
NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
EXTS = (".gp3", ".gp4", ".gp5", ".gpx", ".gp", ".musicxml", ".xml", ".mxl")
VALUES = (1, 2, 4, 8, 16, 32, 64, 128)


# ---------------------------------------------------------------- tunings
def note_name(midi):
    return NAMES[int(midi) % 12]


def labels(tuning):
    """String names, string 1 first: the high string lower-case when its letter repeats ("e B G D A E")."""
    out = [note_name(m) for m in tuning]
    if len(out) > 1 and out[0] in out[1:]:
        out[0] = out[0].lower()
    return out


def tuning_name(tuning):
    """ "E standard", "C standard", "B standard (7)", "Drop D", or the notes low to high."""
    t = tuple(int(x) for x in tuning)
    n = len(t)
    for base, extra in ((STANDARD, ""), (SEVEN, " (7)")):
        if n == len(base):
            d = {a - b for a, b in zip(t, base)}
            if len(d) == 1:
                k = d.pop()
                return f"{note_name(base[-1] + k)} standard{extra}"
            # drop: the lowest string a tone under standard, the rest standard
            if all(a - b == t[0] - base[0] for a, b in zip(t[:-1], base[:-1])) and t[-1] - base[-1] == t[0] - base[0] - 2:
                return f"Drop {note_name(t[-1])}" + extra
    return " ".join(note_name(m) for m in reversed(t))


def named(name):
    """A tuning from its name ("C standard", "B standard (7)", "Eb", "Drop D", "D A D G B E"), or None."""
    s = str(name or "").strip()
    if not s:
        return None
    seven = bool(re.search(r"\(7\)|\b7\b|seven", s, re.I))
    base = SEVEN if seven else STANDARD
    m = re.match(r"(?i)^\s*drop\s+([A-G][b#]?)", s)
    if m:
        k = _pc(m.group(1))
        low = base[-1] + ((k - base[-1]) % 12)
        if low > base[-1]:
            low -= 12
        shift = low + 2 - base[-1]
        return tuple(x + shift for x in base[:-1]) + (low,)
    m = re.match(r"(?i)^\s*([A-G][b#]?)(\s+standard)?\b", s)
    if m and (m.group(2) or len(s.split()) <= 3):
        k = _pc(m.group(1))
        low = base[-1] + ((k - base[-1]) % 12)
        if low > base[-1] + 1:
            low -= 12
        return tuple(x + low - base[-1] for x in base)
    notes = s.replace(",", " ").split()
    if 4 <= len(notes) <= 8 and all(re.fullmatch(r"[A-Ga-g][b#]?", x) for x in notes):  # low to high
        out, last = [], None
        for x in notes:
            v = _pc(x) + 36
            while last is not None and v <= last:
                v += 12
            if last is None:
                v = 28 + (_pc(x) - 4) % 12  # the low string sits between E1 and Eb2
                if v > 40:
                    v -= 12
            out.append(v)
            last = v
        return tuple(reversed(out))
    return None


def _pc(name):
    name = name.strip()
    k = "C D EF G A B".index(name[0].upper())
    return (k + (1 if name[1:2] == "#" else -1 if name[1:2] == "b" else 0)) % 12


def as_recorded(record, owner=OWNER):
    """How the owner plays the record's shapes on their own guitar: the record's string i on owner
    string i + offset, the rig shifting by `shift` semitones so it sounds like the record. Strings the
    shift can't fix are `retune` [(owner string, from midi, to midi)]; owner strings left over are
    `unused`. Picks the fewest retunes, then the smallest shift. -> dict or None (more strings than
    the owner has)."""
    record, owner = tuple(record), tuple(owner)
    n = len(record)
    if n > len(owner):
        return None
    best = None
    for k in range(len(owner) - n + 1):
        diffs = [record[i] - owner[i + k] for i in range(n)]
        shift = max(set(diffs), key=lambda d: (diffs.count(d), -abs(d)))
        retune = [(i + 1 + k, owner[i + k], owner[i + k] + d - shift) for i, d in enumerate(diffs) if d != shift]
        key = (len(retune), abs(shift), k)
        if best is None or key < best[0]:
            best = (key, {"offset": k, "shift": shift, "retune": retune,
                          "unused": [s for s in range(1, len(owner) + 1) if not k < s <= k + n]})
    return best[1]


# ---------------------------------------------------------------- reading files
class TabError(Exception):
    pass


def read(path):
    """Any supported file -> a score: {title, artist, tempo, bars: [masterbar], tracks: [{name,
    tuning (string 1 first), capo, percussion, bars: [[beat]]}]} (see _beat for a beat)."""
    p = Path(path)
    ext = p.suffix.lower()
    data = p.read_bytes()
    if ext in (".gp3", ".gp4", ".gp5"):
        return read_gp345(p)
    if ext == ".gp" or data[:2] == b"PK" and ext != ".mxl":
        with zipfile.ZipFile(p) as z:
            name = next((n for n in z.namelist() if n.lower().endswith("score.gpif")), None)
            if name is None:
                raise TabError(f"{p.name}: no score.gpif inside (not a Guitar Pro 7 file?)")
            return read_gpif(z.read(name))
    if ext == ".gpx" or data[:4] in (b"BCFZ", b"BCFS"):
        return read_gpif(gpx_file(data, "score.gpif"))
    if ext == ".mxl":
        with zipfile.ZipFile(p) as z:
            names = [n for n in z.namelist() if not n.startswith("META-INF") and n.lower().endswith((".xml", ".musicxml"))]
            if not names:
                raise TabError(f"{p.name}: no MusicXML inside")
            return read_musicxml(z.read(names[0]))
    if ext in (".musicxml", ".xml"):
        return read_musicxml(data)
    raise TabError(f"{p.name}: not a tab file GuitarMood reads ({', '.join(EXTS)})")


def _beat(q, dur, value=4, dots=0, tup=None, rest=False, grace=False, techs=(), notes=(), tempo=None):
    """A beat (one rhythm event): q quarters from the bar's start, dur quarters, its written value
    (1 whole .. 64), dots, tuplet [n, m] (n in the time of m), notes [{s (1 = high), f, tie, techs, bend}]."""
    b = {"q": round(float(q), 6), "dur": round(float(dur), 6), "value": int(value), "dots": int(dots),
         "tup": list(tup) if tup else None, "rest": bool(rest or not notes), "grace": bool(grace),
         "techs": sorted(set(techs)), "notes": list(notes)}
    if tempo:
        b["tempo"] = float(tempo)
    return b


def _dur(value, dots=0, tup=None):
    d = 4.0 / value
    d *= (2 - 0.5 ** dots)
    if tup:
        d *= tup[1] / tup[0]
    return d


# ---- Guitar Pro 3/4/5 (PyGuitarPro)
def read_gp345(path):
    try:
        import guitarpro
    except ImportError:
        raise TabError("Guitar Pro 3-5 files need PyGuitarPro: run this through `uv run tabs.py`") from None
    song = guitarpro.parse(str(path))
    gp = guitarpro
    bars = []
    for h in song.measureHeaders:
        alt = [i + 1 for i in range(8) if h.repeatAlternative & (1 << i)]
        bars.append({"ts": [h.timeSignature.numerator, h.timeSignature.denominator.value], "open": bool(h.isRepeatOpen),
                     "close": (max(2, h.repeatClose + 1) if h.repeatClose >= 0 else 0), "alt": alt,
                     "marker": (h.marker.title if h.marker else "") or ""})
    tracks = []
    for t in song.tracks:
        tuning = [s.value for s in sorted(t.strings, key=lambda s: s.number)]
        tb = []
        held = [{}, {}]  # per voice, the last fret on each string
        for m in t.measures:
            out = []
            for vi, v in enumerate(m.voices[:2]):
                for b in v.beats:
                    if b.status == gp.BeatStatus.empty:
                        continue
                    # A tied note's fret isn't in the file: it's the one held on its string. PyGuitarPro 0.11 looks it
                    # up by the beat's value, so a look-alike beat earlier in the bar gives it an older fret, or 0.
                    frets = [held[vi].get(n.string, 0) if n.type == gp.NoteType.tie else n.value for n in b.notes]
                    held[vi].update((n.string, f) for n, f in zip(b.notes, frets))
                    d = b.duration
                    tup = [d.tuplet.enters, d.tuplet.times] if d.tuplet.enters != d.tuplet.times else None
                    techs = []
                    eff = b.effect
                    if eff.slapEffect == gp.SlapEffect.tapping:
                        techs.append("T")
                    tempo = None
                    if eff.mixTableChange and eff.mixTableChange.tempo and eff.mixTableChange.tempo.value > 0:
                        tempo = eff.mixTableChange.tempo.value
                    ns = []
                    grace = False
                    for n, fret in zip(b.notes, frets):
                        e = n.effect
                        nt = []
                        if e.hammer:
                            nt.append("hp")
                        for sl in e.slides or []:
                            nt.append({gp.SlideType.shiftSlideTo: "sl", gp.SlideType.legatoSlideTo: "sl",
                                       gp.SlideType.outDownwards: "\\o", gp.SlideType.outUpwards: "/o",
                                       gp.SlideType.intoFromBelow: "s/", gp.SlideType.intoFromAbove: "s\\"}.get(sl, "sl"))
                        bend = 0.0
                        if e.bend and e.bend.points:
                            vals = [p.value for p in e.bend.points]
                            bend = max(vals) / 2.0  # PyGuitarPro: quarter tones
                            if e.bend.type in (gp.BendType.prebend, gp.BendType.prebendRelease):
                                nt.append("pb")
                            if vals[-1] < max(vals) or e.bend.type in (gp.BendType.bendRelease, gp.BendType.bendReleaseBend,
                                                                       gp.BendType.prebendRelease):
                                nt.append("r")
                        if e.vibrato or eff.vibrato:
                            nt.append("~")
                        if e.palmMute:
                            nt.append("pm")
                        if e.letRing:
                            nt.append("lr")
                        if e.ghostNote:
                            nt.append("()")
                        if e.staccato:
                            nt.append("st")
                        if e.accentuatedNote or e.heavyAccentuatedNote:
                            nt.append("acc")
                        if e.harmonic is not None:
                            h = e.harmonic
                            nt.append("AH" if isinstance(h, gp.ArtificialHarmonic) else "TH" if isinstance(h, gp.TappedHarmonic)
                                      else "PH" if isinstance(h, gp.PinchHarmonic) else "SH" if isinstance(h, gp.SemiHarmonic) else "NH")
                        if e.trill:
                            nt.append("tr")
                        if e.tremoloPicking:
                            nt.append("tp")
                        if e.grace:
                            grace = False  # a grace note in GP3-5 is a note's own ornament: kept as a technique
                            nt.append(f"g{e.grace.fret}")
                        if n.type == gp.NoteType.dead:
                            nt.append("x")
                        ns.append({"s": n.string, "f": fret, "tie": n.type == gp.NoteType.tie, "techs": nt, "bend": bend})
                    rest = b.status == gp.BeatStatus.rest or not ns
                    out.append(dict(_beat((b.start - m.start) / 960.0, _dur(d.value, int(d.isDotted) + int(getattr(d, "isDoubleDotted", False)), tup),
                                          d.value, int(d.isDotted), tup, rest, grace, techs, ns, tempo), voice=vi + 1))
            tb.append(_voices(out))
        tracks.append({"name": t.name, "tuning": tuning, "capo": int(t.offset or 0), "percussion": bool(t.isPercussionTrack),
                       "bars": tb})
    return {"title": song.title or "", "artist": song.artist or "", "tempo": float(song.tempo or 120), "bars": bars,
            "tracks": tracks}


def _voices(beats):
    """Voice 1 is the rhythm; a second voice's notes join voice 1's beat at the same place, else stand
    as beats of their own (drawn without a stem)."""
    one = [b for b in beats if b.get("voice", 1) == 1]
    at = {round(b["q"], 4): b for b in one}
    for b in beats:
        if b.get("voice", 1) == 1 or not b["notes"]:
            continue
        hit = at.get(round(b["q"], 4))
        if hit is not None:
            taken = {n["s"] for n in hit["notes"]}
            hit["notes"] += [n for n in b["notes"] if n["s"] not in taken]
            hit["rest"] = not hit["notes"]
        else:
            one.append({**b, "voice": 2})
    for b in one:
        b.pop("voice", None) if b.get("voice") == 1 else None
    return sorted(one, key=lambda b: (b["q"], b.get("voice", 1)))


# ---- Guitar Pro 6 (.gpx: BCFZ) and 7/8 (.gp: zip), both score.gpif
def bcfz(data):
    """Decompress GP6's BCFZ container (alphaTab's GpxFileSystem, the same bit order)."""
    if data[:4] == b"BCFS":
        return data
    if data[:4] != b"BCFZ":
        raise TabError("not a BCFZ container")
    want = int.from_bytes(data[4:8], "little")
    src = data[8:]
    out = bytearray()
    pos = [0, 8]  # byte, bit (8 = the next byte)

    def bit():
        if pos[1] == 8:
            pos[0] += 1
            pos[1] = 0
        if pos[0] - 1 >= len(src):
            raise EOFError
        b = src[pos[0] - 1]
        v = (b >> (7 - pos[1])) & 1
        pos[1] += 1
        return v

    def bits(n):
        v = 0
        for _ in range(n):
            v = (v << 1) | bit()
        return v

    def rbits(n):
        v = 0
        for i in range(n):
            v |= bit() << i
        return v
    try:
        while len(out) < want:
            if bit():
                word = bits(4)
                offset, size = rbits(word), rbits(word)
                start = len(out) - offset
                take = min(offset, size)
                out += out[start:start + take]
            else:
                for _ in range(rbits(2)):
                    out.append(bits(8))
    except EOFError:
        pass
    return bytes(out[:want])


def gpx_file(data, name):
    """A file from GP6's BCFS file system (after BCFZ)."""
    fs = bcfz(data)
    if fs[:4] != b"BCFS":
        raise TabError("not a Guitar Pro 6 file")
    d = fs[4:]
    sector = 0x1000

    def i32(o):
        return int.from_bytes(d[o:o + 4], "little")
    offset = sector
    while offset + 3 < len(d):
        if i32(offset) == 2:
            fname = d[offset + 4:offset + 4 + 127].split(b"\0")[0].decode("latin-1")
            size = i32(offset + 0x8C)
            ptr = offset + 0x94
            chunks, k = [], 0
            while True:
                s = i32(ptr + 4 * k)
                k += 1
                if s == 0:
                    break
                offset = s * sector
                chunks.append(d[offset:offset + sector])
            if fname == name:
                return b"".join(chunks)[:size]
        offset += sector
    raise TabError(f"no {name} in the Guitar Pro 6 file")


GPIF_VALUES = {"Whole": 1, "Half": 2, "Quarter": 4, "Eighth": 8, "16th": 16, "32nd": 32, "64th": 64, "128th": 128}


def _ints(text):
    return [int(x) for x in (text or "").split()]


def read_gpif(xml):
    root = ET.fromstring(xml)

    def by_id(tag, child):
        return {e.get("id"): e for e in root.iterfind(f"{tag}/{child}")}
    rhythms, notes_, beats_, voices_, bars_ = (by_id("Rhythms", "Rhythm"), by_id("Notes", "Note"), by_id("Beats", "Beat"),
                                               by_id("Voices", "Voice"), by_id("Bars", "Bar"))
    title = (root.findtext("Score/Title") or "").strip()
    artist = (root.findtext("Score/Artist") or "").strip()
    tempos = {}  # bar -> [(position 0..1, bpm)]
    tempo0 = 120.0
    for a in root.iterfind("MasterTrack/Automations/Automation"):
        if (a.findtext("Type") or "") != "Tempo":
            continue
        bpm = float((a.findtext("Value") or "120").split()[0])
        bar = int(a.findtext("Bar") or 0)
        pos = float(a.findtext("Position") or 0)
        if bar == 0 and pos == 0:
            tempo0 = bpm
        tempos.setdefault(bar, []).append((pos, bpm))
    tracks_el = list(root.iterfind("Tracks/Track"))
    staves = []  # per track, its staff count (a MasterBar lists one bar per staff)
    for t in tracks_el:
        n = len(list(t.iterfind("Staves/Staff")))
        staves.append(max(1, n))
    masters = list(root.iterfind("MasterBars/MasterBar"))
    bars = []
    for k, mb in enumerate(masters):
        num, den = (mb.findtext("Time") or "4/4").split("/")
        rep = mb.find("Repeat")
        close = 0
        if rep is not None and rep.get("end") == "true":
            close = max(2, int(rep.get("count") or 2))
        bars.append({"ts": [int(num), int(den)], "open": rep is not None and rep.get("start") == "true", "close": close,
                     "alt": _ints(mb.findtext("AlternateEndings")), "marker": (mb.findtext("Section/Text") or "").strip(),
                     "tempos_at": tempos.get(k, [])})
    tracks = []
    for ti, t in enumerate(tracks_el):
        tun = None
        for prop in list(t.iterfind("Properties/Property")) + list(t.iterfind("Staves/Staff/Properties/Property")):
            if prop.get("name") == "Tuning" and tun is None:
                tun = _ints(prop.findtext("Pitches"))
            if prop.get("name") == "CapoFret":
                capo = int(prop.findtext("Fret") or 0)
        capo = locals().get("capo", 0)
        percussion = (t.findtext("InstrumentSet/Type") or "").lower() == "drumkit" or tun is None
        tun = list(reversed(tun or list(reversed(STANDARD))))  # GPIF: low string first
        n_str = len(tun)
        staff_index = sum(staves[:ti])
        tb = []
        for k, mb in enumerate(masters):
            ids = (mb.findtext("Bars") or "").split()
            bar = bars_.get(ids[staff_index]) if staff_index < len(ids) else None
            out = []
            vids = [v for v in (bar.findtext("Voices") if bar is not None else "").split() if v != "-1"]
            for vi, vid in enumerate(vids[:2]):
                v = voices_.get(vid)
                q = 0.0
                for bid in (v.findtext("Beats") if v is not None else "").split():
                    b = beats_.get(bid)
                    if b is None:
                        continue
                    rel = b.find("Rhythm")
                    r = rhythms.get(rel.get("ref")) if rel is not None else None
                    value = GPIF_VALUES.get(r.findtext("NoteValue") if r is not None else "Quarter", 4)
                    dot = r.find("AugmentationDot") if r is not None else None
                    dots = int(dot.get("count") or 1) if dot is not None else 0
                    tp = r.find("PrimaryTuplet") if r is not None else None
                    tup = [int(tp.get("num")), int(tp.get("den"))] if tp is not None else None
                    grace = b.find("GraceNotes") is not None
                    dur = 0.0 if grace else _dur(value, dots, tup)
                    btechs = []
                    for prop in b.iterfind("Properties/Property"):
                        if prop.get("name") in ("Tapped",) and prop.find("Enable") is not None:
                            btechs.append("T")
                    if b.find("Tremolo") is not None:
                        btechs.append("tp")
                    ns = []
                    for nid in (b.findtext("Notes") or "").split():
                        ne = notes_.get(nid)
                        if ne is None:
                            continue
                        props = {p.get("name"): p for p in ne.iterfind("Properties/Property")}
                        if "String" not in props or "Fret" not in props:
                            continue
                        s = n_str - int(props["String"].findtext("String"))
                        f = int(props["Fret"].findtext("Fret"))
                        tie = ne.find("Tie")
                        nt = []
                        if "HopoOrigin" in props:
                            nt.append("hp")
                        if "Slide" in props:
                            fl = int(props["Slide"].findtext("Flags") or 0)
                            nt += [c for bitv, c in ((1, "sl"), (2, "sl"), (4, "\\o"), (8, "/o"), (16, "s/"), (32, "s\\")) if fl & bitv]
                        bend = 0.0
                        if "Bended" in props:
                            def fv(name):
                                return float(props[name].findtext("Float") or 0) if name in props else 0.0
                            o, dst = fv("BendOriginValue"), fv("BendDestinationValue")
                            mid = fv("BendMiddleValue") if "BendMiddleValue" in props else max(o, dst)
                            bend = max(o, dst, mid) / 50.0  # 100 = a whole tone
                            if o > 0:
                                nt.append("pb")
                            if dst < max(o, mid):
                                nt.append("r")
                        if ne.find("Vibrato") is not None:
                            nt.append("~")
                        if "PalmMuted" in props:
                            nt.append("pm")
                        if ne.find("LetRing") is not None:
                            nt.append("lr")
                        if ne.find("AntiAccent") is not None:
                            nt.append("()")
                        if "Muted" in props:
                            nt.append("x")
                        if "Tapped" in props or "LeftHandTapped" in props:
                            btechs.append("T")
                        if "HarmonicType" in props:
                            ht = props["HarmonicType"].findtext("HType") or "Natural"
                            nt.append({"Natural": "NH", "Artificial": "AH", "Pinch": "PH", "Tap": "TH", "Semi": "SH"}.get(ht, "NH"))
                        if ne.find("Accent") is not None:
                            nt.append("acc")
                        if ne.find("Trill") is not None:
                            nt.append("tr")
                        ns.append({"s": s, "f": f, "tie": tie is not None and tie.get("destination") == "true", "techs": nt, "bend": bend})
                    out.append(dict(_beat(q, dur, value, dots, tup, not ns, grace, btechs, ns), voice=vi + 1))
                    q += dur
            for pos, bpm in bars[k]["tempos_at"]:
                q_at = pos * bars[k]["ts"][0] * 4.0 / bars[k]["ts"][1]
                hit = min((b for b in out if b.get("voice") == 1), key=lambda b: abs(b["q"] - q_at), default=None)
                if hit is not None and abs(hit["q"] - q_at) < 0.01:
                    hit["tempo"] = bpm
                elif out:
                    out.append(dict(_beat(q_at, 0, 4, 0, None, True, True, (), (), bpm), voice=1))
            tb.append(_voices(out))
        tracks.append({"name": (t.findtext("Name") or "").strip(), "tuning": tun, "capo": capo, "percussion": percussion, "bars": tb})
    for b in bars:
        b.pop("tempos_at", None)
    return {"title": title, "artist": artist, "tempo": tempo0, "bars": bars, "tracks": tracks}


# ---- MusicXML (partwise)
MX_VALUES = {"whole": 1, "half": 2, "quarter": 4, "eighth": 8, "16th": 16, "32nd": 32, "64th": 64, "128th": 128}
STEPS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def read_musicxml(xml):
    root = ET.fromstring(xml)
    if root.tag.endswith("score-timewise"):
        raise TabError("timewise MusicXML: export it as partwise")
    names = {sp.get("id"): (sp.findtext("part-name") or sp.get("id")) for sp in root.iterfind("part-list/score-part")}
    title = (root.findtext("work/work-title") or root.findtext("movement-title") or "").strip()
    artist = next((c.text or "" for c in root.iterfind("identification/creator") if c.get("type") in ("composer", "artist")), "")
    parts = list(root.iterfind("part"))
    bars, tracks, tempo0 = [], [], None
    for pi, part in enumerate(parts):
        div = 1
        ts = [4, 4]
        tuning = None
        capo = 0
        tb = []
        for mi, m in enumerate(part.iterfind("measure")):
            open_, close, alt, marker, tempos = False, 0, [], "", []
            cursor = 0.0
            beats = {}  # q -> beat (voice 1); chords join the beat
            last_q = 0.0
            for el in m:
                tag = el.tag
                if tag == "attributes":
                    div = int(el.findtext("divisions") or div)
                    if el.find("time") is not None:
                        ts = [int(el.findtext("time/beats") or 4), int(el.findtext("time/beat-type") or 4)]
                    sd = el.find("staff-details")
                    if sd is not None and sd.find("staff-tuning") is not None:
                        lines = {}
                        for st in sd.iterfind("staff-tuning"):
                            step = STEPS[st.findtext("tuning-step")] + int(float(st.findtext("tuning-alter") or 0))
                            lines[int(st.get("line"))] = 12 * (int(st.findtext("tuning-octave")) + 1) + step
                        tuning = [lines[k] for k in sorted(lines, reverse=True)]  # line 1 is the lowest string
                        capo = int(sd.findtext("capo") or 0)
                elif tag == "backup":
                    cursor -= int(el.findtext("duration") or 0) / div
                elif tag == "forward":
                    cursor += int(el.findtext("duration") or 0) / div
                elif tag == "direction":
                    snd = el.find("sound")
                    if snd is not None and snd.get("tempo"):
                        tempos.append((cursor, float(snd.get("tempo"))))
                    words = " ".join((w.text or "") for w in el.iterfind("direction-type/words"))
                    if re.search(r"P\.?\s*M\.?", words):
                        tempos.append((cursor, "pm"))
                    reh = el.findtext("direction-type/rehearsal")
                    if reh:
                        marker = reh.strip()
                elif tag == "sound" and el.get("tempo"):
                    tempos.append((cursor, float(el.get("tempo"))))
                elif tag == "barline":
                    rep = el.find("repeat")
                    if rep is not None and rep.get("direction") == "forward":
                        open_ = True
                    if rep is not None and rep.get("direction") == "backward":
                        close = max(2, int(rep.get("times") or 2))
                    end = el.find("ending")
                    if end is not None and end.get("type") == "start":
                        alt = [int(x) for x in re.findall(r"\d+", end.get("number") or "")]
                elif tag == "note":
                    voice = el.findtext("voice") or "1"
                    chord = el.find("chord") is not None
                    grace = el.find("grace") is not None
                    d = int(el.findtext("duration") or 0) / div if not grace else 0.0
                    q = last_q if chord else cursor
                    if not chord:
                        cursor += d
                        last_q = q
                    if voice != "1":
                        continue
                    value = MX_VALUES.get((el.findtext("type") or "").strip(), 0)
                    dots = len(el.findall("dot"))
                    tm = el.find("time-modification")
                    tup = [int(tm.findtext("actual-notes")), int(tm.findtext("normal-notes"))] if tm is not None else None
                    if not value:
                        value, dots = _value_of(d)
                    b = beats.get(round(q, 4))
                    if b is None:
                        b = beats[round(q, 4)] = _beat(q, d, value, dots, tup, True, grace)
                    if el.find("rest") is not None:
                        continue
                    pitch = el.find("pitch")
                    midi = None
                    if pitch is not None:
                        midi = 12 * (int(pitch.findtext("octave")) + 1) + STEPS[pitch.findtext("step")] + int(float(pitch.findtext("alter") or 0))
                    tech = el.find("notations/technical")
                    s = f = None
                    nt = []
                    if tech is not None:
                        if tech.findtext("string"):
                            s, f = int(tech.findtext("string")), int(tech.findtext("fret") or 0)
                        if tech.find("hammer-on") is not None and tech.find("hammer-on").get("type") == "start":
                            nt.append("hp")
                        if tech.find("pull-off") is not None and tech.find("pull-off").get("type") == "start":
                            nt.append("hp")
                        if tech.find("harmonic") is not None:
                            nt.append("AH" if tech.find("harmonic/artificial") is not None else "NH")
                        if tech.find("tap") is not None:
                            b["techs"] = sorted(set(b["techs"]) | {"T"})
                    bend = 0.0
                    if tech is not None and tech.find("bend") is not None:
                        bend = abs(float(tech.findtext("bend/bend-alter") or 2))
                        if tech.find("bend/release") is not None:
                            nt.append("r")
                        if tech.find("bend/pre-bend") is not None:
                            nt.append("pb")
                    nots = el.find("notations")
                    if nots is not None:
                        for sl in list(nots.iterfind("slide")) + list(nots.iterfind("glissando")):
                            if sl.get("type") == "start":
                                nt.append("sl")
                        if nots.find("ornaments/wavy-line") is not None or nots.find("ornaments/vibrato") is not None:
                            nt.append("~")
                    tie = any(t.get("type") == "stop" for t in el.iterfind("tie"))
                    if el.find("notehead") is not None and (el.findtext("notehead") or "").strip() == "x":
                        nt.append("x")
                    b["notes"].append({"s": s, "f": f, "midi": midi, "tie": tie, "techs": nt, "bend": bend})
                    b["rest"] = False
            out = sorted(beats.values(), key=lambda b: b["q"])
            pm_at = [q for q, v in tempos if v == "pm"]
            for q, bpm in tempos:
                if bpm == "pm":
                    continue
                if tempo0 is None and mi == 0 and q == 0:
                    tempo0 = bpm
                hit = next((b for b in out if abs(b["q"] - q) < 1e-3), None)
                if hit is not None:
                    hit["tempo"] = bpm
                else:
                    out.append(_beat(q, 0, 4, 0, None, True, True, (), (), bpm))
            for b in out:
                if pm_at and b["q"] >= pm_at[0] - 1e-6 and b["notes"]:
                    for n in b["notes"]:
                        n["techs"].append("pm")
            tb.append(sorted(out, key=lambda b: b["q"]))
            if pi == 0:
                bars.append({"ts": list(ts), "open": open_, "close": close, "alt": alt, "marker": marker})
        tun = tuning or list(STANDARD)
        for bar in tb:  # no string/fret written: fingered on the part's tuning
            for b in bar:
                for n in b["notes"]:
                    if n["s"] is None and n.get("midi") is not None:
                        pos = [(i + 1, n["midi"] - capo - o) for i, o in enumerate(tun) if 0 <= n["midi"] - capo - o <= FRETS]
                        n["s"], n["f"] = min(pos, key=lambda p: (p[1] > 12, p[1], p[0])) if pos else (None, None)
                b["notes"] = [n for n in b["notes"] if n["s"] is not None]
                for n in b["notes"]:
                    n.pop("midi", None)
        tracks.append({"name": names.get(part.get("id"), f"Part {pi + 1}"), "tuning": list(tun), "capo": capo,
                       "percussion": False, "bars": tb})
    return {"title": title, "artist": artist, "tempo": tempo0 or 120.0, "bars": bars, "tracks": tracks}


def _value_of(d):
    """A duration in quarters -> (written value, dots), the nearest plain or dotted value."""
    best = (4, 0)
    err = 1e9
    for v in VALUES:
        for dots in (0, 1):
            e = abs(_dur(v, dots) - d)
            if e < err:
                best, err = (v, dots), e
    return best


# ---------------------------------------------------------------- one track, kept per song
def summary(score):
    """Each track: {index, name, strings, tuning, tuning_name, capo, notes, percussion, guitar}."""
    out = []
    for i, t in enumerate(score["tracks"]):
        n = sum(len(b["notes"]) for bar in t["bars"] for b in bar)
        guitarish = not t["percussion"] and 6 <= len(t["tuning"]) <= 8 and min(t["tuning"]) < 52
        out.append({"index": i, "name": t["name"], "strings": len(t["tuning"]), "tuning": t["tuning"],
                    "tuning_name": tuning_name(t["tuning"]), "capo": t["capo"], "notes": n, "percussion": t["percussion"],
                    "guitar": guitarish and bool(re.search(r"(?i)guit|gtr|lead|rhythm|solo|petrucci|dist|clean", t["name"] or "") or guitarish)})
    return out


def pick_track(score, track=None, prefer_name=None):
    """The track to keep: the one asked for, else one named like the last one kept, else the guitar
    track with the most notes. -> index."""
    ts = summary(score)
    if track is not None:
        if not 0 <= int(track) < len(ts):
            raise TabError(f"no track {track}: the file has {len(ts)}")
        return int(track)
    if prefer_name:
        hit = next((t for t in ts if t["name"] == prefer_name and t["notes"]), None)
        if hit:
            return hit["index"]
    cands = [t for t in ts if t["guitar"] and t["notes"]] or [t for t in ts if not t["percussion"] and t["notes"]]
    if not cands:
        raise TabError("no track with notes in this file")
    return max(cands, key=lambda t: (bool(re.search(r"(?i)guit|gtr", t["name"] or "")), t["notes"]))["index"]


def techniques(bars):
    """Hammer-on vs pull-off, and a slide's direction, from the next note on the same string."""
    flat = [(bi, k, n) for bi, bar in enumerate(bars) for k, b in enumerate(bar) for n in b["notes"]]
    nxt = {}
    for i in range(len(flat) - 1, -1, -1):
        bi, k, n = flat[i]
        n["_next"] = nxt.get(n["s"])
        nxt[n["s"]] = n
    for _, _, n in flat:
        after = n.pop("_next", None)
        t = n["techs"]
        if "hp" in t:
            t.remove("hp")
            t.append("p" if after is not None and after["f"] < n["f"] else "h")
        if "sl" in t:
            t.remove("sl")
            t.append("\\" if after is not None and after["f"] < n["f"] else "/")


OTHER = r"(?i)\b(keys?|keyboards?|piano|synth\w*|organ|strings|bass|voc\w*|voice|choir|drums?|continuum|lap ?steel)\b"


def _plays(track, k):
    return k < len(track["bars"]) and any(b["notes"] for b in track["bars"][k])


def fills(score, track):
    """{bar: track} where the kept guitar rests a whole bar and another guitar in the same tuning plays: a
    solo is often a track of its own, and a player wants the part, not the gap (D124). Within a run of such
    bars the guitar that plays most of it takes them all; keyboards and basses never do."""
    t = score["tracks"][track]
    if t["percussion"] or re.search(OTHER, t["name"] or ""):
        return {}
    others = [i for i, o in enumerate(score["tracks"]) if i != track and not o["percussion"] and o["tuning"] == t["tuning"]
              and o["capo"] == t["capo"] and not re.search(OTHER, o["name"] or "")]
    out, k, n = {}, 0, len(score["bars"])
    while k < n:
        if _plays(t, k):
            k += 1
            continue
        end = k
        while end < n and not _plays(t, end):
            end += 1
        run = range(k, end)
        best = max(others, key=lambda i: sum(_plays(score["tracks"][i], b) for b in run), default=None)
        if best is not None:
            out.update({b: best for b in run if _plays(score["tracks"][best], b)})
        k = end
    return out


def keep(score, track, path=None):
    """The song's tab as kept: one track (its silent bars from another guitar: fills), with what the view needs,
    and the file's tracks listed."""
    t = score["tracks"][track]
    fill = fills(score, track)
    bars = []
    for k, mb in enumerate(score["bars"]):
        from_ = score["tracks"][fill.get(k, track)]
        beats = from_["bars"][k] if k < len(from_["bars"]) else []
        # the tempo is the band's, whichever track the file wrote it on (As I Am's is on the drums)
        tempos = {round(b["q"], 6): b["tempo"] for x in score["tracks"] if k < len(x["bars"])
                  for b in x["bars"][k] if b.get("tempo")}
        bars.append({**mb, "beats": beats, "tempos": sorted(tempos.items())})
    techniques([b["beats"] for b in bars])
    tuning = [int(x) + int(t["capo"]) for x in t["tuning"]]
    for bar in bars:
        for b in bar["beats"]:
            for n in b["notes"]:
                n["midi"] = tuning[n["s"] - 1] + n["f"] if 1 <= n["s"] <= len(tuning) else None
    return {"version": VERSION, "source": "file", "file": Path(path).name if path else "", "title": score["title"],
            "artist": score["artist"], "tempo": score["tempo"], "tracks": summary(score), "track": track,
            "track_name": t["name"], "filled": sorted({score["tracks"][i]["name"] for i in fill.values()}), "tuning": tuning, "capo": int(t["capo"]), "bars": bars}


# ---------------------------------------------------------------- repeats and the tab's own clock
def play_order(bars, limit=4000):
    """The written bars in the order they're played: repeats (with their counts) and alternate
    endings unrolled. (Codas and D.S. aren't followed: a tab that uses them plays straight through.)"""
    order, i, start, passno, closes = [], 0, 0, 1, {}
    n = len(bars)
    while i < n and len(order) < limit:
        b = bars[i]
        if b.get("open") and i != start:
            start, passno = i, 1
        if b.get("alt") and passno not in b["alt"]:
            i += 1
            continue
        order.append(i)
        plays = int(b.get("close") or 0)
        if plays:
            done = closes.get(i, 0)
            if done < plays - 1:
                closes[i] = done + 1
                passno += 1
                i = start
                continue
            closes[i] = 0
            start, passno = i + 1, 1
        i += 1
    return order


def bar_quarters(bar):
    num, den = bar.get("ts") or [4, 4]
    return num * 4.0 / den


def timeline(tab):
    """The played bars on the tab's own clock: [{bar (written index), n (its number, from 1), q0
    (quarters from the start), s0 and s1 (tab seconds), tempo at its start, events [(q, bpm)]}]."""
    out = []
    tempo = float(tab.get("tempo") or 120)
    q0 = 0.0
    s = 0.0
    for k in play_order(tab["bars"]):
        bar = tab["bars"][k]
        ev = sorted({**{q: bpm for q, bpm in bar.get("tempos") or []},
                     **{round(b["q"], 6): b["tempo"] for b in bar["beats"] if b.get("tempo")}}.items())
        start_tempo = ev[0][1] if ev and ev[0][0] <= 1e-6 else tempo
        length = bar_quarters(bar)
        pts, cur = [(0.0, start_tempo)], start_tempo
        for q, bpm in ev:
            if q > 1e-6:
                pts.append((q, bpm))
        secs = 0.0
        for j, (q, bpm) in enumerate(pts):
            nxt = pts[j + 1][0] if j + 1 < len(pts) else length
            secs += (nxt - q) * 60.0 / bpm
            cur = bpm
        out.append({"bar": k, "n": k + 1, "q0": q0, "len": length, "s0": s, "s1": s + secs, "tempo": start_tempo, "pts": pts})
        tempo = cur
        q0 += length
        s += secs
    return out


def tab_seconds(tb, q):
    """Seconds into a played bar at q quarters from its start (its tempo changes followed)."""
    pts = tb["pts"]
    s = 0.0
    for j, (qa, bpm) in enumerate(pts):
        qb = pts[j + 1][0] if j + 1 < len(pts) else max(tb["len"], q)
        if q <= qb:
            return s + (q - qa) * 60.0 / bpm
        s += (qb - qa) * 60.0 / bpm
    return s


def attacks(tab, tl=None):
    """Every note attack in play order, ties merged into their first note: [{p (played bar), bar,
    beat (index in the bar), q (in the bar), s (string), f, midi, tie_q (quarters it rings, ties
    included), dur_q, ts (tab seconds), techs, bend, grace}]."""
    tl = tl or timeline(tab)
    out = []
    open_ = {}  # string -> the note a tie would extend
    for p, tb in enumerate(tl):
        bar = tab["bars"][tb["bar"]]
        for k, b in enumerate(bar["beats"]):
            for n in b["notes"]:
                if n.get("midi") is None:
                    continue
                if n.get("tie") and n["s"] in open_:
                    open_[n["s"]]["dur_q"] += b["dur"]
                    continue
                if "x" in n.get("techs", ()):
                    open_.pop(n["s"], None)
                    continue
                a = {"p": p, "bar": tb["bar"], "beat": k, "q": b["q"], "s": n["s"], "f": n["f"], "midi": n["midi"],
                     "dur_q": b["dur"], "ts": tb["s0"] + tab_seconds(tb, b["q"]), "techs": list(n.get("techs") or []) + list(b.get("techs") or []),
                     "bend": float(n.get("bend") or 0), "grace": bool(b.get("grace"))}
                out.append(a)
                open_[n["s"]] = a
    return out


# ---------------------------------------------------------------- laying the tab on the record
FRAME = 0.01  # s
SIGMA = 0.03  # s: how far an onset's evidence spreads


def _onset_matrix(rec_notes, length_s):
    """The record's transcribed onsets as 13 rows (12 pitch classes + any pitch) of FRAME bins,
    each onset spread over SIGMA."""
    import numpy as np
    n = int(length_s / FRAME) + 200
    m = np.zeros((13, n))
    for t, _, midi, amp in rec_notes:
        k = int(round(t / FRAME))
        if 0 <= k < n:
            w = min(1.0, 0.4 + float(amp))
            m[int(midi) % 12, k] = max(m[int(midi) % 12, k], w)
            m[12, k] = max(m[12, k], w)
    r = int(3 * SIGMA / FRAME)
    g = np.exp(-0.5 * (np.arange(-r, r + 1) * FRAME / SIGMA) ** 2)
    for i in range(13):
        m[i] = np.convolve(m[i], g, mode="same")
    return np.minimum(m, 1.0)


def _score_at(m, pcs, times):
    """Each attack's evidence in m at these times (s): its pitch class, plus a little for any onset."""
    import numpy as np
    k = np.clip(np.round(np.asarray(times) / FRAME).astype(int), 0, m.shape[1] - 1)
    return m[pcs, k] + 0.25 * m[12, k]


REFINE = (0.08, 2, 4)  # a bar moves to its notes' median miss: within (s), from at least (notes), rounds


def align(tab, rec_notes, beats=None, song_len=None, nudge=0.0, scales=None, drift=0.06):
    """The tab's played bars on the record's time. rec_notes: the stem's notes [[t, d, midi, amp]]
    (notes.json, on the Record's clock); beats: the record's beat times, for snapping bar lines.
    -> {"offset", "scale", "bars": [{p, t0, t1, err_ms, found, n}], "error_ms" (median), "found" (share),
    "method"}. Without rec_notes the tab starts at nudge, at its own tempo."""
    import numpy as np
    tl = timeline(tab)
    at = attacks(tab, tl)
    total = tl[-1]["s1"] if tl else 0.0
    if not at or not rec_notes:
        bars = [{"p": p, "t0": nudge + tb["s0"], "t1": nudge + tb["s1"], "err_ms": None, "found": None, "n": 0}
                for p, tb in enumerate(tl)]
        return {"offset": nudge, "scale": 1.0, "bars": bars, "error_ms": None, "found": None, "method": "tempo"}
    rec_notes = [x for x in rec_notes if x[0] >= 0]
    song_len = song_len or (max(x[0] + x[1] for x in rec_notes) + 2.0)
    m = _onset_matrix(rec_notes, max(song_len, total * 1.2) + 5)
    pcs = np.array([a["midi"] % 12 for a in at])
    ts = np.array([a["ts"] for a in at])
    n = m.shape[1]
    size = 1 << int(math.ceil(math.log2(2 * n)))
    spec = [np.fft.rfft(m[i], size) for i in range(13)]
    best = (-1.0, 0.0, 1.0)
    for k in (scales if scales is not None else np.arange(0.90, 1.1001, 0.005)):
        imp = np.zeros((13, size))
        idx = np.round(ts * k / FRAME).astype(int)
        ok = idx < size
        np.add.at(imp, (pcs[ok], idx[ok]), 1.0)
        np.add.at(imp, (np.full(ok.sum(), 12), idx[ok]), 0.25)
        corr = np.zeros(size)
        for i in range(13):
            if imp[i].any():
                corr += np.fft.irfft(spec[i] * np.conj(np.fft.rfft(imp[i], size)), size)
        # offsets from -total (the tab starts before the record) to the song's end
        lags = np.concatenate([np.arange(0, n), np.arange(-min(n, int(total * k / FRAME) + 1), 0)])
        vals = corr[lags % size]
        j = int(np.argmax(vals))
        if vals[j] > best[0]:
            best = (float(vals[j]), lags[j] * FRAME, float(k))
    _, offset, scale = best
    # per bar: an offset on top of the global fit, Viterbi over bars (drift costs, evidence pays)
    states = np.arange(-0.6, 0.6001, FRAME)
    nb = len(tl)
    emit = np.zeros((nb, len(states)))
    per_bar = [[] for _ in range(nb)]
    for i, a in enumerate(at):
        per_bar[a["p"]].append(i)
    for p in range(nb):
        idx = per_bar[p]
        if not idx:
            continue
        base = offset + scale * ts[idx]
        tt = base[None, :] + states[:, None]
        k = np.clip(np.round(tt / FRAME).astype(int), 0, n - 1)
        ev = m[pcs[idx][None, :], k] + 0.25 * m[12, k]
        emit[p] = ev.sum(axis=1) / max(1, len(idx)) * min(len(idx), 8)
    cost = -emit[0].copy()
    back = np.zeros((nb, len(states)), dtype=int)
    jump = drift * np.abs(states[:, None] - states[None, :]) / FRAME  # per 10 ms of change between neighbours
    for p in range(1, nb):
        tot = cost[None, :] + jump  # [to, from]
        back[p] = np.argmin(tot, axis=1)
        cost = tot[np.arange(len(states)), back[p]] - emit[p]
    path = [int(np.argmin(cost))]
    for p in range(nb - 1, 0, -1):
        path.append(int(back[p][path[-1]]))
    path = path[::-1]
    starts = [offset + scale * tl[p]["s0"] + states[path[p]] for p in range(nb)]
    # then each bar on its own evidence: the median signed miss of its notes that found their pitch class
    # within 80 ms (two rounds; a bar with fewer than two such notes keeps the Viterbi's place)
    rec_by_pc = {}
    for t, _, midi, _ in rec_notes:
        rec_by_pc.setdefault(int(midi) % 12, []).append(t)
    for v in rec_by_pc.values():
        v.sort()

    def miss(t, pc):
        cand = rec_by_pc.get(pc, [])
        j = _bisect(cand, t)
        near = [cand[x] - t for x in (j - 1, j) if 0 <= x < len(cand)]
        return min(near, key=abs, default=None)
    for _ in range(REFINE[2]):
        ends = starts[1:] + [starts[-1] + scale * (tl[-1]["s1"] - tl[-1]["s0"])]
        moved = list(starts)
        for p in range(nb):
            ds = [d for i in per_bar[p] for d in [miss(place(tl[p], starts[p], ends[p], at[i]["q"]), at[i]["midi"] % 12)]
                  if d is not None and abs(d) <= REFINE[0]]
            if len(ds) >= REFINE[1]:
                moved[p] = starts[p] + float(np.median(ds))
        starts = moved
    even = _even_clock(tl, per_bar, at, starts, offset, scale, miss)
    if even is not None:
        starts, scale = even
        offset = starts[0]
    chain = _section_clocks(tl, per_bar, at, starts, offset, scale, m, miss) if even is None else None
    if chain is not None:
        starts, even = chain, chain
        offset = starts[0]
        scale = (starts[-1] - starts[0]) / max(1e-9, tl[-1]["s0"] - tl[0]["s0"])
    starts = [x + nudge for x in starts]
    if beats and even is None:
        bt = np.asarray(sorted(beats))
        for p in range(nb):
            j = int(np.searchsorted(bt, starts[p]))
            near = [bt[x] for x in (j - 1, j) if 0 <= x < len(bt)]
            if near:
                c = min(near, key=lambda x: abs(x - starts[p]))
                if abs(c - starts[p]) <= 0.04:
                    starts[p] = float(c)
    ends = starts[1:] + [starts[-1] + scale * (tl[-1]["s1"] - tl[-1]["s0"])]
    out = []
    errs, found_all, n_all = [], 0, 0
    for p, tb in enumerate(tl):
        e, f = [], 0
        for i in per_bar[p]:
            a = at[i]
            t = place(tb, starts[p], ends[p], a["q"])
            cand = rec_by_pc.get(a["midi"] % 12, [])
            j = _bisect(cand, t)
            near = [cand[x] for x in (j - 1, j) if 0 <= x < len(cand)]
            d = min((abs(x - t) for x in near), default=None)
            if d is not None and d <= 0.12:
                e.append(d * 1000)
                f += 1
        cnt = len(per_bar[p])
        found_all += f
        n_all += cnt
        err = float(np.median(e)) if e else None
        if err is not None:
            errs.append(err)
        out.append({"p": p, "t0": round(starts[p], 4), "t1": round(ends[p], 4), "err_ms": None if err is None else round(err, 1),
                    "found": round(f / cnt, 3) if cnt else None, "n": cnt})
    return {"offset": round(offset + nudge, 4), "scale": round(scale, 4), "bars": out,
            "error_ms": round(float(np.median(errs)), 1) if errs else None,
            "found": round(found_all / n_all, 3) if n_all else None,
            "method": "notes+sections" if chain is not None else "notes+clock" if even is not None else "notes+grid" if beats else "notes"}


REACH = 12.0       # s: how far from the global fit a section may sit
PIECE = 8          # bars: a section's tempo is fitted this many at a time (or up to the tab's next tempo)
BREAK = 8.0        # notes of evidence a cut in the tab's clock has to buy (a pause the file doesn't write)


def _section_clocks(tl, per_bar, at, starts, offset, scale, m, miss):
    """A file whose tempos are each a little off the record's (D127: In the Name of God, 1-3 % by section): every few
    bars at their own steady tempo, each piece starting where the one before ends. Viterbi over (start, tempo).
    -> the bars' starts, or None when they don't beat the bars bent one by one."""
    import numpy as np
    notes = [(p, tab_seconds(tl[p], at[i]["q"]), at[i]["midi"] % 12, at[i]["q"]) for p in range(len(tl)) for i in per_bar[p]]
    if len(notes) < 40:
        return None
    pieces, a = [], 0
    for p in range(1, len(tl) + 1):
        if p == len(tl) or tl[p]["tempo"] != tl[p - 1]["tempo"] or p - a >= PIECE:
            pieces.append((a, p))
            a = p
    w = int(2.0 / FRAME)  # evidence over what any place nearby would get: a busy stretch isn't a better one
    box = np.ones(2 * w + 1) / (2 * w + 1)
    ev = m - np.array([np.convolve(row, box, mode="same") for row in m])
    ks = np.arange(0.95, 1.0501, 0.0025)
    step = 0.02
    grid = np.arange(-REACH, REACH + step / 2, step)
    nom = [offset + scale * tl[a]["s0"] for a, _ in pieces] + [offset + scale * tl[-1]["s1"]]
    turn = 60.0 * np.abs(ks[:, None] - ks[None, :])  # notes of evidence per change of tempo: 1.5 for 2.5 %
    cost, back = np.zeros((len(grid), len(ks))), []
    for j, (a, b) in enumerate(pieces):
        mine = [n for n in notes if a <= n[0] < b]
        got = np.zeros((len(grid), len(ks)))
        if mine:
            ts = np.array([tl[n[0]]["s0"] - tl[a]["s0"] + n[1] for n in mine])
            pcs = np.array([n[2] for n in mine])
            for c, k in enumerate(ks):
                f = np.round((nom[j] + grid[:, None] + k * ts[None, :]) / FRAME).astype(int)
                ok = (f >= 0) & (f < ev.shape[1])
                f = np.clip(f, 0, ev.shape[1] - 1)
                got[:, c] = ((ev[pcs[None, :], f] + 0.25 * ev[12, f]) * ok).sum(axis=1)
        if j == 0:
            best = got
        else:
            from_k = (cost[:, None, :] - turn[None, :, :])  # [start, to, from]
            kk = np.argmax(from_k, axis=2)
            stay = np.take_along_axis(from_k, kk[:, :, None], axis=2)[:, :, 0]
            top = np.argmax(stay, axis=0)
            cut = stay[top, np.arange(len(ks))] - BREAK
            use = cut[None, :] > stay
            pre = np.where(use, top[None, :], np.arange(len(grid))[:, None])
            back.append((pre, np.where(use, kk[top, np.arange(len(ks))][None, :], kk)))
            best = np.maximum(stay, cut[None, :]) + got
        # the end of this piece is the next one's start
        cost = np.full_like(best, -1e9)
        length = tl[b - 1]["s1"] - tl[a]["s0"]
        for c, k in enumerate(ks):
            at_end = nom[j] + grid + k * length - nom[j + 1]
            cost[:, c] = np.interp(grid, at_end, best[:, c], left=-1e9, right=-1e9)
        if j + 1 == len(pieces):
            g, c = np.unravel_index(int(np.argmax(best)), best.shape)
    out = [0.0] * len(tl)
    for j in range(len(pieces) - 1, -1, -1):
        a, b = pieces[j]
        t0 = nom[j] + grid[g]
        for p in range(a, b):
            out[p] = float(t0 + ks[c] * (tl[p]["s0"] - tl[a]["s0"]))
        if j:
            pre, frm = back[j - 1]
            g, c = int(pre[g, c]), int(frm[g, c])
            length = tl[a - 1]["s1"] - tl[pieces[j - 1][0]]["s0"]
            g = int(np.clip(round((nom[j] + grid[g] - ks[c] * length - nom[j - 1] + REACH) / step), 0, len(grid) - 1))
    # the grids are coarse: a slow lean onto the notes, as the even clock's

    def ends_of(st):
        return st[1:] + [st[-1] + (tl[-1]["s1"] - tl[-1]["s0"]) * scale]

    def misses(st):
        en = ends_of(st)
        return [(n[0], miss(place(tl[n[0]], st[n[0]], en[n[0]], n[3]), n[2])) for n in notes]
    for _ in range(2):
        by_bar = [[] for _ in tl]
        for p, d in misses(out):
            if d is not None and abs(d) <= 0.1:
                by_bar[p].append(d)
        lean = np.zeros(len(tl))
        for p in range(len(tl)):
            ds = [d for x in by_bar[max(0, p - 3):p + 4] for d in x]
            lean[p] = float(np.median(ds)) if len(ds) >= 12 else 0.0
        lean = np.convolve(np.pad(lean, 2, mode="edge"), np.ones(5) / 5, mode="valid")
        out = [x + float(y) for x, y in zip(out, lean)]

    def share(st):
        return sum(d is not None and abs(d) <= CLOSE for _, d in misses(st)) / len(notes)
    return out if share(out) > share(starts) and all(y > x for x, y in zip(out, out[1:])) else None


CLOSE = 0.04       # s: a note this near the record's is in time
STEADY = 0.9       # an even clock is the record's own when it finds this share of what bending every bar finds (each bar free
                   # to chase wrong notes finds some by luck: As I Am, 0.94 on a record that keeps a click)
SLOW = 6           # bars either side: how slowly an even clock may lean


def _even_clock(tl, per_bar, at, starts, offset, scale, miss):
    """A record played to a click (D124): the tab's own tempo map, one offset, and a lean no faster than a
    dozen bars. Bending bar by bar chases wrong notes there, and moved some of As I Am's bars 0.19 s.
    -> (starts, scale), or None when the band breathes and the bars must follow it."""
    import numpy as np
    notes = [(p, tl[p]["s0"] + tab_seconds(tl[p], at[i]["q"]), at[i]["midi"] % 12, at[i]["q"])
             for p in range(len(tl)) for i in per_bar[p]]
    if len(notes) < 40:
        return None

    def share(times):
        ds = [miss(t, n[2]) for t, n in zip(times, notes)]
        return sum(d is not None and abs(d) <= CLOSE for d in ds) / len(ds)
    lens = [tb["s1"] - tb["s0"] for tb in tl]
    ends = starts[1:] + [starts[-1] + scale * lens[-1]]
    bent = share([place(tl[p], starts[p], ends[p], q) for p, _, _, q in notes])
    some = notes[::max(1, len(notes) // 400)]
    best = (-1, offset, scale)
    for k in np.arange(scale - 0.004, scale + 0.0041, 0.0005):
        for o in np.arange(offset - 0.1, offset + 0.101, 0.01):
            ds = [miss(o + k * t, pc) for _, t, pc, _ in some]
            v = sum(max(0.0, 1 - abs(d) / 0.06) for d in ds if d is not None)
            if v > best[0]:
                best = (v, float(o), float(k))
    _, o, k = best
    lean = np.zeros(len(tl))
    by_bar = [[] for _ in tl]
    for p, t, pc, _ in notes:
        d = miss(o + k * t, pc)
        if d is not None and abs(d) <= 0.08:
            by_bar[p].append(d)
    for p in range(len(tl)):
        ds = [d for b in by_bar[max(0, p - SLOW):p + SLOW + 1] for d in b]
        lean[p] = float(np.median(ds)) if len(ds) >= 12 else 0.0
    w = 2 * SLOW + 1
    lean = np.convolve(np.pad(lean, SLOW, mode="edge"), np.ones(w) / w, mode="valid")
    even = share([o + k * t + lean[p] for p, t, _, _ in notes])
    if even < STEADY * bent:
        return None
    return [float(o + k * tb["s0"] + lean[p]) for p, tb in enumerate(tl)], k


PEAK = 2.2  # an average attack this much over its surroundings is a place: As I Am 2.8, bar lines put at random under 1.4
AGREE = 0.4  # and this share of the bars has a hit there (As I Am 0.69, bar lines put at random 0.28)


def drum_lag(x, sr, bars, reach=0.08):
    """How far the drums hit from the bar lines, in s (negative: before them): the attacks of a mono drum stem
    averaged over every bar line. -> None unless they agree on one place (a clear peak)."""
    import numpy as np
    hop = max(1, sr // 1000)
    x = np.diff(np.asarray(x, dtype=np.float64), prepend=0.0)
    e = np.sqrt((x[:len(x) // hop * hop].reshape(-1, hop) ** 2).mean(axis=1))
    e = np.log(1e-4 * (e.max() or 1.0) + np.convolve(e, np.ones(3) / 3, "same"))
    rise = np.maximum(0.0, e[4:] - e[:-4])  # over 4 ms: rise[i] is centred on i + 2 ms
    w, rows = int(reach * 1000), []
    for t in bars:
        c = int(round(t * sr / hop)) - 2
        if c - w >= 0 and c + w + 1 <= len(rise):
            rows.append(np.minimum(rise[c - w:c + w + 1], 2.0))
    if len(rows) < 16:
        return None
    rows = np.array(rows)
    prof = np.convolve(rows.sum(axis=0), np.ones(9) / 9, "same")
    k = int(np.argmax(prof))
    agree = (rows[:, max(0, k - 12):k + 13].max(axis=1) > 0.5).mean()  # bars with a hit within 12 ms of there
    clear = prof[k] >= PEAK * max(np.median(prof), 1e-9) and agree >= AGREE
    return (k - w) * hop / sr if clear else None


STRETCH = 48  # bars: the drums are read this many at a time under a tab laid section by section


def _sections_onto_drums(al, x, sr, lag):
    """Each section has its own small error (D127), so the lag is read stretch by stretch, on the bars and their
    halves, and slides between the stretches where the drums are clear. Fewer than three of those: left alone."""
    import numpy as np
    bars, at, ds = al["bars"], [], []
    for a in range(0, max(1, len(bars) - STRETCH // 2), STRETCH // 2):
        some = [b for b in bars[a:a + STRETCH] if b["n"]]
        d = drum_lag(x, sr, [b["t0"] + lag + h * (b["t1"] - b["t0"]) for b in some for h in (0, 0.5)])
        if d is not None:
            at.append(a + STRETCH / 2)
            ds.append(d)
    if len(ds) < 3:
        return al
    ds = [float(np.median(ds[max(0, i - 1):i + 2])) for i in range(len(ds))]  # one odd stretch doesn't pull its bars
    by = np.interp(np.arange(len(bars) + 1), at, ds)
    moved = [{**b, "t0": round(b["t0"] + float(by[i]), 4), "t1": round(b["t1"] + float(by[i + 1]), 4)} for i, b in enumerate(bars)]
    return {**al, "bars": moved, "offset": moved[0]["t0"], "method": al["method"] + "+drums", "drums_ms": round(float(np.median(ds)) * 1000, 1)}


def _onto_drums(song_id, al):
    """Lay an even-clock alignment on the record's drums (D124). basic-pitch hears a distorted attack late
    (As I Am: every bar 38 ms), and the judge would call a player in time with the band early."""
    f = _stems(song_id) / "drums.flac"
    if al.get("method") not in ("notes+clock", "notes+sections") or not f.is_file():
        return al
    import subprocess

    import numpy as np
    import studio
    sr = 16000
    p = subprocess.run(["ffmpeg", "-threads", "1", "-v", "error", "-i", str(f), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                       capture_output=True)
    if p.returncode or not p.stdout:
        return al
    lag = float(studio.stem_lag(song_id))
    x = np.frombuffer(p.stdout, "f4")
    if al["method"] == "notes+sections":
        return _sections_onto_drums(al, x, sr, lag)
    d = drum_lag(x, sr, [b["t0"] + lag for b in al["bars"] if b["n"]])
    if d is None:
        return al
    return {**shift_alignment(al, d), "method": al["method"] + "+drums", "drums_ms": round(d * 1000, 1)}


def _lay(song_id, tab):
    """The tab on this song's record, the owner's nudge last (their ear wins)."""
    al = _onto_drums(song_id, align(tab, rec_notes(song_id), rec_beats(song_id)))
    by_ear = settings(song_id)["nudge"]
    return shift_alignment(al, by_ear) if by_ear else al


def _bisect(a, x):
    import bisect
    return bisect.bisect_left(a, x)


def place(tb, t0, t1, q):
    """Record time of q quarters into a played bar laid from t0 to t1 (its tempo changes kept)."""
    span = tb["s1"] - tb["s0"]
    return t0 + (tab_seconds(tb, q) / span if span > 0 else 0.0) * (t1 - t0)


def shift_alignment(al, ds):
    """The owner's nudge by ear: every bar ds seconds later."""
    return {**al, "offset": round(al["offset"] + ds, 4),
            "bars": [{**b, "t0": round(b["t0"] + ds, 4), "t1": round(b["t1"] + ds, 4)} for b in al["bars"]]}


# ---------------------------------------------------------------- kept per song
def _stems(song_id):
    import studio
    return studio.stems_dir(song_id)


def tab_path(song_id):
    return _stems(song_id) / "tab.json"


def settings_path(song_id):
    return _stems(song_id) / "tab.settings.json"


def load(song_id):
    """The song's imported tab (with its alignment), or None. GUITARMOOD_NO_TAB=1 hides every tab (the layout
    audit's AUTO view of a song that has one)."""
    if os.environ.get("GUITARMOOD_NO_TAB"):
        return None
    try:
        t = json.loads(tab_path(song_id).read_text())
    except (OSError, ValueError):
        return None
    return t if t.get("version") == VERSION else None


def settings(song_id):
    """The owner's choices for a song: {mode: "recorded"|"mine"|None, nudge (s), tuning (a name, when
    no tab says), track_name}."""
    try:
        s = json.loads(settings_path(song_id).read_text())
    except (OSError, ValueError):
        s = {}
    return {"mode": s.get("mode"), "nudge": float(s.get("nudge") or 0.0), "tuning": s.get("tuning"),
            "track_name": s.get("track_name")}


def save_settings(song_id, **change):
    s = {**settings(song_id), **change}
    p = settings_path(song_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=1))
    os.replace(tmp, p)
    return s


def _write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj))
    os.replace(tmp, path)


def rec_notes(song_id):
    """The stem's transcription (notes.json) if made: [[t, d, midi, amp]] on the Record's clock."""
    try:
        n = json.loads((_stems(song_id) / "notes.json").read_text())
        return n.get("notes") or []
    except (OSError, ValueError):
        return []


def rec_beats(song_id):
    """The record's beats (STUDIO's whole-song grid, D68), if analysed: [t]."""
    try:
        import studio_analysis
        g = studio_analysis.cached_song_grid(song_id)
    except Exception:  # noqa: BLE001 - librosa missing in this environment, or no grid yet
        g = None
    return [b[0] for b in (g or {}).get("beats") or []]


def import_file(song_id, path, track=None):
    """Read a tab file, keep its track (tab.json, the file as tab-source.<ext>) and lay it on the
    record. -> the kept tab."""
    path = Path(path).expanduser()
    if path.suffix.lower() not in EXTS:
        raise TabError(f"{path.name}: not a tab file GuitarMood reads ({', '.join(EXTS)})")
    score = read(path)
    st = settings(song_id)
    k = pick_track(score, track, None if track is not None else st.get("track_name"))
    tab = keep(score, k, path)
    d = _stems(song_id)
    d.mkdir(parents=True, exist_ok=True)
    src = d / f"tab-source{path.suffix.lower()}"
    for old in d.glob("tab-source.*"):
        if old != src:
            old.unlink(missing_ok=True)
    if path.resolve() != src.resolve():
        shutil.copyfile(path, src)
    tab["source_path"] = src.name
    tab["align"] = _lay(song_id, tab)
    _write(tab_path(song_id), tab)
    save_settings(song_id, track_name=tab["track_name"])
    return tab


def realign(song_id):
    tab = load(song_id)
    if tab is None:
        raise TabError(f"{song_id} has no tab imported")
    tab["align"] = _lay(song_id, tab)
    _write(tab_path(song_id), tab)
    return tab


def nudge(song_id, ds):
    """Move the tab ds seconds later on the record (the owner's ear wins), kept for re-alignments."""
    tab = load(song_id)
    st = save_settings(song_id, nudge=round(settings(song_id)["nudge"] + float(ds), 4))
    if tab is not None:
        tab["align"] = shift_alignment(tab["align"], float(ds))
        _write(tab_path(song_id), tab)
    return st


def remove(song_id):
    """Forget the song's tab (back to the AUTO guess)."""
    d = _stems(song_id)
    for f in [tab_path(song_id), *d.glob("tab-source.*")]:
        f.unlink(missing_ok=True)


def song_tuning(song_id, tab=None):
    """The record's tuning: {strings (string 1 first), name, labels, source: "file"|"owner"|"songs.csv"|"assumed"}."""
    tab = tab if tab is not None else load(song_id)
    if tab:
        t = tab["tuning"]
        return {"strings": list(t), "name": tuning_name(t), "labels": labels(t), "source": "file"}
    st = settings(song_id)
    if st.get("tuning") and named(st["tuning"]):
        t = named(st["tuning"])
        return {"strings": list(t), "name": tuning_name(t), "labels": labels(t), "source": "owner"}
    row = _songs_row(song_id)
    if row and named(row.get("tuning")):
        t = named(row["tuning"])
        return {"strings": list(t), "name": tuning_name(t), "labels": labels(t), "source": "songs.csv"}
    if row and int(row.get("record_st") or 0):
        t = tuple(x + int(row["record_st"]) for x in STANDARD)
        return {"strings": list(t), "name": tuning_name(t), "labels": labels(t), "source": "songs.csv"}
    return {"strings": list(STANDARD), "name": "E standard", "labels": labels(STANDARD), "source": "assumed"}


def _norm(x):
    """rig._norm without importing rig: a title for matching (no "(Remastered)", punctuation or "the")."""
    t = re.sub(r"\s*[\(\[].*?[\)\]]", "", str(x or "").lower())
    t = re.split(r"\s+-\s+", t)[0]
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    return re.sub(r"^the\s+", "", t)


def _songs_row(song_id):
    """The song's rigs/songs.csv row, by its id (STUDIO names a song by a slug of its file's name): the
    same title, else a title of 12 letters or more inside it ("dream-theater-in-the-name-of-god-remastered").
    No ffprobe: this runs on every NOTES refresh."""
    import csv
    path = Path(__file__).resolve().parent / "rigs" / "songs.csv"
    try:
        with open(path, newline="") as f:
            rows = list(csv.DictReader(f))
    except OSError:
        return None
    me = _norm(song_id.replace("-", " ").replace("_", " "))
    hits = [r for r in rows if _norm(r.get("song")) == me]
    if not hits:
        hits = sorted((r for r in rows if len(_norm(r.get("song"))) >= 12 and f" {_norm(r.get('song'))} " in f" {me} "),
                      key=lambda r: -len(_norm(r.get("song"))))
    return hits[0] if hits else None


# ---------------------------------------------------------------- the Section's view of it
def _value_and_dots(d):
    """quarters -> (value, dots, tuplet) for an AUTO note: the nearest written value that fits."""
    for v, dots, tup in ((1, 0, None), (2, 1, None), (2, 0, None), (4, 1, None), (4, 0, None), (8, 1, None), (2, 0, [3, 2]),
                         (8, 0, None), (4, 0, [3, 2]), (16, 1, None), (16, 0, None), (8, 0, [3, 2]), (32, 0, None), (16, 0, [3, 2])):
        if _dur(v, dots, tup) <= d + 1e-6:
            return v, dots, tup
    return 32, 0, None


def beams(beats, ts):
    """Each beat's beams: {"nb": beams it has (8th 1, 16th 2 ...), "bl"/"br": how many join its left/right
    neighbour}, grouped by the beat (a dotted quarter in 6/8, 9/8, 12/8) and broken by rests."""
    num, den = ts
    unit = 1.5 if den == 8 and num % 3 == 0 and num > 3 else 4.0 / den if den >= 4 else 1.0
    unit = max(unit, 1.0) if den <= 4 else unit
    out = []
    for b in beats:
        nb = 0 if b["rest"] or b.get("voice") == 2 else max(0, int(round(math.log2(b["value"]))) - 2)
        out.append({"nb": nb, "g": int(math.floor(b["q"] / unit + 1e-6)), "bl": 0, "br": 0})
    for i in range(len(out) - 1):
        a, c = out[i], out[i + 1]
        if a["nb"] and c["nb"] and a["g"] == c["g"] and not beats[i]["grace"] and not beats[i + 1]["grace"]:
            k = min(a["nb"], c["nb"])
            a["br"] = c["bl"] = k
    return out


def legacy_tech(techs, bend):
    """The one-word technique NOTES and the highway used before (notes.TECHS)."""
    if bend:
        return {1.0: "b½", 3.0: "b1½"}.get(round(bend * 2) / 2, "b")
    for k in ("h", "p", "/", "\\", "~", "pm", "r"):
        if k in techs:
            return k
    return ""


def section_score(section_from, section_to, tab, mode="recorded", owner=OWNER, fingering=None):
    """The imported tab's bars in [section_from, section_to) on the record's clock, for NOTES and the
    highway. mode "recorded": the record's strings and frets (on the owner's strings `as_recorded`
    picks); "mine": the same pitches fingered on the owner's tuning (fingering(notes, tuning, prefer)).
    -> {notes: [flat attacks, ties merged], bars: [the drawn bars], plan, strings, tuning, labels}."""
    al = tab.get("align") or align(tab, [], None)
    tl = timeline(tab)
    plan = as_recorded(tab["tuning"], owner) or {"offset": 0, "shift": 0, "retune": [], "unused": []}
    k_off = plan["offset"]
    rec_t = tab["tuning"]
    bars_out, flat = [], []
    for p, tb in enumerate(tl):
        a = al["bars"][p] if p < len(al["bars"]) else None
        if a is None:
            break
        t0, t1 = a["t0"], a["t1"]
        if t1 <= section_from + 1e-3 or t0 >= section_to - 1e-3:
            continue
        bar = tab["bars"][tb["bar"]]
        beats = [b for b in bar["beats"]]
        bm = beams(beats, bar["ts"])
        out_beats = []
        length = bar_quarters(bar)
        for i, b in enumerate(beats):
            t = place(tb, t0, t1, b["q"])
            ns = []
            for j, n in enumerate(b["notes"]):
                nid = f"f{p}.{i}.{n['s']}"
                ns.append({"id": nid, "s": n["s"] + k_off, "rs": n["s"], "f": n["f"], "tie": bool(n.get("tie")),
                           "techs": list(n.get("techs") or []), "bend": float(n.get("bend") or 0), "midi": n.get("midi")})
                if n.get("midi") is not None and not n.get("tie") and "x" not in (n.get("techs") or ()):
                    flat.append({"id": nid, "t": round(t, 4), "q": b["q"], "p": p, "beat": i, "midi": n["midi"], "rs": n["s"],
                                 "string": n["s"] + k_off, "fret": n["f"], "dur_q": b["dur"], "grace": bool(b.get("grace")),
                                 "techs": list(n.get("techs") or []) + list(b.get("techs") or []), "bend": float(n.get("bend") or 0)})
            out_beats.append({"x": round(b["q"] / length, 5) if length else 0, "q": b["q"], "t": round(t, 4), "value": b["value"],
                              "dots": b["dots"], "tup": (b["tup"] or [0])[0], "rest": b["rest"], "grace": bool(b.get("grace")),
                              "voice": b.get("voice", 1), "techs": b.get("techs") or [], "notes": ns, **bm[i]})
        bars_out.append({"p": p, "n": tb["n"], "t0": round(t0, 4), "t1": round(t1, 4), "ts": bar["ts"], "tempo": round(tb["tempo"], 1),
                         "marker": bar.get("marker") or "", "open": bool(bar.get("open")), "close": int(bar.get("close") or 0),
                         "alt": bar.get("alt") or [], "err_ms": a.get("err_ms"), "found": a.get("found"), "conf": None,
                         "beats": out_beats})
    # each attack's length in seconds: its own duration (ties included) on its bar's clock
    tied = _tie_lengths(tab, tl)
    for x in flat:
        tb = tl[x["p"]]
        a = al["bars"][x["p"]]
        q_end = x["q"] + tied.get((x["p"], x["beat"], x["rs"]), x["dur_q"])
        # past the bar's end: carry on at this bar's pace
        span = a["t1"] - a["t0"]
        sec_per_q = span / tb["len"] if tb["len"] else 0.5
        if q_end <= tb["len"]:
            end = place(tb, a["t0"], a["t1"], q_end)
        else:
            end = a["t1"] + (q_end - tb["len"]) * sec_per_q
        x["d"] = round(max(0.02, end - x["t"]), 4)
    if mode == "mine" and fingering is not None:
        frets = fingering([[x["t"], x["d"], x["midi"], 0.6] for x in flat], owner,
                          [_nearest_string(rec_t[x["rs"] - 1], owner) for x in flat])
        for x, fr in zip(flat, frets):
            x["string"], x["fret"] = (fr if fr else (0, -1))
        by = {x["id"]: x for x in flat}
        for bar in bars_out:
            for b in bar["beats"]:
                for n in b["notes"]:
                    if n["id"] in by:
                        n["s"], n["f"] = by[n["id"]]["string"], by[n["id"]]["fret"]
                    elif n["midi"] is not None:  # a tied note follows the note it continues
                        pos = [(i + 1, n["midi"] - o) for i, o in enumerate(owner) if 0 <= n["midi"] - o <= FRETS]
                        prev = [x for x in flat if x["rs"] == n["rs"] and x["t"] <= b["t"]]
                        want = prev[-1]["string"] if prev else None
                        pick = next((q for q in pos if q[0] == want), pos[0] if pos else (0, -1))
                        n["s"], n["f"] = pick
        strings, tuning = len(owner), list(owner)
    else:
        mode = "recorded"
        strings, tuning = len(rec_t), list(rec_t)
    for x in flat:
        x["tech"] = legacy_tech(x["techs"], x["bend"])
    return {"notes": flat, "bars": bars_out, "plan": plan, "mode": mode, "strings": strings, "tuning": tuning,
            "labels": labels(tuning), "offset": plan["offset"] if mode == "recorded" else 0}


def _tie_lengths(tab, tl):
    """(played bar, beat, record string) of an attack -> quarters it rings with its ties (across bars)."""
    out = {}
    open_ = {}
    for p, tb in enumerate(tl):
        bar = tab["bars"][tb["bar"]]
        for i, b in enumerate(bar["beats"]):
            for n in b["notes"]:
                key = (p, i, n["s"])
                if n.get("tie") and n["s"] in open_:
                    k0, q_abs0 = open_[n["s"]]
                    out[k0] = tb["q0"] + b["q"] + b["dur"] - q_abs0
                else:
                    open_[n["s"]] = (key, tb["q0"] + b["q"])
                    out[key] = b["dur"]
    return out


def _nearest_string(open_midi, owner):
    """The owner's string whose open note is nearest a record string's (C2 -> the low B, F2 -> E)."""
    return min(range(len(owner)), key=lambda i: (abs(owner[i] - open_midi), owner[i] > open_midi)) + 1


def auto_score(notes, bars, section_to, beats=None, strings=7, tuning=OWNER):
    """The AUTO guess drawn as a tab: each attack quantized to a 16th (or an eighth triplet) of the
    record's beat grid, a note lasting until the next attack (rests between), 4 beats a bar (the grid's).
    notes: notes.section_notes' flat notes. -> bars as section_score draws them, each with conf (0..1):
    how well its attacks sit on the grid and how sure the model was."""
    if not bars:
        return []
    bars = list(bars)
    out = []
    by_t = sorted(notes, key=lambda x: (x["t"], x.get("string") or 0))
    beats = sorted(beats or [])
    for k, b0 in enumerate(bars):
        b1 = bars[k + 1] if k + 1 < len(bars) else section_to
        if b1 - b0 < 0.2:
            continue
        inner = [b for b in beats if b0 - 1e-3 <= b < b1 - 0.05] if beats else []
        if len(inner) != 4 or abs(inner[0] - b0) > 0.05:
            inner = [b0 + (b1 - b0) * j / 4 for j in range(4)]
        edges = inner + [b1]

        def q_of(t):
            j = max(0, min(3, _bisect(edges, t + 1e-9) - 1))
            return j + (t - edges[j]) / (edges[j + 1] - edges[j])
        mine = [x for x in by_t if b0 - 0.03 <= x["t"] < b1 - 0.03 and x.get("string")]
        groups = {}
        qerr = []
        for x in mine:
            q = q_of(x["t"])
            q16, q3 = round(q * 4) / 4, round(q * 3) / 3
            beat_s = (edges[min(3, int(q))+1] - edges[min(3, int(q))])
            e16, e3 = abs(q - q16) * beat_s, abs(q - q3) * beat_s
            qq = q3 if e3 < 0.5 * e16 and e16 > 0.02 else q16
            qq = min(qq, 3.75)
            qerr.append(min(e16, e3))
            groups.setdefault(round(qq, 4), []).append(x)
        qs = sorted(groups)
        beats_out = []
        cur = 0.0

        def rest_until(q_to):
            nonlocal cur
            while q_to - cur > 1e-6:
                v, dots, tup = _value_and_dots(min(q_to - cur, 4.0 - cur % 1.0 if (q_to - cur) < 1 else q_to - cur))
                d = _dur(v, dots, tup)
                beats_out.append({"x": cur / 4, "q": cur, "t": round(edges[min(3, int(cur))] + (cur % 1) * (edges[min(3, int(cur)) + 1] - edges[min(3, int(cur))]), 4),
                                  "value": v, "dots": dots, "tup": (tup or [0])[0], "rest": True, "grace": False, "voice": 1,
                                  "techs": [], "notes": []})
                cur += d
        for i, q in enumerate(qs):
            rest_until(q)
            nxt = qs[i + 1] if i + 1 < len(qs) else 4.0
            ring = max(x["d"] for x in groups[q])
            beat_s = (edges[min(3, int(q)) + 1] - edges[min(3, int(q))])
            want = min(nxt - q, max(0.25, round(ring / beat_s * 4) / 4))
            v, dots, tup = _value_and_dots(want)
            ns = [{"id": x["id"], "s": x["string"], "rs": x["string"], "f": x["fret"], "tie": False,
                   "techs": [x["tech"]] if x.get("tech") else [], "bend": 0.0, "midi": x["midi"]} for x in groups[q]]
            beats_out.append({"x": q / 4, "q": q, "t": min(x["t"] for x in groups[q]), "value": v, "dots": dots,
                              "tup": (tup or [0])[0], "rest": False, "grace": False, "voice": 1, "techs": [], "notes": ns})
            cur = q + _dur(v, dots, tup)
        rest_until(4.0)
        bm = beams(beats_out, [4, 4])
        for b, x in zip(beats_out, bm):
            b.update(x)
        amp = [float(x.get("amp") or 0.6) for x in mine]
        if mine:
            fit = 1.0 - min(1.0, (sorted(qerr)[len(qerr) // 2] if qerr else 0.0) / 0.06)
            conf = round(max(0.0, min(1.0, (sum(amp) / len(amp)) / 0.7)) * (0.5 + 0.5 * fit), 2)
        else:
            conf = None
        out.append({"p": k, "n": k + 1, "t0": round(b0, 4), "t1": round(b1, 4), "ts": [4, 4], "tempo": round(60.0 / ((b1 - b0) / 4), 1),
                    "marker": "", "open": False, "close": 0, "alt": [], "err_ms": None, "found": None, "conf": conf,
                    "beats": beats_out})
    return out


# ---------------------------------------------------------------- how NOTES lays bars out
def _weight(beat):
    """A beat's room, in cells (a cell holds a two-digit fret): Guitar Pro's spacing, wider for a longer
    note but far from proportional, so a run of 16ths stays readable next to a held chord."""
    if beat.get("grace"):
        return 0.7
    d = max(1 / 32, float(_dur(beat["value"], beat["dots"], [beat["tup"], 2] if beat.get("tup") else None)))
    return 1.0 + 0.55 * math.log2(1 + d / 0.25)


RUNS = (("pm", "P.M."), ("lr", "let ring"))


def layout(bars):
    """Adds what NOTES draws from to the bars (section_score's or auto_score's), in place, and returns
    them: per beat x (0..1 across the bar's notes) and w; per bar w (cells), ts_shown, tempo_shown;
    per beat the P.M. / let ring runs (run: {pm: "start"|"on"|"end"|"one"}); per note nx (the x of the
    next note on its string in this bar, for h/p/slide marks) and lbl (how its fret is written)."""
    prev_ts, prev_tempo = None, None
    for bar in bars:
        beats = bar["beats"]
        main = [b for b in beats if b.get("voice", 1) == 1]
        ws = [_weight(b) for b in main]
        total = sum(ws) or 1.0
        acc = 0.0
        pts = []
        for b, w in zip(main, ws):
            b["x"] = round(acc / total, 5)
            b["w"] = round(w, 3)
            pts.append((b["q"], b["x"]))
            acc += w
        length = (bar["ts"][0] * 4.0 / bar["ts"][1]) if bar.get("ts") else 4.0
        pts.append((length, 1.0))
        for b in beats:
            if b.get("voice", 1) != 1:
                b["w"] = 0.0
                q = b["q"]
                lo = max([pp for pp in pts if pp[0] <= q] or [(0.0, 0.0)], key=lambda pp: pp[0])
                hi = min([pp for pp in pts if pp[0] > q] or [(length, 1.0)], key=lambda pp: pp[0])
                b["x"] = round(lo[1] + (hi[1] - lo[1]) * ((q - lo[0]) / (hi[0] - lo[0]) if hi[0] > lo[0] else 0), 5)
        beats.sort(key=lambda b: b["x"])
        bar["ts_shown"] = bar.get("ts") != prev_ts
        bar["tempo_shown"] = bool(bar.get("tempo")) and (prev_tempo is None or abs(bar["tempo"] - prev_tempo) > 0.5) and bar.get("conf") is None
        prev_ts, prev_tempo = bar.get("ts"), bar.get("tempo")
        bar["w"] = round(total + (1.2 if bar["ts_shown"] else 0.0) + 0.6, 3)
        for b in beats:
            ns = b["notes"]
            for n in ns:
                t = n.get("techs") or []
                f = "x" if "x" in t else str(n["f"])
                if "NH" in t:
                    f = f"<{n['f']}>"
                if n.get("tie") or "()" in t:
                    f = f"({f})"
                n["lbl"] = f
                n["nx"] = None
            for key, _ in RUNS:
                b.setdefault("run", {})[key] = bool(any(key in (n.get("techs") or []) for n in ns))
        run = []  # tuplets: each group of n (a triplet's three) gets its number once, under its middle
        for b in beats + [None]:
            if b is not None and b.get("tup") and b.get("voice", 1) == 1 and (not run or len(run) < run[0]["tup"]):
                run.append(b)
                continue
            if run:
                run[0]["tg"], run[0]["tgx"] = len(run), run[-1]["x"]
            run = [b] if b is not None and b.get("tup") and b.get("voice", 1) == 1 else []
        for b in beats:
            b.setdefault("tg", 0)
            b.setdefault("tgx", b["x"])
        for i, b in enumerate(beats):  # the next note on each string, for a hammer, pull or slide drawn between the two
            for n in b["notes"]:
                if not {"h", "p", "/", "\\"} & set(n.get("techs") or []):
                    continue
                for c in beats[i + 1:]:
                    hit = next((m for m in c["notes"] if m["s"] == n["s"]), None)
                    if hit is not None:
                        n["nx"] = c["x"]
                        break
    # the runs, across bars: where each starts and ends
    flat = [b for bar in bars for b in bar["beats"]]
    for key, _ in RUNS:
        for i, b in enumerate(flat):
            on = b["run"][key]
            if not on:
                b["run"][key] = ""
                continue
            before = i > 0 and flat[i - 1]["run"][key] not in ("", False)
            after = i + 1 < len(flat) and bool(flat[i + 1]["run"][key])
            b["run"][key] = "on" if before and after else "start" if after else "end" if before else "one"
    return bars


def cb_map(bars, coach_bars, section_end):
    """Each drawn bar's index in Practice's bars (its loops, passes and weak spots are counted on those),
    by the nearest start within half a bar; -1 when none is near."""
    cbs = list(coach_bars or [])
    for bar in bars:
        span = max(0.2, bar["t1"] - bar["t0"])
        best, k = None, -1
        for j, t in enumerate(cbs):
            d = abs(t - bar["t0"])
            if d <= span / 2 and (best is None or d < best):
                best, k = d, j
        bar["cb"] = k
    return bars


# ---------------------------------------------------------------- shell
def ascii_tab(tab, first=0, count=8):
    tl = timeline(tab)
    al = tab.get("align") or {}
    names = labels(tab["tuning"])
    lines = []
    for p in range(first, min(len(tl), first + count)):
        tb = tl[p]
        bar = tab["bars"][tb["bar"]]
        a = (al.get("bars") or [{}] * len(tl))[p] if p < len(al.get("bars") or []) else {}
        cols = max(16, int(bar_quarters(bar) * 4))
        grid = [["-"] * cols for _ in names]
        for b in bar["beats"]:
            c = int(b["q"] * 4)
            for n in b["notes"]:
                txt = (f"({n['f']})" if n.get("tie") else str(n["f"]))
                for j, ch in enumerate(txt):
                    if c + j < cols and 1 <= n["s"] <= len(names):
                        grid[n["s"] - 1][c + j] = ch
        head = f"bar {tb['n']} ({p + 1} played) {bar['ts'][0]}/{bar['ts'][1]} @ {a.get('t0', 0):.2f}s err {a.get('err_ms')} ms"
        lines += [head] + [f"{n:>2}|{''.join(r)}|" for n, r in zip(names, grid)] + [""]
    return "\n".join(lines)


def main(argv):
    args = argv[1:]
    if len(args) == 2 and args[0] == "tracks":
        score = read(args[1])
        print(json.dumps({"title": score["title"], "artist": score["artist"], "tracks": summary(score),
                          "pick": pick_track(score) if any(t["notes"] for t in summary(score)) else None}))
        return 0
    if len(args) >= 3 and args[0] == "import":
        track = int(args[args.index("--track") + 1]) if "--track" in args else None
        tab = import_file(args[1], args[2], track)
        a = tab["align"]
        print(json.dumps({"ok": True, "song": args[1], "track": tab["track"], "track_name": tab["track_name"],
                          "tuning": tuning_name(tab["tuning"]), "bars": len(tab["bars"]), "played": len(a["bars"]),
                          "error_ms": a["error_ms"], "found": a["found"], "offset": a["offset"], "scale": a["scale"]}))
        return 0
    if len(args) == 2 and args[0] == "align":
        a = realign(args[1])["align"]
        print(json.dumps({k: a[k] for k in ("offset", "scale", "error_ms", "found", "method")}))
        return 0
    if len(args) >= 2 and args[0] == "show":
        tab = load(args[1])
        if tab is None:
            print(f"{args[1]} has no tab: uv run tabs.py import {args[1]} FILE", file=sys.stderr)
            return 1
        first = int(args[2]) - 1 if len(args) > 2 else 0
        print(ascii_tab(tab, first, int(args[3]) if len(args) > 3 else 8))
        return 0
    print(__doc__.split("\n\n")[-1])
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except TabError as e:
        print(f"tabs: {e}", file=sys.stderr)
        sys.exit(1)
