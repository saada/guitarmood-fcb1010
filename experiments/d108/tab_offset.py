# /// script
# requires-python = ">=3.10"
# dependencies = ["librosa>=0.10", "numpy", "soundfile"]
# ///
"""Where the NOTES tab (basic-pitch, D61) puts a note against where coach.py's onset detector puts
the same note in the stem: the median offset the live judge must take off, per Section."""
import json, re, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import coach, notes
SHORTS = Path.home() / "Music/fcb-rig/shorts"
print("section,tab_attacks,stem_onsets,pairs,median_ms,p25_ms,p75_ms")
for sid in sys.argv[1:]:
    s = json.loads((SHORTS / "sections" / f"{sid}.json").read_text())
    part = "top" if re.search(r"\b(solo|lead)", s["name"], re.I) else "all"
    tab = [n for n in notes.section_notes(s, part=part)["notes"] if n["string"]]
    first, end = float(s["first_note"]), float(s["end"])
    a = first - 1.0
    lag = coach.default_stem_lag(s)
    stem = coach.load_audio(coach.stem_for(s), offset=a + lag, duration=end + 1 - a)
    ref = coach.notes_of(stem, coach.MIN_GAP, gate_db=coach.STEM_GATE_DB)
    rt = ref["times"] + a
    ts = sorted({round(n["t"], 3) for n in tab})
    att = [t for k, t in enumerate(ts) if k == 0 or t - ts[k - 1] > 0.03]
    pairs = coach.match(rt, att, tol=0.06)
    d = np.array([rt[i] - att[j] for i, j in pairs]) * 1000
    print(f"{sid},{len(att)},{len(rt)},{len(pairs)},{np.median(d):.1f},{np.percentile(d,25):.1f},{np.percentile(d,75):.1f}")
