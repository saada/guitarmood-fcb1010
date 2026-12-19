# /// script
# requires-python = ">=3.10"
# dependencies = ["pyguitarpro==0.11"]
# ///
"""D107: a short tab written for the bench (an original riff, not any record's): C standard six-string,
two tracks (a lead with a few notes, the rhythm with most), a 2/4 pickup, bars 2-5 repeated, a tempo
change, a 3/4 bar, and every technique NOTES draws (h, p, slides, a full bend with vibrato tied over
the bar, palm mutes, a natural harmonic, tapping, triplets, dotted notes, rests).

  uv run experiments/d107/make_tab.py OUT.gp5
"""

import sys

import guitarpro as gp

C_STANDARD = [60, 55, 51, 46, 41, 36]  # string 1 (C4) .. string 6 (C2)

# a bar: (time signature, flags, beats); a beat: (value, dots, tuplet n or 0, [(string, fret, techs)] or None for a rest)
# techs: h (hammer/pull on to the next), sl (slide to the next), b (full bend), ~ (vibrato), pm, nh, tie, T (tap the beat)
E = 8
PM = ("pm",)
BARS = [
    ((2, 4), {}, [(4, 0, 0, None), (E, 0, 0, [(6, 0, PM)]), (E, 0, 0, [(6, 0, PM)])]),
    ((4, 4), {"open": True, "marker": "Riff"},
     [(E, 0, 0, [(6, 0, PM)]), (E, 0, 0, [(6, 0, PM)]), (E, 0, 0, [(6, 3, ()), (5, 5, ())]), (E, 0, 0, [(6, 0, PM)]),
      (E, 0, 0, [(6, 0, PM)]), (E, 0, 0, [(6, 0, PM)]), (4, 0, 0, [(6, 5, ()), (5, 7, ())])]),
    ((4, 4), {},
     [(16, 0, 0, [(5, 3, ("h",))]), (16, 0, 0, [(5, 5, ("h",))]), (16, 0, 0, [(5, 7, ())]), (16, 0, 0, [(5, 5, ())]),
      (E, 0, 0, [(6, 0, PM)]), (E, 0, 0, [(6, 0, PM)]), (4, 0, 0, None), (E, 0, 0, [(4, 5, ())]), (E, 0, 0, [(4, 3, ())])]),
    ((4, 4), {},
     [(E, 0, 0, [(6, 0, PM)]), (E, 0, 0, [(6, 0, PM)]), (E, 0, 0, [(6, 3, ()), (5, 5, ())]), (E, 0, 0, [(6, 0, PM)]),
      (E, 1, 0, [(6, 6, ()), (5, 8, ())]), (16, 0, 0, [(6, 5, ()), (5, 7, ())]), (4, 0, 0, [(6, 3, ()), (5, 5, ())])]),
    ((4, 4), {"close": 2},
     [(E, 0, 0, [(4, 7, ("h",))]), (E, 0, 0, [(4, 8, ("h",))]), (E, 0, 0, [(4, 7, ())]), (E, 0, 0, [(4, 5, ())]),
      (2, 0, 0, [(6, 0, ())])]),
    ((4, 4), {"marker": "Lead"},
     [(16, 0, 0, [(3, 5, ("sl",))]), (16, 0, 0, [(3, 7, ())]), (16, 0, 0, [(3, 5, ())]), (16, 0, 0, [(2, 8, ())]),
      (16, 0, 0, [(2, 5, ())]), (16, 0, 0, [(2, 8, ("h",))]), (16, 0, 0, [(2, 10, ())]), (16, 0, 0, [(2, 8, ())]),
      (E, 0, 0, [(3, 7, ("sl",))]), (E, 0, 0, [(3, 9, ())]), (4, 0, 0, [(2, 10, ())])]),
    ((4, 4), {}, [(4, 0, 0, [(2, 8, ())]), (2, 1, 0, [(3, 9, ("b", "~"))])]),
    ((4, 4), {}, [(4, 0, 0, [(3, 9, ("tie", "~"))]), (E, 0, 3, [(3, 7, ())]), (E, 0, 3, [(3, 9, ())]), (E, 0, 3, [(2, 8, ())]),
                  (2, 0, 0, None)]),
    ((3, 4), {}, [(4, 0, 0, [(6, 0, PM)]), (4, 0, 0, [(6, 3, ()), (5, 5, ())]), (4, 0, 0, [(6, 2, ()), (5, 4, ())])]),
    ((4, 4), {"tempo": 132, "marker": "Fast"},
     [(E, 0, 0, [(6, 0, PM)]), (E, 0, 0, [(6, 0, PM)]), (E, 0, 0, [(6, 0, PM)]), (E, 0, 0, [(6, 0, PM)]),
      (4, 0, 0, [(3, 12, ("nh",)), (2, 12, ("nh",))]), (E, 0, 0, [(1, 15, ("T",))]), (E, 0, 0, [(1, 8, ())])]),
    ((4, 4), {}, [(E, 1, 0, [(6, 0, ())]), (16, 0, 0, [(6, 0, PM)]), (E, 1, 0, [(6, 3, ())]), (16, 0, 0, [(6, 0, PM)]),
                  (2, 0, 0, [(6, 5, ()), (5, 7, ()), (4, 7, ())])]),
    ((4, 4), {}, [(1, 0, 0, [(6, 0, ()), (5, 2, ()), (4, 2, ())])]),
]
LEAD = {6: [(2, 0, 0, [(1, 8, ())]), (2, 0, 0, None)]}  # the lead track plays one note in bar 7, rests elsewhere


