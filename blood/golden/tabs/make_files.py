"""Golden answers for blood/tabs' readers: made-up scores written to files/, read back by tabs.py.

    PYTHONPATH=<repo>:<site-packages with guitarpro> python make_files.py
"""

import io
import json
import random
import zipfile
from pathlib import Path

import guitarpro as gp

import tabs

HERE = Path(__file__).resolve().parent
OUT = HERE / "files"
rng = random.Random(5)
E = [40, 45, 50, 55, 59, 64]


# ---- Guitar Pro 3, 4, 5
def gp_song(version, bars=5):
    major = version[0]
    song = gp.Song(title="Bench é “q”", artist="Nobody", tempo=rng.choice([96, 120, 143]), tracks=[], measureHeaders=[])
    at = 960
    for k in range(bars):
        h = gp.MeasureHeader(number=k + 1, start=at)
        h.timeSignature = gp.TimeSignature(rng.choice([3, 4, 5]), gp.Duration(value=rng.choice([4, 8])))
        h.isRepeatOpen = k == 1
        h.repeatClose = rng.choice([1, 2]) if k in (2, 3) else -1
        h.repeatAlternative = {2: 1, 3: 2}.get(k, 0)
        h.marker = gp.Marker(title="Solo") if k == 2 else None
        song.addMeasureHeader(h)
        at += h.length
    for i, (name, tuning, offset) in enumerate([("Gtr. 1", [64, 59, 55, 50, 45, 40], 2), ("Lead", [62, 57, 53, 48, 43, 38, 33], 0), ("Bass", [43, 38, 33, 28], 0)]):
        t = gp.Track(song, number=i + 1, name=name, offset=offset, strings=[gp.GuitarString(s + 1, m) for s, m in enumerate(tuning)], measures=[])
        t.channel = gp.MidiChannel(channel=i * 2, effectChannel=i * 2 + 1)
        song.tracks.append(t)
        held = {}
        for h in song.measureHeaders:
            m = gp.Measure(t, h)
            t.measures.append(m)
            for vi, v in enumerate(m.voices):
                q = h.start
                if vi and (major < 5 or rng.random() < 0.6):
                    if major >= 5 and rng.random() < 0.5:
                        v.beats.append(gp.Beat(v, status=gp.BeatStatus.empty, start=q))
                    continue
                for _ in range(rng.randrange(1, 7)):
                    d = gp.Duration(value=rng.choice([1, 2, 4, 8, 8, 16, 32, 64]), isDotted=rng.random() < 0.2,
                                    tuplet=rng.choice([gp.Tuplet(1, 1), gp.Tuplet(1, 1), gp.Tuplet(3, 2), gp.Tuplet(5, 4), gp.Tuplet(7, 4), gp.Tuplet(13, 8)]))
                    b = gp.Beat(v, duration=d, start=q, status=gp.BeatStatus.normal)
                    v.beats.append(b)
                    q += d.time
                    if rng.random() < 0.15:
                        b.status = gp.BeatStatus.rest
                        continue
                    beat_effects(b, major)
                    for s in sorted(rng.sample(range(1, len(tuning) + 1), rng.choice([1, 1, 2, 3]))):
                        n = gp.Note(b, value=rng.randrange(0, 24), string=s, type=rng.choice([gp.NoteType.normal] * 6 + [gp.NoteType.dead]))
                        if (vi, s) in held and rng.random() < 0.3:
                            n.type, n.value = gp.NoteType.tie, held[vi, s]
                        held[vi, s] = n.value
                        note_effects(n.effect, major, n)
                        b.notes.append(n)
    return song


