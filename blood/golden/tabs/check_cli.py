"""Runs tabs.py and the Blood `tabs` command on the same made-up songs, each in its own folder, and compares what they
print and the files they leave. Needs ffmpeg.

    blood build tabs.cli.main -o TABS_BINARY; blood build tabs.golden.main -o GOLDEN_BINARY
    PYTHONPATH=<repo>:<repo>/guitarmood/src:<site-packages with guitarpro> python check_cli.py TABS_BINARY GOLDEN_BINARY SCRATCH_FOLDER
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


def click_song(root, name="click", count=30):
    """A .gp file on a click: its notes heard, drums on every beat, the stems 25 ms late on the song."""
    beats = {q: ("Quarter", 0, 0) for q in range(4)}
    bars = [[(*beats[q], [(rng.randrange(1, 7), rng.randrange(0, 13), None)]) for q in range(4)] for _ in range(count)]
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
    (root / f"{name}.gp").write_bytes(make_files.zipped("Content/score.gpif", xml))
    tab = tabs.keep(tabs.read(root / f"{name}.gp"), 0)
    d = root / "records/stems" / name
    d.mkdir(parents=True)
    make.rng.seed(4)
    heard = make.record(tab, lambda s: 3.0 + s, late=0.03)
    (d / "notes.json").write_text(json.dumps({"version": 1, "song": name, "notes": heard}))
    x = np.random.default_rng(1).normal(0, 0.002, (6 + 2 * count) * SR)
    for k in range(4 * count):
        at = int((3.0 + k * 0.5) * SR)
        x[at:at + 900] += np.random.default_rng(k).normal(0, 0.4, 900) * np.linspace(1, 0, 900)
    flac(root / f"records/{name}.flac", x)
    flac(d / "drums.flac", np.concatenate([np.zeros(1105), x]))


def beat_grid(root, name, count):
    """STUDIO's beats for the song, 20 ms after the click, under the cache name for these very files."""
    song, drums = (root / f"records/{name}.flac").stat(), (root / f"records/stems/{name}/drums.flac").stat()
    d = root / ".cache/guitarmood/analysis"
    d.mkdir(parents=True)
    (d / f"{name}-{song.st_size}-{song.st_mtime_ns}-{drums.st_mtime_ns}-grid1.json").write_text(
        json.dumps({"beats": [[round(3.02 + 0.5 * k, 3), k % 3 > 0] for k in range(4 * count + 2)], "steady_share": 0.7}))


def main():
    binary, golden_binary, scratch = (Path(a).resolve() for a in sys.argv[1:])
    old, new = scratch / "old", scratch / "new"
    for p in (old, new):
        shutil.rmtree(p, ignore_errors=True)
    old.mkdir(parents=True)
    click_song(old)
    click_song(old, "short", 9)  # too few notes for a clock of its own, so its bars go to the beats
    beat_grid(old, "short", 9)
    for name in ("v510-0.gp5", "gp7-0.gp", "gp6.gpx", "score-0.musicxml", "score.mxl", "ties.gp4", "cut.gp5", "empty.gp"):
        shutil.copy(HERE / "files" / name, old / name)
    fixes = {"v": 1, "edits": {"1.250:52": {"string": 3, "fret": 5, "tech": "h"}, "2.000:45": {"del": True}, "3.125:60": {"tech": "", "string": 2, "fret": 9, "midi": 61}},
             "added": [{"id": "a4.500:2", "t": 4.5, "d": 0.25, "string": 2, "fret": 7, "tech": "b"}, {"id": "a5.000:7", "t": 5.0, "d": 1.0, "string": 7, "fret": 0, "tech": "", "midi": 34}], "verified": [2.1, 8.35]}
    (old / "records/stems/click").mkdir(parents=True, exist_ok=True)
    (old / "records/stems/click/notes.corrections.json").write_text(json.dumps(fixes, indent=1))
    shutil.copytree(old, new, copy_function=shutil.copy2)
    runs = [["song", "checked", "click", "4.187"], ["song", "checked", "click", "2.1"], ["song", "checked", "fresh", "0.5"]]
    runs += [["tracks", f] for f in ("click.gp", "v510-0.gp5", "gp7-0.gp", "gp6.gpx", "score-0.musicxml", "score.mxl", "empty.gp")]
    runs += [["import", "click", "click.gp"], ["show", "click"], ["show", "click", "3", "2"], ["align", "click"], ["import", "b", "v510-0.gp5", "--track", "1"], ["show", "b", "1", "40"],
             ["import", "b", "gp6.gpx"], ["align", "b"], ["import", "b", "v510-0.gp5", "--track", "99"], ["import", "c", "ties.gp4"], ["show", "c"], ["show", "none"], ["align", "none"], ["import", "c", "click.txt"], [], ["what"],
             ["import", "short", "short.gp"], ["show", "short"]]
    # the app calls these from its window: `song nudge ID S` and `song remove ID` in both
    runs += [["song", "nudge", "click", "0.035"], ["show", "click", "3", "2"], ["song", "nudge", "click", "-0.0123"], ["align", "click"], ["song", "nudge", "none", "0.5"], ["song", "remove", "click"],
             ["show", "click"], ["song", "remove", "never"], ["import", "click", "v510-0.gp5"]]
    checked = wrong = 0
    for args in runs:
        got = []
        for root, cmd in ((old, [sys.executable, str(REPO / "tabs.py")]), (new, [str(binary)])):
            if args[:1] == ["song"]:
                old_way = "import sys, notes, tabs; a = sys.argv[2:]; notes.save_corrections(a[0], notes.set_verified(notes.load_corrections(a[0]), float(a[1]))) if sys.argv[1] == 'checked' else tabs.nudge(a[0], float(a[1])) if sys.argv[1] == 'nudge' else tabs.remove(a[0])"
                cmd = [sys.executable, "-c", old_way] if root == old else [str(golden_binary), "song"]
            env = {**{k: v for k, v in os.environ.items() if k != "XDG_CACHE_HOME"}, "SHORTS_RECORDS": str(root / "records"), "HOME": str(root)}
            p = subprocess.run([*cmd, *args[args[:1] == ["song"]:]], capture_output=True, text=True, cwd=root, env=env)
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
        if args[:2] in (["import", "click"], ["import", "short"]):
            print(args, "lies by", json.loads((new / f"records/stems/{args[1]}/tab.json").read_text())["align"]["method"])
    print(f"{checked} checks, {wrong} wrong")


if __name__ == "__main__":
    main()
