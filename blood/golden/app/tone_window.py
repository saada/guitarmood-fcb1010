"""Tone and Gear in the real window: a word heard, kept and taken back, and a knob turned, on window.py's private display with its
stand-in rig, in a scratch copy of the repo. Nothing of the owner's is written.

    uv run --project ../guitarmood python golden/app/tone_window.py APP GUARD SCRATCH CACHE     (from blood/; about half a minute)

CACHE is the folder of captures already downloaded, only read, through links (tone.py). SCRATCH holds copies of it afterwards.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

CACHE = Path(sys.argv.pop(4)).resolve()
import window  # noqa: E402
from window import BLOOD, SCRATCH, Desk, Mood, ok  # noqa: E402
import life  # noqa: E402  (window.py found it)


def git(repo, *a):
    subprocess.run(["git", "-C", repo, "-c", "user.name=x", "-c", "user.email=x@example.com", "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)


def make(home, repo):
    """rigs/ in a repo of its own, the captures linked, and the presets as `tone3000.py build` writes them."""
    top = BLOOD.parent
    repo.mkdir()
    for f in top.glob("*.py"):
        shutil.copy(f, repo)
    for d in ("lib", "rigs", "rig-host/src/fx"):
        shutil.copytree(top / d, repo / d, ignore=shutil.ignore_patterns("__pycache__", ".tune-history"))
    (home / ".cache/tone3000-rig").mkdir(parents=True)
    for f in CACHE.iterdir():
        if not f.name.startswith("builds"):
            (home / ".cache/tone3000-rig" / f.name).symlink_to(f)
    git(repo, "init", "-q")
    git(repo, "add", "rigs")
    git(repo, "commit", "-qm", "x")
    # the board's presets with the files they came from, and the live file of the one it starts on
    code = """import json, tone3000 as t
rigs = t.load_rigs()
open('presets.json', 'w').write(json.dumps(rigs))
t.PRESETS.mkdir(parents=True)
(t.PRESETS / (t.preset_id(rigs[0]['name']) + '.t3kpreset')).write_bytes(t.dump_preset(t.build_preset(rigs[0])))"""
    subprocess.run([sys.executable, "-c", code], cwd=repo, env={"PATH": "/usr/bin", "HOME": str(home), "T3K_BUILD_CACHE": "0"}, check=True)


def main():
    was = window.session()
    with Desk() as desk:
        c = life.Case("tone")
        window.plug(c)
        try:
            repo, store = SCRATCH / "repo", SCRATCH / "history"
            make(c.dir, repo)
            os.environ["T3K_BUILD_CACHE"] = "0"
            sheet = repo / "rigs/tone.csv"
            shipped = sheet.read_bytes()
            changed = lambda s=5: next((True for _ in range(int(s * 50)) if sheet.read_bytes() != shipped or time.sleep(0.02)), False)
            back = lambda s=5: next((True for _ in range(int(s * 50)) if sheet.read_bytes() == shipped or time.sleep(0.02)), False)
            m = Mood(desk, "tone-live", "made-up=0", f"repo={repo}", f"presets={repo}/presets.json", "look=forge", case=c)
            ok("the rig is live", m.until("rig live", 15), m.at())
            desk.click(window.BAR["Tone"], 18)
            ok("Tone opens", m.until("at tone |"), m.at())
            time.sleep(2.5)
            heard = lambda: (c.dir / "heard").stat().st_size if (c.dir / "heard").exists() else 0
            told, start = heard(), c.log().count("aseqsend")
            desk.picture("tone-words")
            ok("nothing changed by looking", sheet.read_bytes() == shipped)
            live = next((c.dir / ".config/TONE3000/Presets").iterdir())
            file = live.read_bytes()
            entries = lambda: [json.loads((d / "meta.json").read_text()) for d in sorted(store.iterdir())]
            desk.click(700, 200)  # "brighter"
            ok("a word goes into tone.csv", changed(), m.at())
            time.sleep(4)  # the stand-in never says it loaded, so the word waits its whole 2.5 s for that
            desk.picture("tone-brighter")
            word = sheet.read_bytes()
            ok("and into the preset's file and History", live.read_bytes() != file and entries()[-1]["word"] == "brighter", entries())
            ok("the rig is told, by the router", heard() > told and c.log().count("aseqsend") == start, c.log()[-300:])
            desk.click(168, 439)  # Before
            time.sleep(0.6)
            ok("Before never writes tone.csv", sheet.read_bytes() == word)
            ok("and leaves its marker", (store.parent / "tone-ab.json").exists())
            time.sleep(3)
            desk.picture("tone-before")
            desk.click(414, 439)  # Now
            time.sleep(3.6)
            ok("Now takes the marker away", not (store.parent / "tone-ab.json").exists())
            desk.click(81, 632)  # Undo
            ok("Undo puts tone.csv back", back(), m.at())
            time.sleep(4)
            desk.picture("tone-undone")
            desk.click(310, 632)  # Knobs
            time.sleep(1)
            desk.mouse.stdin.write("wheel 600 400 4000\n")  # to the end, where the Lead pedal's Level is
            desk.mouse.stdin.flush()
            desk.mouse.stdout.readline()
            time.sleep(1.5)
            desk.picture("gear-live")
            ok("Undo left the sheet as shipped", sheet.read_bytes() == shipped)
            desk.click(560, 165)  # the Lead pedal's Level
            ok("a knob goes into tone.csv", changed(), m.at())
            time.sleep(1)
            row = [(a, b) for a, b in zip(shipped.decode().splitlines(), sheet.read_text().splitlines()) if a != b]
            ok("in one row only", len(row) == 1, row)
            ok("and into History", entries()[-1]["kind"] == "knob", entries()[-1])
            desk.picture("gear-turned")
            desk.click(window.BAR["History"], 18)
            time.sleep(1.5)
            desk.picture("gear-history")
            told = heard()
            desk.click(1107, 148)  # its Undo
            ok("History takes the knob back", back(), m.at())
            time.sleep(1.5)
            ok("and the rig hears it", heard() > told and c.log().count("aseqsend") == start, c.log()[-300:])
        finally:
            c.close()
    ok("the user session's environment is as it was", window.session() == was)
    print(f"{window.checks} checks, {len(window.wrong)} wrong")
    return 1 if window.wrong else 0


if __name__ == "__main__":
    sys.exit(main())