def ties(version):
    """Held notes on one and on two strings, over the bar line, with an empty beat at the same time, and in both voices of
    GP5. The last beat of a bar looks like an earlier one while it is read, so PyGuitarPro alone gives it the older fret."""
    N, T, E = gp.NoteType.normal, gp.NoteType.tie, None
    bars = [([{1: (0, N)}, {1: (0, T)}, {1: (5, N)}, {1: (0, T)}], [{6: (3, N)}, {6: (0, T)}, {6: (8, N)}, {6: (0, T)}]),
            ([{1: (0, T), 2: (4, N)}, {1: (7, N), 2: (0, T)}, E, {1: (9, N), 2: (6, N)}, {1: (7, N), 2: (0, T)}], [{6: (0, T)}, {1: (2, N)}, {6: (0, T)}, {1: (0, T)}])]
    song = gp.Song(title="Ties", tracks=[], measureHeaders=[])
    t = gp.Track(song, name="Guitar", strings=[gp.GuitarString(s + 1, m) for s, m in enumerate([64, 59, 55, 50, 45, 40])], measures=[])
    t.channel = gp.MidiChannel(channel=0, effectChannel=1)
    song.tracks.append(t)
    for k, voices in enumerate(bars):
        h = gp.MeasureHeader(number=k + 1, start=960 + 3840 * k)
        song.addMeasureHeader(h)
        m = gp.Measure(t, h)
        t.measures.append(m)
        for v, beats in enumerate(voices[:2 if version[0] == 5 else 1]):
            at = h.start
            for notes in beats:
                b = gp.Beat(m.voices[v], duration=gp.Duration(value=4), start=at, status=gp.BeatStatus.empty if notes is None else gp.BeatStatus.normal)
                at += 0 if notes is None else 960
                b.notes += [gp.Note(b, value=f, string=s, type=kind) for s, (f, kind) in (notes or {}).items()]
                m.voices[v].beats.append(b)
    return song


def beat_effects(b, major):
    if rng.random() < 0.1:
        b.effect.slapEffect = rng.choice([gp.SlapEffect.tapping, gp.SlapEffect.popping])
    b.effect.vibrato = rng.random() < 0.1
    if rng.random() < 0.1:
        b.text = "let it"
    if rng.random() < 0.15:
        b.effect.stroke = gp.BeatStroke(gp.BeatStrokeDirection.up, 8)
    if major > 3 and rng.random() < 0.1:
        b.effect.tremoloBar = bend()
    if rng.random() < 0.12:
        b.effect.mixTableChange = gp.MixTableChange(tempo=gp.MixTableItem(rng.choice([88, 150])) if rng.random() < 0.7 else None,
                                                    volume=gp.MixTableItem(9) if rng.random() < 0.5 else None)
    if rng.random() < 0.12:
        c = gp.Chord(6, name="Am", firstFret=1, strings=[0, 1, 2, 2, 0, -1], newFormat=False)
        if rng.random() < 0.6:
            c = gp.Chord(6, name="C#m7", firstFret=4, strings=[0, 5, 4, 6, 4, -1], newFormat=True, sharp=True, root=gp.PitchClass(1), type=gp.ChordType(4),
                         extension=gp.ChordExtension(0), bass=gp.PitchClass(1), tonality=gp.ChordAlteration(0), add=False, fifth=gp.ChordAlteration(0),
                         ninth=gp.ChordAlteration(0), eleventh=gp.ChordAlteration(0), barres=[gp.Barre(4, 1, 5)], omissions=[False] * 7,
                         fingerings=[gp.Fingering(1)] * 7, show=True)
        b.effect.chord = c


def bend():
    kind = rng.choice([gp.BendType.bend, gp.BendType.bendRelease, gp.BendType.bendReleaseBend, gp.BendType.prebend, gp.BendType.prebendRelease])
    pts = [gp.BendPoint(p, rng.choice([0, 1, 2, 3, 4, 6])) for p in (0, 6, 12)]
    return gp.BendEffect(type=kind, value=100, points=pts)


