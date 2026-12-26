"""Runs tabs.py and the Blood `tabs` command on the same made-up songs, each in its own folder, and compares what they
print and the files they leave. Needs ffmpeg.

    PYTHONPATH=<repo>:<repo>/guitarmood/src:<site-packages with guitarpro> python check_cli.py TABS_BINARY SCRATCH_FOLDER
"""

import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

import make
import make_files
import tabs

HERE = Path(__file__).resolve().parent
REPO = Path(tabs.__file__).resolve().parent
SR = 44100
rng = random.Random(3)


def flac(path, x):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", str(path)], input=x.astype("f4").tobytes(), check=True)


def click_song(root):
    """A .gp file on a click: its notes heard, drums on every beat, the stems 25 ms late on the song."""
    beats = {q: ("Quarter", 0, 0) for q in range(4)}
    bars = [[(*beats[q], [(rng.randrange(1, 7), rng.randrange(0, 13), None)]) for q in range(4)] for _ in range(30)]
    n, bt, rest = [], [], []
    for k, bar in enumerate(bars):
        ids = []
        for v, _, _, ((s, f, _),) in bar:
            n.append(f'<Note id="{len(n)}"><Properties><Property name="String"><String>{6 - s}</String></Property><Property name="Fret"><Fret>{f}</Fret></Property></Properties></Note>')
            ids.append(str(len(bt)))
            bt.append(f'<Beat id="{len(bt)}"><Rhythm ref="0"/><Notes>{len(n) - 1}</Notes></Beat>')
        rest.append((f"<MasterBar><Time>4/4</Time><Bars>{k}</Bars></MasterBar>", f'<Bar id="{k}"><Voices>{k} -1 -1 -1</Voices></Bar>', f'<Voice id="{k}"><Beats>{" ".join(ids)}</Beats></Voice>'))
    xml = ('<GPIF><Score><Title>Click é</Title></Score><MasterTrack/><Tracks><Track id="0"><Name>Guitar</Name><Properties><Property name="Tuning"><Pitches>40 45 50 55 59 64</Pitches>'
           f"</Property></Properties></Track></Tracks><MasterBars>{''.join(r[0] for r in rest)}</MasterBars><Bars>{''.join(r[1] for r in rest)}</Bars><Voices>{''.join(r[2] for r in rest)}</Voices>"
           f"<Beats>{''.join(bt)}</Beats><Notes>{''.join(n)}</Notes><Rhythms><Rhythm id=\"0\"><NoteValue>Quarter</NoteValue></Rhythm></Rhythms></GPIF>").encode()
    (root / "click.gp").write_bytes(make_files.zipped("Content/score.gpif", xml))
    tab = tabs.keep(tabs.read(root / "click.gp"), 0)
    d = root / "records/stems/click"
    d.mkdir(parents=True)
    make.rng.seed(4)
    heard = make.record(tab, lambda s: 3.0 + s, late=0.03)
    (d / "notes.json").write_text(json.dumps({"version": 1, "song": "click", "notes": heard}))
    x = np.random.default_rng(1).normal(0, 0.002, 66 * SR)
    for k in range(120):
        at = int((3.0 + k * 0.5) * SR)
        x[at:at + 900] += np.random.default_rng(k).normal(0, 0.4, 900) * np.linspace(1, 0, 900)
    flac(root / "records/click.flac", x)
    flac(d / "drums.flac", np.concatenate([np.zeros(1105), x]))


def main():
    binary, scratch = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    old, new = scratch / "old", scratch / "new"
    for p in (old, new):
        shutil.rmtree(p, ignore_errors=True)
    old.mkdir(parents=True)
    click_song(old)
    for name in ("v510-0.gp5", "gp7-0.gp", "gp6.gpx", "score-0.musicxml", "score.mxl", "ties.gp4", "cut.gp5", "empty.gp"):
        shutil.copy(HERE / "files" / name, old / name)
    shutil.copytree(old, new, copy_function=shutil.copy2)
    runs = [["tracks", f] for f in ("click.gp", "v510-0.gp5", "gp7-0.gp", "gp6.gpx", "score-0.musicxml", "score.mxl", "empty.gp")]
    runs += [["import", "click", "click.gp"], ["show", "click"], ["show", "click", "3", "2"], ["align", "click"], ["import", "b", "v510-0.gp5", "--track", "1"], ["show", "b", "1", "40"],
             ["import", "b", "gp6.gpx"], ["align", "b"], ["import", "b", "v510-0.gp5", "--track", "99"], ["import", "c", "ties.gp4"], ["show", "c"], ["show", "none"], ["align", "none"], ["import", "c", "click.txt"], [], ["what"]]
    checked = wrong = 0
    for args in runs:
        got = []
        for root, cmd in ((old, [sys.executable, str(REPO / "tabs.py")]), (new, [str(binary)])):
            env = {**os.environ, "SHORTS_RECORDS": str(root / "records"), "HOME": str(root)}
            p = subprocess.run([*cmd, *args], capture_output=True, text=True, cwd=root, env=env)
            left = {}
            for f in sorted((root / "records/stems").rglob("*")):
                if f.suffix == ".json":
                    left[str(f.relative_to(root))] = json.loads(f.read_text())
                    left[str(f.relative_to(root))].pop("made", None)
                elif f.is_file():
                    left[str(f.relative_to(root))] = f.stat().st_size
            got.append({"exit": p.returncode, "out": p.stdout if args and args[0] != "what" else "", "said": p.stderr.count("\n") == 1 and "Trace" not in p.stderr, "files": left})
        for part in ("exit", "out", "said", "files"):
            checked += 1
            if got[0][part] != got[1][part]:
                wrong += 1
                print("MISMATCH", args, part, *[str(g[part])[:300] for g in got] if part != "files" else
                      [f for f in {**got[0]["files"], **got[1]["files"]} if got[0]["files"].get(f) != got[1]["files"].get(f)], sep="\n   ")
    print(f"{checked} checks, {wrong} wrong; the click song lies by {json.loads((new / 'records/stems/click/tab.json').read_text())['align']['method']}")


if __name__ == "__main__":
    main()