def build():
    song = gp.Song(title="D107 bench riff", artist="GuitarMood (synthetic)", tempo=120)
    song.measureHeaders = []
    lead = song.tracks[0]
    lead.name = "Lead guitar"
    rhythm = gp.Track(song, number=2, name="Rhythm guitar")
    rhythm.channel = gp.MidiChannel(channel=1, effectChannel=2)
    song.tracks.append(rhythm)
    for t in (lead, rhythm):
        t.strings = [gp.GuitarString(i + 1, v) for i, v in enumerate(C_STANDARD)]
        t.measures = []
    start = gp.Duration.quarterTime
    for k, ((num, den), flags, beats) in enumerate(BARS):
        h = gp.MeasureHeader(number=k + 1, start=start,
                             timeSignature=gp.TimeSignature(numerator=num, denominator=gp.Duration(value=den)))
        h.isRepeatOpen = bool(flags.get("open"))
        h.repeatClose = flags.get("close", 0) - 1 if flags.get("close") else -1
        if flags.get("marker"):
            h.marker = gp.Marker(title=flags["marker"])
        song.addMeasureHeader(h)
        start += h.length
        for t in (lead, rhythm):
            m = gp.Measure(t, h)
            t.measures.append(m)
            spec = beats if t is rhythm else LEAD.get(k, [(4, 0, 0, None)] * num if den == 4 else [(2, 0, 0, None)])
            voice = m.voices[0]
            for bi, (value, dots, tup, notes) in enumerate(spec):
                d = gp.Duration(value=value, isDotted=bool(dots))
                if tup:
                    d.tuplet = gp.Tuplet(enters=3, times=2)
                b = gp.Beat(voice, duration=d, status=gp.BeatStatus.rest if notes is None else gp.BeatStatus.normal)
                if t is rhythm and bi == 0 and flags.get("tempo"):
                    b.effect.mixTableChange = gp.MixTableChange(tempo=gp.MixTableItem(value=flags["tempo"], duration=0))
                for s, f, techs in notes or []:
                    n = gp.Note(b, value=f, string=s, type=gp.NoteType.tie if "tie" in techs else gp.NoteType.normal)
                    e = n.effect
                    e.hammer = "h" in techs
                    e.palmMute = "pm" in techs
                    e.vibrato = "~" in techs
                    if "sl" in techs:
                        e.slides = [gp.SlideType.legatoSlideTo]
                    if "b" in techs:
                        e.bend = gp.BendEffect(type=gp.BendType.bend, points=[gp.BendPoint(0, 0), gp.BendPoint(6, 4), gp.BendPoint(12, 4)])
                    if "nh" in techs:
                        e.harmonic = gp.NaturalHarmonic()
                    if "T" in techs:
                        b.effect.slapEffect = gp.SlapEffect.tapping
                    b.notes.append(n)
                voice.beats.append(b)
    return song


if __name__ == "__main__":
    gp.write(build(), sys.argv[1])
    print(sys.argv[1])