def note_effects(e, major, n):
    def some(p=0.1):
        return rng.random() < p
    e.hammer, e.letRing, e.ghostNote, e.accentuatedNote = some(), some(), some(), some()
    if some():
        e.bend = bend()
    if some():
        e.slides = [gp.SlideType.shiftSlideTo] if major == 3 else [rng.choice([s for s in gp.SlideType if s is not gp.SlideType.none])]
        if major == 5 and some(0.3):
            e.slides = [gp.SlideType.legatoSlideTo, gp.SlideType.intoFromAbove]
    if some():
        e.grace = gp.GraceEffect(fret=rng.randrange(0, 20), duration=32)
    if major == 3:
        return
    e.palmMute, e.staccato, e.vibrato = some(0.2), some(), some()
    if some():
        e.tremoloPicking = gp.TremoloPickingEffect(duration=gp.Duration(value=16))
    if some():
        e.trill = gp.TrillEffect(fret=7, duration=gp.Duration(value=16))
    if some(0.15) and n.type != gp.NoteType.tie:
        e.harmonic = rng.choice([gp.NaturalHarmonic(), gp.PinchHarmonic(), gp.SemiHarmonic(), gp.TappedHarmonic(12)])
        if major == 5 and some(0.3):
            e.harmonic = gp.ArtificialHarmonic(gp.PitchClass(4, 0), gp.Octave.ottava)
    if major == 5:
        e.heavyAccentuatedNote = some()


# ---- score.gpif
def gpif(tracks=2, bars=5):
    """Beats, notes and rhythms by id, as Guitar Pro keeps them."""
    rh, nb, bt, vc, br, mb = [], [], [], [], [], []
    for k in range(bars):
        ids = []
        for t in range(tracks):
            vids = []
            for vi in range(1 if rng.random() < 0.6 else 2):
                bids = []
                for _ in range(rng.randrange(1, 7)):
                    value, dots, tup = rng.choice(["Whole", "Half", "Quarter", "Eighth", "16th", "32nd", "Odd"]), rng.choice([0, 0, 1, 2]), rng.choice([0, 0, 3, 5])
                    rh.append(f'<Rhythm id="{len(rh)}"><NoteValue>{value}</NoteValue>' + (f'<AugmentationDot count="{dots}"/>' if dots else "")
                              + (f'<PrimaryTuplet num="{tup}" den="{2 if tup == 3 else 4}"/>' if tup else "") + "</Rhythm>")
                    nids = []
                    for s in rng.sample(range(6), rng.choice([0, 1, 1, 2])):
                        nids.append(str(len(nb)))
                        nb.append(gpif_note(len(nb), s))
                    bids.append(str(len(bt)))
                    bt.append(f'<Beat id="{len(bt)}"><Rhythm ref="{len(rh) - 1}"/>' + ("<GraceNotes>BeforeBeat</GraceNotes>" if rng.random() < 0.08 else "")
                              + ("<Tremolo>1/2</Tremolo>" if rng.random() < 0.08 else "") + (f"<Notes>{' '.join(nids)}</Notes>" if nids else "")
                              + ('<Properties><Property name="Tapped"><Enable/></Property></Properties>' if rng.random() < 0.08 else "") + "</Beat>")
                vids.append(str(len(vc)))
                vc.append(f'<Voice id="{len(vc)}"><Beats>{" ".join(bids)}</Beats></Voice>')
            ids.append(str(len(br)))
            br.append(f'<Bar id="{len(br)}"><Voices>{" ".join(vids + ["-1"] * (4 - len(vids)))}</Voices></Bar>')
        mb.append(f"<MasterBar><Time>{rng.choice(['4/4', '7/8', '3/4'])}</Time>" + ('<Repeat start="true" end="false" count="0"/>' if k == 1 else "")
                  + (f'<Repeat start="false" end="true" count="{rng.choice([2, 3])}"/>' if k == 3 else "") + ("<AlternateEndings>1 2</AlternateEndings>" if k == 3 else "")
                  + ("<Section><Text><![CDATA[ A & B ]]></Text></Section>" if k == 2 else "") + f"<Bars>{' '.join(ids)}</Bars></MasterBar>")
    tempos = [(0, 0, "110 2"), (2, 0.5, "95.5 2"), (3, 0, "140 2"), (3, 0.33, "100 2")]
    auto = "".join(f"<Automation><Type>Tempo</Type><Bar>{b}</Bar><Position>{p}</Position><Value>{v}</Value></Automation>" for b, p, v in tempos)
    trs = "".join(f'<Track id="{t}"><Name><![CDATA[Gtr {t}]]></Name>' + ("" if t == 2 else '<Properties><Property name="Tuning"><Pitches>40 45 50 55 59 64</Pitches></Property>'
                  + ('<Property name="CapoFret"><Fret>3</Fret></Property>' if t == 0 else "") + "</Properties>") + "</Track>" for t in range(tracks))
    return ('<?xml version="1.0" encoding="utf-8"?>\n<!-- made up -->\n<GPIF><Score><Title> Bench &amp; é&#x41; </Title><Artist>Nobody</Artist></Score>'
            f"<MasterTrack><Automations><Automation><Type>Volume</Type></Automation>{auto}</Automations></MasterTrack><Tracks>{trs}</Tracks>"
            f"<MasterBars>{''.join(mb)}</MasterBars><Bars>{''.join(br)}</Bars><Voices>{''.join(vc)}</Voices><Beats>{''.join(bt)}</Beats>"
            f"<Notes>{''.join(nb)}</Notes><Rhythms>{''.join(rh)}</Rhythms></GPIF>").encode()


