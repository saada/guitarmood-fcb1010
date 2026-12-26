"""Every place of the window with a life in it: made-up songs with tabs, Takes, scores, a week of practice and of History, a preset playing and
sound coming in. `window.py APP GUARD SCRATCH only full [PLACE...]` or `only full_forge` takes a picture of each, 1200 wide and 600 wide; without
PLACE it also puts them on one sheet, SCRATCH/full-LOOK.png. With a size and a scale (2376x1296@1.6) among the places, those are the pictures instead. Nothing here is anyone's: no code, address or name of a real thing is on a picture."""

import datetime
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time

import gig_world
import window
from window import SCRATCH, Mood, ok
import life  # window.py found it
sys.argv.insert(4, os.path.expanduser("~/.cache/tone3000-rig"))  # captures already downloaded, only read, through links
import tone_window  # noqa: E402

REPO = window.BLOOD.parent
SONGS = (("paper-lanterns", "Paper Lanterns on the River", "The Cardboard Orchestra", 64, 220), ("glass-harbor", "Glass Harbor", "Nobody in Particular", 48, 330),
         ("tin-roof-rain", "Tin Roof Rain (Long Way Home Version)", "Slow Weather", 52, 262), ("ninth-street", "Ninth Street", "The Makers", 40, 196))
PARTS = (("Intro", 1.0, 2.0, 10.0), ("Verse riff", 9.0, 10.0, 20.0), ("Solo", 19.0, 20.0, 34.0))
NOW = datetime.datetime.now().replace(microsecond=0)


def ago(days, hour=18, minute=0):
    t = (NOW - datetime.timedelta(days=days)).replace(hour=hour, minute=minute, second=0)
    return min(t, NOW - datetime.timedelta(minutes=5))


def ff(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)], check=True)