def gpif_note(i, s):
    props, inner = [f'<Property name="String"><String>{s}</String></Property>', f'<Property name="Fret"><Fret>{rng.randrange(0, 20)}</Fret></Property>'], ""

    def some(p=0.12):
        return rng.random() < p
    for name in ("HopoOrigin", "PalmMuted", "Muted", "Tapped", "LeftHandTapped"):
        if some(0.08):
            props.append(f'<Property name="{name}"><Enable/></Property>')
    if some():
        props.append(f'<Property name="Slide"><Flags>{rng.randrange(1, 64)}</Flags></Property>')
    if some():
        props.append('<Property name="Bended"><Enable/></Property>')
        for name in ("BendOriginValue", "BendMiddleValue", "BendDestinationValue"):
            if some(0.7):
                props.append(f'<Property name="{name}"><Float>{rng.choice([0, 25, 50.0, 100])}</Float></Property>')
    if some():
        props.append(f'<Property name="HarmonicType"><HType>{rng.choice(["Natural", "Artificial", "Pinch", "Tap", "Semi", "Feedback"])}</HType></Property>')
    for tag in ('<Tie origin="false" destination="true"/>', '<Tie origin="true" destination="false"/>', "<Vibrato>Slight</Vibrato>", "<LetRing/>", "<AntiAccent>Normal</AntiAccent>",
                "<Accent>8</Accent>", "<Trill>7</Trill>"):
        if some(0.08) and not ("<Tie" in tag and "<Tie" in inner):
            inner += tag
    return f'<Note id="{i}">{inner}<Properties>{"".join(props)}</Properties></Note>'


def zipped(name, data, how=zipfile.ZIP_DEFLATED):
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w", how) as z:
        z.writestr("META-INF/container.xml", "<container/>")
        z.writestr(name, data)
    return f.getvalue()


def bcfs(name, payload, sector=0x1000):
    n = -(-len(payload) // sector)
    d = bytearray(sector * (2 + n))
    d[sector:sector + 4] = (2).to_bytes(4, "little")
    d[sector + 4:sector + 4 + len(name)] = name.encode()
    d[sector + 0x8C:sector + 0x90] = len(payload).to_bytes(4, "little")
    for k in range(n):
        d[sector + 0x94 + 4 * k:sector + 0x98 + 4 * k] = (2 + k).to_bytes(4, "little")
        d[(2 + k) * sector:(3 + k) * sector] = payload[k * sector:(k + 1) * sector].ljust(sector, b"\0")
    return b"BCFS" + bytes(d)


def bcfz(data):
    """GP6's container with back references where the last 64 bytes hold a match, else literal runs."""
    bits, i = [], 0
    while i < len(data):
        best = (0, 0)
        for off in range(1, min(i, 255) + 1):
            n = 0
            while n < min(off, 255) and i + n < len(data) and data[i - off + n] == data[i + n]:
                n += 1
            if n > best[1]:
                best = (off, n)
        if best[1] >= 4:
            bits += [1, 1, 0, 0, 0] + [(best[0] >> k) & 1 for k in range(8)] + [(best[1] >> k) & 1 for k in range(8)]
            i += best[1]
        else:
            chunk = data[i:i + 1 + i % 3]
            bits += [0] + [(len(chunk) >> k) & 1 for k in range(2)]
            for byte in chunk:
                bits += [(byte >> (7 - k)) & 1 for k in range(8)]
            i += len(chunk)
    bits += [0] * (-len(bits) % 8)
    return b"BCFZ" + len(data).to_bytes(4, "little") + bytes(int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8))


# ---- MusicXML
def musicxml(tab=True):
    out = ['<?xml version="1.0"?>\n<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">\n'
           "<score-partwise><work><work-title> Bench </work-title></work><identification><creator type=\"lyricist\">X</creator><creator type=\"composer\">Nobody</creator>"
           '</identification><part-list><score-part id="P1"><part-name>Guitar</part-name></score-part><score-part id="P2"><part-name></part-name></score-part></part-list>']
    for part in ("P1", "P2"):
        out.append(f'<part id="{part}">')
        for k in range(4):
            out.append(f'<measure number="{k + 1}">')
            if k == 0:
                out.append("<attributes><divisions>12</divisions><time><beats>4</beats><beat-type>4</beat-type></time>")
                if part == "P1":
                    out.append("<staff-details>" + "".join(f'<staff-tuning line="{i + 1}"><tuning-step>{s}</tuning-step>{a}<tuning-octave>{o}</tuning-octave></staff-tuning>' for i, (s, a, o) in
                               enumerate([("D", "", 2), ("A", "", 2), ("D", "", 3), ("F", "<tuning-alter>1</tuning-alter>", 3), ("A", "", 3), ("D", "", 4)])) + "<capo>1</capo></staff-details>")
                out.append("</attributes>")
                out.append('<direction><direction-type><words>Heavy</words></direction-type><sound tempo="112.5"/></direction>')
            if k == 1:
                out.append('<barline location="left"><repeat direction="forward"/></barline><attributes><time><beats>7</beats><beat-type>8</beat-type></time></attributes>')
                out.append("<direction><direction-type><rehearsal> B </rehearsal></direction-type></direction>")
            if k == 2:
                out.append('<barline location="left"><ending number="1, 3" type="start"/></barline>')
            for j in range(rng.randrange(2, 9)):
                if rng.random() < 0.1:
                    out.append(rng.choice(['<sound tempo="99"/>', "<direction><direction-type><words>P. M.</words></direction-type></direction>", "<forward><duration>6</duration></forward>",
                                           "<backup><duration>6</duration></backup>"]))
                out.append(mx_note(tab and part == "P1", j))
            if k == 2:
                out.append('<barline location="right"><ending number="1, 3" type="stop"/><repeat direction="backward" times="3"/></barline>')
            out.append("</measure>")
        out.append("</part>")
    return ("".join(out) + "</score-partwise>").encode()