def world(c):
    home, repo = c.dir, str(REPO)
    rnd = random.Random(5)
    gig_world.make(home, str(window.APP), repo)
    gig_world.quiet_mpv(home / "bin")
    records, shorts, conf = home / "Projects/shorts/records", home / "Music/fcb-rig/shorts", home / ".config/guitarmood"
    for f in records.glob("made-*"):
        f.unlink()
    for i, (sid, title, artist, s, hz) in enumerate(SONGS):
        art = home / "art.jpg"
        ff("-f", "lavfi", "-i", f"gradients=s=400x400:c0=0x{'d9822b2b6cb0c0392b2e8b57'[6 * i:6 * i + 6]}:c1=0x1d1f24:x0=0:y0=0:x1=400:y1=400", "-frames:v", 1, art)
        wave = f"{hz}+60*sin(3*t)"
        ff("-f", "lavfi", "-i", f"aevalsrc='0.3*(0.25+0.75*mod(2*t,1))*sin(2*PI*({hz})*t)+0.1*sin(2*PI*({wave})*t)':d={s}:s=48000", "-i", art, "-map", "0:a", "-map", "1:v",
           "-c:v", "copy", "-disposition:v", "attached_pic", "-metadata", f"title={title}", "-metadata", f"artist={artist}", records / f"{sid}.flac")
        for part in (f"stems/{sid}/guitar.flac", f"backing/{sid}.no-guitar.flac", f"backing/{sid}.no-guitar-no-vocals.flac"):
            (records / part).parent.mkdir(parents=True, exist_ok=True)
            ff("-f", "lavfi", "-i", f"sine=f={hz}:d={s}:r=48000", "-af", "volume='0.1+0.5*mod(t,1)':eval=frame", records / part)
        if i < 3:
            subprocess.run([str(window.APP), "tabs", "import", sid, f"{window.BLOOD}/golden/app/files/riff.gp5"], env={"HOME": str(home), "PATH": "/usr/bin"}, capture_output=True)
    sections = {}
    for si, (sid, title, *_), in enumerate(SONGS[:3]):
        for name, cue, first, end in PARTS[:3 - si % 2]:
            s = {"name": f"{title}: {name}", "record": str(records / f"{sid}.flac"), "cue": cue, "first_note": first, "end": end,
                 "sound": {"pc": 7, "bank": 1, "switch": 2, "name": "Made Up"}, "bpm": 120}
            key = f"{sid}-{name.lower().replace(' ', '-')}"
            sections[key] = s
            (shorts / f"sections/{key}.json").write_text(json.dumps(s | {"id": key}, indent=1))
            beats = [round(0.5 * k, 3) for k in range(96)]
            of = f"{s['record']}|{s['cue']:.3f}|{s['end']:.3f}|"{2}"  # learning/grid.blood's name for it
            f = shorts / "grids" / f"{hashlib.sha1(of.encode()).hexdigest()[:16]}.json"
            f.parent.mkdir(exist_ok=True)
            f.write_text(json.dumps({"beats": beats, "downbeats": beats[::4], "first_note": first, "steady": True}))
    now = sections["paper-lanterns-verse-riff"]
    (shorts / "section.json").write_text(json.dumps(now, indent=1))
    # a week of passes, three Sections, getting better; one day off
    lines, keys = [], ["paper-lanterns-verse-riff", "paper-lanterns-solo", "glass-harbor-intro"]
    for day in (6, 5, 4, 2, 1, 0):
        for k, key in enumerate(keys):
            s = sections[key]
            for n in range(5):
                score = min(98, 58 + 5 * (6 - day) - 6 * k + 2 * n + rnd.randint(-4, 4))
                lines.append({"t": (ago(day, 18, 5 + 12 * k + 2 * n) if day else NOW - datetime.timedelta(minutes=60 - 12 * k - 2 * n)).isoformat(timespec="seconds"), "section": key, "name": s["name"],
                              "key": f"{s['record']}|{s['cue']:.3f}|{s['end']:.3f}", "speed": min(1.0, 0.7 + 0.05 * (6 - day)), "loop": None, "score": score, "clean": score > 90, "rule": 3,
                              "expected": 48, "hit": round(48 * score / 100), "missed": 48 - round(48 * score / 100), "extra": 2, "seconds": 11.0,
                              "timing": {"within_25ms": round(score / 120, 2), "median_ms": 6.0, "spread_ms": 18.0}, "pitch_ok": 0.95, "latency_ms": 21.0,
                              "bars": [{"bar": b, "expected": 8, "hit": 8 if b != 3 else 4} for b in range(5)]})
    (shorts / "practice-log.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
    key = f"{now['record']}|{now['cue']:.3f}|{now['end']:.3f}"
    (shorts / "practice-state.json").write_text(json.dumps({"latency_ms": 21.0, "speeds": {key: 0.85}, "speed": 0.85}))
    folder = shorts / "passes/paper-lanterns-verse-riff"
    folder.mkdir(parents=True)
    t = [now["first_note"] + 0.25 * i for i in range(40)]
    for k in range(4):
        good = [i // 8 != 3 and rnd.random() > 0.08 for i in range(40)]
        stamp = ago(k, 18, 9).strftime("%Y%m%d-%H%M%S")
        (folder / f"{stamp}.notes.json").write_text(json.dumps({"v": 1, "pass": stamp, "key": key, "loop": None, "speed": 0.8, "score": 78.0, "clean": False, "pitch_ok": 0.95, "latency_ms": 20.0,
            "latency_confidence": 0.5, "t": t, "bar": [i // 8 for i in range(40)], "beat": [i % 8 / 2 + 1 for i in range(40)], "midi": [45] * 40,
            "ms": [rnd.uniform(-20, 25) if g else None for g in good], "ok": [True if g else None for g in good], "played": [45 if g else None for g in good]}))
    # Takes: one on YouTube, one with its Short checked, others as they were filmed
    for key, days in (("paper-lanterns-solo", (3, 2, 1)), ("glass-harbor-intro", (4, 0))):
        s = sections[key]
        slug = "".join(x if x.isalnum() else "-" for x in s["name"].lower()).replace("--", "-").strip("-")
        for n, day in enumerate(days):
            at = ago(day, 19, 10 + 3 * n)
            d = shorts / f"takes/{slug}/{at:%Y%m%d-%H%M%S}"
            d.mkdir(parents=True)
            names = [f"rig-{p}-{n + 1}.wav" for p in ("Rig_Print", "DI", "Record_Print")]
            for f in names:
                ff("-f", "lavfi", "-i", "aevalsrc='0.4*mod(-2*t,1)*sin(2*PI*196*t)':d=9:s=48000", "-c:a", "pcm_f32le", d / f)
            ff("-f", "lavfi", "-i", "testsrc2=s=270x480:r=10:d=9", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", d / "fretboard.mp4")
            keeper = n == 1
            (d / "take.json").write_text(json.dumps({"take": n + 1, "section": s | {"id": key}, "recorded": f"{at:%Y-%m-%d %H:%M:%S}", "audio": names, "angles": {"fretboard": "fretboard.mp4"},
                                                     "dropped": [], "keeper": keeper}))
            if keeper:
                (d / "short.mp4").write_bytes((d / "fretboard.mp4").read_bytes())
                ff("-i", d / "fretboard.mp4", "-frames:v", 1, d / "thumb.jpg")
                (d / "qc.json").write_text(json.dumps({"ok": True, "problems": [], "warnings": [], "rule": 2}))
                (d.parent / "keeper").symlink_to(d.name)
                if key.startswith("glass"):
                    (d / "youtube.json").write_text(json.dumps({"url": "https://youtube.com/shorts/made-up", "privacy": "private"}))
    (shorts / "angles.json").write_text(json.dumps([{"name": "fretboard", "kind": "v4l2", "device": "/dev/video-made-up"}]))
    runs, best = [], {}
    for i, day in enumerate((6, 5, 4, 2, 1, 0)):
        for sid in ("paper-lanterns", "glass-harbor"):
            k, score = f"{sid}|L2|100|file", 21000 + 3400 * i + rnd.randint(0, 900)
            runs.append({"key": k, "t": ago(day, 20).isoformat(), "score": score, "stars": min(5, 2 + i // 2), "accuracy": 70 + 4 * i, "partial": False})
            best[k] = {"score": score, "stars": min(5, 2 + i // 2), "accuracy": 70 + 4 * i, "best_streak": 30 + 9 * i, "counts": {"hit": 60, "early": 4, "late": 3, "wrong": 1, "miss": 6}, "t": ago(day, 20).isoformat()}
    (conf / "gig/records.json").write_text(json.dumps({"version": 1, "records": best, "runs": runs, "prefs": {"level": 2, "speed": 100}}))
    rounds = [{"game": g, "score": 400 + 90 * i + 35 * j, "hits": 14 + i, "misses": 3, "wrong": 2, "best_combo": 6 + i, "accuracy": 70 + 3 * i, "seconds": 60.0, "key": g, "at": ago(day, 17, j).isoformat()}
              for i, day in enumerate((6, 5, 4, 2, 1, 0)) for j, g in enumerate(("hunt", "pocket", "shapes"))]
    (conf / "minigames.json").write_text(json.dumps({"best": {r["key"]: r for r in rounds}, "rounds": rounds, "sync": [0.02]}))
    log = home / ".local/state/guitarmood/drops.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("".join(json.dumps(x) + "\n" for x in (
        {"id": "a", "t": time.time() - 5 * 86400, "back": time.time() - 5 * 86400 + 6, "kind": "cut", "title": "Example 2i2 USB dropped off USB", "detail": "port 3-1", "count": 1, "clues": ["the hub was reset a second before"]},
        {"id": "b", "t": time.time() - 3 * 86400, "kind": "drop", "title": "The sound came late", "detail": "", "count": 4, "clues": ["the laptop was busy with something else"]},
        {"id": "c", "t": time.time() - 86400, "back": time.time() - 86400 + 2, "kind": "silence", "title": "The rig went silent for 2.1 s while you played", "detail": "", "count": 1, "clues": []})))
    # as Songs has read them once
    subprocess.run([f"{window.APP}-film", f"home:{home}", "songs"], env={"HOME": str(home), "PATH": "/usr/bin"}, capture_output=True, timeout=60)
    history(home / "history", home / "file")


def history(store, file):
    store.mkdir()
    file.write_text("new")
    for days, hour, kind, title, more in (
            (6, 18, "tab", "Imported a tab for “Paper Lanterns on the River”, bass and two guitars", {}), (5, 17, "guitar", "New guitar “Paper Telecaster”", {}),
            (4, 19, "tone", "Installed “Glass Clean” on bank 2, switch 4", {"pr": 12}), (3, 18, "knob", "Slapback Clean: delay mix -12 dB", {}),
            (2, 20, "section", "Changed the Section “Glass Harbor: Intro”", {}), (1, 18, "knob", "Slapback Clean: reverb decay 1.8 s, high cut 6000 Hz, and the chorus a little slower than before", {}),
            (0, 9, "section", "New Section “Paper Lanterns on the River: Solo”", {})):
        at = ago(days, hour)
        entry = store / f"{at:%Y%m%d-%H%M%S}-000000000-{days:04d}"
        entry.mkdir()
        (entry / "0.bak").write_text("old")
        (entry / "meta.json").write_text(json.dumps({"id": entry.name, "t": at.timestamp(), "kind": kind, "title": title, "files": [{"path": str(file), "saved": "0.bak"}], **more}))


def full(desk):
    sizes = [tuple(float(n) for n in re.split("[x@]", x)) for x in window.MODE[2:] if "@" in x]
    names = [x for x in window.MODE[2:] if "@" not in x]
    look = "forge" if window.MODE[1] == "full_forge" else "plain"
    c = life.Case("full")
    window.plug(c)
    try:
        world(c)
        repo = c.dir / "repo"
        tone_window.make(c.dir, repo)
        os.environ["T3K_BUILD_CACHE"] = "0"
        (c.dir / "playing").touch()
        for name in names or window.LIVE:
            place = name or "play"
            for wide, high, scale in sizes or ((1200, 700, 1), (600, 700, 1)):
                wide, high = int(wide), int(high)
                desk.tell("output", "HEADLESS-1", "resolution", f"{round(wide * scale)}x{round(high * scale)}", "scale", str(scale))
                m = Mood(desk, f"full-{place}-{wide}", f"open={place}", f"look={look}", f"history={c.dir}/history", f"repo={repo}", f"presets={repo}/presets.json", case=c, made_up=False)
                ok(f"{place} opens at {wide} wide beside a live rig", m.until("rig live", 15) and m.until("pedal true", 8), m.at())
                c.client.event_output(window.ProgramChangeEvent(channel=15, value=0), port=c.port)  # the first sound of the board
                c.client.drain_output()
                time.sleep(2.0)
                desk.picture(f"full-{look}-{place}-{wide}")
                m.p.terminate()
                ok(f"{place} ends", m.ends(15) != "killed")
        for w in c.wrong:
            ok(w, False)
    finally:
        desk.tell("output", "HEADLESS-1", "resolution", "1200x700", "scale", "1")
        c.close()
    if not names:
        together(look)


def together(look):
    """One sheet: each place wide, and narrow beside it. 256 colors keep it under 2 MB."""
    tiles = []
    for name in window.LIVE:
        place = name or "play"
        for wide, w in ((1200, 480), (600, 240)):
            tiles += ["(", SCRATCH / f"full-{look}-{place}-{wide}.png", "-resize", f"{w}x280!", ")"]
    out = SCRATCH / f"full-{look}.png"
    subprocess.run(["montage", *map(str, tiles), "-tile", "6x", "-geometry", "+4+4", "-background", "#3a3a3a", "-colors", "255", f"PNG8:{out}"], check=True)
    ok(f"the {look} sheet is under 2 MB", out.stat().st_size < 2_000_000, out.stat().st_size)