def mx_note(tab, j):
    def some(p=0.12):
        return rng.random() < p
    head = "<chord/>" if j and some(0.25) else "<grace/>" if some(0.06) else ""
    if some(0.1):
        return "<note><rest/><duration>12</duration><voice>1</voice><type>quarter</type></note>"
    step, octave = rng.choice("CDEFGAB"), rng.randrange(1, 7)
    out = f"<note>{head}<pitch><step>{step}</step>{rng.choice(['', '', '<alter>1</alter>', '<alter>-1</alter>'])}<octave>{octave}</octave></pitch>"
    if "grace" not in head:
        out += f"<duration>{rng.choice([3, 4, 6, 9, 12, 18, 24])}</duration>"
    out += '<tie type="stop"/>' if some() else ""
    out += rng.choice(["", "<voice>1</voice>", "<voice>1</voice>", "<voice>2</voice>"]) + rng.choice(["", "<type>eighth</type>", "<type>16th</type><dot/>", "<type>breve</type>"])
    out += "<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>" if some() else ""
    out += "<notehead>x</notehead>" if some(0.06) else ""
    tech = f"<string>{rng.randrange(1, 7)}</string><fret>{rng.randrange(0, 20)}</fret>" if tab and some(0.8) else ""
    for t in ('<hammer-on type="start">H</hammer-on>', '<hammer-on type="stop"/>', '<pull-off type="start">P</pull-off>', "<harmonic><natural/></harmonic>", "<harmonic><artificial/></harmonic>",
              "<tap/>", "<bend><bend-alter>1</bend-alter></bend>", "<bend><bend-alter>-3</bend-alter><release/></bend>", "<bend><pre-bend/></bend>"):
        tech += t if some(0.05) else ""
    nots = f"<technical>{tech}</technical>" if tech else ""
    nots += '<slide type="start"/>' if some(0.08) else ""
    nots += '<glissando type="stop"/><glissando type="start"/>' if some(0.05) else ""
    nots += '<ornaments><wavy-line type="start"/></ornaments>' if some(0.05) else ""
    return out + (f"<notations>{nots}</notations>" if nots else "") + "</note>"


def main():
    OUT.mkdir(exist_ok=True)
    files = {}
    for ext, versions in (("gp3", [(3, 0, 0)]), ("gp4", [(4, 0, 0), (4, 0, 6)]), ("gp5", [(5, 0, 0), (5, 1, 0)])):
        for v in versions:
            for i in range(2):
                f = io.BytesIO()
                gp.write(gp_song(v), f, version=v)
                files[f"v{''.join(map(str, v))}-{i}.{ext}"] = f.getvalue()
    for ext, v in (("gp4", (4, 0, 6)), ("gp5", (5, 1, 0))):
        f = io.BytesIO()
        gp.write(ties(v), f, version=v)
        files[f"ties.{ext}"] = f.getvalue()
        clip = gp_song(v)
        clip.clipboard = gp.Clipboard()
        clip.versionTuple = v
        f = io.BytesIO()
        gp.write(clip, f, version=v)
        files[f"clipboard.{ext}"] = f.getvalue()
    for i in range(2):
        files[f"gp7-{i}.gp"] = zipped("Content/score.gpif", gpif(3), zipfile.ZIP_STORED if i == 1 else zipfile.ZIP_DEFLATED)
    files["gp6.gpx"] = bcfz(bcfs("score.gpif", gpif(1, 4)))
    for i in range(4):
        files[f"score-{i}.musicxml"] = musicxml(i % 2 == 0)
    files["score.mxl"] = zipped("score.xml", musicxml())
    files["cut.gp5"] = files["v510-0.gp5"][:-200]
    files["cut.musicxml"] = files["score-0.musicxml"][:-40]
    files["empty.gp"] = zipped("other.txt", b"nothing")
    files["timewise.xml"] = b"<score-timewise/>"
    cases = []
    for name, data in files.items():
        p = OUT / name
        p.write_bytes(data)
        try:
            sc = tabs.read(p)
        except Exception as e:  # a file it doesn't read: the port mustn't either
            print(name, type(e).__name__, str(e)[:90])
            sc = None
        cases.append({"file": f"files/{name}", "score": sc})
    text = json.dumps(cases, separators=(",", ":"))
    (HERE / "files.json").write_text(text + "\n")
    print("files", len(cases), len(text), sum(map(len, files.values())))


if __name__ == "__main__":
    main()
